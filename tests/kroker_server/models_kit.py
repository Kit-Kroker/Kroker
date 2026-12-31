"""027 T405: the control store's tables, as docs/data-model/control.sql states them.

Shared by test_scoping.py and test_models_match_ddl.py. A helper, not a test module: nothing here is
collected. The app of each table and the scoping kind are the contract's (T405 contract.md); the
tables, columns and primary keys are read from the DDL, so a column the DDL adds is a difference.
The Django-touching work runs in a child interpreter (control_probes.py), so no test process holds
a Django configuration of its own.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
HERE = Path(__file__).resolve().parent
DDL = REPO / "docs" / "data-model" / "control.sql"
DSN_VARIABLE = "KROKER_CONTROL_DSN"

APPS: dict[str, tuple[str, ...]] = {
    "identity": (
        "company",
        "person",
        "membership",
        "invite",
        "pat",
        "person_preference",
        "bootstrap_link",
        "sign_in_session",
        "sign_in_request",
    ),
    "projects": ("project", "project_repository"),
    "decisions": ("deciders",),
    "chat": ("chat_thread", "chat_participant", "chat_message", "chat_card"),
    "factory": (
        "definition",
        "definition_version",
        "definition_draft",
        "live_pointer",
        "proposal",
        "model_source",
        "model_routing",
        "budget",
    ),
    "automations": ("automation",),
    "connections": ("connection", "binding", "secret_ref"),
    "agent_access": (
        "agent_access_grant",
        "agent_connection",
        "quota_setting",
        "brain_space_setting",
    ),
    "capabilities": ("licence",),
    "audit": ("audit_entry",),
    "events": ("event_hint",),
    "ingest": ("data_plane_heartbeat",),
}
# The one table that is not an app's: kroker_server.db (IdempotencyKey).
DB_TABLE = "idempotency_key"
# Installed apps: kroker_server.db, then the twelve kroker_server.apps.<app> packages; labels are
# the last part of each name.
INSTALLED_LABELS = ("db", *APPS)

THREAD_TABLES = frozenset({"chat_participant", "chat_message", "chat_card"})
BUDGET_TABLE = "budget"
PROJECT_TABLE = "project"
NULLABLE_PROJECT_TABLES = frozenset({"audit_entry"})


def app_of(table: str) -> str:
    """The app label of a table; the db package for idempotency_key."""
    if table == DB_TABLE:
        return "db"
    for app, tables in APPS.items():
        if table in tables:
            return app
    raise KeyError(table)


def module_of(table: str) -> str:
    """The dotted path of the module that holds a table's model."""
    if table == DB_TABLE:
        return "kroker_server.db.models"
    return f"kroker_server.apps.{app_of(table)}.models"


def class_of(table: str) -> str:
    """The model's class name: the table's name in CamelCase."""
    return "".join(part.capitalize() for part in table.split("_"))


def _names(code: str) -> list[str]:
    """The column names inside the first parenthesis of a key line, quotes removed."""
    inside = re.search(r"\(([^()]*)\)", code)
    assert inside, code
    return [part.strip().strip('"') for part in inside.group(1).split(",")]


def ddl_tables() -> dict[str, dict[str, list[str]]]:
    """Every CREATE TABLE of the DDL: its columns in order, and its primary key in order."""
    tables: dict[str, dict[str, list[str]]] = {}
    current: str | None = None
    for raw in DDL.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if current is None:
            opened = re.fullmatch(r"CREATE TABLE (\w+) \(", line)
            if opened:
                current = opened.group(1)
                tables[current] = {"columns": [], "pk": []}
            continue
        if line.startswith(");"):
            current = None
            continue
        code = line.split("--", 1)[0].strip().rstrip(",").strip()
        if not code:
            continue
        if code.startswith("PRIMARY KEY"):
            tables[current]["pk"] = _names(code)
        elif code.startswith(("FOREIGN KEY", "UNIQUE", "CHECK", "CONSTRAINT")):
            continue
        else:
            tables[current]["columns"].append(code.split()[0].strip('"'))
    return tables


TABLES: dict[str, dict[str, list[str]]] = ddl_tables()


def kind_of(table: str) -> str:
    """The scoping kind of a table, by T405's rules: company, project, project-id, budget, thread
    child or nullable-project."""
    if table == PROJECT_TABLE:
        return "project"
    if table == BUDGET_TABLE:
        return "budget"
    if table in THREAD_TABLES:
        return "thread"
    if "project" in TABLES[table]["columns"]:
        return "nullable" if table in NULLABLE_PROJECT_TABLES else "project"
    return "company"


def child(probe: str, env: dict[str, str] | None = None, module: str = "control_probes") -> dict:
    """Run <module>.<probe>() (control_probes by default) in a child interpreter; return its JSON.

    A child that exits non-zero or prints nothing returns {"crash": <its stderr tail>}, so the test
    that reads it fails with the reason rather than with a KeyError.
    """
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", DSN_VARIABLE, "KROKER_PROFILE"))
    }
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE)])
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_server.settings.dev"
    environment.update(env or {})
    done = subprocess.run(
        [sys.executable, "-c", f"import {module}; {module}.{probe}()"],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])
