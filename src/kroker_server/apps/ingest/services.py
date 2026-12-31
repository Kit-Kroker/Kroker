"""What the data plane posts, and what it reads (027 T418; FR-PLT-003, FR-RT-001, FR-ID-071).

The install has one company, and the plane token reads across its projects: it is no person, so
no membership bounds it. What it may ask is bounded by the operations alone.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from ...db.scoping import Scope
from ...http.guard import COMPANY_WIDE, Principal
from ...http.problems import ApiProblem
from ..agent_access.models import AgentAccessGrant, AgentConnection, BrainSpaceSetting, QuotaSetting
from ..audit.services import record
from ..automations.models import Automation
from ..connections.models import Binding, Connection, SecretRef
from ..events.models import EventHint
from ..identity.models import Membership
from ..identity.permissions import OWNER, ROLE_PERMISSIONS
from ..projects.models import Project
from .models import DataPlaneHeartbeat

HINTS_KEPT = timedelta(hours=24)
# the ids a hint of each type carries beside its project and run, in the order they are stored
_HINT_IDS = ("decision_id", "thread_id", "card_id", "message_id", "session_id")
# api/agent-gateway/roles.yaml, held equal by tests/kroker_server/ingest
AGENT_TOOLS: dict[str, tuple[str, ...]] = {
    "researcher": (
        "archive.read", "board.claim", "board.evidence", "board.read", "board.release",
        "brain.read", "brain.write", "lab.propose", "lab.submit", "sandbox.run",
    ),
    "builder": (
        "board.claim", "board.evidence", "board.read", "board.release", "brain.read",
        "brain.write", "repo.write", "sandbox.run", "tests.run",
    ),
    "reviewer": (
        "board.claim", "board.read", "board.release", "brain.read", "brain.write",
        "lab.compare", "review.comment",
    ),
    "auditor": (
        "activity.read", "board.read", "brain.read", "brain.write", "lab.flag", "metrics.read",
    ),
    "coordinator": (
        "archive.read", "board.create_task", "board.read", "brain.read", "brain.write",
    ),
}  # fmt: skip


def _company(projects: Iterable[str] = ()) -> Scope:
    return Scope(settings.COMPANY_ID, frozenset(projects))


def _whole() -> Scope:
    return Scope(settings.COMPANY_ID, frozenset(), company_wide=True)


def _invalid(detail: str) -> ApiProblem:
    return ApiProblem(422, "validation_failed", detail)


def _not_found() -> ApiProblem:
    return ApiProblem(404, "not_found", "Nothing has that id.")


def _clean(value: Any) -> None:
    """The store holds no NUL, in a text or in a JSON one."""
    if isinstance(value, str) and "\x00" in value:
        raise _invalid("A value holds no NUL.")
    if isinstance(value, dict):
        for key, held in value.items():
            _clean(key)
            _clean(held)
    if isinstance(value, list):
        for held in value:
            _clean(held)


def _known(projects: set[str]) -> None:
    held = Project.objects.scoped(_company(projects)).count()
    if held != len(projects):
        raise _invalid("A project named here does not exist.")


def _project(project_id: str) -> None:
    if "\x00" in project_id or not Project.objects.scoped(_company({project_id})).exists():
        raise _not_found()


# --- what the data plane posts --------------------------------------------------------------------


def post_hints(hints: list[dict[str, Any]]) -> int:
    """Stored under this plane's own sequence; what the data plane numbered them is not kept."""
    _clean(hints)
    now = timezone.now()
    with transaction.atomic():
        projects = {hint["project_id"] for hint in hints}
        _known(projects)
        EventHint.objects.scoped(_whole()).filter(at__lt=now - HINTS_KEPT).delete()
        for hint in hints:
            EventHint.objects.create_in(
                _company({hint["project_id"]}),
                project=hint["project_id"],
                type=hint["type"],
                run_id=hint.get("run_id") or "",
                ids=[hint[name] for name in _HINT_IDS if hint.get(name)],
                at=now,
            )
    return len(hints)


def post_heartbeat(
    at: datetime, version: str, status: str, health: dict[str, Any]
) -> dict[str, Any]:
    _clean([version, health])
    now = timezone.now()
    held = min(at, now)  # a heartbeat from the future would never go stale
    rows = DataPlaneHeartbeat.objects.scoped(_company())
    try:
        with transaction.atomic():
            rows.filter(at__lt=held - HINTS_KEPT).delete()
            DataPlaneHeartbeat.objects.create_in(
                _company(),
                at=held,
                version=version,
                health={"status": status, "detail": health},
            )
    except IntegrityError:  # sent twice
        pass
    return {"recorded_at": held, "status": status}


def post_audit(entry: dict[str, Any], at: datetime) -> dict[str, Any]:
    _clean([entry["principal"], entry["action"], entry["object"], entry.get("policy_diff")])
    principal = entry["principal"]
    session = principal.get("agent_session") or {}
    project = entry.get("project")
    with transaction.atomic():
        if project is not None:
            _known({project})
        try:
            made = record(
                Principal(principal["kind"], principal["id"]),
                channel=entry["channel"],
                action=entry["action"],
                object=entry["object"],
                project=project,
                policy_diff=entry.get("policy_diff"),
                agent_role=session.get("role"),
                on_behalf_of=(session.get("on_behalf_of") or {}).get("id"),
                at=at,
            )
        except ValueError:
            raise _invalid("The principal, channel or agent session is not one recorded.") from None
    return {"id": made, "at": at}


# --- what the data plane reads --------------------------------------------------------------------


def agent_access(project_id: str) -> dict[str, Any]:
    _project(project_id)
    rows = AgentAccessGrant.objects.scoped(_company({project_id}))
    items = rows.order_by("agent_role", "tool").values("agent_role", "tool", "level")
    return {"project_id": project_id, "items": list(items)}


def run_as(automation_id: str) -> dict[str, Any]:
    if "\x00" in automation_id:
        raise _not_found()
    row = Automation.objects.scoped(_whole()).filter(id=automation_id).first()
    if row is None:
        raise _not_found()
    owner = row.budget_owner or (row.run_as if row.run_as.startswith("usr_") else None)
    if owner is None:
        raise _not_found()  # nobody pays: there is nothing to run it as
    return {
        "automation_id": row.id,
        "project_id": row.project,
        "run_as": row.run_as,
        "budget_owner": owner,
        "mode": row.mode,
        "enabled": row.enabled,
        "automation_context": True,
    }


def agent_session(session_id: str) -> dict[str, Any]:
    """A session as it may act now: ended, revoked or acting for someone who has left, it may
    do nothing."""
    if "\x00" in session_id:
        raise _not_found()
    row = AgentConnection.objects.scoped(_whole()).filter(id=session_id).first()
    if row is None:
        raise _not_found()
    active, role_held = _acting_for(row.on_behalf_of, row.project)
    usable = active and row.revoked_at is None and row.state in ("live", "waiting_for_first_call")
    permissions = [
        name for name, cells in ROLE_PERMISSIONS.items() if cells.get(role_held or "") == "allow"
    ]
    by = "project" if row.on_behalf_of.startswith("prj_") else "person"
    return {
        "id": row.id,
        "project_id": row.project,
        "role": row.role,
        "state": "revoked" if row.revoked_at is not None else row.state,
        "revoked_at": row.revoked_at,
        "model_family": row.model_family,
        "family_verified": row.family_verified,
        "on_behalf_of": {"type": by, "id": row.on_behalf_of},
        "on_behalf_of_active": active,
        "current_permissions": sorted(permissions) if usable else [],
        "tools": list(AGENT_TOOLS.get(row.role, ())) if usable else [],
    }


def _acting_for(on_behalf_of: str, project_id: str) -> tuple[bool, str | None]:
    """Whether whom a session acts for is still here, and the role a person holds there."""
    if on_behalf_of.startswith("prj_"):
        if on_behalf_of != project_id:  # a row bound to another project acts for nobody here
            return False, None
        return Project.objects.scoped(_company({on_behalf_of})).exists(), None
    scope = _company({project_id, COMPANY_WIDE})
    held = dict(
        Membership.objects.scoped(scope).filter(person=on_behalf_of).values_list("project", "role")
    )
    role = held.get(project_id)
    company_owner = held.get(COMPANY_WIDE) == OWNER
    return role is not None or company_owner, role


def brain_spaces(project_id: str) -> dict[str, Any]:
    _project(project_id)
    rows = BrainSpaceSetting.objects.scoped(_company({project_id})).order_by("id")
    items = rows.values("id", "name", "protected", "cap_mb", "role_permissions")
    return {"project_id": project_id, "items": list(items)}


def quotas(project_id: str) -> dict[str, Any]:
    _project(project_id)
    rows = QuotaSetting.objects.scoped(_company({project_id})).order_by("scope", "limit_value")
    items = [
        {"scope": row.scope, "limit": row.limit_value, "value": float(row.value)} for row in rows
    ]
    return {"project_id": project_id, "items": items}


_SECRET_REF = re.compile(
    r"company/[a-z0-9][a-z0-9_-]*|project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*"
)


def secret_ref(ref: str) -> dict[str, Any]:
    """What is known of a reference, never its value. Bound to it are the projects that bind a
    connection using it and, for a project's own secret, that project."""
    # a name that is no reference has no row: the lookup declares no 422
    held = None
    if _SECRET_REF.fullmatch(ref):
        held = SecretRef.objects.scoped(_company()).filter(ref=ref).first()
    if held is None:
        raise _not_found()
    using = Connection.objects.scoped(_company()).filter(secret_ref=ref).values("id")
    bindings = Binding.objects.scoped(_whole()).filter(connection__in=using)
    bound = set(bindings.values_list("project", flat=True))
    scope, _, rest = ref.partition("/")
    if scope == "project":
        own = rest.partition("/")[0]
        if Project.objects.scoped(_company({own})).exists():
            bound.add(own)
    return {
        "ref": held.ref,
        "kind": held.kind,
        "masked_credential": held.masked_credential,
        "set_by": held.set_by,
        "set_at": held.set_at,
        "bound_projects": sorted(bound),
    }


def project_refs(ids: list[str]) -> dict[str, Any]:
    """The refs of the ids that exist, each once, in the order asked for."""
    wanted = [value for value in dict.fromkeys(ids) if "\x00" not in value]
    held = {project.id: project for project in Project.objects.scoped(_company(wanted))}
    items = []
    for project in (held[value] for value in wanted if value in held):
        ref = {"id": project.id, "name": project.name}
        if project.colour:
            ref["colour"] = project.colour
        items.append(ref)
    return {"items": items}
