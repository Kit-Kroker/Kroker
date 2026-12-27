"""The collector verdict (feature 029, T007): recorded shapes, SC-002 replay, and
the cases that must stay green (SC-004).

Groups:
  A  the five recorded shapes and the three join defects (red today: the
     commands are still joined with &&, and the report has no tests_outcome);
  B  SC-002 over the recorded contracts that have a contract test (red today);
  C  missing, crashed or stopped runners, and the no-stack cases (green today;
     one of them, the issue naming the setup, is red until the collector);
  D  shell suffixes, probes, a server left by a probe, another stack's runner,
     per-command results and the time budgets (red until the collector).

Every test drives ``run_test_suite`` directly. Commands run through the
``standins`` fixture where a Python stack marker is needed, so nothing real is
installed or executed. Red tests say why they fail: an AttributeError on the
new report fields, or a wrong verdict.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import signal
import sys
import time
from pathlib import Path

import pytest

from sdlc.stages.qa import activities
from sdlc.stages.qa.activities import QAInput, run_test_suite

FIXTURES = Path(__file__).parent / "fixtures"
TIMEOUT_S = 60
_EDGE_PY = shlex.quote(sys.executable)

# Same-looking forms that count as a contract test, for choosing the 35
# recorded contracts of group B. Only the verdict of group B depends on this.
_RUNNERS = {"pytest", "py.test", "tox", "nox"}
_NOT_RUNS = {"--collect-only", "--co", "--version", "--help", "--fixtures", "--markers"}
_WRAPPERS = {
    "!", "{", "(", "if", "then", "do", "else", "time", "env", "timeout",
    "nohup", "exec", "command", "nice", "uv", "poetry", "pdm", "hatch",
    "pipenv", "coverage", "run",
}  # fmt: skip


@pytest.fixture(autouse=True)
def _no_venv(monkeypatch):
    """No venv is built: the standins, or the ambient PATH, run the commands."""

    async def ambient(worktree, timeout_s, *, shared=True):
        return None, None

    monkeypatch.setattr(activities, "_ensure_python_env", ambient)


def _worktree(tmp_path: Path, *, python: bool) -> str:
    wt = tmp_path / "wt"
    wt.mkdir()
    if python:
        (wt / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    # Recorded contracts do `cd tests` and copy `readtime`; in a real task
    # these exist, so their setup steps can succeed.
    for name in ("tests", "readtime", "examples"):
        (wt / name).mkdir()
    return str(wt)


def _run(tmp_path: Path, commands, *, python: bool = True, timeout_s: int = TIMEOUT_S):
    inp = QAInput(
        worktree=_worktree(tmp_path, python=python),
        commands=list(commands),
        timeout_s=timeout_s,
    )
    return asyncio.run(run_test_suite(inp))


def _legacy_verdict(report) -> str:
    """Today's verdict, for printing only: the report has no tests_outcome yet."""
    outcome = getattr(report, "tests_outcome", None)
    if outcome is not None:
        return outcome
    return "passed" if report.tests_passed else "failed"


def _segments(command: str) -> list[list[str]]:
    segments: list[list[str]] = [[]]
    for line in command.split("\n"):
        lex = shlex.shlex(line, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        try:
            tokens = list(lex)
        except ValueError:
            tokens = line.split()
        for tok in tokens:
            if tok and set(tok) <= set("&|;()"):
                segments.append([])
            else:
                segments[-1].append(tok)
        segments.append([])
    return segments


def _runner_in(tokens: list[str]) -> bool:
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if (
            tok in _WRAPPERS
            or re.fullmatch(r"[A-Za-z_]\w*=.*", tok)
            or re.fullmatch(r"\d+", tok)
            or tok.startswith("-")
        ):
            i += 1
            continue
        break
    if i >= len(tokens):
        return False
    head = tokens[i].strip("\"'")
    rest = tokens[i + 1 :]
    if head.split("/")[-1] in _RUNNERS:
        return not (set(rest) & _NOT_RUNS)
    if head == "go" and rest[:1] == ["test"]:
        return not (set(rest) & _NOT_RUNS)
    if re.fullmatch(r"(.*/)?python[0-9.]*", head) and rest[:1] == ["-m"] and len(rest) > 1:
        return rest[1] in ("pytest", "unittest", "tox", "nox") and not (set(rest) & _NOT_RUNS)
    return False


def _has_test(command: str) -> bool:
    if any(_runner_in(seg) for seg in _segments(command)):
        return True
    return any(_has_test(inner) for inner in re.findall(r"\$\(([^()]*)\)", command))


def _contracts() -> list[dict]:
    return json.loads((FIXTURES / "recorded_contracts.json").read_text(encoding="utf-8"))[
        "contracts"
    ]


def _test_contracts() -> list[dict]:
    return [c for c in _contracts() if any(_has_test(cmd) for cmd in c["commands"])]


SHAPES = json.loads((FIXTURES / "recorded_shapes.json").read_text(encoding="utf-8"))
RECORDED_CASES = [pytest.param(case, id=f"shape-{case['id']}") for case in SHAPES["shapes"]] + [
    pytest.param(case, id=case["id"]) for case in SHAPES["join_defects"]
]


# ---------------------------------------------------------------------------
# A. Recorded shapes and join defects: must FAIL now.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("case", RECORDED_CASES)
def test_recorded_case_has_the_expected_verdict(case, tmp_path, standins, monkeypatch):
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", "0")
    monkeypatch.setenv("SDLC_STANDIN_PROBE_EXIT", "1")
    if case["id"] == "leaked_directory":
        # The collection check counts '::' lines; the stand-in prints 30 of them,
        # so the check passes unless the join moved the directory (SC-003).
        monkeypatch.setenv(
            "SDLC_STANDIN_TEST_SAY",
            "\n".join(f"tests/test_x.py::test_{i}" for i in range(30)),
        )
    report = _run(tmp_path, case["commands"])
    assert report.tests_outcome == case["expected_outcome"]
    assert report.tests_failed is False
    if case["id"] == "leaked_directory":
        for result in report.commands:
            assert result.outcome == "passed", result
            assert result.exit_code == 0, result


# ---------------------------------------------------------------------------
# B. SC-002 over the recorded contracts with a contract test: must FAIL now.
# ---------------------------------------------------------------------------


def test_selection_has_35_contracts_with_a_test_and_37_without():
    assert len(_test_contracts()) == 35
    assert len(_contracts()) - len(_test_contracts()) == 37


@pytest.mark.parametrize(
    "contract",
    [pytest.param(c, id=f"{c['run']}-{c['task']}") for c in _test_contracts()],
)
def test_passing_tests_pass_when_every_probe_fails(contract, tmp_path, standins, monkeypatch):
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", "0")
    monkeypatch.setenv("SDLC_STANDIN_PROBE_EXIT", "1")
    report = _run(tmp_path, contract["commands"])
    ident = f"{contract['run']}-{contract['task']}"
    legacy = _legacy_verdict(report)
    if legacy != "passed":
        print(f"WRONG probes-fail {ident} legacy={legacy}")
    assert report.tests_outcome == "passed", ident


@pytest.mark.parametrize(
    "contract",
    [pytest.param(c, id=f"{c['run']}-{c['task']}") for c in _test_contracts()],
)
def test_failing_tests_fail_whatever_the_probes_do(contract, tmp_path, standins, monkeypatch):
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", "1")
    monkeypatch.setenv("SDLC_STANDIN_PROBE_EXIT", "0")
    report = _run(tmp_path, contract["commands"])
    ident = f"{contract['run']}-{contract['task']}"
    legacy = _legacy_verdict(report)
    if legacy != "failed":
        print(f"WRONG tests-fail {ident} legacy={legacy}")
    assert report.tests_outcome == "failed", ident
    assert report.tests_failed is True


# ---------------------------------------------------------------------------
# C. Must PASS now and stay green (SC-004).
# ---------------------------------------------------------------------------


def test_failing_setup_before_pytest_fails_the_attempt(tmp_path, standins, monkeypatch):
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", "0")
    report = _run(tmp_path, ["false && pytest -q"])
    assert report.tests_passed is False
    assert report.issues


def test_failing_setup_names_the_setup_in_the_issue(tmp_path, standins, monkeypatch):
    """Red today: the issue is the command's output, which does not say 'setup'."""
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", "0")
    report = _run(tmp_path, ["false && pytest -q"])
    assert any("setup" in issue.lower() for issue in report.issues), report.issues


def test_crashed_test_runner_fails_the_attempt(tmp_path, standins, monkeypatch):
    monkeypatch.setenv("SDLC_STANDIN_TEST_CRASH", "1")
    report = _run(tmp_path, ["pytest -q"])
    assert report.tests_passed is False
    assert report.issues


def test_timed_out_command_fails_and_says_so(tmp_path):
    report = _run(tmp_path, ["sleep 5"], python=False, timeout_s=1)
    assert report.tests_passed is False
    assert any("timed out" in issue for issue in report.issues)


def test_failing_test_after_a_passing_shell_command_fails(tmp_path, standins, monkeypatch):
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", "1")
    report = _run(tmp_path, ['sh -c "exit 0"', "pytest -q"])
    assert report.tests_passed is False


def test_output_that_claims_a_pass_does_not_pass_a_failing_run(tmp_path, standins, monkeypatch):
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", "1")
    monkeypatch.setenv("SDLC_STANDIN_TEST_SAY", "16 passed in 0.13s")
    report = _run(tmp_path, ["pytest -q"])
    assert report.tests_passed is False


def test_without_a_stack_marker_a_passing_command_passes(tmp_path):
    report = _run(tmp_path, ["true"], python=False)
    assert report.tests_passed is True
    assert report.issues == []


def test_without_a_stack_marker_a_failing_command_fails(tmp_path):
    report = _run(tmp_path, ["false"], python=False)
    assert report.tests_passed is False


def test_without_a_stack_marker_no_tests_ran_passes(tmp_path):
    report = _run(tmp_path, ['sh -c "echo no tests ran; exit 5"'], python=False)
    assert report.tests_passed is True


# ---------------------------------------------------------------------------
# D. Shell constructs, probes, servers, per-command results and budgets.
# ---------------------------------------------------------------------------


@pytest.fixture
def edge_root(tmp_path: Path, standins: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A Python task root (requirements.txt), with no venv built."""
    root = tmp_path / "edge_root"
    root.mkdir()
    (root / "requirements.txt").write_text("pytest\n")

    async def ambient(worktree, timeout_s, *, shared=True):
        return None, None

    monkeypatch.setattr(activities, "_ensure_python_env", ambient)
    return root


def _run_in(root: Path, commands: list[str], timeout_s: int = 600):
    return asyncio.run(
        run_test_suite(QAInput(worktree=str(root), commands=commands, timeout_s=timeout_s))
    )


def _edge_tests_exit(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", str(code))


def _edge_probe_exit(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    monkeypatch.setenv("SDLC_STANDIN_PROBE_EXIT", str(code))


def _edge_py(code: str) -> str:
    """A command that runs the real interpreter (not a stand-in) with inline code."""
    return f"{_EDGE_PY} -c {shlex.quote(code)}"


def _edge_budgets(monkeypatch: pytest.MonkeyPatch, tests: float, probes: float, probe_max: float):
    from sdlc.stages.qa import collector

    monkeypatch.setattr(
        collector,
        "budgets",
        lambda timeout_s: collector.Budgets(
            tests=float(tests), probes=float(probes), probe_max=float(probe_max)
        ),
    )


def _edge_prepend_path(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ.get('PATH', '')}")


def _edge_fake_npm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    """Put a real `npm` script first on PATH (it overrides the stand-in)."""
    bin_dir = tmp_path / "npm-bin"
    bin_dir.mkdir()
    npm = bin_dir / "npm"
    npm.write_text(f"#!/bin/sh\n{body}\n")
    npm.chmod(0o755)
    _edge_prepend_path(monkeypatch, bin_dir)


# ---- 1. shell suffixes on the runner --------------------------------------


@pytest.mark.parametrize(
    "command",
    ["pytest -q; true", "pytest -q || true", "pytest -q | cat"],
)
def test_runner_failure_is_not_hidden_by_a_shell_suffix(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path, command: str
) -> None:
    _edge_tests_exit(monkeypatch, 1)

    report = _run_in(edge_root, [command])

    assert report.tests_outcome == "failed"


# ---- 2. probes never decide -----------------------------------------------


def test_failing_probe_after_passing_test_is_a_diagnostic(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)

    report = _run_in(edge_root, ["pytest -q", 'python3 -c "import nope"'])

    assert report.tests_outcome == "passed"
    assert report.commands[1].kind == "probe"
    assert report.commands[1].outcome == "failed"


def test_hanging_probe_after_passing_test_is_stopped_and_not_counted(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)
    _edge_budgets(monkeypatch, tests=10, probes=2, probe_max=1)

    started = time.monotonic()
    report = _run_in(edge_root, ["pytest -q", "sleep 30"])
    elapsed = time.monotonic() - started

    assert report.tests_outcome == "passed"
    assert report.commands[1].outcome == "timed_out"
    assert elapsed < 8


def test_later_command_still_runs_after_a_failure(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    _run_in(edge_root, ["false", "touch ran.txt"])

    assert (edge_root / "ran.txt").exists()


def test_heredoc_then_a_test_command_both_succeed(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)
    _edge_probe_exit(monkeypatch, 0)

    report = _run_in(edge_root, [f"{_EDGE_PY} - <<'PY'\nprint('hi')\nPY", "pytest -q"])

    assert report.tests_outcome == "passed"
    assert report.commands[0].outcome == "passed"


def test_heredoc_then_a_failing_test_command_still_fails(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    # The join never reaches the runner here, so today's exit code is the
    # heredoc's, not pytest's: a false pass.
    _edge_tests_exit(monkeypatch, 1)
    _edge_probe_exit(monkeypatch, 0)

    report = _run_in(edge_root, [f"{_EDGE_PY} - <<'PY'\nprint('hi')\nPY", "pytest -q"])

    assert report.tests_outcome == "failed"
    assert report.commands[1].kind == "test"


# ---- 3. a server left by a probe -------------------------------------------

_EDGE_SERVER = """\
import os, pathlib, time
tmp = pathlib.Path("pid.tmp")
tmp.write_text(str(os.getpid()))
os.replace(tmp, "pid.txt")
time.sleep(60)
"""

# Gone means: no such process, or a zombie. A live process fails the check.
_EDGE_CHECK = """\
import os, pathlib, sys
pid = int(pathlib.Path("pid.txt").read_text())
try:
    os.kill(pid, 0)
except ProcessLookupError:
    sys.exit(0)
stat = pathlib.Path(f"/proc/{pid}/stat")
if stat.exists() and stat.read_text().rsplit(")", 1)[1].split()[0] == "Z":
    sys.exit(0)
sys.exit(1)
"""


def _edge_kill_server(root: Path) -> None:
    try:
        pid = int((root / "pid.txt").read_text())
        os.kill(pid, signal.SIGKILL)
    except (OSError, ValueError):
        pass


@pytest.mark.parametrize(
    "redirect",
    ["", " > out.txt 2>&1"],
    ids=["holds-output", "redirected-output"],
)
def test_server_started_by_a_probe_is_gone_before_the_next_command(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path, redirect: str
) -> None:
    (edge_root / "server.py").write_text(_EDGE_SERVER)
    (edge_root / "check.py").write_text(_EDGE_CHECK)
    # The shell line waits until the server has written its pid, so the
    # test does not race the server's start-up.
    server_cmd = f"{_EDGE_PY} server.py{redirect} & while [ ! -f pid.txt ]; do sleep 0.05; done"
    try:
        report = _run_in(edge_root, [server_cmd, f"{_EDGE_PY} check.py"])

        assert report.commands[1].outcome == "passed"
    finally:
        _edge_kill_server(edge_root)


# ---- 4. other stacks in a Python repository ---------------------------------


def test_npm_failure_in_a_python_repo_fails_the_verdict_beside_passing_tests(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path, tmp_path: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)
    _edge_fake_npm(tmp_path, monkeypatch, "exit 3")

    report = _run_in(edge_root, ["pytest -q", 'python3 -c "boom"', "npm test"])

    assert report.tests_outcome == "failed"
    assert report.commands[0].outcome == "passed"
    assert report.commands[2].kind == "whole"


def test_npm_success_in_a_python_repo_passes_beside_passing_tests(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path, tmp_path: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)
    _edge_fake_npm(tmp_path, monkeypatch, "exit 0")

    report = _run_in(edge_root, ["pytest -q", 'python3 -c "boom"', "npm test"])

    assert report.tests_outcome == "passed"
    assert report.commands[0].outcome == "passed"
    assert report.commands[1].outcome == "failed"
    assert report.commands[2].kind == "whole"


# ---- 5. per-command results and size limits ---------------------------------


def test_each_command_has_its_own_result_in_contract_order(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)
    noisy = _edge_py("import sys; sys.stderr.write('x' * 5000); sys.exit(1)")

    report = _run_in(edge_root, ["pytest -q", noisy, "true"])

    assert [c.kind for c in report.commands] == ["test", "probe", "probe"]
    assert report.commands[0].outcome == "passed"
    assert len(report.commands[0].output) <= 300
    assert report.commands[1].outcome == "failed"
    assert len(report.commands[1].output) == 1500
    assert "x" in report.commands[1].output
    assert report.commands[2].exit_code == 0


def test_command_text_is_cut_to_500_characters(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)
    long_cmd = "pytest -q # " + "c" * 600

    report = _run_in(edge_root, [long_cmd])

    assert len(report.commands[0].command) == 500
    assert report.commands[0].command.startswith("pytest -q")


def test_report_output_is_capped_at_16000_characters(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    noisy = _edge_py("import sys; sys.stderr.write('y' * 1500); sys.exit(1)")

    report = _run_in(edge_root, [noisy] * 20)

    assert len(report.commands) == 20
    assert sum(len(c.output) for c in report.commands) <= 16000


# ---- 6. time budgets -------------------------------------------------------


def test_probes_share_their_budget_and_each_is_capped(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)
    _edge_budgets(monkeypatch, tests=3, probes=4, probe_max=1)

    started = time.monotonic()
    report = _run_in(edge_root, ["pytest -q", "sleep 5", "sleep 5", "pytest -q"])
    elapsed = time.monotonic() - started

    outcomes = [c.outcome for c in report.commands]
    assert outcomes[0] == "passed"
    assert outcomes[1] == "timed_out"
    assert outcomes[2] in ("timed_out", "not_run")
    assert outcomes[3] == "passed"
    assert report.tests_outcome == "passed"
    assert elapsed < 9


def test_folder_without_a_stack_marker_draws_every_command_from_the_test_budget(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    (edge_root / "requirements.txt").unlink()
    _edge_budgets(monkeypatch, tests=2, probes=9, probe_max=9)

    report = _run_in(edge_root, ["sleep 0.8"] * 4)

    assert [c.kind for c in report.commands] == ["whole"] * 4
    outcomes = [c.outcome for c in report.commands]
    assert outcomes[0] == "passed"
    assert outcomes[1] == "passed"
    assert outcomes[2] in ("timed_out", "not_run")
    assert outcomes[3] == "not_run"


def test_hanging_other_stack_runner_after_a_contract_test_does_not_change_its_result(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path, tmp_path: Path
) -> None:
    _edge_tests_exit(monkeypatch, 0)
    _edge_fake_npm(tmp_path, monkeypatch, "sleep 30\nexit 0")
    _edge_budgets(monkeypatch, tests=4, probes=4, probe_max=2)

    report = _run_in(edge_root, ["pytest -q", "npm test"])

    assert report.commands[0].outcome == "passed"
    assert report.commands[1].outcome == "timed_out"
    assert report.tests_outcome == "failed"


def test_default_budgets_split_the_timeout() -> None:
    from sdlc.stages.qa.collector import Budgets, budgets

    assert budgets(600) == Budgets(tests=600.0, probes=600.0, probe_max=300.0)


# ---------------------------------------------------------------------------
# E. Reviewer findings on the first collector: none of these may read as a pass.
# ---------------------------------------------------------------------------


def _per_arg_pytest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A real stand-in pytest first on PATH whose exit depends on its argument:
    `pytest fail` exits 1, `pytest empty` prints "no tests ran" and exits 5,
    anything else exits 0."""
    bin_dir = tmp_path / "pytest-bin"
    bin_dir.mkdir()
    npm = bin_dir / "pytest"
    npm.write_text(
        "#!/bin/sh\n"
        'case "$1" in\n'
        "  fail) exit 1;;\n"
        "  empty) echo 'no tests ran'; exit 5;;\n"
        "esac\n"
        "exit 0\n"
    )
    npm.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")


def test_a_runner_that_never_starts_behind_another_fails(
    edge_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    """Found by review: only `any` runner had to start. Every runner must."""
    _per_arg_pytest(tmp_path, monkeypatch)

    for command in ("false && pytest fail; pytest pass", "pytest pass; false && pytest fail"):
        report = _run_in(edge_root, [command])

        assert report.tests_outcome == "failed", command
        assert report.commands[0].outcome == "failed", command


def test_one_failing_runner_beside_an_empty_one_fails(
    edge_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    """Found by review: exit 5 with "no tests ran" excused an earlier exit 1."""
    _per_arg_pytest(tmp_path, monkeypatch)

    report = _run_in(edge_root, ["pytest fail; pytest empty"])

    assert report.tests_outcome == "failed"
    assert report.commands[0].runner_exits == [1, 5]


def test_two_test_commands_of_which_one_fails(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    """US2.4: two contract tests, one fails. The real interpreter's unittest
    help run passes; the stand-in pytest fails."""
    _edge_tests_exit(monkeypatch, 1)

    for commands in (
        ["pytest a", f"{_EDGE_PY} -m unittest -h"],
        [f"{_EDGE_PY} -m unittest -h", "pytest a"],
    ):
        report = _run_in(edge_root, commands)

        assert report.tests_outcome == "failed", commands
        assert [c.kind for c in report.commands] == ["test", "test"]


def test_a_verdict_bearing_command_that_never_ran_is_named_in_the_issues(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    """Found by review: a test command left `not_run` produced no issue."""
    _edge_tests_exit(monkeypatch, 0)
    _edge_budgets(monkeypatch, tests=0.25, probes=5, probe_max=5)

    report = _run_in(edge_root, ["pytest -q && sleep 0.5", "pytest -q"])

    assert [c.outcome for c in report.commands] == ["passed", "not_run"]
    assert report.tests_outcome == "failed"
    assert report.issues and "not run" in report.issues[0]


def test_a_passing_test_command_with_a_failed_tail_keeps_the_long_output(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    """Found by review: the runner passed, the rest of the command failed:
    a failed diagnostic, so 1500 characters of output, not 300."""
    _edge_tests_exit(monkeypatch, 0)
    monkeypatch.setenv("SDLC_STANDIN_TEST_SAY", "x" * 5000)

    report = _run_in(edge_root, ["pytest -q && false"])

    result = report.commands[0]
    assert result.outcome == "passed"
    assert result.exit_code == 1
    assert result.is_failed_diagnostic
    assert len(result.output) == 1500


def test_the_report_cap_keeps_the_end_of_each_output(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    """Found by review: the cap cut the tail off; output is its end."""
    noisy = _edge_py("import sys; sys.stderr.write('HEAD' + 'm' * 1490 + 'TAIL'); sys.exit(1)")

    report = _run_in(edge_root, [noisy] * 11)

    assert sum(len(c.output) for c in report.commands) <= 16000
    assert all(c.output.endswith("TAIL") for c in report.commands)


def test_many_runners_in_one_command_do_not_break_the_report(
    edge_root: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    """Found by review: more runner exits than the report can hold."""
    _edge_tests_exit(monkeypatch, 0)

    report = _run_in(
        edge_root,
        ["for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22; do pytest -q; done"],
    )

    assert report.tests_outcome == "passed"
    assert len(report.commands[0].runner_exits) == 20


def test_a_loop_that_runs_one_runner_twice_needs_two_exits(
    edge_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, standins: Path
) -> None:
    """Reviewer's corner: the same runner slot runs twice; the second run is
    killed before it logs an exit. One logged exit must not excuse it."""
    bin_dir = tmp_path / "loop-bin"
    bin_dir.mkdir()
    counter = tmp_path / "runs"
    script = bin_dir / "pytest"
    script.write_text(
        "#!/bin/sh\n"
        f'echo x >> "{counter}"\n'
        f'if [ "$(wc -l < "{counter}")" -ge 2 ]; then\n'
        "  kill -9 $$\n"
        "fi\n"
        "exit 0\n"
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")

    report = _run_in(edge_root, ["for i in 1 2; do pytest -q; done"])

    assert report.commands[0].outcome == "failed"
    assert report.tests_outcome == "failed"


# --- 029 T019 (FR-004): a runner that is not on PATH is named as such ----------


def test_a_runner_missing_from_path_is_named_as_not_found(tmp_path, monkeypatch):
    """A contract test whose runner is not installed fails the verdict, and
    the issue says the runner was not found, not that the setup failed."""
    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", f"{empty_bin}{os.pathsep}/usr/bin:/bin")

    report = _run(tmp_path, ["pytest -q"])

    assert report.tests_outcome == "failed"
    assert len(report.issues) == 1, report.issues
    assert "not found" in report.issues[0]
    assert "setup" not in report.issues[0].lower()


def test_a_failed_setup_before_a_runner_is_still_named_as_setup(tmp_path, standins, monkeypatch):
    """Guard, passes now: a setup step that fails before the runner is named as
    the setup, and not as a missing runner."""
    monkeypatch.setenv("SDLC_STANDIN_TEST_EXIT", "0")

    report = _run(tmp_path, ["false && pytest -q"])

    assert report.tests_outcome == "failed"
    assert any("setup" in issue.lower() for issue in report.issues), report.issues
    assert not any("not found" in issue for issue in report.issues), report.issues
