"""030 T010 (RED): the stored answers and the clarifier's recall filters.

Rules are data-model.md sections 2 and 3. `build_answer_items` does not exist
yet (red on import), and step.py still recalls with {'stage': 'clarify'} only.
The guard at the end must stay green before and after: with memory off the
clarify prompt is byte-identical to today's.

The answers and repo_key modules are imported INSIDE the tests that need them,
never at module level, so the guard does not go red at collection.
"""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from sdlc.benchmarks.models import QualityScore
from sdlc.core.models import (
    GateConfig,
    GatePolicy,
    IdeaBrief,
    MemoryConfig,
    PipelineConfig,
    ProjectMode,
)
from sdlc.memory.models import RecallSnapshot
from sdlc.stages.clarify.models import ClarifiedRequirements, OpenQuestion
from sdlc.stages.clarify.prompts import clarify_prompt

_WHEN = datetime(2026, 12, 28, 10, 30, tzinfo=UTC)
_REPO_URL = "https://host/me/repo"
_BANK = "project:answers"


def _questions():
    return [
        OpenQuestion(id="q1", question="Anonymous access ok?", why_it_matters="auth"),
        OpenQuestion(id="q2", question="Which region?", why_it_matters="latency"),
    ]


class _Ctx:
    """Stub StageContext: records recall calls and role prompts."""

    def __init__(self, *, memory_items=(), output=None):
        self.recall_calls: list[dict[str, Any]] = []
        self.prompts: list[str] = []
        self._memory = list(memory_items)
        self._output = output or ClarifiedRequirements(
            summary="s",
            functional_requirements=[],
            non_functional_requirements=[],
            out_of_scope=[],
            open_questions=[],
        )

    def stage(self, *a: Any, **k: Any) -> None:
        pass

    def emit(self, *a: Any, **k: Any) -> None:
        pass

    async def recall(self, cfg: Any, bank: str, *, query: str, filters: dict) -> RecallSnapshot:
        self.recall_calls.append({"bank": bank, "query": query, "filters": dict(filters)})
        return RecallSnapshot(query_hash="q", bank=bank, watermark="w", items=list(self._memory))

    async def cached_stage(
        self, cfg: Any, stage: str, key: str, output_type: type, producer: Any, **k: Any
    ) -> tuple[Any, bool]:
        return (await producer(), False)

    async def run_role(self, cfg: Any, role: str, model: str, agent: Any, prompt: str, **k: Any):
        self.prompts.append(prompt)
        return SimpleNamespace(output=self._output)

    async def judge(self, *a: Any, **k: Any) -> QualityScore:
        return QualityScore(score=1.0, judge="contract", rationale="")

    async def record(self, *a: Any, **k: Any) -> None:
        pass


# --- 1 and 2: one item per answered question, in question order ---------------


def test_one_item_per_answered_question_in_question_order():
    from sdlc.stages.clarify.answers import build_answer_items

    from sdlc.memory.models import MemoryKind

    items = build_answer_items(
        title="Hello service",
        questions=_questions(),
        answers={"q2": "B", "q1": "A"},
        repo_url=_REPO_URL,
        run_id="run-1",
        when=_WHEN,
        bank=_BANK,
    )
    assert [i.metadata["question_id"] for i in items] == ["q1", "q2"]
    assert all(i.kind is MemoryKind.CLARIFICATION for i in items)
    assert all(i.bank == _BANK for i in items)


def test_item_text_is_the_pinned_decision_sentence():
    from sdlc.stages.clarify.answers import build_answer_items

    items = build_answer_items(
        title="Hello service",
        questions=_questions()[:1],
        answers={"q1": "yes"},
        repo_url=_REPO_URL,
        run_id="run-1",
        when=_WHEN,
        bank=_BANK,
    )
    assert [i.text for i in items] == [
        'Project decision, given as an answer on 2026-12-28 10:30 UTC, for "Hello service". '
        "Question: Anonymous access ok? Answer: yes"
    ]


# --- 3: metadata ----------------------------------------------------------------


def test_metadata_carries_stage_repo_key_run_and_question_id():
    from sdlc.stages.clarify.answers import build_answer_items

    from sdlc.memory.repo_key import repo_key

    items = build_answer_items(
        title="Hello service",
        questions=_questions()[:1],
        answers={"q1": "yes"},
        repo_url=_REPO_URL,
        run_id="run-1",
        when=_WHEN,
        bank=_BANK,
    )
    assert items[0].metadata == {
        "stage": "clarify",
        "repo": repo_key(_REPO_URL),
        "run_id": "run-1",
        "question_id": "q1",
    }


# --- 4: unanswered and empty answers are skipped ------------------------------


@pytest.mark.parametrize(
    "answers",
    [{"q1": "A"}, {"q1": "A", "q2": ""}],
    ids=["q2-has-no-entry", "q2-is-empty"],
)
def test_unsubmitted_and_empty_answers_store_nothing(answers):
    from sdlc.stages.clarify.answers import build_answer_items

    items = build_answer_items(
        title="Hello service",
        questions=_questions(),
        answers=answers,
        repo_url=_REPO_URL,
        run_id="run-1",
        when=_WHEN,
        bank=_BANK,
    )
    assert [i.metadata["question_id"] for i in items] == ["q1"]


# --- 5: the clarifier's recall filters (data-model section 3) -------------------


@pytest.mark.asyncio
async def test_recall_filters_with_a_repository_are_stage_kind_and_repo():
    from sdlc.memory.repo_key import repo_key
    from sdlc.stages import clarify

    cfg = PipelineConfig(memory=MemoryConfig(enabled=True))
    idea = IdeaBrief(title="t", description="d", mode=ProjectMode.GREENFIELD, repo_url="/fake/repo")
    ctx = _Ctx()
    await clarify.step(
        ctx, cfg=cfg, idea=idea, clarify_agent=None, route_agent=None, probe_agent=None
    )
    assert ctx.recall_calls[0]["filters"] == {
        "stage": "clarify",
        "kind": "clarification",
        "repo": repo_key("/fake/repo"),
    }


@pytest.mark.asyncio
async def test_recall_filters_without_a_repository_are_stage_and_stage_summary():
    from sdlc.stages import clarify

    cfg = PipelineConfig(memory=MemoryConfig(enabled=True))
    idea = IdeaBrief(title="t", description="d", mode=ProjectMode.GREENFIELD)
    ctx = _Ctx()
    await clarify.step(
        ctx, cfg=cfg, idea=idea, clarify_agent=None, route_agent=None, probe_agent=None
    )
    assert ctx.recall_calls[0]["filters"] == {"stage": "clarify", "kind": "stage_summary"}


# --- 6: GUARD, green now and later: memory off keeps the prompt byte-identical --


@pytest.mark.asyncio
async def test_with_memory_off_the_clarify_prompt_is_byte_identical():
    from sdlc.stages import clarify

    cfg = PipelineConfig(
        memory=MemoryConfig(enabled=False),
        gates={"clarify": GateConfig(policy=GatePolicy.OFF)},
    )
    idea = IdeaBrief(title="t", description="d", mode=ProjectMode.GREENFIELD)
    ctx = _Ctx(memory_items=[])
    await clarify.step(
        ctx, cfg=cfg, idea=idea, clarify_agent=None, route_agent=None, probe_agent=None
    )
    assert ctx.prompts == [clarify_prompt(idea.model_dump_json(), [], "")]


# ============================================================================
# 030 T010 (RED), chaos / edge cases: store_answers in answers.py (not written
# yet, so every test here fails on import) and the wiring in step.py.
# data-model.md section 2, "When is an item stored?", is authoritative: ALL
# conditions must hold, and the marker is asked for last.
#
# The gate has no argument of its own: a gate that never asked, or a timeout,
# reaches store_answers as an answers map with nothing submitted.
# ============================================================================


def _store_idea(*, repo: bool) -> IdeaBrief:
    kwargs: dict[str, Any] = {
        "title": "Hello service",
        "description": "d",
        "mode": ProjectMode.GREENFIELD,
    }
    if repo:
        kwargs["repo_url"] = _REPO_URL
    return IdeaBrief(**kwargs)


async def _store(
    ctx: Any,
    *,
    memory: bool = True,
    repo: bool = True,
    answers: dict[str, Any] | None = None,
    marker_taken: bool | None = True,
) -> None:
    from sdlc.stages.clarify.answers import store_answers

    await store_answers(
        ctx,
        cfg=PipelineConfig(memory=MemoryConfig(enabled=memory)),
        idea=_store_idea(repo=repo),
        questions=_questions(),
        answers={"q1": "A", "q2": "B"} if answers is None else answers,
        run_id="run-1",
        when=_WHEN,
        marker_taken=marker_taken,
    )


class _StoreCtx:
    """Stub of the one StageContext method storing answers uses: retain.
    `calls` holds every attempt in call order; `stored` holds the ones that
    completed. Index 0 is the first item in question order."""

    def __init__(self, *, fail_first: bool = False, sleep_first: float = 0.0) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.stored: list[tuple[Any, ...]] = []
        self._fail_first = fail_first
        self._sleep_first = sleep_first

    async def retain(
        self, cfg: Any, kind: Any, bank: str, text: str, metadata: dict[str, str]
    ) -> None:
        import asyncio

        index = len(self.calls)
        item = (kind, bank, text, metadata)
        self.calls.append(item)
        if index == 0 and self._fail_first:
            raise RuntimeError("hindsight is down")
        if index == 0 and self._sleep_first:
            await asyncio.sleep(self._sleep_first)
        self.stored.append(item)


# --- A1. the truth table: each disabled condition stores nothing ----------------


@pytest.mark.parametrize(
    "case",
    [
        pytest.param({"memory": False}, id="memory-off"),
        pytest.param({"answers": {}}, id="gate-off-nothing-submitted"),
        pytest.param({"answers": {"q1": None, "q2": None}}, id="no-answer-came"),
        pytest.param({"answers": {"q1": "", "q2": ""}}, id="answers-are-empty"),
        pytest.param({"repo": False}, id="no-repository"),
    ],
)
@pytest.mark.asyncio
async def test_nothing_is_stored_unless_every_condition_holds(case, monkeypatch):
    from temporalio import workflow

    # A marker consultation is recorded, not raised, so a broad except in the
    # implementation cannot hide it. The condition must short-circuit first.
    consulted: list[str] = []

    def _patched(patch_id: str) -> bool:
        consulted.append(patch_id)
        return False

    monkeypatch.setattr(workflow, "in_workflow", lambda: True)
    monkeypatch.setattr(workflow, "patched", _patched)

    ctx = _StoreCtx()
    await _store(ctx, marker_taken=None, **case)

    assert ctx.calls == []
    assert consulted == [], "the marker was asked for although a condition failed"


@pytest.mark.asyncio
async def test_every_condition_holding_stores_one_item_per_answered_question():
    """Control: the truth table above is only meaningful if the enabled path
    stores something. Items are CLARIFICATION kind, in question order."""
    from sdlc.memory.models import MemoryKind

    ctx = _StoreCtx()
    await _store(ctx, marker_taken=True)

    assert [kind for kind, *_ in ctx.stored] == [MemoryKind.CLARIFICATION] * 2
    assert "Anonymous access ok?" in ctx.stored[0][2]
    assert "Which region?" in ctx.stored[1][2]


# --- A2. a history without the marker stores nothing ----------------------------


@pytest.mark.asyncio
async def test_outside_a_workflow_an_unset_marker_stores_nothing():
    from temporalio import workflow

    assert not workflow.in_workflow()  # the precondition this test relies on
    ctx = _StoreCtx()
    await _store(ctx, marker_taken=None)
    assert ctx.calls == []


@pytest.mark.asyncio
async def test_an_explicitly_untaken_marker_stores_nothing():
    ctx = _StoreCtx()
    await _store(ctx, marker_taken=False)
    assert ctx.calls == []


# --- A3. resilience: one failing or slow item stops neither the others nor the run


@pytest.mark.asyncio
async def test_a_failing_first_item_neither_stops_the_second_nor_raises():
    ctx = _StoreCtx(fail_first=True)
    await _store(ctx, marker_taken=True)  # must not raise

    assert len(ctx.stored) == 1
    assert "Which region?" in ctx.stored[0][2]


@pytest.mark.asyncio
async def test_a_slow_first_item_still_lets_both_items_complete():
    ctx = _StoreCtx(sleep_first=0.05)
    await _store(ctx, marker_taken=True)

    assert len(ctx.stored) == 2


# --- A4. ORDER: the store comes after ctx.record, inside step() -----------------


def test_the_store_runs_after_the_record_and_before_the_return():
    """Source inspection, like test_clarify_slice_contract: the answers are
    stored only once the stage has recorded itself, and before it returns."""
    import importlib
    import pathlib

    # `from sdlc.stages.clarify import step` gives the FUNCTION (the package
    # re-exports it), so the module is named explicitly.
    step_module = importlib.import_module("sdlc.stages.clarify.step")

    src = pathlib.Path(step_module.__file__).read_text(encoding="utf-8")
    assert "await store_answers(" in src
    record_at = src.index("await ctx.record(")
    store_at = src.index("await store_answers(")
    return_at = src.rindex("return reqs")
    assert record_at < store_at < return_at


# --- A5. the wire name: pinned, because histories record it ---------------------


def test_the_marker_wire_name_is_pinned():
    # A wire name recorded in a history is never renamed: a different string
    # would make every run recorded under this marker replay differently.
    from sdlc.stages.clarify.step import CLARIFY_ANSWERS_PATCH

    assert CLARIFY_ANSWERS_PATCH == "030-clarify-answers"


# --- A6. the step signature carries the run id ----------------------------------


def test_step_takes_the_run_id_as_a_keyword_only_parameter():
    import inspect

    from sdlc.stages import clarify

    params = inspect.signature(clarify.step).parameters
    assert "run_id" in params
    assert params["run_id"].kind is inspect.Parameter.KEYWORD_ONLY


# ============================================================================
# E. 030 T010 reviewer fixes: the OFF-gate must never store (G1), the
# production marker path must actually consult workflow.patched with the
# pinned id, and the items must be proven concurrent in question order.
# ============================================================================


class _RecordingCtx(_Ctx):
    """_Ctx plus retain tracking and an open question with a suggestion."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.retained: list[tuple[Any, ...]] = []
        question = OpenQuestion(
            id="q1",
            question="Anonymous access ok?",
            why_it_matters="auth",
            suggested_answer="yes, assume so",
        )
        self._output = ClarifiedRequirements(
            summary="s",
            functional_requirements=[],
            non_functional_requirements=[],
            out_of_scope=[],
            open_questions=[question],
        )

    async def retain(
        self, cfg: Any, kind: Any, bank: str, text: str, metadata: dict[str, str]
    ) -> None:
        self.retained.append((kind, bank, text, metadata))


@pytest.mark.asyncio
async def test_an_off_gate_stores_nothing_not_even_the_suggestion(monkeypatch):
    """G1: with the gate off, the clarifier's own guess filled q.answer -
    storing it would put the model's words where a person's decision
    belongs. Nothing is retained and the marker is never consulted."""
    from temporalio import workflow

    from sdlc.stages import clarify

    consulted: list[str] = []

    def _patched(patch_id: str) -> bool:
        consulted.append(patch_id)
        return True

    monkeypatch.setattr(workflow, "in_workflow", lambda: True)
    monkeypatch.setattr(workflow, "patched", _patched)

    ctx = _RecordingCtx(memory_items=[])
    cfg = PipelineConfig(
        memory=MemoryConfig(enabled=True),
        gates={"clarify": GateConfig(policy=GatePolicy.OFF)},
    )
    idea = _store_idea(repo=True)
    await clarify.step(
        ctx, cfg=cfg, idea=idea, clarify_agent=None, route_agent=None, probe_agent=None
    )

    assert ctx.retained == []
    assert consulted == [], "the marker was asked for although the gate was off"


@pytest.mark.asyncio
@pytest.mark.parametrize("patched_result", [True, False], ids=["patch-taken", "patch-untaken"])
async def test_the_production_marker_path_consults_patched_with_the_pinned_id(
    monkeypatch, patched_result
):
    """marker_taken=None inside a workflow is the production path: it must
    call workflow.patched with the pinned wire id and honour the answer."""
    from temporalio import workflow

    asked: list[str] = []

    def _patched(patch_id: str) -> bool:
        asked.append(patch_id)
        return patched_result

    monkeypatch.setattr(workflow, "in_workflow", lambda: True)
    monkeypatch.setattr(workflow, "patched", _patched)

    ctx = _StoreCtx()
    await _store(ctx, marker_taken=None)

    assert asked == ["030-clarify-answers"]
    if patched_result:
        assert len(ctx.stored) == 2
    else:
        assert ctx.calls == []


@pytest.mark.asyncio
async def test_items_are_sent_together_and_in_question_order():
    """The slow first item must not delay the fast second one: a sequential
    for-loop finishes item 0 before starting item 1 and cannot pass this.
    The CALL order is still question order."""
    import asyncio

    release = asyncio.Event()

    class _GatedCtx:
        def __init__(self) -> None:
            self.calls: list[str] = []
            self.finished: list[str] = []

        async def retain(
            self, cfg: Any, kind: Any, bank: str, text: str, metadata: dict[str, str]
        ) -> None:
            qid = metadata["question_id"]
            self.calls.append(qid)
            if qid == "q1":
                await release.wait()  # held until q2 has finished
            self.finished.append(qid)

    ctx = _GatedCtx()
    from sdlc.stages.clarify.answers import store_answers

    async def _run() -> None:
        await store_answers(
            ctx,
            cfg=PipelineConfig(memory=MemoryConfig(enabled=True)),
            idea=_store_idea(repo=True),
            questions=_questions(),
            answers={"q1": "A", "q2": "B"},
            run_id="run-1",
            when=_WHEN,
            marker_taken=True,  # the marker path is A2's subject, not this test
        )

    # Run the store with q1's retain held on the event; q2 must finish
    # while q1 is still waiting, which only concurrency achieves.
    task = asyncio.create_task(_run())

    async def _wait_until_q2_done() -> None:
        while "q2" not in ctx.finished:
            await asyncio.sleep(0)
        release.set()

    await asyncio.wait_for(asyncio.gather(task, _wait_until_q2_done()), timeout=5)

    assert ctx.calls == ["q1", "q2"]  # question order
    assert ctx.finished == ["q2", "q1"]  # q2 completed while q1 was held
