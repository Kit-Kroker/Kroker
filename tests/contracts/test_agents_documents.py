"""The agents domain's documents, the happy rows: the responses, the problem schemas, the entities,
the examples and the scenarios (T056, T057).

Complements `test_agents.py`, which holds the reader and the rows H01 to H09 and H17 to H24. This
file holds H10 to H16 of T056's contract (Part D, on D6 to D9) and H25 to H28 of T057's (Part D):
the response sets of the operations, the problem schemas and the entities under
`api/control-plane/components/schemas/agents/`, and the examples under
`api/examples/control-plane/agents/`. It takes the reader from `test_agents.py` by name. The
refusals are qa-chaos's, in `test_agents_chaos.py`. Every row that needs a document the tree does
not hold fails by an assertion naming it.

H13 and H14 are AMENDED for T057 (the orphan-file duty, D9): H13 walks the seventeen operations and
names every file of the examples directory that no $ref of theirs names; H14 names nine scenarios,
each on exactly one file, and reads every file of the directory for a foreign one.
"""

import json
from pathlib import Path
from typing import Any

import jsonschema

from tests.contracts import test_agents as reader
from tests.contracts.test_agents import (
    _at,
    _code_values,
    _inline,
    _locate,
    _merged,
    _nodes,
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
    "agents_listAgents": {"200", "401"},
    "agents_createAgent": {"201", "401", "403", "409", "422"},
    "agents_getAgent": {"200", "401", "404"},
    "agents_getAgentConfig": {"200", "401", "404"},
    "agents_getAgentDraft": {"200", "401", "404"},
    "agents_updateAgentDraft": {"200", "401", "403", "404", "412", "422"},
    "agents_discardAgentDraft": {"204", "401", "403", "404", "412"},
    "agents_measureAgentDraft": {"200", "401", "403", "404", "409"},
    "agents_listAgentVersions": {"200", "401", "404"},
    "agents_setAgentLive": {"200", "401", "403", "404", "412", "422"},
    "agents_publishAgent": {"200", "401", "403", "404", "409", "422"},
    "agents_dryRunAgent": {"200", "401", "403", "404", "409"},
}
# The response sets of the five operations of T057, the D8 table, read by operationId.
FIVE_STATUSES: dict[str, set[str]] = {
    "agents_listHarnesses": {"200", "401"},
    "agents_installHarness": {"200", "401", "403", "404", "409", "422"},
    "agents_startBuilderSession": {"200", "401", "403", "404", "409", "422"},
    "agents_postBuilderMessage": {"200", "401", "403", "404", "409", "422"},
    "agents_getBuilderSession": {"200", "401", "404"},
}
# The codes core.yaml's ProblemCode registers at HEAD (M5): T057's refusals register none.
REGISTERED_AT_HEAD = 24
# ... and the ones the CRs register since: engine_unavailable, the 503 of the engine operations
# (CR-P3-06), and internal_error, the 500 an unreadable artifact body answers (CR-P3-15, the
# data plane; no agents operation admits it).
REGISTERED = REGISTERED_AT_HEAD + 2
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
# The six members of core's Problem, and no field beyond them.
PROBLEM_MEMBERS = frozenset({"type", "title", "status", "detail", "instance", "code"})
# The five scenarios the task's line names (D7), each on exactly one file's root.
SCENARIO_FILES: dict[str, str] = {
    "agents_getAgentConfig.ok.yaml": "AS-FAC-09",
    "agents_updateAgentDraft.model-family-422.yaml": "AS-FAC-10",
    "agents_getAgentConfig.project-override-200.yaml": "AS-FAC-11",
    "agents_getAgentConfig.access-rules-200.yaml": "AS-FAC-12",
    "agents_dryRunAgent.ok.yaml": "AS-FAC-16",
    "agents_listHarnesses.ok.yaml": "AS-FAC-13",
    "agents_installHarness.ok.yaml": "AS-FAC-14",
    "agents_startBuilderSession.ok.yaml": "AS-FAC-06",
    "agents_startBuilderSession.agent-mode-200.yaml": "AS-FAC-15",
}
# AS-FAC-09's five sources, each by the spellings a field's source may take (lowercase, with
# `_` and `-` read as spaces): company or instance, project, role file, agent, edited.
SOURCES: tuple[frozenset[str], ...] = (
    frozenset({"company", "instance"}),
    frozenset({"project"}),
    frozenset({"role file"}),
    frozenset({"agent"}),
    frozenset({"edited"}),
)
# The examples the rows read by name (D7): the measure's and the publish's (H15), the config's,
# the access-rules view's and the dry-run's (H12, H16).
MEASURE_OK = "agents_measureAgentDraft.ok.yaml"
PUBLISH_OK = "agents_publishAgent.ok.yaml"
CONFIG_OK = "agents_getAgentConfig.ok.yaml"
RULES_OK = "agents_getAgentConfig.access-rules-200.yaml"
DRY_RUN_OK = "agents_dryRunAgent.ok.yaml"


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (`Measurement.yaml` holds `Measurement:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _document(name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the agents directory, unwrapped, and its file; None, with the failure
    naming the file, when the tree does not hold it."""
    path = _at(reader.ROOT, reader.SCHEMAS / f"{name}.yaml")
    if not path.is_file():
        failures.append(f"components/schemas/agents/{name}.yaml is absent")
        return None
    return _unwrap(load(path), path), path.resolve()


def _operations_or_fail(failures: list[str]) -> list[tuple[str, str, dict[str, Any]]]:
    """The operations of the nine items. A count other than the twelve is a failure in the row's
    list, not an exception: the row then names every document it lacks, as well as the premise."""
    found = reader.operations()
    if len(found) != reader.OPERATIONS:
        failures.append(
            f"premise: the nine {reader.DOMAIN} path items hold {len(found)} operations, "
            f"expected {reader.OPERATIONS}"
        )
    return found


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


def _property_names(node: Any) -> set[str]:
    """The names of every `properties` member under `node`, inlined: a name held by any branch."""
    names: set[str] = set()
    for mapping in _walk_dicts(node):
        props = mapping.get("properties")
        if isinstance(props, dict):
            names |= {str(name) for name in props}
    return names


def _has_properties(node: Any, wanted: set[str]) -> bool:
    """Whether one `properties` member under `node` holds every name in `wanted`."""
    for mapping in _walk_dicts(node):
        props = mapping.get("properties")
        if isinstance(props, dict) and wanted <= {str(name) for name in props}:
            return True
    return False


def _value(name: str) -> Any:
    """The `value` of the example file `name`, or None when the tree does not hold the file."""
    path = _at(reader.ROOT, reader.EXAMPLES / name)
    return load(path).get("value") if path.is_file() else None


def _normal(text: Any) -> str:
    """A source's or a rule's word as read: lowercase, `_` and `-` read as spaces."""
    return str(text).strip().lower().replace("_", " ").replace("-", " ")


def _sources(value: Any) -> tuple[list[str], list[str], list[str]]:
    """(sources shown, edited fields without a reset, fields that show no source word) of a config
    view: each mapping that holds a `source` member is a field; a field whose source is `edited`
    must offer a `reset` member that is not empty."""
    shown: list[str] = []
    unreset: list[str] = []
    unnamed: list[str] = []
    for mapping in _walk_dicts(value):
        if "source" not in mapping:
            continue
        word = _normal(mapping["source"])
        shown.append(word)
        if not any(word in group for group in SOURCES):
            unnamed.append(word)
        if word == "edited" and mapping.get("reset") in (None, False, "", [], {}):
            unreset.append(word)
    return shown, unreset, unnamed


def _pairs(node: Any, prefix: str = "") -> list[tuple[str, str]]:
    """The leaves under `node` as (key path, text), the key path joined by dots."""
    if isinstance(node, dict):
        found: list[tuple[str, str]] = []
        for key, value in node.items():
            found.extend(_pairs(value, f"{prefix}.{key}" if prefix else str(key)))
        return found
    if isinstance(node, list):
        found = []
        for index, value in enumerate(node):
            found.extend(_pairs(value, f"{prefix}.{index}" if prefix else str(index)))
        return found
    return [(prefix.lower(), _normal(node))]


def _denied_on_opencode(mapping: dict[str, Any]) -> bool:
    """Whether a rule's mapping renders its rule as deny on OpenCode: a key path that names
    OpenCode holds deny, or the harness named as a value and the rule's deny beside it."""
    pairs = _pairs(mapping)
    keyed = [text for path, text in pairs if "opencode" in path]
    if keyed:
        return all(text == "deny" for text in keyed)
    named = any(text == "opencode" for _, text in pairs)
    return (
        named
        and any(text == "deny" for _, text in pairs)
        and not any(text == "allow" for _, text in pairs)
    )


def _rules_failures(value: Any) -> list[str]:
    """The failures of an access-rules view: its `rules` member holds the escalate rule, rendered
    as deny on OpenCode (AS-FAC-12's own Then)."""
    failures: list[str] = []
    rules = value.get("rules") if isinstance(value, dict) else None
    if rules is None:
        return ["the access-rules example holds no rules member"]
    escalate = [
        mapping
        for mapping in _walk_dicts(rules)
        if any("escalate" in _pair_text(key, item) for key, item in mapping.items())
    ]
    if not escalate:
        failures.append("the access-rules example's rules name no escalate rule")
    for mapping in escalate:
        if not _denied_on_opencode(mapping):
            failures.append("the access-rules example's escalate rule is not deny on OpenCode")
    return failures


def _pair_text(key: Any, item: Any) -> str:
    """A mapping's key and value as one lowercase text, for the escalate rule's reading."""
    return f"{_normal(key)} {_normal(item)}"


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


# H11 — D6: the seven problem schemas of agents/: each allOf of core's Problem and an object;
# status a const; code a const or an ENUM, x-open-enum true on each enum; the enum of
# Problem403PersonOnly EQUALS its four codes; every code of every schema is in core's ProblemCode;
# every problem response of the twelve $refs one of the seven; no response documents a 429.
# Premise: the twelve operations.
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
    twelve = _operations_or_fail(failures)
    for method, where, op in twelve:
        if "429" in _responses(op):
            failures.append(f"{method} {where} documents a 429")
        for code_status, _ in _responses(op).items():
            if not code_status.startswith("4") or code_status == "429":
                continue
            schema = _schema(response(op, code_status, reader.ROOT))
            ref = schema.get("$ref") if isinstance(schema, dict) else None
            if not isinstance(ref, str) or Path(ref.partition("#")[0]).stem not in PROBLEMS:
                failures.append(f"{method} {where} {code_status} does not $ref one of the seven")
    assert failures == []


# H12 — D8: AgentConfig holds the five sources AS-FAC-09 names (its schema's enums cover them),
# the rules and what_will_run members; AgentDraft requires base_version, changes and etag;
# AgentPublishRequest holds measurement_id and unmeasured; Measurement's id is a run id, no prefix
# of this task's; AgentDryRunResult holds per run a verdict and a detail, and the dry-run example
# writes nothing; the config view's example shows every field's source, edited fields offer reset;
# the access-rules example renders escalate as deny on OpenCode; the publish's example holds exactly
# one of the two members; NO property is class B save the `text` of BuilderMessage and of
# BuilderMessageRequest (the one class-B property D6 orders, H27 pinning it); every free-text
# string declares class D.
# Premise: none - each row walks the documents the tree holds, and names what is absent.
def test_h12_the_entities_carry_their_fields_and_the_classes_are_d_or_none() -> None:
    failures: list[str] = []
    config = _document("AgentConfig", failures)
    if config is not None:
        body, path = config
        names = _property_names(_inline(body, path))
        for name in ("rules", "what_will_run"):
            if name not in names:
                failures.append(f"AgentConfig holds no {name} member")
        enums = {
            _normal(item)
            for mapping in _walk_dicts(_inline(body, path))
            if isinstance(mapping.get("enum"), list)
            for item in mapping["enum"]
        }
        for group in SOURCES:
            if not group & enums:
                failures.append(f"AgentConfig's enums name none of {sorted(group)}")
    draft = _document("AgentDraft", failures)
    if draft is not None:
        body, path = draft
        required = set(_merged(body, path).get("required", []))
        for name in ("base_version", "changes", "etag"):
            if name not in required:
                failures.append(f"AgentDraft does not require {name}")
    publish = _document("AgentPublishRequest", failures)
    if publish is not None:
        body, path = publish
        names = _property_names(_inline(body, path))
        for name in ("measurement_id", "unmeasured"):
            if name not in names:
                failures.append(f"AgentPublishRequest holds no {name} member")
    measurement = _document("Measurement", failures)
    if measurement is not None:
        body, path = measurement
        ident = _prop(_merged(body, path).get("properties", {}), "id")
        if "id" not in _merged(body, path).get("properties", {}):
            failures.append("Measurement holds no id member")
        if "def_" in str(ident.get("pattern", "")):
            failures.append("Measurement's id pattern is this task's prefix def_, not a run id")
    dry = _document("AgentDryRunResult", failures)
    if dry is not None:
        body, path = dry
        if not _has_properties(_inline(body, path), {"verdict", "detail"}):
            failures.append("AgentDryRunResult holds no verdict and detail for a run")
    value = _value(CONFIG_OK)
    if value is None:
        failures.append(f"{CONFIG_OK} is absent: the config view's sources are read nowhere")
    else:
        shown, unreset, unnamed = _sources(value)
        if not shown:
            failures.append(f"{CONFIG_OK} shows no field's source: the sources are read nowhere")
        for word in unnamed:
            failures.append(f"{CONFIG_OK} shows the source {word!r}, not one of AS-FAC-09's five")
        if unreset:
            failures.append(f"{CONFIG_OK} holds an edited field without its reset")
    rules = _value(RULES_OK)
    if rules is None:
        failures.append(f"{RULES_OK} is absent: the rules are read nowhere")
    else:
        failures.extend(_rules_failures(rules))
    dry_value = _value(DRY_RUN_OK)
    if dry_value is None:
        failures.append(f"{DRY_RUN_OK} is absent: the dry-run's writes are read nowhere")
    elif any(mapping.get("written") is True for mapping in _walk_dicts(dry_value)):
        failures.append(f"{DRY_RUN_OK} shows a run written: a written member is true")
    publish_ok = _value(PUBLISH_OK)
    if publish_ok is None:
        failures.append(f"{PUBLISH_OK} is absent: the publish's members are read nowhere")
    elif not isinstance(publish_ok, dict):
        failures.append(f"{PUBLISH_OK} holds no mapping as its value")
    else:
        measured_here = publish_ok.get("measurement_id") is not None
        unmeasured_here = publish_ok.get("unmeasured") is True
        if measured_here == unmeasured_here:
            held = "both" if measured_here else "neither"
            failures.append(f"{PUBLISH_OK} holds {held} of measurement_id and unmeasured: true")
    directory = _at(reader.ROOT, reader.SCHEMAS)
    files = sorted(directory.rglob("*.yaml")) if directory.is_dir() else []
    if not files:
        failures.append(f"{reader._rel(directory)} holds no schema file")
    documents = [(path, load(path)) for path in files]
    builder_text: set[int] = set()
    for path, body in documents:
        if path.name in ("BuilderMessage.yaml", "BuilderMessageRequest.yaml"):
            builder_text |= _text_ids(_walk_dicts(body))
    for file, _, node in _nodes(documents):
        if id(node) in builder_text:
            continue
        if node.get(reader.MARKER) == "B":
            failures.append(f"{file.name} holds a property of class B")
        if free_text(node) and node.get(reader.MARKER) != "D":
            failures.append(
                f"{file.name}: a free-text string declares {reader.MARKER} "
                f"{node.get(reader.MARKER)!r}, not D"
            )
    assert failures == []


# H13 — D7, F-T56-2, D9 (AMENDED - the orphan-file duty): every response with content of the
# seventeen holds a non-empty examples map of $refs into the agents examples directory; each 2xx's
# map names a case ok; each example a $ref names holds a code of its own response, and each problem
# response names one example per code of its schema; each file of the directory is named by a $ref
# of one of the seventeen (no orphan), and its <operationId> names an operation of the seventeen
# that $refs it. Premise: the seventeen operations.
def test_h13_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    directory = _at(reader.ROOT, reader.EXAMPLES)
    if not directory.is_dir():
        failures.append(f"{reader._rel(directory)} is absent: no example file exists")
    referenced: dict[str, set[str]] = {}
    walked = 0
    for _, _, op in reader._premise(failures, reader.ALL_ITEMS, reader.SEVENTEEN):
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
                walked += 1
                if not target.is_file() or target.parent != directory.resolve():
                    failures.append(f"{label} case {case} names no agents example: {ref}")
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
    if walked == 0:
        failures.insert(0, "the example references walked are empty")
    for name in sorted(referenced):
        oid = name.split(".", 1)[0]
        if oid not in reader.OPERATION_IDS:
            failures.append(f"{name} names no operation of the seventeen")
        elif oid not in referenced[name]:
            failures.append(f"{name} is named by no operation {oid} $refs")
    for path in reader._example_files(reader.ROOT):
        if path.name not in referenced:
            failures.append(f"{path.name} is named by no $ref of the seventeen: an orphan file")
    assert failures == []


# H14 — D7, F-T56-2, D9 (AMENDED - widened to the nine): each of the nine scenarios stands on
# exactly one file's root x-kroker-scenario, on the file D7 names: T056's five (AS-FAC-09 to 12 and
# 16) and T057's four (AS-FAC-06, 13, 14 and 15, the last on a second file of the start). No file
# of the agents directory carries another id; the foreign check reads every file of the directory.
# Premise: none - the files the tree holds.
def test_h14_each_of_the_five_scenarios_stands_on_its_one_file() -> None:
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
    carriers: dict[str, list[str]] = {scenario: [] for scenario in SCENARIO_FILES.values()}
    for path in sorted(directory.glob("*.yaml")) if directory.is_dir() else []:
        carried = load(path).get("x-kroker-scenario")
        if carried is None:
            continue
        if path.name in SCENARIO_FILES and SCENARIO_FILES[path.name] == carried:
            carriers[str(carried)].append(path.name)
        else:
            failures.append(f"{path.name} carries x-kroker-scenario {carried}, none of its nine")
    for scenario, names in carriers.items():
        if len(names) != 1:
            failures.append(f"{scenario} stands on {len(names)} files, not exactly one")
    assert failures == []


# H15 — D8, CR-12, FR-DEC-014: the measure's ok example's id is a run id, read as the publish's
# measurement_id in its ok example, the SAME string; the publish's body holds exactly one of
# measurement_id and unmeasured: true; the publish's request refuses a body holding neither (422)
# and accepts each member alone. Premise: none - the files the tree holds.
def test_h15_the_measurement_id_is_one_string_read_two_ways() -> None:
    failures: list[str] = []
    measured = _value(MEASURE_OK)
    published = _value(PUBLISH_OK)
    if not isinstance(measured, dict) or measured.get("id") is None:
        failures.append(f"{MEASURE_OK} holds no id: the measurement id is read nowhere")
    elif str(measured["id"]).startswith("def_"):
        failures.append(f"{MEASURE_OK} holds the id {measured['id']!r}, a prefix of this task's")
    if not isinstance(published, dict) or published.get("measurement_id") is None:
        failures.append(f"{PUBLISH_OK} holds no measurement_id")
    elif isinstance(measured, dict) and published.get("measurement_id") != measured.get("id"):
        failures.append(
            f"{PUBLISH_OK} holds measurement_id {published.get('measurement_id')!r}, the measure's "
            f"id is {measured.get('id')!r}"
        )
    publish = _document("AgentPublishRequest", failures)
    if publish is not None:
        body, path = publish
        validator = jsonschema.Draft202012Validator(_inline(body, path))
        if not any(True for _ in validator.iter_errors({})):
            failures.append("AgentPublishRequest accepts neither measurement_id nor unmeasured")
        if any(True for _ in validator.iter_errors({"measurement_id": "m"})):
            failures.append("AgentPublishRequest refuses measurement_id alone")
        if any(True for _ in validator.iter_errors({"unmeasured": True})):
            failures.append("AgentPublishRequest refuses unmeasured alone")
        both = {"measurement_id": "m", "unmeasured": True}
        if not any(True for _ in validator.iter_errors(both)):
            failures.append("AgentPublishRequest accepts both measurement_id and unmeasured")
    assert failures == []


# H16 — F-T56-2, AS-FAC-09 and AS-FAC-12 read whole: the config view's ok example shows every
# field's source and offers reset on each edited field; the access-rules example - a SECOND file of
# the same operation, one id a file - renders the rules with escalate denied on OpenCode and its
# "What will run" list names "OpenCode cannot ask". Premise: none - the files the tree holds.
def test_h16_the_as_fac_12_resolution_reads_whole() -> None:
    failures: list[str] = []
    config = _value(CONFIG_OK)
    if config is None:
        failures.append(f"{CONFIG_OK} is absent: the config view's sources are read nowhere")
    else:
        shown, unreset, unnamed = _sources(config)
        if not shown:
            failures.append(f"{CONFIG_OK} shows no field's source")
        if not any(word == "edited" for word in shown):
            failures.append(f"{CONFIG_OK} shows no edited field to offer its reset")
        for word in unnamed:
            failures.append(f"{CONFIG_OK} shows the source {word!r}, not one of AS-FAC-09's five")
        if unreset:
            failures.append(f"{CONFIG_OK} holds an edited field without its reset")
    rules = _value(RULES_OK)
    if rules is None:
        failures.append(f"{RULES_OK} is absent: the access rules are read nowhere")
    else:
        failures.extend(_rules_failures(rules))
        what = rules.get("what_will_run") if isinstance(rules, dict) else None
        if "opencode cannot ask" not in _normal(json.dumps(what)):
            failures.append(f"{RULES_OK} does not name OpenCode cannot ask in what_will_run")
    assert failures == []


def _refs_agent_draft(body: Any, path: Path) -> bool:
    """Whether the schema's `draft` property is a $ref to AgentDraft.yaml, never a retyped shape."""
    for node in _walk_dicts(body):
        props = node.get("properties")
        draft = props.get("draft") if isinstance(props, dict) else None
        if isinstance(draft, dict) and isinstance(draft.get("$ref"), str):
            target = path.parent / draft["$ref"].partition("#")[0]
            return target.resolve().name == "AgentDraft.yaml"
    return False


def _enum_of(body: Any, path: Path, name: str) -> set[str] | None:
    """The enum of the property `name` of a schema, inlined; None when no property holds one."""
    for node in _walk_dicts(_inline(body, path)):
        props = node.get("properties")
        if isinstance(props, dict) and isinstance(props.get(name), dict):
            enum = props[name].get("enum")
            if isinstance(enum, list):
                return {_normal(item) for item in enum}
    return None


def _text_ids(nodes: list[dict[str, Any]]) -> set[int]:
    """The ids of the `text` property schemas among `nodes`, the mappings of one schema."""
    found: set[int] = set()
    for node in nodes:
        props = node.get("properties")
        if isinstance(props, dict) and isinstance(props.get("text"), dict):
            found.add(id(props["text"]))
    return found


# H25 — D8: the response sets of the five EQUAL D8's table, read by operationId: list harnesses
# {200, 401}; install {200, 401, 403, 404, 409, 422}; session start and post message {200, 401, 403,
# 404, 409, 422}; session get {200, 401, 404}; NO 412 on any and no 429 on any. Premise: the five.
def test_h25_the_response_sets_of_the_five_are_the_d8_table() -> None:
    failures: list[str] = []
    seen: set[str] = set()
    for method, path, op in reader._premise(failures, reader.FIVE_ITEMS, len(reader.FIVE_IDS)):
        oid = str(op.get("operationId"))
        seen.add(oid)
        declared = set(_responses(op))
        wanted = FIVE_STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the five")
        elif declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
    for oid in sorted(set(FIVE_STATUSES) - seen):
        failures.append(f"{oid} is absent: no operation at its path declares it")
    assert failures == []


# H26 — D6: the domain's SEVEN problem schemas STAND (T056's; no new one minted); every code the
# five admit is REGISTERED in core.yaml's ProblemCode, which holds the twenty-four codes of HEAD,
# engine_unavailable (CR-P3-06) and internal_error (CR-P3-15); every problem response of the five
# $refs one of the seven; no operation of the five documents a 412 or a 429. Premise: the five
# operations.
def test_h26_the_five_refusals_are_the_seven_registered_problem_schemas() -> None:
    failures: list[str] = []
    for name in PROBLEMS:
        _document(name, failures)
    registry = _registry()
    if len(registry) != REGISTERED:
        failures.append(
            f"core.yaml's ProblemCode holds {len(registry)} codes, expected {REGISTERED}"
        )
    found = reader._premise(failures, reader.FIVE_ITEMS, len(reader.FIVE_IDS))
    for method, path, op in found:
        label = f"{method} {path}"
        for status in _responses(op):
            if status in ("412", "429"):
                failures.append(f"{label} documents a {status}")
                continue
            if not status.startswith("4"):
                continue
            schema = _schema(response(op, status, reader.ROOT))
            ref = schema.get("$ref") if isinstance(schema, dict) else None
            if not isinstance(ref, str) or Path(ref.partition("#")[0]).stem not in PROBLEMS:
                failures.append(f"{label} {status} does not $ref one of the seven")
            for code in sorted(_code_values(_inline(schema, reader.PATHS)) - registry):
                failures.append(f"{label} {status} admits {code}, which ProblemCode does not hold")
    assert failures == []


# H27 — D8, D6, F-T50-1: the entities of the five stand under agents/ with their fields -
# BuilderSession holds the id, the mode (the three modes: step, agent, automation), the agent_id and
# the draft; Harness holds the four controls FR-HRN-001 names (limits access, asks a person, session
# visible, counts cost) with its detail and status; BuilderMessage holds the kind and the principal.
# The text of BuilderMessageRequest and of BuilderMessage is class B, the one class-B field; every
# other free-text string declares class D. Premise: none - the files the tree holds.
def test_h27_the_entities_carry_their_fields_and_the_classes_are_d_and_one_b() -> None:
    failures: list[str] = []
    session = _document("BuilderSession", failures)
    if session is not None:
        body, path = session
        names = _property_names(_inline(body, path))
        for name in ("id", "mode", "agent_id", "draft"):
            if name not in names:
                failures.append(f"BuilderSession holds no {name} member")
        if _enum_of(body, path, "mode") != {"step", "agent", "automation"}:
            failures.append("BuilderSession's mode is not the three modes: step, agent, automation")
    harness = _document("Harness", failures)
    if harness is not None:
        body, path = harness
        names = {_normal(name) for name in _property_names(_inline(body, path))}
        for stem in ("limit", "person", "session", "cost", "detail", "status"):
            if not any(stem in name for name in names):
                failures.append(f"Harness holds no member for {stem}")
    for name, wanted in (
        ("BuilderMessage", ("kind", "principal", "text")),
        ("BuilderMessageRequest", ("text",)),
    ):
        loaded = _document(name, failures)
        if loaded is not None:
            body, path = loaded
            names = _property_names(_inline(body, path))
            for member in wanted:
                if member not in names:
                    failures.append(f"{name} holds no {member} member")
    for name in (
        "Harness",
        "HarnessList",
        "BuilderSession",
        "BuilderSessionStartRequest",
        "BuilderMessageRequest",
        "BuilderMessage",
    ):
        loaded = _document(name, failures)
        if loaded is None:
            continue
        body, path = loaded
        nodes = _walk_dicts(_inline(body, path))
        texts = _text_ids(nodes)
        for node in nodes:
            marked = node.get(reader.MARKER)
            if id(node) in texts:
                wanted_class = "B" if name.startswith("BuilderMessage") else "D"
                if marked != wanted_class:
                    failures.append(f"{name}'s text is class {marked!r}, not {wanted_class}")
            elif marked == "B":
                failures.append(f"{name} holds a class-B string that is not the message's text")
            elif free_text(node) and marked != "D":
                failures.append(f"{name} holds a free-text string declared {marked!r}, not D")
    assert failures == []


# H28 — D8, CR-18 (the convergence): the session's draft IS the AgentDraft T056 holds, by its $ref
# and never a retyped shape; the start's ok example holds the mode and the agent; the post's ok
# example holds the person's message alone - kind person, and no model's answer and no draft
# written in it; a mode not of the three is refused with a 422, the start documenting its 422.
# Premise: none - the files the tree holds.
def test_h28_the_convergence_holds_the_agent_draft_and_the_persons_message_alone() -> None:
    failures: list[str] = []
    session = _document("BuilderSession", failures)
    if session is not None and not _refs_agent_draft(*session):
        failures.append("BuilderSession's draft is not a $ref to AgentDraft.yaml")
    start = _document("BuilderSessionStartRequest", failures)
    if start is not None and _enum_of(start[0], start[1], "mode") != {
        "step",
        "agent",
        "automation",
    }:
        failures.append("BuilderSessionStartRequest's mode is not the three modes")
    started = _value("agents_startBuilderSession.ok.yaml")
    if not isinstance(started, dict) or "mode" not in started or "agent_id" not in started:
        failures.append("agents_startBuilderSession.ok.yaml holds no mode and agent_id")
    posted = _value("agents_postBuilderMessage.ok.yaml")
    if not isinstance(posted, dict):
        failures.append("agents_postBuilderMessage.ok.yaml is absent or holds no mapping")
    else:
        if posted.get("kind") != "person":
            failures.append(f"agents_postBuilderMessage.ok.yaml's kind is {posted.get('kind')!r}")
        for key in posted:
            if any(word in _normal(key) for word in ("draft", "answer", "reply", "model")):
                failures.append(f"agents_postBuilderMessage.ok.yaml holds {key}: no model's word")
    found = reader._premise(failures, reader.FIVE_ITEMS, len(reader.FIVE_IDS))
    start_op = next(
        (op for _, _, op in found if op.get("operationId") == "agents_startBuilderSession"), None
    )
    if start_op is None or response(start_op, "422", reader.ROOT) is None:
        failures.append(
            "agents_startBuilderSession documents no 422: a bad mode is refused nowhere"
        )
    assert failures == []
