"""The control plane's decisions proposals against the inventory and the contract's rules (T049).

It holds H17 to H28 of `.workspace/tmp/2026-11-30-p7-T049-contract.md` (Part D), moved here from
the reader and the documents file, never rewritten (F-T49-23, ruled by 2220): H17 to H20 the five
operations under `/proposals` against the inventory (D2), the conventions (D3), the marks (D4) and
the permissions (D5), with `_convention_failures` between H17 and H18; H21 to H28 the proposal (D9),
its bounds read from the frozen model (F-T49-2), the list (D8), measure, apply and dismiss (D10 to
D12), the examples of the five (D7), and the content classes and the registered codes (D6). Its
constants, its helpers and its rows take the reader from `test_decisions.py` by name, and the
documents file's helpers from `test_decisions_documents.py` by name. The refusals are qa-chaos's,
in `test_decisions_chaos.py`.
"""

from pathlib import Path
from typing import Any

import jsonschema

from sdlc.contracts.published import PublishedProposal
from tests.contracts import test_decisions as reader
from tests.contracts.test_decisions import (
    APPLY_PATH,
    DISMISS_PATH,
    DOMAIN,
    MEASURE_PATH,
    OPENAPI,
    OPERATION_ID,
    PROPOSAL_COUNT,
    PROPOSAL_PATH,
    PROPOSALS,
    ROOT,
    _at,
    _base,
    _code_values,
    _counted,
    _find,
    _header,
    _inline,
    _locate,
    _marks,
    _prop,
    _props,
    _refers,
    _rel,
    _responses,
    _schema_at,
    free_text,
    inventory_rows,
    load,
    oracle_names,
    own_rows,
    response,
)
from tests.contracts.test_decisions_documents import (
    BOUND,
    CONTENT,
    _case_status,
    _is_ref,
    _names,
    _raw,
    _split_name,
)

PROPOSAL_ID = "^prp_[A-Za-z0-9_-]+$"
DEFINITION_CHANGE = r"^\S+$"
PROPOSAL_STATES = {"not_measured", "measuring", "measured", "applied", "dismissed"}
VERDICTS = {"helped", "hurt", "no_observed_effect", "confounded"}
PROPOSAL_FIELDS = {
    "id",
    "project",
    "definition_change",
    "now",
    "proposed",
    "why",
    "state",
    "verdict",
    "metrics",
    "measurement_run_id",
    "applied_version",
    "dismissed_by",
}
PROPOSAL_NEW = (
    "Proposal",
    "ProposalList",
    "Problem403RoleDenied",
    "Problem403PersonOnly",
    "Problem409MeasureConflict",
    "Problem409ApplyConflict",
    "Problem409DismissConflict",
)
PROPOSAL_SCENARIOS = ("AS-DEC-13", "AS-DEC-14", "AS-DEC-15")


# H17 — D2, D13: the five operations under /proposals are the section's five rows, by operationId,
# method and path; no row is pinned here. T048's three, by their paths, stay as T048 committed them.
def test_h17_the_operations_are_the_inventory_rows_under_the_proposals() -> None:
    found = _counted(ROOT, DOMAIN)
    declared = {
        (op.get("operationId"), method, path)
        for method, path, op in found
        if path.startswith(PROPOSALS)
    }
    own_declared = {
        (op.get("operationId"), method, path)
        for method, path, op in found
        if not path.startswith(PROPOSALS)
    }
    named = {
        (row["operation_id"], row["method"], row["path"])
        for row in inventory_rows(ROOT, DOMAIN)
        if row["path"].startswith(PROPOSALS)
    }
    own_named = {
        (row["operation_id"], row["method"], row["path"]) for row in own_rows(ROOT, DOMAIN)
    }
    failures: list[str] = []
    if len(named) != PROPOSAL_COUNT:
        failures.append(f"the inventory holds {len(named)} rows under /proposals, expected 5")
    for item in sorted(declared - named, key=str):
        failures.append(f"{item} is declared under /proposals, and no inventory row names it")
    for item in sorted(named - declared, key=str):
        failures.append(
            f"{item} is an inventory row under /proposals, and no operation declares it"
        )
    if own_declared != own_named:
        failures.append(
            f"T048's operations are {sorted(own_declared, key=str)}, "
            f"the inventory's rows are {sorted(own_named, key=str)}"
        )
    assert failures == []


def _convention_failures(
    method: str, path: str, op: dict[str, Any], security: Any, schemes: set[str]
) -> list[str]:
    """What D3 asks of one operation, but its permission (H20's): the operationId's shape in the
    decisions domain, its one tag, a summary, a documented 4xx, and a security requirement of its
    own or the root's that names the root's schemes."""
    label = f"{method} {path}"
    failures: list[str] = []
    oid = op.get("operationId")
    if not isinstance(oid, str) or not OPERATION_ID.match(oid):
        failures.append(f"{label}: operationId {oid!r} is not <domain>_<verb><Object>")
    elif not oid.startswith(f"{DOMAIN}_"):
        failures.append(f"{label}: operationId {oid!r} is not in the decisions domain")
    if op.get("tags") != [DOMAIN]:
        failures.append(f"{label}: tags are {op.get('tags')!r}, expected ['decisions']")
    summary = op.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        failures.append(f"{label}: no summary")
    if not any(status.startswith("4") for status in _responses(op)):
        failures.append(f"{label} documents no 4xx response")
    required = op.get("security", security)
    named: set[str] = set()
    if isinstance(required, list):
        named = {
            name
            for requirement in required
            if isinstance(requirement, dict)
            for name in requirement
        }
    if not named:
        failures.append(f"{label} names no security requirement")
    elif not named <= schemes:
        failures.append(f"{label} names {sorted(named - schemes)}, not a scheme of the root's")
    return failures


# H18 — D3: each of the five under /proposals: the operationId's shape for the decisions domain, one
# tag (the file's own), a summary, a documented 4xx, and a security requirement of its own or the
# root's, naming the root's schemes.
def test_h18_each_proposal_operation_declares_what_the_conventions_require() -> None:
    found = _counted(ROOT, DOMAIN)
    root = load(_at(ROOT, OPENAPI))
    security = root.get("security")
    schemes = set(root.get("components", {}).get("securitySchemes", {}))
    failures: list[str] = []
    for method, path, op in found:
        if path.startswith(PROPOSALS):
            failures.extend(_convention_failures(method, path, op, security, schemes))
    assert failures == []


# H19 — D4: the marks of the five, read from the operations: measure carries a REQUIRED
# Idempotency-Key and no other mark; apply carries person and the key; dismiss carries person and no
# key; the list and the get carry none; none of the five carries x-kroker-parity, x-kroker-editable,
# x-kroker-starts-work, x-kroker-capability or x-kroker-public, and none takes If-Match or documents
# a 412.
def test_h19_the_proposal_marks_are_the_inventorys_and_the_list_and_get_carry_none() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT, DOMAIN)
    expected: dict[tuple[str, str], set[str]] = {
        ("POST", MEASURE_PATH): {"I"},
        ("POST", APPLY_PATH): {"P", "I"},
        ("POST", DISMISS_PATH): {"P"},
        ("GET", PROPOSALS): set(),
        ("GET", PROPOSAL_PATH): set(),
    }
    failures: list[str] = []
    for (method, path), wanted in expected.items():
        label = f"{method} {path}"
        op = _find(found, method, path)
        if op is None:
            failures.append(f"{label} is not an operation of the path file")
            continue
        marks = _marks(op, base)
        if marks != wanted:
            failures.append(
                f"{label} carries the marks {sorted(marks)}, the inventory gives {sorted(wanted)}"
            )
        if "I" in wanted:
            header = _header(op, "Idempotency-Key", base)
            if header is None or header.get("required") is not True:
                failures.append(f"{label} takes no REQUIRED Idempotency-Key header")
    for method, path, op in found:
        if not path.startswith(PROPOSALS):
            continue
        label = f"{method} {path}"
        for mark in (
            "x-kroker-parity",
            "x-kroker-editable",
            "x-kroker-starts-work",
            "x-kroker-capability",
            "x-kroker-public",
        ):
            if mark in op:
                failures.append(f"{label} carries {mark}, and the inventory gives it no mark")
        if _header(op, "If-Match", base) is not None:
            failures.append(f"{label} takes If-Match, and the inventory gives it no E")
        if "412" in _responses(op):
            failures.append(f"{label} documents a 412, and the inventory gives it no E")
    assert failures == []


# H20 — D5: each of the five's x-kroker-permission equals its inventory row's, and is a key of the
# oracle's permissions or of its pseudo_permissions; proposal.measure and proposal.apply are each
# declared by at least one of the five.
def test_h20_each_proposal_permission_is_its_rows_and_an_oracle_key() -> None:
    found = _counted(ROOT, DOMAIN)
    rows = {
        (row["method"], row["path"]): row
        for row in inventory_rows(ROOT, DOMAIN)
        if row["path"].startswith(PROPOSALS)
    }
    oracle = oracle_names(ROOT)
    declared: set[str] = set()
    failures: list[str] = []
    for method, path, op in found:
        if not path.startswith(PROPOSALS):
            continue
        label = f"{method} {path}"
        row = rows.get((method, path))
        if row is None:
            failures.append(f"{label} has no inventory row under /proposals")
            continue
        permission = op.get("x-kroker-permission")
        if permission != row["permission"]:
            failures.append(
                f"{label}: x-kroker-permission is {permission!r}, "
                f"the inventory names {row['permission']!r}"
            )
        if permission not in oracle:
            failures.append(f"{label}: {permission!r} is a key of neither oracle map")
        if isinstance(permission, str):
            declared.add(permission)
    for needed in ("proposal.measure", "proposal.apply"):
        if needed not in declared:
            failures.append(f"{needed} is declared by none of the five operations")
    assert failures == []


def _wrapped(root: Path, name: str) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of the domain's directory: the one top-level key of its file, and the
    file, resolved; None when the file is absent or holds no mapping under that key (D13)."""
    path = reader.named_schema(root, name=name)
    if not path.is_file():
        return None
    body = load(path).get(name)
    return (body, path.resolve()) if isinstance(body, dict) else None


def _proposal_file(root: Path) -> Path:
    """The file of the Proposal schema, resolved: the target of the proposal's references."""
    return reader.named_schema(root, name="Proposal").resolve()


def _holders(node: Any) -> list[dict[str, Any]]:
    """The node itself and its oneOf and anyOf members, where those are mappings."""
    holders: list[dict[str, Any]] = [node] if isinstance(node, dict) else []
    for key in ("oneOf", "anyOf"):
        members = node.get(key) if isinstance(node, dict) else None
        for member in members if isinstance(members, list) else []:
            if isinstance(member, dict):
                holders.append(member)
    return holders


def _types(node: Any) -> set[str]:
    """The JSON types a schema admits: its own `type` and those of its oneOf and anyOf members."""
    found: set[str] = set()
    for holder in _holders(node):
        kind = holder.get("type")
        if isinstance(kind, str):
            found.add(kind)
        elif isinstance(kind, list):
            found |= {str(item) for item in kind}
    return found


def _enum_of(node: Any) -> tuple[set[str], Any] | None:
    """The values of the first enum the node or its oneOf and anyOf members hold, null left out,
    with that enum's `x-open-enum`; None when none holds an enum."""
    for holder in _holders(node):
        values = holder.get("enum")
        if isinstance(values, list):
            return {str(item) for item in values if item is not None}, holder.get("x-open-enum")
    return None


def _numeric_or_null(node: Any) -> bool:
    """Whether a schema admits a number and null, and nothing else of its own."""
    return "number" in _types(node) and reader._nullable(node)


def _ref_member(node: Any) -> dict[str, Any] | None:
    """The `$ref` mapping the node is, or the one its oneOf and anyOf members hold; None if none."""
    for holder in _holders(node):
        if _is_ref(holder):
            return holder
    return None


def _marked(node: Any, marker: str) -> bool:
    """Whether a node declares the content class `marker`, free text or not."""
    return isinstance(node, dict) and node.get(CONTENT) == marker


def _spelled(
    operation: dict[str, Any], status: str, root: Path = reader.ROOT
) -> tuple[Any, Path] | None:
    """The body schema of the response at `status` as it is written, its `$ref` unfollowed, and
    the file its response is declared in; None when the response documents no JSON body."""
    found = reader._response_at(operation, status, root, reader.DOMAIN)
    if found is None:
        return None
    chosen = reader._media(found[0])
    if chosen is None or not isinstance(chosen[1], dict):
        return None
    return chosen[1].get("schema"), found[1]


def _no_body(operation: dict[str, Any], label: str, failures: list[str]) -> None:
    """The operation takes no request body."""
    if operation.get("requestBody") is not None:
        failures.append(f"{label} takes a requestBody, and the inventory gives it none")


def _person(operation: dict[str, Any], label: str, failures: list[str]) -> None:
    """The operation is person-only: x-kroker-principal is person (D4's P)."""
    if operation.get("x-kroker-principal") != "person":
        failures.append(f"{label} is not x-kroker-principal: person (the inventory gives it P)")


def _idempotency(
    operation: dict[str, Any], base: Path, label: str, failures: list[str], taken: bool
) -> None:
    """The operation takes a REQUIRED Idempotency-Key (taken) or none at all (D4's I)."""
    header = reader._header(operation, "Idempotency-Key", base)
    if not taken:
        if header is not None:
            failures.append(f"{label} takes Idempotency-Key, and the inventory gives it no I")
    elif header is None or header.get("required") is not True:
        failures.append(f"{label} takes no REQUIRED Idempotency-Key header")


def _ok_proposal(
    operation: dict[str, Any], label: str, proposal: Path, failures: list[str]
) -> None:
    """The operation's 200 is a $ref to the Proposal schema (D9)."""
    spelled = _spelled(operation, "200")
    if spelled is None or not _refers(spelled[0], spelled[1], proposal, "/Proposal"):
        failures.append(f"{label}'s 200 is not a $ref to Proposal.yaml#/Proposal")


def _codes(
    operation: dict[str, Any], label: str, status: str, expected: set[str], failures: list[str]
) -> None:
    """The response at `status` admits exactly `expected` as its code, as an open enum."""
    located = reader.code_property(operation, status, reader.ROOT, reader.DOMAIN)
    if located is None:
        failures.append(f"{label}'s {status} documents no body schema")
        return
    code, values = located
    if values != expected:
        failures.append(f"{label}'s {status} admits {sorted(values)}, expected {sorted(expected)}")
    if not reader._open_enum(code):
        failures.append(f"{label}'s {status} code is not an open enum (an enum, x-open-enum true)")


def _documented(
    operation: dict[str, Any], label: str, statuses: tuple[str, ...], failures: list[str]
) -> None:
    """The operation documents each of `statuses`."""
    for status in statuses:
        if response(operation, status, reader.ROOT, reader.DOMAIN) is None:
            failures.append(f"{label} documents no {status}")


# H21 — D9: the proposal. id is a string of the pattern ^prp_[A-Za-z0-9_-]+$; project a $ref to
# core's ProjectRef; definition_change a string of the pattern ^\S+$ and no content class; now,
# proposed and why strings of class B, maxLength 4000 and minLength 1; state the closed enum of the
# five states; verdict nullable, the closed enum of the four verdicts; metrics an array of
# {metric, before, after}, metric of class D, before and after each a number or null;
# measurement_run_id nullable, a string of class D; applied_version nullable, a string;
# dismissed_by nullable, a $ref to core's Principal; and no other property.
def test_h21_the_proposal_holds_its_fields_bounds_states_and_refs() -> None:
    proposal = _wrapped(reader.ROOT, "Proposal")
    assert proposal is not None, "premise: the decisions schemas hold no Proposal (Proposal.yaml)"
    schema, file = proposal
    raw = _raw(schema)
    core = _at(reader.ROOT, reader.CORE).resolve()
    failures: list[str] = []
    ident = _prop(raw, "id")
    if ident.get("type") != "string" or ident.get("pattern") != PROPOSAL_ID:
        failures.append(f"the proposal's id is not a string of the pattern {PROPOSAL_ID}")
    if not _refers(_prop(raw, "project"), file, core, "/ProjectRef"):
        failures.append("the proposal's project is not a $ref to core.yaml#/ProjectRef")
    change = _prop(raw, "definition_change")
    if change.get("type") != "string" or change.get("pattern") != DEFINITION_CHANGE:
        failures.append(
            f"the proposal's definition_change is not a string of pattern {DEFINITION_CHANGE}"
        )
    if CONTENT in change:
        failures.append("the proposal's definition_change declares a content class")
    for name in ("now", "proposed", "why"):
        node = _prop(raw, name)
        if (
            node.get("type") != "string"
            or node.get(CONTENT) != "B"
            or node.get("maxLength") != BOUND
            or node.get("minLength") != 1
        ):
            failures.append(f"the proposal's {name} is not class B, maxLength {BOUND}, minLength 1")
    state = _enum_of(_prop(raw, "state"))
    if state is None or state[0] != PROPOSAL_STATES or state[1] is not False:
        failures.append("the proposal's state is not the closed enum of five states")
    verdict = _prop(raw, "verdict")
    found_verdict = _enum_of(verdict)
    if (
        not reader._nullable(verdict)
        or found_verdict is None
        or found_verdict[0] != VERDICTS
        or found_verdict[1] is not False
    ):
        failures.append("the proposal's verdict is not nullable, the closed enum of four verdicts")
    metrics = _prop(raw, "metrics")
    if metrics.get("type") != "array":
        failures.append("the proposal's metrics is not an array")
    item = _props(metrics.get("items"), file)
    if set(item) != {"metric", "before", "after"}:
        failures.append(f"the metrics' items hold {sorted(item)}, expected metric, before, after")
    metric = _prop(item, "metric")
    if metric.get("type") != "string" or not _marked(metric, "D"):
        failures.append("the metrics' metric is not a string of class D")
    for name in ("before", "after"):
        if not _numeric_or_null(_prop(item, name)):
            failures.append(f"the metrics' {name} is not a number or null")
    run = _prop(raw, "measurement_run_id")
    if not (reader._nullable(run) and "string" in _types(run) and _marked(run, "D")):
        failures.append("the proposal's measurement_run_id is not nullable, a string of class D")
    version = _prop(raw, "applied_version")
    if not (reader._nullable(version) and "string" in _types(version)):
        failures.append("the proposal's applied_version is not nullable, a string")
    dismissed = _prop(raw, "dismissed_by")
    member = _ref_member(dismissed)
    if member is None or not _refers(member, file, core, "/Principal"):
        failures.append("the proposal's dismissed_by is not a $ref to core's Principal")
    elif not reader._nullable(dismissed):
        failures.append("the proposal's dismissed_by is not nullable")
    if set(raw) != PROPOSAL_FIELDS:
        extra = sorted(set(raw) - PROPOSAL_FIELDS)
        short = sorted(PROPOSAL_FIELDS - set(raw))
        failures.append(f"the proposal holds extra {extra} and lacks {short}")
    assert failures == []


# H22 — D9, F-T49-2: the frozen model's bounds, read from Python: PublishedProposal's four field
# names are the schema's now, proposed, why and definition_change; each text's max_length is the
# schema's maxLength; the identifier's pattern is the schema's definition_change pattern.
def test_h22_the_frozen_model_bounds_are_the_schemas_bounds() -> None:
    proposal = _wrapped(reader.ROOT, "Proposal")
    assert proposal is not None, "premise: the decisions schemas hold no Proposal (Proposal.yaml)"
    raw = _raw(proposal[0])
    failures: list[str] = []
    fields = set(PublishedProposal.model_fields)
    if fields != {"now", "proposed", "why", "definition_change"}:
        failures.append(f"the model's fields are {sorted(fields)}, expected the four")
    model = PublishedProposal.model_json_schema().get("properties", {})
    for name in ("now", "proposed", "why"):
        model_max = model.get(name, {}).get("maxLength")
        schema_max = _prop(raw, name).get("maxLength")
        if model_max is None or model_max != schema_max:
            failures.append(
                f"{name}: the model's max_length is {model_max}, "
                f"the schema's maxLength {schema_max}"
            )
    model_pattern = model.get("definition_change", {}).get("pattern")
    schema_pattern = _prop(raw, "definition_change").get("pattern")
    if model_pattern is None or model_pattern != schema_pattern:
        failures.append(
            f"the model's definition_change pattern is {model_pattern!r}, "
            f"the schema's is {schema_pattern!r}"
        )
    assert failures == []


# H23 — D8: the list. The parameters are project, cursor and limit, and no tab; a 200 whose body is
# {items, next_cursor}, items an array of $ref to Proposal, next_cursor a $ref to core's PageInfo
# cursor; a 401, a 404 and a 422; no 403.
def test_h23_the_proposal_list_takes_three_parameters_and_pages_by_the_envelope() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    base = reader._base(reader.ROOT, reader.DOMAIN)
    listing = _find(found, "GET", reader.PROPOSALS)
    assert listing is not None, f"premise: the path file holds no GET {reader.PROPOSALS}"
    failures: list[str] = []
    names: set[str] = set()
    for raw_param in listing.get("parameters", []):
        param = reader.deref(raw_param, base)
        if isinstance(param, dict) and isinstance(param.get("name"), str):
            names.add(param["name"])
            if param.get("in") != "query":
                failures.append(f"the list's {param['name']} is not a query parameter")
    if names != {"project", "cursor", "limit"}:
        failures.append(
            f"the list's parameters are {sorted(names)}, expected project, cursor, limit"
        )
    proposal = _proposal_file(reader.ROOT)
    core = _at(reader.ROOT, reader.CORE).resolve()
    located = _schema_at(listing, "200", reader.ROOT, reader.DOMAIN)
    if located is None:
        failures.append("GET /proposals documents no 200 body schema")
    else:
        envelope, file = located
        raw = _raw(envelope)
        if set(raw) != {"items", "next_cursor"}:
            failures.append(f"the list's body holds {sorted(raw)}, expected items and next_cursor")
        items = _prop(raw, "items")
        if items.get("type") != "array":
            failures.append("the list's items is not an array")
        if not _refers(items.get("items"), file, proposal, "/Proposal"):
            failures.append("the list's items are not a $ref to Proposal")
        if not _refers(_prop(raw, "next_cursor"), file, core, "/PageInfo/properties/next_cursor"):
            failures.append("the list's next_cursor is not a $ref to core's PageInfo cursor")
    _documented(listing, "GET /proposals", ("401", "404", "422"), failures)
    if response(listing, "403", reader.ROOT, reader.DOMAIN) is not None:
        failures.append("GET /proposals documents a 403, and its permission is every role's allow")
    assert failures == []


# H24 — D10: measure. No requestBody; a REQUIRED Idempotency-Key; a 200 by $ref to Proposal; a 403
# admitting exactly scope_missing and csrf_rejected, open; a 409 admitting exactly proposal_closed
# and idempotency_mismatch, open; a 401, a 404 and a 422.
def test_h24_measure_takes_the_key_and_answers_its_200_403_409_and_no_body() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    base = reader._base(reader.ROOT, reader.DOMAIN)
    label = f"POST {reader.MEASURE_PATH}"
    operation = _find(found, "POST", reader.MEASURE_PATH)
    assert operation is not None, f"premise: the path file holds no {label}"
    proposal = _proposal_file(reader.ROOT)
    failures: list[str] = []
    _no_body(operation, label, failures)
    _idempotency(operation, base, label, failures, taken=True)
    _ok_proposal(operation, label, proposal, failures)
    _codes(operation, label, "403", {"scope_missing", "csrf_rejected"}, failures)
    _codes(operation, label, "409", {"proposal_closed", "idempotency_mismatch"}, failures)
    _documented(operation, label, ("401", "404", "422"), failures)
    assert failures == []


# H25 — D11: apply. No requestBody; x-kroker-principal person; a REQUIRED Idempotency-Key; a 200 by
# $ref to Proposal; a 403 admitting exactly not_a_person, automation_context, scope_missing and
# csrf_rejected, open; a 409 admitting exactly proposal_not_measured, proposal_closed and
# idempotency_mismatch, open; a 401, a 404 and a 422.
def test_h25_apply_takes_the_key_and_answers_its_200_403_409_and_no_body() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    base = reader._base(reader.ROOT, reader.DOMAIN)
    label = f"POST {reader.APPLY_PATH}"
    operation = _find(found, "POST", reader.APPLY_PATH)
    assert operation is not None, f"premise: the path file holds no {label}"
    proposal = _proposal_file(reader.ROOT)
    failures: list[str] = []
    _no_body(operation, label, failures)
    _person(operation, label, failures)
    _idempotency(operation, base, label, failures, taken=True)
    _ok_proposal(operation, label, proposal, failures)
    _codes(
        operation,
        label,
        "403",
        {"not_a_person", "automation_context", "scope_missing", "csrf_rejected"},
        failures,
    )
    _codes(
        operation,
        label,
        "409",
        {"proposal_not_measured", "proposal_closed", "idempotency_mismatch"},
        failures,
    )
    _documented(operation, label, ("401", "404", "422"), failures)
    assert failures == []


# H26 — D12: dismiss. No requestBody; x-kroker-principal person; NO Idempotency-Key; a 200 by $ref
# to Proposal; a 403 admitting exactly the four of apply, open; a 409 admitting exactly
# proposal_closed, open; a 401, a 404 and a 422.
def test_h26_dismiss_takes_no_key_and_answers_its_200_403_409_and_no_body() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    base = reader._base(reader.ROOT, reader.DOMAIN)
    label = f"POST {reader.DISMISS_PATH}"
    operation = _find(found, "POST", reader.DISMISS_PATH)
    assert operation is not None, f"premise: the path file holds no {label}"
    proposal = _proposal_file(reader.ROOT)
    failures: list[str] = []
    _no_body(operation, label, failures)
    _person(operation, label, failures)
    _idempotency(operation, base, label, failures, taken=False)
    _ok_proposal(operation, label, proposal, failures)
    _codes(
        operation,
        label,
        "403",
        {"not_a_person", "automation_context", "scope_missing", "csrf_rejected"},
        failures,
    )
    _codes(operation, label, "409", {"proposal_closed"}, failures)
    _documented(operation, label, ("401", "404", "422"), failures)
    assert failures == []


# H27 — D7: the examples of the five and every file under the directory. Every response with
# content holds a non-empty examples map of $refs into the directory, each dereferencing to a value;
# every file names a real operation and a case naming one of its responses; every operation has a
# case named ok; every value validates against its response's dereferenced schema; every code of a
# value is of its response's enum. The x-kroker-scenario values over the five's files cover
# AS-DEC-13, AS-DEC-14 and AS-DEC-15 and name no id the spec does not define; the get's examples
# show each of the five states.
def test_h27_the_proposal_examples_are_referenced_valid_and_cover_the_scenarios_and_states() -> (
    None
):
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    ops: dict[str, dict[str, Any]] = {str(op.get("operationId")): op for _, _, op in found}
    routes = {str(op.get("operationId")): route for _, route, op in found}
    directory = _at(reader.ROOT, reader.EXAMPLES).resolve()
    files = reader._example_files(reader.ROOT, reader.DOMAIN)
    failures: list[str] = []
    if not files:
        failures.append("the examples directory holds no file")
    for method, route, declared in found:
        if not route.startswith(reader.PROPOSALS):
            continue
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
    scenarios: set[str] = set()
    states: set[str] = set()
    for path in files:
        rel = _rel(path)
        operation_id, case = _split_name(path)
        named = ops.get(operation_id)
        if named is None:
            failures.append(f"{rel} names no operation of the domain")
            continue
        example = load(path)
        if routes[operation_id].startswith(reader.PROPOSALS):
            scenario = example.get("x-kroker-scenario")
            if isinstance(scenario, str):
                scenarios.add(scenario)
            value = example.get("value")
            if operation_id == "decisions_getProposal" and isinstance(value, dict):
                if isinstance(value.get("state"), str):
                    states.add(value["state"])
        expected = _case_status(case, named)
        if expected is None:
            failures.append(f"{rel}: its case {case!r} names no declared response")
            continue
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
    for scenario in PROPOSAL_SCENARIOS:
        if scenario not in scenarios:
            failures.append(f"no proposal example names {scenario}")
    for scenario in sorted(scenarios - reader.spec_scenarios(reader.ROOT)):
        failures.append(f"{scenario} is named by a proposal example and defined by no spec")
    for state in sorted(PROPOSAL_STATES - states):
        failures.append(f"no get's example shows the state {state}")
    assert failures == []


# H28 — D6: the content classes, the enums and the registry, over the five and the new schemas.
# Every free-text string declares B, C or D and none declares A; every enum declares x-open-enum,
# a boolean; Principal, ProjectRef and PageInfo's cursor are reached by $ref, and no new schema
# restates their fields; proposal_not_measured and proposal_closed are members of core's
# ProblemCode enum.
def test_h28_the_proposal_content_classes_and_the_registry_hold() -> None:
    found = reader._counted(reader.ROOT, reader.DOMAIN)
    path_file = reader._base(reader.ROOT, reader.DOMAIN).resolve()
    core = _at(reader.ROOT, reader.CORE).resolve()
    core_document = load(core)
    failures: list[str] = []
    documents: list[tuple[Path, Any]] = []
    for name in PROPOSAL_NEW:
        path = reader.named_schema(reader.ROOT, name=name)
        if not path.is_file():
            failures.append(f"{_rel(path)} is absent: the schema {name} is T049's to write")
            continue
        documents.append((path.resolve(), load(path)))
    nodes: list[tuple[Path, str, dict[str, Any]]] = []
    reached: set[tuple[Path, str]] = set()
    for method, route, op in found:
        if route.startswith(reader.PROPOSALS):
            nodes.extend(reader._walk(op, path_file, f"{method} {route}"))
            reader._reached(op, path_file, reached)
    for file, document in documents:
        nodes.extend(reader._walk(document, file, ""))
        reader._reached(document, file, reached)
    for file, pointer, node in nodes:
        where = f"{_rel(file)}{pointer}"
        if free_text(node) and node.get(CONTENT) not in reader.CLASSES:
            failures.append(f"{where} is free text declaring {node.get(CONTENT)!r}, not B, C or D")
        if node.get(CONTENT) == "A":
            failures.append(f"{where} declares class A, which the control plane never holds")
        if "enum" in node and not isinstance(node.get("x-open-enum"), bool):
            failures.append(f"{where} is an enum that declares no x-open-enum")
        props = node.get("properties")
        if isinstance(props, dict):
            for keys in (
                set(_raw(core_document.get("Principal", {}))),
                set(_raw(core_document.get("ProjectRef", {}))),
            ):
                if keys and keys <= set(props):
                    for name in sorted(keys):
                        if not _is_ref(props[name]):
                            failures.append(f"{where} restates core's field {name} inline")
            if "next_cursor" in props and not _is_ref(props["next_cursor"]):
                failures.append(f"{where} restates PageInfo's next_cursor inline")
    for pointer in ("/Principal", "/ProjectRef", "/PageInfo/properties/next_cursor"):
        if (core, pointer) not in reached:
            failures.append(f"the proposals do not reach core.yaml#{pointer} by $ref")
    registered = _names(core_document.get("ProblemCode", {}).get("enum"))
    for code in ("proposal_not_measured", "proposal_closed"):
        if code not in registered:
            failures.append(f"{code} is not a member of core's ProblemCode enum")
    assert failures == []
