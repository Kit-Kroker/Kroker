"""Shared helpers of the compose tests that run Docker against the issued PKI (027 T113, T403).

test_compose_prod.py and test_compose_pki.py both use the one PKI volume, the Docker helpers and the
pair lists here. The pairs are the authority's layout: each name is a path under /pki, and the
owner of each key is the uid the compose file runs its service as. T403 adds the gateway's pair
(uid 10002); the row that pins pg_ident is in test_compose_pki.py.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

VOLUMES: list[str] = []
ISSUE_SH = ROOT / "deploy" / "pki" / "issue.sh"


PG_IMAGE = "pgvector/pgvector:1.0.0-pg16"


TAG = f"kroker-test-t113-{os.getpid()}"


needs_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")


PKI_CERTS = (
    "ca.crt",
    "admin/admin.crt",
    "postgres/postgres.crt",
    "temporal/temporal.crt",
    "temporal-namespace/temporal-namespace.crt",
    "temporal-setup/temporal-setup.crt",
    "hindsight/hindsight.crt",
    "worker-core/worker-core.crt",
    "worker-harness/worker-harness.crt",
    "gateway/gateway.crt",
    "server/server.crt",
    "rustfs/rustfs_cert.pem",
)


KEY_UID = {  # each key's owner (section 5); every other key belongs to root
    "ca.key": 0,
    "admin/admin.key": 0,
    "postgres/postgres.key": 999,
    "temporal/temporal.key": 1000,
    "temporal-namespace/temporal-namespace.key": 1000,  # the admin-tools image runs as uid 1000
    "temporal-setup/temporal-setup.key": 0,
    "hindsight/hindsight.key": 1000,
    "worker-core/worker-core.key": 0,
    "worker-harness/worker-harness.key": 0,
    "gateway/gateway.key": 10002,
    "server/server.key": 10003,
    "server/signing.key": 10003,  # 027 M2: the gateway-token signing key, the server's alone
    "rustfs/rustfs_key.pem": 10001,
}


PKI_FILES = {*PKI_CERTS, *KEY_UID, "postgres/pg_hba.conf", "postgres/pg_ident.conf"}


def _docker(*args: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """One docker command with this process's environment plus env; the caller asserts."""
    merged = {**os.environ, **(env or {})}
    cmd = ["docker", *args]
    return subprocess.run(cmd, env=merged, capture_output=True, text=True, check=False)


def _poll(ready: Callable[[], bool], what: str) -> None:
    for _ in range(120):
        if ready():
            return
        time.sleep(0.5)
    pytest.fail(f"{what} never became ready")


def _in_pki(vol: str, script: str) -> subprocess.CompletedProcess[str]:
    """A shell script in the postgres image, the volume at /pki (openssl and psql are there)."""
    mount = f"{vol}:/pki"
    return _docker("run", "--rm", "-v", mount, "--entrypoint", "sh", PG_IMAGE, "-c", script)


def _issue(vol: str, writable: bool = True) -> subprocess.CompletedProcess[str]:
    mount = f"{vol}:/pki" if writable else f"{vol}:/pki:ro"
    return _docker(
        "run",
        "--rm",
        "-v",
        f"{ISSUE_SH}:/deploy/pki/issue.sh:ro",
        "-v",
        mount,
        "-e",
        "KROKER_PKI_DIR=/pki",
        "--entrypoint",
        "sh",
        PG_IMAGE,
        "/deploy/pki/issue.sh",
    )


@pytest.fixture(scope="module", name="pki")
def pki_volume() -> Iterator[str]:
    """deploy/pki/issue.sh run in the postgres image into one named volume."""
    assert ISSUE_SH.is_file(), f"missing {ISSUE_SH}"
    vol = f"{TAG}-pki"
    VOLUMES.append(vol)
    try:
        issued = _issue(vol)
        assert issued.returncode == 0, issued.stderr
        yield vol
    finally:
        _docker("volume", "rm", "-f", vol)
