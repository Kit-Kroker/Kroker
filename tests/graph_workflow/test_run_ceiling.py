"""027 T226 (stage BE-2): a run has a ceiling (R9, O4).

T118 measured R9: nothing ends a stalled run but its starter — `start_graph_run` passes an id
and a task queue alone, so a hung run stayed up until the demo's own timer ended it. O4
(`be2-owner-gate.md`, signed 2026-12-18): a no-progress watchdog (no step completed and no
open human gate for `stall_s`, default 30 min) fails the run with a named reason, and an
absolute `execution_timeout` of 7 days is the backstop. Both numbers live with the pipeline's
limits; run-side changes stay inside `GraphRunInput`.

The workflow change is patch-gated where history differs (`stall-watchdog`), so runs recorded
before it replay. This file fails until T226 lands.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from temporalio import activity, workflow
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.converter import sdlc_data_converter
from sdlc.core.models import GateDecision, GateOutcome, PipelineConfig
from sdlc.observability.activities import export_run_artifacts
from sdlc.stages.merge.activities import evaluate_gate
from tests.fakes.canned import AGENT_SPECS, QUESTION_IDS, e2e_config, greenfield_idea
from tests.fakes.fake_activities import GIT_FAKES, git_fakes_except
from tests.fakes.fake_agents import fake_agent_activities
from tests.fakes.fake_deploy import DEPLOY_FAKES
from tests.fakes.fake_deploy import reset as reset_deploy

with workflow.unsafe.imports_passed_through():
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.graph_catalog import build_run_input

REPO = Path(__file__).resolve().parents[2]
GRAPH = REPO / "src" / "sdlc" / "workflows" / "graph.py"
DEMO_MAIN = REPO / "src" / "sdlc" / "demo" / "__main__.py"

RUN_STALLED = "RunStalled"

pytestmark = pytest.mark.temporal

TASK_QUEUE = "t226-ceiling"


@activity.defn(name="run_coding_task")
async def _coding_task_never_returns(inp) -> None:
    """The code stage's step is in flight and never completes: no step finishes after it."""
    while True:
        activity.heartbeat()
        await asyncio.sleep(0.1)


async def _wait_for_status(handle, target: str, timeout_s: float = 60.0) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        if await handle.query("pending_gate") == target:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {target!r}")


async def _drive(handle, hold_plan_for_s: float = 0.0) -> None:
    """Answers the human gates like the retro harness does (tests/retro/test_retro_stage.py:
    architecture, plan, deploy — the merge verdict is not a human gate here); optionally
    sits on the plan gate first."""
    await _wait_for_status(handle, "awaiting:clarify")
    for qid in QUESTION_IDS:
        await handle.signal("answer_question", args=[qid, "yes"])
    for gate in ("architecture", "plan", "deploy"):
        await _wait_for_status(handle, f"awaiting:{gate}")
        if gate == "plan" and hold_plan_for_s:
            await asyncio.sleep(hold_plan_for_s)
        await handle.signal(
            "submit_gate_decision",
            GateDecision(gate=gate, round=1, outcome=GateOutcome.APPROVE, decided_by="human"),
        )


def _activities() -> list:
    """The scripted harness with the code stage's step replaced by one that never returns
    (GIT_FAKES minus its own run_coding_task: registering both is a Worker() error)."""
    return [
        evaluate_gate,
        # since T225 a missing export fails the run (O3): the real one, writing to tmp_path
        export_run_artifacts,
        _coding_task_never_returns,
        *git_fakes_except("run_coding_task"),
        *DEPLOY_FAKES,
        *fake_agent_activities(AGENT_SPECS),
    ]


def _failure_text(exc: BaseException) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        parts.append(f"{type(exc).__name__}:{getattr(exc, 'type', '')}: {exc}")
        exc = exc.__cause__  # type: ignore[assignment]
    return "\n".join(parts)


@pytest.mark.asyncio
async def test_a_stalled_run_fails_at_the_bound_with_the_named_reason(tmp_path, monkeypatch):
    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path))
    reset_deploy()
    cfg = e2e_config()
    cfg.stall_timeout_s = 3  # O4's bound, lowered for the row through the run input
    cfg.deploy.enabled = True
    # Real time: the watchdog's durable timer must actually elapse.
    async with await WorkflowEnvironment.start_local(data_converter=sdlc_data_converter) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[GraphWorkflow, DeploymentWorkflow],
            activities=_activities(),
            plugins=[SdlcPydanticAIPlugin()],
        ):
            handle = await env.client.start_workflow(
                GraphWorkflow.run,
                build_run_input(greenfield_idea(), cfg, None),
                id=f"stall-{uuid.uuid4()}",
                task_queue=TASK_QUEUE,
            )
            driver = asyncio.create_task(_drive(handle))
            with pytest.raises(WorkflowFailureError) as caught:
                await asyncio.wait_for(handle.result(), 120)
            driver.cancel()
    text = _failure_text(caught.value)
    assert RUN_STALLED in text, f"the stalled run did not fail as {RUN_STALLED}:\n{text}"
    assert "stall" in text.lower()


@pytest.mark.asyncio
async def test_a_run_parked_at_a_gate_past_the_bound_does_not_fail(tmp_path, monkeypatch):
    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path))
    reset_deploy()
    cfg = e2e_config()
    cfg.stall_timeout_s = 3  # well above any single healthy step of the scripted run
    cfg.deploy.enabled = True
    async with await WorkflowEnvironment.start_local(data_converter=sdlc_data_converter) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[GraphWorkflow, DeploymentWorkflow],
            activities=[
                evaluate_gate,
                export_run_artifacts,  # since T225 a missing export fails the run (O3)
                *GIT_FAKES,  # the real scripted coding tasks: this run completes
                *DEPLOY_FAKES,
                *fake_agent_activities(AGENT_SPECS),
            ],
            plugins=[SdlcPydanticAIPlugin()],
        ):
            handle = await env.client.start_workflow(
                GraphWorkflow.run,
                build_run_input(greenfield_idea(), cfg, None),
                id=f"parked-{uuid.uuid4()}",
                task_queue=TASK_QUEUE,
            )
            # the human sits on the plan gate for four times the stall bound
            driver = asyncio.create_task(_drive(handle, hold_plan_for_s=12.0))
            result = await asyncio.wait_for(handle.result(), 180)
            await driver
    assert result.startswith("deployed:"), result
    assert RUN_STALLED not in result


# --- the absolute ceiling: start_graph_run passes O4's execution timeout ---------------------


@pytest.mark.asyncio
async def test_start_graph_run_sets_the_execution_timeout_from_the_pipeline_limits(tmp_path):
    from sdlc.graph.start import GraphStore, start_graph_run
    from sdlc.workflows.graph_catalog import build_run_input

    class _Client:
        def __init__(self) -> None:
            self.kwargs: dict = {}

        async def start_workflow(self, run, run_input, **kwargs):
            self.kwargs = kwargs
            return "handle"

    cfg = e2e_config()
    cfg.execution_timeout_hours = 168
    client = _Client()
    await start_graph_run(
        client,
        GraphWorkflow.run,
        build_run_input(greenfield_idea(), cfg, None),
        id="ceiling-1",
        task_queue="kroker-demo-test",
        store=GraphStore(str(tmp_path / "graphs")),
    )
    assert client.kwargs.get("execution_timeout") == timedelta(hours=168), client.kwargs


def test_the_pipeline_limits_carry_o4s_defaults():
    cfg = PipelineConfig()
    assert cfg.stall_timeout_s == 1800, "O4: no progress for 30 minutes fails the run"
    assert cfg.execution_timeout_hours == 168, "O4: 7 days is the absolute backstop"


def test_the_watchdog_is_patch_gated_so_recorded_runs_replay():
    source = GRAPH.read_text(encoding="utf-8")
    assert 'workflow.patched("stall-watchdog")' in source, (
        "the watchdog changes the workflow's timers: it must sit behind a patch marker so a "
        "history recorded before T226 replays (tests/replay/AGENTS.md)"
    )
    assert RUN_STALLED in source, "the failure must carry its named reason"


# --- the two limits are validated client-side, in run_budget, never imported by a workflow --


def test_run_budget_validates_the_two_limits():
    from sdlc.run_budget import check_run_limits

    check_run_limits(PipelineConfig())  # the defaults are sane
    # the model itself refuses a zero bound at construction (pydantic's ValidationError)
    with pytest.raises(ValueError, match="stall_timeout_s"):
        PipelineConfig(stall_timeout_s=0)
    with pytest.raises(ValueError, match="execution_timeout_hours"):
        PipelineConfig(execution_timeout_hours=0)
    # and the client-side rule covers what the field validators cannot: the watchdog
    # must get its whole bound inside the absolute ceiling
    with pytest.raises(ValueError, match="stall"):
        check_run_limits(PipelineConfig(stall_timeout_s=3 * 3600, execution_timeout_hours=2))


def test_run_budget_is_still_client_code():
    """run_budget.py must not be imported by a workflow module (its own header, R3)."""
    offenders = []
    for path in (REPO / "src" / "sdlc" / "workflows").rglob("*.py"):
        if re.search(r"^\s*(from|import)\s+\S*run_budget", path.read_text(encoding="utf-8"), re.M):
            offenders.append(path.relative_to(REPO).as_posix())
    assert not offenders, offenders


# --- r05's plumbing: the demo can lower the stall bound through its run input ---------------


def test_the_demo_takes_a_stall_bound_and_puts_it_on_the_run_input():
    from sdlc.demo.__main__ import build_parser
    from sdlc.demo.canned import demo_config
    from sdlc.demo.run import run_demo

    args = build_parser().parse_args(["--stall-s", "120"])
    assert args.stall_s == 120
    assert demo_config().stall_timeout_s == 1800
    assert "stall_s" in inspect_params(run_demo), inspect_params(run_demo)


def inspect_params(fn) -> list[str]:
    import inspect

    return list(inspect.signature(fn).parameters)
