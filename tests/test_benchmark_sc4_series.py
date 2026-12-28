"""030 T002 (RED): the SC-4 questions-per-run series on SCRollup.

Rules are data-model.md section 1 (authoritative). The tests assert on
the rollup's new attributes (question_groups, questions_unmeasured), so
they fail with AttributeError until T003 lands -- except the guard test,
which must stay green before and after.
"""

import json
import re
from datetime import UTC, datetime, timedelta
from html import escape

import pytest

from sdlc.benchmarks.evidence import NoSummaryRun
from sdlc.benchmarks.models import (
    BenchmarkOutcome,
    BenchmarkRecord,
    BenchmarkScope,
    QualityScore,
    SpeedBag,
)
from sdlc.benchmarks.sc_rollup import (
    SCRollup,
    build_sc_rollup,
    render_sc_rollup_html,
    render_sc_rollup_json,
    render_sc_rollup_markdown,
)
from sdlc.core.models import ClarificationOutcome, HarnessKind, RunSummary, StageOutcome

T = datetime(2026, 8, 3, 10, tzinfo=UTC)
_UNMEASURED_REASON = "ended before clarify finished"


def _summary(
    run_id,
    offset,
    *,
    questions=0,
    memory_enabled=False,
    clarify_outcome=None,
    outcome="deployed:pr",
    answers=("human", "suggested", "unanswered"),
):
    """A summary with `questions` clarifications (answers cycle through
    `answers`, so answered and unanswered questions both count) and, when
    `clarify_outcome` is given, one `clarify` stage line."""
    stages = []
    if clarify_outcome is not None:
        stages.append(
            StageOutcome(
                stage="clarify",
                role="clarify",
                outcome=clarify_outcome,
                duration_s=0.0,
            )
        )
    clars = [
        ClarificationOutcome(
            question_id=f"{run_id}-q{i}",
            question="q?",
            answered_by=answers[i % len(answers)],
        )
        for i in range(questions)
    ]
    started = T + timedelta(minutes=offset)
    return RunSummary(
        run_id=run_id,
        mode="greenfield",
        outcome=outcome,
        terminal_stage="deploy",
        started_at=started,
        ended_at=started,
        duration_s=0.0,
        stages=stages,
        clarifications=clars,
        memory_enabled=memory_enabled,
    )


def _rec(run_id, case_id="c1", arm="a1"):
    """One benchmark record that gives the run its case and arm. A code
    record, so it does not imply a clarify stage ran."""
    return BenchmarkRecord(
        run_id=run_id,
        bench_run_id="b1",
        case_id=case_id,
        scope=BenchmarkScope.TASK_ATTEMPT,
        stage="code",
        task_id="t1",
        attempt=0,
        role="dev",
        harness=HarnessKind.OPENCODE,
        model="m",
        quality=QualityScore(score=1.0, judge="contract"),
        speed=SpeedBag(wall_clock_s=1.0, started_at=T, ended_at=T + timedelta(seconds=1)),
        outcome=BenchmarkOutcome.PASS,
        fix_attempts=0,
        arm=arm,
    )


# Round 027 as the brief gives it: 5 memory-on runs (6, 6, 7, 9, 8) and
# 2 memory-off runs (8, 10), all one case, interleaved in start order.
_ROUND_027 = [
    (True, 6),
    (False, 8),
    (True, 6),
    (True, 7),
    (False, 10),
    (True, 9),
    (True, 8),
]


# ------------------------------------------------ 1. round 027 counts


def test_round_027_series_is_in_start_order_with_side_local_positions():
    summaries = [
        _summary(f"r{i}", offset=i, questions=q, memory_enabled=on)
        for i, (on, q) in enumerate(_ROUND_027)
    ]
    records = [_rec(s.run_id) for s in summaries]
    # Fed in REVERSE start order: the builder, not the input order, sorts.
    rollup = build_sc_rollup(list(reversed(summaries)), records)

    assert len(rollup.question_groups) == 1
    group = rollup.question_groups[0]
    assert group.case_id == "c1"
    assert group.arm == "a1"

    points = group.points
    assert [p.run_id for p in points] == [f"r{i}" for i in range(7)]
    assert [p.questions for p in points] == [6, 8, 6, 7, 10, 9, 8]
    assert [p.memory_enabled for p in points] == [on for on, _ in _ROUND_027]

    # Positions count within their own side, not across the group.
    assert [p.position for p in points if p.memory_enabled] == [1, 2, 3, 4, 5]
    assert [p.position for p in points if not p.memory_enabled] == [1, 2]

    assert group.on.n == 5
    assert group.off.n == 2
    assert rollup.questions_unmeasured == []


# ------------------------------------------ 2. zero questions, clarify pass


def test_zero_questions_with_a_passed_clarify_stage_is_measured_as_zero():
    summaries = [_summary("r0", offset=0, questions=0, clarify_outcome="pass")]
    rollup = build_sc_rollup(summaries, [_rec("r0")])

    assert len(rollup.question_groups) == 1
    points = rollup.question_groups[0].points
    assert [(p.run_id, p.questions) for p in points] == [("r0", 0)]
    assert rollup.questions_unmeasured == []


# ----------------------------- 3. the four rows of "Is a run measured?"


def test_row_1_no_summary_is_unmeasured_with_its_terminal_class():
    no_summary = [NoSummaryRun(run_id="rx", case_id="c1", terminal_class="crashed")]
    rollup = build_sc_rollup([], [_rec("rx")], no_summary=no_summary)

    assert len(rollup.questions_unmeasured) == 1
    unmeasured = rollup.questions_unmeasured[0]
    assert unmeasured.run_id == "rx"
    assert unmeasured.case_id == "c1"
    assert unmeasured.reason == "crashed"
    assert all(p.run_id != "rx" for g in rollup.question_groups for p in g.points)


def test_row_2_at_least_one_question_is_measured():
    summaries = [_summary("r0", offset=0, questions=1, clarify_outcome="fail")]
    rollup = build_sc_rollup(summaries, [_rec("r0")])

    points = [p for g in rollup.question_groups for p in g.points]
    assert [(p.run_id, p.questions) for p in points] == [("r0", 1)]
    assert rollup.questions_unmeasured == []


def test_row_3_passed_clarify_stage_with_no_questions_is_measured_as_zero():
    summaries = [_summary("r0", offset=0, questions=0, clarify_outcome="pass")]
    rollup = build_sc_rollup(summaries, [_rec("r0")])

    points = [p for g in rollup.question_groups for p in g.points]
    assert [(p.run_id, p.questions) for p in points] == [("r0", 0)]
    assert rollup.questions_unmeasured == []


@pytest.mark.parametrize(
    "clarify_outcome",
    [None, "fail"],
    ids=["no-clarify-stage", "clarify-stage-failed"],
)
def test_row_4_anything_else_is_unmeasured_ended_before_clarify(clarify_outcome):
    summaries = [_summary("r0", offset=0, questions=0, clarify_outcome=clarify_outcome)]
    rollup = build_sc_rollup(summaries, [_rec("r0")])

    assert all(p.run_id != "r0" for g in rollup.question_groups for p in g.points)
    assert len(rollup.questions_unmeasured) == 1
    unmeasured = rollup.questions_unmeasured[0]
    assert unmeasured.run_id == "r0"
    assert unmeasured.case_id == "c1"
    assert unmeasured.reason == _UNMEASURED_REASON


# ------------------------------------------------ 4. guard: old JSON loads


def test_stored_scrollup_json_without_the_new_fields_still_loads():
    """Green now and later: a report written before 030 has only today's
    fields. It must load, and the new fields take their defaults."""
    legacy = {
        "rates": [
            {
                "criterion": "SC-4",
                "label": "clarifications a human had to answer",
                "rate": None,
                "n": 2,
                "target": "<0.10 by run 10",
                "proxy": True,
                "note": "PROXY",
            }
        ],
        "sc4_series": [{"index": 0, "run_id": "r0", "human_rate": 0.5}],
        "summary_runs": 2,
        "selection_runs": 2,
        "policy_mix": "soft",
        "evidence_tier": None,
        "commits": ["aaa"],
        "commit_flag": "",
        "no_summary": [],
        "excluded_smoke": [],
        "roots": None,
        "roots_line": "",
    }
    loaded = SCRollup.model_validate_json(json.dumps(legacy))

    assert [r.criterion for r in loaded.rates] == ["SC-4"]
    assert [p.run_id for p in loaded.sc4_series] == ["r0"]
    assert getattr(loaded, "question_groups", []) == []
    assert getattr(loaded, "questions_unmeasured", []) == []


# ============================================================================
# 030 T002 edge cases (chaos / edge-case QA). Appended section: group keys,
# missing benchmark records, commit provenance, clarifier-model fallbacks,
# the SC-003 accounting and empty input. Rules are data-model.md section 1.
# ============================================================================


def _with_commit(record, commit):
    """A copy of a record that carries a kroker_commit (None = pre-012)."""
    return record.model_copy(update={"kroker_commit": commit})


def _clarify_rec(run_id, model, case_id="c1", arm="a1"):
    """The run's clarify record: stage and role 'clarify', the given model.
    It carries the same case and arm as the code record, so either can name
    the run's case and arm."""
    return _rec(run_id, case_id, arm).model_copy(
        update={
            "stage": "clarify",
            "role": "clarify",
            "model": model,
            "task_id": None,
            "attempt": None,
        }
    )


# ------------------------------------- A1. groups: case x arm x clarifier model


def test_two_cases_two_arms_two_models_make_three_separate_groups():
    # Each axis is varied against the shared baseline ("c1", "a1", "cm1")
    # ON ITS OWN, so omitting any one of the three from the group key
    # fails the test: g2 varies only the case, g3 only the arm, g4 only
    # the clarifier model.
    rows = [
        ("g1", 0, "c1", "a1", "cm1"),
        ("g2", 1, "c2", "a1", "cm1"),
        ("g3", 2, "c1", "a2", "cm1"),
        ("g4", 3, "c1", "a1", "cm2"),
    ]
    summaries = [_summary(rid, offset=off, questions=1) for rid, off, *_ in rows]
    records = []
    for rid, _off, case, arm, model in rows:
        records += [_rec(rid, case, arm), _clarify_rec(rid, model, case, arm)]
    rollup = build_sc_rollup(summaries, records)

    keys = [(g.case_id, g.arm, g.clarify_model) for g in rollup.question_groups]
    assert keys == [
        ("c1", "a1", "cm1"),
        ("c1", "a1", "cm2"),
        ("c1", "a2", "cm1"),
        ("c2", "a1", "cm1"),
    ]
    assert [[p.run_id for p in g.points] for g in rollup.question_groups] == [
        ["g1"],
        ["g4"],
        ["g3"],
        ["g2"],
    ]


@pytest.mark.parametrize(
    ("record_model", "role_model", "expected"),
    [
        ("cm1", None, "cm1"),
        (None, "cm2", "cm2"),
        ("cm1", "cm2", "cm1"),
        (None, None, "unknown"),
    ],
    ids=["clarify-record", "summary-role", "record-beats-role", "neither"],
)
def test_clarifier_model_is_record_then_summary_role_then_unknown(
    record_model, role_model, expected
):
    from sdlc.core.models import RoleUsage

    summary = _summary("r0", offset=0, questions=1)
    if role_model is not None:
        summary = summary.model_copy(
            update={"roles": [RoleUsage(role="clarify", model=role_model)]}
        )
    records = [_rec("r0")]
    if record_model is not None:
        records.append(_clarify_rec("r0", record_model))
    rollup = build_sc_rollup([summary], records)

    assert [g.clarify_model for g in rollup.question_groups] == [expected]


# ------------------------------------------- A2. no benchmark record: unknown


def test_run_without_a_benchmark_record_is_its_own_unknown_group():
    summaries = [
        _summary("r0", offset=0, questions=1),
        _summary("orphan", offset=1, questions=2),
    ]
    rollup = build_sc_rollup(summaries, [_rec("r0")])

    unknown = [g for g in rollup.question_groups if g.case_id == "unknown"]
    assert len(unknown) == 1
    assert unknown[0].arm == "unknown"
    assert [p.run_id for p in unknown[0].points] == ["orphan"]
    assert unknown[0].difference is None

    known = [g for g in rollup.question_groups if g.case_id == "c1"]
    assert [p.run_id for g in known for p in g.points] == ["r0"]


def test_unknown_case_is_not_compared_even_with_five_runs_a_side():
    # Five against five meets the n floor, so a None difference can only
    # come from the unknown case, not from the floor.
    summaries = [
        _summary(f"on{i}", offset=i, questions=5 + i, memory_enabled=True) for i in range(5)
    ] + [_summary(f"off{i}", offset=10 + i, questions=8, memory_enabled=False) for i in range(5)]
    rollup = build_sc_rollup(summaries, [])

    assert len(rollup.question_groups) == 1
    group = rollup.question_groups[0]
    assert (group.case_id, group.arm) == ("unknown", "unknown")
    assert group.on.n == 5
    assert group.off.n == 5
    assert group.on.mean is not None
    assert group.off.mean is not None
    assert group.difference is None


# ------------------------------------------- A3. commits: mixed or unknown


def test_group_with_two_distinct_commits_carries_both_and_a_flag():
    summaries = [_summary("r0", offset=0, questions=1), _summary("r1", offset=1, questions=2)]
    records = [_with_commit(_rec("r0"), "aaa111"), _with_commit(_rec("r1"), "bbb222")]
    rollup = build_sc_rollup(summaries, records)

    assert len(rollup.question_groups) == 1
    group = rollup.question_groups[0]
    assert group.commits == {"aaa111", "bbb222"}
    assert group.commit_flag != ""
    assert "aaa111" in group.commit_flag
    assert "bbb222" in group.commit_flag


def test_group_with_a_run_that_has_no_commit_is_flagged_unknown():
    # r1 has a record, but the record carries no kroker_commit (pre-012 shape).
    summaries = [_summary("r0", offset=0, questions=1), _summary("r1", offset=1, questions=2)]
    records = [_with_commit(_rec("r0"), "aaa111"), _rec("r1")]
    rollup = build_sc_rollup(summaries, records)

    assert len(rollup.question_groups) == 1
    group = rollup.question_groups[0]
    assert group.commits == {"aaa111"}
    assert group.commit_flag != ""
    assert "unknown" in group.commit_flag


def test_group_with_one_known_commit_everywhere_has_no_flag():
    summaries = [_summary("r0", offset=0, questions=1), _summary("r1", offset=1, questions=2)]
    records = [_with_commit(_rec("r0"), "aaa111"), _with_commit(_rec("r1"), "aaa111")]
    rollup = build_sc_rollup(summaries, records)

    group = rollup.question_groups[0]
    assert group.commits == {"aaa111"}
    assert group.commit_flag == ""


# ----------------------------------------- A4. SC-003: each run in one place


def test_every_input_run_is_in_exactly_one_place():
    from collections import Counter

    summaries = [
        _summary("measured", offset=0, questions=3),
        _summary("zero-pass", offset=1, questions=0, clarify_outcome="pass"),
        _summary("ended-early", offset=2, questions=0),
        _summary("rejected-plan", offset=3, questions=0, clarify_outcome="fail"),
    ]
    no_summary = [NoSummaryRun(run_id="no-summary", case_id="c1", terminal_class="crashed")]
    records = [_rec(s.run_id) for s in summaries] + [_rec("no-summary")]
    rollup = build_sc_rollup(summaries, records, no_summary=no_summary)

    measured = [p.run_id for g in rollup.question_groups for p in g.points]
    unmeasured = [u.run_id for u in rollup.questions_unmeasured]
    inputs = [s.run_id for s in summaries] + [x.run_id for x in no_summary]

    assert Counter(measured + unmeasured) == Counter(inputs)
    assert sorted(measured) == ["measured", "zero-pass"]
    assert sorted(unmeasured) == ["ended-early", "no-summary", "rejected-plan"]


# ------------------------------------------------------ A5. empty input


def test_empty_input_gives_empty_question_series():
    rollup = build_sc_rollup([], [])

    assert rollup.question_groups == []
    assert rollup.questions_unmeasured == []


# ------------------------------------- B. 030 T004 (RED): rendering
#
# T003 already holds the series, the comparison and the unmeasured runs in the
# data, so the data-level checks pass. These assert what the three renderers
# SHOW. The format is free beyond what is asserted: Markdown is checked one
# line at a time, HTML and JSON by a window after the run id.

_FIXED_TEXT = (
    '"on" means memory was switched on; the first memory-on run usually has '
    "nothing to recall and is included; fewer questions is not proof of fewer "
    "repeated questions."
)
_SPECIAL_ID = "r<0>&x"
_NA_SIDE = "n/a: fewer than 5 runs on a side"
_SC4_NAME = "questions-per-run series"
_SC4_CAVEAT = "not literal repeat detection"


def _build(on_qs, off_qs, *, special_on_id=False, early=False):
    """Interleaved on/off runs in start order. `early` adds a run that ended
    before clarify: no questions and no clarify stage."""
    on_ids = [f"on-{i}" for i in range(len(on_qs))]
    off_ids = [f"off-{i}" for i in range(len(off_qs))]
    if special_on_id and on_ids:
        on_ids[0] = _SPECIAL_ID
    runs = []
    for k in range(max(len(on_qs), len(off_qs))):
        if k < len(on_qs):
            runs.append((on_ids[k], True, on_qs[k]))
        if k < len(off_qs):
            runs.append((off_ids[k], False, off_qs[k]))
    summaries = [
        _summary(rid, offset=i, questions=q, memory_enabled=on)
        for i, (rid, on, q) in enumerate(runs)
    ]
    if early:
        summaries.append(_summary("r-early", offset=len(runs)))
    records = [_rec(s.run_id) for s in summaries]
    return summaries, records, runs


def _rendered(summaries, records):
    rollup = build_sc_rollup(summaries, records)
    return {
        "markdown": render_sc_rollup_markdown(rollup),
        "html": render_sc_rollup_html(rollup),
        "json": render_sc_rollup_json(rollup),
    }


def _anchor(fmt, run_id):
    """The run id as it is written in the given format."""
    return escape(run_id) if fmt == "html" else run_id


def _line_has(text, anchor, pattern):
    """Markdown: one line holds both the anchor and the pattern."""
    return any(anchor in line and re.search(pattern, line) for line in text.splitlines())


def _near(text, anchor, pattern, *, strip_tags, window=160):
    """HTML and JSON: the pattern appears within `window` characters after
    the anchor. Tags read as spaces in HTML only (a JSON run id may hold '<')."""
    flat = re.sub(r"<[^>]+>", " ", text) if strip_tags else text
    return any(
        re.search(pattern, flat[m.start() : m.start() + window])
        for m in re.finditer(re.escape(anchor), flat)
    )


def _check_in(fmt, text, anchor, pattern):
    if fmt == "markdown":
        return _line_has(text, anchor, pattern)
    return _near(text, anchor, pattern, strip_tags=fmt == "html")


def _json_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _json_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _json_strings(v)


# --- B1. the comparison line (markdown) ---------------------------------


def _without_floor_line(md):
    """The 'Rates below n=5 ...' header names the floor with 'n=5' too, so
    the side counts are read from every other line."""
    return "\n".join(x for x in md.splitlines() if not x.startswith("Rates below"))


def test_markdown_five_against_five_shows_counts_means_medians_and_difference():
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9])
    md = render_sc_rollup_markdown(build_sc_rollup(summaries, records))
    # Ten runs make every rate n=10, so "n=5" can only be the two sides.
    assert _without_floor_line(md).count("n=5") >= 2
    assert "7.2" in md  # memory-on mean: 36 / 5
    assert "9.0" in md  # memory-off mean: 45 / 5
    assert re.search(r"median[^\n]*\b7(\.0)?\b", md)  # memory-on median
    assert re.search(r"median[^\n]*\b9(\.0)?\b", md)  # memory-off median
    assert "1.8" in md  # difference = off.mean - on.mean = 9.0 - 7.2


def test_markdown_five_against_two_shows_both_counts_and_the_na_reason():
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10])  # round 027's shape
    md = _without_floor_line(render_sc_rollup_markdown(build_sc_rollup(summaries, records)))
    assert "n=5" in md and "n=2" in md
    assert _NA_SIDE in md


def test_markdown_four_against_five_shows_both_counts_and_the_na_reason():
    summaries, records, _ = _build([6, 6, 7, 9], [8, 10, 8, 10, 9])
    md = _without_floor_line(render_sc_rollup_markdown(build_sc_rollup(summaries, records)))
    assert "n=4" in md and "n=5" in md
    assert _NA_SIDE in md


# --- B2. the three formats show the new content --------------------------


@pytest.mark.parametrize("fmt", ["markdown", "html", "json"])
def test_each_format_shows_the_series_run_by_run(fmt):
    summaries, records, runs = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9], special_on_id=True)
    text = _rendered(summaries, records)[fmt]
    for run_id, _on, questions in runs:
        assert _check_in(fmt, text, _anchor(fmt, run_id), rf"\b{questions}\b"), (
            f"{fmt}: {run_id} with {questions} questions is not shown"
        )


@pytest.mark.parametrize("fmt", ["markdown", "html", "json"])
def test_each_format_shows_the_unmeasured_run_with_its_reason(fmt):
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10], early=True)
    text = _rendered(summaries, records)[fmt]
    assert _check_in(fmt, text, "r-early", re.escape(_UNMEASURED_REASON)), fmt


@pytest.mark.parametrize("fmt", ["markdown", "html", "json"])
def test_each_format_carries_the_fixed_text_beside_the_comparison(fmt):
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9])
    text = _rendered(summaries, records)[fmt]
    if fmt == "json":
        assert _FIXED_TEXT in set(_json_strings(json.loads(text)))
    elif fmt == "html":
        assert escape(_FIXED_TEXT) in text
    else:
        assert _FIXED_TEXT in text


def test_markdown_stays_ascii_with_the_new_content():
    summaries, records, _ = _build(
        [6, 6, 7, 9, 8], [8, 10, 8, 10, 9], special_on_id=True, early=True
    )
    _rendered(summaries, records)["markdown"].encode("ascii")


def test_html_escapes_the_run_id_in_the_series():
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9], special_on_id=True)
    html_text = render_sc_rollup_html(build_sc_rollup(summaries, records))
    assert "r&lt;0&gt;&amp;x" in html_text
    assert _SPECIAL_ID not in html_text


# --- B3. the SC-4 note names the series and keeps its caveat -------------


@pytest.mark.parametrize("source", ["model", "markdown", "html", "json"])
def test_sc4_note_names_the_series_and_keeps_the_caveat(source):
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9])
    rollup = build_sc_rollup(summaries, records)
    if source == "model":
        text = next(r for r in rollup.rates if r.criterion == "SC-4").note
    else:
        text = _rendered(summaries, records)[source]
    assert _SC4_NAME in text, source
    assert _SC4_CAVEAT in text, source


# ============================================================================
# C. 030 T004 edge cases (chaos / edge-case QA): the reader texts beside the
# comparison, the floor boundary and the sign of the difference. Texts are
# data-model.md section 1 ("What a reader sees when there is no difference"
# and "Fixed text beside the comparison"). Markdown and HTML must show them;
# JSON is structured data and is not asserted here. Helpers from section B
# are reused. One guard test (empty rollup) is green now and must stay green.
# ============================================================================

_NO_OFF = "no memory-off runs"
_NO_ON = "no memory-on runs"
_NOT_COMPARED = "case unknown, not compared"
_DIFF_BUSY = [9, 10, 9, 10, 9]  # mean 9.4
_DIFF_QUIET = [7, 7, 7, 7, 7]  # mean 7.0; off minus on = 2.4


def _shown(fmt, text):
    """What a reader sees: HTML with its tags read as spaces."""
    return re.sub(r"<[^>]+>", " ", text) if fmt == "html" else text


def _signed_2_4(text, sign):
    """The difference 2.4, with its sign. The lookbehinds stop a bare count
    ('n=2', a table cell) or the other sign from matching."""
    positive = r"(?<![\w.\-])\+?2\.4(?:0)?(?!\d)"
    negative = r"(?<![\w.])-2\.4(?:0)?(?!\d)"
    wanted, unwanted = (positive, negative) if sign == "+" else (negative, positive)
    return bool(re.search(wanted, text)) and not re.search(unwanted, text)


# --- C1. one side only: the reader is told which side is missing -----------


@pytest.mark.parametrize("fmt", ["markdown", "html"])
def test_memory_on_only_says_no_memory_off_runs(fmt):
    summaries, records, _ = _build([6, 6, 7, 9, 8], [])
    text = _shown(fmt, _rendered(summaries, records)[fmt])
    assert _NO_OFF in text
    assert _NO_ON not in text


@pytest.mark.parametrize("fmt", ["markdown", "html"])
def test_memory_off_only_says_no_memory_on_runs(fmt):
    summaries, records, _ = _build([], [8, 10, 8, 10, 9])
    text = _shown(fmt, _rendered(summaries, records)[fmt])
    assert _NO_ON in text
    assert _NO_OFF not in text


# --- C2. unknown case: shown as not compared, even with five runs a side --


@pytest.mark.parametrize("fmt", ["markdown", "html"])
def test_unknown_case_says_not_compared_even_with_five_a_side(fmt):
    # No records at all: every run is in the 'unknown' case. Five a side
    # meets the floor, so the text comes from the case, not from n.
    summaries, _, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9])
    text = _shown(fmt, _rendered(summaries, [])[fmt])
    assert _NOT_COMPARED in text


# --- C3. the floor boundary: exactly 5 a side renders, under 5 shows n/a ---


@pytest.mark.parametrize("fmt", ["markdown", "html"])
def test_five_a_side_is_at_the_floor_so_the_means_show_and_no_floor_text(fmt):
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9])
    text = _shown(fmt, _rendered(summaries, records)[fmt])
    assert _NA_SIDE not in text
    assert "7.2" in text  # memory-on mean: 36 / 5
    assert "9.0" in text  # memory-off mean: 45 / 5


@pytest.mark.parametrize(
    ("on_qs", "off_qs"),
    [([6, 6, 7, 9], [8, 10, 8, 10]), ([6, 6, 7, 9, 8], [8, 10, 8, 10])],
    ids=["four-a-side", "five-against-four"],
)
@pytest.mark.parametrize("fmt", ["markdown", "html"])
def test_under_the_floor_shows_the_floor_text_and_the_short_count(on_qs, off_qs, fmt):
    summaries, records, _ = _build(on_qs, off_qs)
    text = _shown(fmt, _rendered(summaries, records)[fmt])
    assert _NA_SIDE in text
    # Every rate has n=8 or n=9 here, so "n=4" can only be the short side.
    assert "n=4" in text


# --- C4. the sign: the difference is off minus on -------------------------


@pytest.mark.parametrize("direction", ["fewer-with-memory", "more-with-memory"])
@pytest.mark.parametrize("fmt", ["markdown", "html"])
def test_difference_is_off_minus_on_with_its_sign(direction, fmt):
    if direction == "fewer-with-memory":
        on_qs, off_qs, sign = _DIFF_QUIET, _DIFF_BUSY, "+"  # 9.4 - 7.0 is off-on
    else:
        on_qs, off_qs, sign = _DIFF_BUSY, _DIFF_QUIET, "-"  # 7.0 - 9.4 is off-on
    summaries, records, _ = _build(on_qs, off_qs)
    text = _shown(fmt, _rendered(summaries, records)[fmt])
    assert _signed_2_4(text, sign), f"{fmt}: expected a {sign}2.4 difference"


# --- C5. guard: an empty rollup renders and invents no comparison ----------


@pytest.mark.parametrize("fmt", ["markdown", "html", "json"])
def test_empty_rollup_renders_without_inventing_a_comparison(fmt):
    """Guard, green now and later: nothing to compare must not crash and
    must not invent a comparison or a floor line."""
    text = _rendered([], [])[fmt]
    assert text
    for phrase in (_NO_OFF, _NO_ON, _NOT_COMPARED, _NA_SIDE):
        assert phrase not in text, f"{fmt}: {phrase!r} on an empty rollup"


# ============================================================================
# D. 030 T004 reviewer fixes: the comparison pinned in the MODEL (green
# since T003, kept as regression pins) and in JSON and HTML, which only
# Markdown asserted before.
# ============================================================================


def test_model_five_against_five_has_means_medians_and_difference():
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9])
    group = build_sc_rollup(summaries, records).question_groups[0]
    assert group.on.n == 5 and group.off.n == 5
    assert group.on.mean == pytest.approx(7.2)  # 36 / 5
    assert group.off.mean == pytest.approx(9.0)  # 45 / 5
    assert group.on.median == 7
    assert group.off.median == 9
    assert group.difference == pytest.approx(1.8)  # off.mean - on.mean


@pytest.mark.parametrize(
    ("on_qs", "off_qs"),
    [([6, 6, 7, 9, 8], [8, 10]), ([6, 6, 7, 9], [8, 10, 8, 10, 9])],
    ids=["five-against-two", "four-against-five"],
)
def test_model_side_below_the_floor_gives_no_means_and_no_difference(on_qs, off_qs):
    group = build_sc_rollup(*_build(on_qs, off_qs)[:2]).question_groups[0]
    short = group.on if len(on_qs) < 5 else group.off
    long_side = group.off if len(on_qs) < 5 else group.on
    assert short.n < 5
    assert short.mean is None and short.median is None
    assert long_side.mean is not None and long_side.median is not None
    assert group.difference is None


def test_json_shows_the_comparison_for_both_sides():
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9])
    data = json.loads(_rendered(summaries, records)["json"])
    (group,) = data["question_groups"]
    assert group["on"]["n"] == 5 and group["off"]["n"] == 5
    assert group["on"]["mean"] == pytest.approx(7.2)
    assert group["off"]["mean"] == pytest.approx(9.0)
    assert group["on"]["median"] == 7
    assert group["off"]["median"] == 9
    assert group["difference"] == pytest.approx(1.8)


def test_json_shows_the_floor_as_nulls_with_the_counts_still_there():
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10])  # round 027's shape
    data = json.loads(_rendered(summaries, records)["json"])
    (group,) = data["question_groups"]
    assert group["on"]["n"] == 5 and group["off"]["n"] == 2
    assert group["off"]["mean"] is None
    assert group["off"]["median"] is None
    assert group["on"]["mean"] is not None
    assert group["difference"] is None


def test_html_five_against_five_shows_both_medians_beside_the_comparison():
    summaries, records, _ = _build([6, 6, 7, 9, 8], [8, 10, 8, 10, 9])
    html_text = _rendered(summaries, records)["html"]
    assert _near(html_text, "median", r"\b7(\.0)?\b", strip_tags=True)
    assert _near(html_text, "median", r"\b9(\.0)?\b", strip_tags=True)
