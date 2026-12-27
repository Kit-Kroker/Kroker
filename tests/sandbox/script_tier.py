"""The helpers of the `script` tier's rows (027 T206), shared by its two test files."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from sdlc.sandbox import ExecResult, SandboxLimits, SandboxSpec
from sdlc.sandbox.script import SCRIPT_IMAGE, ScriptRuntime

SENTINEL = "KROKER_T206_SENTINEL"
LEVEL = "language level: 3.14.0 (Monty)"
SMALL = SandboxLimits(cpus=1, memory_mb=32, pids=1, disk_mb=1)
needs_proc = pytest.mark.skipif(sys.platform != "linux", reason="reads /proc")


def runtime_of(**kwargs: object) -> ScriptRuntime:
    return ScriptRuntime(**kwargs)  # type: ignore[arg-type]


def spec_of(**overrides: object) -> SandboxSpec:
    fields: dict[str, object] = {"sandbox_id": "sbx_run_t04", "image": SCRIPT_IMAGE, **overrides}
    return SandboxSpec(**fields)  # type: ignore[arg-type]


def run_script(
    code: str,
    *,
    env: dict[str, str] | None = None,
    limits: SandboxLimits | None = None,
    timeout_s: float | None = None,
) -> ExecResult:
    """One command of one sandbox of a fresh runtime."""
    runtime = runtime_of()
    spec = spec_of(env=env or {}) if limits is None else spec_of(env=env or {}, limits=limits)
    return runtime.exec(runtime.ensure(spec), ["python3", "-c", code], timeout_s=timeout_s)


def monty_children() -> set[int]:
    """The live children of this process that are a `monty` worker, read from /proc."""
    found: set[int] = set()
    mine = os.getpid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text()
        except OSError:
            continue
        _, _, rest = stat.partition("(")
        comm, _, rest = rest.rpartition(")")
        fields = rest.split()
        if comm == "monty" and int(fields[1]) == mine:
            found.add(int(entry.name))
    return found


def wait_until(ready: Callable[[], bool], seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while not ready():
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)
    return True


def spin(runtime: ScriptRuntime, sandbox: object, outcomes: list[object], seconds: float) -> None:
    """A command that will time out, in the thread it is called from; what came is kept."""
    command = ["python3", "-c", "while True:\n    pass"]
    try:
        runtime.exec(sandbox, command, timeout_s=seconds)  # type: ignore[arg-type]
    except BaseException as error:  # noqa: BLE001 - the row reads what came
        outcomes.append(error)
