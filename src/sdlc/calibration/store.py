"""C7: the gate-calibration ledger.

Append-only, so none of capability/store.py's optimistic-concurrency
machinery applies -- this is the capability_event shape, not the
capability_identity shape. Since 027 T107 the ledger has two backends, chosen
by SDLC_LEDGER_BACKEND at construction (the switch lives in
capability/store.py, shared by the three ledgers of T107): ``dev`` is the
board's SQLite file (SqliteCalibrationLedger: ADR-19, adapters, not substrate,
rather than a third storage scheme) and ``postgres`` is the data store
(PostgresCalibrationLedger). CalibrationLedger is the facade every caller
builds. No I/O leaves this module but through them.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .. import runs_paths
from ..board.schema import apply_schema, connect, db_path
from ..capability.store import (
    DEV,
    POSTGRES,
    LedgerConfigError,  # noqa: F401 -- the switch's error, re-exported for callers of this ledger
    ledger_backend,
)
from ..core.models import GateConfig, RunSummary
from .metrics import GateDecisionRecord
from .models import BucketSummary, CalibrationSample
from .verdict import WINDOW, verdict_for


def _now() -> str:
    return datetime.now(UTC).isoformat()


class SqliteCalibrationLedger:
    """The ``dev`` backend: the board's SQLite file."""

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        self._conn = connect(db if db is not None else db_path())
        apply_schema(self._conn)

    def close(self) -> None:
        self._conn.close()

    def append(self, samples: Sequence[CalibrationSample]) -> None:
        if not samples:
            return
        at = _now()
        self._conn.executemany(
            "INSERT INTO gate_calibration (gate, bucket_key, confidence, "
            "outcome_label, run_id, recorded_at) VALUES (?,?,?,?,?,?)",
            [(s.gate, s.bucket_key, s.confidence, s.outcome_label, s.run_id, at) for s in samples],
        )

    def recent(
        self,
        gate: str,
        bucket_key: str,
        limit: int = WINDOW,
        *,
        min_confidence: float | None = None,
    ) -> list[tuple[float, float]]:
        """The window's (confidence, outcome_label) pairs, oldest-first.

        Ruling OQ5 bounds what the verdict READS, not what the table keeps:
        superseded samples stay on disk so a past verdict can be audited.

        028 (ruling G1): with `min_confidence` set, only samples at or above
        it are read, and that filter runs BEFORE the window. A gate judges its
        bucket on the population it can auto-approve, so low-confidence
        samples neither help nor crowd out the confident ones."""
        if min_confidence is None:
            rows = self._conn.execute(
                "SELECT confidence, outcome_label FROM gate_calibration "
                "WHERE gate = ? AND bucket_key = ? ORDER BY id DESC LIMIT ?",
                (gate, bucket_key, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT confidence, outcome_label FROM gate_calibration "
                "WHERE gate = ? AND bucket_key = ? AND confidence >= ? ORDER BY id DESC LIMIT ?",
                (gate, bucket_key, min_confidence, limit),
            ).fetchall()
        return [(r[0], r[1]) for r in reversed(rows)]

    def summary(self, *, min_confidence: float | None = None) -> list[BucketSummary]:
        """One row per DISTINCT (gate, bucket_key) bucket, each verdict
        computed over the same windowed read (`recent` -> `verdict_for`)
        the gate's decision path makes -- so what the operator sees is
        what the gate would do, not a second statistic. FR-301's read
        surface; nothing decides from it.

        Without a threshold the rows are judged at `GateConfig`'s default,
        the bar an unconfigured gate clears. `recorded` is the bucket's
        total at any confidence (028)."""
        threshold = GateConfig().threshold if min_confidence is None else min_confidence
        buckets = self._conn.execute(
            "SELECT gate, bucket_key, COUNT(*), MAX(recorded_at) FROM gate_calibration "
            "GROUP BY gate, bucket_key ORDER BY gate, bucket_key"
        ).fetchall()
        return [
            BucketSummary(
                gate=gate,
                bucket_key=bucket_key,
                verdict=verdict_for(
                    self.recent(gate, bucket_key, WINDOW, min_confidence=threshold)
                ),
                last_sample_at=latest,
                recorded=recorded,
            )
            for gate, bucket_key, recorded, latest in buckets
        ]


class PostgresCalibrationLedger:
    """The ``postgres`` backend (027 T107): system.gate_calibration, written as
    kroker_system through the board's pools. An append is one transaction, and no
    method of this backend checks out a second connection while it holds one."""

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        """`db` is ignored: it names the dev backend's file."""

    def close(self) -> None:
        """Nothing to close: the pools are the process's."""

    def append(self, samples: Sequence[CalibrationSample]) -> None:
        from ..board.postgres import ROLE, pools

        if not samples:
            return
        at = datetime.now(UTC)
        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO system.gate_calibration (gate, bucket_key, confidence, "
                "outcome_label, run_id, recorded_at) VALUES (%s,%s,%s,%s,%s,%s)",
                [
                    (s.gate, s.bucket_key, s.confidence, s.outcome_label, s.run_id, at)
                    for s in samples
                ],
            )

    def recent(
        self,
        gate: str,
        bucket_key: str,
        limit: int = WINDOW,
        *,
        min_confidence: float | None = None,
    ) -> list[tuple[float, float]]:
        """The window's pairs, oldest first, as the dev backend reads them."""
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            return _window(cur, gate, bucket_key, limit, min_confidence)

    def summary(self, *, min_confidence: float | None = None) -> list[BucketSummary]:
        """One row per bucket over the same windowed read the gate makes, all on one
        connection. The model declares last_sample_at as a string, so the timestamp is
        written back as ISO. The default threshold is `GateConfig`'s."""
        from ..board.postgres import ROLE, pools

        threshold = GateConfig().threshold if min_confidence is None else min_confidence
        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            # one grouped read names every bucket, its size and newest sample
            buckets = cur.execute(
                "SELECT gate, bucket_key, COUNT(*), MAX(recorded_at) FROM system.gate_calibration "
                "GROUP BY gate, bucket_key ORDER BY gate, bucket_key"
            ).fetchall()
            return [
                BucketSummary(
                    gate=gate,
                    bucket_key=bucket_key,
                    verdict=verdict_for(_window(cur, gate, bucket_key, WINDOW, threshold)),
                    last_sample_at=latest.isoformat() if latest is not None else None,
                    recorded=recorded,
                )
                for gate, bucket_key, recorded, latest in buckets
            ]


def _window(
    cur: Any, gate: str, bucket_key: str, limit: int, min_confidence: float | None = None
) -> list[tuple[float, float]]:
    """The newest `limit` pairs of one bucket, oldest first, on the given cursor.
    A threshold, when given, filters before the limit."""
    if min_confidence is None:
        rows = cur.execute(
            "SELECT confidence, outcome_label FROM system.gate_calibration "
            "WHERE gate = %s AND bucket_key = %s ORDER BY id DESC LIMIT %s",
            (gate, bucket_key, limit),
        ).fetchall()
    else:
        rows = cur.execute(
            "SELECT confidence, outcome_label FROM system.gate_calibration "
            "WHERE gate = %s AND bucket_key = %s AND confidence >= %s ORDER BY id DESC LIMIT %s",
            (gate, bucket_key, min_confidence, limit),
        ).fetchall()
    return [(r[0], r[1]) for r in reversed(rows)]


class CalibrationLedger:
    """The gate-calibration ledger, on the backend the environment names (027 T107).

    Every caller builds it with ``CalibrationLedger(db=...)``; the constructor keeps that
    signature and chooses the backend itself.
    """

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        self._backend: SqliteCalibrationLedger | PostgresCalibrationLedger
        self._backend = (
            SqliteCalibrationLedger(db)
            if ledger_backend() == DEV
            else PostgresCalibrationLedger(db)
        )

    @property
    def backend(self) -> str:
        if isinstance(self._backend, SqliteCalibrationLedger):
            return DEV
        return POSTGRES

    def close(self) -> None:
        self._backend.close()

    def append(self, samples: Sequence[CalibrationSample]) -> None:
        self._backend.append(samples)

    def recent(
        self,
        gate: str,
        bucket_key: str,
        limit: int = WINDOW,
        *,
        min_confidence: float | None = None,
    ) -> list[tuple[float, float]]:
        return self._backend.recent(gate, bucket_key, limit, min_confidence=min_confidence)

    def summary(self, *, min_confidence: float | None = None) -> list[BucketSummary]:
        return self._backend.summary(min_confidence=min_confidence)


def gate_decisions_from_exports(
    root: str | os.PathLike | None = None,
) -> list[GateDecisionRecord]:
    """The gate decisions in the readable run exports, as SC-6 reads them.

    The retained source is the retro export (observability/activities.py):
    a closing run writes `<root>/<run_id>/summary.json`, RunSummary as
    data, whose `gates` list `GateOutcomeSummary` documents as the SC-6
    signal -- already deduped per (gate, round) by build_run_summary. No
    second store is built beside it.

    Coverage is runs that closed AND exported -- not a fleet census. A
    stored-failure run never reaches retro (workflows/graph.py re-raises
    before it), and the export itself is best-effort (retro/step.py
    swallows its errors), so the denominator can undercount -- plausibly
    toward the worst runs, the ones that crashed while gate-troubled.

    Root defaults to SDLC_EXPORT_ROOT or ./runs/pipeline, mirroring the
    export activity's own resolution. A missing root reads as no decisions
    (empty state, not an error -- a fresh checkout must answer); a
    summary that fails to parse or read is skipped, because a truncated
    export from a crashed run must not hide every other run's decisions.
    Sorted glob so the read never depends on directory order.
    """
    base = root if root is not None else runs_paths.export_root()
    records: list[GateDecisionRecord] = []
    for path in sorted(Path(base).glob("*/summary.json")):
        try:
            summary = RunSummary.model_validate_json(path.read_text(encoding="utf-8"))
        # UnicodeDecodeError (a ValueError) is the truncated-write shape a
        # crashed run leaves -- skipped like any malformed summary, never
        # fatal to the sweep.
        except (OSError, ValidationError, UnicodeDecodeError):
            continue
        records.extend(
            GateDecisionRecord(gate=g.gate, policy=g.policy, decided_by=g.decided_by)
            for g in summary.gates
        )
    return records
