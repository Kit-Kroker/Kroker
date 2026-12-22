"""research -> clarify through a time-skipping worker with fake agents. Proves
the stage runs, verifies grounding (no grounded findings -> no violation),
gates, and hands off to clarify without a live provider."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from pydantic_ai import Agent
from pydantic_ai.capabilities import ResolveModelId
from pydantic_ai.durable_exec.temporal import TemporalDurability
from pydantic_ai.models.test import TestModel
from temporalio import workflow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from sdlc.agents.roles import AGENT_ACTIVITY_CONFIG
from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.converter import sdlc_data_converter
from sdlc.core.models import (
    GateConfig,
    GateDecision,
    GateOutcome,
    GatePolicy,
    PipelineConfig,
    ResearchConfig,
)
from sdlc.stages.merge.activities import evaluate_gate  # pure — reused, not faked
from sdlc.stages.research.models import (
    GroundedFinding,
    ResearchBrief,
)
from sdlc.stages.research.verify import verify_brief_activity
from tests.fakes.canned import (
    AGENT_SPECS,
    QUESTION_IDS,
    greenfield_idea,
)
from tests.fakes.fake_activities import EXPORT_FAKES, GIT_FAKES
from tests.fakes.fake_deploy import DEPLOY_FAKES
from tests.fakes.fake_deploy import reset as reset_deploy

with workflow.unsafe.imports_passed_through():
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.graph_catalog import build_run_input
    from tests.fakes.fake_agents import fake_agent_activities

pytestmark = pytest.mark.temporal

TASK_QUEUE = "e2e-research"

# The research fake: a brief with NO grounded_findings, so verify_brief_activity
# returns an empty violations list — the happy path for an offline run.
_RESEARCH = ResearchBrief(summary="found nothing external", confidence=0.5)

# Code-review I1: a brief WITH a grounded finding whose source_url was NEVER
# fetched this run. verify_brief_activity reads
# $SDLC_RUNS_ROOT/<run_id>/research/pages/<sha256(url)>.txt — no such file
# exists for "https://x/never-fetched" under the test's empty tmp_path, so the
# activity RETURNS [Violation(kind="source_unavailable", ...)]. The
# workflow records the research stage as FAILed and proceeds (2026-07-20
# decision — see test_research_stage_degrades_instead_of_blocking_on_
# grounding_violation below). This still exercises the fail-closed READ of
# the violations list that the old `except GroundingViolation` could never
# catch (C1) and the retry_policy=1 (C2): under the old raise-based form,
# temporalio wrapped GroundingViolation in ActivityError(ApplicationError),
# the workflow's typed catch never matched, and the workflow crashed instead
# of handling it.
_RESEARCH_WITH_VIOLATION = ResearchBrief(
    summary="a grounded claim with no page file",
    confidence=0.5,
    grounded_findings=[
        GroundedFinding(source_url="https://x/never-fetched", quote="anything", claim="c")
    ],
)


def _research_fake_activities(brief: ResearchBrief = _RESEARCH) -> list:
    """The research agent is the only proposer with FUNCTION tools registered
    (web_search, fetch_page, …). The workflow-side model_request activity
    carries the production agent's function_tools in ModelRequestParameters,
    which reach the activity-side TestModel — and TestModel's default
    `call_tools='all'` would then emit a tool call to each of them. The fake
    agent's toolset has none of those tools, so dispatch would raise
    'Tool web_search not found in toolset'.

    Suppress that by forcing TestModel to call_tools=[] — emit the canned
    ResearchBrief directly via request_final_output, skipping the tool-call
    branch entirely. The OTHER proposer fakes (clarify/architect/etc.) have no
    function tools, so the default TestModel behaviour already produces [] for
    them and this override is unnecessary there."""
    # ResolveModelId: the workflow-side real research agent's model STRING
    # crosses the wire; resolve it to this fake's TestModel (003) instead of
    # letting infer_model rebuild a real provider client in the activity.
    test_model = TestModel(custom_output_args=brief.model_dump(mode="json"), call_tools=[])
    agent = Agent(
        test_model,
        name="research_agent",
        output_type=ResearchBrief,
        capabilities=[
            # 003: same mechanism as production (FR-008).
            TemporalDurability(
                activity_config=AGENT_ACTIVITY_CONFIG,
                model_activity_config={"heartbeat_timeout": None},
            ),
            ResolveModelId(lambda ctx, model_id: test_model),
        ],
    )
    bound = TemporalDurability.from_agent(agent)
    assert bound is not None  # attached above
    return list(bound.temporal_activities)


async def _wait_for_status(handle, target: str, timeout_s: float = 30.0):
    """Poll status() until it reports `target` (e.g. 'awaiting:clarify').

    020 T026: the query and the signals below go by NAME — the hosts
    (gates.py / question_host.py) are shared, so the same driver drives
    GraphWorkflow."""
    deadline = asyncio.get_event_loop().time() + timeout_s
    last = None
    while asyncio.get_event_loop().time() < deadline:
        status = await handle.query("status")
        if status != last:
            last = status
        if status == target:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for status {target!r} (last={last!r})")


async def _drive(handle):
    # 1. clarify — answer the one open question (proves research handed off)
    await _wait_for_status(handle, "awaiting:clarify")
    for qid in QUESTION_IDS:
        await handle.signal("answer_question", args=[qid, "yes"])
    # 2. deploy gate — architecture/plan/research are OFF (auto-approved);
    #    merge auto-passes with clean fakes. Only deploy waits on a human.
    await _wait_for_status(handle, "awaiting:deploy")
    await handle.signal(
        "submit_gate_decision",
        args=[
            GateDecision(gate="deploy", round=1, outcome=GateOutcome.APPROVE, decided_by="human")
        ],
    )


@pytest.mark.asyncio
async def test_research_stage_runs_and_hands_off():
    """With research_enabled=True the workflow MUST dispatch the research
    agent (registered as a fake) and invoke verify_brief_activity (registered
    as the production activity) before reaching clarify. Reaching
    `awaiting:clarify` proves research ran without crashing — if the research
    agent activity or verify_brief_activity were unregistered, the workflow
    would fail with a Temporal activity-not-found error long before clarify."""
    activities = [
        evaluate_gate,
        verify_brief_activity,
        *GIT_FAKES,
        *DEPLOY_FAKES,
        *EXPORT_FAKES,
        *_research_fake_activities(),
        *fake_agent_activities(AGENT_SPECS),
    ]
    cfg = PipelineConfig(
        research_enabled=True,
        gates={
            "research": GateConfig(policy=GatePolicy.OFF),
            "architecture": GateConfig(policy=GatePolicy.OFF),
            "plan": GateConfig(policy=GatePolicy.OFF),
            # clarify + merge + deploy default to HARD; the merge auto-passes
            # on green fakes (no advisory blocking -> no human merge gate).
            "deploy": GateConfig(policy=GatePolicy.HARD),
        },
        memoization_enabled=False,
        review_enabled=True,
    )
    cfg.deploy.enabled = True
    reset_deploy()
    async with await WorkflowEnvironment.start_time_skipping(
        data_converter=sdlc_data_converter
    ) as env:
        # Disable auto-skipping: real (48h) gate timers otherwise race the
        # signal delivery (same justification as test_e2e_greenfield).
        with env.auto_time_skipping_disabled():
            async with Worker(
                env.client,
                task_queue=TASK_QUEUE,
                workflows=[GraphWorkflow, DeploymentWorkflow],
                activities=activities,
                plugins=[SdlcPydanticAIPlugin()],
            ):
                handle = await env.client.start_workflow(
                    GraphWorkflow.run,
                    build_run_input(greenfield_idea(), cfg, None),
                    id=f"e2e-research-{uuid.uuid4()}",
                    task_queue=TASK_QUEUE,
                )
                driver = asyncio.create_task(_drive(handle))
                result = await handle.result()
                await driver

    assert result.startswith("deployed:"), result


@pytest.mark.asyncio
async def test_research_stage_degrades_instead_of_blocking_on_grounding_violation(
    tmp_path, monkeypatch
):
    """2026-07-20 human decision: an ungrounded finding (source_url never
    fetched this run) must fail the research STAGE, not the whole pipeline.
    The workflow records the research stage as failed and proceeds to
    clarify/deploy exactly as a research-disabled run would — it must NOT
    crash with ActivityError and must NOT return early.

    Earlier behavior (pre this test) hard-stopped the workflow with
    "rejected:research.grounding" on any violation. That was too blunt for
    exploring the rest of the pipeline when research grounding is inherently
    stochastic (depends on which sources the model cites and how faithfully
    it quotes them) — see cat-cafe-monitoring benchmark runs.

    The research gate policy is OFF (auto-approve) so the gate doesn't block
    before verification runs. $SDLC_RUNS_ROOT points at an empty tmp_path —
    no page file for the violating URL, so the activity returns
    [Violation(kind="source_unavailable", ...)] and the workflow inspects it
    (`if violations:`), records a FAIL stage record, and continues."""
    monkeypatch.setenv("SDLC_RUNS_ROOT", str(tmp_path))
    activities = [
        evaluate_gate,
        verify_brief_activity,
        *GIT_FAKES,
        *DEPLOY_FAKES,
        *EXPORT_FAKES,
        *_research_fake_activities(_RESEARCH_WITH_VIOLATION),
        *fake_agent_activities(AGENT_SPECS),
    ]
    cfg = PipelineConfig(
        research_enabled=True,
        gates={
            "research": GateConfig(policy=GatePolicy.OFF),
            "architecture": GateConfig(policy=GatePolicy.OFF),
            "plan": GateConfig(policy=GatePolicy.OFF),
            "deploy": GateConfig(policy=GatePolicy.HARD),
        },
        memoization_enabled=False,
        review_enabled=True,
    )
    cfg.deploy.enabled = True
    reset_deploy()
    async with await WorkflowEnvironment.start_time_skipping(
        data_converter=sdlc_data_converter
    ) as env:
        with env.auto_time_skipping_disabled():
            async with Worker(
                env.client,
                task_queue=TASK_QUEUE,
                workflows=[GraphWorkflow, DeploymentWorkflow],
                activities=activities,
                plugins=[SdlcPydanticAIPlugin()],
            ):
                handle = await env.client.start_workflow(
                    GraphWorkflow.run,
                    build_run_input(greenfield_idea(), cfg, None),
                    id=f"e2e-research-violation-{uuid.uuid4()}",
                    task_queue=TASK_QUEUE,
                )
                driver = asyncio.create_task(_drive(handle))
                result = await handle.result()
                await driver

    assert result.startswith("deployed:"), result


@pytest.mark.asyncio
async def test_research_stage_degrades_instead_of_crashing_on_usage_limit_exceeded():
    """bench-todo-api-greenfield-1785485669: the research stage burned past
    pydantic-ai's default UsageLimits(request_limit=50) and the raised
    UsageLimitExceeded propagated all the way out of t_research.run(),
    crashing the entire pipeline -- every other stage's records were
    lost along with it, not just the research stage's.

    max_requests=0 forces pydantic-ai's own usage limiter to raise
    UsageLimitExceeded on the very first request, deterministically
    reproducing that failure mode without depending on a flaky model. The
    workflow must catch it (the research node wraps t_research.run in
    try/except) and substitute a degraded ResearchBrief, continuing to
    clarify/deploy exactly like test_research_stage_runs_and_hands_off
    -- not crash."""
    activities = [
        evaluate_gate,
        verify_brief_activity,
        *GIT_FAKES,
        *DEPLOY_FAKES,
        *EXPORT_FAKES,
        *_research_fake_activities(),
        *fake_agent_activities(AGENT_SPECS),
    ]
    cfg = PipelineConfig(
        research_enabled=True,
        research=ResearchConfig(max_requests=0),
        gates={
            "research": GateConfig(policy=GatePolicy.OFF),
            "architecture": GateConfig(policy=GatePolicy.OFF),
            "plan": GateConfig(policy=GatePolicy.OFF),
            "deploy": GateConfig(policy=GatePolicy.HARD),
        },
        memoization_enabled=False,
        review_enabled=True,
    )
    cfg.deploy.enabled = True
    reset_deploy()
    async with await WorkflowEnvironment.start_time_skipping(
        data_converter=sdlc_data_converter
    ) as env:
        with env.auto_time_skipping_disabled():
            async with Worker(
                env.client,
                task_queue=TASK_QUEUE,
                workflows=[GraphWorkflow, DeploymentWorkflow],
                activities=activities,
                plugins=[SdlcPydanticAIPlugin()],
            ):
                handle = await env.client.start_workflow(
                    GraphWorkflow.run,
                    build_run_input(greenfield_idea(), cfg, None),
                    id=f"e2e-research-usagelimit-{uuid.uuid4()}",
                    task_queue=TASK_QUEUE,
                )
                driver = asyncio.create_task(_drive(handle))
                result = await handle.result()
                await driver

    assert result.startswith("deployed:"), result
