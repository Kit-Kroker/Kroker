"""The control plane's work domain, the actions: the rows H16 to H26 of T051's Part D
(`.workspace/tmp/2026-12-01-p7-T051-contract.md`) on the five action operations of
`api/control-plane/paths/work.yaml` (steer, cancel) and `work-tasks.yaml` (pull, push, release),
their schemas and their
examples. The reader is `tests/contracts/test_work.py`, taken by name; the rows that read the
operations open on its premise `len(operations(root, "work")) == 11`. A row reads the tree and
writes nothing; a file the tree does not hold is a failure by an assertion naming it.
"""

import ast
import json
import re
from pathlib import Path
from typing import Any

import jsonschema

from sdlc.contracts import queries, signals
from tests.contracts.test_work import (
    ACTION_PATHS,
    CARD,
    CLASSES,
    CORE,
    COUNT,
    DOMAIN,
    EXAMPLES,
    MARKER,
    OPENAPI,
    OPERATION_ID,
    ROOT,
    _at,
    _base,
    _body_node,
    _code_values,
    _counted,
    _dicts,
    _example_files,
    _find,
    _follow,
    _header,
    _inline,
    _media,
    _merged,
    _named,
    _nullable,
    _ops_by_id,
    _pair_refers,
    _parameters,
    _prop,
    _props,
    _raw_props,
    _refers,
    _rel,
    _responses,
    _schema_at,
    _target_of,
    _wrapped,
    code_property,
    free_text,
    inventory_rows,
    load,
    operations,
    oracle_names,
    path_items,
    response,
    spec_scenarios,
    task_scenarios,
)

STEER = "/runs/{run_id}/steer"
CANCEL = "/runs/{run_id}/cancel"
PULL = "/runs/{run_id}/tasks/{task_id}/pull"
PUSH = "/runs/{run_id}/tasks/{task_id}/push"
RELEASE = "/runs/{run_id}/tasks/{task_id}/release"
NEW_SCHEMAS = (
    "SteerRequest",
    "SteerResult",
    "TaskLock",
    "TaskFencing",
    "Problem403ActionForbidden",
    "Problem409SteerConflict",
    "Problem409CancelConflict",
    "Problem409PullConflict",
    "Problem409PushConflict",
    "Problem409ReleaseConflict",
    "Problem409IdempotencyMismatch",
)
SHARED_PROBLEMS = ("Problem401Unauthenticated", "Problem404NotFound", "Problem422ValidationFailed")
FOUR_403 = frozenset({"not_a_person", "automation_context", "scope_missing", "csrf_rejected"})
THREE = frozenset({"run_not_active", "task_locked", "lock_not_held"})
ENGINE = frozenset({"engine_unavailable"})  # CR-P3-06: the 503 an unreachable engine answers
# CR-P3-15: the 500 an unreadable artifact body answers (the data plane; no work operation
# admits it).
GATEWAY = frozenset({"internal_error"})
HEAD_CODES = frozenset(
    {
        "validation_failed",
        "not_a_person",
        "automation_context",
        "not_in_mapped_role",
        "scope_missing",
        "csrf_rejected",
        "capability_off",
        "decision_stale",
        "card_already_confirmed",
        "idempotency_mismatch",
        "already_member",
        "last_company_owner",
        "proposal_not_measured",
        "proposal_closed",
        "stale_if_match",
        "roster_family_uncovered",
        "quota_wait",
        "unauthenticated",
        "not_found",
        "bootstrap_link_invalid",
        "provider_refused",
    }
)
SIX = frozenset({"AS-RUN-02", "AS-RUN-03", "AS-RUN-05", "AS-RUN-06", "AS-RUN-07", "AS-CLI-01"})


# H16 — D3, D5: each of the five: the operationId's shape for work, one tag (the file's own), a
# summary, a 4xx, a security of its own or the root's; each x-kroker-permission EQUALS its inventory
# row's and is a key of the oracle; the three permissions are declared by T051's operations and by
# no other.
def test_h16_each_action_declares_the_conventions_and_its_inventory_permission() -> None:
    found = _counted(ROOT, DOMAIN)
    root_security = load(_at(ROOT, OPENAPI)).get("security")
    oracle = oracle_names(ROOT)
    inventory = {row["operation_id"]: row for row in inventory_rows(ROOT, DOMAIN)}
    actions = [(method, path, op) for method, path, op in found if path in ACTION_PATHS]
    failures: list[str] = []
    if not actions:
        failures.append("no operation sits at the five action paths")
    for method, path, op in actions:
        label = f"{method} {path}"
        operation_id = op.get("operationId")
        if not (
            isinstance(operation_id, str)
            and operation_id.startswith(f"{DOMAIN}_")
            and OPERATION_ID.match(operation_id)
        ):
            failures.append(f"{label}: operationId {operation_id!r} is not work_<verb><Object>")
        if op.get("tags") != [DOMAIN]:
            failures.append(f"{label}: tags are {op.get('tags')!r}, expected [work]")
        summary = op.get("summary")
        if not (isinstance(summary, str) and summary.strip()):
            failures.append(f"{label}: no summary")
        if not any(status.startswith("4") for status in _responses(op)):
            failures.append(f"{label}: documents no 4xx")
        security = op["security"] if "security" in op else root_security
        if not security:
            failures.append(f"{label}: no security, neither its own nor the root's")
        row = inventory.get(str(operation_id))
        permission = op.get("x-kroker-permission")
        if row is None or permission != row["permission"]:
            failures.append(f"{label}: x-kroker-permission {permission!r} is not its row's")
        if permission not in oracle:
            failures.append(f"{label}: {permission!r} is a key of neither oracle map")
    for name in ("work.steer", "work.cancel", "work.pull"):
        holders = sorted(
            str(op.get("operationId"))
            for _, _, op in found
            if op.get("x-kroker-permission") == name
        )
        ours = sorted(
            str(op.get("operationId"))
            for _, _, op in actions
            if op.get("x-kroker-permission") == name
        )
        if not holders:
            failures.append(f"{name} is declared by no operation")
        if holders != ours:
            failures.append(f"{name} is declared by {holders}, not only by T051's {ours}")
    assert failures == []


# H17 — D4: the marks, read from the operations: each of the five carries
# x-kroker-principal: person; a REQUIRED Idempotency-Key on the steer, the cancel, the pull and the
# push, and none on the release; none of T050's six takes one but the start, whose own key is
# FR-WRK-013's; work_startRun is the only operation carrying x-kroker-starts-work; none of the five
# carries x-kroker-parity, x-kroker-editable, x-kroker-capability or x-kroker-public; none takes
# If-Match or documents a 412.
def test_h17_the_marks_are_the_contracts_and_no_parity_or_start_mark_is_on_an_action() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    if not any(path in ACTION_PATHS for _, path, _ in found):
        failures.append("no operation sits at the five action paths")
    for method, path, op in found:
        label = f"{method} {path}"
        key = _header(op, "Idempotency-Key", base)
        if "x-kroker-starts-work" in op and op.get("operationId") != "work_startRun":
            failures.append(f"{label} carries x-kroker-starts-work")
        if path not in ACTION_PATHS:
            if key is not None and op.get("operationId") != "work_startRun":
                failures.append(f"{label} takes an Idempotency-Key, and T051 adds none to T050's")
            continue
        if op.get("x-kroker-principal") != "person":
            failures.append(f"{label} is not x-kroker-principal: person")
        if path == RELEASE:
            if key is not None:
                failures.append(f"{label} takes an Idempotency-Key; the release's cell is P alone")
        elif key is None or key.get("required") is not True:
            failures.append(f"{label} takes no REQUIRED Idempotency-Key")
        for mark in ("x-kroker-parity", "x-kroker-editable", "x-kroker-capability"):
            if mark in op:
                failures.append(f"{label} carries {mark}")
        if "x-kroker-public" in op:
            failures.append(f"{label} carries x-kroker-public")
        if _header(op, "If-Match", base) is not None or "412" in _responses(op):
            failures.append(f"{label} takes If-Match or documents a 412")
    assert failures == []


# H18 — D8: the steer. x-kroker-principal: person; a requestBody that is SteerRequest: text
# REQUIRED, class B, maxLength 4000, minLength 1; agent optional, class D. A 200 SteerResult: run_id
# by $ref to the card's id, agent nullable class D, delivery a closed enum of delivered and queued,
# recorded_by by $ref to Principal, and no other property: its set of properties is exactly those
# four. A 403 of the four codes, an open enum; two 409s - one of idempotency_mismatch, one of
# run_not_active, as the two alternatives of the one 409 body - open enums; a 401, a 404, a 422,
# and no 429.
def test_h18_the_steer_takes_its_text_and_tells_its_delivery_and_its_refusals() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "POST", STEER)
    if op is None:
        failures.append(f"no POST {STEER} operation")
        assert failures == []
        return
    if op.get("x-kroker-principal") != "person":
        failures.append("the steer is not x-kroker-principal: person")
    request, request_file = _follow(op.get("requestBody"), base)
    media = _media(request)
    written = media[1].get("schema") if media is not None and isinstance(media[1], dict) else None
    if not _named(ROOT, "SteerRequest").is_file():
        failures.append("components/schemas/work/SteerRequest.yaml is not in the tree")
    elif not _refers(
        written, request_file, _named(ROOT, "SteerRequest").resolve(), "/SteerRequest"
    ):
        failures.append("the steer's requestBody is not a $ref to SteerRequest")
    request_body = _wrapped(ROOT, "SteerRequest")
    if request_body is None:
        failures.append("components/schemas/work/SteerRequest.yaml holds no SteerRequest mapping")
    else:
        node, file = request_body
        names = set(_raw_props(node, file))
        required = set(_merged(node, file).get("required", []))
        if names != {"text", "agent"}:
            failures.append(f"SteerRequest holds {sorted(names)}, expected text and agent")
        if "text" not in required:
            failures.append("SteerRequest does not REQUIRE text")
        if "agent" in required:
            failures.append("SteerRequest REQUIRES agent, which is optional")
        text = _inline(_prop(_props(node, file), "text"), file)
        if not (
            text.get(MARKER) == "B" and text.get("maxLength") == 4000 and text.get("minLength") == 1
        ):
            failures.append("SteerRequest's text is not class B, maxLength 4000, minLength 1")
        agent = _inline(_prop(_props(node, file), "agent"), file)
        if agent.get(MARKER) != "D":
            failures.append("SteerRequest's agent is not class D")
    result = _body_node(op, "200", ROOT)
    if result is None:
        failures.append("the steer's 200 documents no body")
    elif not _named(ROOT, "SteerResult").is_file():
        failures.append("components/schemas/work/SteerResult.yaml is not in the tree")
    else:
        written_result, result_file = result
        if not _refers(
            written_result, result_file, _named(ROOT, "SteerResult").resolve(), "/SteerResult"
        ):
            failures.append("the steer's 200 is not a $ref to SteerResult")
        answer = _wrapped(ROOT, "SteerResult")
        if answer is None:
            failures.append("components/schemas/work/SteerResult.yaml holds no SteerResult mapping")
        else:
            node, file = answer
            pairs = _raw_props(node, file)
            props = _props(node, file)
            if not _pair_refers(
                pairs.get("run_id", ({}, file)),
                _named(ROOT, CARD).resolve(),
                "/RunCard/properties/id",
            ):
                failures.append("SteerResult's run_id is not a $ref to the card's id")
            agent = _inline(_prop(props, "agent"), file)
            if not (_nullable(agent) and agent.get(MARKER) == "D"):
                failures.append("SteerResult's agent is not a nullable class-D string")
            delivery = _inline(_prop(props, "delivery"), file)
            if not (
                isinstance(delivery.get("enum"), list)
                and set(delivery["enum"]) == {"delivered", "queued"}
                and delivery.get("x-open-enum") is not True
            ):
                failures.append("SteerResult's delivery is not a closed enum of delivered, queued")
            if not _pair_refers(pairs.get("recorded_by", ({}, file)), CORE, "/Principal"):
                failures.append("SteerResult's recorded_by is not a $ref to Principal")
            found_names = set(pairs)
            if found_names != {"run_id", "agent", "delivery", "recorded_by"}:
                failures.append(
                    f"SteerResult holds {sorted(found_names)}, not exactly run_id, agent, "
                    "delivery and recorded_by"
                )
    forbidden = code_property(op, "403", ROOT)
    if forbidden is None or forbidden[1] != FOUR_403:
        found_codes = sorted(forbidden[1]) if forbidden is not None else "no code"
        failures.append(f"the steer's 403 admits {found_codes}, not the four of D5")
    elif forbidden[0].get("x-open-enum") is not True:
        failures.append("the steer's 403 code is not an open enum")
    conflict = _schema_at(op, "409", ROOT)
    if conflict is None:
        failures.append("the steer documents no 409")
    else:
        schema, file = conflict
        members = schema.get("oneOf")
        if not (isinstance(members, list) and len(members) == 2):
            failures.append("the steer's 409 is not two alternatives")
        else:
            admitted = {frozenset(_code_values(_inline(member, file))) for member in members}
            if admitted != {frozenset({"idempotency_mismatch"}), frozenset({"run_not_active"})}:
                failures.append(
                    "the steer's two 409s do not admit idempotency_mismatch and run_not_active"
                )
            for member in members:
                code = _prop(_props(_inline(member, file), file), "code")
                if code.get("x-open-enum") is not True:
                    failures.append("a 409 of the steer holds a code that is not an open enum")
    for status in ("401", "404", "422"):
        if response(op, status, ROOT) is None:
            failures.append(f"the steer documents no {status}")
    if "429" in _responses(op):
        failures.append("the steer documents a 429")
    assert failures == []


# H19 — D9: the cancel. No requestBody; a REQUIRED Idempotency-Key; a 200 whose schema $refs Run,
# T050's committed union, no copy; a 403 of the four codes; two 409s - idempotency_mismatch and
# run_not_active; a 401; a 404; a 422; and no cancelled token minted in any enum of this task's
# documents.
def test_h19_the_cancel_takes_no_body_and_answers_the_run_whole() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "POST", CANCEL)
    if op is None:
        failures.append(f"no POST {CANCEL} operation")
        assert failures == []
        return
    if "requestBody" in op:
        failures.append("the cancel takes a requestBody")
    key = _header(op, "Idempotency-Key", base)
    if key is None or key.get("required") is not True:
        failures.append("the cancel takes no REQUIRED Idempotency-Key")
    answer = _body_node(op, "200", ROOT)
    if answer is None:
        failures.append("the cancel's 200 documents no body")
    elif not _named(ROOT, "Run").is_file():
        failures.append("components/schemas/work/Run.yaml is not in the tree")
    else:
        written, written_file = answer
        if not _refers(written, written_file, _named(ROOT, "Run").resolve(), "/Run"):
            failures.append("the cancel's 200 is not a $ref to Run")
    forbidden = code_property(op, "403", ROOT)
    if forbidden is None or forbidden[1] != FOUR_403:
        failures.append("the cancel's 403 does not admit the four codes of D5")
    conflict = _schema_at(op, "409", ROOT)
    if conflict is None:
        failures.append("the cancel documents no 409")
    else:
        schema, file = conflict
        members = schema.get("oneOf")
        if not (isinstance(members, list) and len(members) == 2):
            failures.append("the cancel's 409 is not two alternatives")
        else:
            admitted = {frozenset(_code_values(_inline(member, file))) for member in members}
            if admitted != {frozenset({"idempotency_mismatch"}), frozenset({"run_not_active"})}:
                failures.append(
                    "the cancel's two 409s do not admit idempotency_mismatch and run_not_active"
                )
    for status in ("401", "404", "422"):
        if response(op, status, ROOT) is None:
            failures.append(f"the cancel documents no {status}")
    scanned = [("the cancel", op)]
    for name in NEW_SCHEMAS:
        wrapped = _wrapped(ROOT, name)
        if wrapped is not None:
            scanned.append((name, wrapped[0]))
    for label, document in scanned:
        for pointer, node in _dicts(document, ""):
            if isinstance(node.get("enum"), list) and "cancelled" in node["enum"]:
                failures.append(f"{label}{pointer} mints a cancelled token")
    assert failures == []


# H20 — D10: the pull. No requestBody; a REQUIRED Idempotency-Key; the path parameters run_id and
# task_id, each by $ref to RunCard/properties/id; a 200 TaskLock holding exactly run_id, task_id,
# locked, holder, fencing, expires_at and branch - holder by $ref to Principal, fencing and branch
# class D, expires_at a date-time; a 403 of the four codes; two 409s - idempotency_mismatch and
# task_locked; a 401; a 404; a 422.
def test_h20_the_pull_takes_no_body_and_answers_the_task_lock() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "POST", PULL)
    if op is None:
        failures.append(f"no POST {PULL} operation")
        assert failures == []
        return
    if "requestBody" in op:
        failures.append("the pull takes a requestBody")
    key = _header(op, "Idempotency-Key", base)
    if key is None or key.get("required") is not True:
        failures.append("the pull takes no REQUIRED Idempotency-Key")
    card = _named(ROOT, CARD).resolve()
    seen: set[str] = set()
    for node, file in _parameters(op, base):
        if node.get("in") == "path" and node.get("name") in ("run_id", "task_id"):
            seen.add(str(node.get("name")))
            if not _refers(node.get("schema"), file, card, "/RunCard/properties/id"):
                failures.append(
                    f"the pull's path parameter {node.get('name')} is not a $ref to the id"
                )
    if seen != {"run_id", "task_id"}:
        failures.append(f"the pull's path parameters are {sorted(seen)}, not run_id and task_id")
    if not _named(ROOT, "TaskLock").is_file():
        failures.append("components/schemas/work/TaskLock.yaml is not in the tree")
    else:
        lock = _wrapped(ROOT, "TaskLock")
        answer = _body_node(op, "200", ROOT)
        if answer is not None:
            written, written_file = answer
            if not _refers(written, written_file, _named(ROOT, "TaskLock").resolve(), "/TaskLock"):
                failures.append("the pull's 200 is not a $ref to TaskLock")
        if lock is None:
            failures.append("components/schemas/work/TaskLock.yaml holds no TaskLock mapping")
        else:
            node, file = lock
            pairs = _raw_props(node, file)
            props = _props(node, file)
            names = set(pairs)
            if names != {
                "run_id",
                "task_id",
                "locked",
                "holder",
                "fencing",
                "expires_at",
                "branch",
            }:
                failures.append(f"TaskLock holds {sorted(names)}, not the seven of D10")

            # holder: a bare $ref to Principal (no sibling type), or the one non-null branch of an
            # anyOf or a oneOf of exactly two whose other branch is type null (ruling 0052).
            def holder_refers(pair: tuple[Any, Path]) -> bool:
                node, holder_file = pair
                if not isinstance(node, dict):
                    return False
                joined = [key for key in ("anyOf", "oneOf") if key in node]
                if not joined:
                    return "type" not in node and _pair_refers(pair, CORE, "/Principal")
                members = node[joined[0]] if len(joined) == 1 else None
                if not (isinstance(members, list) and len(members) == 2):
                    return False
                nulls = [member for member in members if member == {"type": "null"}]
                refs = [member for member in members if member != {"type": "null"}]
                return (
                    len(nulls) == 1
                    and len(refs) == 1
                    and _refers(refs[0], holder_file, CORE, "/Principal")
                )

            if not holder_refers(pairs.get("holder", ({}, file))):
                failures.append("TaskLock's holder is not a $ref to Principal")
            for name in ("fencing", "branch"):
                if _inline(_prop(props, name), file).get(MARKER) != "D":
                    failures.append(f"TaskLock's {name} is not class D")
            if _inline(_prop(props, "expires_at"), file).get("format") != "date-time":
                failures.append("TaskLock's expires_at is not a date-time")
    forbidden = code_property(op, "403", ROOT)
    if forbidden is None or forbidden[1] != FOUR_403:
        failures.append("the pull's 403 does not admit the four codes of D5")
    conflict = _schema_at(op, "409", ROOT)
    if conflict is None:
        failures.append("the pull documents no 409")
    else:
        schema, file = conflict
        members = schema.get("oneOf")
        if not (isinstance(members, list) and len(members) == 2):
            failures.append("the pull's 409 is not two alternatives")
        else:
            admitted = {frozenset(_code_values(_inline(member, file))) for member in members}
            if admitted != {frozenset({"idempotency_mismatch"}), frozenset({"task_locked"})}:
                failures.append(
                    "the pull's two 409s do not admit idempotency_mismatch and task_locked"
                )
    for status in ("401", "404", "422"):
        if response(op, status, ROOT) is None:
            failures.append(f"the pull documents no {status}")
    assert failures == []


# H21 — D11, D12: the push and the release take one body, TaskFencing, $ref'd by both: fencing
# REQUIRED, class D, no other property. The push takes a REQUIRED Idempotency-Key and two 409s
# (idempotency_mismatch, lock_not_held); the release takes no Idempotency-Key and one 409
# (lock_not_held). Each answers a 200 TaskLock, the same schema as the pull's; each documents a 403
# of the four codes, a 401, a 404 and a 422.
def test_h21_the_push_and_the_release_take_the_fencing_value_and_answer_the_lock() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    push = _find(found, "POST", PUSH)
    release = _find(found, "POST", RELEASE)
    pull = _find(found, "POST", PULL)
    if push is None or release is None or pull is None:
        failures.append("the pull, the push or the release is not at its path")
        assert failures == []
        return
    if not _named(ROOT, "TaskFencing").is_file():
        failures.append("components/schemas/work/TaskFencing.yaml is not in the tree")
    else:
        fencing_file = _named(ROOT, "TaskFencing").resolve()
        for label, op in (("push", push), ("release", release)):
            request, request_file = _follow(op.get("requestBody"), base)
            media = _media(request)
            written = (
                media[1].get("schema") if media is not None and isinstance(media[1], dict) else None
            )
            if not _refers(written, request_file, fencing_file, "/TaskFencing"):
                failures.append(f"the {label}'s requestBody is not a $ref to TaskFencing")
        body = _wrapped(ROOT, "TaskFencing")
        if body is None:
            failures.append("components/schemas/work/TaskFencing.yaml holds no TaskFencing mapping")
        else:
            node, file = body
            if set(_raw_props(node, file)) != {"fencing"}:
                failures.append("TaskFencing holds properties beyond fencing")
            if "fencing" not in set(_merged(node, file).get("required", [])):
                failures.append("TaskFencing does not REQUIRE fencing")
            if _inline(_prop(_props(node, file), "fencing"), file).get(MARKER) != "D":
                failures.append("TaskFencing's fencing is not class D")
    pull_answer = _body_node(pull, "200", ROOT)
    for label, op in (("push", push), ("release", release)):
        answer = _body_node(op, "200", ROOT)
        if answer is None or pull_answer is None or answer[0] != pull_answer[0]:
            failures.append(f"the {label}'s 200 is not the pull's TaskLock schema")
        forbidden = code_property(op, "403", ROOT)
        if forbidden is None or forbidden[1] != FOUR_403:
            failures.append(f"the {label}'s 403 does not admit the four codes of D5")
        for status in ("401", "404", "422"):
            if response(op, status, ROOT) is None:
                failures.append(f"the {label} documents no {status}")
    key = _header(push, "Idempotency-Key", base)
    if key is None or key.get("required") is not True:
        failures.append("the push takes no REQUIRED Idempotency-Key")
    conflict = _schema_at(push, "409", ROOT)
    if conflict is None:
        failures.append("the push documents no 409")
    else:
        schema, file = conflict
        members = schema.get("oneOf")
        if not (isinstance(members, list) and len(members) == 2):
            failures.append("the push's 409 is not two alternatives")
        else:
            admitted = {frozenset(_code_values(_inline(member, file))) for member in members}
            if admitted != {frozenset({"idempotency_mismatch"}), frozenset({"lock_not_held"})}:
                failures.append(
                    "the push's two 409s do not admit idempotency_mismatch and lock_not_held"
                )
    if _header(release, "Idempotency-Key", base) is not None:
        failures.append("the release takes an Idempotency-Key; its cell is P alone")
    released = _schema_at(release, "409", ROOT)
    if released is None:
        failures.append("the release documents no 409")
    else:
        schema, file = released
        if _code_values(_inline(schema, file)) != {"lock_not_held"}:
            failures.append("the release's 409 does not admit lock_not_held alone")
    assert failures == []


# H22 — D7: the examples. Every response of the five with content spells a non-empty examples map
# of $refs into the work examples directory, each dereferencing to a value; every file there names
# a real operation and a declared response; each of the five has a case named ok; every value
# validates against its response's schema; every code in a value is of its response's enum; the
# x-kroker-scenario values of the five's files COVER the task line's six and name only the spec's;
# the pull's ok shows locked true, a holder and a date-time expiry; the steer's two cases show
# delivered and queued, one each. The cases ok and the five of T050's D7 (chat-ok, swarm-ok,
# needs-you-swarm-ok, table-ok, billing-linear-chain-ok) name the single 2xx, as H13 reads them.
def test_h22_the_examples_are_referenced_valid_and_cover_the_six_scenarios() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    ops = _ops_by_id(found)
    action_ids = {
        row["operation_id"] for row in inventory_rows(ROOT, DOMAIN) if row["path"] in ACTION_PATHS
    }
    if len(action_ids) != 5:
        failures.append(f"the inventory's action rows name {len(action_ids)} operations, not five")
    examples_dir = _at(ROOT, EXAMPLES).resolve()
    walked = 0
    for method, path, op in found:
        if path not in ACTION_PATHS:
            continue
        for status, spelled in _responses(op).items():
            if not (isinstance(spelled, dict) and "content" in spelled):
                continue
            walked += 1
            content = spelled["content"]
            if not isinstance(content, dict) or not content:
                failures.append(
                    f"{method} {path} {status}: content is not a mapping of media types"
                )
                continue
            for mtype, media in content.items():
                examples = media.get("examples") if isinstance(media, dict) else None
                if not isinstance(examples, dict) or not examples:
                    failures.append(f"{method} {path} {status} {mtype} holds no examples map")
                    continue
                for name, example in examples.items():
                    ref = example.get("$ref") if isinstance(example, dict) else None
                    if not isinstance(ref, str):
                        failures.append(f"{method} {path} {status} example {name} is not a $ref")
                        continue
                    target, _ = _target_of(ref, base)
                    if target.parent != examples_dir or not target.is_file():
                        failures.append(
                            f"{method} {path} {status} example {name} names no work file"
                        )
                    elif load(target).get("value") is None:
                        failures.append(f"{method} {path} {status} example {name} holds no value")
    if walked == 0:
        failures.append("no response of the five action paths carries content")
    files = _example_files(ROOT)
    if not files:
        failures.append(f"{_rel(_at(ROOT, EXAMPLES))} holds no example file")
    covered: set[str] = set()
    for file in files:
        op_id, _, case = file.name.removesuffix(".yaml").partition(".")
        if op_id not in ops:
            failures.append(f"{file.name} names no operation of the eleven")
            continue
        _, _, op = ops[op_id]
        document = load(file)
        scenario = document.get("x-kroker-scenario")
        if op_id in action_ids and isinstance(scenario, str):
            covered.add(scenario)
            if scenario not in spec_scenarios(ROOT):
                failures.append(f"{file.name}: x-kroker-scenario {scenario} is not a spec scenario")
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
        value = document.get("value")
        if value is None:
            failures.append(f"{file.name} holds no value")
            continue
        found_schema = _schema_at(op, status, ROOT)
        if found_schema is None:
            failures.append(f"{file.name}: response {status} documents no body schema")
            continue
        validator = jsonschema.Draft202012Validator(_inline(*found_schema))
        for error in validator.iter_errors(value):
            failures.append(f"{file.name} is not valid: {error.message}")
            break
        if isinstance(value, dict) and "code" in value:
            found_code = code_property(op, status, ROOT)
            if found_code is None or value["code"] not in found_code[1]:
                failures.append(f"{file.name}: code {value['code']!r} is not of {status}'s enum")
    for op_id in sorted(action_ids):
        if not (_at(ROOT, EXAMPLES) / f"{op_id}.ok.yaml").is_file():
            failures.append(f"{op_id} has no case named ok")
    if task_scenarios(ROOT, "051") != SIX:
        failures.append(f"the task line names {sorted(task_scenarios(ROOT, '051'))}, not the six")
    for scenario in sorted(SIX - covered):
        failures.append(f"no example of the five carries the scenario {scenario}")
    pull_file = _at(ROOT, EXAMPLES) / "work_pullTask.ok.yaml"
    if not pull_file.is_file():
        failures.append("work_pullTask.ok.yaml is not in the examples")
    else:
        pull_value = load(pull_file).get("value")
        if not isinstance(pull_value, dict):
            failures.append("the pull's ok holds no mapping value")
        else:
            if pull_value.get("locked") is not True:
                failures.append("the pull's ok does not show locked: true")
            if "holder" not in pull_value:
                failures.append("the pull's ok shows no holder")
            expires = pull_value.get("expires_at")
            if not (
                isinstance(expires, str) and re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", expires)
            ):
                failures.append("the pull's ok shows no date-time expires_at")
    steer_ok = _at(ROOT, EXAMPLES) / "work_steerRun.ok.yaml"
    steer_queued = _at(ROOT, EXAMPLES) / "work_steerRun.queued-200.yaml"
    for path_file, expected in ((steer_ok, "delivered"), (steer_queued, "queued")):
        if not path_file.is_file():
            failures.append(f"{path_file.name} is not in the examples")
        elif (
            not isinstance(load(path_file).get("value"), dict)
            or load(path_file)["value"].get("delivery") != expected
        ):
            failures.append(f"{path_file.name} does not show delivery {expected}")
    assert failures == []


# H23 — D6: the content classes, the shared schemas and the registry. Every free-text string under
# the five operations and the eleven new schemas declares B, C or D, none A; every enum declares a
# boolean x-open-enum; Principal, the card's id, T050's Run and the three shared problem schemas
# are $ref'd; no new schema restates Principal's fields; core's ProblemCode EQUALS the twenty-one
# it held at HEAD e8a7c5a588 plus exactly run_not_active, task_locked and lock_not_held, the three
# in the description's 409 list too; each of the three is a member of no response but its own.
def test_h23_the_content_classes_the_shared_schemas_and_the_registry_hold() -> None:
    found = _counted(ROOT, DOMAIN)
    base = _base(ROOT)
    failures: list[str] = []
    actions = [(f"{method} {path}", op, base) for method, path, op in found if path in ACTION_PATHS]
    if not actions:
        failures.append("no operation sits at the five action paths")
    new_documents: list[tuple[str, Any, Path]] = []
    for name in NEW_SCHEMAS:
        wrapped = _wrapped(ROOT, name)
        if wrapped is None:
            failures.append(f"components/schemas/work/{name}.yaml holds no {name} mapping")
        else:
            new_documents.append((name, wrapped[0], wrapped[1]))
    for label, document, _ in [*actions, *new_documents]:
        for pointer, node in _dicts(document, ""):
            where = f"{label}{pointer}"
            if free_text(node) and node.get(MARKER) not in CLASSES:
                failures.append(f"{where} is free text and declares {node.get(MARKER)!r}")
            if "enum" in node and not isinstance(node.get("x-open-enum"), bool):
                failures.append(f"{where} is an enum and declares no boolean x-open-enum")
    targets: set[tuple[Path, str]] = set()
    for _, document, file in [*actions, *new_documents]:
        for _, node in _dicts(document, ""):
            ref = node.get("$ref")
            if isinstance(ref, str):
                targets.add(_target_of(ref, file))
    expected_refs = [
        (CORE, "/Principal"),
        (_named(ROOT, CARD).resolve(), "/RunCard/properties/id"),
        (_named(ROOT, "Run").resolve(), "/Run"),
        *[(_named(ROOT, name).resolve(), f"/{name}") for name in SHARED_PROBLEMS],
    ]
    for target, pointer in expected_refs:
        if (target, pointer) not in targets:
            failures.append(f"nothing $refs {_rel(target)}{pointer}")
    principal = load(CORE).get("Principal")
    principal_keys = set(_props(principal, CORE)) if isinstance(principal, dict) else set()
    for name, document, _ in new_documents:
        for pointer, node in _dicts(document, ""):
            props = node.get("properties")
            if principal_keys and isinstance(props, dict) and principal_keys <= set(props):
                failures.append(f"{name}{pointer} restates Principal's fields")
    registry = load(CORE).get("ProblemCode")
    if not isinstance(registry, dict):
        failures.append("core.yaml holds no ProblemCode")
    else:
        codes = list(registry.get("enum", []))
        if set(codes) != HEAD_CODES | THREE | ENGINE | GATEWAY or len(codes) != 26:
            drift = sorted(set(codes) ^ (HEAD_CODES | THREE | ENGINE | GATEWAY))
            failures.append(
                f"ProblemCode differs from the 21, three, engine and gateway by {drift}"
            )
        description = str(registry.get("description", ""))
        if "409:" not in description:
            failures.append("ProblemCode's description holds no 409 list")
        else:
            block = description.split("409:", 1)[1].split("412:", 1)[0]
            for code in sorted(THREE):
                if code not in block:
                    failures.append(f"ProblemCode's 409 list omits {code}")
    owners: dict[str, set[str]] = {code: set() for code in THREE}
    for _, _, op in found:
        for status in _responses(op):
            schema = _schema_at(op, status, ROOT)
            if schema is None:
                continue
            for code in _code_values(_inline(*schema)):
                if code in THREE:
                    owners[code].add(f"{op.get('operationId')} {status}")
    expected_owners = {
        "run_not_active": {"work_steerRun 409", "work_cancelRun 409"},
        "task_locked": {"work_pullTask 409"},
        "lock_not_held": {"work_pushTask 409", "work_releaseTask 409"},
    }
    for code in sorted(THREE):
        if owners[code] != expected_owners[code]:
            failures.append(f"{code} is admitted by {sorted(owners[code])}, not its own")
    assert failures == []


# H24 — D10, D11: the frozen models, read from Python. sdlc.contracts.signals' Steer has the
# field text; PullTask and ReleaseTask are exported by signals; queries' task row carries
# lease_expires_at, which the lock's expires_at is named after by record. No model is retyped here.
def test_h24_the_action_models_are_the_frozen_ones() -> None:
    failures: list[str] = []
    if "text" not in signals.Steer.model_fields:
        failures.append("signals.Steer has no field text")
    for name in ("PullTask", "ReleaseTask"):
        if name not in signals.__all__:
            failures.append(f"signals does not export {name}")
    if "lease_expires_at" not in queries.TaskState.model_fields:
        failures.append("queries' task row carries no lease_expires_at")
    assert failures == []


# H25 — D13: the premises and the reader. The rows of test_work.py open on
# len(operations(root, "work")) == 11 with COUNT 11; ACTION_PATHS EQUALS the path file's keys after
# RUN_PATHS, read not typed, and the five action paths are them; this file takes its reader by name
# from tests.contracts.test_work and defines no reader of its own; no helper module stands beside
# the four work files.
def test_h25_the_premises_and_the_reader_are_taken_by_name() -> None:
    failures: list[str] = []
    count = len(operations(ROOT, DOMAIN))
    if count != 11:
        failures.append(f"the work path file holds {count} operations, not eleven")
    if COUNT != 11:
        failures.append(f"test_work.py's COUNT is {COUNT}, not eleven")
    keys = tuple(str(key) for key in path_items(ROOT))
    if ACTION_PATHS != keys[5:]:
        failures.append("ACTION_PATHS is not the path file's keys after RUN_PATHS")
    if set(ACTION_PATHS) != {STEER, CANCEL, PULL, PUSH, RELEASE}:
        failures.append(f"ACTION_PATHS is {sorted(ACTION_PATHS)}, not the five action paths")
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    taken = [
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "tests.contracts.test_work"
        for alias in node.names
    ]
    if not taken:
        failures.append("this file takes no name from tests.contracts.test_work")
    readers = [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("test_")
    ]
    if readers:
        failures.append(f"this file defines {readers}, which are not test rows")
    contracts = ROOT / "tests" / "contracts"
    stray = sorted(
        path.name
        for path in contracts.iterdir()
        if "work" in path.name and not path.name.startswith("test_")
    )
    if stray:
        failures.append(f"helper files stand beside the work files: {stray}")
    assert failures == []


# H26 — G6: test_work.py, test_work_chaos.py and this file each under 1000 lines; the repository's
# .file-size-baseline.json names none of them.
def test_h26_every_seat_file_holds_under_the_ceiling() -> None:
    failures: list[str] = []
    names = (
        "tests/contracts/test_work.py",
        "tests/contracts/test_work_chaos.py",
        "tests/contracts/test_work_actions.py",
    )
    baseline_path = ROOT / ".file-size-baseline.json"
    if not baseline_path.is_file():
        failures.append(".file-size-baseline.json is not in the tree")
    baseline = (
        json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.is_file() else {}
    )
    for name in names:
        path = ROOT / name
        if not path.is_file():
            failures.append(f"{name} is not in the tree")
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines >= 1000:
            failures.append(f"{name} holds {lines} lines, at or over the ceiling of 1000")
        if name in baseline:
            failures.append(f"{name} is named by .file-size-baseline.json")
    assert failures == []
