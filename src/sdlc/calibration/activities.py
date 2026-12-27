"""C7: SQLite I/O for the calibration ledger -- an activity, never workflow
code (the same rule memoization/activities.py states)."""

from __future__ import annotations

from dataclasses import dataclass, field

from temporalio import activity

from ..board.schema import db_path
from ..core.models import GateConfig, PipelineConfig
from .models import INSUFFICIENT, CalibrationSample, CalibrationVerdict, LabelSource
from .store import CalibrationLedger
from .verdict import bucket_key, verdict_for


def _db_path():
    """Indirection so tests can point the ledger at a tmp_path."""
    return db_path()


@dataclass
class RecordSamplesInput:
    samples: list[CalibrationSample] = field(default_factory=list)


@dataclass
class VerdictInput:
    gate: str
    bucket_key: str
    # 028 (ruling G1): the gate's own confidence threshold. The ledger then
    # judges the bucket on the samples it may auto-approve on. Optional only
    # so a lookup scheduled before the upgrade still decodes; without it the
    # activity answers insufficient_data, which makes the gate ask.
    min_confidence: float | None = None

    @classmethod
    def at_gate_threshold(
        cls, gate: str, author_model: str, source: LabelSource, cfg: PipelineConfig
    ) -> VerdictInput:
        """The lookup a SOFT gate makes: its bucket, judged at its own bar."""
        return cls(
            gate=gate,
            bucket_key=bucket_key(author_model, source),
            min_confidence=cfg.gates.get(gate, GateConfig()).threshold,
        )


@activity.defn
async def record_calibration_samples(inp: RecordSamplesInput) -> None:
    ledger = CalibrationLedger(db=_db_path())
    try:
        ledger.append(inp.samples)
    finally:
        ledger.close()


@activity.defn
async def calibration_verdict(inp: VerdictInput) -> CalibrationVerdict:
    if inp.min_confidence is None:
        return INSUFFICIENT
    ledger = CalibrationLedger(db=_db_path())
    try:
        return verdict_for(
            ledger.recent(inp.gate, inp.bucket_key, min_confidence=inp.min_confidence)
        )
    finally:
        ledger.close()


ACTIVITIES = [record_calibration_samples, calibration_verdict]
