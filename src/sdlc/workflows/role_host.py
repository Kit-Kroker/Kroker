"""RoleHost -- model execution, staging, memoization, and budget checks (spec A §3.1).

A mixin, following GateHost (workflows/gates.py:54).

Consumes: ReportHost._track_usage, GateHost._gate via the MRO.
Owns: _budget_threshold, _budget_crossings.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any, TypeVar

from pydantic import BaseModel
from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from .. import pools
    from ..agents.model_ids import forwarded_model
    from ..agents.roles import OUTPUT_RETRIES, PROMPT_SHAS, STAGE_ROLES, resolve_role_model
    from ..calibration.activities import VerdictInput, calibration_verdict
    from ..calibration.decision import auto_decision_for
    from ..calibration.models import INSUFFICIENT, CalibrationVerdict, LabelSource
    from ..calibration.verdict import bucket_key
    from ..core.models import (
        GateConfig,
        GateDecision,
        GateOutcome,
        GatePolicy,
        PipelineConfig,
        RoleUsage,
    )
    from ..memoization.activities import (
        CacheGetInput,
        CachePutInput,
        cache_get,
        cache_put,
    )
    from ..memoization.cache import content_key
    from ..observability.sub_run_usage import harvest_reports
    from ..observability.usage import add_spend
    from ..pending import GateContext
    from ..pricing import PriceUsageInput, price_usage
    from ..validators.verdicts import GATE_PROVIDERS
    from .memory_host import MEM_ACT

# E-33: pricing is a deterministic local table lookup — retrying cannot
# change the outcome (VERIFY_ACT rationale); the caller treats failure as
# "price unknown", so 1 attempt, short timeout.
PRICE_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(seconds=30), retry_policy=RetryPolicy(maximum_attempts=1)
)

# C7: a calibration read that cannot answer must not fail the stage. Three
# attempts, then the caller degrades to INSUFFICIENT and the human waits.
CALIB_ACT = workflow.ActivityConfig(
    start_to_close_timeout=timedelta(seconds=30), retry_policy=RetryPolicy(maximum_attempts=3)
)

StageT = TypeVar("StageT", bound=BaseModel)


class _BudgetRejected(Exception):
    """Raised at a budget-gate reject; caught in run() so the terminal
    outcome is the ordinary string "rejected:budget" and retro still runs."""


def _spec_summary(artifact: object) -> str:
    """Best-effort one-field summary of a proposer artifact for gate render.
    ClarifiedRequirements has `summary`; ArchitectureSpec has `overview`;
    fall back to the type name so the field is never empty."""
    return (
        getattr(artifact, "summary", None)
        or getattr(artifact, "overview", None)
        or type(artifact).__name__
    )


class RoleHost:
    """Mixin. Subclasses must call super().__init__()."""

    def __init__(self) -> None:
        super().__init__()
        self._budget_threshold: float = 0.0
        self._budget_crossings: int = 0

    async def _cached_stage(
        self,
        cfg: PipelineConfig,
        stage: str,
        input_json: str,
        output_type: type[StageT],
        run_fn: Callable[[], Awaitable[StageT]],
        *,
        prompt_digest: str = "",
        recall_ref: str = "",
    ) -> tuple[StageT, bool]:
        """Skips `run_fn()` (a no-arg async callable invoking the proposer
        agent) when an identical (stage, input, prompt, model,
        upstream-recall) combination was already computed — the ADR-5
        dev-loop cache. Returns (output, was_cache_hit).

        The stage's model is resolved per-run (resolve_role_model): a per-role
        override MUST move the key, or a stale result computed by a different
        model would be served.

        021 FR-010: the fifth slot is the run's memory watermark joined —
        never replaced — with the stage's recall snapshot hash
        (`recall_ref`): a changed recall answer is an explicit, hashed input
        change instead of a silent stale hit under one watermark. The "|"
        join is escaped in both halves so a free-form watermark cannot forge
        another (wm, ref) pair's slot. An empty `recall_ref` (memory off, or
        a snapshot without one) keeps the pre-021 key byte-for-byte (FR-007)."""
        if not cfg.memoization_enabled:
            return await run_fn(), False
        resolved = resolve_role_model(cfg, stage)
        # 004 T029 (FR-003/E3, D6): entries written pre-004 under an override
        # key were produced by the REGISTRY model — a narrow salt in the model
        # slot makes them unreachable without touching any no-override key.
        # content_key's five positional arguments are unchanged.
        fwd = forwarded_model(cfg, STAGE_ROLES[stage])
        wm = getattr(self, "_memory_watermark", None) or "none"
        if recall_ref:
            # A backend watermark is a free-form string, so the "|" join is
            # escaped in both halves: ("5|x", "y") and ("5", "x|y") must never
            # forge the same slot. Separator-free inputs (every real watermark
            # and every hex snapshot hash) encode exactly as "wm|ref".
            slot = f"{wm.replace('|', '||')}|{recall_ref.replace('|', '||')}"
        else:
            # Memory off (or a snapshot without a hash): the slot is the
            # watermark VERBATIM — pre-021 keys stay byte-identical (FR-007).
            slot = wm
        key = content_key(
            stage,
            input_json,
            PROMPT_SHAS[stage] + prompt_digest,
            f"fwd1:{resolved}" if fwd is not None else resolved,
            slot,
        )
        cached = await workflow.execute_activity(
            cache_get, CacheGetInput(key=key), **pools.on_light(MEM_ACT, cfg.light_queue)
        )
        if cached is not None:
            return output_type.model_validate_json(cached), True
        result = await run_fn()
        await workflow.execute_activity(
            cache_put,
            CachePutInput(key=key, payload_json=result.model_dump_json()),
            **pools.on_light(MEM_ACT, cfg.light_queue),
        )
        return result, False

    async def _price(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cache_read_tokens: int,
        cache_write_tokens: int,
    ) -> float | None:
        """Price one model's usage in an activity (replay-safe). Failure of
        ANY kind degrades to None; it must never fail the caller."""
        light_q = getattr(getattr(self, "_cfg", None), "light_queue", None)
        try:
            return await workflow.execute_activity(
                price_usage,
                PriceUsageInput(
                    model=model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    cache_read_tokens=cache_read_tokens,
                    cache_write_tokens=cache_write_tokens,
                ),
                **pools.on_light(PRICE_ACT, light_q),
            )
        except Exception:
            return None

    async def _run_role(
        self,
        cfg: PipelineConfig,
        role: str,
        model: str,
        agent: Any,
        *args: Any,
        into: RoleUsage | None = None,
        **kwargs: Any,
    ) -> Any:
        """E-33 single model-egress point (folds E-19): run a proposer
        agent, capture its usage, price it (replay-safe: in an activity),
        accumulate per role. Returns the AgentRunResult — callers keep
        taking .output. Pricing failure of ANY kind degrades to usd=None;
        it must never fail the stage.

        004 T029 (FR-001/FR-002): when forwarded_model(cfg, role) is not
        None the call is made as agent.run(*args, model=<forwarded>,
        **kwargs) — the override reaches the model that serves it. The
        caller's `model` label must agree with what is forwarded under an
        override; a disagreeing label fails the call non-retryably before
        any model request rather than record a label the model never had.
        No-override and override-equals-registry calls are made exactly as
        before (E1), so no-override replays are byte-identical.

        architect-research-surface (D4): after the role's own accounting,
        the run's messages are harvested for sub-run usage reports (a tool
        that ran a model inside its own activity hands the usage back as
        tool-return metadata). Each report is tracked under role `research`
        with into=None; the reports are priced ONCE per distinct answering
        model and the summed spend is folded into the caller's bag with
        add_spend — never merge_usage, never _track_usage(into=into), so
        the bag keeps its label and its own call count. A run with no
        report schedules nothing here, which is why this needs no
        workflow.patched marker.

        FR-202 (VR-3): the role's configured validated-output retry
        budget is forwarded here too, only when set -- a role at the
        default (1) carries no retries kwarg at all, so its call is
        byte-identical to one that never knew about the knob (the 004 D7a
        only-when-set precedent). setdefault: an explicit caller value
        wins. Construction stays at pydantic-ai's default everywhere;
        the registry, not the agent.py, is the single source of the
        budget."""
        n = OUTPUT_RETRIES.get(role, 1)
        if n != 1:
            kwargs.setdefault("retries", {"output": n})
        fwd = forwarded_model(cfg, role)
        if fwd is None:
            result = await agent.run(*args, **kwargs)
        elif fwd == model:
            result = await agent.run(*args, model=fwd, **kwargs)
        else:
            raise ApplicationError(
                f"role '{role}' is forwarded to model '{fwd}' for this run, "
                f"but the call site labelled it '{model}' — the label, the "
                f"priced model and the serving model must agree "
                f"(FR-002; the call was NOT made)",
                non_retryable=True,
            )
        u = result.usage
        usd: float | None = None
        if u.input_tokens or u.output_tokens:
            usd = await self._price(
                model,
                u.input_tokens or 0,
                u.output_tokens or 0,
                u.cache_read_tokens or 0,
                u.cache_write_tokens or 0,
            )
        self._track_usage(  # type: ignore[attr-defined]
            role=role,
            model=model,
            input_tokens=u.input_tokens or 0,
            output_tokens=u.output_tokens or 0,
            cache_read_tokens=u.cache_read_tokens or 0,
            cache_write_tokens=u.cache_write_tokens or 0,
            cost_usd=usd,
            into=into,
        )
        reports = harvest_reports(result)
        if reports:
            # Batch pricing (D4/AM3): group by answering model in
            # first-seen order, sum the counts, price each batch once.
            sums: dict[str, dict[str, int]] = {}
            order: list[str] = []
            for report in reports:
                if report.model not in sums:
                    sums[report.model] = {
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "cache_read_tokens": 0,
                        "cache_write_tokens": 0,
                    }
                    order.append(report.model)
                bucket = sums[report.model]
                bucket["input_tokens"] += report.input_tokens
                bucket["output_tokens"] += report.output_tokens
                bucket["cache_read_tokens"] += report.cache_read_tokens
                bucket["cache_write_tokens"] += report.cache_write_tokens
            batch_usd: dict[str, float | None] = {}
            for batch_model in order:
                batch_usd[batch_model] = await self._price(batch_model, **sums[batch_model])
            # Per-report accounting in message order: the first report of a
            # model carries the batch's dollars, later same-model reports
            # carry 0.0, and every report of an unpriced batch carries None.
            priced_once: set[str] = set()
            for report in reports:
                if batch_usd[report.model] is None:
                    share: float | None = None
                elif report.model in priced_once:
                    share = 0.0
                else:
                    share = batch_usd[report.model]
                    priced_once.add(report.model)
                self._track_usage(  # type: ignore[attr-defined]
                    role="research",
                    model=report.model,
                    input_tokens=report.input_tokens,
                    output_tokens=report.output_tokens,
                    cache_read_tokens=report.cache_read_tokens,
                    cache_write_tokens=report.cache_write_tokens,
                    cost_usd=share,
                    into=None,
                )
            if into is not None:
                for batch_model in order:
                    add_spend(into, **sums[batch_model], cost_usd=batch_usd[batch_model])
        return result

    async def _check_budget(self, cfg: PipelineConfig) -> None:
        """E-33/FR-701 run-budget enforcement. Called at SERIAL points only
        (stage boundaries + the task loop after merges) — never inside a
        wave-mode gather, so gate rounds cannot race. Approve grants one
        more increment; the while-loop re-gates a spend that jumped
        multiple increments at once."""
        if cfg.run_budget_usd <= 0:
            return
        role_usage = getattr(self, "_role_usage", {})
        total = sum(u.cost_usd or 0.0 for u in role_usage.values())
        while total >= self._budget_threshold:
            self._budget_crossings += 1
            rows = "\n".join(
                f"  {u.role} ({u.model}): ${u.cost_usd:.4f}"
                for u in role_usage.values()
                if u.cost_usd is not None
            )
            decision = await self._gate(  # type: ignore[attr-defined]
                "budget",
                cfg.gate_settings(),
                round=self._budget_crossings,
                context=GateContext(
                    spec_summary=(
                        f"Run cost ${total:.4f} >= budget ${self._budget_threshold:.2f}\n{rows}"
                    )
                ),
                default_policy=GatePolicy.HARD,
            )
            if decision.outcome is not GateOutcome.APPROVE:
                # REVISE has nothing to revise here — any non-approve
                # terminates (spec §5).
                raise _BudgetRejected()
            self._budget_threshold += cfg.run_budget_usd

    async def _calibration_verdict(
        self, cfg: PipelineConfig, gate: str, author_model: str
    ) -> CalibrationVerdict:
        """C7. A lookup that cannot answer is INSUFFICIENT, not an exception:
        the gate then waits for a human, which is the same fail-safe direction
        as a None confidence. A storage outage must not fail the run."""
        source = (
            LabelSource.BENCHMARK
            if cfg.benchmark.case_id is not None
            else LabelSource.PRODUCTION_PROXY
        )
        try:
            return await workflow.execute_activity(
                calibration_verdict,
                VerdictInput(gate=gate, bucket_key=bucket_key(author_model, source)),
                **pools.on_light(CALIB_ACT, cfg.light_queue),
            )
        except Exception:
            return INSUFFICIENT

    # no graph node calls this; kept per 020 FR-006; see
    # .workspace/tasks/2026-11-08-revisable-stage-deletion.md
    async def _revisable_stage(
        self,
        name: str,
        cfg: PipelineConfig,
        run_fn: Callable[[str | None], Awaitable[StageT]],
        *,
        author_model: str = "",
    ) -> tuple[StageT, GateDecision]:
        """Run a proposer stage, gate it, and on REVISE re-run with the
        human's guidance at round+1, up to cfg.max_gate_rounds. Past that,
        escalate to a final human gate (the configured policy still applies,
        but no auto_decision is passed, so SOFT also waits) (FR-301).
        C7: even inside the loop, SOFT auto-approval additionally requires a
        `calibrated` verdict for this gate's (gate, author_model) bucket —
        confidence alone no longer ends the review.
        `run_fn(guidance: str | None)` must re-execute the producer with the
        guidance injected."""
        guidance: str | None = None
        for round in range(1, cfg.max_gate_rounds + 1):
            artifact = await run_fn(guidance)
            confidence = getattr(artifact, "confidence", None)
            # SG-4: HARD, OFF and None-confidence rounds never reach the
            # ledger -- they cannot auto-approve regardless, so a read would
            # buy a dependency on storage for nothing.
            auto = None
            if (
                confidence is not None
                and cfg.gates.get(name, GateConfig()).policy is GatePolicy.SOFT
            ):
                calibration = await self._calibration_verdict(cfg, name, author_model)
                # ADR-24: the deterministic conjunct, the same provider
                # lookup by gate name as the gate node. No requirements
                # reach this legacy path, so coverage runs vacuous --
                # plan_check's no-req-doc semantics.
                verdict = GATE_PROVIDERS[name](artifact, None)
                auto = auto_decision_for(name, cfg, confidence, calibration, verdict)
            decision = await self._gate(  # type: ignore[attr-defined]
                name,
                cfg.gate_settings(),
                auto_decision=auto,
                round=round,
                context=GateContext(spec_summary=_spec_summary(artifact)),
                confidence=confidence,
                author_model=author_model,
            )
            if decision.outcome is not GateOutcome.REVISE:
                return artifact, decision
            guidance = decision.guidance or decision.comments
        # Exhausted: one final HARD gate decides accept-anyway vs abandon.
        artifact = await run_fn(guidance)
        decision = await self._gate(  # type: ignore[attr-defined]
            name,
            cfg.gate_settings(),
            round=cfg.max_gate_rounds + 1,
            context=GateContext(spec_summary=_spec_summary(artifact)),
            author_model=author_model,
        )
        return artifact, decision
