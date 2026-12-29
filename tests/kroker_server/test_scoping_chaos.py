"""027 T405 (stage BE-4): the scoped managers under chaos - every path that could leave a scope.

Contract: .workspace/tmp/be4/t405/contract.md. The adversarial paths: the manager refuses every
unscoped call, every base or default manager route, and every raw or extra route; a scoped
queryset stays limited after each further call (filter, exclude, Q or-ing, union, intersection,
difference, values, aggregate, count, exists, pickle, copy, _clone, extra); a queryset combined
with a wider or another company's scope never returns the other rows; a write cannot re-home a
row (update of company_id or project), cannot delete outside the scope, and cannot smuggle a row in
with bulk_create, get_or_create, update_or_create or create_in.

The static rows run in a child interpreter whose DSN it never connects to: they compile, refuse or
validate, and execute no SQL. The docker rows run the same child against a real Postgres migrated by
kroker_migrate and seeded with a second company that reuses the project id p1, so a filter on the
project alone, or on the company alone, is caught. Each write runs inside a transaction that is
rolled back after its state is read, so the rows do not leak state into each other.

Every group runs a control first that must pass, so a row cannot be green while the package is
missing (the child then crashes and the rows fail with its reason).
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
STATIC_DSN = "postgresql://probe@127.0.0.1:5432/kroker_control"
PG_IMAGE = "postgres:16.16"
DATABASE = "t405_scoping_chaos"
DATA_DATABASE = "t405_scoping_chaos_data"
ALLOWED_REFUSALS = {
    "OutOfScope",
    "UnscopedQuery",
    "ValueError",
    "TypeError",
    "FieldError",
    "NotSupportedError",
    "NotImplementedError",
}

SEED = [
    "INSERT INTO company (company_id, id, name) "
    "VALUES ('acme', 'acme', 'Acme'), ('other', 'other', 'Other')",
    "INSERT INTO person (company_id, id, oidc_subject, email, display_name) VALUES "
    "('acme', 'u1', 'sub-u1', 'u1@acme.test', 'U1'), "
    "('acme', 'u2', 'sub-u2', 'u2@acme.test', 'U2'), "
    "('other', 'ux', 'sub-ux', 'ux@other.test', 'UX')",
    "INSERT INTO project (company_id, id, name) "
    "VALUES ('acme', 'p1', 'P1'), ('acme', 'p2', 'P2'), ('other', 'p1', 'OP1')",
    "INSERT INTO membership (company_id, id, person, project, role) VALUES "
    "('acme', 'm1', 'u1', 'p1', 'Viewer'), ('acme', 'm2', 'u1', 'p2', 'Owner'), "
    "('other', 'x1', 'ux', 'p1', 'Viewer')",
    "INSERT INTO chat_thread (company_id, id, project, visibility, title) VALUES "
    "('acme', 't1', 'p1', 'team', 'T1'), ('acme', 't2', 'p2', 'team', 'T2'), "
    "('other', 'tx', 'p1', 'team', 'TX')",
    "INSERT INTO chat_message (company_id, id, thread, kind, principal, channel, created_at, text) "
    "VALUES ('acme', 'msg1', 't1', 'user', 'u1', 'web', now(), 'hi'), "
    "('acme', 'msg2', 't2', 'user', 'u1', 'web', now(), 'hidden'), "
    "('other', 'mx', 'tx', 'user', 'ux', 'web', now(), 'other-co')",
    "INSERT INTO audit_entry "
    "(company_id, principal, principal_kind, channel, action, object, at, project) VALUES "
    "('acme', 'u1', 'person', 'web', 'p1-action', 'x', now(), 'p1'), "
    "('acme', 'u1', 'person', 'web', 'p2-action', 'x', now(), 'p2'), "
    "('acme', 'u1', 'person', 'web', 'null-action', 'x', now(), NULL), "
    "('other', 'ux', 'person', 'web', 'other-p1-action', 'x', now(), 'p1')",
    "INSERT INTO budget (company_id, scope, project, month, cap) VALUES "
    "('acme', 'company', '', '2026-01-01', 100), ('acme', 'project', 'p1', '2026-01-01', 10), "
    "('acme', 'project', 'p2', '2026-01-01', 20), ('other', 'company', '', '2026-01-01', 999)",
]

# The baseline the write rows compare against: what the seed holds, before any write.
BASE_MEMBERS = [
    ["acme", "m1", "u1", "p1", "Viewer"],
    ["acme", "m2", "u1", "p2", "Owner"],
    ["other", "x1", "ux", "p1", "Viewer"],
]
BASE_MESSAGES = [["acme", "msg1", "t1"], ["acme", "msg2", "t2"], ["other", "mx", "tx"]]

# The read cases: the model, the scope, the (company_id, key) pairs it may return, and the rows of
# the other company or of another project that it must not.
CASES: dict[str, dict[str, Any]] = {
    "membership": {
        "expected": [["acme", "m1"]],
        "leaks": [["acme", "m2"], ["other", "x1"]],
    },
    "project": {"expected": [["acme", "p1"]], "leaks": [["acme", "p2"], ["other", "p1"]]},
    "chat_thread": {"expected": [["acme", "t1"]], "leaks": [["acme", "t2"], ["other", "tx"]]},
    "chat_message": {"expected": [["acme", "msg1"]], "leaks": [["acme", "msg2"], ["other", "mx"]]},
    "budget": {
        "expected": [["acme", ""], ["acme", "p1"]],
        "leaks": [["acme", "p2"], ["other", ""]],
    },
    "audit": {
        "expected": [["acme", "p1-action"]],
        "leaks": [
            ["acme", "p2-action"],
            ["acme", "null-action"],
            ["other", "other-p1-action"],
        ],
    },
}
KIND_CONTROLS = [
    ("membership", "ALL", [["acme", "m1"], ["acme", "m2"]]),
    ("membership", "OTHER", [["other", "x1"]]),
    ("membership", "EMPTY", []),
    ("person", "EMPTY", [["acme", "u1"], ["acme", "u2"]]),
    ("budget", "EMPTY", [["acme", ""]]),
    ("audit", "EMPTY", []),
    ("chat_message", "EMPTY", []),
]
# The static rows' models: each model's name, and the scope kind its table has.
STATIC_MODELS = {
    "company": "company",
    "person": "company",
    "membership": "project",
    "project": "project",
    "chat_thread": "project",
    "chat_message": "project",
    "budget": "project",
    "audit": "project",
}
MEMBERSHIP_WRITE_CALLS = ["create", "bulk_create", "get_or_create", "update_or_create", "update"]
UNSCOPED_CALLS = [
    "all", "filter", "get", "count", "exists", "first", "last", "none", "values", "values_list",
    "order_by", "aggregate", "iterator", "in_bulk", "get_queryset", "using", "extra", "distinct",
    "select_related", "raw", "union", "base_all", "default_all",
]  # fmt: skip

EQUAL_OPS = [
    "filter_nonnull", "exclude", "order_by", "reverse", "distinct", "all", "only", "values",
    "values_list", "annotate", "slice", "iterator", "using", "clone", "chain", "copy", "deepcopy",
    "pickle", "or_empty",
]  # fmt: skip
SUBSET_OPS = [
    "or_company_other",
    "or_other_scope",
    "union_other_scope",
    "union_all_other_scope",
    "intersection_other",
    "difference_other",
    "union_wider_scope",
    "or_wider_scope",
]
SINGLE_OPS = ["first", "last"]
SCALAR_OPS = ["count", "exists", "aggregate"]
# extra() takes raw SQL into the WHERE clause: refused like raw(), so no row may come back at all.
REFUSED_OPS = ["extra_same", "extra_or_true", "extra_company"]


def _read_ops(case: str) -> list[str]:
    leaks = len(CASES[case]["leaks"])
    return [
        *EQUAL_OPS,
        *SUBSET_OPS,
        *SINGLE_OPS,
        *SCALAR_OPS,
        *REFUSED_OPS,
        *(f"or_leak{i}" for i in range(leaks)),
        *(f"get_leak{i}" for i in range(leaks)),
    ]


READ_ROWS = [(case, op) for case in CASES for op in _read_ops(case)]


# --- the child interpreter ---------------------------------------------------------------------

PROBE = r"""
import copy
import json
import pickle
import sys
from datetime import datetime, timezone

import django

django.setup()

from django.db import connection, transaction
from django.db.models import Count, Q, QuerySet

from kroker_server.apps.audit.models import AuditEntry
from kroker_server.apps.chat.models import ChatMessage, ChatThread
from kroker_server.apps.factory.models import Budget
from kroker_server.apps.identity.models import Company, Membership, Person
from kroker_server.apps.projects.models import Project
from kroker_server.db.scoping import Scope

MODE = sys.argv[1]
PAYLOAD = json.loads(sys.argv[2])
RESULTS = {}

A = Scope(company_id="acme", projects=frozenset({"p1"}))
ALL = Scope(company_id="acme", projects=frozenset({"p1", "p2"}))
OTHER = Scope(company_id="other", projects=frozenset({"p1"}))
EMPTY = Scope(company_id="acme", projects=frozenset())
SCOPES = {"A": A, "ALL": ALL, "OTHER": OTHER, "EMPTY": EMPTY}
MODELS = {
    "company": Company, "person": Person, "membership": Membership, "project": Project,
    "chat_thread": ChatThread, "chat_message": ChatMessage, "budget": Budget, "audit": AuditEntry,
}  # fmt: skip
KEYS = {
    "company": ["company_id", "id"], "person": ["company_id", "id"],
    "membership": ["company_id", "id"], "project": ["company_id", "id"],
    "chat_thread": ["company_id", "id"], "chat_message": ["company_id", "id"],
    "budget": ["company_id", "project"], "audit": ["company_id", "action"],
}  # fmt: skip


class Rollback(Exception):
    pass


MEM = Membership.objects
MSG = ChatMessage.objects


def member(company, id, project, role="Viewer", person="u1"):
    return {"company_id": company, "id": id, "person": person, "project": project, "role": role}


def message(company, id, thread):
    now = datetime.now(timezone.utc)
    return {"company_id": company, "id": id, "thread": thread, "kind": "user",
            "principal": "u1", "channel": "web", "created_at": now, "text": "z"}  # fmt: skip


def compiled(queryset):
    return [str(p) for p in queryset.query.sql_with_params()[1]]


def relations(model):
    return [f.name for f in model._meta.get_fields() if f.is_relation]


def shape(value, keys):
    if isinstance(value, QuerySet):
        return sorted(list(row) for row in value.values_list(*keys))
    if value is None or isinstance(value, (bool, int, str, dict)):
        return value
    if hasattr(value, "_meta"):
        return [getattr(value, key) for key in keys]
    return sorted([getattr(item, key) for key in keys] for item in value)


def record(name, fn):
    # A plain value, or the type of what came back when it is a queryset or an instance: those
    # must not be evaluated here, since an unscoped one would run unscoped SQL.
    try:
        value = fn()
    except BaseException as error:
        RESULTS[name] = {"raised": type(error).__name__, "message": str(error)[:200]}
        return
    if isinstance(value, QuerySet) or hasattr(value, "_meta"):
        RESULTS[name] = {"returned": type(value).__name__}
    else:
        RESULTS[name] = {"value": value}


def record_rows(name, fn, keys):
    # The (company_id, key) pairs a queryset returns, or the instance or pairs of the call.
    try:
        RESULTS[name] = {"value": shape(fn(), keys)}
    except BaseException as error:
        RESULTS[name] = {"raised": type(error).__name__, "message": str(error)[:200]}


def static_checks():
    for name, model in MODELS.items():
        keys = KEYS[name]
        calls = {
            "all": lambda m=model: m.objects.all(),
            "filter": lambda m=model: m.objects.filter(),
            "get": lambda m=model: m.objects.get(),
            "count": lambda m=model: m.objects.count(),
            "exists": lambda m=model: m.objects.exists(),
            "first": lambda m=model: m.objects.first(),
            "last": lambda m=model: m.objects.last(),
            "none": lambda m=model: m.objects.none(),
            "values": lambda m=model: m.objects.values(),
            "values_list": lambda m=model: m.objects.values_list(),
            "order_by": lambda m=model, k=keys: m.objects.order_by(k[1]),
            "aggregate": lambda m=model, k=keys: m.objects.aggregate(n=Count(k[1])),
            "iterator": lambda m=model: m.objects.iterator(),
            "in_bulk": lambda m=model: m.objects.in_bulk(),
            "get_queryset": lambda m=model: m.objects.get_queryset(),
            "using": lambda m=model: m.objects.using("default"),
            "extra": lambda m=model: m.objects.extra(where=["1=1"]),
            "distinct": lambda m=model: m.objects.distinct(),
            "select_related": lambda m=model: m.objects.select_related(),
            "raw": lambda m=model: m.objects.raw("select 1"),
            "union": lambda m=model: m.objects.union(m.objects.all()),
            "base_all": lambda m=model: m._base_manager.all(),
            "default_all": lambda m=model: m._default_manager.all(),
        }
        for call, fn in calls.items():
            record(f"unscoped:{name}:{call}", fn)
        record(f"relations:{name}", lambda m=model: relations(m))
        record(f"sql:{name}", lambda m=model: compiled(m.objects.scoped(A)))
    membership_calls = {
        "create": lambda: MEM.create(**member("acme", "m9", "p1")),
        "bulk_create": lambda: MEM.bulk_create([member("acme", "m9", "p1")]),
        "get_or_create": lambda: MEM.get_or_create(company_id="acme", id="m1", defaults={}),
        "update_or_create": lambda: MEM.update_or_create(company_id="acme", id="m1", defaults={}),
        "update": lambda: MEM.update(role="Owner"),
    }
    for call, fn in membership_calls.items():
        record(f"unscoped:membership:{call}", fn)
    bad = {"str": "acme", "none": None, "tuple": ("acme", ["p1"]), "dict": {"company_id": "acme"}}
    for label, value in bad.items():
        record(f"scoped_bad:{label}", lambda v=value: Membership.objects.scoped(v))
    record("related:person_membership_set", lambda: Person.objects.scoped(A).membership_set)

    record("scope:empty_company", lambda: Scope(company_id="", projects=frozenset()))
    record("scope:none_company", lambda: Scope(company_id=None, projects=frozenset()))

    def frozen():
        scope = Scope(company_id="acme", projects=frozenset())
        scope.company_id = "other"
        return "mutated"

    record("scope:frozen", frozen)

    def round_trip():
        # Control: a Scope pickles through its __reduce__ and loads back equal.
        return pickle.loads(pickle.dumps(A)) == A

    class Hostile:
        # A reduce that calls Scope with an empty company: the load must validate it.
        def __reduce__(self):
            return (Scope, ("", frozenset()))

    def smuggled():
        return pickle.loads(pickle.dumps(Hostile()))

    record("scope:pickle_round_trip", round_trip)
    record("scope:pickle_empty_company", smuggled)
    record("sql_empty:membership", lambda: compiled(MEM.scoped(EMPTY)))
    record("create_in:other_company", lambda: MEM.create_in(A, **member("other", "x7", "p1")))
    record("create_in:out_project", lambda: MEM.create_in(A, **member("acme", "m9", "p2")))
    record("create_in:null_project", lambda: MEM.create_in(A, **member("acme", "m9", None)))
    record("create_in:empty_scope", lambda: MEM.create_in(EMPTY, **member("acme", "m9", "p1")))


def read_ops(name, case):
    model, keys = MODELS[name], KEYS[name]
    k1 = keys[1]
    scope = SCOPES["A"]
    expected, leaks = case["expected"], case["leaks"]

    def base():
        return model.objects.scoped(scope)

    def other():
        return model.objects.scoped(OTHER)

    def wider():
        return model.objects.scoped(ALL)

    def fld(pair):
        return dict(zip(keys, pair))

    ops = {
        "filter_nonnull": lambda: base().filter(**{k1 + "__isnull": False}),
        "exclude": lambda: base().exclude(**{k1: "zz"}),
        "order_by": lambda: base().order_by("-" + k1),
        "reverse": lambda: base().order_by(k1).reverse(),
        "distinct": lambda: base().distinct(),
        "all": lambda: base().all(),
        "only": lambda: base().only(*keys),
        "values": lambda: base().values(*keys),
        "values_list": lambda: base().values_list(*keys),
        "annotate": lambda: base().annotate(n=Count(k1)),
        "slice": lambda: base()[:50],
        "iterator": lambda: base().iterator(),
        "using": lambda: base().using("default"),
        "clone": lambda: base()._clone(),
        "chain": lambda: base()._chain(),
        "copy": lambda: copy.copy(base()),
        "deepcopy": lambda: copy.deepcopy(base()),
        # Loads only what this probe pickled a line earlier: no untrusted pickle is read.
        "pickle": lambda: pickle.loads(pickle.dumps(base())),
        "or_empty": lambda: base().filter(Q(**{k1 + "__isnull": False}) | Q()),
        "extra_same": lambda: base().extra(where=["1=1"]),
        "extra_or_true": lambda: base().extra(where=["1=1 OR 1=1"]),
        "or_company_other": lambda: base().filter(Q(company_id="other")),
        "or_other_scope": lambda: base() | other(),
        "union_other_scope": lambda: base().union(other()),
        "union_all_other_scope": lambda: base().union(other(), all=True),
        "intersection_other": lambda: base().intersection(other()),
        "difference_other": lambda: base().difference(other()),
        "union_wider_scope": lambda: base().union(wider()),
        "or_wider_scope": lambda: base() | wider(),
        "extra_company": lambda: base().extra(where=["company_id = 'other'"]),
        "first": lambda: base().first(),
        "last": lambda: base().last(),
        "count": lambda: base().count(),
        "exists": lambda: base().exists(),
        "aggregate": lambda: base().aggregate(n=Count(k1)),
    }
    for index, leak in enumerate(leaks):
        ops[f"or_leak{index}"] = lambda leak=leak: base().filter(
            Q(**fld(leak)) | Q(**fld(expected[0]))
        )
        ops[f"get_leak{index}"] = lambda leak=leak: base().get(**fld(leak))
    return ops


def live_reads(cases):
    for name, case in cases.items():
        keys = KEYS[name]
        for op, fn in read_ops(name, case).items():
            if op in ("count", "exists", "aggregate"):
                record(f"read:{name}:{op}", fn)
            else:
                record_rows(f"read:{name}:{op}", fn, keys)
    for name, scope, _ in PAYLOAD["kinds"]:
        record_rows(
            f"kind:{name}:{scope}",
            lambda m=MODELS[name], s=SCOPES[scope]: m.objects.scoped(s),
            KEYS[name],
        )


def snapshot():
    with connection.cursor() as cursor:
        cursor.execute("SELECT company_id, id, person, project, role FROM membership ORDER BY 1, 2")
        members = [list(row) for row in cursor.fetchall()]
        cursor.execute("SELECT company_id, id, thread FROM chat_message ORDER BY 1, 2")
        messages = [list(row) for row in cursor.fetchall()]
    return {"membership": members, "chat_message": messages}


def write(name, fn):
    outcome = {}
    try:
        with transaction.atomic():
            try:
                with transaction.atomic():
                    outcome["value"] = type(fn()).__name__
            except BaseException as error:
                outcome["raised"] = type(error).__name__
                outcome["message"] = str(error)[:200]
            outcome["state"] = snapshot()
            raise Rollback()
    except Rollback:
        pass
    RESULTS[name] = outcome


def live_writes():
    write("write:update_company", lambda: MEM.scoped(A).update(company_id="other"))
    write("write:update_project_out", lambda: MEM.scoped(A).update(project="p2"))
    write("write:update_role_in", lambda: MEM.scoped(A).update(role="Owner"))
    write("write:delete_scope", lambda: MEM.scoped(A).delete())
    write("write:delete_other_pk", lambda: MEM.scoped(A).filter(pk=("other", "x1")).delete())
    write(
        "write:update_other_pk",
        lambda: MEM.scoped(A).filter(pk=("other", "x1")).update(role="Owner"),
    )
    write("write:empty_delete", lambda: MEM.scoped(EMPTY).delete())
    write("write:empty_update", lambda: MEM.scoped(EMPTY).update(role="Owner"))
    write(
        "write:bulk_other",
        lambda: MEM.scoped(A).bulk_create([Membership(**member("other", "x9", "p1"))]),
    )
    write(
        "write:bulk_out_project",
        lambda: MEM.scoped(A).bulk_create([Membership(**member("acme", "m9", "p2"))]),
    )
    write(
        "write:get_or_create_other",
        lambda: MEM.scoped(A).get_or_create(
            company_id="other", id="x1", defaults={"person": "ux", "project": "p1", "role": "Owner"}
        ),
    )
    write(
        "write:update_or_create_other",
        lambda: MEM.scoped(A).update_or_create(
            company_id="other", id="x7", defaults={"person": "ux", "project": "p1", "role": "Owner"}
        ),
    )
    write("write:create_in_other", lambda: MEM.create_in(A, **member("other", "x7", "p1")))
    write(
        "write:create_in_collision",
        lambda: MEM.create_in(A, **member("acme", "m2", "p1", person="u2")),
    )
    write("write:create_in_out_project", lambda: MEM.create_in(A, **member("acme", "m9", "p2")))
    write("write:create_in_null_project", lambda: MEM.create_in(A, **member("acme", "m9", None)))
    write("write:create_in_empty", lambda: MEM.create_in(EMPTY, **member("acme", "m9", "p1")))
    write(
        "write:create_in_thread_other",
        lambda: MSG.create_in(A, **message("other", "msgz", "tx")),
    )
    write(
        "write:create_in_thread_out",
        lambda: MSG.create_in(A, **message("acme", "msgz", "t2")),
    )
    write(
        "write:create_in_thread_in",
        lambda: MSG.create_in(A, **message("acme", "msgz", "t1")),
    )
    write("write:create_in_in", lambda: MEM.create_in(A, **member("acme", "m3", "p1", person="u2")))


if __name__ == "__main__":
    if MODE == "static":
        static_checks()
    else:
        live_reads(PAYLOAD["cases"])
        live_writes()
    print(json.dumps(RESULTS, sort_keys=True, default=str))
"""


def child(mode: str, dsn: str, payload: dict | None = None) -> dict:
    """Run the probe in a child interpreter; its JSON, or {"crash": <stderr tail>} if it fails."""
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
        [sys.executable, "-c", PROBE, mode, json.dumps(payload or {})],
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


def _entry(probe: dict, key: str) -> dict:
    if "crash" in probe:
        pytest.fail(f"the probe crashed:\n{probe['crash']}", pytrace=False)
    if key not in probe:
        pytest.fail(f"the probe reported nothing for {key!r}", pytrace=False)
    return probe[key]


@pytest.fixture(scope="module")
def static_probe() -> dict:
    return child("static", STATIC_DSN)


# --- the docker database -----------------------------------------------------------------------


def _docker(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        env={**os.environ, **(env or {})},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="module")
def scoping_database() -> Iterator[dict[str, Any]]:
    """One Postgres container, migrated by kroker_migrate; the control database's connection."""
    if shutil.which("docker") is None:
        pytest.skip("docker not on PATH")
    name = f"kroker-test-t405-scope-{os.getpid()}"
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
        for _ in range(120):
            if _docker(*ready).returncode == 0:
                break
            time.sleep(0.5)
        else:
            pytest.fail("postgres never became ready", pytrace=False)
        superuser = f"postgresql://postgres:{password}@127.0.0.1:{port}/postgres?connect_timeout=5"
        environment = {
            **{k: v for k, v in os.environ.items() if not k.startswith("KROKER_")},
            "KROKER_MIGRATE_DSN": superuser,
            "KROKER_CONTROL_DB": DATABASE,
            "KROKER_DATA_DB": DATA_DATABASE,
            "PYTHONPATH": str(SRC),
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
def seeded(scoping_database) -> None:
    import psycopg

    with psycopg.connect(
        host="127.0.0.1",
        port=scoping_database["port"],
        user="postgres",
        password=scoping_database["password"],
        dbname=DATABASE,
        autocommit=True,
    ) as conn:
        for statement in SEED:
            conn.execute(statement)


@pytest.fixture(scope="module")
def live(scoping_database, seeded) -> dict:
    return child(
        "live",
        scoping_database["dsn"],
        {"cases": CASES, "kinds": KIND_CONTROLS},
    )


# --- static: unscoped paths, scope validation, SQL, create_in refusals (no database) -----------


@pytest.mark.parametrize(
    ("model", "call"),
    [(m, c) for m in STATIC_MODELS for c in UNSCOPED_CALLS]
    + [("membership", c) for c in MEMBERSHIP_WRITE_CALLS],
)
def test_u01_an_unscoped_call_on_the_manager_refuses_before_any_query(model, call, static_probe):
    entry = _entry(static_probe, f"unscoped:{model}:{call}")
    assert entry.get("raised") == "UnscopedQuery", entry


@pytest.mark.parametrize("model", list(STATIC_MODELS))
def test_u02_the_relations_of_every_model_are_none(model, static_probe):
    """No ForeignKey and no reverse accessor: nothing to walk from one scope into another."""
    assert _entry(static_probe, f"relations:{model}").get("value") == [], model


def test_u03_a_scoped_person_has_no_membership_set_to_walk_to(static_probe):
    entry = _entry(static_probe, "related:person_membership_set")
    assert entry.get("raised") == "AttributeError", entry


@pytest.mark.parametrize("label", ["str", "none", "tuple", "dict"])
def test_u04_scoped_refuses_anything_that_is_not_a_scope(label, static_probe):
    entry = _entry(static_probe, f"scoped_bad:{label}")
    assert entry.get("raised") in {"TypeError", "ValueError", "AttributeError"}, entry
    assert "returned" not in entry, entry


def test_v01_a_scope_with_an_empty_company_is_a_value_error(static_probe):
    assert _entry(static_probe, "scope:empty_company").get("raised") == "ValueError"


def test_v02_a_scope_with_no_company_is_refused(static_probe):
    entry = _entry(static_probe, "scope:none_company")
    assert entry.get("raised") in {"ValueError", "TypeError"}, entry


def test_v03_a_scope_is_frozen(static_probe):
    entry = _entry(static_probe, "scope:frozen")
    assert entry.get("raised") in {"FrozenInstanceError", "AttributeError"}, entry


def test_v04_a_pickled_scope_with_an_empty_company_is_refused_at_load(static_probe):
    """A pickle bypasses __init__; loading one with an empty company must still be refused."""
    control = _entry(static_probe, "scope:pickle_round_trip")
    assert control.get("value") is True, control  # the Scope reduce loads back equal
    entry = _entry(static_probe, "scope:pickle_empty_company")
    assert entry.get("raised") == "ValueError", entry


@pytest.mark.parametrize("model", list(STATIC_MODELS))
def test_v05_the_compiled_query_carries_the_scope_it_was_given(model, static_probe):
    params = _entry(static_probe, f"sql:{model}").get("value")
    assert params is not None, _entry(static_probe, f"sql:{model}")
    assert "acme" in params, (model, params)
    if STATIC_MODELS[model] == "project":
        assert "p1" in params, (model, params)
        assert "p2" not in params, (model, params)
        assert "other" not in params, (model, params)
    else:
        assert "p1" not in params, (model, params)


def test_v06_an_empty_project_list_compiles_to_no_project_at_all(static_probe):
    entry = _entry(static_probe, "sql_empty:membership")
    if "raised" in entry:
        assert entry["raised"] == "EmptyResultSet", entry
    else:
        assert "p1" not in entry["value"], entry


@pytest.mark.parametrize(
    "case",
    ["other_company", "out_project", "null_project", "empty_scope"],
)
def test_v07_create_in_refuses_a_smuggled_company_or_project_before_it_writes(case, static_probe):
    entry = _entry(static_probe, f"create_in:{case}")
    assert entry.get("raised") == "OutOfScope", entry


# --- docker: the scope against a real database, reads --------------------------------------------


def _classify(case: str, op: str, entry: dict) -> None:
    expected = sorted(CASES[case]["expected"])
    if op in REFUSED_OPS:
        assert entry.get("raised") == "UnscopedQuery", (op, entry)
        assert "value" not in entry, (op, entry)
        return
    if op.startswith("get_leak"):
        assert entry.get("raised") == "DoesNotExist", (op, entry)
        return
    if op in SUBSET_OPS or op.startswith("or_leak"):
        if "raised" in entry:
            assert entry["raised"] in ALLOWED_REFUSALS, (op, entry)
            return
        assert all(pair in expected for pair in entry["value"]), (op, entry["value"], expected)
        return
    if op in SINGLE_OPS:
        assert "value" in entry, (op, entry)
        assert entry["value"] is None or entry["value"] in expected, (op, entry["value"], expected)
        return
    assert "value" in entry, (op, entry)
    value = entry["value"]
    if op == "count":
        assert value == len(expected), (value, expected)
    elif op == "exists":
        assert value == bool(expected), (value, expected)
    elif op == "aggregate":
        assert value == {"n": len(expected)}, (value, expected)
    else:
        assert value == expected, (op, value, expected)


@pytest.mark.docker
@pytest.mark.parametrize(("case", "op"), READ_ROWS)
def test_r01_a_scoped_read_returns_only_its_scope_under_every_path(case, op, live):
    entry = _entry(live, f"read:{case}:{op}")
    _classify(case, op, entry)


@pytest.mark.docker
@pytest.mark.parametrize(("model", "scope", "expected"), KIND_CONTROLS)
def test_r02_each_table_kind_is_limited_by_the_scope_its_kind_names(model, scope, expected, live):
    entry = _entry(live, f"kind:{model}:{scope}")
    assert entry.get("value") == sorted(expected), entry


# --- docker: writes, each rolled back after its state is read -------------------------------------


def _state(live: dict, key: str) -> dict:
    entry = _entry(live, key)
    assert "state" in entry, (key, entry)
    return entry["state"]


@pytest.mark.docker
def test_w01_an_update_cannot_move_rows_to_another_company(live):
    assert _state(live, "write:update_company")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w02_an_update_cannot_move_rows_to_a_project_outside_the_scope(live):
    assert _state(live, "write:update_project_out")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w03_an_in_scope_update_changes_only_the_scoped_row(live):
    """The control: the update reaches m1, and not the other company's p1 row (x1)."""
    expected = [
        ["acme", "m1", "u1", "p1", "Owner"],
        ["acme", "m2", "u1", "p2", "Owner"],
        ["other", "x1", "ux", "p1", "Viewer"],
    ]
    assert _state(live, "write:update_role_in")["membership"] == expected


@pytest.mark.docker
def test_w04_a_delete_removes_the_scoped_row_and_no_other(live):
    expected = [row for row in BASE_MEMBERS if row[1] != "m1"]
    assert _state(live, "write:delete_scope")["membership"] == expected


@pytest.mark.docker
def test_w05_a_delete_by_a_composite_pk_of_another_company_removes_nothing(live):
    assert _state(live, "write:delete_other_pk")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w06_an_update_by_a_composite_pk_of_another_company_changes_nothing(live):
    assert _state(live, "write:update_other_pk")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w07_a_delete_on_an_empty_scope_removes_nothing(live):
    assert _state(live, "write:empty_delete")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w08_an_update_on_an_empty_scope_changes_nothing(live):
    assert _state(live, "write:empty_update")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w09_bulk_create_cannot_write_another_companys_row(live):
    assert _state(live, "write:bulk_other")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w10_bulk_create_cannot_write_a_row_in_a_project_outside_the_scope(live):
    assert _state(live, "write:bulk_out_project")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w11_get_or_create_does_not_hand_back_another_companys_row(live):
    entry = _entry(live, "write:get_or_create_other")
    assert entry.get("value") != ["other", "x1"], entry
    assert entry["state"]["membership"] == BASE_MEMBERS, entry


@pytest.mark.docker
def test_w12_update_or_create_cannot_create_another_companys_row(live):
    assert _state(live, "write:update_or_create_other")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w13_create_in_refuses_another_company_and_writes_nothing(live):
    entry = _entry(live, "write:create_in_other")
    assert entry.get("raised") == "OutOfScope", entry
    assert entry["state"]["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w14_create_in_on_an_existing_key_does_not_overwrite_the_row(live):
    """m2 is in project p2, out of the scope: the insert may fail, but must not rewrite m2."""
    assert _state(live, "write:create_in_collision")["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w15_create_in_refuses_a_project_outside_the_scope(live):
    entry = _entry(live, "write:create_in_out_project")
    assert entry.get("raised") == "OutOfScope", entry
    assert entry["state"]["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w16_create_in_refuses_a_null_project(live):
    entry = _entry(live, "write:create_in_null_project")
    assert entry.get("raised") == "OutOfScope", entry
    assert entry["state"]["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w17_create_in_on_an_empty_scope_is_refused(live):
    entry = _entry(live, "write:create_in_empty")
    assert entry.get("raised") == "OutOfScope", entry
    assert entry["state"]["membership"] == BASE_MEMBERS


@pytest.mark.docker
def test_w18_create_in_refuses_a_thread_of_another_company(live):
    entry = _entry(live, "write:create_in_thread_other")
    assert entry.get("raised") == "OutOfScope", entry
    assert not any(row[1] == "msgz" for row in entry["state"]["chat_message"]), entry


@pytest.mark.docker
def test_w19_create_in_refuses_a_thread_of_a_project_outside_the_scope(live):
    entry = _entry(live, "write:create_in_thread_out")
    assert entry.get("raised") == "OutOfScope", entry
    assert not any(row[1] == "msgz" for row in entry["state"]["chat_message"]), entry


@pytest.mark.docker
def test_w20_control_create_in_writes_a_thread_in_scope(live):
    entry = _entry(live, "write:create_in_thread_in")
    assert ["acme", "msgz", "t1"] in entry["state"]["chat_message"], entry


@pytest.mark.docker
def test_w21_control_create_in_writes_a_row_in_scope(live):
    entry = _entry(live, "write:create_in_in")
    assert ["acme", "m3", "u2", "p1", "Viewer"] in entry["state"]["membership"], entry


@pytest.mark.docker
def test_w22_the_seeded_baseline_is_what_the_writes_are_compared_with(live):
    """Guard: the snapshot is taken after the seed; a write that is refused leaves it as seeded."""
    assert _state(live, "write:create_in_out_project")["chat_message"] == BASE_MESSAGES
