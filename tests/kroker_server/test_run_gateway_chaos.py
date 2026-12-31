"""027 T417 adversarial rows for the run gateway: what a caller can reach beyond its projects,
what a refusal reveals, and whether a refused start still starts.

The gateway lives in src/kroker_server/run_gateway, which does not exist yet, so every row that
calls it is RED on the import with the reason in its message. The rows are written against the
contract (.workspace/tmp/be4/t417/contract.md) and the happy suite's fake client.

Groups:

- visibility: the visibility query is built only from the caller's projects, from values that pass
  the identifier rule, and within the paging bounds; a hostile value is refused before Temporal is
  called, and a hostile project id is skipped.
- cross-project: a run outside the caller's projects, with no project attribute, or unknown, is a
  404 for every operation, and no operation reaches the run.
- information: the three 404 cases answer identically and echo nothing the caller sent; a failing
  transport does not put its address into the response.
- refusals: each refused start is refused with its code and starts nothing; the deployment setting
  refuses a value it does not know.
- store (docker): a bound repository refuses a brownfield start, the binding belongs to one company,
  an unknown project is refused, and a duplicate run id does not start a second run.

Every child run is bounded (run_gateway_chaos_probes sets per-check and per-probe timeouts, and
models_kit.child bounds the process), so no row can hang the suite.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from control_db import control_database
from models_kit import child

PROBES = "run_gateway_chaos_probes"
VISIBLE = {"run-p1", "run-p2", "run-closed"}
SEED = [
    "INSERT INTO company (company_id, id, name) VALUES ('acme', 'acme', 'Acme'), "
    "('other', 'other', 'Other')",
    "INSERT INTO project (company_id, id, name) VALUES ('acme', 'p1', 'P1'), "
    "('acme', 'p2', 'P2'), ('other', 'p1', 'OP1'), ('other', 'p2', 'OP2')",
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


def _describe(outcome: dict[str, Any]) -> dict[str, Any]:
    return {key: outcome[key] for key in ("returned", "problem", "raised") if key in outcome}


def _problem(outcome: dict[str, Any]) -> dict[str, Any]:
    if "problem" not in outcome:
        pytest.fail(f"expected a refusal, got {_describe(outcome)}", pytrace=False)
    return outcome["problem"]


def _refused(outcome: dict[str, Any], status: int, code: str) -> dict[str, Any]:
    problem = _problem(outcome)
    assert (problem["status"], problem["code"]) == (status, code), problem
    return problem


def _returned(outcome: dict[str, Any]) -> Any:
    if "returned" not in outcome:
        pytest.fail(f"no value returned: {_describe(outcome)}", pytrace=False)
    return outcome["returned"]


def _calls(outcome: dict[str, Any], prefix: str) -> list[str]:
    return [call for call in outcome["calls"] if call.startswith(prefix)]


def _no_temporal(outcome: dict[str, Any]) -> None:
    """Nothing reached the fake Temporal client: no call of any kind."""
    assert outcome["calls"] == [], outcome["calls"]


def _self_hosted(outcome: dict[str, Any]) -> bool:
    value = outcome["self_hosted"]
    if value.get("missing"):
        pytest.fail("the settings carry no SELF_HOSTED", pytrace=False)
    return value["value"]


def _run_ids(rows: list[dict[str, Any]]) -> set[str]:
    return {row["run_id"] for row in rows}


# --- fixtures -----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def visibility() -> dict[str, Any]:
    return _probe("visibility_injection", env=_env())


@pytest.fixture(scope="module")
def cross_project() -> dict[str, Any]:
    return _probe("cross_project", env=_env())


@pytest.fixture(scope="module")
def info() -> dict[str, Any]:
    return _probe("info_leaks", env=_env())


@pytest.fixture(scope="module")
def refusals() -> dict[str, Any]:
    return _probe("start_refusals", env={**_env(), "KROKER_COMPANY_ID": "acme"})


@pytest.fixture(scope="module")
def store() -> dict[str, Any]:
    with control_database(seed=SEED) as info_:
        yield info_


@pytest.fixture(scope="module")
def starts_store(store) -> dict[str, Any]:
    return _probe("store_starts", env={**_env(dsn=store["dsn"]), "KROKER_COMPANY_ID": "acme"})


# --- visibility: injection and bounds -----------------------------------------------------------


@pytest.mark.parametrize("index", range(6))
def test_v01_a_hostile_outcome_is_refused_before_temporal_is_asked(visibility, index):
    outcome = visibility[f"outcome_{index}"]
    _refused(outcome, 422, "validation_failed")
    _no_temporal(outcome)


def test_v02_an_outcome_given_as_a_list_is_refused_before_temporal(visibility):
    outcome = visibility["outcome_list"]
    _refused(outcome, 422, "validation_failed")
    _no_temporal(outcome)


def test_v03_a_hostile_outcome_is_refused_by_the_count_too(visibility):
    outcome = visibility["count_hostile"]
    _refused(outcome, 422, "validation_failed")
    assert not _calls(outcome, "count:"), outcome["calls"]


def test_v04_a_source_with_a_trailing_newline_is_refused(visibility):
    outcome = visibility["source_newline"]
    _refused(outcome, 422, "validation_failed")
    _no_temporal(outcome)


def test_v05_hostile_project_ids_are_skipped_and_never_reach_the_query(visibility):
    # the scope holds one valid project (p1) beside the hostile ones, so a query is made
    outcome = visibility["project_hostile"]
    rows, _ = _returned(outcome)
    queries = _calls(outcome, "list:")
    assert queries, outcome["calls"]
    for query in queries:
        assert " OR " not in query and "p3" not in query and "\n" not in query, query
    assert "run-p1" in _run_ids(rows), rows
    assert {row["project_id"] for row in rows} <= {"p1"}, rows


def test_v06_a_count_with_only_hostile_project_ids_is_zero_without_temporal(visibility):
    outcome = visibility["count_project_hostile"]
    assert _returned(outcome) == 0, outcome
    assert not _calls(outcome, "count:"), outcome["calls"]


def test_v07_when_every_project_id_is_skipped_the_list_is_empty_without_temporal(visibility):
    outcome = visibility["only_hostile_projects"]
    rows, token = _returned(outcome)
    assert rows == [] and token is None, (rows, token)
    assert not _calls(outcome, "list:") and not _calls(outcome, "count:"), outcome["calls"]


def test_v08_a_scope_with_no_projects_is_empty_without_temporal(visibility):
    outcome = visibility["no_projects"]
    rows, token = _returned(outcome)
    assert rows == [] and token is None, (rows, token)
    _no_temporal(outcome)


@pytest.mark.parametrize("name", ["limit_0", "limit_201", "limit_-1"])
def test_v09_a_limit_outside_one_to_two_hundred_is_refused_without_temporal(visibility, name):
    outcome = visibility[name]
    _refused(outcome, 422, "validation_failed")
    _no_temporal(outcome)


@pytest.mark.parametrize("name", ["forged_token", "out_of_range_token", "junk_token"])
def test_v10_a_forged_page_token_returns_only_visible_rows_or_refuses(visibility, name):
    outcome = visibility[name]
    assert "raised" not in outcome, outcome.get("raised")
    if "returned" in outcome:
        rows, _ = _returned(outcome)
        assert {row["project_id"] for row in rows} <= {"p1", "p2"}, rows


def test_v11_the_positive_list_returns_the_visible_runs_only(visibility):
    rows, _ = _returned(visibility["list_ok"])
    assert _run_ids(rows) == VISIBLE, rows
    assert all(row["project_id"] in {"p1", "p2"} for row in rows), rows


def test_v12_the_positive_count_counts_the_visible_runs_only(visibility):
    assert _returned(visibility["count_ok"]) == 3


# --- cross-project run ids ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "name", ["foreign_run_project", "noproj_run_project", "unknown_run_project"]
)
def test_x01_a_run_outside_the_callers_projects_is_not_found(cross_project, name):
    _refused(cross_project[name], 404, "not_found")


def test_x02_a_foreign_runs_cards_are_not_found_and_never_queried(cross_project):
    outcome = cross_project["foreign_cards"]
    _refused(outcome, 404, "not_found")
    assert not _calls(outcome, "query:"), outcome["calls"]


def test_x03_a_foreign_decide_is_not_found_and_sends_no_update(cross_project):
    outcome = cross_project["foreign_decide"]
    _refused(outcome, 404, "not_found")
    assert outcome["updates"] == [], outcome["updates"]


def test_x04_a_decision_naming_a_foreign_run_is_not_delivered_to_an_own_run(cross_project):
    outcome = cross_project["decide_names_foreign_run"]
    _refused(outcome, 404, "not_found")
    assert outcome["updates"] == [], outcome["updates"]
    assert not _calls(outcome, "update:"), outcome["calls"]


def test_x05_a_foreign_cancel_is_not_found_and_cancels_nothing(cross_project):
    outcome = cross_project["foreign_cancel"]
    _refused(outcome, 404, "not_found")
    assert outcome["cancelled"] == [], outcome["cancelled"]


def test_x06_a_run_without_a_project_cannot_be_cancelled(cross_project):
    outcome = cross_project["noproj_cancel"]
    _refused(outcome, 404, "not_found")
    assert outcome["cancelled"] == [], outcome["cancelled"]


def test_x07_the_own_run_project_is_its_project(cross_project):
    assert _returned(cross_project["own_run_project"]) == "p1"


def test_x08_a_decide_for_an_own_run_reaches_it_once(cross_project):
    outcome = cross_project["own_decide"]
    assert "raised" not in outcome, outcome.get("raised")
    assert len(outcome["updates"]) == 1, outcome["updates"]


def test_x09_a_cancel_of_an_own_run_cancels_that_run(cross_project):
    outcome = cross_project["own_cancel"]
    assert "raised" not in outcome, outcome.get("raised")
    assert outcome["cancelled"] == ["run-p2"], outcome["cancelled"]


# --- information in the refusals ----------------------------------------------------------------


def test_i01_the_foreign_noproject_and_unknown_runs_answer_identically(info):
    foreign = _problem(info["foreign_run_project"])
    assert _problem(info["noproj_run_project"]) == foreign
    assert _problem(info["unknown_run_project"]) == foreign


def test_i02_a_secret_shaped_run_id_answers_like_an_unknown_one(info):
    assert _problem(info["secret_run_project"]) == _problem(info["unknown_run_project"])


def test_i03_the_refusal_does_not_echo_the_run_id_it_was_asked_about(info):
    for name, needle in (
        ("foreign_run_project", "run-p3"),
        ("unknown_run_project", "run-missing"),
        ("secret_run_project", "SECRET-417"),
    ):
        detail = _problem(info[name])["detail"]
        assert needle not in detail, (name, detail)


def test_i04_a_decide_on_a_foreign_run_answers_like_an_unknown_one(info):
    assert _problem(info["foreign_decide"]) == _problem(info["unknown_decide"])


@pytest.mark.parametrize("name", ["broken_run_project", "broken_list", "broken_count"])
def test_i05_a_failing_transport_is_a_server_problem_with_no_internal_address(info, name):
    outcome = info[name]
    assert "raised" not in outcome, f"the transport error reached the caller: {outcome['raised']}"
    problem = _problem(outcome)
    assert problem["status"] >= 500, problem
    for leaked in ("10.0.0.5", "/etc/kroker", "7233"):
        assert leaked not in problem["detail"], problem


# --- starts: refusals never start a run ---------------------------------------------------------

REFUSALS = {
    "no_project": (422, "validation_failed"),
    "agent_principal": (403, "not_a_person"),
    "kroker_principal": (403, "not_a_person"),
    "out_of_scope": (404, "not_found"),
    "lookalike_space": (422, "validation_failed"),
    "lookalike_case": (404, "not_found"),
    "lookalike_newline": (422, "validation_failed"),
    "run_id_newline": (422, "validation_failed"),
    "run_id_nul": (422, "validation_failed"),
    "run_id_empty": (422, "validation_failed"),
    "run_id_unicode": (422, "validation_failed"),
    "run_id_secret": (422, "validation_failed"),
    "sha_mismatch": (422, "validation_failed"),
}


@pytest.mark.parametrize("name", sorted(REFUSALS))
def test_s01_a_refused_start_is_refused_with_its_code_and_starts_nothing(refusals, name):
    outcome = refusals[name]
    status, code = REFUSALS[name]
    _refused(outcome, status, code)
    assert outcome["started"] == [], outcome["started"]
    assert not _calls(outcome, "start:"), outcome["calls"]


def test_s02_a_refused_start_does_not_echo_the_run_id_it_was_given(refusals):
    detail = _problem(refusals["run_id_secret"])["detail"]
    assert "SECRET" not in detail, detail


# --- the deployment setting ---------------------------------------------------------------------


def test_d01_an_unset_deployment_is_self_hosted():
    outcome = _probe("deployment_probe", env=_env())
    assert outcome["setup"] == {"ok": True}, outcome["setup"]
    assert _self_hosted(outcome) is True


@pytest.mark.parametrize(("value", "expected"), [("self_hosted", True), ("hybrid", False)])
def test_d02_a_known_deployment_value_is_read(value, expected):
    outcome = _probe("deployment_probe", env=_env({"KROKER_DEPLOYMENT": value}))
    assert outcome["setup"] == {"ok": True}, outcome["setup"]
    assert _self_hosted(outcome) is expected


@pytest.mark.parametrize("value", ["Hybrid", "hybrid ", "", "self-hosted", "SELF_HOSTED", "true"])
def test_d03_an_unknown_deployment_value_refuses_the_setup(value):
    outcome = _probe("deployment_probe", env=_env({"KROKER_DEPLOYMENT": value}))
    assert "error" in outcome["setup"], (
        f"KROKER_DEPLOYMENT={value!r} set up, with SELF_HOSTED={outcome.get('self_hosted')!r}"
    )


# --- starts: the control store (docker) ---------------------------------------------------------


@pytest.mark.docker
def test_s03_a_brownfield_project_is_refused_and_nothing_starts(starts_store):
    outcome = starts_store["bound_start"]
    _refused(outcome, 422, "validation_failed")
    assert outcome["started"] == [], outcome["started"]


@pytest.mark.docker
def test_s04_an_unbound_project_starts_one_run(starts_store):
    outcome = starts_store["unbound_start"]
    assert _returned(outcome) == "run-ok", outcome
    assert [started["id"] for started in outcome["started"]] == ["run-ok"]


@pytest.mark.docker
def test_s05_a_binding_in_one_company_does_not_refuse_the_same_project_id_in_another(starts_store):
    outcome = starts_store["other_company_same_id"]
    assert _returned(outcome) == "run-other", outcome.get("problem") or outcome.get("raised")


@pytest.mark.docker
def test_s06_a_project_the_store_does_not_hold_is_not_found_and_starts_nothing(starts_store):
    outcome = starts_store["unknown_in_store"]
    _refused(outcome, 404, "not_found")
    assert outcome["started"] == [], outcome["started"]


@pytest.mark.docker
def test_s07_a_lookalike_of_a_bound_project_id_is_refused_as_invalid_and_starts_nothing(
    starts_store,
):
    # "p2 " is no GraphStart project_id (the identifier pattern is ^\S+$), so the schema refuses it
    # before the scope or the store is read
    outcome = starts_store["lookalike_of_bound"]
    _refused(outcome, 422, "validation_failed")
    assert outcome["started"] == [], outcome["started"]


@pytest.mark.docker
def test_s08_a_duplicate_run_id_is_refused_and_starts_no_second_run(starts_store):
    outcome = starts_store["duplicate_second"]
    _refused(outcome, 409, "idempotency_mismatch")
    assert len(outcome["started"]) == 1, outcome["started"]
