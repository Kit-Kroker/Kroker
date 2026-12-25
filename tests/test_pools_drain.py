"""Boot plans and drain: the rule, the worker's life and the live rows (027 T203; FR-PLT-031;
ADR-9's amendment, ``docs/adr.md``; concept §14.4).

The plan of each process and its refusals are ``tests/test_pools.py``; the doctor's row is
``tests/test_doctor_pools.py``.

Fast tier: no Temporal server. ``Client``, ``Worker`` and the janitor are recorders, and a count is
scripted. ``temporal`` tier: the visibility count and the drain's stop and restart on a real server
(``start_local``: the time-skipping test server implements no visibility). ``sdlc.pools`` and
``sdlc.worker`` are imported inside each test, so each case fails on its own missing name.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace
from typing import Any

import pytest

ENV = "KROKER_WORKER_PROCESS"
POOL = "KROKER_WORKER_POOL"
HARNESS = "KROKER_HARNESS_QUEUE"
CAP = "KROKER_HARNESS_CAP"
LIGHT = "KROKER_LIGHT_QUEUE"
OLD_CORE = "ai-sdlc"
OLD_HARNESS = "ai-sdlc-harness"
WORKFLOW_NAMES = {
    "GraphWorkflow",
    "BenchmarkWorkflow",
    "ReflectWorkflow",
    "DeploymentWorkflow",
    "TriageWorkflow",
    "TidyUpWorkflow",
    "AssessmentWorkflow",
    "CrewTaskWorkflow",
    "MaintenanceWorkflow",
    "MaintenanceKickWorkflow",
}


def _pools() -> Any:
    return importlib.import_module("sdlc.pools")


def _worker() -> Any:
    return importlib.import_module("sdlc.worker")


def _names(activities: Any) -> list[str]:
    return sorted(a.__temporal_activity_definition.name for a in activities)


def _wf_names(workflows: Any) -> set[str]:
    return {w.__name__ for w in workflows}


# ---------------------------------------------------------------------- the drain's rule


def test_the_old_queues_are_the_two_the_amendment_names() -> None:
    import sdlc.task_queue

    pools = _pools()
    # 027 T203 left this as a tripwire for T220: the drain ends an old queue at "no run started
    # on the old core queue is open", which holds only while no OTHER run can still schedule
    # there. T220 moved new runs off `ai-sdlc` and closed the gap in the same change — a call
    # site reads no queue name a run carries, a start path stamps none, and a run routes by
    # class from `kroker-orchestrator` and `ai-sdlc` alone (pools.ROUTED_QUEUES) — so the
    # obligation holds by construction (pools.py, the section above PROCESS_ENV).
    assert pools.OLD_CORE_QUEUE == OLD_CORE == "ai-sdlc"
    assert sdlc.task_queue.TASK_QUEUE == "kroker-orchestrator" != pools.OLD_CORE_QUEUE
    assert pools.HARNESS_QUEUE_DEFAULT == OLD_HARNESS
    assert pools.old_queues() == (OLD_CORE, OLD_HARNESS)
    assert pools.old_queues("my-harness") == (OLD_CORE, "my-harness")


def test_runs_left_is_the_open_runs_started_on_the_queue() -> None:
    assert (
        _pools().runs_left_query(OLD_CORE)
        == 'ExecutionStatus = "Running" AND TaskQueue = "ai-sdlc"'
    )


@pytest.mark.parametrize("bad", ['q"', "q'; --", "a b", "", "a" * 201])
def test_a_queue_name_that_could_break_the_query_is_refused(bad: str) -> None:
    with pytest.raises(ValueError):
        _pools().runs_left_query(bad)


def test_an_unknown_count_changes_nothing() -> None:
    """A count Temporal did not answer neither stops a serving drain nor restarts a stopped one:
    the last answer stands until the next one. Restarting into an outage would build a Worker
    that cannot validate, and its death would end the whole process."""
    pools = _pools()
    unknown = _left(pools, **{OLD_CORE: None})
    assert pools.drain_actions(unknown, serving=(OLD_CORE,)) == ((), ())
    assert pools.drain_actions(unknown, serving=()) == ((), ())
    mixed = {**unknown, **_left(pools, **{OLD_HARNESS: 2})}
    assert pools.drain_actions(mixed, serving=()) == ((OLD_HARNESS,), ())
    assert pools.drain_actions(mixed, serving=(OLD_HARNESS, OLD_CORE)) == ((), ())


def _left(pools: Any, **left: int | None) -> dict[str, Any]:
    unknown = "Temporal did not answer"
    return {
        q: pools.RunsLeft(queue=q, left=n, problem=unknown if n is None else "")
        for q, n in left.items()
    }


def test_actions_start_what_is_down_and_stop_what_serves_an_empty_queue() -> None:
    pools = _pools()
    counts = _left(pools, **{OLD_CORE: 0, OLD_HARNESS: 3})
    assert pools.drain_actions(counts, serving=()) == ((OLD_HARNESS,), ())
    assert pools.drain_actions(counts, serving=(OLD_CORE, OLD_HARNESS)) == ((), (OLD_CORE,))
    assert pools.drain_actions(_left(pools, **{OLD_CORE: 2}), serving=(OLD_CORE,)) == ((), ())


class _RpcError(Exception):
    pass


class _Unexpected(BaseException):
    """A test mistake that must not be swallowed as an unknown count."""


class _Counting:
    """A client whose ``count_workflows`` answers per query, in the order asked."""

    def __init__(self, answers: dict[str, list[Any]], hang: set[str] | None = None) -> None:
        self.answers = answers
        self.hang = hang or set()
        self.queries: list[str] = []

    async def count_workflows(self, query: str) -> Any:
        self.queries.append(query)
        if query in self.hang:
            await asyncio.Event().wait()
        if query not in self.answers:
            raise _Unexpected(query)
        answer = self.answers[query]
        value = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(value, BaseException):
            raise value
        return SimpleNamespace(count=value)


def test_a_queue_s_runs_left_is_the_larger_of_its_own_runs_and_the_old_core_runs() -> None:
    pools = _pools()
    client = _Counting(
        {pools.runs_left_query(OLD_CORE): [2], pools.runs_left_query(OLD_HARNESS): [1]}
    )
    assert asyncio.run(pools.count_runs_left(client, (OLD_CORE, OLD_HARNESS))) == {
        OLD_CORE: pools.RunsLeft(queue=OLD_CORE, left=2, problem=""),
        OLD_HARNESS: pools.RunsLeft(queue=OLD_HARNESS, left=2, problem=""),
    }
    client = _Counting(
        {pools.runs_left_query(OLD_CORE): [0], pools.runs_left_query(OLD_HARNESS): [1]}
    )
    counted = asyncio.run(pools.count_runs_left(client, (OLD_HARNESS,)))
    assert counted[OLD_HARNESS].left == 1, (
        "a run started on the activity queue itself is still served"
    )
    assert len(client.queries) == 2, "the old core queue is counted once, for itself"


def test_an_old_queue_asked_for_twice_is_counted_once() -> None:
    pools = _pools()
    client = _Counting({pools.runs_left_query(OLD_CORE): [4]})
    counted = asyncio.run(pools.count_runs_left(client, (OLD_CORE, OLD_CORE)))
    assert counted == {OLD_CORE: pools.RunsLeft(queue=OLD_CORE, left=4, problem="")}
    assert client.queries == [pools.runs_left_query(OLD_CORE)]


def test_a_failing_count_is_unknown_naming_the_queue_and_the_error() -> None:
    pools = _pools()
    client = _Counting({pools.runs_left_query(OLD_CORE): [_RpcError("visibility is off")]})
    counted = asyncio.run(pools.count_runs_left(client, (OLD_CORE,), timeout_s=1))
    assert counted[OLD_CORE].left is None
    assert OLD_CORE in counted[OLD_CORE].problem
    assert "visibility is off" in counted[OLD_CORE].problem


def test_a_hanging_count_is_unknown_after_the_timeout() -> None:
    pools = _pools()
    query = pools.runs_left_query(OLD_CORE)
    client = _Counting({query: [1]}, hang={query})
    counted = asyncio.run(pools.count_runs_left(client, (OLD_CORE,), timeout_s=0.05))
    assert counted[OLD_CORE].left is None and counted[OLD_CORE].problem


def test_a_failed_old_core_count_makes_every_old_queue_unknown() -> None:
    pools = _pools()
    client = _Counting(
        {
            pools.runs_left_query(OLD_CORE): [_RpcError("down")],
            pools.runs_left_query(OLD_HARNESS): [0],
        }
    )
    counted = asyncio.run(pools.count_runs_left(client, (OLD_HARNESS,), timeout_s=1))
    assert counted[OLD_HARNESS].left is None and "down" in counted[OLD_HARNESS].problem


def test_a_query_the_test_did_not_script_is_raised_not_swallowed() -> None:
    pools = _pools()
    with pytest.raises(_Unexpected):
        asyncio.run(pools.count_runs_left(_Counting({}), (OLD_CORE,)))


def test_the_drain_interval_is_a_minute_and_the_count_has_a_timeout() -> None:
    pools = _pools()
    assert pools.DRAIN_INTERVAL_S == 60.0 and pools.COUNT_TIMEOUT_S == 5.0


# ---------------------------------------------------------- the worker: recorders


class Recorder:
    def __init__(self) -> None:
        self.built: list[dict[str, Any]] = []
        self.running: list[Any] = []  # every FakeWorker that entered run()
        self.janitors: list[Any] = []
        self.queries: list[str] = []
        self.answers: dict[str, list[Any]] = {}
        self.connects = 0
        self.stores: list[str] = []
        self.on_answer: Any = None  # called with each query before it is answered


@pytest.fixture
def rec(monkeypatch: pytest.MonkeyPatch) -> Iterator[Recorder]:
    worker = _worker()
    for var in (ENV, POOL, HARNESS, CAP, LIGHT):
        monkeypatch.delenv(var, raising=False)
    r = Recorder()

    class FakeClient:
        @classmethod
        async def connect(cls, *_a: Any, **_k: Any) -> Any:
            r.connects += 1
            return cls()

        async def count_workflows(self, query: str) -> Any:
            r.queries.append(query)
            if query not in r.answers:
                raise _Unexpected(query)
            if r.on_answer is not None:
                r.on_answer(query)
            answer = r.answers[query]
            value = answer.pop(0) if len(answer) > 1 else answer[0]
            if isinstance(value, BaseException):
                raise value
            return SimpleNamespace(count=value)

    class FakeWorker:
        def __init__(self, _client: Any, **kwargs: Any) -> None:
            self.kw = dict(kwargs)
            self.done = asyncio.Event()
            self.hang = False
            self.dead: BaseException | None = None
            r.built.append(self.kw)

        async def run(self) -> None:
            r.running.append(self)
            await self.done.wait()
            if self.dead is not None:  # as a real Worker's run() ends: with its error
                raise self.dead

        async def shutdown(self) -> None:
            if self.hang:
                await asyncio.Event().wait()
            self.done.set()

    async def janitor(client: Any, **_k: Any) -> None:
        r.janitors.append(client)
        await asyncio.Event().wait()

    monkeypatch.setattr(worker, "Client", FakeClient)
    monkeypatch.setattr(worker, "Worker", FakeWorker)
    monkeypatch.setattr(worker, "worktree_janitor", janitor)
    for name in (
        "validate_registry",
        "load_registry",
        "validate_crew_clis",
        "check_harness_versions",
    ):
        monkeypatch.setattr(worker, name, lambda *_a, **_k: None)
    for name in ("check_board_config", "check_ledger_config", "check_payload_offload_config"):
        monkeypatch.setattr(worker, name, lambda *_a, _name=name, **_k: r.stores.append(_name))
    monkeypatch.setattr(worker, "graph_boot_problems", lambda *_a, **_k: [])
    monkeypatch.setattr("sdlc.observability.logfire_setup.configure", lambda *_a, **_k: False)
    yield r


def _steady_main(rec: Recorder, expect: int) -> list[dict[str, Any]]:
    """Run ``worker.main()`` until ``expect`` workers are running, then cancel it."""

    async def scenario() -> list[dict[str, Any]]:
        task = asyncio.create_task(_worker().main())
        try:
            for _ in range(500):
                if task.done() or len(rec.running) >= expect:
                    break
                await asyncio.sleep(0.01)
            if task.done():
                task.result()  # surface SystemExit / crash
            await asyncio.sleep(0.05)
            assert len(rec.running) == expect, f"built {[k['task_queue'] for k in rec.built]}"
            return list(rec.built)
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    return asyncio.run(scenario())


def test_core_builds_three_activity_workers_the_old_core_drain_and_the_orchestrator(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    worker, pools = _worker(), _pools()
    monkeypatch.setenv(ENV, "core")
    every = _names(worker.get_worker_activities())
    agents = {n for n in every if n.startswith("agent__")}

    built = _steady_main(rec, 5)
    out = capsys.readouterr().out

    assert [kw["task_queue"] for kw in built] == [
        "kroker-light",
        "kroker-llm",
        "kroker-memory",
        OLD_CORE,
        "kroker-orchestrator",
    ]
    light, llm, memory, drain, orchestrator = built
    assert (
        _names(light["activities"]) == sorted(pools.LIGHT_ACTIVITIES) and light["workflows"] == []
    )
    # kroker-llm: the 6 tool-less calls alone; the roles' own ride the run's queue (below)
    assert _names(llm["activities"]) == sorted(pools.LLM_ACTIVITIES) and llm["workflows"] == []
    assert len(agents) == 123
    assert (
        _names(memory["activities"]) == sorted(pools.MEMORY_ACTIVITIES)
        and memory["workflows"] == []
    )
    assert _wf_names(drain["workflows"]) == WORKFLOW_NAMES and _names(drain["activities"]) == every
    assert _wf_names(orchestrator["workflows"]) == WORKFLOW_NAMES and _names(
        orchestrator["activities"]
    ) == sorted(agents)
    for kw in built:
        assert kw["identity"].startswith("core@") and "max_concurrent_activities" not in kw
    assert rec.janitors == []
    assert rec.stores == [
        "check_board_config",
        "check_ledger_config",
        "check_payload_offload_config",
    ]
    assert "worker running on task queue 'ai-sdlc' (process=core, drain)" in out
    assert "worker running on task queue 'kroker-orchestrator' (process=core)" in out
    assert "worker running on task queue 'kroker-light' (process=core)" in out


def test_sandbox_builds_its_class_capped_the_old_harness_drain_and_the_janitor(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    worker = _worker()
    monkeypatch.setenv(ENV, "sandbox")
    monkeypatch.setenv(CAP, "2")

    built = _steady_main(rec, 2)
    out = capsys.readouterr().out

    assert [kw["task_queue"] for kw in built] == ["kroker-sandbox", OLD_HARNESS]
    for kw in built:
        assert _names(kw["activities"]) == _names(worker.harness_activities())
        assert kw["max_concurrent_activities"] == 2 and kw["workflows"] == []
        assert kw["identity"].startswith("sandbox@")
    assert len(rec.janitors) == 1 and rec.stores == ["check_payload_offload_config"]
    assert "worker running on task queue 'kroker-sandbox' (process=sandbox, cap=2)" in out
    assert "(process=sandbox, drain, cap=2)" in out, out


def test_a_sandbox_whose_harness_queue_is_its_class_builds_one_worker_and_never_counts(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ENV, "sandbox")
    monkeypatch.setenv(HARNESS, "kroker-sandbox")
    monkeypatch.setattr(_pools(), "DRAIN_INTERVAL_S", 0.01)
    assert [kw["task_queue"] for kw in _steady_main(rec, 1)] == ["kroker-sandbox"]
    assert rec.queries == []


@pytest.mark.parametrize(
    ("kind", "queue"),
    [("repo-read", "kroker-repo-read"), ("eval", "kroker-eval"), ("hidden", "kroker-hidden")],
)
def test_a_process_of_an_empty_class_boots_and_says_it_polls_nothing(
    rec: Recorder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kind: str,
    queue: str,
) -> None:
    monkeypatch.setenv(ENV, kind)
    monkeypatch.setattr(_pools(), "DRAIN_INTERVAL_S", 0.01)
    _steady_main(rec, 0)
    out = capsys.readouterr().out
    assert rec.built == [], "a Worker with nothing registered is built (the SDK refuses it)"
    assert (
        f"worker on task queue '{queue}' (process={kind}): the class holds no activity yet" in out
    )
    assert "worker running" not in out and rec.queries == [] and rec.janitors == []
    assert rec.stores == ["check_payload_offload_config"]


def test_every_registered_activity_is_served_by_exactly_one_class() -> None:
    worker, pools = _worker(), _pools()
    classes = {cls: _names(worker.activities_of_class(cls)) for cls in pools.QueueClass}
    served = [n for names in classes.values() for n in names]
    assert sorted(served) == _names(worker.get_worker_activities())
    assert classes[pools.QueueClass.ORCHESTRATOR] == []
    assert classes[pools.QueueClass.LLM] == sorted(
        pools.LLM_ACTIVITIES | {n for n in served if n.startswith("agent__")}
    )
    assert classes[pools.QueueClass.SANDBOX] == sorted(pools.HARNESS_ACTIVITIES)
    assert (
        classes[pools.QueueClass.REPO_READ]
        == classes[pools.QueueClass.EVAL]
        == (classes[pools.QueueClass.HIDDEN])
        == []
    )


@pytest.mark.parametrize(
    "env",
    [
        {ENV: "core", POOL: "core"},
        {ENV: "bogus"},
        {ENV: "core", LIGHT: "off"},
        {ENV: "sandbox", CAP: "0"},
        {ENV: "core", HARNESS: "bad q"},
    ],
    ids=["pool-beside-process", "bogus-process", "light-off", "cap-zero", "bad-harness-name"],
)
def test_a_bad_process_environment_exits_before_connecting(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, env: dict[str, str]
) -> None:
    for var, value in env.items():
        monkeypatch.setenv(var, value)

    async def attempt() -> None:
        try:
            await asyncio.wait_for(_worker().main(), 1)
        except TimeoutError:
            pytest.fail("main() ran instead of refusing")

    with pytest.raises(SystemExit):
        asyncio.run(attempt())
    assert (rec.connects, rec.built, rec.janitors, rec.running) == (0, [], [], [])


def test_the_boot_checks_still_run_for_a_process(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    worker = _worker()
    monkeypatch.setenv(ENV, "core")

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("registry invariant violated")

    monkeypatch.setattr(worker, "validate_registry", boom)

    async def attempt() -> None:
        try:
            await asyncio.wait_for(worker.main(), 1)
        except TimeoutError:
            pytest.fail("main() skipped the boot check and kept running")

    with pytest.raises(RuntimeError, match="registry invariant violated"):
        asyncio.run(attempt())
    assert rec.built == []


# ------------------------------------------------------ the worker: the drain's life


async def _until(predicate: Any, timeout: float = 5.0) -> None:
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.01)


def _started(rec: Recorder, queue: str) -> list[Any]:
    return [w for w in rec.running if w.kw["task_queue"] == queue]


def _stopped(rec: Recorder, queue: str) -> list[Any]:
    return [w for w in _started(rec, queue) if w.done.is_set()]


@contextlib.asynccontextmanager
async def _serving(rec: Recorder, plan: Any) -> AsyncIterator[asyncio.Task[None]]:
    """``_serve_process`` on a 10 ms drain interval, cancelled on exit; its error is re-raised."""
    task = asyncio.create_task(_worker()._serve_process(_worker().Client(), plan, interval_s=0.01))
    try:
        yield task
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def test_the_drain_serves_from_boot_and_stops_when_no_run_is_left(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    rec.answers = {
        pools.runs_left_query(OLD_HARNESS): [1, 1, 0],
        pools.runs_left_query(OLD_CORE): [0, 0, 0],
    }

    async def scenario() -> None:
        async with _serving(rec, pools.process_boot_plan("sandbox")):
            await _until(lambda: len(_stopped(rec, OLD_HARNESS)) == 1)
            assert len(_started(rec, OLD_HARNESS)) == 1, "the drain was rebuilt after it stopped"
            assert not [w for w in _started(rec, "kroker-sandbox") if w.done.is_set()]
            await asyncio.sleep(0.1)

    with caplog.at_level(logging.INFO):
        asyncio.run(scenario())
    assert any(
        "no run left" in r.getMessage() and OLD_HARNESS in r.getMessage() for r in caplog.records
    )


def test_a_run_arriving_after_the_drain_ended_is_served_again(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    rec.answers = {pools.runs_left_query(OLD_CORE): [0, 0, 0, 2, 2, 2]}

    async def scenario() -> None:
        async with _serving(rec, pools.process_boot_plan("core")):
            await _until(lambda: len(_stopped(rec, OLD_CORE)) == 1)
            await _until(lambda: len(_started(rec, OLD_CORE)) == 2)
            assert not _started(rec, OLD_CORE)[1].done.is_set()
            assert len(_started(rec, "kroker-orchestrator")) == 1
            await asyncio.sleep(0.1)
            assert len(_started(rec, OLD_CORE)) == 2, "a serving drain is not restarted"

    with caplog.at_level(logging.INFO):
        asyncio.run(scenario())
    assert any(
        "2 run(s) left" in r.getMessage() and OLD_CORE in r.getMessage() for r in caplog.records
    )
    assert len([kw for kw in rec.built if kw["task_queue"] == "kroker-orchestrator"]) == 1


def test_an_unknown_count_keeps_the_drain_serving_and_is_logged_once_per_problem(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    rec.answers = {
        pools.runs_left_query(OLD_HARNESS): [_RpcError("visibility is off")],
        pools.runs_left_query(OLD_CORE): [_RpcError("visibility is off")],
    }

    async def scenario() -> None:
        async with _serving(rec, pools.process_boot_plan("sandbox")):
            await _until(lambda: len(rec.queries) >= 40)
            assert _stopped(rec, OLD_HARNESS) == [] and len(rec.built) == 2
            for queue in (OLD_CORE, OLD_HARNESS):
                rec.answers[pools.runs_left_query(queue)] = [_RpcError("gone away")]
            await _until(lambda: len(rec.queries) >= 80)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert sum("visibility is off" in m for m in warnings) == 1, warnings
    assert sum("gone away" in m for m in warnings) == 1, warnings
    assert any(OLD_HARNESS in m for m in warnings), warnings


def test_the_drain_asks_only_what_is_left_on_its_old_queues(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    rec.answers = {
        pools.runs_left_query(OLD_HARNESS): [1],
        pools.runs_left_query(OLD_CORE): [1],
    }

    async def scenario() -> None:
        async with _serving(rec, pools.process_boot_plan("sandbox")):
            await _until(lambda: len(rec.queries) >= 4)

    asyncio.run(scenario())
    assert set(rec.queries) == {
        pools.runs_left_query(OLD_HARNESS),
        pools.runs_left_query(OLD_CORE),
    }


def test_a_process_with_nothing_to_drain_never_counts(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)

    async def scenario() -> None:
        async with _serving(rec, pools.process_boot_plan("eval")):
            await asyncio.sleep(0.1)

    asyncio.run(scenario())
    assert rec.queries == [] and rec.built == []


def test_serve_returns_when_its_workers_return_and_takes_the_supervisor_down(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    rec.answers = {
        pools.runs_left_query(OLD_HARNESS): [1],
        pools.runs_left_query(OLD_CORE): [1],
    }

    async def scenario() -> None:
        async with _serving(rec, pools.process_boot_plan("sandbox")) as task:
            await _until(lambda: len(rec.running) == 2)
            await _until(lambda: len(rec.queries) >= 4)
            for w in _started(rec, "kroker-sandbox"):
                w.done.set()  # the class Worker returns: serve returns, as main() then does
            await asyncio.wait_for(asyncio.shield(task), 5)
            asked = len(rec.queries)
            await asyncio.sleep(0.1)
            assert len(rec.queries) == asked, "the supervisor outlived the workers"

    asyncio.run(scenario())


def test_a_drain_worker_that_returns_on_its_own_ends_the_process_naming_the_queue(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    rec.answers = {
        pools.runs_left_query(OLD_HARNESS): [1],
        pools.runs_left_query(OLD_CORE): [1],
    }

    async def scenario() -> None:
        with pytest.raises(RuntimeError, match=OLD_HARNESS):
            async with _serving(rec, pools.process_boot_plan("sandbox")) as task:
                await _until(lambda: len(rec.running) == 2)
                for w in _started(rec, OLD_HARNESS):
                    w.done.set()  # a dead poller nobody asked to stop
                await asyncio.wait_for(asyncio.shield(task), 5)  # re-raises serve's own error

    asyncio.run(scenario())
    assert len(_started(rec, OLD_HARNESS)) == 1, "a dead drain is not silently rebuilt"


def test_an_unknown_count_neither_stops_a_serving_drain_nor_restarts_a_stopped_one(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    down = _RpcError("down")
    query = pools.runs_left_query(OLD_CORE)

    async def scenario() -> None:
        async with _serving(rec, pools.process_boot_plan("core")):
            rec.answers = {query: [3, down, down, down, down]}
            await _until(lambda: len(rec.queries) >= 4)
            assert _stopped(rec, OLD_CORE) == [] and len(_started(rec, OLD_CORE)) == 1
            # The count answers zero: the drain stops. Then Temporal goes away: it stays stopped.
            rec.answers = {query: [0, *([down] * 60), 1]}
            await _until(lambda: len(_stopped(rec, OLD_CORE)) == 1)
            await asyncio.sleep(0.1)
            assert len(_started(rec, OLD_CORE)) == 1, "an unknown count restarted a stopped drain"
            await _until(lambda: len(_started(rec, OLD_CORE)) == 2)  # the count answers: it is back

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    assert any("down" in r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING)


def test_a_drain_worker_that_died_while_the_count_ran_is_a_death_not_a_stop(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    pools = _pools()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    rec.answers = {pools.runs_left_query(OLD_HARNESS): [1, 0], pools.runs_left_query(OLD_CORE): [0]}
    counts: list[int] = []

    def on_answer(query: str) -> None:
        if query != pools.runs_left_query(OLD_HARNESS):
            return
        counts.append(1)
        if len(counts) == 2:  # it dies while the count that says zero is being answered
            for w in _started(rec, OLD_HARNESS):
                w.dead = _RpcError("poller lost")
                w.done.set()

    rec.on_answer = on_answer

    async def scenario() -> None:
        with pytest.raises(RuntimeError, match=f"{OLD_HARNESS}.*poller lost"):
            async with _serving(rec, pools.process_boot_plan("sandbox")) as task:
                await asyncio.wait_for(asyncio.shield(task), 5)

    asyncio.run(scenario())
    assert len(counts) == 2


def test_a_drain_worker_that_will_not_stop_is_cancelled_and_logged(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    pools = _pools()
    worker = _worker()
    monkeypatch.setattr(pools, "DRAIN_INTERVAL_S", 0.01)
    monkeypatch.setattr(worker, "_SHUTDOWN_TIMEOUT_S", 0.05, raising=False)
    rec.answers = {pools.runs_left_query(OLD_HARNESS): [1, 0], pools.runs_left_query(OLD_CORE): [0]}
    seen: list[int] = []

    def on_answer(query: str) -> None:
        if query == pools.runs_left_query(OLD_HARNESS):
            seen.append(1)
            if len(seen) == 2:
                for w in _started(rec, OLD_HARNESS):
                    w.hang = True  # its shutdown() never returns

    rec.on_answer = on_answer

    async def scenario() -> None:
        async with _serving(rec, pools.process_boot_plan("sandbox")):
            await _until(lambda: len(rec.queries) >= 8)
            assert not _started(rec, "kroker-sandbox")[0].done.is_set(), "the class worker stopped"

    with caplog.at_level(logging.ERROR):
        asyncio.run(scenario())
    assert any("did not stop" in r.getMessage() for r in caplog.records), [
        r.getMessage() for r in caplog.records
    ]


# ------------------------------------------ T220: the sixth process, and a guard that is gone
#
# Until T220 new runs still started on ai-sdlc, and a core process served them from its drain
# worker with every activity registered — sandbox-class work in the core process, refused under
# prod (T203) and warned of elsewhere. New runs start on kroker-orchestrator now, and a run left
# on ai-sdlc routes by class like any other: the guard went with the equality it tested.


def test_all_builds_every_class_both_drains_the_orchestrator_and_is_asked_for_the_stores(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    worker, pools = _worker(), _pools()
    every = _names(worker.get_worker_activities())
    agents = {n for n in every if n.startswith("agent__")}
    monkeypatch.delenv(ENV, raising=False)

    built = _steady_main(rec, 7)
    out = capsys.readouterr().out

    # the class Workers in the classes' order (the orchestrator's apart), the two drains, then
    # the orchestrator's, last of all (G-4)
    assert [kw["task_queue"] for kw in built] == [
        "kroker-light",
        "kroker-llm",
        "kroker-sandbox",
        "kroker-memory",
        OLD_CORE,
        OLD_HARNESS,
        "kroker-orchestrator",
    ]
    light, llm, sandbox, memory, old_core, old_harness, orchestrator = built
    assert _names(light["activities"]) == sorted(pools.LIGHT_ACTIVITIES)
    assert _names(sandbox["activities"]) == sorted(pools.HARNESS_ACTIVITIES)
    assert _names(memory["activities"]) == sorted(pools.MEMORY_ACTIVITIES)
    for kw in (light, llm, sandbox, memory):
        assert kw["workflows"] == [] and kw["activities"]
    # the whole registration with the workflows on the old core queue; the harness set alone on
    # the old harness queue
    assert _wf_names(old_core["workflows"]) == WORKFLOW_NAMES and _names(
        old_core["activities"]
    ) == (every)
    assert _names(old_harness["activities"]) == _names(worker.harness_activities())
    assert old_harness["workflows"] == []
    assert _wf_names(orchestrator["workflows"]) == WORKFLOW_NAMES and _names(
        orchestrator["activities"]
    ) == sorted(agents)
    for kw in built:
        assert kw["identity"].startswith("all@") and "max_concurrent_activities" not in kw
    assert len(rec.janitors) == 1  # the sandbox class runs here
    # every class is registered here, so the board and the ledgers are asked for too (T113)
    assert rec.stores == [
        "check_board_config",
        "check_ledger_config",
        "check_payload_offload_config",
    ]
    assert f"worker running on task queue '{OLD_CORE}' (process=all, drain)" in out
    assert f"worker running on task queue '{OLD_HARNESS}' (process=all, drain)" in out
    assert "worker running on task queue 'kroker-orchestrator' (process=all)" in out


@pytest.mark.parametrize(
    ("kind", "want"),
    [("core", 5), ("sandbox", 2), ("all", 7), ("eval", 0)],
    ids=["core", "sandbox", "all", "empty-class"],
)
def test_under_prod_every_process_boots_and_nothing_speaks_of_new_runs(
    rec: Recorder,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    kind: str,
    want: int,
) -> None:
    worker = _worker()
    monkeypatch.setenv(ENV, kind)
    monkeypatch.setenv("KROKER_PROFILE", "prod")
    monkeypatch.setattr(worker, "check_prod_stores", lambda *_a, **_k: None)  # T113's own refusals

    with caplog.at_level(logging.WARNING):
        _steady_main(rec, want)

    assert not [r for r in caplog.records if "new runs still start" in r.getMessage()]
    if kind == "core":
        assert OLD_CORE in [kw["task_queue"] for kw in rec.built], "the drain is still served"


def test_a_class_may_be_partitioned_from_a_given_registration() -> None:
    worker, pools = _worker(), _pools()
    every = list(worker.get_worker_activities())
    assert worker.activities_of_class(pools.QueueClass.LIGHT, activities=every) == (
        worker.activities_of_class(pools.QueueClass.LIGHT)
    )
