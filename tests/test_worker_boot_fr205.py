"""025 Part B infra repair (T020 STOP finding): the worker must BOOT with
the FR-205 activity set.

The compose core worker crash-looped at boot (preflight.md SS4):
temporalio rejects a sync ``@activity.defn`` — ``paths_exist``, arrived
with 023 FR-205 (cbbf6f02) — unless the Worker carries an
``activity_executor``. The boot tests intercept ``worker.Worker`` with a
FakeWorker that skips temporalio's __init__ validation, so no test ever
constructed a real Worker with the production activity sets — the
regression rode from 023 into the fleet image untouched (H7's blind spot:
no real worker boot since the pools landed).

Since 027 T220 every boot is a worker process. These tests construct REAL
Workers through ``worker._construct_process`` — the one constructor
``_serve_process`` (hence ``worker.main``) builds from: the class Workers,
the drains' builders, the orchestrator's — against a local Temporal
environment, in every shape an operator can name. Construction itself is
the assertion: the failure was at Worker.__init__.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

pytestmark = [pytest.mark.temporal, pytest.mark.asyncio]

from sdlc.pools import OLD_CORE_QUEUE, QueueClass, boot_from_env  # noqa: E402
from sdlc.worker import _construct_process, activities_of_class, get_worker_activities  # noqa: E402

SHAPES = [
    pytest.param({}, id="nothing-named"),
    pytest.param({"KROKER_WORKER_POOL": "all"}, id="pool=all"),
    pytest.param({"KROKER_WORKER_POOL": "core"}, id="pool=core"),
    pytest.param(
        {"KROKER_WORKER_POOL": "harness", "KROKER_HARNESS_QUEUE": "fleet-boot-q"},
        id="pool=harness",
    ),
    pytest.param({"KROKER_WORKER_PROCESS": "repo-read"}, id="process=empty-class"),
]


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Every real Worker the boot constructs, by the keywords it was constructed with."""
    from sdlc import worker

    record: list[dict[str, Any]] = []

    class Recording(Worker):
        def __init__(self, client: Any, **kwargs: Any) -> None:
            super().__init__(client, **kwargs)  # temporalio's own validation happens here
            record.append(kwargs)

    monkeypatch.setattr(worker, "Worker", Recording)
    return record


def _names(activities: Any) -> set[str]:
    return {a.__temporal_activity_definition.name for a in activities}


def _construct_everything(client: Any, plan: Any) -> None:
    """What ``main`` would run for ``plan``, in its order: the class Workers, every drain, then
    the orchestrator's."""
    workers, drains, orchestrator = _construct_process(client, plan, ThreadPoolExecutor())
    assert workers  # a class Worker, or the stand-in for a class without an activity
    assert all(worker is not None for worker, _ in drains.values())
    assert (orchestrator is not None) == (QueueClass.ORCHESTRATOR in plan.queues)


@pytest.mark.parametrize("named", SHAPES)
async def test_every_boot_constructs_real_workers_with_the_fr205_activity_set(
    built: list[dict[str, Any]], named: dict[str, str]
) -> None:
    """The production path constructs under temporalio's own validation — including the
    sync paths_exist. Against the unfixed code this raised 'Activity paths_exist is not async so
    an activity_executor must be present' at construction."""
    assert any(getattr(a, "__name__", "") == "paths_exist" for a in get_worker_activities()), (
        "the FR-205 activity left the default registration — test needs updating"
    )
    plan = boot_from_env(named)
    async with await WorkflowEnvironment.start_local() as env:
        _construct_everything(env.client, plan)

    # one real Worker per class that has an activity, per drained old queue, and the
    # orchestrator's where the process polls the class; each carries an executor
    polled = sum(
        1
        for cls in plan.queues
        if cls is not QueueClass.ORCHESTRATOR
        # a class Worker is built for definitions; the roles' own ride the run's queue
        and [
            n
            for n in (a.__temporal_activity_definition.name for a in activities_of_class(cls))
            if not n.startswith("agent__")
        ]
    )
    expect = polled + len(plan.drains) + (QueueClass.ORCHESTRATOR in plan.queues)
    assert len(built) == expect
    assert all(kw.get("activity_executor") is not None for kw in built)


@pytest.mark.parametrize("named", SHAPES[:4])
async def test_the_sync_activity_is_registered_where_its_class_runs_and_on_the_old_core_drain(
    built: list[dict[str, Any]], named: dict[str, str]
) -> None:
    """``paths_exist`` is a light-class activity: it sits in the ``kroker-light`` Worker (and so
    in every process that polls that class), and in the old core queue's drain, which serves the
    whole registration; in no other — not the sandbox class's, not the old harness queue's — and
    the orchestrator's Worker registers the roles' own activities alone, no definition."""
    plan = boot_from_env(named)
    async with await WorkflowEnvironment.start_local() as env:
        _construct_everything(env.client, plan)

    by_queue = {str(kw["task_queue"]): _names(kw["activities"]) for kw in built}
    light = QueueClass.LIGHT.value
    for queue, names in by_queue.items():
        if queue in (light, OLD_CORE_QUEUE):
            assert "paths_exist" in names, queue
        else:
            assert "paths_exist" not in names, queue
    assert (light in by_queue) == (QueueClass.LIGHT in plan.queues)
    if QueueClass.ORCHESTRATOR in plan.queues:
        own = by_queue[QueueClass.ORCHESTRATOR.value]
        assert own and all(name.startswith("agent__") for name in own)
