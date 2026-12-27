"""028 T002: the frozen pre-028 replay anchors still replay.

``fixtures/pre028/`` holds byte-identical copies of two histories taken before
028 changed recorded fixtures. They are copied once with ``cp``, never edited,
and never written by a capture test. Re-capturing the nine goldens replaces
the evidence that the calibration marker works, so these copies stay as the
anchor that the marker does not change command sequences.

Stop-guard SG-2: a replay failure means the command sequence changed. Never
re-record these files to turn it green (tests/replay/AGENTS.md).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from temporalio.client import WorkflowHistory

from sdlc.workflows.crew import CrewTaskWorkflow
from sdlc.workflows.deployment import DeploymentWorkflow
from sdlc.workflows.graph import GraphWorkflow
from tests.replay.harness import replayer

PRE028 = Path(__file__).parent / "fixtures" / "pre028"


def _load_pre028(name: str) -> WorkflowHistory:
    data = json.loads((PRE028 / f"{name}.json").read_text(encoding="utf-8"))
    return WorkflowHistory.from_json(data["workflow_id"], json.dumps(data["history"]))


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["greenfield_happy", "plan_revise_approve"])
async def test_pre028_history_replays(name):
    result = await replayer(GraphWorkflow, DeploymentWorkflow, CrewTaskWorkflow).replay_workflow(
        _load_pre028(name), raise_on_replay_failure=True
    )
    assert result.replay_failure is None
