"""027 T416: the engine's decision contract. A human answers a card; the first answer wins.

Three halves.

- Pure rows (no server). The address of a pending decision (`address_key`, and the `dec_` id
  built on it); the catalogue kind of a pending decision (`decision_kind`, moved from the search
  attributes and still importable there); the card a surface shows (`decision_card`: version,
  kind, role, texts, offered answers, the bound on its texts); the handlers the workflow registers
  (`decide` an update, `decision_cards` a query, `pending_decisions` unchanged); the seven-day
  default of the gate deadline (NFR-P7-01), in every config that carries it.
- Temporal rows. A real test server, the fakes of tests/fakes, and a GraphStart run. Decisions are
  answered through the `decide` update and read through `decision_cards`: the validator's refusals
  by type, the first answer winning, a later answer naming its winner, a decision made by the
  legacy GateDecision signal naming the unknown winner. Each step records its own result or error,
  so a missing piece fails the rows that read it and no others.
- The 48-hour pins that said the default moved to 168 with it: tests/test_gate_settings.py,
  tests/maintenance/test_models.py, tests/maintenance/test_gate.py.

Open points the contract leaves to the implementation, pinned where they bite: the card's role for
a design.review gate (the catalogue says designer; decision_kind derives the kind from the gate
name), and what a card does with a text longer than its bound (refused or cut: either is accepted,
a card that carries more than the bound is not).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import importlib
import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from temporalio.client import WorkflowUpdateFailedError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.contracts.principals import AgentSessionRef, OnBehalfOf, Principal
from sdlc.contracts.signals import Decide
from sdlc.converter import sdlc_data_converter
from sdlc.core.models import GateDecision, GateOutcome, GateSettings, PipelineConfig, gate_key
from sdlc.maintenance.models import MaintenanceConfig
from sdlc.observability.activities import export_run_artifacts
from sdlc.stages.merge.activities import evaluate_gate
from tests.fakes.canned import AGENT_SPECS, QUESTION_IDS, e2e_config, greenfield_idea
from tests.fakes.fake_activities import GIT_FAKES
from tests.fakes.fake_agents import fake_agent_activities
from tests.fakes.fake_deploy import DEPLOY_FAKES
from tests.fakes.fake_deploy import reset as reset_deploy

TASK_QUEUE = "t416-decide"
PROJECT = "prj_alpha"
T0 = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
DEADLINE_HOURS = 168  # NFR-P7-01: seven days, the default of every gate deadline
CARD_TEXT_BOUND = 4000
CLARIFY_KEY = QUESTION_IDS[0]
ARCHITECTURE_KEY = gate_key("architecture", 1)
PLAN_KEY = gate_key("plan", 1)


def _pending():
    return importlib.import_module("sdlc.pending")


def _ids():
    return importlib.import_module("sdlc.contracts.ids")


def _address(key: str) -> str:
    return _pending().address_key(key)


def _did(workflow_id: str, key: str) -> str:
    """The decision id of an engine key, as the run offers it: built inside each step, so a
    missing piece fails only the step that needs it."""
    return _ids().encode_decision_id(workflow_id, _address(key))


def _person(person_id: str) -> Principal:
    return Principal(id=person_id, kind="person")


def _agent() -> Principal:
    return Principal(
        id="ses_t416",
        kind="agent_session",
        agent_session=AgentSessionRef(
            role="builder", on_behalf_of=OnBehalfOf(type="person", id="usr_a")
        ),
    )


def _decide(
    decision_id: str, *, outcome: str, principal: Principal, version: int = 1, guidance=None
):
    return Decide(
        decision_id=decision_id,
        decision_version=version,
        outcome=outcome,
        guidance=guidance,
        principal=principal,
        channel="browser",
    )


# --- pure: the address of a pending decision ----------------------------------------------------


@pytest.mark.parametrize("key", ["plan#1", "task:T1#1", "q1", "architecture#2"])
def test_p01_an_address_key_is_base64url_without_padding_of_the_engine_key(key):
    encoded = _address(key)
    assert encoded == base64.urlsafe_b64encode(key.encode("utf-8")).decode("ascii").rstrip("=")
    assert "=" not in encoded
    assert _ids().PENDING_KEY_PATTERN.fullmatch(encoded), encoded


@pytest.mark.parametrize("key", ["plan#1", "task:T1#1"])
def test_p02_a_decision_id_names_its_workflow_and_its_address_key(key):
    decision_id = _ids().encode_decision_id("wf-416", _address(key))
    assert decision_id.startswith("dec_")
    address = _ids().decode_decision_id(decision_id)
    assert address.workflow_id == "wf-416"
    assert address.pending_key == _address(key)


# --- pure: the catalogue kind ---------------------------------------------------------------------


KIND_BY_GATE = [
    ("architecture", "gate.architecture"),
    ("plan", "gate.plan"),
    ("merge", "gate.merge"),
    ("deploy", "gate.deploy"),
    ("deploy_failed", "gate.deploy"),
    ("task:T1", "gate.task"),
    ("tool_approval", "tool.escalation"),
    ("budget", "budget"),
    ("custom_gate", "gate.custom_gate"),
]


@pytest.mark.parametrize(("gate", "kind"), KIND_BY_GATE, ids=[g for g, _ in KIND_BY_GATE])
def test_p03_a_gate_maps_to_its_catalogue_kind(gate, kind):
    pending = _pending().gate_pending(gate, 1, None, opened_at=T0)
    assert _pending().decision_kind(pending) == kind


def test_p04_a_clarify_question_maps_to_the_clarify_kind():
    from sdlc.pending import ClarifyPending

    pending = ClarifyPending(
        key="q1", question="Which region?", why_it_matters="Latency.", opened_at=T0
    )
    assert _pending().decision_kind(pending) == "clarify"


def test_p05_decision_kind_is_still_importable_from_the_search_attributes_module():
    from sdlc.observability.search_attributes import decision_kind as legacy

    assert legacy is _pending().decision_kind


# --- pure: the card -------------------------------------------------------------------------------


def _card(pending, project=PROJECT):
    return _pending().decision_card(pending, workflow_id="wf-416", project_id=project)


def _answers(card) -> list[tuple[str, bool]]:
    return [(answer.outcome, answer.requires_text) for answer in card.answers]


def test_p06_a_clarify_card_asks_the_question_and_offers_one_answer_that_takes_text():
    from sdlc.pending import ClarifyPending

    pending = ClarifyPending(
        key="q1", question="Which region?", why_it_matters="Latency.", opened_at=T0
    )
    card = _card(pending)
    assert card.version == 1
    assert card.kind == "clarify"
    assert card.role == "product_owner"
    assert card.project_id == PROJECT
    assert card.opened_at == T0
    assert card.decision_id == _ids().encode_decision_id("wf-416", _address("q1"))
    assert card.lead == "Which region?"
    assert card.facts == "Latency."
    assert _answers(card) == [("answer", True)]


def test_p07_a_stage_gate_card_offers_approve_revise_with_text_and_reject():
    card = _card(_pending().gate_pending("architecture", 1, None, opened_at=T0))
    assert card.kind == "gate.architecture"
    assert card.role == "tech_lead"
    assert _answers(card) == [("approve", False), ("revise", True), ("reject", False)]


def test_p08_a_merge_card_offers_approve_and_reject_and_its_facts_are_never_blank():
    card = _card(_pending().gate_pending("merge", 1, None, opened_at=T0))
    assert card.kind == "gate.merge"
    assert card.role == "tech_lead"
    assert _answers(card) == [("approve", False), ("reject", False)]
    assert card.facts.strip(), "the facts are the check results; with none, still non-blank"


def test_p09_a_budget_card_is_the_owners_and_offers_approve_or_reject():
    card = _card(_pending().gate_pending("budget", 1, None, opened_at=T0))
    assert card.kind == "budget"
    assert card.role == "owner"
    assert _answers(card) == [("approve", False), ("reject", False)]


def test_p10_a_tool_approval_card_offers_approve_or_reject():
    card = _card(_pending().gate_pending("tool_approval", 1, None, opened_at=T0))
    assert card.kind == "tool.escalation"
    assert card.role == "tech_lead"
    assert _answers(card) == [("approve", False), ("reject", False)]


def test_p11_a_design_review_card_is_the_designers():
    pending = _pending().gate_pending("design.review", 1, None, opened_at=T0)
    card = _card(pending)
    assert card.role == "designer"
    assert card.kind == _pending().decision_kind(pending)


@pytest.mark.parametrize("length", [CARD_TEXT_BOUND, CARD_TEXT_BOUND + 1000])
def test_p12_a_card_text_is_bounded_at_4000_characters(length):
    from sdlc.pending import ClarifyPending

    question = ("why " * (length // 4 + 1))[:length]
    pending = ClarifyPending(key="q1", question=question, why_it_matters="x", opened_at=T0)
    try:
        card = _card(pending)
    except ValidationError:
        assert length > CARD_TEXT_BOUND, "a text within the bound is built, never refused"
        return
    for text in (card.title, card.lead, card.facts):
        assert text.strip() and len(text) <= CARD_TEXT_BOUND, len(text)


def test_p13_a_card_carries_the_project_it_is_given_and_the_address_of_its_decision():
    from sdlc.pending import ClarifyPending

    pending = ClarifyPending(key="q1", question="Q?", why_it_matters="W.", opened_at=T0)
    card = _card(pending, project="prj_beta")
    assert card.project_id == "prj_beta"
    assert card.decision_id == _ids().encode_decision_id("wf-416", _address("q1"))


# --- pure: the handlers the workflow registers and the deadline default ---------------------------


def _handler_names(handlers) -> list[str]:
    return [getattr(handler, "name", handler) for handler in handlers]


def _definition():
    from temporalio.workflow import _Definition

    from sdlc.workflows.graph import GraphWorkflow

    return _Definition.from_class(GraphWorkflow)


def test_g01_the_workflow_registers_decide_as_an_update():
    assert "decide" in _handler_names(_definition().updates)


def test_g02_the_workflow_registers_decision_cards_and_keeps_pending_decisions():
    names = _handler_names(_definition().queries)
    assert "decision_cards" in names
    assert "pending_decisions" in names, "the existing query is unchanged"


@pytest.mark.parametrize(
    "config",
    [GateSettings, PipelineConfig, MaintenanceConfig],
    ids=["GateSettings", "PipelineConfig", "MaintenanceConfig"],
)
def test_d01_the_gate_deadline_defaults_to_seven_days(config):
    """NFR-P7-01. No default may be lower: a 48-hour deadline expires a human's decision early."""
    assert config.model_fields["gate_timeout_hours"].default == DEADLINE_HOURS


# --- temporal: decisions answered and read on a real test server ---------------------------------


def _sha(document) -> str:
    return hashlib.sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()


def _start():
    """A complete GraphStart of the greenfield idea, as a starter writes one (no repository)."""
    from sdlc.contracts.starts import GraphStart, PinnedDocument
    from sdlc.workflows.graph_catalog import build_run_input

    cfg = e2e_config()
    cfg.deploy.enabled = True
    idea = greenfield_idea()
    built = build_run_input(idea, cfg, None)
    graph = built.graph.model_dump(mode="json")
    agent_config = {
        "config": cfg.model_dump(mode="json"),
        "roles": {name: role.model_dump(mode="json") for name, role in built.roles.items()},
    }
    overrides: dict = {}
    return GraphStart(
        project_id=PROJECT,
        company_id="company_1",  # CR-P3-05 §1: a run start names its company
        principal=_person("usr_starter"),
        mode="chain",
        source="api",
        external_ref=None,
        title=idea.title,
        description=idea.description,
        channel="browser",
        graph=PinnedDocument(value=graph, sha=built.graph.content_sha()),
        agent_config=PinnedDocument(value=agent_config, sha=_sha(agent_config)),
        agent_overrides=PinnedDocument(value=overrides, sha=_sha(overrides)),
        budget_usd=None,
        gate_overrides={},
    )


def _activities() -> list:
    return [
        evaluate_gate,
        export_run_artifacts,
        *GIT_FAKES,
        *DEPLOY_FAKES,
        *fake_agent_activities(AGENT_SPECS),
    ]


def _graph():
    from sdlc.workflows.graph import GraphWorkflow

    return GraphWorkflow


SCENARIO_BOUND_S = 120.0
TERMINATE_BOUND_S = 15.0


class _Stop(Exception):
    """A wait the scenario cannot pass: the scenario ends there, and its run is terminated."""


async def _await_status(handle, target: str, timeout_s: float = 30.0) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        if await handle.query(_graph().pending_gate) == target:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {target!r}")


async def _step(results: dict, name: str, call) -> None:
    """Records a step's value, or its refusal as {"error": type}, or its crash. A missing piece
    fails the rows that read it, and no other row."""
    try:
        results[name] = {"value": await call()}
    except WorkflowUpdateFailedError as failure:
        cause = failure.cause
        results[name] = {"error": getattr(cause, "type", None) or type(cause).__name__}
    except Exception as error:  # noqa: BLE001 - recorded for the row that reads it
        results[name] = {"crash": f"{type(error).__name__}: {str(error)[:400]}"}


async def _wait_step(results: dict, name: str, call) -> None:
    """A wait the scenario needs before it can go on: when it does not pass, the scenario stops."""
    await _step(results, name, call)
    if "value" not in results[name]:
        raise _Stop(name)


async def _answer(handle, decision: Decide) -> dict:
    result = await handle.execute_update(_graph().decide, decision)
    return {"result": result.result, "winner": result.winner.id, "winner_kind": result.winner.kind}


async def _terminate(handle, results: dict) -> None:
    """The run is terminated however the scenario ended, so no run is left parked on a gate."""
    try:
        await asyncio.wait_for(handle.terminate("t416 observed the run"), TERMINATE_BOUND_S)
        results["terminated"] = "terminated"
    except Exception as error:  # noqa: BLE001 - recorded: an already finished run says so
        results["terminated"] = f"{type(error).__name__}: {str(error)[:200]}"


async def _observed_run(client, workflow_id: str, body) -> dict:
    """One run, driven by `body(handle, results)` under a bound. A stopped wait, the bound and a
    crash all end the body; the run is terminated in every case."""
    from sdlc.graph.start import start_p7_run

    results: dict = {"workflow_id": workflow_id}
    start = _start()
    handle = await start_p7_run(
        client,
        _graph().run,
        start,
        id=workflow_id,
        task_queue=TASK_QUEUE,
        self_hosted=True,
    )
    try:
        await asyncio.wait_for(body(handle, results), SCENARIO_BOUND_S)
    except _Stop as stop:
        results["stopped_at"] = f"the wait {stop}"
    except TimeoutError:
        results["stopped_at"] = f"the {SCENARIO_BOUND_S:.0f}s bound"
    finally:
        await _terminate(handle, results)
    return results


async def _clarify_body(handle, results: dict) -> None:
    await _wait_step(results, "awaited_clarify", lambda: _await_status(handle, "awaiting:clarify"))
    await _step(results, "cards", lambda: handle.query(_graph().decision_cards))
    await _step(results, "pending", lambda: handle.query(_graph().pending_decisions))
    await _step(
        results,
        "agent",
        lambda: _answer(
            handle,
            _decide(
                _did(handle.id, CLARIFY_KEY), outcome="answer", principal=_agent(), guidance="yes"
            ),
        ),
    )
    await _step(
        results,
        "stale",
        lambda: _answer(
            handle,
            _decide(
                _did(handle.id, CLARIFY_KEY),
                outcome="answer",
                principal=_person("usr_a"),
                version=2,
                guidance="yes",
            ),
        ),
    )
    await _step(
        results,
        "not_offered",
        lambda: _answer(
            handle,
            _decide(
                _did(handle.id, CLARIFY_KEY),
                outcome="approve",
                principal=_person("usr_a"),
                guidance="yes",
            ),
        ),
    )
    await _step(
        results,
        "no_text",
        lambda: _answer(
            handle,
            _decide(_did(handle.id, CLARIFY_KEY), outcome="answer", principal=_person("usr_a")),
        ),
    )
    await _step(
        results,
        "foreign",
        lambda: _answer(
            handle,
            _decide(
                _did("some-other-run", CLARIFY_KEY),
                outcome="answer",
                principal=_person("usr_a"),
                guidance="yes",
            ),
        ),
    )
    await _step(
        results,
        "never_opened",
        lambda: _answer(
            handle,
            _decide(
                _did(handle.id, PLAN_KEY),
                outcome="answer",
                principal=_person("usr_a"),
                guidance="yes",
            ),
        ),
    )
    await _step(
        results,
        "won",
        lambda: _answer(
            handle,
            _decide(
                _did(handle.id, CLARIFY_KEY),
                outcome="answer",
                principal=_person("usr_a"),
                guidance="yes",
            ),
        ),
    )
    await _step(
        results,
        "late",
        lambda: _answer(
            handle,
            _decide(
                _did(handle.id, CLARIFY_KEY),
                outcome="answer",
                principal=_person("usr_b"),
                guidance="no",
            ),
        ),
    )
    await _wait_step(
        results, "awaited_architecture", lambda: _await_status(handle, "awaiting:architecture")
    )


async def _gates_body(handle, results: dict) -> None:
    await _wait_step(results, "awaited_clarify", lambda: _await_status(handle, "awaiting:clarify"))
    await _step(
        results,
        "answered_clarify",
        lambda: handle.signal("answer_question", args=[CLARIFY_KEY, "yes"]),
    )
    await _wait_step(
        results, "awaited_architecture", lambda: _await_status(handle, "awaiting:architecture")
    )
    await _step(results, "cards", lambda: handle.query(_graph().decision_cards))
    await _step(
        results,
        "revise_no_text",
        lambda: _answer(
            handle,
            _decide(
                _did(handle.id, ARCHITECTURE_KEY), outcome="revise", principal=_person("usr_c")
            ),
        ),
    )
    await _step(
        results,
        "approved",
        lambda: _answer(
            handle,
            _decide(
                _did(handle.id, ARCHITECTURE_KEY), outcome="approve", principal=_person("usr_c")
            ),
        ),
    )
    await _wait_step(results, "awaited_plan", lambda: _await_status(handle, "awaiting:plan"))
    await _step(
        results,
        "legacy_signal",
        lambda: handle.signal(
            "submit_gate_decision",
            GateDecision(gate="plan", round=1, outcome=GateOutcome.APPROVE, decided_by="human"),
        ),
    )
    await _step(
        results,
        "legacy_late",
        lambda: _answer(
            handle,
            _decide(_did(handle.id, PLAN_KEY), outcome="approve", principal=_person("usr_d")),
        ),
    )


async def _clarify_scenario(client) -> dict:
    return await _observed_run(client, "t416-clarify", _clarify_body)


async def _gates_scenario(client) -> dict:
    return await _observed_run(client, "t416-gates", _gates_body)


async def _in_env(scenario) -> dict:
    from sdlc.observability.search_attributes import keys
    from sdlc.workflows.deployment import DeploymentWorkflow

    reset_deploy()
    async with await WorkflowEnvironment.start_local(
        data_converter=sdlc_data_converter,
        search_attributes=keys(),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[_graph(), DeploymentWorkflow],
            activities=_activities(),
            plugins=[SdlcPydanticAIPlugin()],
        ):
            return await scenario(env.client)


def _scenario(scenario) -> dict:
    import traceback

    try:
        return asyncio.run(_in_env(scenario))
    except BaseException:  # recorded for the rows that read it, never swallowed
        return {"crash": traceback.format_exc()[-2000:]}


@pytest.fixture(scope="module")
def observed(tmp_path_factory):
    export = tmp_path_factory.mktemp("export")
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("SDLC_EXPORT_ROOT", str(export))
        environment.setenv("SDLC_MEMORY_ENABLED", "false")
        return {
            "clarify": _scenario(_clarify_scenario),
            "gates": _scenario(_gates_scenario),
        }


def _got(observed: dict, scenario: str, step: str) -> dict:
    run = observed[scenario]
    if "crash" in run:
        pytest.fail(
            f"the {scenario} scenario crashed before {step}:\n{run['crash']}", pytrace=False
        )
    if step not in run:
        pytest.fail(
            f"no result for {step}: the {scenario} run stopped at {run.get('stopped_at')}",
            pytrace=False,
        )
    value = run[step]
    if "crash" in value:
        pytest.fail(f"{step} crashed:\n{value['crash']}", pytrace=False)
    return value


@pytest.mark.temporal
def test_t01_an_open_clarify_is_one_card_with_its_role_its_project_and_its_one_answer(observed):
    cards = _got(observed, "clarify", "cards")["value"]
    assert len(cards) == 1, cards
    card = cards[0]
    assert card.decision_id == _did(observed["clarify"]["workflow_id"], CLARIFY_KEY)
    assert card.kind == "clarify" and card.role == "product_owner"
    assert card.project_id == PROJECT
    assert [(a.outcome, a.requires_text) for a in card.answers] == [("answer", True)]


@pytest.mark.temporal
def test_t02_the_existing_pending_decisions_query_still_lists_the_question(observed):
    pending = _got(observed, "clarify", "pending")["value"]
    keys = [item["key"] if isinstance(item, dict) else item.key for item in pending]
    assert keys == [CLARIFY_KEY]


@pytest.mark.temporal
def test_t03_an_agent_session_cannot_answer_a_decision(observed):
    assert _got(observed, "clarify", "agent") == {"error": "not_a_person"}


@pytest.mark.temporal
def test_t04_a_stale_version_is_refused(observed):
    assert _got(observed, "clarify", "stale") == {"error": "decision_stale"}


@pytest.mark.temporal
def test_t05_an_outcome_the_card_does_not_offer_is_refused(observed):
    assert _got(observed, "clarify", "not_offered") == {"error": "decision_invalid"}


@pytest.mark.temporal
def test_t06_an_answer_that_needs_text_without_it_is_refused(observed):
    assert _got(observed, "clarify", "no_text") == {"error": "decision_invalid"}


@pytest.mark.temporal
def test_t07_another_runs_decision_id_is_unknown_here(observed):
    assert _got(observed, "clarify", "foreign") == {"error": "decision_unknown"}


@pytest.mark.temporal
def test_t08_a_key_never_opened_is_unknown(observed):
    assert _got(observed, "clarify", "never_opened") == {"error": "decision_unknown"}


@pytest.mark.temporal
def test_t09_the_first_answer_wins_and_names_its_winner(observed):
    won = _got(observed, "clarify", "won")["value"]
    assert won == {"result": "won", "winner": "usr_a", "winner_kind": "person"}


@pytest.mark.temporal
def test_t10_a_later_answer_is_late_names_the_winner_and_the_run_goes_on(observed):
    late = _got(observed, "clarify", "late")["value"]
    assert late == {"result": "late", "winner": "usr_a", "winner_kind": "person"}
    assert _got(observed, "clarify", "awaited_architecture") == {"value": None}


@pytest.mark.temporal
def test_t11_an_architecture_card_offers_approve_revise_with_text_and_reject(observed):
    cards = _got(observed, "gates", "cards")["value"]
    assert len(cards) == 1, cards
    card = cards[0]
    assert card.kind == "gate.architecture" and card.role == "tech_lead"
    assert [(a.outcome, a.requires_text) for a in card.answers] == [
        ("approve", False),
        ("revise", True),
        ("reject", False),
    ]


@pytest.mark.temporal
def test_t12_a_revise_without_guidance_is_refused_and_the_gate_stays_open(observed):
    assert _got(observed, "gates", "revise_no_text") == {"error": "decision_invalid"}


@pytest.mark.temporal
def test_t13_an_approve_decides_the_gate_for_the_principal_who_gave_it(observed):
    value = _got(observed, "gates", "approved")["value"]
    assert value == {"result": "won", "winner": "usr_c", "winner_kind": "person"}


@pytest.mark.temporal
def test_t14_a_decision_made_by_the_legacy_signal_names_the_unknown_winner(observed):
    assert _got(observed, "gates", "legacy_signal") == {"value": None}
    value = _got(observed, "gates", "legacy_late")["value"]
    assert value == {"result": "late", "winner": "unknown", "winner_kind": "person"}
