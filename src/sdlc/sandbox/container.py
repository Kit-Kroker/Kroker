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
none, runs as one unprivileged user, is bounded on CPU, memory, processes and disk, and reaches the
network only through the egress proxy's allowlist (027 T208: ``egress`` below), or not at
all. Its one writable place is ``/tmp``, a sized tmpfs: the task's disk limit, and nothing
else can be written to. The task's environment
is handed to each command by a private file, never written into the container's configuration
and never placed on a command line.

A sandbox is trusted only as far as it is what its spec asks for: before attaching to a running
container of the sandbox's name, the runtime reads what the engine says about it and compares it
with the words it would use to make it. Anything else is removed and made again. How the tier
was delivered is read from the sandbox, not from what the engine offers today.

The engine is whatever CLI answers to the engine's name: Docker's, or Podman's, which takes the
same words and whose ``info`` has another shape. The tier is driven through that CLI and nothing
else, so nothing here needs a container library.

The two strong tiers are this tier under another runtime (027 T207): ``container-nested`` asks the
engine for Sysbox (:mod:`sdlc.sandbox.nested`) and ``microvm`` for Kata
(:mod:`sdlc.sandbox.microvm`). Each is chosen only where the engine offers its runtime, and a
missing one is a named refusal. They share everything here: the words for the limits, the attach
rule, the life of a command. What they change is the runtime they ask for, and for Sysbox what is
left to it (root and capabilities inside its user namespace)."""

from __future__ import annotations

import ipaddress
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
    Egress,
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
    egress_refusal,
    milliseconds_since,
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
ROOT_USER = "0:0"
"""What a Sysbox sandbox is started as: the inner Docker needs root inside (027 T207)."""
SCRATCH = "/tmp"
WORKSPACE = "/tmp/workspace"
HOME = "/tmp/home"
TMPDIR = "/tmp"
PIDS_FLOOR = 128
RUN = "/run"
RUN_TMPFS_MB = 16
"""The size of ``/run`` in a Sysbox sandbox, where the inner Docker keeps its socket. Memory, like
``/tmp``, and counted with it."""

SYSBOX_RUNTIME = "sysbox-runc"
"""What the engine calls Sysbox once it is installed: its installer registers the name."""

KATA_RUNTIME = "kata-runtime"
"""What the engine calls Kata under its classic registration."""
KATA_PREFIX = "kata-"
"""Kata's other registrations name their hypervisor: ``kata-qemu``, ``kata-clh``."""
KATA_SHIM_RUNTIME = "io.containerd.kata.v2"
"""Kata as a containerd shim of the second kind. The engine starts it without listing it: on
Docker 29 with the containerd image store ``info`` names only ``runc``, ``runsc`` and
``io.containerd.runc.v2``, and a sandbox under this name starts (027 T207 measured)."""

KATA_SHIM_BINARY = "containerd-shim-kata-v2"
"""The binary containerd starts for :data:`KATA_SHIM_RUNTIME`. Its being on the path is what says
a host has Kata where the engine's list does not."""

MISSING_RUNTIME_SAID = (
    "unknown or invalid runtime name",
    "binary not installed",
    "failed to start shim",
    "failed to resolve runtime path",
)
"""How the engine words a runtime it has not: at ``create`` for a registered name, at ``start``
for a shim's, whose container it creates first (027 T207 measured)."""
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
    SYSBOX = "Sysbox"
    KATA = "Kata"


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


@dataclass(frozen=True)
class NetworkState:
    """What the engine says of a network (027 T208): whether it is internal, its subnets, and the
    addresses its running containers hold."""

    internal: bool
    subnets: tuple[str, ...]
    addresses: frozenset[str]

    @classmethod
    def of(cls, payload: Any) -> NetworkState:
        """Read from ``network inspect``: a list with one record, or the record itself."""
        if isinstance(payload, list):
            payload = payload[0] if payload else {}
        if not isinstance(payload, dict):
            return cls(False, (), frozenset())
        ipam = payload.get("IPAM") or {}
        config = ipam.get("Config") if isinstance(ipam, dict) else None
        subnets = tuple(
            str(entry.get("Subnet"))
            for entry in (config or [])
            if isinstance(entry, dict) and entry.get("Subnet")
        )
        containers = payload.get("Containers") or {}
        addresses = frozenset(
            str(record.get("IPv4Address", "")).partition("/")[0]
            for record in containers.values()
            if isinstance(record, dict) and record.get("IPv4Address")
        )
        return cls(payload.get("Internal") is True, subnets, addresses)


def network_state(
    network: str, run: Run | None = None, engine: str = "docker"
) -> NetworkState | None:
    """The engine's record of a network, or None where there is none of that name."""
    done = (run or cli_run)([engine, "network", "inspect", network], 60)
    if done.returncode != 0:
        return None
    try:
        return NetworkState.of(json.loads(done.stdout))
    except ValueError:
        return None


STACK_NETWORK_LABEL = "com.docker.compose.network=kroker-sandbox"
"""The label the compose gives the sandboxes' network under every project: the engine names
the network after the project, the label after the compose's own key for it."""


def stack_networks(run: Run | None = None, engine: str = "docker") -> tuple[str, ...]:
    """The networks compose stacks made for their sandboxes, by name. Where the one a worker was
    told of is not among them, the refusal names these: a worker told another name than the
    engine gave refuses every sandbox while the proxy is up (027 T208, the review's round 2)."""
    done = (run or cli_run)(
        [
            engine,
            "network",
            "ls",
            "--filter",
            f"label={STACK_NETWORK_LABEL}",
            "--format",
            "{{.Name}}",
        ],
        60,
    )
    return tuple(done.stdout.split()) if done.returncode == 0 else ()


def egress_trouble(egress: Egress, run: Run | None = None, engine: str = "docker") -> str | None:
    """Why the egress cannot be used on this engine, or None when it can. Three things are read of
    the engine's record and not its name (027 T208, the review's round 1): a network of the right
    name that is not internal let a sandbox straight out; a stopped proxy was reported there; a
    sandbox made meanwhile took the proxy's own address."""
    state = network_state(egress.network, run, engine)
    if state is None:
        made = stack_networks(run, engine)
        if made:
            # three names and a count are enough to act on; a host of test stacks runs on
            named = " and ".join(made)
            who = "a compose stack made"
            if len(made) > 3:
                named = f"{', '.join(made[:2])} and {made[2]}, and {len(made) - 3} more"
                who = "compose stacks made"
            elif len(made) > 1:
                who = "compose stacks made"
            return (
                f"this engine has no network named {egress.network}; the engine has {named}, "
                f"which {who} (the engine names a network after its compose project)"
            )
        return f"this engine has no network named {egress.network}"
    if not state.internal:
        return (
            f"the network {egress.network} is not internal: a sandbox on it would have a way out "
            "that is not the proxy"
        )
    address = ipaddress.ip_address(egress.address)
    inside = False
    for subnet in state.subnets:
        try:
            network_of = ipaddress.ip_network(subnet, strict=False)
        except ValueError:
            continue
        if network_of.version == address.version and address in network_of:
            inside = True
    if not inside:
        said = ", ".join(state.subnets) or "no subnet"
        return (
            f"the proxy's address {egress.address} is not in the subnet of {egress.network} "
            f"({said})"
        )
    if egress.address not in state.addresses:
        return (
            f"no running container holds the proxy's address {egress.address} on "
            f"{egress.network}: the egress proxy is not running"
        )
    return None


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
    engine: str,
    name: str,
    spec: SandboxSpec,
    containment: Containment,
    seccomp: Path,
    *,
    runtime: str = "",
    tier: SandboxTier = SandboxTier.CONTAINER,
    egress: Egress | None = None,
) -> list[str]:
    """The words that create one sandbox: the runtime, every hardening flag, the four limits,
    then the keeper.

    No working directory is named: the engine would make it as root inside the writable mount, and
    the sandbox user could not write to it. The keeper makes the workspace as that user. A ``--``
    stands before the image, so nothing after the flags can be read as one.

    Kata takes every word the gVisor delivery takes, and only the runtime differs (measured: the
    hardening holds inside the microVM). Sysbox takes the read-only root, ``no-new-privileges``, the
    network, the limits and ``/tmp``, and a second writable mount at ``/run`` for the inner Docker's
    socket. Capabilities it leaves to Sysbox, which gives a sandbox started as root every capability
    inside its user namespace and none on the host, and one started as another user none at all: so
    the sandbox is root inside, whoever the image names as its user, and no ``--cap-drop`` is sent
    (Sysbox does not honor it by default). A seccomp profile Sysbox does not take. ``runtime`` is
    the engine's name of the Kata runtime; with none it is the containerd shim's.

    The network is ``none`` unless ``egress`` says otherwise and the spec asks for it (027 T208,
    FR-PLT-023): then the sandbox is made on the internal network and given the proxy's variables,
    both spellings, by address. An evaluation sandbox keeps no network at all (FR-PLT-024).
    """
    network, proxy_variables = "none", []
    if egress is not None and egress.enabled and spec.egress:
        network = egress.network
        proxy_variables = [
            word
            for name_, value in egress.variables().items()
            for word in ("--env", f"{name_}={value}")
        ]
    limits = spec.limits
    argv = [engine, "create", "--name", name]
    if containment is Containment.GVISOR:
        argv += ["--runtime", GVISOR_RUNTIME]
    elif containment is Containment.KATA:
        argv += ["--runtime", runtime or KATA_SHIM_RUNTIME]
    elif containment is Containment.SYSBOX:
        argv += ["--runtime", SYSBOX_RUNTIME]
    else:
        argv += ["--security-opt", f"seccomp={seccomp}"]
    left_to_sysbox = containment is Containment.SYSBOX
    argv += ["--read-only"]
    if not left_to_sysbox:
        argv += ["--cap-drop", "ALL"]
    argv += ["--security-opt", "no-new-privileges"]
    argv += ["--user", ROOT_USER if left_to_sysbox else SANDBOX_USER]
    argv += [
        "--network",
        network,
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
    ]
    if left_to_sysbox:
        argv += ["--tmpfs", f"{RUN}:rw,nosuid,nodev,size={RUN_TMPFS_MB}m,mode=755"]
    argv += [
        "--env",
        f"HOME={HOME}",
        "--env",
        f"TMPDIR={TMPDIR}",
        *proxy_variables,
        "--label",
        f"kroker.sandbox={spec.sandbox_id}",
        "--label",
        f"kroker.tier={tier.value}",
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
    """The ``container`` tier, through an engine's CLI. Each sandbox is one named container.

    The strong tiers are this class under another runtime (:mod:`sdlc.sandbox.nested`,
    :mod:`sdlc.sandbox.microvm`): each overrides :meth:`delivery` and the hooks below it, and
    changes nothing else."""

    tier: ClassVar[SandboxTier] = SandboxTier.CONTAINER

    def __init__(
        self,
        engine: str = "docker",
        seccomp: Path | None = None,
        run: Run | None = None,
        egress: Egress | None = None,
    ) -> None:
        self._engine = engine
        self._seccomp = seccomp_profile() if seccomp is None else seccomp
        self._run: Run = run or cli_run
        self._egress = egress  # None: a runtime built directly asks for no network (027 T208)
        self._specs: dict[str, SandboxSpec] = {}

    @property
    def egress(self) -> Egress | None:
        """How a sandbox of this runtime may reach the outside (027 T208); None when it asks for
        no network. The policy's ``runtime_for`` reads the environment for the engine tiers."""
        return self._egress

    def delivery(self, info: EngineInfo) -> Containment:
        """How this engine delivers the tier, or the refusal (:class:`SandboxUnavailable`), from
        what the engine says of itself; nothing else is asked. The doctor asks a tier this too. A
        strong tier overrides it."""
        return containment_of(info, self._seccomp)

    def _isolation(self, containment: Containment, info: EngineInfo) -> str:
        """What a sandbox reports as its ``isolation``. A strong tier overrides it."""
        return containment.value + ("" if info.rootless else ROOTFUL)

    def _words(
        self, name: str, spec: SandboxSpec, containment: Containment, info: EngineInfo
    ) -> list[str]:
        """The words that make one sandbox of this tier, as this engine is now."""
        return create_argv(
            self._engine,
            name,
            spec,
            containment,
            self._seccomp,
            runtime=self._runtime_of(containment, info),
            tier=self.tier,
            egress=self._egress,
        )

    def _missing_runtime(self, error: EngineError) -> str | None:
        """Why the engine's failure is that it has not this tier's runtime, when it is. A
        strong tier overrides it."""
        del error
        return None

    def _writable_mb(self, spec: SandboxSpec) -> int:
        """How much memory the writable mounts of a sandbox take. A strong tier overrides it."""
        return spec.limits.disk_mb

    def _too_little_memory(self, spec: SandboxSpec) -> str | None:
        """Why a sandbox of this tier cannot come up with this little memory, or None where nothing
        was measured against it. A strong tier overrides it."""
        del spec
        return None

    def _runtime_of(self, containment: Containment, info: EngineInfo) -> str:
        """The engine's name of the runtime the words ask for, where the tier has a choice among
        the names the engine lists; empty where the delivery names it. Read from ``info`` at every
        call, so a runtime keeps nothing of one call for the next. A strong tier overrides it."""
        del containment, info
        return ""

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
        self.delivery(engine_info(self._engine, self._run))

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

    def _matches(
        self, record: Record | None, spec: SandboxSpec, containment: Containment, info: EngineInfo
    ) -> bool:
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
            "kroker.tier": self.tier.value,
            "kroker.containment": containment.value,
        }
        if config.get("Image") != spec.image or any(
            labels.get(key) != value for key, value in wanted.items()
        ):
            return False  # most strangers stop here, before a reference is made
        reference = self._reference(spec, containment, info)
        return reference is not None and _same_record(record, reference)

    def _reference(
        self, spec: SandboxSpec, containment: Containment, info: EngineInfo
    ) -> Record | None:
        """The engine's record of a container made by these words, under another name. A leftover
        of an earlier attempt goes first; this one is removed on every path."""
        name = self._name(spec.sandbox_id) + "-reference"
        self._remove(name)
        try:
            self._ask(
                self._words(name, spec, containment, info),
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
            # --volumes: an image that declares a VOLUME gets an anonymous volume on the host's
            # disk at every create, a place no limit bounds; it goes with the container (027 T207
            # measured it left behind). Named volumes are never made by these words, and are
            # never removed by that flag.
            self._ask([self._engine, "rm", "--force", "--volumes", name], 120, f"rm {name}")
        except EngineError as error:
            if not (error.returncode == 1 and _is_absent(error.stderr)):
                raise

    def _create(
        self,
        name: str,
        spec: SandboxSpec,
        containment: Containment,
        info: EngineInfo,
        *,
        again: bool,
    ) -> bool:
        """Make the container. False when the name was taken meanwhile, once; a second time is
        raised."""
        done = self._run(self._words(name, spec, containment, info), 180)
        if done.returncode == 0:
            return True
        if not again and _said(done.stderr or "", (_CONFLICT,)):
            return False
        raise _failed(f"create {name}", done)

    def _start(self, name: str, containment: Containment, info: EngineInfo) -> None:
        """Start the container this call made. One the engine cannot start goes before the failure
        is raised, whatever the engine's reason and even when the start runs past its time, so
        nothing of the attempt stays behind (027 T207 measured: a shim the engine has not, and a
        Kata VM that does not come up, each left a container in state ``created``). What is raised
        names the tier and its delivery, and says whether the container went; a start that timed out
        is raised as a timeout."""
        try:
            self._ask([self._engine, "start", name], 180, f"start {name}")
        except SandboxError as error:
            gone = "the container made for it is removed"
            left = False
            try:
                self._remove(name)
            except (
                SandboxError
            ) as removal:  # the engine's refusal or a timeout: the start's words stay
                gone = (
                    f"the container made for it could not be removed ({removal}); "
                    f"`{self._engine} rm --force --volumes {name}` removes it"
                )
                left = True
            said = (
                f"a sandbox of the {self.tier.value} tier, delivered as "
                f"{self._isolation(containment, info)}, could not be started on this engine; "
                f"{gone}. The engine said: {error}"
            )
            if isinstance(error, EngineError):
                raise NotStarted(
                    said, returncode=error.returncode, stderr=error.stderr, left=left
                ) from None
            if isinstance(error, SandboxTimeout):
                raise SandboxTimeout(said) from None
            raise SandboxError(said) from None

    def ensure(self, spec: SandboxSpec) -> Sandbox:
        try:
            return self._ensure(spec)
        except EngineError as error:
            missing = self._missing_runtime(error)
            if missing is None:
                raise
            if isinstance(error, NotStarted) and error.left:
                missing += (
                    " The container the engine made for it is still there; "
                    f"`{self._engine} rm --force --volumes {self._name(spec.sandbox_id)}` "
                    "removes it"
                )
            raise SandboxUnavailable(missing) from None

    def _ensure(self, spec: SandboxSpec) -> Sandbox:
        spec.validate()
        if spec.limits.pids < PIDS_FLOOR:
            raise SandboxSpecError(
                f"limits.pids = {spec.limits.pids}: a sandbox keeps a share of the limit for its "
                f"own processes. Every tier through an engine takes {PIDS_FLOOR} at least. "
                "Measured 2026-12-23 under gVisor (release-20261222): a limit of 16 ends the "
                f"sandbox before its container starts, and {PIDS_FLOOR} leaves it 48 processes; "
                "under Kata a limit of 16 started, so there the floor is a convention"
            )
        too_little = self._too_little_memory(spec)
        if too_little is not None:
            raise SandboxSpecError(too_little)
        writable = self._writable_mb(spec)
        if writable >= spec.limits.memory_mb:
            raise SandboxSpecError(
                f"limits.disk_mb = {spec.limits.disk_mb}: the writable mounts are memory, shared "
                f"with the task's heap under limits.memory_mb = {spec.limits.memory_mb} (they take "
                f"{writable} MiB); a disk or above it cannot be reached without the sandbox being "
                "killed for memory"
            )
        info = engine_info(self._engine, self._run)
        containment = self.delivery(info)
        if self._egress is not None and self._egress.enabled and spec.egress:
            trouble = egress_trouble(self._egress, self._run, self._engine)
            if trouble is not None:
                raise SandboxUnavailable(egress_refusal(self._egress.network, trouble))
        name = self._name(spec.sandbox_id)
        state, record = self._state(name)
        if state is not None and not (
            state == "running" and self._matches(record, spec, containment, info)
        ):
            # Not running, or not what this spec asks for: a plain container of that name, a sandbox
            # made before the engine offered gVisor, one with other limits. It holds nothing worth
            # keeping (the writable place was memory), so it is made again, never restarted.
            self._remove(name)
            state = None
        if state is None:
            if self._create(name, spec, containment, info, again=False):
                self._start(name, containment, info)
            else:
                # Taken between the look and the make, by another worker or by anything else.
                state, record = self._state(name)
                if not (state == "running" and self._matches(record, spec, containment, info)):
                    self._remove(name)
                    self._create(name, spec, containment, info, again=True)
                    self._start(name, containment, info)
        self._wait_until_ready(name)
        self._specs[spec.sandbox_id] = spec
        return Sandbox(spec.sandbox_id, self.tier, self._isolation(containment, info))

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
            milliseconds_since(started),
            getattr(done, "dropped", 0),
        )

    def stop(self, sandbox: Sandbox) -> None:
        validate_id(sandbox.sandbox_id)
        self._specs.pop(sandbox.sandbox_id, None)
        self._remove(self._name(sandbox.sandbox_id))
