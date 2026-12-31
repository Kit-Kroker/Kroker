"""CR-P3-05 chaos (docker): `start_chain` checks the company and the project's repository binding.

Contract: .workspace/tmp/be4/cr05/contract.md, items 5 and 6. The control store is seeded with
two companies and three projects:
- acme p1: no bound repository;
- acme p2: bound to two urls (BOUND, SECOND_BOUND);
- other p1: another company's project.

Rows (each a child interpreter running the real `start_chain`, with a fake Temporal client):
- a01 a benign greenfield start in an unbound project starts (precondition for the refusals);
- w: a company other than settings.COMPANY_ID, or no company, is a 422 and starts nothing;
- b: a bound project starts only with a repository whose url is one of its bound urls;
- m: a bound project started greenfield, a mismatched url, or an unbound project given a
  repository is a 422 and starts nothing;
- x: a hostile repository (password, file://, hostile branch) on a bound project is a 422 that
  starts nothing and whose detail names no password.

Every refusal starts nothing (the fake client's start list is empty). Rows are RED until the
contract is implemented: today the `company_id` and `repository` fields are refused as unknown.
"""

from __future__ import annotations

import pytest
from control_db import control_database
from models_kit import child

PROBES = "repository_start_probes"
BOUND = "https://git.example.test/o/bound.git"
SECOND_BOUND = "git@git.example.test:o/second.git"
SEED = [
    "INSERT INTO company (company_id, id, name) VALUES ('acme', 'acme', 'Acme'), "
    "('other', 'other', 'Other')",
    "INSERT INTO project (company_id, id, name) VALUES ('acme', 'p1', 'P1'), "
    "('acme', 'p2', 'P2'), ('other', 'p1', 'OP1')",
    "INSERT INTO project_repository (company_id, project, repository) "
    "VALUES ('acme', 'p2', 'https://git.example.test/o/bound.git'), "
    "('acme', 'p2', 'git@git.example.test:o/second.git')",
]
ENV = {"KROKER_COMPANY_ID": "acme"}

pytestmark = pytest.mark.docker


@pytest.fixture(scope="module")
def store():
    with control_database(seed=SEED) as info:
        yield info


@pytest.fixture(scope="module")
def results(store) -> dict:
    env = dict(ENV, KROKER_CONTROL_DSN=store["dsn"])
    outcome = child("starts", env=env, module=PROBES)
    if "crash" in outcome:
        pytest.fail(f"the starts probe crashed:\n{outcome['crash']}", pytrace=False)
    return outcome


def _started(name: str, results: dict) -> list[str]:
    return results[name]["started"]


def _refused(name: str, results: dict, benign: str = "greenfield_unbound") -> dict:
    """A 422 that starts nothing, counted only when the benign start of its kind starts: a
    refusal for the wrong reason (an unknown field, say) must not pass."""
    if "returned" not in results[benign]:
        pytest.fail(f"precondition: {benign} did not start: {results[benign]}", pytrace=False)
    outcome = results[name]
    if "problem" not in outcome:
        pytest.fail(f"{name}: expected a 422 refusal, got {outcome}", pytrace=False)
    assert outcome["problem"]["status"] == 422, outcome["problem"]
    assert _started(name, results) == [], f"{name} started a run"
    return outcome["problem"]


def _returned(name: str, results: dict) -> str:
    outcome = results[name]
    if "returned" not in outcome:
        pytest.fail(f"{name}: expected the run to start, got {outcome}", pytrace=False)
    assert _started(name, results) == [f"run-{name}"], _started(name, results)
    return outcome["returned"]


# --- a: the precondition ----------------------------------------------------------------------


def test_a01_a_benign_greenfield_start_in_an_unbound_project_starts(results):
    assert _returned("greenfield_unbound", results) == "run-greenfield_unbound"


# --- w: the company ----------------------------------------------------------------------------


def test_w01_another_companys_id_is_refused_and_nothing_starts(results):
    _refused("wrong_company", results, benign="greenfield_unbound")


def test_w02_a_start_with_no_company_is_refused_and_nothing_starts(results):
    _refused("company_omitted", results, benign="greenfield_unbound")


# --- b: the bound project ----------------------------------------------------------------------


def test_b01_a_bound_url_starts_the_bound_project(results):
    assert _returned("bound_match", results) == "run-bound_match"


def test_b02_the_second_bound_url_also_starts_it(results):
    assert _returned("bound_second_match", results) == "run-bound_second_match"


# --- m: the mismatches -------------------------------------------------------------------------


def test_m01_a_bound_project_started_greenfield_is_refused(results):
    _refused("bound_greenfield", results, benign="bound_match")


def test_m02_a_url_the_project_is_not_bound_to_is_refused(results):
    problem = _refused("bound_mismatch", results, benign="bound_match")
    assert "o/other.git" not in str(problem), "the refusal echoes the unbound url"


def test_m03_a_repository_on_an_unbound_project_is_refused(results):
    _refused("unbound_with_repository", results, benign="greenfield_unbound")


# --- x: hostile repositories on a bound project ------------------------------------------------


def test_x01_a_password_in_the_url_is_refused_and_not_echoed(results):
    problem = _refused("bound_password", results, benign="bound_match")
    assert "pw-SECRET-cr05" not in str(problem), "the refusal echoes the password"


def test_x02_a_file_url_is_refused_even_when_the_project_is_bound(results):
    _refused("bound_file_url", results, benign="bound_match")


@pytest.mark.parametrize("name", ["bound_hostile_branch", "bound_branch_with_space"])
def test_x03_a_hostile_base_branch_is_refused(results, name):
    _refused(name, results, benign="bound_match")


def test_x04_no_refusal_starts_a_run_under_any_case(results):
    assert "returned" in results["bound_match"], "precondition: the bound start did not start"
    started = {name: _started(name, results) for name in results if name != "crash"}
    for name, ids in started.items():
        if "problem" in results[name]:
            assert ids == [], f"{name} was refused and still started {ids}"
