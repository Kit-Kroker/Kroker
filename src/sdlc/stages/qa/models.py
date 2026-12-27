"""Artifact models for the qa stage (spec A §2)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.json_schema import SkipJsonSchema

from ...core.models import ArtifactRef
from ...measurement import CollectionState
from ...toolchain.lint_scope import ScopedLintReport

SecuritySeverity = Literal["critical", "high", "medium", "low"]

# 029 (T304): the tests verdict has three outcomes. "no contract test"
# means the contract named no command Kroker could read as a test run; it
# is neither a pass nor a fail, so every gate reads `tests_failed`, never
# `tests_passed` (a consumer nobody updated must then stop, not pass).
TestsOutcome = Literal["passed", "failed", "no_contract_test"]
CommandKind = Literal["test", "whole", "probe"]
CommandOutcome = Literal["passed", "failed", "timed_out", "not_run"]

_RUNNER_EXIT_LEN = 20
_JUDGE_OUTPUT_MAX = 300
_NO_CONTRACT_NOTE = "No contract test ran. This is not a test failure."
_DIAGNOSTIC_HEADING = (
    "Diagnostic probes. They did not decide the tests verdict and may be faulty themselves."
)
_DIAGNOSTIC_RULE = (
    "A failed probe is not by itself an issue. "
    "Report an issue only when the diff fails a contract assertion; otherwise report none."
)
_COMMAND_OUTPUT_MAX = 1500  # a failed command's output; a passed one keeps 300 (the collector cuts)


def _how_it_ended(result: CommandResult) -> str:
    if result.outcome == "not_run":
        return "not run"
    return "stopped" if result.exit_code is None else f"exit {result.exit_code}"


class CommandResult(BaseModel):
    """One contract command as the collector ran it (029, data-model.md).

    `kind` test: the recorded exit codes of the test runners decide it.
    `kind` whole: the exit code of the whole command decides it, as before
    029. `kind` probe: it never decides the tests verdict.
    """

    command: str = Field(max_length=500)
    kind: CommandKind
    runner_exits: list[int] = Field(default_factory=list, max_length=_RUNNER_EXIT_LEN)
    exit_code: int | None = None
    output: str = Field(default="", max_length=_COMMAND_OUTPUT_MAX)
    outcome: CommandOutcome

    @property
    def is_verdict_bearing(self) -> bool:
        return self.kind in ("test", "whole")

    @property
    def is_failed_diagnostic(self) -> bool:
        """A probe that did not pass, or a test command that passed and
        still ended with a non-zero exit code or a stop."""
        if self.kind == "probe":
            return self.outcome != "passed"
        if self.kind != "test" or self.outcome != "passed":
            return False
        # exit_code is None when the command was stopped after the runner
        # finished (a later part hung): that counts as a stop.
        return self.exit_code != 0


class QAReport(BaseModel):
    """Clean-context QA evidence for the merge gate.

    Deliberately carries NO coverage number: coverage is measured
    deterministically into CoverageReport (FR-106), and a model-asserted
    figure beside a measured one is a second registry for one fact -- the
    failure mode the agents.yaml / cfg.roles work already paid for once.
    """

    model_config = ConfigDict(serialize_by_alias=True)

    tests_passed: bool
    # 029: the stored name is `tests_outcome` (the alias). Hidden from
    # the JSON schema (the QA agent's answer schema must not change) and
    # left out of the stored form while unset, so an old report and a
    # model-written one keep their exact bytes. None means "written before
    # 029": read it through the `tests_outcome` property, which derives it
    # from tests_passed, never as "no contract test".
    outcome: SkipJsonSchema[TestsOutcome | None] = Field(
        default=None, alias="tests_outcome", exclude_if=lambda v: v is None
    )
    commands: SkipJsonSchema[list[CommandResult]] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    failing_tests: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    stack_mismatch: bool = False  # diff uses a fundamentally
    # different language/runtime
    # than the contract's frozen
    # stack, not merely incomplete
    # The runner aborted before the end of the suite (-x / --maxfail). Tests
    # ordered after the stopping point DID NOT RUN, which is a different fact
    # from "they ran and failed" -- the same distinction CoverageReport draws
    # with `measured` (E-30/FR-915). Without it a task whose own tests sort
    # after an unrelated failure receives a verdict on evidence that was never
    # collected (P2 demonstration, 2026-08-19: a Go adapter's 23 tests never
    # executed across four attempts while QA reported tests_passed=False).
    stopped_early: bool = False
    report_ref: ArtifactRef | None = None
    # 026 FR-010 (research R4): merge's own scoped lint, measured against
    # the task's branch_point. None = not run (no lint_base, no adapter) —
    # a pass by absence, exactly like a pre-026 record. NOT_COLLECTED is
    # reported with its reason and never fails a task here; merge stays
    # the fail-closed gate of record.
    lint: ScopedLintReport | None = None

    @property
    def tests_outcome(self) -> TestsOutcome:
        """Always one of the three outcomes. A report written before 029
        (or by the QA agent, whose answer schema is unchanged) carries
        none, and derives it from tests_passed."""
        if self.outcome is not None:
            return self.outcome
        return "passed" if self.tests_passed else "failed"

    @property
    def tests_failed(self) -> bool:
        """The one gate-relevant fact of the tests verdict. False for
        "no contract test" by design: that result never fails an attempt."""
        return self.tests_outcome == "failed"

    def judge_evidence(self) -> str:
        """What the QA judge, the reviewer and the adversary read (029, plan
        G4). With a contract test and no failed diagnostic it is exactly the
        stored JSON, as before 029, so no other prompt changes. Otherwise a
        separate block follows: it says when no contract test ran, lists the
        failed diagnostics beside the number of probes that passed, and ends
        with the rule that a failed probe is not by itself an issue."""
        failed = [c for c in self.commands if c.is_failed_diagnostic]
        no_test = self.tests_outcome == "no_contract_test"
        # The verdict is exactly the JSON the judges read before 029: the
        # per-command results are not part of it (they would change every
        # clean prompt and repeat what the block says).
        exclude: set[str] = {"lint", "commands"}
        exclude.add("tests_passed" if no_test else "outcome")
        text = self.model_dump_json(exclude=exclude)
        if not failed and not no_test:
            return text
        lines = ["", _NO_CONTRACT_NOTE] if no_test else []
        lines.append(_DIAGNOSTIC_HEADING)
        for c in failed:
            lines.append(f"- {c.command} ({_how_it_ended(c)})")
            tail = c.output[-_JUDGE_OUTPUT_MAX:].strip()
            if tail:
                lines.append("  " + tail)
        passed = sum(1 for c in self.commands if c.kind == "probe" and c.outcome == "passed")
        lines.append(f"{passed} probe passed." if passed == 1 else f"{passed} probes passed.")
        lines.append(_DIAGNOSTIC_RULE)
        return text + "\n" + "\n".join(lines)

    @model_validator(mode="after")
    def _outcome_agrees_with_tests_passed(self) -> QAReport:
        if self.outcome is None:
            return self
        agrees = {
            "passed": self.tests_passed is True,
            "failed": self.tests_passed is False,
            "no_contract_test": self.tests_passed is False,
        }
        if not agrees[self.outcome]:
            raise ValueError(
                f"tests_outcome {self.outcome!r} contradicts tests_passed={self.tests_passed}"
            )
        return self


class SecurityFinding(BaseModel):
    severity: SecuritySeverity
    rule: str  # which scanner rule matched
    detail: str
    path: str = ""
    line: str = ""  # normalized source line: the DS3 identity text


class SecurityReport(BaseModel):
    """Deterministic scanner evidence for the merge gate's absolute floor
    (FR-106/NFR-5/SC-5).

    FR-915: `state` is REQUIRED and has no default. A producer cannot forget
    to say whether a scan happened, because `critical=0` from a broken scanner
    is byte-identical to `critical=0` from a clean repository -- and the check
    reading this is absolute.
    """

    critical: int
    findings: list[SecurityFinding] = Field(default_factory=list)
    state: CollectionState
    reason: str = ""


class ScopedSecurityReport(BaseModel):
    """DS4/DS7: the two-point security delta the merge gate reads.

    `security_scan_collected` reads `state` (both points collected);
    `security_no_critical` counts introduced criticals only. A report that is
    not MEASURED carries no counts at all, so it can never read as "zero
    introduced" (FR-915).
    """

    state: CollectionState
    reason: str = ""
    introduced: list[SecurityFinding] = Field(default_factory=list)
    preexisting: int = 0
    resolved: int = 0

    @property
    def introduced_critical(self) -> int:
        return sum(1 for f in self.introduced if f.severity == "critical")

    @model_validator(mode="after")
    def _unmeasured_carries_nothing(self) -> ScopedSecurityReport:
        if self.state is not CollectionState.MEASURED:
            if self.introduced or self.preexisting or self.resolved:
                raise ValueError(f"{self.state.value} report must not carry findings or counts")
            if not self.reason.strip():
                raise ValueError(f"{self.state.value} report requires a reason")
        return self
