import ast
import pathlib

import pytest

SRC = pathlib.Path("src/sdlc/stages/merge/step.py")
# 020 T026: the delegation reader follows the graph's merge node —
# feature.py is deleted; merge_node is where the pipeline calls merge.step.
GRAPH_MERGE_SRC = pathlib.Path("src/sdlc/workflows/graph_nodes/postplan.py")


def _fn(tree, name):
    for n in ast.walk(tree):
        if isinstance(n, ast.AsyncFunctionDef) and n.name == name:
            return n
    raise AssertionError(f"function {name} not found")


@pytest.fixture(scope="module")
def step_src():
    return SRC.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def step_tree(step_src):
    return ast.parse(step_src)


def test_merge_stage_calls_evaluate_gate_before_merge_verdict(step_tree, step_src):
    """SC-5: the deterministic gate is a hard precondition. Its activity
    call must textually precede any merge_verdict call in the pipeline."""
    run = _fn(step_tree, "step")
    src = ast.get_source_segment(step_src, run)
    assert src is not None
    g = src.find("evaluate_gate")
    v = src.find("merge_verdict")
    assert g != -1, "merge stage does not call evaluate_gate activity"
    if v != -1:
        assert g < v, "MergeVerdict consulted before DeterministicQualityGate"


def test_merge_stage_terminates_on_absolute_failure(step_src):
    """An absolute gate failure is terminal — the stage must return
    before any human-gate wait or MergeVerdict consult."""
    needle = "absolute-gate-failed"
    assert needle in step_src, (
        "merge stage must short-circuit on absolute gate failure "
        f"(looked for return marker containing {needle!r})"
    )


def test_the_graph_delegates_to_merge_step():
    g_src = GRAPH_MERGE_SRC.read_text(encoding="utf-8")
    assert "merge.step" in g_src


from sdlc.gate import (
    CheckClass,
    GateOverride,
    build_check,
    evaluate_quality_gate,
)


def test_absolute_failure_blocks_despite_override():
    """SC-5: an absolute check failure cannot be waived by a human override."""
    checks = [
        build_check("build_integration_green", False, CheckClass.ABSOLUTE, detail="tests red")
    ]
    report = evaluate_quality_gate(
        checks,
        overrides=[
            GateOverride(check="build_integration_green", approved_by="human", reason="ship it")
        ],
    )
    assert not report.passed
    assert "build_integration_green" in report.blocking
    assert report.overridden == []


def test_advisory_failure_passes_with_audited_override(required_checks):
    checks = required_checks(coverage=False)
    report = evaluate_quality_gate(
        checks,
        overrides=[GateOverride(check="coverage", approved_by="human", reason="accepted")],
    )
    assert report.passed
    assert "coverage" in report.overridden


from sdlc.stages.merge.step import _merge_evidence_all_green
from sdlc.stages.qa.models import QAReport
from sdlc.stages.review.lenses import LensOutcome, LensPresence
from sdlc.workflows.models import TaskResult


def _lenses_ran() -> list[LensOutcome]:
    """C8: both gating lenses accounted for, so review_lenses_present passes.
    Supply outcomes -- never relax the check to go green."""
    return [
        LensOutcome(lens="reviewer", presence=LensPresence.PRESENT, approved=True),
        LensOutcome(
            lens="adversary",
            presence=LensPresence.DECLARED_ABSENT,
            reason="adversary disabled by configuration",
        ),
    ]


def test_merge_evidence_treats_missing_qa_as_failure():
    """SC-5: an escalation-approved task (qa=None) must NOT be filtered to a
    vacuous all([]) pass."""
    no_qa = TaskResult(
        task_id="t1", status="done", attempts=1, branch="b", lens_outcomes=_lenses_ran()
    )
    assert not _merge_evidence_all_green([no_qa]), (
        "missing QA evidence must fail the merge absolute check"
    )


def test_merge_evidence_all_green_passes():
    ok = TaskResult(
        task_id="t1",
        status="done",
        attempts=1,
        branch="b",
        qa=QAReport(tests_passed=True),
        lens_outcomes=_lenses_ran(),
    )
    assert _merge_evidence_all_green([ok])


def test_merge_evidence_one_failing_fails():
    ok = TaskResult(
        task_id="t1",
        status="done",
        attempts=1,
        branch="b",
        qa=QAReport(tests_passed=True),
        lens_outcomes=_lenses_ran(),
    )
    bad = TaskResult(
        task_id="t2",
        status="done",
        attempts=1,
        branch="b",
        qa=QAReport(tests_passed=False),
        lens_outcomes=_lenses_ran(),
    )
    assert not _merge_evidence_all_green([ok, bad])


# --- 029 G6: the merge evidence with no stack detected ----------------------
# Plain stand-in results: only `.qa` matters to _merge_evidence_all_green.

from types import SimpleNamespace  # noqa: E402


def _stub(qa):
    return SimpleNamespace(qa=qa)


def test_no_stack_one_passed_and_one_no_contract_test_is_green():
    """G6: a task with no contract test is not a failure. With one task
    passed and none failed, the merge evidence is green."""
    results = [
        _stub(QAReport(tests_passed=True)),
        _stub(QAReport(tests_passed=False, tests_outcome="no_contract_test")),
    ]
    assert _merge_evidence_all_green(results)


def test_no_stack_all_no_contract_test_is_not_green():
    """G6 guard: with no passed task at all, the evidence is not green."""
    results = [
        _stub(QAReport(tests_passed=False, tests_outcome="no_contract_test")),
        _stub(QAReport(tests_passed=False, tests_outcome="no_contract_test")),
    ]
    assert not _merge_evidence_all_green(results)


def test_no_stack_one_failed_is_not_green_even_beside_a_no_contract_test():
    results = [
        _stub(QAReport(tests_passed=False, tests_outcome="failed")),
        _stub(QAReport(tests_passed=False, tests_outcome="no_contract_test")),
    ]
    assert not _merge_evidence_all_green(results)


def test_no_results_is_not_green():
    assert not _merge_evidence_all_green([])


def test_a_result_without_qa_is_not_green_beside_a_no_contract_test():
    results = [
        _stub(None),
        _stub(QAReport(tests_passed=False, tests_outcome="no_contract_test")),
    ]
    assert not _merge_evidence_all_green(results)
