"""027 T412 chaos: adversarial rows for the company, people, members and invites routes, and for
invite acceptance at sign-in (AS-ID-08). The contract is .workspace/tmp/be4/t412/contract.md and
api/control-plane/paths/projects.yaml.

The rows run in child interpreters (projects_chaos_probes) against a migrated control store,
through Django's test client, with real HTTP semantics. The race rows use real threads, each on its
own database connection. The acceptance rows complete a real OIDC sign-in against the stub.

Assumptions, pinned where they are used: "newest invite" is the one with the later expires_at (every
invite lives 14 days from its creation, so that is the later creation); an unknown field or a
malformed body is 400 or 422; a request without an Idempotency-Key is not a 5xx.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from projects_kit import Stub, control_database, oidc_env

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SRC = REPO / "src"
KIT = HERE.parent
IDENTITY = KIT / "identity"
CLIENT = "kroker-test-console"
BILLING, SEARCH = "prj_billing_01", "prj_search_01"
ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH")
ALLOWED_PERSON_KEYS = {"id", "email", "display_name", "title", "projects"}
HOSTILE = [
    "cursor_nul", "cursor_long", "limit_text", "limit_negative", "limit_huge", "limit_exponent",
]  # fmt: skip


def _child(probe: str, env: dict[str, str]) -> dict[str, Any]:
    """Run `chaos_world` or `accept_chaos` in an interpreter of its own; its last JSON line."""
    command = (
        f"import projects_chaos_probes as probes; probes._setup(); probes.{probe}(); probes._emit()"
    )
    environment = {k: v for k, v in os.environ.items() if not k.startswith(ENV_BLOCK)}
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE), str(IDENTITY), str(KIT)])
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_server.settings.dev"
    environment.update(env)
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO, env=environment, capture_output=True, text=True, check=False, timeout=300,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])


@pytest.fixture(scope="module")
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        env = {"KROKER_CONTROL_DSN": info["dsn"], "KROKER_COMPANY_ID": "company"}
        result = _child("chaos_world", env)
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def control(stub):
    """The positive control: a verified sign-in with a matching invite must accept it."""
    spec = _spec([_invite("inv_control", "developer", email="new.dev@example.test")])
    return _accept(stub, spec, email="new.dev@example.test")


def _accept(stub: Stub, spec: dict, *, email: str, verified: Any = True) -> dict[str, Any]:
    """One sign-in as `email`, with the claim `email_verified` set to `verified`, against a fresh
    store seeded with `spec`."""
    stub.subject, stub.email = spec["subject"], email
    stub.claim_overrides = {"email_verified": verified}
    with control_database() as info:
        env = {**oidc_env(stub, dsn=info["dsn"]), "T412C_SCENARIO": json.dumps(spec)}
        result = _child("accept_chaos", env)
    assert "crash" not in result, result["crash"]
    return result


def _spec(invites: list[dict], **extra: Any) -> dict[str, Any]:
    return {"subject": "sub-new", "projects": [BILLING, SEARCH], "invites": invites, **extra}


def _invite(invite_id: str, role: str, *, email: str, days: int = 12, **extra: Any) -> dict:
    return {"id": invite_id, "project": BILLING, "role": role, "email": email, "days": days,
            **extra}  # fmt: skip


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view["text"].startswith(("{", "[")) else {}


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, (view["status"], view["text"][:200])
    assert view["content_type"].startswith("application/problem+json"), view["content_type"]
    assert _body(view).get("code") == code, view["text"][:200]


def _need(view: dict, status: int) -> None:
    """The row's precondition: the route answered as the row needs it to answer."""
    assert view["status"] == status, ("the precondition did not hold", view["status"],
                                      view["text"][:200])  # fmt: skip


def _ids(view: dict) -> set[str]:
    return {item["id"] for item in _body(view)["items"]}


def _pairs(item: dict) -> set[tuple[str, str]]:
    return {(entry["project"]["id"], entry["role"]) for entry in item["projects"]}


def _person(view: dict, person: str) -> dict:
    return next(item for item in _body(view)["items"] if item["id"] == person)


# --- anonymous: 401 first ------------------------------------------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize("step", ["anon_company", "anon_people"])
def test_a01_an_anonymous_read_is_401_unauthenticated(world, step):
    _problem(world[step], 401, "unauthenticated")


@pytest.mark.docker
@pytest.mark.parametrize("step", ["anon_patch_company", "anon_invite", "anon_remove"])
def test_a02_an_anonymous_write_is_401_before_its_body_or_its_rights(world, step):
    _problem(world[step], 401, "unauthenticated")


# --- privilege escalation ------------------------------------------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize(
    "step", ["bob_invites_owner", "ann_invites_owner", "ann_invites_owner_search", "cara_invites"]
)
def test_b01_nobody_below_a_project_owner_invites_an_owner_or_at_all(world, step):
    _problem(world[step], 403, "scope_missing")


@pytest.mark.docker
def test_b02_a_stranger_to_the_project_is_404_not_403(world):
    _problem(world["dan_invites_billing"], 404, "not_found")


@pytest.mark.docker
@pytest.mark.parametrize("step", ["ann_removes_olga", "bob_removes_ann"])
def test_b03_a_tech_lead_or_developer_cannot_remove_an_owner_or_a_peer(world, step):
    _problem(world[step], 403, "scope_missing")


@pytest.mark.docker
@pytest.mark.parametrize(
    "step",
    ["olga_removes_company_row", "olga_removes_search_member", "olga_removes_search_via_search"],
)  # fmt: skip
def test_b04_a_removal_of_another_project_or_the_company_row_is_404(world, step):
    _problem(world[step], 404, "not_found")


@pytest.mark.docker
@pytest.mark.parametrize("step", ["patch_company_bob", "patch_company_ann", "patch_company_olga"])
def test_b05_only_the_company_owner_renames_the_company(world, step):
    _need(world["company_bob"], 200)  # the tag they sent was the current one
    _problem(world[step], 403, "scope_missing")


@pytest.mark.docker
def test_b08_a_tech_lead_cannot_change_the_licence(world):
    _need(world["company_bob"], 200)
    _problem(world["patch_licence_ann"], 403, "scope_missing")


@pytest.mark.docker
def test_b06_no_refused_escalation_writes_a_row(world):
    _need(world["company_bob"], 200)
    assert world["before_escalation"] == world["after_escalation"]


@pytest.mark.docker
def test_b07_the_owner_rows_are_only_the_two_that_were_seeded(world):
    _need(world["company_bob"], 200)
    owners = [row for row in world["after_escalation"]["memberships"] if row[3] == "owner"]
    assert owners == [["mbr_olga_b", "usr_olga", BILLING, "owner"],
                      ["mbr_owen_co", "usr_owen", "", "owner"]], owners  # fmt: skip


# --- cross-project leakage ------------------------------------------------------------------------


@pytest.mark.docker
def test_c01_a_developer_sees_only_the_people_of_their_project_and_their_projects(world):
    _need(world["people_bob"], 200)
    assert _ids(world["people_bob"]) == {"usr_ann", "usr_bob", "usr_olga"}
    # Ann is in Search as well; Bob sees her Billing role and never her Search one
    assert _pairs(_person(world["people_bob"], "usr_ann")) == {(BILLING, "tech_lead")}


@pytest.mark.docker
def test_c02_a_viewer_of_search_does_not_see_anothers_billing_row(world):
    _need(world["people_cara"], 200)
    assert _ids(world["people_cara"]) == {"usr_ann", "usr_cara"}
    assert _pairs(_person(world["people_cara"], "usr_ann")) == {(SEARCH, "developer")}


@pytest.mark.docker
def test_c03_a_company_owner_sees_everyone_and_owns_no_project_entry(world):
    _need(world["people_owen"], 200)
    assert _ids(world["people_owen"]) == {
        "usr_owen",
        "usr_ann",
        "usr_bob",
        "usr_cara",
        "usr_dan",
        "usr_olga",
    }  # the company Owner sees every person, the one with no project too
    assert _pairs(_person(world["people_owen"], "usr_owen")) == set()
    assert all(
        entry["project"]["id"]
        for item in _body(world["people_owen"])["items"]
        for entry in item["projects"]
    )  # no entry names the company-wide row


@pytest.mark.docker
def test_c10_a_people_cursor_from_the_company_owner_reveals_no_one_to_a_developer(world):
    assert world["people_owen_page1"]["status"] == 200, "the precondition: the owner's page"
    view = world["people_cursor_on_bob"]
    assert view["status"] != 404, "the precondition: the route exists"
    assert view["status"] in (200, 422), (view["status"], view["text"][:200])
    if view["status"] == 200:
        assert _ids(view) <= {"usr_ann", "usr_bob", "usr_olga"}, _ids(view)


@pytest.mark.docker
def test_c04_a_person_with_no_membership_is_403_and_sees_no_name(world):
    _problem(world["people_dan"], 403, "scope_missing")
    assert (
        "Martin" not in world["people_dan"]["text"]
        and "@example" not in world["people_dan"]["text"]
    )


@pytest.mark.docker
def test_c05_a_person_listing_has_only_the_contracted_fields(world):
    _need(world["people_owen"], 200)
    for item in _body(world["people_owen"])["items"]:
        assert set(item) <= ALLOWED_PERSON_KEYS, item


@pytest.mark.docker
def test_c06_a_foreign_or_unknown_project_is_the_same_404(world):
    foreign, unknown = world["members_search_bob"], world["members_unknown_owen"]
    _problem(foreign, 404, "not_found")
    _problem(unknown, 404, "not_found")
    assert foreign["content_type"] == unknown["content_type"]
    assert "Search" not in foreign["text"] and "cara" not in foreign["text"]


@pytest.mark.docker
def test_c07_a_members_page_of_billing_never_lists_the_company_row_or_search(world):
    _need(world["members_billing_olga"], 200)
    text = world["members_billing_olga"]["text"]
    assert "mbr_owen_co" not in text and "mbr_ann_s" not in text and "mbr_cara_s" not in text


@pytest.mark.docker
def test_c08_a_search_cursor_replayed_on_billing_reveals_no_search_member(world):
    view = world["replay_search_cursor_on_billing"]
    assert view["status"] != 404, "the precondition: the route exists"
    assert view["status"] in (200, 422), (view["status"], view["text"][:200])
    assert "mbr_cara_s" not in view["text"] and "mbr_ann_s" not in view["text"]


@pytest.mark.docker
def test_c09_a_removal_takes_effect_on_the_next_request(world):
    _problem(world["cara_after_removal_members"], 404, "not_found")
    _problem(world["cara_after_removal_people"], 403, "scope_missing")
    _problem(world["cara_after_removal_company"], 403, "scope_missing")


# --- the company ---------------------------------------------------------------------------------


@pytest.mark.docker
def test_d01_a_project_member_reads_the_company_and_a_stranger_is_403(world):
    _need(world["company_bob"], 200)
    assert set(_body(world["company_bob"])) == {"id", "name", "licence_ref"}
    assert world["company_bob"]["etag"], "a read carries the tag"
    _problem(world["company_dan"], 403, "scope_missing")


@pytest.mark.docker
@pytest.mark.parametrize(
    ("step", "code"),
    [("company_stale", "stale_if_match"), ("company_no_tag", "stale_if_match"),
     ("company_weak", "stale_if_match"), ("company_replay_old_tag", "stale_if_match")],
)  # fmt: skip
def test_d02_a_missing_stale_or_weak_tag_is_412_and_nothing_is_written(world, step, code):
    _need(world["company_ok"], 200)
    _problem(world[step], 412, code)
    assert (
        world["before_company_forgeries"]["company"] == world["after_company_forgeries"]["company"]
    )


@pytest.mark.docker
def test_d03_a_company_write_without_its_csrf_token_is_403(world):
    _problem(world["company_no_csrf"], 403, "csrf_rejected")


@pytest.mark.docker
def test_d04_an_empty_name_is_422_validation_failed(world):
    _need(world["company_ok"], 200)
    _problem(world["company_empty_name"], 422, "validation_failed")


@pytest.mark.docker
@pytest.mark.parametrize("step", ["company_unknown_field", "company_nul_name", "company_long_name"])
def test_d05_a_hostile_company_body_is_never_a_server_error_or_an_id_change(world, step):
    _need(world["company_ok"], 200)
    view = world[step]
    assert view["status"] < 500, (step, view["status"], view["text"][:200])
    assert world["after_company_forgeries"]["company"][0] != "Hijacked"
    if step == "company_unknown_field":
        assert view["status"] != 200, "an id in the body is not a field of the company"


@pytest.mark.docker
def test_d06_a_current_tag_renames_the_company_and_the_old_tag_is_then_stale(world):
    _need(world["company_ok"], 200)
    assert (
        world["company_ok"]["etag"] and world["company_ok"]["etag"] != world["company_bob"]["etag"]
    )
    assert _body(world["company_after"])["name"] == "Kroker Labs"


# --- invites: idempotency, case, role ---------------------------------------------------------


@pytest.mark.docker
def test_e01_an_invite_is_201_with_the_contracted_shape(world):
    _need(world["invite_new"], 201)
    body = _body(world["invite_new"])
    assert body["id"].startswith("inv_") and body["project_id"] == BILLING, body
    assert body["role"] == "developer" and body["accepted_at"] is None, body
    expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    lifetime = expires - datetime.now(UTC)
    assert timedelta(days=13) < lifetime < timedelta(days=15), lifetime


@pytest.mark.docker
def test_e02_the_same_key_and_body_give_the_same_invite(world):
    _need(world["invite_new"], 201)
    assert world["invite_replay"]["status"] in (200, 201), world["invite_replay"]["status"]
    assert _body(world["invite_replay"])["id"] == _body(world["invite_new"])["id"]


@pytest.mark.docker
@pytest.mark.parametrize("step", ["invite_key_other_role", "invite_key_other_email"])
def test_e03_a_reused_key_with_another_body_is_409_and_makes_no_invite(world, step):
    _need(world["invite_new"], 201)
    _problem(world[step], 409, "idempotency_mismatch")
    newbie = [row for row in world["after_races"]["invites"] if row[3] == "newbie@example.test"]
    assert len(newbie) == 1, newbie


@pytest.mark.docker
@pytest.mark.parametrize("step", ["invite_member_upper", "invite_member_mixed"])
def test_e04_an_existing_member_by_any_case_is_409_already_member(world, step):
    _problem(world[step], 409, "already_member")


@pytest.mark.docker
def test_e05_an_unknown_role_is_422_validation_failed(world):
    _problem(world["invite_unknown_role"], 422, "validation_failed")


@pytest.mark.docker
def test_e06_an_invite_without_its_csrf_token_is_403_and_makes_no_row(world):
    _problem(world["invite_no_csrf"], 403, "csrf_rejected")
    assert not [row for row in world["after_races"]["invites"] if row[3] == "nocsrf@example.test"]


@pytest.mark.docker
@pytest.mark.parametrize("step", ["invite_hostile_email", "invite_raw_garbage", "invite_no_key"])
def test_e07_a_hostile_invite_body_is_never_a_server_error(world, step):
    assert world[step]["status"] != 404, "the precondition: the route exists"
    assert world[step]["status"] < 500, (step, world[step]["status"], world[step]["text"][:200])


@pytest.mark.docker
def test_e08_five_identical_invites_at_once_leave_one_invite(world):
    statuses = [view.get("status") for view in world["race_invite"]]
    assert all(isinstance(status, int) and status < 500 for status in statuses), statuses
    assert len(world["race_invite"]) == 5
    ids = {_body(view)["id"] for view in world["race_invite"]}
    assert len(ids) == 1, ids  # the same key and body give the same invite
    rows = [row for row in world["after_races"]["invites"] if row[3] == "race@example.test"]
    assert len(rows) == 1, rows


@pytest.mark.docker
def test_e09_concurrent_company_renames_with_one_tag_exactly_one_lands(world):
    statuses = sorted(view.get("status") for view in world["race_company"])
    assert statuses == [200, 412], statuses


@pytest.mark.docker
def test_e10_concurrent_removals_of_one_member_remove_it_once(world):
    statuses = sorted(view.get("status") for view in world["race_remove"])
    assert statuses == [204, 404], statuses


@pytest.mark.docker
def test_e11_no_invite_or_removal_writes_a_join_audit_row(world):
    _need(world["invite_new"], 201)
    assert world["joins_after_races"] == 0


# --- hostile queries -----------------------------------------------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize("name", HOSTILE)
def test_h01_a_hostile_people_query_is_never_a_server_error(world, name):
    view = world[f"hostile_people_{name}"]
    assert view["status"] < 500 and view["status"] != 404, (name, view["status"])


@pytest.mark.docker
@pytest.mark.parametrize("name", HOSTILE)
def test_h02_a_hostile_members_query_is_never_a_server_error(world, name):
    view = world[f"hostile_members_{name}"]
    assert view["status"] < 500 and view["status"] != 404, (name, view["status"])


# --- invite acceptance at sign-in ---------------------------------------------------------------


@pytest.mark.docker
def test_g01_a_verified_email_in_another_case_accepts_the_invite(stub):
    result = _accept(stub, _spec([_invite("inv_c1", "developer", email="new.dev@example.test")]),
                     email="New.Dev@Example.TEST")  # fmt: skip
    assert result["signed_in"] is True
    assert [r for r in result["memberships"] if r[2] == BILLING and r[3] == "developer"]
    assert [i for i in result["invites"] if i[0] == "inv_c1" and i[4] is True]
    assert result["joins"] == 1


@pytest.mark.docker
def test_g02_an_unverified_email_accepts_nothing_and_still_signs_in(stub, control):
    assert control["joins"] == 1, "the precondition: a verified invite is accepted"
    result = _accept(stub, _spec([_invite("inv_u1", "developer", email="new.dev@example.test")]),
                     email="new.dev@example.test", verified=False)  # fmt: skip
    assert result["signed_in"] is True
    assert not [r for r in result["memberships"] if r[2] == BILLING]
    assert [i for i in result["invites"] if i[0] == "inv_u1" and i[4] is False]
    assert result["joins"] == 0


@pytest.mark.docker
@pytest.mark.parametrize(
    "claim",
    ["new.dev@example.test.attacker.test", "new.dev+x@example.test", " new.dev@example.test",
     "new.devs@example.test"],
)  # fmt: skip
def test_g03_a_lookalike_verified_email_takes_no_invite(stub, control, claim):
    assert control["joins"] == 1, "the precondition: a verified invite is accepted"
    result = _accept(stub, _spec([_invite("inv_l1", "developer", email="new.dev@example.test")]),
                     email=claim)  # fmt: skip
    assert not [r for r in result["memberships"] if r[2] == BILLING], claim
    assert [i for i in result["invites"] if i[0] == "inv_l1" and i[4] is False]


@pytest.mark.docker
def test_g04_an_expired_invite_is_not_accepted(stub, control):
    assert control["joins"] == 1, "the precondition: a verified invite is accepted"
    result = _accept(stub, _spec([_invite("inv_x1", "developer", email="new.dev@example.test",
                                          days=-1)]), email="new.dev@example.test")  # fmt: skip
    assert not [r for r in result["memberships"] if r[2] == BILLING]
    assert result["joins"] == 0


@pytest.mark.docker
def test_g05_an_accepted_invite_is_not_taken_again(stub, control):
    assert control["joins"] == 1, "the precondition: a verified invite is accepted"
    spec = _spec([_invite("inv_a1", "developer", email="new.dev@example.test", accepted=True)])
    result = _accept(stub, spec, email="new.dev@example.test")
    assert not [r for r in result["memberships"] if r[2] == BILLING]
    assert result["joins"] == 0


@pytest.mark.docker
def test_g06_an_existing_membership_keeps_its_role_when_the_invite_names_a_higher_one(stub):
    """The privilege row: a developer's invite to owner must not raise their role."""
    spec = _spec(
        [_invite("inv_p1", "owner", email="new.dev@example.test")],
        person="usr_new", subject="sub-new", email="new.dev@example.test",
        memberships=[[BILLING, "developer"]],
    )  # fmt: skip
    result = _accept(stub, spec, email="new.dev@example.test")
    roles = [r[3] for r in result["memberships"] if r[2] == BILLING]
    assert roles == ["developer"], roles
    assert [i for i in result["invites"] if i[0] == "inv_p1" and i[4] is True]


@pytest.mark.docker
def test_g07_several_invites_for_one_project_leave_one_membership_with_the_newest_role(stub):
    spec = _spec([
        _invite("inv_old", "tech_lead", email="new.dev@example.test", days=2),
        _invite("inv_new", "developer", email="new.dev@example.test", days=12),
    ])  # fmt: skip
    result = _accept(stub, spec, email="new.dev@example.test")
    roles = [r[3] for r in result["memberships"] if r[2] == BILLING]
    assert roles == ["developer"], roles


@pytest.mark.docker
def test_g08_a_sign_in_with_no_invite_succeeds_and_joins_nothing(stub, control):
    assert control["joins"] == 1, "the precondition: a verified invite is accepted"
    result = _accept(stub, _spec([]), email="nobody@example.test")
    assert result["signed_in"] is True and result["joins"] == 0


@pytest.mark.docker
@pytest.mark.parametrize("verified", ["false", None], ids=["string-false", "missing"])
def test_g10_an_email_not_verified_by_a_true_claim_takes_no_invite(stub, control, verified):
    """A string "false" is truthy to a careless check; a missing claim is not a verified email."""
    assert control["joins"] == 1, "the precondition: a verified invite is accepted"
    spec = _spec([_invite("inv_t1", "developer", email="new.dev@example.test")])
    result = _accept(stub, spec, email="new.dev@example.test", verified=verified)
    assert result["signed_in"] is True
    assert not [r for r in result["memberships"] if r[2] == BILLING], verified
    assert [i for i in result["invites"] if i[0] == "inv_t1" and i[4] is False]
