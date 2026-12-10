"""The data plane's Brain (T064): the reader over the tag `brain`, and the rows H01 to H06 of
`.workspace/tmp/2026-12-09-p7-T064-contract.md`, Part D.

The reader walks the TEN operations of the inventory's Brain rows on their NINE path items in
`api/data-plane/paths/brain.yaml`, reached from the root's `$ref` rows. It takes the generic
helpers of `tests/contracts/test_data_plane.py` by name, and retypes the one walk that is this
tag's own (`brain_operations`): T063's `operations` walks its five tags and not this one.
`test_brain_documents.py` takes this module's names by name. A row that needs a file the tree
does not hold fails by an assertion naming it, never by an exception.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

from tests.contracts.test_data_plane import (
    METHODS,
    OPERATION_ID,
    _code_values,
    _header,
    _locate,
    _marks,
    _nodes,
    _oid,
    _params,
    _permissions,
    _rel,
    _responses,
    _schema,
    _scheme_names,
    deref,
    free_text,
    load,
    response,
)

__all__ = [
    "CORE",
    "EXAMPLES",
    "INVENTORY",
    "ITEMS",
    "OPERATIONS",
    "PATH_FILE",
    "ROOT",
    "SCHEMAS",
    "TAG",
    "brain_items",
    "_code_values",
    "_header",
    "_locate",
    "_nodes",
    "_oid",
    "_params",
    "_rel",
    "_responses",
    "_schema",
    "brain_operations",
    "deref",
    "free_text",
    "inventory_rows",
    "load",
    "response",
]

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "api" / "data-plane"
OPENAPI = DATA / "openapi.yaml"
PATH_FILE = DATA / "paths" / "brain.yaml"
SCHEMAS = DATA / "components" / "schemas" / "brain"
EXAMPLES = ROOT / "api" / "examples" / "data-plane" / "brain"
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
INVENTORY = (
    ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "data-plane-ingest-gateway.md"
)
HEADING = "## Data-plane gateway ("
TAG = "brain"
ITEMS = 9
OPERATIONS = 10
ROW_PREFIX = re.compile(r"^\| brain_")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
PATH_PARAMETER = re.compile(r"\{[^}]+\}")
PATH_PARAMETERS_OF_ITEMS = 7


def _split(line: str) -> list[str]:
    """The cells of an inventory row: split on the unescaped pipes; `\\|` is a pipe in a cell."""
    cells = [cell.strip() for cell in UNESCAPED_PIPE.split(line.strip().strip("|"))]
    return [cell.replace("\\|", "|") for cell in cells]


def inventory_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    """The Brain's rows of the inventory's section `Data-plane gateway (`: operation_id, method,
    path (cut at its query and its parenthetical), query (the names after `?`), permission, marks
    (the letters of the cell's marks column) and serves. The other tasks' rows are not walked."""
    path = root / INVENTORY.relative_to(ROOT)
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith(HEADING)]
    if not starts:
        return []
    rows: list[dict[str, Any]] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## "):
            break
        if not ROW_PREFIX.match(line):
            continue
        cells = _split(line)
        cells += [""] * (6 - len(cells))
        method, _, route = cells[1].partition(" ")
        route_path, _, query = route.partition("?")
        rows.append(
            {
                "operation_id": cells[0],
                "method": method,
                "path": route_path.split(" (")[0].strip(),
                "query": [name for name in query.split(" (")[0].split("&") if name],
                "permission": cells[2],
                "marks": _marks(cells[3]),
                "serves": cells[4],
            }
        )
    return rows


def _openapi(root: Path) -> dict[str, Any]:
    """The root document, as a mapping; {} when the tree does not hold it."""
    path = root / OPENAPI.relative_to(ROOT)
    return load(path) if path.is_file() else {}


def _root_refs(root: Path = ROOT) -> list[tuple[str, str]]:
    """(the root's path key, the `$ref` pointer) of each root path item `$ref`ing the Brain's
    path file, in the root's order."""
    path_file = (root / PATH_FILE.relative_to(ROOT)).resolve()
    base = root / OPENAPI.relative_to(ROOT)
    refs: list[tuple[str, str]] = []
    paths = _openapi(root).get("paths", {})
    for key, item in (paths if isinstance(paths, dict) else {}).items():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if not isinstance(ref, str):
            continue
        name, _, pointer = ref.partition("#")
        if (base.parent / name).resolve() == path_file:
            refs.append((str(key), pointer))
    return refs


def brain_items(root: Path = ROOT) -> list[tuple[str, dict[str, Any]]]:
    """(path, path item) of each path item of the Brain's path file; [] when the file is absent."""
    path = root / PATH_FILE.relative_to(ROOT)
    if not path.is_file():
        return []
    document = load(path)
    return [(str(key), item) for key, item in document.items() if isinstance(item, dict)]


def brain_operations(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any], Path]]:
    """(METHOD, path, operation, the path file) of every operation the Brain's path file holds."""
    path = root / PATH_FILE.relative_to(ROOT)
    found: list[tuple[str, str, dict[str, Any], Path]] = []
    for route, item in brain_items(root):
        for method, operation in item.items():
            if str(method).lower() in METHODS and isinstance(operation, dict):
                found.append((str(method).upper(), route, operation, path))
    return found


def _decode(pointer: str) -> str:
    """The path key a one-segment JSON pointer names: `~1brain~1x` is `/brain/x`."""
    return pointer.removeprefix("/").replace("~1", "/").replace("~0", "~")


# H01 — D1 (a), D2, M3, M4: the root's nine `$ref` rows name the Brain's path file, each decoded
# to its own key; the Brain's NINE path items are FULL (none EMPTY); the TEN (operationId, METHOD,
# path) of the operations EQUAL the inventory's ten rows, each on its row's path and method (GET
# five, PUT one, POST four - the document's path holding two). Premise: the ten operations.
def test_h01_the_nine_items_are_full_and_the_ten_equal_the_inventory() -> None:
    failures: list[str] = []
    operations = brain_operations()
    if not operations:
        failures.append("premise: the Brain's path file holds no operation, expected 10")
    if not PATH_FILE.is_file():
        failures.append(
            f"{_rel(PATH_FILE)} is absent: the Brain's nine path items stand on no file"
        )
    refs = _root_refs()
    if len(refs) != ITEMS:
        failures.append(f"the root holds {len(refs)} $ref rows into the Brain, expected {ITEMS}")
    for key, pointer in refs:
        if _decode(pointer) != key:
            failures.append(f"the root's {key} points at {pointer!r}, not at its own item")
    for route, item in brain_items():
        if not any(str(method).lower() in METHODS for method in item):
            failures.append(f"{route} is EMPTY: it holds no operation")
    rows = inventory_rows()
    if len(rows) != OPERATIONS:
        failures.append(f"the inventory's Brain rows number {len(rows)}, expected {OPERATIONS}")
    expected = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    held = {(_oid(op), method, route) for method, route, op, _ in operations}
    for entry in sorted(expected - held):
        failures.append(f"{' '.join(entry[1:])} is an inventory row, and no operation carries it")
    for entry in sorted(held - expected):
        failures.append(f"{' '.join(entry[1:])} is an operation, and no inventory row names it")
    assert failures == []


# H02 — D3 whole, on each of the ten: the operationId's shape (the lint's form, the Brain's own
# tag first), ONE tag (`brain`), a summary, a `security` of the root's ONE scheme (`gatewayJwt`),
# `x-kroker-permission` EQUAL to its inventory row's and a key of `permissions:`, and a documented
# 4xx. Premise: the ten operations.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    failures: list[str] = []
    operations = brain_operations()
    if not operations:
        failures.append("premise: the Brain's path file holds no operation, expected 10")
    rows = {row["operation_id"]: row for row in inventory_rows()}
    registered = _permissions()
    root_security = _openapi(ROOT).get("security")
    for _, route, op, _ in operations:
        oid = _oid(op)
        label = f"{oid} at {route}"
        if not OPERATION_ID.match(oid) or not oid.startswith(f"{TAG}_"):
            failures.append(f"{label}: its operationId is not the shape <tag>_<verb><Object>")
        if op.get("tags") != [TAG]:
            failures.append(f"{label}: its tags are {op.get('tags')}, expected ['{TAG}']")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: it has no summary")
        security = op["security"] if "security" in op else root_security
        if _scheme_names(security) != {"gatewayJwt"}:
            failures.append(f"{label}: its security names {sorted(_scheme_names(security))}")
        row = rows.get(oid)
        if row is None:
            failures.append(f"{label}: no inventory row names it")
        elif op.get("x-kroker-permission") != row["permission"]:
            failures.append(
                f"{label}: its permission is {op.get('x-kroker-permission')}, "
                f"its row says {row['permission']}"
            )
        if op.get("x-kroker-permission") not in registered:
            failures.append(f"{label}: its permission is not a key of permissions:")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label}: it documents no 4xx")
    assert failures == []


# H03 — D4: the marks, each read from the operation against its row: the `P` on the five person
# writes alone (`x-kroker-principal: person`), the `I` on the four posts (an `Idempotency-Key`
# header), the `E` on the update alone (`x-kroker-editable` with an `If-Match` header), no `S` (no
# `x-kroker-starts-work`), no `par` (no `x-kroker-parity`); each operation's marks EQUAL its row's
# marks, and the five unmarked rows carry none. Premise: the ten operations.
def test_h03_the_marks_are_the_cells_own_and_no_other() -> None:
    failures: list[str] = []
    operations = brain_operations()
    if not operations:
        failures.append("premise: the Brain's path file holds no operation, expected 10")
    rows = {row["operation_id"]: row for row in inventory_rows()}
    for _, route, op, base in operations:
        oid = _oid(op)
        label = f"{oid} at {route}"
        derived: set[str] = set()
        if op.get("x-kroker-principal") == "person":
            derived.add("P")
        if _header(op, "Idempotency-Key", base) is not None:
            derived.add("I")
        if op.get("x-kroker-editable") is True and _header(op, "If-Match", base) is not None:
            derived.add("E")
        if "x-kroker-starts-work" in op:
            derived.add("S")
        if "x-kroker-parity" in op:
            derived.add("par")
        row = rows.get(oid)
        if row is None:
            failures.append(f"{label}: no inventory row names it")
            continue
        if derived != set(row["marks"]):
            failures.append(
                f"{label}: its row's marks are {sorted(row['marks'])}, "
                f"the operation carries {sorted(derived)}"
            )
    assert failures == []


# H04 — D2: the paths and the queries. SEVEN of the nine path items carry a path parameter; each
# operation's path parameters are the placeholders its path spells, by name; each operation's
# query parameters are the names its inventory row spells, each REQUIRED, and the rows naming
# none carry no query; the `project` parameter of the two rows that name it is a `$ref`
# (T062's cut, T063's landed read shape). Premise: the ten operations.
def test_h04_the_paths_and_queries_are_the_inventorys() -> None:
    failures: list[str] = []
    operations = brain_operations()
    if not operations:
        failures.append("premise: the Brain's path file holds no operation, expected 10")
    rows = {row["operation_id"]: row for row in inventory_rows()}
    with_parameter = {route for _, route, _, _ in operations if PATH_PARAMETER.search(route)}
    if len(with_parameter) != PATH_PARAMETERS_OF_ITEMS:
        failures.append(
            f"{len(with_parameter)} of the nine path items carry a path parameter, "
            f"expected {PATH_PARAMETERS_OF_ITEMS}"
        )
    for _, route, op, base in operations:
        oid = _oid(op)
        label = f"{oid} at {route}"
        named = {name for name in PATH_PARAMETER.findall(route)}
        declared = [param for param in _params(op, base) if param.get("in") == "path"]
        declared_names = {str(param.get("name")) for param in declared}
        if {name.strip("{}") for name in named} != declared_names:
            failures.append(
                f"{label}: its path spells {sorted(named)}, its parameters name "
                f"{sorted(declared_names)}"
            )
        row = rows.get(oid)
        if row is None:
            failures.append(f"{label}: no inventory row names it")
            continue
        query = [param for param in _params(op, base) if param.get("in") == "query"]
        query_names = {str(param.get("name")) for param in query}
        if query_names != set(row["query"]):
            failures.append(
                f"{label}: its query names {sorted(query_names)}, its row names "
                f"{sorted(row['query'])}"
            )
        for param in query:
            if param.get("required") is not True:
                failures.append(f"{label}: query {param.get('name')} is not REQUIRED")
        for raw in op.get("parameters", []):
            resolved = deref(raw, base)
            if isinstance(resolved, dict) and resolved.get("name") == "project":
                if not isinstance(raw, dict) or "$ref" in raw:
                    failures.append(
                        f"{label}: its project parameter is not an inline Parameter Object"
                    )
                    continue
                schema = raw.get("schema")
                ref = schema.get("$ref") if isinstance(schema, dict) else None
                owner = "projects/Project.yaml#/Project/properties/id"
                if not (isinstance(ref, str) and ref.endswith(owner)):
                    failures.append(f"{label}: its project parameter's schema holds no $ref to it")
    assert failures == []


# H05 — D6: every operation documents a 401 and none is public: ten 401s; no `security: []` on any
# operation; no `x-kroker-public` on any. Premise: the ten operations.
def test_h05_every_operation_documents_a_401_and_none_is_public() -> None:
    failures: list[str] = []
    operations = brain_operations()
    if not operations:
        failures.append("premise: the Brain's path file holds no operation, expected 10")
    for _, route, op, _ in operations:
        label = f"{_oid(op)} at {route}"
        if "401" not in _responses(op):
            failures.append(f"{label} documents no 401")
        if op.get("security") == []:
            failures.append(f"{label} is public: its security is []")
        if "x-kroker-public" in op:
            failures.append(f"{label} carries x-kroker-public")
    assert failures == []


# H06 — D5: the permission is its inventory rows' and an oracle key. The rows' permission counts
# (READ from the inventory, never typed) EQUAL the counts the operations declare; every permission
# a row names is a key of `permissions:`; the three Brain keys are among the 4 undeclared today,
# and this task declares them. Premise: the inventory's Brain rows.
def test_h06_the_permissions_are_the_rows_and_oracle_keys() -> None:
    failures: list[str] = []
    rows = inventory_rows()
    if not rows:
        failures.append("premise: the inventory holds no Brain row, expected 10")
    wanted = Counter(row["permission"] for row in rows)
    operations = brain_operations()
    if not operations:
        failures.append("premise: the Brain's path file holds no operation, expected 10")
    declared = Counter(str(op.get("x-kroker-permission")) for _, _, op, _ in operations)
    if wanted != declared:
        failures.append(
            f"the rows name {dict(sorted(wanted.items()))}, the operations declare "
            f"{dict(sorted(declared.items()))}"
        )
    registered = _permissions()
    for permission in sorted(set(wanted)):
        if permission not in registered:
            failures.append(f"{permission} is named by a row and is no key of permissions:")
    assert failures == []
