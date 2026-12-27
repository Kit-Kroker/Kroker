"""C7: the durable ledger. Append-only, windowed, and fail-safe on read."""

import pytest

from sdlc.calibration.models import CalibrationSample, LabelSource
from sdlc.calibration.store import CalibrationLedger
from sdlc.calibration.verdict import MIN_SAMPLES, WINDOW, bucket_key, verdict_for
from sdlc.core.models import GateConfig

BK = bucket_key("some/model", LabelSource.PRODUCTION_PROXY)
OTHER = bucket_key("other/model", LabelSource.PRODUCTION_PROXY)
THRESHOLD = GateConfig().threshold


@pytest.fixture
def ledger(tmp_path):
    led = CalibrationLedger(db=tmp_path / "board.sqlite3")
    yield led
    led.close()


def _sample(conf: float, label: float, bk: str = BK, gate: str = "architecture"):
    return CalibrationSample(
        gate=gate, bucket_key=bk, confidence=conf, outcome_label=label, run_id="r1"
    )


def test_append_then_read_round_trips_as_pairs(ledger):
    ledger.append([_sample(0.9, 0.8), _sample(0.7, 0.6)])
    assert sorted(ledger.recent("architecture", BK)) == [(0.7, 0.6), (0.9, 0.8)]


def test_an_empty_bucket_reads_empty(ledger):
    assert ledger.recent("architecture", BK) == []


def test_buckets_do_not_bleed_into_each_other(ledger):
    ledger.append([_sample(0.9, 0.9, bk=BK), _sample(0.1, 0.1, bk=OTHER)])
    assert ledger.recent("architecture", BK) == [(0.9, 0.9)]


def test_gates_do_not_bleed_into_each_other(ledger):
    ledger.append([_sample(0.9, 0.9, gate="architecture"), _sample(0.1, 0.1, gate="plan")])
    assert ledger.recent("plan", BK) == [(0.1, 0.1)]


def test_the_window_keeps_the_most_recent(ledger):
    """Ruling OQ5. The stale samples are retained in the table -- the WINDOW
    bounds what the verdict READS, so history stays auditable."""
    ledger.append([_sample(0.1, 0.1) for _ in range(WINDOW)])
    ledger.append([_sample(0.9, 0.9) for _ in range(5)])
    pairs = ledger.recent("architecture", BK, limit=WINDOW)
    assert len(pairs) == WINDOW
    assert pairs.count((0.9, 0.9)) == 5
    assert pairs.count((0.1, 0.1)) == WINDOW - 5


def test_appending_nothing_is_a_no_op(ledger):
    ledger.append([])
    assert ledger.recent("architecture", BK) == []


@pytest.mark.asyncio
async def test_verdict_activity_reads_the_ledger(tmp_path, monkeypatch):
    from sdlc.calibration import activities

    monkeypatch.setattr(activities, "_db_path", lambda: tmp_path / "board.sqlite3")
    led = CalibrationLedger(db=tmp_path / "board.sqlite3")
    led.append([_sample(0.9, 0.9) for _ in range(MIN_SAMPLES)])
    led.close()

    v = await activities.calibration_verdict(
        activities.VerdictInput(gate="architecture", bucket_key=BK, min_confidence=THRESHOLD)
    )
    assert v.verdict == "calibrated"
    assert v.n == MIN_SAMPLES


@pytest.mark.asyncio
async def test_verdict_activity_on_an_empty_ledger_is_insufficient(tmp_path, monkeypatch):
    from sdlc.calibration import activities

    monkeypatch.setattr(activities, "_db_path", lambda: tmp_path / "board.sqlite3")
    v = await activities.calibration_verdict(
        activities.VerdictInput(gate="architecture", bucket_key=BK)
    )
    assert v.verdict == "insufficient_data"


@pytest.mark.asyncio
async def test_record_activity_appends(tmp_path, monkeypatch):
    from sdlc.calibration import activities

    monkeypatch.setattr(activities, "_db_path", lambda: tmp_path / "board.sqlite3")
    await activities.record_calibration_samples(
        activities.RecordSamplesInput(samples=[_sample(0.9, 0.8)])
    )
    led = CalibrationLedger(db=tmp_path / "board.sqlite3")
    try:
        assert led.recent("architecture", BK) == [(0.9, 0.8)]
    finally:
        led.close()


def test_both_activities_are_registered_on_the_worker():
    """A workflow that awaits an unregistered activity hangs until timeout
    rather than failing loudly, so registration gets its own pin."""
    src = __import__("pathlib").Path("src/sdlc/worker.py").read_text(encoding="utf-8")
    assert "calibration_verdict" in src
    assert "record_calibration_samples" in src


# --- 028 T004 (qa-happy): the confidence threshold, RED until T005 -----------------------------


def _fill(led, count, conf, label, bk=BK, gate="architecture"):
    led.append([_sample(conf, label, bk=bk, gate=gate) for _ in range(count)])


# Research R1, at the gate's threshold. `fills` is (count, confidence, outcome).
R1_BUCKETS = [
    pytest.param([(20, 0.65, 0.70)], "insufficient_data", 0, 20, id="approved-below-threshold"),
    pytest.param([(20, 0.10, 0.0)], "insufficient_data", 0, 20, id="refused-below-threshold"),
    pytest.param(
        [(150, 0.5, 0.5), (50, 0.9, 0.2)],
        "uncalibrated",
        50,
        200,
        id="modest-agreements-then-confident-failures",
    ),
    pytest.param([(20, 0.9, 0.9)], "calibrated", 20, 20, id="confident-agreements"),
    pytest.param([(20, 0.9, 0.2)], "uncalibrated", 20, 20, id="confident-misses"),
]


@pytest.mark.parametrize(("fills", "verdict", "n", "recorded"), R1_BUCKETS)
def test_r1_buckets_are_judged_at_the_threshold_and_all_recorded(
    ledger, fills, verdict, n, recorded
):
    for count, conf, label in fills:
        _fill(ledger, count, conf, label)
    got = verdict_for(ledger.recent("architecture", BK, min_confidence=THRESHOLD))
    assert (got.verdict, got.n) == (verdict, n)
    [row] = [r for r in ledger.summary() if r.bucket_key == BK]
    assert row.recorded == recorded
    assert (row.verdict.verdict, row.verdict.n) == (verdict, n)


def test_r1_confident_failures_read_zero_agreement(ledger):
    _fill(ledger, 150, 0.5, 0.5)
    _fill(ledger, 50, 0.9, 0.2)
    got = verdict_for(ledger.recent("architecture", BK, min_confidence=THRESHOLD))
    assert got.n == 50
    assert got.agreement_rate == 0.0


def test_the_filter_applies_before_the_window(ledger):
    """200 newer low-confidence samples must not push 20 confident ones out."""
    _fill(ledger, 20, 0.9, 0.9)
    _fill(ledger, WINDOW, 0.5, 1.0)
    kept = ledger.recent("architecture", BK, min_confidence=THRESHOLD)
    assert kept == [(0.9, 0.9)] * 20
    got = verdict_for(kept)
    assert (got.verdict, got.n) == ("calibrated", 20)
    assert len(ledger.recent("architecture", BK)) == WINDOW  # unfiltered: the newest 200


def test_a_sample_exactly_at_the_threshold_counts_and_one_just_below_does_not(ledger):
    _fill(ledger, 19, THRESHOLD, THRESHOLD)
    _fill(ledger, 1, THRESHOLD - 0.01, THRESHOLD - 0.01)
    kept = ledger.recent("architecture", BK, min_confidence=THRESHOLD)
    assert kept == [(THRESHOLD, THRESHOLD)] * 19
    assert verdict_for(kept).verdict == "insufficient_data"
    _fill(ledger, 1, THRESHOLD, THRESHOLD)
    got = verdict_for(ledger.recent("architecture", BK, min_confidence=THRESHOLD))
    assert (got.verdict, got.n) == ("calibrated", 20)


def test_summary_without_a_threshold_uses_the_gate_default(ledger):
    """summary() judges at GateConfig().threshold, the same bar as the gate.
    `recorded` counts every sample, whatever its confidence."""
    _fill(ledger, 19, THRESHOLD, THRESHOLD)
    _fill(ledger, 1, THRESHOLD - 0.01, THRESHOLD - 0.01)
    [row] = ledger.summary()
    assert (row.recorded, row.verdict.n, row.verdict.verdict) == (20, 19, "insufficient_data")
    _fill(ledger, 1, THRESHOLD, THRESHOLD)
    [row] = ledger.summary()
    assert (row.recorded, row.verdict.n, row.verdict.verdict) == (21, 20, "calibrated")


def test_summary_takes_an_explicit_threshold(ledger):
    _fill(ledger, 20, 0.65, 0.7)
    _fill(ledger, 20, 0.9, 0.9)
    [row] = ledger.summary(min_confidence=0.6)
    assert (row.recorded, row.verdict.n, row.verdict.verdict) == (40, 40, "calibrated")
    [row] = ledger.summary()
    assert (row.recorded, row.verdict.n, row.verdict.verdict) == (40, 20, "calibrated")


@pytest.mark.asyncio
async def test_verdict_without_a_threshold_is_insufficient_over_a_calibrated_bucket(
    tmp_path, monkeypatch
):
    from sdlc.calibration import activities

    monkeypatch.setattr(activities, "_db_path", lambda: tmp_path / "board.sqlite3")
    led = CalibrationLedger(db=tmp_path / "board.sqlite3")
    led.append([_sample(0.9, 0.9) for _ in range(MIN_SAMPLES)])
    led.close()

    v = await activities.calibration_verdict(
        activities.VerdictInput(gate="architecture", bucket_key=BK)
    )
    assert (v.verdict, v.n) == ("insufficient_data", 0)


@pytest.mark.asyncio
async def test_verdict_activity_filters_at_the_threshold_it_is_given(tmp_path, monkeypatch):
    from sdlc.calibration import activities

    monkeypatch.setattr(activities, "_db_path", lambda: tmp_path / "board.sqlite3")
    led = CalibrationLedger(db=tmp_path / "board.sqlite3")
    # 20 low-confidence disagreements, then 20 confident agreements. Unfiltered the
    # bucket is 50% agreement over 40 samples; at the threshold it is 20 of 20.
    led.append([_sample(0.65, 0.0) for _ in range(MIN_SAMPLES)])
    led.append([_sample(0.9, 0.9) for _ in range(MIN_SAMPLES)])
    led.close()

    v = await activities.calibration_verdict(
        activities.VerdictInput(gate="architecture", bucket_key=BK, min_confidence=THRESHOLD)
    )
    assert (v.verdict, v.n) == ("calibrated", MIN_SAMPLES)
