"""The data plane's Brain, the refusals: what the happy rows must not let pass (T064).

Complements `test_brain.py` (the reader and H01 to H06) and `test_brain_documents.py` (H07 to
H13). This file pins C01 to C12 of Part D of `.workspace/tmp/2026-12-09-p7-T064-contract.md`,
written by qa-chaos. Each row copies what the named happy rows read under `tmp_path` (the data
plane's root, path files, schemas and examples, the control plane's documents, the inventory's
directory and the oracle), redirects the three modules' path constants and readers to that copy,
first shows that the happy rows it names pass, then puts one claim on the copy and requires those
rows to fail. A row of two breaks puts each alone on the restored copy, its own rows failing, then
both together, every named row failing. C08 puts its one break alone for each row. A change is
written only into the copy's data plane or its Brain examples. The tree holds none of the Brain's
documents today: at RED the named rows fail on the copy as it stands, and no stand-in is written.
The tree's files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_brain as reader
from tests.contracts import test_brain_documents as documents
from tests.contracts import test_data_plane as plane
from tests.contracts.test_brain import _locate, brain_operations, deref, load
from tests.contracts.test_brain import (
    test_h01_the_nine_items_are_full_and_the_ten_equal_the_inventory as h01,
)
from tests.contracts.test_brain import (
    test_h02_each_operation_declares_what_the_conventions_require as h02,
)
from tests.contracts.test_brain import test_h03_the_marks_are_the_cells_own_and_no_other as h03
from tests.contracts.test_brain import test_h04_the_paths_and_queries_are_the_inventorys as h04
from tests.contracts.test_brain import (
    test_h05_every_operation_documents_a_401_and_none_is_public as h05,
)
from tests.contracts.test_brain import test_h06_the_permissions_are_the_rows_and_oracle_keys as h06
from tests.contracts.test_brain_documents import test_h07_the_response_sets_are_the_d8_table as h07
from tests.contracts.test_brain_documents import (
    test_h09_the_entities_carry_their_members_and_their_refs as h09,
)
from tests.contracts.test_brain_documents import (
    test_h10_the_examples_are_referenced_named_and_one_per_code as h10,
)
from tests.contracts.test_brain_documents import (
    test_h11_each_of_the_eight_scenarios_stands_on_its_one_file as h11,
)
from tests.contracts.test_brain_documents import (
    test_h12_the_marks_have_their_own_shapes_and_the_404_is_on_all_ten as h12,
)
from tests.contracts.test_brain_documents import (
    test_h13_the_examples_hold_the_contracts_own_words as h13,
)

Row = Callable[[], object]
Part = tuple[str, Callable[[], None], tuple[str, ...]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]

DOCUMENTS = "brain_listDocuments"
DOCUMENT = "brain_getDocument"
UPDATE = "brain_updateDocument"
REVERT = "brain_revertVersion"
REQUEST = "brain_requestRevert"
EDITS = "brain_listRecentEdits"
QUARANTINE = "brain_listQuarantine"
DECIDE = "brain_decideQuarantine"
EDITS_PATH = "/brain/edits"
QUARANTINE_PATH = "/brain/quarantine"
DOCUMENT_PATH = "/brain/documents/{doc_id}"
RENAMED_PATH = "/brain/documents/{document_id}"
PRINCIPAL = "x-kroker-principal"
PERMISSION = "x-kroker-permission"
PARITY = "x-kroker-parity"
SCENARIO = "x-kroker-scenario"
JSON = "application/json"
PROBLEM = "application/problem+json"

# What the happy rows read: four directories and the oracle.
TREES = (
    "api/data-plane",
    "api/examples/data-plane",
    "api/control-plane",
    ".specify/specs/027-p7-console",
)
ORACLE = "api/permissions.yaml"
MODULES = (reader, documents, plane)
CONSTANTS = (
    "ROOT",
    "DATA",
    "OPENAPI",
    "PATH_FILE",
    "PATHS_DIR",
    "SCHEMAS",
    "EXAMPLES",
    "CORE",
    "CONTROL_PATHS",
    "INVENTORY",
    "PERMISSIONS",
)
# The reader's functions whose `root` is a default, bound to the tree when the module loaded.
ROOTED = ("inventory_rows", "_root_refs", "brain_items", "brain_operations")


def _copied(root: Path, path: Path) -> Path:
    """`_at` once every path constant already names the copy: the path as it is."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy what the rows read under `tmp_path`, and point the three modules at the copy. A
    directory the tree does not hold is not made: no stand-in. Each path constant is set on every
    module that binds it, to the copy of its own value there. The reader's walks take the copy by
    their `root` default, set on the function object, so every importer's name reaches it; the
    data plane's `_permissions`, which the reader borrows, reads through its module's `_at`."""
    tree = reader.ROOT
    root = (tmp_path / "tree").resolve()
    for name in TREES:
        if (tree / name).is_dir():
            shutil.copytree(tree / name, root / name)
    (root / ORACLE).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tree / ORACLE, root / ORACLE)
    for module in MODULES:
        for name in CONSTANTS:
            if hasattr(module, name):
                there = root / getattr(module, name).relative_to(tree)
                monkeypatch.setattr(module, name, there)
    for name in ROOTED:
        monkeypatch.setattr(getattr(reader, name), "__defaults__", (root,))
    monkeypatch.setattr(plane, "_at", _copied)


def _refused(name: str, row: Row, claim: str) -> None:
    """The happy row must now fail; a return is reported with the row and the claim."""
    with pytest.raises(AssertionError):
        returned = row()
        pytest.fail(f"{name} is expected to fail where {claim}; it returned {returned!r}")


@contextmanager
def _claimed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, claim: str, **rows: Row
) -> Iterator[None]:
    """The shape of a row of one break: the copy, each named row passing on it (the premise), the
    body's one claim, then each named row failing."""
    _room(tmp_path, monkeypatch)
    for row in rows.values():
        row()
    yield
    for name, row in rows.items():
        _refused(name, row, claim)


def _held() -> dict[Path, bytes]:
    """The bytes of every file a break writes: the root, the path file, schemas and examples."""
    files = [
        reader.OPENAPI,
        reader.PATH_FILE,
        *reader.SCHEMAS.rglob("*.yaml"),
        *reader.EXAMPLES.rglob("*.yaml"),
    ]
    return {file: file.read_bytes() for file in files}


def _restore(held: dict[Path, bytes]) -> None:
    for file, content in held.items():
        file.write_bytes(content)


def _claimed_each(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parts: tuple[Part, ...], **rows: Row
) -> None:
    """The shape of a row of several breaks: the premise once; each break alone on the restored
    copy, the rows it names failing on it; then every break together, every named row failing."""
    _room(tmp_path, monkeypatch)
    for row in rows.values():
        row()
    held = _held()
    for claim, apply, names in parts:
        apply()
        for name in names:
            _refused(name, rows[name], claim)
        _restore(held)
    for _, apply, _ in parts:
        apply()
    together = "; ".join(claim for claim, _, _ in parts)
    for name, row in rows.items():
        _refused(name, row, together)


def _claimed_paired(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *pairs: Pair) -> None:
    """The shape of a row whose rows each have a claim of their own: every named row passing on
    the copy first, then each break alone on the restored copy, its own row failing."""
    _room(tmp_path, monkeypatch)
    for _, _, _, row in pairs:
        row()
    held = _held()
    for claim, apply, name, row in pairs:
        apply()
        _refused(name, row, claim)
        _restore(held)


def _get(node: Any, key: str) -> Any:
    """The child under `key` of a list, or of a mapping whose keys may be numbers; else None."""
    if isinstance(node, list):
        return node[int(key)]
    return next((value for name, value in node.items() if str(name) == key), None)


def _spot(file: Path, *keys: str) -> Spot:
    """Where `keys` lead from `file`, every `$ref` on the way and at the end followed."""
    node: Any = load(file)
    trail: list[str] = []
    pending = list(keys)
    while True:
        while isinstance(node, dict) and "$ref" in node:
            node, file, pointer = _locate(node["$ref"], file)
            parts = [part for part in pointer.split("/") if part]
            trail = [part.replace("~1", "/").replace("~0", "~") for part in parts]
        if not pending:
            return file, tuple(trail)
        key = pending.pop(0)
        node = _get(node, key)
        assert node is not None, f"claim: {file.name} holds nothing under {key!r} at {trail}"
        trail.append(key)


def _write(file: Path, document: Any) -> None:
    """Write a changed document back, and only into the copy's data plane or Brain examples."""
    copy = (reader.DATA.resolve(), reader.EXAMPLES.resolve())
    assert any(file.resolve().is_relative_to(home) for home in copy), f"claim: {file} is not ours"
    file.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), "utf-8")


@contextmanager
def _edit(file: Path, *keys: str) -> Iterator[Any]:
    """The node `keys` lead to, `$ref`s followed; what the body does to it is written back."""
    where, trail = _spot(file, *keys)
    document = load(where)
    node: Any = document
    for key in trail:
        node = _get(node, key)
    yield node
    _write(where, document)


def _where(oid: str) -> tuple[str, str]:
    """The path and the method under which the operation `oid` stands."""
    found = [
        (path, method) for method, path, op, _ in brain_operations() if op.get("operationId") == oid
    ]
    assert len(found) == 1, f"claim: {oid} stands {len(found)} times on the copy"
    path, method = found[0]
    return path, method.lower()


@contextmanager
def _operation(oid: str) -> Iterator[dict[str, Any]]:
    """One of the ten operations, in the path file, to change."""
    with _edit(reader.OPENAPI, "paths", *_where(oid)) as node:
        yield node


def _mark(oid: str, key: str, value: Any) -> None:
    with _operation(oid) as node:
        node[key] = value


def _status(responses: dict[Any, Any], status: str) -> Any:
    """The key under which `responses` holds `status` (a YAML 200 key is a number), or None."""
    return next((held for held in responses if str(held) == status), None)


def _unanswered(oid: str, status: str) -> None:
    """Remove the response `status` from the operation."""
    with _operation(oid) as node:
        key = _status(node["responses"], status)
        assert key is not None, f"claim: {oid} documents no {status} to remove"
        del node["responses"][key]


def _unheaded(oid: str, header: str, kept: str) -> None:
    """Remove the request header `header` from the operation, its `kept` refusal standing."""
    with _operation(oid) as node:
        file, _ = _spot(reader.OPENAPI, "paths", *_where(oid))
        parameters = node["parameters"]
        found = [
            at
            for at, parameter in enumerate(parameters)
            if deref(parameter, file).get("in") == "header"
            and deref(parameter, file).get("name") == header
        ]
        assert found, f"claim: {oid} takes no {header} header to remove"
        del parameters[found[0]]
        assert _status(node["responses"], kept) is not None, f"claim: {oid} documents no {kept}"


def _emptied() -> None:
    """The recent edits' item emptied in the path file, `/brain/edits: {}`."""
    file, trail = _spot(reader.OPENAPI, "paths", EDITS_PATH)
    document = load(file)
    document[trail[0]] = {}
    _write(file, document)


def _moved() -> None:
    """Set the recent edits' get on the quarantine list's item, whose `post` is free."""
    path, method = _where(EDITS)
    with _operation(EDITS) as node:
        operation = deepcopy(node)
    with _edit(reader.OPENAPI, "paths", path) as item:
        del item[method]
    with _edit(reader.OPENAPI, "paths", QUARANTINE_PATH) as item:
        assert "post" not in item, "claim: the quarantine's item already holds a post"
        item["post"] = operation


def _unprincipled() -> None:
    """The version revert's `x-kroker-principal: person` removed, its 403 kept."""
    with _operation(REVERT) as node:
        assert node.pop(PRINCIPAL, None) == "person", "claim: the revert is not person-only"
        assert _status(node["responses"], "403") is not None, "claim: the revert documents no 403"


def _paritied() -> None:
    """An `x-kroker-parity` line added to the documents list."""
    with _operation(DOCUMENTS) as node:
        assert PARITY not in node, "claim: the documents list already carries x-kroker-parity"
        node[PARITY] = "/brain/spaces/{space}/documents"


def _renamed() -> None:
    """The document's path set with `{document_id}` for `{doc_id}`: the path file's key, the
    root's key and its `$ref`. The parameters' declarations are left as they are."""
    file, trail = _spot(reader.OPENAPI, "paths", DOCUMENT_PATH)
    assert trail == (DOCUMENT_PATH,), f"claim: the document's item stands at {trail}"
    items = load(file)
    renamed = {RENAMED_PATH if key == DOCUMENT_PATH else key: item for key, item in items.items()}
    _write(file, renamed)
    root = load(reader.OPENAPI)
    paths: dict[str, Any] = {}
    for key, item in root["paths"].items():
        if key == DOCUMENT_PATH:
            ref = item["$ref"].replace("{doc_id}", "{document_id}")
            paths[RENAMED_PATH] = {"$ref": ref}
        else:
            paths[key] = item
    root["paths"] = paths
    _write(reader.OPENAPI, root)


def _stale_document() -> None:
    """A 412 added to the document's GET: the update's own 412, its `$ref`s from the same file."""
    with _operation(UPDATE) as node:
        stale = deepcopy(node["responses"][_status(node["responses"], "412")])
    assert _where(UPDATE)[0] == _where(DOCUMENT)[0], "claim: the GET and the PUT are not one item"
    with _operation(DOCUMENT) as node:
        assert _status(node["responses"], "412") is None, "claim: the GET documents a 412"
        node["responses"]["412"] = stale


def _inlined() -> None:
    """The request's 202 schema spelled as an inline object, the core's `DecisionRef` gone."""
    with _operation(REQUEST) as node:
        media = node["responses"][_status(node["responses"], "202")]["content"][JSON]
        assert "$ref" in media["schema"], "claim: the request's 202 is not a $ref"
        media["schema"] = {
            "type": "object",
            "properties": {"id": {"type": "string"}, "kind": {"type": "string"}},
        }


def _rekinded() -> None:
    """The kind the request's 202 shows, in its `ok` example, set to `clarify`."""
    with _edit(reader.EXAMPLES / f"{REQUEST}.ok.yaml", "value") as value:
        assert value.get("kind") == "brain.revert_protected", "claim: the ok shows another kind"
        value["kind"] = "clarify"


def _shown_code(oid: str, status: str, code: str) -> None:
    """Give the first example of the operation's response `status` the code `code`."""
    path, method = _where(oid)
    keys = ("paths", path, method, "responses", status, "content", PROBLEM, "examples")
    file, trail = _spot(reader.OPENAPI, *keys)
    node: Any = load(file)
    for key in trail:
        node = _get(node, key)
    with _edit(reader.OPENAPI, *keys, str(next(iter(node))), "value") as value:
        value["code"] = code


def _scenario(name: str, scenario: str) -> None:
    """Set `x-kroker-scenario` on a Brain example file that carries none."""
    file = reader.EXAMPLES / name
    assert file.is_file(), f"claim: api/examples/data-plane/brain/{name} is absent"
    with _edit(file) as document:
        assert SCENARIO not in document, f"claim: {name} already names a scenario"
        document[SCENARIO] = scenario


# C01 — a path item emptied, `/brain/edits: {}`: H01, H06, H10 fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {"H01": h01, "H06": h06, "H10": h10}
    with _claimed(tmp_path, monkeypatch, "the recent edits' item is empty", **rows):
        _emptied()


# C02 — `brain_listRecentEdits` set under `/brain/quarantine`: H01 fails.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the recent edits stand on the quarantine's item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01):
        _moved()


# C03 — `x-kroker-principal: person` removed from the version revert, its 403 kept: H03 fails.
def test_c03_principal_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the version revert is not person-only and still documents a 403"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03):
        _unprincipled()


# C04 — an `x-kroker-parity` line added to a read, the documents list's: H03 fails.
def test_c04_parity_on_a_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the documents list carries x-kroker-parity"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03):
        _paritied()


# C05 — `{doc_id}` of the document's path set as `{document_id}`: H01, H04 fail.
def test_c05_path_parameter_renamed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the document's path spells {document_id}"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01, H04=h04):
        _renamed()


# C06 — the permission swapped: `audit.read`, another domain's key of `permissions:`, set on the
# update: H02, H06 fail.
def test_c06_permission_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the update holds audit.read"
    with _claimed(tmp_path, monkeypatch, claim, H02=h02, H06=h06):
        _mark(UPDATE, PERMISSION, "audit.read")


# C07 — the `Idempotency-Key` removed from the decide, its 409 kept: H03, H12 fail.
def test_c07_idempotency_key_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the decide takes no Idempotency-Key and still documents a 409"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03, H12=h12):
        _unheaded(DECIDE, "Idempotency-Key", "409")


# C08 — an operation without its 401, the quarantine list's: H05, H07 fail. One break, put alone
# for each row, each row on its own claim.
def test_c08_unauthenticated_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(QUARANTINE, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the quarantine list is authenticated with no 401", removed, "H05", h05),
        ("the quarantine list's response set holds no 401", removed, "H07", h07),
    )


# C09 — an example with the unregistered code `not_a_route`; a 404 example whose code is
# `not_a_person`: H10 fails.
def test_c09_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "an example's code is not_a_route",
            lambda: _shown_code(DOCUMENTS, "401", "not_a_route"),
            ("H10",),
        ),
        (
            "a 404 example's code is not_a_person",
            lambda: _shown_code(DOCUMENT, "404", "not_a_person"),
            ("H10",),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H10=h10)


# C10 — a scenario of another task, AS-LAB-01 (T065's own), set on a file of this task's;
# AS-BRN-01 set on a second file of this task's: H11 fails.
def test_c10_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "a file of this task's names AS-LAB-01",
            lambda: _scenario(f"{DOCUMENT}.ok.yaml", "AS-LAB-01"),
            ("H11",),
        ),
        (
            "a second file names AS-BRN-01",
            lambda: _scenario(f"{DECIDE}.ok.yaml", "AS-BRN-01"),
            ("H11",),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H11=h11)


# C11 — `If-Match` removed from the update, its 412 kept; a 412 added to the document's GET:
# H03, H07, H12 fail. The If-Match alone fails H03 and H12, the 412 alone H07.
def test_c11_if_match_removed_or_stale_added(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parts: tuple[Part, ...] = (
        (
            "the update takes no If-Match and still documents a 412",
            lambda: _unheaded(UPDATE, "If-Match", "412"),
            ("H03", "H12"),
        ),
        ("the document's GET documents a 412", _stale_document, ("H07",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H03=h03, H07=h07, H12=h12)


# C12 — the request's 2xx made an inline object, `DecisionRef` no longer `$ref`'d; its `kind` set
# to `clarify`: H09, H13 fail, the inline object H09's and the kind H13's.
def test_c12_decision_ref_inlined_or_rekinded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parts: tuple[Part, ...] = (
        ("the request's 202 is an inline object", _inlined, ("H09",)),
        ("the request's kind is clarify", _rekinded, ("H13",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H09=h09, H13=h13)
