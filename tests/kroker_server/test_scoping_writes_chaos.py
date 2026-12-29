"""027 T405 review blockers: the writes that bypass a scope, against a real database.

Two blockers in src/kroker_server/db/scoping.py, each with rows that must fail until fixed:

1. `scoped(scope).bulk_update(objs, fields)` and `abulk_update` must not touch a row outside the
   scope: another company's row named by its pk, another project's row, or a row re-homed to a
   project the scope does not hold. A refused call changes nothing, not even the rows in scope.
2. A constructed model instance must not reach the database around the manager: `delete()`,
   `adelete()`, `save()`, `asave()` and `refresh_from_db()` raise UnscopedQuery and change nothing.
   The docstring of scoping.py says instance save and delete are refused; these rows hold it to
   that.

The rows use the same Postgres as test_scoping_chaos.py (migrated by kroker_migrate, seeded with the
same rows and two more: a second acme-free project p3 for the re-homing row, and a second company
person for the unique (company, person, project) key). Every write runs inside a transaction that is
rolled back after its state is read. The async rows run through asgiref's async_to_sync, so their
queries run on the same connection as the rollback.

Each group runs a control first (an in-scope bulk update, or a scoped read) that must pass.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from test_scoping_chaos import BASE_MEMBERS, DATABASE, SEED, scoping_database  # noqa: F401

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
EXTRA_SEED = [
    "INSERT INTO project (company_id, id, name) VALUES ('acme', 'p3', 'P3')",
    "INSERT INTO person (company_id, id, oidc_subject, email, display_name) "
    "VALUES ('other', 'uy', 'sub-uy', 'uy@other.test', 'UY')",
]

PROBE = r"""
import json
import sys

import django

django.setup()

from asgiref.sync import async_to_sync
from django.db import connection, transaction

from kroker_server.apps.identity.models import Membership
from kroker_server.db.scoping import Scope

A = Scope(company_id="acme", projects=frozenset({"p1"}))
MEM = Membership.objects
RESULTS = {}


class Rollback(Exception):
    pass


def other_x1(role="Owner"):
    return Membership(company_id="other", id="x1", person="ux", project="p1", role=role)


def acme_m1(role="Owner", project="p1"):
    return Membership(company_id="acme", id="m1", person="u1", project=project, role=role)


def acme_m2(role="Viewer"):
    return Membership(company_id="acme", id="m2", person="u1", project="p2", role=role)


def describe(value):
    if hasattr(value, "_meta"):
        return [value.company_id, value.id, value.role]
    if isinstance(value, int):
        return value
    return type(value).__name__


def snapshot():
    with connection.cursor() as cursor:
        cursor.execute("SELECT company_id, id, person, project, role FROM membership ORDER BY 1, 2")
        return {"membership": [list(row) for row in cursor.fetchall()]}


def write(name, fn):
    # The op runs in a savepoint; the outer transaction is always rolled back after the read.
    outcome = {}
    try:
        with transaction.atomic():
            try:
                with transaction.atomic():
                    outcome["value"] = describe(fn())
            except BaseException as error:
                outcome["raised"] = type(error).__name__
                outcome["message"] = str(error)[:200]
            outcome["state"] = snapshot()
            raise Rollback()
    except Rollback:
        pass
    RESULTS[name] = outcome


def fetched_then_deleted():
    row = MEM.scoped(A).get(id="m1")
    return row.delete()


def refreshed_other():
    row = other_x1("Owner")
    row.refresh_from_db()
    return row


# 1. bulk updates through the scoped queryset
SC = MEM.scoped(A)


def abulk(objs, fields):
    return async_to_sync(SC.abulk_update)(objs, fields)


def member(company, id, person, project, role):
    return Membership(company_id=company, id=id, person=person, project=project, role=role)


write("bulk:control", lambda: SC.bulk_update([acme_m1("Owner")], ["role"]))
write("bulk:other_row", lambda: SC.bulk_update([other_x1("Owner")], ["role"]))
write("bulk:other_project_row", lambda: SC.bulk_update([acme_m2("Viewer")], ["role"]))
write("bulk:rehome_project", lambda: SC.bulk_update([acme_m1(project="p3")], ["project"]))
write("bulk:mixed", lambda: SC.bulk_update([acme_m1("Owner"), other_x1("Owner")], ["role"]))
write("abulk:other_row", lambda: abulk([other_x1("Owner")], ["role"]))
write("abulk:other_project_row", lambda: abulk([acme_m2("Viewer")], ["role"]))
write("abulk:rehome_project", lambda: abulk([acme_m1(project="p3")], ["project"]))

# 2. instance methods on a constructed instance, and a scoped read of the same row
write("inst:read_control", lambda: SC.get(id="m1"))
write("inst:delete_other", lambda: other_x1().delete())
write("inst:delete_out_project", lambda: acme_m2().delete())
write("inst:delete_fetched_in_scope", fetched_then_deleted)
write("inst:save_other_update", lambda: other_x1("Owner").save())
write("inst:save_other_new", lambda: member("other", "x9", "uy", "p1", "Viewer").save())
write("inst:save_out_project_new", lambda: member("acme", "m9", "u2", "p2", "Viewer").save())
write("inst:refresh_other", refreshed_other)
write("ainst:adelete_other", lambda: async_to_sync(other_x1().adelete)())
write("ainst:adelete_out_project", lambda: async_to_sync(acme_m2().adelete)())
write("ainst:asave_other_update", lambda: async_to_sync(other_x1("Owner").asave)())

print(json.dumps(RESULTS, sort_keys=True, default=str))
"""


def _probe(dsn: str) -> dict:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_CONTROL_DSN", "KROKER_PROFILE"))
    }
    environment.update(
        PYTHONPATH=str(SRC),
        DJANGO_SETTINGS_MODULE="kroker_server.settings.dev",
        KROKER_CONTROL_DSN=dsn,
    )
    done = subprocess.run(
        [sys.executable, "-c", PROBE],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:]}
    return json.loads(lines[-1])


@pytest.fixture(scope="module")
def writes_database(scoping_database) -> dict[str, Any]:  # noqa: F811 - the fixture, re-used
    import psycopg

    with psycopg.connect(
        host="127.0.0.1",
        port=scoping_database["port"],
        user="postgres",
        password=scoping_database["password"],
        dbname=DATABASE,
        autocommit=True,
    ) as conn:
        for statement in [*SEED, *EXTRA_SEED]:
            conn.execute(statement)
    return scoping_database


@pytest.fixture(scope="module")
def probe(writes_database) -> dict:
    return _probe(writes_database["dsn"])


def _entry(probe: dict, key: str) -> dict:
    if "crash" in probe:
        pytest.fail(f"the probe crashed:\n{probe['crash']}", pytrace=False)
    if key not in probe:
        pytest.fail(f"the probe reported nothing for {key!r}", pytrace=False)
    return probe[key]


REFUSALS = {"OutOfScope", "UnscopedQuery"}


# --- 1. bulk_update and abulk_update ------------------------------------------------------------


@pytest.mark.docker
def test_b00_control_an_in_scope_bulk_update_is_applied(probe):
    entry = _entry(probe, "bulk:control")
    assert entry.get("value") == 1, entry
    assert ["acme", "m1", "u1", "p1", "Owner"] in entry["state"]["membership"], entry


@pytest.mark.docker
@pytest.mark.parametrize(
    "key",
    [
        "bulk:other_row",
        "bulk:other_project_row",
        "bulk:rehome_project",
        "bulk:mixed",
        "abulk:other_row",
        "abulk:other_project_row",
        "abulk:rehome_project",
    ],
)
def test_b01_a_bulk_update_outside_the_scope_is_refused_and_changes_nothing(key, probe):
    entry = _entry(probe, key)
    assert entry.get("raised") in REFUSALS, entry
    assert entry["state"]["membership"] == BASE_MEMBERS, (key, entry["state"])


# --- 2. instance methods on a constructed instance -----------------------------------------------


@pytest.mark.docker
def test_i00_control_a_scoped_read_returns_the_row(probe):
    entry = _entry(probe, "inst:read_control")
    assert entry.get("value") == ["acme", "m1", "Viewer"], entry
    assert entry["state"]["membership"] == BASE_MEMBERS, entry


@pytest.mark.docker
@pytest.mark.parametrize(
    "key",
    [
        "inst:delete_other",
        "inst:delete_out_project",
        "inst:delete_fetched_in_scope",
        "inst:save_other_update",
        "inst:save_other_new",
        "inst:save_out_project_new",
        "ainst:adelete_other",
        "ainst:adelete_out_project",
        "ainst:asave_other_update",
    ],
)
def test_i01_an_instance_write_is_refused_and_changes_nothing(key, probe):
    entry = _entry(probe, key)
    assert entry.get("raised") == "UnscopedQuery", entry
    assert entry["state"]["membership"] == BASE_MEMBERS, (key, entry["state"])


@pytest.mark.docker
def test_i02_refresh_from_db_does_not_read_another_companys_row(probe):
    entry = _entry(probe, "inst:refresh_other")
    assert entry.get("raised") == "UnscopedQuery", entry
    assert "value" not in entry, entry
    assert entry["state"]["membership"] == BASE_MEMBERS, entry
