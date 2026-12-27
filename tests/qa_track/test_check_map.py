"""Q102: the scenario-map checker, pinned by good and bad fixtures (one bad per rule).

The checker is `tests/qa_track/plan/check_map.py` (written after this RED stage). Its API,
which these tests drive:

- `check_map.check(map_path, *, spec_dir=DEFAULT_SPEC_DIR, decision_path=DEFAULT_DECISION_PATH,
  root=ROOT, strict=False) -> list[str]`: no failure lines when green; each failure line starts with
  `rule N:` and names the row it concerns.
- `DEFAULT_SPEC_DIR == ROOT / ".specify/specs/027-p7-console"`.
- CLI: `python -m tests.qa_track.plan.check_map <map.yaml> [--strict] [--spec-dir DIR]
  [--decision FILE]`; exit 0 when green, 1 when red.

Rules: (1) scenario keys equal the `N. **AS-…**` lines of spec*.md, each once; (2) every row has the
fields and allowed values, and `unblocked_by` T-ids exist in tasks-be.md when that file is present;
(3) every traceability row naming `QA-n` has a requirement row; (4) every milestone M0–M10 of
decision.md §19 has a milestone row; (5, strict only) every cited test exists.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.qa_track.plan import check_map

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "plan" / "fixtures"
SPEC_SET = FIXTURES / "specset"
DECISION = SPEC_SET / "decision.md"


def _check(name: str, *, strict: bool = False, spec_dir: Path = SPEC_SET) -> list[str]:
    return check_map.check(
        FIXTURES / name, spec_dir=spec_dir, decision_path=spec_dir / "decision.md", strict=strict
    )


def _assert_only_rule(failures: list[str], rule: int, row: str) -> None:
    assert failures, f"rule {rule} should be red but the checker reported nothing"
    assert all(line.startswith(f"rule {rule}:") for line in failures), failures
    assert any(row in line for line in failures), f"no failure line names {row!r}: {failures}"


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "tests.qa_track.plan.check_map", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_check_map_default_spec_set_is_the_p7_spec_directory():
    assert check_map.DEFAULT_SPEC_DIR == ROOT / ".specify" / "specs" / "027-p7-console"


# --- Rule 1: scenario keys equal the spec's AS lines, each once ---------------------------------


def test_check_map_rule_1_accepts_the_good_map():
    assert _check("good.yaml") == []


def test_check_map_rule_1_flags_a_spec_scenario_with_no_row():
    _assert_only_rule(_check("bad-r1.yaml"), 1, "AS-ID-02")


def test_check_map_rule_1_flags_a_row_with_no_spec_scenario():
    _assert_only_rule(_check("bad-r1-extra.yaml"), 1, "AS-ID-09")


def test_check_map_rule_1_flags_a_scenario_keyed_twice():
    _assert_only_rule(_check("bad-r1-duplicate.yaml"), 1, "AS-ID-01")


# --- Rule 2: every row is complete and well formed -----------------------------------------------


def test_check_map_rule_2_flags_an_owner_outside_the_qa_seats():
    _assert_only_rule(_check("bad-r2.yaml"), 2, "AS-ID-01")


def test_check_map_rule_2_flags_an_unblocked_t_id_missing_from_tasks_be():
    _assert_only_rule(_check("bad-r2-unblocked-tid.yaml"), 2, "AS-RUN-01")


def test_check_map_rule_2_skips_the_t_id_check_when_tasks_be_is_absent(tmp_path):
    for name in ("spec.md", "traceability.md", "decision.md"):
        shutil.copy(SPEC_SET / name, tmp_path / name)  # no tasks-be.md in this spec set
    assert _check("bad-r2-unblocked-tid.yaml", spec_dir=tmp_path) == []


def test_check_map_rule_2_accepts_a_playwright_title_as_the_test_form():
    assert _check("good-pwts.yaml") == []


# --- Rule 3: every QA traceability row has a requirement row -------------------------------------


def test_check_map_rule_3_flags_a_qa_traceability_row_with_no_requirement_row():
    _assert_only_rule(_check("bad-r3.yaml"), 3, "FR-ID-016")


# --- Rule 4: every milestone M0-M10 of the decision has a row -----------------------------------


def test_check_map_rule_4_flags_a_missing_milestone():
    _assert_only_rule(_check("bad-r4.yaml"), 4, "M7")


# --- Rule 5: strict only, every cited test exists ------------------------------------------------


def test_check_map_rule_5_strict_flags_a_test_that_does_not_exist():
    _assert_only_rule(_check("bad-r5.yaml", strict=True), 5, "AS-ID-02")


def test_check_map_rule_5_non_strict_does_not_resolve_tests():
    assert _check("bad-r5.yaml", strict=False) == []


def test_check_map_strict_accepts_the_good_map_whose_tests_exist():
    assert _check("good.yaml", strict=True) == []


# --- The CLI: exit 0 green, 1 red -----------------------------------------------------------------


def _cli_args(name: str, *extra: str) -> list[str]:
    return [str(FIXTURES / name), "--spec-dir", str(SPEC_SET), "--decision", str(DECISION), *extra]


def test_check_map_cli_exits_zero_on_the_good_map():
    result = _cli(*_cli_args("good.yaml"))
    assert result.returncode == 0, result.stdout + result.stderr


def test_check_map_cli_exits_one_on_a_red_map_and_names_the_rule():
    result = _cli(*_cli_args("bad-r1.yaml"))
    assert result.returncode == 1
    assert "rule 1" in result.stdout + result.stderr


def test_check_map_cli_strict_flag_exits_one_on_a_missing_test():
    assert _cli(*_cli_args("bad-r5.yaml")).returncode == 0
    assert _cli(*_cli_args("bad-r5.yaml", "--strict")).returncode == 1


# --- Q102 chaos pass: the rules attacked. Variants are YAML maps written into tmp_path from
# good.yaml (the same data, one field changed); spec-shape variants are spec.md files in tmp_path.

SEATS = ("qa-plan", "qa-contract", "qa-e2e", "qa-adversarial", "qa-ops")
TEST_SOURCE = (
    "import pytest\n\n"
    "def test_isolation_qa_stack_marker_is_registered_in_pyproject():\n    pass\n\n"
    '@pytest.mark.parametrize("case", [1, 2])\n'
    "def test_isolation_conftest_lets_the_fast_tier_collect_on_the_stub_target(case):\n    pass\n\n"
    "class TestGroup:\n    def test_member(self):\n        pass\n"
)


def _base() -> dict:
    return yaml.safe_load((FIXTURES / "good.yaml").read_text(encoding="utf-8"))


def _row(data: dict, key: str = "AS-ID-01") -> dict:
    return data["scenarios"][key]


def _check_map(
    data: dict,
    tmp_path: Path,
    *,
    spec_dir: Path = SPEC_SET,
    strict: bool = False,
    root: Path = ROOT,
) -> list[str]:
    path = tmp_path / "map.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return check_map.check(
        path, spec_dir=spec_dir, decision_path=spec_dir / "decision.md", strict=strict, root=root
    )


def _spec_dir(tmp_path: Path, spec_md: str, extra: dict[str, str] | None = None) -> Path:
    spec_dir = tmp_path / "specs"
    spec_dir.mkdir()
    for name in ("decision.md", "traceability.md", "tasks-be.md"):
        shutil.copy(SPEC_SET / name, spec_dir / name)
    (spec_dir / "spec.md").write_text(spec_md, encoding="utf-8")
    for name, text in (extra or {}).items():
        (spec_dir / name).write_text(text, encoding="utf-8")
    return spec_dir


SPEC_BODY = (
    "1. **AS-ID-01** — **Given** an anonymous browser, **Then** it gets 401.\n"
    "2. **AS-ID-02** — **Given** a Viewer, **Then** they see it read-only.\n"
    "3. **AS-RUN-01** — **Given** a chat request, **Then** the run is recorded.\n"
)


# Rule 1, spec side: each scenario id defined once across the spec files.


def test_check_map_rule_1_flags_a_scenario_id_defined_twice_in_one_spec_file(
    tmp_path,
):  # clause: Q102-R1-DUP
    spec_dir = _spec_dir(tmp_path, SPEC_BODY + "9. **AS-ID-01** — defined again.\n")
    _assert_only_rule(_check_map(_base(), tmp_path, spec_dir=spec_dir), 1, "AS-ID-01")


def test_check_map_rule_1_flags_a_scenario_id_defined_in_two_spec_files(
    tmp_path,
):  # clause: Q102-R1-DUP
    spec_dir = _spec_dir(
        tmp_path, SPEC_BODY, {"spec-identity.md": "1. **AS-ID-01** — defined in another file.\n"}
    )
    _assert_only_rule(_check_map(_base(), tmp_path, spec_dir=spec_dir), 1, "AS-ID-01")


def test_check_map_rule_1_finds_ids_under_numbering_that_restarts_per_area(
    tmp_path,
):  # clause: Q102-R1-AREA
    spec_dir = _spec_dir(
        tmp_path,
        "## Identity\n" + SPEC_BODY + "\n## Work\n1. **AS-WRK-01** — a work scenario.\n",
    )
    data = _base()
    data["scenarios"]["AS-WRK-01"] = dict(
        _row(data),
        owner="qa-e2e",
        task="Q301",
        level="e2e",
        target="msw",
        unblocked_by="FE merge",
        test="qa/e2e/specs/work.pw.ts › a work scenario",
    )
    assert _check_map(data, tmp_path, spec_dir=spec_dir) == []


def test_check_map_rule_1_ignores_bold_text_that_is_not_a_scenario_line(
    tmp_path,
):  # clause: Q102-R1-PROSE
    decoys = (
        "1. **Note**: a numbered line whose bold is not a scenario id.\n"
        "- **AS-ID-07** is named in a bullet, not a scenario line.\n"
        "See **AS-ID-08** for the rule; it is prose.\n"
    )
    spec_dir = _spec_dir(tmp_path, SPEC_BODY + decoys)
    assert _check_map(_base(), tmp_path, spec_dir=spec_dir) == []


def test_check_map_rule_1_reads_only_spec_files_not_other_markdown(
    tmp_path,
):  # clause: Q102-R1-GLOB
    spec_dir = _spec_dir(tmp_path, SPEC_BODY, {"notes.md": "1. **AS-ID-09** — not a spec file.\n"})
    assert _check_map(_base(), tmp_path, spec_dir=spec_dir) == []


def test_check_map_rule_1_duplicate_map_key_is_a_failure_not_silently_kept(
    tmp_path,
):  # clause: Q102-R1-DUP
    _assert_only_rule(_check("bad-r1-duplicate.yaml"), 1, "AS-ID-01")


# Rule 2: each field's allowed set, one rejection per wrong value.


@pytest.mark.parametrize("level", ["contract", "e2e", "cli", "adversarial", "operations", "exit"])
def test_check_map_rule_2_accepts_each_allowed_level(tmp_path, level):  # clause: Q102-R2-LEVEL
    data = _base()
    _row(data)["level"] = level
    assert _check_map(data, tmp_path) == []


@pytest.mark.parametrize("level", ["unit", "Contract", "", "e2e-ish"])
def test_check_map_rule_2_rejects_a_level_outside_the_allowed_set(
    tmp_path, level
):  # clause: Q102-R2-LEVEL
    data = _base()
    _row(data)["level"] = level
    _assert_only_rule(_check_map(data, tmp_path), 2, "AS-ID-01")


@pytest.mark.parametrize("owner", SEATS)
def test_check_map_rule_2_accepts_each_qa_seat(tmp_path, owner):  # clause: Q102-R2-OWNER
    data = _base()
    _row(data)["owner"] = owner
    assert _check_map(data, tmp_path) == []


@pytest.mark.parametrize("owner", ["qa-cto", "QA-plan", "qa-", "qa-chaos", "plan"])
def test_check_map_rule_2_rejects_an_owner_that_is_not_a_seat(
    tmp_path, owner
):  # clause: Q102-R2-OWNER
    data = _base()
    _row(data)["owner"] = owner
    _assert_only_rule(_check_map(data, tmp_path), 2, "AS-ID-01")


@pytest.mark.parametrize("task", ["Q203", "Q101", "Q905", "Q301"])
def test_check_map_rule_2_accepts_a_q_id(tmp_path, task):  # clause: Q102-R2-TASK
    data = _base()
    _row(data)["task"] = task
    assert _check_map(data, tmp_path) == []


@pytest.mark.parametrize("task", ["203", "T203", "Q2031", "Q02", "q203", "Q2 03", "Q"])
def test_check_map_rule_2_rejects_a_task_that_is_not_a_q_id(tmp_path, task):  # clause: Q102-R2-TASK
    data = _base()
    _row(data)["task"] = task
    _assert_only_rule(_check_map(data, tmp_path), 2, "AS-ID-01")


@pytest.mark.parametrize("target", ["stub", "msw", "stack", "ci", ["stub", "ci"], ["msw"]])
def test_check_map_rule_2_accepts_each_target_as_scalar_or_list(
    tmp_path, target
):  # clause: Q102-R2-TARGET
    data = _base()
    _row(data)["target"] = target
    assert _check_map(data, tmp_path) == []


@pytest.mark.parametrize(
    "target",
    ["local", "Stub", "stub, ci", [], ["stub", "local"], ""],  # clause: Q102-R2-TARGET
)
def test_check_map_rule_2_rejects_a_target_outside_the_allowed_set(
    tmp_path, target
):  # clause: Q102-R2-TARGET
    data = _base()
    _row(data)["target"] = target
    _assert_only_rule(_check_map(data, tmp_path), 2, "AS-ID-01")


@pytest.mark.parametrize("unblocked_by", ["none", "FE merge", "T117", "T423, T901"])
def test_check_map_rule_2_accepts_each_legal_unblocked_by_form(
    tmp_path, unblocked_by
):  # clause: Q102-R2-UNBLOCK
    data = _base()
    _row(data)["unblocked_by"] = unblocked_by
    assert _check_map(data, tmp_path) == []


@pytest.mark.parametrize("unblocked_by", ["fe merge", "None", None, "T42", "Q101", "none, T423"])
def test_check_map_rule_2_rejects_a_malformed_unblocked_by(
    tmp_path, unblocked_by
):  # clause: Q102-R2-UNBLOCK
    # Judgment, flagged: `none` mixed with a T-id is malformed; the spec allows one form per row.
    data = _base()
    _row(data)["unblocked_by"] = unblocked_by
    _assert_only_rule(_check_map(data, tmp_path), 2, "AS-ID-01")


def test_check_map_rule_2_rejects_a_t_id_absent_from_tasks_be_when_present(
    tmp_path,
):  # clause: Q102-R2-TID
    data = _base()
    _row(data)["unblocked_by"] = "T423, T777"
    _assert_only_rule(_check_map(data, tmp_path), 2, "AS-ID-01")


def test_check_map_rule_2_accepts_each_legal_test_shape(tmp_path):  # clause: Q102-R2-TEST
    data = _base()
    _row(data)["test"] = "qa/e2e/specs/shell.pw.ts › anonymous browser gets 401"
    _row(data, "AS-RUN-01")["test"] = "python -m tests.qa_track.test_isolation"
    assert _check_map(data, tmp_path) == []  # node id (AS-ID-02 in good), pw title, python -m


@pytest.mark.parametrize(
    "test",
    [
        "tests/qa_track/test_isolation.py",  # a file, not a node id
        "see the manual",
        "qa/e2e/specs/shell.pw.ts > anonymous browser gets 401",  # ASCII '>' is not the separator
        "tests/qa_track/test_isolation.py::",  # empty node name
        "python tests/qa_track/test_isolation.py",  # no -m
        "python -m",
    ],
)
def test_check_map_rule_2_rejects_an_illegal_test_shape(tmp_path, test):  # clause: Q102-R2-TEST
    data = _base()
    _row(data)["test"] = test
    _assert_only_rule(_check_map(data, tmp_path), 2, "AS-ID-01")


@pytest.mark.parametrize("field", ["level", "owner", "task", "target", "unblocked_by", "test"])
def test_check_map_rule_2_flags_a_row_missing_a_field_once(
    tmp_path, field
):  # clause: Q102-R2-MISSING
    data = _base()
    del _row(data)[field]
    failures = _check_map(data, tmp_path)
    _assert_only_rule(failures, 2, "AS-ID-01")
    assert len(failures) == 1, failures


def test_check_map_rule_2_flags_an_unknown_field_as_a_typo_would_be(
    tmp_path,
):  # clause: Q102-R2-UNKNOWN
    # Judgment, flagged: an unknown key (here a typo of unblocked_by) is refused, not ignored.
    data = _base()
    _row(data)["unblock_by"] = "none"
    _assert_only_rule(_check_map(data, tmp_path), 2, "AS-ID-01")


# Rule 3: a QA traceability row needs a requirement row.
#
# Comment only, not pinned (ambiguous, see the report): the rule is one-directional. A requirement
# row that no traceability row names with QA-n is not required to fail; the map's 19 requirement
# rows (Q103) are checked by count at Q103, not here.


# Rule 4: exactly M0-M10, no gaps, no extras, no duplicates.


def test_check_map_rule_4_flags_an_extra_milestone_m11(tmp_path):  # clause: Q102-R4-EXTRA
    _assert_only_rule(_check("bad-r4-extra.yaml"), 4, "M11")


def test_check_map_rule_4_flags_a_milestone_keyed_twice(tmp_path):  # clause: Q102-R4-DUP
    _assert_only_rule(_check("bad-r4-duplicate.yaml"), 4, "M3")


@pytest.mark.parametrize("key", ["m3", "M03", "milestone-3"])
def test_check_map_rule_4_rejects_a_milestone_key_that_is_not_exactly_m_n(
    tmp_path, key
):  # clause: Q102-R4-SHAPE
    data = _base()
    data["milestones"][key] = data["milestones"].pop("M3")
    failures = _check_map(data, tmp_path)
    assert any(line.startswith("rule 4:") for line in failures), failures
    assert all(line.startswith("rule 4:") for line in failures), failures


# Rule 5 (strict): cited tests resolve against a root the test controls.


def _strict_root(tmp_path: Path, *, pw_title: str | None = "anonymous browser gets 401") -> Path:
    test_file = tmp_path / "tests" / "qa_track" / "test_isolation.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(TEST_SOURCE, encoding="utf-8")
    if pw_title is not None:
        pw = tmp_path / "qa" / "e2e" / "specs" / "shell.pw.ts"
        pw.parent.mkdir(parents=True)
        pw.write_text(f"test('{pw_title}', async () => {{}});\n", encoding="utf-8")
    return tmp_path


def _strict_base() -> dict:
    data = _base()
    _row(data)["test"] = (
        "tests/qa_track/test_isolation.py::test_isolation_qa_stack_marker_is_registered_in_pyproject"
    )
    return data


def test_check_map_rule_5_strict_accepts_a_parametrized_node_id_whose_base_exists(
    tmp_path,
):  # clause: Q102-R5-PARAM
    root = _strict_root(tmp_path)
    data = _strict_base()
    _row(data, "AS-ID-02")["test"] = (
        "tests/qa_track/test_isolation.py::"
        "test_isolation_conftest_lets_the_fast_tier_collect_on_the_stub_target[1]"
    )
    assert _check_map(data, tmp_path, strict=True, root=root) == []


def test_check_map_rule_5_strict_accepts_a_class_method_node_id(tmp_path):  # clause: Q102-R5-CLASS
    root = _strict_root(tmp_path)
    data = _strict_base()
    _row(data, "AS-ID-02")["test"] = "tests/qa_track/test_isolation.py::TestGroup::test_member"
    assert _check_map(data, tmp_path, strict=True, root=root) == []


@pytest.mark.parametrize(
    "test",
    [
        "tests/qa_track/test_isolation.py::test_isolation_conftest_lets_the_fast_tier_collect_missing",
        "tests/qa_track/test_isolation.py::TestGroup::test_absent",
    ],
)
def test_check_map_rule_5_strict_flags_a_node_whose_file_exists_but_name_does_not(
    tmp_path, test
):  # clause: Q102-R5-NAME
    root = _strict_root(tmp_path)
    data = _strict_base()
    _row(data, "AS-ID-02")["test"] = test
    _assert_only_rule(_check_map(data, tmp_path, strict=True, root=root), 5, "AS-ID-02")


def test_check_map_rule_5_strict_accepts_a_playwright_title_present_in_its_file(
    tmp_path,
):  # clause: Q102-R5-PW
    root = _strict_root(tmp_path)
    data = _base()
    _row(data)["test"] = "qa/e2e/specs/shell.pw.ts › anonymous browser gets 401"
    _row(data, "AS-ID-02")["test"] = (
        "tests/qa_track/test_isolation.py::test_isolation_conftest_lets_the_fast_tier_collect_on_the_stub_target[1]"
    )
    _row(data, "AS-RUN-01")["test"] = "python -m tests.qa_track.test_isolation"
    assert _check_map(data, tmp_path, strict=True, root=root) == []


def test_check_map_rule_5_strict_flags_a_playwright_title_absent_from_its_file(
    tmp_path,
):  # clause: Q102-R5-PW
    root = _strict_root(tmp_path, pw_title="a different title")
    data = _base()
    _row(data)["test"] = "qa/e2e/specs/shell.pw.ts › anonymous browser gets 401"
    _row(data, "AS-ID-02")["test"] = (
        "tests/qa_track/test_isolation.py::test_isolation_conftest_lets_the_fast_tier_collect_on_the_stub_target[1]"
    )
    _row(data, "AS-RUN-01")["test"] = "python -m tests.qa_track.test_isolation"
    _assert_only_rule(_check_map(data, tmp_path, strict=True, root=root), 5, "AS-ID-01")


def test_check_map_rule_5_strict_flags_a_playwright_file_that_is_missing(
    tmp_path,
):  # clause: Q102-R5-PW
    root = _strict_root(tmp_path, pw_title=None)
    data = _base()
    _row(data)["test"] = "qa/e2e/specs/shell.pw.ts › anonymous browser gets 401"
    _row(data, "AS-ID-02")["test"] = (
        "tests/qa_track/test_isolation.py::test_isolation_conftest_lets_the_fast_tier_collect_on_the_stub_target[1]"
    )
    _row(data, "AS-RUN-01")["test"] = "python -m tests.qa_track.test_isolation"
    _assert_only_rule(_check_map(data, tmp_path, strict=True, root=root), 5, "AS-ID-01")


def test_check_map_rule_5_strict_flags_a_python_m_module_that_is_missing(
    tmp_path,
):  # clause: Q102-R5-MODULE
    _assert_only_rule(_check("bad-r5-module.yaml", strict=True), 5, "AS-RUN-01")
    assert _check("bad-r5-module.yaml", strict=False) == []


def test_check_map_rule_5_non_strict_never_resolves_against_the_root(
    tmp_path,
):  # clause: Q102-R5-NONSTRICT
    empty_root = tmp_path / "empty"
    empty_root.mkdir()
    assert _check_map(_base(), tmp_path, strict=False, root=empty_root) == []


# CLI: unknown flags, a missing or absent map, and an unparsable map fail with a message, never a
# traceback.


def test_check_map_cli_refuses_an_unknown_flag_without_a_traceback():  # clause: Q102-CLI-FLAG
    result = _cli(*_cli_args("good.yaml", "--bogus"))
    assert result.returncode != 0
    assert "Traceback" not in result.stdout + result.stderr


def test_check_map_cli_refuses_a_missing_map_argument_without_a_traceback():  # clause: Q102-CLI-MISSING  # noqa: E501
    result = _cli("--spec-dir", str(SPEC_SET), "--decision", str(DECISION))
    assert result.returncode != 0
    assert "Traceback" not in result.stdout + result.stderr


def test_check_map_cli_refuses_an_absent_map_path_without_a_traceback(
    tmp_path,
):  # clause: Q102-CLI-ABSENT
    result = _cli(*_cli_args(str(tmp_path / "absent.yaml")))
    assert result.returncode != 0
    assert "Traceback" not in result.stdout + result.stderr


def test_check_map_cli_reports_an_unparsable_map_as_red_without_a_traceback():  # clause: Q102-CLI-YAML  # noqa: E501
    result = _cli(*_cli_args("bad-yaml-unparsable.yaml"))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "Traceback" not in result.stdout + result.stderr


# Determinism: one line per defect, sorted, stable across runs, each naming its rule and row.


def test_check_map_failure_lines_are_one_per_defect_naming_rule_and_row():  # clause: Q102-DET-ONE
    lines = _check("bad-multi.yaml")
    assert len(lines) == 2, lines
    assert any(line.startswith("rule 1:") and "AS-ID-02" in line for line in lines), lines
    assert any(line.startswith("rule 2:") and "AS-RUN-01" in line for line in lines), lines


def test_check_map_failure_lines_are_sorted_and_identical_across_runs():  # clause: Q102-DET-STABLE
    first = _check("bad-multi.yaml")
    assert first == sorted(first), first
    assert _check("bad-multi.yaml") == first


def test_check_map_cli_prints_the_same_lines_as_the_api_for_the_same_map():  # clause: Q102-DET-CLI
    lines = _check("bad-multi.yaml")
    result = _cli(*_cli_args("bad-multi.yaml"))
    assert result.returncode == 1
    output = result.stdout + result.stderr
    for line in lines:
        assert line in output, (line, output)
