"""The data plane's new surface (T063, FR-RD-001/002, FR-BRN-020, FR-RUN-010, FR-SWM-034/035): the
thirteen operations on their twelve path items, five tags, under `api/data-plane/openapi.yaml`.

This file holds the reader (D9) and the rows H01 to H06 of `.workspace/tmp/2026-12-08-p7-T063-
contract.md`, Part D. The reader follows the root's twelve `$ref` rows into the five path files
(`api/data-plane/paths/<tag>.yaml`, D1 (a)), and reads the thirteen rows of the inventory
`.specify/specs/027-p7-console/contracts/data-plane-ingest-gateway.md` (D2: never listed by hand),
the board app's route decorators (D2, M27) and the oracle's keys. H07 to H13, on the documents, are
in `test_data_plane_documents.py`, which takes this file's reader by name. A row that reads a file
the tree does not hold fails by an assertion naming it, never by an exception. The reader loads
YAML with `yaml.safe_load`, follows local `$ref`s, and runs no Node and no bundler.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
# The five tags of the surface (D3, D9); the root's ten tags stand as the skeleton wrote them (M4).
TAGS = ("artifacts", "memory", "board", "sessions", "swarm")
DATA = ROOT / "api" / "data-plane"
OPENAPI = DATA / "openapi.yaml"
PATHS_DIR = DATA / "paths"
# D1 (a), F-T63-2: one path file per tag, the root holding the twelve `$ref`s into them.
PATHS: dict[str, Path] = {tag: PATHS_DIR / f"{tag}.yaml" for tag in TAGS}
SCHEMAS = DATA / "components" / "schemas"
EXAMPLES = ROOT / "api" / "examples" / "data-plane"
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
CONTROL_PATHS = ROOT / "api" / "control-plane" / "paths"
INVENTORY = (
    ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "data-plane-ingest-gateway.md"
)
PERMISSIONS = ROOT / "api" / "permissions.yaml"
BOARD_APP = ROOT / "src" / "sdlc" / "board" / "api.py"
HEADING = "## Data-plane gateway ("
ROW_PREFIX = re.compile(r"^\| (?:artifacts|memory|board|sessions|swarm)_")
ITEMS = 12
OPERATIONS = 13
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
ROUTE_METHODS = ("GET", "POST", "PATCH", "PUT", "DELETE")
MARKS = ("P", "I", "E", "S")
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")
# D2: the `{...}` of a route, whatever its name, is one placeholder.
PLACEHOLDER = re.compile(r"\{[^}]*\}")
DECORATOR = re.compile(r'@app\.(get|post|patch|put|delete)\(\s*"([^"]+)"', re.S)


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
    """The key a one-segment JSON pointer names: `~1artifacts` is `/artifacts`."""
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


def _find(ref: str, base: Path) -> tuple[Any, Path | None, str]:
    """The node a `$ref` names, its file and an empty text; or None, None and the text naming why
    the reader cannot follow it. Nothing is raised: a row reports the absence by its assertion."""
    name, _, pointer = ref.partition("#")
    file = base if not name else (base.parent / name).resolve()
    if not file.is_file():
        return None, None, f"$ref {ref!r} names no file: {_rel(file)}"
    node: Any = load(file)
    for part in [item for item in pointer.split("/") if item]:
        child = _child(node, _key(part))
        if child is None:
            return None, file, f"$ref {ref!r}: no {_key(part)!r} at {pointer!r}"
        node = child[1]
    return node, file, ""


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
    """`node` with its `$ref` followed (D9): the target, its siblings merged over it.

    At most MAX_REF_HOPS hops. A `$ref` that names no file, or no pointer in it, stops the reader
    with a ValueError naming it; the rows catch it and fail by an assertion.
    """
    return _deref(node, base, 0)


def _responses(operation: dict[str, Any]) -> dict[str, Any]:
    """The operation's responses keyed by status as text (a YAML 200 key is an int)."""
    responses = operation.get("responses", {})
    if not isinstance(responses, dict):
        return {}
    return {str(status): spelled for status, spelled in responses.items()}


def _root_refs(root: Path = ROOT) -> list[tuple[str, str]]:
    """(path, `$ref`) for every path item of the root that is a `$ref` into one of the five path
    files, in the root's order; another task's path item is never walked."""
    paths = load(_at(root, OPENAPI)).get("paths")
    if not isinstance(paths, dict):
        return []
    base = _at(root, OPENAPI).parent
    owners = {path.resolve() for path in PATHS.values()}
    refs: list[tuple[str, str]] = []
    for path, item in paths.items():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and (base / ref.partition("#")[0]).resolve() in owners:
            refs.append((str(path), ref))
    return refs


def operations(
    root: Path = ROOT, tag: str | None = None
) -> list[tuple[str, str, dict[str, Any], Path]]:
    """(METHOD, path, operation, file) over the root's `$ref`s into the five path files, in the
    root's order. An operation whose operationId is not of one of TAGS (or of `tag`, when given) is
    not walked: another task's rows are never among the thirteen (D9). An unresolvable `$ref`
    contributes nothing; its row fails the premise."""
    found: list[tuple[str, str, dict[str, Any], Path]] = []
    base = _at(root, OPENAPI)
    for path, ref in _root_refs(root):
        node, file, _ = _find(ref, base)
        if not isinstance(node, dict) or file is None:
            continue
        for method, operation in node.items():
            if method not in METHODS or not isinstance(operation, dict):
                continue
            domain = str(operation.get("operationId", "")).partition("_")[0]
            if domain in TAGS and (tag is None or domain == tag):
                found.append((method.upper(), path, operation, file))
    return found


def _thirteen(failures: list[str]) -> list[tuple[str, str, dict[str, Any], Path]]:
    """The operations of the five tags, asserted to be thirteen: a count other than thirteen is a
    failure in the row's list (D9), never an exception."""
    found = operations()
    if len(found) != OPERATIONS:
        failures.append(
            f"premise: the root's path items hold {len(found)} operations of the five tags, "
            f"expected {OPERATIONS}"
        )
    return found


def _marks(cell: str) -> set[str]:
    """The marks of an inventory cell: P, I, E, S as letters; `par` where a parity segment is."""
    found: set[str] = set()
    for segment in cell.split(";"):
        text = segment.strip()
        if text.startswith("par"):
            found.add("par")
        elif text:
            found |= {token.strip() for token in text.split(",") if token.strip() in MARKS}
    return found


def _parity(cell: str) -> list[str]:
    """The route parts a cell's parity segment names, each in its backticks, in the cell's order."""
    values: list[str] = []
    for segment in cell.split(";"):
        text = segment.strip()
        if text.startswith("par"):
            values += re.findall(r"`([^`]+)`", text)
    return values


def inventory_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    """The rows of the five tags in section `Data-plane gateway (` of the inventory: operation_id,
    tag, method, path (cut at its query and its parenthetical), query (the names after `?`),
    permission, marks, parity (the route parts), serves and cr. Another task's rows are not walked.
    """
    lines = _at(root, INVENTORY).read_text(encoding="utf-8").splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith(HEADING)]
    if not starts:
        return []
    rows: list[dict[str, Any]] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## "):
            break
        if not ROW_PREFIX.match(line):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        cells += [""] * (6 - len(cells))
        method, _, route = cells[1].partition(" ")
        route_path, _, query = route.partition("?")
        rows.append(
            {
                "operation_id": cells[0],
                "tag": cells[0].partition("_")[0],
                "method": method,
                "path": route_path.split(" (")[0].strip(),
                "query": [name for name in query.split(" (")[0].split("&") if name],
                "permission": cells[2],
                "marks": _marks(cells[3]),
                "parity": _parity(cells[3]),
                "serves": cells[4],
                "cr": cells[5],
            }
        )
    return rows


def _route(text: str) -> tuple[str, str]:
    """(METHOD, path) of a route text: a leading method word, else GET; the ellipsis dropped (the
    cells abbreviate the path's prefix by it); every `{...}` a placeholder."""
    words = text.strip().split(" ", 1)
    if len(words) == 2 and words[0] in ROUTE_METHODS:
        method, rest = words[0], words[1]
    else:
        method, rest = "GET", text.strip()
    return method, PLACEHOLDER.sub("{}", rest.replace("…", "").strip())


def _same(value: tuple[str, str], part: tuple[str, str]) -> bool:
    """Whether a parity value and a route part name one route: the same method, and one path ends
    in the other (a cell names the tail of its route, the value the whole of it)."""
    return (
        value[0] == part[0]
        and bool(part[1])
        and (value[1].endswith(part[1]) or part[1].endswith(value[1]))
    )


def _board_routes(root: Path = ROOT) -> list[tuple[str, str]]:
    """(METHOD, path) of the board app's route decorators, the placeholders normalised (M27); empty
    when the app's file is not in the tree."""
    path = _at(root, BOARD_APP)
    if not path.is_file():
        return []
    return [
        (method.upper(), PLACEHOLDER.sub("{}", route))
        for method, route in DECORATOR.findall(path.read_text(encoding="utf-8"))
    ]


def free_text(schema: Any) -> bool:
    """A string schema with none of enum, const, format and pattern: free text (kroker.js:273)."""
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    is_string = kind == "string" or (isinstance(kind, list) and "string" in kind)
    keywords = ("enum", "const", "format", "pattern")
    return is_string and all(schema.get(key) is None for key in keywords)


def _oid(operation: dict[str, Any]) -> str:
    """The operationId of an operation, as text."""
    return str(operation.get("operationId"))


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


def _permissions(root: Path = ROOT) -> set[str]:
    """The permission names of the oracle: the keys of `permissions:` in api/permissions.yaml."""
    return set(load(_at(root, PERMISSIONS)).get("permissions", {}))


def _declares_elsewhere(permission: str) -> bool:
    """Whether an operation of a finished plane's path file declares `permission`."""
    for path in sorted(CONTROL_PATHS.glob("*.yaml")):
        for _, _, node in _nodes([(path, load(path))]):
            if "operationId" in node and node.get("x-kroker-permission") == permission:
                return True
    return False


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


def _params(op: dict[str, Any], base: Path) -> list[dict[str, Any]]:
    """The operation's parameters, each with its ref followed, as mappings."""
    found: list[dict[str, Any]] = []
    for parameter in op.get("parameters", []):
        resolved = deref(parameter, base)
        if isinstance(resolved, dict):
            found.append(resolved)
    return found


def _header(operation: dict[str, Any], name: str, base: Path) -> dict[str, Any] | None:
    """The header parameter `name` of the operation, its refs followed; None when absent."""
    for parameter in _params(operation, base):
        if parameter.get("in") == "header" and parameter.get("name") == name:
            return parameter
    return None


def response(operation: dict[str, Any], status: str, base: Path) -> Any:
    """The dereferenced response of `operation` at `status`, its `$ref` followed from `base`; None
    when it documents none."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else deref(spelled, base)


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
    """Every file under the five tags' example directories, in order; a tag's directory that is
    absent contributes nothing. Another task's example files are never walked."""
    directory = _at(root, EXAMPLES)
    return sorted(
        path
        for tag in TAGS
        if (directory / tag).is_dir()
        for path in (directory / tag).rglob("*")
        if path.is_file()
    )


def _parity_values(operation: dict[str, Any]) -> list[tuple[str, str]]:
    """The `x-kroker-parity` values of an operation, each a route, as a list (one or several)."""
    raw = operation.get("x-kroker-parity")
    items = raw if isinstance(raw, list) else ([] if raw is None else [raw])
    return [_route(str(item)) for item in items]


# H01 — D1 (a), D2, M3, M4: the root's twelve `$ref`s name the TWELVE path items, each FULL (no
# item EMPTY); the thirteen (operationId, METHOD, path) of the operations EQUAL the inventory's
# thirteen rows, each on its row's path and method (GET eleven, POST one, PATCH one - the task's
# path holding two); the root's paths are the inventory's, none of another task's among them.
# Premise: the root's twelve path items.
def test_h01_the_twelve_items_are_full_and_the_thirteen_equal_the_inventory() -> None:
    failures: list[str] = []
    refs = _root_refs()
    if len(refs) != ITEMS:
        failures.append(f"premise: the root holds {len(refs)} path items, expected {ITEMS}")
    rows = inventory_rows()
    if len(rows) != OPERATIONS:
        failures.append(
            f"the inventory holds {len(rows)} rows of the five tags, expected {OPERATIONS}"
        )
    inventory_paths = {row["path"] for row in rows}
    if len(inventory_paths) != ITEMS:
        failures.append(f"the inventory's rows name {len(inventory_paths)} paths, expected {ITEMS}")
    root_paths = {path for path, _ in refs}
    for path in sorted(root_paths - inventory_paths):
        failures.append(f"the root holds an item at {path}, and no inventory row names it")
    for path in sorted(inventory_paths - root_paths):
        failures.append(f"{path} is an inventory path, and the root holds no item at it")
    for path, ref in refs:
        node, _, error = _find(ref, _at(ROOT, OPENAPI))
        if node is None:
            failures.append(f"{path}: {error}")
        elif not node:
            failures.append(f"{path} is EMPTY: its path file holds no operation at it")
    declared = {(_oid(op), method, path) for method, path, op, _ in operations()}
    named = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    for item in sorted(declared - named):
        failures.append(f"{item} is declared, and no inventory row names it")
    for item in sorted(named - declared):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    assert failures == []


# H02 — D3: each of the thirteen: the operationId's shape, <tag>_<verb><Object>, over the five tags;
# ONE tag, its row's own tag; a summary; a security of the root's ONE scheme (gatewayJwt);
# x-kroker-permission EQUAL to its inventory row's and a key of permissions:; a documented 4xx.
# Premise: the thirteen operations.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    failures: list[str] = []
    found = _thirteen(failures)
    root_names = _scheme_names(load(_at(ROOT, OPENAPI)).get("security"))
    if root_names != {"gatewayJwt"}:
        failures.append(f"the root's security names {sorted(root_names)}, one scheme gatewayJwt")
    rows = {row["operation_id"]: row for row in inventory_rows()}
    permissions = _permissions()
    seen: set[str] = set()
    for method, path, op, _ in found:
        label = f"{method} {path}"
        oid = _oid(op)
        seen.add(oid)
        if not OPERATION_ID.match(oid):
            failures.append(f"{label}: operationId {oid!r} is not <tag>_<verb><Object>")
        tag = oid.partition("_")[0]
        if op.get("tags") != [tag]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected [{tag!r}]")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: no summary")
        if _scheme_names(op.get("security")) != root_names:
            failures.append(f"{label}: its security is {op.get('security')!r}, the root's scheme")
        row = rows.get(oid)
        permission = op.get("x-kroker-permission")
        if row is None:
            failures.append(f"{label}: {oid!r} is not one of the inventory's thirteen")
        else:
            if row["tag"] != tag:
                failures.append(f"{label}: its inventory row is of {row['tag']!r}, not {tag!r}")
            if permission != row["permission"]:
                failures.append(
                    f"{label}: x-kroker-permission is {permission!r}, the inventory names "
                    f"{row['permission']!r}"
                )
        if permission not in permissions:
            failures.append(f"{label}: {permission!r} is not a key of permissions:")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label} documents no 4xx response")
    for oid in sorted(rows):
        if oid not in seen:
            failures.append(f"{oid} is an inventory row, and no operation declares it")
    assert failures == []


# H03 — D4, M3: the marks, each read from the operation against its row: x-kroker-principal
# (person) on the TWO person writes alone; an Idempotency-Key header on the claim alone;
# x-kroker-editable and an If-Match header on the update alone; x-kroker-starts-work on none;
# x-kroker-parity on the TEN rows whose cell carries `par`, and on no other. The three cells with
# no mark carry none. Premise: the thirteen operations.
def test_h03_the_marks_are_the_cells_own_and_no_other() -> None:
    failures: list[str] = []
    found = _thirteen(failures)
    rows = {row["operation_id"]: row for row in inventory_rows()}
    present = {_oid(op) for _, _, op, _ in found}
    for oid in sorted(set(rows) - present):
        failures.append(f"{oid} is an inventory row, and no operation carries its marks")
    for method, path, op, file in found:
        label = f"{method} {path}"
        row = rows.get(_oid(op))
        if row is None:
            continue
        marks = row["marks"]
        if ("P" in marks) != ("x-kroker-principal" in op):
            failures.append(f"{label}: its P mark and its x-kroker-principal differ")
        if "P" in marks and op.get("x-kroker-principal") != "person":
            failures.append(f"{label}: x-kroker-principal is {op.get('x-kroker-principal')!r}")
        if ("I" in marks) != (_header(op, "Idempotency-Key", file) is not None):
            failures.append(f"{label}: its I mark and its Idempotency-Key header differ")
        if ("E" in marks) != (_header(op, "If-Match", file) is not None):
            failures.append(f"{label}: its E mark and its If-Match header differ")
        if ("E" in marks) != (op.get("x-kroker-editable") is True):
            failures.append(f"{label}: its E mark and its x-kroker-editable differ")
        if ("S" in marks) != (op.get("x-kroker-starts-work") is True):
            failures.append(f"{label}: its S mark and its x-kroker-starts-work differ")
        if ("par" in marks) != ("x-kroker-parity" in op):
            failures.append(f"{label}: its par mark and its x-kroker-parity differ")
    if not any(row["marks"] for row in rows.values()):
        failures.append("the inventory's marks cells are all empty")
    assert failures == []


# H04 — D2, D4, M27: the parity. The ten `par` values of the operations EQUAL the inventory's cells'
# route parts (each row's values pair one to one with its parts); the board app's twelve route
# decorators are each carried by EXACTLY ONE operation's parity value - its eleven paths carried,
# none left, none twice. Premise: the thirteen operations.
def test_h04_the_parity_is_the_boards_routes_carried_once() -> None:
    failures: list[str] = []
    found = _thirteen(failures)
    rows = {row["operation_id"]: row for row in inventory_rows()}
    values_by_op: dict[str, list[tuple[str, str]]] = {}
    for _, _, op, _ in found:
        values_by_op[_oid(op)] = _parity_values(op)
    for oid, row in sorted(rows.items()):
        parts = [_route(value) for value in row["parity"]]
        values = list(values_by_op.get(oid, []))
        if not parts:
            if values:
                failures.append(f"{oid} carries x-kroker-parity, and its cell names no route")
            continue
        for part in parts:
            matches = [value for value in values if _same(value, part)]
            if not matches:
                failures.append(f"{oid}: no x-kroker-parity names the route {part[0]} {part[1]}")
                continue
            values.remove(matches[0])
        for value in values:
            failures.append(f"{oid} carries x-kroker-parity {value[0]} {value[1]}, no cell has it")
    routes = _board_routes()
    if len(routes) != 12:
        failures.append(f"the board's app holds {len(routes)} route decorators, expected 12")
    every = [value for values in values_by_op.values() for value in values]
    for route in routes:
        carried = [value for value in every if _same(value, route)]
        if len(carried) != 1:
            failures.append(
                f"the board's route {route[0]} {route[1]} is carried by {len(carried)} "
                "operations, expected once"
            )
    for value in every:
        if not any(_same(value, route) for route in routes):
            failures.append(f"x-kroker-parity {value[0]} {value[1]} names no board route")
    assert failures == []


# H05 — D3, D6: every one of the thirteen documents a 401, and none is public: no security: [] and
# no x-kroker-public. Premise: the thirteen operations.
def test_h05_every_operation_documents_a_401_and_none_is_public() -> None:
    failures: list[str] = []
    try:
        for method, path, op, file in _thirteen(failures):
            label = f"{method} {path}"
            if response(op, "401", file) is None:
                failures.append(f"{label} is authenticated and documents no 401")
            if op.get("security") == []:
                failures.append(f"{label} carries security: [], and no row is public")
            if "x-kroker-public" in op:
                failures.append(f"{label} carries x-kroker-public, and no row is public")
    except ValueError as exc:
        failures.append(f"a $ref of the data-plane operations names no file: {exc}")
    assert failures == []


# H06 — D5, M6, M9: the permissions are the inventory rows' and oracle keys. Each row names
# project.read or work.pull, and the work.pull rows are the person writes alone; each operation
# declares the permission its row names, in the same count; both are keys of permissions:, and an
# operation of a finished plane's path file already declares each - this task declares none new.
# Premise: the thirteen operations.
def test_h06_the_permissions_are_the_rows_and_oracle_keys() -> None:
    failures: list[str] = []
    found = _thirteen(failures)
    rows = inventory_rows()
    named: Counter[str] = Counter(row["permission"] for row in rows)
    declared: Counter[str] = Counter(str(op.get("x-kroker-permission")) for _, _, op, _ in found)
    if set(named) != {"project.read", "work.pull"}:
        failures.append(
            f"the inventory's rows name {sorted(named)}, the two project.read and work.pull"
        )
    if named != declared:
        failures.append(f"the rows name {dict(named)}, the operations declare {dict(declared)}")
    pulls = {row["operation_id"] for row in rows if row["permission"] == "work.pull"}
    persons = {row["operation_id"] for row in rows if "P" in row["marks"]}
    if pulls != persons:
        failures.append(f"work.pull is on {sorted(pulls)}, the person writes are {sorted(persons)}")
    permissions = _permissions()
    for name in sorted(set(named)):
        if name not in permissions:
            failures.append(f"{name} is not a key of permissions:")
        if not _declares_elsewhere(name):
            failures.append(f"no operation of a finished plane declares {name}")
    assert failures == []
