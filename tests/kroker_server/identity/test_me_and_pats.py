"""027 T410b (CR-P3-07, part 2): personal access tokens, the happy path. The contract is
.workspace/tmp/be4/t410b/contract.md (items 1, 2, 3, 7 here; items 4-6 are another part) and
api/control-plane/paths/identity.yaml (/me/pats, /me/pats/{pat_id}).

The rows run in a child interpreter (pats_probes.pats_world) against a migrated control store,
through Django's test client, with real HTTP semantics: the Authorization header, the Idempotency-
Key, the cookie and the CSRF token. The probe keeps every secret in its own process; these rows see
only the shape of a secret and the hash of the one stored, never the secret itself.

Assumptions this file makes where the contract is silent, each pinned where it is used: a revoked
token stays in the list with its revoked_at set; the audit row of a revoke has the pat's id as its
object; the audit row of a preference change has the person's id as its object (me_probes).

Every row is docker-marked and RED until the three routes, the bearer sign-in and the migration
0002 exist. The migration's column row runs the real migration job (control_database).
"""

from __future__ import annotations

import json

import pytest
from sign_in_kit import child, control_database

BILLING, SEARCH = "prj_billing_01", "prj_search_01"
PERSON_ANN = "usr_ann"

pytestmark = pytest.mark.docker


def _run(probe: str, info: dict) -> dict:
    result = child(probe, {"KROKER_CONTROL_DSN": info["dsn"]}, module="pats_probes")
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        yield _run("pats_world", info)


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict):
    return json.loads(view["text"]) if view.get("text") else None


def _status(view: dict, expected: int) -> None:
    assert view.get("status") == expected, {key: view.get(key) for key in ("status", "text")}


def _items(view: dict) -> list[dict]:
    _status(view, 200)
    return _body(view)["items"]


def _audit(world: dict, **match) -> list[dict]:
    return [row for row in world["audit"] if all(row.get(k) == v for k, v in match.items())]


# --- item 2: create -------------------------------------------------------------------------------


@pytest.mark.docker
def test_a01_create_is_201_and_returns_a_pat_id_and_a_kpat_secret_of_256_bits(world):
    created = world["create"]
    _status(created, 201)
    assert _body(created)["id"].startswith("pat_"), created
    assert created["secret_shape"] == {"prefix": True, "entropy_bytes": 32}, created["secret_shape"]


@pytest.mark.docker
def test_a02_the_created_record_has_the_contract_fields_and_no_secret_and_no_hash(world):
    body = _body(world["create"])
    for field in ("id", "name", "project_scope", "decision_scope", "expires_at", "created_at"):
        assert field in body, sorted(body)
    assert body["name"] == "ci", body
    assert body["project_scope"] == [BILLING], body
    assert body["decision_scope"] is False, body
    assert body["revoked_at"] is None and body["last_used_at"] is None, body
    for leaked in ("secret", "token_hash", "company_id", "person"):
        assert leaked not in body, f"the create answer carries {leaked!r}"


@pytest.mark.docker
def test_a03_only_the_sha256_of_the_secret_is_stored_and_the_secret_is_not_in_the_row(world):
    assert world["row_ci_hash_is_sha256_of_secret"] is True, world["row_ci"]
    assert world["row_ci_text_holds_secret"] is False


@pytest.mark.docker
def test_a04_the_stored_row_has_the_name_and_created_at_it_was_made_with(world):
    row = world["row_ci"]
    assert "raised" not in row, row
    assert row["name"] == "ci", row
    assert row["created_at"] is not None, row
    assert row["project_scope"] == [BILLING], row
    assert row["last_used_at"] is None, row


@pytest.mark.docker
def test_a05_the_same_key_and_body_replayed_is_201_with_the_same_id_and_a_fresh_secret(world):
    _status(world["replay"], 201)
    assert world["replay_same_id"] is True, world["replay"]
    assert world["replay_secret_differs"] is True


@pytest.mark.docker
def test_a06_the_replayed_secret_is_the_only_one_that_works_and_the_old_one_is_401(world):
    _status(world["old_secret_me"], 401)
    _status(world["new_secret_me"], 200)


# --- item 2: list ---------------------------------------------------------------------------------


@pytest.mark.docker
def test_b01_list_is_200_newest_first_and_holds_the_callers_own_tokens_only(world):
    ids = [item["id"] for item in _items(world["list"])]
    assert ids == [world["ids"]["laptop"], world["ids"]["ci"]], ids
    assert world["ids"]["bob"] not in ids, ids


@pytest.mark.docker
def test_b02_a_listed_token_carries_no_secret_and_no_hash(world):
    for item in _items(world["list"]):
        assert "secret" not in item and "token_hash" not in item, sorted(item)
    assert world["list_text_holds_no_secret"] is True


@pytest.mark.docker
def test_b03_another_persons_list_holds_only_that_persons_token(world):
    ids = [item["id"] for item in _items(world["bob_list"])]
    assert ids == [world["ids"]["bob"]], ids


# --- item 3: bearer sign-in -----------------------------------------------------------------------


@pytest.mark.docker
def test_c01_a_bearer_token_reads_me_as_its_owner(world):
    _status(world["bearer_me"], 200)
    assert PERSON_ANN in world["bearer_me"]["text"], world["bearer_me"]["text"][:200]


@pytest.mark.docker
def test_c02_a_bearer_token_lists_its_owners_tokens(world):
    ids = [item["id"] for item in _items(world["bearer_list"])]
    assert world["ids"]["ci"] in ids, ids


@pytest.mark.docker
def test_c03_a_bearer_call_sets_last_used_at(world):
    assert world["last_used_before_bearer"] is None, world["last_used_before_bearer"]
    assert world["last_used_after_bearer"] is not None, world["last_used_after_bearer"]


@pytest.mark.docker
def test_c04_a_write_with_a_bearer_token_needs_no_csrf_token(world):
    _status(world["bearer_patch"], 200)


@pytest.mark.docker
def test_c05_a_write_made_with_a_token_is_audited_with_channel_token(world):
    rows = _audit(world, action="preferences.update", channel="token")
    assert rows, world["audit"]
    assert rows[-1]["object"] == PERSON_ANN, rows[-1]


# --- item 2 and 7: revoke -------------------------------------------------------------------------


@pytest.mark.docker
def test_e01_revoke_by_bearer_is_204(world):
    _status(world["bearer_revoke"], 204)


@pytest.mark.docker
def test_e02_a_bearer_token_revoked_by_bearer_is_401(world):
    assert world["secrets_issued"] is True, "no token was issued, so none was revoked"
    _status(world["laptop_secret_me"], 401)


@pytest.mark.docker
def test_e03_revoke_by_session_is_204_and_repeating_it_is_204(world):
    _status(world["revoke"], 204)
    _status(world["revoke_again"], 204)


@pytest.mark.docker
def test_e04_a_revoked_token_is_listed_with_revoked_at_set(world):
    listed = _items(world["list_after_revoke"])
    for item in listed:
        if item["id"] == world["ids"]["ci"]:
            assert item.get("revoked_at") is not None, item


@pytest.mark.docker
def test_e05_a_revoked_token_secret_is_401_unauthenticated(world):
    assert world["secrets_issued"] is True, "no token was issued, so none was revoked"
    _status(world["revoked_secret_me"], 401)


@pytest.mark.docker
def test_e06_the_revoke_by_bearer_is_audited_with_channel_token_on_the_pat_id(world):
    rows = _audit(world, channel="token", object=world["ids"]["laptop"])
    assert rows, world["audit"]


@pytest.mark.docker
def test_e07_the_create_and_revoke_by_session_are_audited_with_channel_browser(world):
    created = _audit(world, channel="browser", object=world["ids"]["ci"])
    assert len(created) >= 2, world["audit"]


# --- item 1: the migrated store has the two columns, after last_used_at ----------------------


@pytest.mark.docker
def test_m01_the_migrated_pat_table_has_name_and_created_at_after_last_used_at():
    from control_db import connect  # on sys.path: sign_in_kit put the kit there

    with control_database() as info, connect(info) as conn:
        rows = conn.execute(
            "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'pat' ORDER BY ordinal_position"
        ).fetchall()
    columns = [row[0] for row in rows]
    assert "name" in columns and "created_at" in columns, columns
    assert columns.index("last_used_at") < columns.index("name") < columns.index("created_at")
    shape = {row[0]: (row[1], row[2]) for row in rows}
    assert shape["name"] == ("text", "NO"), shape["name"]
    assert shape["created_at"] == ("timestamp with time zone", "NO"), shape["created_at"]
