"""The agent-access domain's documents, the refusals: what the happy rows must not let pass (T061).

Complements `test_agent_access.py` (the reader and H01 to H09) and
`test_agent_access_documents.py` (H10 to H17). This file pins C01 to C12 of Part D of
`.workspace/tmp/2026-12-07-p7-T061-contract.md`, written by qa-chaos. Each row copies what the named
happy rows read under `tmp_path` (the control plane's documents and examples, the oracle, the
spec's directory), redirects the reader's path constants and `_at` to that copy, first shows that
the happy rows it names pass, then puts one claim on the copy and requires those rows to fail. A
row of two breaks puts them one at a time, the copy restored between them. C04, C05, C09 and C12
pair each break with the rows that can read it. A change to the path file rewrites the changed
item's block alone, and only a block of the domain's five items. C10 to C12 break the copy's
agent-access schemas and examples as the tree holds them, and the tree holds none today: at RED the
named rows fail on the copy as it stands, and no stand-in is written. The tree's files are only
read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_agent_access as reader
from tests.contracts import test_agent_access_documents as documents
from tests.contracts.test_agent_access import _example_files, _key, _locate, deref, load
from tests.contracts.test_agent_access import (
    test_h01_the_five_items_are_full_and_the_nine_equal_the_inventory as h01,
)
from tests.contracts.test_agent_access import (
    test_h02_each_operation_declares_what_the_conventions_require as h02,
)
from tests.contracts.test_agent_access import (
    test_h03_the_marks_are_the_inventory_rows_and_no_parity as h03,
)
from tests.contracts.test_agent_access import (
    test_h04_the_idempotent_rows_take_the_key_and_document_a_conflict as h04,
)
from tests.contracts.test_agent_access import (
    test_h05_the_editable_rows_take_if_match_and_document_a_stale_write as h05,
)
from tests.contracts.test_agent_access import (
    test_h06_the_person_only_writes_admit_no_other_principal as h06,
)
from tests.contracts.test_agent_access import (
    test_h07_every_unsafe_operation_admits_csrf_rejected as h07,
)
from tests.contracts.test_agent_access import (
    test_h08_every_operation_documents_a_401_and_none_is_public as h08,
)
from tests.contracts.test_agent_access import (
    test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key as h09,
)
from tests.contracts.test_agent_access_documents import (
    test_h10_the_response_sets_are_the_d8_table as h10,
)
from tests.contracts.test_agent_access_documents import (
    test_h12_the_entities_carry_their_fields_and_the_classes_are_d as h12,
)
from tests.contracts.test_agent_access_documents import (
    test_h13_the_examples_are_referenced_named_and_one_per_code as h13,
)
from tests.contracts.test_agent_access_documents import (
    test_h14_each_of_the_five_scenarios_stands_on_its_one_file as h14,
)
from tests.contracts.test_agent_access_documents import (
    test_h17_the_list_project_is_a_required_query_parameter_alone as h17,
)

Row = Callable[[], object]
Break = tuple[str, Callable[[], None]]
Pair = tuple[str, Callable[[], None], str, Row]
Spot = tuple[Path, tuple[str, ...]]
Operation = tuple[str, str]

SESSIONS_PATH = "/agent-connections"
SESSION_PATH = "/agent-connections/{session_id}"
QUOTAS_PATH = "/projects/{project_id}/quotas"
SPACES_PATH = "/brain/spaces"
SPACE_PATH = "/brain/spaces/{space_id}"
CREATE = (SESSIONS_PATH, "post")
REVOKE = (SESSION_PATH, "delete")
QUOTAS_GET = (QUOTAS_PATH, "get")
QUOTAS_PUT = (QUOTAS_PATH, "put")
SPACES_LIST = (SPACES_PATH, "get")
SPACE_PUT = (SPACE_PATH, "put")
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
            assert path in reader.FIVE, f"claim: {path} is not one of the agent-access items"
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
    """One of the agent-access operations, to change."""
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


@contextmanager
def _example(name: str) -> Iterator[dict[str, Any]]:
    """The example file `name` of the agent-access examples directory, to change."""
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
    assert file.is_file(), f"claim: components/schemas/agent-access/{schema}.yaml is absent"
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
    document[SPACES_PATH] = {}
    _write_paths(document)


def _move_quotas() -> None:
    """Set the quotas' put on the space item, whose `post` is free: all nine stay."""
    document = load(reader.PATHS)
    assert "post" not in document[SPACE_PATH], "claim: the space item already holds a post"
    document[SPACE_PATH]["post"] = document[QUOTAS_PATH].pop("put")
    _write_paths(document)


def _guarded_create() -> None:
    """Give the create a required `If-Match` and a 412 `stale_if_match`: an E row invented whole,
    the put's own form."""
    _required_match(CREATE)
    _stale_412(CREATE)


def _required_match(operation: Operation) -> None:
    """Add a required `If-Match` header to an operation that takes none."""
    with _operation(operation) as node:
        parameters = node["parameters"]
        held = [deref(p, reader.PATHS).get("name") for p in parameters]
        assert MATCH not in held, "claim: the operation already takes If-Match"
        schema = {"type": "string", reader.MARKER: "D"}
        parameters.append({"name": MATCH, "in": "header", "required": True, "schema": schema})


def _stale_412(operation: Operation) -> None:
    """Add a 412 `stale_if_match` to an operation that documents none."""
    with _operation(operation) as node:
        assert "412" not in {str(status) for status in node["responses"]}, (
            "claim: the operation already documents a 412"
        )
        carrier = "../components/schemas/agent-access/Problem412StaleIfMatch.yaml"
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
    """Count change: set the revoke's permission on the create alone, replacing the create's own.
    Nothing is given away, so `agentsession.revoke` counts two and `agentsession.create` none."""
    _mark(CREATE, PERMISSION, "agentsession.revoke")


def _pinned_forbidden() -> None:
    """Pin the schema of the revoke's 403 to `not_a_person` alone: the code `csrf_rejected` is no
    longer admitted, and the 403 still stands."""
    with _operation(REVOKE) as node:
        responses = node["responses"]
        key = next((held for held in responses if str(held) == "403"), None)
        assert key is not None, "claim: the revoke documents no 403 to pin"
        pinned = {
            "type": "object",
            "properties": {"status": {"const": 403}, "code": {"const": "not_a_person"}},
        }
        responses[key]["content"][PROBLEM]["schema"] = pinned


def _used_quotas() -> None:
    """Give the quotas' body a `used` property: CR-14 broken."""
    with _property("QuotasPut", "items") as properties:
        assert "used" not in properties, "claim: the quotas' body already holds a used"
        properties["used"] = {"type": "integer"}


# C01 — an item of the five emptied, `/brain/spaces: {}`: H01, H02, H08, H10, H13 fail. The rows
# whose subject the emptied item is (the ruling of turn 480); H14's premise survives the break.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Row] = {
        "H01": h01,
        "H02": h02,
        "H08": h08,
        "H10": h10,
        "H13": h13,
    }
    with _claimed(tmp_path, monkeypatch, "the Brain spaces' item is empty", **rows):
        _empty_item()


# C02 — `agentAccess_updateQuotas` set under `/brain/spaces/{space_id}`: H01 fails.
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the quotas' put stands on the Brain space item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01):
        _move_quotas()


# C03 — `Idempotency-Key` made optional on the create: H03, H04 fail.
def test_c03_key_optional(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the create takes the key as optional"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03, H04=h04):
        _optional(CREATE, KEY)


# C04 — `x-kroker-principal` dropped from the quotas' put; set on the quotas' get: H03, H06 fail.
# Paired: the drop is H03's and H06's; the mark on the get is H03's alone, H06 reading the P rows
# only.
def test_c04_principal_dropped_or_added(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def dropped() -> None:
        _unmark(QUOTAS_PUT, PRINCIPAL)

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("quotas' put carries no principal", dropped, "H03", h03),
        ("quotas' put is open to any principal", dropped, "H06", h06),
        (
            "the quotas' get is person-only",
            lambda: _mark(QUOTAS_GET, PRINCIPAL, "person"),
            "H03",
            h03,
        ),
    )


# C05 — `If-Match` made optional on the Brain space's put; the 412 removed: H03, H05, H10 fail.
# Paired: the optional header is H03's and H05's; the removed 412 is H05's and H10's, H03 reading
# no response.
def test_c05_if_match_optional_or_stale_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def optional() -> None:
        _optional(SPACE_PUT, MATCH)

    def removed() -> None:
        _unanswered(SPACE_PUT, "412")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("space's put takes If-Match as optional", optional, "H03", h03),
        ("space's put takes If-Match as optional", optional, "H05", h05),
        ("space's put documents no 412", removed, "H05", h05),
        ("space's response set holds no 412", removed, "H10", h10),
    )


# C06 — `If-Match` REQUIRED and a 412 set on the create, an E row invented whole: H03, H10 fail
# (the ruling of turn 480). H05 walks the two E rows alone and cannot see the create.
def test_c06_e_row_invented(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the create is a guarded write: If-Match and a 412"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03, H10=h10):
        _guarded_create()


# C07 — a permission count changed: `agentsession.revoke` set on the create alone, replacing
# `agentsession.create`: H02, H09 fail (the ruling of turn 480, the count-change shape). H02 reads
# the permission itself, H09 the counts.
def test_c07_permissions_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the create holds the revoke's permission and no longer its own"
    with _claimed(tmp_path, monkeypatch, claim, H02=h02, H09=h09):
        _swap_permissions()


# C08 — the revoke's 403 schema pinned to `not_a_person` alone AND the revoke's 403 removed: H07,
# H10 fail (the ruling of turn 480, the two-part break). Paired: the pin is H07's alone, changing
# no response set; the removal is H07's and H10's.
def test_c08_csrf_admission_pinned_away(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(REVOKE, "403")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the revoke's 403 admits not_a_person alone", _pinned_forbidden, "H07", h07),
        ("the revoke documents no 403", removed, "H07", h07),
        ("the revoke's response set holds no 403", removed, "H10", h10),
    )


# C09 — the quotas' get's 401 removed: H08, H10 fail. One break, put alone for each row.
def test_c09_unauthenticated_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def removed() -> None:
        _unanswered(QUOTAS_GET, "401")

    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the quotas' get is authenticated with no 401", removed, "H08", h08),
        ("the quotas' get's response set holds no 401", removed, "H10", h10),
    )


# C10 — an example with the unregistered code `not_a_role`; a 409 example whose code is
# `validation_failed`: H13 fails (the ruling of turn 480): the example codes are H13's own
# subject, H11 reading no example.
def test_c10_example_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        ("an example's code is not_a_role", lambda: _shown_code(CREATE, "422", "not_a_role")),
        (
            "a 409 example's code is validation_failed",
            lambda: _shown_code(CREATE, "409", "validation_failed"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H13=h13)


# C11 — a scenario of another task, AS-CON-01, set on a file; AS-GW-04 set on a second file: H14
# fails.
def test_c11_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    breaks: tuple[Break, ...] = (
        (
            "a file names AS-CON-01",
            lambda: _scenario("agentAccess_getConnection.ok.yaml", "AS-CON-01"),
        ),
        (
            "a second file names AS-GW-04",
            lambda: _scenario("agentAccess_getQuotas.ok.yaml", "AS-GW-04"),
        ),
    )
    _claimed_each(tmp_path, monkeypatch, breaks, H14=h14)


# C12 — the quotas' body given a `used` property; the Brain spaces list's `project` parameter made
# optional: H12, H17 fail. Paired: the `used` is H12's, the optional parameter is H17's.
def test_c12_used_given_or_project_optional(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _claimed_paired(
        tmp_path,
        monkeypatch,
        ("the quotas' body holds a used", _used_quotas, "H12", h12),
        ("the list's project is optional", lambda: _optional(SPACES_LIST, "project"), "H17", h17),
    )
