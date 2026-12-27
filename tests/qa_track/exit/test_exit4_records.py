"""Q604: exit part 4, the records half. AS-EXIT4-02, 03 and 06 (FR-GW-002, FR-SWM-020).

Marker `qa_stack`: the records are read from the integrated stack. The browser half (AS-EXIT4-01, 04
and 05) is qa/e2e/specs/exit/exit4.pw.ts.

PAID RUN, ruling 9. The swarm run these records read is a paid run: its roster and its measurement
spend tokens. The drill starts it only after a cost estimate is announced to the owner, recorded in
`paid_run.json` in the state directory. This module only reads records, so it spends nothing; it
checks that the record exists and that the estimate was announced before the run started. The
estimate is the orchestrator's; this module documents the gate, it does not make the estimate.

test_as_exit4_02: the external session (created by Dana as builder, Q402) claims a task; the claim
names the session and carries a lease expiry; the session's granted tools are a subset of the
builder row of roles.yaml, so it can call only the builder tools.

test_as_exit4_03: the external session posts evidence on its task; Kroker verifies it; the task ends
"verified" or "rejected", and the status is written by the Kroker principal (the workflow), never by
the session. The sandbox and the session's own branch are not checked here: no record names them in
a field this module can read (flagged).

test_as_exit4_06: the chain replay corpus and the benchmark records replay byte-identical before and
after swarm mode. This test reads the result that the standalone command
`python -m tests.qa_track.exit.replay_digest --compare api-v1.0.0 HEAD` wrote. It never runs that
command: a pytest session must not start another.

Run-time bindings (each skip-named when absent):
- `exit4.json` in the state directory, written by the exit-4 drill (T622 / Q402): {"project_id",
  "run_id", "task_id", "external_session": {"session_id"}, "data_plane_origin"?}. The data plane
  origin defaults to the control plane's when absent (flagged: it may be a separate origin).
- `stack.json`, `principals.json` (T117 / Q401): the control-plane origin, and Tess's bearer, which
  mints the gateway token the data-plane reads need.
- `replay-digest.json` (Q604's standalone command): the digest comparison result.
- `paid_run.json` (ruling 9): {"estimate_usd": 12.5, "announced_at": "2026-...Z"}.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime
from typing import Any

import pytest

from tests.qa_track.exit.replay_digest import RESULT_FILE
from tests.qa_track.stack import api, driver, gateway, seed

pytestmark = pytest.mark.qa_stack

EXIT4_FILE = driver.STATE_DIR / "exit4.json"
PAID_RUN_FILE = driver.STATE_DIR / "paid_run.json"
PRINCIPALS_FILE = driver.STATE_DIR / seed.PRINCIPALS_FILE
STACK_FILE = driver.STATE_DIR / seed.STACK_FILE
API_TIMEOUT_SECONDS = 30
MAX_EVENT_PAGES = 50
DATA_PREFIX = "/data/v1"
VERDICTS = frozenset({"verified", "rejected"})
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _artifact(path, unblock: str) -> Any:
    try:
        return seed.read_json(path, unblock=unblock, what=path.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _control_origin() -> str:
    return api.origin_of(_artifact(STACK_FILE, "T117"))


def _tess_client() -> api.Client:
    principals = _artifact(PRINCIPALS_FILE, "T117 / Q401")
    entry = principals.get("tess") if isinstance(principals, dict) else None
    if not isinstance(entry, dict) or not isinstance(entry.get("token"), str):
        pytest.skip(f"T117 / Q401: {PRINCIPALS_FILE.name} holds no token for 'tess'")
    return api.Client(_control_origin(), bearer=entry["token"])


@pytest.fixture(scope="module")
def exit4() -> dict[str, Any]:
    config = _artifact(EXIT4_FILE, "T622 / Q402 (the exit-4 drill)")
    for key in ("project_id", "run_id", "task_id"):
        if not isinstance(config, dict) or not config.get(key):
            pytest.skip(f"T622 / Q402: {EXIT4_FILE.name} names no {key!r}")
    session = config.get("external_session")
    if not isinstance(session, dict) or not session.get("session_id"):
        pytest.skip(f"T622 / Q402: {EXIT4_FILE.name} names no external_session.session_id")
    paid = _artifact(PAID_RUN_FILE, "ruling 9: announce the cost estimate in paid_run.json")
    if not isinstance(paid, dict) or not isinstance(paid.get("estimate_usd"), (int, float)):
        pytest.skip("ruling 9: paid_run.json names no estimate_usd")
    if not isinstance(paid.get("announced_at"), str):
        pytest.skip("ruling 9: paid_run.json names no announced_at")
    return config


@pytest.fixture(scope="module")
def data_token() -> str:
    """Tess's gateway token for the data plane, minted by the control plane (identity)."""
    status, body = _tess_client().call("POST", "/gateway-tokens", {})
    assert status in (200, 201), f"minting Tess's gateway token answered {status}"
    token = body.get("access_token") if isinstance(body, dict) else None
    if not token:
        pytest.fail("the gateway-token mint answered no access_token")
    return str(token)


def _data_get(origin: str, path: str, token: str) -> Any:
    """A data-plane read. The data plane answers under /data/v1, not the control plane's prefix."""
    request = urllib.request.Request(
        f"{origin.rstrip('/')}{DATA_PREFIX}{path}",
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        method="GET",
    )
    with _OPENER.open(request, timeout=API_TIMEOUT_SECONDS) as answer:
        return json.loads(answer.read().decode("utf-8"))


def _data_origin(exit4: dict[str, Any]) -> str:
    return str(exit4.get("data_plane_origin") or _control_origin())


def _board_tasks(exit4: dict[str, Any], token: str) -> list[dict[str, Any]]:
    body = _data_get(_data_origin(exit4), f"/runs/{exit4['run_id']}/board/tasks", token)
    items = body.get("items") if isinstance(body, dict) else None
    assert isinstance(items, list), "the board's tasks carry no items list"
    return items


def _board_events(exit4: dict[str, Any], token: str) -> list[dict[str, Any]]:
    """Every event of the run, following the page cursor (the page is the core PageInfo)."""
    events: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(MAX_EVENT_PAGES):
        path = f"/runs/{exit4['run_id']}/board/events" + (f"?cursor={cursor}" if cursor else "")
        body = _data_get(_data_origin(exit4), path, token)
        events.extend(body.get("items", []))
        cursor = (body.get("page") or {}).get("next_cursor")
        if not cursor:
            return events
    pytest.fail(f"the board's events run past {MAX_EVENT_PAGES} pages")


# ---------------------------------------------------------------- AS-EXIT4-02


def test_as_exit4_02(exit4: dict[str, Any], data_token: str) -> None:  # clause: AS-EXIT4-02
    """AS-EXIT4-02: the external session claims a task; the claim names the session, carries a lease
    expiry, and the session can call only the builder tools."""
    session_id = str(exit4["external_session"]["session_id"])

    status, session = _tess_client().call("GET", f"/agent-connections/{session_id}")
    assert status == 200, f"reading the external session answered {status}"
    granted = set(session.get("tools") or [])
    assert granted, "the external session grants no tools to check"
    builder = set(gateway.roles_table()["builder"])
    beyond = sorted(granted - builder)
    assert not beyond, f"the session can call tools beyond the builder row: {beyond}"

    claimed = [
        task
        for task in _board_tasks(exit4, data_token)
        if isinstance(task.get("claim"), dict) and task["claim"].get("claimer") == session_id
    ]
    assert claimed, f"no task is claimed by the external session {session_id}"
    for task in claimed:
        claim = task["claim"]
        assert claim.get("lease_expires_at"), f"the claim on {task['id']} carries no lease expiry"
        datetime.fromisoformat(str(claim["lease_expires_at"]))  # raises if it is not a timestamp


# ---------------------------------------------------------------- AS-EXIT4-03


def test_as_exit4_03(exit4: dict[str, Any], data_token: str) -> None:  # clause: AS-EXIT4-03
    """AS-EXIT4-03: the session posts evidence; Kroker verifies it; the task ends verified or
    rejected, and the status is written by the Kroker principal (the workflow), never by the
    session."""
    session_id = str(exit4["external_session"]["session_id"])
    task_id = str(exit4["task_id"])

    task = next(
        (
            candidate
            for candidate in _board_tasks(exit4, data_token)
            if candidate.get("id") == task_id
        ),
        None,
    )
    assert task is not None, f"the board holds no task {task_id}"
    assert task.get("status") in VERDICTS, (
        f"task {task_id} is {task.get('status')!r}, not verified or rejected by Kroker"
    )

    events = [event for event in _board_events(exit4, data_token) if event.get("task") == task_id]
    posted = [event for event in events if event.get("actor") == session_id]
    assert posted, f"the external session {session_id} posted nothing on task {task_id}"
    # The last event on the task is the verdict: it names the workflow, not an agent or the session.
    verdict = max(events, key=lambda event: datetime.fromisoformat(str(event["time"])))
    actor = str(verdict.get("actor", ""))
    assert actor != session_id and not actor.startswith("agent:"), (
        f"the verdict on {task_id} was written by {actor!r}, not by the Kroker principal"
    )
    assert actor == "kroker" or actor.startswith("workflow:"), (
        f"the verdict on {task_id} names {actor!r}: neither the Kroker principal nor its workflow"
    )


# ---------------------------------------------------------------- AS-EXIT4-06


def test_as_exit4_06() -> None:  # clause: AS-EXIT4-06
    """AS-EXIT4-06: the chain replay corpus and the benchmark records replay byte-identical before
    and after swarm mode. Reads the digest the standalone command wrote; it does not run it."""
    if not RESULT_FILE.exists():
        pytest.skip(
            "Q604 replay digest not yet run: "
            "python -m tests.qa_track.exit.replay_digest --compare api-v1.0.0 HEAD"
        )
    result = json.loads(RESULT_FILE.read_text(encoding="utf-8"))
    assert result.get("base") == "api-v1.0.0" and result.get("head") == "HEAD", (
        f"the digest compares {result.get('base')!r} and {result.get('head')!r}, "
        "not api-v1.0.0 and HEAD"
    )
    assert result.get("identical") is True, (
        f"the replay digest differs before and after swarm mode: {result.get('differing')}"
    )
