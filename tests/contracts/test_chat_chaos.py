"""The chat documents, the refusals: what the rows H01 to H22 must not let pass (T052).

Complements `test_chat.py` (the reader, H01 to H04), `test_chat_documents.py` (H05 to H15) and
`test_chat_cards.py` (H16 to H22). This file pins C01 to C30 of Part D of
`.workspace/tmp/2026-12-03-p7-T052-contract.md`, written by qa-chaos. Each row copies what the
named happy rows read under `tmp_path` (the control plane's documents and examples, the oracle,
the spec's directory, and the source files today's routes are read from), redirects the path
constants and `_at` to that copy, on the three happy modules, first shows that the happy row it
names passes, then puts one claim on the copy and requires that row to fail. The tree's files are
only read.
"""

import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts import parity
from tests.contracts import test_chat as reader
from tests.contracts import test_chat_cards as cards
from tests.contracts import test_chat_documents as documents
from tests.contracts.test_chat import (
    _inline,
    _key,
    _leading_keys,
    _locate,
    _named,
    deref,
    load,
)
from tests.contracts.test_chat import (
    test_h01_the_path_file_holds_the_roots_refs_the_inventorys_ten_and_no_empty_item as h1,
)
from tests.contracts.test_chat import (
    test_h02_each_of_the_ten_declares_what_the_conventions_require as h2,
)
from tests.contracts.test_chat import (
    test_h03_the_marks_are_the_contracts_and_the_parity_route_is_the_post_s_alone as h3,
)
from tests.contracts.test_chat import (
    test_h04_the_refusals_codes_are_registered_and_the_registry_holds_its_twenty_four as h4,
)
from tests.contracts.test_chat_cards import (
    test_h16_the_confirm_takes_no_body_and_answers_the_card_and_its_run as h16,
)
from tests.contracts.test_chat_cards import (
    test_h17_the_cancel_takes_no_body_and_no_key_and_answers_the_card as h17,
)
from tests.contracts.test_chat_cards import (
    test_h19_the_content_classes_the_shared_schemas_and_the_registry_hold as h19,
)
from tests.contracts.test_chat_documents import (
    test_h05_the_thread_carries_its_nine_properties_refs_enums_and_nullables as h5,
)
from tests.contracts.test_chat_documents import (
    test_h06_the_list_takes_its_parameters_and_pages_by_the_envelope as h6,
)
from tests.contracts.test_chat_documents import (
    test_h07_the_create_takes_the_key_and_the_request_and_answers_the_created_thread as h7,
)
from tests.contracts.test_chat_documents import (
    test_h09_the_update_takes_if_match_and_the_request_and_answers_the_thread as h9,
)
from tests.contracts.test_chat_documents import (
    test_h10_the_messages_list_pages_the_messages_with_their_kinds_and_bounds as h10,
)
from tests.contracts.test_chat_documents import (
    test_h11_the_post_takes_the_key_and_the_text_and_answers_the_message as h11,
)
from tests.contracts.test_chat_documents import (
    test_h12_the_participant_carries_its_thread_and_person_and_no_role as h12,
)
from tests.contracts.test_chat_documents import (
    test_h13_the_participants_take_no_body_and_answer_the_thread_whole as h13,
)
from tests.contracts.test_chat_documents import (
    test_h14_the_card_and_its_action_carry_their_fields_enums_and_classes as h14,
)
from tests.contracts.test_chat_documents import (
    test_h15_the_problem_responses_ref_the_eight_chat_schemas_and_each_wraps_core as h15,
)

Row = Callable[[], object]
Spot = tuple[Path, tuple[str, ...]]

THREADS = "/chat/threads"
THREAD = "/chat/threads/{thread_id}"
MESSAGES = cards.POST_PATH
LIST_OP = (THREADS, "get")
CREATE_OP = (THREADS, "post")
UPDATE_OP = (THREAD, "patch")
POST_OP = (MESSAGES, "post")
CONFIRM_OP = (cards.CONFIRM, "post")
CANCEL_OP = (cards.CANCEL, "post")
ADD_OP = ("/chat/threads/{thread_id}/participants/{user_id}", "put")
OPEN = "x-open-enum"

# What the happy rows read: three directories, the oracle, and today's route sources (H03).
TREES = ("api/control-plane", "api/examples/control-plane", ".specify/specs/027-p7-console")
FILES = ("api/permissions.yaml", parity.OPERATOR_SOURCE, *(name for name, _ in parity.SOURCES))


def _copied(root: Path, path: Path) -> Path:
    """`_at` once every path constant already names the copy: the path as it is."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy what the rows read under `tmp_path`, and point the three happy modules at the copy."""
    tree = reader.ROOT
    root = (tmp_path / "tree").resolve()
    for name in TREES:
        shutil.copytree(tree / name, root / name)
    for name in FILES:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tree / name, root / name)

    def moved(path: Path) -> Path:
        return root / path.relative_to(tree)

    paths, core, project = moved(reader.PATHS), moved(reader.CORE), moved(reader.PROJECT)
    run_card, run = moved(reader.RUN_CARD), moved(reader.RUN)
    schema_dir = moved(cards.SCHEMA_DIR)
    for name in ("PATHS", "SCHEMAS", "EXAMPLES", "INVENTORY", "PERMISSIONS", "OPENAPI"):
        monkeypatch.setattr(reader, name, moved(getattr(reader, name)))
    for name in ("SPEC", "TASKS"):
        monkeypatch.setattr(reader, name, moved(getattr(reader, name)))
    keys = _leading_keys(paths, 6)
    for module in (reader, documents, cards):
        monkeypatch.setattr(module, "ROOT", root)
        monkeypatch.setattr(module, "CORE", core)
        monkeypatch.setattr(module, "PROJECT", project)
        monkeypatch.setattr(module, "RUN_CARD", run_card)
    for module in (reader, cards):
        monkeypatch.setattr(module, "RUN", run)
        monkeypatch.setattr(module, "ACTION_PATHS", keys)
        monkeypatch.setattr(module, "_at", _copied)
    monkeypatch.setattr(cards, "PATHS", paths)
    monkeypatch.setattr(cards, "SCHEMA_DIR", schema_dir)


def _refused(name: str, row: Row, claim: str) -> None:
    """The happy row must now fail; a return is reported with the row and the claim."""
    with pytest.raises(AssertionError):
        returned = row()
        pytest.fail(f"{name} is expected to fail where {claim}; it returned {returned!r}")


@contextmanager
def _claimed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, claim: str, **rows: Row
) -> Iterator[None]:
    """The shape of every row: the copy, each named row passing on it (the premise), the body's
    one claim, then each named row failing."""
    _room(tmp_path, monkeypatch)
    for row in rows.values():
        row()
    yield
    for name, row in rows.items():
        _refused(name, row, claim)


def _get(node: Any, key: str) -> Any:
    """The child under `key` of a list, or of a mapping whose keys may be numbers; else None."""
    if isinstance(node, list):
        return node[int(key)]
    return next((value for name, value in node.items() if str(name) == key), None)


def _spot(file: Path, *keys: str) -> Spot:
    """Where `keys` lead from `file`, every `$ref` on the way and at the end followed."""
    node: Any = load(file)
    trail: list[str] = []
    pending = list(keys)
    while True:
        while isinstance(node, dict) and "$ref" in node:
            node, file, pointer = _locate(node["$ref"], file)
            trail = [_key(part) for part in pointer.split("/") if part]
        if not pending:
            return file, tuple(trail)
        key = pending.pop(0)
        node = _get(node, key)
        assert node is not None, f"claim: {file.name} holds nothing under {key!r} at {trail}"
        trail.append(key)


@contextmanager
def _edit(file: Path, *keys: str) -> Iterator[Any]:
    """The node `keys` lead to, `$ref`s followed; what the body does to it is written back."""
    where, trail = _spot(file, *keys)
    document = load(where)
    node: Any = document
    for key in trail:
        node = _get(node, key)
    yield node
    where.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), "utf-8")


def _under(file: Path, keys: tuple[str, ...], name: str) -> set[Spot]:
    """Every property `name` declared at or below `keys`, `$ref`s followed; core's is left out."""
    where, trail = _spot(file, *keys)
    if where == reader.CORE:
        return set()
    node: Any = load(where)
    for key in trail:
        node = _get(node, key)
    found: set[Spot] = set()
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict) and name in props:
            found.add(_spot(where, *trail, "properties", name))
        children = [str(key) for key, value in node.items() if isinstance(value, dict | list)]
    else:
        children = [str(at) for at, value in enumerate(node) if isinstance(value, dict | list)]
    for key in children:
        found |= _under(where, (*trail, key), name)
    return found


def _each(spots: set[Spot], **values: Any) -> None:
    """Set `values` on every property found; finding none is a claim that was not made."""
    assert spots, f"claim: no property found to take {values}"
    for file, trail in spots:
        with _edit(file, *trail) as node:
            node.update(values)


def _extend(spots: set[Spot], token: str) -> None:
    """Add `token` to the enum of every property found."""
    assert spots, "claim: no property found to widen"
    for file, trail in spots:
        with _edit(file, *trail) as node:
            node["enum"].append(token)


def _schema_of(name: str, prop: str) -> set[Spot]:
    """The property `prop` wherever the chat schema `name` reaches it."""
    return _under(_named(reader.ROOT, name), (name,), prop)


@contextmanager
def _schema(name: str) -> Iterator[dict[str, Any]]:
    """The chat schema `name`, to change."""
    with _edit(_named(reader.ROOT, name), name) as node:
        yield node


def _declarer(node: Any, name: str) -> dict[str, Any] | None:
    """The mapping at or below `node` whose `properties` declare `name`; no `$ref` is followed."""
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict) and name in props:
            return node
        children = list(node.values())
    elif isinstance(node, list):
        children = node
    else:
        return None
    return next((found for child in children if (found := _declarer(child, name))), None)


def _lacking(schema: str, name: str) -> None:
    """Take the property `name` out of the chat schema `schema`."""
    with _schema(schema) as node:
        owner = _declarer(node, name)
        assert owner is not None, f"claim: {schema} declares no {name} to drop"
        del owner["properties"][name]


@contextmanager
def _operation(where: tuple[str, str]) -> Iterator[dict[str, Any]]:
    with _edit(reader.PATHS, *where) as operation:
        yield operation


def _mark(where: tuple[str, str], key: str, value: Any) -> None:
    with _operation(where) as operation:
        operation[key] = value


def _unmark(where: tuple[str, str], key: str) -> None:
    with _operation(where) as operation:
        del operation[key]


def _parameter(where: tuple[str, str], name: str) -> int:
    """The index of the operation's parameter `name`, its `$ref` followed."""
    base = reader.PATHS
    parameters = load(base)[where[0]][where[1]]["parameters"]
    return [deref(item, base).get("name") for item in parameters].index(name)


def _add_parameter(where: tuple[str, str], name: str, place: str, required: bool) -> None:
    """Add the string parameter `name`, in `place`, to the operation."""
    parameter = {"name": name, "in": place, "required": required}
    parameter["schema"] = {"type": "string", reader.MARKER: "D"}
    with _operation(where) as operation:
        operation.setdefault("parameters", []).append(parameter)


def _drop_code(status: str, code: str, where: tuple[str, str]) -> None:
    """Take `code` out of every enum the operation's response at `status` narrows its code by."""
    spots = _under(reader.PATHS, (*where, "responses", status), "code")
    dropped = 0
    for file, trail in spots:
        with _edit(file, *trail) as node:
            if code in node.get("enum", []):
                node["enum"].remove(code)
                dropped += 1
    assert dropped, f"claim: the operation's {status} admits no {code} to drop"


def _problem(status: int, *codes: str) -> dict[str, Any]:
    """A problem schema of `status` admitting exactly `codes`, open, over core's Problem."""
    code = {"type": "string", "enum": list(codes), OPEN: True}
    shape = {"type": "object", "properties": {"status": {"const": status}, "code": code}}
    return {"allOf": [{"$ref": "../components/schemas/core/core.yaml#/Problem"}, shape]}


def _body() -> dict[str, Any]:
    """A request body a claim adds where the contract takes none."""
    return {"required": True, "content": {"application/json": {"schema": {"type": "object"}}}}


# C01 — the post's `post` removed, its item left with one: H01 fails.
def test_c01_post_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the messages' item holds one", H01=h1):
        with _edit(reader.PATHS, MESSAGES) as item:
            del item["post"]


# C02 — the confirm's `post` removed, its item emptied: H01 fails.
def test_c02_confirm_emptied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the confirm's item is empty", H01=h1):
        with _edit(reader.PATHS, cards.CONFIRM) as item:
            del item["post"]


# C03 — the create renamed: H01, H02 fail.
def test_c03_create_renamed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the create is renamed", H01=h1, H02=h2):
        _mark(CREATE_OP, "operationId", "chat_openThread")


# C04 — `chat.manage` swapped onto the post: H02, H11 fail.
def test_c04_post_asks_manage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the post asks chat.manage", H02=h2, H11=h11):
        _mark(POST_OP, "x-kroker-permission", "chat.manage")


# C05 — `x-kroker-principal: person` removed from the cancel: H03, H17 fail.
def test_c05_cancel_anyone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the cancel names no principal", H03=h3, H17=h17):
        _unmark(CANCEL_OP, "x-kroker-principal")


# C06 — `Idempotency-Key` made optional on the confirm: H03, H16 fail.
def test_c06_confirm_key_optional(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the confirm's key is optional", H03=h3, H16=h16):
        index = _parameter(CONFIRM_OP, "Idempotency-Key")
        with _edit(reader.PATHS, *CONFIRM_OP, "parameters", str(index)) as header:
            header["required"] = False


# C07 — `Idempotency-Key` added to the cancel: H03, H17 fail.
def test_c07_cancel_takes_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the cancel takes a key", H03=h3, H17=h17):
        _add_parameter(CANCEL_OP, "Idempotency-Key", "header", True)


# C08 — `x-kroker-parity: /chat` added to the create: H03 fails.
def test_c08_create_parity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the create carries the parity /chat", H03=h3):
        _mark(CREATE_OP, reader.PARITY, "/chat")


# C09 — `x-kroker-parity: /chat` removed from the post: H03 fails.
def test_c09_post_without_parity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the post carries no parity", H03=h3):
        _unmark(POST_OP, reader.PARITY)


# C10 — `x-kroker-parity: POST /chat` set on the post: H03 fails.
def test_c10_parity_with_method(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the post's parity says POST /chat", H03=h3):
        _mark(POST_OP, reader.PARITY, "POST /chat")


# C11 — `x-kroker-editable: true` removed from the update: H03, H09 fail.
def test_c11_update_not_editable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the update is not editable", H03=h3, H09=h9):
        _unmark(UPDATE_OP, "x-kroker-editable")


# C12 — an `If-Match` added to the create: H03, H07 fail.
def test_c12_create_if_match(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the create takes an If-Match", H03=h3, H07=h7):
        _add_parameter(CREATE_OP, "If-Match", "header", True)


# C13 — `x-kroker-starts-work: true` set on the create: H03 fails.
def test_c13_create_starts_work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the create starts work", H03=h3):
        _mark(CREATE_OP, "x-kroker-starts-work", True)


# C14 — `text` dropped from `PostMessageRequest`: H11 fails.
def test_c14_post_without_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the post's request holds no text", H11=h11):
        _lacking("PostMessageRequest", "text")


# C15 — the maxLength 4000 of `text` made 4001: H11, H19 fail.
def test_c15_text_4001(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "text takes 4001 characters", H11=h11, H19=h19):
        _each(_schema_of("PostMessageRequest", "text"), maxLength=4001)


# C16 — `kind` made REQUIRED in `PostMessageRequest`: H11 fails.
def test_c16_post_requires_kind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the post's request requires kind", H11=h11):
        with _schema("PostMessageRequest") as request:
            request["properties"]["kind"] = {"type": "string", "enum": ["person"], OPEN: False}
            request.setdefault("required", []).append("kind")


# C17 — the confirm's two 409s merged into one: H16 fails.
def test_c17_confirm_409_merged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "one 409 schema admits both codes", H16=h16):
        merged = _problem(409, "card_already_confirmed", "idempotency_mismatch")
        with _edit(reader.PATHS, *CONFIRM_OP, "responses", "409", "content") as content:
            for media in content.values():
                media["schema"] = merged


# C18 — `card_already_confirmed` dropped from the confirm's 409 that admits it: H16 fails.
def test_c18_409_without_confirmed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the 409 drops card_already_confirmed", H16=h16):
        _drop_code("409", "card_already_confirmed", CONFIRM_OP)


# C19 — `confirmed_by` dropped from `Problem409CardAlreadyConfirmed`: H15, H16 fail.
def test_c19_409_names_nobody(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the 409 holds no confirmed_by", H15=h15, H16=h16):
        _lacking("Problem409CardAlreadyConfirmed", "confirmed_by")


# C20 — a `requestBody` added to the cancel: H17 fails.
def test_c20_cancel_with_body(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the cancel takes a body", H17=h17):
        _mark(CANCEL_OP, "requestBody", _body())


# C21 — the cancel given a second 409, `idempotency_mismatch`: H17 fails.
def test_c21_cancel_second_409(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the cancel has a second 409", H17=h17):
        with _edit(reader.PATHS, *CANCEL_OP, "responses", "409", "content") as content:
            for media in content.values():
                second = _problem(409, "idempotency_mismatch")
                media["schema"] = {"oneOf": [media["schema"], second]}


# C22 — a role property added to `Participant`: H12 fails.
def test_c22_participant_role(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "a participant holds a role", H12=h12):
        with _schema("Participant") as participant:
            participant["properties"]["role"] = {"type": "string", reader.MARKER: "D"}


# C23 — a `requestBody` added to the participant's add: H13 fails.
def test_c23_add_with_body(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the add takes a body", H13=h13):
        _mark(ADD_OP, "requestBody", _body())


# C24 — `visibility` given a third token, on the thread and in the update: H05, H09 fail.
def test_c24_visibility_third_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "visibility admits a third token", H05=h5, H09=h9):
        spots = _schema_of("Thread", "visibility")
        _extend(spots | _schema_of("UpdateThreadRequest", "visibility"), "company")


# C25 — a message's `kind` given a sixth token: H10 fails.
def test_c25_message_sixth_kind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "a message has a sixth kind", H10=h10):
        message = _named(reader.ROOT, "Message")
        _extend({_spot(message, "Message", "properties", "kind")}, "decision")


# C26 — the run in `CardConfirmed` made a copy of `Run`'s fields, not a `$ref`: H16 fails.
def test_c26_confirmed_copies_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "CardConfirmed copies Run", H16=h16):
        confirmed = _named(reader.ROOT, "CardConfirmed")
        with _schema("CardConfirmed") as node:
            node["properties"]["run"] = _inline(node["properties"]["run"], confirmed)


# C27 — a problem response `$ref`'d to `responses.yaml`: H15 fails.
def test_c27_standard_response(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the cancel's 409 is the standard one", H15=h15):
        with _edit(reader.PATHS, *CANCEL_OP, "responses") as responses:
            status = next(key for key in responses if str(key) == "409")
            standard = "../components/responses.yaml#/Problem409CardAlreadyConfirmed"
            responses[status] = {"$ref": standard}


# C28 — `rows` marked D: H14, H19 fail.
def test_c28_rows_class_d(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "rows are of class D", H14=h14, H19=h19):
        card = _named(reader.ROOT, "Card")
        _each({_spot(card, "Card", "properties", "rows", "items")}, **{reader.MARKER: "D"})


# C29 — `card_already_confirmed` removed from core's ProblemCode: H04, H19 fail.
def test_c29_registry_loses_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    claim = "core drops card_already_confirmed"
    with _claimed(tmp_path, monkeypatch, claim, H04=h4, H19=h19):
        with _edit(reader.CORE, "ProblemCode") as codes:
            codes["enum"].remove("card_already_confirmed")


# C30 — `visibility` made a query parameter on the list: H06 fails.
def test_c30_list_by_visibility(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _claimed(tmp_path, monkeypatch, "the list takes a visibility query", H06=h6):
        _add_parameter(LIST_OP, "visibility", "query", False)
