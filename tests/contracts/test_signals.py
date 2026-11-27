"""The engine's signals, the answer reply and the principal they are signed by (CR-03, CR-21; T033).

This file pins `sdlc.contracts.signals` (the eleven signals and the fencing value's type),
`sdlc.contracts.answers` (`AnswerResult`) and `sdlc.contracts.principals` (`Principal`,
`AgentSessionRef`, `OnBehalfOf`), against this contract's Part B. H01-H14 are written by
qa-happy (T033), with the builders that every test takes its instances from; the block below
the marker is qa-chaos's (T033, C01-C16). The modules are imported inside each helper, never at
the top of the file, so that red is one failure per test, each with its type. A `dec_` id is
written by the codec (`sdlc.contracts.ids`, T032), never by hand.
"""

import inspect
import json

import pytest
from pydantic import BaseModel, ValidationError


def _signals():
    """The signals, imported inside each test: red is one failure per test, each with its type."""
    import sdlc.contracts.signals as signals

    return signals


def _answers():
    """The answer reply, imported inside each test: one failure per test, each with its type."""
    import sdlc.contracts.answers as answers

    return answers


def _principals():
    """The principals, imported inside each test: one failure per test, each with its type."""
    import sdlc.contracts.principals as principals

    return principals


# --- T033: H01–H14, written by qa-happy ---


# The good instances: one builder per class, each a function that imports its module and returns
# the instance. Every builder takes overrides; OMIT as an override leaves that key out of the call.
OMIT = object()


def _fields(defaults: dict, overrides: dict) -> dict:
    """The keyword arguments: the defaults, overridden; an override of OMIT leaves its key out."""
    merged = {**defaults, **overrides}
    return {name: value for name, value in merged.items() if value is not OMIT}


def _principal(**overrides):
    """A Principal of kind person, the answering person (I3)."""
    principals = _principals()
    defaults = {"id": "usr_1", "kind": "person", "display_name": "Ana"}
    return principals.Principal(**_fields(defaults, overrides))


def _on_behalf_of(**overrides):
    """An OnBehalfOf, the project prj_1 (I3)."""
    principals = _principals()
    return principals.OnBehalfOf(**_fields({"type": "project", "id": "prj_1"}, overrides))


def _agent_session_ref(**overrides):
    """An AgentSessionRef: the builder role, on behalf of the project prj_1 (I3)."""
    principals = _principals()
    defaults = {"role": "builder", "on_behalf_of": _on_behalf_of()}
    return principals.AgentSessionRef(**_fields(defaults, overrides))


def _agent(**overrides):
    """A Principal of kind agent_session: session ses_1, with its AgentSessionRef (I3)."""
    principals = _principals()
    defaults = {"id": "ses_1", "kind": "agent_session", "agent_session": _agent_session_ref()}
    return principals.Principal(**_fields(defaults, overrides))


def _signal(name: str, defaults: dict, overrides: dict):
    """One signal of signals.py, built from its defaults with the overrides applied."""
    signals = _signals()
    return getattr(signals, name)(**_fields(defaults, overrides))


def _decide(**overrides):
    from sdlc.contracts.ids import encode_decision_id

    defaults = {
        "decision_id": encode_decision_id("wf-1", "gate_1"),
        "decision_version": 1,
        "outcome": "approve",
        "guidance": "look at the tests",
        "principal": _principal(),
        "channel": "browser",
    }
    return _signal("Decide", defaults, overrides)


def _steer(**overrides):
    return _signal("Steer", {"text": "go on", "principal": _principal()}, overrides)


def _cancel(**overrides):
    return _signal("Cancel", {"principal": _principal()}, overrides)


def _pull_task(**overrides):
    return _signal("PullTask", {"task_id": "task_1", "principal": _principal()}, overrides)


def _push_task(**overrides):
    defaults = {"task_id": "task_1", "fencing_value": 3, "principal": _principal()}
    return _signal("PushTask", defaults, overrides)


def _release_task(**overrides):
    defaults = {"task_id": "task_1", "fencing_value": 3, "principal": _principal()}
    return _signal("ReleaseTask", defaults, overrides)


def _claim(**overrides):
    return _signal("Claim", {"task_id": "task_1", "principal": _agent()}, overrides)


def _release(**overrides):
    defaults = {"task_id": "task_1", "fencing_value": 3, "principal": _agent()}
    return _signal("Release", defaults, overrides)


def _evidence(**overrides):
    defaults = {
        "task_id": "task_1",
        "fencing_value": 3,
        "commit": "0123456789abcdef0123456789abcdef01234567",
        "summary": "done",
        "principal": _agent(),
    }
    return _signal("Evidence", defaults, overrides)


def _revoke(**overrides):
    return _signal("Revoke", {"session_id": "ses_1", "principal": _principal()}, overrides)


def _brain_version_reverted(**overrides):
    defaults = {"version_id": "ver_1", "principal": _principal()}
    return _signal("BrainVersionReverted", defaults, overrides)


def _answer_result(**overrides):
    """An AnswerResult: won, by the person (I12)."""
    answers = _answers()
    defaults = {"result": "won", "winner": _principal()}
    return answers.AnswerResult(**_fields(defaults, overrides))


# The fifteen classes under test, each with its builder: the one place the good instances are.
GOOD_BUILDERS = (
    _decide,
    _steer,
    _cancel,
    _pull_task,
    _push_task,
    _release_task,
    _claim,
    _release,
    _evidence,
    _revoke,
    _brain_version_reverted,
    _answer_result,
    _principal,
    _agent_session_ref,
    _on_behalf_of,
)

# The field names of each class, in Part B's order (I2, I13): the expected field order, as data.
FIELDS = {
    "Decide": ("decision_id", "decision_version", "outcome", "guidance", "principal", "channel"),
    "Steer": ("text", "principal"),
    "Cancel": ("principal",),
    "PullTask": ("task_id", "principal"),
    "PushTask": ("task_id", "fencing_value", "principal"),
    "ReleaseTask": ("task_id", "fencing_value", "principal"),
    "Claim": ("task_id", "principal"),
    "Release": ("task_id", "fencing_value", "principal"),
    "Evidence": ("task_id", "fencing_value", "commit", "summary", "principal"),
    "Revoke": ("session_id", "principal"),
    "BrainVersionReverted": ("version_id", "principal"),
    "AnswerResult": ("result", "winner"),
    "Principal": ("id", "kind", "display_name", "agent_session"),
    "AgentSessionRef": ("role", "on_behalf_of"),
    "OnBehalfOf": ("type", "id"),
}


# H01 — I2: each of the fifteen is a frozen pydantic model; setting an attribute raises; two good
# instances built alike are == and hash equal.
def test_h01_each_of_the_fifteen_is_a_frozen_model_with_value_equality():
    _signals()
    _answers()
    _principals()
    assert len(GOOD_BUILDERS) == 15
    for build in GOOD_BUILDERS:
        instance = build()
        cls = type(instance)
        assert issubclass(cls, BaseModel), cls
        field = next(iter(cls.model_fields))
        with pytest.raises(ValidationError):
            setattr(instance, field, getattr(instance, field))
        twin = build()
        assert instance == twin and hash(instance) == hash(twin), cls


# H02 — I2: THE ROUND TRIP, every model: through model_dump and through model_dump_json, each
# read back equal and as exactly its class.
def test_h02_every_model_round_trips_through_python_and_through_json():
    _signals()
    _answers()
    _principals()
    for build in GOOD_BUILDERS:
        instance = build()
        cls = type(instance)
        again = cls.model_validate(instance.model_dump())
        assert again == instance and type(again) is cls, cls
        from_json = cls.model_validate_json(instance.model_dump_json())
        assert from_json == instance and type(from_json) is cls, cls


# H03 — I2: the dump's keys are the field names in Part B's order; the JSON is the dump; the
# optional fields that are None are keys all the same.
def test_h03_the_dump_has_the_fields_in_order_and_the_json_is_the_dump():
    _signals()
    _answers()
    _principals()
    for build in GOOD_BUILDERS:
        instance = build()
        name = type(instance).__name__
        dumped = instance.model_dump()
        assert list(dumped) == list(FIELDS[name]), name
        from_json = json.loads(instance.model_dump_json())
        assert from_json == dumped, name
        for key in ("guidance", "display_name", "agent_session"):
            if key in FIELDS[name]:
                assert key in dumped, name
                assert (dumped[key] is None) == (getattr(instance, key) is None), name
                assert (from_json[key] is None) == (getattr(instance, key) is None), name


# H04 — I3: a person, the system, and an agent session each build; display_name given and omitted.
def test_h04_a_person_the_system_and_an_agent_session_each_build():
    principals = _principals()
    person = _principal(id="usr_1", kind="person", display_name="Ana")
    anonymous = _principal(id="usr_2", kind="person", display_name=OMIT)
    system = _principal(id="kroker", kind="kroker", display_name=OMIT)
    agent = _agent()
    assert type(person) is principals.Principal and person.display_name == "Ana"
    assert anonymous.display_name is None and system.display_name is None
    assert system.kind == "kroker" and system.agent_session is None
    assert agent.kind == "agent_session"
    assert agent.agent_session == _agent_session_ref(role="builder")
    assert agent.agent_session.on_behalf_of == _on_behalf_of(type="project", id="prj_1")


# H05 — I3: the closed lists as the sources give them: the three known kinds, the five roles
# and the two on-behalf-of types each build; AgentSessionRef and OnBehalfOf are built alone.
def test_h05_the_closed_lists_as_the_sources_give_them():
    principals = _principals()
    ids_of = {"person": "usr_1", "kroker": "kroker", "agent_session": "ses_1"}
    for kind, id_ in ids_of.items():
        extra = {"agent_session": _agent_session_ref()} if kind == "agent_session" else {}
        built = _principal(kind=kind, id=id_, display_name=OMIT, **extra)
        assert built.kind == kind
    for role in ("researcher", "builder", "reviewer", "auditor", "coordinator"):
        assert _agent_session_ref(role=role).role == role
    for kind_of_owner in ("person", "project"):
        built = _on_behalf_of(type=kind_of_owner, id="usr_1")
        assert built.type == kind_of_owner
    assert isinstance(_agent_session_ref(), principals.AgentSessionRef)
    assert isinstance(_on_behalf_of(), principals.OnBehalfOf)


# H06 — I4: the fencing value is an integer on each of the four fields that hold one;
# FencingValue is a public name of signals.
def test_h06_the_fencing_value_is_an_integer_on_each_field_that_holds_one():
    signals = _signals()
    assert hasattr(signals, "FencingValue")
    for build in (_evidence, _release, _push_task, _release_task):
        for value in (1, 2, 1000000000000):
            instance = build(fencing_value=value)
            assert type(instance.fencing_value) is int, build.__name__
            assert instance.fencing_value == value, build.__name__


# H07 — I7: Decide, whole: every field given; guidance None builds too and reads None.
def test_h07_decide_is_built_whole_and_its_guidance_may_be_none():
    _signals()
    from sdlc.contracts.ids import encode_decision_id

    decide = _decide()
    assert decide.decision_id == encode_decision_id("wf-1", "gate_1")
    assert decide.decision_version == 1 and decide.outcome == "approve"
    assert decide.guidance == "look at the tests"
    assert decide.principal == _principal() and decide.channel == "browser"
    assert _decide(guidance=None).guidance is None


# H08 — I5, I7: for each workflow id and key, Decide accepts the codec's id, and the codec
# decodes it to the address it was encoded from.
def test_h08_the_decision_id_is_the_codecs_address_for_each_workflow_and_key():
    _signals()
    from sdlc.contracts.ids import DecisionAddress, decode_decision_id, encode_decision_id

    for workflow_id in ("wf-1", "a/b?c#d.e", "flux — résumé"):
        for key in ("gate_1", "k"):
            decision_id = encode_decision_id(workflow_id, key)
            decide = _decide(decision_id=decision_id)
            assert decide.decision_id == decision_id
            assert decode_decision_id(decide.decision_id) == DecisionAddress(workflow_id, key)


# H09 — I9: the board's three: Claim and Release build; Evidence builds with a 40-hex commit and a
# 64-hex commit, and a summary with inner spaces and a line break.
def test_h09_the_boards_claim_release_and_evidence_build():
    _signals()
    assert _claim().task_id == "task_1"
    assert _release().fencing_value == 3
    for commit in ("0123456789abcdef0123456789abcdef01234567", "0123456789abcdef" * 4):
        evidence = _evidence(commit=commit, summary="two  spaces\nand a line break")
        assert evidence.commit == commit
        assert evidence.summary == "two  spaces\nand a line break"


# H10 — I10: pull to local: PullTask, PushTask and ReleaseTask build with a task id, and the
# last two with a fencing value.
def test_h10_pull_push_and_release_of_a_task_build():
    _signals()
    pulled = _pull_task()
    assert pulled.task_id == "task_1"
    assert _push_task().fencing_value == 3
    assert _release_task().fencing_value == 3
    assert pulled.principal == _principal()


# H11 — I8, I11: Steer, Cancel, Revoke and BrainVersionReverted build, each with its principal.
def test_h11_the_runs_steer_cancel_revoke_and_brain_revert_build_with_their_principal():
    _signals()
    assert _steer().principal == _principal()
    assert _cancel().principal == _principal()
    assert _revoke().principal == _principal() and _revoke().session_id == "ses_1"
    assert _brain_version_reverted().principal == _principal()
    assert _brain_version_reverted().version_id == "ver_1"


# H12 — I12: AnswerResult: won with the caller as winner, and late with another person; the
# keys are result and winner; winner is a Principal exactly.
def test_h12_answer_result_is_won_or_late_with_its_winning_principal():
    answers = _answers()
    principals = _principals()
    won = _answer_result(result="won", winner=_principal())
    late = _answer_result(result="late", winner=_principal(id="usr_2", display_name="Bo"))
    for answer in (won, late):
        assert list(answer.model_dump()) == ["result", "winner"]
        assert type(answer) is answers.AnswerResult
        assert type(answer.winner) is principals.Principal
    assert late.winner.id == "usr_2"


# H13 — I13: each module's __all__ is exactly I13's list, and each name is an attribute of it;
# each of the fifteen takes its fields as parameters, in Part B's order.
def test_h13_the_public_names_and_the_parameters_are_exactly_the_contracts():
    signals = _signals()
    answers = _answers()
    principals = _principals()
    expected = {
        principals: ["AgentSessionRef", "OnBehalfOf", "Principal"],
        signals: [
            "BrainVersionReverted",
            "Cancel",
            "Claim",
            "Decide",
            "Evidence",
            "FencingValue",
            "PullTask",
            "PushTask",
            "Release",
            "ReleaseTask",
            "Revoke",
            "Steer",
        ],
        answers: ["AnswerResult"],
    }
    for module, names in expected.items():
        assert list(module.__all__) == names, module.__name__
        for name in names:
            assert hasattr(module, name), f"{module.__name__}.{name}"
    for build in GOOD_BUILDERS:
        cls = type(build())
        assert list(inspect.signature(cls).parameters) == list(FIELDS[cls.__name__]), cls


# H14 — I6: text is used verbatim: Steer.text, Evidence.summary, Decide.outcome and
# Decide.guidance read back exactly as given, inner spaces, a tab, a line break and é included,
# and after a round trip.
def test_h14_text_is_used_verbatim_and_survives_the_round_trip():
    _signals()
    text = "a  b\tc\nd é"
    for build, field in (
        (_steer, "text"),
        (_evidence, "summary"),
        (_decide, "outcome"),
        (_decide, "guidance"),
    ):
        instance = build(**{field: text})
        assert getattr(instance, field) == text, field
        again = type(instance).model_validate_json(instance.model_dump_json())
        assert getattr(again, field) == text, field


# --- T033: C01–C16, appended by qa-chaos ---


# A refusal is (function, args, kwargs). Each of C01-C14 has its own list, built when the test
# asks for it, never at the top level; C15 walks all of the lists again.
REQUIRED = {
    "_decide": ("decision_id", "decision_version", "outcome", "principal", "channel"),
    "_steer": ("text", "principal"),
    "_cancel": ("principal",),
    "_pull_task": ("task_id", "principal"),
    "_push_task": ("task_id", "fencing_value", "principal"),
    "_release_task": ("task_id", "fencing_value", "principal"),
    "_claim": ("task_id", "principal"),
    "_release": ("task_id", "fencing_value", "principal"),
    "_evidence": ("task_id", "fencing_value", "commit", "summary", "principal"),
    "_revoke": ("session_id", "principal"),
    "_brain_version_reverted": ("version_id", "principal"),
    "_answer_result": ("result", "winner"),
    "_principal": ("id", "kind"),
    "_agent_session_ref": ("role", "on_behalf_of"),
    "_on_behalf_of": ("type", "id"),
}
NOT_A_FENCE = [0, -1, True, False, 1.0, 3.5, "3", "", None]
# The malformed ids of C06, written out whole.
MALFORMED_DECISION_IDS = [
    "d2YtMQ.gate_1",
    "dec_d2YtMQ",
    "dec_a.b.c",
    "dec_d2YtMQ.",
    "dec_d2YtMR.gate_1",
    "dec__w.k",
    " dec_d2YtMQ.gate_1",
    "",
]
BLANK = ["", "   ", "\n"]
KNOWN_CHANNELS = ["browser", "token", "chat_confirm", "notification", "automation", "gateway"]


def _refusal(function, args, kwargs) -> ValidationError:
    """The ValidationError the call raises; a call that is accepted fails, naming itself."""
    call = f"{function.__name__}(*{args!r}, **{kwargs!r})"
    with pytest.raises(ValidationError) as raised:
        function(*args, **kwargs)
        pytest.fail(f"accepted: {call}")
    return raised.value


def _overrides(build, field: str, values: list) -> list:
    """One refusal per value: the builder with that field overridden."""
    return [(build, (), {field: value}) for value in values]


def _wire(model: BaseModel, field: str, literal: str) -> str:
    """The model's JSON text with that field's value written as the literal, character for it."""
    data = model.model_dump()
    del data[field]
    return json.dumps(data)[:-1] + f', "{field}": {literal}}}'


def _wire_refusals(build, field: str, literals: list) -> list:
    model = build()
    door = type(model).model_validate_json
    return [(door, (_wire(model, field, literal),), {}) for literal in literals]


def _missing_field_refusals() -> list:
    """C01: (builder name, field, refusal), for each class and each of its required fields."""
    builders = {build.__name__: build for build in GOOD_BUILDERS}
    return [
        (name, field, (builders[name], (), {field: OMIT}))
        for name, fields in REQUIRED.items()
        for field in fields
    ]


def _unknown_field_refusals() -> list:
    """C02: (class name, extra key, refusal), by a dict and by JSON text, for each class."""
    refusals = []
    for build in GOOD_BUILDERS:
        model = build()
        cls = type(model)
        # A key the class does not have: a fence where there is none, else a branch.
        extra = "branch" if "fencing_value" in FIELDS[cls.__name__] else "fencing_value"
        data = {**model.model_dump(), extra: 1}
        refusals.append((cls.__name__, extra, (cls.model_validate, (data,), {})))
        refusals.append((cls.__name__, extra, (cls.model_validate_json, (json.dumps(data),), {})))
    return refusals


def _fence_refusals() -> list:
    return _overrides(_evidence, "fencing_value", NOT_A_FENCE)


def _fence_wire_refusals() -> list:
    literals = ['"3"', "true", "3.0", "3e0", "1e3", "-1"]
    return _wire_refusals(_evidence, "fencing_value", literals)


def _decision_version_refusals() -> list:
    in_python = _overrides(_decide, "decision_version", NOT_A_FENCE)
    return in_python + _wire_refusals(_decide, "decision_version", ['"1"'])


def _decision_id_refusals() -> list:
    return _overrides(_decide, "decision_id", MALFORMED_DECISION_IDS)


def _outcome_and_channel_refusals() -> list:
    channels = ["", " ", "Browser", "chat confirm", "_token"]
    return _overrides(_decide, "outcome", BLANK) + _overrides(_decide, "channel", channels)


def _guidance_refusals() -> list:
    return _overrides(_decide, "guidance", BLANK)


def _identifier_refusals() -> list:
    values = ["", "  ", " a", "a ", "a b", "a\nb", 1, None, b"a", ["a"]]
    task_holders = (_pull_task, _push_task, _release_task, _claim, _release, _evidence)
    fields = [(build, "task_id") for build in task_holders]
    fields += [(_revoke, "session_id"), (_brain_version_reverted, "version_id")]
    return [refusal for build, field in fields for refusal in _overrides(build, field, values)]


def _text_refusals() -> list:
    not_text = [1, None, ["x"]]
    return _overrides(_steer, "text", ["", " ", "\n", *not_text]) + _overrides(
        _evidence, "summary", ["", *not_text]
    )


def _commit_refusals() -> list:
    good = "0123456789abcdef0123456789abcdef01234567"
    commits = [
        good.upper(),
        "a" * 7,
        "a" * 39,
        "a" * 41,
        "a" * 65,
        "HEAD",
        "main",
        "fix the bug",
        " " + good,
        good + "\n",
    ]
    return _overrides(_evidence, "commit", commits) + [(_evidence, (), {"branch": "main"})]


def _agent_session_presence_refusals() -> list:
    ref = _agent_session_ref()
    refusals = [(_principal, (), {"id": "ses_1", "kind": "agent_session"})]
    for kind in ("person", "kroker", "service"):
        refusals.append((_principal, (), {"kind": kind, "agent_session": ref}))
    return refusals


def _closed_list_refusals() -> list:
    return (
        _overrides(_agent_session_ref, "role", ["owner", "Builder", ""])
        + _overrides(_on_behalf_of, "type", ["team", "Person"])
        + _overrides(_principal, "id", ["", "a b"])
        + _overrides(_principal, "kind", ["a person", "", "Person"])
    )


def _answer_refusals() -> list:
    return (
        _overrides(_answer_result, "result", ["WON", "won ", "", None, 1, "tied"])
        + _overrides(_answer_result, "winner", [OMIT])
        + _overrides(_answer_result, "winner", ["usr_1"])
    )


# C01 — I2: THE REQUIRED FIELDS: one error, "missing", at the field.
def test_c01_every_required_field_of_every_model_is_required():
    _signals()
    assert sorted(REQUIRED) == sorted(build.__name__ for build in GOOD_BUILDERS)
    for name, field, refusal in _missing_field_refusals():
        errors = _refusal(*refusal).errors()
        found = [(error["type"], error["loc"]) for error in errors]
        assert found == [("missing", (field,))], f"{name} without {field}: {found}"


# C02 — I2: no unknown field, by a dict and by JSON text.
def test_c02_no_model_takes_an_unknown_field():
    _signals()
    for name, extra, refusal in _unknown_field_refusals():
        errors = _refusal(*refusal).errors()
        found = [(error["type"], error["loc"]) for error in errors]
        assert found == [("extra_forbidden", (extra,))], f"{name} with {extra}: {found}"


# C03 — I4: THE FENCE'S TYPE, in Python; first, what a plain int field would have let in.
def test_c03_the_fencing_value_refuses_every_other_kind_in_python():
    _signals()

    class Lenient(BaseModel):
        fencing_value: int

    assert Lenient(fencing_value=True).fencing_value == 1
    assert Lenient(fencing_value="3").fencing_value == 3
    _evidence()
    for refusal in _fence_refusals():
        _refusal(*refusal)


# C04 — I4: the fence on the wire.
def test_c04_the_fencing_value_refuses_every_other_kind_on_the_wire():
    signals = _signals()
    good = _wire(_evidence(), "fencing_value", "3")
    assert signals.Evidence.model_validate_json(good).fencing_value == 3
    for refusal in _fence_wire_refusals():
        _refusal(*refusal)


# C05 — I4, I7: decision_version is a number of the fence's kind, at both doors.
def test_c05_the_decision_version_is_a_positive_integer_at_both_doors():
    signals = _signals()
    assert _decide(decision_version=1).decision_version == 1
    good = _wire(_decide(), "decision_version", "1")
    assert signals.Decide.model_validate_json(good).decision_version == 1
    for refusal in _decision_version_refusals():
        _refusal(*refusal)


# C06 — I7: a decision id is refused as the codec refuses it; the codec first, as the oracle.
def test_c06_a_malformed_decision_id_is_refused_as_the_codec_refuses_it():
    _signals()
    from sdlc.contracts.ids import decode_decision_id

    _decide()
    for decision_id, refusal in zip(MALFORMED_DECISION_IDS, _decision_id_refusals(), strict=True):
        with pytest.raises(ValueError):
            decode_decision_id(decision_id)
            pytest.fail(f"the codec accepted {decision_id!r}")
        _refusal(*refusal)


# C07 — I6, I7: outcome is text; channel is a lowercase token, open.
def test_c07_a_blank_outcome_and_a_channel_that_is_no_token_are_refused():
    _signals()
    assert _decide(outcome="approve").outcome == "approve"
    for channel in KNOWN_CHANNELS:
        assert _decide(channel=channel).channel == channel
    for refusal in _outcome_and_channel_refusals():
        _refusal(*refusal)


# C08 — I7: guidance is None or text, never blank.
def test_c08_guidance_is_none_or_text_and_never_blank():
    _signals()
    assert _decide(guidance=None).guidance is None
    assert _decide(guidance=OMIT).guidance is None
    for refusal in _guidance_refusals():
        _refusal(*refusal)


# C09 — I5: the identifiers: no empty, no whitespace anywhere, nothing but a str.
def test_c09_every_identifier_field_refuses_whitespace_and_non_strings():
    _signals()
    for build in (_pull_task, _push_task, _release_task, _claim, _release, _evidence):
        build()
    _revoke()
    _brain_version_reverted()
    for refusal in _identifier_refusals():
        _refusal(*refusal)


# C10 — I6: the text fields refuse a blank text and what is not text.
def test_c10_the_text_fields_refuse_blank_and_non_text():
    _signals()
    _steer()
    _evidence()
    for refusal in _text_refusals():
        _refusal(*refusal)


# C11 — I9: the commit is exact: a full lowercase object name and nothing else; no branch.
def test_c11_only_an_exact_full_commit_is_evidence():
    _signals()
    _evidence()
    for refusal in _commit_refusals():
        _refusal(*refusal)


# C12 — I3: agent_session is present exactly when the kind is agent_session.
def test_c12_agent_session_goes_with_the_agent_session_kind_and_no_other():
    _principals()
    assert _principal(kind="service").kind == "service"
    for refusal in _agent_session_presence_refusals():
        _refusal(*refusal)


# C13 — I3: the closed lists, the principal's id and the kind's shape.
def test_c13_the_closed_lists_and_the_principals_tokens_refuse_the_rest():
    _principals()
    _principal()
    _agent_session_ref()
    _on_behalf_of()
    for refusal in _closed_list_refusals():
        _refusal(*refusal)


# C14 — I12: AnswerResult is won or late, with a whole principal as its winner.
def test_c14_answer_result_refuses_another_result_and_a_winner_that_is_no_principal():
    _answers()
    _answer_result()
    for refusal in _answer_refusals():
        _refusal(*refusal)


# C15 — I2: every refusal of C01-C14 is exactly ValidationError, with errors that say something.
def test_c15_every_refusal_is_exactly_a_validation_error_with_a_message():
    _signals()
    refusals = [refusal for _, _, refusal in _missing_field_refusals()]
    refusals += [refusal for _, _, refusal in _unknown_field_refusals()]
    for rows in (
        _fence_refusals,
        _fence_wire_refusals,
        _decision_version_refusals,
        _decision_id_refusals,
        _outcome_and_channel_refusals,
        _guidance_refusals,
        _identifier_refusals,
        _text_refusals,
        _commit_refusals,
        _agent_session_presence_refusals,
        _closed_list_refusals,
        _answer_refusals,
    ):
        refusals += rows()
    for refusal in refusals:
        exc = _refusal(*refusal)
        assert type(exc) is ValidationError, type(exc).__name__
        assert exc.error_count() >= 1, exc
        for error in exc.errors():
            assert isinstance(error["msg"], str) and error["msg"] != "", error


# C16 — I2: a nested model is closed too; the error's loc names the path.
def test_c16_an_unknown_key_inside_a_nested_model_is_refused_at_its_path():
    _signals()
    claim = _claim()
    answer = _answer_result()
    for model, path in (
        (claim, ("principal",)),
        (claim, ("principal", "agent_session")),
        (claim, ("principal", "agent_session", "on_behalf_of")),
        (answer, ("winner",)),
    ):
        data = model.model_dump()
        inner = data
        for step in path:
            inner = inner[step]
        inner["surprise"] = 1
        errors = _refusal(type(model).model_validate, (data,), {}).errors()
        locs = [error["loc"] for error in errors if error["type"] == "extra_forbidden"]
        assert locs, f"{path}: {errors}"
        assert (locs[0][0], locs[0][-1]) == (path[0], "surprise"), f"{path}: {locs}"


# --- T033: C17–C21, appended by qa-chaos (addendum 1, after Amendment 2) ---


# C15 does not walk these rows: each asserts the exact type itself, through _refused_exactly.
FENCE_WIRE_LITERALS = ['"3"', "true", "3.0", "3e0", "1e3", "-1"]
# C09's ten values that are no identifier.
NOT_AN_IDENTIFIER = ["", "  ", " a", "a ", "a b", "a\nb", 1, None, b"a", ["a"]]
NOT_TEXT = [1, b"a", ["x"]]


def _refused_exactly(refusals: list) -> None:
    """Each refusal raises, and by exactly ValidationError, never a subclass of it."""
    for refusal in refusals:
        exc = _refusal(*refusal)
        assert type(exc) is ValidationError, f"{refusal!r}: {type(exc).__name__}"


# C17 — I4: THE FENCE'S TYPE on Release, PushTask and ReleaseTask, at both doors.
def test_c17_the_other_three_fences_refuse_every_other_kind_at_both_doors():
    _signals()
    for build in (_release, _push_task, _release_task):
        in_python = build(fencing_value=3)
        door = type(in_python).model_validate_json
        on_the_wire = door(_wire(in_python, "fencing_value", "3"))
        for model in (in_python, on_the_wire):
            assert model.fencing_value == 3, build.__name__
            assert type(model.fencing_value) is int, build.__name__
        _refused_exactly(_overrides(build, "fencing_value", NOT_A_FENCE))
        _refused_exactly(_wire_refusals(build, "fencing_value", FENCE_WIRE_LITERALS))


# C18 — I4, I7: decision_version on the wire.
def test_c18_the_decision_version_on_the_wire_is_a_positive_integer_and_nothing_else():
    signals = _signals()
    for literal in ("1", "1000000000000"):
        model = signals.Decide.model_validate_json(_wire(_decide(), "decision_version", literal))
        assert type(model.decision_version) is int, literal
        assert model.decision_version == int(literal), literal
    literals = ["true", "false", "3.0", "3e0", "1e3", "0", "-1"]
    _refused_exactly(_wire_refusals(_decide, "decision_version", literals))


# C19 — I5: OnBehalfOf.id, alone, inside an AgentSessionRef and inside a whole Principal.
def test_c19_the_owners_id_is_an_identifier_alone_and_nested():
    _principals()

    def owner(value):
        return {"type": "person", "id": value}

    assert _on_behalf_of(type="person", id="prj_1").id == "prj_1"
    ref = _agent_session_ref(role="builder", on_behalf_of=owner("prj_1"))
    assert ref.on_behalf_of.id == "prj_1"
    agent = _agent(agent_session={"role": "builder", "on_behalf_of": owner("prj_1")})
    assert agent.agent_session.on_behalf_of.id == "prj_1"
    for value in NOT_AN_IDENTIFIER:
        _refused_exactly(
            [
                (_on_behalf_of, (), {"type": "person", "id": value}),
                (_agent_session_ref, (), {"role": "builder", "on_behalf_of": owner(value)}),
                (_agent, (), {"agent_session": {"role": "builder", "on_behalf_of": owner(value)}}),
            ]
        )


# C20 — I6: the text rule, whole: blank is refused, and bytes are not text.
def test_c20_every_text_field_refuses_blank_text_and_what_is_not_text():
    _signals()
    assert _principal(display_name="Ana").display_name == "Ana"
    assert _principal(display_name=None).display_name is None
    assert _decide(guidance=None).guidance is None
    _steer()
    _evidence()
    names = ["", "   ", "\n", "\t", *NOT_TEXT]
    _refused_exactly(_overrides(_principal, "display_name", names))
    for build, field in (
        (_steer, "text"),
        (_evidence, "summary"),
        (_decide, "outcome"),
        (_decide, "guidance"),
    ):
        _refused_exactly(_overrides(build, field, ["   ", "\n", *NOT_TEXT]))
    _refused_exactly(_overrides(_decide, "outcome", [None]))


# C21 — I5, I3, I7: ONE TRAILING LINE BREAK is refused wherever a pattern or a list rules.
def test_c21_one_trailing_line_break_is_refused_everywhere():
    signals = _signals()
    from sdlc.contracts.ids import decode_decision_id

    identifier_fields = [
        (build, "task_id")
        for build in (_pull_task, _push_task, _release_task, _claim, _release, _evidence)
    ]
    identifier_fields += [(_revoke, "session_id"), (_brain_version_reverted, "version_id")]
    identifier_fields += [(_principal, "id"), (_on_behalf_of, "id")]
    for build, field in identifier_fields:
        build()
        _refused_exactly(_overrides(build, field, ["a\n"]))
    _decide()
    _agent_session_ref()
    _refused_exactly(_overrides(_principal, "kind", ["person\n", "kroker\n"]))
    _refused_exactly(_overrides(_decide, "channel", ["browser\n"]))
    _refused_exactly(_overrides(_agent_session_ref, "role", ["builder\n"]))
    _refused_exactly(_overrides(_on_behalf_of, "type", ["person\n"]))
    door = signals.Claim.model_validate_json
    assert door(_wire(_claim(), "task_id", json.dumps("a"))).task_id == "a"
    _refused_exactly([(door, (_wire(_claim(), "task_id", json.dumps("a\n")),), {})])
    decision_id = "dec_d2YtMQ.gate_1\n"
    with pytest.raises(ValueError):
        decode_decision_id(decision_id)
        pytest.fail(f"the codec accepted {decision_id!r}")
    _refused_exactly(_overrides(_decide, "decision_id", [decision_id]))
