"""027 T416 review blockers: a decision that lands while the expiry is being announced, a card whose
text is padded with whitespace, and the kinds of the maintenance gates.

- Race (time-skipping server): an architecture gate expires and its EXPIRE notification is held in
  flight by a slow fake. A Decide that arrives then is answered "late", with the system as winner,
  and the gate takes the timeout outcome. The answer and the recorded outcome must agree.
- Pure: a card whose question or why-it-matters begins with more than 4000 whitespace characters
  must still build, with a non-blank lead and facts within the bound.
- Pure: the maintenance gates ``repair:<no>`` and ``detect_escalation:<signal>:<no>`` have the kinds
  ``gate.repair`` and ``gate.detect_escalation``, and their cards build.

Every step of the race is bounded. The notify fake blocks for at most 30 seconds and always
releases its wait; the scenario runs under one 300-second bound and terminates its run when a step
fails, so a defect cannot hang the suite.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import traceback
import uuid
from datetime import datetime, timedelta

import pytest
from temporalio import activity
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.contracts.principals import Principal
from sdlc.contracts.signals import Decide
from sdlc.converter import sdlc_data_converter
from sdlc.core.models import GateConfig, TimeoutAction
from sdlc.notify.contract import NotifyInput, NotifyReason, Results
from sdlc.observability.activities import export_run_artifacts
from sdlc.stages.clarify.models import OpenQuestion
from sdlc.stages.merge.activities import evaluate_gate
from sdlc.workflows.graph_catalog import build_run_input
from tests.fakes.canned import AGENT_SPECS, QUESTION_IDS, e2e_config, greenfield_idea
from tests.fakes.fake_activities import GIT_FAKES
from tests.fakes.fake_agents import fake_agent_activities
from tests.fakes.fake_deploy import DEPLOY_FAKES
from tests.fakes.fake_deploy import reset as reset_deploy

TASK_QUEUE = "t416-races"
PROJECT = "prj_races"
T0 = "2026-12-30T09:00:00+00:00"
CLARIFY_KEY = QUESTION_IDS[0]
ARCHITECTURE_KEY = "architecture#1"
PLAN_KEY = "plan#1"
DEPLOY_KEY = "deploy#1"


# --- builders ------------------------------------------------------------------------------------


def _pending():
    return importlib.import_module("sdlc.pending")


def _ids():
    return importlib.import_module("sdlc.contracts.ids")


def _did(workflow_id: str, key: str) -> str:
    return _ids().encode_decision_id(workflow_id, _pending().address_key(key))


def _person(person_id: str) -> Principal:
    return Principal(id=person_id, kind="person")


def _decide(decision_id: str, *, outcome: str, principal: Principal, guidance=None) -> Decide:
    return Decide(
        decision_id=decision_id,
        decision_version=1,
        outcome=outcome,
        guidance=guidance,
        principal=principal,
        channel="browser",
    )


def _opened() -> datetime:
    return datetime.fromisoformat(T0)


def _clarify(question: str, why: str):
    item = OpenQuestion(
        id=CLARIFY_KEY, question=question, why_it_matters=why, suggested_answer="yes"
    )
    return _pending().clarify_pending([item], set(), opened_at=_opened())[0]


def _gate(name: str):
    return _pending().gate_pending(name, 1, None, opened_at=_opened())


def _field(obj, name: str):
    return obj[name] if isinstance(obj, dict) else getattr(obj, name)


# --- the expiry race -----------------------------------------------------------------------------


async def _await_status(handle, target: str, timeout_s: float = 60.0) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        if await handle.query("pending_gate") == target:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {target!r}")


async def _answer(handle, decision: Decide) -> dict:
    from sdlc.workflows.graph import GraphWorkflow

    result = await handle.execute_update(GraphWorkflow.decide, decision)
    return {"result": result.result, "winner": result.winner.id, "winner_kind": result.winner.kind}


async def _expiry_race(env) -> dict:
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow

    results: dict = {}
    expire_started = asyncio.Event()
    expire_release = asyncio.Event()

    @activity.defn(name="notify")
    async def held_notify(inp: NotifyInput) -> Results:
        if inp.reason is NotifyReason.EXPIRE:
            expire_started.set()
            # bounded: the worker is never held longer than this, even if the test fails early
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(expire_release.wait(), 30)
        return Results()

    reset_deploy()
    cfg = e2e_config()
    cfg.deploy.enabled = True
    cfg.gate_timeout_hours = 1
    # the architecture gate expires and APPROVEs; the human answer is REJECT, so a human who wins
    # would change the outcome, and the test can see which one the gate took
    cfg.gates["architecture"] = GateConfig(on_timeout=TimeoutAction.APPROVE)
    run_input = build_run_input(greenfield_idea(), cfg, None)
    activities = [
        evaluate_gate,
        export_run_artifacts,
        *GIT_FAKES,
        *DEPLOY_FAKES,
        *fake_agent_activities(AGENT_SPECS),
        held_notify,
    ]
    handle = None
    sleeper = None
    with env.auto_time_skipping_disabled():
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[GraphWorkflow, DeploymentWorkflow],
            activities=activities,
            plugins=[SdlcPydanticAIPlugin()],
        ):
            try:
                handle = await env.client.start_workflow(
                    GraphWorkflow.run, run_input, id=f"t416r-{uuid.uuid4()}", task_queue=TASK_QUEUE
                )
                wid = handle.id
                results["workflow_id"] = wid
                results["stage"] = "clarify"
                await _await_status(handle, "awaiting:clarify")
                await handle.signal(GraphWorkflow.answer_question, args=[CLARIFY_KEY, "yes"])
                await _await_status(handle, "awaiting:architecture")
                # The skip runs beside the wait: the test server's sleep call does not return
                # while the expiry notification is in flight, so it is awaited after release.
                results["stage"] = "sleep"
                sleeper = asyncio.ensure_future(env.sleep(timedelta(hours=1, minutes=1)))
                results["stage"] = "expire-started"
                await asyncio.wait_for(expire_started.wait(), 60)
                # the expiry is announced and the notification is still in flight
                results["stage"] = "race"
                results["race"] = await _answer(
                    handle,
                    _decide(
                        _did(wid, ARCHITECTURE_KEY),
                        outcome="reject",
                        principal=_person("usr_a"),
                    ),
                )
                expire_release.set()
                results["stage"] = "sleep-done"
                await asyncio.wait_for(sleeper, 120)
                results["stage"] = "plan"
                expire_release.set()
                await _await_status(handle, "awaiting:plan")
                results["plan"] = await _answer(
                    handle,
                    _decide(_did(wid, PLAN_KEY), outcome="approve", principal=_person("usr_b")),
                )
                results["stage"] = "deploy"
                await _await_status(handle, "awaiting:deploy")
                results["deploy"] = await _answer(
                    handle,
                    _decide(_did(wid, DEPLOY_KEY), outcome="approve", principal=_person("usr_b")),
                )
                results["stage"] = "result"
                results["outcome"] = await asyncio.wait_for(handle.result(), 180)
                results["stage"] = "summary"
                results["summary"] = await handle.query(GraphWorkflow.run_summary)
            except Exception as error:  # noqa: BLE001 - recorded, then the run is ended
                results["crash"] = (
                    f"at {results.get('stage')}: {type(error).__name__}: {str(error)[:600]}"
                )
                if handle is not None:
                    with contextlib.suppress(Exception):
                        await handle.terminate("t416 race scenario stopped")
            finally:
                expire_release.set()
                if sleeper is not None and not sleeper.done():
                    sleeper.cancel()
    return results


def _run(scenario) -> dict:
    async def go() -> dict:
        async with await WorkflowEnvironment.start_time_skipping(
            data_converter=sdlc_data_converter
        ) as env:
            return await asyncio.wait_for(scenario(env), 300)

    try:
        return asyncio.run(go())
    except Exception:  # noqa: BLE001 - recorded for the rows that read it
        return {"crash": traceback.format_exc()[-1500:]}


@pytest.fixture(scope="module")
def expiry(tmp_path_factory):
    export = tmp_path_factory.mktemp("export")
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("SDLC_EXPORT_ROOT", str(export))
        environment.setenv("SDLC_MEMORY_ENABLED", "false")
        return _run(_expiry_race)


def _step_value(run: dict, step: str):
    if "crash" in run:
        pytest.fail(f"the expiry scenario stopped:\n{run['crash']}", pytrace=False)
    assert step in run, f"{step} never ran"
    return run[step]


@pytest.mark.temporal
def test_e01_a_decision_during_the_expire_notification_is_late_and_names_the_system(expiry):
    answer = _step_value(expiry, "race")
    assert answer == {"result": "late", "winner": "kroker", "winner_kind": "kroker"}, answer


@pytest.mark.temporal
def test_e02_the_gate_records_the_timeout_outcome_and_no_human_decision(expiry):
    summary = _step_value(expiry, "summary")
    gates = [g for g in _field(summary, "gates") if _field(g, "gate") == "architecture"]
    assert len(gates) == 1, gates
    gate = gates[0]
    assert _field(gate, "decided_by") == "timeout", gate
    assert _field(gate, "approved") is True, gate


@pytest.mark.temporal
def test_e03_the_run_goes_on_after_the_late_answer(expiry):
    _step_value(expiry, "plan")
    _step_value(expiry, "deploy")
    outcome = _step_value(expiry, "outcome")
    assert isinstance(outcome, str) and outcome, outcome


# --- pure: a padded card text, and the maintenance gate kinds ----------------------------------


@pytest.mark.parametrize("pad", [4001, 8000])
def test_w01_a_card_text_behind_more_than_4000_whitespace_characters_builds(pad):
    question = " " * pad + "what is the deadline?"
    why = " " * pad + "it sets the schedule"
    card = _pending().decision_card(_clarify(question, why), workflow_id="wf", project_id=PROJECT)
    assert card.lead.strip() and "deadline" in card.lead, card.lead[:80]
    assert card.facts.strip() and "schedule" in card.facts, card.facts[:80]
    assert len(card.lead) <= 4000 and len(card.facts) <= 4000


@pytest.mark.parametrize(
    ("gate", "kind"),
    [("repair:1", "gate.repair"), ("detect_escalation:secrets:2", "gate.detect_escalation")],
)
def test_k01_a_maintenance_gate_name_maps_to_its_kind(gate, kind):
    assert _pending().decision_kind(_gate(gate)) == kind


@pytest.mark.parametrize(
    ("gate", "kind"),
    [("repair:1", "gate.repair"), ("detect_escalation:secrets:2", "gate.detect_escalation")],
)
def test_k02_a_maintenance_gate_has_a_valid_card_with_the_stage_gate_answers(gate, kind):
    card = _pending().decision_card(_gate(gate), workflow_id="wf", project_id=PROJECT)
    assert card.kind == kind, card.kind
    assert [a.outcome for a in card.answers] == ["approve", "revise", "reject"]
    assert [a.requires_text for a in card.answers] == [False, True, False]
    assert card.lead.strip() and card.title.strip()
