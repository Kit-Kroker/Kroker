"""The role to permission matrix (FR-ID-031), held equal to the contract's permission oracle by
tests/kroker_server/identity/test_permissions_equal_oracle.py. The contract names the permission an
operation needs; who has it is said here."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from types import MappingProxyType

ROLES: tuple[str, ...] = (
    "owner",
    "tech_lead",
    "product_owner",
    "developer",
    "designer",
    "qa",
    "viewer",
)
PSEUDO_PERMISSIONS: frozenset[str] = frozenset(
    {"self", "public", "dataplane.ingest", "webhook.signature"}
)

# one letter a role, in ROLES order, so that the matrix reads as the spec's table does
_A, _D, _O, _S = "allow", "deny", "own", "self"
_N, _U, _C = "not_owner", "unprotected", "company_owner"

_MATRIX: dict[str, tuple[str, ...]] = {
    "project.read": (_A, _A, _A, _A, _A, _A, _A),
    "company.update": (_C, _D, _D, _D, _D, _D, _D),
    "project.create": (_C, _D, _D, _D, _D, _D, _D),
    "project.update": (_A, _A, _D, _D, _D, _D, _D),
    "member.manage": (_A, _N, _D, _D, _D, _D, _D),
    "deciders.update": (_A, _A, _D, _D, _D, _D, _D),
    "audit.read": (_A, _O, _D, _D, _D, _D, _D),
    "work.start": (_A, _A, _A, _A, _A, _A, _D),
    "work.steer": (_A, _A, _D, _A, _D, _A, _D),
    "work.cancel": (_A, _A, _O, _O, _O, _O, _D),
    "work.pull": (_A, _A, _D, _A, _D, _D, _D),
    "decision.answer": (_A, _A, _A, _A, _A, _A, _D),
    "chat.post": (_A, _A, _A, _A, _A, _A, _D),
    "chat.manage": (_A, _A, _A, _A, _A, _A, _D),
    "pipeline.edit": (_A, _A, _D, _A, _D, _D, _D),
    "pipeline.measure": (_A, _A, _D, _A, _D, _D, _D),
    "pipeline.publish": (_A, _A, _D, _D, _D, _D, _D),
    "agent.edit": (_A, _A, _D, _A, _D, _D, _D),
    "agent.measure": (_A, _A, _D, _A, _D, _D, _D),
    "agent.publish": (_A, _A, _D, _D, _D, _D, _D),
    "proposal.measure": (_A, _A, _A, _A, _D, _A, _D),
    "proposal.apply": (_A, _A, _D, _D, _D, _D, _D),
    "harness.install": (_C, _D, _D, _D, _D, _D, _D),
    "automation.edit": (_A, _A, _D, _D, _D, _D, _D),
    "automation.golive": (_A, _A, _D, _D, _D, _D, _D),
    "automation.run": (_A, _A, _D, _A, _D, _A, _D),
    "connection.manage": (_C, _D, _D, _D, _D, _D, _D),
    "connection.bind": (_A, _A, _D, _D, _D, _D, _D),
    "access.edit": (_A, _A, _D, _D, _D, _D, _D),
    "budget.edit": (_A, _D, _D, _D, _D, _D, _D),
    "agentsession.create": (_A, _A, _S, _S, _S, _S, _D),
    "agentsession.revoke": (_A, _A, _O, _O, _O, _O, _D),
    "brain.write": (_A, _A, _A, _A, _A, _A, _D),
    "brain.revert": (_A, _U, _U, _U, _U, _U, _D),
    "brain.quarantine": (_A, _A, _D, _D, _D, _D, _D),
    "lab.rules.edit": (_A, _D, _D, _D, _D, _D, _D),
    "license.manage": (_C, _D, _D, _D, _D, _D, _D),
}

ROLE_PERMISSIONS: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        permission: MappingProxyType(dict(zip(ROLES, cells, strict=True)))
        for permission, cells in _MATRIX.items()
    }
)

OWNER = "owner"
# whatever a project's table says, a company Owner may manage members: a project with no Owner
# must be recoverable (spec-identity.md, edge cases)
_COMPANY_OWNER_ALWAYS = frozenset({"member.manage"})


def allows(
    permission: str,
    roles: Collection[str],
    *,
    company_owner: bool,
    own: bool = False,
    target_is_owner: bool = True,
    protected: bool = True,
) -> bool:
    """Whether a caller with `roles` in the project has `permission`. Every condition a cell asks
    for defaults to the refusing answer; an unknown permission or role grants nothing."""
    cells = ROLE_PERMISSIONS.get(permission)
    if cells is None:
        return False
    if company_owner and permission in _COMPANY_OWNER_ALWAYS:
        return True
    held = {
        _A: True,
        _O: own,
        _S: own,
        _N: not target_is_owner,
        _U: not protected,
    }
    for role in roles:
        cell = cells.get(role)
        if cell == _C:
            if company_owner:
                return True
        elif held.get(cell or "", False):
            return True
    return False
