"""The one ``SandboxRuntime`` protocol, and what every tier shares (ADR-29; concept D8 and §14.5).

All tiers sit behind it: an activity asks for a tier, the runtime decides how. What a task asks
for is a :class:`SandboxSpec`; what it gets back is a :class:`Sandbox`, which says which tier it
is in and how that tier was delivered on its host, read from the sandbox itself, so no caller
can mistake a weaker delivery for the tier.

The tiers built at the time of writing are the ``container`` tier
(:mod:`sdlc.sandbox.container`), the ``process`` tier (:mod:`sdlc.sandbox.process`) and the
``script`` tier (:mod:`sdlc.sandbox.script`), and :mod:`sdlc.sandbox.policy` says which is allowed
where. Every error here names the sandbox, the field or the cause, and what to do about it."""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import IO, Any, ClassVar, Protocol, runtime_checkable


class SandboxTier(StrEnum):
    """The five tiers of FR-PLT-022, by the names the ``sandbox.run`` tool's contract takes."""

    SCRIPT = "script"
    CONTAINER = "container"
    CONTAINER_NESTED = "container-nested"
    MICROVM = "microvm"
    PROCESS = "process"


class SandboxError(Exception):
    """A sandbox could not be made, used or stopped. The message names the sandbox and the cause."""


class SandboxSpecError(SandboxError, ValueError):
    """What a task asked for cannot be a sandbox. The message names the field."""


class SandboxUnavailable(SandboxError):
    """This host cannot offer the tier as defined: a named refusal, never a weaker delivery."""


class SandboxTimeout(SandboxError):
    """A command ran past its timeout and was ended, with the processes it started."""


class SandboxNotWired(SandboxUnavailable):
    """The install has not wired what a code task's sandbox of this tier needs: no image named
    for a tier through an engine (``wiring == "image"``), or the ``process`` tier for the user
    the worker runs as (``"process-user"``). A class of its own, apart from every other refusal
    (027 T209): outside the ``prod`` profile a coding task falls back to the worker on exactly
    these two, and on nothing else — an engine that does not answer is an ordinary failure."""

    wiring: str

    def __init__(self, wiring: str, message: str) -> None:
        super().__init__(message)
        self.wiring = wiring


def process_user_not_wired() -> SandboxNotWired:
    """The ``process`` tier's refusal to run as root, as a wiring the install lacks."""
    return SandboxNotWired(
        "process-user",
        "the process tier runs as the worker's own user, and root is not a restricted user: "
        "run the worker as another user, or take the container tier "
        "(KROKER_SANDBOX_TIER=container)",
    )


class SandboxBusy(SandboxError):
    """Another attempt of this sandbox is running. One at a time, among the workers that share
    the lock directory (``SDLC_SANDBOX_LOCKS``): containers of one host, each with its own
    ``/tmp``, do not."""


ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}")
"""A sandbox id: one that is as good as a container's name as a directory's. A code task's is made
by :func:`sandbox_id_for`.
"""

ID_PART = 48
"""How much of the run's and of the task's id a sandbox id keeps before the hash at its end; with
two dashes and the hash it stays under the 128 an engine takes."""

ID_DIGEST = 8
"""Hex digits of the hash at the end of a sandbox id."""

ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
"""A name the engines' ``--env-file`` takes: letters, digits and underscores, never a digit first.
"""


def validate_id(sandbox_id: str) -> None:
    """A sandbox id that could not be a container's name or a directory's is refused, before any
    tier, any engine or any directory hears of it."""
    if not ID_PATTERN.fullmatch(sandbox_id):
        raise SandboxSpecError(
            f"sandbox_id {sandbox_id!r} must match {ID_PATTERN.pattern!r}: "
            "a lowercase letter or a digit, then lowercase letters, digits, dots, dashes or "
            "underscores, 128 characters at most"
        )


def _id_part(text: str, fallback: str) -> str:
    """``text`` as a sandbox id may spell it: lower-case, every run of characters outside
    ``ID_PATTERN``'s alphabet one dash, a letter or a digit at either end, at most ``ID_PART``
    characters, and ``fallback`` when nothing is left to spell."""
    folded = re.sub(r"[^a-z0-9._-]+", "-", text.lower()).strip("-._")
    return folded[:ID_PART].rstrip("-._") or fallback


def sandbox_id_for(run_id: str, task_id: str) -> str:
    """The deterministic id of a code task's sandbox (FR-PLT-020): from the run's id and the
    task's alone, so a retry and a restart of the run under the same id address one sandbox and
    two tasks never share one. The hash at the end tells two ids alike in what the id keeps
    apart. The result is one :func:`validate_id` takes."""
    digest = hashlib.sha256(f"{run_id}\x00{task_id}".encode()).hexdigest()[:ID_DIGEST]
    return f"{_id_part(run_id, 'run')}-{_id_part(task_id, 'task')}-{digest}"


@dataclass(frozen=True, slots=True)
class SandboxLimits:
    """What an OS-level tier bounds (FR-PLT-023): CPU, memory, processes and disk.

    The defaults leave a harness CLI, a package install and a test suite room to breathe; a
    task's spec narrows them. A container enforces all four; the ``process`` tier enforces none
    and says so; the ``script`` tier enforces memory, cannot exceed processes or disk, and takes
    one CPU at least. ``pids`` counts threads under an engine, and under gVisor the sandbox's own
    threads count too (027 T205 measured about 80 of them). In the container tier ``disk_mb`` is
    memory, shared with the task's heap under ``memory_mb``."""

    cpus: float = 2.0
    memory_mb: int = 4096
    pids: int = 1024
    disk_mb: int = 2048

    def validate(self) -> None:
        for name in ("cpus", "memory_mb", "pids", "disk_mb"):
            value: Any = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                raise SandboxSpecError(f"limits.{name} must be a positive number, got {value!r}")


@dataclass(frozen=True, slots=True)
class SandboxSpec:
    """What a task asks for: the deterministic id of its sandbox, the image, the bounds, the
    environment.

    ``env`` is exactly what the task's grants resolve to (027 T215 builds it); it is handed to each
    command and never written into a container's configuration, and it stays out of the repr.
    ``egress`` is False for an evaluation sandbox, which has no network at all (FR-PLT-024).
    """

    sandbox_id: str
    image: str
    limits: SandboxLimits = SandboxLimits()
    env: Mapping[str, str] = field(default_factory=dict, repr=False)
    egress: bool = True

    def validate(self) -> None:
        validate_id(self.sandbox_id)
        if not self.image.strip() or self.image != self.image.strip():
            raise SandboxSpecError("image must name the image the sandbox is made from")
        if not isinstance(self.egress, bool):
            raise SandboxSpecError(
                "egress must be true or false: whether the sandbox may reach the network through "
                "the allowlist at all"
            )
        if self.image.startswith("-"):
            raise SandboxSpecError(
                f"image {self.image!r} starts with a dash, "
                "and the engine would read it as an option"
            )
        self.limits.validate()
        for name, value in self.env.items():
            if not ENV_NAME.fullmatch(name):
                raise SandboxSpecError(
                    f"env name {name!r} is not a name an environment variable can have"
                )
            if "\n" in value or "\x00" in value:
                raise SandboxSpecError(
                    f"env {name!r} holds a newline or a NUL, which no engine's env file carries"
                )


NO_ISOLATION = "none (process tier)"
"""How the ``process`` tier is delivered; the only value that names no boundary."""

ENGINE_TIERS: frozenset[SandboxTier] = frozenset(
    {SandboxTier.CONTAINER, SandboxTier.CONTAINER_NESTED, SandboxTier.MICROVM}
)
"""The tiers made through a container engine. In them a task's tree travels in and out of the
sandbox; the ``process`` tier runs the task where the tree already is."""


@dataclass(frozen=True, slots=True)
class Sandbox:
    """A sandbox that exists: its id, its tier, and how the tier was delivered on its host."""

    sandbox_id: str
    tier: SandboxTier
    isolation: str


MAX_OUTPUT_BYTES = 8 * 2**20
"""How much of each stream of a command a runtime keeps. A sandbox can produce output faster than a
worker can hold it (027 T205 measured 400 MiB in four seconds from a sandbox capped at 64 MiB); the
rest is counted, not kept (``ExecResult.truncated``)."""


@dataclass(frozen=True, slots=True)
class ExecResult:
    """How a command ended. The ``sandbox.run`` tool's contract reports the same four fields.

    ``truncated`` is how many characters the command produced beyond the head the runtime kept,
    both streams together; zero when nothing was dropped."""

    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    truncated: int = 0


def check_timeout(timeout_s: float | None) -> None:
    """A timeout, when there is one, is a positive number of seconds."""
    if timeout_s is not None and (not math.isfinite(timeout_s) or timeout_s <= 0):
        raise SandboxError(f"timeout_s must be a positive number of seconds, got {timeout_s!r}")


def milliseconds_since(started: float) -> int:
    """Whole milliseconds since ``started`` on the monotonic clock: how long a command took."""
    return round((time.monotonic() - started) * 1000)


def pipe(stream: IO[str] | None) -> IO[str]:
    """A pipe a process was started with (it always is, here)."""
    assert stream is not None
    return stream


class Head:
    """Reads a command's stream to its end in a thread, keeping its first ``keep`` characters."""

    def __init__(self, stream: IO[str], keep: int) -> None:
        self._stream = stream
        self._keep = keep
        self.text = ""
        self.dropped = 0
        self.thread = threading.Thread(target=self._read, daemon=True)

    def _read(self) -> None:
        kept: list[str] = []
        held = 0
        total = 0
        while True:
            chunk = self._stream.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if held < self._keep:
                kept.append(chunk[: self._keep - held])
                held += len(kept[-1])
        self.text = "".join(kept)
        self.dropped = total - held


@runtime_checkable
class SandboxRuntime(Protocol):
    """A tier. ``ensure`` makes the sandbox if it is absent and attaches to it if it is the sandbox
    this spec asks for (ADR-29); a command runs inside it by ``exec``; ``stop`` ends it."""

    tier: ClassVar[SandboxTier]

    def available(self) -> None:
        """Raises :class:`SandboxUnavailable` when this host cannot offer the tier as defined."""
        ...

    def ensure(self, spec: SandboxSpec) -> Sandbox: ...

    def exec(
        self,
        sandbox: Sandbox,
        command: Sequence[str],
        *,
        timeout_s: float | None = None,
        workdir: str | None = None,
    ) -> ExecResult: ...

    def stop(self, sandbox: Sandbox) -> None: ...


class TaskSandboxRuntime(SandboxRuntime, Protocol):
    """What a code task's sandbox needs of a tier on top of :class:`SandboxRuntime` (027 T209).
    Deliberately not ``runtime_checkable``: a runtime is still a :class:`SandboxRuntime` to an
    ``isinstance`` whether or not a task can live in it."""

    def put_tree(self, sandbox: Sandbox, tree: IO[bytes] | bytes, path: str) -> None:
        """Unpacks a tar of a task's tree at ``path`` in the sandbox, as the sandbox's own user.
        What was there is the caller's to clear."""
        ...

    def get_tree(self, sandbox: Sandbox, path: str) -> bytes:
        """A tar of what is at ``path`` in the sandbox."""
        ...

    def how_made(self, sandbox_id: str) -> str:
        """``created``, ``attached`` or ``re-created``: what the last ``ensure`` of this sandbox
        did, as far as the runtime knows; empty when it does not say."""
        ...

    async def spawn(
        self,
        sandbox: Sandbox,
        command: Sequence[str],
        *,
        timeout_s: float | None = None,
        workdir: str | None = None,
    ) -> asyncio.subprocess.Process:
        """Starts a command in the sandbox and hands back the engine's client as an asyncio
        process, for a caller that reads a command's streams while it runs. The command is
        bounded inside by ``timeout_s``; ending the client does not end the command, ``stop``
        does."""
        ...


# ---- The egress of the sandboxes (027 T208, FR-PLT-023, FR-PLT-024) -----------------------------
#
# Every OS-level tier's sandbox sits on an engine network marked internal, whose only other member
# is a proxy, and reaches the outside only through it: by destination name, over TLS to 443. An
# evaluation sandbox has no network at all (``SandboxSpec.egress=False``). What a deployment says
# is read by :mod:`sdlc.sandbox.policy`; a bare runtime has none.

SANDBOX_EGRESS_ENV = "KROKER_SANDBOX_EGRESS"
"""``allowlist`` (unset) or ``none``: whether the worker's sandboxes reach the network at all."""
SANDBOX_NETWORK_ENV = "KROKER_SANDBOX_EGRESS_NETWORK"
"""The engine network the sandboxes and the proxy share, as a worker is told it. The engine
names a network after the compose project that makes it, ``<project>_kroker-sandbox``; a
worker told another name refuses every sandbox, its proxy up and healthy (027 T208, the
review's round 2)."""
EGRESS_PROXY_PORT = 3128
PROXY_VARIABLES = ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy")
NO_PROXY_VARIABLES = ("NO_PROXY", "no_proxy")
NO_PROXY = "localhost,127.0.0.1"


@dataclass(frozen=True)
class Egress:
    """How a sandbox may reach the outside: through the proxy on its network, or not at all."""

    network: str
    """The engine network the sandbox is made on; ``none`` for no network at all."""
    address: str = ""
    """The proxy's address on that network: a sandbox resolves no name, so it is given one."""

    @property
    def enabled(self) -> bool:
        return self.network != "none"

    @property
    def proxy(self) -> str:
        host = f"[{self.address}]" if ":" in self.address else self.address
        return f"http://{host}:{EGRESS_PROXY_PORT}"

    def variables(self) -> dict[str, str]:
        """The environment a sandbox is given for the proxy, both spellings; nothing with no
        egress."""
        if not self.enabled:
            return {}
        return {
            **dict.fromkeys(PROXY_VARIABLES, self.proxy),
            **dict.fromkeys(NO_PROXY_VARIABLES, NO_PROXY),
        }


NO_EGRESS = Egress(network="none")
"""A deployment's decision that its sandboxes have no network at all."""


def egress_refusal(network: str, trouble: str) -> str:
    """What a tier and the doctor both say when the egress is not there: one sentence, written
    once (the review of round 1 found it twice, and without the env file the compose reads)."""
    return (
        f"{trouble}. Every sandbox of a tier with egress sits on the engine network {network}, "
        "whose only other member is the egress proxy (FR-PLT-023). A worker is told the network's "
        f"name by {SANDBOX_NETWORK_ENV}, and the engine names a network after its compose project. "
        "Start the proxy, which makes "
        "the network (`docker compose --env-file .env.prod -f docker-compose.prod.yml up -d "
        f"sandbox-egress`), or set {SANDBOX_EGRESS_ENV}=none for sandboxes with no network at all"
    )
