"""The board tools (T068): the happy-path rows of `.workspace/tmp/2026-12-11-p7-T068-contract.md`,
Part B.2 to B.4, over the five MCP tool files under `api/agent-gateway/tools/`.

Every row collects its failures in a list and asserts that the list is empty, so a missing tool
file fails the row by an assertion naming it. `test_board_tools_documents.py` takes the module
constants and the loaders below by name. The loaders read at call time, so a chaos twin may
monkeypatch `TOOLS_DIR` or `PERMISSIONS`.
"""

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT / "api" / "agent-gateway" / "tools"
PERMISSIONS = ROOT / "api" / "permissions.yaml"
CORE = ROOT / "api" / "control-plane" / "components" / "schemas" / "core" / "core.yaml"
TOOLS: tuple[str, ...] = (
    "board.read",
    "board.claim",
    "board.release",
    "board.evidence",
    "board.create_task",
)
PRINCIPAL_REF = "../../control-plane/components/schemas/core/core.yaml#/Principal"
REFUSALS: tuple[str, ...] = ("role_locked", "session_revoked", "stale_fence", "self_review")
LINE_CEILING = 1000
WAIT_PAYLOAD: dict[str, Any] = {
    "status": "wait",
    "retry_after_seconds": 30,
    "reason": "read quota is spent",
    "quota_class": "read",
}
TASK_ID = "task-1"
TIMESTAMP = "2026-12-11T00:00:00Z"
INPUTS: dict[str, list[dict[str, Any]]] = {
    "board.read": [
        {
            "run_id": "run_1",
            "filter": {"status": "open", "claimable_only": True, "criterion_ref": "crit-1"},
        },
        {"run_id": "run_1"},
    ],
    "board.claim": [{"task_id": TASK_ID}],
    "board.release": [{"task_id": TASK_ID, "fencing_value": 1}],
    "board.evidence": [
        {"task_id": TASK_ID, "fencing_value": 1, "commit": "a" * 40, "summary": "passed"},
        {"task_id": TASK_ID, "fencing_value": 1, "commit": "b" * 64, "summary": "passed"},
    ],
    "board.create_task": [
        {"title": "Fix bug", "criterion_ref": "crit-1"},
        {"title": "Fix bug", "criterion_ref": "crit-1", "run_id": "run_1"},
    ],
}
OK_OUTPUTS: dict[str, list[dict[str, Any]]] = {
    "board.read": [
        {
            "status": "ok",
            "tasks": [
                {
                    "task_id": TASK_ID,
                    "title": "Fix bug",
                    "status": "open",
                    "criterion_ref": "crit-1",
                    "claimant": None,
                    "lease_expires_at": None,
                    "claimable": True,
                },
                {
                    "task_id": "task-2",
                    "title": "Review the patch",
                    "status": "claimed",
                    "criterion_ref": None,
                    "claimant": {"id": "ses_1", "kind": "agent_session"},
                    "lease_expires_at": TIMESTAMP,
                    "claimable": False,
                },
            ],
        }
    ],
    "board.claim": [
        {"status": "ok", "claim_id": "claim-1", "fencing_value": 1, "lease_expires_at": TIMESTAMP}
    ],
    "board.release": [{"status": "ok", "ok": True}],
    "board.evidence": [{"status": "ok", "accepted": True, "evidence_id": "ev-1"}],
    "board.create_task": [{"status": "ok", "task_id": "task-1"}],
}


def tool_path(name: str) -> Path:
    return TOOLS_DIR / f"{name}.yaml"


def load_tool(name: str) -> dict[str, Any] | None:
    """The tool file as a mapping, or None when it is absent or does not parse as one."""
    path = tool_path(name)
    if not path.is_file():
        return None
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return None
    return document if isinstance(document, dict) else None


def _retrieve(uri: str) -> Resource:
    text = Path(urlparse(uri).path).read_text(encoding="utf-8")
    return Resource.from_contents(yaml.safe_load(text), default_specification=DRAFT202012)


REGISTRY: Registry = Registry(retrieve=_retrieve)


def validator_for(name: str, schema: dict[str, Any]) -> Draft202012Validator:
    """A validator for one part of a tool, rooted at the tool file so relative `$ref`s resolve."""
    rooted = {"$id": tool_path(name).as_uri(), **schema}
    return Draft202012Validator(
        rooted, registry=REGISTRY, format_checker=Draft202012Validator.FORMAT_CHECKER
    )


def rejects(validator: Draft202012Validator, payload: dict[str, Any]) -> str | None:
    """The first validation message for a payload, or None when the payload is accepted."""
    first = next(validator.iter_errors(payload), None)
    return None if first is None else first.message


def _part(name: str, key: str, failures: list[str]) -> dict[str, Any] | None:
    """One top-level part of a tool file; a missing file or part is recorded as a failure."""
    document = load_tool(name)
    if document is None:
        failures.append(f"{tool_path(name).name} is absent or does not parse as a mapping")
        return None
    part = document.get(key)
    if not isinstance(part, dict):
        failures.append(f"{name}: {key} is not a mapping")
        return None
    return part


def _const(arm: dict[str, Any]) -> object:
    props = arm.get("properties")
    status = props.get("status") if isinstance(props, dict) else None
    return status.get("const") if isinstance(status, dict) else None


def _arm(output: dict[str, Any], const: str) -> dict[str, Any] | None:
    for arm in output.get("oneOf") or []:
        if isinstance(arm, dict) and _const(arm) == const:
            return arm
    return None


def _refused(code: str) -> dict[str, Any]:
    return {"status": "refused", "code": code, "detail": "the gateway refused the call"}


def _refs(node: Any) -> list[str]:
    if isinstance(node, dict):
        found = [node["$ref"]] if isinstance(node.get("$ref"), str) else []
        for value in node.values():
            found += _refs(value)
        return found
    if isinstance(node, list):
        return [ref for item in node for ref in _refs(item)]
    return []


def test_each_output_is_a_three_arm_discriminated_envelope() -> None:
    failures: list[str] = []
    for name in TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        discriminator = output.get("discriminator")
        if not isinstance(discriminator, dict) or discriminator.get("propertyName") != "status":
            failures.append(f"{name}: output.discriminator is not propertyName status")
        arms = output.get("oneOf")
        if not isinstance(arms, list) or len(arms) != 3:
            failures.append(f"{name}: output.oneOf does not hold exactly three arms")
            continue
        consts: list[str] = []
        for arm in arms:
            if not isinstance(arm, dict):
                failures.append(f"{name}: an output arm is not a mapping")
                continue
            if arm.get("type") != "object" or arm.get("additionalProperties") is not False:
                failures.append(f"{name}: an arm is not object with additionalProperties false")
            consts.append(str(_const(arm)))
        if sorted(consts) != ["ok", "refused", "wait"]:
            failures.append(f"{name}: arm status consts are {consts}, expected ok, wait, refused")
    assert failures == []


def test_the_wait_arm_carries_retry_after_reason_and_an_optional_quota_class() -> None:
    failures: list[str] = []
    for name in TOOLS:
        output = _part(name, "output", failures)
        arm = None if output is None else _arm(output, "wait")
        if output is not None and arm is None:
            failures.append(f"{name}: output holds no wait arm")
        if arm is None:
            continue
        if set(arm.get("required") or []) != {"status", "retry_after_seconds", "reason"}:
            failures.append(f"{name}: wait arm requires {arm.get('required')}")
        props = arm.get("properties") or {}
        retry = props.get("retry_after_seconds") or {}
        if retry.get("type") != "integer" or retry.get("minimum") != 1:
            failures.append(f"{name}: wait retry_after_seconds is not an integer from 1")
        if "quota_class" not in props or "quota_class" in (arm.get("required") or []):
            failures.append(f"{name}: wait arm does not carry quota_class as an optional field")
    assert failures == []


def test_the_refused_arm_carries_the_four_refusal_codes() -> None:
    failures: list[str] = []
    for name in TOOLS:
        output = _part(name, "output", failures)
        arm = None if output is None else _arm(output, "refused")
        if output is not None and arm is None:
            failures.append(f"{name}: output holds no refused arm")
        if arm is None:
            continue
        if set(arm.get("required") or []) != {"status", "code", "detail"}:
            failures.append(f"{name}: refused arm requires {arm.get('required')}")
        code = (arm.get("properties") or {}).get("code") or {}
        if set(code.get("enum") or []) != set(REFUSALS):
            failures.append(f"{name}: refused code enum is {code.get('enum')}")
    assert failures == []


def test_each_input_schema_accepts_the_brief_payloads() -> None:
    failures: list[str] = []
    for name in TOOLS:
        schema = _part(name, "input", failures)
        if schema is None:
            continue
        validator = validator_for(name, schema)
        for payload in INPUTS[name]:
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"{name}: input {payload} is rejected: {problem}")
    assert failures == []


def test_each_ok_arm_accepts_its_brief_payload() -> None:
    failures: list[str] = []
    for name in TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        validator = validator_for(name, output)
        for payload in OK_OUTPUTS[name]:
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"{name}: ok payload {payload} is rejected: {problem}")
    assert failures == []


def test_wait_and_refused_payloads_validate_against_every_output() -> None:
    failures: list[str] = []
    for name in TOOLS:
        output = _part(name, "output", failures)
        if output is None:
            continue
        validator = validator_for(name, output)
        for payload in [WAIT_PAYLOAD, *(_refused(code) for code in REFUSALS)]:
            problem = rejects(validator, payload)
            if problem is not None:
                failures.append(f"{name}: {payload['status']} payload is rejected: {problem}")
    assert failures == []


def test_board_read_refers_to_the_principal_and_no_sub_pointer() -> None:
    failures: list[str] = []
    for name in TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        refs = _refs(document)
        if name == "board.read" and refs != [PRINCIPAL_REF]:
            failures.append(f"{name}: $refs are {refs}, expected exactly [{PRINCIPAL_REF}]")
        if name != "board.read" and refs:
            failures.append(f"{name}: carries $refs {refs}, expected none")
    assert failures == []
