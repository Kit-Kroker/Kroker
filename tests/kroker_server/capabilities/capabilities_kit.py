"""027 T414: the kit behind test_capabilities.py. A helper: nothing in it is collected as a test. It
is projects_kit's child runner with this folder on the child's path, so `capabilities_probes`
imports; the seeded company is projects_probes' (the people T412 and T413 name)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent  # tests/kroker_server/capabilities
PROJECTS = HERE.parent / "projects"  # projects_probes: the seeded company and the HTTP helpers
KIT = HERE.parent  # tests/kroker_server: control_db
IDENTITY = KIT / "identity"  # sign_in_probes: the Django setup and the OIDC flow
REPO = HERE.parents[2]
SRC = REPO / "src"
sys.path.insert(0, str(PROJECTS))

from projects_kit import Stub, control_database, oidc_env  # noqa: E402 - the path above is ours
from projects_kit import child as projects_child  # noqa: E402

__all__ = ["Stub", "child", "control_database", "oidc_env"]


def child(probe: str, env: dict[str, str] | None = None) -> dict[str, Any]:
    """Run `capabilities_probes.<probe>()` in a child interpreter; the JSON it printed last."""
    path = [str(SRC), str(HERE), str(PROJECTS), str(IDENTITY), str(KIT)]
    return projects_child(
        probe, {**(env or {}), "PYTHONPATH": os.pathsep.join(path)}, module="capabilities_probes"
    )
