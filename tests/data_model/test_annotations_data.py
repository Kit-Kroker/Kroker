"""The data store's annotations and the roles: `docs/data-model/data.sql` and `roles.sql`.

This file pins the extension of `tests/data_model/annotations.py` against the T040 contract
(`.workspace/tmp/2026-11-28-p7-T040-contract.md`), Part D's happy rows H01-H16: the qualified
line grammar of the data DDL (D3'), the design's data store read mechanically (D5'), the checks
on the DDL (every column tagged `A`, every table in the design, every schema created above it -
D6', D7'), and the roles file's grammar and checks (D5'', D6'', D7''): system and secrets are
written by no agent role (AS-PLT-08; ADR-32; R-16), and the roles are the design's. H01-H16
are written by qa-happy (T040); the refusals (C01-C18) are written by qa-chaos in this same file,
after these rows. T102 lands CR-P3-01 (v1.1.0): thirty-five tables in four schemas, six roles,
and `kroker_harness` among the agent roles (C19). The helper's names are imported inside each
test, never at the top of the file,
so that red is one failure per test, each with its type.
"""

DD = """# fixture - a design

## Control store (fixture)

| Table | Class | Key fields | Invariants (spec) |
|---|---|---|---|
| widget | D | wdg_ id, name | not this section |

## Data store (fixture)

### Schema `agent` (fixture)

| Table | Class | Invariants |
|---|---|---|
| board_task | A | task graph |
| brain_note | A | note |

### Schema `vault` (fixture)

| Table | Class | Invariants |
|---|---|---|
| secret | A | name, value |

## Database roles (`roles.sql` - fixture)

| Role | Store | Grants |
|---|---|---|
| kroker_agent | data | reads and writes agent |
| kroker_system | data | reads agent, writes vault |
| kroker_vault | vault | vault only |
"""

DG = """-- a fixture: three tables in two schemas
CREATE SCHEMA agent;
CREATE TABLE agent.board_task (
    project text NOT NULL, -- class:A
    id text NOT NULL, -- class:A
    graph text NOT NULL, -- class:A
    PRIMARY KEY (project, id)
);
CREATE TABLE agent.brain_note (
    project text NOT NULL, -- class:A
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:A
    note text NOT NULL, -- class:A
    -- a comment line inside the body
    "limit" integer NOT NULL DEFAULT 0, -- class:A
    CONSTRAINT brain_note_one UNIQUE (project, id, note)
);
CREATE UNIQUE INDEX brain_note_limit_idx ON agent.brain_note (project, "limit");
CREATE SCHEMA vault;
CREATE TABLE vault.secret (
    name text PRIMARY KEY, -- class:A
    value text NOT NULL -- class:A
);
"""

RG = """-- a fixture: three roles and their grants
CREATE ROLE kroker_agent NOLOGIN;
CREATE ROLE kroker_system NOLOGIN;
CREATE ROLE kroker_vault NOLOGIN;
GRANT USAGE ON SCHEMA agent TO kroker_agent;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA agent TO kroker_agent;
GRANT SELECT ON ALL TABLES IN SCHEMA agent TO kroker_system;
GRANT USAGE ON SCHEMA vault TO kroker_vault;
GRANT ALL ON ALL TABLES IN SCHEMA vault TO kroker_vault;
GRANT SELECT ON ALL TABLES IN SCHEMA vault TO kroker_system;
"""

# The fixture parameters: the agent roles, the protected schema and the writers of it.
FP = {"agent_roles": ("kroker_agent",), "protected": ("vault",), "writers": ("kroker_vault",)}


def _annotations():
    """The data store's annotation helper, imported inside each test: red is one failure each."""
    from tests.data_model import annotations

    return annotations


def _edit(text: str, number: int, line: str | None, *, after: bool = False) -> str:
    """The fixture with line `number` (counted from 1) replaced by `line`, or with `line` inserted
    after it; a `line` of None removes it. The result ends in one newline."""
    lines = text.splitlines()
    if line is None:
        del lines[number - 1]
    elif after:
        lines.insert(number, line)
    else:
        lines[number - 1] = line
    return "\n".join(lines) + "\n"


# H01 — D3': the qualified reader's three tables, by name and by the line of their CREATE TABLE.
def test_h01_the_qualified_fixture_has_three_tables_at_their_lines():
    annotations = _annotations()
    tables = annotations.parse_sql(DG, qualified=True)
    assert [(table.name, table.line) for table in tables] == [
        ("agent.board_task", 3),
        ("agent.brain_note", 9),
        ("vault.secret", 19),
    ]


# H02 — D3': board_task's columns; the PRIMARY KEY line 7 is no column.
def test_h02_board_tasks_columns_skip_the_primary_key_line():
    annotations = _annotations()
    board_task = annotations.parse_sql(DG, qualified=True)[0]
    assert [(c.name, c.cls, c.line) for c in board_task.columns] == [
        ("project", "A", 4),
        ("id", "A", 5),
        ("graph", "A", 6),
    ]


# H03 — D3': brain_note's columns; the comment line 13 is skipped, the quoted name is read bare,
# and lines 15 and 16 are no columns.
def test_h03_brain_notes_columns_read_the_quoted_name_bare_and_skip_its_constraints():
    annotations = _annotations()
    brain_note = annotations.parse_sql(DG, qualified=True)[1]
    assert [(c.name, c.cls, c.line) for c in brain_note.columns] == [
        ("project", "A", 10),
        ("id", "A", 11),
        ("note", "A", 12),
        ("limit", "A", 14),
    ]


# H04 — D3': secret's columns; a column constraint on a column line is read, and the last column
# has no comma.
def test_h04_secrets_columns_read_past_a_column_constraint():
    annotations = _annotations()
    secret = annotations.parse_sql(DG, qualified=True)[2]
    assert [(c.name, c.cls, c.line) for c in secret.columns] == [
        ("name", "A", 20),
        ("value", "A", 21),
    ]


# H05 — D3' (Amendment 1): the bare reader, with the keyword `qualified=False`, gives no table from
# the qualified fixture, and so does the one-argument call.
def test_h05_the_bare_reader_gives_no_table_from_a_qualified_fixture():
    annotations = _annotations()
    assert annotations.parse_sql(DG, qualified=False) == []
    assert annotations.parse_sql(DG) == []


# H06 — D5', D5'': the fixture design by both readers: the data tables by schema and key, and the
# roles in row order; widget, in another section, is not read.
def test_h06_the_fixture_design_by_both_readers():
    annotations = _annotations()
    from tests.data_model.annotations import design_roles, parse_data_design

    assert parse_data_design(DD) == {
        "agent.board_task": annotations.Design(15, "A", {}, []),
        "agent.brain_note": annotations.Design(16, "A", {}, []),
        "vault.secret": annotations.Design(22, "A", {}, []),
    }
    assert design_roles(DD) == ["kroker_agent", "kroker_system", "kroker_vault"]


# H07 — D4', D6', D7': the clean data pair has no findings.
def test_h07_the_clean_data_pair_has_no_findings():
    _annotations()
    from tests.data_model.annotations import data_findings

    assert data_findings(DG, DD) == []


# H08 — D4', D6'': the clean roles pair has no findings, with the fixture parameters.
def test_h08_the_clean_roles_pair_has_no_findings():
    _annotations()
    from tests.data_model.annotations import roles_findings

    assert roles_findings(RG, DD, **FP) == []


# H09 — D5'': the nine statements of the roles fixture, as the grammar reads them, in file order.
def test_h09_the_nine_statements_are_read_as_grants():
    _annotations()
    from tests.data_model.annotations import Grant, parse_grants

    grant = Grant
    assert parse_grants(RG) == [
        grant(2, "role", (), "", ("kroker_agent",)),
        grant(3, "role", (), "", ("kroker_system",)),
        grant(4, "role", (), "", ("kroker_vault",)),
        grant(5, "schema", ("USAGE",), "agent", ("kroker_agent",)),
        grant(6, "tables", ("SELECT", "INSERT", "UPDATE"), "agent", ("kroker_agent",)),
        grant(7, "tables", ("SELECT",), "agent", ("kroker_system",)),
        grant(8, "schema", ("USAGE",), "vault", ("kroker_vault",)),
        grant(9, "tables", ("ALL",), "vault", ("kroker_vault",)),
        grant(10, "tables", ("SELECT",), "vault", ("kroker_system",)),
    ]


# H10 — D5', D8': the real design, counted: 22 data tables, first and last by name, every letter A,
# by schema 12, 9 and 1; and the five roles in the design's row order.
def test_h10_the_real_design_has_35_tables_six_roles_and_one_d_table():
    annotations = _annotations()
    from tests.data_model.annotations import design_roles, parse_data_design

    design = parse_data_design(annotations.DESIGN.read_text(encoding="utf-8"))
    assert len(design) == 35
    assert list(design)[0] == "agent.board_task"
    assert list(design)[-1] == "gateway.idempotency_key"
    assert {row.letter for row in design.values()} == {"A", "D"}
    assert {k for k, row in design.items() if row.letter == "D"} == {"gateway.idempotency_key"}
    schemas = [key.split(".")[0] for key in design]
    assert {name: schemas.count(name) for name in ("agent", "system", "secrets", "gateway")} == {
        "agent": 12,
        "system": 21,
        "secrets": 1,
        "gateway": 1,
    }
    roles = design_roles(annotations.DESIGN.read_text(encoding="utf-8"))
    assert roles == [
        "kroker_control",
        "kroker_agent",
        "kroker_gateway",
        "kroker_system",
        "kroker_secrets",
        "kroker_harness",
    ]


# H11 — D4': the real data pair has no findings: data.sql against the real design.
def test_h11_the_real_data_pair_has_no_findings():
    _annotations()
    from tests.data_model.annotations import real_data_findings

    assert real_data_findings() == []


# H12 — D4'', D6'': the real roles have no findings: roles.sql against the real design, with the
# defaults.
def test_h12_the_real_roles_have_no_findings():
    _annotations()
    from tests.data_model.annotations import real_roles_findings

    assert real_roles_findings() == []


# H13 — D6'' (ii): a write on the protected schema, by each of the three kinds; only the write
# privileges are named.
def test_h13_a_write_on_the_protected_schema_by_each_kind():
    _annotations()
    from tests.data_model.annotations import roles_findings

    cases = (
        (
            "GRANT INSERT ON SCHEMA vault TO kroker_agent;",
            ["L8: kroker_agent is granted INSERT on vault"],
        ),
        (
            "GRANT SELECT, UPDATE ON ALL TABLES IN SCHEMA vault TO kroker_agent;",
            ["L8: kroker_agent is granted UPDATE on vault.*"],
        ),
        (
            "GRANT DELETE ON TABLE vault.secret TO kroker_agent;",
            ["L8: kroker_agent is granted DELETE on vault.secret"],
        ),
    )
    for statement, expected in cases:
        text = _edit(RG, 7, statement, after=True)
        assert roles_findings(text, DD, **FP) == expected, statement


# H14 — D6'' (ii): a write to PUBLIC on the protected schema is a finding for every agent role.
def test_h14_a_write_granted_to_public_is_a_finding():
    _annotations()
    from tests.data_model.annotations import roles_findings

    text = _edit(RG, 7, "GRANT INSERT ON ALL TABLES IN SCHEMA vault TO PUBLIC;", after=True)
    assert roles_findings(text, DD, **FP) == ["L8: PUBLIC is granted INSERT on vault.*"]


# H15 — D6'' (iii): a direct membership of a protected writer's role, granted to an agent role, is
# a finding; the membership line is read.
def test_h15_a_direct_membership_of_a_protected_writer_is_a_finding():
    _annotations()
    from tests.data_model.annotations import Grant, parse_grants, roles_findings

    text = _edit(RG, 10, "GRANT kroker_vault TO kroker_agent;", after=True)
    assert roles_findings(text, DD, **FP) == ["L11: kroker_agent is made a member of kroker_vault"]
    assert Grant(11, "membership", (), "kroker_vault", ("kroker_agent",)) in parse_grants(text)


# H16 — D6'' (ii): the reads on the protected schema are not findings: "written" is the rule.
def test_h16_the_reads_are_not_findings():
    _annotations()
    from tests.data_model.annotations import roles_findings

    for statement in (
        "GRANT SELECT ON ALL TABLES IN SCHEMA vault TO kroker_agent;",
        "GRANT USAGE ON SCHEMA vault TO kroker_agent;",
        "GRANT SELECT ON TABLE vault.secret TO kroker_agent;",
    ):
        text = _edit(RG, 7, statement, after=True)
        assert roles_findings(text, DD, **FP) == [], statement


# --- T040: C01–C18, written by qa-chaos ---


# The line findings' fixed words (T039's D3; D6'' for roles.sql).
NEITHER = "a statement that is neither a CREATE TABLE line nor a one-line CREATE INDEX"
NOT_CREATE = (
    "a CREATE TABLE line that is not the grammar's "
    "(CREATE TABLE <name> (), its body opening on the line)"
)
NO_TAG = "a column line without its tag"
NOT_ROLES = (
    "a statement that is not the roles grammar's "
    "(CREATE ROLE, GRANT, REVOKE - one line, upper-case keywords)"
)
# H09's nine statements, as plain rows of Grant's fields.
NINE = [
    (2, "role", (), "", ("kroker_agent",)),
    (3, "role", (), "", ("kroker_system",)),
    (4, "role", (), "", ("kroker_vault",)),
    (5, "schema", ("USAGE",), "agent", ("kroker_agent",)),
    (6, "tables", ("SELECT", "INSERT", "UPDATE"), "agent", ("kroker_agent",)),
    (7, "tables", ("SELECT",), "agent", ("kroker_system",)),
    (8, "schema", ("USAGE",), "vault", ("kroker_vault",)),
    (9, "tables", ("ALL",), "vault", ("kroker_vault",)),
    (10, "tables", ("SELECT",), "vault", ("kroker_system",)),
]
# C03's four lines: a table the design lacks.
EXTRA = ("", "CREATE TABLE agent.extra (", "    id text NOT NULL, -- class:A", ");")


def _after(text: str, number: int, *lines: str) -> str:
    """The fixture with `lines` inserted, in their order, after its line `number`."""
    for offset, line in enumerate(lines):
        text = _edit(text, number + offset, line, after=True)
    return text


def _swap(text: str, first: int, second: int) -> str:
    """The fixture with the two numbered lines in each other's places."""
    lines = text.splitlines()
    one, two = lines[first - 1], lines[second - 1]
    return _edit(_edit(text, first, two), second, one)


def _at(number: int, form: str, line: str) -> str:
    return f"L{number}: {form}: {line.strip()}"


def _missing(table: str, line: int) -> str:
    return f"{table} is in the design (data-model.md:{line}) and not in the DDL"


def _uncreated(role: str, line: int) -> str:
    return f"{role} is in the design (data-model.md:{line}) and not created"


def _no_schema(line: int, table: str) -> str:
    return f"L{line}: the table {table} stands in a schema no line above it creates"


def _respaced(text: str) -> str:
    """Body lines behind a tab with two spaces after a tag; statement lines two spaces in."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("CREATE ") or line == ");":
            inside = line.startswith("CREATE TABLE")
            line = "  " + line
        elif inside:
            line = "\t" + line.strip() + ("  " if "-- class:" in line else "")
        out.append(line)
    return "\n".join(out) + "\n"


# C01 — D3', D7': a column line with no comment is the third form, and nothing cascades.
def test_c01_a_column_line_without_its_tag_is_the_one_finding():
    _annotations()
    from tests.data_model.annotations import data_findings

    line = "    note text NOT NULL,"
    assert data_findings(_edit(DG, 12, line), DD) == [_at(12, NO_TAG, line)]


# C02 — D3' (b'), D7': a bare CREATE TABLE opens nothing in the qualified grammar.
def test_c02_a_bare_create_table_opens_nothing_in_the_qualified_grammar():
    _annotations()
    from tests.data_model.annotations import data_findings

    line = "CREATE TABLE brain_note ("
    orphans = [_at(n, NEITHER, DG.splitlines()[n - 1]) for n in (10, 11, 12, 14, 15, 16)]
    assert data_findings(_edit(DG, 9, line), DD) == [
        _at(9, NOT_CREATE, line),
        *orphans,
        _missing("agent.brain_note", 16),
    ]


# C03 — D6': a table the design lacks is the tenth form alone.
def test_c03_a_table_the_design_lacks_is_the_one_finding():
    _annotations()
    from tests.data_model.annotations import data_findings

    sql = _after(DG, 22, *EXTRA)
    assert data_findings(sql, DD) == ["L24: agent.extra is in the DDL and not in the design"]


# C04 — D6': a table of the design that the DDL lacks is the fifteenth form.
def test_c04_a_table_the_ddl_lacks_is_the_fifteenth_form():
    _annotations()
    from tests.data_model.annotations import data_findings

    sql = DG
    for _ in range(18, 23):
        sql = _edit(sql, 18, None)
    assert data_findings(sql, DD) == [_missing("vault.secret", 22)]


# C05 — D6' (the sixteenth form), D3' (c): a schema counts only when a statement above creates it.
def test_c05_a_schema_no_statement_above_creates_is_a_finding():
    _annotations()
    from tests.data_model.annotations import data_findings

    for sql, expected in (
        (
            _edit(DG, 2, None),
            [_no_schema(2, "agent.board_task"), _no_schema(8, "agent.brain_note")],
        ),
        (
            _swap(DG, 2, 3),
            [_at(3, NO_TAG, "CREATE SCHEMA agent;"), _no_schema(9, "agent.brain_note")],
        ),
    ):
        assert data_findings(sql, DD) == expected, sql


# C06 — D3' (b'): a CREATE SCHEMA line in any other form is the first form and creates nothing.
def test_c06_a_schema_statement_not_the_grammars_creates_nothing():
    _annotations()
    from tests.data_model.annotations import data_findings

    for line in (
        "CREATE SCHEMA IF NOT EXISTS vault;",
        "create schema vault;",
        "CREATE SCHEMA vault",
        "CREATE SCHEMA vault AUTHORIZATION kroker_vault;",
    ):
        assert data_findings(_edit(DG, 18, line), DD) == [
            _at(18, NEITHER, line),
            _no_schema(19, "vault.secret"),
        ], line


# C07 — D6': a column tagged other than its table's letter is the seventeenth form.
def test_c07_a_column_tagged_other_than_its_tables_letter_is_a_finding():
    _annotations()
    from tests.data_model.annotations import data_findings

    sql = _edit(DG, 12, "    note text NOT NULL, -- class:D")
    assert data_findings(sql, DD) == [
        "L12: agent.brain_note.note is tagged D; the design gives the table class A "
        "(data-model.md:16)"
    ]


# C08 — D3' (d, e): an unclosed body and a second body of a qualified table.
def test_c08_a_body_never_closed_and_a_table_created_twice():
    _annotations()
    from tests.data_model.annotations import data_findings

    again = ("", "CREATE TABLE agent.board_task (", "    project text NOT NULL, -- class:A", ");")
    for sql, expected in (
        (_edit(DG, 22, None), "L19: the body of vault.secret is never closed"),
        (_after(DG, 22, *again), "L24: the table agent.board_task is created twice (first at L3)"),
    ):
        assert data_findings(sql, DD) == [expected], expected


# C09 — D7': table by table in file order, the schema's finding before the columns'.
def test_c09_findings_across_tables_come_in_file_order():
    _annotations()
    from tests.data_model.annotations import data_findings

    # The line numbers of the two changes are the fixture's own: line 2 is removed after them.
    sql = _edit(DG, 12, "    note text NOT NULL, -- class:D")
    sql = _edit(sql, 21, "    value text NOT NULL -- class:B")
    sql = _edit(sql, 2, None)
    sql = _after(sql, len(sql.splitlines()), *EXTRA)
    assert data_findings(sql, DD) == [
        _no_schema(2, "agent.board_task"),
        _no_schema(8, "agent.brain_note"),
        "L11: agent.brain_note.note is tagged D; the design gives the table class A "
        "(data-model.md:16)",
        "L20: vault.secret.value is tagged B; the design gives the table class A "
        "(data-model.md:22)",
        "L23: agent.extra is in the DDL and not in the design",
    ]


# C10 — D5'', D7'': a line that is none of the eight statements is the first form alone.
def test_c10_a_line_the_roles_grammar_refuses_gets_the_one_finding():
    _annotations()
    from tests.data_model.annotations import roles_findings

    for line in (
        "GRANT select ON SCHEMA agent TO kroker_agent;",
        "GRANT SELECT ON SCHEMA agent TO kroker_agent",
        "ALTER DEFAULT PRIVILEGES IN SCHEMA agent GRANT INSERT ON TABLES TO kroker_agent;",
        "GRANT SELECT, INSERT ON agent.board_task TO kroker_agent;",
        "GRANT INSERT ON agent.board_task TO kroker_agent;",
        "SET ROLE kroker_agent;",
        "GRANT INSERT ON TABLE vault.secret TO kroker_agent;;",
        "GRANT SELECT , INSERT ON SCHEMA agent TO kroker_agent;",
        "GRANT INSERT, INSERT ON SCHEMA vault TO kroker_agent;",
        "GRANT INSERT ON SCHEMA vault TO kroker_agent",
    ):
        found = roles_findings(_edit(RG, 5, line), DD, **FP)
        assert found == [_at(5, NOT_ROLES, line)], line


# C11 — D6'' (i): the created roles against the design's, and a role created twice.
def test_c11_the_roles_against_the_design():
    _annotations()
    from tests.data_model.annotations import roles_findings

    for text, expected in (
        (
            _edit(RG, 2, "CREATE ROLE kroker_admin NOLOGIN;"),
            [
                "L2: the role kroker_admin is created and is not in the design",
                _uncreated("kroker_agent", 28),
            ],
        ),
        (_edit(RG, 3, None), [_uncreated("kroker_system", 29)]),
        (
            _after(RG, 4, "CREATE ROLE kroker_agent NOLOGIN;"),
            ["L5: the role kroker_agent is created twice (first at L2)"],
        ),
    ):
        assert roles_findings(text, DD, **FP) == expected, expected


# C12 — D6'': a REVOKE is read and recorded and is never a finding.
def test_c12_a_revoke_is_read_and_is_no_finding():
    _annotations()
    from tests.data_model.annotations import Grant, parse_grants, roles_findings

    text = _after(RG, 6, "REVOKE UPDATE ON ALL TABLES IN SCHEMA agent FROM kroker_agent;")
    assert roles_findings(text, DD, **FP) == []
    revoke = Grant(7, "revoke tables", ("UPDATE",), "agent", ("kroker_agent",))
    assert revoke in parse_grants(text)


# C13 — D6'' (F-T40-5): the check is on statements: a later REVOKE does not undo the finding.
def test_c13_a_grant_then_its_revoke_is_still_a_finding():
    _annotations()
    from tests.data_model.annotations import roles_findings

    text = _after(
        RG,
        7,
        "GRANT INSERT ON ALL TABLES IN SCHEMA vault TO kroker_agent;",
        "REVOKE INSERT ON ALL TABLES IN SCHEMA vault FROM kroker_agent;",
    )
    assert roles_findings(text, DD, **FP) == ["L8: kroker_agent is granted INSERT on vault.*"]


# C14 — D6'' (iii): a writer's role reached through another role, and one granted to PUBLIC.
def test_c14_membership_through_another_role_and_to_public():
    _annotations()
    from tests.data_model.annotations import roles_findings

    first = "GRANT kroker_vault TO kroker_system;"
    for lines, expected in (
        ((first,), []),
        (
            (first, "GRANT kroker_system TO kroker_agent;"),
            [
                "L12: kroker_agent is made a member of kroker_system, "
                "through which it reaches kroker_vault"
            ],
        ),
        (("GRANT kroker_vault TO PUBLIC;",), ["L11: PUBLIC is made a member of kroker_vault"]),
    ):
        assert roles_findings(_after(RG, 10, *lines), DD, **FP) == expected, lines


# C15 — D8': the defaults and the two paths, pinned.
def test_c15_the_defaults_and_the_paths_are_pinned():
    _annotations()
    from tests.data_model.annotations import (
        AGENT_ROLES,
        DATA_SQL,
        PROTECTED_SCHEMAS,
        PROTECTED_WRITERS,
        ROLES_SQL,
        WRITE_PRIVILEGES,
    )

    assert AGENT_ROLES == ("kroker_agent", "kroker_gateway", "kroker_harness")
    assert PROTECTED_SCHEMAS == ("system", "secrets")
    assert PROTECTED_WRITERS == ("kroker_system", "kroker_secrets")
    writes = ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "CREATE", "ALL", "ALL PRIVILEGES")
    assert WRITE_PRIVILEGES == writes
    assert DATA_SQL.as_posix().endswith("docs/data-model/data.sql")
    assert ROLES_SQL.as_posix().endswith("docs/data-model/roles.sql")


# C16 — D8': a bare table is `public`'s, never the protected schema's of the same name.
def test_c16_a_bare_table_is_publics():
    _annotations()
    from tests.data_model.annotations import Grant, parse_grants, roles_findings

    for line, kind, privs, target in (
        (
            "REVOKE UPDATE, DELETE ON TABLE audit_entry FROM kroker_agent;",
            "revoke table",
            ("UPDATE", "DELETE"),
            "public.audit_entry",
        ),
        ("GRANT INSERT ON TABLE secret TO kroker_agent;", "table", ("INSERT",), "public.secret"),
    ):
        text = _after(RG, 7, line)
        assert roles_findings(text, DD, **FP) == [], line
        assert Grant(8, kind, privs, target, ("kroker_agent",)) in parse_grants(text), line


# C17 — D5', D7', D7'': empty texts miss everything; a text with no section raises.
def test_c17_empty_texts_and_a_design_with_no_section():
    _annotations()
    import pytest

    from tests.data_model.annotations import (
        data_findings,
        design_roles,
        parse_data_design,
        parse_grants,
        roles_findings,
    )

    assert data_findings("", DD) == [
        _missing("agent.board_task", 15),
        _missing("agent.brain_note", 16),
        _missing("vault.secret", 22),
    ]
    assert roles_findings("", DD, **FP) == [
        _uncreated("kroker_agent", 28),
        _uncreated("kroker_system", 29),
        _uncreated("kroker_vault", 30),
    ]
    assert parse_grants("") == []
    headless = "".join(
        f"### Schema `{schema}` (fixture)\n\n| Table | Class | Invariants |\n|---|---|---|\n"
        f"| {table} | A | note |\n\n"
        for schema, table in (("agent", "board_task"), ("system", "run"), ("secrets", "secret"))
    )
    for reader, text in (
        (parse_data_design, "# nothing\n"),
        (design_roles, "# nothing\n"),
        (parse_data_design, headless),
    ):
        with pytest.raises(ValueError):
            reader(text)
            pytest.fail(f"accepted: {text!r}")


# C18 — D3', D5'': CRLF line ends and whitespace at either end of a line change nothing.
def test_c18_crlf_and_whitespace_change_nothing():
    annotations = _annotations()
    from tests.data_model.annotations import Grant, data_findings, parse_grants, roles_findings

    sql = DG.replace("\n", "\r\n")
    assert data_findings(sql, DD) == []
    tables = annotations.parse_sql(sql, qualified=True)
    assert [(table.name, table.line) for table in tables] == [
        ("agent.board_task", 3),
        ("agent.brain_note", 9),
        ("vault.secret", 19),
    ]
    roles = RG.replace("\n", "\r\n")
    assert roles_findings(roles, DD, **FP) == []
    assert parse_grants(roles) == [Grant(*row) for row in NINE]
    assert data_findings(_respaced(DG), DD) == []
    indented = "".join(f"  {line}\n" for line in RG.splitlines())
    assert roles_findings(indented, DD, **FP) == []


# C19 — D6'' (ii, iii), T102: kroker_harness is an agent role with the module's defaults, so a
# write on system or secrets, or a membership of their writers, granted to it is a finding; its
# reads and its one INSERT are not.
def test_c19_harness_writes_no_protected_schema_and_joins_no_writer():
    _annotations()
    from tests.data_model.annotations import roles_findings

    roles = (
        "CREATE ROLE kroker_agent NOLOGIN;\n"
        "CREATE ROLE kroker_gateway NOLOGIN;\n"
        "CREATE ROLE kroker_harness NOLOGIN;\n"
    )
    design = (
        "## Database roles (`roles.sql` - fixture)\n\n"
        "| Role | Store | Grants |\n|---|---|---|\n"
        "| kroker_agent | data | reads and writes agent |\n"
        "| kroker_gateway | data | writes gateway |\n"
        "| kroker_harness | data | inserts session_event |\n"
    )
    refused = (
        (
            "GRANT INSERT ON ALL TABLES IN SCHEMA system TO kroker_harness;",
            "L4: kroker_harness is granted INSERT on system.*",
        ),
        (
            "GRANT UPDATE ON TABLE system.task_state TO kroker_harness;",
            "L4: kroker_harness is granted UPDATE on system.task_state",
        ),
        (
            "GRANT ALL ON TABLE secrets.secret TO kroker_harness;",
            "L4: kroker_harness is granted ALL on secrets.secret",
        ),
        (
            "GRANT CREATE ON SCHEMA secrets TO kroker_harness;",
            "L4: kroker_harness is granted CREATE on secrets",
        ),
        (
            "GRANT kroker_system TO kroker_harness;",
            "L4: kroker_harness is made a member of kroker_system",
        ),
        (
            "GRANT kroker_secrets TO kroker_harness;",
            "L4: kroker_harness is made a member of kroker_secrets",
        ),
    )
    for line, finding in refused:
        assert roles_findings(roles + line + "\n", design) == [finding], line
    # Reached through another role: kroker_reporter is a member of kroker_system, and harness
    # joins kroker_reporter.
    through = roles + (
        "GRANT kroker_system TO kroker_reporter;\nGRANT kroker_reporter TO kroker_harness;\n"
    )
    assert roles_findings(through, design) == [
        "L5: kroker_harness is made a member of kroker_reporter, through which it reaches "
        "kroker_system"
    ]
    # The harness's two grants, as the design gives them, are no finding.
    own = roles + (
        "GRANT USAGE ON SCHEMA agent TO kroker_harness;\n"
        "GRANT INSERT ON TABLE agent.session_event TO kroker_harness;\n"
    )
    assert roles_findings(own, design) == []
    # The grammar judges writes alone (H16): a read on a protected schema, which the design does
    # not give the harness, is none of its findings. The docker rows H13 and C15 hold that the
    # harness in fact reads nothing there.
    reads = own + "GRANT SELECT ON ALL TABLES IN SCHEMA system TO kroker_harness;\n"
    assert roles_findings(reads, design) == []
