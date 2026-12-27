"""Q506: the observability leg. FR-PLT-019, FR-ID-061; the commitments map row "logs and traces".

Three claims, read from the stack's own compose logs (scan.ComposeLogsStore, the same route the
sweeps use), for one run the drill made:

- test_every_log_line_carries_the_ids: every JSON log line the stack's own services wrote during the
  run carries company, project, run and principal. FR-PLT-019 says these MUST be carried; the
  contract does not pin the key names, so the aliases the stack may use are listed below and the
  report names the one the stack used.
- test_one_trace_spans_request_engine_activity: the request that started the run, the engine's
  workflow lines and the activity's lines share one trace id. FR-PLT-019: "traces MUST follow a
  request from the API into the work it starts".
- test_no_class_a_string_in_any_log_field: no class-A string (customer content) appears in any log
  line, in any field, raw or encoded. The strings come from the fixture artifact; the search is the
  scanner's (scan.encodings_of), not a second one.

Vacuity guards: a log with no JSON lines from the logged services fails, not passes. A run whose
trace cannot be read fails.

Run-time bindings (skip-named when absent):
- `observability.json` in the state directory: `{"run_id": "...", "logged_services": ["api",
  "worker", ...], "api_services": ["api"], "request_id": "...", "workflow_id": "..."}`. The drill
  that starts the run writes it; nothing in the tree does yet.
- `class_a.json`: `{"strings": ["..."]}`, the class-A fixture strings the seed planted (Q408/Q409).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.qa_track.adversarial import scan
from tests.qa_track.stack import driver

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
OBSERVABILITY_FILE = STATE / "observability.json"
CLASS_A_FILE = STATE / "class_a.json"
# The four ids FR-PLT-019 names, with the key aliases the stack may use. The first alias is the one
# the report expects; an alias is a stack-chosen name, not a relaxation.
REQUIRED_IDS: dict[str, tuple[str, ...]] = {
    "company": ("company", "company_id"),
    "project": ("project", "project_id"),
    "run": ("run", "run_id"),
    "principal": ("principal", "principal_id"),
}
TRACE_KEYS = ("trace_id", "traceId", "trace")
ENGINE_KEY = "workflow_id"
ACTIVITY_KEY = "activity_id"
# The compose log line prefix: "<container> | <payload>" (docker compose logs). The prefix is the
# CONTAINER name, not the service: "kroker-qa-worker-1  | {...}". _service_of maps it back.
COMPOSE_PREFIX = re.compile(r"^(?P<container>[A-Za-z0-9_.-]+)\s+\|\s?(?P<payload>.*)$")


def _service_of(container: str) -> str:
    """The service a container belongs to: docker compose names containers <project>-<service>-<n>.
    A prefix that is already a bare service name (no project, no index) is returned as it is."""
    named = re.match(rf"^{re.escape(driver.PROJECT_NAME)}-(?P<service>.+)-\d+$", container)
    if named:
        return named["service"]
    indexed = re.match(r"^(?P<service>.+)-\d+$", container)
    return indexed["service"] if indexed else container


@dataclass(frozen=True)
class LogLine:
    service: str
    text: str
    fields: dict[str, Any] | None  # None when the line is not JSON


def _json_or_skip(path: Path, unblock: str) -> dict[str, Any]:
    if not path.is_file():
        pytest.skip(f"{unblock}: {path} is absent; nothing writes it yet")
    return json.loads(path.read_text(encoding="utf-8"))


def _lines() -> list[LogLine]:
    """Every line of the stack's compose logs, with its service and its JSON fields if any."""
    try:
        logs = "".join(text for _, text in scan.ComposeLogsStore().blobs())
    except scan.StoreUnavailable as reason:
        pytest.skip(f"T115: the compose logs are unreadable: {reason}")
    parsed: list[LogLine] = []
    for raw in logs.splitlines():
        match = COMPOSE_PREFIX.match(raw)
        service, payload = (
            (_service_of(match["container"]), match["payload"]) if match else ("", raw)
        )
        fields = None
        if payload.lstrip().startswith("{"):
            try:
                loaded = json.loads(payload)
            except json.JSONDecodeError:
                loaded = None
            if isinstance(loaded, dict):
                fields = loaded
        parsed.append(LogLine(service=service, text=payload, fields=fields))
    return parsed


def _logged(lines: list[LogLine], services: list[str]) -> list[LogLine]:
    """The JSON lines of the stack's own services, the ones FR-PLT-019 binds."""
    return [line for line in lines if line.fields is not None and line.service in services]


def _value(fields: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    for alias in aliases:
        if fields.get(alias) not in (None, ""):
            return fields[alias]
    return None


@pytest.fixture(scope="module")
def observed() -> dict[str, Any]:
    return _json_or_skip(OBSERVABILITY_FILE, "T115 / T414 (the seeded run and its logs)")


@pytest.fixture(scope="module")
def stack_lines(observed: dict[str, Any]) -> list[LogLine]:
    services = observed.get("logged_services") or []
    if not services:
        pytest.skip("T115: observability.json names no logged_services")
    return _lines()


# ---------------------------------------------------------------- FR-PLT-019: the four ids


def test_every_log_line_carries_the_ids(
    observed: dict[str, Any], stack_lines: list[LogLine]
) -> None:
    """Every JSON log line of the stack's own services carries company, project, run and principal.
    A run with no JSON lines fails: no structured log is not a pass."""
    logged = _logged(stack_lines, observed["logged_services"])
    assert logged, "the stack's services wrote no JSON log lines during the run (vacuous)"
    # Per service, not in total: one service's silence must not hide behind another's JSON.
    silent = [
        service
        for service in observed["logged_services"]
        if not any(line.service == service for line in logged)
    ]
    assert not silent, f"these services wrote no JSON log line during the run: {silent}"
    missing: list[str] = []
    for line in logged:
        absent = [
            name
            for name, aliases in REQUIRED_IDS.items()
            if _value(line.fields or {}, aliases) is None
        ]
        if absent:
            missing.append(f"{line.service}: missing {absent}: {line.text[:120]}")
    assert not missing, f"{len(missing)} JSON log line(s) lack a required id:\n" + "\n".join(
        missing[:8]
    )
    run_ids = {str(_value(line.fields or {}, REQUIRED_IDS["run"])) for line in logged}
    run_under_test = observed.get("run_id")
    assert run_under_test, "observability.json names no run_id"
    assert run_under_test in run_ids, "no logged line names the run under test"


# ---------------------------------------------------------------- FR-PLT-019: one trace


def test_one_trace_spans_request_engine_activity(
    observed: dict[str, Any], stack_lines: list[LogLine]
) -> None:
    """The run's request, engine and activity lines share one trace id: a request from the API
    traces into the workflow it started and into the activities that workflow ran."""
    logged = _logged(stack_lines, observed["logged_services"])
    run_lines = [
        line
        for line in logged
        if str(_value(line.fields or {}, REQUIRED_IDS["run"])) == observed["run_id"]
    ]
    api_services = set(observed.get("api_services") or [])
    if not api_services:
        pytest.skip("T115: observability.json names no api_services")
    request_traces = {
        _value(line.fields or {}, TRACE_KEYS) for line in run_lines if line.service in api_services
    }
    engine_traces = {
        _value(line.fields or {}, TRACE_KEYS)
        for line in run_lines
        if (line.fields or {}).get(ENGINE_KEY) is not None
    }
    activity_traces = {
        _value(line.fields or {}, TRACE_KEYS)
        for line in run_lines
        if (line.fields or {}).get(ACTIVITY_KEY) is not None
    }
    for kind, traces in (
        ("request", request_traces),
        ("engine", engine_traces),
        ("activity", activity_traces),
    ):
        assert traces - {None}, f"no {kind} line of the run carries a trace id"
    shared = (request_traces & engine_traces & activity_traces) - {None}
    assert shared, (
        f"no one trace id spans request {sorted(map(str, request_traces))}, engine "
        f"{sorted(map(str, engine_traces))} and activity {sorted(map(str, activity_traces))}"
    )


# ---------------------------------------------------------------- no class-A string in a log


def test_no_class_a_string_in_any_log_field(stack_lines: list[LogLine]) -> None:
    """No class-A string appears in any log line, raw or in a base64 or hex encoding of it. The
    search covers every line, not only JSON lines: a leak in plain text is still a leak."""
    strings = (
        _json_or_skip(CLASS_A_FILE, "Q408 / Q409 (the class-A fixture strings)").get("strings")
        or []
    )
    if not strings:
        pytest.skip("Q408 / Q409: class_a.json names no strings")
    # Vacuity guard: a search of no log lines finds nothing and would pass. No lines is a failure.
    assert stack_lines, "the compose logs hold no lines to search (vacuous)"
    hits: list[str] = []
    for line in stack_lines:
        for planted in strings:
            for encoding, needle in scan.encodings_of(planted).items():
                if needle in line.text:
                    hits.append(f"{line.service} {encoding}: {line.text[:120]}")
    assert not hits, f"{len(hits)} log line(s) carry a class-A string:\n" + "\n".join(hits[:8])
