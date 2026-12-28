"""027 T232 / T233 (stage BE-2, O2): a body beats while its work is blocked.

O2 (``be2-owner-gate.md``) puts a 30 s heartbeat bound on every step config whose start_to_close
exceeds 2 minutes. A bound is safe only on a body that beats: a body that holds its slot in
silence fails a healthy run at 30 s. T224 wrapped the bodies and proved the bound itself with a
probe (``tests/graph_workflow/test_step_heartbeat.py``: a silent attempt is retried within 30 s on
a real server). This file is the other half of the evidence, one row per real body: while the
body's work is blocked, beats reach Temporal.

How a row works. The body's inner work is replaced by a block that sleeps: a thread for the bodies
that shed their work with ``to_thread``, an ``await`` for the bodies that keep the loop.
``activity.heartbeat`` becomes a recorder (outside an activity context the real one raises), and
the body's module sees ``heartbeat_while`` at 20 ms instead of its 10 s cadence, so a row costs a
quarter of a second and not half a minute. A row goes red when a wrapper is removed: nothing beats.
"""

from __future__ import annotations

import asyncio
import functools
import importlib
import time
from collections.abc import Awaitable, Callable
from types import ModuleType
from typing import Any

import pytest
from temporalio import activity

import sdlc.harness.base as harness_base

BEAT_INTERVAL_S = 0.02
BLOCK_S = 0.25
DONE = "done-after-blocking"


async def beats_while_blocked(
    monkeypatch: pytest.MonkeyPatch,
    module: ModuleType,
    inner: str,
    wrapper: Callable[[Any], Awaitable[Any]],
    *,
    awaited: bool = False,
) -> list[int]:
    """Run ``wrapper`` with ``module.<inner>`` replaced by a block; return the beats it sent."""
    beats: list[int] = []
    monkeypatch.setattr(activity, "heartbeat", lambda *details: beats.append(len(details)))
    fast = functools.partial(harness_base.heartbeat_while, interval_s=BEAT_INTERVAL_S)
    monkeypatch.setattr(module, "heartbeat_while", fast)
    if awaited:

        async def blocked(inp: Any) -> str:
            await asyncio.sleep(BLOCK_S)
            return DONE

    else:

        def blocked(inp: Any) -> str:  # type: ignore[misc]
            time.sleep(BLOCK_S)
            return DONE

    monkeypatch.setattr(module, inner, blocked)
    out = await asyncio.wait_for(wrapper(object()), 30)
    assert out == DONE, f"the wrapper did not return its body's result: {out!r}"
    return beats


# The bodies that shed their blocking work to a thread under heartbeat_while: (module, inner work,
# activity).
# The first three were wrapped by T224 (bounded in T232); the rest close O2's recorded
# remainder (T233).
THREAD_BODIES = [
    ("sdlc.vcs.worktree", "_create_worktree", "create_worktree"),
    ("sdlc.vcs.integration", "_setup_integration_branch", "setup_integration_branch"),
    ("sdlc.vcs.integration", "_merge_into_integration", "merge_into_integration"),
    ("sdlc.vcs.integration", "_prepare_base_worktree", "prepare_base_worktree"),
    ("sdlc.stages.merge.activities", "_measure_coverage", "measure_coverage"),
    ("sdlc.stages.merge.activities", "_open_pull_request", "open_pull_request"),
    ("sdlc.stages.qa.activities", "_scoped_security_scan", "scoped_security_scan"),
    ("sdlc.stages.analyze.activities", "_build_trace_inventory", "build_trace_inventory"),
]

# The bodies that keep the loop (they await a subprocess or a helper) and beat between their
# awaits: the whole body runs inside heartbeat_while, as it is.
AWAITED_BODIES = [
    ("sdlc.stages.qa.activities", "_run_lint", "run_lint"),
    ("sdlc.stages.merge.activities", "_run_integration_checks", "run_integration_checks"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("module_name", "inner", "wrapper_name"), THREAD_BODIES)
async def test_a_thread_body_beats_while_its_work_is_blocked(
    monkeypatch: pytest.MonkeyPatch, module_name: str, inner: str, wrapper_name: str
) -> None:
    module = importlib.import_module(module_name)
    beats = await beats_while_blocked(monkeypatch, module, inner, getattr(module, wrapper_name))
    assert len(beats) >= 2, (
        f"{wrapper_name} sent {len(beats)} beat(s) while blocked for {BLOCK_S:.2f}s; O2's bound "
        f"needs a beat every 10 s or Temporal retries the step"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(("module_name", "inner", "wrapper_name"), AWAITED_BODIES)
async def test_an_awaiting_body_beats_while_its_work_is_blocked(
    monkeypatch: pytest.MonkeyPatch, module_name: str, inner: str, wrapper_name: str
) -> None:
    module = importlib.import_module(module_name)
    beats = await beats_while_blocked(
        monkeypatch, module, inner, getattr(module, wrapper_name), awaited=True
    )
    assert len(beats) >= 2, (
        f"{wrapper_name} sent {len(beats)} beat(s) while blocked for {BLOCK_S:.2f}s; O2's bound "
        f"needs a beat every 10 s or Temporal retries the step"
    )
