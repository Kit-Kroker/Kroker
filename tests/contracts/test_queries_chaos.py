"""The queries, the refusals: what `sdlc.contracts.queries` must not accept (T035).

Complements `test_queries.py` (the happy path). This file pins the refusals of T035's Part C,
`.workspace/tmp/2026-11-27-p7-T035-contract.md`; C01-C22 are written by qa-chaos. The good
instances come from the first file's table, through `good()`; a variant is a good instance's
dump, changed in the field under test and validated again. The module is imported inside
`_queries()`, never at the top of the file, so that red is one failure per test, each with its
type.
"""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import yaml
from pydantic import BaseModel, ValidationError

from tests.contracts.test_queries import (
    BOUNDED,
    COLUMNS,
    FIELDS,
    OMIT,
    ROLES,
    SEVEN,
    VERDICTS,
    good,
)

REPO = Path(__file__).resolve().parents[2]


def _queries():
    """The queries, imported inside each test: red is one failure per test, each with its type."""
    import sdlc.contracts.queries as queries

    return queries


# --- T035: C01–C22, written by qa-chaos ---


# Every ValidationError a row raises is kept here; C20 runs those rows and judges what they raised.
SEEN: list = []
OPTIONAL = {
    "CriterionState": ("agent_says", "verifier"),
    "TaskState": ("claimant", "lease_expires_at", "commit", "note"),
}
# Every text that is no bounded one, beside the three bounded, as (class, field).
UNBOUNDED = (
    ("OfferedAnswer", "outcome"),
    ("SwarmState", "goal"),
    ("CriterionState", "text"),
    ("TaskState", "title"),
    ("TaskState", "note"),
)
# Every list of I2, as (class, list field, item class, the item's field that tells two apart).
LISTS = (
    ("PendingDecisions", "answers", "OfferedAnswer", "outcome"),
    ("SwarmState", "criteria", "CriterionState", "text"),
    ("SwarmState", "roster", "RosterSession", "session_id"),
    ("SwarmState", "tasks", "TaskState", "task_id"),
)
NAIVE = datetime(2026, 11, 27, 17, 5, 30)
NAIVE_TEXT = '"2026-11-27T17:05:30"'


def _cls(name: str):
    return getattr(_queries(), name)


def _make(name: str, /, **changed):
    """The Python door: the good dump, changed (OMIT leaves a field out), validated again."""
    doc = {**good(_cls(name)).model_dump(), **changed}
    return _cls(name).model_validate({k: v for k, v in doc.items() if v is not OMIT})


def _wire(name: str, raw: str, *path) -> str:
    """The good instance's JSON with the raw JSON text put at that path."""
    doc = good(_cls(name)).model_dump(mode="json")
    node = doc
    for step in path[:-1]:
        node = node[step]
    node[path[-1]] = "@"
    return json.dumps(doc).replace('"@"', raw)


def _read(name: str, raw: str, *path):
    """The wire door: model_validate_json."""
    return _cls(name).model_validate_json(_wire(name, raw, *path))


def _refused(call, /, *args, **kwargs) -> list:
    with pytest.raises(ValidationError) as raised:
        call(*args, **kwargs)
        pytest.fail(f"accepted: {args!r} {kwargs!r}")
    SEEN.append(raised.value)
    return raised.value.errors()


def _is(kind, call, /, *args, **kwargs) -> None:
    """Refused; where a type is named, every error is of that type."""
    errors = _refused(call, *args, **kwargs)
    if kind is not None:
        assert {e["type"] for e in errors} == {kind}, (args, kwargs, errors)


def _one(kind: str, loc: tuple, call, /, *args, **kwargs) -> None:
    """Refused with exactly one error, of that type, at that loc."""
    errors = _refused(call, *args, **kwargs)
    assert [(e["type"], e["loc"]) for e in errors] == [(kind, loc)], (args, kwargs)


def _no(name: str, field: str, values, kind: str | None = None) -> None:
    _make(name)  # the control: the good dump validates, so the value is what is refused
    for value in values:
        _is(kind, _make, name, **{field: value})


def _no_wire(name: str, field: str, raws, kind: str | None = None) -> None:
    _cls(name).model_validate_json(good(_cls(name)).model_dump_json())  # the control
    for raw in raws:
        _is(kind, _read, name, raw, field)


def _yes(name: str, field: str, values) -> None:
    for value in values:
        assert getattr(_make(name, **{field: value}), field) == value, (field, value)


def _yes_wire(name: str, field: str, raws) -> None:
    for raw in raws:
        assert getattr(_read(name, raw, field), field) == json.loads(raw), (field, raw)


# C01 — I2: THE REQUIRED FIELDS: one error, "missing", at the field.
def test_c01_every_required_field_of_every_class_is_required():
    _queries()
    for name in SEVEN:
        _make(name)
        for field in FIELDS[name]:
            if field not in OPTIONAL.get(name, ()):
                _one("missing", (field,), _make, name, **{field: OMIT})


# C02 — I2: no unknown field, at the top and inside a nested model, where loc names the path.
def test_c02_no_class_takes_an_unknown_field_at_any_depth():
    _queries()
    for name in SEVEN:
        cls = _cls(name)
        _one("extra_forbidden", ("x",), cls.model_validate, {**good(cls).model_dump(), "x": 1})
        doc = {**good(cls).model_dump(mode="json"), "x": 1}
        _one("extra_forbidden", ("x",), cls.model_validate_json, json.dumps(doc))
    nested = [("PendingDecisions", ("answers", 0))]
    paths = (("usage",), ("bounds",), ("criteria", 0), ("roster", 0), ("tasks", 0))
    nested += [("SwarmState", path) for path in (*paths, ("tasks", 0, "claimant"))]
    for name, path in nested:
        cls = _cls(name)
        doc = good(cls).model_dump()
        node = doc
        for step in path:
            node = node[step]
        node["x"] = 1
        _one("extra_forbidden", (*path, "x"), cls.model_validate, doc)
        _one("extra_forbidden", (*path, "x"), cls.model_validate_json, _wire(name, "1", *path, "x"))


# C03 — I4: THE ADDRESS: only what the codec accepts, and only as a str.
def test_c03_a_decision_id_the_codec_does_not_accept_is_refused():
    _queries()
    import sdlc.contracts.ids as ids

    # The oracle: a good id is what the codec gives.
    given = ids.encode_decision_id("wf-1", "gate_plan_2")
    _yes("PendingDecisions", "decision_id", [given])
    _yes_wire("PendingDecisions", "decision_id", [json.dumps(given)])
    bad = ["", "dec_", "dec_a", "dec_a.b.c", "x_a.b", "dec_a.b\n", "dec_A.b"]
    bad.append("dec_" + "A" * 5 + ".k")
    _no("PendingDecisions", "decision_id", bad, "value_error")
    _no("PendingDecisions", "decision_id", [1, None, given.encode()], "string_type")


# C04 — I4: version is a whole number from one up, at both doors.
def test_c04_a_version_that_is_no_whole_number_from_one_is_refused():
    _queries()
    _no("PendingDecisions", "version", [0, -1, True, False, 1.0, "1", "", None])
    raws = ['"1"', "true", "1.0", "1e0", "null", "-1", "0"]
    _no_wire("PendingDecisions", "version", raws)
    _yes("PendingDecisions", "version", [1])
    _yes_wire("PendingDecisions", "version", ["1"])


# C05 — I4: THE KIND is a dotted token, and a str.
def test_c05_a_kind_that_is_no_dotted_token_is_refused():
    _queries()

    class Lax(BaseModel):
        value: str

    # The oracle: a lax str with no pattern takes bytes.
    assert Lax.model_validate({"value": b"gate.plan"}).value == "gate.plan"
    bad = ["Gate.Plan", "gate..plan", ".gate", "gate.", "gate.plan\n", "gate plan", "", "gate-"]
    bad += ["gate.plan.", "1gate"]
    _no("PendingDecisions", "kind", bad, "string_pattern_mismatch")
    _no("PendingDecisions", "kind", [1, None, b"gate.plan", ["clarify"]])


# C06 — I4, I10, I12, I13: role is a lowercase token; each of the four ids is an identifier.
def test_c06_a_bad_role_or_project_id_is_refused():
    _queries()

    class Lax(BaseModel):
        value: str

    # The oracle: a lax str with no pattern takes bytes and blanks.
    for given, read in ((b"a", "a"), (" a", " a"), ("a b", "a b")):
        assert Lax.model_validate({"value": given}).value == read, given
    _no("PendingDecisions", "role", ["Tech lead", "TechLead", "", "a\n", "_x", b"a", 1, None])
    _yes("PendingDecisions", "role", ["tech_lead"])
    bad = ["", "  ", " a", "a b", "a\n", 1, None, ["a"]]
    _no("PendingDecisions", "project_id", [*bad, b"a"])
    others = (("SwarmState", "run_id"), ("RosterSession", "session_id"), ("TaskState", "task_id"))
    for name, field in others:
        _no(name, field, [*bad, b"a"])
        _no_wire(name, field, ['""', '" a"', '"a b"', "1", "null", '["a"]'])
    # No stricter than written: an id that is no lowercase token is an id (a workflow id).
    for name, field in (("PendingDecisions", "project_id"), *others):
        for given in ("plain_1", "Run.1-A_b"):
            _yes(name, field, [given])
            _yes_wire(name, field, [json.dumps(given)])


# C07 — I4, I6: THE 4,000 BOUND, in code points, on each of the three; and the text rule.
def test_c07_each_bounded_text_refuses_4001_characters_and_a_blank():
    _queries()
    for field in BOUNDED:
        long = ["x" * 4001, "é" * 4001, "x" * 4000 + "\n"]
        _no("PendingDecisions", field, long, "string_too_long")
        _yes("PendingDecisions", field, ["é" * 4000, "x" * 1999 + "\n" + "x" * 2000])
        _no_wire("PendingDecisions", field, [json.dumps("x" * 4001)])
        _no("PendingDecisions", field, ["", "   ", "\n"])


# C08 — I4, I6, I7: text is a STRING first; the bound is on three fields alone.
def test_c08_no_text_field_takes_what_is_not_a_string():
    _queries()
    bad = [1, 1.0, True, None, b"x", ["x"], {}]
    raws = ["1", "null", "true", '["x"]', "{}"]
    for name, field in [("PendingDecisions", f) for f in BOUNDED] + list(UNBOUNDED):
        # `note` is optional (I13): None is no GIVEN note, so it is not among its refusals.
        optional = field == "note"
        _no(name, field, [v for v in bad if not (optional and v is None)])
        _no_wire(name, field, [r for r in raws if not (optional and r == "null")])
    # The text rule holds on the unbounded texts too: a blank is no text.
    for name, field in UNBOUNDED:
        _yes(name, field, ["x" * 4001])
        _no(name, field, ["", "   ", "\n"])
        _no_wire(name, field, ['""'])


# C09 — I4: THE TIME IS AWARE, and strict.
def test_c09_opened_at_refuses_a_naive_time_and_what_is_no_time():
    _queries()

    class Lax(BaseModel):
        value: datetime

    # The oracle: a lax datetime takes a naive one, a string and an integer.
    for given in (NAIVE, "2026-11-27T17:05:30", 1):
        assert isinstance(Lax.model_validate({"value": given}).value, datetime), given
    _no("PendingDecisions", "opened_at", [NAIVE], "timezone_aware")
    bad = ["2026-11-27T17:05:30Z", 1, date(2026, 11, 27), None, b"2026-11-27T17:05:30Z"]
    _no("PendingDecisions", "opened_at", bad, "datetime_type")
    _no_wire("PendingDecisions", "opened_at", [NAIVE_TEXT, "true", "1", "null"])
    read = _read("PendingDecisions", '"2026-11-27T17:05:30Z"', "opened_at")
    assert read.opened_at == datetime(2026, 11, 27, 17, 5, 30, tzinfo=UTC)


# C10 — I4, I7: answers is a list of whole offered answers, and requires_text strictly a bool.
def test_c10_answers_and_requires_text_refuse_what_they_are_not():
    _queries()

    class Lax(BaseModel):
        value: bool

    # The oracle: a lax bool takes these, at both doors.
    for given in ("yes", "on", 1, 0):
        assert type(Lax.model_validate({"value": given}).value) is bool, given
        text = json.dumps({"value": given})
        assert type(Lax.model_validate_json(text).value) is bool, given
    name = "PendingDecisions"
    _one("missing", ("answers",), _make, name, answers=OMIT)
    answer = good(_cls("OfferedAnswer"))
    shapes = [(answer,), "x", None, {answer}, {"a": answer}]
    _no(name, "answers", shapes, "list_type")
    whole = answer.model_dump()
    for missing in ("outcome", "requires_text"):
        cut = {k: v for k, v in whole.items() if k != missing}
        _is("missing", _make, name, answers=[cut])
    for index in (0, 1):
        loc = ("answers", index, "requires_text")
        for bad in ["yes", "on", "y", 1, 0, None, "true"]:
            items = [dict(whole), dict(whole)]
            items[index]["requires_text"] = bad
            _one("bool_type", loc, _make, name, answers=items)
        for raw in ["yes", 1, "true"]:
            _refused(_read, name, json.dumps(raw), *loc)
        assert _read(name, "true", *loc).answers[index].requires_text is True


# C11 — I8: a count from zero, an int exactly, at both doors.
def test_c11_claims_used_refuses_what_is_no_count_from_zero():
    _queries()
    bad = [-1, True, False, 1.0, 3.5, "0", "3", "", None, b"3"]
    _no("SwarmUsage", "claims_used", bad)
    raws = ['"0"', "true", "0.0", "0e0", "1e3", "-1", "null"]
    _no_wire("SwarmUsage", "claims_used", raws)
    _yes("SwarmUsage", "claims_used", [0, 3])
    _yes_wire("SwarmUsage", "claims_used", ["0", "3"])


# C12 — I8, I9: a used amount is a finite number from zero.
def test_c12_a_used_amount_refuses_what_is_no_finite_amount():
    _queries()
    bad = [-1, True, "10", float("inf"), float("nan"), None, b"10"]
    for field in ("budget_usd", "wall_clock_hours"):
        _no("SwarmUsage", field, bad)
        _no_wire("SwarmUsage", field, ['"10"', "true", "-1", "1e400", "null"])
        _yes("SwarmUsage", field, [0, 10, 2.5])
        _yes_wire("SwarmUsage", field, ["0", "10", "2.5"])


# C13 — I10: THE SWARM WITHOUT CRITERIA, WITHOUT A ROSTER; but a board may be empty.
def test_c13_a_swarm_without_criteria_or_roster_is_refused():
    _queries()
    for field in ("criteria", "roster"):
        _one("missing", (field,), _make, "SwarmState", **{field: OMIT})
        _no("SwarmState", field, [[]], "too_short")
        _no_wire("SwarmState", field, ["[]"])
        _no("SwarmState", field, [[""]])
    _yes("SwarmState", "tasks", [[]])
    _yes_wire("SwarmState", "tasks", ["[]"])


# C14 — I10: mode is exactly "swarm".
def test_c14_the_mode_of_a_swarm_state_is_exact():
    _queries()
    core = REPO / "api/control-plane/components/schemas/core/core.yaml"
    run_mode = yaml.safe_load(core.read_text(encoding="utf-8"))["RunMode"]
    # The oracle: the modes are closed, and "chain" is the other one.
    assert run_mode["enum"] == ["chain", "swarm"]
    assert run_mode["x-open-enum"] is False
    _no("SwarmState", "mode", ["chain", "swarm\n", "Swarm", "", 1, None, b"swarm"])


# C15 — I10: state is an OPEN lowercase token.
def test_c15_state_is_an_open_token():
    _queries()
    bad = ["Running", "waiting on you", "a\n", "", "_x", b"running", 1, None]
    _no("SwarmState", "state", bad)
    words = ["running", "waiting_on_you", "paused_on_a_brain_edit", "at_the_merge_gate"]
    words += ["waiting_on_the_tech_lead", "completed", "merged"]
    _yes("SwarmState", "state", [*words, "paused_on_a_budget"])


# C16 — I11: THE VERDICT IS CLOSED, and required.
def test_c16_the_verdict_is_one_of_five_and_required():
    _queries()
    bad = ["Verified_by_kroker", "verified", "done", "verified_by_kroker\n", "not verified yet"]
    _no("CriterionState", "kroker", [*bad, "", 1, None], "literal_error")
    _one("missing", ("kroker",), _make, "CriterionState", kroker=OMIT)
    _yes("CriterionState", "kroker", VERDICTS)


# C17 — I11: the agent's cell is done, working or nothing; a verifier is a principal.
def test_c17_the_agents_cell_is_closed_and_may_be_empty():
    _queries()
    _no("CriterionState", "agent_says", ["Done", "working\n", "", "finished", 1, b"done"])
    _yes("CriterionState", "agent_says", [None, "done", "working"])
    assert _make("CriterionState", agent_says=OMIT).agent_says is None
    _no("CriterionState", "verifier", ["usr_1"], "model_type")


# C18 — I12, I13: closed words, and the family's token.
def test_c18_the_closed_words_of_a_session_and_a_column_are_exact():
    _queries()
    _no("RosterSession", "status", ["Active", "", 1, None])
    _yes("RosterSession", "status", ["active", "revoked"])
    _no("RosterSession", "role", ["owner", "Builder", "", "builder\n"])
    _yes("RosterSession", "role", ROLES)
    _no("RosterSession", "model_family", ["GPT", "gpt 4", "gpt-4"])
    _yes("RosterSession", "model_family", ["gpt_4"])
    _no("TaskState", "column", ["Open", "done", "", None])
    _yes("TaskState", "column", COLUMNS)


# C19 — I13: each of the task's optional facts, when given, is held to its rule.
def test_c19_a_tasks_optional_facts_refuse_what_they_are_not():
    _queries()
    bad = ["a" * 41, "a" * 63, "a" * 65, "A" * 40, "g" * 40, "a" * 40 + "\n", ""]
    _no("TaskState", "commit", [*bad, b"a" * 40])
    _yes("TaskState", "commit", ["a" * 40, "a" * 64, None])
    assert _make("TaskState", commit=OMIT).commit is None
    _no("TaskState", "lease_expires_at", [NAIVE])
    _no_wire("TaskState", "lease_expires_at", [NAIVE_TEXT])
    _no("TaskState", "claimant", ["usr_1"], "model_type")
    claimant = good(_cls("TaskState")).model_dump()["claimant"]
    _no("TaskState", "claimant", [{**claimant, "x": 1}])
    _no("TaskState", "note", ["  "])
    _no("TaskState", "reopened", [1, 0, "true", "false", None, b"1", []])
    _no_wire("TaskState", "reopened", ["1", "0", '"true"', "null"])
    for given, raw in ((True, "true"), (False, "false")):
        assert _make("TaskState", reopened=given).reopened is given
        assert _read("TaskState", raw, "reopened").reopened is given


# C20 — I2: every refusal of C01–C22 is exactly ValidationError, with a message. C20 does not
# run itself (it would not end), nor C21, which refuses nothing.
def test_c20_every_refusal_is_exactly_a_validation_error_with_a_message():
    _queries()
    rows = [
        row
        for name, row in sorted(globals().items())
        if name.startswith("test_c") and name[6:8] not in ("20", "21")
    ]
    assert len(rows) == 20
    for row in rows:
        SEEN.clear()
        row()
        assert SEEN, row.__name__
        for exc in SEEN:
            assert type(exc) is ValidationError, row.__name__
            assert exc.error_count() >= 1, row.__name__
            for error in exc.errors():
                assert isinstance(error["msg"], str) and error["msg"], row.__name__


# C21 — I4, I13: a task's lease time stays a datetime, and aware, through the round trip.
def test_c21_a_lease_time_stays_aware_through_the_round_trip():
    queries = _queries()
    given = datetime(2026, 11, 27, 17, 5, 30, tzinfo=UTC)
    task = _make("TaskState", lease_expires_at=given)
    assert task.lease_expires_at == given
    assert type(task.lease_expires_at) is datetime
    for again in (
        queries.TaskState.model_validate(task.model_dump()),
        queries.TaskState.model_validate_json(task.model_dump_json()),
    ):
        assert again == task
        assert again.lease_expires_at.tzinfo is not None
    assert json.loads(task.model_dump_json()) == task.model_dump(mode="json")
    # The same time one level down, in the swarm that holds that task.
    state = _make("SwarmState", tasks=[task])
    for again in (
        queries.SwarmState.model_validate(state.model_dump()),
        queries.SwarmState.model_validate_json(state.model_dump_json()),
    ):
        nested = again.tasks[0].lease_expires_at
        assert nested.tzinfo is not None
        assert nested == given


# C22 — I2, I4, I10: EVERY LIST IS STRICT, and keeps what it was given in the order given.
def test_c22_every_list_is_strict_and_keeps_the_order_given():
    _queries()
    for name, field, item_name, key in LISTS:
        first, second = (_make(item_name, **{key: word}) for word in ("a", "b"))
        shapes = [(first,), {first}, "x", {"a": first}, None]
        _no(name, field, shapes, "list_type")
        _no_wire(name, field, ["{}", '"x"', "1", "null"])
        # Both orders, so that no sort passes; and the same item twice.
        for given in ([first, second], [second, first], [first, first]):
            words = [getattr(item, key) for item in given]
            raw = json.dumps([item.model_dump(mode="json") for item in given])
            for built in (_make(name, **{field: given}), _read(name, raw, field)):
                assert [getattr(item, key) for item in getattr(built, field)] == words, field
