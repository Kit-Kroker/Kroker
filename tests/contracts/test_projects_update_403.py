"""CR-P3-14: updating a project refuses a member for their role, and the 403 says so (happy rows).

The change (signed 2026-12-31, option A) declares the 403 of `PATCH /projects/{project_id}`
(`projects_updateProject`) as `csrf_rejected | scope_missing`, with one example of each. The
schema `components/schemas/projects/Problem403CsrfRejected.yaml` becomes an open enum over those
two codes (`x-open-enum: true`), and the generated Python model that binds the 403 must accept a
`scope_missing` problem. That model is `kroker_api.control_plane.core.Problem403CsrfRejected2`:
the shared name stays with the four domains whose schema still pins `csrf_rejected` alone, and
codegen suffixes the projects one (`_components.json` binds `Problem403CsrfRejected-2`).

This file holds the happy rows CR-1 to CR-9, named `test_cr14_NN_*`: the schema, the path's 403, the
two examples, and the generated model. The refusals are qa-chaos's, in
`test_projects_update_403_chaos.py`, which imports these rows by name. The reader is
`test_projects.py`; its constants and `_at` are read through the module (`reader.PATHS`,
`reader._at`) so a chaos row can redirect them to a copy.

Written RED first (on the pre-change tree every row failed except `test_cr14_07`, the
csrf-rejected example, which already validates and is pinned so it keeps doing so); on the
applied tree every row passes.
"""

from pathlib import Path
from typing import Any

import jsonschema
import pydantic

from kroker_api.control_plane.core import Problem403CsrfRejected2
from tests.contracts import test_projects as reader
from tests.contracts.test_projects_documents import _unwrap

OPERATION = "projects_updateProject"
SCHEMA = "Problem403CsrfRejected"
CODES = ("csrf_rejected", "scope_missing")
CASES = ("csrf-rejected", "scope-missing")
# The two bodies the generated model must take, as the CR states them (the example files are read by
# the rows above; these let the model rows fail on the model, not on a missing file).
BODIES = {
    "csrf_rejected": {
        "type": "about:blank",
        "title": "Forbidden",
        "status": 403,
        "detail": "The write came under the session cookie without a valid X-CSRF-Token (CR-20).",
        "code": "csrf_rejected",
    },
    "scope_missing": {
        "type": "about:blank",
        "title": "Forbidden",
        "status": 403,
        "detail": "Your role does not allow this.",
        "code": "scope_missing",
    },
}


def _schema_file() -> Path | None:
    """The file of the 403 schema, or None when it is absent (a premise failure for each row)."""
    path = reader._at(reader.ROOT, reader.PROJECTS / f"{SCHEMA}.yaml")
    return path if path.is_file() else None


def _schema(path: Path) -> dict[str, Any]:
    """The 403 schema, its `$ref`s followed and its allOf left as it is: a plain document."""
    return reader._inline(_unwrap(reader.load(path), path), path)


def _properties(path: Path) -> dict[str, Any]:
    """The 403 schema's properties with its allOf members merged in, as the reader flattens them."""
    return reader._props(_unwrap(reader.load(path), path), path)


def _update_operation() -> dict[str, Any] | None:
    """The operation `projects_updateProject`, from the path file; None when it is not there."""
    for _, _, operation in reader._thirteen():
        if operation.get("operationId") == OPERATION:
            return operation
    return None


def _examples_of_403(operation: dict[str, Any]) -> dict[str, Any] | None:
    """The 403's examples map under its media type, as written (each entry a `$ref`)."""
    chosen = reader._media(reader.response(operation, "403"))
    media = chosen[1] if chosen is not None and isinstance(chosen[1], dict) else {}
    examples = media.get("examples")
    return examples if isinstance(examples, dict) else None


def _example_file(case: str) -> Path:
    """The file of the updateProject 403 example `case`, under the examples directory."""
    return reader._at(reader.ROOT, reader.EXAMPLES / f"{OPERATION}.{case}-403.yaml")


def _example_value(case: str, failures: list[str]) -> dict[str, Any] | None:
    """The `value` of the example `case`; None, and a failure named, when it is absent or empty."""
    path = _example_file(case)
    if not path.is_file():
        failures.append(f"premise: {reader._rel(path)} is absent")
        return None
    value = reader.load(path).get("value")
    if not isinstance(value, dict):
        failures.append(f"{reader._rel(path)} holds no mapping as its value")
        return None
    return value


def _violations(schema_path: Path, value: dict[str, Any]) -> list[str]:
    """The messages of the errors the 403 schema reports for `value`; none when it conforms."""
    validator = jsonschema.Draft202012Validator(_schema(schema_path))
    return [error.message for error in validator.iter_errors(value)]


# CR-1 — the code is an open enum over exactly the two codes, and says so: enum holds csrf_rejected
# and scope_missing, x-open-enum true, no const (the pre-change shape pinned the code with const).
def test_cr14_01_the_403_code_is_an_open_enum_of_exactly_the_two_codes() -> None:
    failures: list[str] = []
    path = _schema_file()
    code: dict[str, Any] = {}
    if path is None:
        failures.append(f"premise: {SCHEMA}.yaml is absent under the projects schemas")
    else:
        raw = _properties(path).get("code")
        code = raw if isinstance(raw, dict) else {}
    enum = code.get("enum")
    if not isinstance(enum, list):
        failures.append("the code holds no enum: it is not an open enum over the two codes")
    elif sorted(str(item) for item in enum) != sorted(CODES):
        failures.append(f"the code's enum is {enum!r}, expected {sorted(CODES)}")
    if code.get("x-open-enum") is not True:
        failures.append(f"the code's x-open-enum is {code.get('x-open-enum')!r}, expected true")
    if "const" in code:
        failures.append(f"the code still pins a const {code['const']!r}")
    assert failures == []


# CR-2 — the status stays 403 (const), and the code is a string with no const, format or pattern
# of its own: the one change is the enum.
def test_cr14_02_the_status_stays_403_and_the_code_is_a_plain_string() -> None:
    failures: list[str] = []
    path = _schema_file()
    if path is None:
        failures.append(f"premise: {SCHEMA}.yaml is absent under the projects schemas")
        props: dict[str, Any] = {}
    else:
        props = _properties(path)
    status = props.get("status") if isinstance(props.get("status"), dict) else {}
    code = props.get("code") if isinstance(props.get("code"), dict) else {}
    if status.get("const") != 403:
        failures.append(f"the status is {status!r}, expected const 403")
    if code.get("type") != "string":
        failures.append(f"the code's type is {code.get('type')!r}, expected string")
    for keyword in ("const", "format", "pattern"):
        if keyword in code:
            failures.append(f"the code declares {keyword} {code[keyword]!r}, expected none")
    assert failures == []


# CR-3 — the path's 403 names both codes in its description and admits both as the body's code.
def test_cr14_03_the_updateproject_403_names_both_codes_and_admits_both() -> None:
    failures: list[str] = []
    operation = _update_operation()
    if operation is None:
        failures.append(f"premise: the path file holds no operation {OPERATION}")
    else:
        spelled = reader.response(operation, "403")
        if not isinstance(spelled, dict):
            failures.append("the operation documents no 403")
        else:
            description = str(spelled.get("description", ""))
            for code in CODES:
                if code not in description:
                    failures.append(f"the 403's description does not name {code}")
                if not reader._admits(spelled, code):
                    failures.append(f"the 403's body admits no {code} as its code")
    assert failures == []


# CR-4 — the 403's examples are exactly two cases, csrf-rejected and scope-missing, and no more.
def test_cr14_04_the_403_carries_exactly_the_two_cases() -> None:
    failures: list[str] = []
    operation = _update_operation()
    if operation is None:
        failures.append(f"premise: the path file holds no operation {OPERATION}")
    else:
        examples = _examples_of_403(operation)
        if examples is None:
            failures.append("the 403 holds no examples map")
        elif set(examples) != set(CASES):
            failures.append(f"the 403's examples are {sorted(examples)}, expected {sorted(CASES)}")
    assert failures == []


# CR-5 — each of the two cases is a $ref to its own file under the examples directory, and the file
# is the one named for it: projects_updateProject.<case>-403.yaml.
def test_cr14_05_each_case_refers_to_its_example_file_under_the_examples() -> None:
    failures: list[str] = []
    operation = _update_operation()
    if operation is None:
        failures.append(f"premise: the path file holds no operation {OPERATION}")
    else:
        examples = _examples_of_403(operation)
        if examples is None:
            failures.append("the 403 holds no examples map")
        else:
            for case in CASES:
                entry = examples.get(case)
                ref = entry.get("$ref") if isinstance(entry, dict) else None
                if not isinstance(ref, str):
                    failures.append(f"the case {case} is not a $ref")
                    continue
                target = (reader.PATHS.parent / ref.partition("#")[0]).resolve()
                expected = _example_file(case).resolve()
                if target != expected:
                    failures.append(f"the case {case} refers to {target}, expected {expected}")
                elif not target.is_file():
                    failures.append(f"the case {case} names no file: {target}")
    assert failures == []


# CR-6 — the scope-missing example: a value with status 403, code scope_missing, the problem's
# type and title and a detail, and the value conforms to the 403 schema.
def test_cr14_06_the_scope_missing_example_is_a_conforming_403_problem() -> None:
    failures: list[str] = []
    value = _example_value("scope-missing", failures)
    path = _schema_file()
    if path is None:
        failures.append(f"premise: {SCHEMA}.yaml is absent under the projects schemas")
    if value is not None:
        if value.get("status") != 403:
            failures.append(f"the example's status is {value.get('status')!r}, expected 403")
        if value.get("code") != "scope_missing":
            failures.append(f"the example's code is {value.get('code')!r}, expected scope_missing")
        for name in ("type", "title", "detail"):
            if not isinstance(value.get(name), str) or not value.get(name):
                failures.append(f"the example holds no {name} string")
        if path is not None:
            for message in _violations(path, value):
                failures.append(f"the example fails the 403 schema: {message}")
    assert failures == []


# CR-7 — the csrf-rejected example is unchanged and still conforms: code csrf_rejected, status 403,
# and the schema admits it. This row passes on today's tree too; it is a pin, not a change.
def test_cr14_07_the_csrf_rejected_example_still_conforms() -> None:
    failures: list[str] = []
    value = _example_value("csrf-rejected", failures)
    path = _schema_file()
    if path is None:
        failures.append(f"premise: {SCHEMA}.yaml is absent under the projects schemas")
    if value is not None:
        if value.get("status") != 403:
            failures.append(f"the example's status is {value.get('status')!r}, expected 403")
        if value.get("code") != "csrf_rejected":
            failures.append(f"the example's code is {value.get('code')!r}, expected csrf_rejected")
        if path is not None:
            for message in _violations(path, value):
                failures.append(f"the example fails the 403 schema: {message}")
    assert failures == []


# CR-8 — the generated model that binds the 403 accepts both examples and keeps their code: a
# scope_missing problem is a valid Problem403CsrfRejected, as the signed change requires.
def test_cr14_08_the_generated_403_model_accepts_both_codes() -> None:
    failures: list[str] = []
    for code, body in BODIES.items():
        try:
            model = Problem403CsrfRejected2.model_validate(body)
        except pydantic.ValidationError as error:
            failures.append(f"{code}: the generated model refuses it: {str(error)[:300]}")
            continue
        if model.code != code:
            failures.append(f"{code}: the model's code is {model.code!r}")
    assert failures == []


# CR-9 — the generated model round-trips both examples: what it is given is what it dumps, with no
# key lost or changed, so a client reads the code the server wrote.
def test_cr14_09_the_generated_403_model_round_trips_both_codes() -> None:
    failures: list[str] = []
    for code, body in BODIES.items():
        try:
            model = Problem403CsrfRejected2.model_validate(body)
        except pydantic.ValidationError as error:
            failures.append(f"{code}: the generated model refuses it: {str(error)[:300]}")
            continue
        dumped = model.model_dump(mode="json", exclude_unset=True)
        if dumped != body:
            failures.append(f"{code}: the model dumps {dumped!r}, the body holds {body!r}")
    assert failures == []
