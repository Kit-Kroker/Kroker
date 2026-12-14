"""The data plane's quotas, secrets and codec (T066): the reader over the three tags `quotas`,
`secrets` and `codec`, and the rows H01 to H06 of `.workspace/tmp/2026-12-11-p7-T066-contract.md`,
Part D.

The reader walks the FOUR operations of the inventory's rows for the three tags, on their FOUR path
items in `api/data-plane/paths/{quotas,secrets,codec}.yaml`, reached from the root's `$ref` rows.
It takes the generic helpers of `tests/contracts/test_data_plane.py` by name, and retypes the one
walk that is this set's own (`tag_operations`), as T065's reader retyped its own.

The inventory's codec rows read `codec_decode` and `codec_encode` before GREEN's ruled correction
(F-T66-g) and `codec_decodePayloads` and `codec_encodePayloads` after it. `ROW_PREFIX` reads all
four rows either way; `OPERATION_ID` is the shared regex, untouched.

A row that needs a file the tree does not hold fails by an assertion naming it, never by an
exception. `test_quotas_secrets_codec_documents.py` takes this module's names by name.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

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
    "EXAMPLES_DIRS",
    "INVENTORY",
    "ITEMS",
    "OPERATIONS",
    "PATH_FILES",
    "PROJECT",
    "ROOT",
    "SCHEMAS_DIRS",
    "SECRET_NAME_PATTERN",
    "TAGS",
    "_code_values",
    "_locate",
    "_nodes",
    "_oid",
    "_rel",
    "_responses",
    "_schema",
    "deref",
    "free_text",
    "inventory_rows",
    "load",
    "response",
    "tag_items",
    "tag_operations",
]

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "api" / "data-plane"
OPENAPI = DATA / "openapi.yaml"
TAGS: tuple[str, ...] = ("quotas", "secrets", "codec")
PATH_FILES: dict[str, Path] = {tag: DATA / "paths" / f"{tag}.yaml" for tag in TAGS}
SCHEMAS_DIRS: dict[str, Path] = {tag: DATA / "components" / "schemas" / tag for tag in TAGS}
EXAMPLES_DIRS: dict[str, Path] = {
    tag: ROOT / "api" / "examples" / "data-plane" / tag for tag in TAGS
}
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
PROJECT = ROOT / "api" / "control-plane" / "components" / "schemas" / "projects" / "Project.yaml"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
INVENTORY = (
    ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "data-plane-ingest-gateway.md"
)
HEADING = "## Data-plane gateway ("
ITEMS = 4
OPERATIONS = 4
ROW_PREFIX = re.compile(r"^\| (?:quotas|secrets|codec)_")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
PATH_PARAMETER = re.compile(r"\{[^}]+\}")
# data.sql:420's two shapes of a secret name, as one pattern (FR-PLT-040, D2).
SECRET_NAME_PATTERN = (
    "^(?:company/[a-z0-9][a-z0-9_-]*|project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*)$"
)
PROJECT_ID_POINTER = "/Project/properties/id"


def _split(line: str) -> list[str]:
    """The cells of an inventory row: split on the unescaped pipes; `\\|` is a pipe in a cell."""
    cells = [cell.strip() for cell in UNESCAPED_PIPE.split(line.strip().strip("|"))]
    return [cell.replace("\\|", "|") for cell in cells]


def inventory_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    """The rows of the three tags in the inventory's section `Data-plane gateway (`: operation_id,
    method, path (cut at its query and its parenthetical), query (the names after `?`), permission,
    marks (the letters of the cell's marks column) and serves. Other tasks' rows are not walked."""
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
    """(the root's path key, the `$ref` pointer) of each root path item that `$ref`s one of the
    three path files of this set, in the root's order. Another task's item is never listed."""
    targets = {(root / path.relative_to(ROOT)).resolve() for path in PATH_FILES.values()}
    base = root / OPENAPI.relative_to(ROOT)
    refs: list[tuple[str, str]] = []
    paths = _openapi(root).get("paths", {})
    for key, item in (paths if isinstance(paths, dict) else {}).items():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if not isinstance(ref, str):
            continue
        name, _, pointer = ref.partition("#")
        if (base.parent / name).resolve() in targets:
            refs.append((str(key), pointer))
    return refs


def tag_items(root: Path = ROOT) -> list[tuple[str, str, dict[str, Any]]]:
    """(tag, path, path item) of each path item of the three path files; a file that is absent,
    or does not load as a mapping, contributes nothing."""
    found: list[tuple[str, str, dict[str, Any]]] = []
    for tag in TAGS:
        path = root / PATH_FILES[tag].relative_to(ROOT)
        if not path.is_file():
            continue
        try:
            document = load(path)
        except (ValueError, yaml.YAMLError):
            continue
        for key, item in document.items():
            if isinstance(item, dict):
                found.append((tag, str(key), item))
    return found


def tag_operations(root: Path = ROOT) -> list[tuple[str, str, str, dict[str, Any], Path]]:
    """(tag, METHOD, path, operation, the path file) of every operation the three path files
    hold."""
    found: list[tuple[str, str, str, dict[str, Any], Path]] = []
    for tag, route, item in tag_items(root):
        path = root / PATH_FILES[tag].relative_to(ROOT)
        for method, operation in item.items():
            if str(method).lower() in METHODS and isinstance(operation, dict):
                found.append((tag, str(method).upper(), route, operation, path))
    return found


def _decode(pointer: str) -> str:
    """The path key a one-segment JSON pointer names: `~1quotas~1usage` is `/quotas/usage`."""
    return pointer.removeprefix("/").replace("~1", "/").replace("~0", "~")


def _premise(failures: list[str], operations: list[Any]) -> None:
    """The premise of a row that walks the four operations: a walk over the wrong count fails."""
    if len(operations) != OPERATIONS:
        failures.append(
            f"premise: the three path files hold {len(operations)} operations, "
            f"expected {OPERATIONS}"
        )


# H01 - D1 (a), D2, M3, M4: the root's four `$ref` rows name the three path files, each decoded to
# its own key; the four path items are FULL (none EMPTY) and number four; the four (operationId,
# METHOD, path) of the operations EQUAL the inventory's four rows, each on its row's path and method
# (GET 1, PUT 1, POST 2 - one row a path). The other tasks' items are none among them.
def test_h01_the_four_items_are_full_and_the_four_equal_the_inventory() -> None:
    failures: list[str] = []
    operations = tag_operations()
    _premise(failures, operations)
    for tag, path in PATH_FILES.items():
        if not path.is_file():
            failures.append(f"{_rel(path)} is absent: the {tag} path item stands on no file")
    items = tag_items()
    if len(items) != ITEMS:
        failures.append(f"the three path files hold {len(items)} path items, expected {ITEMS}")
    refs = _root_refs()
    if len(refs) != ITEMS:
        failures.append(
            f"the root holds {len(refs)} $ref rows into the tag files, expected {ITEMS}"
        )
    for key, pointer in refs:
        if _decode(pointer) != key:
            failures.append(f"the root's {key} points at {pointer!r}, not at its own item")
    for tag, route, item in items:
        if not any(str(method).lower() in METHODS for method in item):
            failures.append(f"{route} ({tag}) is EMPTY: it holds no operation")
    rows = inventory_rows()
    if len(rows) != OPERATIONS:
        failures.append(f"the inventory's rows number {len(rows)}, expected {OPERATIONS}")
    expected = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    held = {(_oid(op), method, route) for _, method, route, op, _ in operations}
    for entry in sorted(expected - held):
        failures.append(f"{' '.join(entry[1:])} is an inventory row, and no operation carries it")
    for entry in sorted(held - expected):
        failures.append(f"{' '.join(entry[1:])} is an operation, and no inventory row names it")
    if {key for key, _ in refs} != {row["path"] for row in rows}:
        failures.append("the root's keys for the tags are not the inventory's four paths")
    assert failures == []


# H02 - D3 whole, on each of the four: the operationId matches OPERATION_ID (untouched) and names
# its own tag first; ONE tag (its domain); a summary; a `security` of the root's ONE scheme
# (gatewayJwt);
# `x-kroker-permission` EQUAL to its inventory row's and a key of `permissions:`.
def test_h02_each_operation_declares_what_the_conventions_require() -> None:
    failures: list[str] = []
    operations = tag_operations()
    _premise(failures, operations)
    rows = {row["operation_id"]: row for row in inventory_rows()}
    registered = _permissions()
    root_security = _openapi(ROOT).get("security")
    for tag, _, route, op, _ in operations:
        oid = _oid(op)
        label = f"{oid} at {route}"
        if not OPERATION_ID.match(oid) or oid.split("_")[0] != tag:
            failures.append(f"{label}: its operationId is not <{tag}>_<verb><Object>")
        if op.get("tags") != [tag]:
            failures.append(f"{label}: its tags are {op.get('tags')}, expected ['{tag}']")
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


# H03 - D4: the marks are the cells' own, each read from the operation against its row. `P` (a
# `x-kroker-principal: person` mark) is on `secrets_setSecret` ALONE; the other three carry none of
# P, I, E, S, par or public, and no `Idempotency-Key`, `If-Match` or `x-kroker-starts-work`.
def test_h03_the_marks_are_the_cells_own_and_only_secrets_is_person() -> None:
    failures: list[str] = []
    operations = tag_operations()
    _premise(failures, operations)
    rows = {row["operation_id"]: row for row in inventory_rows()}
    for _, _, route, op, base in operations:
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
        wanted = {"P"} if oid == "secrets_setSecret" else set()
        if row["marks"] != wanted:
            failures.append(f"{label}: its row's marks are {sorted(row['marks'])}, not {wanted}")
        if derived != row["marks"]:
            failures.append(f"{label}: it carries the marks {sorted(derived)}")
    secrets = [op for _, _, _, op, _ in operations if _oid(op) == "secrets_setSecret"]
    if secrets and secrets[0].get("x-kroker-principal") != "person":
        failures.append("secrets_setSecret: x-kroker-principal is not 'person'")
    assert failures == []


# H04 - D2: the paths and queries. Each operation's path parameters are the placeholders its path
# spells, each REQUIRED; `quotas_getUsage` names REQUIRED query `project` (a `$ref` to Project's id)
# and no other query; `secrets_setSecret` names REQUIRED path parameter `name` carrying
# data.sql:420's regex and no query; the two codec operations name NO path and NO query parameter.
def test_h04_the_paths_and_queries_are_the_inventorys() -> None:
    failures: list[str] = []
    operations = tag_operations()
    _premise(failures, operations)
    rows = {row["operation_id"]: row for row in inventory_rows()}
    for _, _, route, op, base in operations:
        oid = _oid(op)
        label = f"{oid} at {route}"
        named = {name.strip("{}") for name in PATH_PARAMETER.findall(route)}
        params = _params(op, base)
        declared = [param for param in params if param.get("in") == "path"]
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
        query = [param for param in params if param.get("in") == "query"]
        query_names = {str(param.get("name")) for param in query}
        if row is not None and query_names != set(row["query"]):
            failures.append(
                f"{label}: its query names {sorted(query_names)}, its row names "
                f"{sorted(row['query'])}"
            )
        if oid == "quotas_getUsage":
            project = [param for param in query if param.get("name") == "project"]
            if len(project) != 1 or project[0].get("required") is not True:
                failures.append(f"{label}: query project is not REQUIRED")
            elif not _points_to_project(project[0].get("schema"), base):
                failures.append(f"{label}: query project is not a $ref to Project's id")
        if oid == "secrets_setSecret":
            name = [param for param in declared if param.get("name") == "name"]
            schema = deref(name[0].get("schema"), base) if name else None
            pattern = schema.get("pattern") if isinstance(schema, dict) else None
            if pattern != SECRET_NAME_PATTERN:
                failures.append(f"{label}: path parameter name does not carry data.sql:420's regex")
        if oid.startswith("codec_") and params:
            failures.append(f"{label}: it names {len(params)} parameters, expected none")
    assert failures == []


def _points_to_project(node: Any, base: Path) -> bool:
    """Whether a schema node is a `$ref` naming Project's id, directly."""
    ref = node.get("$ref") if isinstance(node, dict) else None
    if not isinstance(ref, str):
        return False
    try:
        _, file, pointer = _locate(ref, base)
    except ValueError:
        return False
    return file == PROJECT.resolve() and pointer == PROJECT_ID_POINTER


# H05 - D6: every operation documents a 401 and none is public: four 401s; no `security: []`; no
# `x-kroker-public` on any.
def test_h05_every_operation_documents_a_401_and_none_is_public() -> None:
    failures: list[str] = []
    operations = tag_operations()
    _premise(failures, operations)
    for _, _, route, op, _ in operations:
        label = f"{_oid(op)} at {route}"
        if "401" not in _responses(op):
            failures.append(f"{label} documents no 401")
        if op.get("security") == []:
            failures.append(f"{label} is public: its security is []")
        if "x-kroker-public" in op:
            failures.append(f"{label} carries x-kroker-public")
    assert failures == []


# H06 - D5, F-T66-f: the permissions are the rows' and oracle keys. The rows' permission counts
# (READ from the inventory, never typed) EQUAL the counts the operations declare; each permission a
# row names is a key of `permissions:`. This task declares nothing.
def test_h06_the_permissions_are_the_rows_and_oracle_keys() -> None:
    failures: list[str] = []
    rows = inventory_rows()
    if not rows:
        failures.append(
            f"premise: the inventory holds no row of the three tags, expected {OPERATIONS}"
        )
    wanted = Counter(row["permission"] for row in rows)
    operations = tag_operations()
    _premise(failures, operations)
    declared = Counter(str(op.get("x-kroker-permission")) for _, _, _, op, _ in operations)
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
