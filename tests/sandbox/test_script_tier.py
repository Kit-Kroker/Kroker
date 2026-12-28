"""027 T206 (stage BE-2): the ``script`` tier, its command and what reaches a script
(FR-PLT-022, concept §14.5).

The tier runs agent-written Python in Monty, a Python subset in Rust, inside the worker's own
process: no filesystem, network or environment unless handed in. Every row here asks the real
sandbox, which needs no engine and no daemon: a command costs a few milliseconds. This file holds
what the tier is, what a command may be, what never reaches a script, the environment it is
handed, the subset a script can use, and how a command ends. Its bounds, its lifetime, its host,
its concurrency and its policy are in ``test_script_tier_bounds.py``. The fix pass of the review
(2026-12-23) added rows to both; each was red on the tree the review read, unless its comment says
it holds a bound that only a change can show.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from sdlc.sandbox import (
    ExecResult,
    SandboxError,
    SandboxLimits,
    SandboxRuntime,
    SandboxSpecError,
    SandboxTier,
)
from sdlc.sandbox.script import SCRIPT_IMAGE
from tests.sandbox.script_tier import (
    LEVEL,
    SENTINEL,
    SMALL,
    run_script,
    runtime_of,
    spec_of,
)


# What a sandbox of this tier is.
def test_ensure_says_the_tier_and_what_the_sandbox_says_it_is() -> None:
    sandbox = runtime_of().ensure(spec_of())

    assert sandbox.tier is SandboxTier.SCRIPT
    assert sandbox.isolation == LEVEL
    assert isinstance(runtime_of(), SandboxRuntime)


def test_the_tier_has_one_image_and_refuses_another_by_name() -> None:
    runtime = runtime_of()

    for image in ("python:3.13", "kroker-sandbox:test", "monty:latest"):
        with pytest.raises(SandboxSpecError, match="image"):
            runtime.ensure(spec_of(image=image))


def test_a_cpu_limit_under_one_is_refused_because_the_tier_runs_one_thread() -> None:
    runtime = runtime_of()

    with pytest.raises(SandboxSpecError, match="cpus"):
        runtime.ensure(spec_of(limits=SandboxLimits(cpus=0.5)))
    assert runtime.ensure(spec_of(limits=SandboxLimits(cpus=1))).tier is SandboxTier.SCRIPT


def test_processes_and_disk_cannot_be_exceeded_so_the_tier_takes_any_limit() -> None:
    assert runtime_of().ensure(spec_of(limits=SMALL)).tier is SandboxTier.SCRIPT


# A command is Python and nothing else.
@pytest.mark.parametrize("interpreter", ["python", "python3"])
def test_exec_takes_python_dash_c_the_code_and_returns_both_streams(interpreter: str) -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())

    result = runtime.exec(
        sandbox, [interpreter, "-c", "import sys\nprint('out')\nprint('err', file=sys.stderr)"]
    )

    assert isinstance(result, ExecResult)
    assert result.exit_code == 0
    assert result.stdout == "out\n"
    assert result.stderr == "err\n"
    assert result.duration_ms >= 0
    assert result.truncated == 0


@pytest.mark.parametrize(
    "command",
    [
        ["sh", "-c", "ls"],
        ["pytest"],
        ["python3", "-m", "pytest"],
        ["python3", "script.py"],
        ["python3", "-uc", "print(1)"],
        ["python3", "-c"],
        ["python3", "-c", "print(1)", "extra"],
        [],
    ],
)
def test_any_other_command_is_refused_by_name_before_anything_runs(command: list[str]) -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())

    with pytest.raises(SandboxError, match="python -c"):
        runtime.exec(sandbox, command)


def test_a_workdir_is_refused_because_the_tier_has_no_filesystem() -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())

    with pytest.raises(SandboxError, match="workdir"):
        runtime.exec(sandbox, ["python3", "-c", "print(1)"], workdir="/tmp")


# No filesystem, network or environment unless handed in. Each is the sandbox's own refusal.
REFUSED = [
    ("open('/etc/passwd').read()", "PermissionError"),
    ("open('/tmp/kroker-t206-probe', 'w').write('x')", "PermissionError"),
    ("import os\nos.listdir('/')", "PermissionError"),
    ("from pathlib import Path\nPath('/etc/passwd').read_text()", "PermissionError"),
    ("from pathlib import Path\nPath('/tmp/kroker-t206-probe').write_text('x')", "PermissionError"),
    ("import os\nos.urandom(16)", "'os.urandom' is not supported"),
    ("import socket", "No module named 'socket'"),
    ("import subprocess", "No module named 'subprocess'"),
    ("import ctypes", "No module named 'ctypes'"),
    ("import threading", "No module named 'threading'"),
    ("import multiprocessing", "No module named 'multiprocessing'"),
    ("import ssl", "No module named 'ssl'"),
    ("import urllib.request", "No module named 'urllib.request'"),
    ("import select", "No module named 'select'"),
    ("import pydantic", "No module named 'pydantic'"),
    ("import sdlc", "No module named 'sdlc'"),
    ("__import__('os').environ", "NameError"),
    ("exec('import socket')", "No module named 'socket'"),
    ("eval(\"open('/etc/passwd').read()\")", "PermissionError"),
    ("import asyncio\nasyncio.open_connection('127.0.0.1', 7233)", "AttributeError"),
    ("import asyncio\nasyncio.create_subprocess_exec('ls')", "AttributeError"),
    ("import asyncio\nasyncio.create_subprocess_shell('ls')", "AttributeError"),
    ("import os\nos.system('id')", "AttributeError"),
    ("import os\nos.popen('id')", "AttributeError"),
    ("import os\nos.fork()", "AttributeError"),
    ("import os\nos.execv('/bin/sh', ['sh'])", "AttributeError"),
    ("import sys\nsys._getframe(0)", "AttributeError"),
]


@pytest.mark.parametrize(("code", "said"), REFUSED)
def test_nothing_of_the_host_reaches_a_script(code: str, said: str) -> None:
    result = run_script(code)

    assert result.exit_code == 1
    assert said in result.stderr


def test_a_file_of_the_host_is_not_readable_even_by_its_real_path(tmp_path: Path) -> None:
    canary = tmp_path / "canary.txt"
    canary.write_text("the host wrote this")

    result = run_script(f"open({str(canary)!r}).read()")

    assert result.exit_code == 1
    assert "PermissionError" in result.stderr
    assert "the host wrote this" not in result.stdout


def test_the_hosts_own_environment_stays_out_whatever_a_script_asks_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The spec hands in an environment; here an empty one. So `os.getenv` is answered, and the
    # answer for everything is: not given.
    monkeypatch.setenv(SENTINEL, "the-worker-knows-this")
    monkeypatch.setenv("PATH", "/a/path/only/the/worker/has")

    result = run_script(
        f"import os\nprint(os.getenv({SENTINEL!r}), os.getenv('PATH'), os.getenv('A', 'default'))"
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "None None default\n"


# The environment is handed in, exactly.
def test_with_no_environment_named_a_script_has_none() -> None:
    result = run_script("import os\nprint(os.getenv('HOME'), dict(os.environ))")

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "None {}\n"


def test_a_script_sees_exactly_the_environment_its_spec_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(SENTINEL, "the-worker-knows-this")
    asked = (
        "import json, os\n"
        "print(json.dumps({'task': os.getenv('TASK_VAR'), 'token': os.environ['TOKEN'], "
        f"'sentinel': os.getenv({SENTINEL!r}, 'was-read'), "
        "'missing': os.getenv('NOPE', 'default'), 'all': dict(os.environ)}))"
    )

    result = run_script(asked, env={"TASK_VAR": "1", "TOKEN": "s3cr3t"})

    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout) == {
        "task": "1",
        "token": "s3cr3t",
        "sentinel": "was-read",
        "missing": "default",
        "all": {"TASK_VAR": "1", "TOKEN": "s3cr3t"},
    }


def test_a_script_cannot_change_the_environment_the_next_one_is_given() -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of(env={"TASK_VAR": "1"}))

    runtime.exec(sandbox, ["python3", "-c", "import os\nos.environ['NEW'] = 'x'"])
    after = runtime.exec(sandbox, ["python3", "-c", "import os\nprint(os.getenv('NEW'))"])

    assert after.exit_code == 0
    assert after.stdout == "None\n"


# What a script can use: the subset the pinned Monty has, measured on 1.0.0.
PRESENT = (
    "sys os time random collections functools itertools dataclasses base64 binascii typing "
    "pathlib unicodedata datetime math json re asyncio copy"
).split()


def test_the_modules_the_pinned_monty_has_are_there() -> None:
    result = run_script("\n".join(f"import {name}" for name in PRESENT) + "\nprint('all imported')")

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "all imported\n"


def test_the_clock_and_entropy_are_readable_which_monty_names_as_its_two_exceptions() -> None:
    result = run_script(
        "import datetime, random, time\n"
        "print(time.time() > 0, datetime.date.today().year >= 2026, 0 <= random.random() < 1)"
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "True True True\n"


def test_a_script_cannot_wait_sleep_returns_at_once() -> None:
    started = time.monotonic()

    result = run_script(
        "import time\nfor i in range(12):\n    time.sleep(9.5)\nprint('awake')", timeout_s=1
    )

    assert time.monotonic() - started < 2
    assert result.exit_code == 0
    assert result.stdout == "awake\n"


def test_asyncio_still_yields_at_sleep_zero() -> None:
    result = run_script(
        "import asyncio\n"
        "async def slow():\n    await asyncio.sleep(5)\n    return 'slow'\n"
        "async def quick():\n    for i in range(3):\n        await asyncio.sleep(0)\n"
        "    return 'quick'\n"
        "async def main():\n    return await asyncio.gather(slow(), quick())\n"
        "print(asyncio.run(main()))"
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "['slow', 'quick']\n"


# How a command ends: as `python -c` would end it.
def _under_cpython(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)


def _frames(traceback: str, token: str) -> list[str]:
    """A traceback without its caret lines and with one name for the script's file: Monty's carets
    under a call are simpler than CPython's (``~~~`` for ``~^^``), its frames are the same."""
    kept = [line for line in traceback.splitlines() if line.strip() and not set(line) <= set(" ~^")]
    return [line.replace(token, "<script>") for line in kept]


def test_an_uncaught_exception_ends_as_it_would_under_cpython() -> None:
    code = "def f():\n    return 1 / 0\nf()"

    result = run_script(code)
    cpython = _under_cpython(code)

    assert result.exit_code == cpython.returncode == 1
    assert _frames(result.stderr, "<python-input-0>") == _frames(cpython.stderr, "<string>")


def test_what_was_printed_before_the_error_is_kept() -> None:
    result = run_script("import sys\nprint('before')\nprint('also before', file=sys.stderr)\n1 / 0")

    assert result.exit_code == 1
    assert result.stdout == "before\n"
    assert result.stderr.startswith("also before\nTraceback (most recent call last):\n")


def test_a_syntax_error_is_exit_one_with_its_message() -> None:
    result = run_script("x =")

    assert result.exit_code == 1
    assert result.stderr.endswith("SyntaxError: Expected an expression\n")


def test_a_bare_system_exit_is_success_and_one_with_a_message_is_exit_one_as_in_cpython() -> None:
    plain = run_script("print('a')\nraise SystemExit")
    with_words = run_script("raise SystemExit('bye')")
    cpython = _under_cpython("print('a')\nraise SystemExit")
    cpython_words = _under_cpython("raise SystemExit('bye')")

    assert (plain.exit_code, plain.stdout, plain.stderr) == (
        cpython.returncode,
        cpython.stdout,
        cpython.stderr,
    )
    assert (with_words.exit_code, with_words.stderr) == (
        cpython_words.returncode,
        cpython_words.stderr,
    )


def test_an_assert_fails_as_it_does_in_cpython_without_the_introspected_message() -> None:
    result = run_script("assert [1, 2] == {1: 1}")

    assert result.exit_code == 1
    assert result.stderr.endswith("AssertionError\n")
    assert "assert [" not in result.stderr.splitlines()[-1]


@pytest.mark.parametrize("code", ["", "\n\n", "# only a comment"])
def test_an_empty_or_comment_only_script_is_exit_zero_with_no_output(code: str) -> None:
    result = run_script(code)

    assert (result.exit_code, result.stdout, result.stderr) == (0, "", "")


def test_the_trailing_expression_is_not_printed_as_under_dash_c() -> None:
    result = run_script("1 + 1")

    assert (result.exit_code, result.stdout) == (0, "")


# The fix pass of the review (2026-12-23): what a command may be, what reaches a script, and
# how it ends where Monty 1.0.0 is not CPython. The tier does not hide the last: it is exit 1, and
# the operations page names the forms.
@pytest.mark.parametrize(
    "code",
    [
        "x = [7] * 8_000_000\nx",
        "x = [7] * 8_000_000\nx  # a note \\",
        "x = [7] * 8_000_000\nx  # a note \\\\",
        'x = [7] * 8_000_000\nx  # it\'s a "note" \\',
        "x = [7] * 8_000_000\nx\n# a note \\",
    ],
)
def test_the_value_of_the_last_expression_costs_the_host_nothing(code: str) -> None:
    # The client converts the value of the last expression statement for the host, outside the
    # sandbox's memory limit and both clocks. Under `python -c` nothing crosses, and nothing does
    # here: this list, as a last expression, ended the worker under 256 MiB and cost the host
    # 755 MiB without a limit. The other shapes end in a backslash that is inside a comment: it
    # joins nothing, so the expression stands after the code as after any other.
    result = run_script(code, limits=SandboxLimits(cpus=1, memory_mb=256))

    assert result.exit_code == 0, result.stderr[-300:]


def test_a_line_ending_in_a_continuation_is_a_syntax_error_as_under_cpython() -> None:
    # Nothing stands after such code: anything would join the statement it left dangling. Measured
    # before that rule: `x = \\` given a line after it ran as `x = None`, in success. A syntax error
    # runs none of the script, here as under CPython.
    code = "print('before')\nx = \\"

    result = run_script(code)
    cpython = _under_cpython(code)

    assert result.exit_code == cpython.returncode == 1
    assert (result.stdout, cpython.stdout) == ("", "")
    assert "SyntaxError" in result.stderr and "SyntaxError" in cpython.stderr


def test_a_backslash_inside_a_comment_joins_nothing_so_the_script_runs() -> None:
    result = run_script("print('a')  # a note \\")

    assert (result.exit_code, result.stdout) == (0, "a\n")


@pytest.mark.parametrize(
    "code",
    [
        "def f():",
        "if x == 1:\nelse:",
        "for i in range(3):",
        "try:\n    pass\nexcept ValueError:",
        "print(1,",
        "x = \\",
        "x = \\\n\n",
        "x = 1 + \\\n   ",
        "assert \\",
        "x = lambda: \\",
        "x = '#' or \\",
        "if '#': \\",
        "x = '#' + \\",
        "x = f\"{'#'}\" or \\",
        "x = 1 + \\",
        "x = a or \\",
        "print(\\",
        "x = [1, \\",
    ],
)
def test_code_that_ends_incomplete_stays_a_syntax_error(code: str) -> None:
    # What stands after the code must not complete a header that has no body, nor close a bracket.
    result = run_script(code)

    assert result.exit_code == 1
    assert "SyntaxError" in result.stderr


def test_a_command_that_is_not_a_sequence_of_words_is_refused_by_name() -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())

    with pytest.raises(SandboxError, match="sequence of words"):
        runtime.exec(sandbox, "print(1)")  # type: ignore[arg-type]
    with pytest.raises(SandboxError, match="sequence of words"):
        runtime.exec(sandbox, None)  # type: ignore[arg-type]
    for word in (b"print(1)", None):
        with pytest.raises(SandboxError, match="text"):
            runtime.exec(sandbox, ["python3", "-c", word])  # type: ignore[list-item]


def test_the_image_the_tier_takes_is_the_one_the_page_names() -> None:
    assert SCRIPT_IMAGE == "monty"


def test_an_environment_value_that_is_not_text_is_refused_before_the_sandbox_hears_of_it() -> None:
    # A lone surrogate is not UTF-8, and the client would fail at the script's first read of it.
    with pytest.raises(SandboxSpecError, match="env"):
        runtime_of().ensure(spec_of(env={"TASK_VAR": "a\ud800b"}))


# How a command ends, where Monty 1.0.0 is not CPython. The tier does not hide it: it is exit 1,
# and the operations page names the forms.
@pytest.mark.parametrize(
    "code",
    [
        "raise SystemExit(0)",
        "raise SystemExit(None)",
        "raise SystemExit(False)",
        "raise ValueError(404)",
        "raise ValueError('a', 'b')",
        "raise KeyError(1)",
    ],
)
def test_an_exception_may_take_no_argument_or_one_string_which_is_monty_1_0_0_s_limit(
    code: str,
) -> None:
    # Not CPython's rule, where `raise SystemExit(0)` is success and an exception takes any
    # argument; and not the tier's choice: on 1.0.0 the sandbox calls it an internal error. There is
    # no `sys.exit`, so this is the form an agent writes for "stop here, successfully".
    result = run_script(code)

    assert result.exit_code == 1
    assert "Internal error in monty" in result.stderr


def test_an_empty_system_exit_message_reads_as_the_bare_form_on_monty_1_0_0() -> None:
    # CPython exits 1 for it. Monty words the bare form as a code of '', so the tier cannot tell
    # the two apart, and reads both as success.
    result = run_script("raise SystemExit('')")

    assert (result.exit_code, result.stderr) == (0, "")


# What the subset of 1.0.0 lacks, pinned so that a new pin is noticed. Measured; the operations page
# lists them.
LACKING = [
    ("import sys\nsys.exit(0)", "AttributeError"),
    ("import sys\nsys.stdout.flush()", "AttributeError"),
    ("class Mine(Exception):\n    pass", "NotImplementedError"),
    ("def numbers():\n    yield 1\nlist(numbers())", "NotImplementedError"),
    ("match 1:\n    case 1:\n        pass", "NotImplementedError"),
    (
        "def once(method):\n    return method\nclass A:\n    @once\n    def m(self):\n        pass",
        "NotImplementedError",
    ),
    ("a = 1\na" + " or a" * 198, "Source is too deeply nested"),
]


@pytest.mark.parametrize(("code", "said"), LACKING)
def test_what_the_subset_lacks_is_pinned_so_that_a_new_pin_is_noticed(code: str, said: str) -> None:
    result = run_script(code)

    assert result.exit_code == 1
    assert said in result.stderr


def test_return_at_module_level_ends_the_script_in_success_skipping_what_follows() -> None:
    result = run_script("print('a')\nreturn\nprint('b')")

    assert (result.exit_code, result.stdout) == (0, "a\n")
