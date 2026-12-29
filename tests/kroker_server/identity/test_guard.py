"""027 T408: the guard (FR-ID-015, 030..034): who may call an operation, read at each call.

`kroker_server.http.guard.authorize` reads the operation's rule from the committed metadata
(`kroker_api`) and, for a person, the caller's roles from the control store, at the call. The rows
run in child interpreters (sign_in_kit.child with guard_probes.run_plan), so the test process never
configures Django.

- g01..g14 need no store. They are the checks that come before any role is read. The child gets a
  DSN nothing listens on, so a row that reaches the store records an error and fails.
- s01..s17 and the matrix are docker-marked, against a migrated control store: a person's role in
  the project, the company Owner, the role change taking effect on the next call, the flags,
  projects_of, and every control-plane operation against every role (the oracle's table, FR-ID-031).

Every row is RED until `kroker_server.http.guard` exists. Where the contract leaves a status or code
open, the row says so: an operation with no principal is 401 first, whatever the operation.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from sign_in_kit import PUBLIC_URL, child, control_database

REPO = Path(__file__).resolve().parents[3]
ORACLE = yaml.safe_load((REPO / "api" / "permissions.yaml").read_text(encoding="utf-8"))
ROLE_IDS = [role["id"] for role in ORACLE["roles"]]
PACKAGE = {"control-plane": "control_plane", "data-plane": "data_plane", "ingest": "ingest"}
NO_STORE_DSN = "postgresql://kroker@127.0.0.1:1/unused?connect_timeout=1"
ALLOWED = {"allowed": True}
PROJECT_A, PROJECT_B = "p-a", "p-b"


def _refused(status: int, code: str) -> dict:
    return {"status": status, "code": code}


def _metadata(plane: str, name: str) -> dict:
    return json.loads(
        (REPO / "src" / "kroker_api" / PACKAGE[plane] / name).read_text(encoding="utf-8")
    )


OPS = _metadata("control-plane", "_contract.json")["operations"]
EXAMPLES = _metadata("control-plane", "_examples.json")["examples"]


def _permission(op_id: str) -> str:
    return OPS[op_id]["operation"]["x-kroker-permission"]


def _cells(permission: str) -> dict:
    return ORACLE["permissions"][permission]["roles"]


def _first_op(permission: str) -> str:
    return sorted(oid for oid in OPS if _permission(oid) == permission)[0]


def _admits_automation(operation: dict) -> bool:
    """Whether the 403 carries the automation_context example, resolved to its value."""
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
# an operation whose permission the developer role allows, that does not admit automation
NON_ADMITTING_OP = sorted(
    oid
    for oid in OPS
    if oid not in ADMITTED
    and _permission(oid) not in ("public", "self")
    and _cells(_permission(oid)).get("developer") == "allow"
)[0]
# a permission some role holds only as `own`, and an operation that needs it
OWN_PERMISSION, OWN_ROLE = next(
    (permission, role)
    for permission in sorted(ORACLE["permissions"])
    for role, cell in _cells(permission).items()
    if cell == "own" and any(_permission(oid) == permission for oid in OPS)
)
OWN_OP = _first_op(OWN_PERMISSION)
MEMBER_OP = _first_op("member.manage")


def _call(step_id, operation, principal=None, *, project=None, plane="control-plane", **flags):
    spec = {"operation": operation, "principal": principal, "project": project, "plane": plane}
    return {"id": step_id, "call": {**spec, **flags}}


def _person(person_id: str, *, automation: bool = False) -> dict:
    return {"kind": "person", "id": person_id, "automation": automation}


def _kroker() -> dict:
    return {"kind": "kroker", "id": "kroker-principal"}


def _agent() -> dict:
    return {"kind": "agent_session", "id": "ags_one"}


def _run(dsn: str, plan: dict, directory: Path) -> dict:
    """Run the plan in a child. The plan travels as a file: a matrix of ~1000 steps is more than
    one environment string may hold."""
    path = directory / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    env = {"T408_PLAN_FILE": str(path), "KROKER_CONTROL_DSN": dsn, "KROKER_PUBLIC_URL": PUBLIC_URL}
    return child("run_plan", env=env, module="guard_probes")


def _got(run: dict, key: str):
    if "crash" in run:
        pytest.fail(f"the probe crashed:\n{run['crash']}", pytrace=False)
    assert key in run, f"no result recorded for {key}"
    return run[key]


# --- the checks before any role is read: no store -----------------------------------------------

NO_STORE_STEPS = [
    {"id": "g01", "principal_default": True},
    _call("g02", "identity_startLogin"),
    _call("g03", "identity_startLogin", _person("usr_one")),
    _call("g04", "work_startRun"),
    _call("g05", "identity_getMe"),
    _call("g06", "work_startRun", _kroker()),
    _call("g07", "work_startRun", _agent()),
    _call("g08", "projects_listProjects", _agent()),
    _call("g09", "work_startRun", _person("usr_one", automation=True), project=PROJECT_A),
    _call("g10", "decisions_answerDecision", _person("usr_one", automation=True)),
    _call("g11", "identity_getMe", _person("usr_one")),
    _call("g12a", "hints_postAudit", _person("usr_one"), plane="ingest"),
    _call("g12b", "hints_postAudit", _kroker(), plane="ingest"),
    _call("g13", "hooks_receiveWebhook", _kroker(), plane="data-plane"),
    _call("g14", "no_such_operation", _person("usr_one")),
]


@pytest.fixture(scope="module")
def no_store(tmp_path_factory):
    return _run(NO_STORE_DSN, {"steps": NO_STORE_STEPS}, tmp_path_factory.mktemp("no_store"))


def test_g01_a_principal_defaults_to_no_automation(no_store):
    assert _got(no_store, "g01") == {"automation": False}


def test_g02_a_public_operation_is_allowed_without_a_principal(no_store):
    assert _got(no_store, "g02") == ALLOWED


def test_g03_a_public_operation_is_allowed_for_a_person_too(no_store):
    assert _got(no_store, "g03") == ALLOWED


def test_g04_no_principal_is_401_unauthenticated_before_anything_else(no_store):
    assert _got(no_store, "g04") == _refused(401, "unauthenticated")


def test_g05_a_self_operation_without_a_principal_is_401(no_store):
    assert _got(no_store, "g05") == _refused(401, "unauthenticated")


def test_g06_a_person_only_operation_refuses_the_kroker_principal(no_store):
    assert _got(no_store, "g06") == _refused(403, "not_a_person")


def test_g07_a_person_only_operation_refuses_an_agent_session(no_store):
    assert _got(no_store, "g07") == _refused(403, "not_a_person")


def test_g08_an_agent_session_is_never_authorised_by_the_table(no_store):
    # FR-ID-032: projects_listProjects is a plain project.read operation, the table's own
    assert _got(no_store, "g08") == _refused(403, "not_a_person")


def test_g09_automation_on_an_operation_that_admits_it_is_refused(no_store):
    assert _got(no_store, "g09") == _refused(403, "automation_context")


def test_g10_automation_on_a_decision_answer_is_refused(no_store):
    assert _got(no_store, "g10") == _refused(403, "automation_context")


def test_g11_self_is_allowed_for_a_person(no_store):
    assert _got(no_store, "g11") == ALLOWED


def test_g12_the_dataplane_ingest_permission_is_scope_missing_for_a_person_and_the_kroker(no_store):
    assert _got(no_store, "g12a") == _refused(403, "scope_missing")
    assert _got(no_store, "g12b") == _refused(403, "scope_missing")


def test_g13_the_webhook_signature_permission_is_scope_missing_for_the_kroker(no_store):
    assert _got(no_store, "g13") == _refused(403, "scope_missing")


def test_g14_an_unknown_operation_is_refused_loudly(no_store):
    result = _got(no_store, "g14")
    assert "error" in result, f"an unknown operation was not refused: {result}"
    assert result["error"].split(":", 1)[0] in ("KeyError", "ValueError"), result


# --- the roles, read from the control store at each call ----------------------------------------

ROLE_PERSON = {role: f"usr_role_{role}" for role in ROLE_IDS}


def _store_plan() -> dict:
    persons = [*ROLE_PERSON.values(), "usr_changed", "usr_none", "usr_multi", "usr_owner_co"]
    memberships = [
        {"id": f"mem_role_{role}", "person": person, "project": PROJECT_A, "role": role}
        for role, person in ROLE_PERSON.items()
    ]
    memberships += [
        {"id": "mem_changed", "person": "usr_changed", "project": PROJECT_A, "role": "developer"},
        {"id": "mem_multi_dev", "person": "usr_multi", "project": PROJECT_A, "role": "developer"},
        {"id": "mem_multi_qa", "person": "usr_multi", "project": PROJECT_B, "role": "qa"},
        {"id": "mem_owner_co", "person": "usr_owner_co", "project": "", "role": "owner"},
    ]
    seed = {"projects": [PROJECT_A, PROJECT_B, ""], "persons": persons, "memberships": memberships}
    steps = [
        _call("s01", "work_startRun", _person(ROLE_PERSON["developer"]), project=PROJECT_A),
        _call("s02", "work_startRun", _person(ROLE_PERSON["viewer"]), project=PROJECT_A),
        _call("s03", "work_startRun", _person("usr_none"), project=PROJECT_A),
        _call("s04", "work_startRun", _person("usr_owner_co"), project=PROJECT_A),
        _call("s05", "projects_inviteMember", _person("usr_owner_co"), project=PROJECT_A),
        _call("s06", "projects_updateCompany", _person("usr_owner_co")),
        _call("s07", "projects_updateCompany", _person(ROLE_PERSON["developer"])),
        _call("s08", "projects_listProjects", _person("usr_multi")),
        _call("s09", "projects_listProjects", _person("usr_none")),
        _call("s10", "work_startRun", _person("usr_multi")),
        _call("s11", "projects_listProjects", _person(ROLE_PERSON["viewer"])),
        _call(
            "s12",
            NON_ADMITTING_OP,
            _person(ROLE_PERSON["developer"], automation=True),
            project=PROJECT_A,
        ),
        _call(
            "s13",
            "work_startRun",
            _person(ROLE_PERSON["developer"], automation=True),
            project=PROJECT_A,
        ),
        _call("s14a", "work_startRun", _person("usr_changed"), project=PROJECT_A),
        {
            "id": "s14b",
            "set_role": {"person": "usr_changed", "project": PROJECT_A, "role": "viewer"},
        },
        _call("s14c", "work_startRun", _person("usr_changed"), project=PROJECT_A),
        _call("s15a", OWN_OP, _person(ROLE_PERSON[OWN_ROLE]), project=PROJECT_A),
        _call("s15b", OWN_OP, _person(ROLE_PERSON[OWN_ROLE]), project=PROJECT_A, own=True),
        _call("s16a", MEMBER_OP, _person(ROLE_PERSON["tech_lead"]), project=PROJECT_A),
        _call(
            "s16b",
            MEMBER_OP,
            _person(ROLE_PERSON["tech_lead"]),
            project=PROJECT_A,
            target_is_owner=False,
        ),
        {"id": "s17a", "projects_of": "usr_multi"},
        {"id": "s17b", "projects_of": "usr_owner_co"},
        {"id": "s17c", "projects_of": "usr_none"},
    ]
    steps += [
        _call(f"m|{op_id}|{role}", op_id, _person(ROLE_PERSON[role]), project=PROJECT_A)
        for op_id in sorted(OPS)
        for role in ROLE_IDS
    ]
    return {"seed": seed, "steps": steps}


STORE_PLAN = _store_plan()

STORE_ROWS = [
    # (row, step, want)
    ("s01", "s01", ALLOWED),
    ("s02", "s02", _refused(403, "scope_missing")),
    ("s03", "s03", _refused(403, "scope_missing")),
    ("s04", "s04", _refused(403, "scope_missing")),
    ("s05", "s05", ALLOWED),
    ("s06", "s06", ALLOWED),
    ("s07", "s07", _refused(403, "scope_missing")),
    ("s08", "s08", ALLOWED),
    ("s09", "s09", _refused(403, "scope_missing")),
    ("s10", "s10", ALLOWED),
    ("s11", "s11", ALLOWED),
    ("s12", "s12", ALLOWED),
    ("s13", "s13", _refused(403, "automation_context")),
    ("s14a", "s14a", ALLOWED),
    ("s15a", "s15a", _refused(403, "scope_missing")),
    ("s15b", "s15b", ALLOWED),
    ("s16a", "s16a", _refused(403, "scope_missing")),
    ("s16b", "s16b", ALLOWED),
    ("s17a", "s17a", {"projects": [PROJECT_A, PROJECT_B]}),
    ("s17b", "s17b", {"projects": []}),
    ("s17c", "s17c", {"projects": []}),
]


@pytest.fixture(scope="module")
def store_run(tmp_path_factory):
    with control_database() as info:
        yield _run(info["dsn"], STORE_PLAN, tmp_path_factory.mktemp("store"))


@pytest.mark.docker
@pytest.mark.parametrize(
    ("step", "want"), [(s, w) for _, s, w in STORE_ROWS], ids=[r for r, _, _ in STORE_ROWS]
)
def test_store_row(store_run, step, want):
    assert _got(store_run, step) == want


@pytest.mark.docker
def test_g34_a_role_change_takes_effect_on_the_next_call(store_run):
    # FR-ID-015: the stored role changes between two calls, with no sign-out and no cache in between
    assert _got(store_run, "s14a") == ALLOWED, (
        "the developer should hold work.start before the change"
    )
    assert _got(store_run, "s14b") == {"updated": 1}, "the role change did not land in the store"
    assert _got(store_run, "s14c") == _refused(403, "scope_missing")


# --- every control-plane operation resolves to a rule, and matches the oracle -------------------


def _matrix_expected(op_id: str, role: str) -> dict:
    permission = _permission(op_id)
    if permission in ("public", "self"):
        return ALLOWED
    return ALLOWED if _cells(permission)[role] == "allow" else _refused(403, "scope_missing")


@pytest.mark.docker
def test_g30_every_control_plane_operation_resolves_to_a_rule(store_run):
    unresolved = [
        f"{key}: {store_run[key]}"
        for key in store_run
        if key.startswith("m|") and "error" in store_run[key]
    ]
    assert len(unresolved) == 0, f"{len(unresolved)} operations raised: {unresolved[:6]}"


@pytest.mark.docker
def test_g31_every_operation_by_every_role_matches_the_oracle(store_run):
    mismatches = []
    for op_id in sorted(OPS):
        for role in ROLE_IDS:
            got = _got(store_run, f"m|{op_id}|{role}")
            want = _matrix_expected(op_id, role)
            if got != want:
                mismatches.append(f"{op_id}/{role}: got {got}, want {want}")
    assert not mismatches, f"{len(mismatches)} cells differ, first {mismatches[:8]}"
