# src/sdlc/board/render.py
"""Typed board artifacts -> Markdown, for a human standing at a gate (F4).

A read-path projection, exactly as benchmarks/report.py is. Imported by
board/api.py and by nothing under workflows/: putting it in a workflow or
activity would drag three stage model modules through the Temporal sandbox
passthrough list for no benefit (spec section 6.1).

ARTIFACT BOUNDARY. The renderers below are a projection OF the six stage
artifact models. Whoever adds a field to ClarifiedRequirements,
ArchitectureSpec, ImplementationPlan, CodebaseMap, ResearchBrief, RunSummary,
or any model nested inside them must render it here or add it to _OMITTED in
the same diff --
tests/test_board_render.py::test_no_field_is_silently_dropped fails until
one or the other happens. The codebase map, the research brief and the run
report were added by CR-P3-15 (027 T426): the gateway serves them as
Markdown, so a human standing anywhere can read them, not only at a gate.

ASCII only in the strings THIS module emits (benchmarks/report.py:80-82,
channels/transport.py:12): a Windows console's cp1252 codepage mangles
non-ASCII when the text is printed. Artifact content passes through
verbatim and is never transliterated -- corrupting an author's text would
be worse than an unprintable character.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from pydantic import BaseModel, ValidationError

from ..context.models import CodebaseMap, HotSpot, MapContract, MapModule
from ..core.models import (
    ArtifactRef,
    ClarificationOutcome,
    GateOutcomeSummary,
    RoleUsage,
    RunSummary,
    StageOutcome,
)
from ..measurement import Measurement
from ..stages.architecture.models import (
    ArchitectureDecision,
    ArchitectureSpec,
    ValidationContract,
)
from ..stages.clarify.models import ClarifiedRequirements, OpenQuestion
from ..stages.context.models import BrownfieldDelta
from ..stages.plan.models import DevTask, ImplementationPlan
from ..stages.research.models import (
    ConsultedSource,
    Contradiction,
    Gap,
    GroundedFinding,
    InferredFinding,
    ResearchBrief,
    SubQuestion,
)
from .models import ArtifactVersion

# Bumped when a renderer changes its output. Part of the ETag: neither
# sha256 nor version_id moves when this module is edited, so without it a
# cache would keep serving the previous render. CR-P3-15 moved it to 2:
# the module's rendered surface grew by the codebase map, the research
# brief and the run report.
RENDER_VERSION = 2

# Deliberately equal to board/api.py's MAX_CONTENT_BYTES. It is duplicated
# rather than imported because api.py imports this module, and
# test_board_render.py pins the two together.
MAX_RENDER_BYTES = 512 * 1024

_TITLES = {
    "requirements": "Requirements",
    "architecture": "Architecture",
    "plan": "Implementation plan",
    "codebase_map": "Codebase map",
    "research_brief": "Research brief",
    "report": "Report",
}

# The complete set of fields deliberately not rendered, keyed by model name.
# See spec section 4.3. Growing this set is a decision, not a convenience.
_OMITTED: dict[str, set[str]] = {
    "ClarifiedRequirements": {"spec_ref"},
    "ArchitectureSpec": {"spec_ref"},
    "ImplementationPlan": {"plan_ref"},
    "ValidationContract": {"task_id", "frozen"},
    # FR-205: planner->validator metadata (covers_all reads it right after
    # the plan gate); the gate-facing signal is the validator's breach list,
    # not the per-task claim list. Rendering it is a later product decision.
    "DevTask": {"covers"},
}


class RenderError(Exception):
    """Base for every reason an artifact cannot be rendered."""


class UnknownArtifactKey(RenderError):
    """No renderer is registered for this artifact key."""


class ArtifactTooLarge(RenderError):
    """The stored blob exceeds MAX_RENDER_BYTES."""


class ArtifactUnreadable(RenderError):
    """The stored bytes do not yield a valid model."""


def _pct(v: float | None) -> str:
    return "not recorded" if v is None else f"{v * 100:.0f}%"


def _none_if_none(v: float | int | None) -> str:
    """A number or the honest '(none)': a price or score we do not have must
    not read as zero (RoleUsage.cost_usd's rule, at render time)."""
    return "(none)" if v is None else str(v)


def _bullets(items: Sequence[str]) -> list[str]:
    return [f"- {i}" for i in items] if items else ["- (none)"]


def _inline(items: Sequence[str]) -> str:
    return ", ".join(items) if items else "(none)"


def _section(title: str, lines: Iterable[str]) -> list[str]:
    return [f"## {title}", "", *lines, ""]


def _banner(project: str, key: str, v: ArtifactVersion) -> list[str]:
    return [
        f"# {_TITLES[key]} -- {project}",
        "",
        "| | |",
        "|---|---|",
        f"| artifact | {key} |",
        f"| version | {v.n} (id {v.id}) |",
        f"| run | {v.run_id} |",
        f"| published | {v.created_at.isoformat()} |",
        f"| sha256 | {v.sha256} |",
        "",
    ]


def _question_block(q: OpenQuestion) -> list[str]:
    state = "ANSWERED" if q.answer else "UNANSWERED"
    materiality = "n/a" if q.materiality is None else f"{q.materiality:.2f}"
    return [
        f"### {q.id} -- {state}",
        "",
        q.question,
        "",
        f"- why it matters: {q.why_it_matters}",
        f"- suggested answer: {q.suggested_answer or '(none)'}",
        f"- answer: {q.answer or '(none yet)'}",
        f"- dimension: {q.dimension.value if q.dimension else 'n/a'}"
        f"; asked by: {q.asked_by or 'n/a'}"
        f"; materiality: {materiality}"
        f"; evidence: {q.evidence or 'n/a'}",
        "",
    ]


def _questions(items: Sequence[OpenQuestion]) -> list[str]:
    out: list[str] = []
    for q in items:
        out += _question_block(q)
    return out or ["- (none)"]


def _requirements_body(r: ClarifiedRequirements) -> list[str]:
    probed = _inline([d.value for d in r.dimensions_probed])
    return [
        *_section("Summary", [r.summary]),
        *_section("Functional requirements", _bullets(r.functional_requirements)),
        *_section("Non-functional requirements", _bullets(r.non_functional_requirements)),
        *_section("Out of scope", _bullets(r.out_of_scope)),
        *_section("Clarification coverage", [f"- dimensions probed: {probed}"]),
        *_section("Open questions", _questions(r.open_questions)),
        # `dropped` is what makes the cap honest (clarify/models.py:37-39):
        # always rendered, including when empty, so "the cap cut nothing" and
        # "we never looked" stay distinguishable.
        *_section("Dropped -- questions the cap cut", _questions(r.dropped)),
    ]


def _decision_block(d: ArchitectureDecision) -> list[str]:
    return [
        f"### {d.id} -- {d.decision}",
        "",
        f"- rationale: {d.rationale}",
        f"- alternatives considered: {_inline(d.alternatives_considered)}",
        "",
    ]


def _delta_block(delta: BrownfieldDelta | None) -> list[str]:
    if delta is None:
        return ["- (greenfield; no brownfield delta recorded)"]
    # Three lists, not one: added and modified have opposite grounding
    # rules (context/models.py:11-13) and a flat list loses that.
    return [
        "added:",
        *_bullets(delta.added),
        "",
        "modified:",
        *_bullets(delta.modified),
        "",
        "removed:",
        *_bullets(delta.removed),
    ]


def _architecture_body(a: ArchitectureSpec) -> list[str]:
    decisions: list[str] = []
    for d in a.decisions:
        decisions += _decision_block(d)
    return [
        *_section("Overview", [a.overview]),
        *_section("Confidence", [f"- confidence: {_pct(a.confidence)}"]),
        *_section("Decisions", decisions or ["- (none)"]),
        *_section("Risks", _bullets(a.risks)),
        *_section("Affected modules", _bullets(a.affected_modules)),
        *_section("New components", _bullets(a.new_components)),
        *_section("Brownfield delta", _delta_block(a.delta)),
    ]


def _contract_block(c: ValidationContract | None) -> list[str]:
    if c is None:
        return ["- validation contract: (none)"]
    return [
        "- validation contract:",
        f"  - stack: {c.stack or '(unspecified)'}",
        *[f"  - assertion: {a}" for a in c.assertions],
        *[f"  - test command: {t}" for t in c.test_commands],
        *[f"  - lint command: {t}" for t in c.lint_commands],
    ]


def _task_block(t: DevTask) -> list[str]:
    return [
        f"### {t.id} -- {t.title}",
        "",
        # `role` has a closed vocabulary ("dev"/"test"/"devops"), so it is
        # rendered under an explicit label: the coverage test anchors on
        # "role: <value>" because a bare "dev" collides with other output.
        f"- role: {t.role}",
        "",
        t.description,
        "",
        f"- depends on: {_inline(t.depends_on)}",
        f"- files hint: {_inline(t.files_hint)}",
        f"- overlaps: {_inline(t.overlaps)}",
        "- acceptance criteria:",
        *[f"  - {c}" for c in t.acceptance_criteria],
        *_contract_block(t.contract),
        "",
    ]


def _plan_body(p: ImplementationPlan) -> list[str]:
    tasks: list[str] = []
    for t in p.tasks:
        tasks += _task_block(t)
    return [
        *_section("Confidence", [f"- confidence: {_pct(p.confidence)}"]),
        *_section("Overview", [f"- {len(p.tasks)} task(s)"]),
        *_section("Tasks", tasks or ["- (none)"]),
    ]


def _measurement_block(m: Measurement) -> list[str]:
    """One measurement as three honest lines: what was attempted, what it
    yielded, and why. A value reads only when the state says MEASURED."""
    value = "(none)" if m.value is None else str(m.value)
    return [
        f"- state: {m.state.value}",
        f"- value: {value}",
        f"- reason: {m.reason or '(none)'}",
    ]


def _module_block(module: MapModule) -> list[str]:
    return [
        f"### {module.name}",
        "",
        f"- confidence: {module.confidence.value}",
        *_section("Member paths", _bullets(list(module.member_paths))),
    ]


def _map_contract_block(c: MapContract) -> list[str]:
    line = "(none)" if c.line is None else str(c.line)
    return [
        f"- kind: {c.kind.value} -- {c.value}",
        f"  - path: {c.path}",
        f"  - line: {line}",
    ]


def _hot_spot_block(spot: HotSpot) -> list[str]:
    return [
        f"### {spot.path}",
        "",
        f"- source: {spot.source}",
        f"- reason: {spot.reason}",
        *_section("Metric", _measurement_block(spot.metric)),
    ]


def _codebase_map_body(m: CodebaseMap) -> list[str]:
    modules = [line for module in m.modules for line in _module_block(module)] or ["- (none)"]
    contracts = [line for c in m.contracts for line in _map_contract_block(c)] or ["- (none)"]
    spots = [line for spot in m.hot_spots for line in _hot_spot_block(spot)] or ["- (none)"]
    return [
        *_section("Tree", [f"- tree hash: {m.tree_hash}", f"- commit: {m.commit_sha}"]),
        *_section("Modules", modules),
        *_section("Contracts", contracts),
        *_section("Hot spots", spots),
        *_section("Modules collected", _measurement_block(m.modules_collected)),
        *_section("Contracts collected", _measurement_block(m.contracts_collected)),
        *_section("Hot spots collected", _measurement_block(m.hot_spots_collected)),
        *_section("Overall collection", _measurement_block(m.collected)),
    ]


def _ref_line(label: str, ref: ArtifactRef) -> str:
    return f"- {label}: {ref.kind} {ref.uri} (sha256 {ref.sha256})"


def _sub_question_block(q: SubQuestion) -> list[str]:
    return [f"- {q.id}: {q.question}"]


def _source_block(s: ConsultedSource) -> list[str]:
    return [
        f"### {s.url}",
        "",
        f"- title: {s.title or '(none)'}",
        f"- assessment: {s.assessment or '(none)'}",
        f"- relevance: {s.relevance or '(none)'}",
        "",
    ]


def _grounded_block(g: GroundedFinding) -> list[str]:
    return [
        f"### {g.claim}",
        "",
        f"- source: {g.source_url}",
        f"- quote: {g.quote}",
        f"- sub-questions: {_inline(g.sub_question_ids)}",
        "",
    ]


def _inferred_block(f: InferredFinding) -> list[str]:
    return [
        f"### {f.claim}",
        "",
        f"- reasoning: {f.reasoning}",
        f"- based on: {_inline(f.based_on)}",
        f"- fetched at: {f.fetched_at or '(none)'}",
        "",
    ]


def _contradiction_block(c: Contradiction) -> list[str]:
    return [
        f"### {c.topic}",
        "",
        f"- unresolved: {'true' if c.unresolved else 'false'}",
        *_section("Positions", _bullets(c.positions)),
        f"- assessment: {c.assessment or '(none)'}",
        "",
    ]


def _gap_block(g: Gap) -> list[str]:
    return [
        f"### {g.sub_question_id}",
        "",
        f"- what is missing: {g.what_is_missing}",
        f"- why it matters: {g.why_it_matters or '(none)'}",
        "",
    ]


def _research_brief_body(b: ResearchBrief) -> list[str]:
    return [
        *_section(
            "Sub-questions", [line for q in b.sub_questions for line in _sub_question_block(q)]
        ),
        *_section(
            "Sources consulted", [line for s in b.sources_consulted for line in _source_block(s)]
        ),
        *_section(
            "Grounded findings", [line for g in b.grounded_findings for line in _grounded_block(g)]
        ),
        *_section(
            "Inferred findings", [line for f in b.inferred_findings for line in _inferred_block(f)]
        ),
        *_section(
            "Contradictions", [line for c in b.contradictions for line in _contradiction_block(c)]
        ),
        *_section("Gaps", [line for g in b.gaps for line in _gap_block(g)]),
        *_section("Summary", [b.summary or "(none)"]),
        # Where the brief's stored bytes live (FR-107): rendered, not omitted,
        # so a reader can pull the artifact the summary compresses.
        *(
            _section("Brief location", [_ref_line("brief", b.brief_ref)])
            if b.brief_ref is not None
            else _section("Brief location", ["- (none)"])
        ),
        *_section("Confidence", [f"- confidence: {_pct(b.confidence)}"]),
    ]


def _when(value: Any) -> str:
    return value.isoformat() if value is not None else "(none)"


def _stage_block(s: StageOutcome) -> list[str]:
    return [
        f"### {s.stage}",
        "",
        f"- role: {s.role}",
        f"- outcome: {s.outcome}",
        f"- duration: {s.duration_s}",
        f"- cost: {_none_if_none(s.cost_usd)}",
        f"- fix attempts: {s.fix_attempts}",
        f"- plan drift: {_none_if_none(s.plan_drift)}",
        f"- quality score: {_none_if_none(s.quality_score)}",
        f"- quality judge: {s.quality_judge or '(none)'}",
        "",
    ]


def _clarification_block(c: ClarificationOutcome) -> list[str]:
    dimension = "(none)" if c.dimension is None else c.dimension.value
    return [
        f"### {c.question_id}",
        "",
        c.question,
        "",
        f"- answered by: {c.answered_by}",
        f"- dimension: {dimension}",
        f"- raised at: {_when(c.raised_at)}",
        f"- answered at: {_when(c.answered_at)}",
        "",
    ]


def _gate_block(g: GateOutcomeSummary) -> list[str]:
    outcome = "(none)" if g.outcome is None else g.outcome.value
    return [
        f"### {g.gate}",
        "",
        f"- round: {g.round}",
        f"- policy: {g.policy}",
        f"- decided by: {g.decided_by}",
        f"- approved: {'true' if g.approved else 'false'}",
        f"- outcome: {outcome}",
        f"- comments: {g.comments or '(none)'}",
        f"- reviewer: {g.reviewer or '(none)'}",
        f"- decided at: {_when(g.decided_at)}",
        f"- confidence: {_none_if_none(g.confidence)}",
        f"- author model: {g.author_model or '(none)'}",
        *_section("Overrides", _bullets(g.overrides)),
        f"- raised at: {_when(g.raised_at)}",
        "",
    ]


def _role_block(r: RoleUsage) -> list[str]:
    return [
        f"### {r.role}",
        "",
        f"- model: {r.model}",
        f"- calls: {r.calls}",
        f"- input tokens: {r.input_tokens}",
        f"- output tokens: {r.output_tokens}",
        f"- cache read tokens: {r.cache_read_tokens}",
        f"- cache write tokens: {r.cache_write_tokens}",
        f"- cost: {_none_if_none(r.cost_usd)}",
        "",
    ]


def _run_summary_body(s: RunSummary) -> list[str]:
    return [
        *_section(
            "Run",
            [
                f"- run: {s.run_id}",
                f"- mode: {s.mode}",
                f"- title: {s.title or '(none)'}",
                f"- repository: {s.repo_url or '(none)'}",
                f"- outcome: {s.outcome}",
                f"- terminal stage: {s.terminal_stage}",
                f"- started at: {_when(s.started_at)}",
                f"- ended at: {_when(s.ended_at)}",
                f"- duration: {s.duration_s}",
            ],
        ),
        *_section(
            "Stages", [line for stage in s.stages for line in _stage_block(stage)] or ["- (none)"]
        ),
        *_section(
            "Clarifications",
            [line for c in s.clarifications for line in _clarification_block(c)] or ["- (none)"],
        ),
        *_section("Gates", [line for g in s.gates for line in _gate_block(g)] or ["- (none)"]),
        *_section("Role spend", [line for r in s.roles for line in _role_block(r)] or ["- (none)"]),
        *_section(
            "Cost and budget",
            [
                f"- total cost: {_none_if_none(s.cost_usd_total)}",
                f"- budget: {_none_if_none(s.budget_usd)}",
                f"- budget crossings: {s.budget_crossings}",
                f"- counted by the gate: {_none_if_none(s.budget_counted_usd)}",
            ],
        ),
        *_section(
            "Memory",
            [
                f"- memory: {'enabled' if s.memory_enabled else 'disabled'}",
                f"- watermark: {s.memory_watermark or '(none)'}",
                f"- memory retains: {s.memory_retains}",
            ],
        ),
        *_section(
            "Run identity",
            [
                f"- graph sha: {s.graph_sha or '(none)'}",
                f"- project key: {s.project_key or '(none)'}",
                f"- operator instrumented: {'yes' if s.operator_instrumented else 'no'}",
            ],
        ),
    ]


RENDERERS: dict[str, tuple[type[BaseModel], Callable[[Any], list[str]]]] = {
    "requirements": (ClarifiedRequirements, _requirements_body),
    "architecture": (ArchitectureSpec, _architecture_body),
    "plan": (ImplementationPlan, _plan_body),
    "codebase_map": (CodebaseMap, _codebase_map_body),
    "research_brief": (ResearchBrief, _research_brief_body),
    "report": (RunSummary, _run_summary_body),
}


def render_version_markdown(key: str, raw: bytes, *, project: str, version: ArtifactVersion) -> str:
    """One artifact version as a Markdown document.

    Pure: takes bytes and metadata, returns a string. Every failure is a
    RenderError subclass -- board/api.py maps them onto status codes.
    """
    entry = RENDERERS.get(key)
    if entry is None:
        raise UnknownArtifactKey(
            f"no Markdown renderer for artifact key {key!r}; "
            f"renderable keys are {', '.join(sorted(RENDERERS))}"
        )
    # Size before parse (spec section 5): a blob can be both oversize and
    # unparseable, and the renderer must never parse an unbounded blob.
    if len(raw) > MAX_RENDER_BYTES:
        raise ArtifactTooLarge(
            f"artifact {key!r} version {version.id} is {len(raw)} bytes, "
            f"over the {MAX_RENDER_BYTES}-byte render cap"
        )
    model_cls, body = entry
    try:
        # One-step parse: collapses malformed JSON, invalid UTF-8, and schema
        # mismatch into ValidationError. json.loads + model_validate would
        # leak JSONDecodeError/UnicodeDecodeError past this handler.
        obj = model_cls.model_validate_json(raw)
    except ValidationError as e:
        raise ArtifactUnreadable(
            f"artifact {key!r} version {version.id} does not parse as "
            f"{model_cls.__name__}: {e.error_count()} error(s); "
            f"first: {e.errors()[0]['loc']} {e.errors()[0]['msg']}"
        ) from e
    return "\n".join([*_banner(project, key, version), *body(obj)]).rstrip() + "\n"
