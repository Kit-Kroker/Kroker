"""The engine-contract drift check: `sdlc.contracts.hints.EventHint` against `core.yaml#/EventHint`.

This file pins `scripts/contracts/engine_drift.py` against the T038 contract
(`.workspace/tmp/2026-11-28-p7-T038-contract.md`), Part D's happy rows H01-H23: the set-aside
constant and the five pairs (D1), the normalisation (D2), the lines and the last line (D3-D5),
the batch's items, the wrapper's step (D6) and the ASCII-only output (D8). The live pair compares
the hints schema with the core document; each declared pair is compared once its ingest body
exists (T067). H01-H23 are written by qa-happy (T038); the refusals (C01-C25) are written by
qa-chaos in this same file, after these rows. The check and the wrapper are imported inside
`_drift()` and `_wrapper()`, never at the top of the file, so that red is one failure per test,
each with its type.
"""

import json
import os
import re
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "engine-contract drift: "
CORE_WHERE = "api/control-plane/components/schemas/core/core.yaml#/EventHint"
NOT_IN_INGEST = "is not in api/ingest/openapi.yaml yet (T067)"
EQUAL_EVENT_HINT = f"{PREFIX}EventHint equals {CORE_WHERE}"
ITEMS_REF = {"$ref": "../control-plane/components/schemas/core/core.yaml#/EventHint"}


def _drift():
    """The engine-contract check, imported inside each test: red is one failure per test."""
    from scripts.contracts import engine_drift

    return engine_drift


def _wrapper():
    """The wrapper, imported inside each test after the check: red is one failure per test."""
    import scripts.check_contracts as check_contracts

    return check_contracts


def ingest(**bodies) -> dict:
    """A stand-in ingest document: each keyword an operationId, its value the body's schema."""
    return {
        "paths": {
            f"/{operation_id}": {
                "post": {
                    "operationId": operation_id,
                    "requestBody": {"content": {"application/json": {"schema": body}}},
                }
            }
            for operation_id, body in bodies.items()
        }
    }


def core() -> dict:
    """The control plane's core document, read from its file each time it is asked for."""
    drift = _drift()
    return drift.load_document(drift.CORE)


# H01 — D1 (F-T67-a): SET_ASIDE holds the two lint extensions; the five pairs in D1's order.
def test_h01_the_set_aside_constant_and_the_five_pairs_in_their_order():
    drift = _drift()
    assert drift.SET_ASIDE == frozenset({"x-kroker-content-class", "x-open-enum"})
    assert [pair.name for pair in drift.PAIRS] == [
        "EventHint",
        "hints_postHints",
        "published_postMessage",
        "published_postCard",
        "published_postProposal",
    ]
    assert [pair.model.__name__ for pair in drift.PAIRS] == [
        "EventHint",
        "EventHint",
        "PublishedMessage",
        "ProposedCard",
        "PublishedProposal",
    ]


# H02 — D4: the live pair, on the real files, equals: one line, no difference, nothing waiting.
def test_h02_the_live_pair_equals_on_the_real_files():
    drift = _drift()
    assert drift.check_pair(drift.PAIRS[0]) == ([EQUAL_EVENT_HINT], 0, False)


# H03 — D4, D5 (F-T67-c): main() on the real files returns 0 and prints all 5 pairs equal.
def test_h03_main_on_the_real_files_returns_zero_and_prints_its_six_lines(capsys):
    drift = _drift()
    assert drift.main() == 0
    assert capsys.readouterr().out.splitlines() == [
        EQUAL_EVENT_HINT,
        f"{PREFIX}hints_postHints equals api/ingest/openapi.yaml#hints_postHints",
        f"{PREFIX}published_postMessage equals api/ingest/openapi.yaml#published_postMessage",
        f"{PREFIX}published_postCard equals api/ingest/openapi.yaml#published_postCard",
        f"{PREFIX}published_postProposal equals api/ingest/openapi.yaml#published_postProposal",
        f"{PREFIX}5 of 5 pairs equal; 0 waiting for T067",
    ]


# H04 — D2 (e): with SET_ASIDE empty, the live pair differs in exactly the eight members' run_id
# marks, each path under its member's name in the document's own ref form.
def test_h04_the_residual_of_m6_is_eight_lines_when_the_mark_is_not_set_aside(monkeypatch):
    drift = _drift()
    monkeypatch.setattr(drift, "SET_ASIDE", frozenset())
    result = drift.check_pair(drift.PAIRS[0])
    names = [ref["$ref"].rsplit("/", 1)[-1] for ref in core()["EventHint"]["oneOf"]]
    expected = [
        f"{PREFIX}EventHint differs from {CORE_WHERE} at #/{name}"
        f'.properties.run_id.x-kroker-content-class: only the document has it - "D"'
        for name in names
    ]
    assert result.differences == 8
    assert sorted(result.lines) == sorted(expected)


# H05 — D2 (b): a $ref in any of its three forms reads as its last segment; its siblings stay.
def test_h05_a_refs_form_is_not_a_difference_and_its_siblings_stay():
    drift = _drift()
    cases = (
        ({"$ref": "#/$defs/Name"}, {"$ref": "Name"}),
        ({"$ref": "#/Name"}, {"$ref": "Name"}),
        ({"$ref": "../core/core.yaml#/Name"}, {"$ref": "Name"}),
        ({"$ref": "#/Name", "description": "d"}, {"$ref": "Name"}),
    )
    for document, emitted in cases:
        normal = drift.normalise(document)
        assert drift.differences(normal, drift.normalise(emitted)) == [], document


# H06 — D2 (a): title, description and default are dropped as a schema's own keys, whatever value.
def test_h06_title_description_and_default_are_not_differences():
    drift = _drift()
    for key, value in (("title", "T"), ("description", "D"), ("default", "x"), ("default", None)):
        document = drift.normalise({key: value, "type": "string"})
        assert drift.differences(document, drift.normalise({"type": "string"})) == [], key


# H07 — D2 (c): a field outside `required` whose anyOf is [S, null] with default null reads as S.
def test_h07_the_optional_null_branch_is_folded():
    drift = _drift()
    document = {
        "type": "object",
        "required": ["a"],
        "properties": {"a": {"type": "string"}, "b": {"type": "integer"}},
    }
    emitted = {
        "type": "object",
        "required": ["a"],
        "properties": {
            "a": {"type": "string"},
            "b": {
                "anyOf": [{"type": "integer"}, {"type": "null"}],
                "default": None,
                "title": "B",
            },
        },
    }
    assert drift.differences(drift.normalise(document), drift.normalise(emitted)) == []


# H08 — D2 (d): required is compared as a set of names, so its order does not matter.
def test_h08_required_is_compared_as_a_set():
    drift = _drift()
    document = drift.normalise({"required": ["b", "a"]})
    assert drift.differences(document, drift.normalise({"required": ["a", "b"]})) == []


# H09 — D2 (d): oneOf is a set of the names its refs reduce to; the mapping is a mapping of tag
# to name, so both orders agree.
def test_h09_oneof_is_a_set_of_names_and_the_mapping_is_a_mapping():
    drift = _drift()
    document = {
        "oneOf": [{"$ref": "#/B"}, {"$ref": "#/A"}],
        "discriminator": {"propertyName": "t", "mapping": {"b": "#/B", "a": "#/A"}},
    }
    emitted = {
        "oneOf": [{"$ref": "A"}, {"$ref": "B"}],
        "discriminator": {"propertyName": "t", "mapping": {"a": "A", "b": "B"}},
    }
    assert drift.differences(drift.normalise(document), drift.normalise(emitted)) == []


# H10 — D2 (e): the one name SET_ASIDE holds is dropped; with it empty the same key is a difference.
def test_h10_the_named_extension_is_set_aside_and_nothing_else_is_by_prefix(monkeypatch):
    drift = _drift()
    document = {"type": "string", "x-kroker-content-class": "D"}
    emitted = {"type": "string"}
    assert drift.differences(drift.normalise(document), drift.normalise(emitted)) == []
    monkeypatch.setattr(drift, "SET_ASIDE", frozenset())
    assert drift.differences(drift.normalise(document), drift.normalise(emitted)) == [
        drift.Difference("$.x-kroker-content-class", "D", drift.MISSING)
    ]


# H11 — D3: a difference's line names its pair, its where and its path, and holds both values.
def test_h11_a_differences_line_names_its_path_and_both_values():
    drift = _drift()
    difference = drift.Difference("$.properties.project_id.pattern", "^prj_", "^pr")
    assert drift.difference_line("EventHint", "core.yaml#/EventHint", difference) == (
        "engine-contract drift: EventHint differs from core.yaml#/EventHint "
        'at $.properties.project_id.pattern: the document "^prj_" | the emitted "^pr"'
    )


# H12 — D3: a key only one side has reads "only the document has it" or "only the emitted has it".
def test_h12_a_key_only_one_side_has_reads_as_only_that_side_has_it():
    drift = _drift()
    cases = (
        (
            drift.Difference('$.required["project_id"]', "project_id", drift.MISSING),
            'at $.required["project_id"]: only the document has it - "project_id"',
        ),
        (
            drift.Difference("$.x", drift.MISSING, "x"),
            'at $.x: only the emitted has it - "x"',
        ),
    )
    for difference, tail in cases:
        line = drift.difference_line("EventHint", "core.yaml#/EventHint", difference)
        assert line == (
            "engine-contract drift: EventHint differs from core.yaml#/EventHint " + tail
        )


# H13 — D4: a present ingest body that equals its model's schema: one line, equal, nothing waiting.
def test_h13_a_present_ingest_body_that_equals_is_equal():
    drift = _drift()

    from sdlc.contracts.published import PublishedMessage

    body = PublishedMessage.model_json_schema()
    result = drift.check_pair(drift.PAIRS[2], ingest=ingest(published_postMessage=body))
    assert result == (
        [f"{PREFIX}published_postMessage equals api/ingest/openapi.yaml#published_postMessage"],
        0,
        False,
    )


# H14 — D4: a present ingest body that differs IS a difference, line by line, by its path.
def test_h14_a_present_ingest_body_that_differs_is_a_difference_by_its_path():
    drift = _drift()

    from pydantic import BaseModel

    class Tiny(BaseModel):
        text: str

    pair = types.SimpleNamespace(name="published_postMessage", model=Tiny)
    result = drift.check_pair(pair, ingest=ingest(published_postMessage={"type": "object"}))
    where = "api/ingest/openapi.yaml#published_postMessage"
    assert result.differences == 2
    assert result.lines == [
        f"{PREFIX}published_postMessage differs from {where} at $.properties: "
        'only the emitted has it - {"text": {"type": "string"}}',
        f"{PREFIX}published_postMessage differs from {where} at $.required: "
        'only the emitted has it - ["text"]',
    ]


# H15 — D1: the batch's items are compared, in both shapes: a bare array, and an object with its
# one array property.
def test_h15_the_batch_items_are_compared_in_both_shapes():
    drift = _drift()
    shapes = (
        {"type": "array", "minItems": 1, "items": ITEMS_REF},
        {
            "type": "object",
            "required": ["hints"],
            "properties": {"hints": {"type": "array", "maxItems": 50, "items": ITEMS_REF}},
        },
    )
    for body in shapes:
        result = drift.check_pair(drift.PAIRS[1], core=core(), ingest=ingest(hints_postHints=body))
        assert result.differences == 0, body


# H16 — D4: an operation with no JSON request body is waiting, not a difference.
def test_h16_an_operation_with_no_json_request_body_is_waiting():
    drift = _drift()
    document = {"paths": {"/x": {"post": {"operationId": "published_postCard"}}}}
    assert drift.check_pair(drift.PAIRS[3], ingest=document) == (
        [f"{PREFIX}published_postCard {NOT_IN_INGEST}"],
        0,
        True,
    )


# H17 — D5: with the present pairs equal, main() returns 0 and its last line counts them.
def test_h17_the_last_line_with_present_pairs_equal_on_status_zero(monkeypatch, tmp_path, capsys):
    drift = _drift()

    from sdlc.contracts.published import PublishedMessage

    path = tmp_path / "openapi.yaml"
    body = ingest(
        hints_postHints={"type": "array", "minItems": 1, "items": ITEMS_REF},
        published_postMessage=PublishedMessage.model_json_schema(),
    )
    path.write_text(json.dumps(body), encoding="utf-8")
    monkeypatch.setattr(drift, "INGEST", path)
    assert drift.main() == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"{PREFIX}3 of 5 pairs equal; 2 waiting for T067"
    )


# H18 — D5: with a difference, main() returns 1; the last line counts the differing lines.
def test_h18_the_last_line_on_status_one_counts_the_differing_lines(monkeypatch, tmp_path, capsys):
    drift = _drift()
    path = tmp_path / "openapi.yaml"
    path.write_text(json.dumps(ingest(published_postMessage={"type": "object"})), encoding="utf-8")
    monkeypatch.setattr(drift, "INGEST", path)
    assert drift.main() == 1
    lines = capsys.readouterr().out.splitlines()
    match = re.fullmatch(
        r"engine-contract drift: (\d+) difference\(s\) in 1 of 5 pairs; 3 waiting for T067",
        lines[-1],
    )
    assert match is not None, lines[-1]
    differing = [line for line in lines if "published_postMessage differs from" in line]
    assert int(match.group(1)) == len(differing)


# H19 — D3: a value is escaped as JSON, once: its quotes and its backslash read as the JSON does.
def test_h19_a_value_is_escaped_as_json_once():
    drift = _drift()
    difference = drift.Difference("$.const", 'a "q" \\n', drift.MISSING)
    assert drift.difference_line("EventHint", "core.yaml#/EventHint", difference) == (
        "engine-contract drift: EventHint differs from core.yaml#/EventHint at $.const: "
        r'only the document has it - "a \"q\" \\n"'
    )


# H20 — D6: the wrapper's step returns 0 on the real files, and its steps run in R-09's order with
# engine right after roles.
def test_h20_the_wrappers_engine_step_returns_zero_in_its_place():
    _drift()
    check_contracts = _wrapper()
    assert check_contracts.step_engine() == 0
    assert [name for name, _ in check_contracts.STEPS] == [
        "install",
        "lint",
        "bundle",
        "examples",
        "scenarios",
        "permissions",
        "roles",
        "engine",
        "parity",
        "codegen",
        "oasdiff",
    ]


# H21 — D8: under a non-UTF-8 locale both the check and the wrapper exit 0 and print ASCII only;
# the wrapper's output holds the last line of H03.
def test_h21_the_output_is_ascii_only_under_a_non_utf8_locale():
    drift = _drift()
    check_contracts = _wrapper()
    env = {**os.environ, "PYTHONIOENCODING": "ascii", "LC_ALL": "C"}
    check = subprocess.run(
        [sys.executable, drift.__file__], cwd=ROOT, env=env, capture_output=True, check=False
    )
    assert check.returncode == 0, check.stderr
    check.stdout.decode("ascii")
    wrapper = subprocess.run(
        [sys.executable, check_contracts.__file__, "--only", "engine"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        check=False,
    )
    assert wrapper.returncode == 0, wrapper.stderr
    text = wrapper.stdout.decode("ascii")
    assert f"{PREFIX}5 of 5 pairs equal; 0 waiting for T067" in text.splitlines()


# H22 — D2 (b): a $ref with a sibling that is not prose keeps the sibling, and the ref is reduced.
def test_h22_a_ref_with_a_sibling_that_is_not_prose_keeps_both():
    drift = _drift()
    document = {"$ref": "#/Name", "type": "string"}
    emitted = {"$ref": "Name"}
    cases = (
        (document, emitted, [drift.Difference("$", {"$ref": "Name", "type": "string"}, "Name")]),
        (emitted, document, [drift.Difference("$", "Name", {"$ref": "Name", "type": "string"})]),
    )
    for left, right, expected in cases:
        assert drift.differences(drift.normalise(left), drift.normalise(right)) == expected, left


# H23 — D9: the check and the wrapper run from another working directory, by absolute path.
def test_h23_the_check_and_the_wrapper_run_from_another_working_directory(tmp_path):
    drift = _drift()
    check_contracts = _wrapper()
    env = {**os.environ, "PYTHONIOENCODING": "ascii", "LC_ALL": "C"}
    check = subprocess.run(
        [sys.executable, drift.__file__], cwd=tmp_path, env=env, capture_output=True, check=False
    )
    assert check.returncode == 0, check.stderr
    assert check.stdout.decode("ascii").splitlines() == [
        EQUAL_EVENT_HINT,
        f"{PREFIX}hints_postHints equals api/ingest/openapi.yaml#hints_postHints",
        f"{PREFIX}published_postMessage equals api/ingest/openapi.yaml#published_postMessage",
        f"{PREFIX}published_postCard equals api/ingest/openapi.yaml#published_postCard",
        f"{PREFIX}published_postProposal equals api/ingest/openapi.yaml#published_postProposal",
        f"{PREFIX}5 of 5 pairs equal; 0 waiting for T067",
    ]
    wrapper = subprocess.run(
        [sys.executable, check_contracts.__file__, "--only", "engine"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=False,
    )
    assert wrapper.returncode == 0, wrapper.stderr
    text = wrapper.stdout.decode("ascii")
    assert f"{PREFIX}5 of 5 pairs equal; 0 waiting for T067" in text.splitlines()


# --- T038: C01–C25, written by qa-chaos ---


CORE_FILE = CORE_WHERE.split("#")[0]
INGEST_WHERE = "api/ingest/openapi.yaml#"
NOT_IN_CORE = f"{PREFIX}EventHint is not in {CORE_FILE} (the key EventHint)"
NULL, INTEGER, STRING = {"type": "null"}, {"type": "integer"}, {"type": "string"}


def _diff(drift, document, emitted) -> list:
    """The two sides, each normalised first, then compared."""
    return drift.differences(drift.normalise(document), drift.normalise(emitted))


def _stand_in(drift, monkeypatch, tmp_path, constant, text) -> Path:
    """Point CORE or INGEST at a file in tmp_path that holds the text."""
    path = tmp_path / f"{constant.lower()}.yaml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(drift, constant, path)
    return path


# C01 — D2 (d): a scalar is compared exactly.
def test_c01_a_changed_pattern_is_a_difference():
    drift = _drift()
    document, emitted = {**STRING, "pattern": "^prj_"}, {**STRING, "pattern": "^pr"}
    assert _diff(drift, document, emitted) == [drift.Difference("$.pattern", "^prj_", "^pr")]


# C02 — D2 (d): a number is compared exactly.
def test_c02_a_changed_minimum_is_a_difference():
    drift = _drift()
    found = _diff(drift, {"minimum": 1}, {"minimum": 2})
    assert found == [drift.Difference("$.minimum", 1, 2)]


# C03 — D2 (d): a const is compared exactly.
def test_c03_a_changed_const_is_a_difference():
    drift = _drift()
    found = _diff(drift, {"const": "run.started"}, {"const": "run.start"})
    assert found == [drift.Difference("$.const", "run.started", "run.start")]


# C04 — D2 (b), (d): a member the emitted side lacks.
def test_c04_a_member_missing_from_oneof_is_a_difference():
    drift = _drift()
    found = _diff(drift, {"oneOf": [{"$ref": "#/A"}, {"$ref": "#/B"}]}, {"oneOf": [{"$ref": "A"}]})
    assert found == [drift.Difference('$.oneOf["B"]', "B", drift.MISSING)]


# C05 — D2 (b), (d): a member the document lacks.
def test_c05_a_member_extra_in_oneof_is_a_difference():
    drift = _drift()
    found = _diff(drift, {"oneOf": [{"$ref": "A"}]}, {"oneOf": [{"$ref": "#/A"}, {"$ref": "#/B"}]})
    assert found == [drift.Difference('$.oneOf["B"]', drift.MISSING, "B")]


# C06 — D2 (d): required is a set; a name on one side alone is a difference.
def test_c06_a_required_name_missing_or_extra_is_a_difference():
    drift = _drift()
    for document, emitted, difference in (
        (["a", "b"], ["a"], drift.Difference('$.required["b"]', "b", drift.MISSING)),
        (["a"], ["a", "c"], drift.Difference('$.required["c"]', drift.MISSING, "c")),
    ):
        found = _diff(drift, {"required": document}, {"required": emitted})
        assert found == [difference], (document, emitted)


# C07 — D2 (d): an open object is not a closed one.
def test_c07_additional_properties_true_against_false_is_a_difference():
    drift = _drift()
    closed = {"type": "object", "additionalProperties": False}
    found = _diff(drift, {"type": "object", "additionalProperties": True}, closed)
    assert found == [drift.Difference("$.additionalProperties", True, False)]


# C08 — D2 (e): nothing is set aside by prefix.
def test_c08_an_extension_not_named_is_compared():
    drift = _drift()
    found = _diff(drift, {**STRING, "x-other": 1}, STRING)
    assert found == [drift.Difference("$.x-other", 1, drift.MISSING)]


# C09 — D2 (c), (d): a required field keeps its null branch.
def test_c09_a_required_fields_null_branch_is_not_folded():
    drift = _drift()
    document = {"type": "object", "required": ["a"], "properties": {"a": STRING}}
    emitted = {**document, "properties": {"a": {"anyOf": [STRING, NULL], "default": None}}}
    assert _diff(drift, document, emitted) == [
        drift.Difference("$.properties.a", STRING, {"anyOf": [STRING, NULL]})
    ]


# C10 — D2 (d): the discriminator's mapping is compared tag by tag.
def test_c10_a_tag_mapped_to_another_member_is_a_difference():
    drift = _drift()
    sides = [
        {"discriminator": {"propertyName": "type", "mapping": {"run.started": member}}}
        for member in ("EventHintRunStarted", "EventHintRunFinished")
    ]
    assert _diff(drift, *sides) == [
        drift.Difference(
            "$.discriminator.mapping.run.started", "EventHintRunStarted", "EventHintRunFinished"
        )
    ]


# C11 — D3: a document without the pair's key: one line, and the pair differs.
def test_c11_a_document_without_the_key_is_named_on_status_one(monkeypatch, tmp_path, capsys):
    drift = _drift()
    assert drift.check_pair(drift.PAIRS[0], core={}) == ([NOT_IN_CORE], 1, False)
    path = _stand_in(drift, monkeypatch, tmp_path, "CORE", "other: 1\n")
    assert drift.main() == 1
    assert capsys.readouterr().out.splitlines()[0] == NOT_IN_CORE.replace(
        CORE_FILE, path.as_posix()
    )


# C12 — D3: a document that does not load as a mapping stops the check, named by its path.
def test_c12_a_document_that_does_not_load_stops_on_status_one(monkeypatch, tmp_path, capsys):
    drift = _drift()

    import pytest

    path = _stand_in(drift, monkeypatch, tmp_path, "CORE", "- a\n- b\n")
    with pytest.raises(drift.DocumentError) as raised:
        drift.load_document(path)
    assert path.as_posix() in str(raised.value)
    assert drift.main() == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1, lines
    assert lines[0].startswith(f"{PREFIX}{path.as_posix()} does not load as a mapping: ")


# C13 — D3: a ref that names no schema is one line, at the ref's path.
def test_c13_a_ref_that_resolves_to_nothing_is_one_line():
    drift = _drift()
    document = {"EventHint": {"oneOf": [{"$ref": "#/Nope"}]}}
    result = drift.check_pair(drift.PAIRS[0], core=document)
    assert result.lines == [
        f"{PREFIX}EventHint differs from {CORE_WHERE} at $.oneOf[{drift.line_json('Nope')}]: "
        f"the document's ref {drift.line_json('#/Nope')} resolves to nothing"
    ]
    assert result.differences == 1


# C14 — D1: the batch's items are compared, and the batch's own keys are not.
def test_c14_a_drifted_member_under_the_batch_is_exactly_one_difference():
    drift = _drift()

    import copy

    document = copy.deepcopy(core())
    document["EventHintRunStarted"]["properties"]["run_id"]["type"] = "integer"
    body = {"type": "array", "minItems": 1, "maxItems": 50, "title": "Hints", "items": ITEMS_REF}
    result = drift.check_pair(drift.PAIRS[1], core=document, ingest=ingest(hints_postHints=body))
    assert result.lines == [
        f"{PREFIX}hints_postHints differs from {INGEST_WHERE}hints_postHints at "
        f"#/EventHintRunStarted.properties.run_id.type: the document "
        f"{drift.line_json('integer')} | the emitted {drift.line_json('string')}"
    ]
    assert result.differences == 1


# C15 — D1: a batch with no array to read is one difference that shows the body.
def test_c15_a_batch_the_check_cannot_read_is_one_difference():
    drift = _drift()
    body = {"type": "object", "properties": {"a": STRING}}
    result = drift.check_pair(drift.PAIRS[1], ingest=ingest(hints_postHints=body))
    assert result.lines == [
        f"{PREFIX}hints_postHints differs from {INGEST_WHERE}hints_postHints at $: the body is "
        f"neither an array nor an object with one array property - {drift.line_json(body)}"
    ]
    assert result.differences == 1


# C16 — D2 (a): a PROPERTY named title, default or description is compared.
def test_c16_a_property_named_like_a_dropped_key_is_compared():
    drift = _drift()
    for name in ("title", "default", "description"):
        document = {"type": "object", "properties": {name: {**STRING, "title": "Title"}}}
        found = _diff(drift, document, {"type": "object", "properties": {}})
        assert found == [drift.Difference(f"$.properties.{name}", STRING, drift.MISSING)], name
        found = _diff(drift, {"properties": {name: STRING}}, {"properties": {name: INTEGER}})
        assert found == [drift.Difference(f"$.properties.{name}.type", "string", "integer")], name


# C17 — D2 (c), (d): only pydantic's own form of an optional field is folded.
def test_c17_a_null_branch_not_of_pydantics_form_is_not_folded():
    drift = _drift()
    document = {"type": "object", "required": ["a"], "properties": {"a": STRING, "b": INTEGER}}
    for node in (
        {"anyOf": [NULL, INTEGER], "default": None},
        {"anyOf": [INTEGER, NULL, {"type": "number"}], "default": None},
        {"anyOf": [INTEGER, NULL]},
    ):
        emitted = {**document, "properties": {"a": STRING, "b": node}}
        without_default = {key: value for key, value in node.items() if key != "default"}
        assert _diff(drift, document, emitted) == [
            drift.Difference("$.properties.b", INTEGER, without_default)
        ], node


# C18 — D6: the wrapper's step returns the check's status.
def test_c18_the_wrappers_step_propagates_the_checks_failure(monkeypatch, tmp_path):
    drift = _drift()
    check_contracts = _wrapper()
    assert check_contracts.step_engine() == 0
    _stand_in(drift, monkeypatch, tmp_path, "CORE", "other: 1\n")
    assert check_contracts.step_engine() == 1


# C19 — D5: the last line's counts are those of the lines above it.
def test_c19_the_last_lines_counts_agree_with_the_lines(monkeypatch, tmp_path, capsys):
    drift = _drift()
    body = {"type": "object"}
    document = ingest(published_postMessage=body, published_postCard=body)
    _stand_in(drift, monkeypatch, tmp_path, "INGEST", json.dumps(document))
    assert drift.main() == 1
    lines = capsys.readouterr().out.splitlines()
    differing = [line for line in lines if " differs from " in line]
    assert lines[-1] == (
        f"{PREFIX}{len(differing)} difference(s) in 2 of 5 pairs; 2 waiting for T067"
    )
    named = {line.removeprefix(PREFIX).split(" differs from ")[0] for line in differing}
    assert named == {"published_postMessage", "published_postCard"}


# C20 — D2: a keyword the check does not know is compared, not dropped.
def test_c20_an_unknown_keyword_is_compared():
    drift = _drift()
    found = _diff(drift, {**STRING, "format": "date-time"}, STRING)
    assert found == [drift.Difference("$.format", "date-time", drift.MISSING)]


# C21 — D3: a key outside the plain characters is in brackets, as JSON.
def test_c21_a_key_with_a_space_is_in_brackets():
    drift = _drift()
    found = _diff(drift, {"properties": {"a b": STRING}}, {"properties": {"a b": INTEGER}})
    path = f"$.properties[{drift.line_json('a b')}].type"
    assert found == [drift.Difference(path, "string", "integer")]


# C22 — D2 (d): oneOf of inline schemas is a set; any other array is compared in order.
def test_c22_inline_oneof_is_a_set_and_another_array_is_ordered():
    drift = _drift()
    one, two = {"const": 1}, {"const": 2}
    assert _diff(drift, {"oneOf": [one, two]}, {"oneOf": [two, one]}) == []
    # Each side's element is the other's lack: the row's line, and its mirror, in either order.
    found = _diff(drift, {"oneOf": [one]}, {"oneOf": [two]})
    assert len(found) == 2, found
    assert drift.Difference(f"$.oneOf[{drift.line_json(one)}]", one, drift.MISSING) in found
    assert drift.Difference(f"$.oneOf[{drift.line_json(two)}]", drift.MISSING, two) in found
    assert _diff(drift, {"anyOf": [NULL, INTEGER]}, {"anyOf": [INTEGER, NULL]}) == [
        drift.Difference("$.anyOf[0]", NULL, INTEGER),
        drift.Difference("$.anyOf[1]", INTEGER, NULL),
    ]


# C23 — the surface, D8: line_json is one encoding: keys sorted at every depth, ASCII, the default
# separators.
def test_c23_line_json_sorts_keys_at_every_depth_and_writes_ascii():
    drift = _drift()
    encoded = drift.line_json({"b": {"d": 1, "c": 2}, "a": "\u00e9"})
    assert encoded == '{"a": "\\u00e9", "b": {"c": 2, "d": 1}}'
    difference = drift.Difference("$.x", "\u00e9", drift.MISSING)
    assert drift.difference_line("EventHint", "core.yaml#/EventHint", difference) == (
        "engine-contract drift: EventHint differs from core.yaml#/EventHint at $.x: "
        'only the document has it - "\\u00e9"'
    )


# C24 — D3: a document that does not load: the error's text is the file's first line.
def test_c24_the_load_errors_text_is_the_files_first_line(monkeypatch, tmp_path, capsys):
    drift = _drift()

    import pytest

    path = _stand_in(drift, monkeypatch, tmp_path, "CORE", "- a\n- b\nc: 1\n")
    message = f'{path.as_posix()} does not load as a mapping: "- a"'
    with pytest.raises(drift.DocumentError) as raised:
        drift.load_document(path)
    assert str(raised.value) == message
    assert drift.main() == 1
    assert capsys.readouterr().out.splitlines() == [PREFIX + message]


# C25 — D1: a batch is read only when exactly one of its properties is an array.
def test_c25_a_body_with_two_array_properties_cannot_be_read():
    drift = _drift()
    array = {"type": "array", "items": ITEMS_REF}
    two = {"type": "object", "required": ["a", "b"], "properties": {"a": array, "b": array}}
    one = {**two, "properties": {"a": array, "b": STRING}}
    unreadable = (
        f"{PREFIX}hints_postHints differs from {INGEST_WHERE}hints_postHints at $: the body is "
        f"neither an array nor an object with one array property - {drift.line_json(two)}"
    )
    equal = f"{PREFIX}hints_postHints equals {INGEST_WHERE}hints_postHints"
    for body, line, differences in ((two, unreadable, 1), (one, equal, 0)):
        document = ingest(hints_postHints=body)
        result = drift.check_pair(drift.PAIRS[1], core=core(), ingest=document)
        assert result.lines == [line], body
        assert result.differences == differences, body
        if body is two:
            assert result.waiting is False
