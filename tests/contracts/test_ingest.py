"""The ingest gateway (T067): the root `api/ingest/openapi.yaml`, its fifteen operations and the
engine's five pairs, the rows H01 to H06 of `.workspace/tmp/2026-12-11-p7-T067-contract.md`, Part D.

The fifteen operations live INLINE in the root (F-T67-d): there are no path files. The reader walks
them from the root's `paths` and takes the generic helpers of `tests/contracts/test_data_plane.py`
by name. The module-level constants below (`ROOT`, `OPENAPI`, `SCHEMAS_DIRS`, `EXAMPLES_DIRS`,
`INVENTORY`, ...) are read at call time, so `test_ingest_chaos.py` may monkeypatch them.

A row that needs a file the tree does not hold fails by an assertion naming it, never by an
exception: every read here is guarded, and a `$ref` that names nothing becomes a failure.
`test_ingest_documents.py` takes this module's names by name.
"""

import json
import re
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from typing import Any

import yaml

from scripts.contracts import engine_drift
from tests.contracts.test_data_plane import (
    METHODS,
    OPERATION_ID,
    _nodes,
    _oid,
    _rel,
    free_text,
)

ROOT = Path(__file__).resolve().parents[2]
INGEST = ROOT / "api" / "ingest"
OPENAPI = INGEST / "openapi.yaml"
TAGS: tuple[str, ...] = ("hints", "lookups", "published")
SCHEMAS_DIRS: dict[str, Path] = {tag: INGEST / "components" / "schemas" / tag for tag in TAGS}
EXAMPLES_DIRS: dict[str, Path] = {tag: ROOT / "api" / "examples" / "ingest" / tag for tag in TAGS}
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
INVENTORY = (
    ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "data-plane-ingest-gateway.md"
)
HEADING = "## Ingest ("
ROW_PREFIX = re.compile(r"^\| (?:hints|lookups|published)_")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
OPERATIONS = 15
PERMISSION = "dataplane.ingest"
SERVERS: list[dict[str, str]] = [{"url": "/ingest/v1"}]
SECURITY: list[dict[str, list[str]]] = [{"dataPlaneToken": []}]
LINE_CEILING = 1000
MARKS_BANNED = (
    "x-kroker-public",
    "x-kroker-principal",
    "x-kroker-starts-work",
    "x-kroker-editable",
    "x-kroker-capability",
    "x-kroker-parity",
)
CONTENT_CLASS = "x-kroker-content-class"
CLASSES = frozenset({"B", "C", "D"})
PROBLEM_MEDIA = "application/problem+json"
JSON_MEDIA = "application/json"
MAX_DEPTH = 128
# D1 (c), D6 - the schema files each tag holds, by name, 8 + 13 + 14 = 35.
SCHEMA_FILES: dict[str, tuple[str, ...]] = {
    "hints": (
        "HintsAccepted",
        "HeartbeatWrite",
        "HeartbeatAck",
        "AuditEntryWrite",
        "AuditEntryCreated",
        "Problem401Unauthenticated",
        "Problem403Forbidden",
        "Problem422ValidationFailed",
    ),
    "lookups": (
        "AgentAccessLookup",
        "SecretRefMetadata",
        "RunAsLookup",
        "AgentSessionLookup",
        "BrainSpacePermissionItem",
        "BrainSpacePermissionsLookup",
        "QuotaSettingsLookup",
        "JwkSet",
        "Jwk",
        "ProjectRefsLookup",
        "Problem401Unauthenticated",
        "Problem403Forbidden",
        "Problem404NotFound",
    ),
    "published": (
        "OnBehalfOf",
        "AgentSessionRef",
        "Principal",
        "PublishedMessage",
        "PublishedMessageCreated",
        "CardAction",
        "ProposedCard",
        "ProposedCardCreated",
        "PublishedProposal",
        "PublishedProposalCreated",
        "Problem401Unauthenticated",
        "Problem403Forbidden",
        "Problem404NotFound",
        "Problem422ValidationFailed",
    ),
}
# The published text schemas: each string with a maxLength is class B (D6).
PUBLISHED_TEXT = ("PublishedMessage", "ProposedCard", "PublishedProposal", "CardAction")
# The one `$ref`'d body per published POST, and its engine model's name (D4).
PUBLISHED_BODY = {
    "published_postMessage": "PublishedMessage",
    "published_postCard": "ProposedCard",
    "published_postProposal": "PublishedProposal",
}
# D4, F-T67-a: the engine's comparison sets these two keys aside, and only these two.
ENGINE_SET_ASIDE = frozenset({"x-kroker-content-class", "x-open-enum"})
ENGINE_LINE = "5 of 5 pairs equal; 0 waiting for T067"
# D1 (c), F-T67-b: sha256 of `core.yaml#/Principal` as canonical JSON, at the RED base (HEAD
# c187483a4f). core.yaml stays untouched, so this digest stays too.
PRINCIPAL_SHA = "a1d92da4dcbd64bf92cf01060fdbb806c2a40e17c897ff94f888671e4ad776a5"


def _document(path: Path) -> dict[str, Any] | None:
    """The YAML mapping at `path`; None when the tree does not hold one."""
    if not path.is_file():
        return None
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    return document if isinstance(document, dict) else None


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem; any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def schema_file(path: Path) -> dict[str, Any] | None:
    """The schema a file holds, unwrapped; None when the tree does not hold a mapping there."""
    document = _document(path)
    return None if document is None else _unwrap(document, path)


def _locate_safe(ref: str, base: Path) -> tuple[Any, Path, str]:
    """The node a `$ref` names, the file it lives in and its pointer. A ref that names nothing
    raises ValueError, naming it; nothing else escapes."""
    name, _, pointer = ref.partition("#")
    file = (base.parent / name).resolve() if name else base.resolve()
    document = _document(file)
    if document is None:
        raise ValueError(f"$ref {ref!r} in {_rel(base)} names no mapping file: {_rel(file)}")
    node: Any = document
    for part in [item for item in pointer.split("/") if item]:
        key = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or key not in node:
            raise ValueError(f"$ref {ref!r} in {_rel(base)}: no {key!r} at {pointer!r}")
        node = node[key]
    return node, file, pointer


def _follow(node: Any, base: Path, failures: list[str], label: str) -> tuple[Any, Path] | None:
    """The node a `$ref` chain ends in, with the file it lives in; None (and a failure) when a
    ref names nothing."""
    hops = 0
    while isinstance(node, dict) and isinstance(node.get("$ref"), str):
        if hops >= MAX_DEPTH:
            failures.append(f"{label}: more than {MAX_DEPTH} $ref hops")
            return None
        try:
            node, base, _ = _locate_safe(node["$ref"], base)
        except ValueError as error:
            failures.append(f"{label}: {error}")
            return None
        hops += 1
    return node, base


def _enum_values(node: Any, base: Path, depth: int = 0) -> set[str] | None:
    """The values a `code` property admits by const or enum; None when it admits no closed set."""
    if not isinstance(node, dict) or depth > MAX_DEPTH:
        return None
    if isinstance(node.get("$ref"), str):
        target, file, _ = _locate_safe(node["$ref"], base)
        return _enum_values(target, file, depth + 1)
    if "const" in node:
        return {str(node["const"])}
    if isinstance(node.get("enum"), list):
        return {str(item) for item in node["enum"]}
    return None


def admits(node: Any, base: Path, depth: int = 0) -> set[str] | None:
    """The codes a problem schema admits: its `code` by const or enum, intersected over its allOf
    members (each `$ref` followed from its own file). None when no member constrains `code`.
    Raises ValueError for a `$ref` that names nothing."""
    if not isinstance(node, dict) or depth > MAX_DEPTH:
        return None
    if isinstance(node.get("$ref"), str):
        target, file, _ = _locate_safe(node["$ref"], base)
        return admits(target, file, depth + 1)
    found: list[set[str]] = []
    props = node.get("properties")
    if isinstance(props, dict) and isinstance(props.get("code"), dict):
        own = _enum_values(props["code"], base, depth + 1)
        if own is not None:
            found.append(own)
    members = node.get("allOf")
    for member in members if isinstance(members, list) else []:
        got = admits(member, base, depth + 1)
        if got is not None:
            found.append(got)
    if not found:
        return None
    values = set(found[0])
    for other in found[1:]:
        values &= other
    return values


def _split(line: str) -> list[str]:
    """The cells of an inventory row: split on the unescaped pipes; `\\|` is a pipe in a cell."""
    cells = [cell.strip() for cell in UNESCAPED_PIPE.split(line.strip().strip("|"))]
    return [cell.replace("\\|", "|") for cell in cells]


def inventory_rows() -> list[dict[str, str]]:
    """The rows of the Ingest section of the inventory: operation_id, method and path (cut at its
    parenthetical). The section names no permission; D3 gives `dataplane.ingest` to every row."""
    if not INVENTORY.is_file():
        return []
    lines = INVENTORY.read_text(encoding="utf-8").splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith(HEADING)]
    if not starts:
        return []
    rows: list[dict[str, str]] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## "):
            break
        if not ROW_PREFIX.match(line):
            continue
        cells = _split(line)
        cells += [""] * (4 - len(cells))
        method, _, route = cells[1].partition(" ")
        rows.append(
            {
                "operation_id": cells[0],
                "method": method,
                # cut at the parenthetical, or at the em dash that marks a deprecated row (CR-P3-02)
                "path": re.split(r" \(| —", route)[0].strip(),
            }
        )
    return rows


def operations() -> list[tuple[str, str, dict[str, Any], Path]]:
    """(METHOD, path, operation, the root file) of each operation the root holds inline, in the
    root's order. A path item that is a `$ref` holds none, and is not walked."""
    found: list[tuple[str, str, dict[str, Any], Path]] = []
    document = _document(OPENAPI)
    if document is None or not isinstance(document.get("paths"), dict):
        return found
    for route, item in document["paths"].items():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if str(method).lower() in METHODS and isinstance(operation, dict):
                found.append((str(method).upper(), str(route), operation, OPENAPI.resolve()))
    return found


def _premise(failures: list[str], found: list[Any]) -> None:
    """The premise of a row that walks the fifteen operations: a walk over the wrong count fails."""
    if len(found) != OPERATIONS:
        failures.append(f"premise: the root holds {len(found)} operations, expected {OPERATIONS}")


def _parameters(
    op: dict[str, Any], base: Path, failures: list[str], label: str
) -> list[dict[str, Any]]:
    """The operation's parameters, each with its `$ref` followed, as mappings."""
    raw = op.get("parameters", [])
    found: list[dict[str, Any]] = []
    for parameter in raw if isinstance(raw, list) else []:
        resolved = _follow(parameter, base, failures, label)
        if resolved is not None and isinstance(resolved[0], dict):
            found.append(resolved[0])
    return found


def _registered() -> set[str]:
    """The names api/permissions.yaml defines: the keys of `permissions:` and of
    `pseudo_permissions:`, where `dataplane.ingest` is held (line 421); empty when absent."""
    document = _document(PERMISSIONS) or {}
    names: set[str] = set()
    for section in ("permissions", "pseudo_permissions"):
        block = document.get(section)
        if isinstance(block, dict):
            names |= {str(key) for key in block}
    return names


def _schema_paths() -> list[Path]:
    """The 35 schema files the three tag directories hold, as their names say."""
    return [SCHEMAS_DIRS[tag] / f"{name}.yaml" for tag in TAGS for name in SCHEMA_FILES[tag]]


def _root_nodes() -> list[tuple[Path, str, dict[str, Any]]]:
    """Every mapping of every YAML file under api/ingest, with its file and pointer; a file that
    does not load as a mapping is reported by H06 itself."""
    found: list[tuple[Path, str, dict[str, Any]]] = []
    for file in sorted(INGEST.rglob("*.yaml")):
        document = _document(file)
        if document is not None:
            found.extend(_nodes([(file, document)]))
    return found


# H01 - D1 (a), D2, D8, F-T67-d: the root keeps its metadata (servers, security, the three tags);
# it holds all fifteen path items INLINE, none a `$ref`; it stays under the 1,000-line ceiling; its
# fifteen (operationId, METHOD, path) EQUAL the Ingest section's fifteen rows, verbatim.
def test_h01_the_root_holds_twelve_inline_items_equal_to_the_inventory() -> None:
    failures: list[str] = []
    if not OPENAPI.is_file():
        failures.append(f"{_rel(OPENAPI)} is absent")
    else:
        lines = len(OPENAPI.read_text(encoding="utf-8").splitlines())
        if lines >= LINE_CEILING:
            failures.append(f"{_rel(OPENAPI)} holds {lines} lines, ceiling is {LINE_CEILING}")
    document = _document(OPENAPI)
    if document is None:
        failures.append(f"{_rel(OPENAPI)} does not load as a mapping")
        document = {}
    if document.get("servers") != SERVERS:
        failures.append(f"the root's servers are {document.get('servers')}, expected {SERVERS}")
    if document.get("security") != SECURITY:
        failures.append(f"the root's security is {document.get('security')}, expected {SECURITY}")
    tags = document.get("tags")
    names = (
        {tag.get("name") for tag in tags if isinstance(tag, dict)}
        if isinstance(tags, list)
        else set()
    )
    if names != set(TAGS):
        failures.append(f"the root's tags are {sorted(map(str, names))}, expected {list(TAGS)}")
    paths = document.get("paths")
    if not isinstance(paths, dict):
        failures.append("the root's paths is not a mapping")
        paths = {}
    for route, item in paths.items():
        if not isinstance(item, dict) or "$ref" in item:
            failures.append(f"{route} is not an inline path item")
    found = operations()
    _premise(failures, found)
    rows = inventory_rows()
    if len(rows) != OPERATIONS:
        failures.append(f"the inventory's ingest rows number {len(rows)}, expected {OPERATIONS}")
    expected = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    held = {(_oid(op), method, route) for method, route, op, _ in found}
    for oid, method, route in sorted(expected - held):
        failures.append(f"{oid} {method} {route} is an inventory row, and no operation carries it")
    for oid, method, route in sorted(held - expected):
        failures.append(f"{oid} {method} {route} is an operation, and no inventory row names it")
    assert failures == []


# H02 - D3 on each of the twelve: the operationId matches OPERATION_ID and names its tag first; the
# operation's one tag is that tag; a non-empty summary and description; every path parameter is
# REQUIRED with a string schema; none of the six marks D3 forbids is declared.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    failures: list[str] = []
    found = operations()
    _premise(failures, found)
    for _, route, op, base in found:
        oid = _oid(op)
        label = f"{oid} at {route}"
        prefix = oid.split("_")[0]
        if not OPERATION_ID.match(oid) or prefix not in TAGS:
            failures.append(f"{label}: its operationId is not <tag>_<verb><Object> over a tag")
        if op.get("tags") != [prefix]:
            failures.append(f"{label}: its tags are {op.get('tags')}, expected [{prefix!r}]")
        for field in ("summary", "description"):
            text = op.get(field)
            if not isinstance(text, str) or not text.strip():
                failures.append(f"{label}: it has no {field}")
        for mark in MARKS_BANNED:
            if mark in op:
                failures.append(f"{label}: it declares {mark}")
        for parameter in _parameters(op, base, failures, label):
            if parameter.get("in") != "path":
                continue
            if parameter.get("required") is not True:
                failures.append(f"{label}: path parameter {parameter.get('name')} is not REQUIRED")
            schema = _follow(parameter.get("schema"), base, failures, label)
            if schema is None or not isinstance(schema[0], dict):
                failures.append(f"{label}: path parameter {parameter.get('name')} has no schema")
            elif schema[0].get("type") != "string":
                failures.append(f"{label}: path parameter {parameter.get('name')} is not a string")
    assert failures == []


# H03 - D5: every one of the twelve declares `x-kroker-permission: dataplane.ingest`, which
# api/permissions.yaml defines; none declares any other permission, and none declares
# `x-kroker-principal: person` (the data-plane credential is never a person).
def test_h03_all_twelve_declare_dataplane_ingest_and_no_other() -> None:
    failures: list[str] = []
    found = operations()
    _premise(failures, found)
    if PERMISSION not in _registered():
        failures.append(f"{_rel(PERMISSIONS)} does not define {PERMISSION}")
    for _, route, op, _ in found:
        label = f"{_oid(op)} at {route}"
        if op.get("x-kroker-permission") != PERMISSION:
            failures.append(
                f"{label}: its permission is {op.get('x-kroker-permission')}, expected {PERMISSION}"
            )
        if op.get("x-kroker-principal") == "person":
            failures.append(f"{label}: it declares x-kroker-principal: person")
    assert failures == []


# CR-P3-02 §4.1: the JWK Set and the project list name no resource, so they document no 404.
NO_NOT_FOUND = frozenset({"lookups_getJwks", "lookups_listProjects"})


# H04 - D6, D8: every operation documents its 401 (`unauthenticated`) and 403
# (`not_in_mapped_role`); the six lookups and the three published POSTs document 404 (`not_found`);
# the three hints POSTs and the three published POSTs document 422 (`validation_failed`). Each of
# these is an `application/problem+json` body whose `code` admits exactly the one value.
def test_h04_every_operation_documents_its_problem_responses() -> None:
    failures: list[str] = []
    found = operations()
    _premise(failures, found)
    codes = {"401": "unauthenticated", "403": "not_in_mapped_role"}
    codes |= {"404": "not_found", "422": "validation_failed"}
    for _, route, op, base in found:
        oid = _oid(op)
        tag = oid.split("_")[0]
        wanted = {"401", "403"}
        if tag in ("lookups", "published") and oid not in NO_NOT_FOUND:
            wanted.add("404")
        if tag in ("hints", "published"):
            wanted.add("422")
        responses = op.get("responses")
        responses = responses if isinstance(responses, dict) else {}
        for status in sorted(wanted):
            label = f"{oid} at {route} {status}"
            raw = responses.get(status, responses.get(int(status)))
            if raw is None:
                failures.append(f"{label}: it documents no {status}")
                continue
            resolved = _follow(raw, base, failures, label)
            if resolved is None or not isinstance(resolved[0], dict):
                continue
            node, file = resolved
            content = node.get("content")
            media = content.get(PROBLEM_MEDIA) if isinstance(content, dict) else None
            if not isinstance(media, dict):
                failures.append(f"{label}: it is not an {PROBLEM_MEDIA} body")
                continue
            try:
                held = admits(media.get("schema"), file)
            except ValueError as error:
                failures.append(f"{label}: {error}")
                continue
            if held != {codes[status]}:
                failures.append(f"{label}: its code admits {sorted(held or [])}")
    assert failures == []


def _body_schema(
    op: dict[str, Any], base: Path, failures: list[str], label: str
) -> tuple[Any, Path] | None:
    """The JSON request body schema of an operation, its `$ref`s followed; None (and a failure)
    when the operation documents none."""
    if "requestBody" not in op:
        failures.append(f"{label}: it documents no requestBody")
        return None
    resolved = _follow(op["requestBody"], base, failures, label)
    if resolved is None or not isinstance(resolved[0], dict):
        return None
    content = resolved[0].get("content")
    media = content.get(JSON_MEDIA) if isinstance(content, dict) else None
    if not isinstance(media, dict) or "schema" not in media:
        failures.append(f"{label}: its requestBody has no {JSON_MEDIA} schema")
        return None
    return media["schema"], resolved[1]


def _engine(failures: list[str]) -> None:
    """D4: the engine's comparison, five pairs with no difference and none waiting; its SET_ASIDE
    is the two keys F-T67-a names; `main()` returns 0 and prints the acceptance line."""
    if engine_drift.SET_ASIDE != ENGINE_SET_ASIDE:
        failures.append(f"engine_drift.SET_ASIDE is {sorted(engine_drift.SET_ASIDE)}")
    if len(engine_drift.PAIRS) != 5:
        failures.append(f"engine_drift declares {len(engine_drift.PAIRS)} pairs, expected 5")
    for pair in engine_drift.PAIRS:
        try:
            result = engine_drift.check_pair(pair)
        except engine_drift.DocumentError as error:
            failures.append(f"{pair.name}: {error}")
            continue
        if result.waiting:
            failures.append(f"{pair.name} is waiting: {result.lines[0]}")
        elif result.differences:
            failures.append(f"{pair.name} differs in {result.differences}: {result.lines[0]}")
    buffer = StringIO()
    with redirect_stdout(buffer):
        status = engine_drift.main()
    printed = buffer.getvalue().strip().splitlines()
    if status != 0:
        failures.append(f"engine_drift.main() returns {status}, expected 0")
    if not printed or not printed[-1].endswith(ENGINE_LINE):
        failures.append(f"engine_drift.main() last line is {printed[-1:]}, expected {ENGINE_LINE}")


# H05 - D4, F-T67-a/c: the engine's parity. `hints_postHints` declares its inline wrapper
# {hints: [EventHint]} (type object, additionalProperties false, required [hints], minItems 1,
# items `$ref` core.yaml#/EventHint); each published POST's request body `$ref`s its schema, from
# the published directory; the five pairs equal under engine_drift with SET_ASIDE F-T67-a names,
# and main() returns 0 printing `5 of 5 pairs equal; 0 waiting for T067`.
def test_h05_the_engine_pairs_are_equal_and_the_wrapper_is_declared() -> None:
    failures: list[str] = []
    found = operations()
    _premise(failures, found)
    by_id = {_oid(op): (route, op, base) for _, route, op, base in found}
    if "hints_postHints" not in by_id:
        failures.append("hints_postHints is absent from the root")
    else:
        route, op, base = by_id["hints_postHints"]
        label = f"hints_postHints at {route}"
        resolved = _body_schema(op, base, failures, label)
        if resolved is not None:
            schema, file = resolved
            props = schema.get("properties") if isinstance(schema, dict) else None
            wrapper = props.get("hints") if isinstance(props, dict) else None
            items = wrapper.get("items") if isinstance(wrapper, dict) else None
            ref = items.get("$ref") if isinstance(items, dict) else None
            if not (
                isinstance(schema, dict)
                and schema.get("type") == "object"
                and schema.get("additionalProperties") is False
                and schema.get("required") == ["hints"]
                and isinstance(wrapper, dict)
                and wrapper.get("type") == "array"
                and wrapper.get("minItems") == 1
            ):
                failures.append(
                    f"{label}: its body is not the inline {{hints: [EventHint]}} wrapper"
                )
            if not isinstance(ref, str):
                failures.append(f"{label}: its items name no $ref")
            else:
                try:
                    _, target, pointer = _locate_safe(ref, file)
                except ValueError as error:
                    failures.append(f"{label}: {error}")
                else:
                    if target != CORE.resolve() or pointer != "/EventHint":
                        failures.append(f"{label}: its items do not $ref core.yaml#/EventHint")
    for oid, name in PUBLISHED_BODY.items():
        if oid not in by_id:
            failures.append(f"{oid} is absent from the root")
            continue
        route, op, base = by_id[oid]
        label = f"{oid} at {route}"
        resolved = _body_schema(op, base, failures, label)
        if resolved is None:
            continue
        schema, file = resolved
        ref = schema.get("$ref") if isinstance(schema, dict) else None
        if not isinstance(ref, str):
            failures.append(f"{label}: its body does not $ref a schema")
            continue
        try:
            _, target, pointer = _locate_safe(ref, file)
        except ValueError as error:
            failures.append(f"{label}: {error}")
            continue
        wanted = (SCHEMAS_DIRS["published"] / f"{name}.yaml").resolve()
        if target != wanted or pointer != f"/{name}":
            failures.append(f"{label}: its body does not $ref published/{name}.yaml#/{name}")
    _engine(failures)
    assert failures == []


# H06 - D6, D1 (c), D5: the content classes and the open enums, over the files that exist. First
# the premise: the fifteen operations and the 35 schema files. Then no Class A anywhere in
# api/ingest; every free-text string schema of the schema files and the root's bodies declares a
# class in {B, C, D}, and the published text fields are B; every enum declares a boolean
# `x-open-enum`; core.yaml#/Principal is byte-for-byte the pinned digest.
def test_h06_no_class_a_free_text_is_classed_and_enums_are_open() -> None:
    failures: list[str] = []
    found = operations()
    _premise(failures, found)
    present = [path for path in _schema_paths() if path.is_file()]
    if len(present) != 35:
        failures.append(f"the schema directories hold {len(present)} of the 35 schema files")
    for file in sorted(INGEST.rglob("*.yaml")):
        if _document(file) is None:
            failures.append(f"{_rel(file)} does not load as a mapping")
    for file, pointer, node in _root_nodes():
        if node.get(CONTENT_CLASS) == "A":
            failures.append(f"{_rel(file)} {pointer} is class A: forbidden under api/ingest")
        if "enum" in node and not isinstance(node.get("x-open-enum"), bool):
            failures.append(f"{_rel(file)} {pointer} is an enum with no boolean x-open-enum")
        if "/parameters/" in pointer or not free_text(node):
            continue
        declared = node.get(CONTENT_CLASS)
        if declared not in CLASSES:
            failures.append(f"{_rel(file)} {pointer} is free text with class {declared!r}")
    for name in PUBLISHED_TEXT:
        path = SCHEMAS_DIRS["published"] / f"{name}.yaml"
        document = schema_file(path)
        if document is None:
            continue
        for _, pointer, node in _nodes([(path, document)]):
            if node.get("type") == "string" and "maxLength" in node:
                if node.get(CONTENT_CLASS) != "B":
                    failures.append(f"{_rel(path)} {pointer} is a published text field, not B")
    principal = (_document(CORE) or {}).get("Principal")
    digest = sha256(json.dumps(principal, sort_keys=True, separators=(",", ":")).encode())
    if digest.hexdigest() != PRINCIPAL_SHA:
        failures.append(f"{_rel(CORE)}#/Principal is not the pinned Principal (it moved)")
    assert failures == []
