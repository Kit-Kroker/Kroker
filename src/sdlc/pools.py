"""Worker pools: queue classes, worker processes, the drain and routing helpers (024, 027).

ADR-9 splits work between two capability pools. The core pool (``ai-sdlc``) runs workflows and
everything cheap and pure; the harness pool (``KROKER_HARNESS_QUEUE``) runs the activities that
touch a harness or a run's git state. The class authority is this module and nowhere else, and
since 027 it also holds the eight queue classes (T202), the five worker processes and the drain.

An activity is harness-class when it (rule A.1, as amended by round 024's
research R2):

(a) spawns a coding-harness CLI (``run_coding_task``, ``run_crew_turn``);
(b) executes repository code, or uses the repository remote (tests, lint,
    security scans, coverage, integration checks, pull requests, deploys);
(c) creates, mutates, removes **or reads** a run's worktree, integration
    branch or verification branch — the R2 amendment extends the original
    write-only rule to reads of run state; reads of the canonical checkout
    and by-sha blob reads of repositories the run does not write stay core.

When unsure, route to harness: a misplaced read costs one harness slot,
while a misplaced write breaks the split (advisor D2). This module is a
leaf — at module level it imports only the standard library, so workflow
code and the pure validators may import it freely (it must never import
``sdlc.worker``, any stage, or any other ``sdlc`` package). ``temporalio.common``
(``RetryPolicy``, plain data, for ``STORE_RETRY``) and ``temporalio.api`` are
imported lazily inside the functions that use them.
"""

from __future__ import annotations

import asyncio
import dataclasses
import enum
import logging
import os
import re
import socket
import time
from collections.abc import Iterable, Mapping
from datetime import timedelta
from typing import Any

HARNESS_QUEUE_DEFAULT = "ai-sdlc-harness"
"""The documented default harness queue name.

Used only when an operator sets ``KROKER_HARNESS_QUEUE`` to the
empty-but-on sentinel ``"default"``.
"""

HARNESS_ACTIVITIES: frozenset[str] = frozenset(
    {
        # (a) spawn a coding harness CLI
        "run_coding_task",
        "run_crew_turn",
        # (c) create/mutate/remove a run's worktree or branches
        "create_worktree",
        "merge_into_integration",
        "setup_integration_branch",
        "build_verification_branch",
        "prepare_base_worktree",
        "remove_verification_tree",
        "cleanup_run_worktrees",
        "prepare_crew",
        "checkpoint_round",
        "check_test_drift",
        "measure_code_axis",
        # (c, amended) read a run's worktree or branch state
        "read_round",
        "get_task_diff",
        "read_committed_bytes",
        "is_ancestor",
        # (b) execute repo code, or use the repo remote
        "grade_oracle",
        "triage_build_probe",
        "run_test_suite",
        "run_lint",
        "scoped_security_scan",
        "measure_coverage",
        "run_integration_checks",
        "open_pull_request",
        "deploy_apply",
        "deploy_rollback",
        "smoke_check",
    }
)
"""The 28 activity names in the harness class (research R2's rows)."""

LIGHT_QUEUE_DEFAULT = "kroker-light"
"""The default light I/O task queue name (027 T112; ADR-9 amendment)."""

LIGHT_QUEUE_ENV = "KROKER_LIGHT_QUEUE"
"""Environment variable selecting or disabling the light I/O task queue."""

LIGHT_ACTIVITIES: frozenset[str] = frozenset(
    {
        "apply_session_retention",
        "assess_risk",
        "assessment_resolve_tree",
        "attach_task_evidence",
        "build_trace_inventory",
        "cache_get",
        "cache_put",
        "calibration_verdict",
        "check_brownfield_delta",
        "classify_repo",
        "deploy_current_version",
        "discover_context",
        "discover_finalize",
        "discover_lock",
        "discover_memo_load",
        "discover_memo_store",
        "evaluate_gate",
        "export_run_artifacts",
        "finalize_benchmark_report",
        "load_blueprint",
        "load_case_assets",
        "load_crew",
        "load_diff",
        "load_dispositions",
        "load_drift_globs",
        "load_session",
        "notify",
        "paths_exist",
        "price_usage",
        "probe_repair_child",
        "publish_artifact_version",
        "read_dead_attempt_usage",
        "record_benchmark",
        "record_calibration_samples",
        "resolve_provenance",
        "risk_memo_load",
        "risk_memo_store",
        "scan_ci",
        "scan_config_infra",
        "scan_coverage",
        "scan_entrypoints",
        "scan_frontend",
        "scan_packages",
        "scan_schema",
        "scan_security_static",
        "scan_sensitivity",
        "scan_testability",
        "scan_tests_inventory",
        "set_task_authoritative",
        "summarize_cell",
        "sync_plan_tasks",
        "triage_baseline",
        "triage_dependencies",
        "triage_misconfig",
        "triage_outliers",
        "triage_resolve_commit",
        "triage_scaffold",
        "triage_secrets",
        "verify_brief_activity",
        "verify_discover_refs",
        "verify_risk_refs",
    }
)
"""The 61 activity names in the ``kroker-light`` class (``docs/data-model/queues.md``)."""

# ------------------------------------------------- eight queue classes (027 T202, FR-PLT-030)
#
# ADR-9's amendment (docs/adr.md, 2026-11-24): eight task queues, and this module the single
# authority mapping EVERY activity to exactly one queue class. The frozen map is the document
# (docs/data-model/queues.md, gate 2); tests/contracts/test_pools_equal_queue_map.py holds the
# two equal, name by name. ``HARNESS_ACTIVITIES`` stays the literal set of the sandbox class,
# under its 024 name: the queue is renamed (kroker-sandbox), the set is not.
#
# The roles' own activities carry no ``@activity.defn`` and are not in the map: the worker
# builds ``agent__<agent>__<kind>`` names at boot, and each takes its class from the role its
# agent belongs to (``roles.AGENT_ROLE``, then ``RoleConfig.queue_class``). The caller hands
# that in as ``agent_classes`` (agent name to class): this module is a leaf and reads no
# registry.


class QueueClass(enum.StrEnum):
    """The eight queue classes of ADR-9's amendment, by task-queue name.

    ``kroker-orchestrator`` is workflows only and holds no activity. ``kroker-eval`` and
    ``kroker-hidden`` are the Lab's system-zone queues: empty here until the Lab's activities are
    built (BE-7), and no role may name either for its own.
    """

    ORCHESTRATOR = "kroker-orchestrator"
    LIGHT = "kroker-light"
    LLM = "kroker-llm"
    REPO_READ = "kroker-repo-read"
    SANDBOX = "kroker-sandbox"
    MEMORY = "kroker-memory"
    EVAL = "kroker-eval"
    HIDDEN = "kroker-hidden"


ROLE_CLASSES: frozenset[QueueClass] = frozenset(
    {QueueClass.LLM, QueueClass.REPO_READ, QueueClass.SANDBOX}
)
"""The classes a role's own activities may run on: the agent and boundary zones of the queue table.
The system zone (orchestrator, light, eval, hidden) is polled by system credentials, and an
agent-zone credential cannot schedule on it (ADR-9); ``kroker-memory`` is an activity class."""

LLM_ACTIVITIES: frozenset[str] = frozenset(
    {
        "draft_constitution",
        "draft_requirements",
        "judge_artifact",
        "plan_research",
        "research_subquestion",
        "synthesize_brief",
    }
)
"""The 6 activity names in the ``kroker-llm`` class: tool-less LLM role calls."""

MEMORY_ACTIVITIES: frozenset[str] = frozenset(
    {"capture_watermark", "promote_org_learnings", "recall_snapshot", "reflect", "retain"}
)
"""The 5 activity names in the ``kroker-memory`` class: recall, retain, reflect, ingestion."""

REPO_READ_ACTIVITIES: frozenset[str] = frozenset()
"""``kroker-repo-read``, ReAct roles with read-only, commit-pinned repo tools: no activity yet."""

EVAL_ACTIVITIES: frozenset[str] = frozenset()
"""``kroker-eval``, the Lab evaluator: no activity until the Lab's (BE-7)."""

HIDDEN_ACTIVITIES: frozenset[str] = frozenset()
"""``kroker-hidden``, the hidden evaluator: no activity until the Lab's (BE-7)."""

CLASS_SETS: tuple[tuple[QueueClass, frozenset[str]], ...] = (
    (QueueClass.LIGHT, LIGHT_ACTIVITIES),
    (QueueClass.LLM, LLM_ACTIVITIES),
    (QueueClass.REPO_READ, REPO_READ_ACTIVITIES),
    (QueueClass.SANDBOX, HARNESS_ACTIVITIES),
    (QueueClass.MEMORY, MEMORY_ACTIVITIES),
    (QueueClass.EVAL, EVAL_ACTIVITIES),
    (QueueClass.HIDDEN, HIDDEN_ACTIVITIES),
)
"""Each class with the literal set of its names. The orchestrator class has none and is absent."""

AGENT_ACTIVITY_PREFIX = "agent__"
"""How the worker names a role's own activities: ``agent__<agent>__<kind>``."""


class UnknownActivity(ValueError):
    """An activity name with no queue class, or with two: this module refuses both."""


def _class_table() -> dict[str, QueueClass]:
    """Name → class, from ``CLASS_SETS``. A name in two classes refuses the module itself, so a
    worker built on it never boots: one authority cannot give two answers."""
    table: dict[str, QueueClass] = {}
    for cls, names in CLASS_SETS:
        for name in names:
            other = table.get(name)
            if other is not None and other is not cls:
                raise UnknownActivity(
                    f"{name} is in two queue classes: {other.value} and {cls.value}"
                )
            table[name] = cls
    return table


_CLASS_OF: dict[str, QueueClass] = _class_table()


def known_activities() -> frozenset[str]:
    """Every activity name this authority classes, the roles' own activities aside."""
    return frozenset(_CLASS_OF)


def class_of(activity: str, agent_classes: Mapping[str, QueueClass] | None = None) -> QueueClass:
    """The one queue class of ``activity``.

    A name in ``CLASS_SETS`` answers from the table. A role's own activity
    (``agent__<agent>__<kind>``) answers from ``agent_classes`` (agent name to class). Anything
    else raises :class:`UnknownActivity`.
    """
    cls = _CLASS_OF.get(activity)
    if cls is not None:
        return cls
    if agent_classes and activity.startswith(AGENT_ACTIVITY_PREFIX):
        matches = {
            agent_class
            for agent, agent_class in agent_classes.items()
            if activity.startswith(f"{AGENT_ACTIVITY_PREFIX}{agent}__")
        }
        if len(matches) == 1:
            return matches.pop()
        if matches:
            raise UnknownActivity(
                f"{activity}: named after agents of two queue classes, "
                f"{', '.join(sorted(c.value for c in matches))}"
            )
    raise UnknownActivity(f"{activity}: no queue class; pools.py is the authority (FR-PLT-030)")


def classification_problems(
    names: Iterable[str], agent_classes: Mapping[str, QueueClass] | None = None
) -> list[str]:
    """One line per name in ``names`` that has no class, or two: the worker's boot refusal
    (FR-PLT-030). Each line is the refusal's own message, the name first. Empty means every
    name has exactly one class, which is the only state a worker boots in.
    """
    problems: list[str] = []
    for name in names:
        try:
            class_of(name, agent_classes)
        except UnknownActivity as refused:
            problems.append(str(refused))
    return problems


# ------------------------------------------------------------- one store retry policy (027 T223)
#
# O1 (be2-owner-gate.md, signed 2026-12-18): a store-touching activity retries with initial
# interval 1 s, backoff coefficient 2, maximum interval 10 s, and at least 30 s of cumulative
# backoff before its last attempt. The intervals 1, 2, 4, 8, 10, 10 s sum to 35 s at the
# seventh attempt (25 s at the sixth), so ``maximum_attempts`` is the derived count, not a
# hand-set number — tests/test_store_retry.py recomputes the derivation from the policy's
# fields. The budget outruns a 6 s store restart (the drill's WIDE_GAP_S) with room for
# Temporal's own ~5 s boot. Known caveat, recorded for the owner: a server-side retry jitter
# could shave the nominal 35 s; the drill rows measure the budget's effect, not the arithmetic.

STORE_ACTIVITIES: frozenset[str] = frozenset(
    {
        # board store writes (BoardStore; board_host.py BOARD_ACT)
        "attach_task_evidence",
        "publish_artifact_version",
        "set_task_authoritative",
        "sync_plan_tasks",
        # board identity, dispositions and the discover/risk memo caches
        "discover_lock",
        "discover_memo_load",
        "discover_memo_store",
        "load_dispositions",
        "risk_memo_load",
        "risk_memo_store",
        # the scan memo cache (assessment/activities.py memo.load/memo.store)
        "cache_get",
        "cache_put",
        "scan_ci",
        "scan_config_infra",
        "scan_coverage",
        "scan_entrypoints",
        "scan_frontend",
        "scan_packages",
        "scan_schema",
        "scan_security_static",
        "scan_sensitivity",
        "scan_testability",
        "scan_tests_inventory",
        # the calibration ledger
        "calibration_verdict",
        "record_calibration_samples",
        # the artifact store (patches, sessions, retention deletes, run exports)
        "apply_session_retention",
        "export_run_artifacts",
        "get_task_diff",
        "load_diff",
        "load_session",
        # the benchmark record store and its report writer
        "finalize_benchmark_report",
        "record_benchmark",
        "summarize_cell",
        # the Hindsight memory store (the kroker-memory rows)
        "capture_watermark",
        "promote_org_learnings",
        "recall_snapshot",
        "reflect",
        "retain",
    }
)
"""The 38 activity names whose schedule touches the board, ledger, artifact or memory store
(``docs/data-model/queues.md``, the store-holding rows of ``kroker-light`` and
``kroker-memory``, plus the harness-class ``get_task_diff``, which claim-checks git's diff
into the artifact store). Not in the set: git/worktree and layout-file reads (``FS_ACT``'s
users), checkpoint commits (``GIT_ACT``), control-plane lookups and pure compute."""


def _store_retry() -> Any:
    """O1's one store retry policy, built fresh per call.

    ``temporalio.common.RetryPolicy`` is imported here, lazily, because this module is a
    leaf that pure modules import (``sdlc.core.models`` takes its queue-name validators
    from here, and ``sdlc.validators`` must load without temporalio in ``sys.modules``).
    ``STORE_RETRY`` is exposed through the module ``__getattr__`` below.
    """
    from temporalio.common import RetryPolicy

    return RetryPolicy(
        initial_interval=timedelta(seconds=1),
        backoff_coefficient=2.0,
        maximum_interval=timedelta(seconds=10),
        maximum_attempts=7,
    )


def __getattr__(name: str) -> Any:
    """``pools.STORE_RETRY``: the policy, built on first access (see :func:`_store_retry`)."""
    if name == "STORE_RETRY":
        return _store_retry()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


O2_HEARTBEAT = timedelta(seconds=30)
"""O2's heartbeat bound for step activities whose ``start_to_close`` exceeds 2 minutes
(``be2-owner-gate.md``). ``store_act`` stamps it on a store config only above that
threshold — a short store step keeps its own timeout, per O2's own exemption."""

_LONG_STEP = timedelta(minutes=2)


def store_act(config: Any) -> Any:
    """Make a store activity's config: the given ``ActivityConfig`` under :data:`STORE_RETRY`,
    carrying :data:`O2_HEARTBEAT` when its ``start_to_close`` exceeds 2 minutes.

    ``ActivityConfig`` is a TypedDict, so the result is a NEW dict — the input is not
    touched, and the retry policy is a fresh copy per call, so no caller can mutate the
    canonical policy through the config it holds. Queue routing stays with the caller's
    ``on_light`` / ``on_harness``: ``**pools.on_light(store_act(ACT), cfg.light_queue)``.
    Shared configs (``ACT`` serves git operations and store reads alike) must attach the
    store policy per call site, never by redefining the config: a git merge or a worktree
    create is not idempotent, and O1's budget is for stores. A heartbeat bound lands only
    on a body that actually beats — the store sites above the threshold are wrapped with
    ``harness.base.heartbeat_while`` (T224).
    """
    out = {**config, "retry_policy": _store_retry()}
    start_to_close = out.get("start_to_close_timeout")
    if isinstance(start_to_close, timedelta) and start_to_close > _LONG_STEP:
        out["heartbeat_timeout"] = O2_HEARTBEAT
    return out


_QUEUE_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,200}")


def validate_harness_queue_name(value: str | None) -> str | None:
    """Validate a ``harness_queue`` input-field value (research R1).

    The same name rule as :func:`resolve_harness_queue`, exposed for the
    eight root inputs' field validators: ``None`` passes through (routing
    off), any other value must match ``^[A-Za-z0-9._-]{1,200}$``. Pure and
    free of pydantic so the model files can wrap it however they like.
    """
    if value is None or _QUEUE_NAME_RE.fullmatch(value) is not None:
        return value
    raise ValueError(
        "harness_queue must match ^[A-Za-z0-9._-]{1,200}$ "
        f"(got {value!r}); unset it for single-pool routing-off"
    )


def validate_light_queue_name(value: str | None) -> str | None:
    """Validate a ``light_queue`` input-field value (027 T112)."""
    if value is None or _QUEUE_NAME_RE.fullmatch(value) is not None:
        return value
    raise ValueError(
        "light_queue must match ^[A-Za-z0-9._-]{1,200}$ "
        f"(got {value!r}); unset it to run light activities on the workflow queue"
    )


class PoolMode(enum.StrEnum):
    """Which pool(s) a worker process hosts (research R5)."""

    ALL = "all"
    CORE = "core"
    HARNESS = "harness"


def on_harness(opts: Mapping[str, Any], queue: str | None) -> dict[str, Any]:
    """Copy ``opts`` for an activity call, routed to ``queue`` when set.

    Returns ``dict(opts)`` unchanged when ``queue`` is falsy, so with
    routing off no ``task_queue`` key reaches the SDK and the command is
    byte-identical to today's. With routing on, splat the result into the
    call: ``workflow.execute_activity(fn, **on_harness(opts, q))``.
    """
    if not queue:
        return dict(opts)
    return {**opts, "task_queue": queue}


def on_light(opts: Mapping[str, Any], queue: str | None) -> dict[str, Any]:
    """Copy ``opts`` for a light activity call, routed to ``queue`` when set (027 T112).

    Exact twin of :func:`on_harness`: when ``queue`` is ``None`` or ``""`` (running
    pre-split workflows, demo runs, or ``KROKER_LIGHT_QUEUE=off``), returns
    ``dict(opts)`` unchanged with no ``task_queue`` key so the activity stays on
    the workflow's own queue.
    """
    if not queue:
        return dict(opts)
    return {**opts, "task_queue": queue}


def resolve_light_queue(
    env: Mapping[str, str] | None = None,
) -> str | None:
    """Resolve ``KROKER_LIGHT_QUEUE`` from ``env`` (default: ``os.environ``; 027 T112).

    Unset, blank, or the exact sentinel ``"default"`` resolves to
    :data:`LIGHT_QUEUE_DEFAULT` (``"kroker-light"``). The exact sentinel ``"off"``
    disables light routing (``None``). Any other value must match
    ``^[A-Za-z0-9._-]{1,200}$`` (no trimming), else :class:`ValueError`.
    """
    raw = (os.environ if env is None else env).get(LIGHT_QUEUE_ENV)
    if raw is None or raw.strip() == "" or raw == "default":
        return LIGHT_QUEUE_DEFAULT
    if raw == "off":
        return None
    if _QUEUE_NAME_RE.fullmatch(raw) is None:
        raise ValueError(
            f"{LIGHT_QUEUE_ENV} must match ^[A-Za-z0-9._-]{{1,200}}$ "
            f"(got {raw!r}); use 'off' to disable light routing or a valid "
            f"queue name (default: {LIGHT_QUEUE_DEFAULT!r})"
        )
    return raw


def resolve_harness_queue(
    env: Mapping[str, str] | None = None,
) -> str | None:
    """Resolve ``KROKER_HARNESS_QUEUE`` from ``env`` (default: ``os.environ``).

    Unset or blank means single pool, routing off (``None``). The exact
    value ``"default"`` maps to :data:`HARNESS_QUEUE_DEFAULT`. Any other
    value must match ``^[A-Za-z0-9._-]{1,200}$`` (no trimming), else
    :class:`ValueError`.
    """
    raw = (os.environ if env is None else env).get("KROKER_HARNESS_QUEUE")
    if raw is None or raw.strip() == "":
        return None
    if raw == "default":
        return HARNESS_QUEUE_DEFAULT
    if _QUEUE_NAME_RE.fullmatch(raw) is None:
        raise ValueError(
            "KROKER_HARNESS_QUEUE must match ^[A-Za-z0-9._-]{1,200}$ "
            f"(got {raw!r}); unset it for single-pool routing-off, or use a "
            'valid queue name (the sentinel "default" means '
            f"{HARNESS_QUEUE_DEFAULT!r})"
        )
    return raw


# ----------------------------------------------------------------- boot plan
#
# The unit-testable core of ``worker.main``'s pool selection (research R5;
# the truth table in data-model.md is normative).


@dataclasses.dataclass(frozen=True)
class PoolBootPlan:
    """Which workers a process should build, per the R5 truth table."""

    core_worker: bool
    harness_worker: bool
    janitor: bool
    cap: int | None
    queue: str | None


def pool_identity(pool: str) -> str:
    """The worker-boot G-3 identity: ``<pool>@<hostname>:<pid>``."""
    return f"{pool}@{socket.gethostname()}:{os.getpid()}"


def pool_boot_plan(
    mode: PoolMode | str,
    queue: str | None,
    cap: int | None,
) -> PoolBootPlan:
    """Validate the R5 refusals and lay out the workers to build.

    Refusals raise :class:`ValueError` naming the environment variable at
    fault and the fix, mirroring worker-boot contract G-2 (the message is
    what ``worker.main`` exits with, before connecting to Temporal).
    """
    if cap is not None and cap < 1:
        raise ValueError(
            f"KROKER_HARNESS_CAP must be an integer >= 1 (got {cap}); unset it for the SDK default"
        )
    m = PoolMode(mode)
    if m is PoolMode.ALL:
        if queue is None:
            if cap is not None:
                raise ValueError(
                    "KROKER_HARNESS_CAP is set without KROKER_HARNESS_QUEUE; "
                    "a cap only applies to the harness worker, which needs "
                    "a queue — set KROKER_HARNESS_QUEUE or unset the cap"
                )
            # Today, exactly: one worker on the core queue, janitor on.
            return PoolBootPlan(True, False, True, cap=None, queue=None)
        return PoolBootPlan(True, True, True, cap=cap, queue=queue)
    if queue is None:
        raise ValueError(
            f"KROKER_WORKER_POOL={m.value} needs KROKER_HARNESS_QUEUE to "
            "name the harness queue — set it (or use "
            f'{HARNESS_QUEUE_DEFAULT!r} via the sentinel "default")'
        )
    if m is PoolMode.CORE:
        if cap is not None:
            logging.getLogger(__name__).warning(
                "KROKER_HARNESS_CAP=%s is ignored in core mode: the cap "
                "limits the harness worker only (unset it to silence this)",
                cap,
            )
        return PoolBootPlan(True, False, False, cap=None, queue=queue)
    # PoolMode.HARNESS
    return PoolBootPlan(False, True, True, cap=cap, queue=queue)


def boot_plan_from_env(env: Mapping[str, str] | None = None) -> PoolBootPlan:
    """Read the three pool variables from ``env`` (default: ``os.environ``).

    An explicitly passed empty mapping means "no variables" and never
    falls back to the process environment. Blank values mean unset
    (``KROKER_WORKER_POOL=''`` is the default ``all``), consistent with
    the queue variable's blank handling.
    """
    source = os.environ if env is None else env
    raw_pool = source.get("KROKER_WORKER_POOL")
    if raw_pool is None or raw_pool.strip() == "":
        mode: PoolMode | str = PoolMode.ALL
    else:
        try:
            mode = PoolMode(raw_pool)
        except ValueError as exc:
            raise ValueError(
                f"KROKER_WORKER_POOL must be exactly one of all|core|harness (got {raw_pool!r})"
            ) from exc
    queue = resolve_harness_queue(source)
    return pool_boot_plan(mode, queue, _cap_from_env(source))


def _cap_from_env(source: Mapping[str, str]) -> int | None:
    """``KROKER_HARNESS_CAP`` as an integer, or ``None`` when unset or blank (027 T203: read out of
    :func:`boot_plan_from_env` so that both topologies parse it, and refuse it, the same way)."""
    raw_cap = source.get("KROKER_HARNESS_CAP")
    if raw_cap is None or raw_cap.strip() == "":
        return None
    try:
        return int(raw_cap)
    except ValueError as exc:
        raise ValueError(f"KROKER_HARNESS_CAP must be an integer >= 1 (got {raw_cap!r})") from exc


# ------------------------------------------------------------ poller check (R6)
#
# Start paths refuse to launch when routing is on and the harness queue has
# no fresh poller: a run whose harness activities queue forever is the F1
# failure the fail-fast exists to prevent.


class HarnessQueueUnpolled(RuntimeError):
    """No worker has polled the harness task queue within the freshness window."""


class HarnessQueueUndescribable(HarnessQueueUnpolled):
    """Temporal did not answer the question at all — the queue's pollers are unknown, not absent
    (027 T203: the doctor's row says which of the two it saw)."""


async def require_harness_poller(
    client: Any,
    queue: str,
    *,
    freshness_s: float = 90,
    timeout_s: float = 5,
) -> int:
    """Return the number of fresh pollers on ``queue``; raise if none.

    :class:`HarnessQueueUnpolled` is raised unless at least one worker
    polled ``queue`` within ``freshness_s`` of now. Asks the activity task
    queue for its pollers via DescribeTaskQueue. The temporalio.api
    imports stay inside the function so importing this leaf stays cheap
    for workflow code (data-model: stdlib + temporalio.api).
    """
    from temporalio.api.enums.v1 import TaskQueueType
    from temporalio.api.taskqueue.v1 import TaskQueue
    from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest

    request = DescribeTaskQueueRequest(
        namespace=client.namespace,
        task_queue=TaskQueue(name=queue),
        task_queue_type=TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY,
    )
    try:
        response = await asyncio.wait_for(
            client.workflow_service.describe_task_queue(request), timeout_s
        )
    except TimeoutError as exc:
        raise HarnessQueueUndescribable(
            f"task queue {queue!r} could not be described within {timeout_s}s — "
            "start a harness worker with KROKER_WORKER_POOL=harness "
            f"(and KROKER_HARNESS_QUEUE={queue!r})"
        ) from exc
    now = time.time()
    fresh = 0
    for poller in response.pollers:
        last = poller.last_access_time
        accessed = last.seconds + last.nanos / 1e9
        if now - accessed <= freshness_s:
            fresh += 1
    if fresh == 0:
        raise HarnessQueueUnpolled(
            f"task queue {queue!r} has no harness worker poller fresher than "
            f"{freshness_s}s — start one with KROKER_WORKER_POOL=harness "
            f"(and KROKER_HARNESS_QUEUE={queue!r})"
        )
    return fresh


# ------------------------------------------- worker processes and the drain (027 T203, FR-PLT-031)
#
# "A queue is not a process" (ADR-9's amendment, docs/adr.md; concept §14.4): eight queue classes,
# and five worker processes to poll them. KROKER_WORKER_PROCESS names the process a boot hosts. The
# pool variables of 024 (KROKER_WORKER_POOL, the harness queue and its cap) stay the other topology,
# the one in use until routing is on by default (T220); a boot names one topology, never both.
#
# Renaming ai-sdlc drains, it does not cut over: a process keeps an old queue served until the last
# run that can reach it closes. A queue's runs left are the open runs started on it, counted by the
# server's visibility. No run is ever started on an activity queue: the runs left on
# ai-sdlc-harness are the open runs started on ai-sdlc, the only runs that schedule on it — so a
# count that took the harness queue alone would read zero at boot and strand every old run at its
# first harness activity. An old queue is served while a run is left. A count Temporal did not
# answer changes nothing: a serving drain stays, a stopped one stays stopped.
#
# The rule rests on an obligation, and T220 inherits it: "a run that can schedule on an old queue
# is a run started on ai-sdlc" holds while new runs start there. When new runs move to
# kroker-orchestrator, a run carrying harness_queue or light_queue = an old name must be made
# impossible (call sites stop honouring them, start paths stop stamping them) or counted here —
# or such a run strands once the ai-sdlc count reaches zero.

PROCESS_ENV = "KROKER_WORKER_PROCESS"
"""Environment variable naming the worker process to boot (027 T203): core, repo-read, sandbox,
eval or hidden. Unset or blank, the boot is the pool topology of 024."""


class ProcessKind(enum.StrEnum):
    """The five worker processes of ADR-9's amendment, by the name of the compose service they
    are (``worker-<kind>``)."""

    CORE = "core"
    REPO_READ = "repo-read"
    SANDBOX = "sandbox"
    EVAL = "eval"
    HIDDEN = "hidden"


OLD_CORE_QUEUE = "ai-sdlc"
"""The queue every run starts on until routing is on by default, and the old core queue the drain
keeps served after. Today it is ``task_queue.TASK_QUEUE`` under its second name — the drain cannot
import it (this module is a leaf) and the start paths must not import the drain — and
``tests/test_pools_drain.py`` holds the two equal until T220 moves new runs to
``kroker-orchestrator``."""


PROCESS_QUEUES: Mapping[ProcessKind, tuple[QueueClass, ...]] = {
    ProcessKind.CORE: (
        QueueClass.ORCHESTRATOR,
        QueueClass.LIGHT,
        QueueClass.LLM,
        QueueClass.MEMORY,
    ),
    ProcessKind.REPO_READ: (QueueClass.REPO_READ,),
    ProcessKind.SANDBOX: (QueueClass.SANDBOX,),
    ProcessKind.EVAL: (QueueClass.EVAL,),
    ProcessKind.HIDDEN: (QueueClass.HIDDEN,),
}
"""Which classes each process polls. ``core`` is the one-node shape of the concept's diagram
(orchestrator, light, llm and memory in one process; splitting it is a scaling step, not a design
change); the system zone's two queues are polled by their own processes, with their own credentials.
Every class is polled by exactly one kind of process."""


@dataclasses.dataclass(frozen=True)
class ProcessBootPlan:
    """What a worker process boots: the classes it polls, the old queues it keeps served (the
    drain), the cap and whether it runs the janitor."""

    kind: ProcessKind
    queues: tuple[QueueClass, ...]
    drains: tuple[str, ...]
    cap: int | None
    janitor: bool


def process_boot_plan(
    kind: ProcessKind | str,
    *,
    cap: int | None = None,
    harness_queue: str = HARNESS_QUEUE_DEFAULT,
) -> ProcessBootPlan:
    """Lay out one worker process; the refusals raise :class:`ValueError` naming the variable at
    fault and the fix (worker-boot G-2).

    ``harness_queue`` is the old harness queue this install routed to, which the ``sandbox`` process
    keeps served; named as the sandbox class itself (``kroker-sandbox``) there is nothing to drain.
    It may not name a queue another process polls: two pollers with different activities on one
    queue hand tasks to a worker that cannot run them. ``cap`` (``KROKER_HARNESS_CAP``) limits the
    ``sandbox`` process alone and is ignored, with a warning, elsewhere — as in the pool topology's
    ``core`` mode. The janitor runs in ``sandbox`` alone: it mutates worktrees.
    """
    if cap is not None and cap < 1:
        raise ValueError(
            f"KROKER_HARNESS_CAP must be an integer >= 1 (got {cap}); unset it for the SDK default"
        )
    process = ProcessKind(kind)
    if not _QUEUE_NAME_RE.fullmatch(harness_queue):
        raise ValueError(
            f"KROKER_HARNESS_QUEUE must match ^[A-Za-z0-9._-]{{1,200}}$ (got {harness_queue!r})"
        )
    polled_elsewhere = {c.value for c in QueueClass if c is not QueueClass.SANDBOX}
    polled_elsewhere.add(OLD_CORE_QUEUE)
    if harness_queue in polled_elsewhere:
        raise ValueError(
            f"KROKER_HARNESS_QUEUE={harness_queue!r} names a queue another process polls — "
            "name the old harness queue this install routed to "
            f"({HARNESS_QUEUE_DEFAULT!r} when it is unset), or {QueueClass.SANDBOX.value!r} "
            "when there is none to drain"
        )
    if cap is not None and process is not ProcessKind.SANDBOX:
        logging.getLogger(__name__).warning(
            "KROKER_HARNESS_CAP=%s is ignored in the %s process: the cap limits the sandbox "
            "process alone (unset it to silence this)",
            cap,
            process.value,
        )
    drains: tuple[str, ...] = ()
    if process is ProcessKind.CORE:
        drains = (OLD_CORE_QUEUE,)
    elif process is ProcessKind.SANDBOX and harness_queue != QueueClass.SANDBOX.value:
        drains = (harness_queue,)
    return ProcessBootPlan(
        kind=process,
        queues=PROCESS_QUEUES[process],
        drains=drains,
        cap=cap if process is ProcessKind.SANDBOX else None,
        janitor=process is ProcessKind.SANDBOX,
    )


def old_harness_queue(env: Mapping[str, str] | None = None) -> str:
    """The old harness queue this install routed to: ``KROKER_HARNESS_QUEUE``, and
    :data:`HARNESS_QUEUE_DEFAULT` when it is unset or blank."""
    return resolve_harness_queue(env) or HARNESS_QUEUE_DEFAULT


def old_queues(harness_queue: str = HARNESS_QUEUE_DEFAULT) -> tuple[str, ...]:
    """The queues the rename leaves behind, served by the drain: the old core queue, then the old
    harness queue this install routed to. A harness queue that is the sandbox class itself is not
    an old queue — that install never had one."""
    if not _QUEUE_NAME_RE.fullmatch(harness_queue):
        raise ValueError(f"not a task queue name: {harness_queue!r}")
    if harness_queue in (OLD_CORE_QUEUE, QueueClass.SANDBOX.value):
        return (OLD_CORE_QUEUE,)
    return (OLD_CORE_QUEUE, harness_queue)


def process_plan_from_env(env: Mapping[str, str] | None = None) -> ProcessBootPlan | None:
    """The process topology's plan when ``KROKER_WORKER_PROCESS`` names a process, else ``None``.

    Reads ``env`` (default: ``os.environ``); an explicitly passed empty mapping means "no
    variables" and never falls back to the process environment; a blank value means unset. Beside
    a process, ``KROKER_WORKER_POOL`` is refused (two topologies named) and so is a
    ``KROKER_LIGHT_QUEUE`` other than blank or ``default``: a process polls ``kroker-light``, the
    class, and a renamed light queue would be stamped by the start paths and polled by nobody.
    """
    source = os.environ if env is None else env
    raw = source.get(PROCESS_ENV)
    if raw is None or raw.strip() == "":
        return None
    try:
        kind = ProcessKind(raw)
    except ValueError as exc:
        raise ValueError(
            f"{PROCESS_ENV} must be exactly one of "
            f"{'|'.join(k.value for k in ProcessKind)} (got {raw!r}); "
            "unset it for the pool topology"
        ) from exc
    pool = source.get("KROKER_WORKER_POOL")
    if pool is not None and pool.strip() != "":
        raise ValueError(
            f"{PROCESS_ENV}={raw} and KROKER_WORKER_POOL={pool} name two topologies: a worker "
            "process replaces the pool mode — unset KROKER_WORKER_POOL"
        )
    light = source.get(LIGHT_QUEUE_ENV)
    if light is not None and light.strip() != "" and light != "default":
        raise ValueError(
            f"{LIGHT_QUEUE_ENV}={light}: a worker process polls {LIGHT_QUEUE_DEFAULT}, the class "
            "— unset it or use 'default'"
        )
    return process_boot_plan(
        kind, cap=_cap_from_env(source), harness_queue=old_harness_queue(source)
    )


def boot_from_env(env: Mapping[str, str] | None = None) -> PoolBootPlan | ProcessBootPlan:
    """The plan a worker boots on: the process topology when ``KROKER_WORKER_PROCESS`` names a
    process, else the pool topology of 024. The one reader ``worker.main`` and the doctor's row
    share, so the two never disagree on which topology is in use."""
    process = process_plan_from_env(env)
    return process if process is not None else boot_plan_from_env(env)


# -------------------------------------------------------------------------- the drain's rule

DRAIN_INTERVAL_S = 60.0
"""How often a process with an old queue to serve asks Temporal how many runs are left on it. The
drain is served from boot, before the first count; the count only ends it, or restarts it."""

COUNT_TIMEOUT_S = 5.0
"""How long one count may take before it is taken as unknown."""


def runs_left_query(queue: str) -> str:
    """The visibility query whose count is the open runs started on ``queue``. A name that could
    break the query is refused; every name that reaches here already passed the queue-name rule."""
    if not _QUEUE_NAME_RE.fullmatch(queue):
        raise ValueError(f"not a task queue name: {queue!r}")
    return f'ExecutionStatus = "Running" AND TaskQueue = "{queue}"'


@dataclasses.dataclass(frozen=True)
class RunsLeft:
    """What one count said of an old queue: ``left`` is the larger of the open runs started on the
    queue and the open runs started on the old core queue, or ``None`` when Temporal did not answer
    (``problem`` then names the queue that failed and the error)."""

    queue: str
    left: int | None
    problem: str = ""


def drain_actions(
    counts: Mapping[str, RunsLeft], *, serving: Iterable[str]
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """``(to_start, to_stop)`` among ``counts``' queues, given those serving now; each in the order
    of ``counts``. A serving drain stops at zero and a stopped one starts above zero; a count
    Temporal did not answer changes nothing — the last answer stands. (Restarting into an outage
    would build a Worker that cannot validate, and its death would end the whole process.)"""
    serving = set(serving)
    start = tuple(
        c.queue
        for c in counts.values()
        if c.left is not None and c.left > 0 and c.queue not in serving
    )
    stop = tuple(c.queue for c in counts.values() if c.left == 0 and c.queue in serving)
    return start, stop


async def count_runs_left(
    client: Any, queues: Iterable[str], *, timeout_s: float = COUNT_TIMEOUT_S
) -> dict[str, RunsLeft]:
    """Count the runs left on each old queue in ``queues``, by :func:`runs_left_query`.

    One count per queue, and one for the old core queue (counted once, whoever asks): an old
    queue's runs left are the larger of its own and the old core queue's. Never raises — a count is
    a question, and an unanswered one is reported (:attr:`RunsLeft.problem`), so that the caller
    keeps serving instead of cutting over on an unknown.
    """
    own: dict[str, int | None] = {}
    problems: dict[str, str] = {}
    for queue in dict.fromkeys([OLD_CORE_QUEUE, *queues]):
        try:
            counted = await asyncio.wait_for(
                client.count_workflows(runs_left_query(queue)), timeout_s
            )
            own[queue] = int(counted.count)
        except TimeoutError:
            own[queue] = None
            problems[queue] = f"no answer within {timeout_s:g}s"
        except Exception as exc:  # reported, never raised: see the docstring
            own[queue] = None
            problems[queue] = f"{type(exc).__name__}: {exc}"
    left: dict[str, RunsLeft] = {}
    for queue in dict.fromkeys(queues):
        started_here, started_on_core = own[queue], own[OLD_CORE_QUEUE]
        if started_here is None or started_on_core is None:
            failed = queue if started_here is None else OLD_CORE_QUEUE
            left[queue] = RunsLeft(queue, None, f"{failed}: {problems[failed]}")
        else:
            left[queue] = RunsLeft(queue, max(started_here, started_on_core))
    return left
