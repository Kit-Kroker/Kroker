"""027 T405: the control store's models match the migrated database, and scoping holds on it.

A real Postgres (postgres:16.16, one container per module, removed in the fixture's finally) is
migrated by `python -m kroker_migrate apply`, the job that applies docs/data-model/control.sql. The
test then reads the database's catalogue and the models' declarations, and compares them both ways
over all 36 tables: the columns, the types, the nullability, the defaults and the primary keys.

Two things the comparison cannot hold, and so does not: identity (a GENERATED ALWAYS column has no
clause in a managed=False model), and the precision of an unconstrained numeric (Django's
DecimalField always declares one; a field whose db_type is plain numeric is the implementation's
to write).

The round trip, one per table kind, runs the managers against the real database: the company's own
rows, the caller's project rows, a row of a project the caller does not hold (seeded, and never
visible), a thread child whose thread is in another project, the audit rows with no project, and
the company's budget rows. A write outside the scope is refused and leaves no row.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from typing import Any

import pytest
from models_kit import REPO, TABLES, child

pytestmark = pytest.mark.docker

PG_IMAGE = "postgres:16.16"
DATABASE = "t405_control"
DATA_DATABASE = "t405_data"
requires_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")

SEED = [
    "INSERT INTO company (company_id, id, name) "
    "VALUES ('acme', 'acme', 'Acme'), ('other', 'other', 'Other')",
    "INSERT INTO person (company_id, id, oidc_subject, email, display_name) "
    "VALUES ('acme', 'u1', 'sub-u1', 'u1@acme.test', 'U1')",
    "INSERT INTO project (company_id, id, name) VALUES ('acme', 'p1', 'P1'), ('acme', 'p2', 'P2')",
    "INSERT INTO membership (company_id, id, person, project, role) VALUES "
    "('acme', 'm1', 'u1', 'p1', 'Viewer'), ('acme', 'm2', 'u1', 'p2', 'Owner')",
    "INSERT INTO chat_thread (company_id, id, project, visibility, title) VALUES "
    "('acme', 't1', 'p1', 'team', 'T1'), ('acme', 't2', 'p2', 'team', 'T2')",
    "INSERT INTO chat_message (company_id, id, thread, kind, principal, channel, created_at, text) "
    "VALUES ('acme', 'msg1', 't1', 'user', 'u1', 'web', now(), 'hi'), "
    "('acme', 'msg2', 't2', 'user', 'u1', 'web', now(), 'hidden')",
    "INSERT INTO audit_entry "
    "(company_id, principal, principal_kind, channel, action, object, at, project) "
    "VALUES ('acme', 'u1', 'person', 'web', 'p1-action', 'x', now(), 'p1'), "
    "('acme', 'u1', 'person', 'web', 'p2-action', 'x', now(), 'p2'), "
    "('acme', 'u1', 'person', 'web', 'null-action', 'x', now(), NULL)",
    "INSERT INTO budget (company_id, scope, project, month, cap) VALUES "
    "('acme', 'company', '', '2026-01-01', 100), ('acme', 'project', 'p1', '2026-01-01', 10), "
    "('acme', 'project', 'p2', '2026-01-01', 20)",
    "INSERT INTO idempotency_key (company_id, key, principal, operation, body_hash, response_ref) "
    "VALUES ('acme', 'k1', 'u1', 'op', 'h', 'r')",
]

# The round trip's answers, in the order the probe makes its calls (control_probes.roundtrip).
EXPECTED_ROUNDTRIP: dict[str, Any] = {
    "person:A": ["u1"],
    "person:B": [],
    "person:create": "u2",
    "person:A_after": ["u1", "u2"],
    "project:A": ["p1"],
    "project:B": [],
    "membership:A": ["m1"],
    "membership:create_p1": "m3",
    "membership:create_p2": {"raised": "OutOfScope"},
    "membership:A_after": ["m1", "m3"],
    "membership:empty": [],
    "chat_message:A": ["msg1"],
    "chat_message:create_t1": "msg3",
    "chat_message:create_t2": {"raised": "OutOfScope"},
    "chat_message:create_other_company": {"raised": "OutOfScope"},
    "audit:A": ["p1-action"],
    "audit:A_after": ["created-p1", "p1-action"],
    "budget:A": ["company||2026-01-01", "project|p1|2026-01-01"],
    "budget:create_company": "2026-02-01",
    "budget:A_after": [
        "company||2026-01-01",
        "company||2026-02-01",
        "project|p1|2026-01-01",
    ],
    "budget:empty": ["company||2026-01-01", "company||2026-02-01"],
    "idempotency:A": ["k1"],
    "idempotency:B": [],
}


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


@pytest.fixture(scope="module")
def database() -> Iterator[dict[str, Any]]:
    """One Postgres container, migrated by kroker_migrate; the control database's connection."""
    if shutil.which("docker") is None:
        pytest.skip("docker not on PATH")
    name = f"kroker-test-t405-pg-{os.getpid()}"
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
            **{k: v for k, v in os.environ.items() if not k.startswith("KROKER_")},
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
        yield {
            "port": port,
            "password": password,
            "dsn": f"postgresql://postgres:{password}@127.0.0.1:{port}/{DATABASE}",
        }
    finally:
        _docker("rm", "-f", "-v", name)


@pytest.fixture(scope="module")
def catalogue(database) -> dict[str, Any]:
    """The migrated database's tables: each column's type, nullability and default, and the keys."""
    import psycopg

    columns_sql = """
        SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod),
               a.attnotnull, pg_get_expr(d.adbin, d.adrelid)
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
        WHERE n.nspname = 'public' AND c.relkind = 'r' AND a.attnum > 0 AND NOT a.attisdropped
        ORDER BY c.relname, a.attnum
    """
    keys_sql = """
        SELECT c.relname, a.attname, array_position(i.indkey::int2[], a.attnum)
        FROM pg_index i
        JOIN pg_class c ON c.oid = i.indrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = ANY(i.indkey)
        WHERE i.indisprimary AND n.nspname = 'public'
        ORDER BY c.relname, 3
    """
    tables: dict[str, dict[str, tuple]] = {}
    keys: dict[str, list[str]] = {}
    with psycopg.connect(
        host="127.0.0.1",
        port=database["port"],
        user="postgres",
        password=database["password"],
        dbname=DATABASE,
    ) as conn:
        for table, column, declared, not_null, default in conn.execute(columns_sql).fetchall():
            tables.setdefault(table, {})[column] = (declared, bool(not_null), default)
        for table, column, _position in conn.execute(keys_sql).fetchall():
            keys.setdefault(table, []).append(column)
    return {"tables": tables, "keys": keys}


@pytest.fixture(scope="module")
def shapes(database) -> dict[str, Any]:
    return child("models", env={"KROKER_CONTROL_DSN": database["dsn"]})


@pytest.fixture(scope="module")
def seeded(database) -> None:
    """The rows the round trip reads: the company's, two projects', and the adversarial ones."""
    import psycopg

    with psycopg.connect(
        host="127.0.0.1",
        port=database["port"],
        user="postgres",
        password=database["password"],
        dbname=DATABASE,
        autocommit=True,
    ) as conn:
        for statement in SEED:
            conn.execute(statement)


@pytest.fixture(scope="module")
def roundtrip(database, seeded) -> dict[str, Any]:
    return child("roundtrip", env={"KROKER_CONTROL_DSN": database["dsn"]})


def _value(probe: dict, key: str):
    if "crash" in probe:
        pytest.fail(f"the probe crashed:\n{probe['crash']}", pytrace=False)
    if key not in probe:
        pytest.fail(f"the probe reported nothing for {key!r}", pytrace=False)
    value = probe[key]
    if isinstance(value, dict) and "error" in value:
        pytest.fail(f"{key}: {value['error']}", pytrace=False)
    return value


def _normal_type(declared: str) -> str:
    """Django's db_type written as the catalogue writes it: varchar(n) is character varying(n)."""
    return re.sub(r"^varchar", "character varying", declared.strip())


def _normal_default(text: str | None) -> str | None:
    """A catalogue default without its cast and quotes: '{}'::text[] is {}, false is false."""
    if text is None:
        return None
    bare = re.sub(r"::[a-z][a-z ]*(\[\])?$", "", text.strip())
    return bare.strip("'")


def _same_default(catalogue_text: str | None, declared: str | None) -> bool:
    expected = _normal_default(catalogue_text)
    if declared is None or expected is None:
        return declared is None and expected is None
    if declared.startswith("<"):  # an expression: now() and its spellings are the same default
        return expected.lower() in ("now()", "current_timestamp", "transaction_timestamp()")
    return expected == declared


# --- the migrated database holds the DDL's tables and the models describe them --------------------


def test_d01_the_migrated_database_has_the_thirty_six_tables(catalogue):
    assert set(catalogue["tables"]) == set(TABLES), sorted(set(catalogue["tables"]) ^ set(TABLES))


@pytest.mark.parametrize("table", sorted(TABLES))
def test_d02_the_model_matches_its_table_in_columns_types_nullability_defaults_and_key(
    table, catalogue, shapes
):
    shape = _value(shapes, f"model:{table}")
    assert table in catalogue["tables"], f"{table} is not in the migrated database"
    columns = catalogue["tables"][table]
    declared = {field["column"]: field for field in shape["fields"]}
    assert sorted(declared) == sorted(columns), sorted(set(declared) ^ set(columns))
    for column, (db_type, not_null, default) in columns.items():
        field = declared[column]
        assert _normal_type(field["db_type"]) == db_type, (column, field["db_type"], db_type)
        assert field["null"] == (not not_null), f"{column}: null is {field['null']}"
        assert _same_default(default, field["default"]), (column, default, field["default"])
    assert shape["pk"] == catalogue["keys"][table], (shape["pk"], catalogue["keys"][table])


def test_d03_the_models_name_no_foreign_key(shapes):
    relations = [
        f"{table}.{field['column']}"
        for table in TABLES
        for field in _value(shapes, f"model:{table}")["fields"]
        if field["relation"]
    ]
    assert relations == [], relations


# --- the round trip, one per table kind, against the real database ----------------------------


@pytest.mark.parametrize("key", sorted(EXPECTED_ROUNDTRIP))
def test_r01_the_scoped_read_and_write_round_trip_on_the_real_database(key, roundtrip):
    assert _value(roundtrip, key) == EXPECTED_ROUNDTRIP[key]


def test_r02_an_audit_row_written_in_scope_is_given_an_identity(roundtrip):
    value = _value(roundtrip, "audit:create_p1")
    assert isinstance(value, int), value


def test_r03_a_refused_write_leaves_no_row(database, roundtrip):
    import psycopg

    with psycopg.connect(
        host="127.0.0.1",
        port=database["port"],
        user="postgres",
        password=database["password"],
        dbname=DATABASE,
    ) as conn:
        refused = conn.execute(
            "SELECT (SELECT count(*) FROM membership WHERE company_id = 'acme' AND id = 'm9'), "
            "(SELECT count(*) FROM chat_message WHERE company_id IN ('acme', 'other') "
            "AND id IN ('msg8', 'msg9'))"
        ).fetchone()
    assert refused == (0, 0), refused
    assert _value(roundtrip, "membership:create_p2") == {"raised": "OutOfScope"}
