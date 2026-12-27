"""Q601, records half: AS-EXIT1-07 and AS-EXIT1-08 (exact names --strict resolves).

Exit part 1 is a work item started from chat that reaches merge, with every decision routed by role
and recorded with a real principal. The browser half is qa/e2e/specs/exit/exit1.pw.ts (EXIT1-01 to
06). This module checks the records, the audit entries and the API:

- test_as_exit1_07: while a decision of the run is open, an agent-session token and Vic's token each
  try to answer it. Each answer is refused, the decision stays open with no answer recorded, and the
  audit log holds no answer entry for it (a refusal is not an answer).
  Refusal codes: a person-only route refuses an agent with not_a_person (403), and Vic, a Viewer,
  with not_in_mapped_role (403). A gateway token is not a credential the answer route accepts, so
  the agent's refusal may come back as 401; both are accepted and the report names which came back.
- test_as_exit1_08: the same flow driven from the CLI with Pat's personal access token (start, list,
  answer). The decision it answers is closed, its answer is recorded with Pat as the principal and
  the token channel, and the audit log records the answer with Pat as principal.

Run-time bindings (skip-named when absent):
- `exit1.json` in the state directory, written by the exit drill (T522):
  {"project_id": "prj_...", "project_name": "Billing", "run_id": "run_...",
   "open_decision_id": "dec_...",  # a decision of the run that is open when 07 runs
   "cli": {"token_env": "...", "run_line": "run ",
           "start": {"argv": [...]}, "list": {"argv": [...]},
           "answer": {"argv": [...with {decision_id}]}}}
  The open decision is named because the browser half ends with every decision answered; the drill
  keeps one open for this check.
- principals.json (Q401): Pat's, Tess's and Vic's bearers and principal ids.
- The control plane's answer route, /api/v1, for the decision, the run's decisions and the audit.

The CLI's own server or token option is not in the tree (the Q312 conftest records that), so the
CLI is run from the drill's argv with Pat's token in the environment variable the artifact names.
The token is never printed.

Assumed, not verified: the CLI's start line format (`cli.run_line`), the audit query names, and the
audit entry's `object` text naming the decision id.
"""

from __future__ import annotations

import os
import subprocess
import time
import uuid
from typing import Any
from urllib.parse import quote

import pytest

from tests.qa_track.stack import api, driver, gateway, seed

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
EXIT1_FILE = STATE / "exit1.json"
PRINCIPALS_FILE = STATE / "principals.json"
COMMAND_TIMEOUT_SECONDS = 900
POLL_SECONDS = 5
POLL_TIMEOUT_SECONDS = 300
MAX_AUDIT_PAGES = 50
OPEN = "open"
CLOSED = "closed"
NOT_A_PERSON = "not_a_person"
NOT_IN_MAPPED_ROLE = "not_in_mapped_role"
TOKEN_CHANNEL = "token"
AGENT_REFUSED = frozenset({401, 403})
# The audit action of an answer (assumed: the answer route's action name; the audit query is not
# pinned, so the match is on the word "answer").
ANSWER_ACTION = "answer"


# ---------------------------------------------------------------- artifacts and the people


@pytest.fixture(scope="module")
def exit1() -> dict[str, Any]:
    try:
        config = seed.read_json(EXIT1_FILE, unblock="T522 (the exit drill)", what=EXIT1_FILE.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))
    for key in ("project_id", "project_name", "run_id", "open_decision_id", "cli"):
        if not config.get(key):
            pytest.skip(f"T522: {EXIT1_FILE.name} names no {key!r}")
    return config


def _principals() -> dict[str, dict[str, Any]]:
    try:
        return seed.read_json(PRINCIPALS_FILE, unblock="T410 / Q401", what=PRINCIPALS_FILE.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _person(key: str) -> api.Client:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return api.Client(outcome.message, bearer=_principals()[key]["token"])


def _decision(decision_id: str) -> dict[str, Any]:
    status, body = _person("tess").call("GET", f"/decisions/{decision_id}")
    assert status == 200, f"GET the decision answered {status}: {body!r}"
    return body


# ---------------------------------------------------------------- AS-EXIT1-07


def test_as_exit1_07(exit1: dict[str, Any]) -> None:  # clause: AS-EXIT1-07
    """AS-EXIT1-07: an agent-session token and Vic's token each try to answer an open decision of
    the run. Each answer is refused, and the decision stays open with no answer recorded.
    """
    decision_id = exit1["open_decision_id"]
    before = _decision(decision_id)
    assert before["state"] == OPEN, (
        f"the decision is {before['state']!r}, not open: 07 needs an open one"
    )
    version = before["version"]

    # An agent session: a builder connection made as Dana, as Q405 makes one
    # (gateway.create_connection).
    dana = _person("dana")
    connection = gateway.create_connection(
        dana,
        person_id=_principals()["dana"]["principal_id"],
        project={"id": exit1["project_id"], "name": exit1["project_name"]},
        role="builder",
    )
    agent_token = gateway.parse_connection_command(connection.command).token

    agent = api.Client(_person("dana").base_url, bearer=agent_token)
    status, body = agent.call(
        "POST",
        f"/decisions/{decision_id}/answer",
        {"decision_version": version, "outcome": "approve"},
        key=str(uuid.uuid4()),
    )
    assert status in AGENT_REFUSED, f"an agent session's answer was not refused: {status} {body!r}"
    if status == 403:
        assert body.get("code") == NOT_A_PERSON, (
            f"the agent's refusal is {body!r}, not not_a_person"
        )

    viewer = _person("vic")
    status, body = viewer.call(
        "POST",
        f"/decisions/{decision_id}/answer",
        {"decision_version": version, "outcome": "approve"},
        key=str(uuid.uuid4()),
    )
    assert status == 403, f"Vic's answer was not refused: {status} {body!r}"
    assert body.get("code") == NOT_IN_MAPPED_ROLE, f"Vic's refusal is {body!r}"

    after = _decision(decision_id)
    assert after["state"] == OPEN, f"a refused answer closed the decision: {after['state']!r}"
    assert after.get("answered") is None, (
        f"a refused answer was recorded: {after.get('answered')!r}"
    )
    answers = _answer_entries(exit1["project_id"], decision_id)
    assert not answers, f"the audit log records an answer to a refused decision: {answers}"


# ---------------------------------------------------------------- AS-EXIT1-08


def _cli(argv: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - the argv is the drill's, from exit1.json
        argv,
        cwd=driver.REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )


def _await_open_decision(run_id: str) -> str:
    """Polls the run's decisions as Pat until one is open; returns its id."""
    pat = _person("pat")
    deadline = time.monotonic() + POLL_TIMEOUT_SECONDS
    while True:
        status, page = pat.call("GET", f"/runs/{run_id}/decisions")
        assert status == 200, f"the run's decisions answered {status}: {page!r}"
        open_ids = [item["id"] for item in page.get("items", []) if item.get("state") == OPEN]
        if open_ids:
            return str(open_ids[0])
        if time.monotonic() >= deadline:
            pytest.fail(
                f"the CLI-started run {run_id} opened no decision in {POLL_TIMEOUT_SECONDS}s"
            )
        time.sleep(POLL_SECONDS)


def _principal_id(entry: dict[str, Any]) -> str | None:
    """The audit entry's principal id. The contract gives a Principal object; a bare id is accepted
    too, so a change of shape is a clear mismatch rather than a crash."""
    principal = entry.get("principal")
    if isinstance(principal, dict):
        value = principal.get("id")
        return str(value) if value else None
    return str(principal) if isinstance(principal, str) else None


def _answer_entries(project_id: str, decision_id: str) -> list[dict[str, Any]]:
    """The audit entries that name the decision and whose action is an answer."""
    return [
        entry
        for entry in _audit_entries(project_id)
        if decision_id in str(entry.get("object", ""))
        and ANSWER_ACTION in str(entry.get("action", "")).lower()
    ]


def _audit_entries(project_id: str) -> list[dict[str, Any]]:
    """Every audit entry of the project, following the cursor."""
    tess = _person("tess")
    entries: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(MAX_AUDIT_PAGES):
        path = f"/audit?project={project_id}" + (f"&cursor={quote(cursor)}" if cursor else "")
        status, page = tess.call("GET", path)
        assert status == 200, f"GET the audit log answered {status}: {page!r}"
        entries.extend(page.get("items", []))
        cursor = page.get("next_cursor")
        if not cursor:
            return entries
    pytest.fail(f"the audit log has more than {MAX_AUDIT_PAGES} pages")


def test_as_exit1_08(exit1: dict[str, Any]) -> None:  # clause: AS-EXIT1-08
    """AS-EXIT1-08: the same flow driven from the CLI with Pat's personal access token (start, list,
    answer). The decision it answers is closed with Pat as the principal on the token channel, and
    the audit log records the answer with Pat as principal.
    """
    cli = exit1["cli"]
    token_env = cli.get("token_env")
    if not token_env:
        pytest.skip("T522: exit1.json names no cli.token_env")
    for step in ("start", "list", "answer"):
        if not (cli.get(step) or {}).get("argv"):
            pytest.skip(f"T522: exit1.json names no cli.{step}.argv")
    pat_principal = _principals()["pat"]["principal_id"]
    env = {**driver.compose_environment(dict(os.environ)), token_env: _principals()["pat"]["token"]}

    started = _cli(list(cli["start"]["argv"]), env)
    assert started.returncode == 0, f"the CLI start failed: {started.stderr[-300:]}"
    prefix = cli.get("run_line", "run ")
    run_id = next(
        (
            line[len(prefix) :].strip()
            for line in started.stdout.splitlines()
            if line.startswith(prefix)
        ),
        None,
    )
    if not run_id:
        pytest.fail(f"the CLI start printed no {prefix.strip()!r} line naming the run")

    listed = _cli(list(cli["list"]["argv"]), env)
    assert listed.returncode == 0, f"the CLI list failed: {listed.stderr[-300:]}"
    assert run_id in listed.stdout, "the CLI list does not show the run it started"

    decision_id = _await_open_decision(run_id)
    answer_argv = [
        str(part).replace("{decision_id}", decision_id) for part in cli["answer"]["argv"]
    ]
    answered = _cli(answer_argv, env)
    assert answered.returncode == 0, f"the CLI answer failed: {answered.stderr[-300:]}"

    decision = _decision(decision_id)
    assert decision["state"] == CLOSED, (
        f"the decision is {decision['state']!r} after the CLI answer"
    )
    record = decision.get("answered") or {}
    assert (record.get("principal") or {}).get("id") == pat_principal, (
        f"the answer's principal is {record.get('principal')!r}, not Pat"
    )
    assert record.get("channel") == TOKEN_CHANNEL, (
        f"the answer's channel is {record.get('channel')!r}"
    )
    assert record.get("at"), "the answer carries no time"

    answers = [
        entry
        for entry in _answer_entries(exit1["project_id"], decision_id)
        if _principal_id(entry) == pat_principal
    ]
    assert answers, f"the audit log records no answer to {decision_id} by Pat"
    assert any(entry.get("channel") == TOKEN_CHANNEL for entry in answers), (
        "the audit answer by Pat is not on the token channel"
    )
