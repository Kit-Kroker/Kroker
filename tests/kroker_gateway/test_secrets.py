"""027 T421: the secret write of the gateway, against a real store (docs/data-model) (FR-CON-011).
Contract: .workspace/tmp/be4/t421/contract.md. PUT /data/v1/secrets/{name}, the name percent-
encoded, through Django's test client in a child interpreter on kroker_gateway's settings; the
secrets zone in a real Postgres, written as the kroker_secrets_login role; tokens signed by the
test key; the ingest service stood in by a local stub that records every audit post
(secrets_kit.py holds all of it). Rows: a (credentials), r (refusals), w (the write and its
answer), m (masking), v (value limits), n (names), x (an audit post that fails), l (the value's
secrecy), i (the import rule). Every row is RED until the secret route exists."""

from __future__ import annotations

import json
from datetime import datetime

import pytest
from board_kit import PLANE, make_keys
from secrets_kit import (
    INVALID_NAMES,
    KEY,
    MASK,
    OWNER,
    IngestAudit,
    closed_url,
    expected_mask,
    opened,
    values,
    vault,
    within_minute,
    world,
)

PROBLEM = "application/problem+json"
FIELDS = {"name", "set_by", "set_at", "masked"}
FIRST = "company/anthropic-key"
pytestmark = pytest.mark.docker


def _ok(view: dict, status: int = 200) -> dict:
    assert view["status"] == status, f"status {view['status']}"
    assert isinstance(view["body"], dict), "the answer is not a JSON object"
    return view["body"]


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, f"status {view['status']}"
    assert view["content_type"].startswith(PROBLEM), view["content_type"]
    assert (view["body"] or {}).get("code") == code, "problem code"


def _unchanged(view: dict) -> None:
    """Nothing stored: the secrets zone, read before and after the request, is the same."""
    assert "before" in view and "after" in view, "the request was not recorded"
    assert view["before"] == view["after"], "the secrets zone changed"


def _audits(world_: dict, name: str) -> list[dict]:
    return [entry for entry in world_["_audits"] if entry["object"] == name]


def _no_audit(world_: dict, name: str) -> None:
    assert _audits(world_, name) == [], "an audit row was posted for a refused write"


def _state(world_: dict) -> dict[str, list]:
    """The secrets zone at the end of the run, by name: [name, set_by, hash, length, envelope]."""
    return {row[0]: row for row in world_["final"]}


@pytest.fixture(scope="module")
def keys():
    return make_keys()


@pytest.fixture(scope="module")
def planted():
    return values()


@pytest.fixture(scope="module")
def ingest(keys):
    with IngestAudit(keys.jwks()) as running:
        yield running


@pytest.fixture(scope="module")
def ingest_down(keys):
    with IngestAudit(keys.jwks(), audit=503) as running:
        yield running


@pytest.fixture(scope="module")
def db():
    with vault() as running:
        yield running


@pytest.fixture(scope="module")
def refusals(db, ingest, keys, planted):
    return world("refusals", db, ingest, keys, planted)


@pytest.fixture(scope="module")
def writes(db, ingest, keys, planted):
    return world("writes", db, ingest, keys, planted)


@pytest.fixture(scope="module")
def limits(db, ingest, keys, planted):
    return world("limits", db, ingest, keys, planted)


@pytest.fixture(scope="module")
def names(db, ingest, keys, planted):
    return world("names", db, ingest, keys, planted)


@pytest.fixture(scope="module")
def down(db, ingest_down, keys, planted):
    return world("audit_failure", db, ingest_down, keys, planted)


@pytest.fixture(scope="module")
def unreachable(db, ingest, keys, planted):
    return world("audit_failure", db, ingest, keys, planted, url=closed_url())


# --- credentials and refusals: nothing is stored, nothing is audited -----------------------------


def test_a01_a_request_with_no_bearer_is_401_and_stores_nothing(refusals):
    _problem(refusals["anon"], 401, "unauthenticated")
    _unchanged(refusals["anon"])
    _no_audit(refusals, "company/anon-key")


def test_a02_the_ingest_plane_token_is_not_a_gateway_token(refusals):
    _problem(refusals["plane"], 401, "unauthenticated")
    _unchanged(refusals["plane"])
    _no_audit(refusals, "company/plane-key")


def test_a03_an_expired_gateway_token_is_401(refusals):
    _problem(refusals["expired"], 401, "unauthenticated")
    _unchanged(refusals["expired"])
    _no_audit(refusals, "company/expired-key")


def test_r01_a_member_who_is_not_the_company_owner_is_403_scope_missing(refusals):
    _problem(refusals["member"], 403, "scope_missing")
    _unchanged(refusals["member"])
    _no_audit(refusals, "company/member-key")


def test_r02_a_project_name_does_not_open_connection_manage_to_a_project_lead(refusals):
    _problem(refusals["member_project"], 403, "scope_missing")
    _unchanged(refusals["member_project"])
    _no_audit(refusals, "project/prj_billing_01/member-key")


def test_r03_an_agent_session_is_403_not_a_person(refusals):
    _problem(refusals["agent"], 403, "not_a_person")
    _unchanged(refusals["agent"])
    _no_audit(refusals, "company/agent-key")


def test_r04_an_agent_session_that_is_company_owner_is_403_not_a_person(refusals):
    _problem(refusals["agent_owner"], 403, "not_a_person")
    _unchanged(refusals["agent_owner"])
    _no_audit(refusals, "company/agent-owner-key")


# --- the write and its answer --------------------------------------------------------------------


def test_w01_the_owner_writes_a_company_secret_and_gets_its_metadata_only(writes):
    view = writes["w_company"]
    body = _ok(view)
    assert set(body) == FIELDS, "the answer carries metadata only, no value"
    assert body["name"] == FIRST, "the percent-encoded name is read back decoded"
    assert body["set_by"] == OWNER, "set_by is the principal id of the person"
    assert within_minute(body["set_at"], writes["_started"]), "set_at is when it was written"
    assert FIRST not in {row[0] for row in view["before"]}
    assert OWNER in {row[1] for row in view["after"] if row[0] == FIRST}


def test_w02_each_write_posts_one_audit_row_for_its_person_before_it_is_stored(writes):
    audits = _audits(writes, FIRST)
    assert len(audits) == 2, "the first write and its rotation are two audit rows"
    for entry in audits:
        assert entry["channel"] == "gateway"
        assert entry["action"] == "secret.set"
        assert entry["principal"]["id"] == OWNER
        assert entry["principal"]["kind"] == "person"
        assert entry["project"] is None, "a company secret names no project"
        assert within_minute(entry["at"], writes["_started"])


def test_w03_the_stored_row_is_an_envelope_that_opens_to_the_latest_value(writes, planted):
    row = _state(writes)[FIRST]
    blob = bytes.fromhex(row[4])
    assert planted["b"].encode("utf-8") not in blob, "the row holds the value in the clear"
    assert row[1] == OWNER
    assert opened(blob, FIRST) == planted["b"]


def test_w04_a_second_write_rotates_the_value_and_keeps_one_row(writes, planted):
    view = writes["w_rotate"]
    body = _ok(view)
    assert body["name"] == FIRST
    assert body["masked"] == expected_mask(planted["b"])
    assert sum(1 for row in view["after"] if row[0] == FIRST) == 1, "one row per name"
    first = datetime.fromisoformat(_ok(writes["w_company"])["set_at"])
    assert datetime.fromisoformat(body["set_at"]) >= first, "set_at moves forward on rotation"


def test_w05_a_project_secret_is_audited_with_its_project(writes):
    body = _ok(writes["w_project"])
    name = "project/prj_billing_01/deploy-key"
    assert body["name"] == name
    audits = _audits(writes, name)
    assert len(audits) == 1
    assert audits[0]["project"] == "prj_billing_01", "the project is the one in the name"


# --- masking -------------------------------------------------------------------------------------


def test_m01_a_value_under_twelve_characters_is_masked_to_the_mask_alone(writes, planted):
    assert len(planted["eleven"]) == 11
    assert _ok(writes["w_project"])["masked"] == MASK


def test_m02_a_value_of_twelve_characters_shows_its_last_four(writes, planted):
    assert _ok(writes["w_twelve"])["masked"] == expected_mask(planted["twelve"])


# --- value limits: 1 to 65536 UTF-8 bytes, and text only ----------------------------------------


def test_v01_the_largest_value_of_65536_bytes_is_accepted(limits, planted):
    assert _ok(limits["l_max"])["masked"] == expected_mask(planted["max"])


def test_v02_a_value_one_byte_over_the_limit_is_422_and_stores_nothing(limits):
    _problem(limits["l_over"], 422, "validation_failed")
    _unchanged(limits["l_over"])
    _no_audit(limits, "company/over-key")


def test_v03_the_limit_counts_utf8_bytes_not_characters(limits, planted):
    body = _ok(limits["l_euro_max"])
    assert body["masked"] == expected_mask(planted["euro_max"])


def test_v04_more_than_the_byte_limit_is_422_though_under_the_character_count(limits):
    _problem(limits["l_euro_over"], 422, "validation_failed")
    _unchanged(limits["l_euro_over"])
    _no_audit(limits, "company/euro-over-key")


def test_v05_an_empty_value_is_422(limits):
    _problem(limits["l_empty"], 422, "validation_failed")
    _unchanged(limits["l_empty"])
    _no_audit(limits, "company/empty-key")


@pytest.mark.parametrize(
    ("label", "name"),
    [("l_missing", "company/missing-key"), ("l_int", "company/int-key"),
     ("l_extra", "company/extra-key")],
)  # fmt: skip
def test_v06_a_body_without_one_text_value_is_422(limits, label, name):
    _problem(limits[label], 422, "validation_failed")
    _unchanged(limits[label])
    _no_audit(limits, name)


def test_v07_a_lone_surrogate_is_not_text_utf8_can_encode_and_is_422(limits):
    _problem(limits["l_surrogate"], 422, "validation_failed")
    _unchanged(limits["l_surrogate"])
    _no_audit(limits, "company/surrogate-key")


# --- names: the two shapes, and nothing else -----------------------------------------------------


@pytest.mark.parametrize("index", range(len(INVALID_NAMES)))
def test_n01_a_name_outside_the_two_shapes_is_422_and_stores_nothing(names, index):
    name = INVALID_NAMES[index]
    _problem(names[f"bad_name_{index}"], 422, "validation_failed")
    _unchanged(names[f"bad_name_{index}"])
    _no_audit(names, name)


def test_n02_a_body_that_is_not_json_is_a_4xx_problem_and_stores_nothing(names):
    view = names["malformed"]
    assert 400 <= view["status"] < 500, f"status {view['status']}"
    assert view["content_type"].startswith(PROBLEM)
    _unchanged(view)


# --- an audit post that fails: nothing is stored ------------------------------------------------


def test_x01_an_audit_post_that_fails_is_a_5xx_and_the_value_is_not_stored(down, planted):
    view = down["down_put"]
    assert 500 <= view["status"] < 600, f"status {view['status']}"
    _unchanged(view)
    assert _audits(down, "company/audited-down-key"), "the audit was posted before the store"
    assert planted["down"] not in view["text"], "the value is in the answer"


def test_x02_an_ingest_that_cannot_be_reached_stores_nothing(unreachable, planted):
    view = unreachable["down_put"]
    assert view["status"] == 401 or view["status"] >= 500, view  # no keys either: 401
    _unchanged(view)
    assert planted["down"] not in view["text"], "the value is in the answer"


# --- the value's secrecy: no response, audit row or log record holds it ---------------------------


def test_l01_no_run_puts_a_value_into_a_response_an_audit_row_or_a_log_record(
    refusals, writes, limits, names, down, unreachable, planted
):
    _ok(writes["w_company"])  # the precondition: a value was written, so it could leak
    for run in (refusals, writes, limits, names, down, unreachable):
        seen = json.dumps(run, ensure_ascii=False, default=str) + json.dumps(
            run["_audits"], ensure_ascii=False
        )
        for name, value in {**planted, "install key": KEY, "ingest token": PLANE}.items():
            assert value not in seen, f"the value {name} appears in a run's output"


# --- the import rule ----------------------------------------------------------------------------


def test_i01_the_gateway_loads_no_kroker_server_module_for_a_secret_write(writes):
    _ok(writes["w_company"])  # the precondition: the route answered
    assert writes["imports"] == []
