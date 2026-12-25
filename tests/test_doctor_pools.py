"""Doctor row for the worker pools (024 T011, 027 T203, 027 T220; P-FR-008, contracts/worker-boot.md
§Doctor).

Since 027 T220 the row is the fleet's. No start path resolves a queue or refuses a fleet any
more (a run starts on the orchestrator queue and every activity goes to its class), so this row
owns the poller check: it requires a fresh activity poller on every queue class that holds an
activity, and — the drain (027 T203) — counts the open runs started on each old queue and
requires a fresh poller on every old queue that still has one, naming the process to start when
one is missing.

The check never raises (SG-3): every stub misbehaviour in the contract table becomes a FAIL row.
"""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from typing import Any

import pytest

QUEUE = "pools-q"
HOST = "doctor-test-host:7233"
PROCESS_ENV = "KROKER_WORKER_PROCESS"
POOL_ENV = "KROKER_WORKER_POOL"
OLD_CORE = "ai-sdlc"
OLD_HARNESS = "ai-sdlc-harness"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "KROKER_HARNESS_QUEUE",
        POOL_ENV,
        PROCESS_ENV,
        "KROKER_HARNESS_CAP",
        "KROKER_LIGHT_QUEUE",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("TEMPORAL_HOST", HOST)


def _pools() -> Any:
    import sdlc.pools

    return sdlc.pools


def _classed() -> list[str]:
    """The class queues that hold an activity today, in the registry's order."""
    return [cls.value for cls, names in _pools().CLASS_SETS if names]


def _poller(age_s: float) -> SimpleNamespace:
    t = time.time() - age_s
    return SimpleNamespace(
        last_access_time=SimpleNamespace(seconds=int(t), nanos=int((t % 1) * 1e9))
    )


class _Service:
    """A Temporal workflow service: every DescribeTaskQueue answered alike, counts scripted."""

    def __init__(self, pollers: list[Any] | None = None, exc: BaseException | None = None) -> None:
        self._pollers = pollers or []
        self._exc = exc
        self.requests: list[Any] = []

    async def describe_task_queue(self, request: Any) -> Any:
        self.requests.append(request)
        if self._exc is not None:
            raise self._exc
        return SimpleNamespace(pollers=self._pollers)

    def asked(self) -> list[str]:
        return [r.task_queue.name for r in self.requests]


class _ByQueue:
    """DescribeTaskQueue answered per queue name; a name left out has no poller."""

    def __init__(self, fresh: dict[str, list[Any]]) -> None:
        self.fresh = fresh
        self._asked: list[str] = []

    async def describe_task_queue(self, request: Any) -> Any:
        self._asked.append(request.task_queue.name)
        return SimpleNamespace(pollers=self.fresh.get(request.task_queue.name, []))

    def asked(self) -> list[str]:
        return list(self._asked)


def _client(service: Any, counts: dict[str, Any] | None = None) -> Any:
    client = SimpleNamespace(namespace="default", workflow_service=service)
    if counts is not None:

        async def count_workflows(query: str) -> Any:
            if query not in counts:
                raise _Unexpected(query)
            value = counts[query]
            if isinstance(value, BaseException):
                raise value
            return SimpleNamespace(count=value)

        client.count_workflows = count_workflows

    async def connect(*_args: Any, **_kwargs: Any) -> Any:
        return client

    return connect


def _connect_to(service: Any) -> Any:
    return _client(service)


def _connect_counting(service: Any, counts: dict[str, Any]) -> Any:
    return _client(service, counts)


def _connect_raising(exc: BaseException) -> Any:
    async def connect(*_args: Any, **_kwargs: Any) -> Any:
        raise exc

    return connect


def _run(connect: Any) -> Any:
    from sdlc.doctor.checks import check_worker_pools

    return asyncio.run(check_worker_pools(connect))


def _status(result: Any) -> str:
    return str(result.status.value)


class _RpcError(Exception):
    pass


class _Unexpected(BaseException):
    """A test mistake: not to be swallowed as an unknown count or a reached server."""


# ------------------------------------------------- 1. every class with an activity has a poller


def test_a_fresh_poller_on_every_class_passes_naming_each_class_and_its_count() -> None:
    service = _Service([_poller(0), _poller(0)])
    counts = {_pools().runs_left_query(q): 0 for q in (OLD_CORE, OLD_HARNESS)}

    result = _run(_connect_counting(service, counts))

    assert _status(result) == "PASS"
    for queue in _classed():
        assert f"'{queue}' polled by 2 worker(s)" in result.detail, result.detail
    assert sorted(set(service.asked())) == sorted(_classed())  # no class asked twice
    assert "drain complete" in result.detail


def test_a_class_with_no_activity_yet_is_asked_about_by_nobody() -> None:
    pools = _pools()
    quiet = [cls.value for cls, names in pools.CLASS_SETS if not names]
    assert quiet, "the registry's own precondition: some class holds no activity yet"
    counts = {pools.runs_left_query(q): 0 for q in (OLD_CORE, OLD_HARNESS)}
    service = _Service([_poller(0)])

    result = _run(_connect_counting(service, counts))

    assert _status(result) == "PASS"
    assert not set(quiet) & set(service.asked()), service.asked()
    assert set(_classed()) <= set(service.asked())


@pytest.mark.parametrize(
    "pollers",
    [
        pytest.param([], id="no-pollers"),
        pytest.param([_poller(3600)], id="one-stale"),
        pytest.param([_poller(3600), _poller(7200)], id="all-stale"),
    ],
)
def test_a_class_without_a_fresh_poller_fails_naming_the_processes_that_poll_it(
    pollers: list[Any],
) -> None:
    pools = _pools()
    result = _run(_connect_to(_Service(pollers)))

    assert _status(result) == "FAIL"
    for queue in _classed():
        assert f"'{queue}' has no poller fresher than" in result.detail, result.detail
        owners = [
            kind.value
            for kind, queues in pools.PROCESS_QUEUES.items()
            if queue in {c.value for c in queues}
        ]
        assert f"KROKER_WORKER_PROCESS={'|'.join([*owners, 'all'])}" in result.detail
    assert "no worker" not in result.detail  # the drain's words, for an old queue with a run left


def test_one_unpolled_class_fails_the_row_and_the_others_are_still_reported() -> None:
    pools = _pools()
    quiet = "kroker-sandbox"
    counts = {pools.runs_left_query(q): 0 for q in (OLD_CORE, OLD_HARNESS)}
    service = _ByQueue({queue: [_poller(0)] for queue in _classed() if queue != quiet})

    result = _run(_client(service, counts))

    assert _status(result) == "FAIL"
    assert f"'{quiet}' has no poller fresher than" in result.detail
    assert "KROKER_WORKER_PROCESS=sandbox|all" in result.detail
    assert "KROKER_WORKER_PROCESS=core|all" not in result.detail
    for queue in _classed():
        if queue != quiet:
            assert f"'{queue}' polled by 1 worker(s)" in result.detail


def test_the_processes_are_named_from_the_classes_a_process_polls() -> None:
    pools = _pools()
    # the row's remedy is read from the registry of processes, never written out per class
    owners = {
        queue: [
            kind.value
            for kind, queues in pools.PROCESS_QUEUES.items()
            if queue in {c.value for c in queues}
        ]
        for queue in _classed()
    }
    assert owners["kroker-sandbox"] == ["sandbox"]
    assert owners["kroker-light"] == ["core"]


# ------------------------------------------------------------- 2. Temporal unreachable: FAIL


@pytest.mark.parametrize(
    "exc",
    [TimeoutError(), ConnectionRefusedError("boom"), RuntimeError("no route")],
    ids=["timeout", "connection-refused", "generic"],
)
def test_an_unreachable_temporal_fails_naming_the_host(exc: BaseException) -> None:
    result = _run(_connect_raising(exc))

    assert _status(result) == "FAIL"
    assert "cannot reach" in result.detail and HOST in result.detail


def test_a_hanging_connect_is_a_fail_not_a_hang(monkeypatch: pytest.MonkeyPatch) -> None:
    import sdlc.doctor.checks as checks

    monkeypatch.setattr(checks, "_TEMPORAL_TIMEOUT_S", 0.05)

    async def connect(*_a: Any, **_k: Any) -> Any:
        await asyncio.sleep(60)

    result = _run(connect)

    assert _status(result) == "FAIL" and "cannot reach" in result.detail


# --------------------------------------------------------------- 3. an environment a worker refuses


@pytest.mark.parametrize(
    ("env", "var"),
    [
        pytest.param({PROCESS_ENV: "sidecar"}, PROCESS_ENV, id="bogus-process"),
        pytest.param({PROCESS_ENV: "core", POOL_ENV: "all"}, POOL_ENV, id="named-twice"),
        pytest.param({"KROKER_LIGHT_QUEUE": "off"}, "KROKER_LIGHT_QUEUE", id="light-renamed"),
        pytest.param({"KROKER_HARNESS_CAP": "0"}, "KROKER_HARNESS_CAP", id="cap-zero"),
        pytest.param({"KROKER_HARNESS_QUEUE": "bad q"}, "KROKER_HARNESS_QUEUE", id="bad-queue"),
    ],
)
def test_an_environment_a_worker_would_refuse_fails_naming_the_variable(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], var: str
) -> None:
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    result = _run(_connect_raising(_Unexpected("must not connect: the row has nothing to ask")))

    assert _status(result) == "FAIL"
    assert var in result.detail


# --------------------------------------------------------------- SG-3: the check never raises


def test_describe_task_queue_raising_is_a_fail_not_an_exception() -> None:
    result = _run(_connect_to(_Service(exc=RuntimeError("describe blew up"))))

    assert _status(result) == "FAIL"
    assert "cannot check the pollers" in result.detail and _classed()[0] in result.detail


def test_describe_task_queue_timeout_is_a_fail_not_an_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sdlc.doctor.checks as checks

    monkeypatch.setattr(checks, "_TEMPORAL_TIMEOUT_S", 0.05)

    class _Hanging:
        async def describe_task_queue(self, request: Any) -> Any:
            await asyncio.sleep(60)

    result = _run(_connect_to(_Hanging()))

    assert _status(result) == "FAIL"
    assert "cannot check the pollers" in result.detail, result.detail
    assert "no poller fresher" not in result.detail  # "cannot check", not "no worker"


# ------------------------------------------------- chaos pass (024 T011, edge cases)


@pytest.mark.parametrize(
    ("ages", "fresh"),
    [
        pytest.param([0, 3600], 1, id="fresh-then-stale"),
        pytest.param([3600, 0], 1, id="stale-then-fresh"),
        pytest.param([0, 3600, 5], 2, id="two-fresh-around-one-stale"),
    ],
)
def test_mixed_pollers_pass_and_count_only_the_fresh_ones(ages: list[int], fresh: int) -> None:
    pools = _pools()
    counts = {pools.runs_left_query(q): 0 for q in (OLD_CORE, OLD_HARNESS)}

    result = _run(_connect_counting(_Service([_poller(a) for a in ages]), counts))

    assert _status(result) == "PASS"
    assert f"polled by {fresh} worker" in result.detail, result.detail
    assert f"polled by {len(ages)} worker" not in result.detail


def test_a_poller_just_past_the_freshness_edge_is_stale() -> None:
    # Default freshness is 90 s (R6): a poller last seen 91 s ago is stale.
    result = _run(_connect_to(_Service([_poller(91)])))

    assert _status(result) == "FAIL"
    assert "has no poller fresher than 90" in result.detail


def test_a_poller_well_inside_the_freshness_window_is_fresh() -> None:
    # Guard against an over-strict check that only accepts "just now".
    pools = _pools()
    counts = {pools.runs_left_query(q): 0 for q in (OLD_CORE, OLD_HARNESS)}

    result = _run(_connect_counting(_Service([_poller(60)]), counts))

    assert _status(result) == "PASS" and "polled by 1 worker" in result.detail


def test_the_default_sentinel_names_the_documented_old_harness_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sdlc.pools import HARNESS_QUEUE_DEFAULT

    monkeypatch.setenv("KROKER_HARNESS_QUEUE", "default")
    pools = _pools()
    counts = {pools.runs_left_query(q): 0 for q in (OLD_CORE, HARNESS_QUEUE_DEFAULT)}

    result = _run(_connect_counting(_Service([_poller(0)]), counts))

    assert _status(result) == "PASS"
    assert f"'{HARNESS_QUEUE_DEFAULT}'" in result.detail


def test_a_custom_old_harness_queue_is_the_one_drained(monkeypatch: pytest.MonkeyPatch) -> None:
    pools = _pools()
    monkeypatch.setenv("KROKER_HARNESS_QUEUE", QUEUE)
    counts = {pools.runs_left_query(q): 0 for q in (OLD_CORE, QUEUE)}

    result = _run(_connect_counting(_Service([_poller(0)]), counts))

    assert _status(result) == "PASS" and f"'{QUEUE}'" in result.detail


# ------------------------------------------------------------------ the drain (027 T203)
#
# The row counts the open runs started on each old queue (the visibility count of FR-PLT-031)
# and requires a fresh poller on every old queue that still has one.


def test_the_drain_reports_runs_left_per_old_queue_with_its_pollers() -> None:
    pools = _pools()
    counts = {pools.runs_left_query(OLD_CORE): 3, pools.runs_left_query(OLD_HARNESS): 0}

    result = _run(_connect_counting(_Service([_poller(0), _poller(0)]), counts))

    assert _status(result) == "PASS"
    assert "drain:" in result.detail
    assert f"'{OLD_CORE}' 3 run(s) left, polled by 2 worker(s)" in result.detail
    assert f"'{OLD_HARNESS}' 3 run(s) left, polled by 2 worker(s)" in result.detail, result.detail


def test_a_drain_complete_asks_for_no_poller_on_an_old_queue() -> None:
    pools = _pools()
    service = _Service([_poller(0)])
    counts = {pools.runs_left_query(q): 0 for q in (OLD_CORE, OLD_HARNESS)}

    result = _run(_connect_counting(service, counts))

    assert _status(result) == "PASS" and "drain complete" in result.detail
    assert not {OLD_CORE, OLD_HARNESS} & set(service.asked())


def test_a_drain_with_a_run_left_and_no_poller_fails_naming_each_process_to_start() -> None:
    pools = _pools()
    fresh = {queue: [_poller(0)] for queue in _classed()}
    counts = {pools.runs_left_query(q): 2 for q in (OLD_CORE, OLD_HARNESS)}

    result = _run(_client(_ByQueue(fresh), counts))

    assert _status(result) == "FAIL"
    assert f"'{OLD_CORE}' has 2 run(s) left and no worker" in result.detail
    assert "KROKER_WORKER_PROCESS=core" in result.detail
    assert f"'{OLD_HARNESS}' has 2 run(s) left and no worker" in result.detail
    assert "KROKER_WORKER_PROCESS=sandbox" in result.detail
    assert "core|all" not in result.detail  # a class remedy, not a drain's


def test_the_drain_names_the_sandbox_process_for_the_harness_queue_alone() -> None:
    pools = _pools()
    fresh = {queue: [_poller(0)] for queue in [*_classed(), OLD_CORE]}
    counts = {pools.runs_left_query(OLD_CORE): 1, pools.runs_left_query(OLD_HARNESS): 1}
    service = _ByQueue(fresh)

    result = _run(_client(service, counts))

    assert _status(result) == "FAIL"
    assert "KROKER_WORKER_PROCESS=sandbox" in result.detail
    assert "KROKER_WORKER_PROCESS=core" not in result.detail
    assert OLD_HARNESS in service.asked()


def test_a_class_without_a_poller_and_a_drain_with_a_run_left_are_both_reported() -> None:
    pools = _pools()
    counts = {pools.runs_left_query(q): 1 for q in (OLD_CORE, OLD_HARNESS)}

    result = _run(_client(_ByQueue({}), counts))

    assert _status(result) == "FAIL"
    assert "has no poller fresher than" in result.detail
    assert f"'{OLD_CORE}' has 1 run(s) left and no worker" in result.detail
    assert result.detail.index("has no poller") < result.detail.index("drain:")


class _HangingService:
    async def describe_task_queue(self, request: Any) -> Any:
        await asyncio.sleep(60)


def test_a_queue_it_cannot_describe_says_so_and_not_no_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sdlc.doctor.checks as checks

    pools = _pools()
    monkeypatch.setattr(checks, "_TEMPORAL_TIMEOUT_S", 0.05)
    counts = {pools.runs_left_query(q): 1 for q in (OLD_CORE, OLD_HARNESS)}

    result = _run(_client(_HangingService(), counts))

    assert _status(result) == "FAIL"
    assert "cannot check the pollers" in result.detail, result.detail
    assert "no worker" not in result.detail and "KROKER_WORKER_PROCESS=" not in result.detail


def test_a_count_that_does_not_answer_fails_naming_queue_and_error() -> None:
    pools = _pools()
    counts = {
        pools.runs_left_query(OLD_CORE): _RpcError("visibility is off"),
        pools.runs_left_query(OLD_HARNESS): 0,
    }

    result = _run(_connect_counting(_Service([_poller(0)]), counts))

    assert _status(result) == "FAIL" and "cannot count" in result.detail
    assert f"'{OLD_CORE}'" in result.detail and "visibility is off" in result.detail


def test_a_drain_with_a_count_that_does_not_answer_still_reports_the_classes() -> None:
    # The classes are asked first, so an old queue's unknown count never hides an unpolled class.
    pools = _pools()
    counts = {
        pools.runs_left_query(OLD_CORE): _RpcError("visibility is off"),
        pools.runs_left_query(OLD_HARNESS): 0,
    }

    result = _run(_client(_ByQueue({}), counts))

    assert _status(result) == "FAIL"
    assert "has no poller fresher than" in result.detail and "cannot count" in result.detail
