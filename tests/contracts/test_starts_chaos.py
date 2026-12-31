"""The starts, the refusals: what `sdlc.contracts.starts` must not accept (T034).

Complements `test_starts.py` (the happy path). This file pins the refusals of T034's Part C,
`.workspace/tmp/2026-11-27-p7-T034-contract.md`; C01-C23 are written by qa-chaos. The good
instances come from the first file's table, through `good()`. The module is imported inside
`_starts()`, never at the top of the file, so that red is one failure per test, each with its type.
"""

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from pydantic import BaseModel, Field, JsonValue, ValidationError

from tests.contracts.test_starts import EIGHT, FIELDS, OMIT, TWELVE, _wire, good

REPO = Path(__file__).resolve().parents[2]


def _starts():
    """The starts, imported inside each test: red is one failure per test, each with its type."""
    import sdlc.contracts.starts as starts

    return starts


# --- T034: C01–C23, written by qa-chaos ---


# Every ValidationError a row raises is kept here; C16 runs those rows and judges what they raised.
SEEN: list = []
RUNS = ("GraphStart", "SwarmStart")
OPTIONAL = {
    "GraphStart": ("external_ref", "rerun_of", "budget_usd", "gate_overrides", "repository"),
    "SwarmStart": ("external_ref", "rerun_of", "repository"),
}
# Every id field of I5, as (class, field).
ID_FIELDS = [(name, "project_id") for name in EIGHT] + [(name, "rerun_of") for name in RUNS]
ID_FIELDS += [("MeasurementStart", f) for f in ("pipeline_id", "draft_version", "live_version")]
ID_FIELDS += [("LabStart", "experiment_id"), ("AssistantTurnStart", "thread_id")]
ID_FIELDS += [("AutomationStart", "automation_id"), ("BrainRevertRequestStart", "space_id")]
ID_FIELDS += [("BrainRevertRequestStart", "version_id")]
NOT_AN_ID = ["", "  ", " a", "a ", "a b", "a\n", 1, None, b"a", ["a"]]
NOT_A_TOKEN = ["", " ", "Console", "chat confirm", "_token", "a\n", b"a", 1, None]
# The six token fields of C20.
TOKEN_FIELDS = [("GraphStart", f) for f in ("source", "channel", "mode")]
TOKEN_FIELDS += [("RosterEntry", "model_family"), ("SwarmStart", "join_policy")]
TOKEN_FIELDS += [("LabStart", "case_set")]
TOKEN = r"^[a-z][a-z0-9_]*$"
SHA = "a" * 64
# A number as a key's value, inside a list, and inside a nested object: Python and JSON text.
PLACES = (lambda x: {"k": x}, lambda x: {"k": [x]}, lambda x: {"k": {"n": x}})
TEXT_PLACES = ('{{"k": {}}}', '{{"k": [{}]}}', '{{"k": {{"n": {}}}}}')
NON_FINITE = (float("inf"), -float("inf"), float("nan"))
NON_FINITE_TEXT = ("1e400", "-1e400", "1e999", "NaN", "Infinity", "-Infinity")


def _refused(call, *args, **kwargs) -> ValidationError:
    with pytest.raises(ValidationError) as raised:
        call(*args, **kwargs)
        pytest.fail(f"accepted: {call.__name__} {args!r} {kwargs!r}")
    SEEN.append(raised.value)
    return raised.value


def _one(kind: str, loc: tuple, call, *args, **kwargs) -> None:
    """Refused with exactly one error, of that type, at that loc."""
    errors = _refused(call, *args, **kwargs).errors()
    assert [(e["type"], e["loc"]) for e in errors] == [(kind, loc)], (args, kwargs)


def _no(name: str, field: str, values: list) -> None:
    good(name)  # the control: the good instance builds, so the value is what is refused
    for value in values:
        _refused(good, name, **{field: value})


def _door(name: str):
    """The wire door of the class: model_validate_json."""
    return type(good(name)).model_validate_json


def _no_wire(name: str, field: str, raws: list) -> None:
    for raw in raws:
        _refused(_door(name), _wire(name, field, raw))


def _read(name: str, field: str, raw: str):
    """The field as read from the wire with that raw JSON value: the accepting door."""
    return getattr(_door(name)(_wire(name, field, raw)), field)


def _doc(value_text: str) -> str:
    """The JSON of a PinnedDocument: that value, beside a good sha."""
    return f'{{"value": {value_text}, "sha": "{SHA}"}}'


# C01 — I2: THE REQUIRED FIELDS: one error, "missing", at the field.
def test_c01_every_required_field_of_every_class_is_required():
    _starts()
    for name in TWELVE:
        good(name)
        for field in FIELDS[name]:
            if field not in OPTIONAL.get(name, ()):
                _one("missing", (field,), good, name, **{field: OMIT})


# C02 — I2: no unknown field, by a dict and by JSON text.
def test_c02_no_class_takes_an_unknown_field():
    starts = _starts()
    for name in TWELVE:
        cls = getattr(starts, name)
        doc = {**good(name).model_dump(), "surprise": 1}
        for door, given in ((cls.model_validate, doc), (cls.model_validate_json, json.dumps(doc))):
            _one("extra_forbidden", ("surprise",), door, given)


# C03 — I3: THE START WITHOUT A PROJECT (FR-ID-016).
def test_c03_no_start_is_built_without_a_project():
    _starts()
    for name in EIGHT:
        _one("missing", ("project_id",), good, name, project_id=OMIT)
        _one("string_type", ("project_id",), good, name, project_id=None)
        body = json.loads(good(name).model_dump_json())
        _refused(_door(name), json.dumps({**body, "project_id": None}))
        del body["project_id"]
        _refused(_door(name), json.dumps(body))


# C04 — I5, I8: the identifiers; None is refused on every one SAVE the optional rerun_of.
def test_c04_every_identifier_field_refuses_what_is_no_identifier():
    _starts()
    for name, field in ID_FIELDS:
        _no(name, field, [v for v in NOT_AN_ID if v is not None or field != "rerun_of"])
    for name in RUNS:
        assert good(name, rerun_of=None).rerun_of is None, name
        assert good(name, rerun_of=OMIT).rerun_of is None, name


# C05 — I6: the sha's form, in all five places.
def test_c05_a_malformed_sha_is_refused_in_each_of_its_five_places():
    _starts()
    bad = ["a" * 40, "A" * 64, "a" * 63, "a" * 65, SHA + "\n", " " + SHA, "HEAD", SHA.encode()]
    bad += [None, ""]
    places = [("GraphStart", f) for f in ("graph", "agent_config", "agent_overrides")]
    for name, field in [*places, ("RosterEntry", "agent")]:
        assert getattr(good(name, **{field: {"value": {}, "sha": SHA}}), field).sha == SHA
        _no(name, field, [{"value": {}, "sha": sha} for sha in bad])
    assert good("PinnedDocument", sha=SHA).sha == SHA
    _no("PinnedDocument", "sha", bad)


# C06 — I6: the document is a JSON object, all the way down.
def test_c06_a_document_that_is_not_json_is_refused():
    starts = _starts()
    _no("PinnedDocument", "value", [[], "x", 1, None, b"a"])
    inside = [b"a", {1, 2}, (1, 2), 1j, Decimal("1.5"), datetime(2026, 1, 1)]
    _no("PinnedDocument", "value", [{"k": item} for item in inside] + [{1: "a"}])
    door = starts.PinnedDocument.model_validate_json
    assert door(_doc('{"k": 1}')).value == {"k": 1}
    for raw in ("[]", '"x"', "5", "null"):
        _refused(door, _doc(raw))


# C07 — I7: source is a lowercase token; first, what a lax str field would have let in.
def test_c07_a_source_that_is_no_token_is_refused_on_both_run_starts():
    _starts()

    class Lax(BaseModel):
        source: str

    assert Lax(source=b"a").source == "a"
    for name in RUNS:
        assert good(name, source="console").source == "console"
        _no(name, "source", NOT_A_TOKEN)


# C08 — I12: mode is exact; first, core.yaml's RunMode, closed at two values.
def test_c08_each_run_start_refuses_every_mode_but_its_own():
    _starts()
    core = REPO / "api/control-plane/components/schemas/core/core.yaml"
    run_mode = yaml.safe_load(core.read_text(encoding="utf-8"))["RunMode"]
    assert run_mode["enum"] == ["chain", "swarm"] and run_mode["x-open-enum"] is False
    for name, other in (("GraphStart", "swarm"), ("SwarmStart", "chain")):
        _no(name, "mode", [other, "chain\n", "Chain", "", 1, None, b"chain"])


# C09 — I8: the budget refuses what is no finite number from 0 up.
def test_c09_the_budget_refuses_at_both_doors():
    _starts()
    _no("GraphStart", "budget_usd", [True, "10", -1, float("nan"), float("inf"), b"10"])
    _no_wire("GraphStart", "budget_usd", ['"10"', "true", "-1", "1e400"])
    for raw, value in (("null", None), ("10", 10), ("0", 0)):
        assert _read("GraphStart", "budget_usd", raw) == value, raw


# C10 — I9: the required text, and external_ref when it is given.
def test_c10_blank_or_non_text_is_refused_by_every_text_field():
    _starts()
    bad = ["", "   ", "\n", 1, None, b"x", ["x"]]
    fields = [("GraphStart", "title"), ("GraphStart", "description"), ("SwarmStart", "goal")]
    for name, field in [*fields, ("AssistantTurnStart", "text")]:
        _no(name, field, bad)
    _no("GraphStart", "external_ref", [v for v in bad if v is not None])
    assert good("GraphStart", external_ref=None).external_ref is None
    assert good("GraphStart", external_ref=OMIT).external_ref is None


# C11 — I10: THE SWARM WITHOUT CRITERIA (FR-SWM-001: at least one).
def test_c11_a_swarm_without_criteria_is_not_a_swarm():
    _starts()
    _one("missing", ("criteria",), good, "SwarmStart", criteria=OMIT)
    _one("too_short", ("criteria",), good, "SwarmStart", criteria=[])
    _no_wire("SwarmStart", "criteria", ["[]"])
    _no("SwarmStart", "criteria", [[""], ["  "], ("one",), "one"])


# C12 — I10: the roster, its entries and the closed roles.
def test_c12_the_roster_is_at_least_one_whole_entry_with_a_known_role():
    _starts()
    _one("missing", ("roster",), good, "SwarmStart", roster=OMIT)
    _no("SwarmStart", "roster", [[]])
    for field in FIELDS["RosterEntry"]:
        entry = good("RosterEntry").model_dump()
        del entry[field]
        _one("missing", ("roster", 0, field), good, "SwarmStart", roster=[entry])
    _no("RosterEntry", "role", ["owner", "Builder", "", "builder\n"])


# C13 — I4, I10: the three bounds.
def test_c13_the_bounds_refuse_what_is_no_bound():
    _starts()
    _no("SwarmBounds", "max_claims", [0, -1, True, False, 1.0, 3.5, "3", "", None])
    _no_wire("SwarmBounds", "max_claims", ['"20"', "true", "20.0", "2e1", "1e3", "-1"])
    assert good("SwarmBounds", max_claims=20).max_claims == 20
    assert _read("SwarmBounds", "max_claims", "20") == 20
    _no("SwarmBounds", "budget_usd", [-1, "20", True, float("inf")])
    hours = "max_wall_clock_hours"
    _no("SwarmBounds", hours, [0, -2, True, "2", float("nan"), float("inf")])
    for value in (2, 2.5):
        assert good("SwarmBounds", max_wall_clock_hours=value).max_wall_clock_hours == value
    _no_wire("SwarmBounds", hours, ["0", '"2"', "1e400"])
    assert _read("SwarmBounds", hours, "2.5") == 2.5


# C14 — I10, I11: shadow is True or False and nothing like them.
def test_c14_shadow_is_strictly_a_bool_at_both_doors():
    _starts()
    for name in ("SwarmStart", "AutomationStart"):
        _no(name, "shadow", [1, 0, "true", "false", None, b"1", []])
        _no_wire(name, "shadow", ["1", "0", '"true"', "null"])
        assert _read(name, "shadow", "true") is True, name
        assert _read(name, "shadow", "false") is False, name


# C15 — I11: the six's own fields.
def test_c15_cases_and_case_set_refuse_and_a_session_has_no_mode():
    _starts()
    _one("missing", ("cases",), good, "MeasurementStart", cases=OMIT)
    _no("MeasurementStart", "cases", [[], [""], ("a",)])
    _no("LabStart", "case_set", ["Dev", "", "a b", "a\n"])
    for case_set in ("dev", "validation", "hidden"):
        assert good("LabStart", case_set=case_set).case_set == case_set
    _one("extra_forbidden", ("mode",), good, "AgentSessionStart", mode="chain")


# C16 — I2: every refusal of C01-C15 and C20-C23 is exactly ValidationError, and says something.
def test_c16_every_refusal_is_exactly_a_validation_error_with_a_message():
    _starts()
    SEEN.clear()
    for number in (*range(1, 16), *range(20, 25)):
        prefix = f"test_c{number:02}_"
        (row,) = [value for key, value in globals().items() if key.startswith(prefix)]
        before = len(SEEN)
        row()
        assert len(SEEN) > before, prefix
    for exc in SEEN:
        assert type(exc) is ValidationError, type(exc).__name__
        assert exc.error_count() >= 1, exc
        assert all(isinstance(e["msg"], str) and e["msg"] for e in exc.errors()), exc


# C17 — I2: a nested model is closed too; the loc names the path.
def test_c17_an_unknown_key_inside_a_nested_model_is_refused_at_its_path():
    starts = _starts()
    swarm = [("principal",), ("bounds",), ("roster", 0), ("roster", 0, "agent")]
    for name, path in [*(("SwarmStart", p) for p in swarm), ("GraphStart", ("graph",))]:
        doc = good(name).model_dump()
        inner = doc
        for step in path:
            inner = inner[step]
        inner["surprise"] = 1
        door = getattr(starts, name).model_validate
        _one("extra_forbidden", (*path, "surprise"), door, doc)


# C18 — I7: channel and join policy are lowercase tokens.
def test_c18_a_channel_or_a_join_policy_that_is_no_token_is_refused():
    _starts()
    for name in RUNS:
        _no(name, "channel", ["", " ", "Browser", "chat confirm", "_token", "a\n"])
    _no("SwarmStart", "join_policy", ["", "Internal roles only", "a b", "internal\n"])
    assert good("SwarmStart", join_policy="anyone_new").join_policy == "anyone_new"


# C19 — I5, I7, I9: ONE TRAILING LINE BREAK; first, text keeps its line breaks (H14).
def test_c19_one_trailing_line_break_is_refused_where_a_pattern_or_a_list_rules():
    _starts()
    assert good("GraphStart", title="t\n").title == "t\n"
    for name, field in ID_FIELDS:
        _no(name, field, ["a\n"])
    for name in RUNS:
        _no(name, "source", ["console\n"])
        _no(name, "channel", ["browser\n"])
    _no("GraphStart", "mode", ["chain\n"])
    _no("RosterEntry", "role", ["builder\n"])


# C20 — I7, I8: a token is a STRING first; first, what lax str fields would have let in.
def test_c20_every_token_field_refuses_what_is_not_a_string():
    _starts()

    class Lax(BaseModel):
        source: str

    class LaxToken(BaseModel):
        source: str = Field(pattern=TOKEN)

    assert Lax(source=b"a").source == "a"
    assert LaxToken(source=b"console").source == "console"
    for name, field in TOKEN_FIELDS:
        _no(name, field, [1, 1.0, True, None, b"x", ["x"]])
        _no_wire(name, field, ["1", "null", "true", '["x"]', "{}"])
    _no("RosterEntry", "model_family", ["", "GPT", "gpt 4", "gpt-4", "_x", "a\n", "claude."])
    for family in ("anthropic", "gpt_5", "x", "a_1"):
        assert good("RosterEntry", model_family=family).model_family == family


# C21 — I5: the items of cases, each at its own index.
def test_c21_a_case_that_is_no_identifier_is_refused_at_its_index():
    _starts()
    assert good("MeasurementStart", cases=["a", "b"]).cases == ["a", "b"]
    # The order GIVEN, never a sorted one, at both doors.
    assert good("MeasurementStart", cases=["b", "a"]).cases == ["b", "a"]
    assert _read("MeasurementStart", "cases", '["b", "a"]') == ["b", "a"]
    for bad in ["", "  ", " a", "a b", "a\n", 1, None, b"a", ["a"]]:
        for index, cases in enumerate(([bad, "b"], ["a", bad])):
            errors = _refused(good, "MeasurementStart", cases=cases).errors()
            assert [e["loc"] for e in errors] == [("cases", index)], cases
    _no_wire("MeasurementStart", "cases", ['["a", "a b"]'])


# C22 — I8: gate_overrides is an object, keyed by gate names that nothing closes.
def test_c22_gate_overrides_is_an_object_of_gate_names():
    _starts()
    field = "gate_overrides"
    _no("GraphStart", field, [[], ["clarify"], "clarify", True, 10, None, b"{}"])
    _no("GraphStart", field, [{key: {}} for key in ("", "a b", "a\n", " a")])
    unknown = {"not_a_gate": {}, "Clarify": {}}
    assert good("GraphStart", gate_overrides=unknown).gate_overrides == unknown
    inside = [{"k": item} for item in (b"x", {1}, (1,), 1j)] + [{1: "a"}]
    _no("GraphStart", field, [{"clarify": override} for override in inside])
    # EACH override is an object; an empty one is. A gate name is a str.
    _no("GraphStart", field, [{"clarify": override} for override in (1, [], "x", None)])
    empty = {"clarify": {}}
    assert good("GraphStart", gate_overrides=empty).gate_overrides == empty
    _no("GraphStart", field, [{1: {}}])
    _no_wire("GraphStart", field, ["[]", '"clarify"', "1", "true", '{"a b": {}}'])
    given = {"clarify": {"when": 3}}
    assert _read("GraphStart", field, json.dumps(given)) == given


# C23 — I6, I8: NO NON-FINITE FLOAT ANYWHERE; first, what a plain JsonValue dict lets in.
def test_c23_no_non_finite_float_is_held_by_a_document_or_an_override():
    _starts()

    class Lax(BaseModel):
        value: dict[str, JsonValue]

    lax = [Lax(value={"k": x}) for x in NON_FINITE]
    lax += [Lax.model_validate_json(f'{{"value": {{"k": {x}}}}}') for x in NON_FINITE_TEXT]
    for accepted in lax:
        assert json.loads(accepted.model_dump_json()) == {"value": {"k": None}}, accepted
    values = [place(x) for place in PLACES for x in NON_FINITE]
    texts = [place.format(x) for place in TEXT_PLACES for x in NON_FINITE_TEXT]
    _no("PinnedDocument", "value", values)
    _no("GraphStart", "graph", [{"value": value, "sha": SHA} for value in values])
    for text in texts:
        _refused(_door("PinnedDocument"), _doc(text))
    _no_wire("GraphStart", "graph", [_doc(text) for text in texts])
    _no("GraphStart", "gate_overrides", [{"clarify": value} for value in values])
    _no_wire("GraphStart", "gate_overrides", [f'{{"clarify": {text}}}' for text in texts])
    for number in (1e308, 2.5, -3, 1000000000000000000):
        for place in PLACES:
            value = place(number)
            for model, held in (
                (good("PinnedDocument", value=value), lambda m: m.value),
                (good("GraphStart", graph={"value": value, "sha": SHA}), lambda m: m.graph.value),
            ):
                again = type(model).model_validate(model.model_dump())
                from_json = type(model).model_validate_json(model.model_dump_json())
                assert held(model) == held(again) == held(from_json) == value, value


# C24 — CR-P3-05 §1: `repository` is optional on both run starts. Absent or null is greenfield;
# given, it is a RepositoryRef: a closed object with a text url and a base branch that is a git
# ref name. Which urls a run accepts is the engine's to refuse, so no url form is refused here.
def test_c24_the_repository_is_optional_and_when_given_is_a_closed_ref():
    starts = _starts()
    ref = {"url": "https://git.example.test/acme/widgets.git", "base_branch": "main"}
    for name in RUNS:
        assert good(name, repository=OMIT).repository is None  # absent: greenfield
        assert good(name, repository=None).repository is None  # null: greenfield
        built = good(name, repository=ref).repository
        assert type(built) is starts.RepositoryRef and built.base_branch == "main", name
        body = json.loads(good(name).model_dump_json())
        del body["repository"]  # an old history's start, with no repository key at all
        assert _door(name)(json.dumps(body)).repository is None, name
        _no(name, "repository", ["https://git.example.test/a.git", [ref], 1, True, b"x"])
        _one(
            "extra_forbidden",
            ("repository", "password"),
            good,
            name,
            repository={**ref, "password": "x"},
        )
        _one("missing", ("repository", "url"), good, name, repository={"base_branch": "main"})
        _one("missing", ("repository", "base_branch"), good, name, repository={"url": ref["url"]})
        for url in (1, None, b"https://x.test/r.git", ["x"], "   "):
            _refused(good, name, repository={**ref, "url": url})
        for branch in ["-main", "--upload-pack=x", "a..b", "a b", "", "a\x00b", "a.lock", "a/"]:
            _refused(good, name, repository={**ref, "base_branch": branch})
        for branch in (1, None, b"main"):
            _refused(good, name, repository={**ref, "base_branch": branch})
        assert _read(name, "repository", "null") is None, name
        assert _read(name, "repository", json.dumps(ref)).base_branch == "main", name
        _no_wire(name, "repository", ['"https://git.example.test/a.git"', "[]", "1", "true"])
        extra = json.dumps({**ref, "password": "x"})
        _refused(_door(name), _wire(name, "repository", extra))
