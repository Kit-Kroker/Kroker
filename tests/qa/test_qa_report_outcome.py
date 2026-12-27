"""T003 (029): the QA report's tests outcome and the QA input's commands.

Red first. Tests 1-4 read the new surface (`tests_outcome`, `tests_failed`,
the outcome validator, `QAInput.commands`) and fail until T004 adds it.
Guards 5-6 pin today's stored form and today's JSON schema; they must pass
now and stay green, because a report with the new fields left empty must
still be stored exactly as before.
"""

from __future__ import annotations

import json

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
