"""Q314: the screen inventory covers the v14 screen table and explains every screen it lists.

Fast tier, no browser. It reads two texts as data and never runs them:

- `.specify/specs/027-p7-console/spec.md`, the "By v14 screen" table: each row's § text and the
  terms its Screen column names.
- `qa/e2e/screens.ts`, the inventory: one `SCREENS` entry per screen, with `row` and `term` fields.

A table term with no entry fails, and so does an entry that explains no term. The inventory is
parsed with a regex over the literal's fixed layout (two-space-indented objects), so the test needs
no TypeScript toolchain.

Each check is a function over two texts, so the synthetic tests below can feed it an altered spec
or inventory and assert that it goes red for the named reason.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SPEC = REPO / ".specify" / "specs" / "027-p7-console" / "spec.md"
SCREENS = REPO / "qa" / "e2e" / "screens.ts"

PRE_AUTH_ROW = "pre-auth"
PRE_AUTH_TERM = "Sign-in"


@dataclass(frozen=True)
class ScreenEntry:
    """One parsed `SCREENS` entry of qa/e2e/screens.ts."""

    id: str
    row: str
    term: str
    kind: str
    fields_ok: bool
    steps: int
    reach_entries: int
    blocks: int


KINDS = frozenset({"page", "dialog", "panel", "section", "overlay"})
FIELDS = ("id", "row", "term", "kind")
# A screen may take no reach path only when it is the shell, a toast (raised by an action), or the
# signed-out page: none of those is reached by clicking a sidebar entry.
NO_REACH_IDS = frozenset({"shell", "toasts", "sign-in"})
TABLE_ROWS = 20

_HEADING = "### By v14 screen"


def _table_rows(spec_text: str) -> list[tuple[str, str]]:
    """(§ column text, Screen column text) for each row of the "By v14 screen" table."""
    lines = spec_text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == _HEADING), None)
    assert start is not None, f"spec.md has no '{_HEADING}' section"
    rows: list[tuple[str, str]] = []
    for line in lines[start + 1 :]:
        if line.startswith("#"):
            break
        if not line.startswith("| §"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        rows.append((cells[0], cells[1]))
    return rows


def _terms(screen_text: str) -> list[str]:
    """The terms a Screen cell names. A parenthetical lists sub-parts of the term before it, so it
    is dropped, except `(incl. X)`, which names X as a screen of its own."""
    included = re.findall(r"\(incl\. ([^)]*)\)", screen_text)
    base = re.sub(r"\([^)]*\)", "", screen_text)
    parts = [part.strip() for part in re.split(r",| and ", base) if part.strip()]
    return parts + [term.strip() for term in included]


def _entries(screens_text: str) -> list[ScreenEntry]:
    """Each `SCREENS` entry: its id, row, term, kind and reach steps, from the literal's layout."""
    start = screens_text.find("export const SCREENS")
    assert start != -1, "qa/e2e/screens.ts has no `export const SCREENS`"
    body = screens_text[start:]
    blocks = re.findall(r"^  \{\n(.*?)^  \},?$", body, flags=re.MULTILINE | re.DOTALL)
    entries: list[ScreenEntry] = []
    for block in blocks:
        fields = dict(re.findall(r"^\s+(id|row|term|kind): '([^']*)',$", block, flags=re.MULTILINE))
        reach_match = re.search(r"reach: \[(.*?)\]", block, flags=re.DOTALL)
        reach_text = reach_match.group(1) if reach_match else ""
        steps = re.findall(r"\{ (?:role: '[a-z]+', name: '[^']+'|chord: '[^']+') \}", reach_text)
        entries.append(
            ScreenEntry(
                id=fields.get("id", ""),
                row=fields.get("row", ""),
                term=fields.get("term", ""),
                kind=fields.get("kind", ""),
                fields_ok=all(name in fields for name in FIELDS),
                steps=len(steps),
                reach_entries=len(re.findall(r"\{", reach_text)),
                blocks=len(blocks),
            )
        )
    return entries


def _norm(text: str) -> str:
    return text.strip().casefold()


def _is_sign_in(entry: ScreenEntry) -> bool:
    return entry.row == PRE_AUTH_ROW and _norm(entry.term) == _norm(PRE_AUTH_TERM)


def _coverage_problems(spec_text: str, screens_text: str) -> list[str]:
    """Each table term that has no entry under its row, plus a missing Sign-in entry."""
    rows = _table_rows(spec_text)
    entries = _entries(screens_text)
    problems: list[str] = []
    if not rows:
        problems.append("the v14 screen table parsed to no rows")
    for row, screen_text in rows:
        for term in _terms(screen_text):
            covered = any(_norm(str(e.term)) == _norm(term) and e.row == row for e in entries)
            if not covered:
                problems.append(f"{row}: {term}")
    if not any(_is_sign_in(entry) for entry in entries):
        problems.append(f"{PRE_AUTH_ROW}: {PRE_AUTH_TERM}")
    return problems


def _explanation_problems(spec_text: str, screens_text: str) -> list[str]:
    """Each entry that explains no term of the table under its row (Sign-in is the exception)."""
    rows = _table_rows(spec_text)
    table = {row: {_norm(t) for t in _terms(screen)} for row, screen in rows}
    problems: list[str] = []
    for entry in _entries(screens_text):
        if _is_sign_in(entry):
            continue
        row, term = entry.row, entry.term
        if row not in table or _norm(term) not in table[row]:
            problems.append(f"{entry.id} ({row}: {term})")
    return problems


def _shape_problems(screens_text: str) -> list[str]:
    """Every entry is readable and complete; ids are unique; kinds are known; one Sign-in; and an
    entry with no reach path is one of the three that take none."""
    entries = _entries(screens_text)
    problems: list[str] = []
    if not entries:
        return ["screens.ts has no SCREENS entries"]
    total = screens_text.count("    id: '")
    if total != len(entries):
        problems.append(f"{total} entries carry an id, but only {len(entries)} parse")
    unreadable = [str(e.id) or "?" for e in entries if not e.fields_ok]
    if unreadable:
        problems.append(f"entries with an unreadable id, row, term or kind: {unreadable}")
    ids = [str(e.id) for e in entries]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        problems.append(f"duplicate screen ids: {duplicates}")
    bad_kind = [str(e.id) for e in entries if e.kind not in KINDS]
    if bad_kind:
        problems.append(f"entries with an unknown kind: {bad_kind}")
    sign_in = [e for e in entries if e.row == PRE_AUTH_ROW]
    if len(sign_in) != 1 or not _is_sign_in(sign_in[0]):
        problems.append("exactly one pre-auth entry, the Sign-in screen, is required")
    unreachable = [
        str(e.id) for e in entries if e.reach_entries == 0 and str(e.id) not in NO_REACH_IDS
    ]
    if unreachable:
        problems.append(f"screens with no reach path: {unreachable}")
    malformed = [str(e.id) for e in entries if e.reach_entries != e.steps and e.reach_entries > 0]
    if malformed:
        problems.append(f"reach steps that are not role+name or chord: {malformed}")
    return problems


def _without_entry(screens_text: str, entry_id: str) -> str:
    """The inventory with one entry's block removed (a synthetic variant)."""
    pattern = re.compile(
        r"^  \{\n    id: '" + re.escape(entry_id) + r"',\n.*?^  \},\n", re.MULTILINE | re.DOTALL
    )
    stripped, count = pattern.subn("", screens_text)
    assert count == 1, f"expected one block for {entry_id!r}, found {count}"
    return stripped


def _with_extra_entry(screens_text: str, block: str) -> str:
    """The inventory with one more entry appended after the last one (a synthetic variant)."""
    cut = screens_text.rfind("\n]")
    assert cut != -1, "screens.ts does not end its SCREENS array with `]`"
    return screens_text[:cut] + "\n" + block + "\n" + screens_text[cut + 1 :]


def _spec_text() -> str:
    return SPEC.read_text(encoding="utf-8")


def _screens_text() -> str:
    return SCREENS.read_text(encoding="utf-8")


def test_screen_inventory_covers_every_term_of_every_row_of_the_v14_table():  # clause: Q314-COVER-1
    """Every term of every row of the v14 table has an entry, under that row's exact § text."""
    assert _coverage_problems(_spec_text(), _screens_text()) == [], (
        "screens.ts has no entry (with that row) for these table terms"
    )


def test_screen_inventory_has_no_screen_the_table_does_not_name():  # clause: Q314-COVER-2
    """Every entry explains a table term under its row, or is the pre-auth Sign-in screen."""
    assert _explanation_problems(_spec_text(), _screens_text()) == [], (
        "screens.ts has entries that explain no term of the v14 table"
    )


def test_screen_inventory_entries_are_well_formed_and_reachable():  # clause: Q314-SHAPE-1
    """Ids are unique; each entry is readable with a known kind; Sign-in appears once; a screen with
    no reach path is one of the three that take none."""
    assert _shape_problems(_screens_text()) == []


def test_screen_inventory_reads_the_table_it_checks():  # clause: Q314-READ-1
    """The table parser finds the whole section: twenty rows, from §1 to §17."""
    rows = _table_rows(_spec_text())
    assert len(rows) == TABLE_ROWS, f"the table parsed to {len(rows)} rows, not {TABLE_ROWS}"
    assert rows[0][0] == "§1", f"first row is {rows[0][0]!r}"
    assert rows[-1][0] == "§17", f"last row is {rows[-1][0]!r}"


def test_a_table_row_the_inventory_misses_fails():  # clause: Q314-SYN-1
    """A spec.md variant with one more row than the inventory covers goes red on that row."""
    spec = _spec_text()
    anchor = "\n\n### By key flow"
    assert spec.count(anchor) == 1, "spec.md has no single anchor after the v14 table"
    variant = spec.replace(anchor, "\n| §18 | Ghost screen | spec-work.md |" + anchor)
    problems = _coverage_problems(variant, _screens_text())
    assert problems == ["§18: Ghost screen"], f"expected only the ghost row, got {problems}"


def test_a_table_row_missing_from_the_inventory_fails():  # clause: Q314-SYN-2
    """An inventory with the §5.5 swarm entry removed goes red on that row's term."""
    variant = _without_entry(_screens_text(), "swarm-run-view")
    problems = _coverage_problems(_spec_text(), variant)
    assert problems == ["§5.5: Swarm run view"], f"got {problems}"


def test_an_unexplained_extra_screen_fails():  # clause: Q314-SYN-3
    """An inventory entry that names no table term is reported, by id and row, not passed over."""
    ghost = (
        "  {\n"
        "    id: 'ghost',\n"
        "    row: '§99',\n"
        "    term: 'Ghost',\n"
        "    kind: 'page',\n"
        "    reach: [],\n"
        "  },"
    )
    variant = _with_extra_entry(_screens_text(), ghost)
    assert _explanation_problems(_spec_text(), variant) == ["ghost (§99: Ghost)"]


def test_a_spec_row_missing_from_the_table_makes_its_entry_unexplained():  # clause: Q314-SYN-4
    """Dropping the §5.5 row from spec.md leaves its entry explaining nothing."""
    spec = _spec_text()
    stripped = "\n".join(line for line in spec.splitlines() if not line.startswith("| §5.5 |"))
    assert stripped != spec, "the §5.5 row was not found in spec.md"
    problems = _explanation_problems(stripped, _screens_text())
    assert problems == ["swarm-run-view (§5.5: Swarm run view)"], f"got {problems}"


def test_sign_in_is_pinned_and_a_missing_sign_in_fails():  # clause: Q314-SYN-5
    """Removing the pre-auth Sign-in entry is reported as a coverage gap and a shape gap."""
    variant = _without_entry(_screens_text(), "sign-in")
    assert f"{PRE_AUTH_ROW}: {PRE_AUTH_TERM}" in _coverage_problems(_spec_text(), variant)
    assert any("pre-auth" in problem for problem in _shape_problems(variant))


def test_a_duplicate_screen_id_fails():  # clause: Q314-SYN-6
    """A second entry reusing an id is reported as a duplicate, not merged into the first."""
    variant = _screens_text().replace("id: 'artifacts'", "id: 'work'", 1)
    assert any("duplicate screen ids" in problem for problem in _shape_problems(variant))


def test_an_entry_the_parser_cannot_read_is_reported_not_skipped():  # clause: Q314-SYN-7
    """An entry whose kind is not a quoted literal is counted as unreadable, so it cannot vanish."""
    variant = _screens_text().replace(
        "kind: 'page',\n    reach: [],\n  },\n  {\n    id: 'palette'",
        "kind: page,\n    reach: [],\n  },\n  {\n    id: 'palette'",
        1,
    )
    assert variant != _screens_text(), "the synthetic edit did not apply"
    problems = _shape_problems(variant)
    assert any("unreadable" in problem or "parse" in problem for problem in problems), problems
