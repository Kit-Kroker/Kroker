"""The factory pipelines' documents, the happy rows: the responses, the problem schemas, the
entities, the examples and the guard's chain (T054).

Complements `test_factory_pipelines.py`, which holds the reader and the rows H01 to H09. This file
holds H10 to H16 of the same contract (Part D, on D6 to D8): the response sets of the twelve
operations, the seven problem schemas and the entities under
`api/control-plane/components/schemas/factory/`, and the examples under
`api/examples/control-plane/factory/`. It takes the reader from `test_factory_pipelines.py` by
name, and its constants as attributes (`reader.PATHS`). The refusals are qa-chaos's, in
`test_factory_pipelines_chaos.py`. Every row that needs a document the tree does not hold fails by
an assertion naming it.
"""

from pathlib import Path
from typing import Any

import jsonschema

from tests.contracts import test_factory_pipelines as reader
from tests.contracts.test_factory_pipelines import (
    _at,
    _code_values,
    _example_files,
    _header,
    _index,
    _inline,
    _locate,
    _merged,
    _nodes,
    _props,
    _responses,
    _schema,
    _twelve,
    deref,
    free_text,
    load,
    response,
)

# The response sets of the twelve operations, the D8 table, read by operationId.
STATUSES: dict[str, set[str]] = {
    "factory_listPipelines": {"200", "401"},
    "factory_createPipeline": {"201", "401", "403", "409", "422"},
    "factory_getPipeline": {"200", "401", "404"},
    "factory_getPipelineDraft": {"200", "401", "404"},
    "factory_updatePipelineDraft": {"200", "401", "403", "404", "412", "422"},
    "factory_discardPipelineDraft": {"200", "401", "403", "404", "412"},
    "factory_measurePipelineDraft": {"200", "401", "403", "404", "409"},
    "factory_getMeasurement": {"200", "401", "404"},
    "factory_publishPipeline": {"200", "401", "403", "404", "409", "422"},
    "factory_listPipelineVersions": {"200", "401", "404"},
    "factory_getPipelineVersion": {"200", "401", "404"},
    "factory_setPipelineLive": {"200", "401", "403", "404", "412", "422"},
}
# The seven problem schemas (D6): the file's name, its status, and the codes it admits.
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
# The six members of core's Problem, and no field beyond them (F-T54-6).
PROBLEM_MEMBERS = frozenset({"type", "title", "status", "detail", "instance", "code"})
# The eight scenarios the task's line names (D7), each on exactly one file's root.
SCENARIO_FILES: dict[str, str] = {
    "factory_updatePipelineDraft.ok.yaml": "AS-EXIT2-01",
    "factory_measurePipelineDraft.ok.yaml": "AS-EXIT2-02",
    "factory_publishPipeline.ok.yaml": "AS-EXIT2-03",
    "factory_publishPipeline.not-in-mapped-role-403.yaml": "AS-EXIT2-04",
    "factory_getPipeline.ok.yaml": "AS-FAC-01",
    "factory_getPipelineDraft.three-changes.yaml": "AS-FAC-02",
    "factory_updatePipelineDraft.removed-step-needed-422.yaml": "AS-FAC-03",
    "factory_setPipelineLive.ok.yaml": "AS-FAC-04",
}
CHANGE_LISTS = 4


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (`Measurement.yaml` holds `Measurement:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _document(name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the factory directory, unwrapped, and its file; None, with the
    failure naming the file, when the tree does not hold it."""
    path = _at(reader.ROOT, reader.FACTORY / f"{name}.yaml")
    if not path.is_file():
        failures.append(f"components/schemas/factory/{name}.yaml is absent")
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
    registry = load(reader._at(reader.ROOT, reader.CORE)).get("ProblemCode", {}).get("enum")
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


# H10 — D8: the response sets of the twelve operations EQUAL the D8 table's, read by operationId.
# Premise: the twelve operations.
def test_h10_the_response_sets_are_the_d8_table() -> None:
    found = _twelve()
    failures: list[str] = []
    for method, path, op in found:
        oid = str(op.get("operationId"))
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the twelve")
        elif declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
    assert failures == []


# H11 — D6: the seven problem schemas of factory/: each allOf of core's Problem and an object;
# status a const; code a const or an ENUM, x-open-enum true on each enum; the enum of
# Problem403PersonOnly EQUALS its four codes; every code of every schema is in core's ProblemCode.
def test_h11_the_seven_problem_schemas_wrap_core_and_admit_registered_codes() -> None:
    failures: list[str] = []
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    core = _at(reader.ROOT, reader.CORE)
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
    assert failures == []


# H12 — D8: PipelineDraft requires etag, base_version, change_count and changes, and changes holds
# the four lists of FR-FAC-008; PipelinePublishRequest takes EXACTLY ONE of measurement_id and
# unmeasured (neither fails it, both fail it); Measurement requires id, pipeline, baseline and
# state; each draft example's change_count EQUALS the entries over its four lists; no property is
# class B; every string without pattern, format, enum or const declares class D.
def test_h12_the_entities_carry_their_fields_and_the_classes_are_d_or_none() -> None:
    failures: list[str] = []
    draft = _document("PipelineDraft", failures)
    if draft is not None:
        body, path = draft
        required = set(_merged(body, path).get("required", []))
        for name in ("etag", "base_version", "change_count", "changes"):
            if name not in required:
                failures.append(f"PipelineDraft does not require {name}")
        changes = _props(_prop(_merged(body, path).get("properties", {}), "changes"), path)
        lists = [name for name, spec in changes.items() if spec.get("type") == "array"]
        if len(changes) != CHANGE_LISTS or len(lists) != CHANGE_LISTS:
            failures.append(
                f"PipelineDraft.changes holds {len(changes)} properties, not four lists"
            )
    publish = _document("PipelinePublishRequest", failures)
    if publish is not None:
        body, path = publish
        validator = jsonschema.Draft202012Validator(_inline(body, path))
        if not any(True for _ in validator.iter_errors({})):
            failures.append("PipelinePublishRequest accepts neither measurement_id nor unmeasured")
        if not any(
            True for _ in validator.iter_errors({"measurement_id": "m", "unmeasured": True})
        ):
            failures.append("PipelinePublishRequest accepts both measurement_id and unmeasured")
        if any(True for _ in validator.iter_errors({"unmeasured": True})):
            failures.append("PipelinePublishRequest refuses unmeasured alone")
        exactly = [
            error
            for error in validator.iter_errors({"measurement_id": "m"})
            if error.validator in ("oneOf", "anyOf", "required", "not")
        ]
        if exactly:
            failures.append("PipelinePublishRequest refuses measurement_id alone by its count")
    measurement = _document("Measurement", failures)
    if measurement is not None:
        body, path = measurement
        required = set(_merged(body, path).get("required", []))
        for name in ("id", "pipeline", "baseline", "state"):
            if name not in required:
                failures.append(f"Measurement does not require {name}")
    drafts = 0
    for file in _example_files(reader.ROOT):
        value = load(file).get("value")
        for mapping in _walk_dicts(value):
            if "change_count" not in mapping or "changes" not in mapping:
                continue
            drafts += 1
            changes = mapping["changes"] if isinstance(mapping["changes"], dict) else {}
            entries = sum(len(v) for v in changes.values() if isinstance(v, list))
            if mapping["change_count"] != entries:
                failures.append(
                    f"{file.name}: change_count is {mapping['change_count']}, "
                    f"the entries over its lists are {entries}"
                )
    if drafts == 0:
        failures.insert(0, "the draft examples walked are empty")
    directory = _at(reader.ROOT, reader.FACTORY)
    files = sorted(directory.rglob("*.yaml")) if directory.is_dir() else []
    if not files:
        failures.append(f"{reader._rel(directory)} holds no schema file")
    for file, _, node in _nodes([(path, load(path)) for path in files]):
        if node.get(reader.MARKER) == "B":
            failures.append(f"{file.name} holds a property of class B")
        if free_text(node) and node.get(reader.MARKER) != "D":
            failures.append(
                f"{file.name}: a free-text string declares {reader.MARKER} "
                f"{node.get(reader.MARKER)!r}, not D"
            )
    # F-T54-13 (ruling 0441): the publish's ok example holds exactly one of the two members at
    # the root of its value - measurement_id alone, or unmeasured: true alone; never both, never
    # neither.
    ok_path = _at(reader.ROOT, reader.EXAMPLES / "factory_publishPipeline.ok.yaml")
    if not ok_path.is_file():
        failures.append(f"{reader._rel(ok_path)} is absent: the publish's two members are unread")
    else:
        answer = load(ok_path).get("value")
        if not isinstance(answer, dict):
            failures.append(f"{ok_path.name} holds no mapping as its value")
        else:
            measured_here = answer.get("measurement_id") is not None
            unmeasured_here = answer.get("unmeasured") is True
            if measured_here == unmeasured_here:
                held = "both" if measured_here else "neither"
                failures.append(
                    f"{ok_path.name} holds {held} of measurement_id and unmeasured: true"
                )
    assert failures == []


# H13 — D7: every response with content holds a non-empty examples map of $refs into the factory
# examples directory; each 2xx's case is named exactly ok; each file's <operationId>.<case> names an
# operation of the twelve that $refs it; each problem response names one example per code of its
# schema, and every code in an example is one of its response's. The walk (the last loop) reads
# the files the twelve's refs name, not the whole directory: the directory-whole guard DUTY
# transferred to T055's h13 (test_factory_graphs_documents.py, rows 546-547), which refuses a file
# naming neither the eleven nor the twelve. The union invariant is held there, not lost here.
def test_h13_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    directory = _at(reader.ROOT, reader.EXAMPLES)
    if not directory.is_dir():
        failures.append(f"components/examples: {reader._rel(directory)} is absent")
    files = _example_files(reader.ROOT)
    if not files:
        failures.append(f"{reader._rel(directory)} holds no file")
    referenced: dict[str, set[str]] = {}
    for _, _, op in _twelve():
        oid = str(op.get("operationId"))
        for status in _responses(op):
            entries = _example_entries(op, status)
            if entries is None:
                continue
            label = f"{oid} {status}"
            if not entries:
                failures.append(f"{label} holds no examples map")
                continue
            if status.startswith("2") and "ok" not in {case for case, _, _ in entries}:
                failures.append(f"{label} names no case ok")
            codes = (
                _own_codes(_schema(response(op, status, reader.ROOT))) if status >= "4" else set()
            )
            shown: set[str] = set()
            for case, target, ref in entries:
                if not target.is_file() or target.parent != directory.resolve():
                    failures.append(f"{label} case {case} names no factory example: {ref}")
                    continue
                referenced.setdefault(target.name, set()).add(oid)
                value = load(target).get("value")
                wrote = value.get("code") if isinstance(value, dict) else None
                shown.add(str(wrote))
                if status >= "4" and wrote not in codes:
                    failures.append(f"{label} case {case} holds code {wrote!r}, not its response's")
            if status >= "4" and (len(entries) != len(codes) or shown != codes):
                failures.append(
                    f"{label} names {len(entries)} examples for {sorted(codes)}, one per code"
                )
    for name in sorted(referenced):
        oid = name.split(".", 1)[0]
        if oid not in STATUSES:
            failures.append(f"{name} names no operation of the twelve")
        elif oid not in referenced[name]:
            failures.append(f"{name} is named by no operation {oid} $refs")
    assert failures == []


# H14 — D7, F-T54-4: each of the eight scenarios stands on exactly one file's root
# x-kroker-scenario, on the file D7 names; no file OF THE TWELVE carries another id. The foreign
# check reads the twelve's own files, by operationId; the directory-whole duty transferred to T055's
# h13 (test_factory_graphs_documents.py, rows 546-547), which refuses a file naming neither plane.
def test_h14_each_of_the_eight_scenarios_stands_on_its_one_file() -> None:
    failures: list[str] = []
    directory = _at(reader.ROOT, reader.EXAMPLES)
    if not directory.is_dir():
        failures.append(f"{reader._rel(directory)} is absent")
    for name, scenario in SCENARIO_FILES.items():
        path = directory / name
        if not path.is_file():
            failures.append(f"{name} is absent: its scenario {scenario} stands on no file")
            continue
        if load(path).get("x-kroker-scenario") != scenario:
            failures.append(f"{name} does not carry x-kroker-scenario {scenario}")
    for path in _example_files(reader.ROOT):
        if path.name.split(".", 1)[0] not in STATUSES:
            continue
        carried = load(path).get("x-kroker-scenario")
        if carried is not None and path.name not in SCENARIO_FILES:
            failures.append(f"{path.name} carries x-kroker-scenario {carried}, none of its eight")
    assert failures == []


# H15 — F-T54-3, F-T54-5: the measurement id IS the benchmark run id, one string three readers:
# the measure's ok example's id, the measurement GET's ok example's id and the publish's ok
# example's measurement_id; the publish's ok example carries live: true.
def test_h15_the_measurement_id_is_one_string_read_three_ways() -> None:
    failures: list[str] = []
    ids: dict[str, Any] = {}
    for name, key in (
        ("factory_measurePipelineDraft.ok.yaml", "id"),
        ("factory_getMeasurement.ok.yaml", "id"),
        ("factory_publishPipeline.ok.yaml", "measurement_id"),
    ):
        path = _at(reader.ROOT, reader.EXAMPLES / name)
        if not path.is_file():
            failures.append(f"{name} is absent: its {key} is read nowhere")
            continue
        value = load(path).get("value")
        ids[name] = value.get(key) if isinstance(value, dict) else None
        if ids[name] is None:
            failures.append(f"{name} holds no {key}")
    if len(set(map(str, ids.values()))) > 1:
        failures.append(f"the measurement ids differ: {ids}")
    publish = _at(reader.ROOT, reader.EXAMPLES / "factory_publishPipeline.ok.yaml")
    if publish.is_file():
        value = load(publish).get("value")
        if not (isinstance(value, dict) and value.get("live") is True):
            failures.append("factory_publishPipeline.ok.yaml does not carry live: true")
    assert failures == []


# H16 — F-T54-6: the draft GET's ok example holds an etag, and its 200 declares an ETag header; the
# update's and the discard's operations take If-Match; every 412 example's code is stale_if_match
# and its members are Problem's six - none a draft.
def test_h16_the_guard_chain_holds_from_the_read_to_the_refusal() -> None:
    failures: list[str] = []
    index = _index(_twelve())
    get_draft = index.get(("GET", "/pipelines/{pipeline_id}/draft"))
    if get_draft is None:
        failures.append("GET /pipelines/{pipeline_id}/draft: no operation")
    else:
        answer = response(get_draft, "200")
        headers = answer.get("headers") if isinstance(answer, dict) else None
        if not isinstance(headers, dict) or "ETag" not in headers:
            failures.append("the draft GET declares no ETag header on its 200")
    ok = _at(reader.ROOT, reader.EXAMPLES / "factory_getPipelineDraft.ok.yaml")
    if not ok.is_file():
        failures.append("factory_getPipelineDraft.ok.yaml is absent: its etag is read nowhere")
    else:
        value = load(ok).get("value")
        if not (isinstance(value, dict) and isinstance(value.get("etag"), str)):
            failures.append("factory_getPipelineDraft.ok.yaml holds no etag")
    for method, path in (
        ("PATCH", "/pipelines/{pipeline_id}/draft"),
        ("DELETE", "/pipelines/{pipeline_id}/draft"),
    ):
        op = index.get((method, path))
        header = _header(op, "If-Match") if op is not None else None
        if header is None or header.get("required") is not True:
            failures.append(f"{method} {path} does not take If-Match as required")
    walked = 0
    for _, path, op in _twelve():
        if "412" not in _responses(op):
            continue
        for case, target, ref in _example_entries(op, "412") or []:
            walked += 1
            if not target.is_file():
                failures.append(f"{path} 412 case {case} names no file: {ref}")
                continue
            value = load(target).get("value")
            if not isinstance(value, dict):
                failures.append(f"{target.name} holds no problem object")
                continue
            if value.get("code") != "stale_if_match":
                failures.append(f"{target.name} holds code {value.get('code')!r}")
            extra = set(value) - PROBLEM_MEMBERS
            if extra:
                failures.append(f"{target.name} holds members {sorted(extra)} beyond Problem's six")
    if walked == 0:
        failures.insert(0, "the 412 examples walked are empty")
    assert failures == []
