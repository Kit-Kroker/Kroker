"""027 T210 (stage BE-4): checkpoints and session snapshots, round B (edge and chaos cases).

The contract is .workspace/tmp/be4/t210/contract.md. The happy path, the docker round trip and the
profile rule's two arms live in test_checkpoint_restore.py (round A). Here are the edges of the same
feature: secrets in the origin, the home files and the errors; hostile members of a snapshot tar;
push failures (rejected, retried, transient); awkward ref names; profile values other than the three
spelled ones; and stale, corrupt or missing snapshots.

Readings where the contract is silent, each stated where it is used:
- A push still rejected after its three tries raises CheckpointPushFailed; it never degrades to a
  log line (the contract's "never only a log line").
- A restore that meets a stale or unusable snapshot answers all-False and raises nothing, the same
  answer as "no snapshot". A half-made worktree is never left behind.
- A symlink or hardlink member is an escape by another name, so it is never put back into HOME.
- A profile value that is not dev (or blank, which the profile module reads as dev) never degrades:
  it raises, whether as CheckpointNoOrigin or as the profile module's ProfileConfigError.

Every test is RED until the feature lands: sdlc.sandbox.checkpoint and sdlc.sandbox.activities
do not exist yet. The sdlc modules are imported inside the helpers and the tests, so each test is
judged on its own. The artifact store is a LocalFileStore under SDLC_ARTIFACT_ROOT; the origin is
a bare repository in tmp_path; the engine tier is the task-sandbox fake
(tests/sandbox/task_fakes.py).
"""

from __future__ import annotations

import asyncio
import inspect
import io
import json
import shutil
import subprocess
import tarfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError

from tests.sandbox.task_fakes import FakeRuntime

RUN = "run-1"
TASK = "t1"
TASK_BRANCH = "sdlc/run-1/t1"
SNAPSHOT_NAME = "t1.snapshot.tar.gz"
SESSION = ".claude/projects/p/sess-1.jsonl"
SECRET = "CHAOS-USERINFO-CANARY-5b1e"
MB = 1_000_000
ALLOWED_PREFIXES = (".claude/projects/", ".local/share/opencode/storage/", ".cursor/chats/")
PUSH_TRIES = 3


# ------------------------------------------------------------------------------ helpers


def _git(args: list[str], cwd: Path | str) -> str:
    done = subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)
    return done.stdout.strip()


def _origin_ref(origin: Path, branch: str) -> str | None:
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


def _restore_inp(worktree: Path, task: str = TASK) -> Any:
    from sdlc.sandbox.checkpoint import SandboxRestoreInput

    return SandboxRestoreInput(run_id=RUN, task_id=task, worktree=str(worktree))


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


def _listing(data: bytes) -> list[tuple[str, bytes]]:
    """Every member of a tar as (normalised name, type byte), links and directories included."""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tar:
        return [(_norm(m.name), m.type) for m in tar.getmembers()]


def _snapshot_members(record: Any) -> dict[str, bytes]:
    from sdlc.artifacts.store import artifact_store

    assert record.snapshot is not None, "a checkpoint stores its snapshot"
    return _members_of(artifact_store().get(record.snapshot))


def _plain_tar(files: dict[str, bytes]) -> bytes:
    """A plain tar of ``files``, ``./``-prefixed as a sandbox's ``get_tree`` answers them."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f"./{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _member(name: str, data: bytes = b"", kind: bytes = tarfile.REGTYPE, linkname: str = ""):
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = linkname
    return info, data


def _targz(members: list[tuple[tarfile.TarInfo, bytes]]) -> bytes:
    """A gzip tar of exactly these members, hostile ones included: nothing is cleaned here."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for info, data in members:
            if info.isreg():
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            else:
                tar.addfile(info)
    return buf.getvalue()


def _manifest_member(origin: Path, **over: Any) -> tuple[tarfile.TarInfo, bytes]:
    body: dict[str, Any] = {
        "branch": f"sdlc-checkpoint/{RUN}/{TASK}",
        "task_branch": TASK_BRANCH,
        "commit_sha": "0" * 40,
        "origin": str(origin),
        "session_id": "sess-1",
        "harness": "claude_code",
        "attempt": 1,
        "pushed": True,
        "skipped_reason": None,
    }
    body.update(over)
    return _member("manifest.json", json.dumps(body).encode("utf-8"))


def _put_snapshot(data: bytes, task: str = TASK) -> None:
    from sdlc.artifacts.store import artifact_store

    artifact_store().put("harness_snapshot", RUN, f"{task}.snapshot.tar.gz", data)


def _puts(runtime: FakeRuntime) -> list[tuple[Any, ...]]:
    return [call for call in runtime.calls if call[0] == "put_tree"]


def _push_count(counter: Path) -> int:
    return len(counter.read_text(encoding="utf-8").splitlines()) if counter.exists() else 0


# ------------------------------------------------------------------------------ fixtures


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The local artifact store under tmp_path; the profile is unset, which is dev."""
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


@pytest.fixture
def reject_pushes(origin: Path, tmp_path: Path) -> Path:
    """Makes the origin refuse every push, and counts the attempts in the returned file."""
    counter = tmp_path / "pushes.txt"
    hook = origin / "hooks" / "pre-receive"
    hook.write_text(f'#!/bin/sh\necho x >> "{counter}"\nexit 1\n', encoding="utf-8")
    hook.chmod(0o755)
    return counter


@pytest.fixture
def reject_first_push(origin: Path, tmp_path: Path) -> Path:
    """Makes the origin refuse its first push only, and counts the attempts."""
    counter = tmp_path / "pushes.txt"
    hook = origin / "hooks" / "pre-receive"
    script = (
        f'#!/bin/sh\necho x >> "{counter}"\n[ "$(wc -l < "{counter}")" -gt 1 ] || exit 1\nexit 0\n'
    )
    hook.write_text(script, encoding="utf-8")
    hook.chmod(0o755)
    return counter


HOME_FILES = {
    SESSION: b'{"type":"session"}\n',
    ".claude/settings.json": b'{"model":"not-session"}\n',
    ".bashrc": b"export NOT_A_SESSION=1\n",
}


# ------------------------------------------------------------------------------ secrets


def test_s01_the_origin_is_stored_without_its_userinfo(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    url = f"https://deploy:{SECRET}@127.0.0.1:9/repo.git"
    _git(["remote", "set-url", "origin", url], worktree)
    _git(["config", f"url.{origin}.pushInsteadOf", url], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.pushed is True
    members = _snapshot_members(record)
    manifest = json.loads(members["manifest.json"])
    assert manifest["origin"] == "https://127.0.0.1:9/repo.git", "the userinfo is taken off"
    assert SECRET not in repr(record)
    assert all(SECRET.encode("utf-8") not in data for data in members.values())


def test_s02_a_push_failure_names_no_userinfo(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    """An unreachable origin with a token in its URL: the error names the failure, not the token."""
    _git(["remote", "set-url", "origin", f"https://deploy:{SECRET}@127.0.0.1:9/repo.git"], worktree)
    with pytest.raises(ApplicationError) as raised:
        _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert raised.value.type == "CheckpointPushFailed"
    assert SECRET not in str(raised.value)


def test_s03_a_home_file_is_scrubbed_before_it_is_snapshotted(
    worktree: Path, store: Path, engine_runtime: Any
) -> None:
    key = "sk-" + "A" * 24
    engine_runtime({SESSION: f'{{"apiKey":"{key}"}}\n'.encode()})
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    stored = _snapshot_members(record)[f"home/{SESSION}"].decode("utf-8")
    assert key not in stored
    assert "[REDACTED_API_KEY]" in stored


@pytest.mark.parametrize(
    "name",
    [
        ".claude/projects/p/auth.json",
        ".claude/projects/p/service-credentials.json",
        ".claude/projects/p/auth-token.jsonl",
    ],
)
def test_s04_an_auth_or_credential_file_under_an_allowed_dir_is_left_out(
    worktree: Path, store: Path, engine_runtime: Any, name: str
) -> None:
    engine_runtime({SESSION: b'{"type":"session"}\n', name: b'{"secret":"x"}\n'})
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    members = _snapshot_members(record)
    assert f"home/{SESSION}" in members, "the session itself is still taken"
    assert f"home/{name}" not in members


def test_s05_a_non_utf8_session_file_is_left_out(
    worktree: Path, store: Path, engine_runtime: Any
) -> None:
    engine_runtime(
        {SESSION: b'{"type":"session"}\n', ".claude/projects/p/bin.jsonl": b"\xff\xfe\x00"}
    )
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    members = _snapshot_members(record)
    assert f"home/{SESSION}" in members
    assert "home/.claude/projects/p/bin.jsonl" not in members


def test_s06_the_snapshot_holds_at_most_50_mb_of_home_files(
    worktree: Path, store: Path, engine_runtime: Any
) -> None:
    """Two files of 30 MB each: together past the cap, so at least one is left out."""
    big = b"ab \n" * (30 * MB // 4)
    engine_runtime({".claude/projects/p/a.jsonl": big, ".claude/projects/p/b.jsonl": big})
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    home = {n: d for n, d in _snapshot_members(record).items() if n.startswith("home/")}
    assert home, "at least the first file is kept"
    assert sum(len(d) for d in home.values()) <= 50 * MB


# ------------------------------------------------------------------------------ hostile members

HOSTILE = [
    pytest.param("../../escape.txt", tarfile.REGTYPE, "", id="dotdot-out-of-home"),
    pytest.param(
        ".claude/projects/p/../../../../escape.txt", tarfile.REGTYPE, "", id="dotdot-in-allowlist"
    ),
    pytest.param("/etc/profile.d/evil.sh", tarfile.REGTYPE, "", id="absolute"),
    pytest.param(".claude/projects/p/link.jsonl", tarfile.SYMTYPE, "/etc/passwd", id="symlink-out"),
    pytest.param(
        ".claude/projects/p/hard.jsonl",
        tarfile.LNKTYPE,
        "../../../../etc/passwd",
        id="hardlink-out",
    ),
    pytest.param(".bashrc", tarfile.REGTYPE, "", id="outside-the-allowlist"),
]


@pytest.mark.parametrize("name, kind, linkname", HOSTILE)
def test_h01_a_hostile_member_is_never_put_back_into_home(
    worktree: Path,
    origin: Path,
    store: Path,
    engine_runtime: Any,
    name: str,
    kind: bytes,
    linkname: str,
) -> None:
    runtime = engine_runtime({})
    snapshot = _targz(
        [
            _manifest_member(origin),
            _member(f"home/{SESSION}", b'{"type":"session"}\n'),
            _member(f"home/{name}", b"owned\n", kind, linkname),
        ]
    )
    _put_snapshot(snapshot)
    record = _call(_restore_fn(), _restore_inp(worktree))
    puts = _puts(runtime)
    assert puts, "the allowed session file is put back"
    listing = _listing(puts[0][1])
    names = {n for n, _ in listing}
    assert f"home/{SESSION}" in names or SESSION in names
    for member_name, member_type in listing:
        assert not member_name.startswith("/")
        assert ".." not in member_name.split("/")
        assert member_name.startswith(ALLOWED_PREFIXES), member_name
        assert member_type in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE), member_name
    assert record.session_restored is True


def test_h02_a_snapshot_of_only_hostile_members_puts_nothing_into_home(
    worktree: Path, origin: Path, store: Path, engine_runtime: Any
) -> None:
    runtime = engine_runtime({})
    _put_snapshot(
        _targz(
            [
                _manifest_member(origin),
                _member("home/../../escape.txt", b"owned\n"),
                _member("home/.bashrc", b"owned\n"),
            ]
        )
    )
    record = _call(_restore_fn(), _restore_inp(worktree))
    for _verb, data, _path in _puts(runtime):
        for member_name, _kind in _listing(data):
            assert member_name.startswith(ALLOWED_PREFIXES), member_name
    assert record.session_restored is False


# ------------------------------------------------------------------------------ push failures


def test_p01_a_push_rejected_every_time_raises_after_three_tries(
    worktree: Path, store: Path, process_runtime: FakeRuntime, reject_pushes: Path
) -> None:
    with pytest.raises(ApplicationError) as raised:
        _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert raised.value.type == "CheckpointPushFailed"
    assert raised.value.non_retryable is False, "the push failure is retryable"
    assert _push_count(reject_pushes) == PUSH_TRIES


def test_p02_a_rejected_push_is_not_degraded_under_dev_when_an_origin_exists(
    worktree: Path, store: Path, process_runtime: FakeRuntime, reject_pushes: Path
) -> None:
    """The degrade is for a missing origin only. An origin that refuses the push still raises."""
    with pytest.raises(ApplicationError) as raised:
        _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert raised.value.type == "CheckpointPushFailed"


def test_p03_a_rejected_push_is_not_degraded_under_prod(
    worktree: Path,
    store: Path,
    process_runtime: FakeRuntime,
    reject_pushes: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KROKER_PROFILE", "prod")
    with pytest.raises(ApplicationError) as raised:
        _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert raised.value.type == "CheckpointPushFailed"


def test_p04_a_push_that_fails_once_then_lands_is_pushed(
    worktree: Path,
    origin: Path,
    store: Path,
    process_runtime: FakeRuntime,
    reject_first_push: Path,
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    sha = _git(["rev-parse", "HEAD"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.pushed is True
    assert _push_count(reject_first_push) == 2
    assert _origin_ref(origin, checkpoint_branch(RUN, TASK)) == sha


# ------------------------------------------------------------------------------ ref names


@pytest.mark.parametrize(
    "run_id, task_id",
    [
        ("run 1", "t 1"),
        ("run-1", "t..1"),
        ("ünï", "tâsk"),
        ("run.lock", "t1.lock"),
        ("../x", "t1"),
    ],
)
def test_r01_an_awkward_run_and_task_pair_is_pushed_under_its_valid_ref(
    worktree: Path,
    origin: Path,
    store: Path,
    process_runtime: FakeRuntime,
    run_id: str,
    task_id: str,
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    sha = _git(["rev-parse", "HEAD"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree, run_id=run_id, task_id=task_id))
    assert record.pushed is True
    assert record.branch == checkpoint_branch(run_id, task_id)
    assert _origin_ref(origin, record.branch) == sha


def test_r02_two_tasks_whose_names_sanitise_alike_keep_separate_refs(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    sha = _git(["rev-parse", "HEAD"], worktree)
    first = _call(_checkpoint_fn(), _checkpoint_inp(worktree, task_id="t a"))
    second = _call(_checkpoint_fn(), _checkpoint_inp(worktree, task_id="t-a"))
    assert first.branch != second.branch
    assert _origin_ref(origin, checkpoint_branch(RUN, "t a")) == sha
    assert _origin_ref(origin, checkpoint_branch(RUN, "t-a")) == sha


def test_r03_a_detached_head_is_checkpointed_with_no_task_branch(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    _git(["checkout", "-q", "--detach"], worktree)
    sha = _git(["rev-parse", "HEAD"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.pushed is True
    assert _origin_ref(origin, checkpoint_branch(RUN, TASK)) == sha
    manifest = json.loads(_snapshot_members(record)["manifest.json"])
    assert manifest["task_branch"] in (None, "")


# ------------------------------------------------------------------------------ profiles


@pytest.mark.parametrize("profile", ["DEV", "Dev", "staging", "dev,prod"])
def test_f01_a_profile_that_is_not_one_of_the_three_never_degrades(
    worktree: Path,
    store: Path,
    process_runtime: FakeRuntime,
    monkeypatch: pytest.MonkeyPatch,
    profile: str,
) -> None:
    """With no origin, a misspelled profile must raise. It must not quietly act as dev."""
    from sdlc.profile import ProfileConfigError

    monkeypatch.setenv("KROKER_PROFILE", profile)
    _git(["remote", "remove", "origin"], worktree)
    with pytest.raises((ApplicationError, ProfileConfigError)):
        _call(_checkpoint_fn(), _checkpoint_inp(worktree))


def test_f02_a_blank_profile_is_dev_and_degrades_with_its_snapshot(
    worktree: Path, store: Path, process_runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The profile module reads a blank value as dev, so the checkpoint degrades as dev does."""
    monkeypatch.setenv("KROKER_PROFILE", "   ")
    _git(["remote", "remove", "origin"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.pushed is False
    assert record.snapshot is not None


def test_f03_idp_with_an_origin_pushes_as_prod_does(
    worktree: Path,
    origin: Path,
    store: Path,
    process_runtime: FakeRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    monkeypatch.setenv("KROKER_PROFILE", "idp")
    sha = _git(["rev-parse", "HEAD"], worktree)
    record = _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    assert record.pushed is True
    assert _origin_ref(origin, checkpoint_branch(RUN, TASK)) == sha


# ------------------------------------------------------------------------------ stale or missing


def test_m01_a_corrupt_snapshot_restores_nothing_and_raises_nothing(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    _put_snapshot(b"this is not a tarball")
    shutil.rmtree(worktree)
    record = _call(_restore_fn(), _restore_inp(worktree))
    assert record.worktree_restored is False
    assert record.session_restored is False
    assert not worktree.exists(), "no half-made worktree is left behind"


def test_m02_a_snapshot_without_a_manifest_restores_nothing(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    _put_snapshot(_targz([_member("session.jsonl", b"{}\n")]))
    shutil.rmtree(worktree)
    record = _call(_restore_fn(), _restore_inp(worktree))
    assert record.worktree_restored is False
    assert not worktree.exists()


def test_m03_a_snapshot_whose_manifest_is_not_json_restores_nothing(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    _put_snapshot(_targz([_member("manifest.json", b"{not json")]))
    shutil.rmtree(worktree)
    record = _call(_restore_fn(), _restore_inp(worktree))
    assert record.worktree_restored is False
    assert not worktree.exists()


def test_m04_a_checkpoint_that_degraded_to_no_push_has_nothing_to_clone(
    worktree: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    _git(["remote", "remove", "origin"], worktree)
    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    shutil.rmtree(worktree)
    record = _call(_restore_fn(), _restore_inp(worktree))
    assert record.worktree_restored is False
    assert not worktree.exists()


def test_m05_a_branch_deleted_on_origin_since_the_checkpoint_restores_nothing(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    from sdlc.sandbox.checkpoint import checkpoint_branch

    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    _git(["update-ref", "-d", f"refs/heads/{checkpoint_branch(RUN, TASK)}"], origin)
    shutil.rmtree(worktree)
    record = _call(_restore_fn(), _restore_inp(worktree))
    assert record.worktree_restored is False
    assert not worktree.exists(), "a failed clone leaves no partial worktree"


def test_m06_an_origin_gone_since_the_checkpoint_restores_nothing(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    shutil.rmtree(origin)
    shutil.rmtree(worktree)
    record = _call(_restore_fn(), _restore_inp(worktree))
    assert record.worktree_restored is False
    assert not worktree.exists()


def test_m07_another_tasks_snapshot_is_not_this_tasks(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime, tmp_path: Path
) -> None:
    """A checkpoint of t2 is stored under t2's name; restoring t1 must not read it."""
    _git(["branch", "-m", "sdlc/run-1/t2"], worktree)
    _call(_checkpoint_fn(), _checkpoint_inp(worktree, task_id="t2"))
    fresh = tmp_path / "fresh-t1"
    record = _call(_restore_fn(), _restore_inp(fresh, task=TASK))
    assert record.worktree_restored is False
    assert not fresh.exists()


def test_m08_a_regular_file_at_the_worktree_path_is_left_alone(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime, tmp_path: Path
) -> None:
    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    occupied = tmp_path / "occupied"
    occupied.write_text("mine\n", encoding="utf-8")
    record = _call(_restore_fn(), _restore_inp(occupied))
    assert record.worktree_restored is False
    assert occupied.read_text(encoding="utf-8") == "mine\n"


# ------------------------------------------------------------------------------ restore caps
#
# restore() reads a snapshot into memory. Three bounds keep that finite: the home/ members put
# back into HOME total at most HOME_CAP_BYTES; manifest.json is read only up to MANIFEST_CAP_BYTES
# (1 MiB); and no other member is read at all. A gzip bomb is a small .tar.gz that inflates into a
# large member, so the caps are measured on uncompressed sizes.

MANIFEST_CAP = 1 << 20


def _put_total(runtime: FakeRuntime) -> int:
    """The uncompressed bytes of every file put back into HOME, across all put_tree calls."""
    return sum(len(data) for puts in _puts(runtime) for data in _members_of(puts[1]).values())


def test_c01_a_home_restore_puts_at_most_home_cap_bytes_into_home(
    worktree: Path,
    origin: Path,
    store: Path,
    engine_runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sdlc.sandbox import checkpoint

    monkeypatch.setattr(checkpoint, "HOME_CAP_BYTES", 10_000)
    runtime = engine_runtime({})
    _put_snapshot(
        _targz(
            [
                _manifest_member(origin),
                _member(f"home/{SESSION}", b"a" * 6_000),
                _member("home/.claude/projects/p/second.jsonl", b"b" * 6_000),
            ]
        )
    )
    record = _call(_restore_fn(), _restore_inp(worktree))
    assert record.session_restored is True
    assert _put_total(runtime) <= 10_000, "the home/ members stay under HOME_CAP_BYTES"


def test_c02_a_single_home_member_bigger_than_the_cap_is_never_put_into_home(
    worktree: Path,
    origin: Path,
    store: Path,
    engine_runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A gzip bomb: 5 MB of zeros, which compresses to a few kilobytes, against a 1 MB cap."""
    from sdlc.sandbox import checkpoint

    monkeypatch.setattr(checkpoint, "HOME_CAP_BYTES", 1 * MB)
    runtime = engine_runtime({})
    _put_snapshot(
        _targz(
            [
                _manifest_member(origin),
                _member(f"home/{SESSION}", b"\0" * (5 * MB)),
            ]
        )
    )
    _call(_restore_fn(), _restore_inp(worktree))
    assert _put_total(runtime) <= 1 * MB


def test_c03_the_manifest_cap_is_one_mebibyte() -> None:
    from sdlc.sandbox import checkpoint

    assert checkpoint.MANIFEST_CAP_BYTES == MANIFEST_CAP


def test_c04_a_manifest_over_one_mebibyte_restores_nothing_and_raises_nothing(
    worktree: Path, origin: Path, store: Path, process_runtime: FakeRuntime
) -> None:
    """A valid checkpoint, then its manifest replaced by one a byte over the cap. The branch is on
    origin and would clone, so a restore that reads the manifest in full would restore the tree."""
    _call(_checkpoint_fn(), _checkpoint_inp(worktree))
    body = {
        "branch": f"sdlc-checkpoint/{RUN}/{TASK}",
        "task_branch": TASK_BRANCH,
        "commit_sha": "0" * 40,
        "origin": str(origin),
        "pushed": True,
        "skipped_reason": None,
        "pad": "x" * (MANIFEST_CAP + 1),
    }
    _put_snapshot(_targz([_member("manifest.json", json.dumps(body).encode("utf-8"))]))
    shutil.rmtree(worktree)
    record = _call(_restore_fn(), _restore_inp(worktree))
    assert record.worktree_restored is False
    assert record.session_restored is False
    assert record.commit_sha is None
    assert not worktree.exists()


def test_n01_only_the_manifest_and_home_members_are_ever_read(
    worktree: Path,
    origin: Path,
    store: Path,
    engine_runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A session.jsonl and a junk file of 8 MB each are in the snapshot. restore needs neither, so
    neither is read, and their size spends no cap."""
    read: list[str] = []
    real = tarfile.TarFile.extractfile

    def recording(self: tarfile.TarFile, member: tarfile.TarInfo) -> Any:
        read.append(member.name.removeprefix("./"))
        return real(self, member)

    monkeypatch.setattr(tarfile.TarFile, "extractfile", recording)
    engine_runtime({})
    _put_snapshot(
        _targz(
            [
                _manifest_member(origin),
                _member(f"home/{SESSION}", b'{"type":"session"}\n'),
                _member("session.jsonl", b"x" * (8 * MB)),
                _member("junk.bin", b"y" * (8 * MB)),
            ]
        )
    )
    _call(_restore_fn(), _restore_inp(worktree))
    assert set(read) <= {"manifest.json", f"home/{SESSION}"}, sorted(set(read))
