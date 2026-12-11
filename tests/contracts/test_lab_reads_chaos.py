"""The data plane's Lab reads, the refusals: what the happy rows must not let pass (T065).

Complements `test_lab_reads.py` (the reader and H01 to H06) and `test_lab_reads_documents.py`
(H07 to H12). This file pins C01 to C12 of Part D of `.workspace/tmp/2026-12-10-p7-T065-
contract.md`, written by qa-chaos. Each row copies what the named happy rows read under
`tmp_path` (the data plane's root, path files, schemas and examples, the control plane's
documents, the inventory's directory and the oracle), redirects the three modules' path constants
and readers to that copy, first shows that the happy rows it names pass, then puts one claim on
the copy and requires those rows to fail. A row of two breaks puts each alone on the restored
copy, its own rows failing, then both together, every named row failing. C08 puts its one break
alone for each row. A change is written only into the copy's data plane or its Lab examples. The
tree holds none of the Lab's documents today: at RED the named rows fail on the copy as it stands,
and no stand-in is written. The tree's files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_data_plane as plane
from tests.contracts import test_lab_reads as reader
from tests.contracts import test_lab_reads_documents as documents
from tests.contracts.test_lab_reads import _locate, lab_operations, load
from tests.contracts.test_lab_reads import (
    test_h01_the_seven_items_are_full_and_the_seven_equal_the_inventory as h01,
)
from tests.contracts.test_lab_reads import (
    test_h02_each_operation_declares_what_the_conventions_require as h02,
)
from tests.contracts.test_lab_reads import (
    test_h03_no_mark_is_on_any_of_the_seven as h03,
)
from tests.contracts.test_lab_reads import (
    test_h04_the_paths_and_queries_are_the_inventorys as h04,
)
from tests.contracts.test_lab_reads import (
    test_h05_every_operation_documents_a_401_and_none_is_public as h05,
)
from tests.contracts.test_lab_reads import (
    test_h06_the_permissions_are_the_rows_and_oracle_keys as h06,
)
from tests.contracts.test_lab_reads_documents import (
    test_h07_the_response_sets_are_the_d8_table as h07,
)
from tests.contracts.test_lab_reads_documents import (
    test_h08_the_domain_mints_its_problem_schemas_and_they_register as h08,
)
from tests.contracts.test_lab_reads_documents import (
    test_h09_the_entities_carry_their_members_and_their_refs as h09,
)
from tests.contracts.test_lab_reads_documents import (
    test_h10_the_examples_are_referenced_named_and_one_per_code as h10,
)
from tests.contracts.test_lab_reads_documents import (
    test_h11_each_of_the_seven_scenarios_stands_on_its_one_file as h11,
)

Row = Callable[[], object]
Part = tuple[str, Callable[[], None], tuple[str, ...]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]

EXPERIMENTS = "lab_listExperiments"
EXPERIMENT = "lab_getExperiment"
ISLANDS = "lab_listIslands"
RULES = "lab_getRules"
FINALISTS = "lab_listFinalists"
HEALTH_PATH = "/lab/health"
ISLANDS_PATH = "/lab/islands"
EXPERIMENT_PATH = "/lab/experiments/{experiment_id}"
RENAMED_PATH = "/lab/experiments/{exp_id}"
PRINCIPAL = "x-kroker-principal"
PERMISSION = "x-kroker-permission"
PARITY = "x-kroker-parity"
SCENARIO = "x-kroker-scenario"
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
ROOTED = ("inventory_rows", "_root_refs", "lab_items", "lab_operations")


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
    """Write a changed document back, and only into the copy's data plane or Lab examples."""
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
        (path, method) for method, path, op, _ in lab_operations() if op.get("operationId") == oid
    ]
    assert len(found) == 1, f"claim: {oid} stands {len(found)} times on the copy"
    path, method = found[0]
    return path, method.lower()


@contextmanager
def _operation(oid: str) -> Iterator[dict[str, Any]]:
    """One of the seven operations, in the path file, to change."""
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


def _emptied() -> None:
    """The health's item emptied in the path file, `/lab/health: {}`."""
    file, trail = _spot(reader.OPENAPI, "paths", HEALTH_PATH)
    document = load(file)
    document[trail[0]] = {}
    _write(file, document)


def _moved() -> None:
    """Set the finalists' get on the islands' item, whose `post` is free."""
    path, method = _where(FINALISTS)
    with _operation(FINALISTS) as node:
        operation = deepcopy(node)
    with _edit(reader.OPENAPI, "paths", path) as item:
        del item[method]
    with _edit(reader.OPENAPI, "paths", ISLANDS_PATH) as item:
        assert "post" not in item, "claim: the islands' item already holds a post"
        item["post"] = operation


def _added(oid: str, key: str, value: str) -> None:
    """Add the mark `key` to an operation that carries none."""
    with _operation(oid) as node:
        assert key not in node, f"claim: {oid} already carries {key}"
        node[key] = value


def _renamed() -> None:
    """The experiment's path set with `{exp_id}` for `{experiment_id}`: the path file's key, the
    root's key and its `$ref`. The parameter's declaration is left as it is."""
    file, trail = _spot(reader.OPENAPI, "paths", EXPERIMENT_PATH)
    assert trail == (EXPERIMENT_PATH,), f"claim: the experiment's item stands at {trail}"
    items = load(file)
    renamed = {RENAMED_PATH if key == EXPERIMENT_PATH else key: item for key, item in items.items()}
    _write(file, renamed)
    root = load(reader.OPENAPI)
    paths: dict[str, Any] = {}
    for key, item in root["paths"].items():
        if key == EXPERIMENT_PATH:
            paths[RENAMED_PATH] = {"$ref": item["$ref"].replace("{experiment_id}", "{exp_id}")}
        else:
            paths[key] = item
    root["paths"] = paths
    _write(reader.OPENAPI, root)


def _entity(name: str) -> tuple[Path, tuple[str, ...]]:
    """An entity's file in the copy, and the keys to its schema: under the file's own stem when
    that is the document's only key, else the document itself."""
    file = reader.SCHEMAS / f"{name}.yaml"
    assert file.is_file(), f"claim: the entity {name} is absent"
    return file, (name,) if list(load(file)) == [name] else ()


def _inlined() -> None:
    """`ExperimentSummary.hidden` spelled as a bare number, the sentinel's `$ref` gone."""
    file, keys = _entity("ExperimentSummary")
    with _edit(file, *keys, "properties") as properties:
        assert "$ref" in properties["hidden"], "claim: hidden is not the sentinel by $ref"
        properties["hidden"] = {"type": "number"}


def _bucketed() -> None:
    """A `bucket` property given to the Hidden tier's branch of `CaseSet`."""
    file, keys = _entity("CaseSet")
    where, trail = _spot(file, *keys, "oneOf")
    branches: Any = load(where)
    for key in trail:
        branches = _get(branches, key)
    found = []
    for at in range(len(branches)):
        with _edit(file, *keys, "oneOf", str(at)) as branch:
            if "hidden_count" in branch.get("properties", {}):
                assert "bucket" not in branch["properties"], "claim: it already holds a bucket"
                branch["properties"]["bucket"] = {"type": "string", "x-kroker-content-class": "A"}
                found.append(at)
    assert len(found) == 1, f"claim: {len(found)} branches of CaseSet hold hidden_count"


def _five_tiles() -> None:
    """`LabHealth.tiles` bounded at five where it was six."""
    file, keys = _entity("LabHealth")
    with _edit(file, *keys, "properties", "tiles") as tiles:
        assert tiles.get("minItems") == tiles.get("maxItems") == 6, "claim: the tiles are not six"
        tiles["minItems"] = tiles["maxItems"] = 5


def _example_of(oid: str, status: str) -> Path:
    """The file the first example of the operation's response `status` is `$ref`'d from."""
    path, method = _where(oid)
    media = PROBLEM if status.startswith("4") else "application/json"
    keys = ("paths", path, method, "responses", status, "content", media, "examples")
    file, trail = _spot(reader.OPENAPI, *keys)
    node: Any = load(file)
    for key in trail:
        node = _get(node, key)
    return _spot(reader.OPENAPI, *keys, str(next(iter(node))))[0]


def _shown_code(oid: str, status: str, code: str) -> None:
    """Give the first example of the operation's response `status` the code `code`."""
    with _edit(_example_of(oid, status), "value") as value:
        value["code"] = code


def _scenario(oid: str, status: str, scenario: str) -> None:
    """Set `x-kroker-scenario` on an example file of this task's that carries none."""
    file = _example_of(oid, status)
    with _edit(file) as document:
        assert SCENARIO not in document, f"claim: {file.name} already names a scenario"
        document[SCENARIO] = scenario


# C01 — a path item emptied, `/lab/health: {}`: H01, H06, H10 fail (the cell as MEND-3 ruled it).
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the health's item is empty"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01, H06=h06, H10=h10):
        _emptied()


# C02 — `lab_listFinalists` set under `/lab/islands`: H01 fails.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the finalists stand on the islands' item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01):
        _moved()


# C03 — `x-kroker-principal: person` added to a read, the experiment's: H03 fails.
def test_c03_principal_on_a_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the experiment's read is person-only"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03):
        _added(EXPERIMENT, PRINCIPAL, "person")


# C04 — an `x-kroker-parity` line added to a read, the islands': H03 fails.
def test_c04_parity_on_a_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the islands' read carries x-kroker-parity"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03):
        _added(ISLANDS, PARITY, "/lab/islands")


# C05 — `{experiment_id}` of the experiment's path set as `{exp_id}`: H01, H04 fail.
def test_c05_path_parameter_renamed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the experiment's path spells {exp_id}"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01, H04=h04):
        _renamed()


# C06 — the permission swapped: `audit.read`, another domain's key of `permissions:`, set on the
# rules: H02, H06 fail.
def test_c06_permission_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the rules hold audit.read"
    with _claimed(tmp_path, monkeypatch, claim, H02=h02, H06=h06):
        _mark(RULES, PERMISSION, "audit.read")


# C07 — the sentinel inlined on `ExperimentSummary`'s `hidden`, a bare number: H09 fails.
def test_c07_sentinel_inlined(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the summary's hidden is a bare number"
    with _claimed(tmp_path, monkeypatch, claim, H09=h09):
        _inlined()


# C08 — an operation without its 401, the finalists': H05, H07 fail. One break, put alone
# for each row, each row on its own claim.
def test_c08_unauthenticated_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(FINALISTS, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the finalists are authenticated with no 401", removed, "H05", h05),
        ("the finalists' response set holds no 401", removed, "H07", h07),
    )


# C09 — an example with the unregistered code `not_a_route`; a 404 example whose code is
# `validation_failed`: H08 fails.
def test_c09_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "an example's code is not_a_route",
            lambda: _shown_code(EXPERIMENTS, "401", "not_a_route"),
            ("H08",),
        ),
        (
            "a 404 example's code is validation_failed",
            lambda: _shown_code(EXPERIMENT, "404", "validation_failed"),
            ("H08",),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H08=h08)


# C10 — a scenario of another task, AS-BRN-01 (T064's own), set on a file of this task's;
# AS-LAB-01 set on a second file of this task's: H11 fails.
def test_c10_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        (
            "a file of this task's names AS-BRN-01",
            lambda: _scenario(ISLANDS, "401", "AS-BRN-01"),
            ("H11",),
        ),
        (
            "a second file names AS-LAB-01",
            lambda: _scenario(FINALISTS, "401", "AS-LAB-01"),
            ("H11",),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H11=h11)


# C11 — the Hidden case set given a `bucket`, beyond counts and refresh date: H09 fails.
def test_c11_hidden_set_bucketed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the Hidden case set holds a bucket"
    with _claimed(tmp_path, monkeypatch, claim, H09=h09):
        _bucketed()


# C12 — the health's tiles made five, the gate-refusals tile dropped: H09 fails.
def test_c12_tiles_made_five(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the health holds five tiles"
    with _claimed(tmp_path, monkeypatch, claim, H09=h09):
        _five_tiles()
