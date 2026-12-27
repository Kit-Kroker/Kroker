"""C7: realized-outcome labels (ruling OQ9).

The label is the quantity the whole verdict is a function of, so each formula
is pinned exactly rather than described. Both labels are "1 - badness", so a
clean run labels near 1.0 and a bad one near 0.0, on the same [0, 1] scale the
self-reported confidence uses.
"""

import pytest

from sdlc.calibration.labels import fix_attempt_label, plan_drift_label, unhinted_ratio
from sdlc.stages.plan.models import PlanDrift


def _drift(hinted: int, touched: int, unhinted: list[str]) -> PlanDrift:
    return PlanDrift(
        files_hinted=hinted,
        files_touched=touched,
        hinted_untouched=[],
        touched_unhinted=unhinted,
    )


def test_unhinted_ratio_is_touched_unhinted_over_files_touched():
    """Ruling OQ9(1): the CONTINUOUS ratio, not merge's binary threshold flag."""
    assert unhinted_ratio(_drift(4, 4, ["a.py", "b.py"])) == 0.5


def test_unhinted_ratio_of_a_perfectly_hinted_task_is_zero():
    assert unhinted_ratio(_drift(3, 3, [])) == 0.0


def test_unhinted_ratio_guards_zero_files_touched():
    """compute_plan_drift never emits files_touched=0 (plan/models.py:52-54
    returns None first), but the ratio must not be the one place a future
    caller discovers that by ZeroDivisionError."""
    assert unhinted_ratio(_drift(2, 0, [])) == 0.0


def test_plan_drift_label_inverts_the_mean_ratio():
    assert plan_drift_label([0.0, 0.5]) == 0.75


def test_plan_drift_label_clamps_to_zero():
    """touched_unhinted can exceed files_touched only if a caller builds an
    inconsistent PlanDrift, but the label's contract is [0, 1] regardless."""
    assert plan_drift_label([1.5]) == 0.0


def test_plan_drift_label_of_no_measured_tasks_is_none():
    """None means UNLABELLABLE, which means no sample -- not a 1.0 that would
    silently vote 'the plan was perfect' for a run that measured nothing."""
    assert plan_drift_label([]) is None


def test_fix_attempt_label_is_one_minus_the_capped_mean():
    """max_fix_attempts=2: one stage took 0 attempts, one took 2 (capped).
    mean(0/2, 2/2) = 0.5 -> label 0.5."""
    assert fix_attempt_label([0, 2], max_fix_attempts=2) == 0.5


def test_fix_attempt_label_caps_runaway_attempts():
    assert fix_attempt_label([99], max_fix_attempts=2) == 0.0


def test_fix_attempt_label_of_a_clean_run_is_one():
    assert fix_attempt_label([0, 0, 0], max_fix_attempts=2) == 1.0


def test_fix_attempt_label_of_no_stages_is_none():
    assert fix_attempt_label([], max_fix_attempts=2) is None


def test_fix_attempt_label_guards_a_zero_cap():
    """cfg.max_fix_attempts is 2 by default (core/models.py:362) but is
    operator-settable; 0 must not divide."""
    assert fix_attempt_label([0], max_fix_attempts=0) is None


# --- calibration_samples_for (Task 4) -------------------------------------

from sdlc.calibration.labels import calibration_samples_for
from sdlc.calibration.models import LabelSource
from sdlc.calibration.verdict import bucket_key
from sdlc.core.models import GateOutcome, GateOutcomeSummary, RunSummary, StageOutcome

_T = "2026-09-10T12:00:00+00:00"


def _summary(gates, stages=()) -> RunSummary:
    return RunSummary(
        run_id="r1",
        mode="greenfield",
        outcome="deployed:x",
        terminal_stage="merge",
        started_at=_T,
        ended_at=_T,
        duration_s=1.0,
        stages=list(stages),
        gates=list(gates),
    )


def _auto(gate: str, conf: float, model: str = "m/x") -> GateOutcomeSummary:
    return GateOutcomeSummary(
        gate=gate,
        round=1,
        policy="soft",
        decided_by="policy",
        approved=True,
        confidence=conf,
        author_model=model,
    )


def _stage(stage: str, role: str, **kw) -> StageOutcome:
    return StageOutcome(stage=stage, role=role, outcome="pass", duration_s=1.0, **kw)


def test_a_soft_auto_approved_plan_gate_yields_a_drift_labelled_sample():
    """Drift is recorded on the task rows (code/step.py:769), not on the plan
    stage's own row."""
    s = _summary([_auto("plan", 0.9)], [_stage("code", "dev", plan_drift=0.25)])
    samples = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert len(samples) == 1
    assert samples[0].gate == "plan"
    assert samples[0].confidence == 0.9
    assert samples[0].outcome_label == 0.75
    assert samples[0].bucket_key == bucket_key("m/x", LabelSource.PRODUCTION_PROXY)


def test_an_architecture_gate_is_labelled_from_fix_attempts():
    s = _summary([_auto("architecture", 0.8)], [_stage("code", "dev", fix_attempts=1)])
    samples = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert len(samples) == 1
    assert samples[0].outcome_label == 0.5


def test_zero_attempt_non_task_rows_cannot_dilute_the_label():
    """The population is the run's TASKS. Every other stage emits a row with
    fix_attempts=0, so aggregating over all rows would drag a run in which
    every task exhausted its budget up toward 'mostly fine' -- rebuilding
    audit row 8's hole by dilution rather than by omission."""
    s = _summary(
        [_auto("architecture", 0.9)],
        [
            _stage("code", "dev", fix_attempts=2),
            _stage("intake", "intake"),
            _stage("clarify", "clarify"),
            _stage("architecture", "architect"),
            _stage("plan", "planner"),
            _stage("qa", "qa"),
        ],
    )
    samples = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert samples[0].outcome_label == 0.0


def test_benchmarking_prefers_the_judge_score_and_tags_the_source():
    """Ruling OQ1 + OQ6: the stronger label wins, and lands in its own bucket."""
    s = _summary(
        [_auto("plan", 0.9)],
        [
            _stage("plan", "planner", quality_score=0.85, quality_judge="llm_judge"),
            _stage("code", "dev", plan_drift=0.9),
        ],
    )
    samples = calibration_samples_for(s, max_fix_attempts=2, benchmarking=True)
    assert samples[0].outcome_label == 0.85
    assert samples[0].bucket_key == bucket_key("m/x", LabelSource.BENCHMARK)


def test_the_judge_label_is_attributed_to_its_own_stage():
    """Spec 4.2.1: the judge score FOR THIS STAGE. A run-wide blend would let
    the planner's rubric score help authorize the architecture gate, and the
    architect's help authorize the plan gate -- each gate would be graded
    partly on work it did not produce."""
    s = _summary(
        [_auto("architecture", 0.9)],
        [
            _stage("plan", "planner", quality_score=0.95, quality_judge="llm_judge"),
            _stage("code", "dev", fix_attempts=2),
        ],
    )
    samples = calibration_samples_for(s, max_fix_attempts=2, benchmarking=True)
    assert samples[0].outcome_label == 0.0, (
        "the architecture gate has no judge score of its own, so it must fall "
        "back to the proxy -- not borrow the plan stage's score"
    )


def test_a_contract_score_never_displaces_the_proxy_label():
    """QualityScore also carries CONTRACT pass/fail bookkeeping -- the code
    stage records 1.0/0.0 (code/step.py:760-761). That is not the rubric
    judgment spec 3 calls the strongest signal, and it must not stand in for
    one: a green run would otherwise label 1.0 on every benchmark run
    regardless of what the rubric thought."""
    s = _summary(
        [_auto("plan", 0.9)],
        [
            _stage("plan", "planner", quality_score=1.0, quality_judge="contract"),
            _stage("code", "dev", plan_drift=0.25),
        ],
    )
    samples = calibration_samples_for(s, max_fix_attempts=2, benchmarking=True)
    assert samples[0].outcome_label == 0.75


def _decided(
    gate: str,
    decided_by: str,
    *,
    policy: str = "soft",
    approved: bool = True,
    confidence: float | None = 0.9,
    model: str | None = "m/x",
    round_no: int = 1,
    outcome: GateOutcome | None = None,
) -> GateOutcomeSummary:
    """A gate decision as the run summary records it, whoever decided it."""
    return GateOutcomeSummary(
        gate=gate,
        round=round_no,
        policy=policy,
        decided_by=decided_by,
        approved=approved,
        outcome=outcome,
        confidence=confidence,
        author_model=model,
    )


@pytest.mark.parametrize("decided_by", ["human", "maksim"])
def test_a_person_approved_soft_plan_gate_is_labelled_like_a_policy_approval(decided_by):
    """Replaces 'a human-decided gate is not a sample'. FR-001 and FR-002: a
    person's approval of a SOFT gate is a sample, and the same run outcome gets
    the same label whoever approved the gate. Only the decider differs."""
    tasks = [_stage("code", "dev", plan_drift=0.25)]
    (by_policy,) = calibration_samples_for(
        _summary([_decided("plan", "policy")], tasks), max_fix_attempts=2, benchmarking=False
    )
    (by_person,) = calibration_samples_for(
        _summary([_decided("plan", decided_by)], tasks), max_fix_attempts=2, benchmarking=False
    )
    assert by_person.outcome_label == by_policy.outcome_label == 0.75
    assert by_person.confidence == 0.9
    assert by_person.bucket_key == bucket_key("m/x", LabelSource.PRODUCTION_PROXY)


def test_a_person_approved_gate_without_confidence_is_not_a_sample_but_with_one_is():
    """Row 2: a person-approved gate with no confidence gives no sample. The
    same gate with a confidence does give one, so the confidence is the only
    thing that differs between the two halves."""
    tasks = [_stage("code", "dev", plan_drift=0.25)]
    no_confidence = _summary([_decided("plan", "human", confidence=None)], tasks)
    assert calibration_samples_for(no_confidence, max_fix_attempts=2, benchmarking=False) == []
    with_confidence = _summary([_decided("plan", "human")], tasks)
    assert (
        len(calibration_samples_for(with_confidence, max_fix_attempts=2, benchmarking=False)) == 1
    )


def test_a_person_approved_architecture_gate_is_labelled_from_fix_attempts():
    """Row 8, architecture: a person's approval takes the same fix-attempt label
    as the policy's, not a label of its own."""
    s = _summary(
        [_decided("architecture", "human", confidence=0.8)],
        [_stage("code", "dev", fix_attempts=1)],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert sample.gate == "architecture"
    assert sample.outcome_label == 0.5


def test_a_person_approved_gate_prefers_the_judge_score_when_benchmarking():
    """Row 8 under benchmarking: the judge score for this stage still wins over
    the proxy, and the sample lands in the benchmark bucket, as it does for a
    policy approval."""
    s = _summary(
        [_decided("plan", "human")],
        [
            _stage("plan", "planner", quality_score=0.85, quality_judge="llm_judge"),
            _stage("code", "dev", plan_drift=0.9),
        ],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=True)
    assert sample.outcome_label == 0.85
    assert sample.bucket_key == bucket_key("m/x", LabelSource.BENCHMARK)


def test_a_reviewer_name_counts_as_a_person_for_the_label():
    """Row 8 with a reviewer name as the decider. R6: any decider except
    policy, timeout and '?' is a person, so the gate takes its label as a
    person's approval does."""
    s = _summary(
        [_decided("architecture", "maksim", confidence=0.8)],
        [_stage("code", "dev", fix_attempts=1)],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert sample.outcome_label == 0.5


def test_a_person_approved_gate_with_nothing_measured_is_not_a_sample_but_measured_is():
    """Row 9: nothing measured gives no sample, for a person-approved gate too.
    The same gate with a measured drift (row 8) gives one."""
    unmeasured = _summary([_decided("plan", "human")], [_stage("plan", "planner")])
    assert calibration_samples_for(unmeasured, max_fix_attempts=2, benchmarking=False) == []
    measured = _summary(
        [_decided("plan", "human")],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert len(calibration_samples_for(measured, max_fix_attempts=2, benchmarking=False)) == 1


@pytest.mark.parametrize("decided_by", ["timeout", "?"])
def test_a_timeout_or_missing_decider_is_not_a_sample(decided_by):
    """Row 4, guard: the policy did not decide and no person did, so there is
    no approval to score. Every other input is present, so only the decider
    rules the sample out."""
    s = _summary([_decided("plan", decided_by)], [_stage("code", "dev", plan_drift=0.25)])
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


@pytest.mark.parametrize("approved", [True, False])
def test_a_policy_decision_on_a_hard_gate_is_never_a_sample(approved):
    """Row 5, guard: HARD always asks a person, so a policy decision on one is a
    record of something that did not happen (or an OFF-like synthetic), approved
    or not. It is not evidence about the policy."""
    s = _summary(
        [_decided("plan", "policy", policy="hard", approved=approved)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


# --- HARD gates (FR-004, US4, T013): a person's decision samples like a SOFT one
# RED until T014 accepts HARD in row 1. A HARD gate still always asks; the
# samples are the evidence gathered before the switch to SOFT.


def test_a_person_approved_hard_plan_gate_gives_a_drift_labelled_sample():
    """FR-004 with FR-001: a person's approval of a HARD plan gate is evidence
    about the proposer's confidence, labelled exactly as a SOFT gate is."""
    s = _summary(
        [_decided("plan", "human", policy="hard")],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert sample.gate == "plan"
    assert sample.outcome_label == 0.75
    assert sample.confidence == 0.9


def test_a_person_approved_hard_architecture_gate_is_labelled_from_fix_attempts():
    s = _summary(
        [_decided("architecture", "human", policy="hard", confidence=0.8)],
        [_stage("code", "dev", fix_attempts=1)],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert sample.gate == "architecture"
    assert sample.outcome_label == 0.5


def test_a_person_refused_hard_plan_gate_is_a_zero_sample():
    """FR-004 with FR-003: a person's refusal of a HARD gate is 0.0, as a
    refusal of a SOFT gate is."""
    s = _summary(
        [_decided("plan", "human", policy="hard", approved=False, outcome=GateOutcome.REJECT)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert sample.outcome_label == 0.0


# --- HARD and OFF guards: these stay green after T014 -----------------------


@pytest.mark.parametrize("decided_by", ["policy", "human"])
def test_an_off_gate_gives_nothing_whoever_approved_it(decided_by):
    """OFF gates decide nothing, so no approval by anyone is evidence. Guard."""
    s = _summary(
        [_decided("plan", decided_by, policy="off")],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_a_hard_gate_with_no_confidence_gives_nothing():
    """Row 2, guard on HARD: no confidence, no sample, whoever decided."""
    s = _summary(
        [_decided("plan", "human", policy="hard", confidence=None)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_a_hard_gate_with_no_author_gives_nothing():
    """Row 2, guard on HARD: no author model, no sample."""
    s = _summary(
        [_decided("plan", "human", policy="hard", model=None)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_a_timeout_on_a_hard_gate_gives_nothing():
    """Row 4, guard on HARD: a timeout is not a decision, even when approved."""
    s = _summary(
        [_decided("plan", "timeout", policy="hard", approved=True)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_a_policy_refusal_is_not_a_sample():
    """Row 6, guard: the policy did not approve, so there is no auto-approval to
    score. Green since T009. Row 6 is the policy's own refusal, which is not a
    person's judgement and so gets no 0.0 (row 7 is for people only)."""
    s = _summary(
        [_decided("plan", "policy", approved=False)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


# --- row 7: a person did not approve (FR-003, FR-005, T011) -----------------
# RED until T011: today `if not g.approved: continue` drops every refusal.


def test_a_person_rejected_soft_plan_gate_is_a_zero_sample():
    """FR-003 / row 7: a person's rejection is evidence the confidence was too
    high, so it is recorded as outcome 0.0, with the same confidence and bucket
    an approval would carry."""
    s = _summary(
        [_decided("plan", "human", approved=False, outcome=GateOutcome.REJECT)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert sample.gate == "plan"
    assert sample.outcome_label == 0.0
    assert sample.confidence == 0.9
    assert sample.bucket_key == bucket_key("m/x", LabelSource.PRODUCTION_PROXY)


def test_a_person_sent_back_gives_a_zero_sample():
    """FR-003 / row 7: a send-back (REVISE) refuses the artifact as it stood, so
    it is also 0.0."""
    s = _summary(
        [_decided("plan", "human", approved=False, outcome=GateOutcome.REVISE)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert sample.outcome_label == 0.0


def test_a_send_back_then_an_approval_gives_two_samples_in_round_order():
    """FR-003 with FR-001: each person decision is a sample. Round 1's send-back
    is 0.0; round 2's approval takes the C7 label (the drift label, 0.75 here)."""
    s = _summary(
        [
            _decided("plan", "human", approved=False, outcome=GateOutcome.REVISE, round_no=1),
            _decided("plan", "human", approved=True, outcome=GateOutcome.APPROVE, round_no=2),
        ],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    samples = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert [x.outcome_label for x in samples] == [0.0, 0.75]


def test_a_refusal_is_zero_even_when_a_judge_score_exists():
    """Row 7 under benchmarking: the judge score takes precedence over the proxy
    for an approval, but never replaces the 0.0 of a refusal."""
    s = _summary(
        [_decided("plan", "human", approved=False, outcome=GateOutcome.REJECT)],
        [
            _stage("plan", "planner", quality_score=0.9, quality_judge="llm_judge"),
            _stage("code", "dev", plan_drift=0.25),
        ],
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=True)
    assert sample.outcome_label == 0.0
    assert sample.bucket_key == bucket_key("m/x", LabelSource.BENCHMARK)


def test_a_refused_architecture_gate_is_a_zero_sample_even_with_no_task_run():
    """Row 7 needs no measurement: a refusal is 0.0 whether or not any task ran.
    Only an approval needs an outcome to measure (row 9)."""
    s = _summary(
        [
            _decided(
                "architecture",
                "human",
                approved=False,
                confidence=0.8,
                outcome=GateOutcome.REJECT,
            )
        ]
    )
    (sample,) = calibration_samples_for(s, max_fix_attempts=2, benchmarking=False)
    assert sample.gate == "architecture"
    assert sample.outcome_label == 0.0


# --- row 7 guards: these stay green after T011 ------------------------------


def test_an_approved_architecture_with_no_task_run_is_still_not_a_sample():
    """Row 9, guard: an approval with nothing measured gives none. Row 7 must
    not turn 'nothing measured' into a label for approvals."""
    s = _summary([_decided("architecture", "human", confidence=0.8)])
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


@pytest.mark.parametrize("confidence", [0.9, 0.1])
@pytest.mark.parametrize("gate", ["merge", "task:T-1", "budget", "deploy", "clarify"])
def test_a_refused_gate_without_an_outcome_label_gives_nothing(gate, confidence):
    """Row 3 before row 7, guard: a gate with no outcome label gives no sample
    whatever the refusal, and whatever the confidence. The two confidences are
    made up to show that they do not matter."""
    s = _summary(
        [
            _decided(
                gate,
                "human",
                approved=False,
                confidence=confidence,
                outcome=GateOutcome.REJECT,
            )
        ],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_a_timeout_gives_nothing_even_when_approved():
    """Row 4, guard: a timeout is not a decision by anyone, so it is not evidence
    whatever its approved flag reads."""
    s = _summary(
        [_decided("plan", "timeout", approved=True)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_a_refused_gate_with_no_author_gives_nothing():
    """Row 2, guard: a refusal with no author model has no model to charge it to."""
    s = _summary(
        [_decided("plan", "human", approved=False, model=None, outcome=GateOutcome.REJECT)],
        [_stage("code", "dev", plan_drift=0.25)],
    )
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_an_off_policy_approval_is_not_a_sample():
    """gates.py:195-198 synthesizes decided_by='policy' for OFF gates too. The
    filter must exclude them on purpose, not by accident of having no
    confidence to score."""
    g = GateOutcomeSummary(
        gate="plan",
        round=1,
        policy="off",
        decided_by="policy",
        approved=True,
        confidence=0.9,
        author_model="m/x",
    )
    s = _summary([g], [_stage("code", "dev", plan_drift=0.0)])
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_a_policy_approval_without_confidence_is_not_a_sample():
    g = GateOutcomeSummary(
        gate="plan",
        round=1,
        policy="soft",
        decided_by="policy",
        approved=True,
        confidence=None,
        author_model="m/x",
    )
    s = _summary([g], [_stage("code", "dev", plan_drift=0.0)])
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_the_merge_gate_is_never_labelled():
    """Ruling OQ2. Note the absence of any gate-name branch in the source: a
    merge auto-approve produces no sample because merge has no realized-outcome
    label defined, not because it is named 'merge'."""
    s = _summary([_auto("merge", 0.99)], [_stage("code", "dev", fix_attempts=0)])
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_an_unlabellable_run_yields_nothing():
    """A plan gate with no measured drift anywhere: no sample, rather than a
    1.0 that would vote 'the plan was perfect' on no evidence."""
    s = _summary([_auto("plan", 0.9)], [_stage("plan", "planner")])
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []


def test_a_gate_without_an_author_model_is_not_a_sample():
    """Replaces 'a pre-C7 gate row buckets as unknown and still samples'. FR-009
    and ruling G6: with no author model there is no model whose confidence this
    is, so the sample would land in a bucket that no model owns."""
    s = _summary([_decided("plan", "policy", model=None)], [_stage("code", "dev", plan_drift=0.0)])
    assert calibration_samples_for(s, max_fix_attempts=2, benchmarking=False) == []
