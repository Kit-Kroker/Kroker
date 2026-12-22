"""Q401: the seed. Signs Olga in through the bootstrap link, creates Billing and Search, invites the
personas with their roles, mints a personal access token per person, and writes the artifacts.

Every operation the seed calls is named in OPERATIONS and checked against the contract by
test_driver.py, so the mapping cannot drift from api-v1.0.0 unnoticed.

Three things the contract does not define stay behind a seam (`IdentityProvider`), and the seed
checks the seam before its first write, so an unwired provider leaves the stack untouched:

- the bundled identity provider's local sign-in: `/auth/login` sends the person to the provider,
  and `/auth/callback` sets `kroker_session`. The provider's own form is not in the contract (T407);
- the CSRF token a write under the session needs: no operation issues one in the contract (T407);
- the installer's one-time bootstrap link: the install writes it to `bootstrap.json` (T117).

A blocked seed raises `SeedBlocked` with the task that unblocks it; the driver exits 3 with that
name. A contract mismatch raises `SeedFailed` (exit 1), never a silent pass.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from tests.qa_track.stack.api import (
    Client,
    bootstrap_owner,
    create_pat,
    create_project,
    get_me,
    invite_member,
    origin_of,
)

STACK_FILE = "stack.json"
PRINCIPALS_FILE = "principals.json"
BOOTSTRAP_FILE = "bootstrap.json"
PAT_LIFETIME = timedelta(days=30)

# The seed's operations, by name: (method, path, operationId in api/control-plane). test_driver.py
# checks every operationId against the contract.
OPERATIONS: dict[str, tuple[str, str, str]] = {
    "bootstrap": ("POST", "/bootstrap/owner", "identity_bootstrapOwner"),
    "sign-in start": ("GET", "/auth/login", "identity_startLogin"),
    "sign-in callback": ("GET", "/auth/callback", "identity_completeLogin"),
    "whoami": ("GET", "/me", "identity_getMe"),
    "create project": ("POST", "/projects", "projects_createProject"),
    "invite": ("POST", "/projects/{project_id}/members", "projects_inviteMember"),
    "mint PAT": ("POST", "/me/pats", "identity_createPat"),
}

PROJECTS = ("Billing", "Search")


@dataclass(frozen=True)
class Persona:
    """A seeded person: the spec's name, a synthetic email on the reserved .test domain, and the
    contract role id in each project they belong to."""

    key: str
    name: str
    email: str
    memberships: dict[str, str]


# Mirrors qa/e2e/support/personas.ts. Olga creates both projects, so she is their Owner by creation
# (projects_createProject: "she is its Owner"). Ben's Search role is not in the spec: developer is
# an assumption, named here, to be confirmed against the spec.
ROSTER: tuple[Persona, ...] = (
    Persona("olga", "Olga", "olga@qa.kroker.test", {"Billing": "owner", "Search": "owner"}),
    Persona("tess", "Tess", "tess@qa.kroker.test", {"Billing": "tech_lead"}),
    Persona("pat", "Pat", "pat@qa.kroker.test", {"Billing": "product_owner"}),
    Persona("dana", "Dana", "dana@qa.kroker.test", {"Billing": "developer"}),
    Persona("vic", "Vic", "vic@qa.kroker.test", {"Billing": "viewer"}),
    Persona("ann", "Ann", "ann@qa.kroker.test", {"Billing": "tech_lead"}),
    Persona("ben", "Ben", "ben@qa.kroker.test", {"Search": "developer"}),
)


class SeedBlocked(Exception):
    """The seed cannot run until the named task lands. Not a failure of the seed."""

    def __init__(self, unblock: str, reason: str) -> None:
        self.unblock = unblock
        super().__init__(f"BLOCKED ({unblock}): {reason}")


class SeedFailed(Exception):
    """The stack answered, and not as the contract says."""


class IdentityProvider(Protocol):
    def ready(self) -> None:
        """Raises SeedBlocked when the provider is not wired. Called before any write."""

    def sign_in(self, base_url: str, email: str) -> str:
        """Signs the person in; returns the session cookie's value."""

    def csrf_token(self, base_url: str, session: str) -> str:
        """The X-CSRF-Token a write under `session` carries."""


class BundledProvider:
    """The bundled identity provider's local sign-in. Not in the contract: wired by T407."""

    _WHY = (
        "the bundled identity provider's local sign-in is not in the contract: /auth/login "
        "redirects to the provider's form and /auth/callback sets kroker_session, and the form's "
        "contract is T407's to define"
    )

    def ready(self) -> None:
        raise SeedBlocked("T407", self._WHY)

    def sign_in(self, base_url: str, email: str) -> str:
        raise SeedBlocked("T407", self._WHY)

    def csrf_token(self, base_url: str, session: str) -> str:
        raise SeedBlocked(
            "T407",
            "no operation issues the X-CSRF-Token a write under the session cookie needs "
            "(identity.yaml documents the rejection only)",
        )


def read_json(path: Path, *, unblock: str, what: str) -> Any:
    """A JSON artifact, or SeedBlocked naming the task that writes it."""
    if not path.is_file():
        raise SeedBlocked(unblock, f"{what} is absent at {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SeedFailed(f"{path} is not JSON ({error})") from error


def write_private_json(path: Path, data: Any) -> None:
    """Writes `data` atomically with owner-only permissions: the file holds bearer tokens."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(temporary, path)


def _expiry(now: datetime) -> str:
    return (now + PAT_LIFETIME).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_seed(
    state_dir: Path,
    provider: IdentityProvider | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Seeds the stack named by `state_dir/stack.json`; writes `principals.json`; returns it."""
    provider = provider or BundledProvider()
    moment = now or datetime.now(UTC)
    stack = read_json(state_dir / STACK_FILE, unblock="T117", what="the stack origin (stack.json)")
    try:
        base = origin_of(stack)
    except ValueError as error:
        raise SeedFailed(str(error)) from error
    bootstrap = read_json(
        state_dir / BOOTSTRAP_FILE,
        unblock="T117",
        what="the installer's one-time bootstrap link (bootstrap.json)",
    )
    token = bootstrap.get("token") if isinstance(bootstrap, dict) else None
    if not isinstance(token, str) or not token:
        raise SeedBlocked("T117", "bootstrap.json carries no token: the install writes it")

    provider.ready()  # the first check that can refuse: nothing is written before it

    anonymous = Client(base)
    bootstrap_owner(anonymous, token, key=str(uuid.uuid4()))
    olga = _signed_in(provider, base, ROSTER[0].email)
    project_ids = {name: create_project(olga, name).id for name in PROJECTS}

    for persona in ROSTER[1:]:
        for project, role in persona.memberships.items():
            invite_member(olga, project_ids[project], persona.email, role)

    principals: dict[str, Any] = {}
    for persona in ROSTER:
        client = _signed_in(provider, base, persona.email)
        me = get_me(client)
        _check_memberships(persona, me, project_ids)
        scope = [project_ids[name] for name in persona.memberships]
        pat = create_pat(
            client,
            name=f"qa-{persona.key}",
            project_scope=scope,
            expires_at=_expiry(moment),
            decision_scope=False,
        )
        principals[persona.key] = {
            "token": pat.secret,
            "pat_id": pat.id,
            "principal_id": me.principal.id,
            "name": persona.name,
            "email": persona.email,
            "projects": dict(persona.memberships),
        }
    write_private_json(state_dir / PRINCIPALS_FILE, principals)
    return principals


def _signed_in(provider: IdentityProvider, base: str, email: str) -> Client:
    session = provider.sign_in(base, email)
    return Client(base, session=session, csrf=provider.csrf_token(base, session))


def _check_memberships(persona: Persona, me: Any, project_ids: Mapping[str, str]) -> None:
    """identity_getMe must list each membership the seed granted, with its role: the seed's THEN."""
    granted = {entry.project.name: entry.role.value for entry in me.projects}
    for project, role in persona.memberships.items():
        if granted.get(project) != role:
            raise SeedFailed(
                f"{persona.name} sees {granted.get(project)!r} in {project}, not the role {role!r} "
                f"the seed invited ({project_ids[project]})"
            )
