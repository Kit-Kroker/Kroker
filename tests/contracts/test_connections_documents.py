"""The connections domain's documents plane (T060): the response sets, the problem schemas, the
entities, the examples, the five scenarios, the ETag's round trip, the contract's own words in the
examples, and the routing's project parameter.

Complements `test_connections.py`, which holds the reader and the rows H01 to H09 of
`.workspace/tmp/2026-12-06-p7-T060-contract.md`, Part D. This file holds H10 to H17 of the same
contract: the response sets of the fifteen operations (D8), the six problem schemas and the codes
they admit (D6), the entities and their classes (D1 (b), D6, D8), the examples (D7), the five
scenarios (D7), the ETag round trip (D4, E), the examples' own words (D8, D7) and the routing's
project parameter (D2, F-T60-6). It takes the reader from `test_connections.py` by name. A row that
needs a document the tree does not hold fails by an assertion naming it, never by an exception.
"""

import re
from pathlib import Path
from typing import Any

from tests.contracts import test_connections as reader
from tests.contracts.test_connections import (
    _at,
    _code_values,
    _example_files,
    _fifteen,
    _header,
    _inline,
    _locate,
    _nodes,
    _rel,
    _responses,
    _schema,
    deref,
    free_text,
    inventory_rows,
    load,
    response,
)

MARKER = "x-kroker-content-class"

# D8's table, the response sets of the fifteen operations, read by operationId.
STATUSES: dict[str, set[str]] = {
    "connections_listConnections": {"200", "401"},
    "connections_createConnection": {"201", "401", "403", "409", "422"},
    "connections_getConnection": {"200", "401", "404"},
    "connections_updateConnection": {"200", "401", "403", "404", "412", "422"},
    "connections_deleteConnection": {"204", "401", "403", "404"},
    "connections_getBindings": {"200", "401", "404"},
    "connections_updateBindings": {"200", "401", "403", "404", "412", "422"},
    "connections_getAgentAccess": {"200", "401", "404"},
    "connections_updateAgentAccess": {"200", "401", "403", "404", "412", "422"},
    "connections_listModels": {"200", "401"},
    "connections_addModelProvider": {"201", "401", "403", "409", "422"},
    "connections_getRouting": {"200", "401", "404"},
    "connections_updateRouting": {"200", "401", "403", "404", "412", "422"},
    "connections_getBudgets": {"200", "401"},
    "connections_updateBudgets": {"200", "401", "403", "412", "422"},
}

# D6: the domain's SIX problem schemas, MINTED by this task, each with its status and its codes.
PROBLEMS: dict[str, tuple[int, set[str]]] = {
    "Problem401Unauthenticated": (401, {"unauthenticated"}),
    "Problem403PersonOnly": (
        403,
        {"not_a_person", "not_in_mapped_role", "csrf_rejected", "scope_missing"},
    ),
    "Problem404NotFound": (404, {"not_found"}),
    "Problem409IdempotencyMismatch": (409, {"idempotency_mismatch"}),
    "Problem412StaleIfMatch": (412, {"stale_if_match"}),
    "Problem422ValidationFailed": (422, {"validation_failed"}),
}

# D1 (b): the twenty-one entity and body schemas, by name.
ALL_DOCS = (
    "Connection",
    "ConnectionCreate",
    "ConnectionPatch",
    "ConnectionReview",
    "ConnectionPage",
    "Binding",
    "Bindings",
    "BindingsPut",
    "AccessGrant",
    "AgentAccess",
    "AgentAccessPut",
    "ModelSource",
    "ModelSourcePage",
    "ModelProviderCreate",
    "RoutingEntry",
    "Routing",
    "RoutingCheck",
    "RoutingPut",
    "Budget",
    "Budgets",
    "BudgetsPut",
)
# D8: the members each entity holds (at least these; the table's own names).
MEMBERS: dict[str, set[str]] = {
    "Connection": {
        "id",
        "kind",
        "scopes",
        "egress_host",
        "secret_ref",
        "status",
        "detail",
        "connected_by",
        "projects",
        "etag",
    },
    "ConnectionReview": {"scopes", "egress_host", "audit_entry"},
    "Binding": {"connection", "kind", "resource"},
    "Bindings": {"items", "etag"},
    "AgentAccess": {"items", "etag"},
    "ModelSource": {
        "id",
        "kind",
        "masked_credential",
        "models",
        "data_terms",
        "spend_30d",
        "set_by",
        "set_at",
        "projects",
    },
    "ModelProviderCreate": {"kind", "secret_ref", "models", "data_terms"},
    "RoutingEntry": {"role", "model", "source", "fallback"},
    "Routing": {"items", "check", "etag"},
    "RoutingCheck": {"ok", "findings"},
    "Budget": {"scope", "project", "month", "cap", "used"},
    "Budgets": {"items", "etag"},
    "ConnectionPage": {"items", "page"},
    "ModelSourcePage": {"items", "page"},
}
# The request bodies and what each one holds, exactly as D8 names it.
CREATE = "ConnectionCreate"
CREATE_REQUIRED = {"kind", "scopes"}
PATCH = "ConnectionPatch"
PATCH_MEMBERS = {"scopes"}
CREATE_BAN = frozenset({"secret", "secret_ref", "value", "token", "key"})
PROVIDER = "ModelProviderCreate"
PROVIDER_BAN = frozenset({"value", "secret", "key", "token"})
BUDGETS_PUT = "BudgetsPut"
ACCESS_LEVELS = {"none", "read", "write", "test", "comment"}
STATUS_VALUES = {"connected", "needs_attention", "not_connected"}
# The page envelopes' items: each a list of the entity named (D8), the page on the core's PageInfo.
PAGES = ("ConnectionPage", "ModelSourcePage")

# D7: each of the five scenarios the line names stands on exactly one file of this domain's.
SCENARIO_FILES: dict[str, str] = {
    "connections_createConnection.ok.yaml": "AS-CON-01",
    "connections_updateBindings.ok.yaml": "AS-CON-02",
    "connections_updateAgentAccess.ok.yaml": "AS-CON-03",
    "connections_addModelProvider.ok.yaml": "AS-CON-04",
    "connections_updateRouting.model-family-422.yaml": "AS-FAC-10",
}
SCENARIO_ID = re.compile(r"AS-[A-Z0-9]+(?:-[A-Z0-9]+)*")
OK = "ok"
ROUTING = frozenset({"connections_getRouting", "connections_updateRouting"})
# D8's read-to-write pairs of the ETag round trip: each read's ETag is its write's If-Match.
ETAG_PAIRS: dict[str, tuple[str, str, str]] = {
    "connections_getConnection": ("connections_updateConnection", "Connection", "etag"),
    "connections_getBindings": ("connections_updateBindings", "Bindings", "etag"),
    "connections_getAgentAccess": ("connections_updateAgentAccess", "AgentAccess", "etag"),
    "connections_getRouting": ("connections_updateRouting", "Routing", "etag"),
    "connections_getBudgets": ("connections_updateBudgets", "Budgets", "etag"),
}


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (`Connection.yaml` holds `Connection:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _document(name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the connections directory, unwrapped, and its file; None, with the
    failure naming the file, when the tree does not hold it."""
    path = _at(reader.ROOT, reader.SCHEMAS / f"{name}.yaml")
    if not path.is_file():
        failures.append(f"components/schemas/connections/{name}.yaml is absent")
        return None
    return _unwrap(load(path), path), path.resolve()


def _props(body: dict[str, Any], path: Path) -> dict[str, Any]:
    """The properties of a schema, its refs followed at the top; `{}` when it holds none."""
    flat = _inline(body, path)
    props = flat.get("properties") if isinstance(flat, dict) else None
    return props if isinstance(props, dict) else {}


def _raw_props(body: dict[str, Any]) -> dict[str, Any]:
    """The properties a schema holds AS THEY STAND in its file, its `$ref`s not followed: `{}` when
    it holds none. The T059 precedent's reading, for the nodes that are themselves a `$ref`."""
    props = body.get("properties")
    return props if isinstance(props, dict) else {}


def _prop(props: dict[str, Any], name: str) -> dict[str, Any]:
    """The property `name` of a flattened schema, as a mapping; `{}` when it is not there."""
    value = props.get(name)
    return value if isinstance(value, dict) else {}


def _refers(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a mapping is a `$ref` that names `pointer` in the file `target` (resolved)."""
    if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
        return False
    _, file, found = _locate(node["$ref"], base)
    return file == target.resolve() and found == pointer


def _points_at(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a schema is a `$ref` that names `pointer` in `target`, directly or as a member of
    an allOf, oneOf or anyOf."""
    if _refers(node, base, target, pointer):
        return True
    if not isinstance(node, dict):
        return False
    for key in ("allOf", "oneOf", "anyOf"):
        members = node.get(key)
        if isinstance(members, list) and any(
            _refers(member, base, target, pointer) for member in members
        ):
            return True
    return False


def _own_codes(schema_node: Any) -> set[str]:
    """The codes a response's problem schema admits by its OWN object member: the allOf member
    that holds properties (core's Problem reads `code` by a $ref to the registry, not here)."""
    schema = deref(schema_node, reader.PATHS)
    values: set[str] = set()
    members = schema.get("allOf", []) if isinstance(schema, dict) else []
    for member in members:
        if isinstance(member, dict) and "properties" in member:
            values |= _code_values(member)
    return values


def _registry() -> set[str]:
    """The registered codes: the enum of core.yaml's ProblemCode, the twenty-four of HEAD."""
    registry = load(_at(reader.ROOT, reader.CORE)).get("ProblemCode", {}).get("enum")
    return {str(code) for code in registry} if isinstance(registry, list) else set()


def _example_entries(op: dict[str, Any], status: str) -> list[tuple[str, Path, str]] | None:
    """The examples of the response at `status`: (case, file, ref) for each `$ref`; None when the
    response documents no content. A `$ref` that names no file is kept with the path it names,
    which the caller finds absent."""
    body = response(op, status, reader.ROOT)
    content = body.get("content") if isinstance(body, dict) else None
    if not isinstance(content, dict):
        return None
    entries: list[tuple[str, Path, str]] = []
    for media_body in content.values():
        examples = media_body.get("examples") if isinstance(media_body, dict) else None
        if not isinstance(examples, dict):
            continue
        for case, entry in examples.items():
            ref = entry.get("$ref") if isinstance(entry, dict) else None
            if isinstance(ref, str):
                target = (reader.PATHS.parent / ref.partition("#")[0]).resolve()
                entries.append((str(case), target, ref))
    return entries


def _property_names(node: Any) -> set[str]:
    """The names of every `properties` member under `node`: a name held by any branch."""
    names: set[str] = set()
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            names |= {str(name) for name in props}
        for value in node.values():
            names |= _property_names(value)
    elif isinstance(node, list):
        for value in node:
            names |= _property_names(value)
    return names


def _value(name: str) -> Any:
    """The `value` of the example file `name`, or None when the tree does not hold the file."""
    path = _at(reader.ROOT, reader.EXAMPLES / name)
    return load(path).get("value") if path.is_file() else None


def _params(op: dict[str, Any]) -> list[dict[str, Any]]:
    """The operation's parameters, each with its ref followed, as mappings."""
    found: list[dict[str, Any]] = []
    for parameter in op.get("parameters", []):
        resolved = deref(parameter, reader.PATHS)
        if isinstance(resolved, dict):
            found.append(resolved)
    return found


def _text(value: Any) -> str:
    """A value as lowercase text, for the example's own words; an absent value is empty."""
    return str(value).lower() if value is not None else ""


# H10 — D8: the response sets of the fifteen operations EQUAL D8's table, read by operationId; no
# 429 on any; the 412 on the five E rows alone; the 409 on the two I rows alone; no 403 on any read.
# Premise: the fifteen operations.
def test_h10_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    for method, path, op in _fifteen(failures):
        oid = str(op.get("operationId"))
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the fifteen")
            continue
        if declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
        if "429" in declared:
            failures.append(f"{oid} documents a 429, and no operation of the plane does")
        if ("412" in declared) != (oid in reader.IF_MATCH):
            failures.append(f"{oid}: the 412 is {'412' in declared}, the E rows alone carry it")
        if ("409" in declared) != (oid in reader.IDEMPOTENT):
            failures.append(f"{oid}: the 409 is {'409' in declared}, the I rows alone carry it")
        if method == "GET" and "403" in declared:
            failures.append(f"{oid} is a read and documents a 403")
    assert failures == []


# H11 — D6, D1 (b): the six problem schemas of connections/ are MINTED: each an allOf of core's
# Problem and an object; status a const; code a const or an enum, x-open-enum true on each enum;
# the codes of Problem403PersonOnly are its four; every code of every schema is in core's
# ProblemCode (the registry gains nothing); every problem response of the fifteen $refs one of the
# six; no response documents a 429. Premise: the fifteen operations.
def test_h11_the_six_problem_schemas_wrap_core_and_admit_registered_codes() -> None:
    failures: list[str] = []
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    core = _at(reader.ROOT, reader.CORE)
    try:
        for name, (status, wanted) in PROBLEMS.items():
            loaded = _document(name, failures)
            if loaded is None:
                continue
            body, path = loaded
            members = [m for m in body.get("allOf", []) if isinstance(m, dict)]
            if not any(_refers(m, path, core, "/Problem") for m in members):
                failures.append(f"{name} does not wrap core's Problem by allOf")
            obj = next((m for m in members if "properties" in m), {})
            props = obj.get("properties", {})
            if _prop(props, "status").get("const") != status:
                failures.append(f"{name}'s status const is not {status}")
            code = _prop(props, "code")
            enum = code.get("enum")
            codes = {str(c) for c in enum} if isinstance(enum, list) else set()
            if "const" in code:
                codes.add(str(code["const"]))
            if codes != wanted:
                failures.append(f"{name}'s code admits {sorted(codes)}, expected {sorted(wanted)}")
            if isinstance(enum, list) and code.get("x-open-enum") is not True:
                failures.append(f"{name}'s code enum is not x-open-enum: true")
            for item in sorted(codes - registry):
                failures.append(f"{name} admits {item}, which core's ProblemCode does not register")
        for method, where, op in _fifteen(failures):
            if "429" in _responses(op):
                failures.append(f"{method} {where} documents a 429")
            for code_status in _responses(op):
                if not code_status.startswith("4"):
                    continue
                schema = _schema(response(op, code_status, reader.ROOT))
                ref = schema.get("$ref") if isinstance(schema, dict) else None
                if not isinstance(ref, str) or Path(ref.partition("#")[0]).stem not in PROBLEMS:
                    failures.append(f"{method} {where} {code_status} does not $ref one of the six")
    except ValueError as exc:
        failures.append(f"a $ref of the connections documents names no file: {exc}")
    assert failures == []


# H12 — D1 (b), D6, D8: the twenty-one schemas hold the members the table names: Connection holds
# id (^con_), status (the three of FR-CON-002), connected_by (^usr_), projects (the core's
# ProjectRef) and etag; ConnectionCreate requires the two and holds NO secret; ConnectionPatch holds
# the one optional with minProperties 1; ConnectionReview holds the scopes, the egress host and the
# audit entry; AccessGrant's level is the DDL's five; ModelProviderCreate holds NO value-bearing
# property; ModelSource holds set_by and set_at and its spend_30d is the core's Money; Routing holds
# the check; Budget's cap and used are the core's Money and its project the core's ProjectRef;
# BudgetsPut holds no used; the two pages hold page on the core's PageInfo; every string without
# pattern, format, enum or const declares class D, and none is class B. Premise: none - each row
# walks the documents the tree holds, and names what is absent.
def test_h12_the_entities_carry_their_fields_and_the_classes_are_d() -> None:
    failures: list[str] = []
    documents: list[tuple[Path, dict[str, Any]]] = []
    core = _at(reader.ROOT, reader.CORE)
    money = (core, "/Money")
    project_ref = (core, "/ProjectRef")
    try:
        loaded_docs: dict[str, tuple[dict[str, Any], Path]] = {}
        for name in ALL_DOCS:
            loaded = _document(name, failures)
            if loaded is None:
                continue
            body, path = loaded
            loaded_docs[name] = (body, path)
            documents.append((path, body))
            props = _props(body, path)
            for member in sorted(MEMBERS.get(name, set()) - set(props)):
                failures.append(f"{name} holds no {member} member")
        if "Connection" in loaded_docs:
            body, path = loaded_docs["Connection"]
            props = _props(body, path)
            if _prop(props, "id").get("pattern") != "^con_":
                failures.append("Connection's id does not carry the pattern ^con_")
            if set(_prop(props, "status").get("enum") or []) != STATUS_VALUES:
                failures.append("Connection's status is not the three of FR-CON-002")
            if _prop(props, "connected_by").get("pattern") != "^usr_":
                failures.append("Connection's connected_by does not carry the pattern ^usr_")
            raw = _raw_props(body)
            if not _points_at(_prop(raw, "projects").get("items"), path, *project_ref):
                failures.append("Connection's projects items do not $ref the core's ProjectRef")
        if CREATE in loaded_docs:
            body, path = loaded_docs[CREATE]
            flat = _inline(body, path)
            if set(flat.get("required") or []) != CREATE_REQUIRED:
                failures.append(f"{CREATE} does not require kind and scopes")
            if set(_props(body, path)) & CREATE_BAN:
                failures.append(f"{CREATE} holds a secret or a reference, and none crosses")
        if PATCH in loaded_docs:
            body, path = loaded_docs[PATCH]
            flat = _inline(body, path)
            if set(_props(body, path)) != PATCH_MEMBERS:
                failures.append(f"{PATCH} holds {sorted(_props(body, path))}, the scopes alone")
            if flat.get("minProperties") != 1:
                failures.append(f"{PATCH} carries no minProperties: 1 (an empty patch is 422)")
            if flat.get("required"):
                failures.append(f"{PATCH} requires {flat.get('required')}, the scopes are optional")
        if "ConnectionReview" in loaded_docs:
            body, path = loaded_docs["ConnectionReview"]
            if "audit_entry" not in _props(body, path):
                failures.append("ConnectionReview holds no audit entry")
        if "AccessGrant" in loaded_docs:
            body, path = loaded_docs["AccessGrant"]
            level = _prop(_props(body, path), "level").get("enum")
            if set(level or []) != ACCESS_LEVELS:
                failures.append("AccessGrant's level is not the DDL's five")
        if PROVIDER in loaded_docs:
            body, path = loaded_docs[PROVIDER]
            names = set(_props(body, path))
            if names & PROVIDER_BAN:
                failures.append(f"{PROVIDER} holds {sorted(names & PROVIDER_BAN)}, no value")
        if "ModelSource" in loaded_docs:
            body, path = loaded_docs["ModelSource"]
            raw = _raw_props(body)
            if not _points_at(_prop(raw, "spend_30d"), path, *money):
                failures.append("ModelSource's spend_30d is not the core's Money")
            if not _points_at(_prop(raw, "projects").get("items"), path, *project_ref):
                failures.append("ModelSource's projects items do not $ref the core's ProjectRef")
        if "Budget" in loaded_docs:
            body, path = loaded_docs["Budget"]
            raw = _raw_props(body)
            if not _points_at(_prop(raw, "cap"), path, *money):
                failures.append("Budget's cap is not the core's Money")
            if not _points_at(_prop(raw, "used"), path, *money):
                failures.append("Budget's used is not the core's Money")
            if not _points_at(_prop(raw, "project"), path, *project_ref):
                failures.append("Budget's project is not the core's ProjectRef")
        if BUDGETS_PUT in loaded_docs:
            body, path = loaded_docs[BUDGETS_PUT]
            if "used" in _property_names(_inline(body, path)):
                failures.append(f"{BUDGETS_PUT} holds a used member, and no put carries it")
        for name in PAGES:
            if name not in loaded_docs:
                continue
            body, path = loaded_docs[name]
            raw_props: Any = body.get("properties")
            if not isinstance(raw_props, dict):
                raw_props = {}
            page: Any = raw_props.get("page")
            if not _points_at(page, path, core, "/PageInfo"):
                failures.append(f"{name}'s page does not $ref the core's PageInfo")
        if "Routing" in loaded_docs:
            body, path = loaded_docs["Routing"]
            if "check" not in _props(body, path):
                failures.append("Routing holds no check member: the ADR-6 result")
        for path, pointer, node in _nodes(documents):
            marked = node.get(MARKER)
            if marked == "B":
                failures.append(f"{path.name} holds a class-B string at {pointer}, and none is B")
            elif free_text(node) and marked != "D":
                failures.append(f"{path.name}: a free-text string at {pointer} declares {marked!r}")
    except ValueError as exc:
        failures.append(f"a $ref of the connections documents names no file: {exc}")
    assert failures == []


# H13 — D7: every response with content holds a non-empty examples map of $refs into the
# connections examples directory; each 2xx's map names a case ok; each problem example holds a code
# of its own response, and each problem response names one example per code of its schema; each
# file of the directory is named by exactly one $ref of the fifteen, and its <operationId> names an
# operation that $refs it. Premise: the fifteen operations.
def test_h13_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    directory = _at(reader.ROOT, reader.EXAMPLES)
    if not directory.is_dir():
        failures.append(f"{_rel(directory)} is absent: no example file exists")
    referenced: dict[str, list[str]] = {}
    walked = 0
    try:
        for _, _, op in _fifteen(failures):
            oid = str(op.get("operationId"))
            for status in _responses(op):
                entries = _example_entries(op, status)
                if entries is None:
                    continue
                label = f"{oid} {status}"
                if not entries:
                    failures.append(f"{label} holds no examples map")
                    continue
                if status.startswith("2") and OK not in {case for case, _, _ in entries}:
                    failures.append(f"{label} names no case ok")
                codes = (
                    _own_codes(_schema(response(op, status, reader.ROOT)))
                    if status >= "4"
                    else set()
                )
                shown: set[str] = set()
                for case, target, ref in entries:
                    walked += 1
                    if not target.is_file() or target.parent != directory.resolve():
                        failures.append(f"{label} case {case} names no connections example: {ref}")
                        continue
                    referenced.setdefault(target.name, []).append(oid)
                    value = load(target).get("value")
                    wrote = value.get("code") if isinstance(value, dict) else None
                    shown.add(str(wrote))
                    if status >= "4" and wrote not in codes:
                        failures.append(f"{label} case {case} holds code {wrote!r}, not its own")
                if status >= "4" and (len(entries) != len(codes) or shown != codes):
                    failures.append(
                        f"{label} names {len(entries)} examples for {sorted(codes)}, one per code"
                    )
    except ValueError as exc:
        failures.append(f"a $ref of the connections documents names no file: {exc}")
    if walked == 0:
        failures.insert(0, "the example references walked are empty")
    for name in sorted(referenced):
        owners = referenced[name]
        oid = name.split(".", 1)[0]
        if len(owners) != 1:
            failures.append(f"{name} is referenced {len(owners)} times, not exactly once")
        if oid not in reader.FIFTEEN_IDS:
            failures.append(f"{name} names no operation of the fifteen")
        elif oid not in owners:
            failures.append(f"{name} is named by no operation {oid} $refs")
    for path in _example_files(reader.ROOT):
        if path.name not in referenced:
            failures.append(f"{path.name} is named by no $ref of the fifteen: an orphan file")
    assert failures == []


# H14 — D7: each of the five scenarios stands on exactly one file of this domain's directory, the
# five files of SCENARIO_FILES, with x-kroker-scenario on its root; the ids the Serves cells name
# EQUAL the five, as sets; no file of this directory carries another id, and no id stands on two
# files of it. AS-FAC-10 is also on the agents plane's file - that file is not this domain's, and
# this row does not read it. Premise: none - the files the tree holds.
def test_h14_each_of_the_five_scenarios_stands_on_its_one_file() -> None:
    failures: list[str] = []
    directory = _at(reader.ROOT, reader.EXAMPLES)
    if not directory.is_dir():
        failures.append(f"{_rel(directory)} is absent")
    try:
        for name, scenario in SCENARIO_FILES.items():
            path = directory / name
            if not path.is_file():
                failures.append(f"{name} is absent: its scenario {scenario} stands on no file")
                continue
            if load(path).get("x-kroker-scenario") != scenario:
                failures.append(f"{name} does not carry x-kroker-scenario {scenario}")
        carriers: dict[str, list[str]] = {scenario: [] for scenario in SCENARIO_FILES.values()}
        for path in sorted(directory.glob("*.yaml")) if directory.is_dir() else []:
            carried = load(path).get("x-kroker-scenario")
            if carried is None:
                continue
            if SCENARIO_FILES.get(path.name) == carried:
                carriers[str(carried)].append(path.name)
            else:
                failures.append(
                    f"{path.name} carries x-kroker-scenario {carried}, none of the five"
                )
        for scenario, names in carriers.items():
            if len(names) != 1:
                failures.append(f"{scenario} stands on {len(names)} files, not exactly one")
    except ValueError as exc:
        failures.append(f"an example file of the connections directory is not a mapping: {exc}")
    named: set[str] = set()
    for row in inventory_rows():
        named |= set(SCENARIO_ID.findall(row["serves"]))
    wanted = set(SCENARIO_FILES.values())
    if named != wanted:
        failures.append(f"the Serves cells name {sorted(named)}, the line names {sorted(wanted)}")
    assert failures == []


# H15 — D4 (E), D8: the ETag's round trip on the five pairs - each read's 200 describes an ETag
# header, its entity holds an etag, and its write takes If-Match REQUIRED: the pair the lab's own
# draft pair takes. Premise: the fifteen operations.
def test_h15_the_etag_round_trip_holds_the_five_pairs() -> None:
    failures: list[str] = []
    try:
        by_id = {str(op.get("operationId")): op for _, _, op in _fifteen(failures)}
        for read, (write, entity, member) in ETAG_PAIRS.items():
            op = by_id.get(read)
            if op is None:
                failures.append(f"{read}: no operation")
            else:
                ok = response(op, "200", reader.ROOT)
                headers = ok.get("headers") if isinstance(ok, dict) else None
                if not isinstance(headers, dict) or "ETag" not in headers:
                    failures.append(f"{read}'s 200 describes no ETag header")
            guarded = by_id.get(write)
            if guarded is None:
                failures.append(f"{write}: no operation")
            else:
                match = _header(guarded, "If-Match")
                if match is None or match.get("required") is not True:
                    failures.append(f"{write} takes no If-Match REQUIRED parameter")
            loaded = _document(entity, failures)
            if loaded is not None:
                body, path = loaded
                if member not in _props(body, path):
                    failures.append(f"{entity} holds no {member} member: the write's If-Match")
    except ValueError as exc:
        failures.append(f"a $ref of the connections documents names no file: {exc}")
    assert failures == []


# H16 — D8, D7: the contract's own words in the examples - the create's ok is the review (scopes,
# egress host, audit entry; status not_connected); the bindings' ok holds two repositories and a
# Slack channel; the access' ok holds builder write on GitHub and reviewer comment; the provider
# add's ok holds a masked credential and no value; the routing's 422 detail holds the ADR-6 word;
# the budgets' ok holds a company row and a project row, each with used and cap. Premise: the files
# the tree holds.
def test_h16_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    try:
        review = _value("connections_createConnection.ok.yaml")
        if not isinstance(review, dict):
            failures.append("connections_createConnection.ok.yaml is absent or holds no mapping")
        else:
            for member in ("scopes", "egress_host", "audit_entry"):
                if member not in review:
                    failures.append(f"the create's ok holds no {member}")
            if review.get("status") != "not_connected":
                failures.append("the create's ok is not status not_connected")
        bindings = _value("connections_updateBindings.ok.yaml")
        items = bindings.get("items") if isinstance(bindings, dict) else None
        if not isinstance(items, list):
            failures.append("connections_updateBindings.ok.yaml holds no items list")
        else:
            kinds = [_text(item.get("kind")) for item in items if isinstance(item, dict)]
            if kinds.count("github") != 2 or kinds.count("slack") != 1 or len(kinds) != 3:
                failures.append("the bindings' ok does not hold two repositories and a channel")
        access = _value("connections_updateAgentAccess.ok.yaml")
        grants = access.get("items") if isinstance(access, dict) else None
        if not isinstance(grants, list):
            failures.append("connections_updateAgentAccess.ok.yaml holds no items list")
        else:
            rows = [g for g in grants if isinstance(g, dict)]
            if not any(
                "builder" in _text(g.get("agent_role"))
                and _text(g.get("tool")) == "github"
                and g.get("level") == "write"
                for g in rows
            ):
                failures.append("the access' ok holds no builder write on GitHub")
            if not any(
                "reviewer" in _text(g.get("agent_role")) and g.get("level") == "comment"
                for g in rows
            ):
                failures.append("the access' ok holds no reviewer comment")
        provider = _value("connections_addModelProvider.ok.yaml")
        if not isinstance(provider, dict):
            failures.append("connections_addModelProvider.ok.yaml holds no mapping")
        else:
            if not provider.get("masked_credential"):
                failures.append("the provider add's ok holds no masked credential")
            if set(provider) & PROVIDER_BAN:
                failures.append("the provider add's ok holds a value-bearing member")
        refused = _value("connections_updateRouting.model-family-422.yaml")
        detail = refused.get("detail") if isinstance(refused, dict) else None
        if not isinstance(detail, str) or "ADR-6" not in detail:
            failures.append("the routing's 422 detail does not hold the ADR-6 word")
        budgets = _value("connections_getBudgets.ok.yaml")
        rows_b = budgets.get("items") if isinstance(budgets, dict) else None
        if not isinstance(rows_b, list):
            failures.append("connections_getBudgets.ok.yaml holds no items list")
        else:
            scopes = [r.get("scope") for r in rows_b if isinstance(r, dict)]
            if "company" not in scopes or "project" not in scopes:
                failures.append("the budgets' ok holds no company row and no project row")
            if not all(isinstance(r, dict) and "used" in r and "cap" in r for r in rows_b):
                failures.append("the budgets' ok holds a row without used and cap")
    except ValueError as exc:
        failures.append(f"a $ref of the connections documents names no file: {exc}")
    assert failures == []


# H17 — D2, F-T60-6: the routing's project parameter - a REQUIRED query parameter named project on
# the routing's get and put ALONE, on no other operation; no path parameter on /models/routing.
# Premise: the fifteen operations.
def test_h17_the_routing_project_is_a_required_query_parameter_alone() -> None:
    failures: list[str] = []
    try:
        found = _fifteen(failures)
        for _method, path, op in found:
            oid = str(op.get("operationId"))
            params = _params(op)
            queries = [p for p in params if p.get("name") == "project" and p.get("in") == "query"]
            if oid in ROUTING:
                if len(queries) != 1 or queries[0].get("required") is not True:
                    failures.append(f"{oid} holds no REQUIRED query parameter project")
                if path == "/models/routing" and any(p.get("in") == "path" for p in params):
                    failures.append(f"{oid} carries a path parameter on /models/routing")
            elif queries:
                failures.append(
                    f"{oid} carries a query parameter project, and only the routing does"
                )
    except ValueError as exc:
        failures.append(f"a $ref of the connections operations names no file: {exc}")
    assert failures == []
