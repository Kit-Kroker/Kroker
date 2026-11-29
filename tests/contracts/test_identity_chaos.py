"""The identity documents, the refusals: what the rows H02 to H16 must not let pass (T045).

Complements `test_identity.py` (the reader and H01 to H09) and `test_identity_documents.py` (H10 to
H16). This file pins the chaos rows C01 to C24 of Part D of the contract
`.workspace/tmp/2026-11-28-p7-T045-contract.md`, written by qa-chaos. Each row copies what the
reader reads under `tmp_path`, redirects the first file's path constants and `_at` to that copy,
first shows that the happy row it names passes there unedited, then puts one claim on the copy and
requires that row to fail. The tree's files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

from tests.contracts import test_identity as reader
from tests.contracts.test_identity import (
    _child,
    _descend,
    _example_files,
    _index,
    _inline,
    _key,
    _me_description,
    _media,
    _schema,
    _walk,
    deref,
    inventory_rows,
    load,
    operations,
    response,
)
from tests.contracts.test_identity import (
    test_h02_the_operations_are_the_inventory_rows as h02,
)
from tests.contracts.test_identity import (
    test_h03_every_operation_declares_what_the_conventions_require as h03,
)
from tests.contracts.test_identity import (
    test_h04_the_public_rows_are_public_and_the_rest_are_not as h04,
)
from tests.contracts.test_identity import (
    test_h05_the_person_only_rows_admit_no_other_principal as h05,
)
from tests.contracts.test_identity import (
    test_h06_the_idempotent_rows_take_the_key_and_document_a_conflict as h06,
)
from tests.contracts.test_identity import (
    test_h07_the_editable_row_takes_if_match_and_documents_a_stale_write as h07,
)
from tests.contracts.test_identity import (
    test_h08_every_unsafe_authenticated_operation_admits_csrf_rejected as h08,
)
from tests.contracts.test_identity_documents import (
    test_h10_the_pat_carries_its_scope_expiry_and_its_secret_once as h10,
)
from tests.contracts.test_identity_documents import (
    test_h11_the_mint_answers_its_token_its_expiry_and_its_three_claims as h11,
)
from tests.contracts.test_identity_documents import (
    test_h13_the_examples_are_referenced_named_and_valid as h13,
)
from tests.contracts.test_identity_documents import (
    test_h14_the_examples_name_the_seven_scenarios as h14,
)
from tests.contracts.test_identity_documents import (
    test_h15_the_free_text_is_classed_and_the_only_b_field_is_the_description as h15,
)
from tests.contracts.test_identity_documents import (
    test_h16_me_references_the_shared_principal_and_project_ref as h16,
)

Row = Callable[[], object]
Pick = Callable[[dict[str, Any]], bool]


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A copy of what the reader reads, under `tmp_path`, and the reader redirected to it."""
    tree = reader.ROOT
    room = tmp_path.resolve() / "room"
    sources = (
        reader.OPENAPI.parent,
        reader.EXAMPLES.parent,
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
    monkeypatch.setattr(reader, "CORE", room / reader.CORE.relative_to(tree))
    monkeypatch.setattr(reader, "EXAMPLES", room / reader.EXAMPLES.relative_to(tree))
    monkeypatch.setattr(reader, "IDENTITY", room / reader.IDENTITY.relative_to(tree))
    monkeypatch.setattr(reader, "INVENTORY", room / reader.INVENTORY.relative_to(tree))
    monkeypatch.setattr(reader, "OPENAPI", room / reader.OPENAPI.relative_to(tree))
    monkeypatch.setattr(reader, "PATHS", room / reader.PATHS.relative_to(tree))
    monkeypatch.setattr(reader, "PERMISSIONS", room / reader.PERMISSIONS.relative_to(tree))
    monkeypatch.setattr(reader, "SCHEMAS", room / reader.SCHEMAS.relative_to(tree))
    monkeypatch.setattr(reader, "ROOT", room)
    # The constants above name the copy already, so `_at` hands each back as it is.
    monkeypatch.setattr(reader, "_at", lambda root, path: path)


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


def _row(pick: Pick) -> dict[str, Any]:
    """The first inventory row `pick` takes."""
    found = [row for row in inventory_rows() if pick(row)]
    assert found, "premise of the claim: the inventory names no such row, returned []"
    return found[0]


def _create() -> dict[str, Any]:
    return _row(lambda row: row["method"] == "POST" and "P" in row["marks"])


def _mint() -> dict[str, Any]:
    return _row(lambda row: row["permission"] == "project.read")


def _me() -> dict[str, Any]:
    return _row(lambda row: "FR-ID-005" in row["serves"])


def _editable() -> dict[str, Any]:
    return _row(lambda row: "E" in row["marks"])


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


def _answer(operation: dict[str, Any], status: str) -> dict[str, Any]:
    """The response at `status`, inlined in place, so that an edit reaches this operation alone."""
    key = _status(operation, status)
    operation["responses"][key] = _inline(operation["responses"][key], reader.PATHS)
    spelled: dict[str, Any] = operation["responses"][key]
    return spelled


def _request(operation: dict[str, Any]) -> dict[str, Any]:
    """The request body's schema, the body inlined in place."""
    operation["requestBody"] = _inline(operation["requestBody"], reader.PATHS)
    schema: dict[str, Any] = _schema(operation["requestBody"])
    return schema


def _holders(node: object, name: str) -> list[dict[str, Any]]:
    """Every `properties` mapping under `node`, at any depth, that declares `name`."""
    found = [
        mapping["properties"]
        for _, _, mapping in _walk(node, reader.PATHS, "")
        if isinstance(mapping.get("properties"), dict) and name in mapping["properties"]
    ]
    assert found, f"premise of the claim: no schema declares {name}, returned {node!r}"
    return found


def _without_header(operation: dict[str, Any], name: str) -> tuple[list[Any], list[Any]]:
    """The operation's parameters apart from the header `name`, and those that are it."""
    others: list[Any] = []
    named: list[Any] = []
    for parameter in operation["parameters"]:
        found = deref(parameter, reader.PATHS).get("name") == name
        (named if found else others).append(parameter)
    assert named, f"premise of the claim: no parameter {name}, returned {others}"
    return others, named


def _example(value_key: str) -> Path:
    """The first example file whose value is a mapping holding `value_key`."""
    for file in _example_files():
        value = load(file).get("value")
        if isinstance(value, dict) and value_key in value:
            return file
    raise AssertionError(f"premise of the claim: no example value holds {value_key}, returned []")


# C01 — an operation removed from the path file: H02 fails.
def test_c01_an_operation_removed_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h02()
    row = _row(lambda item: item["method"] == "DELETE")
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
    with _operation(_create()) as operation:
        old = operation["operationId"]
        operation["operationId"] = f"audit_{old.partition('_')[2]}"
        claim = f"{old} is renamed {operation['operationId']}"
    _refused("H02", h02, claim)
    _refused("H03", h03, claim)


# C03 — x-kroker-permission removed from one operation: H03 fails.
def test_c03_an_operation_without_its_permission_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h03()
    with _operation(_me()) as operation:
        removed = operation.pop("x-kroker-permission")
    _refused("H03", h03, f"x-kroker-permission {removed!r} is removed from GET /me")


# C04 — a permission not of the oracle: H03 fails. The name leaves the oracle's copy, so that the
# operation still agrees with the inventory and only the oracle can refuse it.
def test_c04_a_permission_not_of_the_oracle_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h03()
    name = _mint()["permission"]
    with _editing(reader.PERMISSIONS) as oracle:
        assert oracle["permissions"].pop(name, None), f"H03 claim: {name} is no key, returned None"
        assert name not in oracle["pseudo_permissions"], f"H03 claim: {name} is also pseudo"
    _refused("H03", h03, f"the operation's {name!r} is not of the oracle")


# C05 — `security: []` kept and x-kroker-public removed from a public row: H04 fails.
def test_c05_a_public_row_without_its_marker_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    row = _row(lambda item: item["permission"] == "public")
    with _operation(row) as operation:
        removed = operation.pop("x-kroker-public")
        assert operation["security"] == [], f"H04 claim: security is {operation['security']!r}"
    _refused("H04", h04, f"{row['operation_id']} keeps security [] and loses public {removed!r}")


# C06 — x-kroker-public: true on an authenticated row: H04 fails.
def test_c06_an_authenticated_row_marked_public_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    with _operation(_me()) as operation:
        operation["x-kroker-public"] = True
    _refused("H04", h04, "GET /me, authenticated, declares x-kroker-public true")


# C07 — a P row without x-kroker-principal: H05 fails.
def test_c07_a_person_row_without_its_principal_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h05()
    with _operation(_create()) as operation:
        removed = operation.pop("x-kroker-principal")
    _refused("H05", h05, f"the create loses x-kroker-principal {removed!r}")


# C08 — a P row whose 403 admits no not_a_person: H05 fails.
def test_c08_a_person_row_whose_403_admits_no_not_a_person_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h05()
    with _operation(_create()) as operation:
        answer = _answer(operation, "403")
        for codes in _holders(_schema(answer), "code"):
            code = codes["code"]
            if "enum" in code:
                code["enum"] = [item for item in code["enum"] if item != "not_a_person"]
            if code.get("const") == "not_a_person":
                code["const"] = "csrf_rejected"
        admits = reader._admits(answer, "not_a_person")
        assert not admits, f"H05 claim: the 403 still admits not_a_person, returned {answer}"
    _refused("H05", h05, "the create's 403 no longer admits not_a_person")


# C09 — an I row without its header: H06 fails.
def test_c09_an_idempotent_row_without_its_header_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h06()
    with _operation(_create()) as operation:
        operation["parameters"], _ = _without_header(operation, "Idempotency-Key")
    _refused("H06", h06, "the create takes no Idempotency-Key")


# C10 — an I row without the 409: H06 fails.
def test_c10_an_idempotent_row_without_its_409_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h06()
    with _operation(_create()) as operation:
        del operation["responses"][_status(operation, "409")]
    _refused("H06", h06, "the create documents no 409")


# C11 — the E row with If-Match optional: H07 fails.
def test_c11_an_optional_if_match_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h07()
    with _operation(_editable()) as operation:
        others, named = _without_header(operation, "If-Match")
        optional = {**_inline(named[0], reader.PATHS), "required": False}
        operation["parameters"] = [*others, optional]
    _refused("H07", h07, "the PATCH takes If-Match as optional")


# C12 — the E row without the 412: H07 fails.
def test_c12_an_editable_row_without_its_412_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h07()
    with _operation(_editable()) as operation:
        del operation["responses"][_status(operation, "412")]
    _refused("H07", h07, "the PATCH documents no 412")


# C13 — the CSRF 403 removed from one unsafe operation (the logout): H08 fails.
def test_c13_an_unsafe_operation_without_its_csrf_403_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h08()
    row = _row(lambda item: "AS-ID-04" in item["serves"])
    with _operation(row) as operation:
        del operation["responses"][_status(operation, "403")]
    _refused("H08", h08, f"{row['operation_id']} documents no 403")


# C14 — `secret` added to the list's item schema: H10 fails.
def test_c14_a_secret_in_the_lists_items_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    path = _create()["path"]
    with _operation(_row(lambda r: r["method"] == "GET" and r["path"] == path)) as operation:
        page = _schema(_answer(operation, "200"))
        item = _holders(page, "items")[0]["items"]["items"]
        properties = item.setdefault("properties", {})
        assert "secret" not in properties, f"H10 claim: the item holds secret: {properties}"
        properties["secret"] = {"type": "string", reader.MARKER: "D"}
    _refused("H10", h10, "the list's item schema holds secret")


# C15 — minItems removed from project_scope, an empty scope then validating: H10 fails.
def test_c15_a_scope_that_may_be_empty_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    with _operation(_create()) as operation:
        for properties in _holders(_request(operation), "project_scope"):
            scope = properties["project_scope"]
            empty = jsonschema.Draft202012Validator(scope).is_valid([])
            assert not empty, f"H10 claim: [] validates before the claim, returned {scope}"
            for _, _, mapping in _walk(scope, reader.PATHS, ""):
                mapping.pop("minItems", None)
            empty = jsonschema.Draft202012Validator(scope).is_valid([])
            assert empty, f"H10 claim: [] is expected to validate now, returned {scope}"
    _refused("H10", h10, "the request's project_scope may be empty")


# C16 — default turned to true on decision_scope: H10 fails.
def test_c16_a_decision_scope_on_by_default_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    with _operation(_create()) as operation:
        for properties in _holders(_request(operation), "decision_scope"):
            scope = properties["decision_scope"]
            assert scope["default"] is False, f"H10 claim: the default was {scope['default']!r}"
            scope["default"] = True
    _refused("H10", h10, "decision_scope in the request defaults to true")


# C17 — `role` removed from a project claim: H11 fails.
def test_c17_a_project_claim_without_its_role_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h11()
    with _operation(_mint()) as operation:
        body = _schema(_answer(operation, "200"))
        for claim in _holders(body, "projects"):
            for properties in _holders(claim["projects"], "role"):
                del properties["role"]
            for _, _, mapping in _walk(claim["projects"], reader.PATHS, ""):
                if "required" in mapping:
                    mapping["required"] = [name for name in mapping["required"] if name != "role"]
    _refused("H11", h11, "a project claim holds no role")


# C18 — an example whose `code` is not registered: H13 fails.
def test_c18_an_example_with_an_unregistered_code_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h13()
    file = _example("code")
    code = "no_such_code"
    registered = load(reader.CORE)["ProblemCode"]["enum"]
    assert code not in registered, f"H13 claim: {code} is registered, returned {registered}"
    with _editing(file) as document:
        document["value"]["code"] = code
    _refused("H13", h13, f"{file.name} holds the code {code}")


# C19 — an example file for an operation that does not exist: H13 fails.
def test_c19_an_example_for_no_operation_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h13()
    stray = reader.EXAMPLES / "identity_noSuchOperation.200.yaml"
    known = [operation.get("operationId") for _, _, operation in operations()]
    assert "identity_noSuchOperation" not in known, f"H13 claim: it exists, returned {known}"
    shutil.copyfile(_example_files()[0], _inside(stray))
    _refused("H13", h13, f"{stray.name} names no operation")


# C20 — AS-ID-06 on a file (one more file, so that the seven all keep theirs): H14 fails.
def test_c20_an_eighth_scenario_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h14()
    document = load(_example_files()[0])
    document["x-kroker-scenario"] = "AS-ID-06"
    assert "AS-ID-06" not in reader.SCENARIOS, f"H14 claim: returned {sorted(reader.SCENARIOS)}"
    _save(reader.EXAMPLES / "identity_getMe.eighth.yaml", document)
    _refused("H14", h14, "one more file names AS-ID-06")


# C21 — one of the seven with no file: H14 fails.
def test_c21_a_scenario_with_no_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h14()
    lost = max(reader.SCENARIOS)
    tagged = [file for file in _example_files() if load(file).get("x-kroker-scenario") == lost]
    assert tagged, f"H14 claim: no file names {lost}, returned {tagged}"
    for file in tagged:
        _inside(file).unlink()
    _refused("H14", h14, f"no file names {lost}")


# C22 — the PAT's `name` marked B: H15 fails.
def test_c22_the_tokens_name_marked_b_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    with _operation(_create()) as operation:
        for properties in _holders(_request(operation), "name"):
            name = properties["name"]
            assert name[reader.MARKER] != "B", f"H15 claim: it was B already, returned {name}"
            name[reader.MARKER] = "B"
    _refused("H15", h15, "the PAT's name in the create's request is marked B")


# C23 — the class removed from the `Me` project entry's description: H15 fails.
def test_c23_the_description_without_its_class_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    found = _me_description()
    assert found, f"H15 claim: no description of a Me project, returned {found}"
    file, pointer = found
    with _editing(file) as document:
        node: Any = document
        for part in [item for item in pointer.split("/") if item]:
            child = _child(node, _key(part))
            assert child, f"H15 claim: no {part} at {pointer}, returned {node!r}"
            node = child[1]
        removed = node.pop(reader.MARKER)
        assert removed == "B", f"H15 claim: the description's class was {removed!r}"
    _refused("H15", h15, "the Me project's description has no class")


# C24 — a schema restating ProjectRef's fields beside the `$ref`, which stays: H16 fails.
def test_c24_project_ref_restated_beside_its_reference_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h16()
    me = _me()
    answer = response(_index(operations())[(me["method"], me["path"])], "200")
    chosen = _media(answer)
    assert chosen, f"H16 claim: GET /me's 200 has no content, returned {answer}"
    keys = [me["path"], me["method"].lower(), "responses", "200", "content", chosen[0], "schema"]
    keys += ["properties", "projects", "items", "properties"]
    found = _descend(load(reader.PATHS), reader.PATHS, "", keys)
    assert found, f"H16 claim: no properties of a Me project, returned {found}"
    _, file, pointer = found
    fields = load(reader.CORE)["ProjectRef"]["properties"]
    with _editing(file) as document:
        node: Any = document
        for part in [item for item in pointer.split("/") if item]:
            child = _child(node, _key(part))
            assert child, f"H16 claim: no {part} at {pointer}, returned {node!r}"
            node = child[1]
        assert "restated" not in node, f"H16 claim: the name is taken, returned {node}"
        copied = {name: {"type": "string", reader.MARKER: "D"} for name in fields}
        node["restated"] = {"type": "object", "properties": copied}
    _refused("H16", h16, f"a schema restates ProjectRef's {sorted(fields)} beside the $ref")
