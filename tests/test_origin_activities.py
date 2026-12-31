"""027 CR-P3-05 §3 (signed): the activities clone a run's repository from its origin and take
the base branch forward, with a real local bare origin.

The contract is .workspace/tmp/be4/cr05/contract.md, item 3. `classify_repo` (stage context) and
`setup_integration_branch` (vcs) take an optional `origin_url`: given one, the clone is made where
the path holds none and base_branch is taken forward from origin (vcs/checkout.sync_branch), so a
reused clone is never stale. `ensure_clone` must be safe when two runs clone at once: the clone is
made aside and renamed into place, and a failed clone leaves nothing at the path.

The origin is a bare repository on this machine (`file`-style path), which the activities take as
the origin url: the url rules of the engine (r12-r16 in tests/graph_workflow) are not re-checked
here. The git fixtures are tests/conftest.py's `git_repo` and `run_git`.
"""

from __future__ import annotations

import asyncio
import os
import threading
from pathlib import Path

import pytest

from tests.conftest import run_git

BRANCH = "main"


def _origin(git_repo: str, tmp_path: Path) -> Path:
    """A bare origin holding the seed repository's main."""
    origin = tmp_path / "origin.git"
    run_git(["init", "--bare", "-b", BRANCH, str(origin)], tmp_path)
    run_git(["push", str(origin), BRANCH], git_repo)
    return origin


def _advance(origin: Path, tmp_path: Path, name: str) -> str:
    """Push one more commit to origin's main from a scratch clone; the new head."""
    work = tmp_path / f"work-{name}"
    run_git(["clone", "--quiet", str(origin), str(work)], tmp_path)
    run_git(["config", "user.email", "t@t.co"], work)
    run_git(["config", "user.name", "sdlc-test"], work)
    (work / f"{name}.txt").write_text(f"{name}\n", encoding="utf-8")
    run_git(["add", "-A"], work)
    run_git(["commit", "-m", name], work)
    run_git(["push", "origin", BRANCH], work)
    return _head(origin)


def _head(repo: Path | str) -> str:
    return run_git(["rev-parse", f"{BRANCH}^{{commit}}"], repo).strip()


def _classify(repo_dir: Path, origin: Path | None):
    from sdlc.stages.context.activities import RepoProbeInput, classify_repo

    inp = RepoProbeInput(
        repo_dir=str(repo_dir),
        base_branch=BRANCH,
        **({"origin_url": str(origin)} if origin is not None else {}),
    )
    return asyncio.run(classify_repo(inp))


def _setup(repo_path: Path, origin: Path | None, run_id: str):
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    inp = IntegrationInput(
        repo_path=str(repo_path),
        run_id=run_id,
        base_branch=BRANCH,
        **({"origin_url": str(origin)} if origin is not None else {}),
    )
    return asyncio.run(setup_integration_branch(inp))


# --- classify_repo -------------------------------------------------------------------------------


def test_v01_classify_with_an_origin_makes_the_clone_and_observes_origins_main(git_repo, tmp_path):
    origin = _origin(git_repo, tmp_path)
    clone = tmp_path / "clones" / "run-v01"
    observed = _classify(clone, origin)
    assert observed.is_git_repo is True and observed.base_branch_resolves is True, observed
    assert observed.commit_sha == _head(origin), observed
    assert (clone / ".git").exists(), "the clone was not made where the path names"


def test_v02_a_reused_clone_takes_base_branch_forward_from_origin(git_repo, tmp_path):
    origin = _origin(git_repo, tmp_path)
    clone = tmp_path / "clones" / "run-v02"
    initial = _head(origin)
    first = _classify(clone, origin)
    assert first.commit_sha == initial, first
    moved = _advance(origin, tmp_path, "moved")
    second = _classify(clone, origin)
    assert second.commit_sha == moved, "a reused clone read the stale branch"


def test_v03_classify_without_an_origin_reads_a_local_repository_as_before(git_repo):
    observed = _classify(Path(git_repo), None)
    assert observed.is_git_repo is True and observed.base_branch_resolves is True, observed
    assert observed.commit_sha == _head(git_repo), observed


# --- setup_integration_branch --------------------------------------------------------------------


def test_v04_setup_with_an_origin_cuts_the_integration_branch_from_origins_head(git_repo, tmp_path):
    origin = _origin(git_repo, tmp_path)
    clone = tmp_path / "clones" / "run-v04"
    handle = _setup(clone, origin, "run-v04")
    assert handle.head_sha == _head(origin), handle
    assert Path(handle.worktree_path).is_dir(), handle.worktree_path
    assert handle.origin_url == str(origin), handle


def test_v05_setup_with_an_origin_names_the_run_integration_branch_in_its_clone(git_repo, tmp_path):
    from sdlc.vcs.integration import integration_branch_for

    origin = _origin(git_repo, tmp_path)
    clone = tmp_path / "clones" / "run-v05"
    _setup(clone, origin, "run-v05")
    branch = integration_branch_for("run-v05")
    assert run_git(["rev-parse", "--verify", branch], clone).strip()


# --- ensure_clone: concurrent and failed clones --------------------------------------------------


def test_v06_two_runs_cloning_at_once_both_succeed_and_leave_one_clean_repository(
    git_repo, tmp_path
):
    from sdlc.vcs.checkout import ensure_clone

    origin = _origin(git_repo, tmp_path)
    parent = tmp_path / "shared"
    target = parent / "run-v06"
    errors: list[BaseException] = []
    barrier = threading.Barrier(4)

    def clone_it() -> None:
        try:
            barrier.wait()
            ensure_clone(str(target), str(origin))
        except BaseException as error:  # collected: the row reports every one
            errors.append(error)

    threads = [threading.Thread(target=clone_it) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    assert errors == [], [f"{type(error).__name__}: {error}" for error in errors]
    assert run_git(["rev-parse", "--git-dir"], target).strip()
    assert _head(target) == _head(origin)
    assert sorted(os.listdir(parent)) == ["run-v06"], os.listdir(parent)


def test_v07_a_clone_that_fails_leaves_nothing_at_its_path(tmp_path):
    from temporalio.exceptions import ApplicationError

    from sdlc.vcs.checkout import ensure_clone

    target = tmp_path / "clones" / "run-v07"
    with pytest.raises(ApplicationError):
        ensure_clone(str(target), str(tmp_path / "no-such-origin.git"))
    assert not target.exists(), "a failed clone left a path that reads as exists-and-not-a-repo"
