"""027 T407c (CR-P3-04 §4(i), item 4): install.sh shows the one-time owner link once the stack is
up.

After the stack is up and healthy, install.sh runs `compose exec -T kroker-server python -m
kroker_server.bootstrap_link` and shows the link with a one-line instruction. A failure of that step
warns and does not fail the install, and the token is not written into the install's log file.

The rows run the script with a stub `docker` on PATH that answers the stack as healthy and logs
every call, so nothing starts and no image is built. The stub's `exec` prints a link, as the command
would; a second stub mode fails that exec. These rows need no docker and no database.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

from test_upgrade import install_env, run, script_text

LONG = (
    "postgres temporal rustfs hindsight worker-core worker-harness kroker-server kroker-gateway "
    "edge sandbox-egress"
).split()
LINK = "https://localhost/bootstrap#token=stub-token-0123"
EXEC = "exec -T kroker-server python -m kroker_server.bootstrap_link"
STUB = """#!/bin/sh
echo "$*" >> "$T407C_DOCKER_LOG"
case "$*" in
  info*|*" version"*) exit 0 ;;
  *" ps -a -q"*) echo "c1"; exit 0 ;;
  inspect*) for s in __LONG__; do echo "$s running 0 healthy"; done; exit 0 ;;
  *" exec "*)
    if [ -n "$T407C_EXEC_FAIL" ]; then echo "stub: the link command failed" >&2; exit 1; fi
    echo "__LINK__"; exit 0 ;;
  *" run "*) echo "outcome: stub"; exit 0 ;;
esac
exit 0
""".replace("__LONG__", " ".join(LONG)).replace("__LINK__", LINK)


def _stub_path(tmp_path: Path) -> str:
    bin_dir = tmp_path / "stub-bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(STUB, encoding="ascii")
    docker.chmod(docker.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"


def _healthy(tmp_path: Path, **changes: str | None):
    log = tmp_path / "docker.log"
    log.write_text("", encoding="utf-8")
    env = install_env(
        tmp_path / "inst", PATH=_stub_path(tmp_path), T407C_DOCKER_LOG=str(log), **changes
    )
    done = run("install.sh", env=env, timeout=300)
    calls = log.read_text(encoding="utf-8").splitlines()
    return done, calls


def test_i01_the_healthy_stack_runs_the_link_command_last_and_shows_the_link(tmp_path):
    done, calls = _healthy(tmp_path)
    assert done.returncode == 0, (done.returncode, done.stderr[-400:])
    execs = [i for i, call in enumerate(calls) if EXEC in call]
    assert len(execs) == 1, calls
    healthy = [i for i, call in enumerate(calls) if call.startswith("inspect")]
    assert healthy and execs[0] > max(healthy), (execs, healthy)
    assert LINK in done.stdout, done.stdout[-400:]


def test_i02_the_link_comes_with_a_one_line_instruction_in_the_install_output(tmp_path):
    done, _ = _healthy(tmp_path)
    assert done.returncode == 0, (done.returncode, done.stderr[-400:])
    lines = [line for line in done.stdout.splitlines() if "bootstrap" in line.lower()]
    assert any(LINK in line for line in lines), lines
    instruction = [line for line in lines if LINK not in line]
    assert len(instruction) == 1, instruction


def test_i03_a_failed_link_command_warns_and_the_install_still_succeeds(tmp_path):
    done, _ = _healthy(tmp_path, T407C_EXEC_FAIL="1")
    assert done.returncode == 0, (done.returncode, done.stderr[-400:])
    text = (done.stdout + done.stderr).lower()
    assert "warn" in text and "bootstrap" in text, text[-400:]
    assert LINK not in done.stdout + done.stderr


def test_i04_the_link_command_is_not_captured_into_the_install_log(tmp_path):
    lines = [line for line in script_text("install.sh").splitlines() if "bootstrap_link" in line]
    assert lines, "install.sh never runs bootstrap_link"
    for line in lines:
        assert '"$LOG"' not in line and "tee" not in line, line
