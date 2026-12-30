"""027 T422 (BE-4): today's 32 routes, frozen as a fixture that parity.py reads back.

The contract is the T422 row of .specify/specs/027-p7-console/tasks-be.md. ``parity.py`` still reads
the sources until T521; the fixture is what it reads after that. Until then the fixture must hold
exactly what ``parity.py`` reads from today's sources, so the two cannot drift apart unnoticed.

The live side is ``parity.todays_routes`` and nothing else: the sources are not parsed here. The
fixture is read with PyYAML and checked for shape, uniqueness and order before any comparison.

Expected shape (tests/contracts/fixtures/parity_routes.yaml):

    routes:
      - {surface: board, method: get, path: /boards}
      ...

Each entry carries exactly ``surface`` (``dashboard``, ``board`` or ``operator``), ``method`` (a
lower-case HTTP method) and ``path``. The list is sorted by (surface, path, method) and names each
route once. Every row here is RED until the fixture exists.
"""

from __future__ import annotations

import difflib
import re
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts.bundle import REPO_ROOT
from scripts.contracts.parity import METHODS, Route, todays_routes

FIXTURE = REPO_ROOT / "tests" / "contracts" / "fixtures" / "parity_routes.yaml"
SURFACES = ("dashboard", "board", "operator")
TODAY = 32
ENTRY_KEYS = {"surface", "method", "path"}
# a served path as written: plain segments and named placeholders, no query, no spaces
PATH = re.compile(r"(/([A-Za-z0-9._~-]|\{[A-Za-z_][A-Za-z0-9_:]*\})*)+")


class _UniqueKeys(yaml.SafeLoader):
    """safe_load keeps the last of two equal keys silently; here that is a refusal."""


def _mapping(loader: _UniqueKeys, node: yaml.MappingNode) -> dict[Any, Any]:
    keys = [loader.construct_object(key) for key, _ in node.value]
    assert len(keys) == len(set(keys)), f"a key is written twice: {keys}"
    return loader.construct_mapping(node)


_UniqueKeys.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def _key(route: Route) -> tuple[str, str, str]:
    """The order of the fixture: by surface, then path, then method."""
    return (route.surface, route.path, route.method)


def _line(route: Route) -> str:
    return f"{route.method.upper()} {route.path}  ({route.surface})"


def _fixture_or_fail() -> Path:
    if not FIXTURE.is_file():
        pytest.fail(
            f"{FIXTURE.relative_to(REPO_ROOT)} does not exist: T422 freezes today's routes there "
            "(parity.py reads the sources until T521)"
        )
    return FIXTURE


def _shape_errors(data: Any) -> list[str]:
    """Why the parsed document is not the fixture's shape; an empty list when it is."""
    if not isinstance(data, dict) or set(data) != {"routes"}:
        return [
            f"the top level must be a mapping with exactly one key, `routes`; got {data!r:.200}"
        ]
    entries = data["routes"]
    if not isinstance(entries, list):
        return ["`routes` must be a list"]
    errors = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != ENTRY_KEYS:
            errors.append(
                f"entry {index} must have exactly the keys {sorted(ENTRY_KEYS)}: {entry!r:.200}"
            )
            continue
        if entry["method"] not in METHODS:
            errors.append(
                f"entry {index}: method {entry['method']!r} is not a lower-case HTTP method"
            )
        if not PATH.fullmatch(str(entry["path"])):
            errors.append(f"entry {index}: path {entry['path']!r} is not a served path")
        if entry["surface"] not in SURFACES:
            errors.append(f"entry {index}: surface {entry['surface']!r} is not one of {SURFACES}")
    return errors


def _read_fixture(path: Path) -> list[Route]:
    """The fixture's routes, in file order. A shape error fails the row with the reasons."""
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeys)  # noqa: S506
    errors = _shape_errors(data)
    assert not errors, "\n".join(errors)
    return [
        Route(method=entry["method"], path=entry["path"], surface=entry["surface"])
        for entry in data["routes"]
    ]


def _diff(fixture: Sequence[Route], today: Sequence[Route]) -> str:
    """Empty when both hold the same routes. Otherwise a unified diff of their lines: ``-`` is
    a route the fixture holds and today's sources do not, ``+`` a route today's sources serve
    and the fixture does not. Each line names the method, the path and the surface."""
    left = sorted(_line(route) for route in fixture)
    right = sorted(_line(route) for route in today)
    if left == right:
        return ""
    header = [
        f"fixture ({len(fixture)} routes) against today's sources via parity.todays_routes "
        f"({len(today)} routes)",
        "'-' the fixture holds it and today's sources do not; '+' today's sources serve it and the "
        "fixture does not",
    ]
    body = difflib.unified_diff(
        left, right, "fixture: parity_routes.yaml", "today: parity.todays_routes", lineterm="", n=0
    )
    return "\n".join([*header, *body])


@pytest.fixture(scope="module")
def today() -> list[Route]:
    """parity.py's own reading of today's sources, with its findings required empty first."""
    routes, findings = todays_routes(REPO_ROOT)
    assert findings == [], f"parity cannot read today's sources, so nothing is frozen: {findings}"
    return routes


def test_the_fixture_exists_beside_the_contract_tests() -> None:
    _fixture_or_fail()


def test_the_fixture_has_the_shape_the_contract_names() -> None:
    path = _fixture_or_fail()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    errors = _shape_errors(data)
    assert not errors, "\n".join(errors)


def test_the_fixture_holds_exactly_the_routes_parity_reads(today: list[Route]) -> None:
    fixture = _read_fixture(_fixture_or_fail())
    diff = _diff(fixture, today)
    assert not diff, diff


def test_the_fixture_and_today_both_hold_thirty_two_routes(today: list[Route]) -> None:
    fixture = _read_fixture(_fixture_or_fail())
    assert len(today) == TODAY, f"parity reads {len(today)} routes today, the freeze is of {TODAY}"
    assert len(fixture) == TODAY, f"the fixture holds {len(fixture)} routes, expected {TODAY}"


def test_no_route_is_listed_twice() -> None:
    fixture = _read_fixture(_fixture_or_fail())
    seen: set[tuple[str, str]] = set()
    repeated = []
    for route in fixture:
        if (route.method, route.path) in seen:
            repeated.append(_line(route))
        seen.add((route.method, route.path))
    assert not repeated, f"listed more than once (parity cannot tell these apart): {repeated}"


def test_the_routes_are_in_stable_sorted_order() -> None:
    fixture = _read_fixture(_fixture_or_fail())
    assert fixture == sorted(fixture, key=_key), (
        "the fixture must be sorted by (surface, path, method); the sorted order is:\n"
        + "\n".join(_line(route) for route in sorted(fixture, key=_key))
    )


def test_a_mismatch_names_the_route_it_misses_and_the_one_it_adds(
    tmp_path: Path, today: list[Route]
) -> None:
    """A fixture that lacks a route today serves, and has one today does not serve, fails with both
    named, one on each side of the diff."""
    copy = tmp_path / "parity_routes.yaml"
    shutil.copy(_fixture_or_fail(), copy)
    data = yaml.safe_load(copy.read_text(encoding="utf-8"))
    removed = data["routes"].pop(0)
    data["routes"].append({"surface": "board", "method": "get", "path": "/not-served-today"})
    copy.write_text(yaml.safe_dump(data), encoding="utf-8")

    diff = _diff(_read_fixture(copy), today)
    assert diff, "a changed fixture must not compare equal"
    removed_line = f"+{removed['method'].upper()} {removed['path']}  ({removed['surface']})"
    added_line = "-GET /not-served-today  (board)"
    assert removed_line in diff.splitlines(), diff
    assert added_line in diff.splitlines(), diff
    assert "fixture: parity_routes.yaml" in diff and "today: parity.todays_routes" in diff
