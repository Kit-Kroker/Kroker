"""The automations domain's documents plane (T059): the response sets, the problem schemas, the
entities, the examples, the seven scenarios, the ETag's round trip and the convergence.

Complements `test_automations.py`, which holds the reader and the rows H01 to H09 of
`.workspace/tmp/2026-12-06-p7-T059-contract.md`, Part D. This file holds H10 to H16 of the same
contract: the response sets of the ten operations (D8), the seven problem schemas and the codes they
admit (D6), the entities and their classes (D1 (b), D6, D8), the examples (D7), the seven scenarios
(D7), the ETag round trip (D4, E) and the convergence (D8). It takes the reader from
`test_automations.py` by name. A row that needs a document the tree does not hold fails by an
assertion naming it, never by an exception.
"""

import re
from pathlib import Path
from typing import Any

from tests.contracts import test_automations as reader
from tests.contracts.test_automations import (
    _at,
    _code_values,
    _example_files,
    _header,
    _inline,
    _locate,
    _nodes,
    _rel,
    _responses,
    _schema,
    _ten,
    deref,
    free_text,
    inventory_rows,
    load,
    response,
)

MARKER = "x-kroker-content-class"
RUNCARD = reader.ROOT / "api" / "control-plane" / "components" / "schemas" / "work" / "RunCard.yaml"

# D8's table, the response sets of the ten operations, read by operationId.
STATUSES: dict[str, set[str]] = {
    "automations_listAutomations": {"200", "401"},
    "automations_listTemplates": {"200", "401"},
    "automations_createAutomation": {"201", "401", "403", "409", "422"},
    "automations_getAutomation": {"200", "401", "404"},
    "automations_updateAutomation": {"200", "401", "403", "404", "412", "422"},
    "automations_deleteAutomation": {"204", "401", "403", "404"},
    "automations_setEnabled": {"200", "401", "403", "404", "412", "422"},
    "automations_goLive": {"200", "401", "403", "404", "409", "422"},
    "automations_listAutomationRuns": {"200", "401", "404"},
    "automations_runNow": {"200", "401", "403", "404", "409", "503"},
}

# D6: the domain's SEVEN problem schemas, MINTED by this task, each with its status and its codes.
PROBLEMS: dict[str, tuple[int, set[str]]] = {
    "Problem401Unauthenticated": (401, {"unauthenticated"}),
    "Problem403CsrfRejected": (403, {"csrf_rejected"}),
    "Problem403PersonOnly": (
        403,
        {"not_a_person", "not_in_mapped_role", "csrf_rejected", "scope_missing"},
    ),
    "Problem404NotFound": (404, {"not_found"}),
    "Problem409IdempotencyMismatch": (409, {"idempotency_mismatch"}),
    "Problem412StaleIfMatch": (412, {"stale_if_match"}),
    "Problem422ValidationFailed": (422, {"validation_failed"}),
}

# D1 (b), D8: the entities and the members each one holds, by name.
ENTITY_MEMBERS: dict[str, set[str]] = {
    "Automation": {"id", "name", "trigger", "action", "run_as", "budget_owner", "mode", "enabled"},
    "AutomationTemplate": {"name", "trigger"},
}
ETAG_MEMBER = "etag"
CREATE = "AutomationCreate"
CREATE_MEMBERS = {"name", "trigger", "action", "run_as", "budget_owner"}
PATCH = "AutomationPatch"
PATCH_MEMBERS = {"name", "trigger", "action", "run_as", "budget_owner"}
ENABLED = "AutomationEnabledPatch"
# D8: each list envelope's page is the core's PageInfo; the items are the entity, the runs' the
# work's RunCard by $ref. Each value is the file and the pointer the items name.
PAGES: dict[str, tuple[Path, str]] = {
    "AutomationPage": (reader.SCHEMAS / "Automation.yaml", "/Automation"),
    "AutomationTemplatePage": (reader.SCHEMAS / "AutomationTemplate.yaml", "/AutomationTemplate"),
    "AutomationRunPage": (RUNCARD, "/RunCard"),
}

# D7: each of the seven scenarios the line names stands on exactly one file.
SCENARIO_FILES: dict[str, str] = {
    "automations_createAutomation.ok.yaml": "AS-EXIT3-01",
    "automations_listTemplates.ok.yaml": "AS-AUT-01",
    "automations_goLive.missing-binding-422.yaml": "AS-AUT-02",
    "automations_listAutomationRuns.ok.yaml": "AS-EXIT3-02",
    "automations_goLive.ok.yaml": "AS-EXIT3-03",
    "automations_setEnabled.ok.yaml": "AS-AUT-03",
    "automations_runNow.ok.yaml": "AS-AUT-04",
}
# The scenario the Serves cells of the inventory name no cell of: placed by D7 on the runs list.
UNPLACED = frozenset({"AS-EXIT3-02"})
SCENARIO_ID = re.compile(r"AS-[A-Z0-9]+(?:-[A-Z0-9]+)*")
OK = "ok"


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (`Automation.yaml` holds `Automation:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _document(name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the automations directory, unwrapped, and its file; None, with the
    failure naming the file, when the tree does not hold it."""
    path = _at(reader.ROOT, reader.SCHEMAS / f"{name}.yaml")
    if not path.is_file():
        failures.append(f"components/schemas/automations/{name}.yaml is absent")
        return None
    return _unwrap(load(path), path), path.resolve()


def _props(body: dict[str, Any], path: Path) -> dict[str, Any]:
    """The properties of a schema, its refs followed at the top; `{}` when it holds none."""
    flat = _inline(body, path)
    props = flat.get("properties") if isinstance(flat, dict) else None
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


def _walk_dicts(node: Any) -> list[dict[str, Any]]:
    """Every mapping under `node`, the node included."""
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        found.append(node)
        for value in node.values():
            found.extend(_walk_dicts(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_walk_dicts(value))
    return found


def _name_ids(nodes: list[dict[str, Any]]) -> set[int]:
    """The ids of the `name` property schemas among `nodes`, the mappings of one document."""
    found: set[int] = set()
    for node in nodes:
        props = node.get("properties")
        if isinstance(props, dict) and isinstance(props.get("name"), dict):
            found.add(id(props["name"]))
    return found


def _value(name: str) -> Any:
    """The `value` of the example file `name`, or None when the tree does not hold the file."""
    path = _at(reader.ROOT, reader.EXAMPLES / name)
    return load(path).get("value") if path.is_file() else None


def _registry_missing(codes: set[str], registry: set[str]) -> list[str]:
    """The codes of `codes` the registry does not hold, sorted."""
    return sorted(codes - registry)


# H10 — D8: the response sets of the ten operations EQUAL D8's table, read by operationId; no 429
# on any; the 412 on the two E rows alone; no 403 on any read. Premise: the ten operations.
def test_h10_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    for method, path, op in _ten(failures):
        oid = str(op.get("operationId"))
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the ten")
            continue
        if declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
        if "429" in declared:
            failures.append(f"{oid} documents a 429, and no operation of the plane does")
        if ("412" in declared) != (oid in reader.IF_MATCH):
            failures.append(f"{oid}: the 412 is {'412' in declared}, the E rows alone carry it")
        if method == "GET" and "403" in declared:
            failures.append(f"{oid} is a read and documents a 403")
    assert failures == []


# H11 — D6, D1 (b): the seven problem schemas of automations/ are MINTED: each an allOf of core's
# Problem and an object; status a const; code a const or an enum, x-open-enum true on each enum;
# the codes of Problem403PersonOnly are its four; every code of every schema is in core's
# ProblemCode (the registry gains nothing); every problem response of the ten $refs one of the
# seven; no response documents a 429. Premise: the ten operations.
def test_h11_the_seven_problem_schemas_wrap_core_and_admit_registered_codes() -> None:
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
            for item in _registry_missing(codes, registry):
                failures.append(f"{name} admits {item}, which core's ProblemCode does not register")
        for method, where, op in _ten(failures):
            if "429" in _responses(op):
                failures.append(f"{method} {where} documents a 429")
            for code_status in _responses(op):
                if not code_status.startswith("4"):
                    continue
                schema = _schema(response(op, code_status, reader.ROOT))
                ref = schema.get("$ref") if isinstance(schema, dict) else None
                if not isinstance(ref, str) or Path(ref.partition("#")[0]).stem not in PROBLEMS:
                    failures.append(
                        f"{method} {where} {code_status} does not $ref one of the seven"
                    )
    except ValueError as exc:
        failures.append(f"a $ref of the automations documents names no file: {exc}")
    assert failures == []


# H12 — D1 (b), D6, D8: Automation holds id (^aut_), name, trigger, action, run_as, budget_owner,
# mode (the enum shadow and live), enabled (a boolean) and etag; AutomationCreate requires the
# five; AutomationPatch holds the five optional with minProperties 1; AutomationEnabledPatch holds
# the boolean alone; AutomationTemplate holds the card; the three pages hold page on the core's
# PageInfo and their items as the entity, the runs' items as the work's RunCard by $ref; the name
# of each entity and body is class B, and every other free string declares class D. Premise: none
# - each row walks the documents the tree holds, and names what is absent.
def test_h12_the_entities_carry_their_fields_and_the_classes_are_b_or_d() -> None:
    failures: list[str] = []
    documents: list[tuple[Path, dict[str, Any]]] = []
    name_ids: set[int] = set()
    core = _at(reader.ROOT, reader.CORE)
    try:
        for name, wanted in ENTITY_MEMBERS.items():
            loaded = _document(name, failures)
            if loaded is None:
                continue
            body, path = loaded
            documents.append((path, body))
            name_ids |= _name_ids(_walk_dicts(body))
            props = _props(body, path)
            for member in sorted(wanted - set(props)):
                failures.append(f"{name} holds no {member} member")
            if name == "Automation":
                if _prop(props, "id").get("pattern") != "^aut_":
                    failures.append("Automation's id does not carry the pattern ^aut_")
                if set(_prop(props, "mode").get("enum") or []) != {"shadow", "live"}:
                    failures.append("Automation's mode is not the enum shadow and live")
                if _prop(props, "enabled").get("type") != "boolean":
                    failures.append("Automation's enabled is not a boolean")
                if ETAG_MEMBER not in props:
                    failures.append("Automation holds no etag member: the update's If-Match")
        loaded = _document(CREATE, failures)
        if loaded is not None:
            body, path = loaded
            documents.append((path, body))
            name_ids |= _name_ids(_walk_dicts(body))
            flat = _inline(body, path)
            required = set(flat.get("required") or [])
            if required != CREATE_MEMBERS:
                failures.append(f"{CREATE} requires {sorted(required)}, the five of FR-AUT-001")
            if set(_props(body, path)) != CREATE_MEMBERS:
                failures.append(f"{CREATE} holds {sorted(_props(body, path))}, the five")
        loaded = _document(PATCH, failures)
        if loaded is not None:
            body, path = loaded
            documents.append((path, body))
            name_ids |= _name_ids(_walk_dicts(body))
            flat = _inline(body, path)
            if set(_props(body, path)) != PATCH_MEMBERS:
                failures.append(f"{PATCH} holds {sorted(_props(body, path))}, the five optional")
            if flat.get("minProperties") != 1:
                failures.append(f"{PATCH} carries no minProperties: 1 (an empty patch is 422)")
            if flat.get("required"):
                failures.append(f"{PATCH} requires {flat.get('required')}, the five are optional")
        loaded = _document(ENABLED, failures)
        if loaded is not None:
            body, path = loaded
            documents.append((path, body))
            names = set(_props(body, path))
            if names != {"enabled"}:
                failures.append(f"{ENABLED} holds {sorted(names)}, the boolean alone")
            elif _prop(_props(body, path), "enabled").get("type") != "boolean":
                failures.append(f"{ENABLED}'s enabled is not a boolean")
        for name, (target, pointer) in PAGES.items():
            loaded = _document(name, failures)
            if loaded is None:
                continue
            body, path = loaded
            documents.append((path, body))
            raw_props: Any = body.get("properties")
            if not isinstance(raw_props, dict):
                raw_props = {}
            page: Any = raw_props.get("page")
            if not (
                _refers(page, path, core, "/PageInfo")
                or (
                    isinstance(page, dict)
                    and any(_refers(m, path, core, "/PageInfo") for m in page.get("allOf", []))
                )
            ):
                failures.append(f"{name}'s page does not $ref the core's PageInfo")
            items: Any = raw_props.get("items")
            if not isinstance(items, dict):
                items = {}
            if not _refers(items.get("items"), path, target, pointer):
                failures.append(f"{name}'s items do not $ref {target.name}#{pointer}")
        for op in [op for _, _, op in _ten(failures)]:
            if str(op.get("operationId")) == "automations_runNow":
                schema = _schema(response(op, "200", reader.ROOT))
                if not _refers(schema, reader.PATHS, RUNCARD, "/RunCard"):
                    failures.append("the run-now's 200 does not $ref the work's RunCard")
        for file, pointer, node in _nodes(documents):
            marked = node.get(MARKER)
            if id(node) in name_ids:
                if marked != "B":
                    failures.append(f"{file.name}'s name is class {marked!r}, not B")
            elif marked == "B":
                failures.append(f"{file.name} holds a class-B string at {pointer}, the name alone")
            elif free_text(node) and marked != "D":
                failures.append(f"{file.name}: a free-text string at {pointer} declares {marked!r}")
    except ValueError as exc:
        failures.append(f"a $ref of the automations documents names no file: {exc}")
    assert failures == []


# H13 — D7: every response with content holds a non-empty examples map of $refs into the
# automations examples directory; each 2xx's map names a case ok; each problem example holds a code
# of its own response, and each problem response names one example per code of its schema; each
# file of the directory is named by exactly one $ref of the ten, and its <operationId> names an
# operation that $refs it. Premise: the ten operations.
def test_h13_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    directory = _at(reader.ROOT, reader.EXAMPLES)
    if not directory.is_dir():
        failures.append(f"{_rel(directory)} is absent: no example file exists")
    referenced: dict[str, list[str]] = {}
    walked = 0
    try:
        for _, _, op in _ten(failures):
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
                        failures.append(f"{label} case {case} names no automations example: {ref}")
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
        failures.append(f"a $ref of the automations documents names no file: {exc}")
    if walked == 0:
        failures.insert(0, "the example references walked are empty")
    for name in sorted(referenced):
        owners = referenced[name]
        oid = name.split(".", 1)[0]
        if len(owners) != 1:
            failures.append(f"{name} is referenced {len(owners)} times, not exactly once")
        if oid not in reader.TEN_IDS:
            failures.append(f"{name} names no operation of the ten")
        elif oid not in owners:
            failures.append(f"{name} is named by no operation {oid} $refs")
    for path in _example_files(reader.ROOT):
        if path.name not in referenced:
            failures.append(f"{path.name} is named by no $ref of the ten: an orphan file")
    assert failures == []


# H14 — D7: each of the seven scenarios stands on exactly one file's root x-kroker-scenario, the
# seven files of SCENARIO_FILES; the ids the Serves cells name EQUAL the seven less AS-EXIT3-02,
# which D7 places on the runs list by no cell; no file of the automations directory carries
# another id, and no id stands on two files. Premise: none - the files the tree holds.
def test_h14_each_of_the_seven_scenarios_stands_on_its_one_file() -> None:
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
                    f"{path.name} carries x-kroker-scenario {carried}, none of the seven"
                )
        for scenario, names in carriers.items():
            if len(names) != 1:
                failures.append(f"{scenario} stands on {len(names)} files, not exactly one")
    except ValueError as exc:
        failures.append(f"an example file of the automations directory is not a mapping: {exc}")
    named: set[str] = set()
    for row in inventory_rows():
        named |= set(SCENARIO_ID.findall(row["serves"]))
    wanted = set(SCENARIO_FILES.values()) - UNPLACED
    if named != wanted:
        failures.append(
            f"the Serves cells name {sorted(named)}, the cells' six are {sorted(wanted)}"
        )
    assert failures == []


# H15 — D4 (E), D8, M30: the ETag's round trip - the GET's 200 describes an ETag header, the
# automation holds an etag, and the update and the enabled take If-Match REQUIRED: the pair the
# lab's own draft pair takes. Premise: the ten operations.
def test_h15_the_etag_round_trip_holds_the_get_and_the_guarded_writes() -> None:
    failures: list[str] = []
    try:
        by_id = {str(op.get("operationId")): op for _, _, op in _ten(failures)}
        get = by_id.get("automations_getAutomation")
        if get is None:
            failures.append("automations_getAutomation: no operation")
        else:
            ok = response(get, "200", reader.ROOT)
            headers = ok.get("headers") if isinstance(ok, dict) else None
            if not isinstance(headers, dict) or "ETag" not in headers:
                failures.append("automations_getAutomation's 200 describes no ETag header")
        for label in sorted(reader.IF_MATCH):
            op = by_id.get(label)
            if op is None:
                failures.append(f"{label}: no operation")
                continue
            match = _header(op, "If-Match")
            if match is None or match.get("required") is not True:
                failures.append(f"{label} takes no If-Match REQUIRED parameter")
        loaded = _document("Automation", failures)
        if loaded is not None:
            body, path = loaded
            if ETAG_MEMBER not in _props(body, path):
                failures.append("Automation holds no etag member: the guarded writes' If-Match")
    except ValueError as exc:
        failures.append(f"a $ref of the automations documents names no file: {exc}")
    assert failures == []


# H16 — D8, D7: the convergence of the examples on the contract's own words - the create's ok holds
# the shadow automation (mode shadow, FR-AUT-001); the run-now's ok holds the queued run, the work's
# RunCard by $ref, its source the automation (the RunCard's own enum); the go-live's 422 example's
# detail names the missing binding (AS-AUT-02); the templates' ok holds the four cards, the
# "Triage new Sentry issues" among them. Premise: the files the tree holds.
def test_h16_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    try:
        created = _value("automations_createAutomation.ok.yaml")
        if created is None:
            failures.append("automations_createAutomation.ok.yaml is absent or holds no value")
        elif not isinstance(created, dict) or created.get("mode") != "shadow":
            failures.append("the create's ok does not hold the shadow automation (mode: shadow)")
        by_id = {str(op.get("operationId")): op for _, _, op in _ten(failures)}
        run_now = by_id.get("automations_runNow")
        if run_now is None:
            failures.append("automations_runNow: no operation")
        else:
            if not _refers(
                _schema(response(run_now, "200", reader.ROOT)), reader.PATHS, RUNCARD, "/RunCard"
            ):
                failures.append("the run-now's 200 does not $ref the work's RunCard")
        queued = _value("automations_runNow.ok.yaml")
        if queued is None:
            failures.append("automations_runNow.ok.yaml is absent or holds no value")
        elif not isinstance(queued, dict) or queued.get("source") != "automation":
            failures.append("the run-now's ok does not hold a run whose source is the automation")
        refused = _value("automations_goLive.missing-binding-422.yaml")
        detail = refused.get("detail") if isinstance(refused, dict) else None
        if not isinstance(detail, str) or "binding" not in detail.lower():
            failures.append("the go-live's 422 example's detail does not name the missing binding")
        templates = _value("automations_listTemplates.ok.yaml")
        items = templates.get("items") if isinstance(templates, dict) else None
        if not isinstance(items, list) or len(items) != 4:
            failures.append("the templates' ok does not hold the four cards")
        else:
            names = [item.get("name") for item in items if isinstance(item, dict)]
            if "Triage new Sentry issues" not in names:
                failures.append("the templates' ok holds no 'Triage new Sentry issues' card")
    except ValueError as exc:
        failures.append(f"a $ref of the automations documents names no file: {exc}")
    assert failures == []
