"""The capabilities documents, the refusals: what the rows H02 to H09 and H13 must not let pass
(T047).

Complements `test_capabilities.py` and `test_audit.py`, the happy rows and, in the first, the
reader. This file pins C01, C02, C04, C05, C07 to C17, C22 and C23 of Part D of the contract
`.workspace/tmp/2026-11-30-p7-T047-contract.md`, written by qa-chaos. Each row copies what the
reader reads under `tmp_path`, redirects the first file's path constants and `_at` (on both happy
modules) to that copy, first shows that the happy row it names passes there unedited, then puts one
claim on the copy and requires that row to fail. The tree's files are only read. The helpers here
are also `test_audit_chaos.py`'s, which imports them.
"""

import copy
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_audit as audit
from tests.contracts import test_capabilities as reader
from tests.contracts.test_audit import (
    test_h13_the_examples_are_referenced_named_and_valid as h13,
)
from tests.contracts.test_capabilities import (
    _example_files,
    _inline,
    _media,
    _walk,
    deref,
    inventory_rows,
    load,
)
from tests.contracts.test_capabilities import (
    test_h02_the_operations_are_the_inventory_rows as h02,
)
from tests.contracts.test_capabilities import (
    test_h03_every_operation_declares_what_the_conventions_require as h03,
)
from tests.contracts.test_capabilities import (
    test_h04_the_one_unsafe_row_refuses_csrf_and_takes_no_key as h04,
)
from tests.contracts.test_capabilities import (
    test_h05_every_operation_documents_a_401_and_none_is_public as h05,
)
from tests.contracts.test_capabilities import (
    test_h06_each_permission_is_its_inventory_rows_and_an_oracle_key as h06,
)
from tests.contracts.test_capabilities import (
    test_h07_the_capabilities_document_holds_edition_features_limits_and_licence as h07,
)
from tests.contracts.test_capabilities import (
    test_h08_the_licence_upload_takes_the_file_and_documents_its_refusals as h08,
)
from tests.contracts.test_capabilities import (
    test_h09_the_plane_health_holds_two_cards_with_their_status_version_and_heartbeat as h09,
)

Row = Callable[[], object]
OCTETS = "application/octet-stream"


def _copied(root: Path, path: Path) -> Path:
    """`_at` while redirected: the constants name the copy already, whatever `root` a default
    bound at import still holds."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A copy of what the rows read, under `tmp_path`, and the reader redirected to it."""
    tree = reader.ROOT
    room = tmp_path.resolve() / "room"
    sources = (
        reader.OPENAPI.parent,
        reader.EXAMPLES["audit"].parent,
        reader.PERMISSIONS,
        reader.INVENTORY,
    )
    for source in sources:
        target = room / source.relative_to(tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target)
        elif source.is_file():
            shutil.copyfile(source, target)
    examples = {name: room / path.relative_to(tree) for name, path in reader.EXAMPLES.items()}
    paths = {name: room / path.relative_to(tree) for name, path in reader.PATHS.items()}
    monkeypatch.setattr(reader, "CORE", room / reader.CORE.relative_to(tree))
    monkeypatch.setattr(reader, "EXAMPLES", examples)
    monkeypatch.setattr(reader, "INVENTORY", room / reader.INVENTORY.relative_to(tree))
    monkeypatch.setattr(reader, "OPENAPI", room / reader.OPENAPI.relative_to(tree))
    monkeypatch.setattr(reader, "PATHS", paths)
    monkeypatch.setattr(reader, "PERMISSIONS", room / reader.PERMISSIONS.relative_to(tree))
    monkeypatch.setattr(reader, "SCHEMAS", room / reader.SCHEMAS.relative_to(tree))
    monkeypatch.setattr(reader, "ROOT", room)
    monkeypatch.setattr(reader, "_at", _copied)
    monkeypatch.setattr(audit, "_at", _copied)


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


def _named(method: str, route: str, domain: str = "capabilities") -> dict[str, Any]:
    """The inventory row of `method` on `route`."""
    rows = inventory_rows(reader.ROOT, domain)
    found = [row for row in rows if (row["method"], row["path"]) == (method, route)]
    assert len(found) == 1, f"premise of the claim: {method} {route}, returned {found}"
    return found[0]


@contextmanager
def _operation(row: dict[str, Any], domain: str = "capabilities") -> Iterator[dict[str, Any]]:
    """The inventory row's operation in the copy's path file, written back on leaving."""
    with _editing(reader.PATHS[domain]) as document:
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


def _body(operation: dict[str, Any], status: str) -> dict[str, Any]:
    """The body schema of the response at `status`, the response inlined in place, so that an edit
    reaches this operation alone, whatever files its `$ref`s use."""
    key = _status(operation, status)
    answer = _inline(operation["responses"][key], reader.PATHS["capabilities"])
    operation["responses"][key] = answer
    chosen = _media(answer)
    assert chosen, f"premise of the claim: the {status} has no content, returned {answer}"
    schema: dict[str, Any] = chosen[1]["schema"]
    return schema


def _holder(node: object, name: str) -> dict[str, Any]:
    """The first `properties` mapping under `node`, at any depth, that declares `name`."""
    for _, _, mapping in _walk(node, reader.CORE, ""):
        properties = mapping.get("properties")
        if isinstance(properties, dict) and name in properties:
            return properties
    raise AssertionError(f"premise of the claim: no schema declares {name}, returned {node!r}")


def _coded(domain: str) -> Path:
    """The first example file of `domain` whose value is a mapping holding a `code`."""
    for file in _example_files(reader.ROOT, domain):
        value = load(file).get("value")
        if isinstance(value, dict) and "code" in value:
            return file
    raise AssertionError(f"premise of the claim: no {domain} example holds a code, returned []")


# C01 — an operation removed from capabilities: H02 fails.
def test_c01_an_operation_removed_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h02()
    row = _named("GET", "/health/planes")
    with _editing(reader.PATHS["capabilities"]) as document:
        del document[row["path"]]["get"]
    _refused("H02", h02, f"the operation {row['operation_id']} is removed")


# C02 — one operation renamed, into another domain: H02 fails, and H03 fails.
def test_c02_an_operation_renamed_is_refused_by_both_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h02()
    h03()
    with _operation(_named("GET", "/capabilities")) as operation:
        old = operation["operationId"]
        operation["operationId"] = f"audit_{old.partition('_')[2]}"
        claim = f"{old} is renamed {operation['operationId']}"
    _refused("H02", h02, claim)
    _refused("H03", h03, claim)


# C04 — the permissions of two rows swapped: H06 fails.
def test_c04_a_permission_swapped_between_two_rows_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h06()
    one, two = _named("PUT", "/license"), _named("GET", "/health/planes")
    assert one["permission"] != two["permission"], f"H06 claim: both are {one['permission']!r}"
    for row, other in ((one, two), (two, one)):
        with _operation(row) as operation:
            operation["x-kroker-permission"] = other["permission"]
    claim = f"{one['operation_id']} and {two['operation_id']} swap their permissions"
    _refused("H06", h06, claim)


# C05 — a permission of neither oracle map: H06 fails. The name leaves the oracle's copy, so that
# the operation still agrees with the inventory and only the oracle can refuse it.
def test_c05_a_permission_of_neither_oracle_map_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h06()
    name = _named("PUT", "/license")["permission"]
    with _editing(reader.PERMISSIONS) as oracle:
        assert oracle["permissions"].pop(name, None), f"H06 claim: {name} is no key, returned None"
        assert name not in oracle["pseudo_permissions"], f"H06 claim: {name} is also pseudo"
    _refused("H06", h06, f"the operation's {name!r} is a key of neither map")


# C07 — the CSRF 403 removed from PUT /license: H04 fails.
def test_c07_the_upload_without_its_csrf_403_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    claim = _without_status(_named("PUT", "/license"), "403")
    _refused("H04", h04, claim)


# C08 — a required If-Match added to PUT /license: H04 fails.
def test_c08_an_if_match_on_the_upload_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    header = {"name": "If-Match", "in": "header", "required": True, "schema": {"type": "string"}}
    with _operation(_named("PUT", "/license")) as operation:
        operation["parameters"] = [*operation.get("parameters", []), header]
    _refused("H04", h04, "PUT /license takes If-Match")


# C09 — the 401 removed from one operation: H05 fails.
def test_c09_an_operation_without_its_401_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h05()
    claim = _without_status(_named("GET", "/capabilities"), "401")
    _refused("H05", h05, claim)


# C10 — x-kroker-editable: true set on an operation the inventory gives no mark: H03 fails.
def test_c10_an_editable_marker_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h03()
    row = _named("GET", "/health/planes")
    with _operation(row) as operation:
        operation["x-kroker-editable"] = True
    _refused("H03", h03, f"{row['operation_id']} declares x-kroker-editable true")


# C11 — `self` swapped for a role permission on GET /capabilities: H06 fails.
def test_c11_a_role_permission_in_place_of_self_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h06()
    with _operation(_named("GET", "/capabilities")) as operation:
        held = operation["x-kroker-permission"]
        assert held == "self", f"H06 claim: the permission is not self, returned {held!r}"
        operation["x-kroker-permission"] = "project.read"
    _refused("H06", h06, "GET /capabilities takes project.read in place of self")


# C12 — edition made a closed enum: H07 fails.
def test_c12_a_closed_edition_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h07()
    with _operation(_named("GET", "/capabilities")) as operation:
        edition = _holder(_body(operation, "200"), "edition")["edition"]
        assert edition.get("x-open-enum") is True, f"H07 claim: not open, returned {edition}"
        edition["x-open-enum"] = False
    _refused("H07", h07, "edition declares x-open-enum false")


# C13 — features made a list of strings: H07 fails.
def test_c13_features_as_a_list_of_strings_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h07()
    with _operation(_named("GET", "/capabilities")) as operation:
        listed = {"type": "array", "items": {"type": "string", reader.MARKER: "D"}}
        _holder(_body(operation, "200"), "features")["features"] = listed
    _refused("H07", h07, "features is a list of strings")


# C14 — the licence upload's body made application/json: H08 fails.
def test_c14_a_json_upload_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h08()
    with _operation(_named("PUT", "/license")) as operation:
        body = deref(operation["requestBody"], reader.PATHS["capabilities"])
        content = body["content"]
        assert OCTETS in content, f"H08 claim: no octet stream, returned {content}"
        operation["requestBody"] = {**body, "content": {"application/json": content[OCTETS]}}
    _refused("H08", h08, "the upload's body is application/json")


# C15 — the 422 removed from the upload: H08 fails.
def test_c15_the_upload_without_its_422_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h08()
    claim = _without_status(_named("PUT", "/license"), "422")
    _refused("H08", h08, claim)


# C16 — a third plane added to the health: H09 fails.
def test_c16_a_third_plane_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h09()
    with _operation(_named("GET", "/health/planes")) as operation:
        planes = _holder(_body(operation, "200"), "data_plane")
        assert "third_plane" not in planes, f"H09 claim: it is there already, returned {planes}"
        planes["third_plane"] = copy.deepcopy(planes["data_plane"])
    _refused("H09", h09, "the health holds a third plane")


# C17 — last_heartbeat_at made required on the control plane's card: H09 fails.
def test_c17_a_required_heartbeat_on_the_control_plane_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h09()
    with _operation(_named("GET", "/health/planes")) as operation:
        card = _holder(_body(operation, "200"), "control_plane")["control_plane"]
        required = card.get("required", [])
        assert "last_heartbeat_at" not in required, f"H09 claim: required, returned {required}"
        card["required"] = [*required, "last_heartbeat_at"]
    _refused("H09", h09, "control_plane.last_heartbeat_at is required")


# C22 — an example whose code is not registered: H13 fails.
def test_c22_an_example_with_an_unregistered_code_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h13()
    file = _coded("capabilities")
    code = "no_such_registered_code"
    registered = load(reader.CORE)["ProblemCode"]["enum"]
    assert code not in registered, f"H13 claim: {code} is registered, returned {registered}"
    with _editing(file) as example:
        example["value"]["code"] = code
    _refused("H13", h13, f"{file.name} carries the code {code}")


# C23 — an example file for an operation that does not exist: H13 fails.
def test_c23_an_example_for_no_operation_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h13()
    files = _example_files(reader.ROOT, "capabilities")
    assert files, "H13 claim: no example file to copy, returned []"
    stray = reader.EXAMPLES["capabilities"] / "capabilities_revokeLicense.ok.yaml"
    assert not stray.exists(), f"H13 claim: {stray.name} is there already"
    shutil.copyfile(files[0], _inside(stray))
    _refused("H13", h13, f"{stray.name} names no operation")
