"""F2 doctor: the checks and the CHECKS registry (spec section 5).

Every check returns a CheckResult and NEVER raises -- a check owns its own
failure modes, so run_doctor needs no rescue wrapper that would swallow the
next check's bug into a generic message (SG-3).

Doctor is READ-ONLY. No function here creates, writes, moves, or deletes
anything. Two traps worth naming because the obvious implementation trips
them: board.schema.connect() makes directories and the sqlite file
(board/schema.py:162-174), so row 9 uses os.access instead; and `git var`
must not be handed a directory doctor created for the purpose.

Names are module-level so tests can monkeypatch the UPSTREAM function rather
than the rule -- doctor owns no second copy of any rule (spec section 3).
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, NamedTuple

from sdlc.agents.loader import RegistryError, load_registry, model_family, validate_registry
from sdlc.board.schema import DEFAULT_DB
from sdlc.crew.loader import CrewConfigError, crew_dir, validate_crew_clis
from sdlc.harness.containment import ContainmentError, load_policy
from sdlc.harness.registry import HARNESSES, check_harness_versions
from sdlc.notify.routes import NotifyConfigError, load_routes, unset_env_targets

from .env import classify_key, parse_env_example
from .models import CheckResult

# Import only what THIS task's code uses -- ruff's select includes F401
# (pyproject.toml:60), so an import staged for a later task fails this task's
# own lint step. Tasks 4 and 5 each add their own.


def _crew_layouts_present() -> bool:
    """validate_crew_clis returns early and silently when there are no crew
    assets (crew/loader.py:210-211). Doctor must render that as SKIP, not
    PASS, so it asks the same question separately."""
    root = crew_dir()
    return root is not None and (root / "layouts").is_dir()


def _pinned_harness_clis_on_path() -> list[str]:
    """Which harness CLIs check_harness_versions actually examined. It skips
    an absent or unpinned CLI silently (harness/registry.py:33-37); when it
    examined none, an empty drift list means 'nothing checked', not 'clean'."""
    return [
        h.cli
        for h in HARNESSES.values()
        if h.expected_version and h.cli and shutil.which(h.cli) is not None
    ]


def check_agents_registry() -> CheckResult:
    """Row 1. Delegates to the boot validator (agents/loader.py:210,276)."""
    name = "agents registry"
    try:
        roles = load_registry()
        validate_registry(roles)
    except RegistryError as e:
        return CheckResult.fail(name, f"{e} (first error only; re-run doctor after fixing)")
    except Exception as e:  # noqa: BLE001 -- a check never raises (SG-3)
        return CheckResult.fail(name, f"could not load the registry: {e}")
    return CheckResult.ok(name, f"{len(roles)} roles; ADR-6 family inequality holds")


def check_crew_clis() -> CheckResult:
    """Row 2. Delegates to crew/loader.py:195."""
    name = "crew CLIs"
    try:
        if not _crew_layouts_present():
            return CheckResult.skip(name, "no crew/layouts in this checkout")
        validate_crew_clis()
    except CrewConfigError as e:
        return CheckResult.fail(name, str(e))
    except Exception as e:  # noqa: BLE001
        return CheckResult.fail(name, f"could not validate crew layouts: {e}")
    return CheckResult.ok(name, "every layout role's CLI is on PATH")


def check_harness_drift() -> CheckResult:
    """Row 3. Reads the findings check_harness_versions returns (RULING 1)."""
    name = "harness versions"
    try:
        examined = _pinned_harness_clis_on_path()
        if not examined:
            return CheckResult.skip(
                name, "pinned harness CLIs are not on PATH; nothing was checked"
            )
        drifts = check_harness_versions()
    except Exception as e:  # noqa: BLE001
        return CheckResult.warn(name, f"could not check harness versions: {e}")
    if drifts:
        return CheckResult.warn(name, "; ".join(drifts))
    return CheckResult.ok(name, f"{', '.join(examined)} match their pins")


def check_containment_policy() -> CheckResult:
    """Row 11. WARN, not FAIL (RULING 2): containment_enabled defaults False
    (core/models.py:377), so a malformed asset is named without blocking an
    operator whose setup is otherwise sound."""
    name = "containment policy"
    try:
        policy = load_policy()
    except ContainmentError as e:
        return CheckResult.warn(name, str(e))
    except Exception as e:  # noqa: BLE001
        return CheckResult.warn(name, f"could not load the containment policy: {e}")
    return CheckResult.ok(name, f"parses (v{policy.version}, {len(policy.rules)} rules)")


def check_notify_routes() -> CheckResult:
    """Row 12. WARN for the same reason as row 11 (RULING 2): the shipped
    policy/notifications.yaml routes everything to `log`."""
    name = "notify routes"
    try:
        routes = load_routes()
        unset = unset_env_targets()
    except NotifyConfigError as e:
        return CheckResult.warn(name, str(e))
    except Exception as e:  # noqa: BLE001
        return CheckResult.warn(name, f"could not load the notification routes: {e}")
    if unset:
        listing = ", ".join(f"{where} (${var})" for where, var in unset)
        return CheckResult.warn(
            name,
            f"parses (v{routes.version}) but routes will be dropped for unset variables: {listing}",
        )
    return CheckResult.ok(name, f"parses (v{routes.version})")


# Resolved once at import -- see check_git_identity on why not per call.
_TEMPDIR = tempfile.gettempdir()

_BENCHMARK_NOTE = (
    "benchmark-only operators may ignore this: a benchmark run has no remote "
    "and skips the PR step (merge/step.py:521)"
)


def _version_of(path: str) -> str:
    """First line of `<binary> --version`, or "" if it will not run. Never
    raises: a version string is decoration, not the verdict."""
    try:
        out = subprocess.run(
            [path, "--version"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return (out.stdout or "").strip().splitlines()[0] if out.stdout else ""


def check_git_binary() -> CheckResult:
    """Row 4. Every worktree, checkout and diff in the pipeline shells out to
    git (vcs/git.py:41)."""
    name = "git"
    path = shutil.which("git")
    if path is None:
        return CheckResult.fail(name, "git is not on PATH; the pipeline cannot create a worktree")
    return CheckResult.ok(name, _version_of(path) or f"found at {path}")


def check_git_identity() -> CheckResult:
    """Row 5, the headline check (spec section 1 and section 6).

    `git var GIT_COMMITTER_IDENT` is git's OWN resolution, so no rule is
    duplicated. It runs with cwd OUTSIDE any repository on purpose: a
    repo-local identity in this checkout proves nothing about a run, because
    `git worktree add` gives the task worktree the TARGET repo's config
    (vcs/worktree.py:150-165). Outside a repo, git resolves exactly the
    system + global + env layers a freshly cloned target inherits.

    Honest limit (spec section 6): on a host with a resolvable hostname git
    may auto-detect a junk identity and exit 0. This proves an identity can
    be PRODUCED, not that it is the right one.
    """
    name = "git identity"
    path = shutil.which("git")
    if path is None:
        return CheckResult.skip(name, "git is not on PATH (see the git check)")
    # _TEMPDIR is resolved once at import, not per call: CPython's
    # gettempdir() may create and immediately delete a probe file on its
    # first call in a process (tempfile._get_default_tempdir). That is
    # outside any tree doctor diagnoses and is gone before the call returns,
    # but hoisting it keeps the per-check path free of it entirely.
    try:
        out = subprocess.run(
            [path, "var", "GIT_COMMITTER_IDENT"],
            cwd=_TEMPDIR,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as e:
        return CheckResult.fail(name, f"could not run `git var GIT_COMMITTER_IDENT`: {e}")
    if out.returncode != 0:
        detail = (out.stderr or out.stdout or "").strip().splitlines()
        first = next((ln for ln in detail if ln.startswith("fatal:")), detail[-1] if detail else "")
        return CheckResult.fail(
            name,
            f"no committer identity ({first}). Every checkpoint commit will "
            f"fail; run_coding_task logs the failure at WARNING and does "
            f"not raise it -- so commit_sha stays None and the C2 "
            f"test-freeze anchor never advances. Set user.email "
            f"and user.name globally.",
        )
    return CheckResult.ok(name, (out.stdout or "").strip())


def check_gh_binary() -> CheckResult:
    """Row 6. gh is checked inside open_pull_request (merge/activities.py:219)
    -- the last step of a run, after every gate is green."""
    name = "gh"
    path = shutil.which("gh")
    if path is None:
        return CheckResult.fail(
            name,
            f"gh is not on PATH; a run reaches the pull request step with "
            f"every gate green and then fails. {_BENCHMARK_NOTE}",
        )
    return CheckResult.ok(name, _version_of(path) or f"found at {path}")


def check_gh_token() -> CheckResult:
    """Row 7. Presence and placeholder only -- never `gh auth status`, which
    is a live call to GitHub (spec section 5, 'not in scope')."""
    name = "GH_TOKEN"
    usable, reason = classify_key("GH_TOKEN", shipped=parse_env_example())
    if not usable:
        return CheckResult.fail(name, f"{reason}. {_BENCHMARK_NOTE}")
    return CheckResult.ok(name, "set")


_TEMPORAL_TIMEOUT_S = 3.0
POLLER_FRESHNESS_S = 90
"""A poller is fresh if it polled within this many seconds (the default of
pools.require_harness_poller, 024 R6): the worker-pools row checks with it and
names it in a refusal."""

# model_family -> the env var Pydantic AI reads for that provider. Doctor
# derives keys from the registry rather than hardcoding one (spec section 7).
_FAMILY_KEYS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "google": "GEMINI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    # 005 US2 (T016): the zai family is the shipped proposer route; the key
    # is read by the provider itself (contract "Environment").
    "zai": "ZAI_API_KEY",
}

# The one acknowledged second copy of an upstream rule (spec section 7). The
# authority is agents/loader.py:315-324, which fails boot on a research role
# whose provider key is unset; doctor repeats the two-entry mapping to add
# the PLACEHOLDER verdict that clause does not have. RoleConfig.provider is
# Literal["tavily", "exa", "fake"] | None (core/models.py:191), so this
# vocabulary is closed -- change it there and here together.
_PROVIDER_KEYS = {"tavily": "TAVILY_API_KEY", "exa": "EXA_API_KEY"}


async def check_temporal(connect=None) -> CheckResult:
    """Row 8. Client.connect takes no timeout parameter, so the probe wraps it
    in asyncio.wait_for -- otherwise a black-holed host hangs doctor forever.

    Opens a client and drops it: no workflow is started, signalled or
    queried. `connect` is a parameter so tests need no Temporal server.
    """
    name = "temporal"
    host = os.environ.get("TEMPORAL_HOST", "localhost:7233")
    if connect is None:
        from temporalio.client import Client

        connect = Client.connect
    try:
        await asyncio.wait_for(connect(host), timeout=_TEMPORAL_TIMEOUT_S)
    except TimeoutError:
        return CheckResult.fail(name, f"{host} timed out after {_TEMPORAL_TIMEOUT_S:g}s")
    except Exception as e:  # noqa: BLE001 -- a check never raises (SG-3)
        return CheckResult.fail(name, f"{host} unreachable ({e})")
    return CheckResult.ok(name, f"connected to {host}")


async def check_worker_pools(connect=None) -> CheckResult:
    """Row 13 (024 P-FR-008; 027 T203 the drain; 027 T220 the classes).

    Since 027 T220 the row is the fleet's. No start path resolves a queue or
    refuses a fleet any more -- a run starts on the orchestrator queue and
    every activity goes to its class -- so this row owns the poller check:
    it requires a fresh poller on every queue class that holds an activity,
    and (the drain, FR-PLT-031) counts the open runs started on each old
    queue and requires a fresh poller on every old queue that still has one,
    naming the process to start when one is missing. A count Temporal did not
    answer is a FAIL, never a zero: the drain is not declared complete on an
    unknown. An environment a worker would refuse is a FAIL naming the
    variable. It never raises (SG-3).
    """
    from ..pools import boot_from_env

    name = "worker pools"
    try:
        boot_from_env()
    except ValueError as e:
        return CheckResult.fail(name, str(e))
    host = os.environ.get("TEMPORAL_HOST", "localhost:7233")
    if connect is None:
        from temporalio.client import Client

        connect = Client.connect
    opening = f"cannot reach {host} to check the workers"
    try:
        client = await asyncio.wait_for(connect(host), timeout=_TEMPORAL_TIMEOUT_S)
    except TimeoutError:
        return CheckResult.fail(name, opening)
    except Exception as e:  # noqa: BLE001 -- a check never raises (SG-3)
        return CheckResult.fail(name, f"{opening} ({e})")
    classes_ok, classes_said = await _check_classes(client)
    drain_ok, drain_said = await _check_drain(client)
    detail = f"{classes_said}; {drain_said}"
    if classes_ok and drain_ok:
        return CheckResult.ok(name, detail)
    return CheckResult.fail(name, detail)


async def _check_classes(client: Any) -> tuple[bool, str]:
    """A fresh poller on every queue class that holds an activity (027 T220), and the processes to
    start where one is missing. A queue Temporal did not describe is "cannot check", not "no
    worker"; a class with no activity yet is asked about by nobody."""
    from ..pools import (
        CLASS_SETS,
        PROCESS_QUEUES,
        HarnessQueueUndescribable,
        HarnessQueueUnpolled,
        ProcessKind,
        require_harness_poller,
    )

    served: list[str] = []
    missing: list[str] = []
    for cls, names in CLASS_SETS:
        if not names:
            continue  # nothing is scheduled there yet, so there is nothing to poll
        queue = cls.value
        try:
            fresh = await require_harness_poller(
                client, queue, timeout_s=_TEMPORAL_TIMEOUT_S, freshness_s=POLLER_FRESHNESS_S
            )
        except HarnessQueueUndescribable:
            missing.append(f"cannot check the pollers of '{queue}' within {_TEMPORAL_TIMEOUT_S:g}s")
        except HarnessQueueUnpolled:
            owners = [kind.value for kind, polls in PROCESS_QUEUES.items() if cls in polls]
            missing.append(
                f"'{queue}' has no poller fresher than {POLLER_FRESHNESS_S:g}s — start one with "
                f"KROKER_WORKER_PROCESS={'|'.join([*owners, ProcessKind.ALL.value])}"
            )
        except Exception as e:  # noqa: BLE001 -- a check never raises (SG-3)
            missing.append(f"cannot check the pollers of '{queue}' ({e})")
        else:
            served.append(f"'{queue}' polled by {fresh} worker(s)")
    if missing:
        return False, f"classes: {'; '.join([*served, *missing])}"
    return True, f"classes: {'; '.join(served)}"


async def _check_drain(client: Any) -> tuple[bool, str]:
    """The drain's part of the row (027 T203): runs left per old queue, and a fresh poller on
    every old queue that still has one. A queue Temporal did not describe is "cannot check", not
    "no worker"; and for up to one drain interval after a late run starts, the row may rightly
    report that run as unpolled."""
    from ..pools import (
        OLD_CORE_QUEUE,
        HarnessQueueUndescribable,
        HarnessQueueUnpolled,
        ProcessKind,
        count_runs_left,
        old_harness_queue,
        old_queues,
        require_harness_poller,
    )

    queues = old_queues(old_harness_queue())
    counts = await count_runs_left(client, queues)
    unknown = next((c for c in counts.values() if c.left is None), None)
    if unknown is not None:
        return (
            False,
            f"drain: cannot count the runs left on '{unknown.queue}' ({unknown.problem})",
        )

    served: list[str] = []
    missing: list[str] = []
    for queue, counted in counts.items():
        if counted.left == 0:
            continue
        try:
            fresh = await require_harness_poller(
                client, queue, timeout_s=_TEMPORAL_TIMEOUT_S, freshness_s=POLLER_FRESHNESS_S
            )
        except HarnessQueueUndescribable:
            missing.append(f"cannot check the pollers of '{queue}' within {_TEMPORAL_TIMEOUT_S:g}s")
        except HarnessQueueUnpolled:
            owner = ProcessKind.CORE if queue == OLD_CORE_QUEUE else ProcessKind.SANDBOX
            missing.append(
                f"'{queue}' has {counted.left} run(s) left and no worker — start one with "
                f"KROKER_WORKER_PROCESS={owner.value}"
            )
        except Exception as e:  # noqa: BLE001 -- a check never raises (SG-3)
            missing.append(f"cannot check the pollers of '{queue}' ({e})")
        else:
            served.append(f"'{queue}' {counted.left} run(s) left, polled by {fresh} worker(s)")
    if missing:
        return False, f"drain: {'; '.join([*served, *missing])}"
    if not served:
        left = [f"'{q}'" for q in queues]
        names = f"{left[0]} or {left[1]}" if len(left) == 2 else left[0]
        return True, f"drain complete: no run left on {names}"
    return True, f"drain: {'; '.join(served)}"


def check_board_db() -> CheckResult:
    """Row 9 (RULING 3). PASS on the stock default, printing the resolved
    absolute path; WARN only when SDLC_BOARD_DB is EXPLICITLY set to a
    relative path -- the case where a choice was made and its cwd-dependence
    probably went unnoticed. FAIL when the parent cannot be written.

    Never calls board.schema.connect(): it os.makedirs the parent and creates
    the sqlite file (board/schema.py:162-174), and doctor writes nothing.
    """
    name = "board db"
    explicit = os.environ.get("SDLC_BOARD_DB")
    raw = explicit or DEFAULT_DB
    resolved = Path(raw).resolve()

    probe = resolved.parent
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    if not os.access(probe, os.W_OK):
        return CheckResult.fail(name, f"{resolved} -- {probe} is not writable")

    if explicit and not Path(explicit).is_absolute():
        return CheckResult.warn(
            name,
            f"SDLC_BOARD_DB is set to the relative path {explicit!r}, which "
            f"resolves against the process's cwd -- here, {resolved}. Two "
            f"launch directories mean two databases, with no error.",
        )
    suffix = "" if explicit else " (stock default; parent writable)"
    return CheckResult.ok(name, f"{resolved}{suffix}")


def check_provider_keys() -> CheckResult:
    """Row 10. Derived from the registry, not hardcoded (spec section 7).

    Row 1 owns PRESENCE for the two research keys (validate_registry fails
    boot without them). Row 10 owns PLACEHOLDER-ness, for those two and for
    every LLM key nothing checks at all.

    kind == "harness" roles are excluded on purpose: their model is resolved
    by the coding CLI, which authenticates out of band.
    """
    name = "provider keys"
    try:
        roles = load_registry()
    except Exception as e:  # noqa: BLE001
        return CheckResult.skip(name, f"registry did not load ({e}); see the agents registry check")

    wanted: dict[str, None] = {}
    unmapped: set[str] = set()
    proposers = 0
    for cfg in roles.values():
        if getattr(cfg, "kind", None) == "harness":
            continue
        proposers += 1
        model = getattr(cfg, "model", None)
        if model:
            family = model_family(model)
            key = _FAMILY_KEYS.get(family)
            if key is None:
                unmapped.add(family)
            else:
                wanted[key] = None
        provider = getattr(cfg, "provider", None)
        if provider in _PROVIDER_KEYS:
            wanted[_PROVIDER_KEYS[provider]] = None

    if proposers == 0:
        return CheckResult.skip(name, "no proposer role in the registry; nothing to key")
    if not wanted:
        return CheckResult.skip(
            name, f"no known provider family among {', '.join(sorted(unmapped)) or 'the roles'}"
        )

    shipped = parse_env_example()
    problems = [
        reason for key in wanted for ok, reason in [classify_key(key, shipped=shipped)] if not ok
    ]
    if problems:
        return CheckResult.fail(name, "; ".join(problems))
    detail = ", ".join(sorted(wanted)) + " set"
    if unmapped:
        detail += f" (not checked: {', '.join(sorted(unmapped))} -- no known env var)"
    return CheckResult.ok(name, detail)


def _sandbox_runtimes(name: str) -> CheckResult:
    """The row's answer; :func:`check_sandbox_runtimes` owns the guard that keeps it from
    raising."""
    from ..sandbox.container import (
        GVISOR_RUNTIME,
        KATA_SHIM_BINARY,
        KATA_SHIM_RUNTIME,
        SYSBOX_RUNTIME,
        ContainerRuntime,
        EngineError,
        egress_refusal,
        egress_trouble,
        engine_info,
    )
    from ..sandbox.microvm import kata_runtime
    from ..sandbox.policy import (
        SANDBOX_EGRESS_ENV,
        SANDBOX_TIER_ENV,
        SandboxPolicyError,
        check_sandbox_tier,
        egress_rules,
        runtime_for,
    )
    from ..sandbox.runtime import SandboxError, SandboxTier, SandboxUnavailable

    try:
        info = engine_info("docker")
    except EngineError as error:
        info, unanswered = None, str(error)
    inventory = ""
    kata = None
    if info is not None:
        kata = kata_runtime(info.runtimes)
        if kata is not None:
            kata_said = f"Kata ({kata}): listed by the engine"
        elif shutil.which(KATA_SHIM_BINARY) is not None:
            kata_said = (
                f"Kata: not listed by the engine; its containerd shim {KATA_SHIM_BINARY} is on the "
                f"path, and the engine starts Kata under {KATA_SHIM_RUNTIME} without listing it"
            )
        else:
            kata_said = "Kata: not offered"
        gvisor = "offered" if GVISOR_RUNTIME in info.runtimes else "not offered"
        sysbox = "offered" if SYSBOX_RUNTIME in info.runtimes else "not offered"
        rootless = "yes" if info.rootless else "no"
        inventory = (
            f"the engine offers: gVisor ({GVISOR_RUNTIME}): {gvisor}; rootless engine: {rootless}; "
            f"Sysbox ({SYSBOX_RUNTIME}): {sysbox}; {kata_said}"
        )
        try:
            rules = egress_rules()
        except SandboxPolicyError as error:
            return CheckResult.fail(name, f"{error}; {inventory}")
        trouble = egress_trouble(rules) if rules.enabled else None
        egress_said = (
            f"sandboxes: no network at all ({SANDBOX_EGRESS_ENV}=none)"
            if not rules.enabled
            else (
                f"egress network {rules.network}: internal, the proxy at {rules.address} running"
                if trouble is None
                else f"egress network {rules.network}: {trouble}"
            )
        )
        inventory += f"; {egress_said}"

    def said(words: str) -> str:
        """The row's words, with what the engine offers when it answered."""
        return f"{words}; {inventory}" if inventory else words

    # The tier as a worker may use it: a configuration the boot refuses is one no sandbox of.
    try:
        tier = check_sandbox_tier()
    except SandboxPolicyError as error:
        return CheckResult.fail(name, said(str(error)))

    def not_wired() -> CheckResult | None:
        """027 T209: the wiring a code task's sandbox of this tier wants and this install lacks
        (no image named for a tier through an engine; the process tier refusing the user the
        worker runs as). A warning, never a pass, and the reason on the row."""
        from ..profile import PROD, profile
        from ..sandbox.task import wiring_wanted

        wanted = wiring_wanted(tier)
        if wanted is None:
            return None
        then = (
            "under prod a coding task is refused by name until the wiring is there"
            if profile() == PROD
            else "outside prod, a coding task runs on the worker"
        )
        return CheckResult.warn(
            name,
            said(
                f"this worker has no sandbox tier it can use "
                f"({SANDBOX_TIER_ENV}={tier.value}): {wanted}; {then}"
            ),
        )

    if tier is SandboxTier.PROCESS:
        unwired = not_wired()
        if unwired is not None:
            return unwired
        if info is None:
            return CheckResult.skip(
                name,
                f"{SANDBOX_TIER_ENV}=process: no engine runtime is needed, and no engine answered: "
                f"{unanswered}",
            )
        return CheckResult.ok(name, said(f"{SANDBOX_TIER_ENV}=process: no engine runtime"))
    if info is None:
        return CheckResult.fail(
            name,
            f"{SANDBOX_TIER_ENV}={tier.value} needs an engine, and no engine answered: "
            f"{unanswered}. Outside prod, {SANDBOX_TIER_ENV}=process takes the development tier",
        )
    unwired = not_wired()
    if unwired is not None:
        return unwired
    try:
        runtime = runtime_for(tier)
        if not isinstance(runtime, ContainerRuntime):
            raise SandboxError(f"the {tier.value} tier is not run through an engine")
        how = runtime.delivery(info)
        how = runtime.delivery(info)
        if runtime.egress is not None and runtime.egress.enabled and trouble is not None:
            return CheckResult.fail(name, said(egress_refusal(rules.network, trouble)))
    except SandboxUnavailable as error:
        return CheckResult.fail(
            name, said(f"{SANDBOX_TIER_ENV}={tier.value} cannot be delivered on this host: {error}")
        )
    if tier is SandboxTier.MICROVM and kata is None:
        return CheckResult.warn(
            name,
            said(
                f"{SANDBOX_TIER_ENV}=microvm rests on the containerd shim {KATA_SHIM_BINARY}, "
                "which the engine does not list: the first sandbox is the proof"
            ),
        )
    return CheckResult.ok(name, said(f"{SANDBOX_TIER_ENV}={tier.value}: delivered as {how.value}"))


def check_sandbox_runtimes() -> CheckResult:
    """Row 14 (027 T207, FR-PLT-022): what the engine offers among the runtimes of the sandbox
    tiers, and whether the tier a worker is configured for can be delivered on this host.

    The doctor starts no sandbox. It reads the engine's own account of its runtimes, looks for
    Kata's containerd shim on the path, and asks the tier what its first sandbox asks it
    (``ContainerRuntime.delivery``); so it is a reading of the host, not a proof. The tier is read
    as a worker reads it at boot, so a configuration the boot refuses fails here too. A host
    without an engine fails a tier that needs one, and skips only a tier that does not. A host
    without Sysbox or Kata is no failure unless the configured tier needs one. Where the install
    has not wired the configured tier for a code task's sandbox (027 T209: no image named, or
    the ``process`` tier for root) the row warns that this worker has no sandbox tier it can use,
    and says what a coding task does then. It never raises (SG-3).
    """
    name = "sandbox runtimes"
    try:
        return _sandbox_runtimes(name)
    except Exception as e:  # noqa: BLE001 -- a check never raises (SG-3)
        return CheckResult.fail(name, f"cannot say ({e})")


class Check(NamedTuple):
    """One row of the registry. `fn` is stored as a reference, so a test that
    wants to substitute a check must replace CHECKS itself -- monkeypatching
    the module attribute would not reach the tuple."""

    name: str
    fn: Callable[[], CheckResult] | Callable[[], Awaitable[CheckResult]]
    is_async: bool


CHECKS: tuple[Check, ...] = (
    Check("agents registry", check_agents_registry, False),
    Check("crew CLIs", check_crew_clis, False),
    Check("harness versions", check_harness_drift, False),
    Check("git", check_git_binary, False),
    Check("git identity", check_git_identity, False),
    Check("gh", check_gh_binary, False),
    Check("GH_TOKEN", check_gh_token, False),
    Check("temporal", check_temporal, True),
    Check("worker pools", check_worker_pools, True),
    Check("sandbox runtimes", check_sandbox_runtimes, False),
    Check("board db", check_board_db, False),
    Check("provider keys", check_provider_keys, False),
    Check("containment policy", check_containment_policy, False),
    Check("notify routes", check_notify_routes, False),
)


async def run_checks(registry: tuple[Check, ...] | None = None) -> list[CheckResult]:
    """Every check, in registry order. A FAIL in one never stops the others
    -- that is doctor's whole promise over worker boot, which dies on the
    first error.

    `registry` is a parameter rather than a bare CHECKS reference so a test
    can substitute one check without needing a live Temporal. Monkeypatching
    the module attribute would NOT work: CHECKS holds bound function
    references captured at import.
    """
    results: list[CheckResult] = []
    for check in registry if registry is not None else CHECKS:
        produced = check.fn()
        results.append(await produced if check.is_async else produced)  # type: ignore[arg-type,misc]
    return results
