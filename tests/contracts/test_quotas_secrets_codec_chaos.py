"""The data plane's quotas, secrets and codec, the refusals: what the happy rows must not let pass
(T066).

Complements `test_quotas_secrets_codec.py` (the reader and H01 to H06) and
`test_quotas_secrets_codec_documents.py` (H07 to H12). This file pins C01 to C12 of Part D of
`.workspace/tmp/2026-12-11-p7-T066-contract.md`, written by qa-chaos. Each row copies what the
happy rows read under `tmp_path` (the data plane's root, path files, schemas and examples, the
control plane's documents, the inventory's directory and the oracle), redirects the three modules'
path constants and readers to that copy, first shows that the happy rows it names pass, then puts
one claim on the copy and requires those rows to fail. A row of two breaks puts each alone on the
restored copy, its own rows failing, then both together, every named row failing. A change is
written only into the copy's data plane or its examples of the three tags. The tree holds none of
the three tags' documents today: at RED the named rows fail on the copy as it stands, and no
stand-in is written. The tree's files are only read.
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
from tests.contracts import test_quotas_secrets_codec as reader
from tests.contracts import test_quotas_secrets_codec_documents as documents
from tests.contracts.test_quotas_secrets_codec import _locate, load, tag_operations
from tests.contracts.test_quotas_secrets_codec import (
    test_h01_the_four_items_are_full_and_the_four_equal_the_inventory as h01,
)
from tests.contracts.test_quotas_secrets_codec import (
    test_h02_each_operation_declares_what_the_conventions_require as h02,
)
from tests.contracts.test_quotas_secrets_codec import (
    test_h03_the_marks_are_the_cells_own_and_only_secrets_is_person as h03,
)
from tests.contracts.test_quotas_secrets_codec import (
    test_h04_the_paths_and_queries_are_the_inventorys as h04,
)
from tests.contracts.test_quotas_secrets_codec import (
    test_h05_every_operation_documents_a_401_and_none_is_public as h05,
)
from tests.contracts.test_quotas_secrets_codec import (
    test_h06_the_permissions_are_the_rows_and_oracle_keys as h06,
)
from tests.contracts.test_quotas_secrets_codec_documents import (
    test_h07_the_response_sets_are_the_d8_table as h07,
)
from tests.contracts.test_quotas_secrets_codec_documents import (
    test_h08_each_domain_mints_its_problem_schemas_and_they_register as h08,
)
from tests.contracts.test_quotas_secrets_codec_documents import (
    test_h09_the_entities_carry_their_members_and_their_refs as h09,
)
from tests.contracts.test_quotas_secrets_codec_documents import (
    test_h10_the_examples_are_referenced_named_valid_and_one_per_code as h10,
)
from tests.contracts.test_quotas_secrets_codec_documents import (
    test_h11_each_of_the_three_scenarios_stands_on_its_one_file as h11,
)

Row = Callable[[], object]
Part = tuple[str, Callable[[], None], tuple[str, ...]]
Spot = tuple[Path, tuple[str, ...]]

USAGE = "quotas_getUsage"
SECRET = "secrets_setSecret"
DECODE = "codec_decodePayloads"
ENCODE = "codec_encodePayloads"
USAGE_PATH = "/quotas/usage"
SECRET_PATH = "/secrets/{name}"
RENAMED_PATH = "/secrets/{secret_name}"
PRINCIPAL = "x-kroker-principal"
PERMISSION = "x-kroker-permission"
PARITY = "x-kroker-parity"
SCENARIO = "x-kroker-scenario"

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
    "PATHS_DIR",
    "SCHEMAS",
    "EXAMPLES",
    "CORE",
    "PROJECT",
    "CONTROL_PATHS",
    "INVENTORY",
    "PERMISSIONS",
    "BOARD_APP",
)
# The path constants that are a mapping by tag.
MAPPED = ("PATHS", "PATH_FILES", "SCHEMAS_DIRS", "EXAMPLES_DIRS")
# The reader's functions whose `root` is a default, bound to the tree when the module loaded.
ROOTED = ("inventory_rows", "_root_refs", "tag_items", "tag_operations")


def _copied(root: Path, path: Path) -> Path:
    """`_at` once every path constant already names the copy: the path as it is."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy what the rows read under `tmp_path`, and point the three modules at the copy. A
    directory the tree does not hold is not made: no stand-in. Each path constant, alone or in a
    mapping by tag, is set on every module that binds it, to the copy of its own value there. The
    reader's walks take the copy by their `root` default, set on the function object, so every
    importer's name reaches it; the data plane's `_permissions`, which the reader borrows, reads
    through its module's `_at`."""
    tree = reader.ROOT
    root = (tmp_path / "tree").resolve()
    for name in TREES:
        if (tree / name).is_dir():
            shutil.copytree(tree / name, root / name)
    (root / ORACLE).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tree / ORACLE, root / ORACLE)

    def there(path: Path) -> Path:
        return root / path.relative_to(tree)

    for module in MODULES:
        for name in CONSTANTS:
            if hasattr(module, name):
                monkeypatch.setattr(module, name, there(getattr(module, name)))
        for name in MAPPED:
            if hasattr(module, name):
                moved = {tag: there(path) for tag, path in getattr(module, name).items()}
                monkeypatch.setattr(module, name, moved)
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
    """The bytes of every file a break writes: the root, the path files, schemas and examples."""
    files = [reader.OPENAPI, *reader.PATH_FILES.values()]
    for home in (*reader.SCHEMAS_DIRS.values(), *reader.EXAMPLES_DIRS.values()):
        files.extend(home.rglob("*.yaml"))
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
    """Write a changed document back, and only into the copy's data plane or the three tags'
    examples."""
    homes = (reader.DATA, *reader.EXAMPLES_DIRS.values())
    ours = any(file.resolve().is_relative_to(home.resolve()) for home in homes)
    assert ours, f"claim: {file} is not ours"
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
        (path, method)
        for _, method, path, op, _ in tag_operations()
        if op.get("operationId") == oid
    ]
    assert len(found) == 1, f"claim: {oid} stands {len(found)} times on the copy"
    path, method = found[0]
    return path, method.lower()


@contextmanager
def _operation(oid: str) -> Iterator[dict[str, Any]]:
    """One of the four operations, in its path file, to change."""
    with _edit(reader.OPENAPI, "paths", *_where(oid)) as node:
        yield node


def _mark(oid: str, key: str, value: Any) -> None:
    with _operation(oid) as node:
        node[key] = value


def _added(oid: str, key: str, value: str) -> None:
    """Add the mark `key` to an operation that carries none."""
    with _operation(oid) as node:
        assert key not in node, f"claim: {oid} already carries {key}"
        node[key] = value


def _unmarked(oid: str, key: str) -> None:
    """Remove the mark `key` from the operation."""
    with _operation(oid) as node:
        assert key in node, f"claim: {oid} carries no {key} to remove"
        del node[key]


def _unanswered(oid: str, status: str) -> None:
    """Remove the response `status` from the operation."""
    with _operation(oid) as node:
        key = next((held for held in node["responses"] if str(held) == status), None)
        assert key is not None, f"claim: {oid} documents no {status} to remove"
        del node["responses"][key]


def _emptied() -> None:
    """The usage's item emptied in its path file, `/quotas/usage: {}`."""
    file, trail = _spot(reader.OPENAPI, "paths", USAGE_PATH)
    document = load(file)
    document[trail[0]] = {}
    _write(file, document)


def _moved() -> None:
    """Set the encode's post on the usage's item, in the quotas' file, where `post` is free."""
    path, method = _where(ENCODE)
    with _operation(ENCODE) as node:
        operation = deepcopy(node)
    with _edit(reader.OPENAPI, "paths", path) as item:
        del item[method]
    with _edit(reader.OPENAPI, "paths", USAGE_PATH) as item:
        assert "post" not in item, "claim: the usage's item already holds a post"
        item["post"] = operation


def _renamed() -> None:
    """The secret's path set with `{secret_name}` for `{name}`: the path file's key, the root's
    key and its `$ref`. The parameter's declaration is left as it is."""
    file, trail = _spot(reader.OPENAPI, "paths", SECRET_PATH)
    assert trail == (SECRET_PATH,), f"claim: the secret's item stands at {trail}"
    items = load(file)
    _write(file, {RENAMED_PATH if key == SECRET_PATH else key: item for key, item in items.items()})
    root = load(reader.OPENAPI)
    paths: dict[str, Any] = {}
    for key, item in root["paths"].items():
        if key == SECRET_PATH:
            paths[RENAMED_PATH] = {"$ref": item["$ref"].replace("{name}", "{secret_name}")}
        else:
            paths[key] = item
    root["paths"] = paths
    _write(reader.OPENAPI, root)


def _project_optional() -> None:
    """The usage's `project` query made `required: false`."""
    with _operation(USAGE) as node:
        found = [held for held in node["parameters"] if held.get("name") == "project"]
        assert len(found) == 1, f"claim: the usage spells {len(found)} project parameters"
        assert found[0].get("required") is True, "claim: project is not required to begin with"
        found[0]["required"] = False


@contextmanager
def _entity(tag: str, name: str) -> Iterator[dict[str, Any]]:
    """An entity's schema in the copy, to change: under the file's own stem when that is the
    document's only key, else the document itself."""
    file = reader.SCHEMAS_DIRS[tag] / f"{name}.yaml"
    assert file.is_file(), f"claim: the entity {name} is absent"
    with _edit(file, *((name,) if list(load(file)) == [name] else ())) as node:
        yield node


def _valued() -> None:
    """`SecretMetadata` given a `value` property."""
    with _entity("secrets", "SecretMetadata") as schema:
        assert "value" not in schema["properties"], "claim: it already holds a value"
        schema["properties"]["value"] = {"type": "string", "x-kroker-content-class": "A"}


def _readable() -> None:
    """`SecretWrite.value` stripped of `writeOnly: true`."""
    with _entity("secrets", "SecretWrite") as schema:
        assert schema["properties"]["value"].pop("writeOnly", None) is True, "claim: no writeOnly"


def _forbidding(code: str) -> None:
    """Another code added to the enum of the secrets' 403 schema."""
    with _entity("secrets", "Problem403Forbidden") as schema:
        found = [
            member["properties"]["code"]
            for member in schema["allOf"]
            if "code" in member.get("properties", {})
        ]
        assert len(found) == 1, f"claim: {len(found)} members of the 403 spell a code"
        assert code not in found[0]["enum"], f"claim: the 403 already admits {code}"
        found[0]["enum"].append(code)


def _example(tag: str, oid: str, case: str) -> Path:
    file = reader.EXAMPLES_DIRS[tag] / f"{oid}.{case}.yaml"
    assert file.is_file(), f"claim: the example {file.name} is absent"
    return file


def _miscoded() -> None:
    """The `forbidden-403` example given `code: validation_failed`."""
    with _edit(_example("secrets", SECRET, "forbidden-403"), "value") as value:
        value["code"] = "validation_failed"


def _scenario(scenario: str) -> None:
    """Set `x-kroker-scenario` on the encode's `ok`, which the tree's GREEN leaves with none. One
    file holds one id: set after another claim of this row, it takes that id's place."""
    with _edit(_example("codec", ENCODE, "ok")) as document:
        assert document.get(SCENARIO) != scenario, f"claim: the file already names {scenario}"
        document[SCENARIO] = scenario


def _opened() -> None:
    """`QuotaUsageItem.scope` made an open enum."""
    with _entity("quotas", "QuotaUsageItem") as schema:
        scope = schema["properties"]["scope"]
        assert scope.get("x-open-enum") is False, "claim: the scope is not closed to begin with"
        scope["x-open-enum"] = True


def _paged() -> None:
    """`QuotaUsage` wrapped with `page` where it held `project`, among the required too."""
    with _entity("quotas", "QuotaUsage") as schema:
        assert "page" not in schema["properties"], "claim: it already holds a page"
        del schema["properties"]["project"]
        schema["properties"]["page"] = {"type": "object"}
        schema["required"] = ["page" if name == "project" else name for name in schema["required"]]


def _unbyted() -> None:
    """`CodecPayload.metadata`'s values stripped of `format: byte`."""
    with _entity("codec", "CodecPayload") as schema:
        values = schema["properties"]["metadata"]["additionalProperties"]
        assert values.pop("format", None) == "byte", "claim: the values are not format byte"


def _reverted() -> None:
    """The decode's operationId set back to `codec_decode`, which `OPERATION_ID` refuses."""
    _mark(DECODE, "operationId", "codec_decode")


# C01 — a path item emptied, `/quotas/usage: {}`: H01, H06, H10 fail.
def test_c01_item_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the usage's item is empty"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01, H06=h06, H10=h10):
        _emptied()


# C02 — `codec_encodePayloads` set under `/quotas/usage`: H01 alone is named, the tooth (G4 (b)).
def test_c02_operation_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the encode stands on the usage's item"
    with _claimed(tmp_path, monkeypatch, claim, H01=h01):
        _moved()


# C03 — `x-kroker-principal: person` removed from the secret's write; added to the usage's read:
# H03 fails.
def test_c03_principal_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("the secret's write is not person-only", lambda: _unmarked(SECRET, PRINCIPAL), ("H03",)),
        ("the usage's read is person-only", lambda: _added(USAGE, PRINCIPAL, "person"), ("H03",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H03=h03)


# C04 — an `x-kroker-parity` line added to the decode: H03 fails.
def test_c04_parity_on_decode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the decode carries x-kroker-parity"
    with _claimed(tmp_path, monkeypatch, claim, H03=h03):
        _added(DECODE, PARITY, "/codec/decode")


# C05 — `{name}` of the secret's path set as `{secret_name}`: H01, H04 fail. The usage's `project`
# made optional: H04 fails.
def test_c05_parameters_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("the secret's path spells {secret_name}", _renamed, ("H01", "H04")),
        ("the usage's project is optional", _project_optional, ("H04",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H01=h01, H04=h04)


# C06 — the permission swapped: `audit.read`, another domain's key of `permissions:`, set on the
# usage: H02, H06 fail.
def test_c06_permission_swapped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "the usage holds audit.read"
    with _claimed(tmp_path, monkeypatch, claim, H02=h02, H06=h06):
        _mark(USAGE, PERMISSION, "audit.read")


# C07 — `SecretMetadata` given a `value`; `SecretWrite.value` no longer write-only: H09 fails.
def test_c07_secret_value_shown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("the secret's metadata holds a value", _valued, ("H09",)),
        ("the secret's written value is not write-only", _readable, ("H09",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H09=h09)


# C08 — the encode without its 401: H05, H07 fail. The usage without its 404: H07 fails.
def test_c08_responses_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("the encode documents no 401", lambda: _unanswered(ENCODE, "401"), ("H05", "H07")),
        ("the usage documents no 404", lambda: _unanswered(USAGE, "404"), ("H07",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H05=h05, H07=h07)


# C09 — the 403 schema given the unregistered code `forbidden_custom`: H08 fails. The
# `forbidden-403` example given `code: validation_failed`: H10 fails (H08 reads no example).
def test_c09_forbidden_code_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("the 403 admits forbidden_custom", lambda: _forbidding("forbidden_custom"), ("H08",)),
        ("the forbidden-403 example is validation_failed", _miscoded, ("H10",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H08=h08, H10=h10)


# C10 — a scenario of another task, AS-LAB-01, on the encode's `ok`; AS-GW-05 doubled onto the
# same file: H11 fails. Together the second takes the first's place on that one file.
def test_c10_scenario_foreign_or_doubled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("a file of this task's names AS-LAB-01", lambda: _scenario("AS-LAB-01"), ("H11",)),
        ("a second file names AS-GW-05", lambda: _scenario("AS-GW-05"), ("H11",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H11=h11)


# C11 — the item's `scope` made an open enum; the usage wrapped with `page` for `project`: H09
# fails.
def test_c11_quota_shapes_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("the quota's scope is open", _opened, ("H09",)),
        ("the usage holds page and no project", _paged, ("H09",)),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H09=h09)


# C12 — the payload's metadata values without `format: byte`: H09 fails. The decode renamed back
# to `codec_decode`: H01, H02 fail.
def test_c12_codec_astray(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    parts: tuple[Part, ...] = (
        ("the metadata's values are bare strings", _unbyted, ("H09",)),
        ("the decode is named codec_decode", _reverted, ("H01", "H02")),
    )
    _claimed_each(tmp_path, monkeypatch, parts, H01=h01, H02=h02, H09=h09)
