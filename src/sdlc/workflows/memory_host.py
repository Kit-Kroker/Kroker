"""MemoryHost -- episodic memory recall and retention (spec A §3.1).

A mixin, following GateHost (workflows/gates.py:54).

Owns: _memory_watermark.
"""

from __future__ import annotations

from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from .. import pools
    from ..core.models import PipelineConfig
    from ..memory.activities import (
        RecallInput,
        RetainInput,
        recall_snapshot,
        retain,
    )
    from ..memory.models import (
        MemoryKind,
        RecallSnapshot,
        RetainItem,
    )
    from ..observability.trace import RunEventKind

# 120s, not 30s: a live recall measured 42.3s end-to-end (2026-10-28, bank
# project-default; the Hindsight LLM leg averages ~30s/call), and StartToClose
# killed the activity mid-recall four runs in a row. Stays above the activity
# client timeout (memory.activities.HINDSIGHT_TIMEOUT_S = 100s) so the client
# raises first and recall degrades to an empty snapshot rather than Temporal
# killing the activity on a timeout that says nothing about the backend.
MEM_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(seconds=120), retry_policy=pools.STORE_RETRY
)


class MemoryHost:
    """Mixin. Subclasses must call super().__init__()."""

    def __init__(self) -> None:
        super().__init__()
        self._memory_watermark: str | None = None

    async def _recall(
        self, cfg: PipelineConfig, bank: str, query: str, filters: dict[str, str]
    ) -> RecallSnapshot:
        if not cfg.memory.enabled:
            return RecallSnapshot(query_hash="", bank=bank, watermark="unknown", items=[])
        snap = await workflow.execute_activity(
            recall_snapshot,
            RecallInput(
                bank=bank,
                query=query,
                filters=filters,
                watermark=self._memory_watermark,
                backend=cfg.memory.backend,
                base_url=cfg.memory.base_url,
                run_id=workflow.info().workflow_id,
            ),
            **pools.on_class(MEM_ACT, recall_snapshot),
        )
        # 021 FR-011/R-6: record what memory this stage saw — hash, uri and
        # flags, never items. Emitted from the host (not the activity) so a
        # cache-hit stage still has its event. _emit is owned by ReportHost;
        # the getattr guard keeps MemoryHost-only hosts (crew, triage, ...)
        # working. Pure state mutation: no command change, replay-safe.
        emit = getattr(self, "_emit", None)
        if emit is not None:
            emit(
                RunEventKind.MEMORY_RECALLED,
                stage=filters.get("stage"),
                snapshot_hash=snap.snapshot_hash,
                snapshot_uri=snap.ref.uri if snap.ref else "",
                degraded="true" if snap.degraded else "false",
                persist_failed="true" if snap.persist_failed else "false",
            )
        return snap

    async def _retain(
        self, cfg: PipelineConfig, kind: MemoryKind, bank: str, text: str, metadata: dict[str, str]
    ) -> None:
        if not cfg.memory.enabled:
            return
        try:
            await workflow.execute_activity(
                retain,
                RetainInput(
                    item=RetainItem(kind=kind, bank=bank, text=text, metadata=metadata),
                    backend=cfg.memory.backend,
                    base_url=cfg.memory.base_url,
                ),
                **pools.on_class(MEM_ACT, retain),
            )
        except Exception:
            pass
