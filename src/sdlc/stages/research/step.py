"""Research stage step execution (spec A §3.3).

Executes the research stage (stage 0 / FR-107): fan-out planner -> parallel
sub-questions -> synthesizer, verifies groundedness against fetched pages,
presents to human gate with refine loops, and retains verified findings in episodic memory.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

# This module executes inside the workflow sandbox (feature.py's
# pipeline calls research.step) and shares model classes with it — without
# the marker the sandbox re-imports them isolated, duplicating classes
# pydantic then rejects (first post-B0 brownfield run, DS12).
with workflow.unsafe.imports_passed_through():
    from ... import pools
    from ...benchmarks.models import BenchmarkOutcome
    from ...benchmarks.record_builder import stage_record
    from ...core.context import StageContext
    from ...core.models import (
        GateOutcome,
        IdeaBrief,
        PipelineConfig,
        ResearchConfig,
        RoleUsage,
    )
    from ...observability.trace import RunEventKind
    from ...pricing import PriceUsageInput, price_usage
    from .deps import ResearchDeps
    from .models import (
        Gap,
        ResearchBrief,
        ResearchPlan,
        SubQuestion,
        SubQuestionFinding,
    )
    from .retain import verified_findings_to_retain
    from .stage import (
        PlanInput,
        SubQuestionInput,
        SynthesizeInput,
        plan_research,
        read_dead_attempt_usage,
        research_subquestion,
        synthesize_brief,
    )
    from .verify import brief_digest, verify_brief_activity

# O2 (be2-owner-gate.md): the heartbeat bound for step activities over 2 minutes.
O2_HEARTBEAT = timedelta(seconds=30)

RESEARCH_PLAN_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=5),
    heartbeat_timeout=O2_HEARTBEAT,  # O2 (T224)
    retry_policy=RetryPolicy(maximum_attempts=3),
)

RESEARCH_SQ_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=20),
    heartbeat_timeout=O2_HEARTBEAT,  # O2 (T224): was 60 s; the nonRetryable pin below is untouched
    retry_policy=RetryPolicy(
        initial_interval=timedelta(seconds=2),
        backoff_coefficient=2.0,
        maximum_interval=timedelta(seconds=60),
        maximum_attempts=6,
        # T4 (sbatch 2026-10-19): DEAD BY DESIGN — kept as belt-and-braces.
        # The sub-question handler (stage.py `_research_subquestion_impl`)
        # catches both types and returns a degraded finding, never
        # re-raising, so this list cannot trigger today. It stays for two
        # reasons: (a) if a future handler refactor narrows that catch, a
        # leaked cap stop would otherwise burn all 6 attempts against a
        # persisted, already-exhausted budget (the exact waste the handler
        # comment warns about); (b) the never-re-recorded replay history
        # research_retain_grounded.json embeds this list in its recorded
        # ScheduleActivity command — removing it changes the command and
        # breaks replay (SG-1 territory). Pinned by
        # tests/research/test_sq_retry_policy.py.
        non_retryable_error_types=["BudgetExceeded", "UsageLimitExceeded"],
    ),
)

RESEARCH_SYNTH_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=10),
    heartbeat_timeout=O2_HEARTBEAT,  # O2 (T224)
    retry_policy=RetryPolicy(maximum_attempts=3),
)

VERIFY_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=1),
    retry_policy=RetryPolicy(maximum_attempts=1),
)

PRICE_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(seconds=30),
    retry_policy=RetryPolicy(maximum_attempts=2),
)

READ_LEDGER_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(minutes=1),
    retry_policy=RetryPolicy(maximum_attempts=2),
)

RESEARCH_LEDGER_PATCH = "017-research-ledger"


def _ledger_v2() -> bool:
    if not workflow.in_workflow():
        return False
    return workflow.patched(RESEARCH_LEDGER_PATCH)


async def _exec_activity(activity_fn: Any, *args: Any, **kwargs: Any) -> Any:
    if workflow.in_workflow():
        return await workflow.execute_activity(activity_fn, *args, **kwargs)
    if asyncio.iscoroutinefunction(activity_fn):
        return await activity_fn(*args)
    return activity_fn(*args)


class ResearchOutcome(ResearchBrief):
    """Result of the research step, carrying the brief plus stage outcome fields."""

    digest: str = ""
    rejection: str | None = None


def _degraded_research_brief(exc: Exception) -> ResearchBrief:
    """Substitute for the research stage's output when model calls fail."""
    return ResearchBrief(
        gaps=[
            Gap(
                sub_question_id="research-stage",
                what_is_missing="the research stage did not complete",
                why_it_matters=f"degraded fallback: {exc}",
            )
        ],
        summary=f"Research stopped early: {exc}",
        confidence=0.0,
    )


def _findings_from_results(subs: list[SubQuestion], results: list) -> list[SubQuestionFinding]:
    """Turn gather(..., return_exceptions=True) output into findings."""
    out: list[SubQuestionFinding] = []
    for sub, result in zip(subs, results, strict=False):
        if isinstance(result, BaseException):
            out.append(SubQuestionFinding(sub_question=sub, failed=True, error=str(result)))
        else:
            out.append(result)
    return out


def _should_refine(round_n: int, cfg: ResearchConfig) -> bool:
    return round_n <= cfg.max_refine_rounds


def _refine_seed(brief: ResearchBrief) -> tuple[list, list]:
    return list(brief.gaps), [c for c in brief.contradictions if c.unresolved]


def _now() -> datetime:
    try:
        return workflow.now()
    except Exception:
        return datetime.now(UTC)


def _workflow_id() -> str:
    try:
        return workflow.info().workflow_id
    except Exception:
        return ""


async def _fold_research_usage(
    ctx: StageContext,
    cfg: PipelineConfig,
    usage: RoleUsage,
    into: RoleUsage,
    *,
    calls: int = 1,
) -> None:
    """Fold usage from activity returns into stage spend."""
    if not (usage.input_tokens or usage.output_tokens):
        return
    usd: float | None = None
    try:
        usd = await _exec_activity(
            price_usage,
            PriceUsageInput(
                model=usage.model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                cache_write_tokens=usage.cache_write_tokens,
            ),
            **pools.on_class(PRICE_ACT, price_usage),
        )
    except Exception:
        usd = None
    into.calls += calls
    into.input_tokens += usage.input_tokens
    into.output_tokens += usage.output_tokens
    into.cache_read_tokens += usage.cache_read_tokens
    into.cache_write_tokens += usage.cache_write_tokens
    if usd is not None:
        into.cost_usd = (into.cost_usd or 0.0) + usd

    if hasattr(ctx, "emit") and callable(ctx.emit):
        emit_kwargs: dict[str, str] = {
            "stage": "research",
            "role": "research",
            "model": usage.model,
            "calls": str(calls),
            "input_tokens": str(usage.input_tokens),
            "output_tokens": str(usage.output_tokens),
            "cache_read_tokens": str(usage.cache_read_tokens),
            "cache_write_tokens": str(usage.cache_write_tokens),
        }
        if usd is not None:
            emit_kwargs["cost_usd"] = str(usd)
        ctx.emit(RunEventKind.MODEL_USAGE, **emit_kwargs)


async def _fold_dead_attempts(
    ctx: StageContext,
    cfg: PipelineConfig,
    run_id: str,
    research_spend: RoleUsage,
) -> None:
    """Fold accumulated dead attempts from disk under 017-research-ledger."""
    if not _ledger_v2():
        return
    dead_usages: list[RoleUsage] = await _exec_activity(
        read_dead_attempt_usage,
        run_id,
        **pools.on_class(READ_LEDGER_ACT, read_dead_attempt_usage),
    )
    for du in dead_usages:
        await _fold_research_usage(ctx, cfg, du, research_spend, calls=du.calls)


async def _fan_out_research(
    ctx: StageContext,
    cfg: PipelineConfig,
    idea: IdeaBrief,
    deps: ResearchDeps,
    spend: RoleUsage,
    id_offset: int = 0,
    guidance: str = "",
    gaps: list | None = None,
    contradictions: list | None = None,
    model: str = "unknown",
) -> list[SubQuestionFinding]:
    """Execute one wave: plan -> N parallel sub-questions."""
    plan: ResearchPlan = await workflow.execute_activity(
        plan_research,
        PlanInput(
            idea_json=idea.model_dump_json(),
            max_sub_questions=cfg.research.max_sub_questions,
            model=model,
            id_offset=id_offset,
            guidance=guidance,
            gaps=gaps or [],
            contradictions=contradictions or [],
        ),
        **pools.on_class(RESEARCH_PLAN_ACT, plan_research),
    )
    await _fold_research_usage(ctx, cfg, plan.usage, spend)

    results = await asyncio.gather(
        *[
            workflow.execute_activity(
                research_subquestion,
                SubQuestionInput(
                    sub_question=sq,
                    deps=deps,
                    model=model,
                    max_requests=cfg.research.max_requests,
                    max_run_cost_usd=cfg.research.max_run_cost_usd,
                ),
                **pools.on_class(RESEARCH_SQ_ACT, research_subquestion),
            )
            for sq in plan.sub_questions
        ],
        return_exceptions=True,
    )

    findings = _findings_from_results(plan.sub_questions, results)
    for f in findings:
        await _fold_research_usage(ctx, cfg, f.usage, spend)
    return findings


async def step(
    ctx: StageContext,
    *,
    cfg: PipelineConfig,
    idea: IdeaBrief,
    memory_watermark: str | None = "",
    research_agent: Any = None,
    research_model: str = "",
    run_id: str | None = None,
) -> ResearchOutcome:
    """Execute the research stage step."""
    ctx.stage("researching", "research")
    _r_started = _now()

    resolved_model: str = research_model
    if not resolved_model:
        role_cfg = cfg.roles.get("research")
        if role_cfg and role_cfg.model:
            resolved_model = role_cfg.model
        else:
            resolved_model = "unknown"
    run_id_val = run_id or _workflow_id()

    research_role = cfg.roles.get("research")
    deps = ResearchDeps(
        run_id=run_id_val,
        provider=(research_role.provider or "fake") if research_role else "fake",
        max_searches=cfg.research.max_searches,
        max_fetches=cfg.research.max_fetches,
        max_cost_usd=cfg.research.max_cost_usd,
        memory_backend=cfg.memory.backend,
        memory_base_url=cfg.memory.base_url,
        memory_bank=cfg.memory.project_bank,
        memory_watermark=memory_watermark,
    )
    research_spend = RoleUsage(role="research", model=resolved_model)

    try:
        findings = await _fan_out_research(
            ctx, cfg, idea, deps, research_spend, model=resolved_model
        )
        if all(f.failed for f in findings):
            brief = _degraded_research_brief(RuntimeError("every sub-question failed"))
        else:
            brief, synth_usage = await workflow.execute_activity(
                synthesize_brief,
                SynthesizeInput(
                    idea_json=idea.model_dump_json(),
                    findings=findings,
                    model=resolved_model,
                ),
                **pools.on_class(RESEARCH_SYNTH_ACT, synthesize_brief),
            )
            await _fold_research_usage(ctx, cfg, synth_usage, research_spend)
    except Exception as exc:
        brief = _degraded_research_brief(exc)
        findings = []

    verified_brief, violations = (
        brief,
        await workflow.execute_activity(
            verify_brief_activity,
            args=[brief, run_id_val],
            **pools.on_class(VERIFY_ACT, verify_brief_activity),
        ),
    )
    if violations:
        ctx.stage("research_failed", "research")
        err = "; ".join(f"{v.kind}: {v.source}: {v.quote[:80]!r}" for v in violations)
        await _fold_dead_attempts(ctx, cfg, run_id_val, research_spend)
        await ctx.record(
            cfg,
            stage_record(
                cfg,
                stage="research",
                role="research",
                started=_r_started,
                ended=_now(),
                quality_score=None,
                judge="error",
                outcome=BenchmarkOutcome.FAIL,
                model=resolved_model,
                spend=research_spend,
                error=f"rejected:research.grounding: {err}",
            ),
        )
        return ResearchOutcome(**brief.model_dump(), digest="")

    brief_digest_val = brief_digest(brief)
    round_n = 1
    while True:
        gate = await ctx.gate("research", cfg.gate_settings(), round=round_n)
        if gate.outcome == GateOutcome.APPROVE:
            break
        if gate.outcome == GateOutcome.REJECT:
            return ResearchOutcome(**brief.model_dump(), digest="", rejection="rejected:research")
        # REVISE
        if not _should_refine(round_n, cfg.research):
            break
        gaps, conflicts = _refine_seed(brief)
        try:
            findings += await _fan_out_research(
                ctx,
                cfg,
                idea,
                deps,
                research_spend,
                id_offset=len(findings),
                guidance=gate.guidance or "",
                gaps=gaps,
                contradictions=conflicts,
                model=resolved_model,
            )
            brief, synth_usage = await workflow.execute_activity(
                synthesize_brief,
                SynthesizeInput(
                    idea_json=idea.model_dump_json(),
                    findings=findings,
                    model=resolved_model,
                ),
                **pools.on_class(RESEARCH_SYNTH_ACT, synthesize_brief),
            )
            await _fold_research_usage(ctx, cfg, synth_usage, research_spend)
        except Exception:
            break
        verified_brief, violations = (
            brief,
            await workflow.execute_activity(
                verify_brief_activity,
                args=[brief, run_id_val],
                **pools.on_class(VERIFY_ACT, verify_brief_activity),
            ),
        )
        if violations:
            ctx.stage("research_failed", "research")
            brief_digest_val = ""
            break
        brief_digest_val = brief_digest(brief)
        round_n += 1

    await _fold_dead_attempts(ctx, cfg, run_id_val, research_spend)

    if brief_digest_val:
        for item in verified_findings_to_retain(
            verified_brief, violations, bank=cfg.memory.project_bank
        ):
            await ctx.retain(cfg, item.kind, item.bank, item.text, item.metadata)
        _r_quality = await ctx.judge(
            cfg,
            brief.model_dump_json(),
            "research",
            author_model=resolved_model,
        )
        await ctx.record(
            cfg,
            stage_record(
                cfg,
                stage="research",
                role="research",
                started=_r_started,
                ended=_now(),
                quality_score=_r_quality.score,
                judge=_r_quality.judge,
                error=(_r_quality.detail if _r_quality.judge == "error" else None),
                outcome=BenchmarkOutcome.PASS,
                model=resolved_model,
                spend=research_spend,
            ),
        )
    else:
        await ctx.record(
            cfg,
            stage_record(
                cfg,
                stage="research",
                role="research",
                started=_r_started,
                ended=_now(),
                quality_score=None,
                judge="error",
                outcome=BenchmarkOutcome.FAIL,
                model=resolved_model,
                spend=research_spend,
                error="rejected:research.grounding (refine)",
            ),
        )

    return ResearchOutcome(**brief.model_dump(), digest=brief_digest_val)
