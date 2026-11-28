"""The queue map, the refusals: what `docs/data-model/queues.md` must not hold (T043).

Complements `test_queue_map.py` (the happy path). This file pins the refusals of T043's Part D
with its amendments, `.workspace/tmp/2026-11-28-p7-T043-contract.md`; C01-C29 are written by
qa-chaos. Each of C01-C25 and C27-C29 reads the tree's map, puts one claim on a copy of its text
under `tmp_path`, and first shows that the rows it names refuse nothing on the unedited copy; the
tree's file is only read. C26 offers an absent path. The reader, the walk and the referees
`h01`-`h17` are the first file's.
"""

import re
from pathlib import Path
from typing import Any

import pytest

from tests.contracts.test_queue_map import (
    _FAKES,
    _H1,
    MAP,
    _anchors,
    _cells,
    _name,
    activity_defns,
    h01,
    h02,
    h03,
    h04,
    h05,
    h06,
    h07,
    h08,
    h09,
    h10,
    h11,
    h12,
    h13,
    h14,
    h15,
    h16,
    h17,
    read_map,
)

_LIVE = "Activities"
_CLASSES = "The eight classes"
_PLANNED = "Planned activities"


def _tree_text() -> str:
    """The tree's map as text, once read_map() accepts it; the tree's file is only read."""
    read_map()
    return MAP.read_text(encoding="utf-8")


def _copy(tmp_path: Path, name: str, text: str) -> Path:
    """A copy under tmp_path holding `text`."""
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _control(tmp_path: Path, claim: str, text: str, *referees: Any) -> dict[str, Any]:
    """The unedited copy, read the same way, is refused by none of `referees`; the walk back."""
    defns = activity_defns()
    parsed = read_map(_copy(tmp_path, "control.md", text))
    for referee in referees:
        said = referee(parsed, defns)
        assert said == [], (
            f"{claim}: {referee.__name__} is expected to refuse the claim, yet on the control "
            f"(unedited, claim: {claim}) it returned {said}"
        )
    return defns


def _refused(tmp_path: Path, claim: str, text: str, claimed: str, *referees: Any) -> None:
    """The control passes; then each of `referees` refuses the claimed copy."""
    defns = _control(tmp_path, claim, text, *referees)
    names = [referee.__name__ for referee in referees]
    assert claimed != text, f"{claim}: {names} expected to refuse, but the claim changed nothing"
    parsed = read_map(_copy(tmp_path, "claimed.md", claimed))
    for referee in referees:
        said = referee(parsed, defns)
        assert said, f"{claim}: {referee.__name__} is expected to refuse, returned {said}"


def _rows(lines: list[str], section: str) -> list[tuple[int, list[str]]]:
    """A section's table rows as (line index, cells), the header and separator left out."""
    found: list[tuple[int, list[str]]] = []
    inside = False
    for index, line in enumerate(lines):
        if line.startswith("## "):
            inside = line[3:].strip() == section
        elif inside and line.strip().startswith("|"):
            found.append((index, _cells(line)))
    return found[2:]


def _row(text: str, section: str, key: str) -> tuple[int, list[str]]:
    """The one row of `key` in a section's table."""
    found = [pair for pair in _rows(text.splitlines(), section) if _name(pair[1][0]) == key]
    assert len(found) == 1, f"premise: {len(found)} rows of {key!r} under {section!r}"
    return found[0]


def _line(cells: list[str]) -> str:
    """A table line of these cells."""
    return "| " + " | ".join(cells) + " |"


def _splice(text: str, start: int, stop: int, *new: str) -> str:
    """The text with its lines [start:stop] replaced by `new`."""
    lines = text.splitlines()
    lines[start:stop] = new
    return "\n".join(lines) + "\n"


def _set(text: str, section: str, key: str, cells: dict[int, str]) -> str:
    """The text with cells of `key`'s row set, by index."""
    index, row = _row(text, section, key)
    for cell, value in cells.items():
        row[cell] = value
    return _splice(text, index, index + 1, _line(row))


def _drop(text: str, section: str, key: str) -> str:
    """The text without `key`'s row."""
    index, _ = _row(text, section, key)
    return _splice(text, index, index + 1)


def _add(text: str, section: str, cells: list[str]) -> str:
    """The text with a row added after the last row whose key sorts no later (else first)."""
    rows = _rows(text.splitlines(), section)
    assert rows, f"premise: no row under {section!r}"
    earlier = [index for index, row in rows if _name(row[0]) <= _name(cells[0])]
    at = earlier[-1] + 1 if earlier else rows[0][0]
    return _splice(text, at, at, _line(cells))


def _first(text: str) -> str:
    """The first live key in byte order."""
    rows = _rows(text.splitlines(), _LIVE)
    assert rows, "premise: the live table holds no row"
    return min(_name(row[0]) for _, row in rows)


def _notify_anchors(text: str) -> list[tuple[str, int]]:
    """notify's two anchors: the real defn's first, the fake's second."""
    anchors = _anchors(_row(text, _LIVE, "notify")[1][1])
    assert len(anchors) == 2 and anchors[0][0] != _FAKES and anchors[1][0] == _FAKES, (
        f"premise: notify's Defined in is the real defn then the fake, found {anchors}"
    )
    return anchors


def _swapped(text: str, section: str) -> str:
    """The text with the first two rows of a section's table in each other's place."""
    lines = text.splitlines()
    rows = _rows(lines, section)
    assert len(rows) > 1, f"premise: {len(rows)} rows under {section!r}"
    one, two = rows[0][0], rows[1][0]
    assert lines[one] != lines[two], f"premise: the first two rows of {section!r} are alike"
    lines[one], lines[two] = lines[two], lines[one]
    return "\n".join(lines) + "\n"


def _defined_in(*anchors: tuple[str, int]) -> str:
    """A Defined in cell of these anchors."""
    return ", ".join(f"`{path}:{line}`" for path, line in anchors)


# C01 — a live row removed: the walk's name has no row.
def test_c01_a_removed_live_row_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _drop(text, _LIVE, _first(text))
    _refused(tmp_path, "C01 the first live row removed", text, claimed, h07)


# C02 — a live row twice: not exactly once, and the key is not unique.
def test_c02_a_duplicated_live_row_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    index, row = _row(text, _LIVE, _first(text))
    claimed = _splice(text, index + 1, index + 1, _line(row))
    _refused(tmp_path, "C02 the first live row twice", text, claimed, h07, h06)


# C03 — a live row for a name no defn carries.
def test_c03_a_row_for_a_name_no_defn_carries_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    _, row = _row(text, _LIVE, _first(text))
    claimed = _add(text, _LIVE, ["`nope_activity`", *row[1:]])
    _refused(tmp_path, "C03 a live row added for nope_activity", text, claimed, h08)


# C04 — a Class cell that is a queue of today and no class.
def test_c04_a_class_outside_the_eight_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _LIVE, "notify", {2: "ai-sdlc"})
    _refused(tmp_path, "C04 notify's Class becomes ai-sdlc", text, claimed, h09)


# C05 — an activity in the class that holds workflows only.
def test_c05_an_activity_in_the_orchestrator_class_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _LIVE, "notify", {2: "kroker-orchestrator"})
    _refused(tmp_path, "C05 notify's Class becomes kroker-orchestrator", text, claimed, h10)


# C06 — an activity outside src/sdlc/lab/ in an evaluator class.
def test_c06_a_non_lab_activity_in_an_evaluator_class_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _LIVE, "notify", {2: "kroker-eval"})
    _refused(tmp_path, "C06 notify's Class becomes kroker-eval", text, claimed, h11, h05)


# C07 — a class left out of the classes table.
def test_c07_a_removed_classes_row_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _drop(text, _CLASSES, "kroker-memory")
    _refused(tmp_path, "C07 the kroker-memory classes row removed", text, claimed, h02)


# C08 — a ninth class.
def test_c08_a_ninth_classes_row_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    _, row = _row(text, _CLASSES, "kroker-light")
    after = _rows(text.splitlines(), _CLASSES)[-1][0] + 1
    claimed = _splice(text, after, after, _line(["`kroker-nolight`", *row[1:]]))
    _refused(tmp_path, "C08 a ninth classes row kroker-nolight", text, claimed, h02)


# C09 — a class renamed.
def test_c09_a_renamed_classes_row_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _CLASSES, "kroker-light", {0: "`kroker-lite`"})
    _refused(tmp_path, "C09 the kroker-light row renamed kroker-lite", text, claimed, h02)


# C10 — a Zone cell that differs from zones.md's.
def test_c10_a_changed_zone_cell_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _CLASSES, "kroker-light", {1: "agent"})
    _refused(tmp_path, "C10 kroker-light's Zone becomes agent", text, claimed, h03)


# C11 — a Runs cell that differs from zones.md's by one word.
def test_c11_a_changed_runs_cell_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    runs = _row(text, _CLASSES, "kroker-light")[1][2]
    claimed = _set(text, _CLASSES, "kroker-light", {2: f"{runs} also"})
    _refused(tmp_path, "C11 kroker-light's Runs gains a word", text, claimed, h04)


# C12 — an Activities figure one off the live rows.
def test_c12_an_activities_count_off_by_one_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    figure = _row(text, _CLASSES, "kroker-sandbox")[1][3]
    assert figure.isdigit(), f"premise: kroker-sandbox's Activities is {figure!r}"
    claimed = _set(text, _CLASSES, "kroker-sandbox", {3: str(int(figure) + 1)})
    _refused(tmp_path, "C12 kroker-sandbox's Activities plus one", text, claimed, h05)


# C13 — an anchor one line past the def statement.
def test_c13_a_defined_in_line_off_by_one_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    (path, line), fake = _notify_anchors(text)
    claimed = _set(text, _LIVE, "notify", {1: _defined_in((path, line + 1), fake)})
    _refused(tmp_path, "C13 notify's first anchor line plus one", text, claimed, h12)


# C14 — an anchor whose path does not exist.
def test_c14_a_defined_in_path_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    (_, line), fake = _notify_anchors(text)
    claimed = _set(text, _LIVE, "notify", {1: _defined_in(("src/sdlc/nope.py", line), fake)})
    _refused(tmp_path, "C14 notify's first anchor path src/sdlc/nope.py", text, claimed, h12)


# C15 — the fake cited alone, the real defn dropped.
def test_c15_the_fake_cited_without_the_real_defn_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    _, fake = _notify_anchors(text)
    claimed = _set(text, _LIVE, "notify", {1: _defined_in(fake)})
    _refused(tmp_path, "C15 notify's real anchor dropped, the fake alone", text, claimed, h12)


# C16 — a harness activity moved to kroker-light as a design row.
def test_c16_a_harness_activity_moved_off_the_sandbox_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _LIVE, "run_lint", {2: "kroker-light", 3: "design: docs/adr.md:103"})
    _refused(tmp_path, "C16 run_lint to kroker-light as a design row", text, claimed, h15, h05)


# C17 — a built: citation for an activity the harness class does not hold.
def test_c17_a_built_citation_for_a_non_harness_name_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _LIVE, "notify", {3: "built: src/sdlc/pools.py:48"})
    _refused(tmp_path, "C17 notify's By becomes built: pools.py:48", text, claimed, h13, h15)


# C18 — a design: line that holds another class's name.
def test_c18_a_design_line_of_another_class_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _LIVE, "notify", {3: "design: docs/adr.md:104"})
    _refused(tmp_path, "C18 notify's By becomes design: adr.md:104", text, claimed, h14)


# C19 — a planned row whose Status is not `planned`.
def test_c19_a_planned_row_with_status_built_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _set(text, _PLANNED, "publish_event", {3: "built"})
    _refused(tmp_path, "C19 the planned Status becomes built", text, claimed, h16)


# C20 — a planned row for a name that a live row and a defn carry; its anchor's line holds the
# name, so the anchor check has nothing to refuse and the live-name check alone does.
def test_c20_a_planned_row_for_a_live_name_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    _, row = _row(text, _PLANNED, "publish_event")
    path, line = _notify_anchors(text)[0]
    source = Path(__file__).resolve().parents[2] / path
    held = source.read_text(encoding="utf-8").splitlines()[line - 1]
    assert "notify" in held, f"premise: {path}:{line} holds {held!r}, not notify"
    claimed = _add(text, _PLANNED, ["`notify`", row[1], _defined_in((path, line)), row[3]])
    _refused(tmp_path, "C20 a planned row added for notify", text, claimed, h16)


# C21 — a Named at line that does not hold the name.
def test_c21_a_named_at_line_without_the_name_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    cell = _row(text, _PLANNED, "publish_event")[1][2]
    anchors = _anchors(cell)
    assert len(anchors) == 1, f"premise: Named at holds one anchor, found {cell!r}"
    path, line = anchors[0]
    claimed = _set(text, _PLANNED, "publish_event", {2: _defined_in((path, line + 1))})
    _refused(tmp_path, "C21 the planned Named at line plus one", text, claimed, h16)


# C22 — the planned row moved into the live table: a live key that no defn carries.
def test_c22_a_planned_row_moved_into_the_live_table_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    named_at = _row(text, _PLANNED, "publish_event")[1][2]
    moved = ["`publish_event`", named_at, "kroker-light", "design: docs/adr.md:103"]
    claimed = _add(_drop(text, _PLANNED, "publish_event"), _LIVE, moved)
    _refused(tmp_path, "C22 publish_event moved to the live table", text, claimed, h08, h05, h16)


# C23 — another H1: read_map counts H1s, h01 reads their text.
def test_c23_a_changed_h1_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    titles = [i for i, line in enumerate(text.splitlines()) if line == f"# {_H1}"]
    assert len(titles) == 1, f"premise: {len(titles)} lines are the map's H1"
    claimed = _splice(text, titles[0], titles[0] + 1, "# Queues")
    _refused(tmp_path, "C23 the H1 becomes # Queues", text, claimed, h01)


# C24 — two H2 lines swapped, the tables left: a header row under the wrong section.
def test_c24_swapped_h2_headings_are_refused_by_the_reader(tmp_path: Path) -> None:
    text = _tree_text()
    claim = "C24 the headings Activities and Planned activities swapped"
    _control(tmp_path, claim, text, h01)
    lines = text.splitlines()
    live, planned = f"## {_LIVE}", f"## {_PLANNED}"
    assert lines.count(live) == 1 and lines.count(planned) == 1, f"premise: {claim}: headings"
    swap = {live: planned, planned: live}
    claimed = "\n".join(swap.get(line, line) for line in lines) + "\n"
    copy = _copy(tmp_path, "claimed.md", claimed)
    with pytest.raises(AssertionError, match="header is"):
        parsed = read_map(copy)
        pytest.fail(f"{claim}: read_map is expected to refuse, returned h2 {parsed['h2']}")


# C25 — the future register in a live part of the map.
def test_c25_a_future_sentence_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    heading = "## How to read this map"
    lines = text.splitlines()
    assert lines.count(heading) == 1, f"premise: {lines.count(heading)} lines are {heading!r}"
    at = lines.index(heading) + 1
    claimed = _splice(text, at, at, "", "The map will soon cover more.")
    _refused(tmp_path, "C25 a future sentence under How to read", text, claimed, h17)


# C26 — an absent map is refused by name; no copy, and it passes before the map exists.
def test_c26_an_absent_map_is_refused_naming_its_path(tmp_path: Path) -> None:
    absent = tmp_path / "absent.md"
    with pytest.raises(AssertionError, match=re.escape(str(absent))):
        parsed = read_map(absent)
        pytest.fail(f"C26 the map absent: read_map is expected to refuse, returned {parsed}")


# C27 — notify's two anchors swapped: the fake is cited first, not last.
def test_c27_the_fake_cited_first_is_refused(tmp_path: Path) -> None:
    text = _tree_text()
    real, fake = _notify_anchors(text)
    claimed = _set(text, _LIVE, "notify", {1: _defined_in(fake, real)})
    _refused(tmp_path, "C27 notify's anchors swapped, the fake first", text, claimed, h12)


# C28 — two live rows in each other's place: the keys leave byte order.
def test_c28_swapped_live_rows_are_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _swapped(text, _LIVE)
    _refused(tmp_path, "C28 the first two live rows swapped", text, claimed, h06)


# C29 — two classes rows in each other's place: the classes leave zones.md's order.
def test_c29_swapped_classes_rows_are_refused(tmp_path: Path) -> None:
    text = _tree_text()
    claimed = _swapped(text, _CLASSES)
    _refused(tmp_path, "C29 the first two classes rows swapped", text, claimed, h02)
