"""The published text: FR-CHT-012, FR-DEC-045, FR-DEC-021, FR-CHT-004, FR-PLT-003, what a
workflow may post on behalf of a run.

This file pins `sdlc.contracts.published` against the T036 contract
(`.workspace/tmp/2026-11-27-p7-T036-contract.md`), Part D's happy rows H20-H29: the three bodies
`PublishedMessage`, `ProposedCard` and `PublishedProposal`, every text bounded at 4,000 code points
(P2), every other field a reference, a token, an enum or a principal (P3-P7). H20-H29 are written
by qa-happy (T036); the refusals (C30-C44) are written by qa-chaos in
`tests/contracts/test_published_chaos.py`, which takes its good instances from this file through
`good_message()`, `good_card()` and `good_proposal()`. The module is imported inside `_published()`,
never at the top of the file, so that red is one failure per test, each with its type. The good
values come from the three functions below; a variant is a copy of one, changed in the field under
test.
"""

import json

import pytest
from pydantic import ValidationError

_TEXT_BOUND = 4000


def _published():
    """The published bodies, imported inside each test: red is one failure per test, each named."""
    import sdlc.contracts.published as published

    return published


# The good values: one function per body. Each returns a fresh dict, so a variant changes no other.
def good_message() -> dict:
    """A good PublishedMessage: a kroker message by a person, one short text, one artifact id."""
    return {
        "kind": "kroker",
        "principal": {"id": "usr_1", "kind": "person", "display_name": "Ana"},
        "text": "Ready for review.",
        "artifact_ids": ["art_a"],
    }


def good_card() -> dict:
    """A good ProposedCard: a typed action with no arguments, one row, a 64-hex payload hash."""
    return {
        "action": {"kind": "queue_work", "arguments": {}},
        "rows": ["Three tasks."],
        "payload_hash": "a1" * 32,
    }


def good_proposal() -> dict:
    """A good PublishedProposal: three short texts and one definition-change id."""
    return {
        "now": "Keep the gate.",
        "proposed": "Add a second reviewer.",
        "why": "Two reviews caught one defect.",
        "definition_change": "def_abc",
    }


# --- T036: H20–H28, written by qa-happy ---


# H20 — P5: a kroker message of a person, its text of exactly 4,000 characters and two artifact
# ids: accepted, and its JSON-mode dump reads back equal.
def test_h20_a_kroker_message_at_4000_characters_with_two_artifacts_round_trips():
    published = _published()
    message = {**good_message(), "text": "x" * _TEXT_BOUND, "artifact_ids": ("art_a", "art_b")}
    built = published.PublishedMessage.model_validate(message)
    assert built.kind == "kroker"
    assert built.text == "x" * _TEXT_BOUND
    assert built.artifact_ids == ("art_a", "art_b")
    wired = published.PublishedMessage.model_validate_json(json.dumps(message))
    assert wired == built
    assert published.PublishedMessage.model_validate_json(built.model_dump_json()) == built
    again = published.PublishedMessage.model_validate(built.model_dump(mode="json"))
    assert again == built


# H21 — P5: an agent message whose principal is an agent session with its session part: accepted,
# and round-trips.
def test_h21_an_agent_message_with_an_agent_session_principal_is_accepted():
    published = _published()
    principal = {
        "id": "ses_1",
        "kind": "agent_session",
        "agent_session": {"role": "builder", "on_behalf_of": {"type": "person", "id": "usr_1"}},
    }
    message = {**good_message(), "kind": "agent", "principal": principal}
    built = published.PublishedMessage.model_validate(message)
    assert built.kind == "agent"
    wired = published.PublishedMessage.model_validate_json(json.dumps(message))
    assert wired == built
    assert published.PublishedMessage.model_validate_json(built.model_dump_json()) == built
    again = published.PublishedMessage.model_validate(built.model_dump(mode="json"))
    assert again == built


# H22 — P5: a message with no artifact_ids is accepted, and its artifact_ids is the empty tuple.
def test_h22_a_message_with_no_artifact_ids_has_the_empty_tuple():
    published = _published()
    message = {key: value for key, value in good_message().items() if key != "artifact_ids"}
    assert published.PublishedMessage.model_validate(message).artifact_ids == ()
    wired = published.PublishedMessage.model_validate_json(json.dumps(message))
    assert wired.artifact_ids == ()


# H23 — P6: a card with a typed action of no arguments, three rows of 4,000, 1 and 4,000
# characters, and a 64-hex payload hash: accepted, and round-trips.
def test_h23_a_card_with_three_rows_of_4000_1_and_4000_characters_round_trips():
    published = _published()
    card = {
        **good_card(),
        "rows": ["a" * _TEXT_BOUND, "b", "c" * _TEXT_BOUND],
        "payload_hash": "0123456789abcdef" * 4,
    }
    built = published.ProposedCard.model_validate(card)
    assert built.rows == ("a" * _TEXT_BOUND, "b", "c" * _TEXT_BOUND)
    wired = published.ProposedCard.model_validate_json(json.dumps(card))
    assert wired == built
    assert published.ProposedCard.model_validate_json(built.model_dump_json()) == built
    again = published.ProposedCard.model_validate(built.model_dump(mode="json"))
    assert again == built


# H24 — P6: a card with no rows is accepted; and a card whose action holds two token-bounded
# argument pairs is accepted.
def test_h24_a_card_with_no_rows_and_a_card_with_two_arguments_are_accepted():
    published = _published()
    without_rows = {**good_card(), "rows": ()}
    assert published.ProposedCard.model_validate(without_rows).rows == ()
    wired_rows = published.ProposedCard.model_validate_json(json.dumps(without_rows))
    assert wired_rows.rows == ()
    action = {"kind": "queue_work", "arguments": {"owner": "ana", "scope_x": "one"}}
    with_arguments = {**good_card(), "action": action}
    built = published.ProposedCard.model_validate(with_arguments)
    assert dict(built.action.arguments) == {"owner": "ana", "scope_x": "one"}
    wired = published.ProposedCard.model_validate_json(json.dumps(with_arguments))
    assert wired == built
    assert dict(wired.action.arguments) == {"owner": "ana", "scope_x": "one"}


# H25 — P7: a proposal whose now, proposed and why are each 4,000 characters and whose
# definition_change is one id: accepted, and round-trips.
def test_h25_a_proposal_at_4000_characters_in_each_text_round_trips():
    published = _published()
    proposal = {
        "now": "x" * _TEXT_BOUND,
        "proposed": "y" * _TEXT_BOUND,
        "why": "z" * _TEXT_BOUND,
        "definition_change": "def_abc",
    }
    built = published.PublishedProposal.model_validate(proposal)
    assert built.definition_change == "def_abc"
    wired = published.PublishedProposal.model_validate_json(json.dumps(proposal))
    assert wired == built
    assert published.PublishedProposal.model_validate_json(built.model_dump_json()) == built
    again = published.PublishedProposal.model_validate(built.model_dump(mode="json"))
    assert again == built


# H26 — P2, M11: a text of 4,000 ASTRAL characters (8,000 UTF-16 units) is accepted, and so is a
# text of 4,000 characters ending in a line break: the count is of code points, and a break is a
# character. Each is tried in a message's text, a card's row and a proposal's why.
def test_h26_4000_astral_characters_and_a_4000_text_ending_in_a_line_break_are_accepted():
    published = _published()
    for text in ("\U0001f600" * _TEXT_BOUND, "a" * (_TEXT_BOUND - 1) + "\n"):
        assert len(text) == _TEXT_BOUND
        message = {**good_message(), "text": text}
        assert published.PublishedMessage.model_validate(message).text == text
        card = {**good_card(), "rows": [text]}
        assert published.ProposedCard.model_validate(card).rows == (text,)
        proposal = {**good_proposal(), "why": text}
        assert published.PublishedProposal.model_validate(proposal).why == text
        wired_message = published.PublishedMessage.model_validate_json(json.dumps(message))
        assert wired_message.text == text
        wired_card = published.ProposedCard.model_validate_json(json.dumps(card))
        assert wired_card.rows == (text,)
        wired_proposal = published.PublishedProposal.model_validate_json(json.dumps(proposal))
        assert wired_proposal.why == text


# H27 — I13 for the bodies (P9, Amendment 2): two instances of one dict are equal; the message and
# the proposal also sit in a set. The card's `arguments` is a mapping and does not hash, so on the
# card H27 asserts equality and frozenness only. The three bodies and `CardAction` are in
# `__all__`, and the action's model is named `CardAction` (P6).
def test_h27_two_instances_of_one_dict_are_equal_and_the_names_are_reachable():
    published = _published()
    names = ("PublishedMessage", "ProposedCard", "PublishedProposal", "CardAction")
    assert set(names) <= set(published.__all__)
    action = published.ProposedCard.model_fields["action"].annotation
    assert action.__name__ == "CardAction"
    bodies = (
        ("PublishedMessage", good_message()),
        ("PublishedProposal", good_proposal()),
    )
    for name, data in bodies:
        cls = getattr(published, name)
        first = cls.model_validate(data)
        second = cls.model_validate(data)
        assert first == second, name
        assert {first, second} == {first}, name
    card = published.ProposedCard.model_validate(good_card())
    assert card == published.ProposedCard.model_validate(good_card())
    with pytest.raises(ValidationError):
        card.payload_hash = "b2" * 32


# H28 — P1, P2, P4, Amendment 3: each body's JSON Schema is closed, and so is every model it names.
# Every text field a body holds directly (the message's text, the card's rows, the proposal's three
# texts) carries maxLength 4000. `CardAction`'s arguments node, read through $defs, has one
# patternProperties key, the token rule (P6), whose value carries maxLength 4000, and is closed
# (Amendment 4: no key that is not a token passes).
def test_h28_each_json_schema_is_closed_and_every_text_field_is_bounded_at_4000():
    published = _published()
    for name in ("PublishedMessage", "ProposedCard", "PublishedProposal"):
        schema = getattr(published, name).model_json_schema()
        assert schema["additionalProperties"] is False, name
        for model in schema.get("$defs", {}).values():
            if "properties" in model:
                assert model["additionalProperties"] is False, (name, model.get("title"))
    message = published.PublishedMessage.model_json_schema()["properties"]
    assert message["text"]["maxLength"] == _TEXT_BOUND
    card = published.ProposedCard.model_json_schema()
    assert card["properties"]["rows"]["items"]["maxLength"] == _TEXT_BOUND
    arguments = card["$defs"]["CardAction"]["properties"]["arguments"]
    token_rule = "^[a-z][a-z0-9_]*$"
    assert list(arguments["patternProperties"]) == [token_rule]
    assert arguments["patternProperties"][token_rule]["maxLength"] == _TEXT_BOUND
    assert arguments["additionalProperties"] is False
    proposal = published.PublishedProposal.model_json_schema()["properties"]
    for field in ("now", "proposed", "why"):
        assert proposal[field]["maxLength"] == _TEXT_BOUND, field


# H29 — P6, Amendment 5: a card whose action is {kind: "queue_work"} alone, with NO arguments key,
# is accepted, and its arguments are empty (arguments is a mapping, empty by default).
def test_h29_a_card_whose_action_has_no_arguments_key_has_empty_arguments():
    published = _published()
    action = {key: value for key, value in good_card()["action"].items() if key != "arguments"}
    card = published.ProposedCard.model_validate({**good_card(), "action": action})
    assert card.action.arguments == {}
    given = {**good_card(), "action": action}
    wired = published.ProposedCard.model_validate_json(json.dumps(given))
    assert wired == card
    assert wired.action.arguments == {}
