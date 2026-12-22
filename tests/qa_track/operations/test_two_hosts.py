"""Q504: the two-host leg. NFR-P7-02 (SC-007); FR-PLT-021, FR-PLT-026, FR-PLT-033.

Three scenario-named tests, each bound to its spec row (spec-platform.md, AS-PLT-02 to 04; the
scenario map keys on these names):

- test_as_plt_02: a code task on sandbox host A; host A is lost; the task resumes on host B from its
  last checkpoint (branch and session snapshot) and the run completes.
- test_as_plt_03: five runs start together on the two hosts; all five complete, spread across both.
- test_as_plt_04: a run restarted under the same id leaves no stale work branch from the earlier
  attempt.

Topology: the second sandbox host is the Docker context `kroker-qa-b` (ruling 5: the owner
provisions it). driver.topology_blocker("two-host") names it when absent, and each test skips with
that name. Nothing here starts a second stack by itself.

Run-time bindings (each skip-named when absent):
- `two_hosts.json` in the state directory, written by the two-host overlay drill (T217). Shape:
  {
    "namespace": "default",
    "hosts": {"a": "<worker hostname on host A>", "b": "<worker hostname on host B>"},
    "start": {"argv": [...], "workflow_line": "workflow "},
    "code_run": {"argv": [...], "workflow_line": "workflow ",
                 "code_activity": "run_coding_task", "checkpoint_activity": "checkpoint_round"},
    "lose_host_a": {"argv": [...]},
    "restart": {"argv": [...with {workflow_id}]},
    "interrupt": {"argv": [...with {workflow_id}]},
    "branch_list": {"argv": [...with {workflow_id}]},
    "project_id": "prj_..."
  }
  Each argv is a command that runs the named action. The test substitutes {workflow_id} in place;
  it invents no command of its own.
- The worker identity in history is `<pid>@<hostname>`; the hostname part must match `hosts`. The
  overlay must pin each worker's hostname (T217), or the identity is a container id.

History is read with `temporal workflow show --output json` through compose exec, the same route as
test_kill_container.py. Its event layout is assumed (ACTIVITY_TASK_STARTED carries scheduledEventId
and identity), not verified against the pinned Temporal image.
"""

from __future__ import annotations

import json
import subprocess
import time
import uuid
from collections.abc import Iterable
from typing import Any

import pytest

from tests.qa_track.stack import driver, seed

pytestmark = pytest.mark.qa_stack

TWO_HOSTS_FILE = driver.STATE_DIR / "two_hosts.json"
TEMPORAL_SERVICE = "temporal"
COMMAND_TIMEOUT_SECONDS = 600
RUN_TIMEOUT_SECONDS = 1800
CHECKPOINT_TIMEOUT_SECONDS = 900
POLL_SECONDS = 5
TERMINAL_EVENTS = (
    "WORKFLOW_EXECUTION_COMPLETED",
    "WORKFLOW_EXECUTION_FAILED",
    "WORKFLOW_EXECUTION_CANCELED",
    "WORKFLOW_EXECUTION_TERMINATED",
    "WORKFLOW_EXECUTION_TIMED_OUT",
)
TERMINAL_OUTCOMES = frozenset({"completed", "failed", "rejected"})
FIVE_RUNS = 5


# ---------------------------------------------------------------- artifacts and the people


@pytest.fixture(scope="module")
def two_hosts() -> dict[str, Any]:
    """The two-host artifact. Skips by name when the overlay drill (T217) has not written it, and
    when Docker context kroker-qa-b is absent (ruling 5)."""
    blocker = driver.topology_blocker("two-host")
    if blocker is not None:
        pytest.skip(blocker.message)
    try:
        config = seed.read_json(TWO_HOSTS_FILE, unblock="T217", what=TWO_HOSTS_FILE.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))
    for key in ("namespace", "hosts"):
        if not config.get(key):
            pytest.skip(f"T217: {TWO_HOSTS_FILE.name} names no {key!r}")
    hosts = config["hosts"]
    if not (hosts.get("a") and hosts.get("b")) or hosts["a"] == hosts["b"]:
        pytest.skip("T217: two_hosts.json must name two distinct hostnames, a and b")
    return config


def _spec(config: dict[str, Any], name: str) -> dict[str, Any]:
    spec = config.get(name)
    if not isinstance(spec, dict) or not spec.get("argv"):
        pytest.skip(f"T217: two_hosts.json names no argv for {name!r}")
    return spec


# ---------------------------------------------------------------- running and reading runs


def _compose(
    *args: str, timeout: int = COMMAND_TIMEOUT_SECONDS
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - argv is built from constants
        ["docker", "compose", "-p", driver.PROJECT_NAME, *args],
        cwd=driver.REPO_ROOT,
        env=driver.compose_environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _run_action(
    argv: Iterable[str], *, workflow_id: str | None = None, timeout: int = COMMAND_TIMEOUT_SECONDS
) -> subprocess.CompletedProcess[str]:
    """Runs one action from the artifact. {workflow_id} is substituted; nothing else is."""
    parts = [str(part).replace("{workflow_id}", workflow_id or "") for part in argv]
    return subprocess.run(  # noqa: S603 - argv comes from the overlay drill's artifact
        parts,
        cwd=driver.REPO_ROOT,
        env=driver.compose_environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _start(config: dict[str, Any], spec: dict[str, Any], workflow_id: str | None = None) -> str:
    """Starts a run through the artifact's argv and returns its workflow id from the start line."""
    started = _run_action(spec["argv"], workflow_id=workflow_id)
    assert started.returncode == 0, f"the run did not start: {started.stderr[-400:]}"
    prefix = spec.get("workflow_line", "workflow ")
    for line in started.stdout.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    pytest.fail(f"the run printed no {prefix.strip()!r} line naming its workflow")


def _history(workflow_id: str, namespace: str) -> list[dict[str, Any]] | None:
    """The workflow's history events, or None while the engine cannot answer (restart in flight)."""
    shown = _compose(
        "exec",
        "-T",
        TEMPORAL_SERVICE,
        "temporal",
        "workflow",
        "show",
        "--workflow-id",
        workflow_id,
        "--namespace",
        namespace,
        "--output",
        "json",
    )
    if shown.returncode != 0:
        return None
    try:
        document = json.loads(shown.stdout)
    except ValueError:
        return None
    events = document.get("events") if isinstance(document, dict) else None
    return events if isinstance(events, list) else None


def _event_type(event: dict[str, Any]) -> str:
    return str(event.get("eventType", ""))


def _terminal(events: list[dict[str, Any]] | None) -> str | None:
    for event in events or []:
        if _event_type(event) in TERMINAL_EVENTS:
            return _event_type(event)
    return None


def _await_terminal(
    config: dict[str, Any], workflow_id: str, timeout: int = RUN_TIMEOUT_SECONDS
) -> str:
    """Polls the history until a terminal event; returns that event's type."""
    deadline = time.monotonic() + timeout
    while True:
        found = _terminal(_history(workflow_id, config["namespace"]))
        if found is not None:
            return found
        if time.monotonic() >= deadline:
            pytest.fail(f"run {workflow_id} had no terminal event after {timeout}s")
        time.sleep(POLL_SECONDS)


def _hostname_of(identity: Any) -> str | None:
    """`<pid>@<hostname>` -> `<hostname>`; anything else is None."""
    if not isinstance(identity, str) or "@" not in identity:
        return None
    return identity.rsplit("@", 1)[1]


def _activity_starts(events: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """(activity name, worker hostname) for every activity start, in history order. An activity's
    name comes from the ACTIVITY_TASK_SCHEDULED event its start refers to."""
    names: dict[int, str] = {}
    starts: list[tuple[str, str]] = []
    for event in events:
        kind = _event_type(event)
        if kind == "ACTIVITY_TASK_SCHEDULED":
            attributes = event.get("activityTaskScheduledEventAttributes") or {}
            names[int(event["eventId"])] = str(
                (attributes.get("activityType") or {}).get("name", "")
            )
        elif kind == "ACTIVITY_TASK_STARTED":
            attributes = event.get("activityTaskStartedEventAttributes") or {}
            host = _hostname_of(attributes.get("identity"))
            name = names.get(int(attributes.get("scheduledEventId", -1)))
            if name is not None and host is not None:
                starts.append((name, host))
    return starts


def _hosts_in(events: list[dict[str, Any]]) -> set[str]:
    """Every worker hostname that ran an activity in the history. Only activity starts carry a
    worker's identity; a workflow's start or a signal carries the client's, not a worker's."""
    return {host for _, host in _activity_starts(events)}


def _activity_facts(events: list[dict[str, Any]]) -> list[tuple[int, str, str, str | None, int]]:
    """(position, kind, activity name, worker hostname, scheduled id) in history order, for each
    activity start ("started"), completion ("completed") and timeout or failure ("lost")."""
    names: dict[int, str] = {}
    facts: list[tuple[int, str, str, str | None, int]] = []
    for position, event in enumerate(events):
        kind = _event_type(event)
        if kind == "ACTIVITY_TASK_SCHEDULED":
            attributes = event.get("activityTaskScheduledEventAttributes") or {}
            names[int(event["eventId"])] = str(
                (attributes.get("activityType") or {}).get("name", "")
            )
        elif kind == "ACTIVITY_TASK_STARTED":
            attributes = event.get("activityTaskStartedEventAttributes") or {}
            scheduled = int(attributes.get("scheduledEventId", -1))
            facts.append(
                (
                    position,
                    "started",
                    names.get(scheduled, ""),
                    _hostname_of(attributes.get("identity")),
                    scheduled,
                )
            )
        elif kind == "ACTIVITY_TASK_COMPLETED":
            attributes = event.get("activityTaskCompletedEventAttributes") or {}
            scheduled = int(attributes.get("scheduledEventId", -1))
            facts.append((position, "completed", names.get(scheduled, ""), None, scheduled))
        elif kind in ("ACTIVITY_TASK_TIMED_OUT", "ACTIVITY_TASK_FAILED"):
            attributes = (
                event.get("activityTaskTimedOutEventAttributes")
                or event.get("activityTaskFailedEventAttributes")
                or {}
            )
            scheduled = int(attributes.get("scheduledEventId", -1))
            facts.append((position, "lost", names.get(scheduled, ""), None, scheduled))
    return facts


def _first_event(events: list[dict[str, Any]], kind: str) -> dict[str, Any] | None:
    return next((event for event in events if _event_type(event) == kind), None)


def _first_event_any(events: list[dict[str, Any]], kinds: tuple[str, ...]) -> dict[str, Any] | None:
    return next((event for event in events if _event_type(event) in kinds), None)


def _when(event: dict[str, Any] | None) -> str | None:
    """The event's eventTime, as the history gives it (ISO 8601, UTC), or None."""
    value = (event or {}).get("eventTime")
    return str(value) if value else None


def _await_activity(
    config: dict[str, Any], workflow_id: str, name: str, host: str | None = None
) -> None:
    """Polls until the named activity has started (on `host`, when given)."""
    deadline = time.monotonic() + CHECKPOINT_TIMEOUT_SECONDS
    while True:
        events = _history(workflow_id, config["namespace"]) or []
        starts = _activity_starts(events)
        if any(started == name and (host is None or where == host) for started, where in starts):
            return
        if time.monotonic() >= deadline:
            pytest.fail(f"{name!r} never started on {host or 'any host'} in {workflow_id}")
        time.sleep(POLL_SECONDS)


def _branches(config: dict[str, Any], workflow_id: str) -> list[str]:
    """The run's branches named by the artifact's branch_list action, keyed on the workflow id. Each
    output line ends with a ref; refs/heads/ is stripped."""
    spec = _spec(config, "branch_list")
    listed = _run_action(spec["argv"], workflow_id=workflow_id, timeout=120)
    assert listed.returncode == 0, f"listing branches failed: {listed.stderr[-300:]}"
    names: list[str] = []
    for line in listed.stdout.splitlines():
        tokens = line.split()
        if not tokens:
            continue
        ref = tokens[-1].removeprefix("refs/heads/")
        if workflow_id in ref:
            names.append(ref)
    return sorted(set(names))


# ---------------------------------------------------------------- AS-PLT-02: host loss


def test_as_plt_02(two_hosts: dict[str, Any]) -> None:  # clause: AS-PLT-02
    """AS-PLT-02: a code task on host A; host A is lost after its checkpoint; the task resumes on
    host B from that checkpoint and the run completes. The coding activity's first start is on A,
    its last start is on B, and the checkpoint completed before the loss."""
    spec = _spec(two_hosts, "code_run")
    host_a, host_b = two_hosts["hosts"]["a"], two_hosts["hosts"]["b"]
    code_activity = spec.get("code_activity", "run_coding_task")
    checkpoint_activity = spec.get("checkpoint_activity", "checkpoint_round")

    workflow_id = _start(two_hosts, spec)
    _await_activity(two_hosts, workflow_id, checkpoint_activity, host_a)
    _await_activity(two_hosts, workflow_id, code_activity, host_a)

    lost = _run_action(_spec(two_hosts, "lose_host_a")["argv"], timeout=COMMAND_TIMEOUT_SECONDS)
    assert lost.returncode == 0, f"losing host A failed: {lost.stderr[-300:]}"

    assert _await_terminal(two_hosts, workflow_id) == "WORKFLOW_EXECUTION_COMPLETED", (
        "the run did not complete after host A was lost"
    )
    events = _history(workflow_id, two_hosts["namespace"]) or []
    starts = [where for name, where in _activity_starts(events) if name == code_activity]
    assert host_a in starts and starts and starts[-1] == host_b, (
        f"the coding task did not resume on host B: its starts ran on {starts}"
    )
    facts = _activity_facts(events)
    first_b = next(
        (
            pos
            for pos, kind, name, host, _ in facts
            if kind == "started" and name == code_activity and host == host_b
        ),
        None,
    )
    assert first_b is not None, "no coding activity started on host B"
    a_attempts = {
        scheduled
        for pos, kind, name, host, scheduled in facts
        if kind == "started" and name == code_activity and host == host_a and pos < first_b
    }
    assert a_attempts, "no coding activity attempt started on host A before the resume"
    completed_on_a = [
        pos for pos, kind, _, _, sid in facts if kind == "completed" and sid in a_attempts
    ]
    lost_on_a = [pos for pos, kind, _, _, sid in facts if kind == "lost" and sid in a_attempts]
    assert not completed_on_a, (
        "the coding attempt on host A completed: a graceful stop, not the loss this test binds"
    )
    assert lost_on_a and lost_on_a[0] < first_b, (
        "host A's coding attempt shows no timeout or failure before the resume: its loss is not "
        "in the history"
    )
    checkpoint_done = [
        pos
        for pos, kind, name, _, _ in facts
        if kind == "completed" and name == checkpoint_activity
    ]
    assert checkpoint_done and checkpoint_done[-1] < first_b, (
        "no checkpoint completed before the resume on host B: there was nothing to resume from"
    )


# ---------------------------------------------------------------- AS-PLT-03: five runs, two hosts


def test_as_plt_03(two_hosts: dict[str, Any]) -> None:  # clause: AS-PLT-03
    """AS-PLT-03: five runs start together; all five complete; their histories show workers on both
    hosts (the set of hosts across the five covers both, so one idle host fails the test)."""
    spec = _spec(two_hosts, "start")
    host_a, host_b = two_hosts["hosts"]["a"], two_hosts["hosts"]["b"]
    workflow_ids = [_start(two_hosts, spec) for _ in range(FIVE_RUNS)]
    assert len(set(workflow_ids)) == FIVE_RUNS, "the five runs did not get five distinct ids"

    outcomes = {wid: _await_terminal(two_hosts, wid) for wid in workflow_ids}
    not_completed = {
        wid: kind for wid, kind in outcomes.items() if kind != "WORKFLOW_EXECUTION_COMPLETED"
    }
    assert not not_completed, f"runs did not all complete: {not_completed}"

    histories = {wid: _history(wid, two_hosts["namespace"]) or [] for wid in workflow_ids}
    started_at = [
        _when(_first_event(events, "WORKFLOW_EXECUTION_STARTED")) for events in histories.values()
    ]
    closed_at = [_when(_first_event_any(events, TERMINAL_EVENTS)) for events in histories.values()]
    started = [t for t in started_at if t]
    closed = [t for t in closed_at if t]
    assert len(started) == len(started_at) and len(closed) == len(closed_at), (
        "the histories carry no event times to show overlap"
    )
    assert max(started) < min(closed), (
        "the five runs did not start together: one closed before another had started"
    )
    seen: set[str] = set()
    for wid in workflow_ids:
        seen |= _hosts_in(histories[wid])
    assert {host_a, host_b} <= seen, (
        f"the five runs ran on {sorted(seen)}; both {host_a!r} and {host_b!r} must carry work"
    )


# ---------------------------------------------------------- AS-PLT-04: restart, no stale branch


def test_as_plt_04(two_hosts: dict[str, Any]) -> None:  # clause: AS-PLT-04
    """AS-PLT-04: a run is interrupted, then restarted under the same id, and completes.

    Before the restart at least one branch exists for that id (vacuity guard). After it, every
    branch for the id is named in the final attempt's history; a branch the final attempt does not
    reference is stale.
    """
    workflow_id = f"qa-restart-{uuid.uuid4()}"
    spec = _spec(two_hosts, "restart")
    namespace = two_hosts["namespace"]

    _start(two_hosts, spec, workflow_id=workflow_id)
    # Wait for the first attempt to leave at least one branch behind: without one, nothing can go
    # stale and the test would pass vacuously.
    deadline = time.monotonic() + CHECKPOINT_TIMEOUT_SECONDS
    before = _branches(two_hosts, workflow_id)
    while not before and time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        before = _branches(two_hosts, workflow_id)
    assert before, (
        "no branch exists for the run before the restart: nothing could go stale (vacuous)"
    )

    stopped = _run_action(_spec(two_hosts, "interrupt")["argv"], workflow_id=workflow_id)
    assert stopped.returncode == 0, f"interrupting the run failed: {stopped.stderr[-300:]}"
    interrupted = _await_terminal(two_hosts, workflow_id)
    assert interrupted != "WORKFLOW_EXECUTION_COMPLETED", (
        "the interrupted run had already completed"
    )

    _start(two_hosts, spec, workflow_id=workflow_id)
    assert _await_terminal(two_hosts, workflow_id) == "WORKFLOW_EXECUTION_COMPLETED", (
        "the run restarted under the same id did not complete"
    )

    final = _strings(_history(workflow_id, namespace) or [])
    after = _branches(two_hosts, workflow_id)
    assert after, "no branch is listed after the restart (vacuous: nothing to check)"
    stale = [name for name in after if name not in final]
    assert not stale, f"stale branches from the earlier attempt remain: {stale}"


def _strings(node: Any) -> set[str]:
    """Every string value in a JSON document. A branch is referenced only when a value equals its
    name exactly; a substring of a longer name is not a reference."""
    if isinstance(node, str):
        return {node}
    if isinstance(node, dict):
        return set().union(*(_strings(value) for value in node.values())) if node else set()
    if isinstance(node, list):
        return set().union(*(_strings(value) for value in node)) if node else set()
    return set()
