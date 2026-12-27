"""Split verdicts merge both reviewers' findings into the retry prompt."""

from sdlc.stages.qa.models import QAReport
from sdlc.stages.qa.step import _fix_loop_issues
from sdlc.stages.review.models import (
    ReviewFinding,
    ReviewReport,
)
from sdlc.stages.review.step import _get_qa_raw_json


class _QA:
    issues: list = []
    failing_tests: list = []


class _QARaw:
    tests_passed = True
    tests_failed = False  # 029: the retry text keys on the verdict, not on tests_passed
    issues: list = []
    failing_tests: list = []


def _report(approve, detail):
    return ReviewReport(
        approve=approve,
        findings=[
            ReviewFinding(assertion="A1", severity="high", detail=detail, suggested_fix="fix it")
        ],
    )


def test_adversary_none_reproduces_todays_output():
    review = _report(False, "primary finding")
    assert _fix_loop_issues(_QA(), _QARaw(), review, None) == _fix_loop_issues(
        _QA(), _QARaw(), review
    )


def test_both_reviewers_findings_reach_the_retry():
    issues = _fix_loop_issues(
        _QA(), _QARaw(), _report(True, "primary finding"), _report(False, "adversary finding")
    )
    assert "primary finding" in issues
    assert "adversary finding" in issues


def test_adversary_findings_alone_are_actionable():
    """The primary approved and produced nothing; the retry must still have
    an instruction, or the loop sends a bare dash."""
    issues = _fix_loop_issues(
        _QA(), _QARaw(), ReviewReport(approve=True), _report(False, "adversary finding")
    )
    assert "adversary finding" in issues
    assert issues.strip()


def test_low_severity_adversary_findings_are_not_blocking():
    """blocking_findings is critical/high only -- same rule as the primary."""
    adv = ReviewReport(
        approve=False,
        findings=[ReviewFinding(assertion="A1", severity="low", detail="nit", suggested_fix="")],
    )
    assert "nit" not in _fix_loop_issues(_QA(), _QARaw(), ReviewReport(approve=True), adv)


import pathlib

# 020 T026 (plan T051): the feature.py term is dropped — the live
# async def _run_handoff lives in the code slice (FR-702 moved it to
# stages/code/handoff.py for the file-size ceiling), both in the concat.
TASK_HOST_SRC = pathlib.Path("src/sdlc/workflows/task_host.py")
STAGE_SRC = pathlib.Path("src/sdlc/stages/review/step.py")
CODE_SRC = pathlib.Path("src/sdlc/stages/code/step.py")
HANDOFF_SRC = pathlib.Path("src/sdlc/stages/code/handoff.py")


def _src() -> str:
    return (
        TASK_HOST_SRC.read_text(encoding="utf-8")
        + "\n"
        + STAGE_SRC.read_text(encoding="utf-8")
        + "\n"
        + CODE_SRC.read_text(encoding="utf-8")
        + "\n"
        + HANDOFF_SRC.read_text(encoding="utf-8")
    )


def test_adversary_helper_exists_and_is_config_gated():
    """C8 (Task 4) retarget: the `t_adversary is not None` /
    `adversary_agent is None` clause read the dead task_host twin and the
    duplicate code-wrapper pre-check, both deleted by C8's single-sourcing of
    the absence rule; the live gate is run_adversary's own pre-check in
    review/step.py."""
    src = _src()
    assert "async def _run_adversary" in src
    assert "cfg.adversarial_review_enabled" in src
    stage_src = STAGE_SRC.read_text(encoding="utf-8")
    idx = stage_src.find("async def run_adversary")
    assert idx != -1
    body = stage_src[idx : idx + 1600]
    assert "cfg.adversarial_review_enabled" in body
    assert "adversary_agent is not None" in body


def test_success_predicate_is_unchanged():
    """The adversary gates INSIDE the block, never by widening the
    predicate -- same invariant test_deep_review_wiring.py protects."""
    assert "if task_passed and review_ok:" in _src()


def test_adversary_runs_only_on_the_approving_path():
    src = _src()
    call = src.find("await _run_adversary")
    if call == -1:
        call = src.find("await self._run_adversary")
    pred = src.find("if task_passed and review_ok:")
    assert pred != -1 and call > pred, "the adversary must be invoked inside the approving block"


def test_adversary_is_fail_open():
    """A failed lens counts as agreement at the task layer -- it must never
    fail a task (REVIEW-1.3 stands). C8 retargets this at run_adversary, which
    is where fail-open actually lives: the code-stage wrapper's duplicate
    pre-check was removed so the runner holds the only copy of the rule, and
    the dead task_host twin that this find() used to land on is gone."""
    src = STAGE_SRC.read_text(encoding="utf-8")
    idx = src.find("async def run_adversary")
    body = src[idx : idx + 2600]
    assert "return None" in body
    assert "raise" not in body


def test_adversary_never_touches_the_session():
    """Clean-context: contract + diff + test output only. Reading the
    transcript is deep_review's job and would break decorrelation."""
    src = STAGE_SRC.read_text(encoding="utf-8")
    idx = src.find("async def run_adversary")
    body = src[idx : idx + 2600]
    assert "load_session" not in body
    assert "session_ref" not in body
    assert "run_coding_task" not in body


def test_cause_records_carry_no_fix_attempts():
    """One split must not count three times (spec 4.3)."""
    src = _src()
    for stage in ('stage="review"', 'stage="adversary"', 'stage="handoff"'):
        idx = src.find(stage)
        assert idx != -1, f"{stage} record is not emitted"
        assert "fix_attempts=0" in src[idx : idx + 700], f"{stage} must pass fix_attempts=0"


def test_handoff_is_fail_open_and_never_reaches_a_validator():
    src = _src()
    # FR-702 moved the runner to stages/code/handoff.py as run_handoff
    # (step.py imports it as _run_handoff) — the fail-open shape is the pin.
    idx = src.find("async def run_handoff")
    assert idx != -1
    body = src[idx : idx + 2600]
    assert "return fallback" in body
    # The handoff is passed to TaskResult (consumed by LATER tasks) and to
    # nothing else -- never into a review or QA call.
    assert "_run_review(" not in body
    assert "_run_adversary(" not in body


# --- review-defect regressions -------------------------------------------------


def test_adversary_receives_the_same_test_info_as_the_primary():
    """Identical information is what makes disagreement interpretable as model
    variance, not information asymmetry (spec 3.1). The adversary must see the
    same QA dump the primary sees -- not an issues-only digest that is empty
    on the approving path and biases it toward rejection.

    026 T016 (d) amended "same" by one exclusion: both lenses route through
    _get_qa_raw_json, which drops the QAReport's lint field -- lint is
    deterministic fix-loop feedback (FR-010/FR-040), and a judge shown it
    would parrot the linter as its own finding. The symmetry is the
    invariant; the field set is the 026 contract."""
    src = STAGE_SRC.read_text(encoding="utf-8")
    adv = src[src.find("async def run_adversary") : src.find("async def run_deep_review")]
    primary = src[src.find("async def step") : src.find("async def run_adversary")]
    assert "_get_qa_raw_json(qa_raw)" in primary
    assert "_get_qa_raw_json(qa_raw)" in adv
    helper = src[src.find("def _get_qa_raw_json") : src.find("def _role_model")]
    # 029: the helper hands the judges' evidence; the lint stays out of it.
    assert "judge_evidence()" in helper
    from sdlc.measurement import CollectionState
    from sdlc.toolchain.lint_scope import ScopedLintReport

    linted = QAReport(
        tests_passed=True, lint=ScopedLintReport(state=CollectionState.NOT_COLLECTED, reason="r")
    )
    assert '"lint"' not in _get_qa_raw_json(linted)
    assert "Test output:" not in adv


def test_non_blocking_adversary_rejection_does_not_abandon_the_task():
    """A reject whose findings are all medium/low has no actionable instruction;
    it must be treated as agreement, not fall through to ``if not issues: break``
    which silently abandons a task that passed its gate. blocking_findings is
    actionable; the boolean alone is not -- same rule as the primary.

    C8 moved that rule from an inline ``not adversary.blocking_findings``
    expression into ``backstop_admits`` (review/lenses.py), which reads
    ``has_blocking_findings`` off the tombstone. The invariant is unchanged;
    only its home is. test_backstop_admits_present_cells pins the behaviour
    directly, this pins that the task layer still routes through it."""
    src = _src()
    idx = src.find("await _run_adversary")
    assert idx != -1
    gate = src[idx : idx + 800]
    assert "backstop_admits(adversary_outcome)" in gate


def test_review_record_names_the_model_that_actually_ran():
    """Since 004 the reviewer override is REAL: _run_role forwards it to the
    call and fails any label that disagrees (FR-002), so the review loop MUST
    resolve its label per run — resolve_role_model(cfg, "review") — and the
    record then names the model that actually ran. (Pre-004 this pin read the
    other way: the override was inert, pricing-only, so crediting it would
    have been a lie and STAGE_MODELS was the honest label. 004 V11/T030
    inverted the honesty.)"""
    src = _src()
    assert 'resolve_role_model(cfg, "review")' in src, (
        "the review loop must label the run's resolved model, not the registry default (004 FR-002)"
    )
    assert 'STAGE_MODELS.get("review"' not in src, (
        "a registry-default label disagrees with a forwarded reviewer "
        "override and trips _run_role's guard (004)"
    )


def test_adversary_runs_without_a_primary_reviewer():
    """C8 REVERSES the earlier position that the adversary presupposes a first
    opinion. Decorrelation does not require a primary to exist -- the lens
    reads the same contract, diff and test output either way -- and the
    fail-open justification is about the adversary FAILING, not about the
    primary having run. The old guard meant 'primary off, adversary on' ran no
    lens at all while the operator believed one was running: C8's own defect,
    in a guard rather than a None-read. Nobody gets a surprise adversary --
    adversarial_review_enabled defaults to False, so this stays a two-flag
    opt-in."""
    src = _src()
    pred = src.find("if task_passed and review_ok:")
    call = src.find("await _run_adversary")
    assert pred != -1 and call > pred
    assert "review is not None" not in src[pred:call], (
        "the adversary must NOT be gated on primary-reviewer presence"
    )
