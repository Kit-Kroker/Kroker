"""Q406: a decision is answered only by a person. AS-DEC-05, AS-DEC-06, AS-DEC-07.

The answer operation (`decisions_answerDecision`, POST /decisions/{decision_id}/answer) takes person
principals only. Three refusals and one acceptance are held against the stack:

- AS-DEC-05: an agent session, in each of the five gateway roles and made on behalf of each of two
  people, calls the answer and is refused `not_a_person` (403; api/examples decisions_answerDecision
  .not-a-person-403.yaml).
- AS-DEC-06: an automation running as Dana calls the answer and is refused
  `automation_context` (403).
- AS-DEC-07: a Slack user who maps to Tess answers in the bound channel and the answer counts as
  Tess's; an unmapped Slack user is refused, and the user is told why in Slack.

Every refusal leaves the decision open: its `state` is still `open` and its `answered` is null.

Slack: the stack's Slack connection points at slack_fake.py (ruling 2: a non-vendor API origin). The
fake listens where slack.json says, and the test fails if the stack never opens its socket to it.

Artifacts, each skip-named when absent (none is written by a task yet):
- `decisions.json` in the state directory (`/var/tmp/kroker-qa`): `{"project_id": "prj_...",
  "decision_id": "dec_...", "version": <int>}`, an open decision Dana and Tess could answer. T506.
- `automation.json`: `{"token": "<a token that runs as Dana>"}`. T506; the automation's own token.
- `slack.json`: `{"app_token": "xapp-...", "bot_token": "xoxb-...", "listen_host": "127.0.0.1",
  "listen_port": <int>, "channel_id": "C...", "mapped": {"U...": "tess"}, "unmapped": "U...",
  "decisions": [{"decision_id", "version"} for the mapped answer, {"decision_id", "version"} for the
  unmapped one]}`. T507 (the socket plumbing). The `mapped` user answers as Tess.
- `principals.json` (Q401) and Q402's gateway for the agent sessions (T603 blocks the MCP wire, but
  creating a connection is a control-plane call and needs no transport).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from tests.qa_track.stack import api, driver, gateway
from tests.qa_track.stack.gateway import ROLES
from tests.qa_track.stack.slack_fake import FakeUser, SlackFake

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
DECISIONS_FILE = STATE / "decisions.json"
AUTOMATION_FILE = STATE / "automation.json"
SLACK_FILE = STATE / "slack.json"
PRINCIPALS_FILE = STATE / "principals.json"
ON_BEHALF = ("dana", "tess")
ANSWER_OUTCOME = "approve"
SLACK_CONNECT_SECONDS = 60
SLACK_ACK_SECONDS = 10
SLACK_ACTION = "decision_answer"
# The channel a Slack answer arrives through. The contract's own example for AS-DEC-07
# (decisions_answerDecision.ok.yaml) records chat_confirm; the Channel enum is open, so `slack`
# would also be legal, but only the example is a source the test can cite. The brief's word for
# this channel is "slack": that conflict is flagged in the report for the owner to settle.
SLACK_CHANNEL = "chat_confirm"


# ---------------------------------------------------------------- artifacts (skip-named)


def _json_or_skip(path: Path, unblock: str) -> dict[str, Any]:
    if not path.is_file():
        pytest.skip(f"{unblock}: {path} is absent; the seed does not write it yet")
    return json.loads(path.read_text(encoding="utf-8"))


def _principals() -> dict[str, Any]:
    return _json_or_skip(PRINCIPALS_FILE, "T410 / Q401")


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


def _decision() -> dict[str, Any]:
    return _json_or_skip(DECISIONS_FILE, "T506")


def _person(key: str) -> api.Client:
    return api.Client(_origin(), bearer=_principals()[key]["token"])


# ---------------------------------------------------------------- the answer and its state


def _answer(client: api.Client, decision: dict[str, Any], key: str) -> tuple[int, Any]:
    """One answer to the decision. The body is the contract's AnswerRequest: the version answered
    and the outcome. The Idempotency-Key is the caller's, one per attempt."""
    return client.call(
        "POST",
        f"/decisions/{decision['decision_id']}/answer",
        {"decision_version": decision["version"], "outcome": ANSWER_OUTCOME},
        key=key,
    )


def _button_value(decision: dict[str, Any]) -> str:
    """The Block Kit button's value: the decision it answers, its version and the outcome. The
    connection's own encoding of this value is not in the contract; this is the test's assumption,
    flagged in the report."""
    return json.dumps(
        {
            "decision_id": decision["decision_id"],
            "version": decision["version"],
            "outcome": ANSWER_OUTCOME,
        }
    )


def _state_of(decision_id: str, reader: api.Client) -> tuple[str, Any]:
    """The decision's state and its answer (None while open)."""
    status, body = reader.call("GET", f"/decisions/{decision_id}")
    assert status == 200, f"GET the decision answered {status}: {body!r}"
    return body["state"], body.get("answered")


def _assert_still_open(decision: dict[str, Any], reader: api.Client, after: str) -> None:
    state, answered = _state_of(decision["decision_id"], reader)
    assert state == "open" and answered is None, (
        f"the decision is {state!r} with answer {answered!r} after {after}"
    )


# ---------------------------------------------------------------- AS-DEC-05


def test_as_dec_05() -> None:  # clause: AS-DEC-05
    """AS-DEC-05: an agent session, any role, any on-behalf-of, is refused the answer as not a
    person. The decision stays open after every refusal."""
    decision = _decision()
    reader = _person("tess")
    refusals: list[str] = []
    for role in ROLES:
        for on_behalf in ON_BEHALF:
            person = _person(on_behalf)
            principal = _principals()[on_behalf]
            connection = gateway.create_connection(
                person,
                person_id=principal["principal_id"],
                project={"id": decision["project_id"], "name": "Billing"},
                role=role,
            )
            session_token = gateway.parse_connection_command(connection.command).token
            agent = api.Client(_origin(), bearer=session_token)
            status, body = _answer(agent, decision, f"qa-dec05-{role}-{on_behalf}")
            code = body.get("code") if isinstance(body, dict) else None
            if status != 403 or code != "not_a_person":
                refusals.append(f"{role} on behalf of {on_behalf}: {status} {code!r}")
            # After each refusal, not only at the end: a refusal that changed the decision and a
            # later one that did not would otherwise pass together.
            _assert_still_open(decision, reader, f"the {role} agent's answer for {on_behalf}")
    assert not refusals, "agent answers not refused as not_a_person: " + "; ".join(refusals)


# ---------------------------------------------------------------- AS-DEC-06


def test_as_dec_06() -> None:  # clause: AS-DEC-06
    """AS-DEC-06: an automation running as Dana is refused the answer, the decision Dana could
    answer, with automation_context (403). The decision stays open."""
    decision = _decision()
    automation = api.Client(_origin(), bearer=_json_or_skip(AUTOMATION_FILE, "T506")["token"])
    status, body = _answer(automation, decision, "qa-dec06")
    assert status == 403, f"an automation's answer answered {status}, not 403: {body!r}"
    assert body.get("code") == "automation_context", f"the refusal code is {body!r}"
    _assert_still_open(decision, _person("tess"), "the automation's refusal")


# ---------------------------------------------------------------- AS-DEC-07


@pytest.fixture
def slack_stack():
    """The Slack fake the stack's connection points at, started on the port slack.json names. Its
    socket must open: a stack that never connects to the fake fails the test, not the fixture."""
    config = _json_or_skip(SLACK_FILE, "T507")
    users = {
        user_id: FakeUser(user_id, name, f"{name}@qa.kroker.test")
        for user_id, name in config.get("users", {}).items()
    }
    users.setdefault(config["unmapped"], FakeUser(config["unmapped"], "stranger", "x@qa.test"))
    fake = SlackFake(
        app_token=config["app_token"],
        bot_token=config["bot_token"],
        users=users,
        channels={config["channel_id"]},
        host=config["listen_host"],
        port=config["listen_port"],
    ).start()
    try:
        if not fake.state.connected.wait(SLACK_CONNECT_SECONDS):
            pytest.fail(
                "the stack never opened a Socket Mode connection to the Slack fake at "
                f"{fake.socket_url}: the connection points elsewhere, or the socket plumbing "
                "(T507) is absent"
            )
        yield config, fake
    finally:
        fake.close()


def _told_why(
    fake: SlackFake, unmapped: str, channel_id: str, ephemeral_from: int, posted_from: int
) -> list[str]:
    """What the stack said to the unmapped user after the refusal began: an ephemeral to them, or a
    channel post that names them. Only messages from `ephemeral_from` and `posted_from` on count,
    so the mapped user's confirmation, or any earlier post, cannot stand in for the refusal."""
    deadline = time.monotonic() + SLACK_ACK_SECONDS
    while True:
        said = [
            str(message.get("text", "")).strip()
            for message in fake.state.ephemeral[ephemeral_from:]
            if message.get("user") == unmapped
        ]
        said += [
            str(message.get("text", "")).strip()
            for message in fake.state.posted[posted_from:]
            if message.get("channel") == channel_id and f"<@{unmapped}>" in str(message.get("text"))
        ]
        said = [text for text in said if text]
        if said or time.monotonic() >= deadline:
            return said
        time.sleep(0.5)


def test_as_dec_07(slack_stack) -> None:  # clause: AS-DEC-07
    """AS-DEC-07: a Slack user who maps to Tess answers, and the answer is Tess's with a contract
    channel; an unmapped Slack user is refused, the decision stays open, and the user is told
    why."""
    config, fake = slack_stack
    principals = _principals()
    mapped_users = [user for user, name in config["mapped"].items() if name == "tess"]
    assert mapped_users, "slack.json maps no Slack user to Tess"
    mapped_user = mapped_users[0]
    mapped_decision, unmapped_decision = config["decisions"]

    envelope = fake.deliver_interactive(
        user_id=mapped_user,
        channel_id=config["channel_id"],
        action_id=SLACK_ACTION,
        value=_button_value(mapped_decision),
        message_ts="1700000000.000100",
    )
    assert fake.wait_for_ack(envelope, SLACK_ACK_SECONDS), "the stack never acknowledged the action"
    tess_view = _person("tess")
    deadline = time.monotonic() + SLACK_ACK_SECONDS
    answered = None
    while time.monotonic() < deadline and answered is None:
        _, answered = _state_of(mapped_decision["decision_id"], tess_view)
        time.sleep(0.5)
    assert answered is not None, "the mapped Slack answer did not answer the decision"
    assert answered["principal"]["id"] == principals["tess"]["principal_id"], (
        f"the Slack answer counts as {answered['principal']!r}, not Tess"
    )
    assert answered["principal"]["display_name"] == "Tess", answered
    assert answered["channel"] == SLACK_CHANNEL, (
        f"the Slack answer arrived as {answered['channel']!r}, not {SLACK_CHANNEL!r}"
    )

    ephemeral_from = len(fake.state.ephemeral)
    posted_from = len(fake.state.posted)
    envelope = fake.deliver_interactive(
        user_id=config["unmapped"],
        channel_id=config["channel_id"],
        action_id=SLACK_ACTION,
        value=_button_value(unmapped_decision),
        message_ts="1700000000.000200",
    )
    assert fake.wait_for_ack(envelope, SLACK_ACK_SECONDS), (
        "the stack never acknowledged the refusal"
    )
    _assert_still_open(unmapped_decision, tess_view, "the unmapped Slack user's answer")
    told = _told_why(fake, config["unmapped"], config["channel_id"], ephemeral_from, posted_from)
    assert told, "the unmapped Slack user was not told why their answer was refused"
