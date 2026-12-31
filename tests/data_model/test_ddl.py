"""The DDL of `docs/data-model/` on the pinned Postgres image, and the grants it holds.

The three files (`control.sql`, `data.sql`, `roles.sql`) are applied to
`pgvector/pgvector:1.0.0-pg16` in one
pass, and the grants are asserted on what the database then holds, not on the text of the files:
`kroker_agent` writes no table of `system`, `secrets` or `gateway`; `kroker_gateway` writes
the `agent.brain_*` tables, the two person board writes and its own ledger; `audit_entry` is
append-only. The privilege matrix of the six roles is CR-P3-01 §5.1 (T041, R-16, AS-PLT-08,
FR-ID-070; T102 lands CR-P3-01 v1.1.0), and each row holds the part of that matrix it names.
H01-H13 are written by qa-happy (T041) and amended by T102; H14-H19 are CR-P3-01's happy paths
(T102); the refusals C01-C12 are qa-chaos's (T041), amended by T102, and C13-C18 are its
refusals of CR-P3-01 (T102), after these rows. Every row takes the fixture `pg`, which is
GREEN's (`conftest.py`); no row runs a container or a database of its own.
"""

import shutil

import pytest

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH"),
]

IMAGE = "pgvector/pgvector:1.0.0-pg16"  # PostgreSQL 16.16 with pgvector: 027 T113's pin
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
        if schema == "gateway":
            return ALL
        if schema not in ("agent", "system"):
            return set()
        if schema == "agent" and table.startswith("brain_"):
            return {"SELECT", "INSERT", "UPDATE"}
        if schema == "agent" and table == "task_claim":
            return {"SELECT", "INSERT", "UPDATE"}
        if schema == "agent" and table == "board_task":
            return {"SELECT", "UPDATE"}
        return {"SELECT"}
    if role == "kroker_system":
        if schema == "system":
            return ALL
        if schema == "agent":
            if table in ("task_claim", "board_task"):
                return {"SELECT", "INSERT", "UPDATE"}
            return {"SELECT"}
        return set()
    if role == "kroker_secrets":
        return ALL if schema == "secrets" else set()
    if role == "kroker_harness":
        return {"INSERT"} if qualified == "agent.session_event" else set()
    raise ValueError(role)


def test_h01_the_three_files_apply_in_one_pass(pg):
    # H01 — control.sql, data.sql and roles.sql apply in one pass, each with exit 0 (D3).
    assert pg.applied == [("control.sql", 0), ("data.sql", 0), ("roles.sql", 0)]


def test_h02_the_image_is_the_pin_and_the_server_is_16_16(pg):
    # H02 — the pin, pgvector/pgvector:1.0.0-pg16 (PostgreSQL 16.16 with pgvector, the image of
    # the prod compose file since 027 T113); the server's number is 160016 (D4, M1, M14;
    # Amendment 4).
    assert pg.image == IMAGE
    probe = pg.sql("show server_version_num")
    assert allowed(probe), probe.err
    assert probe.out.strip() == "160016"


def test_h03_the_tables_by_schema_are_the_lists_the_rows_walk(pg):
    # H03 — the ordinary tables, by schema: twelve in agent, twenty-one in system, one in secrets,
    # one in gateway, thirty-seven in public with audit_entry among them (M2; CR-P3-01 §5).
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
        "board_artifact",
        "board_artifact_version",
        "board_event",
        "capability_event",
        "capability_identity",
        "capability_registry",
        "chain_evidence",
        "criterion_verdict",
        "finding_disposition",
        "finding_disposition_event",
        "finding_disposition_registry",
        "gate_calibration",
        "lab_case_set",
        "lab_experiment",
        "lab_flag",
        "lab_metric",
        "lab_rules_version",
        "lab_transition",
        "swarm_history",
        "task_state",
        "task_verdict",
    ]
    assert pg.tables("secrets") == ["secret"]
    assert pg.tables("gateway") == ["idempotency_key"]
    public = pg.tables("public")
    assert len(public) == 37
    assert {"audit_entry", "sign_in_session", "sign_in_request", "secret_ref"} <= set(public)


def test_h04_kroker_agent_is_refused_insert_on_system_and_secrets(pg):
    # H04 — kroker_agent is refused INSERT on every table of system, secrets and gateway (AS-PLT-08;
    # twenty-three refusals, M4, M5).
    walked = [f"system.{t}" for t in pg.tables("system")]
    walked += [f"secrets.{t}" for t in pg.tables("secrets")]
    walked += [f"gateway.{t}" for t in pg.tables("gateway")]
    assert walked
    failed = []
    for q in walked:
        probe = pg.sql(insert(q), role="kroker_agent")
        if not refused(probe):
            failed.append(f"{q}: held exit {probe.code} ({probe.err.strip()}), expected refused")
    assert failed == []


def test_h05_kroker_agent_is_refused_update_on_system_and_secrets(pg):
    # H05 — kroker_agent is refused UPDATE on every table of system, secrets and gateway (M5).
    walked = [f"system.{t}" for t in pg.tables("system")]
    walked += [f"secrets.{t}" for t in pg.tables("secrets")]
    walked += [f"gateway.{t}" for t in pg.tables("gateway")]
    assert walked
    failed = []
    for q in walked:
        probe = pg.sql(update(q, pg.plain_column(q)), role="kroker_agent")
        if not refused(probe):
            failed.append(f"{q}: held exit {probe.code} ({probe.err.strip()}), expected refused")
    assert failed == []


def test_h06_kroker_agent_is_refused_delete_on_system_and_secrets(pg):
    # H06 — kroker_agent is refused DELETE on every table of system, secrets and gateway (M5; the
    # design names DELETE at data-model.md:132).
    walked = [f"system.{t}" for t in pg.tables("system")]
    walked += [f"secrets.{t}" for t in pg.tables("secrets")]
    walked += [f"gateway.{t}" for t in pg.tables("gateway")]
    assert walked
    failed = []
    for q in walked:
        probe = pg.sql(delete(q), role="kroker_agent")
        if not refused(probe):
            failed.append(f"{q}: held exit {probe.code} ({probe.err.strip()}), expected refused")
    assert failed == []


def test_h07_the_control_kroker_agent_writes_agent(pg):
    # H07 — the control for H04 to H06: kroker_agent is allowed an INSERT on agent (M4), a
    # board id in its three parts (CR-P3-01 b).
    probe = pg.sql(
        "INSERT INTO agent.board_task (id, graph) VALUES ('prh07:1:T001', '{}')",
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
    # H09 — kroker_gateway is refused INSERT and UPDATE on every agent table whose name does not
    # begin brain_ and is not task_claim or board_task (its person writes, CR-P3-01 c2), and on
    # every system table (M5).
    walked = [
        f"agent.{t}"
        for t in pg.tables("agent")
        if not t.startswith("brain_") and t not in ("task_claim", "board_task")
    ]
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
    # H11 — audit_entry holds no UPDATE and no DELETE grant for any of the six roles;
    # kroker_control holds exactly SELECT and INSERT, the other five hold none (M3).
    roles = (
        "kroker_control",
        "kroker_agent",
        "kroker_gateway",
        "kroker_system",
        "kroker_secrets",
        "kroker_harness",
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
    # H12 — the privilege matrix of kroker_agent and kroker_gateway is CR-P3-01 §5.1's, on every
    # one of the 72 tables of the five schemas (M2, M3).
    failed = []
    for role in ("kroker_agent", "kroker_gateway"):
        m = pg.matrix(role)
        assert m
        if len(m) != 72:
            failed.append(f"{role}: {len(m)} tables walked, expected 72")
        for q in m:
            if m[q] != expected(role, q):
                failed.append(
                    f"{role} {q}: holds {sorted(m[q])}, expected {sorted(expected(role, q))}"
                )
    assert failed == []


def test_h13_the_matrix_of_kroker_control_system_and_secrets_is_the_designs(pg):
    # H13 — the privilege matrix of kroker_control, kroker_system, kroker_secrets and
    # kroker_harness is CR-P3-01 §5.1's, on every one of the 72 tables of the five schemas (M2, M3).
    failed = []
    for role in ("kroker_control", "kroker_system", "kroker_secrets", "kroker_harness"):
        m = pg.matrix(role)
        assert m
        if len(m) != 72:
            failed.append(f"{role}: {len(m)} tables walked, expected 72")
        for q in m:
            if m[q] != expected(role, q):
                failed.append(
                    f"{role} {q}: holds {sorted(m[q])}, expected {sorted(expected(role, q))}"
                )
    assert failed == []


# --- T102 (CR-P3-01): H14-H19, the happy path of every approved part. Each row seeds ids of its
# own (one container per module), so no row collides with another.
# fmt: off


def _count(pg, sql_text: str, role: str | None = None) -> str:
    probe = pg.sql(sql_text, role=role)
    assert allowed(probe), probe.err
    return probe.out.strip()


def test_h14_the_board_id_is_three_parts_and_the_task_may_hold_colons(pg):
    # H14 — part b: <project>:<plan_version>:<task> is the key; one task of two projects, and of
    # two plan versions, is three distinct rows, and a task id keeps its colons.
    ids = ["prh14_a:1:T001", "prh14_b:1:T001", "prh14_a:2:T001", "prh14_a:1:ns:sub:T1"]
    values = ", ".join(f"('{i}', '{{}}')" for i in ids)
    probe = pg.sql(f"INSERT INTO agent.board_task (id, graph) VALUES {values}", role="kroker_agent")
    assert allowed(probe), probe.err
    assert _count(pg, "SELECT count(*) FROM agent.board_task WHERE id LIKE 'prh14%'") == "4"


# part a: the twelve new system.* tables, one happy row each (kroker_system writes, gateway reads).
H15_ROWS = [
    ("system.task_state",
     "(task_id, project, plan_version, run_id, status, authoritative_status, updated_at)",
     "('prh15:1:T1', 'prh15', 1, 'run15', 'in_progress', 'done', now())"),
    ("system.board_artifact", "(project, key, current_version, status)",
     "('prh15', 'doc', NULL, 'draft')"),
    ("system.board_artifact_version",
     "(project, key, n, run_id, sha256, uri, supersedes, created_at)",
     "('prh15', 'doc', 1, 'run15', 'sha15', 'mem://doc/1', NULL, now())"),
    ("system.board_event",
     "(project, subject, actor, authority, from_status, to_status, at)",
     "('prh15', 'prh15:1:T1', 'kroker', 'authoritative', 'pending', 'in_progress', now()),"
     " ('prh15', 'prh15:1:T1', 'harness', 'observational', NULL, NULL, now())"),
    ("system.chain_evidence",
     "(project, plan_version, task_id, run_id, kind, sha256, uri, created_at)",
     "('prh15', 1, 'prh15:1:T1', 'run15', 'qa', 'sha15b', 'mem://qa/1', now())"),
    ("system.capability_registry", "(project)", "('prh15')"),
    ("system.capability_identity",
     "(project, bc_id, first_seen_run, status, fingerprint, updated_at)",
     "('prh15', 'bc_a', 'run15', 'active', 'fp15', now())"),
    ("system.capability_event", "(project, bc_id, actor, operation, created_at)",
     "('prh15', 'bc_a', 'kroker', 'create', now())"),
    ("system.finding_disposition_registry", "(project)", "('prh15')"),
    ("system.finding_disposition",
     "(project, kind, key, disposition, approved_by, reason, decided_at)",
     "('prh15', 'finding', 'f1', 'stands', 'per15', 'checked', now())"),
    ("system.finding_disposition_event", "(project, kind, key, actor, operation, created_at)",
     "('prh15', 'finding', 'f1', 'per15', 'stand', now())"),
    ("system.gate_calibration",
     "(gate, bucket_key, confidence, outcome_label, run_id, recorded_at)",
     "('g15', 'b15', 0.5, 1.0, 'run15', now())"),
]


def test_h15_kroker_system_writes_the_twelve_system_tables_and_the_gateway_reads_them(pg):
    # H15 — part a: each of the twelve new system.* tables takes a happy row from kroker_system,
    # and kroker_gateway reads it (the gateway already reads all of system, roles.sql:66).
    assert len(H15_ROWS) == 12
    failed = []
    for table, cols, vals in H15_ROWS:
        probe = pg.sql(f"INSERT INTO {table} {cols} VALUES {vals}", role="kroker_system")
        if not allowed(probe):
            failed.append(f"{table} INSERT: {probe.err.strip()}")
        read = pg.sql(f"SELECT count(*) FROM {table}", role="kroker_gateway")
        if not (allowed(read) and read.out.strip().isdigit() and int(read.out) >= 1):
            failed.append(f"{table} SELECT: {read.err.strip()} {read.out.strip()}")
    assert failed == []


def test_h16_kroker_system_and_kroker_gateway_write_the_board_task_and_claim_rows(pg):
    # H16 — parts c1 and c2: kroker_system writes a task and a claim; kroker_gateway claims a
    # task, releases the claim (UPDATE), and changes a task's graph (UPDATE).
    steps = [
        ("kroker_system", "INSERT INTO agent.board_task (id, graph) "
         "VALUES ('prh16:1:T1', '{}'), ('prh16:1:T2', '{}')"),
        ("kroker_system", "UPDATE agent.board_task SET graph = '{\"title\": \"s\"}' "
         "WHERE id = 'prh16:1:T1'"),
        ("kroker_system", "INSERT INTO agent.task_claim (id, task_id, claimer, fencing_value, "
         "lease_expires_at) VALUES ('clm16a', 'prh16:1:T1', 'harness', 1, "
         "now() + interval '1 hour')"),
        ("kroker_gateway", "INSERT INTO agent.task_claim (id, task_id, claimer, fencing_value, "
         "lease_expires_at) VALUES ('clm16b', 'prh16:1:T2', 'per16', 1, "
         "now() + interval '1 hour')"),
        ("kroker_gateway", "UPDATE agent.task_claim SET released_at = now() "
         "WHERE id = 'clm16b'"),
        ("kroker_gateway", "UPDATE agent.board_task SET graph = '{\"title\": \"renamed\"}' "
         "WHERE id = 'prh16:1:T2'"),
    ]
    for role, statement in steps:
        probe = pg.sql(statement, role=role)
        assert allowed(probe), f"{role}: {statement}: {probe.err}"
    released = "SELECT count(*) FROM agent.task_claim WHERE id = 'clm16b' AND released_at"
    assert _count(pg, released + " IS NOT NULL") == "1"


def test_h17_kroker_harness_appends_a_session_event_that_kroker_agent_reads(pg):
    # H17 — part c3: kroker_harness INSERTs an agent.session_event; kroker_agent reads it back.
    probe = pg.sql(
        "INSERT INTO agent.session_event (session, at, type, payload) "
        "VALUES ('prh17-s', now(), 'tool', '{\"ok\": true}')",
        role="kroker_harness",
    )
    assert allowed(probe), probe.err
    count = "SELECT count(*) FROM agent.session_event WHERE session = 'prh17-s'"
    assert _count(pg, count, role="kroker_agent") == "1"


def test_h18_the_gateway_ledger_keys_each_principal_operation_and_key_apart(pg):
    # H18 — part d: kroker_gateway writes, reads, updates and deletes gateway.idempotency_key; the
    # same key on another operation, or by another principal, is another row.
    def row(principal: str, operation: str) -> str:
        return (f"('{principal}', '{operation}', 'k18', 'bh18', 'resp18', now(), "
                "now() + interval '1 day')")

    cols = "(principal, operation, key, body_hash, response_ref, created_at, expires_at)"
    rows = ", ".join([row("usr_18a", "op.claim"), row("usr_18a", "op.revert"),
                      row("usr_18b", "op.claim")])
    probe = pg.sql(f"INSERT INTO gateway.idempotency_key {cols} VALUES {rows}",
                   role="kroker_gateway")
    assert allowed(probe), probe.err
    count = "SELECT count(*) FROM gateway.idempotency_key WHERE key = 'k18'"
    assert _count(pg, count, role="kroker_gateway") == "3"
    update = pg.sql(
        "UPDATE gateway.idempotency_key SET response_ref = 'resp18b' "
        "WHERE principal = 'usr_18a' AND operation = 'op.claim' AND key = 'k18'",
        role="kroker_gateway",
    )
    assert allowed(update), update.err
    read = "SELECT response_ref FROM gateway.idempotency_key WHERE principal = 'usr_18a'"
    assert _count(pg, read + " AND operation = 'op.claim'", role="kroker_gateway") == "resp18b"
    delete = pg.sql(
        "DELETE FROM gateway.idempotency_key WHERE principal = 'usr_18b' AND key = 'k18'",
        role="kroker_gateway",
    )
    assert allowed(delete), delete.err
    assert _count(pg, count) == "2"


def test_h19_proposal_and_both_sign_in_tables_take_their_happy_rows(pg):
    # H19 — parts e, f1 and f2: a proposal in each of applied, dismissed and not_measured, a
    # sign_in_session row and a sign_in_request row, all written by kroker_control; a proposal's
    # metrics default to '[]'.
    seed = (
        "INSERT INTO company (company_id, id, name) VALUES ('co_h19', 'co_h19', 'H19');"
        " INSERT INTO person (company_id, id, oidc_subject, email, display_name)"
        " VALUES ('co_h19', 'per_h19', 'sub_h19', 'h19@example.invalid', 'H19');"
        " INSERT INTO project (company_id, id, name) VALUES ('co_h19', 'prj_h19', 'H19');"
        " INSERT INTO definition (company_id, id, kind, name, scope)"
        " VALUES ('co_h19', 'def_h19', 'pipeline', 'H19', 'project');"
        " INSERT INTO definition_version (company_id, id, definition, scope, content_sha, body,"
        " saved_by, created_at) VALUES ('co_h19', 'dv_h19', 'def_h19', 'project', 'sha19', '{}',"
        " 'per_h19', now());"
    )
    seeded = pg.sql(seed)
    assert allowed(seeded), seeded.err
    proposal = (
        "INSERT INTO proposal (company_id, id, project, definition, state, definition_change,"
        " applied_version, dismissed_by, dismissed_at) VALUES"
        " ('co_h19', 'prp_h19a', 'prj_h19', 'def_h19', 'not_measured', 'ref:h19a', NULL,"
        " NULL, NULL),"
        " ('co_h19', 'prp_h19b', 'prj_h19', 'def_h19', 'applied', 'ref:h19b', 'dv_h19', NULL,"
        " NULL),"
        " ('co_h19', 'prp_h19c', 'prj_h19', 'def_h19', 'dismissed', 'ref:h19c', NULL,"
        " 'per_h19', now())"
    )
    session = (
        "INSERT INTO sign_in_session (company_id, token_hash, person, csrf_hash, created_at,"
        " expires_at, revoked_at, last_seen_at) VALUES ('co_h19', 'th_h19', 'per_h19', 'ch_h19',"
        " now(), now() + interval '1 day', NULL, now())"
    )
    request = (
        "INSERT INTO sign_in_request (company_id, state_hash, code_verifier, nonce, return_to,"
        " created_at, expires_at) VALUES ('co_h19', 'sh_h19', 'verifier19', 'nonce19', '/home',"
        " now(), now() + interval '10 minutes')"
    )
    for statement in (proposal, session, request):
        probe = pg.sql(statement, role="kroker_control")
        assert allowed(probe), f"{statement[:40]}: {probe.err}"
    assert _count(pg, "SELECT count(*) FROM proposal WHERE company_id = 'co_h19'") == "3"
    assert _count(pg, "SELECT metrics::text FROM proposal WHERE id = 'prp_h19a'") == "[]"
    assert _count(pg, "SELECT count(*) FROM sign_in_session WHERE token_hash = 'th_h19'") == "1"
    assert _count(pg, "SELECT count(*) FROM sign_in_request WHERE state_hash = 'sh_h19'") == "1"


# fmt: on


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


# C07 — the schema privileges of the six roles on the five schemas, as measured: 30 cells, 14 USAGE
# (CR-P3-01 §5.1); CREATE is held on none (M7).
def test_c07_the_schema_privileges_are_the_measured_thirty(pg):
    probe = pg.sql(
        "select r || ' ' || s || ' usage=' || has_schema_privilege(r, s, 'USAGE')::text || "
        "' create=' || has_schema_privilege(r, s, 'CREATE')::text from unnest(array["
        "'kroker_control','kroker_agent','kroker_gateway','kroker_harness','kroker_system',"
        "'kroker_secrets']) as r cross join unnest(array['public','agent','system','secrets',"
        "'gateway']) as s order by 1"
    )
    assert allowed(probe), probe.err
    assert probe.out.splitlines() == [
        "kroker_agent agent usage=true create=false",
        "kroker_agent gateway usage=false create=false",
        "kroker_agent public usage=true create=false",
        "kroker_agent secrets usage=false create=false",
        "kroker_agent system usage=false create=false",
        "kroker_control agent usage=false create=false",
        "kroker_control gateway usage=false create=false",
        "kroker_control public usage=true create=false",
        "kroker_control secrets usage=false create=false",
        "kroker_control system usage=false create=false",
        "kroker_gateway agent usage=true create=false",
        "kroker_gateway gateway usage=true create=false",
        "kroker_gateway public usage=true create=false",
        "kroker_gateway secrets usage=false create=false",
        "kroker_gateway system usage=true create=false",
        "kroker_harness agent usage=true create=false",
        "kroker_harness gateway usage=false create=false",
        "kroker_harness public usage=true create=false",
        "kroker_harness secrets usage=false create=false",
        "kroker_harness system usage=false create=false",
        "kroker_secrets agent usage=false create=false",
        "kroker_secrets gateway usage=false create=false",
        "kroker_secrets public usage=true create=false",
        "kroker_secrets secrets usage=true create=false",
        "kroker_secrets system usage=false create=false",
        "kroker_system agent usage=true create=false",
        "kroker_system gateway usage=false create=false",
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
        "where a.attacl is not null "
        "and n.nspname in ('public','agent','system','secrets','gateway')",
    ):
        probe = pg.sql(query)
        assert allowed(probe), probe.err
        assert probe.out.strip() == "0", query


# C09 — the six roles are no superuser, create no database or role, and cannot log in (M9).
def test_c09_the_six_roles_hold_no_attribute(pg):
    probe = pg.sql(
        "select rolname || ' ' || rolsuper || ' ' || rolcreatedb || ' ' || rolcreaterole "
        "|| ' ' || rolcanlogin from pg_roles where starts_with(rolname, 'kroker_') order by 1"
    )
    assert allowed(probe), probe.err
    assert probe.out.splitlines() == [
        f"kroker_{name} false false false false"
        for name in ("agent", "control", "gateway", "harness", "secrets", "system")
    ]


# C10 — CREATE is held on no schema: a table is refused to the roles that write beside it (M7).
def test_c10_no_kroker_role_creates_a_table_in_a_schema(pg):
    for schema, role in (
        ("system", "kroker_agent"),
        ("system", "kroker_system"),
        ("agent", "kroker_agent"),
        ("agent", "kroker_gateway"),
        ("gateway", "kroker_gateway"),
        ("agent", "kroker_harness"),
    ):
        probe = pg.sql(f"CREATE TABLE {schema}.probe_x (i integer)", role=role)
        assert refused(probe), f"{role} {schema}: exit {probe.code} {probe.err}"


# C11 — the zones read apart: secrets, agent and the new gateway ledger are closed to other zones'
# roles.
def test_c11_the_zones_read_apart(pg):
    for table, role in (
        ("secrets.secret", "kroker_agent"),
        ("agent.board_task", "kroker_secrets"),
        ("agent.board_task", "kroker_control"),
        ("gateway.idempotency_key", "kroker_agent"),
        ("gateway.idempotency_key", "kroker_system"),
        ("gateway.idempotency_key", "kroker_harness"),
        ("gateway.idempotency_key", "kroker_control"),
        ("agent.session_event", "kroker_harness"),
        ("agent.board_task", "kroker_harness"),
        ("system.task_state", "kroker_agent"),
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


# --- T102 (CR-P3-01): C13-C18, the refusals of every approved part. Each row's ids carry its own
# prefix, so no row collides with H14-H19 on the shared container.


def select(q: str) -> str:
    return f"SELECT count(*) FROM {q}"


def violates(probe, name: str) -> bool:
    """A refusal by the constraint `name`: a CHECK, a key, a foreign key or a NOT NULL column."""
    return probe.code == 1 and "violates" in probe.err and name in probe.err


def _seed(pg, tag: str) -> None:
    """A company, a person, a project and a definition with one version: C17's and C18's parents."""
    seed = (
        f"INSERT INTO company (company_id, id, name) VALUES ('co_{tag}', 'co_{tag}', '{tag}');"
        f" INSERT INTO person (company_id, id, oidc_subject, email, display_name)"
        f" VALUES ('co_{tag}', 'per_{tag}', 'sub_{tag}', '{tag}@example.invalid', '{tag}');"
        f" INSERT INTO project (company_id, id, name) VALUES ('co_{tag}', 'prj_{tag}', '{tag}');"
        f" INSERT INTO definition (company_id, id, kind, name, scope)"
        f" VALUES ('co_{tag}', 'def_{tag}', 'pipeline', '{tag}', 'project');"
        f" INSERT INTO definition_version (company_id, id, definition, scope, content_sha, body,"
        f" saved_by, created_at) VALUES ('co_{tag}', 'dv_{tag}', 'def_{tag}', 'project',"
        f" 'sha_{tag}', '{{}}', 'per_{tag}', now());"
    )
    seeded = pg.sql(seed)
    assert allowed(seeded), seeded.err


# C13 — part b: a malformed agent.board_task.id is refused by board_task_id_shape: the bare task, a
# missing part, an empty project, task or plan version, a sign, a space and a tab.
def test_c13_a_malformed_board_id_is_refused_by_its_shape(pg):
    bad = [
        "t1", "prc13_a:1", ":1:T1", "prc13_a:1:", "prc13_a:v1:T1", "prc13_a:-1:T1",
        "prc13 a:1:T1", "prc13_a:1:T 1", "prc13_a:1:T\t1",
    ]  # fmt: skip
    failed = []
    for ident in bad:
        statement = f"INSERT INTO agent.board_task (id, graph) VALUES ('{ident}', '{{}}')"
        probe = pg.sql(statement, role="kroker_agent")
        if not violates(probe, "board_task_id_shape"):
            failed.append(f"{ident!r}: exit {probe.code} ({probe.err.strip()})")
    assert failed == []


# C14 — part a: a system.* status or authority outside its list, and a duplicate version, are
# refused; kroker_agent and kroker_gateway write none of the twelve tables (the gateway reads them).
def test_c14_the_system_tables_refuse_bad_values_duplicates_and_outside_writers(pg):
    bad = (
        (
            "INSERT INTO system.task_state (task_id, project, plan_version, run_id, status,"
            " authoritative_status, updated_at) VALUES ('prc14:1:T1', 'prc14', 1, 'run14', 'bogus',"
            " 'done', now())",
            "task_state_status",
        ),
        (
            "INSERT INTO system.task_state (task_id, project, plan_version, run_id, status,"
            " authoritative_status, updated_at) VALUES ('prc14:1:T2', 'prc14', 1, 'run14',"
            " 'in_progress', 'bogus', now())",
            "task_state_authoritative",
        ),
        (
            "INSERT INTO system.board_event (project, subject, actor, authority, from_status,"
            " to_status, at) VALUES ('prc14', 'prc14:1:T1', 'kroker', 'maybe', NULL, NULL, now())",
            "board_event_authority",
        ),
    )
    failed = []
    for statement, name in bad:
        probe = pg.sql(statement, role="kroker_system")
        if not violates(probe, name):
            failed.append(f"{name}: exit {probe.code} ({probe.err.strip()})")
    version = (
        "INSERT INTO system.board_artifact_version (project, key, n, run_id, sha256, uri,"
        " supersedes, created_at) VALUES ('prc14', 'doc', 1, 'run14', 'sha14', 'mem://doc/1',"
        " NULL, now())"
    )
    first = pg.sql(version, role="kroker_system")
    assert allowed(first), first.err
    twice = pg.sql(version, role="kroker_system")
    if not violates(twice, "board_artifact_version_one"):
        failed.append(f"duplicate version: exit {twice.code} ({twice.err.strip()})")
    new = [table for table, _, _ in H15_ROWS]
    for statement in (select, insert, lambda q: update(q, pg.plain_column(q)), delete, truncate):
        failed += _unrefused(pg, "kroker_agent", new, statement)
    for statement in (insert, lambda q: update(q, pg.plain_column(q)), delete, truncate):
        failed += _unrefused(pg, "kroker_gateway", new, statement)
    assert failed == []


# C15 — parts c1 to c3: the grants stop where they should; kroker_harness reaches nothing it is not
# given, on agent or any other schema.
def test_c15_the_board_claim_and_session_grants_stop_where_they_should(pg):
    failed = _unrefused(pg, "kroker_gateway", ["agent.board_task"], insert)
    failed += _unrefused(pg, "kroker_gateway", ["agent.board_task"], delete)
    failed += _unrefused(pg, "kroker_gateway", ["agent.task_claim"], delete)
    failed += _unrefused(pg, "kroker_gateway", ["agent.task_claim"], truncate)
    failed += _unrefused(pg, "kroker_system", ["agent.board_task", "agent.task_claim"], delete)
    session = ["agent.session_event"]
    for statement in (
        select,
        lambda q: update(q, pg.plain_column(q)),
        delete,
        truncate,
    ):
        failed += _unrefused(pg, "kroker_harness", session, statement)
    walked = ["agent.board_task"] + _of(pg, "system", "secrets", "gateway", "public")
    failed += _unrefused(pg, "kroker_harness", walked, select)
    failed += _unrefused(pg, "kroker_harness", walked, insert)
    assert failed == []


# C16 — part d: the ledger's key is (principal, operation, key), and only kroker_gateway reaches it.
def test_c16_the_ledger_key_is_unique_and_only_the_gateway_reaches_it(pg):
    write = (
        "INSERT INTO gateway.idempotency_key (principal, operation, key, body_hash, response_ref,"
        " created_at, expires_at) VALUES ('usr_c16', 'op.claim', 'k16', 'bh16', 'resp16', now(),"
        " now() + interval '1 day')"
    )
    first = pg.sql(write, role="kroker_gateway")
    assert allowed(first), first.err
    twice = pg.sql(write, role="kroker_gateway")
    assert violates(twice, "idempotency_key_pkey"), twice.err
    failed = []
    for role in ("kroker_control", "kroker_agent", "kroker_system", "kroker_secrets"):
        failed += _unrefused(pg, role, ["gateway.idempotency_key"], select)
        failed += _unrefused(pg, role, ["gateway.idempotency_key"], insert)
        failed += _unrefused(pg, role, ["gateway.idempotency_key"], delete)
    failed += _unrefused(pg, "kroker_harness", ["gateway.idempotency_key"], select)
    failed += _unrefused(pg, "kroker_harness", ["gateway.idempotency_key"], insert)
    assert failed == []


# C17 — part e: a proposal refuses a NULL definition_change, an id that its state does not carry or
# carries wrongly, and a dangling applied_version or dismissed_by.
def test_c17_a_proposal_refuses_a_missing_or_stray_id_and_a_dangling_one(pg):
    _seed(pg, "c17")
    head = (
        "INSERT INTO proposal (company_id, id, project, definition, state, definition_change,"
        " applied_version, dismissed_by, dismissed_at) VALUES "
    )
    cases = (
        (
            "('co_c17', 'prp_c17a', 'prj_c17', 'def_c17', 'not_measured', NULL, NULL, NULL, NULL)",
            "definition_change",
        ),
        (
            "('co_c17', 'prp_c17b', 'prj_c17', 'def_c17', 'applied', 'ref', NULL, NULL, NULL)",
            "proposal_applied",
        ),
        (
            "('co_c17', 'prp_c17c', 'prj_c17', 'def_c17', 'not_measured', 'ref', 'dv_c17',"
            " NULL, NULL)",
            "proposal_applied",
        ),
        (
            "('co_c17', 'prp_c17d', 'prj_c17', 'def_c17', 'dismissed', 'ref', NULL, NULL, NULL)",
            "proposal_dismissed",
        ),
        (
            "('co_c17', 'prp_c17e', 'prj_c17', 'def_c17', 'not_measured', 'ref', NULL, 'per_c17',"
            " now())",
            "proposal_dismissed",
        ),
        (
            "('co_c17', 'prp_c17f', 'prj_c17', 'def_c17', 'applied', 'ref', 'dv_missing',"
            " NULL, NULL)",
            "proposal_company_id_applied_version_fkey",
        ),
        (
            "('co_c17', 'prp_c17g', 'prj_c17', 'def_c17', 'dismissed', 'ref', NULL, 'per_missing',"
            " now())",
            "proposal_company_id_dismissed_by_fkey",
        ),
    )
    failed = []
    for row, name in cases:
        probe = pg.sql(head + row, role="kroker_control")
        if not violates(probe, name):
            failed.append(f"{name}: exit {probe.code} ({probe.err.strip()})")
    assert failed == []


# C18 — parts f1 and f2: sign_in_session refuses a stranger and a repeated key, a person it still
# names cannot be deleted, a repeated sign-in request is refused, and only kroker_control reaches
# the two tables.
def test_c18_the_sign_in_tables_refuse_strangers_repeats_and_outside_readers(pg):
    _seed(pg, "c18")
    session = (
        "INSERT INTO sign_in_session (company_id, token_hash, person, csrf_hash, created_at,"
        " expires_at, revoked_at, last_seen_at) VALUES ('co_c18', '{token}', '{person}', 'ch_c18',"
        " now(), now() + interval '1 day', NULL, now())"
    )
    failed = []
    stranger = pg.sql(session.format(token="th_c18a", person="per_missing18"), "kroker_control")
    if not violates(stranger, "sign_in_session_company_id_person_fkey"):
        failed.append(f"stranger: exit {stranger.code} ({stranger.err.strip()})")
    held = pg.sql(session.format(token="th_c18b", person="per_c18"), role="kroker_control")
    assert allowed(held), held.err
    repeat = pg.sql(session.format(token="th_c18b", person="per_c18"), role="kroker_control")
    if not violates(repeat, "sign_in_session_pkey"):
        failed.append(f"repeat session: exit {repeat.code} ({repeat.err.strip()})")
    dedicated = pg.sql(
        "INSERT INTO person (company_id, id, oidc_subject, email, display_name) VALUES"
        " ('co_c18', 'per_c18b', 'sub_c18b', 'c18b@example.invalid', 'C18B')",
        role="kroker_control",
    )
    assert allowed(dedicated), dedicated.err
    named = pg.sql(session.format(token="th_c18c", person="per_c18b"), role="kroker_control")
    assert allowed(named), named.err
    gone = pg.sql(
        "DELETE FROM person WHERE company_id = 'co_c18' AND id = 'per_c18b'", role="kroker_control"
    )
    if not violates(gone, "sign_in_session_company_id_person_fkey"):
        failed.append(f"delete named person: exit {gone.code} ({gone.err.strip()})")
    assert _count(pg, "SELECT count(*) FROM person WHERE id = 'per_c18b'") == "1"
    request = (
        "INSERT INTO sign_in_request (company_id, state_hash, code_verifier, nonce, return_to,"
        " created_at, expires_at) VALUES ('co_c18', 'sh_c18', 'verifier18', 'nonce18', '/home',"
        " now(), now() + interval '10 minutes')"
    )
    first = pg.sql(request, role="kroker_control")
    assert allowed(first), first.err
    again = pg.sql(request, role="kroker_control")
    if not violates(again, "sign_in_request_pkey"):
        failed.append(f"repeat request: exit {again.code} ({again.err.strip()})")
    walked = ["sign_in_session", "sign_in_request"]
    for role in ("kroker_agent", "kroker_gateway", "kroker_system", "kroker_secrets"):
        failed += _unrefused(pg, role, walked, select)
        failed += _unrefused(pg, role, walked, insert)
    failed += _unrefused(pg, "kroker_harness", walked, select)
    failed += _unrefused(pg, "kroker_harness", walked, insert)
    assert failed == []
