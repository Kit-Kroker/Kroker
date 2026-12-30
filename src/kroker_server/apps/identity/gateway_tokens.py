"""The browser's ten-minute token for the data plane (027 T411; R-19, FR-PLT-004).

It says who the person is, their role in each project it names and what they may do in each Brain
space. The data-plane gateway verifies it against the published keys and asks nothing else.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import jwt
from django.conf import settings
from django.utils import timezone

from ...db.scoping import Scope, memberships_of
from ...http.guard import COMPANY_WIDE, Principal, authorize
from ...http.problems import ApiProblem
from ..agent_access.models import BrainSpaceSetting
from ..ingest.keys import keys
from .models import Person
from .permissions import OWNER, ROLE_PERMISSIONS
from .principals import shown

ISSUER = "kroker"
AUDIENCE = "kroker-gateway"
LIFETIME = 600  # seconds
_BRAIN = ("brain.write", "brain.revert", "brain.quarantine")


def _grants(role: str, protected: bool, stated: Any) -> list[str]:
    """What the space's setting gives `role`, never past what the permission table gives it."""
    given = stated.get(role) if isinstance(stated, dict) else None
    if not isinstance(given, list):
        return []
    held = []
    for name in _BRAIN:
        cell = ROLE_PERMISSIONS[name].get(role)
        if name in given and (cell == "allow" or (cell == "unprotected" and not protected)):
            held.append(name)
    return held


def mint(principal: Principal, project_ids: list[str] | None) -> dict[str, Any]:
    """The token for `project_ids`, or for every project the person is a member of."""
    authorize(principal, "identity_mintGatewayToken")
    held = dict(memberships_of(settings.COMPANY_ID, principal.id))
    company_owner = held.pop(COMPANY_WIDE, None) == OWNER
    wanted = list(dict.fromkeys(project_ids)) if project_ids is not None else sorted(held)
    if any(project not in held for project in wanted):
        raise ApiProblem(403, "scope_missing", "You are not a member of a project named here.")

    spaces = []
    rows = BrainSpaceSetting.objects.scoped(Scope(settings.COMPANY_ID, frozenset(wanted)))
    for space in rows.order_by("id"):
        grants = _grants(held[space.project], space.protected, space.role_permissions)
        if grants:
            spaces.append({"space_id": space.id, "grants": grants})

    person = Person.objects.scoped(Scope(settings.COMPANY_ID, frozenset())).get(id=principal.id)
    claims = {
        "principal": shown(person.id, "person", {person.id: person.display_name}),
        "projects": [{"project_id": project, "role": held[project]} for project in wanted],
        "brain_space_grants": spaces,
    }
    issued = int(timezone.now().timestamp())
    key = keys()[0]
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": person.id,
            "iat": issued,
            "exp": issued + LIFETIME,
            "company_owner": company_owner,
            **claims,
        },
        key.private,
        algorithm=key.algorithm,
        headers={"kid": key.kid},
    )
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": LIFETIME,
        "expires_at": datetime.fromtimestamp(issued + LIFETIME, UTC),
        "claims": claims,
    }
