"""027 T407 part 1: sign-in (ADR-30, FR-ID-001..006, AS-ID-01/04/05). The logic, with no route yet.

Two halves. The protocol rows (`kroker_server.apps.identity.auth`: PKCE, the return path, the
provider's discovery, token exchange and id-token checks) run in this process against the stub
provider of oidc_stub.py, which signs with real keys. The database rows (`services`: the flow, the
session, CSRF, logout, cookies, the development person, the one-time Owner link) run in child
interpreters through sign_in_kit, against a migrated control store: docker-marked, as
test_models_match_ddl is.

Every row is RED until `auth.py` and `services.py` exist. The shapes the contract does not fix are
pinned here as assumptions, and marked where they appear: the names of the Django settings the
rows read (`DEV_PERSON`), the status and code of the refusals the contract does not name (an
unknown or expired login state is 400 validation_failed, like a state mismatch), and the encoding of
a stored SHA-256 (hex, or base64).
"""

from __future__ import annotations

import base64
import importlib
import json
import logging
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from oidc_stub import KID_RSA, Stub, b64url, compact, other_rsa_key, rsa_key
from sign_in_kit import COMPANY, PUBLIC_URL, child, control_database, oidc_env

from kroker_server.http.problems import ApiProblem  # noqa: E402 - the path is the test's own

REDIRECT = f"{PUBLIC_URL}/api/v1/auth/callback"
CLIENT = "kroker-test-console"
NONCE = "nonce-expected"
DEV_SETTINGS = "kroker_server.settings.dev"
PROD_SETTINGS = "kroker_server.settings.prod"


def _auth():
    return importlib.import_module("kroker_server.apps.identity.auth")


def _provider(stub: Stub, *, secret: str | None = None, redirect: str = REDIRECT):
    return _auth().Provider(
        issuer=stub.issuer,
        client_id=stub.client_id,
        client_secret=secret,
        redirect_uri=redirect,
        http=httpx.Client(timeout=10),
    )


def _grant(stub: Stub, provider) -> tuple[str, str, str]:
    """A login the way a browser makes it: the authorization URL, the redirect back with a code.
    Returns the verifier, the code and the state."""
    verifier, challenge = _auth().pkce()
    state = "state-" + b64url(verifier.encode())[:16]
    url = provider.authorization_url(state, NONCE, challenge)
    answer = httpx.get(url, follow_redirects=False, timeout=10)
    query = parse_qs(urlsplit(answer.headers["location"]).query)
    return verifier, query["code"][0], state


def _refusal(call) -> ApiProblem:
    with pytest.raises(ApiProblem) as info:
        call()
    return info.value


@pytest.fixture
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


# --- the stub itself: a control, so a RED row below is the service's and not the stub's ----------


@pytest.mark.parametrize("alg", ["RS256", "ES256"])
def test_s00_control_the_stub_signs_tokens_that_its_published_keys_verify(alg, stub):
    """The stub's own id tokens, checked with cryptography and the JWKS it serves. Independent of
    auth.py: if this fails, the stub is wrong, not the code under test."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec as ec_api
    from cryptography.hazmat.primitives.asymmetric import padding, utils
    from cryptography.hazmat.primitives.asymmetric import rsa as rsa_api
    from oidc_stub import challenge_of

    stub.alg = alg
    verifier = "v" * 43
    answer = httpx.get(
        f"{stub.issuer}/authorize",
        params={
            "response_type": "code",
            "client_id": stub.client_id,
            "redirect_uri": REDIRECT,
            "state": "s",
            "nonce": NONCE,
            "code_challenge": challenge_of(verifier),
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    code = parse_qs(urlsplit(answer.headers["location"]).query)["code"][0]
    token = httpx.post(
        f"{stub.issuer}/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT,
            "code_verifier": verifier,
            "client_id": stub.client_id,
        },
    ).json()["id_token"]
    header_part, payload_part, signature_part = token.split(".")
    header = json.loads(base64.urlsafe_b64decode(header_part + "=="))
    assert header["alg"] == alg
    key = next(
        k for k in httpx.get(f"{stub.issuer}/jwks").json()["keys"] if k["kid"] == header["kid"]
    )
    signing = f"{header_part}.{payload_part}".encode()
    signature = base64.urlsafe_b64decode(signature_part + "==")

    def unb64(value: str) -> int:
        return int.from_bytes(base64.urlsafe_b64decode(value + "=="), "big")

    if alg == "RS256":
        public = rsa_api.RSAPublicNumbers(unb64(key["e"]), unb64(key["n"])).public_key()
    else:
        public = ec_api.EllipticCurvePublicNumbers(
            unb64(key["x"]), unb64(key["y"]), ec_api.SECP256R1()
        ).public_key()
        raw = signature
        der = utils.encode_dss_signature(
            int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")
        )
    try:
        if alg == "RS256":
            public.verify(signature, signing, padding.PKCS1v15(), hashes.SHA256())
        else:
            public.verify(der, signing, ec_api.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        pytest.fail("the stub's signature does not verify under its own published key")


# --- auth.py: PKCE and the return path -----------------------------------------------------------


def test_a01_pkce_is_an_s256_pair_of_a_fresh_verifier_and_its_challenge():
    import hashlib

    verifier, challenge = _auth().pkce()
    assert 43 <= len(verifier) <= 128, len(verifier)
    assert set(verifier) <= set(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
    ), "a verifier outside the unreserved set of RFC 7636"
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    assert challenge == expected.rstrip(b"=").decode(), "the challenge is not S256 of the verifier"
    assert _auth().pkce() != (verifier, challenge), "two pairs must not be the same"


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        pytest.param(None, "/", id="default"),
        pytest.param("/", "/", id="root"),
        pytest.param("/projects/abc?view=list", "/projects/abc?view=list", id="path-and-query"),
        pytest.param("/work#top", "/work#top", id="fragment"),
    ],
)
def test_a02_a_console_path_is_kept_and_none_defaults_to_the_root(given, kept):
    assert _auth().safe_return_to(given) == kept


@pytest.mark.parametrize(
    "given",
    [
        pytest.param("", id="empty"),
        pytest.param("//evil.example/x", id="protocol-relative"),
        pytest.param("https://evil.example/", id="absolute"),
        pytest.param("evil.example", id="no-leading-slash"),
        pytest.param("/\\evil.example", id="backslash-after-slash"),
        pytest.param("/a\\b", id="backslash"),
        pytest.param("/a\nb", id="newline"),
        pytest.param("/a\tb", id="tab"),
        pytest.param("/a\x00b", id="nul"),
        pytest.param("/a\x7fb", id="delete"),
    ],
)
def test_a03_a_return_path_that_is_not_a_console_path_is_validation_failed(given):
    problem = _refusal(lambda: _auth().safe_return_to(given))
    assert problem.status == 400 and problem.code == "validation_failed", problem
    assert "evil" not in (problem.detail or ""), "the refusal echoed what the caller sent"


# --- auth.py: the provider -----------------------------------------------------------------------


def test_a04_the_discovery_document_must_name_the_configured_issuer(stub):
    stub.discovery_issuer = "https://someone-else.example"
    problem = _refusal(lambda: _provider(stub).authorization_url("s", NONCE, "c" * 43))
    assert problem.status == 400 and problem.code == "validation_failed", problem


def test_a04_a_discovery_that_fails_is_validation_failed(stub):
    stub.discovery_status = 500
    problem = _refusal(lambda: _provider(stub).authorization_url("s", NONCE, "c" * 43))
    assert problem.status == 400 and problem.code == "validation_failed", problem


def test_a05_the_authorization_url_carries_the_code_flow_with_pkce_and_the_nonce(stub):
    verifier, challenge = _auth().pkce()
    url = _provider(stub).authorization_url("state-a05", NONCE, challenge)
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == f"{stub.issuer}/authorize"
    query = {key: values[0] for key, values in parse_qs(parts.query).items()}
    assert query["response_type"] == "code"
    assert query["client_id"] == CLIENT
    assert query["redirect_uri"] == REDIRECT
    assert "openid" in query["scope"].split()
    assert query["state"] == "state-a05"
    assert query["nonce"] == NONCE
    assert query["code_challenge"] == challenge
    assert query["code_challenge_method"] == "S256"


def test_a06_the_token_request_sends_the_code_and_the_verifier_and_returns_the_id_token(stub):
    provider = _provider(stub)
    verifier, code, _ = _grant(stub, provider)
    id_token = provider.exchange(code, verifier)
    assert id_token.count(".") == 2, "an id token is three dot-separated segments"
    form = stub.recorded("/token")[-1]["form"]
    assert form["grant_type"] == "authorization_code"
    assert form["code"] == code
    assert form["code_verifier"] == verifier
    assert form["redirect_uri"] == REDIRECT
    assert form.get("client_id", CLIENT) == CLIENT


def test_a07_a_configured_client_secret_is_presented_to_the_token_endpoint(stub):
    stub.client_secret = "secret-a07-value"
    provider = _provider(stub, secret="secret-a07-value")
    verifier, code, _ = _grant(stub, provider)
    assert provider.exchange(code, verifier).count(".") == 2
    last = stub.recorded("/token")[-1]
    basic = last["authorization"] or ""
    in_basic = (
        base64.b64decode(basic.split(" ", 1)[1]).decode() if basic.startswith("Basic ") else ""
    )
    assert last["form"].get("client_secret") == "secret-a07-value" or (
        "secret-a07-value" in in_basic
    ), "the secret was not presented"


def test_a08_a_public_client_exchanges_with_no_secret(stub):
    provider = _provider(stub)
    verifier, code, _ = _grant(stub, provider)
    assert provider.exchange(code, verifier).count(".") == 2
    last = stub.recorded("/token")[-1]
    assert "client_secret" not in last["form"] and not last["authorization"]


def test_a09_a_token_endpoint_that_refuses_is_a_failed_exchange_and_tells_nothing(stub):
    stub.client_secret = "secret-a09-value"
    provider = _provider(stub, secret="secret-a09-value")
    verifier, code, _ = _grant(stub, provider)
    stub.token_status = 400  # the stub refuses every exchange from here on
    problem = _refusal(lambda: provider.exchange(code, verifier))
    assert problem.status == 400 and problem.code == "validation_failed", problem
    for secret in (code, verifier, "secret-a09-value"):
        assert secret not in problem.detail, "the refusal's detail carries a credential"


def test_a10_a_token_endpoint_that_fails_is_validation_failed(stub):
    provider = _provider(stub)
    verifier, code, _ = _grant(stub, provider)
    stub.token_status = 500
    problem = _refusal(lambda: provider.exchange(code, verifier))
    assert problem.status == 400 and problem.code == "validation_failed", problem


def test_a11_a_token_response_without_an_id_token_is_validation_failed(stub):
    provider = _provider(stub)
    verifier, code, _ = _grant(stub, provider)
    stub.token_body = {"access_token": "only-an-access-token", "token_type": "Bearer"}
    problem = _refusal(lambda: provider.exchange(code, verifier))
    assert problem.status == 400 and problem.code == "validation_failed", problem


def test_a12_a_valid_rs256_id_token_yields_its_claims(stub):
    provider = _provider(stub)
    verifier, code, _ = _grant(stub, provider)
    token = provider.exchange(code, verifier)
    claims = provider.verify(token, NONCE)
    assert claims["sub"] == "sub-ann"
    assert claims["iss"] == stub.issuer
    assert claims["aud"] == CLIENT
    assert claims["nonce"] == NONCE


def test_a13_a_valid_es256_id_token_yields_its_claims(stub):
    stub.alg = "ES256"
    provider = _provider(stub)
    verifier, code, _ = _grant(stub, provider)
    claims = provider.verify(provider.exchange(code, verifier), NONCE)
    assert claims["sub"] == "sub-ann" and claims["nonce"] == NONCE


def test_a14_an_audience_list_that_holds_the_client_is_accepted(stub):
    provider = _provider(stub)
    token = compact(_claims(stub, aud=["another-client", CLIENT]), key=rsa_key())
    assert provider.verify(token, NONCE)["sub"] == "sub-ann"


def _claims(stub: Stub, **changes) -> dict:
    """A complete, valid set of id-token claims; a value of None drops the claim."""
    now = int(time.time())
    claims = {
        "iss": stub.issuer,
        "aud": CLIENT,
        "sub": "sub-ann",
        "nonce": NONCE,
        "iat": now,
        "exp": now + 300,
    }
    for name, value in changes.items():
        if value is None:
            claims.pop(name, None)
        else:
            claims[name] = value
    return claims


def _tampered(token: str, **changes) -> str:
    """The token with its payload rewritten and its signature left as it was."""
    header, _, signature = token.split(".")
    payload = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
    payload.update(changes)
    body = b64url(json.dumps(payload, separators=(",", ":")).encode())
    return f"{header}.{body}.{signature}"


def _public_pem() -> bytes:
    from cryptography.hazmat.primitives import serialization

    return (
        rsa_key()
        .public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    )


# Each token a verify must refuse, built from the stub's issuer and client. The claims are valid
# unless the row breaks them.
REFUSED_TOKENS = {
    "alg-none": lambda s: compact(_claims(s), alg="none", kid=None),
    "hs256-keyed-by-the-public-key": lambda s: compact(
        _claims(s), alg="HS256", key=_public_pem(), kid=KID_RSA
    ),
    "rs512": lambda s: compact(_claims(s), alg="RS512", key=rsa_key()),
    "ps256": lambda s: compact(_claims(s), alg="PS256", key=rsa_key()),
    "unpublished-kid": lambda s: compact(_claims(s), key=rsa_key(), kid="not-published"),
    "signed-by-another-key": lambda s: compact(_claims(s), key=other_rsa_key(), kid=KID_RSA),
    "tampered-payload": lambda s: _tampered(compact(_claims(s), key=rsa_key()), sub="sub-mallory"),
    "wrong-issuer": lambda s: compact(_claims(s, iss="https://other.example"), key=rsa_key()),
    "wrong-audience": lambda s: compact(_claims(s, aud="another-client"), key=rsa_key()),
    "audience-list-without-client": lambda s: compact(
        _claims(s, aud=["another-client"]), key=rsa_key()
    ),
    "expired": lambda s: compact(_claims(s, exp=int(time.time()) - 60), key=rsa_key()),
    "no-expiry": lambda s: compact(_claims(s, exp=None), key=rsa_key()),
    "no-subject": lambda s: compact(_claims(s, sub=None), key=rsa_key()),
    "no-issuer": lambda s: compact(_claims(s, iss=None), key=rsa_key()),
    "no-audience": lambda s: compact(_claims(s, aud=None), key=rsa_key()),
    "wrong-nonce": lambda s: compact(_claims(s, nonce="nonce-replayed"), key=rsa_key()),
    "no-nonce": lambda s: compact(_claims(s, nonce=None), key=rsa_key()),
    "es256-header-over-an-rsa-signature": lambda s: compact(
        _claims(s), alg="RS256", key=rsa_key(), kid=KID_RSA, header={"alg": "ES256"}
    ),
}


@pytest.mark.parametrize("name", sorted(REFUSED_TOKENS))
def test_a15_an_id_token_that_fails_a_check_is_validation_failed(name, stub):
    token = REFUSED_TOKENS[name](stub)
    problem = _refusal(lambda: _provider(stub).verify(token, NONCE))
    assert problem.status == 400 and problem.code == "validation_failed", (name, problem)


def test_a16_a_refused_token_is_not_repeated_in_its_detail_or_the_log(stub, caplog):
    token = compact(_claims(stub, sub="sub-leak-check"), key=other_rsa_key(), kid=KID_RSA)
    caplog.set_level(logging.DEBUG)
    problem = _refusal(lambda: _provider(stub).verify(token, NONCE))
    assert problem.code == "validation_failed", problem
    for leaked in (token, token.split(".")[2]):
        assert leaked not in (problem.detail or ""), "the detail repeats the token"
        assert leaked not in caplog.text, "the log repeats the token"


# --- services.py: the sign-in flow ---------------------------------------------------------------


def _flow(stub: Stub, store: dict, probe: str, *, extra: dict | None = None) -> dict:
    """One child run of a flow probe against the stub and the store's control database."""
    environment = oidc_env(stub, dsn=store["dsn"])
    environment.update(extra or {})
    result = child(probe, env=environment)
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def signin_store():
    with control_database() as info:
        yield info


@pytest.mark.docker
def test_f01_the_login_redirects_to_the_provider_with_pkce_state_and_nonce(stub, signin_store):
    result = _flow(stub, signin_store, "start_ok")
    assert result["authorize_path"] == "/authorize", result
    assert result["response_type"] == "code"
    assert result["client_id"] == CLIENT
    assert result["redirect_uri"] == REDIRECT, "redirect_uri is <public>/api/v1/auth/callback"
    assert result["scope"] and "openid" in result["scope"].split()
    assert result["challenge_method"] == "S256"
    assert result["has_nonce"] is True
    assert result["login_state_is_state"] is True, (
        "the cookie must carry the state it is checked by"
    )


@pytest.mark.docker
def test_f02_the_stored_login_is_short_lived_and_holds_no_raw_state(stub, signin_store):
    result = _flow(stub, signin_store, "start_ok")
    assert result.get("row_found") is True, ("no sign_in_request row", result)
    assert result["row_company"] == COMPANY
    assert result["row_return_to"] == "/projects"
    assert result["row_ttl_seconds"] == 600, "a login lives ten minutes"
    assert result["row_challenge_matches_verifier"] is True, (
        "the stored verifier is not the PKCE one"
    )
    assert result["row_nonce_matches"] is True
    assert result["verifier_in_location"] is False, "the verifier must never reach the browser"
    assert result["state_stored_raw"] is False, "the state is stored as a hash only"
    assert result["state_stored_hashed"] is True


@pytest.mark.docker
def test_f03_a_bad_return_path_refuses_the_login_and_stores_nothing(stub, signin_store):
    result = _flow(stub, signin_store, "start_bad_return_to")
    assert result["refused"].get("status") == 400, result
    assert result["refused"].get("code") == "validation_failed", result
    assert result["requests_added"] == 0
    assert "evil" not in str(result["refused"].get("detail", ""))


@pytest.mark.docker
def test_f04_the_company_comes_from_the_environment(stub, signin_store):
    result = _flow(
        stub, signin_store, "start_company_from_env", extra={"KROKER_COMPANY_ID": "acme-co"}
    )
    assert result["session_company"] == "acme-co", result
    assert result["person_company"] == "acme-co"


@pytest.mark.docker
def test_f05_a_completed_login_stores_a_session_by_hash_for_twelve_hours(stub, signin_store):
    result = _flow(stub, signin_store, "complete_ok")
    assert result["session_row_found"] is True, result
    assert result["session_hash_stored"] is True, "the session token is stored as a hash only"
    assert result["csrf_hash_stored"] is True, "the CSRF token is stored as a hash only"
    assert result["session_ttl_hours"] == 12
    assert result["session_revoked"] is False
    assert result["return_to"] == "/work"


@pytest.mark.docker
def test_f06_a_completed_login_creates_the_person_from_the_token(stub, signin_store):
    result = _flow(stub, signin_store, "complete_ok")
    assert result["person_found"] is True, result
    assert result["person_id_is_usr"] is True, "a new person's id starts usr_"
    assert result["person_email"] == "ann@example.test"
    assert result["person_display_name"] == "Ann Example"
    assert result["session_person_matches"] is True


@pytest.mark.docker
def test_f07_no_raw_token_is_stored_and_the_login_row_is_consumed(stub, signin_store):
    result = _flow(stub, signin_store, "complete_ok")
    assert result["raw_tokens_stored"] is False, "a session or CSRF token was stored raw"
    assert result["request_consumed"] is True, "the login row must go once it completes"


@pytest.mark.docker
def test_f08_a_state_that_is_not_the_cookie_is_refused_and_makes_no_session(stub, signin_store):
    result = _flow(stub, signin_store, "complete_state_mismatch")
    assert result["refused"].get("status") == 400, result
    assert result["refused"].get("code") == "validation_failed", result
    assert result["sessions_added"] == 0


@pytest.mark.docker
def test_f09_a_state_that_was_never_issued_is_refused_and_makes_no_session(stub, signin_store):
    result = _flow(stub, signin_store, "complete_unknown_state")
    assert result["refused"].get("status") == 400, result  # assumption: validation_failed, as above
    assert result["refused"].get("code") == "validation_failed", result
    assert result["sessions_added"] == 0


@pytest.mark.docker
def test_f10_an_expired_login_is_refused_and_makes_no_session(stub, signin_store):
    result = _flow(stub, signin_store, "complete_expired")
    assert result["refused"].get("status") == 400, result  # assumption: validation_failed
    assert result["refused"].get("code") == "validation_failed", result
    assert result["sessions_added"] == 0


@pytest.mark.docker
def test_f11_a_login_completed_twice_succeeds_once(stub, signin_store):
    stub.allow_code_reuse = True  # the service's own single use is what is under test
    result = _flow(stub, signin_store, "replay_twice")
    assert result["first_ok"] is True, result
    assert result["second"].get("status") == 400, result
    assert result["second"].get("code") == "validation_failed", result
    assert result["sessions_added"] == 1, "the replay made a second session"


@pytest.mark.docker
def test_f12_eight_concurrent_completions_of_one_login_yield_one_session(stub, signin_store):
    stub.allow_code_reuse = True
    result = _flow(stub, signin_store, "replay_concurrent")
    assert result["successes"] == 1, result
    assert result["sessions_added"] == 1, result
    codes = {refusal.get("code") for refusal in result["refusals"]}
    assert codes <= {"validation_failed", "provider_refused"}, result["refusals"]
    assert not any("unexpected" in refusal for refusal in result["refusals"]), result["refusals"]


@pytest.mark.docker
def test_f13_the_same_subject_signing_in_again_reuses_its_person(stub, signin_store):
    result = _flow(stub, signin_store, "person_reused")
    assert result["persons_for_subject"] == 1, result


@pytest.mark.docker
def test_f14_a_new_subject_is_a_new_person(stub, signin_store):
    stub.subjects = ["sub-first", "sub-second"]
    result = _flow(stub, signin_store, "person_new_subject")
    assert result["both_found"] is True, result
    assert result["distinct_ids"] is True


@pytest.mark.docker
def test_f15_a_session_is_live_until_revoked_or_expired_and_unknown_is_none(stub, signin_store):
    result = _flow(stub, signin_store, "session_person_states")
    assert result["live"] is True, result
    assert result["revoked"] is None, "a revoked session still resolves to a person"
    assert result["expired"] is None, "an expired session still resolves to a person"
    assert result["unknown"] is None


# --- services.py: CSRF and the session on each request -------------------------------------------


@pytest.fixture(scope="module")
def session_run():
    with control_database() as info, Stub(client_id=CLIENT) as running:
        yield _flow(running, info, "require_session_cases")


@pytest.mark.docker
def test_f16_a_request_with_no_session_or_a_bad_one_is_unauthenticated(session_run):
    assert session_run["get_no_cookie"] == {"status": 401, "code": "unauthenticated"}, session_run
    assert session_run["get_invalid_cookie"] == {"status": 401, "code": "unauthenticated"}
    assert "person" in session_run["get_valid"], session_run["get_valid"]


@pytest.mark.docker
@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_f17_a_write_without_the_csrf_header_is_refused(method, session_run):
    """FR-ID-001: every unsafe method needs the session's CSRF token in X-CSRF-Token."""
    assert session_run[f"{method}_no_header"] == {"status": 403, "code": "csrf_rejected"}, (
        session_run.get(f"{method}_no_header")
    )


@pytest.mark.docker
@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_f18_a_wrong_or_borrowed_csrf_token_is_refused(method, session_run):
    refused = {"status": 403, "code": "csrf_rejected"}
    assert session_run[f"{method}_wrong_header"] == refused, session_run[f"{method}_wrong_header"]
    assert session_run[f"{method}_session_as_header"] == refused, "the session token is no CSRF"
    assert session_run[f"{method}_other_session_header"] == refused, "another session's CSRF"


@pytest.mark.docker
@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_f19_a_write_with_the_session_csrf_token_is_let_through(method, session_run):
    assert "person" in session_run[f"{method}_right_header"], session_run[f"{method}_right_header"]
    assert session_run[f"{method}_right_header"]["person"] == session_run["valid_person"]


@pytest.mark.docker
def test_f20_logout_ends_the_session_for_good_and_needs_the_csrf_token(stub, signin_store):
    result = _flow(stub, signin_store, "logout_cases")
    assert result["after_logout_person"] is None, "the session still resolves after logout"
    assert result["old_cookie_refused"] == {"status": 401, "code": "unauthenticated"}, result
    assert result["logout_without_csrf"].get("code") == "csrf_rejected", result
    assert result["second_still_live"] is True, "a refused logout must end nothing"


# --- services.py: cookies ------------------------------------------------------------------------


@pytest.mark.docker
def test_f21_the_session_cookie_is_http_only_secure_lax_and_root_scoped(stub, signin_store):
    cookie = _flow(stub, signin_store, "cookies_cases")["session_cookie"]
    assert cookie is not None, "no kroker_session cookie was set"
    assert cookie["httponly"] is True, "the session token must not be readable by page scripts"
    assert cookie["secure"] is True
    assert cookie["samesite"].lower() == "lax"
    assert cookie["path"] == "/"
    assert cookie["value"], "the session cookie carries no value"


@pytest.mark.docker
def test_f22_the_csrf_cookie_is_the_only_one_scripts_can_read_and_it_holds_no_session(
    stub, signin_store
):
    result = _flow(stub, signin_store, "cookies_cases")
    csrf = result["csrf_cookie"]
    assert csrf is not None, "no kroker_csrf cookie was set"
    assert csrf["httponly"] is False, "the console reads the CSRF token from its cookie"
    assert csrf["secure"] is True and csrf["samesite"].lower() == "lax" and csrf["path"] == "/"
    assert result["script_readable_cookies"] == ["kroker_csrf"], (
        "a cookie that scripts can read holds more than the CSRF token"
    )
    assert result["session_token_in_script_readable"] is False


@pytest.mark.docker
def test_f23_clearing_the_cookies_empties_them_and_expires_them(stub, signin_store):
    result = _flow(stub, signin_store, "cookies_cases")
    for name in ("cleared_session", "cleared_csrf"):
        cleared = result[name]
        assert cleared is not None, f"{name} was not cleared"
        assert cleared["value"] == "", f"{name} still carries a value"
        expired = cleared["max_age"] in (0, "0") or "1970" in str(cleared["expires"])
        assert expired, f"{name} is not expired"


# --- services.py: the development person and the one-time Owner link -----------------------------


@pytest.mark.docker
def test_f24_the_development_person_is_refused_when_an_issuer_is_configured(stub, signin_store):
    result = _flow(stub, signin_store, "dev_refused", extra={"KROKER_PUBLIC_URL": PUBLIC_URL})
    assert result["refused"].get("status") == 400, result
    assert result["refused"].get("code") == "validation_failed", result
    assert result["sessions_added"] == 0


@pytest.mark.docker
def test_f25_the_development_person_is_refused_in_the_prod_profile(signin_store):
    environment = {"KROKER_CONTROL_DSN": signin_store["dsn"], "KROKER_PUBLIC_URL": PUBLIC_URL}
    result = child("dev_refused", env=environment, settings=PROD_SETTINGS)
    assert "crash" not in result, result["crash"]
    assert result["refused"].get("status") == 400, result
    assert result["refused"].get("code") == "validation_failed", result


@pytest.mark.docker
def test_f26_an_audit_entry_without_a_project_is_a_company_row_and_a_membership_is_not(
    stub, signin_store
):
    result = _flow(stub, signin_store, "audit_null_project")
    assert result.get("company_row_write") == "created", result
    assert result["company_rows_added"] == 1, "the company-wide audit row was not written"
    refused = result["null_membership_refused"]
    assert str(refused.get("unexpected", "")).startswith("OutOfScope"), (
        "a NOT NULL scope column took NULL",
        refused,
    )


@pytest.fixture(scope="module")
def bootstrap_run():
    """The one-time Owner link, once: two people sign in, one link, a race, then the refusals."""
    with control_database() as info, Stub(client_id=CLIENT) as running:
        running.subjects = ["sub-owner-one", "sub-owner-two"]
        yield _flow(running, info, "bootstrap_sequence")


@pytest.mark.docker
def test_f27_the_link_is_stored_as_a_hash_and_company_absent_until_bootstrap(bootstrap_run):
    assert "crash" not in bootstrap_run, bootstrap_run["crash"]
    assert bootstrap_run["company_rows_before"] == 0
    assert bootstrap_run["token_stored_raw"] is False, "the link is stored raw"
    assert bootstrap_run["token_hash_stored"] is True, "the link's hash is not stored"


@pytest.mark.docker
def test_f28_one_link_makes_exactly_one_owner_even_when_completed_concurrently(bootstrap_run):
    assert bootstrap_run["race_successes"] == 1, bootstrap_run
    assert bootstrap_run["race_refusal_codes"] == ["bootstrap_link_invalid"], bootstrap_run
    assert bootstrap_run["race_refusal_status"] == [403], bootstrap_run
    assert bootstrap_run["owner_memberships"] == 1, "more than one Owner membership was written"


@pytest.mark.docker
def test_f29_the_owner_is_the_person_who_completed_the_link_and_is_returned_as_a_principal(
    bootstrap_run,
):
    assert bootstrap_run["winner_is_one_of_two"] is True, bootstrap_run
    owner = bootstrap_run["owner_result"]
    assert set(owner) == {"id", "kind", "display_name"}, owner
    assert owner["kind"] == "person"
    assert owner["display_name"] == "Ann Example"


@pytest.mark.docker
def test_f30_the_company_row_is_created_and_the_link_is_spent(bootstrap_run):
    assert bootstrap_run["company_rows_after"] == 1, "the company row was not created"
    assert bootstrap_run["link_used"] is True, "the link is not marked used"


@pytest.mark.docker
def test_f31_the_bootstrap_is_audited_as_a_company_row(bootstrap_run):
    assert bootstrap_run["audit_company_rows"] >= 1, "the bootstrap left no company-wide audit row"


@pytest.mark.docker
def test_f31b_the_bootstrap_audit_row_uses_a_channel_from_the_contract_enum(bootstrap_run):
    """AS-ID-05 audit: the channel is a kroker_api Channel member ('browser'), and the audit log is
    append-only, so a wrong channel cannot be corrected later."""
    from kroker_api.control_plane.core import Channel

    channels = bootstrap_run["bootstrap_audit_channels"]
    assert channels, "the bootstrap wrote no audit row for company.bootstrap_owner"
    members = {member.value for member in Channel}
    assert all(channel in members for channel in channels), (
        f"audit channel(s) {channels} are not Channel members {sorted(members)}"
    )
    assert channels == ["browser"], f"the bootstrap is a browser action, got {channels}"


@pytest.mark.docker
def test_f32_a_spent_link_and_an_existing_owner_refuse_the_bootstrap(bootstrap_run):
    refused = {"status": 403, "code": "bootstrap_link_invalid"}

    def status_and_code(result: dict) -> dict:
        return {key: result.get(key) for key in ("status", "code")}

    assert status_and_code(bootstrap_run["replay_after_win"]) == refused, bootstrap_run[
        "replay_after_win"
    ]
    assert status_and_code(bootstrap_run["second_link_after_owner"]) == refused, (
        "a link was made with an Owner"
    )
    assert status_and_code(bootstrap_run["unknown_token"]) == refused, bootstrap_run[
        "unknown_token"
    ]


# --- services.py: the development person on a fresh install --------------------------------------


@pytest.fixture(scope="module")
def dev_fresh_run():
    with control_database() as info:
        run = child(
            "dev_fresh", env={"KROKER_CONTROL_DSN": info["dsn"], "KROKER_PUBLIC_URL": PUBLIC_URL}
        )
        assert "crash" not in run, run["crash"]
        yield run


@pytest.fixture(scope="module")
def dev_owner_run():
    with control_database() as info:
        run = child(
            "dev_owner_exists",
            env={"KROKER_CONTROL_DSN": info["dsn"], "KROKER_PUBLIC_URL": PUBLIC_URL},
        )
        assert "crash" not in run, run["crash"]
        yield run


@pytest.mark.docker
def test_f33_the_development_person_is_made_company_owner_when_nobody_is(dev_fresh_run):
    assert "crash" not in dev_fresh_run, dev_fresh_run["crash"]
    assert dev_fresh_run["first_person_found"] is True, dev_fresh_run
    assert dev_fresh_run["persons_after_first"] == 1
    assert dev_fresh_run["owner_rows_after_first"] == 1, "the development person is not the Owner"


@pytest.mark.docker
def test_f34_a_second_development_sign_in_is_the_same_person_with_no_second_owner(dev_fresh_run):
    assert dev_fresh_run["same_person_again"] is True, dev_fresh_run
    assert dev_fresh_run["persons_after_second"] == 1
    assert dev_fresh_run["owner_rows_after_second"] == 1


@pytest.mark.docker
def test_f35_the_development_person_is_not_made_owner_when_one_exists(dev_owner_run):
    assert "crash" not in dev_owner_run, dev_owner_run["crash"]
    assert dev_owner_run["dev_person_found"] is True, dev_owner_run
    assert dev_owner_run["dev_person_is_owner"] is False, "a second Owner was made"
    assert dev_owner_run["owner_rows"] == 1


# --- settings: when the development person exists at all -----------------------------------------


@pytest.mark.parametrize(
    ("settings", "environment", "expected"),
    [
        pytest.param(DEV_SETTINGS, {}, True, id="dev-without-an-issuer"),
        pytest.param(
            DEV_SETTINGS,
            {"KROKER_OIDC_ISSUER": "http://127.0.0.1:9", "KROKER_OIDC_CLIENT_ID": CLIENT},
            False,
            id="dev-with-an-issuer",
        ),
        pytest.param(PROD_SETTINGS, {}, False, id="prod-without-an-issuer"),
    ],
)
def test_f36_the_development_person_is_only_in_dev_and_only_without_an_issuer(
    settings, environment, expected
):
    result = child("dev_person_setting", env=environment, settings=settings)
    assert "crash" not in result, result["crash"]
    assert result["DEV_PERSON"] is expected, result
