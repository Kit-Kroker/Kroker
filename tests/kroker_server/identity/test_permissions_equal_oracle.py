"""027 T408: the permission table equals the oracle, and `allows` reads it cell by cell (FR-ID-031).

No database. `kroker_server.apps.identity.permissions` is the runtime table; `api/permissions.yaml`
is the oracle, which only tests read. The reading of each cell is the contract's, stated here and
not taken from the implementation:

- `allow` is yes; `deny` is no;
- `own` and `self` are yes only when `own`;
- `not_owner` is yes only when not `target_is_owner`;
- `unprotected` is yes only when not `protected`;
- `company_owner` is yes only when `company_owner`;
- a company Owner always has `member.manage`, whatever the flags and roles;
- an unknown permission or role is no, and never an exception.

Rows: p01..p04 the roles, the table cell by cell, the pseudo-permissions; p05 `allows` against every
cell, role and combination of the four flags; p06 several roles (any one cell that allows holds);
p07 the refusing defaults, with `company_owner` required; p08 unknown names; p09 the company Owner's
`member.manage`; p10 the runtime module does not read the oracle.

Every row is RED until `permissions.py` exists.
"""

from __future__ import annotations

import importlib
import inspect
import itertools
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
ORACLE = yaml.safe_load((REPO / "api" / "permissions.yaml").read_text(encoding="utf-8"))
ROLE_IDS = [role["id"] for role in ORACLE["roles"]]
PERMISSIONS = sorted(ORACLE["permissions"])
PSEUDO = sorted(ORACLE["pseudo_permissions"])
# (company_owner, own, target_is_owner, protected): every combination of the four flags
FLAGS = list(itertools.product([False, True], repeat=4))
ROLE_PAIRS = list(itertools.combinations(ROLE_IDS, 2))


def _module():
    return importlib.import_module("kroker_server.apps.identity.permissions")


def _cell_grants(
    cell: str, *, company_owner: bool, own: bool, target_is_owner: bool, protected: bool
) -> bool:
    return {
        "allow": True,
        "deny": False,
        "own": own,
        "self": own,
        "not_owner": not target_is_owner,
        "unprotected": not protected,
        "company_owner": company_owner,
    }[cell]


def _granted(
    permission: str,
    roles,
    *,
    company_owner: bool,
    own: bool,
    target_is_owner: bool,
    protected: bool,
) -> bool:
    """What the oracle grants: the member.manage rule for a company Owner, else any role's cell."""
    if company_owner and permission == "member.manage":
        return True
    cells = ORACLE["permissions"][permission]["roles"]
    return any(
        _cell_grants(
            cells[role],
            company_owner=company_owner,
            own=own,
            target_is_owner=target_is_owner,
            protected=protected,
        )
        for role in roles
        if role in cells
    )


# --- the table ----------------------------------------------------------------------------------


def test_p01_the_roles_are_the_seven_oracle_roles():
    assert sorted(_module().ROLES) == sorted(ROLE_IDS)
    assert len(ROLE_IDS) == 7


def test_p02_the_table_has_the_oracle_permissions_and_no_others():
    table = _module().ROLE_PERMISSIONS
    assert len(PERMISSIONS) == 37
    missing = sorted(set(PERMISSIONS) - set(table))
    extra = sorted(set(table) - set(PERMISSIONS))
    assert not missing and not extra, f"missing {missing}, extra {extra}"


@pytest.mark.parametrize("permission", PERMISSIONS)
def test_p03_each_permission_has_the_oracle_cell_for_each_role(permission):
    row = _module().ROLE_PERMISSIONS[permission]
    want = ORACLE["permissions"][permission]["roles"]
    assert dict(row) == dict(want), f"{permission}: {dict(row)} != {dict(want)}"


def test_p04_the_pseudo_permissions_are_the_four_oracle_names():
    module = _module()
    assert len(PSEUDO) == 4
    assert sorted(module.PSEUDO_PERMISSIONS) == PSEUDO


# --- allows, against every cell -----------------------------------------------------------------


@pytest.mark.parametrize("permission", PERMISSIONS)
def test_p05_allows_matches_every_cell_under_every_flag_combination(permission):
    allows = _module().allows
    mismatches = []
    for role in ROLE_IDS:
        for company_owner, own, target_is_owner, protected in FLAGS:
            flags = {
                "company_owner": company_owner,
                "own": own,
                "target_is_owner": target_is_owner,
                "protected": protected,
            }
            got = allows(permission, [role], **flags)
            want = _granted(permission, [role], **flags)
            if got is not want:
                mismatches.append(f"{role} {flags}: got {got!r}, want {want}")
    assert not mismatches, f"{permission}: {len(mismatches)} cells differ, first {mismatches[:4]}"


@pytest.mark.parametrize("permission", PERMISSIONS)
def test_p06_several_roles_hold_the_permission_when_any_one_cell_allows(permission):
    allows = _module().allows
    mismatches = []
    for pair in ROLE_PAIRS:
        for company_owner, own, target_is_owner, protected in FLAGS:
            flags = {
                "company_owner": company_owner,
                "own": own,
                "target_is_owner": target_is_owner,
                "protected": protected,
            }
            got = allows(permission, list(pair), **flags)
            want = _granted(permission, pair, **flags)
            if got is not want:
                mismatches.append(f"{pair} {flags}: got {got!r}, want {want}")
    assert not mismatches, f"{permission}: {len(mismatches)} pairs differ, first {mismatches[:4]}"


def test_p07_the_conditions_default_to_the_refusing_value():
    module = _module()
    signature = inspect.signature(module.allows)
    assert signature.parameters["company_owner"].default is inspect.Parameter.empty, (
        "company_owner is required: a caller never gets it by omission"
    )
    for name in ("own", "target_is_owner", "protected"):
        assert name in signature.parameters, f"allows has no {name} parameter"
    assert signature.parameters["own"].default is False
    assert signature.parameters["target_is_owner"].default is True
    assert signature.parameters["protected"].default is True
    # with only the required argument, a permission holds exactly when its cell is `allow`
    mismatches = []
    for permission in PERMISSIONS:
        for role, cell in ORACLE["permissions"][permission]["roles"].items():
            got = module.allows(permission, [role], company_owner=False)
            if got is not (cell == "allow"):
                mismatches.append(f"{permission}/{role} ({cell}): {got!r}")
    assert not mismatches, mismatches[:6]


def test_p08_an_unknown_permission_or_role_is_refused_and_never_raises():
    allows = _module().allows
    assert allows("no.such.permission", ["owner"], company_owner=True) is False
    assert allows("project.read", ["ghost"], company_owner=False) is False
    assert allows("project.read", [], company_owner=False) is False
    assert allows("no.such.permission", [], company_owner=True) is False


@pytest.mark.parametrize("flags", FLAGS, ids=[str(flag) for flag in FLAGS])
def test_p09_a_company_owner_always_has_member_manage(flags):
    company_owner, own, target_is_owner, protected = flags
    allows = _module().allows
    options = {"own": own, "target_is_owner": target_is_owner, "protected": protected}
    assert allows("member.manage", [], company_owner=True, **options) is True
    assert allows("member.manage", ["viewer"], company_owner=True, **options) is True
    # and the exception is member.manage's alone: a company Owner gets no other project permission
    assert allows("project.read", [], company_owner=True, **options) is False


def test_p10_the_runtime_module_does_not_read_the_oracle_file():
    source = Path(inspect.getfile(_module())).read_text(encoding="utf-8")
    assert "permissions.yaml" not in source
    assert "import yaml" not in source and "from yaml" not in source
