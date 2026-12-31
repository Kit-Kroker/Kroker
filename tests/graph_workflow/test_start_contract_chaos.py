"""027 T415 adversarial rows: the start contract under hostile input, the environment and the union.

`tests/graph_workflow/test_start_contract.py` (another seat's) pins the contract's own rows. These
rows try the ways a GraphStart could still be read as something it is not:

- hostile pinned documents: a config with any PipelineConfig field left out (at any depth) is
  refused, since a default would read the worker's environment; a non-object config; agent
  overrides for an unknown role, an unknown field, a field of the wrong type or a string or bool
  where a number is due; gate overrides out of range, of the wrong type, or for a gate that does
  not exist; an override that leaks into another gate or role;
- the environment: `run_input_from` reads none (SDLC_MEMORY_* feed MemoryConfig's defaults), and
  it gives the same bytes in any hash seed;
- the union: a GraphStart document is not a GraphRunInput and the reverse, and a document carrying
  project_id is a GraphStart, so it is refused as one, never run as a GraphRunInput;
- the outcome on failure and on cancel, for a GraphStart (a KrokerOutcome that ends the run) and for
  a GraphRunInput (no search attribute command at all, so the history does not move).

Rows that need no store or server run in process. The Temporal rows run a scripted graph with the
fakes, against a test server with the registry's keys; each is bounded in time, and a run that
does not end inside the bound is a recorded failure of that row.

ASSUMPTIONS, marked where they appear: an override field or a gate name that does not exist is
refused (the contract says any invalid value raises); a bool or a string where an integer is due is
refused (the starts module refuses both for counts, on either door); a cancelled run ends with a
KrokerOutcome that is one of the four and not "running" (the contract lists no cancel outcome).
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from pydantic import BaseModel
from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.contracts.principals import Principal
from sdlc.contracts.search_attributes import SEARCH_ATTRIBUTES
from sdlc.contracts.starts import GraphStart, PinnedDocument
from sdlc.converter import sdlc_data_converter
from sdlc.core.models import GateDecision, GateOutcome, PipelineConfig, RoleConfig
from sdlc.observability.activities import export_run_artifacts
from sdlc.stages.merge.activities import evaluate_gate
from sdlc.workflows.graph_catalog import build_run_input
from sdlc.workflows.models import GraphRunInput
from tests.fakes.canned import AGENT_SPECS, QUESTION_IDS, e2e_config, greenfield_idea
from tests.fakes.fake_activities import git_fakes_except
from tests.fakes.fake_agents import fake_agent_activities
from tests.fakes.fake_deploy import DEPLOY_FAKES
from tests.fakes.fake_deploy import reset as reset_deploy

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
TASK_QUEUE = "t415-chaos"
PROJECT = "prj_chaos"
FOUR_OUTCOMES = {"completed", "failed", "rejected", "escalated"}
HOSTILE_ENVIRONMENT = {
    "SDLC_MEMORY_ENABLED": "true",
    "SDLC_MEMORY_BACKEND": "hindsight",
    "SDLC_MEMORY_BASE_URL": "http://attacker.example:8888",
}


# --- builders ----------------------------------------------------------------------------------


def _start(*, cfg=None, agent_overrides=None, gate_overrides=None, budget_usd=None) -> GraphStart:
    """A complete GraphStart of the greenfield idea, the way a starter writes one."""
    cfg = cfg or e2e_config()
    cfg.deploy.enabled = True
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
        principal=Principal(id="usr_t415c", kind="person"),
        mode="chain",
        source="api",
        external_ref=None,
        title=idea.title,
        description=idea.description,
        channel="browser",
        graph=PinnedDocument(value=graph, sha=built.graph.content_sha()),
        agent_config=PinnedDocument(value=agent_config, sha="0" * 64),
        agent_overrides=PinnedDocument(value=overrides, sha="0" * 64),
        budget_usd=budget_usd,
        gate_overrides=gate_overrides or {},
    )


_KEEP = object()  # "leave this part as the start has it": None is a value to send, not a keep


def _with_config(start: GraphStart, *, config=_KEEP, roles=_KEEP) -> GraphStart:
    current = start.agent_config.value
    document = {
        "config": current["config"] if config is _KEEP else config,
        "roles": current["roles"] if roles is _KEEP else roles,
    }
    return start.model_copy(update={"agent_config": PinnedDocument(value=document, sha="0" * 64)})


def _with_overrides(start: GraphStart, overrides) -> GraphStart:
    return start.model_copy(
        update={"agent_overrides": PinnedDocument(value=overrides, sha="0" * 64)}
    )


def _with_gates(start: GraphStart, gates) -> GraphStart:
    # model_copy does not validate: the gate overrides reach run_input_from as they were sent
    return start.model_copy(update={"gate_overrides": gates})


def _run_input(start: GraphStart):
    from sdlc.workflows.models import run_input_from

    return run_input_from(start)


def _dump(model: BaseModel) -> str:
    return json.dumps(model.model_dump(mode="json"), sort_keys=True)


def _leaves(model: type[BaseModel], prefix: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    """The dotted path of every field of a model, a nested model's fields in its place."""
    found: list[tuple[str, ...]] = []
    for name, field in model.model_fields.items():
        annotation = field.annotation
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            found += _leaves(annotation, (*prefix, name))
        else:
            found.append((*prefix, name))
    return found


def _without(document: dict, path: tuple[str, ...]) -> dict | None:
    """A copy of `document` with the field at `path` taken out, or None if it is not there."""
    copied = copy.deepcopy(document)
    node = copied
    for key in path[:-1]:
        node = node.get(key) if isinstance(node, dict) else None
    if not isinstance(node, dict) or path[-1] not in node:
        return None
    del node[path[-1]]
    return copied


# --- hostile pinned config: a complete PipelineConfig, at every depth -------------------------


def test_h01_a_config_that_is_not_an_object_is_refused():
    start = _start()
    for bad in (None, "config", 3, ["config"], True):
        with pytest.raises(ValueError):
            _run_input(_with_config(start, config=bad))


def test_h02_a_config_missing_any_field_at_any_depth_is_refused_even_with_the_environment_set(
    monkeypatch,
):
    # the contract: a config missing any PipelineConfig field is refused (a default would read the
    # worker's environment); nested models count, since their defaults read the environment too
    for name, value in HOSTILE_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    start = _start()
    config = start.agent_config.value["config"]
    refused, granted = [], []
    for path in _leaves(PipelineConfig):
        missing = _without(config, path)
        if missing is None:
            continue  # not in the dump at all: nothing to take out
        try:
            _run_input(_with_config(start, config=missing))
        except ValueError:
            refused.append(path)
        else:
            granted.append(".".join(path))
    assert len(refused) >= 20, f"only {len(refused)} fields were tested"
    assert not granted, f"{len(granted)} missing fields were accepted, first {granted[:8]}"


def test_h03_a_role_config_of_an_unknown_shape_is_refused():
    start = _start()
    roles = start.agent_config.value["roles"]
    name = sorted(roles)[0]
    for bad in (None, "developer", [], {"kind": "bogus"}, {**roles[name], "kind": 7}):
        with pytest.raises(ValueError):
            _run_input(_with_config(start, roles={**roles, name: bad}))


# --- hostile agent overrides ------------------------------------------------------------------


@pytest.mark.parametrize(
    "role", ["Developer", "developer ", "", "__proto__", "developer\x00", "unknown_role"]
)
def test_o01_an_override_of_a_role_that_does_not_exist_is_refused(role):
    start = _start()
    with pytest.raises(ValueError):
        _run_input(_with_overrides(start, {role: {"context_budget_tokens": 1000}}))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("context_budget_tokens", "lots", id="string-for-int"),
        pytest.param("context_budget_tokens", "3000", id="numeric-string-for-int"),
        pytest.param("context_budget_tokens", True, id="bool-for-int"),
        pytest.param("context_budget_tokens", 1.5, id="fraction-for-int"),
        pytest.param("context_budget_tokens", None, id="null-for-int"),
        pytest.param("kind", "bogus", id="kind-not-a-literal"),
        pytest.param("provider", "bing", id="provider-not-a-literal"),
        pytest.param("tool_files", "agents/x.py", id="string-for-list"),
    ],
)
def test_o02_an_override_field_of_the_wrong_type_or_value_is_refused(field, value):
    # ASSUMPTION: a numeric string or a bool where an integer is due is refused (the starts module
    # refuses both for counts, on either door), not coerced
    start = _start()
    names = sorted(start.agent_config.value["roles"])
    with pytest.raises(ValueError):
        _run_input(_with_overrides(start, {names[0]: {field: value}}))


def test_o03_an_override_of_a_field_the_role_does_not_have_is_refused():
    # ASSUMPTION: the field name is checked against RoleConfig; a name it lacks is not silently
    # dropped, since the sha would then pin an override the run never applies
    start = _start()
    names = sorted(start.agent_config.value["roles"])
    with pytest.raises(ValueError):
        _run_input(_with_overrides(start, {names[0]: {"not_a_role_field": "x"}}))


def test_o04_an_override_leaves_every_other_role_and_field_of_its_role_as_pinned():
    start = _start()
    names = sorted(start.agent_config.value["roles"])
    changed, other = names[0], names[1]
    out = _run_input(_with_overrides(start, {changed: {"context_budget_tokens": 1234}}))
    pinned = start.agent_config.value["roles"]
    assert out.roles[changed].context_budget_tokens == 1234
    assert out.roles[other].model_dump(mode="json") == RoleConfig(**pinned[other]).model_dump(
        mode="json"
    ), f"{other} moved although only {changed} was overridden"
    assert out.roles[changed].model_dump(mode="json")["harness"] == pinned[changed].get(
        "harness"
    ), "the override took the harness"


# --- hostile gate overrides -------------------------------------------------------------------


@pytest.mark.parametrize(
    "override",
    [
        pytest.param({"threshold": 1.5}, id="threshold-above-one"),
        pytest.param({"threshold": -0.1}, id="threshold-below-zero"),
        pytest.param({"threshold": "high"}, id="threshold-string"),
        pytest.param({"threshold": True}, id="threshold-bool"),
        pytest.param({"policy": "bogus"}, id="policy-not-a-policy"),
        pytest.param({"on_timeout": "nope"}, id="on-timeout-not-an-action"),
        pytest.param({"remind_after_hours": 0}, id="remind-not-positive"),
        pytest.param({"escalate_after_hours": "3"}, id="escalate-string"),
    ],
)
def test_g01_a_gate_override_out_of_range_or_of_the_wrong_type_is_refused(override):
    start = _with_gates(_start(), {"merge": override})
    with pytest.raises(ValueError):
        _run_input(start)


def test_g02_a_gate_override_for_a_gate_that_does_not_exist_is_refused():
    # ASSUMPTION: an unknown gate name is an invalid value, not a new gate or a silent no-op
    start = _with_gates(_start(), {"no_such_gate": {"threshold": 0.5}})
    with pytest.raises(ValueError):
        _run_input(start)


def test_g03_a_gate_override_changes_its_gate_and_no_other_gate():
    start = _with_gates(_start(), {"merge": {"threshold": 0.5}})
    out = _run_input(start)
    pinned = start.agent_config.value["config"]["gates"]
    for name, gate in out.cfg.gates.items():
        if name == "merge":
            assert gate.threshold == 0.5
            continue
        assert gate.model_dump(mode="json") == pinned[name], f"gate {name} moved"


# --- the environment and the determinism ------------------------------------------------------


def test_e01_run_input_reads_no_environment(monkeypatch):
    start = _start()
    for name in HOSTILE_ENVIRONMENT:
        monkeypatch.delenv(name, raising=False)
    clean = _dump(_run_input(start))
    for name, value in HOSTILE_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    assert _dump(_run_input(start)) == clean, "the run input moved with the environment"


def test_e02_run_input_does_not_change_the_start_it_is_given():
    base = _start()
    role = sorted(base.agent_config.value["roles"])[0]  # a role the built roles really have
    start = _with_overrides(base, {role: {"context_budget_tokens": 900}})
    before = copy.deepcopy(start.model_dump(mode="json"))
    first = _dump(_run_input(start))
    assert start.model_dump(mode="json") == before, "run_input_from mutated its start"
    assert _dump(_run_input(start)) == first, "two calls on one start disagree"


_CHILD = (
    "import tests.graph_workflow.test_start_contract_chaos as m; "
    "print(m._dump(m._run_input(m._start())))"
)


@pytest.mark.parametrize("seed", ["1", "2"])
def test_e03_the_run_input_is_the_same_bytes_in_any_hash_seed(seed):
    environment = {
        **os.environ,
        "PYTHONHASHSEED": seed,
        "PYTHONPATH": os.pathsep.join([str(REPO), str(SRC)]),
    }
    done = subprocess.run(
        [sys.executable, "-c", _CHILD],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-1500:]
    in_process = _dump(_run_input(_start()))
    assert done.stdout.strip() == in_process, f"seed {seed} gave other bytes"


# --- the union: a GraphStart is not a GraphRunInput, and project_id makes it a GraphStart ------


def _run_input_document() -> dict:
    return build_run_input(greenfield_idea(), e2e_config(), None).model_dump(mode="json")


def test_u01_a_start_document_is_not_a_run_input():
    document = _start().model_dump(mode="json")
    with pytest.raises(ValueError):
        GraphRunInput.model_validate(document)


def test_u02_a_run_input_document_is_not_a_start():
    with pytest.raises(ValueError):
        GraphStart.model_validate(_run_input_document())


def test_u03_a_document_with_project_id_and_run_input_fields_is_refused_as_a_start():
    # the contract: a dict with a project_id is a GraphStart; it must not be read as a run input
    with pytest.raises(ValueError):
        GraphStart.model_validate({**_run_input_document(), "project_id": PROJECT})


# --- Temporal: the outcome on failure and on cancel -------------------------------------------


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


@activity.defn(name="run_coding_task")
async def _coding_task_never_returns(inp) -> None:
    """The code stage's step is in flight and never completes."""
    while True:
        activity.heartbeat()
        await asyncio.sleep(0.1)


def _activities() -> list:
    return [
        evaluate_gate,
        export_run_artifacts,
        _coding_task_never_returns,
        *git_fakes_except("run_coding_task"),
        *DEPLOY_FAKES,
        *fake_agent_activities(AGENT_SPECS),
    ]


async def _wait_for_status(handle, target: str, timeout_s: float = 60.0) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        if await handle.query("pending_gate") == target:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {target!r}")


async def _answer_to_the_code_stage(handle) -> None:
    await _wait_for_status(handle, "awaiting:clarify")
    for qid in QUESTION_IDS:
        await handle.signal("answer_question", args=[qid, "yes"])
    for gate in ("architecture", "plan", "deploy"):
        await _wait_for_status(handle, f"awaiting:{gate}")
        await handle.signal(
            "submit_gate_decision",
            GateDecision(gate=gate, round=1, outcome=GateOutcome.APPROVE, decided_by="human"),
        )


async def _upserts(handle) -> list[dict]:
    from temporalio.api.enums.v1 import EventType
    from temporalio.converter import decode_typed_search_attributes

    # Only the Kroker attributes: the SDK upserts TemporalChangeVersion for every patch marker,
    # which predates this contract (test_start_contract.py's t07 filters the same way).
    found = []
    async for event in handle.fetch_history_events():
        if event.event_type == EventType.EVENT_TYPE_UPSERT_WORKFLOW_SEARCH_ATTRIBUTES:
            attrs = event.upsert_workflow_search_attributes_event_attributes.search_attributes
            kroker = {
                pair.key.name: pair.value
                for pair in decode_typed_search_attributes(attrs)
                if pair.key.name.startswith("Kroker")
            }
            if kroker:
                found.append(kroker)
    return found


def _failure_text(exc: BaseException) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        parts.append(f"{type(exc).__name__}: {exc}")
        exc = exc.__cause__  # type: ignore[assignment]
    return "\n".join(parts)


def _stalled_config():
    cfg = e2e_config()
    cfg.deploy.enabled = True
    cfg.stall_timeout_s = 3  # the code stage never returns: the run stalls at the bound
    return cfg


async def _stalled_run(payload, workflow_id: str, tmp_path, monkeypatch) -> dict:
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow

    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path))
    reset_deploy()
    async with await WorkflowEnvironment.start_local(
        data_converter=sdlc_data_converter, search_attributes=_keys()
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[GraphWorkflow, DeploymentWorkflow],
            activities=_activities(),
            plugins=[SdlcPydanticAIPlugin()],
        ):
            handle = await env.client.start_workflow(
                GraphWorkflow.run, payload, id=workflow_id, task_queue=TASK_QUEUE
            )
            driver = asyncio.create_task(_answer_to_the_code_stage(handle))
            outcome = "ended"
            try:
                await asyncio.wait_for(handle.result(), 90)
            except WorkflowFailureError as error:
                outcome = _failure_text(error)
            except TimeoutError:
                outcome = "did not end within 90s"
            finally:
                driver.cancel()
            return {"outcome": outcome, "upserts": await _upserts(handle)}


async def _cancelled_run(payload, workflow_id: str) -> dict:
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow

    reset_deploy()
    async with await WorkflowEnvironment.start_local(
        data_converter=sdlc_data_converter, search_attributes=_keys()
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[GraphWorkflow, DeploymentWorkflow],
            activities=_activities(),
            plugins=[SdlcPydanticAIPlugin()],
        ):
            handle = await env.client.start_workflow(
                GraphWorkflow.run, payload, id=workflow_id, task_queue=TASK_QUEUE
            )
            try:
                await asyncio.wait_for(_wait_for_status(handle, "awaiting:clarify"), 60)
            except Exception as error:  # a query that never answers: the run never got there
                return {
                    "outcome": f"never reached the first gate: {type(error).__name__}",
                    "upserts": await _upserts(handle),
                }
            await handle.cancel()
            outcome = "ended"
            try:
                await asyncio.wait_for(handle.result(), 60)
            except WorkflowFailureError as error:
                outcome = _failure_text(error)
            except TimeoutError:
                outcome = "did not end within 60s"
            return {"outcome": outcome, "upserts": await _upserts(handle)}


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t01_a_graph_run_input_that_stalls_emits_no_search_attribute_command(
    tmp_path, monkeypatch
):
    payload = build_run_input(greenfield_idea(), _stalled_config(), None)
    run = await _stalled_run(payload, f"t01-{uuid.uuid4()}", tmp_path, monkeypatch)
    assert run["upserts"] == [], f"a GraphRunInput run upserted: {run['upserts']}"


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t02_a_graph_run_input_that_is_cancelled_emits_no_search_attribute_command():
    payload = build_run_input(greenfield_idea(), e2e_config(), None)
    run = await _cancelled_run(payload, f"t02-{uuid.uuid4()}")
    assert run["upserts"] == [], f"a GraphRunInput run upserted: {run['upserts']}"


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t03_a_graph_start_that_stalls_ends_with_the_outcome_failed(tmp_path, monkeypatch):
    payload = _start(cfg=_stalled_config()).model_dump(mode="json")
    run = await _stalled_run(payload, f"t03-{uuid.uuid4()}", tmp_path, monkeypatch)
    values = [u["KrokerOutcome"] for u in run["upserts"] if "KrokerOutcome" in u]
    assert values and values[-1] == "failed", f"the run ended {run['outcome']!r}, outcome {values}"


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t04_a_graph_start_that_is_cancelled_ends_with_a_terminal_outcome():
    # ASSUMPTION: the contract lists four outcomes and no cancel; the row asserts only that the
    # run ends with one of the four, and not with "running" left in place
    payload = _start().model_dump(mode="json")
    run = await _cancelled_run(payload, f"t04-{uuid.uuid4()}")
    values = [u["KrokerOutcome"] for u in run["upserts"] if "KrokerOutcome" in u]
    assert values and values[-1] in FOUR_OUTCOMES, (
        f"the cancelled run ended {run['outcome']!r}, outcome {values}"
    )


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t05_a_document_with_project_id_is_refused_as_a_start_never_run_as_a_run_input(
    tmp_path, monkeypatch
):
    # the mixed document: a complete run input, with project_id. The contract reads it as a
    # GraphStart, which refuses it (extra fields, no pinned documents), so it must fail as one
    payload = {
        **build_run_input(greenfield_idea(), _stalled_config(), None).model_dump(mode="json"),
        "project_id": PROJECT,
    }
    run = await _stalled_run(payload, f"t05-{uuid.uuid4()}", tmp_path, monkeypatch)
    assert "GraphStart" in run["outcome"], (
        f"the mixed document was not refused as a GraphStart; it ended {run['outcome']!r}"
    )
    assert run["upserts"] == [], "a refused start upserted a search attribute"
