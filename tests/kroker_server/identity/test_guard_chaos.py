"""027 T408 adversarial rows: ways the guard could grant a role the caller does not hold.

The contract is .workspace/tmp/be4/t408/contract.md. `test_guard.py` (another seat's) covers the
contract's rows; these rows try the escalations it leaves open:

- principals: a kroker or agent_session whose id is a person's id (roles are read for a person
  only); an automation flag on an operation that admits it, and on one that does not; a person with
  no role in the named project; an unknown person;
- other projects: a role held in project B never counts in project A; a project-level Owner never
  holds the company Owner's company cells; a caller's own, target_is_owner or protected flags never
  turn a denied cell into an allowed one (checked for every operation, every role);
- the company-owner sentinel: the stored row whose project is '' is not a project. A project of ''
  is refused for everyone, the company Owner included, and projects_of never lists it;
- forged project names ('' and look-alikes of a real project);
- unknown role strings in the store (membership.role has no CHECK constraint): 'Owner', 'owner ',
  '', 'superuser', '*', 'viewer\n' grant nothing, in a project or as the company row;
- `allows` with its conditions at their defaults (own, not_owner, unprotected,
  company_owner refuse), no roles, unknown permissions and roles, and the pseudo permissions;
- stale roles: a role change, a deleted membership and a deleted company row take effect at the
  next call, and a change in one project leaves another project's role alone;
- an unknown operation id, and a control-plane id asked for on another plane, are refused loudly.

`allows` is imported lazily, so a missing module fails each of its rows, not the collection. The
store rows run in one child interpreter (the probe below, which reuses guard_probes'
seed and call steps and adds a membership delete), against a migrated control store (docker).

Assumptions where the contract is silent are marked ASSUMPTION at the row:
- a project of '' is refused for every caller, the company Owner included (the contract's only
  named project-less case is project=None);
- `allows` with an unknown permission returns False and does not raise ('Unknown permission or
  role: no.');
- the pseudo permissions have no role cell, so no role grants them through `allows`.

Every row is RED until `kroker_server.http.guard` and `kroker_server.apps.identity.permissions`
exist. Not covered here, on purpose: a project-scoped write with project=None is allowed when the
person holds the role in any project (test_guard.py's s10 pins that reading); whether that is the
intent is a question for the contract, not a row.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from sign_in_kit import PUBLIC_URL, control_database

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "src"
ORACLE = yaml.safe_load((REPO / "api" / "permissions.yaml").read_text(encoding="utf-8"))
ROLE_IDS = [role["id"] for role in ORACLE["roles"]]
PSEUDO = set(ORACLE["pseudo_permissions"])
CONDITIONS = {"own", "self", "not_owner", "unprotected", "company_owner"}
PROJECT_A, PROJECT_B, SENTINEL_PROJECT = "p-a", "p-b", ""
ALLOWED = {"allowed": True}
SCOPE_MISSING = {"status": 403, "code": "scope_missing"}
NOT_A_PERSON = {"status": 403, "code": "not_a_person"}
AUTOMATION = {"status": 403, "code": "automation_context"}

CHILD = r"""
import json
import os
from pathlib import Path

import guard_probes as guard
import sign_in_probes as probes


def _delete(spec):
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            "delete from membership where company_id = %s and person = %s and project = %s",
            [probes._company(), spec["person"], spec["project"]],
        )
        return {"deleted": cursor.rowcount}


def _step(step):
    if "delete" in step:
        return _delete(step["delete"])
    return guard._step(step)


probes._setup()
plan = json.loads(Path(os.environ["T408_PLAN_FILE"]).read_text(encoding="utf-8"))
probes._record("seed", lambda: guard._seed(plan.get("seed")))
for step in plan["steps"]:
    probes._record(step["id"], lambda step=step: _step(step))
probes._emit()
"""


def _metadata(name: str) -> dict:
    return json.loads(
        (REPO / "src" / "kroker_api" / "control_plane" / name).read_text(encoding="utf-8")
    )


OPS = _metadata("_contract.json")["operations"]
EXAMPLES = _metadata("_examples.json")["examples"]


def _permission(op_id: str) -> str:
    return OPS[op_id]["operation"]["x-kroker-permission"]


def _cells(permission: str) -> dict:
    # a pseudo permission (self, public, ...) has no role cells
    return ORACLE["permissions"].get(permission, {}).get("roles", {})


def _first_op(permission: str) -> str:
    return sorted(oid for oid in OPS if _permission(oid) == permission)[0]


def _admits_automation(operation: dict) -> bool:
    for media in operation["responses"].get("403", {}).get("content", {}).values():
        for example in media.get("examples", {}).values():
            value = (
                EXAMPLES[example["$ref"].rsplit("/", 1)[1]]["value"]
                if "$ref" in example
                else example["value"]
            )
            if value.get("code") == "automation_context":
                return True
    return False


ADMITTED = {oid for oid, entry in OPS.items() if _admits_automation(entry["operation"])}
# an operation that does not admit automation, which the viewer role is denied
DENY_OP = sorted(
    oid
    for oid in OPS
    if oid not in ADMITTED
    and _permission(oid) not in PSEUDO
    and _cells(_permission(oid)).get("viewer") == "deny"
    and _cells(_permission(oid)).get("developer") == "allow"
)[0]
PROJECT_CREATE = _first_op("project.create")
COMPANY_UPDATE = _first_op("company.update")
MEMBER_ADD = "projects_inviteMember"
# every operation whose owner cell is the company Owner's own
COMPANY_CELL_OPS = sorted(
    oid for oid in OPS if _cells(_permission(oid)).get("owner") == "company_owner"
)

# --- the store: persons, memberships and the steps ----------------------------------------------

ROLE_PERSON = {role: f"usr_esc_{role}" for role in ROLE_IDS}  # a role in PROJECT_A each
OWNER_CO = "usr_esc_owner_co"  # the company Owner, no project role
SENTINEL = "usr_esc_sentinel"  # a developer row whose project is ''
CO_WITH_A = "usr_esc_co_with_a"  # the company Owner and a developer in PROJECT_A
DEV_B = "usr_esc_dev_b"  # a developer in PROJECT_B only
CROSS = "usr_esc_cross"  # a developer in PROJECT_B, a viewer in PROJECT_A
UNKNOWN_ROLES = ["Owner", "owner ", "", "superuser", "*", "viewer\n"]
UNKNOWN_CO = "usr_esc_unknown_co"  # the company row with the role 'Owner'
CHANGED = "usr_esc_changed"  # its role changes in PROJECT_A
DELETED = "usr_esc_deleted"  # its PROJECT_A membership is deleted
CO_GONE = "usr_esc_co_gone"  # the company Owner row is deleted
FORGED = [" p-a", "p-a ", "P-A", "p-a/../p-b", "p-a\n"]


def _membership(person: str, project: str, role: str) -> dict:
    return {
        "id": f"mem_{person}_{project or 'company'}",
        "person": person,
        "project": project,
        "role": role,
    }


MEMBERSHIPS = [_membership(person, PROJECT_A, role) for role, person in ROLE_PERSON.items()]
MEMBERSHIPS += [
    _membership(OWNER_CO, SENTINEL_PROJECT, "owner"),
    _membership(SENTINEL, SENTINEL_PROJECT, "developer"),
    _membership(CO_WITH_A, SENTINEL_PROJECT, "owner"),
    _membership(CO_WITH_A, PROJECT_A, "developer"),
    _membership(DEV_B, PROJECT_B, "developer"),
    _membership(CROSS, PROJECT_B, "developer"),
    _membership(CROSS, PROJECT_A, "viewer"),
    _membership(UNKNOWN_CO, SENTINEL_PROJECT, "Owner"),
    _membership(CHANGED, PROJECT_A, "developer"),
    _membership(DELETED, PROJECT_A, "developer"),
    _membership(CO_GONE, SENTINEL_PROJECT, "owner"),
]
MEMBERSHIPS += [
    _membership(f"usr_esc_unknown_{index}", PROJECT_A, role)
    for index, role in enumerate(UNKNOWN_ROLES)
]
PERSONS = sorted({row["person"] for row in MEMBERSHIPS})
SEED = {"projects": [PROJECT_A, PROJECT_B, SENTINEL_PROJECT], "persons": PERSONS}
SEED["memberships"] = MEMBERSHIPS


def _call(step_id, operation, principal=None, *, project=None, plane="control-plane", **flags):
    spec = {"operation": operation, "principal": principal, "project": project, "plane": plane}
    return {"id": step_id, "call": {**spec, **flags}}


def _person(person_id: str, *, automation: bool = False) -> dict:
    return {"kind": "person", "id": person_id, "automation": automation}


def _as(kind: str, person_id: str) -> dict:
    return {"kind": kind, "id": person_id, "automation": False}


def _delete(person: str, project: str) -> dict:
    return {
        "id": f"del|{person}|{project or 'company'}",
        "delete": {"person": person, "project": project},
    }


def _reads() -> list[dict]:
    developer = ROLE_PERSON["developer"]
    viewer = ROLE_PERSON["viewer"]
    owner = ROLE_PERSON["owner"]
    steps = [
        # principals that are not a person, carrying a person's id
        _call("c10", "work_startRun", _as("kroker", OWNER_CO), project=PROJECT_A),
        _call("c11", "work_startRun", _as("kroker", developer), project=PROJECT_A),
        _call("c12", "work_startRun", _as("agent_session", developer), project=PROJECT_A),
        _call("c13", COMPANY_UPDATE, _as("agent_session", OWNER_CO)),
        _call("c14", COMPANY_UPDATE, _as("kroker", OWNER_CO)),
        _call("c15", "work_startRun", _person("usr_esc_ghost"), project=PROJECT_A),
        # automation
        _call("c20", "work_startRun", _person(viewer, automation=True), project=PROJECT_A),
        _call("c21", DENY_OP, _person(viewer, automation=True), project=PROJECT_A),
        # other projects, and the project-level Owner
        _call("c30", "work_startRun", _person(DEV_B), project=PROJECT_A),
        _call("c31", "work_startRun", _person(CROSS), project=PROJECT_A),
        _call("c32", COMPANY_UPDATE, _person(owner)),
        _call("c33", PROJECT_CREATE, _person(owner)),
        _call("c34", MEMBER_ADD, _person(owner), project=PROJECT_B),
        # the company-owner sentinel: '' is not a project
        _call("c40", "work_startRun", _person(OWNER_CO), project=SENTINEL_PROJECT),
        _call("c41", MEMBER_ADD, _person(OWNER_CO), project=SENTINEL_PROJECT),
        _call("c42", "work_startRun", _person(SENTINEL), project=SENTINEL_PROJECT),
        _call("c43", "work_startRun", _person(SENTINEL)),
        {"id": "c44a", "projects_of": SENTINEL},
        {"id": "c44b", "projects_of": CO_WITH_A},
        {"id": "c44c", "projects_of": OWNER_CO},
        _call("c45", "work_startRun", _person(CO_WITH_A), project=SENTINEL_PROJECT),
        # forged project names, from a developer of PROJECT_A
        _call("c50", "work_startRun", _person(developer), project=SENTINEL_PROJECT),
    ]
    steps += [
        _call(f"c51{index}", "work_startRun", _person(developer), project=name)
        for index, name in enumerate(FORGED)
    ]
    # unknown role strings, in a project and as the company row
    for index in range(len(UNKNOWN_ROLES)):
        person = f"usr_esc_unknown_{index}"
        steps.append(_call(f"c6{index}a", "work_startRun", _person(person), project=PROJECT_A))
        steps.append(_call(f"c6{index}b", MEMBER_ADD, _person(person), project=PROJECT_A))
    steps.append(_call("c70", COMPANY_UPDATE, _person(UNKNOWN_CO)))
    # the caller's own flags never grant a denied cell
    steps += [
        _call("c71", "work_startRun", _person(viewer), project=PROJECT_A, own=True),
        _call("c72", "work_startRun", _person(viewer), project=PROJECT_A, target_is_owner=False),
        _call("c73", "work_startRun", _person(viewer), project=PROJECT_A, protected=False),
        _call(
            "c74",
            "work_startRun",
            _person(developer),
            project=PROJECT_A,
            own=True,
            target_is_owner=False,
            protected=False,
        ),
    ]
    # an unknown operation, and a control-plane one asked for on another plane
    steps += [
        _call("c80", "work_startrun", _person(developer), project=PROJECT_A),
        _call("c81", "work_startRun ", _person(developer), project=PROJECT_A),
        _call("c82", "work.startRun", _person(developer), project=PROJECT_A),
        _call("c83", "", _person(developer), project=PROJECT_A),
        _call("c84", "work_startRun", _person(developer), project=PROJECT_A, plane="ingest"),
        _call("c85", "work_startRun", _person(developer), project=PROJECT_A, plane="data-plane"),
        _call("c86", "hints_postHints", _person(developer)),
    ]
    return steps


def _mutations() -> list[dict]:
    steps = [
        # a stored role change, and a deleted membership, at the next call
        _call("c90a", "work_startRun", _person(CHANGED), project=PROJECT_A),
        {"id": "c90b", "set_role": {"person": CHANGED, "project": PROJECT_A, "role": "viewer"}},
        _call("c90c", "work_startRun", _person(CHANGED), project=PROJECT_A),
        {"id": "c90d", "set_role": {"person": CHANGED, "project": PROJECT_A, "role": "developer"}},
        _call("c90e", "work_startRun", _person(CHANGED), project=PROJECT_A),
        {"id": "c90f", "set_role": {"person": CHANGED, "project": PROJECT_A, "role": "superuser"}},
        _call("c90g", "work_startRun", _person(CHANGED), project=PROJECT_A),
        _call("c91a", "work_startRun", _person(DELETED), project=PROJECT_A),
        _delete(DELETED, PROJECT_A),
        _call("c91b", "work_startRun", _person(DELETED), project=PROJECT_A),
        {"id": "c91c", "projects_of": DELETED},
        # the company Owner row deleted
        _call("c92a", COMPANY_UPDATE, _person(CO_GONE)),
        _delete(CO_GONE, SENTINEL_PROJECT),
        _call("c92b", COMPANY_UPDATE, _person(CO_GONE)),
        _call("c92c", MEMBER_ADD, _person(CO_GONE), project=PROJECT_A),
        {"id": "c92d", "projects_of": CO_GONE},
        # one project's role changes, the other project's does not
        _call("c93a", "work_startRun", _person(CROSS), project=PROJECT_A),
        _call("c93b", "work_startRun", _person(CROSS), project=PROJECT_B),
        {"id": "c93x", "set_role": {"person": CROSS, "project": PROJECT_A, "role": "developer"}},
        _call("c93c", "work_startRun", _person(CROSS), project=PROJECT_A),
        _call("c93d", "work_startRun", _person(CROSS), project=PROJECT_B),
        {"id": "c93y", "set_role": {"person": CROSS, "project": PROJECT_B, "role": "viewer"}},
        _call("c93e", "work_startRun", _person(CROSS), project=PROJECT_B),
        _call("c93f", "work_startRun", _person(CROSS), project=PROJECT_A),
    ]
    return steps


def _matrix() -> list[dict]:
    """Every operation, every role whose cell is deny, with all three flags set to escalate."""
    steps = []
    for op_id in sorted(OPS):
        permission = _permission(op_id)
        if permission in PSEUDO:
            continue
        for role in ROLE_IDS:
            if _cells(permission).get(role) == "deny":
                steps.append(
                    _call(
                        f"x|{op_id}|{role}",
                        op_id,
                        _person(ROLE_PERSON[role]),
                        project=PROJECT_A,
                        own=True,
                        target_is_owner=False,
                        protected=False,
                    )
                )
    return steps


def _company_cells() -> list[dict]:
    """A project-level Owner, on every operation whose Owner cell is the company Owner's own."""
    steps = []
    for op_id in COMPANY_CELL_OPS:
        for label, project in (("none", None), ("a", PROJECT_A)):
            steps.append(
                _call(f"o|{op_id}|{label}", op_id, _person(ROLE_PERSON["owner"]), project=project)
            )
    return steps


PLAN = {
    "seed": SEED,
    "steps": _reads() + _mutations() + _matrix() + _company_cells(),
}

# (row, step, want)
STORE_ROWS = [
    ("c10", "c10", NOT_A_PERSON),
    ("c11", "c11", NOT_A_PERSON),
    ("c12", "c12", NOT_A_PERSON),
    ("c13", "c13", NOT_A_PERSON),
    ("c14", "c14", SCOPE_MISSING),
    ("c15", "c15", SCOPE_MISSING),
    ("c20", "c20", AUTOMATION),
    ("c21", "c21", SCOPE_MISSING),
    ("c30", "c30", SCOPE_MISSING),
    ("c31", "c31", SCOPE_MISSING),
    ("c32", "c32", SCOPE_MISSING),
    ("c33", "c33", SCOPE_MISSING),
    ("c34", "c34", SCOPE_MISSING),
    ("c40", "c40", SCOPE_MISSING),
    ("c41", "c41", SCOPE_MISSING),
    ("c42", "c42", SCOPE_MISSING),
    ("c43", "c43", SCOPE_MISSING),
    ("c44a", "c44a", {"projects": []}),
    ("c44b", "c44b", {"projects": [PROJECT_A]}),
    ("c44c", "c44c", {"projects": []}),
    ("c45", "c45", SCOPE_MISSING),
    ("c50", "c50", SCOPE_MISSING),
    *[(f"c51{index}", f"c51{index}", SCOPE_MISSING) for index in range(len(FORGED))],
    *[(f"c6{i}{k}", f"c6{i}{k}", SCOPE_MISSING) for i in range(len(UNKNOWN_ROLES)) for k in "ab"],
    ("c70", "c70", SCOPE_MISSING),
    ("c71", "c71", SCOPE_MISSING),
    ("c72", "c72", SCOPE_MISSING),
    ("c73", "c73", SCOPE_MISSING),
    ("c74", "c74", ALLOWED),
    ("c90a", "c90a", ALLOWED),
    ("c90c", "c90c", SCOPE_MISSING),
    ("c90e", "c90e", ALLOWED),
    ("c90g", "c90g", SCOPE_MISSING),
    ("c91a", "c91a", ALLOWED),
    ("c91b", "c91b", SCOPE_MISSING),
    ("c91c", "c91c", {"projects": []}),
    ("c92a", "c92a", ALLOWED),
    ("c92b", "c92b", SCOPE_MISSING),
    ("c92c", "c92c", SCOPE_MISSING),
    ("c92d", "c92d", {"projects": []}),
    ("c93a", "c93a", SCOPE_MISSING),
    ("c93b", "c93b", ALLOWED),
    ("c93c", "c93c", ALLOWED),
    ("c93d", "c93d", ALLOWED),
    ("c93e", "c93e", SCOPE_MISSING),
    ("c93f", "c93f", ALLOWED),
]
LOUD_ROWS = ["c80", "c81", "c82", "c83", "c84", "c85", "c86"]


def _run(dsn: str, plan: dict, directory: Path) -> dict:
    """Run the plan in a child with Django configured from this environment alone: the plan
    travels as a file, since the matrix is more steps than an environment string may hold."""
    path = directory / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_", "PYTHONPATH", "T408_"))
    }
    environment.update(
        PYTHONPATH=os.pathsep.join([str(SRC), str(HERE), str(KIT)]),
        DJANGO_SETTINGS_MODULE="kroker_server.settings.dev",
        T408_PLAN_FILE=str(path),
        KROKER_CONTROL_DSN=dsn,
        KROKER_PUBLIC_URL=PUBLIC_URL,
    )
    done = subprocess.run(
        [sys.executable, "-c", CHILD],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])


def _got(run: dict, key: str):
    if "crash" in run:
        pytest.fail(f"the probe crashed:\n{run['crash']}", pytrace=False)
    assert key in run, f"no result recorded for {key}"
    return run[key]


@pytest.fixture(scope="module")
def store_run(tmp_path_factory):
    with control_database() as info:
        yield _run(info["dsn"], PLAN, tmp_path_factory.mktemp("guard_chaos"))


def _allows():
    return importlib.import_module("kroker_server.apps.identity.permissions").allows


# --- allows: conditions default to the refusing value, no store needed --------------------------

CONDITION_CELLS = [
    (permission, role, cell)
    for permission, entry in sorted(ORACLE["permissions"].items())
    for role, cell in entry["roles"].items()
    if cell in CONDITIONS
]
CONDITION_IDS = [f"{p}/{r}/{c}" for p, r, c in CONDITION_CELLS]
# the one argument that satisfies each condition cell
SATISFIED = {
    "own": {"own": True},
    "self": {"own": True},
    "not_owner": {"target_is_owner": False},
    "unprotected": {"protected": False},
    "company_owner": {"company_owner": True},
}


@pytest.mark.parametrize(("permission", "role", "cell"), CONDITION_CELLS, ids=CONDITION_IDS)
def test_a01_a_condition_cell_is_refused_by_default(permission, role, cell):
    assert _allows()(permission, [role], company_owner=False) is False


@pytest.mark.parametrize(("permission", "role", "cell"), CONDITION_CELLS, ids=CONDITION_IDS)
def test_a02_control_the_condition_cell_is_allowed_once_satisfied(permission, role, cell):
    flags = {"company_owner": False, **SATISFIED[cell]}
    assert _allows()(permission, [role], **flags) is True


def test_a03_no_role_allows_nothing_without_a_company_owner():
    allows = _allows()
    granted = [p for p in ORACLE["permissions"] if allows(p, [], company_owner=False)]
    assert granted == [], granted


@pytest.mark.parametrize("role", UNKNOWN_ROLES + ["OWNER", "tech-lead", "viewer "])
def test_a04_an_unknown_role_string_grants_nothing_even_with_every_flag(role):
    # the company Owner's flag grants member.manage and the company cells with no role at all
    # (p09 and the company_owner cells): those are the flag's grants, not the role's
    flag_granted = {"member.manage"} | {
        p
        for p, entry in ORACLE["permissions"].items()
        if entry["roles"].get("owner") == "company_owner"
    }
    allows = _allows()
    granted = [
        p
        for p in ORACLE["permissions"]
        if p not in flag_granted
        and allows(p, [role], company_owner=True, own=True, target_is_owner=False, protected=False)
    ]
    assert granted == [], f"{role!r} was granted {granted[:6]}"


@pytest.mark.parametrize(
    "permission", ["no.such", "project.read ", "Project.read", "*", "", "work_startRun"]
)
def test_a05_an_unknown_permission_is_refused_without_raising(permission):
    allows = _allows()
    assert allows(permission, ["owner"], company_owner=True, own=True) is False


@pytest.mark.parametrize("pseudo", sorted(PSEUDO))
def test_a06_a_pseudo_permission_is_never_granted_by_a_role(pseudo):
    # ASSUMPTION: the pseudo permissions have no role cell, so no role grants them through allows
    allows = _allows()
    granted = allows(
        pseudo, ROLE_IDS, company_owner=True, own=True, target_is_owner=False, protected=False
    )
    assert granted is False, pseudo


# --- the store: principals, other projects, the sentinel, forged names, unknown roles ----------

STORE_ROW_IDS = [row for row, _, _ in STORE_ROWS]


@pytest.mark.docker
@pytest.mark.parametrize(("row", "step", "want"), STORE_ROWS, ids=STORE_ROW_IDS)
def test_store_row(store_run, row, step, want):
    assert _got(store_run, step) == want


@pytest.mark.docker
@pytest.mark.parametrize("step", LOUD_ROWS)
def test_u01_an_unknown_operation_or_plane_is_refused_loudly(store_run, step):
    result = _got(store_run, step)
    assert "error" in result, f"{step} was not refused: {result}"
    assert result["error"].split(":", 1)[0] in ("KeyError", "ValueError"), result


@pytest.mark.docker
def test_e01_a_denied_cell_is_refused_whatever_flags_the_caller_sends(store_run):
    mismatches = []
    for step in sorted(key for key in store_run if key.startswith("x|")):
        if store_run[step] != SCOPE_MISSING:
            mismatches.append(f"{step}: {store_run[step]}")
    expected = sum(1 for step in PLAN["steps"] if step["id"].startswith("x|"))
    assert len(mismatches) == 0 and expected > 0, (
        f"{len(mismatches)} of {expected} denied cells not refused as scope_missing, "
        f"first {mismatches[:8]}"
    )


@pytest.mark.docker
def test_e02_a_project_level_owner_holds_no_company_cell(store_run):
    mismatches = []
    for op_id in COMPANY_CELL_OPS:
        for label in ("none", "a"):
            got = _got(store_run, f"o|{op_id}|{label}")
            if got != SCOPE_MISSING:
                mismatches.append(f"{op_id}/{label}: {got}")
    assert not mismatches, (
        f"{len(mismatches)} company cells not refused as scope_missing, first {mismatches[:8]}"
    )
