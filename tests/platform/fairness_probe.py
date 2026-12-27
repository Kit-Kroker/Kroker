"""The probe of T204's docker row, in its own module.

The workflow sandbox re-imports the module a workflow is defined in when the
worker validates it, and the test module reads the file system as it loads
(ROOT, DYNAMIC_CONFIG) — which a workflow may not (the same boundary the
replayer holds). This module loads without touching anything: a list, two
decorated callables, nothing else.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

from temporalio import activity, workflow

ORDER: list[str] = []


@activity.defn
async def probe(project: str) -> str:
    ORDER.append(project)
    await asyncio.sleep(0.05)
    return project


@workflow.defn
class FairProbe:
    @workflow.run
    async def run(self, project: str) -> str:
        return await workflow.execute_activity(
            probe, project, start_to_close_timeout=timedelta(seconds=30)
        )
