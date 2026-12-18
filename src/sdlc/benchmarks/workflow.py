"""BenchmarkWorkflow — the matrix runner.

For each (case × harness × model) cell, start a pipeline child (GraphWorkflow;
all children since E-74's cutover) with
the cell's roles overridden and benchmark config set. Collect nothing in-
workflow — the record_benchmark activity writes each record to the file
store; after all cells complete, the finalize_benchmark_report activity
aggregates and writes the report.

Determinism rule: workflow code never touches the filesystem. All I/O
(reading records.jsonl, writing report.md) lives in the
finalize_benchmark_report activity, invoked via execute_activity.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import cast

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from .. import pools
    from ..agents.loader import HARNESS_ROLES, validate_run_roles
    from ..agents.model_ids import validate_proposer_model
    from ..agents.roles import STAGE_MODELS
    from ..core.models import (
        BenchmarkConfig,
        GateConfig,
        HarnessKind,
        IdeaBrief,
        PipelineConfig,
        ProjectMode,
        RoleConfig,
    )
    from ..workflows.pipeline_child import execute_pipeline_child
    from .axis import AxisInput, axis_record, measure_code_axis
    from .cell import cell_record, grading_status, summarize_cell
    from .judge import load_case_assets
    from .matrix import expand_matrix
    from .models import (
        BenchmarkCell,
        BenchmarkOutcome,
        BenchmarkRecord,
        BenchmarkScope,
        CaseSpec,
        CellStatus,
        GraphAttribution,
        QualityScore,
        SpeedBag,
        StageReach,
        with_final_stage,
    )
    from .oracle import OracleGrade, OracleInput, grade_oracle
    from .provenance import Provenance, resolve_provenance
    from .recorder import record_benchmark
    from .report import finalize_benchmark_report

CHILD_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(hours=4), retry_policy=RetryPolicy(maximum_attempts=1)
)
RECORD_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(seconds=30), retry_policy=RetryPolicy(maximum_attempts=5)
)
ORACLE_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=20), retry_policy=RetryPolicy(maximum_attempts=1)
)
# 015 (data-model §3): the measurement never raises, so retries are dead
# code by construction; five minutes covers a case-sized tree (SC-005).
AXIS_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=5), retry_policy=RetryPolicy(maximum_attempts=1)
)


def _child_failure_text(e: BaseException) -> str:
    """026 T004 (advisor D2): the child-failure string with its cause type
    — `ChildWorkflowError(cause=TimeoutError): ...` — when the exception
    carries one; otherwise today's `TypeError: ...` shape unchanged. A
    bare `ChildWorkflowError: ...` drops `e.cause`, leaving a timed-out
    child indistinguishable from a crashed one."""
    cause = getattr(e, "cause", None)
    if cause is not None:
        return f"{type(e).__name__}(cause={type(cause).__name__}): {e}"
    return f"{type(e).__name__}: {e}"


def _cell_config(
    base: PipelineConfig,
    idea: IdeaBrief,
    spec: CaseSpec,
    cell: BenchmarkCell,
    bench_run_id: str,
    rubrics: dict[str, str] | None = None,
    vetoes: dict[str, str] | None = None,
    provenance: Provenance | None = None,
) -> PipelineConfig:
    """Build a per-cell PipelineConfig from the cell's arm: each role in
    role_models is overridden to its model (harness roles carry the cell's
    harness + the base role's context budget / extra args; proposer roles are
    kind='proposer'). ADR-6 is validated for the resolved review roles before
    the cell runs — a violation raises, recording a failed cell rather than a
    silent bad run."""
    cfg = base.model_copy(deep=True)
    # 024 R1 / 027 T112 inheritance: the cell's child run carries the case's
    # routing values verbatim (children copy; never mutated inside a workflow).
    cfg.harness_queue = spec.harness_queue
    cfg.light_queue = spec.light_queue
    resolved = cell.role_models
    roles: dict[str, RoleConfig] = {}
    for role, model in resolved.items():
        if role in HARNESS_ROLES:
            rc = base.roles.get(role)
            roles[role] = RoleConfig(
                harness=cell.harness,
                model=model,
                # spec §5: a crew:<lead_harness> cell's lead CLI reaches
                # the role here; every other harness leaves it unset.
                lead_harness=(cell.lead_harness if cell.harness is HarnessKind.CREW else None),
                context_budget_tokens=(rc.context_budget_tokens if rc else 30_000),
                extra_args=[
                    *(rc.extra_args if rc else []),
                    *spec.extra_args_by_model.get(model, []),
                ],
            )
        else:
            # 004 T022 (FR-004): backstop — expansion validates first
            # (matrix.py), but a cell built any other way is refused here
            # too, before it runs.
            validate_proposer_model(role, model)
            roles[role] = RoleConfig(kind="proposer", model=model)
    cfg.roles = roles

    # Per-run ADR-6 (Task 3): resolve the review roles, defaulting any the arm
    # did not override to the registry model (STAGE_MODELS).
    base_dev = base.roles["dev"].model
    assert base_dev is not None
    adr6 = {
        "dev": resolved.get("dev", base_dev),
        "reviewer": resolved.get("reviewer", STAGE_MODELS["review"]),
    }
    for judge in ("deep_review", "qa", "merge_verdict"):
        if judge in STAGE_MODELS:
            adr6[judge] = resolved.get(judge, STAGE_MODELS[judge])
    validate_run_roles(adr6)

    # research provider is a property of the RUN, not the repo (registry keeps
    # provider: fake so CI needs no key); inject the real provider only when a
    # case asked for research.
    cfg.research_enabled = spec.research_enabled
    cfg.deploy.enabled = spec.deploy_enabled
    if spec.research_enabled:
        cfg.roles["research"] = RoleConfig(kind="research", provider="tavily")
    cfg.benchmark = BenchmarkConfig(
        case_id=spec.case_id,
        bench_run_id=bench_run_id,
        rubrics=dict(rubrics or {}),
        vetoes=dict(vetoes or {}),
        judge_model=spec.judge_model,
        # 012 (contract §2.3/§2.7): the cell identity and the run's
        # provenance, resolved once (T013 wires resolve_provenance into the
        # parent) so every record of the cell carries identical values.
        # Without a provenance (tests, pre-T013 call sites) all four stay
        # None and behaviour is exactly as at base.
        arm=(cell.arm_name if provenance is not None else None),
        cell_id=(cell.cell_id if provenance is not None else None),
        kroker_commit=(provenance.kroker_commit if provenance is not None else None),
        tree_dirty=(provenance.tree_dirty if provenance is not None else None),
    )
    # A benchmark matrix run is unattended by default, so every gate in the
    # child run's workflow runs under spec.gate_policy (SOFT unless the case
    # or --gate-policy overrides it) rather than the case's own gates dict —
    # a HARD policy here blocks a cell on gate_timeout_hours if nothing
    # answers the escalation. default_gate_policy covers dynamic gates not
    # named in `gates` (e.g. the per-task `task:<id>` escalation gate).
    cfg.gates = {name: GateConfig(policy=spec.gate_policy) for name in cfg.gates}
    cfg.default_gate_policy = spec.gate_policy
    return cfg


def _oracle_record(
    base_cell: BenchmarkCell,
    grade: OracleGrade,
    bench_run_id: str,
    run_id: str,
    started: datetime,
    ended: datetime,
    *,
    graph_sha: str | None = None,
    provenance: Provenance | None = None,
    oracle_id: str | None = None,
    stage_reach: StageReach | None = None,
) -> BenchmarkRecord:
    """Build the stage='oracle' record from a grade. An integrity breach
    (held-out or language mismatch) sets .error so it surfaces in the
    report's failure section -- loud, never silent. 012 (contract §3,
    last row): a grade without a score is NOT_EVALUATED carrying the
    grade's detail — a grading failure, never a zero. E-77 R-9: oracle
    records sit outside any activation, so a known graph pins graph_sha
    only. 012 identity (contract §2.3-§2.5): model is deterministic (the
    oracle is no model), the arm and cell id name the cell, provenance
    rides the run's single resolution."""
    err = None
    if grade.score is None:
        outcome = BenchmarkOutcome.NOT_EVALUATED
        err = grade.detail or None
    else:
        if not grade.held_out_ok:
            err = "held-out breach: oracle path in produced diff"
        elif not grade.language_match:
            err = (
                f"language mismatch: manifest={grade.language_manifest} "
                f"detected={grade.language_detected}"
            )
        outcome = BenchmarkOutcome.PASS if grade.score >= 1.0 else BenchmarkOutcome.FAIL
    components: dict[str, float] = {
        "passed": float(grade.passed),
        "total": float(grade.total),
        "held_out_ok": float(grade.held_out_ok),
        "language_match": float(grade.language_match),
    }
    quality_detail: str | None = None
    if grade.exit_code is not None:
        components["exit_code"] = float(grade.exit_code)
        components["errors"] = float(grade.errors)
        if grade.exit_code in (2, 4) or (grade.total > 0 and 2 * grade.errors >= grade.total):
            quality_detail = f"collection/import errors: {grade.errors} of {grade.total}"
    elif grade.total > 0 and 2 * grade.errors >= grade.total:
        quality_detail = f"collection/import errors: {grade.errors} of {grade.total}"

    return BenchmarkRecord(
        run_id=run_id,
        bench_run_id=bench_run_id,
        case_id=base_cell.case_id,
        scope=BenchmarkScope.ORACLE,
        stage="oracle",
        role="oracle",
        harness=base_cell.harness,
        lead_harness=base_cell.lead_harness,
        model="deterministic",
        prompt_sha="none:deterministic",
        arm=base_cell.arm_name,
        cell_id=base_cell.cell_id,
        kroker_commit=(provenance.kroker_commit if provenance is not None else None),
        tree_dirty=(provenance.tree_dirty if provenance is not None else None),
        quality=QualityScore(
            score=grade.score,
            judge="oracle",
            components=components,
            detail=quality_detail,
        ),
        speed=SpeedBag(
            wall_clock_s=(ended - started).total_seconds(), started_at=started, ended_at=ended
        ),
        outcome=outcome,
        error=err,
        graph=(GraphAttribution(graph_sha=graph_sha) if graph_sha else None),
        oracle_id=oracle_id,
        stage_reach=stage_reach,
    )


def _oracle_task_records(
    base_cell: BenchmarkCell,
    grade: OracleGrade,
    bench_run_id: str,
    run_id: str,
    started: datetime,
    ended: datetime,
    *,
    graph_sha: str | None = None,
    provenance: Provenance | None = None,
    oracle_id: str | None = None,
) -> list[BenchmarkRecord]:
    """One record per TaskGrade in grade.task_grades. error_class is not
    stored on the record -- task_matrix.py / error_matrix.py join it from
    tasks.yaml by (case_id, task_id) at aggregation time, so the write path
    only needs the scope + the already-existing task_id field. 012: written
    only for a GRADED cell (contract §3 — a scoreless grade writes the one
    not_evaluated oracle record and nothing here)."""
    out: list[BenchmarkRecord] = []
    for t in grade.task_grades:
        if t.score is None:
            outcome = BenchmarkOutcome.NOT_EVALUATED
        else:
            outcome = BenchmarkOutcome.PASS if t.score >= 1.0 else BenchmarkOutcome.FAIL
        out.append(
            BenchmarkRecord(
                run_id=run_id,
                bench_run_id=bench_run_id,
                case_id=base_cell.case_id,
                scope=BenchmarkScope.ORACLE_TASK,
                stage="oracle",
                task_id=t.task_id,
                role="oracle",
                harness=base_cell.harness,
                lead_harness=base_cell.lead_harness,
                model="deterministic",
                prompt_sha="none:deterministic",
                arm=base_cell.arm_name,
                cell_id=base_cell.cell_id,
                kroker_commit=(provenance.kroker_commit if provenance is not None else None),
                tree_dirty=(provenance.tree_dirty if provenance is not None else None),
                quality=QualityScore(score=t.score, judge=t.judge),
                # D-B instrumentation: an error grade without its reason is
                # undiagnosable from the records -- the junit it names dies
                # with the temp worktree, so the record is the only survivor.
                error=(t.detail if t.judge == "error" else None),
                speed=SpeedBag(
                    wall_clock_s=(ended - started).total_seconds(),
                    started_at=started,
                    ended_at=ended,
                ),
                outcome=outcome,
                graph=(GraphAttribution(graph_sha=graph_sha) if graph_sha else None),
                oracle_id=oracle_id,
            )
        )
    return out


@workflow.defn
class BenchmarkWorkflow:
    @workflow.run
    async def run(self, spec_json: str) -> str:
        spec = CaseSpec.model_validate_json(spec_json)
        bench_run_id = workflow.info().workflow_id
        cells = expand_matrix(spec)
        idea = IdeaBrief(
            title=spec.case_id,
            description=spec.description,
            mode=ProjectMode(spec.mode),
            repo_url=spec.repo_url,
        )
        base = PipelineConfig()
        # Load rubric text once (file I/O in the activity, not the workflow);
        # the same {stage: text} map is reused across every cell.
        rubrics = await workflow.execute_activity(
            load_case_assets,
            args=[spec.case_id, dict(spec.rubrics)],
            **pools.on_light(RECORD_ACT, spec.light_queue),
        )
        # E-83: veto files use the same {stage: path} -> {stage: text} shape as
        # rubrics. load_case_assets is generic over file contents, so it does
        # not care that this text is YAML. Skipped entirely when no vetoes are
        # registered (the common case -- vetoes are opt-in per case).
        veto_assets = (
            await workflow.execute_activity(
                load_case_assets,
                args=[spec.case_id, dict(spec.vetoes)],
                **pools.on_light(RECORD_ACT, spec.light_queue),
            )
            if spec.vetoes
            else {}
        )
        # 012 (contract §2.7): provenance resolved ONCE per benchmark run —
        # every record of every cell carries the same commit and dirty flag
        # even if the worker restarts mid-run.
        provenance: Provenance | None = None
        if workflow.patched("012-cell-record"):
            provenance = await workflow.execute_activity(
                resolve_provenance, **pools.on_light(RECORD_ACT, spec.light_queue)
            )
        for cell in cells:
            child_id = f"{bench_run_id}/{cell.cell_id}"
            try:
                cfg = _cell_config(
                    base,
                    idea,
                    spec,
                    cell,
                    bench_run_id=bench_run_id,
                    rubrics=rubrics,
                    vetoes=veto_assets,
                    provenance=provenance,
                )
            except Exception as e:
                # an ADR-6-violating arm is rejected at the boundary — the cell
                # never runs, so there is nothing to grade; log and skip it
                workflow.logger.warning("cell %s rejected: %s", child_id, e)
                continue
            arm_graph_sha: str | None = None  # E-77 R-9: this cell's pinned graph

            async def _keep_sha(sha: str) -> None:
                nonlocal arm_graph_sha
                arm_graph_sha = sha

            child_started = workflow.now()
            child_result: str | None = None
            child_failure: str | None = None
            try:
                child_result = await execute_pipeline_child(
                    child_id=child_id,
                    idea=idea,
                    cfg=cfg,
                    seeded=None,
                    task_queue=workflow.info().task_queue,
                    on_graph=_keep_sha,
                )
            except Exception as e:
                # a failed/escalated cell is a data point, not a crash.
                # 026 T004 (advisor D2): the failure text carries the cause
                # type so a timed-out child is tellable from a crashed one
                # downstream (evidence._no_summary_class). String-only and
                # replay-safe: it flows into a record activity's INPUT,
                # which Temporal does not compare on replay (the 021
                # precedent, workflows/AGENTS.md "Single model egress").
                child_failure = _child_failure_text(e)
                workflow.logger.warning("cell %s failed: %s", child_id, e)
            pipeline_finished = child_failure is None

            if workflow.patched("012-cell-record"):
                # 012 (contract §3): summarize first, grade only a cell whose
                # code stage finished, then the one cell record — in that
                # order. A cell rejected before it starts (above) writes no
                # cell record, as at base (§3.5).
                progress = await workflow.execute_activity(
                    summarize_cell,
                    args=[bench_run_id, cell.cell_id],
                    **pools.on_light(RECORD_ACT, spec.light_queue),
                )
                reach = with_final_stage(progress.stage_reach, spec)
                has_oracle = spec.language is not None
                grade: OracleGrade | None = None
                if spec.language is not None and progress.code_finished:
                    started = workflow.now()
                    # cast: the **on_harness splat hides the typed overload
                    # from mypy (grade_oracle -> OracleGrade).
                    grade = cast(
                        OracleGrade,
                        await workflow.execute_activity(
                            grade_oracle,
                            OracleInput(
                                case_id=spec.case_id,
                                repo_url=spec.repo_url or "",
                                run_id=child_id,
                                language=spec.language,
                                base_branch=idea.base_branch,
                                author_model=cell.role_models.get("dev", ""),
                                judge_model=spec.judge_model,
                            ),
                            **pools.on_harness(ORACLE_ACT, spec.harness_queue),
                        ),
                    )
                    ended = workflow.now()
                    await workflow.execute_activity(
                        record_benchmark,
                        _oracle_record(
                            cell,
                            grade,
                            bench_run_id,
                            child_id,
                            started,
                            ended,
                            graph_sha=arm_graph_sha,
                            provenance=provenance,
                            oracle_id=progress.oracle_id,
                            stage_reach=reach,
                        ),
                        **pools.on_light(RECORD_ACT, spec.light_queue),
                    )
                    # §3: oracle-task records only for a graded cell — a
                    # scoreless grade writes the one not_evaluated record.
                    if grade.score is not None:
                        for rec in _oracle_task_records(
                            cell,
                            grade,
                            bench_run_id,
                            child_id,
                            started,
                            ended,
                            graph_sha=arm_graph_sha,
                            provenance=provenance,
                            oracle_id=progress.oracle_id,
                        ):
                            await workflow.execute_activity(
                                record_benchmark,
                                rec,
                                **pools.on_light(RECORD_ACT, spec.light_queue),
                            )
                status = CellStatus(
                    pipeline_finished=pipeline_finished,
                    code_finished=progress.code_finished,
                    completed=(pipeline_finished and progress.code_finished),
                    last_stage=progress.last_stage,
                    grading=grading_status(has_oracle, progress.code_finished, grade),
                    child_result=(child_failure if child_failure is not None else child_result),
                )
                await workflow.execute_activity(
                    record_benchmark,
                    cell_record(
                        cell,
                        status,
                        bench_run_id,
                        child_id,
                        child_started,
                        workflow.now(),
                        provenance,
                        arm_graph_sha,
                        oracle_id=progress.oracle_id,
                        stage_reach=reach,
                    ),
                    **pools.on_light(RECORD_ACT, spec.light_queue),
                )
                if workflow.patched("015-quality-axis"):
                    # 015 (contract §2.1): the objective quality axis, one
                    # fail-safe measurement per started cell after its cell
                    # record. The activity never raises; a bag with a reason
                    # records the measured absence (FR-006), so nothing here
                    # can fail the run, the grade or any other record.
                    axis_started = workflow.now()
                    bag = await workflow.execute_activity(
                        measure_code_axis,
                        AxisInput(
                            case_id=spec.case_id,
                            repo_url=spec.repo_url or "",
                            run_id=child_id,
                            language=spec.language,
                            base_branch=idea.base_branch,
                            code_finished=progress.code_finished,
                        ),
                        **pools.on_harness(AXIS_ACT, spec.harness_queue),
                    )
                    await workflow.execute_activity(
                        record_benchmark,
                        axis_record(
                            cell,
                            bag,
                            bench_run_id,
                            child_id,
                            axis_started,
                            workflow.now(),
                            provenance=provenance,
                            graph_sha=arm_graph_sha,
                        ),
                        **pools.on_light(RECORD_ACT, spec.light_queue),
                    )
            elif spec.language:
                # pre-012 path, kept verbatim for replay of in-flight runs
                started = workflow.now()
                # cast: same typed-overload note as the post-012 path above.
                grade = cast(
                    OracleGrade,
                    await workflow.execute_activity(
                        grade_oracle,
                        OracleInput(
                            case_id=spec.case_id,
                            repo_url=spec.repo_url or "",
                            run_id=child_id,
                            language=spec.language,
                            base_branch=idea.base_branch,
                            author_model=cell.role_models.get("dev", ""),
                            judge_model=spec.judge_model,
                        ),
                        **pools.on_harness(ORACLE_ACT, spec.harness_queue),
                    ),
                )
                ended = workflow.now()
                await workflow.execute_activity(
                    record_benchmark,
                    _oracle_record(
                        cell, grade, bench_run_id, child_id, started, ended, graph_sha=arm_graph_sha
                    ),
                    **pools.on_light(RECORD_ACT, spec.light_queue),
                )
                for rec in _oracle_task_records(
                    cell, grade, bench_run_id, child_id, started, ended, graph_sha=arm_graph_sha
                ):
                    await workflow.execute_activity(
                        record_benchmark, rec, **pools.on_light(RECORD_ACT, spec.light_queue)
                    )

        # All file I/O (aggregate + write_report) is isolated in this
        # activity — workflow code stays deterministic and replay-safe.
        report_path = await workflow.execute_activity(
            finalize_benchmark_report,
            bench_run_id,
            **pools.on_light(RECORD_ACT, spec.light_queue),
        )
        return report_path
