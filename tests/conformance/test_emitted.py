"""027 T404: each service emits its planes, and the emitted document equals the contract minus the
pending operations (`scripts/contracts/diff_emitted.py --pending`).

Every row emits from the owning service in a child interpreter (see emit_kit.py): nothing here
imports a service's package into the test process. Each row is RED until `openapi.emit` and the
routers exist.
"""

import json
import subprocess
import sys

import pytest
from emit_kit import PENDING, PLANES, REPO, SETTINGS, child, emitted


def diff(path, plane, *, pending=True):
    """The script as a command, run from the checkout: its exit, stdout and stderr."""
    command = [sys.executable, "scripts/contracts/diff_emitted.py", str(path), plane]
    if pending:
        command += ["--pending", str(PENDING)]
    return subprocess.run(command, cwd=REPO, capture_output=True, text=True, check=False)


@pytest.mark.parametrize("plane", PLANES)
def test_e01_the_emitted_plane_equals_the_contract_minus_the_pending_list(plane, tmp_path):
    document = tmp_path / f"{plane}.json"
    document.write_text(json.dumps(emitted(plane)), encoding="utf-8")
    result = diff(document, plane)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert f"check diff_emitted ok: {document} equals the {plane} contract" in result.stdout


@pytest.mark.parametrize("plane", PLANES)
def test_e02_without_the_pending_list_the_same_document_differs(plane, tmp_path):
    # The list is the only reason e01 passes: a document with the pending ids still in it fails.
    document = tmp_path / f"{plane}.json"
    document.write_text(json.dumps(emitted(plane)), encoding="utf-8")
    result = diff(document, plane, pending=False)
    assert result.returncode == 1, result.stdout + result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("plane", PLANES)
def test_e03_each_emitted_document_is_an_openapi_3_1_document(plane):
    document = emitted(plane)
    assert str(document.get("openapi", "")).startswith("3.1"), document.get("openapi")
    assert isinstance(document.get("paths"), dict), sorted(document)


@pytest.mark.parametrize(
    ("module", "plane"),
    [
        ("kroker_server", "data-plane"),  # the gateway's plane, asked of the server
        ("kroker_gateway", "ingest"),
        ("kroker_gateway", "control-plane"),
    ],
)
def test_e04_a_service_refuses_a_plane_it_does_not_serve(module, plane):
    code = (
        "import django\n"
        "django.setup()\n"
        f"from {module}.openapi import emit\n"
        "try:\n"
        f"    emit({plane!r})\n"
        "except ValueError:\n"
        "    print('ValueError')\n"
        "else:\n"
        "    print('returned')\n"
    )
    done = child(code, DJANGO_SETTINGS_MODULE=SETTINGS[module])
    assert done.returncode == 0, done.stderr[-1200:]
    assert done.stdout.strip() == "ValueError", done.stdout


@pytest.mark.parametrize(
    ("module", "prefixes"),
    [
        ("kroker_server", {"api/v1/", "ingest/v1/"}),
        ("kroker_gateway", {"data/v1/"}),
    ],
)
def test_e05_each_urlconf_includes_its_routers_under_the_plane_prefixes(module, prefixes):
    code = (
        "import django, json\n"
        "django.setup()\n"
        "from django.urls import get_resolver\n"
        "print(json.dumps([str(p.pattern) for p in get_resolver().url_patterns]))\n"
    )
    done = child(code, DJANGO_SETTINGS_MODULE=SETTINGS[module])
    assert done.returncode == 0, done.stderr[-1200:]
    served = set(json.loads(done.stdout.strip().splitlines()[-1]))
    assert prefixes <= served, (module, sorted(served))
