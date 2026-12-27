"""T003 (029): the QA report's tests outcome and the QA input's commands.

Red first. Tests 1-4 read the new surface (`tests_outcome`, `tests_failed`,
the outcome validator, `QAInput.commands`) and fail until T004 adds it.
Guards 5-6 pin today's stored form and today's JSON schema; they must pass
now and stay green, because a report with the new fields left empty must
still be stored exactly as before.
"""

from __future__ import annotations

import json
import re

import pytest
from temporalio.api.common.v1 import Payload

from sdlc.converter import sdlc_data_converter
from sdlc.stages.qa.activities import QAInput
from sdlc.stages.qa.models import CommandResult, QAReport

# Stored form today: qa/step.py dumps the report with exclude={"lint"}.
OLD_STORED_PASS = (
    '{"tests_passed":true,"failing_tests":[],"issues":[],"stack_mismatch":false,'
    '"stopped_early":false,"report_ref":null}'
)
OLD_STORED_FAIL = (
    '{"tests_passed":false,"failing_tests":["t::a"],"issues":["x"],'
    '"stack_mismatch":false,"stopped_early":true,"report_ref":null}'
)

# Schema as printed before any src change:
# json.dumps(QAReport.model_json_schema(), indent=2, sort_keys=True)
OLD_SCHEMA_JSON = r"""{
  "$defs": {
    "ArtifactRef": {
      "description": "Claim-check reference to a large artifact (spec, diff, report).",
      "properties": {
        "kind": {
          "title": "Kind",
          "type": "string"
        },
        "sha256": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sha256"
        },
        "uri": {
          "title": "Uri",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "uri"
      ],
      "title": "ArtifactRef",
      "type": "object"
    },
    "CollectionState": {
      "enum": [
        "measured",
        "not_collected",
        "unknown"
      ],
      "title": "CollectionState",
      "type": "string"
    },
    "LintFinding": {
      "properties": {
        "line": {
          "title": "Line",
          "type": "string"
        },
        "path": {
          "title": "Path",
          "type": "string"
        },
        "rule": {
          "title": "Rule",
          "type": "string"
        }
      },
      "required": [
        "rule",
        "path",
        "line"
      ],
      "title": "LintFinding",
      "type": "object"
    },
    "ScopedLintReport": {
      "description": "DS5/DS7: lint at the pinned base and the integration head. `lint_clean`\npasses iff MEASURED and `introduced` is empty. Policy relaxation is\nreported, never gated (DS5's named residual).",
      "properties": {
        "introduced": {
          "items": {
            "$ref": "#/$defs/LintFinding"
          },
          "title": "Introduced",
          "type": "array"
        },
        "policy_paths_changed": {
          "items": {
            "type": "string"
          },
          "title": "Policy Paths Changed",
          "type": "array"
        },
        "preexisting": {
          "default": 0,
          "title": "Preexisting",
          "type": "integer"
        },
        "reason": {
          "default": "",
          "title": "Reason",
          "type": "string"
        },
        "resolved": {
          "default": 0,
          "title": "Resolved",
          "type": "integer"
        },
        "state": {
          "$ref": "#/$defs/CollectionState"
        },
        "suppressions_added": {
          "default": 0,
          "title": "Suppressions Added",
          "type": "integer"
        }
      },
      "required": [
        "state"
      ],
      "title": "ScopedLintReport",
      "type": "object"
    }
  },
  "description": "Clean-context QA evidence for the merge gate.\n\nDeliberately carries NO coverage number: coverage is measured\ndeterministically into CoverageReport (FR-106), and a model-asserted\nfigure beside a measured one is a second registry for one fact -- the\nfailure mode the agents.yaml / cfg.roles work already paid for once.",
  "properties": {
    "failing_tests": {
      "items": {
        "type": "string"
      },
      "title": "Failing Tests",
      "type": "array"
    },
    "issues": {
      "items": {
        "type": "string"
      },
      "title": "Issues",
      "type": "array"
    },
    "lint": {
      "anyOf": [
        {
          "$ref": "#/$defs/ScopedLintReport"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "report_ref": {
      "anyOf": [
        {
          "$ref": "#/$defs/ArtifactRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "stack_mismatch": {
      "default": false,
      "title": "Stack Mismatch",
      "type": "boolean"
    },
    "stopped_early": {
      "default": false,
      "title": "Stopped Early",
      "type": "boolean"
    },
    "tests_passed": {
      "title": "Tests Passed",
      "type": "boolean"
    }
  },
  "required": [
    "tests_passed"
  ],
  "title": "QAReport",
  "type": "object"
}"""  # noqa: E501 - the pinned schema text is exact, long lines included


def test_old_report_derives_outcome_from_tests_passed() -> None:
    """An old report with no outcome: passed when tests_passed, failed when not."""
    passed = QAReport.model_validate({"tests_passed": True})
    failed = QAReport.model_validate({"tests_passed": False})

    assert passed.tests_outcome == "passed"
    assert failed.tests_outcome == "failed"


@pytest.mark.parametrize(
    ("outcome", "tests_passed", "expected"),
    [
        ("failed", False, True),
        ("passed", True, False),
        ("no_contract_test", False, False),
    ],
)
def test_tests_failed_by_outcome(outcome: str, tests_passed: bool, expected: bool) -> None:
    """tests_failed is True only for a failed outcome."""
    report = QAReport(tests_outcome=outcome, tests_passed=tests_passed)

    assert report.tests_failed is expected


@pytest.mark.parametrize(
    ("outcome", "tests_passed"),
    [
        ("passed", False),
        ("failed", True),
        ("no_contract_test", True),
    ],
)
def test_validator_refuses_outcome_that_contradicts_tests_passed(
    outcome: str, tests_passed: bool
) -> None:
    """The validator rejects an outcome that disagrees with tests_passed."""
    with pytest.raises(ValueError):
        QAReport(tests_outcome=outcome, tests_passed=tests_passed)


def test_old_qa_input_payload_loads_with_empty_commands() -> None:
    """An old QAInput payload, with no 'commands' key, loads with commands == []."""
    old_payload = {
        "worktree": "/work/task",
        "test_cmd": "pytest -q --maxfail=25",
        "timeout_s": 600,
        "lint_base": None,
        "lint_key": "",
        "lint_report_only": [],
    }
    payload = Payload(metadata={"encoding": b"json/plain"}, data=json.dumps(old_payload).encode())

    loaded = sdlc_data_converter.payload_converter.from_payload(payload, QAInput)

    assert loaded.commands == []
    assert loaded.test_cmd == "pytest -q --maxfail=25"


def test_report_without_commands_holds_an_empty_list() -> None:
    """A report with no per-command results carries an empty `commands`."""
    assert QAReport(tests_passed=True).commands == []


def test_empty_new_fields_keep_the_stored_json_byte_for_byte() -> None:
    """Guard: with the new fields empty, the stored form is exactly today's text."""
    assert QAReport(tests_passed=True).model_dump_json(exclude={"lint"}) == OLD_STORED_PASS
    failed = QAReport(
        tests_passed=False,
        failing_tests=["t::a"],
        issues=["x"],
        stopped_early=True,
    )
    assert failed.model_dump_json(exclude={"lint"}) == OLD_STORED_FAIL


def test_recorded_outcome_round_trips_under_its_stored_name() -> None:
    """A report with an outcome stores it as `tests_outcome` and loads back."""
    stored = QAReport(
        tests_outcome="no_contract_test",
        tests_passed=False,
        commands=[CommandResult(command="pytest", kind="test", outcome="passed", exit_code=0)],
    ).model_dump_json(exclude={"lint"})

    assert '"tests_outcome":"no_contract_test"' in stored
    loaded = QAReport.model_validate_json(stored)
    assert loaded.tests_outcome == "no_contract_test"
    assert loaded.tests_failed is False
    assert loaded.commands[0].kind == "test"


def test_report_json_schema_is_unchanged() -> None:
    """Guard: the report's JSON schema is exactly the one printed before the change."""
    schema = json.dumps(QAReport.model_json_schema(), indent=2, sort_keys=True)

    assert schema == OLD_SCHEMA_JSON


# --- 029 T011: the evidence the judges receive (data-model "Evidence for the judges") ---

NO_CONTRACT_TEST_SENTENCE = "No contract test ran. This is not a test failure."
DIAGNOSTIC_HEADING = (
    "Diagnostic probes. They did not decide the tests verdict and may be faulty themselves."
)
DIAGNOSTIC_RULE = (
    "A failed probe is not by itself an issue. "
    "Report an issue only when the diff fails a contract assertion; otherwise report none."
)

# Today's stored form, pinned literally (the commands are serialised with the report).
# "Today's JSON" is the text the judges read before 029: no per-command
# results, no outcome field. A collector-shaped report (tests_outcome and
# commands set) must still produce exactly it.
OLD_JUDGE_PASS = OLD_STORED_PASS
OLD_JUDGE_FAIL = OLD_STORED_FAIL


def _clean_pass() -> QAReport:
    return QAReport(
        tests_passed=True,
        tests_outcome="passed",
        commands=[_cmd("pytest -q", "test", "passed", exit_code=0, runner_exits=[0])],
    )


def _clean_fail() -> QAReport:
    return QAReport(
        tests_passed=False,
        tests_outcome="failed",
        failing_tests=["t::a"],
        issues=["x"],
        stopped_early=True,
        commands=[
            _cmd("pytest -q", "test", "failed", exit_code=1, runner_exits=[1], output="1 failed")
        ],
    )


def _cmd(command, kind, outcome, *, exit_code=None, runner_exits=None, output=""):
    from sdlc.stages.qa.models import CommandResult

    return CommandResult(
        command=command,
        kind=kind,
        outcome=outcome,
        exit_code=exit_code,
        runner_exits=runner_exits or [],
        output=output,
    )


def _json_part(text: str) -> dict:
    """The JSON object at the start of the evidence text, decoded."""
    obj, _ = json.JSONDecoder().raw_decode(text[text.index("{") :])
    return obj


def _block(text: str) -> str:
    """The diagnostic block: from its heading line to the end of the text."""
    return text[text.index(DIAGNOSTIC_HEADING) :]


def _probe_report() -> QAReport:
    return QAReport(
        tests_passed=True,
        commands=[
            _cmd("pytest tests/unit", "test", "passed", exit_code=0, runner_exits=[0]),
            _cmd(
                "pytest tests/api; echo done",
                "test",
                "passed",
                exit_code=1,
                runner_exits=[0],
                output="api tail ok",
            ),
            _cmd(
                "python3 -c 'import nope'",
                "probe",
                "failed",
                exit_code=1,
                output="ModuleNotFoundError: nope",
            ),
            _cmd("python3 -c 'print(1)'", "probe", "passed", exit_code=0, output="1"),
            _cmd("sleep 30", "probe", "timed_out", exit_code=None),
        ],
    )


def test_guard_passing_contract_test_gives_todays_stored_json():
    """Guard, passes now: the report a collector writes for a passing contract
    test still dumps to the pinned text when its new fields are left out."""
    report = _clean_pass()

    assert report.model_dump_json(exclude={"lint", "commands", "outcome"}) == OLD_JUDGE_PASS


def test_guard_failing_contract_test_gives_todays_stored_json():
    """Guard, passes now: a failed contract test is not a diagnostic, so its
    evidence is still today's text."""
    report = _clean_fail()

    assert report.model_dump_json(exclude={"lint", "commands", "outcome"}) == OLD_JUDGE_FAIL


def test_judge_evidence_is_todays_json_when_the_contract_test_passes():
    report = _clean_pass()

    assert report.judge_evidence() == OLD_JUDGE_PASS


def test_judge_evidence_is_todays_json_when_the_contract_test_fails():
    report = _clean_fail()

    assert report.judge_evidence() == OLD_JUDGE_FAIL


def test_judge_evidence_with_a_passing_probe_beside_a_passing_test_adds_no_block():
    """A passing probe is not listed, so the evidence is today's text."""
    report = QAReport(
        tests_passed=True,
        tests_outcome="passed",
        commands=[
            _cmd("pytest -q", "test", "passed", exit_code=0, runner_exits=[0]),
            _cmd("python3 -c 'print(1)'", "probe", "passed", exit_code=0, output="1"),
        ],
    )

    assert report.judge_evidence() == OLD_JUDGE_PASS


def test_no_contract_test_says_so_and_leaves_tests_passed_out_of_the_json():
    report = QAReport(
        tests_passed=False,
        tests_outcome="no_contract_test",
        commands=[_cmd("python3 -c 'print(1)'", "probe", "passed", exit_code=0, output="1")],
    )

    text = report.judge_evidence()

    assert NO_CONTRACT_TEST_SENTENCE in text
    assert "tests_passed" not in _json_part(text)
    assert _json_part(text)["tests_outcome"] == "no_contract_test"


def test_failed_diagnostics_block_has_the_heading_probes_count_and_rule():
    text = _probe_report().judge_evidence()
    block = _block(text)
    lines = block.splitlines()

    # The verdict JSON stays today's text: the probes live only in the block.
    assert text[: text.index(DIAGNOSTIC_HEADING)].strip() == OLD_STORED_PASS
    assert "commands" not in _json_part(text)
    assert lines[0] == DIAGNOSTIC_HEADING
    assert lines[-1] == DIAGNOSTIC_RULE
    assert re.search(r"\b1 probes? passed\.", block)


def test_failed_diagnostics_block_lists_the_failed_probe_and_its_output_end():
    report = QAReport(
        tests_passed=True,
        commands=[
            _cmd(
                "python3 -c 'import nope'",
                "probe",
                "failed",
                exit_code=1,
                output="x" * 1400 + "END-OF-OUTPUT",
            )
        ],
    )

    block = _block(report.judge_evidence())

    assert "python3 -c 'import nope'" in block
    assert "END-OF-OUTPUT" in block
    assert "commands" not in _json_part(report.judge_evidence())


def test_a_test_command_that_passed_but_exited_non_zero_is_listed():
    block = _block(_probe_report().judge_evidence())

    assert "pytest tests/api; echo done" in block


def test_a_passing_probe_and_a_passing_test_are_not_listed():
    block = _block(_probe_report().judge_evidence())

    assert "pytest tests/unit" not in block
    assert "print(1)" not in block


def test_a_timed_out_probe_is_listed_with_its_exit_shown_as_stopped():
    block = _block(_probe_report().judge_evidence())
    sleep_line = next(ln for ln in block.splitlines() if "sleep 30" in ln)

    assert "stopped" in sleep_line


def test_no_contract_test_with_a_failed_probe_still_gets_the_block():
    report = QAReport(
        tests_passed=False,
        tests_outcome="no_contract_test",
        commands=[_cmd("python3 -c 'import nope'", "probe", "failed", exit_code=1, output="boom")],
    )

    text = report.judge_evidence()

    assert NO_CONTRACT_TEST_SENTENCE in text
    assert DIAGNOSTIC_HEADING in text
    assert text.splitlines()[-1] == DIAGNOSTIC_RULE


# --- 029 T018: the per-command output limit is 1500 characters ---------------


def test_command_output_over_1500_characters_is_refused():
    """data-model.md: `output` is at most 1500 characters. The whole report's
    16,000 cap stays in the collector."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        CommandResult(command="x", kind="probe", outcome="failed", output="y" * 1501)


def test_command_output_of_exactly_1500_characters_is_accepted():
    """Guard, passes now: the limit is an upper bound, not a smaller size."""
    result = CommandResult(command="x", kind="probe", outcome="failed", output="y" * 1500)

    assert len(result.output) == 1500
