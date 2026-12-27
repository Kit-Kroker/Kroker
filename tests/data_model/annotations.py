"""The annotations of the control store's DDL: `docs/data-model/control.sql` against the design.

T039's fast check (R-16), on the standard library alone. `parse_sql` reads the DDL by a LINE
grammar: a `CREATE TABLE <name> (` line opens a body, `);` closes it, and a column line ends
`-- class:<A|B|C|D>`. `parse_design` reads the design's "Control store" section. `findings`
holds the one against the other - the task's three checks (every column tagged, no class A,
`company_id` on every table) and the design's table set, key fields and classes - and returns
its findings as fifteen exact forms. The rows that pin every reading are
`tests/data_model/test_annotations.py`.

T040 extends it, additively. `parse_sql(text, qualified=True)` reads the data store's DDL,
`docs/data-model/data.sql`, whose tables stand in schemas. `parse_data_design` and
`design_roles` read the design's "Data store" and "Database roles" sections; `data_findings`
holds the DDL against the design - every column tagged its table's class, the design's table
set, each schema created above its tables. `parse_grants` and `roles_findings` read
`docs/data-model/roles.sql` by a line grammar and name every write on a protected schema, and
every membership of its writers, granted to an agent role. The rows are
`tests/data_model/test_annotations_data.py`.
"""

import re
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "docs/data-model/control.sql"
DESIGN = ROOT / ".specify/specs/027-p7-console/data-model.md"

IDENT = r"[a-z][a-z0-9_]*"
CREATE_TABLE = re.compile(r"CREATE TABLE (" + IDENT + r") \($")
TAG = re.compile(r"-- class:([ABCD])$")
COLUMN_HEAD = re.compile(r"(" + IDENT + r'|"' + IDENT + r'")\s+\S')
GROUP = re.compile(r"([A-D]) \(([^)]*)\)")
CELL = re.compile(r"(?<!\\) \| ")
INDEX_PREFIXES = ("CREATE INDEX ", "CREATE UNIQUE INDEX ")
CONSTRAINT_WORDS = ("CONSTRAINT", "PRIMARY", "FOREIGN", "UNIQUE", "CHECK", "EXCLUDE", "LIKE")
SECTION = "## Control store"
WHERE = " (data-model.md:"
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

# T040: the data store's DDL, read qualified, and the roles file.
CREATE_QTABLE = re.compile(r"CREATE TABLE (" + IDENT + r")\.(" + IDENT + r") \($")
CREATE_SCHEMA = re.compile(r"CREATE SCHEMA (" + IDENT + r");$")
DATA_SQL = ROOT / "docs/data-model/data.sql"
ROLES_SQL = ROOT / "docs/data-model/roles.sql"
AGENT_ROLES = ("kroker_agent", "kroker_gateway", "kroker_harness")
PROTECTED_SCHEMAS = ("system", "secrets")
PROTECTED_WRITERS = ("kroker_system", "kroker_secrets")
WRITE_PRIVILEGES = ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "CREATE", "ALL", "ALL PRIVILEGES")
DATA_SECTION = "## Data store"
ROLES_SECTION = "## Database roles"
DATA_HEADING = re.compile(r"### Schema `(" + IDENT + ")`")
DATA_ROW = re.compile(r"\| (" + IDENT + r") \| ([ABCD]) \|")
NOT_ROLES = (
    "a statement that is not the roles grammar's "
    "(CREATE ROLE, GRANT, REVOKE - one line, upper-case keywords)"
)
NO_SCHEMA = " stands in a schema no line above it creates"
PRIVILEGES = (
    "SELECT",
    "INSERT",
    "UPDATE",
    "DELETE",
    "TRUNCATE",
    "REFERENCES",
    "TRIGGER",
    "USAGE",
    "CREATE",
    "ALL",
    "ALL PRIVILEGES",
)
_ONE_PRIVILEGE = "(?:" + "|".join(sorted(PRIVILEGES, key=len, reverse=True)) + ")"
_PRIVS = "(?P<privs>" + _ONE_PRIVILEGE + "(?:, " + _ONE_PRIVILEGE + ")*)"
_GRANTEES = "(?P<grantees>PUBLIC|" + IDENT + "(?:, " + IDENT + ")*)"
_OBJECT = r"(?P<object>" + IDENT + r"(?:\." + IDENT + ")?)"
_ALL_TABLES = r"ALL TABLES IN SCHEMA (?P<schema>" + IDENT + ")"
_A_SCHEMA = r"SCHEMA (?P<schema>" + IDENT + ")"


def _grant(verb: str, on: str, preposition: str) -> re.Pattern[str]:
    """`GRANT` or `REVOKE` of privileges on a schema, on all a schema's tables, or on one table."""
    return re.compile(verb + " " + _PRIVS + " ON " + on + " " + preposition + " " + _GRANTEES + ";")


ROLE_STATEMENTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("role", re.compile(r"CREATE ROLE (?P<role>" + IDENT + r") (?P<options>.+);")),
    ("tables", _grant("GRANT", _ALL_TABLES, "TO")),
    ("schema", _grant("GRANT", _A_SCHEMA, "TO")),
    ("table", _grant("GRANT", "TABLE " + _OBJECT, "TO")),
    ("revoke tables", _grant("REVOKE", _ALL_TABLES, "FROM")),
    ("revoke schema", _grant("REVOKE", _A_SCHEMA, "FROM")),
    ("revoke table", _grant("REVOKE", "TABLE " + _OBJECT, "FROM")),
    ("membership", re.compile(r"GRANT (?P<role>" + IDENT + ") TO " + _GRANTEES + ";")),
)


class Column(NamedTuple):
    name: str
    cls: str
    line: int


class Table(NamedTuple):
    name: str
    line: int
    columns: list[Column]


class Design(NamedTuple):
    line: int
    letter: str
    lists: dict[str, list[str]]
    keys: list[str]


class Grant(NamedTuple):
    """One statement of `roles.sql` as its grammar reads it (T040): `kind` is one of `role`,
    `schema`, `tables`, `table`, `membership`, `revoke schema`, `revoke tables`, `revoke table`."""

    line: int
    kind: str
    privs: tuple[str, ...]
    target: str
    roles: tuple[str, ...]


def _column_line(line: str) -> Column | str:
    """Its Column when a column line passes the grammar; else its finding's text (the tag first)."""
    comment = line.find("--")
    if comment < 0:
        return NO_TAG + ": " + line
    tag = TAG.fullmatch(line[comment:].strip())
    if tag is None:
        return BAD_TAG + ": " + line
    head = COLUMN_HEAD.match(line[:comment].strip())
    if head is None:
        return BAD_NAME + ": " + line
    return Column(head.group(1).strip('"'), tag.group(1), 0)


def _creates_table(line: str) -> bool:
    """The line's first two words read `CREATE TABLE`, in any case (the contract's Amendment 5)."""
    words = line.split()
    return len(words) > 1 and words[0].upper() == "CREATE" and words[1].upper() == "TABLE"


def _creates_schema(line: str) -> bool:
    """The line's first two words read `CREATE SCHEMA`, in any case (T040's D3')."""
    words = line.split()
    return len(words) > 1 and words[0].upper() == "CREATE" and words[1].upper() == "SCHEMA"


def _finding(number: int, form: str, line: str) -> str:
    return "L" + str(number) + ": " + form + ": " + line


def _read(
    text: str, qualified: bool = False
) -> tuple[list[Table], list[tuple[int, str]], list[tuple[int, int]], list[tuple[str, int]]]:
    """The grammar's reading: the tables, its findings by line, each table's span of lines, and -
    the qualified grammar alone (T040) - each schema statement, by name and line."""
    lines = text.splitlines()
    tables: list[Table] = []
    found: list[tuple[int, str]] = []
    spans: list[tuple[int, int]] = []
    schemas: list[tuple[str, int]] = []
    open_at: int | None = None
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if open_at is None:
            if not line or line.startswith("--"):
                continue
            created = (CREATE_QTABLE if qualified else CREATE_TABLE).fullmatch(line)
            schema = CREATE_SCHEMA.fullmatch(line) if qualified else None
            if created is not None:
                name = created.group(1) + ("." + created.group(2) if qualified else "")
                first = next((table.line for table in tables if table.name == name), None)
                if first is not None:
                    found.append(
                        (
                            number,
                            f"L{number}: the table {name} is created twice (first at L{first})",
                        )
                    )
                tables.append(Table(name, number, []))
                spans.append((number, len(lines)))
                open_at = len(tables) - 1
            elif _creates_table(line):
                found.append((number, _finding(number, NOT_CREATE, line)))
            elif schema is not None:
                schemas.append((schema.group(1), number))
            elif _creates_schema(line):
                found.append((number, _finding(number, NEITHER, line)))
            elif not (line.startswith(INDEX_PREFIXES) and line.endswith(";")):
                found.append((number, _finding(number, NEITHER, line)))
            continue
        if line == ");":
            spans[open_at] = (tables[open_at].line, number)
            open_at = None
        elif not line or line.startswith("--") or line.split()[0].upper() in CONSTRAINT_WORDS:
            continue
        else:
            read = _column_line(line)
            if isinstance(read, Column):
                tables[open_at].columns.append(Column(read.name, read.cls, number))
            else:
                found.append((number, "L" + str(number) + ": " + read))
    if open_at is not None:
        table = tables[open_at]
        found.append((table.line, f"L{table.line}: the body of {table.name} is never closed"))
    return tables, found, spans, schemas


def parse_sql(text: str, qualified: bool = False) -> list[Table]:
    """The DDL's tables in file order, each with the columns the grammar records. `qualified=True`
    (T040) reads the data store's grammar: `CREATE SCHEMA` lines and tables named by schema."""
    return _read(text, qualified)[0]


def _items(text: str) -> list[str]:
    """Split on ", " outside parentheses and brackets."""
    items: list[str] = []
    depth = 0
    start = 0
    i = 0
    while i < len(text):
        char = text[i]
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif depth == 0 and text.startswith(", ", i):
            items.append(text[start:i])
            i += 2
            start = i
            continue
        i += 1
    items.append(text[start:])
    return [item.strip() for item in items if item.strip()]


def _lists(cell: str) -> dict[str, list[str]]:
    lists: dict[str, list[str]] = {}
    for cls, inner in GROUP.findall(cell):
        if inner.startswith("+"):
            continue
        for item in _items(inner):
            lists.setdefault(cls, []).append(item.split(" ")[0])
    return lists


def _keys(cell: str) -> list[str]:
    keys: list[str] = []
    for item in _items(cell):
        tokens = item.split(" ")
        if tokens[0] == "…":
            continue
        if len(tokens) > 1 and tokens[0].endswith("_") and tokens[1] == "id":
            keys.append("id")
            continue
        keys.append(tokens[0].removesuffix("[]").removesuffix("?"))
    return keys


def parse_design(text: str) -> dict[str, Design]:
    """The design's "Control store" section, table by table in the design's order."""
    lines = text.splitlines()
    start = next((n for n, row in enumerate(lines) if row.startswith(SECTION)), None)
    if start is None:
        raise ValueError("the design has no section whose title begins '## Control store'")
    end = next((n for n in range(start + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
    header: int | None = None
    design: dict[str, Design] = {}
    for n in range(start, end):
        row = lines[n].strip()
        if not (row.startswith("| ") and row.endswith("|")):
            continue
        cells = [cell.strip() for cell in CELL.split(row[1:-1])]
        if header is None:
            if cells[0] == "Table":
                header = n
            continue
        if len(cells) != 4:
            raise ValueError(f"a row of the section does not hold four cells (line {n + 1}): {row}")
        design[cells[0]] = Design(n + 1, cells[1][0], _lists(cells[1]), _keys(cells[2]))
    if header is None:
        raise ValueError("the section 'Control store' holds no header row")
    return design


def _named(design: Design, name: str) -> str | None:
    return next((cls for cls, names in design.lists.items() if name in names), None)


def _fallback(design: Design) -> str:
    """The class of a column the design names under no class, in a table WITH lists (F-T39-4)."""
    return "C" if "C" in design.lists else "D"


def _against(table: Table, design: Design | None) -> list[str]:
    at = f"L{table.line}: {table.name}"
    out: list[str] = []
    if design is None:
        out.append(at + " is in the DDL and not in the design")
    names = {column.name for column in table.columns}
    if "company_id" not in names:
        out.append(at + " has no company_id column")
    for column in table.columns:
        if column.cls == "A":
            out.append(f"L{column.line}: {table.name}.{column.name} is tagged class A")
        if design is None:
            continue
        named = _named(design, column.name)
        listed = bool(design.lists)
        given = named or (_fallback(design) if listed else design.letter)
        if given == column.cls:
            continue
        head = f"L{column.line}: {table.name}.{column.name} is tagged {column.cls}; the design "
        where = WHERE + str(design.line) + ")"
        if named is None and listed:
            out.append(head + "names no class for it, so it takes class " + given + where)
        else:
            out.append(head + "gives it class " + given + where)
    if design is not None:
        for key in design.keys:
            if key not in names:
                out.append(
                    at
                    + " has no column "
                    + key
                    + ", which the design names"
                    + WHERE
                    + str(design.line)
                    + ")"
                )
        for cls, cols in design.lists.items():
            for name in cols:
                if name not in names:
                    form = at + " has no column " + name + ", which the design names under class "
                    out.append(form + cls + WHERE + str(design.line) + ")")
    return out


def findings(sql: str, design: str) -> list[str]:
    """The grammar's findings first, then table by table, then what the DDL lacks."""
    tables, found, spans, _ = _read(sql)
    wanted = parse_design(design)
    out = [text for _, text in found]
    for table, (begin, end) in zip(tables, spans, strict=True):
        if not any(begin <= line <= end for line, _ in found):
            out += _against(table, wanted.get(table.name))
    present = {table.name for table in tables}
    out += [
        name + " is in the design" + WHERE + str(row.line) + ") and not in the DDL"
        for name, row in wanted.items()
        if name not in present
    ]
    return out


def real_findings() -> list[str]:
    """The two real files, read: the committed DDL against the committed design."""
    return findings(SQL.read_text(encoding="utf-8"), DESIGN.read_text(encoding="utf-8"))


def _section(text: str, title: str) -> list[tuple[int, str]]:
    """The numbered lines of the design section beginning `title`, up to the next `## `."""
    lines = text.splitlines()
    start = next((n for n, row in enumerate(lines) if row.startswith(title)), None)
    if start is None:
        raise ValueError("the design has no section whose title begins '" + title + "'")
    end = next((n for n in range(start + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
    return list(enumerate(lines[start:end], start + 1))


def parse_data_design(text: str) -> dict[str, Design]:
    """The design's "Data store" section (T040): `<schema>.<table>` under the schema heading above
    its row, each with its row's line and class letter - a data row names no column and no key."""
    schema: str | None = None
    design: dict[str, Design] = {}
    for number, row in _section(text, DATA_SECTION):
        heading = DATA_HEADING.match(row.strip())
        if heading is not None:
            schema = heading.group(1)
        elif schema is not None:
            read = DATA_ROW.match(row.strip())
            if read is not None:
                design[schema + "." + read.group(1)] = Design(number, read.group(2), {}, [])
    return design


def _roles_rows(text: str) -> list[tuple[str, int]]:
    """The design's "Database roles" rows: each role's name and its row's line, in row order."""
    rows: list[tuple[str, int]] = []
    for number, row in _section(text, ROLES_SECTION):
        stripped = row.strip()
        if not (stripped.startswith("| ") and stripped.endswith("|")):
            continue
        first = CELL.split(stripped[1:-1])[0].strip()
        if first and first != "Role" and not first.startswith("-"):
            rows.append((first, number))
    return rows


def design_roles(text: str) -> list[str]:
    """The design's "Database roles" section (T040): its rows' first cells, in row order."""
    return [name for name, _ in _roles_rows(text)]


def data_findings(sql: str, design: str) -> list[str]:
    """The qualified grammar's line findings first; then table by table in file order - not in the
    design; in a schema no statement above creates; its columns against the table's class - for a
    table whose lines hold no grammar finding; then what the DDL lacks (T040's D7')."""
    tables, found, spans, schemas = _read(sql, qualified=True)
    wanted = parse_data_design(design)
    out = [text for _, text in found]
    for table, (begin, end) in zip(tables, spans, strict=True):
        if any(begin <= line <= end for line, _ in found):
            continue
        rule = wanted.get(table.name)
        at = f"L{table.line}: {table.name}"
        if rule is None:
            out.append(at + " is in the DDL and not in the design")
            continue
        schema_name = table.name.partition(".")[0]
        if not any(name == schema_name and where < table.line for name, where in schemas):
            out.append(f"L{table.line}: the table {table.name}" + NO_SCHEMA)
        for column in table.columns:
            if column.cls != rule.letter:
                tagged = f"L{column.line}: {table.name}.{column.name} is tagged {column.cls}; "
                given = (
                    "the design gives the table class " + rule.letter + WHERE + str(rule.line) + ")"
                )
                out.append(tagged + given)
    present = {table.name for table in tables}
    out += [
        name + " is in the design" + WHERE + str(row.line) + ") and not in the DDL"
        for name, row in wanted.items()
        if name not in present
    ]
    return out


def real_data_findings() -> list[str]:
    """The two real files, read: the committed data DDL against the committed design (T040)."""
    return data_findings(DATA_SQL.read_text(encoding="utf-8"), DESIGN.read_text(encoding="utf-8"))


def _statement(number: int, line: str) -> Grant | None:
    """The line as one of the roles grammar's eight statements (T040's D5''), or None."""
    for kind, pattern in ROLE_STATEMENTS:
        read = pattern.fullmatch(line)
        if read is None:
            continue
        groups = read.groupdict()
        named = groups.get("grantees")
        grantees = tuple(named.split(", ")) if named is not None else ()
        if kind == "role":
            return Grant(number, kind, (), "", (groups["role"],))
        if kind == "membership":
            return Grant(number, kind, (), groups["role"], grantees)
        privs = tuple(groups["privs"].split(", "))
        if len(set(privs)) != len(privs):
            return None
        target = groups.get("schema") or groups.get("object") or ""
        if kind in ("table", "revoke table") and "." not in target:
            target = "public." + target
        return Grant(number, kind, privs, target, grantees)
    return None


def parse_grants(text: str) -> list[Grant]:
    """The statements of `roles.sql` the grammar reads, in file order; a refused line is nothing."""
    out: list[Grant] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("--"):
            continue
        read = _statement(number, line)
        if read is not None:
            out.append(read)
    return out


def _reaches(role: str, target: str, members: dict[str, set[str]]) -> bool:
    """`role` is a member of `target`, directly or through the file's membership lines
    at any depth."""
    seen: set[str] = set()
    holders = {role}
    while holders - seen:
        holder = (holders - seen).pop()
        seen.add(holder)
        if holder in members.get(target, ()) or "PUBLIC" in members.get(target, ()):
            return True
        holders.update(
            name for name, granted in members.items() if holder in granted or "PUBLIC" in granted
        )
    return False


def roles_findings(
    text: str,
    design: str,
    agent_roles: tuple[str, ...] = AGENT_ROLES,
    protected: tuple[str, ...] = PROTECTED_SCHEMAS,
    writers: tuple[str, ...] = PROTECTED_WRITERS,
) -> list[str]:
    """The grammar's findings first, then the roles against the design, then the writes on the
    protected schemas, then the memberships of its writers - each group in line order (T040's D7'').
    A REVOKE is never a finding: the check is on statements, not the net state (F-T40-5)."""
    out: list[str] = []
    statements: list[Grant] = []
    created: dict[str, int] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("--"):
            continue
        read = _statement(number, line)
        if read is None:
            out.append(_finding(number, NOT_ROLES, line))
            continue
        statements.append(read)
        if read.kind == "role":
            name = read.roles[0]
            if name in created:
                out.append(
                    f"L{number}: the role {name} is created twice (first at L{created[name]})"
                )
            else:
                created[name] = number
    wanted = _roles_rows(design)
    named = {name for name, _ in wanted}
    out += [
        f"L{where}: the role {name} is created and is not in the design"
        for name, where in created.items()
        if name not in named
    ]
    out += [
        name + " is in the design" + WHERE + str(where) + ") and not created"
        for name, where in wanted
        if name not in created
    ]
    members: dict[str, set[str]] = {}
    for grant in statements:
        if grant.kind == "membership":
            members.setdefault(grant.target, set()).update(grant.roles)
        elif grant.kind in ("schema", "tables", "table"):
            writes = [priv for priv in grant.privs if priv in WRITE_PRIVILEGES]
            if grant.target.partition(".")[0] not in protected or not writes:
                continue
            granted = ", ".join(writes)
            on = grant.target + (".*" if grant.kind == "tables" else "")
            out += [
                f"L{grant.line}: {role} is granted {granted} on {on}"
                for role in grant.roles
                if role == "PUBLIC" or role in agent_roles
            ]
    for grant in statements:
        if grant.kind != "membership":
            continue
        for role in grant.roles:
            if role != "PUBLIC" and role not in agent_roles:
                continue
            if grant.target in writers:
                out.append(f"L{grant.line}: {role} is made a member of {grant.target}")
                continue
            through = next(
                (name for name in writers if _reaches(grant.target, name, members)), None
            )
            if through is not None:
                out.append(
                    f"L{grant.line}: {role} is made a member of {grant.target}, "
                    f"through which it reaches {through}"
                )
    return out


def real_roles_findings() -> list[str]:
    """The two real files, read: the committed roles against the committed design (T040)."""
    return roles_findings(ROLES_SQL.read_text(encoding="utf-8"), DESIGN.read_text(encoding="utf-8"))
