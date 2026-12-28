"""T227 (D1): the demo driver survives a Temporal restart -- chaos edges.

T118's contract §2.3, D1: `run_demo` ends a healthy run when `handle.result()`
raises an RPC error during a Temporal restart, because every exception there
reaches `terminate`. T227 retries an RPC `UNAVAILABLE` or `DEADLINE_EXCEEDED`
from `handle.result()` and from `_drive`'s query/submit within O1's budget
(`be2-owner-gate.md`: initial 1 s, coefficient 2, maximum interval 10 s, at
least 30 s of cumulative backoff, the attempt count derived from it). Only the
run's own failure, the demo's `--timeout` and Ctrl-C reach `terminate`.

Only the SDK boundary is faked: the workflow handle, the in-process worker and
the starter. The driver talks to the handle through the real
`sdlc.channels.transport` (`fetch_pending`, `submit`), so an outage hits the
same calls a real run makes.

Rows named `*_guard` already pass before T227. They pin what a retry must not
swallow: an error that is not an outage, and the run's own failure.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ApplicationError
from temporalio.service import RPCError, RPCStatusCode

import sdlc.demo.run as run_mod
from sdlc.channels.transport import PENDING_QUERY
from sdlc.pending import StageGatePending

pytestmark = pytest.mark.asyncio

DEPLOYED = "deployed: demo"
O1_INITIAL_S = 1.0
O1_MAX_INTERVAL_S = 10.0
O1_BUDGET_S = 30.0
# The driver polls every 0.1 s; O1's shortest backoff is 1 s. A faked sleep
# at or above this is a retry backoff, below it a poll.
_BACKOFF_FLOOR_S = 0.5
# A retry loop that never gives up is a bug of its own; stop it here.
_RUNAWAY_CALLS = 60

Fault = Callable[[], BaseException]


def _rpc(status: RPCStatusCode) -> Fault:
    return lambda: RPCError(f"chaos: {status.name}", status, b"")


UNAVAILABLE = _rpc(RPCStatusCode.UNAVAILABLE)
DEADLINE = _rpc(RPCStatusCode.DEADLINE_EXCEEDED)


def _run_failed() -> WorkflowFailureError:
    return WorkflowFailureError(cause=ApplicationError("the run's own failure"))


class _Runaway(Exception):
    pass


class _AwaitGate:
    """A `result()` script item: the run closes once its gate is approved."""


AWAIT_GATE = _AwaitGate()


class _Described:
    workflow_type = "GraphWorkflow"


class FakeHandle:
    """A GraphWorkflow handle with one plan gate, and an outage on demand.

    `result_script` is consumed one item per `result()` call; its last item
    repeats. An item is a fault factory or `_run_failed` (raised),
    `AWAIT_GATE` (returns once the gate is answered) or a value (returned).
    `faults[method]` holds fault factories raised by the next calls to that
    method ("status", "pending", "signal", "describe", "terminate"), front
    first; an empty list means healthy.
    """

    id = "demo-chaos"

    def __init__(self, result_script: list[Any], **faults: list[Fault]):
        self.result_script = list(result_script)
        self.faults = {k: list(v) for k, v in faults.items()}
        self.gate = StageGatePending(key="plan:1", gate="plan", round=1, spec_summary="s")
        self.approved = asyncio.Event()
        self.result_calls = 0
        self.signals: list[tuple[str, Any]] = []
        self.terminated: list[str] = []

    def _fault(self, method: str) -> None:
        queue = self.faults.get(method)
        if queue:
            raise queue.pop(0)()

    async def result(self) -> str:
        self.result_calls += 1
        if self.result_calls > _RUNAWAY_CALLS:
            raise _Runaway(f"result() called {self.result_calls} times: the retry never gave up")
        item = self.result_script.pop(0) if len(self.result_script) > 1 else self.result_script[0]
        if item is AWAIT_GATE:
            await self.approved.wait()
            return DEPLOYED
        if callable(item):  # a fault factory, or _run_failed
            raise item()
        return item

    async def query(self, name: Any, *args: Any, **kwargs: Any) -> Any:
        if name == "status":
            self._fault("status")
            return "done" if self.approved.is_set() else "plan_gate"
        if name == PENDING_QUERY:
            self._fault("pending")
            return [] if self.approved.is_set() else [self.gate.model_dump(mode="json")]
        return None  # GraphWorkflow.run_summary: the result renders without one

    async def signal(self, name: str, *args: Any, **kwargs: Any) -> None:
        self._fault("signal")
        self.signals.append((name, args))
        self.approved.set()

    async def describe(self) -> _Described:
        self._fault("describe")
        return _Described()

    async def terminate(self, reason: str | None = None, **kwargs: Any) -> None:
        self.terminated.append(reason or "")
        self._fault("terminate")


class _NoWorker:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> _NoWorker:
        return self

    async def __aexit__(self, *exc: object) -> bool:
        return False


@pytest.fixture
def wire(monkeypatch, tmp_path):
    """Point `run_demo` at a FakeHandle; returns `install(handle)`."""
    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path))
    monkeypatch.setattr(run_mod, "Worker", _NoWorker)
    monkeypatch.setattr(run_mod, "demo_activities", lambda specs: [])
    monkeypatch.setattr(run_mod, "build_run_input", lambda idea, config: None)
    starts: list[str] = []

    def install(handle: FakeHandle) -> list[str]:
        async def start(client: Any, wf: Any, run_input: Any, *, id: str, task_queue: str):
            starts.append(id)
            return handle

        monkeypatch.setattr(run_mod, "start_graph_run", start)
        return starts

    return install


def _demo(timeout_s: float, lines: list[str] | None = None) -> Awaitable[run_mod.DemoResult]:
    emit = lines.append if lines is not None else (lambda _line: None)
    return run_mod.run_demo(object(), emit=emit, timeout_s=timeout_s, run_id=FakeHandle.id)


async def _guarded(awaitable: Awaitable[Any], guard_s: float) -> Any:
    """Await `awaitable`; a run that outlives `guard_s` is a failure, not a hang."""
    task = asyncio.ensure_future(awaitable)
    done, _ = await asyncio.wait({task}, timeout=guard_s)
    if task not in done:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        pytest.fail(f"run_demo still running after the {guard_s}s guard")
    return task.result()


# --- handle.result(): an outage is not the run's end ---------------------------------


@pytest.mark.parametrize("outage", [UNAVAILABLE, DEADLINE], ids=["unavailable", "deadline"])
async def test_result_outage_twice_then_the_run_deploys(wire, outage):
    handle = FakeHandle([outage, outage, AWAIT_GATE])
    starts = wire(handle)
    lines: list[str] = []

    result = await _guarded(_demo(timeout_s=30, lines=lines), guard_s=20)

    assert result.ok, result.outcome
    assert handle.result_calls == 3
    assert handle.terminated == [], "an outage reached terminate"
    assert starts == [FakeHandle.id], "a retry must wait on the same run, never start another"
    assert all(line.isascii() for line in lines), "the demo prints ASCII only"


async def test_the_runs_own_failure_after_an_outage_still_terminates(wire):
    handle = FakeHandle([UNAVAILABLE, _run_failed])
    wire(handle)

    with pytest.raises(WorkflowFailureError):
        await _guarded(_demo(timeout_s=30), guard_s=20)

    assert handle.result_calls == 2
    assert len(handle.terminated) == 1


async def test_retries_end_with_o1s_schedule_then_terminate(wire, monkeypatch):
    """Temporal stays down: the retry gives up once O1's budget is spent.

    Sleep is faked, so the test measures the schedule instead of waiting 35 s.
    The give-up is counted in backoff, as O1 derives `maximum_attempts`.
    Terminate is attempted once and fails (Temporal is still down); the
    outage stays the error the caller sees.
    """
    handle = FakeHandle([UNAVAILABLE], terminate=[UNAVAILABLE])
    wire(handle)
    real_sleep = asyncio.sleep
    delays: list[float] = []

    async def fake_sleep(delay: float, result: Any = None) -> Any:
        delays.append(delay)
        await real_sleep(0)
        return result

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    with pytest.raises(RPCError) as raised:
        await _guarded(_demo(timeout_s=1000), guard_s=10)

    assert raised.value.status == RPCStatusCode.UNAVAILABLE
    backoffs = [d for d in delays if d >= _BACKOFF_FLOOR_S]
    assert backoffs, "no backoff between attempts: an outage was not retried"
    assert backoffs[0] == O1_INITIAL_S, backoffs
    assert max(backoffs) <= O1_MAX_INTERVAL_S, backoffs
    assert sum(backoffs) >= O1_BUDGET_S, f"gave up after {sum(backoffs)} s of backoff"
    assert sum(backoffs[:-1]) < O1_BUDGET_S, f"an attempt past O1's budget: {backoffs}"
    assert handle.result_calls == len(backoffs) + 1
    assert len(handle.terminated) == 1, "give-up must try to close the run"


async def test_the_demo_timeout_ends_a_retry_in_progress(wire):
    """`--timeout` is shorter than O1's budget: the timeout wins, on time."""
    handle = FakeHandle([UNAVAILABLE])
    wire(handle)
    started = time.monotonic()

    with pytest.raises(TimeoutError):
        await _guarded(_demo(timeout_s=0.5), guard_s=10)

    assert time.monotonic() - started < 3.0, "the retry outlived --timeout"
    assert len(handle.terminated) == 1


async def test_ctrl_c_during_a_backoff_terminates_and_stops_retrying(wire):
    """Ctrl-C is the main task's cancellation; cancel the demo's own task."""
    handle = FakeHandle([UNAVAILABLE])
    wire(handle)
    task = asyncio.create_task(_demo(timeout_s=60))
    while handle.result_calls == 0:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.2)  # inside O1's first 1 s backoff
    task.cancel()

    done, _ = await asyncio.wait({task}, timeout=5)
    assert task in done, "the demo kept retrying after Ctrl-C"
    with pytest.raises(asyncio.CancelledError):
        task.result()

    assert handle.result_calls == 1, "retried after Ctrl-C"
    assert len(handle.terminated) == 1


# --- _drive: an outage between polls does not strand the gate ------------------------


@pytest.mark.parametrize(
    ("method", "outages"),
    [
        ("status", [UNAVAILABLE, UNAVAILABLE]),
        ("status", [DEADLINE]),
        # fetch_pending's legacy check calls describe(), which is down too.
        ("pending", [UNAVAILABLE, UNAVAILABLE]),
        ("signal", [UNAVAILABLE]),
    ],
    ids=["status-unavailable", "status-deadline", "pending-unavailable", "submit-unavailable"],
)
async def test_driver_outage_then_the_gate_is_still_answered(wire, method, outages):
    faults: dict[str, list[Fault]] = {method: outages}
    if method == "pending":
        faults["describe"] = [UNAVAILABLE] * len(outages)
    handle = FakeHandle([AWAIT_GATE], **faults)
    wire(handle)

    result = await _guarded(_demo(timeout_s=5), guard_s=20)

    assert result.ok, result.outcome
    assert handle.terminated == []
    assert [name for name, _ in handle.signals] == ["submit_gate_decision"]


# --- a real outage: the driver is in a backoff when the demo must end ---------------------
#
# Both result() and the driver's status answer UNAVAILABLE, so _drive sleeps in O1's backoff
# while run_demo is ending. done.set() used not to wake it: run_demo then waited out the
# driver's whole retry budget past --timeout, and Ctrl-C appeared to hang (be2-reviewer, T227).


def _status_calls(handle: FakeHandle) -> int:
    """How many times the driver has asked Temporal for the status so far."""
    return 40 - len(handle.faults["status"])


async def test_the_demo_timeout_returns_on_time_while_the_driver_is_in_a_backoff(wire):
    """--timeout lands while the main await and the driver are each in O1's first backoff
    (1 s). The bound leaves room for a cold start; the bug it pins waited out the driver's
    whole budget, 35 s (be2-reviewer, T227 round 1, and round 2 for the margin)."""
    handle = FakeHandle([UNAVAILABLE], status=[UNAVAILABLE] * 40)
    wire(handle)
    started = time.monotonic()

    with pytest.raises(TimeoutError):
        await _guarded(_demo(timeout_s=0.5), guard_s=10)

    assert time.monotonic() - started < 5.0, "the demo outlived --timeout by its driver's backoff"
    assert len(handle.terminated) == 1


async def test_ctrl_c_returns_promptly_and_the_driver_makes_no_call_after_it(wire):
    handle = FakeHandle([UNAVAILABLE], status=[UNAVAILABLE] * 40)
    wire(handle)
    task = asyncio.create_task(_demo(timeout_s=60))
    await asyncio.sleep(0.6)  # the main await and the driver are each in O1's first backoff
    before = _status_calls(handle)
    task.cancel()

    done, _ = await asyncio.wait({task}, timeout=3)
    assert task in done, "Ctrl-C hung on the driver's backoff"
    with pytest.raises(asyncio.CancelledError):
        task.result()

    assert _status_calls(handle) == before, "the driver called Temporal after the run was over"
    assert len(handle.terminated) == 1


# --- guards: what a retry must not swallow --------------------------------------------


@pytest.mark.parametrize(
    "status",
    [
        RPCStatusCode.NOT_FOUND,
        RPCStatusCode.INVALID_ARGUMENT,
        RPCStatusCode.PERMISSION_DENIED,
        RPCStatusCode.UNAUTHENTICATED,
        RPCStatusCode.FAILED_PRECONDITION,
    ],
    ids=lambda s: s.name.lower(),
)
async def test_an_error_that_is_not_an_outage_is_not_retried_guard(wire, status):
    handle = FakeHandle([_rpc(status)])
    wire(handle)

    with pytest.raises(RPCError) as raised:
        await _guarded(_demo(timeout_s=30), guard_s=10)

    assert raised.value.status == status
    assert handle.result_calls == 1
    assert len(handle.terminated) == 1


async def test_the_runs_own_failure_is_not_retried_guard(wire):
    handle = FakeHandle([_run_failed])
    wire(handle)

    with pytest.raises(WorkflowFailureError):
        await _guarded(_demo(timeout_s=30), guard_s=10)

    assert handle.result_calls == 1
    assert len(handle.terminated) == 1
