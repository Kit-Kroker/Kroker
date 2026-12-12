"""Branch policy guard: main moves only through a PR, and the feature matches the branch.

One script, three git stages, wired in ``.pre-commit-config.yaml``:

``protect-main`` (pre-commit, pre-merge-commit)
    Refuses a commit or a merge commit made while ``main`` is checked
    out. ``main`` changes only by merging a pull request on GitHub, where
    a ruleset enforces the same rule for anyone who skips the local hooks.

``pre-push`` (the raw git pre-push hook, ``scripts/git-hooks/pre-push``)
    Refuses any push that updates or deletes ``main`` on the remote --
    including a fast-forward ``git merge`` on main pushed afterwards. It
    reads git's ref lines on stdin itself: pre-commit's pre-push stage
    looks only at the first ref and skips refs whose commits the remote
    already has, which is exactly the merge-then-push case.

``branch`` (pre-commit)
    The branch name must say what it carries:

    * ``NNN-slug``            -- a Spec Kit feature (``027-p7-console``);
    * ``<type>/<slug>``       -- conventional-commit type, e.g. ``fix/flaky-import``;
    * ``sdlc/<run>/...``      -- the pipeline's own task and integration
      branches (``src/sdlc/vcs``), not checked further;
    * ``dependabot/...``      -- bot branches, not checked further.

    A commit that touches ``.specify/specs/<feature>/`` (or changes
    ``.specify/feature.json``) must be on that feature's branch: ``<feature>``
    or ``<type>/<feature>``, or a branch with the same ``NNN`` prefix when
    exactly one spec dir carries it (Spec Kit's own prefix lookup). A
    ``NNN-slug`` branch must have a spec dir under ``.specify/specs/``.

``commit-msg`` (commit-msg)
    The subject must be a conventional commit (``type(scope)!: text``).
    On a ``<type>/<slug>`` branch the product-changing types -- ``feat``,
    ``fix``, ``perf`` -- must fit the branch: a ``docs/`` branch carries
    no ``feat`` commit, a ``fix/`` branch no ``feat`` either.

Emergency bypass, on purpose loud: ``SKIP=<hook-id> git commit ...`` (the
pre-commit convention), ``git push --no-verify``. The GitHub ruleset
still refuses a direct push to main.

Stdlib only: the hook runs under ``language: system`` (the host python).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

PROTECTED = frozenset({"main", "master"})
SPECS_DIR = ".specify/specs"
FEATURE_JSON = ".specify/feature.json"

COMMIT_TYPES = (
    "feat",
    "fix",
    "perf",
    "refactor",
    "docs",
    "test",
    "build",
    "ci",
    "chore",
    "style",
    "revert",
)
# Branch types beyond the commit types: exploratory work.
EXTRA_BRANCH_TYPES = ("spike", "parked")
# Which product-changing commit types a <type>/ branch may carry.
PRIMARY_TYPES = frozenset({"feat", "fix", "perf"})
PRIMARY_ALLOWED = {
    "feat": frozenset({"feat", "fix", "perf"}),
    "fix": frozenset({"fix", "perf"}),
    "perf": frozenset({"perf", "fix"}),
    "spike": frozenset({"feat", "fix", "perf"}),
}

SPEC_BRANCH_RE = re.compile(r"^(?P<num>\d{3}[a-z]?)-[a-z0-9][a-z0-9.-]*$")
TYPED_BRANCH_RE = re.compile(
    rf"^(?P<type>{'|'.join(COMMIT_TYPES + EXTRA_BRANCH_TYPES)})/(?P<slug>[a-z0-9][a-z0-9._-]*)$"
)
UNCHECKED_BRANCH_RE = re.compile(r"^(sdlc|dependabot)/")
SUBJECT_RE = re.compile(rf"^(?P<type>{'|'.join(COMMIT_TYPES)})(\([^)]+\))?!?: \S")
# Subjects git or tooling writes itself.
GENERATED_SUBJECT_RE = re.compile(r"^(Merge |Revert \"|fixup! |squash! |amend! )")
NUM_PREFIX_RE = re.compile(r"^(\d{3}[a-z]?)-")


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    return out.stdout.strip()


def current_branch() -> str | None:
    """The checked-out branch, or None on a detached HEAD (rebase, bisect)."""
    name = git("symbolic-ref", "--quiet", "--short", "HEAD")
    return name or None


def fail(lines: list[str]) -> int:
    for line in lines:
        print(line, file=sys.stderr)
    return 1


# --- protect-main ---------------------------------------------------------


def check_pre_push(lines: list[str]) -> int:
    """git pre-push stdin: ``<local ref> <local sha> <remote ref> <remote sha>``."""
    for line in lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        target = parts[2].removeprefix("refs/heads/")
        if target in PROTECTED:
            return fail(
                [
                    f"branch-policy: pushing to '{target}' directly is not allowed.",
                    "  Push your branch and open a pull request:",
                    "    git push -u origin HEAD && gh pr create",
                ]
            )
    return 0


def check_protect_main() -> int:
    branch = current_branch()
    if branch in PROTECTED:
        return fail(
            [
                f"branch-policy: committing or merging on '{branch}' is not allowed.",
                "  main changes only through a merged pull request. Move your work:",
                "    git switch -c <NNN-feature | type/slug>",
                "  then commit there, push, and open a PR.",
            ]
        )
    return 0


# --- branch ---------------------------------------------------------------


def spec_dirs(root: Path) -> list[str]:
    base = root / SPECS_DIR
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir())


def staged_features() -> dict[str, list[str]]:
    """Spec features the index touches, mapped to the paths that touch them."""
    names = git("diff", "--cached", "--name-only", "--no-renames", "-z")
    paths = [p for p in names.split("\0") if p]
    touched: dict[str, list[str]] = {}
    prefix = SPECS_DIR + "/"
    for path in paths:
        if path.startswith(prefix):
            rest = path[len(prefix) :]
            if "/" in rest:
                touched.setdefault(rest.split("/", 1)[0], []).append(path)
        elif path == FEATURE_JSON:
            feature = feature_json_target()
            if feature:
                touched.setdefault(feature, []).append(path)
    return touched


def feature_json_target() -> str | None:
    raw = git("show", f":{FEATURE_JSON}")
    try:
        directory = json.loads(raw).get("feature_directory", "")
    except (json.JSONDecodeError, AttributeError):
        return None
    return Path(directory).name or None


def branch_feature(branch: str) -> str:
    """The feature id a branch names: the whole name, or the slug after <type>/."""
    typed = TYPED_BRANCH_RE.match(branch)
    return typed.group("slug") if typed else branch


def feature_matches(feature: str, branch: str, all_specs: list[str]) -> bool:
    claimed = branch_feature(branch)
    if claimed == feature:
        return True
    want = NUM_PREFIX_RE.match(feature)
    have = NUM_PREFIX_RE.match(claimed)
    if not (want and have) or want.group(1) != have.group(1):
        return False
    # Prefix match only when the prefix is unambiguous (015-* has two specs).
    return sum(1 for s in all_specs if s.startswith(want.group(1) + "-")) == 1


def check_branch() -> int:
    branch = current_branch()
    if branch is None or branch in PROTECTED or UNCHECKED_BRANCH_RE.match(branch):
        return 0  # protect-main owns main; detached HEAD and bots pass

    if not (SPEC_BRANCH_RE.match(branch) or TYPED_BRANCH_RE.match(branch)):
        return fail(
            [
                f"branch-policy: branch '{branch}' does not say what it carries.",
                "  Use a Spec Kit feature branch:   NNN-slug        (027-p7-console)",
                "  or a typed branch:              <type>/<slug>   (fix/flaky-import)",
                f"  type: {', '.join(COMMIT_TYPES + EXTRA_BRANCH_TYPES)}",
                f"  Rename it:  git branch -m {branch} <new-name>",
            ]
        )

    root = Path(git("rev-parse", "--show-toplevel") or ".")
    all_specs = spec_dirs(root)

    spec_branch = SPEC_BRANCH_RE.match(branch)
    if spec_branch and not any(feature_matches(s, branch, all_specs) for s in all_specs):
        return fail(
            [
                f"branch-policy: '{branch}' names a Spec Kit feature, but no spec dir matches it",
                f"  under {SPECS_DIR}/. Create the spec (speckit-specify) or rename the branch",
                "  to <type>/<slug> if this is not spec-driven work.",
            ]
        )

    errors: list[str] = []
    for feature, paths in sorted(staged_features().items()):
        if not feature_matches(feature, branch, all_specs):
            errors.append(f"  feature '{feature}': " + ", ".join(paths[:3]))
            if len(paths) > 3:
                errors.append(f"    (+{len(paths) - 3} more)")
    if errors:
        return fail(
            [
                f"branch-policy: this commit changes a feature that is not '{branch}':",
                *errors,
                "  Commit spec work on its own branch: <feature> or <type>/<feature>.",
            ]
        )
    return 0


# --- commit-msg -----------------------------------------------------------


def subject_of(msg_file: str) -> str:
    text = Path(msg_file).read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            return line.strip()
    return ""


def check_commit_msg(msg_file: str) -> int:
    branch = current_branch()
    if branch is not None and UNCHECKED_BRANCH_RE.match(branch):
        return 0
    subject = subject_of(msg_file)
    if not subject or GENERATED_SUBJECT_RE.match(subject):
        return 0

    match = SUBJECT_RE.match(subject)
    if not match:
        return fail(
            [
                f"branch-policy: commit subject is not a conventional commit: {subject!r}",
                "  Expected: <type>(<scope>): <summary>   e.g.  fix(board): keep the inbox badge",
                f"  type: {', '.join(COMMIT_TYPES)}",
            ]
        )

    commit_type = match.group("type")
    typed = TYPED_BRANCH_RE.match(branch or "")
    if typed and commit_type in PRIMARY_TYPES:
        branch_type = typed.group("type")
        allowed = PRIMARY_ALLOWED.get(branch_type, frozenset())
        if commit_type not in allowed:
            hint = f"{commit_type}/{typed.group('slug')}"
            return fail(
                [
                    f"branch-policy: a '{commit_type}' commit does not belong on '{branch}'.",
                    f"  A {branch_type}/ branch carries "
                    + (", ".join(sorted(allowed)) if allowed else "no feat/fix/perf")
                    + " commits.",
                    f"  Move the work to its own branch (e.g. {hint}) or fix the commit type.",
                ]
            )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("check", choices=["protect-main", "pre-push", "branch", "commit-msg"])
    parser.add_argument("msg_file", nargs="?", help="commit message file (commit-msg)")
    args = parser.parse_args(argv)

    if args.check == "protect-main":
        return check_protect_main()
    if args.check == "pre-push":
        return check_pre_push(sys.stdin.read().splitlines())
    if args.check == "branch":
        return check_branch()
    if not args.msg_file:
        parser.error("commit-msg needs the message file path")
    return check_commit_msg(args.msg_file)


if __name__ == "__main__":
    sys.exit(main())
