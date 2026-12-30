"""027 T412: the kit behind test_projects.py. A helper: nothing in it is collected as a test.

`child()` runs `projects_probes.<probe>()` in an interpreter of its own, with Django configured from
the settings the row names and the environment the row gives; every KROKER_ variable of the caller
is dropped first (sign_in_kit does the same). The probes reach the sign-in probes for their Django
setup and their OIDC flow, so the identity folder is on the path too.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent  # tests/kroker_server/projects
KIT = HERE.parent  # tests/kroker_server: control_db and models_kit live here
IDENTITY = KIT / "identity"  # sign_in_probes: the Django setup and the OIDC flow
REPO = HERE.parents[2]
SRC = REPO / "src"
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(IDENTITY))

from control_db import connect, control_database  # noqa: E402 - the paths above are the kits' own
from oidc_stub import Stub  # noqa: E402
from sign_in_kit import oidc_env  # noqa: E402

__all__ = ["Stub", "child", "connect", "control_database", "oidc_env"]


def child(
    probe: str,
    env: dict[str, str] | None = None,
    *,
    settings: str = "kroker_server.settings.dev",
    module: str = "projects_probes",
) -> dict[str, Any]:
    """Run `projects_probes.<probe>()` in a child interpreter; return the JSON it printed last.

    A child that exits non-zero or prints nothing returns {"crash": <its stderr tail>}, so the row
    that reads it fails with the reason rather than with a KeyError.
    """
    command = f"import {module} as probes; probes._setup(); probes.{probe}(); probes._emit()"
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_", "PYTHONPATH"))
    }
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE), str(IDENTITY), str(KIT)])
    environment["DJANGO_SETTINGS_MODULE"] = settings
    environment.update(env or {})
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])
