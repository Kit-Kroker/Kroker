"""Worker entrypoint.

Registers the GraphWorkflow (020 deleted the legacy pipeline workflow), plain activities, and the
durable activities the TemporalDurability capability generates for each Pydantic AI agent (model
requests, tool calls), on the pool topology of 024 or — since 027 T203, by ``KROKER_WORKER_PROCESS``
— on one of the five worker processes, which keep the old queues served until their last run
closes. Uses the Pydantic data converter so pipeline models serialize cleanly through Temporal.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from dotenv import load_dotenv

load_dotenv()  # read .env in CWD — shell-neutral, works on any OS

from pydantic_ai.durable_exec.temporal import TemporalDurability
from temporalio.client import Client
from temporalio.worker import Worker

from sdlc.converter import sdlc_data_converter
from sdlc.profile import check_prod_stores
from sdlc.sandbox.policy import check_sandbox_tier, egress_rules
from sdlc.temporal_tls import tls_from_env

from .agents.loader import load_registry, validate_registry
from .agents.payload_guard import has_payload_guard
from .agents.roles import ALL_TEMPORAL_AGENTS
from .agents.runner import SdlcPydanticAIPlugin
from .artifacts.read import load_diff, load_session
from .artifacts.retention import apply_session_retention
from .assessment.activities import (
    assess_risk,
    assessment_resolve_tree,
    discover_context,
    discover_finalize,
    discover_lock,
    discover_memo_load,
    discover_memo_store,
    load_blueprint,
    load_dispositions,
    risk_memo_load,
    risk_memo_store,
    scan_ci,
    scan_config_infra,
    scan_coverage,
    scan_entrypoints,
    scan_frontend,
    scan_packages,
    scan_schema,
    scan_security_static,
    scan_sensitivity,
    scan_testability,
    scan_tests_inventory,
    verify_discover_refs,
    verify_risk_refs,
)
from .benchmarks.axis import measure_code_axis
from .benchmarks.cell import summarize_cell
from .benchmarks.judge import judge_artifact, load_case_assets
from .benchmarks.oracle import grade_oracle
from .benchmarks.provenance import resolve_provenance
from .benchmarks.recorder import record_benchmark
from .benchmarks.report import finalize_benchmark_report
from .benchmarks.workflow import BenchmarkWorkflow
from .board.activities import (
    attach_task_evidence,
    publish_artifact_version,
    set_task_authoritative,
    sync_plan_tasks,
)
from .board.store import check_board_config
from .calibration.activities import calibration_verdict, record_calibration_samples
from .capability.store import check_ledger_config
from .crew.activities import (
    checkpoint_round,
    load_crew,
    prepare_crew,
    read_round,
    run_crew_turn,
)
from .crew.loader import validate_crew_clis
from .harness.registry import check_harness_versions
from .maintenance.activities import probe_repair_child
from .memoization.activities import cache_get, cache_put
from .memory.activities import (
    capture_watermark,
    promote_org_learnings,
    recall_snapshot,
    reflect,
    retain,
)
from .notify.activities import notify
from .observability.activities import export_run_artifacts
from .observability.logging import (
    configure_logging,
    resolve_log_format,
    resolve_log_level,
)
from .observability.tracing import (
    build_worker_runtime,
    configure_tracing,
    resolve_metrics_bind,
    temporal_interceptors,
)
from .pools import (
    HARNESS_ACTIVITIES,
    LIGHT_ACTIVITIES,
    LIGHT_QUEUE_DEFAULT,
    OLD_CORE_QUEUE,
    PoolBootPlan,
    ProcessBootPlan,
    ProcessKind,
    QueueClass,
    boot_from_env,
    pool_identity,
    resolve_light_queue,
)
from .pricing import price_usage
from .stages import STAGE_MODULES
from .storage.payload_offload import check_payload_offload_config
from .task_queue import TASK_QUEUE  # noqa: F401 -- re-export
from .triage.activities import (
    triage_baseline,
    triage_build_probe,
    triage_dependencies,
    triage_misconfig,
    triage_outliers,
    triage_resolve_commit,
    triage_scaffold,
    triage_secrets,
)
from .validators.activities import paths_exist
from .vcs import (
    build_verification_branch,
    check_test_drift,
    cleanup_run_worktrees,
    create_worktree,
    get_task_diff,
    is_ancestor,
    merge_into_integration,
    prepare_base_worktree,
    read_committed_bytes,
    remove_verification_tree,
    setup_integration_branch,
)
from .vcs.janitor import worktree_janitor
from .workflows.assessment import AssessmentWorkflow
from .workflows.crew import CrewTaskWorkflow
from .workflows.deployment import DeploymentWorkflow
from .workflows.graph import GraphWorkflow
from .workflows.maintenance import MaintenanceKickWorkflow, MaintenanceWorkflow
from .workflows.reflect import ReflectWorkflow
from .workflows.tidyup import TidyUpWorkflow
from .workflows.triage import TriageWorkflow


def get_worker_activities() -> Sequence[Callable[..., Any]]:
    """Compose all activities registered on the Temporal worker.

    Combines vertical slice activities from STAGE_MODULES, horizontal domain
    activities, and the durable activities each agent's TemporalDurability
    capability registers (003: via the agent's own registration surface —
    `from_agent(a)` is the bound handle whose activities these are; no
    hand-maintained name list, FR-007).
    """
    stage_activities = [act for mod in STAGE_MODULES for act in mod.ACTIVITIES]
    agent_activities: list[Callable[..., Any]] = []
    for agent in ALL_TEMPORAL_AGENTS:
        durability = TemporalDurability.from_agent(agent)
        if durability is None:
            # Unreachable while roles.py builds every agent through the
            # loader's durability factory (whose fail-closed checks would
            # have rejected a capability-free agent first); kept explicit so
            # a future agent that skips the factory still fails HERE, at
            # boot, naming the agent — not mid-run as an unregistered
            # activity type.
            raise RuntimeError(
                f"agent '{agent.name}' has no TemporalDurability capability; "
                f"build it through build_agents(durability_factory=...)"
            )
        # 007 T005 (D3): a durable agent without the proposer payload guard
        # is a partial guard described as complete (FR-002) — same boot-time
        # refusal as the durability check above, so a future agent that
        # skips the loader's list fails HERE, naming the agent, not mid-run
        # as an oversized payload left to the workflow engine.
        if not has_payload_guard(agent):
            raise RuntimeError(
                f"agent '{agent.name}' has no ProposerPayloadGuard capability; "
                f"build it through build_agents(durability_factory=...)"
            )
        agent_activities.extend(durability.temporal_activities)
    return [
        *stage_activities,
        create_worktree,
        cleanup_run_worktrees,
        setup_integration_branch,
        merge_into_integration,
        build_verification_branch,
        prepare_base_worktree,
        # 023b (T014): the maintenance loop's client-side probe and the two
        # read-only/tidy-up verification activities (R2/R4/R8).
        probe_repair_child,
        is_ancestor,
        remove_verification_tree,
        prepare_crew,
        run_crew_turn,
        read_round,
        checkpoint_round,
        load_crew,
        read_committed_bytes,
        get_task_diff,
        # 024 T005 (R2 latent defect): vcs.ACTIVITIES has always listed
        # check_test_drift and code/step.py schedules it, but it was never
        # registered here — a containment-on repair attempt would schedule
        # an activity no worker serves. Registered, in the harness class.
        check_test_drift,
        paths_exist,
        record_benchmark,
        judge_artifact,
        load_case_assets,
        finalize_benchmark_report,
        grade_oracle,
        measure_code_axis,
        summarize_cell,
        resolve_provenance,
        recall_snapshot,
        retain,
        capture_watermark,
        reflect,
        promote_org_learnings,
        cache_get,
        cache_put,
        record_calibration_samples,
        calibration_verdict,
        export_run_artifacts,
        notify,
        price_usage,
        apply_session_retention,
        load_session,
        load_diff,
        publish_artifact_version,
        sync_plan_tasks,
        set_task_authoritative,
        attach_task_evidence,
        triage_baseline,
        triage_secrets,
        triage_build_probe,
        triage_dependencies,
        triage_scaffold,
        triage_misconfig,
        triage_outliers,
        triage_resolve_commit,
        assessment_resolve_tree,
        discover_context,
        discover_finalize,
        discover_lock,
        discover_memo_load,
        discover_memo_store,
        load_blueprint,
        scan_packages,
        scan_schema,
        scan_entrypoints,
        scan_frontend,
        scan_security_static,
        scan_config_infra,
        scan_sensitivity,
        scan_tests_inventory,
        scan_coverage,
        scan_testability,
        scan_ci,
        verify_discover_refs,
        assess_risk,
        load_dispositions,
        risk_memo_load,
        risk_memo_store,
        verify_risk_refs,
        *agent_activities,
    ]


def core_activities() -> list[Callable[..., Any]]:
    """The registered activities in the core class (024 T007).

    Everything ``get_worker_activities()`` registers whose defn name is not
    in ``pools.HARNESS_ACTIVITIES`` — order preserved.
    """
    return [
        act
        for act in get_worker_activities()
        if getattr(act, "__temporal_activity_definition").name not in HARNESS_ACTIVITIES
    ]


def harness_activities() -> list[Callable[..., Any]]:
    """The registered activities in the harness class (024 T007).

    The ``HARNESS_ACTIVITIES`` subset of ``get_worker_activities()``,
    order preserved — the classification test pins that every harness
    name is registered, so this never silently drops one.
    """
    return [
        act
        for act in get_worker_activities()
        if getattr(act, "__temporal_activity_definition").name in HARNESS_ACTIVITIES
    ]


def light_activities() -> list[Callable[..., Any]]:
    """The registered activities in the ``kroker-light`` class (027 T112).

    The ``LIGHT_ACTIVITIES`` subset of ``get_worker_activities()``,
    order preserved (61 activities; subset of ``core_activities()`` so
    ``ai-sdlc`` keeps draining pre-split workflows).
    """
    return [
        act
        for act in get_worker_activities()
        if getattr(act, "__temporal_activity_definition").name in LIGHT_ACTIVITIES
    ]


def graph_boot_problems() -> list[str]:
    """E-72 D2 / E-74 D14: the registry self-check plus handler coverage, at boot."""
    from .graph.node_types import NODE_TYPES, check_node_types
    from .workflows.graph_catalog import NOT_EXECUTABLE
    from .workflows.graph_nodes import HANDLERS

    problems = list(check_node_types())
    expected = sorted(NODE_TYPES)
    covered = sorted({*HANDLERS, *NOT_EXECUTABLE})
    if expected != covered:
        problems.append(f"handler coverage mismatch: registry {expected} vs handled {covered}")
    return problems


def pool_boot_problems() -> list[str]:
    """027 T202 (FR-PLT-030): every activity this worker registers has exactly one queue class.

    ``pools.py`` is the authority: a table name answers from the class sets, a role's own
    ``agent__<agent>__<kind>`` from the role its agent belongs to (``roles.AGENT_ROLE``, then the
    role's ``queue_class``), and anything else is a problem. One line per name without a class,
    and one per Temporal agent with no role behind it; empty is the only state a worker boots in.
    """
    from .pools import classification_problems

    names = [getattr(act, "__temporal_activity_definition").name for act in get_worker_activities()]
    return [*agents_without_role(), *classification_problems(names, agent_class_map())]


def agent_class_map() -> dict[str, QueueClass]:
    """Each Temporal agent's name → the queue class of its registry role, from ``roles.AGENT_ROLE``
    and the role's ``queue_class`` (027 T202): how a role's own ``agent__<agent>__<kind>``
    activities take their class."""
    from .agents.loader import load_registry
    from .agents.roles import AGENT_ROLE, ALL_TEMPORAL_AGENTS

    roles = load_registry()
    return {
        agent.name: QueueClass(roles[AGENT_ROLE[agent.name]].queue_class)
        for agent in ALL_TEMPORAL_AGENTS
        if agent.name in AGENT_ROLE
    }


def agents_without_role() -> list[str]:
    """One refusal line per Temporal agent with no registry role behind it."""
    from .agents.roles import AGENT_ROLE, ALL_TEMPORAL_AGENTS

    return [
        f"{agent.name}: a Temporal agent with no registry role behind it (roles.AGENT_ROLE)"
        for agent in ALL_TEMPORAL_AGENTS
        if agent.name not in AGENT_ROLE
    ]


def activities_of_class(
    cls: QueueClass,
    agent_classes: Mapping[str, QueueClass] | None = None,
    *,
    activities: Sequence[Callable[..., Any]] | None = None,
) -> list[Callable[..., Any]]:
    """The registered activities of one queue class (027 T203): the names ``pools`` tables to it,
    and the roles' own ``agent__<agent>__<kind>`` activities of the agents whose role runs on it —
    order preserved, so the class workers of the five processes partition the registration. The
    orchestrator class holds none: workflows only. An activity with no class raises here as it
    refuses the boot (``pool_boot_problems``). ``activities`` is the registration to partition
    (default: ``get_worker_activities()``), so a boot that asks for several classes computes it
    once."""
    from .pools import class_of

    classes = agent_class_map() if agent_classes is None else agent_classes
    registered = get_worker_activities() if activities is None else activities
    return [
        act
        for act in registered
        if class_of(getattr(act, "__temporal_activity_definition").name, classes) is cls
    ]


def _early_core_process_problem(plan: PoolBootPlan | ProcessBootPlan) -> str | None:
    """What a ``core`` process must hear while new runs still start on the old core queue, i.e.
    until routing is on by default (T220) moves them to ``kroker-orchestrator``.

    Such a run is served by the core process's drain worker, which registers every activity: its
    sandbox-class ones — a coding CLI, repo code — run in this process. Under ``prod`` that is
    refused: there the harness pool is kept apart precisely because it holds no database login
    (027 T113), and the core process holds the system one. Elsewhere it is a warning: the dev
    stack's single pool always ran everything. Delete this with the equality it tests.
    """
    from .profile import PROD, profile

    if not isinstance(plan, ProcessBootPlan) or plan.kind is not ProcessKind.CORE:
        return None
    if TASK_QUEUE != OLD_CORE_QUEUE:
        return None
    told = (
        f"new runs still start on {OLD_CORE_QUEUE!r}, and the core process's drain worker serves "
        "them with every activity registered, its sandbox-class ones included"
    )
    if profile() == PROD:
        return (
            f"KROKER_WORKER_PROCESS=core under the {PROD} profile: {told} — with this process's "
            "system login. Keep the pool topology until routing is on by default (T220)."
        )
    logging.getLogger(__name__).warning("KROKER_WORKER_PROCESS=core: %s", told)
    return None


def _opens_stores(plan: PoolBootPlan | ProcessBootPlan) -> bool:
    """Whether this worker registers activities that open the board or a ledger (027 T106, T113):
    the core pool, or the core process. The store checks follow the plan."""
    if isinstance(plan, ProcessBootPlan):
        return plan.kind is ProcessKind.CORE
    return plan.core_worker


_ALL_WORKFLOWS = [
    GraphWorkflow,
    BenchmarkWorkflow,
    ReflectWorkflow,
    DeploymentWorkflow,
    TriageWorkflow,
    TidyUpWorkflow,
    AssessmentWorkflow,
    CrewTaskWorkflow,
    MaintenanceWorkflow,
    MaintenanceKickWorkflow,
]


def _build_workers(
    client: Client,
    plan: PoolBootPlan,
    light_queue: str | None = LIGHT_QUEUE_DEFAULT,
) -> list[Worker]:
    """Construct the plan's Worker(s); main runs them, the boot tests
    construct through here.

    025 Part B repair (T020 STOP): a sync ``@activity.defn`` —
    paths_exist, 023 FR-205 — cannot construct without an
    activity_executor. Executor over making the activity async:
    paths_exist does blocking filesystem stats, which belong on a thread
    pool, not the worker's event loop (Temporal's guidance for blocking
    sync activities)."""
    executor = ThreadPoolExecutor()
    workers: list[Worker] = []
    if plan.harness_worker:
        # G-4: the harness worker is built (and starts) first.
        cap_kwargs: dict[str, Any] = (
            {} if plan.cap is None else {"max_concurrent_activities": plan.cap}
        )
        assert plan.queue is not None  # the plan's refusals guarantee it
        workers.append(
            Worker(
                client,
                task_queue=plan.queue,
                workflows=[],
                activities=harness_activities(),
                identity=pool_identity("harness"),
                activity_executor=executor,
                **cap_kwargs,
            )
        )
        cap_part = f", cap={plan.cap}" if plan.cap is not None else ""
        print(f"worker running on task queue {plan.queue!r} (pool=harness{cap_part})")
    if plan.core_worker and light_queue:
        # 027 T112: worker-core polls kroker-light alongside ai-sdlc (activity-only, uncapped).
        workers.append(
            Worker(
                client,
                task_queue=light_queue,
                workflows=[],
                activities=light_activities(),
                identity=pool_identity("light"),
                activity_executor=executor,
            )
        )
        print(f"worker running on task queue {light_queue!r} (pool=light)")
    if plan.core_worker:
        single = plan.queue is None
        # Single pool is today, exactly (G-1): same activities, same line,
        # no identity key. `all`+queue keeps everything on core (pre-024
        # clients may send harness work unrouted); `core` is core-only
        # (including light activities for drain of pre-split workflows).
        acts = get_worker_activities() if single or plan.harness_worker else core_activities()
        id_kwargs: dict[str, Any] = {} if single else {"identity": pool_identity("core")}
        workers.append(
            Worker(
                client,
                task_queue=TASK_QUEUE,
                workflows=_ALL_WORKFLOWS,
                activities=acts,
                activity_executor=executor,
                **id_kwargs,
            )
        )
        pool_part = "" if single else " (pool=core)"
        print(f"worker running on task queue {TASK_QUEUE!r}{pool_part}")
    return workers


async def main() -> None:
    # 024 T009 / 027 T112 / 027 T115 / 027 T106 / 027 T203: pool or process, light-queue,
    # observability and board env validation run first, before anything connects or opens a
    # socket (worker-boot G-2).
    try:
        # 027 T113: under the prod profile every store is a service. First, before any switch
        # is read: a worker booted with a local store refuses here.
        check_prod_stores()
        # 027 T205: the sandbox tier this worker may use. The process tier is for development
        # and tests only; under prod a worker booted with it refuses here, beside the stores.
        check_sandbox_tier()
        # 027 T208: the egress those sandboxes get, refused here for a value that is none.
        egress_rules()
        plan = boot_from_env()
        light_queue = resolve_light_queue()
        early_core = _early_core_process_problem(plan)
        if early_core is not None:
            raise ValueError(early_core)
        log_format = resolve_log_format()
        log_level = resolve_log_level()
        metrics_bind = resolve_metrics_bind()
        # 027 T106: the board's backend, and for postgres the DSN of its role. The pools are
        # built closed here, so the first board activity is the first connection (G-2 holds).
        # 027 T107: the three ledgers' backend, and for postgres the DSN of the same role.
        # Both are asked for by the worker that registers their activities, the core pool's. A
        # harness-only worker registers the 28 harness activities and the janitor, and none of
        # them opens the board or a ledger: it holds no database login and is asked for none
        # (027 T113, the prod stack's worker-harness). In the process topology the same follows
        # the plan: the core process is asked; the sandbox process and the system zone's are not.
        if _opens_stores(plan):
            check_board_config()
            check_ledger_config()
        # 027 T110: the payload offload's backend, and for s3 its five variables.
        check_payload_offload_config()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None

    configure_logging(level=log_level, log_format=log_format)

    # Fail closed: a registry that violates the ADR-6 family-inequality
    # invariant must never boot a worker (FR-204/US-5).
    validate_registry(load_registry())
    # E-88 step 2: same rule one level down. A crew role naming a CLI this
    # image does not carry must kill the worker here, not forty minutes and
    # one billed lead into a run.
    validate_crew_clis()
    # E-74: a registry the graph interpreter cannot run must never boot a worker.
    graph_problems = graph_boot_problems()
    if graph_problems:
        raise SystemExit("graph registry unhealthy: " + "; ".join(graph_problems))
    # 027 T202 (FR-PLT-030): an activity with no queue class is one no worker can route; refuse
    # it here, in every pool mode, before any poller starts.
    class_problems = pool_boot_problems()
    if class_problems:
        raise SystemExit("pool classification unhealthy: " + "; ".join(class_problems))
    # E-24 (via E-35): warn — not fail — on harness CLI version drift.
    # These boot checks run in every pool mode (worker-boot G-1). The two store checks, above,
    # run only in a worker that registers the core pool.
    check_harness_versions()

    from .observability.logfire_setup import configure as configure_logfire

    if configure_logfire():
        logging.getLogger(__name__).info("logfire instrumentation enabled")

    # 027 T115 (FR-PLT-019): configure OTel tracing after Logfire so an active
    # Logfire provider is preserved as the exporter while gaining correlation attrs.
    configure_tracing(service_name="kroker-worker")

    try:
        runtime = build_worker_runtime(metrics_bind)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None

    connect_kwargs: dict[str, Any] = {
        "data_converter": sdlc_data_converter,
        "plugins": [SdlcPydanticAIPlugin()],
        "interceptors": temporal_interceptors(),
    }
    if runtime is not None:
        connect_kwargs["runtime"] = runtime

    client = await Client.connect(
        os.environ.get("TEMPORAL_HOST", "localhost:7233"),
        **connect_kwargs,
        tls=tls_from_env(),
    )

    if isinstance(plan, ProcessBootPlan):
        # 027 T203: a worker process runs its own classes and keeps the old queues served.
        await _serve_process(client, plan)
        return

    workers = _build_workers(client, plan, light_queue=light_queue)

    # A-terminal backstop: sweeps run dirs whose workflow is gone and has
    # been untouched past the grace period (killed/crashed runs — the
    # workflow-side teardown cannot fire for those). Harness-capable modes
    # only (R5: all and harness; core never mutates worktrees).
    janitor = asyncio.create_task(worktree_janitor(client)) if plan.janitor else None
    try:
        await asyncio.gather(*(w.run() for w in workers))
    finally:
        if janitor is not None:
            janitor.cancel()


# ------------------------------------------------ the five worker processes (027 T203, FR-PLT-031)
#
# ``KROKER_WORKER_PROCESS`` boots one process on its ProcessBootPlan: a Worker per queue class it
# polls that has an activity, built activity workers first and the orchestrator (workflows only)
# last (G-4's order), and a drain Worker on each old queue it keeps served. A class with no
# activity yet gets no Worker — the SDK refuses one with nothing registered — but a stand-in that
# holds the process, so that the same boot polls the moment the class has one. The drain workers
# are today's shapes: the whole registration on the old core queue (a run started before the
# rename may schedule anything unrouted there) and the harness set on the old harness queue. They
# are served from boot; the supervisor's count only ends them, or restarts them for a run that
# arrives late (a schedule that still names the old queue). A Worker runs once, so a restart
# builds a new one.

_SHUTDOWN_TIMEOUT_S = 30.0
"""How long a drain Worker gets to stop once its queue has no run left; it stops at zero open
runs, so nothing of a run can still be executing — a Worker past this is wedged and cancelled."""


class _Idle:
    """The stand-in for a class without an activity: nothing to poll, nothing to shut down; it
    ends when the process does."""

    def __init__(self) -> None:
        self._ended = asyncio.Event()

    async def run(self) -> None:
        await self._ended.wait()

    async def shutdown(self) -> None:
        self._ended.set()


def _process_worker(
    client: Client,
    plan: ProcessBootPlan,
    queue: str,
    *,
    workflows: Sequence[type],
    activities: Sequence[Callable[..., Any]],
    executor: ThreadPoolExecutor,
    drain: bool = False,
) -> Worker:
    """Build and announce one Worker of a process, for a class that has an activity."""
    assert workflows or activities, "the SDK refuses a Worker with nothing registered"
    cap_kwargs: dict[str, Any] = {} if plan.cap is None else {"max_concurrent_activities": plan.cap}
    worker = Worker(
        client,
        task_queue=queue,
        workflows=workflows,
        activities=activities,
        identity=pool_identity(plan.kind.value),
        activity_executor=executor,
        **cap_kwargs,
    )
    told = f"process={plan.kind.value}"
    if drain:
        told += ", drain"
    if plan.cap is not None:
        told += f", cap={plan.cap}"
    print(f"worker running on task queue {queue!r} ({told})")
    return worker


def _build_process_workers(
    client: Client,
    plan: ProcessBootPlan,
    executor: ThreadPoolExecutor,
    *,
    activities: Sequence[Callable[..., Any]] | None = None,
) -> list[Worker | _Idle]:
    """The plan's activity-class Workers (``kroker-orchestrator`` is not among them: workflows
    come last of all, built by :func:`_orchestrator_worker`; drains by :func:`_drain_builder`). A
    class with no activity yet gets :class:`_Idle` and the line that says so."""
    registered = get_worker_activities() if activities is None else activities
    workers: list[Worker | _Idle] = []
    for cls in plan.queues:
        if cls is QueueClass.ORCHESTRATOR:
            continue
        mine = activities_of_class(cls, activities=registered)
        if mine:
            workers.append(
                _process_worker(
                    client, plan, cls.value, workflows=[], activities=mine, executor=executor
                )
            )
            continue
        print(
            f"worker on task queue {cls.value!r} (process={plan.kind.value}): "
            "the class holds no activity yet, nothing to poll"
        )
        logging.getLogger(__name__).info(
            "process %s: %s holds no activity yet; nothing to poll until it has one",
            plan.kind.value,
            cls.value,
        )
        workers.append(_Idle())
    return workers


def _orchestrator_worker(
    client: Client, plan: ProcessBootPlan, executor: ThreadPoolExecutor
) -> Worker | None:
    """The orchestrator's Worker, workflows only, for the process that polls the class — built
    after every activity poller of the process, so that a workflow never starts before the
    activities it schedules have a poller (worker-boot G-4)."""
    if plan.kind is not ProcessKind.CORE:
        return None
    return _process_worker(
        client,
        plan,
        QueueClass.ORCHESTRATOR.value,
        workflows=list(_ALL_WORKFLOWS),
        activities=[],
        executor=executor,
    )


def _drain_builder(
    client: Client,
    plan: ProcessBootPlan,
    queue: str,
    executor: ThreadPoolExecutor,
    *,
    activities: Sequence[Callable[..., Any]] | None = None,
) -> Callable[[], Worker]:
    """A fresh drain Worker for ``queue``, in today's shape on that queue (see the section)."""
    registered = list(get_worker_activities() if activities is None else activities)
    if queue == OLD_CORE_QUEUE:
        return lambda: _process_worker(
            client,
            plan,
            queue,
            workflows=list(_ALL_WORKFLOWS),
            activities=registered,
            executor=executor,
            drain=True,
        )
    return lambda: _process_worker(
        client,
        plan,
        queue,
        workflows=[],
        activities=harness_activities(),
        executor=executor,
        drain=True,
    )


async def _drain_supervisor(
    client: Client,
    drains: Mapping[str, Callable[[], Worker]],
    serving: dict[str, tuple[Worker, asyncio.Task[None]]],
    class_runs: Sequence[asyncio.Task[None]],
    *,
    interval_s: float | None = None,
) -> None:
    """End a drain when its last run closed, start it again for a run that arrived late.

    Every ``interval_s`` (:data:`pools.DRAIN_INTERVAL_S`): count the runs left on the process's old
    queues, and follow the count. An unknown count changes nothing (``pools.drain_actions``) and is
    logged once per distinct problem. A drain Worker that returned on its own is a dead poller: its
    result (or its error) ends the supervisor, and so ``main``, as any worker's death does —
    checked at the tick and again on the stop path, where ``shutdown()`` would otherwise wait
    forever on a Worker that is gone. Returns when every class Worker has returned, so that nothing
    outlives the workers it serves.
    """
    from .pools import DRAIN_INTERVAL_S, count_runs_left, drain_actions

    interval = DRAIN_INTERVAL_S if interval_s is None else interval_s
    log = logging.getLogger(__name__)
    last_warning: str | None = None
    while True:
        await asyncio.sleep(interval)
        for queue, (_, task) in list(serving.items()):
            if task.done():
                _assert_running(queue, task)
        if all(task.done() for task in class_runs):
            return
        counts = await count_runs_left(client, drains.keys())
        unknown = "; ".join(f"'{c.queue}': {c.problem}" for c in counts.values() if c.left is None)
        if unknown and unknown != last_warning:
            log.warning(
                "drain: cannot count the runs left, leaving the drains as they are — %s", unknown
            )
            last_warning = unknown
        elif not unknown:
            last_warning = None
        start, stop = drain_actions(counts, serving=serving.keys())
        for queue in stop:
            worker, task = serving.pop(queue)
            if task.done():  # it may have died while the count ran
                _assert_running(queue, task)
            try:
                await asyncio.wait_for(worker.shutdown(), _SHUTDOWN_TIMEOUT_S)
            except TimeoutError:
                log.error(
                    "drain: the worker on '%s' did not stop within %gs; cancelling it",
                    queue,
                    _SHUTDOWN_TIMEOUT_S,
                )
                task.cancel()
            await asyncio.wait({task})  # its outcome is read below, not raised here
            if task.done() and not task.cancelled() and task.exception() is not None:
                _assert_running(queue, task)  # it died between the check and the stop
            log.info("drain: '%s' has no run left; stopped polling it", queue)
        for queue in start:
            worker = drains[queue]()
            serving[queue] = (worker, asyncio.create_task(worker.run()))
            log.info("drain: '%s' has %d run(s) left; polling it", queue, counts[queue].left)


def _assert_running(queue: str, task: asyncio.Task[None]) -> None:
    """A drain worker that is done while nobody asked it to stop is a lost poller, and the process
    ends with it: its own error is raised wrapped, naming the queue, and a clean return is the
    process's end too (``main`` then exits, as when any worker dies)."""
    try:
        task.result()
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        raise RuntimeError(f"the drain worker on {queue!r} died: {exc!r}") from exc
    raise RuntimeError(f"the drain worker on {queue!r} returned on its own")


async def _serve_process(
    client: Client, plan: ProcessBootPlan, *, interval_s: float | None = None
) -> None:
    """Run one worker process to its end: the class Workers, the drains from boot, the janitor in
    ``sandbox``. Returns when the class Workers have returned; any of their errors, or the
    supervisor's, propagates — the process then ends, as in the pool topology."""
    executor = ThreadPoolExecutor()
    registered = list(get_worker_activities())  # computed once per boot
    workers = _build_process_workers(client, plan, executor, activities=registered)
    drains = {
        queue: _drain_builder(client, plan, queue, executor, activities=registered)
        for queue in plan.drains
    }
    # Served from boot, before the first count; then the orchestrator, last of all (G-4).
    serving: dict[str, tuple[Worker, asyncio.Task[None]]] = {}
    for queue, build in drains.items():
        worker = build()
        serving[queue] = (worker, asyncio.create_task(worker.run()))
    orchestrator = _orchestrator_worker(client, plan, executor)
    if orchestrator is not None:
        workers.append(orchestrator)
    class_runs = [asyncio.create_task(worker.run()) for worker in workers]
    supervisor: asyncio.Task[None] | None = None
    janitor: asyncio.Task[None] | None = None
    try:
        runs: list[asyncio.Task[None]] = list(class_runs)
        if drains:
            supervisor = asyncio.create_task(
                _drain_supervisor(client, drains, serving, class_runs, interval_s=interval_s)
            )
            runs.append(supervisor)
        if plan.janitor:
            janitor = asyncio.create_task(worktree_janitor(client))
        await asyncio.gather(*runs)
    finally:
        for task in (
            *class_runs,
            *([supervisor] if supervisor else []),
            *(task for _, task in serving.values()),
            *([janitor] if janitor else []),
        ):
            task.cancel()


if __name__ == "__main__":
    asyncio.run(main())
