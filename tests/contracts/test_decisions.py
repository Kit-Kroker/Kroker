"""The control plane's decisions operations against the inventory and the contract's rules (T048,
reconciled by T049).

This file holds the reader (D11, reconciled by D13 of
`.workspace/tmp/2026-11-30-p7-T049-contract.md`) and the rows H01 to H09 of
`.workspace/tmp/2026-11-30-p7-T048-contract.md`, Parts B and D. It pins the path file
`api/control-plane/paths/decisions.yaml` (eight operations: T048's three, and T049's five under
`/proposals`) against the rows of section `paths/decisions.yaml` of
`.specify/specs/027-p7-console/contracts/control-plane.md`: H01 the path file's keys against the
root's references and the inventory's paths, and the five under `/proposals` holding one operation
each; H02 and H03 T048's operations against the inventory and D3; H04 and H05 the marks and the
idempotency key; H06 to H09 the 401s, the permissions and the two refusals of the answer. H05, H07
and H08 read T048's three operations, the paths not under `/proposals`. T049's rows H17 to H28 are
in `test_decisions_proposals.py`, which takes this file's reader. The reader loads YAML with
`yaml.safe_load`, follows local `$ref`s, and runs no Node and no bundler. The card, the list, the
request, the result and the cross-cutting rows are in `test_decisions_documents.py`, which takes
this file's reader. At RED the rows that open on the operations' premise (eight) fail on today's
tree, as does H01: the path file's five proposal items are empty mappings. The refusals are
qa-chaos's, in `test_decisions_chaos.py`.
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
PATHS = ROOT / "api" / "control-plane" / "paths" / "decisions.yaml"
SCHEMAS = ROOT / "api" / "control-plane" / "components" / "schemas"
EXAMPLES = ROOT / "api" / "examples" / "control-plane" / "decisions"
INVENTORY = ROOT / ".specify" / "specs" / "027-p7-console" / "contracts" / "control-plane.md"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
OPENAPI = ROOT / "api" / "control-plane" / "openapi.yaml"
CORE = SCHEMAS / "core" / "core.yaml"
SPEC = ROOT / ".specify" / "specs" / "027-p7-console"
TASKS = SPEC / "tasks.md"
DOMAIN = "decisions"
COUNT = 8
OWN_COUNT = 3
PROPOSAL_COUNT = 5
SECTION_ROWS = 8
LIST_PATH = "/decisions"
GET_PATH = "/decisions/{decision_id}"
ANSWER_PATH = "/decisions/{decision_id}/answer"
PROPOSALS = "/proposals"
PROPOSAL_PATH = "/proposals/{proposal_id}"
MEASURE_PATH = "/proposals/{proposal_id}/measure"
APPLY_PATH = "/proposals/{proposal_id}/apply"
DISMISS_PATH = "/proposals/{proposal_id}/dismiss"
PARITY = "x-kroker-parity"
OLD_ROUTES = ("/inbox", "/runs/{run_id}/answer", "/runs/{run_id}/decide")
MARKER = "x-kroker-content-class"
CLASSES = ("B", "C", "D")
MAX_REF_HOPS = 50
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})
OPERATION_ID = re.compile(r"^[a-z][a-z0-9]*(?:[A-Z][a-z0-9]+)*_[a-z]+[A-Z][A-Za-z0-9]*$")
ROW_SPLIT = re.compile(r"(?<!\\)\|")
SCENARIO_DEFINITION = re.compile(r"\*\*(AS-[A-Z][A-Z0-9]*-\d+)\*\*")
TASK_LINE = re.compile(r"^- \[[ x]\] T048 .*$", re.MULTILINE)
RANGE_TOKEN = re.compile(r"^AS-([A-Z][A-Z0-9]*)-(\d+)…(\d+)$")
NAMED_TOKEN = re.compile(r"^AS-([A-Z][A-Z0-9]*)-(\d+)$")
NUMBER_TOKEN = re.compile(r"^\d+$")
EXPECTED_MARKS: dict[tuple[str, str], set[str]] = {
    ("GET", LIST_PATH): {"par"},
    ("GET", GET_PATH): set(),
    ("POST", ANSWER_PATH): {"P", "I", "par"},
}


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


def _check_domain(domain: str) -> None:
    """The reader holds one domain: a call naming another stops it."""
    if domain != DOMAIN:
        raise ValueError(f"the decisions reader reads {DOMAIN!r}, not {domain!r}")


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
    """`node` with its local `$ref` followed (D11): the target, its siblings merged over it.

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


def _refers(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a mapping is a `$ref` that names `pointer` in the file `target`."""
    if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
        return False
    _, file, found = _locate(node["$ref"], base)
    return file.resolve() == target and found == pointer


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


def operations(root: Path = ROOT, domain: str = DOMAIN) -> list[tuple[str, str, dict[str, Any]]]:
    """(METHOD, path, operation) over the keys of the path file, in the file's order."""
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path, item in load(_base(root, domain)).items():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found.append((method.upper(), path, operation))
    return found


def _counted(root: Path = ROOT, domain: str = DOMAIN) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations, asserted to be their count (D11): the premise of each row needing them."""
    found = operations(root, domain)
    assert len(found) == COUNT, (
        f"premise: the decisions path file holds {len(found)} operations, expected {COUNT}"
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


def _admits(
    operation: dict[str, Any], status: str, code: str, root: Path = ROOT, domain: str = DOMAIN
) -> bool:
    """Whether the body of the response at `status` admits `code` as its `code` property."""
    found = code_property(operation, status, root, domain)
    return found is not None and code in found[1]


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


def inventory_rows(root: Path = ROOT, domain: str = DOMAIN) -> list[dict[str, Any]]:
    """The rows of the domain's section of the inventory: operation_id, method, path (the query
    and the parenthetical after it cut), query, permission (its parenthetical cut), marks (split
    on `; `, the empty cell none), serves and cr. The table's `\\|` is one pipe inside a cell. A
    section the inventory does not hold gives no rows."""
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
        cells = [
            cell.strip().replace("\\|", "|") for cell in ROW_SPLIT.split(line.strip().strip("|"))
        ]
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


def own_rows(root: Path = ROOT, domain: str = DOMAIN) -> list[dict[str, Any]]:
    """The inventory rows that are T048's: the paths not under /proposals (T049's five are not)."""
    return [row for row in inventory_rows(root, domain) if not row["path"].startswith(PROPOSALS)]


def oracle_names(root: Path = ROOT) -> set[str]:
    """The names the oracle holds: the keys of `permissions:` and of `pseudo_permissions:`."""
    document = load(_at(root, PERMISSIONS))
    return set(document.get("permissions", {})) | set(document.get("pseudo_permissions", {}))


def oracle_roles(root: Path = ROOT) -> set[str]:
    """The role ids the oracle lists, as its `roles:` holds them."""
    document = load(_at(root, PERMISSIONS))
    return {str(role["id"]) for role in document.get("roles", []) if isinstance(role, dict)}


def named_schema(root: Path = ROOT, *, name: str) -> Path:
    """The file of the domain's schema `name`: one schema per file, the file named for it (D1)."""
    return _at(root, SCHEMAS / DOMAIN / f"{name}.yaml")


def _documents(root: Path = ROOT, domain: str = DOMAIN) -> list[tuple[Path, Any]]:
    """The domain's path file and every file of its schemas directory, each loaded: the documents
    a row reads. A schemas directory the tree does not hold adds no file."""
    _check_domain(domain)
    files = [_base(root, domain)]
    schemas = _at(root, SCHEMAS / domain)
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


def _example_files(root: Path = ROOT, domain: str = DOMAIN) -> list[Path]:
    """Every file under the domain's examples directory, in order; none when it is absent."""
    _check_domain(domain)
    directory = _at(root, EXAMPLES)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.is_file())


def _targets(root: Path = ROOT, domain: str = DOMAIN) -> set[str]:
    """The keys the root document's `$ref`s into the domain's path file name, by JSON pointer."""
    _check_domain(domain)
    prefix = f"./paths/{domain}.yaml#"
    targets: set[str] = set()
    for item in load(_at(root, OPENAPI)).get("paths", {}).values():
        ref = item.get("$ref") if isinstance(item, dict) else None
        if isinstance(ref, str) and ref.startswith(prefix):
            targets.add(_key(ref.partition("#")[2]))
    return targets


def parity_values(root: Path = ROOT) -> dict[str, list[str]]:
    """The `x-kroker-parity` routes of the domain's operations, by operationId, each read as a list:
    a string is one route, a list is its routes (scripts/contracts/parity.py, parity_mentions).
    The form itself is H04's to read; a value that is no route is left out here."""
    values: dict[str, list[str]] = {}
    for _, _, operation in operations(root, DOMAIN):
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


def task_scenarios(root: Path = ROOT) -> set[str]:
    """The scenarios T048's line in tasks.md names after `Examples for`, ranges written out: a
    range of two numbers is every id between them, and a bare number takes the area before it."""
    match = TASK_LINE.search(_at(root, TASKS).read_text(encoding="utf-8"))
    if match is None or "Examples for " not in match.group(0):
        return set()
    segment = match.group(0).split("Examples for ", 1)[1].split(" (each", 1)[0]
    named: set[str] = set()
    area = ""
    for token in (item.strip() for item in segment.split(",")):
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


def _marks(operation: dict[str, Any], base: Path) -> set[str]:
    """The marks an operation carries, read from it: P for a person-only principal, I for the
    Idempotency-Key header, E for If-Match, par for the parity extension (D4)."""
    marks: set[str] = set()
    if operation.get("x-kroker-principal") == "person":
        marks.add("P")
    if _header(operation, "Idempotency-Key", base) is not None:
        marks.add("I")
    if _header(operation, "If-Match", base) is not None:
        marks.add("E")
    if PARITY in operation:
        marks.add("par")
    return marks


# H01 — D2, D13: the path file's keys equal the root's eight $ref targets into it
# (openapi.yaml:107-121) and the inventory section's eight paths; each of the five under
# /proposals holds ONE operation, T049's (D13). Today the five are empty mappings, so this row
# fails on them and passes at GREEN; that the three T048 path items hold one is H02's premise.
def test_h01_the_path_file_holds_the_roots_references_and_the_inventorys_paths() -> None:
    targets = _targets(ROOT, DOMAIN)
    keys = set(load(_base(ROOT, DOMAIN)))
    rows = inventory_rows(ROOT, DOMAIN)
    inventory = {row["path"] for row in rows}
    holding = [path for _, path, _ in operations(ROOT, DOMAIN)]
    failures: list[str] = []
    if not targets:
        failures.append("the root holds no $ref into paths/decisions.yaml")
    if keys != targets:
        failures.append(
            f"the path file's keys are {sorted(keys)}, "
            f"the root's references into it are {sorted(targets)}"
        )
    if len(rows) != SECTION_ROWS:
        failures.append(f"the inventory section holds {len(rows)} rows, expected {SECTION_ROWS}")
    if keys != inventory:
        failures.append(
            f"the path file's keys are {sorted(keys)}, "
            f"the inventory's paths are {sorted(inventory)}"
        )
    for path in sorted(keys):
        if path.startswith(PROPOSALS):
            count = holding.count(path)
            if count != 1:
                failures.append(f"{path} holds {count} operations, and T049 holds one there")
    assert failures == []


# H02 — D2, D13: the operations under the paths not under /proposals are the inventory's rows of
# T048: their count is OWN_COUNT (three), their (operationId, METHOD, path) set equals the rows'.
# The premise is the eight of the path file; the five under /proposals are H17's, not this row's.
def test_h02_the_operations_are_the_inventory_rows() -> None:
    found = _counted(ROOT, DOMAIN)
    declared = {
        (op.get("operationId"), method, path)
        for method, path, op in found
        if not path.startswith(PROPOSALS)
    }
    rows = own_rows(ROOT, DOMAIN)
    named = {(row["operation_id"], row["method"], row["path"]) for row in rows}
    failures: list[str] = []
    if len(rows) != OWN_COUNT:
        failures.append(f"the inventory holds {len(rows)} rows of T048, expected {OWN_COUNT}")
    for item in sorted(declared - named, key=str):
        failures.append(f"{item} is declared, and no inventory row names it")
    for item in sorted(named - declared, key=str):
        failures.append(f"{item} is an inventory row, and no operation declares it")
    assert failures == []


# H03 — D3: each operation: an operationId of the shape <domain>_<verb><Object> in the decisions
# domain; its one tag, decisions; a summary; a permission, non-empty and a key of the oracle's two
# maps; a documented 4xx; a security requirement of its own or the root's, naming the root's
# schemes.
def test_h03_each_operation_declares_what_the_conventions_require() -> None:
    found = _counted(ROOT, DOMAIN)
    root = load(_at(ROOT, OPENAPI))
    root_security = root.get("security")
    schemes = set(root.get("components", {}).get("securitySchemes", {}))
    permissions = oracle_names(ROOT)
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        oid = op.get("operationId")
        if not isinstance(oid, str) or not OPERATION_ID.match(oid):
            failures.append(f"{label}: operationId {oid!r} is not <domain>_<verb><Object>")
        elif not oid.startswith(f"{DOMAIN}_"):
            failures.append(f"{label}: operationId {oid!r} is not in the decisions domain")
        if op.get("tags") != [DOMAIN]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected ['decisions']")
        summary = op.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            failures.append(f"{label}: no summary")
        permission = op.get("x-kroker-permission")
        if not isinstance(permission, str) or not permission:
            failures.append(f"{label}: x-kroker-permission is {permission!r}")
        elif permission not in permissions:
            failures.append(f"{label}: {permission!r} is not a key of the oracle's maps")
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


# H04 — D4: the marks, read from the operations: the list carries parity /inbox and no other mark;
# the answer carries P, I and parity as a LIST of exactly the two run paths; the get carries none;
# no operation carries x-kroker-editable, x-kroker-starts-work, x-kroker-capability or
# x-kroker-public; none takes If-Match or documents a 412 (F-T48-1, F-T48-5).
def test_h04_the_marks_are_the_inventorys_and_the_parity_routes_are_carried() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT, DOMAIN)
    values = parity_values(ROOT)
    failures: list[str] = []
    for (method, path), expected in EXPECTED_MARKS.items():
        label = f"{method} {path}"
        op = _find(found, method, path)
        if op is None:
            failures.append(f"{label} is not an operation of the path file")
            continue
        marks = _marks(op, base)
        if marks != expected:
            failures.append(
                f"{label} carries the marks {sorted(marks)}, the inventory gives {sorted(expected)}"
            )
    listing = _find(found, "GET", LIST_PATH)
    if listing is not None:
        if listing.get(PARITY) != OLD_ROUTES[0]:
            failures.append(
                f"GET {LIST_PATH} holds {PARITY} {listing.get(PARITY)!r}, "
                f"expected the bare path {OLD_ROUTES[0]!r}"
            )
        routes = values.get(str(listing.get("operationId")), [])
        if routes != [OLD_ROUTES[0]]:
            failures.append(f"GET {LIST_PATH} carries the routes {routes}, expected one bare path")
    answer = _find(found, "POST", ANSWER_PATH)
    if answer is not None:
        raw = answer.get(PARITY)
        if not isinstance(raw, list) or sorted(raw) != sorted(OLD_ROUTES[1:]):
            failures.append(
                f"POST {ANSWER_PATH} holds {PARITY} {raw!r}, expected a list of the two run paths"
            )
        routes = values.get(str(answer.get("operationId")), [])
        if sorted(routes) != sorted(OLD_ROUTES[1:]):
            failures.append(
                f"POST {ANSWER_PATH} carries the routes {routes}, not the two run paths"
            )
    for method, path, op in found:
        label = f"{method} {path}"
        for mark in ("x-kroker-editable", "x-kroker-starts-work", "x-kroker-capability"):
            if mark in op:
                failures.append(f"{label} carries {mark}, and the inventory gives it no mark")
        if "x-kroker-public" in op:
            failures.append(f"{label} carries x-kroker-public, and no row is public")
        if "412" in _responses(op):
            failures.append(f"{label} documents a 412, and the inventory gives it no E")
    assert failures == []


# H05 — D4 (I): the answer takes a REQUIRED Idempotency-Key header and documents a 409 that admits
# idempotency_mismatch; no other operation takes the key or documents a 409 (F-T48-5).
def test_h05_the_answer_takes_the_key_and_documents_a_conflict_and_no_other_does() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT, DOMAIN)
    answer = _find(found, "POST", ANSWER_PATH)
    assert answer is not None, f"premise: the path file holds no POST {ANSWER_PATH}"
    failures: list[str] = []
    header = _header(answer, "Idempotency-Key", base)
    if header is None:
        failures.append("the answer takes no Idempotency-Key header")
    elif header.get("required") is not True:
        failures.append("the answer's Idempotency-Key header is not required")
    if not _admits(answer, "409", "idempotency_mismatch", ROOT, DOMAIN):
        failures.append("the answer's 409 admits no idempotency_mismatch")
    for method, path, op in found:
        if path.startswith(PROPOSALS):
            continue
        if (method, path) == ("POST", ANSWER_PATH):
            continue
        label = f"{method} {path}"
        if _header(op, "Idempotency-Key", base) is not None:
            failures.append(f"{label} takes Idempotency-Key, and the inventory gives it no I")
        if response(op, "409", ROOT, DOMAIN) is not None:
            failures.append(f"{label} documents a 409, and the inventory gives it none")
    assert failures == []


# H06 — D4 (401): every operation of the three, none public, documents a 401.
def test_h06_every_operation_documents_a_401_and_none_is_public() -> None:
    found = _counted(ROOT, DOMAIN)
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        if response(op, "401", ROOT, DOMAIN) is None:
            failures.append(f"{label} is authenticated and documents no 401")
        if op.get("x-kroker-public") is True or op.get("security") == []:
            failures.append(f"{label} is public, and the inventory names no public row")
    assert failures == []


# H07 — D5: each operation's x-kroker-permission equals its inventory row's, and is a key of the
# oracle's `permissions:` or of its `pseudo_permissions:` (the two maps; D11).
def test_h07_each_permission_is_its_inventory_rows_and_an_oracle_key() -> None:
    found = _counted(ROOT, DOMAIN)
    rows = {(row["method"], row["path"]): row for row in own_rows(ROOT, DOMAIN)}
    oracle = oracle_names(ROOT)
    failures: list[str] = []
    for method, path, op in found:
        if path.startswith(PROPOSALS):
            continue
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
            failures.append(f"{label}: {permission!r} is a key of neither oracle map")
    assert failures == []


# H08 — D6, F-T48-14: the answer's 403 admits exactly not_a_person, automation_context,
# not_in_mapped_role and csrf_rejected, as an open enum; no other operation documents a 403.
def test_h08_the_answer_refuses_four_ways_and_no_other_operation_refuses() -> None:
    found = _counted(ROOT, DOMAIN)
    answer = _find(found, "POST", ANSWER_PATH)
    assert answer is not None, f"premise: the path file holds no POST {ANSWER_PATH}"
    failures: list[str] = []
    located = code_property(answer, "403", ROOT, DOMAIN)
    if located is None:
        failures.append("the answer's 403 documents no body schema")
    else:
        code, values = located
        expected = {"not_a_person", "automation_context", "not_in_mapped_role", "csrf_rejected"}
        if values != expected:
            failures.append(f"the answer's 403 admits {sorted(values)}, expected the four codes")
        if not _open_enum(code):
            failures.append("the answer's 403 code is not an open enum (an enum, x-open-enum true)")
    for method, path, op in found:
        if path.startswith(PROPOSALS):
            continue
        if (method, path) == ("POST", ANSWER_PATH):
            continue
        if response(op, "403", ROOT, DOMAIN) is not None:
            failures.append(f"{method} {path} documents a 403, and the inventory gives it none")
    assert failures == []


# H09 — D6, F-T48-14: the answer's 409 admits exactly decision_stale and idempotency_mismatch, as
# an open enum.
def test_h09_the_answer_conflicts_two_ways_as_an_open_enum() -> None:
    found = _counted(ROOT, DOMAIN)
    answer = _find(found, "POST", ANSWER_PATH)
    assert answer is not None, f"premise: the path file holds no POST {ANSWER_PATH}"
    failures: list[str] = []
    located = code_property(answer, "409", ROOT, DOMAIN)
    if located is None:
        failures.append("the answer's 409 documents no body schema")
    else:
        code, values = located
        if values != {"decision_stale", "idempotency_mismatch"}:
            failures.append(f"the answer's 409 admits {sorted(values)}, expected two codes")
        if not _open_enum(code):
            failures.append("the answer's 409 code is not an open enum (an enum, x-open-enum true)")
    assert failures == []
