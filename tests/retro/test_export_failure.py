"""027 T225 (stage BE-2): a lost export fails the run (D3b, O3).

T118 measured D3b: `export_run_artifacts` had one attempt and a best-effort call site, so an
object store down at the export left the run `deployed` with the export missing (44 of 45
steps). O3 (`be2-owner-gate.md`, signed 2026-12-18): the export gets O1's budget (it does,
since T223: `_EXPORT_ACT` carries `STORE_RETRY`), exhaustion fails the run through the
EXISTING failure path — the workflow fails, as the graph already allows (E-75 F3: the result
string is only set once retro has returned) — and no outcome value is added. The memory
reflect, the retention downgrade and the calibration record stay best-effort and each says
why (RETRO-1.4, RETRO-1.5).

This file fails until T225 lands.
"""

from __future__ import annotations

import ast
import asyncio
import importlib
import re
import uuid
from pathlib import Path

import pytest
from temporalio import activity, workflow
from temporalio.client import WorkflowFailureError
from temporalio.common import RetryPolicy
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.converter import sdlc_data_converter
from sdlc.core.models import GateDecision, GateOutcome
from sdlc.observability.activities import RunExportInput
from sdlc.stages.merge.activities import evaluate_gate
from tests.fakes.canned import AGENT_SPECS, QUESTION_IDS, e2e_config, greenfield_idea
from tests.fakes.fake_activities import GIT_FAKES
from tests.fakes.fake_agents import fake_agent_activities
from tests.fakes.fake_deploy import DEPLOY_FAKES
from tests.fakes.fake_deploy import reset as reset_deploy

with workflow.unsafe.imports_passed_through():
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.graph_catalog import build_run_input

REPO = Path(__file__).resolve().parents[2]
RETRO_STEP = REPO / "src" / "sdlc" / "stages" / "retro" / "step.py"
RUN_HOST = REPO / "src" / "sdlc" / "workflows" / "run_host.py"
RETRO_MD = REPO / "src" / "sdlc" / "stages" / "retro" / "retro.md"

pytestmark = pytest.mark.temporal

TASK_QUEUE = "t225-export"


@activity.defn(name="export_run_artifacts")
async def _lost_export(inp: RunExportInput) -> str:
    """The store is down for the whole budget: every attempt fails."""
    raise RuntimeError("object store unreachable")


async def _wait_for_status(handle, target: str, timeout_s: float = 10.0) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        if await handle.query("pending_gate") == target:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {target!r}")


async def _drive(handle) -> None:
    await _wait_for_status(handle, "awaiting:clarify")
    for qid in QUESTION_IDS:
        await handle.signal("answer_question", args=[qid, "yes"])
    for gate in ("architecture", "plan", "deploy"):
        await _wait_for_status(handle, f"awaiting:{gate}")
        await handle.signal(
            "submit_gate_decision",
            GateDecision(gate=gate, round=1, outcome=GateOutcome.APPROVE, decided_by="human"),
        )


def _failure_text(exc: BaseException) -> str:
    """The whole failure chain as text: types and messages, cause after cause."""
    parts: list[str] = []
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        parts.append(f"{type(exc).__name__}: {exc}")
        exc = exc.__cause__  # type: ignore[assignment]
    return "\n".join(parts)


@pytest.mark.asyncio
async def test_a_lost_export_fails_the_run_instead_of_reporting_it_deployed(tmp_path, monkeypatch):
    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path))
    reset_deploy()
    retro = importlib.import_module("sdlc.stages.retro.step")
    # The budget is O1's (seven attempts, ~35 s of backoff). The harness runs with time
    # skipping disabled (the gates' durable timers must not skip), so a backoff timer
    # would never elapse; one attempt is the same exhaustion, reached at once.
    monkeypatch.setattr(
        retro,
        "_EXPORT_ACT",
        {**retro._EXPORT_ACT, "retry_policy": RetryPolicy(maximum_attempts=1)},
    )
    cfg = e2e_config()
    cfg.deploy.enabled = True
    activities = [
        evaluate_gate,
        _lost_export,
        *GIT_FAKES,
        *DEPLOY_FAKES,
        *fake_agent_activities(AGENT_SPECS),
    ]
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
                workflow_runner=UnsandboxedWorkflowRunner(),
            ):
                handle = await env.client.start_workflow(
                    GraphWorkflow.run,
                    build_run_input(greenfield_idea(), cfg, None),
                    id=f"export-lost-{uuid.uuid4()}",
                    task_queue=TASK_QUEUE,
                )
                driver = asyncio.create_task(_drive(handle))
                with pytest.raises(WorkflowFailureError) as caught:
                    await handle.result()
                await driver

    text = _failure_text(caught.value)
    assert "deployed" not in text, text  # the run is never reported deployed
    assert "RunExportLost" in text, (
        "the run failed, but not through the lost export's own failure:\n" + text
    )


# --- the call site: the export's swallow is gone, the others stay and say why ------------


def _retro_tree() -> ast.Module:
    return ast.parse(RETRO_STEP.read_text(encoding="utf-8"))


def _swallowing_tries(tree: ast.AST, activity: str) -> list[ast.Try]:
    """Every `try` around a call that schedules `activity` with a catch-all handler that
    swallows: it catches anything and does not re-raise. A handler that converts and
    re-raises (the export's, O3) is not swallowing."""
    found: list[ast.Try] = []

    def visit(node: ast.AST, stack: list[ast.Try]) -> None:
        if isinstance(node, ast.Try):
            stack = [*stack, node]
        if isinstance(node, ast.Call) and node.args:
            head = node.args[0]
            if isinstance(head, ast.Name) and head.id == activity:
                found.extend(t for t in stack if any(_swallows(h) for h in t.handlers))
        for child in ast.iter_child_nodes(node):
            visit(child, stack)

    visit(tree, [])
    return found


def _swallows(handler: ast.ExceptHandler) -> bool:
    catch_all = handler.type is None or (
        isinstance(handler.type, ast.Name) and handler.type.id in ("Exception", "BaseException")
    )
    re_raises = any(isinstance(n, ast.Raise) for n in ast.walk(handler))
    return catch_all and not re_raises


def test_the_export_call_is_no_longer_inside_a_swallowing_try():
    swallowing = _swallowing_tries(_retro_tree(), "export_run_artifacts")
    assert not swallowing, (
        "export_run_artifacts is still swallowed by a try/except at line(s) "
        f"{[t.lineno for t in swallowing]}: O3 makes its exhaustion fail the run"
    )


def test_the_other_side_effects_stay_best_effort_and_each_says_why():
    source = RETRO_STEP.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = _retro_tree()
    for name in ("reflect", "apply_session_retention", "record_calibration_samples"):
        swallowing = _swallowing_tries(tree, name)
        assert swallowing, f"{name} lost its best-effort try (O3 keeps it)"
        # the why: a comment in the lines between the try and its activity call
        said = False
        # only the call's OWN try counts: an outer try's comment is not its reason. The
        # window is the try and the comment block that introduces it.
        for line in lines[swallowing[-1].lineno - 4 : swallowing[-1].end_lineno]:
            if "#" in line and re.search(r"best-effort|O3|why|never", line.split("#", 1)[1], re.I):
                said = True
        assert said, f"{name}: no comment says why this call stays best-effort"


def test_run_host_reraises_the_lost_export_and_swallows_the_rest():
    tree = ast.parse(RUN_HOST.read_text(encoding="utf-8"))
    retro = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "_retro"
    )
    handlers = [h for t in ast.walk(retro) if isinstance(t, ast.Try) for h in t.handlers]

    def _caught(handler: ast.ExceptHandler) -> str | None:
        if isinstance(handler.type, ast.Name):
            return handler.type.id
        if isinstance(handler.type, ast.Attribute):  # `except retro.RunExportLost:`
            return handler.type.attr
        return None

    names = [_caught(h) for h in handlers]
    assert "RunExportLost" in names, (
        "the workflow's _retro must let RunExportLost through (O3: the existing failure path); "
        f"its handlers catch {names}"
    )
    lost = next(h for h in handlers if _caught(h) == "RunExportLost")
    assert isinstance(lost.body[0], ast.Raise), "RunExportLost must be re-raised, not wrapped"
    # and it is decided before the catch-all that keeps the rest best-effort
    catch_all = next(i for i, h in enumerate(handlers) if _caught(h) == "Exception")
    assert names.index("RunExportLost") < catch_all, names


def test_the_contract_names_the_lost_export_as_failing_the_run():
    """The stage's clause travels with the behaviour (constitution VIII)."""
    md = RETRO_MD.read_text(encoding="utf-8")
    assert "RunExportLost" in md or "fails the run" in md, (
        "retro.md must state O3: a lost export fails the run; only the other side effects "
        "stay best-effort"
    )
    assert "trapped so the run return string is unchanged" not in md.split("## Failure modes")[1], (
        "retro.md still lists the export failure as trapped"
    )


def test_the_lost_export_is_a_typed_failure_not_a_new_outcome_value():
    retro = importlib.import_module("sdlc.stages.retro.step")
    lost = getattr(retro, "RunExportLost", None)
    assert lost is not None, "retro.step must define RunExportLost (O3: no new outcome value)"
    assert issubclass(lost, Exception)
    from sdlc.core.models import RunSummary

    assert (
        RunSummary.model_fields["outcome"].annotation is str
    )  # the outcome vocabulary is not widened
