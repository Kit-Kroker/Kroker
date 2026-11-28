"""The annotations of the control store's DDL: `docs/data-model/control.sql` against the design.

T039's fast check (R-16), on the standard library alone. `parse_sql` reads the DDL by a LINE
grammar: a `CREATE TABLE <name> (` line opens a body, `);` closes it, and a column line ends
`-- class:<A|B|C|D>`. `parse_design` reads the design's "Control store" section. `findings`
holds the one against the other - the task's three checks (every column tagged, no class A,
`company_id` on every table) and the design's table set, key fields and classes - and returns
its findings as fifteen exact forms. The rows that pin every reading are
`tests/data_model/test_annotations.py`.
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


def _finding(number: int, form: str, line: str) -> str:
    return "L" + str(number) + ": " + form + ": " + line


def _read(text: str) -> tuple[list[Table], list[tuple[int, str]], list[tuple[int, int]]]:
    """The grammar's reading: the tables, its findings by line, and each table's span of lines."""
    lines = text.splitlines()
    tables: list[Table] = []
    found: list[tuple[int, str]] = []
    spans: list[tuple[int, int]] = []
    open_at: int | None = None
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if open_at is None:
            if not line or line.startswith("--"):
                continue
            created = CREATE_TABLE.fullmatch(line)
            if created is not None:
                name = created.group(1)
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
    return tables, found, spans


def parse_sql(text: str) -> list[Table]:
    """The DDL's tables in file order, each with the columns the grammar records."""
    return _read(text)[0]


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
        for cls, listed in design.lists.items():
            for name in listed:
                if name not in names:
                    form = at + " has no column " + name + ", which the design names under class "
                    out.append(form + cls + WHERE + str(design.line) + ")")
    return out


def findings(sql: str, design: str) -> list[str]:
    """The grammar's findings first, then table by table, then what the DDL lacks."""
    tables, found, spans = _read(sql)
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
