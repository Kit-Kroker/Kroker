"""Typed contracts for pipeline-step benchmarking.

One BenchmarkRecord per stage boundary and per code-task attempt. The three
dimensions (quality / cost / speed) are kept RAW — never pre-normalized — so
the reporter can recompute under different weights without re-running.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from ..agents.loader import HARNESS_ROLES, PROPOSER_ROLES
from ..core.models import (
    GatePolicy,
    HarnessKind,
)
from ..harness.models import SessionDigest
from ..pools import validate_harness_queue_name, validate_light_queue_name
from ..stages.plan.models import PlanDrift

# Who scored a stage attempt. The set is pinned by tests/test_judge_literal.py;
# _stage_record threads a plain str and relies on runtime validation, so
# callers that cannot prove the literal use a cast against this alias.
JudgeKind = Literal[
    "contract",
    "llm_judge",
    "human_override",
    "error",
    "oracle",
    "deep_review",
    "adversary",
    "handoff",
    "staged_rubric",
    # 015: the deterministic quality axis. score=None always -- the figures
    # ride the record's AxisBag payload, never QualityScore (FR-011).
    "axis",
]


class Arm(BaseModel):
    """A named role→model mix: one cell of the model×role sweep. `default`
    (optional) sets the model for every overridable role; `role_models`
    overrides specific roles and wins over `default`. Roles left unset (with
    `default=None`) keep the registry default at run time."""

    name: str
    default: str | None = None
    role_models: dict[str, str] = Field(default_factory=dict)

    def resolve(self) -> dict[str, str]:
        if self.default is None:
            return dict(self.role_models)
        base = {r: self.default for r in (HARNESS_ROLES | PROPOSER_ROLES)}
        base.update(self.role_models)
        return base


class BenchmarkScope(StrEnum):
    STAGE = "stage"
    TASK_ATTEMPT = "task_attempt"
    ORACLE = "oracle"
    ORACLE_TASK = "oracle_task"
    # 012: the one cell record per cell (stage "cell", role "cell").
    CELL = "cell"
    # 015: the erosion-verbosity measurement record per started cell
    # (stage "axis", role "axis"); figures ride the AxisBag payload.
    AXIS = "axis"


class BenchmarkOutcome(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    REVISED = "revise"
    ESCALATED = "escalated"
    # 012: a gate not evaluated in benchmark mode, or an oracle grade that
    # could not run. Counted by no aggregate (plan rule 3: no reader guesses).
    NOT_EVALUATED = "not_evaluated"


class QualityScore(BaseModel):
    score: float | None = None  # 0.0..1.0; None when judge errored
    components: dict[str, float] = Field(default_factory=dict)
    # Why the judge did not measure: the reason behind judge="error" (R0
    # attempts 3-4 lost all four rubric calls to 503s and the stage records
    # carried error=null — the stage half of the D-B visibility gap). The
    # stage call sites thread it onto the record's error field; None for a
    # scored judge.
    detail: str | None = None
    # Non-DAG lenses (deep_review/adversary/handoff) are judges too. Omitting
    # one here is not a type error at the call site -- _stage_record passes
    # `judge: str` straight through -- it is a ValidationError swallowed by the
    # caller's `except Exception`. tests/test_judge_literal.py pins the set.
    judge: JudgeKind


class CostBag(BaseModel):
    usd: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


class SpeedBag(BaseModel):
    wall_clock_s: float
    started_at: datetime
    ended_at: datetime


class WasteBag(BaseModel):
    """BENCHMARK.md §4.3 coordination-and-waste aggregates for one coding
    attempt: activity that did not advance the goal. Projected from
    SessionDigest, minus the unbounded decision_skeleton and the token
    fields CostBag already owns.

    A record carries `waste=None` when no harness session was captured --
    proposer stages have no transcript at all. None means NOT MEASURED and
    must render blank; an all-zero bag would be indistinguishable from a
    genuinely clean run.
    """

    tool_calls: int = 0
    file_reads: int = 0
    file_rereads: int = 0  # same path read more than once
    files_written: int = 0  # distinct paths written
    rewrite_churn: int = 0  # paths written more than once
    failed_commands: int = 0  # command events with non-zero exit
    model_turns: int = 0
    denials: int = 0  # E-16: blocked tool calls
    escalations: int = 0  # E-17: tool calls that raised a gate
    compacted: bool = False
    # 013 (R-15, contract §10.3): copied from SessionDigest.capture_rev by
    # from_digest. None = the bag was captured before tool events were
    # parsed; waste_measured reads it (an unmarked zero-tool opencode bag
    # is not measured, a marked one is a measured zero).
    capture_rev: int | None = None

    @classmethod
    def from_digest(cls, d: SessionDigest | None) -> WasteBag | None:
        if d is None:
            return None
        return cls(
            tool_calls=d.tool_calls,
            file_reads=d.file_reads,
            file_rereads=d.file_rereads,
            files_written=d.files_written,
            rewrite_churn=d.rewrite_churn,
            failed_commands=d.failed_commands,
            model_turns=d.model_turns,
            denials=d.denials,
            escalations=d.escalations,
            compacted=d.compacted,
            capture_rev=d.capture_rev,
        )


class GraphAttribution(BaseModel):
    """E-77: which graph a record's run pinned, and where inside it the
    record was emitted. `BenchmarkRecord.graph = None` means pre-E-77 or a
    pre-graph run (FR-024: readers treat absent as not recorded)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    graph_sha: str
    # None outside any activation (preamble, retro, oracle records).
    activation_id: str | None = None
    node_id: str | None = None
    round: int | None = None  # the router round of the activation (FR-014)
    node_stage: str | None = None  # resolve_stage at issue time; "unknown" allowed
    fail_reentry: Literal[0, 1] | None = None  # R-5 indicator; None = axis absent

    @model_validator(mode="after")
    def _activation_fields_need_an_activation(self) -> GraphAttribution:
        if self.activation_id is None and any(
            getattr(self, f) is not None for f in ("node_id", "round", "node_stage", "fail_reentry")
        ):
            raise ValueError("activation fields require an activation_id")
        return self


class CellStatus(BaseModel):
    """012 (data-model §1.2): one cell's outcome status, carried only on the
    cell record (`BenchmarkRecord.cell`, scope `CELL`). `completed` is
    stored, not derived at read: it is `pipeline_finished and code_finished`
    at write time. `last_stage` is the latest stage by `CELL_STAGE_ORDER`
    that wrote a record; None when the cell wrote none."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pipeline_finished: bool
    code_finished: bool
    completed: bool
    last_stage: str | None = None
    grading: Literal["graded", "not_graded", "grading_failed", "no_oracle"]
    # The child's return text or its failure text, truncated to 500 chars.
    child_result: str | None = None


class AxisBag(BaseModel):
    """015 (data-model §1): one run's erosion-verbosity measurement or its
    measured absence, carried only on the axis record (`BenchmarkRecord.axis`,
    scope `AXIS`). Exactly one of figures (erosion not None) or a reason
    holds. Writer reasons (FR-006): `code stage did not finish`,
    `integration branch absent`, `language not python` (covers language not
    recorded), `no python files in diff`, `no functions`,
    `measurement failed: <detail>`; the reader's is `no axis record` — every
    stored run. Verbosity is None whenever erosion is."""

    erosion: float | None = None  # mass(CC>10)/mass(all); None = not measured
    verbosity: float | None = None  # flagged/LLOC; None when erosion is None
    reason: str | None = None  # why not measured; None when figures present
    functions_total: int = 0  # functions in the measured files
    functions_over: int = 0  # functions with CC above 10
    mass_total: float = 0.0  # sum of CC*sqrt(SLOC) over all functions
    mass_over: float = 0.0  # the same sum over the CC>10 functions only
    flagged_lines: int = 0  # union of rule-match spans, lines
    loc: int = 0  # non-blank lines of the measured files
    files: int = 0  # measured *.py files (changed vs base)
    head: str | None = None  # the integration branch head measured
    ruleset_version: str = "1"  # the aggregation boundary (research R-6)
    tools: dict[str, str] = Field(default_factory=dict)  # radon + ast-grep ids

    @model_validator(mode="after")
    def _figures_or_reason_exactly_one(self) -> AxisBag:
        if (self.erosion is None) == (self.reason is None):
            raise ValueError("exactly one of figures or a reason must be set")
        return self


class AuditEvidence(BaseModel):
    """Evaluated evidence item recorded on a criterion audit (017 data-model §1.5)."""

    kind: Literal["test", "file", "task_unchanged", "command"]
    ref: str | None = None
    expect: Literal["present", "absent"] | None = None
    valid: bool


class CriterionAudit(BaseModel):
    """Audit of one criterion's enforcement result (017 data-model §1.5)."""

    key: str
    bucket: Literal["test", "file", "command", "empty"]
    evidence: list[AuditEvidence] = Field(default_factory=list)


class TraceBag(BaseModel):
    """Trace figures on the analyze record (017 data-model §2.2)."""

    traced_by_test: int
    traced_by_file: int
    traced_by_command: int
    untraced: int
    criteria_trace: list[CriterionAudit] = Field(default_factory=list)
    truncated: bool = False


class StageReach(BaseModel):
    """The cell's progression through pipeline stages (017 data-model §2.3)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    last_stage: str | None = None
    last_stage_outcome: Literal["pass", "fail", "other"]
    final_stage: str | None = None
    tasks_total: int | None = None
    tasks_qa_passed: int = 0
    tasks_not_finished: int | None = None
    merge_outcome: str | None = None
    merge_blocking_checks: list[str] = Field(default_factory=list)


class AttemptFailure(BaseModel):
    """026 FR-021: why a task attempt failed, classified — the check
    vocabulary every failed code/qa/review record carries. `checks` is an
    ordered subset of tests, qa, drift, review, lint, no_feedback; `summary`
    is the text the dev was shown (the fix-loop issues plus the drift note,
    cut to 500 chars). The reason rides here, NEVER `error`, which stays
    the harness's own failure text."""

    checks: list[str] = Field(default_factory=list)
    summary: str = ""


class BenchmarkRecord(BaseModel):
    # identity
    run_id: str
    bench_run_id: str  # parent BenchmarkWorkflow id; "_drift/<date>" for drift
    case_id: str  # golden case name; "_production" for drift
    scope: BenchmarkScope
    stage: str
    task_id: str | None = None
    attempt: int | None = None
    role: str
    harness: HarnessKind | None = None
    # Set only when harness == CREW: the CLI the crew's lead ran under
    # (spec §5). Without it every crew:<lead_harness> cell collapses to one
    # record identity and the lead sweep cannot be told apart in a report.
    lead_harness: HarnessKind | None = None
    model: str
    prompt_sha: str = ""
    # raw dimensions
    quality: QualityScore
    cost: CostBag = Field(default_factory=CostBag)
    speed: SpeedBag
    waste: WasteBag | None = None  # None = no session captured
    plan_drift: PlanDrift | None = None  # None = not measured (E-83)
    outcome: BenchmarkOutcome
    fix_attempts: int = 0
    error: str | None = None
    # 026 FR-021: the classified attempt cause on failed attempts; None on
    # a pass and on every pre-026 record (a legacy dict without the key
    # loads with None). Never carries what belongs in `error`.
    failure: AttemptFailure | None = None
    # E-77: the graph the record's run pinned; None = a pre-graph run or a
    # pre-E-77 record (contracts/records-and-store.md).
    graph: GraphAttribution | None = None
    # 012 (data-model §1.1): provenance and cell identity. None = the record
    # predates 012 / the field is not recorded — never a real value guessed
    # by a reader. A 012 writer always writes a commit id or the literal
    # "unknown" (contract §2.1).
    kroker_commit: str | None = None
    tree_dirty: bool | None = None
    # The cell label (ruling R1: the arm name) and the cell id; identical on
    # every record of one cell so they land in one file and one report row.
    arm: str | None = None
    cell_id: str | None = None
    # Set only on the cell record (scope CELL).
    cell: CellStatus | None = None
    # 015 (Phase 3, US4): identity of the oracle that graded this run.
    oracle_id: str | None = None
    # 015: set only on the axis record (scope AXIS). None = no axis record —
    # every stored run, read as not measured with reason "no axis record".
    axis: AxisBag | None = None
    # 017 (Phase 4, US1): set only on the analyze record (patched path).
    trace: TraceBag | None = None
    # 017 (Phase 7, US2): plan record carries tasks_total; merge record carries blocking_checks
    tasks_total: int | None = None
    blocking_checks: list[str] | None = None
    # 017 (Phase 7, US2): cell record and oracle record carry stage_reach
    stage_reach: StageReach | None = None


class CompositeWeights(BaseModel):
    quality: float = 0.6
    cost: float = 0.2
    speed: float = 0.2


class CaseRole(StrEnum):
    CORPUS = "corpus"
    SMOKE = "smoke"
    PROBE = "probe"
    PARKED = "parked"


class CaseVisibility(StrEnum):
    PRIVATE = "private"
    PUBLIC = "public"


class CaseSpec(BaseModel):
    """A golden case: the idea + the (harness, model) matrix to run it on."""

    case_id: str
    idea_summary: str
    description: str = ""
    mode: Literal["greenfield", "brownfield"] = "greenfield"
    repo_url: str | None = None
    # Raw strings on purpose: `crew:<lead_harness>` (spec §5) is not a
    # HarnessKind value, so parsing stays in expand_matrix where the entry
    # can be named in the error.
    harnesses: list[str]
    models: list[str]
    judge_model: str  # cross-family (ADR-6)
    rubrics: dict[str, str] = Field(default_factory=dict)  # stage -> rubric file
    # E-83: stage -> veto file. Mirrors `rubrics`. Absent = no vetoes for
    # that stage, which is not an error -- vetoes are opt-in per case.
    vetoes: dict[str, str] = Field(default_factory=dict)
    # FR-107: run the research stage for this case. Default False so existing
    # cases inherit no behavior change -- including no new abort path, since
    # a grounding-verifier violation hard-returns the whole run
    # (feature.py:717).
    research_enabled: bool = False
    # E-67: run DAG stage 13 for this case. Default False -- a deploying case
    # needs a real target and a Docker daemon on the runner, which most cases
    # neither have nor want.
    deploy_enabled: bool = False
    # E-31: declares the held-out oracle's language. Set => this case opts
    # into oracle grading (BenchmarkWorkflow runs grade_oracle after the
    # child). Also the value the manifest-vs-marker mismatch signal compares
    # against. None => no oracle grade for this case.
    language: str | None = None
    # E-79: the case's held-out oracle needs live network (DevEval's
    # ArXiv_digest calls the ArXiv API; chakin downloads word vectors).
    # Refused at matrix expansion until the E-21 network tier exists --
    # NFR-5 assumes no egress beyond the declared research/OSV paths.
    network_required: bool = False
    # per-model extra CLI args (e.g. opencode's `--variant` reasoning-effort
    # flag) forwarded to every role's harness invocation for that model.
    extra_args_by_model: dict[str, list[str]] = Field(default_factory=dict)
    # E-37: named role→model mixes. Each arm is one cell (crossed with
    # harnesses). When empty, `models` is desugared to one arm per model
    # (harness roles only) for backward compatibility — see expand_matrix.
    arms: list[Arm] = Field(default_factory=list)
    # Every gate in the child run's workflow runs under this policy (SOFT:
    # auto-approve on a passing quality signal, else escalate; HARD: always
    # escalate; OFF: always auto-approve). SOFT is the default so a task that
    # exhausts its fix budget still gets judged instead of rubber-stamped
    # into a merge-time rejection. HARD will block a cell on
    # PipelineConfig.gate_timeout_hours (default 48h) if nothing answers the
    # escalation — pass --gate-policy off for a fire-and-forget batch run.
    gate_policy: GatePolicy = GatePolicy.SOFT
    role: CaseRole = CaseRole.CORPUS
    visibility: CaseVisibility | None = None
    strong_arm: str | None = None
    weak_arm: str | None = None
    # The two queue fields, kept as a wire contract (027 T220): omitted from payloads when
    # None (exclude_if). A case file may still carry them; the start path stamps none and
    # nothing reads them — an activity goes to its own class (pools.on_class).
    harness_queue: Annotated[str | None, AfterValidator(validate_harness_queue_name)] = Field(
        default=None, exclude_if=lambda v: v is None
    )
    light_queue: Annotated[str | None, AfterValidator(validate_light_queue_name)] = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def _validate_arms_selection(self) -> Self:
        arm_names = {arm.name for arm in self.arms}
        if self.strong_arm is not None and self.strong_arm not in arm_names:
            raise ValueError(
                f"strong_arm {self.strong_arm!r} not found in arms: {sorted(arm_names)}"
            )
        if self.weak_arm is not None and self.weak_arm not in arm_names:
            raise ValueError(f"weak_arm {self.weak_arm!r} not found in arms: {sorted(arm_names)}")
        if (
            self.strong_arm is not None
            and self.weak_arm is not None
            and self.strong_arm == self.weak_arm
        ):
            raise ValueError(f"strong_arm and weak_arm cannot be identical: {self.strong_arm!r}")
        return self


class BenchmarkCell(BaseModel):
    """One cell of the matrix: a (case, harness, arm) triple to execute.
    `lead_harness` is set only on harness=CREW cells expanded from a
    `crew:<lead_harness>` entry — the CLI the crew's lead runs under."""

    case_id: str
    harness: HarnessKind
    lead_harness: HarnessKind | None = None
    arm_name: str
    role_models: dict[str, str] = Field(default_factory=dict)

    @property
    def cell_id(self) -> str:
        lead = f":{self.lead_harness.value}" if self.lead_harness else ""
        return f"{self.case_id}#{self.harness.value}{lead}#{self.arm_name}"


# 012 (data-model §2.3): the record stage names in pipeline order. Every
# writer stage is in it (a test fails when a writer uses a name that is
# not); intake and retro emit trace events only and write no record.
CELL_STAGE_ORDER: tuple[str, ...] = (
    "research",
    "clarify",
    "architecture",
    "plan",
    "code",
    "tool_approval",
    "qa",
    "review",
    "adversary",
    "deep_review",
    "handoff",
    "analyze",
    "merge",
    "deploy",
)

# 012: a post-code stage record is the "code stage finished" signal (R-4).
POST_CODE_STAGES: frozenset[str] = frozenset({"analyze", "merge", "deploy"})

# 013 (data-model §2): the per-task loop stages. The reader side uses them
# to position a run lost inside the loop (its attrition position is `code`).
TASK_LOOP_STAGES: frozenset[str] = frozenset(
    {"code", "tool_approval", "qa", "review", "adversary", "deep_review", "handoff"}
)

# 013 (data-model §2): the judge kinds that produce a rubric SCORE on one
# comparable scale. The lenses and the deterministic instruments are
# excluded: they are different instruments, not two versions of one scale.
# `score._SCORING_JUDGES` is an alias of this set.
RUBRIC_JUDGES: frozenset[str] = frozenset({"llm_judge", "staged_rubric"})


def cell_progress(records: Iterable[BenchmarkRecord]) -> tuple[str | None, bool]:
    """013 (data-model §2): the body of `summarize_cell` (cell.py), moved so
    the 012 writer and the 013 reader share one rule (research R-2).
    ``last_stage`` is the latest stage by CELL_STAGE_ORDER among the records
    — NOT the most recently written — and ``code_finished`` is true exactly
    when a post-code stage (analyze, merge, deploy) wrote a record. Stages
    outside CELL_STAGE_ORDER ("cell", "oracle", unknown names) never count."""
    order = {stage: i for i, stage in enumerate(CELL_STAGE_ORDER)}
    known = [r.stage for r in records if r.stage in order]
    last_stage = max(known, key=lambda s: order[s], default=None)
    code_finished = any(r.stage in POST_CODE_STAGES for r in records)
    return last_stage, code_finished


def final_stage_for(spec: Any) -> str | None:
    """The configured final stage for a benchmark case (spec §4.2, data-model §2.3)."""
    if spec is None:
        return None
    if isinstance(spec, dict):
        deploy_enabled = spec.get("deploy_enabled")
    else:
        deploy_enabled = getattr(spec, "deploy_enabled", None)
    if deploy_enabled is None and not isinstance(spec, (CaseSpec, dict)):
        return None
    return "deploy" if deploy_enabled else "merge"


def with_final_stage(reach: StageReach | None, spec: Any) -> StageReach | None:
    """Stamp the resolved final stage onto a StageReach record (advisor-unlock-20)."""
    if reach is None:
        return None
    return reach.model_copy(update={"final_stage": final_stage_for(spec)})


def stage_reach_from(
    records: Iterable[BenchmarkRecord], final_stage: str | None = None
) -> StageReach:
    """Compute StageReach from records of a cell run (017 data-model §2.3)."""
    recs = list(records)
    last_stage, _ = cell_progress(recs)

    last_stage_outcome: Literal["pass", "fail", "other"] = "other"
    if last_stage is not None:
        stage_recs = [r for r in recs if r.stage == last_stage]
        is_per_task = last_stage in TASK_LOOP_STAGES or any(
            r.task_id is not None for r in stage_recs
        )
        if not is_per_task:
            if stage_recs:
                val = (
                    stage_recs[-1].outcome.value
                    if hasattr(stage_recs[-1].outcome, "value")
                    else str(stage_recs[-1].outcome)
                ).lower()
                if val == "pass":
                    last_stage_outcome = "pass"
                elif val == "fail":
                    last_stage_outcome = "fail"
                else:
                    last_stage_outcome = "other"
        else:
            task_last: dict[str, BenchmarkRecord] = {}
            for r in stage_recs:
                if r.task_id is not None:
                    task_last[r.task_id] = r
            if task_last:
                outcomes = [
                    (r.outcome.value if hasattr(r.outcome, "value") else str(r.outcome)).lower()
                    for r in task_last.values()
                ]
                if any(o == "fail" for o in outcomes):
                    last_stage_outcome = "fail"
                elif all(o == "pass" for o in outcomes):
                    last_stage_outcome = "pass"
                else:
                    last_stage_outcome = "other"

    plan_recs = [r for r in recs if r.stage == "plan"]
    tasks_total: int | None = plan_recs[-1].tasks_total if plan_recs else None

    qa_task_last: dict[str, BenchmarkRecord] = {}
    for r in recs:
        if r.stage == "qa" and r.task_id is not None:
            qa_task_last[r.task_id] = r
    tasks_qa_passed = sum(
        1
        for r in qa_task_last.values()
        if (r.outcome.value if hasattr(r.outcome, "value") else str(r.outcome)).lower() == "pass"
    )

    code_task_last: dict[str, BenchmarkRecord] = {}
    for r in recs:
        if r.stage == "code" and r.task_id is not None:
            code_task_last[r.task_id] = r
    all_task_ids = set(code_task_last.keys()) | set(qa_task_last.keys())
    finished = sum(
        1
        for t in all_task_ids
        if (
            t in code_task_last
            and (
                code_task_last[t].outcome.value
                if hasattr(code_task_last[t].outcome, "value")
                else str(code_task_last[t].outcome)
            ).lower()
            == "pass"
            and t in qa_task_last
            and (
                qa_task_last[t].outcome.value
                if hasattr(qa_task_last[t].outcome, "value")
                else str(qa_task_last[t].outcome)
            ).lower()
            == "pass"
        )
    )
    tasks_not_finished = None if tasks_total is None else (tasks_total - finished)

    merge_recs = [r for r in recs if r.stage == "merge"]
    merge_outcome: str | None = None
    merge_blocking_checks: list[str] = []
    if merge_recs:
        m_rec = merge_recs[-1]
        merge_outcome = (
            m_rec.outcome.value if hasattr(m_rec.outcome, "value") else str(m_rec.outcome)
        ).lower()
        if m_rec.blocking_checks is not None:
            merge_blocking_checks = list(m_rec.blocking_checks)

    return StageReach(
        last_stage=last_stage,
        last_stage_outcome=last_stage_outcome,
        final_stage=final_stage,
        tasks_total=tasks_total,
        tasks_qa_passed=tasks_qa_passed,
        tasks_not_finished=tasks_not_finished,
        merge_outcome=merge_outcome,
        merge_blocking_checks=merge_blocking_checks,
    )


def grading_from_score(has_oracle: bool, code_finished: bool, score: float | None) -> str:
    """013 (data-model §2): the body of `grading_status` (cell.py), moved.
    The 012 contract §3 table, total over its three input columns:

    no oracle                    -> no_oracle (whatever code_finished)
    oracle, code not finished    -> not_graded (the oracle never runs)
    oracle, code finished, score present -> graded
    oracle, code finished, score None    -> grading_failed
    """
    if not has_oracle:
        return "no_oracle"
    if not code_finished:
        return "not_graded"
    if score is not None:
        return "graded"
    return "grading_failed"


def cell_key(r: BenchmarkRecord) -> str | None:
    """012 (data-model §2.3): one label per cell. The record's `cell_id`
    when set (a 012 record), else the pre-012 derivation — exactly
    `recorder._cell_id_for`: `case#harness[:lead]#model` with `proposer`
    when the record has no harness, and None for drift records
    (`case_id == "_production"`), which share one file per bench run."""
    if r.cell_id is not None:
        return r.cell_id
    if r.case_id == "_production":
        return None
    h = r.harness.value if r.harness else "proposer"
    if r.lead_harness is not None:
        h = f"{h}:{r.lead_harness.value}"
    return f"{r.case_id}#{h}#{r.model}"


def arm_label(r: BenchmarkRecord) -> str:
    """012 (data-model §2.3): the cell's label for readers — the arm name
    (ruling R1) when the record carries one, else the record's model
    (the pre-012 label)."""
    return r.arm if r.arm is not None else r.model


def is_pre012(r: BenchmarkRecord) -> bool:
    """012 (data-model §2.3): True exactly when the record predates the
    round (`kroker_commit is None`) and is not a drift record: drift
    records are written outside benchmark runs by a writer this round
    does not change, never carry a commit, and are not counted as
    pre-012 (contract §7.2)."""
    return r.kroker_commit is None and r.case_id != "_production"


def waste_measured(record: BenchmarkRecord) -> bool:
    """013 (R-15, contract §10.1): False when no session was captured
    (bag None), or when an unmarked (`capture_rev is None`) zero-tool bag
    comes from a harness whose old parser counted no tool events —
    opencode, and a crew cell, whose session is captured under the role's
    CLI (baseline (f): opencode for the coder role; `lead_harness=None`
    on every stored crew record). A marked bag is a measured zero; a bag
    with tool calls was measured whatever the mark."""
    bag = record.waste
    if bag is None:
        return False
    if bag.capture_rev is not None or bag.tool_calls > 0:
        return True
    h, lead = record.harness, record.lead_harness
    if h is HarnessKind.OPENCODE or lead is HarnessKind.OPENCODE:
        return False
    # A crew cell's session is captured under the role's CLI — opencode
    # for the coder role, and `lead_harness=None` on every stored crew
    # record — so its unmarked zero-tool bag is not measured either,
    # unless the lead is a harness whose parser already counted tools.
    return not (h is HarnessKind.CREW and lead not in (HarnessKind.CLAUDE_CODE, HarnessKind.CURSOR))


class BenchmarkSummary(BaseModel):
    """Aggregate over all records for one (case, stage, harness, model),
    split further by lead_harness on harness=CREW records -- otherwise a
    crew:<lead_harness> sweep blends different leads into one composite."""

    case_id: str
    stage: str
    harness: HarnessKind | None
    lead_harness: HarnessKind | None = None
    model: str
    n: int
    mean_quality: float | None
    mean_cost_usd: float | None
    mean_wall_clock_s: float | None
    composite: float | None
    errors: list[str] = Field(default_factory=list)
    # 012 (data-model §1.4): the cell the row belongs to (012 rows only);
    # `pre012` marks a row that aggregates pre-012 records only — a row
    # never mixes kinds (contract §7.3).
    cell_id: str | None = None
    arm: str | None = None
    oracle_id: str | None = None
    pre012: bool = False
    # 013 (data-model §2): optional figures keyed by the run model
    # (research R-11). Defaults keep every existing construction valid.
    generation: str = ""  # "pre012" or "012"; `pre012` stays and agrees
    pass_n: int | None = None  # verdict stages: passes over counted records
    pass_d: int | None = None
    first_attempt: tuple[int, int] | None = None  # code row only
    after_repair: tuple[int, int] | None = None  # code row only
    all_pass: tuple[int, int] | None = None  # oracle row only
    tokens: int | None = None  # mean tokens per run at the stage
    qa_is_copy: bool = False  # qa row built only from copy runs
