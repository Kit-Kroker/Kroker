"""The Lab tools (T070): the happy-path rows of `.workspace/tmp/2026-12-12-p7-T070-contract.md`,
Part B (F-T70-c, F-T70-d, F-T70-e), over the four MCP tool files T070 adds under
`api/agent-gateway/tools/`: `lab.propose`, `lab.submit`, `lab.compare` and `lab.flag`.

The envelope and loaders come from `test_board_tools.py` (T068) and the property walk from
`test_gateway_tools.py` (T069) by name. Every row collects its failures in a list and asserts that
the list is empty, so a missing tool file fails the row by an assertion naming it.
`test_lab_tools_documents.py` takes the constants below by name.
"""

from typing import Any

from tests.contracts.test_board_tools import (
    REFUSALS,
    _arm,
    _const,
    _part,
    rejects,
    validator_for,
)
from tests.contracts.test_gateway_tools import _properties

LAB_TOOLS: tuple[str, ...] = ("lab.propose", "lab.submit", "lab.compare", "lab.flag")
ISLANDS: tuple[str, ...] = ("review", "planning", "build", "research", "design")
GATES: tuple[str, ...] = ("task_literals", "task_id_branching", "evaluator_file_reads")
PREFERRED: tuple[str, ...] = ("experiment_a", "experiment_b", "tie", "inconclusive")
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
SHA40 = "a" * 40
SHA64 = "b" * 64
WAIT_PAYLOAD: dict[str, Any] = {
    "status": "wait",
    "retry_after_seconds": 30,
    "reason": "validation quota is spent",
    "quota_class": "validation",
}
GATE_REFUSED_PAYLOAD: dict[str, Any] = {
    "status": "gate_refused",
    "proposal_id": "prp_1",
    "commit": SHA40,
    "quota_spent": False,
    "failed_gates": ["task_id_branching"],
    "reason": "branched on task id",
}
GATE_REFUSED_MULTI: dict[str, Any] = {
    **GATE_REFUSED_PAYLOAD,
    "failed_gates": ["task_literals", "evaluator_file_reads"],
    "reason": "two gates failed",
}
EXPERIMENT_A: dict[str, Any] = {
    "validation": 0.85,
    "cost": 1.2,
    "latency_ms": 400,
    "code_size": 120,
    "flag_count": 0,
}
EXPERIMENT_B: dict[str, Any] = {
    "validation": None,
    "cost": None,
    "latency_ms": None,
    "code_size": None,
    "flag_count": 1,
}
COMPARE_OK: dict[str, Any] = {
    "status": "ok",
    "advisory": True,
    "experiment_a": "exp_1",
    "experiment_b": "exp_2",
    "summary": "exp_1 is faster",
    "metrics_comparison": {"experiment_a": EXPERIMENT_A, "experiment_b": EXPERIMENT_B},
}
INPUTS: dict[str, list[dict[str, Any]]] = {
    "lab.propose": [
        *({"island": island, "parent": None, "hypothesis_doc": "doc_1"} for island in ISLANDS),
        {
            "island": "build",
            "parent": "exp_1",
            "hypothesis_doc": "doc_2",
            "title": "Try caching",
            "summary": "Reduce latency",
        },
    ],
    "lab.submit": [
        {"proposal_id": "prp_1", "commit": SHA40},
        {"proposal_id": "prp_1", "commit": SHA64},
    ],
    "lab.compare": [
        {"experiment_a": "exp_1", "experiment_b": "exp_2"},
        {"experiment_a": "exp_1", "experiment_b": "exp_2", "focus": "latency"},
    ],
    "lab.flag": [
        {"experiment_id": "exp_1", "reason": "suspicious metric"},
        {"experiment_id": "exp_1", "reason": "suspicious metric", "kind": "flagged"},
    ],
}
OK_OUTPUTS: dict[str, list[dict[str, Any]]] = {
    "lab.propose": [
        {
            "status": "ok",
            "proposal_id": "prp_1",
            "proposal_kind": "proposal",
            "island": "research",
            "parent": None,
        },
        {
            "status": "ok",
            "proposal_id": "prp_1",
            "proposal_kind": "proposal",
            "island": "research",
            "parent": "exp_1",
        },
    ],
    "lab.submit": [
        {
            "status": "ok",
            "submission_id": "prp_2",
            "proposal_id": "prp_1",
            "commit": SHA40,
            "gates_passed": True,
            "quota_spent": True,
        }
    ],
    "lab.compare": [
        COMPARE_OK,
        *({**COMPARE_OK, "preferred": value} for value in PREFERRED),
    ],
    "lab.flag": [
        {
            "status": "ok",
            "flag_proposal_id": "prp_3",
            "experiment_id": "exp_1",
            "proposal_only": True,
            "proposal_kind": "flag",
        }
    ],
}


def _refused(code: str) -> dict[str, Any]:
    return {"status": "refused", "code": code, "detail": "the gateway refused the call"}


def _arms(output: dict[str, Any]) -> list[str]:
    arms = output.get("oneOf")
    if not isinstance(arms, list):
        return []
    return sorted(str(_const(arm)) for arm in arms if isinstance(arm, dict))


def test_each_envelope_is_a_discriminated_oneof_of_its_arms() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        discriminator = output.get("discriminator")
        if not isinstance(discriminator, dict) or discriminator.get("propertyName") != "status":
            failures.append(f"{name}: output.discriminator is not propertyName status")
        expected = ["ok", "refused", "wait"]
        if name == "lab.submit":
            expected = ["gate_refused", "ok", "refused", "wait"]
        if _arms(output) != expected:
            failures.append(f"{name}: arm consts are {_arms(output)}, expected {expected}")
        for arm in output.get("oneOf") or []:
            if not isinstance(arm, dict) or arm.get("type") != "object":
                failures.append(f"{name}: an arm is not type object")
            elif arm.get("additionalProperties") is not False:
                failures.append(f"{name}: an arm does not set additionalProperties false")
    assert failures == [], failures


def test_the_gate_refused_arm_costs_no_quota_and_names_non_empty_gates() -> None:
    failures: list[str] = []
    output = _part("lab.submit", "output", failures)
    arm = None if output is None else _arm(output, "gate_refused")
    if output is not None and arm is None:
        failures.append("lab.submit: output holds no gate_refused arm")
    if arm is not None:
        required = {"status", "proposal_id", "commit", "quota_spent", "failed_gates", "reason"}
        if set(arm.get("required") or []) != required:
            failures.append(f"lab.submit: gate_refused arm requires {arm.get('required')}")
        props = arm.get("properties") or {}
        if (props.get("quota_spent") or {}).get("const") is not False:
            failures.append("lab.submit: gate_refused quota_spent is not const false")
        gates = props.get("failed_gates") or {}
        if gates.get("type") != "array" or gates.get("minItems") != 1:
            failures.append("lab.submit: failed_gates is not a non-empty array")
        enum = (gates.get("items") or {}).get("enum")
        if (
            set(enum or []) != set(GATES)
            or (gates.get("items") or {}).get("x-open-enum") is not True
        ):
            failures.append(f"lab.submit: failed_gates items are {gates.get('items')}")
    assert failures == [], failures


def test_the_wait_and_refused_arms_are_standard_on_all_four() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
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
    for name in LAB_TOOLS:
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
    for name in LAB_TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        validator = validator_for(name, output)
        for payload in OK_OUTPUTS[name]:
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"{name}: ok payload {payload} is rejected: {problem}")
    assert failures == [], failures


def test_gate_refused_payloads_validate_against_lab_submit() -> None:
    failures: list[str] = []
    output = _part("lab.submit", "output", failures)
    if output is not None:
        validator = validator_for("lab.submit", output)
        for payload in (GATE_REFUSED_PAYLOAD, GATE_REFUSED_MULTI):
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"lab.submit: gate_refused {payload} is rejected: {problem}")
    assert failures == [], failures


def test_wait_and_refused_payloads_validate_against_every_output() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        validator = validator_for(name, output)
        for payload in [WAIT_PAYLOAD, *(_refused(code) for code in REFUSALS)]:
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"{name}: {payload['status']} payload is rejected: {problem}")
    assert failures == [], failures


def test_compare_output_declares_no_hidden_field_and_refuses_one() -> None:
    failures: list[str] = []
    output = _part("lab.compare", "output", failures)
    if output is not None:
        leaked = sorted(_properties(output) & set(FORBIDDEN_FIELDS))
        if leaked:
            failures.append(f"lab.compare: output declares hidden-set fields {leaked}")
        validator = validator_for("lab.compare", output)
        for field in FORBIDDEN_FIELDS:
            payload = {
                **COMPARE_OK,
                "metrics_comparison": {
                    "experiment_a": {**EXPERIMENT_A, field: 1},
                    "experiment_b": EXPERIMENT_B,
                },
            }
            if rejects(validator, payload) is None:
                failures.append(f"lab.compare: a metrics object carrying {field!r} is accepted")
    assert failures == [], failures
