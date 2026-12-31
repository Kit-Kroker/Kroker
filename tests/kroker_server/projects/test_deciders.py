"""027 T413: "Who decides": the table of decision kinds to roles, read and written per project. Real
Postgres and real HTTP (Django's test client) in child interpreters; deciders_probes.py holds what
runs there, on the company T412's rows use. Rows: d (GET and PUT, refusals and the accepted write,
the audit, the unheld kinds), h (the held flag, CR-P3-10) and k (the contract). The unheld kinds are
a service; the wire carries their boolean, held."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from projects_kit import Stub, child, control_database, oidc_env

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tests" / "conformance"))  # emit_kit lives with the conformance tests
from emit_kit import emitted  # noqa: E402 - the path above is the conformance kit's own

CLIENT = "kroker-test-console"
PROBLEM = "application/problem+json"
BILLING, PLAIN = "prj_billing_01", "prj_plain_01"
KINDS = [
    "clarify", "triage.hold", "gate.architecture", "gate.plan", "gate.task", "tool.escalation",
    "design.review", "gate.merge", "gate.deploy", "budget", "factory.measured", "lab.finalists",
    "swarm.checks_undecided", "agent.risky_action", "brain.revert_protected",
]  # fmt: skip
TECH_LEAD_KINDS = [
    "triage.hold", "gate.architecture", "gate.plan", "gate.task", "tool.escalation",
    "gate.merge", "gate.deploy", "factory.measured", "swarm.checks_undecided",
    "agent.risky_action",
]  # fmt: skip
DEFAULTS = {kind: "tech_lead" for kind in TECH_LEAD_KINDS}
DEFAULTS.update(
    {"clarify": "product_owner", "design.review": "designer", "budget": "owner",
     "lab.finalists": "owner", "brain.revert_protected": "owner"}
)  # fmt: skip
CHANGED = {**DEFAULTS, "clarify": "developer", "factory.measured": "owner"}


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view["text"] else {}


def _ok(view: dict) -> dict:
    assert view["status"] == 200, view
    return _body(view)


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    assert _body(view).get("code") == code, view


def _table(view: dict) -> dict[str, str]:
    """The stored table as kind -> role; every kind must appear once."""
    mappings = _ok(view)["mappings"]
    kinds = [mapping["decision_kind"] for mapping in mappings]
    assert sorted(kinds) == sorted(KINDS), kinds
    return {mapping["decision_kind"]: mapping["role"] for mapping in mappings}


def _errors(view: dict) -> set[tuple[str, str]]:
    """The offending rows a 422 names, as (kind, role); each must give a reason."""
    errors = _body(view).get("errors")
    assert isinstance(errors, list) and errors, _body(view)
    for error in errors:
        assert error.get("reason"), error
    return {(error["decision_kind"], error["role"]) for error in errors}


@pytest.fixture(scope="module")
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


@pytest.fixture(scope="module")
def world(stub):
    with control_database() as info:
        result = child("deciders_world", oidc_env(stub, dsn=info["dsn"]), module="deciders_probes")
    assert "crash" not in result, result
    return result


# --- reads: GET /projects/{p}/deciders


@pytest.mark.docker
def test_d01_the_table_needs_a_session(world):
    _problem(world["anon_get"], 401, "unauthenticated")


@pytest.mark.docker
def test_d02_a_member_reads_the_table_as_project_id_and_mappings_and_nothing_else(world):
    body = _ok(world["ann_get"])
    assert set(body) == {"project_id", "mappings"}, body
    assert body["project_id"] == BILLING


@pytest.mark.docker
def test_d03_the_table_names_every_kind_of_the_catalogue_once(world):
    _table(world["ann_get"])  # asserts the fifteen kinds, each once


@pytest.mark.docker
def test_d04_with_nothing_stored_every_kind_shows_the_catalogue_default(world):
    assert _table(world["ann_get"]) == DEFAULTS


@pytest.mark.docker
def test_d05_the_company_owner_reads_a_project_they_are_not_a_member_of(world):
    assert _table(world["owen_get_billing"]) == DEFAULTS


@pytest.mark.docker
def test_d06_a_member_of_any_role_reads_the_table(world):
    assert _table(world["bob_get"]) == DEFAULTS


@pytest.mark.docker
def test_d07_a_stranger_and_an_unknown_project_get_404_not_found(world):
    _problem(world["cara_get"], 404, "not_found")
    _problem(world["dan_get"], 404, "not_found")
    _problem(world["owen_get_nope"], 404, "not_found")


@pytest.mark.docker
def test_d08_the_read_carries_an_etag_that_stays_the_same_across_reads(world):
    assert world["ann_get"]["etag"], world["ann_get"]
    assert world["ann_get_again"]["etag"] == world["ann_get"]["etag"]


# --- refusals: PUT /projects/{p}/deciders (none may change the table)


@pytest.mark.docker
def test_d09_a_write_without_a_session_is_401_unauthenticated(world):
    _problem(world["put_anon"], 401, "unauthenticated")


@pytest.mark.docker
def test_d10_a_write_without_the_csrf_token_is_403_csrf_rejected(world):
    _problem(world["put_no_csrf"], 403, "csrf_rejected")


@pytest.mark.docker
def test_d11_a_write_without_if_match_is_412_stale_if_match(world):
    _problem(world["put_no_tag"], 412, "stale_if_match")


@pytest.mark.docker
def test_d12_a_write_with_a_stale_if_match_is_412_stale_if_match(world):
    _problem(world["put_stale"], 412, "stale_if_match")


@pytest.mark.docker
def test_d13_a_developer_may_not_edit_the_table_and_gets_403_scope_missing(world):
    _problem(world["put_developer"], 403, "scope_missing")


@pytest.mark.docker
def test_d14_a_stranger_gets_404_not_found_on_write(world):
    _problem(world["put_dan"], 404, "not_found")


@pytest.mark.docker
def test_d15_a_body_missing_a_kind_is_422_validation_failed(world):
    _problem(world["put_missing_kind"], 422, "validation_failed")


@pytest.mark.docker
def test_d16_a_body_naming_a_kind_twice_is_422_validation_failed(world):
    _problem(world["put_duplicate_kind"], 422, "validation_failed")


@pytest.mark.docker
def test_d17_a_body_naming_an_unknown_kind_is_422_validation_failed(world):
    _problem(world["put_unknown_kind"], 422, "validation_failed")


@pytest.mark.docker
def test_d18_a_body_naming_an_unknown_role_is_422_validation_failed(world):
    _problem(world["put_unknown_role"], 422, "validation_failed")


@pytest.mark.docker
def test_d19_a_mapping_to_viewer_is_422_and_names_that_row_in_errors(world):
    _problem(world["put_viewer"], 422, "validation_failed")
    assert _errors(world["put_viewer"]) == {("clarify", "viewer")}


@pytest.mark.docker
def test_d20_every_offending_row_is_named_in_errors(world):
    _problem(world["put_three_bad"], 422, "validation_failed")
    assert _errors(world["put_three_bad"]) == {
        ("clarify", "viewer"),
        ("factory.measured", "product_owner"),
        ("brain.revert_protected", "tech_lead"),
    }


@pytest.mark.docker
def test_d21_factory_measured_needs_the_publish_permission_a_developer_lacks(world):
    _problem(world["put_factory_developer"], 422, "validation_failed")
    assert _errors(world["put_factory_developer"]) == {("factory.measured", "developer")}


@pytest.mark.docker
def test_d22_the_refusals_wrote_nothing_to_the_table_or_the_audit(world):
    assert world["audit_before_refusals"] == []
    assert _table(world["billing_after_refusals"]) == DEFAULTS
    assert world["audit_after_refusals"] == []


# --- the accepted write


@pytest.mark.docker
def test_d23_an_owner_or_tech_lead_write_is_200_with_the_stored_table(world):
    assert _table(world["put_ok"]) == CHANGED


@pytest.mark.docker
def test_d24_the_next_read_shows_the_change_at_once(world):
    assert _table(world["billing_after"]) == CHANGED


@pytest.mark.docker
def test_d25_the_tag_a_write_replaced_is_412_afterwards(world):
    _problem(world["put_old_tag"], 412, "stale_if_match")


@pytest.mark.docker
def test_d26_a_write_that_changes_nothing_is_200(world):
    assert _table(world["put_nothing_changed"]) == CHANGED


@pytest.mark.docker
def test_d27_the_audit_holds_the_changed_kinds_only_with_before_and_after(world):
    rows = world["audit_billing"]
    assert rows, "the accepted write must be audited"
    first = rows[0]
    assert first["principal"] == "usr_ann", first
    assert first["policy_diff"] == {
        "before": {"clarify": "product_owner", "factory.measured": "tech_lead"},
        "after": {"clarify": "developer", "factory.measured": "owner"},
    }, first["policy_diff"]


@pytest.mark.docker
def test_d28_the_company_owner_holds_no_project_role_so_may_not_write(world):
    """The company-wide role is for company operations; inside a project the project role rules."""
    assert world["owen_put_plain"]["status"] == 403, world["owen_put_plain"]


# --- the unheld kinds: a service, not a wire field


@pytest.mark.docker
def test_d29_a_kind_mapped_to_a_role_nobody_holds_is_unheld(world):
    # Billing: Ann is tech_lead, Bob developer, Olga and the company Owner hold owner; nobody holds
    # product_owner or designer, so only design.review stays unheld after the accepted write.
    assert world["unheld_billing"] == ["design.review"], world["unheld_billing"]


@pytest.mark.docker
def test_d30_a_project_with_no_members_leaves_only_the_company_owner_roles_held(world):
    # Plain has no members: developer (clarify, after the write), designer and tech_lead are
    # unheld; owner is held by the company Owner, so the three owner kinds are not unheld.
    assert world["unheld_plain"] == sorted(["clarify", "design.review", *TECH_LEAD_KINDS])


# --- the held flag (CR-P3-10): every mapping says whether anyone holds its role now


def _held(view: dict) -> dict[str, bool]:
    """The held flag of each kind, as the view names it; every flag must be a boolean."""
    mappings = _ok(view)["mappings"]
    for mapping in mappings:
        assert isinstance(mapping.get("held"), bool), mapping
    return {mapping["decision_kind"]: mapping["held"] for mapping in mappings}


# a kind is held when a member, or the company Owner for owner, holds its mapped role
DEFAULT_HELD = {kind: DEFAULTS[kind] in ("tech_lead", "owner") for kind in KINDS}
PLAIN_HELD = {kind: DEFAULTS[kind] == "owner" for kind in KINDS}  # no members: only owner
WRITTEN_HELD = {kind: kind != "design.review" for kind in KINDS}  # nobody is a designer
AFTER_MEMBERSHIP_HELD = {kind: kind != "clarify" for kind in KINDS}  # no developer now


@pytest.mark.docker
def test_h01_every_mapping_of_the_read_carries_a_boolean_held(world):
    _held(world["ann_get"])  # asserts each mapping has a boolean


@pytest.mark.docker
def test_h02_with_nothing_stored_a_kind_is_held_when_its_default_role_has_a_holder(world):
    assert _held(world["ann_get"]) == DEFAULT_HELD


@pytest.mark.docker
def test_h03_the_company_owner_holds_owner_in_every_project_so_only_owner_kinds_are_held(world):
    assert _held(world["owen_get_plain"]) == PLAIN_HELD


@pytest.mark.docker
def test_h04_the_write_answer_flags_held_for_the_table_it_stored(world):
    assert _table(world["put_ok"]) == CHANGED
    assert _held(world["put_ok"]) == WRITTEN_HELD


@pytest.mark.docker
def test_h05_the_next_read_flags_the_same_held_values(world):
    assert _held(world["billing_after"]) == WRITTEN_HELD


@pytest.mark.docker
def test_h06_a_membership_change_moves_held_and_leaves_the_table_as_it_was(world):
    assert world["bob_designer"]["status"] == 200, world["bob_designer"]
    assert _table(world["after_membership"]) == CHANGED
    assert _held(world["after_membership"]) == AFTER_MEMBERSHIP_HELD


@pytest.mark.docker
def test_h07_a_write_with_the_tag_from_before_a_membership_change_is_accepted(world):
    assert world["put_after_membership"]["status"] == 200, world["put_after_membership"]


@pytest.mark.docker
def test_h08_the_etag_covers_kind_and_role_only_so_membership_leaves_it_unchanged(world):
    before = world["billing_after"].get("etag")
    assert before, world["billing_after"]
    assert world["after_membership"].get("etag") == before


@pytest.mark.docker
def test_h09_a_write_that_echoes_held_is_accepted_and_the_flag_is_not_stored(world):
    assert world["put_echo_held"]["status"] == 200, world["put_echo_held"]
    assert _table(world["billing_after_echo"]) == CHANGED
    assert _held(world["billing_after_echo"]) == AFTER_MEMBERSHIP_HELD


# --- the contract


def test_k01_the_emitted_control_plane_carries_get_and_put_deciders_under_api_v1():
    paths = emitted("control-plane")["paths"]
    found: dict[str, tuple[str, str]] = {}
    for path, item in paths.items():
        for method, operation in item.items():
            if isinstance(operation, dict) and "operationId" in operation:
                found[operation["operationId"]] = (method, path)
    for operation, method in (("projects_getDeciders", "get"), ("projects_updateDeciders", "put")):
        assert operation in found, operation
        assert found[operation][0] == method, found[operation]
        assert found[operation][1] == "/api/v1/projects/{project_id}/deciders", found[operation]
