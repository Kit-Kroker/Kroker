"""The automations domain's documents, the refusals: what the happy rows must not let pass (T059).

Complements `test_automations.py` (the reader and H01 to H09) and `test_automations_documents.py`
(H10 to H16). This file pins C01 to C12 of Part D of `.workspace/tmp/2026-12-06-p7-T059-
contract.md`, written by qa-chaos. Each row copies what the named happy rows read under `tmp_path`
(the control plane's documents and examples, the oracle, the spec's directory), redirects the
reader's path constants and `_at` to that copy, first shows that the happy rows it names pass, then
puts one claim on the copy and requires those rows to fail. A row of two breaks puts them one at a
time, the copy restored between them. C04, C05, C08, C09 and C12 pair each break with the rows
that can read it. A change to the path file rewrites the changed item's block alone, and only a
block of the domain's six items. C10 to C12 break the copy's automations schemas and examples as
the tree holds them, and the tree holds none today: at RED the named rows fail on the copy as it
stands. The tree's files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_automations as reader
from tests.contracts import test_automations_documents as documents
from tests.contracts.test_automations import _example_files, _key, _locate, deref, load
from tests.contracts.test_automations import (
    test_h01_the_six_items_are_full_and_the_ten_equal_the_inventory as h01,
)
from tests.contracts.test_automations import (
    test_h02_each_operation_declares_what_the_conventions_require as h02,
)
from tests.contracts.test_automations import (
    test_h03_the_marks_are_the_inventory_rows_and_no_parity as h03,
)
from tests.contracts.test_automations import (
    test_h04_the_idempotent_rows_take_the_key_and_document_a_conflict as h04,
)
from tests.contracts.test_automations import (
    test_h05_the_editable_rows_take_if_match_and_document_a_stale_write as h05,
)
from tests.contracts.test_automations import (
    test_h06_the_person_only_row_admits_no_other_principal as h06,
)
from tests.contracts.test_automations import (
    test_h07_every_unsafe_operation_admits_csrf_rejected as h07,
)
from tests.contracts.test_automations import (
    test_h08_every_operation_documents_a_401_and_none_is_public as h08,
)
from tests.contracts.test_automations import (
    test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key as h09,
)
from tests.contracts.test_automations_documents import (
    test_h10_the_response_sets_are_the_d8_table as h10,
)
from tests.contracts.test_automations_documents import (
    test_h12_the_entities_carry_their_fields_and_the_classes_are_b_or_d as h12,
)
from tests.contracts.test_automations_documents import (
    test_h13_the_examples_are_referenced_named_and_one_per_code as h13,
)
from tests.contracts.test_automations_documents import (
    test_h14_each_of_the_seven_scenarios_stands_on_its_one_file as h14,
)
from tests.contracts.test_automations_documents import (
    test_h16_the_examples_hold_the_contracts_own_words as h16,
)

Row = Callable[[], object]
Break = tuple[str, Callable[[], None]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]
Operation = tuple[str, str]

AUTOMATIONS_PATH = "/automations"
TEMPLATES_PATH = "/automation-templates"
ONE_PATH = "/automations/{automation_id}"
GOLIVE_PATH = "/automations/{automation_id}/go-live"
RUNS_PATH = "/automations/{automation_id}/runs"
TEMPLATES = (TEMPLATES_PATH, "get")
CREATE = (AUTOMATIONS_PATH, "post")
GET = (ONE_PATH, "get")
UPDATE = (ONE_PATH, "patch")
DELETE = (ONE_PATH, "delete")
GO_LIVE = (GOLIVE_PATH, "post")
RUN_NOW = (RUNS_PATH, "post")
KEY = "Idempotency-Key"
MATCH = "If-Match"
PRINCIPAL = "x-kroker-principal"
PERMISSION = "x-kroker-permission"
SCENARIO = "x-kroker-scenario"
PROBLEM = "application/problem+json"

# What the happy rows read: three directories and the oracle.
TREES = ("api/control-plane", "api/examples/control-plane", ".specify/specs/027-p7-console")
FILES = ("api/permissions.yaml",)
CONSTANTS = ("PATHS", "SCHEMAS", "EXAMPLES", "CORE", "INVENTORY", "PERMISSIONS", "OPENAPI")


def _copied(root: Path, path: Path) -> Path:
    """`_at` once every path constant already names the copy: the path as it is."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy what the rows read under `tmp_path`, and point both happy modules at the copy. A
    directory the tree does not hold is not made: no stand-in."""
    tree = reader.ROOT
    root = (tmp_path / "tree").resolve()
    for name in TREES:
        shutil.copytree(tree / name, root / name)
    for name in FILES:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tree / name, root / name)
    for name in CONSTANTS:
        monkeypatch.setattr(reader, name, root / getattr(reader, name).relative_to(tree))
    # `_at` is the one redirected name the documents module also binds by name.
    for module in (reader, documents):
        monkeypatch.setattr(module, "_at", _copied)
    # The documents module binds two more paths at import, the work's `RunCard` and the pages'
    # target files: each names the tree's file, which a `$ref` read on the copy never resolves to.
    monkeypatch.setattr(documents, "RUNCARD", root / documents.RUNCARD.relative_to(tree))
    pages = {
        name: (root / target.relative_to(tree), pointer)
        for name, (target, pointer) in documents.PAGES.items()
    }
    monkeypatch.setattr(documents, "PAGES", pages)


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
    """The bytes of every file a break writes: the path file, the schemas and the examples."""
    files = [reader.PATHS, *reader.SCHEMAS.glob("*.yaml"), *_example_files(reader.ROOT)]
    return {file: file.read_bytes() for file in files}


def _restore(held: dict[Path, bytes]) -> None:
    for file, content in held.items():
        file.write_bytes(content)


def _claimed_each(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, breaks: tuple[Break, ...], **rows: Row
) -> None:
    """The shape of a row of several breaks: the premise once, then each break alone on the
    restored copy, with each named row failing on it."""
    _room(tmp_path, monkeypatch)
    for row in rows.values():
        row()
    held = _held()
    for claim, apply in breaks:
        apply()
        for name, row in rows.items():
            _refused(name, row, claim)
        _restore(held)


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
            trail = [_key(part) for part in pointer.split("/") if part]
        if not pending:
            return file, tuple(trail)
        key = pending.pop(0)
        node = _get(node, key)
        assert node is not None, f"claim: {file.name} holds nothing under {key!r} at {trail}"
        trail.append(key)


def _dumped(document: Any) -> str:
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True)


def _blocks(text: str) -> tuple[str, dict[str, str]]:
    """The path file's text as what stands before its first key, and each top key's own block."""
    lines = text.splitlines(keepends=True)
    starts = [at for at, line in enumerate(lines) if line[:1] not in ("", " ", "#", "\n", "\r")]
    ends = [*starts[1:], len(lines)]
    blocks: dict[str, str] = {}
    for start, end in zip(starts, ends, strict=True):
        block = "".join(lines[start:end])
        blocks[str(next(iter(yaml.safe_load(block))))] = block
    return "".join(lines[: starts[0]]), blocks


def _write_paths(document: dict[str, Any]) -> None:
    """Rewrite the changed items' blocks of the path file and no other byte of it."""
    head, blocks = _blocks(reader.PATHS.read_text("utf-8"))
    held = load(reader.PATHS)
    assert list(blocks) == list(held), "claim: the path file's blocks are not its keys"
    for path, item in document.items():
        if item != held[path]:
            assert path in reader.SIX, f"claim: {path} is not one of the automations items"
            blocks[path] = _dumped({path: item})
    reader.PATHS.write_text(head + "".join(blocks.values()), "utf-8")


def _write(file: Path, document: Any) -> None:
    if file.resolve() == reader.PATHS:
        _write_paths(document)
    else:
        file.write_text(_dumped(document), "utf-8")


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


@contextmanager
def _operation(operation: Operation) -> Iterator[dict[str, Any]]:
    """One of the automations' operations, to change."""
    with _edit(reader.PATHS, *operation) as node:
        yield node


def _mark(operation: Operation, key: str, value: Any) -> None:
    with _operation(operation) as node:
        node[key] = value


def _unmark(operation: Operation, key: str) -> None:
    with _operation(operation) as node:
        del node[key]


def _parameter(parameters: list[Any], name: str) -> int:
    """Where in `parameters` the header `name` stands, a `$ref` followed to read it."""
    found = [at for at, p in enumerate(parameters) if deref(p, reader.PATHS).get("name") == name]
    assert found, f"claim: no parameter {name} to change"
    return found[0]


def _optional(operation: Operation, name: str) -> None:
    """Make the header optional on this operation alone: a sibling wins over a `$ref`'s target."""
    with _operation(operation) as node:
        parameters = node["parameters"]
        at = _parameter(parameters, name)
        parameters[at] = {**parameters[at], "required": False}


def _headerless(operation: Operation, name: str) -> None:
    with _operation(operation) as node:
        del node["parameters"][_parameter(node["parameters"], name)]


def _unanswered(operation: Operation, status: str) -> None:
    """Remove the response `status` from the operation."""
    with _operation(operation) as node:
        responses = node["responses"]
        key = next((held for held in responses if str(held) == status), None)
        assert key is not None, f"claim: no {status} to remove"
        del responses[key]


def _empty_item() -> None:
    document = load(reader.PATHS)
    document[TEMPLATES_PATH] = {}
    _write_paths(document)


def _move_create() -> None:
    """Set the create on the templates' item, whose `post` is free: all ten operations stay."""
    document = load(reader.PATHS)
    assert "post" not in document[TEMPLATES_PATH], "claim: the templates' item already holds a post"
    document[TEMPLATES_PATH]["post"] = document[AUTOMATIONS_PATH].pop("post")
    _write_paths(document)


def _guarded_run_now() -> None:
    """Give the run-now a required `If-Match` and a 412 `stale_if_match`: an E row invented whole,
    the update's own form."""
    with _operation(RUN_NOW) as node:
        parameters = node["parameters"]
        held = [deref(p, reader.PATHS).get("name") for p in parameters]
        assert MATCH not in held, "claim: the run-now already takes If-Match"
        assert "412" not in {str(status) for status in node["responses"]}, (
            "claim: the run-now already documents a 412"
        )
        schema = {"type": "string", reader.MARKER: "D"}
        parameters.append({"name": MATCH, "in": "header", "required": True, "schema": schema})
        carrier = "../components/schemas/automations/Problem412StaleIfMatch.yaml"
        value = {
            "type": "about:blank",
            "title": "Precondition Failed",
            "status": 412,
            "code": "stale_if_match",
        }
        node["responses"]["412"] = {
            "description": "Stale write - the If-Match ETag is not current (stale_if_match).",
            "content": {
                PROBLEM: {
                    "schema": {"$ref": f"{carrier}#/Problem412StaleIfMatch"},
                    "examples": {"stale-if-match-412": {"value": value}},
                }
            },
        }


def _swap_permissions() -> None:
    """The count change: `automation.edit` set on the run-now alone, replacing `automation.run`;
    nothing is given away, so the counts per permission move."""
    _mark(RUN_NOW, PERMISSION, "automation.edit")


def _pinned_forbidden() -> None:
    """Pin the schema of the delete's 403 to `scope_missing` alone: the code `csrf_rejected` is no
    longer admitted, and the 403 still stands."""
    with _operation(DELETE) as node:
        responses = node["responses"]
        key = next((held for held in responses if str(held) == "403"), None)
        assert key is not None, "claim: the delete documents no 403 to pin"
        pinned = {
            "type": "object",
            "properties": {"status": {"const": 403}, "code": {"const": "scope_missing"}},
        }
        responses[key]["content"][PROBLEM]["schema"] = pinned


@contextmanager
def _example(name: str) -> Iterator[dict[str, Any]]:
    """The example file `name` of the automations examples directory, to change."""
    with _edit(reader.EXAMPLES / name) as document:
        yield document


def _shown_code(operation: Operation, status: str, code: str) -> None:
    """Give the first example of the operation's response `status` the code `code`."""
    keys = (*operation, "responses", status, "content", PROBLEM, "examples")
    file, trail = _spot(reader.PATHS, *keys)
    node: Any = load(file)
    for key in trail:
        node = _get(node, key)
    with _edit(reader.PATHS, *keys, next(iter(node)), "value") as value:
        value["code"] = code


def _scenario(name: str, scenario: str) -> None:
    """Set `x-kroker-scenario` on a file that carries none."""
    with _example(name) as document:
        assert SCENARIO not in document, f"claim: {name} already names a scenario"
        document[SCENARIO] = scenario


def _mappings(node: Any) -> Iterator[dict[str, Any]]:
    """Every mapping under `node`, the node included."""
    if isinstance(node, dict):
        yield node
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
    for child in children:
        yield from _mappings(child)


@contextmanager
def _property(schema: str, name: str) -> Iterator[dict[str, Any]]:
    """The `properties` mapping of the schema file `schema` that spells `name`, to change."""
    file = reader.SCHEMAS / f"{schema}.yaml"
    assert file.is_file(), f"claim: components/schemas/automations/{schema}.yaml is absent"
    document = load(file)
    found = [
        mapping["properties"]
        for mapping in _mappings(document)
        if isinstance(mapping.get("properties"), dict) and name in mapping["properties"]
    ]
    assert found, f"claim: {schema}.yaml spells no property {name}"
    yield found[0]
    _write(file, document)


def _retyped_run() -> None:
    """Spell the run-now's 200 as a shape of its own, in place of the `RunCard` `$ref`."""
    with _operation(RUN_NOW) as node:
        responses = node["responses"]
        key = next((held for held in responses if str(held) == "200"), None)
        assert key is not None, "claim: the run-now documents no 200 to retype"
        media = responses[key]["content"]["application/json"]
        assert "$ref" in media["schema"], "claim: the run-now's 200 is no $ref to retype"
        media["schema"] = {
            "type": "object",
            "required": ["id"],
            "properties": {"id": {"type": "string", "pattern": "^run_"}},
        }


def _class_d_name() -> None:
    """Mark the automation's `name` class D where `Automation.yaml` spells the property."""
    with _property("Automation", "name") as properties:
        properties["name"][reader.MARKER] = "D"


# C01 — an item of the six emptied, `/automation-templates: {}` (the ruling of turn 420): H01, H02,
# H08, H10, H13 fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {
        "H01": h01,
        "H02": h02,
        "H08": h08,
        "H10": h10,
        "H13": h13,
    }
    with _claimed(tmp_path, monkeypatch, "the templates' item is empty", **rows):
        _empty_item()


# C02 — `automations_createAutomation` set under `/automation-templates`: H01 fails.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the create stands on the templates' item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01):
        _move_create()


# C03 — `Idempotency-Key` made optional on the create; dropped from the go-live: H03, H04 fail.
def test_c03_key_optional_or_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("create takes the key as optional", lambda: _optional(CREATE, KEY)),
        ("go-live takes no key", lambda: _headerless(GO_LIVE, KEY)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h03, H04=h04)


# C04 — `x-kroker-principal` dropped from the go-live; set on the get: H03, H06 fail. Paired: the
# drop is H03's and H06's; the mark on the get is H03's alone, H06 reading the P rows only.
def test_c04_principal_dropped_or_added(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def dropped() -> None:
        _unmark(GO_LIVE, PRINCIPAL)

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("go-live carries no principal", dropped, "H03", h03),
        ("go-live is open to any principal", dropped, "H06", h06),
        ("the get is marked person-only", lambda: _mark(GET, PRINCIPAL, "person"), "H03", h03),
    )


# C05 — `If-Match` made optional on the update; the 412 removed: H03, H05, H10 fail. Paired: the
# optional header is H03's and H05's; the removed 412 is H05's and H10's, H03 reading no response.
def test_c05_if_match_optional_or_stale_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def optional() -> None:
        _optional(UPDATE, MATCH)

    def removed() -> None:
        _unanswered(UPDATE, "412")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("update takes If-Match as optional", optional, "H03", h03),
        ("update takes If-Match as optional", optional, "H05", h05),
        ("update documents no 412", removed, "H05", h05),
        ("update's response set holds no 412", removed, "H10", h10),
    )


# C06 — `If-Match` REQUIRED and a 412 set on the run-now, an E row invented (the ruling of turn
# 420): H03, H10 fail.
def test_c06_e_row_invented(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the run-now is a guarded write: If-Match and a 412"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03, H10=h10):
        _guarded_run_now()


# C07 — a permission count changed (the ruling of turn 420): `automation.edit` set on the run-now
# alone, replacing `automation.run`: H02, H09 fail.
def test_c07_permissions_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the run-now holds automation.edit and no row holds automation.run"
    with _claimed(tmp_path, monkeypatch, claim, H02=h02, H09=h09):
        _swap_permissions()


# C08 — the delete's 403 schema pinned to `scope_missing` alone AND the delete's 403 removed (the
# ruling of turn 420): H07, H10 fail. Paired: the pin is H07's alone, changing no response set; the
# removal is H07's and H10's.
def test_c08_csrf_admission_pinned_away(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(DELETE, "403")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("delete's 403 is pinned to scope_missing", _pinned_forbidden, "H07", h07),
        ("delete documents no 403 to admit csrf_rejected", removed, "H07", h07),
        ("delete's response set holds no 403", removed, "H10", h10),
    )


# C09 — the templates' 401 removed: H08, H10 fail. One break, put alone for each row.
def test_c09_unauthenticated_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(TEMPLATES, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the templates are authenticated with no 401", removed, "H08", h08),
        ("the templates' response set holds no 401", removed, "H10", h10),
    )


# C10 — an example with the unregistered code `not_a_role`; a 409 example whose code is
# `validation_failed` (the ruling of turn 420): H13 fails.
def test_c10_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("an example's code is not_a_role", lambda: _shown_code(CREATE, "422", "not_a_role")),
        (
            "a 409 example's code is validation_failed",
            lambda: _shown_code(RUN_NOW, "409", "validation_failed"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H13=h13)


# C11 — a scenario of another task, AS-EXIT2-01, set on a file; AS-AUT-04 set on a second file:
# H14 fails.
def test_c11_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        (
            "a file names AS-EXIT2-01",
            lambda: _scenario("automations_listAutomations.ok.yaml", "AS-EXIT2-01"),
        ),
        (
            "a second file names AS-AUT-04",
            lambda: _scenario("automations_getAutomation.ok.yaml", "AS-AUT-04"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H14=h14)


# C12 — the run-now's 200 spelled as a shape of its own, not the `RunCard` `$ref`; the automation's
# name marked class D: H12, H16 fail. Paired: the retype is H12's and H16's; the class D is H12's
# alone, H16 reading no class.
def test_c12_run_retyped_or_name_class_d(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the run-now's run is a shape of its own", _retyped_run, "H12", h12),
        ("the run-now's run is a shape of its own", _retyped_run, "H16", h16),
        ("the automation's name is class D", _class_d_name, "H12", h12),
    )
