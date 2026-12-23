"""Which sandbox tier a process may use (FR-PLT-022, NFR-P7-08): the configured tier, the boot
check, and what the tree builds today.

One variable names the tier of a worker's code tasks, ``KROKER_SANDBOX_TIER``; unset is the
Community default, ``container``. A worker reads it once, at boot (:func:`check_sandbox_tier`,
beside the store checks of 027 T113), and refuses before anything connects when the value is not
a tier, is a tier this tree does not build yet, is the ``script`` tier (built, but asked for by
name: it cannot hold a code task), or is the ``process`` tier under the ``prod`` profile: there
every connected repository is hostile input, and its code runs only in a sandbox tier. 027 T208
adds the egress rules to the tiers' policy; T209 gives a code task its sandbox from it."""

from __future__ import annotations

import os
from collections.abc import Mapping

from sdlc.profile import PROD, profile
from sdlc.sandbox.container import ContainerRuntime
from sdlc.sandbox.process import ProcessRuntime
from sdlc.sandbox.runtime import SandboxRuntime, SandboxTier, SandboxUnavailable
from sdlc.sandbox.script import ScriptRuntime

SANDBOX_TIER_ENV = "KROKER_SANDBOX_TIER"
"""The sandbox tier a worker uses. Unset or blank is ``container``."""

DEFAULT_TIER = SandboxTier.CONTAINER
BUILT_TIERS = (SandboxTier.SCRIPT, SandboxTier.CONTAINER, SandboxTier.PROCESS)
"""The tiers this tree builds (027 T205, T206). T207 adds ``container-nested`` and ``microvm``."""

UNBUILT: Mapping[SandboxTier, str] = {
    SandboxTier.CONTAINER_NESTED: "027 T207",
    SandboxTier.MICROVM: "027 T207",
}

NOT_A_CODE_TASK_TIER: Mapping[SandboxTier, str] = {
    SandboxTier.SCRIPT: (
        "the script tier is asked for by name (the sandbox.run tool, the builder's dry run: "
        "027 T613, T708), and is no tier for the code tasks of a worker: a harness CLI, a "
        "toolchain and a worktree need an OS tier. Name container, or container-nested or "
        "microvm once 027 T207 builds them"
    ),
}
"""The tiers this tree builds that a worker cannot be given as its own. Each says what the tier
is for, since the refusal would otherwise read as a tier that is missing."""


class SandboxPolicyError(ValueError):
    """The configured tier is not one, is not built, or is one its profile refuses."""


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
    connects: for a tier this tree does not build, and for the ``process`` tier under ``prod``
    (NFR-P7-08)."""
    tier = configured_tier(environ)
    unbuilt = UNBUILT.get(tier)
    if unbuilt is not None:
        raise SandboxPolicyError(
            f"{SANDBOX_TIER_ENV}={tier.value}: this tree does not build that tier yet "
            f"({unbuilt} does); it builds {', '.join(built.value for built in BUILT_TIERS)}"
        )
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


def runtime_for(tier: SandboxTier | str) -> SandboxRuntime:
    """The runtime of a tier. A tier this tree does not build is a named refusal, never a weaker
    one."""
    if not isinstance(tier, SandboxTier):
        try:
            tier = SandboxTier(tier)
        except ValueError:
            raise SandboxPolicyError(
                f"{tier!r} is not a sandbox tier; {SANDBOX_TIER_ENV} takes one of {_names()}"
            ) from None
    if tier is SandboxTier.CONTAINER:
        return ContainerRuntime()
    if tier is SandboxTier.PROCESS:
        return ProcessRuntime()
    if tier is SandboxTier.SCRIPT:
        return ScriptRuntime()
    raise SandboxUnavailable(
        f"the {tier.value} tier is not built in this tree ({UNBUILT[tier]} builds it); "
        "a missing runtime is a named refusal, never a weaker tier"
    )
