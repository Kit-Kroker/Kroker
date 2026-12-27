"""The engine's CLI and what every tier through an engine stands on (027 T205, 027 T209).

The engine is whatever CLI answers to the engine's name: Docker's, or Podman's, which takes the
same words. A tier is driven through that CLI and nothing else, so nothing here needs a container
library. In this module: the errors a call raises, the layout every sandbox made through an
engine has inside, and the ways its CLI is called — for an answer (:func:`cli_run`) and with a
binary stream through it (:func:`cli_stream`). The container tier
(:mod:`sdlc.sandbox.container`) and the task's tree (:mod:`sdlc.sandbox.tree`) both import it and
import nothing of each other.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import IO

from sdlc.sandbox.runtime import (
    MAX_OUTPUT_BYTES,
    Head,
    SandboxError,
    SandboxTimeout,
    pipe,
)

SCRATCH = "/tmp"
WORKSPACE = "/tmp/workspace"
HOME = "/tmp/home"
TMPDIR = "/tmp"
"""The layout inside a sandbox: its writable place is a tmpfs at ``/tmp`` (memory, bounded by
``limits.disk_mb``), the task's tree lives at ``/tmp/workspace``, the sandbox user's HOME is
``/tmp/home``, and commands look for temporary files under ``/tmp``."""

PYTHON_INSIDE = "/app/.venv/bin/python"
"""The interpreter of the sandbox image's own environment, where the hook module is: a harness
hook inside a sandbox runs on it."""

STAGED = HOME + "/.sdlc"
"""Where the files a harness CLI needs beside its tree are put inside a sandbox: the settings and
grants files, the policy. Under the sandbox's HOME, outside the workspace where the agent may
write anything."""

TREE_TIMEOUT_S = 900.0
"""How long a task's tree may take to go into a sandbox or to come out of one."""

STREAM_LIMIT = 10_000_000
"""The StreamReader limit of a spawned command's streams: a harness's text events can exceed a
pipe's default."""

Run = Callable[[Sequence[str], float | None], subprocess.CompletedProcess[str]]
"""One call of the engine's CLI: the argv and the seconds it may take; what the CLI answered. The
engine CLI's own answer carries ``dropped`` (what was not kept of its output) when it was
bounded."""

StreamCall = Callable[
    [Sequence[str], IO[bytes] | None, IO[bytes] | None, float], subprocess.CompletedProcess[bytes]
]
"""The engine's CLI with a binary stream through it: ``(argv, stdin, stdout, timeout)``. What a
test's engine answers for a tree."""


class EngineError(SandboxError):
    """The engine's CLI failed. ``stderr`` is what it said."""

    def __init__(self, message: str, *, returncode: int, stderr: str = "") -> None:
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


class NotStarted(EngineError):
    """A container this call made did not start. ``left`` is True when it could not be removed."""

    def __init__(
        self, message: str, *, returncode: int, stderr: str = "", left: bool = False
    ) -> None:
        super().__init__(message, returncode=returncode, stderr=stderr)
        self.left = left


class Answer(subprocess.CompletedProcess[str]):
    """What the engine's CLI answered, and how much of its output was not kept."""

    dropped: int = 0


def cli_run(
    argv: Sequence[str], timeout: float | None, max_output: int | None = None
) -> subprocess.CompletedProcess[str]:
    """The engine's CLI, run for its answer, of which at most ``max_output`` of each stream is kept
    (``dropped`` says how much was not). A client that gives up is a timeout, not an answer."""
    keep = MAX_OUTPUT_BYTES if max_output is None else max_output
    try:
        process = subprocess.Popen(
            list(argv),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
    except OSError as error:
        raise EngineError(f"{argv[0]}: {error}", returncode=127) from None
    out, err = Head(pipe(process.stdout), keep), Head(pipe(process.stderr), keep)
    out.thread.start()
    err.thread.start()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        out.thread.join(5)
        err.thread.join(5)
        raise SandboxTimeout(
            f"{' '.join(argv[:2])} was given {timeout:g} s and was still running"
        ) from None
    out.thread.join()
    err.thread.join()
    done = Answer(list(argv), process.returncode, out.text, err.text)
    done.dropped = out.dropped + err.dropped
    return done


def cli_stream(
    argv: Sequence[str],
    source: IO[bytes] | None,
    sink: IO[bytes] | None,
    timeout: float,
) -> subprocess.CompletedProcess[bytes]:
    """The engine's CLI with a binary stream through it: ``source`` is read on its stdin, and
    ``sink`` written from its stdout (either may be None, which is closed). A client that gives
    up is a timeout, not an answer."""
    try:
        done = subprocess.run(
            list(argv),
            stdin=source or subprocess.DEVNULL,
            stdout=sink or subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise SandboxTimeout(
            f"{' '.join(argv[:3])} was given {timeout:g} s and was still running"
        ) from None
    except OSError as error:
        raise EngineError(f"{argv[0]}: {error}", returncode=127) from None
    return done


def _failed(verb: str, done: subprocess.CompletedProcess[str]) -> EngineError:
    said = (done.stderr or done.stdout or "").strip()
    return EngineError(
        f"{verb} failed with exit {done.returncode}: {said}",
        returncode=done.returncode,
        stderr=said,
    )


def _failed_bytes(verb: str, done: subprocess.CompletedProcess[bytes]) -> EngineError:
    said = (done.stderr or done.stdout or b"").decode(errors="replace").strip()
    return EngineError(
        f"{verb} failed with exit {done.returncode}: {said}",
        returncode=done.returncode,
        stderr=said,
    )


def exec_argv(
    engine: str,
    name: str,
    command: Sequence[str],
    *,
    env_file: Path,
    workdir: str = WORKSPACE,
    timeout_s: float | None = None,
) -> list[str]:
    """The words that run one command in a sandbox. With a timeout, ``timeout`` bounds it inside."""
    bounded = list(command)
    if timeout_s is not None:
        bounded = ["timeout", "-k", "5", str(max(1, int(timeout_s))), *bounded]
    return [engine, "exec", "--workdir", workdir, "--env-file", str(env_file), name, *bounded]


def _env_text(env: Mapping[str, str]) -> str:
    """The task's environment as an engine's ``--env-file`` reads it, no value on a command
    line."""
    return "".join(f"{name}={value}\n" for name, value in sorted(env.items()))


@contextmanager
def _opened(tree: IO[bytes] | bytes) -> Iterator[IO[bytes]]:
    """A tree given as bytes or as a stream, as a stream read from its start. Bytes are held in
    a real file for the length of the ``with``: a process's stdin is a descriptor, and a buffer
    has none (027 T209 measured on a sandbox: ``docker: fileno``)."""
    if isinstance(tree, bytes):
        with tempfile.TemporaryFile() as held:
            held.write(tree)
            held.seek(0)
            yield held
        return
    tree.seek(0)
    yield tree
