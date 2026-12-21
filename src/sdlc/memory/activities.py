"""Temporal activities wrapping the Memory backend. All memory I/O funnels
through here — workflow code never touches a backend directly
(ARCHITECTURE.md §2, 'memory is I/O')."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

from temporalio import activity

from ..artifacts.store import LocalFileStore
from ..harness.base import heartbeat_while
from .fake import FakeMemory
from .models import (
    MemoryKind,
    RecallSnapshot,
    RetainItem,
)
from .promote import GOTCHA_QUERY, promotions
from .protocol import Memory
from .query_hash import recall_query_hash, recall_snapshot_canonical
from .scrub import scrub

logger = logging.getLogger(__name__)

# Measured 2026-10-28 against the live bank: a real recall runs ~42s (the
# Hindsight LLM leg alone averages ~30s/call), so the client default of 30s
# aborted every recall mid-flight. Kept inside MemoryHost.MEM_ACT's
# start_to_close (120s) so the client raises a diagnosable ReadTimeout and
# recall degrades to an empty snapshot instead of Temporal killing the
# activity on a timeout that says nothing about the backend.
HINDSIGHT_TIMEOUT_S = 100.0

_fake_singleton = FakeMemory()


def _backend(base_url: str, backend: str) -> Memory:
    """Tenant and API key come from the environment, never from the activity
    input -- RecallInput/RetainInput are serialized into Temporal history."""
    if backend == "hindsight":
        from .hindsight_client import HindsightMemory

        return HindsightMemory(
            base_url=base_url,
            tenant=os.environ.get("SDLC_MEMORY_TENANT", "default"),
            api_key=os.environ.get("SDLC_MEMORY_API_KEY") or None,
            timeout_s=HINDSIGHT_TIMEOUT_S,
        )
    return _fake_singleton


@dataclass
class RecallInput:
    bank: str
    query: str
    filters: dict[str, str] = field(default_factory=dict)
    watermark: str | None = None
    backend: str = "fake"
    base_url: str = "http://localhost:8888"
    # 021 FR-001: an input field (not a new activity), so recorded histories
    # replay unchanged; empty means "not running inside a run" (direct calls,
    # tests) and persistence is skipped.
    run_id: str = ""


def _persisted(snap: RecallSnapshot, run_id: str) -> RecallSnapshot:
    """Write the snapshot's canonical bytes to the artifact store as a
    hash-named recall_snapshot and return the snapshot with its ref set.
    No-op without a run id (direct calls never touch disk). A persistence
    failure never propagates (FR-008: memory I/O stays non-blocking): the
    snapshot degrades to empty items, persist_failed=True, and the
    validator re-hashes it — so its memo key can never collide with a
    healthy snapshot's (FR-006)."""
    if run_id == "":
        return snap
    try:
        data = recall_snapshot_canonical(
            snap.bank, snap.watermark, snap.query_hash, snap.items, snap.degraded
        )
        ref = LocalFileStore().put("recall_snapshot", run_id, f"{snap.snapshot_hash}.json", data)
        return snap.model_copy(update={"ref": ref})
    except Exception:
        logger.warning("recall snapshot persistence failed; degrading", exc_info=True)
        return RecallSnapshot(
            query_hash=snap.query_hash,
            bank=snap.bank,
            watermark=snap.watermark,
            items=[],
            degraded=True,
            persist_failed=True,
        )


@activity.defn
async def recall_snapshot(inp: RecallInput) -> RecallSnapshot:
    """Never raises: an unreachable backend degrades to an empty snapshot
    (logged) rather than blocking the pipeline on memory. The healthy
    answer is scrubbed item-by-item (FR-012), re-hashed over the scrubbed
    content, and persisted as a content-addressed recall_snapshot artifact
    (021 FR-001/FR-005): the file bytes are the hashed bytes."""
    try:
        memory = _backend(inp.base_url, inp.backend)
        async with heartbeat_while(activity.heartbeat):
            snap = await memory.recall(inp.bank, inp.query, inp.filters, inp.watermark)
        # Rebuild (not model_copy) so the validator re-hashes the SCRUBBED
        # content: hash, persisted bytes and what the stage saw all agree.
        scrubbed = RecallSnapshot(
            query_hash=snap.query_hash,
            bank=snap.bank,
            watermark=snap.watermark,
            items=[scrub(i) for i in snap.items],
            degraded=snap.degraded,
        )
        return _persisted(scrubbed, inp.run_id)
    except Exception:
        logger.warning("recall degraded to empty snapshot", exc_info=True)
        query_hash = recall_query_hash(inp.bank, inp.query, inp.filters, inp.watermark)
        degraded = RecallSnapshot(
            query_hash=query_hash,
            bank=inp.bank,
            watermark=inp.watermark or "unknown",
            items=[],
            degraded=True,
        )
        # 021 R-5/Q3: a backend-degraded snapshot is what the stage saw — it
        # is persisted too (hash-named, so retries are idempotent) unless
        # persistence itself fails, in which case _persisted degrades again.
        return _persisted(degraded, inp.run_id)


@dataclass
class RetainInput:
    item: RetainItem
    backend: str = "fake"
    base_url: str = "http://localhost:8888"


@activity.defn
async def retain(inp: RetainInput) -> None:
    """Raises on backend failure (unlike recall) so Temporal's own
    RetryPolicy retries in the background, per ARCHITECTURE.md §12."""
    memory = _backend(inp.base_url, inp.backend)
    scrubbed = inp.item.model_copy(update={"text": scrub(inp.item.text)})
    async with heartbeat_while(activity.heartbeat):
        await memory.retain(scrubbed)


@dataclass
class WatermarkInput:
    bank: str
    backend: str = "fake"
    base_url: str = "http://localhost:8888"


@activity.defn
async def capture_watermark(inp: WatermarkInput) -> str:
    memory = _backend(inp.base_url, inp.backend)
    async with heartbeat_while(activity.heartbeat):
        return await memory.current_watermark(inp.bank)


@dataclass
class ReflectInput:
    bank: str
    backend: str = "fake"
    base_url: str = "http://localhost:8888"


@activity.defn
async def reflect(inp: ReflectInput) -> None:
    memory = _backend(inp.base_url, inp.backend)
    async with heartbeat_while(activity.heartbeat):
        await memory.reflect(inp.bank)


@dataclass
class PromoteInput:
    project_banks: list[str]
    org_bank: str
    min_projects: int = 2
    backend: str = "fake"
    base_url: str = "http://localhost:8888"


@activity.defn
async def promote_org_learnings(inp: PromoteInput) -> int:
    """Nightly cross-project gotcha promotion (E-25). Unlike
    recall_snapshot this RAISES on backend failure: an empty recall here
    would read as "no gotchas recurred" and the org bank would silently go
    stale -- the nightly job's contract is no silent no-op. Recalled items
    may predate scrubbing or come from another writer, so promoted text is
    scrubbed at this boundary too (same policy as retain)."""
    memory = _backend(inp.base_url, inp.backend)
    async with heartbeat_while(activity.heartbeat):
        items_by_bank: dict[str, list[str]] = {}
        for bank in inp.project_banks:
            snap = await memory.recall(bank, GOTCHA_QUERY, {"kind": MemoryKind.GOTCHA.value}, None)
            items_by_bank[bank] = snap.items
        promoted = promotions(items_by_bank, org_bank=inp.org_bank, min_projects=inp.min_projects)
        for item in promoted:
            await memory.retain(item.model_copy(update={"text": scrub(item.text)}))
    return len(promoted)
