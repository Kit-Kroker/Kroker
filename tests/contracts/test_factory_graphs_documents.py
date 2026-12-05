"""The control plane's graphs' documents, the happy rows: the responses, the problem schemas, the
entities, the examples, the benchmarks' convergence and the parity chain (T055).

Complements `test_factory_graphs.py`, which holds the reader and the rows H01 to H09. This file
holds H10 to H16 of the contract `.workspace/tmp/2026-12-04-p7-T055-contract.md` (Part D, on D6 to
D8): the response sets of the eleven operations, the seven problem schemas (T054's, which T055
adds none to), the entities under `api/control-plane/components/schemas/factory/`, the examples
under `api/examples/control-plane/factory/`, the benchmarks' convergence and the parity chain. It
takes the reader from `test_factory_graphs.py` by name. Every row that needs a document the tree
does not hold fails by an assertion naming it; a walk over nothing fails as the first failure of
its row. The refusals are qa-chaos's, in `test_factory_graphs_chaos.py`.
"""

import json
import re
from pathlib import Path
from typing import Any

from tests.contracts import test_factory_graphs as reader
from tests.contracts.test_factory_graphs import (
    _at,
    _carriers,
    _cell_route,
    _code_values,
    _example_files,
    _marks,
    _merged,
    _nodes,
    _responses,
    _schema,
    deref,
    free_text,
    inventory_rows,
    load,
    operations,
    response,
)

# The response sets of the eleven operations, the D8 table, read by operationId.
STATUSES: dict[str, set[str]] = {
    "factory_getGraphCatalog": {"200", "401"},
    "factory_listShippedGraphs": {"200", "401"},
    "factory_parseGraph": {"200", "401"},
    "factory_serializeGraph": {"200", "401"},
    "factory_validateGraph": {"200", "401"},
    "factory_saveGraph": {"201", "401", "403", "409", "422"},
    "factory_getGraph": {"200", "401", "404"},
    "factory_getCompare": {"200", "401"},
    "factory_getInterfaces": {"200", "401"},
    "factory_startBenchmark": {"200", "401", "403", "409", "422"},
    "factory_scoreBenchmark": {"200", "401", "403", "404", "409"},
}
# T054's twelve operations (M13): the directory's other plane. H13 accepts their examples by the
# operationId alone; the eleven's own examples stay under the full refusal.
T054_TWELVE = frozenset(
    {
        "factory_listPipelines",
        "factory_createPipeline",
        "factory_getPipeline",
        "factory_getPipelineDraft",
        "factory_updatePipelineDraft",
        "factory_discardPipelineDraft",
        "factory_measurePipelineDraft",
        "factory_getMeasurement",
        "factory_publishPipeline",
        "factory_listPipelineVersions",
        "factory_getPipelineVersion",
        "factory_setPipelineLive",
    }
)
# The seven problem schemas of the domain (D6, T054's - T055 adds none): the file's name, its
# status, and the codes it admits.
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
# The two scenarios the task's line names (D7), each on exactly one file's root (F-T55-3).
SCENARIO_FILES: dict[str, str] = {
    "factory_validateGraph.ok.yaml": "AS-FAC-05",
    "factory_startBenchmark.ok.yaml": "AS-CLI-01",
}
# FR-FAC-020's own eight checks, each normalised (lower case, spaces and hyphens as underscores).
CHECKS = frozenset(
    {
        "reachability",
        "port_compatibility",
        "required_in_ports",
        "bounded_cycles",
        "references_resolve",
        "gate_shape",
        "path_to_a_terminal_outcome",
        "role_models",
    }
)
# The SC composite's own weights (FR-FAC-021): quality, cost, speed.
WEIGHTS = (0.6, 0.2, 0.2)
# The text an audit entry carries for the person's token channel (AS-CLI-01's own word).
TOKEN_CHANNEL = "token"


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


def _enum_values(node: Any) -> set[str]:
    """The text of every value an `enum` lists under `node`, at any depth."""
    values: set[str] = set()
    for mapping in _walk_dicts(node):
        listed = mapping.get("enum")
        if isinstance(listed, list):
            values |= {str(item) for item in listed}
    return values


def _numbers(node: Any) -> list[float]:
    """The numbers a schema holds as const, default, enum or example, at any depth."""
    found: list[float] = []
    for mapping in _walk_dicts(node):
        for key in ("const", "default", "enum", "example"):
            value = mapping.get(key)
            for item in value if isinstance(value, list) else [value]:
                if isinstance(item, int | float) and not isinstance(item, bool):
                    found.append(float(item))
    return found


def _property_names(node: Any) -> set[str]:
    """The names of every property declared under `node`, at any depth."""
    names: set[str] = set()
    for mapping in _walk_dicts(node):
        props = mapping.get("properties")
        if isinstance(props, dict):
            names |= {str(name) for name in props}
    return names


def _normal(text: str) -> str:
    """A check's name as the contract's words: lower case, spaces and hyphens as underscores."""
    return text.strip().lower().replace(" ", "_").replace("-", "_")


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


def _eleven_or_fail(failures: list[str]) -> list[tuple[str, str, dict[str, Any]]]:
    """The eleven operations the reader walks; the premise failure first when they are not eleven
    (an empty walk must not pass)."""
    found = operations(reader.ROOT)
    if len(found) != reader.OPERATIONS:
        failures.insert(
            0,
            f"premise: the eleven factory path items hold {len(found)} operations, "
            f"expected {reader.OPERATIONS}",
        )
    return found


def _run_card_id(failures: list[str]) -> dict[str, Any] | None:
    """The `id` property of the work domain's RunCard, the run id's form (CR-01): None, with the
    failure naming the file, when the tree does not hold it."""
    path = _at(reader.ROOT, reader.SCHEMAS / "work" / "RunCard.yaml")
    if not path.is_file():
        failures.append(
            "components/schemas/work/RunCard.yaml is absent: the run id's form is unread"
        )
        return None
    merged = _merged(_unwrap(load(path), path), path)
    card_id = _prop(merged.get("properties", {}), "id")
    return card_id or None


def _names_calling_person(value: Any) -> bool:
    """Whether a mapping of `value` is an audit entry whose principal is a person and whose channel
    is the token (AS-CLI-01: "each audit entry names Dana with the token channel")."""
    for mapping in _walk_dicts(value):
        principal = mapping.get("principal")
        if (
            mapping.get("channel") == TOKEN_CHANNEL
            and isinstance(principal, dict)
            and principal.get("kind") == "person"
            and isinstance(principal.get("id"), str)
            and principal["id"] != ""
        ):
            return True
    return False


# H10 — D8: the response sets of the eleven operations EQUAL the D8 table's, read by operationId.
# Premise: the eleven operations.
def test_h10_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    found = _eleven_or_fail(failures)
    for method, path, op in found:
        oid = str(op.get("operationId"))
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the eleven")
        elif declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
    walked = {str(op.get("operationId")) for _, _, op in found}
    for oid in sorted(set(STATUSES) - walked):
        failures.append(f"{oid} is in the D8 table, and no operation declares it")
    assert failures == []


# H11 — D6: the seven problem schemas of factory/ STAND (T055 adds none): each allOf of core's
# Problem and an object; status a const; code a const or an ENUM, x-open-enum true on each enum;
# every code of every schema is in core's ProblemCode. Every problem response of the eleven $refs
# one of the seven, of its own status; no row documents a 403 not_a_person or a 412.
def test_h11_the_seven_problem_schemas_stand_and_every_problem_response_is_one() -> None:
    failures: list[str] = []
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    core = _at(reader.ROOT, reader.CORE)
    for name, (wanted_status, wanted) in PROBLEMS.items():
        loaded = _document(name, failures)
        if loaded is None:
            continue
        body, path = loaded
        members = [m for m in body.get("allOf", []) if isinstance(m, dict)]
        if not any(_wraps_core(m, path, core) for m in members):
            failures.append(f"{name} does not wrap core's Problem by allOf")
        obj = next((m for m in members if "properties" in m), {})
        props = obj.get("properties", {})
        if _prop(props, "status").get("const") != wanted_status:
            failures.append(f"{name}'s status const is not {wanted_status}")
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
    found = _eleven_or_fail(failures)
    for method, route, op in found:
        label = f"{method} {route}"
        for status, spelled in _responses(op).items():
            if not status.startswith("4"):
                continue
            schema = _schema(spelled)
            ref = schema.get("$ref") if isinstance(schema, dict) else None
            stem = Path(ref.partition("#")[0]).stem if isinstance(ref, str) else None
            if stem not in PROBLEMS:
                failures.append(f"{label} {status}: its problem schema {ref!r} is none of seven")
            elif PROBLEMS[stem][0] != int(status):
                failures.append(f"{label} {status}: its problem schema {stem} is another status")
        if _admits(response(op, "403"), "not_a_person"):
            failures.append(f"{label} documents a 403 that admits not_a_person")
        if "412" in _responses(op):
            failures.append(f"{label} documents a 412, and no row of T055 carries E")
    assert failures == []


def _wraps_core(member: dict[str, Any], base: Path, core: Path) -> bool:
    """Whether an allOf member `$ref`s core.yaml's Problem by pointer."""
    ref = member.get("$ref")
    if not isinstance(ref, str):
        return False
    target = (base.parent / ref.partition("#")[0]).resolve()
    return target == core.resolve() and ref.partition("#")[2] == "/Problem"


def _admits(response_node: Any, code: str) -> bool:
    """Whether the body of a dereferenced response admits `code` as its `code` property."""
    return code in _own_codes(_schema(response_node)) if response_node is not None else False


# H12 — D8: GraphValidation's checks list FR-FAC-020's own eight by name, and each failed check
# carries its reason; GraphDocument requires sha, nodes and edges, and sha is the content's
# address, the layout excluded; ShippedGraphs holds the wire's three members; CompareView holds the
# SC composite's weights (0.6, 0.2, 0.2) and the rework heatmap; BenchmarkRun requires id and state,
# and its id is the run id's own form (RunCard's); no property carries class B; every string
# without pattern, format, enum or const declares class D. Read over the factory directory. And
# the three examples' own values (D7's ok cases, read by name): the validate example's checks list
# the eight, each failed one with its reason; the compare example's weights read 0.6 quality,
# 0.2 cost, 0.2 speed; the save example's sha is the content's address, computed over its nodes
# and edges (canonical JSON, the layout excluded). An example the tree does not hold fails by name.
def test_h12_the_entities_carry_their_fields_and_the_classes_are_d_or_none() -> None:
    failures: list[str] = []
    validation = _document("GraphValidation", failures)
    if validation is not None:
        body, path = validation
        checks = _prop(_merged(body, path).get("properties", {}), "checks")
        names = {_normal(value) for value in _enum_values(checks)}
        if names != CHECKS:
            failures.append(
                f"GraphValidation's checks name {sorted(names)}, "
                f"FR-FAC-020's eight are {sorted(CHECKS)}"
            )
        if "reason" not in _property_names(checks):
            failures.append("GraphValidation's checks carry no reason for a failed check")
    document = _document("GraphDocument", failures)
    if document is not None:
        body, path = document
        merged = _merged(body, path)
        required = set(merged.get("required", []))
        for name in ("sha", "nodes", "edges"):
            if name not in required:
                failures.append(f"GraphDocument does not require {name}")
        text = str(_prop(merged.get("properties", {}), "sha").get("description", "")).lower()
        if "content" not in text or "layout" not in text:
            failures.append(
                "GraphDocument's sha does not state the content's address, layout excluded"
            )
    shipped = _document("ShippedGraphs", failures)
    if shipped is not None:
        body, path = shipped
        members = set(_merged(body, path).get("properties", {}))
        if members != {"graphs", "checks", "sections"}:
            failures.append(
                f"ShippedGraphs holds {sorted(members)}, the wire's three are "
                "graphs, checks, sections"
            )
    compare = _document("CompareView", failures)
    if compare is not None:
        body, path = compare
        merged = _merged(body, path)
        numbers = _numbers(merged)
        if not (WEIGHTS[0] in numbers and numbers.count(WEIGHTS[1]) >= 2):
            failures.append(
                f"CompareView holds the numbers {sorted(numbers)}, the SC weights are 0.6, 0.2, 0.2"
            )
        if "rework" not in json.dumps(merged, default=str).lower():
            failures.append("CompareView holds no rework heatmap")
    run = _document("BenchmarkRun", failures)
    card_id = _run_card_id(failures)
    if run is not None:
        body, path = run
        merged = _merged(body, path)
        required = set(merged.get("required", []))
        for name in ("id", "state"):
            if name not in required:
                failures.append(f"BenchmarkRun does not require {name}")
        run_id = _prop(merged.get("properties", {}), "id")
        if card_id is None or run_id.get("pattern") != card_id.get("pattern"):
            failures.append("BenchmarkRun's id is not the run id's form (RunCard's id)")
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

    # The three examples' own values, read by name: the validate, compare and save ok cases.
    def example_value(name: str) -> dict[str, Any] | None:
        """The `value` of the factory example `name`; None, with the failure, when it is absent."""
        path = _at(reader.ROOT, reader.EXAMPLES / name)
        if not path.is_file():
            failures.append(f"{name} is absent: its value is read nowhere")
            return None
        value = load(path).get("value")
        if not isinstance(value, dict):
            failures.append(f"{name} holds no value mapping")
            return None
        return value

    validate_value = example_value("factory_validateGraph.ok.yaml")
    if validate_value is not None:
        listed = validate_value.get("checks")
        items = listed if isinstance(listed, list) else []
        checked: set[str] = set()
        for item in items:
            if isinstance(item, str):
                checked.add(_normal(item))
            elif isinstance(item, dict) and isinstance(item.get("name"), str):
                checked.add(_normal(item["name"]))
                failed = item.get("passed") is False or item.get("status") == "failed"
                if failed and not str(item.get("reason", "")).strip():
                    failures.append(f"the validate example lists {item['name']} with no reason")
        if not items:
            failures.append("the validate example lists no check")
        elif checked != CHECKS:
            failures.append(
                f"the validate example's checks name {sorted(checked)}, "
                f"FR-FAC-020's eight are {sorted(CHECKS)}"
            )
    compare_value = example_value("factory_getCompare.ok.yaml")
    if compare_value is not None:
        by_name = {"quality": WEIGHTS[0], "cost": WEIGHTS[1], "speed": WEIGHTS[2]}
        mappings = _walk_dicts(compare_value)
        held = [m for m in mappings if all(m.get(k) == v for k, v in by_name.items())]
        read = [", ".join(str(m.get(k)) for k in by_name) for m in mappings if "quality" in m]
        if not held:
            if read:
                failures.append(f"the SC weights read {read[0]}, expected 0.6, 0.2, 0.2 by name")
            else:
                failures.append("the compare example holds no SC weights by name")
    save_value = example_value("factory_saveGraph.ok.yaml")
    if save_value is not None:
        import hashlib

        held_sha = save_value.get("sha")
        nodes, edges = save_value.get("nodes"), save_value.get("edges")
        if not isinstance(held_sha, str) or nodes is None or edges is None:
            failures.append("the saved sha is not the content's address: no sha, nodes or edges")
        else:
            digest = held_sha[len("sha256:") :] if held_sha.startswith("sha256:") else held_sha
            content = json.dumps(
                {"nodes": nodes, "edges": edges}, sort_keys=True, separators=(",", ":")
            )
            if digest != hashlib.sha256(content.encode("utf-8")).hexdigest():
                failures.append("the saved sha is not the content's address")
    assert failures == []


# H13 — D7: every response with content holds a non-empty examples map of $refs into the factory
# examples directory; each 2xx's case is named exactly ok; each file's <operationId>.<case> names
# an operation of the eleven that $refs it, or an operation of T054's twelve (the directory's other
# plane, M13: its files pass on the operationId alone); each problem response names one example per
# code of its schema; every code in an example is one of its response's. Premise: the eleven.
def test_h13_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    directory = _at(reader.ROOT, reader.EXAMPLES)
    if not directory.is_dir():
        failures.append(f"components/examples: {reader._rel(directory)} is absent")
    files = _example_files(reader.ROOT)
    if not files:
        failures.append(f"{reader._rel(directory)} holds no file")
    found = _eleven_or_fail(failures)
    referenced: dict[str, set[str]] = {}
    for _, _, op in found:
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
    for file in files:
        oid = file.name.split(".", 1)[0]
        if oid not in STATUSES and oid not in T054_TWELVE:
            failures.append(f"{file.name} names no operation of the eleven or of T054's twelve")
        elif oid in STATUSES and oid not in referenced.get(file.name, set()):
            failures.append(f"{file.name} is named by no operation {oid} $refs")
    assert failures == []


# H14 — D7: each of the two scenarios the line names stands on exactly one file's root
# x-kroker-scenario, on the file D7 names (AS-FAC-05 on validate's ok, AS-CLI-01 on start's ok);
# no other file of the graphs carries an id, and neither id stands on a second file.
def test_h14_each_of_the_two_scenarios_stands_on_its_one_file() -> None:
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
    oids = set(reader.OPERATION_IDS)
    for path in _example_files(reader.ROOT):
        carried = load(path).get("x-kroker-scenario")
        if carried is None or path.name in SCENARIO_FILES:
            continue
        if carried in SCENARIO_FILES.values() or path.name.split(".", 1)[0] in oids:
            failures.append(
                f"{path.name} carries x-kroker-scenario {carried}, which is not its own"
            )
    assert failures == []


# H15 — F-T55-2: the start's ok example's id is a run id; the score's ok example names the SAME id;
# the score's run_id path parameter is the run id's form; the start's ok example's audit entry
# names the calling person with the token channel; and both operations' descriptions state the
# calling person and the run executing as the Kroker principal (the disclosure, not a mark).
def test_h15_the_benchmark_convergence_holds_over_the_start_score_and_audit() -> None:
    failures: list[str] = []
    ops = {str(op.get("operationId")): op for _, _, op in operations(reader.ROOT)}
    for oid in ("factory_startBenchmark", "factory_scoreBenchmark"):
        op = ops.get(oid)
        if op is None:
            failures.append(f"{oid}: no operation at its path")
            continue
        description = str(op.get("description", ""))
        for phrase in ("calling person", "Kroker principal"):
            if phrase not in description:
                failures.append(f"{oid}'s description does not state the {phrase}")
    card_id = _run_card_id(failures)
    pattern = str(card_id.get("pattern")) if card_id and card_id.get("pattern") else None
    start_path = _at(reader.ROOT, reader.EXAMPLES / "factory_startBenchmark.ok.yaml")
    score_path = _at(reader.ROOT, reader.EXAMPLES / "factory_scoreBenchmark.ok.yaml")
    start_id: str | None = None
    if not start_path.is_file():
        failures.append(f"{start_path.name} is absent: its run id and audit entry are read nowhere")
    else:
        value = load(start_path).get("value")
        raw_id = value.get("id") if isinstance(value, dict) else None
        start_id = raw_id if isinstance(raw_id, str) else None
        if start_id is None or pattern is None or re.fullmatch(pattern, start_id) is None:
            failures.append(f"{start_path.name} holds no run id: {raw_id!r}")
        if not _names_calling_person(value):
            failures.append(
                f"{start_path.name} holds no audit entry naming the calling person "
                "with the token channel"
            )
    if not score_path.is_file():
        failures.append(f"{score_path.name} is absent: its run id is read nowhere")
    else:
        value = load(score_path).get("value")
        score_id = value.get("id") if isinstance(value, dict) else None
        if start_id is not None and score_id != start_id:
            failures.append(
                f"{score_path.name} names run {score_id!r}, the start names {start_id!r}"
            )
    score = ops.get("factory_scoreBenchmark")
    if score is not None:
        for parameter in score.get("parameters", []):
            resolved = deref(parameter, reader.PATHS)
            if isinstance(resolved, dict) and resolved.get("name") == "run_id":
                schema = deref(resolved.get("schema", {}), reader.PATHS)
                if not (isinstance(schema, dict) and schema.get("pattern") == pattern):
                    failures.append("the score's run_id path parameter is not the run id's form")
    assert failures == []


# H16 — D4 (par), M27: the parity chain restated over the files: each of the nine parity routes is
# carried EXACTLY ONCE by an operation of the control plane's path files, its value the route's
# bare path; no benchmark operation carries x-kroker-parity. The extractor's own list is H04's.
def test_h16_the_parity_chain_holds_over_the_files() -> None:
    failures: list[str] = []
    carried = _carriers(reader.ROOT)
    parity_rows = [row for row in inventory_rows() if "par" in _marks(row)]
    if len(parity_rows) != len(reader.PARITY_OPERATIONS):
        failures.append(f"the inventory names {len(parity_rows)} par rows, expected nine")
    for row in parity_rows:
        expected = _cell_route(row)
        places = [
            f"{file} {method} {path}" for file, method, path, value in carried if value == expected
        ]
        if len(places) != 1:
            failures.append(
                f"{row['operation_id']}: {expected} is carried by {len(places)} operations "
                "of the path files, expected once"
            )
    for file, method, path, value in carried:
        if path.startswith("/benchmarks"):
            failures.append(
                f"{file} {method} {path} carries {value}, and the benchmarks carry none"
            )
    assert failures == []
