"""027 T211 (stage BE-4): a restart under the same id, round B (edge and chaos cases).

The contract is .workspace/tmp/be4/t211/contract.md; the happy path lives in test_restart_same_id.py
(round A). This file attacks the edges of the same cleanup: run ids that are prefixes of other run
ids (``a`` against ``a-1`` and ``a/b``); dirty worktrees (staged, modified, deleted, detached, and a
commit the repository refuses); a stale branch checked out outside the worktrees root (the main
checkout, and a sibling directory whose name merely starts with the root's); locked, detached and
prunable worktrees; an origin that is unreachable, refuses a delete, or is absent. Under the amended
rule every origin ``sdlc/<run>/*`` branch, integration included, is archived and then removed, with
a warning each; the warning and
the report; and a plain push after the restart.

Readings where the contract is silent, each stated where it is used:
- Work that cannot be archived is never lost: after any failure the work is on disk, or in an
  archive ref, or the call raised a retryable error. No failure removes a worktree it did not
  archive first.
- The marker ``refs/sdlc/attempts/<run>`` is written only after the cleanup completes. A cleanup
  that failed therefore leaves the marker naming the earlier execution, so a retry under the new
  execution still cleans.

Every test is RED until the feature lands: ``cleanup_stale_branches`` and ``removed_on_origin`` do
not exist yet, and setup_integration_branch does not clean. The sdlc modules are imported inside
the helpers and the tests, so each test stands on its own. The repository is a real git repo
(``git_repo``, with SDLC_WORKTREES_ROOT under tmp_path); the origin is a bare repository beside it;
the activities run under ``ActivityEnvironment`` with ``workflow_run_id`` set.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import logging
import os
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError

from tests.conftest import run_git

RUN = "run-1"
INTEGRATION = f"sdlc/{RUN}/integration"
MARKER = f"refs/sdlc/attempts/{RUN}"
EXEC1, EXEC2, EXEC9 = "exec-1", "exec-2", "exec-9"
CHECKPOINT = f"sdlc-checkpoint/{RUN}/A"


# ------------------------------------------------------------------------------ helpers


def _in_activity(fn: Any, inp: Any, execution_id: str) -> Any:
    """Calls an activity under ActivityEnvironment, as execution ``execution_id``."""
    from temporalio.testing import ActivityEnvironment

    env = ActivityEnvironment()
    env.info = dataclasses.replace(ActivityEnvironment.default_info(), workflow_run_id=execution_id)
    out = env.run(fn, inp)
    return asyncio.run(out) if inspect.isawaitable(out) else out


def _setup(repo: str, execution_id: str, run: str = RUN) -> Any:
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    inp = IntegrationInput(repo_path=repo, run_id=run, base_branch="main")
    return _in_activity(setup_integration_branch, inp, execution_id)


def _cleanup(repo: str, execution_id: str, run: str = RUN) -> Any:
    from sdlc.vcs.integration import StaleBranchesInput, cleanup_stale_branches

    inp = StaleBranchesInput(repo_path=repo, run_id=run, execution_id=execution_id)
    return _in_activity(cleanup_stale_branches, inp, execution_id)


def _head(path: str, rev: str = "HEAD") -> str:
    return run_git(["rev-parse", rev], path).strip()


def _all_refs(repo: str) -> dict[str, str]:
    out = run_git(["for-each-ref", "--format=%(refname) %(objectname)"], repo)
    return dict(line.split(" ", 1) for line in out.splitlines() if line)


def _local_branches(repo: str) -> dict[str, str]:
    return {
        n[len("refs/heads/") :]: s
        for n, s in _all_refs(repo).items()
        if n.startswith("refs/heads/")
    }


def _archives(repo: str, run: str, rest: str) -> dict[str, str]:
    """The archive refs of ``run`` that end in ``rest``, each checked against its sha12 segment."""
    found: dict[str, str] = {}
    pattern = re.compile(rf"refs/sdlc-archive/{re.escape(run)}/([0-9a-f]{{12}})/{re.escape(rest)}")
    for name, sha in _all_refs(repo).items():
        match = pattern.fullmatch(name)
        if match:
            assert match.group(1) == sha[:12], f"{name} must carry the first 12 of {sha}"
            found[name] = sha
    return found


def _worktree_root() -> str:
    return os.environ["SDLC_WORKTREES_ROOT"]


def _commit(path: str, name: str, text: str) -> None:
    (Path(path) / name).write_text(text, encoding="utf-8")
    run_git(["add", "-A"], path)
    run_git(["commit", "-qm", f"work on {name}"], path)


def _task(repo: str, task: str, *, run: str = RUN, commit: bool = True) -> str:
    """A task branch ``sdlc/<run>/<task>`` cut from main, with its worktree under the root."""
    branch = f"sdlc/{run}/{task}"
    path = os.path.join(_worktree_root(), run, task)
    run_git(["worktree", "add", "-q", "-b", branch, path, "main"], repo)
    if commit:
        _commit(path, f"{task}.txt", f"from {task}\n")
    return path


def _marker_ref(run: str) -> str:
    """The marker ref of ``run``. A run id with a slash cannot sit beside ``attempts/<run>`` (git
    refuses ``attempts/a`` next to ``attempts/a/b``), so the id is folded the way checkpoint_branch
    folds it: its first path part after the prefix."""
    from sdlc.sandbox.checkpoint import checkpoint_branch

    return f"refs/sdlc/attempts/{checkpoint_branch(run, 'x').split('/')[1]}"


def _marker_text(repo: str, run: str = RUN) -> str | None:
    sha = _all_refs(repo).get(_marker_ref(run))
    if sha is None:
        return None
    return run_git(["cat-file", "-p", sha], repo).strip()


def _push_checkpoint(repo: str, origin: Path, sha: str) -> None:
    run_git(["push", "-q", str(origin), f"{sha}:refs/heads/{CHECKPOINT}"], repo)
    run_git(["push", "-q", str(origin), f"{sha}:refs/heads/sdlc/{RUN}/A"], repo)


def _push_integration(repo: str, origin: Path) -> str:
    """The integration branch of this run, pushed to origin as the earlier attempt left it."""
    sha = _head(repo, INTEGRATION)
    run_git(["push", "-q", str(origin), f"{sha}:refs/heads/{INTEGRATION}"], repo)
    return sha


def _origin_refs(origin: Path) -> dict[str, str]:
    out = run_git(
        ["--git-dir", str(origin), "for-each-ref", "--format=%(refname) %(objectname)"],
        origin.parent,
    )
    return dict(line.split(" ", 1) for line in out.splitlines() if line)


def _archived_text(repo: str, ref: str, name: str) -> str | None:
    """The content of ``name`` in the commit an archive ref names, or None when it is absent."""
    try:
        return run_git(["show", f"{ref}:{name}"], repo)
    except Exception:  # noqa: BLE001 -- git exits non-zero when the path is not in the commit
        return None


def _survives(repo: str, name: str, text: str, worktree: str | None) -> bool:
    """Whether ``text`` is still somewhere: in a file of the worktree, or in an archive ref."""
    if worktree and os.path.isfile(os.path.join(worktree, name)):
        if Path(worktree, name).read_text(encoding="utf-8") == text:
            return True
    return any(
        _archived_text(repo, ref, name) == text
        for ref in _all_refs(repo)
        if ref.startswith("refs/sdlc-archive/")
    )


# ------------------------------------------------------------------------------ fixtures


@pytest.fixture
def origin(tmp_path: Path, git_repo: str) -> Path:
    """A bare origin beside the repository, with main pushed to it."""
    bare = tmp_path / "origin.git"
    run_git(["init", "--bare", "-q", "-b", "main", str(bare)], tmp_path)
    run_git(["remote", "add", "origin", str(bare)], git_repo)
    run_git(["push", "-q", "origin", "main"], git_repo)
    return bare


def _refusing_hook(origin: Path, pattern: str, message: str) -> None:
    """A pre-receive hook on ``origin`` that refuses every ref update matching ``pattern``."""
    hook = origin / "hooks" / "pre-receive"
    hook.write_text(
        "#!/bin/sh\n"
        "while read old new ref; do\n"
        f'  case "$ref" in {pattern}) echo "{message}" >&2; exit 1;; esac\n'
        "done\n"
        "exit 0\n",
        encoding="utf-8",
    )
    hook.chmod(0o755)


# ------------------------------------------------------------------------------ prefix run ids


@pytest.mark.parametrize("other", ["a-1", "a/b", "ab"])
def test_p01_a_restart_of_run_a_never_touches_a_run_whose_id_only_starts_like_it(
    git_repo: str, other: str
) -> None:
    """Run ``a`` restarts. Run ``a-1``, ``ab``, and ``a/b`` are other runs; ``a/b``'s branches sit
    under ``sdlc/a/`` too, so a glob on ``sdlc/a/*`` would reach them."""
    _setup(git_repo, EXEC1, run="a")
    _task(git_repo, "T", run="a")
    _setup(git_repo, EXEC9, run=other)
    _task(git_repo, "T", run=other, commit=False)
    other_branch = f"sdlc/{other}/T"
    other_sha = _head(git_repo, other_branch)
    _setup(git_repo, EXEC2, run="a")
    assert _local_branches(git_repo)[other_branch] == other_sha
    assert _archives(git_repo, other, "T") == {}
    assert _marker_text(git_repo, run=other) == EXEC9


def test_p02_a_restart_of_run_a_leaves_the_marker_of_run_a_dash_one_alone(git_repo: str) -> None:
    _setup(git_repo, EXEC9, run="a-1")
    _setup(git_repo, EXEC1, run="a")
    _setup(git_repo, EXEC2, run="a")
    assert _marker_text(git_repo, run="a") == EXEC2
    assert _marker_text(git_repo, run="a-1") == EXEC9


# ------------------------------------------------------------------------------ dirty worktrees


def test_d01_staged_modified_untracked_and_nested_work_are_all_archived(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    Path(path, "A.txt").write_text("modified\n", encoding="utf-8")  # a tracked file, changed
    Path(path, "staged.txt").write_text("staged\n", encoding="utf-8")
    run_git(["add", "staged.txt"], path)
    Path(path, "deep", "er").mkdir(parents=True)
    Path(path, "deep", "er", "nested.txt").write_text("nested\n", encoding="utf-8")
    _setup(git_repo, EXEC2)
    (archive,) = _archives(git_repo, RUN, "A").values()
    assert _archived_text(git_repo, archive, "A.txt") == "modified\n"
    assert _archived_text(git_repo, archive, "staged.txt") == "staged\n"
    assert _archived_text(git_repo, archive, "deep/er/nested.txt") == "nested\n"


def test_d02_a_deleted_tracked_file_is_archived_as_deleted(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    Path(path, "A.txt").unlink()
    _setup(git_repo, EXEC2)
    (archive,) = _archives(git_repo, RUN, "A").values()
    assert _archived_text(git_repo, archive, "A.txt") is None, "the deletion is kept"


def test_d03_work_survives_when_the_commit_that_archives_it_is_refused(git_repo: str) -> None:
    """A pre-commit hook refuses the commit that would archive the work. The work must survive:
    on disk in the worktree, or in an archive ref. The worktree may not be removed unarchived."""
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    Path(path, "wip.txt").write_text("half done\n", encoding="utf-8")
    hook = Path(git_repo, ".git", "hooks", "pre-commit")
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho refused >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    try:
        _setup(git_repo, EXEC2)
    except ApplicationError as raised:
        assert raised.non_retryable is False
    else:
        assert _archives(git_repo, RUN, "A"), "a restart that succeeds has archived the branch"
    assert _survives(git_repo, "wip.txt", "half done\n", path)


def test_d04_a_detached_worktree_with_work_loses_none_of_it(git_repo: str) -> None:
    """Detached under the root, the branch parked elsewhere: there is no branch to commit onto. The
    work must survive, in the worktree or in an archive, and the task branch must not be lost."""
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    branch_sha = _head(path)
    run_git(["checkout", "-q", "--detach"], path)
    Path(path, "wip.txt").write_text("detached work\n", encoding="utf-8")
    try:
        _setup(git_repo, EXEC2)
    except ApplicationError as raised:
        assert raised.non_retryable is False
        assert _local_branches(git_repo)[f"sdlc/{RUN}/A"] == branch_sha
    else:
        assert _archives(git_repo, RUN, "A"), "a restart that succeeds has archived the branch"
    assert _survives(git_repo, "wip.txt", "detached work\n", path)


# ------------------------------------------------------------------------------ outside the root


def test_o01_a_stale_branch_checked_out_in_the_main_checkout_is_refused(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    run_git(["checkout", "-q", "-b", f"sdlc/{RUN}/A"], git_repo)
    _commit(git_repo, "main-work.txt", "in the checkout\n")
    before = _head(git_repo, f"sdlc/{RUN}/A")
    with pytest.raises(ApplicationError) as raised:
        _setup(git_repo, EXEC2)
    assert raised.value.non_retryable is True
    assert git_repo in str(raised.value)
    assert _local_branches(git_repo)[f"sdlc/{RUN}/A"] == before
    assert _marker_text(git_repo) == EXEC1, "a refused cleanup writes no marker"


def test_o02_a_sibling_whose_name_starts_like_the_root_is_outside_it(
    git_repo: str, tmp_path: Path
) -> None:
    """The root is ``.../wt``; ``.../wt-evil`` shares its prefix and is not under it."""
    _setup(git_repo, EXEC1)
    sibling = Path(_worktree_root() + "-evil", RUN, "A")
    run_git(["worktree", "add", "-q", "-b", f"sdlc/{RUN}/A", str(sibling), "main"], git_repo)
    _commit(str(sibling), "evil.txt", "outside the root\n")
    with pytest.raises(ApplicationError) as raised:
        _setup(git_repo, EXEC2)
    assert raised.value.non_retryable is True
    assert str(sibling) in str(raised.value)
    assert sibling.is_dir()


# ------------------------------------------------------------------------------ locked and pruned


def test_l01_a_locked_stale_worktree_is_archived_or_the_error_is_retryable(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    sha = _head(path)
    run_git(["worktree", "lock", "--reason", "chaos", path], git_repo)
    try:
        _cleanup(git_repo, EXEC2)
    except ApplicationError as raised:
        assert raised.non_retryable is False
        assert _local_branches(git_repo)[f"sdlc/{RUN}/A"] == sha, "nothing is half-moved"
    else:
        assert sha in _archives(git_repo, RUN, "A").values(), "the commits are reachable"


def test_l02_a_worktree_whose_directory_is_already_gone_is_not_an_error(git_repo: str) -> None:
    """Git still lists the worktree, its directory was removed by hand. Pruning, not failing."""
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    sha = _head(path)
    shutil.rmtree(path)
    _cleanup(git_repo, EXEC2)
    assert f"sdlc/{RUN}/A" not in _local_branches(git_repo)
    assert sha in _archives(git_repo, RUN, "A").values()


# ------------------------------------------------------------------------------ origin


def test_u01_an_unreachable_origin_holds_the_marker_so_a_retry_still_cleans(
    git_repo: str, origin: Path
) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    _push_checkpoint(git_repo, origin, _head(path))
    good = str(origin)
    run_git(["remote", "set-url", "origin", str(origin.parent / "gone.git")], git_repo)
    with pytest.raises(ApplicationError) as raised:
        _setup(git_repo, EXEC2)
    assert raised.value.non_retryable is False
    assert _marker_text(git_repo) == EXEC1, "the marker names the earlier execution"
    run_git(["remote", "set-url", "origin", good], git_repo)
    _setup(git_repo, EXEC2)  # the retry, under the same execution, with origin back
    origin_now = _origin_refs(origin)
    assert f"refs/heads/{CHECKPOINT}" not in origin_now
    assert f"refs/heads/sdlc/{RUN}/A" not in origin_now


def test_u02_an_origin_that_refuses_the_delete_keeps_the_branch_and_is_retryable(
    git_repo: str, origin: Path
) -> None:
    _setup(git_repo, EXEC1)
    run_git(
        ["push", "-q", "origin", f"{_head(git_repo, INTEGRATION)}:refs/heads/{INTEGRATION}"],
        git_repo,
    )
    kept = _origin_refs(origin)[f"refs/heads/{INTEGRATION}"]
    _refusing_hook(origin, f"refs/heads/{INTEGRATION}", "protected")
    with pytest.raises(ApplicationError) as raised:
        _setup(git_repo, EXEC2)
    assert raised.value.non_retryable is False
    assert _origin_refs(origin)[f"refs/heads/{INTEGRATION}"] == kept, "nothing is silently lost"


def test_u03_the_warning_names_each_origin_branch_its_old_sha_and_the_closed_pr(
    git_repo: str, origin: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    sha = _head(path)
    _push_checkpoint(git_repo, origin, sha)
    integration_sha = _push_integration(git_repo, origin)
    with caplog.at_level(logging.WARNING):
        _cleanup(git_repo, EXEC2)
    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    for branch, old in ((f"sdlc/{RUN}/A", sha), (INTEGRATION, integration_sha)):
        lines = [m for m in messages if branch in m]
        assert lines, f"origin's {branch} is logged"
        assert any(old in m or old[:12] in m for m in lines), f"{branch} is logged with its SHA"
        assert any(re.search(r"\bPR\b|pull request", m, re.IGNORECASE) for m in lines), (
            f"and the warning for {branch} says an open PR from it is closed"
        )


def test_u04_no_backup_branch_is_left_on_origin(git_repo: str, origin: Path) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    _push_checkpoint(git_repo, origin, _head(path))
    _push_integration(git_repo, origin)
    _cleanup(git_repo, EXEC2)
    leftovers = [
        ref
        for ref in _origin_refs(origin)
        if "archive" in ref or ref.startswith(f"refs/heads/sdlc/{RUN}/")
    ]
    assert leftovers == []


def test_u05_a_repository_with_no_origin_restarts_cleanly(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    _task(git_repo, "A")
    _setup(git_repo, EXEC2)
    assert _marker_text(git_repo) == EXEC2
    assert _archives(git_repo, RUN, "A")


# ------------------------------------------------------------------------------ after the restart


def test_r01_the_new_run_pushes_its_integration_branch_without_force(
    git_repo: str, origin: Path
) -> None:
    _setup(git_repo, EXEC1)
    old = os.path.join(_worktree_root(), RUN, "integration")
    _commit(old, "merged.txt", "from the first attempt\n")
    run_git(["push", "-q", "origin", f"{_head(old)}:refs/heads/{INTEGRATION}"], git_repo)
    _setup(git_repo, EXEC2)
    new = os.path.join(_worktree_root(), RUN, "integration")
    assert not (Path(new) / "merged.txt").exists(), "the integration is cut from base, not reused"
    _commit(new, "fresh.txt", "from the restart\n")
    new_head = _head(new)
    run_git(["push", "origin", INTEGRATION], git_repo)  # a plain push: no --force
    assert _origin_refs(origin)[f"refs/heads/{INTEGRATION}"] == new_head


def test_r02_the_report_names_the_origin_branches_it_removed(git_repo: str, origin: Path) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    _push_checkpoint(git_repo, origin, _head(path))
    _push_integration(git_repo, origin)
    report = _cleanup(git_repo, EXEC2)
    assert any(entry.endswith(f"sdlc/{RUN}/A") for entry in report.removed_on_origin)
    assert any(entry.endswith(INTEGRATION) for entry in report.removed_on_origin)
    assert any(entry.endswith(CHECKPOINT) for entry in report.removed_checkpoints)


def test_r04_the_old_origin_commits_stay_reachable_from_the_archive_refs(
    git_repo: str, origin: Path
) -> None:
    """Origin's branches are fetched into refs/sdlc-archive/<run>/origin/... before the delete."""
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    task_sha = _head(path)
    _push_checkpoint(git_repo, origin, task_sha)
    integration_sha = _push_integration(git_repo, origin)
    _cleanup(git_repo, EXEC2)
    archives = [
        ref for ref in _all_refs(git_repo) if ref.startswith(f"refs/sdlc-archive/{RUN}/origin/")
    ]
    assert archives, "the origin branches are fetched into the archive first"
    reachable: set[str] = set()
    for ref in archives:
        reachable.update(run_git(["rev-list", ref], git_repo).split())
    assert integration_sha in reachable
    assert task_sha in reachable


def test_u06_another_runs_origin_branch_is_left_on_origin(git_repo: str, origin: Path) -> None:
    """The origin's branches of ``run-1-2`` are not this run's: its branch stays where it is."""
    _setup(git_repo, EXEC1)
    run_git(["push", "-q", str(origin), "main:refs/heads/sdlc/run-1-2/A"], git_repo)
    kept = _origin_refs(origin)["refs/heads/sdlc/run-1-2/A"]
    _cleanup(git_repo, EXEC2)
    assert _origin_refs(origin)["refs/heads/sdlc/run-1-2/A"] == kept
    assert not any(ref.startswith("refs/sdlc-archive/run-1-2/") for ref in _all_refs(git_repo))


def test_r03_the_report_replaces_left_on_origin_with_removed_on_origin() -> None:
    from sdlc.vcs.integration import StaleBranchesReport

    names = {field.name for field in dataclasses.fields(StaleBranchesReport)}
    assert "removed_on_origin" in names
    assert "left_on_origin" not in names
