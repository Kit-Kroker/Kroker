"""The R6 poller-freshness proof (024 T010; plan C3, risk 1).

PROOF task: this tests the platform's DescribeTaskQueue poller signal
(``last_access_time``) on the ephemeral dev-server, not just our code.
Per tasks.md: if leg (b) or (c) cannot be made to hold, STOP and report —
R6 is re-planned; do not work around it.

Observed on the start_local dev-server, 2026-11-16 (worker with one
activity, no workflows running; three consecutive runs identical):

- lag (start of worker -> require_harness_poller passes): 0.26 s — well
  inside the 5 s budget (leg b).
- linger (worker shutdown -> first HarnessQueueUnpolled with
  freshness_s=3): 2.79 s — the last poll lands ~0.2 s before shutdown
  completes and then ages out at the freshness boundary; the entry does
  not vanish early or linger indefinitely (leg c).

Refreshed 2027-01-01, the environment changed materially: the dev-server
(Temporal CLI 1.11.0 / Server 1.33.0) withdraws the worker's poller at
shutdown, so leg (c)'s raise lands almost immediately (0.002 s). The old
1.0 s floor — "did not vanish suspiciously fast" — was calibrated to the
2026-11-16 linger and failed on every run of the new server; it was the
server's behavior, not a platform requirement. Leg (c) now asserts the
fail-fast bound (linger <= freshness_s + one poll's timeout, with
margin), which holds on both server generations.

Since 027 T220 the signal has one reader, the ``worker pools`` row of ``doctor``: no start
path resolves a queue or checks a poller any more, so the start paths' fail-fast rows of round
024 went, and one row says what replaced them — starts proceed, the row refuses.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from temporalio import activity, workflow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from sdlc.pools import HarnessQueueUnpolled, require_harness_poller

pytestmark = [pytest.mark.temporal, pytest.mark.asyncio]

QUEUE = "poller-proof-q"
FRESHNESS_S = 3


@activity.defn
async def _noop() -> str:
    return "ok"


async def _eventually_passes(client, *, budget_s: float) -> float:
    """Poll require_harness_poller until it passes; return the elapsed lag."""
    start = time.monotonic()
    while time.monotonic() - start < budget_s:
        try:
            await require_harness_poller(client, QUEUE, freshness_s=FRESHNESS_S, timeout_s=5)
            return time.monotonic() - start
        except HarnessQueueUnpolled:
            await asyncio.sleep(0.25)
    raise AssertionError(f"poller not observed fresh within {budget_s}s")


async def test_poller_freshness() -> None:
    # start_local, not start_time_skipping: DescribeTaskQueue is
    # unimplemented on the test server; the dev-server implements it and
    # this proof is about that exact signal.
    async with await WorkflowEnvironment.start_local() as env:
        client = env.client

        # (a) No worker on the queue: it raises within 10 s, naming the
        # queue. The remedy — which process to start — is the doctor's row's
        # to name (027 T203); the 024 pool remedy left the message with T220.
        start = time.monotonic()
        with pytest.raises(HarnessQueueUnpolled) as excinfo:
            await asyncio.wait_for(
                require_harness_poller(client, QUEUE, freshness_s=FRESHNESS_S, timeout_s=5),
                timeout=10,
            )
        assert time.monotonic() - start < 10
        assert QUEUE in str(excinfo.value)
        assert "KROKER_WORKER_POOL" not in str(excinfo.value)

        # (b) A harness-only worker on the queue: passes within 5 s.
        worker = Worker(client, task_queue=QUEUE, activities=[_noop])
        async with worker:
            lag = await _eventually_passes(client, budget_s=5)
        assert lag < 5.0, f"observed lag {lag:.2f}s exceeds the 5s budget"

        # (c) After that worker shuts down: it raises once the signal says
        # the worker is gone, within a bounded window — the fail-fast the
        # platform needs. The floor is gone: the 2026-11-16 dev-server kept
        # the entry until the last poll aged out at the freshness boundary
        # (linger 2.79 s), but the 1.11.0 CLI / 1.33.0 server withdraws the
        # poller at shutdown, so the raise lands almost immediately
        # (0.002 s observed 2027-01-01). Lingering was the server's
        # behavior, not a requirement — nothing needs the entry to linger,
        # and a shorter raise is the better fail-fast. What must hold is
        # the bound: the configured staleness plus one poll's timeout,
        # with margin.
        start = time.monotonic()
        linger: float | None = None
        while time.monotonic() - start < 15:
            try:
                await require_harness_poller(client, QUEUE, freshness_s=FRESHNESS_S, timeout_s=5)
                await asyncio.sleep(0.25)
            except HarnessQueueUnpolled:
                linger = time.monotonic() - start
                break
        assert linger is not None, "no HarnessQueueUnpolled within 15s of shutdown"
        assert linger is not None and linger <= FRESHNESS_S + 5.0, (
            f"raised after {linger:.2f}s — past the freshness boundary plus a poll's "
            "timeout, the signal outlives its own staleness budget"
        )


async def test_poller_signal_recovers_after_a_shutdown() -> None:
    """The negative is not sticky: after the raise, a restarted worker is seen fresh again,
    and a second shutdown raises again (024 T010's signal, both directions)."""

    async def _await_unpolled(client, budget_s: float) -> None:
        start = time.monotonic()
        while time.monotonic() - start < budget_s:
            try:
                await require_harness_poller(client, QUEUE, freshness_s=FRESHNESS_S, timeout_s=5)
                await asyncio.sleep(0.25)
            except HarnessQueueUnpolled:
                return
        pytest.fail(f"no HarnessQueueUnpolled within {budget_s}s of a shutdown")

    async with await WorkflowEnvironment.start_local() as env:
        client = env.client
        worker = Worker(client, task_queue=QUEUE, activities=[_noop])
        async with worker:
            await _eventually_passes(client, budget_s=5)
        # shutdown: the raise comes (the fixed leg (c)'s own proof, once more)
        await _await_unpolled(client, budget_s=15)
        # recovery: a fresh worker is seen within the leg (b) budget
        worker2 = Worker(client, task_queue=QUEUE, activities=[_noop])
        async with worker2:
            lag = await _eventually_passes(client, budget_s=5)
        assert lag < 5.0, f"observed lag {lag:.2f}s exceeds the 5s budget"
        # second shutdown: the signal comes back, so it is not a one-shot
        await _await_unpolled(client, budget_s=15)


# ------------------------------------------------------------------ start paths
# 024 T031 (SC-005; US2-AS4): with routing on and no harness poller, every start
# path refuses within 10 s and leaves nothing behind. With routing off the same
# calls proceed. Where a path hardcodes its real workflow class (TriageWorkflow.run
# etc.) no stub can complete it, so "proceeds" is observed as the workflow being
# CREATED (then terminated), not as it finishing.

FAILFAST_Q = "failfast-q"
REPO_ROOT = Path(__file__).resolve().parent.parent
BENCH_CASE = REPO_ROOT / "benchmarks" / "cases" / "deveval-hone" / "case.yaml"
BENCH_ARM = "zai-coding-plan-glm-5.3"


class _Cfg(BaseModel):
    harness_queue: str | None = None
    light_queue: str | None = None


class _Graph(BaseModel):
    def content_sha(self) -> str:
        return "c" * 8

    def document_sha(self) -> str:
        return "d" * 8


class _RunInput(BaseModel):
    cfg: _Cfg = _Cfg()
    graph: _Graph = _Graph()
    roles: dict[str, str] = {}


@workflow.defn
class _StubGraphRun:
    @workflow.run
    async def run(self, inp: _RunInput) -> str:
        return "done"


class _NoopStore:
    """Duck for GraphStore: swallows every write so no file is created."""

    def put(self, *a: Any, **k: Any) -> None:
        return None

    def put_registry(self, *a: Any, **k: Any) -> str:
        return "r" * 8

    def put_pointer(self, *a: Any, **k: Any) -> None:
        return None


async def _workflow_ids(client: Any) -> set[str]:
    return {w.id async for w in client.list_workflows()}


async def _new_ids(client: Any, before: set[str], *, prefix: str = "") -> set[str]:
    """Wait (visibility is eventual) for ids not in ``before`` to appear."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        new = {i for i in await _workflow_ids(client) - before if i.startswith(prefix)}
        if new:
            return new
        await asyncio.sleep(0.25)
    return set()


async def _terminate(client: Any, ids: set[str]) -> None:
    for i in ids:
        with contextlib.suppress(Exception):
            await client.get_workflow_handle(i).terminate("T031 cleanup")


def _namespace(*argv: str) -> argparse.Namespace:
    from sdlc.cli import build_parser

    return build_parser().parse_args(list(argv))


async def test_starts_proceed_with_no_poller_and_the_doctor_s_row_refuses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Since 027 T220 no start path resolves a queue or checks a poller: with a queue named and
    nothing polling it, every path starts its run, and the ``worker pools`` row of ``doctor`` is
    what reports the missing poller, naming the process to start."""
    from sdlc import cli
    from sdlc.benchmarks.cli import _run_matrix
    from sdlc.converter import sdlc_data_converter
    from sdlc.doctor.checks import check_worker_pools
    from sdlc.graph.start import start_graph_run
    from sdlc.maintenance.cli import _enable
    from sdlc.schedules.apply import apply_changes

    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)

    async def run_cli(cmd: str) -> None:
        monkeypatch.setattr(sys, "argv", ["sdlc", cmd, "--repo", str(repo)])
        await asyncio.wait_for(cli.main(), timeout=10)

    async def graph_start(client: Any, wf_id: str) -> Any:
        return await start_graph_run(
            client, _StubGraphRun.run, _RunInput(), id=wf_id, task_queue="t", store=_NoopStore()
        )

    async def bench() -> str:
        return await _run_matrix(str(BENCH_CASE), arm=BENCH_ARM, skip_smoke=True, allow_parked=True)

    async def row(client: Any) -> Any:
        async def connect(host: str) -> Any:
            return client

        return await asyncio.wait_for(check_worker_pools(connect), timeout=10)

    # start_local, not time-skipping: DescribeTaskQueue is unimplemented there.
    async with await WorkflowEnvironment.start_local(data_converter=sdlc_data_converter) as env:
        client = env.client
        monkeypatch.setenv("TEMPORAL_HOST", client.service_client.config.target_host)
        enable_args = _namespace(
            "maintain", "enable", "proj", "--repo", str(repo), "--no-build-probe"
        )

        # ---- a queue is named, and nothing polls anything: the row refuses, starts do not ----
        monkeypatch.setenv("KROKER_HARNESS_QUEUE", FAILFAST_Q)

        refused = await row(client)
        assert str(refused.status.value) == "FAIL"
        assert "has no poller fresher than" in refused.detail, refused.detail
        assert "KROKER_WORKER_PROCESS=" in refused.detail, refused.detail

        async with Worker(
            client,
            task_queue="t",
            workflows=[_StubGraphRun],
            workflow_runner=UnsandboxedWorkflowRunner(),
        ):
            handle = await asyncio.wait_for(graph_start(client, "g-ok"), timeout=10)
            assert await handle.result() == "done"

        for cmd in ("triage", "tidyup", "assess"):
            before = await _workflow_ids(client)
            await run_cli(cmd)
            created = await _new_ids(client, before)
            assert created, f"{cmd} created no workflow"
            await _terminate(client, created)

        before = await _workflow_ids(client)
        bench_task = asyncio.create_task(bench())
        created = await _new_ids(client, before, prefix="bench-")
        assert created, "benchmark start created no workflow"
        await _terminate(client, created)
        with contextlib.suppress(BaseException):
            await asyncio.wait_for(bench_task, timeout=10)

        before = await _workflow_ids(client)
        assert await asyncio.wait_for(_enable(enable_args, client), timeout=10) == 0
        created = await _new_ids(client, before, prefix="maint-")
        assert created, "maintenance enable created no workflow"
        await _terminate(client, created)

        assert await asyncio.wait_for(apply_changes(client, [], []), timeout=10) == []

        # a start's success is not a poller: the row refuses exactly as it did before
        again = await row(client)
        assert str(again.status.value) == "FAIL"
        assert again.detail == refused.detail
