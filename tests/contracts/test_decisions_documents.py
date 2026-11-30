"""The control plane's decisions documents, the happy rows: the card, the list, the request, the
result and the cross-cutting rows (T048).

It holds H10 to H16 of the contract `.workspace/tmp/2026-11-30-p7-T048-contract.md` (Part D, on D6
to D10): the card of the get (D9), the list (D8), the request and the result of the answer (D10),
the examples of the three operations (D7), the scenarios they name and the kinds their cards show,
and the content classes, the enums and the shared schemas the domain references. It takes the
reader from `test_decisions.py`: its constants as attributes (`reader.PATHS`), and its functions by
name. The refusals are qa-chaos's, in `test_decisions_chaos.py`.
"""

import re
from pathlib import Path
from typing import Any

import jsonschema

from tests.contracts import test_decisions as reader
from tests.contracts.test_decisions import (
    _at,
    _code_values,
    _find,
    _follow,
    _inline,
    _locate,
    _nullable,
    _prop,
    _props,
    _reached,
    _refers,
    _rel,
    _responses,
    _schema_at,
    free_text,
    load,
    named_schema,
    oracle_roles,
    request_schema,
    response,
)

STATUS_TOKEN = re.compile(r"(?:^|[-.])([1-5]\d\d|[1-5]xx|default)(?=$|[-.])")
CONTENT = "x-kroker-content-class"
BOUND = 4000
REFERENCED = (
    "/Principal",
    "/Channel",
    "/ProjectRef",
    "/PageInfo/properties/next_cursor",
    "/DecisionRef/properties/id",
    "/DecisionRef/properties/version",
    "/DecisionKind",
)
TAB_VALUES = {"for_me", "my_projects"}
STATES = {"open", "closed", "superseded"}
ZONES = {"agent", "system"}
TASK_SCENARIOS = 15


def _names(value: Any) -> set[str]:
    """The text values of a list, as a set; the empty set for anything that is no list."""
    return {str(item) for item in value} if isinstance(value, list) else set()


def _raw(schema: dict[str, Any]) -> dict[str, Any]:
    """The `properties` a schema holds, as it is written, its `$ref`s unfollowed."""
    props = schema.get("properties")
    return props if isinstance(props, dict) else {}


def _classed(node: dict[str, Any], marker: str) -> bool:
    """Whether a node is free text declaring the content class `marker`."""
    return free_text(node) and node.get(CONTENT) == marker


def _is_ref(node: Any) -> bool:
    """Whether a node is a `$ref` mapping."""
    return isinstance(node, dict) and "$ref" in node


def _split_name(path: Path) -> tuple[str, str]:
    """The operationId and the case an example file names: `<operationId>.<case>.yaml`."""
    operation, _, case = path.name.removesuffix(".yaml").partition(".")
    return operation, case


def _case_status(case: str, operation: dict[str, Any]) -> str | None:
    """The response a case names: its trailing status-like token, or, for a case with none, the
    operation's single 2xx response; None when the case names no response of the operation."""
    tokens = STATUS_TOKEN.findall(case)
    if tokens:
        return tokens[-1]
    twos = [status for status in _responses(operation) if status.startswith("2")]
    return twos[0] if len(twos) == 1 else None


# H10 — D9: the card, the get's 200. id, version and kind are $ref'd to core's DecisionRef id and
# version and DecisionKind; label is free text of class D; title and lead are free text of class B
# bounded at 4000; facts is an array of {zone, text}, zone the enum of agent and system, text class
# B; answers is an array of {id, label, requires_text}, requires_text a boolean; run_id a string;
# project is $ref'd to ProjectRef; routed_role is an open enum equal to the oracle's roles;
# waiting_on and also_sent_to are arrays of $ref to Principal; state is the closed enum of three;
# opened_at a date-time; answered nullable.
def test_h10_the_card_carries_its_ids_refs_fields_and_classes() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    get = _find(found, "GET", reader.GET_PATH)
    assert get is not None, f"premise: the path file holds no GET {reader.GET_PATH}"
    located = _schema_at(get, "200", reader.ROOT, reader.DOMAIN)
    assert located is not None, "premise: GET the card documents no 200 body schema"
    card, file = located
    raw = _raw(card)
    core = _at(reader.ROOT, reader.CORE).resolve()
    failures: list[str] = []
    if not _refers(_prop(raw, "id"), file, core, "/DecisionRef/properties/id"):
        failures.append("the card's id is not a $ref to core.yaml#/DecisionRef/properties/id")
    if not _refers(_prop(raw, "version"), file, core, "/DecisionRef/properties/version"):
        failures.append("the card's version is not a $ref to core's DecisionRef/properties/version")
    if not _refers(_prop(raw, "kind"), file, core, "/DecisionKind"):
        failures.append("the card's kind is not a $ref to core.yaml#/DecisionKind")
    if not _classed(_prop(raw, "label"), "D"):
        failures.append("the card's label is not free text of class D")
    for name in ("title", "lead"):
        node = _prop(raw, name)
        if not _classed(node, "B") or node.get("maxLength") != BOUND:
            failures.append(f"the card's {name} is not free text of class B, bounded at {BOUND}")
    facts = _prop(raw, "facts")
    if facts.get("type") != "array":
        failures.append("the card's facts is not an array")
    fact = _props(facts.get("items"), file)
    if _names(_prop(fact, "zone").get("enum")) != ZONES:
        failures.append("the card's fact zone is not the enum of agent and system")
    if not _classed(_prop(fact, "text"), "B"):
        failures.append("the card's fact text is not free text of class B")
    answers = _prop(raw, "answers")
    if answers.get("type") != "array":
        failures.append("the card's answers is not an array")
    answer = _props(answers.get("items"), file)
    for name in ("id", "label", "requires_text"):
        if name not in answer:
            failures.append(f"the card's answer holds no {name}")
    if _prop(answer, "requires_text").get("type") != "boolean":
        failures.append("the card's answer requires_text is not a boolean")
    if _prop(raw, "run_id").get("type") != "string":
        failures.append("the card's run_id is not a string")
    if not _refers(_prop(raw, "project"), file, core, "/ProjectRef"):
        failures.append("the card's project is not a $ref to core.yaml#/ProjectRef")
    role = _prop(raw, "routed_role")
    if _names(role.get("enum")) != oracle_roles(reader.ROOT) or role.get("x-open-enum") is not True:
        failures.append("the card's routed_role is not an open enum of the oracle's roles")
    for name in ("waiting_on", "also_sent_to"):
        node = _prop(raw, name)
        if node.get("type") != "array" or not _refers(node.get("items"), file, core, "/Principal"):
            failures.append(f"the card's {name} is not an array of $ref to Principal")
    state = _prop(raw, "state")
    if _names(state.get("enum")) != STATES or state.get("x-open-enum") is not False:
        failures.append("the card's state is not the closed enum of open, closed, superseded")
    if _prop(raw, "opened_at").get("format") != "date-time":
        failures.append("the card's opened_at is not a date-time")
    if not _nullable(_prop(raw, "answered")):
        failures.append("the card's answered is not nullable")
    assert failures == []


# H11 — D8: the list. The parameters tab (in the query, required, the enum of for_me and
# my_projects, closed), project, cursor and limit; a 200 whose body is {items, next_cursor}, items
# an array of $ref to Decision, next_cursor a $ref to core's PageInfo cursor; a 401, a 404 and a
# 422; no 403.
def test_h11_the_list_takes_its_parameters_and_pages_by_the_envelope() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    base = reader._base(reader.ROOT, reader.DOMAIN)
    listing = _find(found, "GET", reader.LIST_PATH)
    assert listing is not None, f"premise: the path file holds no GET {reader.LIST_PATH}"
    failures: list[str] = []
    params: dict[str, dict[str, Any]] = {}
    for raw_param in listing.get("parameters", []):
        param = reader.deref(raw_param, base)
        if isinstance(param, dict) and isinstance(param.get("name"), str):
            params[param["name"]] = param
    for name in ("tab", "project", "cursor", "limit"):
        if name not in params:
            failures.append(f"the list holds no {name} parameter")
        elif params[name].get("in") != "query":
            failures.append(f"the list's {name} is not a query parameter")
    tab = params.get("tab", {})
    if tab.get("required") is not True:
        failures.append("the list's tab is not required")
    tab_schema = reader.deref(tab.get("schema"), base)
    tab_schema = tab_schema if isinstance(tab_schema, dict) else {}
    if _names(tab_schema.get("enum")) != TAB_VALUES or tab_schema.get("x-open-enum") is not False:
        failures.append("the list's tab is not the closed enum of for_me and my_projects")
    located = _schema_at(listing, "200", reader.ROOT, reader.DOMAIN)
    if located is None:
        failures.append("GET the list documents no 200 body schema")
    else:
        envelope, file = located
        raw = _raw(envelope)
        core = _at(reader.ROOT, reader.CORE).resolve()
        decision = named_schema(reader.ROOT, name="Decision").resolve()
        items = _prop(raw, "items")
        if items.get("type") != "array":
            failures.append("the list's items is not an array")
        if not _refers(items.get("items"), file, decision, "/Decision"):
            failures.append("the list's items are not a $ref to Decision")
        if not _refers(_prop(raw, "next_cursor"), file, core, "/PageInfo/properties/next_cursor"):
            failures.append("the list's next_cursor is not a $ref to core's PageInfo cursor")
    for status in ("401", "404", "422"):
        if response(listing, status, reader.ROOT, reader.DOMAIN) is None:
            failures.append(f"the list documents no {status}")
    if response(listing, "403", reader.ROOT, reader.DOMAIN) is not None:
        failures.append("the list documents a 403, and its permission is every role's allow")
    assert failures == []


# H12 — D10: the request of the answer. decision_version is a $ref to core's DecisionRef version,
# required; outcome is free text of class D, required; text is free text of class B bounded at
# 4000, not required; thaw_tests is a boolean, not required; no other property.
def test_h12_the_request_names_the_version_and_the_outcome_and_no_other() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    base = reader._base(reader.ROOT, reader.DOMAIN)
    answer = _find(found, "POST", reader.ANSWER_PATH)
    assert answer is not None, f"premise: the path file holds no POST {reader.ANSWER_PATH}"
    located = request_schema(answer, base)
    failures: list[str] = []
    if located is None:
        failures.append("the answer takes no JSON request body schema")
    else:
        body, file = located
        raw = _raw(body)
        core = _at(reader.ROOT, reader.CORE).resolve()
        if set(raw) != {"decision_version", "outcome", "text", "thaw_tests"}:
            failures.append(f"the request holds {sorted(raw)}, expected four properties")
        if _names(body.get("required")) != {"decision_version", "outcome"}:
            failures.append("the request's required names are not decision_version and outcome")
        if not _refers(
            _prop(raw, "decision_version"), file, core, "/DecisionRef/properties/version"
        ):
            failures.append("decision_version is not a $ref to core's DecisionRef version")
        if not _classed(_prop(raw, "outcome"), "D"):
            failures.append("outcome is not free text of class D")
        text = _prop(raw, "text")
        if not _classed(text, "B") or text.get("maxLength") != BOUND:
            failures.append(f"text is not free text of class B, bounded at {BOUND}")
        if _prop(raw, "thaw_tests").get("type") != "boolean":
            failures.append("thaw_tests is not a boolean")
    assert failures == []


# H13 — D10: the result of the answer. result is the closed enum of won and late; winner is a
# $ref to AnswerRecord and required; AnswerRecord holds principal and channel as $ref to core's
# Principal and Channel, outcome, text nullable, and at a date-time.
def test_h13_the_result_is_won_or_late_and_names_the_winning_record() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    answer = _find(found, "POST", reader.ANSWER_PATH)
    assert answer is not None, f"premise: the path file holds no POST {reader.ANSWER_PATH}"
    located = _schema_at(answer, "200", reader.ROOT, reader.DOMAIN)
    assert located is not None, "premise: POST the answer documents no 200 body schema"
    result, file = located
    raw = _raw(result)
    core = _at(reader.ROOT, reader.CORE).resolve()
    record_file = named_schema(reader.ROOT, name="AnswerRecord").resolve()
    failures: list[str] = []
    outcome = _prop(raw, "result")
    if _names(outcome.get("enum")) != {"won", "late"} or outcome.get("x-open-enum") is not False:
        failures.append("result is not the closed enum of won and late")
    if "winner" not in result.get("required", []):
        failures.append("winner is not required")
    winner = _prop(raw, "winner")
    if not _refers(winner, file, record_file, "/AnswerRecord"):
        failures.append("winner is not a $ref to AnswerRecord")
    else:
        record, record_base = _follow(winner, file)
        fields = _raw(record) if isinstance(record, dict) else {}
        if not _refers(_prop(fields, "principal"), record_base, core, "/Principal"):
            failures.append("AnswerRecord.principal is not a $ref to core's Principal")
        if not _refers(_prop(fields, "channel"), record_base, core, "/Channel"):
            failures.append("AnswerRecord.channel is not a $ref to core's Channel")
        if "outcome" not in fields:
            failures.append("AnswerRecord holds no outcome")
        if not _nullable(_prop(fields, "text")):
            failures.append("AnswerRecord.text is not nullable")
        if _prop(fields, "at").get("format") != "date-time":
            failures.append("AnswerRecord.at is not a date-time")
    assert failures == []


# H14 — D7: the examples. Every response with content holds a non-empty examples map of $refs into
# the examples directory, each dereferencing to a value; every file there names a real operation
# and a case naming one of its declared responses; every operation has a case named ok; every
# value validates against its response's dereferenced schema; every code in a value is of its
# response's enum (jsonschema Draft 2020-12, format not asserted).
def test_h14_the_examples_are_referenced_named_and_valid() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    ops: dict[str, dict[str, Any]] = {str(op.get("operationId")): op for _, _, op in found}
    directory = _at(reader.ROOT, reader.EXAMPLES).resolve()
    files = reader._example_files(reader.ROOT, reader.DOMAIN)
    failures: list[str] = []
    if not files:
        failures.append("the examples directory holds no file")
    for method, route, declared in found:
        label = f"{method} {route}"
        for status in _responses(declared):
            located = reader._response_at(declared, status, reader.ROOT, reader.DOMAIN)
            if located is None:
                continue
            node, file = located
            content = node.get("content") if isinstance(node, dict) else None
            if not isinstance(content, dict) or not content:
                continue
            for media_name, media in content.items():
                table = media.get("examples") if isinstance(media, dict) else None
                if not isinstance(table, dict) or not table:
                    failures.append(f"{label} {status} {media_name}: no non-empty examples map")
                    continue
                for case, entry in table.items():
                    if not (isinstance(entry, dict) and isinstance(entry.get("$ref"), str)):
                        failures.append(f"{label} {status} {case}: the example is not a $ref")
                        continue
                    target, target_file, _ = _locate(entry["$ref"], file)
                    if not target_file.is_relative_to(directory):
                        failures.append(f"{label} {status} {case}: its $ref names no example")
                    elif not (isinstance(target, dict) and "value" in target):
                        failures.append(f"{label} {status} {case}: the example holds no value")
    for path in files:
        rel = _rel(path)
        operation_id, case = _split_name(path)
        named = ops.get(operation_id)
        if named is None:
            failures.append(f"{rel} names no operation of the domain")
            continue
        expected = _case_status(case, named)
        if expected is None:
            failures.append(f"{rel}: its case {case!r} names no declared response")
            continue
        example = load(path)
        if "value" not in example:
            failures.append(f"{rel} holds no value")
            continue
        found_schema = _schema_at(named, expected, reader.ROOT, reader.DOMAIN)
        if found_schema is None:
            failures.append(f"{rel}: its response {expected} documents no body schema")
            continue
        schema, schema_file = found_schema
        inlined = _inline(schema, schema_file)
        value = example["value"]
        error = next(iter(jsonschema.Draft202012Validator(inlined).iter_errors(value)), None)
        if error is not None:
            failures.append(f"{rel}: its value fails the {expected} schema: {error.message}")
        if isinstance(value, dict) and "code" in value:
            if str(value["code"]) not in _code_values(inlined):
                failures.append(f"{rel}: its code {value['code']!r} is not of the {expected} enum")
    for operation_id in ops:
        if not (directory / f"{operation_id}.ok.yaml").is_file():
            failures.append(f"{operation_id} has no case named ok")
    assert failures == []


# H15 — D7, the orchestrator's ruling of 0921: the x-kroker-scenario values over the examples
# cover the fifteen the task line names, each at least once, and every value is an id the spec
# defines; the cards the get's examples show cover every kind of core's DecisionKind (CR-25).
def test_h15_the_scenarios_cover_the_fifteen_and_the_cards_cover_each_kind() -> None:
    failures: list[str] = []
    scenarios: set[str] = set()
    kinds: set[str] = set()
    cards = 0
    for path in reader._example_files(reader.ROOT, reader.DOMAIN):
        example = load(path)
        scenario = example.get("x-kroker-scenario")
        if isinstance(scenario, str):
            scenarios.add(scenario)
        operation_id, _ = _split_name(path)
        if operation_id == "decisions_getDecision":
            cards += 1
            value = example.get("value")
            if isinstance(value, dict) and isinstance(value.get("kind"), str):
                kinds.add(value["kind"])
    if not scenarios:
        failures.append("no example names a scenario")
    task = reader.task_scenarios(reader.ROOT)
    if len(task) != TASK_SCENARIOS:
        failures.append(f"the task line names {len(task)} scenarios, expected {TASK_SCENARIOS}")
    for scenario in sorted(task - scenarios):
        failures.append(f"no example names {scenario}")
    for scenario in sorted(scenarios - reader.spec_scenarios(reader.ROOT)):
        failures.append(f"{scenario} is named by an example and defined by no spec")
    if cards == 0:
        failures.append("no example of GET a card holds one")
    kind_schema = load(_at(reader.ROOT, reader.CORE)).get("DecisionKind")
    catalogue = _names(kind_schema.get("enum") if isinstance(kind_schema, dict) else None)
    if not catalogue:
        failures.append("core's DecisionKind holds no kinds")
    for kind in sorted(catalogue - kinds):
        failures.append(f"no card of the get's examples is of kind {kind}")
    assert failures == []


# H16 — D6: the content classes and the shared schemas. Every free-text string under the schemas
# directory and in the path file declares B, C or D, and none declares A; every enum declares
# x-open-enum, a boolean; Principal, Channel, ProjectRef, PageInfo's cursor, DecisionRef's two
# properties and DecisionKind are reached by $ref, and no node of the domain restates their fields
# or their values.
def test_h16_the_content_classes_hold_and_the_shared_schemas_are_referenced() -> None:
    documents = reader._documents(reader.ROOT, reader.DOMAIN)
    nodes = list(reader._nodes(documents))
    core = _at(reader.ROOT, reader.CORE).resolve()
    core_document = load(core)
    failures: list[str] = []
    if not nodes:
        failures.append("the walk finds no node in the path file or the schemas directory")
    if not any(free_text(node) for _, _, node in nodes):
        failures.append("the walk finds no free text")
    for file, pointer, node in nodes:
        where = f"{_rel(file)}{pointer}"
        if free_text(node) and node.get(CONTENT) not in reader.CLASSES:
            failures.append(f"{where} is free text declaring {node.get(CONTENT)!r}, not B, C or D")
        if node.get(CONTENT) == "A":
            failures.append(f"{where} declares class A, which the control plane never holds")
        if "enum" in node and not isinstance(node.get("x-open-enum"), bool):
            failures.append(f"{where} is an enum that declares no x-open-enum")
    reached: set[tuple[Path, str]] = set()
    for file, document in documents:
        _reached(document, file.resolve(), reached)
    for pointer in REFERENCED:
        if (core, pointer) not in reached:
            failures.append(f"the domain does not reach core.yaml#{pointer} by $ref")
    principal = set(_raw(core_document.get("Principal", {})))
    project = set(_raw(core_document.get("ProjectRef", {})))
    decision_ref = set(_raw(core_document.get("DecisionRef", {})))
    channel = _names(core_document.get("Channel", {}).get("enum"))
    kinds = _names(core_document.get("DecisionKind", {}).get("enum"))
    for file, pointer, node in nodes:
        where = f"{_rel(file)}{pointer}"
        props = node.get("properties")
        if isinstance(props, dict):
            for keys in (principal, project, decision_ref):
                if keys and keys <= set(props):
                    for name in sorted(keys):
                        if not _is_ref(props[name]):
                            failures.append(f"{where} restates core's field {name} inline")
            if "next_cursor" in props and not _is_ref(props["next_cursor"]):
                failures.append(f"{where} restates PageInfo's next_cursor inline")
        if _names(node.get("enum")) in (channel, kinds) and node.get("enum") is not None:
            failures.append(f"{where} restates the values of core's Channel or DecisionKind")
    assert failures == []
