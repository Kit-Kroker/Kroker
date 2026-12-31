"""Starting a chain run from a ``GraphStart`` (027 T415, T417).

Pure of the engine's content modules, so that the control plane (``kroker_server.run_gateway``)
may import it: ``sdlc.graph.start`` reaches the graph store and, through it, content.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio.common import WorkflowIDReusePolicy

from .fairness import start_run
from .observability.search_attributes import at_start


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
    config = start.agent_config.value.get("config") or {}
    return await start_run(  # the one client start helper: it stamps the priority and the key
        client,
        run,
        start,
        id=id,
        task_queue=task_queue,
        project_key=start.project_id,
        id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,  # a run id is never reused
        execution_timeout=timedelta(hours=config.get("execution_timeout_hours", 168)),
        search_attributes=at_start(
            {"KrokerCompanyId": start.company_id}
            | ({"KrokerTitle": start.title} if self_hosted else {})
        ),
    )
