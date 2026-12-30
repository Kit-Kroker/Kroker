"""027 T422 (BE-4) adversarial rows: what the parity fixture can hide from its happy checks.

The happy file (test_parity_fixture.py) compares ``parity_routes.yaml`` with
``parity.todays_routes``
and checks shape, count, uniqueness and order. These rows press the places those checks are blind:
- YAML keeps the last of two equal keys without a word, so a duplicate key can change a route's
  meaning (or hide an edit) while every happy check still passes;
- a path that the shape check lets through but a server would serve wrongly, which matters once
  parity is retired (T521) and the fixture alone is read;
- a route that a source file declares outside the files parity reads, which the freeze cannot see.

Every row reads files or calls the happy file's own helpers on a copy. Nothing starts. A row fails
when
its guard is missing, and the reason is named in its assertion.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts.bundle import REPO_ROOT
from scripts.contracts.parity import METHODS, OPERATOR_SOURCE, SOURCES
from tests.contracts.test_parity_fixture import (
    FIXTURE,
    _diff,
    _read_fixture,
    _shape_errors,
)

BASE = FIXTURE.read_text(encoding="utf-8")
FIRST = "{surface: board, method: get, path: /projects}"


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "parity_routes.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, f"the fixture does not hold {old!r} exactly once"
    return text.replace(old, new)


def _loader_refusal(path: Path) -> str | None:
    """The reason the happy loader (``_read_fixture``) refuses the file, or None when it accepts.
    Used for duplicate keys, which only the loader can see: uniqueness and order would catch some
    by accident (a duplicate that moves a route changes the order), which is not the same guard."""
    try:
        _read_fixture(path)
    except AssertionError as refusal:
        return str(refusal)
    return None


def _outcome(path: Path) -> tuple[str, Any]:
    """('refused', why) when a happy rule refuses the file, else ('accepted', routes). The rules are
    the happy file's own: the shape (``_read_fixture``), no route listed twice, the sorted order."""
    try:
        routes = _read_fixture(path)
    except AssertionError as refusal:
        return "refused", str(refusal)
    keys = [(route.method, route.path) for route in routes]
    if len(set(keys)) != len(keys):
        return "refused", "a route is listed twice"
    if routes != sorted(routes, key=lambda route: (route.surface, route.path, route.method)):
        return "refused", "the routes are not sorted"
    return "accepted", routes


# -------------------------------------------------------------------------------- duplicate keys


def test_a_duplicate_surface_in_one_entry_is_refused(tmp_path: Path) -> None:
    """YAML keeps the last ``surface``: the file reads as dashboard although its author wrote board
    first. The fixture must refuse the entry, not take a value that was written twice."""
    text = _replace_once(
        BASE, FIRST, "{surface: board, surface: dashboard, method: get, path: /projects}"
    )
    refusal = _loader_refusal(_write(tmp_path, text))
    assert refusal is not None, "accepted with a duplicate surface"


def test_a_duplicate_method_with_conflicting_values_is_refused(tmp_path: Path) -> None:
    """``method: post`` then ``method: get``: the loader keeps get and drops the post silently."""
    text = _replace_once(
        BASE, FIRST, "{surface: board, method: post, method: get, path: /projects}"
    )
    refusal = _loader_refusal(_write(tmp_path, text))
    assert refusal is not None, "accepted with a duplicate method"


def test_an_identical_duplicate_path_is_refused_even_though_every_value_agrees(
    tmp_path: Path,
) -> None:
    """The two values are the same, so the fixture still lists the right route once. Every happy
    check passes: the file is still wrong, and the next edit to one copy would change the route
    silently."""
    text = _replace_once(
        BASE, FIRST, "{surface: board, method: get, path: /projects, path: /projects}"
    )
    refusal = _loader_refusal(_write(tmp_path, text))
    assert refusal is not None, "accepted an identical duplicate key"


def test_a_block_entry_with_a_duplicate_key_is_refused(tmp_path: Path) -> None:
    text = "routes:\n  - surface: board\n    surface: board\n    method: get\n    path: /projects\n"
    refusal = _loader_refusal(_write(tmp_path, text))
    assert refusal is not None, "accepted a block entry with a duplicate key"


def test_a_second_top_level_routes_key_is_refused(tmp_path: Path) -> None:
    """A second ``routes:`` with the same list: the loader keeps the second, the list is unchanged,
    and every happy check passes."""
    entries = BASE.split("routes:\n", 1)[1]
    refusal = _loader_refusal(_write(tmp_path, BASE + "routes:\n" + entries))
    assert refusal is not None, "accepted a duplicate top-level routes key"


# ----------------------------------------------------------------------------- the shape rules


@pytest.mark.parametrize(
    "document",
    [
        {"routes": [{"surface": "board", "method": ["get"], "path": "/projects"}]},
        {"routes": [{"surface": "board", "method": {"get": 1}, "path": "/projects"}]},
        {"routes": [{"surface": "board", "method": "get", "path": 123}]},
        {"routes": [{"surface": "board", "method": "get", "path": None}]},
        {"routes": [{"surface": "board", "method": "get", "path": ["/projects"]}]},
        {"routes": [{"surface": "Board", "method": "get", "path": "/projects"}]},
        {"routes": [{"surface": "board ", "method": "get", "path": "/projects"}]},
        {"routes": [{"surface": "board", "method": "GET", "path": "/projects"}]},
        {"routes": [{"surface": "board", "method": "", "path": "/projects"}]},
        {"routes": [{"surface": "board", "method": "get", "path": " /projects"}]},
        {"routes": [{"surface": "board", "method": "get", "path": "/projects", "x": 1}]},
        {"routes": [{"surface": "board", "method": "get"}]},
        {"routes": ["GET /projects"]},
        {"routes": None},
        {"routes": {"surface": "board"}},
        ["routes"],
        None,
    ],
    ids=[
        "method-list", "method-mapping", "path-int", "path-null", "path-list", "surface-case",
        "surface-trailing-space", "method-upper", "method-empty", "path-leading-space",
        "extra-key", "missing-key", "entry-string", "routes-null", "routes-mapping",
        "top-level-list", "empty-document",
    ],
)  # fmt: skip
def test_the_shape_check_refuses_a_malformed_document(document: Any) -> None:
    errors = _shape_errors(document)
    assert errors, f"the shape check accepted {document!r}"


@pytest.mark.parametrize(
    "path",
    ["/projects ", "/projects?page=1", "/projects/{project", "/projects/{}", "/projects/{a b}"],
    ids=["trailing-space", "query-string", "unclosed-placeholder", "empty-placeholder",
         "placeholder-with-space"],
)  # fmt: skip
def test_the_shape_check_refuses_a_path_that_no_server_could_serve_as_written(path: str) -> None:
    """Today the diff against parity catches these, because today's paths are clean. Once parity is
    retired (T521) only the fixture is read, and a path like this would be served as written."""
    errors = _shape_errors({"routes": [{"surface": "board", "method": "get", "path": path}]})
    assert errors, f"the shape check accepted the path {path!r}"


# ------------------------------------------------------------------------- uniqueness and order


def test_the_same_method_and_path_under_two_surfaces_is_refused(tmp_path: Path) -> None:
    text = _replace_once(
        BASE, FIRST, FIRST + "\n  - {surface: dashboard, method: get, path: /projects}"
    )
    kind, detail = _outcome(_write(tmp_path, text))
    assert kind == "refused", f"accepted one method and path on two surfaces: {detail}"


def test_an_identical_entry_in_place_of_a_route_is_refused_though_the_count_holds(
    tmp_path: Path,
) -> None:
    """One route listed twice and another dropped keeps the count at 32: refused by uniqueness,
    and by the diff against today's routes."""
    text = _replace_once(
        BASE,
        '  - {surface: board, method: get, path: "/projects/{project}"}\n',
        "  - {surface: board, method: get, path: /projects}\n",
    )
    kind, detail = _outcome(_write(tmp_path, text))
    assert kind == "refused", f"accepted a duplicate in place of a route: {detail}"


def test_an_out_of_order_fixture_is_refused(tmp_path: Path) -> None:
    lines = BASE.splitlines(keepends=True)
    first = next(i for i, line in enumerate(lines) if FIRST in line)
    second = next(i for i, line in enumerate(lines) if "{project}/events" in line)
    lines[first], lines[second] = lines[second], lines[first]
    kind, detail = _outcome(_write(tmp_path, "".join(lines)))
    assert kind == "refused", f"accepted an out-of-order fixture: {detail}"


# -------------------------------------------------------------------- coverage of today's routes


def _decorated_route_files() -> dict[str, list[str]]:
    """Every source file under src/ and interfaces/ that decorates a function with a route method
    and a literal path, read from the AST (not from parity's own list)."""
    found: dict[str, list[str]] = {}
    for root in (REPO_ROOT / "src", REPO_ROOT / "interfaces"):
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.py")):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for decorator in node.decorator_list:
                    if not (
                        isinstance(decorator, ast.Call)
                        and isinstance(decorator.func, ast.Attribute)
                        and decorator.func.attr in METHODS
                        and decorator.args
                        and isinstance(decorator.args[0], ast.Constant)
                        and isinstance(decorator.args[0].value, str)
                    ):
                        continue
                    rel = path.relative_to(REPO_ROOT).as_posix()
                    found.setdefault(rel, []).append(decorator.args[0].value)
    return found


def test_every_route_decorator_in_the_repository_is_in_a_file_parity_reads() -> None:
    """The freeze can only be as complete as parity's list of source files. A route added to any
    other module leaves both the fixture and today's routes unchanged, and the happy file passes."""
    readable = {relative for relative, _ in SOURCES} | {OPERATOR_SOURCE}
    unread = {
        file: paths for file, paths in _decorated_route_files().items() if file not in readable
    }
    assert not unread, f"route decorators outside parity's sources: {unread}"


def test_the_fixture_matches_the_decorators_read_from_the_source_files() -> None:
    """An independent count: the literal-path route decorators in parity's own source files, read
    from the AST here, equal the 32 routes the fixture freezes, less the operator's one constant."""
    readable = {relative for relative, _ in SOURCES}
    from_decorators = sorted(
        (file, path)
        for file, paths in _decorated_route_files().items()
        if file in readable
        for path in paths
    )
    fixture = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))["routes"]
    assert len(from_decorators) == len(fixture) - 1, (len(from_decorators), len(fixture))


def test_the_diff_of_an_equal_fixture_is_empty() -> None:
    """A guard on the happy helper itself: equal route lists give no diff text."""
    routes = _read_fixture(FIXTURE)
    assert _diff(routes, list(routes)) == ""
