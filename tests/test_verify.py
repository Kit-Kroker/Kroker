"""verify.py must run everything CI runs.

A local "all gates pass" that CI then contradicts is worse than no script,
because it turns a check into false confidence. This test fails the moment
the two drift.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from scripts.verify import GATES, main

CI = Path(".github/workflows/ci.yml")


def _ci_commands() -> list[str]:
    """Every `run:` value in the workflow."""
    return [
        line.split("run:", 1)[1].strip()
        for line in CI.read_text(encoding="utf-8").splitlines()
        if re.match(r"\s+run:\s+\S", line)
    ]


def _gate_key(command: str) -> str:
    """What a command *does*, ignoring how it is launched.

    The first two non-flag tokens: enough to tell `ruff check` from
    `ruff format`, and insensitive to `python -m pytest -q` versus a bare
    `pytest` or `uv run --no-sync pytest`.
    """
    tokens = command.replace(sys.executable, "python").split()
    if tokens[:2] == ["uv", "run"]:
        tokens = tokens[2:]
    parts = [
        token
        for token in tokens
        if not token.startswith("-") and token not in ("python", "python3")
    ]
    return " ".join(parts[:2])


def test_every_ci_gate_is_in_verify():
    # `pip install`, `uv sync --frozen` and `npm ci` are setup, not gates:
    # verify.py runs in an already-installed tree (see _is_setup).
    missing = _missing_gates()
    assert not missing, f"CI runs {sorted(missing)} but scripts/verify.py does not"


def test_gates_are_ordered_cheapest_first():
    names = [name for name, _ in GATES]
    assert names.index("ruff") < names.index("mypy") < names.index("pytest")


# --- T031's three gates and two jobs: H01–H13, appended by qa-happy (T031) ---


def _is_setup(command: str) -> bool:
    """A run: line that installs what the tree needs and gates nothing (W12).

    `pip install` and `uv sync` install from a lock file; `npm ci` installs `node_modules/`
    from `package-lock.json`: the same kind of step. Nothing else that starts with `npm` is.
    """
    return command.startswith(("pip install", "uv sync")) or command == "npm ci"


def _missing_gates(commands: list[str] | None = None) -> set[str]:
    """The gate keys CI runs that scripts/verify.py does not. The real workflow's by default."""
    if commands is None:
        commands = _ci_commands()
    ci = {_gate_key(c) for c in commands if not _is_setup(c)}
    covered = {_gate_key(" ".join(cmd)) for _, cmd in GATES}
    return ci - covered


def _workflow() -> dict:
    """The parsed workflow. PyYAML is imported here, where the first test needs it."""
    import yaml

    return yaml.safe_load(CI.read_text(encoding="utf-8"))


def _steps(job: str) -> list[dict]:
    return _workflow()["jobs"][job]["steps"]


def _runs(job: str) -> list[str]:
    """The `run:` values of a job, in order."""
    return [step["run"] for step in _steps(job) if "run" in step]


def _uses(job: str, action: str) -> list[dict]:
    """The `with:` mapping of each step of a job that uses `action`, read by its name."""
    return [
        step.get("with", {}) for step in _steps(job) if step.get("uses", "").split("@")[0] == action
    ]


def _gate_command(name: str) -> list[str]:
    """The command of the one gate called `name`."""
    commands = [cmd for gate, cmd in GATES if gate == name]
    assert len(commands) == 1, f"expected one gate named {name!r}, found {len(commands)}"
    return commands[0]


# H01 — W10: the imports gate is exactly lint-imports, bare, as ruff and mypy are.
def test_h01_the_imports_gate_is_lint_imports_bare():
    assert _gate_command("imports") == ["lint-imports"]


# H02 — W10: the contracts gate runs the interpreter that runs verify.py, and the script alone.
def test_h02_the_contracts_gate_is_the_running_interpreter_and_the_script():
    assert _gate_command("contracts") == [sys.executable, "scripts/check_contracts.py"]


# H03 — W10: the core-without-ee gate runs the interpreter that runs verify.py, and the script.
def test_h03_the_core_without_ee_gate_is_the_running_interpreter_and_the_script():
    assert _gate_command("core-without-ee") == [
        sys.executable,
        "scripts/check_core_without_ee.py",
    ]


# H04 — W10, R-24: mypy before imports, and imports before pytest.
def test_h04_the_imports_gate_sits_between_mypy_and_pytest():
    names = [name for name, _ in GATES]
    assert names.index("mypy") < names.index("imports") < names.index("pytest")


# H05 — W10, R-24: contracts after ui and before mcp; core-without-ee is the last gate.
def test_h05_contracts_follows_ui_and_core_without_ee_is_last():
    names = [name for name, _ in GATES]
    assert names.index("ui") < names.index("contracts") < names.index("mcp")
    assert names[-1] == "core-without-ee"


# H06 — W10, R-24: each new gate's parity key is the key of its CI run line.
def test_h06_each_new_gate_has_the_parity_key_of_its_ci_run_line():
    for gate, job, line in (
        ("imports", "test", "uv run --no-sync lint-imports"),
        ("contracts", "contracts", "uv run --no-sync python scripts/check_contracts.py"),
        (
            "core-without-ee",
            "core-without-ee",
            "uv run --no-sync python scripts/check_core_without_ee.py",
        ),
    ):
        assert [run for run in _runs(job) if run == line] == [line]
        assert _gate_key(" ".join(_gate_command(gate))) == _gate_key(line)


# H07 — W12: the parity rule holds on the real workflow (the amended test, named for the judge).
def test_h07_every_ci_gate_is_in_verify_on_the_real_workflow():
    assert _missing_gates() == set()


# H08 — W3: the contracts job's first step checks out with fetch-depth 0, so the tags come too.
def test_h08_the_contracts_job_checks_out_with_fetch_depth_zero():
    first = _steps("contracts")[0]
    assert first["uses"].split("@")[0] == "actions/checkout"
    assert first.get("with") == {"fetch-depth": 0}


# H09 — W7: the contracts job sets up Python 3.13, Node from the plan's file, uv, and one sync.
def test_h09_the_contracts_job_sets_up_python_node_and_uv():
    assert _uses("contracts", "actions/setup-python") == [{"python-version": "3.13"}]
    assert _uses("contracts", "actions/setup-node") == [
        {"node-version-file": "interfaces/dashboard/frontend/.nvmrc"}
    ]
    runs = _runs("contracts")
    assert [run for run in runs if run == "pip install uv"] == ["pip install uv"]
    assert [run for run in runs if run.startswith("uv sync")] == ["uv sync --frozen --extra dev"]


# H10 — W1, W7: the contracts job has exactly one gate line, through uv run --no-sync python.
def test_h10_the_contracts_job_runs_exactly_one_gate_line():
    gates = [run for run in _runs("contracts") if not _is_setup(run)]
    assert gates == ["uv run --no-sync python scripts/check_contracts.py"]


# H11 — W5, W6, W8: the core-without-ee job sets up Python 3.13, Node 22, uv, one sync, npm ci.
def test_h11_the_core_without_ee_job_sets_up_python_node_22_uv_and_npm_ci():
    assert _uses("core-without-ee", "actions/setup-python") == [{"python-version": "3.13"}]
    assert _uses("core-without-ee", "actions/setup-node") == [{"node-version": "22"}]
    runs = _runs("core-without-ee")
    assert [run for run in runs if run == "pip install uv"] == ["pip install uv"]
    assert [run for run in runs if run == "uv sync --frozen --extra dev"] == [
        "uv sync --frozen --extra dev"
    ]
    assert [run for run in runs if run == "npm ci"] == ["npm ci"]


# H12 — W1, W8: the core-without-ee job has one gate line, through uv run --no-sync python.
def test_h12_the_core_without_ee_job_runs_exactly_one_gate_line():
    gates = [run for run in _runs("core-without-ee") if not _is_setup(run)]
    assert gates == ["uv run --no-sync python scripts/check_core_without_ee.py"]


# H13 — W9: the test job's lint-imports step comes after mypy and before pytest.
def test_h13_the_test_job_runs_lint_imports_between_mypy_and_pytest():
    runs = _runs("test")
    assert [run for run in runs if run == "uv run --no-sync lint-imports"] == [
        "uv run --no-sync lint-imports"
    ]
    mypy = runs.index("uv run --no-sync mypy src")
    imports = runs.index("uv run --no-sync lint-imports")
    pytest_run = runs.index("uv run --no-sync pytest")
    assert mypy < imports < pytest_run


# --- the edges for T031: C01–C06, appended by qa-chaos (T031) ---


def _stand_in(monkeypatch, codes: dict[str, int]) -> list[list[str]]:
    """Stand a fake in for subprocess.run; returns the record of the commands it is given.

    The gate named in `codes` ends with that returncode, every other with 0. Nothing is run.
    """
    noted: list[list[str]] = []
    failing = [(_gate_command(name), code) for name, code in codes.items()]

    class Done:
        def __init__(self, returncode: int):
            self.returncode = returncode

    def fake(command):
        noted.append(command)
        return Done(next((code for gate, code in failing if gate == command), 0))

    monkeypatch.setattr("scripts.verify.subprocess.run", fake)
    return noted


# C01 — W12: the parity check has teeth; a command no gate runs comes back, by name.
def test_c01_a_command_no_gate_runs_comes_back_by_name():
    assert _missing_gates(["cargo test"]) == {"cargo test"}


# C02 — W5, W12: `npm ci` is setup, not a gate.
def test_c02_npm_ci_is_setup():
    assert _missing_gates(["npm ci"]) == set()


# C03 — W12: the exemption is narrow; nothing else that starts with npm is setup.
def test_c03_no_other_npm_command_is_setup():
    for command in ("npm install", "npm ci -w api", "npm run build"):
        assert _missing_gates([command]) == {_gate_key(command)}, command
        assert _is_setup(command) is False, command


# C04 — W10: main runs every gate even after one fails, in GATES' order, and names the failed.
def test_c04_main_runs_every_gate_after_a_failure_and_names_the_failed(monkeypatch, capsys):
    second, fourth = GATES[1][0], GATES[3][0]
    noted = _stand_in(monkeypatch, {second: 1, fourth: 1})
    assert main() == 1
    assert noted == [command for _, command in GATES]
    out, err = capsys.readouterr()
    assert [line for line in err.splitlines() if line] == [f"FAILED: {second}, {fourth}"]
    assert "all gates pass" not in out


# C05 — W10: with every gate returning 0, main returns 0 and says so.
def test_c05_main_returns_zero_and_says_all_gates_pass(monkeypatch, capsys):
    noted = _stand_in(monkeypatch, {})
    assert main() == 0
    assert noted == [command for _, command in GATES]
    out, err = capsys.readouterr()
    assert err == ""
    assert out.splitlines()[-1] == "all gates pass"


# C06 — W10: a gate killed by a signal (a negative returncode) is a failure like any other.
def test_c06_a_gate_killed_by_a_signal_is_a_failure(monkeypatch, capsys):
    name = GATES[2][0]
    _stand_in(monkeypatch, {name: -9})
    assert main() == 1
    _, err = capsys.readouterr()
    assert [line for line in err.splitlines() if line] == [f"FAILED: {name}"]


# --- T116's restore gate and job: H14-H18, appended by qa-red (T116) ---


# H14 - T116: the restore gate runs the interpreter that runs verify.py, and the wrapper alone.
def test_h14_the_restore_gate_is_the_running_interpreter_and_the_wrapper():
    assert _gate_command("restore") == [sys.executable, "scripts/check_restore.py"]


# H15 - T116: restore follows mcp, and core-without-ee is still the last gate.
def test_h15_the_restore_gate_follows_mcp_and_core_without_ee_stays_last():
    names = [name for name, _ in GATES]
    assert names.index("mcp") < names.index("restore")
    assert names.index("core-without-ee") == len(names) - 1


# H16 - T116: the restore job sets up Python 3.13 alone: no pip install uv, no uv sync.
def test_h16_the_restore_job_sets_up_python_313_and_no_uv():
    assert _uses("restore", "actions/setup-python") == [{"python-version": "3.13"}]
    runs = _runs("restore")
    assert [run for run in runs if run == "pip install uv"] == []
    assert [run for run in runs if run.startswith("uv sync")] == []


# H17 - T116: the restore job runs exactly one gate line, the wrapper through python.
def test_h17_the_restore_job_runs_exactly_one_gate_line():
    gates = [run for run in _runs("restore") if not _is_setup(run)]
    assert gates == ["python scripts/check_restore.py"]


# H18 - T116: the restore job's gate line has the parity key of the restore gate.
def test_h18_the_restore_job_line_has_the_parity_key_of_the_restore_gate():
    line = "python scripts/check_restore.py"
    assert [run for run in _runs("restore") if run == line] == [line]
    assert _gate_key(" ".join(_gate_command("restore"))) == _gate_key(line)


# --- T425's conformance gate and job: H19-H26, appended for the one-command conformance check ---


# H19 - T425: the conformance gate runs the interpreter that runs verify.py, and the script alone.
def test_h19_the_conformance_gate_is_the_running_interpreter_and_the_script():
    assert _gate_command("conformance") == [sys.executable, "scripts/check_conformance.py"]


# H20 - T425: conformance is the gate right after contracts, and before mcp.
def test_h20_the_conformance_gate_follows_contracts_directly_and_precedes_mcp():
    names = [name for name, _ in GATES]
    assert names.index("contracts") + 1 == names.index("conformance") < names.index("mcp")


# H21 - T425: the workflow has a conformance job.
def test_h21_the_workflow_has_a_conformance_job():
    assert "conformance" in _workflow()["jobs"]


# H22 - T425: the conformance job checks out with fetch-depth 0, so main and the tags come too.
def test_h22_the_conformance_job_checks_out_with_fetch_depth_zero():
    first = _steps("conformance")[0]
    assert first["uses"].split("@")[0] == "actions/checkout"
    assert first.get("with") == {"fetch-depth": 0}


# H23 - T425: the conformance job sets up the same Python, Node and uv as the contracts job.
def test_h23_the_conformance_job_sets_up_what_the_contracts_job_sets_up():
    for action in ("actions/setup-python", "actions/setup-node"):
        assert _uses("conformance", action) == _uses("contracts", action), action
    setup = [run for run in _runs("conformance") if _is_setup(run)]
    assert setup == [run for run in _runs("contracts") if _is_setup(run)]


# H24 - T425: the conformance job has exactly one gate line, through uv run --no-sync python.
def test_h24_the_conformance_job_runs_exactly_one_gate_line_with_the_gate_key():
    line = "uv run --no-sync python scripts/check_conformance.py"
    gates = [run for run in _runs("conformance") if not _is_setup(run)]
    assert gates == [line]
    assert _gate_key(" ".join(_gate_command("conformance"))) == _gate_key(line)


# H25 - T425, T404's ratchet: the test job fetches main too, since its pytest run collects
# tests/conformance, where test_q06 compares the pending list against main or origin/main.
def test_h25_the_test_job_checks_out_with_fetch_depth_zero_for_the_pending_ratchet():
    first = _steps("test")[0]
    assert first["uses"].split("@")[0] == "actions/checkout"
    assert first.get("with") == {"fetch-depth": 0}
