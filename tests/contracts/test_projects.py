"""The control plane's projects operations against the inventory and the contract's rules (T046).

This file holds the reader (D11) and the rows H01 to H09 of the contract
`.workspace/tmp/2026-11-29-p7-T046-contract.md`, Parts B and D. It pins the path file
`api/control-plane/paths/projects.yaml` (its thirteen operations, on the seven paths the root
references) against the thirteen rows of the inventory (section `paths/projects.yaml` of
`.specify/specs/027-p7-console/contracts/control-plane.md`) and against the contract's rules. The
reader loads YAML with `yaml.safe_load`, follows local `$ref`s, and runs no Node and no bundler.
The rows here are H01 to H09: H01 the path file's keys against the root's references and the
inventory's paths; H02 and H03 the operations against the inventory and D3; H04 to H09 the marks,
the security, the permissions and the 401 and 403 they require. H10 to H16, on the documents, are
in `test_projects_documents.py`, which takes this file's reader. H01 passes on today's tree and H02
to H16 fail: the path file is a stub, and its operations, schemas and examples are GREEN's. The
refusals are qa-chaos's, in `test_projects_chaos.py`, which imports this file's reader.
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "projects.yaml"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas"
PROJECTS = SCHEMAS / "projects"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "projects"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
CORE = SCHEMAS / "core" / "core.yaml"
MARKER = "x-kroker-content-class"
HEADING = "## `paths/projects.yaml`"
ROW = "| projects_"
OPERATIONS = 13
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")
SCENARIOS = frozenset({"AS-ID-02", "AS-ID-07", "AS-ID-08", "AS-ID-09", "AS-ID-10", "AS-ID-11"})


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


def _items(node: Any, base: Path) -> dict[str, Any]:
    """The properties of an array's item schema, flattened and inlined."""
    return _props(node.get("items"), base) if isinstance(node, dict) else {}


def _responses(operation: dict[str, Any]) -> dict[str, Any]:
    """The operation's responses keyed by status as text (a YAML 200 key is an int)."""
    responses = operation.get("responses", {})
    if not isinstance(responses, dict):
        return {}
    return {str(status): spelled for status, spelled in responses.items()}


def operations(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over the path file's keys, in the file's order."""
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path, item in load(_at(root, PATHS)).items():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found.append((method.upper(), path, operation))
    return found


def response(operation: dict[str, Any], status: str, root: Path = ROOT) -> Any:
    """The dereferenced response of `operation` at `status`; None when it documents none."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else deref(spelled, _at(root, PATHS))


def inventory_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    """The thirteen rows of section `paths/projects.yaml` of the inventory: operation_id, method,
    path (the parenthetical after it cut), permission, marks (split on `, `), serves and cr."""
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
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 6:
            raise ValueError(f"{_rel(path)}: a row of projects has {len(cells)} cells: {line!r}")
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


def free_text(schema: Any) -> bool:
    """A string schema with none of enum, const, format and pattern: free text (kroker.js:273)."""
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    is_string = kind == "string" or (isinstance(kind, list) and "string" in kind)
    keywords = ("enum", "const", "format", "pattern")
    return is_string and all(schema.get(key) is None for key in keywords)


def _thirteen(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations, asserted to be thirteen: the premise of every row that reads them (D11)."""
    found = operations(root)
    assert len(found) == OPERATIONS, (
        f"premise: the path file holds {len(found)} operations, expected {OPERATIONS}"
    )
    return found


def _index(found: list[tuple[str, str, dict[str, Any]]]) -> dict[tuple[str, str], dict[str, Any]]:
    """The operations by (METHOD, path)."""
    return {(method, path): operation for method, path, operation in found}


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


def _request_schema(operation: dict[str, Any]) -> Any:
    """The request body's schema, its refs followed; None when the operation has no body."""
    return _schema(deref(operation.get("requestBody"), PATHS))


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


def _documents(root: Path = ROOT) -> list[tuple[Path, Any]]:
    """The path file and every file of the projects schemas, each loaded: the documents D6 reads."""
    files = [_at(root, PATHS)]
    schemas = _at(root, PROJECTS)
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


def _example_files(root: Path = ROOT) -> list[Path]:
    """Every file under the projects examples directory, in order; none when it is absent."""
    directory = _at(root, EXAMPLES)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


# H01 — D2: the path file's keys equal the root's seven $ref targets into it (openapi.yaml:82-94)
# and the inventory's seven paths.
def test_h01_the_path_file_holds_the_roots_references_and_the_inventorys_paths() -> None:
    targets: set[str] = set()
    for item in load(_at(ROOT, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith("./paths/projects.yaml#"):
            targets.add(_key(ref.partition("#")[2]))
    keys = set(load(_at(ROOT, PATHS)))
    inventory = {row["path"] for row in inventory_rows()}
    failures: list[str] = []
    if not targets:
        failures.append("the root holds no $ref into paths/projects.yaml")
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


# H02 — D2: operations() holds thirteen, and its (operationId, METHOD, path) set equals the
# inventory's thirteen rows.
def test_h02_the_operations_are_the_inventory_rows() -> None:
    found = _thirteen()
    declared = {(op.get("operationId"), method, path) for method, path, op in found}
    rows = inventory_rows()
    named = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    failures: list[str] = []
    if len(rows) != OPERATIONS:
        failures.append(f"the inventory holds {len(rows)} rows of projects, expected {OPERATIONS}")
    for item in sorted(declared - named, key=str):
        failures.append(f"{item} is declared, and no inventory row names it")
    for item in sorted(named - declared, key=str):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    assert failures == []


# H03 — D3: each operation: the operationId's shape, <domain>_<verb><Object>, in the projects
# domain; its one tag, projects; a summary; a permission, non-empty and in the oracle; a documented
# 4xx; a security requirement of its own or the root's, its names the root's schemes.
def test_h03_every_operation_declares_what_the_conventions_require() -> None:
    found = _thirteen()
    root = load(_at(ROOT, OPENAPI))
    root_security = root.get("security")
    schemes = set(root.get("components", {}).get("securitySchemes", {}))
    permissions = _permissions()
    failures: list[str] = []
    if not found:
        failures.append("premise: no operation to walk")
    for method, path, op in found:
        label = f"{method} {path}"
        oid = op.get("operationId")
        if not isinstance(oid, str) or not OPERATION_ID.match(oid):
            failures.append(f"{label}: operationId {oid!r} is not <domain>_<verb><Object>")
        elif not oid.startswith("projects_"):
            failures.append(f"{label}: operationId {oid!r} is not in the projects domain")
        if op.get("tags") != ["projects"]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected ['projects']")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: no summary")
        permission = op.get("x-kroker-permission")
        if not isinstance(permission, str) or not permission:
            failures.append(f"{label}: x-kroker-permission is {permission!r}")
        elif permission not in permissions:
            failures.append(f"{label}: {permission!r} is not a permission of the oracle")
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
    assert failures == []


# H04 — D4 (P): the person-only rows, read from the inventory's marks (four of them: the mark P is
# on inviteMember, changeMemberRole, removeMember and updateDeciders), carry
# x-kroker-principal: person and a 403 whose body admits the code not_a_person.
def test_h04_the_person_only_rows_admit_no_other_principal() -> None:
    index = _index(_thirteen())
    rows = [row for row in inventory_rows() if "P" in row["marks"]]
    failures: list[str] = []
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
    assert failures == []


# H05 — D4 (I): the two Idempotency-Key rows (createProject, inviteMember) take the header as a
# required parameter and document a 409.
def test_h05_the_idempotent_rows_take_the_key_and_document_a_conflict() -> None:
    index = _index(_thirteen())
    rows = [row for row in inventory_rows() if "I" in row["marks"]]
    failures: list[str] = []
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
        if response(op, "409") is None:
            failures.append(f"{label} documents no 409")
    assert failures == []


# H06 — D4 (E): the four editable rows (updateCompany, updateProject, changeMemberRole,
# updateDeciders) carry x-kroker-editable: true, a required If-Match, and a 412.
def test_h06_the_editable_rows_take_if_match_and_document_a_stale_write() -> None:
    index = _index(_thirteen())
    rows = [row for row in inventory_rows() if "E" in row["marks"]]
    failures: list[str] = []
    if not rows:
        failures.append("premise: the inventory names no row with the mark E")
    for row in rows:
        label = row["operation_id"]
        op = index.get((row["method"], row["path"]))
        if op is None:
            failures.append(f"{label}: no operation at {row['method']} {row['path']}")
            continue
        if op.get("x-kroker-editable") is not True:
            failures.append(f"{label}: x-kroker-editable is {op.get('x-kroker-editable')!r}")
        header = _header(op, "If-Match")
        if header is None or header.get("required") is not True:
            failures.append(f"{label}: the header If-Match is not a required parameter")
        if response(op, "412") is None:
            failures.append(f"{label} documents no 412")
    assert failures == []


# H07 — D4 (CSRF): every unsafe authenticated operation, read from the operations, admits
# csrf_rejected on its 403.
def test_h07_every_unsafe_authenticated_operation_admits_csrf_rejected() -> None:
    found = _thirteen()
    failures: list[str] = []
    guarded = [
        (f"{method} {path}", op)
        for method, path, op in found
        if method in UNSAFE and op.get("x-kroker-public") is not True
    ]
    if not guarded:
        failures.append("premise: no unsafe authenticated operation to walk")
    for label, op in guarded:
        if not _admits(response(op, "403"), "csrf_rejected"):
            failures.append(f"{label} is unsafe and authenticated, its 403 admits no csrf_rejected")
    assert failures == []


# H08 — D4 (401): every operation of the thirteen, none public, documents a 401.
def test_h08_every_operation_documents_a_401_and_none_is_public() -> None:
    found = _thirteen()
    failures: list[str] = []
    if not found:
        failures.append("premise: no operation to walk")
    for method, path, op in found:
        label = f"{method} {path}"
        if response(op, "401") is None:
            failures.append(f"{label} is authenticated and documents no 401")
        if op.get("x-kroker-public") is True:
            failures.append(f"{label} is public, and the inventory names no public row")
    assert failures == []


# H09 — D4 (permissions): each operation's x-kroker-permission equals its inventory row's, and is a
# key of `permissions:` in the oracle.
def test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key() -> None:
    found = _thirteen()
    rows = {(row["method"], row["path"]): row for row in inventory_rows()}
    oracle = _permissions()
    failures: list[str] = []
    if not found:
        failures.append("premise: no operation to walk")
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
            failures.append(f"{label}: {permission!r} is not a key of permissions: in the oracle")
    assert failures == []
