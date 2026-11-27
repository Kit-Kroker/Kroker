"""The published text, the refusals: what `sdlc.contracts.published` must not accept (T036).

Complements `test_published.py` (the happy path). This file pins the refusals of T036's Part D,
`.workspace/tmp/2026-11-27-p7-T036-contract.md` (FR-CHT-012, FR-DEC-045; P1-P9); C30-C48 are
written by qa-chaos. The good dicts come from the first file, through `good_message()`,
`good_card()` and `good_proposal()`; a variant is a copy of one, changed in the field under test.
Every row runs on both doors unless it names one; bytes have no JSON text, so a bytes value is
offered in Python alone. The module is imported inside `_published()`, never at the top of the
file, so that red is one failure per test, each with its type.
"""

import copy
import json

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from tests.contracts.test_published import good_card, good_message, good_proposal


def _published():
    """The published bodies, imported inside each test: red is one failure per test, each named."""
    import sdlc.contracts.published as published

    return published


# --- T036: C30–C48, written by qa-chaos ---


# Every ValidationError a row raises is kept here; C44 runs those rows and judges what they raised.
SEEN: list = []
OMIT = object()
LONG = "x" * 4001


def _card() -> dict:
    """The good card with two rows and two arguments, so that each can be the one refused."""
    action = {"kind": "queue_work", "arguments": {"owner": "ana", "scope_x": "one"}}
    return {**good_card(), "action": action, "rows": ["Three tasks.", "One review."]}


BASES = {
    "PublishedMessage": good_message,
    "ProposedCard": _card,
    "PublishedProposal": good_proposal,
}
# Every text field of the three bodies, as (body, path).
TEXTS = (
    ("PublishedMessage", ("text",)),
    ("ProposedCard", ("rows", 0)),
    ("ProposedCard", ("rows", 1)),
    ("ProposedCard", ("action", "arguments", "owner")),
    ("ProposedCard", ("action", "arguments", "scope_x")),
    ("PublishedProposal", ("now",)),
    ("PublishedProposal", ("proposed",)),
    ("PublishedProposal", ("why",)),
)


def _body(name: str):
    """The class, after the control: its good dict is accepted at both doors."""
    cls = getattr(_published(), name)
    cls.model_validate(BASES[name]())
    cls.model_validate_json(json.dumps(BASES[name]()))
    return cls


def _variant(name: str, path: tuple, value) -> dict:
    """A copy of the good dict, changed at that path; OMIT leaves the key out."""
    data = copy.deepcopy(BASES[name]())
    node = data
    for step in path[:-1]:
        node = node[step]
    if value is OMIT:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return data


def _has_bytes(value) -> bool:
    if isinstance(value, dict):
        return any(_has_bytes(v) for v in value.values())
    if isinstance(value, list | tuple):
        return any(_has_bytes(v) for v in value)
    return isinstance(value, bytes)


def _refused(door, given) -> set:
    """The door refuses what is given; the error types."""
    with pytest.raises(ValidationError) as raised:
        door(given)
        pytest.fail(f"accepted: {given!r}"[:300])
    SEEN.append(raised.value)
    return {error["type"] for error in raised.value.errors()}


def _no(name: str, path: tuple, values, *types: str) -> None:
    """Each value at the path refused on both doors, with each named type among the errors."""
    cls = _body(name)
    for value in values:
        data = _variant(name, path, value)
        doors = [(cls.model_validate, data)]
        if not _has_bytes(data):
            doors.append((cls.model_validate_json, json.dumps(data)))
        for door, given in doors:
            found = _refused(door, given)
            assert set(types) <= found, (name, path, found)


# C30 — P2: 4,001 characters in every text field.
def test_c30_a_text_of_4001_characters_is_refused_in_every_text_field():
    _published()

    class Lax(BaseModel):
        value: str

    # The oracle: a lax str with no bound takes it.
    assert len(Lax.model_validate({"value": LONG}).value) == 4001
    for name, path in TEXTS:
        _no(name, path, [LONG])


# C31 — P2: blank, bytes and a number as a text.
def test_c31_a_blank_or_non_string_text_is_refused_in_every_text_field():
    _published()

    class Lax(BaseModel):
        value: str

    # The oracle: a lax str takes the empty string.
    assert Lax.model_validate({"value": ""}).value == ""
    for name, path in TEXTS:
        _no(name, path, ["", "   ", "\n", b"text", 5])


# C32 — P2: on the wire, a long, a null and a numeric text.
def test_c32_on_the_wire_a_long_null_or_numeric_text_is_refused():
    _published()
    for name, path in TEXTS:
        cls = _body(name)
        text = json.dumps(_variant(name, path, "@"))
        for raw in (json.dumps(LONG), "null", "5"):
            _refused(cls.model_validate_json, text.replace('"@"', raw))


# C33 — P4: the task's own row: a raw diff field.
def test_c33_a_diff_key_is_refused_on_each_body_as_extra():
    _published()

    class Open(BaseModel):
        model_config = ConfigDict(extra="allow")

    # The oracle: an open model takes the key.
    assert Open.model_validate({"diff": "+x"}).model_dump() == {"diff": "+x"}
    for name in BASES:
        _no(name, ("diff",), ["+x"], "extra_forbidden")


# C34 — P4: the other names content comes under.
def test_c34_no_body_takes_a_content_key_by_any_name():
    _published()
    keys = ("patch", "source", "content", "body", "test_output", "prompt", "completion")
    for name in BASES:
        for key in (*keys, "artifact_body"):
            _no(name, (key,), ["x"])


# C35 — P5: kind is kroker or agent, and required.
def test_c35_a_message_kind_that_is_not_one_of_the_two_is_refused():
    _published()
    _no("PublishedMessage", ("kind",), ["person", "", "Kroker", 5, None, OMIT])


# C36 — P5: artifact_ids is a tuple of art_ ids.
def test_c36_artifact_ids_that_are_no_tuple_of_art_ids_are_refused():
    _published()
    bad = [("xart_a",), ("art",), (5,), None, "art_a"]
    _no("PublishedMessage", ("artifact_ids",), bad)


# C37 — P5: the principal is the package's own, held to its rule.
def test_c37_a_principal_the_package_refuses_is_refused():
    _published()
    import sdlc.contracts.principals as principals

    unfinished = {"id": "usr_a", "kind": "agent_session"}
    # The oracle: the package's own Principal refuses these.
    for given in ({}, unfinished):
        with pytest.raises(ValidationError):
            principals.Principal.model_validate(given)
    _no("PublishedMessage", ("principal",), [{}, unfinished, None, OMIT])


# C38 — P6: the payload hash is 64 lowercase hex.
def test_c38_a_payload_hash_that_is_not_64_lowercase_hex_is_refused():
    _published()
    bad = ["a" * 63, "a" * 65, "A" * 64, "g" * 64, "a" * 64 + "\n", b"a" * 64, "", None, OMIT]
    _no("ProposedCard", ("payload_hash",), bad)


# C39 — P7: the definition change is one id, never an object or free text.
def test_c39_a_definition_change_that_is_no_reference_is_refused():
    _published()
    free = "word " * 800
    assert len(free) == 4000
    bad = [{}, {"id": "def_a"}, 5, None, "", "def a", free, OMIT]
    _no("PublishedProposal", ("definition_change",), bad)


# C40 — P6: the action's kind is a token; its arguments map tokens to bounded texts.
def test_c40_a_bad_action_kind_or_argument_is_refused():
    _published()
    _no("ProposedCard", ("action", "kind"), ["Queue Work", "1x", "", None])
    bad = [{"Bad Key": "v"}, {"k": 5}, {"k": ""}, None]
    _no("ProposedCard", ("action", "arguments"), bad)


# C41 — P6: rows is a tuple of texts.
def test_c41_rows_that_are_no_tuple_of_texts_are_refused():
    _published()
    _no("ProposedCard", ("rows",), [None, 5, [""], "row"])


# C42 — P2, P4: a long text under a key no body declares.
def test_c42_a_long_text_under_an_undeclared_key_is_refused():
    _published()
    for name in BASES:
        for key in ("diff", "source"):
            _no(name, (key,), [LONG])


# C43 — P5, P6, P7: no required field takes None.
def test_c43_none_is_refused_on_every_required_field():
    _published()
    required = {
        "PublishedMessage": ("kind", "principal", "text"),
        "ProposedCard": ("action", "rows", "payload_hash"),
        "PublishedProposal": ("now", "proposed", "why", "definition_change"),
    }
    for name, fields in required.items():
        for field in fields:
            _no(name, (field,), [None])


# C44 — P8, P9: every refusal of C30–C48 is exactly ValidationError; a body is frozen.
def test_c44_every_refusal_is_exactly_a_validation_error_and_a_body_is_frozen():
    _published()
    rows = [
        row
        for name, row in sorted(globals().items())
        if name.startswith("test_c") and name[6:8] != "44"
    ]
    assert len(rows) == 18
    for row in rows:
        SEEN.clear()
        row()
        assert SEEN, row.__name__
        for exc in SEEN:
            assert type(exc) is ValidationError, row.__name__
            assert exc.error_count() >= 1, row.__name__
            for error in exc.errors():
                assert isinstance(error["msg"], str) and error["msg"], row.__name__
    for name, base in BASES.items():
        body = _body(name).model_validate(base())
        field = next(iter(base()))
        with pytest.raises(ValidationError):
            setattr(body, field, getattr(body, field))


# C45 — P5-P7: no strict string takes bytes. In Python: bytes have no JSON text.
def test_c45_bytes_are_refused_on_every_id_token_and_argument():
    _published()

    class Lax(BaseModel):
        value: str

    # The oracle: a lax str takes bytes.
    assert Lax.model_validate({"value": b"def_abc"}).value == "def_abc"
    for name, path, bad in (
        ("PublishedMessage", ("artifact_ids",), [b"art_a"]),
        ("PublishedProposal", ("definition_change",), b"def_abc"),
        ("ProposedCard", ("action", "kind"), b"queue_work"),
        ("ProposedCard", ("action", "arguments"), {b"k": "v"}),
        ("ProposedCard", ("action", "arguments"), {"k": b"v"}),
    ):
        _refused(_body(name).model_validate, _variant(name, path, bad))


# C46 — P5-P7: no id and no token carries whitespace, a trailing line break included.
def test_c46_whitespace_is_refused_in_every_id_and_token():
    _published()
    _no("PublishedProposal", ("definition_change",), ["def_abc\n"])
    _no("ProposedCard", ("action", "kind"), ["queue_work\n"])
    _no("PublishedMessage", ("artifact_ids",), [["art_a\n"], ["art_a b"]])
    _no("ProposedCard", ("action", "arguments"), [{"k\n": "v"}])


# C47 — P10: no required field has a default.
def test_c47_a_required_field_left_out_is_missing():
    _published()
    for name, path in (
        ("PublishedMessage", ("text",)),
        ("ProposedCard", ("action",)),
        ("ProposedCard", ("rows",)),
        ("ProposedCard", ("payload_hash",)),
        ("PublishedProposal", ("now",)),
        ("PublishedProposal", ("proposed",)),
        ("PublishedProposal", ("why",)),
        ("PublishedProposal", ("definition_change",)),
        ("ProposedCard", ("action", "kind")),
    ):
        _no(name, path, [OMIT], "missing")


# C48 — P1, P4: the action's own model is closed too.
def test_c48_the_card_action_takes_no_unknown_key():
    cls = _published().CardAction
    good = good_card()["action"]
    # The control: the good action is accepted at both doors.
    cls.model_validate(good)
    cls.model_validate_json(json.dumps(good))
    bad = {**good, "diff": "--- a"}
    for door, given in ((cls.model_validate, bad), (cls.model_validate_json, json.dumps(bad))):
        assert "extra_forbidden" in _refused(door, given)
