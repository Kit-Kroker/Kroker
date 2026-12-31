"""Who decides (027 T413; FR-ID-020..024): per project, the role each decision kind is routed to.

The table is read when it is needed and cached nowhere, so a change applies to open decisions at
once. A kind a project stored nothing for has the catalogue's default.
"""

from __future__ import annotations

import json
from typing import Any

from django.conf import settings
from django.db import transaction

from kroker_api.control_plane.core import DecisionKind

from ...db.scoping import Scope
from ...http.etag import etag
from ...http.guard import Principal, authorize
from ...http.problems import ApiProblem
from ..audit.services import record
from ..decisions.models import Deciders
from ..identity.models import Membership
from ..identity.permissions import ROLE_PERMISSIONS
from .models import Project
from .services import COMPANY_WIDE, OWNER, visible

# spec-decisions.md, "Catalogue of decision kinds": every kind, with its default role (P7-OQ-4)
DEFAULTS: dict[str, str] = {kind.value: "tech_lead" for kind in DecisionKind} | {
    "clarify": "product_owner",
    "design.review": "designer",
    "budget": OWNER,
    "lab.finalists": OWNER,
    "brain.revert_protected": OWNER,
}


def _scope(project_id: str) -> Scope:
    return Scope(settings.COMPANY_ID, frozenset({project_id}))


def _rows(project_id: str) -> Any:
    return Deciders.objects.scoped(_scope(project_id)).filter(project=project_id)


def table(project_id: str) -> dict[str, str]:
    """Kind to role, as it stands now."""
    stored = dict(_rows(project_id).values_list("decision_kind", "role"))
    return {kind: stored.get(kind, default) for kind, default in DEFAULTS.items()}


def _shape(project_id: str, routed: dict[str, str]) -> dict[str, Any]:
    holders = _held_roles(project_id)
    mappings = [
        {"decision_kind": kind, "role": role, "held": role in holders}
        for kind, role in routed.items()
    ]
    return {"project_id": project_id, "mappings": mappings}


def tag_of(shape: dict[str, Any]) -> str:
    """Of the table as written, kind and role: who holds a role is not what a write replaces."""
    written = [[row["decision_kind"], row["role"]] for row in shape["mappings"]]
    return etag(json.dumps([shape["project_id"], written]))


def _may(role: str, permission: str) -> bool:
    return ROLE_PERMISSIONS[permission].get(role) in ("allow", "company_owner")


def _refusal(kind: str, role: str) -> str | None:
    """Why `kind` may not be routed to `role`; routing never grants a permission (FR-ID-022)."""
    if role == "viewer":
        return "A row must not map to Viewer."
    if not _may(role, "decision.answer"):
        return f"{role} may not answer decisions."
    if kind == "factory.measured" and not (
        _may(role, "pipeline.publish") or _may(role, "agent.publish")
    ):
        return (
            f"{role} holds neither pipeline.publish nor agent.publish, which answering {kind} "
            "requires."
        )
    if kind == "brain.revert_protected" and not _may(role, "brain.revert"):
        return f"In a protected space only the Owner reverts, so {kind} goes to the Owner."
    return None


def _held_roles(project_id: str) -> set[str]:
    """The roles somebody holds in the project. The company Owner holds ``owner`` in every one."""
    scope = Scope(settings.COMPANY_ID, frozenset({project_id, COMPANY_WIDE}))
    held = set()
    for project, role in Membership.objects.scoped(scope).values_list("project", "role"):
        if project != COMPANY_WIDE or role == OWNER:
            held.add(role)
    return held


def unheld_kinds(project_id: str) -> set[str]:
    """The kinds whose role nobody holds in the project (FR-ID-023)."""
    held = _held_roles(project_id)
    return {kind for kind, role in table(project_id).items() if role not in held}


def read(principal: Principal, project_id: str) -> dict[str, Any]:
    visible(principal, project_id)
    authorize(principal, "projects_getDeciders", project=project_id)
    return _shape(project_id, table(project_id))


def replace(
    principal: Principal, project_id: str, if_match: str | None, mappings: list[dict[str, str]]
) -> dict[str, Any]:
    visible(principal, project_id)
    authorize(principal, "projects_updateDeciders", project=project_id)
    wanted = {row["decision_kind"]: row["role"] for row in mappings}
    if len(mappings) != len(DEFAULTS) or set(wanted) != set(DEFAULTS):
        raise ApiProblem(422, "validation_failed", "The table names every decision kind once.")
    errors = [
        {"decision_kind": kind, "role": role, "reason": reason}
        for kind, role in wanted.items()
        if (reason := _refusal(kind, role))
    ]
    if errors:
        detail = f"{len(errors)} mapping(s) are refused."
        raise ApiProblem(422, "validation_failed", detail, errors=errors)
    with transaction.atomic():
        # one writer per project at a time, so two cannot both match the same tag
        if Project.objects.scoped(_scope(project_id)).select_for_update().first() is None:
            raise ApiProblem(404, "not_found", "Nothing of yours has that id.")
        before = table(project_id)
        if if_match != tag_of(_shape(project_id, before)):
            detail = "If-Match does not name the current entity tag."
            raise ApiProblem(412, "stale_if_match", detail)
        after = {kind: wanted[kind] for kind in DEFAULTS}
        changed = [kind for kind in DEFAULTS if before[kind] != after[kind]]
        if changed:
            _rows(project_id).delete()
            for kind, role in after.items():
                Deciders.objects.create_in(
                    _scope(project_id), project=project_id, decision_kind=kind, role=role
                )
            record(
                principal,
                channel=principal.channel,
                action="deciders.update",
                object=project_id,
                project=project_id,
                policy_diff={
                    "before": {kind: before[kind] for kind in changed},
                    "after": {kind: after[kind] for kind in changed},
                },
            )
        return _shape(project_id, after)
