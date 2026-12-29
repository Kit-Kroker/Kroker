"""027 T405: the child-interpreter probes behind test_scoping.py and test_models_match_ddl.py.

Each function sets Django up from the environment, runs its checks, and prints one JSON object as
its last line. A check that raises is recorded as {"error": "<type>: <message>"} for that check, so
one missing module fails the rows that need it and no others.

The scoping probe captures SQL instead of executing it: the compiler records each statement and
raises a sentinel, so no connection is opened. transaction.atomic is replaced by a null context for
the same reason (a delete opens one). The round trip probe runs against the database named by
KROKER_CONTROL_DSN.
"""

from __future__ import annotations

import contextlib
import datetime
import decimal
import importlib
import json
from typing import Any

import models_kit

RESULTS: dict[str, Any] = {}


def _emit() -> None:
    print(json.dumps(RESULTS, sort_keys=True))


def _setup() -> None:
    import django

    django.setup()


def _record(name: str, check) -> None:
    try:
        RESULTS[name] = check()
    except BaseException as error:  # a failing check is a result, not a crash of the probe
        RESULTS[name] = {"error": f"{type(error).__name__}: {str(error)[:300]}"}


def _model(table: str):
    return getattr(importlib.import_module(models_kit.module_of(table)), models_kit.class_of(table))


def _scoping():
    return importlib.import_module("kroker_server.db.scoping")


# --- settings -----------------------------------------------------------------------------------


def settings() -> None:
    """The installed apps and DATABASES, as the settings module builds them from the environment."""
    from django.conf import settings as config

    RESULTS["installed"] = [str(name) for name in config.INSTALLED_APPS]
    RESULTS["databases"] = {
        alias: {key: str(value) for key, value in entry.items()}
        for alias, entry in config.DATABASES.items()
    }
    _emit()


# --- models: the shape each model declares, read without a database -----------------------------


def _render(expression) -> str:
    """A db_default as the DDL writes it: the literal, or the expression's class for the rest."""
    from django.db.models import Value

    if isinstance(expression, Value):
        value = expression.value
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (list, tuple)):
            return "{" + ",".join(str(item) for item in value) + "}"
        return str(value)
    return f"<{type(expression).__name__}>"


def _pk_columns(model) -> list[str]:
    pk = model._meta.pk
    names = getattr(pk, "fields", None) or [pk.name]
    columns = []
    for name in names:
        field = model._meta.get_field(name) if isinstance(name, str) else name
        columns.append(field.column)
    return columns


def _shape(table: str) -> dict[str, Any]:
    from django.db import connection
    from django.db.models import NOT_PROVIDED

    model = _model(table)
    meta = model._meta
    fields = []
    for field in meta.local_fields:
        if type(field).__name__ == "CompositePrimaryKey":
            continue
        default = None if field.db_default is NOT_PROVIDED else _render(field.db_default)
        fields.append(
            {
                "column": field.column,
                "attname": field.attname,
                "db_type": field.db_type(connection),
                "null": bool(field.null),
                "default": default,
                "relation": bool(field.is_relation),
            }
        )
    return {
        "module": model.__module__,
        "managed": meta.managed,
        "db_table": meta.db_table,
        "pk": _pk_columns(model),
        "fields": fields,
    }


def models() -> None:
    """Every table's model: its module, managed flag, table name, key and fields."""
    _setup()
    for table in models_kit.TABLES:
        _record(f"model:{table}", lambda table=table: _shape(table))
    _emit()


# --- scoping: what the managers produce, read from the SQL the compiler is asked to run ----------


class _Captured(Exception):
    """The sentinel a recording compiler raises once it has noted the statement."""


def _capture(run) -> list[dict[str, Any]]:
    """Run `run` with every statement recorded instead of executed; the statements, in order.

    A statement the compiler finds empty (EmptyResultSet) is recorded as {"empty": True}, and the
    fetch returns nothing, as Django's own would.
    """
    from unittest import mock

    from django.core.exceptions import EmptyResultSet
    from django.db import transaction
    from django.db.models.sql import compiler

    statements: list[dict[str, Any]] = []

    def record(self, *args, **kwargs):
        try:
            built = self.as_sql()
        except EmptyResultSet:
            statements.append({"empty": True})
            return iter([])
        for sql, params in built if isinstance(built, list) else [built]:
            statements.append({"sql": sql, "params": sorted(str(item) for item in params)})
        raise _Captured()

    patches = [
        mock.patch.object(compiler.SQLCompiler, "execute_sql", record),
        mock.patch.object(compiler.SQLInsertCompiler, "execute_sql", record),
        mock.patch.object(transaction, "atomic", lambda *a, **k: contextlib.nullcontext()),
    ]
    with contextlib.ExitStack() as stack:
        for patch in patches:
            stack.enter_context(patch)
        try:
            run()
        except _Captured:
            pass
    return statements


def _scope():
    return _scoping().Scope("acme", frozenset({"p1", "p2"}))


def _first(statements: list[dict[str, Any]]) -> dict[str, Any]:
    real = [item for item in statements if item.get("sql")]
    if not real:
        return {"sql": None, "params": []}
    return {"sql": real[0]["sql"], "params": real[0]["params"]}


def _outcome(run) -> str:
    """'returned', or the name of the exception the call raised."""
    try:
        run()
    except Exception as error:
        return type(error).__name__
    return "returned"


def _refused(run) -> dict[str, Any]:
    """The exception a call raised (None when it returned), and the statements it ran first."""
    outcome: dict[str, Any] = {"raised": None}

    def wrapped() -> None:
        try:
            run()
        except _Captured:
            raise
        except Exception as error:
            outcome["raised"] = type(error).__name__

    statements = _capture(wrapped)
    return {"raised": outcome["raised"], "statements": len(statements)}


def _scoped_statement(table: str, scope) -> dict[str, Any]:
    queryset = _model(table).objects.scoped(scope)
    return _first(_capture(lambda: list(queryset)))


def _compiled(table: str, scope) -> dict[str, Any]:
    """The scoped queryset compiled but not run: its SQL and parameters, or that it is empty."""
    from django.core.exceptions import EmptyResultSet
    from django.db import DEFAULT_DB_ALIAS

    queryset = _model(table).objects.scoped(scope)
    try:
        sql, params = queryset.query.get_compiler(DEFAULT_DB_ALIAS).as_sql()
    except EmptyResultSet:
        return {"empty": True}
    return {"empty": False, "sql": sql, "params": sorted(str(item) for item in params)}


UNSCOPED_CALLS = ("filter", "get", "count", "create", "exists", "update", "delete")


def _unscoped_call(name: str):
    """The default manager's call of that name on the project table, without a scope."""
    calls = {
        "filter": lambda: _model("project").objects.filter(id="p1"),
        "get": lambda: _model("project").objects.get(id="p1"),
        "count": lambda: _model("project").objects.count(),
        "create": lambda: _model("project").objects.create(company_id="acme", id="p9", name="n"),
        "exists": lambda: _model("project").objects.exists(),
        "update": lambda: _model("project").objects.update(name="x"),
        "delete": lambda: _model("project").objects.all().delete(),
    }
    return calls[name]


def _frozen(value) -> str:
    try:
        value.company_id = "other"
    except Exception as error:
        return type(error).__name__
    return "mutable"


def _is_frozen_dataclass() -> bool:
    import dataclasses

    scoping = _scoping()
    return dataclasses.is_dataclass(scoping.Scope) and scoping.Scope.__dataclass_params__.frozen


def _scoped_ops() -> None:
    """A scoped queryset stays limited after each further call: its statements carry the scope."""

    def base():
        return _model("membership").objects.scoped(_scope()).filter(role="x").order_by("id")

    _record("kept:count", lambda: _first(_capture(lambda: base().count())))
    _record("kept:exists", lambda: _first(_capture(lambda: base().exists())))
    _record("kept:values", lambda: _first(_capture(lambda: list(base().values("id")))))
    _record(
        "kept:update",
        lambda: _first(
            _capture(lambda: _model("membership").objects.scoped(_scope()).update(role="y"))
        ),
    )
    _record(
        "kept:delete",
        lambda: _first(_capture(lambda: _model("membership").objects.scoped(_scope()).delete())),
    )
    _record(
        "kept:budget_list",
        lambda: _first(_capture(lambda: list(_model("budget").objects.scoped(_scope())))),
    )


def _create_checks() -> None:
    """create_in: the company and the project of a row come from the scope, and refuse the rest."""
    month = datetime.date(2026, 1, 1)
    cap = decimal.Decimal("10")

    def writes(run) -> dict[str, Any]:
        return {"statements": [item for item in _capture(run) if item.get("sql")]}

    def membership(scope, **fields):
        return lambda: _model("membership").objects.create_in(scope, **fields)

    _record(
        "create_in:membership",
        lambda: writes(membership(_scope(), id="m1", person="u1", project="p1", role="Owner")),
    )
    _record(
        "create_in:person",
        lambda: writes(
            lambda: _model("person").objects.create_in(
                _scope(), id="u1", oidc_subject="sub-u1", email="u1@acme.test", display_name="U1"
            )
        ),
    )
    _record(
        "create_in:budget_company",
        lambda: writes(
            lambda: _model("budget").objects.create_in(
                _scope(), scope="company", project="", month=month, cap=cap
            )
        ),
    )
    _record(
        "create_in:outside_company",
        lambda: _refused(
            lambda: _model("person").objects.create_in(
                _scope(), company_id="other", id="u9", oidc_subject="s", email="e", display_name="n"
            )
        ),
    )
    _record(
        "create_in:outside_project",
        lambda: _refused(membership(_scope(), id="m9", person="u1", project="p9", role="Owner")),
    )
    _record(
        "create_in:empty_projects",
        lambda: _refused(
            membership(
                _scoping().Scope("acme", frozenset()),
                id="m8",
                person="u1",
                project="p1",
                role="Owner",
            )
        ),
    )
    _record(
        "create_in:budget_outside_project",
        lambda: _refused(
            lambda: _model("budget").objects.create_in(
                _scope(), scope="project", project="p9", month=month, cap=cap
            )
        ),
    )


def _scoping_checks() -> None:
    """Every check of the scoping probe, each recorded under its name; a missing module fails the
    checks that need it, with the reason, and no other."""
    _record("scope:empty_company", lambda: _outcome(lambda: _scoping().Scope("", frozenset())))
    _record("scope:frozen", lambda: _frozen(_scoping().Scope("acme", frozenset({"p1"}))))
    _record("scope:projects_frozenset", lambda: isinstance(_scope().projects, frozenset))
    _record("scope:is_frozen_dataclass", _is_frozen_dataclass)
    for name in UNSCOPED_CALLS:
        _record(f"unscoped:{name}", lambda name=name: _refused(_unscoped_call(name)))
    for table in models_kit.TABLES:
        _record(
            f"unscoped_all:{table}",
            lambda table=table: _outcome(lambda: _model(table).objects.all()),
        )
        _record(f"scoped:{table}", lambda table=table: _scoped_statement(table, _scope()))
        if models_kit.kind_of(table) != "company":
            _record(
                f"compiled_empty:{table}",
                lambda table=table: _compiled(table, _scoping().Scope("acme", frozenset())),
            )
    _scoped_ops()
    _create_checks()


def scoping() -> None:
    """The scoping probe: one recorded result per check."""
    _setup()
    _scoping_checks()
    _emit()


# --- round trip: the same managers against the real database, one table kind each ---------------


def _scope_of(company: str, projects: tuple[str, ...]):
    return _scoping().Scope(company, frozenset(projects))


def _budget_keys(scope) -> list[str]:
    return sorted(
        f"{row.scope}|{row.project}|{row.month.isoformat()}"
        for row in _model("budget").objects.scoped(scope)
    )


def _value(run):
    """The call's value, or the name of the exception it raised."""
    try:
        return run()
    except Exception as error:
        return {"raised": type(error).__name__}


def roundtrip() -> None:
    """The round trip per table kind, against the database in KROKER_CONTROL_DSN.

    The rows the test puts in the database first: company acme with projects p1 and p2, persons
    u1, membership m1 in p1 and m2 in p2 (u1 holds one role per project, so the round trip's
    memberships use u2, the person person:create adds first), threads t1 (p1) and t2 (p2) with a
    message in each,
    audit rows in p1, in p2 and with no project, budget rows for the company and for p1 and p2, and
    the idempotency key k1. The scope under test is acme with the project p1 only. Each scope is
    built inside its own check, so a missing module fails the checks that need it, with its reason.
    """
    _setup()
    from django.utils import timezone

    def a():
        return _scope_of("acme", ("p1",))

    def b():
        return _scope_of("other", ("p1",))

    def empty():
        return _scope_of("acme", ())

    month = datetime.date(2026, 2, 1)

    def ids(table: str, scope, field: str = "id") -> list[str]:
        return sorted(str(getattr(row, field)) for row in _model(table).objects.scoped(scope()))

    def check(name: str, run) -> None:
        _record(name, lambda: _value(run))

    check("person:A", lambda: ids("person", a))
    check("person:B", lambda: ids("person", b))
    check(
        "person:create",
        lambda: (
            _model("person")
            .objects.create_in(
                a(), id="u2", oidc_subject="sub-u2", email="u2@acme.test", display_name="U2"
            )
            .id
        ),
    )
    check("person:A_after", lambda: ids("person", a))
    check("project:A", lambda: ids("project", a))
    check("project:B", lambda: ids("project", b))
    check("membership:A", lambda: ids("membership", a))
    check(
        "membership:create_p1",
        lambda: (
            _model("membership")
            .objects.create_in(a(), id="m3", person="u2", project="p1", role="Editor")
            .id
        ),
    )
    check(
        "membership:create_p2",
        lambda: (
            _model("membership")
            .objects.create_in(a(), id="m9", person="u2", project="p2", role="Viewer")
            .id
        ),
    )
    check("membership:A_after", lambda: ids("membership", a))
    check("membership:empty", lambda: ids("membership", empty))
    check("chat_message:A", lambda: ids("chat_message", a))
    check(
        "chat_message:create_t1",
        lambda: (
            _model("chat_message")
            .objects.create_in(
                a(),
                id="msg3",
                thread="t1",
                kind="user",
                principal="u1",
                channel="web",
                created_at=timezone.now(),
                text="hi",
            )
            .id
        ),
    )
    check(
        "chat_message:create_t2",
        lambda: (
            _model("chat_message")
            .objects.create_in(
                a(),
                id="msg9",
                thread="t2",
                kind="user",
                principal="u1",
                channel="web",
                created_at=timezone.now(),
                text="no",
            )
            .id
        ),
    )
    check(
        "chat_message:create_other_company",
        lambda: (
            _model("chat_message")
            .objects.create_in(
                b(),
                id="msg8",
                thread="t1",
                kind="user",
                principal="u1",
                channel="web",
                created_at=timezone.now(),
                text="no",
            )
            .id
        ),
    )
    check("audit:A", lambda: ids("audit_entry", a, "action"))
    check(
        "audit:create_p1",
        lambda: (
            _model("audit_entry")
            .objects.create_in(
                a(),
                principal="u1",
                principal_kind="person",
                channel="web",
                action="created-p1",
                object="x",
                at=timezone.now(),
                project="p1",
            )
            .id
        ),
    )
    check("audit:A_after", lambda: ids("audit_entry", a, "action"))
    check("budget:A", lambda: _budget_keys(a()))
    check(
        "budget:create_company",
        lambda: (
            _model("budget")
            .objects.create_in(
                a(), scope="company", project="", month=month, cap=decimal.Decimal("50")
            )
            .month.isoformat()
        ),
    )
    check("budget:A_after", lambda: _budget_keys(a()))
    check("budget:empty", lambda: _budget_keys(empty()))
    check("idempotency:A", lambda: ids("idempotency_key", a, "key"))
    check("idempotency:B", lambda: ids("idempotency_key", b, "key"))
    _emit()
