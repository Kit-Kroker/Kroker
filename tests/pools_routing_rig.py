"""The rig of the routing rows (027 T220): workers by queue class on a real server.

Workers share one ``start_local`` server. A routed run gets a Worker per queue class, hosting the
activities ``sdlc.pools.class_of`` tables to it, and the run's own Worker: the workflows, and the
roles' own activities (``agent__*``), which pydantic-ai schedules from a host-fixed config and
which therefore ride the run's queue. A test-only interceptor on the run's Worker records
``(activity, task_queue)`` at every ``start_activity``. The scenarios that drive it are
``tests/test_pools_routing.py``; the fleet row (``tests/test_pools_fleet.py``) and the replay
rows (``tests/replay/test_pools_replay.py``) import from here.

Asserted through here, a run started on ``kroker-orchestrator`` or on ``ai-sdlc``: every recorded
definition has ``task_queue`` equal to its class's queue, every ``agent__*`` has ``None`` (the run's
own), and from each workflow's (and child's) history every ``ActivityTaskStarted`` has the identity
of the Worker of that queue. Children and workflow tasks stay on the run's queue. Every input's
``harness_queue`` is a decoy the run must ignore: the fields are read by nothing.

A run started on any other queue keeps every ``task_queue`` at ``None`` — a demo's or a test's
worker keeps the run's activities.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from temporalio import workflow
from temporalio.api.enums.v1 import EventType
from temporalio.client import Client, WorkflowHandle
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import (
    Interceptor,
    StartActivityInput,
    UnsandboxedWorkflowRunner,
    Worker,
    WorkflowInboundInterceptor,
    WorkflowInterceptorClassInput,
    WorkflowOutboundInterceptor,
)

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.converter import sdlc_data_converter
from sdlc.pools import QueueClass, UnknownActivity, class_of
from sdlc.task_queue import TASK_QUEUE

START_Q = TASK_QUEUE
"""Where every new run starts: the orchestrator class's queue."""
OTHER_Q = "kroker-pools-private-test"
"""A queue of the run's own, as a demo's or a test's: nothing routes from it."""
DECOY = "pools-q"
"""Set on every input's harness_queue: a name no class has, which a run must ignore."""
RUN_ID = f"{TASK_QUEUE}@test"
"""The identity of the Worker on the run's queue (the workflows, and the roles' own activities)."""
CLASS_ID: dict[QueueClass, str] = {cls: f"{cls.value}@test" for cls in QueueClass}
RIDES_THE_RUN_QUEUE = frozenset({"stub_commit_on_integration", "stub_publish"})
"""Test stubs' own activities, scheduled without the helper: the run's Worker hosts them."""

Recorded = list[tuple[str, str | None]]

# ------------------------------------------------------------------- the rig


class _Recorder(Interceptor):
    """Records (activity, task_queue) at every workflow-side start_activity."""

    def __init__(self, sink: Recorded, skip_types: frozenset[str] = frozenset()) -> None:
        self._sink = sink
        self._skip = skip_types

    def workflow_interceptor_class(
        self, input: WorkflowInterceptorClassInput
    ) -> type[WorkflowInboundInterceptor]:
        sink = self._sink
        skip = self._skip

        class _Outbound(WorkflowOutboundInterceptor):
            def start_activity(self, input: StartActivityInput) -> Any:
                if workflow.info().workflow_type not in skip:
                    sink.append((input.activity, input.task_queue))
                return super().start_activity(input)

        class _Inbound(WorkflowInboundInterceptor):
            def init(self, outbound: WorkflowOutboundInterceptor) -> None:
                super().init(_Outbound(outbound))

        return _Inbound


def _name(fn: Any) -> str:
    return str(fn.__temporal_activity_definition.name)


def _partition(bundle: list[Any]) -> tuple[list[Any], dict[QueueClass, list[Any]], list[Any]]:
    """The bundle by the queue its activities ride: the roles' own (the run's queue), each class's
    definitions, and a test's own activities, which ``pools`` does not know and which ride the
    run's queue too."""
    own: list[Any] = []
    by_class: dict[QueueClass, list[Any]] = {}
    stray: list[Any] = []
    for act in bundle:
        name = _name(act)
        if name.startswith("agent__"):
            own.append(act)
            continue
        try:
            cls = class_of(name)
        except UnknownActivity:
            stray.append(act)
            continue
        by_class.setdefault(cls, []).append(act)
    return own, by_class, stray


@contextlib.asynccontextmanager
async def _rig(
    *,
    workflows: list[type],
    bundle: list[Any],
    routed: bool,
    sink: Recorded,
    skip_types: frozenset[str] = frozenset(),
    run_queue: str = START_Q,
    run_extra: list[Any] | None = None,
    cap: int | None = None,
) -> AsyncIterator[Client]:
    """Routed: a Worker per queue class the bundle has definitions for, and the run's Worker
    (the workflows, the roles' own activities, and ``run_extra``: activities a test's stub
    schedules without the helper). ``cap`` limits the sandbox class's Worker, as the cap limits a
    Worker that runs sandbox-class work alone. Unrouted: the run's Worker hosts everything."""
    own, by_class, stray = _partition(bundle)
    async with await WorkflowEnvironment.start_local(data_converter=sdlc_data_converter) as env:
        client = env.client
        async with contextlib.AsyncExitStack() as stack:
            if routed:
                for cls, acts in by_class.items():
                    if cls is QueueClass.ORCHESTRATOR or not acts:
                        continue  # the orchestrator's queue holds no definition of its own
                    cap_kwargs = (
                        {"max_concurrent_activities": cap}
                        if cap is not None and cls is QueueClass.SANDBOX
                        else {}
                    )
                    await stack.enter_async_context(
                        Worker(
                            client,
                            task_queue=cls.value,
                            identity=CLASS_ID[cls],
                            workflows=[],  # explicit: a class worker never hosts a workflow
                            activities=acts,
                            workflow_runner=UnsandboxedWorkflowRunner(),
                            **cap_kwargs,
                        )
                    )
            run = Worker(
                client,
                task_queue=run_queue,
                identity=RUN_ID,
                workflows=workflows,
                activities=[*own, *stray, *(run_extra or [])] if routed else bundle,
                plugins=[SdlcPydanticAIPlugin()],
                interceptors=[_Recorder(sink, skip_types)],
                workflow_runner=UnsandboxedWorkflowRunner(),
            )
            await stack.enter_async_context(run)
            yield client


async def _histories(
    client: Client, handle: WorkflowHandle, skip_types: frozenset[str] = frozenset()
) -> list[Any]:
    """The workflow's history plus every child's, recursively (minus ``skip_types``)."""
    out: list[Any] = []
    pending = [handle]
    while pending:
        h = pending.pop()
        hist = await h.fetch_history()
        first = hist.events[0].workflow_execution_started_event_attributes
        if first.workflow_type.name in skip_types:
            continue
        out.append(hist)
        for ev in hist.events:
            if ev.event_type == EventType.EVENT_TYPE_CHILD_WORKFLOW_EXECUTION_STARTED:
                attrs = ev.child_workflow_execution_started_event_attributes
                pending.append(client.get_workflow_handle(attrs.workflow_execution.workflow_id))
    return out


def _started_identities(histories: list[Any]) -> list[tuple[str, str]]:
    """(activity name, worker identity) for every ActivityTaskStarted."""
    pairs: list[tuple[str, str]] = []
    for hist in histories:
        scheduled: dict[int, str] = {}
        for ev in hist.events:
            if ev.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED:
                scheduled[ev.event_id] = (
                    ev.activity_task_scheduled_event_attributes.activity_type.name
                )
            elif ev.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED:
                attrs = ev.activity_task_started_event_attributes
                pairs.append((scheduled[attrs.scheduled_event_id], attrs.identity))
    return pairs


def _rides(name: str) -> bool:
    return name.startswith("agent__") or name in RIDES_THE_RUN_QUEUE


def _expected(name: str, queue: str | None, also_unrouted: frozenset[str]) -> str | None:
    """The queue a routed run schedules ``name`` on."""
    if _rides(name) or (queue is None and name in also_unrouted):
        return None
    return class_of(name).value


def _assert_routed(
    recorded: Recorded,
    histories: list[Any],
    *,
    also_unrouted: frozenset[str] = frozenset(),
    roles_own: bool = True,
) -> None:
    """``also_unrouted`` names a definition a test's stub also schedules without the helper
    (``setup_integration_branch``): the run's queue is right for it too."""
    sandbox_seen = {n for n, _ in recorded if not _rides(n) and class_of(n) is QueueClass.SANDBOX}
    other_seen = {n for n, _ in recorded if not _rides(n) and class_of(n) is not QueueClass.SANDBOX}
    assert sandbox_seen, "the run scheduled no sandbox-class activity: the driver is vacuous"
    assert other_seen, "the run scheduled no other-class activity: the driver is vacuous"
    if roles_own:
        assert any(n.startswith("agent__") for n, _ in recorded), (
            "the run scheduled no role's own activity"
        )
    for name, queue in recorded:
        expected = _expected(name, queue, also_unrouted)
        assert queue == expected, f"{name}: task_queue {queue!r}, expected {expected!r}"
    started = _started_identities(histories)
    assert started, "no ActivityTaskStarted in any history"
    for name, identity in started:
        if _rides(name):
            expected_id: str = RUN_ID
        elif name in also_unrouted and identity == RUN_ID:
            continue
        else:
            expected_id = CLASS_ID[class_of(name)]
        assert identity == expected_id, f"{name} ran on {identity!r}, expected {expected_id!r}"


def _assert_unrouted(recorded: Recorded) -> None:
    assert recorded, "the run scheduled no activity: the driver is vacuous"
    assert any(not _rides(n) and class_of(n) is QueueClass.SANDBOX for n, _ in recorded), (
        "no sandbox-class activity scheduled"
    )
    assert all(q is None for _, q in recorded), [(n, q) for n, q in recorded if q is not None]


# ------------------------------------------------ chaos: pins the rig cannot drift from


def _assert_children_and_workflow_tasks_on_the_run_queue(
    histories: list[Any], *, expect_children: bool, run_queue: str = START_Q
) -> None:
    """W-2 from history: routing never moves a workflow, child or parent, off the run's queue.

    Children are pinned to the run's queue (they inherit the parent's), and every
    WorkflowTaskStarted ran on the run's Worker, so no workflow ever executes on a class worker.
    """
    initiated = [
        ev.start_child_workflow_execution_initiated_event_attributes
        for hist in histories
        for ev in hist.events
        if ev.event_type == EventType.EVENT_TYPE_START_CHILD_WORKFLOW_EXECUTION_INITIATED
    ]
    if expect_children:
        assert initiated, "no child workflow was started: the W-2 pin is vacuous"
    for attrs in initiated:
        assert attrs.task_queue.name == run_queue, (
            f"child {attrs.workflow_type.name} on {attrs.task_queue.name!r}, expected {run_queue!r}"
        )

    identities = [
        ev.workflow_task_started_event_attributes.identity
        for hist in histories
        for ev in hist.events
        if ev.event_type == EventType.EVENT_TYPE_WORKFLOW_TASK_STARTED
    ]
    assert identities, "no WorkflowTaskStarted in any history"
    assert set(identities) == {RUN_ID}, f"workflow tasks ran on {set(identities) - {RUN_ID}}"


def _assert_both_call_forms_recorded(recorded: Recorded) -> None:
    """The recorder sees workflow.execute_activity AND workflow.start_activity.

    Both forms reach the outbound interceptor's ``start_activity``, so the sink
    cannot tell them apart. The only ``workflow.start_activity`` call in src is
    the crew lead turn (``run_crew_turn``); every other site uses
    ``execute_activity``. So seeing a routed ``run_crew_turn`` proves the
    start_activity form is recorded, and a light-class name proves the execute form.
    """
    src = Path(__file__).resolve().parent.parent / "src" / "sdlc"
    users = {
        p.relative_to(src).as_posix(): p.read_text(encoding="utf-8").count(
            "workflow.start_activity("
        )
        for p in src.rglob("*.py")
        if "workflow.start_activity(" in p.read_text(encoding="utf-8")
    }
    assert users == {"workflows/crew.py": 1}, (
        f"start_activity sites changed ({users}); extend this test to cover the new site"
    )
    assert ("run_crew_turn", QueueClass.SANDBOX.value) in recorded, (
        "start_activity form not recorded"
    )
    assert ("evaluate_gate", QueueClass.LIGHT.value) in recorded, (
        "execute_activity form not recorded"
    )
