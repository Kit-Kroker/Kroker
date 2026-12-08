"""The metrics domain's documents, the refusals: what the happy rows must not let pass (T062).

Complements `test_metrics.py` (the reader and H01 to H06) and `test_metrics_documents.py` (H07 to
H13). This file pins C01 to C12 of Part D of `.workspace/tmp/2026-12-08-p7-T062-contract.md`,
written by qa-chaos. Each row copies what the named happy rows read under `tmp_path` (the control
plane's documents and examples, the oracle, the spec's directory), redirects the reader's path
constants and `_at` to that copy, first shows that the happy rows it names pass, then puts one
claim on the copy and requires those rows to fail. A row of two breaks puts them one at a time,
the copy restored between them. C04, C07, C08 and C11 pair each break with the rows that can read
it. A change to the path file rewrites the changed item's block alone, and only a block of the
domain's six items. C09 to C12 break the copy's metrics schemas and examples as the tree holds
them, and the tree holds none today: at RED the named rows fail on the copy as it stands, and no
stand-in is written. The tree's files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_metrics as reader
from tests.contracts import test_metrics_documents as documents
from tests.contracts.test_metrics import _example_files, _inline, _key, _locate, deref, load
from tests.contracts.test_metrics import (
    test_h01_the_six_items_are_full_and_the_six_equal_the_inventory as h01,
)
from tests.contracts.test_metrics import (
    test_h02_each_operation_declares_what_the_conventions_require as h02,
)
from tests.contracts.test_metrics import test_h03_the_six_carry_no_marks_and_no_parity as h03
from tests.contracts.test_metrics import (
    test_h04_the_scope_is_a_query_and_the_period_a_closed_three as h04,
)
from tests.contracts.test_metrics import (
    test_h05_every_operation_documents_a_401_and_none_is_public as h05,
)
from tests.contracts.test_metrics import (
    test_h06_the_permission_is_its_rows_and_an_oracle_key as h06,
)
from tests.contracts.test_metrics_documents import (
    test_h07_the_response_sets_are_the_d8_table as h07,
)
from tests.contracts.test_metrics_documents import (
    test_h08_the_three_problem_schemas_are_minted_and_register_their_codes as h08,
)
from tests.contracts.test_metrics_documents import (
    test_h09_the_entities_carry_their_members_and_none_is_free_text as h09,
)
from tests.contracts.test_metrics_documents import (
    test_h10_the_examples_are_referenced_named_and_one_per_code as h10,
)
from tests.contracts.test_metrics_documents import (
    test_h11_each_of_the_two_scenarios_stands_on_its_one_file as h11,
)
from tests.contracts.test_metrics_documents import (
    test_h12_the_period_is_a_closed_three_and_the_scope_is_refused_alone as h12,
)

Row = Callable[[], object]
Break = tuple[str, Callable[[], None]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]
Operation = tuple[str, str]

KPIS_PATH = "/metrics/kpis"
CLOSED_PATH = "/metrics/closed-runs"
RUN_TIME_PATH = "/metrics/run-time"
BY_SOURCE_PATH = "/metrics/by-source"
CHAIN_PATH = "/metrics/chain-vs-swarm"
DECISIONS_PATH = "/metrics/decisions"
KPIS = (KPIS_PATH, "get")
CLOSED = (CLOSED_PATH, "get")
RUN_TIME = (RUN_TIME_PATH, "get")
BY_SOURCE = (BY_SOURCE_PATH, "get")
DECISIONS = (DECISIONS_PATH, "get")
PERIOD = "period"
PROJECT = "project"
OPEN = "x-open-enum"
PRINCIPAL = "x-kroker-principal"
PERMISSION = "x-kroker-permission"
SCENARIO = "x-kroker-scenario"
PROBLEM = "application/problem+json"
OWN = "../components/schemas/metrics"
OTHER = "../components/schemas/agent-access"

# What the happy rows read: three directories and the oracle.
TREES = ("api/control-plane", "api/examples/control-plane", ".specify/specs/027-p7-console")
FILES = ("api/permissions.yaml",)
CONSTANTS = (
    "PATHS",
    "PATH_FILES",
    "SCHEMAS",
    "EXAMPLES",
    "CORE",
    "INVENTORY",
    "PERMISSIONS",
    "OPENAPI",
)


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
            assert path in reader.SIX, f"claim: {path} is not one of the metrics items"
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
    """One of the metrics operations, to change."""
    with _edit(reader.PATHS, *operation) as node:
        yield node


def _mark(operation: Operation, key: str, value: Any) -> None:
    with _operation(operation) as node:
        node[key] = value


def _parameter(parameters: list[Any], name: str) -> int:
    """Where in `parameters` the parameter `name` stands, a `$ref` followed to read it."""
    found = [at for at, p in enumerate(parameters) if deref(p, reader.PATHS).get("name") == name]
    assert found, f"claim: no parameter {name} to change"
    return found[0]


def _optional(operation: Operation, name: str) -> None:
    """Make the parameter optional on this operation alone: a sibling wins over a `$ref`'s
    target."""
    with _operation(operation) as node:
        parameters = node["parameters"]
        at = _parameter(parameters, name)
        parameters[at] = {**parameters[at], "required": False}


def _period_schema(operation: Operation, change: Callable[[dict[str, Any]], None]) -> None:
    """Change the schema of the operation's `period`, written out on this operation alone: the
    parameter inlined whole, so no `$ref` it shares with the others is touched."""
    with _operation(operation) as node:
        parameters = node["parameters"]
        at = _parameter(parameters, PERIOD)
        parameter = _inline(parameters[at], reader.PATHS)
        change(parameter["schema"])
        parameters[at] = parameter


def _unanswered(operation: Operation, status: str) -> None:
    """Remove the response `status` from the operation."""
    with _operation(operation) as node:
        responses = node["responses"]
        key = next((held for held in responses if str(held) == status), None)
        assert key is not None, f"claim: no {status} to remove"
        del responses[key]


def _answered(operation: Operation, status: str, carrier: str, code: str, title: str) -> None:
    """Add a problem response `status` with the schema `carrier` and one example of `code` to an
    operation that documents none."""
    name = carrier.rpartition("#/")[2]
    with _operation(operation) as node:
        assert status not in {str(held) for held in node["responses"]}, (
            f"claim: the operation already documents a {status}"
        )
        value = {"type": "about:blank", "title": title, "status": int(status), "code": code}
        node["responses"][status] = {
            "description": f"{title} ({code}).",
            "content": {
                PROBLEM: {
                    "schema": {"$ref": f"{carrier}#/{name}"},
                    "examples": {f"{code.replace('_', '-')}-{status}": {"value": value}},
                }
            },
        }


@contextmanager
def _example(name: str) -> Iterator[dict[str, Any]]:
    """The example file `name` of the metrics examples directory, to change."""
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
    assert file.is_file(), f"claim: components/schemas/metrics/{schema}.yaml is absent"
    document = load(file)
    found = [
        mapping["properties"]
        for mapping in _mappings(document)
        if isinstance(mapping.get("properties"), dict) and name in mapping["properties"]
    ]
    assert found, f"claim: {schema}.yaml spells no property {name}"
    yield found[0]
    _write(file, document)


def _empty_item() -> None:
    document = load(reader.PATHS)
    document[DECISIONS_PATH] = {}
    _write_paths(document)


def _move_by_source() -> None:
    """Set by source's get on the chain-vs-swarm item, whose `post` is free: all six stay."""
    document = load(reader.PATHS)
    assert "post" not in document[CHAIN_PATH], "claim: the chain-vs-swarm item already holds a post"
    document[CHAIN_PATH]["post"] = document[BY_SOURCE_PATH].pop("get")
    _write_paths(document)


def _person_only() -> None:
    _mark(KPIS, PRINCIPAL, "person")


def _forbidden() -> None:
    carrier = f"{OTHER}/Problem403PersonOnly.yaml"
    _answered(KPIS, "403", carrier, "not_a_person", "Forbidden")


def _person_only_kpis() -> None:
    """The KPIs made person-only whole: the mark and its 403, a P row invented."""
    _person_only()
    _forbidden()


def _open_period() -> None:
    _period_schema(DECISIONS, lambda schema: schema.update({OPEN: True}))


def _fourth_period() -> None:
    def added(schema: dict[str, Any]) -> None:
        assert "365d" not in schema["enum"], "claim: the period already admits 365d"
        schema["enum"] = [*schema["enum"], "365d"]

    _period_schema(RUN_TIME, added)


def _closed_period() -> None:
    """Give the closed runs the KPIs' `period`, written out whole: it takes none."""
    with _operation(KPIS) as node:
        parameters = node["parameters"]
        period = _inline(parameters[_parameter(parameters, PERIOD)], reader.PATHS)
    with _operation(CLOSED) as node:
        held = [deref(p, reader.PATHS).get("name") for p in node["parameters"]]
        assert PERIOD not in held, "claim: the closed runs already take a period"
        node["parameters"].append(period)


def _validated_closed() -> None:
    carrier = f"{OWN}/Problem422ValidationFailed.yaml"
    _answered(CLOSED, "422", carrier, "validation_failed", "Unprocessable Content")


def _periodic_closed() -> None:
    """The closed runs given a period whole: the parameter and its 422."""
    _closed_period()
    _validated_closed()


def _etag_kpis() -> None:
    """Give the KPIs' schema an `etag` property: an E row's field where no E row exists."""
    with _property("Kpis", PERIOD) as properties:
        assert "etag" not in properties, "claim: the KPIs' schema already holds an etag"
        properties["etag"] = {"type": "string", "pattern": "^\\S+$"}


def _stale_kpis() -> None:
    carrier = f"{OTHER}/Problem412StaleIfMatch.yaml"
    _answered(KPIS, "412", carrier, "stale_if_match", "Precondition Failed")


# C01 — an item of the six emptied, `/metrics/decisions: {}`: H01, H02, H04, H05, H07, H10, H12
# fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {
        "H01": h01,
        "H02": h02,
        "H04": h04,
        "H05": h05,
        "H07": h07,
        "H10": h10,
        "H12": h12,
    }
    with _claimed(tmp_path, monkeypatch, "the decisions' item is empty", **rows):
        _empty_item()


# C02 — `metrics_getBySource` set under `/metrics/chain-vs-swarm`: H01 fails, the tooth alone.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "by source stands on the chain-vs-swarm item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01):
        _move_by_source()


# C03 — `x-kroker-principal: person` set on the KPIs and a 403 added to it, a P row invented where
# no row of this task's carries the mark: H03, H07, H08 fail.
def test_c03_p_row_invented(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the KPIs are person-only: the mark and a 403"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03, H07=h07, H08=h08):
        _person_only_kpis()


# C04 — `period` made optional on the run time; a fourth value, `365d`, added to its enum: H04,
# H12 fail. Paired: the optional period is H04's, H12 reading no `required`; the fourth value is
# H04's and H12's.
def test_c04_period_optional_or_widened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def optional() -> None:
        _optional(RUN_TIME, PERIOD)

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the run time takes the period as optional", optional, "H04", h04),
        ("the run time's period admits 365d", _fourth_period, "H04", h04),
        ("the run time's period enum holds four", _fourth_period, "H12", h12),
    )


# C05 — `period` set on the closed runs and a 422 added to it: H04, H07, H12 fail.
def test_c05_period_on_closed_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the closed runs take a period and document a 422"
    with _claimed(tmp_path, monkeypatch, claim, H04=h04, H07=h07, H12=h12):
        _periodic_closed()


# C06 — the permission swapped: `audit.read`, another domain's key of `permissions:`, set on the
# decisions row: H02, H06 fail.
def test_c06_permission_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the decision waits hold audit.read"
    with _claimed(tmp_path, monkeypatch, claim, H02=h02, H06=h06):
        _mark(DECISIONS, PERMISSION, "audit.read")


# C07 — the `project` parameter made optional on by source; the 404 removed from the KPIs: H04;
# H07, H12 fail. Paired, each row on its own claim: the optional project is H04's; the removed 404
# is H07's and H12's.
def test_c07_project_optional_or_not_found_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def optional() -> None:
        _optional(BY_SOURCE, PROJECT)

    def removed() -> None:
        _unanswered(KPIS, "404")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("by source takes the project as optional", optional, "H04", h04),
        ("the KPIs' response set holds no 404", removed, "H07", h07),
        ("the KPIs document no 404", removed, "H12", h12),
    )


# C08 — an operation without its 401, the run time's: H05, H07 fail. One break, put alone for each
# row.
def test_c08_unauthenticated_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(RUN_TIME, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the run time is authenticated with no 401", removed, "H05", h05),
        ("the run time's response set holds no 401", removed, "H07", h07),
    )


# C09 — an example with the unregistered code `not_a_metric`; a 404 example whose code is
# `validation_failed`: H10 fails.
def test_c09_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("an example's code is not_a_metric", lambda: _shown_code(KPIS, "401", "not_a_metric")),
        (
            "a 404 example's code is validation_failed",
            lambda: _shown_code(KPIS, "404", "validation_failed"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H10=h10)


# C10 — a scenario of another task, AS-RD-01 (T063's own), set on a file of this task's; AS-RD-02
# set on a second file: H11 fails.
def test_c10_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("a file names AS-RD-01", lambda: _scenario("metrics_getRunTime.ok.yaml", "AS-RD-01")),
        (
            "a second file names AS-RD-02",
            lambda: _scenario("metrics_getClosedRunsPerWeek.ok.yaml", "AS-RD-02"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H11=h11)


# C11 — an `etag` added to the KPIs' schema, where no E row exists; a 412 added to the KPIs: H07,
# H09 fail. Paired: the etag is H09's, H07 reading no schema; the 412 is H07's, H09 reading no
# response.
def test_c11_etag_or_stale_invented(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the KPIs' schema holds an etag", _etag_kpis, "H09", h09),
        ("the KPIs document a 412", _stale_kpis, "H07", h07),
    )


# C12 — the `period` enum marked open, `x-open-enum: true`, on the decision waits: H12 fails.
def test_c12_period_marked_open(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the decision waits' period is an open enum"
    with _claimed(tmp_path, monkeypatch, claim, H12=h12):
        _open_period()
