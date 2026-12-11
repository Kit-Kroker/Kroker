"""The gateway tools (T069): the happy-path rows of `.workspace/tmp/2026-12-12-p7-T069-contract.md`,
Part B.2 to B.4, over the nine MCP tool files under `api/agent-gateway/tools/` that T069 adds.

The envelope and loaders come from `test_board_tools.py` (T068) by name. Every row collects its
failures in a list and asserts that the list is empty, so a missing tool file fails the row by an
assertion naming it. `test_gateway_tools_documents.py` takes the constants below by name.
"""

from typing import Any

from jsonschema import Draft202012Validator

from tests.contracts.test_board_tools import (
    REFUSALS,
    _arm,
    _const,
    _part,
    _refs,
    load_tool,
    rejects,
    validator_for,
)

GATEWAY_TOOLS: tuple[str, ...] = (
    "brain.read",
    "brain.write",
    "repo.write",
    "tests.run",
    "sandbox.run",
    "review.comment",
    "metrics.read",
    "activity.read",
    "archive.read",
)
FOUR_ARM_TOOLS: tuple[str, ...] = ("brain.write",)
ACTIVITY_REF = "../../data-plane/components/schemas/swarm/ActivityRow.yaml#/ActivityRow"
SCRIPT_TIERS: tuple[str, ...] = (
    "script",
    "container",
    "container-nested",
    "microvm",
    "process",
)
ISLANDS: tuple[str, ...] = ("review", "planning", "build", "research", "design")
FORBIDDEN_FIELDS: tuple[str, ...] = (
    "hidden",
    "hidden_score",
    "hidden_cases",
    "gap",
    "case_text",
    "case_inputs",
    "templates",
    "seed",
)
TIMESTAMP = "2026-12-12T00:00:00Z"
SHA40 = "a" * 40
SHA64 = "b" * 64
WAIT_PAYLOAD: dict[str, Any] = {
    "status": "wait",
    "retry_after_seconds": 30,
    "reason": "read quota is spent",
    "quota_class": "read",
}
QUARANTINED_PAYLOAD: dict[str, Any] = {
    "status": "quarantined",
    "quarantine_id": "q_1",
    "reason": "instruction-like text",
    "matched_rules": ["rule_skip_review"],
}
EXPERIMENT: dict[str, Any] = {
    "id": "exp_1",
    "change": "diff_1",
    "island": "research",
    "parent": None,
    "author": "ses_1",
    "status": "evaluated",
    "validation": 0.85,
    "cost": 1.2,
    "latency_ms": 500,
    "code_size": 120,
    "flag_count": 0,
    "eligible_parent": True,
}
INPUTS: dict[str, list[dict[str, Any]]] = {
    "brain.read": [
        {"doc_id": "doc_1"},
        {"doc_id": "doc_1", "version": "ver_1"},
        {"path": "how-to/run-perf-tests.md"},
        {"path": "how-to/run-perf-tests.md", "space": "how-tos", "version": "ver_1"},
    ],
    "brain.write": [
        {
            "space": "how-tos",
            "doc": "how-to/a.md",
            "base_version": "ver_1",
            "text": "updated",
            "note": "fix",
        },
        {"space": "how-tos", "doc": "how-to/new.md", "base_version": None, "text": "new doc"},
    ],
    "repo.write": [
        {"branch": "agent/builder-1/t1", "commit": SHA40, "fencing_value": 1},
        {"branch": "agent/builder-1/t1", "commit": SHA64, "fencing_value": 1},
    ],
    "tests.run": [{"commit": SHA40, "selector": "tests/contracts/test_agent_roles.py"}],
    "sandbox.run": [
        *({"script_tier": tier, "code": "print(1)"} for tier in SCRIPT_TIERS),
        {"script_tier": "script", "code": "print(1)", "timeout_seconds": 30},
    ],
    "review.comment": [
        {"target": "task-1", "comment": "LGTM on style"},
        {"target": "task-1", "comment": "nit", "path": "src/a.py", "line": 12},
    ],
    "metrics.read": [
        {"scope": "prj_1"},
        {"scope": "prj_1", "period": "7d"},
    ],
    "activity.read": [
        {"run_id": "run_1"},
        {"run_id": "run_1", "limit": 50},
    ],
    "archive.read": [
        *({"island": island} for island in ISLANDS),
        {"island": "research", "limit": 20},
    ],
}
OK_OUTPUTS: dict[str, list[dict[str, Any]]] = {
    "brain.read": [
        {
            "status": "ok",
            "doc_id": "doc_1",
            "path": "how-to/run-perf-tests.md",
            "version": "ver_1",
            "text": "# body",
            "read_logged": True,
            "logged_at": TIMESTAMP,
        },
        {
            "status": "ok",
            "doc_id": "doc_1",
            "version": "ver_1",
            "text": "# body",
            "read_logged": True,
            "logged_at": TIMESTAMP,
        },
    ],
    "brain.write": [
        {"status": "ok", "doc_id": "doc_1", "version": "ver_2", "merged": False},
        {"status": "ok", "doc_id": "doc_1", "version": "ver_2"},
    ],
    "repo.write": [{"status": "ok", "branch": "agent/builder-1/t1", "pushed_commit": SHA40}],
    "tests.run": [
        {
            "status": "ok",
            "commit": SHA40,
            "passed": 10,
            "failed": 0,
            "skipped": 1,
            "duration_ms": 420,
            "summary": "10 passed, 1 skipped",
        }
    ],
    "sandbox.run": [
        {"status": "ok", "exit_code": 0, "stdout": "1\n", "stderr": "", "duration_ms": 15}
    ],
    "review.comment": [{"status": "ok", "ok": True, "comment_id": "cmt_1"}],
    "metrics.read": [
        {
            "status": "ok",
            "scope": "prj_1",
            "aggregates": [
                {
                    "metric": "validation_pass_rate",
                    "value": 0.92,
                    "unit": "ratio",
                    "sample_count": 10,
                }
            ],
        },
        {
            "status": "ok",
            "scope": "prj_1",
            "aggregates": [{"metric": "validation_pass_rate", "value": None}],
        },
    ],
    "activity.read": [
        {
            "status": "ok",
            "run_id": "run_1",
            "items": [
                {
                    "time": TIMESTAMP,
                    "principal": "ses_1",
                    "glyph": "bot",
                    "text": "claimed task-1",
                }
            ],
        }
    ],
    "archive.read": [{"status": "ok", "island": "research", "experiments": [EXPERIMENT]}],
}


def _refused(code: str) -> dict[str, Any]:
    return {"status": "refused", "code": code, "detail": "the gateway refused the call"}


def _properties(node: Any) -> set[str]:
    """Every property name declared anywhere under a schema node."""
    found: set[str] = set()
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            found |= {str(key) for key in props}
        for value in node.values():
            found |= _properties(value)
    elif isinstance(node, list):
        for item in node:
            found |= _properties(item)
    return found


def _arms_by_const(output: dict[str, Any]) -> list[str]:
    arms = output.get("oneOf")
    if not isinstance(arms, list):
        return []
    return sorted(str(_const(arm)) for arm in arms if isinstance(arm, dict))


def test_each_envelope_is_a_discriminated_oneof_of_its_arms() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        discriminator = output.get("discriminator")
        if not isinstance(discriminator, dict) or discriminator.get("propertyName") != "status":
            failures.append(f"{name}: output.discriminator is not propertyName status")
        expected = ["ok", "quarantined", "refused", "wait"]
        if name not in FOUR_ARM_TOOLS:
            expected.remove("quarantined")
        arms = output.get("oneOf")
        if not isinstance(arms, list):
            failures.append(f"{name}: output.oneOf is not a list")
            continue
        if _arms_by_const(output) != sorted(expected):
            failures.append(f"{name}: arm consts are {_arms_by_const(output)}, expected {expected}")
        for arm in arms:
            if not isinstance(arm, dict) or arm.get("type") != "object":
                failures.append(f"{name}: an arm is not type object")
            elif arm.get("additionalProperties") is not False:
                failures.append(f"{name}: an arm does not set additionalProperties false")
    assert failures == [], failures


def test_the_quarantined_arm_of_brain_write_requires_its_fields() -> None:
    failures: list[str] = []
    output = _part("brain.write", "output", failures)
    arm = None if output is None else _arm(output, "quarantined")
    if output is not None and arm is None:
        failures.append("brain.write: output holds no quarantined arm")
    if arm is not None:
        if set(arm.get("required") or []) != {"status", "quarantine_id", "reason", "matched_rules"}:
            failures.append(f"brain.write: quarantined arm requires {arm.get('required')}")
        matched = (arm.get("properties") or {}).get("matched_rules") or {}
        if matched.get("type") != "array" or matched.get("minItems") != 1:
            failures.append("brain.write: matched_rules is not an array with minItems 1")
    assert failures == [], failures


def test_the_wait_and_refused_arms_are_standard_on_all_nine() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        wait = _arm(output, "wait")
        if wait is None:
            failures.append(f"{name}: output holds no wait arm")
        else:
            if set(wait.get("required") or []) != {"status", "retry_after_seconds", "reason"}:
                failures.append(f"{name}: wait arm requires {wait.get('required')}")
            retry = (wait.get("properties") or {}).get("retry_after_seconds") or {}
            if retry.get("type") != "integer" or retry.get("minimum") != 1:
                failures.append(f"{name}: wait retry_after_seconds is not an integer from 1")
        refused = _arm(output, "refused")
        if refused is None:
            failures.append(f"{name}: output holds no refused arm")
            continue
        if set(refused.get("required") or []) != {"status", "code", "detail"}:
            failures.append(f"{name}: refused arm requires {refused.get('required')}")
        code = (refused.get("properties") or {}).get("code") or {}
        if set(code.get("enum") or []) != set(REFUSALS):
            failures.append(f"{name}: refused code enum is {code.get('enum')}")
    assert failures == [], failures


def test_each_input_schema_accepts_its_brief_payloads() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        schema = _part(name, "input", failures)
        if schema is None:
            continue
        validator = validator_for(name, schema)
        for payload in INPUTS[name]:
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"{name}: input {payload} is rejected: {problem}")
    assert failures == [], failures


def test_each_ok_arm_accepts_its_brief_payload() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        validator = validator_for(name, output)
        for payload in OK_OUTPUTS[name]:
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"{name}: ok payload {payload} is rejected: {problem}")
    assert failures == [], failures


def test_the_quarantined_payload_validates_against_brain_write() -> None:
    failures: list[str] = []
    output = _part("brain.write", "output", failures)
    if output is not None:
        problem = rejects(validator_for("brain.write", output), QUARANTINED_PAYLOAD)
        if problem is not None:
            failures.append(f"brain.write: quarantined payload is rejected: {problem}")
    assert failures == [], failures


def test_wait_and_refused_payloads_validate_against_every_output() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        validator = validator_for(name, output)
        for payload in [WAIT_PAYLOAD, *(_refused(code) for code in REFUSALS)]:
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"{name}: {payload['status']} payload is rejected: {problem}")
    assert failures == [], failures


def test_activity_read_refers_to_activity_row_and_no_other_tool_refers() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        refs = _refs(document)
        if name == "activity.read" and refs != [ACTIVITY_REF]:
            failures.append(f"{name}: $refs are {refs}, expected exactly [{ACTIVITY_REF}]")
        if name != "activity.read" and refs:
            failures.append(f"{name}: carries $refs {refs}, expected none")
    assert failures == [], failures


def test_metrics_and_archive_outputs_hold_no_hidden_field() -> None:
    failures: list[str] = []
    for name in ("metrics.read", "archive.read"):
        output = _part(name, "output", failures)
        if output is None:
            continue
        leaked = sorted(_properties(output) & set(FORBIDDEN_FIELDS))
        if leaked:
            failures.append(f"{name}: output declares hidden-set fields {leaked}")
        validator: Draft202012Validator = validator_for(name, output)
        ok = OK_OUTPUTS[name][0]
        for field in FORBIDDEN_FIELDS:
            problem = rejects(validator, {**ok, field: "x"})
            if problem is None:
                failures.append(f"{name}: an ok payload carrying {field!r} is accepted")
    assert failures == [], failures


def test_archive_experiment_item_holds_its_documented_fields_only() -> None:
    failures: list[str] = []
    output = _part("archive.read", "output", failures)
    if output is not None:
        validator = validator_for("archive.read", output)
        for extra in ("hidden_score", "case_text", "seed"):
            problem = rejects(
                validator,
                {
                    "status": "ok",
                    "island": "research",
                    "experiments": [{**EXPERIMENT, extra: 1}],
                },
            )
            if problem is None:
                failures.append(f"archive.read: an experiment carrying {extra!r} is accepted")
    assert failures == [], failures
