"""Which sandbox tier a process may use (FR-PLT-022, NFR-P7-08): the configured tier, the boot
check, and what the tree builds.

One variable names the tier of a worker's code tasks, ``KROKER_SANDBOX_TIER``; unset is the
Community default, ``container``. The ``script`` tier is asked for by name. A worker reads the
variable once, at boot (:func:`check_sandbox_tier`, beside the store checks of 027 T113), and
refuses before anything connects when the value is not a tier, is the ``script`` tier (built, but
asked for by name: it cannot hold a code task), or is the ``process`` tier under the ``prod``
profile: there every connected repository is hostile input, and its code runs only in a sandbox
tier. Every tier the contract names is built since 027 T207. Whether the host can deliver the
configured one is the tier's own to say, at the first sandbox it is asked for. Since 027 T208 the
policy also carries the egress of the sandboxes (:class:`Egress`, :func:`egress_rules`): through
the allowlist proxy on an internal network, or none at all. Since 027 T209 a code task has a
sandbox of its own (:mod:`sdlc.sandbox.task`), made from the image :data:`SANDBOX_IMAGE_ENV`
names, and a worker holds one runtime (:func:`worker_runtime`)."""

from __future__ import annotations

import ipaddress
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from sdlc.profile import PROD, profile
from sdlc.sandbox.container import ContainerRuntime
from sdlc.sandbox.microvm import MicrovmRuntime
from sdlc.sandbox.nested import NestedRuntime
from sdlc.sandbox.process import ProcessRuntime
from sdlc.sandbox.runtime import (
    NO_EGRESS,
    SANDBOX_EGRESS_ENV,
    SANDBOX_NETWORK_ENV,
    Egress,
    SandboxRuntime,
    SandboxTier,
    TaskSandboxRuntime,
    egress_refusal,
)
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


SANDBOX_IMAGE_ENV = "KROKER_SANDBOX_IMAGE"
"""The image a code task's sandbox is made from (the Dockerfile's ``sandbox`` target). Every tier
through an engine needs it, and a code task's sandbox is refused by name while it is unset; the
``process`` tier is made from no image. An install that has not wired its sandbox process to an
engine leaves it unset (027 T209)."""


def sandbox_image(environ: Mapping[str, str] | None = None) -> str:
    """The image a code task's sandbox is made from, as the environment names it: empty when it
    names none."""
    env = os.environ if environ is None else environ
    return env.get(SANDBOX_IMAGE_ENV, "").strip()


_RUNTIMES: Mapping[SandboxTier, Callable[..., SandboxRuntime]] = {
    SandboxTier.SCRIPT: ScriptRuntime,
    SandboxTier.CONTAINER: ContainerRuntime,
    SandboxTier.CONTAINER_NESTED: NestedRuntime,
    SandboxTier.MICROVM: MicrovmRuntime,
    SandboxTier.PROCESS: ProcessRuntime,
}


def runtime_for(tier: SandboxTier | str) -> SandboxRuntime:
    """The runtime of a tier. A value that is no tier is a named refusal. The engine tiers get
    their egress from the environment here, in the one place (027 T208): a runtime built directly
    asks for no network."""
    if not isinstance(tier, SandboxTier):
        try:
            tier = SandboxTier(tier)
        except ValueError:
            raise SandboxPolicyError(
                f"{tier!r} is not a sandbox tier; {SANDBOX_TIER_ENV} takes one of {_names()}"
            ) from None
    if tier in (SandboxTier.CONTAINER, SandboxTier.CONTAINER_NESTED, SandboxTier.MICROVM):
        return _RUNTIMES[tier](egress=egress_rules())  # type: ignore[call-arg]
    return _RUNTIMES[tier]()


_WORKER_RUNTIME: SandboxRuntime | None = None
"""The one runtime of this worker process (027 T209). A runtime keeps what it ensured, and a
command runs only in a sandbox its own runtime ensured, so a worker that made a new one per call
could not run a task in the sandbox it had just made."""


def worker_runtime() -> TaskSandboxRuntime:
    """The worker process's runtime, of the tier it is configured with (built once: the first
    call asks for it, and every later one has it). What a worker builds at boot. Every tier a
    worker may be given carries a code task (the ``script`` tier, which could not, is refused
    before this)."""
    global _WORKER_RUNTIME
    if _WORKER_RUNTIME is None:
        _WORKER_RUNTIME = runtime_for(check_sandbox_tier())
    return cast(TaskSandboxRuntime, _WORKER_RUNTIME)


def worker_runtime_if_any() -> SandboxRuntime | None:
    """The runtime this process built, or None where it built none: for a caller that must not
    reach an engine of its own accord (the run's cleanup, in a test)."""
    return _WORKER_RUNTIME


def set_worker_runtime(runtime: SandboxRuntime | None) -> None:
    """The process's runtime, for a test or a worker that builds its own; None has the next call
    build one again."""
    global _WORKER_RUNTIME
    _WORKER_RUNTIME = runtime


# ---- The egress of the sandboxes (027 T208, FR-PLT-023, FR-PLT-024) -----------------------------
#
# The type and the one refusal live in ``sdlc.sandbox.runtime`` (both the tiers and this module
# import that); what a deployment says lives here.

SANDBOX_ADDRESS_ENV = "KROKER_SANDBOX_EGRESS_ADDRESS"
"""The proxy's address on that network: the compose gives the proxy this address, and the worker
names it to the sandboxes. One name for both (the review of round 1: two names let them
disagree)."""

# The name the engine gives the compose file's network under its own project: the file is
# `name: kroker-prod`, and the engine names a network after that (`<project>_kroker-sandbox`).
EGRESS_NETWORK = "kroker-prod_kroker-sandbox"
EGRESS_ADDRESS = "10.208.0.2"

NETWORK_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,62}")
ALLOWLIST_NAME = re.compile(r"\.?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
ACCESS_LINE = re.compile(
    # a line of `docker compose logs` opens with "<service>  | ": skipped
    r"^(?:\S+\s+\|\s+)?(?P<when>[0-9.]+)\s+\S+\s+(?P<client>\S+)\s+(?P<result>[A-Z_]+)/(?P<code>[0-9]{3})"
    r"\s+\S+\s+(?P<method>\S+)\s+(?P<destination>\S+)"
    r".*?(?:\s+sni=\[(?P<sni>[^\]]*)\]\s+bump=\[(?P<bump>[^\]]*)\])?\s*$"
)
PROXY_VARIABLES = ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy")
NO_PROXY_VARIABLES = ("NO_PROXY", "no_proxy")


def egress_rules(environ: Mapping[str, str] | None = None) -> Egress:
    """The egress a worker's sandboxes get, from three variables, each defaulting. A value that is
    no network name, or a proxy that is not an address, is a named refusal."""
    env = os.environ if environ is None else environ
    switch = env.get(SANDBOX_EGRESS_ENV, "").strip() or "allowlist"
    if switch not in ("allowlist", "none"):
        raise SandboxPolicyError(
            f"{SANDBOX_EGRESS_ENV}={switch!r}: it takes allowlist (the default) or none"
        )
    network = env.get(SANDBOX_NETWORK_ENV, "").strip() or EGRESS_NETWORK
    if network == "none" or not NETWORK_NAME.fullmatch(network):
        raise SandboxPolicyError(
            f"{SANDBOX_NETWORK_ENV}={network!r} is no name for an engine network: lower-case "
            "letters, digits, a dot, a hyphen or an underscore, starting with a letter or a digit"
        )
    if switch == "none":
        return NO_EGRESS
    address = env.get(SANDBOX_ADDRESS_ENV, "").strip() or EGRESS_ADDRESS
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        parsed = None
    # Private it is, by design (10.208.0.2 is), and Python calls a loopback address private
    # too: loopback, link-local, multicast, reserved and unspecified are refused by name.
    wayward = {"is_loopback", "is_link_local", "is_multicast", "is_reserved", "is_unspecified"}
    if (
        parsed is None
        or not (parsed.is_global or parsed.is_private)
        or any(getattr(parsed, flag) for flag in wayward)
    ):
        raise SandboxPolicyError(
            f"{SANDBOX_ADDRESS_ENV}={address!r}: the proxy is an address on the sandbox network "
            f"({EGRESS_ADDRESS}): not a name, not a port, not a loopback. A "
            "sandbox resolves no name: measured under gVisor and Kata, the engine's own DNS does "
            "not answer there"
        )
    return Egress(network=network, address=address)


def read_allowlist(path: str | os.PathLike[str]) -> tuple[str, ...]:
    """The destination names of the proxy's allowlist, in its file's order: comments and blank
    lines out, names in lower case. What is not a host name is refused by name, and so is a name
    that another entry covers (squid ignores the narrower one)."""
    text = Path(path).read_text(encoding="utf-8")
    listed: list[str] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip().lower()
        if not line:
            continue
        where = f"the allowlist {path}, line {number}"
        if not ALLOWLIST_NAME.fullmatch(line):
            raise SandboxPolicyError(
                f"{where}: {raw.strip()!r} is no destination name. One name a line, in lower "
                "case (`.example.com` covers its subdomains); no address, port, path or wildcard"
            )
        bare = line.lstrip(".")
        try:
            ipaddress.ip_address(bare)
        except ValueError:
            pass
        else:
            raise SandboxPolicyError(
                f"{where}: {raw.strip()!r} is an address. The proxy lets a destination through "
                "by name only"
            )
        if line in listed:
            raise SandboxPolicyError(f"{where}: {raw.strip()!r} is there twice")
        for other in listed:
            # the entry without the dot is the narrower one; it sorts first
            narrower, broader = sorted((line, other), key=lambda entry: entry.startswith("."))
            bare = broader.lstrip(".")
            if broader.startswith(".") and (narrower == bare or narrower.endswith("." + bare)):
                raise SandboxPolicyError(
                    f"{where}: {narrower!r} is covered by {broader}, which is also there; squid "
                    "would ignore the narrower one"
                )
        listed.append(line)
    return tuple(listed)


@dataclass(frozen=True)
class Decision:
    """One line of the proxy's access log: what a sandbox asked for and what it got. ``sni`` and
    ``bump`` are the server name sent inside a tunnel and what the proxy did at it, on a log that
    carries them (a tunnel's acceptance line is no decision)."""

    when: float
    client: str
    code: int
    denied: bool
    method: str
    destination: str
    sni: str = ""
    bump: str = ""
    before_tls: bool = False
    """The tunnel ended before any TLS came on it (``bump=[peek]``): the proxy closed it, or
    the sandbox did. The log cannot tell the two apart, so it is no refusal (``denied`` is
    False); it is kept, marked, for whoever reads a task's tunnels."""


def decisions(log: str) -> list[Decision]:
    """Every access line in the proxy's log that records an outcome, in order. A tunnel's
    acceptance line is skipped: its end is logged beside it. A refusal is a line the proxy denied,
    one it could not parse (400 or 501: the parsing tricks), or a tunnel it ended at the sandbox's
    first TLS message (``terminate``). That one is answered 200 to the sandbox, so the log is the
    only place a refused tunnel is a refusal. A tunnel on which no TLS ever came (``peek``) is
    no refusal: the proxy may have closed it, or the sandbox may have (the review's round 2)."""
    found: list[Decision] = []
    for line in log.splitlines():
        match = ACCESS_LINE.match(line)
        if not match:
            continue
        code = int(match["code"])
        result, bump = match["result"], match["bump"]
        if result.startswith("NONE_") and code == 200 and bump == "splice":
            continue
        found.append(
            Decision(
                float(match["when"]),
                match["client"],
                code,
                "DENIED" in result
                or (result.startswith("NONE_") and code >= 400)
                # a tunnel the proxy ended at the sandbox's first TLS message
                or bump == "terminate",
                match["method"],
                match["destination"],
                match["sni"],
                bump,
                bump == "peek",
            )
        )
    return found


def refusals(log: str) -> list[Decision]:
    """What the proxy refused, in order (AS-PLT-07: every attempt that is not allowed fails and is
    logged)."""
    return [decision for decision in decisions(log) if decision.denied]


__all__ = [
    "ALLOWLIST_NAME",
    "BUILT_TIERS",
    "DEFAULT_TIER",
    "Decision",
    "EGRESS_ADDRESS",
    "EGRESS_NETWORK",
    "Egress",
    "NO_EGRESS",
    "NOT_A_CODE_TASK_TIER",
    "SANDBOX_ADDRESS_ENV",
    "SANDBOX_EGRESS_ENV",
    "SANDBOX_NETWORK_ENV",
    "SandboxPolicyError",
    "check_sandbox_tier",
    "configured_tier",
    "decisions",
    "egress_refusal",
    "egress_rules",
    "read_allowlist",
    "refusals",
    "runtime_for",
]
