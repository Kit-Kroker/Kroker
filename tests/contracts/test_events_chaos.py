"""The events documents, the refusals: what the rows H01 to H10 must not let pass (T053).

Complements `test_events.py` (the reader, H01 to H04) and `test_events_documents.py` (H05 to H10).
This file pins C01 to C10 of Part D of `.workspace/tmp/2026-12-03-p7-T053-contract.md`, written by
qa-chaos. Each row copies what the named happy rows read under `tmp_path` (the control plane's
documents and examples, the oracle, the spec's directory), redirects the path constants and `_at`
to that copy, on both happy modules, first shows that the happy row it names passes, then puts one
claim on the copy and requires that row to fail. A row of several breaks puts them one at a time,
the copy restored between them; C10 pairs each of its breaks with the one row that must refuse it.
C07 and C08 break the copy's events examples directory as the tree holds it. The tree's files are
only read.
"""

import json
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_events as reader
from tests.contracts import test_events_documents as documents
from tests.contracts.test_events import (
    _example_files,
    _key,
    _locate,
    _named,
    load,
)
from tests.contracts.test_events import (
    test_h01_the_path_file_holds_the_roots_one_ref_the_inventorys_row_and_no_empty_item as h1,
)
from tests.contracts.test_events import (
    test_h02_the_operation_declares_what_the_conventions_require as h2,
)
from tests.contracts.test_events import (
    test_h03_the_mark_is_the_parity_route_alone_and_no_write_mark as h3,
)
from tests.contracts.test_events import (
    test_h04_the_response_is_the_event_stream_of_hints_and_the_refusals as h4,
)
from tests.contracts.test_events_documents import (
    test_h05_each_example_is_frame_text_whose_data_holds_an_event_hint as h5,
)
from tests.contracts.test_events_documents import (
    test_h06_each_frame_carries_its_sequence_and_type_and_no_free_text as h6,
)
from tests.contracts.test_events_documents import (
    test_h07_the_ok_file_has_two_frames_and_the_resumed_file_resumes as h7,
)
from tests.contracts.test_events_documents import (
    test_h08_the_header_is_an_optional_int64_minimum_zero_with_an_example as h8,
)
from tests.contracts.test_events_documents import (
    test_h09_the_two_problem_schemas_wrap_core_and_each_is_referenced_by_its_response as h9,
)
from tests.contracts.test_events_documents import (
    test_h10_the_examples_are_referenced_and_named_for_their_responses as h10,
)

Row = Callable[[], object]
Break = tuple[str, Callable[[], None]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]

ROUTE = "/events"
MOVED = "/events/stream"
OP = (ROUTE, "get")
MEDIA = "text/event-stream"
UNAUTHENTICATED = "Problem401Unauthenticated"
OK = f"{documents.STREAM}.ok.yaml"
REFUSED_401 = f"{documents.STREAM}.unauthenticated-401.yaml"

# What the happy rows read: three directories and the oracle.
TREES = ("api/control-plane", "api/examples/control-plane", ".specify/specs/027-p7-console")
FILES = ("api/permissions.yaml",)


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

    core, examples = moved(reader.CORE), moved(reader.EXAMPLES)
    for name in ("PATHS", "SCHEMAS", "INVENTORY", "PERMISSIONS", "OPENAPI", "SPEC", "TASKS"):
        monkeypatch.setattr(reader, name, moved(getattr(reader, name)))
    for module in (reader, documents):
        monkeypatch.setattr(module, "ROOT", root)
        monkeypatch.setattr(module, "CORE", core)
        monkeypatch.setattr(module, "EXAMPLES", examples)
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
    """The bytes of every file a break writes: the path file, the schemas and the examples."""
    schemas = (reader.SCHEMAS / reader.DOMAIN).glob("*.yaml")
    files = [reader.PATHS, *schemas, *_example_files(reader.ROOT)]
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
    """The shape of a row whose breaks each have a row of their own: every named row passing on the
    copy first, then each break alone on the restored copy, its own row failing."""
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


@contextmanager
def _edit(file: Path, *keys: str) -> Iterator[Any]:
    """The node `keys` lead to, `$ref`s followed; what the body does to it is written back."""
    where, trail = _spot(file, *keys)
    document = load(where)
    node: Any = document
    for key in trail:
        node = _get(node, key)
    yield node
    where.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), "utf-8")


@contextmanager
def _operation() -> Iterator[dict[str, Any]]:
    """The stream's operation, to change."""
    with _edit(reader.PATHS, *OP) as operation:
        yield operation


def _mark(key: str, value: Any) -> None:
    with _operation() as operation:
        operation[key] = value


def _unmark(key: str) -> None:
    with _operation() as operation:
        del operation[key]


def _empty_item() -> None:
    document = load(reader.PATHS)
    document[ROUTE] = {}
    reader.PATHS.write_text(yaml.safe_dump(document, sort_keys=False), "utf-8")


def _move_item() -> None:
    document = load(reader.PATHS)
    document[MOVED] = document.pop(ROUTE)
    reader.PATHS.write_text(yaml.safe_dump(document, sort_keys=False), "utf-8")


def _rename_events(name: str) -> None:
    """Set `x-kroker-events` to `name` wherever the 200 or its media type carries it."""
    with _edit(reader.PATHS, *OP, "responses", "200") as response:
        holders = [response, response["content"][MEDIA]]
        carrying = [holder for holder in holders if "x-kroker-events" in holder]
        assert carrying, "claim: the 200 carries no x-kroker-events to rename"
        for holder in carrying:
            holder["x-kroker-events"] = name


@contextmanager
def _stream_schema() -> Iterator[dict[str, Any]]:
    """The schema of the stream's media type, to change."""
    with _edit(reader.PATHS, *OP, "responses", "200", "content", MEDIA, "schema") as schema:
        yield schema


def _unclassed() -> None:
    with _stream_schema() as schema:
        del schema[reader.MARKER]


def _classed(letter: str) -> None:
    with _stream_schema() as schema:
        schema[reader.MARKER] = letter


@contextmanager
def _example(name: str) -> Iterator[dict[str, Any]]:
    """The example file `name` where the rows now read examples, to change."""
    with _edit(documents.EXAMPLES / name) as document:
        yield document


def _line(prefix: str, change: Callable[[str], str]) -> None:
    """Change what follows `prefix` on the first such line of the ok file's frame text."""
    with _example(OK) as document:
        lines = document["value"].split("\n")
        index = next(at for at, line in enumerate(lines) if line.startswith(prefix))
        lines[index] = prefix + change(lines[index].removeprefix(prefix))
        document["value"] = "\n".join(lines)


def _with_text(data: str) -> str:
    return json.dumps({**json.loads(data), "text": "Pat wrote: ship it today"})


def _scenario_moved() -> None:
    """Take the scenario off the ok file and put it on the 401's."""
    with _example(OK) as document:
        scenario = document.pop("x-kroker-scenario")
    with _example(REFUSED_401) as document:
        document["x-kroker-scenario"] = scenario


def _scenario_labelled(label: str) -> None:
    with _example(OK) as document:
        document["x-kroker-scenario"] = label


def _add_403() -> None:
    """Document a 403 admitting `not_a_person`, over core's Problem."""
    code = {"type": "string", "enum": ["not_a_person"], "x-open-enum": True}
    shape = {"type": "object", "properties": {"status": {"const": 403}, "code": code}}
    schema = {"allOf": [{"$ref": "../components/schemas/core/core.yaml#/Problem"}, shape]}
    media = {"application/problem+json": {"schema": schema}}
    with _edit(reader.PATHS, *OP, "responses") as responses:
        responses["403"] = {"description": "Not a person.", "content": media}


def _widen_401() -> None:
    """Let the 401's schema admit a second registered code."""
    with _edit(_named(reader.ROOT, UNAUTHENTICATED), UNAUTHENTICATED) as schema:
        owner = next(member for member in schema["allOf"] if "properties" in member)
        owner["properties"]["code"]["enum"].append("not_a_person")


# C01 — the item emptied, `/events: {}`: H01, H02, H03, H04, H08, H10 fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {"H01": h1, "H02": h2, "H03": h3, "H04": h4, "H08": h8, "H10": h10}
    with _claimed(tmp_path, monkeypatch, "the one item is empty", **rows):
        _empty_item()


# C02 — the operation moved to a second path, `/events/stream`: H01 fails.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the item is /events/stream", H01=h1):
        _move_item()


# C03 — `x-kroker-parity` dropped; set to `/events/stream`; set twice, as a list: H03 fails.
def test_c03_parity_dropped_moved_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("the parity is dropped", lambda: _unmark(reader.PARITY)),
        ("the parity names /events/stream", lambda: _mark(reader.PARITY, MOVED)),
        ("the parity names /events twice", lambda: _mark(reader.PARITY, [ROUTE, ROUTE])),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3)


# C04 — `x-kroker-permission` set to `chat.post`; to a word the oracle does not hold: H02 fails.
def test_c04_permission_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("the stream asks chat.post", lambda: _mark("x-kroker-permission", "chat.post")),
        ("the stream asks events.peek", lambda: _mark("x-kroker-permission", "events.peek")),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H02=h2)


# C05 — `x-kroker-events` set to `EventHints`, a name core does not hold: H04 fails.
def test_c05_events_unknown_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "x-kroker-events says EventHints", H04=h4):
        _rename_events("EventHints")


# C06 — the media type's `schema` without a content class; its class set to B: H04 fails.
def test_c06_schema_unclassed_or_b(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("the stream's schema declares no class", _unclassed),
        ("the stream's schema declares B", lambda: _classed("B")),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H04=h4)


# C07 — a frame's `data:` carries a `text` field, free text on the wire: H05, H06 fail.
def test_c07_frame_with_free_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "a frame carries a text field", H05=h5, H06=h6):
        _line("data: ", _with_text)


# C08 — a frame's `id:` not its hint's `sequence`; its `event:` not its `type`: H06 fails.
def test_c08_frame_id_or_event_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("a frame's id is astray", lambda: _line("id: ", lambda held: str(int(held) + 100))),
        ("a frame's event is astray", lambda: _line("event: ", lambda held: f"{held}.late")),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H06=h6)


# C09 — `x-kroker-scenario` moved off the `ok` file; set to a free-text label: H07 fails.
def test_c09_scenario_moved_or_labelled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("the ok file's scenario is on the 401's", _scenario_moved),
        ("the ok file names a label", lambda: _scenario_labelled("a teammate starts a run")),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H07=h7)


# C10 — a 403 `not_a_person` added; the 401's enum widened to two codes: H04, H09 fail.
# Paired: the 403 is H04's, the widened enum H09's, each alone on the restored copy.
def test_c10_refusals_widened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("a 403 not_a_person is documented", _add_403, "H04", h4),
        ("the 401 admits two codes", _widen_401, "H09", h9),
    )
