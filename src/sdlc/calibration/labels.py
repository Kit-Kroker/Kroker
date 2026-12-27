"""C7: realized-outcome labels (ruling OQ9).

Pure. Both labels are "1 - badness" on [0, 1], the same scale the proposer's
self-reported confidence uses -- the agreement statistic compares them
directly, so they must not live on different scales.

None means UNLABELLABLE, and an unlabellable gate decision produces no sample
at all. It never degrades to a default like 1.0, which would silently vote
"that went fine" for a run that measured nothing. The one label that is not
measured is a person's refusal (0.0, since 028): a person stopped the
artifact, and that is the outcome.
"""

from __future__ import annotations

from ..core.models import RunSummary
from ..stages.plan.models import PlanDrift
from .models import CalibrationSample, LabelSource
from .verdict import bucket_key


def unhinted_ratio(drift: PlanDrift) -> float:
    """Ruling OQ9(1): the continuous quantity, not merge's binary per-task
    threshold flag (merge/step.py:87-95). Continuous so the label can
    discriminate instead of collapsing into two clusters."""
    if drift.files_touched <= 0:
        return 0.0
    return min(len(drift.touched_unhinted) / drift.files_touched, 1.0)


def plan_drift_label(ratios: list[float]) -> float | None:
    """Mean-aggregated across the run's measured tasks, inverted, clamped."""
    if not ratios:
        return None
    mean = sum(ratios) / len(ratios)
    return max(0.0, min(1.0, 1.0 - mean))


def fix_attempt_label(attempts: list[int], max_fix_attempts: int) -> float | None:
    """Ruling OQ9(2): capped at cfg.max_fix_attempts, mean-aggregated per run.
    Project-relative baselining is deliberately deferred rather than adding a
    second undefined normalization now."""
    if not attempts or max_fix_attempts <= 0:
        return None
    mean = sum(min(a, max_fix_attempts) / max_fix_attempts for a in attempts) / len(attempts)
    return max(0.0, min(1.0, 1.0 - mean))


# --- run-level labelling ---------------------------------------------------

# Ruling OQ2: `merge` is deliberately absent. It has no attributable
# post-merge outcome signal (spec 3), so a merge auto-approve produces no
# sample, its bucket never reaches the floor, and its SOFT auto-approve
# therefore never fires. That is a consequence of the data, not a branch on
# the gate name -- do not add one.
_DRIFT_GATES = frozenset({"plan"})
_FIX_ATTEMPT_GATES = frozenset({"architecture"})

# Ruling OQ9's population is the run's TASKS, not every stage row. Task
# attempts are recorded under stage="code" (code/step.py:752-772), which is
# also the only stage that carries plan_drift. Every OTHER stage emits a row
# with fix_attempts=0 (intake, clarify, architecture, plan, review, qa,
# merge, deploy), so aggregating across all of them drags a disastrous run
# up toward "mostly fine": five tasks each exhausting max_fix_attempts=2,
# plus six zero rows, would label 0.625 instead of 0.0. That dilution is the
# vacuity direction OQ9's pinning exists to prevent, so the population is
# filtered rather than assumed. Each ATTEMPT emits its own row, so the mean
# is over attempts -- which is the intended reading: the label measures what
# the fix loop cost, not how many distinct tasks entered it.
_TASK_STAGE = "code"

# Spec 3 names the cross-family LLM rubric score "the strongest available
# quality signal", and ruling OQ1 prefers it when benchmarking. It is not
# the only thing QualityScore carries: the code stage records a CONTRACT
# score of 1.0/0.0 (code/step.py:760-761) and merge does likewise. Those are
# pass/fail bookkeeping, not a rubric judgment, and must never displace a
# proxy label while wearing the judge's name.
_LLM_JUDGE = "llm_judge"


def _judge_label(summary: RunSummary, gate: str) -> float | None:
    """Spec 4.2.1: the judge score FOR THIS STAGE -- not a run-wide blend, in
    which the architect's score would help authorize the plan gate and vice
    versa. The two proposer stages record under their own gate's name
    (architecture/step.py:200, plan/step.py:121), so the gate name IS the
    stage key and no mapping table is needed."""
    scores = [
        s.quality_score
        for s in summary.stages
        if s.stage == gate and s.quality_score is not None and s.quality_judge == _LLM_JUDGE
    ]
    if not scores:
        return None
    return max(0.0, min(1.0, sum(scores) / len(scores)))


# 028 (data-model "Scoring rule", row 1): the gate policies whose decisions
# are scored. A HARD gate gathers evidence before the switch to SOFT (FR-004)
# and still always asks: the policy never decides one (row 5).
_SCORED_POLICIES = frozenset({"soft", "hard"})
_SOFT = "soft"

# Row 4: nobody judged the artifact. "?" is the placeholder for a missing
# value on a damaged or pre-FR-304 record.
_NOT_A_DECISION = frozenset({"timeout", "?"})

_POLICY = "policy"


def calibration_samples_for(
    summary: RunSummary, *, max_fix_attempts: int, benchmarking: bool
) -> list[CalibrationSample]:
    """Pure. Every gate decision this run made on a self-reported confidence,
    scored against what the rest of the run then did -- whoever decided it,
    and on SOFT and HARD gates alike (028 FR-001, FR-004).

    The first matching row of the scoring rule wins (data-model.md):
      1. a policy that is neither SOFT nor HARD: none. GatePolicy.OFF
         synthesizes `decided_by == 'policy'` too (gates.py), and an OFF gate
         decided nothing.
      2. no confidence, or no author model: none. Without an author the
         sample would pool into the `_unknown` bucket and let one model earn
         trust for another (ruling OQ4).
      3. no outcome label for the gate: none.
      4. a timeout, or a missing decider: none.
      5. the policy on a HARD gate: none.
      6. the policy, and not an approval: none.
      7. a person did not approve (rejected or sent back): outcome 0.0
         (FR-003). A judge score never replaces it.
      8. approved, and the outcome was measured: the C7 label, the judge
         score in preference to the proxy when benchmarking.
      9. approved, and nothing was measured: none.
    Who approved does not change the label of an approval: the run continues
    with the same artifact, so its outcome is measured the same way (FR-002).
    """
    source = LabelSource.BENCHMARK if benchmarking else LabelSource.PRODUCTION_PROXY
    tasks = [s for s in summary.stages if s.stage == _TASK_STAGE]
    drift = plan_drift_label([s.plan_drift for s in tasks if s.plan_drift is not None])
    fixes = fix_attempt_label([s.fix_attempts for s in tasks], max_fix_attempts)

    out: list[CalibrationSample] = []
    for g in summary.gates:
        if g.policy not in _SCORED_POLICIES:
            continue
        if g.confidence is None or not g.author_model:
            continue
        if g.gate not in _DRIFT_GATES and g.gate not in _FIX_ATTEMPT_GATES:
            continue
        if g.decided_by in _NOT_A_DECISION:
            continue
        if g.decided_by == _POLICY and g.policy != _SOFT:
            # Row 5: HARD always asks, so a policy decision on a HARD gate is
            # not an approval anyone relied on.
            continue
        if g.decided_by == _POLICY and not g.approved:
            continue
        label: float | None
        if not g.approved:
            # Row 7: a person stopped the artifact. That is a judgement, and
            # it is recorded as one: confidence stated, nothing delivered.
            # The label check above comes first, so a gate with no outcome
            # label can never be sampled, refused or not. A judge score
            # never replaces the 0.0.
            label = 0.0
        else:
            # Per-gate, not hoisted: the judge label is attributed to the
            # stage that earned it.
            judged = _judge_label(summary, g.gate) if benchmarking else None
            if g.gate in _DRIFT_GATES:
                label = judged if judged is not None else drift
            else:
                label = judged if judged is not None else fixes
        if label is None:
            continue
        out.append(
            CalibrationSample(
                gate=g.gate,
                bucket_key=bucket_key(g.author_model, source),
                confidence=g.confidence,
                outcome_label=label,
                run_id=summary.run_id,
            )
        )
    return out
