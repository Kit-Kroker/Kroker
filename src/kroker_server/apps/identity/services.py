"""Sign-in, the session and the one-time Owner link (027 T407; FR-ID-001..006).

A session is a row: the browser holds its token in an ``HttpOnly`` cookie and a CSRF token in a
cookie the console reads; the store holds their hashes alone. The company Owner is a membership of
role ``owner`` with the project ``""``, as the company's budget has it.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import httpx
from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.http import HttpRequest, HttpResponse
from django.utils import timezone

from ...db.scoping import Scope
from ...http.guard import Principal
from ...http.problems import ApiProblem
from .auth import Provider, pkce, safe_return_to
from .models import (
    BootstrapLink,
    Company,
    Membership,
    Person,
    SignInRequest,
    SignInSession,
)

SESSION_COOKIE = "kroker_session"
CSRF_COOKIE = "kroker_csrf"  # the console reads it (interfaces/dashboard/frontend/src/api)
CSRF_HEADER = "X-CSRF-Token"
LOGIN_COOKIE = "kroker_login"  # ties the callback to the browser that started
LOGIN_PATH = "/api/v1/auth"
SESSION_LIFE = timedelta(hours=12)
REQUEST_LIFE = timedelta(minutes=10)
DEV_SUBJECT = "dev:person"
OWNER, COMPANY_WIDE = "owner", ""
_SAFE = ("GET", "HEAD", "OPTIONS")  # every other method must carry the CSRF token


@dataclass(frozen=True)
class Started:
    location: str
    login_state: str = field(repr=False)


@dataclass(frozen=True)
class SignedIn:
    session_token: str = field(repr=False)
    csrf_token: str = field(repr=False)
    return_to: str = "/"


def _scope() -> Scope:
    return Scope(settings.COMPANY_ID, frozenset({COMPANY_WIDE}))


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


def _same(left: str, right: str) -> bool:
    return hmac.compare_digest(
        left.encode("utf-8", "surrogatepass"), right.encode("utf-8", "surrogatepass")
    )


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _provider(http: httpx.Client) -> Provider:
    if not (settings.OIDC_ISSUER and settings.OIDC_CLIENT_ID and settings.PUBLIC_URL):
        raise ApiProblem(400, "validation_failed", "Sign-in is not configured.")
    return Provider(
        settings.OIDC_ISSUER,
        settings.OIDC_CLIENT_ID,
        settings.OIDC_CLIENT_SECRET or None,
        settings.PUBLIC_URL.rstrip("/") + "/api/v1/auth/callback",
        http,
    )


def _client() -> httpx.Client:
    return httpx.Client(timeout=10, follow_redirects=False)


def _bad_sign_in() -> ApiProblem:
    return ApiProblem(400, "validation_failed", "This sign-in is not one that was started here.")


def start_sign_in(return_to: str | None) -> Started:
    path = safe_return_to(return_to)
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    verifier, challenge = pkce()
    with _client() as http:
        location = _provider(http).authorization_url(state, nonce, challenge)
    now = timezone.now()
    SignInRequest.objects.create_in(
        _scope(),
        state_hash=_hash(state),
        code_verifier=verifier,
        nonce=nonce,
        return_to=path,
        created_at=now,
        expires_at=now + REQUEST_LIFE,
    )
    return Started(location, state)


def _consume(state: str) -> Any:
    """The sign-in `state` started, once: the delete is what lets one caller alone go on."""
    requests = SignInRequest.objects.scoped(_scope()).filter(state_hash=_hash(state))
    with transaction.atomic():
        row = requests.select_for_update().first()
        if row is None:
            raise _bad_sign_in()
        requests.delete()
    if row.expires_at <= timezone.now():
        raise _bad_sign_in()
    return row


def _person(subject: str, email: str, display_name: str) -> str:
    """The id of the person with `subject`, made on their first sign-in."""
    people = Person.objects.scoped(_scope()).filter(oidc_subject=subject)
    found = people.first()
    if found is not None:
        return found.id
    try:
        with transaction.atomic():
            return Person.objects.create_in(
                _scope(),
                id=_new_id("usr"),
                oidc_subject=subject,
                email=email,
                display_name=display_name,
            ).id
    except IntegrityError:  # another sign-in of the same subject made them first
        return people.get().id


def _open_session(person: str, return_to: str) -> SignedIn:
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    now = timezone.now()
    SignInSession.objects.create_in(
        _scope(),
        token_hash=_hash(token),
        person=person,
        csrf_hash=_hash(csrf),
        created_at=now,
        expires_at=now + SESSION_LIFE,
    )
    return SignedIn(token, csrf, return_to)


def _text(claim: Any) -> str:
    return claim if isinstance(claim, str) and claim.isprintable() else ""


def complete_sign_in(code: str, state: str, cookie_state: str | None) -> SignedIn:
    # the state must be the one this browser was given, or another person's sign-in could be
    # finished in it (login CSRF)
    if not state or not cookie_state or not _same(state, cookie_state):
        raise _bad_sign_in()
    request = _consume(state)
    with _client() as http:
        provider = _provider(http)
        claims = provider.verify(provider.exchange(code, request.code_verifier), request.nonce)
    email = _text(claims.get("email"))
    name = _text(claims.get("name")) or _text(claims.get("preferred_username")) or email
    person = _person(claims["sub"], email, name or claims["sub"])
    if email and claims.get("email_verified") is True:
        from ..projects.services import accept_invites  # it shows principals, which read here

        accept_invites(person, email)
    return _open_session(person, safe_return_to(request.return_to))


def _owners():
    return Membership.objects.scoped(_scope()).filter(role=OWNER, project=COMPANY_WIDE)


def _lock_ownership() -> None:
    """One writer of the company's first Owner at a time, until the transaction ends."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))", [f"kroker-owner:{settings.COMPANY_ID}"]
        )


def _make_owner(person: str) -> None:
    company = settings.COMPANY_ID
    if not Company.objects.scoped(_scope()).filter(id=company).exists():
        Company.objects.create_in(_scope(), id=company, name="Company")
    Membership.objects.create_in(
        _scope(), id=_new_id("mbr"), person=person, project=COMPANY_WIDE, role=OWNER
    )


def dev_sign_in(return_to: str | None) -> SignedIn:
    """The ``dev`` profile's development person, who owns the company when nobody does."""
    if not settings.DEV_PERSON:
        raise ApiProblem(400, "validation_failed", "Sign-in is not configured.")
    path = safe_return_to(return_to)
    person = _person(DEV_SUBJECT, "dev@localhost", "Developer")
    with transaction.atomic():
        _lock_ownership()
        if not _owners().exists():
            _make_owner(person)
    return _open_session(person, path)


def _live_session(token: str) -> Any:
    return (
        SignInSession.objects.scoped(_scope())
        .filter(token_hash=_hash(token), revoked_at__isnull=True, expires_at__gt=timezone.now())
        .first()
    )


def session_person(session_token: str | None) -> str | None:
    row = _live_session(session_token) if session_token else None
    return None if row is None else row.person


def require_session(request: HttpRequest) -> str:
    """The signed-in person of `request`; a write must carry the session's CSRF token."""
    token = request.COOKIES.get(SESSION_COOKIE)
    row = _live_session(token) if token else None
    if row is None:
        raise ApiProblem(401, "unauthenticated", "Sign in first.")
    if request.method not in _SAFE:
        given = request.headers.get(CSRF_HEADER, "")
        if not _same(_hash(given), row.csrf_hash):
            raise ApiProblem(403, "csrf_rejected", "The write carries no valid CSRF token.")
    return row.person


def _cookie(response: HttpResponse, name: str, value: str, age: int, *, http_only: bool) -> None:
    response.set_cookie(
        name, value, max_age=age, path="/", secure=True, httponly=http_only, samesite="Lax"
    )


def set_cookies(response: HttpResponse, signed_in: SignedIn) -> None:
    age = int(SESSION_LIFE.total_seconds())
    _cookie(response, SESSION_COOKIE, signed_in.session_token, age, http_only=True)
    _cookie(response, CSRF_COOKIE, signed_in.csrf_token, age, http_only=False)


def clear_cookies(response: HttpResponse) -> None:
    _cookie(response, SESSION_COOKIE, "", 0, http_only=True)
    _cookie(response, CSRF_COOKIE, "", 0, http_only=False)


def set_login_cookie(response: HttpResponse, state: str) -> None:
    response.set_cookie(
        LOGIN_COOKIE,
        state,
        max_age=int(REQUEST_LIFE.total_seconds()),
        path=LOGIN_PATH,
        secure=True,
        httponly=True,
        samesite="Lax",
    )


def clear_login_cookie(response: HttpResponse) -> None:
    response.set_cookie(
        LOGIN_COOKIE, "", max_age=0, path=LOGIN_PATH, secure=True, httponly=True, samesite="Lax"
    )


def logout(request: HttpRequest) -> None:
    require_session(request)
    SignInSession.objects.scoped(_scope()).filter(
        token_hash=_hash(request.COOKIES[SESSION_COOKIE])
    ).update(revoked_at=timezone.now())


def _bootstrap_refused() -> ApiProblem:
    return ApiProblem(403, "bootstrap_link_invalid", "The one-time link was used, or none such.")


def create_bootstrap_link() -> str:
    """The token of a new one-time Owner link, while nobody owns the company."""
    token = secrets.token_urlsafe(32)
    with transaction.atomic():
        _lock_ownership()
        if _owners().exists():
            raise _bootstrap_refused()
        BootstrapLink.objects.create_in(_scope(), token_hash=_hash(token))
    return token


def claim_ownership(person_id: str, token: str, key: str) -> dict[str, str]:
    """:func:`bootstrap_owner` under an ``Idempotency-Key``: the same request again is the same
    answer, though the link is spent."""
    from ...http import idempotency

    def spend() -> tuple[int, str]:
        return 201, bootstrap_owner(person_id, token)["id"]

    _, owner = idempotency.run(
        _scope(),
        principal=person_id,
        operation="identity_bootstrapOwner",
        key=key,
        body=_hash(token).encode("ascii"),
        action=spend,
    )
    person = Person.objects.scoped(_scope()).get(id=owner)
    return {"id": person.id, "kind": "person", "display_name": person.display_name}


def bootstrap_owner(person_id: str, token: str) -> dict[str, str]:
    """Spend the link: `person_id` becomes the company Owner (AS-ID-05)."""
    from ..audit.services import record  # it shows principals, which read sessions from here

    with transaction.atomic():
        _lock_ownership()
        person = Person.objects.scoped(_scope()).filter(id=person_id).first()
        if person is None or _owners().exists():
            raise _bootstrap_refused()
        unspent = BootstrapLink.objects.scoped(_scope()).filter(
            token_hash=_hash(token), used_at__isnull=True
        )
        if unspent.update(used_at=timezone.now()) != 1:
            raise _bootstrap_refused()
        _make_owner(person_id)
        record(
            Principal("person", person_id),
            channel="browser",
            action="company.bootstrap_owner",
            object=settings.COMPANY_ID,
        )
    return {"id": person.id, "kind": "person", "display_name": person.display_name}
