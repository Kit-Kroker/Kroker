"""What the sandbox tier tests share with an engine (027 T205): the marks, the image, the probe.

The rows that need an engine are marked ``docker`` (off by default, like every ``docker`` row of
the repo) and skip, with a reason, where no daemon answers or where it offers no ``runsc``."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from sdlc.sandbox import ExecResult, SandboxLimits

ROOT = Path(__file__).resolve().parents[2]
SANDBOX_IMAGE = "kroker-sandbox:t205-test"
WORKER_IMAGE = "kroker-worker:t205-test"


def _engine_says(*words: str) -> str | None:
    """What ``docker <words>`` prints, or None when it cannot be asked."""
    if shutil.which("docker") is None:
        return None
    try:
        asked = subprocess.run(
            ["docker", *words], capture_output=True, text=True, timeout=60, check=False
        )
    except OSError:
        return None
    return asked.stdout if asked.returncode == 0 else None


def _daemon_answers() -> bool:
    return _engine_says("info", "--format", "{{.ServerVersion}}") is not None


def _runsc_registered() -> bool:
    return '"runsc"' in (_engine_says("info", "--format", "{{json .Runtimes}}") or "")


docker_row = pytest.mark.docker
"""The repo's ``docker`` mark: off in the default tier, selected by ``pytest -m docker``."""


def wait_for_workspace(name: str, seconds: float = 30.0) -> None:
    """Until the keeper of this container has made the workspace."""
    deadline = time.monotonic() + seconds
    while (
        subprocess.run(
            ["docker", "exec", name, "test", "-d", "/tmp/workspace"],
            capture_output=True,
            check=False,
        ).returncode
        != 0
    ):
        assert time.monotonic() < deadline, f"{name} never made its workspace"
        time.sleep(0.05)


# Asked inside a sandbox. One line: ``PROBE`` and a JSON object.
INSIDE = r"""
import errno, json, os, socket, stat
status = open("/proc/self/status").read()
def field(key):
    return [line.split()[1] for line in status.splitlines() if line.startswith(key)][0]
try:
    open("/var/tmp/kroker-sandbox/probe", "w"); root = "writable"
except OSError as error:
    root = f"errno {error.errno}"
try:
    probe_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe_socket.settimeout(2)
    probe_socket.connect(("192.0.2.1", 9))  # TEST-NET-1: a route is all this asks for
    outside = "reachable"
except OSError as error:
    outside = errno.errorcode.get(error.errno, str(error.errno))
scratch = os.statvfs("/tmp")
probe = {
    "uid": os.getuid(),
    "gid": os.getgid(),
    "cap_eff": field("CapEff:"),
    "cap_bnd": field("CapBnd:"),
    "no_new_privs": field("NoNewPrivs:"),
    "kernel": os.uname().release,
    "root": root,
    "scratch_mb": scratch.f_blocks * scratch.f_frsize // 2**20,
    "outside": outside,
    "home": os.environ.get("HOME"),
    "tmpdir": os.environ.get("TMPDIR"),
    "cwd": os.getcwd(),
    "mode workspace": oct(stat.S_IMODE(os.stat("/tmp/workspace").st_mode)),
}
for path in (
    "/tmp/workspace",
    os.environ.get("TMPDIR", "/tmp"),
    os.environ.get("HOME", "/none"),
):
    probe["writable " + path] = os.access(path, os.W_OK)
print("PROBE" + json.dumps(probe))
"""


def inside(result: ExecResult) -> dict[str, Any]:
    """The probe's object, read from a command's output."""
    line = next(line for line in result.stdout.splitlines() if line.startswith("PROBE"))
    loaded: dict[str, Any] = json.loads(line[len("PROBE") :])
    return loaded


def assert_hardened(probe: dict[str, Any], limits: SandboxLimits, *, gvisor: bool) -> None:
    """What a container sandbox must show from inside; raises on the first thing it lacks."""
    assert probe["uid"] != 0 and probe["gid"] != 0, "runs as root"
    assert probe["cap_eff"] == "0000000000000000", f"effective capabilities {probe['cap_eff']}"
    assert probe["cap_bnd"] == "0000000000000000", f"bounding set {probe['cap_bnd']}"
    assert probe["no_new_privs"] == "1", "may gain privileges"
    # 30 is EROFS (runc); gVisor answers 13, EACCES. Either says the write was refused.
    assert probe["root"] in ("errno 30", "errno 13"), (
        f"the root filesystem is not read-only: {probe['root']}"
    )
    assert probe["scratch_mb"] == limits.disk_mb, f"writable space {probe['scratch_mb']} MB"
    assert probe["outside"] == "ENETUNREACH", f"the outside is {probe['outside']}"
    assert probe["cwd"] == "/tmp/workspace" and probe["writable /tmp/workspace"]
    assert probe["writable /tmp"] and probe["writable " + probe["home"]]
    assert probe["mode workspace"] == "0o700", f"workspace mode {probe['mode workspace']}"
    if gvisor:
        release = probe["kernel"]
        assert release.endswith("-gvisor") or release == "4.4.0", (
            f"not under gVisor: kernel {release}"
        )
