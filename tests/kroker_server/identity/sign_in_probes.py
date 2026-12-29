"""027 T407: the child-interpreter probes behind test_sign_in.py.

Each function sets Django up from the environment the row gave it, runs one scenario against
`kroker_server.apps.identity.services` (the sign-in logic: no HTTP route yet), and prints one JSON
object as its last line. A check that raises is recorded as {"error": ...} for that check, so one
missing name fails only the rows that need it. A refusal is recorded as the ApiProblem's status,
code and detail; anything else that escapes is recorded as "unexpected".

The stub provider runs in the test process; a flow here reaches it over loopback with httpx, as a
browser would be redirected: the authorization URL the services return, then the redirect back.
"""

from __future__ import annotations

import base64
import concurrent.futures
import hashlib
import importlib
import json
import os
from collections.abc import Callable
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

RESULTS: dict[str, Any] = {}


def _emit() -> None:
    print(json.dumps(RESULTS, sort_keys=True, default=str))


def _setup() -> None:
    import django

    django.setup()


def _record(name: str, check: Callable[[], Any]) -> None:
    try:
        RESULTS[name] = check()
    except BaseException as error:  # a failing check is a result, not a crash of the probe
        RESULTS[name] = {"error": f"{type(error).__name__}: {str(error)[:300]}"}


def _services():
    return importlib.import_module("kroker_server.apps.identity.services")


def _audit():
    return importlib.import_module("kroker_server.apps.audit.models")


def _models():
    return importlib.import_module("kroker_server.apps.identity.models")


def _company() -> str:
    return os.environ.get("KROKER_COMPANY_ID") or "company"


def _scope():
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(_company(), frozenset({""}))


def _refusal(call: Callable[[], Any]) -> dict[str, Any]:
    from kroker_server.http.problems import ApiProblem

    try:
        call()
    except ApiProblem as problem:
        return {"status": problem.status, "code": problem.code, "detail": problem.detail}
    except Exception as error:  # not a refusal the contract names
        return {"unexpected": f"{type(error).__name__}: {str(error)[:200]}"}
    return {"accepted": True}


def _digests(value: str) -> set[str]:
    """The encodings a stored SHA-256 of `value` may take: hex, or base64 (standard or url-safe)."""
    raw = hashlib.sha256(value.encode("utf-8")).digest()
    urlsafe = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    return {raw.hex(), base64.b64encode(raw).decode("ascii"), urlsafe}


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _query(url: str) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}


def _follow(location: str) -> dict[str, str]:
    """The browser's hop: the provider's authorization URL, answered by the stub with a redirect."""
    answer = httpx.get(location, follow_redirects=False, timeout=10)
    target = answer.headers.get("location", "")
    return {"status": answer.status_code, "location": target, **_query(target)}


def _login(return_to: str | None = "/work", *, cookie: str | None = None):
    """A whole sign-in: start, follow to the provider, come back with the code and complete."""
    services = _services()
    started = services.start_sign_in(return_to)
    grant = _follow(started.location)
    cookie_value = started.login_state if cookie is None else cookie
    signed = services.complete_sign_in(grant["code"], grant["state"], cookie_value)
    return started, signed


def _rows(model, **filters: Any) -> list[dict[str, Any]]:
    return list(model.objects.scoped(_scope()).filter(**filters).values().iterator())


def _request_row(state: str) -> dict[str, Any] | None:
    rows = _rows(_models().SignInRequest)
    return next((row for row in rows if row["state_hash"] in _digests(state)), None)


def _session_row(token: str) -> dict[str, Any] | None:
    rows = _rows(_models().SignInSession)
    return next((row for row in rows if row["token_hash"] in _digests(token)), None)


def _person_for_subject(subject: str) -> dict[str, Any] | None:
    return next(iter(_rows(_models().Person, oidc_subject=subject)), None)


def _all_text() -> list[str]:
    """Every stored value of the sign-in tables, as text: a raw token would show up here."""
    models = _models()
    texts: list[str] = []
    for model in (models.Person, models.SignInSession, models.SignInRequest, models.BootstrapLink):
        for row in _rows(model):
            texts.extend(str(value) for value in row.values())
    return texts


def _raw_count(sql: str, params: list[Any]) -> int:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return int(cursor.fetchone()[0])


def _raw_values(sql: str, params: list[Any]) -> list[Any]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return [row[0] for row in cursor.fetchall()]


def _session_count() -> int:
    return len(_rows(_models().SignInSession))


def _request_count() -> int:
    return len(_rows(_models().SignInRequest))


def _morsel(morsel: Any) -> dict[str, Any] | None:
    if morsel is None:
        return None
    return {
        "value": morsel.value,
        "httponly": bool(morsel["httponly"]),
        "secure": bool(morsel["secure"]),
        "samesite": morsel["samesite"],
        "path": morsel["path"],
        "max_age": morsel["max-age"],
        "expires": morsel["expires"],
    }


def _concurrently(calls: list[Callable[[], Any]]) -> list[dict[str, Any]]:
    """Each call on its own thread, with its own database connection; its outcome, by position."""
    from django.db import connections

    from kroker_server.http.problems import ApiProblem

    def outcome(call: Callable[[], Any]) -> dict[str, Any]:
        try:
            return {"ok": call()}
        except ApiProblem as problem:
            return {"status": problem.status, "code": problem.code}
        except Exception as error:
            return {"unexpected": f"{type(error).__name__}: {str(error)[:200]}"}
        finally:
            connections.close_all()

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(outcome, calls))


# --- the flow: start, complete ---------------------------------------------------------------


def start_ok() -> None:
    services = _services()
    started = services.start_sign_in("/projects")
    params = _query(started.location)
    RESULTS["authorize_path"] = urlsplit(started.location).path
    RESULTS["response_type"] = params.get("response_type")
    RESULTS["client_id"] = params.get("client_id")
    RESULTS["redirect_uri"] = params.get("redirect_uri")
    RESULTS["scope"] = params.get("scope")
    RESULTS["challenge_method"] = params.get("code_challenge_method")
    RESULTS["has_nonce"] = bool(params.get("nonce"))
    RESULTS["login_state_is_state"] = started.login_state == params.get("state")

    row = _request_row(started.login_state)
    RESULTS["row_found"] = row is not None
    if row is not None:
        RESULTS["row_company"] = row["company_id"]
        RESULTS["row_return_to"] = row["return_to"]
        RESULTS["row_ttl_seconds"] = (row["expires_at"] - row["created_at"]).total_seconds()
        RESULTS["row_challenge_matches_verifier"] = _b64url(
            hashlib.sha256(row["code_verifier"].encode("ascii")).digest()
        ) == params.get("code_challenge")
        RESULTS["row_nonce_matches"] = row["nonce"] == params.get("nonce")
        RESULTS["verifier_in_location"] = row["code_verifier"] in started.location
        RESULTS["state_stored_raw"] = started.login_state in _all_text()
        RESULTS["state_stored_hashed"] = row["state_hash"] in _digests(started.login_state)


def start_bad_return_to() -> None:
    before = _request_count()
    RESULTS["refused"] = _refusal(lambda: _services().start_sign_in("//evil.example"))
    RESULTS["requests_added"] = _request_count() - before


def start_company_from_env() -> None:
    _, signed = _login("/work")
    row = _session_row(signed.session_token)
    RESULTS["session_company"] = row["company_id"] if row else None
    RESULTS["person_company"] = (_person_for_subject("sub-ann") or {}).get("company_id")


def complete_ok() -> None:
    started, signed = _login("/work")
    row = _session_row(signed.session_token)
    person = _person_for_subject("sub-ann")
    RESULTS["return_to"] = signed.return_to
    RESULTS["session_row_found"] = row is not None
    if row is not None:
        RESULTS["session_hash_stored"] = row["token_hash"] in _digests(signed.session_token)
        RESULTS["csrf_hash_stored"] = row["csrf_hash"] in _digests(signed.csrf_token)
        RESULTS["session_ttl_hours"] = (
            row["expires_at"] - row["created_at"]
        ).total_seconds() / 3600
        RESULTS["session_person_matches"] = bool(person) and row["person"] == person["id"]
        RESULTS["session_revoked"] = row["revoked_at"] is not None
    RESULTS["person_found"] = person is not None
    if person is not None:
        RESULTS["person_id_is_usr"] = str(person["id"]).startswith("usr_")
        RESULTS["person_email"] = person["email"]
        RESULTS["person_display_name"] = person["display_name"]
    RESULTS["raw_tokens_stored"] = any(
        token in text for token in (signed.session_token, signed.csrf_token) for text in _all_text()
    )
    RESULTS["request_consumed"] = _request_row(started.login_state) is None


def complete_state_mismatch() -> None:
    services = _services()
    started = services.start_sign_in("/work")
    grant = _follow(started.location)
    before = _session_count()
    RESULTS["refused"] = _refusal(
        lambda: services.complete_sign_in(grant["code"], grant["state"], "not-the-cookie")
    )
    RESULTS["sessions_added"] = _session_count() - before


def complete_unknown_state() -> None:
    services = _services()
    before = _session_count()
    RESULTS["refused"] = _refusal(
        lambda: services.complete_sign_in(
            "code-never-issued", "state-never-issued", "state-never-issued"
        )
    )
    RESULTS["sessions_added"] = _session_count() - before


def complete_expired() -> None:
    from django.utils import timezone

    services = _services()
    started = services.start_sign_in("/work")
    grant = _follow(started.location)
    row = _request_row(started.login_state)
    before = _session_count()
    scope = _scope()
    _models().SignInRequest.objects.scoped(scope).filter(state_hash=row["state_hash"]).update(
        expires_at=timezone.now() - timedelta(minutes=1)
    )
    RESULTS["refused"] = _refusal(
        lambda: services.complete_sign_in(grant["code"], grant["state"], started.login_state)
    )
    RESULTS["sessions_added"] = _session_count() - before


def replay_twice() -> None:
    """The second completion of one state, after the first succeeded. The stub lets the code be
    exchanged again (see the row), so only the request row stands between the two."""
    services = _services()
    started = services.start_sign_in("/work")
    grant = _follow(started.location)
    before = _session_count()
    first = services.complete_sign_in(grant["code"], grant["state"], started.login_state)
    RESULTS["first_ok"] = bool(first.session_token)
    RESULTS["second"] = _refusal(
        lambda: services.complete_sign_in(grant["code"], grant["state"], started.login_state)
    )
    RESULTS["sessions_added"] = _session_count() - before


def replay_concurrent() -> None:
    """Eight completions of one state at once. Exactly one may succeed."""
    services = _services()
    started = services.start_sign_in("/work")
    grant = _follow(started.location)
    before = _session_count()
    outcomes = _concurrently(
        [
            (lambda: services.complete_sign_in(grant["code"], grant["state"], started.login_state))
            for _ in range(8)
        ]
    )
    RESULTS["successes"] = sum("ok" in outcome for outcome in outcomes)
    RESULTS["refusals"] = [outcome for outcome in outcomes if "ok" not in outcome]
    RESULTS["sessions_added"] = _session_count() - before


def person_reused() -> None:
    _login("/work")
    _login("/work")
    rows = _rows(_models().Person, oidc_subject="sub-ann")
    RESULTS["persons_for_subject"] = len(rows)


def person_new_subject() -> None:
    _login("/work")  # the stub's queue gives this login sub-first
    _login("/work")  # and this one sub-second
    first = _person_for_subject("sub-first")
    second = _person_for_subject("sub-second")
    RESULTS["both_found"] = bool(first) and bool(second)
    RESULTS["distinct_ids"] = bool(first) and bool(second) and first["id"] != second["id"]


# --- the session ------------------------------------------------------------------------------


def session_person_states() -> None:
    from django.utils import timezone

    services = _services()
    _, signed = _login("/work")
    row = _session_row(signed.session_token)
    RESULTS["live"] = services.session_person(signed.session_token) == row["person"]
    _models().SignInSession.objects.scoped(_scope()).filter(token_hash=row["token_hash"]).update(
        revoked_at=timezone.now()
    )
    RESULTS["revoked"] = services.session_person(signed.session_token)
    _, expired = _login("/work")
    expired_row = _session_row(expired.session_token)
    _models().SignInSession.objects.scoped(_scope()).filter(
        token_hash=expired_row["token_hash"]
    ).update(expires_at=timezone.now() - timedelta(minutes=1))
    RESULTS["expired"] = services.session_person(expired.session_token)
    RESULTS["unknown"] = services.session_person("token-never-issued")


def require_session_cases() -> None:
    from django.test import RequestFactory

    services = _services()
    _, signed = _login("/work")
    _, other = _login("/work")
    factory = RequestFactory()

    def call(method: str, *, cookie: str | None = None, csrf: str | None = None) -> dict[str, Any]:
        extra: dict[str, str] = {}
        if cookie is not None:
            extra["HTTP_COOKIE"] = f"kroker_session={cookie}"
        if csrf is not None:
            extra["HTTP_X_CSRF_TOKEN"] = csrf
        request = factory.generic(method, "/api/v1/probe", **extra)
        return _refusal_or_person(lambda: services.require_session(request))

    RESULTS["get_no_cookie"] = call("GET")
    RESULTS["get_invalid_cookie"] = call("GET", cookie="token-never-issued")
    RESULTS["get_valid"] = call("GET", cookie=signed.session_token)
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        key = method.lower()
        RESULTS[f"{key}_no_header"] = call(method, cookie=signed.session_token)
        RESULTS[f"{key}_wrong_header"] = call(method, cookie=signed.session_token, csrf="x" * 43)
        RESULTS[f"{key}_session_as_header"] = call(
            method, cookie=signed.session_token, csrf=signed.session_token
        )
        RESULTS[f"{key}_other_session_header"] = call(
            method, cookie=signed.session_token, csrf=other.csrf_token
        )
        RESULTS[f"{key}_right_header"] = call(
            method, cookie=signed.session_token, csrf=signed.csrf_token
        )
    RESULTS["valid_person"] = (_session_row(signed.session_token) or {}).get("person")


def _refusal_or_person(call: Callable[[], Any]) -> dict[str, Any]:
    from kroker_server.http.problems import ApiProblem

    try:
        return {"person": call()}
    except ApiProblem as problem:
        return {"status": problem.status, "code": problem.code}
    except Exception as error:
        return {"unexpected": f"{type(error).__name__}: {str(error)[:200]}"}


def logout_cases() -> None:
    from django.test import RequestFactory

    services = _services()
    factory = RequestFactory()
    _, first = _login("/work")
    old = factory.generic(
        "POST",
        "/api/v1/auth/logout",
        HTTP_COOKIE=f"kroker_session={first.session_token}",
        HTTP_X_CSRF_TOKEN=first.csrf_token,
    )
    result = services.logout(old)
    RESULTS["logout_returned"] = None if result is None else type(result).__name__
    RESULTS["after_logout_person"] = services.session_person(first.session_token)
    RESULTS["old_cookie_refused"] = _refusal_or_person(
        lambda: services.require_session(
            factory.get("/api/v1/probe", HTTP_COOKIE=f"kroker_session={first.session_token}")
        )
    )
    _, second = _login("/work")
    no_csrf = factory.generic(
        "POST", "/api/v1/auth/logout", HTTP_COOKIE=f"kroker_session={second.session_token}"
    )
    RESULTS["logout_without_csrf"] = _refusal(lambda: services.logout(no_csrf))
    RESULTS["second_still_live"] = services.session_person(second.session_token) is not None


def cookies_cases() -> None:
    from django.http import HttpResponse

    services = _services()
    _, signed = _login("/work")
    response = HttpResponse()
    services.set_cookies(response, signed)
    RESULTS["session_cookie"] = _morsel(response.cookies.get("kroker_session"))
    RESULTS["csrf_cookie"] = _morsel(response.cookies.get("kroker_csrf"))
    readable = {name: morsel for name, morsel in response.cookies.items() if not morsel["httponly"]}
    RESULTS["script_readable_cookies"] = sorted(readable)
    RESULTS["session_token_in_script_readable"] = any(
        signed.session_token in morsel.value for morsel in readable.values()
    )
    cleared = HttpResponse()
    services.clear_cookies(cleared)
    RESULTS["cleared_session"] = _morsel(cleared.cookies.get("kroker_session"))
    RESULTS["cleared_csrf"] = _morsel(cleared.cookies.get("kroker_csrf"))


# --- the development person and the audit log -------------------------------------------------


def dev_person_setting() -> None:
    from django.conf import settings

    RESULTS["DEV_PERSON"] = bool(getattr(settings, "DEV_PERSON", False))


def dev_refused() -> None:
    before = _session_count()
    RESULTS["refused"] = _refusal(lambda: _services().dev_sign_in("/"))
    RESULTS["sessions_added"] = _session_count() - before


def dev_fresh() -> None:
    services = _services()
    first = services.dev_sign_in("/")
    person_id = services.session_person(first.session_token)
    RESULTS["first_person_found"] = person_id is not None
    RESULTS["persons_after_first"] = len(_rows(_models().Person))
    RESULTS["owner_rows_after_first"] = len(
        _rows(_models().Membership, person=person_id, role="owner", project="")
    )
    second = services.dev_sign_in("/")
    RESULTS["same_person_again"] = services.session_person(second.session_token) == person_id
    RESULTS["persons_after_second"] = len(_rows(_models().Person))
    RESULTS["owner_rows_after_second"] = len(_rows(_models().Membership, role="owner", project=""))


def dev_owner_exists() -> None:
    models = _models()
    scope = _scope()
    models.Person.objects.create_in(
        scope,
        id="usr_other",
        oidc_subject="sub-other",
        email="other@example.test",
        display_name="Other Owner",
    )
    models.Membership.objects.create_in(
        scope, id="mem_other", person="usr_other", project="", role="owner"
    )
    signed = _services().dev_sign_in("/")
    dev_person = _services().session_person(signed.session_token)
    RESULTS["dev_person_found"] = dev_person is not None
    RESULTS["dev_person_is_owner"] = (
        len(_rows(models.Membership, person=dev_person, role="owner", project="")) > 0
    )
    RESULTS["owner_rows"] = len(_rows(models.Membership, role="owner", project=""))


def audit_null_project() -> None:
    from django.utils import timezone

    models = _models()
    scope = _scope()
    before = _raw_count(
        "select count(*) from audit_entry where company_id = %s and project is null", [_company()]
    )
    _record(
        "company_row_write",
        lambda: (
            _audit().AuditEntry.objects.create_in(
                scope,
                principal="usr_probe",
                principal_kind="person",
                channel="test",
                action="probe",
                object="company",
                project=None,
                at=timezone.now(),
            )
            and "created"
        ),
    )
    RESULTS["company_rows_added"] = (
        _raw_count(
            "select count(*) from audit_entry where company_id = %s and project is null",
            [_company()],
        )
        - before
    )
    RESULTS["null_membership_refused"] = _refusal(
        lambda: models.Membership.objects.create_in(
            scope, id="mem_null", person="usr_probe", project=None, role="owner"
        )
    )


# --- bootstrap ------------------------------------------------------------------------------


def bootstrap_sequence() -> None:
    services = _services()
    models = _models()
    _login("/")  # the stub's queue gives these two logins their subjects, in order
    _login("/")
    first = _person_for_subject("sub-owner-one")["id"]
    second = _person_for_subject("sub-owner-two")["id"]
    RESULTS["company_rows_before"] = _raw_count(
        "select count(*) from company where company_id = %s", [_company()]
    )
    token = services.create_bootstrap_link()
    RESULTS["token_stored_raw"] = token in _all_text()
    RESULTS["token_hash_stored"] = any(
        row["token_hash"] in _digests(token) for row in _rows(models.BootstrapLink)
    )
    calls = [(lambda pid=pid: services.bootstrap_owner(pid, token)) for pid in (first, second) * 4]
    outcomes = _concurrently(calls)
    winners = [outcome["ok"] for outcome in outcomes if "ok" in outcome]
    RESULTS["race_successes"] = len(winners)
    RESULTS["race_refusal_codes"] = sorted(
        {outcome.get("code", "unexpected") for outcome in outcomes if "ok" not in outcome}
    )
    RESULTS["race_refusal_status"] = sorted(
        {outcome.get("status", 0) for outcome in outcomes if "ok" not in outcome}
    )
    if winners:
        winner = winners[0]
        RESULTS["owner_result"] = winner
        RESULTS["winner_is_one_of_two"] = winner.get("id") in (first, second)
    RESULTS["owner_memberships"] = len(_rows(models.Membership, role="owner", project=""))
    RESULTS["company_rows_after"] = _raw_count(
        "select count(*) from company where company_id = %s", [_company()]
    )
    RESULTS["link_used"] = any(
        row["used_at"] is not None and row["token_hash"] in _digests(token)
        for row in _rows(models.BootstrapLink)
    )
    RESULTS["audit_company_rows"] = _raw_count(
        "select count(*) from audit_entry where company_id = %s and project is null", [_company()]
    )
    RESULTS["bootstrap_audit_channels"] = _raw_values(
        "select channel from audit_entry where company_id = %s and action = %s",
        [_company(), "company.bootstrap_owner"],
    )
    RESULTS["replay_after_win"] = _refusal(lambda: services.bootstrap_owner(second, token))
    RESULTS["second_link_after_owner"] = _refusal(lambda: services.create_bootstrap_link())
    RESULTS["unknown_token"] = _refusal(
        lambda: services.bootstrap_owner(second, "token-never-issued")
    )
