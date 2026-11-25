"""P7 example validation (T015): every response class has a valid example.

The fixtures under `fixtures/examples/` are a bundled-shape document
(`doc.yaml`) and a clean example set (`valid/`). Each test that needs a
broken set copies `valid/` into `tmp_path` first, so the fixtures stay intact.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml

import scripts.contracts.validate_examples as ve
from scripts.contracts.validate_examples import (
    Example,
    Finding,
    load_examples,
    resolve_status,
    split_example_name,
    validate_examples,
)

FIXTURES = Path(__file__).parent / "fixtures" / "examples"
DOC = yaml.safe_load((FIXTURES / "doc.yaml").read_text(encoding="utf-8"))

LIST_PROJECTS = DOC["paths"]["/api/v1/projects"]["get"]
DELETE_PROJECT = DOC["paths"]["/api/v1/projects/{project_id}"]["delete"]
START_RUN = DOC["paths"]["/api/v1/runs"]["post"]


def _copy_valid(tmp_path: Path) -> Path:
    target = tmp_path / "examples"
    shutil.copytree(FIXTURES / "valid", target)
    return target


def test_valid_example_set_passes():
    # Every response class with content in doc.yaml has a matching example; the 204 needs none.
    assert validate_examples(DOC, FIXTURES / "valid") == []


def test_wrong_type_fails_on_the_example_file_only(tmp_path: Path):
    # `items` must be an array; one finding, on the file, naming the JSON path.
    directory = _copy_valid(tmp_path)
    target = directory / "projects" / "projects_listProjects.ok.yaml"
    target.write_text(
        "summary: One project on the first page\n"
        "value:\n"
        "  items: not-a-list\n"
        "  page_info: {next_cursor: null}\n",
        encoding="utf-8",
    )
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, [str(f) for f in findings]
    finding = findings[0]
    assert isinstance(finding, Finding)
    assert Path(finding.path).resolve() == target.resolve()
    assert "is not a valid 200 response" in str(finding)
    assert "$.items" in str(finding)


def test_response_class_with_no_example_is_a_document_finding(tmp_path: Path):
    # A declared response with content and no example is reported on the document, not a file.
    directory = _copy_valid(tmp_path)
    (directory / "runs" / "runs_startRun.problem-409.first-answer-wins.yaml").unlink()
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, [str(f) for f in findings]
    assert findings[0].path is None
    assert str(findings[0]) == (
        "runs_startRun: response 409 has no example (case e.g. problem-409)"
    )


def test_example_file_naming_no_operation_fails(tmp_path: Path):
    # The operationId in the file name must exist in the document.
    directory = _copy_valid(tmp_path)
    (directory / "projects" / "nope_getThing.ok.yaml").write_text(
        "summary: stray\nvalue: {}\n", encoding="utf-8"
    )
    findings = validate_examples(DOC, directory)
    assert len(findings) == 1, [str(f) for f in findings]
    assert "operationId nope_getThing is not in the document" in str(findings[0])


def test_split_example_name_splits_on_the_first_dot():
    # The operation id is everything before the first dot; the case keeps any later dots.
    assert split_example_name("a_b.problem-403") == ("a_b", "problem-403")
    assert split_example_name("a_b.problem-403.x") == ("a_b", "problem-403.x")
    assert split_example_name("a_b") is None
    assert split_example_name(".ok") is None
    assert split_example_name("x.") is None


def test_resolve_status_maps_cases_to_declared_responses():
    # Trailing response-like tokens name a response; a case with none takes the single 2xx.
    assert resolve_status("ok", LIST_PROJECTS) == "200"
    assert resolve_status("problem-403", LIST_PROJECTS) == "403"
    assert resolve_status("problem-409.first-answer-wins", START_RUN) == "409"
    assert resolve_status("first-answer-wins", START_RUN) == "201"
    assert resolve_status("ok", DELETE_PROJECT) == "204"


def test_load_examples_reads_the_valid_set_in_path_order():
    # Six example files; each yields its operation id and case parsed from the file name.
    examples, findings = load_examples(FIXTURES / "valid")
    assert findings == []
    assert len(examples) == 6
    assert all(isinstance(e, Example) for e in examples)
    paths = [e.path for e in examples]
    assert paths == sorted(paths)
    assert [(e.operation_id, e.case) for e in examples] == [
        ("projects_deleteProject", "ok"),
        ("projects_listProjects", "ok"),
        ("projects_listProjects", "problem-403"),
        ("runs_startRun", "ok"),
        ("runs_startRun", "problem-403"),
        ("runs_startRun", "problem-409.first-answer-wins"),
    ]


def test_load_examples_of_a_missing_directory_is_empty(tmp_path: Path):
    # A directory that does not exist is an empty example set, not an error.
    assert load_examples(tmp_path / "nope") == ([], [])


def test_main_passes_then_fails_on_a_missing_response_example(tmp_path: Path, monkeypatch, capsys):
    # main bundles (faked here to read doc.yaml), then validates EXAMPLES_ROOT/<plane>.
    # output_for is pointed at tmp_path so the real build/ tree is never written.
    def fake_bundle(root: Path, output: Path) -> Path:
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURES / "doc.yaml", output)
        return output

    monkeypatch.setattr(ve, "EXAMPLES_ROOT", tmp_path / "examples")
    monkeypatch.setattr(ve, "bundle", fake_bundle)
    monkeypatch.setattr(
        ve, "output_for", lambda plane: tmp_path / "out" / f"{plane}.yaml", raising=False
    )

    directory = tmp_path / "examples" / "control-plane"
    shutil.copytree(FIXTURES / "valid", directory)

    assert ve.main(["control-plane"]) == 0
    assert "examples ok: control-plane (6 examples)" in capsys.readouterr().out

    (directory / "runs" / "runs_startRun.problem-409.first-answer-wins.yaml").unlink()
    assert ve.main(["control-plane"]) == 1
    assert (
        "runs_startRun: response 409 has no example (case e.g. problem-409)"
        in capsys.readouterr().out
    )
