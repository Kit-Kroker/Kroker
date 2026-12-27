"""Retro export activity (E-32; 027 T109). Owns the storage + env reads the workflow
must not do. Runs export I/O off the event loop via asyncio.to_thread so S3 or disk
latency never stalls other activities."""

from __future__ import annotations

import asyncio

from pydantic import BaseModel, Field
from temporalio import activity

from ..core.models import (
    RunSummary,
)
from .export import write_run_export
from .trace import RunEvent


class RunExportInput(BaseModel):
    run_id: str
    summary: RunSummary
    trace: list[RunEvent] = Field(default_factory=list)


@activity.defn
async def export_run_artifacts(inp: RunExportInput) -> str:
    return await asyncio.to_thread(write_run_export, inp.run_id, inp.summary, inp.trace)
