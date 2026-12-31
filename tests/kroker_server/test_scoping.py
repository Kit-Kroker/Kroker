"""027 T405: the control-store models and their scoping, with no database (FR-X-006, FR-PLT-016).

Three groups. The settings: the installed apps, and KROKER_CONTROL_DSN becoming DATABASES. The
models: each of the DDL's 37 tables has a managed=False model in its app, with its key and its
columns, and no ForeignKey (keys are composite). The scoping: every model's manager refuses an
unscoped query, a scoped queryset is limited to the company and the caller's projects by the kind
of its table and stays limited after each further call, an empty project list returns nothing, and
create_in takes the company and the project from the scope and refuses the rest.

The Django work runs in a child interpreter (control_probes.py) that captures SQL and never opens a
connection; models_kit.py holds the table map. The rows that need a real database are in
test_models_match_ddl.py.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from models_kit import APPS, DB_TABLE, REPO, TABLES, child, kind_of, module_of

PROBE_DSN = "postgresql://probe@127.0.0.1:5432/kroker_control"
COMPANY = ["acme"]
PROJECTS = ["p1", "p2"]
SCOPED_TABLES = sorted(TABLES)
UNSCOPED_OPS = ("filter", "get", "count", "create", "exists", "update", "delete")
KEPT_OPS = ("kept:count", "kept:exists", "kept:values", "kept:update", "kept:delete")


@pytest.fixture(scope="module")
def settings_probe() -> dict:
    return child("settings")


@pytest.fixture(scope="module")
def models_probe() -> dict:
    return child("models", env={"KROKER_CONTROL_DSN": PROBE_DSN})


@pytest.fixture(scope="module")
def scoping_probe() -> dict:
    return child("scoping", env={"KROKER_CONTROL_DSN": PROBE_DSN})


def _value(probe: dict, key: str):
    """One result of a probe: the value, or a failure that names the probe's crash or the check's
    error."""
    if "crash" in probe:
        pytest.fail(f"the probe crashed:\n{probe['crash']}", pytrace=False)
    if key not in probe:
        pytest.fail(f"the probe reported nothing for {key!r}", pytrace=False)
    value = probe[key]
    if isinstance(value, dict) and "error" in value:
        pytest.fail(f"{key}: {value['error']}", pytrace=False)
    return value


def _statements_with(probe: dict, key: str) -> list[dict]:
    value = _value(probe, key)
    return value["statements"] if isinstance(value, dict) and "statements" in value else [value]


# --- settings -----------------------------------------------------------------------------------


def test_s01_the_installed_apps_are_the_db_package_and_the_twelve_apps(settings_probe):
    installed = _value(settings_probe, "installed")
    expected = {"kroker_server.db", *(f"kroker_server.apps.{app}" for app in APPS)}
    assert set(installed) == expected, sorted(set(installed) ^ expected)


def test_s02_without_the_dsn_there_is_no_database(settings_probe):
    assert _value(settings_probe, "databases") == {}


@pytest.mark.parametrize(
    "dsn",
    [
        pytest.param(PROBE_DSN, id="url"),
        pytest.param("host=127.0.0.1 port=5432 dbname=kroker_control user=probe", id="key-value"),
    ],
)
def test_s03_the_dsn_becomes_the_default_database(dsn):
    probe = child("settings", env={"KROKER_CONTROL_DSN": dsn})
    default = _value(probe, "databases").get("default")
    assert default is not None, "KROKER_CONTROL_DSN does not become DATABASES['default']"
    assert default["ENGINE"] == "django.db.backends.postgresql"
    assert default["NAME"] == "kroker_control"
    assert default["HOST"] == "127.0.0.1"
    assert default["PORT"] == "5432"
    assert default["USER"] == "probe"


# --- layout -------------------------------------------------------------------------------------


def test_s04_every_layout_file_of_the_store_exists():
    base = REPO / "src" / "kroker_server"
    required = [base / "db" / name for name in ("__init__.py", "scoping.py", "models.py")]
    for app in APPS:
        required += [base / "apps" / app / name for name in ("__init__.py", "models.py")]
    missing = [str(path.relative_to(REPO)) for path in required if not path.is_file()]
    assert not missing, missing


def test_s05_no_model_under_apps_or_db_imports_sdlc():
    base = REPO / "src" / "kroker_server"
    files = sorted((base / "apps").rglob("*.py")) + sorted((base / "db").rglob("*.py"))
    assert files, "no source under kroker_server/apps or kroker_server/db"
    pattern = re.compile(r"^\s*(import\s+sdlc\b|from\s+sdlc\b)", re.MULTILINE)
    offenders = [
        str(path.relative_to(REPO))
        for path in files
        if pattern.search(Path(path).read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders


# --- models: the DDL's tables, each as a managed=False model with its key and columns -----------


def test_m01_the_ddl_has_the_thirty_seven_tables_of_the_contract():
    contract = {table for tables in APPS.values() for table in tables} | {DB_TABLE}
    assert len(TABLES) == 37
    assert set(TABLES) == contract, sorted(set(TABLES) ^ contract)


@pytest.mark.parametrize("table", SCOPED_TABLES)
def test_m02_the_model_of_a_table_is_unmanaged_with_its_key_and_columns(table, models_probe):
    shape = _value(models_probe, f"model:{table}")
    ddl = TABLES[table]
    assert shape["module"] == module_of(table), shape["module"]
    assert shape["managed"] is False
    assert shape["db_table"] == table
    assert shape["pk"] == ddl["pk"], (shape["pk"], ddl["pk"])
    columns = [field["column"] for field in shape["fields"]]
    assert sorted(columns) == sorted(ddl["columns"]), sorted(set(columns) ^ set(ddl["columns"]))
    for field in shape["fields"]:
        expected = "limit_value" if field["column"] == "limit" else field["column"]
        assert field["attname"] == expected, (field["column"], field["attname"])
        assert field["relation"] is False, f"{field['column']} is a relation (no ForeignKey)"


# --- scoping: an unscoped query is refused --------------------------------------------------------


@pytest.mark.parametrize("table", SCOPED_TABLES)
def test_u01_the_default_manager_refuses_all_without_a_scope(table, scoping_probe):
    assert _value(scoping_probe, f"unscoped_all:{table}") == "UnscopedQuery"


@pytest.mark.parametrize("op", UNSCOPED_OPS)
def test_u02_each_call_without_a_scope_is_refused_before_any_statement(op, scoping_probe):
    value = _value(scoping_probe, f"unscoped:{op}")
    assert value == {"raised": "UnscopedQuery", "statements": 0}, value


# --- scoping: a scoped queryset is limited to the company and the caller's projects -------------


def _assert_limited(table: str, statements: list[dict]) -> None:
    real = [item for item in statements if item.get("sql")]
    assert real, f"{table}: the scoped queryset ran no statement"
    sql, params = real[0]["sql"], real[0]["params"]
    kind = kind_of(table)
    if kind == "company":
        assert params == COMPANY, (table, params)
        return
    assert "acme" in params, (table, params)
    if kind == "budget":
        assert "" in params and set(PROJECTS) <= set(params), (table, params)
    elif kind == "thread":
        assert set(PROJECTS) <= set(params) and "chat_thread" in sql, (table, sql, params)
    else:
        assert params == sorted(COMPANY + PROJECTS), (table, params)
        assert " IN " in sql or " in (" in sql.lower(), (table, sql)


@pytest.mark.parametrize("table", SCOPED_TABLES)
def test_c01_a_scoped_read_is_limited_by_the_kind_of_its_table(table, scoping_probe):
    _assert_limited(table, _statements_with(scoping_probe, f"scoped:{table}"))


@pytest.mark.parametrize("op", KEPT_OPS)
def test_c02_the_scope_holds_after_filter_order_values_count_exists_update_and_delete(
    op, scoping_probe
):
    statements = _statements_with(scoping_probe, op)
    real = [item for item in statements if item.get("sql")]
    assert real, f"{op}: no statement ran"
    params = real[0]["params"]
    assert "acme" in params and set(PROJECTS) <= set(params), (op, params)


def test_c03_a_budget_read_keeps_the_company_rows_with_no_project(scoping_probe):
    statements = _statements_with(scoping_probe, "kept:budget_list")
    real = [item for item in statements if item.get("sql")]
    assert real and "" in real[0]["params"] and "acme" in real[0]["params"], real


@pytest.mark.parametrize("table", SCOPED_TABLES)
def test_c04_an_empty_project_list_returns_nothing_for_project_scoped_tables(table, scoping_probe):
    if kind_of(table) not in ("project", "nullable", "thread"):
        pytest.skip(f"{table} is not project-scoped")
    value = _value(scoping_probe, f"compiled_empty:{table}")
    if value.get("empty") is True:
        return
    assert re.search(r"\b1\s*=\s*0\b|\bfalse\b", value["sql"], re.IGNORECASE), value["sql"]


def test_c05_an_empty_project_list_keeps_the_company_budget_rows(scoping_probe):
    value = _value(scoping_probe, "compiled_empty:budget")
    assert value.get("empty") is False, value
    assert "" in value["params"] and "acme" in value["params"], value


def test_c06_the_audit_scope_does_not_return_the_rows_with_no_project(scoping_probe):
    value = _value(scoping_probe, "scoped:audit_entry")
    assert value.get("sql"), value
    assert "is null" not in value["sql"].lower(), value["sql"]
    assert sorted(value["params"]) == sorted(COMPANY + PROJECTS), value["params"]


def test_c07_the_scope_is_a_frozen_value_of_a_company_and_a_frozenset(scoping_probe):
    assert _value(scoping_probe, "scope:is_frozen_dataclass") is True
    assert _value(scoping_probe, "scope:projects_frozenset") is True
    assert _value(scoping_probe, "scope:frozen") == "FrozenInstanceError"


def test_c08_an_empty_company_is_a_value_error(scoping_probe):
    assert _value(scoping_probe, "scope:empty_company") == "ValueError"


# --- scoping: create_in takes the company and the project from the scope ------------------------


def test_w01_create_in_writes_the_scope_company_and_project(scoping_probe):
    statements = _statements_with(scoping_probe, "create_in:membership")
    real = [item for item in statements if item.get("sql")]
    assert real, "create_in ran no statement"
    assert any({"acme", "p1"} <= set(item["params"]) for item in real), real


def test_w02_create_in_writes_the_scope_company_for_a_company_table(scoping_probe):
    statements = _statements_with(scoping_probe, "create_in:person")
    real = [item for item in statements if item.get("sql")]
    assert real and any("acme" in item["params"] for item in real), real


def test_w03_create_in_writes_the_company_budget_with_an_empty_project(scoping_probe):
    statements = _statements_with(scoping_probe, "create_in:budget_company")
    real = [item for item in statements if item.get("sql")]
    assert real and any({"acme", ""} <= set(item["params"]) for item in real), real


@pytest.mark.parametrize(
    "key",
    ["create_in:outside_company", "create_in:outside_project", "create_in:empty_projects"],
)
def test_w04_create_in_refuses_a_company_or_project_outside_the_scope(key, scoping_probe):
    assert _value(scoping_probe, key) == {"raised": "OutOfScope", "statements": 0}


def test_w05_create_in_refuses_a_budget_project_row_outside_the_scope(scoping_probe):
    value = _value(scoping_probe, "create_in:budget_outside_project")
    assert value == {"raised": "OutOfScope", "statements": 0}, value
