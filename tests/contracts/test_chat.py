"""The control plane's chat domain: the reader (D17 of
`.workspace/tmp/2026-12-03-p7-T052-contract.md`, on the work domain's form) and the rows H01 to H04
of its Part D, on the path file `api/control-plane/paths/chat.yaml` (six path items: four holding
two operations, two holding one).
H01 the path file's items against the root's references and the inventory's ten rows, with no
item empty; H02 each operation's conventions (D3); H03 the marks and the parity route (D4); H04 the
refusals' codes against the registry (D5, D6). The document rows H05 to H15 are in
`test_chat_documents.py` and the cards' rows H16 to H22 in `test_chat_cards.py`; both take this
file's reader by name. The rows that need the operations open on the premise
`len(operations(root, "chat")) == 10`; on today's tree (six empty items) they fail on it. The reader
loads YAML with `yaml.safe_load`, follows local `$ref`s, and runs no Node and no bundler;
`todays_routes` is the parity script's own, imported.
"""

import re
from pathlib import Path
from typing import Any

import yaml

from scripts.contracts.parity import todays_routes

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "chat.yaml"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "chat"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
CORE = (SCHEMAS / "core" / "core.yaml").resolve()
RUN_CARD = (SCHEMAS / "work" / "RunCard.yaml").resolve()
RUN = (SCHEMAS / "work" / "Run.yaml").resolve()
PROJECT = (SCHEMAS / "projects" / "Project.yaml").resolve()
SPEC = ROOT / ".specify" / "specs" / "027-p7-console"
TASKS = SPEC / "tasks.md"
DOMAIN = "chat"
TASK = "052"
COUNT = 10
MARKER = "x-kroker-content-class"
PARITY = "x-kroker-parity"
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
# The ProblemCode registry at HEAD 97974d75e1226f9f1d821b7c4af49ae558b88b01: twenty-four codes.
PROBLEM_CODES_AT_HEAD = frozenset(
    {
        "validation_failed",
        "not_a_person",
        "automation_context",
        "not_in_mapped_role",
        "scope_missing",
        "csrf_rejected",
        "capability_off",
        "decision_stale",
        "card_already_confirmed",
        "idempotency_mismatch",
        "already_member",
        "last_company_owner",
        "proposal_not_measured",
        "proposal_closed",
        "stale_if_match",
        "roster_family_uncovered",
        "quota_wait",
        "unauthenticated",
        "not_found",
        "bootstrap_link_invalid",
        "provider_refused",
        "run_not_active",
        "task_locked",
        "lock_not_held",
    }
)
# CR-P3-06: the registry is HEAD's twenty-four and engine_unavailable, the 503 of the engine.
# CR-P3-15 adds internal_error, the 500 an unreadable artifact body answers (the artifact
# reads of the data plane; no chat operation admits it).
PROBLEM_CODES_NOW = PROBLEM_CODES_AT_HEAD | {"engine_unavailable"} | {"internal_error"}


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


ACTION_PATHS: tuple[str, ...] = _leading_keys(PATHS, 6)


def _at(root: Path, path: Path) -> Path:
    """`path` under `root`: the tree's file for ROOT, a chaos row's copy for another root."""
    return root / path.relative_to(ROOT)


def _rel(path: Path) -> str:
    """A file's path from the repository's root when it lies there, else as given."""
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()


def _key(pointer: str) -> str:
    """The key a one-segment JSON pointer names: `/~1runs` is `/runs`."""
    return pointer.removeprefix("/").replace("~1", "/").replace("~0", "~")


def _check_domain(domain: str) -> None:
    """The reader holds one domain: a call naming another stops it."""
    if domain != DOMAIN:
        raise ValueError(f"the chat reader reads {DOMAIN!r}, not {domain!r}")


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


def _target_of(ref: str, base: Path) -> tuple[Path, str]:
    """The file a `$ref` names, resolved, and its pointer; the file is not read here."""
    name, _, pointer = ref.partition("#")
    file = base.resolve() if not name else (base.parent / name).resolve()
    return file, pointer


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
    """`node` with its local `$ref` followed (D17): the target, its siblings merged over it.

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
    file, found = _target_of(node["$ref"], base)
    return file == target.resolve() and found == pointer


def _pair_refers(pair: tuple[Any, Path], target: Path, pointer: str) -> bool:
    """Whether a raw property (with its file) is a `$ref` that names `pointer` in `target`."""
    node, file = pair
    return _refers(node, file, target, pointer)


def nullable_ref(pair: tuple[Any, Path], target: Path, pointer: str) -> bool:
    """Whether a raw property is nullable by a `$ref` to `pointer` in `target`: a `$ref` beside
    no `type`, or the one non-null member of an anyOf or oneOf of exactly two whose other member
    is `type: 'null'` (the form the checker accepts; ruling 0052)."""
    node, file = pair
    if not isinstance(node, dict):
        return False
    joined = [key for key in ("anyOf", "oneOf") if key in node]
    if not joined:
        return _refers(node, file, target, pointer)
    members = node[joined[0]] if len(joined) == 1 else None
    if not (isinstance(members, list) and len(members) == 2):
        return False
    nulls = [member for member in members if member == {"type": "null"}]
    refs = [member for member in members if member != {"type": "null"}]
    return len(nulls) == 1 and len(refs) == 1 and _refers(refs[0], file, target, pointer)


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


def _base(root: Path = ROOT, domain: str = DOMAIN) -> Path:
    """The path file of the domain under `root`: the file its `$ref`s and examples lead from."""
    _check_domain(domain)
    return _at(root, PATHS)


def operations(root: Path = ROOT, domain: str = DOMAIN) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over the keys of the path file, in the file's order; none when
    the file is absent."""
    path = _base(root, domain)
    if not path.is_file():
        return []
    found: list[tuple[str, str, dict[str, Any]]] = []
    for route, item in load(path).items():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found.append((method.upper(), str(route), operation))
    return found


def _counted(root: Path = ROOT, domain: str = DOMAIN) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations, asserted to be their count (D17): the premise of each row needing them."""
    found = operations(root, domain)
    assert len(found) == COUNT, (
        f"premise: the chat path file holds {len(found)} operations, expected {COUNT}"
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


def _responses(operation: dict[str, Any]) -> dict[str, Any]:
    """The operation's responses keyed by status as text (a YAML 200 key is an int)."""
    responses = operation.get("responses", {})
    if not isinstance(responses, dict):
        return {}
    return {str(status): spelled for status, spelled in responses.items()}


def _response_at(
    operation: dict[str, Any], status: str, root: Path = ROOT
) -> tuple[Any, Path] | None:
    """The response at `status` with its `$ref` followed, and the file it is declared in."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else _follow(spelled, _base(root))


def response(operation: dict[str, Any], status: str, root: Path = ROOT) -> Any:
    """The dereferenced response of `operation` at `status`; None when it documents none."""
    spelled = _responses(operation).get(status)
    return None if spelled is None else deref(spelled, _base(root))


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
    operation: dict[str, Any], status: str, root: Path = ROOT
) -> tuple[dict[str, Any], Path] | None:
    """The body schema of the response at `status`, its `$ref`s followed, and its file; None when
    the response documents no schema that is a mapping."""
    found = _response_at(operation, status, root)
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


def request_written(operation: dict[str, Any], base: Path) -> tuple[Any, Path] | None:
    """The JSON body schema of the operation's request as it is WRITTEN, and its file; None when
    the operation takes no such body."""
    body = operation.get("requestBody")
    if body is None:
        return None
    node, file = _follow(body, base)
    chosen = _media(node)
    if chosen is None or not isinstance(chosen[1], dict):
        return None
    return chosen[1].get("schema"), file


def request_schema(operation: dict[str, Any], base: Path) -> tuple[dict[str, Any], Path] | None:
    """The JSON body schema of the operation's request, its `$ref`s followed, and its file; None
    when the operation takes no such body."""
    written = request_written(operation, base)
    if written is None:
        return None
    schema, file = _follow(written[0], written[1])
    return (schema, file) if isinstance(schema, dict) else None


def code_property(
    operation: dict[str, Any], status: str, root: Path = ROOT
) -> tuple[dict[str, Any], set[str]] | None:
    """The `code` property of the body at `status`, merged over allOf, and the values it admits
    (the intersection over allOf, so a Problem over core's Problem admits only the domain's codes);
    None when the response documents no body schema."""
    found = _schema_at(operation, status, root)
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


def _declarations(root: Path = ROOT) -> list[tuple[str, str]]:
    """(operationId, x-kroker-permission) for every operation of every control-plane path file."""
    found: list[tuple[str, str]] = []
    for file in sorted(_at(root, PATHS).parent.glob("*.yaml")):
        for item in load(file).values():
            if not isinstance(item, dict):
                continue
            for method, operation in item.items():
                if method in METHODS and isinstance(operation, dict):
                    permission = str(operation.get("x-kroker-permission"))
                    found.append((str(operation.get("operationId")), permission))
    return found


def oracle_names(root: Path = ROOT) -> set[str]:
    """The names the oracle holds: the keys of `permissions:` and of `pseudo_permissions:`."""
    document = load(_at(root, PERMISSIONS))
    return set(document.get("permissions", {})) | set(document.get("pseudo_permissions", {}))


def inventory_rows(root: Path = ROOT, domain: str = DOMAIN) -> list[dict[str, Any]]:
    """The rows of the domain's section of the inventory: operation_id, method, path (the query
    and the parenthetical after it cut), query, permission (its parenthetical cut), marks (split
    on `; `, the empty cell none), serves and cr. The row is cut of its two outer pipes only, so
    an empty LAST cell is kept. The table's `\\|` is one pipe inside a cell. A section the
    inventory does not hold gives no rows."""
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


def _named(root: Path = ROOT, name: str = "") -> Path:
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
    prefix = f"./paths/{DOMAIN}.yaml#"
    targets: set[str] = set()
    for item in load(_at(root, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith(prefix):
            targets.add(_key(ref.partition("#")[2]))
    return targets


def _dicts(node: Any, pointer: str) -> list[tuple[str, dict[str, Any]]]:
    """Every mapping under `node`, with its pointer in its document."""
    found: list[tuple[str, dict[str, Any]]] = []
    if isinstance(node, dict):
        found.append((pointer, node))
        for key, value in node.items():
            found.extend(_dicts(value, f"{pointer}/{key}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(_dicts(value, f"{pointer}/{index}"))
    return found


def _example_files(root: Path = ROOT) -> list[Path]:
    """Every file under the domain's examples directory, in order; none when it is absent."""
    directory = _at(root, EXAMPLES)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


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


# H01 — D2, D17: the path file's six items EQUAL the root's six $ref targets and the inventory's six
# paths; the ten (operationId, METHOD, path) EQUAL the inventory's ten rows; four items hold two
# operations and two hold one; NO item is EMPTY - the full-surface tooth (G4 (b)). The name stays.
def test_h01_the_path_file_holds_the_roots_refs_the_inventorys_ten_and_no_empty_item() -> None:
    found = _counted(ROOT, DOMAIN)
    failures: list[str] = []
    document = load(_base(ROOT))
    keys = [str(key) for key in document]
    if not keys:
        failures.append("the path file holds no item to walk")
    if len(keys) != 6:
        failures.append(f"the path file holds {len(keys)} items, expected six")
    targets = _targets(ROOT)
    if set(keys) != targets:
        failures.append(
            f"the path file's keys {sorted(set(keys) ^ targets)} are not the root's $ref targets"
        )
    rows = inventory_rows(ROOT, DOMAIN)
    if len(rows) != COUNT:
        failures.append(f"the inventory names {len(rows)} rows, expected {COUNT}")
    if set(keys) != {row["path"] for row in rows}:
        failures.append("the path file's keys are not the inventory's six paths")
    expected = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    actual = {(op.get("operationId"), method, path) for method, path, op in found}
    for item in sorted(expected - actual, key=str):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    for item in sorted(actual - expected, key=str):
        failures.append(f"{item} is declared, and no inventory row names it")
    held: list[int] = []
    for key in keys:
        spelled = document.get(key)
        count = len([m for m in spelled if m in METHODS]) if isinstance(spelled, dict) else 0
        if count == 0:
            failures.append(f"{key} is EMPTY: the item holds no operation")
        held.append(count)
    if sorted(held) != [1, 1, 2, 2, 2, 2]:
        failures.append(f"the items hold {sorted(held)}, expected four with two and two with one")
    assert failures == []


# H02 — D3: each of the ten: the operationId's shape (chat_<verb><Object>), exactly one tag, the
# file's own (chat), a summary, a documented 4xx, and a security of its own or the root's; each
# x-kroker-permission EQUALS its inventory row's and is a key of the oracle's permissions: or
# pseudo_permissions:; the two chat permissions are declared by T052's operations and by no other.
def test_h02_each_of_the_ten_declares_what_the_conventions_require() -> None:
    found = _counted(ROOT, DOMAIN)
    failures: list[str] = []
    rows = {row["operation_id"]: row for row in inventory_rows(ROOT, DOMAIN)}
    oracle = oracle_names(ROOT)
    root_security = load(_at(ROOT, OPENAPI)).get("security")
    for method, path, op in found:
        label = f"{method} {path}"
        operation_id = op.get("operationId")
        if not (
            isinstance(operation_id, str)
            and OPERATION_ID.match(operation_id)
            and operation_id.startswith(f"{DOMAIN}_")
        ):
            failures.append(f"{label}: operationId {operation_id!r} is not chat_<verb><Object>")
        if op.get("tags") != [DOMAIN]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected exactly [chat]")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: no summary")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label}: documents no 4xx response")
        security = op.get("security", root_security)
        if not (isinstance(security, list) and security):
            failures.append(f"{label}: no security of its own or the root's")
        permission = op.get("x-kroker-permission")
        row = rows.get(str(operation_id))
        if row is None:
            failures.append(f"{label}: no inventory row names {operation_id!r}")
        elif permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, the inventory names "
                f"{row['permission']!r}"
            )
        if permission not in oracle:
            failures.append(f"{label}: {permission!r} is a key of neither oracle map")
    declared = _declarations(ROOT)
    for permission in ("chat.post", "chat.manage"):
        names = sorted(op_id for op_id, name in declared if name == permission)
        wanted = sorted(
            str(row["operation_id"]) for row in rows.values() if row["permission"] == permission
        )
        if names != wanted:
            failures.append(f"{permission} is declared by {names}, the inventory names {wanted}")
    assert failures == []


# H03 — D4: the marks, read from the operations: x-kroker-principal person on the confirm and the
# cancel and on none else; a REQUIRED Idempotency-Key on the create, the post and the confirm and on
# NONE of the other seven; x-kroker-editable true and a REQUIRED If-Match on the update;
# x-kroker-parity /chat on the post ALONE (F-T52-5), and the route it names is one today's code
# serves (todays_routes, an added clause); NO operation carries x-kroker-starts-work or
# x-kroker-public.
def test_h03_the_marks_are_the_contracts_and_the_parity_route_is_the_post_s_alone() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    by_id = _ops_by_id(found)
    failures: list[str] = []
    if not by_id:
        failures.append("the ten operations walked are empty")
    person = {"chat_confirmCard", "chat_cancelCard"}
    keyed = {"chat_createThread", "chat_postMessage", "chat_confirmCard"}
    for operation_id, (_, _, op) in sorted(by_id.items()):
        principal = op.get("x-kroker-principal")
        if (principal == "person") != (operation_id in person):
            failures.append(f"{operation_id}: x-kroker-principal is {principal!r}")
        header = _header(op, "Idempotency-Key", base)
        required = header is not None and header.get("required") is True
        if required != (operation_id in keyed):
            failures.append(f"{operation_id}: Idempotency-Key required is {required}")
        expected_parity = "/chat" if operation_id == "chat_postMessage" else None
        if op.get(PARITY) != expected_parity:
            failures.append(
                f"{operation_id}: x-kroker-parity is {op.get(PARITY)!r}, "
                f"expected {expected_parity!r}"
            )
        if "x-kroker-starts-work" in op:
            failures.append(f"{operation_id} carries x-kroker-starts-work")
        if "x-kroker-public" in op:
            failures.append(f"{operation_id} carries x-kroker-public")
    if_match_offenders = [
        operation_id
        for operation_id, (_, _, op) in sorted(by_id.items())
        if operation_id != "chat_updateThread" and _header(op, "If-Match", base) is not None
    ]
    if if_match_offenders:
        failures.append(f"If-Match is taken by {if_match_offenders}, not by the update alone")
    update = by_id.get("chat_updateThread")
    if update is None:
        failures.append("no chat_updateThread operation")
    else:
        op = update[2]
        if op.get("x-kroker-editable") is not True:
            failures.append("chat_updateThread is not x-kroker-editable: true")
        if_match = _header(op, "If-Match", base)
        if if_match is None or if_match.get("required") is not True:
            failures.append("chat_updateThread takes no REQUIRED If-Match")
    routes, _ = todays_routes(ROOT)
    live = {(route.method, route.path) for route in routes}
    if ("post", "/chat") not in live:
        failures.append("the parity route POST /chat is one today's code does not serve")
    assert failures == []


# H04 — D5, D6: every code enum under the ten operations' problem responses is a subset of core's
# ProblemCode; the registry's enum EQUALS the twenty-four it held at HEAD 97974d75e1 and
# engine_unavailable (CR-P3-06). The name stays.
def test_h04_the_refusals_codes_are_registered_and_the_registry_holds_its_twenty_four() -> None:
    found = _counted(ROOT, DOMAIN)
    failures: list[str] = []
    core = load(_at(ROOT, CORE))
    registry = core.get("ProblemCode", {}).get("enum")
    registered = {str(item) for item in registry} if isinstance(registry, list) else set()
    if registered != PROBLEM_CODES_NOW:
        failures.append(
            f"the registry holds {sorted(registered ^ PROBLEM_CODES_NOW)} differently from HEAD+CR"
        )
    walked = 0
    for method, path, op in found:
        for status in _responses(op):
            if not status.startswith(("4", "5")):
                continue
            walked += 1
            found_schema = _schema_at(op, status, ROOT)
            if found_schema is None:
                failures.append(f"{method} {path} {status}: no body schema")
                continue
            schema, file = found_schema
            values = _code_values(_inline(schema, file))
            if not values:
                failures.append(f"{method} {path} {status}: its code admits no value")
            for value in sorted(values - registered):
                failures.append(f"{method} {path} {status}: {value} is not registered")
    if walked == 0:
        failures.insert(0, "the problem responses walked are empty")
    assert failures == []
