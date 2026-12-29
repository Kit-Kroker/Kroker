"""027 T405/T406: a real control store for the docker-marked rows.

`control_database()` starts one postgres:16.16 container, migrates it with `python -m kroker_migrate
apply` as the superuser the image starts with (the job that applies docs/data-model/control.sql;
apply creates the databases itself), runs the optional seed statements, and yields the control
database's connection. The container is removed with its volume in the context manager's finally.
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import pytest
from models_kit import REPO

PG_IMAGE = "postgres:16.16"
DATABASE = "control"
DATA_DATABASE = "data"


def _docker(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged = {**os.environ, **(env or {})}
    return subprocess.run(
        ["docker", *args], env=merged, capture_output=True, text=True, check=False
    )


def _poll(ready, what: str) -> None:
    for _ in range(120):
        if ready():
            return
        time.sleep(0.5)
    pytest.fail(f"{what} never became ready", pytrace=False)


def connect(info: dict[str, Any], *, autocommit: bool = False):
    """A psycopg connection to the control database of a container started by control_database."""
    import psycopg

    return psycopg.connect(
        host="127.0.0.1",
        port=info["port"],
        user="postgres",
        password=info["password"],
        dbname=DATABASE,
        autocommit=autocommit,
    )


@contextmanager
def control_database(seed: Sequence[str] = ()) -> Iterator[dict[str, Any]]:
    """One migrated control store; yields its port, password and the DSN of its control database."""
    if shutil.which("docker") is None:
        pytest.skip("docker not on PATH")
    name = f"kroker-test-control-{os.getpid()}-{secrets.token_hex(3)}"
    password = secrets.token_urlsafe(18)
    started = _docker(
        "run", "-d", "--name", name, "-e", "POSTGRES_PASSWORD", "-p", "127.0.0.1:0:5432",
        PG_IMAGE,
        env={"POSTGRES_PASSWORD": password},
    )  # fmt: skip
    if started.returncode != 0:
        pytest.fail(f"docker run failed: {started.stderr}", pytrace=False)
    try:
        port = int(_docker("port", name, "5432").stdout.splitlines()[0].rsplit(":", 1)[1])
        ready = ["exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        _poll(lambda: _docker(*ready).returncode == 0, "postgres")
        superuser = f"postgresql://postgres:{password}@127.0.0.1:{port}/postgres?connect_timeout=5"
        environment = {
            **{key: value for key, value in os.environ.items() if not key.startswith("KROKER_")},
            "KROKER_MIGRATE_DSN": superuser,
            "KROKER_CONTROL_DB": DATABASE,
            "KROKER_DATA_DB": DATA_DATABASE,
            "PYTHONPATH": str(REPO / "src"),
        }
        applied = subprocess.run(
            [sys.executable, "-m", "kroker_migrate", "apply"],
            cwd=REPO,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=600,
        )
        assert applied.returncode == 0, (applied.stdout + applied.stderr)[-2000:]
        info = {
            "port": port,
            "password": password,
            "dsn": f"postgresql://postgres:{password}@127.0.0.1:{port}/{DATABASE}",
        }
        if seed:
            with connect(info, autocommit=True) as conn:
                for statement in seed:
                    conn.execute(statement)
        yield info
    finally:
        _docker("rm", "-f", "-v", name)
