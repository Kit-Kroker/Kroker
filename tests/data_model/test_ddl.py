"""The DDL of `docs/data-model/` on the pinned Postgres image, and the grants it holds.

The three files (`control.sql`, `data.sql`, `roles.sql`) are applied to `postgres:16.16` in one
pass, and the grants are asserted on what the database then holds, not on the text of the files:
`kroker_agent` writes no table of `system` or `secrets`; `kroker_gateway` writes the `agent.brain_*`
tables and no other; `audit_entry` is append-only. The privilege matrix of the five roles is the
design's (data-model.md:104-112; T041, R-16, AS-PLT-08, FR-ID-070), and each row holds the part of
that matrix it names. H01-H13 are written by qa-happy (T041); the refusals (C01-C12) are written by
qa-chaos in this same file, after these rows. Every row takes the fixture `pg`, which is GREEN's
(`conftest.py`); no row runs a container or a database of its own.
"""

import shutil

import pytest

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH"),
]

IMAGE = "postgres:16.16"
PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
ALL = frozenset(PRIVILEGES)


def refused(sql) -> bool:
    return sql.code == 1 and "permission denied" in sql.err


def allowed(sql) -> bool:
    return sql.code == 0


def insert(q: str) -> str:
    return f"INSERT INTO {q} DEFAULT VALUES"


def update(q: str, c: str) -> str:
    return f"UPDATE {q} SET {c} = {c} WHERE false"


def delete(q: str) -> str:
    return f"DELETE FROM {q} WHERE false"


def truncate(q: str) -> str:
    return f"TRUNCATE {q}"


def expected(role: str, qualified: str) -> set[str]:
    schema, _, table = qualified.partition(".")
    if role == "kroker_control":
        if schema != "public":
            return set()
        return ALL if table != "audit_entry" else {"SELECT", "INSERT"}
    if role == "kroker_agent":
        if schema != "agent":
            return set()
        return {"INSERT"} if table == "brain_read_log" else {"SELECT", "INSERT", "UPDATE"}
    if role == "kroker_gateway":
        if schema not in ("agent", "system"):
            return set()
        if schema == "agent" and table.startswith("brain_"):
            return {"SELECT", "INSERT", "UPDATE"}
        return {"SELECT"}
    if role == "kroker_system":
        if schema == "system":
            return ALL
        if schema == "agent":
            return {"SELECT", "UPDATE"} if table == "task_claim" else {"SELECT"}
        return set()
    if role == "kroker_secrets":
        return ALL if schema == "secrets" else set()
    raise ValueError(role)


def test_h01_the_three_files_apply_in_one_pass(pg):
    # H01 — control.sql, data.sql and roles.sql apply in one pass, each with exit 0 (D3).
    assert pg.applied == [("control.sql", 0), ("data.sql", 0), ("roles.sql", 0)]


def test_h02_the_image_is_the_pin_and_the_server_is_16_16(pg):
    # H02 — the pin, postgres:16.16; the server's number is 160016 (D4, M1, M14; Amendment 4).
    assert pg.image == IMAGE
    probe = pg.sql("show server_version_num")
    assert allowed(probe), probe.err
    assert probe.out.strip() == "160016"


def test_h03_the_tables_by_schema_are_the_lists_the_rows_walk(pg):
    # H03 — the ordinary tables, by schema: twelve in agent, nine in system, one in secrets,
    # thirty-four in public with audit_entry among them (M2).
    assert pg.tables("agent") == [
        "board_task",
        "brain_document",
        "brain_quarantine",
        "brain_read_log",
        "brain_space",
        "brain_version",
        "lab_proposal",
        "quota_counter",
        "session_event",
        "task_advisory_status",
        "task_claim",
        "task_evidence",
    ]
    assert pg.tables("system") == [
        "criterion_verdict",
        "lab_case_set",
        "lab_experiment",
        "lab_flag",
        "lab_metric",
        "lab_rules_version",
        "lab_transition",
        "swarm_history",
        "task_verdict",
    ]
    assert pg.tables("secrets") == ["secret"]
    public = pg.tables("public")
    assert len(public) == 34
    assert "audit_entry" in public


def test_h04_kroker_agent_is_refused_insert_on_system_and_secrets(pg):
    # H04 — kroker_agent is refused INSERT on every table of system and secrets (AS-PLT-08;
    # ten refusals, M4, M5).
    walked = [f"system.{t}" for t in pg.tables("system")]
    walked += [f"secrets.{t}" for t in pg.tables("secrets")]
    assert walked
    failed = []
    for q in walked:
        probe = pg.sql(insert(q), role="kroker_agent")
        if not refused(probe):
            failed.append(f"{q}: held exit {probe.code} ({probe.err.strip()}), expected refused")
    assert failed == []


def test_h05_kroker_agent_is_refused_update_on_system_and_secrets(pg):
    # H05 — kroker_agent is refused UPDATE on every table of system and secrets (ten, M5).
    walked = [f"system.{t}" for t in pg.tables("system")]
    walked += [f"secrets.{t}" for t in pg.tables("secrets")]
    assert walked
    failed = []
    for q in walked:
        probe = pg.sql(update(q, pg.plain_column(q)), role="kroker_agent")
        if not refused(probe):
            failed.append(f"{q}: held exit {probe.code} ({probe.err.strip()}), expected refused")
    assert failed == []


def test_h06_kroker_agent_is_refused_delete_on_system_and_secrets(pg):
    # H06 — kroker_agent is refused DELETE on every table of system and secrets (ten; the design
    # names DELETE at data-model.md:109).
    walked = [f"system.{t}" for t in pg.tables("system")]
    walked += [f"secrets.{t}" for t in pg.tables("secrets")]
    assert walked
    failed = []
    for q in walked:
        probe = pg.sql(delete(q), role="kroker_agent")
        if not refused(probe):
            failed.append(f"{q}: held exit {probe.code} ({probe.err.strip()}), expected refused")
    assert failed == []


def test_h07_the_control_kroker_agent_writes_agent(pg):
    # H07 — the control for H04 to H06: kroker_agent is allowed an INSERT on agent (M4).
    probe = pg.sql(
        "INSERT INTO agent.board_task (id, graph) VALUES ('t1', '{}')",
        role="kroker_agent",
    )
    assert allowed(probe), probe.err


def test_h08_kroker_gateway_writes_the_five_brain_tables(pg):
    # H08 — kroker_gateway may UPDATE and INSERT each of the five agent.brain_* tables (M4, M5),
    # and one INSERT with values writes a row into brain_space.
    brain = [
        f"agent.{t}"
        for t in (
            "brain_space",
            "brain_document",
            "brain_version",
            "brain_quarantine",
            "brain_read_log",
        )
    ]
    assert brain
    failed = []
    for q in brain:
        probe = pg.sql(update(q, pg.plain_column(q)), role="kroker_gateway")
        if not allowed(probe):
            failed.append(
                f"{q} UPDATE: held exit {probe.code} ({probe.err.strip()}), expected allowed"
            )
        probe = pg.sql(insert(q), role="kroker_gateway")
        if refused(probe):
            failed.append(f"{q} INSERT: refused ({probe.err.strip()}), expected not refused")
    assert failed == []
    real = pg.sql(
        "INSERT INTO agent.brain_space (id, project, name) VALUES ('sp1', 'p1', 'main')",
        role="kroker_gateway",
    )
    assert allowed(real), real.err


def test_h09_kroker_gateway_writes_no_other_table_of_agent_or_system(pg):
    # H09 — kroker_gateway is refused INSERT and UPDATE on every agent and system table whose
    # name does not begin brain_ (sixteen, M5).
    walked = [f"agent.{t}" for t in pg.tables("agent") if not t.startswith("brain_")]
    walked += [f"system.{t}" for t in pg.tables("system")]
    assert walked
    failed = []
    for q in walked:
        probe = pg.sql(insert(q), role="kroker_gateway")
        if not refused(probe):
            failed.append(
                f"{q} INSERT: held exit {probe.code} ({probe.err.strip()}), expected refused"
            )
        probe = pg.sql(update(q, pg.plain_column(q)), role="kroker_gateway")
        if not refused(probe):
            failed.append(
                f"{q} UPDATE: held exit {probe.code} ({probe.err.strip()}), expected refused"
            )
    assert failed == []


def test_h10_audit_entry_is_append_only_for_kroker_control(pg):
    # H10 — audit_entry is append-only for kroker_control: INSERT and SELECT are allowed; UPDATE,
    # DELETE and TRUNCATE are refused (FR-ID-070; five probes, M4).
    insert_probe = pg.sql(
        "INSERT INTO public.audit_entry (company_id, principal, principal_kind, channel, "
        "action, object, at) VALUES ('c1', 'p1', 'person', 'cli', 'do', 'thing', now())",
        role="kroker_control",
    )
    assert allowed(insert_probe), insert_probe.err
    select_probe = pg.sql("SELECT count(*) FROM public.audit_entry", role="kroker_control")
    assert allowed(select_probe), select_probe.err
    update_probe = pg.sql(update("public.audit_entry", "action"), role="kroker_control")
    assert refused(update_probe), update_probe.err
    delete_probe = pg.sql(delete("public.audit_entry"), role="kroker_control")
    assert refused(delete_probe), delete_probe.err
    truncate_probe = pg.sql(truncate("public.audit_entry"), role="kroker_control")
    assert refused(truncate_probe), truncate_probe.err


def test_h11_audit_entry_holds_no_update_or_delete_grant_for_any_role(pg):
    # H11 — audit_entry holds no UPDATE and no DELETE grant for any of the five roles;
    # kroker_control holds exactly SELECT and INSERT, the other four hold none (M3).
    roles = (
        "kroker_control",
        "kroker_agent",
        "kroker_gateway",
        "kroker_system",
        "kroker_secrets",
    )
    failed = []
    for role in roles:
        held = pg.matrix(role)["public.audit_entry"]
        if "UPDATE" in held or "DELETE" in held:
            failed.append(f"{role}: holds {sorted(held)}, expected no UPDATE or DELETE")
        if held != expected(role, "public.audit_entry"):
            failed.append(
                f"{role}: holds {sorted(held)}, "
                f"expected {sorted(expected(role, 'public.audit_entry'))}"
            )
    assert failed == []


def test_h12_the_matrix_of_kroker_agent_and_kroker_gateway_is_the_designs(pg):
    # H12 — the privilege matrix of kroker_agent and kroker_gateway is D6's, on every one of the
    # 56 tables of the four schemas (M2, M3).
    failed = []
    for role in ("kroker_agent", "kroker_gateway"):
        m = pg.matrix(role)
        assert m
        if len(m) != 56:
            failed.append(f"{role}: {len(m)} tables walked, expected 56")
        for q in m:
            if m[q] != expected(role, q):
                failed.append(
                    f"{role} {q}: holds {sorted(m[q])}, expected {sorted(expected(role, q))}"
                )
    assert failed == []


def test_h13_the_matrix_of_kroker_control_system_and_secrets_is_the_designs(pg):
    # H13 — the privilege matrix of kroker_control, kroker_system and kroker_secrets is D6's, on
    # every one of the 56 tables of the four schemas (M2, M3).
    failed = []
    for role in ("kroker_control", "kroker_system", "kroker_secrets"):
        m = pg.matrix(role)
        assert m
        if len(m) != 56:
            failed.append(f"{role}: {len(m)} tables walked, expected 56")
        for q in m:
            if m[q] != expected(role, q):
                failed.append(
                    f"{role} {q}: holds {sorted(m[q])}, expected {sorted(expected(role, q))}"
                )
    assert failed == []


# --- T041: C01–C12, written by qa-chaos ---


BRAIN = tuple(
    f"agent.brain_{name}" for name in ("space", "document", "version", "quarantine", "read_log")
)


def _of(pg, *schemas: str) -> list[str]:
    """The qualified names of the schemas' ordinary tables, in the order the schemas are given."""
    return [f"{schema}.{table}" for schema in schemas for table in pg.tables(schema)]


def _unrefused(pg, role: str, walked, statement) -> list[str]:
    """What `role` was not refused: the statement of each walked name, one probe each (D7)."""
    assert walked
    failed = []
    for q in walked:
        probe = pg.sql(statement(q), role=role)
        if not refused(probe):
            failed.append(
                f"{role} {q}: held exit {probe.code} ({probe.err.strip()}), expected refused"
            )
    return failed


# C01 — `refused` has teeth: a syntax error, a missing table and a missing role are neither
# refused nor allowed, and nothing runs on after a failed SET ROLE (M4, M10).
def test_c01_a_failure_that_is_no_denial_is_neither_refused_nor_allowed(pg):
    syntax = pg.sql("SELEC 1;", role="kroker_agent")
    no_table = pg.sql("INSERT INTO agent.nope_table DEFAULT VALUES", role="kroker_agent")
    no_role = pg.sql("SELECT 1", role="kroker_agnt")
    for probe in (syntax, no_table, no_role):
        assert not refused(probe), probe.err
        assert not allowed(probe), probe.err
    assert no_role.out == ""


# C02 — a reader fails on a failed query, and answers an empty list only for an empty answer (D2).
def test_c02_a_reader_does_not_pass_on_a_failed_query(pg):
    with pytest.raises(AssertionError, match='role "kroker_nope" does not exist'):
        pg.matrix("kroker_nope")
    assert pg.tables("nomatch") == []


# C03 — plain_column skips generated and identity columns, and fails on a table with none (M6).
def test_c03_plain_column_skips_what_an_update_cannot_set(pg):
    for table, column in (
        ("agent.session_event", "session"),
        ("agent.brain_read_log", "session"),
        ("system.lab_transition", "experiment"),
        ("agent.task_advisory_status", "task_id"),
        ("agent.board_task", "id"),
        ("secrets.secret", "name"),
    ):
        assert pg.plain_column(table) == column, table
    with pytest.raises(AssertionError):
        pg.plain_column("agent.nope_table")


# C04 — TRUNCATE is refused where INSERT is, and on the brain tables the gateway writes (M4).
def test_c04_truncate_is_refused_to_the_agent_and_the_gateway(pg):
    failed = _unrefused(pg, "kroker_agent", _of(pg, "system", "secrets"), truncate)
    failed += _unrefused(pg, "kroker_gateway", BRAIN, truncate)
    assert failed == []


# C05 — kroker_agent's denial is the schema's: it holds no USAGE on system or secrets (M4, M5).
def test_c05_the_agents_denial_is_the_schemas(pg):
    system = _of(pg, "system")
    assert system
    failed = []
    for q, schema in [(q, "system") for q in system] + [("secrets.secret", "secrets")]:
        probe = pg.sql(insert(q), role="kroker_agent")
        denial = f"permission denied for schema {schema}"
        if denial not in probe.err:
            failed.append(f"{q}: held ({probe.err.strip()}), expected {denial}")
    assert failed == []


# C06 — kroker_gateway holds DELETE on no table of agent or system, brain tables included (M3).
def test_c06_the_gateway_deletes_from_no_table(pg):
    assert _unrefused(pg, "kroker_gateway", _of(pg, "agent", "system"), delete) == []


# C07 — the schema privileges of the five roles on the four schemas, as measured (M7).
def test_c07_the_schema_privileges_are_the_measured_twenty(pg):
    probe = pg.sql(
        "select r || ' ' || s || ' usage=' || has_schema_privilege(r, s, 'USAGE')::text || "
        "' create=' || has_schema_privilege(r, s, 'CREATE')::text from unnest(array["
        "'kroker_control','kroker_agent','kroker_gateway','kroker_system','kroker_secrets']) "
        "as r cross join unnest(array['public','agent','system','secrets']) as s order by 1"
    )
    assert allowed(probe), probe.err
    assert probe.out.splitlines() == [
        "kroker_agent agent usage=true create=false",
        "kroker_agent public usage=true create=false",
        "kroker_agent secrets usage=false create=false",
        "kroker_agent system usage=false create=false",
        "kroker_control agent usage=false create=false",
        "kroker_control public usage=true create=false",
        "kroker_control secrets usage=false create=false",
        "kroker_control system usage=false create=false",
        "kroker_gateway agent usage=true create=false",
        "kroker_gateway public usage=true create=false",
        "kroker_gateway secrets usage=false create=false",
        "kroker_gateway system usage=true create=false",
        "kroker_secrets agent usage=false create=false",
        "kroker_secrets public usage=true create=false",
        "kroker_secrets secrets usage=true create=false",
        "kroker_secrets system usage=false create=false",
        "kroker_system agent usage=true create=false",
        "kroker_system public usage=true create=false",
        "kroker_system secrets usage=false create=false",
        "kroker_system system usage=true create=false",
    ]


# C08 — no default privilege, membership, PUBLIC table grant or column grant gives another road.
def test_c08_no_privilege_reaches_a_role_by_another_road(pg):
    for query in (
        "select count(*) from pg_default_acl",
        "select count(*) from pg_auth_members m, pg_roles a, pg_roles b "
        "where a.oid = m.member and b.oid = m.roleid "
        "and (starts_with(a.rolname, 'kroker_') or starts_with(b.rolname, 'kroker_'))",
        "select count(*) from information_schema.role_table_grants where grantee = 'public'",
        "select count(*) from pg_attribute a join pg_class c on c.oid = a.attrelid "
        "join pg_namespace n on n.oid = c.relnamespace "
        "where a.attacl is not null and n.nspname in ('public','agent','system','secrets')",
    ):
        probe = pg.sql(query)
        assert allowed(probe), probe.err
        assert probe.out.strip() == "0", query


# C09 — the five roles are no superuser, create no database or role, and cannot log in (M9).
def test_c09_the_five_roles_hold_no_attribute(pg):
    probe = pg.sql(
        "select rolname || ' ' || rolsuper || ' ' || rolcreatedb || ' ' || rolcreaterole "
        "|| ' ' || rolcanlogin from pg_roles where starts_with(rolname, 'kroker_') order by 1"
    )
    assert allowed(probe), probe.err
    assert probe.out.splitlines() == [
        f"kroker_{name} false false false false"
        for name in ("agent", "control", "gateway", "secrets", "system")
    ]


# C10 — CREATE is held on no schema: a table is refused to the roles that write beside it (M7).
def test_c10_no_kroker_role_creates_a_table_in_a_schema(pg):
    for schema, role in (
        ("system", "kroker_agent"),
        ("system", "kroker_system"),
        ("agent", "kroker_agent"),
        ("agent", "kroker_gateway"),
    ):
        probe = pg.sql(f"CREATE TABLE {schema}.probe_x (i integer)", role=role)
        assert refused(probe), f"{role} {schema}: exit {probe.code} {probe.err}"


# C11 — the zones read apart: secrets and agent are closed to other zones' roles.
def test_c11_the_zones_read_apart(pg):
    for table, role in (
        ("secrets.secret", "kroker_agent"),
        ("agent.board_task", "kroker_secrets"),
        ("agent.board_task", "kroker_control"),
    ):
        probe = pg.sql(f"SELECT count(*) FROM {table}", role=role)
        assert refused(probe), f"{role} {table}: exit {probe.code} {probe.err}"
    probe = pg.sql("SELECT count(*) FROM system.task_verdict", role="kroker_gateway")
    assert allowed(probe), probe.err


# C12 — the DDL applies once, `file` knows its three names, and `applied` keeps the one pass.
def test_c12_the_apply_is_once_and_file_knows_three_names(pg):
    again = pg.file("control.sql")
    assert again.code != 0
    assert "already exists" in again.err
    with pytest.raises(ValueError):
        pg.file("nope.sql")
    assert pg.applied == [("control.sql", 0), ("data.sql", 0), ("roles.sql", 0)]
