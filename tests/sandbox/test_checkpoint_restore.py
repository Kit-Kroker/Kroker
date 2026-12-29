"""027 T210 (stage BE-4): checkpoints and session snapshots, round A (FR-PLT-021, NFR-P7-11).

The contract is .workspace/tmp/be4/t210/contract.md; the edge rows live in
test_checkpoint_restore_chaos.py. Here: the naming of a checkpoint's branch, the push of a
checkpoint to a local bare origin, the snapshot a checkpoint stores, the restore of a worktree and
of session files, both arms of the profile rule, the compaction of a session, the wiring, and one
``docker`` round trip on a real container tier: take a checkpoint, lose the sandbox and the
worktree, restore both, and find the session file back in the sandbox's HOME.

Every test is RED until the feature lands: the modules named here do not exist yet. The sdlc
modules are imported inside the helpers and the tests, so each test is judged on its own. The
artifact store is a LocalFileStore under SDLC_ARTIFACT_ROOT; the origin is a bare repository in
tmp_path. The engine tier is the task-sandbox fake (tests/sandbox/task_fakes.py), whose
``get_tree`` answers the tar a real engine returns: ``./``-prefixed members, as
``tar -c -C <path> .`` writes them.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import io
import json
import logging
import shutil
import subprocess
import tarfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.sandbox.engine import docker_row
from tests.sandbox.task_fakes import FakeRuntime

RUN = "run-1"
TASK = "t1"
TASK_BRANCH = "sdlc/run-1/t1"
SNAPSHOT_NAME = "t1.snapshot.tar.gz"
ALLOWED_SESSION = ".claude/projects/-tmp-workspace/sess-1.jsonl"


# ------------------------------------------------------------------------------ helpers


def _git(args: list[str], cwd: Path | str) -> str:
    done = subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)
    return done.stdout.strip()


def _origin_ref(origin: Path, branch: str) -> str | None:
    """The sha the bare origin holds for ``branch``, or None when it holds none."""
    done = subprocess.run(
        ["git", "--git-dir", str(origin), "rev-parse", "--verify", "-q", f"refs/heads/{branch}"],
        capture_output=True,
        text=True,
    )
    return done.stdout.strip() or None


def _call(fn: Any, inp: Any) -> Any:
    """An activity called in-process: awaited when it is a coroutine function, called otherwise."""
    out = fn(inp)
    return asyncio.run(out) if inspect.isawaitable(out) else out


def _checkpoint_fn() -> Any:
    from sdlc.sandbox.activities import sandbox_checkpoint

    return sandbox_checkpoint


def _restore_fn() -> Any:
    from sdlc.sandbox.activities import sandbox_restore

    return sandbox_restore


def _checkpoint_inp(worktree: Path, **kwargs: Any) -> Any:
    from sdlc.sandbox.checkpoint import SandboxCheckpointInput

    fields: dict[str, Any] = {
        "run_id": RUN,
        "task_id": TASK,
        "worktree": str(worktree),
        "harness": "claude_code",
        "session_id": "sess-1",
        "attempt": 2,
    }
    fields.update(kwargs)
    return SandboxCheckpointInput(**fields)


def _norm(name: str) -> str:
    return name[2:] if name.startswith("./") else name


def _members_of(data: bytes) -> dict[str, bytes]:
    """The regular files of a tar (plain or gzip), by name, with any ``./`` prefix taken off."""
    found: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tar:
        for member in tar.getmembers():
            if member.isfile():
                handle = tar.extractfile(member)
                assert handle is not None
                found[_norm(member.name)] = handle.read()
    return found


def _snapshot_members(record: Any) -> dict[str, bytes]:
    from sdlc.artifacts.store import artifact_store

    assert record.snapshot is not None, "a checkpoint stores its snapshot"
    return _members_of(artifact_store().get(record.snapshot))


def _plain_tar(files: dict[str, bytes]) -> bytes:
    """A plain tar of ``files``, ``./``-prefixed as a sandbox's ``get_tree`` answers."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f"./{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _session_ref(events: list[Any] | None = None, session_id: str = "sess-1") -> Any:
    """A harness session stored as the code stage stores one, its JSONL ref."""
    from sdlc.artifacts.store import artifact_store
    from sdlc.harness.models import HarnessSession, SessionEvent
    from sdlc.harness.session import session_to_jsonl

    if events is None:
        events = [SessionEvent(kind="model_turn", tokens_in=3, tokens_out=4)]
    session = HarnessSession(harness="claude_code", session_id=session_id, events=events)
    return artifact_store().put(
        "harness_session", RUN, f"{TASK}.jsonl", session_to_jsonl(session).encode("utf-8")
    )


# ------------------------------------------------------------------------------ fixtures


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The local artifact store under tmp_path; the profile is dev, the store is local."""
    root = tmp_path / "artifacts"
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(root))
    monkeypatch.delenv("SDLC_ARTIFACT_BACKEND", raising=False)
    monkeypatch.delenv("KROKER_PROFILE", raising=False)
    return root


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    bare = tmp_path / "origin.git"
    _git(["init", "--bare", "-q", "-b", "main", str(bare)], tmp_path)
    return bare


@pytest.fixture
def worktree(tmp_path: Path, origin: Path) -> Path:
    """A task's worktree: one commit on the task branch, with the bare origin as its origin."""
    wt = tmp_path / "wt"
    wt.mkdir()
    _git(["init", "-q", "-b", TASK_BRANCH], wt)
    _git(["config", "user.email", "t@t.co"], wt)
    _git(["config", "user.name", "sdlc-test"], wt)
    (wt / "src").mkdir()
    (wt / "src" / "a.py").write_text("print(1)\n", encoding="utf-8")
    _git(["add", "-A"], wt)
    _git(["commit", "-qm", "work"], wt)
    _git(["remote", "add", "origin", str(origin)], wt)
    return wt


@pytest.fixture
def process_runtime() -> Iterator[FakeRuntime]:
    """The worker's runtime for a row: the process tier, where no tree travels."""
    from sdlc.sandbox.policy import set_worker_runtime
    from sdlc.sandbox.runtime import NO_ISOLATION, SandboxTier

    runtime = FakeRuntime(tier=SandboxTier.PROCESS, isolation=NO_ISOLATION)
    set_worker_runtime(runtime)
    yield runtime
    set_worker_runtime(None)


@pytest.fixture
def engine_runtime() -> Iterator[Any]:
    """A factory of the worker's runtime in an engine tier; each call names the files HOME holds."""
    from sdlc.sandbox.policy import set_worker_runtime
    from sdlc.sandbox.runtime import SandboxTier

    def make(home_files: dict[str, bytes]) -> FakeRuntime:
        runtime = FakeRuntime(tier=SandboxTier.CONTAINER)
        runtime.tree = _plain_tar(home_files)
        set_worker_runtime(runtime)
        return runtime

    yield make
    set_worker_runtime(None)


HOME_FILES = {
    ALLOWED_SESSION: b'{"type":"session"}\n',
    ".claude/settings.json": b'{"model":"not-session"}\n',  # not under an allowlisted dir
    ".bashrc": b"export NOT_A_SESSION=1\n",
}


# ------------------------------------------------------------------------------ the branch name


def test_checkpoint_branch_is_the_prefixed_pair_and_a_valid_ref() -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    name = checkpoint_branch(RUN, TASK)
    assert name == "sdlc-checkpoint/run-1/t1"
    assert (
        subprocess.run(
            ["git", "check-ref-format", f"refs/heads/{name}"], capture_output=True
        ).returncode
        == 0
    )


def test_checkpoint_branch_is_outside_the_task_branch_namespace() -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    name = checkpoint_branch(RUN, TASK)
    assert not name.startswith("sdlc/")
    assert name != TASK_BRANCH


@pytest.mark.parametrize(
    "run_id, task_id",
    [
        ("run 1", "t 1"),
        ("../escape", "t1"),
        ("run..one", "t1"),
        ("run.lock", "t1.lock"),
        ("ünïcode", "tâsk"),
        ("", ""),
        ("-leading", "t1"),
    ],
)
def test_checkpoint_branch_is_a_valid_ref_for_awkward_inputs(run_id: str, task_id: str) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    name = checkpoint_branch(run_id, task_id)
    assert (
        subprocess.run(
            ["git", "check-ref-format", f"refs/heads/{name}"], capture_output=True
        ).returncode
        == 0
    ), name


def test_checkpoint_branch_is_deterministic_and_distinguishes_sanitised_inputs() -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    assert checkpoint_branch(RUN, TASK) == checkpoint_branch(RUN, TASK)
    # "a b" and "a-b" sanitise alike; the hash that sanitising adds keeps them apart
    assert checkpoint_branch("a b", TASK) != checkpoint_branch("a-b", TASK)


def test_the_input_and_record_carry_the_contract_defaults() -> None:
    from sdlc.sandbox.checkpoint import CheckpointRecord, RestoreRecord, SandboxCheckpointInput

    inp = SandboxCheckpointInput(run_id=RUN, task_id=TASK, worktree="/w")
    assert inp.harness is None and inp.session_id is None and inp.session_ref is None
    assert inp.attempt == 1
    record = CheckpointRecord(
        branch=None, commit_sha=None, pushed=False, skipped_reason="x", snapshot=None
    )
    assert record.pushed is False and record.skipped_reason == "x"
    restored = RestoreRecord(worktree_restored=False, session_restored=False, commit_sha=None)
    assert restored.commit_sha is None


# ------------------------------------------------------------------------------ the push


def test_checkpoint_pushes_the_head_to_the_checkpoint_branch_on_origin(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    sha = _git(["rev-parse", "HEAD"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.pushed is True
    assert record.branch == checkpoint_branch(RUN, TASK)
    assert record.commit_sha == sha
    assert record.skipped_reason is None
    assert _origin_ref(origin, record.branch) == sha


def test_prod_with_an_origin_pushes_like_dev(
    worktree: Path,
    origin: Path,
    store: Path,
    process_runtime: FakeRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    monkeypatch.setenv("KROKER_PROFILE", "prod")
    sha = _git(["rev-parse", "HEAD"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.pushed is True
    assert _origin_ref(origin, checkpoint_branch(RUN, TASK)) == sha


def test_a_second_checkpoint_moves_the_branch_forward(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    first = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    (worktree / "src" / "b.py").write_text("print(2)\n", encoding="utf-8")
    _git(["add", "-A"], worktree)
    _git(["commit", "-qm", "more"], worktree)
    sha = _git(["rev-parse", "HEAD"], worktree)
    second = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert second.commit_sha == sha != first.commit_sha
    assert _origin_ref(origin, second.branch) == sha


# ------------------------------------------------------------------------------ the snapshot


def test_the_snapshot_is_a_harness_snapshot_in_the_sessions_subdir(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.artifacts.store import ref_to_path

    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.snapshot is not None
    assert record.snapshot.kind == "harness_snapshot"
    path = store / RUN / "sessions" / SNAPSHOT_NAME
    assert path.is_file()
    assert ref_to_path(record.snapshot).resolve() == path.resolve()
    assert record.snapshot.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_manifest_records_what_the_checkpoint_did(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    sha = _git(["rev-parse", "HEAD"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    manifest = json.loads(_snapshot_members(record)["manifest.json"])
    assert manifest["branch"] == checkpoint_branch(RUN, TASK)
    assert manifest["task_branch"] == TASK_BRANCH
    assert manifest["commit_sha"] == sha
    assert manifest["origin"] == str(origin)
    assert manifest["session_id"] == "sess-1"
    assert manifest["harness"] == "claude_code"
    assert manifest["attempt"] == 2
    assert manifest["pushed"] is True
    assert manifest["skipped_reason"] is None


def test_the_snapshot_is_overwritten_under_one_name_each_checkpoint(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    (worktree / "src" / "b.py").write_text("print(2)\n", encoding="utf-8")
    _git(["add", "-A"], worktree)
    _git(["commit", "-qm", "more"], worktree)
    sha = _git(["rev-parse", "HEAD"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    names = sorted(p.name for p in (store / RUN / "sessions").iterdir())
    assert names == [SNAPSHOT_NAME]
    assert json.loads(_snapshot_members(record)["manifest.json"])["commit_sha"] == sha


def test_the_session_member_is_the_compacted_transcript(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.harness.models import SessionEvent

    long_text = "y" * 10_000 + "TAIL"
    events = [
        SessionEvent(kind="result", text=long_text),
        *[SessionEvent(kind="command", target="ls", exit_code=0) for _ in range(3)],
        SessionEvent(kind="file_read", target="src/a.py"),
    ]
    ref = _session_ref(events)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree, session_ref=ref))
    lines = _snapshot_members(record)["session.jsonl"].decode("utf-8").splitlines()
    assert json.loads(lines[0])["session_id"] == "sess-1"  # the header line
    body = [SessionEvent.model_validate_json(line) for line in lines[1:]]
    assert [e.kind for e in body] == ["result", "command", "file_read"]  # 3 identical -> 1
    assert body[0].text is not None and len(body[0].text) < len(long_text)
    assert "TAIL" not in body[0].text


def test_no_session_ref_means_no_session_member(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert "session.jsonl" not in _snapshot_members(record)


def test_the_process_tier_takes_no_home_files(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert "get_tree" not in process_runtime.verbs()
    assert not [name for name in _snapshot_members(record) if name.startswith("home/")]


def test_an_engine_tier_takes_only_the_allowlisted_session_files_from_home(
    worktree: Path, store: Path, engine_runtime: Any
) -> None:
    runtime = engine_runtime(HOME_FILES)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    members = _snapshot_members(record)
    assert f"home/{ALLOWED_SESSION}" in members
    assert members[f"home/{ALLOWED_SESSION}"] == HOME_FILES[ALLOWED_SESSION]
    assert "home/.claude/settings.json" not in members
    assert "home/.bashrc" not in members
    assert "get_tree" in runtime.verbs(), "an engine tier's HOME is read through the runtime"


# ------------------------------------------------------------------------------ the restore


def test_restore_with_no_snapshot_is_all_false_and_raises_nothing(
    tmp_path: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import SandboxRestoreInput

    record = _call(
        _restore_fn(),
        SandboxRestoreInput(run_id="run-none", task_id="t9", worktree=str(tmp_path / "absent")),
    )
    assert record.worktree_restored is False
    assert record.session_restored is False
    assert record.commit_sha is None


def test_restore_clones_origin_at_the_checkpoint_branch_when_the_worktree_is_absent(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import SandboxRestoreInput

    sha = _git(["rev-parse", "HEAD"], worktree)
    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    shutil.rmtree(worktree)
    record = _call(
        _restore_fn(), SandboxRestoreInput(run_id=RUN, task_id=TASK, worktree=str(worktree))
    )
    assert record.worktree_restored is True
    assert record.commit_sha == sha
    assert _git(["rev-parse", "HEAD"], worktree) == sha
    assert _git(["branch", "--show-current"], worktree) == TASK_BRANCH
    assert (worktree / "src" / "a.py").read_text(encoding="utf-8") == "print(1)\n"


def test_restore_leaves_an_existing_worktree_alone(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import SandboxRestoreInput

    sha = _git(["rev-parse", "HEAD"], worktree)
    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    (worktree / "keep.txt").write_text("mine\n", encoding="utf-8")
    record = _call(
        _restore_fn(), SandboxRestoreInput(run_id=RUN, task_id=TASK, worktree=str(worktree))
    )
    assert record.worktree_restored is False
    assert (worktree / "keep.txt").read_text(encoding="utf-8") == "mine\n"
    assert _git(["rev-parse", "HEAD"], worktree) == sha


def test_restore_puts_the_session_files_back_into_home_in_an_engine_tier(
    worktree: Path, store: Path, engine_runtime: Any
) -> None:
    from sdlc.sandbox.checkpoint import SandboxRestoreInput
    from sdlc.sandbox.container import HOME

    runtime = engine_runtime(HOME_FILES)
    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    record = _call(
        _restore_fn(), SandboxRestoreInput(run_id=RUN, task_id=TASK, worktree=str(worktree))
    )
    assert record.session_restored is True
    puts = [call for call in runtime.calls if call[0] == "put_tree"]
    assert len(puts) == 1
    _verb, data, path = puts[0]
    assert path == HOME
    assert _members_of(data)[ALLOWED_SESSION] == HOME_FILES[ALLOWED_SESSION]


def test_restore_puts_no_session_files_in_the_process_tier(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import SandboxRestoreInput

    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    record = _call(
        _restore_fn(), SandboxRestoreInput(run_id=RUN, task_id=TASK, worktree=str(worktree))
    )
    assert record.session_restored is False
    assert "put_tree" not in process_runtime.verbs()


# ------------------------------------------------------------------------------ the profile rule


@pytest.mark.parametrize("profile", ["prod", "idp"])
def test_prod_and_idp_without_an_origin_raise_a_non_retryable_checkpoint_no_origin(
    worktree: Path,
    store: Path,
    process_runtime: FakeRuntime,
    monkeypatch: pytest.MonkeyPatch,
    profile: str,
) -> None:
    from temporalio.exceptions import ApplicationError

    monkeypatch.setenv("KROKER_PROFILE", profile)
    _git(["remote", "remove", "origin"], worktree)
    with pytest.raises(ApplicationError) as raised:
        _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert raised.value.type == "CheckpointNoOrigin"
    assert raised.value.non_retryable is True
    assert profile in str(raised.value)
    assert "origin" in str(raised.value)


def test_dev_without_an_origin_degrades_warns_and_keeps_the_snapshot(
    worktree: Path, store: Path, process_runtime: FakeRuntime, caplog: pytest.LogCaptureFixture
) -> None:
    _git(["remote", "remove", "origin"], worktree)
    with caplog.at_level(logging.WARNING):
        record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.pushed is False
    assert record.skipped_reason is not None and "origin" in record.skipped_reason
    assert record.snapshot is not None, "the snapshot is stored even when nothing is pushed"
    manifest = json.loads(_snapshot_members(record)["manifest.json"])
    assert manifest["pushed"] is False
    assert manifest["skipped_reason"] == record.skipped_reason
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("origin" in message for message in warnings)


# ------------------------------------------------------------------------------ the compaction


def _event(kind: str = "command", target: str | None = None, text: str | None = None) -> Any:
    from sdlc.harness.models import SessionEvent

    return SessionEvent(
        kind=kind, target=target, text=text, exit_code=0 if kind == "command" else None
    )


def test_compact_cuts_long_text_and_target_with_a_marker() -> None:
    from sdlc.harness.models import HarnessSession
    from sdlc.harness.session import compact_session

    long_text = "x" * 10_000 + "END"
    long_target = "/" + "p" * 10_000
    session = HarnessSession(
        harness="claude_code",
        events=[_event("result", text=long_text), _event("file_read", target=long_target)],
    )
    out = compact_session(session, limit=4000)
    text = out.events[0].text
    target = out.events[1].target
    assert text is not None and text != long_text
    assert len(text) <= 4000 + 200
    assert long_text.startswith(text[:1000])
    assert "END" not in text
    assert target is not None and len(target) < len(long_target)
    assert long_target.startswith(target[:500])


def test_compact_collapses_consecutive_identical_events_only() -> None:
    from sdlc.harness.models import HarnessSession
    from sdlc.harness.session import compact_session

    events = [_event(target="ls")] * 3 + [_event(target="pwd")] + [_event(target="ls")]
    out = compact_session(HarnessSession(harness="claude_code", events=events))
    assert [e.target for e in out.events] == ["ls", "pwd", "ls"]


def test_compact_keeps_order_and_does_not_mutate_its_input() -> None:
    from sdlc.harness.models import HarnessSession
    from sdlc.harness.session import compact_session

    session = HarnessSession(
        harness="claude_code",
        events=[_event("model_turn"), _event(target="a"), _event("file_write", target="b")],
    )
    before = session.model_dump()
    out = compact_session(session)
    assert session.model_dump() == before
    assert [e.kind for e in out.events] == ["model_turn", "command", "file_write"]


def test_compact_leaves_a_short_session_unchanged() -> None:
    from sdlc.harness.models import HarnessSession
    from sdlc.harness.session import compact_session

    session = HarnessSession(
        harness="claude_code",
        session_id="s",
        events=[_event("model_turn"), _event(target="a")],
    )
    assert compact_session(session).model_dump() == session.model_dump()


# ------------------------------------------------------------------------------ the wiring


def test_both_checkpoint_activities_are_harness_activities() -> None:
    from sdlc.pools import HARNESS_ACTIVITIES

    assert "sandbox_checkpoint" in HARNESS_ACTIVITIES
    assert "sandbox_restore" in HARNESS_ACTIVITIES


def test_a_coding_result_carries_its_checkpoint_record() -> None:
    from sdlc.harness.models import HarnessRunResult

    assert "checkpoint" in HarnessRunResult.model_fields


# ------------------------------------------------------------------------------ the round trip


@docker_row
def test_docker_round_trip_restores_session_files_after_the_sandbox_is_lost(
    needs_engine: None,
    sandbox_image: str,
    no_leftover_sandboxes: list[str],
    unique_id: str,
    worktree: Path,
    origin: Path,
    store: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sdlc.sandbox.checkpoint import SandboxRestoreInput
    from sdlc.sandbox.container import HOME, NAME_PREFIX, ContainerRuntime
    from sdlc.sandbox.policy import SANDBOX_IMAGE_ENV, set_worker_runtime
    from sdlc.sandbox.runtime import sandbox_id_for
    from sdlc.sandbox.task import task_spec

    monkeypatch.setenv(SANDBOX_IMAGE_ENV, sandbox_image)
    task = unique_id  # the sandbox this row makes is its own
    runtime = ContainerRuntime()
    set_worker_runtime(runtime)
    try:
        spec = task_spec(RUN, task, {}, runtime.tier)
        sandbox = runtime.ensure(spec)
        no_leftover_sandboxes.append(NAME_PREFIX + sandbox_id_for(RUN, task))
        session_file = f"{HOME}/.claude/projects/row/sess-1.jsonl"
        wrote = runtime.exec(
            sandbox,
            ["sh", "-c", f'mkdir -p "$(dirname {session_file})" && printf kept > {session_file}'],
        )
        assert wrote.exit_code == 0, wrote.stderr

        record = _call(
            _checkpoint_fn(), _checkpoint_inp(worktree, task_id=task, session_id="sess-1")
        )
        assert record.pushed is True
        members = _snapshot_members(record)
        assert "home/.claude/projects/row/sess-1.jsonl" in members

        runtime.stop(sandbox)  # the sandbox is lost ...
        shutil.rmtree(worktree)  # ... and the worktree with it
        sandbox = runtime.ensure(spec)  # a fresh sandbox has no session file yet
        absent = runtime.exec(sandbox, ["sh", "-c", f"test ! -e {session_file}"])
        assert absent.exit_code == 0

        restored = _call(
            _restore_fn(), SandboxRestoreInput(run_id=RUN, task_id=task, worktree=str(worktree))
        )
        assert restored.worktree_restored is True
        assert restored.session_restored is True
        back = runtime.exec(sandbox, ["cat", session_file])
        assert back.exit_code == 0
        assert back.stdout == "kept"
    finally:
        set_worker_runtime(None)
