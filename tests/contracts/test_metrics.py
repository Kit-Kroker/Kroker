"""The metrics domain's plane (T062, FR-RD-010 to FR-RD-014): the six operations.

This file holds the reader (D9) and the rows H01 to H06 of `.workspace/tmp/2026-12-08-p7-T062-
contract.md`, Part D. The reader names the six path items of `api/control-plane/paths/metrics.yaml`
(D2) and the six operationIds of the inventory's section `paths/metrics.yaml` of
`.specify/specs/027-p7-console/contracts/control-plane.md` (rows :232 to :237). H01 reads the six
items whole; H02 to H06 read the six operations. H07 to H13, on the documents, are in
`test_metrics_documents.py`, which takes this file's reader by name. A row that reads a document the
tree does not hold fails by an assertion naming it, never by an exception. The reader loads YAML
with `yaml.safe_load`, follows local `$ref`s, and runs no Node and no bundler.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "metrics.yaml"
PATH_FILES = ROOT / "api" / "control-plane" / "paths"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas" / "metrics"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "metrics"
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
DOMAIN = "metrics"
TAG = "metrics"
HEADING = "## `paths/metrics.yaml`"
ROW = "| metrics_"
ITEMS = 6
OPERATIONS = 6
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")

# The six path items of D2: the keys of the path file and the root's six $refs into it.
SIX = (
    "/metrics/kpis",
    "/metrics/closed-runs",
    "/metrics/run-time",
    "/metrics/by-source",
    "/metrics/chain-vs-swarm",
    "/metrics/decisions",
)
# The six operationIds of the inventory's rows, in the inventory's order.
SIX_IDS = (
    "metrics_getKpis",
    "metrics_getClosedRunsPerWeek",
    "metrics_getRunTime",
    "metrics_getBySource",
    "metrics_getChainVsSwarm",
    "metrics_getDecisionWaits",
)
# D2 and D8: `period` is REQUIRED on the five that take it - every operation but the closed runs.
PERIOD_IDS = frozenset(SIX_IDS) - {"metrics_getClosedRunsPerWeek"}
# FR-RD-010's three periods: a CLOSED enum (D2, D5).
PERIODS = frozenset({"7d", "30d", "90d"})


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
    """The key a one-segment JSON pointer names: `/~1metrics~1kpis` is `/metrics/kpis`."""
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
    root: Path = ROOT, domain: str = DOMAIN, items: tuple[str, ...] = SIX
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


def _six(failures: list[str]) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations of the six items, asserted to be six: a count other than six is a failure in
    the row's list (D9), never an exception."""
    found = operations()
    if len(found) != OPERATIONS:
        failures.append(
            f"premise: the six {DOMAIN} path items hold {len(found)} operations, "
            f"expected {OPERATIONS}"
        )
    return found


def _root_targets() -> set[str]:
    """The path keys the root's `$ref`s name in paths/metrics.yaml, decoded by ~1."""
    targets: set[str] = set()
    for item in load(_at(ROOT, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith("./paths/metrics.yaml#"):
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


def inventory_rows(root: Path = ROOT, ids: tuple[str, ...] = SIX_IDS) -> list[dict[str, Any]]:
    """The rows of `ids` in section `paths/metrics.yaml` of the inventory: SIX_IDS by default. Each
    row: operation_id, method, path (the text after the method, cut at its query), permission (cut
    at its parenthetical), marks (split on `, `), serves and cr."""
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


def _oid(operation: dict[str, Any]) -> str:
    """The operationId of an operation, as text."""
    return str(operation.get("operationId"))


def _permissions(root: Path = ROOT) -> set[str]:
    """The permission names of the oracle: the keys of `permissions:` in api/permissions.yaml."""
    return set(load(_at(root, PERMISSIONS)).get("permissions", {}))


def _declares_elsewhere(permission: str) -> bool:
    """Whether an operation of another path file declares `permission` (the finished planes)."""
    for path in sorted(PATH_FILES.glob("*.yaml")):
        if path.resolve() == PATHS.resolve():
            continue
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


def _params(op: dict[str, Any]) -> list[dict[str, Any]]:
    """The operation's parameters, each with its ref followed, as mappings."""
    found: list[dict[str, Any]] = []
    for parameter in op.get("parameters", []):
        resolved = deref(parameter, PATHS)
        if isinstance(resolved, dict):
            found.append(resolved)
    return found


def _header(operation: dict[str, Any], name: str) -> dict[str, Any] | None:
    """The header parameter `name` of the operation, its refs followed; None when absent."""
    for parameter in _params(operation):
        if parameter.get("in") == "header" and parameter.get("name") == name:
            return parameter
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
    """Every file under the metrics examples directory, in order; none when it is absent."""
    directory = _at(root, EXAMPLES)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


# H01 — D2, D8, M3, M4: the six items are FULL - each holds exactly its row's operation, none EMPTY;
# the six (operationId, METHOD, path) EQUAL the inventory's six rows, each on its row's path, every
# one a GET; the root's six $refs into the file EQUAL its keys; the file holds no other task's item.
# Premise: the six path items.
def test_h01_the_six_items_are_full_and_the_six_equal_the_inventory() -> None:
    failures: list[str] = []
    targets = _root_targets()
    path_file = load(_at(ROOT, PATHS))
    rows = inventory_rows()
    if not targets:
        failures.append("the root holds no $ref into paths/metrics.yaml")
    if targets != set(SIX):
        failures.append(f"the root's $refs name {sorted(targets)}, the six of D2 are {list(SIX)}")
    keys = {str(key) for key in path_file}
    if keys != set(SIX):
        failures.append(f"the path file's keys are {sorted(keys)}, the six of D2 are {list(SIX)}")
    for path in SIX:
        item = path_file.get(path)
        if not item:
            failures.append(f"{path} is EMPTY: the path file holds no operation at it")
            continue
        if not isinstance(item, dict) or {str(key) for key in item} != {"get"}:
            failures.append(f"{path} holds {item!r}, and its one operation is a GET alone")
    for method, path, operation in operations(root=ROOT, items=SIX):
        if not _oid(operation).startswith(f"{DOMAIN}_"):
            failures.append(f"{method} {path} holds {_oid(operation)!r}, not a {DOMAIN} operation")
    if len(rows) != OPERATIONS:
        failures.append(
            f"the inventory holds {len(rows)} rows of the domain, expected {OPERATIONS}"
        )
    for row in rows:
        if row["method"] != "GET":
            failures.append(f"{row['operation_id']} is {row['method']}, and every row is a GET")
    declared = _declared(path_file, SIX)
    named = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    for item in sorted(declared - named):
        failures.append(f"{item} is declared, and no inventory row names it")
    for item in sorted(named - declared):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    assert failures == []


# H02 — D3: each of the six: the operationId's shape, <domain>_<verb><Object>, in the metrics
# domain, and the inventory's six, none other; its one tag, metrics; a summary; its own security of
# the root's two schemes; x-kroker-permission EQUAL to its inventory row's and a key of permissions;
# a documented 4xx. Premise: the six operations.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    failures: list[str] = []
    found = _six(failures)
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
        if op.get("tags") != [TAG]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected [{TAG!r}]")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: no summary")
        named = _scheme_names(op.get("security"))
        if named != root_names:
            failures.append(
                f"{label} names {sorted(named)}, the root's schemes are {sorted(root_names)}"
            )
        row = rows.get(str(oid))
        permission = op.get("x-kroker-permission")
        if row is None:
            failures.append(f"{label}: {oid!r} is not one of the inventory's six")
        elif permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, the inventory names "
                f"{row['permission']!r}"
            )
        if permission not in permissions:
            failures.append(f"{label}: {permission!r} is not a key of permissions:")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label} documents no 4xx response")
    for oid in SIX_IDS:
        if oid not in seen:
            failures.append(f"{oid} is an inventory row, and no operation declares it")
    assert failures == []


# H03 — D4: NO marks on the six, each read from the operation against its row: no
# x-kroker-principal (P), no Idempotency-Key (I), no If-Match (E), no x-kroker-starts-work (S), no
# x-kroker-editable, no x-kroker-parity (par); no 403 on any; the six marks cells of the inventory
# EMPTY. Premise: the six operations.
def test_h03_the_six_carry_no_marks_and_no_parity() -> None:
    failures: list[str] = []
    try:
        found = _six(failures)
        for row in inventory_rows():
            if row["marks"]:
                failures.append(f"{row['operation_id']}: its marks cell holds {row['marks']}")
        for method, path, op in found:
            label = f"{method} {path}"
            if "x-kroker-principal" in op:
                failures.append(f"{label} carries x-kroker-principal, and no read is person-only")
            if _header(op, "Idempotency-Key") is not None:
                failures.append(f"{label} takes Idempotency-Key, and no read starts work")
            if _header(op, "If-Match") is not None:
                failures.append(f"{label} takes If-Match, and no read is editable")
            for key in ("x-kroker-starts-work", "x-kroker-editable", "x-kroker-parity"):
                if key in op:
                    failures.append(f"{label} carries {key}, and the six carry no such mark")
            if "403" in _responses(op):
                failures.append(f"{label} documents a 403, and every row is a broad read")
    except ValueError as exc:
        failures.append(f"a $ref of the metrics operations names no file: {exc}")
    assert failures == []


# H04 — D2, F-T62-3: the scope and the period. A REQUIRED query parameter project on ALL SIX, and
# no path parameter on any; period REQUIRED on the five that take it (the KPIs, the run time, by
# source, chain vs swarm, the decision waits), its schema an enum of exactly 7d, 30d, 90d; period on
# no other operation (the closed runs take none). Premise: the six operations.
def test_h04_the_scope_is_a_query_and_the_period_a_closed_three() -> None:
    failures: list[str] = []
    try:
        for method, path, op in _six(failures):
            label = f"{method} {path}"
            oid = _oid(op)
            params = _params(op)
            if "{" in path or any(param.get("in") == "path" for param in params):
                failures.append(f"{label} holds a path parameter, and none of the six has one")
            project = [param for param in params if param.get("name") == "project"]
            if len(project) != 1 or project[0].get("in") != "query":
                failures.append(f"{oid}: project is not one query parameter")
            elif project[0].get("required") is not True:
                failures.append(f"{oid}: project is not REQUIRED")
            period = [param for param in params if param.get("name") == "period"]
            if oid not in PERIOD_IDS:
                if period:
                    failures.append(f"{oid} holds a period parameter, and it takes none")
                continue
            if len(period) != 1 or period[0].get("in") != "query":
                failures.append(f"{oid}: period is not one query parameter")
                continue
            if period[0].get("required") is not True:
                failures.append(f"{oid}: period is not REQUIRED")
            schema = deref(period[0].get("schema"), PATHS)
            values = schema.get("enum") if isinstance(schema, dict) else None
            if not isinstance(values, list) or set(values) != PERIODS or len(values) != 3:
                failures.append(f"{oid}: period's schema is not an enum of 7d, 30d, 90d")
    except ValueError as exc:
        failures.append(f"a $ref of the metrics operations names no file: {exc}")
    assert failures == []


# H05 — D3, D6: every one of the six documents a 401, and none is public: no security: [] and no
# x-kroker-public. Premise: the six operations.
def test_h05_every_operation_documents_a_401_and_none_is_public() -> None:
    failures: list[str] = []
    try:
        for method, path, op in _six(failures):
            label = f"{method} {path}"
            if response(op, "401") is None:
                failures.append(f"{label} is authenticated and documents no 401")
            if op.get("security") == []:
                failures.append(f"{label} carries security: [], and no row is public")
            if "x-kroker-public" in op:
                failures.append(f"{label} carries x-kroker-public, and no row is public")
    except ValueError as exc:
        failures.append(f"a $ref of the metrics operations names no file: {exc}")
    assert failures == []


# H06 — D5, M6, M9: the permission is its inventory rows' and an oracle key. project.read on the
# six rows, the count READ from the inventory's rows (never typed); every operation declares the
# same permission in the same number; it is a key of permissions:; and an operation of another path
# file already declares it - the finished planes' - so this task declares none new. Premise: the six
# operations.
def test_h06_the_permission_is_its_rows_and_an_oracle_key() -> None:
    failures: list[str] = []
    found = _six(failures)
    rows = inventory_rows()
    named: Counter[str] = Counter(row["permission"] for row in rows)
    declared: Counter[str] = Counter(str(op.get("x-kroker-permission")) for _, _, op in found)
    if set(named) != {"project.read"}:
        failures.append(
            f"the inventory's rows name {sorted(named)}, the one permission project.read"
        )
    if named != declared:
        failures.append(f"the rows name {dict(named)}, the operations declare {dict(declared)}")
    if named["project.read"] != len(rows) or sum(declared.values()) != named["project.read"]:
        failures.append("project.read is not on every row and every operation")
    if "project.read" not in _permissions():
        failures.append("project.read is not a key of permissions:")
    if not _declares_elsewhere("project.read"):
        failures.append(
            "no operation of another path file declares project.read, the finished form"
        )
    assert failures == []
