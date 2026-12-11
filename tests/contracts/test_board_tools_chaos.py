"""The board tools (T068), the chaos twin: negative, boundary and drift rows of
`.workspace/tmp/2026-12-11-p7-T068-contract.md`, Part B.2 to B.4 and F-T68-b to F-T68-k.

Each row builds a payload the happy file accepts, breaks it in one place, and requires the tool
schema to refuse it. A row first shows that the unbroken payload is accepted, so a refusal is
the break's doing and not a side effect. A missing tool file is a failure of every row that
needs it, never a pass. Each row collects its failures and asserts that the list is empty.
"""

import copy
from typing import Any

from jsonschema import Draft202012Validator
from referencing.exceptions import Unresolvable

import scripts.contracts.agent_roles as agent_roles
from tests.contracts import test_board_tools as happy
from tests.contracts.test_board_tools import (
    INPUTS,
    OK_OUTPUTS,
    REFUSALS,
    TOOLS,
    WAIT_PAYLOAD,
    load_tool,
    rejects,
    tool_path,
    validator_for,
)

ABSENT: Any = object()
PRINCIPAL_FILE = "../../control-plane/components/schemas/core/core.yaml"
REQUIRED_INPUT: dict[str, tuple[str, ...]] = {
    "board.read": ("run_id",),
    "board.claim": ("task_id",),
    "board.release": ("task_id", "fencing_value"),
    "board.evidence": ("task_id", "fencing_value", "commit", "summary"),
    "board.create_task": ("title", "criterion_ref"),
}
BLANKS: tuple[str, ...] = ("", " ", "   ", "\t", "\n \t")
STATUSES: tuple[str, ...] = ("open", "claimed", "evidence_posted", "verified", "rejected")
READ_TASK: dict[str, Any] = OK_OUTPUTS["board.read"][0]["tasks"][1]
Steps = tuple[Any, ...]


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


def test_c01_an_input_refuses_an_unknown_property_and_so_does_the_read_filter() -> None:
    failures: list[str] = []
    for name in TOOLS:
        validator = _validator(name, "input", failures)
        if validator is None:
            continue
        base = INPUTS[name][0]
        if not _premise(name, validator, base, failures):
            continue
        _refuses(name, validator, {**base, "extra": 1}, "an unknown top-level property", failures)
        _refuses(name, validator, {**base, "run": "x"}, "a near-miss property name", failures)
        if name == "board.read":
            _refuses(
                name,
                validator,
                _with(base, ("filter", "extra"), True),
                "an unknown property inside filter",
                failures,
            )
            _refuses(
                name,
                validator,
                _with(base, ("filter", "claimable"), True),
                "a near-miss property inside filter",
                failures,
            )
    assert failures == [], failures


def test_c02_an_input_refuses_each_missing_required_field() -> None:
    failures: list[str] = []
    for name in TOOLS:
        validator = _validator(name, "input", failures)
        if validator is None:
            continue
        base = INPUTS[name][0]
        if not _premise(name, validator, base, failures):
            continue
        for field in REQUIRED_INPUT[name]:
            _refuses(name, validator, _with(base, (field,)), f"input without {field}", failures)
        _refuses(name, validator, {}, "an empty input", failures)
    assert failures == [], failures


def test_c03_blank_and_empty_strings_are_refused_where_text_is_required() -> None:
    failures: list[str] = []
    fields: dict[str, tuple[str, ...]] = {
        "board.read": ("run_id",),
        "board.claim": ("task_id",),
        "board.release": ("task_id",),
        "board.evidence": ("task_id", "summary"),
        "board.create_task": ("title", "criterion_ref"),
    }
    for name in TOOLS:
        validator = _validator(name, "input", failures)
        if validator is None:
            continue
        base = INPUTS[name][0]
        if not _premise(name, validator, base, failures):
            continue
        for field in fields[name]:
            for blank in BLANKS:
                _refuses(
                    name,
                    validator,
                    _with(base, (field,), blank),
                    f"{field} {blank!r}",
                    failures,
                )
        if name == "board.read":
            for blank in BLANKS:
                _refuses(
                    name,
                    validator,
                    _with(base, ("filter", "criterion_ref"), blank),
                    f"filter.criterion_ref {blank!r}",
                    failures,
                )
        if name == "board.evidence":
            _refuses(name, validator, _with(base, ("commit",), ""), "an empty commit", failures)
        if name == "board.create_task":
            for blank in BLANKS:
                _refuses(
                    name,
                    validator,
                    {**base, "run_id": blank},
                    f"an optional run_id {blank!r}",
                    failures,
                )
    assert failures == [], failures


def test_c04_a_fencing_value_below_one_or_not_whole_is_refused() -> None:
    failures: list[str] = []
    for name in ("board.release", "board.evidence"):
        validator = _validator(name, "input", failures)
        if validator is None:
            continue
        base = INPUTS[name][0]
        if not _premise(name, validator, base, failures):
            continue
        for bad in (0, -1, -9, 1.5, "1", "", None, True, [1]):
            _refuses(
                name, validator, _with(base, ("fencing_value",), bad), f"fencing {bad!r}", failures
            )
        _accepts(name, validator, _with(base, ("fencing_value",), 2**40), "a large int64", failures)
    assert failures == [], failures


def test_c05_a_commit_that_is_not_forty_or_sixty_four_lowercase_hex_is_refused() -> None:
    failures: list[str] = []
    name = "board.evidence"
    validator = _validator(name, "input", failures)
    if validator is not None:
        base = INPUTS[name][0]
        if _premise(name, validator, base, failures):
            bad = (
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
                " " + "a" * 40,
            )
            for commit in bad:
                _refuses(name, validator, _with(base, ("commit",), commit), repr(commit), failures)
            for commit in ("0" * 40, "f" * 64, "0123456789abcdef" * 4):
                _accepts(name, validator, _with(base, ("commit",), commit), repr(commit), failures)
    assert failures == [], failures


def test_c06_a_read_filter_status_outside_the_five_is_refused() -> None:
    failures: list[str] = []
    name = "board.read"
    validator = _validator(name, "input", failures)
    if validator is not None:
        base = INPUTS[name][0]
        if _premise(name, validator, base, failures):
            for status in STATUSES:
                _accepts(
                    name, validator, _with(base, ("filter", "status"), status), status, failures
                )
            for status in (
                "verified_by_kroker",
                "rejected_by_kroker",
                "done",
                "unknown",
                "",
                "OPEN",
            ):
                _refuses(
                    name,
                    validator,
                    _with(base, ("filter", "status"), status),
                    f"filter.status {status!r}",
                    failures,
                )
            for bad in (1, None, True, ["open"]):
                _refuses(
                    name,
                    validator,
                    _with(base, ("filter", "status"), bad),
                    f"filter.status {bad!r}",
                    failures,
                )
            for flag in ("yes", 1, None, "true"):
                _refuses(
                    name,
                    validator,
                    _with(base, ("filter", "claimable_only"), flag),
                    f"filter.claimable_only {flag!r}",
                    failures,
                )
    assert failures == [], failures


def test_c07_a_run_id_with_a_space_a_slash_or_any_other_stray_character_is_refused() -> None:
    failures: list[str] = []
    for name in ("board.read", "board.create_task"):
        validator = _validator(name, "input", failures)
        if validator is None:
            continue
        base = INPUTS[name][-1]
        if not _premise(name, validator, base, failures):
            continue
        for run_id in ("run 1", "run/1", "/", "a/b/c", "run.1", "run:1", "runé", " run_1"):
            _refuses(name, validator, _with(base, ("run_id",), run_id), repr(run_id), failures)
        for run_id in ("run_1", "Run-2", "0", "a" * 200):
            _accepts(name, validator, _with(base, ("run_id",), run_id), repr(run_id), failures)
    assert failures == [], failures


def test_c08_every_output_arm_refuses_an_unknown_property() -> None:
    failures: list[str] = []
    for name in TOOLS:
        validator = _validator(name, "output", failures)
        if validator is None:
            continue
        arms = {
            "ok": OK_OUTPUTS[name][0],
            "wait": WAIT_PAYLOAD,
            "refused": _refused(),
        }
        for arm, payload in arms.items():
            if not _premise(name, validator, payload, failures):
                continue
            _refuses(
                name, validator, {**payload, "extra": 1}, f"the {arm} arm plus extra", failures
            )
            _refuses(
                name,
                validator,
                {**payload, "evidence": "x"},
                f"the {arm} arm plus evidence",
                failures,
            )
    assert failures == [], failures


def test_c09_board_read_tasks_carry_no_evidence_body_and_no_unknown_property() -> None:
    failures: list[str] = []
    name = "board.read"
    validator = _validator(name, "output", failures)
    if validator is not None:
        base = OK_OUTPUTS[name][0]
        if _premise(name, validator, base, failures):
            for extra in ("evidence_body", "evidence", "commit", "summary", "note", "extra"):
                for index in (0, 1):
                    _refuses(
                        name,
                        validator,
                        _with(base, ("tasks", index, extra), "x"),
                        f"task {index} plus {extra}",
                        failures,
                    )
            _refuses(name, validator, {**base, "evidence_body": "x"}, "ok plus body", failures)
    assert failures == [], failures


def test_c10_board_read_refuses_a_task_status_outside_the_five_and_a_task_missing_a_field() -> None:
    failures: list[str] = []
    name = "board.read"
    validator = _validator(name, "output", failures)
    if validator is not None:
        base = OK_OUTPUTS[name][0]
        if _premise(name, validator, base, failures):
            for status in STATUSES:
                _accepts(
                    name, validator, _with(base, ("tasks", 0, "status"), status), status, failures
                )
            for stray in ("verified_by_kroker", "rejected_by_kroker", "done", "unknown", "", None):
                _refuses(
                    name,
                    validator,
                    _with(base, ("tasks", 0, "status"), stray),
                    f"task status {stray!r}",
                    failures,
                )
            for field in READ_TASK:
                _refuses(
                    name,
                    validator,
                    _with(base, ("tasks", 1, field)),
                    f"a task without {field}",
                    failures,
                )
            _refuses(name, validator, _with(base, ("tasks",)), "ok without tasks", failures)
            _refuses(name, validator, _with(base, ("tasks",), {}), "tasks as a mapping", failures)
            for field, bad in (
                ("task_id", " "),
                ("title", "  "),
                ("criterion_ref", ""),
                ("claimable", "yes"),
                ("claimant", "ses_1"),
                ("claimant", {"id": "ses_1"}),
                ("lease_expires_at", 5),
            ):
                _refuses(
                    name,
                    validator,
                    _with(base, ("tasks", 1, field), bad),
                    f"task {field} {bad!r}",
                    failures,
                )
    assert failures == [], failures


def test_c11_a_wait_arm_below_one_second_or_without_a_reason_is_refused() -> None:
    failures: list[str] = []
    for name in TOOLS:
        validator = _validator(name, "output", failures)
        if validator is None:
            continue
        if not _premise(name, validator, WAIT_PAYLOAD, failures):
            continue
        for retry in (0, -1, -5, 0.5, 1.5, "30", None, True):
            _refuses(
                name,
                validator,
                {**WAIT_PAYLOAD, "retry_after_seconds": retry},
                f"retry_after_seconds {retry!r}",
                failures,
            )
        _accepts(name, validator, {**WAIT_PAYLOAD, "retry_after_seconds": 1}, "retry 1", failures)
        for field in ("retry_after_seconds", "reason", "status"):
            payload = {key: value for key, value in WAIT_PAYLOAD.items() if key != field}
            _refuses(name, validator, payload, f"a wait without {field}", failures)
        for reason in (*BLANKS, None, 7):
            _refuses(
                name, validator, {**WAIT_PAYLOAD, "reason": reason}, f"reason {reason!r}", failures
            )
        for quota in ("", " ", "a b", None, 1):
            _refuses(
                name,
                validator,
                {**WAIT_PAYLOAD, "quota_class": quota},
                f"quota_class {quota!r}",
                failures,
            )
        no_class = {key: value for key, value in WAIT_PAYLOAD.items() if key != "quota_class"}
        _accepts(name, validator, no_class, "a wait without quota_class", failures)
    assert failures == [], failures


def test_c12_a_refused_arm_with_a_stray_code_or_no_detail_is_refused() -> None:
    failures: list[str] = []
    for name in TOOLS:
        validator = _validator(name, "output", failures)
        if validator is None:
            continue
        for code in REFUSALS:
            _accepts(name, validator, _refused(code), f"refused {code}", failures)
        for code in ("quota_exceeded", "not_found", "forbidden", "wait", "ok", "", "STALE_FENCE"):
            _refuses(name, validator, _refused(code), f"refused code {code!r}", failures)
        for odd in (None, 3, ["stale_fence"]):
            _refuses(name, validator, {**_refused(), "code": odd}, f"code {odd!r}", failures)
        for field in ("code", "detail", "status"):
            payload = {key: value for key, value in _refused().items() if key != field}
            _refuses(name, validator, payload, f"a refusal without {field}", failures)
        for detail in (*BLANKS, None, 7):
            _refuses(
                name, validator, {**_refused(), "detail": detail}, f"detail {detail!r}", failures
            )
        _refuses(name, validator, {"status": "refused"}, "a bare refusal", failures)
        _refuses(name, validator, {"status": "failed", "detail": "x"}, "a status failed", failures)
        _refuses(name, validator, {}, "an empty output", failures)
    assert failures == [], failures


def test_c13_the_ok_arms_refuse_a_value_that_is_not_the_one_they_promise() -> None:
    failures: list[str] = []
    cases: dict[str, tuple[tuple[Steps, Any], ...]] = {
        "board.claim": (
            (("fencing_value",), 0),
            (("fencing_value",), -1),
            (("fencing_value",), 1.5),
            (("fencing_value",), "1"),
            (("claim_id",), ""),
            (("claim_id",), "a b"),
            (("lease_expires_at",), 12),
            (("lease_expires_at",), None),
        ),
        "board.release": (
            (("ok",), False),
            (("ok",), "true"),
            (("ok",), 1),
            (("ok",), None),
        ),
        "board.evidence": (
            (("accepted",), False),
            (("accepted",), "true"),
            (("accepted",), 1),
            (("evidence_id",), ""),
            (("evidence_id",), " "),
        ),
        "board.create_task": (
            (("task_id",), ""),
            (("task_id",), "a b"),
            (("task_id",), 7),
        ),
    }
    needs: dict[str, tuple[str, ...]] = {
        "board.claim": ("claim_id", "fencing_value", "lease_expires_at"),
        "board.release": ("ok",),
        "board.evidence": ("accepted", "evidence_id"),
        "board.create_task": ("task_id",),
    }
    for name, breaks in cases.items():
        validator = _validator(name, "output", failures)
        if validator is None:
            continue
        base = OK_OUTPUTS[name][0]
        if not _premise(name, validator, base, failures):
            continue
        for path, value in breaks:
            _refuses(name, validator, _with(base, path, value), f"{path[0]} {value!r}", failures)
        for field in needs[name]:
            _refuses(name, validator, _with(base, (field,)), f"an ok without {field}", failures)
        _refuses(name, validator, _with(base, ("status",), "OK"), "status OK", failures)
        _refuses(name, validator, _with(base, ("status",)), "an ok without status", failures)
    assert failures == [], failures


def test_c14_the_arms_do_not_bleed_into_one_another() -> None:
    failures: list[str] = []
    for name in TOOLS:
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
        }
        for label, payload in mixes.items():
            _refuses(name, validator, payload, label, failures)
    assert failures == [], failures


def test_c15_no_tool_file_or_name_holds_a_denylisted_segment() -> None:
    failures: list[str] = []
    directory = happy.TOOLS_DIR
    if not directory.is_dir():
        failures.append(f"{directory} is absent")
    files = sorted(directory.glob("*.yaml")) if directory.is_dir() else []
    for name in TOOLS:
        if tool_path(name) not in files:
            failures.append(f"{name}: {tool_path(name).name} is absent from {directory.name}")
    for path in files:
        stem = path.name.removesuffix(".yaml")
        word = agent_roles.denied_word(stem)
        if word is not None:
            failures.append(f"{path.name}: the file name holds the denylisted {word!r}")
    for name in TOOLS:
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
    for word in ("score", "approve", "verify", "registry", "hidden", "rules.write", "verdict"):
        if word not in agent_roles.DENYLIST:
            failures.append(f"the oracle denylist no longer holds {word!r}")
    assert failures == [], failures


def test_c16_every_ref_is_a_whole_schema_at_the_right_depth_and_never_a_self_ref() -> None:
    failures: list[str] = []
    for name in TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        refs = _refs(document)
        if name != "board.read" and refs:
            failures.append(f"{name}: carries $refs {refs}, expected none")
        for ref in refs:
            file, _, pointer = ref.partition("#")
            if ref.startswith("../control-plane/") or file.startswith("../control-plane"):
                failures.append(f"{name}: {ref} is one level short of the control plane")
            if file == "" or file.endswith(tool_path(name).name):
                failures.append(f"{name}: {ref} refers to the file itself")
            if pointer.count("/") != 1 or not pointer.startswith("/"):
                failures.append(f"{name}: {ref} is not a whole-schema pointer <file>#/<Name>")
            target = (tool_path(name).parent / file).resolve() if file else None
            if target is None or not target.is_file():
                failures.append(f"{name}: {ref} does not resolve to a file from tools/")
            if file and file != PRINCIPAL_FILE:
                failures.append(f"{name}: {ref} names a file other than core.yaml's Principal")
        output = document.get("output")
        if isinstance(output, dict) and "$ref" in output:
            failures.append(f"{name}: output is a bare $ref, expected the oneOf envelope")
        schema = document.get("input")
        if isinstance(schema, dict) and "$ref" in schema:
            failures.append(f"{name}: input is a bare $ref")
    assert failures == [], failures


def test_c17_board_release_is_never_quota_blocked_and_no_tool_is_outside_the_agent_zone() -> None:
    failures: list[str] = []
    release = load_tool("board.release")
    if release is None:
        failures.append("board.release: tool file is absent or does not parse as a mapping")
    else:
        quota = release.get("x-kroker-quota")
        if quota != "none" or quota in ("read", "claim", "write"):
            failures.append(f"board.release: x-kroker-quota is {quota!r}, expected 'none'")
    for name in TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        zone = document.get("x-kroker-zone")
        if zone != "agent" or zone == "system":
            failures.append(f"{name}: x-kroker-zone is {zone!r}, expected 'agent'")
        if name != "board.release" and document.get("x-kroker-quota") == "none":
            failures.append(f"{name}: x-kroker-quota is 'none', only board.release is exempt")
    assert failures == [], failures


def test_c18_the_five_tools_are_the_only_ones_to_carry_the_board_namespace_here() -> None:
    failures: list[str] = []
    directory = happy.TOOLS_DIR
    board = sorted(directory.glob("board.*.yaml")) if directory.is_dir() else []
    expected = sorted(tool_path(name) for name in TOOLS)
    if board != expected:
        failures.append(
            f"board tool files are {[path.name for path in board]}, "
            f"expected {[path.name for path in expected]}"
        )
    for name in TOOLS:
        document = load_tool(name)
        if document is not None and document.get("x-kroker-refusals") != list(REFUSALS):
            failures.append(f"{name}: x-kroker-refusals is {document.get('x-kroker-refusals')}")
    assert failures == [], failures
