"""P7 example validation (T015), chaos seat: edge cases around `validate_examples`.

Complements `test_validate_examples.py` (the happy path). The document is mutated in
memory on a deep copy of `doc.yaml`; example sets are built in `tmp_path` from a copy of
`valid/`. Nothing here writes into the tree.
"""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pytest
import yaml

import scripts.contracts.validate_examples as ve
from scripts.contracts.bundle import BundleError
from scripts.contracts.validate_examples import (
    ExampleError,
    load_examples,
    resolve_status,
    split_example_name,
    validate_examples,
)

FIXTURES = Path(__file__).parent / "fixtures" / "examples"
DOC = yaml.safe_load((FIXTURES / "doc.yaml").read_text(encoding="utf-8"))

PROJECTS = "/api/v1/projects"
RUNS = "/api/v1/runs"
PROBLEM = {"status": 403, "code": "not_in_mapped_role", "title": "Forbidden"}
LIST_OK = "projects/projects_listProjects.ok.yaml"
RUN_OK = "runs/runs_startRun.ok.yaml"
RUN_409 = "runs/runs_startRun.problem-409.first-answer-wins.yaml"

COVERAGE_ALL = [
    "projects_listProjects: response 200 has no example (case e.g. ok)",
    "projects_listProjects: response 403 has no example (case e.g. problem-403)",
    "runs_startRun: response 201 has no example (case e.g. ok)",
    "runs_startRun: response 403 has no example (case e.g. problem-403)",
    "runs_startRun: response 409 has no example (case e.g. problem-409)",
]


def _doc() -> dict:
    return copy.deepcopy(DOC)


def _copy_valid(tmp_path: Path) -> Path:
    target = tmp_path / "examples"
    shutil.copytree(FIXTURES / "valid", target)
    return target


def _put(directory: Path, rel: str, text: str) -> Path:
    path = directory / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _texts(findings) -> list[str]:
    return [str(f) for f in findings]


# --- the status rule: which declared response does a case belong to? --------


def _op(path: str, method: str) -> dict:
    return copy.deepcopy(DOC["paths"][path][method])


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("problem-403-or-409", "409"),  # only the trailing token of a segment counts
        ("stale_409", "409"),
        ("problem-409.first-answer-wins", "409"),
        ("page-2", "201"),  # "2" is not response-like: falls back to the single 2xx
        ("ok", "201"),
        ("first-answer-wins", "201"),
    ],
)
def test_resolve_status_token_rules(case: str, expected: str):
    assert resolve_status(case, _op(RUNS, "post")) == expected


def test_resolve_status_names_more_than_one_response():
    with pytest.raises(ExampleError) as caught:
        resolve_status("problem-403.problem-409", _op(RUNS, "post"))
    assert str(caught.value) == "case names more than one response: 403, 409"


def test_resolve_status_undeclared_response_is_an_error_not_a_fallback():
    with pytest.raises(ExampleError) as caught:
        resolve_status("problem-404", _op(RUNS, "post"))
    assert str(caught.value) == "operation declares no 404 response (declared: 201, 403, 409)"


def test_resolve_status_range_token_undeclared_keeps_the_case_spelling():
    with pytest.raises(ExampleError) as caught:
        resolve_status("problem-4XX", _op(PROJECTS, "get"))
    assert str(caught.value) == "operation declares no 4XX response (declared: 200, 403)"


def test_resolve_status_range_token_matches_case_insensitively():
    operation = _op(PROJECTS, "get")
    operation["responses"]["4XX"] = {"description": "client error"}
    assert resolve_status("problem-4xx", operation) == "4XX"


def test_resolve_status_default_response_is_nameable():
    operation = _op(PROJECTS, "get")
    operation["responses"]["default"] = {"description": "anything else"}
    assert resolve_status("problem-default", operation) == "default"


def test_resolve_status_no_2xx_is_an_error():
    operation = _op(RUNS, "post")
    del operation["responses"]["201"]
    with pytest.raises(ExampleError) as caught:
        resolve_status("ok", operation)
    assert str(caught.value) == (
        "case names no response and the operation has not exactly one 2xx response "
        "(declared: 403, 409)"
    )


def test_resolve_status_two_2xx_is_an_error_in_document_order():
    operation = _op(PROJECTS, "get")
    operation["responses"]["202"] = {"description": "accepted"}
    with pytest.raises(ExampleError) as caught:
        resolve_status("ok", operation)
    assert str(caught.value) == (
        "case names no response and the operation has not exactly one 2xx response "
        "(declared: 200, 403, 202)"
    )


def test_resolve_status_never_returns_none():
    # Every unresolvable case raises; an implicit None would silently skip validation.
    for case in ("problem-404", "problem-403.problem-409", "ok"):
        operation = _op(RUNS, "post")
        if case == "ok":
            del operation["responses"]["201"]
        with pytest.raises(ExampleError):
            resolve_status(case, operation)


# --- file names ------------------------------------------------------------


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("a.b.c", ("a", "b.c")),
        ("a_b.problem-403.not-a-person", ("a_b", "problem-403.not-a-person")),
        ("", None),
        (".", None),
        ("noext", None),
    ],
)
def test_split_example_name_edges(stem: str, expected):
    assert split_example_name(stem) == expected


def test_load_examples_accepts_yml_and_ignores_other_extensions(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(directory, "projects/projects_listProjects.alt.yml", "summary: x\nvalue: {}\n")
    _put(directory, "README.md", "# not an example\n")
    _put(directory, "projects/notes.txt", "ignore me\n")
    examples, findings = load_examples(directory)
    assert findings == []
    assert len(examples) == 7
    alt = [e for e in examples if e.case == "alt"]
    assert [e.operation_id for e in alt] == ["projects_listProjects"]


@pytest.mark.parametrize(
    "rel",
    [
        "projects/projects_listProjects.yaml",  # no case in the name
        "stray.yaml",  # directly under the root
        "projects/deep/projects_listProjects.ok.yaml",  # one directory too deep
    ],
)
def test_bad_layout_is_one_finding_naming_the_expected_shape(tmp_path: Path, rel: str):
    directory = _copy_valid(tmp_path)
    bad = _put(directory, rel, "summary: x\nvalue: {}\n")
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, _texts(findings)
    assert Path(findings[0].path).resolve() == bad.resolve()
    assert "not an example file name" in str(findings[0])


def test_readme_beside_the_examples_is_ignored(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(directory, "README.md", "# docs\n")
    _put(directory, "projects/README.md", "# docs\n")
    assert validate_examples(DOC, directory) == []


def test_same_operation_and_case_in_two_domains_is_a_duplicate(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    earlier = directory / LIST_OK
    dup = _put(directory, "zdup/projects_listProjects.ok.yaml", earlier.read_text(encoding="utf-8"))
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, _texts(findings)
    assert Path(findings[0].path).resolve() == dup.resolve()
    assert "duplicate of " in str(findings[0])
    assert str(earlier) in str(findings[0])


# --- content that is not an Example Object ---------------------------------


@pytest.mark.parametrize(
    ("label", "text"),
    [
        ("list", "- a\n- b\n"),
        ("mapping-without-value", "summary: x\n"),
        ("external-value-only", "summary: x\nexternalValue: https://example.invalid/x.json\n"),
        ("scalar", "42\n"),
        ("empty-file", ""),
    ],
)
def test_not_an_example_object_is_exactly_one_finding(tmp_path: Path, label: str, text: str):
    directory = _copy_valid(tmp_path)
    target = _put(directory, LIST_OK, text)
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, (label, _texts(findings))  # no extra "has no example"
    assert Path(findings[0].path).resolve() == target.resolve()
    assert "not an Example Object: expected a mapping with an inline value" in str(findings[0])


def test_malformed_yaml_is_one_finding_and_no_exception(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(directory, LIST_OK, "summary: x\nvalue: [unclosed\n")
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, _texts(findings)
    assert findings[0].message.startswith("cannot be read as YAML")


def test_undecodable_bytes_are_a_finding_not_a_crash(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    (directory / LIST_OK).write_bytes(b"\xff\xfe\x00\x80 not utf-8 \xc3\x28")
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, _texts(findings)
    assert findings[0].message.startswith("cannot be read as YAML")


def test_null_value_is_invalid_for_a_response_with_a_body(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(directory, LIST_OK, "summary: x\nvalue: null\n")
    findings = validate_examples(DOC, directory)
    assert findings and all("is not a valid 200 response" in str(f) for f in findings)


# --- the 204 rule and name-first strictness --------------------------------


def test_204_with_a_body_is_rejected(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(directory, "projects/projects_deleteProject.ok.yaml", "summary: x\nvalue: {}\n")
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, _texts(findings)
    assert "response 204 has no body: value must be null" in str(findings[0])


def test_undeclared_response_in_a_file_name_is_one_finding(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(directory, "runs/runs_startRun.problem-404.yaml", f"summary: x\nvalue: {PROBLEM}\n")
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, _texts(findings)
    assert "operation declares no 404 response (declared: 201, 403, 409)" in str(findings[0])


def test_unnamed_case_on_an_operation_without_a_2xx_is_reported_on_the_file():
    doc = _doc()
    del doc["paths"][RUNS]["post"]["responses"]["201"]
    findings = validate_examples(doc, FIXTURES / "valid")
    assert len(findings) == 1, _texts(findings)
    assert findings[0].path is not None
    assert str(findings[0].path).endswith("runs_startRun.ok.yaml")
    assert (
        "case names no response and the operation has not exactly one 2xx response "
        "(declared: 403, 409)"
    ) in str(findings[0])


def test_the_case_decides_the_response_not_the_body(tmp_path: Path):
    # A valid Problem body filed as `.ok` would pass 403/409 but must be judged against 201.
    directory = _copy_valid(tmp_path)
    _put(directory, RUN_OK, f"summary: x\nvalue: {PROBLEM}\n")
    findings = validate_examples(DOC, directory)
    assert findings and all(f.path is not None for f in findings), _texts(findings)
    assert all("is not a valid 201 response" in str(f) for f in findings), _texts(findings)


def test_two_classes_sharing_a_schema_are_covered_separately(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    (directory / "runs" / "runs_startRun.problem-403.yaml").unlink()
    (directory / RUN_409).unlink()
    _put(directory, "runs/runs_startRun.problem-403.yaml", f"summary: x\nvalue: {PROBLEM}\n")
    findings = validate_examples(DOC, directory)
    assert _texts(findings) == [
        "runs_startRun: response 409 has no example (case e.g. problem-409)"
    ]
    assert findings[0].path is None


def test_a_bad_file_does_not_also_report_its_response_as_uncovered(tmp_path: Path):
    # One root cause, one finding: the 409 file is broken, so 409 is covered-but-invalid.
    directory = _copy_valid(tmp_path)
    _put(directory, RUN_409, "summary: x\nvalue: {status: nope}\n")
    findings = validate_examples(DOC, directory)
    assert findings and all(f.path is not None for f in findings), _texts(findings)
    assert not any("has no example" in str(f) for f in findings)


# --- error volume and determinism ------------------------------------------


def test_validation_errors_are_capped_at_five_per_file(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    target = _put(
        directory,
        LIST_OK,
        "summary: x\n"
        "value:\n"
        "  items:\n"
        "    - {id: x, name: 1, extra: 1}\n"
        "    - {id: y, name: 1, extra: 1}\n"
        "    - {id: z}\n"
        "  page_info: 1\n",
    )
    findings = validate_examples(DOC, directory)
    assert len(findings) == 5, _texts(findings)
    assert all(Path(f.path).resolve() == target.resolve() for f in findings)
    assert all("is not a valid 200 response" in str(f) for f in findings)


def test_findings_are_deterministic(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(directory, LIST_OK, "summary: x\nvalue: {items: 1, page_info: 2}\n")
    (directory / RUN_409).unlink()
    assert validate_examples(DOC, directory) == validate_examples(DOC, directory)
    assert len(validate_examples(DOC, directory)) >= 2


def test_file_findings_come_before_document_findings(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(directory, LIST_OK, "summary: x\nvalue: null\n")
    (directory / RUN_409).unlink()
    findings = validate_examples(DOC, directory)
    paths = [f.path is None for f in findings]
    assert paths == sorted(paths), _texts(findings)  # all False first, then True
    assert any(paths)


# --- the document pass: broken or unusual documents never raise ------------


def test_unbundled_response_ref_is_a_document_finding(tmp_path: Path):
    doc = _doc()
    doc["paths"][RUNS]["post"]["responses"]["403"] = {"$ref": "./responses.yaml#/Problem403"}
    findings = validate_examples(doc, FIXTURES / "valid")
    texts = _texts(findings)
    assert any(
        "runs_startRun: response 403 is not bundled: ./responses.yaml#/Problem403" in t
        for t in texts
    ), texts
    assert all(f.path is None for f in findings if "is not bundled" in str(f))


def test_json_media_type_without_a_schema_is_a_document_finding():
    doc = _doc()
    del doc["paths"][PROJECTS]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    findings = validate_examples(doc, FIXTURES / "valid")
    assert any(
        f.path is None
        and "projects_listProjects: response 200 declares application/json without a schema"
        in str(f)
        for f in findings
    ), _texts(findings)


def test_unusable_schema_is_one_finding_on_the_file_and_never_raises():
    doc = _doc()
    doc["components"]["schemas"]["ProjectRef"]["properties"]["id"]["pattern"] = "("
    findings = validate_examples(doc, FIXTURES / "valid")
    assert len(findings) == 1, _texts(findings)
    assert str(findings[0].path).endswith("projects/projects_listProjects.ok.yaml")
    assert "the 200 response schema cannot be used" in str(findings[0])


def test_missing_directory_reports_exactly_the_five_uncovered_responses_in_order(tmp_path: Path):
    findings = validate_examples(DOC, tmp_path / "nope")
    assert _texts(findings) == COVERAGE_ALL
    assert all(f.path is None for f in findings)


def test_document_without_paths_flags_every_file_and_does_not_raise():
    findings = validate_examples({}, FIXTURES / "valid")
    assert len(findings) == 6, _texts(findings)
    assert all("is not in the document" in str(f) for f in findings)
    assert all(f.path is not None for f in findings)


def test_path_level_parameters_are_not_mistaken_for_an_operation(tmp_path: Path):
    # `parameters` sits beside `delete` in the path item; it is a list, not an operation,
    # and must neither crash the walk nor produce a finding.
    assert isinstance(DOC["paths"]["/api/v1/projects/{project_id}"]["parameters"], list)
    assert validate_examples(DOC, FIXTURES / "valid") == []
    # An example filed under the key `parameters` has no operation: one clean finding.
    directory = _copy_valid(tmp_path)
    _put(directory, "projects/parameters.ok.yaml", "summary: x\nvalue: {}\n")
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, _texts(findings)
    assert "operationId parameters is not in the document" in str(findings[0])


def test_non_json_response_takes_its_example_unvalidated_and_counts_as_covered():
    doc = _doc()
    doc["paths"][PROJECTS]["get"]["responses"]["200"] = {
        "description": "a stream",
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    }
    # LIST_OK holds a project page, which is not a string -- it must be accepted anyway.
    assert validate_examples(doc, FIXTURES / "valid") == []


def test_recursive_schema_is_enforced_at_depth(tmp_path: Path):
    directory = _copy_valid(tmp_path)
    _put(
        directory,
        RUN_OK,
        "summary: x\nvalue:\n  id: r1\n  mode: chain\n  parent: {id: r0, mode: flock}\n",
    )
    findings = validate_examples(DOC, directory)
    assert findings, "a nested parent with mode flock must fail"
    assert all("is not a valid 201 response" in str(f) for f in findings), _texts(findings)
    assert any("$.parent.mode" in str(f) for f in findings), _texts(findings)


# --- main ------------------------------------------------------------------


def _fake_bundle(calls: list):
    def fake(root: Path, output: Path) -> Path:
        calls.append((root, output))
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURES / "doc.yaml", output)
        return output

    return fake


def test_main_returns_1_and_prints_when_the_bundler_fails(tmp_path: Path, monkeypatch, capsys):
    def boom(root: Path, output: Path) -> Path:
        raise BundleError("boom: cannot bundle")

    monkeypatch.setattr(ve, "EXAMPLES_ROOT", tmp_path / "examples")
    monkeypatch.setattr(ve, "bundle", boom)
    assert ve.main(["control-plane"]) == 1
    assert "boom: cannot bundle" in capsys.readouterr().out


def test_main_without_arguments_bundles_every_plane_in_order(tmp_path: Path, monkeypatch, capsys):
    calls: list = []
    monkeypatch.setattr(ve, "EXAMPLES_ROOT", tmp_path / "examples")
    monkeypatch.setattr(ve, "bundle", _fake_bundle(calls))
    monkeypatch.setattr(
        ve, "output_for", lambda plane: tmp_path / "out" / f"{plane}.yaml", raising=False
    )
    # No example directories exist, so each plane reports its uncovered responses: exit 1.
    assert ve.main([]) == 1
    assert [Path(r).parent.name for r, _ in calls] == ["control-plane", "data-plane", "ingest"]
    assert "has no example" in capsys.readouterr().out


def test_main_clean_plane_prints_the_count_and_returns_0(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(ve, "EXAMPLES_ROOT", tmp_path / "examples")
    monkeypatch.setattr(ve, "bundle", _fake_bundle([]))
    monkeypatch.setattr(
        ve, "output_for", lambda plane: tmp_path / "out" / f"{plane}.yaml", raising=False
    )
    shutil.copytree(FIXTURES / "valid", tmp_path / "examples" / "ingest")
    assert ve.main(["ingest"]) == 0
    assert "examples ok: ingest (6 examples)" in capsys.readouterr().out


# --- fix round: `+json` media types (RFC 6839) are validated, not skipped ---
# Kroker's errors are RFC 9457 `application/problem+json`; doc.yaml now says so.

PROBLEM_SCHEMA = {"$ref": "#/components/schemas/Problem"}


def test_problem_json_example_that_violates_the_schema_is_reported(tmp_path: Path):
    # The reviewer's defect: an invalid application/problem+json example was never checked.
    directory = _copy_valid(tmp_path)
    target = _put(
        directory, "runs/runs_startRun.problem-403.yaml", 'summary: x\nvalue: {status: "nope"}\n'
    )
    findings = [f for f in validate_examples(DOC, directory) if f.path is not None]
    assert findings, "an invalid problem+json example must produce a finding"
    assert all(Path(f.path).resolve() == target.resolve() for f in findings), _texts(findings)
    assert any("is not a valid 403 response" in str(f) for f in findings), _texts(findings)


def test_valid_problem_json_examples_pass_against_the_problem_json_fixture():
    assert DOC["components"]["responses"]["Problem403"]["content"].keys() == {
        "application/problem+json"
    }
    assert validate_examples(DOC, FIXTURES / "valid") == []


def test_problem_json_without_a_schema_is_a_document_finding_naming_the_type():
    doc = _doc()
    del doc["components"]["responses"]["Problem403"]["content"]["application/problem+json"][
        "schema"
    ]
    findings = validate_examples(doc, FIXTURES / "valid")
    document = [str(f) for f in findings if f.path is None]
    assert any(
        "runs_startRun: response 403 declares application/problem+json without a schema" in t
        for t in document
    ), document
    assert any(
        "projects_listProjects: response 403 declares application/problem+json without a schema"
        in t
        for t in document
    ), document


def _with_extra_problem_type(schema: dict | None) -> dict:
    doc = _doc()
    content = doc["paths"][PROJECTS]["get"]["responses"]["200"]["content"]
    content["application/problem+json"] = {} if schema is None else {"schema": schema}
    return doc


def test_application_json_wins_when_a_problem_json_type_is_also_offered():
    # The project page is judged against application/json, not against the Problem schema.
    doc = _with_extra_problem_type(PROBLEM_SCHEMA)
    assert validate_examples(doc, FIXTURES / "valid") == []


def test_any_plus_json_type_is_validated_when_there_is_no_application_json():
    doc = _doc()
    doc["paths"][PROJECTS]["get"]["responses"]["200"]["content"] = {
        "application/vnd.kroker.example+json": {"schema": {"type": "string"}}
    }
    findings = validate_examples(doc, FIXTURES / "valid")
    assert any(
        f.path is not None
        and str(f.path).endswith("projects_listProjects.ok.yaml")
        and "is not a valid 200 response" in str(f)
        for f in findings
    ), _texts(findings)


def test_first_plus_json_type_in_content_order_is_the_one_validated():
    doc = _doc()
    doc["paths"][PROJECTS]["get"]["responses"]["200"]["content"] = {
        "application/xml": {"schema": {"type": "string"}},
        "application/vnd.a+json": {"schema": {"type": "string"}},
        "application/vnd.b+json": {"schema": {"type": "object"}},
    }
    findings = validate_examples(doc, FIXTURES / "valid")
    assert any("is not a valid 200 response" in str(f) and f.path is not None for f in findings), (
        _texts(findings)
    )


def test_media_type_case_does_not_matter():
    doc = _doc()
    doc["components"]["responses"]["Problem409"]["content"] = {
        "Application/Problem+JSON": {"schema": PROBLEM_SCHEMA}
    }
    assert validate_examples(doc, FIXTURES / "valid") == []
    # ...and it is really validated, not skipped: a broken 409 example is reported.
    bad = _doc()
    bad["components"]["responses"]["Problem409"]["content"] = {
        "Application/Problem+JSON": {"schema": {"type": "string"}}
    }
    findings = validate_examples(bad, FIXTURES / "valid")
    assert any("is not a valid 409 response" in str(f) for f in findings), _texts(findings)


def test_a_second_json_type_without_a_schema_is_reported_even_when_application_json_has_one():
    doc = _with_extra_problem_type(None)
    findings = validate_examples(doc, FIXTURES / "valid")
    assert any(
        f.path is None
        and "projects_listProjects: response 200 declares application/problem+json without a schema"
        in str(f)
        for f in findings
    ), _texts(findings)


def test_non_json_only_response_still_counts_as_covered_with_plus_json_rules():
    doc = _doc()
    doc["paths"][PROJECTS]["get"]["responses"]["200"]["content"] = {
        "application/xml": {"schema": {"type": "string"}}
    }
    assert validate_examples(doc, FIXTURES / "valid") == []


# --- fix round 2: two rules that must not change silently ---


def test_application_json_is_preferred_even_when_it_is_not_the_first_key():
    doc = _doc()
    content = {
        "application/problem+json": {"schema": PROBLEM_SCHEMA},
        "application/json": {"schema": {"$ref": "#/components/schemas/ProjectPage"}},
    }
    doc["paths"][PROJECTS]["get"]["responses"]["200"]["content"] = content
    # Guard against passing by accident of ordering: the +json type really comes first.
    assert list(content) == ["application/problem+json", "application/json"]
    assert validate_examples(doc, FIXTURES / "valid") == []


def test_every_schemaless_json_media_type_is_reported():
    doc = _doc()
    doc["paths"][PROJECTS]["get"]["responses"]["200"]["content"] = {
        "application/json": {},
        "application/problem+json": {},
    }
    findings = validate_examples(doc, FIXTURES / "valid")
    document = [str(f) for f in findings if f.path is None]
    for media in ("application/json", "application/problem+json"):
        assert any(
            f"projects_listProjects: response 200 declares {media} without a schema" in t
            for t in document
        ), (media, document)
