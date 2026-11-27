"""The event hints: FR-RT-001, the ids and a sequence number a client refetches by.

This file pins `sdlc.contracts.hints` against the T036 contract
(`.workspace/tmp/2026-11-27-p7-T036-contract.md`), Part D's happy rows H01-H12: the eight
members of `EventHint` (I1), each as `core.yaml` writes it, ids and a sequence number only (I11).
H01-H12 are written by qa-happy (T036); the refusals (C01-C18) are written by qa-chaos in
`tests/contracts/test_hints_chaos.py`, which takes its good instances from this file through
`HINT_EVENTS` and `good_hint()`. The module is imported inside `_hints()`, never at the top of the
file, so that red is one failure per test, each with its type. Every good instance comes from one
table, `_GOOD`, through `good_hint()`.
"""

import json

HINT_EVENTS = (
    "run.started",
    "run.outcome_changed",
    "decision.opened",
    "decision.closed",
    "card.proposed",
    "message.posted",
    "swarm.counters_changed",
    "session.state_changed",
)

# The fields each member requires (I5, as the schema writes them).
REQUIRED = {
    "run.started": ("type", "sequence", "project_id", "run_id"),
    "run.outcome_changed": ("type", "sequence", "project_id", "run_id"),
    "decision.opened": ("type", "sequence", "project_id", "run_id", "decision_id"),
    "decision.closed": ("type", "sequence", "project_id", "run_id", "decision_id"),
    "card.proposed": ("type", "sequence", "project_id", "run_id", "thread_id", "card_id"),
    "message.posted": ("type", "sequence", "project_id", "thread_id", "message_id"),
    "swarm.counters_changed": ("type", "sequence", "project_id", "run_id"),
    "session.state_changed": ("type", "sequence", "project_id", "session_id"),
}

# The nine fields every member may hold (I11), and the six that carry a prefixed id (I2).
I11_FIELDS = (
    "type",
    "sequence",
    "run_id",
    "project_id",
    "decision_id",
    "thread_id",
    "card_id",
    "message_id",
    "session_id",
)
ID_FIELDS = ("project_id", "decision_id", "thread_id", "card_id", "message_id", "session_id")

# The eight members' names as the schema's `EventHint` union names them (I1, I14).
MEMBER_NAMES = (
    "EventHintRunStarted",
    "EventHintRunOutcomeChanged",
    "EventHintDecisionOpened",
    "EventHintDecisionClosed",
    "EventHintCardProposed",
    "EventHintMessagePosted",
    "EventHintSwarmCountersChanged",
    "EventHintSessionStateChanged",
)


def _hints():
    """The hints, imported inside each test: red is one failure per test, each with its type."""
    import sdlc.contracts.hints as hints

    return hints


# The good values: one dict per member, in the schema's order, each holding every field it may
# hold, so that a dump of it equals it (H03).
_GOOD = {
    "run.started": {
        "type": "run.started",
        "sequence": 1,
        "project_id": "prj_1",
        "run_id": "w_1",
    },
    "run.outcome_changed": {
        "type": "run.outcome_changed",
        "sequence": 1,
        "project_id": "prj_1",
        "run_id": "w_1",
    },
    "decision.opened": {
        "type": "decision.opened",
        "sequence": 1,
        "project_id": "prj_1",
        "run_id": "w_1",
        "decision_id": "dec_1",
    },
    "decision.closed": {
        "type": "decision.closed",
        "sequence": 1,
        "project_id": "prj_1",
        "run_id": "w_1",
        "decision_id": "dec_1",
    },
    "card.proposed": {
        "type": "card.proposed",
        "sequence": 1,
        "project_id": "prj_1",
        "run_id": "w_1",
        "thread_id": "cht_1",
        "card_id": "crd_1",
    },
    "message.posted": {
        "type": "message.posted",
        "sequence": 1,
        "project_id": "prj_1",
        "run_id": "w_1",
        "thread_id": "cht_1",
        "message_id": "msg_1",
    },
    "swarm.counters_changed": {
        "type": "swarm.counters_changed",
        "sequence": 1,
        "project_id": "prj_1",
        "run_id": "w_1",
    },
    "session.state_changed": {
        "type": "session.state_changed",
        "sequence": 1,
        "project_id": "prj_1",
        "run_id": "w_1",
        "session_id": "ses_1",
    },
}


def good_hint(event: str) -> dict:
    """A good dict for the member named `event`: a copy, so that a variant changes no table."""
    return dict(_GOOD[event])


# --- T036: H01–H12, written by qa-happy ---


# H01 — I1, I9: each of the eight is the member its type names, by the class's name.
def test_h01_each_of_the_eight_is_the_member_its_type_names():
    hints = _hints()
    for event in HINT_EVENTS:
        built = hints.EventHint.model_validate(good_hint(event)).root
        parts = [word for part in event.split(".") for word in part.split("_")]
        name = "EventHint" + "".join(word.capitalize() for word in parts)
        assert name in MEMBER_NAMES, event
        assert type(built) is getattr(hints, name), event


# H02 — I9: each of the eight as JSON text gives the same member as its Python dict.
def test_h02_each_of_the_eight_as_json_text_gives_the_same_member():
    hints = _hints()
    for event in HINT_EVENTS:
        from_python = hints.EventHint.model_validate(good_hint(event))
        from_json = hints.EventHint.model_validate_json(json.dumps(good_hint(event)))
        assert from_json == from_python, event


# H03 — I9: each of the eight dumps back to its dict in JSON mode, and reads back equal.
def test_h03_each_of_the_eight_dumps_to_its_dict_and_reads_back_equal():
    hints = _hints()
    for event in HINT_EVENTS:
        instance = hints.EventHint.model_validate(good_hint(event))
        dump = instance.model_dump(mode="json")
        assert dump == good_hint(event), event
        assert hints.EventHint.model_validate(dump) == instance, event


# H04 — I6: message.posted and session.state_changed are accepted with run_id absent.
def test_h04_message_posted_and_session_state_changed_are_accepted_without_run_id():
    hints = _hints()
    for event in ("message.posted", "session.state_changed"):
        bare = {key: value for key, value in good_hint(event).items() if key != "run_id"}
        assert hints.EventHint.model_validate(bare).root.type == event, event
        assert hints.EventHint.model_validate_json(json.dumps(bare)).root.type == event, event


# H05 — I6, Amendment 5: message.posted with run_id null and with run_id given;
# session.state_changed with run_id given and with run_id null. Each is accepted, and the null
# reads back as None.
def test_h05_an_optional_run_id_may_be_null_or_a_string_where_it_is_optional():
    hints = _hints()
    cases = (
        ("message.posted", None),
        ("message.posted", "w_1"),
        ("session.state_changed", "w_1"),
        ("session.state_changed", None),
    )
    for event, run_id in cases:
        hint = {**good_hint(event), "run_id": run_id}
        assert hints.EventHint.model_validate(hint).root.type == event, (event, run_id)
        wire = hints.EventHint.model_validate_json(json.dumps(hint))
        assert wire == hints.EventHint.model_validate(hint), (event, run_id)
    null_session = {**good_hint("session.state_changed"), "run_id": None}
    assert hints.EventHint.model_validate(null_session).root.run_id is None
    wired_null = hints.EventHint.model_validate_json(json.dumps(null_session))
    assert wired_null.root.run_id is None


# H06 — I2: the bare prefix and a value with a space after it are accepted; so is any value
# after `dec_` (the prefix rule is no stricter than written).
def test_h06_the_prefix_rule_accepts_the_bare_prefix_and_what_follows_it():
    hints = _hints()
    for project_id in ("prj_", "prj_a b"):
        hint = {**good_hint("run.started"), "project_id": project_id}
        assert hints.EventHint.model_validate(hint).root.project_id == project_id, project_id
        wire = hints.EventHint.model_validate_json(json.dumps(hint))
        assert wire == hints.EventHint.model_validate(hint), project_id
    for decision_id in ("dec_x", "dec_.", "dec_a.b.c"):
        hint = {**good_hint("decision.opened"), "decision_id": decision_id}
        assert hints.EventHint.model_validate(hint).root.decision_id == decision_id, decision_id
        wire = hints.EventHint.model_validate_json(json.dumps(hint))
        assert wire == hints.EventHint.model_validate(hint), decision_id


# H07 — I3: run_id carries no pattern; the empty string and a space are accepted.
def test_h07_run_id_of_the_empty_string_and_of_a_space_is_accepted():
    hints = _hints()
    for run_id in ("", " "):
        hint = {**good_hint("run.started"), "run_id": run_id}
        assert hints.EventHint.model_validate(hint).root.run_id == run_id, repr(run_id)
        wire = hints.EventHint.model_validate_json(json.dumps(hint))
        assert wire == hints.EventHint.model_validate(hint), repr(run_id)


# H08 — I13: two instances of one dict are equal; both sit in a set; a set of the eight holds
# eight.
def test_h08_two_instances_of_one_dict_are_equal_and_each_sits_in_a_set():
    hints = _hints()
    for event in HINT_EVENTS:
        first = hints.EventHint.model_validate(good_hint(event))
        second = hints.EventHint.model_validate(good_hint(event))
        assert first == second, event
        assert {first, second} == {first}, event
    instances = {hints.EventHint.model_validate(good_hint(event)) for event in HINT_EVENTS}
    assert len(instances) == 8


# H09 — I10: the JSON Schema is the document's shape: oneOf of eight; a discriminator on `type`
# with the eight names as its mapping; each member closed, its `type` a const, its required set
# as I5 writes it.
def test_h09_the_json_schema_is_the_documents_oneof_with_its_discriminator():
    hints = _hints()
    schema = hints.EventHint.model_json_schema()
    assert len(schema["oneOf"]) == 8
    assert schema["discriminator"]["propertyName"] == "type"
    mapping = schema["discriminator"]["mapping"]
    assert sorted(mapping) == sorted(HINT_EVENTS)
    for event in HINT_EVENTS:
        member = schema["$defs"][mapping[event].rsplit("/", 1)[-1]]
        assert member["additionalProperties"] is False, event
        assert member["properties"]["type"]["const"] == event, event
        assert set(member["required"]) == set(REQUIRED[event]), event


# H10 — I11: every field of every member is one of the nine; none carries a length bound or a
# text pattern. The id fields carry their prefix pattern (I2), and nothing else does.
def test_h10_every_field_is_one_of_the_nine_and_no_text_rule_is_carried():
    hints = _hints()
    defs = hints.EventHint.model_json_schema()["$defs"]
    for name, member in defs.items():
        for field, rule in member["properties"].items():
            assert field in I11_FIELDS, (name, field)
            assert "maxLength" not in rule, (name, field)
            if "pattern" in rule:
                assert field in ID_FIELDS, (name, field)


# H11 — I14: `__all__` holds EventHint and the eight members; each is reachable from the module.
def test_h11_the_nine_names_are_in_all_and_reachable_from_the_module():
    hints = _hints()
    names = ("EventHint", *MEMBER_NAMES)
    assert set(names) <= set(hints.__all__)
    for name in names:
        assert isinstance(getattr(hints, name), type), name


# H12 — I4: sequence 1 and 2 are accepted for each of the eight, from a dict and from JSON text.
def test_h12_sequence_one_and_two_are_accepted_on_each_of_the_eight():
    hints = _hints()
    for event in HINT_EVENTS:
        for sequence in (1, 2):
            hint = {**good_hint(event), "sequence": sequence}
            assert hints.EventHint.model_validate(hint).root.sequence == sequence, event
            text = json.dumps(hint)
            assert hints.EventHint.model_validate_json(text).root.sequence == sequence, event
