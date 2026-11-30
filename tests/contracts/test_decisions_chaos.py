"""The decisions documents, the refusals: what the rows H01 to H16 must not let pass (T048).

Complements `test_decisions.py` and `test_decisions_documents.py`, the happy rows and, in the
first, the reader. This file pins C01 to C36 of Part D of the contract
`.workspace/tmp/2026-11-30-p7-T048-contract.md`, written by qa-chaos. Each row copies what the
reader reads under `tmp_path`, redirects the first file's path constants and `_at` (on both happy
modules) to that copy, first shows that the happy row it names passes there unedited, then puts one
claim on the copy and requires that row to fail. The tree's files are only read.
"""

import copy
import re
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts import test_decisions as reader
from tests.contracts import test_decisions_documents as documents
from tests.contracts.test_decisions import (
    _child,
    _example_files,
    _key,
    _locate,
    _media,
    _walk,
    deref,
    load,
)
from tests.contracts.test_decisions import (
    test_h01_the_path_file_holds_the_roots_references_and_the_inventorys_paths as h01,
)
from tests.contracts.test_decisions import (
    test_h02_the_operations_are_the_inventory_rows as h02,
)
from tests.contracts.test_decisions import (
    test_h03_each_operation_declares_what_the_conventions_require as h03,
)
from tests.contracts.test_decisions import (
    test_h04_the_marks_are_the_inventorys_and_the_parity_routes_are_carried as h04,
)
from tests.contracts.test_decisions import (
    test_h05_the_answer_takes_the_key_and_documents_a_conflict_and_no_other_does as h05,
)
from tests.contracts.test_decisions import (
    test_h06_every_operation_documents_a_401_and_none_is_public as h06,
)
from tests.contracts.test_decisions import (
    test_h07_each_permission_is_its_inventory_rows_and_an_oracle_key as h07,
)
from tests.contracts.test_decisions import (
    test_h08_the_answer_refuses_four_ways_and_no_other_operation_refuses as h08,
)
from tests.contracts.test_decisions import (
    test_h09_the_answer_conflicts_two_ways_as_an_open_enum as h09,
)
from tests.contracts.test_decisions_documents import (
    test_h10_the_card_carries_its_ids_refs_fields_and_classes as h10,
)
from tests.contracts.test_decisions_documents import (
    test_h11_the_list_takes_its_parameters_and_pages_by_the_envelope as h11,
)
from tests.contracts.test_decisions_documents import (
    test_h12_the_request_names_the_version_and_the_outcome_and_no_other as h12,
)
from tests.contracts.test_decisions_documents import (
    test_h13_the_result_is_won_or_late_and_names_the_winning_record as h13,
)
from tests.contracts.test_decisions_documents import (
    test_h14_the_examples_are_referenced_named_and_valid as h14,
)
from tests.contracts.test_decisions_documents import (
    test_h15_the_scenarios_cover_the_fifteen_and_the_cards_cover_each_kind as h15,
)
from tests.contracts.test_decisions_documents import (
    test_h16_the_content_classes_hold_and_the_shared_schemas_are_referenced as h16,
)

Row = Callable[[], object]
LIST = (reader.LIST_PATH, "get")
GET = (reader.GET_PATH, "get")
ANSWER = (reader.ANSWER_PATH, "post")
MOVED = "/proposals/{proposal_id}/answer"
REQUEST = (*ANSWER, "requestBody", "content", "application/json", "schema")


def _copied(root: Path, path: Path) -> Path:
    """`_at` while redirected: the constants name the copy already, whatever `root` a default
    bound at import still holds."""
    return path


def _room(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A copy of what the rows read, under `tmp_path`, and the reader redirected to it. What
    today's tree does not hold is not copied: the happy row's premise says so."""
    tree = reader.ROOT
    room = tmp_path.resolve() / "room"
    sources = (reader.OPENAPI.parent, reader.EXAMPLES.parent, reader.PERMISSIONS, reader.SPEC)
    for source in sources:
        target = room / source.relative_to(tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target)
        elif source.is_file():
            shutil.copyfile(source, target)
    monkeypatch.setattr(reader, "CORE", room / reader.CORE.relative_to(tree))
    monkeypatch.setattr(reader, "EXAMPLES", room / reader.EXAMPLES.relative_to(tree))
    monkeypatch.setattr(reader, "INVENTORY", room / reader.INVENTORY.relative_to(tree))
    monkeypatch.setattr(reader, "OPENAPI", room / reader.OPENAPI.relative_to(tree))
    monkeypatch.setattr(reader, "PATHS", room / reader.PATHS.relative_to(tree))
    monkeypatch.setattr(reader, "PERMISSIONS", room / reader.PERMISSIONS.relative_to(tree))
    monkeypatch.setattr(reader, "SCHEMAS", room / reader.SCHEMAS.relative_to(tree))
    monkeypatch.setattr(reader, "SPEC", room / reader.SPEC.relative_to(tree))
    monkeypatch.setattr(reader, "TASKS", room / reader.TASKS.relative_to(tree))
    monkeypatch.setattr(reader, "ROOT", room)
    monkeypatch.setattr(reader, "_at", _copied)
    monkeypatch.setattr(documents, "_at", _copied)


def _refused(name: str, row: Row, claim: str) -> None:
    """The happy row must now fail; a return is reported with the row and the claim."""
    with pytest.raises(AssertionError):
        returned = row()
        pytest.fail(f"{name} is expected to fail where {claim}; it returned {returned!r}")


def _inside(file: Path) -> Path:
    """`file`, asserted to lie in the copy: nothing of the tree's is written."""
    tree = Path(__file__).resolve().parents[2]
    assert reader.ROOT != tree and file.resolve().is_relative_to(reader.ROOT), f"{file}: not a copy"
    return file


def _save(file: Path, document: object) -> None:
    text = yaml.safe_dump(document, sort_keys=False, allow_unicode=True)
    _inside(file).write_text(text, encoding="utf-8")


@contextmanager
def _editing(file: Path) -> Iterator[dict[str, Any]]:
    """The copy's document at `file`, written back on leaving."""
    document = load(file)
    yield document
    _save(file, document)


def _site(*keys: str) -> tuple[Path, list[str]]:
    """Where the node at `keys` of the path file really lies: its file and its keys there, every
    `$ref` met on the way followed."""
    file: Path = reader.PATHS
    node: Any = load(file)
    trail: list[str] = []
    for key in (*keys, None):
        while isinstance(node, dict) and "$ref" in node:
            node, file, pointer = _locate(node["$ref"], file)
            trail = [_key(part) for part in pointer.split("/") if part]
        if key is None:
            break
        child = _child(node, key)
        assert child, f"premise of the claim: no {key!r} on the way {keys}, returned {node!r}"
        trail.append(key)
        node = child[1]
    return file, trail


@contextmanager
def _spot(*keys: str) -> Iterator[Any]:
    """The node at `keys` of the path file, in whichever file holds it, written back on leaving."""
    file, trail = _site(*keys)
    with _editing(file) as document:
        node: Any = document
        for key in trail:
            node = node[
                int(key) if isinstance(node, list) else next(k for k in node if str(k) == key)
            ]
        yield node


def _body(operation: tuple[str, str], status: str) -> tuple[str, ...]:
    """The keys from the path file's root to the body schema of the response at `status`."""
    keys = (*operation, "responses", status)
    with _spot(*keys) as response:
        chosen = _media(response)
    assert chosen, f"premise of the claim: the {status} has no content, returned {response}"
    return (*keys, "content", chosen[0], "schema")


@contextmanager
def _card() -> Iterator[dict[str, Any]]:
    """The properties of the card, GET's 200, as the file holding it spells them."""
    with _spot(*_body(GET, "200"), "properties") as properties:
        yield properties


def _status(operation: dict[str, Any], status: str) -> Any:
    """The key the operation's responses hold for `status` (YAML may make it an int)."""
    keys = [key for key in operation["responses"] if str(key) == status]
    assert keys, f"premise of the claim: no response {status}, returned {operation['responses']}"
    return keys[0]


def _without_status(operation: tuple[str, str], status: str) -> str:
    """The response at `status` removed from the operation; the claim, said."""
    with _spot(*operation) as declared:
        del declared["responses"][_status(declared, status)]
    return f"the {status} is removed from {operation}"


def _parameter(operation: tuple[str, str], name: str) -> int:
    """The place of the operation's parameter `name` in its list."""
    with _spot(*operation) as declared:
        spelled = declared.get("parameters", [])
    names = [deref(item, reader.PATHS).get("name") for item in spelled]
    assert name in names, f"premise of the claim: no parameter {name}, returned {names}"
    return names.index(name)


def _optional(operation: tuple[str, str], name: str) -> None:
    """The parameter `name`, spelled in the operation in its place, no longer required."""
    place = _parameter(operation, name)
    with _spot(*operation) as declared:
        spelled = list(declared["parameters"])
        spelled[place] = {**deref(spelled[place], reader.PATHS), "required": False}
        declared["parameters"] = spelled


def _codes(schema: dict[str, Any]) -> dict[str, Any]:
    """The one `code` property under `schema` that holds an enum."""
    found = []
    for _, _, mapping in _walk(schema, reader.PATHS, ""):
        properties = mapping.get("properties")
        code = properties.get("code") if isinstance(properties, dict) else None
        if isinstance(code, dict) and "enum" in code:
            found.append(code)
    assert len(found) == 1, f"premise of the claim: one code enum, returned {found}"
    return found[0]


def _examples(operation_id: str, wanted: Callable[[dict[str, Any]], bool]) -> list[Path]:
    """The operation's example files whose document `wanted` takes; at least one."""
    files = [
        file
        for file in _example_files(reader.ROOT, reader.DOMAIN)
        if file.name.startswith(f"{operation_id}.") and wanted(load(file))
    ]
    assert files, f"premise of the claim: no such example of {operation_id}, returned {files}"
    return files


def _held(example: dict[str, Any], key: str) -> object:
    """What the example's value holds under `key`; None when the value is no mapping."""
    value = example.get("value")
    return value.get(key) if isinstance(value, dict) else None


# C01 — an operation removed from decisions (the get): H02 fails.
def test_c01_an_operation_removed_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h02()
    with _editing(reader.PATHS) as document:
        del document[reader.GET_PATH]["get"]
    _refused("H02", h02, "decisions_getDecision is removed from the path file")


# C02 — an operation renamed, to a name of another domain: H02 and H03 fail.
def test_c02_an_operation_renamed_is_refused_by_both_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h02()
    h03()
    with _spot(*GET) as operation:
        operation["operationId"] = "inbox_getDecision"
    claim = "decisions_getDecision is renamed inbox_getDecision"
    _refused("H02", h02, claim)
    _refused("H03", h03, claim)


# C03 — the answer moved under /proposals, T049's: H01 and H02 fail.
def test_c03_the_answer_moved_under_proposals_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h01()
    h02()
    with _editing(reader.PATHS) as document:
        document[MOVED] = document[reader.ANSWER_PATH]
        document[reader.ANSWER_PATH] = {}
    claim = f"the answer is moved under {MOVED}"
    _refused("H01", h01, claim)
    _refused("H02", h02, claim)


# C04 — the permissions of the list and the answer swapped: H07 fails.
def test_c04_a_permission_swapped_between_two_rows_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h07()
    with _spot(*LIST) as listing:
        first = listing["x-kroker-permission"]
    with _spot(*ANSWER) as answer:
        second, answer["x-kroker-permission"] = answer["x-kroker-permission"], first
    with _spot(*LIST) as listing:
        listing["x-kroker-permission"] = second
    _refused("H07", h07, f"the list holds {second!r} and the answer {first!r}")


# C05 — a permission of neither oracle map: the copy's oracle loses `decision.answer`, so the
# operation still equals its inventory row and only the oracle's check can refuse.
def test_c05_a_permission_of_neither_oracle_map_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h07()
    with _editing(reader.PERMISSIONS) as oracle:
        del oracle["permissions"]["decision.answer"]
    _refused("H07", h07, "decision.answer is a key of neither oracle map")


# C06 — x-kroker-principal removed from the answer: H04 fails.
def test_c06_the_answer_without_its_principal_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    with _spot(*ANSWER) as answer:
        del answer["x-kroker-principal"]
    _refused("H04", h04, "x-kroker-principal is removed from the answer")


# C07 — x-kroker-parity removed from the list: H04 fails.
def test_c07_the_list_without_its_parity_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    with _spot(*LIST) as listing:
        del listing[reader.PARITY]
    _refused("H04", h04, "x-kroker-parity is removed from the list")


# C08 — the decide path dropped from the answer's parity, the answer path left alone, as a list
# of one and as a bare string: H04 fails on each.
def test_c08_the_answers_parity_without_the_decide_path_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    for left in (["/runs/{run_id}/answer"], "/runs/{run_id}/answer"):
        with _spot(*ANSWER) as answer:
            answer[reader.PARITY] = left
        _refused("H04", h04, f"the answer's parity is {left!r}")


# C09 — a third route added to the answer's parity list: H04 fails.
def test_c09_a_third_route_on_the_answers_parity_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    with _spot(*ANSWER) as answer:
        answer[reader.PARITY] = [*answer[reader.PARITY], "/inbox"]
    _refused("H04", h04, "/inbox is added to the answer's parity list")


# C10 — x-kroker-starts-work set on the answer: H04 fails.
def test_c10_the_answer_marked_as_starting_work_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    with _spot(*ANSWER) as answer:
        answer["x-kroker-starts-work"] = True
    _refused("H04", h04, "the answer declares x-kroker-starts-work: true")


# C11 — If-Match added to the answer: H04 fails.
def test_c11_if_match_on_the_answer_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    header = {
        "name": "If-Match",
        "in": "header",
        "required": True,
        "schema": {"type": "string", reader.MARKER: "D"},
    }
    with _spot(*ANSWER) as answer:
        answer["parameters"] = [*answer.get("parameters", []), header]
    _refused("H04", h04, "the answer takes If-Match")


# C12 — a 412 added to the answer: H04 fails.
def test_c12_a_412_on_the_answer_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h04()
    with _spot(*ANSWER) as answer:
        answer["responses"]["412"] = copy.deepcopy(answer["responses"][_status(answer, "409")])
    _refused("H04", h04, "the answer documents a 412")


# C13 — Idempotency-Key made optional on the answer: H05 fails.
def test_c13_an_optional_idempotency_key_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h05()
    _optional(ANSWER, "Idempotency-Key")
    _refused("H05", h05, "the answer's Idempotency-Key is not required")


# C14 — the 409 removed from the answer: H05 and H09 fail.
def test_c14_the_answer_without_its_409_is_refused_by_both_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h05()
    h09()
    claim = _without_status(ANSWER, "409")
    _refused("H05", h05, claim)
    _refused("H09", h09, claim)


# C15 — the 401 removed from the get: H06 fails.
def test_c15_the_get_without_its_401_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h06()
    _refused("H06", h06, _without_status(GET, "401"))


# C16 — automation_context dropped from the answer's 403 enum: H08 fails.
def test_c16_a_403_without_automation_context_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h08()
    with _spot(*_body(ANSWER, "403")) as schema:
        code = _codes(schema)
        code["enum"] = [value for value in code["enum"] if value != "automation_context"]
    _refused("H08", h08, "the answer's 403 no longer admits automation_context")


# C17 — scope_missing added to the answer's 403 enum: H08 fails.
def test_c17_a_403_admitting_a_fifth_code_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h08()
    with _spot(*_body(ANSWER, "403")) as schema:
        code = _codes(schema)
        code["enum"] = [*code["enum"], "scope_missing"]
    _refused("H08", h08, "the answer's 403 also admits scope_missing")


# C18 — a 403 added to the list: H11 fails.
def test_c18_a_403_on_the_list_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h11()
    with _spot(*ANSWER) as answer:
        forbidden = copy.deepcopy(answer["responses"][_status(answer, "403")])
    with _spot(*LIST) as listing:
        listing["responses"]["403"] = forbidden
    _refused("H11", h11, "the list documents a 403")


# C19 — `tab` made optional: H11 fails.
def test_c19_an_optional_tab_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h11()
    _optional(LIST, "tab")
    _refused("H11", h11, "the list's tab is not required")


# C20 — a third tab `all` added to the enum: H11 fails.
def test_c20_a_third_tab_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h11()
    place = str(_parameter(LIST, "tab"))
    with _spot(*LIST, "parameters", place, "schema") as schema:
        schema["enum"] = [*schema["enum"], "all"]
    _refused("H11", h11, "the list's tab also takes all")


# C21 — the kinds retyped beside the card's `$ref`. As sibling keys H16 fails (H10 reads the
# `$ref` alone there); as an allOf of the `$ref` and the retyped enum H10 and H16 both fail.
def test_c21_the_kinds_retyped_beside_the_reference_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    h16()
    kinds = list(load(reader.CORE)["DecisionKind"]["enum"])
    retyped = {"type": "string", "enum": kinds, "x-open-enum": True}
    with _card() as properties:
        reference = properties["kind"]
        properties["kind"] = {**reference, **retyped}
    _refused("H16", h16, "the card's kind retypes the kinds as siblings of its $ref")
    with _card() as properties:
        properties["kind"] = {"allOf": [reference, retyped]}
    claim = "the card's kind composes its $ref with a retyped enum of the kinds"
    _refused("H10", h10, claim)
    _refused("H16", h16, claim)


# C22 — `title` marked D: H10 fails.
def test_c22_a_title_marked_d_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    with _card() as properties:
        properties["title"] = {**properties["title"], reader.MARKER: "D"}
    _refused("H10", h10, "the card's title is of class D")


# C23 — `zone` dropped from a fact, its text left alone: H10 fails.
def test_c23_a_fact_without_its_zone_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    with _spot(*_body(GET, "200"), "properties", "facts", "items") as fact:
        fact["properties"] = {k: v for k, v in fact["properties"].items() if k != "zone"}
        fact["required"] = [name for name in fact.get("required", []) if name != "zone"]
    _refused("H10", h10, "a fact holds its text and no zone")


# C24 — `state` made open: H10 fails.
def test_c24_an_open_state_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    with _card() as properties:
        properties["state"] = {**properties["state"], "x-open-enum": True}
    _refused("H10", h10, "the card's state declares x-open-enum: true")


# C25 — `decision_version` made a string: H12 fails.
def test_c25_a_string_decision_version_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h12()
    with _spot(*REQUEST, "properties") as properties:
        properties["decision_version"] = {"type": "string", reader.MARKER: "D"}
    _refused("H12", h12, "decision_version is a string of its own")


# C26 — `outcome` made an enum of approve and reject: H12 fails.
def test_c26_an_enumerated_outcome_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h12()
    with _spot(*REQUEST, "properties") as properties:
        added = {"enum": ["approve", "reject"], "x-open-enum": False}
        properties["outcome"] = {**properties["outcome"], **added}
    _refused("H12", h12, "outcome is an enum of approve and reject")


# C27 — `text` made required on every answer: H12 fails.
def test_c27_a_required_text_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h12()
    with _spot(*REQUEST) as request:
        request["required"] = [*request["required"], "text"]
    _refused("H12", h12, "the request requires text")


# C28 — a third result `refused`: H13 fails.
def test_c28_a_third_result_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h13()
    with _spot(*_body(ANSWER, "200"), "properties") as properties:
        values = [*properties["result"]["enum"], "refused"]
        properties["result"] = {**properties["result"], "enum": values}
    _refused("H13", h13, "result also takes refused")


# C29 — `winner` made nullable, by OpenAPI 3.1's oneOf with null: H13 fails.
def test_c29_a_nullable_winner_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h13()
    with _spot(*_body(ANSWER, "200"), "properties") as properties:
        properties["winner"] = {"oneOf": [properties["winner"], {"type": "null"}]}
    _refused("H13", h13, "winner may be null")


# C30 — an example of the answer's 403 whose code is not_found: H14 fails.
def test_c30_an_example_with_a_code_outside_its_enum_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h14()
    forbidden = [
        file
        for file in _examples("decisions_answerDecision", lambda doc: bool(_held(doc, "code")))
        if "403" in re.split(r"[-.]", file.name)
    ]
    assert forbidden, f"premise of the claim: no 403 example of the answer, returned {forbidden}"
    with _editing(forbidden[0]) as example:
        example["value"] = {**example["value"], "code": "not_found"}
    _refused("H14", h14, f"{forbidden[0].name} holds the code not_found")


# C31 — an example naming a scenario id that no spec defines, AS-DEC-012, a neighbouring spelling of
# AS-DEC-12 (the list's ok, copied; the fifteen stay covered): H15 fails.
def test_c31_a_scenario_no_spec_defines_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    undefined = "AS-DEC-012"
    defined = reader.spec_scenarios(reader.ROOT)
    assert "AS-DEC-12" in defined and undefined not in defined, (
        f"premise of the claim: AS-DEC-12 defined and {undefined} not, returned {sorted(defined)}"
    )
    listed = load(reader.EXAMPLES / "decisions_listDecisions.ok.yaml")
    surplus = reader.EXAMPLES / "decisions_listDecisions.surplus.yaml"
    _save(surplus, {**listed, "x-kroker-scenario": undefined})
    _refused("H15", h15, f"an example names {undefined}, which no spec defines")


# C32 — one of the fifteen with no file naming it: H15 fails.
def test_c32_a_scenario_with_no_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    named = [
        file
        for file in _example_files(reader.ROOT, reader.DOMAIN)
        if load(file).get("x-kroker-scenario") == "AS-DEC-12"
    ]
    assert named, f"premise of the claim: no file names AS-DEC-12, returned {named}"
    for file in named:
        with _editing(file) as example:
            del example["x-kroker-scenario"]
    _refused("H15", h15, "no example names AS-DEC-12")


# C33 — a kind of the catalogue with no card among the get's examples: H15 fails. The cards of
# that kind keep their files and scenarios and become another kind's.
def test_c33_a_kind_with_no_card_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h15()
    kind = "brain.revert_protected"
    cards = _examples("decisions_getDecision", lambda doc: _held(doc, "kind") == kind)
    for file in cards:
        with _editing(file) as example:
            example["value"] = {**example["value"], "kind": "clarify"}
    _refused("H15", h15, f"no card of the get's examples is of kind {kind}")


# C34 — x-open-enum removed from routed_role's enum: H16 fails.
def test_c34_an_enum_without_x_open_enum_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h16()
    with _card() as properties:
        role = properties["routed_role"]
        properties["routed_role"] = {k: v for k, v in role.items() if k != "x-open-enum"}
    _refused("H16", h16, "routed_role's enum declares no x-open-enum")


# C35 — the card's `label` marked B: H10 fails.
def test_c35_a_label_marked_b_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _room(tmp_path, monkeypatch)
    h10()
    with _card() as properties:
        properties["label"] = {**properties["label"], reader.MARKER: "B"}
    _refused("H10", h10, "the card's label is of class B")


# C36 — the winner's record restates Principal's fields beside the `$ref`: H16 fails.
def test_c36_principal_restated_beside_its_reference_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(tmp_path, monkeypatch)
    h16()
    fields = load(reader.CORE)["Principal"]["properties"]
    restated = {name: {"type": "string", reader.MARKER: "D"} for name in fields}
    with _spot(*_body(ANSWER, "200"), "properties", "winner", "properties") as record:
        record["principal"] = {**record["principal"], "type": "object", "properties": restated}
    _refused("H16", h16, "the record restates Principal's fields beside the $ref")
