"""The collector: run a contract's commands and derive the tests verdict (029).

Each command runs on its own, exactly as the contract states it, from the
task root, in its own shell and process group. A small recorder is put in
front of every test runner the recogniser finds, and only the exit codes
the recorder logs decide the tests verdict. Everything else a command does
is a diagnostic.

Two time budgets (research R6, plan G10): contract tests and commands
judged by their own exit code share one, probes share a second, and one
probe gets at most a fixed share of that. The worst case per attempt is
therefore two budgets, not one budget per command.

This module holds the I/O; the recogniser (``toolchain/runners.py``) is
pure and the meaning of a verdict lives on ``QAReport``.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import pathlib
import shlex
import shutil
import signal
import sys
import tempfile
import time
from dataclasses import dataclass, field
from typing import cast

from temporalio import activity

from ...toolchain.record_exit import NOT_FOUND, RunnerLog, read_log
from ...toolchain.runners import PROBE, TEST, WHOLE, classify
from .models import CommandKind, CommandOutcome, CommandResult, QAReport, TestsOutcome

_FAILURES_BANNER = "= FAILURES ="
_WARNINGS_BANNER = "= warnings summary ="
_SUMMARY_BANNER = "= short test summary info ="
_STOP_MARKER = "stopping after"
_QA_OUTPUT_MAX = 2000
COMMAND_TEXT_MAX = 500
OUTPUT_FAILED_MAX = 1500
OUTPUT_PASSED_MAX = 300
REPORT_OUTPUT_MAX = 16_000
_RUNNER_EXITS_MAX = 20
# Never read more than this of a command's output; only the tail is kept.
_OUTPUT_READ_MAX = 200_000
_SETUP_FAILED = "the setup before the test runner failed"
_RUNNER_NOT_FOUND = "the test runner was not found"
_NO_RESULT = "the test runner gave no result"
_HUNG = (
    "likely hung on a long-running process (e.g. a dev server) "
    "rather than exiting after a one-shot test run"
)


@dataclass(frozen=True)
class Budgets:
    """Seconds per attempt: one pool for contract tests and whole commands,
    one for probes, and the most one probe may take."""

    tests: float
    probes: float
    probe_max: float


def budgets(timeout_s: int) -> Budgets:
    return Budgets(tests=float(timeout_s), probes=float(timeout_s), probe_max=timeout_s / 2)


def _stopped_early(out: str) -> bool:
    """Whether the runner aborted before the end of the suite.

    pytest announces it: ``!!!! stopping after 1 failures !!!!`` for both -x
    and --maxfail. Anything after the stopping point never ran.
    """
    return _STOP_MARKER in out


def _diagnostic_slice(out: str, limit: int = _QA_OUTPUT_MAX) -> str:
    """The part of a test run that explains the failure, within `limit`.

    pytest orders its output FAILURES (tracebacks) -> warnings summary ->
    short test summary info, so keeping the TAIL keeps warnings and discards
    tracebacks. On this repository the warnings block alone exceeds the whole
    budget, which left every retry prompt carrying a failing test's name and
    no diagnostic at all -- and four consecutive tasks responded by guessing
    at the named file, each widening further than the last (P2 demonstration,
    2026-08-19).

    So: prefer the FAILURES section, and reserve room for the short summary
    because it names *every* failing test while the traceback shows only what
    fits. Within the failures section the tail is the useful end -- that is
    where the assertion and the exception live.

    Falls back to the plain tail when there is no FAILURES section, which is
    any non-pytest runner (FR-803 lets a contract name any test command) and
    also a collection error, where the traceback is already at the end.
    """
    start = out.find(_FAILURES_BANNER)
    if start == -1:
        return out[-limit:]
    rest = out[start:]

    summary_at = rest.find(_SUMMARY_BANNER)
    warnings_at = rest.find(_WARNINGS_BANNER)
    ends = [i for i in (warnings_at, summary_at) if i != -1]
    failures = rest[: min(ends)] if ends else rest

    # A third of the budget is plenty for the summary's one line per test, and
    # never lets it crowd out the tracebacks the way the warnings block did.
    summary = rest[summary_at:][: limit // 3] if summary_at != -1 else ""
    return failures[-max(limit - len(summary), 0) :] + summary


@dataclass
class CollectorInput:
    worktree: str
    commands: list[str]
    env: dict[str, str] | None = None
    timeout_s: int = 600
    stack_detected: bool = True


@dataclass
class _Run:
    """One command as it ran: what the shell did and what the recorder saw."""

    exit_code: int | None
    timed_out: bool
    output: str
    exits: list[int] = field(default_factory=list)
    started: list[bool] = field(default_factory=list)
    unfinished: bool = False


def _tail(path: str, limit: int) -> str:
    try:
        with open(path, "rb") as fh:
            size = fh.seek(0, os.SEEK_END)
            fh.seek(max(0, size - _OUTPUT_READ_MAX))
            data = fh.read(_OUTPUT_READ_MAX)
    except OSError:
        return ""
    return data.decode(errors="replace")[-limit:]


def _kill_group(proc: asyncio.subprocess.Process) -> None:
    """Stop every process the command started, even when its shell has
    already exited (a server left behind by a probe). The group id is the
    shell's pid: it was started in a session of its own. On Windows leftover
    processes survive, as before 029."""
    if not hasattr(os, "killpg"):
        return
    with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
        os.killpg(proc.pid, signal.SIGKILL)


async def _heartbeat() -> None:
    """The activity heartbeats before each command, so a long contract is
    never mistaken for a dead worker. Outside an activity there is nothing
    to beat."""
    with contextlib.suppress(Exception):
        activity.heartbeat()


_RECORDER = str(pathlib.Path(__file__).resolve().parents[2] / "toolchain" / "record_exit.py")


class _Recorders:
    """Writes one launcher per runner. The launcher is ONE shell word, so it
    can stand anywhere a program can (after ``env -i``, inside ``$(...)``),
    and it runs the recorder with an isolated interpreter by path."""

    def __init__(self, folder: str) -> None:
        self.folder = folder
        self.count = 0

    def word(self, log: str, number: int) -> str:
        self.count += 1
        path = os.path.join(self.folder, f"rec-{self.count}")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(
                "#!/bin/sh\n"
                f"exec {shlex.quote(sys.executable)} -I "
                f'{shlex.quote(_RECORDER)} {shlex.quote(log)} {number} -- "$@"\n'
            )
        os.chmod(path, 0o755)
        return shlex.quote(path)


def _prepare(command: str, rec: _Recorders, log: str) -> tuple[str, int]:
    """The command with a recorder in front of each runner, and how many."""
    found = classify(command).recorder_at
    text = command
    for number, offset in reversed(list(enumerate(found))):
        text = text[:offset] + rec.word(log, number) + " " + text[offset:]
    return text, len(found)


async def _run_command(
    text: str, cwd: str, env: dict[str, str] | None, limit: float, out_path: str
) -> _Run:
    """Run one command for at most `limit` seconds and return what happened."""
    with open(out_path, "wb") as out:
        proc = await asyncio.create_subprocess_shell(
            text,
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=out,
            stderr=asyncio.subprocess.STDOUT,
            start_new_session=True,
        )
        timed_out = False
        try:
            await asyncio.wait_for(proc.wait(), timeout=limit)
        except TimeoutError:
            timed_out = True
            _kill_group(proc)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.CancelledError:
            _kill_group(proc)
            raise
        finally:
            # Always: the shell may have exited and left children behind.
            _kill_group(proc)
    return _Run(
        exit_code=None if timed_out else proc.returncode,
        timed_out=timed_out,
        output=_tail(out_path, _OUTPUT_READ_MAX),
    )


def _recorded(run: _Run, log: str, runners: int) -> _Run:
    """Fold what the recorder logged into the run."""
    logged = read_log(log)
    run.started = [n in logged and logged[n].started for n in range(runners)]
    run.exits = [code for n in range(runners) for code in logged.get(n, _NO_LOG).exits]
    # Every start must have its exit: a loop can run one slot twice.
    run.unfinished = any(
        n in logged and len(logged[n].exits) < logged[n].starts for n in range(runners)
    )
    return run


_NO_LOG = RunnerLog(started=False, exits=[])


def _test_outcome(run: _Run, output: str) -> tuple[str, str]:
    """The outcome of a `test` command and the reason when it is not a pass.
    First match wins (data-model.md, "Result of one command")."""
    if not run.started or not all(run.started):
        if run.timed_out:
            return "failed", "the time ran out before the test runner started"
        if NOT_FOUND in run.exits:
            # The recorder ran and could not find the runner: no setup failed.
            return "failed", _RUNNER_NOT_FOUND
        return "failed", _SETUP_FAILED
    if run.unfinished:
        return ("timed_out" if run.timed_out else "failed"), _NO_RESULT
    if run.exits and all(
        code == 0 or (code == 5 and "no tests ran" in output) for code in run.exits
    ):
        return "passed", ""
    return "failed", f"the test runner exited {run.exits}"


def _plain_outcome(run: _Run, kind: str) -> tuple[str, str]:
    if run.timed_out:
        return "timed_out", "stopped at its time limit"
    code = run.exit_code
    if code == 0 or (kind == WHOLE and code == 5 and "no tests ran" in run.output):
        return "passed", ""
    return "failed", f"exited {code}"


def _limit_for(kind: str, left: Budgets) -> float | None:
    available = min(left.probes, left.probe_max) if kind == PROBE else left.tests
    return available if available > 0 else None


def _pay(kind: str, left: Budgets, spent: float) -> Budgets:
    if kind == PROBE:
        return Budgets(left.tests, left.probes - spent, left.probe_max)
    return Budgets(left.tests - spent, left.probes, left.probe_max)


async def collect(inp: CollectorInput) -> QAReport:
    """Run the commands in order and build the report."""
    left = budgets(inp.timeout_s)
    kinds = [classify(cmd, stack_detected=inp.stack_detected).kind for cmd in inp.commands]
    results: list[CommandResult] = []
    runs: list[_Run | None] = []
    reasons: list[str] = []
    limits: list[float | None] = []
    folder = tempfile.mkdtemp(prefix="kroker-collect-")
    try:
        rec = _Recorders(folder)
        for number, (command, kind) in enumerate(zip(inp.commands, kinds, strict=True)):
            limit = _limit_for(kind, left)
            if limit is None:
                runs.append(None)
                reasons.append("not run: no time left")
                limits.append(None)
                results.append(
                    CommandResult(
                        command=command[:COMMAND_TEXT_MAX],
                        kind=cast(CommandKind, kind),
                        outcome="not_run",
                    )
                )
                continue
            await _heartbeat()
            text, runners = (
                _prepare(command, rec, os.path.join(folder, f"log-{number}"))
                if kind == TEST
                else (command, 0)
            )
            started = time.monotonic()
            run = await _run_command(
                text, inp.worktree, inp.env, limit, os.path.join(folder, "out")
            )
            if kind == TEST:
                run = _recorded(
                    run, _tail(os.path.join(folder, f"log-{number}"), _OUTPUT_READ_MAX), runners
                )
            outcome, reason = (
                _test_outcome(run, run.output) if kind == TEST else _plain_outcome(run, kind)
            )
            runs.append(run)
            reasons.append(reason)
            limits.append(limit)
            results.append(
                CommandResult(
                    command=command[:COMMAND_TEXT_MAX],
                    kind=cast(CommandKind, kind),
                    runner_exits=run.exits[:_RUNNER_EXITS_MAX],
                    exit_code=run.exit_code,
                    output=_shorten(run.output, outcome, kind, run.exit_code),
                    outcome=cast(CommandOutcome, outcome),
                )
            )
            left = _pay(kind, left, time.monotonic() - started)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return _report(results, runs, reasons, limits)


def _shorten(output: str, outcome: str, kind: str, exit_code: int | None) -> str:
    """The end of the output: more when something in the command failed. A
    test command can pass and still end badly (a later part failed or was
    stopped), and that is a failed diagnostic too."""
    failed_tail = kind == TEST and exit_code != 0
    limit = OUTPUT_PASSED_MAX if outcome == "passed" and not failed_tail else OUTPUT_FAILED_MAX
    return output[-limit:]


def _cap_report_output(results: list[CommandResult]) -> list[CommandResult]:
    """The whole report holds at most REPORT_OUTPUT_MAX characters of output.
    Probes give way first, from the last one back; then the rest."""
    overflow = sum(len(r.output) for r in results) - REPORT_OUTPUT_MAX
    order = sorted(
        range(len(results)),
        key=lambda i: (results[i].kind != PROBE, -i),
    )
    for i in order:
        if overflow <= 0:
            break
        cut = min(len(results[i].output), overflow)
        if cut:
            results[i] = results[i].model_copy(update={"output": results[i].output[cut:]})
            overflow -= cut
    return results


def _issue(result: CommandResult, run: _Run | None, reason: str, limit: float | None) -> str:
    if run is None:
        return f"{result.command!r}: not run, no time was left"
    if result.outcome == "timed_out":
        kind = "test command" if result.kind == TEST else "command"
        return f"{kind} timed out after {limit:.0f}s (cmd: {result.command!r}) — {_HUNG}"
    prefix = f"{reason}\n" if reason not in ("", _NO_RESULT) or result.kind == TEST else ""
    if run.timed_out:
        return f"{result.command!r}: {reason}"
    return prefix + _diagnostic_slice(run.output)


def _report(
    results: list[CommandResult],
    runs: list[_Run | None],
    reasons: list[str],
    limits: list[float | None],
) -> QAReport:
    results = _cap_report_output(list(results))
    bearing = [i for i, r in enumerate(results) if r.kind in (TEST, WHOLE)]
    if not bearing:
        outcome = "no_contract_test"
    elif all(results[i].outcome == "passed" for i in bearing):
        outcome = "passed"
    else:
        outcome = "failed"
    failing: list[str] = []
    issues: list[str] = []
    stopped = False
    for i in bearing:
        run, result = runs[i], results[i]
        if run is not None:
            for ln in run.output.splitlines():
                if ln.startswith("FAILED") and (tok := ln.split(" ")[0]) not in failing:
                    failing.append(tok)
            stopped = stopped or _stopped_early(run.output)
        if result.outcome != "passed":
            issues.append(_issue(result, run, reasons[i], limits[i]))
    return QAReport(
        tests_passed=outcome == "passed",
        tests_outcome=cast(TestsOutcome, outcome),
        commands=results,
        failing_tests=failing[:50],
        issues=issues,
        stopped_early=stopped,
    )
