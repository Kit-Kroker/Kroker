"""The control plane's work domain: the reader (D13 of
`.workspace/tmp/2026-12-01-p7-T051-contract.md`, on T050's form) and the rows H01 to H04 of
T050's Part D, on the path files `api/control-plane/paths/work.yaml` and `work-tasks.yaml` (ten path
items: T050's five, holding six operations, and T051's five, each holding its one action operation;
the task lock's three are in work-tasks.yaml, split off at CR-P3-06). H01 the path
file's items against the root's references and the inventory's ten rows, T051's five full; H02
each operation's conventions (D3); H03 the marks and the parity routes (D4); H04 the permissions
(D5). The rows H05 to H15, the card, the list, the counters, the start, the get, the graph, the run
decisions, the examples, the content classes and the frozen vocabularies, are in
`test_work_documents.py`, and T051's rows H16 to H26 are in `test_work_actions.py`; both take this
file's reader by name. The rows that need the operations open on the premise `len(operations(root,
"work")) == 11`; on today's tree (six operations) they fail on it. The reader loads YAML with
`yaml.safe_load`, follows local `$ref`s, and runs no Node and no bundler; `todays_routes` is the
parity script's own, imported. The chaos rows are in `test_work_chaos.py`, which takes this file's
reader by name.
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

from scripts.contracts.parity import todays_routes

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "work.yaml"
TASK_PATHS = ROOT / "api" / "control-plane" / "paths" / "work-tasks.yaml"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "work"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
CORE = (SCHEMAS / "core" / "core.yaml").resolve()
SPEC = ROOT / ".specify" / "specs" / "027-p7-console"
TASKS = SPEC / "tasks.md"
DECISION = (SCHEMAS / "decisions" / "Decision.yaml").resolve()
DOMAIN = "work"
TASK = "050"
COUNT = 11
RUNS_PATH = "/runs"
COUNTERS_PATH = "/runs/counters"
GET_PATH = "/runs/{run_id}"
GRAPH_PATH = "/runs/{run_id}/graph"
DECISIONS_PATH = "/runs/{run_id}/decisions"
CARD = "RunCard"
PARITY = "x-kroker-parity"
MARKER = "x-kroker-content-class"
CLASSES = ("B", "C", "D")
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")
ROW_SPLIT = re.compile(r"(?<!\\)\|")
SCENARIO_DEFINITION = re.compile(r"\*\*(AS-[A-Z][A-Z0-9]*-\d+)\*\*")
RANGE_TOKEN = re.compile(r"^AS-([A-Z][A-Z0-9]*)-(\d+)…(\d+)$")
NAMED_TOKEN = re.compile(r"^AS-([A-Z][A-Z0-9]*)-(\d+)$")
NUMBER_TOKEN = re.compile(r"^\d+$")
PARENTHETICAL = re.compile(r"\([^()]*\)")
SOURCES = frozenset(
    {
        "console",
        "chat",
        "cli",
        "linear",
        "github",
        "slack",
        "sentry",
        "agent",
        "benchmark",
        "automation",
    }
)
OUTCOMES = frozenset({"running", "queued", "completed", "failed", "rejected", "escalated"})
BOARD = ("swarms", "triage", "planning", "building", "reviewing", "closed")
PIPELINES = frozenset({"triage", "default", "default-research", "seeded"})
VERIFICATIONS = frozenset(
    {"not_verified", "verified_by_kroker", "check_failed", "undecided", "verified_by_person"}
)
CARD_FIELDS = frozenset(
    {
        "id",
        "project",
        "mode",
        "source",
        "outcome",
        "external_reference",
        "title",
        "where",
        "graph_sha",
        "graph_name",
        "started_by",
        "started_at",
        "ended_at",
        "elapsed_s",
        "cost_usd",
        "budget_usd",
        "needs_me",
        "waiting_on",
        "rerun_of",
        "criteria_verified",
        "criteria_total",
        "claims_used",
        "claims_max",
        "agents_active",
    }
)
RESTATED = (
    "project",
    "mode",
    "started_by",
    "next_cursor",
    "waiting_decision",
    "verified_by",
    "approved_by",
    "on_behalf_of",
)


def load(path: Path) -> dict[str, Any]:
    """The YAML document at `path`, by yaml.safe_load; a document that is not a mapping stops it."""
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError(f"{path} does not load as a mapping")
    return document


def _leading_keys(path: Path, count: int) -> tuple[str, ...]:
    """The first `count` keys of the mapping at `path`, read from the file; none when it is not
    there or holds no mapping (a row then fails on its own assertion, never on an import)."""
    if not path.is_file():
        return ()
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        return ()
    return tuple(str(key) for key in list(document)[:count])


def _keys_of(*paths: Path) -> tuple[str, ...]:
    """The keys of each file's mapping, the files in the order given (the root's order)."""
    return tuple(key for path in paths for key in _leading_keys(path, 99))


RUN_PATHS: tuple[str, ...] = _leading_keys(PATHS, 5)
ACTION_PATHS: tuple[str, ...] = _keys_of(PATHS, TASK_PATHS)[5:]


def _at(root: Path, path: Path) -> Path:
    """`path` under `root`: the tree's file for ROOT, a chaos row's copy for another root."""
    return root / path.relative_to(ROOT)


def _rel(path: Path) -> str:
    """A file's path from the repository's root when it lies there, else as given."""
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()


def _escape(key: object) -> str:
    """A key as a JSON pointer segment (RFC 6901)."""
    return str(key).replace("~", "~0").replace("/", "~1")


def _key(pointer: str) -> str:
    """The key a one-segment JSON pointer names: `/~1runs` is `/runs`."""
    return pointer.removeprefix("/").replace("~1", "/").replace("~0", "~")


def _check_domain(domain: str) -> None:
    """The reader holds one domain: a call naming another stops it."""
    if domain != DOMAIN:
        raise ValueError(f"the work reader reads {DOMAIN!r}, not {domain!r}")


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
    """`node` with its local `$ref` followed (D14): the target, its siblings merged over it.

    At most MAX_REF_HOPS hops. A `$ref` that names no file, or no pointer in it, stops the reader
    with a ValueError naming it.
    """
    return _deref(node, base, 0)


def _follow(node: Any, base: Path) -> tuple[Any, Path]:
    """The node at the end of a chain of `$ref`s, and the file it lives in."""
    hops = 0
    while isinstance(node, dict) and "$ref" in node:
        if hops >= MAX_REF_HOPS:
            raise ValueError(f"more than {MAX_REF_HOPS} $ref hops from {_rel(base)}")
        node, base, _ = _locate(node["$ref"], base)
        hops += 1
    return node, base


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


def _prop(props: dict[str, Any], name: str) -> dict[str, Any]:
    """The property `name` of a schema's properties, as a mapping; `{}` when it is not there."""
    value = props.get(name)
    return value if isinstance(value, dict) else {}


def _raw_props(node: Any, base: Path, hops: int = 0) -> dict[str, tuple[Any, Path]]:
    """The properties of a schema as they are written, each with the file that holds it: its `$ref`
    followed at the top and its allOf members merged in, nothing inlined, so a `$ref` stays one."""
    if hops > MAX_REF_HOPS:
        raise ValueError(f"more than {MAX_REF_HOPS} $ref hops from {_rel(base)}")
    node, file = _follow(node, base)
    found: dict[str, tuple[Any, Path]] = {}
    if not isinstance(node, dict):
        return found
    props = node.get("properties")
    if isinstance(props, dict):
        for name, value in props.items():
            found[str(name)] = (value, file)
    members = node.get("allOf")
    for member in members if isinstance(members, list) else []:
        for name, pair in _raw_props(member, file, hops + 1).items():
            found.setdefault(name, pair)
    return found


def _refers(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a mapping is a `$ref` that names `pointer` in the file `target` (resolved)."""
    if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
        return False
    _, file, found = _locate(node["$ref"], base)
    return file.resolve() == target and found == pointer


def _pair_refers(pair: tuple[Any, Path], target: Path, pointer: str) -> bool:
    """Whether a raw property (with its file) is a `$ref` that names `pointer` in `target`."""
    node, file = pair
    return _refers(node, file, target, pointer)


def _nullable(schema: Any) -> bool:
    """Whether a schema admits null: `nullable: true`, null among its types, or a null member of
    oneOf or anyOf (OpenAPI 3.1 has no `nullable`; the sibling form is read as well)."""
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    if schema.get("nullable") is True or kind == "null":
        return True
    if isinstance(kind, list) and "null" in kind:
        return True
    for key in ("oneOf", "anyOf"):
        members = schema.get(key)
        for member in members if isinstance(members, list) else []:
            if isinstance(member, dict) and member.get("type") == "null":
                return True
    return False


def _types(schema: Any) -> set[str]:
    """The JSON types a schema declares, as a set; empty when it declares none."""
    if not isinstance(schema, dict):
        return set()
    kind = schema.get("type")
    if isinstance(kind, str):
        return {kind}
    if isinstance(kind, list):
        return {str(item) for item in kind}
    return set()


def free_text(schema: Any) -> bool:
    """A string schema with none of enum, const, format and pattern: free text (kroker.js:273)."""
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    is_string = kind == "string" or (isinstance(kind, list) and "string" in kind)
    keywords = ("enum", "const", "format", "pattern")
    return is_string and all(schema.get(key) is None for key in keywords)


def _open_enum(node: Any) -> bool:
    """Whether a schema is an enum that declares itself open: an enum list and x-open-enum true."""
    return (
        isinstance(node, dict)
        and isinstance(node.get("enum"), list)
        and (node.get("x-open-enum") is True)
    )


def _closed_enum(node: Any, values: frozenset[Any] | set[Any]) -> bool:
    """Whether a schema is an enum of exactly `values` that does not declare itself open."""
    return (
        isinstance(node, dict)
        and isinstance(node.get("enum"), list)
        and set(node["enum"]) == set(values)
        and node.get("x-open-enum") is not True
    )


def _responses(operation: dict[str, Any]) -> dict[str, Any]:
    """The operation's responses keyed by status as text (a YAML 200 key is an int)."""
    responses = operation.get("responses", {})
    if not isinstance(responses, dict):
        return {}
    return {str(status): spelled for status, spelled in responses.items()}


def _base(root: Path = ROOT, domain: str = DOMAIN) -> Path:
    """The path file of the domain under `root`: the file its `$ref`s and examples lead from."""
    _check_domain(domain)
    return _at(root, PATHS)


def _path_files(root: Path = ROOT, domain: str = DOMAIN) -> list[Path]:
    """The domain's path files under `root` in the root's order: work.yaml, work-tasks.yaml."""
    _check_domain(domain)
    return [_at(root, PATHS), _at(root, TASK_PATHS)]


def path_items(root: Path = ROOT, domain: str = DOMAIN) -> dict[str, Any]:
    """Every path item of the domain's path files, by key, in the root's order."""
    items: dict[str, Any] = {}
    for file in _path_files(root, domain):
        items.update(load(file))
    return items


def operations(root: Path = ROOT, domain: str = DOMAIN) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over the keys of the path files, in the root's order."""
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path, item in path_items(root, domain).items():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found.append((method.upper(), path, operation))
    return found


def _counted(root: Path = ROOT, domain: str = DOMAIN) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations, asserted to be their count (D14): the premise of each row needing them."""
    found = operations(root, domain)
    assert len(found) == COUNT, (
        f"premise: the work path file holds {len(found)} operations, expected {COUNT}"
    )
    return found


def _find(
    found: list[tuple[str, str, dict[str, Any]]], method: str, path: str
) -> dict[str, Any] | None:
    """The operation at `method` and `path` among `found`; None when none is there."""
    for item_method, item_path, operation in found:
        if (item_method, item_path) == (method, path):
            return operation
    return None


def _ops_by_id(
    found: list[tuple[str, str, dict[str, Any]]],
) -> dict[str, tuple[str, str, dict[str, Any]]]:
    """The operations of `found` keyed by their operationId."""
    return {str(op.get("operationId")): (method, path, op) for method, path, op in found}


def _response_at(
    operation: dict[str, Any], status: str, root: Path = ROOT, domain: str = DOMAIN
) -> tuple[Any, Path] | None:
    """The response at `status` with its `$ref` followed, and the file it is declared in: a
    response in responses.yaml names its schemas from that file, not from the path file."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else _follow(spelled, _base(root, domain))


def response(
    operation: dict[str, Any], status: str, root: Path = ROOT, domain: str = DOMAIN
) -> Any:
    """The dereferenced response of `operation` at `status`; None when it documents none."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else deref(spelled, _base(root, domain))


def _media(response_node: Any) -> tuple[str, Any] | None:
    """The media type a body is read from: application/json, else the first +json type."""
    content = response_node.get("content") if isinstance(response_node, dict) else None
    if not isinstance(content, dict) or not content:
        return None
    keys = [str(key) for key in content]
    name = next((key for key in keys if key == "application/json"), None)
    name = name or next((key for key in keys if "+json" in key), keys[0])
    return name, content[name]


def _schema_at(
    operation: dict[str, Any], status: str, root: Path = ROOT, domain: str = DOMAIN
) -> tuple[dict[str, Any], Path] | None:
    """The body schema of the response at `status`, its `$ref`s followed, and its file; None when
    the response documents no schema that is a mapping."""
    found = _response_at(operation, status, root, domain)
    if found is None:
        return None
    chosen = _media(found[0])
    if chosen is None or not isinstance(chosen[1], dict):
        return None
    schema, file = _follow(chosen[1].get("schema"), found[1])
    return (schema, file) if isinstance(schema, dict) else None


def _body_node(
    operation: dict[str, Any], status: str, root: Path = ROOT
) -> tuple[Any, Path] | None:
    """The body schema of the response at `status` as it is WRITTEN (its `$ref` not followed), and
    the file it is written in; None when the response documents no body."""
    found = _response_at(operation, status, root)
    if found is None:
        return None
    chosen = _media(found[0])
    if chosen is None or not isinstance(chosen[1], dict):
        return None
    return chosen[1].get("schema"), found[1]


def request_schema(operation: dict[str, Any], base: Path) -> tuple[dict[str, Any], Path] | None:
    """The JSON body schema of the operation's request, its `$ref`s followed, and its file; None
    when the operation takes no such body."""
    body = operation.get("requestBody")
    if body is None:
        return None
    node, file = _follow(body, base)
    chosen = _media(node)
    if chosen is None or not isinstance(chosen[1], dict):
        return None
    schema, schema_file = _follow(chosen[1].get("schema"), file)
    return (schema, schema_file) if isinstance(schema, dict) else None


def _admitted(node: Any) -> set[str] | None:
    """The values a schema's `code` admits, or None when no `code` constrains it. Its own enum or
    const is one constraint; allOf is a conjunction, so each allOf member's values are another and
    the admitted set is their intersection; oneOf and anyOf are alternatives, so their members'
    values are unioned into one constraint."""
    if not isinstance(node, dict):
        return None
    constraints: list[set[str]] = []
    props = node.get("properties")
    code = props.get("code") if isinstance(props, dict) else None
    if isinstance(code, dict):
        enum = code.get("enum")
        if isinstance(enum, list):
            constraints.append({str(item) for item in enum})
        if "const" in code:
            constraints.append({str(code["const"])})
    all_of = node.get("allOf")
    for member in all_of if isinstance(all_of, list) else []:
        found = _admitted(member)
        if found is not None:
            constraints.append(found)
    alternatives: set[str] = set()
    any_alternative = False
    for key in ("oneOf", "anyOf"):
        members = node.get(key)
        for member in members if isinstance(members, list) else []:
            found = _admitted(member)
            if found is not None:
                alternatives |= found
                any_alternative = True
    if any_alternative:
        constraints.append(alternatives)
    if not constraints:
        return None
    values = constraints[0]
    for other in constraints[1:]:
        values = values & other
    return values


def _code_values(node: Any) -> set[str]:
    """The values a schema's `code` property admits: the intersection over allOf, as `_admitted`
    reads it, and the empty set when no `code` constrains the schema at all."""
    found = _admitted(node)
    return set() if found is None else found


def code_property(
    operation: dict[str, Any], status: str, root: Path = ROOT, domain: str = DOMAIN
) -> tuple[dict[str, Any], set[str]] | None:
    """The `code` property of the body at `status`, merged over allOf, and the values it admits
    (the intersection over allOf, so a Problem over core Problem admits only the domain's codes);
    None when the response documents no body schema."""
    found = _schema_at(operation, status, root, domain)
    if found is None:
        return None
    schema, file = found
    return _prop(_props(schema, file), "code"), _code_values(_inline(schema, file))


def _header(operation: dict[str, Any], name: str, base: Path) -> dict[str, Any] | None:
    """The header parameter `name` of the operation, its refs followed; None when absent."""
    for parameter in operation.get("parameters", []):
        resolved = deref(parameter, base)
        if (
            isinstance(resolved, dict)
            and resolved.get("in") == "header"
            and resolved.get("name") == name
        ):
            return resolved
    return None


def _parameters(operation: dict[str, Any], base: Path) -> list[tuple[dict[str, Any], Path]]:
    """The operation's parameters as they are written, `$ref`s followed, each with its file."""
    found: list[tuple[dict[str, Any], Path]] = []
    for raw in operation.get("parameters", []):
        node, file = _follow(raw, base)
        if isinstance(node, dict):
            found.append((node, file))
    return found


def _query_names(operation: dict[str, Any], base: Path) -> set[str]:
    """The names of the operation's query parameters."""
    return {
        str(node.get("name"))
        for node, _ in _parameters(operation, base)
        if node.get("in") == "query"
    }


def _run_id_is_card_id(operation: dict[str, Any], base: Path, failures: list[str]) -> None:
    """The path parameter `run_id` is `$ref`'d to the card's `id`, never retyped (D11, D8)."""
    card = _named(ROOT, CARD).resolve()
    for node, file in _parameters(operation, base):
        if node.get("name") == "run_id" and node.get("in") == "path":
            if not _refers(node.get("schema"), file, card, "/RunCard/properties/id"):
                failures.append("the path parameter run_id is not $ref'd to RunCard's id")
            return
    failures.append("the operation has no path parameter run_id")


def oracle_names(root: Path = ROOT) -> set[str]:
    """The names the oracle holds: the keys of `permissions:` and of `pseudo_permissions:`."""
    document = load(_at(root, PERMISSIONS))
    return set(document.get("permissions", {})) | set(document.get("pseudo_permissions", {}))


def inventory_rows(root: Path = ROOT, domain: str = DOMAIN) -> list[dict[str, Any]]:
    """The rows of the domain's section of the inventory: operation_id, method, path (the query
    and the parenthetical after it cut), query, permission (its parenthetical cut), marks (split
    on `; `, the empty cell none), serves and cr. The row is cut of its two outer pipes only, so
    an empty LAST cell is kept (the measure's, M3). The table's `\\|` is one pipe inside a cell.
    A section the inventory does not hold gives no rows."""
    _check_domain(domain)
    lines = _at(root, INVENTORY).read_text(encoding="utf-8").splitlines()
    heading = f"## `paths/{domain}.yaml`"
    starts = [index for index, line in enumerate(lines) if line.startswith(heading)]
    if not starts:
        return []
    rows: list[dict[str, Any]] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## "):
            break
        if not line.startswith(f"| {domain}_"):
            continue
        cells = [cell.strip().replace("\\|", "|") for cell in ROW_SPLIT.split(line.strip()[1:-1])]
        if len(cells) != 6:
            raise ValueError(
                f"{_rel(_at(root, INVENTORY))}: a row of {domain} has {len(cells)} cells"
            )
        method, _, route = cells[1].partition(" ")
        target, _, query = route.partition("?")
        rows.append(
            {
                "operation_id": cells[0],
                "method": method,
                "path": target.split(" (")[0],
                "query": query,
                "permission": cells[2].split(" (")[0],
                "marks": [mark for mark in cells[3].split("; ") if mark],
                "serves": cells[4],
                "cr": cells[5],
            }
        )
    return rows


def run_rows(root: Path = ROOT) -> list[dict[str, Any]]:
    """The inventory rows whose paths are among RUN_PATHS: T050's six (T051's are the others)."""
    return [row for row in inventory_rows(root, DOMAIN) if row["path"] in RUN_PATHS]


def _named(root: Path = ROOT, name: str = CARD) -> Path:
    """The file of the domain's schema `name`: one schema per file, the file named for it (D1)."""
    return _at(root, SCHEMAS / DOMAIN / f"{name}.yaml")


def _wrapped(root: Path, name: str) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the domain's directory: the one top-level key of its file, and the
    file, resolved; None when the file is absent or holds no mapping under that key (D1)."""
    path = _named(root, name)
    if not path.is_file():
        return None
    body = load(path).get(name)
    return (body, path.resolve()) if isinstance(body, dict) else None


def _targets(root: Path = ROOT) -> set[str]:
    """The keys the root document's `$ref`s into the path file name, by JSON pointer."""
    prefixes = (f"./paths/{DOMAIN}.yaml#", f"./paths/{DOMAIN}-tasks.yaml#")
    targets: set[str] = set()
    for item in load(_at(root, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith(prefixes):
            targets.add(_key(ref.partition("#")[2]))
    return targets


def _documents(root: Path = ROOT) -> list[tuple[Path, Any]]:
    """The domain's path file and every file of its schemas directory, each loaded: the documents
    a row reads. A schemas directory the tree does not hold adds no file."""
    files = _path_files(root)
    schemas = _at(root, SCHEMAS / DOMAIN)
    if schemas.is_dir():
        files += sorted(schemas.rglob("*.yaml"))
    return [(file, load(file)) for file in files]


def _dicts(node: Any, pointer: str) -> Iterator[tuple[str, dict[str, Any]]]:
    """Every mapping under `node`, with its pointer in its document."""
    if isinstance(node, dict):
        yield pointer, node
        for key, value in node.items():
            yield from _dicts(value, f"{pointer}/{_escape(key)}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _dicts(value, f"{pointer}/{index}")


def _target_of(ref: str, base: Path) -> tuple[Path, str]:
    """The file a `$ref` names, resolved, and its pointer; the file is not read here."""
    name, _, pointer = ref.partition("#")
    file = base.resolve() if not name else (base.parent / name).resolve()
    return file, pointer


def _example_files(root: Path = ROOT) -> list[Path]:
    """Every file under the domain's examples directory, in order; none when it is absent."""
    directory = _at(root, EXAMPLES)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


def parity_values(root: Path = ROOT) -> dict[str, list[str]]:
    """The `x-kroker-parity` routes of the domain's operations, by operationId, each read as a list:
    a string is one route, a list is its routes (scripts/contracts/parity.py, parity_mentions).
    The form itself is H03's to read; a value that is no route is left out here."""
    values: dict[str, list[str]] = {}
    for _, _, operation in operations(ROOT, DOMAIN):
        raw = operation.get(PARITY)
        if raw is None:
            continue
        elements = raw if isinstance(raw, list) else [raw]
        values[str(operation.get("operationId"))] = [
            element for element in elements if isinstance(element, str) and element.strip()
        ]
    return values


def spec_scenarios(root: Path = ROOT) -> set[str]:
    """The scenario ids the spec parts define: each is written `**AS-…**` where it is defined."""
    named: set[str] = set()
    for file in sorted(_at(root, SPEC).glob("spec*.md")):
        named.update(SCENARIO_DEFINITION.findall(file.read_text(encoding="utf-8")))
    return named


def task_scenarios(root: Path = ROOT, number: str = TASK) -> set[str]:
    """The scenarios the task's line in tasks.md names after `Examples for`, up to `Verify:`, with
    the parentheticals cut: a range of two numbers is every id between them, and a bare number
    takes the area before it."""
    line = re.search(
        rf"^- \[[ x]\] T{number} .*$", _at(root, TASKS).read_text(encoding="utf-8"), re.MULTILINE
    )
    if line is None or "Examples for " not in line.group(0):
        return set()
    segment = line.group(0).split("Examples for ", 1)[1].split("Verify:", 1)[0]
    segment = PARENTHETICAL.sub("", segment)
    named: set[str] = set()
    area = ""
    for token in (item.strip().rstrip(".").strip() for item in segment.split(",")):
        ranged = RANGE_TOKEN.match(token)
        single = NAMED_TOKEN.match(token)
        if ranged is not None:
            area = ranged.group(1)
            first, last = int(ranged.group(2)), int(ranged.group(3))
            named.update(f"AS-{area}-{number:02d}" for number in range(first, last + 1))
        elif single is not None:
            area = single.group(1)
            named.add(f"AS-{area}-{single.group(2)}")
        elif NUMBER_TOKEN.match(token) and area:
            named.add(f"AS-{area}-{int(token):02d}")
    return named


# H01 — D2, D13, D14: the path file's ten keys EQUAL the root's $ref targets into it and the
# inventory's ten paths; T050's six operations are the inventory's six rows among RUN_PATHS; T051's
# five are the inventory's five rows among ACTION_PATHS, each path item holding exactly one POST and
# none EMPTY (the full-surface tooth, reconciled from T050's EMPTY assertion, G4 (b)). The name
# stays: the chaos file imports it.
def test_h01_the_path_file_holds_the_roots_refs_the_inventorys_six_and_five_empty_items() -> None:
    found = _counted(ROOT, DOMAIN)
    failures: list[str] = []
    keys = [str(key) for key in path_items(ROOT)]
    if len(keys) != 10:
        failures.append(f"the path file holds {len(keys)} items, expected ten")
    targets = _targets(ROOT)
    if set(keys) != targets:
        failures.append(
            f"the path file's keys {sorted(set(keys) - targets)} are not the root's $ref targets, "
            f"and the root's {sorted(targets - set(keys))} are not keys of the path file"
        )
    inventory = {row["path"] for row in inventory_rows(ROOT, DOMAIN)}
    if set(keys) != inventory:
        failures.append("the path file's keys are not the inventory's ten paths")
    if RUN_PATHS != tuple(keys[:5]):
        failures.append("RUN_PATHS is not the first five keys of the path file")
    if ACTION_PATHS != tuple(keys[5:]):
        failures.append("ACTION_PATHS is not the path file's keys after RUN_PATHS")
    expected = {(row["operation_id"], row["method"], row["path"]) for row in run_rows(ROOT)}
    actual = {
        (op.get("operationId"), method, path) for method, path, op in found if path in RUN_PATHS
    }
    for item in sorted(expected - actual, key=str):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    for item in sorted(actual - expected, key=str):
        failures.append(f"{item} is declared, and no inventory row among RUN_PATHS names it")
    action_paths = {row["path"] for row in inventory_rows(ROOT, DOMAIN)} - set(RUN_PATHS)
    if action_paths != set(ACTION_PATHS):
        failures.append("the inventory's five action rows are not the ACTION_PATHS")
    rows = {
        (row["operation_id"], row["method"], row["path"])
        for row in inventory_rows(ROOT, DOMAIN)
        if row["path"] in ACTION_PATHS
    }
    declared = {
        (op.get("operationId"), method, path) for method, path, op in found if path in ACTION_PATHS
    }
    for item in sorted(rows - declared, key=str):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    for item in sorted(declared - rows, key=str):
        failures.append(f"{item} is declared, and no inventory row among ACTION_PATHS names it")
    document = path_items(ROOT)
    for key in ACTION_PATHS:
        spelled = document.get(key)
        if not isinstance(spelled, dict) or not spelled:
            failures.append(f"{key} is EMPTY: T051's item holds no operation")
        elif list(spelled) != ["post"]:
            failures.append(f"{key} does not hold exactly one POST operation")
    assert failures == []


# H02 — D3: each of the six: the operationId's shape for work (`work_<verb><Object>`), exactly one
# tag, the file's own (`work`), a summary, a documented 4xx, and a security of its own or the
# root's.
def test_h02_each_of_the_six_declares_what_the_conventions_require() -> None:
    found = _counted(ROOT, DOMAIN)
    root_document = load(_at(ROOT, OPENAPI))
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        operation_id = op.get("operationId")
        if not (
            isinstance(operation_id, str)
            and operation_id.startswith(f"{DOMAIN}_")
            and OPERATION_ID.match(operation_id)
        ):
            failures.append(f"{label}: operationId {operation_id!r} is not work_<verb><Object>")
        if op.get("tags") != [DOMAIN]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected [work]")
        summary = op.get("summary")
        if not (isinstance(summary, str) and summary.strip()):
            failures.append(f"{label} has no summary")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label} documents no 4xx")
        if "security" not in op and "security" not in root_document:
            failures.append(f"{label} declares no security, and the root declares none")
    assert failures == []


# H03 — D4: the marks, read from the operations: the start carries x-kroker-principal: person, a
# REQUIRED Idempotency-Key and x-kroker-starts-work: true; the parity values EQUAL the four lists,
# each a route of today's code; the counters and the run decisions carry no parity; no operation
# carries x-kroker-editable, x-kroker-capability or x-kroker-public; starts-work on the start alone;
# none takes If-Match or documents a 412.
def test_h03_the_marks_are_the_contract_s_and_the_parity_routes_are_today_s() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    start = _find(found, "POST", RUNS_PATH)
    if start is None:
        failures.append(f"no POST {RUNS_PATH} operation")
    else:
        if start.get("x-kroker-principal") != "person":
            failures.append("the start does not carry x-kroker-principal: person")
        header = _header(start, "Idempotency-Key", base)
        if header is None:
            failures.append("the start takes no Idempotency-Key header")
        elif header.get("required") is not True:
            failures.append("the start's Idempotency-Key header is not required")
        if start.get("x-kroker-starts-work") is not True:
            failures.append("the start does not carry x-kroker-starts-work: true")
    expected = {
        "work_listRuns": ["GET /runs", "GET /fleet/summary"],
        "work_startRun": ["POST /runs"],
        "work_getRun": ["GET /runs/{run_id}"],
        "work_getRunGraph": ["GET /runs/{run_id}/graph", "GET /runs/{run_id}/graph_state"],
    }
    values = parity_values(ROOT)
    routes, _ = todays_routes(ROOT)
    live = {f"{route.method.upper()} {route.path}" for route in routes}
    for expected_id, wanted in expected.items():
        if values.get(expected_id) != wanted:
            failures.append(f"{expected_id} parity is {values.get(expected_id)!r}, not {wanted!r}")
        for value in wanted:
            if value not in live:
                failures.append(f"{value!r} is not a route of today's code")
    for method, path, op in found:
        label = f"{method} {path}"
        operation_id = op.get("operationId")
        if operation_id in ("work_getRunCounters", "work_listRunDecisions") and PARITY in op:
            failures.append(f"{label} carries {PARITY}, and it is no route of today")
        for name in ("x-kroker-editable", "x-kroker-capability", "x-kroker-public"):
            if name in op:
                failures.append(f"{label} carries {name}")
        if op.get("x-kroker-starts-work") is True and operation_id != "work_startRun":
            failures.append(f"{label} carries x-kroker-starts-work, and only the start may")
        if _header(op, "If-Match", base) is not None:
            failures.append(f"{label} takes If-Match")
        if response(op, "412", ROOT, DOMAIN) is not None:
            failures.append(f"{label} documents a 412")
    assert failures == []


# H04 — D5: each of the six (the operations among `RUN_PATHS`; T051's five are left out) has an
# x-kroker-permission EQUAL to its inventory row's and is a key of the oracle's `permissions:` or
# of its `pseudo_permissions:`; work.start is declared by the start alone.
def test_h04_each_permission_is_its_rows_and_an_oracle_key_and_work_start_is_the_starts_alone() -> (
    None
):
    found = [item for item in _counted(ROOT, DOMAIN) if item[1] in RUN_PATHS]
    rows = {row["operation_id"]: row for row in run_rows(ROOT)}
    oracle = oracle_names(ROOT)
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        operation_id = op.get("operationId")
        row = rows.get(operation_id)
        if row is None:
            failures.append(f"{label} has no inventory row among RUN_PATHS")
            continue
        permission = op.get("x-kroker-permission")
        if permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, "
                f"the inventory names {row['permission']!r}"
            )
        if permission not in oracle:
            failures.append(f"{label}: {permission!r} is a key of neither oracle map")
    declared = sorted(
        str(op.get("operationId"))
        for _, _, op in found
        if op.get("x-kroker-permission") == "work.start"
    )
    if declared != ["work_startRun"]:
        failures.append(f"work.start is declared by {declared}, expected the start alone")
    assert failures == []
