"""Shared helpers of the conformance tests (027 T404): each service's emitted document, in a child.

A service emits its planes through `<service>.openapi.emit(plane)`, which needs Django set up
with that service's settings. Django reads its settings once per process, so each emission runs in
a child interpreter that names its own settings module and nothing else.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

from scripts.contracts.bundle import bundle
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


# the router each kroker_server plane is served by, and the prefix it is mounted under
ROUTER = {
    "control-plane": ("control_router", "api/v1/"),
    "ingest": ("ingest_router", "ingest/v1/"),
}


def contract_ids(plane: str) -> list[str]:
    """The operationIds of `plane`'s bundled contract: every operation the pending list may name."""
    with tempfile.TemporaryDirectory(prefix="kroker-pending-") as held:
        bundled = bundle(REPO / "api" / plane / "openapi.yaml", Path(held) / f"{plane}.yaml")
        return operation_ids(yaml.safe_load(bundled.read_text(encoding="utf-8")))


def all_pending(root: Path, plane: str) -> None:
    """Make `plane` have nothing to run in the copy of the tree at `root`.

    Every operation of its contract is named pending in the copy's pending list, and the copy's
    server emits no operation for the plane: an empty router is appended to its urls module, after
    the real one, so the name `openapi.emit` imports is the empty one. Only a copy is changed.
    """
    path = root / "tests" / "conformance" / "pending_operations.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data[plane] = sorted(contract_ids(plane))
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    if plane in ROUTER:
        name, prefix = ROUTER[plane]
        urls = root / "src" / "kroker_server" / "urls.py"
        empty = f'\n{name} = Router("{prefix}", [])\n'
        urls.write_text(urls.read_text(encoding="utf-8") + empty, encoding="utf-8")


def operation_ids(document: dict[str, Any]) -> list[str]:
    """The operationIds of a document's operations, in document order, duplicates kept."""
    return [
        op["operationId"]
        for item in document.get("paths", {}).values()
        for method, op in item.items()
        if method in METHODS and isinstance(op, dict)
    ]
