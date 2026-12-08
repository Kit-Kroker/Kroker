"""The metrics domain's documents plane (T062): the response sets, the problem schemas, the
entities, the examples, the two scenarios, the period's enum and the examples' own words.

Complements `test_metrics.py`, which holds the reader and the rows H01 to H06 of
`.workspace/tmp/2026-12-08-p7-T062-contract.md`, Part D. This file holds H07 to H13 of the same
contract: the response sets of the six operations (D8), the three problem schemas and the codes
they admit (D1 (b), D6), the entities and their fields (D8, D9), the examples (D7), the two
scenarios (D7), the period's enum and the scope's refusals (D2, D5, F-T62-6), and the contract's own
words in the examples (D7, D8). It takes the reader from `test_metrics.py` by name. A row that
needs a document the tree does not hold fails by an assertion naming it, never by an exception.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

from tests.contracts import test_metrics as reader
from tests.contracts.test_metrics import (
    _at,
    _code_values,
    _example_files,
    _inline,
    _locate,
    _nodes,
    _oid,
    _params,
    _rel,
    _responses,
    _schema,
    _six,
    deref,
    free_text,
    load,
    response,
)

# D1 (b), D6: the domain's three problem schemas, minted - each its status and the one code it
# admits.
PROBLEMS: dict[str, tuple[int, set[str]]] = {
    "Problem401Unauthenticated": (401, {"unauthenticated"}),
    "Problem404NotFound": (404, {"not_found"}),
    "Problem422ValidationFailed": (422, {"validation_failed"}),
}
# D8's table, by operationId: the response sets the six document, verbatim.
STATUSES: dict[str, set[str]] = {
    "metrics_getKpis": {"200", "401", "404", "422"},
    "metrics_getClosedRunsPerWeek": {"200", "401", "404"},
    "metrics_getRunTime": {"200", "401", "404", "422"},
    "metrics_getBySource": {"200", "401", "404", "422"},
    "metrics_getChainVsSwarm": {"200", "401", "404", "422"},
    "metrics_getDecisionWaits": {"200", "401", "404", "422"},
}
# D1 (b), D8: the twelve entities of the directory, by file stem.
ENTITIES = (
    "Kpis",
    "KpiTile",
    "ClosedRunsPerWeek",
    "ClosedRunsWeek",
    "RunTime",
    "RunTimeStage",
    "BySource",
    "SourceRow",
    "ChainVsSwarm",
    "ModeQuality",
    "DecisionWaits",
    "RoleWaits",
)
# D8: the four tiles of FR-RD-011, with the members each KpiTile holds.
TILES = (
    "finished_without_person",
    "cost_per_merged_pr",
    "merged_prs_per_week",
    "median_wait_on_you",
)
TILE_FIELDS = ("value", "unit", "sparkline", "delta")
# D8: each entity's members, the names the contract gives them, verbatim.
MEMBERS: dict[str, tuple[str, ...]] = {
    "Kpis": ("period", "project", *TILES),
    "KpiTile": TILE_FIELDS,
    "ClosedRunsPerWeek": ("project", "weeks"),
    "ClosedRunsWeek": ("week_start", "by_outcome", "total"),
    "RunTime": ("period", "project", "runs", "total_s", "median_run_s", "stages"),
    "RunTimeStage": ("stage", "elapsed_s", "share"),
    "BySource": ("period", "project", "sources"),
    "SourceRow": ("source", "runs", "merged", "unpriced_runs", "cost_usd"),
    "ChainVsSwarm": ("period", "project", "chain", "swarm"),
    "ModeQuality": ("cases", "verified_share", "rework", "merged", "cost_usd"),
    "DecisionWaits": ("period", "project", "decisions", "median_s", "p90_s", "by_role"),
    "RoleWaits": ("decisions", "median_s", "p90_s"),
}
# D8: the members that are a `$ref` into another schema; `[]` marks an array of them.
REFS: dict[str, dict[str, str]] = {
    "Kpis": {"project": "ProjectRef", **{tile: "KpiTile" for tile in TILES}},
    "ClosedRunsPerWeek": {"project": "ProjectRef", "weeks": "ClosedRunsWeek[]"},
    "RunTime": {"project": "ProjectRef", "stages": "RunTimeStage[]"},
    "BySource": {"project": "ProjectRef", "sources": "SourceRow[]"},
    "SourceRow": {"cost_usd": "Money"},
    "ChainVsSwarm": {"project": "ProjectRef", "chain": "ModeQuality", "swarm": "ModeQuality"},
    "ModeQuality": {"cost_usd": "Money"},
    "DecisionWaits": {"project": "ProjectRef"},
}
# The core's schemas, `$ref`d and never retyped (F-T50-1); the rest sit in the directory.
CORE_NAMES = frozenset({"ProjectRef", "Money"})
# D8 (the ruling of turn 516): the seven person roles of api/permissions.yaml's `roles:`, the keys
# of DecisionWaits' by_role.
ROLES = frozenset({"owner", "tech_lead", "product_owner", "developer", "designer", "qa", "viewer"})
# D7, F-T62-5: the two cases of the KPIs' one 2xx - `ok` and the median-wait case.
KPI_CASES = frozenset({"ok", "median-wait-200"})
# D7: the two scenarios the Serves cells name, each on exactly one file of this domain's.
SCENARIO_FILES: dict[str, str] = {
    "AS-RD-02": "metrics_getKpis.ok.yaml",
    "AS-RD-03": "metrics_getKpis.median-wait-200.yaml",
}
SCENARIO_TOKEN = re.compile(r"(\d{3})$")


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (`Kpis.yaml` holds `Kpis:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _document(name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the metrics directory, unwrapped, and its file; None, with the failure
    naming the file, when the tree does not hold it."""
    path = _at(reader.ROOT, reader.SCHEMAS / f"{name}.yaml")
    if not path.is_file():
        failures.append(f"components/schemas/metrics/{name}.yaml is absent")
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


def _required(body: dict[str, Any]) -> set[str]:
    """The names a schema requires, as a set; empty when it requires none."""
    required = body.get("required")
    return {str(name) for name in required} if isinstance(required, list) else set()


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
    try:
        _, file, found = _locate(node["$ref"], base)
    except ValueError:
        return False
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


def _schema_file(name: str) -> Path:
    """The file a schema name lives in: the core's for ProjectRef and Money, else the directory."""
    if name in CORE_NAMES:
        return _at(reader.ROOT, reader.CORE)
    return _at(reader.ROOT, reader.SCHEMAS / f"{name}.yaml")


def _targets(node: Any, base: Path, name: str) -> bool:
    """Whether a property names the schema `name` by `$ref`; `name[]` names its array's items."""
    if name.endswith("[]"):
        items = node.get("items") if isinstance(node, dict) else None
        return _points_at(items, base, _schema_file(name[:-2]), f"/{name[:-2]}")
    return _points_at(node, base, _schema_file(name), f"/{name}")


def _own_codes(schema_node: Any) -> set[str]:
    """The codes a response's problem schema admits by its OWN object member: the allOf member that
    holds properties (core's Problem holds the `code` by a `$ref`, not here)."""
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


# H07 — D8: the response sets of the six EQUAL D8's table, read by operationId; no 403, no 409, no
# 412 and no 429 on any of the six. Premise: the six operations.
def test_h07_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    for method, path, op in _six(failures):
        oid = _oid(op)
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the six")
            continue
        if declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
        for banned in ("403", "409", "412", "429"):
            if banned in declared:
                failures.append(f"{oid} documents a {banned}, and no row of the six does")
    assert failures == []


# H08 — D1 (b), D6: the domain's THREE problem schemas are MINTED and nothing else of their kind is
# in the directory: Problem401Unauthenticated, Problem404NotFound and Problem422ValidationFailed,
# each an allOf wrapping core's Problem, each admitting exactly its code, and each code REGISTERED
# in core's ProblemCode (the registry gains nothing); every 4xx of the six `$ref`s its own schema
# of the three, the status it pins; no row documents a 429. Premise: the six operations.
def test_h08_the_three_problem_schemas_are_minted_and_register_their_codes() -> None:
    failures: list[str] = []
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    core = _at(reader.ROOT, reader.CORE)
    try:
        present = {path.stem for path in reader.SCHEMAS.glob("Problem*.yaml")}
        if present != set(PROBLEMS):
            failures.append(f"the directory's problem schemas are {sorted(present)}, the three")
        for name, (_, wanted) in PROBLEMS.items():
            loaded = _document(name, failures)
            if loaded is None:
                continue
            body, path = loaded
            members = [m for m in body.get("allOf", []) if isinstance(m, dict)]
            if not any(_refers(m, path, core, "/Problem") for m in members):
                failures.append(f"{name} does not wrap core's Problem by allOf")
            codes = _own_codes(body)
            if codes != wanted:
                failures.append(f"{name} admits {sorted(codes)}, expected {sorted(wanted)}")
            for item in sorted(codes - registry):
                failures.append(f"{name} admits {item}, which core's ProblemCode does not register")
        for method, where, op in _six(failures):
            if "429" in _responses(op):
                failures.append(f"{method} {where} documents a 429")
            for status in _responses(op):
                if not status.startswith("4"):
                    continue
                ref = _schema(response(op, status, reader.ROOT))
                target = ref.get("$ref") if isinstance(ref, dict) else None
                stem = Path(target.partition("#")[0]).stem if isinstance(target, str) else ""
                if stem not in PROBLEMS or PROBLEMS[stem][0] != int(status):
                    failures.append(f"{_oid(op)} {status} does not $ref its own problem schema")
    except ValueError as exc:
        failures.append(f"a $ref of the metrics documents names no file: {exc}")
    assert failures == []


# H09 — D8, D6: the twelve entities carry their members and their `$ref`s. Kpis holds period,
# project and the four tiles of FR-RD-011, each a KpiTile of value, unit, sparkline and delta, all
# REQUIRED;
# the others hold the members D8 names (the core's ProjectRef and Money by `$ref`, the matrix of
# DecisionWaits keyed by the seven person roles, each a RoleWaits). NO entity holds an etag or a
# write body; no string of the twelve is free text - each has a pattern, a format, an enum or a
# const. Premise: the twelve schemas.
def test_h09_the_entities_carry_their_members_and_none_is_free_text() -> None:
    failures: list[str] = []
    try:
        _entities(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the metrics documents names no file: {exc}")
    assert failures == []


def _entities(failures: list[str]) -> None:
    """The H09 walk: every entity's members, its `$ref`s, its matrix, and the free text of the
    directory."""
    loaded: dict[str, tuple[dict[str, Any], Path]] = {}
    for name in ENTITIES:
        found = _document(name, failures)
        if found is not None:
            loaded[name] = found
    for name, (body, path) in loaded.items():
        props = _raw_props(body)
        names = set(props)
        wanted = set(MEMBERS[name])
        if not wanted <= names:
            failures.append(f"{name} lacks {sorted(wanted - names)}")
        if name in ("Kpis", "KpiTile") and not wanted <= _required(body):
            failures.append(f"{name} does not require {sorted(wanted - _required(body))}")
        for field in sorted(names):
            if field == "etag" or "body" in field:
                failures.append(f"{name} holds {field}, and no entity holds an etag or a body")
        for field, target in REFS.get(name, {}).items():
            if field in props and not _targets(props[field], path, target):
                failures.append(f"{name}.{field} is not a $ref of {target} by $ref")
        if name == "DecisionWaits":
            _by_role(props, path, failures)
    for file, pointer, node in _nodes(
        [(path, load(path)) for path in sorted(reader.SCHEMAS.glob("*.yaml"))]
    ):
        if free_text(node):
            failures.append(
                f"{_rel(file)} {pointer} is a string with no pattern, format, enum or const"
            )


def _by_role(props: dict[str, Any], path: Path, failures: list[str]) -> None:
    """The H09 matrix: by_role's properties are the seven person roles of D8, each a RoleWaits
    `$ref`."""
    matrix = _prop(props, "by_role").get("properties")
    if not isinstance(matrix, dict) or set(matrix) != ROLES:
        failures.append(
            f"DecisionWaits' by_role holds {sorted(matrix or {})}, the seven person roles"
        )
        return
    target = _schema_file("RoleWaits")
    for role in sorted(ROLES):
        if not _points_at(matrix[role], path, target, "/RoleWaits"):
            failures.append(f"DecisionWaits' by_role {role} is not a $ref of RoleWaits")


# H10 — D7, F-T62-5: the examples are referenced, named and one per code. Every file under
# api/examples/control-plane/metrics/ is referenced by exactly one operation response, and by a file
# of that directory; each case is named and ends in its response's status token; each 2xx holds the
# cases its operation carries - the KPIs' `ok` and `median-wait-200`, the others `ok` alone; each
# 4xx holds one example per code its problem schema admits, and no other. Premise: the directory
# holds files.
def test_h10_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    try:
        _examples(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the metrics examples names no file: {exc}")
    assert failures == []


def _examples(failures: list[str]) -> None:
    """The H10 walk: every example referenced once, named, and one per code of its response."""
    files = _example_files()
    if not files:
        failures.append("premise: the metrics examples directory holds no file")
    names = {path.resolve() for path in files}
    directory = reader.EXAMPLES.resolve()
    referenced: Counter[Path] = Counter()
    for _, _, op in _six(failures):
        oid = _oid(op)
        for status in _responses(op):
            entries = _entries(op, status)
            if entries is None:
                continue
            if not entries:
                failures.append(f"{oid} {status} documents content and no example")
            cases = {case for case, _, _ in entries}
            if status.startswith("2"):
                wanted = KPI_CASES if oid == "metrics_getKpis" else {"ok"}
                if cases != wanted:
                    failures.append(
                        f"{oid} {status} holds {sorted(cases)}, expected {sorted(wanted)}"
                    )
            codes = _own_codes(_schema(response(op, status, reader.ROOT)))
            seen: Counter[str] = Counter()
            for case, target, ref in entries:
                referenced[target] += 1
                if not case.strip():
                    failures.append(f"{oid} {status} holds an example with no name")
                if not target.is_relative_to(directory):
                    failures.append(f"{oid} {status} names {ref}, outside the metrics directory")
                    continue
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


# H11 — D7, F-T62-5: each of the TWO scenarios the Serves cells name stands on exactly one file of
# this domain's: AS-RD-02 on metrics_getKpis.ok.yaml and AS-RD-03 on
# metrics_getKpis.median-wait-200.yaml; no other id stands on any file of this domain's (AS-RD-01 is
# T063's); no id stands on two files. Premise: the directory holds files.
def test_h11_each_of_the_two_scenarios_stands_on_its_one_file() -> None:
    failures: list[str] = []
    try:
        _scenarios(failures)
    except ValueError as exc:
        failures.append(f"a file of the metrics examples is not a mapping: {exc}")
    assert failures == []


def _scenarios(failures: list[str]) -> None:
    """The H11 walk: each id on its one file, and no other id on any file of the domain."""
    files = _example_files()
    if not files:
        failures.append("premise: the metrics examples directory holds no file")
    carried: Counter[str] = Counter()
    for path in files:
        doc = _example(path)
        marker = doc.get("x-kroker-scenario") if doc is not None else None
        if marker is not None:
            carried[str(marker)] += 1
    for scenario, name in SCENARIO_FILES.items():
        example = _example(_at(reader.ROOT, reader.EXAMPLES / name))
        if example is None:
            failures.append(f"{name} is absent: the scenario {scenario} stands on no file")
        elif example.get("x-kroker-scenario") != scenario:
            failures.append(f"{name} does not carry the scenario {scenario}")
        if carried[scenario] != 1:
            failures.append(f"{scenario} stands on {carried[scenario]} files, expected one")
    for scenario in sorted(set(carried) - set(SCENARIO_FILES)):
        failures.append(f"{scenario} stands on a file of this domain, and it is not one of the two")


# H12 — D2, D5, D8, F-T62-6: the period's enum and the scope's refusals. The period parameter of the
# five that take it is an enum of exactly 7d, 30d, 90d, marked closed; each of the five 200s
# carries the period it was computed over; a 404 on every operation; a 422 on the five alone.
# Premise: the six operations.
def test_h12_the_period_is_a_closed_three_and_the_scope_is_refused_alone() -> None:
    failures: list[str] = []
    try:
        _periods(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the metrics operations names no file: {exc}")
    assert failures == []


def _periods(failures: list[str]) -> None:
    """The H12 walk: the enum of each period, its 200's period, and the refusals of each row."""
    for _, _, op in _six(failures):
        oid = _oid(op)
        declared = set(_responses(op))
        if "404" not in declared:
            failures.append(f"{oid} documents no 404 (not_found)")
        takes = oid in reader.PERIOD_IDS
        if ("422" in declared) != takes:
            failures.append(f"{oid}: the 422 is {'422' in declared}, the five alone carry it")
        if not takes:
            continue
        periods = [param for param in _params(op) if param.get("name") == "period"]
        schema = deref(periods[0].get("schema"), reader.PATHS) if len(periods) == 1 else None
        values = schema.get("enum") if isinstance(schema, dict) else None
        if not isinstance(values, list) or set(values) != reader.PERIODS or len(values) != 3:
            failures.append(f"{oid}: the period's schema is not an enum of 7d, 30d, 90d")
        if isinstance(schema, dict) and schema.get("x-open-enum") is not False:
            failures.append(f"{oid}: the period's schema is not marked x-open-enum: false, closed")
        body = response(op, "200", reader.ROOT)
        if body is None or "period" not in _all_props(_inline(_schema(body), reader.PATHS)):
            failures.append(f"{oid}'s 200 does not carry the period it was computed over")


# H13 — D7, D8: the contract's own words in the examples. The KPIs' ok is AS-RD-02's Then: the
# period 30d, the four tiles, one tile in its empty state (value null, sparkline [], delta null).
# The median-wait-200 file holds the median_wait_on_you tile (AS-RD-03). The closed runs' ok holds
# twelve weeks and no period. The chain-vs-swarm's ok holds a verified_share and a rework. By
# source's ok holds an unpriced_runs count on each row. NO example holds an etag or a Lab health
# block. Premise: the example files.
def test_h13_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    try:
        _words(failures)
    except ValueError as exc:
        failures.append(f"a file of the metrics examples is not a mapping: {exc}")
    assert failures == []


def _words(failures: list[str]) -> None:
    """The H13 walk: the words of each example, and the absence of an etag or a health block."""
    files = _example_files()
    if not files:
        failures.append("premise: the metrics examples directory holds no file")
    kpis = _value("metrics_getKpis.ok.yaml")
    if not isinstance(kpis, dict):
        failures.append("the KPIs' ok holds no value")
    else:
        if kpis.get("period") != "30d":
            failures.append(f"the KPIs' ok is for {kpis.get('period')!r}, not 30d")
        for tile in TILES:
            if not isinstance(kpis.get(tile), dict):
                failures.append(f"the KPIs' ok holds no {tile} tile")
        empty = [
            tile
            for tile in TILES
            if isinstance(kpis.get(tile), dict)
            and kpis[tile].get("value") is None
            and kpis[tile].get("sparkline") == []
            and kpis[tile].get("delta") is None
        ]
        if len(empty) != 1:
            failures.append(f"the KPIs' ok holds {len(empty)} tiles in the empty state, not one")
    median = _value("metrics_getKpis.median-wait-200.yaml")
    if not isinstance(median, dict) or not isinstance(median.get("median_wait_on_you"), dict):
        failures.append("the median-wait-200 file holds no median_wait_on_you tile")
    closed = _value("metrics_getClosedRunsPerWeek.ok.yaml")
    weeks = closed.get("weeks") if isinstance(closed, dict) else None
    if not isinstance(weeks, list) or len(weeks) != 12:
        failures.append("the closed runs' ok does not hold twelve weeks")
    if isinstance(closed, dict) and "period" in closed:
        failures.append("the closed runs' ok holds a period, and the closed runs take none")
    chain = _value("metrics_getChainVsSwarm.ok.yaml")
    mode = chain.get("chain") if isinstance(chain, dict) else None
    if not isinstance(mode, dict) or not {"verified_share", "rework"} <= set(mode):
        failures.append("the chain-vs-swarm's ok holds no verified_share and rework")
    source = _value("metrics_getBySource.ok.yaml")
    rows = source.get("sources") if isinstance(source, dict) else None
    if not isinstance(rows, list) or not rows:
        failures.append("by source's ok holds no sources")
    elif any(
        not isinstance(row, dict) or not isinstance(row.get("unpriced_runs"), int) for row in rows
    ):
        failures.append("by source's ok holds a row with no unpriced_runs count")
    for path in files:
        doc = _example(path)
        if doc is None:
            continue
        for _, _, node in _nodes([(path, doc)]):
            for key in node:
                name = str(key).lower()
                if name == "etag" or "health" in name:
                    failures.append(
                        f"{_rel(path)} holds {key}, and no example holds an etag or health"
                    )
