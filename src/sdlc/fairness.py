"""Fairness across projects and internal priority (FR-PLT-032, ADR-9 amendment).

Every workflow start — client, child, schedule — takes its stamp from this
module and from no other: the fairness key is the project id, and
``priority_key`` puts system work ahead of agent work. Neither value is part
of any contract: the key travels as a ``Priority`` on the start call, never
as a field (the traceability check is an inspect).

The pinned server orders tasks first in, first out until the three
``matching.*`` flags are on (``deploy/temporal/dynamicconfig.yaml``, prod).
With them on, ordering is per partition and approximate at low volume
(ADR-9, measured and adopted 2026-11-24). ``priority_key``: smaller first,
the server's own default 3 and default cap 5. ``fairness_key``: at most 64
bytes; projects of equal weight share a queue.
"""

from __future__ import annotations

import re
from typing import Any

from temporalio.common import Priority

SYSTEM_PRIORITY_KEY = 1
"""System work: maintenance, triage, tidy-up, assessment, reflect, benchmark."""

AGENT_PRIORITY_KEY = 3
"""Agent work: the product pipeline and everything it spawns. The server's own
default, so an unstamped start behaves exactly as it did before T204."""

SYSTEM_WORKFLOWS = frozenset(
    {
        "TriageWorkflow",
        "TidyUpWorkflow",
        "AssessmentWorkflow",
        "MaintenanceWorkflow",
        "MaintenanceKickWorkflow",
        "ReflectWorkflow",
        "BenchmarkWorkflow",
    }
)


def _name_of(wf: Any) -> str:
    # A start names its workflow by class, by run method, or by a plain string
    # (schedules and the operator start by name).
    if isinstance(wf, str):
        return wf
    if isinstance(wf, type):
        return wf.__name__
    return getattr(wf, "__qualname__", getattr(wf, "__name__", "")).split(".")[0]


def fairness_key(project_key: str | None) -> str | None:
    """The project id, folded to what the server takes in a fairness key:
    whitespace becomes one dash, everything else of the id survives as spelled;
    at most 64 bytes, cut at a character and never inside one; nothing left, no
    key."""
    if project_key is None:
        return None
    folded = re.sub(r"\s+", "-", project_key.strip().lower())
    cut = folded.encode("utf-8")[:64]
    while cut:
        try:
            return cut.decode("utf-8")
        except UnicodeDecodeError:
            cut = cut[:-1]  # the cut landed inside a character: drop the orphan
    return None  # nothing left to fold


def project_key_of_repo(repo: str) -> str:
    """A repo without a project is its own project (the CLI's convention since
    assessment): the directory's own name, folded for the stamp."""
    return (repo.rstrip("/").rsplit("/", 1)[-1] or repo).strip().lower()


def workflow_priority(wf: Any, *, project_key: str | None = None) -> Priority:
    """The stamp of one start: system work ahead of agent work, keyed by the
    project. Classification is by the workflow's name; a workflow this module
    has never heard of is agent work (the fail-safe default)."""
    key = fairness_key(project_key)
    return Priority(
        priority_key=(
            AGENT_PRIORITY_KEY if _name_of(wf) not in SYSTEM_WORKFLOWS else SYSTEM_PRIORITY_KEY
        ),
        fairness_key=key,
        fairness_weight=1.0 if key is not None else None,
    )


async def start_run(
    client: Any,
    wf: Any,
    arg: Any,
    *,
    id: str,
    task_queue: str,
    project_key: str | None = None,
    **kwargs: Any,
) -> Any:
    """The one client start helper (FR-PLT-032): every client start goes
    through here, so every run carries its fairness key and its priority."""
    return await client.start_workflow(
        wf,
        arg,
        id=id,
        task_queue=task_queue,
        priority=workflow_priority(wf, project_key=project_key),
        **kwargs,
    )
