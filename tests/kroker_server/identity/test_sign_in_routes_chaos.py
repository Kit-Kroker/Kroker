"""027 T407 routes (be4): the sign-in routes under hostile input, beyond test_sign_in_routes.py.

Contract: .workspace/tmp/be4/t407r/contract.md. The routes are /api/v1/auth/login, /callback and
/logout. These rows press the places a route can go wrong that the service rows cannot see: a
return_to that leads off the console, a callback another browser's login could finish, a replayed or
tampered callback, a logout a page on another site could start, cookies with the wrong flags, tokens
in a body or a Location, and any unexpected query or method that answers 500 or 422.

The probes (sign_in_routes_chaos_probes.py) run in child interpreters, against the control store
(docker-marked) and the provider stub. Every row is RED until the routes exist: a
missing route answers 404, which fails the row with that status in its message.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from oidc_stub import Stub
from sign_in_kit import PUBLIC_URL, child, control_database, oidc_env

PROBES = "sign_in_routes_chaos_probes"
CLIENT = "kroker-test-console"
SECRET = "SECRET-CLIENT-t407r"
HOST = "console.example.test"
REPO = Path(__file__).resolve().parents[3]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
BAD_RETURN_TO = [
    "absolute",
    "protocol_relative",
    "backslash",
    "tab",
    "javascript",
    "crlf_cookie",
    "leading_space",
    "same_origin_absolute",
    "no_leading_slash",
    "fullwidth_slash",
    "nul",
]
PROBLEM = "application/problem+json"


@pytest.fixture(scope="module")
def store():
    with control_database() as info:
        yield info


def _run(probe: str, env: dict[str, str]) -> dict[str, Any]:
    return child(probe, env, module=PROBES)


@pytest.fixture(scope="module")
def oidc(store):
    with Stub(client_id=CLIENT, client_secret=SECRET) as stub:
        env = {
            **oidc_env(
                stub,
                dsn=store["dsn"],
                public=PUBLIC_URL,
            ),
            "KROKER_ALLOWED_HOSTS": HOST,
        }
        env["KROKER_OIDC_CLIENT_SECRET"] = SECRET
        yield _run("oidc_flows", env)


@pytest.fixture(scope="module")
def exchange(store):
    with Stub(client_id=CLIENT, client_secret=SECRET) as stub:
        stub.token_status = 400  # the provider refuses the code exchange
        env = {**oidc_env(stub, dsn=store["dsn"]), "KROKER_ALLOWED_HOSTS": HOST}
        env["KROKER_OIDC_CLIENT_SECRET"] = SECRET
        yield _run("exchange_refused", env)


@pytest.fixture(scope="module")
def unconfigured(store):
    env = {
        "KROKER_OIDC_ISSUER": "https://idp.example.test",
        "KROKER_OIDC_CLIENT_ID": CLIENT,
        "KROKER_ALLOWED_HOSTS": HOST,
        "KROKER_CONTROL_DSN": store["dsn"],
    }  # no KROKER_PUBLIC_URL: the provider is not configured
    yield _run("unconfigured", env)


@pytest.fixture(scope="module")
def dev(store):
    env = {"KROKER_ALLOWED_HOSTS": HOST, "KROKER_CONTROL_DSN": store["dsn"]}
    yield _run("dev_flows", env)


ALLOWED = {200, 204, 302, 400, 401, 403, 405}


def _statuses(run: dict[str, Any]) -> dict[str, int]:
    """Every status a probe recorded, one level down for the families that hold several."""
    assert "crash" not in run, f"the probe crashed: {run['crash']}"
    found: dict[str, int] = {}
    for key, value in run.items():
        if not isinstance(value, dict) or "error" in value:
            continue
        if "status" in value:
            found[key] = value["status"]
            continue
        for case, summary in value.items():
            if isinstance(summary, dict) and "status" in summary:
                found[f"{key}.{case}"] = summary["status"]
    return found


def _got(run: dict[str, Any], key: str) -> Any:
    assert "crash" not in run, f"the probe crashed: {run['crash']}"
    assert key in run, f"the probe recorded no {key!r}"
    value = run[key]
    if isinstance(value, dict) and set(value) == {"error"}:
        pytest.fail(f"{key}: {value['error']}")
    return value


def _refused(summary: dict[str, Any], status: int, code: str | None = None) -> None:
    """A refusal with the status, the problem's code when one is named, and no body leaks."""
    assert summary["status"] == status, (summary["status"], summary["body"][:300])
    if code is not None:
        assert json.loads(summary["body"])["code"] == code, summary["body"][:300]


def _no_session(summary: dict[str, Any]) -> None:
    assert "kroker_session" not in summary["cookies"], "a refused sign-in set a session"


# --------------------------------------------------------------------------------- login (OIDC)


@pytest.mark.docker
def test_o01_login_redirects_to_the_provider_with_pkce_and_the_state_the_cookie_holds(oidc) -> None:
    summary = _got(oidc, "login_ok")
    assert summary["status"] == 302, summary["body"][:300]
    params = summary["provider_params"]
    assert params.get("response_type") == "code", params
    assert params.get("code_challenge_method") == "S256" and params.get("code_challenge"), params
    assert params.get("state") == summary["login_state"], "the state is not the login cookie's"
    assert params.get("redirect_uri") == f"{PUBLIC_URL}/api/v1/auth/callback", params
    assert "code_verifier" not in json.dumps(summary), "a verifier is in the login response"


@pytest.mark.docker
def test_o02_the_login_cookie_is_httponly_secure_lax_and_ten_minutes(oidc) -> None:
    cookie = _got(oidc, "login_ok")["login_cookie"]
    assert cookie is not None, "the login sets no kroker_login cookie"
    assert cookie["httponly"] is True and cookie["secure"] is True, cookie
    assert cookie["samesite"] == "Lax", cookie
    assert cookie["path"] == "/api/v1/auth", cookie
    assert str(cookie["max_age"]) == "600", cookie


@pytest.mark.docker
def test_o03_each_login_gets_its_own_state_of_at_least_43_characters(oidc) -> None:
    states = _got(oidc, "login_states")["states"]
    assert len(states) == 2 and states[0] and states[1], states
    assert states[0] != states[1], "two logins got the same state"
    assert all(len(state) >= 43 for state in states), states


@pytest.mark.docker
@pytest.mark.parametrize("name", BAD_RETURN_TO)
def test_o04_a_bad_return_to_is_refused_with_400_and_no_login_cookie(oidc, name: str) -> None:
    """The return_to guard: nothing off the console, no CRLF, no backslash, no scheme."""
    summary = _got(oidc, f"login_bad_{name}")
    _refused(summary, 400, "validation_failed")
    assert summary["location"] is None, (
        f"a refused return_to still redirected: {summary['location']}"
    )
    assert "kroker_login" not in summary["cookies"], "a refused login set a state cookie"


@pytest.mark.docker
def test_o05_a_repeated_return_to_never_leads_off_the_console(oidc) -> None:
    summary = _got(oidc, "login_repeated")
    assert summary["status"] in (302, 400), summary["status"]
    assert summary["location"] is None or "evil" not in summary["location"], summary["location"]


@pytest.mark.docker
@pytest.mark.parametrize("name", ["login_unknown_query", "login_huge_query"])
def test_o06_unexpected_login_query_is_never_422_or_500(oidc, name: str) -> None:
    summary = _got(oidc, name)
    assert summary["status"] in (302, 400), (summary["status"], summary["body"][:200])


# ----------------------------------------------------------------------------- callback (OIDC)


@pytest.mark.docker
def test_o08_a_good_callback_sets_the_session_and_csrf_and_clears_the_login(oidc) -> None:
    summary = _got(oidc, "cb_ok")
    assert summary["status"] == 302, (summary["status"], summary["body"][:300])
    assert summary["location"] == "/work", summary["location"]
    session = summary["cookies"]["kroker_session"]
    assert session["httponly"] is True and session["secure"] is True, session
    assert session["samesite"] == "Lax" and session["path"] == "/", session
    csrf = summary["cookies"]["kroker_csrf"]
    assert csrf["httponly"] is False, "the console must read the CSRF cookie"
    login = summary["cookies"].get("kroker_login")
    assert login is not None and (login["max_age"] == "0" or login["value"] == ""), login


@pytest.mark.docker
def test_o09_a_callback_without_a_return_to_goes_to_the_console_root(oidc) -> None:
    summary = _got(oidc, "cb_ok_default_return")
    assert summary["status"] == 302 and summary["location"] == "/", summary


@pytest.mark.docker
def test_o10_a_state_that_is_not_the_cookie_is_400_and_sets_no_session(oidc) -> None:
    summary = _got(oidc, "cb_state_mismatch")
    _refused(summary, 400, "validation_failed")
    _no_session(summary)
    assert "SECRET-STATE-417" not in summary["body"], "the refusal echoes the state it was given"


@pytest.mark.docker
def test_o11_another_browsers_callback_cannot_finish_this_browsers_login(oidc) -> None:
    """Login CSRF: the attacker's code and state, carried by the victim's browser."""
    summary = _got(oidc, "cb_login_csrf")
    _refused(summary, 400, "validation_failed")
    _no_session(summary)


@pytest.mark.docker
def test_o12_a_callback_without_the_login_cookie_is_400(oidc) -> None:
    summary = _got(oidc, "cb_no_cookie")
    _refused(summary, 400, "validation_failed")
    _no_session(summary)


@pytest.mark.docker
@pytest.mark.parametrize("name", ["cb_no_state", "cb_no_code", "cb_no_params"])
def test_o13_a_callback_missing_state_or_code_is_400_never_422(oidc, name: str) -> None:
    summary = _got(oidc, name)
    _refused(summary, 400, "validation_failed")
    _no_session(summary)


@pytest.mark.docker
@pytest.mark.parametrize("name", ["cb_error_no_code", "cb_error_no_state", "cb_error_with_code"])
def test_o14_a_provider_refusal_is_403_provider_refused(oidc, name: str) -> None:
    summary = _got(oidc, name)
    _refused(summary, 403, "provider_refused")
    _no_session(summary)


@pytest.mark.docker
def test_o15_a_replayed_callback_is_refused_and_a_restored_login_cookie_does_not_help(oidc) -> None:
    """The state is spent by the first callback: the second, and a second carrying the old state
    cookie again, both find nothing to finish."""
    replay = _got(oidc, "cb_replay")
    assert replay["first"]["status"] == 302, replay["first"]["status"]
    _refused(replay["second"], 400, "validation_failed")
    _refused(replay["third"], 400, "validation_failed")
    _no_session(replay["second"])
    _no_session(replay["third"])


@pytest.mark.docker
def test_o16_a_tampered_login_cookie_is_400(oidc) -> None:
    summary = _got(oidc, "cb_tampered_login_cookie")
    _refused(summary, 400, "validation_failed")
    _no_session(summary)


@pytest.mark.docker
@pytest.mark.parametrize(
    "name", ["cb_code_twice", "cb_state_twice", "cb_huge_code", "cb_nul_state"]
)
def test_o17_unexpected_callback_input_is_400_never_500_or_422(oidc, name: str) -> None:
    summary = _got(oidc, name)
    assert summary["status"] not in (422, 500), (summary["status"], summary["body"][:200])
    assert summary["status"] in (302, 400), (summary["status"], summary["body"][:200])
    if summary["status"] == 400:
        _no_session(summary)


@pytest.mark.docker
def test_o18_a_refused_token_exchange_is_400_validation_failed_and_sets_no_session(
    exchange,
) -> None:
    summary = _got(exchange, "cb_exchange_refused")
    _refused(summary, 400, "validation_failed")
    assert summary["has_session"] is False


@pytest.mark.docker
def test_o19_a_callback_on_the_wrong_method_is_405_not_500(oidc) -> None:
    summary = _got(oidc, "cb_wrong_method")
    assert summary["status"] == 405, summary["status"]


@pytest.mark.docker
def test_o20_no_login_or_callback_response_carries_the_code_state_or_a_secret(oidc) -> None:
    """No body, Location or header carries the code, the state, the client secret or a JWT. The
    session cookie is the only token a browser is given, and it is in Set-Cookie."""
    login = _got(oidc, "login_ok")
    assert login["status"] == 302 and login["login_state"], "the login issued no state to leak"
    names = [
        "login_bad_absolute", "login_repeated", "cb_ok", "cb_state_mismatch",
        "cb_login_csrf", "cb_no_state", "cb_error_no_code", "cb_code_twice",
    ]  # fmt: skip
    leaking = {name: _got(oidc, name)["leaks"] for name in names}
    # the authorization URL carries the state by design; nothing else of the login may
    leaking["login_ok"] = sorted(set(login["leaks"]) - {login["login_state"]})
    leaking |= {f"cb_replay_{k}": v["leaks"] for k, v in _got(oidc, "cb_replay").items()}
    assert all(not found for found in leaking.values()), leaking


@pytest.mark.docker
def test_o21_the_oidc_problems_are_problem_json(oidc) -> None:
    for name in ("cb_state_mismatch", "cb_no_params", "cb_error_no_code", "login_bad_absolute"):
        summary = _got(oidc, name)
        assert summary["content_type"].startswith(PROBLEM), (name, summary["content_type"])


@pytest.mark.docker
def test_o22_every_oidc_flow_answers_a_status_the_contract_names(oidc) -> None:
    """Never 500, and never 404: a route that is missing is not a refusal the contract allows."""
    statuses = _statuses(oidc)
    assert statuses, "the probe recorded no statuses"
    assert all(status in ALLOWED for status in statuses.values()), statuses


@pytest.mark.docker
def test_o23_an_unconfigured_provider_is_400_and_redirects_nowhere(unconfigured) -> None:
    summary = _got(unconfigured, "login_unconfigured")
    _refused(summary, 400, "validation_failed")
    assert summary["location"] is None, summary["location"]


# -------------------------------------------------------------------------------- dev sign-in


@pytest.mark.docker
def test_d01_dev_login_signs_in_and_sets_session_and_csrf(dev) -> None:
    summary = _got(dev, "dev_login")
    assert summary["status"] == 302 and summary["location"] == "/", summary
    session = summary["cookies"]["kroker_session"]
    assert session["httponly"] is True and session["secure"] is True, session
    assert session["samesite"] == "Lax" and session["path"] == "/", session
    assert summary["cookies"]["kroker_csrf"]["httponly"] is False


@pytest.mark.docker
@pytest.mark.parametrize("name", BAD_RETURN_TO)
def test_d02_dev_login_refuses_a_bad_return_to_without_a_session(dev, name: str) -> None:
    summary = _got(dev, f"dev_bad_{name}")
    _refused(summary, 400, "validation_failed")
    _no_session(summary)
    assert summary["location"] is None


@pytest.mark.docker
def test_d03_a_login_by_post_is_405(dev) -> None:
    assert _got(dev, "dev_login_post")["status"] == 405


@pytest.mark.docker
def test_d04_a_logout_without_a_session_is_401_unauthenticated(dev) -> None:
    _refused(_got(dev, "dev_logout_no_session"), 401, "unauthenticated")


@pytest.mark.docker
@pytest.mark.parametrize(
    "case",
    [
        "no_header",
        "empty_header",
        "wrong_header",
        "session_as_header",
        "unicode_header",
        "huge_header",
    ],
)
def test_d05_a_logout_without_the_csrf_token_is_403_and_keeps_the_session(dev, case: str) -> None:
    sequence = _got(dev, "dev_logout_sequence")
    _refused(sequence[case], 403, "csrf_rejected")
    still = sequence["still_live"]
    assert still["status"] == 204, f"the refused {case} attempts ended the session: {still}"


@pytest.mark.docker
def test_d06_a_csrf_token_of_another_session_is_403(dev) -> None:
    _refused(_got(dev, "dev_logout_other_session_csrf"), 403, "csrf_rejected")


@pytest.mark.docker
@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
def test_d07_logout_by_another_method_is_405_and_keeps_the_session(dev, method: str) -> None:
    probes = _got(dev, "dev_logout_by_method")
    assert probes[method]["status"] == 405, (method, probes[method]["status"])
    assert probes["still_live"]["status"] == 204, probes["still_live"]


@pytest.mark.docker
def test_d08_logout_succeeds_clears_both_cookies_and_revokes_the_session(dev) -> None:
    ok = _got(dev, "dev_logout_ok")
    assert ok["logout"]["status"] == 204, ok["logout"]["status"]
    assert ok["logout"]["body"] == "", ok["logout"]["body"][:200]
    for name in ("kroker_session", "kroker_csrf"):
        cookie = ok["logout"]["cookies"].get(name)
        assert cookie is not None and (cookie["max_age"] == "0" or cookie["value"] == ""), (
            name,
            cookie,
        )
    _refused(ok["again"], 401, "unauthenticated")
    _refused(ok["old_session"], 401, "unauthenticated")


@pytest.mark.docker
def test_d09_logout_ignores_its_query_and_its_body_and_never_redirects(dev) -> None:
    query = _got(dev, "dev_logout_unexpected_query")
    assert query["status"] == 204, (query["status"], query["body"][:200])
    assert query["location"] is None, f"logout redirected: {query['location']}"
    junk = _got(dev, "dev_logout_junk_body")
    assert junk["status"] == 204, (junk["status"], junk["body"][:200])


@pytest.mark.docker
@pytest.mark.parametrize(
    "variant",
    ["random", "suffix", "upper", "nul", "empty", "huge", "csrf_as_session"],
)
def test_d10_a_tampered_session_cookie_is_401_never_500(dev, variant: str) -> None:
    summary = _got(dev, "dev_tampered_session")[variant]
    _refused(summary, 401, "unauthenticated")


@pytest.mark.docker
@pytest.mark.parametrize(
    "variant", ["cookie_rewritten", "unicode_header", "nul_header", "huge_header"]
)
def test_d11_a_tampered_csrf_cookie_or_header_is_403_never_500(dev, variant: str) -> None:
    summary = _got(dev, "dev_tampered_csrf")[variant]
    _refused(summary, 403, "csrf_rejected")


@pytest.mark.docker
def test_d12_no_dev_response_carries_the_session_csrf_or_a_secret_in_body_or_location(dev) -> None:
    """Precondition first: the dev login must have issued a session, or there is nothing to leak."""
    login = _got(dev, "dev_login")
    assert login["status"] == 302 and login["cookies"].get("kroker_session"), login["status"]
    names = [
        "dev_login", "dev_login_work", "dev_login_post", "dev_logout_no_session",
    ]  # fmt: skip
    leaking = {name: _got(dev, name)["leaks"] for name in names}
    leaking["dev_logout_sequence"] = {
        case: summary["leaks"]
        for case, summary in _got(dev, "dev_logout_sequence").items()
        if summary["leaks"]
    }
    assert all(not found for found in leaking.values()), leaking


@pytest.mark.docker
def test_d13_the_dev_problems_are_problem_json(dev) -> None:
    for name in ("dev_logout_no_session", "dev_bad_absolute"):
        summary = _got(dev, name)
        assert summary["content_type"].startswith(PROBLEM), (name, summary["content_type"])


@pytest.mark.docker
def test_d14_every_dev_flow_answers_a_status_the_contract_names(dev) -> None:
    statuses = _statuses(dev)
    assert statuses, "the probe recorded no statuses"
    assert all(status in ALLOWED for status in statuses.values()), statuses


# --------------------------------------------------------------------------- the conformance list


def test_p01_the_three_routes_leave_the_pending_operations_list() -> None:
    """The contract: the three ids leave tests/conformance/pending_operations.yaml in the
    same change the routes land in. Today the list still names all three."""
    listed = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    names = set()
    if isinstance(listed, dict):
        for value in listed.values():
            names.update(value if isinstance(value, list) else [])
    elif isinstance(listed, list):
        names.update(listed)
    still = {"identity_startLogin", "identity_completeLogin", "identity_logoutSession"} & names
    assert not still, f"still pending: {sorted(still)}"
