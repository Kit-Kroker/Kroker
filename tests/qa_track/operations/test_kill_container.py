"""Q503: kill each service mid-run and restart it; the storage posture. AS-PLT-01, AS-PLT-06; T118.

- test_as_plt_01: for each service of the stack, a token-free run is started, the service is killed
  mid-run (SIGKILL) and started again, and the run completes. Its history holds the same activity
  sequence as an uninterrupted reference run on the same fixtures: no step missing, none doubled.
- test_as_plt_06: the storage posture. No service mounts a local path as a store (the resolved
  compose config holds volumes only), and no running container holds a SQLite file.

The service list is the default `docker compose -p kroker-qa config --services` (services without
a profile). It is read statically from docker-compose.yml at collection, so collection needs no
Docker; test_as_plt_01 then checks that the live `config --services` matches it, so a profile added
later cannot silently drop a service from the drill.

The token-free run and the reference run are artifacts from `operations.json` (T116's drill). Each
names the argv that starts the run and prints its Temporal workflow id on a `workflow ` line:

    {
      "namespace": "default",
      "token_free_run": {"argv": [...], "workflow_line": "workflow "},
      "reference_run":  {"argv": [...], "workflow_line": "workflow "}
    }

The history is read with the same `temporal workflow show` route scan.py uses (compose exec into
the temporal service). Its JSON event layout is assumed (eventType, activityTaskScheduledEvent
Attributes.activityType.name): flagged for T116 to confirm on the pinned image.

Skip-named tasks: T116 (the drill and its artifact), T118 (the stack's services and profiles).
"""

from __future__ import annotations

import json
import subprocess
import time
from typing import Any

import pytest
import yaml

from tests.qa_track.stack import driver, seed

pytestmark = pytest.mark.qa_stack

REPO = driver.REPO_ROOT
COMPOSE_FILE = REPO / "docker-compose.yml"
OPERATIONS_FILE = driver.STATE_DIR / "operations.json"
TEMPORAL_SERVICE = "temporal"
COMMAND_TIMEOUT_SECONDS = 600
RUN_TIMEOUT_SECONDS = 900
POLL_SECONDS = 2
TERMINAL_EVENTS = (
    "WORKFLOW_EXECUTION_COMPLETED",
    "WORKFLOW_EXECUTION_FAILED",
    "WORKFLOW_EXECUTION_CANCELED",
    "WORKFLOW_EXECUTION_TERMINATED",
    "WORKFLOW_EXECUTION_TIMED_OUT",
)
SQLITE_SCAN = (
    "find / \\( -path /proc -o -path /sys -o -path /dev \\) -prune -o -type f "
    "\\( -name '*.sqlite' -o -name '*.sqlite3' -o -name '*.db' "
    "-o -name '*.db-wal' \\) 2>/dev/null | while read -r f; do "
    'if head -c 16 "$f" 2>/dev/null | grep -q \'^SQLite format 3\'; then echo "$f"; fi; done'
)


# ---------------------------------------------------------------- the service list


def _static_services() -> list[str]:
    """Services with no profile: what `config --services` lists by default. Read at collection."""
    if not COMPOSE_FILE.is_file():
        return []
    document = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8")) or {}
    services = document.get("services") or {}
    return sorted(name for name, spec in services.items() if not (spec or {}).get("profiles"))


def _compose(
    *args: str, timeout: int = COMMAND_TIMEOUT_SECONDS
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "compose", "-p", driver.PROJECT_NAME, *args],
        cwd=REPO,
        env=driver.compose_environment(),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _runtime_services() -> list[str]:
    listed = _compose("config", "--services")
    if listed.returncode != 0:
        pytest.skip(
            f"T118: docker compose config --services failed: {listed.stderr.strip()[-200:]}"
        )
    return sorted(line.strip() for line in listed.stdout.splitlines() if line.strip())


# ---------------------------------------------------------------- artifacts


@pytest.fixture(scope="module")
def ops() -> dict[str, Any]:
    try:
        return seed.read_json(OPERATIONS_FILE, unblock="T116", what=OPERATIONS_FILE.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _run_spec(ops: dict[str, Any], name: str) -> dict[str, Any]:
    spec = ops.get(name)
    if not isinstance(spec, dict) or not spec.get("argv"):
        pytest.skip(f"T116: operations.json names no argv for {name!r}")
    return spec


def _start_run(spec: dict[str, Any]) -> str:
    started = subprocess.run(
        list(spec["argv"]),
        cwd=REPO,
        env=driver.compose_environment(),
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )
    assert started.returncode == 0, f"the run did not start: {started.stderr[-400:]}"
    prefix = spec.get("workflow_line", "workflow ")
    for line in started.stdout.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    pytest.fail(f"the run printed no {prefix.strip()!r} line naming its workflow")


# ---------------------------------------------------------------- the history


def _history(workflow_id: str, namespace: str) -> list[dict[str, Any]] | None:
    """The workflow's history events, or None while the history cannot be read (a service down)."""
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
        timeout=COMMAND_TIMEOUT_SECONDS,
    )
    if shown.returncode != 0:
        return None
    try:
        parsed = json.loads(shown.stdout or "{}")
    except json.JSONDecodeError:
        return None  # a half-written answer while a service restarts: not yet, so poll again
    events = parsed.get("events", []) if isinstance(parsed, dict) else parsed
    return list(events)


def _activity_names(events: list[dict[str, Any]]) -> list[str]:
    names = []
    for event in events:
        if "ACTIVITY_TASK_SCHEDULED" in str(event.get("eventType", "")):
            attributes = event.get("activityTaskScheduledEventAttributes", {})
            names.append(str(attributes.get("activityType", {}).get("name", "?")))
    return names


def _is_terminal(events: list[dict[str, Any]]) -> bool:
    return any(
        any(t in str(event.get("eventType", "")) for t in TERMINAL_EVENTS) for event in events
    )


def _completed(events: list[dict[str, Any]]) -> bool:
    return any("WORKFLOW_EXECUTION_COMPLETED" in str(e.get("eventType", "")) for e in events)


def _await(predicate: Any, what: str) -> None:
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    while not predicate():
        if time.monotonic() >= deadline:
            pytest.fail(f"{what} did not happen within {RUN_TIMEOUT_SECONDS}s")
        time.sleep(POLL_SECONDS)


# ---------------------------------------------------------------- AS-PLT-01


def _reference_sequence(ops: dict[str, Any]) -> list[str]:
    spec = _run_spec(ops, "reference_run")
    workflow_id = _start_run(spec)
    namespace = str(ops.get("namespace", "default"))
    holder: dict[str, Any] = {}

    def finished() -> bool:
        events = _history(workflow_id, namespace)
        if events is not None and _is_terminal(events):
            holder["events"] = events
            return True
        return False

    _await(finished, f"the reference run {workflow_id}")
    assert _completed(holder["events"]), "the reference run did not complete"
    _steps_ok(holder["events"], "the reference run")
    return _activity_names(holder["events"])


def _steps_ok(events: list[dict[str, Any]], what: str) -> None:
    """Every scheduled activity completed exactly once, and none failed or timed out. A doubled step
    shows as more completions than schedules; a lost step as fewer; an attempt that failed as a
    failure event."""
    scheduled = len(_activity_names(events))
    completed = sum("ACTIVITY_TASK_COMPLETED" in str(e.get("eventType", "")) for e in events)
    failed = [
        str(e.get("eventType"))
        for e in events
        if any(t in str(e.get("eventType", "")) for t in ("ACTIVITY_TASK_FAILED", "TIMED_OUT"))
    ]
    assert not failed, f"{what} had failed or timed-out activity events: {failed}"
    assert completed == scheduled, (
        f"{what}: {scheduled} activities scheduled, {completed} completed (a step lost or doubled)"
    )


def _killed_sequence(ops: dict[str, Any], service: str) -> list[str]:
    """Starts a token-free run, kills `service` mid-run, starts it again, and returns the completed
    run's activity sequence."""
    namespace = str(ops.get("namespace", "default"))
    workflow_id = _start_run(_run_spec(ops, "token_free_run"))

    def mid_run() -> bool:
        events = _history(workflow_id, namespace)
        return events is not None and bool(_activity_names(events)) and not _is_terminal(events)

    _await(mid_run, f"the token-free run {workflow_id} to start its activities")
    at_kill = _history(workflow_id, namespace)
    assert at_kill is not None and not _is_terminal(at_kill), (
        f"the run {workflow_id} had already finished before {service} was killed: not mid-run"
    )

    killed = _compose("kill", "-s", "SIGKILL", service)
    assert killed.returncode == 0, f"killing {service} failed: {killed.stderr[-300:]}"
    restarted = _compose("start", service)
    assert restarted.returncode == 0, f"restarting {service} failed: {restarted.stderr[-300:]}"

    holder: dict[str, Any] = {}

    def done() -> bool:
        events = _history(workflow_id, namespace)
        if events is not None and _is_terminal(events):
            holder["events"] = events
            return True
        return False

    _await(done, f"the run {workflow_id} to finish after {service} was restarted")
    assert _completed(holder["events"]), f"the run did not complete after {service} was killed"
    _steps_ok(holder["events"], f"the run after {service} was killed")
    return _activity_names(holder["events"])


def test_as_plt_01(ops: dict[str, Any]) -> None:  # clause: AS-PLT-01
    """AS-PLT-01: killing any one service mid-run and restarting it still completes the run, with
    the same activity sequence as an uninterrupted reference run on the same fixtures."""
    services = _runtime_services()
    assert services == _static_services(), (
        f"the live services {services} differ from docker-compose.yml's {_static_services()}"
    )
    reference = _reference_sequence(ops)
    for service in services:
        sequence = _killed_sequence(ops, service)
        assert sequence == reference, (
            f"killing {service} changed the activity sequence: {sequence} != reference {reference}"
        )


# ---------------------------------------------------------------- AS-PLT-06


def _resolved_config() -> dict[str, Any]:
    resolved = _compose("config", "--format", "json")
    assert resolved.returncode == 0, f"docker compose config failed: {resolved.stderr[-300:]}"
    return json.loads(resolved.stdout)


def _local_path_mounts(config: dict[str, Any]) -> list[str]:
    """Every mount that is not a named volume: a bind mount is a local path used as a store."""
    found = []
    for name, spec in (config.get("services") or {}).items():
        for mount in spec.get("volumes") or []:
            if mount.get("type") != "volume":
                found.append(
                    f"{name}: {mount.get('type')} {mount.get('source')} -> {mount.get('target')}"
                )
    return found


def _sqlite_files(service: str) -> list[str]:
    """The SQLite files a running service's container holds, by name and by the SQLite header."""
    running = _compose("ps", "-q", service)
    assert running.stdout.strip(), (
        f"{service} is not running, so its storage was not read: the posture is not proven for it"
    )
    found = _compose("exec", "-T", service, "sh", "-c", SQLITE_SCAN)
    assert found.returncode in (0, 1), f"the SQLite scan of {service} failed: {found.stderr[-300:]}"
    return [line.strip() for line in found.stdout.splitlines() if line.strip()]


def test_as_plt_06(ops: dict[str, Any]) -> None:  # clause: AS-PLT-06
    """AS-PLT-06: no service mounts a local path as a store, and no running container holds a
    SQLite file. The mount check reads the resolved config, so an env-driven bind mount counts."""
    mounts = _local_path_mounts(_resolved_config())
    assert not mounts, f"a service mounts a local path as a store: {mounts}"
    sqlite: dict[str, list[str]] = {}
    for service in _runtime_services():
        found = _sqlite_files(service)
        if found:
            sqlite[service] = found
    assert not sqlite, f"a container holds a SQLite file: {sqlite}"
