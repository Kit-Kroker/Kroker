"""The factory pipelines' documents, the refusals: what H01 to H16 must not let pass (T054).

Complements `test_factory_pipelines.py` (the reader, H01 to H09) and
`test_factory_pipelines_documents.py` (H10 to H16). This file pins C01 to C16 of Part D of
`.workspace/tmp/2026-12-04-p7-T054-contract.md`, written by qa-chaos. Each row copies what the
named happy rows read under `tmp_path` (the control plane's documents and examples, the oracle,
the spec's directory), redirects the reader's path constants and `_at` to that copy, first shows
that the happy rows it names pass, then puts one claim on the copy and requires those rows to
fail. A row of several breaks puts them one at a time, the copy restored between them; C08 and C09
put their one break once for each of their two rows. C10 to C13, C15 and C16 break the copy's
factory schemas and examples as the tree holds them. No row breaks an item of T055's. The tree's
files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_factory_pipelines as reader
from tests.contracts import test_factory_pipelines_documents as documents
from tests.contracts.test_factory_pipelines import (
    _example_files,
    _key,
    _locate,
    deref,
    load,
)
from tests.contracts.test_factory_pipelines import (
    test_h01_the_path_file_holds_the_roots_twenty_refs_and_the_nines_full_rows as h1,
)
from tests.contracts.test_factory_pipelines import (
    test_h02_each_operation_declares_what_the_conventions_require as h2,
)
from tests.contracts.test_factory_pipelines import (
    test_h03_the_marks_are_the_inventory_rows_and_no_parity as h3,
)
from tests.contracts.test_factory_pipelines import (
    test_h04_the_person_only_rows_admit_no_other_principal as h4,
)
from tests.contracts.test_factory_pipelines import (
    test_h05_the_idempotent_rows_take_the_key_and_document_a_conflict as h5,
)
from tests.contracts.test_factory_pipelines import (
    test_h06_the_editable_rows_take_if_match_and_document_a_stale_write as h6,
)
from tests.contracts.test_factory_pipelines import (
    test_h07_every_unsafe_operation_admits_csrf_rejected as h7,
)
from tests.contracts.test_factory_pipelines import (
    test_h08_every_operation_documents_a_401_and_none_is_public as h8,
)
from tests.contracts.test_factory_pipelines import (
    test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key as h9,
)
from tests.contracts.test_factory_pipelines_documents import (
    test_h10_the_response_sets_are_the_d8_table as h10,
)
from tests.contracts.test_factory_pipelines_documents import (
    test_h11_the_seven_problem_schemas_wrap_core_and_admit_registered_codes as h11,
)
from tests.contracts.test_factory_pipelines_documents import (
    test_h12_the_entities_carry_their_fields_and_the_classes_are_d_or_none as h12,
)
from tests.contracts.test_factory_pipelines_documents import (
    test_h13_the_examples_are_referenced_named_and_one_per_code as h13,
)
from tests.contracts.test_factory_pipelines_documents import (
    test_h14_each_of_the_eight_scenarios_stands_on_its_one_file as h14,
)

Row = Callable[[], object]
Break = tuple[str, Callable[[], None]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]
Operation = tuple[str, str]

PIPELINE = "/pipelines/{pipeline_id}"
MEASURE_PATH = f"{PIPELINE}/draft/measure"
MEASUREMENT_PATH = "/measurements/{run_id}"
LIST = ("/pipelines", "get")
CREATE = ("/pipelines", "post")
GET = (PIPELINE, "get")
UPDATE = (f"{PIPELINE}/draft", "patch")
DISCARD = (f"{PIPELINE}/draft", "delete")
MEASURE = (MEASURE_PATH, "post")
PUBLISH = (f"{PIPELINE}/publish", "post")
LIVE = (f"{PIPELINE}/live", "put")
PROBLEM = "application/problem+json"

# What the happy rows read: three directories and the oracle.
TREES = ("api/control-plane", "api/examples/control-plane", ".specify/specs/027-p7-console")
FILES = ("api/permissions.yaml",)
CONSTANTS = (
    "PATHS",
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
    """Copy what the rows read under `tmp_path`, and point both happy modules at the copy."""
    tree = reader.ROOT
    root = (tmp_path / "tree").resolve()
    for name in TREES:
        shutil.copytree(tree / name, root / name)
    for name in FILES:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tree / name, root / name)
    for name in CONSTANTS:
        monkeypatch.setattr(reader, name, root / getattr(reader, name).relative_to(tree))
    monkeypatch.setattr(reader, "ROOT", root)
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


def _write(file: Path, document: Any) -> None:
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


@contextmanager
def _operation(operation: Operation) -> Iterator[dict[str, Any]]:
    """One of the pipelines' operations, to change."""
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
    document[MEASURE_PATH] = {}
    _write(reader.PATHS, document)


def _move_measurement() -> None:
    """Set the measurement GET on the pipeline's item, under `head`: the item's `get` is taken,
    and all twelve operations must stay."""
    document = load(reader.PATHS)
    assert "head" not in document[PIPELINE], "claim: the pipeline item already holds a head"
    document[PIPELINE]["head"] = document[MEASUREMENT_PATH].pop("get")
    _write(reader.PATHS, document)


def _swap_permissions() -> None:
    _mark(CREATE, "x-kroker-permission", "pipeline.measure")
    _mark(MEASURE, "x-kroker-permission", "pipeline.edit")


def _narrow_person_only() -> None:
    """Take `not_in_mapped_role` out of the enum of the publish's 403 schema."""
    keys = (*PUBLISH, "responses", "403", "content", PROBLEM, "schema")
    with _edit(reader.PATHS, *keys) as schema:
        owner = next(member for member in schema["allOf"] if "properties" in member)
        owner["properties"]["code"]["enum"].remove("not_in_mapped_role")


@contextmanager
def _example(name: str) -> Iterator[dict[str, Any]]:
    """The example file `name` where the rows now read examples, to change."""
    with _edit(reader.EXAMPLES / name) as document:
        yield document


def _unregistered_code() -> None:
    with _example("factory_publishPipeline.not-in-mapped-role-403.yaml") as document:
        document["value"]["code"] = "not_a_role"


def _wrong_412_code() -> None:
    """Give the first example of the update's 412 the 409's code."""
    keys = (*UPDATE, "responses", "412", "content", PROBLEM, "examples")
    file, trail = _spot(reader.PATHS, *keys)
    node: Any = load(file)
    for key in trail:
        node = _get(node, key)
    with _edit(reader.PATHS, *keys, next(iter(node)), "value") as value:
        value["code"] = "idempotency_mismatch"


def _scenario(name: str, scenario: str) -> None:
    """Set `x-kroker-scenario` on a file that carries none."""
    with _example(name) as document:
        assert "x-kroker-scenario" not in document, f"claim: {name} already names a scenario"
        document["x-kroker-scenario"] = scenario


def _measured_and_unmeasured() -> None:
    with _example("factory_publishPipeline.ok.yaml") as document:
        value = document["value"]
        assert "measurement_id" in value, "claim: the ok example names no measurement_id"
        value["unmeasured"] = True


def _miscounted() -> None:
    with _example("factory_getPipelineDraft.three-changes.yaml") as document:
        document["value"]["change_count"] += 1


def _named_member(node: Any) -> dict[str, Any] | None:
    """The first `properties` mapping under `node`, in document order, that holds `name`."""
    if isinstance(node, dict):
        properties = node.get("properties")
        if isinstance(properties, dict) and "name" in properties:
            return properties
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
    return next((found for found in map(_named_member, children) if found is not None), None)


def _class_b_name() -> None:
    """Mark `Pipeline`'s `name` class B where `Pipeline.yaml` spells the property."""
    file = reader.FACTORY / "Pipeline.yaml"
    document = load(file)
    properties = _named_member(document)
    assert properties is not None, "claim: Pipeline.yaml spells no property name"
    properties["name"][reader.MARKER] = "B"
    _write(file, document)


# C01 — an item of the nine emptied, `/pipelines/{pipeline_id}/draft/measure: {}`: H01, H02,
# H03, H07, H08, H10 fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {"H01": h1, "H02": h2, "H03": h3, "H07": h7, "H08": h8, "H10": h10}
    with _claimed(tmp_path, monkeypatch, "the measure's item is empty", **rows):
        _empty_item()


# C02 — `factory_getMeasurement` moved under `/pipelines/{pipeline_id}`: H01 fails.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the measurement GET stands on the pipeline's item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h1):
        _move_measurement()


# C03 — `x-kroker-principal` dropped from publish; dropped from set-live: H03, H04 fail.
def test_c03_principal_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mark = "x-kroker-principal"
    breaks: tuple[Break, ...] = (
        ("publish asks no person", lambda: _unmark(PUBLISH, mark)),
        ("set-live asks no person", lambda: _unmark(LIVE, mark)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3, H04=h4)


# C04 — `Idempotency-Key` made optional on create; dropped from measure: H03, H05 fail.
def test_c04_key_optional_or_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    header = "Idempotency-Key"
    breaks: tuple[Break, ...] = (
        ("create takes the key as optional", lambda: _optional(CREATE, header)),
        ("measure takes no key", lambda: _headerless(MEASURE, header)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3, H05=h5)


# C05 — `If-Match` made optional on the update; dropped from the discard: H03, H06 fail.
def test_c05_if_match_optional_or_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("the update takes If-Match as optional", lambda: _optional(UPDATE, "If-Match")),
        ("the discard takes no If-Match", lambda: _headerless(DISCARD, "If-Match")),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3, H06=h6)


# C06 — `x-kroker-editable` dropped from set-live; set on the pipeline GET: H03 fails.
def test_c06_editable_dropped_or_added(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mark = "x-kroker-editable"
    breaks: tuple[Break, ...] = (
        ("set-live is not editable", lambda: _unmark(LIVE, mark)),
        ("the pipeline GET is editable", lambda: _mark(GET, mark, True)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3)


# C07 — `pipeline.measure` set on the create and `pipeline.edit` on the measure: H02, H09 fail.
def test_c07_permissions_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "create and measure hold each other's permission"
    with _claimed(tmp_path, monkeypatch, claim, H02=h2, H09=h9):
        _swap_permissions()


# C08 — the discard's CSRF 403 removed: H07, H10 fail. One break, put alone for each row: the
# missing code is H07's, the removed response H10's.
def test_c08_csrf_refusal_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(DISCARD, "403")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the discard admits no csrf_rejected", removed, "H07", h7),
        ("the discard's response set holds no 403", removed, "H10", h10),
    )


# C09 — the list's 401 removed: H08, H10 fail. One break, put alone for each row.
def test_c09_unauthenticated_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(LIST, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the list is authenticated with no 401", removed, "H08", h8),
        ("the list's response set holds no 401", removed, "H10", h10),
    )


# C10 — the publish's 403 enum narrowed, `not_in_mapped_role` removed: H11 fails.
def test_c10_person_only_narrowed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the publish's 403 no longer admits not_in_mapped_role"
    with _claimed(tmp_path, monkeypatch, claim, H11=h11):
        _narrow_person_only()


# C11 — an example with the unregistered code `not_a_role`; a 412 example whose code is
# `idempotency_mismatch`: H13 fails.
def test_c11_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("an example's code is not_a_role", _unregistered_code),
        ("a 412 example's code is idempotency_mismatch", _wrong_412_code),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H13=h13)


# C12 — T055's AS-FAC-05 set on a file; AS-EXIT2-03 set on a second file: H14 fails.
def test_c12_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        (
            "a file names AS-FAC-05",
            lambda: _scenario("factory_listPipelines.ok.yaml", "AS-FAC-05"),
        ),
        (
            "a second file names AS-EXIT2-03",
            lambda: _scenario("factory_getPipelineVersion.ok.yaml", "AS-EXIT2-03"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H14=h14)


# C13 — the publish's `ok` example carrying both `measurement_id` and `unmeasured: true`:
# H12 fails.
def test_c13_publish_both_members(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the publish's ok example is measured and unmeasured at once"
    with _claimed(tmp_path, monkeypatch, claim, H12=h12):
        _measured_and_unmeasured()


# C14 — `x-kroker-parity` set on the pipeline GET: H03 fails.
def test_c14_parity_on_the_get(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the pipeline GET carries a parity", H03=h3):
        _mark(GET, "x-kroker-parity", PIPELINE)


# C15 — a draft example's `change_count` set where its four lists hold another number: H12 fails.
def test_c15_change_count_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "a draft example miscounts its changes", H12=h12):
        _miscounted()


# C16 — a `Pipeline` string marked `x-kroker-content-class: B`: H12 fails.
def test_c16_pipeline_string_class_b(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "Pipeline's name is class B", H12=h12):
        _class_b_name()
