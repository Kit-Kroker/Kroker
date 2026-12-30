"""027 T411: POST /gateway-tokens mints the token the data plane verifies (R-19, FR-PLT-004). Real
Postgres and real HTTP (Django's test client) in a child interpreter; gateway_token_probes.py
holds what runs there. Each minted token is checked here with PyJWT against the public key set the
server publishes, so the signature check does not reuse the server's own code. Rows: m (the
refusals, the shape, the projects and the grants of a mint), j (the JWT itself), k (the contract).
The gateway's side of the token is tests/kroker_gateway/test_auth.py."""

from __future__ import annotations

import json
import secrets
import sys
from datetime import datetime, timedelta
from pathlib import Path

import jwt
import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
sys.path.insert(0, str(REPO / "tests" / "conformance"))  # emit_kit lives with the conformance tests
from emit_kit import emitted  # noqa: E402 - the path above is the conformance kit's own

# projects_kit (and gateway_token_probes beside this file) are the kits of the projects folder
sys.path.insert(0, str(REPO / "tests" / "kroker_server" / "projects"))
from projects_kit import Stub, child, control_database, oidc_env  # noqa: E402

CLIENT = "kroker-test-console"
PROBLEM = "application/problem+json"
OPERATION = "identity_mintGatewayToken"
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
GRANTS = {
    "spc_how": {"brain.write", "brain.revert"},
    "spc_decisions": {"brain.write", "brain.quarantine"},
    "spc_search": {"brain.write"},
}  # Ann as tech_lead on BILLING and developer on SEARCH, the protected space without revert


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view["text"] else {}


def _ok(view: dict) -> dict:
    assert view["status"] == 200, view
    return _body(view)


def _problem(view: dict, status: int, code: str | None = None) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    if code is not None:
        assert _body(view).get("code") == code, view


def _near(stamp: str, world: dict, seconds: float, tolerance: float = 120) -> bool:
    """Whether `stamp` is `seconds` after the probe's clock, within `tolerance`."""
    expected = datetime.fromisoformat(world["now"]) + timedelta(seconds=seconds)
    moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return abs((moment - expected).total_seconds()) < tolerance


def _verify(token: str, world: dict) -> dict:
    """The token checked with PyJWT against the published key of its own kid."""
    header = jwt.get_unverified_header(token)
    key = next(k for k in world["signing"]["keys"] if k["kid"] == header["kid"])
    return jwt.decode(
        token, jwt.PyJWK(key).key, algorithms=[key["alg"]], audience="kroker-gateway",
        issuer="kroker",
    )  # fmt: skip


def _pairs(claims: dict) -> set[tuple[str, str]]:
    return {(entry["project_id"], entry["role"]) for entry in claims["projects"]}


def _grants(claims: dict) -> dict[str, set[str]]:
    return {entry["space_id"]: set(entry["grants"]) for entry in claims["brain_space_grants"]}


@pytest.fixture(scope="module")
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


@pytest.fixture(scope="module")
def plane_token() -> str:
    return "t411-" + secrets.token_urlsafe(24)  # a plane token of the length the service accepts


@pytest.fixture(scope="module")
def world(stub, plane_token):
    with control_database() as info:
        env = {**oidc_env(stub, dsn=info["dsn"]), "KROKER_INGEST_TOKEN": plane_token}
        result = child("gateway_token_world", env, module="gateway_token_probes")
    assert "crash" not in result, result
    return result


# --- the refusals ------------------------------------------------------------------------------


@pytest.mark.docker
def test_m01_a_mint_with_no_session_is_401_unauthenticated(world):
    _problem(world["m_anon"], 401, "unauthenticated")


@pytest.mark.docker
def test_m02_the_ingest_plane_token_alone_does_not_mint_a_gateway_token(world):
    _problem(world["m_bearer"], 401, "unauthenticated")


@pytest.mark.docker
def test_m03_a_cookie_write_without_the_csrf_token_is_403_csrf_rejected(world):
    _problem(world["m_no_csrf"], 403, "csrf_rejected")


@pytest.mark.docker
def test_m04_a_named_project_the_caller_is_not_a_member_of_is_403_scope_missing(world):
    _problem(world["m_ann_plain"], 403, "scope_missing")


@pytest.mark.docker
def test_m05_a_company_owner_without_a_row_is_403_scope_missing_for_a_named_project(world):
    _problem(world["m_owen_named"], 403, "scope_missing")


@pytest.mark.docker
def test_m06_a_person_with_no_membership_who_is_not_the_company_owner_is_403(world):
    _problem(world["m_dan"], 403)


@pytest.mark.docker
def test_m07_an_empty_or_malformed_project_list_is_422(world):
    _problem(world["m_ann_empty"], 422)
    _problem(world["m_ann_bad_id"], 422)


# --- the shape of a mint -----------------------------------------------------------------------


@pytest.mark.docker
def test_m08_a_mint_is_200_with_a_bearer_token_that_lives_ten_minutes(world):
    answer = _ok(world["m_ann_all"])
    assert answer["token_type"] == "Bearer" and answer["expires_in"] == 600, answer
    assert len(answer["access_token"].split(".")) == 3, answer["access_token"][:24]
    assert _near(answer["expires_at"], world, 600), answer["expires_at"]


@pytest.mark.docker
def test_m09_the_principal_is_the_calling_person(world):
    principal = _ok(world["m_ann_all"])["claims"]["principal"]
    assert (principal["id"], principal["kind"]) == ("usr_ann", "person"), principal
    assert principal["display_name"], principal


@pytest.mark.docker
def test_m10_an_omitted_body_mints_for_every_project_the_caller_is_a_member_of(world):
    assert _pairs(_ok(world["m_ann_all"])["claims"]) == {
        (BILLING, "tech_lead"), (SEARCH, "developer")}  # fmt: skip


@pytest.mark.docker
def test_m11_a_named_project_mints_for_that_project_only(world):
    assert _pairs(_ok(world["m_ann_billing"])["claims"]) == {(BILLING, "tech_lead")}


@pytest.mark.docker
def test_m12_a_company_owner_with_no_rows_mints_a_token_with_no_projects(world):
    claims = _ok(world["m_owen"])["claims"]
    assert claims["principal"]["id"] == "usr_owen", claims
    assert claims["projects"] == [], claims


@pytest.mark.docker
def test_m13_brain_space_grants_are_the_role_permissions_the_caller_holds_in_each_space(world):
    claims = _ok(world["m_ann_all"])["claims"]
    assert len(claims["brain_space_grants"]) == len(_grants(claims)), "one entry per space"
    assert _grants(claims) == GRANTS, _grants(claims)


@pytest.mark.docker
def test_m14_spaces_of_projects_the_token_leaves_out_are_not_granted(world):
    claims = _ok(world["m_ann_billing"])["claims"]
    assert set(_grants(claims)) == {"spc_how", "spc_decisions"}, _grants(claims)


@pytest.mark.docker
def test_m15_a_company_owner_with_no_rows_holds_no_brain_grants(world):
    assert _ok(world["m_owen"])["claims"]["brain_space_grants"] == []


# --- the JWT itself ----------------------------------------------------------------------------


@pytest.mark.docker
def test_j01_the_token_verifies_against_the_published_key_with_its_claims(world):
    token = _ok(world["m_ann_all"])["access_token"]
    payload = _verify(token, world)
    assert payload["iss"] == "kroker" and payload["aud"] == "kroker-gateway", payload
    assert payload["sub"] == "usr_ann", payload
    assert payload["exp"] - payload["iat"] == 600, payload


@pytest.mark.docker
def test_j02_the_first_signing_key_signs_and_its_algorithm_is_rs256_or_es256(world):
    token = _ok(world["m_ann_all"])["access_token"]
    header = jwt.get_unverified_header(token)
    first = world["signing"]["keys"][0]
    assert header["kid"] == first["kid"], (header, first["kid"])
    assert header["alg"] == first["alg"] and header["alg"] in ("RS256", "ES256"), header


@pytest.mark.docker
def test_j03_the_claims_in_the_token_are_the_claims_in_the_answer(world):
    answer = _ok(world["m_ann_all"])
    payload = _verify(answer["access_token"], world)
    assert payload["principal"] == answer["claims"]["principal"], payload
    assert _pairs(payload) == _pairs(answer["claims"]), payload
    assert _grants(payload) == _grants(answer["claims"]), payload


@pytest.mark.docker
def test_j04_company_owner_is_true_only_for_the_company_owner(world):
    ann = _verify(_ok(world["m_ann_all"])["access_token"], world)
    owen = _verify(_ok(world["m_owen"])["access_token"], world)
    assert ann["company_owner"] is False and owen["company_owner"] is True, (ann, owen)


# --- the contract ------------------------------------------------------------------------------


def test_k01_the_mint_is_off_the_pending_list():
    by_plane = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    assert OPERATION not in by_plane["control-plane"], OPERATION


def test_k02_the_emitted_control_plane_carries_the_mint_at_api_v1_gateway_tokens():
    paths = emitted("control-plane")["paths"]
    assert paths["/api/v1/gateway-tokens"]["post"]["operationId"] == OPERATION
