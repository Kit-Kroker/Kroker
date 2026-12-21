"""Activity-config construction for the code stage.

The `ACT` / `LONG_ACT` configs and the `_long_act` role override, split out
of `step.py` for the 1000-line ceiling (024 T021, plan G1) — a pure,
line-neutral move: `step.py` re-imports them under the same names, so every
existing `from sdlc.stages.code.step import …` site keeps working (the
`freeze.py` precedent).

Long-running harness activities use heartbeat timeouts and retry policies
(this slice's AGENTS.md Temporal notes).
"""

from __future__ import annotations

import os
from datetime import timedelta
from typing import TYPE_CHECKING

from temporalio import workflow
from temporalio.common import RetryPolicy

if TYPE_CHECKING:
    from ...core.models import RoleConfig


# O2 (be2-owner-gate.md): the 30 s heartbeat replaces the old 60-minute default. The
# env knob keeps overriding it in whole minutes for an operator who must; unset or 0
# means O2's bound. The harness beats every 10 s (harness.base.BEAT_INTERVAL_S), a
# third of this bound, and run_coding_task beats across its whole body.
O2_HEARTBEAT = timedelta(seconds=30)
LONG_ACT_HEARTBEAT_MINUTES = int(os.environ.get("SDLC_LONG_ACTIVITY_HEARTBEAT_MINUTES", "0"))
LONG_ACT_TIMEOUT_HOURS = int(os.environ.get("SDLC_LONG_ACTIVITY_TIMEOUT_HOURS", "4"))


def _long_heartbeat(minutes: int | None) -> timedelta:
    """An explicit role heartbeat in minutes wins; otherwise O2's 30 s."""
    return timedelta(minutes=minutes) if minutes else O2_HEARTBEAT


ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=10),
    heartbeat_timeout=O2_HEARTBEAT,  # O2 (T224): every ACT body beats (heartbeat_while)
    retry_policy=RetryPolicy(maximum_attempts=3),
)

LONG_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(hours=LONG_ACT_TIMEOUT_HOURS),
    heartbeat_timeout=O2_HEARTBEAT,
    retry_policy=RetryPolicy(maximum_attempts=2),
)


def _long_act(role_cfg: RoleConfig | None = None) -> workflow.ActivityConfig:
    if role_cfg is None:
        return LONG_ACT
    hours = role_cfg.activity_timeout_hours
    minutes = role_cfg.activity_heartbeat_minutes
    if hours is None and minutes is None:
        return LONG_ACT
    return workflow.ActivityConfig(
        start_to_close_timeout=timedelta(hours=hours or LONG_ACT_TIMEOUT_HOURS),
        heartbeat_timeout=_long_heartbeat(minutes),
        retry_policy=RetryPolicy(maximum_attempts=2),
    )
