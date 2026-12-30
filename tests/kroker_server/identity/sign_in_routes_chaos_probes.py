"""027 T407 routes (be4): child-interpreter probes behind test_sign_in_routes_chaos.py.

Each probe drives the three sign-in routes (/api/v1/auth/login, /callback, /logout) through Django's
test client, with the console's own settings, and records what came back. The probes never assert:
the test file reads RESULTS and decides. A check that raises is recorded as {"error": ...} so one
missing route fails only the rows that need it.

The OIDC flows reach the provider stub that the test process runs (oidc_stub.Stub) over
loopback: the authorization URL the login returns is fetched as a browser would, and its redirect
back is the callback. Every response summary lists the secrets of the flow that appear in its body,
its Location or its headers other than Set-Cookie (the cookies carry the tokens by design):
``leaks``.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

RESULTS: dict[str, Any] = {}
LOGIN = "/api/v1/auth/login"
CALLBACK = "/api/v1/auth/callback"
LOGOUT = "/api/v1/auth/logout"
HOST = urlsplit(os.environ.get("KROKER_PUBLIC_URL", "https://console.example.test")).netloc
SECRET = os.environ.get("KROKER_OIDC_CLIENT_SECRET", "")

# return_to values the guard must refuse (the happy suite names some; these are the hostile ones)
BAD_RETURN_TO = {
    "absolute": "https://evil.example/",
    "protocol_relative": "//evil.example",
    "backslash": "/\\evil.example",
    "tab": "/\t/evil.example",
    "javascript": "javascript:alert(1)",
    "crlf_cookie": "/x\r\nSet-Cookie: kroker_session=stolen",
    "leading_space": " //evil.example",
    "same_origin_absolute": "https://console.example.test/work",
    "no_leading_slash": "work",
    "fullwidth_slash": "\uff0f\uff0fevil.example",
    "nul": "/work\x00//evil.example",
}


def _emit() -> None:
    print(json.dumps(RESULTS, sort_keys=True, default=str))


def _setup() -> None:
    import django

    django.setup()


def _record(name: str, check: Any) -> None:
    try:
        RESULTS[name] = check()
    except BaseException as error:  # a failing check is a result, not a crash of the probe
        RESULTS[name] = {"error": f"{type(error).__name__}: {str(error)[:300]}"}


def _client() -> Any:
    from django.test import Client

    return Client(HTTP_HOST=HOST, raise_request_exception=False)


def _cookies_of(response: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, morsel in response.cookies.items():
        out[name] = {
            "value": morsel.value,
            "httponly": bool(morsel["httponly"]),
            "secure": bool(morsel["secure"]),
            "samesite": morsel["samesite"],
            "path": morsel["path"],
            "max_age": morsel["max-age"],
        }
    return out


def _summary(response: Any, *secrets: str) -> dict[str, Any]:
    body = response.content.decode("utf-8", "replace")
    location = response.get("Location")
    headers = {key: value for key, value in response.items() if key.lower() != "set-cookie"}
    seen = [s for s in (*secrets, SECRET, "eyJ") if s]
    leaks = [
        s
        for s in seen
        if s in body
        or (location is not None and s in location)
        or any(s in value for value in headers.values())
    ]
    return {
        "status": response.status_code,
        "location": location,
        "content_type": response.get("Content-Type", ""),
        "body": body[:2000],
        "cookies": _cookies_of(response),
        "leaks": leaks,
    }


def _hop(location: str) -> str:
    """The browser's visit to the provider: its redirect back to the console's callback."""
    if not location:
        return ""
    done = httpx.get(location, follow_redirects=False, timeout=10)
    return done.headers.get("location", "")


def _callback_path(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.path}?{parts.query}" if parts.query else parts.path


def _with_query(url: str, **changes: str) -> str:
    """The callback URL with one query parameter replaced (or added)."""
    parts = urlsplit(url)
    query = {key: values[0] for key, values in parse_qs(parts.query).items()}
    query.update(changes)
    from urllib.parse import urlencode

    return f"{parts.path}?{urlencode(query)}"


def _state_of(url: str) -> str:
    return parse_qs(urlsplit(url).query).get("state", [""])[0]


def _code_of(url: str) -> str:
    return parse_qs(urlsplit(url).query).get("code", [""])[0]


def _login_flow(client: Any, return_to: str | None = "/work") -> tuple[Any, str]:
    """Starts a login in ``client`` and visits the provider. Returns (login response, callback)."""
    data = {} if return_to is None else {"return_to": return_to}
    started = client.get(LOGIN, data, secure=True)
    return started, _hop(started.get("Location", ""))


# ------------------------------------------------------------------------------ OIDC flows


def oidc_flows() -> None:
    _record("login_ok", _login_ok)
    _record("login_states", _login_states)
    for name, value in BAD_RETURN_TO.items():
        _record(f"login_bad_{name}", lambda value=value: _login_bad(value))
    _record("login_repeated", _login_repeated)
    _record("login_unknown_query", _login_unknown_query)
    _record("login_huge_query", _login_huge_query)
    _record("login_post", lambda: _summary(_client().post(LOGIN, secure=True)))
    _record("cb_ok", _cb_ok)
    _record("cb_ok_default_return", _cb_ok_default_return)
    _record("cb_state_mismatch", _cb_state_mismatch)
    _record("cb_login_csrf", _cb_login_csrf)
    _record("cb_no_cookie", _cb_no_cookie)
    _record("cb_no_state", _cb_without("state"))
    _record("cb_no_code", _cb_without("code"))
    _record("cb_no_params", lambda: _summary(_client().get(CALLBACK, secure=True)))
    _record("cb_error_no_code", _cb_error_no_code)
    _record("cb_error_with_code", _cb_error_with_code)
    _record(
        "cb_error_no_state",
        lambda: _summary(_client().get(CALLBACK + "?error=access_denied", secure=True)),
    )
    _record("cb_replay", _cb_replay)
    _record("cb_tampered_login_cookie", _cb_tampered_login_cookie)
    _record("cb_code_twice", _cb_code_twice)
    _record("cb_state_twice", _cb_state_twice)
    _record("cb_huge_code", _cb_huge_code)
    _record("cb_nul_state", _cb_nul_state)
    _record("cb_wrong_method", lambda: _summary(_client().post(CALLBACK, secure=True)))


def _login_ok() -> dict[str, Any]:
    client = _client()
    started = client.get(LOGIN, {"return_to": "/work"}, secure=True)
    location = urlsplit(started.get("Location", ""))
    params = {key: values[0] for key, values in parse_qs(location.query).items()}
    login = started.cookies.get("kroker_login")
    state = login.value if login is not None else ""
    out = _summary(started, state)
    out["provider"] = {"origin": f"{location.scheme}://{location.netloc}", "path": location.path}
    out["provider_params"] = params
    out["login_cookie"] = _cookies_of(started).get("kroker_login")
    out["login_state"] = state
    return out


def _login_states() -> dict[str, Any]:
    states = []
    for _ in range(2):
        started = _client().get(LOGIN, {"return_to": "/work"}, secure=True)
        cookie = started.cookies.get("kroker_login")
        states.append(cookie.value if cookie is not None else "")
    return {"states": states}


def _login_bad(value: str) -> dict[str, Any]:
    return _summary(_client().get(LOGIN, {"return_to": value}, secure=True), value)


def _login_repeated() -> dict[str, Any]:
    raw = LOGIN + "?return_to=/work&return_to=https://evil.example"
    return _summary(_client().get(raw, secure=True))


def _login_unknown_query() -> dict[str, Any]:
    raw = LOGIN + "?return_to=/work&x=1&y=%ff&z=&" + "&".join(f"a{n}=" for n in range(200))
    return _summary(_client().get(raw, secure=True))


def _login_huge_query() -> dict[str, Any]:
    return _summary(_client().get(LOGIN + "?return_to=/work&pad=" + "x" * 8000, secure=True))


def _cb_ok() -> dict[str, Any]:
    client = _client()
    started, callback = _login_flow(client, "/work")
    login_state = started.cookies["kroker_login"].value
    out = _summary(
        client.get(_callback_path(callback), secure=True), login_state, _code_of(callback)
    )
    out["session_cookie_reused"] = client.cookies.get("kroker_session") is not None
    return out


def _cb_ok_default_return() -> dict[str, Any]:
    client = _client()
    _, callback = _login_flow(client, None)
    return _summary(client.get(_callback_path(callback), secure=True))


def _cb_state_mismatch() -> dict[str, Any]:
    client = _client()
    started, callback = _login_flow(client)
    forged = "SECRET-STATE-417"
    return _summary(
        client.get(_with_query(callback, state=forged), secure=True),
        started.cookies["kroker_login"].value,
        _code_of(callback),
        forged,
    )


def _cb_login_csrf() -> dict[str, Any]:
    victim = _client()
    _login_flow(victim, "/work")  # the victim's own browser: its login cookie
    attacker = _client()
    _, attacker_callback = _login_flow(attacker, "/work")
    return _summary(victim.get(_callback_path(attacker_callback), secure=True))


def _cb_no_cookie() -> dict[str, Any]:
    _, callback = _login_flow(_client())  # the cookie stays with the first client
    return _summary(_client().get(_callback_path(callback), secure=True))


def _cb_without(parameter: str) -> Any:
    """The callback of a good login, with one query parameter dropped."""

    def run() -> dict[str, Any]:
        from urllib.parse import urlencode

        client = _client()
        _, callback = _login_flow(client)
        parts = urlsplit(callback)
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        query.pop(parameter, None)
        return _summary(client.get(f"{parts.path}?{urlencode(query)}", secure=True))

    return run


def _cb_error_no_code() -> dict[str, Any]:
    client = _client()
    started, callback = _login_flow(client)
    raw = f"{CALLBACK}?error=access_denied&state={_state_of(callback)}"
    return _summary(client.get(raw, secure=True), started.cookies["kroker_login"].value)


def _cb_error_with_code() -> dict[str, Any]:
    client = _client()
    _, callback = _login_flow(client)
    return _summary(client.get(_callback_path(callback) + "&error=access_denied", secure=True))


def _cb_replay() -> dict[str, Any]:
    client = _client()
    started, callback = _login_flow(client)
    old = started.cookies["kroker_login"].value
    first = client.get(_callback_path(callback), secure=True)
    second = client.get(_callback_path(callback), secure=True)
    client.cookies["kroker_login"] = old  # the state comes back, the state was spent
    third = client.get(_callback_path(callback), secure=True)
    return {
        "first": _summary(first, old, _code_of(callback)),
        "second": _summary(second, old, _code_of(callback)),
        "third": _summary(third, old, _code_of(callback)),
    }


def _cb_tampered_login_cookie() -> dict[str, Any]:
    client = _client()
    started, callback = _login_flow(client)
    client.cookies["kroker_login"] = started.cookies["kroker_login"].value + "x"
    return _summary(client.get(_callback_path(callback), secure=True))


def _cb_code_twice() -> dict[str, Any]:
    client = _client()
    _, callback = _login_flow(client)
    code = _code_of(callback)
    return _summary(client.get(_callback_path(callback) + f"&code={code}", secure=True))


def _cb_state_twice() -> dict[str, Any]:
    client = _client()
    _, callback = _login_flow(client)
    return _summary(client.get(_callback_path(callback) + "&state=other", secure=True))


def _cb_huge_code() -> dict[str, Any]:
    client = _client()
    _, callback = _login_flow(client)
    return _summary(client.get(_with_query(callback, code="A" * 200_000), secure=True))


def _cb_nul_state() -> dict[str, Any]:
    client = _client()
    _, callback = _login_flow(client)
    state = _state_of(callback)
    return _summary(client.get(_with_query(callback, state=state + "%00"), secure=True))


def exchange_refused() -> None:
    """The provider refuses the token exchange (the stub's token endpoint answers 400)."""
    _record("cb_exchange_refused", _cb_exchange_refused)


def _cb_exchange_refused() -> dict[str, Any]:
    client = _client()
    started, callback = _login_flow(client)
    out = _summary(client.get(_callback_path(callback), secure=True), _code_of(callback))
    out["has_session"] = "kroker_session" in out["cookies"]
    return out


def unconfigured() -> None:
    """Sign-in with an issuer but no public URL: the provider is not configured."""
    _record(
        "login_unconfigured",
        lambda: _summary(_client().get(LOGIN, {"return_to": "/work"}, secure=True)),
    )


# ------------------------------------------------------------------------------- dev sign-in


def dev_flows() -> None:
    _record("dev_login", _dev_login)
    _record(
        "dev_login_work",
        lambda: _summary(_client().get(LOGIN, {"return_to": "/work"}, secure=True)),
    )
    for name, value in BAD_RETURN_TO.items():
        _record(f"dev_bad_{name}", lambda value=value: _login_bad(value))
    _record("dev_login_post", lambda: _summary(_client().post(LOGIN, secure=True)))
    _record(
        "dev_logout_no_session",
        lambda: _summary(_client().post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN="x")),
    )
    _record("dev_logout_sequence", _logout_sequence)
    _record("dev_logout_other_session_csrf", _logout_other_session_csrf)
    _record("dev_logout_unexpected_query", _logout_unexpected_query)
    _record("dev_logout_junk_body", _logout_junk_body)
    _record("dev_logout_ok", _logout_ok)
    _record("dev_logout_by_method", _logout_by_method)
    _record("dev_tampered_session", _tampered_session)
    _record("dev_tampered_csrf", _tampered_csrf)


def _dev_login() -> dict[str, Any]:
    client = _client()
    response = client.get(LOGIN, secure=True)
    session = response.cookies.get("kroker_session")
    csrf = response.cookies.get("kroker_csrf")
    return _summary(response, session.value if session else "", csrf.value if csrf else "")


def _session_of(client: Any) -> tuple[str, str]:
    session = client.cookies.get("kroker_session")
    csrf = client.cookies.get("kroker_csrf")
    return (session.value if session else "", csrf.value if csrf else "")


def _logout_sequence() -> dict[str, Any]:
    """Refused attempts first, each with a session still live, then the one that succeeds."""
    client = _client()
    client.get(LOGIN, secure=True)
    session, csrf = _session_of(client)
    out: dict[str, Any] = {}
    out["no_header"] = _summary(client.post(LOGOUT, secure=True), session, csrf)
    out["empty_header"] = _summary(
        client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=""), session, csrf
    )
    out["wrong_header"] = _summary(
        client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN="wrong"), session, csrf
    )
    out["session_as_header"] = _summary(
        client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=session), session, csrf
    )
    out["unicode_header"] = _summary(
        client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN="\u00e9\u00e9"), session, csrf
    )
    out["huge_header"] = _summary(
        client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN="A" * 20_000), session, csrf
    )
    out["still_live"] = _summary(
        client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf
    )
    return out


def _logout_other_session_csrf() -> dict[str, Any]:
    client = _client()
    client.get(LOGIN, secure=True)
    other = _client()
    other.get(LOGIN, secure=True)
    _, other_csrf = _session_of(other)
    session, csrf = _session_of(client)
    return _summary(client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=other_csrf), session, csrf)


def _logout_unexpected_query() -> dict[str, Any]:
    client = _client()
    client.get(LOGIN, secure=True)
    session, csrf = _session_of(client)
    raw = LOGOUT + "?x=1&return_to=https://evil.example&return_to=/a"
    return _summary(client.post(raw, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf)


def _logout_junk_body() -> dict[str, Any]:
    client = _client()
    client.get(LOGIN, secure=True)
    session, csrf = _session_of(client)
    return _summary(
        client.post(LOGOUT, data='{"a":', content_type="application/json", secure=True,
                    HTTP_X_CSRF_TOKEN=csrf), session, csrf)  # fmt: skip


def _logout_ok() -> dict[str, Any]:
    client = _client()
    client.get(LOGIN, secure=True)
    session, csrf = _session_of(client)
    out = {
        "logout": _summary(client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf)
    }
    out["again"] = _summary(client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf)
    replay = _client()
    replay.cookies["kroker_session"] = session
    replay.cookies["kroker_csrf"] = csrf
    out["old_session"] = _summary(
        replay.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf
    )
    return out


def _logout_by_method() -> dict[str, Any]:
    client = _client()
    client.get(LOGIN, secure=True)
    session, csrf = _session_of(client)
    out = {"get": _summary(client.get(LOGOUT, secure=True), session, csrf)}
    out["put"] = _summary(client.put(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf)
    out["patch"] = _summary(
        client.patch(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf
    )
    out["delete"] = _summary(
        client.delete(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf
    )
    out["still_live"] = _summary(
        client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=csrf), session, csrf
    )
    return out


def _tampered_session() -> dict[str, Any]:
    client = _client()
    client.get(LOGIN, secure=True)
    session, csrf = _session_of(client)
    variants = {
        "random": "R" * 43,
        "suffix": session + "x",
        "upper": session.upper(),
        "nul": session[:10] + "\x00" + session[10:],
        "empty": "",
        "spaced": " " + session,
        "huge": "A" * 20_000,
        "csrf_as_session": csrf,
    }
    out = {}
    for name, value in variants.items():
        # the raw header, not client.cookies: Django's cookie jar refuses control characters
        probe = _client()
        out[name] = _summary(
            probe.post(
                LOGOUT, secure=True, HTTP_COOKIE=f"kroker_session={value}", HTTP_X_CSRF_TOKEN=csrf
            ),
            session,
            csrf,
        )
    return out


def _tampered_csrf() -> dict[str, Any]:
    client = _client()
    client.get(LOGIN, secure=True)
    session, csrf = _session_of(client)
    out = {}
    out["cookie_rewritten"] = _summary(_rewrite_csrf_cookie(client, "ATTACKER"), session, csrf)
    out["unicode_header"] = _summary(_post_with_header(client, "\u00e9\u00e9\u00e9"), session, csrf)
    out["nul_header"] = _summary(_post_with_header(client, "a\x00b"), session, csrf)
    out["huge_header"] = _summary(_post_with_header(client, "A" * 20_000), session, csrf)
    return out


def _rewrite_csrf_cookie(client: Any, value: str) -> Any:
    client.cookies["kroker_csrf"] = value
    return client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=value)


def _post_with_header(client: Any, value: str) -> Any:
    return client.post(LOGOUT, secure=True, HTTP_X_CSRF_TOKEN=value)
