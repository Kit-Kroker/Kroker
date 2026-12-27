"""The per-task fix loop gates on `qa_raw.tests_passed` (the subprocess exit
code) but built its retry prompt from the LLM QA's own fields only. When the
clean-context QA judged the diff contract-compliant while pytest was red, the
agent received `Previous attempt has issues. Fix them:\n- ` with nothing after
the dash, and spent its remaining attempts re-confirming the stack directive
(see bench-todo-api-greenfield-1785444047: 8 of 12 attempts burned this way,
while the deterministic ModuleNotFoundError that actually failed the gate was
never shown to it)."""

from sdlc.stages.qa.models import QAReport
from sdlc.stages.qa.step import _fix_loop_issues
from sdlc.stages.review.models import (
    ReviewFinding,
    ReviewReport,
)


def _review(*findings: ReviewFinding) -> ReviewReport:
    return ReviewReport(approve=not findings, findings=list(findings))


def test_llm_qa_issues_are_forwarded():
    qa = QAReport(tests_passed=False, issues=["assertion 2 unmet: no 404 path"])
    issues = _fix_loop_issues(qa, QAReport(tests_passed=True), None)
    assert "assertion 2 unmet: no 404 path" in issues


def test_deterministic_test_output_is_forwarded_when_llm_qa_is_silent():
    """The gate anchors on qa_raw; the prompt must carry the same evidence."""
    qa = QAReport(tests_passed=True, issues=[])
    qa_raw = QAReport(
        tests_passed=False, issues=["E   ModuleNotFoundError: No module named 'fastapi'"]
    )
    issues = _fix_loop_issues(qa, qa_raw, None)
    assert "ModuleNotFoundError" in issues


def test_deterministic_failing_tests_are_forwarded_without_issue_text():
    qa_raw = QAReport(tests_passed=False, failing_tests=["tests/test_app.py::test_delete"])
    issues = _fix_loop_issues(QAReport(tests_passed=True), qa_raw, None)
    assert "tests/test_app.py::test_delete" in issues


def test_both_judges_are_combined_not_shadowed():
    qa = QAReport(tests_passed=False, issues=["assertion 3 unmet"])
    qa_raw = QAReport(tests_passed=False, issues=["1 failed, 40 passed"])
    issues = _fix_loop_issues(qa, qa_raw, None)
    assert "assertion 3 unmet" in issues
    assert "1 failed, 40 passed" in issues


def test_review_blocking_findings_still_included():
    review = _review(ReviewFinding(severity="high", assertion="a1", detail="unchecked index"))
    issues = _fix_loop_issues(QAReport(tests_passed=True), QAReport(tests_passed=True), review)
    assert "unchecked index" in issues


def test_green_deterministic_run_contributes_nothing():
    """A passing qa_raw must not inject noise into an LLM-QA-only rejection."""
    qa = QAReport(tests_passed=False, issues=["assertion 1 unmet"])
    qa_raw = QAReport(tests_passed=True, issues=[], failing_tests=[])
    assert _fix_loop_issues(qa, qa_raw, None) == "assertion 1 unmet"


def test_no_actionable_feedback_yields_empty_string():
    """Neither judge has anything to say, yet the task was marked failed —
    a harness bug, not a task to re-attempt. Callers branch on this."""
    issues = _fix_loop_issues(QAReport(tests_passed=True), QAReport(tests_passed=False), None)
    assert issues == ""


def test_test_output_is_bounded():
    qa_raw = QAReport(tests_passed=False, issues=["x" * 50_000])
    assert len(_fix_loop_issues(QAReport(tests_passed=True), qa_raw, None)) < 3_000


# --- 029 T011: the retry text carries failed probes, last and bounded -------

from sdlc.measurement import CollectionState  # noqa: E402
from sdlc.stages.qa.models import CommandResult  # noqa: E402
from sdlc.toolchain.lint_scope import LintFinding, ScopedLintReport  # noqa: E402

DIAG_HEADER = "Diagnostic probes (they did not decide the tests verdict):"


def _passed_test_command() -> CommandResult:
    return CommandResult(
        command="python -m pytest -q",
        kind="test",
        runner_exits=[0],
        exit_code=0,
        output="16 passed in 0.13s",
        outcome="passed",
    )


def _failed_probe(command: str, output: str) -> CommandResult:
    return CommandResult(
        command=command, kind="probe", exit_code=1, output=output, outcome="failed"
    )


def test_retry_text_lists_test_evidence_then_lint_then_judges_then_failed_probes():
    qa = QAReport(tests_passed=True, issues=["assertion 2 unmet: no 404 path"])
    qa_raw = QAReport(
        tests_passed=False,
        issues=["boom"],
        commands=[
            _passed_test_command(),
            _failed_probe('python3 -c "x"', "traceback ... probe-output-marker"),
        ],
        lint=ScopedLintReport(
            state=CollectionState.MEASURED,
            introduced=[LintFinding(rule="F401", path="b.py", line="import sys")],
        ),
    )
    text = _fix_loop_issues(qa, qa_raw, None)

    # Today's order of the feedback (judges, test evidence, lint) is kept;
    # 029 only adds the failed probes behind it, never ahead of it.
    test_at = text.index("test command failed:")
    lint_at = text.index("lint findings")
    judge_at = text.index("assertion 2 unmet")
    diag_at = text.index(DIAG_HEADER)
    assert judge_at < test_at < lint_at < diag_at, text
    assert text[diag_at:].splitlines()[0] == DIAG_HEADER
    assert 'diagnostic probe failed: python3 -c "x"' in text
    assert "probe-output-marker" in text
    assert "diagnostic probe failed: python -m pytest -q" not in text


def test_failed_probes_block_has_its_own_limit_and_test_evidence_is_not_shortened():
    from sdlc.stages.qa.step import _DIAGNOSTICS_MAX

    test_evidence = "T" * 1000  # under the 1500-character test-output limit
    probes = [_failed_probe(f"python3 -c 'probe {i}'", "P" * 1490 + f" end-{i}") for i in range(5)]
    qa_raw = QAReport(tests_passed=False, issues=[test_evidence], commands=probes)
    text = _fix_loop_issues(QAReport(tests_passed=True), qa_raw, None)

    assert test_evidence in text
    block = text[text.index(DIAG_HEADER) :]
    assert len(block) <= _DIAGNOSTICS_MAX, len(block)
    assert text.index(test_evidence) < text.index(DIAG_HEADER)


def test_no_other_feedback_gives_empty_text_even_with_a_failed_probe():
    """Guard: a failed probe alone must not start a fix attempt (the fix loop
    reads "" as no actionable feedback). Passes today; stays green."""
    clean_judge = QAReport(tests_passed=True)

    no_contract = QAReport(
        tests_passed=False,
        tests_outcome="no_contract_test",
        commands=[_failed_probe("grep -q x README.md", "")],
    )
    assert _fix_loop_issues(clean_judge, no_contract, None) == ""

    passed_tests = QAReport(
        tests_passed=True,
        commands=[_passed_test_command(), _failed_probe("make docs", "docs broke")],
    )
    assert _fix_loop_issues(clean_judge, passed_tests, None) == ""


def test_failed_tests_without_probes_keep_todays_retry_text_exactly():
    """Guard (passes now): a failed contract test with judge silence and no
    probes produces the same text as before 029."""
    qa_raw = QAReport(tests_passed=False, issues=["boom"])
    assert _fix_loop_issues(QAReport(tests_passed=True), qa_raw, None) == (
        "test command failed:\nboom"
    )
