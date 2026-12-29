"""Shared helpers of the conformance tests (027 T404): each service's emitted document, in a child.

A service emits its planes through `<service>.openapi.emit(plane)`, which needs Django set up
with that service's settings. Django reads its settings once per process, so each emission runs in
a child interpreter that names its own settings module and nothing else.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from tests.conftest import child_env

REPO = Path(__file__).resolve().parents[2]
PENDING = Path(__file__).resolve().parent / "pending_operations.yaml"
PLANES = ("control-plane", "data-plane", "ingest")
# the settings module each service runs under (the dev profile of the server)
SETTINGS = {
    "kroker_server": "kroker_server.settings.dev",
    "kroker_gateway": "kroker_gateway.settings",
}
# the service that serves each plane
SERVICE = {
    "control-plane": "kroker_server",
    "ingest": "kroker_server",
    "data-plane": "kroker_gateway",
}
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")


def child(code: str, **env: str) -> subprocess.CompletedProcess[str]:
    """A child interpreter on the source tree, with the caller's environment and `env` on top."""
    full = child_env(PYTHONPATH=str(REPO / "src"), **env)
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO,
        env=full,
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )


def emit_code(module: str, plane: str) -> str:
    return (
        "import django\n"
        "django.setup()\n"
        "import json, sys\n"
        f"from {module}.openapi import emit\n"
        f"json.dump(emit({plane!r}), sys.stdout)\n"
    )


def emitted(plane: str) -> dict[str, Any]:
    """What the owning service emits for `plane`, parsed; a child failure is the error."""
    module = SERVICE[plane]
    done = child(emit_code(module, plane), DJANGO_SETTINGS_MODULE=SETTINGS[module])
    assert done.returncode == 0, done.stderr[-1200:]
    return json.loads(done.stdout)


def operation_ids(document: dict[str, Any]) -> list[str]:
    """The operationIds of a document's operations, in document order, duplicates kept."""
    return [
        op["operationId"]
        for item in document.get("paths", {}).values()
        for method, op in item.items()
        if method in METHODS and isinstance(op, dict)
    ]
