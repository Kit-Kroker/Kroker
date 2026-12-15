"""The fixture of the DDL tests: the pinned image, the DDL applied in one pass, the readers.

T041 (R-16, AS-PLT-08, FR-ID-070). ``tests/data_model/test_ddl.py`` applies the three files of
``docs/data-model/`` to a disposable container of the pinned image and asserts the grants the
database then holds. One container per module; the apply is one pass - ``control.sql``,
``data.sql``, ``roles.sql`` - and every psql exit is recorded, never raised: the rows decide. A
probe of a role is ONE ``psql -c`` text with ``SET ROLE`` first: a refusal is exit 1, and after a
failed statement nothing runs.
"""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

IMAGE = "pgvector/pgvector:1.0.0-pg16"  # PostgreSQL 16.16 with pgvector: 027 T113's pin
FILES = ("control.sql", "data.sql", "roles.sql")
DDL_DIR = Path(__file__).resolve().parents[2] / "docs" / "data-model"
TRIES = 30
# Per ordinary table of the five schemas, one line: ``<schema>.<table> <p1,p2>`` - and psql's ``-A``
# keeps the trailing space of a table the role holds no privilege on.
MATRIX = (
    "select n.nspname || '.' || c.relname || ' ' || coalesce((select string_agg(p, ',' order by p)"
    " from unnest(array['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'"
    "]) as p"
    " where has_table_privilege('<role>', c.oid, p)), '')"
    " from pg_class c join pg_namespace n on n.oid = c.relnamespace where c.relkind = 'r'"
    " and n.nspname in ('public','agent','system','secrets','gateway') order by 1"
)


@dataclass(frozen=True)
class Sql:
    """One psql run: its exit code, its stdout and its stderr."""

    code: int
    out: str
    err: str


def _run(container: str, *args: str) -> Sql:
    """One ``psql`` in the container, whatever its exit; ``-A -t -q``: a value per line, no more -
    not the ``SET`` tag of a probe under a role."""
    done = subprocess.run(
        ["docker", "exec", container, "psql", "-h", "127.0.0.1", "-U", "postgres", "-Atq", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return Sql(done.returncode, done.stdout, done.stderr)


class Pg:
    """The module's one container: the apply's record and the readers."""

    def __init__(self, container: str) -> None:
        self._container = container
        self.image = IMAGE
        self.applied: list[tuple[str, int]] = []

    def sql(self, text: str, role: str | None = None) -> Sql:
        """One psql run of ``text``; under ``SET ROLE <role>;`` with a role, as ONE ``-c``."""
        sent = text if role is None else f"SET ROLE {role}; {text}"
        return _run(self._container, "-c", sent)

    def file(self, name: str) -> Sql:
        """One of the three files, from the container's ``/ddl``; ``applied`` is not touched."""
        if name not in FILES:
            raise ValueError(name)
        return _run(self._container, "-v", "ON_ERROR_STOP=1", "-f", f"/ddl/{name}")

    def tables(self, schema: str) -> list[str]:
        """The ordinary tables of ``schema``, by name; a schema without tables gives ``[]``."""
        asked = _run(
            self._container,
            "-c",
            f"select tablename from pg_tables where schemaname = '{schema}' order by tablename",
        )
        assert asked.code == 0, asked.err
        return asked.out.split()

    def plain_column(self, qualified: str) -> str:
        """The first column of the table an UPDATE may set: neither generated nor an identity."""
        schema, _, table = qualified.partition(".")
        asked = _run(
            self._container,
            "-c",
            "select column_name from information_schema.columns"
            f" where table_schema = '{schema}' and table_name = '{table}'"
            " and is_generated = 'NEVER' and is_identity = 'NO'"
            " order by ordinal_position limit 1",
        )
        assert asked.code == 0, asked.err
        column = asked.out.strip()
        assert column, f"no column an UPDATE may set: {qualified}"
        return column

    def matrix(self, role: str) -> dict[str, set[str]]:
        """Every ordinary table of the five schemas with the privileges the role holds on it."""
        asked = _run(self._container, "-c", MATRIX.replace("<role>", role))
        assert asked.code == 0, asked.err
        held: dict[str, set[str]] = {}
        for line in asked.out.splitlines():
            qualified, _, privileges = line.partition(" ")
            held[qualified] = {p for p in privileges.split(",") if p}
        return held


@pytest.fixture(scope="module")
def pg() -> Iterator[Pg]:
    """The module's one container with the DDL applied once; stopped whatever came before."""
    container = f"kroker-test-ddl-{os.getpid()}"
    started = subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            container,
            "-e",
            "POSTGRES_HOST_AUTH_METHOD=trust",
            "-v",
            f"{DDL_DIR}:/ddl:ro",
            IMAGE,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert started.returncode == 0, started.stderr
    try:
        last = Sql(1, "", "psql was not run")
        for _ in range(TRIES):
            last = _run(container, "-c", "select 1")
            if last.code == 0:
                break
            time.sleep(1)
        assert last.code == 0, f"the container is not ready after {TRIES} tries: {last.err}"
        that = Pg(container)
        for name in FILES:
            that.applied.append((name, that.file(name).code))
        yield that
    finally:
        subprocess.run(["docker", "stop", container], capture_output=True, check=False)
