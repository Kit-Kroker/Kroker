"""Integration branch and verification branch activities (spec A §5)."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field

from temporalio import activity
from temporalio.exceptions import ApplicationError

from ..harness.base import heartbeat_while
from ..profile import DEV, profile
from .checkout import (
    SAFE,
    clone_and_update,
    ensure_checkout,
    ensure_clone,
    has_origin,
    on_origin,
    origin_url,
    push_branch,
    sync_branch,
)
from .git import _git
from .models import CheckoutSource
from .worktree import _clear_worktree_dir, _ensure_worktree, _worktrees_root

_log = logging.getLogger(__name__)


@dataclass
class IntegrationInput:
    repo_path: str
    run_id: str
    base_branch: str
    # CR-P3-05: the repository a start named; this host clones it where it has none
    origin_url: str | None = None


@dataclass
class IntegrationHandle:
    """Returned by setup_integration_branch.

    The workflow cannot compute the integration worktree path itself
    (doing so would require reading SDLC_WORKTREES_ROOT from the env — a
    determinism violation), so the activity hands back both the head SHA
    and the path. The SHA advances after each merge; the path is stable
    for the run.
    """

    head_sha: str
    worktree_path: str
    # 027 T221: the origin without userinfo, from which another host re-makes the run's branches.
    # None in histories recorded before it, and where the repository has no origin.
    origin_url: str | None = None


def integration_branch_for(run_id: str) -> str:
    """The ONE canonical integration branch name (023b R2): the convention
    lives here, beside the activity that creates it, and both
    setup_integration_branch and the maintenance probe derive the name
    through this helper."""
    return f"sdlc/{run_id}/integration"


def integration_branch_head(repo_path: str, run_id: str) -> str | None:
    """Read-only: the integration branch's head sha, or None when the branch
    does not exist (023b R2 -- the probe's integration_head, no mutation)."""
    proc = _git(
        ["rev-parse", "--verify", "--quiet", f"refs/heads/{integration_branch_for(run_id)}"],
        repo_path,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


@dataclass
class StaleBranchesInput:
    repo_path: str
    run_id: str
    execution_id: str  # the Temporal run id: a new one under the same run_id is a restart


@dataclass
class StaleBranchesReport:
    archived: list[str] = field(default_factory=list)  # local branches, now only archive refs
    removed_checkpoints: list[str] = field(default_factory=list)  # on origin
    removed_on_origin: list[str] = field(default_factory=list)  # every origin branch removed


ARCHIVE_REFS = "refs/sdlc-archive"
ATTEMPT_REFS = "refs/sdlc/attempts"


def _cleanup_failed(what: str, proc) -> ApplicationError:
    detail = re.sub(r"(\w+://)[^/\s'\"]+@", r"\1", proc.stderr.strip() or proc.stdout.strip())
    return ApplicationError(f"{what}: {detail[-2000:]}", type="StaleBranchCleanupFailed")


def _checked(repo: str, args: list[str], what: str) -> str:
    proc = _git(args, repo)
    if proc.returncode != 0:
        raise _cleanup_failed(what, proc)
    return proc.stdout


def _worktrees_of(repo: str) -> dict[str, str]:
    """branch ref -> the worktree it is checked out in."""
    out = _checked(repo, ["worktree", "list", "--porcelain"], "git worktree list failed")
    found: dict[str, str] = {}
    path = ""
    for line in out.splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree ") :]
        elif line.startswith("branch "):
            found[line[len("branch ") :]] = path
    return found


def _marker_ref(run_id: str) -> str:
    """Where the attempt under a run id is recorded. A run id that is no plain ref component is
    folded and hashed, so ``a`` and ``a/b`` can both have one."""
    from ..sandbox.checkpoint import checkpoint_branch  # it imports this package's git

    return f"{ATTEMPT_REFS}/{checkpoint_branch(run_id, 'x').split('/')[1]}"


def _of_this_run(
    repo: str, run_id: str, rest: str, elsewhere: frozenset[str] = frozenset()
) -> bool:
    """Whether ``sdlc/<run_id>/<rest>`` is this run's: not when a run whose id continues this
    one's (``a`` and ``a/b``) has marked it as its own, here or (``elsewhere``) on origin."""
    parts = rest.split("/")
    return not any(
        _marker_ref(other) in elsewhere
        or _git(["rev-parse", "--verify", "--quiet", _marker_ref(other)], repo).returncode == 0
        for other in (f"{run_id}/{'/'.join(parts[:i])}" for i in range(1, len(parts)))
    )


def _archive_local(repo: str, run_id: str, key: str, report: StaleBranchesReport) -> None:
    prefix = f"refs/heads/sdlc/{run_id}/"
    out = _checked(repo, ["for-each-ref", "--format=%(refname)", prefix], "git for-each-ref failed")
    stale = [ref for ref in out.splitlines() if _of_this_run(repo, run_id, ref[len(prefix) :])]
    held = {ref: path for ref, path in _worktrees_of(repo).items() if ref in stale}
    root = os.path.realpath(_worktrees_root())
    for ref, path in held.items():
        if os.path.commonpath([root, os.path.realpath(path)]) != root:
            raise ApplicationError(
                f"{ref} of an earlier attempt is checked out at {path!r}, outside the worktrees "
                "root: switch that checkout to another branch, then restart",
                type="StaleBranchCheckedOut",
                non_retryable=True,
            )
    for ref in stale:
        if ref in held:
            _drop_worktree(repo, held[ref])
        sha = _checked(repo, ["rev-parse", ref], f"cannot read {ref}").strip()
        archive = f"{ARCHIVE_REFS}/{key}/{sha[:12]}/{ref[len(prefix) :]}"
        _checked(repo, ["update-ref", archive, sha], f"cannot archive {ref}")
        _checked(repo, ["update-ref", "-d", ref, sha], f"cannot remove {ref}")
        report.archived.append(ref.removeprefix("refs/heads/"))
        _log.warning("restart: branch %s (%s) archived as %s", ref, sha, archive)


def _drop_worktree(repo: str, path: str) -> None:
    """Remove a dead attempt's worktree, first committing what it had not committed."""
    if os.path.isdir(path):
        status = _checked(path, ["status", "--porcelain"], f"git status failed in {path}")
        if status.strip():
            _checked(path, ["add", "-A"], f"git add failed in {path}")
            _checked(
                path,
                [
                    "-c",
                    "user.name=sdlc",
                    "-c",
                    "user.email=sdlc@localhost",
                    "commit",
                    "--no-verify",
                    "-m",
                    "sdlc: uncommitted work of a restarted run",
                ],
                f"cannot keep the uncommitted work in {path}",
            )
    _git(["worktree", "unlock", path], repo)  # fails on an unlocked one, which is fine
    if os.path.isdir(path):
        _checked(repo, ["worktree", "remove", "--force", path], f"cannot remove {path}")
    else:
        _checked(repo, ["worktree", "prune"], "git worktree prune failed")


def _archive_origin(repo: str, run_id: str, key: str, report: StaleBranchesReport) -> None:
    if _git(["remote", "get-url", "origin"], repo).returncode != 0:
        return
    from ..sandbox.checkpoint import checkpoint_branch  # it imports this package's git

    checkpoints = f"refs/heads/{checkpoint_branch(run_id, 'x').rsplit('/', 1)[0]}/"
    prefixes = (f"refs/heads/sdlc/{run_id}/", checkpoints)
    listed = _checked(
        repo, [*SAFE, "ls-remote", "--heads", "origin"], "cannot list origin's branches"
    )
    marked = _checked(
        repo, [*SAFE, "ls-remote", "origin", f"{ATTEMPT_REFS}/*"], "cannot list origin's markers"
    )
    elsewhere = frozenset(line.partition("\t")[2] for line in marked.splitlines())
    for line in listed.splitlines():
        sha, _, ref = line.partition("\t")
        prefix = next((p for p in prefixes if ref.startswith(p)), None)
        if prefix is None or not _of_this_run(repo, run_id, ref[len(prefix) :], elsewhere):
            continue
        archive = f"{ARCHIVE_REFS}/{key}/origin/{sha[:12]}/{ref.removeprefix('refs/heads/')}"
        _checked(
            repo, [*SAFE, "fetch", "--quiet", "origin", f"+{ref}:{archive}"], f"cannot keep {ref}"
        )
        # The lease: a branch that moved since it was listed is not the one that was kept.
        _checked(
            repo,
            [*SAFE, "push", "--quiet", f"--force-with-lease={ref}:{sha}", "origin", f":{ref}"],
            f"cannot delete {ref} on origin",
        )
        name = ref.removeprefix("refs/heads/")
        report.removed_on_origin.append(name)
        if prefix == checkpoints:
            report.removed_checkpoints.append(name)
        _log.warning(
            "restart: origin branch %s (was %s) removed, kept as %s; an open pull request "
            "from it is closed",
            name,
            sha,
            archive,
        )


def _local_owner(repo: str, marker: str) -> str | None:
    seen = _git(["cat-file", "blob", marker], repo)
    return seen.stdout.strip() if seen.returncode == 0 else None


def _origin_owner(repo: str, marker: str) -> str | None:
    if not has_origin(repo) or not on_origin(repo, marker):
        return None
    held = marker.replace(ATTEMPT_REFS, f"{ATTEMPT_REFS}-origin")
    _checked(repo, [*SAFE, "fetch", "--quiet", "origin", f"+{marker}:{held}"], "cannot read it")
    return _checked(repo, ["cat-file", "blob", held], "cannot read it").strip()


def _write_marker(repo: str, marker: str, execution_id: str) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as handle:
        handle.write(execution_id)
    try:
        blob = _checked(repo, ["hash-object", "-w", handle.name], "cannot mark").strip()
        _checked(repo, ["update-ref", marker, blob], "cannot mark the attempt")
    finally:
        os.unlink(handle.name)


def _cleanup_stale_branches(inp: StaleBranchesInput) -> StaleBranchesReport:
    """What an earlier execution under this run id left, moved out of the branches' way
    (FR-PLT-026). The marker says which execution owns them: a retry finds its own. This host's
    branches and origin's are judged each by its own marker (027 T221): a retry on another host,
    or after a marker that never reached origin, must neither keep stale branches here nor
    remove the run's own there."""
    from ..sandbox.checkpoint import checkpoint_branch

    report = StaleBranchesReport()
    key = checkpoint_branch(inp.run_id, "x").split("/")[1]
    marker = _marker_ref(inp.run_id)
    here = _local_owner(inp.repo_path, marker) == inp.execution_id
    travels = has_origin(inp.repo_path)
    there = not travels or _origin_owner(inp.repo_path, marker) == inp.execution_id
    if here and there:
        return report
    if not here:
        _git(["worktree", "prune"], inp.repo_path)
        _archive_local(inp.repo_path, inp.run_id, key, report)
    if not there:
        _archive_origin(inp.repo_path, inp.run_id, key, report)
    _write_marker(inp.repo_path, marker, inp.execution_id)
    if not there:
        # the marker travels: another host must not take this execution for a restart and
        # remove the run's branches. It is no run branch, so it is replaced.
        _checked(
            inp.repo_path,
            [*SAFE, "push", "--quiet", "--force", "origin", f"{marker}:{marker}"],
            "cannot mark the attempt on origin",
        )
    return report


def adopt_run(repo: str, run_id: str) -> None:
    """For a host other than the one that set the run up (027 T221): where origin says the
    branches belong to this execution and this host's still belong to an earlier one, archive this
    host's before anything is fetched over, or pushed from, them. Nothing on origin changes."""
    try:
        execution_id = activity.info().workflow_run_id
    except RuntimeError:
        return  # a direct call: there is no execution to tell apart
    marker = _marker_ref(run_id)
    if not execution_id or _local_owner(repo, marker) == execution_id:
        return
    if _origin_owner(repo, marker) != execution_id:
        return
    from ..sandbox.checkpoint import checkpoint_branch

    key = checkpoint_branch(run_id, "x").split("/")[1]
    _git(["worktree", "prune"], repo)
    _archive_local(repo, run_id, key, StaleBranchesReport())
    _write_marker(repo, marker, execution_id)


@activity.defn
async def cleanup_stale_branches(inp: StaleBranchesInput) -> StaleBranchesReport:
    async with heartbeat_while(activity.heartbeat):
        return await asyncio.to_thread(_cleanup_stale_branches, inp)


def _setup_integration_branch(inp: IntegrationInput) -> IntegrationHandle:
    """Create sdlc/<run>/integration from base in its own worktree;
    return its head SHA + worktree path. Task worktrees branch from this
    head; the merge stage reuses the worktree path.
    Idempotent across Temporal retries (see ``_ensure_worktree``).

    The returned ``worktree_path`` may differ from the canonical
    ``<root>/<run>/integration`` if a persistent Windows lock forced a
    fallback to ``<root>/<run>/integration.N``; the workflow treats the
    returned path as authoritative."""
    branch = integration_branch_for(inp.run_id)
    path = os.path.join(_worktrees_root(), inp.run_id, "integration")
    sync_branch(inp.repo_path, branch)  # a retry, or another host: take it, never cut it again
    actual = _ensure_worktree(inp.repo_path, branch, path, inp.base_branch)
    push_branch(inp.repo_path, branch)
    head = _git(["rev-parse", "HEAD"], actual).stdout.strip()
    return IntegrationHandle(
        head_sha=head, worktree_path=actual, origin_url=origin_url(inp.repo_path)
    )


@activity.defn
async def setup_integration_branch(inp: IntegrationInput) -> IntegrationHandle:
    """O2 (T224): the blocking body runs in a thread under `heartbeat_while`,
    so the 30 s heartbeat bound measures a dead worker, not a slow git call."""
    current = profile()
    origin = getattr(inp, "origin_url", None)
    if origin:
        async with heartbeat_while(activity.heartbeat):
            await asyncio.to_thread(clone_and_update, inp.repo_path, origin, inp.base_branch)
    if current != DEV and not has_origin(inp.repo_path):
        # before anything is written: a run that cannot move between hosts does not start
        raise ApplicationError(
            f"profile {current!r} needs an origin remote in {inp.repo_path!r}: a run's branches "
            "travel through it",
            type="NoOrigin",
            non_retryable=True,
        )
    try:
        execution_id = activity.info().workflow_run_id
    except RuntimeError:
        execution_id = None  # a direct call: there is no execution to tell apart
    async with heartbeat_while(activity.heartbeat):
        if execution_id:
            await cleanup_stale_branches(
                StaleBranchesInput(inp.repo_path, inp.run_id, execution_id)
            )
        return await asyncio.to_thread(_setup_integration_branch, inp)


@dataclass
class MergeInput:
    repo_path: str
    run_id: str
    task_branch: str
    # Authoritative integration worktree path, as handed back by
    # setup_integration_branch (IntegrationHandle.worktree_path). Required
    # to hit the right dir when setup fell back to integration.N — see
    # merge_into_integration. Optional only for Temporal replay safety:
    # histories recorded before this field existed deserialize without it,
    # and we fall back to the canonical path (the pre-fix behavior).
    integration_path: str | None = None
    origin_url: str | None = None  # 027 T221: re-make this host's clone and branches from it


@dataclass
class MergeResult:
    merged: bool
    conflict: bool
    integration_head: str


def _merge_into_integration(inp: MergeInput) -> MergeResult:
    # The blocking body of `merge_into_integration` (T224): sync git
    # subprocesses run in a worker thread under `heartbeat_while`.
    """Merge a completed task branch into the run's integration branch.
    A merge conflict = a falsified `overlaps` declaration (Finding #1):
    abort cleanly and report it so the caller serializes/escalates.

    The integration worktree path is taken from ``inp.integration_path``
    (the authoritative path returned by setup_integration_branch) — NOT
    recomputed from run_id. setup may have fallen back to
    ``<root>/<run>/integration.N`` if the canonical path was CWD-locked
    on Windows; recomputing the canonical path here would then point at
    a cleared/nonexistent dir and raise ``NotADirectoryError``
    (WinError 267) inside ``subprocess.run``. Falls back to the
    canonical path only for replay of histories recorded before this
    field existed."""
    ipath = inp.integration_path or os.path.join(_worktrees_root(), inp.run_id, "integration")
    integration = integration_branch_for(inp.run_id)
    if inp.origin_url:
        source = CheckoutSource(
            repo_path=inp.repo_path, origin_url=inp.origin_url, branch=integration
        )
        ensure_clone(inp.repo_path, inp.origin_url)
        adopt_run(inp.repo_path, inp.run_id)
        ipath = ensure_checkout(source, ipath)
        sync_branch(inp.repo_path, inp.task_branch)
    before = _git(["rev-parse", "HEAD"], ipath).stdout.strip()
    merge = _git(["merge", "--no-ff", "-m", f"merge {inp.task_branch}", inp.task_branch], ipath)
    if merge.returncode != 0:
        # Distinguish a real conflict from an infra/config failure via the
        # git index's unmerged entries (locale-independent) — must be read
        # BEFORE `merge --abort`, which clears the unmerged state.
        unmerged = _git(["ls-files", "--unmerged"], ipath).stdout
        _git(["merge", "--abort"], ipath)
        if not unmerged.strip():
            raise RuntimeError(f"git merge failed (not a conflict): {merge.stderr.strip()}")
        head = _git(["rev-parse", "HEAD"], ipath).stdout.strip()
        return MergeResult(merged=False, conflict=True, integration_head=head)
    head = _git(["rev-parse", "HEAD"], ipath).stdout.strip()
    if inp.origin_url:
        try:
            push_branch(inp.repo_path, integration)
        except ApplicationError:
            # our own unpublished merge: undone, so the retry starts from what origin has
            _git(["reset", "--quiet", "--hard", before], ipath)
            raise
    return MergeResult(merged=True, conflict=False, integration_head=head)


@activity.defn
async def merge_into_integration(inp: MergeInput) -> MergeResult:
    """O2 (T224): the blocking body runs in a thread under `heartbeat_while`,
    so the 30 s heartbeat bound measures a dead worker, not a slow merge."""
    async with heartbeat_while(activity.heartbeat):
        return await asyncio.to_thread(_merge_into_integration, inp)


@dataclass
class VerifyBranchInput:
    repo_path: str
    base_sha: str  # the commit the baseline triage pinned
    tidyup_id: str  # the TidyUpWorkflow's id -- makes the ref unique
    branches: list[str]  # fix-run integration branches, in accepted order


@dataclass
class VerifyResult:
    ref: str
    head_sha: str
    merged: list[str]
    conflicted: list[str]


@activity.defn
async def build_verification_branch(inp: VerifyBranchInput) -> VerifyResult:
    """E-44 D6: the tree the after-triage measures.

    open_pull_request OPENS PRs; it does not merge them, so re-triaging the
    base branch would measure a tree containing none of the fixes. This builds
    the 'if you merged all of these' tree instead: a local branch off the
    pinned commit with every successful fix branch merged into it.

    Built in a WORKTREE under SDLC_WORKTREES_ROOT, never in the operator's
    checkout. Two reasons, both load-bearing:

      - ``_git`` does not ``check=True``, so a checkout that fails on a dirty
        working tree is silent. Operating in the operator's repo would then
        merge fix branches into whatever HEAD is on -- their main -- and
        return a clean-looking success. That is NG5 violated by the one
        component whose docstring says "local only".
      - Even on the happy path, merging in the operator's repo leaves it
        checked out on the verify branch with fix-branch files in the working
        tree. Every other git activity in this file works in a worktree for
        this reason.

    Local only -- never pushed. Delivery stays PR-only until FR-1003/E-59.

    A conflict between two fix branches is a RESULT, not a failure: the merge
    is aborted, the branch is recorded in `conflicted`, and the remaining
    branches still merge. compute_delta then marks that identity UNVERIFIABLE
    rather than PERSISTED (D5 rule 3).

    Idempotent: Temporal retries activities. ``_ensure_worktree`` reuses a
    surviving worktree, so the head is reset to ``base_sha`` before the merges
    replay -- a retry never compounds onto a half-built tree.
    """
    ref = f"sdlc/tidyup-verify/{inp.tidyup_id}"
    wt_path = os.path.join(_worktrees_root(), inp.tidyup_id, "verify")
    worktree = _ensure_worktree(inp.repo_path, ref, wt_path, inp.base_sha)

    # Replay-safe: a Temporal retry reuses the worktree but must re-merge from
    # base_sha. reset --hard is safe here because this worktree is disposable
    # (no operator data lives in it). Checked explicitly: _git does not raise.
    reset = _git(["reset", "--hard", inp.base_sha], worktree)
    if reset.returncode != 0:
        raise RuntimeError(
            f"git reset to base_sha {inp.base_sha} failed: "
            f"{reset.stderr.strip() or reset.stdout.strip()}"
        )

    merged: list[str] = []
    conflicted: list[str] = []
    for branch in inp.branches:
        result = _git(["merge", "--no-ff", "-m", f"tidy-up: {branch}", branch], worktree)
        if result.returncode == 0:
            merged.append(branch)
            continue
        # Distinguish a real conflict from an infra failure via the index's
        # unmerged entries (locale-independent), and read it BEFORE
        # `merge --abort`, which clears the unmerged state. Same reasoning as
        # merge_into_integration.
        unmerged = _git(["ls-files", "--unmerged"], worktree).stdout
        _git(["merge", "--abort"], worktree)
        if not unmerged.strip():
            raise RuntimeError(
                f"git merge of {branch} failed (not a conflict): {result.stderr.strip()}"
            )
        conflicted.append(branch)

    head = _git(["rev-parse", "HEAD"], worktree).stdout.strip()
    return VerifyResult(ref=ref, head_sha=head, merged=merged, conflicted=conflicted)


# The provisioned per-worktree venv (stages/qa/activities.py _VENV_DIR_NAME).
# Kept across resets: re-provisioning it is the expensive part of a retry.
_KEEP_ON_CLEAN = ".sdlc-venv"


@dataclass
class BaseWorktreeInput:
    integration_wt: str  # any worktree of the repository; git worktree add runs here
    run_id: str
    base_sha: str  # the run's _base_sha, pinned at setup (DS2)
    source: CheckoutSource | None = None


@dataclass
class BaseWorktree:
    path: str | None  # None = could not materialize; `reason` says why
    reason: str = ""


def materialize_base(repo_wt: str, base_sha: str, dest: str) -> BaseWorktree:
    """026 T015: prepare_base_worktree's body, destination-taking, so the
    per-task lint can materialize its own sibling base (FR-010) without the
    merge activity. Same contract as the activity: never raises on a git
    failure (the caller decides fail-closed semantics), idempotent across
    retries (a live worktree at dest is reset to base_sha and cleaned,
    keeping the provisioned venv), never pushed, never the operator's
    checkout.
    """
    want = _git(["rev-parse", "--verify", "--quiet", f"{base_sha}^{{commit}}"], repo_wt)
    if want.returncode != 0:
        return BaseWorktree(None, f"base_sha {base_sha!r} does not resolve to a commit")
    sha = want.stdout.strip()
    root = dest
    for cand in [root] + [f"{root}.{i}" for i in range(1, 8)]:
        cand = os.path.normpath(cand)
        live = (
            os.path.isdir(cand)
            and _git(["rev-parse", "--is-inside-work-tree"], cand).returncode == 0
        )
        if not live:
            if os.path.exists(cand):
                try:
                    _clear_worktree_dir(repo_wt, cand)
                except OSError:
                    continue  # Windows CWD lock: try the next candidate
            add = _git(["worktree", "add", "--detach", cand, sha], repo_wt)
            if add.returncode != 0:
                return BaseWorktree(
                    None,
                    f"git worktree add failed: {add.stderr.strip() or add.stdout.strip()}",
                )
        for args in (
            ["checkout", "--detach", "--force", sha],
            ["reset", "--hard", sha],
            ["clean", "-fd", "-e", _KEEP_ON_CLEAN],
        ):
            r = _git(args, cand)
            if r.returncode != 0:
                err = r.stderr.strip() or r.stdout.strip()
                return BaseWorktree(None, f"git {args[0]} failed in the base worktree: {err}")
        if _git(["rev-parse", "HEAD"], cand).stdout.strip() != sha:
            return BaseWorktree(None, "base worktree HEAD does not match base_sha after reset")
        return BaseWorktree(cand)
    return BaseWorktree(None, f"could not clear or create a base worktree near {root}")


def _prepare_base_worktree(inp: BaseWorktreeInput) -> BaseWorktree:
    """DS2/DS3: a disposable DETACHED worktree at the pinned base commit.

    Never raises on a git failure: the merge gate must fail CLOSED on an
    unmaterializable base (DS7), which it does by handing path=None to the
    scoped activities, which then report NOT_COLLECTED. Raising would instead
    fail the whole workflow. Idempotent across retries: a live worktree is
    reset to base_sha and cleaned (keeping the provisioned venv), the
    build_verification_branch pattern. Never pushed; never the operator's
    checkout.
    """
    if not inp.base_sha:
        return BaseWorktree(None, "no pinned base_sha was supplied to the merge gate")
    root = os.path.join(_worktrees_root(), inp.run_id or "local", "base")
    integration_wt = ensure_checkout(inp.source, inp.integration_wt)
    return materialize_base(integration_wt, inp.base_sha, root)


@activity.defn
async def prepare_base_worktree(inp: BaseWorktreeInput) -> BaseWorktree:
    """O2 (T233): the blocking body runs in a thread under `heartbeat_while`,
    so the 30 s heartbeat bound measures a dead worker, not a slow git call."""
    async with heartbeat_while(activity.heartbeat):
        return await asyncio.to_thread(_prepare_base_worktree, inp)


@activity.defn
async def is_ancestor(repo_path: str, ancestor: str, descendant: str) -> bool:
    """Read-only ancestry check (023b R8): ``git merge-base --is-ancestor``,
    exit codes mapped 0 → True, 1 → False, anything else raises. Mutates
    nothing, so the loop's closure check (B-FR-008) stays inside the
    S/vcs/ write boundary."""
    proc = _git(["merge-base", "--is-ancestor", ancestor, descendant], repo_path)
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    raise RuntimeError(
        f"git merge-base --is-ancestor {ancestor} {descendant} failed "
        f"(rc={proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
    )


@activity.defn
async def remove_verification_tree(repo_path: str, key: str) -> None:
    """Remove one verification attempt's leftovers (023b R4): the verify
    worktree ``<worktrees_root>/<key>/verify`` and the ref
    ``sdlc/tidyup-verify/<key>``. Idempotent and never raises out: a
    missing tree or ref is simply nothing to do, mirroring
    cleanup_run_dir's tolerance (vcs/worktree.py)."""
    path = os.path.join(_worktrees_root(), key, "verify")
    if os.path.isdir(path):
        try:
            _clear_worktree_dir(repo_path, path)
        except OSError:
            pass  # as unremovable as cleanup_run_dir's tolerance allows
    else:
        subprocess.run(
            ["git", "worktree", "prune"], cwd=repo_path, capture_output=True, check=False
        )
    ref = f"refs/heads/sdlc/tidyup-verify/{key}"
    subprocess.run(
        ["git", "update-ref", "-d", ref], cwd=repo_path, capture_output=True, check=False
    )
