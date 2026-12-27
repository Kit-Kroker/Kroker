"""Q507: the time-skipped engine. NFR-P7-01 (gate2-signoff section 3, QA-5).

Five scenario-named tests run against the Temporal test server with time skipping, under the
released worker images (fixtures/compose.timeskip.yml swaps only the engine). They cover:

- AS-DEC-11: a decision waits 7 days and 1 hour and the run is still waiting; the answer then
  continues it. The project's gate deadline is at least 7 days (NFR-P7-01).
- AS-SWM-02: a claim's 20-minute lease ends; the task is Open again; late evidence is refused.
- AS-SWM-06: a 3-hour wait under the 2-hour wall-clock bound does not end the swarm; waiting time
  does not count.
- AS-AUT-03: a switched-off schedule starts nothing across two periods, and an item it started
  earlier keeps running.
- AS-RUN-07: a pull lock expires after eight hours (the server's own expiry), and a release by the
  person who pulled returns the task to the agent.

Ruling 3: the time-skipped engine is the Temporal test server, and time moves ONLY through its
TestService: the clock is locked at the start, and every advance is one
unlock_time_skipping_with_sleep call (the SDK's own sleep). There is no time.sleep or asyncio.sleep
in this module, and the module's unit test asserts it; nothing here waits in real time. The engine
is refused when it is not the test server: TestService.get_current_time must answer, or the run
fails. The Python test environment (WorkflowEnvironment.start_time_skipping) is never used.

Run-time bindings (each skip-named when absent):
- `timeskip.json` in the state directory, written by the drill that starts the overlay (T713/T714):
  `{"temporal_address": "...", "namespace": "...", "project_id": "prj_...", "decision": {
  "workflow_id", "decision_id", "version"}, "swarm": {"workflow_id", "run_id", "task_id",
  "lease_minutes"}, "swarm_wall": {"workflow_id", "decision_id", "version"}, "automation":
  {"automation_id", "period_hours", "earlier_run_id"}, "pull": {"run_id", "task_id"}}`.
- `principals.json` (Q401), the persons' bearers; `ROSTER`'s Billing memberships for the invitee.
- Q402's gateway (T603 blocks the MCP wire; the swarm lease leg skips by name until it lands).
"""

from __future__ import annotations

import ast
import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
import yaml
from google.protobuf import empty_pb2
from temporalio.api.testservice.v1 import (
    LockTimeSkippingRequest,
    SleepRequest,
)
from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.service import RPCError

from tests.qa_track.stack import api, driver, gateway
from tests.qa_track.stack.gateway import GatewaySession, ToolRegistry

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
TIMESKIP_FILE = STATE / "timeskip.json"
PRINCIPALS_FILE = STATE / "principals.json"
OVERLAY = Path(__file__).resolve().parent / "fixtures" / "compose.timeskip.yml"
ENGINE_IMAGE_VARIABLE = "KROKER_TEMPORAL_TEST_SERVER_IMAGE"
ONE_MINUTE = timedelta(minutes=1)
ONE_HOUR = timedelta(hours=1)
SEVEN_DAYS = timedelta(days=7)
GATE_FLOOR_DAYS = 7
SWARM_LEASE = timedelta(minutes=20)
SWARM_WALL_BOUND = timedelta(hours=2)
SWARM_WAIT = timedelta(hours=3)
PULL_LOCK = timedelta(hours=8)
MAX_STEPS = 240
MAX_PAGES = 50  # the automation's run list is cursor-paged (PageInfo); bound the walk
# A run's terminal outcome (RunCard, api/control-plane/components/schemas/work/RunCard.yaml): the
# field is `outcome`, not `status`. running, queued and escalated are not terminal.
TERMINAL_RUN = frozenset({"completed", "failed", "rejected"})
RESET_TAG = "!reset"  # compose's tag that clears an inherited key (the overlay uses it)
OVERLAY_RESET_KEYS = frozenset({"command", "user", "volumes"})
TERMINAL_WORKFLOW = frozenset(
    {
        WorkflowExecutionStatus.FAILED,
        WorkflowExecutionStatus.TERMINATED,
        WorkflowExecutionStatus.CANCELED,
        WorkflowExecutionStatus.TIMED_OUT,
    }
)
LATE_EVIDENCE_CODES = frozenset({"stale_fence", "session_revoked"})
FORBIDDEN_CALLS = frozenset({"sleep"})
FORBIDDEN_NAMES = frozenset({"start_time_skipping", "from_client"})


class _OverlayLoader(yaml.SafeLoader):
    """SafeLoader that reads compose's `!reset` tag as a plain marker, so the overlay parses."""


_OverlayLoader.add_constructor(RESET_TAG, lambda loader, node: RESET_TAG)


# ---------------------------------------------------------------- the TestService clock


class TimeSkippingClock:
    """Time moves only here. It holds the test server's TestService, the same calls the SDK's
    WorkflowEnvironment makes for its own sleep."""

    def __init__(self, client: Client) -> None:
        self._service = client.test_service

    async def require_test_server(self) -> None:
        """Refuses an engine that is not the test server (ruling 3): the TestService must answer."""
        try:
            await self._service.get_current_time(empty_pb2.Empty())
        except RPCError as error:
            pytest.fail(
                "the engine is not the Temporal test server, so time cannot be skipped (ruling 3 "
                f"refuses a fallback): {error}"
            )

    async def lock(self) -> None:
        """Stops automatic skipping: from here only advance() moves the clock."""
        await self._service.lock_time_skipping(LockTimeSkippingRequest())

    async def advance(self, duration: timedelta) -> None:
        """Moves the clock forward by `duration`, through the TestService and nothing else."""
        request = SleepRequest()
        request.duration.FromTimedelta(duration)
        await self._service.unlock_time_skipping_with_sleep(request)

    async def now(self) -> datetime:
        answer = await self._service.get_current_time(empty_pb2.Empty())
        return answer.time.ToDatetime().replace(tzinfo=UTC)


async def _until(
    clock: TimeSkippingClock,
    done: Callable[[], Awaitable[bool]],
    step: timedelta = ONE_MINUTE,
) -> bool:
    """Advances the clock step by step until `done` holds, at most MAX_STEPS steps. Each step is a
    TestService advance, never a real wait."""
    for _ in range(MAX_STEPS):
        if await done():
            return True
        await clock.advance(step)
    return await done()


def _run_clock(
    config: dict[str, Any], body: Callable[[Client, TimeSkippingClock], Awaitable[None]]
) -> None:
    """Connects to the test server, locks the clock, requires the test server, and runs `body`."""

    async def main() -> None:
        client = await Client.connect(config["temporal_address"], namespace=config["namespace"])
        clock = TimeSkippingClock(client)
        await clock.require_test_server()
        await clock.lock()
        await body(client, clock)

    asyncio.run(main())


async def _status(client: Client, workflow_id: str) -> WorkflowExecutionStatus:
    description = await client.get_workflow_handle(workflow_id).describe()
    assert description.status is not None, "the workflow has no execution status"
    return description.status


async def _history_length(client: Client, workflow_id: str) -> int:
    return sum([1 async for _ in client.get_workflow_handle(workflow_id).fetch_history_events()])


# ---------------------------------------------------------------- artifacts and the people


def _config(section: str, unblock: str) -> dict[str, Any]:
    if not TIMESKIP_FILE.is_file():
        pytest.skip(f"{unblock}: {TIMESKIP_FILE} is absent; the overlay drill has not written it")
    config = json.loads(TIMESKIP_FILE.read_text(encoding="utf-8"))
    for key in ("temporal_address", "namespace"):
        if not config.get(key):
            pytest.skip(f"{unblock}: {TIMESKIP_FILE} names no {key!r}")
    if not config.get(section):
        pytest.skip(f"{unblock}: {TIMESKIP_FILE} has no {section!r} section")
    return config


def _principals() -> dict[str, Any]:
    if not PRINCIPALS_FILE.is_file():
        pytest.skip("T410 / Q401: principals.json is absent; run seed first")
    return json.loads(PRINCIPALS_FILE.read_text(encoding="utf-8"))


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


def _person(key: str) -> api.Client:
    return api.Client(_origin(), bearer=_principals()[key]["token"])


def _builder(registry: ToolRegistry, project_id: str) -> GatewaySession:
    """A builder session, made as Dana for the project (Q402's connection shape)."""
    dana = _person("dana")
    principal = _principals()["dana"]
    answer = gateway.create_connection(
        dana,
        person_id=principal["principal_id"],
        project={"id": project_id, "name": "Billing"},
        role="builder",
    )
    return GatewaySession(
        credential=gateway.parse_connection_command(answer.command),
        role="builder",
        registry=registry,
    )


def _answer(decision_id: str, version: int, outcome: str) -> None:
    """The person answers the decision (Tess), with a fresh Idempotency-Key."""
    status, body = _person("tess").call(
        "POST",
        f"/decisions/{decision_id}/answer",
        {"decision_version": version, "outcome": outcome},
        key=str(uuid.uuid4()),
    )
    assert status == 200, f"the answer to {decision_id} answered {status}: {body!r}"


def _decision_state(decision_id: str) -> tuple[str, Any]:
    status, body = _person("tess").call("GET", f"/decisions/{decision_id}")
    assert status == 200, f"GET the decision answered {status}: {body!r}"
    return body["state"], body.get("answered")


# ---------------------------------------------------------------- AS-DEC-11


def test_as_dec_11(registry: ToolRegistry) -> None:  # clause: AS-DEC-11
    """AS-DEC-11: a decision waits 7 days and 1 hour; the run is still waiting; the answer then
    continues it. The project's gate deadline is at least the 7-day floor."""
    config = _config("decision", "T713 / T714")
    decision = config["decision"]
    status, project = _person("dana").call("GET", f"/projects/{config['project_id']}")
    assert status == 200, f"GET the project answered {status}: {project!r}"
    assert project["settings"]["gate_deadline_days"] >= GATE_FLOOR_DAYS, (
        f"the gate deadline is {project['settings']['gate_deadline_days']} days, under the floor"
    )

    async def body(client: Client, clock: TimeSkippingClock) -> None:
        workflow_id = decision["workflow_id"]
        before = await _history_length(client, workflow_id)
        await clock.advance(SEVEN_DAYS + ONE_HOUR)
        assert await _status(client, workflow_id) not in TERMINAL_WORKFLOW, (
            "the run ended while its decision waited 7 days and 1 hour"
        )
        state, _ = _decision_state(decision["decision_id"])
        assert state == "open", f"the decision closed on its own after 7 days: {state!r}"

        _answer(decision["decision_id"], decision["version"], config.get("outcome", "approve"))
        continued = await _until(
            clock,
            lambda: _grew(client, workflow_id, before),
        )
        assert continued, "the answer did not continue the run"
        assert await _status(client, workflow_id) not in TERMINAL_WORKFLOW

    _run_clock(config, body)


async def _grew(client: Client, workflow_id: str, before: int) -> bool:
    return await _history_length(client, workflow_id) > before


# ---------------------------------------------------------------- AS-SWM-02


def test_as_swm_02(registry: ToolRegistry) -> None:  # clause: AS-SWM-02
    """AS-SWM-02: a claim's 20-minute lease ends; the task is Open and unclaimed; late evidence
    from the claimant's session is refused."""
    config = _config("swarm", "T713 / T714 (the swarm run)")
    swarm = config["swarm"]
    assert timedelta(minutes=swarm["lease_minutes"]) == SWARM_LEASE, "the lease is not 20 minutes"
    session = _builder(registry, config["project_id"])
    claim = session.claim(swarm["task_id"])
    if claim.get("status") != "ok":
        pytest.skip(f"T612: the claim did not take ({claim!r})")

    async def body(client: Client, clock: TimeSkippingClock) -> None:
        await clock.advance(SWARM_LEASE + timedelta(seconds=1))

    _run_clock(config, body)
    board = session.read_board(swarm["run_id"])
    task = next((t for t in board.get("tasks", []) if t["task_id"] == swarm["task_id"]), None)
    assert task is not None, "the claimed task is not on the board"
    assert task["status"] == "open" and task["claimant"] is None, (
        f"the expired lease did not return the task to Open: {task!r}"
    )
    commit = swarm.get("commit")
    if not commit:
        # No default commit: a made-up one could be refused for its own reason, not the lease's.
        pytest.skip("T713/T714: timeskip.json names no commit for the late evidence")
    late = session.call(
        "board.evidence",
        {
            "task_id": swarm["task_id"],
            "fencing_value": claim["fencing_value"],
            "commit": commit,
            "summary": "QA-5 late evidence after the lease (Q507)",
        },
    )
    assert late.get("status") == "refused" and late.get("code") in LATE_EVIDENCE_CODES, (
        f"late evidence after the lease was not refused: {late!r}"
    )


# ---------------------------------------------------------------- AS-SWM-06


def test_as_swm_06(registry: ToolRegistry) -> None:  # clause: AS-SWM-06
    """AS-SWM-06: a 3-hour wait on "Checks could not decide", under the 2-hour wall-clock bound,
    does not end the swarm; once the person answers, the swarm continues."""
    config = _config("swarm_wall", "T713 / T714 (the swarm's wall-clock wait)")
    wall = config["swarm_wall"]

    async def body(client: Client, clock: TimeSkippingClock) -> None:
        workflow_id = wall["workflow_id"]
        before = await _history_length(client, workflow_id)
        await clock.advance(SWARM_WAIT)
        assert await _status(client, workflow_id) not in TERMINAL_WORKFLOW, (
            f"the swarm ended under its {SWARM_WALL_BOUND} wall-clock bound during a "
            f"{SWARM_WAIT} wait that is waiting time"
        )
        state, _ = _decision_state(wall["decision_id"])
        assert state == "open", f"the wait's decision closed on its own: {state!r}"

        _answer(wall["decision_id"], wall["version"], config.get("outcome", "approve"))
        continued = await _until(clock, lambda: _grew(client, workflow_id, before))
        assert continued, "the answer did not continue the swarm"
        assert await _status(client, workflow_id) not in TERMINAL_WORKFLOW

    _run_clock(config, body)


# ---------------------------------------------------------------- AS-AUT-03


def test_as_aut_03() -> None:  # clause: AS-AUT-03
    """AS-AUT-03: a switched-off schedule starts nothing across two of its periods; an item it
    started earlier keeps running."""
    config = _config("automation", "T713 / T714 (the automation)")
    automation = config["automation"]
    person = _person("tess")
    automation_path = f"/automations/{automation['automation_id']}"
    status, body = person.call("PUT", f"{automation_path}/enabled", {"enabled": False})
    assert status == 200, f"switching the automation off answered {status}: {body!r}"

    def run_ids() -> set[str]:
        """Every run the automation has, following the cursor: a run on a later page counts."""
        ids: set[str] = set()
        cursor: str | None = None
        for _ in range(MAX_PAGES):
            path = f"{automation_path}/runs" + (f"?cursor={quote(cursor)}" if cursor else "")
            status, page = person.call("GET", path)
            assert status == 200, f"the automation's runs answered {status}: {page!r}"
            ids |= {item["id"] for item in page.get("items", [])}
            cursor = page.get("next_cursor")
            if not cursor:
                return ids
        pytest.fail(f"the automation has more than {MAX_PAGES} pages of runs")

    before = run_ids()
    period = timedelta(hours=float(automation["period_hours"]))

    async def clock_body(client: Client, clock: TimeSkippingClock) -> None:
        await clock.advance(period * 2 + ONE_MINUTE)

    _run_clock(config, clock_body)
    assert run_ids() == before, "a switched-off automation started a run"

    status, earlier = person.call("GET", f"/runs/{automation['earlier_run_id']}")
    assert status == 200, f"GET the earlier run answered {status}: {earlier!r}"
    outcome = earlier.get("outcome")
    assert outcome is not None, f"the earlier run carries no outcome: {earlier!r}"
    assert outcome not in TERMINAL_RUN, (
        f"the item the automation started earlier stopped: outcome {outcome!r}"
    )


# ---------------------------------------------------------------- AS-RUN-07


def test_as_run_07(registry: ToolRegistry) -> None:  # clause: AS-RUN-07
    """AS-RUN-07: a pull lock expires after eight hours and the task returns to the agent; a second
    pull, released by the person who pulled, returns the task to the agent at once."""
    config = _config("pull", "T713 / T714 (the pull)")
    pull = config["pull"]
    dana = _person("dana")
    run, task = pull["run_id"], pull["task_id"]
    pull_project = config["project_id"]
    pull_path = f"/runs/{run}/tasks/{task}/pull"
    release_path = f"/runs/{run}/tasks/{task}/release"

    status, pulled = dana.call("POST", pull_path, {}, key=str(uuid.uuid4()))
    assert status in (200, 201), f"the first pull answered {status}: {pulled!r}"
    fencing = pulled["fencing_value"]

    async def expire(client: Client, clock: TimeSkippingClock) -> None:
        await clock.advance(PULL_LOCK + ONE_MINUTE)

    _run_clock(config, expire)
    # The release takes no Idempotency-Key (work.yaml: releaseTask); none is sent.
    status, late = dana.call("POST", release_path, {"fencing_value": fencing})
    assert status == 409 and late.get("code") == "lock_not_held", (
        f"a release after the lock expired was not refused lock_not_held: {status} {late!r}"
    )
    assert _task_status(registry, pull_project, run, task) == "open", (
        "the expired lock did not return the task to the agent"
    )

    status, again = dana.call("POST", pull_path, {}, key=str(uuid.uuid4()))
    assert status in (200, 201), f"the second pull answered {status}: {again!r}"
    status, released = dana.call("POST", release_path, {"fencing_value": again["fencing_value"]})
    assert status == 200, f"the person who pulled could not release: {status} {released!r}"
    assert _task_status(registry, pull_project, run, task) == "open", (
        "the release did not return the task to the agent"
    )


def _task_status(registry: ToolRegistry, project_id: str, run_id: str, task_id: str) -> str:
    """The task's status on the run's board, read through the gateway (board.read). The run detail
    carries no task list; the board is the contract's own read of a task's status."""
    board = _builder(registry, project_id).read_board(run_id)
    task = next((t for t in board.get("tasks", []) if t.get("task_id") == task_id), None)
    assert task is not None, f"the task {task_id} is not on the run's board"
    return str(task["status"])


# ---------------------------------------------------------------- the invariants of this module


def _module_tree() -> ast.Module:
    return ast.parse(Path(__file__).read_text(encoding="utf-8"))


def test_time_moves_only_through_the_test_service() -> None:
    """No wait path in this module sleeps in real time, and the Python test environment is never
    used (ruling 3). Time moves only through the TestService: the module calls
    unlock_time_skipping_with_sleep, and calls no sleep (bare or as an attribute, so `from time
    import sleep` counts) and no start_time_skipping or from_client (bare or as an attribute)."""
    tree = _module_tree()
    real_sleeps: list[int] = []
    engines: list[int] = []
    advances = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = None
        if isinstance(node.func, ast.Attribute):
            name = node.func.attr
        elif isinstance(node.func, ast.Name):
            name = node.func.id
        if name in FORBIDDEN_CALLS:
            real_sleeps.append(node.lineno)
        if name in FORBIDDEN_NAMES:
            engines.append(node.lineno)
        if name == "unlock_time_skipping_with_sleep":
            advances += 1
    # An import of sleep or of the environment's constructor is a use waiting to happen.
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom | ast.Import):
            for alias in node.names:
                if alias.name in FORBIDDEN_CALLS | FORBIDDEN_NAMES:
                    engines.append(node.lineno)
    assert not real_sleeps, (
        f"a real sleep at lines {real_sleeps}: time must move only via TestService"
    )
    assert not engines, f"the Python test environment is used at lines {engines} (ruling 3)"
    assert advances >= 1, "the module advances no time through the TestService"


def test_overlay_swaps_only_the_engine() -> None:
    """The overlay names only the temporal service. Its image is the test server, taken from a
    variable (compose refuses to start without it). The dev server's inherited command, user and
    volume are reset with !reset, so no dev-server flag or SQLite file survives the swap. No worker
    or demo change: the workers run the released images unchanged."""
    document = yaml.load(OVERLAY.read_text(encoding="utf-8"), Loader=_OverlayLoader)  # noqa: S506
    services = document.get("services", {})
    assert set(services) == {"temporal"}, (
        f"the overlay changes services beyond the engine: {set(services)}"
    )
    temporal = services["temporal"]
    allowed = {"image"} | OVERLAY_RESET_KEYS
    assert set(temporal) == allowed, (
        f"the overlay changes keys beyond the engine's image and its resets: {set(temporal)}"
    )
    assert temporal["image"].startswith(f"${{{ENGINE_IMAGE_VARIABLE}:?"), (
        f"the engine image is not taken from {ENGINE_IMAGE_VARIABLE} with a required marker"
    )
    for key in OVERLAY_RESET_KEYS:
        assert temporal[key] == RESET_TAG, (
            f"the inherited {key!r} of the dev server is not reset: {temporal[key]!r}"
        )
