"""027 T412 part 2 chaos: adversarial rows for createProject and updateProject (CR-P3-08).

The contract is .workspace/tmp/be4/t412c/contract.md and api/control-plane/paths/projects.yaml.

The rows run in a child interpreter (project_writes_chaos_probes) against a migrated control store,
through Django's test client, with real CSRF and bearer semantics. The race rows run their calls on
threads released together, each on its own database connection. Every row that compares two answers
asserts its precondition first (the write route answered as the row needs), so a route that is not
built fails the row with the reason rather than passing on a 405 or a 404 from the framework.

Assumptions, pinned where they are used: a request without an Idempotency-Key is 400 or 422 and
stores nothing; an unknown top-level field is 400 or 422; a settings object with an unknown key is
refused or stored without that key (never stored with it); a partial settings object is either
completed with the defaults and every key present, or refused and nothing changed. A refused write
leaves the stored row as it was.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from projects_kit import child, control_database

pytestmark = pytest.mark.docker  # every row needs the control store

PROBES = "project_writes_chaos_probes"
PROBLEM = "application/problem+json"
DEFAULTS = {
    "escalation_timeout_minutes": 30,
    "budget_increment_usd": 10,
    "swarm_idle_limit_days": 14,
    "gate_deadline_days": 7,
}
REFUSED_SETTINGS = ["gate6", "esc0", "budget0", "swarm0", "str", "flt", "bool", "nullset"]
NUL_CREATES = ["nul_name", "nul_goal", "nul_description", "nul_colour", "nul_settings_key"]
BILLING = "prj_billing_01"
COMPANY_CREATE_REFUSED = {"ann": "usr_ann", "bob": "usr_bob", "cara": "usr_cara", "dan": "usr_dan"}


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        env = {"KROKER_CONTROL_DSN": info["dsn"], "KROKER_COMPANY_ID": "company"}
        result = child("chaos_world", env, module=PROBES)
    assert "crash" not in result, result.get("crash")
    return result


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view.get("text", "")[:1] == "{" else {}


def _need(view: dict, status: int, what: str) -> None:
    """The precondition of a row: the write answered as the row needs it to answer."""
    assert isinstance(view, dict) and view.get("status") == status, (
        f"the precondition did not hold ({what}): {view.get('status')}"
        f" {str(view.get('text', view.get('raised', '')))[:160]}"
    )


def _problem(view: dict, status: int, code: str) -> None:
    assert view.get("status") == status, (view.get("status"), str(view.get("text"))[:200])
    assert view.get("content_type", "").startswith(PROBLEM), view.get("content_type")
    assert _body(view).get("code") == code, view.get("text", "")[:200]


def _refused(view: dict, status: int, codes: tuple[str, ...]) -> None:
    """A refusal by the contract: a problem with one of the named codes at that status."""
    assert view.get("status") == status, (view.get("status"), str(view.get("text"))[:200])
    assert view.get("content_type", "").startswith(PROBLEM), view.get("content_type")
    assert _body(view).get("code") in codes, view.get("text", "")[:200]


def _rows(world: dict, name: str) -> list[Any]:
    """An oracle read the probe made by raw SQL; one that raised fails the row with its reason."""
    value = world[name]
    assert isinstance(value, list), f"the oracle read {name} did not run: {value}"
    return value


def _stored(world: dict, name: str) -> list[Any] | None:
    """The projects_all row of a project by name (id, name, goal, description, colour, settings)."""
    for row in _rows(world, "projects_all"):
        if row[1] == name:
            return row
    return None


def _stored_settings(world: dict, pid: str) -> dict | None:
    """The settings the database holds for a project: the column, not the read-side default."""
    rows = _rows(world, "settings_all")
    for row in rows:
        if row[0] == pid:
            return json.loads(row[1])
    return None


def _settings(view: dict) -> dict:
    return _body(view).get("settings", {})


# --- authorization: who may create a project -----------------------------------------------------


def test_a01_the_company_owner_creates_a_project(world):
    _need(world["create_owen"], 201, "the company Owner's create")
    body = _body(world["create_owen"])
    assert body["name"] == "Atlas" and body["goal"] == "Ship it" and body["colour"] == "#123456"
    assert body["id"].startswith("prj_"), body["id"]


def test_a02_the_creator_is_the_new_projects_owner(world):
    _need(world["create_owen"], 201, "the company Owner's create")
    assert world["membership_owen_atlas"] == [["owner"]], world["membership_owen_atlas"]


def test_a03_the_create_is_audited_once_as_project_create(world):
    _need(world["create_owen"], 201, "the company Owner's create")
    rows = _rows(world, "audit_atlas_create")
    assert len(rows) == 1, rows
    action, channel, principal, _object, _diff = rows[0]
    assert (action, channel, principal) == ("project.create", "browser", "usr_owen"), rows[0]


@pytest.mark.parametrize("who", sorted(COMPANY_CREATE_REFUSED))
def test_a04_a_person_without_the_company_row_may_not_create(world, who):
    _refused(world[f"create_{who}"], 403, ("scope_missing",))


def test_a05_a_project_owner_token_is_refused_the_create(world):
    _problem(world["create_tok_ann"], 403, "scope_missing")


def test_a06_the_company_owners_token_is_refused_the_create(world):
    """The token holds no company-wide row, so the Owner's token cannot create either."""
    _problem(world["create_tok_owen"], 403, "scope_missing")


def test_a07_a_create_without_an_idempotency_key_is_refused_and_stores_nothing(world):
    view = world["create_no_key"]
    assert view.get("status") in (400, 422), view
    assert _stored(world, "NoKey") is None, "a keyless create stored a project"


# --- idempotency ---------------------------------------------------------------------------------


def test_b01_the_same_key_and_body_replays_the_same_project(world):
    first, again = world["create_owen"], world["create_owen_replay"]
    _need(first, 201, "the first create")
    _need(again, 201, "the replayed create")
    assert _body(first)["id"] == _body(again)["id"], "a replay made another project"


def test_b02_the_same_key_with_another_body_is_409(world):
    _problem(world["create_owen_other_body"], 409, "idempotency_mismatch")
    assert _stored(world, "Atlas Other") is None, "the other body was stored"


def test_b03_concurrent_creates_with_one_key_and_body_make_one_project(world):
    statuses = [view.get("status") for view in world["race_create"]]
    assert statuses == [201, 201, 201, 201], statuses
    assert len(_rows(world, "race_create_ids")) == 1, world["race_create_ids"]
    assert world["race_one_count"] == 1, f"{world['race_one_count']} RaceOne projects stored"
    assert _rows(world, "race_create_audit") == [1], world["race_create_audit"]


def test_b04_concurrent_creates_with_one_key_and_other_bodies_store_one_project(world):
    statuses = sorted(view.get("status") for view in world["race_mismatch"])
    assert statuses.count(201) == 1 and statuses.count(409) == 2, statuses
    assert world["race_mm_count"] == 1, f"{world['race_mm_count']} projects stored for one key"


# --- bounds: name ---------------------------------------------------------------------------------


@pytest.mark.parametrize("label", ["create_name_empty", "create_name_blank", "create_name_201"])
def test_c01_a_name_outside_1_to_200_characters_is_422(world, label):
    _problem(world[label], 422, "validation_failed")


def test_c02_a_name_of_200_characters_is_accepted(world):
    _need(world["create_name_200"], 201, "a 200-character name")
    assert len(_body(world["create_name_200"])["name"]) == 200


# --- bounds: settings ----------------------------------------------------------------------------


def test_d01_an_absent_settings_key_reads_the_four_defaults(world):
    _need(world["create_default"], 201, "a create without settings")
    _need(world["get_basic"], 200, "the created project reads back")
    assert _settings(world["get_basic"]) == DEFAULTS, _settings(world["get_basic"])


def test_d02_a_settings_object_at_the_minimums_is_accepted_and_read_back(world):
    _need(world["create_gate7"], 201, "the minimum gate deadline of 7 days")
    _need(world["get_gate7"], 200, "the created project reads back")
    assert _settings(world["get_gate7"]) == {
        "escalation_timeout_minutes": 1, "budget_increment_usd": 1,
        "swarm_idle_limit_days": 1, "gate_deadline_days": 7,
    }, _settings(world["get_gate7"])  # fmt: skip


@pytest.mark.parametrize("label", REFUSED_SETTINGS)
def test_d03_a_settings_value_below_its_bound_or_of_the_wrong_type_is_422(world, label):
    _problem(world[f"create_{label}"], 422, "validation_failed")


def test_d04_an_unknown_key_in_settings_is_refused_or_not_stored(world):
    view = world["create_rogue"]
    if view.get("status") == 201:
        row = _stored(world, "Rogue")
        assert row is not None, "the 201 stored no project"
        stored = _stored_settings(world, row[0])
        assert stored is not None and "rogue" not in stored, f"an unknown key was stored: {stored}"
    else:
        assert view.get("status") in (400, 422), view


def test_d05_an_unknown_top_level_field_is_refused_and_nothing_is_stored(world):
    view = world["create_top_unknown"]
    assert view.get("status") in (400, 422), view
    assert _stored(world, "Mass") is None
    assert all(row[0] != "prj_mass_01" for row in _rows(world, "projects_all")), "the id was taken"


# --- NUL -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("label", NUL_CREATES)
def test_e01_a_nul_in_a_created_value_is_422(world, label):
    _problem(world[f"create_{label}"], 422, "validation_failed")


def test_e02_a_nul_escaped_as_json_unicode_is_422(world):
    _problem(world["create_nul_raw"], 422, "validation_failed")


def test_e03_no_stored_project_holds_a_nul(world):
    for label in NUL_CREATES:  # the writes reached the route, so a stored NUL would be a finding
        view = world[f"create_{label}"]
        assert view.get("status") not in (None, 405), (
            f"create_{label} did not reach the route: {view}"
        )
    for row in _rows(world, "projects_all"):
        for value in row[1:]:
            assert "\x00" not in str(value), f"a NUL is stored in {row[0]}: {value!r}"


# --- ETag and If-Match ---------------------------------------------------------------------------


def test_f01_a_patch_without_if_match_is_412(world):
    _problem(world["patch_no_tag_olga"], 412, "stale_if_match")


def test_f02_a_forged_tag_is_412(world):
    _problem(world["patch_forged_olga"], 412, "stale_if_match")


def test_f03_another_projects_tag_is_412(world):
    _problem(world["patch_other_tag_olga"], 412, "stale_if_match")


def test_f04_a_fresh_tag_is_accepted_and_the_answer_carries_a_new_etag(world):
    _need(world["olga_read_1"], 200, "Olga reads Billing")
    _need(world["patch_ok_olga"], 200, "the fresh-tag PATCH")
    assert world["patch_ok_olga"]["etag"], "the 200 carries no ETag"
    assert world["patch_ok_olga"]["etag"] != world["olga_read_1"]["etag"], "the tag did not change"


def test_f05_the_old_tag_is_stale_after_a_write(world):
    _problem(world["patch_old_tag_olga"], 412, "stale_if_match")
    assert _body(world["after_ok_read"])["name"] == "Billing v2", "a stale write landed"


def test_f06_concurrent_patches_with_one_tag_land_exactly_one_write(world):
    statuses = sorted(view.get("status") for view in world["race_patch"])
    assert statuses == [200, 412, 412, 412, 412], statuses
    winner = [v for v in world["race_patch"] if v.get("status") == 200]
    _need(winner[0] if winner else {"status": None}, 200, "one racer wins")
    assert world["race_patch_audit_delta"] == 1, world["race_patch_audit_delta"]
    stored = _rows(world, "race_patch_stored")
    assert stored[0][0] == _body(winner[0])["name"], stored


# --- PATCH semantics -----------------------------------------------------------------------------


def test_g01_null_clears_goal_description_and_colour_and_the_rest_stays(world):
    _need(world["after_ok_read"], 200, "the read after the PATCH")
    body = _body(world["after_ok_read"])
    assert body["goal"] is None and body["description"] is None and body["colour"] is None, body
    assert body["name"] == "Billing v2", body["name"]


def test_g02_a_nul_in_a_patched_name_is_422_and_changes_nothing(world):
    _problem(world["patch_nul_name_olga"], 422, "validation_failed")
    assert _body(world["after_refusals_read"])["name"] == "Billing v2"


def test_g03_an_empty_patched_name_is_422(world):
    _problem(world["patch_empty_name_olga"], 422, "validation_failed")


def test_g04_refused_patches_leave_the_stored_settings_as_they_were(world):
    _need(world["after_refusals_read"], 200, "the read after the refused PATCHes")
    stored = _stored_settings(world, BILLING)
    assert stored == DEFAULTS, f"the stored settings moved under a refused PATCH: {stored}"


def test_g05_a_settings_bound_violation_on_patch_is_422(world):
    _problem(world["patch_gate6_olga"], 422, "validation_failed")


def test_g06_null_settings_on_patch_is_422(world):
    _problem(world["patch_null_settings_olga"], 422, "validation_failed")


def test_g07_an_unknown_top_level_field_on_patch_is_refused(world):
    view = world["patch_unknown_top_olga"]
    assert view.get("status") in (400, 422), view


def test_g08_the_whole_settings_object_is_stored_and_read_back(world):
    _need(world["patch_settings_full_olga"], 200, "the full settings PATCH")
    expected = {"escalation_timeout_minutes": 45, "budget_increment_usd": 20,
                "swarm_idle_limit_days": 21, "gate_deadline_days": 9}  # fmt: skip
    assert world["stored_after_full"] == expected, world["stored_after_full"]
    assert _settings(world["after_full_read"]) == {
        "escalation_timeout_minutes": 45, "budget_increment_usd": 20,
        "swarm_idle_limit_days": 21, "gate_deadline_days": 9,
    }, _settings(world["after_full_read"])  # fmt: skip


def test_g09_a_partial_settings_object_leaves_every_key_present_or_changes_nothing(world):
    view = world["patch_settings_partial_olga"]
    if view.get("status") == 200:
        settings = _settings(world["after_partial_read"])
        assert set(settings) == set(DEFAULTS), f"keys missing after a partial patch: {settings}"
        assert settings["gate_deadline_days"] == 12, settings
        assert all(isinstance(value, int) and value >= 1 for value in settings.values()), settings
    else:
        assert view.get("status") == 422, view
        assert _settings(world["after_partial_read"]) == _settings(world["after_full_read"])


def test_g10_an_unknown_key_inside_patched_settings_is_refused_or_not_stored(world):
    view = world["patch_settings_unknown_olga"]
    if view.get("status") == 200:
        assert "rogue" not in _settings(world["after_unknown_read"]), _settings(
            world["after_unknown_read"])  # fmt: skip
    else:
        assert view.get("status") in (400, 422), view


# --- roles and projects --------------------------------------------------------------------------


def test_h01_the_tech_lead_of_billing_may_update_it(world):
    _need(world["patch_ann_billing"], 200, "the tech_lead's PATCH")


def test_h02_a_developer_of_billing_may_not_update_it(world):
    _problem(world["patch_bob_billing"], 403, "scope_missing")


def test_h03_a_viewer_of_another_project_is_a_non_member_of_billing(world):
    _problem(world["patch_cara_billing"], 404, "not_found")


def test_h04_a_person_with_no_membership_is_a_non_member(world):
    _problem(world["patch_dan_billing"], 404, "not_found")


def test_h05_the_company_owner_without_a_project_row_is_refused_not_hidden(world):
    """The company Owner reads every project (visible() with the Owner's read), so a PATCH without
    the project.update role is the scope_missing refusal, not a 404."""
    _need(world["owen_get_billing"], 200, "the company Owner reads Billing")
    _problem(world["patch_owen_billing"], 403, "scope_missing")


def test_h06_a_developer_of_search_may_not_update_it(world):
    _problem(world["patch_ann_search"], 403, "scope_missing")


def test_h07_the_owner_of_billing_is_a_non_member_of_search(world):
    _problem(world["patch_olga_search"], 404, "not_found")


def test_h08_a_token_in_scope_and_a_member_may_update_its_project(world):
    _need(world["patch_tok_ann_billing"], 200, "the token's in-scope PATCH")


def test_h09_a_token_may_not_reach_a_project_outside_its_scope(world):
    _problem(world["patch_tok_ann_search_scope"], 404, "not_found")


def test_h10_a_token_is_held_to_its_members_role_on_an_in_scope_project(world):
    _problem(world["patch_tok_ann_search_own"], 403, "scope_missing")


def test_h11_the_company_owners_token_holds_no_company_row_on_a_project(world):
    _problem(world["patch_tok_owen_billing"], 404, "not_found")


def test_h12_no_refused_patch_changes_billing(world):
    """The last accepted role write (the token's colour) is the colour stored; every refused one
    left it alone."""
    stored = _rows(world, "billing_after_roles")
    assert stored and stored[0][3] == "#333333", stored


# --- audit ---------------------------------------------------------------------------------------


def test_i01_a_settings_change_is_audited_with_a_policy_diff(world):
    rows = [row for row in _rows(world, "audit_billing_update") if row[4] is not None]
    assert rows, f"no project.update row carries a policy_diff: {world['audit_billing_update']}"


def test_i02_a_token_write_is_audited_on_channel_token(world):
    """The rows the token's own PATCH added (Ann also writes by cookie: only new rows count)."""
    rows = _rows(world, "audit_token_write")
    assert len(rows) == 1, f"the token PATCH added {len(rows)} project.update rows: {rows}"
    action, channel, principal, _object, _diff = rows[0]
    assert (action, channel, principal) == ("project.update", "token", "usr_ann"), rows[0]


# --- no 5xx anywhere -----------------------------------------------------------------------------


def test_z01_no_step_answered_a_server_error(world):
    bad = []
    for name, value in world.items():
        views = value if isinstance(value, list) else [value]
        for view in views:
            if isinstance(view, dict) and isinstance(view.get("status"), int):
                if view["status"] >= 500:
                    bad.append((name, view["status"]))
    assert bad == [], f"server errors: {bad}"
