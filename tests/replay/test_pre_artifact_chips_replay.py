"""027 T426: the frozen pre-artifact-chips replay anchors still replay.

``fixtures/pre_artifact_chips/`` holds byte-identical copies of five histories recorded before
T426 added ``publish_artifact_version`` commands behind ``workflow.patched("artifact-chips")``.
They are copied once from HEAD with ``cp``, never edited, and never written by a capture test
(tests/replay/AGENTS.md, rule 1). Three things are checked for each of them:

- it replays through the current graph workflows with no replay failure: a history recorded
  before the patch carries no ``artifact-chips`` marker, so the new publishes stay off for it;
- its command projection holds fewer ``publish_artifact_version`` than the current golden,
  which is the re-baseline's proof that the new commands are new and not a change of old ones;
- the file is still the one that was copied: its sha256 is pinned here.

Stop-guard SG-2: a replay failure means the command sequence changed. Never re-record these
files to turn it green (tests/replay/AGENTS.md).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from temporalio.client import WorkflowHistory

from sdlc.workflows.crew import CrewTaskWorkflow
from sdlc.workflows.deployment import DeploymentWorkflow
from sdlc.workflows.graph import GraphWorkflow
from tests.replay.harness import GOLDEN, HISTORIES, load_golden, replayer
from tests.replay.projection import command_projection

ANCHORS = Path(__file__).parent / "fixtures" / "pre_artifact_chips"
PUBLISH = "activity:publish_artifact_version"
# the sha256 of each copy, as taken from HEAD's histories/ when it was frozen
PINNED = {
    "brownfield_happy": "2ec296dfc75cc08ccb7bf77f067ecbf3f2337e9b2867e8cfe84c5264b6630252",
    "greenfield_happy": "65ca859bfe436135c6d0edb3ab04b37e9f9b6cadee8a635aeee4948764add56f",
    "plan_revise_approve": "d52e4cadf8572050530cc9e1f49d65cd1da91ee123e2eade30c8380d3105104d",
    "research_greenfield": "72d091f3cb89f6e8c5c8454b76caa8c430ed60898b43851aa3b36b97dc080f91",
    "waves": "5adb8914396d3fb8791498288fd14c2835f084e46af77f8f321305fa212f5004",
}
NAMES = sorted(PINNED)


def _load(name: str) -> WorkflowHistory:
    data = json.loads((ANCHORS / f"{name}.json").read_text(encoding="utf-8"))
    return WorkflowHistory.from_json(data["workflow_id"], json.dumps(data["history"]))


@pytest.mark.asyncio
@pytest.mark.parametrize("name", NAMES)
async def test_pre_artifact_chips_history_replays(name):
    result = await replayer(GraphWorkflow, DeploymentWorkflow, CrewTaskWorkflow).replay_workflow(
        _load(name), raise_on_replay_failure=True
    )
    assert result.replay_failure is None


@pytest.mark.parametrize("name", NAMES)
def test_pre_artifact_chips_history_has_fewer_publishes_than_its_golden(name):
    frozen = command_projection(_load(name)).count(PUBLISH)
    current = load_golden(name)["commands"].count(PUBLISH)
    assert frozen > 0, f"{name}: the frozen history publishes nothing: not an anchor of the chain"
    assert frozen < current, f"{name}: frozen {frozen} publishes, golden {current}"


@pytest.mark.parametrize("name", NAMES)
def test_pre_artifact_chips_file_is_still_the_copy_that_was_frozen(name):
    digest = hashlib.sha256((ANCHORS / f"{name}.json").read_bytes()).hexdigest()
    assert digest == PINNED[name], f"{name} was edited or re-recorded"


def test_no_capture_writer_can_reach_the_anchors():
    anchors = ANCHORS.resolve()
    for target in (HISTORIES, GOLDEN):
        assert anchors not in target.resolve().parents and target.resolve() != anchors
    replay = Path(__file__).parent
    for module in sorted(replay.glob("*.py")):
        if module.name == Path(__file__).name:
            continue
        text = module.read_text(encoding="utf-8")
        assert "pre_artifact_chips" not in text, f"{module.name} names the frozen anchors"
