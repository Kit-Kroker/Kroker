"""The gateway's authentication and permission rule (027 T411; R-19, FR-PLT-004).

A request carries the control plane's ten-minute token. It is verified against the API's published
keys, read through ingest, and each operation's ``x-kroker-permission`` is checked against its
claims. Whatever cannot be shown is refused.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import jwt
from dmr.security import SyncAuth

from kroker_api._emit import operation_rule

from .http import GatewayProblem

ISSUER = "kroker"
AUDIENCE = "kroker-gateway"
ALGORITHMS = ("RS256", "ES256")
LIFETIME = 600  # seconds (FR-PLT-004)
KEPT = 300  # seconds a key set is used before it is read again
REFETCH_EVERY = 30  # seconds between reads caused by an unknown key id
_PROJECT = re.compile(r"prj_[A-Za-z0-9_-]+")
_SPACE = re.compile(r"spc_[A-Za-z0-9_-]+")

ROLES = ("owner", "tech_lead", "product_owner", "developer", "designer", "qa", "viewer")
_EVERY = frozenset(ROLES[:-1])
# the roles that hold each data-plane permission without a condition; held equal to
# api/permissions.yaml by tests/kroker_gateway/test_auth.py. The gateway may not import the API's.
PERMISSIONS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "project.read": frozenset(ROLES),
        "decision.answer": _EVERY,
        "work.start": _EVERY,
        "work.steer": frozenset({"owner", "tech_lead", "developer", "qa"}),
        "work.pull": frozenset({"owner", "tech_lead", "developer"}),
        "chat.post": _EVERY,
    }
)
_COMPANY_OWNER_ONLY = frozenset({"connection.manage"})
_BY_GRANT = frozenset({"brain.write", "brain.revert", "brain.quarantine"})


class Refused(GatewayProblem):
    """A call that is not let through: 401 for a token, 403 for what it does not allow."""


def _unauthenticated() -> Refused:
    return Refused(401, "unauthenticated", "A valid gateway token is required.")


def _denied() -> Refused:
    return Refused(403, "scope_missing", "The token does not allow this.")


@dataclass(frozen=True)
class Claims:
    principal_id: str
    projects: Mapping[str, str]  # project -> role
    company_owner: bool
    spaces: Mapping[str, frozenset[str]]  # Brain space -> grants


def _fetch_from_ingest() -> dict[str, Any]:
    from sdlc.ingest.client import IngestClient

    async def read() -> dict[str, Any]:
        async with IngestClient.from_env(attempts=1, timeout_s=5.0) as client:
            return await client.get_jwks()

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(read())
    with ThreadPoolExecutor(max_workers=1) as apart:  # an async caller already runs a loop
        return apart.submit(asyncio.run, read()).result()


class KeySet:
    """The API's public keys, cached. A failed read accepts nothing."""

    def __init__(self, fetch: Callable[[], Any] = _fetch_from_ingest) -> None:
        self._fetch = fetch
        self._lock = threading.Lock()
        self._keys: dict[str, tuple[str, Any]] = {}
        self._read_at: float | None = None
        self._unknown_at: float | None = None

    def _read(self) -> None:
        """Replace the keys with what is published now; raises when that cannot be read."""
        document = self._fetch()
        held: dict[str, tuple[str, Any]] = {}
        for entry in document["keys"]:
            algorithm, kid = entry.get("alg"), entry.get("kid")
            if algorithm not in ALGORITHMS or entry.get("use") != "sig":
                continue
            if entry.get("kty") != {"RS256": "RSA", "ES256": "EC"}[algorithm]:
                continue
            if not isinstance(kid, str) or not kid:
                continue
            public = {k: v for k, v in entry.items() if k in ("kty", "n", "e", "crv", "x", "y")}
            held[kid] = (algorithm, jwt.PyJWK(public, algorithm=algorithm).key)
        self._keys, self._read_at = held, time.monotonic()

    def find(self, kid: str) -> tuple[str, Any]:
        """``(algorithm, public key)`` of `kid`, or the refusal."""
        with self._lock:
            now = time.monotonic()
            expired = self._read_at is None or now - self._read_at > KEPT
            if expired:
                try:
                    self._read()
                except Exception:  # keys past their time are trusted no longer
                    self._keys, self._read_at = {}, None
                    raise _unauthenticated() from None
            elif kid not in self._keys and (
                self._unknown_at is None or now - self._unknown_at >= REFETCH_EVERY
            ):
                self._unknown_at = now
                # a stranger's kid caused this read: its failure costs the keys held nothing
                with contextlib.suppress(Exception):
                    self._read()
            if kid not in self._keys:
                raise _unauthenticated()
            return self._keys[kid]


_published = KeySet()


def _claims(payload: dict[str, Any]) -> Claims:
    """The payload's claims, or a ValueError: a claim of another shape is not read."""

    def text(value: Any) -> str:
        if not isinstance(value, str) or not value:
            raise ValueError("not a name")
        return value

    def name(value: Any, shape: re.Pattern[str]) -> str:
        if not shape.fullmatch(text(value)):
            raise ValueError("not an id of its kind")
        return value

    if type(payload["company_owner"]) is not bool:
        raise ValueError("company_owner")
    principal = payload["principal"]
    if principal["kind"] != "person" or principal["id"] != payload["sub"]:
        raise ValueError("the principal is not the subject")
    projects = {name(p["project_id"], _PROJECT): text(p["role"]) for p in payload["projects"]}
    spaces = {}
    for space in payload["brain_space_grants"]:
        grants = space["grants"]
        if not isinstance(grants, list):
            raise ValueError("grants")
        spaces[name(space["space_id"], _SPACE)] = frozenset(text(grant) for grant in grants)
    return Claims(
        text(payload["sub"]),
        MappingProxyType(projects),
        payload["company_owner"],
        MappingProxyType(spaces),
    )


def verify(token: str, keys: KeySet | None = None) -> Claims:
    """The claims of a token the control plane signed for this gateway, while it lasts."""
    keys = _published if keys is None else keys
    try:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if header.get("alg") not in ALGORITHMS or "zip" in header:
            raise _unauthenticated()
        if not isinstance(kid, str) or not kid:
            raise _unauthenticated()
        algorithm, key = keys.find(kid)  # nothing the header carries or points to is a key
        payload = jwt.decode(
            token,
            key,
            algorithms=[algorithm],
            audience=AUDIENCE,
            issuer=ISSUER,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
        if payload["aud"] != AUDIENCE:  # a list that merely holds it is not this token's
            raise _unauthenticated()
        issued, expires = payload["iat"], payload["exp"]
        if type(issued) not in (int, float) or type(expires) not in (int, float):
            raise _unauthenticated()
        if not 0 < expires - issued <= LIFETIME:
            raise _unauthenticated()
        return _claims(payload)
    except Refused:
        raise
    except Exception:  # a token is a stranger's text: any failure to read it is a refusal
        raise _unauthenticated() from None


def require(
    claims: Claims, permission: str, *, project: str | None = None, space: str | None = None
) -> None:
    """Pass, or refuse. A conditional cell (own, unprotected) is not held by the claims."""
    if permission == "public":
        return
    if project is not None and project not in claims.projects:
        if not (permission in _COMPANY_OWNER_ONLY and claims.company_owner):
            raise _denied()
    if permission in _COMPANY_OWNER_ONLY:
        if not claims.company_owner:
            raise _denied()
        return
    if permission in _BY_GRANT:
        if space is None or permission not in claims.spaces.get(space, frozenset()):
            raise _denied()
        return
    roles = [claims.projects[project]] if project is not None else list(claims.projects.values())
    if not any(role in PERMISSIONS.get(permission, frozenset()) for role in roles):
        raise _denied()


def authorize(
    claims: Claims, operation_id: str, *, project: str | None = None, space: str | None = None
) -> None:
    """`require` with the data-plane operation's own rule. An unknown operation is a KeyError."""
    operation, _ = operation_rule("data-plane", operation_id)
    require(claims, operation["x-kroker-permission"], project=project, space=space)


class GatewayAuth(SyncAuth):
    """Sets ``request.claims`` from the bearer token, before anything else is read."""

    __slots__ = ()

    @property
    def www_authenticate_challenge(self) -> str | None:
        return "Bearer"

    def __call__(self, endpoint: Any, controller: Any) -> GatewayAuth:
        scheme, _, token = controller.request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise _unauthenticated()
        controller.request.claims = verify(token)
        return self

    def security_schemes(self, metadata: Any, controller_cls: Any) -> dict[str, Any]:
        return {}

    def security_requirements(self, metadata: Any, controller_cls: Any) -> list[Any]:
        return []

    def provide_response_specs(
        self, metadata: Any, controller_cls: Any, existing_responses: Any
    ) -> list[Any]:
        return []  # each route declares its own statuses
