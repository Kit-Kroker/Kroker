"""The gateway tools (T069), the chaos twin: negative, boundary, no-hidden, quarantine and drift
rows of `.workspace/tmp/2026-12-12-p7-T069-contract.md`, Part B.2 to B.4 and F-T69-a to F-T69-e.

Each row builds a payload the happy file accepts, breaks it in one place, and requires the tool
schema to refuse it. A row first shows that the unbroken payload is accepted, so a refusal is the
break's doing. A missing tool file is recorded as a failure of every row that needs it, never a
pass. Each row collects its failures and asserts that the list is empty.
"""

import copy
import hashlib
from collections.abc import Iterable
from typing import Any

from jsonschema import Draft202012Validator
from referencing.exceptions import Unresolvable

import scripts.contracts.agent_roles as agent_roles
from tests.contracts import test_board_tools as board
from tests.contracts.test_board_tools import REFUSALS, load_tool, rejects, tool_path, validator_for
from tests.contracts.test_gateway_tools import (
    ACTIVITY_REF,
    EXPERIMENT,
    FORBIDDEN_FIELDS,
    GATEWAY_TOOLS,
    INPUTS,
    ISLANDS,
    OK_OUTPUTS,
    QUARANTINED_PAYLOAD,
    SCRIPT_TIERS,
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
BAD_LIMITS: tuple[Any, ...] = (0, -1, 201, 1000, 1.5, "5", None)
BOARD_READ_SHA16 = "0f18b10595527d93"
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


def test_c01_every_input_refuses_an_unknown_property_on_each_arm() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        validator = _validator(name, "input", failures)
        if validator is None:
            continue
        for base in INPUTS[name]:
            if not _premise(name, validator, base, failures):
                continue
            _refuses(name, validator, {**base, "extra": 1}, "an unknown property", failures)
            _refuses(name, validator, {**base, "hidden": True}, "a hidden property", failures)
    assert failures == [], failures


def test_c02_every_input_refuses_each_missing_required_field() -> None:
    failures: list[str] = []
    required: dict[str, tuple[tuple[int, str], ...]] = {
        "brain.write": ((0, "space"), (0, "doc"), (0, "base_version"), (0, "text")),
        "repo.write": ((0, "branch"), (0, "commit"), (0, "fencing_value")),
        "tests.run": ((0, "commit"), (0, "selector")),
        "sandbox.run": ((0, "script_tier"), (0, "code")),
        "review.comment": ((0, "target"), (0, "comment")),
        "metrics.read": ((0, "scope"),),
        "activity.read": ((0, "run_id"),),
        "archive.read": ((0, "island"),),
    }
    for name, fields in required.items():
        for index, field in fields:
            breaks: list[Break] = [((field,), ABSENT)]
            _sweep(name, "input", INPUTS[name][index], breaks, failures)
    brain = _validator("brain.read", "input", failures)
    if brain is not None:
        for label, payload in (
            ("an empty input", {}),
            ("doc_id and path together", {"doc_id": "doc_1", "path": "how-to/a.md"}),
            ("a version alone", {"version": "ver_1"}),
            ("a space alone", {"space": "how-tos"}),
            ("doc_id with a space", {"doc_id": "doc_1", "space": "how-tos"}),
            ("path, doc_id and version", {"doc_id": "d", "path": "p", "version": "v"}),
        ):
            _refuses("brain.read", brain, payload, label, failures)
        for index in range(len(INPUTS["brain.read"])):
            _premise("brain.read", brain, INPUTS["brain.read"][index], failures)
    assert failures == [], failures


def test_c03_blank_and_empty_text_is_refused_where_text_is_required() -> None:
    failures: list[str] = []
    cases: tuple[tuple[str, int, tuple[str, ...]], ...] = (
        ("brain.read", 1, ("doc_id", "version")),
        ("brain.read", 3, ("path", "space", "version")),
        ("brain.write", 0, ("space", "doc", "base_version", "text", "note")),
        ("repo.write", 0, ("branch",)),
        ("tests.run", 0, ("selector",)),
        ("sandbox.run", 0, ("code",)),
        ("review.comment", 1, ("target", "comment", "path")),
        ("metrics.read", 0, ("scope",)),
        ("activity.read", 0, ("run_id",)),
    )
    for name, index, fields in cases:
        breaks: list[Break] = [((field,), blank) for field in fields for blank in BLANKS]
        _sweep(name, "input", INPUTS[name][index], breaks, failures)
    _sweep(
        "brain.write",
        "input",
        INPUTS["brain.write"][1],
        [(("base_version",), blank) for blank in BLANKS],
        failures,
        [(("base_version",), None), (("base_version",), "ver_9")],
    )
    assert failures == [], failures


def test_c04_repo_write_refuses_a_stray_fencing_value_and_a_stray_commit() -> None:
    failures: list[str] = []
    base = INPUTS["repo.write"][0]
    fencing: list[Break] = [(("fencing_value",), bad) for bad in (0, *BAD_COUNTS, "", [1])]
    commits: list[Break] = [(("commit",), bad) for bad in (*BAD_COMMITS, " " + SHA40, None, 7)]
    good: list[Break] = [(("fencing_value",), 2**40), (("commit",), "0123456789abcdef" * 4)]
    _sweep("repo.write", "input", base, [*fencing, *commits], failures, good)
    ok = OK_OUTPUTS["repo.write"][0]
    pushed: list[Break] = [(("pushed_commit",), bad) for bad in BAD_COMMITS]
    _sweep("repo.write", "output", ok, pushed, failures)
    assert failures == [], failures


def test_c05_tests_run_refuses_a_stray_commit_and_a_blank_selector() -> None:
    failures: list[str] = []
    base = INPUTS["tests.run"][0]
    commits: list[Break] = [(("commit",), bad) for bad in (*BAD_COMMITS, " " + SHA40, None, 7)]
    _sweep("tests.run", "input", base, commits, failures, [(("commit",), "f" * 64)])
    ok = OK_OUTPUTS["tests.run"][0]
    _sweep("tests.run", "output", ok, [(("commit",), bad) for bad in BAD_COMMITS], failures)
    assert failures == [], failures


def test_c06_sandbox_run_refuses_a_stray_tier_and_a_timeout_outside_one_to_3600() -> None:
    failures: list[str] = []
    base = INPUTS["sandbox.run"][0]
    tiers: list[Break] = [
        (("script_tier",), bad)
        for bad in ("docker", "vm", "remote", "", "SCRIPT", "Process", "micro-vm", None, ["script"])
    ]
    timeouts: list[Break] = [
        (("timeout_seconds",), bad) for bad in (0, -1, 3601, 99999, 1.5, "30", None, True)
    ]
    good: list[Break] = [(("script_tier",), tier) for tier in SCRIPT_TIERS]
    good += [(("timeout_seconds",), 1), (("timeout_seconds",), 3600)]
    _sweep("sandbox.run", "input", base, [*tiers, *timeouts], failures, good)
    assert failures == [], failures


def test_c07_review_comment_refuses_a_line_below_one() -> None:
    failures: list[str] = []
    base = INPUTS["review.comment"][1]
    lines: list[Break] = [(("line",), bad) for bad in (0, -1, -100, 1.5, "12", None, True)]
    _sweep("review.comment", "input", base, lines, failures, [(("line",), 1)])
    assert failures == [], failures


def test_c08_metrics_read_refuses_a_period_outside_the_three() -> None:
    failures: list[str] = []
    base = INPUTS["metrics.read"][1]
    periods: list[Break] = [
        (("period",), bad) for bad in ("1d", "365d", "14d", "", "7D", "7", "week", None, 7, ["7d"])
    ]
    good: list[Break] = [(("period",), period) for period in ("7d", "30d", "90d")]
    _sweep("metrics.read", "input", base, periods, failures, good)
    assert failures == [], failures


def test_c09_activity_read_refuses_a_stray_run_id_and_a_limit_outside_one_to_200() -> None:
    failures: list[str] = []
    base = INPUTS["activity.read"][1]
    runs: list[Break] = [
        (("run_id",), bad) for bad in ("run 1", "run/1", "/", "run.1", "runé", " run_1", 5)
    ]
    limits: list[Break] = [(("limit",), bad) for bad in BAD_LIMITS]
    good: list[Break] = [(("limit",), 1), (("limit",), 200), (("run_id",), "Run-2_x")]
    _sweep("activity.read", "input", base, [*runs, *limits], failures, good)
    ok = OK_OUTPUTS["activity.read"][0]
    _sweep("activity.read", "output", ok, [(("run_id",), "run 1"), (("run_id",), "a/b")], failures)
    assert failures == [], failures


def test_c10_archive_read_refuses_a_stray_island_and_a_limit_outside_one_to_200() -> None:
    failures: list[str] = []
    base = INPUTS["archive.read"][-1]
    islands: list[Break] = [
        (("island",), bad)
        for bad in ("hidden", "unknown", "", "Review", "ops", " research", None, ["review"])
    ]
    limits: list[Break] = [(("limit",), bad) for bad in BAD_LIMITS]
    good: list[Break] = [(("island",), island) for island in ISLANDS]
    good += [(("limit",), 1), (("limit",), 200)]
    _sweep("archive.read", "input", base, [*islands, *limits], failures, good)
    ok = OK_OUTPUTS["archive.read"][0]
    outs: list[Break] = [(("island",), "hidden"), (("island",), "")]
    outs += [(("experiments", 0, "island"), "hidden"), (("experiments", 0, "island"), "ops")]
    _sweep("archive.read", "output", ok, outs, failures)
    assert failures == [], failures


def test_c11_the_closed_enums_declare_x_open_enum_false_and_the_exact_values() -> None:
    failures: list[str] = []
    wanted: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
        ("sandbox.run", "input", "script_tier", SCRIPT_TIERS),
        ("metrics.read", "input", "period", ("7d", "30d", "90d")),
        ("archive.read", "input", "island", ISLANDS),
        ("archive.read", "output", "island", ISLANDS),
    )
    for name, key, field, values in wanted:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        found = _declared(document.get(key), field)
        if not found:
            failures.append(f"{name}: {key} declares no {field}")
        for schema in found:
            if schema.get("x-open-enum") is not False:
                failures.append(
                    f"{name}: {key}.{field} x-open-enum is {schema.get('x-open-enum')!r}"
                )
            if schema.get("enum") != list(values):
                failures.append(f"{name}: {key}.{field} enum is {schema.get('enum')}")
    assert failures == [], failures


def test_c12_every_output_arm_refuses_an_unknown_property() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        validator = _validator(name, "output", failures)
        if validator is None:
            continue
        arms = {"ok": OK_OUTPUTS[name][0], "wait": WAIT_PAYLOAD, "refused": _refused()}
        if name == "brain.write":
            arms["quarantined"] = QUARANTINED_PAYLOAD
        for arm, payload in arms.items():
            if not _premise(name, validator, payload, failures):
                continue
            _refuses(name, validator, {**payload, "extra": 1}, f"{arm} plus extra", failures)
            _refuses(
                name, validator, {**payload, "verdict": "pass"}, f"{arm} plus verdict", failures
            )
    assert failures == [], failures


def test_c13_a_wait_arm_below_one_second_or_without_a_reason_is_refused() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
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


def test_c14_a_refused_arm_with_a_stray_code_or_no_detail_is_refused() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        codes = (
            "quota_exceeded",
            "not_found",
            "quarantined",
            "forbidden",
            "wait",
            "",
            "ROLE_LOCKED",
        )
        stray: list[Break] = [(("code",), code) for code in codes]
        stray += [(("code",), bad) for bad in (None, 3, ["stale_fence"])]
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


def test_c15_the_arms_do_not_bleed_into_one_another() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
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
            "a refusal with the quarantined status": {**_refused(), "status": "quarantined"},
        }
        for label, payload in mixes.items():
            _refuses(name, validator, payload, label, failures)
        if name != "brain.write":
            _refuses(name, validator, QUARANTINED_PAYLOAD, "a quarantined arm", failures)
    assert failures == [], failures


def test_c16_brain_read_ok_refuses_an_unlogged_or_part_logged_read() -> None:
    failures: list[str] = []
    ok = OK_OUTPUTS["brain.read"][0]
    breaks: list[Break] = [(("read_logged",), bad) for bad in (False, "true", 1, None, ABSENT)]
    breaks += [(("logged_at",), bad) for bad in (ABSENT, None, 5)]
    breaks += [((field,), ABSENT) for field in ("status", "doc_id", "version", "text")]
    breaks += [(("doc_id",), bad) for bad in ("", " ", "a b")]
    breaks += [(("version",), bad) for bad in ("", "a b")]
    breaks += [(("path",), bad) for bad in ("", "a b")]
    breaks += [(("text",), 5), (("text",), None)]
    _sweep("brain.read", "output", ok, breaks, failures, [(("path",), ABSENT), (("text",), "")])
    assert failures == [], failures


def test_c17_a_quarantined_write_is_not_a_written_version() -> None:
    failures: list[str] = []
    name = "brain.write"
    breaks: list[Break] = [
        (("matched_rules",), bad) for bad in ([], [""], [" "], ["a b"], "r", None)
    ]
    breaks += [((field,), ABSENT) for field in ("quarantine_id", "reason", "matched_rules")]
    breaks += [(("quarantine_id",), bad) for bad in ("", " ", "a b", None)]
    breaks += [(("reason",), bad) for bad in (*BLANKS, None)]
    breaks += [
        (("version",), "ver_2"),
        (("doc_id",), "doc_1"),
        (("merged",), False),
        (("path",), "how-to/a.md"),
        (("text",), "x"),
    ]
    _sweep(
        name, "output", QUARANTINED_PAYLOAD, breaks, failures, [(("matched_rules",), ["a", "b"])]
    )
    ok = OK_OUTPUTS[name][0]
    mixed: list[Break] = [
        (("quarantine_id",), "q_1"),
        (("matched_rules",), ["r"]),
        (("reason",), "x"),
        (("merged",), "yes"),
        (("merged",), None),
        (("version",), ""),
        (("version",), " "),
        (("doc_id",), ""),
        (("doc_id",), ABSENT),
        (("version",), ABSENT),
    ]
    _sweep(name, "output", ok, mixed, failures)
    validator = _validator(name, "output", failures)
    if validator is not None:
        status_ok = {**QUARANTINED_PAYLOAD, "status": "ok"}
        _refuses(name, validator, status_ok, "a quarantined body with the ok status", failures)
        stray = {**ok, "status": "quarantined"}
        _refuses(name, validator, stray, "an ok body with the quarantined status", failures)
    assert failures == [], failures


def test_c18_review_comment_and_repo_write_ok_arms_refuse_a_hollow_success() -> None:
    failures: list[str] = []
    review = OK_OUTPUTS["review.comment"][0]
    breaks: list[Break] = [(("ok",), bad) for bad in (False, "true", 1, None, ABSENT)]
    breaks += [(("comment_id",), bad) for bad in (ABSENT, "", " ", "a b", 7)]
    breaks += [(("status",), ABSENT), (("verdict",), "approved")]
    _sweep("review.comment", "output", review, breaks, failures)
    repo = OK_OUTPUTS["repo.write"][0]
    gaps: list[Break] = [((field,), ABSENT) for field in ("status", "branch", "pushed_commit")]
    gaps += [(("branch",), bad) for bad in ("", " ", "a b")]
    _sweep("repo.write", "output", repo, gaps, failures)
    assert failures == [], failures


def test_c19_tests_run_ok_refuses_a_negative_count_and_a_system_zone_field() -> None:
    failures: list[str] = []
    ok = OK_OUTPUTS["tests.run"][0]
    breaks: list[Break] = []
    for field in ("passed", "failed", "skipped", "duration_ms"):
        breaks += [((field,), bad) for bad in BAD_COUNTS]
        breaks.append(((field,), ABSENT))
    breaks += [(("summary",), bad) for bad in (*BLANKS, None, ABSENT)]
    breaks += [(("commit",), ABSENT), (("status",), ABSENT)]
    for extra in ("verdict", "score", "approved", "status_verdict", "verified", "gate"):
        breaks.append(((extra,), "pass"))
    _sweep("tests.run", "output", ok, breaks, failures, [(("passed",), 0), (("duration_ms",), 0)])
    assert failures == [], failures


def test_c20_sandbox_run_ok_refuses_a_negative_duration_and_a_hollow_result() -> None:
    failures: list[str] = []
    ok = OK_OUTPUTS["sandbox.run"][0]
    breaks: list[Break] = [(("duration_ms",), bad) for bad in BAD_COUNTS]
    breaks += [((field,), ABSENT) for field in ("exit_code", "stdout", "stderr", "duration_ms")]
    breaks += [(("exit_code",), bad) for bad in ("0", 1.5, None, True)]
    breaks += [(("stdout",), bad) for bad in (5, None)]
    breaks += [(("stderr",), bad) for bad in (5, None)]
    breaks += [(("script_tier",), "script"), (("verdict",), "pass")]
    _sweep("sandbox.run", "output", ok, breaks, failures, [(("exit_code",), -9)])
    assert failures == [], failures


def test_c21_metrics_read_output_carries_no_hidden_field_at_any_depth() -> None:
    failures: list[str] = []
    name = "metrics.read"
    ok = OK_OUTPUTS[name][0]
    breaks: list[Break] = []
    for field in FORBIDDEN_FIELDS:
        breaks.append(((field,), "x"))
        breaks.append((("aggregates", 0, field), "x"))
    breaks += [((field,), ABSENT) for field in ("scope", "aggregates")]
    breaks += [(("aggregates", 0, field), ABSENT) for field in ("metric", "value")]
    breaks += [(("aggregates", 0, "value"), bad) for bad in ("x", True, [1])]
    breaks += [(("aggregates", 0, "sample_count"), bad) for bad in (-1, 1.5, "3", None)]
    breaks += [(("aggregates", 0, "metric"), bad) for bad in ("", " ", "a b")]
    breaks += [(("aggregates", 0, "unit"), bad) for bad in ("", "a b")]
    breaks += [(("aggregates",), {}), (("scope",), " ")]
    _sweep(name, "output", ok, breaks, failures, [(("aggregates",), [])])
    document = load_tool(name)
    if document is not None:
        leaked = sorted(_properties(document) & set(FORBIDDEN_FIELDS))
        if leaked:
            failures.append(f"{name}: the file declares hidden-set fields {leaked}")
    assert failures == [], failures


def test_c22_archive_read_output_carries_no_hidden_field_and_no_negative_measure() -> None:
    failures: list[str] = []
    name = "archive.read"
    ok = OK_OUTPUTS[name][0]
    breaks: list[Break] = []
    for field in FORBIDDEN_FIELDS:
        breaks.append(((field,), "x"))
        breaks.append((("experiments", 0, field), "x"))
    for field in ("latency_ms", "code_size", "flag_count"):
        breaks += [(("experiments", 0, field), bad) for bad in (-1, -100, 1.5, "3")]
    breaks += [(("experiments", 0, "flag_count"), bad) for bad in (None, ABSENT)]
    for field in EXPERIMENT:
        breaks.append((("experiments", 0, field), ABSENT))
    breaks += [(("experiments", 0, "eligible_parent"), bad) for bad in ("yes", 1, None)]
    breaks += [(("experiments", 0, "parent"), bad) for bad in ("", " ", "a b")]
    breaks += [(("experiments", 0, "change"), bad) for bad in BLANKS]
    breaks += [(("experiments", 0, "id"), bad) for bad in ("", "a b")]
    breaks += [(("experiments", 0, "author"), bad) for bad in ("", "a b")]
    breaks += [(("experiments", 0, "validation"), bad) for bad in ("0.5", True)]
    breaks += [(("experiments", 0, "cost"), bad) for bad in ("1.2", True)]
    breaks += [((field,), ABSENT) for field in ("island", "experiments")]
    breaks += [(("experiments",), {})]
    good: list[Break] = [(("experiments", 0, field), None) for field in ("latency_ms", "code_size")]
    good += [(("experiments", 0, "parent"), None), (("experiments",), [])]
    good += [(("experiments", 0, "latency_ms"), 0), (("experiments", 0, "eligible_parent"), False)]
    _sweep(name, "output", ok, breaks, failures, good)
    document = load_tool(name)
    if document is not None:
        leaked = sorted(_properties(document) & set(FORBIDDEN_FIELDS))
        if leaked:
            failures.append(f"{name}: the file declares hidden-set fields {leaked}")
    assert failures == [], failures


def test_c23_activity_read_output_refuses_a_stray_row_field_and_a_missing_item() -> None:
    failures: list[str] = []
    ok = OK_OUTPUTS["activity.read"][0]
    breaks: list[Break] = [(("items", 0, "extra"), "x"), (("items", 0, "hidden"), "x")]
    breaks += [(("items", 0, field), ABSENT) for field in ("time", "principal", "glyph", "text")]
    breaks += [(("items",), ABSENT), (("items",), {}), (("items",), "x"), (("run_id",), ABSENT)]
    breaks += [(("items", 0, "time"), bad) for bad in (5, None)]
    breaks += [(("items", 0, "principal"), 5), (("items", 0, "text"), None)]
    breaks += [(("extra",), "x"), (("status",), ABSENT)]
    _sweep("activity.read", "output", ok, breaks, failures, [(("items",), [])])
    assert failures == [], failures


def test_c24_no_tool_file_or_name_holds_a_denylisted_segment() -> None:
    failures: list[str] = []
    directory = board.TOOLS_DIR
    if not directory.is_dir():
        failures.append(f"{directory} is absent")
    files = sorted(directory.glob("*.yaml")) if directory.is_dir() else []
    for name in GATEWAY_TOOLS:
        if tool_path(name) not in files:
            failures.append(f"{name}: {tool_path(name).name} is absent from {directory.name}")
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        declared = document.get("name")
        word = agent_roles.denied_word(declared) if isinstance(declared, str) else None
        if word is not None:
            failures.append(f"{name}: the declared name holds the denylisted {word!r}")
        if not isinstance(declared, str):
            failures.append(f"{name}: name is not a string")
    for path in files:
        word = agent_roles.denied_word(path.name.removesuffix(".yaml"))
        if word is not None:
            failures.append(f"{path.name}: the file name holds the denylisted {word!r}")
    for word in ("score", "approve", "verify", "registry", "hidden", "rules.write", "verdict"):
        if word not in agent_roles.DENYLIST:
            failures.append(f"the oracle denylist no longer holds {word!r}")
    assert failures == [], failures


def test_c25_every_ref_is_a_whole_schema_at_the_right_depth_and_never_a_self_ref() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        refs = _refs(document)
        if name != "activity.read" and refs:
            failures.append(f"{name}: carries $refs {refs}, expected none")
        if name == "activity.read" and refs != [ACTIVITY_REF]:
            failures.append(f"{name}: $refs are {refs}, expected exactly [{ACTIVITY_REF}]")
        for ref in refs:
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


def test_c26_tests_run_and_sandbox_run_keep_their_own_quota_family() -> None:
    failures: list[str] = []
    expected = {"tests.run": "compute", "sandbox.run": "sandbox"}
    for name, quota in expected.items():
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        actual = document.get("x-kroker-quota")
        if actual != quota or actual in ("write", "read", "claim", "none"):
            failures.append(f"{name}: x-kroker-quota is {actual!r}, expected {quota!r}")
    for name in GATEWAY_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        family = document.get("x-kroker-quota")
        if name not in expected and family in ("compute", "sandbox", "none"):
            failures.append(f"{name}: x-kroker-quota is {family!r}, a family it does not own")
        if document.get("x-kroker-zone") != "agent":
            failures.append(f"{name}: x-kroker-zone is {document.get('x-kroker-zone')!r}")
        if document.get("x-kroker-refusals") != list(REFUSALS):
            failures.append(f"{name}: x-kroker-refusals is {document.get('x-kroker-refusals')}")
    assert failures == [], failures


def test_c27_board_read_stays_present_untouched_and_without_an_evidence_body() -> None:
    failures: list[str] = []
    path = tool_path("board.read")
    if not path.is_file():
        failures.append(f"{path} is absent")
    else:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if not digest.startswith(BOARD_READ_SHA16):
            failures.append(f"board.read.yaml sha256 is {digest[:16]}, expected {BOARD_READ_SHA16}")
    document = load_tool("board.read")
    if document is not None:
        leaked = sorted(_properties(document.get("output")) & {"evidence", "evidence_body"})
        if leaked:
            failures.append(f"board.read: output declares evidence fields {leaked}")
    ok = board.OK_OUTPUTS["board.read"][0]
    breaks: list[Break] = [(("evidence_body",), "x"), (("evidence",), "x")]
    for field in ("evidence_body", "evidence"):
        breaks += [(("tasks", 0, field), "x"), (("tasks", 1, field), "x")]
    _sweep("board.read", "output", ok, breaks, failures)
    assert failures == [], failures
