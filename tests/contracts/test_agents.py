"""The agents domain's definitions plane and its harness and builder plane (T056, T057).

This file holds the reader (D9), the rows H01 to H09 of
`.workspace/tmp/2026-12-05-p7-T056-contract.md`, and the rows H17 to H24 of
`.workspace/tmp/2026-12-05-p7-T057-contract.md`, Parts B and D. The reader names the fourteen path
items of `api/control-plane/paths/agents.yaml`: T056's nine, which hold the twelve operations of the
definitions plane, and T057's five, which hold the harnesses and the builder sessions. It names the
seventeen operationIds of the inventory's section `paths/agents.yaml` of
`.specify/specs/027-p7-console/contracts/control-plane.md`. H02 to H09 read T056's twelve, as they
always did; H01 reads the fourteen whole. H10 to H16 and H25 to H28, on the documents, are in
`test_agents_documents.py`, which takes this file's reader by name. A row that reads a document the
tree does not hold fails by an assertion naming it. The refusals are qa-chaos's, in
`test_agents_chaos.py`. The reader loads YAML with `yaml.safe_load`, follows local `$ref`s, and runs
no Node and no bundler.
"""

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "agents.yaml"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas" / "agents"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "agents"
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
MARKER = "x-kroker-content-class"
DOMAIN = "agents"
HEADING = "## `paths/agents.yaml`"
ROW = "| agents_"
ITEMS = 14
OPERATIONS = 12
SEVENTEEN = 17
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")
# T056's nine path items (D2), in the order of the contract's table.
NINE = (
    "/agents",
    "/agents/{agent_id}",
    "/agents/{agent_id}/config",
    "/agents/{agent_id}/draft",
    "/agents/{agent_id}/draft/measure",
    "/agents/{agent_id}/versions",
    "/agents/{agent_id}/live",
    "/agents/{agent_id}/publish",
    "/agents/{agent_id}/dry-run",
)
# T057's five path items (D1 (a), D2): the harnesses and the builder sessions. EMPTY in T056's tree;
# T057's GREEN writes them. T056's rows never read them as operations.
FIVE_ITEMS = (
    "/harnesses",
    "/harnesses/{harness_id}/install",
    "/builder/sessions",
    "/builder/sessions/{session_id}/messages",
    "/builder/sessions/{session_id}",
)
# The fourteen path items of the file (D2, D9): T056's nine, then T057's five.
ALL_ITEMS = NINE + FIVE_ITEMS
# T056's twelve operationIds (D8): the inventory's rows of the twelve, and no others.
TWELVE_IDS = (
    "agents_listAgents",
    "agents_createAgent",
    "agents_getAgent",
    "agents_getAgentConfig",
    "agents_getAgentDraft",
    "agents_updateAgentDraft",
    "agents_discardAgentDraft",
    "agents_measureAgentDraft",
    "agents_listAgentVersions",
    "agents_setAgentLive",
    "agents_publishAgent",
    "agents_dryRunAgent",
)
# T057's five operationIds (D8): the inventory's rows at :157-161, and no others.
FIVE_IDS = (
    "agents_listHarnesses",
    "agents_installHarness",
    "agents_startBuilderSession",
    "agents_postBuilderMessage",
    "agents_getBuilderSession",
)
# The seventeen operationIds of the domain (D2, D9): T056's twelve, then T057's five.
OPERATION_IDS = TWELVE_IDS + FIVE_IDS
# The operations that take an Idempotency-Key with a 409 (D4, the mark I's own four).
IDEMPOTENT = frozenset(
    {"agents_createAgent", "agents_measureAgentDraft", "agents_publishAgent", "agents_dryRunAgent"}
)
# The operations that take If-Match with a 412 (D4's E set: the draft's two and the set live).
IF_MATCH = frozenset({"agents_updateAgentDraft", "agents_discardAgentDraft", "agents_setAgentLive"})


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
    """The key a one-segment JSON pointer names: `/~1agents` is `/agents`."""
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


def operations(
    root: Path = ROOT, domain: str = DOMAIN, items: tuple[str, ...] = NINE
) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over the path items `items`, in their order: T056's nine by
    default, ALL_ITEMS for the fourteen. An item that is absent or empty holds none. An operation
    whose operationId is not of `domain` is not walked (its row then fails the premise)."""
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


def _twelve(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations, asserted to be twelve: the premise of every row that reads them (D9)."""
    found = operations(root)
    assert len(found) == OPERATIONS, (
        f"premise: the nine {DOMAIN} path items hold {len(found)} operations, expected {OPERATIONS}"
    )
    return found


def _declared(document: dict[str, Any], items: tuple[str, ...]) -> set[tuple[str, str, str]]:
    """(operationId, METHOD, path) of every operation the path items `items` hold in `document`."""
    found: set[tuple[str, str, str]] = set()
    for path in items:
        item = document.get(path)
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found.add((str(operation.get("operationId")), method.upper(), path))
    return found


def _premise(
    failures: list[str], items: tuple[str, ...], expected: int
) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations of the path items `items`, with their count as a premise: a count other than
    `expected` is a failure in the row's list, named as the premise, not an exception."""
    found = operations(items=items)
    if len(found) != expected:
        failures.append(
            f"premise: the {len(items)} {DOMAIN} path items hold {len(found)} operations, "
            f"expected {expected}"
        )
    return found


def _scheme_names(requirements: object) -> set[str]:
    """The security scheme names of a requirement list; none when it is not a list."""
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


def inventory_rows(root: Path = ROOT, ids: tuple[str, ...] = TWELVE_IDS) -> list[dict[str, Any]]:
    """The rows of `ids` in section `paths/agents.yaml` of the inventory: T056's twelve by default,
    OPERATION_IDS for the seventeen. Each row: operation_id, method, path (the text after the
    method, cut at its parenthetical, its arrow and its query), permission, marks (split on `, `),
    serves and cr."""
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
            raise ValueError(f"{_rel(path)}: a row of agents has {len(cells)} cells: {line!r}")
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
    """Every file under the agents examples directory, in order; none when it is absent."""
    directory = _at(root, EXAMPLES)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


# H01 — D2, D8, D9, F-T56-1 (AMENDED to the fourteen): the path file's keys equal the root's
# fourteen $ref targets into it (openapi.yaml:202-228), by ~1 decoding; each of the FOURTEEN items
# holds the methods of its inventory rows, none EMPTY; the seventeen (operationId, METHOD, path)
# EQUAL the inventory's seventeen rows, each on its row's path. T056's twelve stand as GREEN wrote
# them (their bytes are GREEN's diff, not a reader's); T057's five are EMPTY until T057's GREEN.
# Premise: the fourteen items.
def test_h01_the_path_file_holds_the_roots_fourteen_refs_and_the_nines_full_rows() -> None:
    targets: set[str] = set()
    for item in load(_at(ROOT, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith("./paths/agents.yaml#"):
            targets.add(_key(ref.partition("#")[2]))
    path_file = load(_at(ROOT, PATHS))
    rows = inventory_rows(ids=OPERATION_IDS)
    failures: list[str] = []
    if not targets:
        failures.append("the root holds no $ref into paths/agents.yaml")
    if len(targets) != ITEMS:
        failures.append(f"the root holds {len(targets)} $refs into paths/agents.yaml, not {ITEMS}")
    if set(path_file) != targets:
        failures.append(
            f"the path file's keys are {len(path_file)}, the root's references into it are "
            f"{len(targets)}"
        )
    if len(rows) != SEVENTEEN:
        failures.append(f"the inventory holds {len(rows)} rows of the domain, expected {SEVENTEEN}")
    for path in ALL_ITEMS:
        held = {method for _, method, at in _declared(path_file, (path,)) if at == path}
        if not held:
            failures.append(f"{path} is EMPTY: the path file holds no operation at it")
        named = {row["method"] for row in rows if row["path"] == path}
        if held != named:
            failures.append(f"{path} holds {sorted(held)}, its inventory rows name {sorted(named)}")
    declared = _declared(path_file, ALL_ITEMS)
    named_rows = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    for item in sorted(declared - named_rows, key=str):
        failures.append(f"{item} is declared, and no inventory row names it")
    for item in sorted(named_rows - declared, key=str):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    assert failures == []


# H02 — D3: each of the twelve: the operationId's shape, <domain>_<verb><Object>, in the agents
# domain, and the inventory's twelve, none other; its one tag, agents; a summary; a security of the
# root's two schemes; x-kroker-permission EQUAL to its inventory row's and a key of permissions;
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
        elif not oid.startswith(f"{DOMAIN}_"):
            failures.append(f"{label}: operationId {oid!r} is not in the {DOMAIN} domain")
        if op.get("tags") != [DOMAIN]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected [{DOMAIN!r}]")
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
    for oid in sorted(set(TWELVE_IDS) - seen):
        failures.append(f"{oid} is an inventory row, and no operation declares it")
    assert failures == []


# H03 — D4: the marks, each read from the operation. P (the inventory's row): x-kroker-principal
# person on set-live and publish, on no other. I (the row): Idempotency-Key REQUIRED on create,
# measure, publish and dry-run, on no other. E (D4's set, as mended): If-Match REQUIRED on update
# draft, discard draft and set live, on no other; x-kroker-editable on set live alone, the E mark's
# own form. No operation carries x-kroker-parity or x-kroker-starts-work: the twelve are new
# operations, and the S of the create is kept as a hint's source alone. Premise: the twelve
# operations.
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
        idem = _header(op, "Idempotency-Key")
        if ("I" in marks) != (idem is not None):
            failures.append(f"{label}: Idempotency-Key is present={idem is not None}, mark I")
        elif idem is not None and idem.get("required") is not True:
            failures.append(f"{label}: Idempotency-Key is not a required parameter")
        match = _header(op, "If-Match")
        if (label in IF_MATCH) != (match is not None):
            failures.append(
                f"{label}: If-Match is present={match is not None}, the E set of D4 holds it "
                f"{label in IF_MATCH}"
            )
        elif match is not None and match.get("required") is not True:
            failures.append(f"{label}: If-Match is not a required parameter")
        for key in ("x-kroker-parity", "x-kroker-starts-work"):
            if key in op:
                failures.append(f"{label} carries {key}, and T056's twelve carry none")
        if label == "agents_setAgentLive" and "x-kroker-editable" not in op:
            failures.append(f"{label} lacks x-kroker-editable, the E mark's own form (D4)")
        elif label != "agents_setAgentLive" and "x-kroker-editable" in op:
            failures.append(f"{label} carries x-kroker-editable, and only the set live is editable")
    assert failures == []


# H04 — D4 (I): the idempotent rows, create, measure, publish and dry-run, take the Idempotency-Key
# as a required header and document a 409 whose body admits idempotency_mismatch. Premise: the
# rows with the mark I.
def test_h04_the_idempotent_rows_take_the_key_and_document_a_conflict() -> None:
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


# H05 — D4 (E): the editable rows, the draft update, the draft discard and the set live, take
# If-Match as a required header and document a 412 whose body admits stale_if_match. Premise: the
# three rows of D4's E set.
def test_h05_the_editable_rows_take_if_match_and_document_a_stale_write() -> None:
    by_id = {_oid(op): op for _, _, op in _twelve()}
    failures: list[str] = []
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
    assert failures == []


# H06 — D4 (P): the person-only rows, set-live and publish, carry x-kroker-principal: person and a
# 403 whose body admits the code not_a_person. Premise: the inventory's rows with the mark P.
def test_h06_the_person_only_rows_admit_no_other_principal() -> None:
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


# H07 — D4 (CSRF): every unsafe operation of the twelve (create, update draft, discard draft,
# measure, set-live, publish, dry-run) admits csrf_rejected on its 403. Premise: the unsafe
# operations to walk.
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
        if "x-kroker-public" in op:
            failures.append(f"{label} carries x-kroker-public, and no row is public")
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


# H17 — D2, M3, M4: each of the FIVE items holds exactly the one operation its inventory row names
# (operationId, method and path); the five (operationId, METHOD, path) EQUAL the five inventory rows
# of T057, and the seventeen of the file EQUAL the inventory's seventeen rows, each on its row's
# path. Premise: the five items hold five operations.
def test_h17_the_five_items_are_full_and_the_seventeen_equal_the_inventory() -> None:
    path_file = load(_at(ROOT, PATHS))
    rows = inventory_rows(ids=OPERATION_IDS)
    failures: list[str] = []
    if len(rows) != SEVENTEEN:
        failures.append(f"the inventory holds {len(rows)} rows of the domain, expected {SEVENTEEN}")
    for path in FIVE_ITEMS:
        held = _declared(path_file, (path,))
        if len(held) != 1:
            failures.append(f"{path} holds {len(held)} operations, expected one")
    five_rows = {
        (row["operation_id"], row["method"], row["path"])
        for row in rows
        if row["operation_id"] in FIVE_IDS
    }
    declared = _declared(path_file, FIVE_ITEMS)
    if not declared:
        failures.append("premise: the five items hold no operation")
    for item in sorted(declared ^ five_rows, key=str):
        failures.append(f"{item} is declared by the file or named by the inventory, not by both")
    all_rows = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    if _declared(path_file, ALL_ITEMS) != all_rows:
        failures.append("the seventeen operations of the file differ from the inventory's rows")
    assert failures == []


# H18 — D3, D5: each of the five: an operationId of the shape <domain>_<verb><Object> in the agents
# domain, one tag (agents), a summary, a security of the root's two schemes; x-kroker-permission
# EQUAL its inventory row's and a key of permissions:. Premise: the five operations.
def test_h18_each_of_the_five_declares_what_the_conventions_require() -> None:
    failures: list[str] = []
    found = _premise(failures, FIVE_ITEMS, len(FIVE_IDS))
    root_doc = load(_at(ROOT, OPENAPI))
    schemes = _scheme_names(root_doc.get("security"))
    rows = {row["operation_id"]: row for row in inventory_rows(ids=FIVE_IDS)}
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
        if named != schemes:
            failures.append(
                f"{label} names {sorted(named)}, the root's schemes are {sorted(schemes)}"
            )
        row = rows.get(str(oid))
        permission = op.get("x-kroker-permission")
        if row is None:
            failures.append(f"{label}: {oid!r} is not one of the five")
        elif permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, the inventory names "
                f"{row['permission']!r}"
            )
        if permission not in permissions:
            failures.append(f"{label}: {permission!r} is not a key of permissions:")
    for oid in FIVE_IDS:
        if oid not in seen:
            failures.append(f"{oid} is an inventory row of the five, and no operation declares it")
    assert failures == []


# H19 — D4: the marks of the five, each read from its operation against its inventory row. The
# Idempotency-Key is REQUIRED on install, start and post (the mark I) and on no other of the five;
# x-kroker-principal is person on install alone (the mark P); If-Match is on NONE of the five and no
# 412 is documented by any of them (no E row: the ruling of 384 read as the guard); x-kroker-parity,
# x-kroker-starts-work and x-kroker-editable are on NONE (the S of start kept as the hint's source,
# nothing added). Premise: the five operations.
def test_h19_the_marks_of_the_five_are_the_inventory_rows_and_carry_no_guard() -> None:
    failures: list[str] = []
    index = _index(_premise(failures, FIVE_ITEMS, len(FIVE_IDS)))
    for row in inventory_rows(ids=FIVE_IDS):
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
        idem = _header(op, "Idempotency-Key")
        if ("I" in marks) != (idem is not None):
            failures.append(f"{label}: Idempotency-Key is present={idem is not None}, mark I")
        elif idem is not None and idem.get("required") is not True:
            failures.append(f"{label}: Idempotency-Key is not a required parameter")
        if _header(op, "If-Match") is not None:
            failures.append(f"{label} takes If-Match, and no operation of the five does")
        if "412" in _responses(op):
            failures.append(f"{label} documents a 412, and no operation of the five does")
        for key in ("x-kroker-parity", "x-kroker-starts-work", "x-kroker-editable"):
            if key in op:
                failures.append(f"{label} carries {key}, and the five carry none")
    assert failures == []


# H20 — D4 (I): the idempotent rows of the five, install, start and post, take the Idempotency-Key
# as a required header and document a 409 whose body admits idempotency_mismatch. Premise: the
# rows of the five with the mark I.
def test_h20_the_idempotent_rows_of_the_five_take_the_key_and_document_a_conflict() -> None:
    failures: list[str] = []
    index = _index(_premise(failures, FIVE_ITEMS, len(FIVE_IDS)))
    rows = [row for row in inventory_rows(ids=FIVE_IDS) if "I" in row["marks"]]
    if not rows:
        failures.append("premise: the inventory names no row of the five with the mark I")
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


# H21 — D4 (P), D6: the person-only row of the five, install, documents the refusal: its 403 admits
# code: not_a_person (the lint's own guard, M26). Premise: the rows of the five with the mark P.
def test_h21_the_person_only_row_of_the_five_admits_no_other_principal() -> None:
    failures: list[str] = []
    index = _index(_premise(failures, FIVE_ITEMS, len(FIVE_IDS)))
    rows = [row for row in inventory_rows(ids=FIVE_IDS) if "P" in row["marks"]]
    if not rows:
        failures.append("premise: the inventory names no row of the five with the mark P")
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


# H22 — D4 (CSRF), CONVENTIONS.md:86-92: every unsafe operation of the five - install, start and
# post - admits csrf_rejected on its 403. Premise: the five's unsafe operations to walk.
def test_h22_every_unsafe_operation_of_the_five_admits_csrf_rejected() -> None:
    failures: list[str] = []
    found = _premise(failures, FIVE_ITEMS, len(FIVE_IDS))
    guarded = [(f"{method} {path}", op) for method, path, op in found if method in UNSAFE]
    if not guarded:
        failures.append("premise: no unsafe operation of the five to walk")
    for label, op in guarded:
        if not _admits(response(op, "403"), "csrf_rejected"):
            failures.append(f"{label} is unsafe, its 403 admits no csrf_rejected")
    assert failures == []


# H23 — D4 (401): every one of the five documents a 401; none carries security: [] or
# x-kroker-public. Premise: the five operations.
def test_h23_every_operation_of_the_five_documents_a_401_and_none_is_public() -> None:
    failures: list[str] = []
    for method, path, op in _premise(failures, FIVE_ITEMS, len(FIVE_IDS)):
        label = f"{method} {path}"
        if response(op, "401") is None:
            failures.append(f"{label} is authenticated and documents no 401")
        if op.get("security") == []:
            failures.append(f"{label} carries security: [], and the inventory names no public row")
        if "x-kroker-public" in op:
            failures.append(f"{label} carries x-kroker-public, and no row is public")
    assert failures == []


# H24 — D5: each permission the five declare is its inventory rows' and an oracle key: the counts
# per permission the five operations declare EQUAL the counts the five inventory rows name (READ
# from the rows, never typed); each is a key of permissions:, and harness.install is declared by
# install. Premise: the five operations.
def test_h24_each_permission_of_the_five_is_its_inventory_rows_and_an_oracle_key() -> None:
    failures: list[str] = []
    found = _premise(failures, FIVE_ITEMS, len(FIVE_IDS))
    rows = {(row["method"], row["path"]): row for row in inventory_rows(ids=FIVE_IDS)}
    oracle = _permissions()
    declared: dict[str, int] = {}
    for method, path, op in found:
        label = f"{method} {path}"
        permission = op.get("x-kroker-permission")
        if isinstance(permission, str):
            declared[permission] = declared.get(permission, 0) + 1
        row = rows.get((method, path))
        if row is None:
            failures.append(f"{label} has no inventory row of the five")
            continue
        if permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, the inventory names "
                f"{row['permission']!r}"
            )
        if permission not in oracle:
            failures.append(f"{label}: {permission!r} is not a key of permissions:")
    named: dict[str, int] = {}
    for row in rows.values():
        named[row["permission"]] = named.get(row["permission"], 0) + 1
    if declared != named:
        failures.append(f"the five declare {declared}, their inventory rows name {named}")
    if "harness.install" not in declared:
        failures.append("harness.install is declared by none of the five")
    assert failures == []
