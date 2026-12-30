"""027 T407 (routes): the child-interpreter probes behind test_sign_in_routes.py.

Each function sets Django up from the environment the row gave it, drives the three sign-in routes
through Django's test client (the URLconf of kroker_server, with real HTTP semantics: cookies,
redirects, headers), and prints one JSON object as its last line (sign_in_probes' contract: _setup,
_emit and RESULTS). The provider is the stub of oidc_stub.py, which runs in the test process; the
browser's hop to it is made here with httpx, as sign_in_probes does. A probe that raises crashes its
child, and the row that reads it fails with the child's stderr: a missing route answers 404, which
the rows read as a status, and only a step that cannot go on raises.

Every response is recorded whole: status, Content-Type, Location, the body text and each cookie's
attributes. The rows read those records; they never reach into the services.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import parse_qs, urlsplit

from sign_in_probes import (  # noqa: F401 - RESULTS, _emit and _setup are the kit's names
    RESULTS,
    _emit,
    _follow,
    _morsel,
    _request_row,
    _session_row,
    _setup,
)

LOGIN = "/api/v1/auth/login"
CALLBACK = "/api/v1/auth/callback"
LOGOUT = "/api/v1/auth/logout"
LOGIN_COOKIE = "kroker_login"
SESSION_COOKIE = "kroker_session"
CSRF_COOKIE = "kroker_csrf"
CSRF_HEADER = "HTTP_X_CSRF_TOKEN"
HOST = {"HTTP_HOST": "localhost"}
BAD_RETURN_TO = ("https://evil.test/x", "//evil.test/x", "work", "/\\evil.test")


def _client():
    from django.test import Client

    return Client(secure=True, **HOST)


def _view(response) -> dict[str, Any]:
    """Everything a browser would see of one response."""
    return {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "location": response.get("Location", ""),
        "text": response.content.decode("utf-8", errors="replace"),
        "cookies": {name: _morsel(morsel) for name, morsel in response.cookies.items()},
    }


def _problem(view: dict[str, Any]) -> dict[str, Any]:
    """The refusal of a view: its status, its Content-Type, and the code its body names."""
    try:
        body = json.loads(view["text"])
    except ValueError:
        body = None
    code = body.get("code") if isinstance(body, dict) else None
    return {"status": view["status"], "content_type": view["content_type"], "code": code}


def _cleared(morsel: dict[str, Any] | None) -> bool:
    """A cookie the response clears: empty, or expired at once."""
    return morsel is not None and (morsel["value"] == "" or str(morsel["max_age"]) == "0")


def _alive(token: str) -> bool:
    row = _session_row(token)
    return row is not None and row["revoked_at"] is None


def _revoked(token: str) -> bool:
    row = _session_row(token)
    return row is not None and row["revoked_at"] is not None


def _login(client, return_to: str | None = "/work") -> dict[str, Any]:
    data = {} if return_to is None else {"return_to": return_to}
    return _view(client.get(LOGIN, data))


def _start_and_follow(client, return_to: str = "/work") -> tuple[dict[str, Any], str]:
    """A login the way a browser makes it: start it, follow to the provider, and return the
    callback location the provider redirected to (with its code and state)."""
    login = _login(client, return_to)
    if login["status"] != 302:  # no redirect to follow: the callback is asked for bare
        return login, CALLBACK
    hop = _follow(login["location"])
    return login, hop["location"]


def _path_and_query(location: str) -> str:
    target = urlsplit(location)
    return f"{target.path}?{target.query}" if target.query else target.path


def _query_of(location: str) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlsplit(location).query).items()}


# --- GET /api/v1/auth/login ---------------------------------------------------------------------


def login_redirect() -> None:
    client = _client()
    view = _login(client)
    RESULTS["login"] = view
    cookie = view["cookies"].get(LOGIN_COOKIE)
    RESULTS["login_cookie"] = cookie
    target = urlsplit(view["location"])
    RESULTS["login_target"] = {
        "origin": f"{target.scheme}://{target.netloc}",
        "path": target.path,
        "query": _query_of(view["location"]),
    }
    RESULTS["state_is_the_cookie"] = (
        cookie is not None and _query_of(view["location"]).get("state") == cookie["value"]
    )


def login_dev_unicode() -> None:
    RESULTS["unicode"] = _view(_client().get(LOGIN, {"return_to": "/runs/\u00a1\u2603"}))


def login_dev() -> None:
    view = _login(_client(), "/work")
    RESULTS["dev_login"] = view
    session = view["cookies"].get(SESSION_COOKIE)
    RESULTS["dev_session"] = session
    RESULTS["dev_csrf"] = view["cookies"].get(CSRF_COOKIE)
    RESULTS["dev_session_row"] = session is not None and _alive(session["value"])


def login_bad_return_to() -> None:
    client = _client()
    for index, value in enumerate(BAD_RETURN_TO):
        RESULTS[f"bad_{index}"] = {
            "value": value,
            **_problem(_view(client.get(LOGIN, {"return_to": value}))),
        }


def login_not_configured() -> None:
    RESULTS["not_configured"] = _problem(_view(_client().get(LOGIN)))


# --- GET /api/v1/auth/callback ------------------------------------------------------------------


def callback_happy() -> None:
    client = _client()
    login, location = _start_and_follow(client)
    RESULTS["login"] = login
    done = _view(client.get(_path_and_query(location)))
    RESULTS["callback"] = _problem(done) if done["status"] >= 400 else done
    session = done["cookies"].get(SESSION_COOKIE)
    RESULTS["callback_session"] = session
    RESULTS["callback_csrf"] = done["cookies"].get(CSRF_COOKIE)
    RESULTS["callback_session_row"] = session is not None and _alive(session["value"])
    RESULTS["login_cookie_cleared"] = _cleared(done["cookies"].get(LOGIN_COOKIE))


def callback_state_mismatch() -> None:
    client = _client()
    _login_, location = _start_and_follow(client)
    client.cookies[LOGIN_COOKIE] = "a-state-that-was-never-given"
    done = _view(client.get(_path_and_query(location)))
    RESULTS["state_mismatch"] = {**_problem(done), "session_set": SESSION_COOKIE in done["cookies"]}


def callback_missing_login_cookie() -> None:
    client = _client()
    _login_, location = _start_and_follow(client)
    client.cookies.pop(LOGIN_COOKIE, None)
    done = _view(client.get(_path_and_query(location)))
    RESULTS["missing_cookie"] = {**_problem(done), "session_set": SESSION_COOKIE in done["cookies"]}


def callback_missing_parts() -> None:
    client = _client()
    _login_, location = _start_and_follow(client)
    query = _query_of(location)
    RESULTS["missing_code"] = _problem(
        _view(client.get(CALLBACK, {"state": query.get("state", "")}))
    )
    RESULTS["missing_state"] = _problem(
        _view(client.get(CALLBACK, {"code": query.get("code", "")}))
    )


def callback_unknown_state() -> None:
    client = _client()
    client.cookies[LOGIN_COOKIE] = "never-started"
    RESULTS["unknown_state"] = _problem(
        _view(client.get(CALLBACK, {"code": "x-code", "state": "never-started"}))
    )


def callback_provider_refused() -> None:
    client = _client()
    _login_, location = _start_and_follow(client)
    state = _query_of(location).get("state", "")
    RESULTS["refused"] = _problem(
        _view(client.get(CALLBACK, {"error": "access_denied", "state": state}))
    )


def callback_replay() -> None:
    client = _client()
    _login_, location = _start_and_follow(client)
    spent = client.cookies[LOGIN_COOKIE].value if LOGIN_COOKIE in client.cookies else ""
    _view(client.get(_path_and_query(location)))
    client.cookies[LOGIN_COOKIE] = spent
    RESULTS["replay"] = _problem(_view(client.get(_path_and_query(location))))


def callback_secrets() -> None:
    """Nothing the flow holds reaches the browser: not the provider's code, not the PKCE verifier,
    not the client secret, not an id token (a JWT begins eyJ)."""
    client = _client()
    login, location = _start_and_follow(client)
    state = client.cookies[LOGIN_COOKIE].value if LOGIN_COOKIE in client.cookies else ""
    row = _request_row(state) if state else None
    done = _view(client.get(_path_and_query(location)))
    secret = os.environ.get("KROKER_OIDC_CLIENT_SECRET", "")
    needles = {
        "code": _query_of(location).get("code", ""),
        "verifier": row["code_verifier"] if row else "",
        "client_secret": secret,
        "id_token": "eyJ",
    }
    leaked = set()
    for view in (login, done):
        surfaces = [view["text"], view["location"]]
        surfaces += [morsel["value"] for morsel in view["cookies"].values() if morsel]
        for name, needle in needles.items():
            if needle and any(needle in surface for surface in surfaces):
                leaked.add(name)
    RESULTS["login"] = login
    RESULTS["leaked"] = sorted(leaked)
    RESULTS["needles_checked"] = sorted(name for name, needle in needles.items() if needle)


# --- POST /api/v1/auth/logout -------------------------------------------------------------------


def logout_cases() -> None:
    client = _client()
    RESULTS["logout_login"] = _login(client, "/")
    session = client.cookies[SESSION_COOKIE].value if SESSION_COOKIE in client.cookies else ""
    csrf = client.cookies[CSRF_COOKIE].value if CSRF_COOKIE in client.cookies else ""
    RESULTS["no_session"] = _problem(_view(_client().post(LOGOUT)))
    RESULTS["missing_csrf"] = _problem(_view(client.post(LOGOUT)))
    RESULTS["missing_csrf_session_alive"] = _alive(session)
    RESULTS["wrong_csrf"] = _problem(_view(client.post(LOGOUT, **{CSRF_HEADER: "forged"})))
    RESULTS["wrong_csrf_session_alive"] = _alive(session)
    done = _view(client.post(LOGOUT, **{CSRF_HEADER: csrf}))
    RESULTS["logout"] = done
    RESULTS["revoked_after_logout"] = _revoked(session)
    RESULTS["cleared"] = {
        name: _cleared(done["cookies"].get(name)) for name in (SESSION_COOKIE, CSRF_COOKIE)
    }
    client.cookies[SESSION_COOKIE] = session
    client.cookies[CSRF_COOKIE] = csrf
    RESULTS["reused_after_logout"] = _problem(_view(client.post(LOGOUT, **{CSRF_HEADER: csrf})))
