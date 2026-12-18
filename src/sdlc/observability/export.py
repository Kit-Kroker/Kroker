"""Retro export renderers and local/S3 export I/O (E-32; 027 T109).

``render_events_jsonl`` and ``render_report_html`` stay pure (no I/O);
``write_run_export`` and ``iter_s3_single_segment_summaries`` own the
local-disk / S3 storage behind ``SDLC_ARTIFACT_BACKEND`` (called off the
event loop by ``observability/activities.py``).

report.html is deliberately a deterministic, dependency-free template — the
retro stage is `(deterministic + reflect)`, no LLM (SDLC-spec §58)."""

from __future__ import annotations

import os
from datetime import datetime
from html import escape
from pathlib import Path

from .. import runs_paths
from ..core.models import (
    RunSummary,
)
from .trace import RunEvent

EVENTS_FILENAME = "events.jsonl"
REPORT_FILENAME = "report.html"
SUMMARY_FILENAME = "summary.json"


def _clean_run_id(run_id: str) -> str:
    return "/".join(part for part in run_id.split("/") if part)


def export_key(run_id: str, filename: str) -> str:
    """Object-store key for one run-export file: ``pipeline/<run_id>/<filename>``."""
    clean = _clean_run_id(run_id)
    if clean:
        return f"{runs_paths.EXPORT_PREFIX}/{clean}/{filename}"
    return f"{runs_paths.EXPORT_PREFIX}/{filename}"


def write_run_export(
    run_id: str,
    summary: RunSummary,
    trace: list[RunEvent],
    *,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """Write ``events.jsonl``, ``report.html`` and ``summary.json`` for one run.

    Content and file names are byte-identical across local disk and S3. An explicit
    ``root`` always writes locally (CLI/test seam); otherwise ``SDLC_ARTIFACT_BACKEND``
    selects between local disk and ``S3RunsStore``.
    """
    events_text = render_events_jsonl(trace)
    report_text = render_report_html(summary)
    summary_text = summary.model_dump_json(indent=2)
    if root is None:
        store = runs_paths.s3_runs_store()
        if store is not None:
            store.put_bytes(export_key(run_id, EVENTS_FILENAME), events_text.encode("utf-8"))
            store.put_bytes(export_key(run_id, REPORT_FILENAME), report_text.encode("utf-8"))
            store.put_bytes(export_key(run_id, SUMMARY_FILENAME), summary_text.encode("utf-8"))
            clean = _clean_run_id(run_id)
            prefix = f"{runs_paths.EXPORT_PREFIX}/{clean}" if clean else runs_paths.EXPORT_PREFIX
            return store.uri(prefix)
    base = Path(root) if root is not None else Path(runs_paths.export_root())
    run_dir = base / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / EVENTS_FILENAME).write_text(events_text, encoding="utf-8")
    (run_dir / REPORT_FILENAME).write_text(report_text, encoding="utf-8")
    # summary.json is RunSummary as DATA. report.html above is a lossy
    # human view of the same object; the SC rollup needs the structure.
    (run_dir / SUMMARY_FILENAME).write_text(summary_text, encoding="utf-8")
    return str(run_dir)


def iter_s3_single_segment_summaries(store: runs_paths.S3RunsStore) -> list[tuple[str, bytes]]:
    """Read every ``pipeline/<run_id>/summary.json`` object (single-segment run ids).

    Matches local ``Path(base).glob('*/summary.json')`` verbatim: ignores non-summary
    files, root-level ``pipeline/summary.json``, and nested multi-segment keys.
    Objects that vanish between listing and reading are skipped; S3 transport/auth
    errors propagate verbatim.
    """
    prefix = f"{runs_paths.EXPORT_PREFIX}/"
    suffix = f"/{SUMMARY_FILENAME}"
    out: list[tuple[str, bytes]] = []
    for key in store.list_keys(prefix):
        rel = key[len(prefix) :]
        if not (rel.endswith(suffix) and rel.count("/") == 1):
            continue
        run_label = rel[: -len(suffix)]
        if not run_label:
            continue
        raw = store.get_bytes(key)
        if raw is None:
            continue
        out.append((run_label, raw))
    return out


def render_events_jsonl(trace: list[RunEvent]) -> str:
    lines = [e.model_dump_json() for e in sorted(trace, key=lambda e: e.seq)]
    return "\n".join(lines) + ("\n" if lines else "")


def _row(cells: list[str]) -> str:
    return "<tr>" + "".join(f"<td>{escape(c)}</td>" for c in cells) + "</tr>"


def _stamp(d: datetime | None) -> str:
    """FR-304: per-decision timestamp, short form for the human view."""
    return d.strftime("%Y-%m-%d %H:%M") if d is not None else "-"


def _cell(text: str | None, width: int = 80) -> str:
    """A free-text cell ('-' when absent), truncated past `width` chars with
    an ellipsis marker — comments can be long, the table must not sprawl."""
    if not text:
        return "-"
    return text if len(text) <= width else text[:width] + "…"


def render_report_html(s: RunSummary) -> str:
    stage_rows = "".join(
        _row(
            [
                st.stage,
                st.role,
                st.outcome,
                f"{st.duration_s:.1f}s",
                "-" if st.cost_usd is None else f"${st.cost_usd:.4f}",
                str(st.fix_attempts),
            ]
        )
        for st in s.stages
    )
    gate_rows = "".join(
        _row(
            [
                g.gate,
                str(g.round),
                g.policy,
                g.decided_by,
                g.reviewer or "-",
                # FR-304: the three-valued outcome; '-' on pre-change records
                # where approved is all that survived.
                g.outcome.value if g.outcome is not None else "-",
                "-" if g.confidence is None else f"{g.confidence:.2f}",
                ", ".join(g.overrides) or "-",
                _stamp(g.decided_at),
                _cell(g.comments),
            ]
        )
        for g in s.gates
    )
    clar_rows = "".join(_row([c.question_id, c.question, c.answered_by]) for c in s.clarifications)
    role_rows = "".join(
        _row(
            [
                u.role,
                u.model,
                str(u.calls),
                str(u.input_tokens),
                str(u.output_tokens),
                "-" if u.cost_usd is None else f"${u.cost_usd:.4f}",
            ]
        )
        for u in s.roles
    )
    cost = "-" if s.cost_usd_total is None else f"${s.cost_usd_total:.4f}"
    budget = "-" if s.budget_usd is None else f"${s.budget_usd:.2f}"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Run {escape(s.run_id)}</title>
<style>
body{{font:14px system-ui,sans-serif;margin:2rem;color:#111}}
h1{{font-size:1.3rem}} table{{border-collapse:collapse;margin:.5rem 0 1.5rem}}
td,th{{border:1px solid #ccc;padding:.3rem .6rem;text-align:left}}
th{{background:#f3f3f3}} .meta{{color:#555}}
</style></head><body>
<h1>Run {escape(s.run_id)}</h1>
<p class="meta">mode={escape(s.mode)} &middot; outcome=<b>{escape(s.outcome)}</b>
&middot; terminal_stage={escape(s.terminal_stage)}
&middot; duration={s.duration_s:.1f}s &middot; cost={cost}</p>
<h2>Stages</h2>
<table><tr><th>stage</th><th>role</th><th>outcome</th><th>duration</th>
<th>cost</th><th>fix_attempts</th></tr>{stage_rows}</table>
<h2>Gates</h2>
<table><tr><th>gate</th><th>round</th><th>policy</th><th>decided_by</th>
<th>reviewer</th><th>outcome</th><th>confidence</th><th>overrides</th>
<th>decided_at</th><th>comments</th></tr>{gate_rows}</table>
<h2>Clarifications</h2>
<table><tr><th>id</th><th>question</th><th>answered_by</th></tr>{clar_rows}</table>
<h2>Cost by role</h2>
<table><tr><th>role</th><th>model</th><th>calls</th><th>in_tokens</th>
<th>out_tokens</th><th>cost</th></tr>{role_rows}</table>
<p class="meta">memory_enabled={s.memory_enabled}
&middot; watermark={escape(str(s.memory_watermark))}
&middot; retains={s.memory_retains}
&middot; budget={budget}
&middot; budget_crossings={s.budget_crossings}</p>
</body></html>"""
