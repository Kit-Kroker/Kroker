"""The control plane's chat documents against the contract's rules (T052): the rows H05 to H15 of
`.workspace/tmp/2026-12-03-p7-T052-contract.md`, Part D, on the path file
`api/control-plane/paths/chat.yaml`, its schemas under `api/control-plane/components/schemas/chat/`
and its examples under `api/examples/control-plane/chat/`. They hold the thread (D8 to D11), the
messages (D12, D13), the participants (D16), the card's shape (D14, D15) and the problem schemas
(D6). They take the reader of `test_chat.py` by name. The rows that need the operations open on the
premise `len(operations(root, "chat")) == 10`; on today's tree they fail on it, and the rows that
read a schema the tree does not hold fail by an assertion naming it.
"""

from pathlib import Path
from typing import Any

from tests.contracts.test_chat import (
    CORE,
    MARKER,
    PROJECT,
    ROOT,
    RUN_CARD,
    _base,
    _body_node,
    _closed_enum,
    _counted,
    _find,
    _header,
    _merged,
    _named,
    _nullable,
    _open_enum,
    _pair_refers,
    _parameters,
    _prop,
    _props,
    _raw_props,
    _refers,
    _response_at,
    _responses,
    _target_of,
    _wrapped,
    code_property,
    nullable_ref,
    request_schema,
    request_written,
)

THREAD_FIELDS = frozenset(
    {
        "id",
        "project_id",
        "title",
        "visibility",
        "pinned",
        "participants",
        "run_id",
        "created_at",
        "last_message_at",
    }
)
VISIBILITY = frozenset({"project", "participants_only"})
MESSAGE_KINDS = frozenset({"person", "kroker", "agent", "system", "card"})
CARD_KINDS = frozenset(
    {
        "queue_work",
        "create_graph",
        "save_version",
        "approve_deny_tool",
        "apply_proposal",
        "navigate",
    }
)
CARD_STATES = frozenset({"proposed", "confirmed", "cancelled"})
NINE_PROBLEMS = frozenset(
    {
        "Problem401Unauthenticated",
        "Problem403PersonOnly",
        "Problem403Forbidden",
        "Problem404NotFound",
        "Problem409IdempotencyMismatch",
        "Problem409CardAlreadyConfirmed",
        "Problem412StaleIfMatch",
        "Problem422ValidationFailed",
        "Problem503EngineUnavailable",
    }
)
TWO_403 = frozenset({"scope_missing", "csrf_rejected"})
CODE_SETS: dict[str, frozenset[str]] = {
    "Problem403PersonOnly": frozenset(
        {"not_a_person", "automation_context", "scope_missing", "csrf_rejected"}
    ),
    "Problem403Forbidden": TWO_403,
    "Problem409CardAlreadyConfirmed": frozenset({"card_already_confirmed"}),
}


def _code_enum(body: dict[str, Any], file: Path) -> set[str] | None:
    """The values of the `code` property's own enum, as written; None when it holds no enum."""
    values = _prop(_props(body, file), "code").get("enum")
    return {str(value) for value in values} if isinstance(values, list) else None


def _pair_is(pairs: dict[str, tuple[Any, Path]], name: str, target: Path, pointer: str) -> bool:
    """Whether the raw property `name` is a `$ref` that names `pointer` in `target`."""
    pair = pairs.get(name)
    return pair is not None and _pair_refers(pair, target, pointer)


def _items_refer(pair: tuple[Any, Path] | None, target: Path, pointer: str) -> bool:
    """Whether a raw array property's `items` is a `$ref` that names `pointer` in `target`."""
    if pair is None or not isinstance(pair[0], dict):
        return False
    return _refers(pair[0].get("items"), pair[1], target, pointer)


def _statuses(op: dict[str, Any]) -> set[str]:
    """The statuses the operation documents, as text."""
    return set(_responses(op))


def _refers_to(root: Path, op: dict[str, Any], status: str, name: str) -> bool:
    """Whether the body at `status` is written as a `$ref` to the chat schema `name`."""
    body = _body_node(op, status, root)
    if body is None:
        return False
    node, file = body
    return _refers(node, file, _named(root, name).resolve(), f"/{name}")


def _codes_at(op: dict[str, Any], status: str) -> set[str] | None:
    """The `code` values the body at `status` admits; None when it documents no body."""
    found = code_property(op, status, ROOT)
    return None if found is None else found[1]


# H05 — D8, D9, D11, D16: Thread carries exactly id, project_id, title, visibility, pinned,
# participants, run_id, created_at and last_message_at; id by $ref to RunCard's id, project_id to
# Project's id; title nullable class B; visibility a CLOSED enum of exactly project and
# participants_only; participants an array of Participant by $ref; run_id and last_message_at
# nullable; no other property.
def test_h05_the_thread_carries_its_nine_properties_refs_enums_and_nullables() -> None:
    failures: list[str] = []
    thread = _wrapped(ROOT, "Thread")
    if thread is None:
        failures.append("components/schemas/chat/Thread.yaml holds no Thread mapping")
        assert failures == []
        return
    body, file = thread
    pairs = _raw_props(body, file)
    if set(pairs) != THREAD_FIELDS:
        failures.append(f"Thread holds {sorted(pairs)}, not exactly the nine of D8")
    if not _pair_is(pairs, "id", RUN_CARD, "/RunCard/properties/id"):
        failures.append("Thread's id is not a $ref to RunCard's id")
    if not _pair_is(pairs, "project_id", PROJECT, "/Project/properties/id"):
        failures.append("Thread's project_id is not a $ref to Project's id")
    props = _props(body, file)
    title = _prop(props, "title")
    if not (_nullable(title) and title.get(MARKER) == "B" and title.get("maxLength") == 4000):
        failures.append("Thread's title is not a nullable class-B string bounded at 4000")
    if not _closed_enum(_prop(props, "visibility"), VISIBILITY):
        failures.append("Thread's visibility is not a closed enum of project, participants_only")
    participants = _named(ROOT, "Participant").resolve()
    if not _items_refer(pairs.get("participants"), participants, "/Participant"):
        failures.append("Thread's participants is not an array of Participant by $ref")
    for name in ("run_id", "last_message_at"):
        if not _nullable(_prop(props, name)):
            failures.append(f"Thread's {name} is not nullable")
    assert failures == []


# H06 — D8: GET /chat/threads; a REQUIRED project_id query by $ref to Project's id; a 200 ThreadPage
# whose items are Thread and whose page_info is core's PageInfo; a 401, a 404, a 422; NO 403,
# NO 409.
def test_h06_the_list_takes_its_parameters_and_pages_by_the_envelope() -> None:
    found = _counted(ROOT, "chat")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", "/chat/threads")
    if op is None:
        failures.append("no GET /chat/threads operation")
        assert failures == []
        return
    queries = [
        (node, file)
        for node, file in _parameters(op, base)
        if node.get("in") == "query" and node.get("name") == "project_id"
    ]
    query_names = {
        str(node.get("name")) for node, _ in _parameters(op, base) if node.get("in") == "query"
    }
    if query_names != {"project_id"}:
        failures.append(f"the list's query parameters are {sorted(query_names)}, not project_id")
    if not queries:
        failures.append("the list takes no project_id query")
    else:
        node, file = queries[0]
        if node.get("required") is not True:
            failures.append("the list's project_id is not REQUIRED")
        if not _refers(node.get("schema"), file, PROJECT, "/Project/properties/id"):
            failures.append("the list's project_id is not a $ref to Project's id")
    if not _refers_to(ROOT, op, "200", "ThreadPage"):
        failures.append("the list's 200 is not a $ref to ThreadPage")
    page = _wrapped(ROOT, "ThreadPage")
    if page is None:
        failures.append("components/schemas/chat/ThreadPage.yaml holds no ThreadPage mapping")
    else:
        pairs = _raw_props(page[0], page[1])
        if not _items_refer(pairs.get("items"), _named(ROOT, "Thread").resolve(), "/Thread"):
            failures.append("ThreadPage's items are not Thread by $ref")
        if not _pair_is(pairs, "page_info", CORE, "/PageInfo"):
            failures.append("ThreadPage's page_info is not core's PageInfo by $ref")
    statuses = _statuses(op)
    for status in ("401", "404", "422"):
        if status not in statuses:
            failures.append(f"the list documents no {status}")
    if statuses & {"403", "409"}:
        failures.append(f"the list documents {sorted(statuses & {'403', '409'})}")
    assert failures == []


# H07 — D9: POST /chat/threads: x-kroker-principal ABSENT; a REQUIRED Idempotency-Key; a requestBody
# CreateThreadRequest: project_id REQUIRED by $ref, title optional class B, text REQUIRED class B
# maxLength 4000 minLength 1, no other property; a 200 ThreadCreated of exactly thread, message and
# card by $ref; a 403 admitting exactly scope_missing and csrf_rejected; a 409 admitting exactly
# idempotency_mismatch; a 401, a 404, a 422; NO 429.
def test_h07_the_create_takes_the_key_and_the_request_and_answers_the_created_thread() -> None:
    found = _counted(ROOT, "chat")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "POST", "/chat/threads")
    if op is None:
        failures.append("no POST /chat/threads operation")
        assert failures == []
        return
    if "x-kroker-principal" in op:
        failures.append("the create carries x-kroker-principal")
    if _header(op, "If-Match", base) is not None:
        failures.append("the create takes an If-Match")
    header = _header(op, "Idempotency-Key", base)
    if header is None or header.get("required") is not True:
        failures.append("the create takes no REQUIRED Idempotency-Key")
    if not _refers_to(ROOT, op, "200", "ThreadCreated"):
        failures.append("the create's 200 is not a $ref to ThreadCreated")
    request = request_written(op, base)
    if request is None or not _refers(
        request[0],
        request[1],
        _named(ROOT, "CreateThreadRequest").resolve(),
        "/CreateThreadRequest",
    ):
        failures.append("the create's requestBody is not CreateThreadRequest by $ref")
    else:
        schema, file = request_schema(op, base) or ({}, base)
        props = _props(schema, file)
        required = _merged(schema, file).get("required", [])
        if set(props) != {"project_id", "title", "text"}:
            failures.append(f"CreateThreadRequest holds {sorted(props)}, not three")
        if "project_id" not in required:
            failures.append("CreateThreadRequest's project_id is not REQUIRED")
        if not _pair_is(_raw_props(schema, file), "project_id", PROJECT, "/Project/properties/id"):
            failures.append("CreateThreadRequest's project_id is not a $ref to Project's id")
        if "title" in required or _prop(props, "title").get(MARKER) != "B":
            failures.append("CreateThreadRequest's title is not an optional class-B string")
        text = _prop(props, "text")
        if "text" not in required or text.get(MARKER) != "B":
            failures.append("CreateThreadRequest's text is not REQUIRED and class B")
        if text.get("maxLength") != 4000 or text.get("minLength") != 1:
            failures.append("CreateThreadRequest's text is not bounded 1 to 4000")
    created = _wrapped(ROOT, "ThreadCreated")
    if created is None:
        failures.append("components/schemas/chat/ThreadCreated.yaml holds no ThreadCreated mapping")
    else:
        pairs = _raw_props(created[0], created[1])
        if set(pairs) != {"thread", "message", "card"}:
            failures.append(f"ThreadCreated holds {sorted(pairs)}, not thread, message and card")
        for name in ("thread", "message", "card"):
            if not _pair_is(
                pairs, name, _named(ROOT, name.capitalize()).resolve(), f"/{name.capitalize()}"
            ):
                failures.append(f"ThreadCreated's {name} is not a $ref to {name.capitalize()}")
    if _codes_at(op, "403") != TWO_403:
        failures.append(
            f"the create's 403 admits {_codes_at(op, '403')}, not scope_missing, csrf_rejected"
        )
    if _codes_at(op, "409") != {"idempotency_mismatch"}:
        failures.append(f"the create's 409 admits {_codes_at(op, '409')}, not idempotency_mismatch")
    for status in ("401", "404", "422"):
        if status not in _statuses(op):
            failures.append(f"the create documents no {status}")
    if "429" in _statuses(op):
        failures.append("the create documents a 429")
    assert failures == []


# H08 — D10: GET /chat/threads/{thread_id}: a 200 whose schema $refs Thread and whose headers name
# ETag; NO If-Match; a 401, a 404, a 422; NO 403, NO 409.
def test_h08_the_get_answers_the_thread_with_its_etag_and_takes_no_if_match() -> None:
    found = _counted(ROOT, "chat")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "GET", "/chat/threads/{thread_id}")
    if op is None:
        failures.append("no GET /chat/threads/{thread_id} operation")
        assert failures == []
        return
    if not _refers_to(ROOT, op, "200", "Thread"):
        failures.append("the get's 200 is not a $ref to Thread")
    answer = _response_at(op, "200", ROOT)
    headers = (
        answer[0].get("headers", {}) if answer is not None and isinstance(answer[0], dict) else {}
    )
    if "ETag" not in headers:
        failures.append("the get's 200 names no ETag header")
    if _header(op, "If-Match", base) is not None:
        failures.append("the get takes an If-Match")
    for status in ("401", "404", "422"):
        if status not in _statuses(op):
            failures.append(f"the get documents no {status}")
    if _statuses(op) & {"403", "409"}:
        failures.append("the get documents a 403 or a 409")
    assert failures == []


# H09 — D11: PATCH /chat/threads/{thread_id}: x-kroker-editable true; a REQUIRED If-Match; a
# requestBody UpdateThreadRequest: title optional class B, visibility optional and the same CLOSED
# enum as Thread's, no other property; a 200 Thread with a new ETag; a 412 admitting exactly
# stale_if_match; a 403 of the two codes; a 401, a 404, a 422; NO Idempotency-Key, NO 409.
def test_h09_the_update_takes_if_match_and_the_request_and_answers_the_thread() -> None:
    found = _counted(ROOT, "chat")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "PATCH", "/chat/threads/{thread_id}")
    if op is None:
        failures.append("no PATCH /chat/threads/{thread_id} operation")
        assert failures == []
        return
    if op.get("x-kroker-editable") is not True:
        failures.append("the update is not x-kroker-editable: true")
    if_match = _header(op, "If-Match", base)
    if if_match is None or if_match.get("required") is not True:
        failures.append("the update takes no REQUIRED If-Match")
    request = request_written(op, base)
    target = _named(ROOT, "UpdateThreadRequest").resolve()
    if request is None or not _refers(request[0], request[1], target, "/UpdateThreadRequest"):
        failures.append("the update's requestBody is not UpdateThreadRequest by $ref")
    else:
        schema, file = request_schema(op, base) or ({}, base)
        props = _props(schema, file)
        required = _merged(schema, file).get("required", [])
        if set(props) != {"title", "visibility"}:
            failures.append(f"UpdateThreadRequest holds {sorted(props)}, not title and visibility")
        if "title" in required or _prop(props, "title").get(MARKER) != "B":
            failures.append("UpdateThreadRequest's title is not an optional class-B string")
        if "visibility" in required or not _closed_enum(_prop(props, "visibility"), VISIBILITY):
            failures.append("UpdateThreadRequest's visibility is not the closed enum of Thread")
    if not _refers_to(ROOT, op, "200", "Thread"):
        failures.append("the update's 200 is not a $ref to Thread")
    answer = _response_at(op, "200", ROOT)
    headers = (
        answer[0].get("headers", {}) if answer is not None and isinstance(answer[0], dict) else {}
    )
    if "ETag" not in headers:
        failures.append("the update's 200 names no ETag header")
    if _codes_at(op, "412") != {"stale_if_match"}:
        failures.append(f"the update's 412 admits {_codes_at(op, '412')}, not stale_if_match")
    if _codes_at(op, "403") != TWO_403:
        failures.append(f"the update's 403 admits {_codes_at(op, '403')}, not the two codes")
    for status in ("401", "404", "422"):
        if status not in _statuses(op):
            failures.append(f"the update documents no {status}")
    if _header(op, "Idempotency-Key", base) is not None or "409" in _statuses(op):
        failures.append("the update takes an Idempotency-Key or documents a 409")
    assert failures == []


# H10 — D12: GET /chat/threads/{thread_id}/messages: a 200 MessagePage whose items are Message:
# id, thread_id, kind a CLOSED enum of person, kroker, agent, system, card; principal nullable by
# $ref to core's Principal; text class B maxLength 4000; created_at; a 401, a 404, a 422; NO 403,
# NO 409.
def test_h10_the_messages_list_pages_the_messages_with_their_kinds_and_bounds() -> None:
    found = _counted(ROOT, "chat")
    failures: list[str] = []
    op = _find(found, "GET", "/chat/threads/{thread_id}/messages")
    if op is None:
        failures.append("no GET messages operation")
        assert failures == []
        return
    if not _refers_to(ROOT, op, "200", "MessagePage"):
        failures.append("the messages' 200 is not a $ref to MessagePage")
    page = _wrapped(ROOT, "MessagePage")
    if page is None:
        failures.append("components/schemas/chat/MessagePage.yaml holds no MessagePage mapping")
    elif not _items_refer(
        _raw_props(page[0], page[1]).get("items"), _named(ROOT, "Message").resolve(), "/Message"
    ):
        failures.append("MessagePage's items are not Message by $ref")
    message = _wrapped(ROOT, "Message")
    if message is None:
        failures.append("components/schemas/chat/Message.yaml holds no Message mapping")
    else:
        body, file = message
        pairs = _raw_props(body, file)
        props = _props(body, file)
        for name in ("id", "thread_id", "created_at"):
            if name not in pairs:
                failures.append(f"Message holds no {name}")
        if not _closed_enum(_prop(props, "kind"), MESSAGE_KINDS):
            failures.append("Message's kind is not the closed enum of five kinds")
        if "principal" not in pairs or not nullable_ref(pairs["principal"], CORE, "/Principal"):
            failures.append("Message's principal is not nullable by $ref to Principal")
        text = _prop(props, "text")
        if text.get(MARKER) != "B" or text.get("maxLength") != 4000:
            failures.append("Message's text is not class B bounded at 4000")
    for status in ("401", "404", "422"):
        if status not in _statuses(op):
            failures.append(f"the messages' list documents no {status}")
    if _statuses(op) & {"403", "409"}:
        failures.append("the messages' list documents a 403 or a 409")
    assert failures == []


# H11 — D13: POST /chat/threads/{thread_id}/messages: a REQUIRED Idempotency-Key; a requestBody
# PostMessageRequest: text REQUIRED class B maxLength 4000 minLength 1, no other property; a 200
# $ref-ing Message; a 403 of the two codes; a 409 admitting exactly idempotency_mismatch; a 401, a
# 404, a 422; NO 429.
def test_h11_the_post_takes_the_key_and_the_text_and_answers_the_message() -> None:
    found = _counted(ROOT, "chat")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "POST", "/chat/threads/{thread_id}/messages")
    if op is None:
        failures.append("no POST messages operation")
        assert failures == []
        return
    header = _header(op, "Idempotency-Key", base)
    if header is None or header.get("required") is not True:
        failures.append("the post takes no REQUIRED Idempotency-Key")
    if op.get("x-kroker-permission") != "chat.post":
        failures.append(
            f"the post's permission is {op.get('x-kroker-permission')!r}, not chat.post"
        )
    request = request_written(op, base)
    target = _named(ROOT, "PostMessageRequest").resolve()
    if request is None or not _refers(request[0], request[1], target, "/PostMessageRequest"):
        failures.append("the post's requestBody is not PostMessageRequest by $ref")
    else:
        schema, file = request_schema(op, base) or ({}, base)
        props = _props(schema, file)
        required = _merged(schema, file).get("required", [])
        if set(props) != {"text"}:
            failures.append(f"PostMessageRequest holds {sorted(props)}, not text alone")
        text = _prop(props, "text")
        if "text" not in required or text.get(MARKER) != "B":
            failures.append("PostMessageRequest's text is not REQUIRED and class B")
        if text.get("maxLength") != 4000 or text.get("minLength") != 1:
            failures.append("PostMessageRequest's text is not bounded 1 to 4000")
    if not _refers_to(ROOT, op, "200", "Message"):
        failures.append("the post's 200 is not a $ref to Message")
    if _codes_at(op, "403") != TWO_403:
        failures.append(f"the post's 403 admits {_codes_at(op, '403')}, not the two codes")
    if _codes_at(op, "409") != {"idempotency_mismatch"}:
        failures.append(f"the post's 409 admits {_codes_at(op, '409')}, not idempotency_mismatch")
    for status in ("401", "404", "422"):
        if status not in _statuses(op):
            failures.append(f"the post documents no {status}")
    if "429" in _statuses(op):
        failures.append("the post documents a 429")
    assert failures == []


# H12 — D16: Participant carries exactly thread_id and person; person is a $ref to core's Principal;
# no role property.
def test_h12_the_participant_carries_its_thread_and_person_and_no_role() -> None:
    failures: list[str] = []
    participant = _wrapped(ROOT, "Participant")
    if participant is None:
        failures.append("components/schemas/chat/Participant.yaml holds no Participant mapping")
    else:
        pairs = _raw_props(participant[0], participant[1])
        if set(pairs) != {"thread_id", "person"}:
            failures.append(f"Participant holds {sorted(pairs)}, not thread_id and person")
        if not _pair_is(pairs, "person", CORE, "/Principal"):
            failures.append("Participant's person is not a $ref to core's Principal")
    assert failures == []


# H13 — D16: PUT and DELETE /chat/threads/{thread_id}/participants/{user_id} take NO requestBody;
# each a 200 whose schema $refs Thread, a 403 of the two codes, a 401, a 404, a 422; NO
# Idempotency-Key, NO 409.
def test_h13_the_participants_take_no_body_and_answer_the_thread_whole() -> None:
    found = _counted(ROOT, "chat")
    base = _base(ROOT)
    failures: list[str] = []
    path = "/chat/threads/{thread_id}/participants/{user_id}"
    for method in ("PUT", "DELETE"):
        op = _find(found, method, path)
        if op is None:
            failures.append(f"no {method} {path} operation")
            continue
        if "requestBody" in op:
            failures.append(f"{method} takes a requestBody")
        if not _refers_to(ROOT, op, "200", "Thread"):
            failures.append(f"{method}'s 200 is not a $ref to Thread")
        if _codes_at(op, "403") != TWO_403:
            failures.append(f"{method}'s 403 admits {_codes_at(op, '403')}, not the two codes")
        for status in ("401", "404", "422"):
            if status not in _statuses(op):
                failures.append(f"{method} documents no {status}")
        if _header(op, "Idempotency-Key", base) is not None or "409" in _statuses(op):
            failures.append(f"{method} takes an Idempotency-Key or documents a 409")
    assert failures == []


# H14 — D14, D15: Card carries exactly id, thread_id, kind, title, rows, action, state, confirmed_by
# and confirmed_at; kind a CLOSED enum of FR-CHT-002's six tokens; rows an array of class-B strings;
# action a $ref to CardAction; state a CLOSED enum of proposed, confirmed, cancelled; confirmed_by
# nullable by $ref to core's Principal. CardAction carries exactly kind (an OPEN enum) and arguments
# (an object whose additional properties are class C).
def test_h14_the_card_and_its_action_carry_their_fields_enums_and_classes() -> None:
    failures: list[str] = []
    card = _wrapped(ROOT, "Card")
    if card is None:
        failures.append("components/schemas/chat/Card.yaml holds no Card mapping")
    else:
        body, file = card
        pairs = _raw_props(body, file)
        props = _props(body, file)
        expected = {
            "id",
            "thread_id",
            "kind",
            "title",
            "rows",
            "action",
            "state",
            "confirmed_by",
            "confirmed_at",
        }
        if set(pairs) != expected:
            failures.append(f"Card holds {sorted(pairs)}, not the nine of D14")
        if not _closed_enum(_prop(props, "kind"), CARD_KINDS):
            failures.append("Card's kind is not the closed enum of FR-CHT-002's six tokens")
        rows = pairs.get("rows")
        items = rows[0].get("items") if rows is not None and isinstance(rows[0], dict) else None
        if not (
            isinstance(items, dict) and items.get(MARKER) == "B" and items.get("type") == "string"
        ):
            failures.append("Card's rows is not an array of class-B strings")
        if not _pair_is(pairs, "action", _named(ROOT, "CardAction").resolve(), "/CardAction"):
            failures.append("Card's action is not a $ref to CardAction")
        if not _closed_enum(_prop(props, "state"), CARD_STATES):
            failures.append("Card's state is not the closed enum proposed, confirmed, cancelled")
        if not nullable_ref(pairs.get("confirmed_by", ({}, file)), CORE, "/Principal"):
            failures.append("Card's confirmed_by is not nullable by $ref to Principal")
    action = _wrapped(ROOT, "CardAction")
    if action is None:
        failures.append("components/schemas/chat/CardAction.yaml holds no CardAction mapping")
    else:
        body, file = action
        props = _props(body, file)
        if set(_raw_props(body, file)) != {"kind", "arguments"}:
            failures.append(
                f"CardAction holds {sorted(_raw_props(body, file))}, not kind and arguments"
            )
        if not _open_enum(_prop(props, "kind")):
            failures.append("CardAction's kind is not an open enum")
        arguments = _prop(props, "arguments")
        extra = arguments.get("additionalProperties")
        if arguments.get("type") != "object" or not (
            isinstance(extra, dict) and extra.get(MARKER) == "C"
        ):
            failures.append("CardAction's arguments are not an object of class-C values")
    assert failures == []


# H15 — D6: the ten operations' problem responses each $ref a schema of the chat directory: NINE
# schemas, named for their status - Problem401Unauthenticated, Problem403PersonOnly,
# Problem403Forbidden, Problem404NotFound, Problem409IdempotencyMismatch,
# Problem409CardAlreadyConfirmed, Problem412StaleIfMatch, Problem422ValidationFailed, and
# Problem503EngineUnavailable (the confirm's 503, CR-P3-06); none $refs responses.yaml; each wraps
# core's Problem by allOf with a status const and an OPEN code enum. The name keeps "eight": the
# chaos file imports it by name.
def test_h15_the_problem_responses_ref_the_eight_chat_schemas_and_each_wraps_core() -> None:
    found = _counted(ROOT, "chat")
    failures: list[str] = []
    walked = 0
    named: set[str] = set()
    for method, path, op in found:
        principal = op.get("x-kroker-principal") == "person"
        for status in sorted(_statuses(op)):
            if not status.startswith(("4", "5")):
                continue
            walked += 1
            body = _body_node(op, status, ROOT)
            if body is None:
                failures.append(f"{method} {path} {status}: no body")
                continue
            names = _problem_names(body[0], body[1])
            named.update(names)
            wanted = _expected_problems(str(op.get("operationId")), status, principal)
            if names != wanted:
                failures.append(
                    f"{method} {path} {status} refs {sorted(names)}, not {sorted(wanted)}"
                )
    if walked == 0:
        failures.insert(0, "the problem responses walked are empty")
    if named != set(NINE_PROBLEMS):
        failures.append(f"the problem schemas used are {sorted(named)}, not the nine of D6")
    for name in sorted(NINE_PROBLEMS):
        wrapped = _wrapped(ROOT, name)
        if wrapped is None:
            failures.append(f"components/schemas/chat/{name}.yaml holds no {name} mapping")
            continue
        schema_body: dict[str, Any] = wrapped[0]
        schema_file: Path = wrapped[1]
        members = schema_body.get("allOf")
        wraps = isinstance(members, list) and any(
            isinstance(member, dict) and _refers(member, schema_file, CORE, "/Problem")
            for member in members
        )
        props = _props(schema_body, schema_file)
        status_const = _prop(props, "status").get("const")
        if not wraps:
            failures.append(f"{name} does not wrap core's Problem by allOf")
        if not isinstance(status_const, int):
            failures.append(f"{name}'s status is not an integer const")
        if not _open_enum(_prop(props, "code")):
            failures.append(f"{name}'s code is not an open enum")
        wanted_codes = CODE_SETS.get(name)
        codes = _code_enum(schema_body, schema_file)
        if wanted_codes is not None and codes != wanted_codes:
            failures.append(
                f"{name}'s code enum is {sorted(codes or set())}, not the set of "
                f"{len(wanted_codes)} codes of D6: {sorted(wanted_codes)}"
            )
        if name == "Problem409CardAlreadyConfirmed" and not _pair_is(
            _raw_props(schema_body, schema_file), "confirmed_by", CORE, "/Principal"
        ):
            failures.append(f"{name}'s confirmed_by is not a $ref to core's Principal")
    assert failures == []


def _problem_names(node: Any, file: Path) -> set[str]:
    """The chat problem schemas a body names by $ref: one, or the members of a oneOf of two."""
    if isinstance(node, dict) and isinstance(node.get("oneOf"), list):
        names: set[str] = set()
        for member in node["oneOf"]:
            names |= _problem_names(member, file)
        return names
    if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
        return set()
    target, pointer = _target_of(node["$ref"], file)
    name = pointer.removeprefix("/")
    if name in NINE_PROBLEMS and target == _named(ROOT, name).resolve():
        return {name}
    return {f"<{node['$ref']}>"}


def _expected_problems(operation_id: str, status: str, person: bool) -> set[str]:
    """The problem schemas a status of an operation names (D6): one per status, the confirm's 409
    the two alternatives of one body, the cancel's 409 the confirmed card's alone."""
    if status == "401":
        return {"Problem401Unauthenticated"}
    if status == "404":
        return {"Problem404NotFound"}
    if status == "422":
        return {"Problem422ValidationFailed"}
    if status == "403":
        return {"Problem403PersonOnly" if person else "Problem403Forbidden"}
    if status == "412":
        return {"Problem412StaleIfMatch"}
    if status == "503" and operation_id == "chat_confirmCard":
        return {"Problem503EngineUnavailable"}
    if status == "409":
        if operation_id == "chat_confirmCard":
            return {"Problem409IdempotencyMismatch", "Problem409CardAlreadyConfirmed"}
        if operation_id == "chat_cancelCard":
            return {"Problem409CardAlreadyConfirmed"}
        return {"Problem409IdempotencyMismatch"}
    return set()
