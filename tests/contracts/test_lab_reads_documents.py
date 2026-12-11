"""The data plane's Lab reads (T065): the documents, the problem schemas, the entities, the
examples, the seven scenarios and the examples' own words - the rows H07 to H12 of
`.workspace/tmp/2026-12-10-p7-T065-contract.md`, Part D.

The reader is taken by name from `tests/contracts/test_lab_reads.py`, which holds the Lab's walk.
A row that reads a document the tree does not hold fails by an assertion naming it, never by an
exception: a `$ref` that names no file is caught where the row reads it and reported as a failure.
"""

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from tests.contracts.test_lab_reads import (
    CORE,
    EXAMPLES,
    SCHEMAS,
    _code_values,
    _locate,
    _nodes,
    _oid,
    _rel,
    _responses,
    _schema,
    deref,
    free_text,
    lab_operations,
    load,
    response,
)

# D8's table, by operationId: the response sets the seven document, verbatim.
STATUSES: dict[str, set[str]] = {
    "lab_listExperiments": {"200", "401", "422"},
    "lab_getExperiment": {"200", "401", "404"},
    "lab_listIslands": {"200", "401"},
    "lab_listCaseSets": {"200", "401"},
    "lab_getRules": {"200", "401", "404"},
    "lab_getHealth": {"200", "401"},
    "lab_listFinalists": {"200", "401"},
}
# D6: the one code each problem status admits. The seven read; no write and no mark (D4), so no
# 403, 409 or 412 is documented, and no 429 is on any row.
CODES: dict[str, set[str]] = {
    "401": {"unauthenticated"},
    "404": {"not_found"},
    "422": {"validation_failed"},
}
# D1 (b), D8: the Lab's own problem schemas, MINTED by this task, each by its file's name.
PROBLEMS: dict[str, str] = {
    "Problem401Unauthenticated": "401",
    "Problem404NotFound": "404",
    "Problem422ValidationFailed": "422",
}
# D8: the entities of the lab directory, each by its file's name (the entity's own schema).
ENTITIES: tuple[str, ...] = (
    "HiddenNumber",
    "ExperimentList",
    "ExperimentSummary",
    "ExperimentRef",
    "Experiment",
    "LabFlag",
    "LabTransition",
    "IslandList",
    "Island",
    "CaseSetList",
    "CaseSet",
    "LabRules",
    "LabHealth",
    "LabHealthTile",
    "DayPoint",
    "FinalistList",
    "Finalist",
)
# D8: the lists, each holding `items` and `page`, the page the core's `PageInfo` by `$ref`.
LISTS: tuple[str, ...] = ("ExperimentList", "IslandList", "CaseSetList", "FinalistList")
# D8, F-T65-l: the sentinel's three branches - a number, `null` and the string `hidden`.
SENTINEL = "HiddenNumber"
# D8, RULED: the Hidden case set's properties - counts and refresh date alone.
HIDDEN_TIER = frozenset({"id", "tier", "hidden_count", "hidden_refreshed_on"})
# D8, F-T65-f: the health's tiles - EXACTLY six - and a tile's series - at most eight day-points.
HEALTH_TILES = 6
SERIES_MAX = 8
# D7: the seven scenario files, each on ITS OWN operation's file, in the one domain (F-T65-b).
SCENARIO_FILES: dict[str, str] = {
    "AS-LAB-01": "lab_listExperiments.ok.yaml",
    "AS-LAB-02": "lab_getHealth.ok.yaml",
    "AS-LAB-03": "lab_listIslands.ok.yaml",
    "AS-LAB-04": "lab_listFinalists.ok.yaml",
    "AS-LAB-05": "lab_getRules.ok.yaml",
    "AS-LAB-06": "lab_listCaseSets.ok.yaml",
    "AS-EXIT2-05": "lab_getExperiment.ok.yaml",
}
# D8 (AS-EXIT2-05's Then): the lifecycle's own words, in order.
LIFECYCLE: tuple[str, ...] = ("gated", "evaluated", "finalist", "approved", "scored")
STATUS_TOKEN = re.compile(r"(\d{3})(?:\.|$|-)")
BLOCK = re.compile(r"^(brain|quota|quotas|secret|secrets|codec)($|[_-])", re.IGNORECASE)
GATE_REFUSAL = re.compile(r"gate[_ -]refusal")
PROJECT_KEYS = frozenset({"project", "project_id"})


def _entity_path(name: str) -> Path:
    """The file an entity lives in: the lab directory's `<Name>.yaml`."""
    return SCHEMAS / f"{name}.yaml"


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem; any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _raw_ref(node: Any) -> str | None:
    """The `$ref` a schema node holds as written, or None when it holds none."""
    ref = node.get("$ref") if isinstance(node, dict) else None
    return ref if isinstance(ref, str) else None


def _follow(node: Any, base: Path) -> tuple[Any, Path]:
    """The node a schema node's `$ref` names and the file it lives in; the node itself, with its
    file, when it names none. A `$ref` that names no file raises ValueError (the rows catch it)."""
    ref = _raw_ref(node)
    if ref is None:
        return node, base
    target, file, pointer = _locate(ref, base)
    if not pointer:
        target = _unwrap(target, file) if isinstance(target, dict) else target
    return target, file


def _points_to(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a schema is a `$ref` that names `pointer` in `target`, directly or as a member of
    an allOf, oneOf or anyOf."""
    candidates = [node]
    if isinstance(node, dict):
        for key in ("allOf", "oneOf", "anyOf"):
            members = node.get(key)
            if isinstance(members, list):
                candidates.extend(members)
    for candidate in candidates:
        ref = _raw_ref(candidate)
        if ref is None:
            continue
        try:
            _, file, found = _locate(ref, base)
        except ValueError:
            continue
        if file == target.resolve() and found == pointer:
            return True
    return False


def _registry() -> set[str]:
    """The registered codes: the enum of core.yaml's ProblemCode."""
    registry = load(CORE).get("ProblemCode", {}).get("enum")
    return {str(code) for code in registry} if isinstance(registry, list) else set()


def _examples_of(op: dict[str, Any], status: str, base: Path) -> list[tuple[str, Path, str]] | None:
    """The examples of the response at `status`: (case, file, ref) for each `$ref`, followed from
    the path file; None when the response documents no content."""
    body = response(op, status, base)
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
                target = (base.parent / ref.partition("#")[0]).resolve()
                entries.append((str(case), target, ref))
    return entries


def _example(target: Path) -> dict[str, Any] | None:
    """The example file's whole mapping, or None when the tree does not hold the file."""
    return load(target) if target.is_file() else None


def _example_files() -> list[Path]:
    """Every file under the lab examples directory, in order; none when it is absent."""
    if not EXAMPLES.is_dir():
        return []
    return sorted(path for path in EXAMPLES.rglob("*") if path.is_file())


def _value(oid: str, case: str) -> Any:
    """The `value` of the example file `<oid>.<case>.yaml` of the lab directory, or None."""
    example = _example(EXAMPLES / f"{oid}.{case}.yaml")
    return example.get("value") if example is not None else None


def _text(value: Any) -> str:
    """A value as the text of its JSON, for the words a row looks for."""
    return json.dumps(value, default=str, sort_keys=True)


def _unwrap_response(op: dict[str, Any], status: str, base: Path) -> dict[str, Any]:
    """The schema a problem response's body holds, its `$ref` followed (deref, from the path file
    `base`); {} when it has none."""
    schema = deref(_schema(response(op, status, base)), base)
    return schema if isinstance(schema, dict) else {}


def _premise(failures: list[str], operations: list[Any]) -> None:
    """The premise of a row that walks the seven operations: a list walked empty is a failure."""
    if not operations:
        failures.append("premise: the Lab's path file holds no operation, expected 7")


# H07 — D8: the response sets EQUAL D8's table, read by operationId: each of the seven documents its
# own set; no 403, 409, 412 or 429 on any of the seven. Premise: the seven operations.
def test_h07_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    operations = lab_operations()
    _premise(failures, operations)
    for method, path, op, _ in operations:
        oid = _oid(op)
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the seven")
            continue
        if declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
        for status in sorted(declared & {"403", "409", "412", "429"}):
            failures.append(f"{oid} documents a {status}, and no row of the seven does")
    assert failures == []


# H08 — D1 (b), D6: the lab domain's own problem schemas are MINTED in the lab directory; each
# problem response of the seven `$ref`s a schema of THAT directory, and the codes it admits are the
# codes CODES gives its status, each REGISTERED in core's ProblemCode (the registry gains nothing).
# The examples' codes are read here too: each example of a problem response holds a code its status
# admits, and no unregistered one (the chaos seat's C09 names this row). No CsrfRejected, and no
# 403, 409 or 412 schema is minted. Premise: the seven operations.
def test_h08_the_domain_mints_its_problem_schemas_and_they_register() -> None:
    failures: list[str] = []
    operations = lab_operations()
    _premise(failures, operations)
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    if not SCHEMAS.is_dir():
        failures.append(f"{_rel(SCHEMAS)} is absent: the lab problem schemas stand on no file")
    try:
        for _, _, op, base in operations:
            oid = _oid(op)
            for status in sorted(_responses(op)):
                if not status.startswith("4"):
                    continue
                ref = _raw_ref(_schema(response(op, status, base)))
                if ref is None:
                    failures.append(f"{oid} {status} documents no problem schema by $ref")
                    continue
                target = (base.parent / ref.partition("#")[0]).resolve()
                if target.parent != SCHEMAS.resolve():
                    failures.append(f"{oid} {status} $refs {ref}, not a schema of the lab")
                    continue
                if not target.is_file():
                    failures.append(f"{oid} {status} $refs {ref}, and the tree holds no such file")
                    continue
                codes = _code_values(_unwrap(load(target), target))
                if codes != CODES.get(status, set()):
                    failures.append(
                        f"{oid} {status} admits {sorted(codes)}, "
                        f"expected {sorted(CODES.get(status, set()))}"
                    )
                for item in sorted(codes - registry):
                    failures.append(f"{oid} {status} admits {item}, not in ProblemCode")
                for case, target, _ in _examples_of(op, status, base) or []:
                    doc = _example(target)
                    value = doc.get("value") if doc is not None else None
                    code = value.get("code") if isinstance(value, dict) else None
                    if code not in CODES.get(status, set()):
                        failures.append(
                            f"{oid} {status} holds an example {case!r} with code {code!r}, "
                            f"the status admits {sorted(CODES.get(status, set()))}"
                        )
                    elif str(code) not in registry:
                        failures.append(f"{oid} {status} example {case!r}: {code} unregistered")
        if SCHEMAS.is_dir():
            for file in sorted(SCHEMAS.glob("*.yaml")):
                body = load(file)
                if "csrf_rejected" in _code_values(body) or file.stem == "CsrfRejected":
                    failures.append(f"{_rel(file)} mints csrf_rejected: no data-plane session")
                if re.match(r"Problem40[39]|Problem409|Problem412", file.stem):
                    failures.append(f"{_rel(file)} mints a 403, 409 or 412: no write here")
    except ValueError as exc:
        failures.append(f"a $ref of the lab's documents names no file: {exc}")
    for name in PROBLEMS:
        if not (SCHEMAS / f"{name}.yaml").is_file():
            failures.append(f"{_rel(SCHEMAS / (name + '.yaml'))} is absent: a lab problem schema")
    assert failures == []


# H09 — D8, F-T50-1, F-T65-d, F-T65-f, F-T65-i, F-T65-l: the entities. `HiddenNumber` is THREE
# branches - a number, `null` and the string `hidden`; `ExperimentSummary`'s `hidden` and `gap` are
# REQUIRED and each the sentinel by `$ref`, never inlined; the Hidden case set's shape holds
# `hidden_count` and `hidden_refreshed_on` and no other property; `LabHealth` holds `as_of` and
# `tiles` of EXACTLY six, each tile's series at most eight day-points; the lists hold `items` and
# `page`, the page the core's `PageInfo` by `$ref`, never retyped; no entity carries a project;
# every free-text string declares its content class. Premise: the entity files.
def test_h09_the_entities_carry_their_members_and_their_refs() -> None:
    failures: list[str] = []
    if not SCHEMAS.is_dir():
        failures.append(f"{_rel(SCHEMAS)} is absent: the entities stand on no file")
    for name in ENTITIES:
        if not _entity_path(name).is_file():
            failures.append(f"{_rel(_entity_path(name))} is absent: {name} is unwritten")
    try:
        _entities(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the lab's documents names no file: {exc}")
    assert failures == []


def _entities(failures: list[str]) -> None:
    """The H09 walk: the sentinel, the summary's sentinel members, the Hidden case set, the health,
    the lists' pages, the project words and the free text of the lab directory."""
    sentinel = _entity_path(SENTINEL)
    if sentinel.is_file():
        branches = _unwrap(load(sentinel), sentinel).get("oneOf")
        listed = branches if isinstance(branches, list) else []
        members = [deref(member, sentinel) for member in listed]
        if len(members) != 3 or not _three_branches(members):
            failures.append("HiddenNumber is not three branches: number, null and hidden")
    summary = _entity_path("ExperimentSummary")
    if summary.is_file():
        body = _unwrap(load(summary), summary)
        props = _mapping(body.get("properties"))
        required = body.get("required")
        for member in ("hidden", "gap"):
            node = props.get(member)
            if node is None:
                failures.append(f"ExperimentSummary lacks {member}")
                continue
            if _ref_file_of(node, summary) != sentinel.resolve():
                failures.append(f"ExperimentSummary.{member} is not the sentinel by $ref")
            if not isinstance(required, list) or member not in required:
                failures.append(f"ExperimentSummary.{member} is not REQUIRED")
    case_set = _entity_path("CaseSet")
    if case_set.is_file():
        _hidden_branch(failures, case_set)
    health = _entity_path("LabHealth")
    if health.is_file():
        _health(failures, health)
    for name in LISTS:
        path = _entity_path(name)
        if not path.is_file():
            continue
        props = _mapping(_unwrap(load(path), path).get("properties"))
        for member in ("items", "page"):
            if member not in props:
                failures.append(f"{name} lacks {member}")
        page = props.get("page")
        if page is not None and not _points_to(page, path, CORE, "/PageInfo"):
            failures.append(f"{name}.page is not the core's PageInfo by $ref")
    if (SCHEMAS / "PageInfo.yaml").is_file():
        failures.append("lab/PageInfo.yaml retypes the core's PageInfo, which is $ref'd")
    for file in sorted(SCHEMAS.glob("*.yaml")) if SCHEMAS.is_dir() else []:
        for _, pointer, node in _nodes([(file, load(file))]):
            if PROJECT_KEYS & set(_mapping(node.get("properties")).keys()):
                failures.append(f"{_rel(file)} {pointer} carries a project")
            if free_text(node) and "x-kroker-content-class" not in node:
                failures.append(f"{_rel(file)} {pointer} is free text with no content class")


def _three_branches(members: list[Any]) -> bool:
    """Whether three branches are a number, `null` and the string `hidden`, each once."""
    numbers = [m for m in members if isinstance(m, dict) and m.get("type") == "number"]
    nulls = [m for m in members if isinstance(m, dict) and m.get("type") == "null"]
    hidden = [
        m
        for m in members
        if isinstance(m, dict) and m.get("type") == "string" and m.get("enum") == ["hidden"]
    ]
    return len(numbers) == 1 and len(nulls) == 1 and len(hidden) == 1


def _mapping(node: Any) -> dict[str, Any]:
    """A node as a mapping, or {} when it holds none."""
    return node if isinstance(node, dict) else {}


def _ref_file_of(node: Any, base: Path) -> Path | None:
    """The file a schema node's `$ref` names, or None when it names none or no file."""
    ref = _raw_ref(node)
    if ref is None:
        return None
    try:
        _, file, _ = _locate(ref, base)
    except ValueError:
        return None
    return file


def _hidden_branch(failures: list[str], path: Path) -> None:
    """The Hidden tier's branch of CaseSet: the one oneOf member that holds `hidden_count`, its
    properties EXACTLY the four RULED names, and no other property (additionalProperties: false)."""
    branches = _unwrap(load(path), path).get("oneOf")
    members = [deref(member, path) for member in branches] if isinstance(branches, list) else []
    hidden = [
        m
        for m in members
        if isinstance(m, dict) and "hidden_count" in _mapping(m.get("properties"))
    ]
    if len(hidden) != 1:
        failures.append(f"CaseSet holds {len(hidden)} branches with hidden_count, expected one")
        return
    branch = hidden[0]
    keys = set(_mapping(branch.get("properties")))
    if keys != HIDDEN_TIER:
        failures.append(f"CaseSet's Hidden branch holds {sorted(keys)}, expected counts alone")
    if branch.get("additionalProperties") is not False:
        failures.append("CaseSet's Hidden branch admits other properties: additionalProperties")


def _health(failures: list[str], path: Path) -> None:
    """LabHealth: `as_of` and `tiles` of EXACTLY six; each tile's `series` at most eight."""
    props = _mapping(_unwrap(load(path), path).get("properties"))
    for member in ("as_of", "tiles"):
        if member not in props:
            failures.append(f"LabHealth lacks {member}")
    tiles_node, tiles_file = _follow(props.get("tiles", {}), path)
    if not isinstance(tiles_node, dict):
        return
    if tiles_node.get("minItems") != HEALTH_TILES or tiles_node.get("maxItems") != HEALTH_TILES:
        failures.append(f"LabHealth's tiles are not EXACTLY {HEALTH_TILES}")
    tile, tile_file = _follow(tiles_node.get("items", {}), tiles_file)
    tile_props = _mapping(_mapping(tile).get("properties"))
    series, _ = _follow(tile_props.get("series", {}), tile_file)
    if not isinstance(series, dict) or series.get("maxItems") != SERIES_MAX:
        failures.append(f"LabHealthTile's series is not at most {SERIES_MAX} day-points")


# H10 — D7, D6: the examples are referenced, named and one per code. Every file under the lab
# directory is referenced by exactly one operation response (no orphan), and each reference lies in
# the lab directory; each case is named, and a 4xx case ends in its status token; each 2xx's one
# case is `ok`; each 4xx holds one example per code its problem schema admits, and no other.
# Premise: the example files.
def test_h10_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the lab examples directory holds no file")
    try:
        _examples(failures, files)
    except ValueError as exc:
        failures.append(f"a $ref of the lab's examples names no file: {exc}")
    assert failures == []


def _examples(failures: list[str], files: list[Path]) -> None:
    """The H10 walk: every example referenced once, named, in the directory, and one per code."""
    referenced: Counter[Path] = Counter()
    operations = lab_operations()
    _premise(failures, operations)
    for _, _, op, base in operations:
        oid = _oid(op)
        for status in _responses(op):
            entries = _examples_of(op, status, base)
            if entries is None:
                continue
            if not entries:
                failures.append(f"{oid} {status} documents content and no example")
            cases = {case for case, _, _ in entries}
            if status.startswith("2") and cases != {"ok"}:
                failures.append(f"{oid} {status} holds {sorted(cases)}, expected ['ok']")
            codes = _code_values(_unwrap_response(op, status, base))
            seen: Counter[str] = Counter()
            for case, target, ref in entries:
                referenced[target] += 1
                if not case.strip():
                    failures.append(f"{oid} {status} holds an example with no name")
                if not target.is_relative_to(EXAMPLES.resolve()):
                    failures.append(f"{oid} {status} names {ref}, outside the lab directory")
                    continue
                if status.startswith("4"):
                    token = STATUS_TOKEN.search(case)
                    if token is None or token.group(1) != status:
                        failures.append(f"{oid}: case {case!r} does not name {status}")
                example = _example(target)
                if example is None:
                    failures.append(f"{oid} {status} names {ref}, and the tree holds no such file")
                    continue
                value = example.get("value")
                if status.startswith("4"):
                    code = value.get("code") if isinstance(value, dict) else None
                    seen[str(code)] += 1
            if status.startswith("4") and (
                set(seen) != codes or any(count != 1 for count in seen.values())
            ):
                failures.append(
                    f"{oid} {status} holds codes {sorted(seen)} once each, "
                    f"the response admits {sorted(codes)}"
                )
    for file in files:
        if referenced[file.resolve()] != 1:
            failures.append(
                f"{_rel(file)} is referenced {referenced[file.resolve()]} times, expected once"
            )


# H11 — D7, F-T65-b (RULED): each of the SEVEN scenarios the line names stands on exactly one file
# of this task's, each on ITS OWN operation's file: AS-LAB-01 on lab_listExperiments.ok.yaml,
# AS-LAB-02 on lab_getHealth.ok.yaml, AS-LAB-03 on lab_listIslands.ok.yaml, AS-LAB-04 on
# lab_listFinalists.ok.yaml, AS-LAB-05 on lab_getRules.ok.yaml, AS-LAB-06 on
# lab_listCaseSets.ok.yaml, AS-EXIT2-05 on lab_getExperiment.ok.yaml; no other id on any file
# of this task's; no id on two.
# Premise: the example files.
def test_h11_each_of_the_seven_scenarios_stands_on_its_one_file() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the lab examples directory holds no file")
    carried: Counter[str] = Counter()
    for path in files:
        doc = _example(path)
        marker = doc.get("x-kroker-scenario") if doc is not None else None
        if marker is not None:
            carried[str(marker)] += 1
    for scenario, name in SCENARIO_FILES.items():
        example = _example(EXAMPLES / name)
        if example is None:
            failures.append(f"{name} is absent: the scenario {scenario} stands on no file")
        elif example.get("x-kroker-scenario") != scenario:
            failures.append(f"{name} does not carry the scenario {scenario}")
        if carried[scenario] != 1:
            failures.append(f"{scenario} stands on {carried[scenario]} files, expected one")
    for scenario in sorted(set(carried) - set(SCENARIO_FILES)):
        failures.append(f"{scenario} stands on a file of this task's, not one of the seven")
    assert failures == []


# H12 — D8, the scenarios' own Then clauses in the examples: the experiments list's `ok` is the
# AGENT principal's view - its `hidden` and `gap` read `hidden` on every row (AS-LAB-01); the
# experiment's `ok` carries the lifecycle gated → evaluated → finalist → approved → scored, in
# order, each transition naming its writer (AS-EXIT2-05); the islands' `ok` shows "not a parent"
# (AS-LAB-03); the case sets' `ok` shows the Hidden tier's counts and refresh date alone
# (AS-LAB-06); the rules' `ok` is a published document (AS-LAB-05); the health's `ok` shows the
# gate-refusals tile among its six (AS-LAB-02); the finalists' `ok` shows the approved finalist
# (AS-LAB-04); NO example holds a Brain, quota, secret or codec block. Premise: the example files.
def test_h12_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the lab examples directory holds no file")
    _words(failures, files)
    assert failures == []


def _words(failures: list[str], files: list[Path]) -> None:
    """The H12 walk: the words of each named example, and no Brain, quota, secret or codec key."""
    listing = _value("lab_listExperiments", "ok")
    rows = listing.get("items") if isinstance(listing, dict) else None
    if not isinstance(rows, list) or not rows:
        failures.append("the experiments list's ok holds no row")
    else:
        for row in rows:
            masked = isinstance(row, dict) and row.get("hidden") == row.get("gap") == "hidden"
            if not masked:
                failures.append("the experiments list's ok shows a hidden score or gap unmasked")
                break
    experiment = _value("lab_getExperiment", "ok")
    transitions = experiment.get("transitions") if isinstance(experiment, dict) else None
    states = [t.get("to_state") for t in transitions if isinstance(t, dict)] if transitions else []
    if not _in_order(states, LIFECYCLE):
        failures.append(
            "the experiment's ok does not carry gated, evaluated, finalist, approved "
            "and scored, in order"
        )
    if any(not isinstance(t, dict) or not t.get("writer") for t in transitions or []):
        failures.append("the experiment's ok holds a transition that names no writer")
    if "not a parent" not in _text(_value("lab_listIslands", "ok")):
        failures.append('the islands\' ok shows no experiment "not a parent"')
    cases = _value("lab_listCaseSets", "ok")
    hidden = [
        item
        for item in (cases.get("items") if isinstance(cases, dict) else None) or []
        if isinstance(item, dict) and item.get("tier") == "hidden"
    ]
    if len(hidden) != 1 or set(hidden[0]) != HIDDEN_TIER:
        failures.append("the case sets' ok does not show the Hidden tier's counts and date alone")
    rules = _value("lab_getRules", "ok")
    if not isinstance(rules, dict) or rules.get("published_at") is None:
        failures.append("the rules' ok is not a published document")
    if not GATE_REFUSAL.search(_text(_value("lab_getHealth", "ok"))):
        failures.append("the health's ok shows no gate-refusals tile among its six")
    if "approved" not in _text(_value("lab_listFinalists", "ok")):
        failures.append("the finalists' ok shows no approved finalist")
    for path in files:
        doc = _example(path)
        if doc is None:
            continue
        for _, _, node in _nodes([(path, doc)]):
            for key in node:
                if BLOCK.match(str(key)):
                    failures.append(f"{_rel(path)} holds {key}, a Brain, quota, secret or codec")


def _in_order(states: list[Any], wanted: tuple[str, ...]) -> bool:
    """Whether `wanted` occurs in `states` as a subsequence, in its order."""
    position = 0
    for state in states:
        if position < len(wanted) and state == wanted[position]:
            position += 1
    return position == len(wanted)
