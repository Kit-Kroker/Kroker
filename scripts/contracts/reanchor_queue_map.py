"""Re-anchor the queue map to the tree: the two line anchors and the class counts.

``docs/data-model/queues.md`` pins every activity under ``src/`` to the line of its ``def``
and, for the harness class, to the line of its literal in ``HARNESS_ACTIVITIES``. Lines move
when a file is edited, so the map needs the maintenance any line anchor does. This script does
that maintenance and nothing else. From the AST walk the tests use, it rewrites ``Defined in``
(each definition's ``path:line``, the fake in ``src/sdlc/demo/fakes.py`` last), ``built:
src/sdlc/pools.py:<line>`` and each class's ``Activities`` count, and leaves every other byte of
the map as it is.

Everything else is a change request (``tasks-be.md``, Queue map) and is refused with a named
error: a row the walk would add (``add-row``), a row it would remove (``remove-row``), and a
Class cell that would change (``change-class``: a ``built:`` row whose name is no literal of
``HARNESS_ACTIVITIES``, or a row that is not built and whose name is one).

``main()`` returns 0 when the map is re-anchored or already anchored: the file is written only
when its text changed, and one line is printed. It returns 1 when the map is refused or is not
D7's shape: one line on stderr, the file untouched. A usage error is argparse's 2.

Pinned by ``tests/contracts/test_reanchor_queue_map.py`` (T103).
"""

from __future__ import annotations

import argparse
import ast
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAP = Path("docs/data-model/queues.md")
PREFIX = "queue map: "
KINDS = ("add-row", "remove-row", "change-class")

SECTIONS = {
    "The eight classes": "classes",
    "Activities": "activities",
    "Planned activities": "planned",
}
HEADERS = {
    "classes": "| Class | Zone | Runs | Activities |",
    "activities": "| Activity | Defined in | Class | By |",
    "planned": "| Activity | Class | Named at | Status |",
}
FAKES = "src/sdlc/demo/fakes.py"
POOLS = Path("src/sdlc/pools.py")
BUILT = "built: src/sdlc/pools.py"
# a live row's cells, by index
ACTIVITY, DEFINED_IN, CLASS, BY = range(4)


class Refused(Exception):
    """The map cannot be re-anchored without a change request; `kind` says which of KINDS."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


class MapError(Exception):
    """The map is not D7's shape; the message names the map's path."""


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


def activity_defns(root: Path = ROOT) -> dict[str, list[tuple[str, int]]]:
    """Every activity defn under `root/src`, by registered name: its (path, line) pairs.

    The registered name is the `name=` keyword of the `@activity.defn(...)` call, else the
    function's name. The path is relative to the root, as a posix string; the line is the `def`
    statement's. The pairs come in path order, then line order: the walk of
    `tests/contracts/test_queue_map.py`, read by AST and never by a text search.
    """
    found: dict[str, list[tuple[str, int]]] = {}
    for path in sorted((root / "src").rglob("*.py"), key=lambda item: item.as_posix()):
        text = path.read_text(encoding="utf-8")
        if "defn" not in text:
            continue  # not a search: a file without those four letters cannot hold the decorator
        tree = ast.parse(text, filename=str(path))
        defs = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        relative = path.relative_to(root).as_posix()
        for node in sorted(defs, key=lambda item: item.lineno):
            name = _registered(node)
            if name is not None:
                found.setdefault(name, []).append((relative, node.lineno))
    return found


def built_lines(root: Path = ROOT) -> dict[str, int]:
    """Each string literal of HARNESS_ACTIVITIES in pools.py, by value: its first line."""
    path = root / POOLS
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: dict[str, int] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "HARNESS_ACTIVITIES"
            and node.value is not None
        ):
            for inner in ast.walk(node.value):
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                    found.setdefault(inner.value, inner.lineno)
    return found


def _is_separator(line: str) -> bool:
    """A separator row: pipes, dashes, colons and spaces alone, a dash at least."""
    return "-" in line and set(line) <= set("|-: ")


def _cells(line: str) -> list[str]:
    """The cells of a table line, stripped."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _name(cell: str) -> str:
    """A cell's name: the cell without its backticks, when it is backticked."""
    if len(cell) > 2 and cell.startswith("`") and cell.endswith("`"):
        return cell[1:-1]
    return cell


def _read(text: str, path: Path) -> dict[str, list[tuple[int, list[str]]]]:
    """The map's three tables by key: each a list of (its line's index, its cells).

    The index is into `text.splitlines(keepends=True)`. Raises `MapError`, naming `path`, when
    the map is not D7's shape: a table outside the three sections, a header that is not the
    map's, a table without its separator row, or one of the three missing.
    """
    tables: dict[str, list[tuple[int, list[str]]]] = {}
    section = ""
    fenced = False
    block: list[tuple[int, str]] = []
    for index, line in enumerate(text.splitlines(keepends=True)):
        stripped = line.strip()
        if not fenced and stripped.startswith("|"):
            block.append((index, stripped))
            continue
        if block:
            _table(block, section, path, tables)
            block = []
        if stripped.startswith("```"):
            fenced = not fenced
        elif fenced:
            continue
        elif line.startswith("## "):
            section = line[3:].strip()
    if block:
        _table(block, section, path, tables)
    missing = [key for key in HEADERS if key not in tables]
    if missing:
        raise MapError(f"{path}: no table for {missing}")
    return tables


def _table(
    block: list[tuple[int, str]],
    section: str,
    path: Path,
    tables: dict[str, list[tuple[int, list[str]]]],
) -> None:
    """One table block, read under its section into `tables`, or refused."""
    key = SECTIONS.get(section)
    if key is None:
        raise MapError(f"{path}: a table under {section!r}; the map gives three sections")
    if block[0][1] != HEADERS[key]:
        raise MapError(
            f"{path}: the {key} header is {block[0][1]!r}, the map gives {HEADERS[key]!r}"
        )
    if len(block) == 1 or not _is_separator(block[1][1]):
        raise MapError(f"{path}: the {key} table has no separator row under its header")
    if key in tables:
        raise MapError(f"{path}: more than one table under {section!r}")
    rows = [(index, _cells(stripped)) for index, stripped in block[2:]]
    for number, (_, row) in enumerate(rows, 1):
        if len(row) != 4:
            raise MapError(f"{path}: row {number} of the {key} table has {len(row)} cells, not 4")
    tables[key] = rows


def _refill(line: str, index: int, value: str) -> str:
    """The table line with its cell `index` holding `value`; every other byte as it was.

    A cell is what stands between two pipes; its padding is kept, its content replaced.
    """
    body = line.rstrip("\r\n")
    parts = body.split("|")
    padding = len(parts[index + 1]) - len(parts[index + 1].lstrip())
    trail = parts[index + 1][len(parts[index + 1].rstrip()) :]
    parts[index + 1] = " " * padding + value + trail
    return "|".join(parts) + line[len(body) :]


def _move(lines: list[str], index: int, cells: list[str], at: int, value: str) -> None:
    """Rewrites cell `at` of the line `index` when its value differs from `value`."""
    if cells[at] != value:
        lines[index] = _refill(lines[index], at, value)


def reanchor(text: str, root: Path = ROOT) -> str:
    """The map's text, its anchors and counts moved to the walk; refused where a row would move.

    Rewrites each live row's `Defined in` cell, each `built:` row's `By` cell and each classes
    row's `Activities` cell, and nothing else. On an anchored map the result equals `text`.
    Raises `Refused` or `MapError`. Writes nothing.
    """
    path = root / MAP
    defns = activity_defns(root)
    harness = built_lines(root)
    tables = _read(text, path)
    live = tables["activities"]

    keys = [_name(row[ACTIVITY]) for _, row in live]
    added = sorted(set(defns) - set(keys))
    if added:
        raise Refused(
            "add-row",
            f"no live row holds {_listed(added)}: the walk finds each under src/, and a new row "
            "is a change request",
        )
    removed = sorted(set(keys) - set(defns))
    if removed:
        raise Refused(
            "remove-row",
            f"no activity defn carries {_listed(removed)}, and a removed row is a change request",
        )
    changed = sorted(
        key
        for key, (_, row) in zip(keys, live, strict=True)
        if row[BY].startswith("built:") != (key in harness)
    )
    if changed:
        raise Refused(
            "change-class",
            f"the Class cell of {_listed(changed)} would change between kroker-sandbox and its "
            "design class, and a changed class is a change request",
        )

    lines = text.splitlines(keepends=True)
    for index, row in live:
        found = defns[_name(row[ACTIVITY])]
        real = [pair for pair in found if pair[0] != FAKES]
        fake = [pair for pair in found if pair[0] == FAKES]
        defined_in = ", ".join(f"`{where}:{line}`" for where, line in [*real, *fake])
        _move(lines, index, row, DEFINED_IN, defined_in)
        if row[BY].startswith("built:"):
            name = _name(row[ACTIVITY])
            _move(lines, index, row, BY, f"{BUILT}:{harness[name]}")

    counts = Counter(row[CLASS] for _, row in live)
    for index, row in tables["classes"]:  # a classes row's fourth cell is its Activities count
        _move(lines, index, row, 3, str(counts.get(_name(row[ACTIVITY]), 0)))
    return "".join(lines)


def _listed(names: Sequence[str]) -> str:
    return ", ".join(f"`{name}`" for name in names)


def main(argv: Sequence[str] | None = None) -> int:
    """The script; the module docstring says what its exit status means."""
    parser = argparse.ArgumentParser(
        prog="reanchor_queue_map.py",
        description="Move the queue map's line anchors and class counts to the AST walk.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="the repository the map and the walk are read from (default: this script's)",
    )
    args = parser.parse_args(argv)
    path: Path = args.root / MAP
    try:
        if not path.is_file():
            raise MapError(f"{path}: the map is absent")
        before = path.read_text(encoding="utf-8", newline="")
        after = reanchor(before, args.root)
        if after != before:
            path.write_text(after, encoding="utf-8", newline="")
    except Refused as error:
        print(f"{PREFIX}refused ({error.kind}): {error}", file=sys.stderr)
        return 1
    except (MapError, OSError) as error:
        print(f"{PREFIX}{error}", file=sys.stderr)
        return 1
    verb = "re-anchored" if after != before else "already anchored"
    print(f"{PREFIX}{verb} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
