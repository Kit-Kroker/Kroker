"""Client-side graph run start (E-75 spec §6.1; E-77 start-time persistence).

Every CLIENT start site (CLI, dashboard, operator) starts a GraphWorkflow
through here, so the pinned graph lands in the store at start. Children
started inside a workflow (tidy-up, benchmark) cannot do file I/O and are
backfilled from history by the dashboard (§6.2). `client` and `run` are
duck-typed: this module imports no Temporal or workflow code, so sdlc.graph
stays pure and workflow modules never reach it (pinned).

E-77 (R-8, FR-011/013/022): before the start, this writes the graph identity
+ layout, a registry snapshot and a per-run pointer. Every write is guarded:
a storage hiccup warns and the run still starts; `latest` is never written.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from .store import GraphStore, RunGraphPointer

_log = logging.getLogger(__name__)


async def start_graph_run(
    client: Any,
    run: Any,
    run_input: Any,
    *,
    id: str,
    task_queue: str,
    store: GraphStore | None = None,
) -> Any:
    st = store if store is not None else GraphStore()
    # 024 R6/W-3/W-4: routing is resolved on the CLIENT, once, at start —
    # a function-level import on purpose: sdlc.graph's module-level import
    # pin (tests/graph/test_graph_purity.py) keeps workflow modules free of
    # Temporal code at import time, and this path only ever runs client-side.
    from ..pools import require_harness_poller, resolve_harness_queue, resolve_light_queue

    # A demo run drives its own worker on a `kroker-demo-*` queue. Neither queue is stamped on
    # it: a stamped harness queue would hand its scripted harness activities to the real harness
    # worker of a running stack (027 T117, measured: the run died at its first harness activity).
    demo = task_queue.startswith("kroker-demo-")
    q = resolve_harness_queue()
    light_q = resolve_light_queue()
    if q and not demo:
        await require_harness_poller(client, q)
        run_input.cfg.harness_queue = q
    if light_q and not demo:
        cfg = getattr(run_input, "cfg", None)
        if cfg is not None and hasattr(cfg, "light_queue") and cfg.light_queue is None:
            cfg.light_queue = light_q
    try:
        st.put(run_input.graph)  # identity + layout (E-77), never `latest`
    except Exception:  # noqa: BLE001 -- a storage hiccup must not block a run; §6.2 backfills
        _log.warning("graph store write failed for %s", id, exc_info=True)
    registry_sha: str | None
    try:
        registry_sha = st.put_registry()  # the shipped registry snapshot
    except Exception:  # noqa: BLE001
        _log.warning("registry snapshot write failed for %s", id, exc_info=True)
        registry_sha = None
    try:
        st.put_pointer(
            RunGraphPointer(
                run_id=id,
                graph_sha=run_input.graph.content_sha(),
                layout_sha=run_input.graph.document_sha(),
                registry_sha=registry_sha,
                roles=dict(run_input.roles),
                started_at=datetime.now(UTC),
            )
        )
    except Exception:  # noqa: BLE001 -- the pointer is never fatal (FR-012)
        _log.warning("run pointer write failed for %s", id, exc_info=True)
    # O4 (027 T226): the absolute ceiling. Every limit of the run lives on the pipeline's
    # config; a caller whose input predates the field gets O4's default.
    hours = getattr(getattr(run_input, "cfg", None), "execution_timeout_hours", 168)
    return await client.start_workflow(
        run,
        run_input,
        id=id,
        task_queue=task_queue,
        execution_timeout=timedelta(hours=hours),
    )
