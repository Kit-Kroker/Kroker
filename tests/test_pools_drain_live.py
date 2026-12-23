"""The live rows of the drain (027 T203): on a real Temporal server, not on recorders.

``temporal``: the visibility count, the drain's stop and restart, and a process of an empty class
— on the SDK's dev server (``WorkflowEnvironment.start_local``; the time-skipping test server
implements no visibility). ``docker``: the same count on the server the prod stack pins, from its
own admin-tools image. Both tiers are opt-in (``pyproject.toml``); the fast tier's rows are
``tests/test_pools_drain.py``. The workflows and the activity live here, importable by name.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
import re
import subprocess
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from temporalio import activity, workflow

OLD_CORE = "ai-sdlc"
OLD_HARNESS = "ai-sdlc-harness"


def _pools() -> Any:
    return importlib.import_module("sdlc.pools")


def _worker() -> Any:
    return importlib.import_module("sdlc.worker")


PINGS: list[int] = []


@activity.defn(name="t203_ping")
def t203_ping() -> int:
    PINGS.append(time.monotonic())
    return len(PINGS)


@workflow.defn
class Waiter:
    def __init__(self) -> None:
        self.go = False

    @workflow.run
    async def run(self, name: str) -> str:
        await workflow.wait_condition(lambda: self.go)
        return name

    @workflow.signal
    async def release(self) -> None:
        self.go = True


@workflow.defn
class PingRun:
    """A run that schedules one ``t203_ping`` on the queue it is given, then waits."""

    def __init__(self) -> None:
        self.go = False

    @workflow.run
    async def run(self, queue: str) -> int:
        n = await workflow.execute_activity(
            "t203_ping", task_queue=queue, schedule_to_close_timeout=timedelta(seconds=180)
        )
        await workflow.wait_condition(lambda: self.go)
        return n

    @workflow.signal
    async def release(self) -> None:
        self.go = True


def _test_worker(client: Any, queue: str) -> Any:
    from temporalio.worker import UnsandboxedWorkflowRunner, Worker

    return Worker(
        client,
        task_queue=queue,
        workflows=[Waiter, PingRun],
        workflow_runner=UnsandboxedWorkflowRunner(),
    )


async def _fresh_pollers(client: Any, queue: str) -> int:
    pools = _pools()
    try:
        return await pools.require_harness_poller(client, queue, timeout_s=5)
    except pools.HarnessQueueUnpolled:
        return 0


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_live_the_count_is_the_open_runs_started_on_the_queue() -> None:
    from temporalio.client import Client
    from temporalio.testing import WorkflowEnvironment

    pools = _pools()
    async with (
        await WorkflowEnvironment.start_local() as env,
        _test_worker(env.client, OLD_CORE),
        _test_worker(env.client, OLD_HARNESS),
        _test_worker(env.client, "kroker-orchestrator"),
    ):
        client: Client = env.client
        old = await client.start_workflow(Waiter.run, "old", id="t203-old", task_queue=OLD_CORE)
        new = await client.start_workflow(
            Waiter.run, "new", id="t203-new", task_queue="kroker-orchestrator"
        )
        direct = await client.start_workflow(
            Waiter.run, "direct", id="t203-direct", task_queue=OLD_HARNESS
        )
        gone = await client.start_workflow(Waiter.run, "gone", id="t203-gone", task_queue=OLD_CORE)
        await gone.signal(Waiter.release)
        await gone.result()

        counted = await pools.count_runs_left(client, (OLD_CORE, OLD_HARNESS))

        assert counted == {
            OLD_CORE: pools.RunsLeft(queue=OLD_CORE, left=1, problem=""),
            OLD_HARNESS: pools.RunsLeft(queue=OLD_HARNESS, left=1, problem=""),
        }, counted
        await old.signal(Waiter.release)
        await old.result()
        counted = await pools.count_runs_left(client, (OLD_CORE, OLD_HARNESS))
        assert counted[OLD_CORE].left == 0
        assert counted[OLD_HARNESS].left == 1, "a run started on the activity queue itself counts"
        for handle in (new, direct):
            await handle.signal(Waiter.release)
        await asyncio.gather(new.result(), direct.result())
        counted = await pools.count_runs_left(client, (OLD_CORE, OLD_HARNESS))
        assert {q: c.left for q, c in counted.items()} == {OLD_CORE: 0, OLD_HARNESS: 0}


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_live_the_drain_stops_polling_and_starts_again(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from temporalio.client import Client
    from temporalio.testing import WorkflowEnvironment

    pools, worker = _pools(), _worker()
    monkeypatch.setattr(worker, "harness_activities", lambda: [t203_ping])
    monkeypatch.setattr(worker, "worktree_janitor", lambda *_a, **_k: _never())
    PINGS.clear()

    async with (
        await WorkflowEnvironment.start_local() as env,
        _test_worker(env.client, OLD_CORE),
        _test_worker(env.client, "kroker-orchestrator"),
    ):
        client: Client = env.client
        old = await client.start_workflow(Waiter.run, "old", id="t203-old", task_queue=OLD_CORE)
        with caplog.at_level(logging.INFO):
            serve = asyncio.create_task(
                worker._serve_process(client, pools.process_boot_plan("sandbox"), interval_s=0.5)
            )
            try:
                async with asyncio.timeout(60):
                    while not await _fresh_pollers(client, OLD_HARNESS):
                        await asyncio.sleep(0.2)
                first = await client.start_workflow(
                    PingRun.run, OLD_HARNESS, id="t203-first", task_queue=OLD_CORE
                )
                async with asyncio.timeout(60):
                    while not PINGS:
                        await asyncio.sleep(0.1)
                await first.signal(PingRun.release)
                await first.result()

                await old.signal(Waiter.release)
                await old.result()
                async with asyncio.timeout(60):
                    while not any(
                        "no run left" in r.getMessage() and OLD_HARNESS in r.getMessage()
                        for r in caplog.records
                    ):
                        await asyncio.sleep(0.2)
                await asyncio.sleep(1)  # the poller's last long poll is gone

                stranded = await client.start_workflow(
                    PingRun.run, OLD_HARNESS, id="t203-stranded", task_queue="kroker-orchestrator"
                )
                await asyncio.sleep(4)
                assert PINGS == [PINGS[0]], "the old queue was served after its drain ended"

                late = await client.start_workflow(
                    Waiter.run, "late", id="t203-late", task_queue=OLD_CORE
                )
                async with asyncio.timeout(60):
                    while len(PINGS) < 2:
                        await asyncio.sleep(0.1)
                await stranded.signal(PingRun.release)
                await late.signal(Waiter.release)
                await asyncio.gather(stranded.result(), late.result())
            finally:
                serve.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await serve


async def _never() -> None:
    await asyncio.Event().wait()


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_live_a_process_of_an_empty_class_boots_polls_nothing_and_stops_cleanly() -> None:
    """The SDK refuses a Worker with nothing registered (027 T203's review, C1): the process holds
    the class without one, and nothing it builds raises."""
    from temporalio.client import Client
    from temporalio.testing import WorkflowEnvironment

    pools, worker = _pools(), _worker()
    async with await WorkflowEnvironment.start_local() as env:
        client: Client = env.client
        serve = asyncio.create_task(worker._serve_process(client, pools.process_boot_plan("eval")))
        try:
            await asyncio.sleep(3)
            assert not serve.done(), "the process ended instead of waiting"
            assert await _fresh_pollers(client, "kroker-eval") == 0, "something polls the class"
        finally:
            serve.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await serve
        assert serve.cancelled()


@pytest.mark.docker
@pytest.mark.asyncio
async def test_docker_the_pinned_server_counts_runs_by_task_queue() -> None:
    """What the drain rests on, on the server the prod stack pins: the visibility count accepts
    `TaskQueue`. The image is the pin's own admin tools, which carry the CLI's dev server."""
    from temporalio.client import Client

    pools = _pools()
    compose = Path("docker-compose.prod.yml").read_text(encoding="utf-8")
    pin = re.search(r"image: temporalio/admin-tools:([0-9.]+)", compose)
    assert pin, "no admin-tools pin in docker-compose.prod.yml"
    name = f"t203-pinned-{uuid.uuid4().hex[:8]}"
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            name,
            "-p",
            "127.0.0.1::7233",
            f"temporalio/admin-tools:{pin.group(1)}",
            "temporal",
            "server",
            "start-dev",
            "--ip",
            "0.0.0.0",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    try:
        port = subprocess.run(
            ["docker", "port", name, "7233"], capture_output=True, text=True, check=True
        )
        host = port.stdout.strip().splitlines()[0]
        client: Client | None = None
        async with asyncio.timeout(60):
            while client is None:
                try:
                    client = await Client.connect(host)
                except Exception:  # noqa: BLE001 -- the server is still starting
                    await asyncio.sleep(0.5)
        assert client is not None
        async with _test_worker(client, OLD_CORE), _test_worker(client, OLD_HARNESS):
            old = await client.start_workflow(
                Waiter.run, "old", id=f"{name}-old", task_queue=OLD_CORE
            )
            direct = await client.start_workflow(
                Waiter.run, "direct", id=f"{name}-direct", task_queue=OLD_HARNESS
            )
            counted = await pools.count_runs_left(client, (OLD_CORE, OLD_HARNESS))
            assert counted == {
                OLD_CORE: pools.RunsLeft(queue=OLD_CORE, left=1, problem=""),
                OLD_HARNESS: pools.RunsLeft(queue=OLD_HARNESS, left=1, problem=""),
            }, counted
            for handle in (old, direct):
                await handle.signal(Waiter.release)
            await asyncio.gather(old.result(), direct.result())
            left = (await pools.count_runs_left(client, (OLD_CORE,)))[OLD_CORE].left
            assert left == 0
    finally:
        subprocess.run(["docker", "stop", name], capture_output=True, check=False)
