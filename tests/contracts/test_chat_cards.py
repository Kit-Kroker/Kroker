"""The control plane's chat cards, examples, classes and premises (T052): the rows H16 to H22 of
`.workspace/tmp/2026-12-03-p7-T052-contract.md`, Part D. H16 the confirm and H17 the cancel (D14,
D15) on the path file `api/control-plane/paths/chat.yaml`; H18 the examples (D7) under
`api/examples/control-plane/chat/`; H19 the content classes, the shared schemas and the registry
(D6); H20 the frozen models read from Python; H21 the premises (D17); H22 the ceiling (G6). They
take
the reader of `test_chat.py` by name. The rows that need the operations open on the premise
`len(operations(root, "chat")) == 10`; the rows that read a file the tree does not hold fail by an
assertion naming it.
"""

import ast
import json
from pathlib import Path
from typing import Any

import jsonschema

from sdlc.contracts import hints, published
from tests.contracts.test_chat import (
    ACTION_PATHS,
    CLASSES,
    CORE,
    COUNT,
    MARKER,
    PATHS,
    PROBLEM_CODES_NOW,
    PROJECT,
    ROOT,
    RUN,
    RUN_CARD,
    TASK,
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
    _named,
    _open_enum,
    _pair_refers,
    _prop,
    _props,
    _raw_props,
    _refers,
    _responses,
    _schema_at,
    _target_of,
    _wrapped,
    code_property,
    free_text,
    load,
    spec_scenarios,
    task_scenarios,
)

FOUR_403 = frozenset({"not_a_person", "automation_context", "scope_missing", "csrf_rejected"})
CARD_ACTION_PERMISSION_NAMED = "as the confirming person"
REQUIRED_SCENARIOS = frozenset(
    {
        "AS-EXIT1-01",
        "AS-EXIT1-02",
        "AS-CHT-01",
        "AS-CHT-02",
        "AS-CHT-03",
        "AS-CHT-04",
        "AS-CHT-05",
        "AS-HOME-01",
    }
)
CHAOS = ROOT / "tests" / "contracts" / "test_chat_chaos.py"
FILES = (
    ROOT / "tests" / "contracts" / "test_chat.py",
    ROOT / "tests" / "contracts" / "test_chat_documents.py",
    ROOT / "tests" / "contracts" / "test_chat_cards.py",
    CHAOS,
)
BASELINE = ROOT / ".file-size-baseline.json"
SCHEMA_DIR = ROOT / "api" / "control-plane" / "components" / "schemas" / "chat"
CONFIRM = "/chat/threads/{thread_id}/cards/{card_id}/confirm"
CANCEL = "/chat/threads/{thread_id}/cards/{card_id}/cancel"
POST_PATH = "/chat/threads/{thread_id}/messages"


def _statuses(op: dict[str, Any]) -> set[str]:
    """The statuses the operation documents, as text."""
    return set(_responses(op))


def _codes_of(node: Any, file: Path) -> set[str] | None:
    """The `code` values a body schema admits, and None when the body is no schema."""
    if not isinstance(node, dict):
        return None
    schema, where = _follow(node, file)
    if not isinstance(schema, dict):
        return None
    return _code_values(_inline(schema, where))


def _alternatives(node: Any, file: Path) -> list[tuple[dict[str, Any], Path]] | None:
    """The members of a body's oneOf, each followed to its schema; None when no oneOf is there."""
    if not (isinstance(node, dict) and isinstance(node.get("oneOf"), list)):
        return None
    members: list[tuple[dict[str, Any], Path]] = []
    for member in node["oneOf"]:
        schema, where = _follow(member, file)
        if isinstance(schema, dict):
            members.append((schema, where))
    return members


def _documents(root: Path = ROOT) -> list[tuple[Path, Any]]:
    """The domain's path file and every file of its schemas directory, each loaded."""
    files = [_at(root, PATHS)]
    directory = _at(root, SCHEMA_DIR)
    if directory.is_dir():
        files += sorted(directory.rglob("*.yaml"))
    return [(file, load(file)) for file in files]


# H16 — D14: the confirm: NO requestBody; x-kroker-principal person; a REQUIRED Idempotency-Key;
# x-kroker-permission chat.post; its description naming the card action's permission; a 200
# CardConfirmed of exactly card and run, run by $ref to work's Run; a 403 admitting exactly the four
# codes (an open enum); TWO 409s - one admitting exactly card_already_confirmed and carrying
# confirmed_by, one exactly idempotency_mismatch - open enums; a 401, a 404, a 422; NO 429.
def test_h16_the_confirm_takes_no_body_and_answers_the_card_and_its_run() -> None:
    found = _counted(ROOT, "chat")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "POST", CONFIRM)
    if op is None:
        failures.append("no POST confirm operation")
        assert failures == []
        return
    if "requestBody" in op:
        failures.append("the confirm takes a requestBody")
    if op.get("x-kroker-principal") != "person":
        failures.append("the confirm is not x-kroker-principal: person")
    header = _header(op, "Idempotency-Key", base)
    if header is None or header.get("required") is not True:
        failures.append("the confirm takes no REQUIRED Idempotency-Key")
    if op.get("x-kroker-permission") != "chat.post":
        failures.append(f"the confirm's permission is {op.get('x-kroker-permission')!r}")
    description = op.get("description")
    if not (isinstance(description, str) and CARD_ACTION_PERMISSION_NAMED in description):
        failures.append("the confirm's description does not name the card action's permission")
    answer = _body_node(op, "200", ROOT)
    if answer is None or not _refers(
        answer[0], answer[1], _named(ROOT, "CardConfirmed").resolve(), "/CardConfirmed"
    ):
        failures.append("the confirm's 200 is not a $ref to CardConfirmed")
    confirmed = _wrapped(ROOT, "CardConfirmed")
    if confirmed is None:
        failures.append("components/schemas/chat/CardConfirmed.yaml holds no CardConfirmed mapping")
    else:
        pairs = _raw_props(confirmed[0], confirmed[1])
        if set(pairs) != {"card", "run"}:
            failures.append(f"CardConfirmed holds {sorted(pairs)}, not card and run")
        if not _pair_refers(
            pairs.get("card", ({}, confirmed[1])), _named(ROOT, "Card").resolve(), "/Card"
        ):
            failures.append("CardConfirmed's card is not a $ref to Card")
        if not _pair_refers(pairs.get("run", ({}, confirmed[1])), RUN, "/Run"):
            failures.append("CardConfirmed's run is not a $ref to work's Run")
    forbidden = code_property(op, "403", ROOT)
    if forbidden is None or forbidden[1] != FOUR_403:
        failures.append(f"the confirm's 403 admits {None if forbidden is None else forbidden[1]}")
    elif not _open_enum(forbidden[0]):
        failures.append("the confirm's 403 code is not an open enum")
    conflict = _body_node(op, "409", ROOT)
    members = _alternatives(conflict[0], conflict[1]) if conflict is not None else None
    if members is None or len(members) != 2:
        failures.append("the confirm's 409 is not two alternatives")
    else:
        admitted = [(_codes_of(schema, where), schema, where) for schema, where in members]
        values = sorted(sorted(codes) for codes, _, _ in admitted if codes is not None)
        if values != [["card_already_confirmed"], ["idempotency_mismatch"]]:
            failures.append(f"the confirm's two 409s admit {values}, not the two codes")
        for codes, schema, where in admitted:
            if codes == {"card_already_confirmed"}:
                if "confirmed_by" not in _props(schema, where):
                    failures.append("the card_already_confirmed 409 carries no confirmed_by")
            if codes is not None and not _open_enum(_prop(_props(schema, where), "code")):
                failures.append("a confirm's 409 code is not an open enum")
    for status in ("401", "404", "422"):
        if status not in _statuses(op):
            failures.append(f"the confirm documents no {status}")
    if "429" in _statuses(op):
        failures.append("the confirm documents a 429")
    assert failures == []


# H17 — D15: the cancel: NO requestBody; x-kroker-principal person; NO Idempotency-Key; a 200
# $ref-ing Card; a 403 of the four codes; ONE 409 admitting exactly card_already_confirmed; a 401,
# a 404, a 422; NO 429.
def test_h17_the_cancel_takes_no_body_and_no_key_and_answers_the_card() -> None:
    found = _counted(ROOT, "chat")
    base = _base(ROOT)
    failures: list[str] = []
    op = _find(found, "POST", CANCEL)
    if op is None:
        failures.append("no POST cancel operation")
        assert failures == []
        return
    if "requestBody" in op:
        failures.append("the cancel takes a requestBody")
    if op.get("x-kroker-principal") != "person":
        failures.append("the cancel is not x-kroker-principal: person")
    if _header(op, "Idempotency-Key", base) is not None:
        failures.append("the cancel takes an Idempotency-Key")
    answer = _body_node(op, "200", ROOT)
    if answer is None or not _refers(answer[0], answer[1], _named(ROOT, "Card").resolve(), "/Card"):
        failures.append("the cancel's 200 is not a $ref to Card")
    forbidden = code_property(op, "403", ROOT)
    if forbidden is None or forbidden[1] != FOUR_403:
        failures.append(f"the cancel's 403 admits {None if forbidden is None else forbidden[1]}")
    conflict = _body_node(op, "409", ROOT)
    codes = _codes_of(conflict[0], conflict[1]) if conflict is not None else None
    if codes != {"card_already_confirmed"}:
        failures.append(f"the cancel's 409 admits {codes}, not card_already_confirmed alone")
    for status in ("401", "404", "422"):
        if status not in _statuses(op):
            failures.append(f"the cancel documents no {status}")
    if "429" in _statuses(op):
        failures.append("the cancel documents a 429")
    assert failures == []


# H18 — D7: every response with content: a non-empty examples map of $refs into EXAMPLES that
# dereference to a value; every file under EXAMPLES: a real operation, a case naming a declared
# response; each of the ten a case named ok; every value validates against its response's
# dereferenced schema; every code in an example's value is of its response's enum; the set of
# x-kroker-scenario values COVERS the task line's eight, each exactly once, and names no id outside
# the spec's; the create's ok shows a card proposed and a thread.run_id null; the confirm's ok shows
# a run.source chat; the confirm's already-confirmed-409 names a confirmed_by; the post's ok shows
# kind person and the text "Add CSV export to billing".
def test_h18_the_examples_are_referenced_valid_and_cover_the_eight_scenarios() -> None:
    found = _counted(ROOT, "chat")
    failures: list[str] = []
    files = _example_files(ROOT)
    if not files:
        failures.append("the examples directory holds no file to walk")
    ids = {str(op.get("operationId")) for _, _, op in found}
    scenarios: list[str] = []
    values: dict[str, Any] = {}
    for file in files:
        document = load(file)
        operation_id = file.name.split(".", 1)[0]
        if operation_id not in ids:
            failures.append(f"{file.name} names no operation of the ten")
        if "value" not in document:
            failures.append(f"{file.name} holds no value")
        scenario = document.get("x-kroker-scenario")
        if isinstance(scenario, str):
            scenarios.append(scenario)
        values[file.name] = document.get("value")
    for method, path, op in found:
        operation_id = str(op.get("operationId"))
        for status, spelled in _responses(op).items():
            if not status.startswith(("2", "4", "5")):
                continue
            media = _media(spelled if isinstance(spelled, dict) else {})
            if media is None:
                failures.append(f"{method} {path} {status} spells no content")
                continue
            examples = media[1].get("examples") if isinstance(media[1], dict) else None
            if not isinstance(examples, dict) or not examples:
                failures.append(f"{method} {path} {status} holds no examples map")
                continue
            if status.startswith("2") and "ok" not in examples:
                failures.append(f"{operation_id} names no ok case")
            for case, ref in examples.items():
                target = ref.get("$ref") if isinstance(ref, dict) else None
                if not isinstance(target, str):
                    failures.append(f"{operation_id} {case} is not a $ref")
                    continue
                file_path, _ = _target_of(target, _at(ROOT, PATHS))
                if not file_path.is_file():
                    failures.append(f"{operation_id} {case} names no file: {target}")
                    continue
                schema, schema_file = _schema_at(op, status, ROOT) or ({}, _at(ROOT, PATHS))
                if file_path.name in values and values[file_path.name] is not None:
                    value = values[file_path.name]
                    inlined = _inline(schema, schema_file)
                    validator = jsonschema.Draft202012Validator(inlined)
                    for error in validator.iter_errors(value):
                        failures.append(f"{file_path.name} fails its schema: {error.message}")
                    codes = _code_values(inlined)
                    if isinstance(value, dict) and "code" in value and value["code"] not in codes:
                        failures.append(f"{file_path.name} code {value['code']!r} is not admitted")
    if sorted(scenarios) != sorted(set(scenarios)):
        failures.append(f"a scenario is named more than once: {sorted(scenarios)}")
    expected = task_scenarios(ROOT, TASK)
    if expected != set(REQUIRED_SCENARIOS):
        failures.append(f"the task line names {sorted(expected)}, not the eight")
    if not set(REQUIRED_SCENARIOS) <= set(scenarios):
        failures.append(f"the examples cover {sorted(set(scenarios))}, not the eight")
    stray = set(scenarios) - spec_scenarios(ROOT)
    if stray:
        failures.append(f"scenarios name ids outside the spec's: {sorted(stray)}")
    create = values.get("chat_createThread.ok.yaml")
    if not (
        isinstance(create, dict)
        and isinstance(create.get("card"), dict)
        and create["card"].get("state") == "proposed"
        and isinstance(create.get("thread"), dict)
        and create["thread"].get("run_id") is None
    ):
        failures.append("the create's ok does not show a proposed card and a null run_id")
    confirm = values.get("chat_confirmCard.ok.yaml")
    if not (
        isinstance(confirm, dict)
        and isinstance(confirm.get("run"), dict)
        and confirm["run"].get("source") == "chat"
    ):
        failures.append("the confirm's ok does not show a run with source chat")
    conflict = values.get("chat_confirmCard.already-confirmed-409.yaml")
    if not (isinstance(conflict, dict) and "confirmed_by" in conflict):
        failures.append("the confirm's already-confirmed-409 names no confirmed_by")
    post = values.get("chat_postMessage.ok.yaml")
    if not (
        isinstance(post, dict)
        and post.get("kind") == "person"
        and "Add CSV export to billing" in str(post.get("text"))
    ):
        failures.append("the post's ok is not Pat's person message")
    assert failures == []


# H19 — D6: every free-text string under the ten operations and the new schemas declares B, C or D;
# none declares A; every enum declares x-open-enum, a boolean; Principal, PageInfo, the two id nodes
# and work's Run are $ref'd; no new schema restates Principal's or PageInfo's fields; core's
# ProblemCode EQUALS the twenty-four of HEAD, engine_unavailable (CR-P3-06) and internal_error
# (CR-P3-15); the constant is test_chat's PROBLEM_CODES_NOW.
def test_h19_the_content_classes_the_shared_schemas_and_the_registry_hold() -> None:
    _counted(ROOT, "chat")
    failures: list[str] = []
    walked = 0
    reached: set[tuple[Path, str]] = set()
    for file, document in _documents(ROOT):
        for pointer, node in _dicts(document, ""):
            where = f"{file.name}{pointer}"
            if free_text(node):
                walked += 1
                marker = node.get(MARKER)
                if marker not in CLASSES:
                    failures.append(f"{where} is free text and declares {marker!r}, not B, C or D")
            if "enum" in node and not isinstance(node.get("x-open-enum"), bool):
                failures.append(f"{where} is an enum and declares no boolean x-open-enum")
            ref = node.get("$ref")
            if isinstance(ref, str):
                reached.add(_target_of(ref, file))
    if walked == 0:
        failures.append("the walk finds no free text")
    for target, pointer in (
        (CORE, "/Principal"),
        (CORE, "/PageInfo"),
        (RUN_CARD, "/RunCard/properties/id"),
        (PROJECT, "/Project/properties/id"),
        (RUN, "/Run"),
    ):
        if (target.resolve(), pointer) not in reached:
            failures.append(f"nothing $refs {target.name}{pointer}")
    request = _wrapped(ROOT, "PostMessageRequest")
    if request is None:
        failures.append("components/schemas/chat/PostMessageRequest.yaml holds no mapping")
    else:
        text_bound = _prop(_props(request[0], request[1]), "text").get("maxLength")
        if text_bound != 4000 or isinstance(text_bound, bool):
            failures.append(f"PostMessageRequest.text's maxLength is {text_bound!r}, not 4000")
    card = _wrapped(ROOT, "Card")
    if card is None:
        failures.append("components/schemas/chat/Card.yaml holds no Card mapping")
    else:
        rows = _prop(_props(card[0], card[1]), "rows")
        items = rows.get("items")
        marker = items.get(MARKER) if isinstance(items, dict) else None
        if marker == "D":
            failures.append("Card.rows' items are class D; a class D row is refused")
    core = load(CORE)
    registry = core.get("ProblemCode", {}).get("enum")
    registered = {str(item) for item in registry} if isinstance(registry, list) else set()
    if registered != PROBLEM_CODES_NOW:
        failures.append(
            "core's ProblemCode is not the twenty-four of HEAD plus the 503 and the 500"
        )
    assert failures == []


# H20 — the frozen models, read from Python: sdlc.contracts.published's PublishedMessage has a field
# text; CardAction and ProposedCard are exported by published; EventHintCardProposed and
# EventHintMessagePosted are exported by hints and each carries thread_id (D12, D14: the wires of
# the published twin, never a retyped model).
def test_h20_the_frozen_models_are_the_published_twins_and_the_hints_carry_the_thread() -> None:
    failures: list[str] = []
    if "text" not in published.PublishedMessage.model_fields:
        failures.append("PublishedMessage has no field text")
    for name in ("CardAction", "ProposedCard"):
        if name not in published.__all__:
            failures.append(f"published does not export {name}")
    for name in ("EventHintCardProposed", "EventHintMessagePosted"):
        if name not in hints.__all__:
            failures.append(f"hints does not export {name}")
            continue
        model = getattr(hints, name)
        if "thread_id" not in model.model_fields:
            failures.append(f"{name} carries no thread_id")
    assert failures == []


# H21 — D17: test_chat.py's rows open on len(operations(root, "chat")) == 10 (COUNT is ten);
# ACTION_PATHS EQUALS the path file's keys, read not typed; the other two files import their reader
# from tests.contracts.test_chat by name and define no reader of their own; no helper module
# stands beside the four files; the four files stand (the chaos file is qa-chaos's).
def test_h21_the_premises_are_the_reader_and_the_files_it_names() -> None:
    failures: list[str] = []
    if COUNT != 10:
        failures.append(f"the reader's COUNT is {COUNT}, not ten")
    keys = tuple(str(key) for key in load(_at(ROOT, PATHS)))
    if ACTION_PATHS != keys:
        failures.append("ACTION_PATHS is not the path file's keys")
    for file in FILES:
        if not file.is_file():
            failures.append(f"{file.relative_to(ROOT).as_posix()} is not in the tree")
    reader = ast.parse((ROOT / "tests" / "contracts" / "test_chat.py").read_text(encoding="utf-8"))
    reader_names = {node.name for node in reader.body if isinstance(node, ast.FunctionDef)}
    for name in ("test_chat_documents.py", "test_chat_cards.py"):
        path = ROOT / "tests" / "contracts" / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if "from tests.contracts.test_chat import (" not in text:
            failures.append(f"{name} does not import its reader from tests.contracts.test_chat")
        tree = ast.parse(text)
        own = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        clashes = sorted(own & reader_names)
        if clashes:
            failures.append(f"{name} defines reader functions of its own: {clashes}")
    helpers = sorted(
        path.name
        for path in (ROOT / "tests" / "contracts").glob("*chat*.py")
        if path.name not in {file.name for file in FILES}
    )
    if helpers:
        failures.append(f"helper modules stand beside the files: {helpers}")
    assert failures == []


# H22 — G6: each of the four files stands under 1000 lines, and .file-size-baseline.json names none
# of them.
def test_h22_every_chat_file_holds_under_the_ceiling_and_the_baseline_names_none() -> None:
    failures: list[str] = []
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    for file in FILES:
        if not file.is_file():
            failures.append(f"{file.relative_to(ROOT).as_posix()} is not in the tree")
            continue
        lines = len(file.read_text(encoding="utf-8").splitlines())
        if lines >= 1000:
            failures.append(f"{file.name} holds {lines} lines, not under 1000")
        if file.relative_to(ROOT).as_posix() in baseline:
            failures.append(f"the baseline names {file.name}")
    assert failures == []
