"""027 T228 (stage BE-2): the namespace job waits for Temporal's frontend, not its port.

T118's bring-up record and the inbox card of 2026-12-17 measured a race in the prod stack: the
compose healthcheck of `temporal` is a port check on purpose (under mutual TLS the server image
has no tool that presents a client certificate), so the namespace job starts as soon as the
frontend accepts a connection, and its `operator namespace describe` can be answered
"Frontend is not healthy yet" -- the job failed and took the stack's bring-up with it.

O5 (`be2-owner-gate.md`, signed 2026-12-18): the namespace job retries `operator namespace
create`/`describe` on "not healthy yet" (and on a refused connection) once a second until
`TEMPORAL_SETUP_TIMEOUT`, then fails with the last answer; the healthcheck stays a port check.

The rows run `setup.sh namespace` under the host's POSIX sh with a fake `temporal` CLI
(`TEMPORAL_CLI_BIN`): an executable script that answers from a per-test script and records every
call. Nothing here needs Docker; the bring-up itself is
`tests/platform/test_backup_scripts.py::test_d04`, which this task's Verify line runs five times.

This file fails until T228 lands.
"""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy" / "temporal"
SETUP_SCRIPT = DEPLOY / "setup.sh"
COMPOSE_PROD = ROOT / "docker-compose.prod.yml"

FAKE_CLI = r"""#!/bin/sh
# A stand-in for the temporal CLI. Every call is logged as "<group> <command>"; each kind of
# call answers from its own comma-separated list (the last answer repeats).
log() { printf '%s\n' "$1" >> "$FAKE_LOG"; }
answer() { # answer LIST NAME: the next answer of LIST for the call logged NAME times so far
  i=$(grep -c "^$2\$" "$FAKE_LOG")
  a=$(printf '%s\n' "$1" | tr ',' '\n' | sed -n "${i}p")
  [ -n "$a" ] || a=$(printf '%s\n' "$1" | tr ',' '\n' | tail -n 1)
  case "$a" in
    ok) echo "Namespace: default" ;;
    nothealthy) echo "Error: namespace describe failed: Frontend is not healthy yet" >&2; exit 1 ;;
    refused) echo "Error: dial tcp 127.0.0.1:7233: connect: connection refused" >&2; exit 1 ;;
    notfound) echo "Error: namespace default does not exist: not found" >&2; exit 1 ;;
    exists) echo "Error: namespace default already exists" >&2; exit 1 ;;
    other) echo "Error: permission denied" >&2; exit 1 ;;
  esac
}
[ "$#" -ge 2 ] || { echo "usage: temporal operator ..." >&2; exit 2; }
case "$1 $2" in
  "operator cluster") log "cluster health"; answer "$FAKE_HEALTH" "cluster health" ;;
  "operator namespace")
    log "namespace $3"
    [ "$3" = describe ] && answer "$FAKE_DESCRIBE" "namespace describe"
    answer "$FAKE_CREATE" "namespace create" ;;
  "operator search-attribute")
    log "search-attribute list"
    answer "$FAKE_LIST" "search-attribute list" ;;
  *) echo "unexpected: $*" >&2; exit 2 ;;
esac
"""


def _run(
    tmp_path: Path,
    *,
    describe: str,
    create: str = "ok",
    health: str = "ok",
    list: str = "ok",
    timeout_s: int = 6,
):
    """`setup.sh namespace` against the fake CLI: (completed process, the fake's call log)."""
    fake = tmp_path / "bin" / "temporal"
    fake.parent.mkdir(exist_ok=True)
    fake.write_text(FAKE_CLI, encoding="utf-8")
    fake.chmod(0o755)
    scratch = tmp_path / "scratch"
    scratch.mkdir(exist_ok=True)
    log = tmp_path / "calls.log"
    log.write_text("", encoding="utf-8")
    env = {  # nothing ambient reaches the script (tests/platform/test_temporal_setup.py's rule)
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "TMPDIR": str(scratch),
        "TEMPORAL_ADDRESS": "127.0.0.1:7233",
        "TEMPORAL_SETUP_TIMEOUT": str(timeout_s),
        "TEMPORAL_CLI_BIN": str(fake),
        "FAKE_LOG": str(log),
        "FAKE_HEALTH": health,
        "FAKE_DESCRIBE": describe,
        "FAKE_CREATE": create,
        "FAKE_LIST": list,
    }
    started = time.monotonic()
    done = subprocess.run(
        ["sh", str(SETUP_SCRIPT), "namespace"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    calls = log.read_text(encoding="utf-8").splitlines()
    return done, calls, time.monotonic() - started


def test_the_first_call_waits_out_three_not_healthy_answers(tmp_path: Path):
    """The task's own row: the fake answers "not healthy" three times, then the job completes."""
    done, calls, elapsed = _run(tmp_path, describe="nothealthy,nothealthy,nothealthy,notfound")
    assert done.returncode == 0, done.stderr
    assert "namespace default is registered" in done.stdout, done.stdout
    assert calls == [
        "cluster health",
        *["namespace describe"] * 4,
        "namespace create",
        "search-attribute list",
    ], calls
    assert elapsed >= 2.5, f"three retries took {elapsed:.1f}s: they are not once a second"


def test_the_namespace_create_waits_out_not_healthy_too(tmp_path: Path):
    """O5 names create beside describe. A create that was answered "not healthy" twice and then
    "already exists" is the race a second setup wins: registered all the same."""
    done, calls, _ = _run(tmp_path, describe="notfound", create="nothealthy,nothealthy,exists")
    assert done.returncode == 0, done.stderr
    assert calls.count("namespace create") == 3, calls
    assert "namespace default is registered" in done.stdout


def test_a_refused_connection_on_the_first_call_is_retried(tmp_path: Path):
    done, calls, _ = _run(tmp_path, describe="refused,refused,ok")
    assert done.returncode == 0, done.stderr
    assert calls.count("namespace describe") == 3, calls


def test_when_temporal_stays_unhealthy_it_fails_at_the_timeout_with_the_last_answer(tmp_path: Path):
    done, calls, elapsed = _run(tmp_path, describe="nothealthy", timeout_s=3)
    assert done.returncode == 1, (done.returncode, done.stderr)
    assert "not healthy after 3s" in done.stderr, done.stderr
    assert "Frontend is not healthy yet" in done.stderr, done.stderr  # the last answer
    assert calls.count("namespace describe") == 4, calls  # the first call and one per second
    assert 2.5 <= elapsed < 20, f"it gave up after {elapsed:.1f}s; the timeout is 3 s"


def test_a_real_error_on_the_first_call_is_not_retried(tmp_path: Path):
    """Only the outage is waited out: an error that says nothing about health is final."""
    done, calls, elapsed = _run(tmp_path, describe="other")
    assert done.returncode == 1, (done.returncode, done.stderr)
    assert "cannot describe namespace default" in done.stderr, done.stderr
    assert calls.count("namespace describe") == 1, calls
    assert elapsed < 2.5, f"a real error was retried for {elapsed:.1f}s"


# --- what must not change: the healthcheck stays a port check (O5, fact 6) ------------------


def test_the_temporal_healthcheck_stays_a_port_check():
    services = yaml.safe_load(COMPOSE_PROD.read_text(encoding="utf-8"))["services"]
    assert services["temporal"]["healthcheck"]["test"] == ["CMD", "nc", "-z", "127.0.0.1", "7233"]
    # and the comment that justifies it stays with it: the block from the key to the test
    text = COMPOSE_PROD.read_text(encoding="utf-8")
    at = text.index("    healthcheck:", text.index("  temporal:"))
    block = text[at : text.index("test:", at)]
    assert "client certificate" in block and "setup.sh" in block, block
