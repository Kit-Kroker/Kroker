"""The control store's annotations: `docs/data-model/control.sql` against the design.

This file pins `tests/data_model/annotations.py` against the T039 contract
(`.workspace/tmp/2026-11-28-p7-T039-contract.md`), Part D's happy rows H01-H18: the line grammar
of the DDL (D3), the design read as rules (D5, D6), the findings and their order (D4, D7), and the
two real files. The task's three checks are every column tagged, no class A, and `company_id` on
every table; the DDL also follows the design's "Control store" section (data-model.md:13-54,
T039, R-16), which names the tables, their key fields and their classes. H01-H18 are written by
qa-happy (T039); the refusals (C01-C22) are written by qa-chaos in this same file, after these
rows. The helper is imported inside `_annotations()`, never at the top of the file, so that red
is one failure per test, each with its type.
"""

SD = """# fixture - a design

## Control store (fixture)

| Table | Class | Key fields | Invariants (spec) |
|---|---|---|---|
| widget | D | wdg_ id, name, tags[], owner? | one fixture |
| gadget | B (label), C (colour) | id, colour, limit | |
| journal | D (+ B where a title is quoted) | id, object, at | |

## Data store (fixture)

| Table | Class | Invariants |
|---|---|---|
| board_task | A | not this section |
"""

GD = """-- a fixture: three tables
CREATE TABLE widget (
    company_id text NOT NULL, -- class:D
    id text NOT NULL, -- class:D
    -- a comment line inside the body
    name text NOT NULL, -- class:D
    tags text[] NOT NULL DEFAULT '{}', -- class:D
    owner text, -- class:D
    PRIMARY KEY (company_id, id)
);
CREATE TABLE gadget (
    company_id text NOT NULL, -- class:C
    id text NOT NULL, -- class:C
    "limit" integer NOT NULL DEFAULT 0, -- class:C
    label text NOT NULL, -- class:B
    colour text, -- class:C
    CONSTRAINT gadget_one_label UNIQUE (company_id, id, label),
    FOREIGN KEY (company_id, id) REFERENCES widget (company_id, id)
);
CREATE UNIQUE INDEX gadget_colour_idx ON gadget (company_id, colour) WHERE colour IS NOT NULL;

CREATE TABLE journal (
    company_id text NOT NULL, -- class:D
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- class:D
    object text NOT NULL, -- class:D
    at timestamp with time zone NOT NULL DEFAULT now(), -- class:D
    CHECK (object <> '')
);
"""


def _annotations():
    """The control store's annotation helper, imported inside each test: red is one failure each."""
    from tests.data_model import annotations

    return annotations


def _replace(text: str, number: int, line: str) -> str:
    """The fixture with its line `number` (counted from 1) replaced whole, ending in one newline."""
    lines = text.splitlines()
    lines[number - 1] = line
    return "\n".join(lines) + "\n"


def _insert_after(text: str, number: int, *new: str) -> str:
    """The fixture with the lines `new` inserted after its line `number`, ending in one newline."""
    lines = text.splitlines()
    lines[number:number] = list(new)
    return "\n".join(lines) + "\n"


# H01 — D3 (b): the clean fixture's three tables, by name and by the line of their CREATE TABLE.
def test_h01_the_clean_fixture_has_three_tables_at_their_lines():
    annotations = _annotations()
    tables = annotations.parse_sql(GD)
    assert [(table.name, table.line) for table in tables] == [
        ("widget", 2),
        ("gadget", 11),
        ("journal", 22),
    ]


# H02 — D3 (c): widget's columns; the comment line 5 is skipped, the constraint line 9 is no column.
def test_h02_widgets_columns_skip_the_comment_and_the_constraint():
    annotations = _annotations()
    widget = annotations.parse_sql(GD)[0]
    assert [(c.name, c.cls, c.line) for c in widget.columns] == [
        ("company_id", "D", 3),
        ("id", "D", 4),
        ("name", "D", 6),
        ("tags", "D", 7),
        ("owner", "D", 8),
    ]


# H03 — D3 (c): gadget's columns; the quoted name is read bare, lines 17 and 18 are no columns.
def test_h03_gadgets_quoted_name_is_read_bare_and_its_constraints_are_no_columns():
    annotations = _annotations()
    gadget = annotations.parse_sql(GD)[1]
    assert [(c.name, c.cls, c.line) for c in gadget.columns] == [
        ("company_id", "C", 12),
        ("id", "C", 13),
        ("limit", "C", 14),
        ("label", "B", 15),
        ("colour", "C", 16),
    ]


# H04 — D3 (b, c): journal's columns; a column constraint on a column line is read, and the index
# on line 20 is a statement, not a finding.
def test_h04_journals_columns_read_past_a_column_constraint_and_the_index_is_a_statement():
    annotations = _annotations()
    journal = annotations.parse_sql(GD)[2]
    assert [(c.name, c.cls, c.line) for c in journal.columns] == [
        ("company_id", "D", 23),
        ("id", "D", 24),
        ("object", "D", 25),
        ("at", "D", 26),
    ]


# H05 — D5: the fixture design's section, read by row; board_task, in another section, is not read.
def test_h05_the_fixture_design_reads_its_section_and_its_lists():
    annotations = _annotations()
    assert annotations.parse_design(SD) == {
        "widget": annotations.Design(7, "D", {}, ["id", "name", "tags", "owner"]),
        "gadget": annotations.Design(
            8, "B", {"B": ["label"], "C": ["colour"]}, ["id", "colour", "limit"]
        ),
        "journal": annotations.Design(9, "D", {}, ["id", "object", "at"]),
    }


# H06 — D6: the clean pair has no findings.
def test_h06_the_clean_pair_has_no_findings():
    annotations = _annotations()
    assert annotations.findings(GD, SD) == []


# H07 — D4, D7: a class-A tag on a named key is two findings, the eighth form before the thirteenth.
def test_h07_a_class_a_tag_on_a_named_key_is_two_findings_on_one_line():
    annotations = _annotations()
    sql = _replace(GD, 6, "    name text NOT NULL, -- class:A")
    assert annotations.findings(sql, SD) == [
        "L6: widget.name is tagged class A",
        "L6: widget.name is tagged A; the design gives it class D (data-model.md:7)",
    ]


# H08 — D4: a table with no company_id column is a finding on its CREATE TABLE line.
def test_h08_a_table_with_no_company_id_is_a_finding():
    annotations = _annotations()
    sql = _replace(GD, 23, "    -- company_id is elsewhere")
    assert annotations.findings(sql, SD) == ["L22: journal has no company_id column"]


# H09 — D6: a key field the design names, with no column of that name, is a finding.
def test_h09_a_key_field_with_no_column_is_a_finding():
    annotations = _annotations()
    sql = _replace(GD, 25, "    note text, -- class:D")
    assert annotations.findings(sql, SD) == [
        "L22: journal has no column object, which the design names (data-model.md:9)"
    ]


# H10 — D6, D7: a named column missing, and a stranger tagged B: the stranger comes first.
def test_h10_a_named_column_missing_and_a_stranger_tagged_b():
    annotations = _annotations()
    sql = _replace(GD, 15, "    caption text NOT NULL, -- class:B")
    assert annotations.findings(sql, SD) == [
        "L15: gadget.caption is tagged B; the design names no class for it, so it takes class C "
        "(data-model.md:8)",
        "L11: gadget has no column label, which the design names under class B (data-model.md:8)",
    ]


# H11 — D6: a named column with the wrong class is a finding with both classes.
def test_h11_a_named_column_with_the_wrong_class_is_a_finding():
    annotations = _annotations()
    sql = _replace(GD, 16, "    colour text, -- class:B")
    assert annotations.findings(sql, SD) == [
        "L16: gadget.colour is tagged B; the design gives it class C (data-model.md:8)"
    ]


# H12 — D6 (F-T39-4): a column the design names under no class takes the table's fallback, C.
def test_h12_a_column_the_design_names_under_no_class_takes_the_fallback():
    annotations = _annotations()
    sql = _replace(GD, 13, "    id text NOT NULL, -- class:B")
    assert annotations.findings(sql, SD) == [
        "L13: gadget.id is tagged B; the design names no class for it, so it takes class C "
        "(data-model.md:8)"
    ]


# H13 — D6: a table the design lacks is a finding on its CREATE TABLE line.
def test_h13_a_table_the_design_lacks_is_a_finding():
    annotations = _annotations()
    sql = _insert_after(
        GD,
        28,
        "",
        "CREATE TABLE extra (",
        "    company_id text NOT NULL, -- class:D",
        ");",
    )
    assert annotations.findings(sql, SD) == ["L30: extra is in the DDL and not in the design"]


# H14 — D6: a table the DDL lacks is a finding with no line, the fifteenth form.
def test_h14_a_table_the_ddl_lacks_is_a_finding_with_no_line():
    annotations = _annotations()
    sql = "\n".join(GD.splitlines()[:20]) + "\n"
    assert annotations.findings(sql, SD) == [
        "journal is in the design (data-model.md:9) and not in the DDL"
    ]


# H15 — D5, D8: the real design, counted: 34 tables, first and last by name, B 6, C 14, D 14.
def test_h15_the_real_design_has_36_tables_by_letter_6_14_16():
    annotations = _annotations()
    design = annotations.parse_design(annotations.DESIGN.read_text(encoding="utf-8"))
    assert len(design) == 36
    assert list(design)[0] == "company"
    assert list(design)[-1] == "sign_in_request"
    letters = [row.letter for row in design.values()]
    assert {letter: letters.count(letter) for letter in "BCD"} == {"B": 6, "C": 14, "D": 16}


# H16 — D5, D8: the real design's lists and keys, read on six tables and one with no list.
def test_h16_the_real_design_reads_its_lists_and_keys():
    annotations = _annotations()
    design = annotations.parse_design(annotations.DESIGN.read_text(encoding="utf-8"))
    assert design["project"].lists == {"B": ["name", "goal", "description"], "C": ["colour"]}
    assert design["project"].keys == ["id"]
    assert design["automation"].lists == {
        "B": ["name"],
        "C": ["trigger", "action", "run_as", "budget_owner", "mode", "enabled"],
    }
    assert design["automation"].keys == ["id", "project"]
    assert design["proposal"].lists == {
        "B": ["now", "proposed", "why"],
        "C": ["state", "verdict"],
        "D": ["dismissed_by", "dismissed_at"],
    }
    assert design["proposal"].keys == [
        "id",
        "project",
        "definition",
        "definition_change",
        "measurement_run_id",
        "state",
    ]
    assert design["sign_in_session"].keys == [
        "token_hash",
        "person",
        "csrf_hash",
        "expires_at",
        "revoked_at",
    ]
    assert design["sign_in_request"].keys == ["state_hash", "code_verifier", "nonce", "expires_at"]
    assert design["chat_message"].lists == {"B": ["text"]}
    assert design["audit_entry"].lists == {}
    assert design["audit_entry"].keys == [
        "id",
        "principal",
        "principal_kind",
        "agent_role",
        "on_behalf_of",
        "channel",
        "action",
        "object",
        "project",
        "at",
        "policy_diff",
    ]
    assert design["pat"].keys == [
        "id",
        "person",
        "token_hash",
        "project_scope",
        "decision_scope",
        "expires_at",
        "revoked_at",
        "last_used_at",
    ]
    assert design["person"].keys == ["id", "oidc_subject", "email", "display_name", "title"]


# H17 — D4: the real pair has no findings: the real DDL holds the three checks and the design.
def test_h17_the_real_pair_has_no_findings():
    annotations = _annotations()
    assert annotations.real_findings() == []


# H18 — D3, D4: the real DDL's class-B columns are exactly ten, in the DDL's order.
def test_h18_the_real_ddl_has_exactly_ten_class_b_columns():
    annotations = _annotations()
    tables = annotations.parse_sql(annotations.SQL.read_text(encoding="utf-8"))
    assert [f"{t.name}.{c.name}" for t in tables for c in t.columns if c.cls == "B"] == [
        "project.name",
        "project.goal",
        "project.description",
        "chat_thread.title",
        "chat_message.text",
        "chat_card.rows",
        "proposal.now",
        "proposal.proposed",
        "proposal.why",
        "automation.name",
    ]


# --- T039: C01–C22, written by qa-chaos ---


# D3's line findings, character for character: each is `L<n>: <form>: <the line stripped>`.
NEITHER = "a statement that is neither a CREATE TABLE line nor a one-line CREATE INDEX"
NOT_CREATE = (
    "a CREATE TABLE line that is not the grammar's "
    "(CREATE TABLE <name> (), its body opening on the line)"
)
NO_TAG = "a column line without its tag"
BAD_TAG = (
    "a column line whose tag is not the grammar's (-- class:<A|B|C|D>, its only comment and last)"
)
BAD_NAME = (
    "a column line whose name is not the grammar's "
    "(a lower-case identifier, optionally in double quotes)"
)
# H01's tables, and the columns of H02, H03 and H04.
TABLES = [("widget", 2), ("gadget", 11), ("journal", 22)]
WIDGET = [("company_id", "D", 3), ("id", "D", 4)]
WIDGET += [("name", "D", 6), ("tags", "D", 7), ("owner", "D", 8)]
GADGET = [
    ("company_id", "C", 12),
    ("id", "C", 13),
    ("limit", "C", 14),
    ("label", "B", 15),
    ("colour", "C", 16),
]
JOURNAL = [("company_id", "D", 23), ("id", "D", 24), ("object", "D", 25), ("at", "D", 26)]
# The four lines H13 adds after the fixture's last.
EXTRA = ("", "CREATE TABLE extra (", "    company_id text NOT NULL, -- class:D", ");")


def _at(number: int, form: str, line: str) -> str:
    """A line finding of D3 for the line `line` at `number`."""
    return f"L{number}: {form}: {line.strip()}"


def _without(text: str, number: int) -> str:
    """The text with its line `number` (counted from 1) removed."""
    lines = text.splitlines()
    del lines[number - 1]
    return "\n".join(lines) + "\n"


def _columns(table) -> list:
    return [(c.name, c.cls, c.line) for c in table.columns]


def _respaced(text: str) -> str:
    """Body lines behind a tab, two spaces after every tag, CREATE TABLE and `);` two spaces in."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("CREATE TABLE") or line == ");":
            inside = line != ");"
            line = "  " + line
        elif inside:
            line = "\t" + line.strip() + ("  " if "-- class:" in line else "")
        out.append(line)
    return "\n".join(out) + "\n"


def _design(*rows: str) -> str:
    """A design text whose "Control store" section holds the rows given."""
    head = ["## Control store (fixture)", "", "| Table | Class | Key fields | Invariants (spec) |"]
    return "\n".join([*head, "|---|---|---|---|", *rows]) + "\n"


def _line_six(annotations, line: str, form: str) -> None:
    """The line as the fixture's line 6 gives that one finding and nothing else."""
    assert annotations.findings(_replace(GD, 6, line), SD) == [_at(6, form, line)], line


# C01 — D3 (c), D7: a column line with no comment is the third form, and nothing cascades.
def test_c01_a_column_line_with_no_comment_is_without_its_tag():
    annotations = _annotations()
    _line_six(annotations, "    name text NOT NULL,", NO_TAG)


# C02 — D3 (c): a tag that is not exactly `-- class:<A|B|C|D>` is the fourth form.
def test_c02_a_malformed_tag_is_the_fourth_form():
    annotations = _annotations()
    for tag in (
        "--class:D",
        "-- Class:D",
        "-- class:d",
        "-- class:E",
        "-- class:BD",
        "-- class: D",
        '-- class:"D"',
    ):
        _line_six(annotations, f"    name text NOT NULL, {tag}", BAD_TAG)


# C03 — D3 (c): a tag with words after it, and a second comment before it, are the fourth form.
def test_c03_a_tag_not_last_or_not_the_only_comment_is_the_fourth_form():
    annotations = _annotations()
    for comment in ("-- class:D the widget's name", "-- the key -- class:D"):
        _line_six(annotations, f"    name text NOT NULL, {comment}", BAD_TAG)


# C04 — D3 (c): a name that is no lower-case identifier, bare or whole in quotes: the fifth form.
def test_c04_a_name_that_is_not_the_grammars_is_the_fifth_form():
    annotations = _annotations()
    for line in (
        "1name text NOT NULL, -- class:D",
        "Name text NOT NULL, -- class:D",
        '"Limit" text, -- class:D',
        '"limit text NOT NULL, -- class:D',
    ):
        _line_six(annotations, f"    {line}", BAD_NAME)


# C05 — D3 (b): outside a body, any other statement is the first form.
def test_c05_a_statement_that_is_neither_is_the_first_form():
    annotations = _annotations()
    for line in (
        "GRANT SELECT ON widget TO kroker_control;",
        "CREATE ROLE kroker_control LOGIN;",
        "INSERT INTO widget DEFAULT VALUES;",
        "CREATE SCHEMA control;",
        "DROP TABLE widget;",
        "BEGIN;",
        "CREATE EXTENSION citext;",
        "CREATE INDEX widget_name_idx ON widget (name)",
    ):
        found = annotations.findings(_replace(GD, 20, line), SD)
        assert found == [_at(20, NEITHER, line)], line


# C06 — D3 (b), D7: a CREATE TABLE line not the grammar's opens nothing; its body is statements.
def test_c06_a_create_table_line_not_the_grammars_opens_nothing():
    annotations = _annotations()
    orphans = [_at(n, NEITHER, GD.splitlines()[n - 1]) for n in range(12, 20)]
    for line in (
        "CREATE TABLE IF NOT EXISTS widget (",
        "CREATE TABLE control.widget (",
        "CREATE TABLE Widget (",
        "CREATE TABLE widget(",
        "CREATE TABLE widget ()",
        "CREATE TABLE widget ( company_id text );",
        "create table widget (",
    ):
        assert annotations.findings(_replace(GD, 11, line), SD) == [
            _at(11, NOT_CREATE, line),
            *orphans,
            "gadget is in the design (data-model.md:8) and not in the DDL",
        ], line


# C07 — D3 (e), D7: a body still open at the end is the seventh form, and nothing for its table.
def test_c07_a_body_never_closed_is_the_seventh_form_alone():
    annotations = _annotations()
    found = annotations.findings(_without(GD, 28), SD)
    assert found == ["L22: the body of journal is never closed"]


# C08 — D3 (d): a table's second body is a finding on its second CREATE TABLE line.
def test_c08_a_table_created_twice_is_a_finding_on_the_second_line():
    annotations = _annotations()
    lines = GD.splitlines()
    again = lines[1:4] + lines[5:10]
    sql = _insert_after(GD, 28, "", *again)
    assert annotations.findings(sql, SD) == ["L30: the table widget is created twice (first at L2)"]


# C09 — D3 (c): the tag is read from the FIRST `--`, one inside a string included.
def test_c09_a_double_dash_inside_a_string_is_a_second_comment():
    annotations = _annotations()
    line = "    id text NOT NULL DEFAULT 'a--b', -- class:D"
    assert annotations.findings(_replace(GD, 4, line), SD) == [_at(4, BAD_TAG, line)]


# C10 — D3 (c), D7: a block comment in a body is a column line, here one without its tag.
def test_c10_a_block_comment_inside_a_body_is_a_line_without_its_tag():
    annotations = _annotations()
    line = "    /* not a column */"
    assert annotations.findings(_insert_after(GD, 5, line), SD) == [_at(6, NO_TAG, line)]


# C11 — D3 (c), D4: a class A behind a second tag is the fourth form; no column, so no eighth.
def test_c11_a_class_a_behind_a_second_tag_is_the_fourth_form_alone():
    annotations = _annotations()
    _line_six(annotations, "    name text NOT NULL, -- class:D -- class:A", BAD_TAG)


# C12 — D6, D7: a DDL with no table gives the fifteenth form for each table, in the design's order.
def test_c12_a_ddl_with_no_table_misses_every_table_of_the_real_design():
    annotations = _annotations()
    text = annotations.DESIGN.read_text(encoding="utf-8")
    expected = [
        f"{name} is in the design (data-model.md:{row.line}) and not in the DDL"
        for name, row in annotations.parse_design(text).items()
    ]
    assert len(expected) == 36
    for sql in ("", "\n-- a comment\n\n   \n   -- another\n"):
        assert annotations.findings(sql, text) == expected, repr(sql)


# C13 — D3 (a): CRLF line ends change nothing.
def test_c13_crlf_line_ends_change_nothing():
    annotations = _annotations()
    sql = GD.replace("\n", "\r\n")
    assert annotations.findings(sql, SD) == []
    tables = annotations.parse_sql(sql)
    assert [(table.name, table.line) for table in tables] == TABLES
    assert _columns(tables[0]) == WIDGET


# C14 — D3 (a): whitespace at either end of a line is free.
def test_c14_whitespace_at_either_end_of_a_line_is_free():
    annotations = _annotations()
    assert annotations.findings(_respaced(GD), SD) == []


# C15 — D7: findings come table by table in file order, and within a table in its columns' order.
def test_c15_findings_across_tables_come_in_file_order():
    annotations = _annotations()
    sql = _replace(GD, 4, "    id text NOT NULL, -- class:A")
    sql = _replace(sql, 14, '    "limit" integer NOT NULL DEFAULT 0, -- class:B')
    sql = _replace(sql, 23, "    -- company_id is elsewhere")
    sql = _insert_after(sql, 28, *EXTRA)
    assert annotations.findings(sql, SD) == [
        "L4: widget.id is tagged class A",
        "L4: widget.id is tagged A; the design gives it class D (data-model.md:7)",
        "L14: gadget.limit is tagged B; the design names no class for it, so it takes class C "
        "(data-model.md:8)",
        "L22: journal has no company_id column",
        "L30: extra is in the DDL and not in the design",
    ]


# C16 — D5: the key fields' and the class cell's notation, read to bare column names.
def test_c16_the_designs_notation_is_read_to_bare_names():
    annotations = _annotations()
    design = annotations.parse_design(
        _design(
            r"| kinds | C | …, id, role (open set), mode shadow\|live, flag?, opts[] | |",
            r"| person | D | usr_ id, email | |",
            r"| card | B (rows), C (action) | crd_ id, state (proposed\|confirmed) | |",
        )
    )
    assert design["kinds"].keys == ["id", "role", "mode", "flag", "opts"]
    assert design["person"].keys == ["id", "email"]
    assert design["card"].lists == {"B": ["rows"], "C": ["action"]}
    assert design["card"].keys == ["id", "state"]


# C17 — D5 (F-T39-5): `(+ B where ...)` is no list and names no column.
def test_c17_a_group_that_is_not_a_list_names_no_column():
    annotations = _annotations()
    sql = _replace(GD, 25, "    object text NOT NULL, -- class:B")
    assert annotations.findings(sql, SD) == [
        "L25: journal.object is tagged B; the design gives it class D (data-model.md:9)"
    ]


# C18 — D6 (F-T39-4): in a table with a B list alone, an unnamed column takes D, never B.
def test_c18_an_unnamed_column_of_a_table_with_a_b_list_alone_takes_d():
    annotations = _annotations()
    design = _insert_after(SD, 9, "| note | B (text) | id, text | |")
    sql = _insert_after(
        GD,
        28,
        "",
        "CREATE TABLE note (",
        "    company_id text NOT NULL, -- class:D",
        "    id text NOT NULL, -- class:B",
        "    text text NOT NULL, -- class:B",
        ");",
    )
    assert annotations.findings(sql, design) == [
        "L32: note.id is tagged B; the design names no class for it, so it takes class D "
        "(data-model.md:10)"
    ]
    tagged_d = sql.replace("id text NOT NULL, -- class:B", "id text NOT NULL, -- class:D")
    assert annotations.findings(tagged_d, design) == []


# C19 — D3 (c) (F-T39-7): the grammar reads the reserved name bare or quoted alike.
def test_c19_the_reserved_name_is_read_bare_and_quoted():
    annotations = _annotations()
    design = _design("| quota | C | project, limit | |")
    for name in ("limit", '"limit"'):
        sql = (
            "CREATE TABLE quota (\n"
            "    company_id text NOT NULL, -- class:C\n"
            "    project text NOT NULL, -- class:C\n"
            f"    {name} integer NOT NULL DEFAULT 0, -- class:C\n"
            ");\n"
        )
        assert annotations.findings(sql, design) == [], name


# C20 — D5: a text with no "Control store" section raises, its rows present or not.
def test_c20_a_design_with_no_control_store_section_raises_value_error():
    annotations = _annotations()
    import pytest

    for text in ("# nothing\n", _without(SD, 3)):
        with pytest.raises(ValueError):
            annotations.parse_design(text)
            pytest.fail(f"accepted: {text!r}")


# C21 — D3 (c): a constraint line's first word is read upper-cased, so any case is one.
def test_c21_a_constraint_keyword_in_any_case_is_no_column():
    annotations = _annotations()
    sql = GD
    for number, line in (
        (9, "primary key (company_id, id)"),
        (17, "Unique (company_id, id, label)"),
        (18, "foreign key (company_id, id) references widget (company_id, id)"),
        (27, "check (object <> '')"),
    ):
        sql = _replace(sql, number, f"    {line}")
    assert annotations.findings(sql, SD) == []
    assert [_columns(table) for table in annotations.parse_sql(sql)] == [WIDGET, GADGET, JOURNAL]


# C22 — D3 (a, e): a last line with no newline, and blank and comment lines after it, are clean.
def test_c22_the_files_end_may_lack_its_newline_or_trail_blanks_and_comments():
    annotations = _annotations()
    for sql in (GD.removesuffix("\n"), GD + "\n\n\n-- the end\n"):
        assert annotations.findings(sql, SD) == [], repr(sql[-30:])
