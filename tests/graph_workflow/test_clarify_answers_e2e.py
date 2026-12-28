"""030 T013 (temporal e2e): a person's clarify answer reaches the next run.

Run 1 on a repository stores the answer its person gave (the storage fix,
T011). Run 2 on the same repository has that answer in its clarify prompt.
A run on another repository does not. With the store call removed, run 2
has nothing to recall, which proves the assertion above can fail.

The fake memory is the activity module's process singleton, so it is cleared
before every test. The clarify prompt is read from the captured history: the
clarify activities' input payloads, as the replay pins read them.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest
from temporalio.api.enums.v1 import EventType

from sdlc.converter import sdlc_data_converter
from sdlc.memory.activities import (
    _fake_singleton,
    capture_watermark,
    recall_snapshot,
    reflect,
    retain,
)
from tests.fakes.canned import e2e_config, greenfield_idea
from tests.fakes.fake_deploy import reset as reset_deploy
from tests.replay.harness import GRAPH_STARTER, capture
from tests.replay.scenarios import Scenario, _base_activities, _drive_happy

pytestmark = pytest.mark.temporal

_STORED_MARKER = "Project decision, given as an answer"
_ANSWER = "Answer: yes"
_QUESTION = "Anonymous access ok?"


@pytest.fixture(autouse=True)
def _fresh_fake_memory():
    _fake_singleton._entries.clear()
    yield
    _fake_singleton._entries.clear()


def _cfg():
    cfg = e2e_config()
    cfg.memory.enabled = True
    cfg.memory.backend = "fake"
    cfg.deploy.enabled = True  # the happy drive approves deploy: the run ships
    return cfg


def _activities() -> list:
    return [*_base_activities(), capture_watermark, recall_snapshot, retain, reflect]


def _scenario(name: str, idea) -> Scenario:
    return Scenario(
        name,
        idea,
        _cfg,
        _activities,
        _drive_happy,
        before=reset_deploy,
        golden=False,
    )


def _clarify_prompt_texts(history) -> list[str]:
    """The input of every clarify activity in the history, as text. The
    clarify agent's prompt, with its recalled memory, rides that input."""
    texts: list[str] = []
    for event in history.events:
        if event.event_type != EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED:
            continue
        attrs = event.activity_task_scheduled_event_attributes
        if "clarify" not in attrs.activity_type.name:  # agent__clarify_agent__model_request
            continue
        values = sdlc_data_converter.payload_converter.from_payloads(list(attrs.input.payloads))
        texts.extend(str(v) for v in values)
    return texts


async def _run(name: str, idea, monkeypatch: Any, tmp_path: Any, *, sandboxed: bool = True):
    captured = await capture(
        _scenario(name, lambda: idea),
        GRAPH_STARTER,
        monkeypatch,
        tmp_path,
        sandboxed=sandboxed,
    )
    assert captured.golden["close"].startswith("deployed:"), captured.golden["close"]
    texts = _clarify_prompt_texts(captured.history)
    # a vacuous pass would read an empty list as "nothing mentioned"
    assert texts, "no clarify activity input in the history"
    return texts


def _mentions(texts: list[str], needle: str) -> bool:
    return any(needle in text for text in texts)


@pytest.mark.asyncio
async def test_an_answer_from_run_one_reaches_run_two_on_the_same_repository(monkeypatch, tmp_path):
    run_one = await _run("clarify-answers-one", greenfield_idea(), monkeypatch, tmp_path)
    assert not _mentions(run_one, _STORED_MARKER)  # nothing stored before run one

    run_two = await _run("clarify-answers-two", greenfield_idea(), monkeypatch, tmp_path)
    assert _mentions(run_two, _QUESTION)
    assert _mentions(run_two, _ANSWER)
    assert _mentions(run_two, _STORED_MARKER)


@pytest.mark.asyncio
async def test_a_run_on_another_repository_does_not_get_the_answer(monkeypatch, tmp_path):
    await _run("clarify-answers-first", greenfield_idea(), monkeypatch, tmp_path)

    other = greenfield_idea().model_copy(update={"repo_url": "/other/repo"})
    run_other = await _run("clarify-answers-other", other, monkeypatch, tmp_path)
    assert not _mentions(run_other, _STORED_MARKER)
    assert not _mentions(run_other, _ANSWER)


@pytest.mark.asyncio
async def test_without_the_store_call_run_two_has_nothing_to_recall(monkeypatch, tmp_path):
    """Sensitivity: the store call is removed. Run two then gets no answer,
    so the first e2e test above would fail. The run is unsandboxed so the
    monkeypatch reaches the workflow's step."""

    async def _no_store(*args: Any, **kwargs: Any) -> None:
        return None

    # `sdlc.stages.clarify.step` names the step function (the package re-exports it),
    # so the module is fetched by import, not by a dotted path.
    step_module = importlib.import_module("sdlc.stages.clarify.step")
    monkeypatch.setattr(step_module, "store_answers", _no_store)
    await _run(
        "clarify-answers-no-store-one", greenfield_idea(), monkeypatch, tmp_path, sandboxed=False
    )
    run_two = await _run(
        "clarify-answers-no-store-two", greenfield_idea(), monkeypatch, tmp_path, sandboxed=False
    )
    assert not _mentions(run_two, _STORED_MARKER)
    assert not _mentions(run_two, _ANSWER)


# ============================================================================
# 030 T013, third bullet: the clarify gate OFF adds nothing. With the gate OFF
# the clarifier's own suggestion is auto-accepted and never submitted, so the
# store must write no clarification entry, and no later run may see one.
# ============================================================================


async def _drive_clarify_off(handle: Any, env: Any) -> None:
    """The clarify gate never asks, so there is no clarify wait or signal.
    _drive_happy would wait for `awaiting:clarify` and hang here."""
    from tests.replay.scenarios import A, decide

    for gate in ("architecture", "plan", "deploy"):
        await decide(handle, gate, 1, A)


def _clarification_entries() -> list:
    return [
        entry
        for entries in _fake_singleton._entries.values()
        for entry in entries
        if entry.kind.value == "clarification"
    ]


@pytest.mark.asyncio
async def test_with_the_clarify_gate_off_the_run_stores_no_answer(monkeypatch, tmp_path):
    from sdlc.core.models import GateConfig, GatePolicy

    def _cfg_gate_off():
        cfg = _cfg()
        cfg.gates["clarify"] = GateConfig(policy=GatePolicy.OFF)
        return cfg

    scenario = Scenario(
        "clarify-answers-gate-off",
        greenfield_idea,
        _cfg_gate_off,
        _activities,
        _drive_clarify_off,
        before=reset_deploy,
        golden=False,
    )
    stored_before = len(_clarification_entries())
    captured = await capture(scenario, GRAPH_STARTER, monkeypatch, tmp_path, sandboxed=True)

    assert captured.golden["close"].startswith("deployed:"), captured.golden["close"]
    # The clarify stage really ran: a vacuous pass would see no clarify input.
    texts = _clarify_prompt_texts(captured.history)
    assert texts, "no clarify activity input in the history"
    assert not _mentions(texts, _STORED_MARKER)
    assert stored_before == 0
    assert _clarification_entries() == []
