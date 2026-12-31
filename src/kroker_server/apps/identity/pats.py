"""Personal access tokens (027 T410; FR-ID-033, FR-ID-051, AS-ID-12..14).

A token is 256 random bits shown once; the store keeps its sha256 and nothing that would give it
back. It acts as its person, within the projects it names, and never longer than its expiry.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import datetime
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ...db.scoping import Scope, limit_to_token
from ...http import idempotency
from ...http.guard import Principal, authorize, projects_of
from ...http.problems import ApiProblem
from ..audit.services import record
from .models import Pat

PREFIX = "kpat_"


def _scope() -> Scope:
    return Scope(settings.COMPANY_ID, frozenset())  # a token is a person's, not a project's


def _of(person_id: str) -> Any:
    return Pat.objects.scoped(_scope()).filter(person=person_id)


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8", "surrogateescape")).hexdigest()


def _new_secret() -> str:
    return PREFIX + secrets.token_urlsafe(32)


def _shape(row: Pat) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "project_scope": list(row.project_scope),
        "decision_scope": row.decision_scope,
        "expires_at": row.expires_at,
        "created_at": row.created_at,
        "revoked_at": row.revoked_at,
        "last_used_at": row.last_used_at,
    }


def _unauthenticated(detail: str) -> ApiProblem:
    return ApiProblem(401, "unauthenticated", detail)


def principal_of(header: str) -> Principal:
    """The person of an ``Authorization: Bearer`` header, limited to the token's scope from here
    to the end of the request; anything else is a 401."""
    parts = header.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].startswith(PREFIX):
        raise _unauthenticated("The token is not valid.")
    row = Pat.objects.scoped(_scope()).filter(token_hash=_hash(parts[1])).first()
    now = timezone.now()
    if row is None:
        raise _unauthenticated("The token is not valid.")
    if row.revoked_at is not None:
        raise _unauthenticated("The token was revoked.")
    if row.expires_at is None or row.expires_at <= now:
        raise _unauthenticated("The token has expired.")
    Pat.objects.scoped(_scope()).filter(id=row.id).update(last_used_at=now)
    limit_to_token(row.person, frozenset(row.project_scope))
    return Principal("person", row.person, token=True, decision_scope=row.decision_scope)


def _invalid(detail: str) -> ApiProblem:
    return ApiProblem(422, "validation_failed", detail)


def create(
    principal: Principal,
    *,
    name: str,
    project_scope: list[str],
    expires_at: datetime,
    decision_scope: bool,
    key: str,
) -> dict[str, Any]:
    """The new token and its secret. The same key and body again is the same token with a new
    secret: the first cannot be read back, and whoever repeats the call did not get it."""
    authorize(principal, "identity_createPat")
    if principal.token:
        raise ApiProblem(403, "not_a_person", "A token may not make tokens: sign in.")
    if not name.strip() or "\x00" in name:
        raise _invalid("A token has a name.")
    wanted = sorted(set(project_scope))
    if not wanted:
        raise _invalid("project_scope must name at least one project.")
    if not set(wanted) <= projects_of(principal.id):
        raise _invalid("project_scope names a project you are not a member of.")
    if expires_at.tzinfo is None or expires_at <= timezone.now():
        raise _invalid("expires_at is a time to come, with its offset.")
    secret = _new_secret()
    made: list[str] = []

    def action() -> tuple[int, str]:
        row = Pat.objects.create_in(
            _scope(),
            id=f"pat_{uuid.uuid4().hex}",
            person=principal.id,
            name=name,
            token_hash=_hash(secret),
            project_scope=wanted,
            decision_scope=decision_scope,
            expires_at=expires_at,
            created_at=timezone.now(),
        )
        record(principal, channel=principal.channel, action="pat.create", object=row.id)
        made.append(row.id)
        return 201, row.id

    with transaction.atomic():
        _, pat_id = idempotency.run(
            _scope(),
            principal=principal.id,
            operation="identity_createPat",
            key=key,
            body=json.dumps(
                [name, wanted, expires_at.isoformat(), decision_scope], ensure_ascii=True
            ).encode("ascii"),
            action=action,
        )
        row = _of(principal.id).select_for_update().get(id=pat_id)
        # a repeat: the earlier secret stops working. A revoked token stays as it is, so the
        # secret answered for it was never stored.
        if not made and row.revoked_at is None:
            _of(principal.id).filter(id=pat_id).update(token_hash=_hash(secret))
            record(principal, channel=principal.channel, action="pat.reissue", object=pat_id)
    return {**_shape(row), "secret": secret}


def list_tokens(principal: Principal) -> dict[str, Any]:
    """All of the person's tokens: the contract gives this list no cursor to ask a next page by."""
    authorize(principal, "identity_listPats")
    rows = _of(principal.id).order_by("-created_at", "-id")
    return {"items": [_shape(row) for row in rows], "next_cursor": None}


def revoke(principal: Principal, pat_id: str) -> None:
    """The token is dead from the next call; revoking it again changes nothing."""
    authorize(principal, "identity_revokePat")
    missing = ApiProblem(404, "not_found", "No token of yours has that id.")
    if "\x00" in pat_id:
        raise missing
    with transaction.atomic():
        row = _of(principal.id).filter(id=pat_id).select_for_update().first()
        if row is None:
            raise missing
        if row.revoked_at is None:
            _of(principal.id).filter(id=pat_id).update(revoked_at=timezone.now())
            record(principal, channel=principal.channel, action="pat.revoke", object=pat_id)
