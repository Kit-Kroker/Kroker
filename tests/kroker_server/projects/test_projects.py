"""027 T412: the company, the people, the projects' members and invite acceptance at sign-in. Real
Postgres and real HTTP (Django's test client) in child interpreters; projects_probes.py holds what
runs there. The acceptance rows complete a real OIDC sign-in through the stub, which runs in this
process. Rows: c (GET and PATCH /company), g (GET /projects and GET /projects/{p}), p (GET
/people), m (member lists), i (invites), r (removals), a (acceptance at sign-in), k (the
contract). Create and update of projects are in test_project_writes.py (CR-P3-08);
changeMemberRole is in test_member_roles.py (CR-P3-09)."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from projects_kit import Stub, child, control_database, oidc_env

REPO = Path(__file__).resolve().parents[3]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
sys.path.insert(0, str(REPO / "tests" / "conformance"))  # emit_kit lives with the conformance tests
from emit_kit import emitted  # noqa: E402 - the path above is the conformance kit's own

CLIENT = "kroker-test-console"
PROBLEM = "application/problem+json"
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
PEOPLE = {"usr_owen", "usr_ann", "usr_bob", "usr_cara", "usr_dan", "usr_olga"}
BILLING_ROWS = {"mbr_ann_b", "mbr_bob_b", "mbr_olga_b"}
BUILDABLE = {
    "projects_getCompany": "get",
    "projects_updateCompany": "patch",
    "projects_listPeople": "get",
    "projects_listMembers": "get",
    "projects_inviteMember": "post",
    "projects_removeMember": "delete",
    "projects_getProject": "get",
    "projects_listProjects": "get",
    "projects_createProject": "post",
    "projects_updateProject": "patch",
    "projects_changeMemberRole": "patch",
}


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view["text"] else {}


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


def _pages(views: list[dict]) -> list[dict]:
    """Every item of every page; each page must have answered 200."""
    items: list[dict] = []
    for view in views:
        items += _ok(view)["items"]
    assert len(views) > 1, "the walk must cross a page boundary to prove the cursor"
    return items


def _pairs(person: dict) -> set[tuple[str, str]]:
    return {(entry["project"]["id"], entry["role"]) for entry in person["projects"]}


def _days_until(stamp: str) -> float:
    moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return (moment - datetime.now(UTC)).total_seconds() / 86400


@pytest.fixture(scope="module")
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


@pytest.fixture(scope="module")
def world(stub):
    with control_database() as info:
        result = child("projects_world", oidc_env(stub, dsn=info["dsn"]))
    assert "crash" not in result, result
    return result


def _accept(stub, spec: dict, claims: dict | None = None) -> dict:
    """One sign-in against a fresh store seeded with `spec`; the claims the stub returns."""
    stub.subject, stub.email = spec["subject"], spec["email"]
    stub.claim_overrides = {"email_verified": True} if claims is None else claims
    with control_database() as info:
        env = {**oidc_env(stub, dsn=info["dsn"]), "T412_SCENARIO": json.dumps(spec)}
        return child("accept_scenario", env)


def _spec(name: str, invites: list[dict], **extra) -> dict:
    return {
        "name": name,
        "subject": f"sub-{name}",
        "email": "new.dev@example.test",
        "projects": [BILLING, SEARCH],
        "invites": invites,
        **extra,
    }


def _invite(invite_id: str, role: str, days: int, *, email="new.dev@example.test", **extra):
    return {
        "id": invite_id,
        "project": BILLING,
        "role": role,
        "email": email,
        "days": days,
        **extra,
    }


# --- company: GET and PATCH /company


@pytest.mark.docker
def test_c01_the_company_read_needs_a_session(world):
    _problem(world["anon_company"], 401, "unauthenticated")


@pytest.mark.docker
def test_c02_a_signed_in_person_with_no_membership_is_403_scope_missing(world):
    _problem(world["dan_company"], 403, "scope_missing")


@pytest.mark.docker
def test_c03_the_company_read_is_200_with_its_fields_and_an_etag(world):
    view = world["owen_company"]
    body = _ok(view)
    assert set(body) == {"id", "name", "licence_ref"}, body
    assert body["name"] == "Kroker Install"
    assert body["licence_ref"] is None
    assert view["etag"], view


@pytest.mark.docker
def test_c04_a_project_member_may_read_the_company(world):
    assert _ok(world["bob_company"])["name"] == "Kroker Install"


@pytest.mark.docker
def test_c05_a_company_write_without_the_csrf_token_is_403_csrf_rejected(world):
    _problem(world["company_csrf"], 403, "csrf_rejected")


@pytest.mark.docker
def test_c06_a_company_write_without_if_match_is_412_and_writes_nothing(world):
    _problem(world["company_no_tag"], 412, "stale_if_match")


@pytest.mark.docker
def test_c07_a_company_write_with_a_stale_tag_is_412(world):
    _problem(world["company_stale"], 412, "stale_if_match")


@pytest.mark.docker
def test_c08_only_the_company_owner_writes_the_company_and_others_get_403_scope_missing(world):
    for name in ("company_by_bob", "company_by_olga", "company_by_dan"):
        _problem(world[name], 403, "scope_missing")


@pytest.mark.docker
def test_c09_an_empty_company_name_is_422_validation_failed(world):
    _problem(world["company_empty_name"], 422, "validation_failed")


@pytest.mark.docker
def test_c10_the_company_write_is_200_with_the_new_name_and_a_new_etag(world):
    body = _ok(world["company_ok"])
    assert body["name"] == "Kroker Labs"
    assert world["company_ok"]["etag"] not in (None, world["owen_company"]["etag"])


@pytest.mark.docker
def test_c11_a_licence_only_write_keeps_the_name(world):
    body = _ok(world["company_licence"])
    assert body["name"] == "Kroker Labs"
    assert body["licence_ref"] == "LIC-42"


@pytest.mark.docker
def test_c12_the_tag_a_write_replaced_is_412_afterwards(world):
    _problem(world["company_old_tag"], 412, "stale_if_match")


@pytest.mark.docker
def test_c13_the_refused_company_writes_left_nothing_behind(world):
    body = _ok(world["company_after"])
    assert (body["name"], body["licence_ref"]) == ("Kroker Labs", "LIC-42"), body


@pytest.mark.docker
def test_c14_each_company_write_is_audited_once_by_its_owner_and_refusals_are_not(world):
    rows = world["audit_company"]
    assert [row["principal"] for row in rows] == ["usr_owen", "usr_owen"], rows
    assert {row["channel"] for row in rows} == {"browser"}, rows


# --- projects: GET /projects and GET /projects/{p} ------------------------------------------------

DEFAULT_SETTINGS = {
    "escalation_timeout_minutes": 30,
    "budget_increment_usd": 10,
    "swarm_idle_limit_days": 14,
    "gate_deadline_days": 7,
}
PROJECT_FIELDS = {"id", "name", "goal", "description", "colour", "settings"}


@pytest.mark.docker
def test_g01_the_project_list_needs_a_session(world):
    _problem(world["anon_projects"], 401, "unauthenticated")


@pytest.mark.docker
def test_g02_a_signed_in_person_with_no_membership_is_403_scope_missing(world):
    _problem(world["dan_projects"], 403, "scope_missing")


@pytest.mark.docker
def test_g03_the_company_owner_lists_every_project_of_the_company(world):
    assert {row["id"] for row in _ok(world["owen_projects"])["items"]} == {BILLING, SEARCH, PLAIN}


@pytest.mark.docker
def test_g04_a_person_lists_only_the_projects_they_are_a_member_of(world):
    assert {row["id"] for row in _ok(world["ann_projects"])["items"]} == {BILLING, SEARCH}
    assert {row["id"] for row in _ok(world["cara_projects"])["items"]} == {SEARCH}


@pytest.mark.docker
def test_g05_the_project_list_walks_every_project_once_across_pages(world):
    ids = [row["id"] for row in _pages(world["projects_pages"])]
    assert sorted(ids) == sorted([BILLING, SEARCH, PLAIN]), ids


@pytest.mark.docker
def test_g06_each_listed_project_has_the_project_fields_and_the_default_settings(world):
    items = {row["id"]: row for row in _ok(world["owen_projects"])["items"]}
    assert set(items[BILLING]) == PROJECT_FIELDS, items[BILLING]
    assert items[BILLING]["settings"] == DEFAULT_SETTINGS, items[BILLING]["settings"]


@pytest.mark.docker
def test_g07_a_project_read_needs_a_session(world):
    _problem(world["anon_project"], 401, "unauthenticated")


@pytest.mark.docker
def test_g08_a_member_reads_the_project_with_its_fields_and_the_default_settings(world):
    body = _ok(world["ann_project"])
    assert set(body) == PROJECT_FIELDS, body
    assert body["id"] == BILLING
    assert body["name"] == "Billing"
    assert body["colour"] == "#4f7cff"
    assert body["description"] == "Invoices, dunning and the billing gateway"
    assert body["goal"] is None
    assert body["settings"] == DEFAULT_SETTINGS, body["settings"]


@pytest.mark.docker
def test_g09_the_company_owner_reads_a_project_they_are_not_a_member_of(world):
    assert _ok(world["owen_project_search"])["id"] == SEARCH


@pytest.mark.docker
def test_g10_a_stranger_to_the_project_gets_404_not_found(world):
    _problem(world["cara_project_billing"], 404, "not_found")
    _problem(world["dan_project_billing"], 404, "not_found")


@pytest.mark.docker
def test_g11_an_unknown_project_is_404_not_found(world):
    _problem(world["owen_project_nope"], 404, "not_found")


@pytest.mark.docker
def test_g12_a_project_without_a_colour_serves_colour_null(world):
    assert _ok(world["owen_project_plain"])["colour"] is None


@pytest.mark.docker
def test_g13_the_project_read_carries_an_etag_that_stays_the_same_across_reads(world):
    first = _ok(world["ann_project"])
    assert world["ann_project"]["etag"], world["ann_project"]
    assert world["ann_project_again"]["etag"] == world["ann_project"]["etag"]
    assert first["id"] == BILLING


# --- people: GET /people


@pytest.mark.docker
def test_p01_a_signed_in_person_with_no_membership_is_403_scope_missing(world):
    _problem(world["people_dan"], 403, "scope_missing")


@pytest.mark.docker
def test_p02_the_company_owner_sees_every_person_with_all_their_projects(world):
    people = {person["id"]: person for person in _ok(world["people_owen"])["items"]}
    assert set(people) == PEOPLE
    assert _pairs(people["usr_ann"]) == {(BILLING, "tech_lead"), (SEARCH, "developer")}
    assert people["usr_dan"]["projects"] == []


@pytest.mark.docker
def test_p03_a_member_sees_only_people_who_share_a_project_and_only_the_shared_ones(world):
    people = {person["id"]: person for person in _ok(world["people_bob"])["items"]}
    assert set(people) == {"usr_ann", "usr_bob", "usr_olga"}
    assert _pairs(people["usr_ann"]) == {(BILLING, "tech_lead")}


@pytest.mark.docker
def test_p04_the_people_walk_lists_every_person_once_across_pages(world):
    ids = [person["id"] for person in _pages(world["people_pages"])]
    assert sorted(ids) == sorted(PEOPLE), ids


# --- member lists: GET /projects/{p}/members


@pytest.mark.docker
def test_m01_a_member_lists_the_members_of_the_project(world):
    assert {row["id"] for row in _ok(world["members_billing_bob"])["items"]} == BILLING_ROWS


@pytest.mark.docker
def test_m02_the_company_owner_lists_any_project_members_without_the_company_row(world):
    items = _ok(world["members_billing_owen"])["items"] + _ok(world["members_search_owen"])["items"]
    assert {row["id"] for row in items} >= BILLING_ROWS | {"mbr_ann_s", "mbr_cara_s"}
    assert "mbr_owen_co" not in {row["id"] for row in items}


@pytest.mark.docker
def test_m03_a_non_member_and_another_projects_member_get_404_not_found(world):
    _problem(world["members_billing_dan"], 404, "not_found")
    _problem(world["members_billing_cara"], 404, "not_found")


@pytest.mark.docker
def test_m04_an_unknown_project_is_404_not_found(world):
    _problem(world["members_nope"], 404, "not_found")


@pytest.mark.docker
def test_m05_a_member_row_names_its_person_and_role(world):
    rows = {row["id"]: row for row in _ok(world["members_billing_owen"])["items"]}
    ann = rows["mbr_ann_b"]
    assert ann["id"].startswith("mbr_")
    assert ann["role"] == "tech_lead"
    assert ann["person"]["id"] == "usr_ann"
    assert ann["person"]["kind"] == "person"
    assert ann["person"]["display_name"] == "Ann Martin"


@pytest.mark.docker
def test_m06_the_member_walk_lists_each_row_once_across_pages(world):
    ids = [row["id"] for row in _pages(world["members_pages"])]
    assert sorted(ids) == sorted(BILLING_ROWS), ids


# --- invites: POST /projects/{p}/members


@pytest.mark.docker
def test_i01_a_tech_lead_invites_a_role_below_owner_and_gets_201_with_a_14_day_invite(world):
    invite = _created(world["invite_ann"])
    assert invite["id"].startswith("inv_")
    assert invite["project_id"] == BILLING
    assert invite["email"] == "new.dev@example.test"
    assert invite["role"] == "developer"
    assert invite["accepted_at"] is None
    assert 13 < _days_until(invite["expires_at"]) < 15, invite["expires_at"]


@pytest.mark.docker
def test_i02_a_tech_lead_may_not_invite_an_owner_and_nothing_is_stored(world):
    _problem(world["invite_ann_owner"], 403, "scope_missing")
    assert world["refused_invites"]["new.boss@example.test"] == []


@pytest.mark.docker
def test_i03_a_developer_may_not_invite_and_nothing_is_stored(world):
    _problem(world["invite_bob"], 403, "scope_missing")
    assert world["refused_invites"]["new.bob@example.test"] == []


@pytest.mark.docker
def test_i04_a_stranger_to_the_project_gets_404_and_a_non_tech_lead_member_gets_403(world):
    _problem(world["invite_dan"], 404, "not_found")
    _problem(world["invite_ann_search"], 403, "scope_missing")
    assert world["refused_invites"]["new.dan@example.test"] == []
    assert world["refused_invites"]["new.s@example.test"] == []


@pytest.mark.docker
def test_i05_an_email_already_a_member_is_409_already_member_in_any_case(world):
    _problem(world["invite_existing"], 409, "already_member")
    assert world["refused_invites"]["BOB@example.test"] == []


@pytest.mark.docker
def test_i06_an_unknown_role_is_422_validation_failed_and_nothing_is_stored(world):
    _problem(world["invite_bad_role"], 422, "validation_failed")
    assert world["refused_invites"]["new.r@example.test"] == []


@pytest.mark.docker
def test_i07_an_invite_without_the_csrf_token_is_403_and_nothing_is_stored(world):
    _problem(world["invite_csrf"], 403, "csrf_rejected")
    assert world["refused_invites"]["new.c@example.test"] == []


@pytest.mark.docker
def test_i08_the_same_key_and_body_replays_the_same_invite_and_stores_one(world):
    first = _created(world["idem_first"])
    again = _body(world["idem_again"])
    assert world["idem_again"]["status"] in (200, 201), world["idem_again"]
    assert again["id"] == first["id"]
    assert len(world["idem_rows"]) == 1, world["idem_rows"]


@pytest.mark.docker
def test_i09_the_same_key_with_another_body_is_409_idempotency_mismatch(world):
    _problem(world["idem_other"], 409, "idempotency_mismatch")
    assert len(world["idem_rows"]) == 1, world["idem_rows"]


@pytest.mark.docker
def test_i10_the_company_owner_may_invite_an_owner(world):
    assert _created(world["invite_owen_owner"])["role"] == "owner"


@pytest.mark.docker
def test_i11_each_stored_invite_is_audited_once_and_replays_and_refusals_are_not(world):
    rows = world["audit_invite"]
    assert sorted(row["principal"] for row in rows) == ["usr_ann", "usr_owen", "usr_owen"], rows
    assert {row["project"] for row in rows} == {BILLING}, rows


# --- removals: DELETE /projects/{p}/members/{m}


@pytest.mark.docker
def test_r01_a_developer_may_not_remove_anyone(world):
    _problem(world["remove_bob_by_bob"], 403, "scope_missing")


@pytest.mark.docker
def test_r02_a_tech_lead_may_not_remove_an_owner(world):
    _problem(world["remove_owner_by_ann"], 403, "scope_missing")


@pytest.mark.docker
def test_r03_an_unknown_member_is_404_not_found(world):
    _problem(world["remove_unknown"], 404, "not_found")


@pytest.mark.docker
def test_r04_another_projects_member_and_the_company_row_are_404_not_found(world):
    _problem(world["remove_other_project"], 404, "not_found")
    _problem(world["remove_company_row"], 404, "not_found")


@pytest.mark.docker
def test_r05_a_removal_without_the_csrf_token_is_403_csrf_rejected(world):
    _problem(world["remove_csrf"], 403, "csrf_rejected")


@pytest.mark.docker
def test_r06_the_refused_removals_left_every_membership_as_it_was(world):
    for name in ("remove_bob_by_bob", "remove_owner_by_ann", "remove_unknown",
                 "remove_other_project", "remove_company_row", "remove_csrf"):  # fmt: skip
        assert world[name]["content_type"].startswith(PROBLEM), (name, world[name])
    assert any(row["id"] == "mbr_bob_b" for row in world["before_removals"]["usr_bob"])
    assert world["after_refused_removals"] == world["before_removals"]


@pytest.mark.docker
def test_r07_a_tech_lead_removes_a_developer_with_204_and_the_next_request_sees_it(world):
    assert world["remove_bob_by_ann"]["status"] == 204, world["remove_bob_by_ann"]
    _problem(world["bob_members_after"], 404, "not_found")


@pytest.mark.docker
def test_r08_the_company_owner_removes_the_last_owner_with_204(world):
    assert world["remove_last_owner"]["status"] == 204, world["remove_last_owner"]
    assert world["memberships_after"]["usr_olga"] == []


@pytest.mark.docker
def test_r09_each_removal_is_audited_by_the_one_who_made_it(world):
    rows = world["audit_remove"]
    assert [row["principal"] for row in rows] == ["usr_ann", "usr_owen"], rows


# --- acceptance: invites accepted at sign-in


@pytest.mark.docker
def test_a01_a_verified_sign_in_turns_an_invite_into_a_membership_and_a_join(stub):
    spec = _spec("a01", [_invite("inv_a01", "developer", 14)], projects=[BILLING])
    result = _accept(stub, spec)
    assert "crash" not in result, result
    assert result["signed_in"] is True
    assert result["memberships"] == [{"project": BILLING, "role": "developer"}]
    assert result["invites"]["inv_a01"]["accepted"] is True
    assert [join["principal"] for join in result["joins"]] == [result["person_id"]]
    assert result["joins"][0]["project"] == BILLING


@pytest.mark.docker
def test_a02_the_invite_email_matches_case_insensitively(stub):
    spec = _spec("a02", [_invite("inv_a02", "developer", 14, email="NEW.Dev@Example.test")],
                 projects=[BILLING])  # fmt: skip
    result = _accept(stub, spec)
    assert "crash" not in result, result
    assert result["memberships"] == [{"project": BILLING, "role": "developer"}], result
    assert result["invites"]["inv_a02"]["accepted"] is True


@pytest.mark.docker
def test_a03_an_unverified_email_accepts_nothing_and_the_sign_in_still_succeeds(stub):
    spec = _spec("a03", [_invite("inv_a03", "developer", 14)], projects=[BILLING])
    result = _accept(stub, spec, claims={"email_verified": False})
    assert "crash" not in result, result
    assert "inv_a03" in result["invites"], result
    assert result["signed_in"] is True
    assert result["memberships"] == []
    assert result["invites"]["inv_a03"]["accepted"] is False
    assert result["joins"] == []


@pytest.mark.docker
def test_a04_a_missing_email_verified_claim_accepts_nothing(stub):
    spec = _spec("a04", [_invite("inv_a04", "developer", 14)], projects=[BILLING])
    result = _accept(stub, spec, claims={"email_verified": None})
    assert "crash" not in result, result
    assert result["signed_in"] is True
    assert "inv_a04" in result["invites"]
    assert result["memberships"] == []
    assert result["invites"]["inv_a04"]["accepted"] is False


@pytest.mark.docker
def test_a05_an_expired_invite_is_not_accepted(stub):
    spec = _spec("a05", [_invite("inv_a05", "developer", -1)], projects=[BILLING])
    result = _accept(stub, spec)
    assert "crash" not in result, result
    assert result["signed_in"] is True
    assert "inv_a05" in result["invites"]
    assert result["memberships"] == []
    assert result["invites"]["inv_a05"]["accepted"] is False
    assert result["joins"] == []


@pytest.mark.docker
def test_a06_an_invite_already_accepted_makes_no_membership_and_no_join(stub):
    spec = _spec("a06", [_invite("inv_a06", "developer", 14, accepted=True)], projects=[BILLING])
    result = _accept(stub, spec)
    assert "crash" not in result, result
    assert result["signed_in"] is True
    assert result["invites"]["inv_a06"]["accepted"] is True
    assert result["memberships"] == []
    assert result["joins"] == []


@pytest.mark.docker
def test_a07_an_existing_membership_is_kept_and_the_invite_is_still_accepted(stub):
    spec = _spec(
        "a07",
        [_invite("inv_a07", "developer", 14)],
        projects=[BILLING],
        person="usr_pre",
        memberships=[[BILLING, "tech_lead"]],
    )  # fmt: skip
    result = _accept(stub, spec)
    assert "crash" not in result, result
    assert result["memberships"] == [{"project": BILLING, "role": "tech_lead"}], result
    assert result["invites"]["inv_a07"]["accepted"] is True


@pytest.mark.docker
def test_a08_several_invites_for_one_project_give_the_newest_role_and_all_are_accepted(stub):
    spec = _spec(
        "a08",
        [_invite("inv_a08_old", "viewer", 3), _invite("inv_a08_new", "developer", 14)],
        projects=[BILLING],
    )  # fmt: skip
    result = _accept(stub, spec)
    assert "crash" not in result, result
    assert result["memberships"] == [{"project": BILLING, "role": "developer"}], result
    assert result["invites"]["inv_a08_old"]["accepted"] is True
    assert result["invites"]["inv_a08_new"]["accepted"] is True


@pytest.mark.docker
def test_a09_with_nothing_to_accept_the_sign_in_succeeds_and_other_invites_stay_open(stub):
    other = _invite("inv_a09", "viewer", 14, email="someone.else@example.test")
    spec = _spec("a09", [other], projects=[BILLING])
    result = _accept(stub, spec)
    assert "crash" not in result, result
    assert "inv_a09" in result["invites"], result
    assert result["signed_in"] is True
    assert result["memberships"] == []
    assert result["joins"] == []
    assert result["invites"]["inv_a09"]["accepted"] is False


# --- the contract


def test_k01_the_buildable_operations_are_off_the_pending_list():
    by_plane = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    pending = {operation for operations in by_plane.values() for operation in operations}
    assert not (set(BUILDABLE) & pending), set(BUILDABLE) & pending


def test_k02_the_emitted_control_plane_carries_the_buildable_operations_under_api_v1():
    paths = emitted("control-plane")["paths"]
    found: dict[str, tuple[str, str]] = {}
    for path, item in paths.items():
        for method, operation in item.items():
            if isinstance(operation, dict) and "operationId" in operation:
                found[operation["operationId"]] = (method, path)
    for operation, method in BUILDABLE.items():
        assert operation in found, operation
        assert found[operation][0] == method, found[operation]
        assert found[operation][1].startswith("/api/v1/"), found[operation]


@pytest.mark.docker
@pytest.mark.parametrize("step", ["lead_remove_unknown", "lead_remove_other", "lead_remove_wide"])
def test_d20_a_tech_leads_removal_of_nothing_of_the_project_is_404(world, step):
    """Found by review: it answered 403, as if the unknown row were an Owner's."""
    assert world[step]["status"] == 404, world[step]
