"""Q608: the exit runner (FR-EXIT-003). A STANDALONE COMMAND, never pytest inside pytest.

    python -m tests.qa_track.exit.run_exit                  # single topology
    python -m tests.qa_track.exit.run_exit --topology split # adds the hybrid exit (Q605, Q509)
    python -m tests.qa_track.exit.run_exit --dry-run        # lists the sessions; runs nothing

It composes EXISTING proofs. It reads milestones.yaml (the table Q606 pins to tasks-qa.md) and runs
each proof in its own session, one after another. A proof's `node` is run as a pytest session with
--basetemp=/var/tmp/p7-tier (the records halves); its `command` is run as given (the browser halves
through the Playwright runner, the standalone commands such as core_without_ee). The reconstruction
check (NFR-P7-04, the QA-6 row) runs last, from its own module when that module exists. This module
re-implements no check: it orchestrates and records.

Composition order: the milestones in table order, M0 to M10 (M0 holds core_without_ee's command and
the QA-3 rerun; M5, M7, M8 and M9 hold exit parts 1, 4, 2 and 3; M10 holds the hybrid exit when the
topology is split), then the reconstruction. A proof that appears twice runs once: its second
appearance is recorded as a repeat, not run again. The proof's own task (Q601 and the like) names
the exit part in the report.

One pytest session at a time on this host, the way tests/qa_track/AGENTS.md states it: every session
starts after the previous one has exited, and Playwright runs are never concurrent with pytest.

PAID RUN (ruling 9). The runner starts no paid run itself. The paid steps are inside the sessions:
Q510's long swarm, Q602's measure and R1/R2 runs, Q603's live run and Q605's chain and swarm runs.
Each of those tests waits for a cost estimate announced before it starts (their own gate in
paid_run.json or paid-run.json, the owner's go-ahead). With no estimate they skip by name and spend
nothing, and the runner reports them BLOCKED, never PASS. The estimate is the orchestrator's to
announce; the runner does not write it.

Each session's result is one of:

- PASS: the session exited 0, and every test it collected ran (no skip, no failure);
- FAIL: a test failed, or the command exited non-zero;
- BLOCKED: the proof's file is absent (its task has not landed), or a test skipped by name, or a
  browser run wrote no per-test report, so its skips cannot be seen. A skip is not a proof.
- NOT RUN: the proof belongs to the hybrid exit and the topology is single.

Exit codes (driver's): 0 every session PASS; 1 any FAIL; 3 any BLOCKED or NOT RUN with no FAIL.

qa-verification.md (.specify/specs/027-p7-console/qa-verification.md) is rewritten on every full
run. Its shape: a header (time in UTC, the HEAD commit, the topology, the totals), then one table
row per session: #, milestone, task, clauses, kind, command, commit, result, seconds, note. The
commit is the HEAD the run started from. A dry run writes nothing.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from defusedxml import ElementTree as ET

from tests.qa_track.exit import core_without_ee
from tests.qa_track.stack import driver

REPO = driver.REPO_ROOT
MILESTONES = REPO / "tests" / "qa_track" / "exit" / "milestones.yaml"
VERIFICATION = REPO / ".specify" / "specs" / "027-p7-console" / "qa-verification.md"
RUN_DIR = driver.STATE_DIR / "exit-runs"
RECONSTRUCTION = "tests/qa_track/exit/test_reconstruction.py"
SPLIT_TASKS = frozenset({"Q605", "Q509"})
DEFAULT_MARKER = "qa_stack"
CONTRACT_PREFIX = "tests/schemathesis/"
CONTRACT_MARKER = "contract"
ENV_ASSIGNMENT = re.compile(r"^[A-Z][A-Z0-9_]*=")
GIT_TIMEOUT_SECONDS = 60
# A session that outlives its timeout is stopped as a group: its children are stopped too.
GRACE_SECONDS = 30
# Playwright writes its JSON report only with its json reporter; the playwright config names none.
BROWSER_REPORTER = "--reporter=json"
# Per-session timeouts: a full Playwright suite or a paid run can take hours.
TIMEOUT_SECONDS = {"pytest": 6 * 3600, "browser": 6 * 3600, "command": 3 * 3600}

RESULT_PASS = "PASS"
RESULT_FAIL = "FAIL"
RESULT_BLOCKED = "BLOCKED"
RESULT_NOT_RUN = "NOT RUN"


@dataclass
class Session:
    number: int
    milestone: str
    task: str
    clauses: list[str]
    stage: str
    kind: str  # pytest | browser | command
    target: str  # the node id, or the command as written
    argv: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    node_file: Path | None = None
    skip_reason: str | None = None
    repeat_of: int | None = None


@dataclass
class Outcome:
    result: str
    note: str
    seconds: float
    returncode: int | None


# ---------------------------------------------------------------- composing the sessions


def _pytest_argv(node: str, junit: Path) -> list[str]:
    marker = CONTRACT_MARKER if node.startswith(CONTRACT_PREFIX) else DEFAULT_MARKER
    return [
        sys.executable,
        "-m",
        "pytest",
        f"--basetemp={core_without_ee.BASETEMP}",
        node,
        "-m",
        marker,
        f"--junitxml={junit}",
    ]


def _command_argv(command: str) -> tuple[list[str], dict[str, str]]:
    """Splits a command as written: leading KEY=VALUE tokens become the environment; `python` is
    this interpreter. No shell."""
    tokens = shlex.split(command)
    env: dict[str, str] = {}
    while tokens and ENV_ASSIGNMENT.match(tokens[0]):
        key, _, value = tokens.pop(0).partition("=")
        env[key] = value
    if tokens and tokens[0] == "python":
        tokens[0] = sys.executable
    return tokens, env


def build_sessions(milestones: dict[str, Any], topology: str) -> list[Session]:
    """The sessions in composition order. Repeats are recorded against their first appearance."""
    sessions: list[Session] = []
    first_seen: dict[tuple[str, str], int] = {}
    table = milestones.get("milestones", {})
    for milestone in sorted(table, key=lambda key: int(str(key).lstrip("M"))):
        for proof in table[milestone].get("proofs") or []:
            task = str(proof.get("task", ""))
            clauses = [str(clause) for clause in proof.get("clauses") or []]
            stage = str(proof.get("stage", ""))
            skip = (
                f"the hybrid exit needs --topology split (this run is {topology})"
                if task in SPLIT_TASKS and topology != "split"
                else None
            )
            for kind_key in ("node", "command"):
                if kind_key not in proof:
                    continue
                number = len(sessions) + 1
                if kind_key == "node":
                    node = str(proof["node"])
                    kind = "pytest"
                    target = node
                    argv = _pytest_argv(node, RUN_DIR / f"{number:02d}.xml")
                    env: dict[str, str] = {}
                    node_file = REPO / node.split("::", 1)[0]
                else:
                    target = str(proof["command"])
                    argv, env = _command_argv(target)
                    kind = "browser" if any("qa/e2e" in part for part in argv) else "command"
                    if kind == "browser":
                        argv = [*argv, BROWSER_REPORTER]
                    node_file = None
                key = (kind, target)
                repeat = first_seen.get(key)
                session = Session(
                    number=number,
                    milestone=milestone,
                    task=task,
                    clauses=clauses,
                    stage=stage,
                    kind=kind,
                    target=target,
                    argv=argv,
                    env=env,
                    node_file=node_file,
                    skip_reason=skip,
                    repeat_of=repeat,
                )
                if repeat is None:
                    first_seen[key] = number
                sessions.append(session)

    reconstruction = REPO / RECONSTRUCTION
    number = len(sessions) + 1
    sessions.append(
        Session(
            number=number,
            milestone="QA-6",
            task="reconstruction (NFR-P7-04)",
            clauses=["every artifact, decision, retry and cost item is reconstructible"],
            stage="queued",
            kind="pytest",
            target=RECONSTRUCTION,
            argv=_pytest_argv(RECONSTRUCTION, RUN_DIR / f"{number:02d}.xml"),
            node_file=reconstruction,
            repeat_of=first_seen.get(("pytest", RECONSTRUCTION)),
        )
    )
    return sessions


# ---------------------------------------------------------------- running one session


def _environment(session: Session) -> dict[str, str]:
    base = {
        **os.environ,
        **session.env,
        "QA_TARGET": "stack",
        "KROKER_QA_TARGET": "stack",
        "PLAYWRIGHT_JSON_OUTPUT_NAME": str(RUN_DIR / f"{session.number:02d}-report.json"),
    }
    return driver.compose_environment(base)


def _junit_outcome(junit: Path) -> tuple[int, int, int, list[str]]:
    """(tests, failures plus errors, skipped, skip reasons) from one pytest junit file."""
    if not junit.is_file():
        return 0, 0, 0, []
    root = ET.parse(junit).getroot()
    tests = failed = skipped = 0
    reasons: list[str] = []
    for case in root.iter("testcase"):
        tests += 1
        if case.find("failure") is not None or case.find("error") is not None:
            failed += 1
        skip = case.find("skipped")
        if skip is not None:
            skipped += 1
            reasons.append(str(skip.get("message", "")).strip()[:160])
    return tests, failed, skipped, reasons


def _playwright_outcome(report: Path) -> tuple[int, int, int] | None:
    """(expected, unexpected, skipped) from Playwright's JSON report, or None without one."""
    if not report.is_file():
        return None
    stats = json.loads(report.read_text(encoding="utf-8")).get("stats") or {}
    return (
        int(stats.get("expected", 0)),
        int(stats.get("unexpected", 0)),
        int(stats.get("skipped", 0)),
    )


def run_session(session: Session) -> Outcome:
    if session.skip_reason:
        return Outcome(RESULT_NOT_RUN, session.skip_reason, 0.0, None)
    if session.node_file is not None and not session.node_file.is_file():
        return Outcome(
            RESULT_BLOCKED,
            f"{session.node_file.relative_to(REPO)} is absent: task {session.task} "
            f"({session.stage}) has not landed",
            0.0,
            None,
        )
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    # A result left by an earlier run must not be read as this run's: a session that crashes before
    # it writes its report would otherwise pass or fail on the old file.
    for stale in (
        RUN_DIR / f"{session.number:02d}.xml",
        RUN_DIR / f"{session.number:02d}-report.json",
    ):
        stale.unlink(missing_ok=True)
    log = RUN_DIR / f"{session.number:02d}.log"
    started = time.monotonic()
    limit = TIMEOUT_SECONDS[session.kind]
    try:
        with log.open("w", encoding="utf-8") as sink:
            process = subprocess.Popen(  # noqa: S603 - argv is built from milestones.yaml
                session.argv,
                cwd=REPO,
                env=_environment(session),
                stdin=subprocess.DEVNULL,
                stdout=sink,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            try:
                returncode = process.wait(timeout=limit)
            except subprocess.TimeoutExpired:
                _stop_group(process)
                return Outcome(
                    RESULT_FAIL, f"timed out after {limit}s", time.monotonic() - started, None
                )
    except FileNotFoundError as missing:
        return Outcome(RESULT_BLOCKED, f"cannot start: {missing}", 0.0, None)
    seconds = time.monotonic() - started
    return _judge(session, returncode, seconds)


def _stop_group(process: subprocess.Popen[bytes]) -> None:
    """Stops the session's own process group: the child it started and what that child started."""
    for sig, wait in ((signal.SIGTERM, GRACE_SECONDS), (signal.SIGKILL, GRACE_SECONDS)):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=wait)
            return
        except subprocess.TimeoutExpired:
            continue


def _judge(session: Session, returncode: int, seconds: float) -> Outcome:
    if session.kind == "pytest":
        if returncode == 5:
            return Outcome(RESULT_BLOCKED, "no test collected", seconds, returncode)
        tests, failed, skipped, reasons = _junit_outcome(RUN_DIR / f"{session.number:02d}.xml")
        if returncode != 0 or failed:
            return Outcome(
                RESULT_FAIL,
                f"pytest exit {returncode}; {failed} failed of {tests}",
                seconds,
                returncode,
            )
        if skipped or tests == 0:
            named = "; ".join(reasons[:3]) or "nothing collected"
            return Outcome(
                RESULT_BLOCKED, f"{skipped} of {tests} skipped: {named}", seconds, returncode
            )
        return Outcome(RESULT_PASS, f"{tests} passed", seconds, returncode)

    if session.kind == "browser":
        counts = _playwright_outcome(RUN_DIR / f"{session.number:02d}-report.json")
        if counts is None:
            return Outcome(
                RESULT_BLOCKED,
                f"exit {returncode}; no per-test report, so the skips cannot be seen",
                seconds,
                returncode,
            )
        expected, unexpected, skipped = counts
        if returncode != 0 or unexpected:
            return Outcome(RESULT_FAIL, f"{unexpected} unexpected", seconds, returncode)
        if skipped or expected == 0:
            return Outcome(
                RESULT_BLOCKED, f"{skipped} skipped of {expected + skipped}", seconds, returncode
            )
        return Outcome(RESULT_PASS, f"{expected} passed", seconds, returncode)

    if returncode == 0:
        return Outcome(RESULT_PASS, "exit 0", seconds, returncode)
    if returncode in (driver.EXIT_BLOCKED, driver.EXIT_REFUSED):
        return Outcome(RESULT_BLOCKED, f"exit {returncode}: not a proof", seconds, returncode)
    if returncode == core_without_ee.EXIT_NOTHING_TO_DELETE:
        return Outcome(RESULT_FAIL, "refused: no tracked ee/ at HEAD (exit 2)", seconds, returncode)
    return Outcome(RESULT_FAIL, f"exit {returncode}", seconds, returncode)


# ---------------------------------------------------------------- the report


def _head() -> str:
    """HEAD, and whether the tree has uncommitted changes: the sessions read those, so the commit
    alone does not say what was tested."""
    head = subprocess.run(  # noqa: S603 - constant argv
        ["git", "rev-parse", "HEAD"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT_SECONDS,
        check=False,
    )
    status = subprocess.run(  # noqa: S603 - constant argv
        ["git", "status", "--porcelain"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT_SECONDS,
        check=False,
    )
    commit = head.stdout.strip() or "unknown"
    return f"{commit} (uncommitted changes)" if status.stdout.strip() else commit


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def write_verification(
    rows: list[tuple[Session, Outcome]], topology: str, commit: str, started: datetime
) -> None:
    totals = {
        key: sum(1 for _, o in rows if o.result == key)
        for key in (RESULT_PASS, RESULT_FAIL, RESULT_BLOCKED, RESULT_NOT_RUN)
    }
    overall = (
        RESULT_FAIL
        if totals[RESULT_FAIL]
        else RESULT_BLOCKED
        if totals[RESULT_BLOCKED] or totals[RESULT_NOT_RUN]
        else RESULT_PASS
    )
    lines = [
        "# QA verification: the exit runner (Q608)",
        "",
        f"- Run started: {started.strftime('%Y-%m-%dT%H:%M:%SZ')} (UTC)",
        f"- Commit: {commit}",
        f"- Topology: {topology}",
        f"- Overall: {overall} (PASS {totals[RESULT_PASS]}, FAIL {totals[RESULT_FAIL]}, "
        f"BLOCKED {totals[RESULT_BLOCKED]}, NOT RUN {totals[RESULT_NOT_RUN]})",
        "",
        "A BLOCKED session is not a proof: its skip names the task that unblocks it.",
        "",
        "| # | Milestone | Task | Clauses | Kind | Command | Commit | Result | Seconds | Note |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for session, outcome in rows:
        note = (
            outcome.note if session.repeat_of is None else f"repeat of session {session.repeat_of}"
        )
        lines.append(
            "| "
            + " | ".join(
                _cell(str(value))
                for value in (
                    session.number,
                    session.milestone,
                    session.task,
                    "; ".join(session.clauses),
                    session.kind,
                    session.target,
                    commit,
                    outcome.result,
                    f"{outcome.seconds:.1f}",
                    note,
                )
            )
            + " |"
        )
    VERIFICATION.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- the command


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the exit parts, the milestone proofs and the reconstruction, in turn."
    )
    parser.add_argument("--topology", choices=("single", "split"), default="single")
    parser.add_argument("--dry-run", action="store_true", help="list the sessions; run nothing")
    args = parser.parse_args(argv)

    milestones = yaml.safe_load(MILESTONES.read_text(encoding="utf-8"))
    sessions = build_sessions(milestones, args.topology)

    if args.dry_run:
        for session in sessions:
            status = session.skip_reason or (
                f"repeat of {session.repeat_of}" if session.repeat_of else ""
            )
            print(
                f"{session.number:>2} {session.milestone:<5} {session.task:<28} {session.kind:<8} "
                f"{session.target} {status}".rstrip()
            )
        return 0

    started = datetime.now(UTC)
    commit = _head()
    rows: list[tuple[Session, Outcome]] = []
    outcomes: dict[int, Outcome] = {}
    for session in sessions:
        if session.repeat_of is not None:
            first = outcomes[session.repeat_of]
            rows.append((session, Outcome(first.result, first.note, 0.0, first.returncode)))
            print(
                f"[{session.number}] {session.milestone} {session.target}: repeat of "
                f"session {session.repeat_of} ({first.result}), not run again"
            )
            continue
        outcome = run_session(session)
        outcomes[session.number] = outcome
        rows.append((session, outcome))
        print(
            f"[{session.number}] {session.milestone} {session.task} {session.kind}: "
            f"{outcome.result} ({outcome.note})",
            flush=True,
        )
    write_verification(rows, args.topology, commit, started)

    results = {outcome.result for _, outcome in rows}
    if RESULT_FAIL in results:
        return driver.EXIT_FAILED
    if results & {RESULT_BLOCKED, RESULT_NOT_RUN}:
        return driver.EXIT_BLOCKED
    return driver.EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
