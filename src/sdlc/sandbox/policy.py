"""Which sandbox tier a process may use (FR-PLT-022, NFR-P7-08): the configured tier, the boot
check, and what the tree builds.

One variable names the tier of a worker's code tasks, ``KROKER_SANDBOX_TIER``; unset is the
Community default, ``container``. The ``script`` tier is asked for by name. A worker reads the
variable once, at boot (:func:`check_sandbox_tier`, beside the store checks of 027 T113), and
refuses before anything connects when the value is not a tier, is the ``script`` tier (built, but
asked for by name: it cannot hold a code task), or is the ``process`` tier under the ``prod``
profile: there every connected repository is hostile input, and its code runs only in a sandbox
tier. Every tier the contract names is built since 027 T207. Whether the host can deliver the
configured one is the tier's own to say, at the first sandbox it is asked for. T208 adds the egress
rules to the tiers' policy; T209 gives a code task its sandbox from it."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping

from sdlc.profile import PROD, profile
from sdlc.sandbox.container import ContainerRuntime
from sdlc.sandbox.microvm import MicrovmRuntime
from sdlc.sandbox.nested import NestedRuntime
from sdlc.sandbox.process import ProcessRuntime
from sdlc.sandbox.runtime import SandboxRuntime, SandboxTier
from sdlc.sandbox.script import ScriptRuntime

SANDBOX_TIER_ENV = "KROKER_SANDBOX_TIER"
"""The sandbox tier a worker uses. Unset or blank is ``container``."""

DEFAULT_TIER = SandboxTier.CONTAINER
BUILT_TIERS = (
    SandboxTier.SCRIPT,
    SandboxTier.CONTAINER,
    SandboxTier.CONTAINER_NESTED,
    SandboxTier.MICROVM,
    SandboxTier.PROCESS,
)
"""The tiers this tree builds: every one of the five, since 027 T205 (container, process), T206
(script) and T207 (container-nested, microvm)."""

NOT_A_CODE_TASK_TIER: Mapping[SandboxTier, str] = {
    SandboxTier.SCRIPT: (
        "the script tier is asked for by name (the sandbox.run tool, the builder's dry run: "
        "027 T613, T708), and is no tier for the code tasks of a worker: a harness CLI, a "
        "toolchain and a worktree need an OS tier. Name container, container-nested or microvm"
    ),
}
"""The tiers this tree builds that a worker cannot be given as its own. Each says what the tier
is for, since the refusal would otherwise read as a tier that is missing."""


class SandboxPolicyError(ValueError):
    """The configured tier is not one, or is one its profile or its use refuses."""


def _names() -> str:
    return ", ".join(tier.value for tier in SandboxTier)


def configured_tier(environ: Mapping[str, str] | None = None) -> SandboxTier:
    """The tier the environment names: one of the five, or ``container`` when unset or blank.
    Anything else is a :class:`SandboxPolicyError` naming the variable, the value and the five
    names."""
    env = os.environ if environ is None else environ
    value = env.get(SANDBOX_TIER_ENV, "").strip()
    if not value:
        return DEFAULT_TIER
    try:
        return SandboxTier(value)
    except ValueError:
        raise SandboxPolicyError(
            f"{SANDBOX_TIER_ENV}={value!r} is not a sandbox tier; it takes one of {_names()}, "
            f"or nothing for {DEFAULT_TIER}"
        ) from None


def check_sandbox_tier(environ: Mapping[str, str] | None = None) -> SandboxTier:
    """What a worker calls at boot. Returns the tier it may use, or raises before anything
    connects: for the ``script`` tier, and for the ``process`` tier under ``prod`` (NFR-P7-08)."""
    tier = configured_tier(environ)
    why = NOT_A_CODE_TASK_TIER.get(tier)
    if why is not None:
        raise SandboxPolicyError(f"{SANDBOX_TIER_ENV}={tier.value}: {why}")
    if tier is SandboxTier.PROCESS and profile(environ) == PROD:
        raise SandboxPolicyError(
            f"{SANDBOX_TIER_ENV}=process under the {PROD} profile: every connected repository is "
            "hostile input, and its code runs only in a sandbox tier (NFR-P7-08, FR-PLT-022). "
            f"Unset it for {DEFAULT_TIER}, or name another tier"
        )
    return tier


_RUNTIMES: Mapping[SandboxTier, Callable[[], SandboxRuntime]] = {
    SandboxTier.SCRIPT: ScriptRuntime,
    SandboxTier.CONTAINER: ContainerRuntime,
    SandboxTier.CONTAINER_NESTED: NestedRuntime,
    SandboxTier.MICROVM: MicrovmRuntime,
    SandboxTier.PROCESS: ProcessRuntime,
}


def runtime_for(tier: SandboxTier | str) -> SandboxRuntime:
    """The runtime of a tier. A value that is no tier is a named refusal."""
    if not isinstance(tier, SandboxTier):
        try:
            tier = SandboxTier(tier)
        except ValueError:
            raise SandboxPolicyError(
                f"{tier!r} is not a sandbox tier; {SANDBOX_TIER_ENV} takes one of {_names()}"
            ) from None
    return _RUNTIMES[tier]()


__all__ = [
    "BUILT_TIERS",
    "DEFAULT_TIER",
    "NOT_A_CODE_TASK_TIER",
    "SANDBOX_TIER_ENV",
    "SandboxPolicyError",
    "check_sandbox_tier",
    "configured_tier",
    "runtime_for",
]
