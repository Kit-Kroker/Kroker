"""027 T427: the emitted document is contract-exact, from the routes and the generated metadata.

The rows run the real assembly: a test URLconf of real dmr controllers (exact_kit.py) is built
with `dmr.openapi.build_schema` under the service's own settings, assembled by
`kroker_api._emit.assemble`, and compared with the plane's contract by
`scripts/contracts/diff_emitted.py`, which is unchanged. The pending list is the plane's whole
operation list minus the one operation under test, so the diff compares that operation alone, with
its components. Each row emits in a child interpreter: nothing here imports a service's package, or
the kit's controllers, into the test process.

Each row is RED until `kroker_api._emit` exists and the services set `semantic_responses: False`.
"""

from __future__ import annotations

import functools
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for
from tests.conftest import child_env

REPO = Path(__file__).resolve().parents[2]
KIT = Path(__file__).resolve().parent
SRC = REPO / "src"
LOGOUT = "identity_logoutSession"
RELEASE = "work_releaseTask"
LOGOUT_PATH = "/api/v1/auth/logout"
RELEASE_PATH = "/api/v1/runs/{run_id}/tasks/{task_id}/release"
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
DOCUMENT_MEMBERS = ("openapi", "info", "servers", "security", "tags", "x-kroker-notes")
# the settings module each service runs under, and the one a row asks of its dmr settings
SERVICE_SETTINGS = {
    "kroker_server": "kroker_server.settings.dev",
    "kroker_gateway": "kroker_gateway.settings",
}


def _child(
    code: str, *, settings: str, pythonpath: tuple[Path, ...]
) -> subprocess.CompletedProcess:
    """A child interpreter on `pythonpath`, under `settings`, with the caller's environment."""
    env = child_env(
        DJANGO_SETTINGS_MODULE=settings,
        PYTHONPATH=os.pathsep.join(str(part) for part in pythonpath),
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )


@functools.cache
def _bundled(plane: str) -> dict[str, Any]:
    """The plane's bundled contract, as the bundler writes it (redocly, as diff_emitted runs it)."""
    with tempfile.TemporaryDirectory() as scratch:
        output = bundle(root_for(plane), Path(scratch) / f"{plane}.yaml")
        return yaml.safe_load(Path(output).read_text(encoding="utf-8"))


@functools.cache
def _control_ids() -> tuple[str, ...]:
    """Every operationId of the control-plane contract, in document order."""
    return tuple(
        op["operationId"]
        for item in _bundled("control-plane")["paths"].values()
        for method, op in item.items()
        if method in METHODS
    )


def _emitted(route: str, variant: str, tmp_path: Path) -> Path:
    """The assembled document of one route variant, written to a file the diff reads."""
    code = (
        "import django, json, sys\n"
        "django.setup()\n"
        "from dmr.openapi import build_schema\n"
        "from exact_kit import build\n"
        "from kroker_api._emit import assemble\n"
        f"document = dict(build_schema(build({route!r}, {variant!r})).convert())\n"
        "json.dump(assemble(document, 'control-plane'), sys.stdout)\n"
    )
    done = _child(code, settings=SERVICE_SETTINGS["kroker_server"], pythonpath=(SRC, KIT))
    assert done.returncode == 0, done.stderr[-1500:]
    document = json.loads(done.stdout)
    path = tmp_path / f"{route}-{variant}.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _pending(tmp_path: Path, keep: str) -> Path:
    """The control-plane pending list: every operation but `keep`, the one under test."""
    assert keep in _control_ids(), f"{keep} is not a control-plane operation"
    path = tmp_path / f"pending-without-{keep}.yaml"
    path.write_text(
        yaml.safe_dump({"control-plane": sorted(set(_control_ids()) - {keep})}), encoding="utf-8"
    )
    return path


def _diff(document: Path, pending: Path) -> subprocess.CompletedProcess:
    """diff_emitted.py, run as the script it is, from the checkout."""
    return subprocess.run(
        [
            sys.executable,
            "scripts/contracts/diff_emitted.py",
            str(document),
            "control-plane",
            "--pending",
            str(pending),
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )


def _bound_name(response: dict[str, Any]) -> str | None:
    """The component a response's schema references, by name; None when it has no reference."""
    for media in (response.get("content") or {}).values():
        ref = (media.get("schema") or {}).get("$ref")
        if isinstance(ref, str):
            return ref.rsplit("/", 1)[-1]
    return None


def test_x01_the_logout_route_through_its_controller_equals_the_contract(tmp_path):
    document = _emitted("logout", "exact", tmp_path)
    result = _diff(document, _pending(tmp_path, LOGOUT))
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert f"check diff_emitted ok: {document} equals the control-plane contract" in result.stdout


def test_x02_the_logout_operation_has_the_contract_statuses_and_bound_dtos(tmp_path):
    operation = json.loads(_emitted("logout", "exact", tmp_path).read_text())["paths"][LOGOUT_PATH][
        "post"
    ]
    assert operation["operationId"] == LOGOUT
    assert set(operation["responses"]) == {"204", "401", "403"}, sorted(operation["responses"])
    assert _bound_name(operation["responses"]["401"]) == "Problem401Unauthenticated"
    assert _bound_name(operation["responses"]["403"]) == "Problem403CsrfRejected"


@pytest.mark.parametrize(
    ("variant", "reason"),
    [
        pytest.param("missing-403", "a status the contract has and the code drops", id="missing"),
        pytest.param("extra-400", "a status the code declares and the contract lacks", id="extra"),
        pytest.param(
            "wrong-dto",
            "a DTO bound to the wrong status (401 bound to Problem403CsrfRejected)",
            id="wrong-dto",
        ),
        pytest.param("unknown-operation", "an operationId the contract lacks", id="unknown-id"),
    ],
)
def test_x03_the_diff_refuses_a_logout_that_differs_from_the_contract(variant, reason, tmp_path):
    document = _emitted("logout", variant, tmp_path)
    result = _diff(document, _pending(tmp_path, LOGOUT))
    assert result.returncode == 1, (reason, result.stdout, result.stderr[-1500:])
    assert result.stdout == "", reason
    assert "Traceback" not in result.stderr, reason


def test_x04_a_route_with_path_parameters_and_a_body_equals_the_contract(tmp_path):
    document = _emitted("release", "exact", tmp_path)
    result = _diff(document, _pending(tmp_path, RELEASE))
    assert result.returncode == 0, result.stdout + result.stderr
    operation = json.loads(document.read_text())["paths"][RELEASE_PATH]["post"]
    path_params = {p["name"] for p in operation["parameters"] if p["in"] == "path"}
    assert path_params == {"run_id", "task_id"}, path_params
    body = operation["requestBody"]["content"]["application/json"]["schema"]
    assert body["$ref"].endswith("/TaskFencing"), body


@pytest.mark.parametrize(
    "settings",
    [
        "kroker_server.settings.dev",
        "kroker_server.settings.prod",
        "kroker_server.settings.idp",
        "kroker_gateway.settings",
    ],
)
def test_x05_each_service_sets_semantic_responses_off(settings):
    """dmr's automatic 400, 406 and 422 are not declared by the code, so the services switch them
    off: otherwise every assembled operation would carry statuses the contract does not have."""
    code = (
        "import django\n"
        "django.setup()\n"
        "from dmr.settings import Settings, resolve_setting\n"
        "print(resolve_setting(Settings.semantic_responses))\n"
    )
    done = _child(code, settings=settings, pythonpath=(SRC,))
    assert done.returncode == 0, done.stderr[-1500:]
    assert done.stdout.strip().splitlines()[-1] == "False", done.stdout


@pytest.mark.parametrize(
    ("service", "plane"),
    [
        ("kroker_server", "control-plane"),
        ("kroker_server", "ingest"),
        ("kroker_gateway", "data-plane"),
    ],
)
def test_x06_a_service_emit_takes_its_document_members_from_the_contract(service, plane):
    code = (
        "import django, json, sys\n"
        "django.setup()\n"
        f"from {service}.openapi import emit\n"
        f"json.dump(emit({plane!r}), sys.stdout)\n"
    )
    done = _child(code, settings=SERVICE_SETTINGS[service], pythonpath=(SRC,))
    assert done.returncode == 0, done.stderr[-1500:]
    emitted = json.loads(done.stdout)
    contract = _bundled(plane)
    for member in DOCUMENT_MEMBERS:
        if member in contract:
            assert emitted.get(member) == contract[member], member
    assert emitted["components"]["securitySchemes"] == contract["components"]["securitySchemes"]
