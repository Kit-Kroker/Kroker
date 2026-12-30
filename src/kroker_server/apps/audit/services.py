"""The audit log: one writer, one reader (027 T409; FR-ID-070, FR-ID-072).

A row is written in the transaction of the write it records, and is never changed: the control
role holds no UPDATE or DELETE on the table, and the model refuses both.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.conf import settings
from django.db import connection
from django.utils import timezone

from kroker_api.control_plane.core import Channel, Role

from ...db.scoping import Scope, memberships_of
from ...http.guard import Principal, authorize
from ...http.paging import page
from ...http.problems import ApiProblem
from ..identity.principals import person_names, shown
from ..projects.models import Project
from .models import AuditEntry

COMPANY_WIDE = ""
_READERS = ("owner", "tech_lead")
_KINDS = ("person", "kroker", "agent_session")


def record(
    principal: Principal,
    *,
    channel: str,
    action: str,
    object: str,  # noqa: A002 - the column's and the contract's name
    project: str | None = None,
    policy_diff: dict[str, Any] | None = None,
    agent_role: str | None = None,
    on_behalf_of: str | None = None,
    at: datetime | None = None,
) -> int:
    """Append one entry, inside the caller's transaction, and answer its id. `at` is for a write
    made elsewhere (the data plane's): else it is now."""
    if not connection.in_atomic_block:
        raise RuntimeError("an audit entry is written in the transaction of its write")
    if principal.kind not in _KINDS:
        raise ValueError("no such principal kind")
    if principal.kind == "agent_session":
        if not (on_behalf_of or "").startswith(("usr_", "prj_")):
            raise ValueError("an agent session acts on behalf of a person or a project")
        agent_role = Role(agent_role or "").value  # the contract's roles: another cannot be listed
    elif agent_role is not None or on_behalf_of is not None:
        raise ValueError("only an agent session has a role and acts on behalf of another")
    projects = frozenset() if project is None else frozenset({project})
    return AuditEntry.objects.create_in(
        Scope(settings.COMPANY_ID, projects),
        principal=principal.id,
        principal_kind=principal.kind,
        agent_role=agent_role,
        on_behalf_of=on_behalf_of,
        channel=Channel(channel).value,
        action=action,
        object=object,
        project=project,
        at=at or timezone.now(),
        policy_diff=policy_diff,
    ).id


@dataclass(frozen=True)
class Filters:
    project: str | None = None
    principal: str | None = None
    action: str | None = None
    since: datetime | None = None  # inclusive
    until: datetime | None = None  # exclusive


def _readable(reader: Principal, project: str | None) -> Scope:
    """What `reader` may read, from the memberships as they stand now."""
    held = memberships_of(settings.COMPANY_ID, reader.id)
    company_owner = (COMPANY_WIDE, "owner") in held
    led = frozenset(p for p, role in held if p != COMPANY_WIDE and role in _READERS)
    if company_owner:
        authorize(reader, "audit_listEntries")
        return Scope(settings.COMPANY_ID, frozenset(), company_wide=True)
    if project is not None and project not in led:
        authorize(reader, "audit_listEntries", project=project)
        raise ApiProblem(403, "scope_missing", "A Tech lead reads only their own projects.")
    authorize(reader, "audit_listEntries", project=project, own=bool(led))
    if not led:
        raise ApiProblem(403, "scope_missing", "Your role does not allow this.")
    return Scope(settings.COMPANY_ID, led)


def list_entries(
    reader: Principal, filters: Filters, *, cursor: str | None = None, limit: int | None = None
) -> dict[str, Any]:
    """A page of the log, newest first, as the contract's ``AuditEntryList``."""
    scope = _readable(reader, filters.project)
    wanted = {
        "project": filters.project,
        "principal": filters.principal,
        "action": filters.action,
        "at__gte": filters.since,
        "at__lt": filters.until,
    }
    rows = AuditEntry.objects.scoped(scope).filter(
        **{key: value for key, value in wanted.items() if value is not None}
    )
    entries, next_cursor = page(rows, ("-at", "-id"), cursor=cursor, limit=limit)
    names = person_names({e.principal for e in entries if e.principal_kind == "person"})
    mentioned = frozenset(e.project for e in entries if e.project is not None)
    projects = {
        p.id: p for p in Project.objects.scoped(Scope(settings.COMPANY_ID, mentioned)).all()
    }
    return {
        "items": [_entry(entry, names, projects) for entry in entries],
        "next_cursor": next_cursor,
    }


def _entry(entry: Any, names: dict[str, str], projects: dict[str, Any]) -> dict[str, Any]:
    project = None
    if entry.project is not None:
        held = projects[entry.project]
        project = {"id": held.id, "name": held.name}
        if held.colour:
            project["colour"] = held.colour
    return {
        "id": entry.id,
        "principal": shown(
            entry.principal,
            entry.principal_kind,
            names,
            agent_role=entry.agent_role,
            on_behalf_of=entry.on_behalf_of,
        ),
        "channel": entry.channel,
        "action": entry.action,
        "object": entry.object,
        "project": project,
        "at": entry.at,
        "policy_diff": entry.policy_diff,
    }
