"""The event hints, the refusals: what `sdlc.contracts.hints` must not accept (T036).

Complements `test_hints.py` (the happy path). This file pins the refusals of T036's Part D,
`.workspace/tmp/2026-11-27-p7-T036-contract.md` (FR-RT-001; I2, I4-I8, I12, I13); C01-C18 are
written by qa-chaos. The good dicts come from the first file, through `good_hint()`; a variant is
a copy of one, changed in the field under test. Every row runs on both doors unless it names one;
bytes have no JSON text, so a bytes value is offered in Python alone. The module is imported
inside `_hints()`, never at the top of the file, so that red is one failure per test, each with
its type.
"""

import json

import pytest
from pydantic import BaseModel, ValidationError

from tests.contracts.test_hints import HINT_EVENTS, REQUIRED, good_hint


def _hints():
    """The hints, imported inside each test: red is one failure per test, each with its type."""
    import sdlc.contracts.hints as hints

    return hints


# --- T036: C01–C18, written by qa-chaos ---


# Every ValidationError a row raises is kept here; C16 runs those rows and judges what they raised.
SEEN: list = []
OMIT = object()
# The two members whose run_id is optional (I6); the other six require it (I5).
OPTIONAL_RUN = ("message.posted", "session.state_changed")


def _union():
    """EventHint, after the control: each good dict is accepted at both doors."""
    union = _hints().EventHint
    for event in HINT_EVENTS:
        union.model_validate(good_hint(event))
        union.model_validate_json(json.dumps(good_hint(event)))
    return union


def _variant(event: str, field: str, value) -> dict:
    """A copy of the good dict with the field changed; OMIT leaves it out."""
    data = {**good_hint(event), field: value}
    return {name: v for name, v in data.items() if v is not OMIT}


def _refused(door, given) -> set:
    """The door refuses what is given; the error types."""
    with pytest.raises(ValidationError) as raised:
        door(given)
        pytest.fail(f"accepted: {given!r}")
    SEEN.append(raised.value)
    return {error["type"] for error in raised.value.errors()}


def _no(data: dict, *types: str) -> None:
    """Refused on both doors (bytes: Python alone), with each named type among the errors."""
    union = _union()
    doors = [(union.model_validate, data)]
    if not any(isinstance(v, bytes) for v in data.values()):
        doors.append((union.model_validate_json, json.dumps(data)))
    for door, given in doors:
        found = _refused(door, given)
        assert set(types) <= found, (data, found)


def _no_each(field: str, values: list) -> None:
    """Each value refused on EVERY member that holds the field."""
    holders = [event for event in HINT_EVENTS if field in good_hint(event)]
    assert holders, field
    for event in holders:
        for value in values:
            _no(_variant(event, field, value))


# C01 — I8: an unknown type, one with a trailing space, a null one and a number.
def test_c01_a_type_that_names_no_member_is_refused():
    _hints()
    for given in ("run.exploded", "run.started ", None, 1):
        _no(_variant("run.started", "type", given))


# C02 — I8: a member dict without its type.
def test_c02_a_hint_without_a_type_is_refused():
    _hints()
    for event in HINT_EVENTS:
        _no(_variant(event, "type", OMIT))


# C03 — I4: sequence is a strict whole number from one.
def test_c03_a_sequence_that_is_no_whole_number_from_one_is_refused():
    _hints()

    class Lax(BaseModel):
        value: int

    # The oracle: a lax int takes these.
    for given in (True, 1.0, "1"):
        assert Lax.model_validate({"value": given}).value == 1, given
    _no_each("sequence", [0, True, 1.0, "1", b"1", None])


# C04 — I4: on the wire, a sequence that is no whole number, and none at all.
def test_c04_on_the_wire_a_sequence_that_is_no_integer_is_refused():
    _hints()
    union = _union()
    for event in HINT_EVENTS:
        text = json.dumps(_variant(event, "sequence", "@"))
        for raw in ("1.0", '"1"', "true", "1e0", "null"):
            _refused(union.model_validate_json, text.replace('"@"', raw))
        _refused(union.model_validate_json, json.dumps(_variant(event, "sequence", OMIT)))


# C05 — I2: project_id carries the prefix, as a string, and is required.
def test_c05_a_project_id_without_the_prefix_is_refused():
    _hints()

    class Lax(BaseModel):
        value: str

    # The oracle: a lax str with no pattern takes these.
    for given in (b"prj_a", " prj_a", ""):
        assert isinstance(Lax.model_validate({"value": given}).value, str), given
    bad = [" prj_a", "PRJ_a", "xprj_a", "", b"prj_a", 5, None, OMIT]
    _no_each("project_id", bad)


# C06 — I2, I5: decision_id on both decision members.
def test_c06_a_bad_or_missing_decision_id_is_refused_on_both_decision_members():
    _hints()
    for event in ("decision.opened", "decision.closed"):
        for bad in ("x.dec", "xdec_a", None, OMIT):
            _no(_variant(event, "decision_id", bad))


# C07 — I2: each other prefixed id, on every member that holds it.
def test_c07_a_thread_card_message_or_session_id_without_its_prefix_is_refused():
    _hints()
    for field, bad in (
        ("thread_id", "xcht_"),
        ("card_id", "xcrd_"),
        ("message_id", "xmsg_"),
        ("session_id", "xses_"),
    ):
        _no_each(field, [bad])


# C08 — I3, I5: where run_id is required it is a string, and there.
def test_c08_a_required_run_id_that_is_null_a_number_or_missing_is_refused():
    _hints()
    required = [event for event in HINT_EVENTS if event not in OPTIONAL_RUN]
    assert len(required) == 6
    for event in required:
        for bad in (None, 5, OMIT):
            _no(_variant(event, "run_id", bad))


# C09 — I6: the optional run_id is still no number.
def test_c09_a_number_for_an_optional_run_id_is_refused():
    _hints()
    for event in OPTIONAL_RUN:
        _no(_variant(event, "run_id", 5))


# C10 — I7: a diff key on each member.
def test_c10_no_member_takes_a_diff_key():
    _hints()
    for event in HINT_EVENTS:
        _no(_variant(event, "diff", "x"), "extra_forbidden")


# C11 — I7: another member's id in place of its own.
def test_c11_a_message_id_in_a_card_ids_place_is_both_extra_and_missing():
    _hints()
    data = _variant("card.proposed", "card_id", OMIT)
    data["message_id"] = good_hint("message.posted")["message_id"]
    _no(data, "extra_forbidden", "missing")


# C12 — I5: each required key of each member, left out. `type` is the tag: C02's row.
def test_c12_a_member_without_a_required_key_is_refused():
    _hints()
    for event in HINT_EVENTS:
        for field in REQUIRED[event]:
            if field != "type":
                _no(_variant(event, field, OMIT), "missing")


# C13 — I12: what is no object at all, in Python.
def test_c13_what_is_no_object_is_refused_as_a_validation_error():
    _hints()
    union = _union()
    for given in ([], "run.started", None, 1):
        _refused(union.model_validate, given)


# C14 — I12: text that is no JSON object, on the wire.
def test_c14_text_that_is_no_json_object_is_refused_as_a_validation_error():
    _hints()
    union = _union()
    for text in ("not json", "{", "[]"):
        _refused(union.model_validate_json, text)


# C15 — I13: a member is frozen.
def test_c15_an_attribute_assignment_on_a_member_raises():
    _hints()
    union = _union()
    for event in HINT_EVENTS:
        member = union.model_validate(good_hint(event)).root
        with pytest.raises(ValidationError):
            member.sequence = 2


# C16 — I12: every refusal of C01–C14 and C17 is exactly ValidationError, with a message.
def test_c16_every_refusal_is_exactly_a_validation_error_with_a_message():
    _hints()
    rows = [
        row
        for name, row in sorted(globals().items())
        if name.startswith("test_c") and (name[6:8] <= "14" or name[6:8] == "17")
    ]
    assert len(rows) == 15
    for row in rows:
        SEEN.clear()
        row()
        assert SEEN, row.__name__
        for exc in SEEN:
            assert type(exc) is ValidationError, row.__name__
            assert exc.error_count() >= 1, row.__name__
            for error in exc.errors():
                assert isinstance(error["msg"], str) and error["msg"], row.__name__


# C17 — I1, I8: one member's dict under another member's name.
def test_c17_a_card_proposed_dict_named_message_posted_is_refused():
    _hints()
    _no(_variant("card.proposed", "type", "message.posted"))


# C18 — I2, I3: no id takes bytes. The bytes are the good value's own, so only the type is wrong.
def test_c18_bytes_are_refused_on_every_id():
    _hints()

    class Lax(BaseModel):
        value: str

    # The oracle: a lax str takes bytes.
    assert Lax.model_validate({"value": b"dec_1"}).value == "dec_1"
    for field in ("decision_id", "thread_id", "card_id", "message_id", "session_id", "run_id"):
        holders = [event for event in HINT_EVENTS if field in good_hint(event)]
        assert holders, field
        for event in holders:
            _no(_variant(event, field, good_hint(event)[field].encode()))
