"""The recogniser for contract commands and the exit recorder (feature 029, T005).

Written red. Every recogniser test imports the module inside the test body,
so a missing module makes each test FAIL with ImportError. The recorder
tests run the script by path with ``-I``; they fail the same way.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

MARKER = "§REC§"
FIXTURE = Path(__file__).parent / "qa" / "fixtures" / "recorded_contracts.json"


def _api():
    from sdlc.toolchain import runners

    return runners


def _corpus() -> list[dict]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["contracts"]


def _all_commands() -> list[tuple[str, str, str]]:
    return [(c["run"], c["task"], cmd) for c in _corpus() for cmd in c["commands"]]


def _check_offsets(cmd: str, recorder_at: tuple[int, ...]) -> None:
    assert list(recorder_at) == sorted(set(recorder_at)), recorder_at
    assert all(0 <= off <= len(cmd) for off in recorder_at), recorder_at


def _expected_insert(cmd: str, offsets: tuple[int, ...]) -> str:
    out = cmd
    for off in sorted(offsets, reverse=True):
        out = out[:off] + MARKER + " " + out[off:]
    return out


# ---------------------------------------------------------------------------
# (1) Known runners: kind "test", one recorder position per runner.
# Columns: command, number of runners, text that the first position starts with.
# ---------------------------------------------------------------------------

TEST_FORMS = [
    pytest.param("pytest", 1, "pytest", id="pytest"),
    pytest.param("pytest tests -q", 1, "pytest", id="pytest-with-args"),
    pytest.param("py.test tests", 1, "py.test", id="py.test"),
    pytest.param("tox", 1, "tox", id="tox"),
    pytest.param("nox -s tests", 1, "nox", id="nox"),
    pytest.param("go test ./...", 1, "go", id="go-test"),
    pytest.param("python -m pytest", 1, "python", id="python-m-pytest"),
    pytest.param("python3 -m pytest tests", 1, "python3", id="python3-m-pytest"),
    pytest.param("python -m unittest discover", 1, "python", id="python-m-unittest"),
    pytest.param("python -m tox -e py", 1, "python", id="python-m-tox"),
    pytest.param("python -m nox -s tests", 1, "python", id="python-m-nox"),
    pytest.param(".venv/bin/python -m pytest tests", 1, ".venv/bin/python", id="path-python"),
    pytest.param("/usr/bin/python3 -m unittest", 1, "/usr/bin/python3", id="absolute-path-python"),
    pytest.param('".venv/bin/pytest" test_x.py', 1, '".venv/bin/pytest"', id="quoted-path-pytest"),
    pytest.param("'/opt/py/python' -m pytest", 1, "'/opt/py/python'", id="single-quoted-python"),
    pytest.param(
        '"/path/python" -m pytest test_bad.py', 1, '"/path/python"', id="double-quoted-python"
    ),
    pytest.param("python -X dev -m pytest", 1, "python", id="python-X-option"),
    pytest.param("python -W ignore -m pytest", 1, "python", id="python-W-option"),
    pytest.param("! pytest tests", 1, "pytest", id="bang"),
    pytest.param("if pytest tests; then echo ok; fi", 1, "pytest", id="if"),
    pytest.param("if true; then pytest tests; fi", 1, "pytest", id="then"),
    pytest.param("for i in 1; do pytest tests; done", 1, "pytest", id="do"),
    pytest.param("{ pytest tests; }", 1, "pytest", id="brace-group"),
    pytest.param("(pytest tests)", 1, "pytest", id="subshell"),
    pytest.param("PYTHONPATH=$(pwd) python -m pytest", 1, "python", id="assignment-with-subst"),
    pytest.param("PYTHONPATH=$(pwd) pytest", 1, "pytest", id="assignment-subst-pytest"),
    pytest.param('FOO="a b" pytest tests', 1, "pytest", id="assignment-quoted-value"),
    pytest.param("2>&1 pytest tests", 1, "pytest", id="redirection-before"),
    pytest.param("pytest tests 2>&1", 1, "pytest", id="redirection-after"),
    pytest.param("time -p pytest", 1, "pytest", id="time"),
    pytest.param("env -u FOO python -m pytest", 1, "python", id="env-unset"),
    pytest.param("env -i PATH=/x python -m pytest", 1, "python", id="env-clear"),
    pytest.param("timeout -k 5 10 python -m pytest", 1, "python", id="timeout-kill-after"),
    pytest.param("nohup pytest tests", 1, "pytest", id="nohup"),
    pytest.param("exec pytest tests", 1, "pytest", id="exec"),
    pytest.param("command pytest tests", 1, "pytest", id="command"),
    pytest.param("nice -n 5 pytest", 1, "pytest", id="nice"),
    pytest.param("uv run --extra dev pytest", 1, "uv", id="uv-run"),
    pytest.param("poetry run pytest", 1, "poetry", id="poetry-run"),
    pytest.param("pdm run pytest", 1, "pdm", id="pdm-run"),
    pytest.param("hatch run pytest", 1, "hatch", id="hatch-run"),
    pytest.param("pipenv run pytest", 1, "pipenv", id="pipenv-run"),
    pytest.param("coverage run -m pytest", 1, "coverage", id="coverage-run"),
    pytest.param('out="$(python -m pytest)"', 1, "python", id="command-substitution"),
    pytest.param('echo "$(pytest tests)"', 1, "pytest", id="substitution-in-double-quotes"),
    pytest.param("case x in x) python -m pytest;; esac", 1, "python", id="case-branch"),
    pytest.param("$((1<<2)) && pytest tests", 1, "pytest", id="arithmetic-before"),
    pytest.param("(( 1 << 2 )); pytest tests", 1, "pytest", id="arithmetic-statement"),
    pytest.param("cat <<< word\npytest tests", 1, "pytest", id="herestring-earlier-line"),
    pytest.param("python -m \\\n pytest test_bad.py", 1, "python", id="line-continuation"),
    pytest.param("f() { pytest tests; }\nf", 1, "pytest", id="runner-in-function"),
    pytest.param("pytest test_bad.py # check --help", 1, "pytest", id="comment-after-runner"),
    pytest.param('pytest x -k "not --help"', 1, "pytest", id="option-text-in-quotes"),
    pytest.param("pytest -- --help", 1, "pytest", id="after-double-dash"),
    pytest.param('pytest -k "--help"', 1, "pytest", id="option-inside-quotes"),
    pytest.param(
        "python -m pytest test_ok.py || python -m pytest test_ok.py",
        2,
        "python",
        id="two-runners-fallback",
    ),
    pytest.param("pytest tests && pytest tests", 2, "pytest", id="two-runners-and"),
    pytest.param("pip install pytest && python -m pytest", 1, "python", id="pip-then-runner"),
    pytest.param(
        "python - <<'END-PY'\nprint(1)\nEND-PY\npytest tests",
        1,
        "pytest",
        id="heredoc-hyphen-delimiter-then-runner",
    ),
    pytest.param(
        "python - <<\\PY\npytest = 1\nPY\npytest tests",
        1,
        "pytest",
        id="heredoc-backslash-delimiter-then-runner",
    ),
    pytest.param(
        "python - <<-'PY'\n\tpytest = 1\nPY\npytest tests",
        1,
        "pytest",
        id="heredoc-tab-strip-then-runner",
    ),
    # Reviewer findings on the first recogniser: each one read wrong once.
    pytest.param("cd tests && timeout 300 python -m unittest", 1, "python", id="timeout-after-cd"),
    pytest.param('echo "$(echo hi)" && pytest tests', 1, "pytest", id="subst-then-runner"),
    pytest.param('echo "$((1 + 2))" && pytest tests', 1, "pytest", id="arith-in-quotes"),
    pytest.param(
        'out="$(python -m pytest)" && pytest tests', 2, "python", id="subst-keeps-second-runner"
    ),
    pytest.param("x=$((1<<2))\npytest tests", 1, "pytest", id="arith-shift-not-heredoc"),
    pytest.param("py -3.11 -m pytest tests", 1, "py", id="py-launcher-version"),
    pytest.param("python 2>/dev/null -m pytest", 1, "python", id="redirect-before-dash-m"),
    pytest.param("FOO=$(pwd)/bar pytest tests", 1, "pytest", id="subst-then-path-assignment"),
    pytest.param("pytest -q 2>&1 | tail -20", 1, "pytest", id="pipe-after-runner"),
    pytest.param(
        "if [ -d tests ]; then pytest tests/; else pytest .; fi", 2, "pytest", id="if-else-runners"
    ),
    pytest.param("coverage run --source=x -m pytest", 1, "coverage", id="coverage-with-option"),
]


@pytest.mark.parametrize(("cmd", "runners", "starts"), TEST_FORMS)
def test_known_runner_form_is_test(cmd, runners, starts):
    r = _api().classify(cmd)
    assert r.kind == "test", (cmd, r)
    assert len(r.recorder_at) == runners, (cmd, r.recorder_at)
    _check_offsets(cmd, r.recorder_at)
    assert cmd[r.recorder_at[0] :].startswith(starts), (cmd, r.recorder_at)
    assert r.reason == ""


# ---------------------------------------------------------------------------
# (2) Not runners and words that are not commands: kind "probe".
# ---------------------------------------------------------------------------

PROBE_FORMS = [
    pytest.param("pytest --collect-only", id="collect-only"),
    pytest.param("pytest --co", id="co"),
    pytest.param("pytest --version", id="version"),
    pytest.param("pytest --help", id="help"),
    pytest.param("pytest --fixtures", id="fixtures"),
    pytest.param("pytest --markers", id="markers"),
    pytest.param("python -m pytest --collect-only", id="python-m-collect-only"),
    pytest.param("go test -list . ./...", id="go-test-list"),
    pytest.param('echo "pytest tests"', id="quoted-echo"),
    pytest.param("echo 'pytest'", id="single-quoted-echo"),
    pytest.param("# pytest tests", id="comment-only"),
    pytest.param("cat <<EOF\npytest tests\nEOF", id="heredoc-body-plain"),
    pytest.param(
        "python - <<'END-PY'\npytest = 1\nprint(pytest)\nEND-PY", id="heredoc-hyphen-body"
    ),
    pytest.param("python - <<\\PY\npytest = 1\nPY", id="heredoc-backslash-body"),
    pytest.param("python - <<-'PY'\n\tpytest = 1\nPY", id="heredoc-tab-body"),
    pytest.param("pip install pytest", id="pip-install-pytest"),
    pytest.param("python -m pip install pytest", id="python-m-pip-install-pytest"),
    pytest.param("pip install -r requirements.txt pytest", id="pip-install-requirements"),
    pytest.param("grep pytest README.md", id="grep-pytest"),
    pytest.param("echo pytest", id="echo-pytest"),
    pytest.param("make test", id="make-test-wrapper"),
    pytest.param("./run_tests.sh", id="run-tests-script"),
    pytest.param("false", id="false"),
    pytest.param("true", id="true"),
    pytest.param("test -f README.md", id="test-builtin"),
    pytest.param("python -c 'print(1)' -m pytest", id="python-c-then-dash-m"),
    pytest.param("pytest 2>&1 --collect-only", id="collect-only-after-redirection"),
    pytest.param("uv run echo pytest", id="uv-run-echo"),
    pytest.param("uv run pip install pytest", id="uv-run-pip"),
    pytest.param("poetry run grep pytest README.md", id="poetry-run-grep"),
    pytest.param("echo hi > /tmp/out pytest", id="redirect-target-named-pytest"),
    pytest.param("grep 2>/dev/null pytest README.md", id="grep-after-redirect"),
    pytest.param("pip install 2>/dev/null pytest", id="pip-install-after-redirect"),
    pytest.param(
        "test $(python -m pytest tests --collect-only -q | grep -c '::') -ge 25",
        id="subst-keeps-collect-only",
    ),
    pytest.param(
        "for p in beautifulsoup4 lxml markdown2 pytest pyquery; do grep -qx $p req; done",
        id="for-list-mentions-runner",
    ),
]


@pytest.mark.parametrize("cmd", PROBE_FORMS)
def test_not_a_runner_is_probe(cmd):
    r = _api().classify(cmd)
    assert r.kind == "probe", (cmd, r)
    assert r.recorder_at == ()
    assert r.reason != ""


# ---------------------------------------------------------------------------
# (3) Runners Kroker sees but cannot attach to, and other stacks: kind "whole".
# ---------------------------------------------------------------------------

WHOLE_FORMS = [
    pytest.param('bash -c "pytest tests"', id="bash-c-double"),
    pytest.param("sh -c 'pytest tests'", id="sh-c-single"),
    pytest.param("watch pytest", id="watch-argument"),
    pytest.param("xargs pytest", id="xargs-argument"),
    pytest.param("npm test", id="npm-test"),
    pytest.param("npm run test", id="npm-run-test"),
    pytest.param("pnpm test", id="pnpm-test"),
    pytest.param("yarn test", id="yarn-test"),
    pytest.param("bun test", id="bun-test"),
    pytest.param("vitest", id="vitest"),
    pytest.param("jest", id="jest"),
    pytest.param("mocha", id="mocha"),
    pytest.param("node --test", id="node-test"),
    pytest.param("cargo test", id="cargo-test"),
    pytest.param("mvn test", id="mvn-test"),
    pytest.param("mvn verify", id="mvn-verify"),
    pytest.param("gradle test", id="gradle-test"),
    pytest.param("./gradlew check", id="gradlew-check"),
    pytest.param("dotnet test", id="dotnet-test"),
    pytest.param("rspec", id="rspec"),
    pytest.param("phpunit", id="phpunit"),
    pytest.param(".venv\\Scripts\\python -m pytest tests", id="windows-backslash-python"),
    pytest.param(".venv\\Scripts\\pytest.exe tests", id="windows-backslash-pytest"),
    pytest.param('VAR=1 bash -c "pytest tests"', id="assignment-then-bash-c"),
    pytest.param('if true; then bash -c "pytest tests"; fi', id="then-bash-c"),
    pytest.param('! bash -c "pytest tests"', id="bang-bash-c"),
    pytest.param("npx vitest run", id="npx-vitest"),
]


@pytest.mark.parametrize("cmd", WHOLE_FORMS)
def test_visible_but_unattachable_runner_is_whole(cmd):
    r = _api().classify(cmd)
    assert r.kind == "whole", (cmd, r)
    assert r.recorder_at == ()
    assert r.reason != ""


# ---------------------------------------------------------------------------
# (4) No stack detected: every command is "whole", with no recorder positions.
# ---------------------------------------------------------------------------

NO_STACK_COMMANDS = [
    pytest.param("pytest tests", id="pytest"),
    pytest.param("python -m pytest", id="python-m-pytest"),
    pytest.param("grep -q x file", id="grep"),
    pytest.param("false", id="false"),
]


@pytest.mark.parametrize("cmd", NO_STACK_COMMANDS)
def test_no_stack_detected_makes_every_command_whole(cmd):
    r = _api().classify(cmd, stack_detected=False)
    assert r.kind == "whole", (cmd, r)
    assert r.recorder_at == ()


def test_no_stack_detected_applies_to_the_whole_recorded_corpus():
    runners = _api()
    for run, task, cmd in _all_commands():
        r = runners.classify(cmd, stack_detected=False)
        assert r.kind == "whole", (run, task, cmd, r)


# ---------------------------------------------------------------------------
# (5) The recorded contracts (SC-002 side): 35 with a test, 37 without.
# ---------------------------------------------------------------------------


def test_recorded_corpus_has_148_commands_in_72_contracts():
    _api()  # the recogniser must exist before the corpus is used
    contracts = _corpus()
    assert len(contracts) == 72
    assert sum(len(c["commands"]) for c in contracts) == 148


@pytest.mark.parametrize(
    "contract",
    _corpus(),
    ids=lambda c: f"{c['run']}-{c['task']}",
)
def test_recorded_contract_has_only_test_or_probe_commands(contract):
    runners = _api()
    for cmd in contract["commands"]:
        r = runners.classify(cmd)
        assert r.kind in {"test", "probe"}, (contract["run"], contract["task"], cmd, r)


def test_thirty_five_recorded_contracts_have_a_test_and_thirty_seven_do_not():
    runners = _api()
    with_test = [
        c for c in _corpus() if any(runners.classify(cmd).kind == "test" for cmd in c["commands"])
    ]
    assert len(with_test) == 35
    assert len(_corpus()) - len(with_test) == 37


def test_no_recorded_command_is_whole():
    runners = _api()
    kinds = [runners.classify(cmd).kind for _, _, cmd in _all_commands()]
    assert len(kinds) == 148
    assert "whole" not in kinds


# ---------------------------------------------------------------------------
# (6) insert_recorder: text changes only at the recorder positions.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("run", "task", "cmd"),
    [pytest.param(r, t, c, id=f"{r}-{t}-{i}") for i, (r, t, c) in enumerate(_all_commands())],
)
def test_insert_recorder_changes_only_the_recorder_positions(run, task, cmd):
    runners = _api()
    assert cmd.count(MARKER) == 0
    r = runners.classify(cmd)
    out = runners.insert_recorder(cmd, MARKER)
    if r.kind == "test":
        assert out == _expected_insert(cmd, r.recorder_at), (run, task, cmd)
    else:
        assert out == cmd, (run, task, cmd)


def test_insert_recorder_puts_marker_before_the_outer_program():
    runners = _api()
    assert runners.insert_recorder("python -m pytest tests", MARKER) == (
        f"{MARKER} python -m pytest tests"
    )
    assert runners.insert_recorder("uv run pytest", MARKER) == f"{MARKER} uv run pytest"


def test_insert_recorder_leaves_probes_and_whole_commands_unchanged():
    runners = _api()
    for cmd in ["grep -q x file", "npm test", "echo pytest", ""]:
        assert runners.insert_recorder(cmd, MARKER) == cmd


# ---------------------------------------------------------------------------
# (7) The exit recorder (sdlc.toolchain.record_exit), run by path with -I.
# It logs the runner's start and exit and returns the runner's own code.
# ---------------------------------------------------------------------------

TIMEOUT_S = 60


def _script() -> Path:
    """The recorder's path. Imported here so a missing module fails each test."""
    import sdlc.toolchain.record_exit as record_exit

    return Path(record_exit.__file__)


def _run(
    tmp_path: Path,
    program: list[str],
    *,
    n: str = "0",
    env: dict[str, str] | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[dict[str, object]]]:
    """Run the recorder in front of `program`; return its result and log lines."""
    script = _script()
    log = tmp_path / "rec.log"
    result = subprocess.run(
        [sys.executable, "-I", str(script), str(log), n, "--", *program],
        cwd=tmp_path,
        env=env if env is not None else dict(os.environ),
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S,
    )
    lines = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    return result, lines


def _program_printing_and_exiting(code: int) -> list[str]:
    return [sys.executable, "-c", f'print("hi"); raise SystemExit({code})']


def test_logs_start_then_exit_with_the_runner_code(tmp_path: Path) -> None:
    result, lines = _run(tmp_path, _program_printing_and_exiting(3))

    assert result.returncode == 3
    assert lines == [
        {"n": 0, "event": "start"},
        {"n": 0, "event": "exit", "code": 3},
    ]


def test_runner_exit_zero_is_returned_and_logged(tmp_path: Path) -> None:
    program = [sys.executable, "-c", "pass"]

    result, lines = _run(tmp_path, program)

    assert result.returncode == 0
    assert lines[-1] == {"n": 0, "event": "exit", "code": 0}


def test_missing_program_gives_127_and_no_start_line(tmp_path: Path) -> None:
    result, lines = _run(tmp_path, ["definitely-not-a-program-xyz"])

    assert result.returncode == 127
    assert [x for x in lines if x["event"] == "start"] == []
    assert lines == [{"n": 0, "event": "exit", "code": 127}]


def test_the_number_n_is_passed_through(tmp_path: Path) -> None:
    result, lines = _run(tmp_path, _program_printing_and_exiting(0), n="7")

    assert result.returncode == 0
    assert lines
    assert all(x["n"] == 7 for x in lines)


@pytest.mark.parametrize(
    "planted",
    [
        "subprocess.py",
        "sitecustomize.py",
    ],
)
def test_planted_module_in_working_folder_is_not_loaded(tmp_path: Path, planted: str) -> None:
    (tmp_path / planted).write_text("raise SystemExit('loaded the wrong module')\n")

    result, lines = _run(tmp_path, _program_printing_and_exiting(3))

    assert result.returncode == 3
    assert "loaded the wrong module" not in result.stderr
    assert lines == [
        {"n": 0, "event": "start"},
        {"n": 0, "event": "exit", "code": 3},
    ]


def test_environment_is_passed_on_to_the_runner(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["KROKER_REC_TEST"] = "hello"
    program = [sys.executable, "-c", "import os; print(os.environ['KROKER_REC_TEST'])"]

    result, _ = _run(tmp_path, program, env=env)

    assert result.returncode == 0
    assert "hello" in result.stdout


def test_read_log_pairs_start_and_exit() -> None:
    from sdlc.toolchain.record_exit import RunnerLog, read_log

    text = (
        json.dumps({"n": 0, "event": "start"})
        + "\n"
        + json.dumps({"n": 0, "event": "exit", "code": 3})
        + "\n"
    )

    assert read_log(text) == {0: RunnerLog(started=True, exits=[3], starts=1)}


def test_read_log_start_without_exit() -> None:
    from sdlc.toolchain.record_exit import RunnerLog, read_log

    text = json.dumps({"n": 0, "event": "start"}) + "\n"

    assert read_log(text) == {0: RunnerLog(started=True, exits=[], starts=1)}


def test_read_log_missing_program_only() -> None:
    from sdlc.toolchain.record_exit import RunnerLog, read_log

    text = json.dumps({"n": 0, "event": "exit", "code": 127}) + "\n"

    assert read_log(text) == {0: RunnerLog(started=False, exits=[127])}


def test_read_log_empty_text_gives_nothing() -> None:
    from sdlc.toolchain.record_exit import read_log

    assert read_log("") == {}


@pytest.mark.parametrize(
    ("program_name", "argv"),
    [
        ("go", ["test", "./..."]),
        ("tox", ["-q"]),
        ("nox", ["-s"]),
    ],
)
def test_stand_in_programs_run_and_record_their_arguments(
    tmp_path: Path, program_name: str, argv: list[str]
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    args_file = tmp_path / "args.txt"
    stand_in = bin_dir / program_name
    stand_in.write_text('#!/bin/sh\nprintf \'%s\\n\' "$@" >> "$REC_ARGS_FILE"\nexit 0\n')
    stand_in.chmod(0o755)

    env = dict(os.environ)
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    env["REC_ARGS_FILE"] = str(args_file)

    result, lines = _run(tmp_path, [program_name, *argv], env=env)

    assert result.returncode == 0
    assert lines[-1] == {"n": 0, "event": "exit", "code": 0}
    recorded = args_file.read_text().splitlines()
    assert recorded == argv


def test_runner_stdout_and_stderr_pass_through(tmp_path: Path) -> None:
    program = [
        sys.executable,
        "-c",
        "import sys; print('to-out'); print('to-err', file=sys.stderr)",
    ]

    result, _ = _run(tmp_path, program)

    assert result.returncode == 0
    assert "to-out" in result.stdout
    assert "to-err" in result.stderr


def test_runner_killed_by_signal_gives_nonzero_and_a_nonzero_log_code(
    tmp_path: Path,
) -> None:
    program = ["sh", "-c", "kill -TERM $$"]

    result, lines = _run(tmp_path, program)

    assert result.returncode != 0
    exit_lines = [x for x in lines if x["event"] == "exit"]
    assert len(exit_lines) == 1
    assert exit_lines[0]["code"] != 0


def test_module_imports_only_the_standard_library() -> None:
    source = _script().read_text()

    imported: set[str] = set()
    for node in ast.parse(source).body:
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported <= set(sys.stdlib_module_names), imported - set(sys.stdlib_module_names)
