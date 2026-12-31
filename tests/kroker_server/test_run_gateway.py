"""027 T417: the run gateway, the control plane's only Temporal client.

The gateway lives in src/kroker_server/run_gateway. Groups:

- the client: one cached client, built from the environment, with the engine's converter, on the
  orchestrator queue;
- the deployment setting: SELF_HOSTED from KROKER_DEPLOYMENT;
- starts: the agent config and the refusals (no store), and the starts that reach the control store
  (docker-marked, against a seeded store);
- queries and signals against a fake Temporal client (no server, no docker): a run's project, its
  cards, the visibility query and its paging, the decide answers and the cancel.

Most rows run their gateway in a child interpreter with Django set up (run_gateway_probes.py), as
the other kroker_server rows do; run_gateway_kit.py is the fake client. The static rows read the
source: the pure helper sdlc/p7_start.py, the import boundary of the gateway, and the one-client
guard.

Every gateway row is RED until src/kroker_server/run_gateway exists. The static guard k01 (no other
Temporal client under src/kroker_server) holds today and must keep holding.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import importlib
import inspect
import json
import pathlib
import re
import subprocess
import sys
from types import SimpleNamespace
from typing import Any

import pytest
from control_db import control_database
from models_kit import REPO, SRC, child

PROBES = "run_gateway_probes"
GATEWAY = SRC / "kroker_server" / "run_gateway"
GATEWAY_PACKAGE = "kroker_server.run_gateway"
GATEWAY_MODULES = ("__init__", "client", "starts", "signals", "queries")
CONTENT_AND_WORKFLOW = (
    "sdlc.workflows",
    "sdlc.graph.start",
    "sdlc.artifacts",
    "sdlc.memory",
    "sdlc.board",
    "sdlc.harness",
)
CLIENT_CALLS = {
    "start_workflow",
    "execute_update",
    "get_workflow_handle",
    "list_workflows",
    "count_workflows",
}
VISIBLE = {"run-p1", "run-p2", "run-closed"}
SEED = [
    "INSERT INTO company (company_id, id, name) VALUES ('acme', 'acme', 'Acme'), "
    "('other', 'other', 'Other')",
    "INSERT INTO project (company_id, id, name) VALUES ('acme', 'p1', 'P1'), "
    "('acme', 'p2', 'P2'), ('other', 'p1', 'OP1')",
    "INSERT INTO project_repository (company_id, project, repository) "
    "VALUES ('acme', 'p2', 'repo-p2')",
]


# --- helpers ------------------------------------------------------------------------------------


def _probe(name: str, *, env: dict[str, str] | None = None) -> dict[str, Any]:
    result = child(name, env=env, module=PROBES)
    if "crash" in result:
        pytest.fail(f"the {name} probe crashed:\n{result['crash']}", pytrace=False)
    return result


def _env(overrides: dict[str, str] | None = None, *, dsn: str | None = None) -> dict[str, str]:
    env = {"T417_ENV": json.dumps(overrides or {})}
    if dsn is not None:
        env["KROKER_CONTROL_DSN"] = dsn
    return env


# CR-P3-05 §5: a start names the settings company, which the probes read from the environment
def _starts_env(overrides: dict[str, str] | None = None, *, dsn: str | None = None) -> dict:
    return {**_env(overrides, dsn=dsn), "KROKER_COMPANY_ID": "acme"}


def _describe(outcome: dict[str, Any]) -> dict[str, Any]:
    return {key: outcome[key] for key in ("returned", "problem", "raised") if key in outcome}


def _returned(outcome: dict[str, Any]) -> Any:
    if "returned" not in outcome:
        pytest.fail(f"no value returned: {_describe(outcome)}", pytrace=False)
    return outcome["returned"]


def _refused(outcome: dict[str, Any], status: int, code: str) -> dict[str, Any]:
    if "problem" not in outcome:
        pytest.fail(f"expected {status} {code}, got {_describe(outcome)}", pytrace=False)
    problem = outcome["problem"]
    assert (problem["status"], problem["code"]) == (status, code), problem
    return problem


def _canonical_sha(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _calls(outcome: dict[str, Any], prefix: str) -> list[str]:
    return [call for call in outcome["calls"] if call.startswith(prefix)]


def _run_ids(rows: list[dict[str, Any]]) -> set[str]:
    return {row["run_id"] for row in rows}


def _resolve(package: str, level: int, module: str) -> str:
    parts = package.split(".")
    kept = parts[: len(parts) - (level - 1)]
    return ".".join([*kept, *([module] if module else [])])


def _imported(path: pathlib.Path, package: str) -> list[str]:
    """Every module a file imports, relative imports resolved, and each name it imports from one."""
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = _resolve(package, node.level, node.module or "") if node.level else node.module
            names.append(base or "")
            names.extend(f"{base}.{alias.name}" for alias in node.names)
    return names


def _package_of(path: pathlib.Path) -> str:
    """The package a file's relative imports resolve from: its own directory's dotted name."""
    return ".".join(path.relative_to(SRC).parent.parts)


def _signature(function: Any) -> list[tuple[str, Any, Any]]:
    return [
        (parameter.name, parameter.kind, parameter.default)
        for parameter in inspect.signature(function).parameters.values()
    ]


def _normalised(kwargs: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in kwargs.items():
        if key == "search_attributes":
            value = [(pair.key.name, pair.value) for pair in value]
        out[key] = repr(value)
    return out


class _Recorder:
    """A client that records what a start sends, for the pure helper and the graph helper."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, Any, dict[str, Any]]] = []

    async def start_workflow(self, workflow: Any, arg: Any = None, **kwargs: Any) -> str:
        self.calls.append((workflow, arg, _normalised(kwargs)))
        return "handle"


# --- fixtures -----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def connect_default() -> dict[str, Any]:
    return _probe("client_connect", env=_env())


@pytest.fixture(scope="module")
def connect_env() -> dict[str, Any]:
    return _probe(
        "client_connect",
        env=_env(
            {"TEMPORAL_HOST": "temporal.kroker.test:7233", "TEMPORAL_NAMESPACE": "kroker-prod"}
        ),
    )


@pytest.fixture(scope="module")
def starts_fake() -> dict[str, Any]:
    return _probe("starts_refusals", env=_starts_env())


@pytest.fixture(scope="module")
def store():
    with control_database(seed=SEED) as info:
        yield info


@pytest.fixture(scope="module")
def starts_self_hosted(store) -> dict[str, Any]:
    return _probe("starts_store", env=_starts_env(dsn=store["dsn"]))


@pytest.fixture(scope="module")
def starts_hybrid(store) -> dict[str, Any]:
    return _probe(
        "starts_store", env=_starts_env({"KROKER_DEPLOYMENT": "hybrid"}, dsn=store["dsn"])
    )


@pytest.fixture(scope="module")
def queries() -> dict[str, Any]:
    return _probe("queries_fake", env=_env())


@pytest.fixture(scope="module")
def signals() -> dict[str, Any]:
    return _probe("signals_fake", env=_env())


# --- the client ---------------------------------------------------------------------------------


def _first_call(result: dict[str, Any]) -> dict[str, Any]:
    if not result["calls"]:
        pytest.fail(f"Client.connect was never called: {result['connect']}", pytrace=False)
    return result["calls"][0]


def _connected(result: dict[str, Any]) -> dict[str, Any]:
    if "raised" in result["connect"]:
        pytest.fail(f"connect() raised: {result['connect']['raised']}", pytrace=False)
    return result["connect"]


def test_a01_connect_makes_one_client_and_returns_it_again(connect_default):
    assert _connected(connect_default)["first_is_second"] is True
    assert len(connect_default["calls"]) == 1, connect_default["calls"]


def test_a02_the_defaults_are_localhost_and_the_default_namespace(connect_default):
    call = _first_call(connect_default)
    assert call["target"] == "localhost:7233"
    assert call["namespace"] == "default"


def test_a03_the_client_takes_the_engine_converter_and_the_environment_tls(connect_default):
    call = _first_call(connect_default)
    assert call["converter_is_sdlc"] is True
    assert call["tls_is_env"] is True


def test_a04_the_host_and_namespace_come_from_the_environment(connect_env):
    call = _first_call(connect_env)
    assert call["target"] == "temporal.kroker.test:7233"
    assert call["namespace"] == "kroker-prod"


def test_a05_the_orchestrator_queue_is_kroker_orchestrator(connect_default):
    assert _connected(connect_default)["queue"] == "kroker-orchestrator"


# --- the deployment setting ---------------------------------------------------------------------


def _deployment(value: str | None) -> dict[str, Any]:
    overrides = {} if value is None else {"KROKER_DEPLOYMENT": value}
    return _probe("settings_self_hosted", env=_env(overrides))


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, True), ("self_hosted", True), ("hybrid", False)],
    ids=["unset", "self_hosted", "hybrid"],
)
def test_s01_self_hosted_is_read_from_the_deployment(value, expected):
    result = _deployment(value)
    assert result["setup"] == {"ok": True}, result["setup"]
    assert result["self_hosted"] == {"value": expected, "type": "bool"}, result["self_hosted"]


def test_s02_an_unknown_deployment_refuses_the_setup_so_the_server_does_not_start():
    result = _deployment("bogus")
    assert "error" in result["setup"], result


# --- starts: the agent config and the refusals (no store) ---------------------------------------


def test_g01_the_agent_config_is_the_complete_config_and_the_roles(starts_fake):
    returned = _returned(starts_fake["agent_config"])
    assert returned["value"] == starts_fake["agent_config_expected"]["value"]


def test_g02_the_agent_config_sha_is_the_store_canonical_sha(starts_fake):
    returned = _returned(starts_fake["agent_config"])
    assert returned["sha"] == _canonical_sha(returned["value"])


def test_g03_a_start_without_a_project_is_refused_and_nothing_is_started(starts_fake):
    outcome = starts_fake["no_project"]
    _refused(outcome, 422, "validation_failed")
    assert outcome["calls"] == []


def test_g04_a_start_by_an_agent_session_is_refused_as_not_a_person(starts_fake):
    outcome = starts_fake["agent_principal"]
    _refused(outcome, 403, "not_a_person")
    assert outcome["calls"] == []


def test_g05_a_project_outside_the_scope_is_not_found_and_the_detail_names_no_project(starts_fake):
    outcome = starts_fake["out_of_scope"]
    problem = _refused(outcome, 404, "not_found")
    assert "p9" not in problem["detail"]
    assert outcome["calls"] == []


@pytest.mark.parametrize(
    "name", ["run_id_space", "run_id_dot", "run_id_empty"], ids=["space", "dot", "empty"]
)
def test_g06_a_run_id_outside_the_pattern_is_refused_and_nothing_is_started(starts_fake, name):
    outcome = starts_fake[name]
    _refused(outcome, 422, "validation_failed")
    assert outcome["calls"] == []


def test_g07_a_refused_run_id_is_not_echoed_in_the_detail(starts_fake):
    outcome = starts_fake["run_id_secret"]
    problem = _refused(outcome, 422, "validation_failed")
    assert "SECRET-417" not in problem["detail"]
    assert outcome["calls"] == []


# --- starts: the ones that reach the control store (docker) -------------------------------------


@pytest.mark.docker
def test_d01_a_greenfield_start_on_a_project_with_no_repository_starts_one_run(starts_self_hosted):
    outcome = starts_self_hosted["greenfield"]
    assert _returned(outcome) == "run-417-green"
    assert len(outcome["started"]) == 1, outcome["started"]
    started = outcome["started"][0]
    assert started["id"] == "run-417-green"
    assert started["workflow"] == "GraphWorkflow"
    assert started["task_queue"] == "kroker-orchestrator"
    assert started["arg_type"] == "GraphStart"
    assert started["project"] == "p1"


@pytest.mark.docker
def test_d02_the_run_timeout_is_the_configs_execution_timeout(starts_self_hosted):
    started = starts_self_hosted["greenfield"]["started"][0]
    assert started["execution_timeout_hours"] == starts_self_hosted["expected_hours"]


@pytest.mark.docker
def test_d03_a_graph_start_object_is_accepted_as_well_as_its_mapping(starts_self_hosted):
    assert "object" in starts_self_hosted, starts_self_hosted.get("object_door", "no object")
    assert _returned(starts_self_hosted["object"]) == "run-417-object"


@pytest.mark.docker
def test_d04_a_bound_project_started_without_a_repository_is_refused_and_nothing_starts(
    starts_self_hosted,
):
    outcome = starts_self_hosted["brownfield"]
    _refused(outcome, 422, "validation_failed")
    assert outcome["started"] == []


@pytest.mark.docker
def test_d10_a_bound_project_started_with_its_bound_repository_starts_one_run(
    starts_self_hosted,
):
    outcome = starts_self_hosted["bound_matching"]
    assert _returned(outcome) == "run-417-bound", outcome
    assert len(outcome["started"]) == 1, outcome["started"]
    assert outcome["started"][0]["project"] == "p2"


@pytest.mark.docker
def test_d05_a_project_unknown_in_the_store_is_not_found(starts_self_hosted):
    outcome = starts_self_hosted["unknown_project"]
    _refused(outcome, 404, "not_found")
    assert outcome["started"] == []


@pytest.mark.docker
def test_d06_another_companys_project_of_the_same_id_is_not_found(starts_self_hosted):
    outcome = starts_self_hosted["other_company"]
    _refused(outcome, 404, "not_found")
    assert outcome["started"] == []


@pytest.mark.docker
def test_d07_a_run_id_already_in_use_is_an_idempotency_mismatch(starts_self_hosted):
    outcome = starts_self_hosted["in_use"]
    _refused(outcome, 409, "idempotency_mismatch")
    assert outcome["started"] == []


@pytest.mark.docker
def test_d08_self_hosted_sets_the_title_search_attribute(starts_self_hosted):
    assert starts_self_hosted["deployment"] == {"SELF_HOSTED": True}
    started = starts_self_hosted["greenfield"]["started"][0]
    assert started["search_attributes"].get("KrokerTitle") == "Greenfield 417"


@pytest.mark.docker
def test_d09_hybrid_sets_no_title_search_attribute(starts_hybrid):
    assert starts_hybrid["deployment"] == {"SELF_HOSTED": False}
    started = starts_hybrid["greenfield"]["started"][0]
    assert "KrokerTitle" not in started["search_attributes"]


# --- queries (fake client) ----------------------------------------------------------------------


def test_q01_a_run_of_the_scope_names_its_project(queries):
    assert _returned(queries["run_project_ok"]) == "p1"


def test_q02_a_run_the_caller_does_not_hold_is_not_found_whichever_way(queries):
    details = [
        _refused(queries[name], 404, "not_found")["detail"]
        for name in ("run_project_out_of_scope", "run_project_no_project", "run_project_unknown")
    ]
    assert len(set(details)) == 1, details


def test_q03_a_refused_run_id_is_not_echoed(queries):
    problem = _refused(queries["run_project_secret"], 404, "not_found")
    assert "SECRET-417-RUN" not in problem["detail"]


def test_q04_the_decision_cards_of_a_run_are_its_pending_cards(queries):
    assert _returned(queries["cards_ok"]) == queries["cards_expected"]
    assert _calls(queries["cards_ok"], "query:decision_cards:")


@pytest.mark.parametrize("name", ["cards_out_of_scope", "cards_no_project"])
def test_q05_the_cards_of_a_run_the_caller_does_not_hold_are_not_found_and_not_asked_for(
    queries, name
):
    outcome = queries[name]
    _refused(outcome, 404, "not_found")
    assert _calls(outcome, "query:") == []


def test_q06_the_visible_runs_are_the_runs_of_the_scope(queries):
    rows = _returned(queries["list_visible"])[0]
    assert _run_ids(rows) == VISIBLE, rows
    closed = next(row for row in rows if row["run_id"] == "run-closed")
    assert closed["project_id"] == "p1"
    assert closed["outcome"] == "completed"
    assert closed["source"] == "api"
    assert all(row["status"] for row in rows), rows


def test_q07_the_visibility_query_names_the_scope_projects_and_no_other(queries):
    (query,) = _calls(queries["list_visible"], "list:")
    names = _in_projects(query)
    assert names == {"p1", "p2"}, query


def _in_projects(query: str) -> set[str]:
    match = re.search(r"KrokerProjectId IN \(([^()]*)\)", query)
    if match is None:
        pytest.fail(f"no KrokerProjectId IN clause in {query!r}", pytrace=False)
    return set(re.findall(r'"([^"]*)"', match.group(1)))


def test_q08_an_outcome_filter_selects_the_runs_with_that_outcome(queries):
    assert _run_ids(_returned(queries["list_outcome"])[0]) == {"run-closed"}


def test_q09_a_source_filter_selects_the_runs_with_that_source(queries):
    assert _run_ids(_returned(queries["list_source"])[0]) == {"run-p2"}


def test_q09b_a_cursor_the_server_did_not_give_is_refused_and_lists_nothing(queries):
    """A cursor is what the list gave, opaque to the caller: one it did not give is a 422, and the
    server's INVALID_ARGUMENT is not an unavailable error."""
    _refused(queries["list_forged_cursor"], 422, "validation_failed")


def test_q10_paging_covers_every_visible_run_once(queries):
    pages = queries["list_pages"]["returned"]
    assert len(pages["first"]) == 2 and pages["token"] is True, pages
    assert len(pages["second"]) == 1 and pages["after"] is False, pages
    first, second = _run_ids(pages["first"]), _run_ids(pages["second"])
    assert first.isdisjoint(second)
    assert first | second == VISIBLE


def test_q10b_each_page_is_one_fetch_and_no_call_walks_the_pages(queries):
    """temporalio's iterator walks every page when iterated: the gateway asks for one page per call
    with fetch_next_page, so two page requests make exactly two fetches."""
    fetches = _calls(queries["list_pages"], "fetch:")
    assert len(fetches) == 2, fetches
    assert all(call.startswith("fetch:2:") for call in fetches), fetches


@pytest.mark.parametrize("name", ["list_limit_zero", "list_limit_over"], ids=["zero", "over"])
def test_q11_a_limit_outside_1_to_200_is_refused_and_nothing_is_listed(queries, name):
    outcome = queries[name]
    _refused(outcome, 422, "validation_failed")
    assert _calls(outcome, "list:") == []


def test_q12_a_limit_of_200_is_accepted(queries):
    assert _returned(queries["list_limit_top"])[0] is not None


@pytest.mark.parametrize("name", ["list_bad_outcome", "list_bad_source"])
def test_q13_a_filter_value_outside_the_pattern_is_refused_and_nothing_is_listed(queries, name):
    outcome = queries[name]
    _refused(outcome, 422, "validation_failed")
    assert _calls(outcome, "list:") == []


def test_q14_a_project_id_outside_the_pattern_is_skipped_not_queried(queries):
    outcome = queries["list_bad_project_id"]
    (query,) = _calls(outcome, "list:")
    assert _in_projects(query) == {"p1"}, query
    assert _run_ids(_returned(outcome)[0]) == {"run-p1", "run-closed"}


def test_q15_a_scope_with_no_projects_lists_nothing_and_asks_temporal_nothing(queries):
    outcome = queries["list_no_projects"]
    assert _returned(outcome) == [[], None]
    assert _calls(outcome, "list:") == [] and _calls(outcome, "fetch:") == []
    assert _calls(outcome, "count:") == []


def test_q16_the_count_of_the_visible_runs(queries):
    assert _returned(queries["count_visible"]) == 3


def test_q17_the_count_with_an_outcome_filter(queries):
    assert _returned(queries["count_outcome"]) == 1


def test_q18_a_count_filter_outside_the_pattern_is_refused(queries):
    outcome = queries["count_bad_filter"]
    _refused(outcome, 422, "validation_failed")
    assert _calls(outcome, "count:") == []


def test_q19_a_count_of_a_scope_with_no_projects_is_zero_and_asks_nothing(queries):
    outcome = queries["count_no_projects"]
    assert _returned(outcome) == 0
    assert _calls(outcome, "count:") == []


# --- signals (fake client) ----------------------------------------------------------------------


def test_n01_a_decision_the_run_accepts_is_answered_with_the_run_result(signals):
    returned = _returned(signals["decide_won"])
    assert returned["result"] == "won"
    assert returned["winner"]["id"] == "usr_a"


@pytest.mark.parametrize(
    ("name", "status", "code"),
    [
        ("decide_stale", 409, "decision_stale"),
        ("decide_not_a_person", 403, "not_a_person"),
        ("decide_unknown", 404, "not_found"),
        ("decide_invalid", 422, "validation_failed"),
    ],
    ids=["stale", "not_a_person", "unknown", "invalid"],
)
def test_n02_the_runs_refusal_maps_to_its_problem(signals, name, status, code):
    _refused(signals[name], status, code)


def test_n03_a_decision_on_a_closed_run_is_a_run_not_active(signals):
    _refused(signals["decide_closed"], 409, "run_not_active")


def test_n04_a_decision_naming_another_run_is_not_found_and_never_sent(signals):
    outcome = signals["decide_other_run"]
    _refused(outcome, 404, "not_found")
    assert outcome["updates"] == []
    assert _calls(outcome, "update:") == []


def test_n05_a_decision_on_a_run_outside_the_scope_is_not_found_and_never_sent(signals):
    outcome = signals["decide_out_of_scope"]
    _refused(outcome, 404, "not_found")
    assert _calls(outcome, "update:") == []


def test_n06_a_decision_on_an_unknown_run_is_not_found(signals):
    _refused(signals["decide_unknown_run"], 404, "not_found")


def test_n07_the_run_is_checked_before_the_decision_is_sent(signals):
    calls = signals["decide_won"]["calls"]
    assert calls.index("describe:run-p1") < calls.index("update:decide:run-p1"), calls


def test_n08_a_cancel_is_sent_to_the_run(signals):
    outcome = signals["cancel_ok"]
    assert _returned(outcome) is None
    assert "cancel:run-p1" in outcome["calls"]
    assert outcome["cancelled"] == ["run-p1"]


def test_n09_a_cancel_of_a_closed_run_is_a_run_not_active(signals):
    outcome = signals["cancel_closed"]
    _refused(outcome, 409, "run_not_active")
    assert outcome["cancelled"] == []


def test_n10_a_cancel_of_a_run_outside_the_scope_is_not_found_and_never_sent(signals):
    outcome = signals["cancel_out_of_scope"]
    _refused(outcome, 404, "not_found")
    assert _calls(outcome, "cancel:") == []


# --- static: the pure helper, the boundary, the one client --------------------------------------


def test_p01_the_pure_start_helper_is_a_module_of_its_own():
    pure = importlib.import_module("sdlc.p7_start")
    graph = importlib.import_module("sdlc.graph.start")
    assert _signature(pure.start_p7_run) == _signature(graph.start_p7_run)


def test_p02_the_graph_start_helper_starts_the_run_the_pure_helper_starts():
    pure = importlib.import_module("sdlc.p7_start")
    graph = importlib.import_module("sdlc.graph.start")
    start = SimpleNamespace(
        project_id="p1",
        company_id="company_1",  # CR-P3-05 §1: the search attribute reads it
        title="Greenfield",
        agent_config=SimpleNamespace(value={"config": {"execution_timeout_hours": 2}}),
    )
    direct, through_graph = _Recorder(), _Recorder()
    kwargs = {"id": "run-p2", "task_queue": "q", "self_hosted": True}
    asyncio.run(pure.start_p7_run(direct, "GraphWorkflow", start, **kwargs))
    asyncio.run(graph.start_p7_run(through_graph, "GraphWorkflow", start, **kwargs))
    assert through_graph.calls == direct.calls
    assert direct.calls, "the pure helper started nothing"


#: The pure helper may import temporalio's enum (its id reuse policy), but no content module and
#: not sdlc.graph, which reaches the graph store: the control plane imports the helper.
PURE_HELPER_BANNED = (*CONTENT_AND_WORKFLOW, "sdlc.graph")


def test_p03_the_pure_helper_imports_no_content_module_and_no_graph_module():
    path = SRC / "sdlc" / "p7_start.py"
    assert path.is_file(), "src/sdlc/p7_start.py does not exist"
    offenders = [
        name
        for name in _imported(path, _package_of(path))
        if any(name == banned or name.startswith(banned + ".") for banned in PURE_HELPER_BANNED)
    ]
    assert offenders == []


def test_k01_no_other_temporal_client_under_kroker_server():
    """Every Temporal call of the control plane goes through run_gateway: no other module imports
    temporalio, and none calls a client method or Client.connect."""
    offenders = []
    for path in sorted((SRC / "kroker_server").rglob("*.py")):
        if GATEWAY in path.parents:
            continue
        package = _package_of(path)
        for name in _imported(path, package):
            if name == "temporalio" or name.startswith("temporalio."):
                offenders.append(f"{path.name}: imports {name}")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            attr = node.func.attr
            owner = node.func.value
            if attr in CLIENT_CALLS:
                offenders.append(f"{path.name}: calls .{attr}(")
            if attr == "connect" and isinstance(owner, ast.Name) and owner.id == "Client":
                offenders.append(f"{path.name}: calls Client.connect(")
    assert offenders == []


def test_k02_the_gateway_package_has_its_five_modules():
    missing = [name for name in GATEWAY_MODULES if not (GATEWAY / f"{name}.py").is_file()]
    assert missing == [], f"missing under src/kroker_server/run_gateway: {missing}"


def test_k03_the_gateway_imports_no_content_module_and_no_workflow_module():
    assert GATEWAY.is_dir(), "src/kroker_server/run_gateway does not exist"
    offenders = []
    for path in sorted(GATEWAY.glob("*.py")):
        for name in _imported(path, GATEWAY_PACKAGE):
            if any(
                name == banned or name.startswith(banned + ".") for banned in CONTENT_AND_WORKFLOW
            ):
                offenders.append(f"{path.name}: {name}")
    assert offenders == []


def test_k04_import_linter_stays_green_with_the_gateway_in_place():
    """The boundary is lint-imports' contracts. They hold today (the guard k01 is why), and the
    gateway must keep them: kroker_server reaches no workflow and no graph start module."""
    lint = pathlib.Path(sys.executable).with_name("lint-imports")
    done = subprocess.run(
        [str(lint)], cwd=REPO, capture_output=True, text=True, check=False, timeout=300
    )
    assert done.returncode == 0, (done.stdout + done.stderr)[-2000:]
