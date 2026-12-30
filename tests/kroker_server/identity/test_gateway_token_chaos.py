"""027 T411 chaos: adversarial rows for POST /api/v1/gateway-tokens (the gateway token mint).

Contract: .workspace/tmp/be4/t411/contract.md. The rows run in a child interpreter
(gateway_token_chaos_probes) against a migrated control store, through Django's test client. Each
row first checks its precondition: ann's mint answers 200 with a token, so a refusal row is never
vacuous. The token is verified with the PEM the test wrote, and its claims are compared with the
answer's claims.

Assumptions, pinned where they are used: the contract's brain grants are a role-keyed matrix
(role_permissions[caller's role]) intersected with identity/permissions.py, so the seeded matrices
are keyed by the human role; a refusal is a 4xx whose body carries no access_token; a hostile body
is refused (400, 415 or 422) or answered 403/200 with no duplicated project, never a 5xx.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
PROJECTS = KIT / "projects"
REPO = HERE.parents[2]
SRC = REPO / "src"
ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH")
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
ISS, AUD = "kroker", "kroker-gateway"
NOTES, LAB, SEARCH_NOTES = "spc_billing_notes", "spc_billing_lab", "spc_search_notes"
WRITE, REVERT, QUARANTINE = "brain.write", "brain.revert", "brain.quarantine"

sys.path.insert(0, str(KIT))
from control_db import control_database  # noqa: E402

pytestmark = pytest.mark.docker


def _child(probe: str, env: dict[str, str]) -> dict[str, Any]:
    """Run `gateway_world` in an interpreter of its own; its last JSON line."""
    command = (
        "import gateway_token_chaos_probes as probes; probes._setup(); "
        f"probes.{probe}(); probes._emit()"
    )
    environment = {k: v for k, v in os.environ.items() if not k.startswith(ENV_BLOCK)}
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE), str(PROJECTS), str(KIT)])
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
def world(tmp_path_factory):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = tmp_path_factory.mktemp("keys") / "sign.pem"
    pem.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    with control_database() as info:
        env = {
            "KROKER_CONTROL_DSN": info["dsn"],
            "KROKER_COMPANY_ID": "company",
            "KROKER_SIGNING_KEY_FILES": str(pem),
        }
        result = _child("gateway_world", env)
    assert "crash" not in result, result["crash"]
    return {"result": result, "public": key.public_key()}


# --- helpers -------------------------------------------------------------------------------------


def _view(world: dict, name: str) -> dict[str, Any]:
    assert name in world["result"], f"the probe did not record {name}"
    return world["result"][name]


def _body(view: dict[str, Any]) -> dict[str, Any]:
    text = view["text"]
    return json.loads(text) if text.startswith("{") else {}


def _minted(world: dict) -> dict[str, Any]:
    """Ann's mint, the control every refusal row names first."""
    view = _view(world, "ann_all")
    assert view["status"] == 200, view
    return _body(view)


def _pairs(claims: dict[str, Any]) -> set[tuple[str, str]]:
    return {(p["project_id"], p["role"]) for p in claims["projects"]}


def _grants(claims: dict[str, Any]) -> dict[str, list[str]]:
    return {g["space_id"]: sorted(g["grants"]) for g in claims["brain_space_grants"]}


def _refused(view: dict[str, Any], status: int | tuple[int, ...]) -> None:
    allowed = (status,) if isinstance(status, int) else status
    assert view["status"] in allowed, view
    assert "access_token" not in view["text"], "a refusal carries no token"


# --- who is asking -------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["anon", "ingest_bearer", "pat_bearer", "bogus_cookie"])
def test_a01_a_caller_without_a_session_is_401_unauthenticated(world, name):
    assert _minted(world)["claims"]["principal"]["id"] == "usr_ann", "control: ann mints"
    view = _view(world, name)
    assert view["status"] == 401, view
    assert _body(view).get("code") == "unauthenticated", view
    assert "access_token" not in view["text"]


def test_a02_a_caller_gets_every_project_it_belongs_to_and_nothing_else(world):
    answer = _minted(world)
    assert _pairs(answer["claims"]) == {(BILLING, "tech_lead"), (SEARCH, "developer")}
    assert answer["token_type"] == "Bearer" and answer["expires_in"] == 600


# --- CSRF ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["ann_no_csrf", "ann_wrong_csrf", "ann_text_plain"])
def test_c01_a_cookie_write_without_the_csrf_token_is_refused(world, name):
    assert _view(world, "ann_all")["status"] == 200, "control: the csrf token mints"
    view = _view(world, name)
    _refused(view, 403)
    assert _body(view).get("code") == "csrf_rejected", view


# --- projects not one's own ----------------------------------------------------------------------


@pytest.mark.parametrize("name", ["ann_plain", "ann_mixed", "ann_other_company", "ann_unknown"])
def test_c02_a_project_the_caller_does_not_belong_to_is_scope_missing(world, name):
    control = _view(world, "ann_billing_only")
    assert control["status"] == 200 and _pairs(_body(control)["claims"]) == {
        (BILLING, "tech_lead")
    }, "control: a named project of the caller's own mints"
    view = _view(world, name)
    _refused(view, 403)
    assert _body(view).get("code") == "scope_missing", view


def test_c03_a_company_owner_without_a_row_is_scope_missing_on_a_named_project(world):
    view = _view(world, "owen_billing")
    _refused(view, 403)
    assert _body(view).get("code") == "scope_missing", view


def test_c04_a_company_owner_with_no_row_mints_an_empty_project_list(world):
    view = _view(world, "owen_all")
    assert view["status"] == 200, view
    claims = _body(view)["claims"]
    assert claims["projects"] == [], "a company Owner with no row is in no project"
    assert claims["principal"]["id"] == "usr_owen"


@pytest.mark.parametrize("name", ["dan_all", "dan_billing"])
def test_c05_a_person_with_no_membership_and_no_company_owner_is_403(world, name):
    assert _view(world, "ann_all")["status"] == 200, "control: a member mints"
    _refused(_view(world, name), 403)


# --- hostile input -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name", ["h_empty_list", "h_name", "h_string", "h_extra_role", "h_array", "h_raw"]
)
def test_c06_a_hostile_body_is_refused_with_no_token(world, name):
    assert _view(world, "ann_billing_only")["status"] == 200, "control: a valid body mints"
    _refused(_view(world, name), (400, 415, 422))


def test_c07_a_nul_project_id_is_refused_not_faulted(world):
    assert _view(world, "ann_all")["status"] == 200, "control"
    view = _view(world, "h_nul")
    _refused(view, (400, 403, 422))


def test_c08_a_thousand_repeated_project_ids_never_duplicate_a_project(world):
    assert _view(world, "ann_all")["status"] == 200, "control"
    view = _view(world, "h_many")
    assert view["status"] < 500, view
    if view["status"] == 200:
        projects = [p["project_id"] for p in _body(view)["claims"]["projects"]]
        assert len(projects) == len(set(projects)), projects


@pytest.mark.parametrize("name", ["get_mint", "get_mint_owen"])
def test_c09_the_mint_answers_post_only(world, name):
    assert _view(world, "ann_all")["status"] == 200, "control: POST mints"
    view = _view(world, name)
    assert view["status"] in (404, 405), view
    assert "access_token" not in view["text"]


# --- what the token carries ----------------------------------------------------------------------


def test_d01_each_caller_carries_its_own_memberships_and_no_one_elses(world):
    expected = {
        "ann_all": ("usr_ann", {(BILLING, "tech_lead"), (SEARCH, "developer")}, False),
        "bob_all": ("usr_bob", {(BILLING, "developer")}, False),
        "cara_all": ("usr_cara", {(SEARCH, "viewer")}, False),
        "olga_all": ("usr_olga", {(BILLING, "owner")}, False),
        "owen_all": ("usr_owen", set(), True),
    }
    for name, (person, pairs, company_owner) in expected.items():
        view = _view(world, name)
        assert view["status"] == 200, (name, view)
        claims = _body(view)["claims"]
        assert claims["principal"]["id"] == person, name
        assert _pairs(claims) == pairs, name
        signed = jwt.decode(_body(view)["access_token"], options={"verify_signature": False})
        assert signed["company_owner"] is company_owner, name  # in the token alone


def test_d02_a_named_subset_is_the_whole_token_and_its_spaces_are_its_projects(world):
    view = _view(world, "ann_billing_only")
    assert view["status"] == 200, view
    claims = _body(view)["claims"]
    assert _pairs(claims) == {(BILLING, "tech_lead")}
    assert SEARCH_NOTES not in _grants(claims), "a space of a project not named is not granted"


def test_e01_grants_are_the_matrix_intersected_with_the_role_permissions(world):
    expected = {
        "ann_all": {NOTES: [REVERT, WRITE], LAB: [WRITE], SEARCH_NOTES: [REVERT, WRITE]},
        "bob_all": {NOTES: [REVERT, WRITE], LAB: [WRITE]},
        "olga_all": {
            NOTES: [QUARANTINE, REVERT, WRITE],
            LAB: [QUARANTINE, REVERT, WRITE],
        },
    }
    for name, grants in expected.items():
        view = _view(world, name)
        assert view["status"] == 200, (name, view)
        assert _grants(_body(view)["claims"]) == grants, name


def test_e02_a_viewer_and_a_company_owner_with_no_row_carry_no_grant(world):
    for name in ("cara_all", "owen_all"):
        view = _view(world, name)
        assert view["status"] == 200, (name, view)
        grants = _grants(_body(view)["claims"])
        assert grants == {}, f"{name} holds {grants}"
        assert SEARCH_NOTES not in grants, "a viewer's matrix line grants no write"


# --- the signed token ----------------------------------------------------------------------------


@pytest.mark.parametrize(("name", "person"), [("ann_all", "usr_ann"), ("bob_all", "usr_bob")])
def test_f01_the_token_verifies_with_the_published_key_and_matches_its_answer(world, name, person):
    view = _view(world, name)
    assert view["status"] == 200, view
    answer = _body(view)
    token = answer["access_token"]
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "RS256" and header.get("kid"), header
    payload = jwt.decode(
        token, world["public"], algorithms=["RS256"], audience=AUD, issuer=ISS
    )  # refuses an unsigned, mis-signed, wrong-issuer or wrong-audience token
    assert payload["sub"] == person
    assert payload["exp"] - payload["iat"] == 600
    assert answer["expires_in"] == 600
    stamp = datetime.fromisoformat(answer["expires_at"].replace("Z", "+00:00"))
    assert abs(stamp.timestamp() - payload["exp"]) <= 1
    for key in ("principal", "projects", "brain_space_grants"):
        assert payload[key] == answer["claims"][key], key
    assert isinstance(payload["company_owner"], bool)


def test_f02_the_token_and_its_answer_carry_no_session_secret(world):
    secrets = world["result"]["secrets"]
    answer = _view(world, "ann_all")
    assert answer["status"] == 200, answer
    token = _body(answer)["access_token"]
    payload_segment = token.split(".")[1]
    payload = base64.urlsafe_b64decode(payload_segment + "=" * (-len(payload_segment) % 4))
    for secret in secrets:
        assert secret not in token, "a session or csrf secret is in the token"
        assert secret.encode() not in payload, "a session or csrf secret is in the claims"
        assert secret not in answer["text"], "a session or csrf secret is in the answer"
