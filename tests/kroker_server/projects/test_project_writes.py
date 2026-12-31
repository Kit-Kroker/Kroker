"""027 T412 part 2 (CR-P3-08): createProject and updateProject, the happy path. The contract is
.workspace/tmp/be4/t412c/contract.md (items 1-3 here) and api/control-plane/paths/projects.yaml.

The rows run in a child interpreter (project_writes_probes.project_writes_world) against a migrated
control store, through Django's test client: cookies, CSRF tokens, Idempotency-Key, If-Match and
the ETag header are the real ones. Every row is docker-marked: the store is a real Postgres.

Assumptions this file makes where the contract is silent, each pinned where it is used: a replayed
create answers 201 with the stored project (as the token replay does); an audit row's object is the
project's id; a settings change's audit row carries policy_diff with "before" and "after"; a
successful update is audited once; a refused or replayed write is not (test_projects'
convention).
"""

from __future__ import annotations

import json

import pytest
from projects_kit import child, connect, control_database

BILLING = "prj_billing_01"
OWEN, ANN = "usr_owen", "usr_ann"
DEFAULT_SETTINGS = {
    "escalation_timeout_minutes": 30,
    "budget_increment_usd": 10,
    "swarm_idle_limit_days": 14,
    "gate_deadline_days": 7,
}
NEW_SETTINGS = {
    "escalation_timeout_minutes": 45,
    "budget_increment_usd": 25,
    "swarm_idle_limit_days": 21,
    "gate_deadline_days": 10,
}
PROBLEM = "application/problem+json"

pytestmark = pytest.mark.docker


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        result = child(
            "project_writes_world",
            {"KROKER_CONTROL_DSN": info["dsn"]},
            module="project_writes_probes",
        )
    assert "crash" not in result, result["crash"]
    return result


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view.get("text") else {}


def _ok(view: dict) -> dict:
    assert view["status"] == 200, view
    return _body(view)


def _created(view: dict) -> dict:
    assert view["status"] == 201, view
    return _body(view)


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    assert _body(view).get("code") == code, view


def _gamma_rows(world: dict, rows: list[dict]) -> list[dict]:
    return [row for row in rows if row.get("object") == world["gamma_id"]]


# --- item 2: createProject -----------------------------------------------------------------------


def test_a01_the_create_is_201_with_a_prj_id_the_given_fields_and_the_default_settings(world):
    body = _created(world["create"])
    assert body["id"].startswith("prj_"), body
    assert (body["name"], body["goal"], body["description"], body["colour"]) == (
        "Gamma",
        "Ship gamma",
        "A new project",
        "#123456",
    ), body
    assert body["settings"] == DEFAULT_SETTINGS, body["settings"]


def test_a02_the_creator_is_the_projects_owner(world):
    members = _ok(world["gamma_members"])["items"]
    owners = [row for row in members if row["person"]["id"] == OWEN]
    assert [row["role"] for row in owners] == ["owner"], members


def test_a03_the_created_project_reads_back_with_its_etag(world):
    body = _ok(world["gamma_get"])
    assert body["name"] == "Gamma" and body["id"] == world["gamma_id"], body
    assert world["gamma_get"]["etag"], world["gamma_get"]


def test_a04_settings_given_at_create_are_stored_and_served(world):
    assert _created(world["create_settings"])["settings"] == NEW_SETTINGS
    assert _ok(world["epsilon_get"])["settings"] == NEW_SETTINGS


def test_a05_settings_left_out_at_create_read_as_the_defaults_and_nulls_stay_null(world):
    body = _ok(world["delta_get"])
    assert body["settings"] == DEFAULT_SETTINGS, body["settings"]
    assert body["goal"] is None and body["colour"] is None, body


def test_a06_the_same_key_and_body_replays_the_same_project_and_stores_one(world):
    replay = _created(world["create_replay"])
    assert replay["id"] == world["gamma_id"], replay
    assert world["gamma_rows"] == 1, world["gamma_rows"]


def test_a07_the_same_key_with_another_body_is_409_idempotency_mismatch(world):
    _problem(world["create_other_body"], 409, "idempotency_mismatch")


def test_a08_the_create_is_audited_once_by_the_owner_on_the_project(world):
    rows = _gamma_rows(world, world["audit_create"])
    assert len(rows) == 1, world["audit_create"]
    assert rows[0]["principal"] == OWEN, rows[0]
    assert rows[0]["channel"] == "browser", rows[0]


# --- item 3: updateProject -----------------------------------------------------------------------


def test_b01_a_patch_with_the_current_etag_replaces_the_name_and_keeps_the_other_fields(world):
    body = _ok(world["patch_name"])
    assert body["name"] == "Gamma 2", body
    assert (body["goal"], body["description"], body["colour"]) == (
        "Ship gamma",
        "A new project",
        "#123456",
    ), body


def test_b02_the_patch_answers_with_a_new_etag_and_the_next_read_serves_it(world):
    new = world["patch_name"]["etag"]
    assert new, world["patch_name"]
    assert new != world["gamma_get"]["etag"], "the write kept the old tag"
    assert world["gamma_after_name"]["etag"] == new, world["gamma_after_name"]


def test_b03_null_clears_goal_and_colour_and_keeps_the_description(world):
    body = _ok(world["patch_clear"])
    assert body["goal"] is None and body["colour"] is None, body
    assert body["description"] == "A new project", body
    assert body["name"] == "Gamma 2", body


def test_b04_a_settings_object_replaces_the_whole_object_in_the_answer_and_on_the_next_read(world):
    assert _ok(world["patch_settings"])["settings"] == NEW_SETTINGS
    assert _ok(world["gamma_after_settings"])["settings"] == NEW_SETTINGS


def test_b05_the_project_list_serves_the_stored_settings_of_each_project(world):
    rows = {row["id"]: row for row in _ok(world["owen_projects_after"])["items"]}
    assert rows[world["gamma_id"]]["settings"] == NEW_SETTINGS, rows[world["gamma_id"]]
    assert rows[BILLING]["settings"] == DEFAULT_SETTINGS, rows[BILLING]


def test_b06_a_tech_lead_of_the_project_may_update_it(world):
    body = _ok(world["ann_patch_billing"])
    assert body["description"] == "Ann wrote this", body
    billing = [row for row in world["audit_update"] if row.get("object") == BILLING]
    assert [row["principal"] for row in billing] == [ANN], world["audit_update"]


def test_b07_each_successful_update_is_audited_once_and_a_settings_change_carries_its_diff(world):
    rows = _gamma_rows(world, world["audit_update"])
    assert [row["principal"] for row in rows] == [OWEN, OWEN, OWEN], rows
    assert {row["channel"] for row in rows} == {"browser"}, rows
    settings_change = rows[2]
    assert settings_change["policy_diff"], rows
    assert "before" in settings_change["policy_diff"], settings_change
    assert "after" in settings_change["policy_diff"], settings_change


# --- item 1: the migrated store ---------------------------------------------------------------


def test_m01_the_migrated_project_table_has_settings_after_colour_as_jsonb_not_null_default_empty():
    with control_database() as info, connect(info) as conn:
        rows = conn.execute(
            "SELECT column_name, data_type, is_nullable, column_default "
            "FROM information_schema.columns WHERE table_name = 'project' "
            "ORDER BY ordinal_position"
        ).fetchall()
    columns = [row[0] for row in rows]
    assert "settings" in columns, columns
    assert columns.index("colour") < columns.index("settings"), columns
    shape = {row[0]: row for row in rows}["settings"]
    assert shape[1] == "jsonb" and shape[2] == "NO", shape
    assert shape[3] is not None and "'{}'" in shape[3], shape
