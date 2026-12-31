"""027 T418: the ingest service: the data plane's bearer, event hints, heartbeats, audit rows,
lookups. Real Postgres and real HTTP (Django's test client) in child interpreters;
ingest_probes.py holds what runs there. The bearer is the plane token from the environment, so
each refusal row runs under its own token setting. Rows: a (the bearer), e (event hints), hb
(heartbeats), au (audit rows), l (lookups, the secret-ref lookup among them), h (hostile input),
k (the contract). The published operations stay pending."""

from __future__ import annotations

import base64
import json
import secrets
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml
from ingest_kit import Stub, child, control_database, oidc_env

REPO = Path(__file__).resolve().parents[3]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
PERMISSIONS = REPO / "api" / "permissions.yaml"
ROLES = REPO / "api" / "agent-gateway" / "roles.yaml"
sys.path.insert(0, str(REPO / "tests" / "conformance"))  # emit_kit lives with the conformance tests
from emit_kit import emitted  # noqa: E402 - the path above is the conformance kit's own

CLIENT = "kroker-test-console"
PROBLEM = "application/problem+json"
BILLING, PLAIN = "prj_billing_01", "prj_plain_01"
BUILDABLE = {
    "hints_postHints",
    "hints_postHeartbeat",
    "hints_postAudit",
    "lookups_getAgentAccess",
    "lookups_getAgentSession",
    "lookups_getBrainSpacePermissions",
    "lookups_getJwks",
    "lookups_getQuotaSettings",
    "lookups_getRunAs",
    "lookups_listProjects",
    "lookups_resolveSecretRef",
}
CLIENT_SEQUENCES = {9001, 9002, 9003, 9004, 9005, 9006}
PRIVATE = {"d", "p", "q", "dp", "dq", "qi"}


def _body(view: dict):
    return json.loads(view["text"]) if view["text"] else {}


def _ok(view: dict, status: int = 200):
    assert view["status"] == status, view
    return _body(view)


def _problem(view: dict, status: int, code: str | None = None) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    if code is not None:
        assert _body(view).get("code") == code, view


def _moment(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _near(text: str, world: dict, age_s: float, tolerance: float = 300) -> bool:
    """Whether `text` is `age_s` seconds before the probe's clock, within `tolerance`."""
    expected = datetime.fromisoformat(world["now"]) - timedelta(seconds=age_s)
    return abs((_moment(text) - expected).total_seconds()) < tolerance


def _allowed(role: str) -> list[str]:
    """The permissions the oracle grants `role` (the cell "allow"), sorted."""
    table = yaml.safe_load(PERMISSIONS.read_text(encoding="utf-8"))["permissions"]
    return sorted(
        name for name, entry in table.items() if (entry.get("roles") or {}).get(role) == "allow"
    )


def _tools(role: str) -> list[str]:
    return sorted(yaml.safe_load(ROLES.read_text(encoding="utf-8"))["roles"][role]["tools"])


def _pem_public(path: Path) -> tuple[str, str]:
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    numbers = load_pem_private_key(path.read_bytes(), password=None).public_key().public_numbers()
    return tuple(
        base64.urlsafe_b64encode(value.to_bytes(32, "big")).rstrip(b"=").decode()
        for value in (numbers.x, numbers.y)
    )


@pytest.fixture(scope="module")
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


@pytest.fixture(scope="module")
def store():
    with control_database() as info:
        yield info


@pytest.fixture(scope="module")
def token() -> str:
    return "t418-" + secrets.token_urlsafe(24)


@pytest.fixture(scope="module")
def signing_key(tmp_path_factory) -> Path:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    path = tmp_path_factory.mktemp("keys") / "signing.pem"
    key = ec.generate_private_key(ec.SECP256R1())
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return path


@pytest.fixture(scope="module")
def world(stub, store, token, signing_key):
    env = {
        **oidc_env(stub, dsn=store["dsn"]),
        "KROKER_INGEST_TOKEN": token,
        "KROKER_SIGNING_KEY_FILES": str(signing_key),
    }
    result = child("ingest_world", env)
    assert "crash" not in result, result
    return result


@pytest.fixture(scope="module")
def unset_world(stub, store):
    result = child("ingest_refusals", oidc_env(stub, dsn=store["dsn"]))
    assert "crash" not in result, result
    return result


@pytest.fixture(scope="module")
def short_world(stub, store):
    env = {**oidc_env(stub, dsn=store["dsn"]), "KROKER_INGEST_TOKEN": "shortshort1"}
    result = child("ingest_refusals", env)
    assert "crash" not in result, result
    return result


@pytest.fixture(scope="module")
def default_key_world(stub, store, token):
    env = {**oidc_env(stub, dsn=store["dsn"]), "KROKER_INGEST_TOKEN": token}
    result = child("ingest_jwks_default", env)
    assert "crash" not in result, result
    return result


# --- the bearer: every refusal is 401 before anything is parsed -----------------------------------


@pytest.mark.docker
def test_a01_a_request_with_no_bearer_is_401_unauthenticated(world):
    _problem(world["a_no_header"], 401, "unauthenticated")


@pytest.mark.docker
def test_a02_a_wrong_bearer_is_401_unauthenticated(world):
    _problem(world["a_wrong"], 401, "unauthenticated")


@pytest.mark.docker
def test_a03_a_session_cookie_alone_is_401_unauthenticated(world):
    _problem(world["a_session"], 401, "unauthenticated")


@pytest.mark.docker
def test_a04_a_malformed_body_without_a_bearer_is_401_not_422(world):
    _problem(world["a_malformed"], 401, "unauthenticated")


@pytest.mark.docker
def test_a05_the_lookups_need_the_bearer_too(world):
    _problem(world["a_jwks"], 401, "unauthenticated")
    _problem(world["a_projects"], 401, "unauthenticated")


@pytest.mark.docker
def test_a06_with_no_plane_token_configured_every_request_is_401(unset_world):
    _problem(unset_world["r_post"], 401, "unauthenticated")
    _problem(unset_world["r_get"], 401, "unauthenticated")


@pytest.mark.docker
def test_a07_a_plane_token_under_16_characters_is_401_even_when_presented(short_world):
    _problem(short_world["r_post"], 401, "unauthenticated")
    _problem(short_world["r_get"], 401, "unauthenticated")


# --- event hints: POST /events


@pytest.mark.docker
def test_e01_a_valid_batch_is_202_with_the_count_accepted(world):
    assert _ok(world["e_ok"], 202) == {"accepted": 6}


@pytest.mark.docker
def test_e02_each_hint_is_stored_with_its_type_run_and_ids_in_the_documented_order(world):
    rows = [row for row in world["hints_after_ok"] if row["run_id"] in ("run_1", "")]
    assert [row["type"] for row in rows] == [
        "run.started",
        "decision.opened",
        "card.proposed",
        "message.posted",
        "session.state_changed",
        "decision.closed",
    ], rows
    assert [row["run_id"] for row in rows] == ["run_1", "run_1", "run_1", "", "", "run_1"]
    assert [row["ids"] for row in rows] == [
        [],
        ["dec_1"],
        ["cht_1", "crd_1"],
        ["cht_1", "msg_1"],
        ["ses_live"],
        ["dec_1"],
    ]
    assert {row["project"] for row in rows} == {BILLING}
    assert all(_near(str(row["at"]), world, 0) for row in rows), rows


@pytest.mark.docker
def test_e03_the_server_numbers_the_hints_and_the_client_sequence_is_not_stored(world):
    seqs = [row["seq"] for row in world["hints_after_ok"] if row["run_id"] in ("run_1", "")]
    assert len(seqs) == 6, seqs  # the six must be stored before their numbering means anything
    assert seqs == sorted(set(seqs)), seqs
    assert not (set(seqs) & CLIENT_SEQUENCES), seqs


@pytest.mark.docker
def test_e04_rows_older_than_24_hours_are_deleted_on_a_later_write_and_newer_rows_stay(world):
    runs = {row["run_id"] for row in world["hints_after_ok"]}
    assert "old25" not in runs, runs
    assert "recent23" in runs, runs


@pytest.mark.docker
def test_e05_an_unknown_project_is_422_and_stores_nothing_of_the_batch(world):
    _problem(world["e_unknown_project"], 422, "validation_failed")
    assert world["hints_after_refused"]["after"] == world["hints_after_refused"]["before"]


@pytest.mark.docker
def test_e06_an_invalid_hint_is_422_and_the_valid_hints_beside_it_are_not_stored(world):
    _problem(world["e_invalid_batch"], 422, "validation_failed")
    assert all(row["run_id"] != "batch_ok" for row in world["hints_after_second"])


@pytest.mark.docker
def test_e07_an_empty_batch_is_422_validation_failed(world):
    _problem(world["e_empty"], 422, "validation_failed")


@pytest.mark.docker
def test_e08_a_hint_with_an_extra_field_is_422_validation_failed(world):
    _problem(world["e_extra_field"], 422, "validation_failed")


@pytest.mark.docker
def test_e09_a_valid_batch_after_the_refusals_is_accepted(world):
    assert _ok(world["e_second"], 202) == {"accepted": 1}


# --- heartbeats: POST /heartbeat


@pytest.mark.docker
def test_hb01_a_heartbeat_is_200_and_stored_with_its_health_as_status_and_detail(world):
    ack = _ok(world["hb_ok"])
    assert ack["status"] == "healthy", ack
    assert _near(ack["recorded_at"], world, 0), ack
    row = next(row for row in world["hb_rows"] if row["version"] == "9.9.9-dp")
    assert row["health"] == {"status": "healthy", "detail": {"queue": 3}}, row
    assert _near(str(row["at"]), world, 30), row


@pytest.mark.docker
def test_hb02_a_heartbeat_in_the_future_is_stored_at_the_server_time(world):
    assert _ok(world["hb_future"])["status"] == "degraded"
    row = next(row for row in world["hb_rows"] if row["version"] == "9.9.8-dp")
    assert _near(str(row["at"]), world, 0), row


@pytest.mark.docker
def test_hb03_the_same_at_twice_is_accepted_and_stored_once(world):
    _ok(world["hb_dup_1"])
    _ok(world["hb_dup_2"])
    assert sum(1 for row in world["hb_rows"] if row["version"] == "1.0.0-dup") == 1


@pytest.mark.docker
def test_hb04_a_nul_in_the_version_is_422(world):
    _problem(world["hb_nul_version"], 422, "validation_failed")


@pytest.mark.docker
def test_hb05_a_nul_anywhere_in_the_health_is_422(world):
    _problem(world["hb_nul_health"], 422, "validation_failed")


# --- audit rows: POST /audit


@pytest.mark.docker
def test_au01_a_person_row_is_201_and_stored_with_the_data_plane_time_and_policy_diff(world):
    created = _ok(world["au_person"], 201)
    assert isinstance(created["id"], int) and created["id"] >= 1, created
    row = next(row for row in world["au_rows"] if row["id"] == created["id"])
    assert (row["principal"], row["principal_kind"], row["channel"]) == (
        "usr_ann",
        "person",
        "browser",
    )
    assert (row["action"], row["object"], row["project"]) == ("project.update", BILLING, BILLING)
    assert row["policy_diff"] == {"before": {"a": 1}, "after": {"a": 2}}, row
    assert _near(str(row["at"]), world, 60), row


@pytest.mark.docker
def test_au02_an_agent_session_row_stores_its_role_and_on_behalf_of(world):
    _ok(world["au_session"], 201)
    row = next(row for row in world["au_rows"] if row["principal"] == "ses_live")
    assert (row["principal_kind"], row["agent_role"], row["on_behalf_of"]) == (
        "agent_session",
        "builder",
        "usr_ann",
    )
    assert row["channel"] == "gateway", row


@pytest.mark.docker
def test_au03_an_agent_session_without_its_agent_session_block_is_422(world):
    _problem(world["au_no_session_block"], 422, "validation_failed")


@pytest.mark.docker
def test_au04_an_unknown_project_is_422_and_no_row_is_written(world):
    _problem(world["au_unknown_project"], 422, "validation_failed")
    assert not any(row["object"] == "prj_nope_01" for row in world["au_rows"])


@pytest.mark.docker
def test_au05_an_extra_field_is_422_and_no_row_is_written(world):
    _problem(world["au_extra"], 422, "validation_failed")
    assert not any("customer content" in json.dumps(row) for row in world["au_rows"])


# --- lookups: GET -------------------------------------------------------------------------------


@pytest.mark.docker
def test_l01_agent_access_lists_the_grants_of_the_project(world):
    body = _ok(world["agent_access"])
    assert body["project_id"] == BILLING
    assert {(i["agent_role"], i["tool"], i["level"]) for i in body["items"]} == {
        ("builder", "github", "write"),
        ("reviewer", "github", "read"),
    }


@pytest.mark.docker
def test_l02_agent_access_is_404_for_an_unknown_project(world):
    _problem(world["agent_access_404"], 404, "not_found")


@pytest.mark.docker
def test_l03_run_as_without_a_budget_owner_is_the_run_as_when_it_is_a_person(world):
    body = _ok(world["runas_user"])
    assert body["run_as"] == "usr_ann" and body["budget_owner"] == "usr_ann", body
    assert body["mode"] == "live" and body["enabled"] is True and body["automation_context"] is True


@pytest.mark.docker
def test_l04_run_as_with_a_budget_owner_names_it(world):
    body = _ok(world["runas_budgeted"])
    assert body["run_as"] == "kroker" and body["budget_owner"] == "usr_bob", body


@pytest.mark.docker
def test_l05_run_as_is_404_with_no_budget_owner_and_a_non_person_run_as(world):
    _problem(world["runas_orphan"], 404, "not_found")
    _problem(world["runas_unknown"], 404, "not_found")


@pytest.mark.docker
def test_l06_a_live_session_of_a_member_has_the_role_permissions_and_its_tools(world):
    body = _ok(world["session_live"])
    assert body["on_behalf_of"] == {"type": "person", "id": "usr_ann"}, body
    assert body["on_behalf_of_active"] is True and body["state"] == "live", body
    assert body["revoked_at"] is None
    assert body["current_permissions"] == _allowed("tech_lead"), body["current_permissions"]
    assert sorted(body["tools"]) == _tools("builder"), body["tools"]


@pytest.mark.docker
def test_l07_a_person_with_no_membership_fails_closed_to_no_permissions_and_no_tools(world):
    body = _ok(world["session_dan"])
    assert body["on_behalf_of_active"] is False, body
    assert body["current_permissions"] == [] and body["tools"] == [], body


@pytest.mark.docker
def test_l08_the_company_owner_counts_as_active_but_holds_no_role_in_the_project(world):
    """The company-wide role is for company operations; inside a project the project role rules."""
    body = _ok(world["session_owen"])
    assert body["on_behalf_of_active"] is True, body
    assert body["current_permissions"] == [], body["current_permissions"]


@pytest.mark.docker
def test_l09_a_session_on_behalf_of_a_project_has_no_permissions_and_the_role_tools(world):
    body = _ok(world["session_proj"])
    assert body["on_behalf_of"] == {"type": "project", "id": BILLING}, body
    assert body["on_behalf_of_active"] is True and body["current_permissions"] == [], body
    assert sorted(body["tools"]) == _tools("builder"), body["tools"]


@pytest.mark.docker
def test_l10_a_revoked_session_fails_closed(world):
    body = _ok(world["session_revoked"])
    assert body["state"] == "revoked" and body["revoked_at"] is not None, body
    assert body["current_permissions"] == [] and body["tools"] == [], body


@pytest.mark.docker
def test_l11_an_ended_session_fails_closed(world):
    body = _ok(world["session_ended"])
    assert body["state"] == "ended", body
    assert body["current_permissions"] == [] and body["tools"] == [], body


@pytest.mark.docker
def test_l12_an_unknown_session_is_404(world):
    _problem(world["session_unknown"], 404, "not_found")


@pytest.mark.docker
def test_l13_brain_spaces_list_each_space_with_its_protection_cap_and_role_permissions(world):
    items = {i["id"]: i for i in _ok(world["brain_spaces"])["items"]}
    assert set(items) == {"spc_how", "spc_decisions"}, items
    assert items["spc_how"] == {
        "id": "spc_how",
        "name": "How-tos",
        "protected": False,
        "cap_mb": 500,
        "role_permissions": {"builder": ["write"]},
    }
    assert items["spc_decisions"]["protected"] is True and items["spc_decisions"]["cap_mb"] is None


@pytest.mark.docker
def test_l14_brain_spaces_are_404_for_an_unknown_project(world):
    _problem(world["brain_spaces_404"], 404, "not_found")


@pytest.mark.docker
def test_l15_quotas_list_the_settings_of_the_project_with_numeric_values(world):
    body = _ok(world["quotas"])
    assert body["project_id"] == BILLING
    assert body["items"] == [{"scope": "session", "limit": 100, "value": 12.5}], body["items"]
    _problem(world["quotas_404"], 404, "not_found")


@pytest.mark.docker
def test_l16_jwks_publishes_the_configured_key_public_part_and_no_private_member(
    world, signing_key
):
    keys = _ok(world["jwks"])["keys"]
    assert keys, world["jwks"]
    for key in keys:
        assert not (set(key) & PRIVATE), key
    key = keys[0]
    x, y = _pem_public(signing_key)
    assert (key["kty"], key["crv"], key["alg"], key["use"]) == ("EC", "P-256", "ES256", "sig")
    assert (key["x"], key["y"]) == (x, y), key


@pytest.mark.docker
def test_l17_the_jwks_key_id_is_the_same_on_every_read(world):
    assert _ok(world["jwks_again"])["keys"][0]["kid"] == _ok(world["jwks"])["keys"][0]["kid"]


@pytest.mark.docker
def test_l18_with_no_signing_key_configured_one_key_is_generated_and_kept_for_the_process(
    default_key_world,
):
    first = _ok(default_key_world["jwks"])["keys"]
    second = _ok(default_key_world["jwks_again"])["keys"]
    assert first and not (set(first[0]) & PRIVATE), first
    assert first[0]["kid"] == second[0]["kid"]


@pytest.mark.docker
def test_l19_project_refs_are_returned_for_the_ids_that_exist_and_unknown_ids_are_left_out(world):
    items = _ok(world["projects_ids"])["items"]
    assert {item["id"] for item in items} == {BILLING, PLAIN}, items
    assert all(item["name"] for item in items)


@pytest.mark.docker
def test_l20_project_refs_without_ids_are_422(world):
    _problem(world["projects_no_ids"], 422, "validation_failed")


@pytest.mark.docker
def test_l21_a_secret_ref_carries_its_metadata_and_each_bound_project_once(world):
    assert world["secret_seed"] is None, world["secret_seed"]
    body = _ok(world["secret_anthropic"])
    assert set(body) == {"ref", "kind", "masked_credential", "set_by", "set_at", "bound_projects"}
    assert body["ref"] == "company/anthropic-key" and body["kind"] == "api_key", body
    assert body["masked_credential"] == "...9f4a" and body["set_by"] == "usr_olga", body
    assert _near(body["set_at"], world, 48 * 3600), body["set_at"]
    assert body["bound_projects"] == [BILLING, PLAIN], body["bound_projects"]


@pytest.mark.docker
def test_l22_a_project_ref_bound_by_a_connection_and_by_name_lists_that_project_once(world):
    body = _ok(world["secret_deploy"])
    assert body["ref"] == "project/prj_billing_01/deploy-key", body
    assert body["kind"] == "cloud_iam_role" and body["masked_credential"] is None, body
    assert body["bound_projects"] == [BILLING], body["bound_projects"]


@pytest.mark.docker
def test_l23_a_project_ref_with_no_connection_lists_its_project_when_it_exists(world):
    assert _ok(world["secret_spare"])["bound_projects"] == [PLAIN]


@pytest.mark.docker
def test_l24_a_ref_nothing_binds_lists_no_projects_and_a_missing_project_adds_none(world):
    unbound = _ok(world["secret_unbound"])
    assert unbound["kind"] == "coding_plan" and unbound["masked_credential"] is None, unbound
    assert unbound["bound_projects"] == [], unbound
    assert _ok(world["secret_gone"])["bound_projects"] == [], world["secret_gone"]


@pytest.mark.docker
def test_l25_a_ref_with_no_row_is_404_not_found_while_a_stored_ref_is_200(world):
    """The 404 alone would also be an unknown route, so the stored ref is checked first."""
    _ok(world["secret_anthropic"])
    _problem(world["secret_never"], 404, "not_found")


# --- hostile input: never a 500, and a problem when refused ---------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize("name", ["h_bad_json", "h_list_body", "h_wrong_type", "h_long_id"])
def test_h01_hostile_bodies_are_4xx_problems_never_a_500(world, name):
    view = world[name]
    assert 400 <= view["status"] < 500, view
    assert view["content_type"].startswith(PROBLEM), view


# --- the contract


def test_k01_the_buildable_operations_are_off_the_pending_list():
    by_plane = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    pending = {operation for operations in by_plane.values() for operation in operations}
    assert not (BUILDABLE & pending), BUILDABLE & pending


def test_k02_the_emitted_ingest_plane_carries_its_paths_under_ingest_v1():
    paths = emitted("ingest")["paths"]
    expected = {
        ("/ingest/v1/events", "post"): "hints_postHints",
        ("/ingest/v1/heartbeat", "post"): "hints_postHeartbeat",
        ("/ingest/v1/audit", "post"): "hints_postAudit",
        ("/ingest/v1/jwks", "get"): "lookups_getJwks",
        ("/ingest/v1/projects", "get"): "lookups_listProjects",
        ("/ingest/v1/secret-refs/{ref}", "get"): "lookups_resolveSecretRef",
    }
    for (path, method), operation in expected.items():
        assert paths[path][method]["operationId"] == operation, (path, method)


@pytest.mark.docker
def test_a20_a_creation_or_removal_diff_keeps_both_of_its_keys(world):
    """Found by review: a dropped `before: null` made the log unreadable for good."""
    assert world["au_diffs"] == {
        "space.created": {"before": None, "after": {"a": None}},
        "space.removed": {"before": {"a": 1}, "after": None},
    }
