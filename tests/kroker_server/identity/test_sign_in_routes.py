"""027 T407 (part 2): the sign-in routes, over HTTP.

The contract is .workspace/tmp/be4/t407r/contract.md.

The three routes are identity_startLogin (GET /api/v1/auth/login), identity_completeLogin (GET
/api/v1/auth/callback) and identity_logoutSession (POST /api/v1/auth/logout). The logic exists in
kroker_server.apps.identity.services; these rows reach it through the URLconf, with Django's test
client, in a child interpreter (sign_in_route_probes), against a migrated control store (real
Postgres, as the sign-in tests use). The provider is the stub of oidc_stub.py, which runs in this
process. Every row is docker-marked, since every flow writes a sign-in row, and RED until the routes
are added to ``control_router``.

The shapes the contract does not fix are pinned here as assumptions, marked where they appear: the
Max-Age of the login cookie (600, from the contract), the 400 for a login the deployment does not
configure (a prod profile with no issuer), and the code of a refused exchange (validation_failed).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml
from oidc_stub import Stub
from sign_in_kit import PUBLIC_URL, child, control_database, oidc_env

REPO = Path(__file__).resolve().parents[3]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
sys.path.insert(0, str(REPO / "tests" / "conformance"))  # emit_kit lives with the conformance tests
from emit_kit import emitted  # noqa: E402 - the path above is the conformance kit's own

CLIENT = "kroker-test-console"
REDIRECT = f"{PUBLIC_URL}/api/v1/auth/callback"
ROUTES = "sign_in_route_probes"
DEV_SETTINGS = "kroker_server.settings.dev"
PROD_SETTINGS = "kroker_server.settings.prod"
PROBLEM = "application/problem+json"
THREE = ("identity_startLogin", "identity_completeLogin", "identity_logoutSession")
SECRET = "s3cret-t407-route"

pytestmark = pytest.mark.docker


def _run(probe: str, store: dict, stub: Stub | None = None, *, settings: str = DEV_SETTINGS):
    """One child run of a route probe: against the stub when there is one, else the development
    person (no issuer) under the given settings."""
    if stub is not None:
        environment = oidc_env(stub, dsn=store["dsn"])
    else:
        environment = {"KROKER_CONTROL_DSN": store["dsn"], "KROKER_PUBLIC_URL": PUBLIC_URL}
    result = child(probe, env=environment, settings=settings, module=ROUTES)
    assert "crash" not in result, result["crash"]
    return result


def _refused(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    assert view["code"] == code, view


@pytest.fixture(scope="module")
def store():
    with control_database() as info:
        yield info


@pytest.fixture
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


# --- identity_startLogin: GET /api/v1/auth/login -------------------------------------------------


@pytest.mark.docker
def test_a01_login_redirects_to_the_provider_with_pkce_state_and_nonce(stub, store):
    result = _run("login_redirect", store, stub)
    login = result["login"]
    assert login["status"] == 302, login
    target = result["login_target"]
    assert target["origin"] == stub.issuer, target
    assert target["path"] == "/authorize", target
    query = target["query"]
    assert query["client_id"] == CLIENT and query["redirect_uri"] == REDIRECT, query
    assert query["response_type"] == "code" and query["code_challenge_method"] == "S256", query
    assert query.get("code_challenge") and query.get("nonce") and query.get("state"), query
    assert result["state_is_the_cookie"] is True, result


@pytest.mark.docker
def test_a02_login_sets_the_state_cookie_httponly_secure_lax_for_the_auth_path(stub, store):
    cookie = _run("login_redirect", store, stub)["login_cookie"]
    assert cookie is not None, "the login sets no kroker_login cookie"
    assert cookie["httponly"] is True and cookie["secure"] is True, cookie
    assert cookie["samesite"] == "Lax" and cookie["path"] == "/api/v1/auth", cookie
    assert str(cookie["max_age"]) == "600", cookie  # the contract's ten minutes


@pytest.mark.docker
def test_a03_under_dev_the_login_signs_in_the_development_person(store):
    result = _run("login_dev", store)
    assert result["dev_login"]["status"] == 302, result["dev_login"]
    assert result["dev_login"]["location"] == "/work", result["dev_login"]
    session = result["dev_session"]
    assert session is not None and session["httponly"] is True, result
    csrf = result["dev_csrf"]
    assert csrf is not None and csrf["httponly"] is False, result
    assert result["dev_session_row"] is True, "no session row for the development person"


@pytest.mark.docker
@pytest.mark.parametrize("index", range(4))
def test_a04_a_return_to_that_is_not_a_console_path_is_400_validation_failed(stub, store, index):
    result = _run("login_bad_return_to", store, stub)
    _refused(result[f"bad_{index}"], 400, "validation_failed")


@pytest.mark.docker
def test_a05_a_deployment_with_no_issuer_is_not_configured_400(store):
    result = _run("login_not_configured", store, settings=PROD_SETTINGS)
    _refused(result["not_configured"], 400, "validation_failed")


# --- identity_completeLogin: GET /api/v1/auth/callback -------------------------------------------


@pytest.mark.docker
def test_b01_the_callback_redirects_to_return_to_and_sets_the_session_cookies(stub, store):
    result = _run("callback_happy", store, stub)
    done = result["callback"]
    assert done["status"] == 302 and done["location"] == "/work", done
    session = result["callback_session"]
    assert session is not None and session["httponly"] is True, result
    csrf = result["callback_csrf"]
    assert csrf is not None and csrf["httponly"] is False, result
    assert result["callback_session_row"] is True, "no session row after the callback"


@pytest.mark.docker
def test_b02_the_callback_clears_the_login_cookie(stub, store):
    assert _run("callback_happy", store, stub)["login_cookie_cleared"] is True


@pytest.mark.docker
def test_b03_a_state_that_is_not_the_cookie_is_400_and_sets_no_session(stub, store):
    result = _run("callback_state_mismatch", store, stub)
    _refused(result["state_mismatch"], 400, "validation_failed")
    assert result["state_mismatch"]["session_set"] is False


@pytest.mark.docker
def test_b04_a_callback_without_the_login_cookie_is_400_and_sets_no_session(stub, store):
    result = _run("callback_missing_login_cookie", store, stub)
    _refused(result["missing_cookie"], 400, "validation_failed")
    assert result["missing_cookie"]["session_set"] is False


@pytest.mark.docker
def test_b05_a_callback_missing_its_code_or_its_state_is_400_never_422(stub, store):
    result = _run("callback_missing_parts", store, stub)
    _refused(result["missing_code"], 400, "validation_failed")
    _refused(result["missing_state"], 400, "validation_failed")


@pytest.mark.docker
def test_b06_a_state_that_was_never_started_is_400(store):
    _refused(_run("callback_unknown_state", store)["unknown_state"], 400, "validation_failed")


@pytest.mark.docker
def test_b07_a_provider_refusal_is_403_provider_refused(stub, store):
    _refused(_run("callback_provider_refused", store, stub)["refused"], 403, "provider_refused")


@pytest.mark.docker
def test_b08_a_failed_code_exchange_is_400_validation_failed(stub, store):
    stub.token_status = 400  # the provider refuses the exchange of the code
    _refused(_run("callback_happy", store, stub)["callback"], 400, "validation_failed")


@pytest.mark.docker
def test_b09_no_code_verifier_secret_or_id_token_reaches_the_browser(store):
    with Stub(client_id=CLIENT, client_secret=SECRET) as secret_stub:
        result = _run("callback_secrets", store, secret_stub)
    assert result["login"]["status"] == 302, result["login"]  # the flow must reach the provider
    assert {"code", "verifier", "client_secret", "id_token"} <= set(result["needles_checked"]), (
        result
    )
    assert result["leaked"] == [], f"these reached a response: {result['leaked']}"


@pytest.mark.docker
def test_b10_a_state_is_spent_by_its_first_callback(stub, store):
    _refused(_run("callback_replay", store, stub)["replay"], 400, "validation_failed")


# --- identity_logoutSession: POST /api/v1/auth/logout --------------------------------------------


@pytest.mark.docker
def test_c01_a_logout_without_a_session_is_401_unauthenticated(store):
    _refused(_run("logout_cases", store)["no_session"], 401, "unauthenticated")


@pytest.mark.docker
def test_c02_a_logout_without_the_csrf_token_is_403_and_the_session_stays(store):
    result = _run("logout_cases", store)
    _refused(result["missing_csrf"], 403, "csrf_rejected")
    assert result["missing_csrf_session_alive"] is True


@pytest.mark.docker
def test_c03_a_logout_with_a_wrong_csrf_token_is_403_and_the_session_stays(store):
    result = _run("logout_cases", store)
    _refused(result["wrong_csrf"], 403, "csrf_rejected")
    assert result["wrong_csrf_session_alive"] is True


@pytest.mark.docker
def test_c04_a_logout_is_204_revokes_the_session_and_clears_both_cookies(store):
    result = _run("logout_cases", store)
    done = result["logout"]
    assert done["status"] == 204 and done["text"] == "", done
    assert result["revoked_after_logout"] is True
    assert result["cleared"] == {"kroker_session": True, "kroker_csrf": True}, result["cleared"]


@pytest.mark.docker
def test_c05_the_old_session_cookie_is_401_after_logout(store):
    _refused(_run("logout_cases", store)["reused_after_logout"], 401, "unauthenticated")


# --- the contract's own files --------------------------------------------------------------------


def test_d01_the_pending_list_loses_the_three_routes_and_keeps_the_bootstrap():
    by_plane = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    pending = {operation for operations in by_plane.values() for operation in operations}
    still = [operation for operation in THREE if operation in pending]
    assert still == [], f"still pending: {still}"
    assert "identity_bootstrapOwner" in pending, "the bootstrap is still pending (CR-P3-04)"


@pytest.mark.docker
def test_d02_the_emitted_control_plane_carries_the_three_routes():
    paths = emitted("control-plane")["paths"]
    for path, verb, operation in (
        ("login", "get", "identity_startLogin"),
        ("callback", "get", "identity_completeLogin"),
        ("logout", "post", "identity_logoutSession"),
    ):
        held = paths.get(f"/api/v1/auth/{path}", {}).get(verb, {})
        assert held.get("operationId") == operation, path


@pytest.mark.docker
def test_a07_a_return_to_beyond_ascii_is_percent_encoded_in_location(store):
    """Found by conformance: the header carried the characters raw."""
    result = _run("login_dev_unicode", store)["unicode"]
    assert result["status"] == 302, result
    assert result["location"] == "/runs/%C2%A1%E2%98%83", result
