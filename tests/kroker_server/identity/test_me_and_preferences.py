"""027 T410 (buildable half): GET /api/v1/me and PATCH /api/v1/me/preferences. The contract is
.workspace/tmp/be4/t410/contract.md and api/control-plane/paths/identity.yaml.

The rows run in child interpreters (me_probes) against a migrated control store, through Django's
test client, with real HTTP semantics: cookies, headers, statuses and bodies. The concurrency rows
run real threads, each on its own database connection. Every row is docker-marked and RED until the
two routes exist and are on the control router.

What the contract leaves open is pinned here as an assumption where it is used: the audit row's
object is the person's id, and an accepted PATCH with an empty body is not asserted to add an audit
row (the write is audited; an empty write may or may not change anything).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml
from sign_in_kit import child, control_database

REPO = Path(__file__).resolve().parents[3]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
sys.path.insert(0, str(REPO / "tests" / "conformance"))  # emit_kit lives with the conformance tests
from emit_kit import emitted  # noqa: E402 - the path above is the conformance kit's own

PROBLEM = "application/problem+json"
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
STRONG_TAG = re.compile(r'"[^"\s]+"')
# the trigger makes every insert into audit_entry for a preference change fail (seeded before rows)
FAIL_PREFERENCE_AUDIT = [
    "CREATE FUNCTION fail_preference_audit() RETURNS trigger LANGUAGE plpgsql AS "
    "$$ BEGIN RAISE EXCEPTION 'injected audit failure'; END $$",
    "CREATE TRIGGER fail_preference_audit BEFORE INSERT ON audit_entry FOR EACH ROW "
    "WHEN (NEW.action = 'preferences.update') EXECUTE FUNCTION fail_preference_audit()",
]


def _run(probe: str, info: dict) -> dict:
    result = child(probe, {"KROKER_CONTROL_DSN": info["dsn"]}, module="me_probes")
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        yield _run("me_world", info)


@pytest.fixture(scope="module")
def audit_fails():
    with control_database(seed=FAIL_PREFERENCE_AUDIT) as info:
        yield _run("me_audit_fails", info)


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    return json.loads(view["text"])


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    assert _body(view).get("code") == code, view


def _ok(view: dict) -> dict:
    assert view["status"] == 200, view
    return _body(view)


def _prefs(view: dict) -> dict:
    return _ok(view)["preferences"]


DEFAULTS = {"theme": "dark", "pinned_threads": []}


# --- GET /api/v1/me ------------------------------------------------------------------------------


@pytest.mark.docker
def test_g01_an_anonymous_read_is_401_unauthenticated(world):
    _problem(world["anon"], 401, "unauthenticated")


@pytest.mark.docker
def test_g02_a_bearer_token_alone_is_401_until_the_pat_row_lands(world):
    _problem(world["bearer"], 401, "unauthenticated")


@pytest.mark.docker
def test_g03_a_revoked_session_is_401(world):
    _problem(world["revoked"], 401, "unauthenticated")


@pytest.mark.docker
def test_g04_the_read_is_200_json_with_principal_projects_and_preferences(world):
    assert world["ann"]["status"] == 200, world["ann"]
    assert world["ann"]["content_type"].startswith("application/json"), world["ann"]
    assert set(_body(world["ann"])) == {"principal", "projects", "preferences"}


@pytest.mark.docker
def test_g05_the_principal_is_the_person_with_the_name_from_the_person_table(world):
    assert _ok(world["ann"])["principal"] == {
        "id": "usr_ann", "kind": "person", "display_name": "Ann Martin",
    }  # fmt: skip


@pytest.mark.docker
def test_g06_one_project_per_membership_and_the_company_wide_row_is_not_one(world):
    projects = _ok(world["ann"])["projects"]
    assert sorted(entry["project"]["id"] for entry in projects) == [BILLING, SEARCH], projects


@pytest.mark.docker
def test_g07_a_project_entry_carries_the_ref_description_and_role(world):
    entries = {entry["project"]["id"]: entry for entry in _ok(world["ann"])["projects"]}
    assert entries[BILLING] == {
        "project": {"id": BILLING, "name": "Billing", "colour": "#4f7cff"},
        "description": "Invoices, dunning and the billing gateway",
        "role": "tech_lead",
    }  # fmt: skip
    assert entries[SEARCH]["role"] == "developer"


@pytest.mark.docker
def test_g08_a_project_with_no_colour_has_no_colour_key_and_an_empty_description(world):
    projects = _ok(world["eve"])["projects"]
    assert projects == [{
        "project": {"id": PLAIN, "name": "Plain"}, "description": "", "role": "viewer",
    }], projects  # fmt: skip


@pytest.mark.docker
def test_g09_a_company_owner_with_no_project_membership_has_no_projects(world):
    assert _ok(world["cara"])["projects"] == []


@pytest.mark.docker
def test_g10_a_person_with_no_membership_has_no_projects_and_the_defaults(world):
    body = _ok(world["dan"])
    assert body["projects"] == []
    assert body["preferences"] == DEFAULTS, body


@pytest.mark.docker
def test_g11_no_stored_preference_reads_as_dark_with_no_pinned_threads(world):
    assert _prefs(world["bob"]) == DEFAULTS, world["bob"]


@pytest.mark.docker
def test_g12_the_read_carries_a_strong_etag_for_the_preferences(world):
    for name in ("ann", "bob"):
        etag = world[name]["etag"]
        assert etag is not None and STRONG_TAG.fullmatch(etag), (name, etag)


@pytest.mark.docker
def test_g13_the_etag_is_the_same_across_reads_and_across_sessions_of_one_person(world):
    _ok(world["ann"])  # the read must work before its tags mean anything
    assert world["ann"]["etag"] is not None
    assert world["ann"]["etag"] == world["ann_two"]["etag"]


@pytest.mark.docker
def test_g14_the_preferences_hold_only_theme_and_pinned_threads(world):
    for name in ("ann", "bob"):
        assert set(_body(world[name])["preferences"]) == {"theme", "pinned_threads"}


@pytest.mark.docker
def test_g15_no_session_or_csrf_secret_appears_in_any_read(world):
    _ok(world["ann"])  # a read that is refused would show none, which proves nothing
    secrets = world["secrets"]
    for name in ("ann", "ann_two", "cara", "dan", "bob", "eve"):
        surfaces = [world[name]["text"], world[name]["etag"] or ""]
        for secret in secrets:
            assert not any(secret in surface for surface in surfaces), name


# --- PATCH /api/v1/me/preferences: what is refused -----------------------------------------------


@pytest.mark.docker
def test_p01_a_write_with_no_session_is_401_unauthenticated(world):
    _problem(world["patch_anon"], 401, "unauthenticated")


@pytest.mark.docker
def test_p02_a_write_under_the_session_without_its_csrf_token_is_403_csrf_rejected(world):
    _problem(world["patch_no_csrf"], 403, "csrf_rejected")


@pytest.mark.docker
def test_p03_a_write_with_no_if_match_is_412_stale_if_match(world):
    _problem(world["patch_no_if_match"], 412, "stale_if_match")


@pytest.mark.docker
def test_p04_a_write_with_a_stale_if_match_is_412_stale_if_match(world):
    _problem(world["patch_stale"], 412, "stale_if_match")


@pytest.mark.docker
def test_p05_an_unknown_field_is_422_validation_failed(world):
    _problem(world["patch_unknown"], 422, "validation_failed")


@pytest.mark.docker
def test_p06_a_theme_outside_dark_and_light_is_422_validation_failed(world):
    _problem(world["patch_bad_theme"], 422, "validation_failed")


@pytest.mark.docker
def test_p07_a_pinned_thread_without_the_cht_prefix_is_422_validation_failed(world):
    _problem(world["patch_bad_thread"], 422, "validation_failed")


@pytest.mark.docker
def test_p08_a_write_under_a_revoked_session_is_401(world):
    _problem(world["patch_revoked"], 401, "unauthenticated")


@pytest.mark.docker
def test_p09_refused_writes_store_no_preference_and_no_audit_entry(world):
    assert _prefs(world["ann"]) == DEFAULTS, world["ann"]  # the person exists, and has no change
    assert world["rows_after_refusals"] == 0, world["rows_after_refusals"]
    assert world["pref_rows_after_refusals"] == [], world["pref_rows_after_refusals"]


# --- PATCH /api/v1/me/preferences: what lands ----------------------------------------------------


@pytest.mark.docker
def test_u01_a_valid_patch_is_200_with_the_preferences_as_stored(world):
    assert _ok(world["patch_ok"]) == {"theme": "light", "pinned_threads": []}, world["patch_ok"]


@pytest.mark.docker
def test_u02_the_patch_moves_the_etag_so_the_read_after_it_differs(world):
    _ok(world["ann_after"])  # the read after the write must work before its tag can differ
    assert world["ann_after"]["etag"] != world["ann"]["etag"]
    assert _prefs(world["ann_after"]) == {"theme": "light", "pinned_threads": []}


@pytest.mark.docker
def test_u03_the_tag_a_write_replaced_is_refused_from_then_on(world):
    _problem(world["patch_old_tag"], 412, "stale_if_match")


@pytest.mark.docker
def test_u04_an_absent_field_keeps_its_stored_value(world):
    assert _ok(world["patch_threads"]) == {
        "theme": "light", "pinned_threads": ["cht_pin_01", "cht_pin_02"],
    }, world["patch_threads"]  # fmt: skip


@pytest.mark.docker
def test_u05_pinned_threads_are_stored_in_the_order_given(world):
    assert _prefs(world["ann_threads"])["pinned_threads"] == ["cht_pin_01", "cht_pin_02"]


@pytest.mark.docker
def test_u06_an_empty_body_is_200_and_answers_what_is_stored(world):
    assert _ok(world["patch_empty"]) == _prefs(world["ann_after_empty"]), world["patch_empty"]


@pytest.mark.docker
def test_u07_a_person_has_at_most_one_preference_row(world):
    rows = world["pref_rows_ann"]
    assert len(rows) == 1, rows
    assert rows[0] == {"theme": "light", "pinned_threads": ["cht_pin_01", "cht_pin_02"]}, rows


@pytest.mark.docker
def test_i01_a_second_session_of_the_same_person_sees_the_same_preferences_and_etag(world):
    assert _prefs(world["ann_second_session"]) == _prefs(world["ann_after_empty"])
    assert world["ann_second_session"]["etag"] == world["ann_after_empty"]["etag"]


# --- the audit entry of a write ------------------------------------------------------------------


@pytest.mark.docker
def test_a01_an_accepted_write_is_audited_as_the_person_in_the_browser_on_themselves(world):
    rows = world["audit_rows"]
    assert len(rows) >= 2, rows  # the two writes that changed the preferences
    assert rows[0] == {
        "principal": "usr_ann", "principal_kind": "person", "channel": "browser",
        "action": "preferences.update", "object": "usr_ann", "project": None,
        "policy_diff": None,
    }, rows[0]  # fmt: skip


@pytest.mark.docker
def test_a02_every_audit_entry_of_the_writes_is_the_persons_own(world):
    assert {row["principal"] for row in world["audit_rows"]} == {"usr_ann"}
    assert {row["object"] for row in world["audit_rows"]} == {"usr_ann"}


@pytest.mark.docker
def test_a03_a_write_whose_audit_entry_fails_leaves_no_preference_and_no_etag_change(audit_fails):
    assert audit_fails["patch_fails"]["status"] != 200, audit_fails["patch_fails"]
    assert _prefs(audit_fails["after"]) == DEFAULTS, audit_fails["after"]
    assert audit_fails["after"]["etag"] == audit_fails["before"]["etag"]


@pytest.mark.docker
def test_a04_a_write_whose_audit_entry_fails_stores_no_preference_row_and_no_audit_row(audit_fails):
    _ok(audit_fails["after"])  # the read after the failed write must work for its rows to mean much
    assert audit_fails["pref_rows"] == [], audit_fails["pref_rows"]
    assert audit_fails["audit_rows"] == [], audit_fails["audit_rows"]


# --- two writes at once --------------------------------------------------------------------------


@pytest.mark.docker
def test_r01_two_writes_at_once_with_one_tag_exactly_one_is_200(world):
    assert sorted(world["race"]) == [200, 412], world["race"]


@pytest.mark.docker
def test_r02_the_winner_is_the_only_write_and_the_only_audit_entry(world):
    assert world["race_audit_delta"] == 1, world["race_audit_delta"]
    winner = [world[f"race_{index}"] for index in (0, 1) if world[f"race_{index}"]["status"] == 200]
    assert len(winner) == 1, winner
    assert _prefs(world["ann_after_race"]) == _ok(winner[0])


@pytest.mark.docker
def test_r03_two_first_writes_of_a_person_with_no_preference_exactly_one_is_200(world):
    assert sorted(world["eve_race"]) == [200, 412], world["eve_race"]


@pytest.mark.docker
def test_r04_the_first_writes_store_at_most_one_preference_row(world):
    assert len(world["eve_pref_rows"]) == 1, world["eve_pref_rows"]  # one landed, so one row


# --- another person ------------------------------------------------------------------------------


@pytest.mark.docker
def test_i02_a_person_without_a_stored_preference_reads_the_defaults_not_anothers(world):
    assert _prefs(world["bob"]) == DEFAULTS
    assert _prefs(world["bob"]) != _prefs(world["ann_after"])


@pytest.mark.docker
def test_i03_another_persons_write_changes_only_that_persons_preferences(world):
    assert _ok(world["bob_patch"])["theme"] == "light", world["bob_patch"]
    assert _prefs(world["bob_after"]) == {"theme": "light", "pinned_threads": []}
    assert _prefs(world["ann_after_bob"]) == _prefs(world["ann_threads"])


@pytest.mark.docker
def test_i04_another_persons_write_with_this_persons_tag_is_412(world):
    _problem(world["bob_with_ann_tag"], 412, "stale_if_match")


# --- the contract's own files --------------------------------------------------------------------


def test_c01_both_operations_are_off_the_pending_list():
    by_plane = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    pending = {operation for operations in by_plane.values() for operation in operations}
    assert "identity_getMe" not in pending
    assert "identity_updatePreferences" not in pending


def test_c02_the_three_pat_operations_are_off_the_pending_list():
    by_plane = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    pending = {operation for operations in by_plane.values() for operation in operations}
    assert not {"identity_listPats", "identity_createPat", "identity_revokePat"} & pending


def test_c03_the_emitted_control_plane_carries_both_routes():
    paths = emitted("control-plane")["paths"]
    assert paths.get("/api/v1/me", {}).get("get", {}).get("operationId") == "identity_getMe"
    assert (
        paths.get("/api/v1/me/preferences", {}).get("patch", {}).get("operationId")
        == "identity_updatePreferences"
    )
