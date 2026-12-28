"""024 T025 (R7a) and 027 T220: every stored history still replays with routing on, and a routed
run's recorded commands are the stored golden's.

Research R7 found sdk-core does not compare activity queues on replay, so no
``workflow.patched()`` marker is needed. This is the permanent guard, twice over: with every
history replayed as a run started on ``kroker-orchestrator`` (the helper then routes each
activity to its class), and with every activity forced onto one foreign queue. Call sites use
the module-qualified ``**pools.on_class(...)`` form and the helper reads the run's queue through
``pools._started_on``, so two ``setattr``s on the module reach them all. The stored histories were
started on ``e74-replay``, a queue nothing routes from: unpatched, a replay routes nothing.

T034 (R7b, SC-006) adds the live projection row: the greenfield_happy scenario runs in-test on
the class rig, started where every new run starts, and nothing is written under ``histories/``
or ``golden/``. Its history must replay, and its ``command_projection`` must EQUAL the stored
single-pool golden's. The equality is the point: the projection is queue-blind by design (T025
proved replay tolerates queue changes; this proves the recorded command sequence itself is
identical when routing is on), while the task-queue assertions prove the run was genuinely
routed and not vacuously equal. The symmetric row runs the scenario on a queue of its own.

Stop-guard SG-2: a replay failure means the command sequence changed. Never
re-record a history to turn it green (tests/replay/AGENTS.md).
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import uuid
from pathlib import Path
from typing import Any

import pytest
from temporalio.api.enums.v1 import EventType

import sdlc  # noqa: F401  (the package the workflow sandbox passes through)
from sdlc import pools
from sdlc.pools import QueueClass, UnknownActivity, class_of
from sdlc.task_queue import TASK_QUEUE
from tests.pools_routing_rig import CLASS_ID, DECOY, RUN_ID, START_Q, _rig
from tests.replay.harness import GOLDEN, HISTORIES, load_history, replayer
from tests.replay.projection import command_projection
from tests.replay.scenarios import SCENARIOS

FORCED_QUEUE = "forced-q"
OWN_QUEUE = "e74-pools-core"
"""A queue of the run's own: a replay capture's, as a test's private queue."""


class PatchNotReached(AssertionError):
    """The patched helper was never reached: the patch was vacuous."""


def _replay_workflows() -> tuple[type, ...]:
    from sdlc.benchmarks.workflow import BenchmarkWorkflow
    from sdlc.workflows.assessment import AssessmentWorkflow
    from sdlc.workflows.crew import CrewTaskWorkflow
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.triage import TriageWorkflow

    return (
        GraphWorkflow,
        DeploymentWorkflow,
        CrewTaskWorkflow,
        AssessmentWorkflow,
        TriageWorkflow,
        BenchmarkWorkflow,
    )


def _history_names() -> list[str]:
    return sorted(p.stem for p in HISTORIES.glob("*.json"))


def test_history_corpus_is_not_empty() -> None:
    assert _history_names(), f"no histories under {HISTORIES}"


async def _replay_all() -> dict[str, object]:
    """Every stored history, with the SDK's deadlock detector off and a wall-clock bound in its
    place. The detector's two seconds are a production guard; in the replay of a stored history
    the one thing they can catch is a slow activation in a long-lived test process: the full
    tier once failed one on `_apply_resolve_activity` — a pydantic schema built on the
    workflow thread — at 2.0 s, where the same history replays whole in 0.9 s alone
    (`t220/probe-replay-time.log`).
    """
    workflows = _replay_workflows()
    failures: dict[str, object] = {}
    for name in _history_names():
        result = await asyncio.wait_for(
            replayer(*workflows, debug_mode=True).replay_workflow(
                load_history(name), raise_on_replay_failure=False
            ),
            timeout=60,
        )
        if result.replay_failure is not None:
            failures[name] = result.replay_failure
    return failures


def _routed_as(activity: Any, queue: str | None) -> str | None:
    """The queue the helper must give ``activity`` in a routed run: its class's, or the run's own
    (``None``) for a role's own activity."""
    name = (
        str(activity)
        if isinstance(activity, str)
        else str(getattr(activity, "__temporal_activity_definition").name)
    )
    if name.startswith("agent__"):
        return None
    try:
        return class_of(name).value
    except UnknownActivity:  # a capture's own fake, unknown to the authority: the run's queue
        return None


@pytest.mark.asyncio
async def test_every_history_replays_as_a_run_started_on_the_orchestrator_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _history_names(), f"no histories under {HISTORIES}"
    real = pools.on_class
    seen: list[tuple[str | None, str | None]] = []

    def recording(opts: Any, activity: Any) -> dict[str, Any]:
        out = real(opts, activity)
        seen.append((_routed_as(activity, None), out.get("task_queue")))
        return out

    monkeypatch.setattr(pools, "on_class", recording)
    monkeypatch.setattr(pools, "_started_on", lambda: TASK_QUEUE)

    failures = await _replay_all()

    assert not failures, f"histories failed to replay routed by class: {failures}"
    if not seen:
        raise PatchNotReached("no on_class call reached: the routing patch is vacuous")
    assert any(q is not None for _, q in seen), (
        "nothing was routed: every call stayed on the run's queue"
    )
    assert all(got == want for want, got in seen), sorted({(w, g) for w, g in seen if w != g})


@pytest.mark.asyncio
async def test_every_history_replays_with_every_activity_on_one_foreign_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # R7's claim, kept permanently: replay does not compare a command's task queue with the
    # code's, so a queue the history never named fails nothing.
    real = pools.on_class
    forced: list[str] = []

    def forcing(opts: Any, activity: Any) -> dict[str, Any]:
        forced.append(str(getattr(activity, "__temporal_activity_definition").name or activity))
        return {**real(opts, activity), "task_queue": FORCED_QUEUE}

    monkeypatch.setattr(pools, "on_class", forcing)

    failures = await _replay_all()

    assert not failures, f"histories failed to replay with a forced queue: {failures}"
    if not forced:
        raise PatchNotReached("no on_class call reached: the forced-queue patch is vacuous")


async def _histories_with_children(client: Any, handle: Any) -> list[Any]:
    out: list[Any] = []
    pending = [handle]
    while pending:
        hist = await pending.pop().fetch_history()
        out.append(hist)
        for ev in hist.events:
            if ev.event_type == EventType.EVENT_TYPE_CHILD_WORKFLOW_EXECUTION_STARTED:
                attrs = ev.child_workflow_execution_started_event_attributes
                pending.append(client.get_workflow_handle(attrs.workflow_execution.workflow_id))
    return out


def _corpus_is_untouched() -> str:
    return subprocess.run(
        ["git", "status", "--porcelain", "tests/replay/histories", "tests/replay/golden"],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[2],
    ).stdout


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_a_routed_run_s_projection_is_the_same_golden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.graph_catalog import build_run_input

    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path))
    monkeypatch.setenv("SDLC_RUNS_ROOT", str(tmp_path))

    scenario = next(s for s in SCENARIOS if s.name == "greenfield_happy")
    scenario.before()
    cfg = scenario.cfg()
    cfg.harness_queue = DECOY  # read by nothing

    # start_local, not time-skipping: the scenario is signal-driven, and the
    # platform finding of this round is that DescribeTaskQueue needs the dev server.
    async with _rig(
        workflows=[GraphWorkflow, DeploymentWorkflow],
        bundle=scenario.activities(),
        routed=True,
        sink=[],
    ) as client:
        handle = await client.start_workflow(
            GraphWorkflow.run,
            build_run_input(scenario.idea(), cfg, scenario.seeded()),
            id=f"e74-routing-on-{uuid.uuid4()}",
            task_queue=START_Q,
        )
        driver = asyncio.ensure_future(
            scenario.drive(handle, None)  # the happy drive reads no env
        )
        await asyncio.wait_for(handle.result(), timeout=180)
        await driver
        history = await handle.fetch_history()
        histories = await _histories_with_children(client, handle)

    # 1. a routing-ON history replays (R7b)
    result = await replayer(*_replay_workflows()).replay_workflow(
        history, raise_on_replay_failure=False
    )
    assert result.replay_failure is None, result.replay_failure

    # 2. the recorded command sequence is the single-pool golden's, exactly
    golden = json.loads((GOLDEN / "greenfield_happy.json").read_text(encoding="utf-8"))
    assert command_projection(history) == golden["commands"]

    # 3. the run was genuinely routed: every scheduled activity named the queue of its class
    # (a role's own: the run's) and ran on that queue's Worker (children included)
    scheduled: dict[tuple[int, int], tuple[str, str]] = {}
    sandbox_started = 0
    for h_index, hist in enumerate(histories):
        for ev in hist.events:
            if ev.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED:
                a = ev.activity_task_scheduled_event_attributes
                scheduled[(h_index, ev.event_id)] = (a.activity_type.name, a.task_queue.name)
            elif ev.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED:
                s = ev.activity_task_started_event_attributes
                name, queue = scheduled[(h_index, s.scheduled_event_id)]
                expected = _routed_as(name, queue)
                assert queue == (expected or START_Q), f"{name} scheduled on {queue!r}"
                assert s.identity == (RUN_ID if expected is None else CLASS_ID[class_of(name)]), (
                    f"{name} ran on {s.identity!r}"
                )
                sandbox_started += expected == QueueClass.SANDBOX.value
    assert sandbox_started, "no sandbox-class activity ran: the equality above would be vacuous"

    # 4. the stored corpus is untouched
    status = _corpus_is_untouched()
    assert status == "", status


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_a_run_on_its_own_queue_s_projection_is_the_same_golden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The symmetric pin: a run started on a queue of its own also yields the single-pool
    commands.

    One worker hosts every activity on that queue. The projection is queue-blind in both
    directions, and "unrouted" means literally the run's own queue: every activity is scheduled
    on it (never on a class queue, never empty), the decoy on the config notwithstanding.
    """
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.graph_catalog import build_run_input

    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path))
    monkeypatch.setenv("SDLC_RUNS_ROOT", str(tmp_path))

    scenario = next(s for s in SCENARIOS if s.name == "greenfield_happy")
    scenario.before()
    cfg = scenario.cfg()
    cfg.harness_queue = DECOY

    async with _rig(
        workflows=[GraphWorkflow, DeploymentWorkflow],
        bundle=scenario.activities(),
        routed=False,
        sink=[],
        run_queue=OWN_QUEUE,
    ) as client:
        handle = await client.start_workflow(
            GraphWorkflow.run,
            build_run_input(scenario.idea(), cfg, scenario.seeded()),
            id=f"e74-routing-off-{uuid.uuid4()}",
            task_queue=OWN_QUEUE,
        )
        driver = asyncio.ensure_future(
            scenario.drive(handle, None)  # the happy drive reads no env
        )
        await asyncio.wait_for(handle.result(), timeout=180)
        await driver
        history = await handle.fetch_history()
        histories = await _histories_with_children(client, handle)

    # (a) the command sequence is the stored single-pool golden's
    golden = json.loads((GOLDEN / "greenfield_happy.json").read_text(encoding="utf-8"))
    assert command_projection(history) == golden["commands"]

    # (b) every activity (children included) names the run's own queue
    sandbox_scheduled = 0
    for hist in histories:
        for ev in hist.events:
            if ev.event_type != EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED:
                continue
            a = ev.activity_task_scheduled_event_attributes
            assert a.task_queue.name == OWN_QUEUE, (
                f"{a.activity_type.name} scheduled on {a.task_queue.name!r}"
            )
            sandbox_scheduled += a.activity_type.name in pools.HARNESS_ACTIVITIES
    assert sandbox_scheduled, "no sandbox-class activity scheduled: the pin would be vacuous"

    status = _corpus_is_untouched()
    assert status == "", status
