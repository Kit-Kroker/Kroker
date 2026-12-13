"""The one writer. Turns an Evidence bundle into a score directory.

Every grid module stays pure (build_* + render_*); this module owns the
filesystem. Missing inputs degrade with a note in report.md and exit 0 --
a gap in the corpus is not a crash.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from .. import runs_paths
from .evidence import Evidence
from .models import RUBRIC_JUDGES, CompositeWeights

_REPO_ROOT = Path(__file__).resolve().parents[3]
_BENCH_CONFIG = _REPO_ROOT / "benchmarks" / "config.yaml"


def parse_weights(s: str) -> CompositeWeights:
    """'0.6,0.2,0.2' -> CompositeWeights. Need not sum to 1: scoring.py
    renormalises over whichever axes have data in each group."""
    parts = [p.strip() for p in s.split(",")]
    if len(parts) != 3:
        raise ValueError(f"--weights takes three floats as quality,cost,speed; got {s!r}")
    try:
        q, c, sp = (float(p) for p in parts)
    except ValueError as e:
        raise ValueError(f"--weights takes three floats as quality,cost,speed; got {s!r}") from e
    return CompositeWeights(quality=q, cost=c, speed=sp)


def load_config_weights(path: Path | None = None) -> CompositeWeights:
    """benchmarks/config.yaml has declared `weights:` since E-27 and nothing
    has ever read them. This is where they start mattering."""
    p = path if path is not None else _BENCH_CONFIG
    if not Path(p).is_file():
        return CompositeWeights()
    try:
        data = yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return CompositeWeights()
    w = data.get("weights") or {}
    return CompositeWeights(
        quality=float(w.get("quality", 0.6)),
        cost=float(w.get("cost", 0.2)),
        speed=float(w.get("speed", 0.2)),
    )


def default_out_dir(selector: str, root: str | None = None) -> Path:
    from .recorder import _root

    base = Path(root if root is not None else _root())
    return base / selector / "score"


# 013 (data-model §2): alias of models.RUBRIC_JUDGES — the judge kinds that
# produce a rubric SCORE on one comparable scale. The lenses and the
# deterministic instruments are excluded: they are different instruments,
# not two versions of one scale, and flagging them would raise a warning on
# every corpus.
_SCORING_JUDGES = RUBRIC_JUDGES


def judge_mix_notes(records) -> list[str]:
    """One note per case whose scored records span more than one scoring
    judge kind (E-83 spec 2.1).

    E-83 replaced the single-shot rubric judge with a staged one, which moves
    the scale quality_score is measured on. The `judge` field makes the
    boundary queryable; this makes averaging across it visible in report.md
    instead of implicit. Pure -- score.py owns the filesystem, not this.
    """
    from collections import defaultdict

    by_case = defaultdict(set)
    for r in records:
        if r.quality.score is None:
            continue
        if r.quality.judge in _SCORING_JUDGES:
            by_case[r.case_id].add(r.quality.judge)
    return [
        f"case {case}: quality scores span {len(kinds)} judge instruments "
        f"({', '.join(sorted(kinds))}) - E-83 changed the judge, so means "
        f"across this boundary mix two scales"
        for case, kinds in sorted(by_case.items())
        if len(kinds) > 1
    ]


def render_score_files(ev: Evidence, weights: CompositeWeights) -> list[tuple[str, str]]:
    """Render every grid the evidence supports as ``(relative_posix_path, utf8_text)`` pairs.

    Pure w.r.t. output storage (writes neither local disk nor S3), so ``write_score``
    and ``write_score_to_s3`` emit byte-identical files under identical names.
    """
    from .calibration import load_calibration_reports, render_calibration_html
    from .gate_oracle import (
        build_gate_oracle,
        render_gate_oracle_html,
        render_gate_oracle_json,
    )
    from .grid import build_grid, render_grid_html, render_grid_json
    from .heatmap import build_layers, render_heatmap_json
    from .heatmap_render import render_heatmap_html
    from .report import aggregate, render_markdown, resolve_language_map
    from .runs import build_runs, composite_shown
    from .sc_rollup import (
        build_sc_rollup,
        render_sc_rollup_html,
        render_sc_rollup_json,
        render_sc_rollup_markdown,
    )

    files: list[tuple[str, str]] = []
    # contract 8 item 8 order: weights line, judge-mix notes, evidence notes
    # (the composite lines are rendered by render_markdown ahead of these).
    notes = judge_mix_notes(ev.records) + list(ev.notes)

    calibration = load_calibration_reports()
    summaries = aggregate("", weights, _records=ev.records)
    runs = build_runs(ev.records)
    decisions = composite_shown(runs)
    # contract 7.4: with no case showing a composite the weights (wherever
    # they came from) weight nothing; the report says so instead of failing.
    if decisions and not any(d.shown for d in decisions.values()):
        notes.insert(0, "weights not used: no composite shown")

    lang = resolve_language_map(sorted({r.case_id for r in ev.records}))
    hm = build_layers(runs, lang)
    files.extend(
        [
            ("heatmap.html", render_heatmap_html(hm, render_calibration_html(calibration))),
            ("heatmap.json", render_heatmap_json(hm)),
        ]
    )

    grid = build_grid(runs)
    files.extend(
        [
            ("grid.html", render_grid_html(grid)),
            ("grid.json", render_grid_json(grid)),
        ]
    )

    gate_oracle = build_gate_oracle(runs)
    files.extend(
        [
            ("gate-oracle.html", render_gate_oracle_html(gate_oracle)),
            ("gate-oracle.json", render_gate_oracle_json(gate_oracle)),
        ]
    )

    files.extend(_render_case_matrices(ev, notes, runs=runs))

    rollup = build_sc_rollup(
        ev.summaries,
        ev.records,
        selection_runs=ev.selection_runs,
        no_summary=ev.no_summary,
        roots=ev.roots,
        excluded_smoke=ev.excluded_smoke,
    )
    files.extend(
        [
            ("sc-rollup.html", render_sc_rollup_html(rollup)),
            ("sc-rollup.json", render_sc_rollup_json(rollup)),
        ]
    )

    md = render_markdown(
        summaries,
        calibration=calibration,
        grid=grid,
        gate_oracle=gate_oracle,
        decisions=decisions,
        sc_rollup=render_sc_rollup_markdown(rollup),
        notes=notes,
        records=ev.records,
    )
    files.append(("report.md", md))
    return files


def write_score(ev: Evidence, out_dir: Path, weights: CompositeWeights) -> list[Path]:
    """Write every grid the evidence supports (contract 11.1: report.md,
    grid.*, heatmap.*, gate-oracle.*, sc-rollup.*, and per case the waste,
    agreement, task and error matrices). Returns the paths written."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for rel, text in render_score_files(ev, weights):
        p = out_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        written.append(p)
    return written


def write_score_to_s3(
    ev: Evidence, prefix: str, weights: CompositeWeights, store: runs_paths.S3RunsStore
) -> list[str]:
    """Write the rendered score bundle to S3 under ``prefix``, byte-identical to ``write_score``."""
    clean = prefix.rstrip("/")
    uris: list[str] = []
    for rel, text in render_score_files(ev, weights):
        key = f"{clean}/{rel}" if clean else rel
        uris.append(store.put_bytes(key, text.encode("utf-8")))
    return uris


def _render_case_matrices(ev: Evidence, notes: list[str], runs=None) -> list[tuple[str, str]]:
    """Per-case grids. The waste matrix takes no tasks.yaml dependency and
    is written for every case; the task and error matrices need the suite
    and are skipped with a note when it is absent (today dispatch_history
    raises here, cli.py:92)."""
    from .agreement_matrix import (
        build_agreement_matrix,
        render_agreement_matrix_html,
        render_agreement_matrix_json,
    )
    from .error_matrix import build_error_matrix, render_error_matrix_html, render_error_matrix_json
    from .task_matrix import build_task_matrix, render_task_matrix_html, render_task_matrix_json
    from .tasks import load_task_suite
    from .waste_matrix import build_waste_matrix, render_waste_matrix_html, render_waste_matrix_json

    files: list[tuple[str, str]] = []
    cases = sorted({r.case_id for r in ev.records})
    for case_id in cases:
        sub = "" if len(cases) == 1 else f"{case_id}/"

        try:
            suite = load_task_suite(case_id)
        except Exception as e:  # noqa: BLE001
            notes.append(
                f"case {case_id}: malformed tasks.yaml, task and error matrices skipped ({e})"
            )
            suite = None

        wm = build_waste_matrix(case_id, ev.records, suite)
        files.extend(
            [
                (f"{sub}waste-matrix.html", render_waste_matrix_html(wm)),
                (f"{sub}waste-matrix.json", render_waste_matrix_json(wm)),
            ]
        )
        if not wm.cells:
            notes.append(
                f"case {case_id}: no harness waste recorded "
                f"(runs predating waste capture, or no coding tasks)"
            )

        am = build_agreement_matrix(case_id, ev.records, suite)
        files.extend(
            [
                (f"{sub}agreement-matrix.html", render_agreement_matrix_html(am)),
                (f"{sub}agreement-matrix.json", render_agreement_matrix_json(am)),
            ]
        )

        from .root_cause import (
            build_root_cause,
            load_labels,
            render_root_cause_html,
            render_root_cause_json,
        )

        case_runs = [r for r in (runs or []) if r.case_id == case_id]
        if not case_runs and not runs:
            from .runs import build_runs

            case_runs = [r for r in build_runs(ev.records) if r.case_id == case_id]

        labels = load_labels(case_id, suite=suite, records=ev.records)
        rcm = build_root_cause(case_id, case_runs, ev.records, suite=suite, labels=labels)
        files.extend(
            [
                (f"{sub}root-cause.html", render_root_cause_html(rcm)),
                (f"{sub}root-cause.json", render_root_cause_json(rcm)),
            ]
        )

        if suite is None:
            if not any(f"case {case_id}: malformed" in n for n in notes):
                notes.append(f"case {case_id}: no tasks.yaml, task and error matrices skipped")
            continue

        tm = build_task_matrix(case_id, ev.records, suite)
        em = build_error_matrix(case_id, ev.records, suite)
        files.extend(
            [
                (f"{sub}task-matrix.html", render_task_matrix_html(tm)),
                (f"{sub}task-matrix.json", render_task_matrix_json(tm)),
                (f"{sub}error-matrix.html", render_error_matrix_html(em)),
                (f"{sub}error-matrix.json", render_error_matrix_json(em)),
            ]
        )
    return files
