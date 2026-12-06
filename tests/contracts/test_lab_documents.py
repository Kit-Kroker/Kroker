"""The lab domain's documents plane (T058): the response sets, the problem schemas, the entities,
the examples, the scenarios, the ETag's round trip and the AS-EXIT2-06 convergence.

Complements `test_lab.py`, which holds the reader and the rows H01 to H09 of
`.workspace/tmp/2026-12-05-p7-T058-contract.md`, Part D. This file holds H10 to H16 of the same
contract: the response sets of the four operations (D8), the seven problem schemas and the codes
they admit (D6), the entities and their classes (D1 (b), D6, D8), the examples (D7), the two
scenarios (D7), the ETag round trip (D4, E) and the AS-EXIT2-06 convergence (D8). It takes the
reader from `test_lab.py` by name. A row that needs a document the tree does not hold fails by an
assertion naming it, never by an exception.
"""

import re
from pathlib import Path
from typing import Any

from tests.contracts import test_lab as reader
from tests.contracts.test_lab import (
    _admits,
    _at,
    _code_values,
    _example_files,
    _four,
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

# D8's table, the response sets of the four operations, read by operationId.
STATUSES: dict[str, set[str]] = {
    "lab_getRulesDraft": {"200", "401", "403", "404"},
    "lab_updateRulesDraft": {"200", "401", "403", "404", "412", "422"},
    "lab_publishRules": {"200", "401", "403", "404", "409"},
    "lab_createDraftFromExperiment": {"200", "401", "403", "404", "409", "422"},
}

# D6: the domain's SEVEN problem schemas, MINTED by this task, each with its status and its codes.
PROBLEMS: dict[str, tuple[int, set[str]]] = {
    "Problem401Unauthenticated": (401, {"unauthenticated"}),
    "Problem403Forbidden": (403, {"scope_missing"}),
    "Problem403PersonOnly": (
        403,
        {"not_a_person", "not_in_mapped_role", "csrf_rejected", "scope_missing"},
    ),
    "Problem404NotFound": (404, {"not_found"}),
    "Problem409IdempotencyMismatch": (409, {"idempotency_mismatch"}),
    "Problem412StaleIfMatch": (412, {"stale_if_match"}),
    "Problem422ValidationFailed": (422, {"validation_failed"}),
}

# D1 (b), D8: the entities, and the members each one holds.
ENTITIES: dict[str, set[str]] = {
    "LabRulesDraft": {"text", "etag"},
    "LabRulesVersion": {"version", "text", "published_by", "published_at"},
}
PATCH = "LabRulesDraftPatch"
PATCH_MEMBERS = {"text"}

# D7: each of the two scenarios the line names stands on exactly one file.
SCENARIO_FILES: dict[str, str] = {
    "lab_updateRulesDraft.not-a-person-403.yaml": "AS-BRN-05",
    "lab_createDraftFromExperiment.ok.yaml": "AS-EXIT2-06",
}
SCENARIO_ID = re.compile(r"AS-[A-Z0-9]+(?:-[A-Z0-9]+)*")
OK = "ok"


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (`LabRulesDraft.yaml` holds `LabRulesDraft:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _document(name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the lab directory, unwrapped, and its file; None, with the failure
    naming the file, when the tree does not hold it."""
    path = _at(reader.ROOT, reader.SCHEMAS / f"{name}.yaml")
    if not path.is_file():
        failures.append(f"components/schemas/lab/{name}.yaml is absent")
        return None
    return _unwrap(load(path), path), path.resolve()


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
    """The examples of the response at `status`: (case, file, name) for each `$ref`; None when the
    response documents no content. A `$ref` that names no file of the examples directory is kept
    with its file as the path it names, which the caller finds absent."""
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


def _property_names(node: Any) -> set[str]:
    """The names of every `properties` member under `node`, inlined: a name held by any branch."""
    names: set[str] = set()
    for mapping in _walk_dicts(node):
        props = mapping.get("properties")
        if isinstance(props, dict):
            names |= {str(name) for name in props}
    return names


def _text_ids(nodes: list[dict[str, Any]]) -> set[int]:
    """The ids of the `text` property schemas among `nodes`, the mappings of one schema."""
    found: set[int] = set()
    for node in nodes:
        props = node.get("properties")
        if isinstance(props, dict) and isinstance(props.get("text"), dict):
            found.add(id(props["text"]))
    return found


def _value(name: str) -> Any:
    """The `value` of the example file `name`, or None when the tree does not hold the file."""
    path = _at(reader.ROOT, reader.EXAMPLES / name)
    return load(path).get("value") if path.is_file() else None


def _factory_draft(schema: Any) -> bool:
    """Whether a schema is a `$ref` to the factory's PipelineDraft, by its file and pointer."""
    if not (isinstance(schema, dict) and isinstance(schema.get("$ref"), str)):
        return False
    _, file, pointer = _locate(schema["$ref"], reader.PATHS)
    return (
        file.name == "PipelineDraft.yaml"
        and file.parent.name == "factory"
        and (pointer == "/PipelineDraft")
    )


# H10 — D8: the response sets of the four operations EQUAL D8's table, read by operationId: get
# {200, 401, 403, 404}; patch {200, 401, 403, 404, 412, 422}; publish {200, 401, 403, 404, 409};
# create {200, 401, 403, 404, 409, 422}. No 429 on any; the 412 on the patch alone. Premise: the
# four operations.
def test_h10_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    for method, path, op in _four(failures):
        oid = str(op.get("operationId"))
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the four")
        elif declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
    assert failures == []


# H11 — D6, D1 (b): the seven problem schemas of lab/ are MINTED: each allOf of core's Problem and
# an object; status a const; code a const or an enum, x-open-enum true on each enum; the codes of
# Problem403PersonOnly are its four; every code of every schema is in core's ProblemCode (the
# registry gains nothing); every problem response of the four $refs one of the seven; no response
# documents a 429. Premise: the four operations.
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
            for item in sorted(codes - registry):
                failures.append(f"{name} admits {item}, which core's ProblemCode does not register")
        for method, where, op in _four(failures):
            if "429" in _responses(op):
                failures.append(f"{method} {where} documents a 429")
            for code_status in _responses(op):
                if not code_status.startswith("4") or code_status == "429":
                    continue
                schema = _schema(response(op, code_status, reader.ROOT))
                ref = schema.get("$ref") if isinstance(schema, dict) else None
                if not isinstance(ref, str) or Path(ref.partition("#")[0]).stem not in PROBLEMS:
                    failures.append(
                        f"{method} {where} {code_status} does not $ref one of the seven"
                    )
    except ValueError as exc:
        failures.append(f"a $ref of the lab documents names no file: {exc}")
    assert failures == []


# H12 — D1 (b), D6, D8: LabRulesDraft holds text and etag; LabRulesDraftPatch holds text alone;
# LabRulesVersion holds version, text, published_by and published_at; the create's 200 $refs the
# factory's PipelineDraft, never retyped; the text of the three entities is class B, the one
# class-B field; every other string without pattern, format, enum or const declares class D.
# Premise: none - each row walks the documents the tree holds, and names what is absent.
def test_h12_the_entities_carry_their_fields_and_the_classes_are_d_or_none() -> None:
    failures: list[str] = []
    documents: list[tuple[Path, dict[str, Any]]] = []
    text_ids: set[int] = set()
    try:
        for name, wanted in ENTITIES.items():
            loaded = _document(name, failures)
            if loaded is None:
                continue
            body, path = loaded
            documents.append((path, body))
            text_ids |= _text_ids(_walk_dicts(body))
            names = _property_names(_inline(body, path))
            for member in sorted(wanted):
                if member not in names:
                    failures.append(f"{name} holds no {member} member")
        patch = _document(PATCH, failures)
        if patch is not None:
            body, path = patch
            documents.append((path, body))
            text_ids |= _text_ids(_walk_dicts(body))
            names = _property_names(_inline(body, path))
            if names != PATCH_MEMBERS:
                failures.append(f"{PATCH} holds {sorted(names)}, the text alone")
        for op in [op for _, _, op in _four(failures)]:
            if str(op.get("operationId")) == "lab_createDraftFromExperiment":
                if not _factory_draft(_schema(response(op, "200", reader.ROOT))):
                    failures.append("the create's 200 does not $ref the factory's PipelineDraft")
        for file, pointer, node in _nodes(documents):
            marked = node.get(MARKER)
            if id(node) in text_ids:
                if marked != "B":
                    failures.append(f"{file.name}'s text is class {marked!r}, not B")
            elif marked == "B":
                failures.append(f"{file.name} holds a class-B string at {pointer}, the text alone")
            elif free_text(node) and marked != "D":
                failures.append(f"{file.name}: a free-text string at {pointer} declares {marked!r}")
    except ValueError as exc:
        failures.append(f"a $ref of the lab documents names no file: {exc}")
    assert failures == []


# H13 — D7: every response with content holds a non-empty examples map of $refs into the lab
# examples directory; each 2xx's map names a case ok; each example a $ref names holds a code of
# its own response, and each problem response names one example per code of its schema; each file
# of the directory is named by a $ref of one of the four (no orphan), and its <operationId> names
# an operation of the four that $refs it. Premise: the four operations.
def test_h13_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    directory = _at(reader.ROOT, reader.EXAMPLES)
    if not directory.is_dir():
        failures.append(f"{_rel(directory)} is absent: no example file exists")
    referenced: dict[str, set[str]] = {}
    walked = 0
    try:
        for _, _, op in _four(failures):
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
                        failures.append(f"{label} case {case} names no lab example: {ref}")
                        continue
                    referenced.setdefault(target.name, set()).add(oid)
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
        failures.append(f"a $ref of the lab documents names no file: {exc}")
    if walked == 0:
        failures.insert(0, "the example references walked are empty")
    for name in sorted(referenced):
        oid = name.split(".", 1)[0]
        if oid not in reader.FOUR_IDS:
            failures.append(f"{name} names no operation of the four")
        elif oid not in referenced[name]:
            failures.append(f"{name} is named by no operation {oid} $refs")
    for path in _example_files(reader.ROOT):
        if path.name not in referenced:
            failures.append(f"{path.name} is named by no $ref of the four: an orphan file")
    assert failures == []


# H14 — D7: each of the two scenarios the line names stands on exactly one file's root
# x-kroker-scenario: AS-BRN-05 on lab_updateRulesDraft.not-a-person-403.yaml, AS-EXIT2-06 on
# lab_createDraftFromExperiment.ok.yaml; the two ids the Serves cells name EQUAL the two the line
# names, as sets; no file of the lab directory carries another id, and no id stands on two files.
# Premise: none - the files the tree holds.
def test_h14_each_of_the_two_scenarios_stands_on_its_one_file() -> None:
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
                failures.append(f"{path.name} carries x-kroker-scenario {carried}, none of the two")
        for scenario, names in carriers.items():
            if len(names) != 1:
                failures.append(f"{scenario} stands on {len(names)} files, not exactly one")
    except ValueError as exc:
        failures.append(f"an example file of the lab directory is not a mapping: {exc}")
    named: set[str] = set()
    for row in inventory_rows():
        named |= set(SCENARIO_ID.findall(row["serves"]))
    if named != set(SCENARIO_FILES.values()):
        wanted = sorted(SCENARIO_FILES.values())
        failures.append(f"the Serves cells name {sorted(named)}, the line names {wanted}")
    assert failures == []


# H15 — D4 (E), D8: the ETag's round trip - the GET's 200 describes the draft's ETag, the draft
# holds an etag, and the PATCH takes If-Match REQUIRED: the pair the agents' own draft pair takes.
# Premise: the four operations.
def test_h15_the_etag_round_trip_holds_the_get_and_the_patch() -> None:
    failures: list[str] = []
    try:
        by_id = {str(op.get("operationId")): op for _, _, op in _four(failures)}
        get = by_id.get("lab_getRulesDraft")
        patch = by_id.get("lab_updateRulesDraft")
        if get is None:
            failures.append("lab_getRulesDraft: no operation")
        else:
            ok = _responses(get).get("200")
            headers = ok.get("headers") if isinstance(ok, dict) else None
            if not isinstance(headers, dict) or "ETag" not in headers:
                failures.append("lab_getRulesDraft's 200 describes no ETag header")
        if patch is None:
            failures.append("lab_updateRulesDraft: no operation")
        else:
            match = _header(patch, "If-Match")
            if match is None or match.get("required") is not True:
                failures.append("lab_updateRulesDraft takes no If-Match REQUIRED parameter")
        loaded = _document("LabRulesDraft", failures)
        if loaded is not None:
            body, path = loaded
            if "etag" not in _property_names(_inline(body, path)):
                failures.append("LabRulesDraft holds no etag member: the update's If-Match")
    except ValueError as exc:
        failures.append(f"a $ref of the lab documents names no file: {exc}")
    assert failures == []


# H16 — D8, F-T58-2: the AS-EXIT2-06 convergence - the create's ok example holds the created draft,
# the factory's PipelineDraft by $ref (never retyped); no agent principal could have performed the
# step: the create carries the P mark, x-kroker-principal person, and a 403 that admits
# not_a_person; the experiment's id is the path's own parameter. Premise: the four operations.
def test_h16_the_as_exit2_06_convergence_holds_the_draft_and_the_persons_step() -> None:
    failures: list[str] = []
    try:
        by_id = {str(op.get("operationId")): op for _, _, op in _four(failures)}
        create = by_id.get("lab_createDraftFromExperiment")
        if create is None:
            failures.append("lab_createDraftFromExperiment: no operation")
        else:
            if not _factory_draft(_schema(response(create, "200", reader.ROOT))):
                failures.append("the create's 200 does not $ref the factory's PipelineDraft")
            if create.get("x-kroker-principal") != "person":
                failures.append("the create carries no x-kroker-principal person")
            if not _admits(response(create, "403"), "not_a_person"):
                failures.append("the create's 403 admits no not_a_person")
            names = {
                str(deref(parameter, reader.PATHS).get("name"))
                for parameter in create.get("parameters", [])
                if deref(parameter, reader.PATHS).get("in") == "path"
            }
            if "experiment_id" not in names:
                failures.append("the create holds no experiment_id path parameter")
        value = _value("lab_createDraftFromExperiment.ok.yaml")
        if value is None:
            failures.append("lab_createDraftFromExperiment.ok.yaml is absent or holds no value")
        elif not isinstance(value, dict):
            failures.append("lab_createDraftFromExperiment.ok.yaml's value is not a mapping")
    except ValueError as exc:
        failures.append(f"a $ref of the lab documents names no file: {exc}")
    assert failures == []
