"""The agents domain's documents, the refusals: what the happy rows must not let pass (T056, T057).

Complements `test_agents.py` (the reader, H01 to H09 and H17 to H24) and
`test_agents_documents.py` (H10 to H16 and H25 to H28). This file pins C01 to C16 of Part D of
`.workspace/tmp/2026-12-05-p7-T056-contract.md` and C17 to C28 of Part D of
`.workspace/tmp/2026-12-05-p7-T057-contract.md`, written by qa-chaos. Each row copies what the
named happy rows read under `tmp_path` (the control plane's documents and examples, the oracle,
the spec's directory), redirects the reader's path constants and `_at` to that copy, first shows
that the happy rows it names pass, then puts one claim on the copy and requires those rows to
fail. A row of two breaks puts them one at a time, the copy restored between them. C04, C14, C20
and C28 pair each break with the rows that can read it, and C08, C09, C24 and C25 put their one
break once for each of their two rows. A change to the path file rewrites the changed item's block
alone, and only a block of the domain's fourteen items. C10 to C16 and C26 to C28 break the copy's
agents schemas and examples as the tree holds them. The tree's files are only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_agents as reader
from tests.contracts import test_agents_documents as documents
from tests.contracts.test_agents import _example_files, _key, _locate, deref, load
from tests.contracts.test_agents import (
    test_h01_the_path_file_holds_the_roots_fourteen_refs_and_the_nines_full_rows as h1,
)
from tests.contracts.test_agents import (
    test_h02_each_operation_declares_what_the_conventions_require as h2,
)
from tests.contracts.test_agents import (
    test_h03_the_marks_are_the_inventory_rows_and_no_parity as h3,
)
from tests.contracts.test_agents import (
    test_h04_the_idempotent_rows_take_the_key_and_document_a_conflict as h4,
)
from tests.contracts.test_agents import (
    test_h05_the_editable_rows_take_if_match_and_document_a_stale_write as h5,
)
from tests.contracts.test_agents import (
    test_h06_the_person_only_rows_admit_no_other_principal as h6,
)
from tests.contracts.test_agents import (
    test_h07_every_unsafe_operation_admits_csrf_rejected as h7,
)
from tests.contracts.test_agents import (
    test_h08_every_operation_documents_a_401_and_none_is_public as h8,
)
from tests.contracts.test_agents import (
    test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key as h9,
)
from tests.contracts.test_agents import (
    test_h17_the_five_items_are_full_and_the_seventeen_equal_the_inventory as h17,
)
from tests.contracts.test_agents import (
    test_h18_each_of_the_five_declares_what_the_conventions_require as h18,
)
from tests.contracts.test_agents import (
    test_h19_the_marks_of_the_five_are_the_inventory_rows_and_carry_no_guard as h19,
)
from tests.contracts.test_agents import (
    test_h20_the_idempotent_rows_of_the_five_take_the_key_and_document_a_conflict as h20,
)
from tests.contracts.test_agents import (
    test_h21_the_person_only_row_of_the_five_admits_no_other_principal as h21,
)
from tests.contracts.test_agents import (
    test_h22_every_unsafe_operation_of_the_five_admits_csrf_rejected as h22,
)
from tests.contracts.test_agents import (
    test_h23_every_operation_of_the_five_documents_a_401_and_none_is_public as h23,
)
from tests.contracts.test_agents import (
    test_h24_each_permission_of_the_five_is_its_inventory_rows_and_an_oracle_key as h24,
)
from tests.contracts.test_agents_documents import (
    test_h10_the_response_sets_are_the_d8_table as h10,
)
from tests.contracts.test_agents_documents import (
    test_h12_the_entities_carry_their_fields_and_the_classes_are_d_or_none as h12,
)
from tests.contracts.test_agents_documents import (
    test_h13_the_examples_are_referenced_named_and_one_per_code as h13,
)
from tests.contracts.test_agents_documents import (
    test_h14_each_of_the_five_scenarios_stands_on_its_one_file as h14,
)
from tests.contracts.test_agents_documents import (
    test_h15_the_measurement_id_is_one_string_read_two_ways as h15,
)
from tests.contracts.test_agents_documents import (
    test_h16_the_as_fac_12_resolution_reads_whole as h16,
)
from tests.contracts.test_agents_documents import (
    test_h25_the_response_sets_of_the_five_are_the_d8_table as h25,
)
from tests.contracts.test_agents_documents import (
    test_h27_the_entities_carry_their_fields_and_the_classes_are_d_and_one_b as h27,
)
from tests.contracts.test_agents_documents import (
    test_h28_the_convergence_holds_the_agent_draft_and_the_persons_message_alone as h28,
)

Row = Callable[[], object]
Break = tuple[str, Callable[[], None]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]
Operation = tuple[str, str]

LIST = ("/agents", "get")
CREATE = ("/agents", "post")
UPDATE = ("/agents/{agent_id}/draft", "patch")
DISCARD = ("/agents/{agent_id}/draft", "delete")
MEASURE = ("/agents/{agent_id}/draft/measure", "post")
VERSIONS_PATH = "/agents/{agent_id}/versions"
LIVE_PATH = "/agents/{agent_id}/live"
PUBLISH = ("/agents/{agent_id}/publish", "post")
DRY_RUN_PATH = "/agents/{agent_id}/dry-run"
DRY_RUN = (DRY_RUN_PATH, "post")
KEY = "Idempotency-Key"
MATCH = "If-Match"
PRINCIPAL = "x-kroker-principal"
PERMISSION = "x-kroker-permission"
PARITY = "x-kroker-parity"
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
            assert path in reader.ALL_ITEMS, f"claim: {path} is not one of the agents items"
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
    """One of the agents' operations, to change."""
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
    document[DRY_RUN_PATH] = {}
    _write_paths(document)


def _move_versions() -> None:
    """Set the version list's GET on the live pointer's item, whose `get` is free: all twelve
    operations stay."""
    document = load(reader.PATHS)
    assert "get" not in document[LIVE_PATH], "claim: the live item already holds a get"
    document[LIVE_PATH]["get"] = document[VERSIONS_PATH].pop("get")
    _write_paths(document)


def _swap_permissions() -> None:
    _mark(CREATE, PERMISSION, "agent.measure")
    _mark(MEASURE, PERMISSION, "agent.edit")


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
        assert SCENARIO not in document, f"claim: {name} already names a scenario"
        document[SCENARIO] = scenario


def _mappings(node: Any) -> Iterator[dict[str, Any]]:
    """Every mapping under `node`, the node included."""
    if isinstance(node, dict):
        yield node
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
    for child in children:
        yield from _mappings(child)


def _no_sources() -> None:
    """Take every field's `source` from the config view's example."""
    with _example(documents.CONFIG_OK) as document:
        fields = [mapping for mapping in _mappings(document["value"]) if "source" in mapping]
        assert fields, "claim: the config example shows no source to empty"
        for field in fields:
            del field["source"]


def _names_escalate(node: Any) -> bool:
    return "escalate" in str(node).lower()


def _allowed(node: Any, path: str, only: str) -> int:
    """Turn each `deny` under `node` whose key path holds `only` into `allow`; how many turned."""
    items = node.items() if isinstance(node, dict) else enumerate(node)
    turned = 0
    for key, value in list(items):
        under = f"{path}.{key}".lower()
        if isinstance(value, dict | list):
            turned += _allowed(value, under, only)
        elif str(value).lower() == "deny" and only in under:
            node[key] = "allow"
            turned += 1
    return turned


def _escalate_allowed() -> None:
    """In each innermost mapping of `rules` that names escalate, show it allowed on OpenCode: the
    deny under an OpenCode key where one stands, else the deny beside the escalate."""
    with _example(documents.RULES_OK) as document:
        rules = document["value"].get("rules")
        naming = [mapping for mapping in _mappings(rules) if _names_escalate(mapping)]
        innermost = [
            mapping
            for mapping in naming
            if not any(
                _names_escalate(inner) for inner in _mappings(mapping) if inner is not mapping
            )
        ]
        assert innermost, "claim: the access-rules example names no escalate rule"
        for mapping in innermost:
            under = {k: v for k, v in mapping.items() if _names_escalate(k)}
            held = [v for v in under.values() if isinstance(v, dict | list)]
            targets = held or [mapping]
            turned = sum(_allowed(t, "", "opencode") for t in targets)
            turned = turned or sum(_allowed(t, "", "") for t in targets)
            assert turned, "claim: the escalate rule holds no deny to turn"


def _both_members() -> None:
    with _example(documents.PUBLISH_OK) as document:
        value = document["value"]
        assert value.get("measurement_id"), "claim: the publish example holds no measurement_id"
        value["unmeasured"] = True


def _neither_member() -> None:
    with _example(documents.PUBLISH_OK) as document:
        value = document["value"]
        held = [value.pop(name) for name in ("measurement_id", "unmeasured") if name in value]
        assert held, "claim: the publish example holds neither member already"


def _written_run() -> None:
    """Show the first run of the dry-run's answer as written."""
    with _example(documents.DRY_RUN_OK) as document:
        runs = [mapping for mapping in _mappings(document["value"]) if "verdict" in mapping]
        assert runs, "claim: the dry-run example holds no run with a verdict"
        runs[0]["written"] = True


def _class_b_name() -> None:
    """Mark `Agent`'s `name` class B where `Agent.yaml` spells the property."""
    file = reader.SCHEMAS / "Agent.yaml"
    document = load(file)
    found = [
        mapping["properties"]
        for mapping in _mappings(document)
        if isinstance(mapping.get("properties"), dict) and "name" in mapping["properties"]
    ]
    assert found, "claim: Agent.yaml spells no property name"
    found[0]["name"][reader.MARKER] = "B"
    _write(file, document)


# C01 — an item of the nine emptied, `/agents/{agent_id}/dry-run: {}`: H01, H02, H03, H07, H08,
# H10 fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {"H01": h1, "H02": h2, "H03": h3, "H07": h7, "H08": h8, "H10": h10}
    with _claimed(tmp_path, monkeypatch, "the dry-run's item is empty", **rows):
        _empty_item()


# C02 — `agents_listAgentVersions` set under `/agents/{agent_id}/live`: H01 fails.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the version list stands on the live pointer's item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h1):
        _move_versions()


# C03 — `Idempotency-Key` made optional on create; dropped from measure: H03, H04 fail.
def test_c03_key_optional_or_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("create takes the key as optional", lambda: _optional(CREATE, KEY)),
        ("measure takes no key", lambda: _headerless(MEASURE, KEY)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3, H04=h4)


# C04 — `x-kroker-principal` dropped from publish; set on the dry-run: H03, H06 fail. Paired: the
# drop is H03's and H06's; the mark on the dry-run is H03's alone, H06 reading the P rows only.
def test_c04_principal_dropped_or_added(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def dropped() -> None:
        _unmark(PUBLISH, PRINCIPAL)

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("publish carries no principal", dropped, "H03", h3),
        ("publish is open to any principal", dropped, "H06", h6),
        (
            "the dry-run is marked person-only",
            lambda: _mark(DRY_RUN, PRINCIPAL, "person"),
            "H03",
            h3,
        ),
    )


# C05 — `If-Match` dropped from update draft; made optional on discard: H03, H05 fail.
def test_c05_if_match_dropped_or_optional(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("update draft takes no If-Match", lambda: _headerless(UPDATE, MATCH)),
        ("discard takes If-Match as optional", lambda: _optional(DISCARD, MATCH)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H03=h3, H05=h5)


# C06 — `x-kroker-parity: /agents` set on the dry-run, a mark no row of this task carries: H03
# fails.
def test_c06_parity_set(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the dry-run carries a parity", H03=h3):
        _mark(DRY_RUN, PARITY, "/agents")


# C07 — `agent.measure` set on the create and `agent.edit` on the measure: H02, H09 fail.
def test_c07_permissions_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "create and measure hold each other's permission"
    with _claimed(tmp_path, monkeypatch, claim, H02=h2, H09=h9):
        _swap_permissions()


# C08 — the publish's CSRF 403 removed: H07, H10 fail. One break, put alone for each row: the
# missing code is H07's, the removed response H10's.
def test_c08_csrf_refusal_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(PUBLISH, "403")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("publish admits no csrf_rejected", removed, "H07", h7),
        ("publish's response set holds no 403", removed, "H10", h10),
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


# C10 — an example with the unregistered code `not_a_role`; a 409 example whose code is
# `stale_if_match`: H13 fails.
def test_c10_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("an example's code is not_a_role", lambda: _shown_code(CREATE, "422", "not_a_role")),
        (
            "a 409 example's code is stale_if_match",
            lambda: _shown_code(CREATE, "409", "stale_if_match"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H13=h13)


# C11 — the next task's scenario, AS-FAC-13, set on a file; AS-FAC-09 set on a second file: H14
# fails.
def test_c11_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("a file names AS-FAC-13", lambda: _scenario("agents_listAgents.ok.yaml", "AS-FAC-13")),
        (
            "a second file names AS-FAC-09",
            lambda: _scenario("agents_getAgent.ok.yaml", "AS-FAC-09"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H14=h14)


# C12 — the config example's sources emptied, no field showing where it comes from: H12 fails.
def test_c12_sources_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the config example shows no source", H12=h12):
        _no_sources()


# C13 — the access-rules example's `rules` showing escalate allowed on OpenCode: H12, H16 fail.
def test_c13_escalate_allowed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "escalate is allowed on OpenCode"
    with _claimed(tmp_path, monkeypatch, claim, H12=h12, H16=h16):
        _escalate_allowed()


# C14 — the publish example's body holding both `measurement_id` and `unmeasured: true`; holding
# neither: H12, H15 fail. Paired: both is H12's alone, H15 reading the example's id only; neither
# is H12's and H15's.
def test_c14_publish_both_or_neither(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the publish example holds both members", _both_members, "H12", h12),
        ("the publish example holds neither member", _neither_member, "H12", h12),
        ("the publish example holds no measurement id", _neither_member, "H15", h15),
    )


# C15 — the dry-run example showing a run written, `written: true`: H12 fails.
def test_c15_dry_run_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the dry-run shows a run written", H12=h12):
        _written_run()


# C16 — an `Agent` string marked `x-kroker-content-class: B`: H12 fails.
def test_c16_agent_string_class_b(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "Agent's name is class B", H12=h12):
        _class_b_name()


# T057: the harnesses' and the builder sessions' five operations.
HARNESSES = ("/harnesses", "get")
INSTALL = ("/harnesses/{harness_id}/install", "post")
SESSIONS_PATH = "/builder/sessions"
START = (SESSIONS_PATH, "post")
MESSAGES_PATH = "/builder/sessions/{session_id}/messages"
POST = (MESSAGES_PATH, "post")
SESSION_PATH = "/builder/sessions/{session_id}"
SESSION = (SESSION_PATH, "get")


def _empty_sessions() -> None:
    document = load(reader.PATHS)
    document[SESSIONS_PATH] = {}
    _write_paths(document)


def _move_session_get() -> None:
    """Set the session's GET on the messages' item, whose `get` is free: all five stay."""
    document = load(reader.PATHS)
    assert "get" not in document[MESSAGES_PATH], "claim: the messages' item already holds a get"
    document[MESSAGES_PATH]["get"] = document[SESSION_PATH].pop("get")
    _write_paths(document)


def _guarded_post() -> None:
    """Give the post a required `If-Match` and a 412 `stale_if_match`: an E row invented whole."""
    with _operation(POST) as node:
        parameters = node["parameters"]
        held = [deref(p, reader.PATHS).get("name") for p in parameters]
        assert MATCH not in held, "claim: the post already takes If-Match"
        assert "412" not in node["responses"], "claim: the post already documents a 412"
        schema = {"type": "string", reader.MARKER: "D"}
        parameters.append({"name": MATCH, "in": "header", "required": True, "schema": schema})
        carrier = "../components/schemas/agents/Problem412StaleIfMatch.yaml"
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


def _swap_five_permissions() -> None:
    _mark(START, PERMISSION, "harness.install")
    _mark(INSTALL, PERMISSION, "agent.edit")


@contextmanager
def _property(schema: str, name: str) -> Iterator[dict[str, Any]]:
    """The `properties` mapping of the schema file `schema` that spells `name`, to change."""
    file = reader.SCHEMAS / f"{schema}.yaml"
    document = load(file)
    found = [
        mapping["properties"]
        for mapping in _mappings(document)
        if isinstance(mapping.get("properties"), dict) and name in mapping["properties"]
    ]
    assert found, f"claim: {schema}.yaml spells no property {name}"
    yield found[0]
    _write(file, document)


def _retyped_draft() -> None:
    """Spell the session's `draft` as a shape of its own, in place of the `AgentDraft` `$ref`."""
    with _property("BuilderSession", "draft") as properties:
        assert "$ref" in properties["draft"], "claim: the session's draft is no $ref to retype"
        properties["draft"] = {
            "type": "object",
            "required": ["base_version", "changes", "etag"],
            "properties": {
                "base_version": {"type": "string", "pattern": "^ver_"},
                "changes": {"type": "array", "items": {"type": "object"}},
                "etag": {"type": "string", reader.MARKER: "D"},
            },
        }


def _class_d_text() -> None:
    """Mark the message's `text` class D where `BuilderMessage.yaml` spells the property."""
    with _property("BuilderMessage", "text") as properties:
        properties["text"][reader.MARKER] = "D"


# C17 — an item of the five emptied, `/builder/sessions: {}`: H17, H18, H22, H23, H25 fail.
def test_c17_item_of_the_five_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {"H17": h17, "H18": h18, "H22": h22, "H23": h23, "H25": h25}
    with _claimed(tmp_path, monkeypatch, "the builder sessions' item is empty", **rows):
        _empty_sessions()


# C18 — `agents_getBuilderSession` set under `/builder/sessions/{session_id}/messages`: H17 fails.
def test_c18_session_get_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the session's get stands on the messages' item"
    with _claimed(tmp_path, monkeypatch, claim, H17=h17):
        _move_session_get()


# C19 — `Idempotency-Key` made optional on install; dropped from the post: H19, H20 fail.
def test_c19_key_of_the_five_optional_or_dropped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    breaks: tuple[Break, ...] = (
        ("install takes the key as optional", lambda: _optional(INSTALL, KEY)),
        ("the post takes no key", lambda: _headerless(POST, KEY)),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H19=h19, H20=h20)


# C20 — `x-kroker-principal` dropped from install; set on the session get: H19, H21 fail. Paired:
# the drop is H19's and H21's; the mark on the session get is H19's alone, H21 reading the P rows
# only.
def test_c20_install_principal_dropped_or_added(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def dropped() -> None:
        _unmark(INSTALL, PRINCIPAL)

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("install carries no principal", dropped, "H19", h19),
        ("install is open to any principal", dropped, "H21", h21),
        (
            "the session get is marked person-only",
            lambda: _mark(SESSION, PRINCIPAL, "person"),
            "H19",
            h19,
        ),
    )


# C21 — `If-Match` REQUIRED and a 412 `stale_if_match` set on the post, an E row invented whole
# (the B2 ruling of turn 390, D4's own definition): H19, H25 fail.
def test_c21_if_match_invented(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the post is a guarded write: If-Match and a 412"
    with _claimed(tmp_path, monkeypatch, claim, H19=h19, H25=h25):
        _guarded_post()


# C22 — `x-kroker-parity: /harnesses` set on the install, a mark no row of this task carries: H19
# fails.
def test_c22_parity_set_on_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "install carries a parity", H19=h19):
        _mark(INSTALL, PARITY, "/harnesses")


# C23 — `harness.install` set on the session start and `agent.edit` on the install: H18, H24 fail.
def test_c23_permissions_of_the_five_swapped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    claim = "the session start and the install hold each other's permission"
    with _claimed(tmp_path, monkeypatch, claim, H18=h18, H24=h24):
        _swap_five_permissions()


# C24 — the post's CSRF 403 removed: H22, H25 fail. One break, put alone for each row: the missing
# code is H22's, the removed response H25's.
def test_c24_post_csrf_refusal_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(POST, "403")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the post admits no csrf_rejected", removed, "H22", h22),
        ("the post's response set holds no 403", removed, "H25", h25),
    )


# C25 — the harness list's 401 removed: H23, H25 fail. One break, put alone for each row.
def test_c25_harness_list_401_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(HARNESSES, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the harness list is authenticated with no 401", removed, "H23", h23),
        ("the harness list's response set holds no 401", removed, "H25", h25),
    )


# C26 — an example with the unregistered code `not_a_role`; a 409 example whose code is
# `validation_failed`: H13 fails.
def test_c26_session_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("an example's code is not_a_role", lambda: _shown_code(START, "422", "not_a_role")),
        (
            "a 409 example's code is validation_failed",
            lambda: _shown_code(START, "409", "validation_failed"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H13=h13)


# C27 — T056's own AS-FAC-09 set on a file of this task's; AS-FAC-06 set on a second file: H14
# fails.
def test_c27_scenario_of_another_or_doubled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    breaks: tuple[Break, ...] = (
        (
            "a file of T057's names AS-FAC-09",
            lambda: _scenario("agents_getBuilderSession.ok.yaml", "AS-FAC-09"),
        ),
        (
            "a second file names AS-FAC-06",
            lambda: _scenario("agents_postBuilderMessage.ok.yaml", "AS-FAC-06"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H14=h14)


# C28 — the session's draft retyped, not the `AgentDraft` `$ref`; the message's `text` marked class
# D: H27, H28 fail. Paired: the retyped draft is H28's, the class-D text H27's.
def test_c28_draft_retyped_or_text_class_d(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the session's draft is a shape of its own", _retyped_draft, "H28", h28),
        ("the message's text is class D", _class_d_text, "H27", h27),
    )
