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
    # 027 T220: a start resolves no queue and stamps none. Routing is by class, the activity's
    # own (pools.on_class at every call site), and whether a run routes is the run's own fact —
    # the queue it was started on: `task_queue` here, passed through untouched. A demo run's
    # `kroker-demo-*` queue keeps its activities with its own worker by that rule alone (027
    # T117, measured: the run died at its first harness activity when they were routed away).
    # The two queue fields of a run's config stay as the caller left them; nothing reads them.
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
    # 027 T204 (FR-PLT-032): the run's stamp — agent work, keyed by the config's
    # project — set here, at the one client helper for GraphWorkflow runs. The
    # import stays inside the function: this module imports no Temporal code.
    from ..fairness import workflow_priority

    return await client.start_workflow(
        run,
        run_input,
        id=id,
        task_queue=task_queue,
        execution_timeout=timedelta(hours=hours),
        priority=workflow_priority(
            run, project_key=getattr(getattr(run_input, "cfg", None), "project_key", None)
        ),
    )


async def start_p7_run(
    client: Any,
    run: Any,
    start: Any,
    *,
    id: str,
    task_queue: str,
    self_hosted: bool,
) -> Any:
    """Start a chain run from a ``GraphStart`` (027 T415): the control plane's start.

    The workflow sets the run's search attributes; the title is the starter's to set, and only
    when the deployment is self-hosted: no payload codec encrypts a search attribute
    (FR-HYB-004).
    """
    from ..fairness import workflow_priority
    from ..observability.search_attributes import at_start

    config = start.agent_config.value.get("config") or {}
    return await client.start_workflow(
        run,
        start,
        id=id,
        task_queue=task_queue,
        execution_timeout=timedelta(hours=config.get("execution_timeout_hours", 168)),
        priority=workflow_priority(run, project_key=start.project_id),
        search_attributes=at_start({"KrokerTitle": start.title} if self_hosted else {}),
    )
