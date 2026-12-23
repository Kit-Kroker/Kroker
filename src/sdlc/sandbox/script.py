"""The ``script`` tier (FR-PLT-022; ADR-29; concept §14.5): agent-written Python in Monty.

For the orchestration code an agent writes, the small checks and scripts of a swarm, and the
builder's dry run (027 T708). The sandbox is Monty 1.0.0, a Python 3.14 subset implemented in
Rust: no container, no syscall filter and no virtual machine. The isolation is the interpreter
itself, which implements no operation that touches the host. With nothing handed in a script
cannot read a file, read an environment variable, open a socket or start a process: ``open`` is a
``PermissionError``, ``socket`` is a module not found. The clock and entropy are the two
exceptions, which every Monty session reads; they stay, and the operations page says so.

What the tier hands in, and what it holds. Each was measured on 1.0.0 (2026-12-23), and each
changed the design:

- **One command is one pool, one worker, one session.** Every command runs in its own ``monty``
  worker subprocess, made for it and ended with it, in a few milliseconds. Nothing of one
  command's state reaches the next, and no worker outlives its command, not even for a failure
  the caller keeps (its context holds the sandbox's error, and so the frame that owns the pool).
  The pool is closed on every path, since a worker would otherwise end when the last reference
  to it goes, not with its command.
- **The environment, exactly.** The spec's ``env`` answers ``os.getenv`` and ``os.environ``
  inside the sandbox, and nothing else: every other OS call is left to Monty's own refusal. A
  script cannot change what the next one is given. The worker process itself starts with an
  empty environment, so nothing of the worker's own is in its memory to begin with.
- **Python, and nothing else.** The protocol's command is ``python -c <code>``; anything else is
  refused by name, before a sandbox is made. A command ends as ``python -c`` would end it: 0
  when the script finished, 1 with the traceback on stderr when it raised, a bare ``SystemExit``
  as success and one with a message as exit 1. The value of the last expression is not converted
  for the host, as ``python -c`` prints nothing: the client would convert it outside the
  sandbox's memory limit and both clocks (measured: 477 MiB of host memory for a list the
  sandbox had already built). Where Monty 1.0.0 is not CPython the tier does not hide it: an
  exception takes no argument or one string, so ``raise SystemExit(0)`` and ``raise
  ValueError(404)`` are an internal error (exit 1), and there is no ``sys.exit``.
- **Bounded in time, by two clocks.** ``timeout_s`` is the sandbox's execution clock
  (``max_feed_duration_secs``): it runs for the whole command, across the calls a script makes
  to the host, where every other clock starts again (work spread between 1000 such calls ran 19
  times past a limit it was under). What it cannot reach is one long instruction, since its check
  waits for the interpreter's next checkpoint (``10**10**9`` ran for ever under it alone), so the
  pool's wall clock (``request_timeout``) is set one second later, as Monty's security page asks.
  A script cannot wait: ``sleep='zero'`` returns ``time.sleep`` and ``asyncio.sleep`` at once,
  since a wait costs nothing against the execution clock and ``request_timeout`` does not count
  it either (12 sleeps of 9.5 s ran 114 s under a limit of 1 s). ``asyncio.sleep(0)`` still
  yields. A command may call the host twenty thousand times (:data:`HOST_CALLS`), which is also
  the bound on a loop made only of such calls, since the sandbox's clock sees one late: in time
  the count is twenty thousand times what one call carries, about two seconds for one command
  over a small environment. With no timeout given, a command is bounded by :data:`CEILING_S`; a
  longer one is refused.
- **Bounded in memory.** ``memory_mb`` is the worker's heap (``max_memory``). Over it is a
  ``MemoryError`` the script cannot catch. ``pids`` and ``disk_mb`` cannot be exceeded, since the
  sandbox starts no process and has no disk; ``cpus`` below 1 is refused, because the sandbox
  runs one thread and cannot throttle it (measured: 99 per cent of one core in a busy loop).
- **Bounded in output.** What a script prints is kept to a head and the rest is counted, as in
  the other tiers. A traceback too: its last line, the type of the exception and the head of its
  message, is kept after a note when it will not fit.
- **A cap on concurrency.** At most ``max_concurrent`` commands of a runtime run at once, one
  core each; a further one waits for its turn. The default is the host's CPU count.

The worker is the binary that the pinned ``pydantic-monty-runtime`` distribution installed,
found by its own record and named to the pool by path. Neither ``MONTY_BIN`` nor ``PATH``
decides which binary is the sandbox (Monty's security page: pin the worker binary), and a worker
that does not say it is Monty is refused as what it says it is."""

from __future__ import annotations

import importlib.metadata
import os
import sys
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic_monty import (
    NOT_HANDLED,
    Monty,
    MontyCrashedError,
    MontyError,
    MontyRuntimeError,
    MontySession,
    MontySyntaxError,
    OsHandler,
    OSPolicy,
    ResourceLimits,
)

from sdlc.sandbox.runtime import (
    MAX_OUTPUT_BYTES,
    ExecResult,
    Sandbox,
    SandboxError,
    SandboxSpec,
    SandboxSpecError,
    SandboxTier,
    SandboxTimeout,
    SandboxUnavailable,
    check_timeout,
    milliseconds_since,
    validate_id,
)

SCRIPT_IMAGE = "monty"
"""The one image of the tier: what a spec names where the other tiers name a container's image."""

RUNTIME_DISTRIBUTION = "pydantic-monty-runtime"
"""The pinned distribution that installs the worker binary beside the interpreter's scripts."""

WORKER_NAME = "monty.exe" if sys.platform == "win32" else "monty"
SCRIPT_DIRS = ("bin", "Scripts")

INTERPRETERS = ("python", "python3")
"""What the first word of a command may be: the tier runs ``python -c <code>`` and nothing else."""

NO_VALUE = "\nNone\n"
"""What stands after the code: an expression statement with nothing for a value. ``feed_run``
returns the value of the last expression statement, converted for the host outside the sandbox's
memory limit and both clocks (measured: 755 MiB of host memory and 3 s for a list the sandbox had
already built). ``pass`` is no expression and does not do. A line in the first column completes
no dangling header (measured), so code that was incomplete stays a syntax error, except where its
last line ends in a line continuation: there nothing stands after it (:func:`_ends_joined`). An
error reported at the end of the code is reported a line or two later."""

LEVEL_PREFIX = "language level: "
LEVEL_PROBE = "import sys\nsys.version"
"""What the tier asks a new sandbox: its own account of what it is (``3.14.0 (Monty)`` on 1.0.0)."""
SANDBOX_MARK = "(Monty)"

CEILING_S = 3600.0
"""How long a command may run at most: the most the ``sandbox.run`` contract takes for
``timeout_seconds``, and the bound when its caller gave none. The other tiers wait for ever; this
one never does, since every script in it is untrusted and a busy loop would hold a core."""

WALL_GRACE_S = 1.0
"""How long the wall clock waits past the timeout, so that the sandbox's own clock ends the command
when it can reach it."""

READY_TIMEOUT_S = 30.0
"""How long the tier waits for a new sandbox to say what it is."""

HOST_CALLS = 20_000
"""How many times a command may call the host (``max_suspensions``): twenty times Monty's own count,
which ended a correct script at its 1001st read of the environment. A command that spends the count
ends as exit 1, with Monty's own words, as a memory limit does. The count is also the bound on a
loop made only of such calls, which the sandbox's clock cannot be: that looks at the time only
after some instructions, and under it alone such a loop ran 29 times its limit (measured, 1.0.0).
In time the count is twenty thousand times what one call carries: about 45 µs for one command over
a small environment, so the loop ends within about two seconds, whatever the timeout; 11 s for
eight such loops at once; 76 s for a loop reading one value of 1 MiB. What a call carries is the
environment's size, which is the caller's."""

SLEEP_POLICY: OSPolicy = {"sleep": "zero"}
"""A script cannot wait. A wait costs nothing against the execution clock, and the pool's wall clock
does not count it either, so sleeping would hold a worker outside every bound."""

LIMIT_SAID = ("time limit exceeded", "sleep limit exceeded")
"""How Monty's own limits word their ``TimeoutError``. Their error has no frame; one a script
raises has a frame, whatever it says."""

LAST_LINE_CHARS = 512
"""How much of a traceback's last line is kept when the traceback will not fit."""

Stream = Literal["stdout", "stderr"]


def worker_binary() -> Path:
    """The Monty worker that :data:`RUNTIME_DISTRIBUTION` installed, by the distribution's own
    record. A missing distribution or binary is the host's refusal, naming both."""
    unmet = (
        f"the script tier needs the Monty worker that {RUNTIME_DISTRIBUTION} installs beside the "
        "interpreter's scripts, and "
    )
    try:
        runtime = importlib.metadata.distribution(RUNTIME_DISTRIBUTION)
    except importlib.metadata.PackageNotFoundError:
        raise SandboxUnavailable(
            unmet + f"{RUNTIME_DISTRIBUTION} is not installed. Reinstall the environment "
            "(uv sync --frozen --extra dev); pydantic-monty is pinned and brings it"
        ) from None
    for entry in runtime.files or ():
        placed = Path(str(entry))
        if placed.parent.name in SCRIPT_DIRS and placed.name == WORKER_NAME:
            found = Path(os.path.normpath(str(runtime.locate_file(entry))))
            if found.is_file():
                return found
            raise SandboxUnavailable(
                unmet + f"{found} is not there, though the distribution lists it. Reinstall the "
                "environment (uv sync --frozen --extra dev)"
            )
    raise SandboxUnavailable(
        unmet + f"its record lists no {WORKER_NAME} under {SCRIPT_DIRS}. Reinstall the environment "
        "(uv sync --frozen --extra dev)"
    )


def code_of(command: Sequence[str]) -> str:
    """The code of ``python -c <code>``, the one command the tier runs. Anything else is refused by
    name, before a sandbox is made."""
    if isinstance(command, (str, bytes)):
        raise SandboxError(
            "a command is a sequence of words, `python -c <code>`, not one string: "
            f"got {len(command)} characters; wrap the code as ['python3', '-c', code]"
        )
    if not isinstance(command, Sequence):
        raise SandboxError(
            f"a command is a sequence of words, `python -c <code>`, got {type(command).__name__}"
        )
    words = list(command)
    if len(words) == 3 and words[0] in INTERPRETERS and words[1] == "-c":
        if not isinstance(words[2], str):
            raise SandboxError(
                f"the code of a command must be text, got {type(words[2]).__name__}: "
                "`python -c <code>`"
            )
        return words[2]
    more = " ..." if len(words) > 2 else ""
    raise SandboxError(
        "the script tier runs Python and nothing else: a command is `python -c <code>`, got "
        f"{words[:2]!r}{more} ({len(words)} words). A shell, a harness CLI or a package install "
        "belongs to the container tier"
    )


def _ends_joined(code: str) -> bool:
    """Whether the code's last line ends in a line continuation: a backslash outside every string
    literal of the line and outside a comment (the scan of the line is the round-3 review's).
    Anything that stood after it would join the statement it left dangling and complete it
    (measured: ``x = \\`` given a line after it ran as ``x = None``, in success). Such code is a
    syntax error as it stands, as under ``python -c``. A backslash inside a string joins nothing,
    and one inside a comment neither; a ``#`` inside a string would read as a comment, so the line
    is read with its quotes. Every shape measured reads right; the rows hold them."""
    last = code.rstrip().rsplit("\n", 1)[-1].rstrip()
    if not last.endswith("\\"):
        return False
    quote = ""
    i = 0
    while i < len(last):
        char = last[i]
        if quote:
            if char == "\\":
                i += 2  # an escaped character, the quote's own included
                continue
            if last.startswith(quote, i):
                i += len(quote)
                quote = ""
                continue
        elif char == "#":
            return False  # a comment runs to the end of the line, and joins nothing
        elif char in "'\"":
            quote = char * 3 if last.startswith(char * 3, i) else char
        i += 1
    return True


def _cpus() -> int:
    try:
        return max(len(os.sched_getaffinity(0)), 1)
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def _is_count(given: object) -> bool:
    """A whole number of at least one (and not a bool, which Python counts as an int): what the
    sandbox takes for the cap and for its memory."""
    return isinstance(given, int) and not isinstance(given, bool) and given >= 1


def _refuse_what_monty_cannot_take(spec: SandboxSpec) -> None:
    """What this tier hands Monty, checked before it is handed: memory is a whole number of MiB
    that fits in 64 bits, and the environment is text that UTF-8 carries."""
    memory = spec.limits.memory_mb
    if not _is_count(memory) or memory * 2**20 >= 2**64:
        raise SandboxSpecError(
            f"limits.memory_mb = {memory!r}: the script tier takes a whole number of MiB that "
            "fits in 64 bits"
        )
    for name, value in spec.env.items():
        for what, part in (("name", name), ("value", value)):
            try:
                part.encode("utf-8")
            except UnicodeEncodeError:
                raise SandboxSpecError(
                    f"env {name!r}: its {what} is not text that UTF-8 carries (a lone surrogate), "
                    "and the sandbox would fail at the script's first read of it"
                ) from None


def _environment(environ: Mapping[str, str]) -> OsHandler:
    """What a sandbox may read of the environment: the names its spec gives, and nothing else. Every
    other OS call is left to Monty (``NOT_HANDLED``), which refuses it in its own words. The mapping
    is copied on each read, so a change a script makes stays inside that script."""

    def answer(*, name: str, args: tuple[Any, ...], **_rest: Any) -> Any:
        if name == "os.getenv":
            return environ.get(args[0], args[1] if len(args) > 1 else None)
        if name == "os.environ":
            return dict(environ)
        return NOT_HANDLED

    return answer  # type: ignore[return-value]


class Sink:
    """Keeps the first ``keep`` characters a script prints to each stream, and counts the rest. A
    sandbox can print faster than a worker can hold it (64 MiB in 112 ms, measured)."""

    def __init__(self, keep: int) -> None:
        self._keep = keep
        self._kept: dict[str, list[str]] = {"stdout": [], "stderr": []}
        self._held: dict[str, int] = {"stdout": 0, "stderr": 0}
        self.dropped = 0

    def write(self, stream: Stream, text: str) -> None:
        """Keeps the head of ``text`` that fits, and counts the rest as dropped."""
        kept = text[: max(self._keep - self._held[stream], 0)]
        if kept:
            self._kept[stream].append(kept)
            self._held[stream] += len(kept)
        self.dropped += len(text) - len(kept)

    def __call__(self, stream: Stream, text: str) -> None:
        self.write(stream, text)

    def traceback(self, text: str) -> None:
        """A traceback is output like the rest, on stderr. When it will not fit, its last line (the
        type of the exception and the head of its message) is kept after a note: it is what says
        what went wrong, while a source line or a message can be as long as the sandbox's memory.
        The note is the tier's own text: it takes room, and is not counted as the script's output.
        """
        room = self._keep - self._held["stderr"]
        if len(text) <= room:
            self.write("stderr", text)
            return
        last = text.rstrip("\n").rsplit("\n", 1)[-1][:LAST_LINE_CHARS] + "\n"
        note = (
            f"[the middle of a traceback of {len(text)} characters was not kept; its last line]\n"
        )
        if room < len(note) + len(last) + 2:  # the two newlines around the note are the tier's too
            self.write("stderr", text)  # no room for more than the head: as any other output
            return
        head = text[: room - len(note) - len(last) - 2]
        self._kept["stderr"].append(head + "\n" + note + last)
        self._held["stderr"] += len(head) + len(note) + len(last) + 2
        self.dropped += len(text) - len(head) - len(last)

    def text(self, stream: Stream) -> str:
        return "".join(self._kept[stream])


def _discard(stream: Stream, text: str) -> None:
    """Prints nothing: a probe's output is not the host's to show."""


def _timed_out(spec: SandboxSpec, timeout_s: float | None, seconds: float, how: str) -> str:
    bound = (
        f"ran past {timeout_s:g} s"
        if timeout_s is not None
        else f"ran past the tier's ceiling of {seconds:g} s (no timeout was given)"
    )
    return f"the script in sandbox {spec.sandbox_id!r} {bound} and {how}"


def _ended(exit_code: int, sink: Sink, started: float) -> ExecResult:
    """How a script that did not finish cleanly ended, with what it printed before."""
    return ExecResult(
        exit_code,
        sink.text("stdout"),
        sink.text("stderr"),
        milliseconds_since(started),
        sink.dropped,
    )


class ScriptRuntime:
    """The ``script`` tier. Each command is one Monty worker, made for it and ended with it."""

    tier: ClassVar[SandboxTier] = SandboxTier.SCRIPT

    def __init__(self, *, binary: Path | None = None, max_concurrent: int | None = None) -> None:
        """:data:`RUNTIME_DISTRIBUTION`'s worker unless ``binary`` names one; at most
        ``max_concurrent`` commands at once, the host's CPU count by default."""
        if max_concurrent is None:
            cap = _cpus()
        else:
            if not _is_count(max_concurrent):
                raise ValueError(
                    f"max_concurrent must be a whole number of at least 1, got {max_concurrent!r}"
                )
            cap = max_concurrent
        self.max_concurrent = cap
        self._binary = binary
        self._slots = threading.BoundedSemaphore(cap)
        self._specs: dict[str, SandboxSpec] = {}

    def _worker(self) -> str:
        return str(self._binary if self._binary is not None else worker_binary())

    @contextmanager
    def _session(
        self, seconds: float, limits: ResourceLimits | None = None
    ) -> Iterator[MontySession]:
        """One pool and one worker, for one command, ended with it on every path. The pool's wall
        clock is the command's bound; the sandbox's own clocks come with ``limits``."""
        worker = self._worker()
        started = False
        try:
            with Monty(
                binary_path=worker,
                min_processes=0,
                max_processes=1,
                request_timeout=seconds + WALL_GRACE_S,
            ) as pool:
                with pool.checkout(
                    limits=limits, os_policy=SLEEP_POLICY, assert_message_annotations=False
                ) as session:
                    started = True
                    yield session
        except MontyError:
            raise  # the script's own news, read by the caller
        except (OSError, RuntimeError) as error:
            if started:
                raise  # raised by the command's run, not by the host's start of it
            raise SandboxUnavailable(
                f"this host cannot start a sandbox of the script tier from {worker}: {error}. "
                "Reinstall the environment (uv sync --frozen --extra dev), which brings the Monty "
                f"worker ({RUNTIME_DISTRIBUTION})"
            ) from None

    def _level(self) -> str:
        """What a new sandbox says it is, or the refusal: the host has no worker, or the worker is
        not Monty. The tier is delivered by the binary that runs, so it is read from the sandbox."""
        try:
            with self._session(READY_TIMEOUT_S) as session:
                said = session.feed_run(LEVEL_PROBE, print_callback=_discard)
        except MontyError as error:
            raise SandboxUnavailable(
                f"{self._worker()} is not the Monty sandbox: it did not answer the tier's probe "
                f"({error}). Reinstall the environment (uv sync --frozen --extra dev), which "
                f"brings the worker ({RUNTIME_DISTRIBUTION})"
            ) from None
        if not (isinstance(said, str) and said.endswith(SANDBOX_MARK)):
            raise SandboxUnavailable(
                f"{self._worker()} is not the Monty sandbox: it says it is {said!r}. The script "
                f"tier runs in Monty alone ({RUNTIME_DISTRIBUTION})"
            )
        return said

    def available(self) -> None:
        self._level()

    def ensure(self, spec: SandboxSpec) -> Sandbox:
        spec.validate()
        if spec.image != SCRIPT_IMAGE:
            raise SandboxSpecError(
                f"image {spec.image!r}: the script tier is made from one image, {SCRIPT_IMAGE!r}, "
                "the Monty sandbox (a Python subset, read from the sandbox itself). A container "
                "image belongs to the container tiers"
            )
        if spec.limits.cpus < 1:
            raise SandboxSpecError(
                f"limits.cpus = {spec.limits.cpus}: the script tier runs one thread and cannot "
                "throttle it; it never uses more than one core, so 1 is the least it takes"
            )
        _refuse_what_monty_cannot_take(spec)
        level = self._level()
        self._specs[spec.sandbox_id] = spec
        return Sandbox(spec.sandbox_id, self.tier, LEVEL_PREFIX + level)

    def _raised(
        self,
        error: MontyRuntimeError,
        spec: SandboxSpec,
        sink: Sink,
        started: float,
        timeout_s: float | None,
        seconds: float,
    ) -> ExecResult:
        """How a script that raised ended: as ``python -c`` would end it, or a timeout when the
        raise was the sandbox's own limit (which has no frame, whatever a script raises)."""
        inner = error.exception()
        if (
            isinstance(inner, TimeoutError)
            and not error.traceback()
            and any(said in str(inner) for said in LIMIT_SAID)
        ):
            raise SandboxTimeout(
                _timed_out(spec, timeout_s, seconds, "was ended inside the sandbox")
            ) from None
        if isinstance(inner, SystemExit):
            # CPython: a bare SystemExit is success; one with a message prints it and exits 1.
            # Monty words the bare form as a code of ''.
            if not str(inner):
                return _ended(0, sink, started)
            sink.write("stderr", str(inner) + "\n")
            return _ended(1, sink, started)
        sink.traceback(error.display("traceback") + "\n")
        return _ended(1, sink, started)

    def exec(
        self,
        sandbox: Sandbox,
        command: Sequence[str],
        *,
        timeout_s: float | None = None,
        workdir: str | None = None,
    ) -> ExecResult:
        check_timeout(timeout_s)
        if timeout_s is not None and timeout_s > CEILING_S:
            raise SandboxError(
                f"timeout_s = {timeout_s:g}: the script tier takes at most {CEILING_S:g} s, the "
                "most the sandbox.run contract allows; a command without a timeout is bounded by "
                "the same"
            )
        spec = self._specs.get(sandbox.sandbox_id)
        if spec is None:
            raise SandboxError(f"sandbox {sandbox.sandbox_id!r} is not ensured by this runtime")
        if workdir is not None:
            raise SandboxError(
                f"workdir {workdir!r}: the script tier has no filesystem, so a command of it has "
                "no working directory"
            )
        code = code_of(command)
        seconds = CEILING_S if timeout_s is None else timeout_s
        limits: ResourceLimits = {
            "max_memory": spec.limits.memory_mb * 2**20,
            "max_feed_duration_secs": seconds,
            "max_suspensions": HOST_CALLS,
        }
        sink = Sink(MAX_OUTPUT_BYTES)
        with self._slots:  # the wait for a turn is not the command's time
            started = time.monotonic()
            try:
                with self._session(seconds, limits) as session:
                    fed = code if _ends_joined(code) else code + NO_VALUE
                    session.feed_run(fed, print_callback=sink, os=_environment(spec.env))
            except MontySyntaxError as error:
                sink.traceback(error.display("traceback") + "\n")
                return _ended(1, sink, started)
            except MontyRuntimeError as error:
                return self._raised(error, spec, sink, started, timeout_s, seconds)
            except MontyCrashedError as error:
                if error.timed_out:
                    raise SandboxTimeout(
                        _timed_out(spec, timeout_s, seconds, "its worker was ended")
                    ) from None
                raise SandboxError(
                    f"the worker of sandbox {spec.sandbox_id!r} ended before its script did "
                    f"({error}). The command did not finish; the next one runs in a new worker"
                ) from None
            except MontyError as error:
                raise SandboxError(
                    f"the command in sandbox {spec.sandbox_id!r} did not finish ({error})"
                ) from None
            except SandboxError:
                raise
            except Exception as error:  # the client's own failure, which the tier did not foresee
                raise SandboxError(
                    f"the command in sandbox {spec.sandbox_id!r} did not finish: "
                    f"{type(error).__name__}: {error}"
                ) from error
        return ExecResult(
            0, sink.text("stdout"), sink.text("stderr"), milliseconds_since(started), sink.dropped
        )

    def stop(self, sandbox: Sandbox) -> None:
        validate_id(sandbox.sandbox_id)
        self._specs.pop(sandbox.sandbox_id, None)
