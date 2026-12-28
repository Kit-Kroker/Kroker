"""The ``microvm`` tier (FR-PLT-022, "the Lab evaluators, and a hardened profile wherever hardware
virtualisation exists"; ADR-29; concept §14.5): a Kata Containers sandbox.

The tier is the container tier (:mod:`sdlc.sandbox.container`) under Kata: every word of its gVisor
delivery is sent, and only the runtime differs. It is chosen only where the host offers Kata;
anywhere else it is a named refusal, never the container tier in its place.

**How a host says it has Kata.** Two ways, and the engine's list shows only the first (measured):
the classic registration, a runtime named ``kata-runtime`` (or ``kata-<hypervisor>``) in the
engine's ``info``; and the containerd shim of the second kind, ``io.containerd.kata.v2``, which
Docker 22.06 and later start without listing it. The tier takes a listed name first
(``kata-runtime``
before the others, and among those the alphabetically first) and the shim's name otherwise, and
takes the shim for offered when its binary is on the path, which is where containerd looks for it.
That is a reading of the host, not a proof: the first sandbox is the proof, and an engine that then
finds no runtime says so in its own words (at ``create`` for a registered name, at ``start`` for a
shim's, whose container it has already created), which the tier turns into the refusal. A sandbox
the engine made but could not start goes too, whatever the engine's reason (a starved machine, no
KVM, a configuration Kata cannot use), and what is raised names the tier and the runtime. Kata does
not support Podman (its own list of limitations), so on any other engine the tier is a refusal.

**Measured** on Kata Containers 4.4.0 under Docker 29 (2026-12-23): inside the microVM the root is
read-only, the capabilities are none, the user is the sandbox's, nothing is reachable but the
egress proxy (027 T208), the scratch mount has its size, and the kernel is not the host's. A
sandbox takes about nine seconds to start, a VM of its own against the container tier's under one;
a command costs 74 ms; too much
memory ends the command and not the sandbox, as under ``runc`` and unlike gVisor. A VM of 64 MiB
comes up and one of 32 MiB never does: the engine waits ten seconds for an agent that cannot
answer, so the tier refuses below the smallest that booted, 64 MiB, by name; nothing
between was measured. Inside, ``memory.max`` is the limit,
``pids.max`` read 152 under a limit of 128 and ``nproc`` read 2 under ``--cpus 1``: what the engine
recorded is what the rows check, as in the container tier.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterable
from typing import ClassVar

from sdlc.sandbox.container import (
    KATA_PREFIX,
    KATA_RUNTIME,
    KATA_SHIM_BINARY,
    KATA_SHIM_RUNTIME,
    MISSING_RUNTIME_SAID,
    ContainerRuntime,
    Containment,
    EngineError,
    EngineInfo,
)
from sdlc.sandbox.runtime import SandboxSpec, SandboxTier, SandboxUnavailable

INSTALL = (
    f"Install Kata Containers and register it with the engine (`docker run "
    f"--runtime={KATA_RUNTIME} hello-world` must work)."
)
"""The way out of the refusal about the runtime, in one place."""

KATA_MEMORY_FLOOR_MB = 64
"""The least memory a Kata sandbox is known to come up with on the engine measured (027 T207): a VM
of 32 MiB never did, and the engine said so only after ten seconds."""


def kata_runtime(runtimes: Iterable[str]) -> str | None:
    """The engine's name of a Kata runtime it lists: ``kata-runtime`` first, then the first of the
    others in alphabetical order; None where it lists none."""
    offered = sorted(runtimes)
    if KATA_RUNTIME in offered:
        return KATA_RUNTIME
    return next((name for name in offered if name.startswith(KATA_PREFIX)), None)


def missing_kata(error: EngineError) -> str | None:
    """Why an engine's failure is that it has no Kata, when it is: its own words for a runtime it
    has not, with what they were."""
    said = error.stderr or ""
    if not any(word in said for word in MISSING_RUNTIME_SAID):
        return None
    return (
        "this engine found no Kata runtime: the microvm tier is Kata and nothing else. "
        f"{INSTALL[:-1]}, or put the containerd shim {KATA_SHIM_BINARY} on the engine's path. "
        f"The engine said: {said.strip()}"
    )


class MicrovmRuntime(ContainerRuntime):
    """The ``microvm`` tier: each sandbox is one Kata container, a microVM of its own."""

    tier: ClassVar[SandboxTier] = SandboxTier.MICROVM

    def delivery(self, info: EngineInfo) -> Containment:
        if self._engine != "docker":
            raise SandboxUnavailable(
                f"the microvm tier asks the docker engine for Kata, and this runtime was given "
                f"{self._engine!r}: Kata Containers does not support Podman or another engine, by "
                "its own list of limitations. Give this worker the docker engine where Kata is "
                "installed, or another tier (KROKER_SANDBOX_TIER)"
            )
        if kata_runtime(info.runtimes) is None and shutil.which(KATA_SHIM_BINARY) is None:
            raise SandboxUnavailable(
                "this host offers no Kata: the engine lists no runtime named kata-runtime or "
                f"kata-<hypervisor>, and the containerd shim of {KATA_SHIM_RUNTIME} "
                f"({KATA_SHIM_BINARY}) is not on the path of this process, which is the engine "
                "host's only where the worker runs there. The microvm tier is Kata and nothing "
                f"else. {INSTALL} Until then the container tier is what this host can give a "
                "code task"
            )
        return Containment.KATA

    def _runtime_of(self, containment: Containment, info: EngineInfo) -> str:
        return kata_runtime(info.runtimes) or KATA_SHIM_RUNTIME

    def _isolation(self, containment: Containment, info: EngineInfo) -> str:
        return f"Kata ({self._runtime_of(containment, info)})"

    def _missing_runtime(self, error: EngineError) -> str | None:
        return missing_kata(error)

    def _too_little_memory(self, spec: SandboxSpec) -> str | None:
        if spec.limits.memory_mb >= KATA_MEMORY_FLOOR_MB:
            return None
        return (
            f"limits.memory_mb = {spec.limits.memory_mb}: a sandbox of the microvm tier does not "
            f"come up below {KATA_MEMORY_FLOOR_MB} MiB. Measured 2026-12-23 (Kata Containers "
            f"4.4.0): a VM of 32 MiB never did, the engine saying so after 10.6 s, its agent not "
            f"having answered within Kata's 10 s, and one of {KATA_MEMORY_FLOOR_MB} MiB did, in "
            "9.5 s; nothing between was measured, so the floor is the smallest that booted"
        )
