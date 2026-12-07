"""The connections domain's plane (T060, FR-CON-001 to FR-CON-013): the fifteen operations.

This file holds the reader (D9) and the rows H01 to H09 of `.workspace/tmp/2026-12-06-p7-T060-
contract.md`, Part D. The reader names the eight path items of `api/control-plane/paths/
connections.yaml` (D2) and the fifteen operationIds of the inventory's section
`paths/connections.yaml` of `.specify/specs/027-p7-console/contracts/control-plane.md` (rows :198
to :212). H01 reads the eight items whole; H02 to H09 read the fifteen operations. H10 to H17, on
the documents, are in
`test_connections_documents.py`, which takes this file's reader by name. A row that reads a document
the tree does not hold fails by an assertion naming it, never by an exception. The reader loads YAML
with `yaml.safe_load`, follows local `$ref`s, and runs no Node and no bundler.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "connections.yaml"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas" / "connections"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "connections"
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
MARKER = "x-kroker-content-class"
DOMAIN = "connections"
HEADING = "## `paths/connections.yaml`"
ROW = "| connections_"
ITEMS = 8
OPERATIONS = 15
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")

# The eight path items of D2, the keys of the path file and the root's eight $refs into it.
EIGHT = (
    "/connections",
    "/connections/{connection_id}",
    "/projects/{project_id}/bindings",
    "/projects/{project_id}/agent-access",
    "/models",
    "/models/providers",
    "/models/routing",
    "/budgets",
)
# The fifteen operationIds of the inventory's rows, D3's list, verbatim.
FIFTEEN_IDS = (
    "connections_listConnections",
    "connections_createConnection",
    "connections_getConnection",
    "connections_updateConnection",
    "connections_deleteConnection",
    "connections_getBindings",
    "connections_updateBindings",
    "connections_getAgentAccess",
    "connections_updateAgentAccess",
    "connections_listModels",
    "connections_addModelProvider",
    "connections_getRouting",
    "connections_updateRouting",
    "connections_getBudgets",
    "connections_updateBudgets",
)
# D4: P on the eight writes; E on the five guarded writes; I on the create and the provider add;
# S on the create alone; none on the seven reads.
PERSON = frozenset(
    {
        "connections_createConnection",
        "connections_updateConnection",
        "connections_deleteConnection",
        "connections_updateBindings",
        "connections_updateAgentAccess",
        "connections_addModelProvider",
        "connections_updateRouting",
        "connections_updateBudgets",
    }
)
IF_MATCH = frozenset(
    {
        "connections_updateConnection",
        "connections_updateBindings",
        "connections_updateAgentAccess",
        "connections_updateRouting",
        "connections_updateBudgets",
    }
)
IDEMPOTENT = frozenset({"connections_createConnection", "connections_addModelProvider"})
STARTS = frozenset({"connections_createConnection"})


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
    """The key a one-segment JSON pointer names: `/~1connections` is `/connections`."""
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
    """`node` with its local `$ref` followed (D9): the target, its siblings merged over it.

    At most MAX_REF_HOPS hops. A `$ref` that names no file, or no pointer in it, stops the reader
    with a ValueError naming it; the rows catch it and fail by an assertion.
    """
    return _deref(node, base, 0)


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


def _responses(operation: dict[str, Any]) -> dict[str, Any]:
    """The operation's responses keyed by status as text (a YAML 200 key is an int)."""
    responses = operation.get("responses", {})
    if not isinstance(responses, dict):
        return {}
    return {str(status): spelled for status, spelled in responses.items()}


def operations(
    root: Path = ROOT, domain: str = DOMAIN, items: tuple[str, ...] = EIGHT
) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over the path items `items`, in their order. An item that is
    absent or empty holds none. An operation whose operationId is not of `domain` is not walked
    (its row then fails the premise)."""
    path_file = load(_at(root, PATHS))
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path in items:
        item = path_file.get(path)
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method not in METHODS or not isinstance(operation, dict):
                continue
            if str(operation.get("operationId", "")).startswith(f"{domain}_"):
                found.append((method.upper(), path, operation))
    return found


def _declared(document: dict[str, Any], items: tuple[str, ...]) -> set[tuple[str, str, str]]:
    """The (operationId, METHOD, path) of every operation of the domain held by `items`."""
    found: set[tuple[str, str, str]] = set()
    for path in items:
        item = document.get(path)
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method not in METHODS or not isinstance(operation, dict):
                continue
            oid = str(operation.get("operationId", ""))
            if oid.startswith(f"{DOMAIN}_"):
                found.add((oid, method.upper(), path))
    return found


def _fifteen(failures: list[str]) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations of the eight items, asserted to be fifteen: a count other than fifteen is a
    failure in the row's list (D9), never an exception."""
    found = operations()
    if len(found) != OPERATIONS:
        failures.append(
            f"premise: the eight {DOMAIN} path items hold {len(found)} operations, "
            f"expected {OPERATIONS}"
        )
    return found


def _root_targets() -> set[str]:
    """The path keys the root's `$ref`s name in paths/connections.yaml, decoded by ~1."""
    targets: set[str] = set()
    for item in load(_at(ROOT, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith("./paths/connections.yaml#"):
            targets.add(_key(ref.partition("#")[2]))
    return targets


def _scheme_names(requirements: object) -> set[str]:
    """The security scheme names a `security` list names."""
    if not isinstance(requirements, list):
        return set()
    return {
        name
        for requirement in requirements
        if isinstance(requirement, dict)
        for name in requirement
    }


def response(operation: dict[str, Any], status: str, root: Path = ROOT) -> Any:
    """The dereferenced response of `operation` at `status`; None when it documents none."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else deref(spelled, _at(root, PATHS))


def inventory_rows(root: Path = ROOT, ids: tuple[str, ...] = FIFTEEN_IDS) -> list[dict[str, Any]]:
    """The rows of `ids` in section `paths/connections.yaml` of the inventory: FIFTEEN_IDS by
    default. Each row: operation_id, method, path (the text after the method, cut at its
    parenthetical, its arrow and its query), permission (cut at its parenthetical), marks (split on
    `, `), serves and cr."""
    path = _at(root, INVENTORY)
    lines = path.read_text(encoding="utf-8").splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith(HEADING)]
    if not starts:
        raise ValueError(f"{_rel(path)} has no section {HEADING}")
    rows: list[dict[str, Any]] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## "):
            break
        if not line.startswith(ROW):
            continue
        # An escaped pipe (`\|`) inside a cell is a pipe of the cell, not a cell break.
        escaped = line.strip().strip("|").replace("\\|", "\0")
        cells = [cell.strip().replace("\0", "|") for cell in escaped.split("|")]
        if cells[0] not in ids:
            continue
        if len(cells) != 6:
            raise ValueError(f"{_rel(path)}: a row of {DOMAIN} has {len(cells)} cells: {line!r}")
        method, _, route = cells[1].partition(" ")
        rows.append(
            {
                "operation_id": cells[0],
                "method": method,
                "path": route.split(" → ")[0].split(" (")[0].split("?")[0].strip(),
                "permission": cells[2].split(" (")[0],
                "marks": [mark for mark in cells[3].split(", ") if mark],
                "serves": cells[4],
                "cr": cells[5],
            }
        )
    return rows


def free_text(schema: Any) -> bool:
    """A string schema with none of enum, const, format and pattern: free text (kroker.js:273)."""
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    is_string = kind == "string" or (isinstance(kind, list) and "string" in kind)
    keywords = ("enum", "const", "format", "pattern")
    return is_string and all(schema.get(key) is None for key in keywords)


def _index(found: list[tuple[str, str, dict[str, Any]]]) -> dict[tuple[str, str], dict[str, Any]]:
    """The operations by (METHOD, path)."""
    return {(method, path): operation for method, path, operation in found}


def _oid(operation: dict[str, Any]) -> str:
    """The operationId of an operation, as text."""
    return str(operation.get("operationId"))


def _permissions(root: Path = ROOT) -> set[str]:
    """The permission names of the oracle: the keys of `permissions:` in api/permissions.yaml."""
    return set(load(_at(root, PERMISSIONS)).get("permissions", {}))


def _media(response_node: Any) -> tuple[str, Any] | None:
    """The media type a body is read from: application/json, else the first +json type."""
    content = response_node.get("content") if isinstance(response_node, dict) else None
    if not isinstance(content, dict) or not content:
        return None
    keys = [str(key) for key in content]
    name = next((key for key in keys if key == "application/json"), None)
    name = name or next((key for key in keys if "+json" in key), keys[0])
    return name, content[name]


def _schema(response_node: Any) -> Any:
    """The body schema of a response or of a request body, or None when it has none."""
    chosen = _media(response_node)
    if chosen is None or not isinstance(chosen[1], dict):
        return None
    return chosen[1].get("schema")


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


def _admits(response_node: Any, code: str) -> bool:
    """Whether the body of a dereferenced response admits `code` as its `code` property."""
    return code in _code_values(_inline(_schema(response_node), PATHS))


def _header(operation: dict[str, Any], name: str) -> dict[str, Any] | None:
    """The header parameter `name` of the operation, its refs followed; None when absent."""
    for parameter in operation.get("parameters", []):
        resolved = deref(parameter, PATHS)
        if (
            isinstance(resolved, dict)
            and resolved.get("in") == "header"
            and resolved.get("name") == name
        ):
            return resolved
    return None


def _walk(node: Any, file: Path, pointer: str) -> list[tuple[Path, str, dict[str, Any]]]:
    """Every mapping under `node`, with its file and its pointer in that file."""
    found: list[tuple[Path, str, dict[str, Any]]] = []
    if isinstance(node, dict):
        found.append((file, pointer, node))
        for key, value in node.items():
            found.extend(_walk(value, file, f"{pointer}/{_escape(key)}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(_walk(value, file, f"{pointer}/{index}"))
    return found


def _nodes(documents: list[tuple[Path, Any]]) -> list[tuple[Path, str, dict[str, Any]]]:
    """Every mapping of every document, with its file and its pointer."""
    found: list[tuple[Path, str, dict[str, Any]]] = []
    for file, document in documents:
        found.extend(_walk(document, file.resolve(), ""))
    return found


def _example_files(root: Path = ROOT) -> list[Path]:
    """Every file under the connections examples directory, in order; none when it is absent."""
    directory = _at(root, EXAMPLES)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


# H01 — D2, D8, M3, M4: the eight items of the path file are FULL - each holds exactly its row's
# operations, none EMPTY; the fifteen (operationId, METHOD, path) EQUAL the inventory's fifteen
# rows, each on its row's path; the root's eight $refs into the file EQUAL its keys, and the file is
# NEW - no other task's item in it. Premise: the eight items.
def test_h01_the_eight_items_are_full_and_the_fifteen_equal_the_inventory() -> None:
    failures: list[str] = []
    targets = _root_targets()
    path_file = load(_at(ROOT, PATHS))
    rows = inventory_rows()
    if not targets:
        failures.append("the root holds no $ref into paths/connections.yaml")
    if len(targets) != ITEMS:
        failures.append(
            f"the root holds {len(targets)} $refs into paths/connections.yaml, not {ITEMS}"
        )
    if targets != set(EIGHT):
        failures.append(
            f"the root's $refs name {sorted(targets)}, the eight of D2 are {list(EIGHT)}"
        )
    if set(path_file) != set(EIGHT):
        failures.append(
            f"the path file's keys are {sorted(str(key) for key in path_file)}, "
            f"the eight of D2 are {list(EIGHT)}"
        )
    for path in EIGHT:
        item = path_file.get(path)
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method not in METHODS or not isinstance(operation, dict):
                continue
            oid = str(operation.get("operationId", ""))
            if not oid.startswith(f"{DOMAIN}_"):
                failures.append(f"{path} {method} holds {oid!r}, not a {DOMAIN} operation")
    if len(rows) != OPERATIONS:
        failures.append(
            f"the inventory holds {len(rows)} rows of the domain, expected {OPERATIONS}"
        )
    declared = _declared(path_file, EIGHT)
    for path in EIGHT:
        if not any(at == path for _, _, at in declared):
            failures.append(f"{path} is EMPTY: the path file holds no operation at it")
    named = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    for item in sorted(declared - named):
        failures.append(f"{item} is declared, and no inventory row names it")
    for item in sorted(named - declared):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    assert failures == []


# H02 — D3: each of the fifteen: the operationId's shape, <domain>_<verb><Object>, in the
# connections domain, and the inventory's fifteen, none other; its one tag, connections; a summary;
# a security of the root's two schemes; x-kroker-permission EQUAL to its inventory row's and a key
# of permissions; a documented 4xx. Premise: the fifteen operations.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    failures: list[str] = []
    found = _fifteen(failures)
    root_doc = load(_at(ROOT, OPENAPI))
    root_names = _scheme_names(root_doc.get("security"))
    rows = {row["operation_id"]: row for row in inventory_rows()}
    permissions = _permissions()
    seen: set[str] = set()
    for method, path, op in found:
        label = f"{method} {path}"
        oid = op.get("operationId")
        seen.add(str(oid))
        if not isinstance(oid, str) or not OPERATION_ID.match(oid):
            failures.append(f"{label}: operationId {oid!r} is not <domain>_<verb><Object>")
        elif not oid.startswith(f"{DOMAIN}_"):
            failures.append(f"{label}: operationId {oid!r} is not in the {DOMAIN} domain")
        if op.get("tags") != [DOMAIN]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected [{DOMAIN!r}]")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: no summary")
        named = _scheme_names(op.get("security", root_doc.get("security")))
        if named != root_names:
            failures.append(
                f"{label} names {sorted(named)}, the root's schemes are {sorted(root_names)}"
            )
        row = rows.get(str(oid))
        permission = op.get("x-kroker-permission")
        if row is None:
            failures.append(f"{label}: {oid!r} is not one of the inventory's fifteen")
        elif permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, the inventory names "
                f"{row['permission']!r}"
            )
        if permission not in permissions:
            failures.append(f"{label}: {permission!r} is not a key of permissions:")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label} documents no 4xx response")
    for oid in FIFTEEN_IDS:
        if oid not in seen:
            failures.append(f"{oid} is an inventory row, and no operation declares it")
    assert failures == []


# H03 — D4: the marks, each read from the operation against its row. P: x-kroker-principal person
# on the eight writes alone, on no read. I: Idempotency-Key REQUIRED on the create and the provider
# add, on no other. E: If-Match REQUIRED on the update and the four puts alone, x-kroker-editable
# true there and on no other. S: x-kroker-starts-work on the create alone. No operation carries
# x-kroker-parity: the fifteen are new operations. Premise: the fifteen operations.
def test_h03_the_marks_are_the_inventory_rows_and_no_parity() -> None:
    failures: list[str] = []
    try:
        found = _fifteen(failures)
        index = _index(found)
        expected = {"P": PERSON, "I": IDEMPOTENT, "E": IF_MATCH, "S": STARTS}
        for row in inventory_rows():
            label = row["operation_id"]
            op = index.get((row["method"], row["path"]))
            if op is None:
                failures.append(f"{label}: no operation at {row['method']} {row['path']}")
                continue
            marks = row["marks"]
            for mark, members in expected.items():
                if (mark in marks) != (label in members):
                    failures.append(
                        f"{label}: the inventory's marks {marks} disagree with D4's {mark} set"
                    )
            principal = op.get("x-kroker-principal")
            if ("P" in marks) != (principal is not None):
                failures.append(
                    f"{label}: x-kroker-principal is {principal!r}, its mark P is absent"
                )
            elif principal is not None and principal != "person":
                failures.append(f"{label}: x-kroker-principal is {principal!r}, not person")
            idem = _header(op, "Idempotency-Key")
            if ("I" in marks) != (idem is not None):
                failures.append(f"{label}: Idempotency-Key is present={idem is not None}, mark I")
            elif idem is not None and idem.get("required") is not True:
                failures.append(f"{label}: Idempotency-Key is not a required parameter")
            match = _header(op, "If-Match")
            if ("E" in marks) != (match is not None):
                failures.append(f"{label}: If-Match is present={match is not None}, mark E")
            elif match is not None and match.get("required") is not True:
                failures.append(f"{label}: If-Match is not a required parameter")
            if label in IF_MATCH and op.get("x-kroker-editable") is not True:
                failures.append(f"{label} lacks x-kroker-editable: true, the E mark's own form")
            elif label not in IF_MATCH and "x-kroker-editable" in op:
                failures.append(
                    f"{label} carries x-kroker-editable, and only the five E rows are editable"
                )
            if ("S" in marks) != ("x-kroker-starts-work" in op):
                failures.append(
                    f"{label}: x-kroker-starts-work is present={'x-kroker-starts-work' in op}, "
                    f"mark S is {'S' in marks}"
                )
            if "x-kroker-parity" in op:
                failures.append(f"{label} carries x-kroker-parity, and the fifteen are new")
            if "par" in marks:
                failures.append(f"{label}: the inventory names the mark par, none of the fifteen")
    except ValueError as exc:
        failures.append(f"a $ref of the connections operations names no file: {exc}")
    assert failures == []


# H04 — D4 (I): the idempotent rows, the create and the provider add, take the Idempotency-Key as
# a required header and document a 409 whose body admits idempotency_mismatch. Premise: the rows
# with the mark I.
def test_h04_the_idempotent_rows_take_the_key_and_document_a_conflict() -> None:
    failures: list[str] = []
    try:
        index = _index(_fifteen(failures))
        rows = [row for row in inventory_rows() if "I" in row["marks"]]
        if not rows:
            failures.append("premise: the inventory names no row with the mark I")
        for row in rows:
            label = row["operation_id"]
            op = index.get((row["method"], row["path"]))
            if op is None:
                failures.append(f"{label}: no operation at {row['method']} {row['path']}")
                continue
            header = _header(op, "Idempotency-Key")
            if header is None or header.get("required") is not True:
                failures.append(f"{label}: the header Idempotency-Key is not a required parameter")
            if not _admits(response(op, "409"), "idempotency_mismatch"):
                failures.append(f"{label}: no 409 admits the code idempotency_mismatch")
    except ValueError as exc:
        failures.append(f"a $ref of the connections operations names no file: {exc}")
    assert failures == []


# H05 — D4 (E): the editable rows, the update and the four puts, take If-Match as a required
# header, document a 412 whose body admits stale_if_match, and carry x-kroker-editable: true.
# Premise: the five operations of D4's E set.
def test_h05_the_editable_rows_take_if_match_and_document_a_stale_write() -> None:
    failures: list[str] = []
    try:
        by_id = {_oid(op): op for _, _, op in _fifteen(failures)}
        for label in sorted(IF_MATCH):
            op = by_id.get(label)
            if op is None:
                failures.append(f"{label}: no operation")
                continue
            header = _header(op, "If-Match")
            if header is None or header.get("required") is not True:
                failures.append(f"{label}: the header If-Match is not a required parameter")
            if not _admits(response(op, "412"), "stale_if_match"):
                failures.append(f"{label}: no 412 admits the code stale_if_match")
            if op.get("x-kroker-editable") is not True:
                failures.append(f"{label}: x-kroker-editable is not true")
    except ValueError as exc:
        failures.append(f"a $ref of the connections operations names no file: {exc}")
    assert failures == []


# H06 — D4 (P): the eight writes carry x-kroker-principal: person and a 403 whose body admits the
# code not_a_person. Premise: the inventory's rows with the mark P.
def test_h06_the_person_only_writes_admit_no_other_principal() -> None:
    failures: list[str] = []
    try:
        index = _index(_fifteen(failures))
        rows = [row for row in inventory_rows() if "P" in row["marks"]]
        if not rows:
            failures.append("premise: the inventory names no row with the mark P")
        for row in rows:
            label = row["operation_id"]
            op = index.get((row["method"], row["path"]))
            if op is None:
                failures.append(f"{label}: no operation at {row['method']} {row['path']}")
                continue
            if op.get("x-kroker-principal") != "person":
                failures.append(f"{label}: x-kroker-principal is {op.get('x-kroker-principal')!r}")
            if not _admits(response(op, "403"), "not_a_person"):
                failures.append(f"{label}: no 403 admits the code not_a_person")
    except ValueError as exc:
        failures.append(f"a $ref of the connections operations names no file: {exc}")
    assert failures == []


# H07 — D4 (CSRF): every unsafe operation, the eight writes, admits csrf_rejected on its 403 - all
# eight under the one PersonOnly schema. Premise: the eight unsafe operations to walk.
def test_h07_every_unsafe_operation_admits_csrf_rejected() -> None:
    failures: list[str] = []
    try:
        guarded = [(f"{m} {p}", op) for m, p, op in _fifteen(failures) if m in UNSAFE]
        if len(guarded) != 8:
            failures.append(
                f"premise: the fifteen hold {len(guarded)} unsafe operations, not eight"
            )
        for label, op in guarded:
            if not _admits(response(op, "403"), "csrf_rejected"):
                failures.append(f"{label} is unsafe, its 403 admits no csrf_rejected")
    except ValueError as exc:
        failures.append(f"a $ref of the connections operations names no file: {exc}")
    assert failures == []


# H08 — D3, D6: every one of the fifteen documents a 401; none carries security: [] or
# x-kroker-public. Premise: the fifteen operations.
def test_h08_every_operation_documents_a_401_and_none_is_public() -> None:
    failures: list[str] = []
    try:
        for method, path, op in _fifteen(failures):
            label = f"{method} {path}"
            if response(op, "401") is None:
                failures.append(f"{label} is authenticated and documents no 401")
            if op.get("security") == []:
                failures.append(f"{label} carries security: [], and no row is public")
            if "x-kroker-public" in op:
                failures.append(f"{label} carries x-kroker-public, and no row is public")
    except ValueError as exc:
        failures.append(f"a $ref of the connections operations names no file: {exc}")
    assert failures == []


# H09 — D5, M6: each permission is its inventory rows', an oracle key, and declared by the
# operations in the same number; the counts READ from the inventory's rows, never typed.
# connection.manage, connection.bind, access.edit and budget.edit are among the oracle's ten
# undeclared today, declared by THIS task. Premise: the fifteen operations.
def test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key() -> None:
    failures: list[str] = []
    found = _fifteen(failures)
    rows = inventory_rows()
    named = Counter(row["permission"] for row in rows)
    declared = Counter(str(op.get("x-kroker-permission")) for _, _, op in found)
    permissions = _permissions()
    for permission in sorted(set(named) | set(declared)):
        if named[permission] != declared[permission]:
            failures.append(
                f"{permission} is named by {named[permission]} inventory rows, and declared by "
                f"{declared[permission]} operations"
            )
        if permission not in permissions:
            failures.append(f"{permission} is not a key of permissions:")
    for permission in (
        "connection.manage",
        "connection.bind",
        "access.edit",
        "budget.edit",
    ):
        if permission not in declared:
            failures.append(
                f"no operation declares {permission}, the oracle's undeclared permission"
            )
    assert failures == []
