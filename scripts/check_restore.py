"""The restore drill of 027 T116 as a gate (FR-PLT-018, AS-PLT-05, SC-008).

``deploy/scripts/drill.sh`` builds the kroker image from this tree, brings a stack up, runs the
token-free demo, backs the stack up, brings a fresh stack up with new passwords, restores the
backup into it, checks every sentinel and runs the demo again. It needs Docker and takes
minutes; nothing of the host's own stacks is touched.

Without Docker the gate reports a skip on a workstation and fails in CI (the convention of
``scripts/check_mcp.py``): a skip that returned 0 in CI would be a green run that checked
nothing.

The standard library alone: the CI job needs Python on the runner and nothing else.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRILL = ROOT / "deploy" / "scripts" / "drill.sh"


def docker_problem() -> str | None:
    """Why Docker cannot be used here, or ``None`` when it can."""
    if shutil.which("docker") is None:
        return "docker is not on PATH"
    if subprocess.run(["docker", "info"], capture_output=True, check=False).returncode != 0:
        return "its daemon does not answer"
    return None


def main() -> int:
    why = docker_problem()
    if why is not None:
        if os.environ.get("CI"):
            print(f"restore gate: FAILED ({why}): the restore drill is required in CI")
            return 1
        print(f"restore gate: SKIPPED ({why})")
        return 0
    done = subprocess.run(["sh", str(DRILL)], cwd=ROOT, check=False)
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())
