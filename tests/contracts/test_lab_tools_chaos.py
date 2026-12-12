"""The Lab tools (T070), the chaos twin: negative, boundary, gate-refusal, no-hidden,
proposal-only and drift rows of `.workspace/tmp/2026-12-12-p7-T070-contract.md`, Part B
(F-T70-a to F-T70-e) and Part C.

Each row builds a payload the happy file accepts, breaks it in one place, and requires the tool
schema to refuse it. A row first shows that the unbroken payload is accepted, so a refusal is the
break's doing. A missing tool file is recorded as a failure of every row that needs it, never a
pass. Each row collects its failures and asserts that the list is empty.
"""

import copy
from collections.abc import Iterable
from typing import Any

from jsonschema import Draft202012Validator
from referencing.exceptions import Unresolvable

import scripts.contracts.agent_roles as agent_roles
from tests.contracts import test_board_tools as board
from tests.contracts.test_board_tools import REFUSALS, load_tool, rejects, tool_path, validator_for
from tests.contracts.test_lab_tools import (
    COMPARE_OK,
    EXPERIMENT_A,
    EXPERIMENT_B,
    FORBIDDEN_FIELDS,
    GATE_REFUSED_MULTI,
    GATE_REFUSED_PAYLOAD,
    GATES,
    INPUTS,
    ISLANDS,
    LAB_TOOLS,
    OK_OUTPUTS,
    PREFERRED,
    SHA40,
    WAIT_PAYLOAD,
)

ABSENT: Any = object()
BLANKS: tuple[str, ...] = ("", " ", "   ", "\t", "\n \t")
BAD_COMMITS: tuple[str, ...] = (
    "abc",
    "a" * 7,
    "a" * 39,
    "a" * 41,
    "a" * 63,
    "a" * 65,
    "A" * 40,
    "A" * 64,
    "g" * 40,
    "z" * 64,
    "a" * 39 + "G",
    "a" * 20 + " " + "a" * 19,
    "",
)
BAD_COUNTS: tuple[Any, ...] = (-1, -9, 1.5, "1", None, True)
Steps = tuple[Any, ...]
Break = tuple[Steps, Any]


def _with(base: dict[str, Any], path: Steps, value: Any = ABSENT) -> dict[str, Any]:
    """A deep copy of `base` with the node at `path` set to `value`, or removed when ABSENT."""
    clone = copy.deepcopy(base)
    node: Any = clone
    for step in path[:-1]:
        node = node[step]
    if value is ABSENT:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return clone


def _validator(name: str, key: str, failures: list[str]) -> Draft202012Validator | None:
    """The validator for the `input` or `output` of one tool; absence is recorded as a failure."""
    document = load_tool(name)
    if document is None:
        failures.append(f"{name}: {tool_path(name).name} is absent or does not parse as a mapping")
        return None
    schema = document.get(key)
    if not isinstance(schema, dict):
        failures.append(f"{name}: {key} is not a mapping")
        return None
    return validator_for(name, schema)


def _verdict(validator: Draft202012Validator, payload: dict[str, Any]) -> str | None:
    """The refusal message for a payload, None when accepted, or a note when `$ref`s fail."""
    try:
        return rejects(validator, payload)
    except Unresolvable as error:
        return f"unresolvable $ref: {error}"


def _premise(
    name: str, validator: Draft202012Validator, payload: dict[str, Any], failures: list[str]
) -> bool:
    problem = _verdict(validator, payload)
    if problem is not None:
        failures.append(f"{name}: the unbroken payload {payload} is refused: {problem}")
    return problem is None


def _refuses(
    name: str,
    validator: Draft202012Validator,
    payload: dict[str, Any],
    label: str,
    failures: list[str],
) -> None:
    if _verdict(validator, payload) is None:
        failures.append(f"{name}: {label} is accepted: {payload}")


def _accepts(
    name: str,
    validator: Draft202012Validator,
    payload: dict[str, Any],
    label: str,
    failures: list[str],
) -> None:
    problem = _verdict(validator, payload)
    if problem is not None:
        failures.append(f"{name}: {label} is refused: {problem}")


def _sweep(
    name: str,
    key: str,
    base: dict[str, Any],
    breaks: Iterable[Break],
    failures: list[str],
    good: Iterable[Break] = (),
) -> None:
    """Show `base` is accepted, then each break refused and each `good` change still accepted."""
    validator = _validator(name, key, failures)
    if validator is None or not _premise(name, validator, base, failures):
        return
    for path, value in breaks:
        label = f"{'.'.join(str(step) for step in path)} -> {value!r}"
        _refuses(name, validator, _with(base, path, value), label, failures)
    for path, value in good:
        label = f"{'.'.join(str(step) for step in path)} -> {value!r}"
        _accepts(name, validator, _with(base, path, value), label, failures)


def _vals(*values: Any) -> tuple[Any, ...]:
    return values


def _refused(code: str = "stale_fence") -> dict[str, Any]:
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


def _declared(node: Any, key: str) -> list[dict[str, Any]]:
    """Every schema declared under a `properties` mapping as `key`, anywhere below `node`."""
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict) and isinstance(props.get(key), dict):
            found.append(props[key])
        for value in node.values():
            found += _declared(value, key)
    elif isinstance(node, list):
        for item in node:
            found += _declared(item, key)
    return found


def _properties(node: Any) -> set[str]:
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


BLANK_CASES: tuple[tuple[str, int, tuple[str, ...]], ...] = (
    ("lab.propose", -1, ("parent", "hypothesis_doc", "title", "summary")),
    ("lab.submit", 0, ("proposal_id",)),
    ("lab.compare", 1, ("experiment_a", "experiment_b", "focus")),
    ("lab.flag", 0, ("experiment_id", "reason")),
)
REQUIRED_INPUT: dict[str, tuple[str, ...]] = {
    "lab.propose": ("island", "parent", "hypothesis_doc"),
    "lab.submit": ("proposal_id", "commit"),
    "lab.compare": ("experiment_a", "experiment_b"),
    "lab.flag": ("experiment_id", "reason"),
}
SYSTEM_FIELDS: tuple[str, ...] = ("verdict", "score", "approved", "scored", "transition_id")


def test_c01_every_input_refuses_an_unknown_property() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        validator = _validator(name, "input", failures)
        if validator is None:
            continue
        for base in INPUTS[name]:
            if not _premise(name, validator, base, failures):
                continue
            _refuses(name, validator, {**base, "extra": 1}, "an unknown property", failures)
            _refuses(name, validator, {**base, "hidden": True}, "a hidden property", failures)
    assert failures == [], failures


def test_c02_every_input_refuses_each_missing_required_field_and_an_empty_input() -> None:
    failures: list[str] = []
    for name, fields in REQUIRED_INPUT.items():
        base = INPUTS[name][-1]
        breaks: list[Break] = [((field,), ABSENT) for field in fields]
        _sweep(name, "input", base, breaks, failures)
        validator = _validator(name, "input", failures)
        if validator is not None:
            _refuses(name, validator, {}, "an empty input", failures)
    propose = _validator("lab.propose", "input", failures)
    if propose is not None:
        orphan = {"island": "build", "hypothesis_doc": "doc_1"}
        _refuses("lab.propose", propose, orphan, "a proposal without the parent key", failures)
        _accepts("lab.propose", propose, {**orphan, "parent": None}, "a null parent", failures)
    assert failures == [], failures


def test_c03_blank_and_empty_text_is_refused_where_text_is_required() -> None:
    failures: list[str] = []
    for name, index, fields in BLANK_CASES:
        breaks: list[Break] = [((field,), blank) for field in fields for blank in BLANKS]
        breaks += [((field,), bad) for field in fields for bad in (5, ["x"])]
        _sweep(name, "input", INPUTS[name][index], breaks, failures)
    _sweep(
        "lab.propose",
        "input",
        INPUTS["lab.propose"][-1],
        [(("parent",), "exp 1"), (("parent",), 7)],
        failures,
        [(("parent",), None)],
    )
    assert failures == [], failures


def test_c04_lab_propose_refuses_a_stray_island() -> None:
    failures: list[str] = []
    base = INPUTS["lab.propose"][0]
    stray = ("hidden", "unknown", "", "Review", "ops", " build", None, ["build"], 3)
    breaks: list[Break] = [(("island",), bad) for bad in stray]
    good: list[Break] = [(("island",), island) for island in ISLANDS]
    _sweep("lab.propose", "input", base, breaks, failures, good)
    ok = OK_OUTPUTS["lab.propose"][0]
    outs: list[Break] = [(("island",), bad) for bad in ("hidden", "", "ops")]
    _sweep("lab.propose", "output", ok, outs, failures)
    assert failures == [], failures


def test_c05_lab_submit_refuses_a_stray_commit_and_a_stray_proposal() -> None:
    failures: list[str] = []
    name = "lab.submit"
    base = INPUTS[name][0]
    commits: list[Break] = [(("commit",), bad) for bad in (*BAD_COMMITS, " " + SHA40, None, 7)]
    good: list[Break] = [(("commit",), "0123456789abcdef" * 4), (("commit",), "0" * 40)]
    _sweep(name, "input", base, commits, failures, good)
    ok = OK_OUTPUTS[name][0]
    outs: list[Break] = [(("commit",), bad) for bad in BAD_COMMITS]
    _sweep(name, "output", ok, outs, failures)
    gate: list[Break] = [(("commit",), bad) for bad in BAD_COMMITS]
    _sweep(name, "output", GATE_REFUSED_PAYLOAD, gate, failures)
    assert failures == [], failures


def test_c06_lab_flag_refuses_a_kind_that_is_not_a_string() -> None:
    failures: list[str] = []
    base = INPUTS["lab.flag"][1]
    kinds: list[Break] = [(("kind",), bad) for bad in _vals(5, None, True, ["flagged"], {}, 1.5)]
    _sweep("lab.flag", "input", base, kinds, failures, [(("kind",), "flagged")])
    assert failures == [], failures


def test_c07_the_closed_and_open_enums_declare_their_flag_and_exact_values() -> None:
    failures: list[str] = []
    wanted: tuple[tuple[str, str, str, tuple[str, ...], bool], ...] = (
        ("lab.propose", "input", "island", ISLANDS, False),
        ("lab.propose", "output", "island", ISLANDS, False),
        ("lab.flag", "input", "kind", ("flagged",), True),
        ("lab.compare", "output", "preferred", PREFERRED, False),
    )
    for name, key, field, values, open_enum in wanted:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        found = _declared(document.get(key), field)
        if not found:
            failures.append(f"{name}: {key} declares no {field}")
        for schema in found:
            if field != "preferred" and schema.get("x-open-enum") is not open_enum:
                failures.append(
                    f"{name}: {key}.{field} x-open-enum is {schema.get('x-open-enum')!r}"
                )
            if schema.get("enum") != list(values):
                failures.append(f"{name}: {key}.{field} enum is {schema.get('enum')}")
    submit = load_tool("lab.submit")
    if submit is not None:
        for schema in _declared(submit.get("output"), "failed_gates"):
            items = schema.get("items") or {}
            if items.get("x-open-enum") is not True or set(items.get("enum") or []) != set(GATES):
                failures.append(f"lab.submit: failed_gates items are {items}")
    assert failures == [], failures


def test_c08_every_output_arm_refuses_an_unknown_property() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        validator = _validator(name, "output", failures)
        if validator is None:
            continue
        arms = {"ok": OK_OUTPUTS[name][0], "wait": WAIT_PAYLOAD, "refused": _refused()}
        if name == "lab.submit":
            arms["gate_refused"] = GATE_REFUSED_PAYLOAD
        for arm, payload in arms.items():
            if not _premise(name, validator, payload, failures):
                continue
            _refuses(name, validator, {**payload, "extra": 1}, f"{arm} plus extra", failures)
            _refuses(name, validator, {**payload, "hidden": 1}, f"{arm} plus hidden", failures)
    assert failures == [], failures


def test_c09_a_wait_arm_below_one_second_or_without_a_reason_is_refused() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        retries: list[Break] = [
            (("retry_after_seconds",), bad) for bad in (0, -1, -5, 0.5, 1.5, "30", None, True)
        ]
        reasons: list[Break] = [(("reason",), bad) for bad in (*BLANKS, None, 7)]
        quotas: list[Break] = [(("quota_class",), bad) for bad in ("", " ", "a b", None, 1)]
        missing: list[Break] = [((field,), ABSENT) for field in ("retry_after_seconds", "reason")]
        missing.append((("status",), ABSENT))
        good: list[Break] = [(("retry_after_seconds",), 1), (("quota_class",), ABSENT)]
        _sweep(
            name, "output", WAIT_PAYLOAD, [*retries, *reasons, *quotas, *missing], failures, good
        )
    assert failures == [], failures


def test_c10_a_refused_arm_with_a_stray_code_or_no_detail_is_refused() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        codes = (
            "quota_exceeded",
            "not_found",
            "gate_refused",
            "forbidden",
            "wait",
            "",
            "SELF_REVIEW",
        )
        stray: list[Break] = [(("code",), code) for code in codes]
        stray += [(("code",), bad) for bad in (None, 3, ["self_review"])]
        details: list[Break] = [(("detail",), bad) for bad in (*BLANKS, None, 7)]
        missing: list[Break] = [((field,), ABSENT) for field in ("code", "detail", "status")]
        good: list[Break] = [(("code",), code) for code in REFUSALS]
        _sweep(name, "output", _refused(), [*stray, *details, *missing], failures, good)
        validator = _validator(name, "output", failures)
        if validator is not None:
            _refuses(name, validator, {"status": "refused"}, "a bare refusal", failures)
            _refuses(
                name, validator, {"status": "failed", "detail": "x"}, "status failed", failures
            )
            _refuses(name, validator, {}, "an empty output", failures)
    assert failures == [], failures


def test_c11_the_arms_do_not_bleed_into_one_another() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        validator = _validator(name, "output", failures)
        if validator is None:
            continue
        ok = OK_OUTPUTS[name][0]
        mixes = {
            "a wait carrying a code": {**WAIT_PAYLOAD, "code": "role_locked"},
            "a wait carrying a detail": {**WAIT_PAYLOAD, "detail": "x"},
            "a refusal carrying retry_after_seconds": {**_refused(), "retry_after_seconds": 3},
            "a refusal carrying a reason": {**_refused(), "reason": "x"},
            "an ok carrying a code": {**ok, "code": "role_locked"},
            "an ok carrying retry_after_seconds": {**ok, "retry_after_seconds": 3},
            "a wait with the ok status": {**WAIT_PAYLOAD, "status": "ok"},
            "a refusal with the wait status": {**_refused(), "status": "wait"},
            "a refusal with the gate_refused status": {**_refused(), "status": "gate_refused"},
        }
        for label, payload in mixes.items():
            _refuses(name, validator, payload, label, failures)
        if name != "lab.submit":
            _refuses(name, validator, GATE_REFUSED_PAYLOAD, "a gate_refused arm", failures)
    assert failures == [], failures


def test_c12_a_gate_refusal_costs_no_quota_and_names_a_failed_gate() -> None:
    failures: list[str] = []
    name = "lab.submit"
    breaks: list[Break] = [(("quota_spent",), bad) for bad in (True, "false", 0, None, ABSENT)]
    breaks += [
        (("failed_gates",), bad) for bad in _vals([], ABSENT, "task_literals", None, {}, [5])
    ]
    breaks += [(("failed_gates",), [None]), (("failed_gates",), [["task_literals"]])]
    breaks += [(("reason",), bad) for bad in (*BLANKS, None, ABSENT, 7)]
    breaks += [((field,), ABSENT) for field in ("status", "proposal_id", "commit")]
    breaks += [(("proposal_id",), bad) for bad in ("", " ", "a b")]
    breaks += [(("submission_id",), "sub_1"), (("gates_passed",), False), (("gates_passed",), True)]
    breaks += [(("quota_class",), "validation"), (("verdict",), "rejected")]
    _sweep(name, "output", GATE_REFUSED_PAYLOAD, breaks, failures)
    validator = _validator(name, "output", failures)
    if validator is not None:
        _accepts(name, validator, GATE_REFUSED_MULTI, "two failed gates", failures)
        spent = {**GATE_REFUSED_PAYLOAD, "status": "ok", "quota_spent": False}
        _refuses(name, validator, spent, "a gate refusal body with the ok status", failures)
    assert failures == [], failures


def test_c13_a_submission_ok_spends_quota_passes_its_gates_and_names_no_failure() -> None:
    failures: list[str] = []
    ok = OK_OUTPUTS["lab.submit"][0]
    breaks: list[Break] = [(("gates_passed",), bad) for bad in (False, "true", 1, None, ABSENT)]
    breaks += [(("quota_spent",), bad) for bad in (False, "true", 1, None, ABSENT)]
    breaks += [(("failed_gates",), ["task_literals"]), (("failed_gates",), [])]
    breaks += [(("reason",), "x"), (("verdict",), "pass"), (("score",), 1)]
    breaks += [((field,), ABSENT) for field in ("status", "submission_id", "proposal_id", "commit")]
    breaks += [(("submission_id",), bad) for bad in ("", " ", "a b", 7)]
    breaks += [(("proposal_id",), bad) for bad in ("", " ", "a b")]
    _sweep("lab.submit", "output", ok, breaks, failures)
    validator = _validator("lab.submit", "output", failures)
    if validator is not None:
        gate_ok = {**GATE_REFUSED_PAYLOAD, "status": "ok"}
        _refuses("lab.submit", validator, gate_ok, "an ok that is a gate refusal", failures)
    assert failures == [], failures


def test_c14_a_comparison_is_advisory_and_prefers_only_one_of_four() -> None:
    failures: list[str] = []
    breaks: list[Break] = [(("advisory",), bad) for bad in (False, "true", 1, None, ABSENT)]
    stray = ("approve", "winner", "", "A", "experiment_c", "best", None, 1, ["tie"])
    breaks += [(("preferred",), bad) for bad in stray]
    breaks += [((field,), ABSENT) for field in ("status", "experiment_a", "experiment_b")]
    breaks += [((field,), ABSENT) for field in ("summary", "metrics_comparison")]
    breaks += [(("summary",), bad) for bad in (*BLANKS, None, 7)]
    breaks += [(("experiment_a",), bad) for bad in ("", " ", "a b")]
    breaks += [(("experiment_b",), bad) for bad in ("", " ", "a b")]
    breaks += [(("metrics_comparison",), bad) for bad in _vals({}, [], "x", None)]
    breaks += [(("metrics_comparison", "extra"), {}), (("verdict",), "approved")]
    breaks += [
        (("metrics_comparison", field), ABSENT) for field in ("experiment_a", "experiment_b")
    ]
    good: list[Break] = [(("preferred",), value) for value in PREFERRED]
    _sweep("lab.compare", "output", COMPARE_OK, breaks, failures, good)
    assert failures == [], failures


def test_c15_a_comparison_carries_no_hidden_field_and_no_negative_measure() -> None:
    failures: list[str] = []
    name = "lab.compare"
    breaks: list[Break] = []
    for field in FORBIDDEN_FIELDS:
        breaks.append(((field,), "x"))
        breaks.append((("metrics_comparison", field), "x"))
        breaks.append((("metrics_comparison", "experiment_a", field), 1))
        breaks.append((("metrics_comparison", "experiment_b", field), 1))
    for side in ("experiment_a", "experiment_b"):
        for field in ("cost", "latency_ms", "code_size", "flag_count"):
            for bad in (-1, -100, "1", True):
                breaks.append((("metrics_comparison", side, field), bad))
        breaks.append((("metrics_comparison", side, "flag_count"), None))
        breaks.append((("metrics_comparison", side, "latency_ms"), 1.5))
        breaks.append((("metrics_comparison", side, "validation"), "0.5"))
    good: list[Break] = [(("metrics_comparison", "experiment_a", "cost"), 0)]
    good += [(("metrics_comparison", "experiment_b", "flag_count"), 0)]
    _sweep(name, "output", COMPARE_OK, breaks, failures, good)
    document = load_tool(name)
    if document is not None:
        leaked = sorted(_properties(document) & set(FORBIDDEN_FIELDS))
        if leaked:
            failures.append(f"{name}: the file declares hidden-set fields {leaked}")
        if EXPERIMENT_A.keys() != EXPERIMENT_B.keys():
            failures.append("the happy metrics constants no longer share their keys")
    assert failures == [], failures


def test_c16_a_proposal_is_a_proposal_and_reaches_no_system_row() -> None:
    failures: list[str] = []
    ok = OK_OUTPUTS["lab.propose"][0]
    breaks: list[Break] = [(("proposal_kind",), bad) for bad in ("flag", "", "Proposal", None, 1)]
    breaks += [(("proposal_kind",), ABSENT)]
    breaks += [(("transition_id",), "tr_1"), (("approved",), True), (("scored",), 1)]
    breaks += [(("verdict",), "x"), (("score",), 1), (("experiment_id",), "exp_9")]
    breaks += [((field,), ABSENT) for field in ("status", "proposal_id", "island")]
    breaks += [(("proposal_id",), bad) for bad in ("", " ", "a b", 7)]
    breaks += [(("parent",), bad) for bad in ("", " ", "a b", 7)]
    good: list[Break] = [(("parent",), "exp_1"), (("parent",), None)]
    _sweep("lab.propose", "output", ok, breaks, failures, good)
    assert failures == [], failures


def test_c17_a_flag_is_a_proposal_only_and_reaches_no_system_row() -> None:
    failures: list[str] = []
    ok = OK_OUTPUTS["lab.flag"][0]
    breaks: list[Break] = [(("proposal_only",), bad) for bad in (False, "true", 1, None, ABSENT)]
    breaks += [(("proposal_kind",), bad) for bad in ("proposal", "", "Flag", None, 1, ABSENT)]
    breaks += [(("flag_id",), "f_1"), (("system_flag_id",), "f_1"), (("transition_id",), "t_1")]
    breaks += [(("approved",), True), (("verdict",), "x"), (("status_after",), "flagged")]
    breaks += [((field,), ABSENT) for field in ("status", "flag_proposal_id", "experiment_id")]
    breaks += [(("flag_proposal_id",), bad) for bad in ("", " ", "a b", 7)]
    breaks += [(("experiment_id",), bad) for bad in ("", " ", "a b", 7)]
    _sweep("lab.flag", "output", ok, breaks, failures)
    assert failures == [], failures


def test_c18_no_tool_file_or_name_holds_a_denylisted_segment() -> None:
    failures: list[str] = []
    directory = board.TOOLS_DIR
    if not directory.is_dir():
        failures.append(f"{directory} is absent")
    files = sorted(directory.glob("*.yaml")) if directory.is_dir() else []
    for name in LAB_TOOLS:
        if tool_path(name) not in files:
            failures.append(f"{name}: {tool_path(name).name} is absent from {directory.name}")
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        declared = document.get("name")
        if not isinstance(declared, str):
            failures.append(f"{name}: name is not a string")
            continue
        word = agent_roles.denied_word(declared)
        if word is not None:
            failures.append(f"{name}: the declared name holds the denylisted {word!r}")
    for path in files:
        word = agent_roles.denied_word(path.name.removesuffix(".yaml"))
        if word is not None:
            failures.append(f"{path.name}: the file name holds the denylisted {word!r}")
    for word in ("score", "approve", "verify", "registry", "hidden", "rules.write", "verdict"):
        if word not in agent_roles.DENYLIST:
            failures.append(f"the oracle denylist no longer holds {word!r}")
    assert failures == [], failures


def test_c19_quota_permission_zone_and_refusals_hold_their_ruled_values() -> None:
    failures: list[str] = []
    permission = {
        "lab.propose": "work.pull",
        "lab.submit": "work.pull",
        "lab.compare": "project.read",
        "lab.flag": "work.pull",
    }
    quota = {
        "lab.propose": "write",
        "lab.submit": "validation",
        "lab.compare": "read",
        "lab.flag": "write",
    }
    for name in LAB_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        actual = document.get("x-kroker-quota")
        if actual != quota[name]:
            failures.append(f"{name}: x-kroker-quota is {actual!r}, expected {quota[name]!r}")
        if name == "lab.submit" and actual in ("write", "compute", "read", "claim", "none"):
            failures.append(f"lab.submit: x-kroker-quota {actual!r} is not the validation family")
        if name != "lab.submit" and actual == "validation":
            failures.append(f"{name}: x-kroker-quota is validation, a family it does not own")
        held = document.get("x-kroker-permission")
        if held != permission[name]:
            failures.append(
                f"{name}: x-kroker-permission is {held!r}, expected {permission[name]!r}"
            )
        if name == "lab.compare" and held == "work.pull":
            failures.append("lab.compare: work.pull would mislead for a reviewer (F-T70-a)")
        if document.get("x-kroker-zone") != "agent":
            failures.append(f"{name}: x-kroker-zone is {document.get('x-kroker-zone')!r}")
        if document.get("x-kroker-refusals") != list(REFUSALS):
            failures.append(f"{name}: x-kroker-refusals is {document.get('x-kroker-refusals')}")
    assert failures == [], failures


def test_c20_any_ref_is_a_whole_schema_at_the_right_depth_and_never_a_self_ref() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        for ref in _refs(document):
            file, _, pointer = ref.partition("#")
            if file.startswith(("../control-plane", "../data-plane")):
                failures.append(f"{name}: {ref} is one level short")
            if file == "" or file.endswith(tool_path(name).name):
                failures.append(f"{name}: {ref} refers to the file itself")
            if pointer.count("/") != 1 or not pointer.startswith("/"):
                failures.append(f"{name}: {ref} is not a whole-schema pointer <file>#/<Name>")
            if not file or not (tool_path(name).parent / file).resolve().is_file():
                failures.append(f"{name}: {ref} does not resolve to a file from tools/")
        for key in ("input", "output"):
            part = document.get(key)
            if isinstance(part, dict) and "$ref" in part:
                failures.append(f"{name}: {key} is a bare $ref")
    assert failures == [], failures
