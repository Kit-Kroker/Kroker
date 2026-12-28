"""The memory-answers replay scenario (030 T007): one greenfield run with
memory ON (fake backend), a repository set, its clarify question answered
by a person, driven to the run's END.

This module is NOT a test module and the scenario is NOT a member of
`tests.replay.scenarios.SCENARIOS` (the research_retain.py reasoning
applies twice over): every SCENARIOS entry needs a golden file, and the
storage fix would change this history's command sequence the day it
lands - storing answers adds `retain` commands after `ctx.record`. Its
frozen fixture is captured once, from workflow code before any of the
storage fix touches `src/`, by
`test_pre030_replay.test_capture_memory_answers_history`, which listens
to `SDLC_CAPTURE_MEMORY_ANSWERS`, never to `SDLC_CAPTURE_HISTORIES`,
records twice, compares, and writes only `tests/replay/fixtures/pre030/`.

Modelled on research_retain.py (memory-on wiring) and greenfield_happy
(the full-length drive: clarify answered, then architecture, plan and
deploy approved, merge decided by the merge verdict agent as in the
happy path).
"""

from __future__ import annotations

from typing import Any

from sdlc.memory.activities import capture_watermark, recall_snapshot, retain
from tests.replay import scenarios as S
from tests.replay.scenarios import Scenario

NAME = "memory_answers_greenfield"


def cfg():
    c = S.e2e_config()
    c.memory.enabled = True
    c.memory.backend = "fake"
    return c


def activities():
    return [*S._base_activities(), capture_watermark, recall_snapshot, retain]


async def drive(handle: Any, env: Any) -> None:
    await S.answer_clarify(handle)
    for gate in ("architecture", "plan", "deploy"):
        await S.decide(handle, gate, 1, S.A)


SCENARIO = Scenario(
    NAME,
    S.greenfield_idea,  # repo_url="/fake/repo": the run names a repository
    cfg,
    activities,
    drive,
    golden=False,
)


__all__ = ["NAME", "SCENARIO", "activities", "cfg", "drive"]
