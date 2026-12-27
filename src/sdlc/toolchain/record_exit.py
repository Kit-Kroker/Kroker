"""The exit recorder Kroker puts in front of a test runner (029, research R1).

Run BY PATH with an isolated interpreter, never imported by the command::

    <python> -I record_exit.py LOGFILE N -- PROGRAM ARGS...

It appends one JSON line when the runner starts and one when it ends, and
exits with the runner's own exit code. The tests verdict reads the log, so
nothing that surrounds the runner in the contract's command (``;``,
``||``, a pipe, a later command) can hide or replace that code.

Standard library only: the command's working folder is untrusted produced
code, and this file is executed there. ``-I`` keeps that folder off
``sys.path``; importing nothing of Kroker's keeps the script honest about
that even when somebody runs it without the flag.
"""

from __future__ import annotations

import contextlib
import json
import shutil
import signal
import subprocess
import sys
from typing import NamedTuple

NOT_FOUND = 127


class RunnerLog(NamedTuple):
    """What the log says about one runner: whether it started, and every
    exit code it logged (one, unless a retry re-used the number)."""

    started: bool
    exits: list[int]
    starts: int = 0  # how many times it started (a shell loop can run one slot twice)


def _emit(log: str, number: int, event: str, **fields: object) -> None:
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"n": number, "event": event, **fields}) + "\n")


def read_log(text: str) -> dict[int, RunnerLog]:
    """Parse a log file's text. Unreadable lines are ignored: a line cut
    by a kill is no evidence either way."""
    out: dict[int, RunnerLog] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
            number = int(row["n"])
        except (ValueError, KeyError, TypeError):
            continue
        event = row.get("event")
        code = row.get("code")
        if event not in ("start", "exit") or (event == "exit" and not isinstance(code, int)):
            continue
        entry = out.setdefault(number, RunnerLog(started=False, exits=[]))
        if event == "start":
            out[number] = RunnerLog(started=True, exits=entry.exits, starts=entry.starts + 1)
        else:
            out[number] = RunnerLog(
                started=entry.started, exits=[*entry.exits, code], starts=entry.starts
            )
    return out


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 4 or args[2] != "--":
        print("usage: record_exit.py LOGFILE N -- PROGRAM ARGS...", file=sys.stderr)
        return 2
    log, number, program = args[0], int(args[1]), args[3]
    argv_rest = args[3:]
    resolved = shutil.which(program)
    if resolved is None:
        # Windows resolves .cmd/.bat shims only through which(); POSIX
        # gets the same "not found" answer for a name that is not on PATH.
        _emit(log, number, "exit", code=NOT_FOUND)
        print(f"record_exit: {program!r} not found", file=sys.stderr)
        return NOT_FOUND
    _emit(log, number, "start")
    try:
        proc = subprocess.Popen([resolved, *argv_rest[1:]])
    except OSError as exc:
        _emit(log, number, "exit", code=NOT_FOUND)
        print(f"record_exit: {program!r} could not start: {exc}", file=sys.stderr)
        return NOT_FOUND

    def _forward(_signum: int, _frame: object) -> None:
        # The collector stops the whole process group, and the runner
        # shares it, so the runner already has the signal. A second wait
        # would log the same exit twice; the main wait() below returns
        # as soon as the runner is gone and logs it there.
        return

    with contextlib.suppress(ValueError, OSError):
        signal.signal(signal.SIGTERM, _forward)
    try:
        code = proc.wait()
    finally:
        with contextlib.suppress(ValueError, OSError):
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
    _emit(log, number, "exit", code=code)
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main())
