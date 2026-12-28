"""C7: retro appends the run's calibration samples -- best-effort, and never
at the cost of the run's outcome."""

import importlib
from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch

import pytest

from sdlc.core.models import (
    GateOutcomeSummary,
    MemoryConfig,
    PipelineConfig,
    RunSummary,
    StageOutcome,
)
from sdlc.stages import retro

_T = "2026-09-10T12:00:00+00:00"
MARKER = "028-score-observed-gates"


class _StubCtx:
    def __init__(self) -> None:
        self.emitted: list[tuple] = []

    def emit(self, kind, **kwargs) -> None:
        self.emitted.append((kind, kwargs))

    async def retain(self, *a, **k) -> None:
        return None


def _summary(gates=(), stages=()) -> RunSummary:
    return RunSummary(
        run_id="r1",
        mode="greenfield",
        outcome="deployed:x",
        terminal_stage="merge",
        started_at=_T,
        ended_at=_T,
        duration_s=1.0,
        stages=list(stages),
        gates=list(gates),
    )


def _auto_plan_gate() -> GateOutcomeSummary:
    return GateOutcomeSummary(
        gate="plan",
        round=1,
        policy="soft",
        decided_by="policy",
        approved=True,
        confidence=0.9,
        author_model="m/x",
    )


@contextmanager
def in_workflow_marker(*, marker_taken: bool = True) -> Iterator[AsyncMock]:
    """Retro running inside a workflow, as a live run or a replay sees it.
    in_workflow() is True, and patched(MARKER) answers `marker_taken`: True for
    a run started after 028, False for a replay of a history recorded before
    it. Yields the patched() mock so a test can read its calls."""
    with (
        patch("temporalio.workflow.in_workflow", return_value=True),
        patch("temporalio.workflow.patched", return_value=marker_taken) as patched,
    ):
        yield patched


def _ledger_calls(act) -> list:
    return [
        c
        for c in act.await_args_list
        if getattr(c.args[0], "__name__", "") == "record_calibration_samples"
    ]


def _marker_calls(patched) -> list:
    return [c for c in patched.call_args_list if c.args and c.args[0] == MARKER]


@pytest.mark.asyncio
async def test_retro_appends_one_sample_batch():
    """Side-effect budget: exactly ONE ledger activity call per run, carrying
    every sample -- not one call per gate. The other execute_activity calls in
    retro (export, retention) are counted too, so the assertion is on the
    ledger call specifically. Inside a workflow the run also takes the marker
    that makes the write replay-safe."""
    cfg = PipelineConfig(memory=MemoryConfig(enabled=False))
    summary = _summary(
        [_auto_plan_gate()],
        [StageOutcome(stage="code", role="dev", outcome="pass", duration_s=1.0, plan_drift=0.25)],
    )
    with (
        in_workflow_marker() as patched,
        patch("temporalio.workflow.execute_activity", new_callable=AsyncMock) as act,
    ):
        await retro.step(_StubCtx(), cfg=cfg, summary=summary, session_refs=[], trace=[])

    ledger_calls = _ledger_calls(act)
    assert len(ledger_calls) == 1
    payload = ledger_calls[0].args[1]
    assert len(payload.samples) == 1
    assert payload.samples[0].outcome_label == 0.75
    patched.assert_any_call(MARKER)


@pytest.mark.asyncio
async def test_retro_skips_the_ledger_when_there_is_nothing_to_record():
    """No auto-approves -> no activity call at all. An empty batch would be a
    pointless round-trip on every human-gated run, which is most of them."""
    cfg = PipelineConfig(memory=MemoryConfig(enabled=False))
    with patch("temporalio.workflow.execute_activity", new_callable=AsyncMock) as act:
        await retro.step(_StubCtx(), cfg=cfg, summary=_summary(), session_refs=[], trace=[])

    assert _ledger_calls(act) == []


@pytest.mark.asyncio
async def test_a_ledger_failure_does_not_change_the_run_outcome():
    """RETRO-1.4 still holds. A ledger outage must not turn a deployed run
    into a failed one. (The run export is the one exception, O3 since T225: a
    lost export fails the run — tests/retro/test_export_failure.py. So the
    outage here is the ledger's alone.)"""
    cfg = PipelineConfig(memory=MemoryConfig(enabled=False))
    summary = _summary(
        [_auto_plan_gate()],
        [StageOutcome(stage="code", role="dev", outcome="pass", duration_s=1.0, plan_drift=0.25)],
    )

    async def _ledger_down(activity, *args, **kwargs):
        if getattr(activity, "__name__", "") == "record_calibration_samples":
            raise RuntimeError("ledger down")
        return "ok"

    with patch("temporalio.workflow.execute_activity", new=_ledger_down):
        await retro.step(_StubCtx(), cfg=cfg, summary=summary, session_refs=[], trace=[])


def test_the_ledger_activity_is_configured_for_one_attempt():
    """The ledger write is best-effort and not idempotent: a retry after a lost
    reply can store one batch twice and reach the trust floor early (R4). The
    activity therefore gets exactly one attempt."""
    # _LEDGER_ACT lives in the step module, not the retro package namespace.
    step_module = importlib.import_module("sdlc.stages.retro.step")
    assert step_module._LEDGER_ACT["retry_policy"].maximum_attempts == 1


@pytest.mark.asyncio
async def test_the_ledger_call_the_run_makes_carries_one_attempt():
    cfg = PipelineConfig(memory=MemoryConfig(enabled=False))
    summary = _summary(
        [_auto_plan_gate()],
        [StageOutcome(stage="code", role="dev", outcome="pass", duration_s=1.0, plan_drift=0.25)],
    )
    with (
        in_workflow_marker(),
        patch("temporalio.workflow.execute_activity", new_callable=AsyncMock) as act,
    ):
        await retro.step(_StubCtx(), cfg=cfg, summary=summary, session_refs=[], trace=[])

    (call,) = _ledger_calls(act)
    assert call.kwargs["retry_policy"].maximum_attempts == 1


@pytest.mark.asyncio
async def test_outside_a_workflow_the_step_writes_as_every_earlier_run_did():
    """Pre-028 behaviour, kept outside a workflow. No in_workflow() patch here,
    so the guard's `not in_workflow()` branch is taken: the step writes one
    batch exactly as every run recorded before 028 did, and the marker is never
    reached, because the short circuit stops before patched()."""
    cfg = PipelineConfig(memory=MemoryConfig(enabled=False))
    summary = _summary(
        [_auto_plan_gate()],
        [StageOutcome(stage="code", role="dev", outcome="pass", duration_s=1.0, plan_drift=0.25)],
    )
    with (
        patch("temporalio.workflow.execute_activity", new_callable=AsyncMock) as act,
        patch("temporalio.workflow.patched") as patched,
    ):
        await retro.step(_StubCtx(), cfg=cfg, summary=summary, session_refs=[], trace=[])

    assert len(_ledger_calls(act)) == 1
    assert _marker_calls(patched) == []


@pytest.mark.asyncio
async def test_a_replayed_run_without_the_marker_writes_nothing():
    """The replay guard for runs recorded before 028. Inside a workflow, a
    history without the marker makes patched() answer False. The step must then
    write nothing: a ledger command the recorded history lacks is a
    nondeterminism error on replay (R2)."""
    cfg = PipelineConfig(memory=MemoryConfig(enabled=False))
    summary = _summary(
        [_auto_plan_gate()],
        [StageOutcome(stage="code", role="dev", outcome="pass", duration_s=1.0, plan_drift=0.25)],
    )
    with (
        in_workflow_marker(marker_taken=False) as patched,
        patch("temporalio.workflow.execute_activity", new_callable=AsyncMock) as act,
    ):
        await retro.step(_StubCtx(), cfg=cfg, summary=summary, session_refs=[], trace=[])

    assert _ledger_calls(act) == []
    patched.assert_any_call(MARKER)


@pytest.mark.asyncio
async def test_no_samples_takes_no_marker_and_makes_no_ledger_call():
    """Guard, green today: inside a workflow with nothing to record, the run
    takes no marker and makes no ledger call. The marker is answered as a live
    run answers it, so only the absence of samples can stop the write."""
    cfg = PipelineConfig(memory=MemoryConfig(enabled=False))
    with (
        in_workflow_marker() as patched,
        patch("temporalio.workflow.execute_activity", new_callable=AsyncMock) as act,
    ):
        await retro.step(_StubCtx(), cfg=cfg, summary=_summary(), session_refs=[], trace=[])

    assert _ledger_calls(act) == []
    assert _marker_calls(patched) == []


def test_retro_owns_no_activities():
    """The ledger activities belong to sdlc/calibration/, which retro imports
    the way it already imports reflect. RETRO's slice list stays empty."""
    assert len(retro.ACTIVITIES) == 0
