"""027 T211 (stage BE-4): a restart under the same id leaves no stale branch (FR-PLT-026).

The contract is .workspace/tmp/be4/t211/contract.md. A restart of a run under the same run id is a
new Temporal execution with a new ``workflow_run_id``. ``cleanup_stale_branches`` archives what the
earlier execution left (every ``sdlc/<run>/*`` branch and its worktree, plus the origin's
``sdlc-checkpoint/<run>/*`` branches), and ``setup_integration_branch`` calls it in-process before
it cuts the integration branch from the base. The marker ``refs/sdlc/attempts/<run>`` names the
execution that did the cleanup, so an activity retry under the same execution changes nothing.

Every test here is RED until the feature lands. Setup-driven rows are RED on their assertions (the
activity exists but does not clean yet); the cleanup rows are RED on the missing module. The sdlc
modules are imported inside the helpers, so each test stands on its own. The repository is a real
git repo (``git_repo``); the origin is a bare repository beside it; the activities run under
``ActivityEnvironment`` with ``workflow_run_id`` set.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import logging
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import run_git

RUN = "run-1"
INTEGRATION = f"sdlc/{RUN}/integration"
MARKER = f"refs/sdlc/attempts/{RUN}"
EXEC1, EXEC2, EXEC3 = "exec-1", "exec-2", "exec-3"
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
    """Every ref of the repository, by name, with the object it names."""
    out = run_git(["for-each-ref", "--format=%(refname) %(objectname)"], repo)
    return dict(line.split(" ", 1) for line in out.splitlines() if line)


def _local_branches(repo: str) -> dict[str, str]:
    return {
        n[len("refs/heads/") :]: s
        for n, s in _all_refs(repo).items()
        if n.startswith("refs/heads/")
    }


def _archive(repo: str, rest: str) -> dict[str, str]:
    """The archive refs of this run that end in ``rest``, each checked against its sha12 segment."""
    found: dict[str, str] = {}
    pattern = re.compile(rf"refs/sdlc-archive/{re.escape(RUN)}/([0-9a-f]{{12}})/{re.escape(rest)}")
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


def _task(repo: str, task: str, *, worktree: bool = True, commit: bool = True) -> str | None:
    """A task branch ``sdlc/<RUN>/<task>`` cut from main, with its worktree under the root."""
    branch = f"sdlc/{RUN}/{task}"
    if not worktree:
        run_git(["branch", branch, "main"], repo)
        return None
    path = os.path.join(_worktree_root(), RUN, task)
    run_git(["worktree", "add", "-q", "-b", branch, path, "main"], repo)
    if commit:
        _commit(path, f"{task.replace('/', '_')}.txt", f"from {task}\n")
    return path


def _marker_text(repo: str) -> str | None:
    sha = _all_refs(repo).get(MARKER)
    if sha is None:
        return None
    return run_git(["cat-file", "-p", sha], repo).strip()


def _push_checkpoint(repo: str, origin: Path, sha: str) -> None:
    """A checkpoint of the task, and the task's own branch, both on the origin."""
    run_git(["push", "-q", str(origin), f"{sha}:refs/heads/{CHECKPOINT}"], repo)
    run_git(["push", "-q", str(origin), f"{sha}:refs/heads/sdlc/{RUN}/A"], repo)


def _origin_refs(origin: Path) -> dict[str, str]:
    out = run_git(
        ["--git-dir", str(origin), "for-each-ref", "--format=%(refname) %(objectname)"],
        origin.parent,
    )
    return dict(line.split(" ", 1) for line in out.splitlines() if line)


def _push_run_branches(repo: str, origin: Path, task_sha: str, integration_sha: str) -> None:
    """The earlier attempt's own branches on the origin: the task's and the integration."""
    run_git(["push", "-q", str(origin), f"{task_sha}:refs/heads/sdlc/{RUN}/A"], repo)
    run_git(["push", "-q", str(origin), f"{integration_sha}:refs/heads/{INTEGRATION}"], repo)


def _reachable(repo: str, old: str, new: str) -> bool:
    """Whether ``old`` is an ancestor of ``new`` (or the same commit) in the repository."""
    done = subprocess.run(
        ["git", "merge-base", "--is-ancestor", old, new], cwd=repo, capture_output=True
    )
    return done.returncode == 0


def _origin_archive_targets(repo: str) -> dict[str, str]:
    """The archive refs of this run that came from the origin, each with its commit."""
    prefix = f"refs/sdlc-archive/{RUN}/origin/"
    return {name: sha for name, sha in _all_refs(repo).items() if name.startswith(prefix)}


def _refuse_deletes(origin: Path, prefix: str) -> None:
    """Installs a pre-receive hook on the origin that refuses any ref update under ``prefix``."""
    hook = origin / "hooks" / "pre-receive"
    hook.write_text(
        "#!/bin/sh\n"
        "while read old new ref; do\n"
        f'  case "$ref" in {prefix}*) echo "protected here" >&2; exit 1;; esac\n'
        "done\n"
        "exit 0\n",
        encoding="utf-8",
    )
    hook.chmod(0o755)


# ------------------------------------------------------------------------------ fixtures


@pytest.fixture
def origin(tmp_path: Path, git_repo: str) -> Path:
    """A bare origin beside the repository, with main pushed to it."""
    bare = tmp_path / "origin.git"
    run_git(["init", "--bare", "-q", "-b", "main", str(bare)], tmp_path)
    run_git(["remote", "add", "origin", str(bare)], git_repo)
    run_git(["push", "-q", "origin", "main"], git_repo)
    return bare


# ------------------------------------------------------------------------------ the first attempt


def test_a_first_attempt_cuts_the_integration_branch_and_writes_the_marker(git_repo: str) -> None:
    handle = _setup(git_repo, EXEC1)
    assert handle.head_sha == _head(git_repo, "main")
    assert INTEGRATION in _local_branches(git_repo)
    assert _marker_text(git_repo) == EXEC1


def test_a_clean_first_attempt_reports_nothing_to_clean(git_repo: str) -> None:
    report = _cleanup(git_repo, EXEC1)
    assert report.archived == []
    assert report.removed_checkpoints == []
    assert report.removed_on_origin == []
    assert _marker_text(git_repo) == EXEC1


# ------------------------------------------------------------------------------ the restart


def test_a_restart_under_the_same_id_archives_the_stale_task_branch(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    sha = _head(path)
    _setup(git_repo, EXEC2)
    assert f"sdlc/{RUN}/A" not in _local_branches(git_repo)
    assert _archive(git_repo, "A") == {f"refs/sdlc-archive/{RUN}/{sha[:12]}/A": sha}
    assert not os.path.exists(path)
    assert path not in run_git(["worktree", "list", "--porcelain"], git_repo)


def test_the_restart_cuts_the_integration_branch_from_the_base(git_repo: str) -> None:
    first = _setup(git_repo, EXEC1)
    integration = os.path.join(_worktree_root(), RUN, "integration")
    _commit(integration, "merged.txt", "a merge of the first attempt\n")
    old_head = _head(integration)
    assert old_head != first.head_sha

    handle = _setup(git_repo, EXEC2)
    assert handle.head_sha == _head(git_repo, "main")
    assert _local_branches(git_repo)[INTEGRATION] == _head(git_repo, "main")
    assert _archive(git_repo, "integration") == {
        f"refs/sdlc-archive/{RUN}/{old_head[:12]}/integration": old_head
    }


def test_uncommitted_work_in_the_stale_worktree_is_archived_with_its_branch(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    (Path(path) / "wip.txt").write_text("half done\n", encoding="utf-8")
    _setup(git_repo, EXEC2)
    (archived,) = _archive(git_repo, "A").values()
    assert run_git(["show", f"{archived}:wip.txt"], git_repo) == "half done\n"


def test_the_archive_keeps_the_rest_of_a_nested_branch_name(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    _task(git_repo, "group/B", commit=False, worktree=False)
    sha = _head(git_repo, f"sdlc/{RUN}/group/B")
    _setup(git_repo, EXEC2)
    assert f"sdlc/{RUN}/group/B" not in _local_branches(git_repo)
    assert _archive(git_repo, "group/B") == {f"refs/sdlc-archive/{RUN}/{sha[:12]}/group/B": sha}


def test_a_stale_branch_without_a_worktree_is_archived_too(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    _task(git_repo, "C", worktree=False)
    sha = _head(git_repo, f"sdlc/{RUN}/C")
    _setup(git_repo, EXEC2)
    assert _archive(git_repo, "C") == {f"refs/sdlc-archive/{RUN}/{sha[:12]}/C": sha}


def test_the_marker_names_the_new_execution_after_a_restart(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    assert _marker_text(git_repo) == EXEC1
    _setup(git_repo, EXEC2)
    assert _marker_text(git_repo) == EXEC2


def test_a_second_restart_archives_what_the_attempt_in_between_made(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    _task(git_repo, "A")
    a_sha = _head(git_repo, f"sdlc/{RUN}/A")
    _setup(git_repo, EXEC2)
    _task(git_repo, "B")
    b_sha = _head(git_repo, f"sdlc/{RUN}/B")
    _setup(git_repo, EXEC3)
    assert _archive(git_repo, "A") == {f"refs/sdlc-archive/{RUN}/{a_sha[:12]}/A": a_sha}
    assert _archive(git_repo, "B") == {f"refs/sdlc-archive/{RUN}/{b_sha[:12]}/B": b_sha}
    assert [b for b in _local_branches(git_repo) if b.startswith(f"sdlc/{RUN}/")] == [INTEGRATION]


def test_the_cleanup_report_lists_each_branch_it_archived(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    _task(git_repo, "A")
    report = _cleanup(git_repo, EXEC2)
    assert len(report.archived) == 2  # the stale integration branch and the task branch
    assert any(entry.endswith("/A") or entry == "A" for entry in report.archived)
    assert any(entry.endswith("integration") for entry in report.archived)


# ------------------------------------------------------------------------------ retry idempotency


def test_a_retry_of_the_same_execution_archives_nothing(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    _task(git_repo, "A")
    sha = _head(git_repo, f"sdlc/{RUN}/A")
    marker_before = _all_refs(git_repo)[MARKER]
    _setup(git_repo, EXEC1)  # the activity is retried inside its own execution
    assert _local_branches(git_repo)[f"sdlc/{RUN}/A"] == sha
    assert _archive(git_repo, "A") == {}
    assert _all_refs(git_repo)[MARKER] == marker_before


def test_a_retry_keeps_the_merges_made_in_the_same_execution(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    integration = os.path.join(_worktree_root(), RUN, "integration")
    _commit(integration, "merged.txt", "merged in this execution\n")
    merged = _head(integration)
    handle = _setup(git_repo, EXEC1)
    assert handle.head_sha == merged
    assert _local_branches(git_repo)[INTEGRATION] == merged


def test_a_cleanup_retry_under_the_same_execution_reports_nothing(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    _task(git_repo, "A")
    first = _cleanup(git_repo, EXEC2)
    assert first.archived, "the first cleanup of the execution archives the stale branches"
    archived_before = _all_refs(git_repo)
    second = _cleanup(git_repo, EXEC2)
    assert second.archived == []
    assert second.removed_checkpoints == []
    assert second.removed_on_origin == []
    assert _all_refs(git_repo) == archived_before


def test_a_missing_marker_cleans_as_a_different_execution(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    _task(git_repo, "A")
    sha = _head(git_repo, f"sdlc/{RUN}/A")
    run_git(["update-ref", "-d", MARKER], git_repo)  # a run begun before the marker existed
    _setup(git_repo, EXEC2)
    assert _archive(git_repo, "A") == {f"refs/sdlc-archive/{RUN}/{sha[:12]}/A": sha}
    assert _marker_text(git_repo) == EXEC2


# ----------------------------------------------------------------------- refusals and other runs


def test_a_stale_branch_checked_out_outside_the_root_is_refused_and_untouched(
    git_repo: str, tmp_path: Path
) -> None:
    from temporalio.exceptions import ApplicationError

    _setup(git_repo, EXEC1)
    outside = tmp_path / "elsewhere" / "x"
    run_git(["worktree", "add", "-q", "-b", f"sdlc/{RUN}/X", str(outside), "main"], git_repo)
    _commit(str(outside), "x.txt", "outside work\n")
    before = _head(git_repo, f"sdlc/{RUN}/X")
    with pytest.raises(ApplicationError) as raised:
        _setup(git_repo, EXEC2)
    assert raised.value.non_retryable is True
    assert str(outside) in str(raised.value)
    assert _local_branches(git_repo)[f"sdlc/{RUN}/X"] == before
    assert _archive(git_repo, "X") == {}
    assert outside.exists()


def test_another_run_whose_id_extends_this_one_is_never_touched(git_repo: str) -> None:
    _setup(git_repo, EXEC1)
    sibling = "run-1-2"
    run_git(["branch", f"sdlc/{sibling}/A", "main"], git_repo)
    run_git(["branch", f"sdlc/{sibling}/integration", "main"], git_repo)
    before = {
        b: s for b, s in _local_branches(git_repo).items() if b.startswith(f"sdlc/{sibling}/")
    }
    _setup(git_repo, EXEC2)
    after = {b: s for b, s in _local_branches(git_repo).items() if b.startswith(f"sdlc/{sibling}/")}
    assert before and after == before
    assert not [r for r in _all_refs(git_repo) if r.startswith(f"refs/sdlc-archive/{sibling}/")]


def test_outside_an_activity_nothing_is_cleaned(git_repo: str) -> None:
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    _setup(git_repo, EXEC1)
    _task(git_repo, "A")
    sha = _head(git_repo, f"sdlc/{RUN}/A")
    marker_before = _all_refs(git_repo).get(MARKER)
    inp = IntegrationInput(repo_path=git_repo, run_id=RUN, base_branch="main")
    asyncio.run(setup_integration_branch(inp))  # no activity context: no execution to read
    assert _local_branches(git_repo)[f"sdlc/{RUN}/A"] == sha
    assert _archive(git_repo, "A") == {}
    assert _all_refs(git_repo).get(MARKER) == marker_before, "no execution, so no marker moves"


# ------------------------------------------------------------------------------ origin


def test_checkpoint_branches_are_archived_locally_and_deleted_on_origin(
    git_repo: str, origin: Path
) -> None:
    _setup(git_repo, EXEC1)
    path = _task(git_repo, "A")
    sha = _head(path)
    _push_checkpoint(git_repo, origin, sha)
    _setup(git_repo, EXEC2)
    assert f"refs/heads/{CHECKPOINT}" not in _origin_refs(origin)
    assert sha in _origin_archive_targets(git_repo).values()


def test_the_earlier_attempts_branches_are_deleted_on_origin_and_archived(
    git_repo: str, origin: Path
) -> None:
    first = _setup(git_repo, EXEC1)
    # A merge on the first attempt's integration branch, so its head is not main's: the fresh
    # integration branch the restart cuts is then a different commit from the one it replaces.
    _commit(first.worktree_path, "merged.txt", "the first attempt's merge\n")
    integration_sha = _head(first.worktree_path)
    path = _task(git_repo, "A")
    task_sha = _head(path)
    _push_run_branches(git_repo, origin, task_sha, integration_sha)
    _setup(git_repo, EXEC2)
    origin_now = _origin_refs(origin)
    assert f"refs/heads/sdlc/{RUN}/A" not in origin_now
    # The new setup pushes a fresh integration branch: the ref may name it, but never the old head.
    assert origin_now.get(f"refs/heads/{INTEGRATION}") != integration_sha
    targets = _origin_archive_targets(git_repo)
    assert task_sha in targets.values()
    assert integration_sha in targets.values()
    assert any(name.endswith("/integration") for name in targets)
    assert any(name.endswith("/A") for name in targets)


def test_the_old_commits_stay_reachable_from_the_origin_archive(
    git_repo: str, origin: Path
) -> None:
    handle = _setup(git_repo, EXEC1)
    integration = handle.worktree_path
    _commit(integration, "merged.txt", "the first attempt's merge\n")
    old_integration = _head(integration)
    path = _task(git_repo, "A")
    task_sha = _head(path)
    _push_run_branches(git_repo, origin, task_sha, old_integration)
    _setup(git_repo, EXEC2)
    targets = _origin_archive_targets(git_repo).values()
    assert any(_reachable(git_repo, old_integration, t) for t in targets)
    assert any(_reachable(git_repo, task_sha, t) for t in targets)


def test_the_new_run_pushes_its_integration_cleanly_after_the_restart(
    git_repo: str, origin: Path
) -> None:
    first = _setup(git_repo, EXEC1)
    _commit(first.worktree_path, "merged.txt", "the first attempt's merge\n")
    old_integration = _head(first.worktree_path)
    run_git(["push", "-q", "origin", INTEGRATION], first.worktree_path)
    assert _origin_refs(origin)[f"refs/heads/{INTEGRATION}"] == old_integration

    second = _setup(git_repo, EXEC2)
    assert second.head_sha == _head(git_repo, "main")
    _commit(second.worktree_path, "new.txt", "the second attempt's merge\n")
    new_integration = _head(second.worktree_path)
    # a plain push: not forced; it succeeds only because the old branch is gone from origin
    run_git(["push", "origin", INTEGRATION], second.worktree_path)
    assert _origin_refs(origin)[f"refs/heads/{INTEGRATION}"] == new_integration
    assert old_integration in _origin_archive_targets(git_repo).values()


def test_another_run_on_origin_is_never_deleted(git_repo: str, origin: Path) -> None:
    _setup(git_repo, EXEC1)
    sibling = "run-1-2"
    run_git(["push", "-q", str(origin), f"main:refs/heads/sdlc/{sibling}/A"], git_repo)
    before = _origin_refs(origin)[f"refs/heads/sdlc/{sibling}/A"]
    _setup(git_repo, EXEC2)
    assert _origin_refs(origin)[f"refs/heads/sdlc/{sibling}/A"] == before


def test_the_report_lists_the_removed_checkpoints_and_the_removed_origin_branches(
    git_repo: str, origin: Path
) -> None:
    integration_sha = _head(_setup(git_repo, EXEC1).worktree_path)
    path = _task(git_repo, "A")
    task_sha = _head(path)
    _push_checkpoint(git_repo, origin, task_sha)
    _push_run_branches(git_repo, origin, task_sha, integration_sha)
    report = _cleanup(git_repo, EXEC2)
    assert any(entry.endswith(CHECKPOINT) for entry in report.removed_checkpoints)
    assert any(entry.endswith(f"sdlc/{RUN}/A") for entry in report.removed_on_origin)
    assert any(entry.endswith(f"{RUN}/integration") for entry in report.removed_on_origin)


def test_each_origin_branch_of_the_run_is_logged_as_a_warning_with_its_old_sha(
    git_repo: str, origin: Path, caplog: pytest.LogCaptureFixture
) -> None:
    integration_sha = _head(_setup(git_repo, EXEC1).worktree_path)
    task_sha = _head(_task(git_repo, "A"))
    _push_run_branches(git_repo, origin, task_sha, integration_sha)
    with caplog.at_level(logging.WARNING):
        _cleanup(git_repo, EXEC2)
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    for branch, sha in ((f"sdlc/{RUN}/A", task_sha), (INTEGRATION, integration_sha)):
        matching = [m for m in warnings if branch in m]
        assert matching, f"{branch} must be logged as a WARNING"
        assert any(sha in m for m in matching), f"the WARNING for {branch} names its old SHA"
        assert any("PR" in m or "pull request" in m.lower() for m in matching), (
            f"the WARNING for {branch} says an open PR from it is closed"
        )


def test_an_unreachable_origin_is_a_retryable_error(git_repo: str, tmp_path: Path) -> None:
    from temporalio.exceptions import ApplicationError

    _setup(git_repo, EXEC1)
    run_git(["remote", "add", "origin", str(tmp_path / "gone.git")], git_repo)
    with pytest.raises(ApplicationError) as raised:
        _setup(git_repo, EXEC2)
    assert raised.value.non_retryable is False


@pytest.mark.parametrize("protected", ["checkpoint", "run-branch"])
def test_a_refused_origin_delete_is_retryable_and_leaves_the_branch(
    git_repo: str, origin: Path, protected: str
) -> None:
    from temporalio.exceptions import ApplicationError

    integration_sha = _head(_setup(git_repo, EXEC1).worktree_path)
    task_sha = _head(_task(git_repo, "A"))
    _push_checkpoint(git_repo, origin, task_sha)
    _push_run_branches(git_repo, origin, task_sha, integration_sha)
    if protected == "checkpoint":
        _refuse_deletes(origin, "refs/heads/sdlc-checkpoint/")
        kept, sha = f"refs/heads/{CHECKPOINT}", task_sha
    else:
        _refuse_deletes(origin, "refs/heads/sdlc/")
        kept, sha = f"refs/heads/{INTEGRATION}", integration_sha
    with pytest.raises(ApplicationError) as raised:
        _setup(git_repo, EXEC2)
    assert raised.value.non_retryable is False
    assert _origin_refs(origin)[kept] == sha


def test_a_retry_of_the_same_execution_leaves_origin_alone(git_repo: str, origin: Path) -> None:
    handle = _setup(git_repo, EXEC1)
    integration_sha = _head(handle.worktree_path)
    _push_run_branches(git_repo, origin, _head(_task(git_repo, "A")), integration_sha)
    before = _origin_refs(origin)
    _setup(git_repo, EXEC1)  # the activity is retried inside its own execution
    assert _origin_refs(origin) == before


def test_the_checkpoint_prefix_is_the_one_checkpoint_branch_builds() -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    assert checkpoint_branch(RUN, "A") == CHECKPOINT


# ------------------------------------------------------------------------------ wiring


def test_cleanup_stale_branches_is_a_harness_activity() -> None:
    from sdlc.pools import HARNESS_ACTIVITIES

    assert "cleanup_stale_branches" in HARNESS_ACTIVITIES
