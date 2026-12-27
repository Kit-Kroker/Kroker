"""028 US1 / T006: a cold SOFT gate earns its first automatic approval.

Person-approved gates are scored (labels.calibration_samples_for, rows 2 to 9 of
data-model "Scoring rule"), recorded in the real ledger, read through the verdict
lookup at the 0.80 threshold, and judged by auto_decision_for.

Red now: the rule does not score person-approved gates, and the lookup does not
take min_confidence. Every test here goes through that lookup, so every test
fails on the missing argument before it reaches its assertions.

SC-001: 19 agreeing person-approved plans do not earn trust; the 20th does.
SC-002: the seven R027 runs, from the skeptic's evidence table, with the plan
author restored, yield 14 samples; 4 plan samples and 0 architecture samples
count at 0.80; both buckets read insufficient_data.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sdlc.calibration import activities
from sdlc.calibration.decision import auto_decision_for
from sdlc.calibration.labels import calibration_samples_for
from sdlc.calibration.models import INSUFFICIENT, CalibrationVerdict, LabelSource
from sdlc.calibration.store import CalibrationLedger
from sdlc.calibration.verdict import MIN_SAMPLES, bucket_key
from sdlc.core.models import (
    GateConfig,
    GateOutcome,
    GateOutcomeSummary,
    GatePolicy,
    PipelineConfig,
    RunSummary,
    StageOutcome,
)
from sdlc.validators.verdicts import Verdict
from sdlc.workflows import role_host

THRESHOLD = GateConfig().threshold
PASSING = Verdict(checks_run=True, ok=True)
FAILING = Verdict(checks_run=True, ok=False)
MODEL = "m/x"
R027_MODEL = "zai-coding-plan-glm-5.3"  # the run's model, restored as the plan author
_T = "2026-09-10T12:00:00+00:00"

# skeptic.md, "Evidence table audit": (run, arch conf, arch label, plan conf, plan label).
# The labels are the proxy labels (fix_attempts, plan_drift), at the table's 4 decimals.
R027_RUNS = [
    ("1795129158-432162", 0.72, 0.8889, 0.83, 0.9250),
    ("1795134695-b884e8", 0.72, 0.9000, 0.78, 0.9750),
    ("1795141018-e3bc19", 0.72, 0.6786, 0.74, 0.9099),
    ("1795162442-264986", 0.75, 0.7000, 0.85, 1.0000),
    ("1795173338-8bc4bd", 0.75, 0.6923, 0.82, 0.7028),
    ("1795215107-358791", 0.62, 0.6818, 0.55, 0.6814),
    ("1795227148-689c9e", 0.74, 0.8889, 0.82, 1.0000),
]


def _summary(run_id: str, gates, stages=()) -> RunSummary:
    return RunSummary(
        run_id=run_id,
        mode="greenfield",
        outcome="merged-not-deployed",
        terminal_stage="merge",
        started_at=_T,
        ended_at=_T,
        duration_s=1.0,
        stages=list(stages),
        gates=list(gates),
    )


def _person(
    gate: str, conf: float, model: str = MODEL, *, approved: bool = True, policy: str = "soft"
) -> GateOutcomeSummary:
    """A gate a person decided: decided_by is the person's id, not 'policy'."""
    return GateOutcomeSummary(
        gate=gate,
        round=1,
        policy=policy,
        decided_by="human",
        approved=approved,
        outcome=GateOutcome.APPROVE if approved else GateOutcome.REJECT,
        confidence=conf,
        author_model=model,
    )


def _code(**kw) -> StageOutcome:
    return StageOutcome(stage="code", role="dev", outcome="pass", duration_s=1.0, **kw)


def _plan_run(i: int, conf: float = 0.9, drift: float = 0.1, model: str = MODEL) -> RunSummary:
    """One run whose plan a person approved at `conf`. Its drift of 0.1 labels 0.9,
    so a 0.9 plan agrees with what happened."""
    return _summary(f"run-{i}", [_person("plan", conf, model)], [_code(plan_drift=drift)])


def _cfg(gate: str) -> PipelineConfig:
    return PipelineConfig(gates={gate: GateConfig(policy=GatePolicy.SOFT)})


@pytest.fixture
def ledger_db(tmp_path, monkeypatch):
    path = tmp_path / "board.sqlite3"
    monkeypatch.setattr(activities, "_db_path", lambda: path)
    return path


def _record(db, summaries, *, benchmarking: bool = False) -> None:
    led = CalibrationLedger(db=db)
    try:
        for s in summaries:
            led.append(calibration_samples_for(s, max_fix_attempts=2, benchmarking=benchmarking))
    finally:
        led.close()


async def _lookup(gate: str, bk: str):
    return await activities.calibration_verdict(
        activities.VerdictInput(gate=gate, bucket_key=bk, min_confidence=THRESHOLD)
    )


PROXY_BUCKET = bucket_key(MODEL, LabelSource.PRODUCTION_PROXY)


# --- SC-001: one pipeline from an empty ledger ----------------------------------------------


@pytest.mark.asyncio
async def test_sc001_a_cold_soft_plan_gate_asks_then_earns_its_first_approval(ledger_db):
    # Scenario 1: an empty ledger asks.
    v = await _lookup("plan", PROXY_BUCKET)
    assert auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING) is None

    # Scenario 2: 19 agreeing person-approved plans still ask.
    _record(ledger_db, [_plan_run(i) for i in range(MIN_SAMPLES - 1)])
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("insufficient_data", MIN_SAMPLES - 1)
    assert auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING) is None

    # Scenario 3: the 20th agreeing plan earns the approval, and the decision
    # records the evidence it used.
    _record(ledger_db, [_plan_run(MIN_SAMPLES - 1)])
    v = await _lookup("plan", PROXY_BUCKET)
    decision = auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING)
    assert decision is not None
    assert decision.outcome is GateOutcome.APPROVE
    assert decision.decided_by == "policy"
    assert f"n={MIN_SAMPLES}" in decision.comments


@pytest.fixture
def twenty_recorded(ledger_db):
    _record(ledger_db, [_plan_run(i) for i in range(MIN_SAMPLES)])
    return ledger_db


@pytest.mark.asyncio
async def test_sc001_twenty_samples_still_ask_for_a_plan_below_the_threshold(twenty_recorded):
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("calibrated", MIN_SAMPLES)
    assert auto_decision_for("plan", _cfg("plan"), 0.7, v, PASSING) is None


@pytest.mark.asyncio
async def test_sc001_twenty_samples_still_ask_when_the_deterministic_check_fails(twenty_recorded):
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("calibrated", MIN_SAMPLES)
    assert auto_decision_for("plan", _cfg("plan"), 0.9, v, FAILING) is None


# --- SC-002: the seven R027 runs, plan author restored ---------------------------------------


def _attempts_for(label: float) -> tuple[int, int]:
    """The (tasks, attempt sum) whose fix_attempt_label, capped at 2, rounds to the
    table's figure. fix_attempt_label = 1 - sum(min(a, 2)) / (2 * tasks)."""
    for tasks in range(1, 40):
        for total in range(0, 2 * tasks + 1):
            if round(1 - total / (2 * tasks), 4) == label:
                return tasks, total
    raise AssertionError(f"no attempt count reproduces the label {label}")


def _spread(total: int, tasks: int) -> list[int]:
    """Attempts per task, each capped at 2, summing to `total`."""
    attempts, left = [], total
    for _ in range(tasks):
        a = min(2, left)
        attempts.append(a)
        left -= a
    return attempts


def _r027_run(run, arch_conf, arch_label, plan_conf, plan_label) -> RunSummary:
    tasks, total = _attempts_for(arch_label)
    stages = [_code(fix_attempts=a, plan_drift=1 - plan_label) for a in _spread(total, tasks)]
    gates = [
        _person("architecture", arch_conf, R027_MODEL),
        _person("plan", plan_conf, R027_MODEL),
    ]
    return _summary(run, gates, stages)


R027_SUMMARIES = [_r027_run(*row) for row in R027_RUNS]


@pytest.mark.parametrize(
    ("run", "arch_conf", "arch_label", "plan_conf", "plan_label"),
    R027_RUNS,
    ids=[row[0] for row in R027_RUNS],
)
def test_r027_each_run_yields_the_listed_architecture_and_plan_pairs(
    run, arch_conf, arch_label, plan_conf, plan_label
):
    summary = _r027_run(run, arch_conf, arch_label, plan_conf, plan_label)
    samples = {
        s.gate: s for s in calibration_samples_for(summary, max_fix_attempts=2, benchmarking=True)
    }
    assert set(samples) == {"architecture", "plan"}
    assert (
        samples["architecture"].confidence,
        round(samples["architecture"].outcome_label, 4),
    ) == (
        arch_conf,
        arch_label,
    )
    assert (samples["plan"].confidence, round(samples["plan"].outcome_label, 4)) == (
        plan_conf,
        plan_label,
    )


def test_r027_the_seven_runs_yield_fourteen_samples():
    samples = [
        s
        for summary in R027_SUMMARIES
        for s in calibration_samples_for(summary, max_fix_attempts=2, benchmarking=True)
    ]
    assert len(samples) == 14


@pytest.mark.asyncio
async def test_r027_at_the_threshold_plan_holds_four_and_architecture_none(ledger_db):
    _record(ledger_db, R027_SUMMARIES, benchmarking=True)
    bk = bucket_key(R027_MODEL, LabelSource.BENCHMARK)

    plan = await _lookup("plan", bk)
    assert (plan.verdict, plan.n) == ("insufficient_data", 4)
    architecture = await _lookup("architecture", bk)
    assert (architecture.verdict, architecture.n) == ("insufficient_data", 0)

    # No gate approves automatically at its R027 confidence.
    for _, arch_conf, _, plan_conf, _ in R027_RUNS:
        assert (
            auto_decision_for(
                "architecture", _cfg("architecture"), arch_conf, architecture, PASSING
            )
            is None
        )
        assert auto_decision_for("plan", _cfg("plan"), plan_conf, plan, PASSING) is None


# --- SC-003 / US2: guards. Every bucket named here asks, before and after T011 to T014. ------
#
# Each guard passes today. Each one is non-vacuous because the positive control at the end
# of this section shows the same ledger, lookup and decision path approve when the evidence
# is there. The positive control is the only test here that must approve.

MODEL_A = "m/a"
MODEL_B = "m/b"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("agree", "disagree"),
    [(14, 6), (10, 10), (0, 20)],
    ids=["14-of-20-agree", "10-of-20-agree", "0-of-20-agree"],
)
async def test_sc003_a_disagreeing_bucket_asks(ledger_db, agree, disagree):
    """Fewer than 75% of 20 samples agree, so the bucket reads uncalibrated."""
    runs = [_plan_run(i, drift=0.1) for i in range(agree)] + [
        _plan_run(agree + j, drift=0.5) for j in range(disagree)
    ]
    _record(ledger_db, runs)
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("uncalibrated", MIN_SAMPLES)
    assert auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [0, MIN_SAMPLES - 1], ids=["empty-ledger", "19-agreeing"])
async def test_sc003_a_cold_bucket_asks(ledger_db, count):
    _record(ledger_db, [_plan_run(i) for i in range(count)])
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("insufficient_data", count)
    assert auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING) is None


@pytest.mark.asyncio
async def test_sc003_a_foreign_model_borrows_no_trust(ledger_db):
    """Model A has earned trust at the plan gate. Model B's plan reads B's own bucket."""
    _record(ledger_db, [_plan_run(i, model=MODEL_A) for i in range(MIN_SAMPLES)])
    own = await _lookup("plan", bucket_key(MODEL_A, LabelSource.PRODUCTION_PROXY))
    assert (own.verdict, own.n) == ("calibrated", MIN_SAMPLES)
    borrowed = await _lookup("plan", bucket_key(MODEL_B, LabelSource.PRODUCTION_PROXY))
    assert (borrowed.verdict, borrowed.n) == ("insufficient_data", 0)
    assert auto_decision_for("plan", _cfg("plan"), 0.9, borrowed, PASSING) is None


@pytest.mark.parametrize("approved", [True, False], ids=["approved", "refused"])
def test_sc003_merge_rows_write_no_sample(approved):
    """Merge has no outcome label, so approved and refused merges both give none."""
    run = _summary(
        "merge-run",
        [_person("merge", 0.9, approved=approved)],
        [_code(plan_drift=0.1)],
    )
    assert calibration_samples_for(run, max_fix_attempts=2, benchmarking=False) == []


@pytest.mark.asyncio
async def test_sc003_merge_bucket_asks_after_twenty_approved_merges(ledger_db):
    runs = [
        _summary(f"merge-{i}", [_person("merge", 0.9)], [_code(plan_drift=0.1)])
        for i in range(MIN_SAMPLES)
    ]
    _record(ledger_db, runs)
    v = await _lookup("merge", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("insufficient_data", 0)
    assert auto_decision_for("merge", _cfg("merge"), 0.9, v, PASSING) is None


def test_sc003_a_confident_merge_asks_when_its_deterministic_check_fails():
    """A calibrated merge bucket still asks when the merge check does not pass."""
    calibrated = CalibrationVerdict(verdict="calibrated", n=MIN_SAMPLES, agreement_rate=1.0)
    assert auto_decision_for("merge", _cfg("merge"), 0.9, calibrated, FAILING) is None


@pytest.mark.asyncio
async def test_sc003_an_unreadable_ledger_asks_and_raises_nothing(ledger_db, monkeypatch):
    """The host lookup turns a failed read into INSUFFICIENT, so the gate asks."""
    _record(ledger_db, [_plan_run(i) for i in range(MIN_SAMPLES)])

    async def run_activity(fn, inp, **_opts):
        return await fn(inp)  # the activity itself, in place of Temporal's transport

    monkeypatch.setattr(role_host.workflow, "execute_activity", run_activity)
    host = SimpleNamespace()
    cfg = _cfg("plan")

    readable = await role_host.RoleHost._calibration_verdict(host, cfg, "plan", MODEL)
    assert (readable.verdict, readable.n) == ("calibrated", MIN_SAMPLES)  # the ledger has data

    def unreadable():
        raise OSError("the calibration ledger cannot be read")

    monkeypatch.setattr(activities, "_db_path", unreadable)
    verdict = await role_host.RoleHost._calibration_verdict(host, cfg, "plan", MODEL)
    assert verdict == INSUFFICIENT
    assert auto_decision_for("plan", cfg, 0.9, verdict, PASSING) is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("conf", "approved"),
    [(0.65, True), (0.10, False)],
    ids=["twenty-approvals-at-0.65", "twenty-refusals-at-0.10"],
)
async def test_sc003_low_confidence_evidence_asks(ledger_db, conf, approved):
    """Evidence below the 0.80 bar does not count, whether it agreed or was refused."""
    runs = [
        _summary(
            f"run-{i}",
            [_person("plan", conf, approved=approved)],
            [_code(plan_drift=0.1)],
        )
        for i in range(MIN_SAMPLES)
    ]
    _record(ledger_db, runs)
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("insufficient_data", 0)
    assert auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING) is None


@pytest.mark.asyncio
async def test_positive_control_twenty_agreeing_person_approved_plans_approve(ledger_db):
    """The control: the same path approves once the evidence is there."""
    _record(ledger_db, [_plan_run(i) for i in range(MIN_SAMPLES)])
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("calibrated", MIN_SAMPLES)
    decision = auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING)
    assert decision is not None
    assert decision.outcome is GateOutcome.APPROVE


# --- SC-004 / US3: a bucket returns to calibrated through new decisions alone. Passes now. ----


def _recovering_bucket(db, agreeing: int) -> None:
    """20 person-approved plans that claimed 0.9 and came out at 0.2, then `agreeing` that
    claimed 0.9 and came out at 0.9."""
    _record(db, [_plan_run(i, conf=0.9, drift=0.8) for i in range(MIN_SAMPLES)])
    _record(db, [_plan_run(MIN_SAMPLES + j, conf=0.9, drift=0.1) for j in range(agreeing)])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("agreeing", "verdict", "n", "approves"),
    [
        pytest.param(0, "uncalibrated", 20, False, id="20-disagreeing"),
        pytest.param(59, "uncalibrated", 79, False, id="59-of-79-agree-still-asks"),
        pytest.param(60, "calibrated", 80, True, id="60-of-80-agree-approves"),
    ],
)
async def test_sc004_a_bucket_returns_to_calibrated_through_new_decisions_alone(
    ledger_db, agreeing, verdict, n, approves
):
    """The boundary is 75%: 59 of 79 is under it, 60 of 80 is exactly on it."""
    _recovering_bucket(ledger_db, agreeing)
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == (verdict, n)
    decision = auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING)
    assert (decision is not None) == approves
    if approves:
        assert decision.outcome is GateOutcome.APPROVE


# --- SC-004 / US4: HARD gates. The guard passes now; the sampling test fails now. ------------


def _hard_run(i: int, conf: float = 0.9, drift: float = 0.1) -> RunSummary:
    """A run whose plan a person approved on a HARD gate."""
    return _summary(f"hard-{i}", [_person("plan", conf, policy="hard")], [_code(plan_drift=drift)])


def test_us4_a_person_approved_hard_plan_gives_one_sample_per_run():
    """Red now: only SOFT gates are scored. T014 accepts HARD in the policy check."""
    runs = [_hard_run(i) for i in range(3)]
    counts = [len(calibration_samples_for(r, max_fix_attempts=2, benchmarking=False)) for r in runs]
    assert counts == [1, 1, 1]


@pytest.mark.asyncio
async def test_us4_a_hard_gate_with_a_calibrated_bucket_still_asks(ledger_db):
    """Guard. The bucket is real: 20 agreeing SOFT plans make it calibrated. The HARD gate
    still asks on that same bucket, and the SOFT gate approves it."""
    _record(ledger_db, [_plan_run(i) for i in range(MIN_SAMPLES)])
    v = await _lookup("plan", PROXY_BUCKET)
    assert (v.verdict, v.n) == ("calibrated", MIN_SAMPLES)
    hard = PipelineConfig(gates={"plan": GateConfig(policy=GatePolicy.HARD)})
    assert auto_decision_for("plan", hard, 0.9, v, PASSING) is None
    assert auto_decision_for("plan", _cfg("plan"), 0.9, v, PASSING) is not None
