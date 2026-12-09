"""The data plane's new surface, the refusals: what the happy rows must not let pass (T063).

Complements `test_data_plane.py` (the reader and H01 to H06) and `test_data_plane_documents.py`
(H07 to H13). This file pins C01 to C12 of Part D of `.workspace/tmp/2026-12-08-p7-T063-
contract.md`, written by qa-chaos. Each row copies what the named happy rows read under
`tmp_path` (the data plane's root, path files, schemas and examples, the control plane's
documents, the inventory's directory, the oracle and the board's app), redirects the reader's
path constants and `_at` to that copy, first shows that the happy rows it names pass, then puts
one claim on the copy and requires those rows to fail. A row of two breaks puts each alone on
the restored copy, its own rows failing, then both together, every named row failing. C08 puts
its one break alone for each row. A change is written only into the copy's data plane, to one of
its five path files, its schemas or its examples. The tree holds none of these today: at RED the
named rows fail on the copy as it stands, and no stand-in is written. The tree's files are only
read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_data_plane as reader
from tests.contracts.test_data_plane import _example_files, _key, _locate, deref, load
from tests.contracts.test_data_plane import (
    test_h01_the_twelve_items_are_full_and_the_thirteen_equal_the_inventory as h01,
)
from tests.contracts.test_data_plane import (
    test_h02_each_operation_declares_what_the_conventions_require as h02,
)
from tests.contracts.test_data_plane import test_h03_the_marks_are_the_cells_own_and_no_other as h03
from tests.contracts.test_data_plane import (
    test_h04_the_parity_is_the_boards_routes_carried_once as h04,
)
from tests.contracts.test_data_plane import (
    test_h05_every_operation_documents_a_401_and_none_is_public as h05,
)
from tests.contracts.test_data_plane import (
    test_h06_the_permissions_are_the_rows_and_oracle_keys as h06,
)
from tests.contracts.test_data_plane_documents import (
    test_h07_the_response_sets_are_the_d8_table as h07,
)
from tests.contracts.test_data_plane_documents import (
    test_h10_the_examples_are_referenced_named_and_one_per_code as h10,
)
from tests.contracts.test_data_plane_documents import (
    test_h11_each_of_the_four_scenarios_stands_on_its_one_file as h11,
)
from tests.contracts.test_data_plane_documents import (
    test_h12_the_stream_is_one_shape_the_queries_are_required_and_the_refusals_are_404 as h12,
)

Row = Callable[[], object]
Part = tuple[str, Callable[[], None], tuple[str, ...]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]

RECALL = "memory_listRecall"
PROJECTS = "board_listProjects"
TASK = "board_getTask"
EVENTS = "board_listEvents"
STATS = "board_getStats"
CLAIM = "board_claimTaskAsPerson"
UPDATE = "board_updateTaskAsPerson"
ACTIVITY = "swarm_listActivity"
STREAM = "sessions_streamEvents"
RECALL_PATH = "/recall"
PROJECTS_PATH = "/board/projects"
PRINCIPAL = "x-kroker-principal"
PERMISSION = "x-kroker-permission"
PARITY = "x-kroker-parity"
SCENARIO = "x-kroker-scenario"
EVENT_STREAM = "text/event-stream"
JSON = "application/json"
PROBLEM = "application/problem+json"

# What the happy rows read: four directories, the oracle and the board's app.
TREES = (
    "api/data-plane",
    "api/examples/data-plane",
    "api/control-plane",
    ".specify/specs/027-p7-console",
)
FILES = ("api/permissions.yaml", "src/sdlc/board/api.py")
CONSTANTS = (
    "DATA",
    "OPENAPI",
    "PATHS_DIR",
    "SCHEMAS",
    "EXAMPLES",
    "CORE",
    "CONTROL_PATHS",
    "INVENTORY",
    "PERMISSIONS",
    "BOARD_APP",
)


def _copied(root: Path, path: Path) -> Path:
    """`_at` once every path constant already names the copy: the path as it is."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy what the rows read under `tmp_path`, and point the reader at the copy. A directory
    the tree does not hold is not made: no stand-in. The documents module binds no path constant
    and no `_at` by name; its rows read `reader.<name>` and the reader's functions, which read
    the reader's globals, so the reader's names alone reach both files' rows."""
    tree = reader.ROOT
    root = (tmp_path / "tree").resolve()
    for name in TREES:
        if (tree / name).is_dir():
            shutil.copytree(tree / name, root / name)
    for name in FILES:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tree / name, root / name)
    for name in CONSTANTS:
        monkeypatch.setattr(reader, name, root / getattr(reader, name).relative_to(tree))
    paths = {tag: root / path.relative_to(tree) for tag, path in reader.PATHS.items()}
    monkeypatch.setattr(reader, "PATHS", paths)
    monkeypatch.setattr(reader, "_at", _copied)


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
    """The bytes of every file a break writes: the root, the path files, schemas and examples."""
    files = [
        reader.OPENAPI,
        *reader.PATHS_DIR.glob("*.yaml"),
        *reader.SCHEMAS.rglob("*.yaml"),
        *_example_files(),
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
            trail = [_key(part) for part in pointer.split("/") if part]
        if not pending:
            return file, tuple(trail)
        key = pending.pop(0)
        node = _get(node, key)
        assert node is not None, f"claim: {file.name} holds nothing under {key!r} at {trail}"
        trail.append(key)


def _write(file: Path, document: Any) -> None:
    """Write a changed document back, and only into the copy's data plane."""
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
    """The root's path and the method under which the operation `oid` stands."""
    found = [
        (path, method)
        for method, path, op, _ in reader.operations()
        if op.get("operationId") == oid
    ]
    assert len(found) == 1, f"claim: {oid} stands {len(found)} times on the copy"
    path, method = found[0]
    return path, method.lower()


@contextmanager
def _operation(oid: str) -> Iterator[dict[str, Any]]:
    """One of the thirteen operations, in its path file, to change."""
    with _edit(reader.OPENAPI, "paths", *_where(oid)) as node:
        yield node


@contextmanager
def _item(path: str) -> Iterator[tuple[dict[str, Any], str]]:
    """The path file that holds the root's item `path`, whole, to change, and the item's key."""
    file, trail = _spot(reader.OPENAPI, "paths", path)
    document = load(file)
    yield document, trail[0]
    _write(file, document)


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


def _values(raw: Any) -> list[Any]:
    """The `x-kroker-parity` of an operation as a list: one value or several."""
    return list(raw) if isinstance(raw, list) else [raw]


def _emptied() -> None:
    """The recall's item emptied in its path file, `/recall: {}`."""
    with _item(RECALL_PATH) as (document, key):
        document[key] = {}


def _moved() -> None:
    """Set the recall's get on the projects' item, whose `post` is free."""
    path, method = _where(RECALL)
    with _operation(RECALL) as node:
        operation = deepcopy(node)
    with _item(path) as (document, key):
        del document[key][method]
    with _edit(reader.OPENAPI, "paths", PROJECTS_PATH) as item:
        assert "post" not in item, "claim: the projects' item already holds a post"
        item["post"] = operation


def _unprincipled() -> None:
    """The update's `x-kroker-principal: person` removed, its 403 kept."""
    with _operation(UPDATE) as node:
        assert node.pop(PRINCIPAL, None) == "person", "claim: the update is not person-only"
        assert _status(node["responses"], "403") is not None, "claim: the update documents no 403"


def _par_doubled() -> None:
    """The task GET's `par` value set on the events list too."""
    with _operation(TASK) as node:
        value = _values(node[PARITY])[0]
    with _operation(EVENTS) as node:
        assert value not in _values(node[PARITY]), "claim: the events already carry it"
        node[PARITY] = [*_values(node[PARITY]), value]


def _par_on_activity() -> None:
    """A `par` value set on the activity, a row whose cell carries none."""
    with _operation(ACTIVITY) as node:
        assert PARITY not in node, "claim: the activity already carries x-kroker-parity"
        node[PARITY] = "/projects/{project}/activity"


def _streamed_as_json() -> None:
    """The stream's 200 served as `application/json`, its `text/event-stream` gone."""
    with _operation(STREAM) as node:
        content = node["responses"][_status(node["responses"], "200")]["content"]
        assert set(content) == {EVENT_STREAM}, "claim: the stream's 200 is not the stream alone"
        content[JSON] = content.pop(EVENT_STREAM)


def _stale_task() -> None:
    """A 412 added to the task GET: the update's own 412, its `$ref`s from the same path file."""
    with _operation(UPDATE) as node:
        stale = deepcopy(node["responses"][_status(node["responses"], "412")])
    assert _where(UPDATE)[0] == _where(TASK)[0], "claim: the task and the update are not one item"
    with _operation(TASK) as node:
        assert _status(node["responses"], "412") is None, "claim: the task GET documents a 412"
        node["responses"]["412"] = stale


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
    """Set `x-kroker-scenario` on an example file of the data plane that carries none."""
    file = reader.EXAMPLES / name
    assert file.is_file(), f"claim: api/examples/data-plane/{name} is absent"
    with _edit(file) as document:
        assert SCENARIO not in document, f"claim: {name} already names a scenario"
        document[SCENARIO] = scenario


# C01 — a path item emptied, `/recall: {}`: H01, H02, H05, H07, H12 fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {"H01": h01, "H02": h02, "H05": h05, "H07": h07, "H12": h12}
    with _claimed(tmp_path, monkeypatch, "the recall's item is empty", **rows):
        _emptied()


# C02 — `memory_listRecall` set under `/board/projects`: H01 fails, the tooth alone.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the recall stands on the projects' item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01):
        _moved()


# C03 — `x-kroker-principal: person` removed from the update, its 403 kept: H03 fails.
def test_c03_principal_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the update is not person-only and still documents a 403"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03):
        _unprincipled()


# C04 — a `par` value duplicated, the task GET's set on the events list too: H04 fails.
def test_c04_parity_duplicated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the task GET's parity value stands on the events list too"
    with _claimed(tmp_path, monkeypatch, claim, H04=h04):
        _par_doubled()


# C05 — a `par` value set on an unmarked row, `swarm_listActivity`: H03, H04 fail.
def test_c05_parity_on_unmarked_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the activity carries x-kroker-parity"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03, H04=h04):
        _par_on_activity()


# C06 — the permission swapped: `audit.read`, another domain's key of `permissions:`, set on the
# claim: H02, H06 fail.
def test_c06_permission_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the claim holds audit.read"
    with _claimed(tmp_path, monkeypatch, claim, H02=h02, H06=h06):
        _mark(CLAIM, PERMISSION, "audit.read")


# C07 — the `Idempotency-Key` removed from the claim, its 409 kept: H03 fails.
def test_c07_idempotency_key_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the claim takes no Idempotency-Key and still documents a 409"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03):
        _unheaded(CLAIM, "Idempotency-Key", "409")


# C08 — an operation without its 401, the stats': H05, H07 fail. One break, put alone for each
# row, each row on its own claim.
def test_c08_unauthenticated_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(STATS, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the stats are authenticated with no 401", removed, "H05", h05),
        ("the stats' response set holds no 401", removed, "H07", h07),
    )


# C09 — an example with the unregistered code `not_a_route`; a 404 example whose code is
# `not_a_person`: H10 fails, on each part alone.
def test_c09_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "an example's code is not_a_route",
            lambda: _shown_code("artifacts_listArtifacts", "401", "not_a_route"),
            ("H10",),
        ),
        (
            "a 404 example's code is not_a_person",
            lambda: _shown_code(TASK, "404", "not_a_person"),
            ("H10",),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H10=h10)


# C10 — a scenario of another task, AS-RD-02 (T062's own), set on a file of this task's;
# AS-RD-01 set on a second file of this task's: H11 fails.
def test_c10_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "a file of this task's names AS-RD-02",
            lambda: _scenario("artifacts/artifacts_getArtifact.ok.yaml", "AS-RD-02"),
            ("H11",),
        ),
        (
            "a second file names AS-RD-01",
            lambda: _scenario("memory/memory_listRecall.ok.yaml", "AS-RD-01"),
            ("H11",),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H11=h11)


# C11 — `If-Match` removed from the update, its 412 kept; a 412 added to the task GET: H03, H07
# fail. Each break alone fails its own row, the If-Match H03's and the 412 H07's; together both.
def test_c11_if_match_removed_or_stale_added(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parts: tuple[Part, ...] = (
        (
            "the update takes no If-Match and still documents a 412",
            lambda: _unheaded(UPDATE, "If-Match", "412"),
            ("H03",),
        ),
        ("the task GET documents a 412", _stale_task, ("H07",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H03=h03, H07=h07)


# C12 — the stream's `text/event-stream` replaced by `application/json` on the sessions stream:
# H12 fails.
def test_c12_stream_served_as_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the sessions stream serves application/json"
    with _claimed(tmp_path, monkeypatch, claim, H12=h12):
        _streamed_as_json()
