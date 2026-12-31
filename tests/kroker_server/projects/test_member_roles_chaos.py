"""027 T412 part 3 chaos: adversarial rows for changeMemberRole (CR-P3-09) and the member etag. The
contract is .workspace/tmp/be4/t412d/contract.md and api/control-plane/paths/projects.yaml.

The rows run in a child interpreter (member_roles_chaos_probes) against a migrated control store,
through Django's test client, with real CSRF and bearer semantics. The race rows run their calls on
threads released together, each on its own database connection. Every row that compares two answers
asserts its precondition first (the write route answered as the row needs, the member list served
the tag), so a route that is not built fails the row with the reason, never on a framework 405.

Assumptions, pinned where they are used: "non-visible" means the caller cannot read the project
(404); the company Owner reads every project, so a role change without a project row is decided by
the role rule (403), not by visibility; an unknown role is 422 and nothing is stored; a missing or
forged tag is 412 and nothing is stored. The company Owner is an Owner: member.manage is always
theirs, with or without a project row, so it may grant and remove the Owner role (decided by the
owner, overriding contract item 3's "only a project Owner" wording). There is no last-project-Owner
rule: demoting a project's only Owner is allowed, and the second of two Owners demoting each other
is refused because it is no longer an Owner.
"""

from __future__ import annotations

import json

import pytest
from projects_kit import child, control_database

pytestmark = pytest.mark.docker  # every row needs the control store

PROBES = "member_roles_chaos_probes"
PROBLEM = "application/problem+json"
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
BOB, ANN, KIT, PIA, CARA_S = "mbr_bob_b", "mbr_ann_b", "mbr_kit_b", "mbr_pia_b", "mbr_cara_s"
HAL, EVE, GUS = "mbr_hal_s", "mbr_eve_s", "mbr_gus_s"
RITA, SAM = "mbr_rita_p", "mbr_sam_p"
REFUSAL_STEPS = [
    "r01_developer_changes_ann",
    "r02_outside_changes_bob",
    "r03_viewer_changes_ann_search",
    "r04_cross_project_member",
    "r05_unknown_member",
    "r06_tech_lead_grants_owner",
    "r07_tech_lead_demotes_owner",
    "r08_unknown_role",
    "r09_no_tag",
    "r10_forged_tag",
    "r11_ann_tag_on_bob",
    "r13_token_out_of_scope",
    "r14_token_developer_in_scope",
    "r15_company_owner_token",
]
ROLES_KNOWN = {"owner", "tech_lead", "product_owner", "developer", "designer", "qa", "viewer"}


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        env = {"KROKER_CONTROL_DSN": info["dsn"], "KROKER_COMPANY_ID": "company"}
        result = child("chaos_world", env, module=PROBES)
    assert "crash" not in result, result.get("crash")
    return result


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    text = view.get("text", "")
    return json.loads(text) if text[:1] == "{" else {}


def _need(view: dict, status: int, what: str) -> None:
    """The precondition of a row: the write answered as the row needs it to answer."""
    assert isinstance(view, dict) and view.get("status") == status, (
        f"the precondition did not hold ({what}): {view.get('status')} "
        f"{str(view.get('text', view.get('raised', '')))[:160]}"
    )


def _problem(view: dict, status: int, code: str) -> None:
    assert view.get("status") == status, (view.get("status"), str(view.get("text"))[:200])
    assert view.get("content_type", "").startswith(PROBLEM), view.get("content_type")
    assert _body(view).get("code") == code, view.get("text", "")[:200]


def _roles(world: dict, name: str) -> dict[str, str]:
    """A roles snapshot as {membership id: role}, read by raw SQL in the probe."""
    value = world[name]
    assert isinstance(value, list), f"the oracle read {name} did not run: {value}"
    return {row[0]: row[2] for row in value}


def _role_now(world: dict, mid: str) -> str | None:
    """The stored role of one member at the end of the world, read by raw SQL."""
    return _roles(world, "roles_end").get(mid)


def _items(view: dict) -> list[dict]:
    return _body(view).get("items", [])


def _etag_of(view: dict, mid: str) -> str | None:
    for item in _items(view):
        if item.get("id") == mid:
            return item.get("etag")
    return None


# --- refusals: who may change a role --------------------------------------------------------------


def test_a01_a_developer_may_not_change_a_role(world):
    _problem(world["r01_developer_changes_ann"], 403, "scope_missing")
    assert _roles(world, "refusals_roles")[ANN] == _roles(world, "roles_start")[ANN]


def test_a02_a_person_who_cannot_see_the_project_gets_404(world):
    _problem(world["r02_outside_changes_bob"], 404, "not_found")


def test_a03_a_viewer_of_the_project_may_not_change_a_role(world):
    _problem(world["r03_viewer_changes_ann_search"], 403, "scope_missing")


def test_a04_a_tech_lead_may_not_grant_owner(world):
    _problem(world["r06_tech_lead_grants_owner"], 403, "scope_missing")
    assert _roles(world, "refusals_roles")[BOB] == "developer"


def test_a05_a_tech_lead_may_not_demote_an_owner(world):
    _problem(world["r07_tech_lead_demotes_owner"], 403, "scope_missing")
    assert _roles(world, "refusals_roles")[PIA] == "owner"


def test_a06_the_company_owner_with_no_project_row_may_grant_owner(world):
    """The company Owner is an Owner: member.manage is always theirs (permissions), so it grants the
    Owner role even without a project row, as removeMember already lets it remove the last Owner."""
    _need(world["owen_list_billing_start"], 200, "the company Owner reads Billing's members")
    _need(world["owen_grants_owner"], 200, "the company Owner grants Bob owner")
    assert _body(world["owen_grants_owner"])["role"] == "owner", world["owen_grants_owner"]
    assert _roles(world, "roles_after_owen_grants")[BOB] == "owner"


def test_a07_the_company_owner_may_change_a_developers_role(world):
    """Control: the company Owner's member.manage (the matrix) reaches a non-owner role change."""
    _need(world["w06_company_owner_changes_kit"], 200, "the company Owner changes Kit")
    assert world["w06_role_after"] == "qa", world["w06_role_after"]


def test_a08_a_token_outside_its_scope_gets_404(world):
    _problem(world["r13_token_out_of_scope"], 404, "not_found")


def test_a09_a_token_developer_of_the_project_may_not_change_a_role(world):
    _problem(world["r14_token_developer_in_scope"], 403, "scope_missing")


def test_a10_the_company_owners_token_is_non_visible_on_a_project(world):
    """The token holds no row in Billing, so it cannot see the project: 404, not a role refusal."""
    _problem(world["r15_company_owner_token"], 404, "not_found")


def test_a11_a_token_tech_lead_may_change_a_non_owner_role(world):
    _need(world["w08_token_ann_changes_kit"], 200, "the tech_lead's token changes Kit")
    assert _role_now(world, KIT) == "designer"


def test_a12_a_token_tech_lead_may_not_demote_an_owner(world):
    """Its refusal means something only if the same token can change a non-owner role (w08)."""
    _need(world["w08_token_ann_changes_kit"], 200, "the tech_lead's token changes Kit")
    _problem(world["w09_token_ann_demotes_owner"], 403, "scope_missing")
    assert world["w09_role_after"] == "owner", world["w09_role_after"]


def test_a13_a_token_owner_may_grant_owner(world):
    _need(world["w07_token_olga_grants_owner"], 200, "the Owner's token grants Bob owner")
    assert world["w07_role_after"] == "owner", world["w07_role_after"]


# --- cross-project and unknown member ids --------------------------------------------------------


def test_b01_a_member_of_another_project_is_404_and_changes_nothing(world):
    _problem(world["r04_cross_project_member"], 404, "not_found")
    assert _roles(world, "refusals_roles")[CARA_S] == "viewer"


def test_b02_an_unknown_member_id_is_404(world):
    _problem(world["r05_unknown_member"], 404, "not_found")


# --- validation and tags -------------------------------------------------------------------------


def test_c01_an_unknown_role_is_422_and_stores_nothing(world):
    _problem(world["r08_unknown_role"], 422, "validation_failed")
    assert world["r08_role_after"] == "developer", world["r08_role_after"]


def test_c02_a_patch_without_if_match_is_412(world):
    _problem(world["r09_no_tag"], 412, "stale_if_match")


def test_c03_a_forged_tag_is_412(world):
    _problem(world["r10_forged_tag"], 412, "stale_if_match")


def test_c04_another_members_tag_is_412(world):
    _problem(world["r11_ann_tag_on_bob"], 412, "stale_if_match")
    assert _roles(world, "refusals_roles")[BOB] == "developer"


def test_c05_a_stale_tag_after_a_write_is_412_and_changes_nothing(world):
    _problem(world["w02_stale_tag_after_write"], 412, "stale_if_match")
    assert world["w02_role_after"] == "viewer", world["w02_role_after"]


# --- the Owner rule: an Owner (project or company) grants and removes the Owner role ----------


def test_d01_an_owner_demotes_a_developer_and_gets_a_new_etag(world):
    view = world["w01_olga_demotes_bob"]
    _need(view, 200, "the Owner's demotion")
    assert _body(view)["role"] == "viewer", _body(view)
    assert world["w01_role_after"] == "viewer"
    old_tag = world["bob_tag_0"]
    assert view.get("etag") and view["etag"] != old_tag, (view.get("etag"), old_tag)


def test_d02_two_owners_demoting_each_other_at_once_land_exactly_one(world):
    """Exactly one demotion lands. The other caller is no longer an Owner once the first lands, so
    it is refused (scope_missing), and its target keeps the role the first one gave it."""
    results = world["race_two_owners"]
    assert isinstance(results, list), f"the race did not run: {results}"
    statuses = sorted(view.get("status") for view in results)
    assert statuses == [200, 403], statuses
    loser = next(view for view in results if view.get("status") == 403)
    _problem(loser, 403, "scope_missing")
    after = _roles(world, "plain_roles_after_race")
    owners = [mid for mid, role in after.items() if role == "owner"]
    assert len(owners) == 1, f"the two-owner project has {len(owners)} owners after the race"
    assert owners[0] in (RITA, SAM), owners


def test_d03_the_company_owner_removes_the_only_owner_of_a_project(world):
    """The company Owner holds member.manage with or without a project row, so it removes the Owner
    role of a project's only Owner, as removeMember does (test_projects r08)."""
    _need(world["solo_a_company_removes_owner"], 200, "the company Owner removes Solo A's Owner")
    assert _body(world["solo_a_company_removes_owner"])["role"] == "viewer"
    assert [mid for mid, role in _roles(world, "solo_a_roles_after_removal").items()
            if role == "owner"] == []  # fmt: skip


def test_d04_the_only_owner_may_demote_itself(world):
    """Correction to contract item 3: there is no last-project-Owner rule. The project's only Owner
    may demote itself, and the change lands."""
    _need(world["solo_b_self_demotes"], 200, "the only Owner demotes itself")
    assert _body(world["solo_b_self_demotes"])["role"] == "developer", world["solo_b_self_demotes"]
    owners = [
        mid for mid, role in _roles(world, "solo_b_roles_after_self").items() if role == "owner"
    ]
    assert owners == [], owners


def test_d05_three_owners_demoting_each_other_land_one_serial_order(world):
    """Three Owners, two demotions at once (Eve demotes Gus, Hal demotes Eve). A caller must be an
    Owner when its call lands. Two serial orders explain the outcomes, and only these two:
      (a) Eve demotes Gus, then Hal demotes Eve: both 200; Hal is the only Owner left.
      (b) Hal demotes Eve, then Eve demotes Gus: Eve is no longer an Owner, so 403
          (scope_missing); Gus keeps Owner with Hal.
    """
    results = world["race_three_owners"]
    assert isinstance(results, list), f"the race did not run: {results}"
    by_caller = {view.get("status"): view for view in results}
    final = {mid for mid, role in _roles(world, "search_roles_after").items() if role == "owner"}
    statuses = sorted(view.get("status") for view in results)
    if statuses == [200, 200]:
        assert final == {HAL}, f"serial order (a) but owners are {sorted(final)}"
    else:
        assert statuses == [200, 403], statuses
        loser = by_caller[403]
        _problem(loser, 403, "scope_missing")
        assert final == {HAL, GUS}, f"serial order (b) but owners are {sorted(final)}"


# --- concurrent tags -----------------------------------------------------------------------------


def test_e01_five_concurrent_changes_with_one_tag_land_exactly_one(world):
    results = world["race_tag_bob"]
    assert isinstance(results, list), f"the race did not run: {results}"
    statuses = sorted(view.get("status") for view in results)
    assert statuses == [200, 412, 412, 412, 412], statuses
    winner = next(view for view in results if view.get("status") == 200)
    assert world["race_tag_bob_role"] == _body(winner)["role"], (
        world["race_tag_bob_role"], winner)  # fmt: skip


# --- in effect on the next request ----------------------------------------------------------------


def test_f01_a_promoted_member_may_manage_on_the_next_request(world):
    _need(world["w04_olga_promotes_bob"], 200, "the Owner promotes Bob to tech_lead")
    _need(world["w05_promoted_bob_changes_kit"], 200, "Bob, now tech_lead, changes Kit")


def test_f02_a_demoted_member_is_refused_on_the_next_request(world):
    """Bob was a viewer when he tried: the refusal, and Ann's role stayed where it was."""
    _problem(world["w03_viewer_bob_changes_ann"], 403, "scope_missing")
    assert world["w03_ann_role_after"] == "tech_lead", world["w03_ann_role_after"]


# --- audit ---------------------------------------------------------------------------------------


def test_g01_a_role_change_is_audited_once_as_member_change_role_on_the_browser_channel(world):
    rows = world["w01_audit"]
    assert isinstance(rows, list), f"the audit read did not run: {rows}"
    assert len(rows) == 1, rows
    action, channel, principal, _object, project = rows[0]
    assert (action, channel, principal, project) == (
        "member.change_role", "browser", "usr_olga", BILLING), rows[0]  # fmt: skip


def test_g02_a_token_role_change_is_audited_on_channel_token(world):
    rows = world["w07_audit"]
    assert isinstance(rows, list), f"the audit read did not run: {rows}"
    assert len(rows) == 1, f"the token PATCH added {len(rows)} member.change_role rows: {rows}"
    action, channel, principal, _object, _project = rows[0]
    assert (action, channel, principal) == ("member.change_role", "token", "usr_olga"), rows[0]


# --- state, tags and the body ---------------------------------------------------------------------


def test_h01_every_refusal_left_every_role_as_it_was(world):
    """Each refusal step must reach the route (not a 405) before the roles are compared."""
    for step in REFUSAL_STEPS:
        assert world[step].get("status") != 405, f"{step} did not reach the route: {world[step]}"
    assert _roles(world, "refusals_roles") == _roles(world, "roles_start")


def test_h02_the_member_list_serves_an_etag_per_member_and_it_moves_with_the_role(world):
    _need(world["list_billing_start"], 200, "the member list reads")
    before = world["list_billing_start"]
    after = world["list_billing_after_w01"]
    _need(after, 200, "the member list reads after the demotion")
    tags_before = [item.get("etag") for item in _items(before)]
    assert all(tags_before), f"a member carries no etag: {_items(before)}"
    assert len(set(tags_before)) == len(tags_before), "two members share an etag"
    assert _etag_of(after, BOB) != world["bob_tag_0"], "Bob's etag did not move with his role"


def test_h03_the_patch_answer_carries_the_etag_it_also_sends_as_the_header(world):
    view = world["w01_olga_demotes_bob"]
    _need(view, 200, "the Owner's demotion")
    assert _body(view).get("etag") == view.get("etag"), (_body(view), view.get("etag"))
    assert _body(view).get("id") == BOB and _body(view).get("etag"), _body(view)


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
