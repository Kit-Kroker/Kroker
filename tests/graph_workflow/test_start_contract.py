"""027 T415: the engine's start contract: a GraphStart runs, and says what it is (ADR-31, CR-P3-05).

Three halves.

- Pure rows (no server). `run_input_from` turns a GraphStart into the run input the workflow runs
  on (r01..r08). `sdlc.observability.search_attributes` names the attributes and types their values
  (a01..a08). `sdlc.graph.start.start_p7_run` hands the GraphStart to the client with its timeout,
  its priority and, only when self-hosted, the title (c01..c04).
- Temporal rows. A real test server with the search attributes registered, and the fakes of
  tests/fakes (the scripted agents, git and deploy activities of test_run_ceiling.py). Each outcome
  is one run, observed at its gates: the start upsert, the open and closed decisions, the stage
  marks, the final outcome, the upserts' history. Each scenario is one asyncio run in a module
  fixture; a scenario that crashes records its traceback, and each row reports it.
- A GraphRunInput run emits no new command (t14): the recorded histories and goldens do not move.

Every row is RED until the start path and the search attributes exist. Two shapes the contract
leaves open are pinned here, and marked where they appear: the stage a run shows while a gate is
open must be a non-empty sorted list of canonical stages, and an empty list attribute reads as []
when the server omits it from a describe (the upsert history shows it as written).
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.benchmarks.heatmap import CANONICAL_STAGES
from sdlc.contracts.search_attributes import SEARCH_ATTRIBUTES
from sdlc.converter import sdlc_data_converter
from sdlc.core.models import GateDecision, GateOutcome, PipelineConfig
from sdlc.observability.activities import export_run_artifacts
from sdlc.stages.merge.activities import evaluate_gate
from tests.fakes.canned import AGENT_SPECS, QUESTION_IDS, e2e_config, greenfield_idea
from tests.fakes.fake_activities import GIT_FAKES, git_fakes_except
from tests.fakes.fake_agents import fake_agent_activities
from tests.fakes.fake_deploy import DEPLOY_FAKES
from tests.fakes.fake_deploy import reset as reset_deploy

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO / "src" / "sdlc" / "workflows"
PATCH_MARKER = 'workflow.patched("p7-search-attributes")'
GRAPH_PACKAGE = REPO / "src" / "sdlc" / "graph"
TASK_QUEUE = "t415-start"
PROJECT = "prj_alpha"
EXTERNAL_REF = "issue-42"
FORBIDDEN_FROM_THE_WORKFLOW = (
    "KrokerCompanyId",
    "KrokerArm",
    "KrokerCriteriaVerified",
    "KrokerClaimsUsed",
)
STALL_BOUND_S = 3


# --- builders ----------------------------------------------------------------------------------


def _sha(document) -> str:
    return hashlib.sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()


def _cfg(*, stall_s: int | None = None):
    cfg = e2e_config()
    cfg.deploy.enabled = True
    if stall_s is not None:
        cfg.stall_timeout_s = stall_s
    return cfg


def _start(
    *,
    cfg=None,
    external_ref: str | None = EXTERNAL_REF,
    budget_usd: float | None = None,
    agent_overrides: dict | None = None,
    gate_overrides: dict | None = None,
):
    """A complete GraphStart of the greenfield idea, the way a starter writes one."""
    from sdlc.contracts.principals import Principal
    from sdlc.contracts.starts import GraphStart, PinnedDocument
    from sdlc.workflows.graph_catalog import build_run_input

    cfg = cfg or _cfg()
    idea = greenfield_idea()
    built = build_run_input(idea, cfg, None)
    graph = built.graph.model_dump(mode="json")
    agent_config = {
        "config": cfg.model_dump(mode="json"),
        "roles": {name: role.model_dump(mode="json") for name, role in built.roles.items()},
    }
    overrides = agent_overrides or {}
    return GraphStart(
        project_id=PROJECT,
        company_id="company_1",  # CR-P3-05 §1: a run start names its company
        principal=Principal(id="usr_t415", kind="person"),
        mode="chain",
        source="api",
        external_ref=external_ref,
        title=idea.title,
        description=idea.description,
        channel="browser",
        graph=PinnedDocument(value=graph, sha=built.graph.content_sha()),
        agent_config=PinnedDocument(value=agent_config, sha=_sha(agent_config)),
        agent_overrides=PinnedDocument(value=overrides, sha=_sha(overrides)),
        budget_usd=budget_usd,
        gate_overrides=gate_overrides or {},
    )


def _with_agent_config(start, config: dict | None = None, roles: dict | None = None):
    """The start with its pinned agent config replaced (the document's sha is re-taken)."""
    from sdlc.contracts.starts import PinnedDocument

    current = start.agent_config.value
    document = {
        "config": current["config"] if config is None else config,
        "roles": current["roles"] if roles is None else roles,
    }
    return start.model_copy(
        update={"agent_config": PinnedDocument(value=document, sha=_sha(document))}
    )


def _run_input(start):
    from sdlc.workflows.models import run_input_from

    return run_input_from(start)


# --- pure: run_input_from ----------------------------------------------------------------------


def test_r01_a_start_becomes_the_run_input_of_its_graph_and_project_with_no_repository():
    from sdlc.core.models import ProjectMode
    from sdlc.graph.model import PipelineGraph

    start = _start()
    run = _run_input(start)
    assert run.graph == PipelineGraph.model_validate(start.graph.value)
    assert run.cfg.project_key == PROJECT
    assert run.cfg.run_budget_usd == 0, "no budget means no limit: the run budget reads 0"
    assert run.idea.title == greenfield_idea().title
    assert run.idea.description == greenfield_idea().description
    assert run.idea.mode == ProjectMode.GREENFIELD
    assert run.idea.repo_url is None, "a GraphStart carries no repository (CR-P3-05)"
    assert run.seeded is None


def test_r02_the_budget_is_the_run_budget():
    assert _run_input(_start(budget_usd=12.5)).cfg.run_budget_usd == 12.5


# The fields a complete config's JSON carries: the two queue fields are omitted from the dump when
# None (exclude_if, a pre-024 payload still loads), so their absence is the dump's own shape.
DUMPED_FIELDS = list(PipelineConfig().model_dump(mode="json"))
OMITTED_WHEN_NONE = ("harness_queue", "light_queue")


@pytest.mark.parametrize("field", DUMPED_FIELDS)
def test_r03_a_config_missing_any_field_is_refused(field):
    start = _start()
    config = dict(start.agent_config.value["config"])
    del config[field]
    with pytest.raises(ValueError):
        _run_input(_with_agent_config(start, config=config))


def test_r09_a_config_that_omits_the_queue_fields_the_dump_omits_is_accepted():
    start = _start()
    config = dict(start.agent_config.value["config"])
    for field in OMITTED_WHEN_NONE:
        config.pop(field, None)
    assert all(field not in config for field in OMITTED_WHEN_NONE)
    assert _run_input(_with_agent_config(start, config=config)).cfg.project_key == PROJECT


def test_r04_an_agent_override_is_merged_over_its_role_and_no_other_role_moves():
    base = _start()
    roles = base.agent_config.value["roles"]
    target, other = sorted(roles)[0], sorted(roles)[-1]
    run = _run_input(_start(agent_overrides={target: {"model": "override/model-x"}}))
    assert run.roles[target].model == "override/model-x"
    if other != target:
        assert run.roles[other].model == roles[other].get("model")


def test_r05_an_override_of_an_unknown_role_is_refused():
    with pytest.raises(ValueError):
        _run_input(_start(agent_overrides={"no_such_role": {"model": "x/y"}}))


def test_r06_a_gate_override_is_merged_into_its_gate_for_this_run_only():
    run = _run_input(_start(gate_overrides={"plan": {"policy": "soft"}}))
    assert run.cfg.gates["plan"].policy == "soft"
    assert run.cfg.gates["clarify"].policy == "hard", "an override names one gate"


def test_r07_an_invalid_graph_is_refused():
    start = _start()
    broken = start.model_copy(update={"graph": start.graph.model_copy(update={"value": {"x": 1}})})
    with pytest.raises(ValueError):
        _run_input(broken)


def test_r08_a_missing_field_is_refused_even_when_the_environment_would_supply_it(monkeypatch):
    """The config is complete or refused: a default would read the worker's environment."""
    for field in DUMPED_FIELDS:
        monkeypatch.setenv(field.upper(), "999")
        monkeypatch.setenv(f"SDLC_{field.upper()}", "999")
    start = _start()
    config = dict(start.agent_config.value["config"])
    del config["stall_timeout_s"]
    with pytest.raises(ValueError):
        _run_input(_with_agent_config(start, config=config))


# --- pure: the search attributes ---------------------------------------------------------------


def _search():
    return importlib.import_module("sdlc.observability.search_attributes")


def test_a01_keys_are_one_per_registry_attribute_with_its_type():
    expect = {"Keyword": "KEYWORD", "KeywordList": "KEYWORD_LIST", "Text": "TEXT", "Int": "INT"}
    keys = _search().keys()
    assert [key.name for key in keys] == list(SEARCH_ATTRIBUTES)
    for key in keys:
        assert key.indexed_value_type.name == expect[SEARCH_ATTRIBUTES[key.name].type], key.name


def test_a02_an_update_is_a_typed_search_attribute_update():
    from temporalio.common import SearchAttributeUpdate

    updates = _search().updates({"KrokerOutcome": "completed"})
    assert len(updates) == 1 and isinstance(updates[0], SearchAttributeUpdate)
    assert [(u.key.name, u.value) for u in updates] == [("KrokerOutcome", "completed")]


def test_a03_an_unknown_name_is_refused():
    with pytest.raises(ValueError):
        _search().updates({"KrokerNope": "x"})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("KrokerMode", 3),
        ("KrokerPendingKinds", "clarify"),
        ("KrokerStage", [1]),
        ("KrokerClaimsUsed", True),
        ("KrokerClaimsUsed", "2"),
        ("KrokerTitle", 5),
        ("KrokerOutcome", ["completed"]),
    ],
)
def test_a04_a_value_of_the_wrong_type_is_refused(name, value):
    with pytest.raises((ValueError, TypeError)):
        _search().updates({name: value})


def test_a05_none_unsets_nothing_and_is_skipped():
    updates = _search().updates({"KrokerTitle": None, "KrokerOutcome": "failed"})
    assert [(u.key.name, u.value) for u in updates] == [("KrokerOutcome", "failed")]


def test_a06_an_empty_list_is_a_value_the_start_writes():
    updates = _search().updates({"KrokerPendingKinds": [], "KrokerStage": []})
    assert [(u.key.name, u.value) for u in updates] == [
        ("KrokerPendingKinds", []),
        ("KrokerStage", []),
    ]


def test_a07_an_int_and_a_keyword_list_carry_their_values():
    updates = _search().updates({"KrokerClaimsUsed": 2, "KrokerStage": ["architecture", "clarify"]})
    assert {u.key.name: u.value for u in updates} == {
        "KrokerClaimsUsed": 2,
        "KrokerStage": ["architecture", "clarify"],
    }


def test_a08_the_registry_has_the_thirteen_attributes_of_concept_13_1():
    """A control: the registry is frozen and passes before T415; the rows above read it."""
    assert len(SEARCH_ATTRIBUTES) == 13
    assert SEARCH_ATTRIBUTES["KrokerTitle"].self_hosted_only is True


# --- pure: start_p7_run ------------------------------------------------------------------------


class _Client:
    """Records the start a client would make; the fields are duck-typed as the helper makes them."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def start_workflow(self, run, arg, **kwargs):
        self.calls.append((run, arg, kwargs))
        return "handle"


def _p7(client, start, *, self_hosted: bool):
    from sdlc.graph.start import start_p7_run
    from sdlc.workflows.graph import GraphWorkflow

    return asyncio.run(
        start_p7_run(
            client,
            GraphWorkflow.run,
            start,
            id="p7-run-1",
            task_queue="t415-client",
            self_hosted=self_hosted,
        )
    )


def test_c01_the_start_is_the_input_with_its_timeout_and_its_project_priority():
    from sdlc.fairness import workflow_priority
    from sdlc.workflows.graph import GraphWorkflow

    start = _with_agent_config(
        _start(),
        config={**_start().agent_config.value["config"], "execution_timeout_hours": 24},
        roles=_start().agent_config.value["roles"],
    )
    client = _Client()
    _p7(client, start, self_hosted=False)
    ((run, arg, kwargs),) = client.calls
    assert run is GraphWorkflow.run
    assert arg == start, "the GraphStart is the workflow's input, not a run input built from it"
    assert kwargs["id"] == "p7-run-1" and kwargs["task_queue"] == "t415-client"
    assert kwargs["execution_timeout"] == timedelta(hours=24)
    assert kwargs["priority"] == workflow_priority(GraphWorkflow.run, project_key=PROJECT)


def test_c02_self_hosted_sets_the_title_search_attribute():
    client = _Client()
    start = _start()
    _p7(client, start, self_hosted=True)
    ((_, _, kwargs),) = client.calls
    pairs = {p.key.name: p.value for p in kwargs["search_attributes"]}
    assert pairs.get("KrokerTitle") == start.title


def test_c03_hybrid_sets_no_title_search_attribute():
    client = _Client()
    _p7(client, _start(), self_hosted=False)
    ((_, _, kwargs),) = client.calls
    names = {p.key.name for p in (kwargs.get("search_attributes") or [])}
    assert "KrokerTitle" not in names, "in hybrid the title lives in the encrypted memo only"


def test_c04_sdlc_graph_imports_no_temporal_and_no_workflow_code():
    """A control: sdlc.graph stays pure, and T415 must keep it so (it passes before T415)."""
    offenders = []
    for path in GRAPH_PACKAGE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"^\s*(from|import)\s+(temporalio|sdlc\.workflows)", text, re.M):
            offenders.append(path.relative_to(REPO).as_posix())
    assert not offenders, offenders


# --- temporal: one scenario per outcome, on a real test server ---------------------------------


def _keys():
    return _search().keys()


def _activities() -> list:
    return [
        evaluate_gate,
        export_run_artifacts,
        *GIT_FAKES,
        *DEPLOY_FAKES,
        *fake_agent_activities(AGENT_SPECS),
    ]


@activity.defn(name="run_coding_task")
async def _coding_task_never_returns(inp) -> None:
    """The code stage's step is in flight and never completes: the stall watchdog ends the run."""
    while True:
        activity.heartbeat()
        await asyncio.sleep(0.1)


def _stall_activities() -> list:
    return [
        evaluate_gate,
        export_run_artifacts,
        _coding_task_never_returns,
        *git_fakes_except("run_coding_task"),
        *DEPLOY_FAKES,
        *fake_agent_activities(AGENT_SPECS),
    ]


async def _describe(handle) -> dict:
    desc = await handle.describe()
    return {pair.key.name: pair.value for pair in desc.typed_search_attributes}


async def _await_pending(handle, expected: list, timeout_s: float = 20.0) -> dict:
    """The visible attributes once the open decisions read `expected`, else the last seen."""
    deadline = asyncio.get_event_loop().time() + timeout_s
    seen: dict = {}
    while True:
        seen = await _describe(handle)
        if seen.get("KrokerPendingKinds", []) == expected:
            return seen
        if asyncio.get_event_loop().time() >= deadline:
            return seen
        await asyncio.sleep(0.1)


async def _wait_for_status(handle, target: str, timeout_s: float = 60.0) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        if await handle.query("pending_gate") == target:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {target!r}")


def _kroker_only(upserts: list[dict]) -> list[dict]:
    """The Kroker attributes of each upsert. Temporal's own TemporalChangeVersion (the SDK upserts
    it for each patch a run takes) is not this contract's, and is dropped here."""
    return [
        {key: value for key, value in upsert.items() if key.startswith("Kroker")}
        for upsert in upserts
    ]


def _start_upsert(upserts: list[dict]) -> dict:
    """The start upsert: the Kroker upserts merged, up to the first one that moves the run off its
    start values (an outcome other than running, a decision it opens, or a stage it enters). The
    workflow may write the start in one upsert or several; the start is what they say together."""
    merged: dict = {}
    for upsert in _kroker_only(upserts):
        moved = (
            upsert.get("KrokerOutcome", "running") != "running"
            or bool(upsert.get("KrokerPendingKinds"))
            or bool(upsert.get("KrokerStage"))
        )
        if moved:
            break
        merged.update(upsert)
    return merged


async def _upserts(handle) -> list[dict]:
    """Each UpsertWorkflowSearchAttributes event of the history, decoded, in order."""
    from temporalio.api.enums.v1 import EventType
    from temporalio.converter import decode_typed_search_attributes

    found = []
    async for event in handle.fetch_history_events():
        if event.event_type == EventType.EVENT_TYPE_UPSERT_WORKFLOW_SEARCH_ATTRIBUTES:
            attrs = event.upsert_workflow_search_attributes_event_attributes.search_attributes
            found.append(
                {pair.key.name: pair.value for pair in decode_typed_search_attributes(attrs)}
            )
    return found


async def _observe_gates(handle, *, reject_plan: bool = False) -> dict:
    """Answers the human gates as the retro harness does (clarify, then architecture, plan, deploy)
    and records what each open and closed decision shows."""
    seen: dict = {}
    await _wait_for_status(handle, "awaiting:clarify")
    seen["clarify"] = {"open": await _await_pending(handle, ["clarify"])}
    for qid in QUESTION_IDS:
        await handle.signal("answer_question", args=[qid, "yes"])
    seen["clarify"]["closed"] = await _await_pending(handle, [])
    for gate in ("architecture", "plan", "deploy"):
        await _wait_for_status(handle, f"awaiting:{gate}")
        seen[gate] = {"open": await _await_pending(handle, [f"gate.{gate}"])}
        rejected = reject_plan and gate == "plan"
        outcome = GateOutcome.REJECT if rejected else GateOutcome.APPROVE
        await handle.signal(
            "submit_gate_decision",
            GateDecision(gate=gate, round=1, outcome=outcome, decided_by="human"),
        )
        seen[gate]["closed"] = await _await_pending(handle, [])
        if rejected:
            break
    return seen


async def _completed(client, env_client) -> dict:
    from sdlc.graph.start import start_p7_run
    from sdlc.workflows.graph import GraphWorkflow

    start = _start(external_ref=EXTERNAL_REF)
    handle = await start_p7_run(
        env_client,
        GraphWorkflow.run,
        start,
        id=f"t415-completed-{id(start)}",
        task_queue=TASK_QUEUE,
        self_hosted=True,
    )
    driver = asyncio.create_task(_observe_gates(handle))
    result = await asyncio.wait_for(handle.result(), 180)
    seen = await driver
    return {
        "result": result,
        "gates": seen,
        "final": await _describe(handle),
        "upserts": await _upserts(handle),
        "graph_sha": start.graph.sha,
        "title": start.title,
    }


async def _rejected(client, env_client) -> dict:
    from sdlc.graph.start import start_p7_run
    from sdlc.workflows.graph import GraphWorkflow

    start = _start(external_ref=None)
    handle = await start_p7_run(
        env_client,
        GraphWorkflow.run,
        start,
        id=f"t415-rejected-{id(start)}",
        task_queue=TASK_QUEUE,
        self_hosted=False,
    )
    driver = asyncio.create_task(_observe_gates(handle, reject_plan=True))
    result = await asyncio.wait_for(handle.result(), 180)
    seen = await driver
    return {
        "result": result,
        "gates": seen,
        "final": await _describe(handle),
        "upserts": await _upserts(handle),
    }


async def _stalled(client, env_client) -> dict:
    from sdlc.graph.start import start_p7_run
    from sdlc.workflows.graph import GraphWorkflow

    start = _start(cfg=_cfg(stall_s=STALL_BOUND_S), external_ref=None)
    handle = await start_p7_run(
        env_client,
        GraphWorkflow.run,
        start,
        id=f"t415-stalled-{id(start)}",
        task_queue=TASK_QUEUE,
        self_hosted=False,
    )
    driver = asyncio.create_task(_observe_gates(handle))
    failed = False
    try:
        await asyncio.wait_for(handle.result(), 120)
    except WorkflowFailureError:
        failed = True
    driver.cancel()
    return {"failed": failed, "final": await _describe(handle), "upserts": await _upserts(handle)}


async def _plain_graph_run(client, env_client) -> dict:
    """A GraphRunInput: the run as it was before T415, observed at its first gate and stopped."""
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.graph_catalog import build_run_input

    run_input = build_run_input(greenfield_idea(), _cfg(), None)
    handle = await env_client.start_workflow(
        GraphWorkflow.run,
        run_input,
        id=f"t415-plain-{id(run_input)}",
        task_queue=TASK_QUEUE,
    )
    await _wait_for_status(handle, "awaiting:clarify")
    upserts = await _upserts(handle)
    await handle.terminate("t415 observed the start")
    return {"upserts": upserts}


async def _invalid_start(client, env_client) -> dict:
    from sdlc.graph.start import start_p7_run
    from sdlc.workflows.graph import GraphWorkflow

    start = _start()
    config = dict(start.agent_config.value["config"])
    del config["stall_timeout_s"]
    start = _with_agent_config(start, config=config)
    handle = await start_p7_run(
        env_client,
        GraphWorkflow.run,
        start,
        id=f"t415-invalid-{id(start)}",
        task_queue=TASK_QUEUE,
        self_hosted=False,
    )
    try:
        await asyncio.wait_for(handle.result(), 60)
    except WorkflowFailureError as failure:
        cause = failure.cause
        return {
            "failed": True,
            "cause": type(cause).__name__,
            "non_retryable": getattr(cause, "non_retryable", None),
        }
    except TimeoutError:
        return {"failed": False, "timeout": True}
    return {"failed": False}


async def _in_env(scenario, *, stall: bool = False) -> dict:
    from sdlc.workflows.graph import GraphWorkflow

    reset_deploy()
    async with await WorkflowEnvironment.start_local(
        data_converter=sdlc_data_converter,
        search_attributes=_keys(),
    ) as env:
        from sdlc.workflows.deployment import DeploymentWorkflow

        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[GraphWorkflow, DeploymentWorkflow],
            activities=_stall_activities() if stall else _activities(),
            plugins=[SdlcPydanticAIPlugin()],
        ):
            return await scenario(env.client, env.client)


def _scenario(name: str, scenario, *, stall: bool = False) -> dict:
    import traceback

    try:
        return asyncio.run(_in_env(scenario, stall=stall))
    except BaseException:  # a crash is recorded for the row that reads it, never swallowed
        return {"crash": traceback.format_exc()[-2000:], "scenario": name}


@pytest.fixture(scope="module")
def observed(tmp_path_factory):
    """Every scenario, run once. The environment is the conftest's: the export root is the test's
    own, and memory is off, as the autouse fixture sets it for every other row."""
    export = tmp_path_factory.mktemp("export")
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("SDLC_EXPORT_ROOT", str(export))
        environment.setenv("SDLC_MEMORY_ENABLED", "false")
        return {
            "completed": _scenario("completed", _completed),
            "rejected": _scenario("rejected", _rejected),
            "stalled": _scenario("stalled", _stalled, stall=True),
            "plain": _scenario("plain", _plain_graph_run),
            "invalid": _scenario("invalid", _invalid_start),
        }


def _obs(observed: dict, name: str) -> dict:
    result = observed[name]
    if "crash" in result:
        pytest.fail(f"the {name} scenario crashed:\n{result['crash']}", pytrace=False)
    return result


FORBIDDEN_UPSERT_KEYS = ("KrokerTitle", *FORBIDDEN_FROM_THE_WORKFLOW)


@pytest.mark.temporal
def test_t01_the_start_upsert_says_what_the_run_is(observed):
    first = _start_upsert(_obs(observed, "completed")["upserts"])
    assert first.get("KrokerProjectId") == PROJECT
    assert first.get("KrokerSource") == "api"
    assert first.get("KrokerExternalRef") == EXTERNAL_REF
    assert first.get("KrokerGraphSha") == _obs(observed, "completed")["graph_sha"]
    assert first.get("KrokerMode") == "chain"


@pytest.mark.temporal
def test_t02_the_start_upsert_leaves_the_run_running_with_no_decision_and_no_stage(observed):
    first = _start_upsert(_obs(observed, "completed")["upserts"])
    assert first.get("KrokerOutcome") == "running"
    assert first.get("KrokerPendingKinds") == []
    assert first.get("KrokerStage") == []


@pytest.mark.temporal
def test_t03_an_open_clarify_is_the_pending_kind_clarify_and_closing_it_clears_it(observed):
    clarify = _obs(observed, "completed")["gates"]["clarify"]
    assert clarify["open"].get("KrokerPendingKinds", []) == ["clarify"]
    assert clarify["closed"].get("KrokerPendingKinds", []) == []


@pytest.mark.temporal
@pytest.mark.parametrize("gate", ["architecture", "plan", "deploy"])
def test_t04_an_open_gate_is_its_pending_kind_and_closing_it_clears_it(observed, gate):
    gates = _obs(observed, "completed")["gates"]
    assert gates[gate]["open"].get("KrokerPendingKinds", []) == [f"gate.{gate}"]
    assert gates[gate]["closed"].get("KrokerPendingKinds", []) == []


@pytest.mark.temporal
def test_t05_while_a_gate_is_open_the_stage_is_a_sorted_list_of_canonical_stages(observed):
    # Pinned shape: the contract says "the sorted canonical stages whose mark is active or blocked";
    # an open gate has at least one such stage, and every one is a canonical stage name.
    gates = _obs(observed, "completed")["gates"]
    for gate in ("architecture", "plan", "deploy"):
        stage = gates[gate]["open"].get("KrokerStage", [])
        assert stage, f"no stage is active while the {gate} gate is open"
        assert stage == sorted(stage), stage
        assert set(stage) <= set(CANONICAL_STAGES), set(stage) - set(CANONICAL_STAGES)


@pytest.mark.temporal
def test_t06_a_completed_run_shows_completed_and_no_open_decision_or_stage(observed):
    final = _obs(observed, "completed")["final"]
    assert final.get("KrokerOutcome") == "completed"
    assert final.get("KrokerPendingKinds", []) == []
    assert final.get("KrokerStage", []) == []


@pytest.mark.temporal
def test_t07_an_upsert_carries_only_the_values_that_changed(observed):
    # The Kroker attributes only: Temporal's own TemporalChangeVersion is upserted by the SDK as
    # a growing list, and is not this contract's.
    upserts = [
        {key: value for key, value in upsert.items() if key.startswith("Kroker")}
        for upsert in _obs(observed, "completed")["upserts"]
    ]
    assert len(upserts) >= 2, "a run that opens and closes decisions upserts more than once"
    last: dict = {}
    changed_nothing = []
    for index, upsert in enumerate(upserts):
        for key, value in upsert.items():
            if index and key in last and last[key] == value:
                changed_nothing.append(f"upsert {index}: {key} = {value!r} was already {value!r}")
            last[key] = value
    assert not changed_nothing, changed_nothing


@pytest.mark.temporal
def test_t08_the_workflow_never_upserts_the_title_or_the_attributes_it_cannot_know(observed):
    for name in ("completed", "rejected", "stalled"):
        for upsert in _obs(observed, name)["upserts"]:
            leaked = [key for key in FORBIDDEN_UPSERT_KEYS if key in upsert]
            assert not leaked, f"{name}: the workflow upserted {leaked}"


@pytest.mark.temporal
def test_t09_a_self_hosted_start_carries_the_title_the_starter_set(observed):
    run = _obs(observed, "completed")
    assert run["final"].get("KrokerTitle") == run["title"]


@pytest.mark.temporal
def test_t10_a_rejected_plan_ends_the_run_rejected_with_no_open_decision(observed):
    run = _obs(observed, "rejected")
    assert run["final"].get("KrokerOutcome") == "rejected", run["result"]
    assert run["final"].get("KrokerPendingKinds", []) == []
    assert run["gates"]["plan"]["open"].get("KrokerPendingKinds", []) == ["gate.plan"]


@pytest.mark.temporal
def test_t11_hybrid_shows_no_title_and_a_run_without_an_external_ref_shows_none(observed):
    run = _obs(observed, "rejected")
    assert "KrokerTitle" not in run["final"]
    assert all("KrokerTitle" not in upsert for upsert in run["upserts"])
    assert "KrokerExternalRef" not in run["final"]
    assert all("KrokerExternalRef" not in upsert for upsert in run["upserts"])


@pytest.mark.temporal
def test_t12_a_stalled_run_ends_failed_with_no_open_decision(observed):
    run = _obs(observed, "stalled")
    assert run["failed"], "the stalled run did not fail"
    assert run["final"].get("KrokerOutcome") == "failed"
    assert run["final"].get("KrokerPendingKinds", []) == []


@pytest.mark.temporal
def test_t13_a_graph_run_input_emits_no_search_attribute_command(observed):
    # The SDK upserts TemporalChangeVersion for the patches a run already takes (stall-watchdog
    # does, in every run): those are not new commands. The rule is that the start path adds none:
    # no Kroker attribute, and no change version of the patch T415 adds.
    run = _obs(observed, "plain")
    kroker = [key for upsert in run["upserts"] for key in upsert if key.startswith("Kroker")]
    assert not kroker, f"a GraphRunInput run upserted {kroker}"
    versions = [
        str(value) for upsert in run["upserts"] for value in upsert.get("TemporalChangeVersion", [])
    ]
    assert not any("p7-search-attributes" in version for version in versions), versions


@pytest.mark.temporal
def test_t14_a_start_with_an_invalid_config_fails_non_retryably(observed):
    run = _obs(observed, "invalid")
    assert not run.get("timeout"), (
        "the run did not fail: it is retried forever (no ApplicationError)"
    )
    assert run["failed"]
    assert run["cause"] == "ApplicationError", run
    assert run["non_retryable"] is True


def test_t15_the_start_path_is_patch_gated_so_recorded_runs_replay():
    """The upserts are new commands, so the one that writes them sits behind the marker. The
    upsert lives in the shared run host (workflows/run_host.py), not in graph.py: the rule is that
    every module that upserts has the marker, and reads it before it upserts."""
    sources = {path: path.read_text(encoding="utf-8") for path in WORKFLOWS.rglob("*.py")}
    holders = [path for path, text in sources.items() if PATCH_MARKER in text]
    assert holders, "no workflow module holds the patch marker p7-search-attributes"
    upserting = [path for path, text in sources.items() if "upsert_search_attributes(" in text]
    assert upserting, "no workflow module upserts search attributes"
    unmarked = [
        path.relative_to(REPO).as_posix()
        for path in upserting
        if PATCH_MARKER not in sources[path]
        or sources[path].index(PATCH_MARKER) > sources[path].index("upsert_search_attributes(")
    ]
    assert not unmarked, (
        "an upsert outside the p7-search-attributes patch would change recorded histories: "
        f"{unmarked}"
    )
