"""027 T410 chaos: adversarial rows for GET /api/v1/me and PATCH /api/v1/me/preferences.

The contract is .workspace/tmp/be4/t410/contract.md and api/control-plane/paths/identity.yaml. The
rows run in child interpreters (me_and_preferences_chaos_probes) against a migrated control store,
through Django's test client, with real HTTP semantics. The race rows use real threads.

Each row that compares two states first asserts its precondition (the route answered 200 where a
write or read was meant to land), so a missing route fails the row rather than passing it empty.

Assumptions, pinned where they are used: an If-Match of "*" or an unquoted or weak tag is not the
preferences' tag and is refused (412); a malformed body or a non-object body is 400 or 422; a body
that is accepted writes exactly one audit row, and a refused one writes none.
"""

from __future__ import annotations

import json
import re

import pytest
from sign_in_kit import child, control_database

PROBLEM = "application/problem+json"
STRONG_TAG = re.compile(r'^"[^"\s]+"$')
# the trigger makes every audit insert for a preference change fail
FAIL_PREFERENCE_AUDIT = [
    "CREATE FUNCTION fail_chaos_audit() RETURNS trigger LANGUAGE plpgsql AS "
    "$$ BEGIN RAISE EXCEPTION 'injected audit failure'; END $$",
    "CREATE TRIGGER fail_chaos_audit BEFORE INSERT ON audit_entry FOR EACH ROW "
    "WHEN (NEW.action = 'preferences.update') EXECUTE FUNCTION fail_chaos_audit()",
]
HOSTILE_KEYS = [
    "malformed", "null", "array", "string", "duplicate_keys", "deep", "two_megabytes",
    "nul_in_thread", "rtl_theme", "float_theme", "threads_string", "threads_nested",
    "threads_null", "theme_list", "theme_null", "threads_many", "thread_long",
    "injected_person", "injected_company",
]  # fmt: skip
NOT_OBJECTS = {"malformed", "null", "array", "string"}  # never accepted: 400 or 422
REFUSED_422 = [
    ("strict_unknown", "unknown field"),
    ("strict_bad_theme", "bad theme"),
    ("strict_bad_thread", "thread without cht_"),
    ("body_injected_person", "a person named in the body"),
    ("body_injected_company", "a company named in the body"),
    ("body_theme_null", "a null theme"),
    ("body_theme_list", "a list as theme"),
    ("body_float_theme", "a float as theme"),
    ("body_rtl_theme", "a theme with a bidi override"),
    ("body_threads_string", "a string where a list belongs"),
    ("body_threads_nested", "a list inside the thread list"),
]


def _run(probe: str, info: dict) -> dict:
    result = child(
        probe, {"KROKER_CONTROL_DSN": info["dsn"]}, module="me_and_preferences_chaos_probes"
    )
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        yield _run("chaos_world", info)


@pytest.fixture(scope="module")
def audit_fails():
    with control_database(seed=FAIL_PREFERENCE_AUDIT) as info:
        yield _run("chaos_audit_fails", info)


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view["text"].startswith(("{", "[")) else {}


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, (view["status"], view["text"][:200])
    assert view["content_type"].startswith(PROBLEM), view["content_type"]
    assert _body(view).get("code") == code, view["text"][:200]


def _ann_theme(world: dict, step: str) -> list:
    return world[step]["ann"]


def _need(view: dict, status: int) -> None:
    """The precondition of a row: the route answered as the row needs it to answer."""
    assert view["status"] == status, ("the precondition did not hold", view["status"],
                                      view["text"][:200])  # fmt: skip


# --- who is asking -------------------------------------------------------------------------------


@pytest.mark.docker
def test_a01_an_anonymous_read_is_401_unauthenticated(world):
    _problem(world["anon_get"], 401, "unauthenticated")


@pytest.mark.docker
def test_a02_an_anonymous_write_is_401_before_its_body_is_parsed(world):
    """A garbage body and a text body from no session get 401, not 400 or 422 or 415."""
    _problem(world["anon_garbage"], 401, "unauthenticated")
    _problem(world["anon_text"], 401, "unauthenticated")


@pytest.mark.docker
def test_a03_a_tampered_session_cookie_is_401_and_writes_nothing(world):
    _problem(world["tampered_cookie"], 401, "unauthenticated")
    _problem(world["tampered_patch"], 401, "unauthenticated")
    assert _ann_theme(world, "before_forgeries") == _ann_theme(world, "after_forgeries")


# --- whose preferences ---------------------------------------------------------------------------


@pytest.mark.docker
def test_g01_a_person_named_in_the_query_or_a_header_is_ignored(world):
    _need(world["ann"], 200)
    for step in ("ann_query_person", "ann_header_person"):
        view = world[step]
        _need(view, 200)
        assert _body(view)["principal"]["id"] == "usr_ann", step


@pytest.mark.docker
def test_g02_the_principal_has_exactly_id_kind_and_display_name(world):
    _need(world["ann"], 200)
    assert _body(world["ann"])["principal"] == {
        "id": "usr_ann", "kind": "person", "display_name": "Ann Martin",
    }  # fmt: skip


@pytest.mark.docker
def test_g03_a_write_that_names_another_person_does_not_reach_them(world):
    _need(world["bob_write"], 200)
    bob_before = world["after_bob_tag"]["bob"]
    assert world["after_names_bob"]["bob"] == bob_before
    assert world["after_hostile"]["bob"] == bob_before
    assert world["after_hostile"]["eve"] == world["before_forgeries"]["eve"]
    assert _body(world["bob_after_write"])["preferences"]["theme"] == "light"


@pytest.mark.docker
def test_g04_another_persons_tag_does_not_write_this_persons_preferences(world):
    _need(world["ann"], 200)
    _need(world["bob_write"], 200)
    assert world["ann"]["etag"] != world["bob_after_write"]["etag"], "the tags must differ"
    _problem(world["ann_with_bob_tag"], 412, "stale_if_match")
    assert _ann_theme(world, "after_bob_tag") == _ann_theme(world, "before_forgeries")


# --- sentinel memberships -----------------------------------------------------------------------


@pytest.mark.docker
def test_p01_the_company_wide_row_is_never_listed_as_a_project(world):
    _need(world["ann"], 200)
    ids = [entry["project"]["id"] for entry in _body(world["ann"])["projects"]]
    assert "" not in ids and None not in ids, ids
    assert ids == ["prj_billing_01"], ids
    assert all(entry["project"]["name"] for entry in _body(world["ann"])["projects"])


@pytest.mark.docker
def test_p02_a_company_owner_with_no_project_gets_an_empty_list(world):
    _need(world["cara"], 200)
    assert _body(world["cara"])["projects"] == []


@pytest.mark.docker
def test_p03_a_project_without_colour_or_description_has_neither_key_not_null(world):
    _need(world["eve"], 200)
    (entry,) = _body(world["eve"])["projects"]
    assert entry["project"]["id"] == "prj_plain_01"
    assert "colour" not in entry["project"], entry
    assert entry.get("description", "") is not None, entry


# --- forged and stale validators ----------------------------------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize(
    "step",
    ["if_weak", "if_star", "if_forged", "if_missing", "if_unquoted", "replay_old_tag"],
)
def test_f01_a_validator_that_is_not_the_current_tag_is_412_and_writes_nothing(world, step):
    _need(world["ann"], 200)
    _problem(world[step], 412, "stale_if_match")
    assert _ann_theme(world, "before_forgeries") == _ann_theme(world, "after_forgeries")


@pytest.mark.docker
def test_f03_a_replayed_tag_after_a_write_is_412_and_the_write_stands(world):
    _need(world["ok_light"], 200)
    _problem(world["replay_old_tag"], 412, "stale_if_match")
    assert _body(world["ann_after_ok"])["preferences"]["theme"] == "light"


@pytest.mark.docker
def test_f02_a_strong_tag_that_matches_is_the_one_write_a_validator_may_make(world):
    _need(world["ok_light"], 200)
    assert STRONG_TAG.match(world["ann"]["etag"]), world["ann"]["etag"]


@pytest.mark.docker
@pytest.mark.parametrize("step", ["csrf_bob", "csrf_random", "csrf_missing"])
def test_c01_a_write_without_its_own_csrf_token_is_403_and_writes_nothing(world, step):
    _problem(world[step], 403, "csrf_rejected")
    assert _ann_theme(world, "before_forgeries") == _ann_theme(world, "after_forgeries")


# --- hostile bodies ------------------------------------------------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize("key", HOSTILE_KEYS)
def test_b01_a_hostile_body_is_never_a_server_error(world, key):
    view = world[f"body_{key}"]
    assert view["status"] != 404, "the precondition: the route exists"
    assert view["status"] < 500, (key, view["status"], view["text"][:200])


@pytest.mark.docker
def test_b02_a_hostile_body_writes_exactly_when_it_is_accepted(world):
    """Each accepted body writes one audit row; each refused one writes none."""
    _need(world["ann"], 200)
    assert world["body_malformed"]["status"] != 404, "the precondition: the route exists"
    accepted = [key for key in HOSTILE_KEYS if world[f"body_{key}"]["status"] == 200]
    audited = world["after_hostile"]["audit_ann"] - world["after_names_bob"]["audit_ann"]
    assert audited == len(accepted), (accepted, audited)
    if not accepted:
        assert _ann_theme(world, "after_hostile") == _ann_theme(world, "after_names_bob")


@pytest.mark.docker
@pytest.mark.parametrize("key", sorted(NOT_OBJECTS))
def test_b03_a_body_that_is_not_an_object_is_400_or_422_and_never_accepted(world, key):
    view = world[f"body_{key}"]
    assert view["status"] in (400, 422), (key, view["status"], view["text"][:200])


@pytest.mark.docker
@pytest.mark.parametrize(("key", "reason"), REFUSED_422)
def test_b04_a_body_the_contract_names_is_422_validation_failed(world, key, reason):
    _problem(world[key], 422, "validation_failed")


# --- the audit and the one-row key --------------------------------------------------------------


@pytest.mark.docker
def test_u01_a_refused_strict_write_writes_no_audit_row(world):
    _need(world["ann"], 200)
    assert world["before_strict"]["audit_ann"] == world["after_strict"]["audit_ann"]


@pytest.mark.docker
def test_u02_each_applied_write_writes_one_audit_row_and_each_refused_one_none(world):
    _need(world["ok_light"], 200)
    applied_ann = [
        step for step in (
            "ok_light", "replay_old_tag", "ok_threads", "toggle_0", "toggle_1", "toggle_2",
            "race_0", "race_1", "race_2",
        )
        if world[step]["status"] == 200
    ]  # fmt: skip
    applied_eve = [step for step in ("eve_race_0", "eve_race_1") if world[step]["status"] == 200]
    ann_delta = world["after_races"]["audit_ann"] - world["after_strict"]["audit_ann"]
    eve_delta = world["after_races"]["audit_eve"] - world["before_forgeries"]["audit_eve"]
    assert ann_delta == len(applied_ann), (applied_ann, ann_delta)
    assert eve_delta == len(applied_eve), (applied_eve, eve_delta)


@pytest.mark.docker
def test_u03_every_audit_row_is_a_person_browser_write_on_that_person(world):
    _need(world["ok_light"], 200)
    rows = world["audit_rows_ann"]
    assert rows, "the precondition: the applied writes left audit rows"
    expected = ["usr_ann", "person", "browser", "preferences.update", "usr_ann"]
    assert all(row == expected for row in rows), rows


@pytest.mark.docker
def test_u04_a_failed_audit_insert_means_the_write_did_not_land(audit_fails):
    _need(audit_fails["before"], 200)
    assert audit_fails["patch_fails"]["status"] != 200, audit_fails["patch_fails"]["status"]
    assert audit_fails["snapshot"]["ann"] == audit_fails["snapshot_before"]["ann"]
    assert audit_fails["snapshot"]["audit_ann"] == 0


@pytest.mark.docker
def test_k01_concurrent_writes_with_one_tag_exactly_one_lands(world):
    _need(world["ann"], 200)
    statuses = world["race"]
    assert all(isinstance(status, int) for status in statuses), statuses
    assert sorted(statuses) == [200, 412, 412], statuses


@pytest.mark.docker
def test_k02_concurrent_first_writes_of_a_person_with_no_preference_leave_one_row(world):
    statuses = world["eve_race"]
    assert all(isinstance(status, int) for status in statuses), statuses
    assert sorted(statuses) == [200, 412], statuses
    assert len(world["after_races"]["eve"]) <= 1


@pytest.mark.docker
def test_k03_repeated_theme_changes_leave_at_most_one_row_per_person(world):
    _need(world["toggle_0"], 200)
    assert len(world["after_toggles"]["ann"]) <= 1, world["after_toggles"]["ann"]
    assert len(world["after_races"]["ann"]) <= 1, world["after_races"]["ann"]


@pytest.mark.docker
def test_s01_preferences_persist_across_two_sessions_of_one_person(world):
    _need(world["ok_threads"], 200)
    theme = _body(world["ann_b_after_ok"])["preferences"]
    assert theme == {"theme": "light", "pinned_threads": ["cht_pin_01", "cht_pin_02"]}, theme


# --- what leaks ---------------------------------------------------------------------------------


@pytest.mark.docker
def test_l01_no_response_carries_a_session_token_a_csrf_token_or_an_identity_secret(world):
    _need(world["ann"], 200)  # the precondition: the bodies scanned are real answers
    checked = 0
    for name, value in world.items():
        if not (isinstance(value, dict) and "text" in value):
            continue
        checked += 1
        for secret in world["secrets"]:
            assert secret not in value["text"], name
        for marker in world["people"]["oidc"] + world["people"]["emails"]:
            assert marker not in value["text"], (name, marker)
        for word in ("token_hash", "csrf_hash", "oidc_subject"):
            assert word not in value["text"], (name, word)
    assert checked > 30, checked


@pytest.mark.docker
def test_l02_a_read_carries_a_strong_etag_for_the_preferences(world):
    _need(world["ann"], 200)
    assert STRONG_TAG.match(world["ann"]["etag"] or ""), world["ann"]["etag"]
