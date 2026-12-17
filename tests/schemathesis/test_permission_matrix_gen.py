"""QA-2 Q202: the permission-matrix generator (FR-ID-031, SC-003). Fast tier, no server.

The generator lives in `tests/schemathesis/permission_matrix.py` (not written yet: this file is red
until it is). Its contract, which this test holds it to:

- `PRINCIPALS` is the seven roles of `api/permissions.yaml` in the oracle's order, then `anonymous`,
  `agent_session` and `automation`.

- `build_cases(documents, oracle, gateway_roles)` returns one case per (plane operation, principal).
  A case has `plane`, `operation_id`, `method`, `path`, `principal` and `expected`, where `expected`
  is `"allowed"`, `"403"` or `"401"`, and `example` (the `x-kroker-example` case to request).

The expectations are the oracle's: a role's cell `deny` answers 403; every other cell is allowed
with its limit; `self` and `public` consult no role; `dataplane.ingest` is no role's; `anonymous`
gets 401 unless the operation is `x-kroker-public`; the two non-person principals get 403 on person-
only operations."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for
from tests.schemathesis.permission_matrix import PRINCIPALS, build_cases

PLANES = ("control-plane", "data-plane", "ingest")
ORACLE = "api/permissions.yaml"
GATEWAY_ROLES = "api/agent-gateway/roles.yaml"
GATEWAY_TOOLS = "api/agent-gateway/tools"
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
NON_PERSON = ("agent_session", "automation")


@pytest.fixture(scope="module")
def documents(tmp_path_factory) -> dict[str, dict[str, Any]]:
    directory = tmp_path_factory.mktemp("bundles")
    loaded = {}
    for plane in PLANES:
        output = directory / f"{plane}.yaml"
        bundle(root_for(plane), output)
        loaded[plane] = yaml.safe_load(output.read_text(encoding="utf-8"))
    return loaded


@pytest.fixture(scope="module")
def oracle() -> dict[str, Any]:
    from pathlib import Path

    return yaml.safe_load(
        (Path(__file__).resolve().parents[2] / ORACLE).read_text(encoding="utf-8")
    )


@pytest.fixture(scope="module")
def gateway_roles() -> dict[str, Any]:
    from pathlib import Path

    return yaml.safe_load(
        (Path(__file__).resolve().parents[2] / GATEWAY_ROLES).read_text(encoding="utf-8")
    )


def _operations(documents: dict[str, dict[str, Any]]):
    for plane, document in documents.items():
        for path, item in (document.get("paths") or {}).items():
            for method, operation in item.items():
                if method in METHODS and isinstance(operation, dict):
                    yield plane, path, method, operation


@pytest.fixture(scope="module")
def cases(documents, oracle, gateway_roles) -> list[Any]:
    return build_cases(documents, oracle, gateway_roles)


def test_principals_are_the_seven_roles_then_three_other_principals(oracle):
    roles = [role["id"] for role in oracle["roles"]]
    assert list(PRINCIPALS) == [*roles, "anonymous", "agent_session", "automation"]


def test_one_case_per_operation_and_principal(documents, cases):
    operations = sum(1 for _ in _operations(documents))
    assert len(cases) == operations * len(PRINCIPALS)


def test_every_permission_named_resolves_in_the_oracle(documents, oracle):
    known = set(oracle["permissions"]) | set(oracle["pseudo_permissions"])
    named = {op.get("x-kroker-permission") for _, _, _, op in _operations(documents)}
    assert named <= known, f"permissions not in the oracle: {sorted(named - known)}"


def test_every_oracle_permission_is_used(documents, oracle):
    named = {op.get("x-kroker-permission") for _, _, _, op in _operations(documents)}
    unused = set(oracle["permissions"]) - named
    assert not unused, f"oracle permissions no operation uses: {sorted(unused)}"


def test_role_answers_follow_the_oracle_cell(documents, oracle, cases):
    by_key = {(c.plane, c.operation_id, c.principal): c for c in cases}
    for plane, _, _, operation in _operations(documents):
        permission = operation.get("x-kroker-permission")
        if permission not in oracle["permissions"]:
            continue  # pseudo-permissions are checked by the next test
        for role in (r["id"] for r in oracle["roles"]):
            cell = oracle["permissions"][permission]["roles"][role]
            case = by_key[(plane, operation["operationId"], role)]
            expected = "403" if cell == "deny" else "allowed"
            assert case.expected == expected, (
                f"{operation['operationId']} as {role}: {case.expected} != {expected}"
            )


def test_pseudo_permissions_follow_their_definition(documents, cases):
    by_key = {(c.plane, c.operation_id, c.principal): c for c in cases}
    for plane, _, _, operation in _operations(documents):
        permission = operation.get("x-kroker-permission")
        op_id = operation["operationId"]
        if permission == "self":
            assert by_key[(plane, op_id, "owner")].expected == "allowed"
        if permission == "dataplane.ingest":
            for role in PRINCIPALS[:7]:
                assert by_key[(plane, op_id, role)].expected == "403", (
                    f"{op_id}: a role holds dataplane.ingest"
                )


def test_anonymous_gets_401_unless_the_operation_is_public(documents, cases):
    by_key = {(c.plane, c.operation_id, c.principal): c for c in cases}
    for plane, _, _, operation in _operations(documents):
        op_id = operation["operationId"]
        expected = "allowed" if operation.get("x-kroker-public") else "401"
        assert by_key[(plane, op_id, "anonymous")].expected == expected, op_id


def test_non_person_principals_are_refused_person_only_operations(documents, cases):
    by_key = {(c.plane, c.operation_id, c.principal): c for c in cases}
    for plane, _, _, operation in _operations(documents):
        if operation.get("x-kroker-principal") != "person":
            continue
        for principal in NON_PERSON:
            got = by_key[(plane, operation["operationId"], principal)].expected
            assert got == "403", f"{operation['operationId']} as {principal}: {got}"


# --- QA-2 chaos pass (Q202): the generator's edges, on synthetic documents and oracles ---

ROLE_IDS = ("owner", "tech_lead", "product_owner", "developer", "designer", "qa", "viewer")


def _op_doc(**operation: Any) -> dict[str, Any]:
    """One control-plane GET named op_x, with the permission thing.edit unless overridden."""
    op = {"operationId": "op_x", "responses": {}, "x-kroker-permission": "thing.edit"}
    op.update(operation)
    return {"control-plane": {"paths": {"/x": {"get": op}}}}


def _cells(**overrides: str) -> dict[str, str]:
    cells = {role: "allow" for role in ROLE_IDS}
    cells.update(overrides)
    return cells


def _oracle_for(name: str, cells: dict[str, str]) -> dict[str, Any]:
    return {
        "roles": [{"id": role} for role in ROLE_IDS],
        "permissions": {name: {"roles": cells}},
        "pseudo_permissions": {},
    }


def _case(documents: dict[str, Any], oracle: dict[str, Any], principal: str):
    return next(
        c
        for c in build_cases(documents, oracle)
        if c.operation_id == "op_x" and c.principal == principal
    )


@pytest.mark.parametrize("cell", ["maybe", "Allow"])
def test_an_unknown_cell_is_refused_not_read_as_allowed(cell):  # clause: Q202-CELL-1
    oracle = _oracle_for("thing.edit", _cells(developer=cell))
    with pytest.raises(ValueError):
        build_cases(_op_doc(), oracle)


def test_a_role_missing_from_a_permissions_cells_is_refused(  # clause: Q202-CELL-2
):
    cells = _cells()
    del cells["viewer"]
    with pytest.raises(ValueError):
        build_cases(_op_doc(), _oracle_for("thing.edit", cells))


@pytest.mark.parametrize(
    ("cell", "expected"),
    [("deny", "403"), ("allow", "allowed"), ("own", "allowed"), ("unprotected", "allowed")],
)
def test_each_known_cell_answers_by_its_meaning(cell, expected):  # clause: Q202-CELL-3
    case = _case(_op_doc(), _oracle_for("thing.edit", _cells(developer=cell)), "developer")
    assert case.expected == expected


@pytest.mark.parametrize(("role", "cell"), [("owner", "not_owner"), ("tech_lead", "company_owner")])
def test_a_limit_that_excludes_the_role_refuses_it(role, cell):  # clause: Q202-CELL-4
    """`not_owner` is allowed to every member except an Owner; `company_owner` is the company Owner
    only. The generator allows both to whichever role holds them, which is the gap."""
    case = _case(_op_doc(), _oracle_for("thing.edit", _cells(**{role: cell})), role)
    assert case.expected == "403", f"{role} holds {cell} and was answered {case.expected}"


def test_an_operation_without_a_permission_is_refused(  # clause: Q202-ABSENT-1
):
    bare = {"control-plane": {"paths": {"/x": {"get": {"operationId": "op_x", "responses": {}}}}}}
    with pytest.raises(ValueError):
        build_cases(bare, _oracle_for("thing.edit", _cells()))


@pytest.mark.parametrize("principal", ["Person", "persons", "PERSON"])
def test_an_unknown_principal_value_is_refused_not_read_as_non_person(  # clause: Q202-PRINC-1
    principal,
):
    doc = _op_doc(**{"x-kroker-principal": principal})
    with pytest.raises(ValueError):
        build_cases(doc, _oracle_for("thing.edit", _cells()))


def test_no_principal_annotation_is_open_to_agents_and_person_is_not(  # clause: Q202-PRINC-2
):
    oracle = _oracle_for("thing.edit", _cells())
    assert _case(_op_doc(), oracle, "agent_session").expected == "allowed"
    person = _op_doc(**{"x-kroker-principal": "person"})
    assert _case(person, oracle, "automation").expected == "403"


def test_public_never_opens_the_data_plane_ingest_to_a_role(  # clause: Q202-PUBLIC-1
):
    doc = {
        "ingest": {
            "paths": {
                "/x": {
                    "post": {
                        "operationId": "op_x",
                        "responses": {},
                        "x-kroker-permission": "dataplane.ingest",
                        "x-kroker-public": True,
                    }
                }
            }
        }
    }
    oracle = _oracle_for("unused", {})
    assert _case(doc, oracle, "developer").expected == "403"
    assert _case(doc, oracle, "anonymous").expected == "allowed"


@pytest.mark.parametrize("marker", ["false", "no"])
def test_a_public_marker_that_is_not_true_does_not_open_anonymous_access(  # clause: Q202-PUBLIC-2
    marker,
):
    case = _case(
        _op_doc(**{"x-kroker-public": marker}), _oracle_for("thing.edit", _cells()), "anonymous"
    )
    assert case.expected == "401", f"x-kroker-public {marker!r} opened anonymous access"


def test_a_refusal_example_under_problem_json_is_named_for_its_case(  # clause: Q202-EXAMPLE-1
):
    responses = {
        "403": {
            "description": "no",
            "content": {
                "application/problem+json": {
                    "examples": {"forbidden": {"$ref": "#/components/examples/op_x.forbidden-403"}}
                }
            },
        }
    }
    oracle = _oracle_for("thing.edit", _cells(developer="deny"))
    case = _case(_op_doc(responses=responses), oracle, "developer")
    assert (case.expected, case.example) == ("403", "forbidden-403")


def test_the_same_example_under_two_media_types_is_named_once(  # clause: Q202-EXAMPLE-2
):
    ref = {"$ref": "#/components/examples/op_x.forbidden-403"}
    responses = {
        "403": {
            "description": "no",
            "content": {
                "application/json": {"examples": {"a": ref}},
                "application/problem+json": {"examples": {"b": ref}},
            },
        }
    }
    oracle = _oracle_for("thing.edit", _cells(developer="deny"))
    case = _case(_op_doc(responses=responses), oracle, "developer")
    assert case.example == "forbidden-403"


def test_a_refusal_without_any_example_has_no_case_name(  # clause: Q202-EXAMPLE-3
):
    responses = {"401": {"description": "no auth"}}
    case = _case(_op_doc(responses=responses), _oracle_for("thing.edit", _cells()), "anonymous")
    assert (case.expected, case.example) == ("401", None)


def test_an_inline_example_falls_back_to_its_declared_key(  # clause: Q202-EXAMPLE-4
):
    responses = {
        "403": {
            "description": "no",
            "content": {
                "application/json": {"examples": {"quota-exceeded": {"value": {"code": "q"}}}}
            },
        }
    }
    oracle = _oracle_for("thing.edit", _cells(developer="deny"))
    case = _case(_op_doc(responses=responses), oracle, "developer")
    assert case.example == "quota-exceeded"


def test_path_item_keys_that_are_not_operations_make_no_cases(  # clause: Q202-METHOD-1
):
    doc = {
        "control-plane": {
            "paths": {
                "/x": {
                    "parameters": [{"name": "id", "in": "path"}],
                    "summary": "x",
                    "x-note": "y",
                    "get": {
                        "operationId": "op_x",
                        "responses": {},
                        "x-kroker-permission": "thing.edit",
                    },
                }
            }
        }
    }
    cases = build_cases(doc, _oracle_for("thing.edit", _cells()))
    assert {c.operation_id for c in cases} == {"op_x"}
    assert len(cases) == len(PRINCIPALS)
