"""Q508: the timing runs, API side. NFR-P7-15, NFR-P7-03, SC-004; AS-RT-01, AS-RT-02 (API halves).

Latency budgets are measured on the stack at the exit fixture's scale. Ruling 6: the scale is
data-driven: it is the scale Q601-Q604 leave behind (`exit-scale.json`), and no number in the spec
sets it, so the timing runs wait for that scale and refuse to measure a smaller one.

- test_list_and_detail_reads_p95_under_500ms: for every control-plane GET list and detail operation,
  200 calls, p95 under 500 ms (NFR-P7-15). A list has no required parameter; a detail has one path
  id. A GET that needs a required query parameter the artifact does not supply is named and left
  out (the exemption is stated, not silent). A detail whose id the artifact does not supply FAILS:
  it is never dropped quietly. A call that does not answer 200 fails the operation.
- test_starting_work_is_acknowledged_under_1s_at_p95: 50 work_startRun calls, p95 acknowledgement
  under 1 s (NFR-P7-15). Each start carries its own Idempotency-Key.
- The browser halves of AS-RT-01 (a run Pat starts appears in Tess's Work within 2 s, p95 over 40
  trials) and AS-RT-02 (a dropped stream while a decision closes leaves no stale Inbox item, no lost
  or doubled update) are in qa/e2e/specs/stack/realtime.pw.ts.

The p95 is nearest-rank: the value at index ceil(0.95 * n) - 1 of the sorted samples.

Run-time bindings (skip-named when absent):
- `exit-scale.json` (Q601-Q604): the run, decision and task counts the exit fixture leaves.
- `timing.json`: `{"detail_ids": {"run_id": "...", ...}, "query": {"/metrics/kpis": {"project":
  "prj_...", "period": "..."}}, "start_body": {...}, "scale_floor": {...}}`. `detail_ids` maps each
  path parameter to an id that exists on the stack; `query` supplies the required query parameters
  of the operations that need them; `start_body` is the work_startRun body for a cheap run;
  `scale_floor` is the minimum counts the timing run needs.
- principals.json (Q401): Dana's bearer, who starts the work.
- The control-plane contract, bundled from api/control-plane (scripts.contracts.bundle).
"""

from __future__ import annotations

import math
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for
from tests.qa_track.stack import api, driver, seed

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
EXIT_SCALE_FILE = STATE / "exit-scale.json"
TIMING_FILE = STATE / "timing.json"
PRINCIPALS_FILE = STATE / "principals.json"
LIST_DETAIL_BUDGET_SECONDS = 0.5
START_BUDGET_SECONDS = 1.0
CALLS_PER_OPERATION = 200
STARTS = 50
PERCENTILE = 0.95
DANA = "dana"
START_PATH = "/runs"
START_OPERATION = "work_startRun"
PATH_PARAMETER = "{"
# The reasons an operation is left out. Only these two are exemptions; a missing id is a failure.
EXEMPT_QUERY = "needs a required query parameter the timing artifact does not supply"
EXEMPT_TWO_IDS = "takes two path parameters: neither a list nor a detail"


def p95(samples: list[float]) -> float:
    """The nearest-rank 95th percentile of `samples` (the value at ceil(0.95 * n) - 1, sorted)."""
    if not samples:
        raise ValueError("p95 of no samples")
    ordered = sorted(samples)
    rank = math.ceil(PERCENTILE * len(ordered)) - 1
    return ordered[rank]


def _json_or_skip(path: Path, unblock: str) -> Any:
    try:
        return seed.read_json(path, unblock=unblock, what=path.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


def _dana() -> api.Client:
    principals = _json_or_skip(PRINCIPALS_FILE, "T410 / Q401")
    return api.Client(_origin(), bearer=principals[DANA]["token"])


def _timing() -> dict[str, Any]:
    timing = _json_or_skip(TIMING_FILE, "T502 / T504 (the timing drill's artifact)")
    for key in ("detail_ids", "start_body", "scale_floor"):
        if not timing.get(key):
            pytest.skip(f"T502 / T504: {TIMING_FILE} names no {key!r}")
    return timing


@pytest.fixture(scope="module")
def scaled() -> None:
    """Ruling 6: the timing waits for the exit fixture's scale (Q601-Q604), and refuses a smaller
    one. The floor is read from timing.json; see the report's open item on where it should come
    from."""
    scale = _json_or_skip(EXIT_SCALE_FILE, "Q601-Q604 (the exit fixture's scale)")
    floor = _timing()["scale_floor"]
    for key, minimum in floor.items():
        measured = int(scale.get(key, 0))
        if measured < int(minimum):
            pytest.skip(
                f"Q601-Q604: the exit scale has {key}={measured}, under the floor {minimum}; "
                "a timing at a smaller scale is not the budget"
            )


def _control_plane_gets() -> list[tuple[str, dict[str, Any]]]:
    """(path, operation) for every control-plane GET, from the bundled contract. The path item's
    shared parameters are folded into each operation's own, so a required query parameter declared
    at the path level is seen too."""
    with tempfile.TemporaryDirectory(prefix="kroker-qa-timing-") as scratch:
        output = Path(scratch) / "control-plane.yaml"
        bundle(root_for("control-plane"), output)
        document = yaml.safe_load(output.read_text(encoding="utf-8"))
    found: list[tuple[str, dict[str, Any]]] = []
    for path, item in document["paths"].items():
        operation = item.get("get")
        if operation is not None:
            shared = [p for p in item.get("parameters") or [] if isinstance(p, dict)]
            own = [p for p in operation.get("parameters") or [] if isinstance(p, dict)]
            found.append((path, {**operation, "parameters": [*shared, *own]}))
    return found


def _classify(
    path: str, operation: dict[str, Any], timing: dict[str, Any]
) -> tuple[str | None, str]:
    """(concrete path, "") when the read can be timed; (None, reason) when it is left out.

    A list has no path parameter; a detail has one. Every other shape is left out with a reason.
    A detail whose id the artifact does not supply is returned with a reason that starts with
    "no id" and fails the test; it is never dropped quietly."""
    query_values: dict[str, Any] = (timing.get("query") or {}).get(path) or {}
    path_params = [part[1:-1] for part in path.split("/") if part.startswith(PATH_PARAMETER)]
    required_query = [
        p["name"]
        for p in operation.get("parameters") or []
        if isinstance(p, dict) and p.get("in") == "query" and p.get("required")
    ]
    if [name for name in required_query if name not in query_values]:
        return None, EXEMPT_QUERY
    if len(path_params) > 1:
        return None, EXEMPT_TWO_IDS
    concrete = path
    if path_params:
        name = path_params[0]
        if name not in timing["detail_ids"]:
            return None, f"no id for {name!r} in detail_ids"
        concrete = path.replace("{" + name + "}", str(timing["detail_ids"][name]))
    if query_values:
        concrete = f"{concrete}?{urlencode(query_values)}"
    return concrete, ""


def _measure(client: api.Client, path: str, count: int) -> list[float]:
    samples: list[float] = []
    for _ in range(count):
        started = time.perf_counter()
        status, body = client.call("GET", path)
        samples.append(time.perf_counter() - started)
        assert status == 200, f"GET {path} answered {status} while being timed: {body!r}"
    return samples


def test_list_and_detail_reads_p95_under_500ms(scaled: None) -> None:  # clause: NFR-P7-15
    """Every list and detail read's p95 over 200 calls is under 500 ms at the exit scale. Each
    GET is either timed, or left out for a stated exemption; a detail with no id fails."""
    timing = _timing()
    client = _dana()
    slow: list[str] = []
    missing: list[str] = []
    timed = 0
    for path, operation in _control_plane_gets():
        concrete, reason = _classify(path, operation, timing)
        if concrete is None:
            if reason.startswith("no id"):
                missing.append(f"GET {path}: {reason}")
            continue
        timed += 1
        worst = p95(_measure(client, concrete, CALLS_PER_OPERATION))
        if worst >= LIST_DETAIL_BUDGET_SECONDS:
            slow.append(f"GET {path}: p95 {worst * 1000:.0f} ms")
    assert not missing, "detail reads with no id in the artifact (not timed): " + "; ".join(missing)
    assert timed > 0, "no list or detail operation could be timed"
    assert not slow, "over the 500 ms budget: " + "; ".join(slow)


def test_starting_work_is_acknowledged_under_1s_at_p95(scaled: None) -> None:  # clause: NFR-P7-15
    """work_startRun acknowledges each of 50 starts; the p95 acknowledgement is under 1 s."""
    timing = _timing()
    client = _dana()
    samples: list[float] = []
    for _ in range(STARTS):
        started = time.perf_counter()
        status, body = client.call("POST", START_PATH, timing["start_body"], key=str(uuid.uuid4()))
        samples.append(time.perf_counter() - started)
        assert status in (200, 201), f"{START_OPERATION} answered {status}: {body!r}"
    worst = p95(samples)
    assert worst < START_BUDGET_SECONDS, (
        f"{START_OPERATION}: p95 acknowledgement {worst * 1000:.0f} ms, over the 1 s budget"
    )


# ---------------------------------------------------------------- the harness, unit-checked


def test_p95_is_nearest_rank() -> None:  # clause: NFR-P7-15
    """The timing harness's percentile: nearest rank over the sorted samples, no interpolation."""
    assert p95([1.0]) == 1.0
    assert p95([float(i) for i in range(1, 21)]) == 19.0  # ceil(0.95 * 20) - 1 = 18, the 19th value
    assert p95([0.1] * 199 + [9.0]) == 0.1  # one outlier in 200 is the 200th value, rank 189
    with pytest.raises(ValueError):
        p95([])


def test_every_timed_read_is_a_list_or_a_detail() -> None:  # clause: NFR-P7-15
    """Only list reads (no required parameter) and detail reads (one known id) are timed. A read
    with two ids or a required query parameter is left out with its reason; a detail with an
    unknown id is reported as a failure, not dropped."""
    ids = {"run_id": "run_1"}
    timing = {"detail_ids": ids, "query": {"/metrics/kpis": {"project": "prj_1", "period": "7d"}}}
    plain: dict[str, Any] = {"parameters": []}
    needs_query = {
        "parameters": [{"name": "project", "in": "query", "required": True}],
    }
    assert _classify("/runs", plain, timing) == ("/runs", "")
    assert _classify("/runs/{run_id}", plain, timing) == ("/runs/run_1", "")
    assert _classify("/runs/{run_id}/tasks/{task_id}", plain, timing)[0] is None
    assert _classify("/decisions/{decision_id}", plain, timing) == (
        None,
        "no id for 'decision_id' in detail_ids",
    )
    assert _classify("/metrics/kpis", needs_query, timing) == (
        "/metrics/kpis?project=prj_1&period=7d",
        "",
    )
    assert _classify("/metrics/closed-runs", needs_query, timing) == (None, EXEMPT_QUERY)
