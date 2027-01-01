"""027 CR-P3-15, serving half: the board renders the three keys the gateway now serves.

A published codebase map, research brief or run report is listed and served as Markdown, and the
Markdown is sdlc.board.render's output. RENDERERS registers only requirements, architecture and
plan today, so every row here fails with UnknownArtifactKey until the three renderers exist.

RENDER_VERSION is part of the ETag (render.py). A new renderer changes the output for its keys,
so the version must move off 1; the row that pins it asks for anything above 1.

Field coverage follows test_board_render.py: every field of the three new models, and of the
models they reach, is either rendered (a probe in _EXPECTED_PUBLISHED appears in the output) or
listed in render._OMITTED. Probes are sentinels for free text and labelled anchors for closed
vocabularies and non-text values; a probe tuple accepts any of its forms.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import get_args

from pydantic import BaseModel

from sdlc.assessment.scan.models import Confidence, MemberKind
from sdlc.board.models import ArtifactVersion
from sdlc.board.render import RENDER_VERSION, render_version_markdown
from sdlc.context.models import CodebaseMap, HotSpot, MapContract, MapModule
from sdlc.core.models import (
    ArtifactRef,
    ClarificationDimension,
    ClarificationOutcome,
    GateOutcome,
    GateOutcomeSummary,
    RoleUsage,
    RunSummary,
    StageOutcome,
)
from sdlc.measurement import CollectionState, Measurement
from sdlc.stages.research.models import (
    ConsultedSource,
    Contradiction,
    Gap,
    GroundedFinding,
    InferredFinding,
    ResearchBrief,
    SubQuestion,
)


def version(key: str, n: int = 3, vid: int = 41) -> ArtifactVersion:
    return ArtifactVersion(
        id=vid,
        project="acme",
        key=key,
        n=n,
        run_id="run-xyz",
        sha256="9f2c" + "0" * 60,
        uri="file:///tmp/x.json",
        created_at=datetime(2026, 9, 9, 8, 14, 2, tzinfo=UTC),
    )


def _render(key: str, model: BaseModel) -> str:
    return render_version_markdown(
        key, model.model_dump_json().encode("utf-8"), project="acme", version=version(key)
    )


def _banner_rows(key: str) -> list[str]:
    return [f"| artifact | {key} |", "| version | 3 (id 41) |", "| run | run-xyz |"]


# --- fixtures: every field populated, every free-text value a sentinel -------------------------


def codebase_map() -> CodebaseMap:
    return CodebaseMap(
        tree_hash="SENTINEL_TREE_HASH",
        commit_sha="SENTINEL_COMMIT_SHA",
        modules=(
            MapModule(
                name="SENTINEL_MODULE_NAME",
                member_paths=("SENTINEL_MEMBER_PATH",),
                confidence=Confidence.LOW,
            ),
        ),
        contracts=(
            MapContract(
                kind=MemberKind.HTTP_ROUTE,
                value="SENTINEL_CONTRACT_VALUE",
                path="SENTINEL_CONTRACT_PATH",
                line=417,
            ),
        ),
        hot_spots=(
            HotSpot(
                path="SENTINEL_HOT_PATH",
                source="coverage",
                reason="SENTINEL_HOT_REASON",
                metric=Measurement(state=CollectionState.MEASURED, value=0.3719),
            ),
        ),
        modules_collected=Measurement(
            state=CollectionState.MEASURED, value=1.0, reason="SENTINEL_MODULES_REASON"
        ),
        contracts_collected=Measurement(
            state=CollectionState.NOT_COLLECTED, reason="SENTINEL_CONTRACTS_REASON"
        ),
        hot_spots_collected=Measurement(
            state=CollectionState.NOT_COLLECTED, reason="SENTINEL_HOTSPOTS_REASON"
        ),
        collected=Measurement(
            state=CollectionState.MEASURED, value=0.5, reason="SENTINEL_COLLECTED_REASON"
        ),
    )


def research_brief() -> ResearchBrief:
    return ResearchBrief(
        sub_questions=[SubQuestion(id="SENTINEL_SQ_ID", question="SENTINEL_SQ_QUESTION")],
        sources_consulted=[
            ConsultedSource(
                url="SENTINEL_SOURCE_URL",
                title="SENTINEL_SOURCE_TITLE",
                assessment="SENTINEL_SOURCE_ASSESSMENT",
                relevance="SENTINEL_SOURCE_RELEVANCE",
            )
        ],
        grounded_findings=[
            GroundedFinding(
                source_url="SENTINEL_GROUNDED_URL",
                quote="SENTINEL_GROUNDED_QUOTE",
                claim="SENTINEL_GROUNDED_CLAIM",
                sub_question_ids=["SENTINEL_GROUNDED_SQ"],
            )
        ],
        inferred_findings=[
            InferredFinding(
                reasoning="SENTINEL_INFERRED_REASONING",
                claim="SENTINEL_INFERRED_CLAIM",
                based_on=["SENTINEL_INFERRED_BASED"],
                fetched_at="SENTINEL_INFERRED_FETCHED",
            )
        ],
        contradictions=[
            Contradiction(
                topic="SENTINEL_CONTRA_TOPIC",
                positions=["SENTINEL_CONTRA_POSITION"],
                assessment="SENTINEL_CONTRA_ASSESSMENT",
                unresolved=True,
            )
        ],
        gaps=[
            Gap(
                sub_question_id="SENTINEL_GAP_SQ",
                what_is_missing="SENTINEL_GAP_WHAT",
                why_it_matters="SENTINEL_GAP_WHY",
            )
        ],
        summary="SENTINEL_BRIEF_SUMMARY",
        brief_ref=ArtifactRef(
            kind="SENTINEL_REF_KIND", uri="SENTINEL_REF_URI", sha256="SENTINEL_REF_SHA"
        ),
        confidence=0.82,
    )


def run_summary() -> RunSummary:
    return RunSummary(
        run_id="SENTINEL_RUN_ID",
        mode="SENTINEL_MODE",
        title="SENTINEL_TITLE",
        repo_url="SENTINEL_REPO_URL",
        outcome="SENTINEL_OUTCOME",
        terminal_stage="SENTINEL_TERMINAL_STAGE",
        started_at=datetime(2026, 12, 30, 7, 11, tzinfo=UTC),
        ended_at=datetime(2026, 12, 30, 8, 22, tzinfo=UTC),
        duration_s=4321.5,
        stages=[
            StageOutcome(
                stage="SENTINEL_STAGE_NAME",
                role="SENTINEL_STAGE_ROLE",
                outcome="SENTINEL_STAGE_OUTCOME",
                duration_s=123.25,
                cost_usd=0.4217,
                fix_attempts=3,
                plan_drift=0.1357,
                quality_score=0.8123,
                quality_judge="SENTINEL_JUDGE",
            )
        ],
        clarifications=[
            ClarificationOutcome(
                question_id="SENTINEL_CLARIFY_QID",
                question="SENTINEL_CLARIFY_Q",
                answered_by="suggested",
                dimension=ClarificationDimension.INTERFACE_SPEC,
                raised_at=datetime(2026, 12, 30, 7, 20, tzinfo=UTC),
                answered_at=datetime(2026, 12, 30, 7, 25, tzinfo=UTC),
            )
        ],
        gates=[
            GateOutcomeSummary(
                gate="SENTINEL_GATE_NAME",
                round=2,
                policy="SENTINEL_POLICY",
                decided_by="policy",
                approved=True,
                outcome=GateOutcome.REVISE,
                comments="SENTINEL_GATE_COMMENT",
                reviewer="SENTINEL_REVIEWER",
                decided_at=datetime(2026, 12, 30, 7, 40, tzinfo=UTC),
                confidence=0.91,
                author_model="SENTINEL_AUTHOR_MODEL",
                overrides=["SENTINEL_OVERRIDE"],
                raised_at=datetime(2026, 12, 30, 7, 30, tzinfo=UTC),
            )
        ],
        roles=[
            RoleUsage(
                role="SENTINEL_ROLE",
                model="SENTINEL_ROLE_MODEL",
                calls=1729,
                input_tokens=123456,
                output_tokens=7654321,
                cache_read_tokens=1111111,
                cache_write_tokens=2222222,
                cost_usd=1.2345,
            )
        ],
        cost_usd_total=2.3456,
        budget_usd=6.5,
        budget_crossings=3,
        budget_counted_usd=3.75,
        memory_enabled=True,
        memory_watermark="SENTINEL_WATERMARK",
        memory_retains=4,
        graph_sha="SENTINEL_GRAPH_SHA",
        project_key="SENTINEL_PROJECT_KEY",
        operator_instrumented=True,
    )


# --- probes: one per (model, field) that the output must carry ---------------------------------

# A string must appear verbatim. A tuple is satisfied by any one of its forms: numbers may be
# rendered raw or as a percentage or with separators, and booleans as true or yes.
_EXPECTED_PUBLISHED: dict[tuple[str, str], str | tuple[str, ...]] = {
    # CodebaseMap
    ("CodebaseMap", "tree_hash"): "SENTINEL_TREE_HASH",
    ("CodebaseMap", "commit_sha"): "SENTINEL_COMMIT_SHA",
    ("CodebaseMap", "modules"): "SENTINEL_MODULE_NAME",
    ("CodebaseMap", "contracts"): "SENTINEL_CONTRACT_VALUE",
    ("CodebaseMap", "hot_spots"): "SENTINEL_HOT_REASON",
    ("CodebaseMap", "modules_collected"): "SENTINEL_MODULES_REASON",
    ("CodebaseMap", "contracts_collected"): "SENTINEL_CONTRACTS_REASON",
    ("CodebaseMap", "hot_spots_collected"): "SENTINEL_HOTSPOTS_REASON",
    ("CodebaseMap", "collected"): "SENTINEL_COLLECTED_REASON",
    ("MapModule", "name"): "SENTINEL_MODULE_NAME",
    ("MapModule", "member_paths"): "SENTINEL_MEMBER_PATH",
    ("MapModule", "confidence"): "confidence: low",
    ("MapContract", "kind"): "kind: http_route",
    ("MapContract", "value"): "SENTINEL_CONTRACT_VALUE",
    ("MapContract", "path"): "SENTINEL_CONTRACT_PATH",
    ("MapContract", "line"): "line: 417",
    ("HotSpot", "path"): "SENTINEL_HOT_PATH",
    ("HotSpot", "source"): "source: coverage",
    ("HotSpot", "reason"): "SENTINEL_HOT_REASON",
    ("HotSpot", "metric"): ("0.3719", "37%"),
    ("Measurement", "state"): "state: not_collected",
    ("Measurement", "value"): ("0.3719", "37%"),
    ("Measurement", "reason"): "SENTINEL_COLLECTED_REASON",
    # ResearchBrief
    ("ResearchBrief", "sub_questions"): "SENTINEL_SQ_QUESTION",
    ("ResearchBrief", "sources_consulted"): "SENTINEL_SOURCE_URL",
    ("ResearchBrief", "grounded_findings"): "SENTINEL_GROUNDED_CLAIM",
    ("ResearchBrief", "inferred_findings"): "SENTINEL_INFERRED_CLAIM",
    ("ResearchBrief", "contradictions"): "SENTINEL_CONTRA_TOPIC",
    ("ResearchBrief", "gaps"): "SENTINEL_GAP_WHAT",
    ("ResearchBrief", "summary"): "SENTINEL_BRIEF_SUMMARY",
    ("ResearchBrief", "brief_ref"): "SENTINEL_REF_URI",
    ("ResearchBrief", "confidence"): ("82%", "0.82"),
    ("SubQuestion", "id"): "SENTINEL_SQ_ID",
    ("SubQuestion", "question"): "SENTINEL_SQ_QUESTION",
    ("ConsultedSource", "url"): "SENTINEL_SOURCE_URL",
    ("ConsultedSource", "title"): "SENTINEL_SOURCE_TITLE",
    ("ConsultedSource", "assessment"): "SENTINEL_SOURCE_ASSESSMENT",
    ("ConsultedSource", "relevance"): "SENTINEL_SOURCE_RELEVANCE",
    ("GroundedFinding", "source_url"): "SENTINEL_GROUNDED_URL",
    ("GroundedFinding", "quote"): "SENTINEL_GROUNDED_QUOTE",
    ("GroundedFinding", "claim"): "SENTINEL_GROUNDED_CLAIM",
    ("GroundedFinding", "sub_question_ids"): "SENTINEL_GROUNDED_SQ",
    ("InferredFinding", "reasoning"): "SENTINEL_INFERRED_REASONING",
    ("InferredFinding", "claim"): "SENTINEL_INFERRED_CLAIM",
    ("InferredFinding", "based_on"): "SENTINEL_INFERRED_BASED",
    ("InferredFinding", "fetched_at"): "SENTINEL_INFERRED_FETCHED",
    ("Contradiction", "topic"): "SENTINEL_CONTRA_TOPIC",
    ("Contradiction", "positions"): "SENTINEL_CONTRA_POSITION",
    ("Contradiction", "assessment"): "SENTINEL_CONTRA_ASSESSMENT",
    ("Contradiction", "unresolved"): ("unresolved: true", "unresolved: yes"),
    ("Gap", "sub_question_id"): "SENTINEL_GAP_SQ",
    ("Gap", "what_is_missing"): "SENTINEL_GAP_WHAT",
    ("Gap", "why_it_matters"): "SENTINEL_GAP_WHY",
    ("ArtifactRef", "kind"): "SENTINEL_REF_KIND",
    ("ArtifactRef", "uri"): "SENTINEL_REF_URI",
    ("ArtifactRef", "sha256"): "SENTINEL_REF_SHA",
    # RunSummary
    ("RunSummary", "run_id"): "SENTINEL_RUN_ID",
    ("RunSummary", "mode"): "SENTINEL_MODE",
    ("RunSummary", "title"): "SENTINEL_TITLE",
    ("RunSummary", "repo_url"): "SENTINEL_REPO_URL",
    ("RunSummary", "outcome"): "SENTINEL_OUTCOME",
    ("RunSummary", "terminal_stage"): "SENTINEL_TERMINAL_STAGE",
    ("RunSummary", "started_at"): "2026-12-30T07:11",
    ("RunSummary", "ended_at"): "2026-12-30T08:22",
    ("RunSummary", "duration_s"): "4321.5",
    ("RunSummary", "stages"): "SENTINEL_STAGE_NAME",
    ("RunSummary", "clarifications"): "SENTINEL_CLARIFY_Q",
    ("RunSummary", "gates"): "SENTINEL_GATE_NAME",
    ("RunSummary", "roles"): "SENTINEL_ROLE_MODEL",
    ("RunSummary", "cost_usd_total"): ("2.3456", "2.35"),
    ("RunSummary", "budget_usd"): ("6.50", "6.5"),
    ("RunSummary", "budget_crossings"): "budget crossings: 3",
    ("RunSummary", "budget_counted_usd"): ("3.75",),
    ("RunSummary", "memory_enabled"): ("memory: enabled", "memory: on"),
    ("RunSummary", "memory_watermark"): "SENTINEL_WATERMARK",
    ("RunSummary", "memory_retains"): "memory retains: 4",
    ("RunSummary", "graph_sha"): "SENTINEL_GRAPH_SHA",
    ("RunSummary", "project_key"): "SENTINEL_PROJECT_KEY",
    ("RunSummary", "operator_instrumented"): (
        "operator instrumented: yes",
        "operator instrumented: true",
    ),
    ("StageOutcome", "stage"): "SENTINEL_STAGE_NAME",
    ("StageOutcome", "role"): "SENTINEL_STAGE_ROLE",
    ("StageOutcome", "outcome"): "SENTINEL_STAGE_OUTCOME",
    ("StageOutcome", "duration_s"): "123.25",
    ("StageOutcome", "cost_usd"): ("0.4217", "0.42"),
    ("StageOutcome", "fix_attempts"): "fix attempts: 3",
    ("StageOutcome", "plan_drift"): ("0.1357", "14%"),
    ("StageOutcome", "quality_score"): ("0.8123", "81%", "0.81"),
    ("StageOutcome", "quality_judge"): "SENTINEL_JUDGE",
    ("ClarificationOutcome", "question_id"): "SENTINEL_CLARIFY_QID",
    ("ClarificationOutcome", "question"): "SENTINEL_CLARIFY_Q",
    ("ClarificationOutcome", "answered_by"): "answered by: suggested",
    ("ClarificationOutcome", "dimension"): "dimension: C4",
    ("ClarificationOutcome", "raised_at"): "2026-12-30T07:20",
    ("ClarificationOutcome", "answered_at"): "2026-12-30T07:25",
    ("GateOutcomeSummary", "gate"): "SENTINEL_GATE_NAME",
    ("GateOutcomeSummary", "round"): "round: 2",
    ("GateOutcomeSummary", "policy"): "SENTINEL_POLICY",
    ("GateOutcomeSummary", "decided_by"): "decided by: policy",
    ("GateOutcomeSummary", "approved"): ("approved: true", "approved: yes"),
    ("GateOutcomeSummary", "outcome"): "outcome: revise",
    ("GateOutcomeSummary", "comments"): "SENTINEL_GATE_COMMENT",
    ("GateOutcomeSummary", "reviewer"): "SENTINEL_REVIEWER",
    ("GateOutcomeSummary", "decided_at"): "2026-12-30T07:40",
    ("GateOutcomeSummary", "confidence"): ("0.91", "91%"),
    ("GateOutcomeSummary", "author_model"): "SENTINEL_AUTHOR_MODEL",
    ("GateOutcomeSummary", "overrides"): "SENTINEL_OVERRIDE",
    ("GateOutcomeSummary", "raised_at"): "2026-12-30T07:30",
    ("RoleUsage", "role"): "SENTINEL_ROLE",
    ("RoleUsage", "model"): "SENTINEL_ROLE_MODEL",
    ("RoleUsage", "calls"): ("1729", "1,729"),
    ("RoleUsage", "input_tokens"): ("123456", "123,456"),
    ("RoleUsage", "output_tokens"): ("7654321", "7,654,321"),
    ("RoleUsage", "cache_read_tokens"): ("1111111", "1,111,111"),
    ("RoleUsage", "cache_write_tokens"): ("2222222", "2,222,222"),
    ("RoleUsage", "cost_usd"): ("1.2345", "1.23"),
}


def _reachable(roots: tuple[type[BaseModel], ...]) -> set[type[BaseModel]]:
    """The roots and every model reached through a field the renderer is meant to show.

    An _OMITTED field's subtree is not walked: the whole field is dropped on purpose, and that
    decision is recorded in _OMITTED, so its own fields are not owed a probe.
    """
    from sdlc.board.render import _OMITTED

    def types(anno) -> set[type[BaseModel]]:
        found: set[type[BaseModel]] = set()
        if isinstance(anno, type) and issubclass(anno, BaseModel):
            found.add(anno)
        for arg in get_args(anno):
            found |= types(arg)
        return found

    seen: set[type[BaseModel]] = set()
    pending = list(roots)
    while pending:
        cls = pending.pop()
        if cls in seen:
            continue
        seen.add(cls)
        omitted = _OMITTED.get(cls.__name__, set())
        for name, field in cls.model_fields.items():
            if name not in omitted:
                pending.extend(types(field.annotation))
    return seen


def _present(probe: str | tuple[str, ...], rendered: str) -> bool:
    forms = (probe,) if isinstance(probe, str) else probe
    return any(form in rendered for form in forms)


# --- rows --------------------------------------------------------------------------------------


def test_pub01_a_codebase_map_renders_with_the_banner_and_its_modules_contracts_and_hot_spots():
    out = _render("codebase_map", codebase_map())
    assert out.startswith("# Codebase map -- acme\n"), out[:120]
    for row in _banner_rows("codebase_map"):
        assert row in out, row
    assert "SENTINEL_MODULE_NAME" in out
    assert "SENTINEL_CONTRACT_VALUE" in out
    assert "SENTINEL_HOT_REASON" in out
    # a measurement that was never collected must say so, never read as a value
    assert "SENTINEL_CONTRACTS_REASON" in out


def test_pub02_a_research_brief_renders_with_the_banner_and_its_findings_and_gaps():
    out = _render("research_brief", research_brief())
    assert out.startswith("# Research brief -- acme\n"), out[:120]
    for row in _banner_rows("research_brief"):
        assert row in out, row
    assert "SENTINEL_BRIEF_SUMMARY" in out
    assert "SENTINEL_GROUNDED_QUOTE" in out
    assert "SENTINEL_INFERRED_REASONING" in out
    assert "SENTINEL_CONTRA_TOPIC" in out
    assert "SENTINEL_GAP_WHAT" in out


def test_pub03_a_run_report_renders_with_the_banner_and_its_stages_gates_and_spend():
    out = _render("report", run_summary())
    assert out.startswith("# Report -- acme\n"), out[:120]
    for row in _banner_rows("report"):
        assert row in out, row
    assert "SENTINEL_OUTCOME" in out
    assert "SENTINEL_STAGE_NAME" in out
    assert "SENTINEL_GATE_NAME" in out
    assert "SENTINEL_ROLE_MODEL" in out
    assert "budget crossings: 3" in out


def test_pub04_every_reachable_field_of_the_three_models_is_rendered_or_omitted():
    from sdlc.board.render import _OMITTED

    roots = (CodebaseMap, ResearchBrief, RunSummary)
    undeclared = []
    for model in sorted(_reachable(roots), key=lambda m: m.__name__):
        omitted = _OMITTED.get(model.__name__, set())
        for field in model.model_fields:
            if field in omitted:
                continue
            if (model.__name__, field) not in _EXPECTED_PUBLISHED:
                undeclared.append(f"{model.__name__}.{field}")
    assert not undeclared, (
        "these fields are neither rendered nor in _OMITTED: "
        + ", ".join(sorted(undeclared))
        + " -- render them in board/render.py or record the omission"
    )

    rendered = "\n".join(
        [
            _render("codebase_map", codebase_map()),
            _render("research_brief", research_brief()),
            _render("report", run_summary()),
        ]
    )
    missing = [
        f"{m}.{f}" for (m, f), probe in _EXPECTED_PUBLISHED.items() if not _present(probe, rendered)
    ]
    assert not missing, f"declared as rendered but absent from the output: {missing}"


def test_pub05_the_render_version_moves_off_one_for_the_new_output():
    assert isinstance(RENDER_VERSION, int)
    assert RENDER_VERSION > 1, (
        f"RENDER_VERSION is {RENDER_VERSION}: the new renderers change output, and the ETag "
        "must change with it"
    )
