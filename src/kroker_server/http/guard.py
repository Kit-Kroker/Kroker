"""One guard for every operation (027 T408; FR-ID-030..035).

The operation's rule comes from the committed contract metadata: the permission, whether people
alone may call it, and whether an automation is refused. Roles are read from the store at each
call, so a change holds from the next request (FR-ID-015).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from django.conf import settings

from kroker_api._emit import operation_rule

from ..apps.identity.permissions import OWNER, PSEUDO_PERMISSIONS, ROLE_PERMISSIONS, allows
from ..db.scoping import memberships_of
from .problems import ApiProblem

COMPANY_WIDE = ""  # the project of the company Owner's row (services.py)
# what the company Owner reads of the whole company, project row or none: the audit log
# (FR-ID-072), and the company, its people and its projects (FR-ID-010, FR-ID-016)
_OWNER_READS_ALL = frozenset({"audit.read", "project.read"})


@dataclass(frozen=True)
class Principal:
    """Who acts: a person, Kroker itself, or an agent session. ``automation`` marks a call made by
    an automation running as that principal."""

    kind: Literal["person", "kroker", "agent_session"]
    id: str
    automation: bool = False
    # set when a personal access token answers for the person (T410); the token's project scope
    # is applied where memberships are read (db/scoping.py)
    token: bool = False
    decision_scope: bool = False

    @property
    def channel(self) -> str:
        """The surface an audit row names for this principal's writes (FR-ID-070)."""
        return "token" if self.token else "browser"


def _memberships(person: str) -> list[tuple[str, str]]:
    return memberships_of(settings.COMPANY_ID, person)


def projects_of(person_id: str) -> frozenset[str]:
    """The projects `person_id` belongs to; the company-wide row is not one of them."""
    return frozenset(p for p, _ in _memberships(person_id) if p != COMPANY_WIDE)


def authorize(
    principal: Principal | None,
    operation_id: str,
    *,
    project: str | None = None,
    plane: str = "control-plane",
    own: bool = False,
    target_is_owner: bool = True,
    protected: bool = True,
) -> None:
    """Refuse the call, or return. An operation the contract lacks is a KeyError: never allowed."""
    operation, codes = operation_rule(plane, operation_id)
    permission = operation["x-kroker-permission"]
    if permission == "public":
        return
    if principal is None:
        raise ApiProblem(401, "unauthenticated", "Sign in first.")
    person_only = operation.get("x-kroker-principal") == "person"
    # an agent acts through the agent gateway's role table alone (FR-ID-032)
    if principal.kind == "agent_session" or (person_only and principal.kind != "person"):
        raise ApiProblem(403, "not_a_person", "Only a person may do this.")
    if principal.automation and "automation_context" in codes:
        raise ApiProblem(403, "automation_context", "An automation may not do this.")
    refused = ApiProblem(403, "scope_missing", "Your role does not allow this.")
    if permission == "decision.answer" and principal.token and not principal.decision_scope:
        raise ApiProblem(403, "scope_missing", "This token may not answer decisions.")
    if permission == "self":
        if principal.kind == "person":
            return
        raise refused
    # the data plane's and a webhook's own authentication: no session ever holds them
    if permission in PSEUDO_PERMISSIONS:
        raise refused
    held = _memberships(principal.id) if principal.kind == "person" else []
    company_owner = (COMPANY_WIDE, OWNER) in held
    roles = [
        role
        for where, role in held
        if where != COMPANY_WIDE and (project is None or where == project)
    ]
    if project == COMPANY_WIDE:
        raise refused
    # a company cell is the company-wide Owner's: it is held through the owner role
    company_cell = ROLE_PERMISSIONS.get(permission, {}).get(OWNER) == "company_owner"
    if company_owner and (company_cell or permission in _OWNER_READS_ALL):
        roles.append(OWNER)
    if not allows(
        permission,
        roles,
        company_owner=company_owner,
        own=own,
        target_is_owner=target_is_owner,
        protected=protected,
    ):
        raise refused
