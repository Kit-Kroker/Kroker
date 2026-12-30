"""027 T407 part 1 (BE-4): sign-in under hostile input, beyond test_sign_in.py.

Contract: .workspace/tmp/be4/t407/contract.md (ADR-30, FR-ID-001..006, AS-ID-01/04/05). Round A
covers the basic checks; these rows add forged and malformed id tokens, open redirects, login CSRF
and state abuse, session fixation and CSRF confusion, bootstrap races, and secrets in logs and
problems. The protocol rows run in this process against oidc_stub's real keys; the database rows
run in child interpreters (PROBE, logging at DEBUG), docker-marked. Every row is RED until
`auth.py` and `services.py` exist.

Assumptions the contract does not fix:
- a refused sign-in step is 400 validation_failed (as in test_sign_in.py); a refused code
  exchange is 400 validation_failed too (403 is the provider refusing the sign-in);
- session and CSRF tokens are at least 43 characters;
- no leeway: an exp one second in the past is expired;
- a crit header naming an unknown extension is refused;
- the state in the authorization URL is the value the login cookie holds.
"""

from __future__ import annotations

import base64
import importlib
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding
from oidc_stub import KID_EC, KID_RSA, Stub, b64url, compact, ec_key, other_rsa_key, rsa_key
from sign_in_kit import PUBLIC_URL, control_database, oidc_env

from kroker_server.http.problems import ApiProblem  # noqa: E402 - the path is the test's own

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "src"
CLIENT = "kroker-test-console"
SECRET = "SECRET-CLIENT-t407"
REDIRECT = f"{PUBLIC_URL}/api/v1/auth/callback"
NONCE = "nonce-expected"


PROBE = r"""
import base64
import hashlib
import json
import logging
import sys
import threading
from urllib.parse import parse_qs, urlsplit

import django

django.setup()

import httpx
from django.db import connection
from django.test import RequestFactory

from kroker_server.apps.identity import services

MODE = sys.argv[1]
COMPANY = "company"
KEEP = object()
RESULTS = {"errors": []}
SENSITIVE = []
STATE = {}
logging.basicConfig(level=logging.DEBUG, stream=sys.stderr, format="%(name)s %(message)s")


def keep(*values):
    SENSITIVE.extend(value for value in values if isinstance(value, str) and value)


def refused(call):
    try:
        call()
    except Exception as error:
        if type(error).__name__ == "ApiProblem":
            detail = getattr(error, "detail", None) or ""
            return {"problem": {"status": error.status, "code": error.code, "detail": detail}}
        return {"raised": type(error).__name__, "message": str(error)[:300]}
    return {"returned": True}


def count(sql, params):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()[0]


def sessions():
    return count("SELECT count(*) FROM sign_in_session WHERE company_id = %s", [COMPANY])


def requests():
    return count("SELECT count(*) FROM sign_in_request WHERE company_id = %s", [COMPANY])


def param(url, name):
    return parse_qs(urlsplit(url).query)[name][0]


def start(return_to="/work"):
    started = services.start_sign_in(return_to)
    keep(started.login_state)
    return started


# The probe's browser hop: httpx and httpcore log the redirect's headers (state and code), so both
# are quiet for the hop only; the product's own calls run outside the window and stay logged.
def browser_hop(url):
    quiet = [logging.getLogger("httpx"), logging.getLogger("httpcore")]
    levels = [logger.level for logger in quiet]
    for logger in quiet:
        logger.setLevel(logging.WARNING)
    try:
        return httpx.get(url, follow_redirects=False, timeout=10)
    finally:
        for logger, level in zip(quiet, levels):
            logger.setLevel(level)


def authorize(started):
    answer = browser_hop(started.location)
    location = answer.headers["location"]
    code, state = param(location, "code"), param(location, "state")
    keep(code, state)
    return code, state


def complete_with(started, code=KEEP, state=KEEP, cookie=KEEP):
    real_code = real_state = None
    if code is KEEP or state is KEEP:
        real_code, real_state = authorize(started)
    return services.complete_sign_in(
        real_code if code is KEEP else code,
        real_state if state is KEEP else state,
        started.login_state if cookie is KEEP else cookie,
    )


def signed_in(return_to="/work"):
    started = start(return_to)
    code, state = authorize(started)
    signed = services.complete_sign_in(code, state, started.login_state)
    keep(signed.session_token, signed.csrf_token)
    return signed


def record(name, call):
    before_sessions, before_requests = sessions(), requests()
    outcome = refused(call)
    outcome["sessions_added"] = sessions() - before_sessions
    outcome["requests_added"] = requests() - before_requests
    RESULTS[name] = outcome


def race(size, make, pick):
    outcomes, lock = [], threading.Lock()
    barrier = threading.Barrier(size, timeout=60)

    def worker(index):
        try:
            barrier.wait()
            try:
                outcome = {"value": pick(make(index)())}
            except Exception as error:
                outcome = {
                    "error": type(error).__name__,
                    "code": getattr(error, "code", None),
                    "status": getattr(error, "status", None),
                }
        finally:
            connection.close()
        with lock:
            outcomes.append((index, outcome))

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(size)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return [outcome for _, outcome in sorted(outcomes, key=lambda item: item[0])]


def control_login():
    signed = signed_in("/control")
    STATE["control"] = signed
    RESULTS["control:login"] = {
        "return_to": signed.return_to,
        "session_live": services.session_person(signed.session_token) is not None,
    }


def login_cases():
    def cookie_of_another():
        a, b = start("/a"), start("/b")
        return complete_with(a, cookie=b.login_state)

    def no_cookie():
        return complete_with(start(), cookie=None)

    def empty_state_and_cookie():
        return complete_with(start(), state="", cookie="")

    def state_case_changed():
        a = start()
        return complete_with(a, state=param(a.location, "state").upper(), cookie=a.login_state)

    def state_truncated():
        a = start()
        cut = param(a.location, "state")[:-1]
        return complete_with(a, state=cut, cookie=cut)

    def code_of_another():
        a, b = start(), start()
        other_code, _ = authorize(b)
        return complete_with(a, code=other_code)

    def open_redirect_at_start():
        return start("//evil.example/x")

    cases = {
        "login:cookie_of_another": cookie_of_another,
        "login:no_cookie": no_cookie,
        "login:empty_state_and_cookie": empty_state_and_cookie,
        "login:state_case_changed": state_case_changed,
        "login:state_truncated": state_truncated,
        "login:code_of_another": code_of_another,
        "login:open_redirect_at_start": open_redirect_at_start,
    }
    for name, call in cases.items():
        record(name, call)


def replay_case():
    a = start("/replay")
    code, state = authorize(a)
    first = services.complete_sign_in(code, state, a.login_state)
    keep(first.session_token, first.csrf_token)
    second = refused(lambda: services.complete_sign_in(code, state, a.login_state))
    RESULTS["replay:second_use"] = {
        **second,
        "first_session_live": services.session_person(first.session_token) is not None,
    }


def concurrency_case():
    starts = [start(f"/p{index}") for index in range(8)]
    pairs = [authorize(started) for started in starts]

    def make(index):
        code, state = pairs[index]
        return lambda: services.complete_sign_in(code, state, starts[index].login_state)

    def pick(signed):
        keep(signed.session_token, signed.csrf_token)
        return {"return_to": signed.return_to, "session_token": signed.session_token}

    outcomes = race(8, make, pick)
    RESULTS["race:concurrent_logins"] = {
        "outcomes": outcomes,
        "subject_persons": count(
            "SELECT count(*) FROM person WHERE company_id = %s AND oidc_subject = %s",
            [COMPANY, "sub-ann"],
        ),
    }


def fixation_case():
    a = start("/fix")
    code, state = authorize(a)
    signed = services.complete_sign_in(code, state, a.login_state)
    keep(signed.session_token, signed.csrf_token)
    other = signed_in("/fix2")
    request_values = {code, state, a.login_state}
    RESULTS["session:fresh"] = {
        "distinct": signed.session_token != other.session_token,
        "overlaps_request": signed.session_token in request_values
        or signed.csrf_token in request_values,
        "csrf_differs": signed.csrf_token != signed.session_token,
        "session_length": len(signed.session_token),
        "csrf_length": len(signed.csrf_token),
    }


def request_for(method, cookies, header=None, query="", data=b""):
    headers = {} if header is None else {"HTTP_X_CSRF_TOKEN": header}
    path = "/api/v1/probe" + (f"?{query}" if query else "")
    request = RequestFactory().generic(
        method, path, data=data, content_type="application/x-www-form-urlencoded", **headers
    )
    request.COOKIES = cookies
    return request


def request_cases():
    signed = signed_in("/req")
    session, csrf = signed.session_token, signed.csrf_token
    both = {"kroker_session": session, "kroker_csrf": csrf}
    swapped = {"kroker_session": csrf, "kroker_csrf": session}
    hash_hex = hashlib.sha256(csrf.encode()).hexdigest()
    hash_b64 = base64.urlsafe_b64encode(hashlib.sha256(csrf.encode()).digest()).decode()
    cases = {
        "control_get_without_header": ("GET", both, None, "", b""),
        "control_post_with_header": ("POST", both, csrf, "", b""),
        "post_without_header": ("POST", both, None, "", b""),
        "header_is_session_token": ("POST", both, session, "", b""),
        "header_is_csrf_hash_hex": ("POST", both, hash_hex, "", b""),
        "header_is_csrf_hash_base64": ("POST", both, hash_b64, "", b""),
        "header_is_uppercase": ("POST", both, csrf.upper(), "", b""),
        "header_is_empty": ("POST", both, "", "", b""),
        "token_in_query_only": ("POST", both, None, f"X-CSRF-Token={csrf}", b""),
        "token_in_form_body_only": ("POST", both, None, "", f"X-CSRF-Token={csrf}".encode()),
        "put_without_header": ("PUT", both, None, "", b""),
        "patch_without_header": ("PATCH", both, None, "", b""),
        "delete_without_header": ("DELETE", both, None, "", b""),
        "csrf_cookie_without_session": ("POST", {"kroker_csrf": csrf}, csrf, "", b""),
        "session_and_csrf_cookies_swapped": ("POST", swapped, csrf, "", b""),
    }
    for name, (method, cookies, header, query, data) in cases.items():
        request = request_for(method, cookies, header, query, data)
        RESULTS[f"req:{name}"] = refused(lambda request=request: services.require_session(request))


def detail_case():
    control = STATE["control"]
    secret_session = "SECRET-SESSION-t407-" + "s" * 24
    secret_csrf = "SECRET-CSRF-t407-" + "c" * 24
    RESULTS["detail:session_cookie"] = refused(
        lambda: services.require_session(request_for("GET", {"kroker_session": secret_session}))
    )
    RESULTS["detail:csrf_header"] = refused(
        lambda: services.require_session(
            request_for(
                "POST",
                {"kroker_session": control.session_token, "kroker_csrf": control.csrf_token},
                header=secret_csrf,
            )
        )
    )


def logout_case():
    signed = signed_in("/logout")
    both = {"kroker_session": signed.session_token, "kroker_csrf": signed.csrf_token}
    csrf = signed.csrf_token
    RESULTS["logout:control"] = refused(
        lambda: services.logout(request_for("POST", both, header=csrf))
    )
    RESULTS["logout:post_after_is_401"] = refused(
        lambda: services.require_session(request_for("POST", both, header=csrf))
    )
    RESULTS["logout:session_is_none"] = {
        "none": services.session_person(signed.session_token) is None
    }


def bootstrap_race_case():
    persons = [
        services.session_person(signed_in(f"/b{index}").session_token) for index in range(8)
    ]
    token = services.create_bootstrap_link()
    keep(token)

    def make(index):
        return lambda: services.bootstrap_owner(persons[index], token)

    outcomes = race(8, make, lambda owner: dict(owner))
    RESULTS["bootstrap:race_distinct_persons"] = {
        "outcomes": outcomes,
        "owners": count(
            "SELECT count(*) FROM membership WHERE company_id = %s AND role = 'owner'",
            [COMPANY],
        ),
        "companies": count("SELECT count(*) FROM company WHERE company_id = %s", [COMPANY]),
        "unused_links": count(
            "SELECT count(*) FROM bootstrap_link WHERE company_id = %s AND used_at IS NULL",
            [COMPANY],
        ),
    }


def bootstrap_links_case():
    signed = signed_in("/links")
    person = services.session_person(signed.session_token)
    created = race(8, lambda index: services.create_bootstrap_link, lambda token: token)
    tokens = [outcome.get("value") for outcome in created]
    keep(*[token for token in tokens if token])
    first = tokens[0]
    RESULTS["link:concurrent_create"] = {
        "outcomes": created,
        "distinct": len({token for token in tokens if token}),
        "rows": count("SELECT count(*) FROM bootstrap_link WHERE company_id = %s", [COMPANY]),
    }
    RESULTS["link:session_token_as_link"] = refused(
        lambda: services.bootstrap_owner(person, signed.session_token)
    )
    RESULTS["link:csrf_token_as_link"] = refused(
        lambda: services.bootstrap_owner(person, signed.csrf_token)
    )
    RESULTS["link:hash_as_link_hex"] = refused(
        lambda: services.bootstrap_owner(person, hashlib.sha256(first.encode()).hexdigest())
    )
    RESULTS["link:hash_as_link_base64"] = refused(
        lambda: services.bootstrap_owner(
            person,
            base64.urlsafe_b64encode(hashlib.sha256(first.encode()).digest()).decode(),
        )
    )
    RESULTS["link:first_succeeds"] = refused(lambda: services.bootstrap_owner(person, first))
    for index, token in enumerate(tokens[1:], start=1):
        RESULTS[f"link:later_{index}"] = refused(
            lambda token=token: services.bootstrap_owner(person, token)
        )
    RESULTS["link:unknown_token"] = refused(lambda: services.bootstrap_owner(person, "u" * 43))
    RESULTS["link:spent_token"] = refused(lambda: services.bootstrap_owner(person, first))
    RESULTS["link:owners"] = {
        "value": count(
            "SELECT count(*) FROM membership WHERE company_id = %s AND role = 'owner'",
            [COMPANY],
        )
    }


def steps(*functions):
    for function in functions:
        try:
            function()
        except Exception as error:
            RESULTS["errors"].append(f"{function.__name__}: {type(error).__name__}: {error}"[:400])


if MODE == "login":
    steps(
        control_login,
        login_cases,
        replay_case,
        concurrency_case,
        fixation_case,
        request_cases,
        detail_case,
        logout_case,
    )
elif MODE == "bootstrap_race":
    steps(bootstrap_race_case)
else:
    steps(bootstrap_links_case)
RESULTS["sensitive"] = SENSITIVE
print(json.dumps(RESULTS, sort_keys=True, default=str))
"""


def _child(mode: str, store: dict, stub: Stub) -> dict:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_", "PYTHONPATH"))
    }
    environment.update(oidc_env(stub, dsn=store["dsn"]))
    environment["PYTHONPATH"] = str(SRC)
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_server.settings.dev"
    done = subprocess.run(
        [sys.executable, "-c", PROBE, mode],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=900,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:], "stderr": done.stderr}
    result = json.loads(lines[-1])
    result["stderr"] = done.stderr
    return result


def _entry(run: dict, key: str) -> dict:
    if "crash" in run:
        pytest.fail(f"the child crashed:\n{run['crash']}", pytrace=False)
    if key not in run:
        pytest.fail(
            f"the child reported nothing for {key!r}; section errors: {run.get('errors')}",
            pytrace=False,
        )
    return run[key]


def _problem_is(entry: dict, status: int, code: str) -> bool:
    problem = entry.get("problem") or {}
    return problem.get("status") == status and problem.get("code") == code


# --- protocol: the in-process helpers and the stub -----------------------------------------------


def _auth():
    return importlib.import_module("kroker_server.apps.identity.auth")


def _provider(stub: Stub):
    return _auth().Provider(
        issuer=stub.issuer,
        client_id=stub.client_id,
        client_secret=SECRET,
        redirect_uri=REDIRECT,
        http=httpx.Client(timeout=10),
    )


def _grant(stub: Stub, provider) -> tuple[str, str, str]:
    """A login the way a browser makes it. Returns the verifier, the code and the state."""
    verifier, challenge = _auth().pkce()
    state = "state-" + b64url(verifier.encode())[:16]
    url = provider.authorization_url(state, NONCE, challenge)
    answer = httpx.get(url, follow_redirects=False, timeout=10)
    location = answer.headers["location"]
    code = parse_qs(urlsplit(location).query)["code"][0]
    return verifier, code, state


def _refusal(call) -> ApiProblem:
    with pytest.raises(ApiProblem) as info:
        call()
    return info.value


@pytest.fixture
def stub():
    with Stub(client_id=CLIENT, client_secret=SECRET) as running:
        yield running


def _claims(stub: Stub, **changes: Any) -> dict:
    """A complete, valid set of id-token claims; a value of None drops the claim."""
    now = int(time.time())
    claims: dict[str, Any] = {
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


def _seal(header: dict | bytes, payload: dict | bytes, signature: bytes = b"") -> str:
    parts = [
        value if isinstance(value, bytes) else json.dumps(value, separators=(",", ":")).encode()
        for value in (header, payload)
    ]
    return f"{b64url(parts[0])}.{b64url(parts[1])}.{b64url(signature)}"


def _signing_input(header: dict, payload: dict) -> bytes:
    head = b64url(json.dumps(header, separators=(",", ":")).encode())
    body = b64url(json.dumps(payload, separators=(",", ":")).encode())
    return f"{head}.{body}".encode("ascii")


def _rs256(signing: bytes) -> bytes:
    return rsa_key().sign(signing, padding.PKCS1v15(), hashes.SHA256())


def _public_jwk(private) -> dict[str, str]:
    numbers = private.public_key().public_numbers()
    return {
        "kty": "RSA",
        "n": b64url(numbers.n.to_bytes(256, "big")),
        "e": b64url(numbers.e.to_bytes(3, "big")),
    }


def _resigned(token: str, change) -> str:
    head, body, signature = token.split(".")
    raw = base64.urlsafe_b64decode(signature + "==")
    return f"{head}.{body}.{b64url(change(raw))}"


def _with_payload(token: str, payload_part: str) -> str:
    head, _, signature = token.split(".")
    return f"{head}.{payload_part}.{signature}"


def _without_alg(stub: Stub) -> str:
    header = {"typ": "JWT", "kid": KID_RSA}
    signing = _signing_input(header, _claims(stub))
    return f"{signing.decode()}.{b64url(_rs256(signing))}"


def _es256_der(stub: Stub) -> str:
    header = {"alg": "ES256", "typ": "JWT", "kid": KID_EC}
    signing = _signing_input(header, _claims(stub))
    der = ec_key().sign(signing, ec.ECDSA(hashes.SHA256()))
    return f"{signing.decode()}.{b64url(der)}"


def _newline_inside(stub: Stub) -> str:
    token = compact(_claims(stub), key=rsa_key())
    return token[:20] + "\n" + token[20:]


def _signed(stub: Stub, **changes: Any) -> str:
    return compact(_claims(stub, **changes), key=rsa_key())


# Each token a verify must refuse, forged or malformed. The claims are valid unless the row breaks
# them; the signature is valid unless the row says otherwise.
ATTACKS: dict[str, Any] = {
    "alg-None": lambda s: _seal({"alg": "None", "typ": "JWT", "kid": KID_RSA}, _claims(s)),
    "alg-NONE": lambda s: _seal({"alg": "NONE", "typ": "JWT", "kid": KID_RSA}, _claims(s)),
    "alg-empty-with-a-signature": lambda s: _seal({"alg": "", "kid": KID_RSA}, _claims(s), b"x"),
    "alg-missing-signed-by-a-published-key": _without_alg,
    "hs256-keyed-by-the-client-secret": lambda s: compact(
        _claims(s), alg="HS256", key=SECRET.encode(), kid=None
    ),
    "embedded-jwk-of-an-attacker": lambda s: compact(
        _claims(s), key=other_rsa_key(), kid=None, header={"jwk": _public_jwk(other_rsa_key())}
    ),
    "jku-pointing-at-an-attacker": lambda s: compact(
        _claims(s), key=other_rsa_key(), kid=None, header={"jku": "http://127.0.0.1:9/a.json"}
    ),
    "x5u-pointing-at-an-attacker": lambda s: compact(
        _claims(s), key=other_rsa_key(), kid=None, header={"x5u": "http://127.0.0.1:9/c.pem"}
    ),
    "kid-path-traversal": lambda s: compact(
        _claims(s), key=rsa_key(), kid="../../../../etc/passwd"
    ),
    "zip-deflate-header": lambda s: compact(_claims(s), key=rsa_key(), header={"zip": "DEF"}),
    "crit-names-an-unknown-extension": lambda s: compact(
        _claims(s), key=rsa_key(), header={"crit": ["x-unknown"], "x-unknown": True}
    ),
    "rs256-signature-truncated": lambda s: _resigned(_signed(s), lambda raw: raw[:-1]),
    "rs256-signature-extended": lambda s: _resigned(_signed(s), lambda raw: raw + b"\x00"),
    "rs256-signature-empty": lambda s: _resigned(_signed(s), lambda raw: b""),
    "rs256-signature-all-zero": lambda s: _resigned(_signed(s), lambda raw: bytes(len(raw))),
    "es256-der-signature": _es256_der,
    "sub-empty": lambda s: _signed(s, sub=""),
    "sub-integer": lambda s: _signed(s, sub=12345),
    "sub-list": lambda s: _signed(s, sub=["sub-ann"]),
    "nonce-list": lambda s: _signed(s, nonce=[NONCE]),
    "exp-string": lambda s: _signed(s, exp="9999999999"),
    "exp-one-second-ago": lambda s: _signed(s, exp=int(time.time()) - 1),
    "aud-empty-list": lambda s: _signed(s, aud=[]),
    "aud-case-variant": lambda s: _signed(s, aud=CLIENT.upper()),
    "iss-trailing-slash": lambda s: _signed(s, iss=s.issuer + "/"),
    "iss-case-variant": lambda s: _signed(s, iss=s.issuer.upper()),
    "two-segments": lambda s: ".".join(_signed(s).split(".")[:2]),
    "four-segments": lambda s: _signed(s) + ".extra",
    "empty-payload-segment": lambda s: _with_payload(_signed(s), ""),
    "payload-not-base64": lambda s: _with_payload(_signed(s), "!!!"),
    "payload-is-an-array": lambda s: _seal({"alg": "RS256", "kid": KID_RSA}, b"[1,2]", b"x"),
    "payload-is-null": lambda s: _seal({"alg": "RS256", "kid": KID_RSA}, b"null", b"x"),
    "payload-not-utf8": lambda s: _seal({"alg": "RS256", "kid": KID_RSA}, b"\xff\xfe\xfd", b"x"),
    "header-is-an-array": lambda s: _seal(b"[]", _claims(s), b"x"),
    "leading-space": lambda s: " " + _signed(s),
    "newline-inside": _newline_inside,
    "oversized-garbage": lambda s: "a" * 3_000_000 + ".a.a",
}


@pytest.mark.parametrize("name", sorted(ATTACKS))
def test_t01_a_forged_or_malformed_id_token_is_validation_failed_and_not_repeated(
    name, stub, caplog
):
    token = ATTACKS[name](stub)
    caplog.set_level(logging.DEBUG)
    problem = _refusal(lambda: _provider(stub).verify(token, NONCE))
    assert problem.status == 400 and problem.code == "validation_failed", (name, problem)
    assert token not in (problem.detail or ""), (name, "the detail repeats the token")
    assert token not in caplog.text, (name, "the log repeats the token")


def test_c00_control_a_valid_token_verifies_with_these_helpers(stub):
    claims = _provider(stub).verify(_signed(stub), NONCE)
    assert claims["sub"] == "sub-ann", claims


RETURN_PATHS: dict[str, str] = {
    "protocol-relative": "//evil.example/x",
    "triple-slash": "///evil.example",
    "slash-backslash": "/\\evil.example",
    "leading-space-then-protocol-relative": " //evil.example",
    "http-scheme": "http://evil.example/",
    "https-without-slashes": "https:/evil.example",
    "javascript-scheme": "javascript:alert(1)",
    "data-scheme": "data:text/html,evil",
    "backslash-only": "\\evil.example",
    "whitespace-only": "   ",
}


@pytest.mark.parametrize("name", sorted(RETURN_PATHS))
def test_r01_an_open_redirect_target_is_validation_failed(name):
    given = RETURN_PATHS[name]
    problem = _refusal(lambda: _auth().safe_return_to(given))
    assert problem.status == 400 and problem.code == "validation_failed", (name, problem)
    assert "evil" not in (problem.detail or ""), "the refusal echoed what the caller sent"


def test_k01_the_provider_repr_and_str_do_not_show_the_client_secret(stub):
    provider = _provider(stub)
    assert SECRET not in repr(provider) and SECRET not in str(provider)


def test_k02_a_token_error_that_echoes_the_secret_and_code_is_not_repeated(stub, caplog):
    stub.token_status = 400
    stub.token_body = {
        "error": "invalid_client",
        "error_description": f"client_secret {SECRET} code CODE-ECHO-t407",
    }
    caplog.set_level(logging.DEBUG)
    problem = _refusal(lambda: _provider(stub).exchange("CODE-ECHO-t407", "v" * 43))
    assert problem.status == 400 and problem.code == "validation_failed", problem
    for leaked in (SECRET, "CODE-ECHO-t407"):
        assert leaked not in (problem.detail or ""), (leaked, "the detail repeats it")
        assert leaked not in caplog.text, (leaked, "the log repeats it")


def test_k03_a_discovery_failure_does_not_show_the_secret(stub, caplog):
    stub.discovery_status = 500
    caplog.set_level(logging.DEBUG)
    problem = _refusal(lambda: _provider(stub).exchange("code", "v" * 43))
    assert problem.status == 400 and problem.code == "validation_failed", problem
    assert SECRET not in (problem.detail or "") and SECRET not in caplog.text


def test_g01_an_exchange_with_another_logins_code_fails(stub):
    provider = _provider(stub)
    _, code_a, _ = _grant(stub, provider)
    verifier_b, _, _ = _grant(stub, provider)
    problem = _refusal(lambda: provider.exchange(code_a, verifier_b))
    assert problem.status == 400 and problem.code == "validation_failed", problem


def test_g02_a_code_exchanged_twice_fails_the_second_time(stub):
    provider = _provider(stub)
    verifier, code, _ = _grant(stub, provider)
    provider.exchange(code, verifier)
    problem = _refusal(lambda: provider.exchange(code, verifier))
    assert problem.status == 400 and problem.code == "validation_failed", problem


# --- database: the flow, the session, CSRF and the bootstrap, in child interpreters --------------


@pytest.fixture(scope="module")
def db_stub():
    with Stub(client_id=CLIENT, client_secret=SECRET) as running:
        yield running


@pytest.fixture(scope="module")
def login_run(db_stub):
    with control_database() as store:
        db_stub.allow_code_reuse = True
        try:
            return _child("login", store, db_stub)
        finally:
            db_stub.allow_code_reuse = False


@pytest.fixture(scope="module")
def race_run(db_stub):
    with control_database() as store:
        db_stub.subjects = [f"sub-b{index}" for index in range(8)]
        try:
            return _child("bootstrap_race", store, db_stub)
        finally:
            db_stub.subjects = []


@pytest.fixture(scope="module")
def links_run(db_stub):
    with control_database() as store:
        return _child("bootstrap_links", store, db_stub)


@pytest.mark.docker
def test_d00_control_a_login_completes_and_its_session_is_live(login_run):
    entry = _entry(login_run, "control:login")
    assert entry.get("return_to") == "/control" and entry.get("session_live") is True, entry


@pytest.mark.docker
@pytest.mark.parametrize(
    "name",
    [
        "login:cookie_of_another",
        "login:no_cookie",
        "login:empty_state_and_cookie",
        "login:state_case_changed",
        "login:state_truncated",
    ],
)
def test_d01_a_login_whose_state_is_not_its_cookie_is_refused_and_stores_nothing(name, login_run):
    entry = _entry(login_run, name)
    assert _problem_is(entry, 400, "validation_failed"), entry
    assert entry.get("sessions_added") == 0, entry


@pytest.mark.docker
def test_d02_a_code_from_another_login_is_refused_and_stores_no_session(login_run):
    entry = _entry(login_run, "login:code_of_another")
    problem = entry.get("problem") or {}
    assert problem.get("code") in ("provider_refused", "validation_failed"), entry
    assert entry.get("sessions_added") == 0, entry


@pytest.mark.docker
def test_d03_an_open_redirect_at_the_start_of_a_login_is_refused_and_stores_no_request(
    login_run,
):
    entry = _entry(login_run, "login:open_redirect_at_start")
    assert _problem_is(entry, 400, "validation_failed"), entry
    assert entry.get("requests_added") == 0, entry


@pytest.mark.docker
def test_d04_a_second_use_of_a_login_is_refused_and_the_first_session_stays_live(login_run):
    entry = _entry(login_run, "replay:second_use")
    assert "problem" in entry, entry
    assert entry.get("first_session_live") is True, entry


@pytest.mark.docker
def test_d05_eight_concurrent_logins_each_keep_their_own_return_path_and_session(login_run):
    entry = _entry(login_run, "race:concurrent_logins")
    outcomes = entry["outcomes"]
    assert all("value" in outcome for outcome in outcomes), outcomes
    assert [outcome["value"]["return_to"] for outcome in outcomes] == [
        f"/p{index}" for index in range(8)
    ], outcomes
    tokens = [outcome["value"]["session_token"] for outcome in outcomes]
    assert len(set(tokens)) == 8, "two logins share a session"


@pytest.mark.docker
def test_d06_eight_concurrent_first_logins_of_one_new_subject_make_one_person(login_run):
    entry = _entry(login_run, "race:concurrent_logins")
    assert entry.get("subject_persons") == 1, entry


@pytest.mark.docker
def test_d07_a_session_is_fresh_for_each_login_and_is_not_taken_from_the_request(login_run):
    entry = _entry(login_run, "session:fresh")
    assert entry.get("distinct") is True, entry
    assert entry.get("overlaps_request") is False, entry
    assert entry.get("csrf_differs") is True, entry
    assert entry.get("session_length", 0) >= 43, entry
    assert entry.get("csrf_length", 0) >= 43, entry


CONTROLS = ["control_get_without_header", "control_post_with_header"]
REFUSED_CSRF = [
    "post_without_header",
    "header_is_session_token",
    "header_is_csrf_hash_hex",
    "header_is_csrf_hash_base64",
    "header_is_uppercase",
    "header_is_empty",
    "token_in_query_only",
    "token_in_form_body_only",
    "put_without_header",
    "patch_without_header",
    "delete_without_header",
]
REFUSED_SESSION = ["csrf_cookie_without_session", "session_and_csrf_cookies_swapped"]


@pytest.mark.docker
@pytest.mark.parametrize("name", CONTROLS)
def test_w00_control_a_request_with_its_session_and_header_is_let_through(name, login_run):
    entry = _entry(login_run, f"req:{name}")
    assert entry.get("returned") is True, entry


@pytest.mark.docker
@pytest.mark.parametrize("name", REFUSED_CSRF)
def test_w01_a_write_with_a_wrong_or_missing_csrf_token_is_csrf_rejected(name, login_run):
    entry = _entry(login_run, f"req:{name}")
    assert _problem_is(entry, 403, "csrf_rejected"), (name, entry)


@pytest.mark.docker
@pytest.mark.parametrize("name", REFUSED_SESSION)
def test_w02_a_request_with_a_swapped_or_missing_session_is_unauthenticated(name, login_run):
    entry = _entry(login_run, f"req:{name}")
    assert _problem_is(entry, 401, "unauthenticated"), (name, entry)


@pytest.mark.docker
def test_w03_a_problem_does_not_echo_the_session_cookie_or_the_csrf_header(login_run):
    session = _entry(login_run, "detail:session_cookie")
    csrf = _entry(login_run, "detail:csrf_header")
    assert _problem_is(session, 401, "unauthenticated"), session
    assert _problem_is(csrf, 403, "csrf_rejected"), csrf
    assert "SECRET-SESSION-t407" not in session["problem"]["detail"], session
    assert "SECRET-CSRF-t407" not in csrf["problem"]["detail"], csrf


@pytest.mark.docker
def test_w04_a_logout_ends_the_session_for_good(login_run):
    assert _entry(login_run, "logout:control").get("returned") is True
    assert _problem_is(_entry(login_run, "logout:post_after_is_401"), 401, "unauthenticated")
    assert _entry(login_run, "logout:session_is_none").get("none") is True


@pytest.mark.docker
def test_b01_eight_persons_on_one_link_exactly_one_becomes_owner(race_run):
    entry = _entry(race_run, "bootstrap:race_distinct_persons")
    winners = [outcome for outcome in entry["outcomes"] if "value" in outcome]
    losers = [outcome for outcome in entry["outcomes"] if "error" in outcome]
    assert len(winners) == 1, entry["outcomes"]
    assert all(loser.get("code") == "bootstrap_link_invalid" for loser in losers), losers
    assert all(loser.get("status") == 403 for loser in losers), losers


@pytest.mark.docker
def test_b02_the_race_leaves_one_owner_one_company_and_no_unspent_link(race_run):
    entry = _entry(race_run, "bootstrap:race_distinct_persons")
    assert entry.get("owners") == 1, entry
    assert entry.get("companies") == 1, entry
    assert entry.get("unused_links") == 0, entry


@pytest.mark.docker
def test_b03_eight_concurrent_links_are_eight_distinct_rows(links_run):
    entry = _entry(links_run, "link:concurrent_create")
    assert all("value" in outcome for outcome in entry["outcomes"]), entry["outcomes"]
    assert entry.get("distinct") == 8, entry
    assert entry.get("rows") == 8, entry


@pytest.mark.docker
@pytest.mark.parametrize(
    "name",
    [
        "link:session_token_as_link",
        "link:csrf_token_as_link",
        "link:hash_as_link_hex",
        "link:hash_as_link_base64",
    ],
)
def test_b04_a_session_token_or_a_hash_is_not_a_bootstrap_link(name, links_run):
    entry = _entry(links_run, name)
    assert _problem_is(entry, 403, "bootstrap_link_invalid"), (name, entry)


@pytest.mark.docker
def test_b05_a_bootstrap_link_makes_the_owner_once_and_the_others_are_refused(links_run):
    assert _entry(links_run, "link:first_succeeds").get("returned") is True
    for index in range(1, 8):
        entry = _entry(links_run, f"link:later_{index}")
        assert _problem_is(entry, 403, "bootstrap_link_invalid"), (index, entry)
    assert _entry(links_run, "link:owners").get("value") == 1


@pytest.mark.docker
def test_b06_an_unknown_link_and_a_spent_link_are_refused_the_same_way(links_run):
    unknown = _entry(links_run, "link:unknown_token")
    spent = _entry(links_run, "link:spent_token")
    assert _problem_is(unknown, 403, "bootstrap_link_invalid"), unknown
    assert unknown == spent, (unknown, spent)


@pytest.mark.docker
@pytest.mark.parametrize(
    ("run_name", "marker"),
    [
        ("login_run", "control:login"),
        ("race_run", "bootstrap:race_distinct_persons"),
        ("links_run", "link:first_succeeds"),
    ],
)
def test_l01_no_code_state_session_or_link_token_reaches_the_log(run_name, marker, request):
    run = request.getfixturevalue(run_name)
    _entry(run, marker)
    for value in [*run["sensitive"], SECRET]:
        assert value not in run["stderr"], (run_name, "a flow value or the secret reached the log")
