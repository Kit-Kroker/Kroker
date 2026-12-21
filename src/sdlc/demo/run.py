"""Drive one dry run: start the workflow, answer its gates, report.

The gates are answered through sdlc.channels.transport -- the same
query/match/signal path `sdlc.cli answer` and `approve` use -- so the run
exercises the human surface rather than reaching past it.

All output is ASCII: the Windows console cannot print anything else.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode
from temporalio.worker import Worker

from .. import pools, runs_paths
from ..agents.runner import SdlcPydanticAIPlugin
from ..channels.contract import Reply
from ..channels.transport import describe, fetch_pending, submit
from ..core.models import GateOutcome, RunSummary
from ..graph.start import start_graph_run
from ..pending import ClarifyPending, PendingDecision
from ..workflows.deployment import DeploymentWorkflow
from ..workflows.graph import GraphWorkflow
from ..workflows.graph_catalog import build_run_input
from .canned import AGENT_SPECS, demo_config, demo_idea
from .fakes import demo_activities

Emit = Callable[[str], None]

_POLL_S = 0.1


@dataclass(frozen=True)
class DemoResult:
    run_id: str
    outcome: str
    summary: RunSummary | None
    report_dir: Path

    @property
    def ok(self) -> bool:
        return self.outcome.startswith("deployed:")


def demo_run_id(now: datetime | None = None) -> str:
    """Distinct per run: Temporal refuses an id that is already RUNNING, and
    a dry run interrupted mid-gate must not block the next one."""
    return f"demo-{(now or datetime.now(UTC)).strftime('%Y%m%dT%H%M%SZ')}"


def _reply_for(pending: PendingDecision) -> tuple[Reply, str]:
    """The reply a consenting operator would give, and the command a real
    run would take it from."""
    if isinstance(pending, ClarifyPending):
        text = pending.suggested_answer or "yes"
        return Reply(text=text), f'answer --q {pending.key} --text "{text}"'
    return Reply(outcome=GateOutcome.APPROVE), f"approve --gate {pending.gate}"


def _is_outage(exc: BaseException) -> bool:
    """An RPC the SDK could not complete: Temporal restarting, its frontend
    not healthy yet (T118's D1 measured ``dns error`` and ``shard status
    unknown``). Anything else is a real error and is never retried."""
    return isinstance(exc, RPCError) and exc.status in (
        RPCStatusCode.UNAVAILABLE,
        RPCStatusCode.DEADLINE_EXCEEDED,
    )


def _outage_backoff_s() -> list[float]:
    """O1's schedule (``be2-owner-gate.md``), read off the store policy so the
    driver and the stores share one budget: 1, 2, 4, 8, 10, 10 s, which is 35 s
    of backoff before the last of seven attempts."""
    policy = pools.STORE_RETRY
    delays: list[float] = []
    interval = policy.initial_interval.total_seconds()
    for _ in range(policy.maximum_attempts - 1):
        interval = min(interval, policy.maximum_interval.total_seconds())
        delays.append(interval)
        interval *= policy.backoff_coefficient
    return delays


async def _through_outage(
    call: Callable[[], Awaitable[Any]],
    emit: Emit | None = None,
    stop: asyncio.Event | None = None,
) -> Any:
    """Await ``call()``; an outage is retried on O1's schedule, anything else
    is raised as it is. The last attempt's outage is the caller's: by then the
    budget is spent (T227, D1).

    ``stop`` ends the retrying the moment it is set. During a real outage the
    driver sleeps in a backoff of its own, and the demo's end (--timeout,
    Ctrl-C) must not wait that backoff out: the outage in hand is then raised
    like any other driver error, no further call is made, and nothing in
    flight is cancelled."""
    delays = _outage_backoff_s()
    attempt = 0
    while True:
        outage: RPCError | None = None
        try:
            return await call()
        except RPCError as exc:
            if not _is_outage(exc):
                raise
            outage = exc  # `exc` is unbound once the except clause ends
        if attempt >= len(delays) or (stop is not None and stop.is_set()):
            raise outage  # the budget is spent, or the run is over: no further call
        assert outage is not None
        if emit is not None:
            emit(
                f"  temporal unreachable ({outage.status.name}): retrying in {delays[attempt]:.0f}s"
            )
        if stop is None:
            await asyncio.sleep(delays[attempt])
        else:
            try:
                await asyncio.wait_for(stop.wait(), timeout=delays[attempt])
            except TimeoutError:
                pass  # the backoff ran its course; the next attempt is due
            if stop.is_set():
                raise outage  # woken by the stop: the run is over, so the backoff is too
        attempt += 1


async def _drive(handle: Any, emit: Emit, done: asyncio.Event) -> None:
    """Print each status the run passes through and answer every pending
    decision, until `done` is set.

    Stopped by a flag rather than by cancellation: cancelling mid-query
    leaves the worker answering a query nobody is waiting for, which the
    SDK logs as a warning on an otherwise clean run.

    Every call goes through `_through_outage` (T227): a Temporal restart used
    to kill this loop, leaving the run's gates unanswered. The loop's retries
    stop at `done`, so setting it ends the loop without cancelling a call in flight.
    """
    last_status = None
    answered: set[str] = set()
    while not done.is_set():
        status = await _through_outage(lambda: handle.query("status"), emit, done)
        if status != last_status:
            emit(f"[{status}]")
            last_status = status
        for pending in await _through_outage(lambda: fetch_pending(handle), emit, done):
            if pending.key in answered:
                continue
            reply, command = _reply_for(pending)
            emit(f"  waiting on a human: {describe(pending)}")
            emit(f"    a real run takes: python -m sdlc.cli {command} --id {handle.id}")
            result = await _through_outage(partial(submit, handle, pending, reply), emit, done)
            # An unconfirmed reply is retried on the next poll: the signal
            # is idempotent per (gate, round) and per question id.
            if result.confirmed:
                answered.add(pending.key)
                emit(f"    demo: {result.message}")
        await asyncio.sleep(_POLL_S)


def export_root() -> Path:
    # The same resolution export_run_artifacts performs inside the activity.
    return Path(runs_paths.export_root())


async def run_demo(
    client: Client,
    *,
    emit: Emit = print,
    timeout_s: float = 120.0,
    run_id: str | None = None,
    stall_s: int | None = None,
) -> DemoResult:
    """Run the scripted pipeline to completion on `client`'s Temporal.

    The worker lives inside this call, on a task queue of its own, so a
    running production worker never sees the run and a previous dry run's
    leftovers are never picked up.
    """
    wf_id = run_id or demo_run_id()
    task_queue = f"kroker-demo-{uuid.uuid4().hex[:8]}"
    idea = demo_idea()
    cfg = demo_config()
    if stall_s is not None:
        # O4's bound, lowered through the run input: the drill's r05 waits minutes, not 30.
        cfg.stall_timeout_s = stall_s
    run_input = build_run_input(idea, cfg)

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[GraphWorkflow, DeploymentWorkflow],
        activities=demo_activities(AGENT_SPECS),
        plugins=[SdlcPydanticAIPlugin()],
    ):
        handle = await start_graph_run(
            client, GraphWorkflow.run, run_input, id=wf_id, task_queue=task_queue
        )
        emit(f'started {wf_id}: "{idea.title}"')
        done = asyncio.Event()
        driver = asyncio.create_task(_drive(handle, emit, done))
        try:
            # An outage is retried inside the demo's own --timeout (T227, D1);
            # only the run's own failure, that timeout, Ctrl-C, or an outage
            # that outlasts O1's budget reaches the terminate below.
            outcome = await asyncio.wait_for(
                _through_outage(handle.result, emit), timeout=timeout_s
            )
        except BaseException:
            # Timeout, Ctrl-C or a failed run: once this worker exits nothing
            # polls the queue, so an open run would sit in Temporal for good.
            try:
                await handle.terminate("demo interrupted")
            except Exception:  # noqa: BLE001 -- already closed is fine
                pass
            raise
        finally:
            done.set()
            # A driver error (a query against a run that just failed) must
            # not replace the run's own exception.
            await asyncio.gather(driver, return_exceptions=True)
        # Queried while the worker is still up: a closed run answers queries
        # only by replaying on a live worker.
        summary = await _through_outage(lambda: handle.query(GraphWorkflow.run_summary))
    return DemoResult(
        run_id=wf_id, outcome=outcome, summary=summary, report_dir=export_root() / wf_id
    )


def render_result(result: DemoResult) -> str:
    lines = ["", f"outcome: {result.outcome}"]
    s = result.summary
    if s is not None:
        lines.append("")
        lines.append(f"{'stage':<14} {'role':<14} outcome")
        # "?" is the summary's own "not recorded" (intake has no role).
        lines += [
            f"{st.stage:<14} {st.role.replace('?', '-'):<14} {st.outcome.replace('?', '-')}"
            for st in s.stages
        ]
        lines.append("")
        lines.append(f"{'gate':<14} {'decided by':<14} approved")
        lines += [
            f"{g.gate:<14} {g.decided_by:<14} {'yes' if g.approved else 'no'}" for g in s.gates
        ]
    lines.append("")
    lines.append(f"report: {result.report_dir / 'report.html'}")
    lines.append(
        "Nothing above called a model, ran a coding CLI or touched a repository: "
        "every artifact was scripted."
    )
    lines.append("Next: python -m sdlc.cli doctor, then python -m sdlc.cli start ...")
    return "\n".join(lines)
