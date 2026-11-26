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

# R-09's order, as T030 delivers it. T038 adds "engine" after "roles"; T077 adds "parity" after it.
R09_ORDER = (
    "install",
    "lint",
    "bundle",
    "examples",
    "scenarios",
    "permissions",
    "roles",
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
LATER = {"bundle": "examples, scenarios, permissions, roles, codegen, oasdiff"}


# H01 — B2: the steps are the nine of R-09's order, by name.
def test_h01_the_steps_are_the_nine_in_r09_order():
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
    assert out.splitlines() == [BANNER.format(n) for n in R09_ORDER] + [OK.format(9, 9)]
    assert err == ""


# H07 — B7: under --only the success line says how many ran of how many the table holds.
def test_h07_under_only_the_success_line_counts_ran_of_the_table(monkeypatch, capsys):
    wrapper = _wrapper()
    _toy(monkeypatch, wrapper)
    assert wrapper.main(["--only", "lint,bundle"]) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines() == [BANNER.format("lint"), BANNER.format("bundle"), OK.format(2, 9)]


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
    assert out.splitlines()[-1] == OK.format(1, 9)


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
    later = "lint, bundle, examples, scenarios, permissions, roles, codegen, oasdiff"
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
    assert out.splitlines()[-1] == OK.format(9, 9)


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
