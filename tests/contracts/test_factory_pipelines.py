"""The control plane's pipelines operations against the inventory and the contract's rules (T054).

This file holds the reader (D9) and the rows H01 to H09 of the contract
`.workspace/tmp/2026-12-04-p7-T054-contract.md`, Parts B and D. It pins NINE of the twenty path
items of `api/control-plane/paths/factory.yaml` - the ones that hold the pipelines' twelve
operations - against the twelve rows of the inventory (section `paths/factory.yaml` of
`.specify/specs/027-p7-console/contracts/control-plane.md`) and against the contract's rules. The
other eleven items are T055's: the reader names the nine and the twelve operationIds as its own
constants, and asserts nothing of the rest (F-T54-2). The reader loads YAML with `yaml.safe_load`,
follows local `$ref`s, and runs no Node and no bundler. H01 walks the path file's keys against the
root's twenty `$ref`s and the nine items against the twelve rows; H02 to H09 walk the operations.
H10 to H16, on the documents, are in `test_factory_pipelines_documents.py`, which takes this file's
reader by name. The rows fail at RED: the nine items are empty, and their operations, schemas and
examples are GREEN's. The refusals are qa-chaos's, in `test_factory_pipelines_chaos.py`.
"""

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "factory.yaml"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas"
FACTORY = SCHEMAS / "factory"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "factory"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
CORE = SCHEMAS / "core" / "core.yaml"
MARKER = "x-kroker-content-class"
HEADING = "## `paths/factory.yaml`"
ROW = "| factory_"
OPERATIONS = 12
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")
# T054's nine path items (D2), in the order of the contract's table.
NINE = (
    "/pipelines",
    "/pipelines/{pipeline_id}",
    "/pipelines/{pipeline_id}/draft",
    "/pipelines/{pipeline_id}/draft/measure",
    "/measurements/{run_id}",
    "/pipelines/{pipeline_id}/publish",
    "/pipelines/{pipeline_id}/versions",
    "/pipelines/{pipeline_id}/versions/{version_id}",
    "/pipelines/{pipeline_id}/live",
)
# T054's twelve operationIds (D8): the inventory's rows of the twelve, and no others.
OPERATION_IDS = (
    "factory_listPipelines",
    "factory_createPipeline",
    "factory_getPipeline",
    "factory_getPipelineDraft",
    "factory_updatePipelineDraft",
    "factory_discardPipelineDraft",
    "factory_measurePipelineDraft",
    "factory_getMeasurement",
    "factory_publishPipeline",
    "factory_listPipelineVersions",
    "factory_getPipelineVersion",
    "factory_setPipelineLive",
)
# The operations that edit a stored configuration: x-kroker-editable (D4, the projects form).
EDITABLE = frozenset({"factory_updatePipelineDraft", "factory_setPipelineLive"})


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
    """The key a one-segment JSON pointer names: `/~1pipelines` is `/pipelines`."""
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


def _responses(operation: dict[str, Any]) -> dict[str, Any]:
    """The operation's responses keyed by status as text (a YAML 200 key is an int)."""
    responses = operation.get("responses", {})
    if not isinstance(responses, dict):
        return {}
    return {str(status): spelled for status, spelled in responses.items()}


def operations(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over T054's nine path items, in the order of NINE; an item that
    is absent or empty holds none. The other eleven items are not read."""
    path_file = load(_at(root, PATHS))
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path in NINE:
        item = path_file.get(path)
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found.append((method.upper(), path, operation))
    return found


def _twelve(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations, asserted to be twelve: the premise of every row that reads them (D9)."""
    found = operations(root)
    assert len(found) == OPERATIONS, (
        f"premise: the nine factory path items hold {len(found)} operations, expected {OPERATIONS}"
    )
    return found


def response(operation: dict[str, Any], status: str, root: Path = ROOT) -> Any:
    """The dereferenced response of `operation` at `status`; None when it documents none."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else deref(spelled, _at(root, PATHS))


def inventory_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    """The twelve rows of T054 in section `paths/factory.yaml` of the inventory: operation_id,
    method, path (the text after the method, cut at its parenthetical and its arrow), permission,
    marks (split on `, `), serves and cr. The section's other eleven rows are T055's: not read."""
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
        if cells[0] not in OPERATION_IDS:
            continue
        if len(cells) != 6:
            raise ValueError(f"{_rel(path)}: a row of factory has {len(cells)} cells: {line!r}")
        method, _, route = cells[1].partition(" ")
        rows.append(
            {
                "operation_id": cells[0],
                "method": method,
                "path": route.split(" → ")[0].split(" (")[0].strip(),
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
    """Every file under the factory examples directory, in order; none when it is absent."""
    directory = _at(root, EXAMPLES)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


# H01 — D2, D8, G4 (b): the path file's keys equal the root's twenty $ref targets into it
# (openapi.yaml:161-199), by ~1 decoding; NINE of its items are FULL - each holds exactly the
# methods of its inventory rows, none EMPTY; the twelve (operationId, METHOD, path) EQUAL the
# inventory's twelve rows. NOTHING is asserted of the other eleven items (F-T54-2).
def test_h01_the_path_file_holds_the_roots_twenty_refs_and_the_nines_full_rows() -> None:
    targets: set[str] = set()
    for item in load(_at(ROOT, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith("./paths/factory.yaml#"):
            targets.add(_key(ref.partition("#")[2]))
    path_file = load(_at(ROOT, PATHS))
    rows = inventory_rows()
    failures: list[str] = []
    if not targets:
        failures.append("the root holds no $ref into paths/factory.yaml")
    if set(path_file) != targets:
        failures.append(
            f"the path file's keys are {len(path_file)}, the root's references into it are "
            f"{len(targets)}"
        )
    if len(rows) != OPERATIONS:
        failures.append(f"the inventory holds {len(rows)} rows of T054, expected {OPERATIONS}")
    declared: set[tuple[str, str, str]] = set()
    for path in NINE:
        item = path_file.get(path)
        methods = (
            {str(m).upper() for m in item if m in METHODS} if isinstance(item, dict) else set()
        )
        if not methods:
            failures.append(f"{path} is EMPTY: the path file holds no operation at it")
        named = {row["method"] for row in rows if row["path"] == path}
        if methods != named:
            failures.append(
                f"{path} holds {sorted(methods)}, its inventory rows name {sorted(named)}"
            )
        if isinstance(item, dict):
            for method, operation in item.items():
                if method in METHODS and isinstance(operation, dict):
                    declared.add((str(operation.get("operationId")), method.upper(), path))
    named_rows = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    for item in sorted(declared - named_rows, key=str):
        failures.append(f"{item} is declared, and no inventory row names it")
    for item in sorted(named_rows - declared, key=str):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    assert failures == []


# H02 — D3: each of the twelve: the operationId's shape, <domain>_<verb><Object>, in the factory
# domain, and the inventory's twelve, none other; its one tag, factory; a summary; a security of
# the root's two schemes; x-kroker-permission EQUAL to its inventory row's and a key of permissions;
# a documented 4xx. Premise: the twelve operations.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    found = _twelve()
    root_doc = load(_at(ROOT, OPENAPI))
    root_names = {
        name
        for requirement in root_doc.get("security", [])
        if isinstance(requirement, dict)
        for name in requirement
    }
    rows = {row["operation_id"]: row for row in inventory_rows()}
    permissions = _permissions()
    failures: list[str] = []
    seen: set[str] = set()
    for method, path, op in found:
        label = f"{method} {path}"
        oid = op.get("operationId")
        seen.add(str(oid))
        if not isinstance(oid, str) or not OPERATION_ID.match(oid):
            failures.append(f"{label}: operationId {oid!r} is not <domain>_<verb><Object>")
        elif not oid.startswith("factory_"):
            failures.append(f"{label}: operationId {oid!r} is not in the factory domain")
        if op.get("tags") != ["factory"]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected ['factory']")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: no summary")
        named: set[str] = set()
        required = op.get("security", root_doc.get("security"))
        if isinstance(required, list):
            named = {
                name
                for requirement in required
                if isinstance(requirement, dict)
                for name in requirement
            }
        if named != root_names:
            failures.append(
                f"{label} names {sorted(named)}, the root's schemes are {sorted(root_names)}"
            )
        row = rows.get(str(oid))
        permission = op.get("x-kroker-permission")
        if row is None:
            failures.append(f"{label}: {oid!r} is not one of the inventory's twelve")
        elif permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, the inventory names "
                f"{row['permission']!r}"
            )
        if permission not in permissions:
            failures.append(f"{label}: {permission!r} is not a key of permissions:")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label} documents no 4xx response")
    for oid in sorted(set(OPERATION_IDS) - seen):
        failures.append(f"{oid} is an inventory row, and no operation declares it")
    assert failures == []


# H03 — D4: the marks, each read from the operation against its row. P: x-kroker-principal person
# on publish and set-live, on no other. I: Idempotency-Key REQUIRED on create, measure and publish,
# on no other. E: If-Match REQUIRED on update, discard and set-live, on no other. x-kroker-editable
# true on update and set-live, on no other. No operation carries x-kroker-parity (F-T54-1).
# Premise: the twelve operations.
def test_h03_the_marks_are_the_inventory_rows_and_no_parity() -> None:
    index = _index(_twelve())
    failures: list[str] = []
    for row in inventory_rows():
        label = row["operation_id"]
        op = index.get((row["method"], row["path"]))
        if op is None:
            failures.append(f"{label}: no operation at {row['method']} {row['path']}")
            continue
        marks = row["marks"]
        principal = op.get("x-kroker-principal")
        if ("P" in marks) != (principal is not None):
            failures.append(f"{label}: x-kroker-principal is {principal!r}, its mark P is absent")
        elif principal is not None and principal != "person":
            failures.append(f"{label}: x-kroker-principal is {principal!r}, not person")
        for header_name, mark in (("Idempotency-Key", "I"), ("If-Match", "E")):
            header = _header(op, header_name)
            if (mark in marks) != (header is not None):
                failures.append(
                    f"{label}: {header_name} is present={header is not None}, mark {mark}"
                )
            elif header is not None and header.get("required") is not True:
                failures.append(f"{label}: {header_name} is not a required parameter")
        editable = op.get("x-kroker-editable")
        if (label in EDITABLE) != (editable is True) or editable not in (None, True):
            failures.append(f"{label}: x-kroker-editable is {editable!r}")
        if "x-kroker-parity" in op:
            failures.append(f"{label} carries x-kroker-parity, and T054 has no parity")
    assert failures == []


# H04 — D4 (P): the person-only rows, publish and set-live, carry x-kroker-principal: person and a
# 403 whose body admits the code not_a_person. Premise: the inventory's rows with the mark P.
def test_h04_the_person_only_rows_admit_no_other_principal() -> None:
    index = _index(_twelve())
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


# H05 — D4 (I): the idempotent rows, create, measure and publish, take the Idempotency-Key as a
# required header and document a 409 whose body admits idempotency_mismatch. Premise: the rows
# with the mark I.
def test_h05_the_idempotent_rows_take_the_key_and_document_a_conflict() -> None:
    index = _index(_twelve())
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
        if not _admits(response(op, "409"), "idempotency_mismatch"):
            failures.append(f"{label}: no 409 admits the code idempotency_mismatch")
    assert failures == []


# H06 — D4 (E): the editable rows, the draft update, the draft discard and set-live, take If-Match
# as a required header and document a 412 whose body admits stale_if_match; the draft GET and the
# pipeline GET answer an ETag header. Premise: the rows with the mark E.
def test_h06_the_editable_rows_take_if_match_and_document_a_stale_write() -> None:
    index = _index(_twelve())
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
        header = _header(op, "If-Match")
        if header is None or header.get("required") is not True:
            failures.append(f"{label}: the header If-Match is not a required parameter")
        if not _admits(response(op, "412"), "stale_if_match"):
            failures.append(f"{label}: no 412 admits the code stale_if_match")
    for method, path in (
        ("GET", "/pipelines/{pipeline_id}/draft"),
        ("GET", "/pipelines/{pipeline_id}"),
    ):
        op = index.get((method, path))
        if op is None:
            failures.append(f"{method} {path}: no operation")
            continue
        answer = response(op, "200")
        headers = answer.get("headers") if isinstance(answer, dict) else None
        if not isinstance(headers, dict) or "ETag" not in headers:
            failures.append(f"{method} {path} answers no ETag header on its 200")
    assert failures == []


# H07 — D4 (CSRF): every unsafe operation of the twelve (create, update, discard, measure, publish,
# set-live) admits csrf_rejected on its 403. Premise: the unsafe operations to walk.
def test_h07_every_unsafe_operation_admits_csrf_rejected() -> None:
    found = _twelve()
    guarded = [(f"{method} {path}", op) for method, path, op in found if method in UNSAFE]
    failures: list[str] = []
    if not guarded:
        failures.append("premise: no unsafe operation to walk")
    for label, op in guarded:
        if not _admits(response(op, "403"), "csrf_rejected"):
            failures.append(f"{label} is unsafe, its 403 admits no csrf_rejected")
    assert failures == []


# H08 — D4 (401): every one of the twelve documents a 401; none carries security: [] or
# x-kroker-public. Premise: the twelve operations.
def test_h08_every_operation_documents_a_401_and_none_is_public() -> None:
    found = _twelve()
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        if response(op, "401") is None:
            failures.append(f"{label} is authenticated and documents no 401")
        if op.get("security") == []:
            failures.append(f"{label} carries security: [], and the inventory names no public row")
        if op.get("x-kroker-public") is True:
            failures.append(f"{label} is public, and the inventory names no public row")
    assert failures == []


# H09 — D5: each operation's x-kroker-permission EQUALS its inventory row's and is a key of
# permissions: in the oracle; the number of operations per permission READ from the inventory's
# rows equals the number the operations declare. Premise: the twelve operations.
def test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key() -> None:
    found = _twelve()
    rows = {(row["method"], row["path"]): row for row in inventory_rows()}
    oracle = _permissions()
    failures: list[str] = []
    declared: dict[str, int] = {}
    for method, path, op in found:
        label = f"{method} {path}"
        permission = op.get("x-kroker-permission")
        if isinstance(permission, str):
            declared[permission] = declared.get(permission, 0) + 1
        row = rows.get((method, path))
        if row is None:
            failures.append(f"{label} has no inventory row")
            continue
        if permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, "
                f"the inventory names {row['permission']!r}"
            )
        if permission not in oracle:
            failures.append(f"{label}: {permission!r} is not a key of permissions: in the oracle")
    named: dict[str, int] = {}
    for row in rows.values():
        named[row["permission"]] = named.get(row["permission"], 0) + 1
    if declared != named:
        failures.append(f"the operations declare {declared}, the inventory's rows name {named}")
    assert failures == []
