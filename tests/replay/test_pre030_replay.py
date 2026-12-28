"""030 T007: the frozen pre-030 anchor for the clarify-answers storage fix.

``fixtures/pre030/`` holds one history captured BEFORE any of the storage
fix touches ``src/``: a greenfield run with memory on (fake backend), the
repository ``/fake/repo`` set, its one clarify question answered by a
person, driven to the run's end. The storage fix must not change what a
recorded run replays - its patch marker is taken only when there is an
answer to store, and this history HAS one, so the anchor proves the
marker path leaves recorded runs alone (research R5).

The capture test below is the ONLY writer of that folder (the writer named
in rule 1 of ``tests/replay/AGENTS.md``). It runs ONCE, from unmodified
source, behind its own switch ``SDLC_CAPTURE_MEMORY_ANSWERS`` - never
``SDLC_CAPTURE_HISTORIES`` - records twice, compares the command
projections (SG-1), and writes the history once. The folder is never
re-recorded afterwards (SG-2): a replay failure means the command
sequence changed and is escalated, never captured away.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from temporalio.api.enums.v1 import EventType
from temporalio.client import WorkflowHistory

from sdlc.converter import sdlc_data_converter
from sdlc.memory.activities import RetainInput
from tests.replay.harness import GRAPH_STARTER, capture, replayer, source_commit
from tests.replay.memory_answers import NAME, SCENARIO
from tests.replay.projection import command_projection

PRE030 = Path(__file__).parent / "fixtures" / "pre030"


def _load_pre030() -> WorkflowHistory:
    data = json.loads((PRE030 / f"{NAME}.json").read_text(encoding="utf-8"))
    return WorkflowHistory.from_json(data["workflow_id"], json.dumps(data["history"]))


@pytest.mark.temporal
@pytest.mark.skipif(
    os.environ.get("SDLC_CAPTURE_MEMORY_ANSWERS") != "1",
    reason="fixture capture runs once, from pre-fix source (030 T007)",
)
@pytest.mark.asyncio
async def test_capture_memory_answers_history(monkeypatch, tmp_path):
    """Capture-twice (SG-1) into the frozen pre030 folder, and nowhere else."""
    first = await capture(SCENARIO, GRAPH_STARTER, monkeypatch, tmp_path / "a", sandboxed=True)
    second = await capture(SCENARIO, GRAPH_STARTER, monkeypatch, tmp_path / "b", sandboxed=True)
    assert first.golden["commands"] == second.golden["commands"], "SG-3: unstable commands"
    PRE030.mkdir(parents=True, exist_ok=True)
    (PRE030 / f"{NAME}.json").write_text(
        json.dumps(
            {
                "workflow_id": first.workflow_id,
                "workflow": GRAPH_STARTER.name,
                "source_commit": source_commit(),
                "history": json.loads(first.history.to_json()),
            },
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_pre030_history_replays():
    """The anchor replays on today's source - and must still replay after
    the storage fix lands (that is what it is for)."""
    result = await replayer().replay_workflow(_load_pre030(), raise_on_replay_failure=True)
    assert result.replay_failure is None


def test_fixture_holds_an_answered_question_and_the_summary_retain():
    """PIN (030 T007): the frozen history is the precondition the marker
    needs - one answered clarify question (the `answer_question` signal)
    and the requirements summary's retain (`stage_summary`) - so the
    storage fix has a history that exercises its patch point. Never
    re-record the fixture to change it."""
    data = json.loads((PRE030 / f"{NAME}.json").read_text(encoding="utf-8"))
    assert data["workflow"] == "GraphWorkflow"
    assert len(data["source_commit"]) == 40
    history = WorkflowHistory.from_json(data["workflow_id"], json.dumps(data["history"]))

    answered = [
        e.workflow_execution_signaled_event_attributes.signal_name
        for e in history.events
        if e.event_type == EventType.EVENT_TYPE_WORKFLOW_EXECUTION_SIGNALED
    ]
    assert answered.count("answer_question") == 1

    commands = command_projection(history)
    assert commands.count("activity:capture_watermark") == 1

    kinds = []
    clarify_retain = None
    for event in history.events:
        if event.event_type != EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED:
            continue
        attrs = event.activity_task_scheduled_event_attributes
        if attrs.activity_type.name == "retain":
            (inp,) = sdlc_data_converter.payload_converter.from_payloads(
                list(attrs.input.payloads), [RetainInput]
            )
            kinds.append(inp.item.kind)
            if clarify_retain is None:
                clarify_retain = inp.item
    # The full memory-on happy path: the clarify summary (FIRST - the one
    # the storage fix extends with answers), then gate feedbacks, per-stage
    # summaries and the run summary. Pinned exactly, so any change to what
    # a memory-on run retains breaks this pin loudly.
    assert kinds == [
        "stage_summary",  # clarify: the summary's retain
        "gate_feedback",  # architecture#1 approve
        "stage_summary",  # architect
        "gate_feedback",  # plan#1 approve
        "stage_summary",  # plan
        "stage_summary",  # analyze
        "gate_feedback",  # merge (passed, no human decision)
        "gate_feedback",  # deploy#1 approve
        "run_summary",  # retro
    ]
    # THE summary's retain (precode.py after clarify): kind stage_summary,
    # the clarify summary text, tagged with the stage and the run.
    assert clarify_retain is not None
    assert clarify_retain.kind == "stage_summary"
    assert clarify_retain.text.startswith("clarify: ")
    assert clarify_retain.metadata["stage"] == "clarify"
