"""The queue map's contract: every activity under src/ has exactly one queue class in the map.

This file pins `docs/data-model/queues.md` (T043, R-17, ADR-9's amendment): every activity
definition under `src/` has exactly one of the eight queue classes of `zones.md`, counted once
by its registered name; the evaluator classes hold Lab activities only (`src/sdlc/lab/`); and a
name that no defn carries is marked `planned`, held to a tracked line that holds it (H16) and,
where a change request gives it, to that request's table (H19). H01-H18 are written by qa-happy
(T043): each reads the map through `read_map()` and the walk through `activity_defns()`.
The refusals (C01-C29) are written by qa-chaos in `test_queue_map_chaos.py`, each on a
copy of the map under `tmp_path`. The walk is the standard library's `ast`; the one import is
`sdlc.pools`, inside H15 and never at the top of the file; `sdlc.worker` is never imported.
"""

import ast
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
MAP = ROOT / "docs" / "data-model" / "queues.md"
ZONES = ROOT / "docs" / "data-model" / "zones.md"

_H1 = "Queues: the activity → queue class map"
_H2S = [
    "How to read this map",
    "The eight classes",
    "Activities",
    "Planned activities",
    "What the table does not hold",
    "What is built",
    "Where the rules come from",
]
_HEADERS = {
    "classes": "| Class | Zone | Runs | Activities |",
    "activities": "| Activity | Defined in | Class | By |",
    "planned": "| Activity | Class | Named at | Status |",
}
_SECTIONS = {
    "The eight classes": "classes",
    "Activities": "activities",
    "Planned activities": "planned",
}
_ZONE_HEADER = "| Queue | Zone | Runs | Polled by | Enforced by |"
_FAKES = "src/sdlc/demo/fakes.py"
_LAB = "src/sdlc/lab/"
_EVALUATORS = ("kroker-eval", "kroker-hidden")
_ADR = ROOT / "docs" / "adr.md"
_POOLS = SRC / "sdlc" / "pools.py"
_REGISTER = (" will ", "will be", "soon", "in the future", "TODO", "TBD", "to be built")


def _name(cell: str) -> str:
    """A cell's name: the cell without its backticks, when it is backticked."""
    if _ticked(cell):
        return cell[1:-1]
    return cell


def _ticked(cell: str) -> bool:
    """Whether a cell is one name in backticks."""
    return len(cell) > 2 and cell.startswith("`") and cell.endswith("`")


def _at(row: list[str], index: int) -> str:
    """A cell of a row, or the empty string when the row is shorter."""
    return row[index] if index < len(row) else ""


def _cells(line: str) -> list[str]:
    """The cells of a table line, stripped."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _anchors(cell: str) -> list[tuple[str, int]]:
    """The `path:line` anchors in a cell, in the order the cell gives them."""
    return [(path, int(line)) for path, line in re.findall(r"`([^`]+):(\d+)`", cell)]


def _is_separator(line: str) -> bool:
    """A separator row: pipes, dashes, colons and spaces alone, a dash at least."""
    stripped = line.strip()
    return "-" in stripped and set(stripped) <= set("|-: ")


def _scan(text: str) -> tuple[list[str], list[str], list[tuple[str, str, str, list[list[str]]]]]:
    """The H1 texts, the H2 texts, and each table as (its H2, its header, its separator, its rows).

    The separator is the block's second line, or the empty string when the block is one line.
    """
    h1: list[str] = []
    h2: list[str] = []
    tables: list[tuple[str, str, str, list[list[str]]]] = []
    section = ""
    fenced = False
    block: list[str] = []
    for line in [*text.splitlines(), ""]:
        stripped = line.strip()
        if not fenced and stripped.startswith("|"):
            block.append(stripped)
            continue
        if block:
            separator = block[1] if len(block) > 1 else ""
            tables.append((section, block[0], separator, [_cells(row) for row in block[2:]]))
            block = []
        if stripped.startswith("```"):
            fenced = not fenced
        elif fenced:
            continue
        elif line.startswith("# "):
            h1.append(line[2:].strip())
        elif line.startswith("## "):
            section = line[3:].strip()
            h2.append(section)
    return h1, h2, tables


def activity_defns(root: Path = SRC) -> dict[str, list[tuple[str, int]]]:
    """Every activity defn under `root`, by registered name: its (path, line) pairs, in path order.

    The registered name is the `name=` keyword of its `@activity.defn(...)` call, else the
    function's name. The path is relative to the repository, as a posix string; the line is the
    `def` statement's.
    """
    found: dict[str, list[tuple[str, int]]] = {}
    for path in sorted(root.rglob("*.py"), key=lambda item: item.as_posix()):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        try:
            rel = path.relative_to(ROOT).as_posix()
        except ValueError:
            rel = path.as_posix()
        defs = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        for node in sorted(defs, key=lambda item: item.lineno):
            name = _registered(node)
            if name is not None:
                found.setdefault(name, []).append((rel, node.lineno))
    return found


def _registered(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    """The registered name of a defn, or None when the function is not an activity."""
    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        target = call.func if call is not None else decorator
        if not (
            isinstance(target, ast.Attribute)
            and target.attr == "defn"
            and isinstance(target.value, ast.Name)
            and target.value.id == "activity"
        ):
            continue
        if call is not None:
            for keyword in call.keywords:
                if (
                    keyword.arg == "name"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                ):
                    return keyword.value.value
        return node.name
    return None


def read_map(path: Path = MAP) -> dict[str, Any]:
    """The map, parsed: its `h1` and `h2` texts, and its three tables by key.

    The keys are `classes`, `activities` and `planned`; each is a list of rows, a row the list of
    its cells, the header row not among them. The key `text` holds the file's text. It raises
    `AssertionError`, naming `path`, when the file is absent or D7's shape fails: one H1, the
    three tables under their sections with their header rows exact and a separator row under
    each, and no other table.
    """
    if not path.is_file():
        raise AssertionError(f"{path}: the map is absent")
    text = path.read_text(encoding="utf-8")
    h1, h2, tables = _scan(text)
    if len(h1) != 1:
        raise AssertionError(f"{path}: {len(h1)} H1 headings, D7 gives one")
    parsed: dict[str, Any] = {"text": text, "h1": h1, "h2": h2}
    for section, header, separator, rows in tables:
        key = _SECTIONS.get(section)
        if key is None:
            raise AssertionError(f"{path}: a table under {section!r}; D7 gives three sections")
        if header != _HEADERS[key]:
            raise AssertionError(
                f"{path}: the {key} header is {header!r}, D7 gives {_HEADERS[key]!r}"
            )
        if not _is_separator(separator):
            raise AssertionError(f"{path}: the {key} table has no separator row under its header")
        if key in parsed:
            raise AssertionError(f"{path}: more than one table under {section!r}")
        parsed[key] = rows
    missing = [key for key in _HEADERS if key not in parsed]
    if missing:
        raise AssertionError(f"{path}: no table for {missing}")
    return parsed


def _zone_rows() -> dict[str, list[str]]:
    """zones.md's queue table, by class: each row's cells, the key first."""
    if not ZONES.is_file():
        raise AssertionError(f"{ZONES}: absent")
    _, _, tables = _scan(ZONES.read_text(encoding="utf-8"))
    found = [rows for _, header, _, rows in tables if header == _ZONE_HEADER]
    if len(found) != 1:
        raise AssertionError(f"{ZONES}: {len(found)} queue tables, expected one")
    return {_name(row[0]): row for row in found[0]}


def _harness_lines() -> dict[str, set[int]]:
    """Each string literal of HARNESS_ACTIVITIES in pools.py, by value, its line numbers."""
    tree = ast.parse(_POOLS.read_text(encoding="utf-8"), filename=str(_POOLS))
    found: dict[str, set[int]] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "HARNESS_ACTIVITIES"
            and node.value is not None
        ):
            for inner in ast.walk(node.value):
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                    found.setdefault(inner.value, set()).add(inner.lineno)
    return found


def _same_as_zones(parsed: dict[str, Any], index: int, label: str) -> list[str]:
    """Each class row's cell at `index` equals zones.md's cell of its class."""
    zones = _zone_rows()
    rows = parsed["classes"]
    failures: list[str] = []
    if not rows:
        failures.append("the classes table holds no rows")
    for row in rows:
        key = _name(_at(row, 0))
        zone_row = zones.get(key)
        if zone_row is None:
            failures.append(f"{key}: not a class of zones.md's queue table")
        elif _at(row, index) != _at(zone_row, index):
            failures.append(
                f"{key}: {label} cell {_at(row, index)!r}, zones.md gives {_at(zone_row, index)!r}"
            )
    return failures


def h01(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D7: one H1, exactly the map's title; the H2s exactly D7's seven, in order."""
    failures: list[str] = []
    if parsed["h1"] != [_H1]:
        failures.append(f"H1 headings are {parsed['h1']!r}, expected {[_H1]!r}")
    if parsed["h2"] != _H2S:
        failures.append(f"H2 headings are {parsed['h2']!r}, expected {_H2S!r}")
    return failures


def h02(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D3, D7: the classes table holds exactly zones.md's eight keys, in zones.md's order."""
    zones = _zone_rows()
    rows = parsed["classes"]
    failures: list[str] = []
    if len(rows) != len(zones):
        failures.append(f"the classes table holds {len(rows)} rows, expected {len(zones)}")
    for number, row in enumerate(rows, 1):
        if len(row) != 4:
            failures.append(f"classes row {number} has {len(row)} cells, expected 4")
        if not _ticked(_at(row, 0)):
            failures.append(f"classes row {number}: key {_at(row, 0)!r} is not in backticks")
    keys = [_name(_at(row, 0)) for row in rows]
    if keys != list(zones):
        failures.append(f"the classes keys are {keys}, zones.md gives {list(zones)}")
    return failures


def h03(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D7, D3: each classes row's Zone cell is zones.md's Zone cell of its class."""
    return _same_as_zones(parsed, 1, "Zone")


def h04(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D7, F-T43-11: each classes row's Runs cell is zones.md's Runs cell of its class."""
    return _same_as_zones(parsed, 2, "Runs")


def h05(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D7: each Activities cell is a bare integer, the live rows whose Class is that class."""
    rows = parsed["classes"]
    live = parsed["activities"]
    failures: list[str] = []
    if not rows:
        failures.append("the classes table holds no rows")
    if not live:
        failures.append("the activities table holds no rows")
    counts = Counter(_at(row, 2) for row in live)
    for row in rows:
        key = _name(_at(row, 0))
        cell = _at(row, 3)
        if not re.fullmatch(r"\d+", cell):
            failures.append(f"{key}: Activities cell {cell!r} is not a bare integer")
        elif int(cell) != counts.get(key, 0):
            failures.append(
                f"{key}: Activities {cell}, the live rows of this class number {counts.get(key, 0)}"
            )
    return failures


def h06(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D7: the live table's keys are in backticks, unique, and in the byte order."""
    live = parsed["activities"]
    failures: list[str] = []
    if not live:
        failures.append("the activities table holds no rows")
    for number, row in enumerate(live, 1):
        if len(row) != 4:
            failures.append(f"activities row {number} has {len(row)} cells, expected 4")
        if not _ticked(_at(row, 0)):
            failures.append(f"activities row {number}: key {_at(row, 0)!r} is not in backticks")
    keys = [_name(_at(row, 0)) for row in live]
    for key in sorted({key for key in keys if keys.count(key) > 1}):
        failures.append(f"{key}: {keys.count(key)} live rows, expected one")
    if keys != sorted(keys):
        failures.append("the activities keys are not in byte order")
    return failures


def h07(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D4, D5: every defn's registered name is a live key, and each exactly once."""
    failures: list[str] = []
    if not defns:
        failures.append("the walk finds no activity defn under src/")
    keys = [_name(_at(row, 0)) for row in parsed["activities"]]
    for name in sorted(defns):
        count = keys.count(name)
        if count != 1:
            failures.append(f"{name}: {count} live rows, the walk finds it once")
    return failures


def h08(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D5: every live key is a registered name that a defn carries."""
    live = parsed["activities"]
    failures: list[str] = []
    if not live:
        failures.append("the activities table holds no rows")
    for row in live:
        key = _name(_at(row, 0))
        if key not in defns:
            failures.append(f"{key}: no activity defn carries this name")
    return failures


def h09(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D3, D7: every live Class cell is one of the eight classes, bare."""
    valid = list(_zone_rows())
    live = parsed["activities"]
    failures: list[str] = []
    if not live:
        failures.append("the activities table holds no rows")
    for row in live:
        key = _name(_at(row, 0))
        if _at(row, 2) not in valid:
            failures.append(f"{key}: Class cell {_at(row, 2)!r} is not one of the eight classes")
    return failures


def h10(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D10(b), ADR-9: no live row is in kroker-orchestrator, which holds workflows only."""
    live = parsed["activities"]
    failures: list[str] = []
    if not live:
        failures.append("the activities table holds no rows")
    for row in live:
        if _at(row, 2) == "kroker-orchestrator":
            failures.append(f"{_name(_at(row, 0))}: a live row in kroker-orchestrator")
    return failures


def h11(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D8: every Defined in path of a kroker-eval or kroker-hidden row is under src/sdlc/lab/."""
    live = parsed["activities"]
    failures: list[str] = []
    if not live:
        failures.append("the activities table holds no rows")
    for row in live:
        if _at(row, 2) not in _EVALUATORS:
            continue
        key = _name(_at(row, 0))
        anchors = _anchors(_at(row, 1))
        if not anchors:
            failures.append(f"{key}: no path:line anchor in Defined in")
        for path, _ in anchors:
            if not path.startswith(_LAB):
                failures.append(f"{key}: {path} is not under {_LAB}")
    return failures


def h12(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D5, D7: each Defined in cell cites each defn of its key once, at its def line, fakes last."""
    live = parsed["activities"]
    failures: list[str] = []
    if not live:
        failures.append("the activities table holds no rows")
    for row in live:
        key = _name(_at(row, 0))
        cell = _at(row, 1)
        if not re.fullmatch(r"`[^`]+:\d+`(?:, `[^`]+:\d+`)*", cell):
            failures.append(f"{key}: Defined in {cell!r} is not path:line anchors in backticks")
            continue
        if key not in defns:
            continue
        cited = _anchors(cell)
        for path, _ in cited:
            if not path.startswith("src/") or not (ROOT / path).is_file():
                failures.append(f"{key}: {path} is not a file under src/")
        found = defns[key]
        ordered = [item for item in found if item[0] != _FAKES]
        ordered += [item for item in found if item[0] == _FAKES]
        if sorted(cited) != sorted(found):
            failures.append(f"{key}: Defined in cites {cited}, the walk finds {found}")
        elif cited != ordered:
            failures.append(f"{key}: Defined in cites {cited}, expected {ordered} (fakes last)")
    return failures


def h13(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D6, F-T43-4: each built row is a HARNESS_ACTIVITIES literal on its line, kroker-sandbox."""
    live = parsed["activities"]
    lines = _harness_lines()
    built = [row for row in live if _at(row, 3).startswith("built:")]
    failures: list[str] = []
    if not built:
        failures.append("the activities table holds no built row")
    for row in built:
        key = _name(_at(row, 0))
        match = re.fullmatch(r"built: src/sdlc/pools\.py:(\d+)", _at(row, 3))
        if match is None:
            failures.append(f"{key}: By {_at(row, 3)!r} is not built: src/sdlc/pools.py:<N>")
        elif int(match.group(1)) not in lines.get(key, set()):
            failures.append(f"{key}: built: line {match.group(1)} is not its literal in pools.py")
        if _at(row, 2) != "kroker-sandbox":
            failures.append(f"{key}: a built row in {_at(row, 2)!r}, expected kroker-sandbox")
    return failures


def h14(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D6, D7: each design row cites the amendment line that holds its class name in backticks."""
    live = parsed["activities"]
    design = [row for row in live if not _at(row, 3).startswith("built:")]
    adr = _ADR.read_text(encoding="utf-8").splitlines()
    failures: list[str] = []
    if not design:
        failures.append("the activities table holds no design row")
    start = next((i for i, line in enumerate(adr) if "*Amended 2026-11-24" in line), None)
    if start is None:
        failures.append("docs/adr.md holds no ADR-9 amendment to cite")
        return failures
    end = next((i for i in range(start + 1, len(adr)) if adr[i].startswith("- **")), len(adr))
    for row in design:
        key = _name(_at(row, 0))
        cls = _at(row, 2)
        match = re.fullmatch(r"design: docs/adr\.md:(\d+)", _at(row, 3))
        if match is None:
            failures.append(f"{key}: By {_at(row, 3)!r} is not design: docs/adr.md:<N>")
            continue
        number = int(match.group(1))
        if not start < number - 1 < end:
            failures.append(f"{key}: design line {number} is outside the amendment")
        elif f"`{cls}`" not in adr[number - 1]:
            failures.append(f"{key}: docs/adr.md:{number} does not hold `{cls}`")
    return failures


def h15(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D6, F-T43-9: HARNESS_ACTIVITIES equals the built keys, and both equal the sandbox keys."""
    from sdlc.pools import HARNESS_ACTIVITIES

    live = parsed["activities"]
    harness = set(HARNESS_ACTIVITIES)
    built = {_name(_at(row, 0)) for row in live if _at(row, 3).startswith("built:")}
    sandbox = {_name(_at(row, 0)) for row in live if _at(row, 2) == "kroker-sandbox"}
    failures: list[str] = []
    if not harness:
        failures.append("HARNESS_ACTIVITIES is empty")
    if harness != built:
        failures.append(
            f"HARNESS_ACTIVITIES holds {sorted(harness - built)} beyond the built rows; "
            f"the built rows hold {sorted(built - harness)} beyond it"
        )
    if built != sandbox:
        failures.append(
            f"the built rows and the kroker-sandbox rows differ: {sorted(built ^ sandbox)}"
        )
    return failures


def h16(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D7, D9: the planned table names no live key and no defn; its anchor resolves.

    An empty table, its heading, header and separator kept, refuses nothing: a planned row
    leaves for the live table when its activity is built (T103).
    """
    planned = parsed["planned"]
    live_keys = {_name(_at(row, 0)) for row in parsed["activities"]}
    zones = _zone_rows()
    failures: list[str] = []
    for row in planned:
        if len(row) != 4:
            failures.append(f"planned row has {len(row)} cells, expected 4")
        key = _name(_at(row, 0))
        if not _ticked(_at(row, 0)):
            failures.append(f"planned key {_at(row, 0)!r} is not in backticks")
        if key in live_keys or key in defns:
            failures.append(f"{key}: a planned row for a name a live row or a defn carries")
        if _at(row, 1) not in zones:
            failures.append(f"{key}: Class {_at(row, 1)!r} is not one of the eight classes")
        match = re.fullmatch(r"`([^`]+):(\d+)`", _at(row, 2))
        if match is None:
            failures.append(f"{key}: Named at {_at(row, 2)!r} is not one path:line in backticks")
        else:
            path, line = match.group(1), int(match.group(2))
            target = ROOT / path
            tracked = subprocess.run(
                ["git", "ls-files", "--error-unmatch", "--", path],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
            if tracked.returncode != 0 or not target.is_file():
                failures.append(f"{key}: Named at {path} is not a tracked file")
            else:
                text = target.read_text(encoding="utf-8").splitlines()
                if not 1 <= line <= len(text) or key not in text[line - 1]:
                    failures.append(f"{key}: {path}:{line} does not hold the name")
        if _at(row, 3) != "planned":
            failures.append(f"{key}: Status {_at(row, 3)!r}, expected 'planned'")
    return failures


def h18(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """T112: LIGHT_ACTIVITIES equals the kroker-light rows, is non-empty, and misses HARNESS."""
    from sdlc.pools import HARNESS_ACTIVITIES, LIGHT_ACTIVITIES

    live = parsed["activities"]
    light_rows = {_name(_at(row, 0)) for row in live if _at(row, 2) == "kroker-light"}
    light = set(LIGHT_ACTIVITIES)
    failures: list[str] = []
    if not light:
        failures.append("LIGHT_ACTIVITIES is empty")
    if light != light_rows:
        failures.append(
            f"LIGHT_ACTIVITIES holds {sorted(light - light_rows)} beyond the kroker-light rows; "
            f"the rows hold {sorted(light_rows - light)} beyond it"
        )
    overlap = light & set(HARNESS_ACTIVITIES)
    if overlap:
        failures.append(f"LIGHT_ACTIVITIES and HARNESS_ACTIVITIES share {sorted(overlap)}")
    return failures


def h17(parsed: dict[str, Any], defns: dict[str, list[tuple[str, int]]]) -> list[str]:
    """D2: the file holds none of the future or undecided register (will, soon, TODO, ...)."""
    lines = parsed["text"].splitlines()
    failures: list[str] = []
    if not lines:
        failures.append("the map is empty")
    for number, line in enumerate(lines, 1):
        lowered = line.lower()
        for phrase in _REGISTER:
            if phrase.lower() in lowered:
                failures.append(f"line {number} holds {phrase.strip()!r}")
    return failures


# H01 — D7: one H1, exactly the map's title; the H2s exactly D7's seven, in order.
def test_h01_the_map_has_one_h1_and_d7s_seven_h2s_in_order() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h01(parsed, defns) == []


# H02 — D3, D7: the classes table holds zones.md's eight keys, one row each, in zones.md's order.
def test_h02_the_classes_table_holds_zones_eight_keys_in_order() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h02(parsed, defns) == []


# H03 — D7: each classes row's Zone cell is zones.md's Zone cell of the same class.
def test_h03_each_classes_zone_cell_is_zones_zone_cell() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h03(parsed, defns) == []


# H04 — D7, F-T43-11: each classes row's Runs cell is zones.md's Runs cell of the same class.
def test_h04_each_classes_runs_cell_is_zones_runs_cell() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h04(parsed, defns) == []


# H05 — D7: each Activities cell is a bare integer, the live rows of that class.
def test_h05_each_activities_cell_counts_the_live_rows_of_its_class() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h05(parsed, defns) == []


# H06 — D7: the live table's keys are in backticks, unique, and in the byte order.
def test_h06_the_live_table_keys_are_unique_and_in_byte_order() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h06(parsed, defns) == []


# H07 — D4, D5: every defn's registered name is a live key, and each name exactly once.
def test_h07_every_registered_name_has_exactly_one_live_row() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h07(parsed, defns) == []


# H08 — D5, D7: every live key is a registered name that a defn carries.
def test_h08_every_live_key_is_a_registered_name() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h08(parsed, defns) == []


# H09 — D3, D7: every live Class cell is one of the eight classes, bare.
def test_h09_every_class_cell_is_one_of_the_eight() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h09(parsed, defns) == []


# H10 — D10(b), ADR-9: no live row is in kroker-orchestrator, which holds workflows only.
def test_h10_no_live_row_is_in_kroker_orchestrator() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h10(parsed, defns) == []


# H11 — D8: a row in kroker-eval or kroker-hidden has every Defined in path under src/sdlc/lab/.
def test_h11_evaluator_rows_cite_only_lab_paths() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h11(parsed, defns) == []


# H12 — D5, D7: each Defined in cell cites each defn of its key once, at its def line, fakes last.
def test_h12_every_defined_in_cell_cites_each_defn_once_at_its_def_line() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h12(parsed, defns) == []


# H13 — D6, F-T43-4: each built row is a literal of HARNESS_ACTIVITIES on its line, kroker-sandbox.
def test_h13_every_built_row_is_a_harness_literal_in_kroker_sandbox() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h13(parsed, defns) == []


# H14 — D6, D7: each design row cites the amendment line that holds its class name in backticks.
def test_h14_every_design_row_cites_the_adr_line_that_holds_its_class() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h14(parsed, defns) == []


# H15 — D6, F-T43-9: HARNESS_ACTIVITIES equals the built keys, and both equal the sandbox keys.
def test_h15_harness_activities_equal_the_built_and_sandbox_keys() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h15(parsed, defns) == []


# H16 — D7, D9: the planned table names no live key and no defn; its Named at anchor resolves.
def test_h16_the_planned_table_names_a_name_no_defn_carries() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h16(parsed, defns) == []


# H16 — an empty planned table, its heading and header kept, refuses nothing (T103).
# Every planned row is dropped, none by name: the table holds the concept's row and the rows a
# signed change request lands (027 T201), and it is emptied whichever of them are there.
def test_h16_an_empty_planned_table_with_its_heading_and_header_is_accepted(tmp_path: Path) -> None:
    lines = MAP.read_text(encoding="utf-8").splitlines(keepends=True)
    header = "| Activity | Class | Named at | Status |"
    at = next(i for i, line in enumerate(lines) if line.startswith(header))
    assert set(lines[at + 1]) <= set("|- \n"), "premise: the header's separator stands under it"
    stop = at + 2
    while stop < len(lines) and lines[stop].startswith("|"):
        stop += 1
    assert stop > at + 2, "premise: the planned table holds a row to drop"
    copy = tmp_path / "queues.md"
    copy.write_text("".join(lines[: at + 2] + lines[stop:]), encoding="utf-8")
    claimed = copy.read_text(encoding="utf-8")
    assert "## Planned activities" in claimed
    assert header in claimed
    parsed = read_map(copy)
    assert parsed["planned"] == []
    assert h16(parsed, activity_defns()) == []


# H17 — D2: the file holds none of the future or undecided register (will, soon, TODO, TBD, ...).
def test_h17_the_file_holds_no_future_or_undecided_register() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h17(parsed, defns) == []


# H18 — T112: LIGHT_ACTIVITIES equals the kroker-light rows of the map, disjoint from harness.
def test_h18_light_activities_equal_the_light_rows_and_miss_harness() -> None:
    parsed = read_map()
    defns = activity_defns()
    assert h18(parsed, defns) == []


# H19 — 027 T201: a planned row's class and anchor are the ones its document of record gives. H16
# holds the class to one of the eight and the anchor to a tracked line that holds the name; it
# cannot see a row left out, a class changed to another of the eight, or a name cited from
# another line of the request that holds it too (its section 3 names each one). A row may sit
# in either table: it leaves for the live table on the day its activity is built (T209, T210,
# T211), class unchanged.
REQUEST = ROOT / ".specify" / "specs" / "027-p7-console" / "change-requests" / "CR-P3-03.md"


def _class_of_each_name() -> dict[str, str]:
    """Each name the map holds, live or planned, with the class its row gives it."""
    parsed = read_map()
    held = {_name(_at(row, 0)): _at(row, 2) for row in parsed["activities"]}
    held.update({_name(_at(row, 0)): _at(row, 1) for row in parsed["planned"]})
    return held


def test_h19_the_map_mirrors_cr_p3_03s_table() -> None:
    asked: dict[str, tuple[str, int]] = {}
    for number, line in enumerate(REQUEST.read_text(encoding="utf-8").splitlines(), 1):
        cells = _cells(line)
        if len(cells) == 4 and re.fullmatch(r"[a-z]", cells[0]):
            asked[_name(cells[1])] = (_name(cells[2]), number)
    assert len(asked) == 6, f"CR-P3-03's table holds {len(asked)} rows, expected 6"
    parsed = read_map()
    live = {_name(_at(row, 0)): _at(row, 2) for row in parsed["activities"]}
    planned = {_name(_at(row, 0)): row for row in parsed["planned"]}
    wrong: dict[str, str] = {}
    for name, (cls, number) in sorted(asked.items()):
        if name in planned:
            row = planned[name]
            named_at = f"`{REQUEST.relative_to(ROOT)}:{number}`"
            if (_at(row, 1), _at(row, 2)) != (cls, named_at):
                wrong[name] = f"planned {_at(row, 1)} at {_at(row, 2)}, asked {cls} at {number}"
        elif live.get(name) != cls:
            wrong[name] = f"live {live.get(name)}, asked {cls}"
    assert not wrong, f"the map against CR-P3-03's table: {wrong}"


# H19 — the concept's row keeps its class. Until 027 T201 the empty-table test's premise (the text
# `| `publish_event` | kroker-light |`, found once) was the one line holding it.
def test_h19_the_concepts_planned_row_keeps_its_class() -> None:
    assert _class_of_each_name().get("publish_event") == "kroker-light"
