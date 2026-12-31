"""The control plane's work documents against the inventory and the contract's rules (T050, the
second round): the rows H05 to H15 of `.workspace/tmp/2026-12-01-p7-T050-contract.md`, Part D, on
the path files `api/control-plane/paths/work.yaml` and `work-tasks.yaml`, its schemas under
`api/control-plane/components/schemas/work/` and its examples under
`api/examples/control-plane/work/`.
They hold the card and the list (D8), the counters (D9), the start (D10), the get (D11), the graph
(D12), the run decisions (D13), the examples (D7), the content classes, the shared schemas and the
registry (D6), and the frozen vocabularies read from Python (D4, D12). They were MOVED here from
`test_work.py`, never rewritten (Part G (D)), and they take that file's reader by name. The rows
that need the operations open on the premise `len(operations(root, "work")) == 6`; at RED they
fail on it, or on the files a row names as absent. The chaos rows are in `test_work_chaos.py`.
"""

from pathlib import Path
from typing import get_args

import jsonschema

from sdlc.core.models import DotState, RunState
from tests.contracts.test_work import (
    BOARD,
    CARD,
    CARD_FIELDS,
    CLASSES,
    CORE,
    COUNTERS_PATH,
    DECISION,
    DECISIONS_PATH,
    DOMAIN,
    EXAMPLES,
    GET_PATH,
    GRAPH_PATH,
    MARKER,
    OUTCOMES,
    PARITY,
    PIPELINES,
    RESTATED,
    ROOT,
    RUNS_PATH,
    SOURCES,
    VERIFICATIONS,
    _at,
    _base,
    _body_node,
    _closed_enum,
    _code_values,
    _counted,
    _dicts,
    _documents,
    _example_files,
    _find,
    _header,
    _inline,
    _merged,
    _named,
    _nullable,
    _open_enum,
    _ops_by_id,
    _pair_refers,
    _parameters,
    _prop,
    _props,
    _query_names,
    _raw_props,
    _refers,
    _rel,
    _responses,
    _run_id_is_card_id,
    _schema_at,
    _target_of,
    _types,
    _wrapped,
    code_property,
    free_text,
    load,
    request_schema,
    response,
    spec_scenarios,
    task_scenarios,
)

# The five swarm list fields of FR-SWM-037: they stand in the swarm branch of the card alone.
SWARM_FIELDS = frozenset(
    {"criteria_verified", "criteria_total", "claims_used", "claims_max", "agents_active"}
)


# H05 — D8: the card, RunCard, a union marked x-kroker-mode-fields: true. Its nineteen own
# properties: id pattern ^[A-Za-z0-9_-]+$; project by $ref to ProjectRef; mode by $ref to RunMode;
# source an OPEN enum of the ten of FR-WRK-002; outcome an OPEN enum of the six of FR-WRK-005;
# external_reference nullable class D; title class B, maxLength 4000, minLength 1; where an array
# of class D strings; started_by by $ref to Principal; cost_usd and budget_usd nullable numbers;
# needs_me a boolean; waiting_on and rerun_of nullable. A oneOf of two branches, each fixing mode
# by const: chain, with no other property; swarm, with the five swarm fields as integers, not
# nullable and required there.
def test_h05_the_card_carries_its_ids_refs_fields_bounds_and_classes() -> None:
    failures: list[str] = []
    card = _wrapped(ROOT, CARD)
    if card is None:
        failures.append(f"components/schemas/{DOMAIN}/{CARD}.yaml holds no {CARD} mapping")
        assert failures == []
        return
    body, file = card
    if body.get("x-kroker-mode-fields") is not True:
        failures.append("the card is not marked x-kroker-mode-fields: true")
    pairs = _raw_props(body, file)
    names = set(pairs)
    shared = CARD_FIELDS - SWARM_FIELDS
    if names != shared:
        failures.append(
            f"the card's own properties hold {sorted(names - shared)} beyond D8, and lack "
            f"{sorted(shared - names)}"
        )
    inline = {name: _inline(pair[0], pair[1]) for name, pair in pairs.items()}
    core_project = (CORE, "/ProjectRef")
    if inline.get("id", {}).get("pattern") != "^[A-Za-z0-9_-]+$":
        failures.append("the card's id is not pattern ^[A-Za-z0-9_-]+$")
    if not _pair_refers(pairs.get("project", ({}, file)), *core_project):
        failures.append("the card's project is not a $ref to core's ProjectRef")
    if not _pair_refers(pairs.get("mode", ({}, file)), CORE, "/RunMode"):
        failures.append("the card's mode is not a $ref to core's RunMode")
    if not (_open_enum(inline.get("source")) and set(inline["source"]["enum"]) == SOURCES):
        failures.append("the card's source is not an open enum of the ten of FR-WRK-002")
    if not (_open_enum(inline.get("outcome")) and set(inline["outcome"]["enum"]) == OUTCOMES):
        failures.append("the card's outcome is not an open enum of the six of FR-WRK-005")
    external = inline.get("external_reference", {})
    if not (_nullable(external) and external.get(MARKER) == "D" and "string" in _types(external)):
        failures.append("the card's external_reference is not a nullable class-D string")
    title = inline.get("title", {})
    if not (
        title.get(MARKER) == "B" and title.get("maxLength") == 4000 and title.get("minLength") == 1
    ):
        failures.append("the card's title is not class B, maxLength 4000, minLength 1")
    where = inline.get("where", {})
    if not (
        "array" in _types(where)
        and isinstance(where.get("items"), dict)
        and where["items"].get(MARKER) == "D"
    ):
        failures.append("the card's where is not an array of class-D strings")
    if not _pair_refers(pairs.get("started_by", ({}, file)), CORE, "/Principal"):
        failures.append("the card's started_by is not a $ref to core's Principal")
    for name in ("cost_usd", "budget_usd"):
        node = inline.get(name, {})
        if not (_nullable(node) and "number" in _types(node)):
            failures.append(f"the card's {name} is not a nullable number")
    if "boolean" not in _types(inline.get("needs_me")):
        failures.append("the card's needs_me is not a boolean")
    for name in ("waiting_on", "rerun_of"):
        if not _nullable(inline.get(name)):
            failures.append(f"the card's {name} is not nullable")
    members = body.get("oneOf")
    if not (isinstance(members, list) and len(members) == 2):
        failures.append("the card is not a oneOf of two branches")
    else:
        literals: set[str] = set()
        for option in members:
            branch = _props(option, file)
            literal = _inline(_prop(branch, "mode"), file).get("const")
            literals.add(literal)
            if literal == "chain" and set(branch) != {"mode"}:
                failures.append("the chain branch of the card declares a property beyond mode")
            if literal == "swarm":
                required = set(_merged(option, file).get("required", []))
                if set(branch) != SWARM_FIELDS | {"mode"}:
                    failures.append("the swarm branch of the card is not mode and the five")
                for name in sorted(SWARM_FIELDS):
                    node = _inline(_prop(branch, name), file)
                    if not ("integer" in _types(node) and not _nullable(node)):
                        failures.append(f"the swarm branch's {name} is not a non-null integer")
                    if name not in required:
                        failures.append(f"the swarm branch does not require {name}")
        if literals != {"chain", "swarm"}:
            failures.append("the card's branches do not fix mode to chain and to swarm, one each")
    assert failures == []


# H06 — D8: the list. The parameters project, mode, source, outcome, needs_me, cursor and limit,
# and no view and no column; a 200 {items, next_cursor}, items an array of RunCard, next_cursor the
# core's PageInfo cursor; a 401, a 404, a 422, and no 403.
def test_h06_the_list_takes_its_parameters_and_pages_by_the_envelope() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", RUNS_PATH)
    if op is None:
        failures.append(f"no GET {RUNS_PATH} operation")
    else:
        names = _query_names(op, base)
        wanted = {"project", "mode", "source", "outcome", "needs_me", "cursor", "limit"}
        if names != wanted:
            failures.append(f"the list's query parameters are {sorted(names)}, expected the seven")
        found_200 = _schema_at(op, "200", ROOT)
        if found_200 is None:
            failures.append("the list's 200 documents no body schema")
        else:
            schema, file = found_200
            pairs = _raw_props(schema, file)
            if set(pairs) != {"items", "next_cursor"}:
                failures.append(
                    f"the list's 200 holds {sorted(pairs)}, expected items and next_cursor"
                )
            items = pairs.get("items", ({}, file))
            if not (
                "array" in _types(items[0])
                and _pair_refers(
                    (items[0].get("items") if isinstance(items[0], dict) else None, items[1]),
                    _named(ROOT, CARD).resolve(),
                    "/RunCard",
                )
            ):
                failures.append("the list's items are not an array of $ref RunCard")
            if not _pair_refers(
                pairs.get("next_cursor", ({}, file)), CORE, "/PageInfo/properties/next_cursor"
            ):
                failures.append("the list's next_cursor is not core's PageInfo cursor by $ref")
        for status in ("401", "404", "422"):
            if response(op, status, ROOT, DOMAIN) is None:
                failures.append(f"the list documents no {status}")
        if "403" in _responses(op):
            failures.append("the list documents a 403, and its permission is every role's allow")
    assert failures == []


# H07 — D9: the counters. The parameter project alone; a 200 RunCounters holding exactly all,
# needs_me, in_progress, closed, by_outcome, by_mode, by_source and board; board six items in
# FR-WRK-004's order, each {column, count, need_you}; a 401, a 404, a 422; no 403; no parity.
def test_h07_the_counters_hold_the_four_filters_and_the_six_columns_in_order() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", COUNTERS_PATH)
    if op is None:
        failures.append(f"no GET {COUNTERS_PATH} operation")
    else:
        names = {
            str(node.get("name")) for node, _ in _parameters(op, base) if node.get("in") == "query"
        }
        if names != {"project"}:
            failures.append(f"the counters' query parameters are {sorted(names)}, expected project")
        found_200 = _schema_at(op, "200", ROOT)
        if found_200 is None:
            failures.append("the counters' 200 documents no body schema")
        else:
            schema, file = found_200
            props = _props(schema, file)
            wanted = {
                "all",
                "needs_me",
                "in_progress",
                "closed",
                "by_outcome",
                "by_mode",
                "by_source",
                "board",
            }
            if set(props) != wanted:
                failures.append(f"RunCounters holds {sorted(props)}, expected the eight of D9")
            board = _prop(props, "board")
            if not (
                "array" in _types(board)
                and board.get("minItems") == 6
                and board.get("maxItems") == 6
            ):
                failures.append("board is not an array of exactly six items")
            else:
                ordered = False
                prefix = board.get("prefixItems")
                if isinstance(prefix, list) and len(prefix) == 6:
                    ordered = all(
                        _prop(_props(item, file), "column").get("const") == BOARD[index]
                        for index, item in enumerate(prefix)
                    )
                else:
                    column = _prop(_props(board.get("items", {}), file), "column")
                    ordered = column.get("enum") == list(BOARD)
                if not ordered:
                    failures.append(f"board's columns are not {list(BOARD)} in that order")
                item_props = _props(board.get("items", {}), file)
                if not set(item_props) >= {"column", "count", "need_you"}:
                    failures.append("a board item is not {column, count, need_you}")
        for status in ("401", "404", "422"):
            if response(op, status, ROOT, DOMAIN) is None:
                failures.append(f"the counters document no {status}")
        if "403" in _responses(op):
            failures.append("the counters document a 403")
        if PARITY in op:
            failures.append("the counters carry x-kroker-parity")
    assert failures == []


# H08 — D10: the start. x-kroker-principal: person; x-kroker-starts-work: true; a REQUIRED
# Idempotency-Key; a requestBody that is a oneOf of ChainStartRequest and SwarmStartRequest,
# discriminated by mode; a 200 by $ref to Run; a 403 admitting exactly four codes, open; a 409
# admitting exactly idempotency_mismatch, open; two 422 alternatives, each admitting one code,
# validation_failed and roster_family_uncovered, open; a 401, a 404; no 429.
def test_h08_the_start_takes_the_key_answers_its_refusals_and_documents_no_429() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    start = _find(found, "POST", RUNS_PATH)
    if start is None:
        failures.append(f"no POST {RUNS_PATH} operation")
        assert failures == []
        return
    if start.get("x-kroker-principal") != "person":
        failures.append("the start does not carry x-kroker-principal: person")
    if start.get("x-kroker-starts-work") is not True:
        failures.append("the start does not carry x-kroker-starts-work: true")
    header = _header(start, "Idempotency-Key", base)
    if header is None or header.get("required") is not True:
        failures.append("the start's Idempotency-Key is not a required header")
    body = request_schema(start, base)
    if body is None:
        failures.append("the start documents no requestBody")
    else:
        schema, file = body
        members = schema.get("oneOf")
        discriminator = schema.get("discriminator")
        if not (
            isinstance(members, list)
            and len(members) == 2
            and isinstance(discriminator, dict)
            and discriminator.get("propertyName") == "mode"
        ):
            failures.append("the start's body is not a oneOf of two, discriminated by mode")
        else:
            wanted = {
                _named(ROOT, "ChainStartRequest").resolve(): "/ChainStartRequest",
                _named(ROOT, "SwarmStartRequest").resolve(): "/SwarmStartRequest",
            }
            reached = {
                target
                for member in members
                for target in wanted
                if _refers(member, file, target, wanted[target])
            }
            if len(reached) != 2:
                failures.append("the start's oneOf is not ChainStartRequest and SwarmStartRequest")
    run_body = _body_node(start, "200", ROOT)
    if run_body is None or not _refers(
        run_body[0], run_body[1], _named(ROOT, "Run").resolve(), "/Run"
    ):
        failures.append("the start's 200 is not a $ref to Run")
    code_403 = code_property(start, "403", ROOT, DOMAIN)
    four = {"not_a_person", "automation_context", "scope_missing", "csrf_rejected"}
    if code_403 is None or code_403[1] != four or not _open_enum(code_403[0]):
        failures.append("the start's 403 does not admit exactly the four codes, open")
    code_409 = code_property(start, "409", ROOT, DOMAIN)
    if code_409 is None or code_409[1] != {"idempotency_mismatch"} or not _open_enum(code_409[0]):
        failures.append("the start's 409 does not admit exactly idempotency_mismatch, open")
    refused = _schema_at(start, "422", ROOT, DOMAIN)
    if refused is None:
        failures.append("the start's 422 documents no body schema")
    else:
        inlined = _inline(refused[0], refused[1])
        alternatives = inlined.get("oneOf")
        if not isinstance(alternatives, list) or len(alternatives) != 2:
            failures.append(
                "the start's 422 is not two alternatives: a status key holds one response, so "
                "the two are the alternatives of its body"
            )
        else:
            admitted = [_code_values(member) for member in alternatives]
            if sorted(admitted, key=sorted) != [{"roster_family_uncovered"}, {"validation_failed"}]:
                failures.append(f"the start's 422 alternatives admit {admitted}")
            for member in alternatives:
                if not _open_enum(_prop(_props(member, refused[1]), "code")):
                    failures.append("a start's 422 code is not open")
    for status in ("401", "404"):
        if response(start, status, ROOT, DOMAIN) is None:
            failures.append(f"the start documents no {status}")
    if "429" in _responses(start):
        failures.append("the start documents a 429")
    assert failures == []


# H09 — D10: the start's models. StartRunRequest, a union marked x-kroker-mode-fields: true, holds
# its seven shared properties and a oneOf of two branches fixing mode by const, chain and swarm.
# ChainStartRequest and SwarmStartRequest each allOf it and fix mode by const in their own part.
# goal REQUIRED, class B, maxLength 4000, minLength 1; title optional, class B; project and mode
# REQUIRED; source OPTIONAL, the open enum of ten; rerun_of optional, its $ref the card's id;
# pipeline an open enum of four; bounds.budget_usd a closed enum 20, 40, 80; bounds.max_claims
# 20, 30, 60; bounds.wall_clock_h 2, 4, 8; criteria minItems 1, each class B; roster.template a
# closed enum of three; join a closed enum of two; no shadow.
def test_h09_the_start_s_models_carry_their_required_bounds_enums_and_no_shadow() -> None:
    failures: list[str] = []
    start = _wrapped(ROOT, "StartRunRequest")
    chain = _wrapped(ROOT, "ChainStartRequest")
    swarm = _wrapped(ROOT, "SwarmStartRequest")
    if start is None or chain is None or swarm is None:
        failures.append("a start schema holds no mapping of its name")
        assert failures == []
        return
    if start[0].get("x-kroker-mode-fields") is not True:
        failures.append("StartRunRequest is not marked x-kroker-mode-fields: true")
    seven = {"project", "mode", "goal", "title", "source", "external_reference", "rerun_of"}
    if set(_raw_props(start[0], start[1])) != seven:
        failures.append("StartRunRequest does not hold its seven shared properties")
    members = start[0].get("oneOf")
    if not (isinstance(members, list) and len(members) == 2):
        failures.append("StartRunRequest is not a oneOf of two branches")
    else:
        literals: set[str] = set()
        for option in members:
            branch = _raw_props(option, start[1]).get("mode", ({}, start[1]))
            literals.add(_inline(branch[0], branch[1]).get("const"))
        if literals != {"chain", "swarm"}:
            failures.append("StartRunRequest's branches do not fix mode to chain and to swarm")
    start_path = _named(ROOT, "StartRunRequest").resolve()
    for label, request, literal in (("chain", chain, "chain"), ("swarm", swarm, "swarm")):
        allof = request[0].get("allOf")
        if not any(
            _refers(item, request[1], start_path, "/StartRunRequest") for item in (allof or [])
        ):
            failures.append(f"the {label} start is not allOf StartRunRequest")
        own_props = request[0].get("properties")
        mode_node = own_props.get("mode") if isinstance(own_props, dict) else None
        fixed = _inline(mode_node, request[1])
        if not (isinstance(fixed, dict) and fixed.get("const") == literal):
            failures.append(f"the {label} start does not fix mode by const in its own part")
    chain_pairs = _raw_props(chain[0], chain[1])
    swarm_pairs = _raw_props(swarm[0], swarm[1])
    pairs = {**chain_pairs, **swarm_pairs}
    inline = {name: _inline(pair[0], pair[1]) for name, pair in pairs.items()}
    for label, member in (("chain", chain), ("swarm", swarm)):
        required = set(_merged(member[0], member[1]).get("required", []))
        if not {"goal", "project", "mode"} <= required:
            failures.append(f"the {label} request does not require goal, project and mode")
    if "source" in set(_merged(chain[0], chain[1]).get("required", [])):
        failures.append("source is required, and it is optional")
    if "shadow" in pairs:
        failures.append("a start request carries shadow, and the server holds that")
    goal = inline.get("goal", {})
    if not (
        goal.get(MARKER) == "B" and goal.get("maxLength") == 4000 and goal.get("minLength") == 1
    ):
        failures.append("goal is not class B, maxLength 4000, minLength 1")
    if inline.get("title", {}).get(MARKER) != "B":
        failures.append("title is not class B")
    if not (_open_enum(inline.get("source")) and set(inline["source"]["enum"]) == SOURCES):
        failures.append("source is not the open enum of the ten")
    if not _pair_refers(
        pairs.get("rerun_of", ({}, chain[1])),
        _named(ROOT, CARD).resolve(),
        "/RunCard/properties/id",
    ):
        failures.append("rerun_of is not a $ref to the card's id")
    if not (_open_enum(inline.get("pipeline")) and set(inline["pipeline"]["enum"]) == PIPELINES):
        failures.append("pipeline is not an open enum of the four")
    bounds_props = _props(inline.get("bounds", {}), swarm[1])
    checks = (
        ("budget_usd", {20, 40, 80}),
        ("max_claims", {20, 30, 60}),
        ("wall_clock_h", {2, 4, 8}),
    )
    for name, values in checks:
        if not _closed_enum(_prop(bounds_props, name), values):
            failures.append(f"bounds.{name} is not a closed enum of {sorted(values)}")
    criteria = inline.get("criteria", {})
    if criteria.get("minItems") != 1 or criteria.get("items", {}).get(MARKER) != "B":
        failures.append("criteria is not minItems 1 of class-B strings")
    roster_props = _props(inline.get("roster", {}), swarm[1])
    if not _closed_enum(_prop(roster_props, "template"), {"standard", "lean", "research_heavy"}):
        failures.append("roster.template is not a closed enum of three")
    if not _closed_enum(inline.get("join"), {"internal_only", "also_connected_agents"}):
        failures.append("join is not a closed enum of two")
    assert failures == []


# H10 — D11: the get. The path parameter is $ref'd to RunCard's id; a 200 oneOf of ChainRun and
# SwarmRun discriminated by mode, each allOf the card and fixing mode by const in its own part;
# state an open enum; progress {done, total}; waiting_decision nullable, a $ref to DecisionRef; the
# chain's pipeline, budget_usd, budget_threshold_usd, budget_crossings and dev_note; the swarm's
# criteria (verification a closed enum of five), roster, bounds, rejection and merge; a 401, a 404,
# a 422; no 403.
def test_h10_the_get_answers_the_mode_union_with_each_mode_s_fields() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", GET_PATH)
    if op is None:
        failures.append(f"no GET {GET_PATH} operation")
        assert failures == []
        return
    _run_id_is_card_id(op, base, failures)
    found_200 = _schema_at(op, "200", ROOT)
    if found_200 is None:
        failures.append("the get's 200 documents no body schema")
    else:
        schema, file = found_200
        members = schema.get("oneOf")
        discriminator = schema.get("discriminator")
        if not (
            isinstance(members, list)
            and len(members) == 2
            and isinstance(discriminator, dict)
            and discriminator.get("propertyName") == "mode"
        ):
            failures.append("the get's 200 is not a oneOf of two, discriminated by mode")
        else:
            modes = {
                target
                for member in members
                for target in (
                    _named(ROOT, "ChainRun").resolve(),
                    _named(ROOT, "SwarmRun").resolve(),
                )
                if _refers(member, file, target, f"/{target.stem}")
            }
            if len(modes) != 2:
                failures.append("the get's oneOf is not ChainRun and SwarmRun")
    card = _named(ROOT, CARD).resolve()
    chain = _wrapped(ROOT, "ChainRun")
    swarm = _wrapped(ROOT, "SwarmRun")
    if chain is None or swarm is None:
        failures.append("ChainRun or SwarmRun holds no mapping of its name")
        assert failures == []
        return
    for label, member, own in (
        (
            "chain",
            chain,
            {"pipeline", "budget_usd", "budget_threshold_usd", "budget_crossings", "dev_note"},
        ),
        ("swarm", swarm, {"criteria", "roster", "bounds", "rejection", "merge"}),
    ):
        allof = member[0].get("allOf")
        if not any(_refers(item, member[1], card, "/RunCard") for item in (allof or [])):
            failures.append(f"the {label} run is not allOf RunCard")
        own_props = member[0].get("properties")
        mode_node = own_props.get("mode") if isinstance(own_props, dict) else None
        fixed = _inline(mode_node, member[1])
        if not (isinstance(fixed, dict) and fixed.get("const") == label):
            failures.append(f"the {label} run does not fix mode by const in its own part")
        pairs = _raw_props(member[0], member[1])
        if not own <= set(pairs):
            failures.append(f"the {label} run lacks {sorted(own - set(pairs))}")
    chain_pairs = _raw_props(chain[0], chain[1])
    swarm_pairs = _raw_props(swarm[0], swarm[1])
    everything = {**chain_pairs, **swarm_pairs}
    state = _inline(everything.get("state", ({}, chain[1]))[0], chain[1])
    if not _open_enum(state):
        failures.append("state is not an open enum")
    progress = _inline(everything.get("progress", ({}, chain[1]))[0], chain[1])
    if set(_props(progress, chain[1])) != {"done", "total"}:
        failures.append("progress is not {done, total}")
    if not _pair_refers(everything.get("waiting_decision", ({}, chain[1])), CORE, "/DecisionRef"):
        failures.append("waiting_decision is not a $ref to core's DecisionRef")
    criteria = _inline(swarm_pairs.get("criteria", ({}, swarm[1]))[0], swarm[1])
    verification = _prop(_props(criteria.get("items", {}), swarm[1]), "verification")
    if not _closed_enum(verification, VERIFICATIONS):
        failures.append("criteria.verification is not a closed enum of the five")
    for status in ("401", "404", "422"):
        if response(op, status, ROOT, DOMAIN) is None:
            failures.append(f"the get documents no {status}")
    if "403" in _responses(op):
        failures.append("the get documents a 403")
    assert failures == []


# H11 — D12: the graph. The path parameter as the get's; a 200 RunGraph: nodes[].status a closed
# enum of the frozen DotState's six (read from Python); edges[].kind a closed enum of stage and
# revise; a 401, a 404, a 422; no 403; no 4xx beyond those three.
def test_h11_the_graph_states_are_the_frozen_six_and_the_edge_kinds_are_two() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", GRAPH_PATH)
    if op is None:
        failures.append(f"no GET {GRAPH_PATH} operation")
        assert failures == []
        return
    _run_id_is_card_id(op, base, failures)
    found_200 = _schema_at(op, "200", ROOT)
    if found_200 is None:
        failures.append("the graph's 200 documents no body schema")
    else:
        schema, file = found_200
        props = _props(schema, file)
        nodes = _prop(props, "nodes")
        status = _prop(_props(nodes.get("items", {}), file), "status")
        if not _closed_enum(status, set(get_args(DotState))):
            failures.append("nodes[].status is not a closed enum of the frozen DotState's six")
        edges = _prop(props, "edges")
        kind = _prop(_props(edges.get("items", {}), file), "kind")
        if not _closed_enum(kind, {"stage", "revise"}):
            failures.append("edges[].kind is not a closed enum of stage and revise")
    codes = {code for code in _responses(op) if code.startswith("4")}
    if codes != {"401", "404", "422"}:
        failures.append(f"the graph documents {sorted(codes)} as 4xx, expected 401, 404 and 422")
    assert failures == []


# H12 — D13: the run decisions. The query parameters cursor and limit; a 200 {items, next_cursor},
# items an array of the decisions domain's Decision ($ref to Decision.yaml#/Decision), next_cursor
# core's cursor; a 401, a 404, a 422; no 403; no parity.
def test_h12_the_run_decisions_page_by_the_envelope_and_answer_decision_records() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", DECISIONS_PATH)
    if op is None:
        failures.append(f"no GET {DECISIONS_PATH} operation")
        assert failures == []
        return
    if _query_names(op, base) != {"cursor", "limit"}:
        failures.append(f"the decisions' query parameters are {sorted(_query_names(op, base))}")
    found_200 = _schema_at(op, "200", ROOT)
    if found_200 is None:
        failures.append("the decisions' 200 documents no body schema")
    else:
        schema, file = found_200
        pairs = _raw_props(schema, file)
        items = pairs.get("items", ({}, file))
        raw_items = items[0].get("items") if isinstance(items[0], dict) else None
        if not (
            "array" in _types(items[0]) and _refers(raw_items, items[1], DECISION, "/Decision")
        ):
            failures.append("the decisions' items are not an array of Decision.yaml#/Decision")
        if not _pair_refers(
            pairs.get("next_cursor", ({}, file)), CORE, "/PageInfo/properties/next_cursor"
        ):
            failures.append("the decisions' next_cursor is not core's cursor by $ref")
    for status in ("401", "404", "422"):
        if response(op, status, ROOT, DOMAIN) is None:
            failures.append(f"the decisions document no {status}")
    if "403" in _responses(op):
        failures.append("the decisions document a 403")
    if PARITY in op:
        failures.append("the decisions carry x-kroker-parity")
    assert failures == []


# H13 — D7: the examples. Every response with content spells a non-empty examples map of $refs
# into the work examples directory, each dereferencing to a value; every file there names a
# declared operation and one of its responses (the case ok, and the five cases chat-ok,
# swarm-ok, needs-you-swarm-ok, table-ok and billing-linear-chain-ok, name the single 2xx); every
# operation has an ok case; every value validates against its response's schema; every code in a
# value is of its response's enum; the x-kroker-scenario values COVER the task line's eleven and
# name only the spec's; the start's examples show each mode; the roster refusal's detail names a
# family.
def test_h13_the_examples_are_referenced_valid_and_cover_the_scenarios_and_modes() -> None:
    found = _counted(ROOT, DOMAIN)
    ops = _ops_by_id(found)
    base = _base(ROOT)
    failures: list[str] = []
    files = _example_files(ROOT)
    if not files:
        failures.append(f"{_rel(_at(ROOT, EXAMPLES))} holds no example file")
    for method, path, op in found:
        label = f"{method} {path}"
        for status, spelled in _responses(op).items():
            if not (isinstance(spelled, dict) and "content" in spelled):
                continue
            content = spelled["content"]
            if not isinstance(content, dict) or not content:
                failures.append(f"{label} {status}: content is not a mapping of media types")
                continue
            for mtype, media in content.items():
                if not isinstance(media, dict) or media.get("schema") is None:
                    failures.append(f"{label} {status} {mtype} spells no schema")
                examples = media.get("examples") if isinstance(media, dict) else None
                if not isinstance(examples, dict) or not examples:
                    failures.append(f"{label} {status} {mtype} holds no examples map")
                    continue
                for name, example in examples.items():
                    ref = example.get("$ref") if isinstance(example, dict) else None
                    if not isinstance(ref, str):
                        failures.append(f"{label} {status} example {name} is not a $ref")
                        continue
                    target, _ = _target_of(ref, base)
                    if target.parent != _at(ROOT, EXAMPLES).resolve() or not target.is_file():
                        failures.append(f"{label} {status} example {name} names no work file")
    covered: set[str] = set()
    modes: set[str] = set()
    for file in files:
        op_id, _, case = file.name.removesuffix(".yaml").partition(".")
        if op_id not in ops:
            failures.append(f"{file.name} names no operation of the six")
            continue
        _, _, op = ops[op_id]
        doc = load(file)
        value = doc.get("value")
        if value is None:
            failures.append(f"{file.name} holds no value")
            continue
        scenario = doc.get("x-kroker-scenario")
        if isinstance(scenario, str):
            covered.add(scenario)
        if case in (
            "ok",
            "chat-ok",
            "swarm-ok",
            "needs-you-swarm-ok",
            "table-ok",
            "billing-linear-chain-ok",
        ):
            singles = [status for status in _responses(op) if status.startswith("2")]
            status = singles[0] if len(singles) == 1 else ""
        else:
            token = case.rsplit("-", 1)[-1]
            status = token if token in _responses(op) else ""
        if not status:
            failures.append(f"{file.name} names no response of its operation")
            continue
        schema_found = _schema_at(op, status, ROOT)
        if schema_found is None:
            failures.append(f"{file.name}: response {status} documents no body schema")
            continue
        validator = jsonschema.Draft202012Validator(_inline(*schema_found))
        for error in validator.iter_errors(value):
            failures.append(f"{file.name} is not valid: {error.message}")
            break
        if isinstance(value, dict) and "code" in value:
            found_code = code_property(op, status, ROOT, DOMAIN)
            if found_code is None or value["code"] not in found_code[1]:
                failures.append(f"{file.name}: code {value['code']!r} is not of {status}'s enum")
        if op_id == "work_startRun" and status.startswith("2") and isinstance(value, dict):
            modes.add(str(value.get("mode")))
        if file.name == "work_startRun.roster-family-uncovered-422.yaml":
            detail = value.get("detail") if isinstance(value, dict) else None
            if not (isinstance(detail, str) and "family" in detail.lower()):
                failures.append("the roster refusal's detail names no family")
    task_eleven = task_scenarios(ROOT)
    if len(task_eleven) != 11:
        failures.append(f"the task line names {len(task_eleven)} scenarios, expected eleven")
    for scenario in sorted(task_eleven - covered):
        failures.append(f"no example carries the scenario {scenario}")
    for scenario in sorted(covered - spec_scenarios(ROOT)):
        failures.append(f"x-kroker-scenario {scenario} is not a spec scenario")
    for op_id in ops:
        if not (_at(ROOT, EXAMPLES) / f"{op_id}.ok.yaml").is_file():
            failures.append(f"{op_id} has no case named ok")
    if not {"chain", "swarm"} <= modes:
        failures.append(f"the start's examples show modes {sorted(modes)}, not each mode")
    assert failures == []


# H14 — D6: the content classes, the shared schemas and the registry. Every free-text string under
# the six operations and the work schemas declares B, C or D; each enum declares x-open-enum as a
# boolean; the core's Principal, ProjectRef, PageInfo's cursor, RunMode and DecisionRef are $ref'd;
# no work schema restates the fields that $ref names; roster_family_uncovered is a member of core's
# ProblemCode enum and of its description's 422 list.
def test_h14_the_content_classes_shared_schemas_and_the_registry_hold() -> None:
    _counted(ROOT, DOMAIN)
    failures: list[str] = []
    walked = 0
    reached: set[tuple[Path, str]] = set()
    for file, document in _documents(ROOT):
        for pointer, node in _dicts(document, ""):
            where = f"{_rel(file)}{pointer}"
            if free_text(node):
                walked += 1
                marker = node.get(MARKER)
                if marker not in CLASSES:
                    failures.append(f"{where} is free text and declares {marker!r}, not B, C or D")
            if "enum" in node and not isinstance(node.get("x-open-enum"), bool):
                failures.append(f"{where} is an enum and declares no boolean x-open-enum")
            props = node.get("properties")
            if isinstance(props, dict):
                for name in RESTATED:
                    value = props.get(name)
                    if isinstance(value, dict) and "$ref" not in value:
                        failures.append(f"{where} restates {name} inline; it is a $ref")
            ref = node.get("$ref")
            if isinstance(ref, str):
                reached.add(_target_of(ref, file))
    if walked == 0:
        failures.append("the walk finds no free text")
    for item in (
        (CORE, "/Principal"),
        (CORE, "/ProjectRef"),
        (CORE, "/RunMode"),
        (CORE, "/DecisionRef"),
    ):
        if item not in reached:
            failures.append(f"nothing $refs core's {item[1]}")
    if not any(
        (CORE, pointer) in reached for pointer in ("/PageInfo", "/PageInfo/properties/next_cursor")
    ):
        failures.append("nothing $refs core's PageInfo cursor")
    core = load(CORE)
    problem = core.get("ProblemCode", {})
    enum = problem.get("enum") if isinstance(problem, dict) else None
    if not (isinstance(enum, list) and "roster_family_uncovered" in enum):
        failures.append("roster_family_uncovered is not a member of core's ProblemCode enum")
    description = str(problem.get("description", "")) if isinstance(problem, dict) else ""
    segment = description.partition("422:")[2].partition("429:")[0]
    if "roster_family_uncovered" not in segment:
        failures.append("roster_family_uncovered is not in the description's 422 list")
    assert failures == []


# H15 — D4, D12: the frozen vocabularies, read from Python. DotState's six EQUAL the graph's status
# enum; RunState's fields run_id, started_at, cost_usd_total, budget_usd, graph_sha and project_key
# are each the card's by a name this contract writes (id, started_at, cost_usd, budget_usd,
# graph_sha, project): the wire renames three, by record (D8), never by a retyped model.
def test_h15_the_frozen_vocabularies_are_the_contract_s() -> None:
    found = _counted(ROOT, DOMAIN)
    failures: list[str] = []
    op = _find(found, "GET", GRAPH_PATH)
    if op is None:
        failures.append(f"no GET {GRAPH_PATH} operation")
    else:
        found_200 = _schema_at(op, "200", ROOT)
        if found_200 is None:
            failures.append("the graph's 200 documents no body schema")
        else:
            schema, file = found_200
            nodes = _prop(_props(schema, file), "nodes")
            status = _prop(_props(nodes.get("items", {}), file), "status")
            if set(status.get("enum", [])) != set(get_args(DotState)):
                failures.append("the graph's status enum is not DotState's six")
    card = _wrapped(ROOT, CARD)
    card_names = set(_raw_props(card[0], card[1])) if card is not None else set()
    fields = set(RunState.model_fields)
    renamed = {
        "run_id": "id",
        "started_at": "started_at",
        "cost_usd_total": "cost_usd",
        "budget_usd": "budget_usd",
        "graph_sha": "graph_sha",
        "project_key": "project",
    }
    for field, name in renamed.items():
        if field not in fields:
            failures.append(f"RunState has no field {field}")
        if name not in card_names:
            failures.append(f"the card holds no {name}, the contract's name for RunState.{field}")
    assert failures == []
