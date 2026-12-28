"""``worker.main()`` wiring, fast tier (027 T203, T220; contracts/worker-boot.md G-1..G-5, R5).

No Temporal server: ``Client``, ``Worker`` and ``worktree_janitor`` are replaced by recorders,
and the slow boot checks (registry, crew CLIs, graph, harness versions) are stubbed so only the
wiring is under test. ``Worker.run()`` and the janitor hang on an Event nobody sets, so ``main()``
sits in steady state until the test cancels it.

Since 027 T220 there is one topology. A boot with nothing named runs every class in one process
(``all``: a Worker per class that has an activity, the two old queues drained, the orchestrator's
Worker last, the janitor); ``KROKER_WORKER_POOL``'s three names map onto the processes they now
are (``core``; ``harness`` is the ``sandbox`` process; ``all``); ``KROKER_WORKER_PROCESS`` names a
process directly, and the two named together is refused. The process shapes themselves — the drain
supervisor above all — are ``tests/test_pools_drain.py``'s.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest

from sdlc.pools import (
    HARNESS_QUEUE_DEFAULT,
    OLD_CORE_QUEUE,
    ProcessKind,
    QueueClass,
    boot_from_env,
)

ENV_POOL = "KROKER_WORKER_POOL"
ENV_PROCESS = "KROKER_WORKER_PROCESS"
ENV_QUEUE = "KROKER_HARNESS_QUEUE"
ENV_CAP = "KROKER_HARNESS_CAP"
ENV_LIGHT = "KROKER_LIGHT_QUEUE"
Q = "pools-q"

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

PROD_STORES = {
    "KROKER_PROFILE": "prod",
    "SDLC_BOARD_BACKEND": "postgres",
    "SDLC_LEDGER_BACKEND": "postgres",
    "SDLC_ARTIFACT_BACKEND": "s3",
    "SDLC_S3_ENDPOINT": "https://rustfs:9000",
    "SDLC_S3_BUCKET": "artifacts",
    "SDLC_S3_PAYLOAD_BUCKET": "payloads",
    "SDLC_S3_ACCESS_KEY": "kroker_worker_harness",
    "SDLC_S3_SECRET_KEY": "secret123",
}


@dataclass
class Recorder:
    connects: list[Any] = field(default_factory=list)
    built: list[dict[str, Any]] = field(default_factory=list)  # build order
    running: list[Any] = field(default_factory=list)  # entered run()
    janitors: list[Any] = field(default_factory=list)


@dataclass
class Boot:
    """What ``main()`` built under one environment: the Workers in build order, the janitor
    starts, and the plan the boot was asked for."""

    built: list[dict[str, Any]]
    janitors: int
    plan: Any

    def by_queue(self) -> dict[str, dict[str, Any]]:
        return {str(kw["task_queue"]): kw for kw in self.built}

    def polled(self) -> list[str]:
        """The class queues of the plan that hold an activity today (a Worker each)."""
        mine = set(classes_with_a_definition())
        return [cls.value for cls in self.plan.queues if cls.value in mine]


@pytest.fixture
def rec(monkeypatch: pytest.MonkeyPatch) -> Iterator[Recorder]:
    from sdlc import worker

    for var in (ENV_POOL, ENV_PROCESS, ENV_QUEUE, ENV_CAP, ENV_LIGHT):
        monkeypatch.delenv(var, raising=False)

    r = Recorder()
    sentinel = object()

    class FakeClient:
        @classmethod
        async def connect(cls, *args: Any, **kwargs: Any) -> object:
            r.connects.append((args, kwargs))
            return sentinel

    class FakeWorker:
        def __init__(self, client: Any, **kwargs: Any) -> None:
            assert client is sentinel
            r.built.append(dict(kwargs))

        async def run(self) -> None:
            r.running.append(self)
            await asyncio.Event().wait()

    async def fake_janitor(client: Any, **kwargs: Any) -> None:
        r.janitors.append(client)
        await asyncio.Event().wait()

    monkeypatch.setattr(worker, "Client", FakeClient)
    monkeypatch.setattr(worker, "Worker", FakeWorker)
    monkeypatch.setattr(worker, "worktree_janitor", fake_janitor)
    # Boot checks are not what is under test (and need a real registry / CLIs).
    monkeypatch.setattr(worker, "validate_registry", lambda *_a, **_k: None)
    monkeypatch.setattr(worker, "load_registry", lambda *_a, **_k: None)
    monkeypatch.setattr(worker, "validate_crew_clis", lambda *_a, **_k: None)
    monkeypatch.setattr(worker, "graph_boot_problems", lambda *_a, **_k: [])
    monkeypatch.setattr(worker, "check_harness_versions", lambda *_a, **_k: None)
    monkeypatch.setattr("sdlc.observability.logfire_setup.configure", lambda *_a, **_k: False)
    yield r


def _names(activities: Any) -> list[str]:
    return sorted(a.__temporal_activity_definition.name for a in activities)


def roles_own_names() -> list[str]:
    """The roles' own activities (``agent__<agent>__<kind>``, built at boot for the registry's
    agents): what the orchestrator's Worker registers in a process that polls the orchestrator."""
    from sdlc import worker

    return [n for n in _names(worker.get_worker_activities()) if n.startswith("agent__")]


def classes_with_a_definition() -> list[str]:
    """The queue classes (the orchestrator's apart: it holds no definition of its own) that hold an
    activity definition today — what a class Worker is built for. The roles' own activities are
    not definitions: they ride the run's queue and are the orchestrator's."""
    from sdlc import worker

    return [
        cls.value
        for cls in QueueClass
        if cls is not QueueClass.ORCHESTRATOR
        and [n for n in _names(worker.activities_of_class(cls)) if not n.startswith("agent__")]
    ]


def _wf_names(workflows: Any) -> set[str]:
    return {w.__name__ for w in workflows}


async def _booted() -> SystemExit | None:
    """``worker.main()`` to its end. A refusal is ``SystemExit``: it is returned here, never
    thrown through the event loop — thrown through it, it escapes ``Future.result()``, and
    asyncio logs the task's exception as never retrieved once the task is collected."""
    from sdlc import worker

    try:
        await worker.main()
    except SystemExit as refusal:
        return refusal
    return None


def _boot(rec: Recorder, monkeypatch: pytest.MonkeyPatch, **env: str) -> Boot:
    """Boot ``worker.main()`` under ``env`` to its steady state.

    How many Workers that is comes from the plan (the authority), not from a number written
    here: one per polled class with an activity, one per drained old queue, and the
    orchestrator's in a process that polls the class. A ``main()`` that stops early re-raises
    its error; one that never reaches the count fails with what it did build.
    """

    for var, value in env.items():
        monkeypatch.setenv(var, value)
    plan = boot_from_env()
    orchestrator = int(QueueClass.ORCHESTRATOR in plan.queues)
    expect = len(Boot([], 0, plan).polled()) + len(plan.drains) + orchestrator

    async def scenario() -> Boot:
        task = asyncio.create_task(_booted())
        try:
            for _ in range(200):
                if task.done() or len(rec.running) >= expect:
                    break
                await asyncio.sleep(0.01)
            if task.done():
                outcome = task.result()  # surface a crash as it is, a refusal as SystemExit
                if isinstance(outcome, SystemExit):
                    raise outcome
            await asyncio.sleep(0.05)  # let the janitor task (if any) start
            assert len(rec.running) == expect, (
                f"expected {expect} running worker(s), got {len(rec.running)} "
                f"(built {[kw.get('task_queue') for kw in rec.built]})"
            )
            return Boot(list(rec.built), len(rec.janitors), plan)
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    return asyncio.run(scenario())


def _refuses(rec: Recorder, monkeypatch: pytest.MonkeyPatch, **env: str) -> str:
    """``main()`` under ``env`` exits before connecting; its message."""

    for var, value in env.items():
        monkeypatch.setenv(var, value)

    async def attempt() -> str:
        try:
            outcome = await asyncio.wait_for(_booted(), timeout=0.5)
        except TimeoutError:
            pytest.fail("main() did not refuse: it booted and kept running")
        if outcome is None:
            pytest.fail("main() did not refuse: it booted and kept running")
        return str(outcome)

    return asyncio.run(attempt())


# ----------------------------------------- 1. nothing named: every class in one process (G-1, G-4)


def test_no_vars_boots_every_class_in_one_process(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from sdlc.task_queue import TASK_QUEUE

    boot = _boot(rec, monkeypatch)
    assert boot.plan.kind is ProcessKind.ALL
    classes = classes_with_a_definition()
    assert {"kroker-light", "kroker-sandbox"} <= set(classes)  # the rig's own precondition

    by_queue = boot.by_queue()
    # a Worker per class that has an activity, on its class queue and nowhere else
    assert sorted(by_queue) == sorted([*classes, OLD_CORE_QUEUE, HARNESS_QUEUE_DEFAULT, TASK_QUEUE])
    for queue in classes:
        assert not by_queue[queue].get("workflows"), queue
        assert by_queue[queue]["activities"], queue
    # the two old queues are served from boot: the whole registration with the workflows on the
    # old core queue (a run started there may schedule anything unrouted), the harness set on the
    # old harness queue
    assert _wf_names(by_queue[OLD_CORE_QUEUE]["workflows"]) == WORKFLOW_NAMES
    assert by_queue[OLD_CORE_QUEUE]["activities"]
    assert not by_queue[HARNESS_QUEUE_DEFAULT].get("workflows")
    assert by_queue[HARNESS_QUEUE_DEFAULT]["activities"]
    # the orchestrator's Worker, on the queue every new run starts on, built last: the workflows,
    # and the roles' own activities (the row below says why)
    assert boot.built[-1]["task_queue"] == TASK_QUEUE == "kroker-orchestrator"
    assert _wf_names(boot.built[-1]["workflows"]) == WORKFLOW_NAMES
    assert _names(boot.built[-1]["activities"]) == roles_own_names()
    assert boot.janitors == 1  # the sandbox class runs here, so the janitor does
    assert f"worker running on task queue '{TASK_QUEUE}'" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("named", "kind"),
    [
        pytest.param({}, "all", id="nothing-named"),
        pytest.param({ENV_POOL: "core"}, "core", id="core"),
        pytest.param({ENV_POOL: "harness", ENV_QUEUE: Q}, "sandbox", id="harness"),
    ],
)
def test_every_worker_of_a_boot_names_its_process(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, named: dict[str, str], kind: str
) -> None:
    boot = _boot(rec, monkeypatch, **named)

    identity = f"{kind}@{socket.gethostname()}:{os.getpid()}"
    assert {kw["identity"] for kw in boot.built} == {identity}


def test_a_class_with_no_activity_yet_gets_no_worker_and_the_boot_says_so(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    boot = _boot(rec, monkeypatch)
    by_queue = boot.by_queue()
    quiet = [
        cls.value
        for cls in QueueClass
        if cls is not QueueClass.ORCHESTRATOR and cls.value not in classes_with_a_definition()
    ]
    assert not set(by_queue) & set(quiet)
    out = capsys.readouterr().out
    for queue in quiet:
        assert f"worker on task queue '{queue}' (process=all)" in out, queue
        assert "holds no activity yet" in out


# ------------- 1b. the roles' own activities ride the run's queue (owner ruling, 2026-12-24)
#
# pydantic-ai's TemporalDurability schedules ``agent__<agent>__<kind>`` from a config fixed on the
# host, so no call site can route them: in a routed run they ride the run's own queue, which is
# where every new run starts. The orchestrator's Worker therefore registers the roles' own
# activities of the classes its process polls (today all 19 roles are kroker-llm, polled by core
# and all), and the class Workers register the definitions alone: kroker-llm keeps its 6 tool-less
# calls. A run on any other queue is served by its own worker, as it always was.


@pytest.mark.parametrize("named", [{}, {ENV_POOL: "core"}], ids=["nothing-named", "core"])
def test_the_orchestrator_s_worker_registers_the_roles_own_activities_and_nothing_else(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, named: dict[str, str]
) -> None:
    from sdlc.pools import LLM_ACTIVITIES
    from sdlc.task_queue import TASK_QUEUE

    boot = _boot(rec, monkeypatch, **named)
    by_queue = boot.by_queue()
    own = roles_own_names()
    assert len(own) > 100, "the rig's own precondition: the 19 roles' activities are registered"

    assert _names(by_queue[TASK_QUEUE]["activities"]) == own
    for queue, kw in by_queue.items():
        if queue == OLD_CORE_QUEUE:
            continue  # the old core queue's drain serves the whole registration, by its definition
        if queue != TASK_QUEUE:
            assert not [n for n in _names(kw["activities"]) if n.startswith("agent__")], queue
    assert _names(by_queue[QueueClass.LLM.value]["activities"]) == sorted(LLM_ACTIVITIES)
    assert set(own) <= set(_names(by_queue[OLD_CORE_QUEUE]["activities"]))


# ------------------------------------------------ 2. the old names map onto the processes


def test_all_under_the_pool_name_is_the_boot_with_nothing_named(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    boot = _boot(rec, monkeypatch, **{ENV_POOL: "all"})

    assert boot.plan.kind is ProcessKind.ALL
    assert boot.janitors == 1
    assert boot.built[-1]["task_queue"] == "kroker-orchestrator"
    assert {OLD_CORE_QUEUE, HARNESS_QUEUE_DEFAULT} <= set(boot.by_queue())


def test_core_under_the_pool_name_boots_the_core_process_and_no_janitor(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdlc.task_queue import TASK_QUEUE

    boot = _boot(rec, monkeypatch, **{ENV_POOL: "core", ENV_QUEUE: Q})

    assert boot.plan.kind is ProcessKind.CORE
    assert sorted(boot.by_queue()) == sorted([*boot.polled(), OLD_CORE_QUEUE, TASK_QUEUE])
    assert Q not in boot.by_queue(), "the core process drains its own old queue alone"
    assert boot.built[-1]["task_queue"] == TASK_QUEUE
    assert _wf_names(boot.built[-1]["workflows"]) == WORKFLOW_NAMES
    assert boot.janitors == 0


def test_harness_under_the_pool_name_boots_the_sandbox_process(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    boot = _boot(rec, monkeypatch, **{ENV_POOL: "harness", ENV_QUEUE: Q})

    assert boot.plan.kind is ProcessKind.SANDBOX
    assert sorted(boot.by_queue()) == sorted([Q, QueueClass.SANDBOX.value])
    assert not boot.by_queue()[QueueClass.SANDBOX.value].get("workflows")
    assert boot.janitors == 1


def test_the_default_sentinel_under_the_harness_name_drains_the_documented_queue(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    boot = _boot(rec, monkeypatch, **{ENV_POOL: "harness", ENV_QUEUE: "default"})

    assert sorted(boot.by_queue()) == [HARNESS_QUEUE_DEFAULT, QueueClass.SANDBOX.value]


@pytest.mark.parametrize(
    "process", [kind.value for kind in ProcessKind if kind is not ProcessKind.ALL]
)
def test_kroker_worker_process_still_names_a_process_directly(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, process: str
) -> None:
    boot = _boot(rec, monkeypatch, **{ENV_PROCESS: process, ENV_QUEUE: Q})

    assert boot.plan.kind is ProcessKind(process)
    polled = boot.polled()
    drains = list(boot.plan.drains)
    orchestrator = (
        [QueueClass.ORCHESTRATOR.value] if QueueClass.ORCHESTRATOR in boot.plan.queues else []
    )
    assert sorted(boot.by_queue()) == sorted([*polled, *drains, *orchestrator])
    assert boot.janitors == int(process == ProcessKind.SANDBOX.value)


# ------------------------------------------------------- 3. the cap: the sandbox class alone


@pytest.mark.parametrize(
    "named",
    [
        pytest.param({}, id="nothing-named"),
        pytest.param({ENV_POOL: "all"}, id="pool=all"),
        pytest.param({ENV_POOL: "harness", ENV_QUEUE: Q}, id="pool=harness"),
        pytest.param({ENV_PROCESS: "sandbox", ENV_QUEUE: Q}, id="process=sandbox"),
    ],
)
def test_the_cap_limits_the_sandbox_class_worker_and_the_old_harness_drain_alone(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, named: dict[str, str]
) -> None:
    boot = _boot(rec, monkeypatch, **named, **{ENV_CAP: "2"})

    assert boot.plan.cap == 2
    old_harness = [queue for queue in boot.plan.drains if queue != OLD_CORE_QUEUE]
    assert old_harness, "a boot with the sandbox class drains an old harness queue"
    sandbox_work = {QueueClass.SANDBOX.value, *old_harness}
    for queue, kw in boot.by_queue().items():
        capped = "max_concurrent_activities" in kw
        if queue in sandbox_work:
            assert capped and kw["max_concurrent_activities"] == 2, queue
        else:
            assert not capped, f"{queue} is not sandbox-class work and is capped"


def test_a_cap_in_a_process_without_the_sandbox_class_is_ignored_with_a_warning(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv(ENV_POOL, "core")
    with caplog.at_level(logging.WARNING, logger="sdlc.pools"):
        boot = _boot(rec, monkeypatch, **{ENV_CAP: "2"})

    assert boot.plan.cap is None
    assert not any("max_concurrent_activities" in kw for kw in boot.built)
    assert "KROKER_HARNESS_CAP=2 is ignored in the core process" in caplog.text


# ------------------------------------------------------ 4. refusals (G-2): before a connect

REFUSALS = [
    pytest.param({ENV_POOL: "sidecar"}, ENV_POOL, id="bogus-pool-name"),
    pytest.param({ENV_PROCESS: "sidecar"}, ENV_PROCESS, id="bogus-process-name"),
    pytest.param({ENV_POOL: "all", ENV_PROCESS: "core"}, ENV_PROCESS, id="named-twice"),
    pytest.param({ENV_CAP: "0"}, ENV_CAP, id="cap-zero"),
    pytest.param({ENV_CAP: "-1"}, ENV_CAP, id="cap-negative"),
    pytest.param({ENV_CAP: "two"}, ENV_CAP, id="cap-not-a-number"),
    pytest.param({ENV_QUEUE: "bad name"}, ENV_QUEUE, id="queue-not-a-name"),
    pytest.param({ENV_LIGHT: "off"}, ENV_LIGHT, id="light-queue-renamed"),
    pytest.param({ENV_LIGHT: "kroker-light"}, ENV_LIGHT, id="light-queue-named"),
    pytest.param({ENV_QUEUE: "kroker-light"}, ENV_QUEUE, id="drain-names-a-polled-class"),
    pytest.param({ENV_QUEUE: "kroker-llm"}, ENV_QUEUE, id="drain-names-the-llm-class"),
    pytest.param({ENV_QUEUE: "ai-sdlc"}, ENV_QUEUE, id="drain-names-the-old-core-queue"),
]


@pytest.mark.parametrize(("env", "var"), REFUSALS)
def test_refusals_exit_before_connecting(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, env: dict[str, str], var: str
) -> None:
    message = _refuses(rec, monkeypatch, **env)

    assert var in message
    assert rec.connects == [], "a refusal must happen before Client.connect"
    assert rec.built == []


@pytest.mark.parametrize(
    "env",
    [
        pytest.param({ENV_POOL: "sidecar"}, id="bogus-pool-name"),
        pytest.param({ENV_POOL: "all", ENV_PROCESS: "core"}, id="named-twice"),
        pytest.param({ENV_CAP: "0"}, id="cap-zero"),
        pytest.param({ENV_LIGHT: "off"}, id="light-queue-renamed"),
    ],
)
def test_refusal_has_no_side_effects_before_it(
    rec: Recorder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    env: dict[str, str],
) -> None:
    _refuses(rec, monkeypatch, **env)

    assert "worker running" not in capsys.readouterr().out
    assert rec.built == [], "no Worker may be built before a refusal"
    assert rec.running == []
    assert rec.janitors == [], "the janitor must not start before a refusal"


# ---------------------------------------------- 5. the janitor, and the boot checks (G-1)


@pytest.mark.parametrize(
    "named",
    [
        pytest.param({}, id="nothing-named"),
        pytest.param({ENV_POOL: "harness", ENV_QUEUE: Q}, id="harness"),
    ],
)
def test_janitor_receives_the_connected_client(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, named: dict[str, str]
) -> None:
    from sdlc import worker

    returned: list[object] = []
    fake_connect = worker.Client.connect

    async def recording_connect(*args: Any, **kwargs: Any) -> object:
        client = await fake_connect(*args, **kwargs)
        returned.append(client)
        return client

    monkeypatch.setattr(worker.Client, "connect", staticmethod(recording_connect))

    boot = _boot(rec, monkeypatch, **named)

    assert boot.janitors == 1
    assert len(returned) == 1
    assert rec.janitors[0] is returned[0]


@pytest.mark.parametrize(
    "named",
    [
        pytest.param({}, id="nothing-named"),
        pytest.param({ENV_POOL: "all"}, id="all"),
        pytest.param({ENV_POOL: "core", ENV_QUEUE: Q}, id="core"),
        pytest.param({ENV_POOL: "harness", ENV_QUEUE: Q}, id="harness"),
        pytest.param({ENV_PROCESS: "repo-read"}, id="process"),
    ],
)
def test_boot_checks_still_run_in_every_shape(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, named: dict[str, str]
) -> None:
    from sdlc import worker

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("registry invariant violated")

    monkeypatch.setattr(worker, "validate_registry", boom)
    for var, value in named.items():
        monkeypatch.setenv(var, value)

    async def attempt() -> None:
        try:
            await asyncio.wait_for(_booted(), timeout=0.5)
        except TimeoutError:
            pytest.fail("main() skipped the boot check and kept running")

    with pytest.raises(RuntimeError, match="registry invariant violated"):
        asyncio.run(attempt())

    assert rec.built == [], "a failed boot check must not leave a Worker built"
    assert rec.janitors == []


# ------------------------------ 6. the store checks follow the process that opens them (027 T113)
#
# The sandbox process registers the harness activities and the janitor, and none of them opens the
# board or a ledger (their import closure constructs no store). So under the prod profile, where
# both stores are Postgres, it boots without KROKER_DATA_DSN_SYSTEM: the prod stack's
# worker-harness carries none, and asking for it there killed that pool at boot (found by the
# reviewer gate of T113). The core process, and ``all``, are still asked for it.


def test_the_sandbox_process_boots_under_prod_stores_without_the_system_dsn(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key, value in PROD_STORES.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("KROKER_DATA_DSN_SYSTEM", raising=False)

    boot = _boot(rec, monkeypatch, **{ENV_POOL: "harness", ENV_QUEUE: Q})

    assert len(rec.connects) == 1, "the sandbox process did not reach Client.connect"
    assert sorted(boot.by_queue()) == sorted([Q, QueueClass.SANDBOX.value])
    assert boot.janitors == 1


@pytest.mark.parametrize(
    "named", [{}, {ENV_POOL: "all"}, {ENV_POOL: "core"}], ids=["nothing", "all", "core"]
)
def test_a_boot_that_opens_the_stores_refuses_prod_stores_without_the_system_dsn(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, named: dict[str, str]
) -> None:
    for key, value in PROD_STORES.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("KROKER_DATA_DSN_SYSTEM", raising=False)
    for var, value in named.items():
        monkeypatch.setenv(var, value)

    with pytest.raises(SystemExit) as excinfo:
        _boot(rec, monkeypatch)
    assert "KROKER_DATA_DSN_SYSTEM" in str(excinfo.value)
    assert rec.connects == [] and rec.built == []


# --------------------------------------- 7. T203's guard on `core` went with the equality it tested


def test_a_core_boot_under_prod_boots_and_says_nothing_of_new_runs(
    rec: Recorder, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # Until T220 new runs still started on ai-sdlc, and a core process served them from its drain
    # worker with every activity registered — under prod that was refused (T203), elsewhere
    # warned. New runs start on kroker-orchestrator, and a run left on ai-sdlc routes by class
    # like any other; there is nothing left for the guard to test.
    for key, value in PROD_STORES.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("KROKER_DATA_DSN_SYSTEM", "postgresql://kroker:secret@postgres:5432/kroker")

    with caplog.at_level(logging.WARNING):
        boot = _boot(rec, monkeypatch, **{ENV_POOL: "core"})

    assert OLD_CORE_QUEUE in boot.by_queue(), "the core process still drains its old queue"
    assert "new runs still start" not in caplog.text


# ------------------------------------------------------ 8. the 024 pool builders are gone


def test_the_024_pool_builders_and_the_guard_are_gone() -> None:
    from sdlc import worker

    for name in (
        "_build_workers",
        "core_activities",
        "light_activities",
        "_early_core_process_problem",
    ):
        assert not hasattr(worker, name), name
