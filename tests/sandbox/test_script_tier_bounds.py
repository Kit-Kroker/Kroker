"""027 T206 (stage BE-2): the bounds, the lifetime, the host, the concurrency and the policy of
the ``script`` tier.

The tier itself, its command and what reaches a script are in ``test_script_tier.py``; the helpers
are in ``script_tier.py``. Every row here asks the real sandbox; the one engine row builds the
worker image and runs the tier inside it. The fix pass of the review (2026-12-23) added rows to
this file; each was red on the tree the review read, unless its comment says it holds a bound that
only a change can show.
"""

from __future__ import annotations

import importlib.metadata
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest
import yaml

import sdlc.sandbox.script as script_module
from sdlc.profile import DEV, PROD
from sdlc.sandbox import (
    MAX_OUTPUT_BYTES,
    Sandbox,
    SandboxError,
    SandboxLimits,
    SandboxSpecError,
    SandboxTier,
    SandboxTimeout,
    SandboxUnavailable,
)
from sdlc.sandbox.policy import (
    SANDBOX_TIER_ENV,
    SandboxPolicyError,
    check_sandbox_tier,
    runtime_for,
)
from sdlc.sandbox.script import CEILING_S, ScriptRuntime, worker_binary
from tests.sandbox.engine import docker_row
from tests.sandbox.script_tier import (
    LEVEL,
    SMALL,
    monty_children,
    needs_proc,
    run_script,
    runtime_of,
    spec_of,
    spin,
    wait_until,
)

ROOT = Path(__file__).resolve().parents[2]


# Limits.
def test_a_script_past_its_timeout_is_a_timeout_never_an_exit_code() -> None:
    started = time.monotonic()

    with pytest.raises(
        SandboxTimeout, match="ran past 0.2 s and was ended inside the sandbox"
    ) as refused:
        run_script("while True:\n    pass", timeout_s=0.2)

    assert "sbx_run_t04" in str(refused.value)
    # The sandbox's own clock ends it at 0.2 s; the wall clock would be a second later.
    assert time.monotonic() - started < 1.0


def test_one_long_instruction_is_ended_by_the_wall_clock_too() -> None:
    # The sandbox's own clock waits for the interpreter's next checkpoint, and this instruction
    # has none for a long time (measured: 56 s for 10**10**8, for ever for 10**10**9).
    started = time.monotonic()

    with pytest.raises(SandboxTimeout, match="ran past 0.2 s and its worker was ended"):
        run_script("x = 10**10**9", timeout_s=0.2)

    # The wall clock waits its second past the timeout, so that the sandbox's own clock ends a
    # command it can reach first.
    assert 1.0 <= time.monotonic() - started < 3


def test_work_spread_between_calls_to_the_host_is_bounded_by_the_whole_command_s_clock() -> None:
    # Each call to the host starts the turn's clock and the wall clock again; a script may make
    # a thousand. Only the clock of the whole command sees the sum.
    started = time.monotonic()
    spread = "import os\nwhile True:\n    os.getenv('A')\n    x = sum(range(100000))"

    with pytest.raises(SandboxTimeout, match="ran past 0.5 s"):
        run_script(spread, timeout_s=0.5)

    assert time.monotonic() - started < 1.4


def test_memory_over_the_limit_is_the_scripts_memory_error() -> None:
    result = run_script("s = 'a' * (64 * 1024 * 1024)", limits=SMALL)

    assert result.exit_code == 1
    assert "MemoryError: memory limit exceeded" in result.stderr


def test_the_memory_limit_cannot_be_caught_and_ignored() -> None:
    result = run_script(
        "try:\n    s = 'a' * (64 * 1024 * 1024)\nexcept MemoryError:\n"
        "    print('caught')\nprint('continued')",
        limits=SMALL,
    )

    assert result.exit_code == 1
    assert "MemoryError: memory limit exceeded" in result.stderr
    assert result.stdout == ""


def test_recursion_is_bounded() -> None:
    result = run_script("def f():\n    return f()\nf()")

    assert result.exit_code == 1
    assert "RecursionError" in result.stderr


def test_without_a_timeout_a_command_is_bounded_by_the_ceiling_the_contract_allows() -> None:
    contract = yaml.safe_load(
        (ROOT / "api" / "agent-gateway" / "tools" / "sandbox.run.yaml").read_text(encoding="utf-8")
    )

    assert CEILING_S == contract["input"]["properties"]["timeout_seconds"]["maximum"]


def test_the_output_of_a_flood_is_kept_to_a_head_and_the_rest_is_counted() -> None:
    size = 20_000_000

    result = run_script(
        f"import sys\nprint('x' * {size})\nprint('y' * {size}, file=sys.stderr)\nprint('the end')"
    )

    assert result.exit_code == 0
    assert len(result.stdout) == len(result.stderr) == MAX_OUTPUT_BYTES
    printed = 2 * (size + 1) + len("the end\n")  # two floods with their newlines, then the end
    assert result.truncated == printed - 2 * MAX_OUTPUT_BYTES


# One command leaves nothing for the next.
def test_no_state_crosses_from_one_command_to_the_next() -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())
    runtime.exec(sandbox, ["python3", "-c", "import sys\nx = 1"])

    later = runtime.exec(sandbox, ["python3", "-c", "print(x)"])

    assert later.exit_code == 1
    assert "NameError: name 'x' is not defined" in later.stderr


def test_a_command_that_timed_out_costs_the_next_one_nothing() -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())
    with pytest.raises(SandboxTimeout):
        runtime.exec(sandbox, ["python3", "-c", "while True:\n    pass"], timeout_s=0.2)

    result = runtime.exec(sandbox, ["python3", "-c", "print('alive')"])

    assert result.stdout == "alive\n"


def test_a_sandbox_that_was_never_ensured_or_was_stopped_cannot_run_a_command() -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())
    runtime.stop(sandbox)

    for owner in (runtime_of(), runtime):
        with pytest.raises(SandboxError, match="not ensured"):
            owner.exec(sandbox, ["python3", "-c", "print(1)"])


# The host.
def test_where_the_worker_is_missing_the_tier_refuses_by_name() -> None:
    runtime = runtime_of(binary=Path("/nonexistent/monty"))

    with pytest.raises(SandboxUnavailable, match="pydantic-monty-runtime"):
        runtime.available()
    with pytest.raises(SandboxUnavailable, match="pydantic-monty-runtime"):
        runtime.ensure(spec_of())


def test_a_binary_that_is_not_the_monty_sandbox_is_refused_as_what_it_says() -> None:
    if not Path("/bin/true").exists():
        pytest.skip("no /bin/true on this host")
    runtime = runtime_of(binary=Path("/bin/true"))

    with pytest.raises(SandboxUnavailable, match="not the Monty sandbox"):
        runtime.available()


def test_the_worker_is_the_pinned_distributions_binary_neither_path_nor_monty_bin_chooses_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = tmp_path / "monty"
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(0o755)
    monkeypatch.setenv("MONTY_BIN", str(fake))
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    pinned = importlib.metadata.version("pydantic-monty-runtime")
    asked = subprocess.run([str(worker_binary()), "--version"], capture_output=True, text=True)

    assert worker_binary().name in ("monty", "monty.exe")
    assert worker_binary().is_file() and os.access(worker_binary(), os.X_OK)
    assert (asked.returncode, asked.stdout.strip().split()[-1]) == (0, pinned)
    assert run_script("print('the pinned worker ran')").stdout == "the pinned worker ran\n"


# Concurrency: at most the cap at once, and nothing crosses between sandboxes.
@needs_proc
def test_no_more_commands_run_at_once_than_the_cap() -> None:
    runtime = runtime_of(max_concurrent=1)
    sandbox = runtime.ensure(spec_of())
    outcomes: list[object] = []

    holder = threading.Thread(target=spin, args=(runtime, sandbox, outcomes, 1.0), daemon=True)
    holder.start()
    assert wait_until(lambda: bool(monty_children())), "the first command never started"
    started = time.monotonic()
    waited = runtime.exec(sandbox, ["python3", "-c", "print('second')"])
    took = time.monotonic() - started
    holder.join(5)

    assert not holder.is_alive()
    assert took >= 0.4, "the second command did not wait for the first"
    assert waited.stdout == "second\n"
    assert len(outcomes) == 1 and isinstance(outcomes[0], SandboxTimeout)


@needs_proc
def test_the_cap_is_the_number_given() -> None:
    runtime = runtime_of(max_concurrent=2)
    sandboxes = [runtime.ensure(spec_of(sandbox_id=f"sbx_{n}")) for n in range(2)]
    outcomes: list[object] = []
    threads = [
        threading.Thread(target=spin, args=(runtime, sandbox, outcomes, 0.5), daemon=True)
        for sandbox in sandboxes
    ]

    started = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    took = time.monotonic() - started

    assert all(not thread.is_alive() for thread in threads)
    assert len(outcomes) == 2 and all(isinstance(outcome, SandboxTimeout) for outcome in outcomes)
    assert took < 0.95, "two commands that may run together were run one after the other"


def test_commands_of_different_sandboxes_at_the_same_time_keep_their_own_environments() -> None:
    runtime = runtime_of()
    sandboxes = {
        name: runtime.ensure(spec_of(sandbox_id=f"sbx_{name}", env={"TOKEN": name}))
        for name in ("alpha", "beta", "gamma", "delta")
    }
    shown: dict[str, str] = {}

    def ask(name: str, sandbox: object) -> None:
        for _ in range(5):
            result = runtime.exec(
                sandbox, ["python3", "-c", "import os\nprint(os.getenv('TOKEN'))"]
            )  # type: ignore[arg-type]
            shown[name] = result.stdout.strip()

    threads = [threading.Thread(target=ask, args=pair) for pair in sandboxes.items()]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)

    assert shown == {name: name for name in sandboxes}


@needs_proc
def test_no_worker_outlives_its_command_not_even_for_a_failure_the_caller_keeps() -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())
    before = monty_children()

    for _ in range(3):
        runtime.exec(sandbox, ["python3", "-c", "print(1)"])
    kept: list[BaseException] = []
    for _ in range(3):
        with pytest.raises(SandboxTimeout) as refused:
            runtime.exec(sandbox, ["python3", "-c", "while True:\n    pass"], timeout_s=0.2)
        kept.append(
            refused.value
        )  # a caller that holds the failure; its context holds the sandbox's error

    # Counted while the failures are held: a pool left open keeps a worker alive for each.
    assert wait_until(lambda: monty_children() <= before), monty_children() - before
    del kept


# The policy: the tree builds the tier, and the tier is asked for by name. It is no tier for a
# worker's code tasks (a harness CLI needs an OS tier), so no worker boots with it configured.
@pytest.mark.parametrize("profile", [DEV, PROD])
def test_the_tier_is_built_and_no_worker_boots_with_it_as_its_tier(profile: str) -> None:
    assert isinstance(runtime_for("script"), ScriptRuntime)
    with pytest.raises(SandboxPolicyError, match="asked for by name") as refused:
        check_sandbox_tier({"KROKER_PROFILE": profile, SANDBOX_TIER_ENV: "script"})
    assert f"{SANDBOX_TIER_ENV}=script" in str(refused.value)


# The fix pass of the review (2026-12-23): every row here was red on the tree the review read,
# unless its comment says it holds a bound that only a change can show.
def test_a_script_cannot_forge_the_sandboxs_own_timeout_by_its_words() -> None:
    # A script decides what it raises. The sandbox's own limit has no frame; a raised error has one.
    result = run_script("print('pretending')\nraise TimeoutError('time limit exceeded')")

    assert result.exit_code == 1
    assert result.stdout == "pretending\n"
    assert "Traceback (most recent call last):" in result.stderr
    assert result.stderr.endswith("TimeoutError: time limit exceeded\n")


def test_without_a_timeout_the_ceiling_bounds_the_command(monkeypatch: pytest.MonkeyPatch) -> None:
    # Holds the bound only a change can show: the value is compared with the contract elsewhere.
    monkeypatch.setattr(script_module, "CEILING_S", 0.3)
    started = time.monotonic()

    with pytest.raises(SandboxTimeout, match="ran past the tier's ceiling of 0.3 s"):
        run_script("while True:\n    pass")

    assert time.monotonic() - started < 2.5


def test_a_worker_that_never_answers_is_refused_within_the_ready_timeout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Holds the bound only a change can show: the probe carries no clock of the sandbox's own,
    # so the pool's wall clock is what ends it.
    hanging = tmp_path / "monty"
    hanging.write_text("#!/bin/sh\nexec sleep 40\n")
    hanging.chmod(0o755)
    monkeypatch.setattr(script_module, "READY_TIMEOUT_S", 0.5)
    runtime = runtime_of(binary=hanging)
    started = time.monotonic()

    with pytest.raises(SandboxUnavailable):
        runtime.available()

    assert time.monotonic() - started < 5


def test_a_traceback_is_bounded_like_any_other_output_and_keeps_its_last_line() -> None:
    # The message of an exception is as long as the script makes it, and a source line as long as
    # the code. What says what went wrong is the last line, so it is kept after the head.
    size = 10 * 2**20

    syntax = run_script("y = '" + "a" * size + "' +")
    raised = run_script("raise ValueError('e' * " + str(size) + ")")

    for result in (syntax, raised):
        assert result.exit_code == 1
        assert "Traceback (most recent call last):" in result.stderr
        assert len(result.stderr) <= MAX_OUTPUT_BYTES
        assert (
            result.truncated >= 2 * 2**20
        )  # more than a traceback this long leaves outside the head
    assert syntax.stderr.rstrip().endswith("SyntaxError: Expected an expression")
    # The last line kept is the head of the exception's own: its type, then the head of its message.
    assert raised.stderr.rstrip().splitlines()[-1].startswith("ValueError: " + "e" * 200)
    assert len(raised.stderr.rstrip().splitlines()[-1]) <= 512 + 1


def test_a_traceback_after_a_full_stream_is_still_bounded() -> None:
    result = run_script(
        "import sys\n"
        "for i in range(40):\n"
        "    print('x' * 300000, file=sys.stderr)\n"
        "raise ValueError('after the flood')"
    )

    assert result.exit_code == 1
    assert len(result.stderr) <= MAX_OUTPUT_BYTES
    assert result.truncated > 0


def test_a_script_may_read_its_environment_as_often_as_it_needs_to() -> None:
    # Reading an environment variable inside a loop is what a dry run does. Monty's own count of
    # calls to the host is a thousand; the clock bounds a loop of reads on its own.
    result = run_script(
        "import os\nn = 0\nfor i in range(5000):\n    n += int(os.getenv('A'))\nprint(n)",
        env={"A": "1"},
    )

    assert (result.exit_code, result.stdout) == (0, "5000\n"), result.stderr[-300:]


@pytest.mark.parametrize("timeout_s", [1.0, None])
def test_a_loop_made_only_of_calls_on_the_host_is_ended_by_their_count_whatever_the_timeout(
    timeout_s: float | None,
) -> None:
    # The sandbox's clock looks at the time after some instructions, and a call to the host is
    # about a thousand times slower than one: under that clock alone this loop ran 29 times its
    # limit. The count of calls is what ends it.
    started = time.monotonic()
    loop = "import os\nfor i in range(10**7):\n    os.getenv('A')"

    result = run_script(loop, env={"A": "1"}, timeout_s=timeout_s)

    assert time.monotonic() - started < 4
    assert result.exit_code == 1
    # The number itself, not the constant: a count twice as large reads the same through the name.
    assert "suspension limit 20000 exceeded" in result.stderr


@pytest.mark.parametrize("memory_mb", [10**15, 0.5, 32.0, True])
def test_what_a_spec_names_is_checked_before_it_reaches_the_sandbox(memory_mb: float) -> None:
    with pytest.raises(SandboxSpecError, match="memory_mb"):
        runtime_of().ensure(spec_of(limits=SandboxLimits(cpus=1, memory_mb=memory_mb)))


def test_a_timeout_above_the_ceiling_is_refused_by_name() -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())

    with pytest.raises(SandboxError, match="3600"):
        runtime.exec(sandbox, ["python3", "-c", "print(1)"], timeout_s=CEILING_S + 1)


def test_the_cap_defaults_to_the_host_s_cpu_count() -> None:
    host = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()

    assert runtime_of().max_concurrent == host
    assert runtime_of(max_concurrent=3).max_concurrent == 3


@pytest.mark.parametrize("given", [0, -1, 2.5, True])
def test_a_cap_that_is_not_a_whole_number_of_at_least_one_is_refused(given: object) -> None:
    with pytest.raises(ValueError, match="max_concurrent"):
        runtime_of(max_concurrent=given)


def test_a_sandbox_whose_id_is_no_id_cannot_be_stopped() -> None:
    # Holds the bound only a change can show: the id is checked before any directory or name is
    # derived from it, as in the other tiers.
    with pytest.raises(SandboxSpecError):
        runtime_of().stop(Sandbox("../elsewhere", SandboxTier.SCRIPT, LEVEL))


@pytest.mark.parametrize(
    ("failure", "words"),
    [
        (ZeroDivisionError("unexpected"), "ZeroDivisionError: unexpected"),
        # The words Monty uses when it cannot spawn a worker: raised by the run, they are not that.
        (RuntimeError("failed to spawn monty worker: not this time"), "failed to spawn"),
    ],
)
def test_anything_unexpected_from_the_sandbox_s_client_is_the_sandbox_s_error(
    monkeypatch: pytest.MonkeyPatch, failure: Exception, words: str
) -> None:
    runtime = runtime_of()
    sandbox = runtime.ensure(spec_of())

    class Broken:
        """A client whose session fails in a way the tier did not foresee."""

        def __init__(self, **_rest: object) -> None:
            pass

        def __enter__(self) -> Broken:
            return self

        def __exit__(self, *_rest: object) -> None:
            return None

        def checkout(self, **_rest: object) -> Broken:
            return self

        def feed_run(self, *_rest: object, **_kwargs: object) -> object:
            raise failure

    monkeypatch.setattr(script_module, "Monty", Broken)

    with pytest.raises(SandboxError, match=f"sbx_run_t04.*did not finish.*{words}") as refused:
        runtime.exec(sandbox, ["python3", "-c", "print(1)"])
    assert not isinstance(refused.value, SandboxUnavailable)


# The worker image: where the tier runs in production. The package is installed under /app/.venv
# there, so the worker has to be found by its distribution's record, not beside the checkout.
IN_IMAGE = (
    "import os; from sdlc.sandbox import SandboxRuntime, SandboxSpec; "
    "from sdlc.sandbox.script import ScriptRuntime, worker_binary; "
    "r = ScriptRuntime(); "
    "s = r.ensure(SandboxSpec(sandbox_id='sbx_image', image='monty', "
    "env={'TASK_VAR': 'from-the-image'})); "
    "x = r.exec(s, ['python3', '-c', \"import os\\nprint(os.getenv('TASK_VAR'))\\n"
    "open('/etc/passwd').read()\"]); "
    "print(worker_binary()); print(s.isolation); "
    "print(x.exit_code, x.stdout.strip(), x.stderr.strip().splitlines()[-1]); "
    "print(isinstance(r, SandboxRuntime))"
)


@docker_row
def test_docker_the_worker_image_carries_the_worker_and_the_tier_runs_inside_it(
    worker_image: str, needs_engine: None
) -> None:
    shown = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--entrypoint",
            "python",
            worker_image,
            "-c",
            IN_IMAGE,
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert shown.returncode == 0, shown.stderr[-2000:]
    assert shown.stdout.splitlines() == [
        "/app/.venv/bin/monty",
        LEVEL,
        "1 from-the-image PermissionError: Permission denied: '/etc/passwd'",
        "True",
    ]


def test_a_command_whose_worker_vanished_after_ensure_is_the_host_s_refusal(tmp_path: Path) -> None:
    # Holds the bound only a change can show: the host's refusal is not read as a failure of the
    # command.
    linked = tmp_path / "monty"
    linked.symlink_to(worker_binary())
    runtime = runtime_of(binary=linked)
    sandbox = runtime.ensure(spec_of())
    linked.unlink()

    with pytest.raises(SandboxUnavailable, match="cannot start"):
        runtime.exec(sandbox, ["python3", "-c", "print(1)"])


def test_system_exit_message_after_a_full_stderr_stream_is_bounded_like_any_output() -> None:
    result = run_script(
        "import sys\nfor i in range(40):\n    print('x' * 300000, file=sys.stderr)\n"
        "raise SystemExit('after the flood')"
    )

    assert result.exit_code == 1
    assert len(result.stderr) == MAX_OUTPUT_BYTES


def test_the_note_in_a_cut_traceback_is_not_counted_as_the_script_s_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code = "y = '" + "a" * (10 * 2**20) + "' +"
    monkeypatch.setattr(
        script_module, "MAX_OUTPUT_BYTES", 64 * 2**20
    )  # a head the traceback fits in
    whole = run_script(code)
    monkeypatch.undo()

    cut = run_script(code)

    assert whole.exit_code == cut.exit_code == 1
    assert whole.truncated == 0
    # The note, with the newlines the tier puts around it, is the tier's own text.
    start = cut.stderr.index("\n[the middle")
    end = cut.stderr.index("]\n", start) + 2
    tier_text = cut.stderr[start:end]
    assert tier_text.startswith("\n[the middle of a traceback")
    assert len(whole.stderr) - (len(cut.stderr) - len(tier_text)) == cut.truncated
