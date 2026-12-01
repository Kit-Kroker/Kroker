"""The work documents, the refusals: what the rows H01 to H15 must not let pass (T050).

Complements `test_work.py` (the reader, H01 to H04) and `test_work_documents.py` (H05 to H15).
This file pins C01 to C30 of Part D of `.workspace/tmp/2026-12-01-p7-T050-contract.md`, written
by qa-chaos. Each row copies what the happy rows read under `tmp_path` (the control plane's
documents and examples, the oracle, the spec's directory, and the source files today's routes are
read from), redirects the reader's path constants and `_at` to that copy, on both happy modules,
first shows that the happy row it names passes, then puts one claim on the copy and requires that
row to fail. The tree's files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts import parity
from tests.contracts import test_work as reader
from tests.contracts import test_work_documents as documents
from tests.contracts.test_work import (
    test_h01_the_path_file_holds_the_roots_refs_the_inventorys_six_and_five_empty_items as h1,
)
from tests.contracts.test_work import (
    test_h02_each_of_the_six_declares_what_the_conventions_require as h2,
)
from tests.contracts.test_work import (
    test_h03_the_marks_are_the_contract_s_and_the_parity_routes_are_today_s as h3,
)
from tests.contracts.test_work import (
    test_h04_each_permission_is_its_rows_and_an_oracle_key_and_work_start_is_the_starts_alone as h4,
)
from tests.contracts.test_work_documents import (
    test_h05_the_card_carries_its_ids_refs_fields_bounds_and_classes as h5,
)
from tests.contracts.test_work_documents import (
    test_h06_the_list_takes_its_parameters_and_pages_by_the_envelope as h6,
)
from tests.contracts.test_work_documents import (
    test_h07_the_counters_hold_the_four_filters_and_the_six_columns_in_order as h7,
)
from tests.contracts.test_work_documents import (
    test_h08_the_start_takes_the_key_answers_its_refusals_and_documents_no_429 as h8,
)
from tests.contracts.test_work_documents import (
    test_h09_the_start_s_models_carry_their_required_bounds_enums_and_no_shadow as h9,
)
from tests.contracts.test_work_documents import (
    test_h10_the_get_answers_the_mode_union_with_each_mode_s_fields as h10,
)
from tests.contracts.test_work_documents import (
    test_h11_the_graph_states_are_the_frozen_six_and_the_edge_kinds_are_two as h11,
)
from tests.contracts.test_work_documents import (
    test_h12_the_run_decisions_page_by_the_envelope_and_answer_decision_records as h12,
)
from tests.contracts.test_work_documents import (
    test_h14_the_content_classes_shared_schemas_and_the_registry_hold as h14,
)

Row = Callable[[], object]
Spot = tuple[Path, tuple[str, ...]]

LIST = (reader.RUNS_PATH, "get")
START = (reader.RUNS_PATH, "post")
COUNTERS = (reader.COUNTERS_PATH, "get")
GET = (reader.GET_PATH, "get")
GRAPH = (reader.GRAPH_PATH, "get")
DECIDED = (reader.DECISIONS_PATH, "get")
STEER = "/runs/{run_id}/steer"
PARITY = "x-kroker-parity"
OPEN = "x-open-enum"

# What the happy rows read: three directories, the oracle, and today's route sources (H03).
TREES = ("api/control-plane", "api/examples/control-plane", ".specify/specs/027-p7-console")
FILES = ("api/permissions.yaml", parity.OPERATOR_SOURCE, *(name for name, _ in parity.SOURCES))


def _copied(root: Path, path: Path) -> Path:
    """`_at` once every path constant already names the copy: the path as it is."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy what the rows read under `tmp_path`, and point both happy modules at the copy."""
    tree = reader.ROOT
    root = (tmp_path / "tree").resolve()
    for name in TREES:
        shutil.copytree(tree / name, root / name)
    for name in FILES:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tree / name, root / name)

    def moved(path: Path) -> Path:
        return root / path.relative_to(tree)

    paths, core = moved(reader.PATHS), moved(reader.CORE)
    examples, decision = moved(reader.EXAMPLES), moved(reader.DECISION)
    monkeypatch.setattr(reader, "ROOT", root)
    monkeypatch.setattr(reader, "PATHS", paths)
    monkeypatch.setattr(reader, "SCHEMAS", moved(reader.SCHEMAS))
    monkeypatch.setattr(reader, "EXAMPLES", examples)
    monkeypatch.setattr(reader, "INVENTORY", moved(reader.INVENTORY))
    monkeypatch.setattr(reader, "PERMISSIONS", moved(reader.PERMISSIONS))
    monkeypatch.setattr(reader, "OPENAPI", moved(reader.OPENAPI))
    monkeypatch.setattr(reader, "CORE", core)
    monkeypatch.setattr(reader, "SPEC", moved(reader.SPEC))
    monkeypatch.setattr(reader, "TASKS", moved(reader.TASKS))
    monkeypatch.setattr(reader, "DECISION", decision)
    monkeypatch.setattr(reader, "RUN_PATHS", reader._leading_keys(paths, 5))
    monkeypatch.setattr(reader, "_at", _copied)
    monkeypatch.setattr(documents, "ROOT", root)
    monkeypatch.setattr(documents, "CORE", core)
    monkeypatch.setattr(documents, "EXAMPLES", examples)
    monkeypatch.setattr(documents, "DECISION", decision)
    monkeypatch.setattr(documents, "_at", _copied)


def _refused(name: str, row: Row, claim: str) -> None:
    """The happy row must now fail; a return is reported with the row and the claim."""
    with pytest.raises(AssertionError):
        returned = row()
        pytest.fail(f"{name} is expected to fail where {claim}; it returned {returned!r}")


@contextmanager
def _claimed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, claim: str, **rows: Row
) -> Iterator[None]:
    """The shape of every row: the copy, each named row passing on it (the premise), the body's
    one claim, then each named row failing."""
    _room(tmp_path, monkeypatch)
    for row in rows.values():
        row()
    yield
    for name, row in rows.items():
        _refused(name, row, claim)


def _get(node: Any, key: str) -> Any:
    """The child under `key` of a list, or of a mapping whose keys may be numbers; else None."""
    if isinstance(node, list):
        return node[int(key)]
    return next((value for name, value in node.items() if str(name) == key), None)


def _spot(file: Path, *keys: str) -> Spot:
    """Where `keys` lead from `file`, every `$ref` on the way and at the end followed."""
    node: Any = reader.load(file)
    trail: list[str] = []
    pending = list(keys)
    while True:
        while isinstance(node, dict) and "$ref" in node:
            node, file, pointer = reader._locate(node["$ref"], file)
            trail = [reader._key(part) for part in pointer.split("/") if part]
        if not pending:
            return file, tuple(trail)
        key = pending.pop(0)
        node = _get(node, key)
        assert node is not None, f"claim: {file.name} holds nothing under {key!r} at {trail}"
        trail.append(key)


@contextmanager
def _edit(file: Path, *keys: str) -> Iterator[Any]:
    """The node `keys` lead to, `$ref`s followed; what the body does to it is written back."""
    where, trail = _spot(file, *keys)
    document = reader.load(where)
    node: Any = document
    for key in trail:
        node = _get(node, key)
    yield node
    where.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), "utf-8")


def _under(file: Path, keys: tuple[str, ...], name: str) -> set[Spot]:
    """Every property `name` declared at or below `keys`, `$ref`s followed; core's is left out."""
    where, trail = _spot(file, *keys)
    if where == reader.CORE:
        return set()
    node: Any = reader.load(where)
    for key in trail:
        node = _get(node, key)
    found: set[Spot] = set()
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict) and name in props:
            found.add(_spot(where, *trail, "properties", name))
        children = [str(key) for key, value in node.items() if isinstance(value, dict | list)]
    else:
        children = [str(at) for at, value in enumerate(node) if isinstance(value, dict | list)]
    for key in children:
        found |= _under(where, (*trail, key), name)
    return found


def _each(spots: set[Spot], **values: Any) -> None:
    """Set `values` on every property found; finding none is a claim that was not made."""
    assert spots, f"claim: no property found to take {values}"
    for file, trail in spots:
        with _edit(file, *trail) as node:
            node.update(values)


def _schema_of(name: str, prop: str) -> set[Spot]:
    """The property `prop` wherever the work schema `name` declares it."""
    return _under(reader._named(reader.ROOT, name), (name,), prop)


def _requested(prop: str) -> set[Spot]:
    """The property `prop` wherever the start's request body declares it, in either mode."""
    return _under(reader.PATHS, (*START, "requestBody"), prop)


@contextmanager
def _operation(where: tuple[str, str]) -> Iterator[dict[str, Any]]:
    with _edit(reader.PATHS, *where) as operation:
        yield operation


def _mark(where: tuple[str, str], key: str, value: Any) -> None:
    with _operation(where) as operation:
        operation[key] = value


def _unmark(where: tuple[str, str], key: str) -> None:
    with _operation(where) as operation:
        del operation[key]


def _parameter(where: tuple[str, str], name: str) -> int:
    """The index of the operation's parameter `name`, its `$ref` followed."""
    base = reader.PATHS
    parameters = reader.load(base)[where[0]][where[1]]["parameters"]
    return [reader.deref(item, base).get("name") for item in parameters].index(name)


def _drop_code(status: str, code: str) -> None:
    """Take `code` out of every enum the start's response at `status` narrows its code by."""
    spots = _under(reader.PATHS, (*START, "responses", status), "code")
    dropped = 0
    for file, trail in spots:
        with _edit(file, *trail) as node:
            if code in node.get("enum", []):
                node["enum"].remove(code)
                dropped += 1
    assert dropped, f"claim: the start's {status} admits no {code} to drop"


# C01 — the counters removed: H01 fails.
def test_c01_counters_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the counters are removed", H01=h1):
        with _edit(reader.PATHS, reader.COUNTERS_PATH) as item:
            del item["get"]


# C02 — the start renamed, off the inventory and off the shape: H01, H02 fail.
def test_c02_start_renamed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the start is named work_start", H01=h1, H02=h2):
        _mark(START, "operationId", "work_start")


# C03 — T051's steer item filled with an operation: H01 fails.
def test_c03_steer_filled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the steer item holds an operation", H01=h1):
        with _edit(reader.PATHS, STEER) as item:
            item["post"] = {"operationId": "work_steerRun", "tags": ["work"]}


# C04 — a path item added to the file without its `$ref` in the root: H01 fails.
def test_c04_path_without_ref(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the file has a key the root omits", H01=h1):
        with _edit(reader.PATHS) as items:
            items["/runs/{run_id}/archive"] = {}


# C05 — `mode` dropped from the list's parameters: H06 fails.
def test_c05_list_without_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the list takes no mode", H06=h6):
        index = _parameter(LIST, "mode")
        with _operation(LIST) as operation:
            del operation["parameters"][index]


# C06 — the start without its person principal: H03, H08 fail.
def test_c06_start_anyone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the start names no principal", H03=h3, H08=h8):
        _unmark(START, "x-kroker-principal")


# C07 — the start's Idempotency-Key made optional: H03, H08 fail.
def test_c07_key_optional(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the key is optional", H03=h3, H08=h8):
        index = _parameter(START, "Idempotency-Key")
        with _edit(reader.PATHS, *START, "parameters", str(index)) as header:
            header["required"] = False


# C08 — the start no longer marked as starting work: H03, H08 fail.
def test_c08_start_starts_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the start starts no work", H03=h3, H08=h8):
        _unmark(START, "x-kroker-starts-work")


# C09 — the list marked as starting work: H03 fails.
def test_c09_list_starts_work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the list starts work", H03=h3):
        _mark(LIST, "x-kroker-starts-work", True)


# C10 — the list's parity naming `/runs` without its method: H03 fails.
def test_c10_parity_bare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the list's parity says /runs bare", H03=h3):
        _mark(LIST, PARITY, ["/runs", "GET /fleet/summary"])


# C11 — `GET /runs` moved from the list onto the counters: H03, H07 fail.
def test_c11_parity_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the counters carry GET /runs", H03=h3, H07=h7):
        _mark(LIST, PARITY, ["GET /fleet/summary"])
        _mark(COUNTERS, PARITY, "GET /runs")


# C12 — `GET /fleet/summary` dropped from the list's parity: H03 fails.
def test_c12_parity_short(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the list drops the fleet summary", H03=h3):
        _mark(LIST, PARITY, ["GET /runs"])


# C13 — a parity added to the run decisions: H03, H12 fail.
def test_c13_decisions_parity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the decisions carry a parity", H03=h3, H12=h12):
        _mark(DECIDED, PARITY, "GET /runs/{run_id}/decide")


# C14 — `work.start` and `project.read` swapped between the start and the list: H04 fails.
def test_c14_permission_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the list asks work.start", H04=h4):
        _mark(LIST, "x-kroker-permission", "work.start")
        _mark(START, "x-kroker-permission", "project.read")


# C15 — `not_a_person` dropped from the start's 403: H08 fails.
def test_c15_403_without_person(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the 403 drops not_a_person", H08=h8):
        _drop_code("403", "not_a_person")


# C16 — `scope_missing` dropped from the start's 403: H08 fails.
def test_c16_403_without_scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the 403 drops scope_missing", H08=h8):
        _drop_code("403", "scope_missing")


# C17 — `idempotency_mismatch` dropped from the start's 409: H08 fails.
def test_c17_409_without_mismatch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the 409 drops idempotency_mismatch", H08=h8):
        _drop_code("409", "idempotency_mismatch")


# C18 — a 429 added to the start: H08 fails.
def test_c18_start_429(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the start documents a 429", H08=h8):
        with _operation(START) as operation:
            operation["responses"]["429"] = {"description": "Too many starts."}


# C19 — `roster_family_uncovered` dropped from the start's second 422: H08 fails.
def test_c19_422_without_roster(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the 422 drops roster_family_uncovered", H08=h8):
        _drop_code("422", "roster_family_uncovered")


# C20 — the start's two 422 alternatives merged into one schema of both codes: H08 fails.
def test_c20_422_merged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "one 422 schema admits both codes", H08=h8):
        codes = ["validation_failed", "roster_family_uncovered"]
        code = {"type": "string", "enum": codes, OPEN: True}
        merged = {
            "allOf": [
                {"$ref": "../components/schemas/core/core.yaml#/Problem"},
                {"type": "object", "properties": {"status": {"const": 422}, "code": code}},
            ]
        }
        with _edit(reader.PATHS, *START, "responses", "422", "content") as content:
            for media in content.values():
                media["schema"] = merged


# C21 — the discriminator removed from the start's union and from the get's: H08, H10 fail.
def test_c21_discriminator_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "no union names its discriminator", H08=h8, H10=h10):
        unions = ((*START, "requestBody"), (*GET, "responses", "200"))
        for where in unions:
            with _edit(reader.PATHS, *where, "content", "application/json", "schema") as union:
                del union["discriminator"]


# C22 — `goal` marked D: H09 fails.
def test_c22_goal_class_d(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "goal is of class D", H09=h9):
        _each(_requested("goal"), **{reader.MARKER: "D"})


# C23 — `goal`'s maxLength made 4001: H09 fails.
def test_c23_goal_4001(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "goal takes 4001 characters", H09=h9):
        _each(_requested("goal"), maxLength=4001)


# C24 — `criteria`'s minItems made 0: H09 fails.
def test_c24_criteria_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "a swarm may have no criteria", H09=h9):
        _each(_requested("criteria"), minItems=0)


# C25 — 30 added to the enum of `bounds.budget_usd`: H09 fails.
def test_c25_budget_30(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "bounds.budget_usd admits 30", H09=h9):
        spots = {
            spot
            for file, trail in _requested("bounds")
            for spot in _under(file, trail, "budget_usd")
        }
        assert spots, "claim: the start's bounds declare no budget_usd"
        for file, trail in spots:
            with _edit(file, *trail) as budget:
                budget["enum"].append(30)


# C26 — `shadow` added to the swarm's request: H09 fails.
def test_c26_request_shadow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the swarm's request takes shadow", H09=h9):
        name = "SwarmStartRequest"
        with _edit(reader._named(reader.ROOT, name), name) as request:
            request.setdefault("properties", {})["shadow"] = {"type": "boolean"}


# C27 — `source` made a closed enum, on the card and in the start: H05, H09 fail.
def test_c27_source_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {"H05": h5, "H09": h9}
    with _claimed(tmp_path, monkeypatch, "source is a closed enum", **rows):
        _each(_schema_of(reader.CARD, "source") | _requested("source"), **{OPEN: False})


# C28 — `outcome` made a closed enum: H05 fails.
def test_c28_outcome_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "outcome is a closed enum", H05=h5):
        _each(_schema_of(reader.CARD, "outcome"), **{OPEN: False})


# C29 — `paused` added to the graph's node statuses: H11 fails.
def test_c29_status_paused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "a node may be paused", H11=h11):
        graph = (*GRAPH, "responses", "200")
        spots = {
            spot
            for file, trail in _under(reader.PATHS, graph, "nodes")
            for spot in _under(file, trail, "status")
        }
        assert spots, "claim: the graph's nodes declare no status"
        for file, trail in spots:
            with _edit(file, *trail) as status:
                status["enum"].append("paused")


# C30 — `roster_family_uncovered` removed from core's ProblemCode: H14 fails.
def test_c30_code_unregistered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "core drops roster_family_uncovered", H14=h14):
        with _edit(reader.CORE, "ProblemCode") as codes:
            codes["enum"].remove("roster_family_uncovered")
