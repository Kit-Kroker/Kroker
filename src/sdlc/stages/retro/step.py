"""Retro stage step execution (spec A §3.3).

Stage 14 retro (E-32): fires on every terminal path, populates run_summary(),
emits completion events, exports run artifacts, and updates episodic memory.
Best-effort with one exception (O3, T225): a run export that exhausts O1's
budget raises `RunExportLost` and fails the run; every other internal failure
is trapped so the run's outcome is never modified.
"""

from __future__ import annotations

from datetime import timedelta

from temporalio import workflow
from temporalio.exceptions import ApplicationError

# This module executes inside the workflow sandbox (feature.py's
# pipeline calls retro.step) and shares model classes with it — without
# the marker the sandbox re-imports them isolated, duplicating classes
# pydantic then rejects (first post-B0 brownfield run, DS12).
with workflow.unsafe.imports_passed_through():
    from ... import pools
    from ...artifacts.retention import (
        RetentionInput,
        apply_session_retention,
        keep_full_transcripts,
    )
    from ...calibration.activities import RecordSamplesInput, record_calibration_samples
    from ...calibration.labels import calibration_samples_for
    from ...core.context import StageContext
    from ...core.models import ArtifactRef, PipelineConfig, RunSummary
    from ...memory.activities import ReflectInput, reflect
    from ...memory.models import MemoryKind
    from ...observability.activities import RunExportInput, export_run_artifacts
    from ...observability.trace import RunEvent, RunEventKind

_MEM_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(seconds=30),
    retry_policy=pools.STORE_RETRY,
)
_EXPORT_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=2),
    retry_policy=pools.STORE_RETRY,
)
_LEDGER_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(seconds=30),
    retry_policy=pools.STORE_RETRY,
)


class RunExportLost(ApplicationError):
    """O3 (T225, `be2-owner-gate.md`): the run export exhausted O1's budget.

    The one retro failure that is not best-effort. A run that says `deployed` with its
    export missing is T118's finding D3b (44 of 45 steps measured); this failure travels
    the existing failure path — the workflow fails, no outcome value is added.

    An `ApplicationError` on purpose: the SDK treats any other exception raised by
    workflow code as a bug (a failed workflow task, retried without end — measured), and
    only a Temporal failure ends the execution. ``type`` names the finding on the
    client side; ``non_retryable`` so nothing retries a finished run."""

    def __init__(self, message: str) -> None:
        super().__init__(message, type="RunExportLost", non_retryable=True)


async def step(
    ctx: StageContext,
    *,
    cfg: PipelineConfig,
    summary: RunSummary,
    session_refs: list[ArtifactRef],
    trace: list[RunEvent],
) -> None:
    """Execute the retro stage.

    Best-effort, except for the run export: when `export_run_artifacts` exhausts O1's
    budget this raises :class:`RunExportLost` and the run fails (O3, T225). Every other
    side effect is trapped, as before, so a memory or ledger outage never changes a run's
    outcome (RETRO-1.5).
    """
    # The bookkeeping and the memory side stay best-effort on purpose: a run's record of
    # its own end must never depend on the memory store being up (RETRO-1.5).
    try:
        if cfg.memory.enabled:
            ctx.emit(RunEventKind.MEMORY_RETAINED, stage="retro", item="run_summary")
        ctx.emit(RunEventKind.RUN_FINISHED, stage="retro", outcome=summary.outcome)

        if cfg.memory.enabled:
            await ctx.retain(
                cfg,
                MemoryKind.RUN_SUMMARY,
                cfg.memory.project_bank,
                text=summary.model_dump_json(),
                metadata={"run_id": summary.run_id, "stage": "retro"},
            )
            # Best-effort on purpose: the nightly reflection re-reads the bank, so a
            # missed reflect here costs a stale bank, never the run (RETRO-1.3).
            try:
                await workflow.execute_activity(
                    reflect,
                    ReflectInput(
                        bank=cfg.memory.project_bank,
                        backend=cfg.memory.backend,
                        base_url=cfg.memory.base_url,
                    ),
                    **pools.on_class(_MEM_ACT, reflect),
                )
            except Exception:
                pass
    except Exception:
        pass

    # O3: NOT best-effort. The export runs under O1's STORE_RETRY (T223); when the budget
    # is exhausted the run fails rather than report itself deployed with the export
    # missing (D3b). The caller's `_retro` lets RunExportLost through and nothing else.
    try:
        await workflow.execute_activity(
            export_run_artifacts,
            RunExportInput(
                run_id=summary.run_id,
                summary=summary,
                trace=trace,
            ),
            **pools.on_class(_EXPORT_ACT, export_run_artifacts),
        )
    except Exception as exc:
        raise RunExportLost(
            f"run {summary.run_id}: the export failed or exhausted O1's budget"
        ) from exc

    # E-38: OQ-B7 retention — downgrade clean-green non-benchmark runs to digest-only.
    # Best-effort on purpose: transcripts that stay full cost disk, never the run.
    try:
        had_fix = any(
            ev.kind == RunEventKind.FIX_ATTEMPT and ev.data.get("attempt") not in (None, "1")
            for ev in trace
        )
        await workflow.execute_activity(
            apply_session_retention,
            RetentionInput(
                refs=session_refs,
                keep_full=keep_full_transcripts(
                    outcome=summary.outcome,
                    had_fix_attempts=had_fix,
                    is_benchmark=cfg.benchmark.case_id is not None,
                ),
            ),
            **pools.on_class(_EXPORT_ACT, apply_session_retention),
        )
    except Exception:
        pass

    # C7: score this run's SOFT auto-approves against what actually happened, so the next
    # run's confidence has something behind it.
    # Best-effort on purpose: a ledger outage must never change a run's outcome (RETRO-1.4).
    try:
        samples = calibration_samples_for(
            summary,
            max_fix_attempts=cfg.max_fix_attempts,
            benchmarking=cfg.benchmark.case_id is not None,
        )
        if samples:
            await workflow.execute_activity(
                record_calibration_samples,
                RecordSamplesInput(samples=samples),
                **pools.on_class(_LEDGER_ACT, record_calibration_samples),
            )
    except Exception:
        pass
