"""The ``process`` tier (FR-PLT-022; concept §14.5): the worker's own process, a restricted user.

Development and tests only: the tier's isolation is none worth the name, and a sandbox of it
says so (:data:`sdlc.sandbox.runtime.NO_ISOLATION`). The ``prod`` profile refuses to boot with
it configured (:mod:`sdlc.sandbox.policy`, NFR-P7-08).

What the tier does hold. A task's command gets exactly the environment its spec names over a
fixed path and a home, and nothing of the worker's own; it runs in a private workspace under a
root that is the worker user's alone, or in a directory inside it; a timeout kills the process
group the command started (a process that leaves the group by its own ``setsid`` outlives it,
until the worker ends); a command's output is kept up to a head and counted beyond it; a stopped
sandbox's workspace is gone. What it cannot hold: the spec's limits are validated and not
enforced, since a parent process has no cgroup of its own to put a child in, and a root worker
is refused rather than trusted."""

from __future__ import annotations

import asyncio
import os
import shutil
import signal
import subprocess
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import IO, ClassVar

from sdlc.sandbox.runtime import (
    MAX_OUTPUT_BYTES,
    NO_ISOLATION,
    ExecResult,
    Head,
    Sandbox,
    SandboxError,
    SandboxSpec,
    SandboxTier,
    SandboxTimeout,
    SandboxUnavailable,
    check_timeout,
    milliseconds_since,
    pipe,
    process_user_not_wired,
    validate_id,
)

BASE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
"""What a command looks programs up with, unless its task's environment names a path of its own."""


class ProcessRuntime:
    """The ``process`` tier: each sandbox is a private directory and the worker's own process."""

    tier: ClassVar[SandboxTier] = SandboxTier.PROCESS

    def __init__(self, root: Path | None = None) -> None:
        self._root = (
            Path(root) if root is not None else Path(tempfile.gettempdir()) / "kroker-sandboxes"
        )
        self._specs: dict[str, SandboxSpec] = {}
        self._made: dict[str, str] = {}  # what the last ensure of a sandbox did (027 T209)

    def workspace(self, sandbox_id: str) -> Path:
        return self._root / sandbox_id

    def available(self, euid: int | None = None) -> None:
        met = os.geteuid() if euid is None else euid
        if met == 0:
            raise process_user_not_wired()

    def _own_root(self) -> Path:
        """The root of the tier's workspaces, private to the worker's user, or a refusal."""
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        met = self._root.stat()
        if met.st_uid != os.geteuid():
            raise SandboxUnavailable(
                f"{self._root} is another user's directory: the process tier keeps its workspaces "
                "under a root the worker's user owns alone"
            )
        if met.st_mode & 0o077:
            self._root.chmod(0o700)  # a root left open by something else is closed again
        return self._root

    def ensure(self, spec: SandboxSpec) -> Sandbox:
        spec.validate()
        self.available()
        workspace = self._own_root() / spec.sandbox_id
        self._made[spec.sandbox_id] = "attached" if workspace.is_dir() else "created"
        workspace.mkdir(mode=0o700, exist_ok=True)
        workspace.chmod(0o700)  # a workspace left by a worker that died keeps its privacy
        self._specs[spec.sandbox_id] = spec
        return Sandbox(spec.sandbox_id, self.tier, NO_ISOLATION)

    def exec(
        self,
        sandbox: Sandbox,
        command: Sequence[str],
        *,
        timeout_s: float | None = None,
        workdir: str | None = None,
    ) -> ExecResult:
        check_timeout(timeout_s)
        spec = self._specs.get(sandbox.sandbox_id)
        if spec is None:
            raise SandboxError(f"sandbox {sandbox.sandbox_id!r} is not ensured by this runtime")
        workspace = self.workspace(spec.sandbox_id).resolve()
        where = workspace if workdir is None else (workspace / workdir).resolve()
        if not where.is_relative_to(workspace):
            raise SandboxError(f"workdir {workdir!r} is outside the sandbox's workspace")
        env = {"PATH": BASE_PATH, "HOME": str(workspace), **spec.env}
        started = time.monotonic()
        try:
            process = subprocess.Popen(  # the command is the task's, by design
                list(command),
                cwd=where,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                errors="replace",
                start_new_session=True,
            )
        except (FileNotFoundError, NotADirectoryError, PermissionError) as error:
            return ExecResult(
                127, "", f"{type(error).__name__}: {error}\n", milliseconds_since(started)
            )
        out = Head(pipe(process.stdout), MAX_OUTPUT_BYTES)
        err = Head(pipe(process.stderr), MAX_OUTPUT_BYTES)
        out.thread.start()
        err.thread.start()
        try:
            process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            self._end_group(process)
            raise SandboxTimeout(
                f"{command[0]} in sandbox {sandbox.sandbox_id!r} ran past {timeout_s:g} s and was "
                "killed, with the process group it started"
            ) from None
        out.thread.join()
        err.thread.join()
        return ExecResult(
            process.returncode,
            out.text,
            err.text,
            milliseconds_since(started),
            out.dropped + err.dropped,
        )

    @staticmethod
    def _end_group(process: subprocess.Popen[str]) -> None:
        """Every process of the group the command started, the command included.

        The pipes are left to the readers. They are daemon threads, and a process that left the
        group holds their write end until it dies; closing the descriptors here would make the
        objects close the same numbers again later, by then someone else's. This call does not wait
        for them: ``wait`` returns with the command.
        """
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()

    def stop(self, sandbox: Sandbox) -> None:
        validate_id(sandbox.sandbox_id)
        self._specs.pop(sandbox.sandbox_id, None)
        self._made.pop(sandbox.sandbox_id, None)
        shutil.rmtree(self.workspace(sandbox.sandbox_id), ignore_errors=True)

    # ---- A code task's sandbox (027 T209): the task runs in its worktree itself in this tier

    def how_made(self, sandbox_id: str) -> str:
        """``attached`` where the workspace was there, ``created`` where this tier made it;
        empty where neither."""
        return self._made.get(sandbox_id, "")

    def _copies_nothing(self, sandbox: Sandbox) -> SandboxError:
        return SandboxError(
            f"the process tier runs a code task in its worktree itself and copies no tree: "
            f"sandbox {sandbox.sandbox_id!r} is of that tier"
        )

    def put_tree(self, sandbox: Sandbox, tree: IO[bytes] | bytes, path: str) -> None:
        del tree, path
        raise self._copies_nothing(sandbox)

    def get_tree(self, sandbox: Sandbox, path: str) -> bytes:
        del path
        raise self._copies_nothing(sandbox)

    async def spawn(
        self,
        sandbox: Sandbox,
        command: Sequence[str],
        *,
        timeout_s: float | None = None,
        workdir: str | None = None,
    ) -> asyncio.subprocess.Process:
        del command, timeout_s, workdir
        raise self._copies_nothing(sandbox)
