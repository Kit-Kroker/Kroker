"""The agent-access domain's documents plane (T061): the response sets, the problem schemas, the
entities, the examples, the five scenarios, the ETag's round trip, the contract's own words in the
examples, and the Brain spaces list's project parameter.

Complements `test_agent_access.py`, which holds the reader and the rows H01 to H09 of
`.workspace/tmp/2026-12-07-p7-T061-contract.md`, Part D. This file holds H10 to H17 of the same
contract: the response sets of the nine operations (D8), the six problem schemas and the codes they
admit (D6), the entities and their classes (D1 (b), D6, D8), the examples (D7), the five scenarios
(D7), the ETag round trip (D4, E), the examples' own words (D8, D7) and the list's project parameter
(D2, F-T61-6). It takes the reader from `test_agent_access.py` by name. A row that needs a document
the tree does not hold fails by an assertion naming it, never by an exception.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

from tests.contracts import test_agent_access as reader
from tests.contracts.test_agent_access import (
    _at,
    _code_values,
    _example_files,
    _header,
    _inline,
    _locate,
    _nine,
    _nodes,
    _oid,
    _rel,
    _responses,
    _schema,
    deref,
    free_text,
    load,
    response,
)

MARKER = "x-kroker-content-class"
# D6: the domain's six problem schemas, each its status and the codes it admits (F-T61-7: the
# PersonOnly schema admits the four codes of the finished form; no CsrfRejected, no Forbidden).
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
# D8's table, by operationId: the response sets the nine document, verbatim.
STATUSES: dict[str, set[str]] = {
    "agentAccess_listConnections": {"200", "401"},
    "agentAccess_createConnection": {"201", "401", "403", "409", "422"},
    "agentAccess_getConnection": {"200", "401", "404"},
    "agentAccess_revokeConnection": {"200", "401", "403", "404"},
    "agentAccess_getQuotas": {"200", "401", "404"},
    "agentAccess_updateQuotas": {"200", "401", "403", "404", "412", "422"},
    "agentAccess_listBrainSpaces": {"200", "401", "404"},
    "agentAccess_getBrainSpace": {"200", "401", "404"},
    "agentAccess_updateBrainSpace": {"200", "401", "403", "404", "412", "422"},
}
# D1 (b): the eleven entity and body schemas of the directory, by file stem.
ENTITIES = (
    "AgentConnection",
    "AgentConnectionCreate",
    "AgentConnectionCreated",
    "AgentConnectionPage",
    "QuotaSetting",
    "Quotas",
    "QuotasPut",
    "BrainSpace",
    "BrainSpacePut",
    "BrainSpacePage",
    "RolePermission",
)
# FR-GW-002's five roles, the matrix's keys (FR-BRN-014: "a matrix agent role × space").
ROLES = frozenset({"researcher", "builder", "reviewer", "auditor", "coordinator"})
# FR-GW-016's four clients (OPEN: "Any MCP client" a family that grows) and FR-GW-015's four states.
CLIENTS = frozenset({"claude_code", "codex_cli", "cursor", "mcp_client"})
STATES = frozenset({"live", "waiting_for_first_call", "ended", "revoked"})
# FR-GW-002's builder row, with board.read, the claimable list every role holds.
BUILDER_TOOLS = frozenset(
    {
        "board.read",
        "brain.read",
        "brain.write",
        "board.claim",
        "board.release",
        "board.evidence",
        "repo.write",
        "tests.run",
        "sandbox.run",
    }
)
# FR-GW-020's defaults, one value each: claims 3, Brain writes 200, tokens 5M; validation runs 6,
# sandbox minutes 60; swarm claims 30, budget 40; hidden-set runs 3, Brain storage 500.
DEFAULTS: Counter[str] = Counter(
    {"3": 2, "200": 1, "5000000": 1, "6": 1, "60": 1, "30": 1, "40": 1, "500": 1}
)
# D7: the five scenarios the Serves cells name, each on exactly one file of this domain's.
SCENARIO_FILES: dict[str, str] = {
    "AS-GW-01": "agentAccess_createConnection.ok.yaml",
    "AS-EXIT4-02": "agentAccess_createConnection.cursor-201.yaml",
    "AS-GW-04": "agentAccess_revokeConnection.ok.yaml",
    "AS-SH-04": "agentAccess_listConnections.ok.yaml",
    "AS-BRN-05": "agentAccess_updateBrainSpace.ok.yaml",
}
SCENARIO_TOKEN = re.compile(r"(\d{3})$")
# D4 (E): each read's 200 describes its etag as the put's If-Match.
ETAG_PAIRS: dict[str, str] = {
    "agentAccess_getQuotas": "agentAccess_updateQuotas",
    "agentAccess_getBrainSpace": "agentAccess_updateBrainSpace",
}


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (`AgentConnection.yaml` holds `AgentConnection:` alone); any other document, as it is.
    """
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _document(name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the agent-access directory, unwrapped, and its file; None, with the
    failure naming the file, when the tree does not hold it."""
    path = _at(reader.ROOT, reader.SCHEMAS / f"{name}.yaml")
    if not path.is_file():
        failures.append(f"components/schemas/agent-access/{name}.yaml is absent")
        return None
    return _unwrap(load(path), path), path.resolve()


def _raw_props(body: dict[str, Any]) -> dict[str, Any]:
    """The properties a schema holds AS THEY STAND in its file, its `$ref`s not followed: `{}` when
    it holds none. A node that is itself a `$ref` is read this way, never through `_inline`."""
    props = body.get("properties")
    return props if isinstance(props, dict) else {}


def _prop(props: dict[str, Any], name: str) -> dict[str, Any]:
    """The property `name` of a schema's properties, as a mapping; `{}` when it is not there."""
    value = props.get(name)
    return value if isinstance(value, dict) else {}


def _all_props(node: Any) -> dict[str, Any]:
    """The properties of a flattened schema: its own and those of its allOf members."""
    props: dict[str, Any] = {}
    if isinstance(node, dict):
        own = node.get("properties")
        if isinstance(own, dict):
            props.update(own)
        members = node.get("allOf")
        for member in members if isinstance(members, list) else []:
            props.update(_all_props(member))
    return props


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
    """The codes a response's problem schema admits by its OWN object member: the allOf member that
    holds properties (core's Problem reads `code` by a `$ref` to the registry, not here)."""
    schema = deref(schema_node, reader.PATHS)
    values: set[str] = set()
    members = schema.get("allOf", []) if isinstance(schema, dict) else []
    for member in members:
        if isinstance(member, dict) and "properties" in member:
            values |= _code_values(member)
    return values


def _registry() -> set[str]:
    """The registered codes: the enum of core.yaml's ProblemCode."""
    registry = load(_at(reader.ROOT, reader.CORE)).get("ProblemCode", {}).get("enum")
    return {str(code) for code in registry} if isinstance(registry, list) else set()


def _entries(op: dict[str, Any], status: str) -> list[tuple[str, Path, str]] | None:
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


def _example(target: Path) -> dict[str, Any] | None:
    """The example file's whole mapping, or None when the tree does not hold the file."""
    return load(target) if target.is_file() else None


def _value(name: str) -> Any:
    """The `value` of the example file `name`, or None when the tree does not hold the file."""
    example = _example(_at(reader.ROOT, reader.EXAMPLES / name))
    return example.get("value") if example is not None else None


def _params(op: dict[str, Any]) -> list[dict[str, Any]]:
    """The operation's parameters, each with its ref followed, as mappings."""
    found: list[dict[str, Any]] = []
    for parameter in op.get("parameters", []):
        resolved = deref(parameter, reader.PATHS)
        if isinstance(resolved, dict):
            found.append(resolved)
    return found


def _matrix(props: dict[str, Any], base: Path, failures: list[str], label: str) -> None:
    """The role_permissions of a raw property set: the five roles, each a RolePermission `$ref`."""
    matrix = _prop(props, "role_permissions").get("properties")
    if not isinstance(matrix, dict):
        failures.append(f"{label}'s role_permissions holds no property per role")
        return
    if set(matrix) != ROLES:
        failures.append(f"{label}'s role_permissions holds {sorted(matrix)}, the five roles")
    target = _at(reader.ROOT, reader.SCHEMAS / "RolePermission.yaml")
    for role in sorted(set(matrix) & ROLES):
        if not _points_at(matrix[role], base, target, "/RolePermission"):
            failures.append(f"{label}'s role {role} is not a $ref of RolePermission")


# H10 — D8: the response sets of the nine operations EQUAL D8's table, read by operationId; no 429
# on any; the 412 on the two E rows alone; the 409 on the one I row alone; no 403 on any read.
# Premise: the nine operations.
def test_h10_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    for method, path, op in _nine(failures):
        oid = _oid(op)
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the nine")
            continue
        if declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
        if "429" in declared:
            failures.append(f"{oid} documents a 429, and no operation of the plane does")
        if ("412" in declared) != (oid in reader.IF_MATCH):
            failures.append(f"{oid}: the 412 is {'412' in declared}, the E rows alone carry it")
        if ("409" in declared) != (oid in reader.IDEMPOTENT):
            failures.append(f"{oid}: the 409 is {'409' in declared}, the I row alone carries it")
        if method == "GET" and "403" in declared:
            failures.append(f"{oid} is a read and documents a 403")
    assert failures == []


# H11 — D1 (b), D6: the domain's six problem schemas are MINTED in the directory and nothing else
# of their kind is: each an allOf of core's Problem and an object; status a const; code a const or
# an enum, x-open-enum true on each enum; each code REGISTERED in core's ProblemCode (the registry
# gains nothing); every 4xx problem response of the nine $refs one of the six; no 429 anywhere.
# Premise: the nine operations.
def test_h11_the_six_problem_schemas_wrap_core_and_admit_registered_codes() -> None:
    failures: list[str] = []
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    core = _at(reader.ROOT, reader.CORE)
    try:
        present = {path.stem for path in reader.SCHEMAS.glob("Problem*.yaml")}
        if present != set(PROBLEMS):
            failures.append(f"the directory's problem schemas are {sorted(present)}, the six")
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
        for method, where, op in _nine(failures):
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
        failures.append(f"a $ref of the agent-access documents names no file: {exc}")
    assert failures == []


# H12 — D1 (b), D6, D8: the eleven schemas hold the members the table names, and every $ref among
# them is read AS IT STANDS in its file. AgentConnection holds id (^ses_), client (the four, open),
# internal, on_behalf_of, project (the core's ProjectRef), created_at, role (the five, closed),
# model_family, family_verified, tools, state (the four) and revoked_at, and NO token_hash, NO etag,
# NO usage field. AgentConnectionCreate requires the five and holds NO internal, state or token.
# QuotaSetting holds the DDL's three and NO used; Quotas holds items and etag; QuotasPut holds no
# used. BrainSpace holds the matrix over the five roles, each a RolePermission; BrainSpacePut holds
# the matrix and cap_mb alone. The two pages hold page on the core's PageInfo. Every string without
# pattern, format, enum or const declares its content class, and none is class B. Premise: none -
# each part walks the documents the tree holds, and names what is absent.
def test_h12_the_entities_carry_their_fields_and_the_classes_are_d() -> None:
    failures: list[str] = []
    try:
        _entities(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the agent-access documents names no file: {exc}")
    assert failures == []


def _entities(failures: list[str]) -> None:
    """The H12 walk: every entity's members, and the classes of its free text."""
    core = _at(reader.ROOT, reader.CORE)
    loaded: dict[str, tuple[dict[str, Any], Path]] = {}
    for name in ENTITIES:
        found = _document(name, failures)
        if found is not None:
            loaded[name] = found
    for name, (body, path) in loaded.items():
        props = _raw_props(body)
        names = set(props)
        if name == "AgentConnection":
            _agent_connection(props, names, path, core, failures)
        elif name == "AgentConnectionCreate":
            _create(body, props, names, path, core, failures)
        elif name == "AgentConnectionCreated":
            for field in ("session", "command"):
                if field not in names:
                    failures.append(f"AgentConnectionCreated lacks {field}")
        elif name in ("AgentConnectionPage", "BrainSpacePage"):
            if not {"items", "page"} <= names:
                failures.append(f"{name} lacks items or page")
            if not _points_at(props.get("page"), path, core, "/PageInfo"):
                failures.append(f"{name}'s page is not the core's PageInfo")
        elif name == "QuotaSetting":
            _quota_setting(props, names, failures)
        elif name in ("Quotas", "QuotasPut"):
            if "used" in names:
                failures.append(f"{name} holds used, and the settings carry no usage (CR-14)")
            if name == "Quotas" and not {"items", "etag"} <= names:
                failures.append("Quotas lacks items or etag")
            if name == "QuotasPut" and "items" not in names:
                failures.append("QuotasPut lacks items")
        elif name == "BrainSpace":
            _brain_space(props, names, path, core, failures)
        elif name == "BrainSpacePut":
            _brain_space_put(body, props, names, path, failures)
        elif name == "RolePermission":
            _role_permission(body, props, names, failures)
    for file, pointer, node in _nodes(
        [(path, load(path)) for path in sorted(reader.SCHEMAS.glob("*.yaml"))]
    ):
        if not free_text(node):
            continue
        marker = node.get(MARKER)
        if marker is None:
            failures.append(f"{_rel(file)} {pointer} is free text and declares no class")
        elif marker == "B":
            failures.append(f"{_rel(file)} {pointer} is class B, and no field of this domain is")


def _agent_connection(
    props: dict[str, Any], names: set[str], path: Path, core: Path, failures: list[str]
) -> None:
    """The AgentConnection members of H12."""
    wanted = {
        "avatar",
        "id",
        "client",
        "internal",
        "on_behalf_of",
        "project",
        "created_at",
        "role",
        "model_family",
        "family_verified",
        "tools",
        "state",
        "revoked_at",
    }
    if not wanted <= names:
        failures.append(f"AgentConnection lacks {sorted(wanted - names)}")
    for banned in sorted(names & {"token_hash", "etag"}):
        failures.append(f"AgentConnection holds {banned}, and it must not")
    for name in sorted(names):
        if "used" in name or "usage" in name:
            failures.append(f"AgentConnection holds {name}, a usage field, and it must not")
    if _prop(props, "id").get("pattern") != "^ses_":
        failures.append("AgentConnection's id does not carry the pattern ^ses_")
    client = _prop(props, "client")
    if set(client.get("enum") or []) != CLIENTS or client.get("x-open-enum") is not True:
        failures.append("AgentConnection's client is not the four of FR-GW-016, open")
    role = _prop(props, "role")
    if set(role.get("enum") or []) != ROLES or role.get("x-open-enum") is True:
        failures.append("AgentConnection's role is not the five of FR-GW-002, closed")
    if set(_prop(props, "state").get("enum") or []) != STATES:
        failures.append("AgentConnection's state is not the four of FR-GW-015")
    for flag in ("internal", "family_verified"):
        if _prop(props, flag).get("type") != "boolean":
            failures.append(f"AgentConnection's {flag} is not a boolean")
    if _prop(props, "tools").get("type") != "array":
        failures.append("AgentConnection's tools is not an array")
    for stamp in ("created_at", "revoked_at"):
        if _prop(props, stamp).get("format") != "date-time":
            failures.append(f"AgentConnection's {stamp} is not a date-time")
    if not _points_at(props.get("project"), path, core, "/ProjectRef"):
        failures.append("AgentConnection's project is not the core's ProjectRef by $ref")


def _create(
    body: dict[str, Any],
    props: dict[str, Any],
    names: set[str],
    path: Path,
    core: Path,
    failures: list[str],
) -> None:
    """The AgentConnectionCreate members of H12: the five required, no internal, state or token."""
    required = body.get("required")
    req = set(required) if isinstance(required, list) else set()
    wanted = {"client", "on_behalf_of", "role", "project", "model_family"}
    if not wanted <= req:
        failures.append(f"AgentConnectionCreate does not require {sorted(wanted - req)}")
    if not wanted <= names:
        failures.append(f"AgentConnectionCreate lacks {sorted(wanted - names)}")
    banned = {"internal", "state", "token", "secret", "token_hash", "family_verified"}
    for name in sorted(names & banned):
        failures.append(f"AgentConnectionCreate holds {name}, and it must not")
    if not _points_at(props.get("project"), path, core, "/ProjectRef"):
        failures.append("AgentConnectionCreate's project is not the core's ProjectRef")


def _quota_setting(props: dict[str, Any], names: set[str], failures: list[str]) -> None:
    """The QuotaSetting members of H12: the DDL's three, typed as the DDL types them, no used."""
    if not {"scope", "limit", "value"} <= names:
        failures.append(f"QuotaSetting lacks {sorted({'scope', 'limit', 'value'} - names)}")
    if "used" in names:
        failures.append("QuotaSetting holds used, and the settings carry no usage (CR-14)")
    for name, kind in (("scope", "string"), ("limit", "integer"), ("value", "number")):
        if _prop(props, name).get("type") != kind:
            failures.append(f"QuotaSetting's {name} is not a {kind}")


def _brain_space(
    props: dict[str, Any], names: set[str], path: Path, core: Path, failures: list[str]
) -> None:
    """The BrainSpace members of H12: id (^spc_), the core's ProjectRef, the matrix of five."""
    wanted = {"id", "project", "name", "protected", "cap_mb", "role_permissions", "etag"}
    if not wanted <= names:
        failures.append(f"BrainSpace lacks {sorted(wanted - names)}")
    if _prop(props, "id").get("pattern") != "^spc_":
        failures.append("BrainSpace's id does not carry the pattern ^spc_")
    if not _points_at(props.get("project"), path, core, "/ProjectRef"):
        failures.append("BrainSpace's project is not the core's ProjectRef by $ref")
    _matrix(props, path, failures, "BrainSpace")


def _brain_space_put(
    body: dict[str, Any], props: dict[str, Any], names: set[str], path: Path, failures: list[str]
) -> None:
    """The BrainSpacePut members of H12: the matrix and cap_mb alone - no name, no protected."""
    if not {"role_permissions", "cap_mb"} <= names:
        failures.append("BrainSpacePut lacks role_permissions or cap_mb")
    required = body.get("required")
    if not isinstance(required, list) or "role_permissions" not in required:
        failures.append("BrainSpacePut does not require role_permissions")
    for name in sorted(names & {"id", "project", "name", "protected"}):
        failures.append(f"BrainSpacePut holds {name}, and it is not a setting")
    _matrix(props, path, failures, "BrainSpacePut")


def _role_permission(
    body: dict[str, Any], props: dict[str, Any], names: set[str], failures: list[str]
) -> None:
    """The RolePermission members of H12: read and write, both booleans, both required."""
    if not {"read", "write"} <= names:
        failures.append("RolePermission lacks read or write")
    for name in ("read", "write"):
        if _prop(props, name).get("type") != "boolean":
            failures.append(f"RolePermission's {name} is not a boolean")
    required = body.get("required")
    if not isinstance(required, list) or not {"read", "write"} <= set(required):
        failures.append("RolePermission does not require read and write")


# H13 — D7: the examples are referenced, named and one per code: every file under
# api/examples/control-plane/agent-access/ is referenced by exactly one operation response (no
# orphan); each case is named and ends in its response's status token; each 2xx holds a case named
# ok; each 4xx holds one example per code its problem schema admits, and no other. Premise: the
# directory holds files.
def test_h13_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    try:
        _examples(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the agent-access examples names no file: {exc}")
    assert failures == []


def _examples(failures: list[str]) -> None:
    """The H13 walk: every example referenced once, named, and one per code of its response."""
    files = _example_files()
    if not files:
        failures.append("premise: the agent-access examples directory holds no file")
    names = {path.resolve() for path in files}
    referenced: Counter[Path] = Counter()
    for _, _, op in _nine(failures):
        oid = _oid(op)
        for status in _responses(op):
            entries = _entries(op, status)
            if entries is None:
                continue
            if not entries and status.startswith("4"):
                failures.append(f"{oid} {status} documents content and no example")
            if status.startswith("2") and "ok" not in {case for case, _, _ in entries}:
                failures.append(f"{oid} {status} holds no example named ok")
            codes = _own_codes(_schema(response(op, status, reader.ROOT)))
            seen: Counter[str] = Counter()
            for case, target, ref in entries:
                referenced[target] += 1
                if not case.strip():
                    failures.append(f"{oid} {status} holds an example with no name")
                token = SCENARIO_TOKEN.search(case)
                if token is not None and token.group(1) != status:
                    failures.append(f"{oid}: case {case!r} names {token.group(1)}, not {status}")
                if status.startswith("4") and token is None:
                    failures.append(f"{oid}: case {case!r} names no status token")
                example = _example(target)
                if example is None:
                    failures.append(f"{oid} {status} names {ref}, and the tree holds no such file")
                    continue
                value = example.get("value")
                code = value.get("code") if isinstance(value, dict) else None
                if status.startswith("4"):
                    seen[str(code)] += 1
            if status.startswith("4") and (
                set(seen) != codes or any(count != 1 for count in seen.values())
            ):
                failures.append(
                    f"{oid} {status} holds codes {sorted(seen)} once each, "
                    f"the response admits {sorted(codes)}"
                )
    for file in sorted(names):
        if referenced[file] != 1:
            failures.append(f"{_rel(file)} is referenced {referenced[file]} times, expected once")


# H14 — D7: each of the five scenarios the Serves cells name stands on exactly one file of this
# domain's: AS-GW-01 on agentAccess_createConnection.ok.yaml, AS-EXIT4-02 on
# agentAccess_createConnection.cursor-201.yaml, AS-GW-04 on agentAccess_revokeConnection.ok.yaml,
# AS-SH-04 on agentAccess_listConnections.ok.yaml, AS-BRN-05 on agentAccess_updateBrainSpace.ok.yaml
# (the shared scenario, F-T61-3); no file carries a scenario of another task's, and no id stands on
# two files. Premise: the directory holds files.
def test_h14_each_of_the_five_scenarios_stands_on_its_one_file() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the agent-access examples directory holds no file")
    carried: Counter[str] = Counter()
    for path in files:
        doc = _example(path)
        marker = doc.get("x-kroker-scenario") if doc is not None else None
        if marker is not None:
            carried[str(marker)] += 1
    for scenario, name in SCENARIO_FILES.items():
        path = _at(reader.ROOT, reader.EXAMPLES / name)
        example = _example(path)
        if example is None:
            failures.append(f"{name} is absent: the scenario {scenario} stands on no file")
        elif example.get("x-kroker-scenario") != scenario:
            failures.append(f"{name} does not carry the scenario {scenario}")
        if carried[scenario] != 1:
            failures.append(f"{scenario} stands on {carried[scenario]} files, expected one")
    for scenario in sorted(set(carried) - set(SCENARIO_FILES)):
        failures.append(f"{scenario} is carried by a file of this domain, and it is none of five")
    assert failures == []


# H15 — D4 (E): the ETag's round trip. Each read's 200 (the quotas', the Brain space's) describes
# its etag as its put's If-Match, and each put takes If-Match REQUIRED. Premise: the two pairs.
def test_h15_the_etag_round_trip_holds_the_two_pairs() -> None:
    failures: list[str] = []
    try:
        by_id = {_oid(op): op for _, _, op in _nine(failures)}
        for read, put in ETAG_PAIRS.items():
            get_op = by_id.get(read)
            put_op = by_id.get(put)
            if get_op is None or put_op is None:
                failures.append(f"{read} or {put} is not an operation of the nine")
                continue
            schema = _inline(_schema(response(get_op, "200", reader.ROOT)), reader.PATHS)
            etag = _all_props(schema).get("etag")
            if not isinstance(etag, dict):
                failures.append(f"{read}'s 200 describes no etag")
            elif "if-match" not in str(etag.get("description", "")).lower():
                failures.append(f"{read}'s 200 does not describe its etag as the put's If-Match")
            header = _header(put_op, "If-Match")
            if header is None or header.get("required") is not True:
                failures.append(f"{put}: If-Match is not a required parameter")
    except ValueError as exc:
        failures.append(f"a $ref of the agent-access documents names no file: {exc}")
    assert failures == []


# H16 — D8, D7: the contract's own words in the examples. The create's ok IS AS-GW-01's Then: the
# session waiting_for_first_call, role builder, the command, the builder's tools (FR-GW-002's own
# words). The list's ok holds two live sessions (AS-SH-04's own Given). The revoke's ok holds the
# session revoked with revoked_at set (AS-GW-04's own Then). The Brain space's ok holds a protected
# space with no role's write (AS-BRN-05, FR-BRN-014's own word). The quotas' ok holds FR-GW-020's
# own defaults and NO used (CR-14). Premise: the five example files.
def test_h16_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    created = _value("agentAccess_createConnection.ok.yaml")
    session = created.get("session") if isinstance(created, dict) else None
    if not isinstance(session, dict):
        failures.append("the create's ok holds no session")
    else:
        if session.get("state") != "waiting_for_first_call":
            failures.append(f"the create's ok is in state {session.get('state')!r}")
        if session.get("role") != "builder":
            failures.append(f"the create's ok holds role {session.get('role')!r}, not builder")
        tools = session.get("tools")
        if not isinstance(tools, list) or set(tools) != BUILDER_TOOLS:
            failures.append("the create's ok does not hold the builder's tools of FR-GW-002")
    command = created.get("command") if isinstance(created, dict) else None
    if not isinstance(command, str) or not command.strip():
        failures.append("the create's ok holds no command to paste")
    listed = _value("agentAccess_listConnections.ok.yaml")
    items = listed.get("items") if isinstance(listed, dict) else None
    if not isinstance(items, list) or len(items) != 2:
        failures.append("the list's ok does not hold two sessions")
    elif any(not isinstance(item, dict) or item.get("state") != "live" for item in items):
        failures.append("the list's ok holds a session that is not live")
    revoked = _value("agentAccess_revokeConnection.ok.yaml")
    if not isinstance(revoked, dict) or revoked.get("state") != "revoked":
        failures.append("the revoke's ok does not hold the session revoked")
    elif revoked.get("revoked_at") is None:
        failures.append("the revoke's ok holds no revoked_at")
    space = _value("agentAccess_updateBrainSpace.ok.yaml")
    if not isinstance(space, dict) or space.get("protected") is not True:
        failures.append("the Brain space's ok does not hold a protected space")
    else:
        matrix = space.get("role_permissions")
        if not isinstance(matrix, dict) or any(
            not isinstance(role, dict) or role.get("write") is not False for role in matrix.values()
        ):
            failures.append("the Brain space's ok gives some role a write")
    quotas = _value("agentAccess_getQuotas.ok.yaml")
    rows = quotas.get("items") if isinstance(quotas, dict) else None
    if not isinstance(rows, list):
        failures.append("the quotas' ok holds no items")
    else:
        found = Counter(str(row.get("value")) for row in rows if isinstance(row, dict))
        if found != DEFAULTS:
            failures.append(f"the quotas' ok holds values {dict(found)}, not FR-GW-020's defaults")
        if any(isinstance(row, dict) and "used" in row for row in rows):
            failures.append("the quotas' ok holds a used field, and the settings carry none")
    assert failures == []


# H17 — D2, F-T61-6: the Brain spaces list's project is a REQUIRED query parameter named project on
# the list alone; no path parameter on /brain/spaces; the list's path is /brain/spaces. Premise: the
# nine operations.
def test_h17_the_list_project_is_a_required_query_parameter_alone() -> None:
    failures: list[str] = []
    try:
        found = _nine(failures)
        by_id = {_oid(op): (method, path, op) for method, path, op in found}
        listed = by_id.get("agentAccess_listBrainSpaces")
        if listed is None:
            failures.append("agentAccess_listBrainSpaces is not an operation of the nine")
        else:
            method, path, op = listed
            if path != "/brain/spaces" or method != "GET":
                failures.append(f"the list is {method} {path}, not GET /brain/spaces")
            params = _params(op)
            project = [param for param in params if param.get("name") == "project"]
            if len(project) != 1:
                failures.append(f"the list holds {len(project)} project parameters, not one")
            elif project[0].get("in") != "query" or project[0].get("required") is not True:
                failures.append("the list's project is not a required query parameter")
            if any(param.get("in") == "path" for param in params):
                failures.append("the list holds a path parameter, and it has none")
        for oid, (_, _, op) in by_id.items():
            if oid == "agentAccess_listBrainSpaces":
                continue
            for param in _params(op):
                if param.get("name") == "project" and param.get("in") == "query":
                    failures.append(
                        f"{oid} holds a project query parameter, and the list alone does"
                    )
    except ValueError as exc:
        failures.append(f"a $ref of the agent-access operations names no file: {exc}")
    assert failures == []
