"""GraphWorkflow -- the pipeline as data (E-74, FR-1203).

A thin Temporal layer over E-73's GraphRouter: validate the pinned graph,
capture the memory watermark, run the dispatcher, return today's outcome
string (spec §5.6), run retro. Every new run starts here (020 deleted the legacy workflow;
stays registered only for in-flight executions (grace-retention, OQ-10).
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

# O4 (027 T226): the named reason a stalled run fails with; the dashboard and the
# drill's r05 read it off the workflow failure.
RUN_STALLED = "RunStalled"

with workflow.unsafe.imports_passed_through():
    from .. import pools
    from ..agents import (
        loader as _loader,  # noqa: F401 -- validate()'s lazy import stays passthrough
    )
    from ..benchmarks.models import BenchmarkRecord, GraphAttribution
    from ..contracts.starts import GraphStart
    from ..core.context import StageServices
    from ..core.models import PipelineConfig, RunState, RunSummary
    from ..graph.model import PipelineGraph
    from ..graph.node_types import NODE_TYPES, UNKNOWN_STAGE
    from ..graph.run_view import ACTIVATION, GraphRunView, stage_marks
    from ..graph.validate import InvalidGraph, from_graph
    from ..memory.activities import WatermarkInput, capture_watermark
    from ..vcs import CleanupWorktreesInput, cleanup_run_worktrees
    from ..vcs.models import CheckoutSource, p7_repo_path
    from .benchmark_host import BenchmarkHost
    from .board_host import BoardHost
    from .gates import GateHost
    from .graph_catalog import executable
    from .graph_dispatch import DispatchOutcome, GraphDispatcher, outcome_string
    from .graph_nodes import HANDLERS
    from .graph_nodes.base import RunFacts
    from .memory_host import MEM_ACT, MemoryHost
    from .models import GraphRunInput, read_input, run_input_from
    from .question_host import QuestionHost
    from .report_host import ReportHost
    from .role_host import RoleHost
    from .run_host import RunHost
    from .task_host import TaskHost


@workflow.defn
class GraphWorkflow(
    RunHost,
    GateHost,
    ReportHost,
    BoardHost,
    BenchmarkHost,
    MemoryHost,
    RoleHost,
    QuestionHost,
    TaskHost,
):
    def __init__(self) -> None:
        super().__init__()
        self._integration_head: str = ""
        self._base_sha: str = ""
        self._integration_wt: str = ""
        # 027 T221: by worktree path, where another host finds its branch
        self._origin_url: str | None = None
        self._checkouts: dict[str, CheckoutSource] = {}
        self._codebase_map = None
        # E-75 §4.2: read by graph_view / run_state only; set once by run().
        self._graph: PipelineGraph | None = None
        self._graph_sha: str = ""
        self._dispatcher: GraphDispatcher | None = None
        self._result: str | None = None
        self._ctx = StageServices(
            emit=self._emit,
            stage=self._stage,
            run_role=self._run_role,
            cached_stage=self._cached_stage,
            revisable_stage=self._revisable_stage,
            record=self._record,
            judge=self._judge,
            recall=self._recall,
            retain=self._retain,
            gate=self._gate,
            ask_and_wait=self.ask_and_wait,
        )
        self._ctx.hold_checkouts(self._checkouts)

    @workflow.query
    def run_summary(self) -> RunSummary | None:
        """The retro-stage RunSummary; None until the run terminates (E-32)."""
        return self._run_summary

    @workflow.query
    def run_state(self) -> RunState | None:
        """Live run state for the dashboard fleet view (E-10), with the
        graph's stage marks once dispatch has started (E-75 §5.3) and the
        pinned graph sha as soon as it is known (E-77 R-3)."""
        snap = self._snapshot_run_state()
        if snap is not None and self._graph_sha:
            snap = snap.model_copy(update={"graph_sha": self._graph_sha})
        view = self._graph_run_view()
        if snap is None or view is None or self._graph is None or self._dispatcher is None:
            return snap
        marks = stage_marks(view, self._dispatcher.topology, self._graph, NODE_TYPES)
        return snap.model_copy(update={"stage_marks": marks})

    @workflow.query
    def graph_view(self) -> GraphRunView | None:
        """Router state + per-activation facts (E-75 §4.2); None before dispatch."""
        return self._graph_run_view()

    def _graph_run_view(self) -> GraphRunView | None:
        d = self._dispatcher
        if d is None:
            return None
        return d.view(
            graph_sha=self._graph_sha,
            result=self._result,
            pending=self._pending_facts(),
            spend=self._activation_spend,
        )

    def _stamp(self, record: BenchmarkRecord) -> BenchmarkRecord:
        """E-77 R-4: stamp a record with the run's graph attribution. Pure --
        returns a copy, never mutates. Outside any activation (preamble,
        retro) or for an aid missing from _attrib, graph_sha only."""
        sha = self._graph_sha
        if not sha:
            return record
        aid = ACTIVATION.get()
        attrib = self._dispatcher._attrib.get(aid) if aid and self._dispatcher else None
        if attrib is None:
            return record.model_copy(update={"graph": GraphAttribution(graph_sha=sha)})
        graph = GraphAttribution(
            graph_sha=sha,
            activation_id=aid,
            node_id=attrib.node_id,
            round=attrib.round,
            node_stage=attrib.node_stage,
            fail_reentry=attrib.fail_reentry,
        )
        update: dict[str, object] = {"graph": graph}
        if attrib.node_stage == UNKNOWN_STAGE:
            update["stage"] = UNKNOWN_STAGE  # G2: unknown is recorded, never folded
        return record.model_copy(update=update)

    async def _record(self, cfg: PipelineConfig, record: BenchmarkRecord) -> None:
        """E-77 FR-010: every record this workflow emits carries the graph
        attribution before the base host emits/schedules it."""
        await super()._record(cfg, self._stamp(record))

    def _active_stages(self) -> list[str]:
        view = self._graph_run_view()
        if view is None or self._graph is None or self._dispatcher is None:
            return []
        marks = stage_marks(view, self._dispatcher.topology, self._graph, NODE_TYPES)
        return [name for name, dot in sorted(marks.items()) if dot in ("active", "blocked")]

    @workflow.run
    async def run(self, inp: Any) -> str:
        """A ``GraphRunInput``, or a ``GraphStart`` (027 T415). Typed ``Any`` so that the
        workflow, not the converter, decides which it was given."""
        given: GraphRunInput | GraphStart
        try:
            given = read_input(inp)
            if isinstance(given, GraphStart):
                self._start = given
                given = run_input_from(given)
        except ValueError as error:
            raise ApplicationError(f"invalid start: {error}", non_retryable=True) from None
        try:
            return await self._run(given)
        except (Exception, asyncio.CancelledError):
            self._end_search_attributes("failed")
            raise

    async def _run(self, inp: GraphRunInput) -> str:
        idea, cfg = inp.idea, inp.cfg
        invalid: InvalidGraph | None = None
        try:
            router = from_graph(inp.graph, NODE_TYPES, roles=inp.roles)
        except InvalidGraph as e:
            invalid = e
        if invalid is not None:
            raise ApplicationError(f"invalid graph: {invalid}", non_retryable=True)
        problems = executable(inp.graph, HANDLERS)
        if problems:
            raise ApplicationError(
                "graph not executable: " + "; ".join(p.message for p in problems),
                non_retryable=True,
            )

        self._graph = inp.graph
        self._graph_sha = inp.graph.content_sha()

        self._idea = idea
        self._started_at = workflow.now()
        self._run_id = workflow.info().workflow_id
        self._cfg = cfg
        self._budget_threshold = cfg.run_budget_usd  # E-33
        self._sync_search_attributes()
        if cfg.memory.enabled:
            self._memory_watermark = cfg.memory.watermark or (
                await workflow.execute_activity(
                    capture_watermark,
                    WatermarkInput(
                        bank=cfg.memory.project_bank,
                        backend=cfg.memory.backend,
                        base_url=cfg.memory.base_url,
                    ),
                    **pools.on_class(MEM_ACT, capture_watermark),
                )
            )
        # a start that names a repository (CR-P3-05) has a url, not a path: every host keeps
        # its clone at the same place, made from that url
        named = self._start.repository if self._start is not None else None
        facts = RunFacts(
            idea=idea,
            repo_path=p7_repo_path(named.url) if named else idea.repo_url or "/var/sdlc/repo",
            origin_url=named.url if named else None,
            run_id=self._run_id,
            seeded=inp.seeded,
            memory_watermark=self._memory_watermark,
        )
        dispatcher = GraphDispatcher(
            host=self,
            services=self._ctx,
            router=router,
            graph=inp.graph,
            registry=NODE_TYPES,
            handlers=HANDLERS,
            facts=facts,
            cfg=cfg,
        )
        self._dispatcher = dispatcher
        if workflow.patched("stall-watchdog"):
            outcome = await self._run_under_watchdog(dispatcher, cfg.stall_timeout_s)
        else:
            outcome = await dispatcher.run()
        if outcome.stored_failure is not None:
            raise outcome.stored_failure  # D8: legacy-workflow failure; retro not run (U9)
        result = outcome_string(outcome, router.topology)
        await self._retro(cfg, idea, result)
        self._result = result  # E-75 F3: never a success string while retro can still fail
        state = outcome.state.outcome
        self._end_search_attributes(
            state if state in ("rejected", "failed", "escalated") else "completed"
        )
        await self._teardown_worktrees()
        return result

    async def _run_under_watchdog(
        self, dispatcher: GraphDispatcher, stall_s: int
    ) -> DispatchOutcome:
        """The dispatch and O4's watchdog end together, whichever ends first decides.

        The watchdog ends only by raising `RunStalled`, after cancelling the dispatch the
        way Temporal would (§5.4 step 8); the dispatch's own end stops the watchdog. One
        gather over a literal pair — `asyncio.wait` is banned in workflow code by the
        determinism lint — so a stalled run's failure is the run's, and a dispatch failure
        is still its own."""
        run_task: asyncio.Task[DispatchOutcome] = asyncio.create_task(dispatcher.run())
        watchdog = asyncio.create_task(self._stall_watchdog(dispatcher, stall_s, run_task))

        async def dispatch() -> DispatchOutcome:
            try:
                return await run_task
            finally:
                watchdog.cancel()  # the dispatch is over; the watchdog has nothing to watch

        await asyncio.gather(*[dispatch(), watchdog], return_exceptions=True)
        if watchdog.done() and not watchdog.cancelled():
            watchdog.result()  # raises RunStalled
        return run_task.result()

    async def _stall_watchdog(
        self, dispatcher: GraphDispatcher, stall_s: int, run_task: asyncio.Task[DispatchOutcome]
    ) -> None:
        """O4 (027 T226, `be2-owner-gate.md`): no step completed and no human gate open
        for `stall_s` fails the run with a named reason (R9: a stalled run had no end but
        its starter's). A durable timer, reset by every completed step; paused while a
        human gate is open, because a run parked on a person is not stalled."""
        stall = timedelta(seconds=stall_s)

        def gate_open() -> bool:
            return bool(self._pending)

        while True:
            seen = dispatcher.steps_completed

            def progressed(seen: int = seen) -> bool:
                return dispatcher.steps_completed > seen or gate_open()

            try:
                await workflow.wait_condition(progressed, timeout=stall)
            except TimeoutError:
                # the timer expiring IS the finding; nothing upstream caused it
                run_task.cancel()  # the dispatch stops the way a Temporal cancellation stops it
                raise ApplicationError(
                    f"run stalled: no step completed for {stall_s}s and no human gate is open",
                    type=RUN_STALLED,
                    non_retryable=True,
                ) from None
            if gate_open():
                await workflow.wait_condition(lambda: not gate_open())

    async def _teardown_worktrees(self) -> None:
        """A-terminal: same contract as the legacy workflow's — the run's
        worktrees are dead weight at the terminal state, the branches stay
        in the repos, a failed sweep never fails the run after the fact,
        and the janitor (vcs/janitor.py) covers killed runs. Behind a
        patch marker so pre-teardown replay histories stay valid."""
        if not workflow.patched("worktree-teardown"):
            return
        try:
            await workflow.execute_activity(
                cleanup_run_worktrees,
                CleanupWorktreesInput(run_id=self._run_id),
                **pools.on_class(
                    {
                        "start_to_close_timeout": timedelta(minutes=5),
                        "retry_policy": RetryPolicy(maximum_attempts=1),
                    },
                    cleanup_run_worktrees,
                ),
            )
        except Exception as e:  # noqa: BLE001
            workflow.logger.warning(
                "worktree teardown failed for %s (the janitor covers it): %s",
                self._run_id,
                e,
            )
