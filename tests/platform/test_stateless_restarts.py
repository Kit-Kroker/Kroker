"""027 T221 (be4) review blockers: a restart on another host never takes a run's branches apart.

Real git, two hosts, as ``test_stateless_activities_chaos.py`` does: host A and host B
are two clones
of one bare origin, each with its own SDLC_WORKTREES_ROOT. The rows cover three things a restart
must not get wrong once the attempt's marker travels through the origin.

1. A run whose id continues another's (``a`` and ``a/b``) is never archived off the origin by the
   shorter run's setup: ``sdlc/a/b/*`` belongs to ``a/b`` even on a host that never saw its marker.
2. A marker push the origin refuses once is not lost: the retry ends with the origin holding this
   execution's marker, and a later retry on another host keeps the run's origin branches.
3. A restart on host B makes host A's stale branches (from the earlier execution, with commits)
   archived locally. Host A's new execution then works on the new execution's branches: nothing
   stale is pushed to the origin, and no step fails with BranchDiverged.

Every row here is RED until the fix lands, and each one fails for the reason the fix is missing,
not on a scaffold error: the scaffold is plain git, and each row checks its preconditions before
the step under test. Calls are bounded by a thread timeout, so a hung git process fails the row.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import inspect
import os
import subprocess
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from tests.conftest import run_git

RUN = "run-1"
INTEGRATION = f"sdlc/{RUN}/integration"
TASK = f"sdlc/{RUN}/A"
EXEC1 = "exec-1"  # the execution that ran first
EXEC2 = "exec-2"  # the restart of the same run id
BOUND_SECONDS = 60


# ------------------------------------------------------------------------------ fixtures


@dataclass(frozen=True)
class Host:
    repo: str  # this host's base clone at the run's repo path
    root: str  # this host's SDLC_WORKTREES_ROOT


@dataclass(frozen=True)
class Hosts:
    a: Host
    b: Host
    origin: Path  # the bare origin both clones point at


def _identify(path: Path | str) -> None:
    run_git(["config", "user.email", "t@t.co"], path)
    run_git(["config", "user.name", "sdlc-test"], path)


def _clone(tmp: Path, name: str, origin: Path) -> Host:
    base = tmp / name
    base.mkdir()
    repo = base / "repo"
    run_git(["clone", "-q", str(origin), str(repo)], base)
    _identify(repo)
    return Host(repo=str(repo), root=str(base / "wt"))


@pytest.fixture(autouse=True)
def _artifacts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    monkeypatch.delenv("KROKER_PROFILE", raising=False)


@pytest.fixture
def hosts(tmp_path: Path) -> Hosts:
    """A bare origin with main on it, and two clones of it: host A and host B."""
    origin = tmp_path / "origin.git"
    run_git(["init", "--bare", "-q", "-b", "main", str(origin)], tmp_path)
    seed = tmp_path / "seed"
    run_git(["init", "-q", "-b", "main", str(seed)], tmp_path)
    _identify(seed)
    (seed / "README.md").write_text("seed\n", encoding="utf-8")
    run_git(["add", "-A"], seed)
    run_git(["commit", "-qm", "seed"], seed)
    run_git(["push", "-q", str(origin), "main"], seed)
    return Hosts(
        a=_clone(tmp_path, "hostA", origin), b=_clone(tmp_path, "hostB", origin), origin=origin
    )


@pytest.fixture
def prod(monkeypatch: pytest.MonkeyPatch) -> None:
    """A prod run: the integration branch and the run's markers travel through the origin."""
    monkeypatch.setenv("KROKER_PROFILE", "prod")


@contextlib.contextmanager
def _rooted(root: str) -> Iterator[None]:
    previous = os.environ.get("SDLC_WORKTREES_ROOT")
    os.environ["SDLC_WORKTREES_ROOT"] = root
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("SDLC_WORKTREES_ROOT", None)
        else:
            os.environ["SDLC_WORKTREES_ROOT"] = previous


def _as(host: Host, fn: Callable[..., Any], inp: Any, *, execution: str) -> Any:
    """Calls an activity on ``host`` under ActivityEnvironment, as execution ``execution``."""
    with _rooted(host.root):
        env = ActivityEnvironment()
        env.info = dataclasses.replace(
            ActivityEnvironment.default_info(), workflow_run_id=execution
        )
        out = env.run(fn, inp)
        return asyncio.run(out) if inspect.isawaitable(out) else out


def _bounded(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Runs one call on a worker thread; a call still running after the bound fails the row."""
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(fn, *args, **kwargs)
    try:
        return future.result(timeout=BOUND_SECONDS)
    except FutureTimeout:
        pytest.fail(f"{getattr(fn, '__name__', fn)} did not return within {BOUND_SECONDS}s")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _setup(host: Host, run_id: str, execution: str) -> Any:
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    inp = IntegrationInput(repo_path=host.repo, run_id=run_id, base_branch="main")
    return _bounded(_as, host, setup_integration_branch, inp, execution=execution)


# ------------------------------------------------------------------------------ git helpers


def _head(path: str | Path, rev: str = "HEAD") -> str:
    return run_git(["rev-parse", rev], path).strip()


def _sha_of(cwd: str | Path, ref: str, *git_args: str) -> str | None:
    done = subprocess.run(
        ["git", *git_args, "rev-parse", "-q", "--verify", ref],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )
    return done.stdout.strip() if done.returncode == 0 else None


def _origin_branch(origin: Path, branch: str) -> str | None:
    return _sha_of(origin.parent, f"refs/heads/{branch}", "--git-dir", str(origin))


def _commit(path: str | Path, name: str, text: str) -> str:
    (Path(path) / name).write_text(text, encoding="utf-8")
    run_git(["add", "-A"], path)
    run_git(["commit", "-qm", f"work on {name}"], path)
    return _head(path)


def _key(run_id: str) -> str:
    """The marker's name component for a run id, as the stale-branch cleanup derives it."""
    from sdlc.sandbox.checkpoint import checkpoint_branch

    return checkpoint_branch(run_id, "x").split("/")[1]


def _origin_marker(origin: Path, run_id: str) -> str | None:
    """The execution the origin's attempt marker for ``run_id`` names, or None when absent."""
    done = subprocess.run(
        ["git", "--git-dir", str(origin), "cat-file", "blob", f"refs/sdlc/attempts/{_key(run_id)}"],
        capture_output=True,
        text=True,
    )
    return done.stdout.strip() if done.returncode == 0 else None


def _integration_path(host: Host, run_id: str = RUN) -> str:
    return os.path.join(host.root, run_id, "integration")


def _task_path(host: Host, task: str = "A") -> str:
    return os.path.join(host.root, RUN, task)


def _reject_refs_sdlc_while_flagged(origin: Path) -> Path:
    """A pre-receive hook: while the returned flag file exists, the origin refuses every push to
    ``refs/sdlc/*`` (the attempt markers). Removing the flag lets the next push through."""
    flag = origin / "reject-sdlc"
    hook = origin / "hooks" / "pre-receive"
    hook.write_text(
        "#!/bin/sh\n"
        f'if [ -e "{flag}" ]; then\n'
        "  while read old new ref; do\n"
        '    case "$ref" in refs/sdlc/*) echo "refused for the test: $ref" >&2; exit 1;; esac\n'
        "  done\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    hook.chmod(0o755)
    return flag


# --------------------------------------- a shorter run id never takes a longer one's branches


def test_a_setup_of_run_a_leaves_the_origin_branches_of_run_a_b(hosts: Hosts, prod: None) -> None:
    """Run ``a/b`` is set up on host A: its integration branch and marker are on the origin, and
    a task branch of its own. Host B then sets up run ``a``. The branches of ``a/b`` are not run
    ``a``'s, so the origin keeps them exactly as they were."""
    _setup(hosts.a, "a/b", "exec-ab")
    ab_integration = "sdlc/a/b/integration"
    ab_task = "sdlc/a/b/A"
    run_git(["push", "-q", "origin", f"{ab_integration}:{ab_task}"], hosts.a.repo)
    before = {b: _origin_branch(hosts.origin, b) for b in (ab_integration, ab_task)}
    assert all(before.values()), before

    _setup(hosts.b, "a", "exec-a")

    after = {b: _origin_branch(hosts.origin, b) for b in (ab_integration, ab_task)}
    assert after == before, (before, after)


# ---------------------------------- a refused marker push is retried until the origin holds it


def _first_attempt_refused_marker(hosts: Hosts, marker_flag: Path) -> None:
    """Host A's first setup under EXEC1 is refused: the origin rejects the marker push once."""
    marker_flag.write_text("refuse\n", encoding="utf-8")
    with pytest.raises(ApplicationError):
        _setup(hosts.a, RUN, EXEC1)
    assert _origin_marker(hosts.origin, RUN) is None  # the origin never got the marker
    marker_flag.unlink()


def test_a_refused_marker_push_is_retried_until_origin_holds_this_execution(
    hosts: Hosts, prod: None
) -> None:
    """After the one refusal the retry must push the marker: the origin then names EXEC1. Today
    the local marker written before the push makes the retry return early, so it never pushes."""
    flag = _reject_refs_sdlc_while_flagged(hosts.origin)
    _first_attempt_refused_marker(hosts, flag)

    _setup(hosts.a, RUN, EXEC1)
    assert _origin_marker(hosts.origin, RUN) == EXEC1


def test_a_later_retry_on_host_b_keeps_the_run_origin_branches(hosts: Hosts, prod: None) -> None:
    """After the refused marker push and the retry on host A, host B retries EXEC1 too. The
    origin already holds the run's integration branch with A's work; B must keep it, not archive
    it away and cut it again from main."""
    flag = _reject_refs_sdlc_while_flagged(hosts.origin)
    _first_attempt_refused_marker(hosts, flag)
    handle = _setup(hosts.a, RUN, EXEC1)
    _commit(handle.worktree_path, "merged.txt", "a merge on host A\n")
    run_git(["push", "-q", "origin", INTEGRATION], handle.worktree_path)
    kept = _origin_branch(hosts.origin, INTEGRATION)
    assert kept != _head(hosts.a.repo, "main")

    _setup(hosts.b, RUN, EXEC1)

    assert _origin_branch(hosts.origin, INTEGRATION) == kept
    assert _origin_marker(hosts.origin, RUN) == EXEC1


# ------------------------------- a restart on host B leaves host A's stale branches local only


def test_a_restart_on_host_b_archives_host_as_stale_branches_locally_and_never_diverges(
    hosts: Hosts, prod: None
) -> None:
    """EXEC1 ran on A and left local branches with a commit that never reached the origin. A
    restart (EXEC2) sets up on B and works there. A then sets up EXEC2, creates the task worktree
    and merges, all on EXEC2's branches. A's stale commit is archived locally, is never pushed onto
    the origin, and no step fails with BranchDiverged."""
    from sdlc.vcs.integration import MergeInput, merge_into_integration
    from sdlc.vcs.worktree import WorktreeInput, create_worktree

    first = _setup(hosts.a, RUN, EXEC1)
    stale = _commit(first.worktree_path, "stale.txt", "EXEC1 work that never left A\n")
    run_git(["branch", TASK, stale], hosts.a.repo)
    assert _origin_branch(hosts.origin, INTEGRATION) == first.head_sha

    restarted = _setup(hosts.b, RUN, EXEC2)
    task_b = _bounded(
        _as,
        hosts.b,
        create_worktree,
        WorktreeInput(
            repo_path=hosts.b.repo,
            run_id=RUN,
            task_id="A",
            from_ref=restarted.head_sha,
            origin_url=str(hosts.origin),
        ),
        execution=EXEC2,
    )
    task_head = _commit(task_b.path, "task.txt", "from task A under EXEC2\n")
    run_git(["push", "-q", "origin", TASK], task_b.path)
    origin_integration = _origin_branch(hosts.origin, INTEGRATION)
    assert origin_integration == restarted.head_sha
    assert _origin_branch(hosts.origin, TASK) == task_head

    on_a = _setup(hosts.a, RUN, EXEC2)

    assert _origin_branch(hosts.origin, INTEGRATION) == origin_integration
    assert _sha_of(hosts.a.repo, f"refs/heads/{TASK}") is None, "A's stale task branch survived"
    archived = run_git(
        ["for-each-ref", "--format=%(objectname)", "refs/sdlc-archive"], hosts.a.repo
    ).split()
    assert stale in archived, archived
    origin_history = run_git(["rev-list", "--all"], hosts.origin).split()
    assert stale not in origin_history, "A's stale EXEC1 commit reached the origin"
    assert _head(on_a.worktree_path) == origin_integration

    created = _bounded(
        _as,
        hosts.a,
        create_worktree,
        WorktreeInput(
            repo_path=hosts.a.repo,
            run_id=RUN,
            task_id="A",
            from_ref=on_a.head_sha,
            origin_url=str(hosts.origin),
        ),
        execution=EXEC2,
    )
    assert _head(created.path) == task_head, "A's worktree did not take EXEC2's task branch"

    merged = _bounded(
        _as,
        hosts.a,
        merge_into_integration,
        MergeInput(
            repo_path=hosts.a.repo,
            run_id=RUN,
            task_branch=TASK,
            integration_path=on_a.worktree_path,
            origin_url=str(hosts.origin),
        ),
        execution=EXEC2,
    )
    assert merged.merged is True and merged.conflict is False
    assert _origin_branch(hosts.origin, INTEGRATION) == merged.integration_head
    assert stale not in run_git(["rev-list", "--all"], hosts.origin).split()
