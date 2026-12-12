"""P7's one entry point for the contract checks (T029, T030): `scripts/check_contracts.py`.

The wrapper runs the steps in R-09's order, stops at the first failure and names it, and
`--only a,b` runs just those. Every step is a toy here: no test runs a real one (npm, redocly,
oasdiff, the generators). The file is committed red and turns green with T030.
"""

from __future__ import annotations

import inspect
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_contracts.py"

# R-09's order: T030's, with T038's "engine" after "roles" and T077's "parity" after it.
R09_ORDER = (
    "install",
    "lint",
    "bundle",
    "examples",
    "scenarios",
    "permissions",
    "roles",
    "engine",
    "parity",
    "codegen",
    "oasdiff",
)

BANNER = "=== contracts: {} ==="
OK = "check contracts ok: {} of {} steps"
STOP = "check contracts: stopped at {} (status {}); not run: {}"
USAGE = "usage: check_contracts.py"


def _wrapper():
    """The module under test. T030 provides it; until then every test fails here, naming it."""
    try:
        import scripts.check_contracts as check_contracts
    except ImportError as error:
        reason = error
    else:
        return check_contracts
    pytest.fail(
        f"scripts/check_contracts.py cannot be imported (T030 provides it): {reason}",
        pytrace=False,
    )


def _toy(monkeypatch, wrapper, names=R09_ORDER, failing=None, returns=1, raises=None):
    """Replace the wrapper's step table with toys that record their names; returns the record.

    Every toy appends its name to the record and returns 0 — except the step called `failing`,
    which raises `raises` if one is given, and otherwise returns `returns`.
    """
    calls: list[str] = []

    def make(name: str):
        def step() -> int:
            calls.append(name)
            if name == failing:
                if raises is not None:
                    raise raises
                return returns
            return 0

        return step

    monkeypatch.setattr(wrapper, "STEPS", tuple((name, make(name)) for name in names))
    return calls


def _command(*arguments: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run the wrapper as a command, from `cwd`, with a PATH that finds neither npm nor node.

    The callers pass an argument that stops the run before any step (`--help`, or one that must
    be refused). Should a wrapper start a step anyway, it finds no npm, no node and no git.
    """
    env = {**os.environ, "PATH": str(cwd / "no-bin")}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *arguments],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


# The strings Part C gives by name, held here so each test reads the same text.
LATER = {"bundle": "examples, scenarios, permissions, roles, engine, parity, codegen, oasdiff"}


# H01 — B2: the steps are the eleven of R-09's order, by name.
def test_h01_the_steps_are_the_eleven_in_r09_order():
    wrapper = _wrapper()
    assert [name for name, _ in wrapper.STEPS] == list(R09_ORDER)


# H02 — B1: every step is a (name, function) pair; the function takes no argument.
def test_h02_every_step_is_a_name_and_a_function_taking_no_argument():
    wrapper = _wrapper()
    for name, function in wrapper.STEPS:
        assert isinstance(name, str)
        assert callable(function)
        assert list(inspect.signature(function).parameters) == []


# H03 — B3, B9: without --only every step runs once, in the table's order; the status is 0.
def test_h03_without_only_every_step_runs_once_in_order_and_the_status_is_zero(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    assert wrapper.main([]) == 0
    assert calls == list(R09_ORDER)


# H04 — B3: --only examples,lint runs just those two, lint first (the table's order).
def test_h04_only_runs_just_the_named_steps_in_the_tables_order(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only", "examples,lint"]) == 0
    assert calls == ["lint", "examples"]


# H05 — B3 (T038's and T074's verify lines): --only with one name, no comma, runs that one.
def test_h05_only_with_one_name_runs_that_one(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only", "lint"]) == 0
    assert calls == ["lint"]


# H06 — B7, B8: the banners and the success line, exact; nothing on stderr.
def test_h06_banners_and_success_line_are_exact_and_stderr_is_empty(monkeypatch, capsys):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper)
    assert wrapper.main([]) == 0
    out, err = capsys.readouterr()
    assert out.splitlines() == [BANNER.format(n) for n in R09_ORDER] + [OK.format(11, 11)]
    assert err == ""


# H07 — B7: under --only the success line says how many ran of how many the table holds.
def test_h07_under_only_the_success_line_counts_ran_of_the_table(monkeypatch, capsys):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only", "lint,bundle"]) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines() == [BANNER.format("lint"), BANNER.format("bundle"), OK.format(2, 11)]


# H08 — B6, B9: a failing step stops the run; the status is 1 and no later step runs.
def test_h08_a_failing_step_stops_the_run_with_status_one(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="bundle", returns=1)
    assert wrapper.main([]) == 1
    assert calls == ["install", "lint", "bundle"]


# H09 — B6: the stop line is exact and on stderr; stdout keeps the banners of the steps that ran.
def test_h09_the_stop_line_is_exact_on_stderr_and_stdout_holds_only_banners(monkeypatch, capsys):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper, failing="bundle", returns=1)
    wrapper.main([])
    out, err = capsys.readouterr()
    assert err == STOP.format("bundle", 1, LATER["bundle"]) + "\n"
    assert out.splitlines() == [BANNER.format(n) for n in ("install", "lint", "bundle")]


# H10 — B6: a failing last step has nothing left not to run: the not-run list says none.
def test_h10_a_failing_last_step_leaves_none_not_run(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="oasdiff", returns=1)
    assert wrapper.main([]) == 1
    _, err = capsys.readouterr()
    assert calls == list(R09_ORDER)
    assert err == STOP.format("oasdiff", 1, "none") + "\n"


# H11 — B6: under --only the not-run list holds the SELECTED steps after the failure only.
def test_h11_under_only_the_not_run_list_holds_the_selected_steps_only(monkeypatch, capsys):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper, failing="bundle", returns=1)
    assert wrapper.main(["--only", "lint,bundle,examples"]) == 1
    _, err = capsys.readouterr()
    assert err == STOP.format("bundle", 1, "examples") + "\n"


# H12 — B8: a step's own output passes through, both streams, in place between the banners.
def test_h12_a_steps_own_output_passes_through_in_place(monkeypatch, capsys):
    wrapper = _wrapper()

    def lint() -> int:
        print("from the step, out")
        print("from the step, err", file=sys.stderr)
        return 0

    def bundle() -> int:
        return 0

    monkeypatch.setattr(wrapper, "STEPS", (("lint", lint), ("bundle", bundle)))
    assert wrapper.main([]) == 0
    out, err = capsys.readouterr()
    assert out.splitlines() == [
        BANNER.format("lint"),
        "from the step, out",
        BANNER.format("bundle"),
        OK.format(2, 2),
    ]
    assert err == "from the step, err\n"


# H13 — B11: --help exits 0 through SystemExit and names every step, in the table's order.
def test_h13_help_exits_zero_and_names_every_step_in_order(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--help"])
    assert info.value.code == 0
    out, _ = capsys.readouterr()
    positions = [out.index(name) for name in R09_ORDER]
    assert positions == sorted(positions)
    assert out.startswith(USAGE)
    assert calls == []


# H14 — B10, B11: as a command, --help works from another directory and names the steps.
def test_h14_as_a_command_help_works_from_another_directory(tmp_path):
    wrapper = _wrapper()
    del wrapper  # the import is the whole check here; the command is what runs
    result = _command("--help", cwd=tmp_path)
    assert result.returncode == 0
    positions = [result.stdout.index(name) for name in R09_ORDER]
    assert positions == sorted(positions)


# H15 — B4, B10: as a command, an unknown step exits 2 before anything runs.
def test_h15_as_a_command_an_unknown_step_exits_two_before_anything_runs(tmp_path):
    wrapper = _wrapper()
    del wrapper  # the import is the whole check here; the command is what runs
    result = _command("--only", "no-such-step", cwd=tmp_path)
    assert result.returncode == 2
    stderr_lines = result.stderr.splitlines()
    assert stderr_lines[0].startswith(USAGE)
    assert "'no-such-step'" in stderr_lines[-1]
    assert not any(line.startswith("=== contracts:") for line in result.stdout.splitlines())


# H16 — B4, B10: as a command, a positional argument exits 2 and no banner is printed.
def test_h16_as_a_command_a_positional_argument_exits_two(tmp_path):
    wrapper = _wrapper()
    del wrapper  # the import is the whole check here; the command is what runs
    result = _command("lint", cwd=tmp_path)
    assert result.returncode == 2
    assert not any(line.startswith("=== contracts:") for line in result.stdout.splitlines())


# H17 — B3: --only=lint,bundle is accepted (argparse's own spelling).
def test_h17_the_equals_spelling_of_only_is_accepted(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only=lint,bundle"]) == 0
    assert calls == ["lint", "bundle"]


# H18 — B3: --only given twice is the union of the lists, each step once, in the table's order.
def test_h18_only_given_twice_is_the_union_in_the_tables_order(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only", "bundle", "--only", "lint"]) == 0
    assert calls == ["lint", "bundle"]


# H19 — B10: the working directory does not matter to the wrapper.
def test_h19_the_working_directory_does_not_matter(monkeypatch, tmp_path):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    monkeypatch.chdir(tmp_path)
    assert wrapper.main([]) == 0
    assert calls == list(R09_ORDER)


# H20 — B5: a step that returns nothing is not a pass.
def test_h20_a_step_returning_none_is_not_a_pass(monkeypatch, capsys):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper, failing="bundle", returns=None)
    assert wrapper.main([]) == 1
    _, err = capsys.readouterr()
    assert err == STOP.format("bundle", "None", LATER["bundle"]) + "\n"


# --- the hostile input and the edges: C01–C21, appended by qa-chaos below ---


# C01 — B4 (Amendment 1): an unknown name is a usage error and NOTHING runs.
def test_c01_an_unknown_step_is_a_usage_error_and_nothing_runs(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only", "nope"])
    assert info.value.code == 2
    assert calls == []
    out, err = capsys.readouterr()
    assert out == ""
    assert err.splitlines()[0].startswith(USAGE)
    assert err.splitlines()[-1] == (
        "check_contracts.py: error: --only: no such step: 'nope'; steps: " + ", ".join(R09_ORDER)
    )


# C02 — B4: every unknown name is named, each in quotes; a valid one beside them does not
# rescue the run.
def test_c02_every_unknown_name_is_named_and_a_valid_one_does_not_run(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only", "nope,lint,nada"])
    assert info.value.code == 2
    _, err = capsys.readouterr()
    assert "no such step: 'nope', 'nada'" in err.splitlines()[-1]
    assert calls == []


# C03 — B4: a positional argument is refused (the positional form of
# scripts/contracts/codegen.py does not carry over).
@pytest.mark.parametrize("argv", [["lint"], ["lint", "bundle"]])
def test_c03_a_positional_argument_is_refused(monkeypatch, argv):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(argv)
    assert info.value.code == 2
    assert calls == []


# C04 — B4: an unknown option is refused.
def test_c04_an_unknown_option_is_refused(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--also", "lint"])
    assert info.value.code == 2
    assert calls == []


# C05 — B4: abbreviations are switched off (allow_abbrev=False): --on is not --only.
def test_c05_an_abbreviated_option_is_refused(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--on", "lint"])
    assert info.value.code == 2
    assert calls == []


# C06 — B4: an empty list, or one of blanks, is refused and the message shows ''.
@pytest.mark.parametrize("value", ["", "   "])
def test_c06_an_empty_list_is_refused_and_shown_as_empty_quotes(monkeypatch, capsys, value):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only", value])
    assert info.value.code == 2
    _, err = capsys.readouterr()
    assert "no such step: ''" in err.splitlines()[-1]
    assert calls == []


# C07 — B4: an empty item is refused: a trailing comma, a doubled one, a leading one.
@pytest.mark.parametrize("value", ["lint,", "lint,,bundle", ",lint"])
def test_c07_an_empty_item_in_the_list_is_refused(monkeypatch, value):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only", value])
    assert info.value.code == 2
    assert calls == []


# C08 — B3: a name is freed of the whitespace around it.
def test_c08_whitespace_around_a_name_is_ignored(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only", " lint , bundle "]) == 0
    assert calls == ["lint", "bundle"]


# C09 — B3, B7: a name given twice runs once, and is counted once.
def test_c09_a_name_given_twice_runs_once(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only", "lint,lint"]) == 0
    assert calls == ["lint"]
    out, _ = capsys.readouterr()
    assert out.splitlines()[-1] == OK.format(1, 11)


# C10 — B3: names are case-sensitive.
@pytest.mark.parametrize("value", ["Lint", "LINT"])
def test_c10_names_are_case_sensitive(monkeypatch, value):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only", value])
    assert info.value.code == 2
    assert calls == []


# C11 — B3: a name that is not the name is refused: no plural, no hyphen or underscore for
# the task's wording ("agent roles"), no prefix.
@pytest.mark.parametrize(
    "value", ["bundles", "agent-roles", "agent_roles", "agent", "examples-check", "code"]
)
def test_c11_a_near_miss_of_a_name_is_refused(monkeypatch, value):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only", value])
    assert info.value.code == 2
    assert calls == []


# C12 — B3: the table's order is an order of dependence; a reversed selection is corrected.
def test_c12_a_reversed_selection_runs_in_the_tables_order(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only", "oasdiff,install"]) == 0
    assert calls == ["install", "oasdiff"]


# C13 — B5: a step that raises passes its exception on; nothing after it runs, and the
# wrapper prints no notice of its own and no success line.
def test_c13_a_raising_step_passes_its_exception_on(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="bundle", raises=RuntimeError("boom"))
    with pytest.raises(RuntimeError, match="boom"):
        wrapper.main([])
    assert calls == ["install", "lint", "bundle"]
    out, err = capsys.readouterr()
    assert err == ""
    assert out.splitlines()[-1] == BANNER.format("bundle")


# C14 — B5, B9: the step's own status is in the notice; the wrapper's status is 1 whatever
# it was, so that 2 stays the wrapper's usage error.
@pytest.mark.parametrize("status", [1, 2, 3, 7, -1])
def test_c14_the_steps_status_is_named_and_the_wrappers_is_one(monkeypatch, capsys, status):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper, failing="bundle", returns=status)
    assert wrapper.main([]) == 1
    _, err = capsys.readouterr()
    assert err == STOP.format("bundle", status, LATER["bundle"]) + "\n"


# C15 — B6: a failing FIRST step leaves every other step not run, and names them all.
def test_c15_a_failing_first_step_names_every_other_step_as_not_run(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="install", returns=1)
    wrapper.main([])
    assert calls == ["install"]
    _, err = capsys.readouterr()
    later = (
        "lint, bundle, examples, scenarios, permissions, roles, engine, parity, codegen, oasdiff"
    )
    assert err == STOP.format("install", 1, later) + "\n"


# C16 — B9, B11 (Amendment 1): -h is --help.
def test_c16_dash_h_is_help(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["-h"])
    assert info.value.code == 0
    out, _ = capsys.readouterr()
    assert out.startswith(USAGE)
    assert calls == []


# C17 — B10: main() with no argument reads sys.argv.
def test_c17_main_without_argv_reads_sys_argv(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    monkeypatch.setattr(sys, "argv", ["check_contracts.py", "--only", "lint"])
    assert wrapper.main() == 0
    assert calls == ["lint"]


# C18 — B4: --only without a value is refused; it does not mean "every step".
def test_c18_only_without_a_value_is_refused(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only"])
    assert info.value.code == 2
    assert calls == []


# C19 — B6, B7: a table of one step, passing and then failing.
def test_c19_a_table_of_one_step(monkeypatch, capsys):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper, names=("lint",))
    assert wrapper.main([]) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[-1] == OK.format(1, 1)
    _toy(monkeypatch, wrapper, names=("lint",), failing="lint")
    assert wrapper.main([]) == 1
    _, err = capsys.readouterr()
    assert err == STOP.format("lint", 1, "none") + "\n"


# C20 — B8, B10: the wrapper creates no file of its own.
def test_c20_the_wrapper_creates_no_file(monkeypatch, tmp_path):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper)
    monkeypatch.chdir(tmp_path)
    assert wrapper.main([]) == 0
    assert list(tmp_path.iterdir()) == []


# C21 — B1: the known names are the names of STEPS, read when main runs.
def test_c21_the_known_names_are_read_from_steps_when_main_runs(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, names=("lint", "extra"))
    assert wrapper.main(["--only", "extra"]) == 0
    assert calls == ["extra"]
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only", "bundle"])
    assert info.value.code == 2


# C22 — B5 (Amendment 5): False is 0, so a step returning False passes.
def test_c22_a_step_returning_false_is_a_pass(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="bundle", returns=False)
    assert wrapper.main([]) == 0
    assert calls == list(R09_ORDER)
    out, err = capsys.readouterr()
    assert err == ""
    assert out.splitlines()[-1] == OK.format(11, 11)


# C23 — B5 as amended (Amendment 7): a step's SystemExit is a failure of that step,
# whatever its code; it is named in the stop line and never ends the wrapper.
@pytest.mark.parametrize("code", [0, 3])
def test_c23_a_steps_system_exit_is_a_failure_of_that_step(monkeypatch, capsys, code):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="bundle", raises=SystemExit(code))
    assert wrapper.main([]) == 1
    assert calls == ["install", "lint", "bundle"]
    out, err = capsys.readouterr()
    assert err == STOP.format("bundle", f"SystemExit({code})", LATER["bundle"]) + "\n"
    assert out.splitlines() == [BANNER.format(n) for n in ("install", "lint", "bundle")]


# C24 — B10 as made explicit (Amendment 8): main([]) is the whole command line; it runs every
# step and reads nothing of sys.argv.
def test_c24_an_empty_argv_runs_every_step_and_ignores_sys_argv(monkeypatch):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper)
    monkeypatch.setattr(sys, "argv", ["check_contracts.py", "--only", "lint"])
    assert wrapper.main([]) == 0
    assert calls == list(R09_ORDER)


# C25 — B6, B5 as amended (Amendment 11): the code of a step's SystemExit is rendered with
# repr, so the stop line is ONE line for any code.
@pytest.mark.parametrize(
    "code, shown",
    [
        ("boom", "SystemExit('boom')"),
        (None, "SystemExit(None)"),
        ("two\nlines", "SystemExit('two\\nlines')"),
    ],
)
def test_c25_a_system_exit_code_is_rendered_with_repr_on_one_line(monkeypatch, capsys, code, shown):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper, failing="bundle", raises=SystemExit(code))
    assert wrapper.main([]) == 1
    _, err = capsys.readouterr()
    assert err == STOP.format("bundle", shown, LATER["bundle"]) + "\n"
    assert len(err.splitlines()) == 1


# C26 — B5 as amended (Amendment 12): an interrupt is never swallowed; KeyboardInterrupt
# passes on, nothing runs after it and the wrapper prints no notice.
def test_c26_a_keyboard_interrupt_passes_on(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="bundle", raises=KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        wrapper.main([])
    assert calls == ["install", "lint", "bundle"]
    out, err = capsys.readouterr()
    assert err == ""
    assert out.splitlines()[-1] == BANNER.format("bundle")


# --- the child-process steps and the wiring: H21–H27, appended by qa-happy (T030) ---


def _only_on_path(monkeypatch, directory: Path, tmp_path: Path) -> Path:
    """Put `directory` alone on PATH (it is created) and point the fake tools' log at tmp_path."""
    directory.mkdir(exist_ok=True)
    monkeypatch.setenv("PATH", str(directory))
    monkeypatch.setenv("FAKE_TOOL_LOG", str(tmp_path / "tool.log"))
    return directory


def _fake_tool(bin_dir: Path, name: str, script: str = "exit 3") -> None:
    """An executable called `name` in `bin_dir`: a shell script that notes its directory and its
    arguments in the file `$FAKE_TOOL_LOG`, one line per run, then runs `script`."""
    bin_dir.mkdir(exist_ok=True)
    path = bin_dir / name
    path.write_text(
        "#!/bin/sh\n"
        f'printf \'{name}|cwd=%s|args=%s\\n\' "$(pwd -P)" "$*" >> "$FAKE_TOOL_LOG"\n'
        f"{script}\n",
        encoding="utf-8",
    )
    path.chmod(0o755)


def _tool_log(tmp_path: Path) -> list[str]:
    """What the fake tools noted: one line per run."""
    return (tmp_path / "tool.log").read_text(encoding="utf-8").splitlines()


def _fake_cli(monkeypatch, wrapper, tmp_path: Path) -> Path:
    """Stand an empty file in for the installed redocly CLI, so no test needs node_modules/."""
    cli = tmp_path / "cli.js"
    cli.write_text("", encoding="utf-8")
    monkeypatch.setattr(wrapper, "REDOCLY_CLI", cli)
    return cli


# H21 — W3, W4: each existing step calls its own module's main, once, with the contracted
# argument, and returns what that main returned.
def test_h21_each_existing_step_calls_its_own_modules_main_once(monkeypatch):
    wrapper = _wrapper()
    calls = []

    def recorder(module):
        name = module.__name__.rsplit(".", 1)[-1]

        def main(*arguments):
            calls.append((name, arguments))
            return 5

        return main

    for module in (
        wrapper.bundle,
        wrapper.validate_examples,
        wrapper.scenarios,
        wrapper.permissions,
        wrapper.agent_roles,
        wrapper.engine_drift,
        wrapper.parity,
        wrapper.codegen,
        wrapper.oasdiff,
    ):
        monkeypatch.setattr(module, "main", recorder(module))
    functions = dict(wrapper.STEPS)
    names = ("bundle", "examples", "scenarios", "permissions", "roles", "engine", "parity")
    names += ("codegen", "oasdiff")
    returned = [functions[name]() for name in names]
    assert returned == [5] * 9
    assert calls == [  # H21
        ("bundle", ()),
        ("validate_examples", ()),
        ("scenarios", ()),
        ("permissions", ()),
        ("agent_roles", ()),
        ("engine_drift", ()),
        ("parity", ()),
        ("codegen", (["check"],)),
        ("oasdiff", ()),
    ]


# H22 — W7, Amendment 8: install runs `npm ci` from the repository root, every workspace.
def test_h22_install_runs_npm_ci_for_every_workspace_from_the_root(monkeypatch, tmp_path):
    wrapper = _wrapper()
    _fake_tool(_only_on_path(monkeypatch, tmp_path / "bin", tmp_path), "npm")
    assert wrapper.step_install() == 3
    assert _tool_log(tmp_path) == [f"npm|cwd={wrapper.REPO_ROOT}|args=ci"]  # H22


# H23 — W6: lint runs the installed CLI's `lint` from api/, through node, and returns its status.
def test_h23_lint_runs_the_installed_cli_lint_from_api(monkeypatch, tmp_path):
    wrapper = _wrapper()
    cli = _fake_cli(monkeypatch, wrapper, tmp_path)
    _fake_tool(_only_on_path(monkeypatch, tmp_path / "bin", tmp_path), "node")
    assert wrapper.step_lint() == 3
    assert _tool_log(tmp_path) == [f"node|cwd={wrapper.REPO_ROOT / 'api'}|args={cli} lint"]  # H23


# H24 — W5: without npm on PATH, install fails with status 1 and says so; it does not skip.
def test_h24_without_npm_on_the_path_install_fails_and_says_so(monkeypatch, capsys, tmp_path):
    wrapper = _wrapper()
    _only_on_path(monkeypatch, tmp_path / "no-bin", tmp_path)
    assert wrapper.step_install() == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "check install: error: npm is not on PATH; the step did not run\n"


# H25 — W5, W6: without node on PATH, lint fails with status 1 and says so; the CLI check passes.
def test_h25_without_node_on_the_path_lint_fails_and_says_so(monkeypatch, capsys, tmp_path):
    wrapper = _wrapper()
    _fake_cli(monkeypatch, wrapper, tmp_path)
    _only_on_path(monkeypatch, tmp_path / "no-bin", tmp_path)
    assert wrapper.step_lint() == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "check lint: error: node is not on PATH; the step did not run\n"


# H26 — W6: without the installed CLI, lint fails with status 1 and names the install step.
def test_h26_without_the_installed_cli_lint_fails_and_names_the_install_step(
    monkeypatch, capsys, tmp_path
):
    wrapper = _wrapper()
    cli = tmp_path / "cli.js"
    monkeypatch.setattr(wrapper, "REDOCLY_CLI", cli)
    _only_on_path(monkeypatch, tmp_path / "no-bin", tmp_path)
    assert wrapper.step_lint() == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == f"check lint: error: {cli} is not installed; run the step install first\n"


# H27 — W5: a child that exits 3 makes its step fail with the child's own status, one line.
@pytest.mark.parametrize("step", ["install", "lint"])
def test_h27_a_child_exiting_three_fails_the_step_with_its_status(
    monkeypatch, capsys, tmp_path, step
):
    wrapper = _wrapper()
    if step == "install":
        _fake_tool(_only_on_path(monkeypatch, tmp_path / "bin", tmp_path), "npm")
        command = "npm ci"
    else:
        cli = _fake_cli(monkeypatch, wrapper, tmp_path)
        _fake_tool(_only_on_path(monkeypatch, tmp_path / "bin", tmp_path), "node")
        command = f"node {cli} lint"
    assert getattr(wrapper, f"step_{step}")() == 3
    out, err = capsys.readouterr()
    assert out == ""
    assert err == f"check {step}: error: {command} exited 3\n"


# --- the edges for T030: C27–C34, appended by qa-chaos (T030) ---


# Through the command, because pytest's own capture writes each line through: in process, a
# missing flush cannot be seen.
DRIVER = """\
import subprocess
import sys

sys.path.insert(0, sys.argv[1])
import scripts.check_contracts as wrapper


def child():
    subprocess.run([sys.executable, "-c", "print('from the child')"], check=True)
    return 0


wrapper.STEPS = (("child", child),)
raise SystemExit(wrapper.main([]))
"""


class _StreamSpy:
    """A stdout or stderr stand-in that notes every write and every flush, in order."""

    def __init__(self):
        self.events = []

    def write(self, text):
        self.events.append(text)
        return len(text)

    def flush(self):
        self.events.append("flush")


# C27 — B5 as amended: an OSError that escapes a step is not caught either; it passes on.
def test_c27_an_os_error_that_escapes_a_step_passes_on(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="bundle", raises=OSError("no such device"))
    with pytest.raises(OSError, match="no such device"):
        wrapper.main([])
    assert calls == ["install", "lint", "bundle"]
    out, err = capsys.readouterr()
    assert err == ""
    assert out.splitlines()[-1] == BANNER.format("bundle")


# C28 — Amendment 7 under --only: the not-run list holds the SELECTED steps after the failure.
def test_c28_a_system_exit_under_only_lists_the_selected_steps_as_not_run(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="bundle", raises=SystemExit(0))
    assert wrapper.main(["--only", "lint,bundle,examples"]) == 1
    assert calls == ["lint", "bundle"]
    _, err = capsys.readouterr()
    assert err == STOP.format("bundle", "SystemExit(0)", "examples") + "\n"


# C29 — Amendment 7 on the last selected step: nothing is left not to run.
def test_c29_a_system_exit_on_the_last_selected_step_leaves_none_not_run(monkeypatch, capsys):
    wrapper = _wrapper()
    calls = _toy(monkeypatch, wrapper, failing="bundle", raises=SystemExit(3))
    assert wrapper.main(["--only", "lint,bundle"]) == 1
    assert calls == ["lint", "bundle"]
    _, err = capsys.readouterr()
    assert err == STOP.format("bundle", "SystemExit(3)", "none") + "\n"


# C30 — Amendment 9, W9: with stdout a pipe, the banner reaches it before the step's child
# writes. Through the command: in process a missing flush cannot be seen.
def test_c30_the_banner_reaches_a_pipe_before_the_steps_child_writes(tmp_path):
    wrapper = _wrapper()
    del wrapper  # the import is the whole check here; the driver is what runs
    # The driver inherits this environment. PYTHONUNBUFFERED in it would flush every line of the
    # driver and hide a missing flush: it is left out, whatever the caller has.
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONUNBUFFERED"}
    result = subprocess.run(
        [sys.executable, "-c", DRIVER, str(SCRIPT.parents[1])],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        BANNER.format("child"),
        "from the child",
        OK.format(1, 1),
    ]


# C31 — Amendment 9, W9: the success line and the stop line are flushed when they are written.
@pytest.mark.parametrize(
    "failing, stream", [(None, "stdout"), ("bundle", "stderr")], ids=["ok", "stopped"]
)
def test_c31_the_success_line_and_the_stop_line_are_flushed(monkeypatch, failing, stream):
    wrapper = _wrapper()
    spies = {"stdout": _StreamSpy(), "stderr": _StreamSpy()}
    for name, spy in spies.items():
        monkeypatch.setattr(sys, name, spy)
    _toy(monkeypatch, wrapper, failing=failing)
    assert wrapper.main([]) == (0 if failing is None else 1)
    if failing is None:
        line = OK.format(11, 11)
    else:
        line = STOP.format("bundle", 1, LATER["bundle"])
    # The flush is what W9 asks for; whether the line and its newline were written in one call or
    # two, and how often the stream is flushed after it, is the wrapper's business.
    events = spies[stream].events
    assert events[-1] == "flush"
    assert "".join(event for event in events[:-1] if event != "flush").endswith(line + "\n")


# C32 — W15: a colour the environment asks for does not reach the wrapper's own lines.
def test_c32_a_colour_the_environment_asks_for_does_not_reach_the_wrappers_lines(
    monkeypatch, capsys
):
    wrapper = _wrapper()
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.delenv("NO_COLOR", raising=False)
    # PYTHON_COLORS=0 in the environment turns colour off for ANY wrapper, and would hide one.
    monkeypatch.delenv("PYTHON_COLORS", raising=False)
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--only", "nope"])
    assert info.value.code == 2
    out, err = capsys.readouterr()
    assert err.splitlines()[0].startswith(USAGE)
    assert err.splitlines()[-1].startswith("check_contracts.py: error:")
    assert "\x1b" not in err
    assert "\x1b" not in out
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--help"])
    assert info.value.code == 0
    out, _ = capsys.readouterr()
    assert out.startswith(USAGE)
    assert "\x1b" not in out


# C33 — W5, B8: a child's own output is not captured; it passes through, both streams.
def test_c33_a_childs_own_output_passes_through_on_both_streams(monkeypatch, capfd, tmp_path):
    wrapper = _wrapper()
    script = 'echo "from the child, out"; echo "from the child, err" >&2; exit 0'
    _fake_tool(_only_on_path(monkeypatch, tmp_path / "bin", tmp_path), "npm", script)
    assert wrapper.step_install() == 0
    out, err = capfd.readouterr()
    assert out == "from the child, out\n"
    assert err == "from the child, err\n"


# C34 — B11, W11: the help is built from the table when it is asked for, not at import.
def test_c34_the_help_is_built_from_the_table_when_it_is_asked_for(monkeypatch, capsys):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper, names=("extra", "later"))
    with pytest.raises(SystemExit) as info:
        wrapper.main(["--help"])
    assert info.value.code == 0
    out, _ = capsys.readouterr()
    assert "extra" in out
    assert "later" in out
    assert "install" not in out
    assert "oasdiff" not in out


# H28 — W5: a child killed by a signal fails its step with that signal's number, one line.
def test_h28_a_child_killed_by_a_signal_fails_the_step_with_that_status(
    monkeypatch, capsys, tmp_path
):
    wrapper = _wrapper()
    _fake_tool(_only_on_path(monkeypatch, tmp_path / "bin", tmp_path), "npm", script="kill -9 $$")
    assert wrapper.step_install() == -9
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "check install: error: npm ci exited -9\n"


def _command_with(bin_dir: Path, *arguments: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run the wrapper as a command, from `cwd`, with `bin_dir` alone on PATH.

    `_command` gives the command no tool at all. This gives it the toys a test made in `bin_dir`
    (`_fake_tool`), and nothing else: no node, no git.
    """
    env = {**os.environ, "PATH": str(bin_dir), "FAKE_TOOL_LOG": str(cwd / "tool.log")}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *arguments],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


# H29 — W5, W10, B6, B10: as a command, a step that fails ends the command with status 1.
def test_h29_as_a_command_a_failing_step_ends_the_command_with_status_one(tmp_path):
    wrapper = _wrapper()
    del wrapper  # the import is the whole check here; the command is what runs
    result = _command("--only", "install", cwd=tmp_path)
    assert result.returncode == 1
    assert result.stdout == BANNER.format("install") + "\n"
    assert result.stderr == (
        "check install: error: npm is not on PATH; the step did not run\n"
        + STOP.format("install", 1, "none")
        + "\n"
    )


# H30 — W10, B10: as a command, a step that passes ends the command with status 0.
def test_h30_as_a_command_a_passing_step_ends_the_command_with_status_zero(tmp_path):
    wrapper = _wrapper()
    del wrapper  # the import is the whole check here; the command is what runs
    _fake_tool(tmp_path / "bin", "npm", script="exit 0")
    result = _command_with(tmp_path / "bin", "--only", "install", cwd=tmp_path)
    assert result.returncode == 0
    assert result.stdout == BANNER.format("install") + "\n" + OK.format(1, 11) + "\n"
    assert result.stderr == ""
