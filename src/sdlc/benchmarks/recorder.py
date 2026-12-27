"""Recorder: a Temporal activity + a record store backed by local disk or S3 (027 T109).

records.jsonl / <cell>.jsonl per (bench_run_id, cell_id) under SDLC_BENCHMARKS_ROOT
(default runs/benchmarks/) on local disk, or ``benchmarks/<bench_run_id>/...`` in
SDLC_S3_BUCKET when SDLC_ARTIFACT_BACKEND='s3'. One JSON object per line — a partial
last line is skipped on read so a crashed writer never corrupts the readable history.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from temporalio import activity

from .. import runs_paths
from .models import BenchmarkRecord

DEFAULT_ROOT = runs_paths.BENCHMARKS_DEFAULT


_UNSAFE_CHARS = set(':<>|?*"\\/')


def _root() -> str:
    return runs_paths.benchmarks_root()


def _sanitize_segment(s: str, allow_slash: bool) -> str:
    """Replace filesystem-unsafe chars with '_' (identical behavior on all OSes).

    NTFS treats ':< > | ? * " \\ /' as illegal / ADS-separators; POSIX is lax but
    we sanitize everywhere so paths round-trip across platforms. '#' is kept —
    it's the cell-id delimiter and safe on both filesystems. When allow_slash is
    True the '/' is preserved so a bench_run_id like '_drift/2026-07-04' keeps
    functioning as a sub-path; a cell_id (a single filename) passes False.
    """
    out: list[str] = []
    for ch in s:
        if ch == "/" and allow_slash:
            out.append(ch)
        elif ch in _UNSAFE_CHARS:
            out.append("_")
        else:
            out.append(ch)
    return "".join(out)


def bench_prefix(bench_run_id: str) -> str:
    """S3 key prefix for one benchmark run: ``benchmarks/<sanitized_bench_run_id>/``."""
    parts = [p for p in _sanitize_segment(bench_run_id, allow_slash=True).split("/") if p]
    if parts:
        return f"{runs_paths.BENCHMARKS_PREFIX}/{'/'.join(parts)}/"
    return f"{runs_paths.BENCHMARKS_PREFIX}/"


def records_key(bench_run_id: str, cell_id: str | None) -> str:
    """Object-store key for one record stream, mirroring ``records_path`` byte-for-byte."""
    filename = (
        f"{_sanitize_segment(cell_id, allow_slash=False)}.jsonl" if cell_id else "records.jsonl"
    )
    return f"{bench_prefix(bench_run_id)}{filename}"


def records_path(bench_run_id: str, cell_id: str | None, root: str | None = None) -> Path:
    base = Path(root if root is not None else _root()) / _sanitize_segment(
        bench_run_id, allow_slash=True
    )
    if cell_id:
        return base / f"{_sanitize_segment(cell_id, allow_slash=False)}.jsonl"
    return base / "records.jsonl"


def parse_records_jsonl(text: str) -> list[BenchmarkRecord]:
    """Parse newline-delimited BenchmarkRecord JSON, skipping blank or damaged lines."""
    out: list[BenchmarkRecord] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(BenchmarkRecord.model_validate_json(line))
        except Exception:
            continue  # skip corrupt / partial line
    return out


class RecordStore:
    def __init__(
        self, root: str | None = None, bench_run_id: str = "b1", cell_id: str | None = None
    ) -> None:
        self._explicit_root = root
        self.bench_run_id = bench_run_id
        self.cell_id = cell_id
        self.key = records_key(bench_run_id, cell_id)
        self.path = records_path(bench_run_id, cell_id, root)

    def append(self, record: BenchmarkRecord) -> None:
        line = record.model_dump_json() + "\n"
        if self._explicit_root is None:
            store = runs_paths.s3_runs_store()
            if store is not None:
                store.append_bytes(self.key, line.encode("utf-8"))
                return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(line)

    def read_all(self) -> list[BenchmarkRecord]:
        if self._explicit_root is None:
            store = runs_paths.s3_runs_store()
            if store is not None:
                raw = store.get_bytes(self.key)
                if raw is None:
                    return []
                return parse_records_jsonl(raw.decode("utf-8", errors="replace"))
        if not self.path.exists():
            return []
        return parse_records_jsonl(self.path.read_text(encoding="utf-8", errors="replace"))


@activity.defn
async def record_benchmark(record: BenchmarkRecord) -> None:
    """Append one BenchmarkRecord to the cell's records stream.

    Non-deterministic I/O (filesystem or S3) — must live in an activity, never in
    workflow code. Runs off the event loop via asyncio.to_thread; retries on
    failure via Temporal RetryPolicy.
    """

    def _write() -> None:
        store = RecordStore(bench_run_id=record.bench_run_id, cell_id=_cell_id_for(record))
        store.append(record)

    await asyncio.to_thread(_write)


def _cell_id_for(record: BenchmarkRecord) -> str | None:
    # 012 (contract §2.6): a record carrying its cell id maps to that
    # cell's one file — the proposer and harness records of one cell land
    # together instead of splitting across per-model files.
    if record.cell_id is not None:
        return record.cell_id
    # drift records (case_id _production) go to one file per bench_run_id
    if record.case_id == "_production":
        return None
    h = record.harness.value if record.harness else "proposer"
    # Mirrors BenchmarkCell.cell_id (matrix.py): a crew:<lead_harness> cell
    # must keep its own file, or the lead sweep collapses into one column.
    if record.lead_harness is not None:
        h = f"{h}:{record.lead_harness.value}"
    return f"{record.case_id}#{h}#{record.model}"
