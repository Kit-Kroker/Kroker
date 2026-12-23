"""The ``container`` tier (FR-PLT-022, FR-PLT-023; ADR-29; concept §14.5): the Community default.

How the tier is delivered on a host, and never silently otherwise:

- **gVisor**: the engine offers a runtime named ``runsc``, and every sandbox asks for it. A
-   user-space kernel; no KVM. Where the engine is not rootless the sandbox says so, since
-   ADR-29 names the delivery "rootless with gVisor".
- **rootless + seccomp**: the engine runs rootless (user namespaces) and the sandbox carries the
-   syscall filter, which ``SDLC_SECCOMP_PROFILE`` names (the worker image sets it; unset is the
-   checkout's copy beside the package).
- **neither**: :class:`SandboxUnavailable`, naming both ways out. A plain container is not this
-   tier.

Either way a sandbox is a container that is read-only at the root, has no capabilities, may gain
none, runs as one unprivileged user, is bounded on CPU, memory, processes and disk, and has no
network until the egress allowlist exists (027 T208). Its one writable place is ``/tmp``, a
sized tmpfs: the task's disk limit, and nothing else can be written to. The task's environment
is handed to each command by a private file, never written into the container's configuration
and never placed on a command line.

A sandbox is trusted only as far as it is what its spec asks for: before attaching to a running
container of the sandbox's name, the runtime reads what the engine says about it and compares it
with the words it would use to make it. Anything else is removed and made again. How the tier
was delivered is read from the sandbox, not from what the engine offers today.

The engine is whatever CLI answers to the engine's name: Docker's, or Podman's, which takes the
same words and whose ``info`` has another shape. The tier is driven through that CLI and nothing
else, so nothing here needs a container library."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, ClassVar, TextIO

from sdlc.sandbox.runtime import (
    MAX_OUTPUT_BYTES,
    ExecResult,
    Head,
    Sandbox,
    SandboxError,
    SandboxSpec,
    SandboxSpecError,
    SandboxTier,
    SandboxTimeout,
    SandboxUnavailable,
    check_timeout,
    pipe,
    validate_id,
)

ROOT = Path(__file__).resolve().parents[3]
SECCOMP_PROFILE = ROOT / "deploy" / "sandbox" / "seccomp.json"
"""The checkout's copy of the fallback's syscall filter. An installed package is not under the
checkout, which is why the worker image names the file by :data:`SECCOMP_PROFILE_ENV`."""
SECCOMP_PROFILE_ENV = "SDLC_SECCOMP_PROFILE"
"""Where the fallback's syscall filter is; the worker image sets it to
``/app/deploy/sandbox/seccomp.json``."""

GVISOR_RUNTIME = "runsc"
ROOTLESS_MARK = "name=rootless"
ROOTFUL = " on a rootful engine"
NAME_PREFIX = "kroker-sandbox-"
SANDBOX_USER = "65532:65532"
SCRATCH = "/tmp"
WORKSPACE = "/tmp/workspace"
HOME = "/tmp/home"
TMPDIR = "/tmp"
PIDS_FLOOR = 128
KEEPER_DIRS = '"$HOME" /tmp/workspace'
KEEPER = "mkdir -p " + KEEPER_DIRS + " && chmod 700 " + KEEPER_DIRS + "; sleep infinity & wait"
_ABSENT = ("no such object", "no such container", "not found")
_DEAD = ("waiting on pid",)
_CONFLICT = "already in use"
_READY_TIMEOUT_S = 30.0

Run = Callable[[Sequence[str], float | None], subprocess.CompletedProcess[str]]
"""One call of the engine's CLI: the argv and the seconds it may take; what the CLI answered. The
engine CLI's own answer carries ``dropped`` (what was not kept of its output) when it was
bounded."""


class Containment(StrEnum):
    """How a host delivers the tier, as a sandbox reports it."""

    GVISOR = "gVisor (runsc)"
    ROOTLESS_SECCOMP = "rootless + seccomp"


class EngineError(SandboxError):
    """The engine's CLI failed. ``stderr`` is what it said."""

    def __init__(self, message: str, *, returncode: int, stderr: str = "") -> None:
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


@dataclass(frozen=True, slots=True)
class EngineInfo:
    """What the engine offers: the names of its runtimes, and whether it runs rootless."""

    runtimes: frozenset[str]
    rootless: bool

    @classmethod
    def of(cls, payload: Mapping[str, Any]) -> EngineInfo:
        """Read from either shape of ``info``: Docker's (``Runtimes``, ``SecurityOptions``) and
        Podman's (``host.runtimes``, ``host.security.rootless``)."""
        host = payload.get("host")
        host = host if isinstance(host, Mapping) else {}
        security = host.get("security")
        security = security if isinstance(security, Mapping) else {}
        runtimes = payload.get("Runtimes") or host.get("runtimes") or {}
        options = payload.get("SecurityOptions") or []
        rootless = security.get("rootless") is True or any(
            ROOTLESS_MARK in str(option) for option in options
        )
        return cls(frozenset(runtimes), rootless)


def seccomp_profile(environ: Mapping[str, str] | None = None) -> Path:
    """The fallback's syscall filter: the one the environment names, else the checkout's copy."""
    env = os.environ if environ is None else environ
    named = env.get(SECCOMP_PROFILE_ENV, "").strip()
    return Path(named) if named else SECCOMP_PROFILE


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


def _failed(verb: str, done: subprocess.CompletedProcess[str]) -> EngineError:
    said = (done.stderr or done.stdout or "").strip()
    return EngineError(
        f"{verb} failed with exit {done.returncode}: {said}",
        returncode=done.returncode,
        stderr=said,
    )


def _said(words: str, marks: tuple[str, ...]) -> bool:
    lowered = words.lower()
    return any(mark in lowered for mark in marks)


def _is_absent(said: str) -> bool:
    """Whether an engine's refusal means that there is no such container (Docker's and Podman's
    words)."""
    return _said(said, _ABSENT)


def _is_dead(said: str) -> bool:
    """Whether a failed ``exec`` says the sandbox's own process ended (gVisor's words for it)."""
    return _said(said, _DEAD)


def engine_info(engine: str, run: Run | None = None) -> EngineInfo:
    """What the engine offers, read once."""
    done = (run or cli_run)([engine, "info", "--format", "{{json .}}"], 60)
    if done.returncode != 0:
        raise _failed(f"{engine} info", done)
    try:
        return EngineInfo.of(json.loads(done.stdout))
    except ValueError:
        raise _failed(f"{engine} info", done) from None


def containment_of(info: EngineInfo, seccomp: Path) -> Containment:
    """How this engine delivers the tier, or the refusal that names what it lacks."""
    if GVISOR_RUNTIME in info.runtimes:
        return Containment.GVISOR
    if info.rootless:
        if not seccomp.is_file():
            raise SandboxUnavailable(
                f"the container tier's fallback needs the syscall filter at {seccomp} "
                f"({SECCOMP_PROFILE_ENV}), and it is not there: restore "
                "deploy/sandbox/seccomp.json (the worker image copies it)"
            )
        return Containment.ROOTLESS_SECCOMP
    raise SandboxUnavailable(
        "this engine offers neither gVisor (a runtime named runsc) nor a rootless daemon, and the "
        "container tier is one of the two (FR-PLT-022). Install gVisor and register it with the "
        "engine (`docker run --runtime runsc hello-world` must work), or run the engine rootless "
        "(rootless Docker or Podman). Outside prod, KROKER_SANDBOX_TIER=process takes the "
        "development tier"
    )


def create_argv(
    engine: str, name: str, spec: SandboxSpec, containment: Containment, seccomp: Path
) -> list[str]:
    """The words that create one sandbox: every hardening flag, the four limits, then the keeper.

    No working directory is named: the engine would make it as root inside the writable mount, and
    the sandbox user could not write to it. The keeper makes the workspace as that user. A ``--``
    stands before the image, so nothing after the flags can be read as one.
    """
    limits = spec.limits
    argv = [engine, "create", "--name", name]
    if containment is Containment.GVISOR:
        argv += ["--runtime", GVISOR_RUNTIME]
    else:
        argv += ["--security-opt", f"seccomp={seccomp}"]
    argv += [
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        SANDBOX_USER,
        "--network",
        "none",
        "--pids-limit",
        str(limits.pids),
        "--memory",
        f"{limits.memory_mb}m",
        "--memory-swap",
        f"{limits.memory_mb}m",
        "--cpus",
        f"{limits.cpus:g}",
        "--tmpfs",
        f"{SCRATCH}:rw,nosuid,nodev,size={limits.disk_mb}m,mode=1777",
        "--env",
        f"HOME={HOME}",
        "--env",
        f"TMPDIR={TMPDIR}",
        "--label",
        f"kroker.sandbox={spec.sandbox_id}",
        "--label",
        "kroker.tier=container",
        "--label",
        f"kroker.containment={containment.value}",
        "--",
        spec.image,
        "sh",
        "-c",
        KEEPER,
    ]
    return argv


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


@contextmanager
def _env_file(env: Mapping[str, str]) -> Iterator[Path]:
    """The task's environment in a private file, for the length of one command."""
    handle: TextIO = tempfile.NamedTemporaryFile(  # type: ignore[assignment]
        "w", encoding="utf-8", prefix="kroker-sandbox-env-", delete=False
    )
    path = Path(handle.name)
    try:
        handle.write("".join(f"{name}={value}\n" for name, value in sorted(env.items())))
        handle.close()
        yield path
    finally:
        path.unlink(missing_ok=True)


def _milliseconds(started: float) -> int:
    return round((time.monotonic() - started) * 1000)


def _same_filter(said: str, seccomp: Path) -> bool:
    """Whether a container's ``seccomp=`` option is this file (the engine keeps the words it was
    given)."""
    try:
        return json.loads(said) == json.loads(seccomp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False


Record = dict[str, Any]


def _same_record(container: Record, reference: Record) -> bool:
    """Whether the engine recorded two containers as made by the same words: all of ``HostConfig``,
    and ``Config`` but for the hostname (the container's own id) and the order of the environment.

    One field of ``HostConfig`` changes when a container starts: ``OomKillDisable`` reads ``False``
    before and ``None`` after (027 T205, measured); both say the OOM killer is left on, so they are
    read as one value.
    """
    hosts = []
    for record in (container, reference):
        host = dict(record.get("HostConfig") or {})
        host["OomKillDisable"] = bool(host.get("OomKillDisable"))
        hosts.append(host)
    if hosts[0] != hosts[1]:
        return False
    here, there = dict(container.get("Config") or {}), dict(reference.get("Config") or {})
    for config in (here, there):
        config["Env"] = sorted(config.get("Env") or [])
        config.pop("Hostname", None)
    return here == there


class ContainerRuntime:
    """The ``container`` tier, through an engine's CLI. Each sandbox is one named container."""

    tier: ClassVar[SandboxTier] = SandboxTier.CONTAINER

    def __init__(
        self,
        engine: str = "docker",
        seccomp: Path | None = None,
        run: Run | None = None,
    ) -> None:
        self._engine = engine
        self._seccomp = seccomp_profile() if seccomp is None else seccomp
        self._run: Run = run or cli_run
        self._specs: dict[str, SandboxSpec] = {}

    def _name(self, sandbox_id: str) -> str:
        return NAME_PREFIX + sandbox_id

    def _ask(
        self, argv: Sequence[str], timeout: float, verb: str
    ) -> subprocess.CompletedProcess[str]:
        """One call that must succeed; anything else is the engine's failure, raised with its
        words."""
        done = self._run(argv, timeout)
        if done.returncode != 0:
            raise _failed(verb, done)
        return done

    def available(self) -> None:
        containment_of(engine_info(self._engine, self._run), self._seccomp)

    def _state(self, name: str) -> tuple[str | None, Record | None]:
        """``running``, ``stopped`` or None, and the engine's record of the container when there is
        one."""
        try:
            done = self._ask([self._engine, "container", "inspect", name], 60, f"inspect {name}")
        except EngineError as error:
            if error.returncode == 1 and _is_absent(error.stderr):
                return None, None
            raise
        try:
            record: Record = json.loads(done.stdout)[0]
            state = record["State"]
            running = bool(state["Running"]) if isinstance(state, dict) else None
        except (ValueError, IndexError, KeyError, TypeError):
            raise _failed(f"inspect {name}: not the engine's record of a container", done) from None
        if running is None:
            raise _failed(f"inspect {name}: not the engine's record of a container", done)
        return ("running" if running else "stopped"), record

    def _matches(self, record: Record | None, spec: SandboxSpec, containment: Containment) -> bool:
        """Whether a container is the sandbox these words would make.

        The engine's record of it must equal the engine's record of a container made by these very
        words: made now under another name, never started, removed again. Reading the record field
        by field lagged behind the words (027 T205: a sandbox without no-new-privileges, with swap,
        even with the host's root mounted into it, was taken for the tier). The whole record does
        not: whatever the words come to ask for is compared.
        """
        if not isinstance(record, dict):
            return False
        config = record.get("Config") or {}
        labels = config.get("Labels") or {}
        wanted = {
            "kroker.sandbox": spec.sandbox_id,
            "kroker.tier": "container",
            "kroker.containment": containment.value,
        }
        if config.get("Image") != spec.image or any(
            labels.get(key) != value for key, value in wanted.items()
        ):
            return False  # most strangers stop here, before a reference is made
        reference = self._reference(spec, containment)
        return reference is not None and _same_record(record, reference)

    def _reference(self, spec: SandboxSpec, containment: Containment) -> Record | None:
        """The engine's record of a container made by these words, under another name. A leftover
        of an earlier attempt goes first; this one is removed on every path."""
        name = self._name(spec.sandbox_id) + "-reference"
        self._remove(name)
        try:
            self._ask(
                create_argv(self._engine, name, spec, containment, self._seccomp),
                180,
                f"create {name}",
            )
            done = self._ask([self._engine, "container", "inspect", name], 60, f"inspect {name}")
        except EngineError:
            return None
        finally:
            self._remove(name)
        try:
            reference: Record = json.loads(done.stdout)[0]
        except (ValueError, IndexError, KeyError, TypeError):
            return None
        return reference

    def _wait_until_ready(self, name: str) -> None:
        """The keeper makes the workspace a moment after the container starts."""
        deadline = time.monotonic() + _READY_TIMEOUT_S
        while True:
            done = self._run([self._engine, "exec", name, "test", "-d", WORKSPACE], 30)
            if done.returncode == 0:
                return
            if time.monotonic() >= deadline:
                said = (done.stderr or done.stdout or "").strip()
                raise SandboxError(
                    f"the sandbox {name!r} did not make its workspace within "
                    f"{_READY_TIMEOUT_S:g} s; the engine said: {said or 'nothing'}"
                )
            time.sleep(0.05)

    def _remove(self, name: str) -> None:
        try:
            self._ask([self._engine, "rm", "--force", name], 120, f"rm {name}")
        except EngineError as error:
            if not (error.returncode == 1 and _is_absent(error.stderr)):
                raise

    def _create(
        self, name: str, spec: SandboxSpec, containment: Containment, *, again: bool
    ) -> bool:
        """Make the container. False when the name was taken meanwhile, once; a second time is
        raised."""
        done = self._run(create_argv(self._engine, name, spec, containment, self._seccomp), 180)
        if done.returncode == 0:
            return True
        if not again and _said(done.stderr or "", (_CONFLICT,)):
            return False
        raise _failed(f"create {name}", done)

    def ensure(self, spec: SandboxSpec) -> Sandbox:
        spec.validate()
        if spec.limits.pids < PIDS_FLOOR:
            raise SandboxSpecError(
                f"limits.pids = {spec.limits.pids}: a gVisor sandbox keeps a share of the limit "
                "for its own threads. Measured 2026-12-23 (gVisor release-20261222): a limit of 16 "
                f"ends the sandbox before its container starts, and {PIDS_FLOOR} leaves it 48 "
                f"processes. The container tier takes {PIDS_FLOOR} at least"
            )
        if spec.limits.disk_mb >= spec.limits.memory_mb:
            raise SandboxSpecError(
                f"limits.disk_mb = {spec.limits.disk_mb}: the writable mount is memory, shared "
                f"with the task's heap under limits.memory_mb = {spec.limits.memory_mb}; a disk "
                "or above it cannot be reached without the sandbox being killed for memory"
            )
        info = engine_info(self._engine, self._run)
        containment = containment_of(info, self._seccomp)
        name = self._name(spec.sandbox_id)
        state, record = self._state(name)
        if state is not None and not (
            state == "running" and self._matches(record, spec, containment)
        ):
            # Not running, or not what this spec asks for: a plain container of that name, a sandbox
            # made before the engine offered gVisor, one with other limits. It holds nothing worth
            # keeping (the writable place was memory), so it is made again, never restarted.
            self._remove(name)
            state = None
        if state is None:
            if self._create(name, spec, containment, again=False):
                self._ask([self._engine, "start", name], 180, f"start {name}")
            else:
                # Taken between the look and the make, by another worker or by anything else.
                state, record = self._state(name)
                if not (state == "running" and self._matches(record, spec, containment)):
                    self._remove(name)
                    self._create(name, spec, containment, again=True)
                    self._ask([self._engine, "start", name], 180, f"start {name}")
        self._wait_until_ready(name)
        self._specs[spec.sandbox_id] = spec
        how = containment.value + ("" if info.rootless else ROOTFUL)
        return Sandbox(spec.sandbox_id, self.tier, how)

    def _gone(self, spec: SandboxSpec, name: str, record: Record | None) -> SandboxError:
        """Why a sandbox is no longer running, from the engine's record of it."""
        del self._specs[spec.sandbox_id]
        state = (record or {}).get("State")
        state = state if isinstance(state, dict) else {}
        if state.get("OOMKilled"):
            return SandboxError(
                f"the sandbox {spec.sandbox_id!r} is no longer running: the engine killed it for "
                f"exceeding its memory limit (memory_mb={spec.limits.memory_mb}); the task's files "
                f"under {SCRATCH} count against it. ensure() makes it again"
            )
        return SandboxError(
            f"the sandbox {spec.sandbox_id!r} is no longer running"
            + (f": its keeper ended with exit {state.get('ExitCode')}" if state else "")
            + ". ensure() makes it again"
        )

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
        name = self._name(spec.sandbox_id)
        started = time.monotonic()
        with _env_file(spec.env) as env_file:
            argv = exec_argv(
                self._engine,
                name,
                command,
                env_file=env_file,
                workdir=workdir or WORKSPACE,
                timeout_s=timeout_s,
            )
            done = self._run(argv, None if timeout_s is None else timeout_s + 30)
        if done.returncode != 0:
            # Whether the sandbox itself ended is the engine's to say, not the words of one failure
            # ("is not running" is also what a stopped daemon is called).
            state, record = self._state(name)
            if state != "running" or _is_dead(done.stderr or ""):
                raise self._gone(spec, name, record)
        if timeout_s is not None and done.returncode in (124, 137):
            # 124 is `timeout`'s word; 137 is a command that survived TERM and was killed.
            raise SandboxTimeout(
                f"{command[0]} in sandbox {spec.sandbox_id!r} ran past {timeout_s:g} s "
                "and was ended inside the sandbox"
            )
        if done.returncode == 125:
            raise _failed(f"exec in {name}", done)
        return ExecResult(
            done.returncode,
            done.stdout,
            done.stderr,
            _milliseconds(started),
            getattr(done, "dropped", 0),
        )

    def stop(self, sandbox: Sandbox) -> None:
        validate_id(sandbox.sandbox_id)
        self._specs.pop(sandbox.sandbox_id, None)
        self._remove(self._name(sandbox.sandbox_id))
