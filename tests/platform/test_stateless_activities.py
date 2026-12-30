"""027 T221 (be4): the activities run on any sandbox host, from the origin alone.

The contract is .workspace/tmp/be4/t221/contract.md (option A). Every sandbox host has its own base
clone at the run's repo path, with its own SDLC_WORKTREES_ROOT. "Host B" in these tests is a second
clone of the same bare origin, made before the run, that never saw the run: host A makes the run's
branches and pushes them, and host B reaches them through the origin alone. There is no shared
volume, no host affinity, and no forced push of a run branch.

Every row here is RED until the feature lands, and each one fails for the reason the feature is
missing: ``sdlc.vcs.checkout`` does not exist yet (ImportError), an input has no ``source`` or
``origin_url`` field (TypeError), or the activity does not yet clone, fetch, or push. The sdlc
modules are imported inside the helpers and the test bodies, so each row stands on its own. The
activities run under ``ActivityEnvironment`` with ``workflow_run_id`` set, as
``tests/platform/test_restart_same_id.py`` does. The git plumbing (the bare origin, the clones, the
run's branches) is scaffolded with plain git, so a failure points at the feature under test, not at
the scaffold.

Known limit, asserted in the coverage rows: a file a test run leaves in a worktree (coverage.xml)
does not travel, so coverage measured on host A reads NOT_COLLECTED on host B.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import importlib
import inspect
import os
import re
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from tests.conftest import run_git

REPO = Path(__file__).resolve().parents[2]
RUN = "run-1"
INTEGRATION = f"sdlc/{RUN}/integration"
TASK = f"sdlc/{RUN}/A"
EXEC = "exec-1"  # one execution: a retry, or another host working for the same attempt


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


@dataclass(frozen=True)
class Published:
    main: str
    integration_head: str
    task_head: str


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
    # get_task_diff claim-checks into the artifact store; keep it under the test's own tmp dir.
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    monkeypatch.delenv("KROKER_PROFILE", raising=False)


@pytest.fixture
def hosts(tmp_path: Path) -> Hosts:
    """A bare origin with main pushed to it, and two clones of it: host A and host B."""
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


@contextlib.contextmanager
def _rooted(root: str) -> Iterator[None]:
    """SDLC_WORKTREES_ROOT as this host has it, for the duration of one call."""
    previous = os.environ.get("SDLC_WORKTREES_ROOT")
    os.environ["SDLC_WORKTREES_ROOT"] = root
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("SDLC_WORKTREES_ROOT", None)
        else:
            os.environ["SDLC_WORKTREES_ROOT"] = previous


def _as(host: Host, fn: Callable[..., Any], inp: Any, *, execution: str = EXEC) -> Any:
    """Calls an activity on ``host`` under ActivityEnvironment, as execution ``execution``."""
    with _rooted(host.root):
        env = ActivityEnvironment()
        env.info = dataclasses.replace(
            ActivityEnvironment.default_info(), workflow_run_id=execution
        )
        out = env.run(fn, inp)
        return asyncio.run(out) if inspect.isawaitable(out) else out


def _refusal(type_: str, retryable: bool, call: Callable[[], Any]) -> ApplicationError:
    """The call is refused with an ApplicationError of ``type_``, retryable or not."""
    with pytest.raises(ApplicationError) as found:
        call()
    assert found.value.type == type_, str(found.value)
    assert found.value.non_retryable is (not retryable), str(found.value)
    return found.value


# ------------------------------------------------------------------------------ git helpers


def _head(path: str | Path, rev: str = "HEAD") -> str:
    return run_git(["rev-parse", rev], path).strip()


def _sha_of(cwd: str | Path, ref: str, *git_args: str) -> str | None:
    """The object a ref names in the repository (or bare repository) given by ``git_args``."""
    done = subprocess.run(
        ["git", *git_args, "rev-parse", "-q", "--verify", ref],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )
    return done.stdout.strip() if done.returncode == 0 else None


def _origin_branch(origin: Path, branch: str) -> str | None:
    return _sha_of(origin.parent, f"refs/heads/{branch}", "--git-dir", str(origin))


def _origin_show(origin: Path, spec: str) -> str:
    return run_git(["--git-dir", str(origin), "show", spec], origin.parent)


def _local_branch(repo: str, branch: str) -> str | None:
    return _sha_of(repo, f"refs/heads/{branch}")


def _commit(path: str | Path, name: str, text: str) -> None:
    (Path(path) / name).write_text(text, encoding="utf-8")
    run_git(["add", "-A"], path)
    run_git(["commit", "-qm", f"work on {name}"], path)


def _integration_path(host: Host) -> str:
    return os.path.join(host.root, RUN, "integration")


def _task_path(host: Host, task: str = "A") -> str:
    return os.path.join(host.root, RUN, task)


def _publish_integration(hosts: Hosts) -> str:
    """Host A cuts the integration branch from main, in its own worktree, and pushes it."""
    path = _integration_path(hosts.a)
    run_git(["worktree", "add", "-q", "-b", INTEGRATION, path, "main"], hosts.a.repo)
    run_git(["push", "-q", "origin", INTEGRATION], hosts.a.repo)
    return _head(path)


def _publish_task(hosts: Hosts) -> str:
    """Host A's task branch, one commit on the integration head, pushed to the origin."""
    path = _task_path(hosts.a)
    run_git(["worktree", "add", "-q", "-b", TASK, path, INTEGRATION], hosts.a.repo)
    _commit(path, "A.txt", "from task A\n")
    run_git(["push", "-q", "origin", TASK], hosts.a.repo)
    return _head(path)


def _publish_run(hosts: Hosts) -> Published:
    """Host A's run as the origin keeps it: the integration branch and the task branch."""
    main = _head(hosts.a.repo, "main")
    integration = _publish_integration(hosts)
    return Published(main=main, integration_head=integration, task_head=_publish_task(hosts))


def _local_repo(tmp: Path, name: str) -> str:
    """A repository with one commit and no origin."""
    repo = tmp / name
    repo.mkdir()
    run_git(["init", "-q", "-b", "main"], repo)
    _identify(repo)
    (repo / "README.md").write_text("alone\n", encoding="utf-8")
    run_git(["add", "-A"], repo)
    run_git(["commit", "-qm", "alone"], repo)
    return str(repo)


def _source(repo: str, origin: Path, branch: str) -> Any:
    from sdlc.vcs.models import CheckoutSource

    return CheckoutSource(repo_path=repo, origin_url=str(origin), branch=branch)


def _writing_harness(files: dict[str, str]) -> Any:
    """A real ClaudeCodeHarness whose run only writes ``files`` into the worktree."""
    from sdlc.harness.claude_code import ClaudeCodeHarness
    from sdlc.harness.models import HarnessRunResult

    class _Writes(ClaudeCodeHarness):
        def __init__(self) -> None:
            super().__init__()

        async def run(self, req, heartbeat=None):
            for rel, text in files.items():
                target = Path(req.cwd, rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            return HarnessRunResult(harness=self.kind, exit_code=0, summary="stub")

    return _Writes()


# ------------------------------------------------------------------------------ the checkout module


def test_the_checkout_module_and_its_source_model_exist() -> None:
    from sdlc.vcs.checkout import (  # noqa: F401
        ensure_checkout,
        origin_url,
        push_branch,
        sync_branch,
    )
    from sdlc.vcs.models import CheckoutSource

    assert set(CheckoutSource.model_fields) == {"repo_path", "origin_url", "branch"}


def test_origin_url_is_the_origin_of_the_repo(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import origin_url

    assert origin_url(hosts.a.repo) == str(hosts.origin)


def test_origin_url_drops_a_password_and_keeps_an_ssh_login(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import origin_url

    run_git(
        ["remote", "set-url", "origin", "https://maria:s3cret@example.invalid/acme/kroker.git"],
        hosts.a.repo,
    )
    assert origin_url(hosts.a.repo) == "https://example.invalid/acme/kroker.git"
    run_git(
        ["remote", "set-url", "origin", "ssh://git@example.invalid/acme/kroker.git"], hosts.a.repo
    )
    assert origin_url(hosts.a.repo) == "ssh://git@example.invalid/acme/kroker.git"
    run_git(["remote", "set-url", "origin", "git@example.invalid:acme/kroker.git"], hosts.a.repo)
    assert origin_url(hosts.a.repo) == "git@example.invalid:acme/kroker.git"


def test_origin_url_is_none_without_an_origin(tmp_path: Path) -> None:
    from sdlc.vcs.checkout import origin_url

    assert origin_url(_local_repo(tmp_path, "alone")) is None


def test_push_branch_publishes_the_branch_to_origin(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import push_branch

    integration = _publish_integration(hosts)
    path = _task_path(hosts.a)
    run_git(["worktree", "add", "-q", "-b", TASK, path, INTEGRATION], hosts.a.repo)
    _commit(path, "A.txt", "from task A\n")
    push_branch(path, TASK)
    assert _origin_branch(hosts.origin, TASK) == _head(path)
    assert _head(path) != integration


def test_push_branch_without_an_origin_is_a_no_op(tmp_path: Path) -> None:
    from sdlc.vcs.checkout import push_branch

    repo = _local_repo(tmp_path, "alone")
    assert push_branch(repo, "main") is None


def test_push_branch_never_forces_a_moved_branch(hosts: Hosts) -> None:
    """Host B put its own commit on the task branch first; host A's commit on the same base is
    not a fast-forward. The push is refused as retryable, and the origin keeps host B's commit."""
    from sdlc.vcs.checkout import push_branch

    _publish_integration(hosts)
    path_a = _task_path(hosts.a)
    run_git(["worktree", "add", "-q", "-b", TASK, path_a, INTEGRATION], hosts.a.repo)
    _commit(path_a, "A.txt", "from host A\n")

    run_git(["fetch", "-q", "origin"], hosts.b.repo)
    path_b = _task_path(hosts.b)
    run_git(["worktree", "add", "-q", "-b", TASK, path_b, f"origin/{INTEGRATION}"], hosts.b.repo)
    _commit(path_b, "B.txt", "from host B\n")
    run_git(["push", "-q", "origin", TASK], hosts.b.repo)
    moved = _origin_branch(hosts.origin, TASK)

    _refusal("BranchMoved", True, lambda: push_branch(path_a, TASK))
    assert _origin_branch(hosts.origin, TASK) == moved == _head(path_b)


def test_a_failed_push_names_no_credentials(hosts: Hosts) -> None:
    """The origin's password never reaches the error: the port refuses at once, and the message is
    the only thing a caller sees."""
    from sdlc.vcs.checkout import push_branch

    run_git(
        ["remote", "set-url", "origin", "http://maria:hunter2@127.0.0.1:9/acme.git"], hosts.a.repo
    )
    with pytest.raises(ApplicationError) as found:
        push_branch(hosts.a.repo, "main")
    assert "hunter2" not in str(found.value)
    assert "hunter2" not in repr(found.value)


def test_sync_creates_a_missing_branch_from_origin(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import sync_branch

    published = _publish_run(hosts)
    assert _local_branch(hosts.b.repo, TASK) is None
    assert sync_branch(hosts.b.repo, TASK) is True
    assert _local_branch(hosts.b.repo, TASK) == published.task_head


def test_sync_reports_a_branch_origin_lacks(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import sync_branch

    _publish_run(hosts)
    assert sync_branch(hosts.b.repo, "sdlc/run-1/Z") is False
    assert _local_branch(hosts.b.repo, "sdlc/run-1/Z") is None


def test_sync_fast_forwards_a_local_branch_behind_origin(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import sync_branch

    _publish_run(hosts)
    run_git(["fetch", "-q", "origin", f"{TASK}:{TASK}"], hosts.b.repo)
    _commit(_task_path(hosts.a), "A2.txt", "second\n")
    run_git(["push", "-q", "origin", TASK], hosts.a.repo)
    ahead = _origin_branch(hosts.origin, TASK)

    assert sync_branch(hosts.b.repo, TASK) is True
    assert _local_branch(hosts.b.repo, TASK) == ahead


def test_sync_fast_forwards_a_branch_checked_out_in_a_worktree(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import sync_branch

    _publish_run(hosts)
    run_git(["fetch", "-q", "origin", f"{TASK}:{TASK}"], hosts.b.repo)
    worktree = _task_path(hosts.b)
    run_git(["worktree", "add", "-q", worktree, TASK], hosts.b.repo)
    _commit(_task_path(hosts.a), "A2.txt", "second\n")
    run_git(["push", "-q", "origin", TASK], hosts.a.repo)

    assert sync_branch(hosts.b.repo, TASK) is True
    assert _head(worktree) == _origin_branch(hosts.origin, TASK)


def test_sync_leaves_a_local_branch_ahead_of_origin(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import sync_branch

    published = _publish_run(hosts)
    run_git(["fetch", "-q", "origin", f"{TASK}:{TASK}"], hosts.b.repo)
    worktree = _task_path(hosts.b)
    run_git(["worktree", "add", "-q", worktree, TASK], hosts.b.repo)
    _commit(worktree, "B2.txt", "local only\n")
    local = _head(worktree)

    assert sync_branch(hosts.b.repo, TASK) is True
    assert _local_branch(hosts.b.repo, TASK) == local != published.task_head


def test_sync_refuses_a_diverged_branch_as_non_retryable(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import sync_branch

    _publish_run(hosts)
    run_git(["fetch", "-q", "origin", f"{TASK}:{TASK}"], hosts.b.repo)
    worktree = _task_path(hosts.b)
    run_git(["worktree", "add", "-q", worktree, TASK], hosts.b.repo)
    _commit(worktree, "B2.txt", "local only\n")
    local = _head(worktree)
    _commit(_task_path(hosts.a), "A2.txt", "origin only\n")
    run_git(["push", "-q", "origin", TASK], hosts.a.repo)

    _refusal("BranchDiverged", False, lambda: sync_branch(hosts.b.repo, TASK))
    assert _local_branch(hosts.b.repo, TASK) == local


def test_ensure_checkout_without_a_source_returns_the_worktree_unchanged(tmp_path: Path) -> None:
    from sdlc.vcs.checkout import ensure_checkout

    path = str(tmp_path / "wt" / RUN / "A")
    assert ensure_checkout(None, path) == path
    assert not os.path.exists(path)


def test_ensure_checkout_clones_a_missing_repo_and_makes_the_worktree(
    hosts: Hosts, tmp_path: Path
) -> None:
    from sdlc.vcs.checkout import ensure_checkout

    published = _publish_run(hosts)
    repo = str(tmp_path / "fresh" / "repo")
    path = _task_path(hosts.b)
    used = ensure_checkout(_source(repo, hosts.origin, TASK), path)
    assert used == path
    assert _head(path) == published.task_head
    assert run_git(["rev-parse", "--abbrev-ref", "HEAD"], path).strip() == TASK


def test_ensure_checkout_reuses_an_existing_worktree(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import ensure_checkout

    published = _publish_run(hosts)
    path = _task_path(hosts.b)
    first = ensure_checkout(_source(hosts.b.repo, hosts.origin, TASK), path)
    second = ensure_checkout(_source(hosts.b.repo, hosts.origin, TASK), path)
    assert first == second == path
    assert _head(path) == published.task_head


def test_ensure_checkout_refuses_a_branch_neither_local_nor_on_origin(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import ensure_checkout

    _publish_run(hosts)
    path = _task_path(hosts.b, "Z")
    _refusal(
        "BranchMissing",
        False,
        lambda: ensure_checkout(_source(hosts.b.repo, hosts.origin, "sdlc/run-1/Z"), path),
    )


# ---------------------------------------------------------------------- the integration branch


@pytest.mark.parametrize("profile", ["prod", "idp"])
def test_setup_under_prod_or_idp_pushes_the_integration_branch(
    hosts: Hosts, monkeypatch: pytest.MonkeyPatch, profile: str
) -> None:
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    monkeypatch.setenv("KROKER_PROFILE", profile)
    handle = _as(
        hosts.a,
        setup_integration_branch,
        IntegrationInput(repo_path=hosts.a.repo, run_id=RUN, base_branch="main"),
    )
    assert handle.origin_url == str(hosts.origin)
    assert handle.head_sha == _head(hosts.a.repo, "main")
    assert _origin_branch(hosts.origin, INTEGRATION) == handle.head_sha


def test_setup_under_prod_without_an_origin_is_refused_non_retryably(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    monkeypatch.setenv("KROKER_PROFILE", "prod")
    host = Host(repo=_local_repo(tmp_path, "alone"), root=str(tmp_path / "wt"))
    _refusal(
        "NoOrigin",
        False,
        lambda: _as(
            host,
            setup_integration_branch,
            IntegrationInput(repo_path=host.repo, run_id=RUN, base_branch="main"),
        ),
    )


def test_setup_under_dev_without_an_origin_is_unchanged(tmp_path: Path) -> None:
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    host = Host(repo=_local_repo(tmp_path, "alone"), root=str(tmp_path / "wt"))
    handle = _as(
        host,
        setup_integration_branch,
        IntegrationInput(repo_path=host.repo, run_id=RUN, base_branch="main"),
    )
    assert handle.origin_url is None
    assert handle.head_sha == _head(host.repo, "main")


def test_setup_on_another_host_uses_the_integration_branch_origin_has(
    hosts: Hosts, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Host A advanced the integration branch and pushed it. Host B, in the same execution, uses
    the origin's branch: it is not cut again from main, and the origin keeps it."""
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    monkeypatch.setenv("KROKER_PROFILE", "prod")
    _as(hosts.a, setup_integration_branch, IntegrationInput(hosts.a.repo, RUN, "main"))
    _commit(_integration_path(hosts.a), "merged.txt", "a merge on host A\n")
    run_git(["push", "-q", "origin", INTEGRATION], _integration_path(hosts.a))
    advanced = _origin_branch(hosts.origin, INTEGRATION)
    assert advanced != _head(hosts.a.repo, "main")

    handle = _as(hosts.b, setup_integration_branch, IntegrationInput(hosts.b.repo, RUN, "main"))
    assert handle.head_sha == advanced
    assert _origin_branch(hosts.origin, INTEGRATION) == advanced


def test_a_setup_retry_on_the_same_host_keeps_the_pushed_head(
    hosts: Hosts, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    monkeypatch.setenv("KROKER_PROFILE", "prod")
    _as(hosts.a, setup_integration_branch, IntegrationInput(hosts.a.repo, RUN, "main"))
    _commit(_integration_path(hosts.a), "merged.txt", "a merge\n")
    run_git(["push", "-q", "origin", INTEGRATION], _integration_path(hosts.a))
    advanced = _origin_branch(hosts.origin, INTEGRATION)

    again = _as(hosts.a, setup_integration_branch, IntegrationInput(hosts.a.repo, RUN, "main"))
    assert again.head_sha == advanced


def test_setup_on_another_host_keeps_the_run_branches_on_the_origin(
    hosts: Hosts, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second host in the same execution must not archive the run's branches off the origin."""
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    monkeypatch.setenv("KROKER_PROFILE", "prod")
    # Host A publishes as a real run does: its setup, in execution EXEC, cuts the integration
    # branch and pushes it with the attempt marker. The task branch is then cut from it.
    integration = _as(
        hosts.a, setup_integration_branch, IntegrationInput(hosts.a.repo, RUN, "main")
    )
    task_head = _publish_task(hosts)
    assert _origin_branch(hosts.origin, INTEGRATION) == integration.head_sha

    _as(hosts.b, setup_integration_branch, IntegrationInput(hosts.b.repo, RUN, "main"))
    assert _origin_branch(hosts.origin, TASK) == task_head
    assert _origin_branch(hosts.origin, INTEGRATION) == integration.head_sha


def test_create_worktree_on_another_host_takes_the_origin_task_branch(hosts: Hosts) -> None:
    from sdlc.vcs.worktree import WorktreeInput, create_worktree

    published = _publish_run(hosts)
    handle = _as(
        hosts.b,
        create_worktree,
        WorktreeInput(
            repo_path=hosts.b.repo,
            run_id=RUN,
            task_id="A",
            from_ref=published.integration_head,
            origin_url=str(hosts.origin),
        ),
    )
    assert handle.path == _task_path(hosts.b)
    assert handle.branch == TASK
    assert _head(handle.path) == published.task_head
    assert handle.branch_point == published.integration_head


def test_create_worktree_pushes_a_new_task_branch_to_origin(hosts: Hosts) -> None:
    from sdlc.vcs.worktree import WorktreeInput, create_worktree

    integration = _publish_integration(hosts)
    handle = _as(
        hosts.b,
        create_worktree,
        WorktreeInput(
            repo_path=hosts.b.repo,
            run_id=RUN,
            task_id="B",
            from_ref=integration,
            origin_url=str(hosts.origin),
        ),
    )
    assert _origin_branch(hosts.origin, f"sdlc/{RUN}/B") == _head(handle.path) == integration


# ---------------------------------------------------------------------- the task and the merge


def _patch_harness(monkeypatch: pytest.MonkeyPatch, files: dict[str, str]) -> None:
    from sdlc.core.models import HarnessKind

    activities = importlib.import_module("sdlc.stages.code.activities")
    monkeypatch.setitem(activities.HARNESSES, HarnessKind.CLAUDE_CODE, _writing_harness(files))


def test_run_coding_task_on_another_host_checks_out_and_pushes_the_task_branch(
    hosts: Hosts, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdlc.core.models import HarnessKind
    from sdlc.stages.code.activities import CodingTaskInput, run_coding_task

    _publish_run(hosts)
    _patch_harness(monkeypatch, {"B.txt": "from host B\n"})
    path = _task_path(hosts.b)
    result = _as(
        hosts.b,
        run_coding_task,
        CodingTaskInput(
            harness=HarnessKind.CLAUDE_CODE,
            prompt="p",
            worktree=path,
            source=_source(hosts.b.repo, hosts.origin, TASK),
        ),
    )
    assert result.exit_code == 0
    assert os.path.isfile(os.path.join(path, "B.txt"))
    assert _origin_branch(hosts.origin, TASK) == _head(path)
    assert _origin_show(hosts.origin, f"{TASK}:B.txt") == "from host B\n"


def test_merge_on_another_host_rebuilds_the_integration_and_pushes_it(hosts: Hosts) -> None:
    from sdlc.vcs.integration import MergeInput, merge_into_integration

    _publish_run(hosts)
    path = _integration_path(hosts.b)
    result = _as(
        hosts.b,
        merge_into_integration,
        MergeInput(
            repo_path=hosts.b.repo,
            run_id=RUN,
            task_branch=TASK,
            integration_path=path,
            origin_url=str(hosts.origin),
        ),
    )
    assert result.merged is True and result.conflict is False
    assert _head(path) == result.integration_head
    assert _origin_branch(hosts.origin, INTEGRATION) == result.integration_head
    assert _origin_show(hosts.origin, f"{INTEGRATION}:A.txt") == "from task A\n"


def test_a_merge_retry_after_the_push_returns_the_same_head(hosts: Hosts) -> None:
    from sdlc.vcs.integration import MergeInput, merge_into_integration

    _publish_run(hosts)
    inp = MergeInput(
        repo_path=hosts.b.repo,
        run_id=RUN,
        task_branch=TASK,
        integration_path=_integration_path(hosts.b),
        origin_url=str(hosts.origin),
    )
    first = _as(hosts.b, merge_into_integration, inp)
    second = _as(hosts.b, merge_into_integration, inp)
    assert second.merged is True
    assert second.integration_head == first.integration_head
    assert _origin_branch(hosts.origin, INTEGRATION) == first.integration_head


def test_a_merge_on_a_host_with_no_clone_makes_the_clone_first(
    hosts: Hosts, tmp_path: Path
) -> None:
    from sdlc.vcs.integration import MergeInput, merge_into_integration

    _publish_run(hosts)
    fresh = Host(repo=str(tmp_path / "fresh" / "repo"), root=str(tmp_path / "fresh" / "wt"))
    result = _as(
        fresh,
        merge_into_integration,
        MergeInput(
            repo_path=fresh.repo,
            run_id=RUN,
            task_branch=TASK,
            integration_path=_integration_path(fresh),
            origin_url=str(hosts.origin),
        ),
    )
    assert result.merged is True
    assert _origin_branch(hosts.origin, INTEGRATION) == result.integration_head


def test_open_pull_request_on_another_host_makes_the_worktree_first(hosts: Hosts) -> None:
    from sdlc.stages.merge.activities import NO_GITHUB_ORIGIN, PROpenInput, open_pull_request

    published = _publish_run(hosts)
    path = _integration_path(hosts.b)
    result = _as(
        hosts.b,
        open_pull_request,
        PROpenInput(
            worktree=path,
            title="T221",
            body="stateless",
            base_branch="main",
            require_github=False,
            source=_source(hosts.b.repo, hosts.origin, INTEGRATION),
        ),
    )
    assert result == NO_GITHUB_ORIGIN
    assert _head(path) == published.integration_head


# ---------------------------------------------------------------------- the checks on host B


def test_run_test_suite_on_another_host_runs_in_a_checkout_of_the_task(hosts: Hosts) -> None:
    from sdlc.stages.qa.activities import QAInput, run_test_suite

    published = _publish_run(hosts)
    path = _task_path(hosts.b)
    report = _as(
        hosts.b,
        run_test_suite,
        QAInput(worktree=path, test_cmd="true", source=_source(hosts.b.repo, hosts.origin, TASK)),
    )
    assert report.tests_passed is True
    assert _head(path) == published.task_head


def test_run_lint_on_another_host_runs_in_a_checkout_of_the_task(hosts: Hosts) -> None:
    from sdlc.stages.qa.activities import LintInput, run_lint

    _publish_run(hosts)
    path = _task_path(hosts.b)
    ok, _ = _as(
        hosts.b,
        run_lint,
        LintInput(worktree=path, lint_cmd="true", source=_source(hosts.b.repo, hosts.origin, TASK)),
    )
    assert ok is True
    assert os.path.isdir(path)


def test_get_task_diff_on_another_host_reads_the_task_branch(hosts: Hosts) -> None:
    from sdlc.vcs.git import DiffInput, get_task_diff

    published = _publish_run(hosts)
    artifact = _as(
        hosts.b,
        get_task_diff,
        DiffInput(
            worktree=_task_path(hosts.b),
            branch_point=published.integration_head,
            source=_source(hosts.b.repo, hosts.origin, TASK),
        ),
    )
    assert artifact.files == ["A.txt"]


COBERTURA = (
    '<?xml version="1.0"?>\n'
    '<coverage line-rate="0.9" version="1">'
    '<packages><package name="p"><classes>'
    '<class name="A" filename="A.txt" line-rate="0.9"><lines/></class>'
    "</classes></package></packages></coverage>\n"
)


def test_coverage_measured_on_host_a_reads_not_collected_on_host_b(hosts: Hosts) -> None:
    """The limit, to be documented: coverage.xml is a file a test run leaves in a worktree, and it
    does not travel. Host A measures it; host B has no file, so the check reads NOT_COLLECTED."""
    from sdlc.measurement import CollectionState
    from sdlc.stages.merge.activities import CoverageInput, measure_coverage

    _publish_run(hosts)
    (Path(_task_path(hosts.a)) / "coverage.xml").write_text(COBERTURA, encoding="utf-8")
    on_a = _as(
        hosts.a,
        measure_coverage,
        CoverageInput(worktree=_task_path(hosts.a), changed_files=["A.txt"]),
    )
    on_b = _as(
        hosts.b,
        measure_coverage,
        CoverageInput(
            worktree=_task_path(hosts.b),
            changed_files=["A.txt"],
            source=_source(hosts.b.repo, hosts.origin, TASK),
        ),
    )
    assert on_a.coverage.state is CollectionState.MEASURED
    assert on_b.coverage.state is CollectionState.NOT_COLLECTED


def test_scoped_security_scan_on_another_host_remakes_the_base_from_base_sha(hosts: Hosts) -> None:
    from sdlc.measurement import CollectionState
    from sdlc.stages.qa.activities import ScopedSecurityScanInput, scoped_security_scan

    published = _publish_run(hosts)
    base = os.path.join(hosts.b.root, RUN, "base")  # a base path this host does not have
    report = _as(
        hosts.b,
        scoped_security_scan,
        ScopedSecurityScanInput(
            worktree=_task_path(hosts.b),
            base_worktree=base,
            base_sha=published.main,
            source=_source(hosts.b.repo, hosts.origin, TASK),
        ),
    )
    assert report.state is CollectionState.MEASURED
    assert _head(base) == published.main


def test_integration_checks_on_another_host_run_in_the_checkout(hosts: Hosts) -> None:
    from sdlc.stages.merge.activities import IntegrationChecksInput, run_integration_checks

    published = _publish_run(hosts)
    path = _task_path(hosts.b)
    checks = _as(
        hosts.b,
        run_integration_checks,
        IntegrationChecksInput(
            worktree=path,
            changed_files=["A.txt"],
            source=_source(hosts.b.repo, hosts.origin, TASK),
        ),
    )
    assert checks.toolchain is None
    assert _head(path) == published.task_head


# ------------------------------------------------------------------------------ the plumbing


SOURCED_INPUTS = [
    ("sdlc.stages.qa.activities", "QAInput"),
    ("sdlc.stages.qa.activities", "LintInput"),
    ("sdlc.vcs.git", "DiffInput"),
    ("sdlc.stages.merge.activities", "CoverageInput"),
    ("sdlc.stages.merge.activities", "IntegrationChecksInput"),
    ("sdlc.stages.qa.activities", "ScopedSecurityScanInput"),
    ("sdlc.stages.merge.activities", "PROpenInput"),
    ("sdlc.stages.code.activities", "CodingTaskInput"),
    ("sdlc.vcs.integration", "BaseWorktreeInput"),
]


@pytest.mark.parametrize("module, name", SOURCED_INPUTS, ids=[n for _, n in SOURCED_INPUTS])
def test_each_listed_input_gains_a_source_defaulting_to_none(module: str, name: str) -> None:
    cls = getattr(importlib.import_module(module), name)
    fields = {f.name: f for f in dataclasses.fields(cls)}
    assert "source" in fields, f"{name} has no source"
    assert fields["source"].default is None


@pytest.mark.parametrize(
    "module, name",
    [
        ("sdlc.vcs.integration", "IntegrationHandle"),
        ("sdlc.vcs.worktree", "WorktreeInput"),
        ("sdlc.vcs.integration", "MergeInput"),
    ],
    ids=["IntegrationHandle", "WorktreeInput", "MergeInput"],
)
def test_the_handle_and_the_worktree_and_merge_inputs_gain_an_origin_url(
    module: str, name: str
) -> None:
    cls = getattr(importlib.import_module(module), name)
    fields = {f.name: f for f in dataclasses.fields(cls)}
    assert "origin_url" in fields, f"{name} has no origin_url"
    assert fields["origin_url"].default is None


def test_scoped_security_scan_gains_a_base_sha_defaulting_empty() -> None:
    from sdlc.stages.qa.activities import ScopedSecurityScanInput

    fields = {f.name: f for f in dataclasses.fields(ScopedSecurityScanInput)}
    assert "base_sha" in fields
    assert fields["base_sha"].default == ""


def test_stage_services_answers_checkout_from_a_held_map_and_gains_no_field() -> None:
    """The protocol is frozen at eleven services, so checkout is a method fed by hold_checkouts,
    not a field: a fresh StageServices has no source for a worktree, and a held map answers."""
    from sdlc.core.context import StageServices
    from sdlc.vcs.models import CheckoutSource

    assert "checkout" not in {f.name for f in dataclasses.fields(StageServices)}
    services = StageServices(
        **{f.name: (lambda *a, **k: None) for f in dataclasses.fields(StageServices)}
    )
    assert services.checkout("x") is None

    source = CheckoutSource(repo_path="/repo", origin_url="/origin.git", branch=TASK)
    services.hold_checkouts({"x": source})
    assert services.checkout("x") is source
    assert services.checkout("y") is None


def test_the_worker_pools_doc_says_each_sandbox_host_needs_its_own_base_clone() -> None:
    text = " ".join(
        (REPO / "docs" / "operations" / "worker-pools.md").read_text(encoding="utf-8").split()
    )
    assert re.search(r"own base clone", text), (
        "no statement that each sandbox host has its own base clone"
    )
    assert "push rights" in text
    assert "CR-P3-05" in text
