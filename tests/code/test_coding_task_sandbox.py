"""A code task in its sandbox (027 T209; FR-PLT-020): `run_coding_task` owns the sandbox's life
for one attempt.

The harness here is a stub on a real harness class (so containment compiles as it does for
real). Its "run" edits the tree the sandbox holds — the fake runtime's tree is what came in and
what goes out — or, where the task has no sandbox, writes into the worktree as before. Outside an
activity the run has no id: the sandbox is addressed by ``local``.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

import sdlc.process
import sdlc.sandbox.process
import sdlc.stages.code.activities
from sdlc.core.models import HarnessKind
from sdlc.harness.base import HarnessRequest
from sdlc.harness.claude_code import ClaudeCodeHarness
from sdlc.harness.models import HarnessRunResult
from sdlc.harness.opencode import OpenCodeHarness
from sdlc.sandbox.engine import PYTHON_INSIDE, STAGED, WORKSPACE
from sdlc.sandbox.policy import SANDBOX_IMAGE_ENV, SANDBOX_TIER_ENV, set_worker_runtime
from sdlc.sandbox.process import ProcessRuntime
from sdlc.sandbox.runtime import (
    NO_ISOLATION,
    SandboxBusy,
    SandboxNotWired,
    SandboxTier,
    SandboxUnavailable,
    sandbox_id_for,
)
from sdlc.sandbox.task import LOCKS_ROOT_ENV, sandbox_lock
from sdlc.stages.code.activities import CodingTaskInput, run_coding_task
from sdlc.vcs import IntegrationInput, WorktreeInput, create_worktree, setup_integration_branch
from sdlc.vcs.git import _git
from tests.conftest import run_git
from tests.sandbox.task_fakes import FakeRuntime

IMAGE = "kroker-sandbox:row"
SANDBOX_ID = sandbox_id_for("local", "T")

HOOK_POLICY = (
    "version: 1\nrules:\n"
    "  - id: stay-inside\n    layer: hook\n    tools: [Write, Edit]\n"
    "    predicate: path_outside_worktree\n    reason: nothing outside the worktree\n"
)


def _members(tree: bytes) -> dict[str, bytes]:
    with tarfile.open(fileobj=io.BytesIO(tree)) as tar:
        members: dict[str, bytes] = {}
        for member in tar.getmembers():
            if member.isfile():
                extracted = tar.extractfile(member)
                assert extracted is not None
                members[member.name] = extracted.read()
        return members


def _tar(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, content in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


class _InsideRun:
    """A harness whose run edits the tree the sandbox holds, as the agent's edits inside it
    would; laid over a real harness class, so its containment compiles as it does for real."""

    def __init__(
        self,
        runtime: FakeRuntime,
        edits: dict[str, str | None],
        exit_code: int = 0,
        **kwargs: object,
    ) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self.runtime = runtime
        self.edits = edits
        self.exit_code = exit_code
        self.request: HarnessRequest | None = None

    async def run(self, req: HarnessRequest, heartbeat=None) -> HarnessRunResult:
        self.request = req
        # the CLI runs where the tree is inside, and the request carries the sandbox
        assert req.cwd == WORKSPACE and req.sandbox is not None, req.cwd
        assert req.sandbox.in_engine and req.sandbox.workspace == WORKSPACE
        files = _members(self.runtime.tree)
        files["./.git/HEAD"] = b"ref: refs/heads/main"  # the sandbox's own repository
        for rel, text in self.edits.items():
            if text is None:
                files.pop(f"./{rel}", None)
            else:
                files[f"./{rel}"] = text.encode()
        self.runtime.tree = _tar(files)
        return HarnessRunResult(harness=self.kind, exit_code=self.exit_code, summary="stub")


class _InsideHarness(_InsideRun, ClaudeCodeHarness):
    """On the Claude Code class."""


class _InsideOpencode(_InsideRun, OpenCodeHarness):
    """On the opencode class."""


class _OnHostHarness(ClaudeCodeHarness):
    """The same, where the task has no sandbox through an engine: the edits land in ``cwd``."""

    def __init__(self, edits: dict[str, str]) -> None:
        super().__init__()
        self.edits = edits
        self.request: HarnessRequest | None = None

    async def run(self, req: HarnessRequest, heartbeat=None) -> HarnessRunResult:
        self.request = req
        for rel, text in self.edits.items():
            path = Path(req.cwd, rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return HarnessRunResult(harness=self.kind, exit_code=0, summary="stub")


class _Stream:
    def __init__(self, hang: bool) -> None:
        self._hang = hang

    async def read(self, n: int) -> bytes:
        await asyncio.sleep(3600 if self._hang else 0)
        return b""


class _Process:
    """What a spawned CLI looks like to the harness: one that never says anything more."""

    def __init__(self, *, code: int | None) -> None:
        self.returncode = code
        self.pid = 2**22 + 7  # no such process: the kill has nothing to reach
        self.stdout = _Stream(hang=code is None)
        self.stderr = _Stream(hang=code is None)

    async def wait(self) -> int:
        await asyncio.sleep(3600 if self.returncode is None else 0)
        return self.returncode or 0


@pytest.fixture
def a_sandbox_image(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """What a code task's sandbox of the container tier needs of the environment, and a worker
    that built no runtime before or after."""
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path / "locks"))
    monkeypatch.setattr(sdlc.process, "_REAP_TIMEOUT_S", 0.2)
    set_worker_runtime(None)
    yield None
    set_worker_runtime(None)


@pytest.fixture
def worktree(git_repo: str) -> str:
    repo = Path(git_repo)
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    run_git(["add", "-A"], repo)
    run_git(["commit", "-m", "seed"], repo)
    setup = asyncio.run(
        setup_integration_branch(
            IntegrationInput(repo_path=git_repo, run_id="run", base_branch="main")
        )
    )
    handle = asyncio.run(
        create_worktree(
            WorktreeInput(repo_path=git_repo, run_id="run", task_id="T", from_ref=setup.head_sha)
        )
    )
    return handle.path


def _use(monkeypatch: pytest.MonkeyPatch, harness: ClaudeCodeHarness) -> None:
    monkeypatch.setitem(sdlc.stages.code.activities.HARNESSES, HarnessKind.CLAUDE_CODE, harness)


def _run(worktree: str, **inp: object) -> HarnessRunResult:
    return asyncio.run(
        run_coding_task(
            CodingTaskInput(
                harness=HarnessKind.CLAUDE_CODE,
                prompt="p",
                worktree=worktree,
                task_id="T",
                **inp,  # type: ignore[arg-type]
            )
        )
    )


def _puts(runtime: FakeRuntime, path: str) -> list[dict[str, bytes]]:
    return [
        _members(call[1]) for call in runtime.calls if call[0] == "put_tree" and call[2] == path
    ]


def test_the_tree_goes_in_the_harness_runs_inside_and_the_tree_comes_back(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-provider-key")  # what the CLI needs today
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    harness = _InsideHarness(runtime, {"src/new.py": "print(2)\n", "seed.txt": None})
    _use(monkeypatch, harness)

    result = _run(worktree, in_sandbox=True)

    assert result.exit_code == 0 and harness.request is not None
    assert [call[0] for call in runtime.calls] == [
        "ensure",
        "how_made",
        "exec",
        "put_tree",
        "exec",
        "get_tree",  # the tree comes back
        "get_tree",  # 027 T210: the checkpoint reads HOME before the sandbox ends
        "stop",
    ]
    (sent,) = _puts(runtime, WORKSPACE)
    assert "./seed.txt" in sent and not any(name.endswith("/.git") for name in sent)
    # over the worker's worktree, and committed there as before
    assert not (Path(worktree) / "seed.txt").exists()
    assert (Path(worktree) / "src" / "new.py").read_text(encoding="utf-8") == "print(2)\n"
    assert _git(["log", "-1", "--format=%s"], worktree).stdout.strip() == "sdlc checkpoint (exit=0)"
    assert _git(["status", "--porcelain"], worktree).stdout == ""
    assert result.commit_sha and result.sandbox is not None
    assert result.sandbox.sandbox_id == SANDBOX_ID and result.sandbox.made == "created"
    assert result.sandbox.tier == "container" and result.sandbox.isolation == "fake (a row)"
    assert runtime.spec is not None  # and the sandbox was given the provider's variables
    assert dict(runtime.spec.env) == {"ANTHROPIC_API_KEY": "a-provider-key"}


def test_a_failed_attempt_leaves_its_sandbox_for_the_next_one(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    _use(monkeypatch, _InsideHarness(runtime, {"half.py": "x = 1\n"}, exit_code=3))

    result = _run(worktree, in_sandbox=True)

    assert result.exit_code == 3
    verbs = [call[0] for call in runtime.calls]
    assert verbs[-1] == "get_tree" and "stop" not in verbs
    assert (Path(worktree) / "half.py").exists()  # what it wrote still came back
    assert _git(["log", "-1", "--format=%s"], worktree).stdout.strip() == "sdlc checkpoint (exit=3)"


def test_a_later_attempt_attaches_to_the_sandbox_of_the_one_before(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = FakeRuntime(made="attached")
    set_worker_runtime(runtime)
    _use(monkeypatch, _InsideHarness(runtime, {}))

    result = _run(worktree, in_sandbox=True, attempt=2)

    assert result.sandbox is not None and result.sandbox.made == "attached"
    # what an attached sandbox held of the attempt before does not come out with this one's tree
    assert [call[0] for call in runtime.calls][2:6] == ["exec", "put_tree", "exec", "get_tree"]


def test_without_a_sandbox_nothing_of_the_sandbox_is_touched(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    harness = _OnHostHarness({"b.txt": "bee\n"})
    _use(monkeypatch, harness)

    result = _run(worktree)

    assert runtime.calls == [] and result.sandbox is None
    assert harness.request is not None and harness.request.cwd == worktree
    assert (Path(worktree) / "b.txt").read_text(encoding="utf-8") == "bee\n"


def test_the_process_tier_runs_the_cli_in_the_worktree_itself(
    worktree: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path / "locks"))
    runtime = FakeRuntime(tier=SandboxTier.PROCESS, isolation=NO_ISOLATION)
    set_worker_runtime(runtime)
    harness = _OnHostHarness({"b.txt": "bee\n"})
    _use(monkeypatch, harness)

    result = _run(worktree, in_sandbox=True)

    assert harness.request is not None and harness.request.cwd == worktree
    assert result.sandbox is not None and result.sandbox.tier == "process"
    assert result.sandbox.isolation == NO_ISOLATION
    assert [call[0] for call in runtime.calls] == ["ensure", "how_made", "stop"]
    assert (Path(worktree) / "b.txt").exists()
    set_worker_runtime(None)


def test_the_sandbox_s_lock_is_held_for_the_length_of_the_attempt(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    seen: dict[str, object] = {}

    class _Probing(_InsideHarness):
        async def run(self, req: HarnessRequest, heartbeat=None) -> HarnessRunResult:
            with pytest.raises(SandboxBusy, match=SANDBOX_ID):
                with sandbox_lock(SANDBOX_ID):
                    pass
            seen["inside"] = True
            return await super().run(req, heartbeat)

    _use(monkeypatch, _Probing(runtime, {}))

    _run(worktree, in_sandbox=True)

    assert seen == {"inside": True}
    with sandbox_lock(SANDBOX_ID):  # released with the attempt
        pass


def test_the_hook_runs_on_the_sandbox_s_python_over_files_staged_in_its_home(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    policy_file = tmp_path / "containment.yaml"
    policy_file.write_text(HOOK_POLICY, encoding="utf-8")
    harness = _InsideHarness(runtime, {})
    _use(monkeypatch, harness)

    result = _run(
        worktree,
        in_sandbox=True,
        containment_enabled=True,
        containment_policy_path=str(policy_file),
    )

    assert result.exit_code == 0 and harness.request is not None
    args = harness.request.extra_args
    assert Path(args[args.index("--settings") + 1]).as_posix() == f"{STAGED}/settings.json"
    staged: dict[str, bytes] = {}
    for part in _puts(runtime, STAGED):  # each file is staged on its own
        staged.update(part)
    assert set(staged) == {"containment.yaml", "settings.json"}  # no grants on a first attempt
    assert staged["containment.yaml"] == HOOK_POLICY.encode()
    hook = json.loads(staged["settings.json"])["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    assert hook == (
        f'"{PYTHON_INSIDE}" -m sdlc.harness.hook --worktree "{WORKSPACE}" '
        f'--policy "{STAGED}/containment.yaml"'
    )
    assert result.containment is not None and result.containment.enabled


def test_opencode_s_config_is_written_into_the_worktree_and_travels_with_the_tree(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    policy_file = tmp_path / "native.yaml"
    policy_file.write_text(
        "version: 1\nrules:\n  - id: no-rm\n    layer: native\n    tools: [Bash]\n"
        "    predicate: command_matches\n    patterns: ['rm -rf *']\n    reason: never\n",
        encoding="utf-8",
    )

    harness = _InsideOpencode(runtime, {})
    monkeypatch.setitem(sdlc.stages.code.activities.HARNESSES, HarnessKind.OPENCODE, harness)

    result = asyncio.run(
        run_coding_task(
            CodingTaskInput(
                harness=HarnessKind.OPENCODE,
                prompt="p",
                worktree=worktree,
                task_id="T",
                in_sandbox=True,
                containment_enabled=True,
                containment_policy_path=str(policy_file),
            )
        )
    )

    (sent,) = _puts(runtime, WORKSPACE)
    assert "./opencode.json" in sent, sorted(sent)  # written on the worker, sent with its tree
    assert Path(worktree, "opencode.json").is_file()
    assert result.exit_code == 0


def test_a_run_that_times_out_inside_the_sandbox_ends_it(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Hanging(FakeRuntime):
        async def spawn(self, sandbox, command, *, timeout_s=None, workdir=None):
            self.calls.append(("spawn", tuple(command), timeout_s, workdir))
            return _Process(code=None)  # a CLI that says nothing more, ever

    runtime = _Hanging()
    set_worker_runtime(runtime)
    _use(monkeypatch, ClaudeCodeHarness())  # the real run: the spawn is what is faked
    monkeypatch.setenv("PATH", "")  # should it spawn on the host, there is no CLI to reach

    with pytest.raises(TimeoutError):
        _run(worktree, in_sandbox=True, timeout_s=1)

    verbs = [call[0] for call in runtime.calls]
    assert verbs[-2:] == ["spawn", "stop"]  # ending the client does not end it; stop does
    spawn = next(call for call in runtime.calls if call[0] == "spawn")
    assert spawn[1][0] == "claude" and spawn[2] == 1 and spawn[3] == WORKSPACE
    assert not (Path(worktree) / "seed.txt").read_text(encoding="utf-8").startswith("x")


def test_the_sandbox_s_own_timeout_is_the_run_s_timeout(
    worktree: str, a_sandbox_image: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _TimedOut(FakeRuntime):
        async def spawn(self, sandbox, command, *, timeout_s=None, workdir=None):
            self.calls.append(("spawn", tuple(command)))
            return _Process(code=124)  # `timeout` inside the sandbox ended it

    runtime = _TimedOut()
    set_worker_runtime(runtime)
    _use(monkeypatch, ClaudeCodeHarness())
    monkeypatch.setenv("PATH", "")  # as above

    with pytest.raises(TimeoutError):
        _run(worktree, in_sandbox=True, timeout_s=1)

    assert [call[0] for call in runtime.calls][-2:] == ["spawn", "stop"]


# ------------ where a worker has no sandbox tier it can use: dev falls back, prod refuses


@pytest.fixture
def a_worker_with_no_profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("KROKER_PROFILE", raising=False)
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path / "locks"))
    set_worker_runtime(None)
    yield None
    set_worker_runtime(None)


def test_outside_prod_a_worker_that_names_no_image_runs_the_task_on_the_worker_with_a_warning(
    worktree: str,
    a_worker_with_no_profile: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Ruled 2026-12-26 (option B): the dev stack's worker has no engine and names no image; its
    # coding tasks run as they did before the sandbox per task, and nothing is silent about it.
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    harness = _OnHostHarness({"b.txt": "bee\n"})
    _use(monkeypatch, harness)

    with caplog.at_level(logging.WARNING, logger="sdlc.sandbox.task"):
        result = _run(worktree, in_sandbox=True)

    assert runtime.calls == [] and result.sandbox is None
    assert harness.request is not None and harness.request.cwd == worktree
    assert (Path(worktree) / "b.txt").exists()
    [warning] = [m for m in caplog.messages if SANDBOX_IMAGE_ENV in m]
    assert "no sandbox tier it can use" in warning and "on the worker" in warning


def test_under_prod_the_same_task_fails_with_the_refusal_and_runs_nothing(
    worktree: str, a_worker_with_no_profile: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KROKER_PROFILE", "prod")
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    harness = _OnHostHarness({"b.txt": "bee\n"})
    _use(monkeypatch, harness)

    with pytest.raises(SandboxNotWired, match=SANDBOX_IMAGE_ENV):
        _run(worktree, in_sandbox=True)

    assert harness.request is None and runtime.calls == []
    assert not (Path(worktree) / "b.txt").exists()


def test_outside_prod_any_other_refusal_still_fails_the_task(
    worktree: str, a_worker_with_no_profile: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An engine's hiccup must never quietly take a coding task out of its sandbox.
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)

    class _Undeliverable(FakeRuntime):
        def ensure(self, spec):
            self.calls.append(("ensure", spec))
            raise SandboxUnavailable("this engine offers neither gVisor nor a rootless daemon")

    runtime = _Undeliverable()
    set_worker_runtime(runtime)
    harness = _OnHostHarness({"b.txt": "bee\n"})
    _use(monkeypatch, harness)

    with pytest.raises(SandboxUnavailable, match="neither gVisor") as refused:
        _run(worktree, in_sandbox=True)

    assert not isinstance(refused.value, SandboxNotWired)
    assert harness.request is None and not (Path(worktree) / "b.txt").exists()


def test_outside_prod_the_process_tier_refusing_this_user_runs_the_task_on_the_worker(
    worktree: str,
    a_worker_with_no_profile: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    # The dev stack's worker is root in its container, and the process tier refuses root: the
    # second of the two wiring-want refusals, on the real process tier.
    monkeypatch.setenv(SANDBOX_TIER_ENV, "process")
    monkeypatch.setattr(sdlc.sandbox.process.os, "geteuid", lambda: 0)
    set_worker_runtime(ProcessRuntime(root=tmp_path / "sandboxes"))
    harness = _OnHostHarness({"b.txt": "bee\n"})
    _use(monkeypatch, harness)

    with caplog.at_level(logging.WARNING, logger="sdlc.sandbox.task"):
        result = _run(worktree, in_sandbox=True)

    assert result.sandbox is None and harness.request is not None
    assert harness.request.cwd == worktree and (Path(worktree) / "b.txt").exists()
    [warning] = [m for m in caplog.messages if "no sandbox tier it can use" in m]
    assert "root" in warning
    assert not (tmp_path / "sandboxes").exists()


def test_the_code_step_asks_for_the_sandbox_of_every_coding_task() -> None:
    # Every coding task the workflow runs gets its sandbox; a caller that leaves the flag out
    # runs the CLI on the worker (the rows above).
    import inspect

    from sdlc.stages.code.step import _execute_coding_task

    source = inspect.getsource(_execute_coding_task)
    at = source.index("CodingTaskInput(")
    assert "in_sandbox=True" in source[at : source.index("**pools.on_class", at)]


def test_the_result_model_is_importable_inside_a_workflow() -> None:
    # A workflow imports the harness's result models while it runs, and the sandbox forbids a
    # workflow the file system: the models must not pull the sandbox package in with them.
    code = (
        "import sys, sdlc.harness.models; "
        "assert not [m for m in sys.modules if m.startswith('sdlc.sandbox')], sorted("
        "m for m in sys.modules if m.startswith('sdlc.sandbox'))"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)

    assert done.returncode == 0, done.stderr[-600:]
