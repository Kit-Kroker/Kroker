"""Sandboxes for code tasks (ADR-29, FR-PLT-022): one protocol, and the tiers behind it.

An activity asks for a tier and a runtime decides how (:mod:`sdlc.sandbox.runtime`). Built here
(027 T205): the ``container`` tier, gVisor where the engine offers it and rootless with a syscall
filter where it does not (:mod:`sdlc.sandbox.container`), and the ``process`` tier for development
and tests (:mod:`sdlc.sandbox.process`); (027 T206) the ``script`` tier, agent-written Python in
Monty (:mod:`sdlc.sandbox.script`); (027 T207) the strong two, the ``container-nested`` tier
under Sysbox (:mod:`sdlc.sandbox.nested`) and the ``microvm`` tier under Kata
(:mod:`sdlc.sandbox.microvm`). :mod:`sdlc.sandbox.policy` says which tier a worker may
use, and refuses ``process`` under ``prod`` at boot, and carries the egress of the sandboxes
(027 T208). Since 027 T209 a code task has a sandbox of its own from it
(:mod:`sdlc.sandbox.task`, :mod:`sdlc.sandbox.activities`; a worker holds one runtime,
:func:`worker_runtime`)."""

from sdlc.sandbox.container import ContainerRuntime
from sdlc.sandbox.microvm import MicrovmRuntime
from sdlc.sandbox.nested import NestedRuntime
from sdlc.sandbox.policy import (
    SANDBOX_IMAGE_ENV,
    SANDBOX_TIER_ENV,
    SandboxPolicyError,
    check_sandbox_tier,
    configured_tier,
    runtime_for,
    sandbox_image,
    set_worker_runtime,
    worker_runtime,
)
from sdlc.sandbox.process import ProcessRuntime
from sdlc.sandbox.runtime import (
    ID_PATTERN,
    MAX_OUTPUT_BYTES,
    NO_ISOLATION,
    ExecResult,
    Sandbox,
    SandboxError,
    SandboxLimits,
    SandboxNotWired,
    SandboxRuntime,
    SandboxSpec,
    SandboxSpecError,
    SandboxTier,
    SandboxTimeout,
    SandboxUnavailable,
    sandbox_id_for,
)
from sdlc.sandbox.script import ScriptRuntime

__all__ = [
    "ID_PATTERN",
    "MAX_OUTPUT_BYTES",
    "NO_ISOLATION",
    "SANDBOX_IMAGE_ENV",
    "SANDBOX_TIER_ENV",
    "ContainerRuntime",
    "MicrovmRuntime",
    "NestedRuntime",
    "ExecResult",
    "ProcessRuntime",
    "Sandbox",
    "SandboxError",
    "SandboxLimits",
    "SandboxNotWired",
    "SandboxPolicyError",
    "SandboxRuntime",
    "SandboxSpec",
    "SandboxSpecError",
    "SandboxTier",
    "SandboxTimeout",
    "SandboxUnavailable",
    "ScriptRuntime",
    "check_sandbox_tier",
    "configured_tier",
    "runtime_for",
    "sandbox_id_for",
    "sandbox_image",
    "set_worker_runtime",
    "worker_runtime",
]
