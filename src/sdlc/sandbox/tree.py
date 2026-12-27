"""A code task's tree in and out of a sandbox, and a command that streams (027 T209).

A code task's sandbox is made by :mod:`sdlc.sandbox.container`; what the task needs of it
beyond a command and its answer lives here, as a mixin every tier through an engine shares:

- the task's tree goes in as a tar and comes out as one, behind ``put_tree`` and ``get_tree``.
  The worker's worktree stays what git, lint, the diff and merge read; inside the sandbox the
  tree is the sandbox's own user's, because ``tar`` there unpacks it (``--no-same-owner``), and a
  tree copied in root-owned would be one that user could not write under ``--cap-drop ALL``;
- a command that streams (``spawn``): the engine's client as an asyncio process, for a harness
  CLI whose output is read while it runs. The command is bounded by ``timeout`` inside the
  sandbox, and ended for good by ``stop``;
- how the last ``ensure`` of a sandbox went (``how_made``): created, attached to, or made again.

This module imports the engine's side (:mod:`sdlc.sandbox.engine`) and nothing of the container
tier; the container tier imports it.
"""

from __future__ import annotations

import asyncio
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import IO, TextIO

from sdlc.sandbox.engine import (
    STREAM_LIMIT,
    TREE_TIMEOUT_S,
    WORKSPACE,
    EngineError,
    StreamCall,
    _env_text,
    _failed_bytes,
    _opened,
    exec_argv,
)
from sdlc.sandbox.runtime import Sandbox, SandboxError, SandboxSpec, check_timeout


class TaskTree:
    """What a code task's sandbox needs of a tier through an engine, on top of the tier. A mixin:
    the container tier has the attributes named here, and this class the methods that use them."""

    _engine: str
    _stream: StreamCall
    _specs: dict[str, SandboxSpec]
    _made: dict[str, str]
    _env_files: dict[str, Path]

    def _name(self, sandbox_id: str) -> str:  # the container tier's
        raise NotImplementedError

    def _drop_env_file(self, sandbox_id: str) -> None:
        path = self._env_files.pop(sandbox_id, None)
        if path is not None:
            path.unlink(missing_ok=True)

    def _forget(self, sandbox_id: str) -> None:
        """Everything the runtime held for a sandbox that is no longer."""
        self._specs.pop(sandbox_id, None)
        self._made.pop(sandbox_id, None)
        self._drop_env_file(sandbox_id)

    def _spec_of(self, sandbox: Sandbox) -> SandboxSpec:
        """The spec a sandbox was ensured with by this runtime, or the refusal."""
        spec = self._specs.get(sandbox.sandbox_id)
        if spec is None:
            raise SandboxError(f"sandbox {sandbox.sandbox_id!r} is not ensured by this runtime")
        return spec

    def _env_file_for(self, spec: SandboxSpec) -> Path:
        """The task's environment in a private file that lives as long as the sandbox is ensured
        here: a spawned command reads it at its start, and at no other time."""
        path = self._env_files.get(spec.sandbox_id)
        if path is None:
            handle: TextIO = tempfile.NamedTemporaryFile(  # type: ignore[assignment]
                "w", encoding="utf-8", prefix="kroker-sandbox-env-", delete=False
            )
            handle.write(_env_text(spec.env))
            handle.close()
            path = Path(handle.name)
            self._env_files[spec.sandbox_id] = path
        return path

    def how_made(self, sandbox_id: str) -> str:
        """What the last ``ensure`` of this sandbox did on this runtime: ``created``,
        ``attached`` or ``re-created``; empty where this runtime never ensured it."""
        return self._made.get(sandbox_id, "")

    def put_tree(self, sandbox: Sandbox, tree: IO[bytes] | bytes, path: str) -> None:
        """A tar of a task's tree, unpacked at ``path`` by the sandbox's own user: ``tar`` inside
        the sandbox reads the stream and owns what it writes (``--no-same-owner``). Nothing of
        the worker's ownership goes in. What was at ``path`` stays unless the caller cleared it."""
        name = self._name(self._spec_of(sandbox).sandbox_id)
        argv = [
            self._engine,
            "exec",
            "-i",
            name,
            "tar",
            "-x",
            "-f",
            "-",
            "-C",
            path,
            "--no-same-owner",
        ]
        with _opened(tree) as source:
            done = self._stream(argv, source, None, TREE_TIMEOUT_S)
        if done.returncode != 0:
            raise _failed_bytes(f"put a tree into {name}", done)

    def get_tree(self, sandbox: Sandbox, path: str) -> bytes:
        """A tar of what is at ``path`` in the sandbox, without the git repository the task made
        of its tree. Whole, in memory: a sandbox's writable place is bounded by its limits, so
        no tree in it is larger than they allow."""
        name = self._name(self._spec_of(sandbox).sandbox_id)
        argv = [
            self._engine,
            "exec",
            name,
            "tar",
            "-c",
            "-f",
            "-",
            "-C",
            path,
            "--exclude=./.git",
            ".",
        ]
        with tempfile.TemporaryFile() as sink:
            done = self._stream(argv, None, sink, TREE_TIMEOUT_S)
            if done.returncode != 0:
                raise _failed_bytes(f"get a tree out of {name}", done)
            sink.seek(0)
            return sink.read()

    async def spawn(
        self,
        sandbox: Sandbox,
        command: Sequence[str],
        *,
        timeout_s: float | None = None,
        workdir: str | None = None,
    ) -> asyncio.subprocess.Process:
        """Start a command in the sandbox and hand back the engine's client as an asyncio process,
        for a caller that reads a command's streams while it runs (a harness CLI). With a timeout,
        ``timeout`` bounds the command inside; ending the client does not end it, ``stop`` does.
        The environment is the spec's, from a file that lives as long as the sandbox is ensured
        by this runtime."""
        check_timeout(timeout_s)
        spec = self._spec_of(sandbox)
        argv = exec_argv(
            self._engine,
            self._name(spec.sandbox_id),
            command,
            env_file=self._env_file_for(spec),
            workdir=workdir or WORKSPACE,
            timeout_s=timeout_s,
        )
        try:
            return await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=STREAM_LIMIT,
                start_new_session=True,
            )
        except OSError as error:
            raise EngineError(f"{self._engine}: {error}", returncode=127) from None
