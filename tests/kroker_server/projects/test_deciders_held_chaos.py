"""027 T413 follow-up (CR-P3-10) chaos: adversarial rows for the Who decides `held` flag.

Contract (deciders.unheld_kinds and the answers): every mapping of the GET and PUT answers carries a
boolean `held`: whether someone holds that role in the project now. A membership of the project with
the role holds it; the company Owner (membership "owner" in the company-wide row) holds "owner" in
every project; a company-wide row with any other role holds nothing; a pending or expired invite is
not a membership and holds nothing; another project's members are not counted. The PUT body does not
carry `held`: an echoed value is accepted and ignored. The ETag covers kind and role only, so a
membership change does not stale a write.

The rows run in a child interpreter (deciders_held_chaos_probes) against a migrated control store,
through Django's test client, with real CSRF and bearer semantics. Every row asserts its
precondition
first (the route answered as the row needs, and the membership or invite it reads is there), so a
`held` that is not served fails the row with the reason.
"""

from __future__ import annotations

import json

import pytest
from projects_kit import child, control_database

pytestmark = pytest.mark.docker  # every row needs the control store

PROBES = "deciders_held_chaos_probes"
PROBLEM = "application/problem+json"
KINDS = {
    "clarify", "triage.hold", "gate.architecture", "gate.plan", "gate.task", "tool.escalation",
    "design.review", "gate.merge", "gate.deploy", "budget", "factory.measured", "lab.finalists",
    "swarm.checks_undecided", "agent.risky_action", "brain.revert_protected",
}  # fmt: skip
OWNER_KINDS = {
    "budget",
    "lab.finalists",
    "brain.revert_protected",
}  # the catalogue's Owner defaults


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        env = {"KROKER_CONTROL_DSN": info["dsn"], "KROKER_COMPANY_ID": "company"}
        result = child("held_world", env, module=PROBES)
    assert "crash" not in result, result.get("crash")
    return result


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    text = view.get("text", "")
    return json.loads(text) if text[:1] == "{" else {}


def _need(view: dict, status: int | tuple[int, ...], what: str) -> None:
    """The precondition of a row: the route answered as the row needs it to answer."""
    wanted = (status,) if isinstance(status, int) else status
    assert isinstance(view, dict) and view.get("status") in wanted, (
        f"the precondition did not hold ({what}): {view.get('status')} "
        f"{str(view.get('text', view.get('raised', '')))[:160]}"
    )


def _problem(view: dict, status: int, code: str) -> None:
    assert view.get("status") == status, (view.get("status"), str(view.get("text"))[:200])
    assert view.get("content_type", "").startswith(PROBLEM), view.get("content_type")
    assert _body(view).get("code") == code, view.get("text", "")[:200]


def _mappings(view: dict) -> list[dict]:
    return _body(view).get("mappings", [])


def _held(view: dict) -> dict[str, object]:
    """Kind to the served `held` value (None when the field is absent)."""
    return {row.get("decision_kind"): row.get("held") for row in _mappings(view)}


def _roles(world: dict, name: str) -> list[list]:
    value = world[name]
    assert isinstance(value, list), f"the oracle read {name} did not run: {value}"
    return value


def _has_row(world: dict, name: str, mid: str, role: str | None = None) -> bool:
    return any(row[0] == mid and (role is None or row[2] == role) for row in _roles(world, name))


def _ok_step(world: dict, name: str) -> None:
    value = world[name]
    assert not (isinstance(value, dict) and "raised" in value), f"{name} raised: {value}"


# --- shape ---------------------------------------------------------------------------------------


def test_a01_every_mapping_on_the_get_answer_carries_a_boolean_held(world):
    _need(world["get_hold"], 200, "the table reads")
    rows = _mappings(world["get_hold"])
    assert {row["decision_kind"] for row in rows} == KINDS, sorted(
        row["decision_kind"] for row in rows
    )
    assert all(isinstance(row.get("held"), bool) for row in rows), [
        row for row in rows if not isinstance(row.get("held"), bool)
    ]  # fmt: skip


def test_a02_every_mapping_on_the_put_answer_carries_a_boolean_held(world):
    _need(world["hold_put_change"], 200, "the table is written")
    rows = _mappings(world["hold_put_change"])
    assert {row["decision_kind"] for row in rows} == KINDS
    assert all(isinstance(row.get("held"), bool) for row in rows), [
        row for row in rows if not isinstance(row.get("held"), bool)
    ]  # fmt: skip


# --- held at rest -------------------------------------------------------------------------------


def test_b01_a_role_somebody_holds_is_held(world):
    _need(world["get_hold"], 200, "the table reads")
    held = _held(world["get_hold"])
    # clarify -> product_owner (Pat), design.review -> designer (Dez),
    # triage.hold -> tech_lead (Tia)
    assert held["clarify"] is True, held
    assert held["design.review"] is True, held
    assert held["triage.hold"] is True, held
    assert held["budget"] is True, held  # owner (Olga)


def test_b02_a_role_nobody_holds_is_not_held(world):
    _need(world["get_nopo"], 200, "the table reads")
    held = _held(world["get_nopo"])
    assert held["clarify"] is False, held  # product_owner: none in No product owner
    assert held["design.review"] is False, held  # designer: none
    assert held["triage.hold"] is False, held  # tech_lead: none
    assert held["gate.task"] is False, held  # tech_lead default: none


def test_b03_the_owner_kinds_are_held_in_a_project_with_an_owner(world):
    _need(world["get_nopo"], 200, "the table reads")
    held = _held(world["get_nopo"])
    for kind in OWNER_KINDS:
        assert held[kind] is True, (kind, held)


def test_b04_a_company_wide_row_with_a_non_owner_role_does_not_count(world):
    """Cy holds a company-wide product_owner row (project ""), which is not an Owner row. It holds
    nothing in any project (unheld_kinds counts company-wide rows only for owner)."""
    assert _has_row(world, "roles_start", "mbr_cy_co", "product_owner"), "no company-wide row"
    _need(world["get_nopo"], 200, "the table reads")
    assert _held(world["get_nopo"])["clarify"] is False, _held(world["get_nopo"])


def test_b05_another_projects_product_owner_does_not_count(world):
    """Ola is product_owner of Other, and No product owner has none: clarify is not held there."""
    assert _has_row(world, "roles_start", "mbr_ola_x", "product_owner"), "Ola is not in Other"
    nopo_pos = [row for row in _roles(world, "roles_start") if row[1] == "prj_nopo_01"]
    assert all(row[2] != "product_owner" for row in nopo_pos), f"a product_owner: {nopo_pos}"
    _need(world["get_nopo"], 200, "the table reads")
    assert _held(world["get_nopo"])["clarify"] is False, _held(world["get_nopo"])


def test_b06_the_company_owner_sees_the_same_held_as_the_project_members(world):
    _need(world["get_nopo_company_owner"], 200, "the company Owner reads No product owner")
    _need(world["get_nopo"], 200, "the table reads")
    assert _held(world["get_nopo_company_owner"]) == _held(world["get_nopo"])


# --- after a membership change -----------------------------------------------------------------


def test_c01_removing_the_holder_clears_held(world):
    _need(world["remove_pat"], (200, 204), "the product owner is removed")
    _need(world["remove_get_before"], 200, "the table reads before the removal")
    assert _held(world["remove_get_before"])["clarify"] is True, _held(world["remove_get_before"])
    _need(world["remove_get_after_pat"], 200, "the table reads after the removal")
    after = _held(world["remove_get_after_pat"])
    assert after["clarify"] is False, after


def test_c02_the_put_answer_reports_the_truth_after_a_removal(world):
    _need(world["remove_put_stale_membership"], 200, "the table is written after the removal")
    held = _held(world["remove_put_stale_membership"])
    assert held["clarify"] is False, held  # designer: nobody in Remove now
    assert held["triage.hold"] is True, held  # Tia is still tech_lead at this point


def test_c03_a_role_change_clears_the_old_role_held(world):
    _need(world["change_tia"], (200, 204), "Tia changes from tech_lead to developer")
    _need(world["remove_get_before_tia"], 200, "the table reads before the change")
    assert _held(world["remove_get_before_tia"])["triage.hold"] is True
    _need(world["remove_get_after_tia"], 200, "the table reads after the change")
    after = _held(world["remove_get_after_tia"])
    assert after["triage.hold"] is False, after


def test_c04_a_role_change_moves_held_to_the_new_role(world):
    _need(world["change_dan"], (200, 204), "Dan changes from product_owner to designer")
    before = _held(world["role_get_before"])
    after = _held(world["role_get_after"])
    assert before.get("clarify") is True and before.get("design.review") is False, before
    assert after.get("clarify") is False, after
    assert after.get("design.review") is True, after


def test_c05_the_only_project_owner_leaving_keeps_the_owner_kinds_held(world):
    """The company Owner holds the owner role in every project, so Own's owner kinds stay held."""
    _need(world["own_remove_sol"], (200, 204), "the only project Owner is removed")
    own_owners = [row for row in _roles(world, "own_roles_after") if row[2] == "owner"]
    assert all(row[1] != "prj_own_01" for row in own_owners), (
        f"an Owner is still there: {own_owners}"
    )
    _need(world["own_get_after"], 200, "the table reads after the removal")
    held = _held(world["own_get_after"])
    for kind in OWNER_KINDS:
        assert held[kind] is True, (kind, held)


# --- invites ------------------------------------------------------------------------------------


def test_d01_a_pending_invite_is_not_held(world):
    _need(world["invite_pia"], 201, "the product_owner invite is made")
    assert not _has_row(world, "inv_roles_pending", "usr_pia"), "Pia is a member before accepting"
    _need(world["inv_get_pending"], 200, "the table reads with the pending invite")
    assert _held(world["inv_get_pending"])["clarify"] is False, _held(world["inv_get_pending"])


def test_d02_an_accepted_invite_is_held(world):
    """The acceptance makes Pia a product_owner of Invites; the table then holds clarify."""
    _ok_step(world, "accept_pia")
    accepted = [row for row in _roles(world, "inv_roles_accepted") if row[1] == "prj_inv_01"]
    assert any(row[2] == "product_owner" for row in accepted), f"no membership: {accepted}"
    _need(world["inv_get_accepted"], 200, "the table reads after the acceptance")
    assert _held(world["inv_get_accepted"])["clarify"] is True, _held(world["inv_get_accepted"])


def test_d03_an_expired_invite_is_not_held(world):
    _need(world["invite_eve"], 201, "the designer invite is made")
    _ok_step(world, "expire_eve")
    expired_rows = [row for row in _roles(world, "inv_roles_expired") if row[1] == "prj_inv_01"]
    assert all(row[2] != "designer" for row in expired_rows), f"a designer: {expired_rows}"
    _need(world["inv_get_expired"], 200, "the table reads with the expired invite")
    after = _held(world["inv_get_expired"])
    assert after["design.review"] is False, after


# --- the PUT -------------------------------------------------------------------------------------


def test_e01_a_forged_held_in_the_put_is_ignored_on_the_answer(world):
    _need(world["hold_put_forged"], 200, "the table is written with held echoed back")
    truth = _held(world["hold_get"])
    _need(world["hold_get"], 200, "the table reads")
    assert _held(world["hold_put_forged"]) == truth, {
        kind: (truth[kind], _held(world["hold_put_forged"]).get(kind))
        for kind in truth
        if _held(world["hold_put_forged"]).get(kind) != truth[kind]
    }


def test_e02_a_forged_held_does_not_change_the_stored_truth(world):
    _need(world["hold_put_forged"], 200, "the forged PUT is accepted")
    _need(world["hold_get_after_change"], 200, "the table reads after the change")
    before = _held(world["hold_get"])
    after = _held(world["hold_get_after_change"])
    for kind in KINDS - {"clarify"}:  # the only mapping the change touched
        assert after[kind] == before[kind], (kind, before[kind], after[kind])
    assert after["clarify"] is False, after["clarify"]


def test_e03_a_put_that_changes_a_mapping_recomputes_held(world):
    _need(world["hold_put_change"], 200, "clarify is routed to developer")
    answer = _held(world["hold_put_change"])
    assert answer["clarify"] is False, answer  # developer: nobody in Held
    assert answer["design.review"] is True, answer  # designer: Dez


def test_e04_a_stale_tag_after_a_real_change_is_412(world):
    _need(world["hold_put_change"], 200, "the table changed")
    _problem(world["hold_put_stale"], 412, "stale_if_match")


# --- ETag stability ------------------------------------------------------------------------------


def test_f01_a_membership_removal_does_not_stale_the_write(world):
    _need(world["remove_pat"], (200, 204), "the product owner is removed")
    _need(world["remove_put_stale_membership"], 200, "the write with the pre-removal tag")
    assert world["remove_put_stale_membership"].get("status") == 200


def test_f02_the_etag_is_stable_across_a_membership_change(world):
    before = world["remove_get_before"].get("etag")
    after = world["remove_get_after_pat"].get("etag")
    assert before and after, (before, after)
    assert before == after, f"the tag moved with a membership change: {before} -> {after}"


def test_f03_the_tag_of_a_read_after_a_write_is_accepted_by_the_next_write(world):
    """The contract documents no ETag on the PUT answer; the tag the next GET serves is the one the
    next write takes."""
    _need(world["remove_get_after_put"], 200, "the table reads after the write")
    assert world["remove_get_after_put"].get("etag"), "the read carries no ETag"
    _need(world["remove_put_with_next_tag"], 200, "the next write, with the read's tag")


def test_f04_a_role_change_does_not_stale_the_write(world):
    _need(world["change_tia"], (200, 204), "Tia's role changes")
    before = world["remove_get_before_tia"].get("etag")
    after = world["remove_get_after_tia"].get("etag")
    assert before and before == after, (before, after)
    _need(world["remove_put_after_tia"], 200, "the write with the pre-change tag")


# --- tokens --------------------------------------------------------------------------------------


def test_g01_a_tech_lead_token_sees_the_held_the_browser_sees(world):
    _need(world["hold_get_token_tia"], 200, "Tia's token reads Held")
    _need(world["hold_get_cookie_now"], 200, "the browser reads Held")
    assert _held(world["hold_get_token_tia"]) == _held(world["hold_get_cookie_now"])


def test_g02_a_viewer_token_sees_the_held_the_browser_sees(world):
    _need(world["hold_get_token_vic"], 200, "Vic's token reads Held")
    _need(world["hold_get_cookie_now"], 200, "the browser reads Held")
    assert _held(world["hold_get_token_vic"]) == _held(world["hold_get_cookie_now"])


def test_g03_a_token_put_ignores_forged_held(world):
    _need(world["hold_put_token_tia"], 200, "Tia's token writes the table with held echoed back")
    assert _held(world["hold_put_token_tia"]) == _held(world["hold_get_cookie_now"])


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
