"""The factory graphs' documents, the refusals: what H01 to H16 must not let pass (T055).

Complements `test_factory_graphs.py` (the reader, H01 to H09) and
`test_factory_graphs_documents.py` (H10 to H16). This file pins C01 to C16 of Part D of
`.workspace/tmp/2026-12-04-p7-T055-contract.md`, written by qa-chaos. Each row copies what the
named happy rows read under `tmp_path` (the control plane's documents and examples, the oracle,
the spec's directory), redirects the reader's path constants and `_at` to that copy, first shows
that the happy rows it names pass, then puts one claim on the copy and requires those rows to
fail. A row of several breaks puts them one at a time, the copy restored between them; C04 pairs
each of its breaks with its own row; C08 and C09 put their one break once for each of their two
rows. A change to the path file rewrites the changed item's block alone, so that T054's nine
items keep their bytes and H01 is never refused for them. C10 to C16 break the copy's factory
schemas and examples as the tree holds them. The reader's ROOT is left at the tree, for H04 reads
today's routes from today's code. The tree's files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_factory_graphs as reader
from tests.contracts import test_factory_graphs_documents as documents
from tests.contracts.test_factory_graphs import (
    _example_files,
    _key,
    _locate,
    _top_blocks,
    deref,
    load,
)
from tests.contracts.test_factory_graphs import (
    test_h01_the_path_file_holds_the_roots_twenty_refs_and_the_elevens_full_rows as h1,
)
from tests.contracts.test_factory_graphs import (
    test_h02_each_operation_declares_what_the_conventions_require as h2,
)
from tests.contracts.test_factory_graphs import (
    test_h03_the_marks_are_the_inventory_rows_and_the_parity_on_the_nine as h3,
)
from tests.contracts.test_factory_graphs import (
    test_h04_the_parity_routes_are_the_extractors_and_each_is_carried_once as h4,
)
from tests.contracts.test_factory_graphs import (
    test_h05_the_idempotent_rows_take_the_key_and_document_a_conflict as h5,
)
from tests.contracts.test_factory_graphs import (
    test_h07_every_unsafe_operation_admits_csrf_rejected as h7,
)
from tests.contracts.test_factory_graphs import (
    test_h08_every_operation_documents_a_401_and_none_is_public as h8,
)
from tests.contracts.test_factory_graphs import (
    test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key as h9,
)
from tests.contracts.test_factory_graphs_documents import (
    test_h10_the_response_sets_are_the_d8_table as h10,
)
from tests.contracts.test_factory_graphs_documents import (
    test_h12_the_entities_carry_their_fields_and_the_classes_are_d_or_none as h12,
)
from tests.contracts.test_factory_graphs_documents import (
    test_h13_the_examples_are_referenced_named_and_one_per_code as h13,
)
from tests.contracts.test_factory_graphs_documents import (
    test_h14_each_of_the_two_scenarios_stands_on_its_one_file as h14,
)
from tests.contracts.test_factory_graphs_documents import (
    test_h15_the_benchmark_convergence_holds_over_the_start_score_and_audit as h15,
)

Row = Callable[[], object]
Break = tuple[str, Callable[[], None]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]
Operation = tuple[str, str]

CATALOG = ("/graphs/catalog", "get")
SHIPPED = ("/graphs/shipped", "get")
PARSE = ("/graphs/parse", "post")
VALIDATE_PATH = "/graphs/validate"
VALIDATE = (VALIDATE_PATH, "post")
SAVE = ("/graphs", "post")
BY_SHA = ("/graphs/{sha}", "get")
COMPARE_PATH = "/compare"
INTERFACES_PATH = "/interfaces"
START = ("/benchmarks", "post")
SCORE = ("/benchmarks/{run_id}/score", "post")
KEY = "Idempotency-Key"
PERMISSION = "x-kroker-permission"
PROBLEM = "application/problem+json"
# FR-FAC-021's weights of the SC composite, and the claim's altered ones.
WEIGHTS = {"quality": 0.6, "cost": 0.2, "speed": 0.2}
ALTERED = {"quality": 0.5, "cost": 0.25, "speed": 0.25}

# What the happy rows read: three directories and the oracle.
TREES = ("api/control-plane", "api/examples/control-plane", ".specify/specs/027-p7-console")
FILES = ("api/permissions.yaml",)
CONSTANTS = (
    "PATHS",
    "PATH_DIR",
    "SCHEMAS",
    "FACTORY",
    "EXAMPLES",
    "INVENTORY",
    "PERMISSIONS",
    "OPENAPI",
    "CORE",
)


def _copied(root: Path, path: Path) -> Path:
    """`_at` once every path constant already names the copy: the path as it is."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy what the rows read under `tmp_path`, and point both happy modules at the copy. ROOT
    stays the tree's: the parity extractor reads today's code from it, and no document."""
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
    files = [reader.PATHS, *reader.FACTORY.glob("*.yaml"), *_example_files(reader.ROOT)]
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


def _write_paths(document: dict[str, Any]) -> None:
    """Rewrite the changed items' blocks of the path file and no other byte of it."""
    text = reader.PATHS.read_text("utf-8")
    held = load(reader.PATHS)
    blocks = _top_blocks(text)
    head = text[: text.index(next(iter(blocks.values())))]
    for path, item in document.items():
        if item != held[path]:
            assert path in reader.ELEVEN, f"claim: {path} is not one of T055's items"
            blocks[path] = _dumped({path: item})
    reader.PATHS.write_text(head + "".join(blocks.values()), "utf-8")
    kept = reader.t054_nine_sha256() == reader.T054_NINE_SHA256
    assert kept, "claim: the break must leave T054's nine items' bytes"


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
    """One of the graphs' or the benchmarks' operations, to change."""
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
    document[VALIDATE_PATH] = {}
    _write_paths(document)


def _move_compare() -> None:
    """Set the compare GET on the interfaces' item, under `head`: the item's `get` is taken, and
    all eleven operations must stay."""
    document = load(reader.PATHS)
    assert "head" not in document[INTERFACES_PATH], "claim: the item already holds a head"
    document[INTERFACES_PATH]["head"] = document[COMPARE_PATH].pop("get")
    _write_paths(document)


def _swap_permissions() -> None:
    _mark(SAVE, PERMISSION, "pipeline.measure")
    _mark(START, PERMISSION, "pipeline.edit")


@contextmanager
def _example(name: str) -> Iterator[dict[str, Any]]:
    """The example file `name` where the rows now read examples, to change."""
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
        assert "x-kroker-scenario" not in document, f"claim: {name} already names a scenario"
        document["x-kroker-scenario"] = scenario


def _mappings(node: Any) -> Iterator[dict[str, Any]]:
    """Every mapping under `node`, the node included."""
    if isinstance(node, dict):
        yield node
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
    for child in children:
        yield from _mappings(child)


def _no_checks() -> None:
    with _example("factory_validateGraph.ok.yaml") as document:
        value = document["value"]
        assert value.get("checks"), "claim: the validate example lists no check to remove"
        value["checks"] = []


def _altered_weights() -> None:
    with _example("factory_getCompare.ok.yaml") as document:
        found = [
            mapping
            for mapping in _mappings(document["value"])
            if all(mapping.get(name) == weight for name, weight in WEIGHTS.items())
        ]
        assert found, "claim: the compare example holds no weights 0.6, 0.2, 0.2 by name"
        for mapping in found:
            mapping.update(ALTERED)


def _other_sha() -> None:
    """Another string of the sha's own shape: each hexadecimal digit moved on by one."""
    with _example("factory_saveGraph.ok.yaml") as document:
        value = document["value"]
        held = value["sha"]
        head, colon, digits = held.rpartition(":")
        moved = digits.translate(str.maketrans("0123456789abcdef", "123456789abcdef0"))
        assert moved != digits, f"claim: {held} holds no digit to move"
        value["sha"] = head + colon + moved


def _another_principal() -> None:
    """Replace the person of every token-channel audit entry with the Kroker principal."""
    with _example("factory_startBenchmark.ok.yaml") as document:
        entries = [
            mapping
            for mapping in _mappings(document["value"])
            if mapping.get("channel") == "token" and isinstance(mapping.get("principal"), dict)
        ]
        assert entries, "claim: the start example holds no token-channel audit entry"
        for entry in entries:
            entry["principal"] = {"id": "kroker", "kind": "kroker"}


def _named_member(node: Any, name: str) -> dict[str, Any] | None:
    """The first `properties` mapping under `node`, in document order, that holds `name`."""
    for mapping in _mappings(node):
        properties = mapping.get("properties")
        if isinstance(properties, dict) and name in properties:
            return properties
    return None


def _class_b_sha() -> None:
    """Mark `GraphDocument`'s `sha` class B where `GraphDocument.yaml` spells the property."""
    file = reader.FACTORY / "GraphDocument.yaml"
    document = load(file)
    properties = _named_member(document, "sha")
    assert properties is not None, "claim: GraphDocument.yaml spells no property sha"
    properties["sha"][reader.MARKER] = "B"
    _write(file, document)


# C01 — an item of the eleven emptied, `/graphs/validate: {}`: H01, H02, H03, H07, H08, H10 fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {"H01": h1, "H02": h2, "H03": h3, "H07": h7, "H08": h8, "H10": h10}
    with _claimed(tmp_path, monkeypatch, "the validate's item is empty", **rows):
        _empty_item()


# C02 — `factory_getCompare` set under `/interfaces`: H01 fails.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the compare GET stands on the interfaces' item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h1):
        _move_compare()


# C03 — `x-kroker-parity` dropped from validate; dropped from the shipped: H03, H04 fail.
def test_c03_parity_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("validate carries no parity", lambda: _unmark(VALIDATE, reader.PARITY)),
        ("the shipped carry no parity", lambda: _unmark(SHIPPED, reader.PARITY)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3, H04=h4)


# C04 — `x-kroker-parity` set on the start; `/graphs/catalog` set as the get-by-sha's parity, a
# second carry: H03, H04 fail. Paired: the benchmark's mark is H03's, the second carry H04's.
def test_c04_parity_added_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _claimed_paired(
        tmp_path,
        monkeypatch,
        (
            "the benchmark start carries a parity",
            lambda: _mark(START, reader.PARITY, "/benchmarks"),
            "H03",
            h3,
        ),
        (
            "/graphs/catalog is carried a second time, by the get-by-sha",
            lambda: _mark(BY_SHA, reader.PARITY, "/graphs/catalog"),
            "H04",
            h4,
        ),
    )


# C05 — `Idempotency-Key` made optional on save; dropped from start: H03, H05 fail.
def test_c05_key_optional_or_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("save takes the key as optional", lambda: _optional(SAVE, KEY)),
        ("start takes no key", lambda: _headerless(START, KEY)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3, H05=h5)


# C06 — a parity naming a route today's code does not serve, `/graphs/draft` on the parse: H04
# fails.
def test_c06_parity_unserved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the parse names /graphs/draft", H04=h4):
        _mark(PARSE, reader.PARITY, "/graphs/draft")


# C07 — `pipeline.measure` set on the save and `pipeline.edit` on the start: H02, H09 fail.
def test_c07_permissions_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "save and start hold each other's permission"
    with _claimed(tmp_path, monkeypatch, claim, H02=h2, H09=h9):
        _swap_permissions()


# C08 — the score's CSRF 403 removed: H07, H10 fail. One break, put alone for each row: the
# missing code is H07's, the removed response H10's.
def test_c08_csrf_refusal_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(SCORE, "403")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the score admits no csrf_rejected", removed, "H07", h7),
        ("the score's response set holds no 403", removed, "H10", h10),
    )


# C09 — the catalog's 401 removed: H08, H10 fail. One break, put alone for each row.
def test_c09_unauthenticated_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(CATALOG, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the catalog is authenticated with no 401", removed, "H08", h8),
        ("the catalog's response set holds no 401", removed, "H10", h10),
    )


# C10 — an example with the unregistered code `not_a_role`; a 409 example whose code is
# `stale_if_match`: H13 fails.
def test_c10_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("an example's code is not_a_role", lambda: _shown_code(SAVE, "422", "not_a_role")),
        (
            "a 409 example's code is stale_if_match",
            lambda: _shown_code(SAVE, "409", "stale_if_match"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H13=h13)


# C11 — the next scenario, AS-FAC-06, set on a file; AS-FAC-05 set on a second file: H14 fails.
def test_c11_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        (
            "a file names AS-FAC-06",
            lambda: _scenario("factory_getGraphCatalog.ok.yaml", "AS-FAC-06"),
        ),
        (
            "a second file names AS-FAC-05",
            lambda: _scenario("factory_getCompare.ok.yaml", "AS-FAC-05"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H14=h14)


# C12 — the validate example's checks list emptied: H12 fails.
def test_c12_checks_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the validate example lists no check", H12=h12):
        _no_checks()


# C13 — the compare example's SC weights altered to 0.5, 0.25, 0.25: H12 fails.
def test_c13_weights_altered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the SC weights read 0.5, 0.25, 0.25", H12=h12):
        _altered_weights()


# C14 — the save example's `sha` set to a string its document does not address: H12 fails.
def test_c14_sha_not_the_contents(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the saved sha is not the content's address"
    with _claimed(tmp_path, monkeypatch, claim, H12=h12):
        _other_sha()


# C15 — the start example's audit entry naming another than the calling person: H15 fails.
def test_c15_audit_names_another(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the start's audit entry names no calling person"
    with _claimed(tmp_path, monkeypatch, claim, H15=h15):
        _another_principal()


# C16 — a `GraphDocument` string marked `x-kroker-content-class: B`: H12 fails.
def test_c16_graph_string_class_b(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "GraphDocument's sha is class B", H12=h12):
        _class_b_sha()
