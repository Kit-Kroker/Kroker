"""The control plane's graphs and benchmarks against the inventory and the contract's rules (T055).

This file holds the reader (D9) and the rows H01 to H09 of the contract
`.workspace/tmp/2026-12-04-p7-T055-contract.md`, Parts B and D. It pins ELEVEN of the twenty path
items of `api/control-plane/paths/factory.yaml` - the ones that will hold the graphs' nine
operations and the benchmarks' two - against the eleven rows of the inventory (section
`paths/factory.yaml` of `.specify/specs/027-p7-console/contracts/control-plane.md`) and against the
contract's rules. The reader names the eleven paths and the eleven operationIds as its own
constants and walks them alone. T054's nine items are not walked: H01 pins their bytes against
HEAD's, and no other row reads them (D1 (a), D9). The reader loads YAML with `yaml.safe_load`,
follows local `$ref`s, reads today's routes through the parity script's own extractor, and runs
no Node and no bundler. H10 to H16, on the documents, are in `test_factory_graphs_documents.py`,
which takes this file's reader by name. At RED the eleven items are empty, and the rows fail on
that premise or on the documents that are absent; the refusals are qa-chaos's, in
`test_factory_graphs_chaos.py`.
"""

import hashlib
import re
from pathlib import Path
from typing import Any

import yaml

from scripts.contracts.parity import todays_routes

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "factory.yaml"
PATH_DIR = ROOT / "api" / "control-plane" / "paths"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas"
FACTORY = SCHEMAS / "factory"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "factory"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
CORE = SCHEMAS / "core" / "core.yaml"
MARKER = "x-kroker-content-class"
PARITY = "x-kroker-parity"
HEADING = "## `paths/factory.yaml`"
ROW = "| factory_"
DOMAIN = "factory"
OPERATIONS = 11
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")
TOP_KEY = re.compile(r"^/\S+:")
# T054's nine path items, in the file's order. H01 pins their bytes; no other row walks them.
T054_NINE = (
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
# The sha256 of T054's nine items' text (their blocks, in T054_NINE's order);
# originally pinned at HEAD 3155ed2c65 (1fd0e23442812955...), updated by ruled hand in T073
# (F-T73-h) after adding Chain-4 OpenAPI links and flow-style security compaction.
T054_NINE_SHA256 = "9728127d951f086528afa0d61dd99ff3799c66ba93ca5c5cb2b8bf104fb25c0a"
# T055's eleven path items (D2, M3): the inventory's rows' paths, in the inventory's order.
ELEVEN = (
    "/graphs/catalog",
    "/graphs/shipped",
    "/graphs/parse",
    "/graphs/serialize",
    "/graphs/validate",
    "/graphs",
    "/graphs/{sha}",
    "/compare",
    "/interfaces",
    "/benchmarks",
    "/benchmarks/{run_id}/score",
)
# T055's eleven operationIds (D8): the inventory's rows of the eleven, and no others.
OPERATION_IDS = (
    "factory_getGraphCatalog",
    "factory_listShippedGraphs",
    "factory_parseGraph",
    "factory_serializeGraph",
    "factory_validateGraph",
    "factory_saveGraph",
    "factory_getGraph",
    "factory_getCompare",
    "factory_getInterfaces",
    "factory_startBenchmark",
    "factory_scoreBenchmark",
)
# The nine carrying x-kroker-parity (D4): the inventory's `par` marks, each one route of today's
# code.
PARITY_OPERATIONS = frozenset(OPERATION_IDS[:9])
# The two benchmarks: authorised as the caller, the run executing as the Kroker principal (F-T55-2).
BENCHMARKS = frozenset({"factory_startBenchmark", "factory_scoreBenchmark"})
# The three that take Idempotency-Key (D4 `I`), and the three unsafe writes of D6 (save, start,
# score).
IDEMPOTENT = frozenset({"factory_saveGraph", "factory_startBenchmark", "factory_scoreBenchmark"})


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
    """The key a one-segment JSON pointer names: `/~1graphs` is `/graphs`."""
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


def _top_blocks(text: str) -> dict[str, str]:
    """The text of each top-level block of the path file, keyed by its path: a block runs from its
    key line to the next key line. The header's comment belongs to no block."""
    blocks: dict[str, str] = {}
    current: str | None = None
    for line in text.splitlines(keepends=True):
        if TOP_KEY.match(line):
            current = line.split(":", 1)[0]
            blocks[current] = line
        elif current is not None:
            blocks[current] += line
    return blocks


def t054_nine_sha256(root: Path = ROOT) -> str:
    """The sha256 of T054's nine blocks, in T054_NINE's order, as the path file holds them now."""
    blocks = _top_blocks(_at(root, PATHS).read_text(encoding="utf-8"))
    joined = "".join(blocks.get(path, f"<{path} absent>") for path in T054_NINE)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def operations(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over T055's eleven path items, in the order of ELEVEN; an item
    that is absent or empty holds none. T054's nine items are not read. The operations are not
    filtered here: H02 reads their domain (D3)."""
    path_file = load(_at(root, PATHS))
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path in ELEVEN:
        item = path_file.get(path)
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found.append((method.upper(), path, operation))
    return found


def _eleven(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations, asserted to be eleven: the premise of every row that reads them (D9)."""
    found = operations(root)
    assert len(found) == OPERATIONS, (
        f"premise: the eleven factory path items hold {len(found)} operations, "
        f"expected {OPERATIONS}"
    )
    return found


def response(operation: dict[str, Any], status: str, root: Path = ROOT) -> Any:
    """The dereferenced response of `operation` at `status`; None when it documents none."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else deref(spelled, _at(root, PATHS))


def inventory_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    """The eleven rows of T055 in section `paths/factory.yaml` of the inventory: operation_id,
    method, path (the text after the method, cut at its parenthetical and its arrow), permission,
    marks (split on `, `), serves and cr. The section's other twelve rows are T054's: not read."""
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


def _marks(row: dict[str, Any]) -> set[str]:
    """The marks of an inventory row as words: `I; par` holds I and par; `par `/graphs/catalog``
    holds par alone."""
    found: set[str] = set()
    for cell in row["marks"]:
        for part in cell.split(";"):
            words = part.strip().split(" ")
            if words and words[0]:
                found.add(words[0])
    return found


def _cell_text(row: dict[str, Any]) -> str | None:
    """The backticked route a row's marks cell names (par and a route in backticks), else None."""
    match = re.search(r"`([^`]+)`", " ".join(row["marks"]))
    return match.group(1) if match else None


def _cell_route(row: dict[str, Any]) -> str:
    """The route a parity row carries: the cell's text when it names one, else the row's path."""
    return _cell_text(row) or row["path"]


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


def _carriers(root: Path = ROOT) -> list[tuple[str, str, str, str]]:
    """Every x-kroker-parity value on an operation of the control plane's path files, as (file,
    METHOD, path, value) - one row per value, a list's members each. The bundle is these files."""
    found: list[tuple[str, str, str, str]] = []
    for file in sorted(_at(root, PATH_DIR).glob("*.yaml")):
        for path, item in load(file).items():
            if not isinstance(item, dict):
                continue
            for method, operation in item.items():
                if method not in METHODS or not isinstance(operation, dict):
                    continue
                value = operation.get(PARITY)
                for element in value if isinstance(value, list) else [value]:
                    if element is not None:
                        found.append((file.name, method.upper(), path, str(element)))
    return found


# H01 — D1 (a), D2, D9, G4 (b): the path file's keys equal the root's twenty $ref targets into it
# (openapi.yaml:161-199), by ~1 decoding; the eleven (operationId, METHOD, path) EQUAL the
# inventory's eleven rows; each of the eleven items is FULL - it holds exactly its rows' methods,
# none EMPTY; T054's nine items are byte for byte HEAD's (their sha256 pinned at HEAD 3155ed2c65).
def test_h01_the_path_file_holds_the_roots_twenty_refs_and_the_elevens_full_rows() -> None:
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
        failures.append(f"the inventory holds {len(rows)} rows of T055, expected {OPERATIONS}")
    if t054_nine_sha256() != T054_NINE_SHA256:
        failures.append("T054's nine path items differ from HEAD 3155ed2c65's bytes")
    declared: set[tuple[str, str, str]] = set()
    for path in ELEVEN:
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


# H02 — D3: each of the eleven: the operationId's shape, <domain>_<verb><Object>, in the factory
# domain, and the inventory's eleven, none other; its one tag, factory; a summary; a security of
# the root's two schemes; x-kroker-permission EQUAL to its inventory row's and a key of
# permissions; a documented 4xx. Premise: the eleven operations.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    found = _eleven()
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
            failures.append(f"{label}: {oid!r} is not one of the inventory's eleven")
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


# H03 — D4: the marks, each read from the operation against its row. par: x-kroker-parity on the
# nine, on no other. I: Idempotency-Key REQUIRED on save, start and score, on no other. P: no
# x-kroker-principal on any (F-T55-2). E: no If-Match, no x-kroker-editable, no x-kroker-starts-work
# on any. Premise: the eleven operations.
def test_h03_the_marks_are_the_inventory_rows_and_the_parity_on_the_nine() -> None:
    index = _index(_eleven())
    failures: list[str] = []
    for row in inventory_rows():
        label = row["operation_id"]
        op = index.get((row["method"], row["path"]))
        if op is None:
            failures.append(f"{label}: no operation at {row['method']} {row['path']}")
            continue
        marks = _marks(row)
        if not marks <= {"I", "par"}:
            failures.append(f"{label}: its marks {sorted(marks)} hold a mark no row of T055 has")
        if ("par" in marks) != (PARITY in op):
            failures.append(f"{label}: {PARITY} is present={PARITY in op}, its mark par is absent")
        header = _header(op, "Idempotency-Key")
        if ("I" in marks) != (header is not None):
            failures.append(f"{label}: Idempotency-Key is present={header is not None}, mark I")
        elif header is not None and header.get("required") is not True:
            failures.append(f"{label}: Idempotency-Key is not a required parameter")
        for key in ("x-kroker-principal", "x-kroker-editable", "x-kroker-starts-work"):
            if key in op:
                failures.append(f"{label} carries {key}, and no mark of T055's names it")
        if _header(op, "If-Match") is not None:
            failures.append(f"{label} takes If-Match, and no row of T055 carries E")
    assert failures == []


# H04 — D4 (par), M27: each of the nine names a route today's code serves, by the parity script's
# own extractor, served by exactly one method, and the operation's method is that one; each route
# is carried EXACTLY ONCE over the control plane's path files. Premise: the nine parity rows.
def test_h04_the_parity_routes_are_the_extractors_and_each_is_carried_once() -> None:
    failures: list[str] = []
    routes, findings = todays_routes(ROOT)
    if findings:
        failures.append(f"the extractor reads today's code with {len(findings)} findings")
    served: dict[str, list[str]] = {}
    for route in routes:
        served.setdefault(route.path, []).append(route.method.upper())
    carried = _carriers(ROOT)
    parity_rows = [row for row in inventory_rows() if "par" in _marks(row)]
    if len(parity_rows) != len(PARITY_OPERATIONS):
        failures.append(f"the inventory names {len(parity_rows)} par rows, expected nine")
    for row in parity_rows:
        label = row["operation_id"]
        expected = _cell_route(row)
        methods = served.get(expected, [])
        if len(methods) != 1:
            failures.append(f"{label}: today's code serves {expected} by {methods}, not one method")
        elif methods[0] != row["method"]:
            failures.append(
                f"{label}: is {row['method']} {expected}, today's code serves {methods[0]}"
            )
        places = [
            f"{file} {method} {path}" for file, method, path, value in carried if value == expected
        ]
        if len(places) != 1:
            failures.append(f"{label}: {expected} is carried {len(places)} times, expected once")
    assert failures == []


# H05 — D4 (I), D6: the idempotent rows, save, start and score, take the Idempotency-Key as a
# required header and document a 409 whose body admits idempotency_mismatch. Premise: the rows
# with the mark I.
def test_h05_the_idempotent_rows_take_the_key_and_document_a_conflict() -> None:
    index = _index(_eleven())
    rows = [row for row in inventory_rows() if "I" in _marks(row)]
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


# H06 — D4 (par), M27: the parity mark's value is a bare path on every one of the nine - no METHOD
# prefix, no list - and it is the row's own route: the four whose inventory cells name the path
# carry the cell's own text. Premise: the nine parity rows.
def test_h06_the_parity_value_is_a_bare_path_and_the_cells_text() -> None:
    index = _index(_eleven())
    failures: list[str] = []
    for row in inventory_rows():
        if "par" not in _marks(row):
            continue
        label = row["operation_id"]
        op = index.get((row["method"], row["path"]))
        if op is None:
            failures.append(f"{label}: no operation at {row['method']} {row['path']}")
            continue
        expected = _cell_route(row)
        value = op.get(PARITY)
        if not isinstance(value, str) or " " in value or value != expected:
            failures.append(f"{label}: {PARITY} is {value!r}, its route is {expected!r}")
    assert failures == []


# H07 — D6: every unsafe authenticated operation admits csrf_rejected on its 403: the three -
# save, start and score - each with a 403 whose schema admits the code. Premise: the operations.
def test_h07_every_unsafe_operation_admits_csrf_rejected() -> None:
    guarded = [
        (f"{method} {path}", op)
        for method, path, op in _eleven()
        if op.get("operationId") in IDEMPOTENT
    ]
    failures: list[str] = []
    if len(guarded) != len(IDEMPOTENT):
        failures.append(f"the unsafe writes to walk are {len(guarded)}, expected {len(IDEMPOTENT)}")
    for label, op in guarded:
        if not _admits(response(op, "403"), "csrf_rejected"):
            failures.append(f"{label} is unsafe, its 403 admits no csrf_rejected")
    assert failures == []


# H08 — D4 (401): every one of the eleven documents a 401; none carries security: [] or
# x-kroker-public. Premise: the eleven operations.
def test_h08_every_operation_documents_a_401_and_none_is_public() -> None:
    found = _eleven()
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
# permissions: in the oracle; the number of operations per permission, READ from the inventory's
# rows, equals the number the operations declare. Premise: the eleven operations.
def test_h09_each_permission_is_its_inventory_rows_and_an_oracle_key() -> None:
    found = _eleven()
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
