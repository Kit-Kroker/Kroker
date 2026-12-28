"""SC-rollup renderers (markdown, HTML, JSON).

Moved verbatim from sc_rollup.py in 026 T006: that module crossed its
470-line plan budget once the no-summary accounting landed, and the plan's
stated contingency is exactly this move (render-only code, its own seam).
sc_rollup re-exports the three render functions lazily (PEP 562) so
every existing import site — `from .sc_rollup import render_sc_rollup_*`
— keeps working; a module-level re-export would cycle, since the
renderers need sc_rollup's own MIN_RUNS.
"""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

from .sc_rollup import MIN_RUNS

if TYPE_CHECKING:  # annotations only: no runtime import cycle
    from .sc_rollup import QuestionGroup, QuestionPoint, SCRollup


def render_sc_rollup_json(r: SCRollup) -> str:
    return r.model_dump_json(indent=2)


def _fmt(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate:.2f}"


def _mins(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1f}"


def _sc2_companions_line(r: SCRollup) -> str:
    e = r.sc2_extra
    return (
        f"SC-2 companions: human-touched median {_mins(e.human_touched_median_min)} "
        f"and max {_mins(e.human_touched_max_min)} min; "
        f"uncapped wait median {_mins(e.wait_median_min)} min; "
        f"{e.zero_runs} zero-interaction runs (measured); "
        f"gate policy mix: {r.policy_mix or 'none'}."
    )


# ------------------------------------------------ 030 questions series
#
# FR-008: the series and the comparison appear in all three formats. The
# rules and the reader texts are 030 data-model section 1. The JSON dump
# carries the series, the comparison and the note as model fields; only
# the two markup renderers need code here.


# "What a reader sees when there is no difference" (data-model §1), in
# the order the cases are checked.
_NO_OFF = "no memory-off runs"
_NO_ON = "no memory-on runs"
_NA_SIDE = "n/a: fewer than 5 runs on a side"
_NOT_COMPARED = "case unknown, not compared"

_QUESTIONS_HEADER = "Questions per run, grouped by case, arm and clarifier model:"


def _difference_text(g: QuestionGroup) -> str:
    """The comparison's tail: the signed difference, or the one reader
    text that says why there is none."""
    if g.case_id == "unknown":
        return _NOT_COMPARED
    if g.on.n == 0:
        return _NO_ON
    if g.off.n == 0:
        return _NO_OFF
    if g.on.mean is None or g.off.mean is None:
        return _NA_SIDE
    return f"{g.difference:+.2f} (off minus on; positive = fewer questions with memory)"


def _comparison_line(g: QuestionGroup) -> str:
    """Counts are always shown (FR-005); mean/median follow the floor."""
    return (
        f"comparison: on: n={g.on.n} mean {_fmt(g.on.mean)} median {_fmt(g.on.median)}; "
        f"off: n={g.off.n} mean {_fmt(g.off.mean)} median {_fmt(g.off.median)}; "
        f"difference {_difference_text(g)}"
    )


def _point_line(p: QuestionPoint) -> str:
    """FR-001: run, position, memory flag and question count, one line."""
    return (
        f"- {'on' if p.memory_enabled else 'off'}#{p.position} {p.run_id}: {p.questions} questions"
    )


def _questions_section_markdown(r: SCRollup) -> list[str]:
    if not r.question_groups and not r.questions_unmeasured:
        return []
    out = ["", _QUESTIONS_HEADER, ""]
    for g in r.question_groups:
        out.append(f"group {g.case_id} / {g.arm} / {g.clarify_model}:")
        out += [_point_line(p) for p in g.points]
        out.append(_comparison_line(g))
    out += [f"not measured: {u.run_id}: {u.reason}" for u in r.questions_unmeasured]
    out += ["", r.questions_note]
    return out


def _questions_section_html(r: SCRollup) -> str:
    if not r.question_groups and not r.questions_unmeasured:
        return ""
    parts = [f"<h2>{escape(_QUESTIONS_HEADER)}</h2>"]
    for g in r.question_groups:
        items = "".join(f"<li>{escape(_point_line(p)[2:])}</li>" for p in g.points)
        parts.append(
            f"<div><b>group {escape(g.case_id)} / {escape(g.arm)} / "
            f"{escape(g.clarify_model)}</b><ul>{items}</ul>"
            f"<p>{escape(_comparison_line(g))}</p></div>"
        )
    if r.questions_unmeasured:
        un = "".join(
            f"<li>not measured: {escape(u.run_id)}: {escape(u.reason)}</li>"
            for u in r.questions_unmeasured
        )
        parts.append(f"<ul>{un}</ul>")
    parts.append(f"<p>{escape(r.questions_note)}</p>")
    return "".join(parts)


def render_sc_rollup_markdown(r: SCRollup) -> str:
    """ASCII only (report.py:70-74)."""
    lines = [
        "",
        "## Success criteria",
        "",
        f"{r.summary_runs} of {r.selection_runs} runs left a run summary",
    ]
    if r.roots_line:
        lines.append(r.roots_line)
    lines += [
        "",
        f"Rates below n={MIN_RUNS} render n/a rather than a percentage.",
        "",
        "| criterion | measure | rate | n | target | |",
        "|---|---|---|---|---|---|",
    ]
    for x in r.rates:
        flag = "PROXY" if x.proxy else ""
        tail = " ".join(p for p in (flag, x.ci95) if p)
        lines.append(
            f"| {x.criterion} | {x.label} | {_fmt(x.rate)} | n={x.n} | {x.target} | {tail} |"
        )
    if r.sc4_series:
        lines += ["", "SC-4 series (human-answered fraction, by run order):", ""]
        lines += [f"- {p.index}: {p.run_id} {p.human_rate:.2f}" for p in r.sc4_series]
    lines += _questions_section_markdown(r)
    lines += ["", "Definitions:", ""]
    lines += [f"- **{x.criterion}**: {x.note}" for x in r.rates if x.note]
    # 025 (FR-013/015): the SC-2 companions and the evidence tier ride the
    # same section in every renderer.
    lines += ["", _sc2_companions_line(r)]
    if r.evidence_tier:
        lines += [f"Evidence tier: {r.evidence_tier}."]
    # FR-024: provenance renders only when broken — a clean fleet shows no
    # commit noise, a broken one shows the set and the flag.
    if r.commit_flag:
        lines += [
            "",
            f"Commit set: {'+'.join(sorted(r.commits))}. FLAG: {r.commit_flag}.",
        ]
    if r.pre012_records:
        lines += ["", f"includes {r.pre012_records} pre-012 records (untrusted)"]
    return "\n".join(lines) + "\n"


def render_sc_rollup_html(r: SCRollup) -> str:
    rows = "".join(
        f"<tr><th>{escape(x.criterion)}</th><td>{escape(x.label)}</td>"
        f"<td>{_fmt(x.rate)}</td><td>{x.n}</td>"
        f"<td>{escape(x.target)}</td>"
        f"<td>{escape(' '.join(p for p in ('PROXY' if x.proxy else '', x.ci95) if p))}</td></tr>"
        for x in r.rates
    )
    notes = "".join(
        f"<li><b>{escape(x.criterion)}</b>: {escape(x.note)}</li>" for x in r.rates if x.note
    )
    untrusted = (
        f"<p>includes {r.pre012_records} pre-012 records (untrusted)</p>"
        if r.pre012_records
        else ""
    )
    tier = f"<p>Evidence tier: {escape(r.evidence_tier)}</p>" if r.evidence_tier else ""
    commit_html = (
        f"<p>Commit set: {escape('+'.join(sorted(r.commits)))}. FLAG: {escape(r.commit_flag)}.</p>"
        if r.commit_flag
        else ""
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Success criteria</title>
<style>
body{{font:14px system-ui,sans-serif;margin:2rem;color:#111}}
h1{{font-size:1.3rem}}
table{{border-collapse:collapse;margin:.5rem 0}}
td,th{{border:1px solid #ccc;padding:.3rem .6rem;text-align:center}}
th{{background:#f3f3f3}} li{{margin:.3rem 0}}
</style></head><body>
<h1>Success criteria</h1>
<p>{r.summary_runs} of {r.selection_runs} runs left a run summary</p>
{f"<p>{escape(r.roots_line)}</p>" if r.roots_line else ""}
<p>Rates below n={MIN_RUNS} render n/a rather than a percentage: a single
run displaying 100% would be quoted as a result.</p>
<table><tr><th>criterion</th><th>measure</th><th>rate</th><th>n</th>
<th>target</th><th></th></tr>{rows}</table>
<p>{escape(_sc2_companions_line(r))}</p>
{_questions_section_html(r)}{tier}{commit_html}<h2>Definitions</h2><ul>{notes}</ul>{untrusted}
</body></html>"""
