"""027 T205 (stage BE-2): the ``process`` tier (FR-PLT-022, concept §14.5).

The tier is the worker's own process under a restricted user, for development and tests only; its
isolation is none worth the name, and it says so. What it does hold: a task's command gets exactly
the environment its spec names (under a fixed base), a private workspace, a timeout that kills the
whole process tree, and nothing once it is stopped. The spec is validated here for both tiers: an
id that could not be a container name or a directory name is refused before any tier is asked."""

from __future__ import annotations

import json
import os
import stat
import sys
import time
from pathlib import Path

import pytest

from sdlc.sandbox import (
    MAX_OUTPUT_BYTES,
    ExecResult,
    Sandbox,
    SandboxError,
    SandboxLimits,
    SandboxSpec,
    SandboxSpecError,
    SandboxTier,
    SandboxTimeout,
    SandboxUnavailable,
)
from sdlc.sandbox.container import ContainerRuntime
from sdlc.sandbox.process import BASE_PATH, ProcessRuntime

MARKER = "kroker-t205-grandchild-7f3a"
PRINTENV = (
    "import json; print(json.dumps(dict( "
    "entry.split('=', 1) for entry in "
    "open('/proc/self/environ', 'rb').read().decode().split('\\0') if entry)))"
)


def _processes_naming(marker: str) -> list[str]:
    """The live processes whose command line carries ``marker``, read from /proc."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if marker.encode() in cmdline:
            found.append(entry.name)
    return found


def _wait_until_gone(marker: str, seconds: float = 5.0) -> list[str]:
    deadline = time.monotonic() + seconds
    left = _processes_naming(marker)
    while left and time.monotonic() < deadline:
        time.sleep(0.1)
        left = _processes_naming(marker)
    return left


# What a sandbox of this tier is.
def test_ensure_gives_a_private_workspace_and_says_the_tier_has_no_isolation(
    tmp_path: Path,
) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")

    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="unused-by-this-tier"))

    assert sandbox.tier is SandboxTier.PROCESS
    assert sandbox.isolation == "none (process tier)"
    workspace = tmp_path / "sandboxes" / "sbx_run_t04"
    assert workspace.is_dir()
    assert stat.S_IMODE(workspace.stat().st_mode) == 0o700


def test_a_sandbox_ensured_twice_keeps_one_workspace(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    spec = SandboxSpec(sandbox_id="sbx_run_t04", image="x")
    runtime.ensure(spec)
    again = runtime.ensure(spec)
    assert again == runtime.ensure(spec)
    assert sorted(p.name for p in (tmp_path / "sandboxes").iterdir()) == ["sbx_run_t04"]


def test_exec_returns_the_exit_code_both_streams_and_the_time_it_took(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))

    result = runtime.exec(
        sandbox,
        [
            sys.executable,
            "-c",
            "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)",
        ],
    )

    assert isinstance(result, ExecResult)
    assert result.exit_code == 3
    assert result.stdout == "out\n"
    assert result.stderr == "err\n"
    assert result.duration_ms >= 0


def test_the_command_runs_in_the_sandbox_workspace_or_the_directory_named(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))
    workspace = tmp_path / "sandboxes" / "sbx_run_t04"
    (workspace / "sub").mkdir()
    where = [sys.executable, "-c", "import os; print(os.getcwd())"]

    assert runtime.exec(sandbox, where).stdout.strip() == str(workspace)
    assert runtime.exec(sandbox, where, workdir="sub").stdout.strip() == str(workspace / "sub")


def test_a_workdir_outside_the_workspace_is_refused(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))

    with pytest.raises(SandboxError, match="workdir"):
        runtime.exec(sandbox, [sys.executable, "-c", "print(1)"], workdir="../elsewhere")
    with pytest.raises(SandboxError, match="workdir"):
        runtime.exec(sandbox, [sys.executable, "-c", "print(1)"], workdir=str(tmp_path))


# Exactly the task's environment.
def test_the_command_gets_the_spec_environment_over_a_fixed_path_and_nothing_of_the_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KROKER_T205_SENTINEL", "the-worker-knows-this")
    monkeypatch.setenv("PATH", "/a/path/only/the/worker/has")
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(
        SandboxSpec(sandbox_id="sbx_run_t04", image="x", env={"TASK_VAR": "1"})
    )

    # /proc/self/environ, not os.environ: a Python child adds LC_CTYPE itself (PEP 538).
    printenv = [sys.executable, "-c", PRINTENV]
    shown = runtime.exec(sandbox, printenv)
    environ = json.loads(shown.stdout)

    assert "KROKER_T205_SENTINEL" not in environ
    assert environ["PATH"] == BASE_PATH
    assert environ["TASK_VAR"] == "1"
    assert environ["HOME"] == str(tmp_path / "sandboxes" / "sbx_run_t04")
    assert set(environ) == {"PATH", "HOME", "TASK_VAR"}


def test_the_spec_environment_overrides_the_base(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(
        SandboxSpec(sandbox_id="sbx_run_t04", image="x", env={"PATH": "/tool/bin"})
    )

    shown = runtime.exec(sandbox, [sys.executable, "-c", "import os; print(os.environ['PATH'])"])

    assert shown.stdout.strip() == "/tool/bin"


# A timeout ends the whole tree, not only the child the runtime spawned.
def test_a_command_past_its_timeout_is_killed_with_every_process_it_started(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))
    tree = (
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)', sys.argv[1]])\n"
        "print('grandchild asked for', flush=True)\n"
        "time.sleep(300)\n"
    )
    try:
        with pytest.raises(SandboxTimeout, match="sbx_run_t04"):
            runtime.exec(sandbox, [sys.executable, "-c", tree, MARKER], timeout_s=1.5)
        assert _wait_until_gone(MARKER) == []
    finally:
        for pid in _processes_naming(MARKER):
            os.kill(int(pid), 9)


def test_a_command_that_ends_before_its_timeout_is_not_an_error(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))

    result = runtime.exec(sandbox, [sys.executable, "-c", "print('done')"], timeout_s=30)

    assert result.exit_code == 0


# Stopping.
def test_stop_removes_the_workspace_and_the_sandbox_is_no_longer_known(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))

    runtime.stop(sandbox)

    assert not (tmp_path / "sandboxes" / "sbx_run_t04").exists()
    with pytest.raises(SandboxError, match="sbx_run_t04"):
        runtime.exec(sandbox, [sys.executable, "-c", "print(1)"])


def test_stopping_a_sandbox_that_was_never_ensured_is_not_an_error(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")

    runtime.stop(
        Sandbox(sandbox_id="sbx_never", tier=SandboxTier.PROCESS, isolation="none (process tier)")
    )


# A restricted user is the one claim of the tier.
def test_the_tier_refuses_to_run_as_root(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")

    with pytest.raises(SandboxUnavailable, match="root"):
        runtime.available(euid=0)
    assert runtime.available(euid=1000) is None


def test_ensure_as_root_refuses_before_it_creates_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    monkeypatch.setattr(os, "geteuid", lambda: 0)

    with pytest.raises(SandboxUnavailable):
        runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))
    assert not (tmp_path / "sandboxes").exists()


# The spec, for both tiers.
@pytest.mark.parametrize(
    "bad",
    [
        "",
        "Upper",
        "a b",
        "a/b",
        "sbx;rm -rf",
        "-lead",
        ".dot",
        "sbx_x\ny",
        "a" * 129,
        "sbx_task_4$$",
    ],
)
def test_an_id_that_cannot_be_a_name_is_refused_by_both_tiers(bad: str, tmp_path: Path) -> None:
    process = ProcessRuntime(root=tmp_path / "sandboxes")
    calls: list[tuple[str, ...]] = []
    container = ContainerRuntime(
        run=lambda argv: calls.append(tuple(argv)) or ""  # type: ignore[arg-type,return-value]
    )

    with pytest.raises(SandboxSpecError, match="sandbox_id"):
        process.ensure(SandboxSpec(sandbox_id=bad, image="x"))
    with pytest.raises(SandboxSpecError, match="sandbox_id"):
        container.ensure(SandboxSpec(sandbox_id=bad, image="x"))
    assert calls == []
    assert not (tmp_path / "sandboxes").exists()


@pytest.mark.parametrize("field", ["cpus", "memory_mb", "pids", "disk_mb"])
@pytest.mark.parametrize("value", [0, -1])
def test_a_limit_that_is_not_positive_is_refused_naming_it(field: str, value: int) -> None:
    with pytest.raises(SandboxSpecError, match=field):
        SandboxLimits(**{field: value}).validate()


def test_an_image_must_be_named() -> None:
    with pytest.raises(SandboxSpecError, match="image"):
        SandboxSpec(sandbox_id="sbx_run_t04", image="").validate()


# The fix pass of the review (2026-12-23).
ESCAPED = "kroker-t205-escaped-9c1d"


def test_stop_refuses_an_id_that_cannot_be_a_name_and_removes_nothing(tmp_path: Path) -> None:
    root = tmp_path / "sandboxes"
    root.mkdir()
    keeper = tmp_path / "keeper"
    keeper.write_text("still here", encoding="utf-8")
    runtime = ProcessRuntime(root=root)

    for bad in ("..", ".", "", "a/b", "Upper"):
        with pytest.raises(SandboxSpecError, match="sandbox_id"):
            runtime.stop(
                Sandbox(sandbox_id=bad, tier=SandboxTier.PROCESS, isolation="none (process tier)")
            )

    assert keeper.read_text(encoding="utf-8") == "still here"
    assert root.is_dir()


def test_a_flood_is_kept_up_to_a_head_and_the_rest_is_counted(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))

    result = runtime.exec(
        sandbox, [sys.executable, "-c", f"import sys; sys.stdout.write('x' * {9 * 2**20})"]
    )

    assert result.exit_code == 0
    assert len(result.stdout) == MAX_OUTPUT_BYTES
    assert result.truncated == 9 * 2**20 - MAX_OUTPUT_BYTES


def test_output_that_is_not_utf_8_is_replaced_not_raised(tmp_path: Path) -> None:
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))

    result = runtime.exec(
        sandbox,
        [
            sys.executable,
            "-c",
            "import sys; sys.stdout.buffer.write(b'ok\\xff'); sys.stdout.flush()",
        ],
    )

    assert result.exit_code == 0
    assert result.stdout.startswith("ok") and "\ufffd" in result.stdout


def test_a_timeout_returns_at_the_timeout_though_a_process_left_the_group(tmp_path: Path) -> None:
    # A descendant that calls setsid() is out of the group the kill reaches. It must not hold this
    # call open by the pipes it inherited; it outlives the timeout until the worker ends.
    runtime = ProcessRuntime(root=tmp_path / "sandboxes")
    sandbox = runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))
    tree = (
        "import subprocess, sys, time\n"
        "subprocess.Popen(\n"
        "    [sys.executable, '-c', 'import os, time; os.setsid(); time.sleep(300)', sys.argv[1]]\n"
        ")\n"
        "time.sleep(300)\n"
    )
    started = time.monotonic()
    try:
        with pytest.raises(SandboxTimeout):
            runtime.exec(sandbox, [sys.executable, "-c", tree, ESCAPED], timeout_s=1.5)
        elapsed = time.monotonic() - started
        _wait_until_gone(MARKER)
    finally:
        for pid in _processes_naming(ESCAPED):
            os.kill(int(pid), 9)
    assert elapsed < 10


def test_a_root_that_is_another_users_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "sandboxes"
    root.mkdir()
    monkeypatch.setattr(os, "geteuid", lambda: root.stat().st_uid + 1)
    runtime = ProcessRuntime(root=root)

    with pytest.raises(SandboxUnavailable, match="another user"):
        runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))
    assert not (root / "sbx_run_t04").exists()


def test_a_root_left_open_is_closed_again(tmp_path: Path) -> None:
    root = tmp_path / "sandboxes"
    root.mkdir()
    root.chmod(0o777)
    runtime = ProcessRuntime(root=root)

    runtime.ensure(SandboxSpec(sandbox_id="sbx_run_t04", image="x"))

    assert stat.S_IMODE(root.stat().st_mode) == 0o700
