"""Q608 unit tests: the exit runner's composition, sequential execution and record.

Fast tier, no browser, no stack, no live session: `build_sessions` is driven
on the real milestones table plus synthetic variants, and `main` is run with
`run_session` and the verification path monkeypatched — the runner composes
existing files and never executes anything here. qa-verification.md itself
waits for live execution; the tests write it to a tmp path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.qa_track.exit import run_exit

REAL_MILESTONES = yaml.safe_load(run_exit.MILESTONES.read_text(encoding="utf-8"))


def _synthetic(extra_m10: bool = True) -> dict[str, Any]:
    """A small table: M0 has a node and a command proof; M5 repeats M0's node; M10 names the
    split-only task."""
    table: dict[str, Any] = {
        "milestones": {
            "M0": {
                "proofs": [
                    {
                        "task": "Q606",
                        "stage": "QA-6",
                        "clauses": ["PAR-01"],
                        "node": "tests/qa_track/exit/test_milestone_own.py::test_as_par_01",
                    },
                    {
                        "task": "Q206",
                        "stage": "QA-2",
                        "clauses": ["PAR-02"],
                        "command": "python -m tests.qa_track.exit.replay_digest --compare v1 HEAD",
                    },
                ]
            },
            "M5": {
                "proofs": [
                    {
                        "task": "Q601",
                        "stage": "QA-6",
                        "clauses": ["EXIT1-01"],
                        "node": "tests/qa_track/exit/test_milestone_own.py::test_as_par_01",
                    }
                ]
            },
        }
    }
    if extra_m10:
        table["milestones"]["M10"] = {
            "proofs": [
                {
                    "task": "Q509",
                    "stage": "QA-5",
                    "clauses": ["HYB-01"],
                    "node": "tests/qa_track/operations/test_split_plane.py::test_as_hyb_05",
                }
            ]
        }
    return table


# --- build_sessions: order, numbering, kinds, the topology rules ---------------------------------


def test_build_sessions_orders_the_real_milestones_by_number() -> None:
    sessions = run_exit.build_sessions(REAL_MILESTONES, "single")
    milestones = [session.milestone for session in sessions]
    m_only = [m for m in milestones if m.startswith("M")]
    numbers = [int(m.lstrip("M")) for m in m_only]
    assert numbers == sorted(numbers), milestones
    assert milestones[-1] == "QA-6", "the reconstruction closes the run (Q607)"
    assert sessions[0].number == 1 and sessions[-1].number == len(sessions)


def test_build_sessions_records_a_repeat_against_its_first_appearance() -> None:
    table = _synthetic()
    table["milestones"]["M5"]["proofs"][0]["node"] = (
        "tests/qa_track/exit/test_milestone_own.py::test_as_par_01"
    )
    sessions = run_exit.build_sessions(table, "single")
    repeats = [session for session in sessions if session.repeat_of is not None]
    assert len(repeats) == 1
    assert repeats[0].milestone == "M5"
    m0_node = next(s for s in sessions if s.task == "Q606" and s.kind == "pytest")
    assert repeats[0].repeat_of == m0_node.number


def test_build_sessions_defers_the_split_task_on_single_topology() -> None:
    sessions = run_exit.build_sessions(_synthetic(), "single")
    deferred = [session for session in sessions if session.task == "Q509"]
    assert len(deferred) == 1
    assert deferred[0].skip_reason is not None
    assert "--topology split" in deferred[0].skip_reason


def test_build_sessions_includes_the_split_task_on_split_topology() -> None:
    sessions = run_exit.build_sessions(_synthetic(), "split")
    deferred = [session for session in sessions if session.task == "Q509"]
    assert len(deferred) == 1
    assert deferred[0].skip_reason is None


def test_build_sessions_marks_the_command_and_the_node_proofs(tmp_path: Path) -> None:
    sessions = run_exit.build_sessions(_synthetic(), "single")
    command = next(s for s in sessions if s.task == "Q206")
    assert (
        command.kind == "command"
        and command.argv[:2]
        == [
            "python",
            "-m",
        ]
        or command.argv[0].endswith("python")
    )
    node = next(s for s in sessions if s.task == "Q606")
    assert node.kind == "pytest" and node.node_file is not None
    assert node.node_file.name == "test_milestone_own.py"


# --- main --dry-run: lists the sessions, runs nothing -------------------------------------------


def test_main_dry_run_lists_the_real_sessions_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    record = tmp_path / "qa-verification.md"
    monkeypatch.setattr(run_exit, "VERIFICATION", record)
    status = run_exit.main(["--dry-run", "--topology", "single"])
    out = capsys.readouterr().out
    assert status == run_exit.driver.EXIT_OK
    assert not record.exists(), "a dry run writes nothing"
    sessions = run_exit.build_sessions(REAL_MILESTONES, "single")
    for session in sessions:
        assert session.task in out
    deferred = [s for s in sessions if s.skip_reason]
    for session in deferred:
        assert str(session.skip_reason) in out


# --- main: sequential execution through a scripted run_session ----------------------------------


@pytest.fixture
def scripted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Run main with run_session scripted and the record redirected to tmp."""
    record = tmp_path / "qa-verification.md"
    monkeypatch.setattr(run_exit, "VERIFICATION", record)
    calls: list[run_exit.Session] = []
    state: dict[str, Any] = {"returncode": 0}

    def fake_run_session(session: run_exit.Session) -> run_exit.Outcome:
        if session.skip_reason:  # mirror the real gate: a deferred task is not executed
            return run_exit.Outcome(run_exit.RESULT_NOT_RUN, session.skip_reason, 0.0, None)
        calls.append(session)
        return run_exit.Outcome(
            run_exit.RESULT_PASS if state["returncode"] == 0 else run_exit.RESULT_FAIL,
            "scripted",
            0.0,
            state["returncode"],
        )

    monkeypatch.setattr(run_exit, "run_session", fake_run_session)
    return {"record": record, "calls": calls, "state": state}


def test_main_runs_every_session_once_in_order_and_records_the_outcome(
    tmp_path: Path, scripted: dict[str, Any]
) -> None:
    status = run_exit.main(["--topology", "single"])
    sessions = run_exit.build_sessions(REAL_MILESTONES, "single")
    executed = [s.number for s in scripted["calls"]]
    assert executed == [s.number for s in sessions if s.repeat_of is None and s.skip_reason is None]
    rows = (tmp_path / "qa-verification.md").read_text(encoding="utf-8")
    for session in sessions:
        assert session.task in rows
    assert status == run_exit.driver.EXIT_BLOCKED  # the deferred QA-5 task is NOT RUN


def test_main_names_a_failing_session_and_exits_nonzero(
    tmp_path: Path, scripted: dict[str, Any]
) -> None:
    scripted["state"]["returncode"] = 1
    status = run_exit.main(["--topology", "single"])
    rows = (tmp_path / "qa-verification.md").read_text(encoding="utf-8")
    assert status != run_exit.driver.EXIT_OK
    assert "FAIL" in rows


def test_main_skips_the_deferred_split_task_on_single_topology(
    tmp_path: Path, scripted: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    run_exit.main(["--topology", "single"])
    out = capsys.readouterr().out
    assert "Q509" in out and "split" in out  # noqa: F841 - record asserted via the tmp fixture
    assert all(s.task != "Q509" for s in scripted["calls"]), "the deferred task was executed"


def test_main_does_not_run_a_repeat_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    table = _synthetic(extra_m10=False)
    table["milestones"]["M5"]["proofs"][0]["node"] = (
        "tests/qa_track/exit/test_milestone_own.py::test_as_par_01"
    )
    (tmp_path / "milestones.yaml").write_text(yaml.safe_dump(table, sort_keys=False))
    monkeypatch.setattr(run_exit, "MILESTONES", tmp_path / "milestones.yaml")
    calls: list[str] = []

    def fake_run_session(session: run_exit.Session) -> run_exit.Outcome:
        calls.append(session.task)
        return run_exit.Outcome(run_exit.RESULT_PASS, "scripted", 0.0, None)

    monkeypatch.setattr(run_exit, "run_session", fake_run_session)
    status = run_exit.main(["--topology", "single"])
    executed = [s for s in calls if s.startswith("Q")]
    assert executed.count("Q606") == 1, f"the repeated node ran again: {executed}"
    assert status == run_exit.driver.EXIT_OK
