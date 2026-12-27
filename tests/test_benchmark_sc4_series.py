"""030 T002 (RED): the SC-4 questions-per-run series on SCRollup.

Rules are data-model.md section 1 (authoritative). The tests assert on
the rollup's new attributes (question_groups, questions_unmeasured), so
they fail with AttributeError until T003 lands -- except the guard test,
which must stay green before and after.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest

from sdlc.benchmarks.evidence import NoSummaryRun
from sdlc.benchmarks.models import (
    BenchmarkOutcome,
    BenchmarkRecord,
    BenchmarkScope,
    QualityScore,
    SpeedBag,
)
from sdlc.benchmarks.sc_rollup import SCRollup, build_sc_rollup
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
