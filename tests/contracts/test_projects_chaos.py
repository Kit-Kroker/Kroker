"""The projects documents, the refusals: what the rows H02 to H16 must not let pass (T046).

Complements `test_projects.py` (the reader and H01 to H09) and `test_projects_documents.py` (H10
to H16). This file pins the chaos rows C01 to C24 of Part D of the contract
`.workspace/tmp/2026-11-29-p7-T046-contract.md`, written by qa-chaos. Each row copies what the
reader reads under `tmp_path`, redirects the first file's path constants and `_at` (on both
modules) to that copy, first shows that the happy row it names passes there unedited, then puts one
claim on the copy and requires that row to fail. The tree's files are only read.
"""

import copy
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_projects as reader
from tests.contracts import test_projects_documents as documents
from tests.contracts.test_projects import (
    _example_files,
    _inline,
    _walk,
    deref,
    inventory_rows,
    load,
)
from tests.contracts.test_projects import (
    test_h02_the_operations_are_the_inventory_rows as h02,
)
from tests.contracts.test_projects import (
    test_h03_every_operation_declares_what_the_conventions_require as h03,
)
from tests.contracts.test_projects import (
    test_h04_the_person_only_rows_admit_no_other_principal as h04,
)
from tests.contracts.test_projects import (
    test_h05_the_idempotent_rows_take_the_key_and_document_a_conflict as h05,
)
from tests.contracts.test_projects import (
    test_h06_the_editable_rows_take_if_match_and_document_a_stale_write as h06,
)
from tests.contracts.test_projects import (
    test_h07_every_unsafe_authenticated_operation_admits_csrf_rejected as h07,
)
from tests.contracts.test_projects import (
    test_h08_every_operation_documents_a_401_and_none_is_public as h08,
)
from tests.contracts.test_projects import (
    test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key as h09,
)
from tests.contracts.test_projects_documents import _unwrap
from tests.contracts.test_projects_documents import (
    test_h11_the_member_and_the_invite_carry_their_ids_roles_and_person as h11,
)
from tests.contracts.test_projects_documents import (
    test_h12_the_deciders_map_every_kind_once_by_ref_and_refuse_a_viewer_with_422 as h12,
)
from tests.contracts.test_projects_documents import (
    test_h13_the_examples_are_referenced_named_and_valid as h13,
)
from tests.contracts.test_projects_documents import (
    test_h14_the_examples_name_the_six_scenarios as h14,
)
from tests.contracts.test_projects_documents import (
    test_h15_the_free_text_is_classed_and_the_b_fields_are_the_projects_three as h15,
)
from tests.contracts.test_projects_documents import (
    test_h16_the_projects_reference_the_shared_principal_project_ref_and_decision_kind as h16,
)

Row = Callable[[], object]


def _copied(root: Path, path: Path) -> Path:
    """`_at` while redirected: the constants name the copy already, whatever `root` a default
    bound at import still holds."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A copy of what the rows read, under `tmp_path`, and the reader redirected to it."""
    tree = reader.ROOT
    room = tmp_path.resolve() / "room"
    sources = (reader.OPENAPI.parent, reader.EXAMPLES.parent, reader.PERMISSIONS, reader.INVENTORY)
    for source in sources:
        target = room / source.relative_to(tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target)
        elif source.is_file():
            shutil.copyfile(source, target)
    monkeypatch.setattr(reader, "CORE", room / reader.CORE.relative_to(tree))
    monkeypatch.setattr(reader, "EXAMPLES", room / reader.EXAMPLES.relative_to(tree))
    monkeypatch.setattr(reader, "INVENTORY", room / reader.INVENTORY.relative_to(tree))
    monkeypatch.setattr(reader, "OPENAPI", room / reader.OPENAPI.relative_to(tree))
    monkeypatch.setattr(reader, "PATHS", room / reader.PATHS.relative_to(tree))
    monkeypatch.setattr(reader, "PERMISSIONS", room / reader.PERMISSIONS.relative_to(tree))
    monkeypatch.setattr(reader, "PROJECTS", room / reader.PROJECTS.relative_to(tree))
    monkeypatch.setattr(reader, "SCHEMAS", room / reader.SCHEMAS.relative_to(tree))
    monkeypatch.setattr(reader, "ROOT", room)
    monkeypatch.setattr(reader, "_at", _copied)
    monkeypatch.setattr(documents, "_at", _copied)


def _refused(name: str, row: Row, claim: str) -> None:
    """The happy row must now fail; a return is reported with the row and the claim."""
    with pytest.raises(AssertionError):
        returned = row()
        pytest.fail(f"{name} is expected to fail where {claim}; it returned {returned!r}")


def _inside(file: Path) -> Path:
    """`file`, asserted to lie in the copy: nothing of the tree's is written or removed."""
    tree = Path(__file__).resolve().parents[2]
    assert reader.ROOT != tree and file.resolve().is_relative_to(reader.ROOT), f"{file}: not a copy"
    return file


def _save(file: Path, document: object) -> None:
    text = yaml.safe_dump(document, sort_keys=False, allow_unicode=True)
    _inside(file).write_text(text, encoding="utf-8")


@contextmanager
def _editing(file: Path) -> Iterator[dict[str, Any]]:
    """The copy's document at `file`, written back on leaving."""
    document = load(file)
    yield document
    _save(file, document)


def _rows(mark: str) -> list[dict[str, Any]]:
    """The inventory rows that carry `mark`, asserted to be some."""
    found = [row for row in inventory_rows() if mark in row["marks"]]
    assert found, f"premise of the claim: no row is marked {mark}, returned []"
    return found


def _named(method: str, route: str) -> dict[str, Any]:
    """The inventory row of `method` on `route`."""
    found = [row for row in inventory_rows() if (row["method"], row["path"]) == (method, route)]
    assert len(found) == 1, f"premise of the claim: {method} {route}, returned {found}"
    return found[0]


@contextmanager
def _operation(row: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The inventory row's operation in the copy's path file, written back on leaving."""
    with _editing(reader.PATHS) as document:
        yield document[row["path"]][row["method"].lower()]


def _status(operation: dict[str, Any], status: str) -> Any:
    """The key the operation's responses hold for `status` (YAML may make it an int)."""
    keys = [key for key in operation["responses"] if str(key) == status]
    assert keys, f"premise of the claim: no response {status}, returned {operation['responses']}"
    return keys[0]


def _without_status(row: dict[str, Any], status: str) -> str:
    """The response at `status` removed from the row's operation; the claim, said."""
    with _operation(row) as operation:
        del operation["responses"][_status(operation, status)]
    return f"the {status} is removed from {row['operation_id']}"


def _header_at(operation: dict[str, Any], name: str) -> int:
    """The index of the header `name` among the operation's parameters."""
    parameters = operation.get("parameters", [])
    for index, parameter in enumerate(parameters):
        if deref(parameter, reader.PATHS).get("name") == name:
            return index
    raise AssertionError(f"premise of the claim: no parameter {name}, returned {parameters}")


@contextmanager
def _property(schema: str, name: str) -> Iterator[dict[str, Any]]:
    """The property `name` of the projects schema `schema`, inlined in place and written back."""
    file = reader.PROJECTS / f"{schema}.yaml"
    with _editing(file) as document:
        holders = [
            node["properties"]
            for _, _, node in _walk(document, file, "")
            if isinstance(node.get("properties"), dict) and name in node["properties"]
        ]
        assert holders, f"premise of the claim: {schema} declares no {name}, returned {document}"
        holders[0][name] = _inline(holders[0][name], file)
        yield holders[0][name]


def _example(wanted: str) -> Path:
    """The first example file whose value is a mapping holding `wanted`."""
    for file in _example_files():
        value = load(file).get("value")
        if isinstance(value, dict) and wanted in value:
            return file
    raise AssertionError(f"premise of the claim: no example value holds {wanted}, returned []")


def _tagged() -> list[tuple[Path, str]]:
    """(file, scenario) over the copy's example files that name a scenario."""
    found = [(file, load(file).get("x-kroker-scenario")) for file in _example_files()]
    tagged = [(file, tag) for file, tag in found if isinstance(tag, str)]
    assert tagged, f"premise of the claim: no example names a scenario, returned {found}"
    return tagged


# C01 — an operation removed from the path file: H02 fails.
def test_c01_an_operation_removed_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h02()
    row = _named("DELETE", "/projects/{project_id}/members/{member_id}")
    with _editing(reader.PATHS) as document:
        del document[row["path"]]["delete"]
    _refused("H02", h02, f"the operation {row['operation_id']} is removed")


# C02 — one operation renamed, into another domain: H02 fails, and H03 fails.
def test_c02_an_operation_renamed_is_refused_by_both_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h02()
    h03()
    with _operation(_named("GET", "/projects/{project_id}")) as operation:
        old = operation["operationId"]
        operation["operationId"] = f"audit_{old.partition('_')[2]}"
        claim = f"{old} is renamed {operation['operationId']}"
    _refused("H02", h02, claim)
    _refused("H03", h03, claim)


# C03 — the permissions of two rows swapped: H09 fails.
def test_c03_a_permission_swapped_between_two_rows_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h09()
    one, two = _named("PATCH", "/company"), _named("POST", "/projects")
    assert one["permission"] != two["permission"], f"H09 claim: both are {one['permission']!r}"
    for row, other in ((one, two), (two, one)):
        with _operation(row) as operation:
            operation["x-kroker-permission"] = other["permission"]
    claim = f"{one['operation_id']} and {two['operation_id']} swap their permissions"
    _refused("H09", h09, claim)


# C04 — a permission not of the oracle: H09 fails, and H03 fails. The name leaves the oracle's
# copy, so that the operation still agrees with the inventory and only the oracle can refuse it.
def test_c04_a_permission_not_of_the_oracle_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h09()
    h03()
    name = _named("PUT", "/projects/{project_id}/deciders")["permission"]
    with _editing(reader.PERMISSIONS) as oracle:
        assert oracle["permissions"].pop(name, None), f"H09 claim: {name} is no key, returned None"
    claim = f"the operation's {name!r} is not of the oracle"
    _refused("H09", h09, claim)
    _refused("H03", h03, claim)


# C05 — a P row without x-kroker-principal: H04 fails.
def test_c05_a_person_row_without_its_principal_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    row = _rows("P")[0]
    with _operation(row) as operation:
        removed = operation.pop("x-kroker-principal")
    _refused("H04", h04, f"{row['operation_id']} loses x-kroker-principal {removed!r}")


# C06 — a P row whose 403 admits no not_a_person: H04 fails. The 403 is kept, the code alone goes.
def test_c06_a_person_row_whose_403_admits_no_not_a_person_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    row = _rows("P")[0]
    with _operation(row) as operation:
        key = _status(operation, "403")
        body = _inline(operation["responses"][key], reader.PATHS)
        operation["responses"][key] = body = copy.deepcopy(body)
        removed = 0
        for _, _, node in _walk(body, reader.PATHS, ""):
            properties = node.get("properties")
            code = properties.get("code") if isinstance(properties, dict) else None
            if not isinstance(code, dict):
                continue
            if code.get("const") == "not_a_person":
                code["const"] = "scope_missing"
                removed += 1
            if "not_a_person" in code.get("enum", []):
                code["enum"] = [item for item in code["enum"] if item != "not_a_person"]
                removed += 1
        assert removed, f"H04 claim: the 403 spells no not_a_person, returned {body}"
    _refused("H04", h04, f"the 403 of {row['operation_id']} admits no not_a_person")


# C07 — an I row without its Idempotency-Key: H05 fails.
def test_c07_an_idempotent_row_without_its_header_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h05()
    row = _rows("I")[0]
    with _operation(row) as operation:
        del operation["parameters"][_header_at(operation, "Idempotency-Key")]
    _refused("H05", h05, f"{row['operation_id']} takes no Idempotency-Key")


# C08 — an I row without the 409: H05 fails.
def test_c08_an_idempotent_row_without_its_409_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h05()
    claim = _without_status(_rows("I")[0], "409")
    _refused("H05", h05, claim)


# C09 — an E row with If-Match optional: H06 fails.
def test_c09_an_optional_if_match_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h06()
    row = _rows("E")[0]
    with _operation(row) as operation:
        index = _header_at(operation, "If-Match")
        parameter = _inline(operation["parameters"][index], reader.PATHS)
        operation["parameters"][index] = {**parameter, "required": False}
    _refused("H06", h06, f"If-Match of {row['operation_id']} is optional")


# C10 — an E row without the 412: H06 fails.
def test_c10_an_editable_row_without_its_412_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h06()
    claim = _without_status(_rows("E")[0], "412")
    _refused("H06", h06, claim)


# C11 — the CSRF 403 removed from one unsafe operation: H07 fails.
def test_c11_an_unsafe_operation_without_its_csrf_403_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h07()
    claim = _without_status(_named("PATCH", "/projects/{project_id}"), "403")
    _refused("H07", h07, claim)


# C12 — the 401 removed from one operation: H08 fails.
def test_c12_an_operation_without_its_401_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h08()
    claim = _without_status(_named("GET", "/people"), "401")
    _refused("H08", h08, claim)


# C13 — the member's role made a closed enum: H11 fails.
def test_c13_a_closed_role_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h11()
    with _property("Member", "role") as role:
        assert role.get("x-open-enum") is True, f"H11 claim: role is not open, returned {role}"
        role["x-open-enum"] = False
    _refused("H11", h11, "Member.role declares x-open-enum false")


# C14 — ^inv_ loosened on the invite's id: H11 fails.
def test_c14_a_loosened_invite_id_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h11()
    with _property("Invite", "id") as identifier:
        identifier["pattern"] = "^"
    _refused("H11", h11, "Invite.id has the pattern ^ in place of ^inv_")


# C15 — a kind missing from a deciders example: H12 fails.
def test_c15_a_kind_missing_from_the_deciders_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h12()
    file = _example("mappings")
    with _editing(file) as example:
        mappings = example["value"]["mappings"]
        assert mappings, f"H12 claim: {file.name} maps nothing, returned []"
        removed = mappings.pop()
    _refused("H12", h12, f"{file.name} loses the mapping {removed!r}")


# C16 — a kind mapped twice in a deciders example: H12 fails.
def test_c16_a_kind_mapped_twice_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h12()
    file = _example("mappings")
    with _editing(file) as example:
        mappings = example["value"]["mappings"]
        assert mappings, f"H12 claim: {file.name} maps nothing, returned []"
        mappings.append(dict(mappings[0]))
    _refused("H12", h12, f"{file.name} maps {mappings[0]!r} twice")


# C17 — the 422 removed from the PUT on the deciders: H12 fails.
def test_c17_a_put_without_its_422_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h12()
    claim = _without_status(_named("PUT", "/projects/{project_id}/deciders"), "422")
    _refused("H12", h12, claim)


# C18 — an example whose code is not registered: H13 fails.
def test_c18_an_example_with_an_unregistered_code_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h13()
    file = _example("code")
    code = "no_such_registered_code"
    registered = load(reader.CORE)["ProblemCode"]["enum"]
    assert code not in registered, f"H13 claim: {code} is registered, returned {registered}"
    with _editing(file) as example:
        example["value"]["code"] = code
    _refused("H13", h13, f"{file.name} carries the code {code}")


# C19 — an example file for an operation that does not exist: H13 fails.
def test_c19_an_example_for_no_operation_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h13()
    files = _example_files()
    assert files, "H13 claim: no example file to copy, returned []"
    stray = reader.EXAMPLES / "projects_archiveProject.ok.yaml"
    assert not stray.exists(), f"H13 claim: {stray.name} is there already"
    shutil.copyfile(files[0], _inside(stray))
    _refused("H13", h13, f"{stray.name} names no operation")


# C20 — AS-ID-12, a scenario of T045's, on one MORE file, so that none of the six is lost: H14
# fails.
def test_c20_a_scenario_of_another_task_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h14()
    outsider = reader.EXAMPLES / "projects_listProjects.outsider.yaml"
    assert not outsider.exists(), f"H14 claim: {outsider.name} is there already"
    _save(outsider, {**load(_tagged()[0][0]), "x-kroker-scenario": "AS-ID-12"})
    _refused("H14", h14, f"{outsider.name} names AS-ID-12")


# C21 — one of the six with no file: H14 fails.
def test_c21_a_scenario_with_no_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h14()
    gone = [file for file, tag in _tagged() if tag == "AS-ID-11"]
    assert gone, "H14 claim: no file names AS-ID-11, returned []"
    for file in gone:
        _inside(file).unlink()
    _refused("H14", h14, f"every file of AS-ID-11 is removed: {[file.name for file in gone]}")


# C22 — Project.goal marked C: H15 fails.
def test_c22_the_goal_marked_c_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    with _property("Project", "goal") as goal:
        assert goal.get(reader.MARKER) == "B", f"H15 claim: goal is not B, returned {goal}"
        goal[reader.MARKER] = "C"
    _refused("H15", h15, "Project.goal is marked C")


# C23 — the class removed from Project.name: H15 fails.
def test_c23_the_name_without_its_class_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    with _property("Project", "name") as name:
        assert name.pop(reader.MARKER, None), f"H15 claim: name has no class, returned {name}"
    _refused("H15", h15, "Project.name declares no content class")


# C24 — a schema restating ProjectRef's fields beside the $ref: H16 fails.
def test_c24_project_ref_restated_beside_its_reference_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h16()
    fields = load(reader.CORE)["ProjectRef"]["properties"]
    file = reader.PROJECTS / "Person.yaml"
    with _editing(file) as person:
        schema = _unwrap(person, file)
        properties = schema.get("properties")
        assert isinstance(properties, dict), f"H16 claim: no root properties, returned {schema}"
        properties["restated"] = {"type": "object", "properties": copy.deepcopy(fields)}
    _refused("H16", h16, f"Person restates {sorted(fields)} beside the reference")
