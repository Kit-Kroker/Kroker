"""The sandbox activities of a code task (027 T209; CR-P3-03 names them, the queue map holds their
rows): create, attach and stop.

They are Temporal activities, registered with the worker and routed on the ``kroker-sandbox``
class, and the harness activity calls them in-process: a code task's sandbox lives inside one
attempt of :func:`sdlc.stages.code.activities.run_coding_task`, so no workflow command changes
with them and no history needs a patch. ``sandbox_create`` and ``sandbox_attach`` are one ensure
— the runtime creates the sandbox if it is absent, attaches to it if it is the one the spec asks
for, and makes it again if it is not — under two names, because the first is what a first attempt
does and the second what a retry does. The run's cleanup and the janitor end sandboxes through
:func:`sdlc.sandbox.task.stop_task_sandbox`.
"""

from __future__ import annotations

from temporalio import activity

from sdlc.harness.models import CheckpointRecord
from sdlc.sandbox import checkpoint
from sdlc.sandbox.checkpoint import (
    RestoreRecord,
    SandboxCheckpointInput,
    SandboxRestoreInput,
)
from sdlc.sandbox.policy import worker_runtime
from sdlc.sandbox.runtime import Sandbox, sandbox_id_for
from sdlc.sandbox.task import (
    SandboxRecord,
    SandboxTaskInput,
    ensure_task_sandbox,
)

__all__ = [
    "ACTIVITIES",
    "sandbox_attach",
    "sandbox_checkpoint",
    "sandbox_create",
    "sandbox_restore",
    "sandbox_stop",
]


@activity.defn
def sandbox_create(inp: SandboxTaskInput) -> SandboxRecord:
    """Make the sandbox of a code task if it is absent; attach to it if it is there and is the
    one the spec asks for; make it again if it is not."""
    _, record = ensure_task_sandbox(inp, worker_runtime())
    return record


@activity.defn
def sandbox_attach(inp: SandboxTaskInput) -> SandboxRecord:
    """Attach to the sandbox of a code task, or have it made again: what a later attempt does,
    and the same ensure as ``sandbox_create``."""
    _, record = ensure_task_sandbox(inp, worker_runtime())
    return record


@activity.defn
def sandbox_stop(inp: SandboxTaskInput) -> None:
    """End the sandbox of a code task; one that is already gone is no failure."""
    runtime = worker_runtime()
    runtime.stop(Sandbox(sandbox_id_for(inp.run_id, inp.task_id), runtime.tier, ""))


@activity.defn
def sandbox_checkpoint(inp: SandboxCheckpointInput) -> CheckpointRecord:
    """Push the task's checkpoint branch and store its session snapshot (FR-PLT-021)."""
    return checkpoint.checkpoint(inp)


@activity.defn
def sandbox_restore(inp: SandboxRestoreInput) -> RestoreRecord:
    """Re-make a lost worktree and the harness session from the checkpoint (FR-PLT-021)."""
    return checkpoint.restore(inp)


ACTIVITIES = [
    sandbox_create,
    sandbox_attach,
    sandbox_checkpoint,
    sandbox_restore,
    sandbox_stop,
]
