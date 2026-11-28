"""The class-B cross-check: every class-B column of `control.sql` has a class-B contract field.

This file pins R-16's third check (T044): every class-B column of `docs/data-model/control.sql`
(read by T039's `annotations.parse_sql`) corresponds to a field marked
`x-kroker-content-class: B` in the control plane's documents under `api/control-plane/`
(read by `yaml.safe_load`). A field corresponds by name: the column's name is a key of a
`properties` mapping whose value carries the marker with exactly the string `B`. The cross-check
H09 is marked as an expected failure until Phase 5 lands; T077 removes that mark. H01-H08 are
the readers' rows and the fixture rows: they pass today and are written by qa-happy (T044); the
refusals (C01-C13) are written by qa-chaos in this same file, each on a copy under `tmp_path`.
"""

from pathlib import Path

import pytest
import yaml

from tests.data_model import annotations

ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "docs" / "data-model" / "control.sql"
CONTRACT = ROOT / "api" / "control-plane"
MARKER = "x-kroker-content-class"


def class_b_columns(text: str | None = None) -> list[tuple[str, str, int]]:
    """The class-B columns of control.sql, each (table, column, line), in the file's order."""
    source = SQL.read_text(encoding="utf-8") if text is None else text
    return [
        (table.name, column.name, column.line)
        for table in annotations.parse_sql(source)
        for column in table.columns
        if column.cls == "B"
    ]


def marked_fields(directory: Path = CONTRACT) -> dict[str, list[str]]:
    """Each field name marked B under the directory, with its locations, sorted by path.

    A field is a value under a `properties` mapping, wherever that mapping stands. A location is
    `<path>#<dotted key path>`, the path relative to the repository when the file lies in it and
    as given otherwise; list positions are their index. A file that is not YAML, or does not load
    as a mapping, stops the reader with a ValueError naming the file.
    """
    found: dict[str, list[str]] = {}
    for path in sorted(directory.rglob("*.yaml"), key=lambda item: item.as_posix()):
        location = _location(path)
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as error:
            raise ValueError(f"{location} is not YAML: {error}") from error
        if not isinstance(document, dict):
            raise ValueError(f"{location} does not load as a mapping")
        _visit(document, (), location, found)
    return found


def missing_fields(columns: list[tuple[str, str, int]], fields: dict[str, list[str]]) -> list[str]:
    """One line per column whose name is not a key of fields, in the order of columns."""
    return [
        f"{table}.{column} (control.sql:{line}) has no field marked {MARKER}: B "
        "in the control-plane contract"
        for table, column, line in columns
        if column not in fields
    ]


def _location(path: Path) -> str:
    """The file's path from the repository's root when it lies there, else as given."""
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _visit(node: object, keys: tuple[str, ...], location: str, found: dict[str, list[str]]) -> None:
    """Record each field marked B under node's `properties`, then walk every child."""
    if isinstance(node, dict):
        properties = node.get("properties")
        if isinstance(properties, dict):
            for name, field in properties.items():
                if isinstance(field, dict) and field.get(MARKER) == "B":
                    where = ".".join([*keys, "properties", str(name)])
                    found.setdefault(str(name), []).append(f"{location}#{where}")
        for key, value in node.items():
            _visit(value, (*keys, str(key)), location, found)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _visit(value, (*keys, str(index)), location, found)


# H01 — D2: class_b_columns() on the real control.sql: each tuple is a column the reader reads as
# class B, in the file's order, the list not empty, no two share a table and a column; and the
# reverse inclusion (Amendment 4 (c)): the list equals the parser's own class-B columns.
def test_h01_the_real_class_b_columns_are_the_readers_class_b_columns() -> None:
    failures: list[str] = []
    columns = class_b_columns()
    if not columns:
        failures.append("class_b_columns() on control.sql is empty")
    read = {
        (table.name, column.name, column.line): column.cls
        for table in annotations.parse_sql(SQL.read_text(encoding="utf-8"))
        for column in table.columns
    }
    for table, column, line in columns:
        if read.get((table, column, line)) != "B":
            failures.append(f"{table}.{column} at line {line} is not a class-B column")
    lines = [line for _, _, line in columns]
    if lines != sorted(lines):
        failures.append(f"the columns are not in the file's order: lines {lines}")
    names = [(table, column) for table, column, _ in columns]
    for name in sorted({name for name in names if names.count(name) > 1}):
        failures.append(f"{name[0]}.{name[1]} is listed {names.count(name)} times")
    parsed = {
        (table.name, column.name, column.line)
        for table in annotations.parse_sql(SQL.read_text(encoding="utf-8"))
        for column in table.columns
        if column.cls == "B"
    }
    for extra in sorted(set(columns) - parsed):
        failures.append(f"{extra} is listed, but the parser reads it as no class-B column")
    for missing in sorted(parsed - set(columns)):
        failures.append(f"{missing} is read as class B by the parser, but is not listed")
    assert failures == []


# H02 — D2: on a fixture DDL under tmp_path, a class-B column is listed; a C and a D one are not;
# two tables' same-named columns are two tuples.
def test_h02_a_fixture_ddl_lists_its_class_b_columns_only(tmp_path: Path) -> None:
    ddl = tmp_path / "control.sql"
    ddl.write_text(
        "CREATE TABLE one (\n"
        "    id text NOT NULL, -- class:D\n"
        "    name text, -- class:B\n"
        "    colour text, -- class:C\n"
        ");\n"
        "\n"
        "CREATE TABLE two (\n"
        "    name text, -- class:B\n"
        "    note text, -- class:B\n"
        ");\n",
        encoding="utf-8",
    )
    failures: list[str] = []
    found = class_b_columns(ddl.read_text(encoding="utf-8"))
    expected = [("one", "name", 3), ("two", "name", 8), ("two", "note", 9)]
    if not found:
        failures.append("the fixture's class-B columns are empty")
    if found != expected:
        failures.append(f"class_b_columns() returns {found}, expected {expected}")
    assert failures == []


# H03 — D5: marked_fields on a fixture directory: a property marked B is a key, its location the
# file's path and the dotted key path; a property under items and one under oneOf are found.
def test_h03_a_marked_property_is_a_key_at_its_dotted_location(tmp_path: Path) -> None:
    contract = tmp_path / "contract"
    contract.mkdir()
    document = contract / "a.yaml"
    document.write_text(
        "components:\n"
        "  schemas:\n"
        "    Thread:\n"
        "      type: object\n"
        "      properties:\n"
        "        title:\n"
        "          type: string\n"
        f"          {MARKER}: B\n"
        "    Lists:\n"
        "      type: array\n"
        "      items:\n"
        "        type: object\n"
        "        properties:\n"
        "          text:\n"
        "            type: string\n"
        f"            {MARKER}: B\n"
        "    Either:\n"
        "      oneOf:\n"
        "        - type: object\n"
        "          properties:\n"
        "            rows:\n"
        "              type: string\n"
        f"              {MARKER}: B\n",
        encoding="utf-8",
    )
    found = marked_fields(contract)
    where = document.as_posix()
    expected = {
        "title": [f"{where}#components.schemas.Thread.properties.title"],
        "text": [f"{where}#components.schemas.Lists.items.properties.text"],
        "rows": [f"{where}#components.schemas.Either.oneOf.0.properties.rows"],
    }
    failures: list[str] = []
    if not found:
        failures.append("marked_fields() on the fixture is empty")
    if found != expected:
        failures.append(f"marked_fields() returns {found}, expected {expected}")
    assert failures == []


# H04 — D5: a property marked D, C, b, true, "B " or 1 is not a key: the value is the str B.
def test_h04_only_the_exact_string_b_marks_a_field(tmp_path: Path) -> None:
    contract = tmp_path / "contract"
    contract.mkdir()
    lines = ["properties:", "  ok:", "    type: string", f"    {MARKER}: B"]
    for name, value in (
        ("d", "D"),
        ("c", "C"),
        ("lower", "b"),
        ("yes", "true"),
        ("spaced", '"B "'),
        ("one", "1"),
    ):
        lines += [f"  {name}:", "    type: string", f"    {MARKER}: {value}"]
    (contract / "a.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    failures: list[str] = []
    found = marked_fields(contract)
    if set(found) != {"ok"}:
        failures.append(f"marked_fields() keys are {sorted(found)}, expected ['ok']")
    assert failures == []


# H05 — D5: the marker on a mapping that is not a field (a schema's root, an operation, an items
# node) is no field.
def test_h05_the_marker_on_a_mapping_that_is_no_field_is_no_field(tmp_path: Path) -> None:
    contract = tmp_path / "contract"
    contract.mkdir()
    (contract / "a.yaml").write_text(
        "Root:\n"
        f"  {MARKER}: B\n"
        "  type: object\n"
        "  properties:\n"
        "    plain:\n"
        "      type: string\n"
        "paths:\n"
        "  /x:\n"
        "    get:\n"
        f"      {MARKER}: B\n"
        "Arr:\n"
        "  type: array\n"
        f"  {MARKER}: B\n"
        "  items:\n"
        f"    {MARKER}: B\n"
        "    type: string\n",
        encoding="utf-8",
    )
    failures: list[str] = []
    found = marked_fields(contract)
    if found:
        failures.append(f"marked_fields() finds {sorted(found)}, expected none")
    assert failures == []


# H06 — D5: a file not ending .yaml is not read; an empty directory gives {}.
def test_h06_only_yaml_files_are_read_and_an_empty_directory_is_empty(tmp_path: Path) -> None:
    contract = tmp_path / "contract"
    contract.mkdir()
    empty = tmp_path / "empty"
    empty.mkdir()
    (contract / "a.yml").write_text(
        f"properties:\n  name:\n    type: string\n    {MARKER}: B\n", encoding="utf-8"
    )
    failures: list[str] = []
    if marked_fields(contract) != {}:
        failures.append(f"a .yml file is read: {marked_fields(contract)}")
    if marked_fields(empty) != {}:
        failures.append(f"an empty directory gives {marked_fields(empty)}, expected {{}}")
    assert failures == []


# H07 — D5: a file that does not load as a mapping stops the reader, and the error names the file.
def test_h07_a_file_that_is_not_a_mapping_stops_the_reader_naming_it(tmp_path: Path) -> None:
    contract = tmp_path / "contract"
    contract.mkdir()
    path = contract / "a.yaml"
    path.write_text("- one\n- two\n", encoding="utf-8")
    with pytest.raises(ValueError) as raised:
        marked_fields(contract)
    assert path.as_posix() in str(raised.value)


# H08 — D5: missing_fields: a column with a field gives nothing; a name without one gives exactly
# its column's line, in the columns' order; a field with no column gives nothing.
def test_h08_missing_fields_names_exactly_the_columns_without_a_field() -> None:
    failures: list[str] = []
    columns = [("one", "name", 3), ("two", "goal", 9), ("two", "text", 4)]
    fields = {"name": ["a.yaml#x"], "zzz": ["a.yaml#y"]}
    expected = [
        "two.goal (control.sql:9) has no field marked x-kroker-content-class: B "
        "in the control-plane contract",
        "two.text (control.sql:4) has no field marked x-kroker-content-class: B "
        "in the control-plane contract",
    ]
    if not columns:
        failures.append("the fixture's columns are empty")
    if missing_fields(columns, fields) != expected:
        failures.append(f"missing_fields() returns {missing_fields(columns, fields)}")
    if missing_fields([("one", "name", 3)], fields) != []:
        failures.append("a column with a field is reported")
    assert failures == []


# H09 — D3, D5: the cross-check: every class-B column of control.sql has a class-B field in the
# control plane's contract. Marked until Phase 5 lands; T077 removes this mark.
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "the control-plane contract carries no class-B field until Phase 5 lands; "
        "T077 removes this mark"
    ),
)
def test_every_class_b_column_has_a_class_b_field() -> None:
    assert missing_fields(class_b_columns(), marked_fields()) == []


# --- T044: C01–C13, written by qa-chaos ---


import re


def _tree_ddl() -> str:
    """The tree's control.sql, for its text only."""
    return SQL.read_text(encoding="utf-8")


def _first_b() -> tuple[str, str, int]:
    """The first class-B column the reader returns on the tree's control.sql."""
    columns = class_b_columns(_tree_ddl())
    assert columns, "premise: control.sql has no class-B column"
    return columns[0]


def _marks(text: str) -> dict[str, object]:
    """A marker B for every column name the DDL text holds in class B."""
    return {column: "B" for _, column, _ in class_b_columns(text)}


def _directory(
    tmp_path: Path,
    folder: str,
    marks: dict[str, object],
    file: str = "fields.yaml",
    root: dict[str, object] | None = None,
) -> Path:
    """A directory holding one document: a schema with a property per name in `marks`.

    A property's marker is the name's value; None leaves it unmarked. `root` adds keys to the
    schema itself.
    """
    properties = {
        name: {"type": "string"} if value is None else {"type": "string", MARKER: value}
        for name, value in marks.items()
    }
    schema = {"type": "object", **(root or {}), "properties": properties}
    directory = tmp_path / folder
    directory.mkdir(parents=True, exist_ok=True)
    document = {"components": {"schemas": {"Fields": schema}}}
    (directory / file).write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return directory


def _said(text: str, directory: Path) -> list[str]:
    """The referee: missing_fields over the two readers."""
    return missing_fields(class_b_columns(text), marked_fields(directory))


def _missing_line(table: str, column: str, line: int) -> str:
    """D5's line for a column with no field, written out here and not taken from the referee."""
    return (
        f"{table}.{column} (control.sql:{line}) has no field marked x-kroker-content-class: B "
        "in the control-plane contract"
    )


def _lines_of(text: str, name: str) -> list[str]:
    """D5's lines for every class-B column of `name`, in the file's order."""
    return [_missing_line(*column) for column in class_b_columns(text) if column[1] == name]


def _control(tmp_path: Path, claim: str, text: str) -> Path:
    """The control: a field marked B per class-B name, refused by nothing; its directory."""
    directory = _directory(tmp_path, "control", _marks(text))
    said = _said(text, directory)
    assert said == [], f"{claim}: expected to refuse; the control (unedited) returned {said}"
    return directory


def _refused(claim: str, text: str, directory: Path, expected: list[str]) -> None:
    """The claim is refused by exactly `expected`."""
    said = _said(text, directory)
    assert expected, f"{claim}: premise: no line is expected of missing_fields"
    assert said == expected, f"{claim}: missing_fields is expected to say {expected}, said {said}"


def _field_claim(tmp_path: Path, claim: str, value: object, folder: str = "claimed") -> None:
    """The first class-B name's field carries `value` as its marker: its columns are missing."""
    text, (_, name, _) = _tree_ddl(), _first_b()
    _control(tmp_path, claim, text)
    claimed = _directory(tmp_path, folder, {**_marks(text), name: value})
    _refused(f"{claim} (field {name!r})", text, claimed, _lines_of(text, name))


def _edited(text: str, line: int, old: str, new: str) -> str:
    """The DDL text with one match of the pattern `old` on line `line` replaced by `new`."""
    lines = text.splitlines(keepends=True)
    lines[line - 1], count = re.subn(old, new, lines[line - 1])
    assert count == 1, f"premise: {count} matches of {old!r} on control.sql:{line}"
    return "".join(lines)


# C01 — a column re-tagged C to B: it is now owed a field and has none (H08).
def test_c01_a_column_retagged_b_is_missing(tmp_path: Path) -> None:
    text = _tree_ddl()
    names = set(_marks(text))
    unmarked = [
        (table.name, column.name, column.line)
        for table in annotations.parse_sql(text)
        for column in table.columns
        if column.cls == "C" and column.name not in names
    ]
    assert unmarked, "premise: no class-C column of a name that no class-B column has"
    table, name, line = unmarked[0]
    claim = f"C01 (H08): {table}.{name} re-tagged C to B"
    control = _control(tmp_path, claim, text)
    claimed = _edited(text, line, r"-- class:C\b", "-- class:B")
    _refused(claim, claimed, control, [_missing_line(table, name, line)])


# C02 — a class-B column renamed to a name no field carries.
def test_c02_a_renamed_class_b_column_is_missing(tmp_path: Path) -> None:
    text = _tree_ddl()
    table, name, line = _first_b()
    renamed = f"{name}_renamed"
    claim = f"C02 (H08): {table}.{name} renamed {renamed}"
    control = _control(tmp_path, claim, text)
    assert renamed not in marked_fields(control), f"premise: a field {renamed!r} exists"
    claimed = _edited(text, line, rf"^(\s*){name}\b", rf"\g<1>{renamed}")
    _refused(claim, claimed, control, [_missing_line(table, renamed, line)])


# C03 — the marker moved from the field to its schema's root: a root is no field (H05).
def test_c03_a_marker_on_the_schema_root_is_missing(tmp_path: Path) -> None:
    text, (_, name, _) = _tree_ddl(), _first_b()
    claim = f"C03 (H05): the marker of {name!r} moved to the schema's root"
    _control(tmp_path, claim, text)
    marks = {**_marks(text), name: None}
    claimed = _directory(tmp_path, "claimed", marks, root={MARKER: "B"})
    _refused(claim, text, claimed, _lines_of(text, name))


# C04 — the marker lower-cased (H04).
def test_c04_a_lower_case_marker_is_missing(tmp_path: Path) -> None:
    _field_claim(tmp_path, "C04 (H04): the marker set to 'b'", "b")


# C05 — a field of the column's name marked as another class.
def test_c05_a_field_marked_d_is_missing(tmp_path: Path) -> None:
    _field_claim(tmp_path, "C05 (H04): the marker set to 'D'", "D")


# C06 — the field marked B outside the control plane, in a stand-in for api/ingest/ beside one for
# api/control-plane/: the control plane's stand-in, read by name, does not see it (H08).
def test_c06_a_field_outside_the_control_plane_is_not_seen(tmp_path: Path) -> None:
    text, (_, name, _) = _tree_ddl(), _first_b()
    claim = f"C06 (H08): {name!r} marked B in a stand-in for api/ingest/ alone"
    assert CONTRACT == ROOT / "api" / "control-plane", f"premise: {claim}: CONTRACT {CONTRACT}"
    assert marked_fields.__defaults__ == (CONTRACT,), f"premise: {claim}: the reader's default"
    assert CONTRACT.is_dir() and any(CONTRACT.rglob("*.yaml")), f"premise: {claim}: {CONTRACT}"
    marks = _marks(text)
    ingest = _directory(tmp_path, "api/ingest", {name: "B"})
    assert name in marked_fields(ingest), f"premise: {claim}: the stand-in holds no field"
    plane = _directory(tmp_path, "api/control-plane", marks)
    said = _said(text, plane)
    assert said == [], f"{claim}: expected to refuse; the control (field present) said {said}"
    others = {other: value for other, value in marks.items() if other != name}
    plane = _directory(tmp_path, "api/control-plane", others)
    _refused(claim, text, plane, _lines_of(text, name))


# C07 — a property of another name marked B in place of the column's.
def test_c07_a_marked_field_of_another_name_is_missing(tmp_path: Path) -> None:
    text, (_, name, _) = _tree_ddl(), _first_b()
    claim = f"C07 (H08): {name!r} unmarked, {name + '_other'!r} marked B"
    _control(tmp_path, claim, text)
    marks = {**_marks(text), name: None, f"{name}_other": "B"}
    _refused(claim, text, _directory(tmp_path, "claimed", marks), _lines_of(text, name))


# C08 — a document that is a list: the reader stops, naming the file (H07).
def test_c08_a_document_that_is_a_list_stops_the_reader(tmp_path: Path) -> None:
    _, name, _ = _first_b()
    claim = "C08 (H07): the document becomes a list"
    control = _directory(tmp_path, "control", {name: "B"})
    said = marked_fields(control)
    assert name in said, f"{claim}: expected to stop; the control returned {said}"
    document = yaml.safe_load((control / "fields.yaml").read_text(encoding="utf-8"))
    claimed = tmp_path / "claimed"
    claimed.mkdir()
    listed = claimed / "fields.yaml"
    listed.write_text(yaml.safe_dump([document]), encoding="utf-8")
    with pytest.raises(ValueError) as raised:
        said = marked_fields(claimed)
        pytest.fail(f"{claim}: marked_fields is expected to stop, returned {said}")
    assert listed.as_posix() in str(raised.value), (
        f"{claim}: marked_fields is expected to name {listed}, said {raised.value}"
    )


# C09 — a field marked B for a column that does not exist: no failure (F-T44-2).
def test_c09_a_marked_field_without_a_column_is_no_failure(tmp_path: Path) -> None:
    text = _tree_ddl()
    claim = "C09 (H08): a field marked B that no column has"
    control = _control(tmp_path, claim, text)
    marks = {**_marks(text), "no_such_column": "B"}
    claimed = _directory(tmp_path, "claimed", marks)
    assert "no_such_column" in marked_fields(claimed), f"premise: {claim}: the field is not read"
    said, before = _said(text, claimed), _said(text, control)
    assert said == before, f"{claim}: missing_fields is expected to say {before}, said {said}"


# C10 — the name that class-B columns share: one field of it satisfies every column of it, and
# without the field every column of it is missing (H01, H08).
def test_c10_one_field_satisfies_every_column_of_its_name(tmp_path: Path) -> None:
    text = _tree_ddl()
    names = [column for _, column, _ in class_b_columns(text)]
    shared = [column for column in names if names.count(column) > 1]
    assert shared, f"premise: C10 (H01, H08): no two class-B columns share a name: {names}"
    name = shared[0]
    claim = f"C10 (H01, H08): one field {name!r} for its {names.count(name)} columns"
    _control(tmp_path, claim, text)
    one = _directory(tmp_path, "one", _marks(text))
    found = marked_fields(one).get(name, [])
    assert len(found) == 1, f"{claim}: premise: fields of the name {found}"
    said = _said(text, one)
    assert said == [], f"{claim}: missing_fields is expected to say [], said {said}"
    none = _directory(tmp_path, "none", {**_marks(text), name: None})
    _refused(f"{claim}, the field unmarked", text, none, _lines_of(text, name))


# C11 — a DDL with no class-B column asks for nothing, whatever the documents hold.
def test_c11_a_ddl_without_class_b_asks_nothing(tmp_path: Path) -> None:
    text = _tree_ddl()
    claim = "C11 (H08): every class-B column re-tagged C"
    control = _control(tmp_path, claim, text)
    claimed = text
    for _, _, line in class_b_columns(text):
        claimed = _edited(claimed, line, r"-- class:B\b", "-- class:C")
    assert class_b_columns(claimed) == [], f"premise: {claim}: {class_b_columns(claimed)}"
    empty = tmp_path / "empty"
    empty.mkdir()
    other = _directory(tmp_path, "other", {"no_such_column": "B"})
    before = _said(text, control)
    for directory in (control, empty, other):
        said = _said(claimed, directory)
        assert said == before, f"{claim}, on {directory.name}: expected {before}, said {said}"


# C12 — the B field in a `.yml` file: not read (H06).
def test_c12_a_field_in_a_yml_file_is_missing(tmp_path: Path) -> None:
    text, (_, name, _) = _tree_ddl(), _first_b()
    claim = f"C12 (H06): {name!r} marked B in a .yml file alone"
    _control(tmp_path, claim, text)
    claimed = _directory(tmp_path, "claimed", {**_marks(text), name: None})
    _directory(tmp_path, "claimed", {name: "B"}, file="more.yml")
    _refused(claim, text, claimed, _lines_of(text, name))


# C13 — the marker as YAML `true` or `1`: not the string B, so no field.
def test_c13_a_marker_true_or_one_is_missing(tmp_path: Path) -> None:
    for folder, value in (("true", True), ("one", 1)):
        _field_claim(tmp_path, f"C13 (H04): the marker set to {value!r}", value, folder)
