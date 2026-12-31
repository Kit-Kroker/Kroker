"""027 T416 adversarial rows: the decision contract under races, stale answers and replay.

`tests/graph_workflow/test_decide_contract.py` (another seat's) pins the contract's own rows. These
rows try the ways an answer could still win twice, be read as someone else's, or change a run that
has already been decided:

- the pure edges: a decision id the codec does not accept, a version that is not a whole positive
  number, a text that is blank, an address key that collides or is not url-safe, and a card whose
  bound counts bytes instead of characters;
- a race: four concurrent answers to one open gate, of which exactly one wins and the others are
  late with that winner; a 3 MB answer that does not wedge the run;
- the order of refusals: a stale version, a non-person or a foreign id is refused as such even on a
  key that is already decided, never answered as late;
- hostile outcomes: a case change, a homoglyph, and a revise with no guidance, none of which moves
  the gate;
- a legacy GateDecision naming its reviewer, which the next answer must name as the winner;
- a timeout that closes a gate, and an answer after it, which is late and names the system;
- replay: the history of the whole run, with its races, replays with no nondeterminism, and each
  accepted answer (won or late) is one update event, each refusal none.

The pure rows import `sdlc.pending` and `sdlc.contracts.ids` lazily, so a missing piece fails its
own rows. The race scenario is one run on a test server with the registry's keys; the timeout
scenario is one run of the graph input (which writes no search attribute) on a time-skipping
server, where the clock moves only by `env.sleep`. Each step records its own result or refusal.

ASSUMPTIONS, marked where they appear: a validator refusal writes no history event (the contract
says so); a late answer is an accepted update and so writes one; a 3 MB answer may be refused by the
client or the server, and the row only requires that the run still answers afterwards.
"""

from __future__ import annotations

import asyncio
import base64
import importlib
import traceback
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from temporalio.api.enums.v1 import EventType
from temporalio.client import WorkflowUpdateFailedError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, Worker

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.contracts.principals import AgentSessionRef, OnBehalfOf, Principal
from sdlc.contracts.search_attributes import SEARCH_ATTRIBUTES
from sdlc.contracts.signals import Decide
from sdlc.converter import sdlc_data_converter
from sdlc.core.models import GateDecision, GateOutcome, TimeoutAction, gate_key
from sdlc.demo.fakes import notify as dry_run_notify
from sdlc.observability.activities import export_run_artifacts
from sdlc.stages.merge.activities import evaluate_gate
from sdlc.workflows.graph_catalog import build_run_input
from tests.fakes.canned import AGENT_SPECS, QUESTION_IDS, e2e_config, greenfield_idea
from tests.fakes.fake_activities import GIT_FAKES
from tests.fakes.fake_agents import fake_agent_activities
from tests.fakes.fake_deploy import DEPLOY_FAKES
from tests.fakes.fake_deploy import reset as reset_deploy

TASK_QUEUE = "t416-chaos"
PROJECT = "prj_chaos"
T0 = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
CLARIFY_KEY = QUESTION_IDS[0]
ARCHITECTURE_KEY = gate_key("architecture", 1)
PLAN_KEY = gate_key("plan", 1)
DEPLOY_KEY = gate_key("deploy", 1)
HUGE_TEXT = "x" * 3_000_000
HOSTILE_TEXT = "yes\u202e\x00 '\"</script>\n\u200b  done"


# --- builders ------------------------------------------------------------------------------------


def _pending():
    return importlib.import_module("sdlc.pending")


def _ids():
    return importlib.import_module("sdlc.contracts.ids")


def _did(workflow_id: str, key: str) -> str:
    return _ids().encode_decision_id(workflow_id, _pending().address_key(key))


def _literal_did(workflow_id: str, key: str) -> str:
    """The contract's address, written out here so that the Decide-construction rows do not
    depend on sdlc.pending: base64url of the key's UTF-8, no padding."""
    address = base64.urlsafe_b64encode(key.encode("utf-8")).decode("ascii").rstrip("=")
    return _ids().encode_decision_id(workflow_id, address)


def _person(person_id: str) -> Principal:
    return Principal(id=person_id, kind="person")


def _kroker() -> Principal:
    return Principal(id="kroker", kind="kroker")


def _agent() -> Principal:
    return Principal(
        id="ses_t416c",
        kind="agent_session",
        agent_session=AgentSessionRef(
            role="builder", on_behalf_of=OnBehalfOf(type="person", id="usr_a")
        ),
    )


def _decide(
    decision_id: str, *, outcome: str, principal: Principal, version: int = 1, guidance=None
) -> Decide:
    return Decide(
        decision_id=decision_id,
        decision_version=version,
        outcome=outcome,
        guidance=guidance,
        principal=principal,
        channel="browser",
    )


def _sha(document) -> str:
    import hashlib
    import json

    return hashlib.sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()


def _start(*, cfg=None):
    """A complete GraphStart of the greenfield idea, the way a starter writes one."""
    from sdlc.contracts.starts import GraphStart, PinnedDocument

    cfg = cfg or e2e_config()
    cfg.deploy.enabled = True
    idea = greenfield_idea()
    built = build_run_input(idea, cfg, None)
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
        graph=PinnedDocument(
            value=built.graph.model_dump(mode="json"), sha=built.graph.content_sha()
        ),
        agent_config=PinnedDocument(value=agent_config, sha=_sha(agent_config)),
        agent_overrides=PinnedDocument(value=overrides, sha=_sha(overrides)),
        budget_usd=None,
        gate_overrides={},
    )


def _keys():
    from temporalio.common import SearchAttributeKey

    makers = {
        "Keyword": SearchAttributeKey.for_keyword,
        "KeywordList": SearchAttributeKey.for_keyword_list,
        "Text": SearchAttributeKey.for_text,
        "Int": SearchAttributeKey.for_int,
    }
    return [
        makers[str(getattr(attribute.type, "value", attribute.type))](name)
        for name, attribute in SEARCH_ATTRIBUTES.items()
    ]


def _activities() -> list:
    return [
        evaluate_gate,
        dry_run_notify,
        export_run_artifacts,
        *GIT_FAKES,
        *DEPLOY_FAKES,
        *fake_agent_activities(AGENT_SPECS),
    ]


# --- the scenario plumbing -----------------------------------------------------------------------


async def _await_status(handle, target: str, timeout_s: float = 60.0) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        if await handle.query("pending_gate") == target:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {target!r}")


async def _step(results: dict, name: str, call) -> None:
    """Records a step's value, or its refusal as {"error": type}, or its crash."""
    try:
        results[name] = {"value": await call()}
    except WorkflowUpdateFailedError as failure:
        cause = failure.cause
        results[name] = {"error": getattr(cause, "type", None) or type(cause).__name__}
    except Exception as error:  # noqa: BLE001 - recorded for the rows that read it
        results[name] = {"crash": f"{type(error).__name__}: {str(error)[:400]}"}


async def _answer(handle, decision: Decide) -> dict:
    from sdlc.workflows.graph import GraphWorkflow

    result = await handle.execute_update(GraphWorkflow.decide, decision)
    return {"result": result.result, "winner": result.winner.id, "winner_kind": result.winner.kind}


async def _race(handle, decisions: list[Decide]) -> list[dict]:
    """The answers sent at once: each either a result or the type of its refusal."""

    async def one(decision: Decide) -> dict:
        try:
            return await _answer(handle, decision)
        except WorkflowUpdateFailedError as failure:
            return {"error": getattr(failure.cause, "type", None) or type(failure.cause).__name__}

    return list(await asyncio.gather(*(one(d) for d in decisions)))


def _card_ids(cards) -> list[str]:
    return [item["decision_id"] if isinstance(item, dict) else item.decision_id for item in cards]


async def _accepted_update_count(handle) -> int:
    count = 0
    async for event in handle.fetch_history_events():
        if event.event_type == EventType.EVENT_TYPE_WORKFLOW_EXECUTION_UPDATE_ACCEPTED:
            count += 1
    return count


async def _race_scenario(env) -> dict:
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow

    results: dict = {}
    reset_deploy()
    async with Worker(
        env.client,
        task_queue=TASK_QUEUE,
        workflows=[GraphWorkflow, DeploymentWorkflow],
        activities=_activities(),
        plugins=[SdlcPydanticAIPlugin()],
    ):
        handle = await env.client.start_workflow(
            GraphWorkflow.run, _start(), id=f"t416c-{uuid.uuid4()}", task_queue=TASK_QUEUE
        )
        wid = handle.id
        results["workflow_id"] = wid
        await _step(results, "awaited_clarify", lambda: _await_status(handle, "awaiting:clarify"))
        # the clarify gate is closed by the legacy signal, so the race below does not depend on
        # the new address path; the late huge answer on clarify is the one decide here
        await _step(
            results,
            "clarify_by_signal",
            lambda: handle.signal(GraphWorkflow.answer_question, args=[CLARIFY_KEY, "yes"]),
        )
        await _step(
            results,
            "clarify_late_huge",
            lambda: _answer(
                handle,
                _decide(
                    _did(wid, CLARIFY_KEY),
                    outcome="answer",
                    principal=_person("usr_b"),
                    guidance=HUGE_TEXT,
                ),
            ),
        )
        await _step(
            results,
            "clarify_late",
            lambda: _answer(
                handle,
                _decide(
                    _did(wid, CLARIFY_KEY),
                    outcome="answer",
                    principal=_person("usr_b"),
                    guidance="yes, use the defaults",
                ),
            ),
        )
        await _step(results, "alive_after_huge", lambda: handle.query("pending_gate"))
        await _step(
            results, "awaited_architecture", lambda: _await_status(handle, "awaiting:architecture")
        )
        await _step(results, "cards_architecture", lambda: handle.query("decision_cards"))
        await _step(
            results,
            "race",
            lambda: _race(
                handle,
                [
                    _decide(_did(wid, ARCHITECTURE_KEY), outcome="approve", principal=_person(who))
                    for who in ("usr_a", "usr_b", "usr_a", "usr_c")
                ],
            ),
        )
        await _step(results, "awaited_plan", lambda: _await_status(handle, "awaiting:plan"))
        await _step(results, "cards_after_race", lambda: handle.query("decision_cards"))
        await _step(
            results,
            "kroker_on_plan",
            lambda: _answer(
                handle, _decide(_did(wid, PLAN_KEY), outcome="approve", principal=_kroker())
            ),
        )
        await _step(
            results,
            "agent_on_plan",
            lambda: _answer(
                handle, _decide(_did(wid, PLAN_KEY), outcome="approve", principal=_agent())
            ),
        )
        await _step(
            results,
            "stale_on_plan",
            lambda: _answer(
                handle,
                _decide(
                    _did(wid, PLAN_KEY), outcome="approve", principal=_person("usr_a"), version=2
                ),
            ),
        )
        await _step(
            results,
            "stale_on_decided",
            lambda: _answer(
                handle,
                _decide(
                    _did(wid, ARCHITECTURE_KEY),
                    outcome="approve",
                    principal=_person("usr_a"),
                    version=2,
                ),
            ),
        )
        await _step(
            results,
            "non_person_on_decided",
            lambda: _answer(
                handle, _decide(_did(wid, ARCHITECTURE_KEY), outcome="approve", principal=_kroker())
            ),
        )
        await _step(
            results,
            "cross_workflow",
            lambda: _answer(
                handle,
                _decide(
                    _did("some-other-run", PLAN_KEY), outcome="approve", principal=_person("usr_a")
                ),
            ),
        )
        await _step(
            results,
            "never_opened",
            lambda: _answer(
                handle, _decide(_did(wid, "plan#9"), outcome="approve", principal=_person("usr_a"))
            ),
        )
        await _step(
            results,
            "outcome_case",
            lambda: _answer(
                handle, _decide(_did(wid, PLAN_KEY), outcome="APPROVE", principal=_person("usr_a"))
            ),
        )
        await _step(
            results,
            "outcome_homoglyph",
            lambda: _answer(
                handle,
                _decide(_did(wid, PLAN_KEY), outcome="\u0430pprove", principal=_person("usr_a")),
            ),
        )
        await _step(
            results,
            "revise_without_guidance",
            lambda: _answer(
                handle, _decide(_did(wid, PLAN_KEY), outcome="revise", principal=_person("usr_a"))
            ),
        )
        await _step(results, "still_open", lambda: handle.query("pending_gate"))
        await _step(
            results,
            "legacy_plan",
            lambda: handle.signal(
                "submit_gate_decision",
                GateDecision(
                    gate="plan",
                    round=1,
                    outcome=GateOutcome.APPROVE,
                    decided_by="human",
                    reviewer="usr_legacy",
                ),
            ),
        )
        await _step(
            results,
            "plan_late",
            lambda: _answer(
                handle, _decide(_did(wid, PLAN_KEY), outcome="approve", principal=_person("usr_a"))
            ),
        )
        await _step(results, "awaited_deploy", lambda: _await_status(handle, "awaiting:deploy"))
        await _step(
            results,
            "deploy_won",
            lambda: _answer(
                handle,
                _decide(_did(wid, DEPLOY_KEY), outcome="approve", principal=_person("usr_a")),
            ),
        )
        await _step(
            results,
            "result",
            lambda: asyncio.wait_for(handle.result(), 180),
        )
        results["accepted_updates"] = await _accepted_update_count(handle)
        await _step(
            results,
            "replay",
            lambda: _replay(handle),
        )
    return results


async def _replay(handle) -> None:
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow

    replayer = Replayer(
        workflows=[GraphWorkflow, DeploymentWorkflow],
        data_converter=sdlc_data_converter,
        plugins=[SdlcPydanticAIPlugin()],
    )
    await replayer.replay_workflow(await handle.fetch_history())


async def _timeout_scenario(env) -> dict:
    """One run on a time-skipping server whose clock moves only by env.sleep.

    The clarify question is answered through the existing answer_question signal, so this
    scenario depends on the new decide path only for the late answer and the plan answer.
    The architecture gate times out (APPROVE) after the first hour; the plan gate holds, so
    its own timer does not fire inside the 65 minutes slept.
    """
    from sdlc.core.models import GateConfig
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow

    results: dict = {}
    reset_deploy()
    cfg = e2e_config()
    cfg.deploy.enabled = True
    cfg.gate_timeout_hours = 1
    cfg.gates["architecture"] = GateConfig(on_timeout=TimeoutAction.APPROVE)
    cfg.gates["plan"] = GateConfig(on_timeout=TimeoutAction.HOLD)
    run_input = build_run_input(greenfield_idea(), cfg, None)
    with env.auto_time_skipping_disabled():
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[GraphWorkflow, DeploymentWorkflow],
            activities=_activities(),
            plugins=[SdlcPydanticAIPlugin()],
        ):
            handle = await env.client.start_workflow(
                GraphWorkflow.run, run_input, id=f"t416t-{uuid.uuid4()}", task_queue=TASK_QUEUE
            )
            results["workflow_id"] = handle.id
            await _step(
                results, "awaited_clarify", lambda: _await_status(handle, "awaiting:clarify")
            )
            await _step(
                results,
                "clarify_answered",
                lambda: handle.signal(GraphWorkflow.answer_question, args=[CLARIFY_KEY, "yes"]),
            )
            await _step(
                results,
                "awaited_architecture",
                lambda: _await_status(handle, "awaiting:architecture"),
            )
            await _step(results, "slept", lambda: env.sleep(timedelta(minutes=65)))
            await _step(results, "awaited_plan", lambda: _await_status(handle, "awaiting:plan"))
            await _step(
                results,
                "late_after_timeout",
                lambda: _answer(
                    handle,
                    _decide(
                        _did(handle.id, ARCHITECTURE_KEY),
                        outcome="approve",
                        principal=_person("usr_a"),
                    ),
                ),
            )
            await _step(results, "cards_after_late", lambda: handle.query("decision_cards"))
            await _step(
                results,
                "plan_won",
                lambda: _answer(
                    handle,
                    _decide(
                        _did(handle.id, PLAN_KEY), outcome="approve", principal=_person("usr_a")
                    ),
                ),
            )
    return results


def _scenario(scenario, *, time_skipping: bool) -> dict:
    async def run() -> dict:
        make = (
            WorkflowEnvironment.start_time_skipping
            if time_skipping
            else WorkflowEnvironment.start_local
        )
        kwargs = {"data_converter": sdlc_data_converter}
        if not time_skipping:
            kwargs["search_attributes"] = _keys()
        async with await make(**kwargs) as env:
            return await scenario(env)

    try:
        return asyncio.run(run())
    except BaseException:  # recorded for the rows that read it, never swallowed
        return {"crash": traceback.format_exc()[-2000:]}


@pytest.fixture(scope="module")
def observed(tmp_path_factory):
    export = tmp_path_factory.mktemp("export")
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("SDLC_EXPORT_ROOT", str(export))
        environment.setenv("SDLC_MEMORY_ENABLED", "false")
        return {
            "race": _scenario(_race_scenario, time_skipping=False),
            "timeout": _scenario(_timeout_scenario, time_skipping=True),
        }


def _got(observed: dict, scenario: str, step: str):
    run = observed[scenario]
    if "crash" in run:
        pytest.fail(
            f"the {scenario} scenario crashed before {step}:\n{run['crash']}", pytrace=False
        )
    assert step in run, f"no result recorded for {step}"
    value = run[step]
    if "crash" in value:
        pytest.fail(f"{step} crashed:\n{value['crash']}", pytrace=False)
    if "error" in value:  # a refusal is its own answer: {"error": type}
        return value
    return value["value"]


# --- pure: the edges of the decision contract ----------------------------------------------------


MALFORMED_IDS = ["", "dec_", "dec_!!!", "dec_AAA=", "did_AAAA", "dec_\n", "dec_ab cd", "DEC_AAAA"]


@pytest.mark.parametrize("value", MALFORMED_IDS)
def test_p01_decide_refuses_an_id_the_codec_does_not_accept(value):
    with pytest.raises(ValidationError):
        _decide(value, outcome="approve", principal=_person("usr_a"))


@pytest.mark.parametrize("version", [0, -1, True, "1", 1.0, None])
def test_p02_decide_refuses_a_version_that_is_not_a_whole_positive_number(version):
    with pytest.raises(ValidationError):
        _decide(
            _literal_did("wf", CLARIFY_KEY),
            outcome="answer",
            principal=_person("usr_a"),
            version=version,
        )


@pytest.mark.parametrize("text", ["", "   ", "\n\t", "\u00a0"])
def test_p03_decide_refuses_a_blank_outcome_or_guidance(text):
    with pytest.raises(ValidationError):
        _decide(_literal_did("wf", CLARIFY_KEY), outcome=text, principal=_person("usr_a"))
    with pytest.raises(ValidationError):
        _decide(
            _literal_did("wf", CLARIFY_KEY),
            outcome="answer",
            principal=_person("usr_a"),
            guidance=text,
        )


HOSTILE_KEYS = [
    "plan#1",
    "plan#2",
    "task:T1#1",
    "task:T1#10",
    "",
    "#",
    "/",
    "+",
    "=",
    "é",
    "\x00",
    "plan#1 ",
    "a" * 5000,
]


def test_p04_address_keys_are_distinct_url_safe_and_decode_to_their_key():
    addresses = {key: _pending().address_key(key) for key in HOSTILE_KEYS}
    assert len(set(addresses.values())) == len(HOSTILE_KEYS), "two engine keys share an address"
    for key, address in addresses.items():
        assert not set(address) & set("+/="), f"{key!r} gave {address!r}"
        padded = address + "=" * (-len(address) % 4)
        assert base64.urlsafe_b64decode(padded).decode("utf-8") == key


def _clarify(question_text: str):
    from sdlc.stages.clarify.models import OpenQuestion

    question = OpenQuestion(
        id=CLARIFY_KEY, question=question_text, why_it_matters="why", suggested_answer="yes"
    )
    return _pending().clarify_pending([question], set(), opened_at=T0)[0]


def test_p05_a_card_bound_counts_characters_not_bytes():
    # 4000 code points of 4 bytes each: a byte-count bound would cut this to 1000 characters
    text = "\U0001f600" * 4000
    card = _pending().decision_card(_clarify(text), workflow_id="wf", project_id=PROJECT)
    assert card.lead == text, f"the card kept {len(card.lead)} of 4000 code points"


def test_p06_a_card_text_over_the_bound_is_refused_or_cut_to_the_bound_in_characters():
    text = "\U0001f600" * 4001
    try:
        card = _pending().decision_card(_clarify(text), workflow_id="wf", project_id=PROJECT)
    except ValueError:
        return  # refused: the contract allows it
    assert len(card.lead) == 4000, f"a cut card kept {len(card.lead)} code points, not 4000"


# --- Temporal: the race, the refusals, the legacy winner, replay ---------------------------------


@pytest.mark.temporal
def test_r01_a_clarify_closed_by_the_legacy_signal_names_unknown_as_the_late_winner(observed):
    value = _got(observed, "race", "clarify_late")
    assert value == {"result": "late", "winner": "unknown", "winner_kind": "person"}, value


@pytest.mark.temporal
def test_r02_a_three_megabyte_late_answer_is_refused_and_the_run_still_answers(observed):
    # The client's 2 MiB payload cap (sdlc.converter.PayloadTooLargeError) refuses the 3 MB
    # answer before it is sent. That refusal is the platform's correct behaviour, and it must be
    # the refusal: any other outcome (accepted, or another crash) fails here. The run must still
    # answer queries afterwards.
    assert "clarify_late_huge" in observed["race"], "the 3 MB step never ran"
    step = observed["race"]["clarify_late_huge"]
    assert step.get("crash", "").startswith("PayloadTooLargeError"), (
        f"the 3 MB answer was not refused by the payload cap: {step}"
    )
    alive = _got(observed, "race", "alive_after_huge")
    # None is a valid status between gates; a crash in the query would already have failed _got
    assert alive is None or isinstance(alive, str), f"unexpected status: {alive!r}"


@pytest.mark.temporal
def test_r03_the_architecture_card_is_the_one_open_decision(observed):
    cards = _got(observed, "race", "cards_architecture")
    assert _card_ids(cards) == [_did(observed["race"]["workflow_id"], ARCHITECTURE_KEY)]


@pytest.mark.temporal
def test_r04_of_four_concurrent_answers_exactly_one_wins_and_the_rest_are_late_with_it(observed):
    answers = _got(observed, "race", "race")
    results = [a for a in answers if "result" in a]
    assert [a["result"] for a in results].count("won") == 1, answers
    winner = next(a for a in results if a["result"] == "won")
    late = [a for a in results if a["result"] == "late"]
    assert len(late) == len(results) - 1, answers
    assert all(a["winner"] == winner["winner"] for a in late), answers


@pytest.mark.temporal
def test_r05_once_the_race_is_decided_the_architecture_is_closed_and_the_plan_is_open(observed):
    cards = _got(observed, "race", "cards_after_race")
    assert _card_ids(cards) == [_did(observed["race"]["workflow_id"], PLAN_KEY)]


@pytest.mark.temporal
@pytest.mark.parametrize(
    ("step", "want"),
    [
        ("kroker_on_plan", "not_a_person"),
        ("agent_on_plan", "not_a_person"),
        ("stale_on_plan", "decision_stale"),
        ("stale_on_decided", "decision_stale"),
        ("non_person_on_decided", "not_a_person"),
        ("cross_workflow", "decision_unknown"),
        ("never_opened", "decision_unknown"),
        ("outcome_case", "decision_invalid"),
        ("outcome_homoglyph", "decision_invalid"),
        ("revise_without_guidance", "decision_invalid"),
    ],
)
def test_r06_a_refusal_is_its_type_even_on_a_decided_or_open_key(observed, step, want):
    assert _got(observed, "race", step) == {"error": want}, step


@pytest.mark.temporal
def test_r07_a_refused_answer_leaves_the_gate_open(observed):
    assert _got(observed, "race", "still_open") == "awaiting:plan"


@pytest.mark.temporal
def test_r08_a_legacy_decision_with_a_reviewer_names_that_reviewer_as_the_winner(observed):
    value = _got(observed, "race", "plan_late")
    assert value == {"result": "late", "winner": "usr_legacy", "winner_kind": "person"}, value


@pytest.mark.temporal
def test_r09_the_run_goes_on_after_the_late_answers(observed):
    _got(observed, "race", "awaited_deploy")
    value = _got(observed, "race", "deploy_won")
    assert value["result"] == "won" and value["winner"] == "usr_a", value


@pytest.mark.temporal
def test_r10_replay_of_the_run_with_its_races_is_deterministic(observed):
    _got(observed, "race", "result")  # a replay of an unfinished run proves nothing
    _got(observed, "race", "replay")


@pytest.mark.temporal
def test_r11_each_accepted_answer_is_one_update_event_and_no_refusal_is_one(observed):
    # Exact: each won or late answer writes one accepted-update event, and the refusals in this
    # run (validator and ApplicationError types) write none. The contract does not spell out the
    # ApplicationError case, so a later change that writes events for refusals fails this row.
    race_answers = _got(observed, "race", "race")
    single = ("clarify_late", "plan_late", "deploy_won")
    singles = [_got(observed, "race", step) for step in single]
    answered = sum(1 for a in race_answers if "result" in a)
    answered += sum(1 for a in singles if "result" in a)
    accepted = observed["race"].get("accepted_updates")
    assert answered >= 1, "no answer was recorded, so the count proves nothing"
    assert accepted == answered, f"{accepted} update events for {answered} answered decisions"


@pytest.mark.temporal
def test_t01_the_gate_closes_on_its_timeout_and_the_answer_after_it_names_the_system(observed):
    _got(observed, "timeout", "awaited_plan")  # reaching the plan gate is the precondition
    late = _got(observed, "timeout", "late_after_timeout")
    assert late == {"result": "late", "winner": "kroker", "winner_kind": "kroker"}, late


@pytest.mark.temporal
def test_t02_the_late_answer_after_a_timeout_changes_nothing(observed):
    cards = _got(observed, "timeout", "cards_after_late")
    assert _card_ids(cards) == [_did(observed["timeout"]["workflow_id"], PLAN_KEY)], cards


@pytest.mark.temporal
def test_t03_the_plan_is_still_answerable_after_the_late_answer(observed):
    value = _got(observed, "timeout", "plan_won")
    assert value["result"] == "won", value
