"""The control plane's capabilities documents against the inventory and the contract's rules (T047).

This file holds the reader (D12) and the rows H01 to H09 of the contract
`.workspace/tmp/2026-11-30-p7-T047-contract.md`, Parts B and D. It pins the path file
`api/control-plane/paths/capabilities.yaml` (three operations on three paths) against the three
rows of section `paths/capabilities.yaml` of
`.specify/specs/027-p7-console/contracts/control-plane.md` and against the contract's rules:
H01 the path file's keys against the root's references and the inventory's paths; H02 and H03
the operations against the inventory and D3; H04 to H06 the unsafe row, the 401 and the
permissions; H07 to H09 the capabilities document, the licence upload and the plane health.
The reader loads YAML with `yaml.safe_load`, follows local `$ref`s, and runs no Node and no
bundler. The audit file's rows, H10 to H16, are in `test_audit.py`, which takes this file's
reader. H01 passes on today's tree and H02 to H16 fail: the path files are stubs, and their
operations, schemas and examples are GREEN's. The refusals are qa-chaos's, in
`test_capabilities_chaos.py` and `test_audit_chaos.py`, which import this file's reader.
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
PATHS: dict[str, Path] = {
    "capabilities": ROOT / "api" / "control-plane" / "paths" / "capabilities.yaml",
    "audit": ROOT / "api" / "control-plane" / "paths" / "audit.yaml",
}
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas"
EXAMPLES: dict[str, Path] = {
    "capabilities": ROOT / "api" / "examples" / "control-plane" / "capabilities",
    "audit": ROOT / "api" / "examples" / "control-plane" / "audit",
}
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
CORE = SCHEMAS / "core" / "core.yaml"
DOMAINS = ("capabilities", "audit")
COUNTS = {"capabilities": 3, "audit": 1}
MARKER = "x-kroker-content-class"
MARKS = ("x-kroker-principal", "x-kroker-editable", "x-kroker-starts-work", "x-kroker-parity")
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")


def load(path: Path) -> dict[str, Any]:
    """The YAML document at `path`, by yaml.safe_load; a document that is not a mapping stops it."""
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError(f"{path} does not load as a mapping")
    return document


def _at(root: Path, path: Path) -> Path:
    """`path` under `root`: the tree's file for ROOT, a chaos row's copy for another root."""
    return root / path.relative_to(ROOT)


def _escape(key: object) -> str:
    """A key as a JSON pointer segment (RFC 6901)."""
    return str(key).replace("~", "~0").replace("/", "~1")


def _key(pointer: str) -> str:
    """The key a one-segment JSON pointer names: `/~1company` is `/company`."""
    return pointer.removeprefix("/").replace("~1", "/").replace("~0", "~")


def _rel(path: Path) -> str:
    """A file's path from the repository's root when it lies there, else as given."""
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()


def _child(node: Any, key: str) -> tuple[str, Any] | None:
    """The child of a mapping or a list under `key` (text), with its key as text; None if none."""
    if isinstance(node, dict):
        for name, value in node.items():
            if str(name) == key:
                return str(name), value
    if isinstance(node, list) and key.isdigit() and int(key) < len(node):
        return key, node[int(key)]
    return None


def _locate(ref: str, base: Path) -> tuple[Any, Path, str]:
    """The node a `$ref` names, the file it lives in, and its pointer; `base` holds the `$ref`."""
    name, _, pointer = ref.partition("#")
    file = base if not name else (base.parent / name).resolve()
    if not file.is_file():
        raise ValueError(f"$ref {ref!r} in {_rel(base)} names no file: {_rel(file)}")
    node: Any = load(file)
    for part in [item for item in pointer.split("/") if item]:
        child = _child(node, _key(part))
        if child is None:
            raise ValueError(f"$ref {ref!r} in {_rel(base)}: no {_key(part)!r} at {pointer!r}")
        node = child[1]
    return node, file, pointer


def _deref(node: Any, base: Path, hops: int) -> Any:
    """`node` with its `$ref` followed, its own siblings merged over the target."""
    if not (isinstance(node, dict) and "$ref" in node):
        return node
    if hops >= MAX_REF_HOPS:
        raise ValueError(f"more than {MAX_REF_HOPS} $ref hops from {_rel(base)}")
    target, file, _ = _locate(node["$ref"], base)
    resolved = _deref(target, file, hops + 1)
    siblings = {key: value for key, value in node.items() if key != "$ref"}
    if siblings and isinstance(resolved, dict):
        return {**resolved, **siblings}
    return resolved


def deref(node: Any, base: Path) -> Any:
    """`node` with its local `$ref` followed (D12): the target, its siblings merged over it.

    At most MAX_REF_HOPS hops. A `$ref` that names no file, or no pointer in it, stops the reader
    with a ValueError naming it.
    """
    return _deref(node, base, 0)


def _follow(node: Any, base: Path) -> tuple[Any, Path]:
    """The node at the end of a chain of `$ref`s, and the file it lives in."""
    hops = 0
    while isinstance(node, dict) and "$ref" in node:
        if hops >= MAX_REF_HOPS:
            raise ValueError(f"more than {MAX_REF_HOPS} $ref hops from {_rel(base)}")
        node, base, _ = _locate(node["$ref"], base)
        hops += 1
    return node, base


def _inline(node: Any, base: Path, hops: int = 0) -> Any:
    """`node` with every `$ref`, at any depth, replaced by its target: a plain document."""
    if isinstance(node, list):
        return [_inline(item, base, hops) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" not in node:
        return {key: _inline(value, base, hops) for key, value in node.items()}
    if hops >= MAX_REF_HOPS:
        raise ValueError(f"more than {MAX_REF_HOPS} $ref hops from {_rel(base)}")
    target, file, _ = _locate(node["$ref"], base)
    resolved = _inline(target, file, hops + 1)
    siblings = {key: _inline(value, base, hops + 1) for key, value in node.items() if key != "$ref"}
    return {**resolved, **siblings} if isinstance(resolved, dict) else resolved


def _merged(node: Any, base: Path) -> dict[str, Any]:
    """A schema inlined, with each allOf member's properties and required names merged in."""
    schema = _inline(node, base)
    if not isinstance(schema, dict):
        return {}
    properties = dict(schema.get("properties", {}))
    required = list(schema.get("required", []))
    for member in schema.get("allOf", []):
        flat = _merged(member, base)
        properties.update(flat.get("properties", {}))
        required.extend(flat.get("required", []))
    return {**schema, "properties": properties, "required": required}


def _props(node: Any, base: Path) -> dict[str, Any]:
    """The properties of a schema, flattened and inlined: `{}` for no schema."""
    return _merged(node, base).get("properties", {})


def _prop(props: dict[str, Any], name: str) -> dict[str, Any]:
    """The property `name` of a flattened schema, as a mapping; `{}` when it is not there."""
    value = props.get(name)
    return value if isinstance(value, dict) else {}


def _responses(operation: dict[str, Any]) -> dict[str, Any]:
    """The operation's responses keyed by status as text (a YAML 200 key is an int)."""
    responses = operation.get("responses", {})
    if not isinstance(responses, dict):
        return {}
    return {str(status): spelled for status, spelled in responses.items()}


def _base(root: Path = ROOT, domain: str = "capabilities") -> Path:
    """The path file of `domain` under `root`: the file its `$ref`s and examples lead from."""
    return _at(root, PATHS[domain])


def operations(
    root: Path = ROOT, domain: str = "capabilities"
) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over the keys of the domain's path file, in the file's order."""
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path, item in load(_base(root, domain)).items():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found.append((method.upper(), path, operation))
    return found


def _counted(
    root: Path = ROOT, domain: str = "capabilities"
) -> list[tuple[str, str, dict[str, Any]]]:
    """The domain's operations, asserted to be their count (D12): the premise of every row."""
    found = operations(root, domain)
    assert len(found) == COUNTS[domain], (
        f"premise: the {domain} path file holds {len(found)} operations, expected {COUNTS[domain]}"
    )
    return found


def _find(
    found: list[tuple[str, str, dict[str, Any]]], method: str, path: str
) -> dict[str, Any] | None:
    """The operation at `method` and `path` among `found`; None when none is there."""
    for item_method, item_path, operation in found:
        if (item_method, item_path) == (method, path):
            return operation
    return None


def response(
    operation: dict[str, Any], status: str, root: Path = ROOT, domain: str = "capabilities"
) -> Any:
    """The dereferenced response of `operation` at `status`; None when it documents none."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else deref(spelled, _base(root, domain))


def _response_at(
    operation: dict[str, Any], status: str, root: Path = ROOT, domain: str = "capabilities"
) -> tuple[Any, Path] | None:
    """The response at `status` with its `$ref` followed, and the file it is declared in: a
    response in responses.yaml names its schemas from that file, not from the path file."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else _follow(spelled, _base(root, domain))


def _media(response_node: Any) -> tuple[str, Any] | None:
    """The media type a body is read from: application/json, else the first +json type."""
    content = response_node.get("content") if isinstance(response_node, dict) else None
    if not isinstance(content, dict) or not content:
        return None
    keys = [str(key) for key in content]
    name = next((key for key in keys if key == "application/json"), None)
    name = name or next((key for key in keys if "+json" in key), keys[0])
    return name, content[name]


def _schema_at(
    operation: dict[str, Any], status: str, root: Path = ROOT, domain: str = "capabilities"
) -> tuple[dict[str, Any], Path] | None:
    """The body schema of the response at `status`, its `$ref`s followed, and its file; None when
    the response documents no schema that is a mapping."""
    found = _response_at(operation, status, root, domain)
    if found is None:
        return None
    chosen = _media(found[0])
    if chosen is None or not isinstance(chosen[1], dict):
        return None
    schema, file = _follow(chosen[1].get("schema"), found[1])
    return (schema, file) if isinstance(schema, dict) else None


def _code_values(node: Any) -> set[str]:
    """The values a schema's `code` property admits, by enum or const, over allOf, oneOf, anyOf."""
    if not isinstance(node, dict):
        return set()
    values: set[str] = set()
    props = node.get("properties")
    code = props.get("code") if isinstance(props, dict) else None
    if isinstance(code, dict):
        enum = code.get("enum")
        if isinstance(enum, list):
            values |= {str(item) for item in enum}
        if "const" in code:
            values.add(str(code["const"]))
    for key in ("allOf", "oneOf", "anyOf"):
        members = node.get(key)
        for member in members if isinstance(members, list) else []:
            values |= _code_values(member)
    return values


def _admits(
    operation: dict[str, Any],
    status: str,
    code: str,
    root: Path = ROOT,
    domain: str = "capabilities",
) -> bool:
    """Whether the body of the response at `status` admits `code` as its `code` property."""
    found = _schema_at(operation, status, root, domain)
    return found is not None and code in _code_values(_inline(found[0], found[1]))


def _header(operation: dict[str, Any], name: str, base: Path) -> dict[str, Any] | None:
    """The header parameter `name` of the operation, its refs followed; None when absent."""
    for parameter in operation.get("parameters", []):
        resolved = deref(parameter, base)
        if (
            isinstance(resolved, dict)
            and resolved.get("in") == "header"
            and resolved.get("name") == name
        ):
            return resolved
    return None


def inventory_rows(root: Path = ROOT, domain: str = "capabilities") -> list[dict[str, Any]]:
    """The rows of the domain's section of the inventory: operation_id, method, path (the
    parenthetical after it cut), permission (its parenthetical cut), marks (split on `, `, the
    empty cell none), serves and cr. A section the inventory does not hold gives no rows."""
    lines = _at(root, INVENTORY).read_text(encoding="utf-8").splitlines()
    heading = f"## `paths/{domain}.yaml`"
    starts = [index for index, line in enumerate(lines) if line.startswith(heading)]
    if not starts:
        return []
    rows: list[dict[str, Any]] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## "):
            break
        if not line.startswith(f"| {domain}_"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 6:
            raise ValueError(
                f"{_rel(_at(root, INVENTORY))}: a row of {domain} has {len(cells)} cells"
            )
        method, _, route = cells[1].partition(" ")
        rows.append(
            {
                "operation_id": cells[0],
                "method": method,
                "path": route.split(" (")[0],
                "permission": cells[2].split(" (")[0],
                "marks": [mark for mark in cells[3].split(", ") if mark],
                "serves": cells[4],
                "cr": cells[5],
            }
        )
    return rows


def oracle_names(root: Path = ROOT) -> set[str]:
    """The names the oracle holds: the keys of `permissions:` and of `pseudo_permissions:`."""
    document = load(_at(root, PERMISSIONS))
    return set(document.get("permissions", {})) | set(document.get("pseudo_permissions", {}))


def free_text(schema: Any) -> bool:
    """A string schema with none of enum, const, format and pattern: free text (kroker.js:273)."""
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    is_string = kind == "string" or (isinstance(kind, list) and "string" in kind)
    keywords = ("enum", "const", "format", "pattern")
    return is_string and all(schema.get(key) is None for key in keywords)


def _nullable(schema: Any) -> bool:
    """Whether a schema admits null: `nullable: true`, null among its types, or a null member of
    oneOf or anyOf (OpenAPI 3.1 has no `nullable`; the sibling form is read as well)."""
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    if schema.get("nullable") is True or kind == "null":
        return True
    if isinstance(kind, list) and "null" in kind:
        return True
    for key in ("oneOf", "anyOf"):
        members = schema.get(key)
        for member in members if isinstance(members, list) else []:
            if isinstance(member, dict) and member.get("type") == "null":
                return True
    return False


def _int_or_null(schema: dict[str, Any]) -> bool:
    """Whether a schema is an integer that admits null."""
    kind = schema.get("type")
    if isinstance(kind, list):
        return set(kind) == {"integer", "null"}
    return kind == "integer" and _nullable(schema)


def _documents(root: Path = ROOT, domain: str = "capabilities") -> list[tuple[Path, Any]]:
    """The domain's path file and every file of its schemas directory, each loaded: the documents
    a row reads. A schemas directory the tree does not hold adds no file."""
    files = [_base(root, domain)]
    schemas = _at(root, SCHEMAS / domain)
    if schemas.is_dir():
        files += sorted(schemas.rglob("*.yaml"))
    return [(file, load(file)) for file in files]


def _walk(node: Any, file: Path, pointer: str) -> Iterator[tuple[Path, str, dict[str, Any]]]:
    """Every mapping under `node`, with its file and its pointer in that file."""
    if isinstance(node, dict):
        yield file, pointer, node
        for key, value in node.items():
            yield from _walk(value, file, f"{pointer}/{_escape(key)}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, file, f"{pointer}/{index}")


def _nodes(documents: list[tuple[Path, Any]]) -> Iterator[tuple[Path, str, dict[str, Any]]]:
    """Every mapping of every document, with its file and its pointer."""
    for file, document in documents:
        yield from _walk(document, file.resolve(), "")


def _reached(node: Any, base: Path, found: set[tuple[Path, str]], hops: int = 0) -> None:
    """Every (file, pointer) a `$ref` under `node` reaches, and what those reach in turn."""
    if hops > MAX_REF_HOPS:
        raise ValueError(f"more than {MAX_REF_HOPS} $ref hops from {_rel(base)}")
    if isinstance(node, dict):
        if "$ref" in node:
            target, file, pointer = _locate(node["$ref"], base)
            found.add((file, pointer))
            _reached(target, file, found, hops + 1)
        for key, value in node.items():
            if key != "$ref":
                _reached(value, base, found, hops)
    elif isinstance(node, list):
        for value in node:
            _reached(value, base, found, hops)


def _example_files(root: Path = ROOT, domain: str = "capabilities") -> list[Path]:
    """Every file under the domain's examples directory, in order; none when it is absent."""
    directory = _at(root, EXAMPLES[domain])
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


def _targets(root: Path, domain: str) -> set[str]:
    """The keys the root document's `$ref`s into the domain's path file name, by JSON pointer."""
    prefix = f"./paths/{domain}.yaml#"
    targets: set[str] = set()
    for item in load(_at(root, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith(prefix):
            targets.add(_key(ref.partition("#")[2]))
    return targets


# H01 — D2: the capabilities path file's keys equal the root's three $ref targets into it
# (openapi.yaml:97-101) and the inventory section's three paths.
def test_h01_the_path_file_holds_the_roots_references_and_the_inventorys_paths() -> None:
    targets = _targets(ROOT, "capabilities")
    keys = set(load(_base(ROOT, "capabilities")))
    inventory = {row["path"] for row in inventory_rows(ROOT, "capabilities")}
    failures: list[str] = []
    if not targets:
        failures.append("the root holds no $ref into paths/capabilities.yaml")
    if keys != targets:
        failures.append(
            f"the path file's keys are {sorted(keys)}, "
            f"the root's references into it are {sorted(targets)}"
        )
    if keys != inventory:
        failures.append(
            f"the path file's keys are {sorted(keys)}, "
            f"the inventory's paths are {sorted(inventory)}"
        )
    assert failures == []


# H02 — D2: operations() holds three, and its (operationId, METHOD, path) set equals the
# inventory's three rows, no row pinned in the file.
def test_h02_the_operations_are_the_inventory_rows() -> None:
    found = _counted(ROOT, "capabilities")
    declared = {(op.get("operationId"), method, path) for method, path, op in found}
    rows = inventory_rows(ROOT, "capabilities")
    named = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    failures: list[str] = []
    if len(rows) != COUNTS["capabilities"]:
        failures.append(f"the inventory holds {len(rows)} rows of capabilities, expected 3")
    for item in sorted(declared - named, key=str):
        failures.append(f"{item} is declared, and no inventory row names it")
    for item in sorted(named - declared, key=str):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    assert failures == []


# H03 — D3: each operation: an operationId of the shape <domain>_<verb><Object> in the capabilities
# domain; its one tag, capabilities; a summary; a permission, non-empty and a key of the oracle's
# two maps; a documented 4xx; a security requirement of its own or the root's, naming the root's
# schemes; and none of the four marks' extensions, the inventory's marks being empty (D4).
def test_h03_every_operation_declares_what_the_conventions_require() -> None:
    found = _counted(ROOT, "capabilities")
    root = load(_at(ROOT, OPENAPI))
    root_security = root.get("security")
    schemes = set(root.get("components", {}).get("securitySchemes", {}))
    permissions = oracle_names(ROOT)
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        oid = op.get("operationId")
        if not isinstance(oid, str) or not OPERATION_ID.match(oid):
            failures.append(f"{label}: operationId {oid!r} is not <domain>_<verb><Object>")
        elif not oid.startswith("capabilities_"):
            failures.append(f"{label}: operationId {oid!r} is not in the capabilities domain")
        if op.get("tags") != ["capabilities"]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected ['capabilities']")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: no summary")
        permission = op.get("x-kroker-permission")
        if not isinstance(permission, str) or not permission:
            failures.append(f"{label}: x-kroker-permission is {permission!r}")
        elif permission not in permissions:
            failures.append(f"{label}: {permission!r} is not a key of the oracle's maps")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label} documents no 4xx response")
        required = op.get("security", root_security)
        named: set[str] = set()
        if isinstance(required, list):
            named = {
                name
                for requirement in required
                if isinstance(requirement, dict)
                for name in requirement
            }
        if not named:
            failures.append(f"{label} names no security requirement")
        elif not named <= schemes:
            failures.append(f"{label} names {sorted(named - schemes)}, not a scheme of the root's")
        for mark in MARKS:
            if mark in op:
                failures.append(f"{label} carries {mark}, and the inventory gives it no mark")
    assert failures == []


# H04 — D4 (CSRF): the one unsafe method of the capabilities operations, read from the operations
# and not listed, is PUT /license; its 403 admits csrf_rejected; it takes neither If-Match nor
# Idempotency-Key (the inventory marks it none, F-T47-4).
def test_h04_the_one_unsafe_row_refuses_csrf_and_takes_no_key() -> None:
    found = _counted(ROOT, "capabilities")
    unsafe = [(method, path, op) for method, path, op in found if method in UNSAFE]
    failures: list[str] = []
    if len(unsafe) != 1:
        named = [f"{method} {path}" for method, path, _ in unsafe]
        failures.append(f"the unsafe operations are {named}, expected one")
    base = _base(ROOT, "capabilities")
    for method, path, op in unsafe:
        label = f"{method} {path}"
        if (method, path) != ("PUT", "/license"):
            failures.append(f"{label} is the unsafe row, expected PUT /license")
        if not _admits(op, "403", "csrf_rejected", ROOT, "capabilities"):
            failures.append(f"{label} is unsafe, and its 403 admits no csrf_rejected")
        if _header(op, "If-Match", base) is not None:
            failures.append(f"{label} takes If-Match, and the inventory marks it no E")
        if _header(op, "Idempotency-Key", base) is not None:
            failures.append(f"{label} takes Idempotency-Key, and the inventory marks it no I")
    assert failures == []


# H05 — D4 (401): every operation of the three, none public, documents a 401.
def test_h05_every_operation_documents_a_401_and_none_is_public() -> None:
    found = _counted(ROOT, "capabilities")
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        if response(op, "401", ROOT, "capabilities") is None:
            failures.append(f"{label} is authenticated and documents no 401")
        if op.get("x-kroker-public") is True or op.get("security") == []:
            failures.append(f"{label} is public, and the inventory names no public row")
    assert failures == []


# H06 — D5: each operation's x-kroker-permission equals its inventory row's, and is a key of the
# oracle's `permissions:` or of its `pseudo_permissions:` (self, the second map).
def test_h06_each_permission_is_its_inventory_rows_and_an_oracle_key() -> None:
    found = _counted(ROOT, "capabilities")
    rows = {(row["method"], row["path"]): row for row in inventory_rows(ROOT, "capabilities")}
    oracle = oracle_names(ROOT)
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        row = rows.get((method, path))
        if row is None:
            failures.append(f"{label} has no inventory row")
            continue
        permission = op.get("x-kroker-permission")
        if permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, "
                f"the inventory names {row['permission']!r}"
            )
        if permission not in oracle:
            failures.append(f"{label}: {permission!r} is a key of neither oracle map")
    assert failures == []


# H07 — D8: the capabilities document: edition an open enum holding community and enterprise;
# features a map to booleans; limits a map holding seats and projects, integer or null; licence
# nullable.
def test_h07_the_capabilities_document_holds_edition_features_limits_and_licence() -> None:
    found = _counted(ROOT, "capabilities")
    op = _find(found, "GET", "/capabilities")
    assert op is not None, "premise: the capabilities path file holds no GET /capabilities"
    located = _schema_at(op, "200", ROOT, "capabilities")
    assert located is not None, "premise: GET /capabilities documents no 200 body schema"
    props = _props(*located)
    failures: list[str] = []
    edition = _prop(props, "edition")
    enum = edition.get("enum")
    values = {str(item) for item in enum} if isinstance(enum, list) else set()
    if edition.get("x-open-enum") is not True:
        failures.append("edition is not an open enum (x-open-enum true)")
    if not {"community", "enterprise"} <= values:
        failures.append(f"edition's enum is {sorted(values)}, expected community and enterprise")
    features = _prop(props, "features")
    extra = features.get("additionalProperties")
    if not (isinstance(extra, dict) and extra.get("type") == "boolean"):
        failures.append("features is not a map to booleans (additionalProperties boolean)")
    limits = _prop(props, "limits")
    if limits.get("type") != "object":
        failures.append("limits is not a map (type object)")
    raw_limit_props = limits.get("properties")
    limit_props: dict[str, Any] = raw_limit_props if isinstance(raw_limit_props, dict) else {}
    for name in ("seats", "projects"):
        if name not in limit_props:
            failures.append(f"limits holds no {name}")
        elif not _int_or_null(_prop(limit_props, name)):
            failures.append(f"limits.{name} is not an integer or null")
    if not _nullable(_prop(props, "licence")):
        failures.append("licence is not nullable")
    assert failures == []


# H08 — D9: the licence upload: a body of application/octet-stream alone; a 200 whose schema holds
# seats, projects, expires_at and grace_until; a 403; a 422.
def test_h08_the_licence_upload_takes_the_file_and_documents_its_refusals() -> None:
    found = _counted(ROOT, "capabilities")
    puts = [op for method, _, op in found if method == "PUT"]
    assert len(puts) == 1, f"premise: {len(puts)} PUT operations, expected 1"
    put = puts[0]
    base = _base(ROOT, "capabilities")
    failures: list[str] = []
    body = deref(put.get("requestBody"), base)
    content = body.get("content") if isinstance(body, dict) else None
    if not isinstance(content, dict) or set(content) != {"application/octet-stream"}:
        failures.append(
            f"the upload's body is {sorted(content or {})}, expected only the octet stream"
        )
    located = _schema_at(put, "200", ROOT, "capabilities")
    if located is None:
        failures.append("PUT /license documents no 200 body schema")
    else:
        props = _props(*located)
        for name in ("seats", "projects", "expires_at", "grace_until"):
            if name not in props:
                failures.append(f"the 200 schema holds no {name}")
    if response(put, "403", ROOT, "capabilities") is None:
        failures.append("PUT /license documents no 403")
    if response(put, "422", ROOT, "capabilities") is None:
        failures.append("PUT /license documents no 422")
    assert failures == []


# H09 — D10: the plane health: control_plane and data_plane and no other plane; each card's status
# an open enum, its version free text of class D, its last_heartbeat_at a nullable date-time, and
# not required on the control plane's card, which answers and holds null.
def test_h09_the_plane_health_holds_two_cards_with_their_status_version_and_heartbeat() -> None:
    found = _counted(ROOT, "capabilities")
    op = _find(found, "GET", "/health/planes")
    assert op is not None, "premise: the capabilities path file holds no GET /health/planes"
    located = _schema_at(op, "200", ROOT, "capabilities")
    assert located is not None, "premise: GET /health/planes documents no 200 body schema"
    props = _props(*located)
    failures: list[str] = []
    if set(props) != {"control_plane", "data_plane"}:
        failures.append(f"the health holds {sorted(props)}, expected control_plane and data_plane")
    for name in ("control_plane", "data_plane"):
        node = props.get(name)
        if not isinstance(node, dict):
            failures.append(f"the health holds no {name} card")
            continue
        card = _merged(node, located[1])
        fields = card["properties"]
        status = _prop(fields, "status")
        if status.get("x-open-enum") is not True or not isinstance(status.get("enum"), list):
            failures.append(f"{name}.status is not an open enum (x-open-enum true, an enum)")
        version = _prop(fields, "version")
        if not free_text(version) or version.get(MARKER) != "D":
            failures.append(f"{name}.version is not free text of class D")
        heartbeat = _prop(fields, "last_heartbeat_at")
        if not _nullable(heartbeat):
            failures.append(f"{name}.last_heartbeat_at is not nullable")
        if heartbeat.get("format") != "date-time":
            failures.append(f"{name}.last_heartbeat_at is not a date-time")
        if name == "control_plane" and "last_heartbeat_at" in card["required"]:
            failures.append(
                "control_plane.last_heartbeat_at is required; the control plane's is null"
            )
    assert failures == []
