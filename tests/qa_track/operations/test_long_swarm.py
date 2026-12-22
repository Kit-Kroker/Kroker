"""Q510: the long swarm. FR-SWM-019 (gate2-signoff section 3, QA-5).

FR-SWM-019: "A swarm MUST NOT fail because of its own length: a swarm that uses its maximum claims,
steers and reverts completes normally."

A PAID RUN (ruling 9, approved under the T219 and T306 protocol: "paid, announced first"). This
module starts a swarm that spends tokens. Before it starts anything, the cost estimate must be
announced to the owner, and the owner's go-ahead recorded in `paid-run.json` (see below). The
estimate is the orchestrator's: this module only documents and enforces the gate. Without the
record, every test here skips by name; nothing is started and nothing is spent.

The swarm drill (T616, T618, T619, T620) starts the run through `long_swarm.json`'s `start` argv.
This module then, while the run is live:
- samples the run every SAMPLE_SECONDS until it reaches the merge gate (or a terminal outcome),
- steers one agent, then the whole swarm, at fixed running-sample counts,
- reverts two Brain edits as a person, each of which reopens tasks.

The tests read the samples and the actions' results:
- test_long_swarm_is_held_at_its_claims_quota: from the first sample at which the quota is held
  (claims_used == claims_max) through the first sample at the merge gate, every sample shows the
  quota held. The window must reach the merge gate: a hold that lapses before the gate fails. The
  first hold is the first one the sampler can see; a hold before the first sample is not observable.
- test_a_steer_to_one_agent_reaches_that_agent: the steer's answer names the configured agent
  (`steer_agent`) as its target, delivered or queued.
- test_a_steer_to_the_whole_swarm_reaches_the_run: the whole-swarm steer was sent without an agent,
  and its answer names no target.
- test_each_brain_revert_reopens_its_tasks: after each revert, the set of tasks that are open now
  and were not open before is non-empty. The reopened tasks are named by id, not counted.
- test_long_swarm_reaches_the_merge_gate_with_no_claim_lost: the run reaches at_merge_gate; no
  active claim (released_at null) vanishes from the board between two samples before the gate;
  active claims never outnumber claims_used; claims_used never decreases or passes claims_max.

Ruling 9 gate, `paid-run.json` in the state directory, written by the owner's go-ahead:
  {"estimate_usd": 12.5, "announced": true, "approved_by": "owner"}
Run-time bindings (skip-named when absent):
- `long_swarm.json`: {"project_id", "namespace", "start": {"argv": [...], "workflow_line": "run "},
  "steer_agent": "<roster session_id>", "reverts": ["<version_id>", "<version_id>"]}.
- principals.json (Q401): Tess's bearer, who steers and reverts (a person, not an agent).
- The data plane (`/data/v1`) for the reverts, the board and the gateway token mint; the control
  plane (`/api/v1`) for the run and the steer.
Gateway tokens: Tess's gateway token is minted through identity_mintGatewayToken and used only for
the data plane (the Brain revert, the board read). It is a secret: it is never printed.
"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Any

import pytest

from tests.qa_track.stack import api, driver, seed

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
LONG_SWARM_FILE = STATE / "long_swarm.json"
PAID_RUN_FILE = STATE / "paid-run.json"
PRINCIPALS_FILE = STATE / "principals.json"
DATA_PREFIX = "/data/v1"
SAMPLE_SECONDS = 60
RUN_TIMEOUT_SECONDS = 6 * 60 * 60
COMMAND_TIMEOUT_SECONDS = 900
HTTP_TIMEOUT_SECONDS = 60
# Running samples (counted from the first sample at which the quota is held) at which each action
# fires. The gaps leave the run time to settle between one action and the next.
STEER_AGENT_AT = 5
STEER_ALL_AT = 10
REVERT_AT = (15, 20)
TERMINAL_OUTCOMES = frozenset({"completed", "failed", "rejected", "cancelled"})
MERGE_GATE = "at_merge_gate"
RUNNING = "running"
OPEN = "open"


# ---------------------------------------------------------------- the paid-run gate (ruling 9)


def _paid_run_gate() -> dict[str, Any]:
    """Refuses to spend until the estimate is announced and the owner has said go (ruling 9)."""
    try:
        gate = seed.read_json(
            PAID_RUN_FILE, unblock="ruling 9 (the owner's go-ahead)", what=PAID_RUN_FILE.name
        )
    except seed.SeedBlocked as blocked:
        pytest.skip(f"PAID RUN, not started: {blocked}")
    if (
        not isinstance(gate, dict)
        or not gate.get("announced")
        or gate.get("approved_by") != "owner"
    ):
        pytest.skip(
            "ruling 9: paid-run.json does not record an announced estimate and the owner's go"
        )
    if not isinstance(gate.get("estimate_usd"), (int, float)):
        pytest.skip("ruling 9: paid-run.json names no estimate_usd")
    return gate


def _artifact() -> dict[str, Any]:
    try:
        config = seed.read_json(
            LONG_SWARM_FILE, unblock="T616-T620 (the long-swarm drill)", what=LONG_SWARM_FILE.name
        )
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))
    for key in ("project_id", "namespace", "start", "steer_agent", "reverts"):
        if not config.get(key):
            pytest.skip(f"T616-T620: {LONG_SWARM_FILE.name} names no {key!r}")
    if not isinstance(config["reverts"], list) or len(config["reverts"]) < len(REVERT_AT):
        pytest.skip(f"T616-T620: {LONG_SWARM_FILE.name} names fewer than {len(REVERT_AT)} reverts")
    return config


def _tess_bearer() -> str:
    try:
        principals = seed.read_json(
            PRINCIPALS_FILE, unblock="T410 / Q401", what=PRINCIPALS_FILE.name
        )
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))
    return principals["tess"]["token"]


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


# ---------------------------------------------------------------- the data plane (reverts, board)


def _data(
    method: str,
    path: str,
    *,
    base: str,
    token: str,
    body: dict[str, Any] | None = None,
    key: str | None = None,
) -> tuple[int, Any]:
    """One data-plane request with a gateway token. Returns (status, decoded body); a refusal is
    returned, not raised. The token travels only in the Authorization header."""
    headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    if key is not None:
        headers["Idempotency-Key"] = key
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(  # noqa: S310 - the origin is the stack's own, from stack.json
        base.rstrip("/") + DATA_PREFIX + path, data=data, method=method, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as answer:  # noqa: S310
            raw = answer.read()
            return answer.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as refused:
        raw = refused.read()
        try:
            return refused.code, json.loads(raw) if raw else None
        except ValueError:
            return refused.code, raw.decode("utf-8", "replace")


def _gateway_token(tess: api.Client) -> str:
    """Tess's gateway token for the data plane, minted by the control plane (identity)."""
    status, body = tess.call("POST", "/gateway-tokens", {})
    assert status in (200, 201), f"minting Tess's gateway token answered {status}"
    token = body.get("access_token") if isinstance(body, dict) else None
    if not token:
        pytest.fail("the gateway-token mint answered no access_token")
    return str(token)


# ---------------------------------------------------------------- the run's samples


@dataclass
class Sample:
    state: str
    outcome: str | None
    claims_used: int | None
    claims_max: int | None
    open_ids: frozenset[str]
    claim_ids: frozenset[str]  # every claim the board shows, released ones included
    active_claim_ids: frozenset[str]  # the claims whose released_at is null


@dataclass(frozen=True)
class Steer:
    status: int
    body: Any
    sent_agent: str | None


@dataclass(frozen=True)
class Revert:
    version: str
    status: int
    open_before: frozenset[str]
    open_after: frozenset[str]

    @property
    def reopened(self) -> frozenset[str]:
        """The tasks open after the revert that were not open before it: the ones it reopened."""
        return self.open_after - self.open_before


@dataclass
class Record:
    run_id: str
    expected_agent: str
    samples: list[Sample] = field(default_factory=list)
    steers: dict[str, Steer] = field(default_factory=dict)
    reverts: list[Revert] = field(default_factory=list)


def _sample(control: api.Client, data_base: str, tess_gateway: str, run_id: str) -> Sample:
    status, run = control.call("GET", f"/runs/{run_id}")
    assert status == 200, f"GET the run answered {status}: {run!r}"
    board_status, board = _data(
        "GET", f"/runs/{run_id}/board/tasks", base=data_base, token=tess_gateway
    )
    assert board_status == 200, f"the board read answered {board_status}: {board!r}"
    tasks = board.get("items", []) if isinstance(board, dict) else []
    claims: set[str] = set()
    active: set[str] = set()
    for task in tasks:
        claim = task.get("claim")
        if not isinstance(claim, dict) or not claim.get("id"):
            continue
        claims.add(str(claim["id"]))
        if claim.get("released_at") is None:
            active.add(str(claim["id"]))
    return Sample(
        state=str(run.get("state", "")),
        outcome=run.get("outcome"),
        claims_used=run.get("claims_used"),
        claims_max=run.get("claims_max"),
        open_ids=frozenset(str(task["id"]) for task in tasks if task.get("status") == OPEN),
        claim_ids=frozenset(claims),
        active_claim_ids=frozenset(active),
    )


def _held(samples: list[Sample]) -> list[Sample]:
    """The running samples from the first one at which the claims quota is held. The steers and
    reverts are timed by these counts."""
    running = [s for s in samples if s.state == RUNNING and s.claims_max]
    start = next((i for i, s in enumerate(running) if s.claims_used == s.claims_max), None)
    return [] if start is None else running[start:]


def _quota_window(samples: list[Sample]) -> list[Sample]:
    """From the first running sample at which the quota is held, through the first sample at the
    merge gate (inclusive), or to the end when the gate is never reached. A claim held to the gate
    is held in this window; the gate's own sample is the last one that can show it."""
    relevant = [s for s in samples if s.state in (RUNNING, MERGE_GATE) and s.claims_max]
    start = next(
        (i for i, s in enumerate(relevant) if s.state == RUNNING and s.claims_used == s.claims_max),
        None,
    )
    if start is None:
        return []
    window: list[Sample] = []
    for sample in relevant[start:]:
        window.append(sample)
        if sample.state == MERGE_GATE:
            break
    return window


# ---------------------------------------------------------------- the drill (one fixture)


@pytest.fixture(scope="module")
def swarm() -> Record:
    _paid_run_gate()
    config = _artifact()
    origin = _origin()
    tess_api = api.Client(origin, bearer=_tess_bearer())
    data_base = origin.rstrip("/")
    tess_gateway = _gateway_token(tess_api)

    started = subprocess.run(  # noqa: S603 - the argv is the drill's, from the artifact
        list(config["start"]["argv"]),
        cwd=driver.REPO_ROOT,
        env=driver.compose_environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )
    assert started.returncode == 0, f"the long swarm did not start: {started.stderr[-300:]}"
    prefix = config["start"].get("workflow_line", "run ")
    run_id = next(
        (
            line[len(prefix) :].strip()
            for line in started.stdout.splitlines()
            if line.startswith(prefix)
        ),
        None,
    )
    if not run_id:
        pytest.fail(f"the start printed no {prefix.strip()!r} line naming the run")

    steer_agent = str(config["steer_agent"])
    record = Record(run_id=run_id, expected_agent=steer_agent)
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    actions = {
        STEER_AGENT_AT: "steer_agent",
        STEER_ALL_AT: "steer_all",
        REVERT_AT[0]: "revert_0",
        REVERT_AT[1]: "revert_1",
    }
    done: set[str] = set()
    while True:
        sample = _sample(tess_api, data_base, tess_gateway, run_id)
        record.samples.append(sample)
        held = _held(record.samples)
        if sample.state == MERGE_GATE or (sample.outcome in TERMINAL_OUTCOMES):
            break
        if time.monotonic() >= deadline:
            pytest.fail(
                f"the long swarm {run_id} did not reach the merge gate in {RUN_TIMEOUT_SECONDS}s"
            )
        for at, name in actions.items():
            if len(held) >= at and name not in done:
                done.add(name)
                if name == "steer_agent":
                    record.steers[name] = _steer(tess_api, run_id, steer_agent)
                elif name == "steer_all":
                    record.steers[name] = _steer(tess_api, run_id, None)
                else:
                    index = 0 if name == "revert_0" else 1
                    record.reverts.append(
                        _revert(data_base, tess_gateway, str(config["reverts"][index]), run_id)
                    )
        time.sleep(SAMPLE_SECONDS)
    return record


def _steer(tess: api.Client, run_id: str, agent: str | None) -> Steer:
    """A steer by Tess: to one agent (its session_id) or, with no agent, to the whole run. The body
    sent is kept with the answer, so a test can check what was asked against what came back."""
    body: dict[str, Any] = {"text": f"QA-5 steer {uuid.uuid4().hex[:8]}"}
    if agent is not None:
        body["agent"] = agent
    status, answer = tess.call("POST", f"/runs/{run_id}/steer", body, key=str(uuid.uuid4()))
    return Steer(status=status, body=answer, sent_agent=agent)


def _revert(data_base: str, token: str, version_id: str, run_id: str) -> Revert:
    """A person's revert of one Brain edit. The open task ids are read before and after; the
    reopened set is what the revert changed, not a count that other progress could move."""
    before = _open_ids(data_base, token, run_id)
    status, _ = _data(
        "POST",
        f"/brain/versions/{version_id}/revert",
        base=data_base,
        token=token,
        key=str(uuid.uuid4()),
    )
    after = _open_ids(data_base, token, run_id)
    return Revert(version=version_id, status=status, open_before=before, open_after=after)


def _open_ids(data_base: str, token: str, run_id: str) -> frozenset[str]:
    status, board = _data("GET", f"/runs/{run_id}/board/tasks", base=data_base, token=token)
    assert status == 200, f"the board read answered {status}"
    items = board.get("items", []) if isinstance(board, dict) else []
    return frozenset(str(task["id"]) for task in items if task.get("status") == OPEN)


# ---------------------------------------------------------------- the claims


def test_long_swarm_is_held_at_its_claims_quota(swarm: Record) -> None:
    """From the first observed hold of the claims quota through the merge gate, every sample shows
    claims_used at claims_max. Vacuity guard: at least STEER_ALL_AT running samples follow the hold,
    and the window reaches the merge gate, so a hold that lapses before the gate fails."""
    window = _quota_window(swarm.samples)
    running = [s for s in window if s.state == RUNNING]
    assert len(running) >= STEER_ALL_AT, (
        f"the swarm held its quota for {len(running)} running samples, not the {STEER_ALL_AT} the "
        "steers need: nothing was held for its whole life"
    )
    assert window[-1].state == MERGE_GATE, (
        "the quota hold does not reach the merge gate: it lapsed before the gate"
    )
    off = [i for i, s in enumerate(window) if s.claims_used != s.claims_max]
    assert not off, f"the swarm left its claims quota at window samples {off}"


def test_long_swarm_reaches_the_merge_gate_with_no_claim_lost(swarm: Record) -> None:
    """The run reaches the merge gate. No claim that is active on the board (released_at null)
    vanishes from it before the gate: each sample's claim ids still hold the previous sample's
    active ids. Active claims never outnumber claims_used, and claims_used never decreases."""
    last = swarm.samples[-1]
    assert last.state == MERGE_GATE, f"the run ended at {last.state!r}, not at the merge gate"

    used = [s.claims_used for s in swarm.samples if s.claims_used is not None]
    assert used, "no sample carried claims_used (vacuous)"
    dropped = [(i, a, b) for i, (a, b) in enumerate(zip(used, used[1:], strict=False)) if b < a]
    assert not dropped, f"claims_used decreased (a claim was lost): {dropped}"

    live = [s for s in swarm.samples if s.state in (RUNNING, MERGE_GATE)]
    assert any(s.active_claim_ids for s in live), "no active claim was ever seen (vacuous)"
    vanished = [
        (i, sorted(before.active_claim_ids - after.claim_ids))
        for i, (before, after) in enumerate(zip(live, live[1:], strict=False))
        if before.active_claim_ids - after.claim_ids
    ]
    assert not vanished, f"active claims left the board before the gate: {vanished}"

    outnumbered = [
        i
        for i, s in enumerate(live)
        if s.claims_used is not None and len(s.active_claim_ids) > s.claims_used
    ]
    assert not outnumbered, f"active claims outnumber claims_used at samples {outnumbered}"
    over = [
        i
        for i, s in enumerate(live)
        if s.claims_used is not None and s.claims_max is not None and s.claims_used > s.claims_max
    ]
    assert not over, f"claims_used passed claims_max at samples {over}"


# ---------------------------------------------------------------- the steers


def test_a_steer_to_one_agent_reaches_that_agent(swarm: Record) -> None:
    """The steer to one agent is answered with the configured agent as its target, and is
    delivered at the next tool boundary or queued (SteerResult.delivery)."""
    assert "steer_agent" in swarm.steers, "the agent steer was never sent (vacuous)"
    steer = swarm.steers["steer_agent"]
    assert steer.sent_agent == swarm.expected_agent, "the steer was sent to no configured agent"
    assert steer.status == 200, f"the steer to one agent answered {steer.status}: {steer.body!r}"
    assert steer.body.get("agent") == swarm.expected_agent, (
        f"the steer named {steer.body.get('agent')!r}, not the agent it was sent to"
    )
    assert steer.body.get("delivery") in {"delivered", "queued"}, (
        f"the steer's delivery is {steer.body!r}"
    )


def test_a_steer_to_the_whole_swarm_reaches_the_run(swarm: Record) -> None:
    """The whole-swarm steer was sent with no agent, and its answer names no target: it is the run's
    steer, not one agent's."""
    assert "steer_all" in swarm.steers, "the whole-swarm steer was never sent (vacuous)"
    steer = swarm.steers["steer_all"]
    assert steer.sent_agent is None, "the whole-swarm steer was sent with an agent"
    assert steer.status == 200, (
        f"the steer to the whole swarm answered {steer.status}: {steer.body!r}"
    )
    assert steer.body.get("agent") in (None, ""), (
        f"the whole-swarm steer names an agent: {steer.body!r}"
    )
    assert steer.body.get("delivery") in {"delivered", "queued"}, (
        f"the steer's delivery is {steer.body!r}"
    )


# ---------------------------------------------------------------- the reverts


def test_each_brain_revert_reopens_its_tasks(swarm: Record) -> None:
    """Each of the two Brain reverts answers 2xx, and the tasks it reopens are named: at least one
    task is open after the revert that was not open before it."""
    assert len(swarm.reverts) == len(REVERT_AT), "fewer reverts than the test plans (vacuous)"
    for revert in swarm.reverts:
        assert revert.status in (200, 201), (
            f"the revert of {revert.version} answered {revert.status}"
        )
        assert revert.reopened, (
            f"the revert of {revert.version} reopened no task "
            f"(open before {len(revert.open_before)}, after {len(revert.open_after)})"
        )
