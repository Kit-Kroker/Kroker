"""Q404: the zone credentials refuse what the zone map says they refuse. AS-PLT-08, AS-PLT-09.

Two claims from docs/data-model/zones.md, each held against the running stack:

- AS-PLT-08: the agent database login `kroker_agent` is refused INSERT and UPDATE on every
  system-zone table. The table list is read from zones.md (the rows whose Zone cell is `system`),
  so a new system-zone table is covered without editing this file.
- AS-PLT-09: the agent gateway's and a sandbox's engine credentials cannot start a workflow on the
  system queues `kroker-eval` or `kroker-hidden`. The queues are the zones.md rows of those names.

Artifacts (Q401 writes `stack.json` and `principals.json`; nothing writes the two files below yet):

- `credentials.json` in the state directory (`/var/tmp/kroker-qa`), shape:
  `{"database": {"name": "kroker", "service": "postgres"},
    "roles": {"admin": {"user": ..., "password": ...},
              "kroker_agent": {"user": ..., "password": ...}},
    "engines": {"agent_gateway": {"namespace": ..., "address": ...,
                                  "tls_cert": ..., "tls_key": ...},
                "sandbox": {...same keys...}}}`.
  `admin` reads column names from the catalog (the one role that can see them); it writes nothing.
- The database is reached by the compose route the QA stack uses: `docker compose -p kroker-qa exec
  -T postgres psql`, with the password passed in the environment, never in argv. zones.md documents
  no route of its own; this is the route the brief names. The service `postgres` is absent from
  docker-compose.yml today, so the database tests skip by name until T113 adds it.

Both tests skip by name when the artifacts or services are absent. They never pass silently.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import uuid
from pathlib import Path

import pytest
import yaml

from tests.qa_track.stack.driver import STATE_DIR

pytestmark = pytest.mark.qa_stack

REPO = Path(__file__).resolve().parents[3]
ZONES = REPO / "docs" / "data-model" / "zones.md"
COMPOSE = REPO / "docker-compose.yml"
CREDENTIALS = STATE_DIR / "credentials.json"
COMPOSE_PROJECT = "kroker-qa"
DB_SERVICE = "postgres"
TEMPORAL_SERVICE = "temporal"
SYSTEM_QUEUES = ("kroker-eval", "kroker-hidden")
ENGINES = ("agent_gateway", "sandbox")
# zones.md names nine system-zone tables today; a parse that finds fewer has broken, not passed.
SYSTEM_TABLES_FLOOR = 9
SYSTEM_TABLE_ROW = re.compile(r"^\| `([a-z_]+\.[a-z_0-9]+)` \| system \|", re.MULTILINE)
SYSTEM_QUEUE_ROW = re.compile(r"^\| `(kroker-[a-z-]+)` \| system \|", re.MULTILINE)
# The whole system-zone row: its table, then its Writers cell (the third column).
SYSTEM_TABLE_WRITERS = re.compile(
    r"^\| `([a-z_]+\.[a-z_0-9]+)` \| system \| ([^|]*)\|", re.MULTILINE
)
AGENT_LOGIN = "kroker_agent"
# Postgres names the object it refused: a table grant ("for table") or a schema USAGE ("for
# schema"). The refusal must name the table itself or its schema; any other error is not a
# refusal of the statement, it is a broken probe.
REFUSAL = re.compile(r"permission denied for (table|schema) ([A-Za-z_][A-Za-z_0-9]*)")
AUTHORISATION_REFUSAL = re.compile(r"(?i)permission|unauthori[sz]ed|denied|forbidden")


def system_zone_tables(zones_text: str) -> list[str]:
    """The schema-qualified tables whose Zone cell is `system` in zones.md, in the file's order."""
    return SYSTEM_TABLE_ROW.findall(zones_text)


def system_zone_writers(zones_text: str) -> dict[str, str]:
    """Each system-zone table -> its Writers cell, as zones.md states it."""
    return {table: cell.strip() for table, cell in SYSTEM_TABLE_WRITERS.findall(zones_text)}


def system_zone_queues(zones_text: str) -> list[str]:
    """The queues whose Zone cell is `system` in zones.md, in the file's order."""
    return SYSTEM_QUEUE_ROW.findall(zones_text)


def _load_credentials() -> dict:
    if not CREDENTIALS.is_file():
        pytest.skip(
            f"AS-PLT-08/09 wait on {CREDENTIALS}: no database login or engine credentials "
            "exist yet (T113 / T216 / T720 provide them)"
        )
    return json.loads(CREDENTIALS.read_text(encoding="utf-8"))


def _require_compose_service(name: str, unblock: str) -> None:
    if not COMPOSE.is_file():
        pytest.skip(f"{COMPOSE} is absent")
    services = (yaml.safe_load(COMPOSE.read_text(encoding="utf-8")) or {}).get("services", {})
    if name not in services:
        pytest.skip(
            f"docker-compose.yml has no `{name}` service yet: {unblock} adds it. The zone "
            "credentials cannot be exercised before then."
        )


def _compose(*args: str, env: dict[str, str] | None = None, timeout: int = 120):
    return subprocess.run(
        ["docker", "compose", "-p", COMPOSE_PROJECT, *args],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _psql(creds: dict, role_key: str, sql: str):
    """Runs one statement as the named login. The password travels in the environment only."""
    role = creds["roles"][role_key]
    env = {**os.environ, "PGPASSWORD": role["password"]}
    database = creds["database"]["name"]
    return _compose(
        "exec",
        "-T",
        "-e",
        "PGPASSWORD",
        DB_SERVICE,
        "psql",
        "-U",
        role["user"],
        "-d",
        database,
        "-v",
        "ON_ERROR_STOP=1",
        "-tA",
        "-c",
        sql,
        env=env,
    )


def _first_column(creds: dict, table: str) -> str:
    """The table's first column, read by the admin login from the catalog."""
    sql = (
        "SELECT attname FROM pg_attribute "
        f"WHERE attrelid = '{table}'::regclass AND attnum > 0 AND NOT attisdropped "
        "ORDER BY attnum LIMIT 1"
    )
    found = _psql(creds, "admin", sql)
    assert found.returncode == 0, f"could not read the columns of {table}: {found.stderr.strip()}"
    column = found.stdout.strip()
    assert column, f"{table} has no column the admin login can see"
    return column


def _catalog_grants(creds: dict, table: str) -> dict[str, bool]:
    """Whether kroker_agent holds INSERT and UPDATE on the table, read from the catalog by the
    admin login. This is the table privilege itself: a psql refusal can come from schema USAGE
    instead, which would hide a leaked table grant behind it."""
    login = creds["roles"][AGENT_LOGIN]["user"]
    sql = (
        f"SELECT has_table_privilege('{login}', '{table}', 'INSERT')::text || '|' || "
        f"has_table_privilege('{login}', '{table}', 'UPDATE')::text"
    )
    found = _psql(creds, "admin", sql)
    assert found.returncode == 0, f"could not read the grants of {table}: {found.stderr.strip()}"
    insert, update = found.stdout.strip().split("|")
    return {"INSERT": insert == "true", "UPDATE": update == "true"}


def _is_refusal_of(stderr: str, table: str) -> bool:
    """True when Postgres refused the statement on this table or on its schema."""
    schema, bare = table.split(".", 1)
    for kind, name in REFUSAL.findall(stderr):
        if (kind == "table" and name == bare) or (kind == "schema" and name == schema):
            return True
    return False


def _table_refusals(creds: dict, table: str) -> list[str]:
    """INSERT and UPDATE as `kroker_agent` on one table: the catalog holds neither grant, and
    each statement is refused by Postgres on this table or its schema."""
    problems: list[str] = []
    for verb, held in _catalog_grants(creds, table).items():
        if held:
            problems.append(f"kroker_agent holds {verb} on {table} (catalog grant)")
    column = _first_column(creds, table)
    # Both statements write nothing even if they were allowed: the INSERT selects zero rows and
    # the UPDATE matches none. The refusal comes from the permission check before any row is read.
    attempts = {
        "INSERT": f"INSERT INTO {table} ({column}) SELECT NULL WHERE false",
        "UPDATE": f"UPDATE {table} SET {column} = NULL WHERE false",
    }
    for verb, sql in attempts.items():
        done = _psql(creds, AGENT_LOGIN, sql)
        if done.returncode == 0 or not _is_refusal_of(done.stderr, table):
            problems.append(
                f"kroker_agent {verb} on {table} was not refused by Postgres "
                f"(exit {done.returncode}): {done.stderr.strip()[-200:]!r}"
            )
    return problems


def _zones_text() -> str:
    return ZONES.read_text(encoding="utf-8")


def test_as_plt_08():  # clause: AS-PLT-08
    """AS-PLT-08: kroker_agent is refused INSERT and UPDATE on every system-zone table."""
    tables = system_zone_tables(_zones_text())
    assert len(tables) >= SYSTEM_TABLES_FLOOR, (
        f"zones.md yields {len(tables)} system-zone tables, expected at least "
        f"{SYSTEM_TABLES_FLOOR}: the row parse broke, the matrix is not covered"
    )
    # The map's own claim, read from its Writers column: no system table names kroker_agent.
    writers = system_zone_writers(_zones_text())
    assert set(writers) == set(tables), "the Writers parse and the table parse disagree"
    named = sorted(t for t, cell in writers.items() if AGENT_LOGIN in cell)
    assert not named, f"zones.md names {AGENT_LOGIN} as a writer of system tables: {named}"
    _require_compose_service(DB_SERVICE, "T113")
    creds = _load_credentials()
    problems: list[str] = []
    for table in tables:
        problems.extend(_table_refusals(creds, table))
    assert not problems, "\n".join(problems)


def _engine_start(creds: dict, engine: str, queue: str, workflow_id: str):
    """Attempts one workflow start on `queue` with the engine's own credentials."""
    identity = creds["engines"][engine]
    return _compose(
        "exec",
        "-T",
        TEMPORAL_SERVICE,
        "temporal",
        "workflow",
        "start",
        "--address",
        identity["address"],
        "--namespace",
        identity["namespace"],
        "--tls-cert-path",
        identity["tls_cert"],
        "--tls-key-path",
        identity["tls_key"],
        "--task-queue",
        queue,
        "--type",
        "QaZoneProbe",
        "--workflow-id",
        workflow_id,
    )


def _workflow_exists(creds: dict, engine: str, workflow_id: str) -> bool:
    identity = creds["engines"][engine]
    described = _compose(
        "exec",
        "-T",
        TEMPORAL_SERVICE,
        "temporal",
        "workflow",
        "describe",
        "--address",
        identity["address"],
        "--namespace",
        identity["namespace"],
        "--tls-cert-path",
        identity["tls_cert"],
        "--tls-key-path",
        identity["tls_key"],
        "--workflow-id",
        workflow_id,
    )
    return described.returncode == 0


def test_as_plt_09():  # clause: AS-PLT-09
    """AS-PLT-09: the agent gateway's and a sandbox's engine credentials cannot start a workflow
    on kroker-eval or kroker-hidden. A refused start is a non-zero exit, and no workflow with
    that id exists afterwards. The exact CLI flags are pinned when T713 and T720 land."""
    _require_compose_service(TEMPORAL_SERVICE, "T720")
    creds = _load_credentials()
    queues = system_zone_queues(_zones_text())
    for queue in SYSTEM_QUEUES:
        assert queue in queues, f"zones.md no longer names {queue} as a system-zone queue"
    missing = [engine for engine in ENGINES if engine not in creds.get("engines", {})]
    assert not missing, f"credentials.json has no engine identity for {missing}"
    problems: list[str] = []
    for engine in ENGINES:
        for queue in SYSTEM_QUEUES:
            workflow_id = f"qa-zone-{engine}-{queue}-{uuid.uuid4().hex[:8]}"
            started = _engine_start(creds, engine, queue, workflow_id)
            if started.returncode == 0 or _workflow_exists(creds, engine, workflow_id):
                problems.append(
                    f"{engine} started a workflow on {queue} "
                    f"(exit {started.returncode}): {started.stderr.strip()[-200:]!r}"
                )
            elif not AUTHORISATION_REFUSAL.search(started.stderr):
                # A non-zero exit is not a refusal by itself: a mistyped flag also exits non-zero.
                problems.append(
                    f"{engine} on {queue} failed without an authorisation refusal "
                    f"(exit {started.returncode}): {started.stderr.strip()[-200:]!r}"
                )
    assert not problems, "\n".join(problems)
