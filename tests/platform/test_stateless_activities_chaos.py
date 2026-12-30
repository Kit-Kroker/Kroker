"""027 T221 (be4) adversarial rows: a run's branches survive a second host, a retry, hostile input.

The contract is .workspace/tmp/be4/t221/contract.md (option A). Each row here stands on the
feature's guarantees that the happy suite (test_stateless_activities.py) does not press: a moved or
diverged branch is never overwritten, even with uncommitted work in its worktree; a retry after a
partial success returns the same head and writes nothing twice; a credential in an origin URL never
reaches an error, a returned URL, or a log line; a prod or idp run without an origin writes nothing
and pushes nowhere else; a branch or origin URL that starts with a dash, or uses ext::,
never runs as a git option.

Every row is RED until the feature lands. Today ``sdlc.vcs.checkout`` does not exist, so the rows
fail at their import (ImportError) or at a missing ``source`` or ``origin_url`` field (TypeError).
The sdlc modules are imported inside each test body. Calls that could hang are bounded by a thread
timeout, so a stuck git process fails the row instead of the run.

Rows that pass the day the feature lands, and do not go red again, are guards against regressions:
a dash-prefixed string reaching git as an option is refused by git or by the activity, so the
marker file is never written. The marker is a file a hostile ``--upload-pack`` would create.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import inspect
import os
import shutil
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
EXEC = "exec-1"
BOUND_SECONDS = 60  # one git call, one activity: a hang fails the row here
SECRET = "ghp_SECRETTOKEN"
DEAD_PORT = "http://127.0.0.1:9"  # nothing listens here: a connection is refused at once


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


def _as(host: Host, fn: Callable[..., Any], inp: Any, *, execution: str = EXEC) -> Any:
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


def _attempt(call: Callable[[], Any]) -> tuple[str, Any]:
    """('returned', value) or ('raised', exception) for one bounded call."""
    try:
        return "returned", _bounded(call)
    except Exception as exc:  # noqa: BLE001 - every failure mode is what the row classifies
        return "raised", exc


def _refusal(type_: str, retryable: bool, call: Callable[[], Any]) -> ApplicationError:
    with pytest.raises(ApplicationError) as found:
        call()
    assert found.value.type == type_, str(found.value)
    assert found.value.non_retryable is (not retryable), str(found.value)
    return found.value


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


def _commit(path: str | Path, name: str, text: str) -> None:
    (Path(path) / name).write_text(text, encoding="utf-8")
    run_git(["add", "-A"], path)
    run_git(["commit", "-qm", f"work on {name}"], path)


def _integration_path(host: Host) -> str:
    return os.path.join(host.root, RUN, "integration")


def _task_path(host: Host, task: str = "A") -> str:
    return os.path.join(host.root, RUN, task)


def _publish_integration(hosts: Hosts) -> str:
    """Host A cuts the integration branch from main in its own worktree, and pushes it."""
    path = _integration_path(hosts.a)
    run_git(["worktree", "add", "-q", "-b", INTEGRATION, path, "main"], hosts.a.repo)
    run_git(["push", "-q", "origin", INTEGRATION], hosts.a.repo)
    return _head(path)


def _publish_task(hosts: Hosts) -> str:
    path = _task_path(hosts.a)
    run_git(["worktree", "add", "-q", "-b", TASK, path, INTEGRATION], hosts.a.repo)
    _commit(path, "A.txt", "from task A\n")
    run_git(["push", "-q", "origin", TASK], hosts.a.repo)
    return _head(path)


def _publish_run(hosts: Hosts) -> tuple[str, str]:
    """(integration head, task head) as host A pushed them to the origin."""
    integration = _publish_integration(hosts)
    return integration, _publish_task(hosts)


def _source(repo: str, origin_url: str, branch: str) -> Any:
    from sdlc.vcs.models import CheckoutSource

    return CheckoutSource(repo_path=repo, origin_url=origin_url, branch=branch)


# ----------------------------------------------- moved and diverged branches never overwritten


def test_a_diverged_branch_refused_keeps_both_heads_and_the_dirty_worktree(hosts: Hosts) -> None:
    """Host A has its own commit on the task branch; host B pushed a different one. The sync
    refuses non-retryably, and neither head moves: the origin keeps B's, A keeps its own, and
    the agent's uncommitted notes stay on disk."""
    from sdlc.vcs.checkout import sync_branch

    _publish_integration(hosts)
    path_a = _task_path(hosts.a)
    run_git(["worktree", "add", "-q", "-b", TASK, path_a, INTEGRATION], hosts.a.repo)
    _commit(path_a, "A.txt", "from host A\n")
    run_git(["fetch", "-q", "origin"], hosts.b.repo)
    path_b = _task_path(hosts.b)
    run_git(["worktree", "add", "-q", "-b", TASK, path_b, f"origin/{INTEGRATION}"], hosts.b.repo)
    _commit(path_b, "B.txt", "from host B\n")
    run_git(["push", "-q", "origin", TASK], hosts.b.repo)
    local_a, origin_b = _head(path_a), _origin_branch(hosts.origin, TASK)
    (Path(path_a) / "notes.txt").write_text("half-written by the agent\n", encoding="utf-8")

    _refusal("BranchDiverged", False, lambda: _bounded(sync_branch, path_a, TASK))
    assert _head(path_a) == local_a
    assert _origin_branch(hosts.origin, TASK) == origin_b
    assert (Path(path_a) / "notes.txt").read_text(encoding="utf-8") == (
        "half-written by the agent\n"
    )


def test_a_fast_forward_keeps_an_untracked_file_the_origin_commit_does_not_touch(
    hosts: Hosts,
) -> None:
    """Origin moves ahead by host B's commit. Host A's checked-out task branch fast-forwards, and
    the agent's untracked draft (a file the incoming commit does not name) is still there."""
    from sdlc.vcs.checkout import sync_branch

    _, task_head = _publish_run(hosts)
    run_git(["fetch", "-q", "origin"], hosts.b.repo)
    path_b = _task_path(hosts.b)
    run_git(["worktree", "add", "-q", "-b", TASK, path_b, f"origin/{TASK}"], hosts.b.repo)
    _commit(path_b, "B.txt", "from host B\n")
    run_git(["push", "-q", "origin", TASK], hosts.b.repo)
    moved = _origin_branch(hosts.origin, TASK)
    assert moved != task_head

    path_a = _task_path(hosts.a)
    (Path(path_a) / "draft.md").write_text("my draft\n", encoding="utf-8")
    assert _bounded(sync_branch, path_a, TASK) is True
    assert _head(path_a) == moved
    assert (Path(path_a) / "draft.md").read_text(encoding="utf-8") == "my draft\n"


def test_a_fast_forward_never_overwrites_an_untracked_file_the_origin_commit_adds(
    hosts: Hosts,
) -> None:
    """The incoming origin commit adds ``C.txt``, and host A already has its own untracked
    ``C.txt``. A checkout that resets the worktree would overwrite that draft. Either the sync
    refuses (ApplicationError), or it succeeds and keeps the draft: it never loses it."""
    from sdlc.vcs.checkout import sync_branch

    _publish_run(hosts)
    run_git(["fetch", "-q", "origin"], hosts.b.repo)
    path_b = _task_path(hosts.b)
    run_git(["worktree", "add", "-q", "-b", TASK, path_b, f"origin/{TASK}"], hosts.b.repo)
    _commit(path_b, "C.txt", "the origin's C\n")
    run_git(["push", "-q", "origin", TASK], hosts.b.repo)

    path_a = _task_path(hosts.a)
    (Path(path_a) / "C.txt").write_text("my draft of C\n", encoding="utf-8")
    kind, _ = _attempt(lambda: sync_branch(path_a, TASK))
    assert kind in {"returned", "raised"}
    assert (Path(path_a) / "C.txt").read_text(encoding="utf-8") == "my draft of C\n"


def test_a_merge_refuses_an_integration_branch_that_diverged_on_the_origin(hosts: Hosts) -> None:
    """Host A holds a local integration commit nobody pushed; host B pushed a different one. The
    merge on host A refuses as a non-retryable BranchDiverged; the origin keeps host B's head."""
    from sdlc.vcs.integration import MergeInput, merge_into_integration

    _publish_run(hosts)
    _commit(_integration_path(hosts.a), "local.txt", "a local merge on A\n")
    local_a = _head(_integration_path(hosts.a))

    run_git(["fetch", "-q", "origin"], hosts.b.repo)
    path_b = _integration_path(hosts.b)
    run_git(
        ["worktree", "add", "-q", "-b", INTEGRATION, path_b, f"origin/{INTEGRATION}"], hosts.b.repo
    )
    _commit(path_b, "remote.txt", "a merge on B\n")
    run_git(["push", "-q", "origin", INTEGRATION], hosts.b.repo)
    origin_b = _origin_branch(hosts.origin, INTEGRATION)

    inp = MergeInput(
        repo_path=hosts.a.repo,
        run_id=RUN,
        task_branch=TASK,
        integration_path=_integration_path(hosts.a),
        origin_url=str(hosts.origin),
    )
    _refusal("BranchDiverged", False, lambda: _bounded(_as, hosts.a, merge_into_integration, inp))
    assert _origin_branch(hosts.origin, INTEGRATION) == origin_b
    assert _head(_integration_path(hosts.a)) == local_a


# -------------------------------------------------------------------- retries after partial success


def test_pushing_the_same_head_twice_is_not_a_moved_branch(hosts: Hosts) -> None:
    """A retry after a push that already reached origin pushes the same head again. That is up to
    date, not a rejected non-fast-forward, so the second push returns cleanly."""
    from sdlc.vcs.checkout import push_branch

    _publish_integration(hosts)
    path = _task_path(hosts.a)
    run_git(["worktree", "add", "-q", "-b", TASK, path, INTEGRATION], hosts.a.repo)
    _commit(path, "A.txt", "from task A\n")
    _bounded(push_branch, path, TASK)
    head = _head(path)
    assert _bounded(push_branch, path, TASK) is None
    assert _origin_branch(hosts.origin, TASK) == head


def test_syncing_a_branch_twice_gives_the_same_answer_and_head(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import sync_branch

    _, task_head = _publish_run(hosts)
    first = _bounded(sync_branch, hosts.b.repo, TASK)
    head_after_first = _head(hosts.b.repo, TASK)
    second = _bounded(sync_branch, hosts.b.repo, TASK)
    assert first is True and second is True
    assert _head(hosts.b.repo, TASK) == head_after_first == task_head


def test_a_second_create_worktree_on_the_same_host_keeps_the_origin_task_head(hosts: Hosts) -> None:
    from sdlc.vcs.worktree import WorktreeInput, create_worktree

    integration, task_head = _publish_run(hosts)
    inp = WorktreeInput(
        repo_path=hosts.b.repo,
        run_id=RUN,
        task_id="A",
        from_ref=integration,
        origin_url=str(hosts.origin),
    )
    first = _bounded(_as, hosts.b, create_worktree, inp)
    second = _bounded(_as, hosts.b, create_worktree, inp)
    assert second.path == first.path == _task_path(hosts.b)
    assert _head(second.path) == task_head
    assert _origin_branch(hosts.origin, TASK) == task_head


def test_a_merge_retry_after_the_integration_worktree_was_lost_adds_no_second_merge(
    hosts: Hosts,
) -> None:
    """The merge pushed the integration branch, then host B lost its worktree directory. The
    retry re-makes the worktree and returns the same head: no second merge commit, no move."""
    from sdlc.vcs.integration import MergeInput, merge_into_integration

    _publish_run(hosts)
    path = _integration_path(hosts.b)
    inp = MergeInput(
        repo_path=hosts.b.repo,
        run_id=RUN,
        task_branch=TASK,
        integration_path=path,
        origin_url=str(hosts.origin),
    )
    first = _bounded(_as, hosts.b, merge_into_integration, inp)
    shutil.rmtree(path)
    run_git(["worktree", "prune"], hosts.b.repo)

    second = _bounded(_as, hosts.b, merge_into_integration, inp)
    assert second.merged is True
    assert second.integration_head == first.integration_head
    assert _origin_branch(hosts.origin, INTEGRATION) == first.integration_head


def test_a_non_git_directory_at_the_repo_path_keeps_its_files(hosts: Hosts, tmp_path: Path) -> None:
    """A crashed earlier attempt left a directory at the repo path with a file in it and no git
    repository. Whatever ensure_checkout does (clone, refuse), it never deletes the file."""
    from sdlc.vcs.checkout import ensure_checkout

    repo = tmp_path / "stray" / "repo"
    repo.mkdir(parents=True)
    (repo / "keep.txt").write_text("a crashed attempt's notes\n", encoding="utf-8")
    _attempt(
        lambda: ensure_checkout(_source(str(repo), str(hosts.origin), TASK), _task_path(hosts.b))
    )
    assert (repo / "keep.txt").read_text(encoding="utf-8") == "a crashed attempt's notes\n"


# ------------------------------------------------------------------- credentials never leak


@pytest.mark.parametrize(
    "url",
    [
        f"https://{SECRET}@example.com/acme/run.git",
        "https://maria:p%40ss@example.com/acme/run.git",
        "https://x-access-token:hunter2@example.com/acme/run.git",
    ],
    ids=["token-only", "percent-encoded-password", "token-as-password"],
)
def test_origin_url_returns_no_userinfo_for_an_https_origin(hosts: Hosts, url: str) -> None:
    """An https origin's userinfo (a token as the login, or a password) is never part of the
    origin URL the run carries: the host and path stay, the credential does not."""
    from sdlc.vcs.checkout import origin_url

    run_git(["remote", "set-url", "origin", url], hosts.a.repo)
    returned = _bounded(origin_url, hosts.a.repo)
    assert returned is not None and "example.com/acme/run.git" in returned, returned
    assert "@" not in returned, returned
    for secret in (SECRET, "p%40ss", "hunter2"):
        assert secret not in returned, returned


def test_a_fetch_that_cannot_reach_origin_is_an_error_not_a_missing_branch(hosts: Hosts) -> None:
    """Origin is unreachable. Sync must raise. Returning False would tell a caller the origin
    lacks the branch, and a create-from-base path would then cut a second run branch."""
    from sdlc.vcs.checkout import sync_branch

    _publish_run(hosts)
    run_git(["remote", "set-url", "origin", f"{DEAD_PORT}/acme.git"], hosts.a.repo)
    kind, value = _attempt(lambda: sync_branch(hosts.a.repo, TASK))
    assert kind == "raised", (kind, value)


def test_a_fetch_failure_names_no_token_from_the_origin_url(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import sync_branch

    _publish_run(hosts)
    run_git(["remote", "set-url", "origin", f"https://{SECRET}@127.0.0.1:9/acme.git"], hosts.a.repo)
    kind, value = _attempt(lambda: sync_branch(hosts.a.repo, TASK))
    assert kind == "raised", (kind, value)
    assert SECRET not in str(value) and SECRET not in repr(value)


def test_a_clone_failure_names_no_token_from_the_source_origin(
    hosts: Hosts, tmp_path: Path
) -> None:
    from sdlc.vcs.checkout import ensure_checkout

    source = _source(
        str(tmp_path / "fresh" / "repo"), f"https://{SECRET}@127.0.0.1:9/acme.git", TASK
    )
    kind, value = _attempt(lambda: ensure_checkout(source, _task_path(hosts.b)))
    assert kind == "raised", (kind, value)
    assert SECRET not in str(value) and SECRET not in repr(value)


def test_a_push_failure_names_no_token_in_a_token_only_origin(hosts: Hosts) -> None:
    from sdlc.vcs.checkout import push_branch

    run_git(["remote", "set-url", "origin", f"https://{SECRET}@127.0.0.1:9/acme.git"], hosts.a.repo)
    kind, value = _attempt(lambda: push_branch(hosts.a.repo, "main"))
    assert kind == "raised", (kind, value)
    assert SECRET not in str(value) and SECRET not in repr(value)


# ---------------------------------------------- prod or idp without an origin, or unreachable


def test_setup_under_prod_without_an_origin_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refused means nothing written: no integration branch in the repo, no worktree on disk."""
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    monkeypatch.setenv("KROKER_PROFILE", "prod")
    repo = tmp_path / "alone"
    repo.mkdir()
    run_git(["init", "-q", "-b", "main"], repo)
    _identify(repo)
    (repo / "README.md").write_text("alone\n", encoding="utf-8")
    run_git(["add", "-A"], repo)
    run_git(["commit", "-qm", "alone"], repo)
    host = Host(repo=str(repo), root=str(tmp_path / "wt"))

    _refusal(
        "NoOrigin",
        False,
        lambda: _bounded(
            _as,
            host,
            setup_integration_branch,
            IntegrationInput(repo_path=host.repo, run_id=RUN, base_branch="main"),
        ),
    )
    assert _sha_of(repo, f"refs/heads/{INTEGRATION}") is None
    assert not os.path.exists(_integration_path(host))


def test_setup_under_prod_never_pushes_to_a_non_origin_remote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The repo's only remote is named ``upstream``. The run's origin is absent, so prod refuses;
    it must not treat ``upstream`` as the origin and push the integration branch there."""
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    monkeypatch.setenv("KROKER_PROFILE", "prod")
    upstream = tmp_path / "upstream.git"
    run_git(["init", "--bare", "-q", "-b", "main", str(upstream)], tmp_path)
    repo = tmp_path / "fork"
    repo.mkdir()
    run_git(["init", "-q", "-b", "main"], repo)
    _identify(repo)
    (repo / "README.md").write_text("fork\n", encoding="utf-8")
    run_git(["add", "-A"], repo)
    run_git(["commit", "-qm", "fork"], repo)
    run_git(["remote", "add", "upstream", str(upstream)], repo)
    run_git(["push", "-q", "upstream", "main"], repo)
    host = Host(repo=str(repo), root=str(tmp_path / "wt"))

    _refusal(
        "NoOrigin",
        False,
        lambda: _bounded(
            _as,
            host,
            setup_integration_branch,
            IntegrationInput(repo_path=host.repo, run_id=RUN, base_branch="main"),
        ),
    )
    assert _sha_of(upstream.parent, f"refs/heads/{INTEGRATION}", "--git-dir", str(upstream)) is None


def test_setup_under_prod_with_an_unreachable_origin_is_an_error_not_a_local_head(
    hosts: Hosts, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Under prod the integration branch must reach origin. A push that cannot reach it is an
    error; the setup must not hand back a local-only head that origin does not hold. Called
    outside an activity, so the stale-branch cleanup (which lists origin first) cannot raise
    on its own and hide what the setup does with the origin."""
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    monkeypatch.setenv("KROKER_PROFILE", "prod")
    monkeypatch.setenv("SDLC_WORKTREES_ROOT", str(tmp_path / "wt"))
    run_git(["remote", "set-url", "origin", f"{DEAD_PORT}/acme.git"], hosts.a.repo)
    inp = IntegrationInput(repo_path=hosts.a.repo, run_id=RUN, base_branch="main")
    kind, value = _attempt(lambda: asyncio.run(setup_integration_branch(inp)))
    assert kind == "raised", (kind, value)


# ------------------------------------------------- hostile strings never reach git as options


def test_sync_branch_takes_a_dash_branch_as_a_name_and_never_runs_upload_pack(
    hosts: Hosts, tmp_path: Path
) -> None:
    from sdlc.vcs.checkout import sync_branch

    marker = tmp_path / "pwned-sync"
    kind, value = _attempt(lambda: sync_branch(hosts.a.repo, f"--upload-pack=touch {marker}"))
    assert not marker.exists(), "a branch name ran a command"
    assert kind == "raised", (kind, value)


def test_push_branch_takes_a_dash_branch_as_a_name_and_never_runs_receive_pack(
    hosts: Hosts, tmp_path: Path
) -> None:
    from sdlc.vcs.checkout import push_branch

    marker = tmp_path / "pwned-push"
    kind, value = _attempt(lambda: push_branch(hosts.a.repo, f"--receive-pack=touch {marker}"))
    assert not marker.exists(), "a branch name ran a command"
    assert kind == "raised", (kind, value)


def test_ensure_checkout_takes_a_dash_origin_url_as_an_address_never_an_option(
    hosts: Hosts, tmp_path: Path
) -> None:
    from sdlc.vcs.checkout import ensure_checkout

    marker = tmp_path / "pwned-clone"
    source = _source(str(tmp_path / "fresh" / "repo"), f"--upload-pack=touch {marker}", TASK)
    kind, value = _attempt(lambda: ensure_checkout(source, _task_path(hosts.b)))
    assert not marker.exists(), "an origin URL ran a command"
    assert kind == "raised", (kind, value)


def test_ensure_checkout_refuses_the_ext_transport_as_an_origin(
    hosts: Hosts, tmp_path: Path
) -> None:
    """git's ``ext::`` transport runs a command named in the URL. A run's origin is a remote the
    operator set up, not a helper command; the clone must refuse it and the command must not run."""
    from sdlc.vcs.checkout import ensure_checkout

    marker = tmp_path / "pwned-ext"
    source = _source(str(tmp_path / "fresh" / "repo"), f"ext::sh -c touch% {marker}", TASK)
    kind, value = _attempt(lambda: ensure_checkout(source, _task_path(hosts.b)))
    assert not marker.exists(), "the ext transport ran a command"
    assert kind == "raised", (kind, value)


@pytest.mark.parametrize(
    "branch",
    ["", "main\n--upload-pack=touch {marker}", "-d", "a branch with spaces"],
    ids=["empty", "newline-then-option", "dash-only", "spaces"],
)
def test_ensure_checkout_refuses_a_branch_that_is_no_refname(
    hosts: Hosts, tmp_path: Path, branch: str
) -> None:
    """An empty branch, a newline that smuggles a second argument, or a dash-only name is not a
    branch of the run. The checkout is refused; nothing is cloned, created or run."""
    from sdlc.vcs.checkout import ensure_checkout

    marker = tmp_path / "pwned-branch"
    name = branch.replace("{marker}", str(marker))
    source = _source(hosts.b.repo, str(hosts.origin), name)
    path = _task_path(hosts.b, "Z")
    kind, value = _attempt(lambda: ensure_checkout(source, path))
    assert not marker.exists(), "a branch name ran a command"
    assert kind == "raised", (kind, value)
    assert not os.path.exists(path)
