"""Q606 / AS-ID-19: the core suite passes with `ee/` deleted.

A STANDALONE COMMAND (`python -m tests.qa_track.exit.core_without_ee`), never pytest inside pytest:
it starts a pytest session of its own, in a scratch tree, and so must not run from a test. It works
in a detached git worktree of HEAD under `/var/tmp/kroker-qa/mutations/`, deletes `ee/` there, and
runs the core suite: the fast unit tier, selected by CORE_MARKERS. It exits:

- 0: the core suite passed with `ee/` deleted;
- 1: the core suite failed with `ee/` deleted (the output says which test);
- 2: no tracked `ee/` at HEAD, so deleting it proves nothing (the check refuses to pass vacuously).

The worktree is removed on exit, even on error, unless `--keep` is given for debugging. The run is
long (the whole fast tier, minutes). Q608 calls this command; this file's own tests do not run it.

The scratch-tree helper follows tests/schemathesis/contract_gate_mutations.py (Q206): the same
parent, the same removal on exit. It is re-implemented here so this command has no import edge to
the QA-2 module.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PARENT = Path("/var/tmp/kroker-qa/mutations")
EE_DIR = "ee"

# The core suite: the fast unit tier, exactly as tasks-qa.md Q606 names it (pyproject's addopts
# carry the same expression; it is repeated here so the command is complete on its own).
CORE_MARKERS = (
    "not slow and not temporal and not docker and not prompt_eval and not crew and not mcp "
    "and not contract and not qa_stack"
)
# One pytest session at a time on this host: the same basetemp the repo's addopts use, passed
# explicitly as Q604 does, so a scratch run that loses its config still deletes the same directory.
BASETEMP = "/var/tmp/p7-tier"
CORE_SUITE = [
    sys.executable,
    "-m",
    "pytest",
    "-m",
    CORE_MARKERS,
    f"--basetemp={BASETEMP}",
]

EXIT_PASS = 0
EXIT_CORE_FAILED = 1
EXIT_NOTHING_TO_DELETE = 2


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=False, capture_output=True, text=True
    )


@contextmanager
def scratch_worktree(
    repo: Path = REPO_ROOT, parent: Path = DEFAULT_PARENT, keep: bool = False
) -> Iterator[Path]:
    """A detached worktree of `repo`'s HEAD under `parent`, removed on exit (even on error) unless
    `keep` is set."""
    parent.mkdir(parents=True, exist_ok=True)
    tree = parent / f"kroker-qa-core-{uuid.uuid4().hex}"
    added = _git(repo, "worktree", "add", "--detach", str(tree), "HEAD")
    if added.returncode != 0:
        raise RuntimeError(f"git worktree add failed: {added.stderr.strip()}")
    try:
        yield tree
    finally:
        if keep:
            print(f"kept the scratch tree for debugging: {tree}", flush=True)
        else:
            _git(repo, "worktree", "remove", "--force", str(tree))
            _git(repo, "worktree", "prune")


def ee_is_tracked(repo: Path) -> bool:
    """Whether HEAD tracks any file under `ee/`: without one, deleting it changes nothing."""
    listed = _git(repo, "ls-files", "--", EE_DIR)
    return listed.returncode == 0 and bool(listed.stdout.strip())


def run_core_without_ee(tree: Path) -> int:
    """Deletes `ee/` in the scratch tree and runs the core suite there. Returns its exit code."""
    shutil.rmtree(tree / EE_DIR)
    if (tree / EE_DIR).exists():
        raise RuntimeError(f"could not delete {EE_DIR}/ in {tree}")
    # The scratch tree's `src` first on the import path, so the tree under test is what imports,
    # not the virtualenv's editable install of this checkout.
    env = {
        **os.environ,
        "PYTHONPATH": str(tree / "src") + os.pathsep + os.environ.get("PYTHONPATH", ""),
    }
    print(f"running the core suite without {EE_DIR}/ in {tree}", flush=True)
    completed = subprocess.run(CORE_SUITE, cwd=tree, env=env, check=False)
    return completed.returncode


def main(
    argv: list[str] | None = None, repo: Path = REPO_ROOT, parent: Path = DEFAULT_PARENT
) -> int:
    parser = argparse.ArgumentParser(prog="core_without_ee", description=__doc__.split("\n\n")[0])
    parser.add_argument("--keep", action="store_true", help="keep the scratch tree for debugging")
    args = parser.parse_args(argv)
    if not ee_is_tracked(repo):
        print(f"no {EE_DIR}/ is tracked at HEAD: deleting it would prove nothing", flush=True)
        return EXIT_NOTHING_TO_DELETE
    with scratch_worktree(repo, parent, keep=args.keep) as tree:
        code = run_core_without_ee(tree)
    if code == 0:
        print("core suite passed without ee/ (AS-ID-19)", flush=True)
        return EXIT_PASS
    print(f"core suite FAILED without ee/ (pytest exit {code}) (AS-ID-19)", flush=True)
    return EXIT_CORE_FAILED


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
