"""The data plane's Lab reads (T065): the reader over the tag `lab`, and the rows H01 to H06 of
`.workspace/tmp/2026-12-10-p7-T065-contract.md`, Part D.

The reader walks the SEVEN operations of the inventory's Lab rows on their SEVEN path items in
`api/data-plane/paths/lab.yaml`, reached from the root's `$ref` rows. It takes the generic helpers
of `tests/contracts/test_data_plane.py` by name, and retypes the one walk that is this tag's own
(`lab_operations`): T063's `operations` walks its five path files and not this one.
`test_lab_reads_documents.py` takes this module's names by name. A row that needs a file the tree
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
    "_code_values",
    "_header",
    "_locate",
    "_nodes",
    "_oid",
    "_params",
    "_rel",
    "_responses",
    "_schema",
    "deref",
    "free_text",
    "inventory_rows",
    "lab_items",
    "lab_operations",
    "load",
    "response",
]

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "api" / "data-plane"
OPENAPI = DATA / "openapi.yaml"
PATH_FILE = DATA / "paths" / "lab.yaml"
SCHEMAS = DATA / "components" / "schemas" / "lab"
EXAMPLES = ROOT / "api" / "examples" / "data-plane" / "lab"
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
INVENTORY = (
    ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "data-plane-ingest-gateway.md"
)
HEADING = "## Data-plane gateway ("
TAG = "lab"
ITEMS = 7
OPERATIONS = 7
ROW_PREFIX = re.compile(r"^\| lab_")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
PATH_PARAMETER = re.compile(r"\{[^}]+\}")
PATH_PARAMETERS_OF_ITEMS = 1


def _split(line: str) -> list[str]:
    """The cells of an inventory row: split on the unescaped pipes; `\\|` is a pipe in a cell."""
    cells = [cell.strip() for cell in UNESCAPED_PIPE.split(line.strip().strip("|"))]
    return [cell.replace("\\|", "|") for cell in cells]


def inventory_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    """The Lab's rows of the inventory's section `Data-plane gateway (`: operation_id, method,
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
    """(the root's path key, the `$ref` pointer) of each root path item `$ref`ing the Lab's path
    file, in the root's order."""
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


def lab_items(root: Path = ROOT) -> list[tuple[str, dict[str, Any]]]:
    """(path, path item) of each path item of the Lab's path file; [] when the file is absent."""
    path = root / PATH_FILE.relative_to(ROOT)
    if not path.is_file():
        return []
    document = load(path)
    return [(str(key), item) for key, item in document.items() if isinstance(item, dict)]


def lab_operations(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any], Path]]:
    """(METHOD, path, operation, the path file) of every operation the Lab's path file holds."""
    path = root / PATH_FILE.relative_to(ROOT)
    found: list[tuple[str, str, dict[str, Any], Path]] = []
    for route, item in lab_items(root):
        for method, operation in item.items():
            if str(method).lower() in METHODS and isinstance(operation, dict):
                found.append((str(method).upper(), route, operation, path))
    return found


def _decode(pointer: str) -> str:
    """The path key a one-segment JSON pointer names: `~1lab~1x` is `/lab/x`."""
    return pointer.removeprefix("/").replace("~1", "/").replace("~0", "~")


# H01 — D1 (a), D2, M3, M4: the root's seven `$ref` rows name the Lab's path file, each decoded to
# its own key; the Lab's SEVEN path items are FULL (none EMPTY); the SEVEN (operationId, METHOD,
# path) of the operations EQUAL the inventory's seven rows, each on its row's path and method (GET
# seven - one row a path). Premise: the seven operations.
def test_h01_the_seven_items_are_full_and_the_seven_equal_the_inventory() -> None:
    failures: list[str] = []
    operations = lab_operations()
    if not operations:
        failures.append("premise: the Lab's path file holds no operation, expected 7")
    if not PATH_FILE.is_file():
        failures.append(f"{_rel(PATH_FILE)} is absent: the Lab's seven path items stand on no file")
    refs = _root_refs()
    if len(refs) != ITEMS:
        failures.append(f"the root holds {len(refs)} $ref rows into the Lab, expected {ITEMS}")
    for key, pointer in refs:
        if _decode(pointer) != key:
            failures.append(f"the root's {key} points at {pointer!r}, not at its own item")
    for route, item in lab_items():
        if not any(str(method).lower() in METHODS for method in item):
            failures.append(f"{route} is EMPTY: it holds no operation")
    rows = inventory_rows()
    if len(rows) != OPERATIONS:
        failures.append(f"the inventory's Lab rows number {len(rows)}, expected {OPERATIONS}")
    expected = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    held = {(_oid(op), method, route) for method, route, op, _ in operations}
    for entry in sorted(expected - held):
        failures.append(f"{' '.join(entry[1:])} is an inventory row, and no operation carries it")
    for entry in sorted(held - expected):
        failures.append(f"{' '.join(entry[1:])} is an operation, and no inventory row names it")
    assert failures == []


# H02 — D3 whole, on each of the seven: the operationId's shape (the lint's form, the Lab's own tag
# first), ONE tag (`lab`), a summary, a `security` of the root's ONE scheme (`gatewayJwt`), and
# `x-kroker-permission` EQUAL to its inventory row's and a key of `permissions:`. Premise: the seven
# operations.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    failures: list[str] = []
    operations = lab_operations()
    if not operations:
        failures.append("premise: the Lab's path file holds no operation, expected 7")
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
    assert failures == []


# H03 — D4: NO mark on any of the seven, each read from the operation against its row: no `P` (no
# `x-kroker-principal`), no `I` (no `Idempotency-Key`), no `E` (no `x-kroker-editable` and no
# `If-Match`), no `S` (no `x-kroker-starts-work`), no `par` (no `x-kroker-parity`), no
# `x-kroker-public`; every inventory cell of the seven is EMPTY. Premise: the seven operations.
def test_h03_no_mark_is_on_any_of_the_seven() -> None:
    failures: list[str] = []
    operations = lab_operations()
    if not operations:
        failures.append("premise: the Lab's path file holds no operation, expected 7")
    rows = {row["operation_id"]: row for row in inventory_rows()}
    for _, route, op, base in operations:
        oid = _oid(op)
        label = f"{oid} at {route}"
        derived: set[str] = set()
        if op.get("x-kroker-principal") is not None:
            derived.add("P")
        if _header(op, "Idempotency-Key", base) is not None:
            derived.add("I")
        if "x-kroker-editable" in op or _header(op, "If-Match", base) is not None:
            derived.add("E")
        if "x-kroker-starts-work" in op:
            derived.add("S")
        if "x-kroker-parity" in op:
            derived.add("par")
        if "x-kroker-public" in op:
            derived.add("public")
        row = rows.get(oid)
        if row is None:
            failures.append(f"{label}: no inventory row names it")
            continue
        if row["marks"]:
            failures.append(f"{label}: its row's marks cell holds {sorted(row['marks'])}")
        if derived:
            failures.append(f"{label}: the operation carries the marks {sorted(derived)}")
    assert failures == []


# H04 — D2: the paths and the queries. ONE of the seven path items carries a path parameter (the
# experiment's); each operation's path parameters are the placeholders its path spells, by name,
# each REQUIRED; each operation's query parameters are the names its inventory row spells (the
# experiments list's `status` alone; the other six name none); NO operation names a `project`
# parameter. Premise: the seven operations.
def test_h04_the_paths_and_queries_are_the_inventorys() -> None:
    failures: list[str] = []
    operations = lab_operations()
    if not operations:
        failures.append("premise: the Lab's path file holds no operation, expected 7")
    rows = {row["operation_id"]: row for row in inventory_rows()}
    with_parameter = {route for _, route, _, _ in operations if PATH_PARAMETER.search(route)}
    if len(with_parameter) != PATH_PARAMETERS_OF_ITEMS:
        failures.append(
            f"{len(with_parameter)} of the seven path items carry a path parameter, "
            f"expected {PATH_PARAMETERS_OF_ITEMS}"
        )
    for _, route, op, base in operations:
        oid = _oid(op)
        label = f"{oid} at {route}"
        named = {name.strip("{}") for name in PATH_PARAMETER.findall(route)}
        declared = [param for param in _params(op, base) if param.get("in") == "path"]
        declared_names = {str(param.get("name")) for param in declared}
        if named != declared_names:
            failures.append(
                f"{label}: its path spells {sorted(named)}, its parameters name "
                f"{sorted(declared_names)}"
            )
        for param in declared:
            if param.get("required") is not True:
                failures.append(f"{label}: path parameter {param.get('name')} is not REQUIRED")
        row = rows.get(oid)
        if row is None:
            failures.append(f"{label}: no inventory row names it")
        else:
            query = [param for param in _params(op, base) if param.get("in") == "query"]
            query_names = {str(param.get("name")) for param in query}
            if query_names != set(row["query"]):
                failures.append(
                    f"{label}: its query names {sorted(query_names)}, its row names "
                    f"{sorted(row['query'])}"
                )
        for param in _params(op, base):
            if param.get("name") == "project":
                failures.append(f"{label}: it names a project parameter")
    assert failures == []


# H05 — D6: every operation documents a 401 and none is public: seven 401s; no `security: []` on
# any operation; no `x-kroker-public` on any. Premise: the seven operations.
def test_h05_every_operation_documents_a_401_and_none_is_public() -> None:
    failures: list[str] = []
    operations = lab_operations()
    if not operations:
        failures.append("premise: the Lab's path file holds no operation, expected 7")
    for _, route, op, _ in operations:
        label = f"{_oid(op)} at {route}"
        if "401" not in _responses(op):
            failures.append(f"{label} documents no 401")
        if op.get("security") == []:
            failures.append(f"{label} is public: its security is []")
        if "x-kroker-public" in op:
            failures.append(f"{label} carries x-kroker-public")
    assert failures == []


# H06 — D5, F-T65-e: the permission is its inventory rows' and an oracle key. The rows' permission
# counts (READ from the inventory, never typed) EQUAL the counts the operations declare; every
# permission a row names is a key of `permissions:` - `project.read`, declared by the finished
# planes; this task declares nothing. Premise: the inventory's Lab rows.
def test_h06_the_permissions_are_the_rows_and_oracle_keys() -> None:
    failures: list[str] = []
    rows = inventory_rows()
    if not rows:
        failures.append("premise: the inventory holds no Lab row, expected 7")
    wanted = Counter(row["permission"] for row in rows)
    operations = lab_operations()
    if not operations:
        failures.append("premise: the Lab's path file holds no operation, expected 7")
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
