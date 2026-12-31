"""027 T410 part 2 chaos: adversarial rows for personal access tokens (CR-P3-07).

The contract is .workspace/tmp/be4/t410b/contract.md and api/control-plane/paths/identity.yaml. The
rows run in a child interpreter (pats_chaos_probes) against a migrated control store, through
Django's test client. Each row that compares two answers first asserts its precondition (the
route answered as the row needs it), so a missing route fails the row rather than passing empty.

Assumptions, pinned where they are used: a token's stored hash is the sha256 hex of its secret
(the rows seed tokens that way and check the create's stored hash); a malformed Authorization value
is refused whatever scheme it names; a refused token never sets last_used_at; a missing
Idempotency-Key is 400 or 422 and creates nothing.
"""

from __future__ import annotations

import hashlib
import json

import pytest
from sign_in_kit import child, control_database

pytestmark = pytest.mark.docker  # the world seeds a real control store

PROBES = "pats_chaos_probes"
PROBLEM = "application/problem+json"
MALFORMED_NAMES = [
    "no_scheme", "empty_value", "trailing_text", "two_tokens", "cut_short", "non_ascii",
    "scheme_twice",
]  # fmt: skip
PAT_REFUSALS = ["plain_project", "empty_scope", "past_expiry", "blank_name"]
COOKIE_ONLY = ["logout_bearer_only", "mint_bearer_only"]


def _run(probe: str, info: dict) -> dict:
    result = child(probe, {"KROKER_CONTROL_DSN": info["dsn"]}, module=PROBES)
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        yield _run("chaos_world", info)


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view["text"][:1] == "{" else {}


def _need(view: dict, status: int, what: str) -> None:
    """The precondition of a row: the route answered as the row needs it to answer."""
    assert view.get("status") == status, (
        f"the precondition did not hold ({what}): {view.get('status')} "
        f"{view.get('text', view.get('error', ''))[:200]}"
    )


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, (view["status"], view["text"][:200])
    assert view["content_type"].startswith(PROBLEM), view["content_type"]
    assert _body(view).get("code") == code, view["text"][:200]


def _mismatches(rows: list[dict]) -> list[str]:
    return [
        f"{row['method']} {row['path']} [{row['project']}] token={row['token']} "
        f"oracle={row['oracle']}"
        for row in rows
        if row["token"] != row["oracle"]
    ]


def _items(view: dict) -> list[dict]:
    body = json.loads(view["text"]) if view["text"][:1] == "{" else {}
    return body.get("items", []) if isinstance(body, dict) else []


def _project_of(item: dict):
    project = item.get("project")
    return project.get("id") if isinstance(project, dict) else project


def _sweep(world: dict, label: str) -> list[dict]:
    _need(world["ann_me_token"], 200, "bearer auth is implemented (a live token reads /me)")
    rows = world.get(label)
    assert isinstance(rows, list), f"the sweep {label} did not run: {rows}"
    return rows


# --- s: the scope and escalation sweep over every implemented patBearer operation ---------------


def test_s01_every_implemented_patbearer_op_answers_a_token_as_its_scope_allows(world):
    rows = _sweep(world, "sweep_ann_billing")
    assert len(rows) >= 10, f"only {len(rows)} implemented patBearer operations were swept"
    ops = {row["op"] for row in rows}
    assert {"identity_getMe", "identity_updatePreferences", "projects_createProject"} <= ops
    assert _mismatches(rows) == [], "a token answered unlike its in-scope oracle:\n" + "\n".join(
        _mismatches(rows)
    )


def test_s02_a_scope_with_no_membership_or_the_company_row_grants_nothing(world):
    """Tokens scoped to a project Ann is not in, to a ghost project, to nothing, and to the
    company-wide row answer every operation as a person with no memberships does."""
    for label in ("sweep_ann_plain", "sweep_ann_ghost", "sweep_ann_empty", "sweep_ann_company"):
        rows = _sweep(world, label)
        assert _mismatches(rows) == [], f"{label}:\n" + "\n".join(_mismatches(rows))


def test_s03_the_company_owners_powers_are_refused_to_a_token(world):
    _need(world["ann_me_token"], 200, "bearer auth is implemented (a live token reads /me)")
    _need(world["company_etag"], 200, "Ann's cookie reads the company")
    assert world["company_etag"]["etag"], "the company's GET carries no ETag to send in If-Match"
    _problem(world["token_patch_company"], 403, "scope_missing")


@pytest.mark.xfail(strict=True, reason="projects_createProject pending on CR-P3-08")
def test_s03b_a_token_may_not_create_a_project(world):
    _need(world["ann_me_token"], 200, "bearer auth is implemented (a live token reads /me)")
    created = world["token_create_project"]
    assert created["status"] != 405, "projects_createProject is pending: 405, not a refusal"
    _problem(created, 403, "scope_missing")


def test_s04_no_company_wide_audit_reading_through_a_token(world):
    rows = {row["op"]: row for row in _sweep(world, "sweep_ann_billing")}
    assert "audit_listEntries" in rows, "the audit read was not swept"
    row = rows["audit_listEntries"]
    assert row["token"] == row["oracle"], row
    if row["token"][0] == 200:
        token_items = _items(world["audit_token_body"])
        outside = [
            item for item in token_items if _project_of(item) not in (None, "prj_billing_01")
        ]
        assert outside == [], f"the token read audit rows outside its scope: {outside[:2]}"


def test_s05_a_token_lists_only_the_projects_in_its_scope(world):
    _need(world["ann_projects_token"], 200, "a token lists projects")
    text = world["ann_projects_token"]["text"]
    assert '"prj_billing_01"' in text, "the in-scope project is missing"
    assert "prj_plain_01" not in text, "a project outside the token's scope is listed"


def test_s06_the_company_owner_cookie_keeps_its_company_wide_reads(world):
    """Control: the cookie session of Ann still sees both projects, and the audit log."""
    _need(world["ann_projects_cookie"], 200, "Ann's cookie lists projects")
    text = world["ann_projects_cookie"]["text"]
    assert "prj_billing_01" in text and "prj_plain_01" in text


# --- b: bearer sign-in ---------------------------------------------------------------------------


def test_b01_a_live_token_answers_as_its_person(world):
    _need(world["ann_me_token"], 200, "a live token reads /me")
    assert _body(world["ann_me_token"])["principal"]["id"] == "usr_ann"


def test_b02_a_live_token_sets_last_used_at(world):
    _need(world["ann_me_token_again"], 200, "a live token reads /me twice")
    assert world["last_used_after_good_call"] is not None, "last_used_at was not set"


def test_b03_an_expired_token_beside_a_good_cookie_is_401(world):
    _problem(world["ann_expired_beside_cookie"], 401, "unauthenticated")


def test_b04_a_revoked_token_beside_a_good_cookie_is_401(world):
    _problem(world["ann_revoked_beside_cookie"], 401, "unauthenticated")


def test_b05_an_unknown_token_beside_a_good_cookie_is_401(world):
    _problem(world["unknown_beside_cookie"], 401, "unauthenticated")


@pytest.mark.parametrize("label", MALFORMED_NAMES)
def test_b06_a_malformed_authorization_beside_a_good_cookie_is_401(world, label):
    _problem(world[f"malformed_{label}"], 401, "unauthenticated")


def test_b07_a_refused_token_never_sets_last_used_at(world):
    _need(world["ann_me_token_again"], 200, "a live token is used, so last_used_at is set")
    assert world["last_used_after_good_call"] is not None
    assert world["ann_expired_last_used"] is None, "a refused token was counted as used"
    assert world["ann_revoked_last_used"] is None, "a refused token was counted as used"


def test_b08_a_token_write_needs_no_csrf(world):
    _need(world["bearer_write"], 200, "a token writes preferences without CSRF")


def test_b09_control_a_cookie_write_without_csrf_is_still_refused(world):
    _problem(world["cookie_write_no_csrf"], 403, "csrf_rejected")


def test_b10_a_write_made_with_a_token_is_audited_on_channel_token(world):
    rows = world["audit_channel_of_bearer_write"]
    assert rows, "the token write wrote no audit row"
    channel, principal, kind = rows[0]
    assert (channel, principal, kind) == ("token", "usr_ann", "person"), rows[0]


def test_b11_ann_soon_token_works_within_its_minute(world):
    _need(world["ann_soon_works"], 200, "a token expiring in a minute works")


@pytest.mark.parametrize("label", COOKIE_ONLY)
def test_b12_a_cookie_only_operation_refuses_a_bearer_alone(world, label):
    _problem(world[label], 401, "unauthenticated")


def test_b13_a_removed_member_token_answers_as_a_person_with_no_rows(world):
    _need(world["bob_token_before_removal"], 200, "Bob's token reads Billing before removal")
    token = world["removed_member_token"]
    oracle = world["removed_member_oracle"]
    assert [token["status"], _shape_code(token)] == [oracle["status"], _shape_code(oracle)], (
        token,
        oracle,
    )


def _shape_code(view: dict):
    return _body(view).get("code")


# --- e: expiry, revocation and idempotency --------------------------------------------------------


def test_e01_a_token_revokes_another_token_of_its_person_with_204(world):
    _need(world["revoke_sibling_by_token"], 204, "a token revokes its sibling")


def test_e02_revoking_again_is_204(world):
    _need(world["revoke_sibling_again"], 204, "a repeated revoke")


def test_e03_a_revoked_token_is_refused_at_its_next_call(world):
    _need(world["revoke_sibling_by_token"], 204, "the sibling is revoked")
    _problem(world["sibling_alone_after_revoke"], 401, "unauthenticated")


def test_e04_revoking_another_persons_token_is_404(world):
    assert world["pats_route_exists"], "the pat revoke route is not implemented"
    _need(world["revoke_bobs_by_ann"], 404, "a foreign token is not revoked")


def test_e05_revoking_an_unknown_token_is_404(world):
    assert world["pats_route_exists"], "the pat revoke route is not implemented"
    _need(world["revoke_unknown"], 404, "an unknown token id is not revoked")
    assert world["revoke_unknown"]["content_type"].startswith(PROBLEM)


def test_e06_the_same_key_and_body_replays_the_same_token_id(world):
    first, again = world["create_first"], world["create_replay_same"]
    _need(first, 201, "the first create")
    _need(again, 201, "the replayed create")
    assert _body(first)["id"] == _body(again)["id"], "a replay made another token"


def test_e07_a_replay_issues_a_fresh_secret(world):
    _need(world["create_replay_same"], 201, "the replayed create")
    assert _body(world["create_first"])["secret"] != _body(world["create_replay_same"])["secret"]


def test_e08_the_earlier_secret_stops_working_after_a_replay(world):
    _need(world.get("new_secret_after_replay", {"status": None}), 200, "the replay's secret works")
    _problem(
        world.get("old_secret_after_replay", {"status": None, "text": "", "content_type": ""}),
        401,
        "unauthenticated",
    )


def test_e09_the_same_key_with_another_body_is_409(world):
    _problem(world["create_same_key_other_body"], 409, "idempotency_mismatch")


def test_e10_a_missing_idempotency_key_creates_nothing(world):
    status = world["create_no_key"]["status"]
    assert status in (400, 422), world["create_no_key"]


def test_e11_a_token_may_not_make_tokens(world):
    _problem(world["create_by_token"], 403, "not_a_person")


@pytest.mark.parametrize("label", PAT_REFUSALS)
def test_e12_an_invalid_create_is_422_validation_failed(world, label):
    _problem(world[f"create_{label}"], 422, "validation_failed")


def test_e13_another_person_with_the_same_key_gets_their_own_token(world):
    ann, bob = world["create_first"], world["create_bob_same_key"]
    _need(bob, 201, "Bob's create with Ann's key")
    assert _body(bob)["id"] != _body(ann)["id"], "Bob was handed Ann's token"


def test_e14_a_created_token_has_the_contract_shape(world):
    _need(world["create_first"], 201, "the create")
    body = _body(world["create_first"])
    assert body["name"] == "ci-one" and body["project_scope"] == ["prj_billing_01"]
    assert body["decision_scope"] is False
    assert body["revoked_at"] is None and body["last_used_at"] is None
    assert body["secret"].startswith("kpat_") and len(body["secret"]) >= 43


def test_e15_the_token_list_shows_only_the_tokens_own_person(world):
    _need(world["create_bearer_check"], 200, "a token lists its own tokens")
    assert "pat_bob_other" not in world["create_bearer_check"]["text"]


# --- decision scope ------------------------------------------------------------------------------


def test_d01_a_token_without_decision_scope_is_refused_at_the_guard(world):
    result = world["guard_token_no_decision"]
    assert result == {"allowed": False, "status": 403, "code": "scope_missing"}, result


def test_d02_a_token_with_decision_scope_passes_the_guard_in_scope(world):
    assert world["guard_token_decision"] == {"allowed": True}, world["guard_token_decision"]


def test_d03_a_token_with_decision_scope_is_refused_outside_its_projects(world):
    result = world["guard_token_decision_outside"]
    assert result == {"allowed": False, "status": 403, "code": "scope_missing"}, result


def test_d04_a_token_never_answers_decisions_through_the_company_row(world):
    result = world["guard_token_decision_companywide"]
    assert result.get("allowed") is False, result


def test_d05_control_a_cookie_person_passes_the_decision_guard(world):
    assert world["guard_cookie"] == {"allowed": True}, world["guard_cookie"]


# --- k: the secret is never stored, logged or listed ---------------------------------------------


def test_k01_the_created_secret_is_stored_only_as_its_sha256(world):
    _need(world["create_first"], 201, "the create")
    secret = _body(world["create_first"])["secret"]
    stored = world["created_hash_stored"]
    assert stored and stored[0][0] == hashlib.sha256(secret.encode("utf-8")).hexdigest()


def test_k02_no_control_store_column_holds_any_secret(world):
    _need(world["create_first"], 201, "the create")
    assert world["scan_secret_hits"] == [], world["scan_secret_hits"]


def test_k03_the_list_holds_no_secret_and_no_hash(world):
    _need(world["list_ann"], 200, "Ann lists her tokens")
    assert world["list_secret_hits"] == [] and world["list_hash_hits"] == []
    assert "pat_" in world["list_ann"]["text"], "the list shows no token at all"


def test_k04_no_log_record_holds_any_secret(world):
    assert world["log_records"] > 0, "the capture saw no log record: the row proves nothing"
    assert world["scan_log_hits"] == [], f"{len(world['scan_log_hits'])} secret(s) in the logs"


def test_k05_a_refused_token_never_echoes_its_secret(world):
    secrets = world["secrets"]
    for label in ("ann_expired", "ann_revoked"):
        _problem(world[f"{label}_beside_cookie"], 401, "unauthenticated")  # the refusal holds
        assert secrets[label] not in world[f"{label}_beside_cookie"]["text"], label
    for label in MALFORMED_NAMES:
        _problem(world[f"malformed_{label}"], 401, "unauthenticated")
        assert secrets["ann_billing"] not in world[f"malformed_{label}"]["text"], label


# --- t: no token state leaking to a later cookie request on the same thread --------------------


def test_t01_a_cookie_call_after_a_token_call_keeps_the_owners_answer(world):
    leak = world["leak"]
    _need(leak["owner_before"], 200, "Ann's cookie reads Plain")
    assert _shape(leak["owner_after"]) == _shape(leak["owner_before"]), leak["owner_after"]
    _need(leak["owner_audit"], 200, "Ann's cookie reads the audit log after a token")


def test_t02_a_token_call_after_a_cookie_call_is_still_narrowed(world):
    leak = world["leak"]
    assert _shape(leak["token_again"]) == _shape(leak["nobody"]), (
        leak["token_again"],
        leak["nobody"],
    )


def test_t03_the_token_is_refused_the_audit_log_after_an_owner_read(world):
    _need(world["leak"]["token_audit"], 200, "the token reads the audit log in scope")
    outside = [
        i
        for i in _items(world["leak"]["token_audit"])
        if _project_of(i) not in (None, "prj_billing_01")
    ]
    assert outside == [], (
        f"the token read audit rows outside its scope after an owner read: {outside[:2]}"
    )


def _shape(view: dict) -> list:
    code, keys = None, None
    if view["text"][:1] == "{":
        body = json.loads(view["text"])
        if isinstance(body, dict):
            code, keys = body.get("code"), sorted(body)
    return [view["status"], code, keys]


def test_t04_one_worker_thread_ran_the_whole_sequence(world):
    assert world["leak"]["thread"] != world["leak_main_thread"], (
        "the sequence ran on the main thread"
    )


def test_e16_replaying_a_create_whose_token_was_revoked_writes_nothing(world):
    _need(world["revoked_create"], 201, "the create whose token is revoked")
    _need(world["revoked_revoke"], 204, "the token is revoked")
    assert "status" in world["revoked_replay"], world["revoked_replay"]
    state = world["revoked_replay_state"]
    assert state["after"]["hash"] == state["before"]["hash"], "the replay rewrote a token_hash"
    assert state["after"]["pats"] == state["before"]["pats"], "the replay stored a new token"
    assert state["after"]["audit"] == state["before"]["audit"], "the replay wrote an audit row"
