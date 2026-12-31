"""027 T412 part 3 (CR-P3-09): changeMemberRole and a member's etag, the happy path.

The contract is .workspace/tmp/be4/t412d/contract.md (items 1-3 here; item 4 is the pending list,
test_pending q10) and api/control-plane/paths/projects.yaml (PATCH /projects/{p}/members/{m}).

The rows run in a child interpreter (member_roles_probes.member_roles_world) against a migrated
control store, through Django's test client: cookies, CSRF tokens, If-Match and the ETag header are
the real ones. Every row is docker-marked.

The operation is person-only (x-kroker-principal: person) and takes a token too: a person's token
is that person, within its scope (test_member_roles_chaos.py holds the token rows).

Assumptions this file makes where the contract is silent: the audit row's object is the member's
id, and a changed role is audited once per successful change (a refusal is not).
"""

from __future__ import annotations

import json

import pytest
from projects_kit import child, control_database

BILLING, SEARCH = "prj_billing_01", "prj_search_01"
ANN_ROW, BOB_ROW, OLGA_ROW, CARA_ROW = "mbr_ann_b", "mbr_bob_b", "mbr_olga_b", "mbr_cara_s"
PROBLEM = "application/problem+json"

pytestmark = pytest.mark.docker


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        result = child(
            "member_roles_world",
            {"KROKER_CONTROL_DSN": info["dsn"]},
            module="member_roles_probes",
        )
    assert "crash" not in result, result["crash"]
    return result


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view.get("text") else {}


def _ok(view: dict) -> dict:
    assert view["status"] == 200, view
    return _body(view)


def _items(view: dict) -> dict[str, dict]:
    return {row["id"]: row for row in _ok(view)["items"]}


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    assert _body(view).get("code") == code, view


# --- item 1 and 2: the member carries its etag on every list and every change --------------------


def test_a01_every_listed_member_carries_a_non_empty_etag(world):
    items = _items(world["members_olga"])
    assert set(items) == {ANN_ROW, BOB_ROW, OLGA_ROW}, sorted(items)
    for row in items.values():
        assert isinstance(row.get("etag"), str) and row["etag"], row


def test_a02_each_member_has_an_etag_of_its_own(world):
    etags = [row["etag"] for row in _items(world["members_olga"]).values()]
    assert len(set(etags)) == len(etags), etags


def test_b01_a_tech_lead_changes_a_developers_role_and_gets_the_member_back(world):
    view = world["bob_designer"]
    assert view["status"] == 200, view
    body = _body(view)
    assert body["id"] == BOB_ROW, body
    assert body["person"]["id"] == "usr_bob", body
    assert body["role"] == "designer", body
    assert body["etag"], body


def test_b02_the_answer_carries_the_new_etag_in_the_header_and_it_is_not_the_old_one(world):
    view = world["bob_designer"]
    old = next(
        row["etag"] for row in _items(world["members_olga"]).values() if row["id"] == BOB_ROW
    )
    assert view["etag"] == _body(view)["etag"], view
    assert view["etag"] != old, "the change kept the old tag"


def test_b03_the_next_list_shows_the_new_role_and_the_new_etag(world):
    row = _items(world["members_after_designer"])[BOB_ROW]
    assert row["role"] == "designer", row
    assert row["etag"] == _body(world["bob_designer"])["etag"], row


# --- item 3: who may change which role, and the change in effect on the next request ----------


def test_c01_an_owner_promotes_a_designer_to_tech_lead(world):
    view = world["bob_tech_lead"]
    assert view["status"] == 200, view
    assert _body(view)["role"] == "tech_lead", view


def test_c02_the_promoted_member_may_invite_on_the_very_next_request(world):
    view = world["bob_invite"]
    assert view["status"] == 201, view


def test_d01_an_owner_grants_the_owner_role(world):
    view = world["ann_owner"]
    assert view["status"] == 200, view
    assert _body(view)["role"] == "owner", view


def test_d02_an_owner_demotes_another_owner_while_another_owner_remains(world):
    view = world["ann_demoted"]
    assert view["status"] == 200, view
    assert _body(view)["role"] == "tech_lead", view
    assert view["etag"] != world["ann_owner"]["etag"], "the demotion kept the old tag"


def test_e01_the_company_owner_changes_a_member_of_a_project_they_are_not_in(world):
    view = world["cara_developer"]
    assert view["status"] == 200, view
    body = _body(view)
    assert body["id"] == CARA_ROW and body["role"] == "developer", body


def test_f01_the_final_list_holds_the_roles_after_the_race_and_the_self_demotion(world):
    """Whichever Owner won the race, that one demotes their own role: all three end tech leads."""
    roles = {row_id: row["role"] for row_id, row in _items(world["members_final"]).items()}
    assert roles == {ANN_ROW: "tech_lead", BOB_ROW: "tech_lead", OLGA_ROW: "tech_lead"}, roles


# --- item 3: two Owners demoting each other at once: exactly one succeeds ------------------------


def test_g01_two_owners_demoting_each_other_at_once_exactly_one_succeeds(world):
    statuses = sorted(view["status"] for view in world["race"])
    assert statuses == [200, 403], [(view["status"], view["text"][:120]) for view in world["race"]]


def test_g02_the_refused_one_is_403_scope_missing_because_it_is_no_longer_an_owner(world):
    refused = [view for view in world["race"] if view["status"] != 200]
    assert len(refused) == 1, world["race"]
    _problem(refused[0], 403, "scope_missing")


def test_g03_after_the_race_exactly_one_owner_remains_and_the_demoted_one_is_a_tech_lead(world):
    assert len(world["race_owners"]) == 1, world["race_owners"]
    roles = {row_id: row["role"] for row_id, row in _items(world["members_after_race"]).items()}
    assert roles[world["race_loser_row"]] == "tech_lead", roles
    assert roles[world["race_winner_row"]] == "owner", roles


# --- item 3 (correction): the only Owner of a project may demote their own role ----------------


def test_h01_the_only_owner_of_a_project_may_demote_their_own_role_to_a_lower_one(world):
    view = world["sole_owner_self_demote"]
    assert view["status"] == 200, view
    body = _body(view)
    assert body["id"] == world["race_winner_row"], body
    assert body["role"] == "tech_lead", body


def test_h02_a_project_may_be_left_with_no_owner_by_that_demotion(world):
    owners = [row for row in _items(world["members_final"]).values() if row["role"] == "owner"]
    assert owners == [], owners


# --- audit ---------------------------------------------------------------------------------------


def test_i01_each_successful_change_is_audited_once_by_the_one_who_made_it(world):
    winner, winner_row = world["race_winner"], world["race_winner_row"]
    loser_row = world["race_loser_row"]
    expected = [
        (BOB_ROW, "usr_ann"),
        (BOB_ROW, "usr_olga"),
        (ANN_ROW, "usr_olga"),
        (ANN_ROW, "usr_olga"),
        (CARA_ROW, "usr_owen"),
        (ANN_ROW, "usr_olga"),
        (loser_row, winner),
        (winner_row, winner),
    ]
    rows = world["audit_change"]
    assert [(row["object"], row["principal"]) for row in rows] == expected, rows
    assert {row["channel"] for row in rows} == {"browser"}, rows
