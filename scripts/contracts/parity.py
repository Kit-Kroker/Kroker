"""Parity: every route today's code serves is carried into the contract once.

R-21 and CR-10. The dashboard, the agent board and the operator's chat give
way to the contract, and nothing they serve today may be lost on the way.
The routes are read from the source files themselves — an AST walk of the
route decorators — so a route added to or removed from today's code changes
what the contract must carry without anyone editing a list. Each route must
appear exactly once as the value of an ``x-kroker-parity`` extension on an
operation of the bundled documents. A value is one route or a list of them.
A route is its path — or ``METHOD /path`` where today's code serves one path
with more than one method (``/runs`` is both a GET and a POST); there a bare
path is refused as ambiguous.

The check fails closed. Whatever keeps a route from being read is a
finding — a source file that is missing, unparsable or holds no route, a
path that is not a plain string literal, a route registered on something
that is not a router or app built in the same file, a route style this
module does not read, a router prefix it would have to join — and while
any such finding exists nothing is compared: a route list that cannot be
trusted must not accuse the contract.

Findings come in a fixed order: the source files (in ``SOURCES`` order,
each file's problems in file order), the operator, then every route in the
order it was read, then every parity value that names no route of today's
code, or names one ambiguously.

Usage: ``python -m scripts.contracts.parity [plane ...]``.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.contracts.bundle import PLANES, REPO_ROOT, BundleError, bundle, output_for, root_for
from scripts.contracts.validate_examples import METHODS, ExampleError, Finding, read_yaml

PARITY_KEY = "x-kroker-parity"
BUNDLES = Path("build/contracts")

DASHBOARD = "dashboard"
BOARD = "board"
OPERATOR = "operator"
# What today's code serves, and the source file it is served from.
SOURCES = (
    ("src/sdlc/dashboard/api.py", DASHBOARD),
    ("src/sdlc/dashboard/read_routes.py", DASHBOARD),
    ("src/sdlc/board/api.py", BOARD),
)
# The operator's chat route is no decorator in this repository: its app is
# built by pydantic_ai.ui, and OPERATOR_SOURCE only names the path (a POST
# whose path ends in `/chat`). It is a constant, tied to that file.
OPERATOR_SOURCE = "src/sdlc/operator/agent.py"
OPERATOR_ROUTES = (("post", "/chat"),)

APP_TYPES = frozenset({"APIRouter", "FastAPI"})
# Calls that register a route in a style this module does not read.
UNREAD_STYLES = frozenset(
    {"api_route", "add_api_route", "websocket", "websocket_route", "mount", "add_route"}
)


@dataclass(frozen=True)
class Route:
    """A route today's code serves: the HTTP method, the path, and which
    surface declares it (``dashboard``, ``board`` or ``operator``)."""

    method: str
    path: str
    surface: str


@dataclass(frozen=True)
class Mention:
    """One route an operation claims to carry: where it is written, the text
    of the value, the method it names (None for a bare path) and its path."""

    plane: str
    where: str
    value: str
    method: str | None
    path: str


def _called(node: object) -> tuple[str | None, str | None]:
    """The object and the name of a call: ``obj.name(...)`` gives the object's
    name (None when the object is not a plain name), ``name(...)`` gives no
    object. Anything that is not a call: both None."""
    if not isinstance(node, ast.Call):
        return None, None
    if isinstance(node.func, ast.Name):
        return None, node.func.id
    if not isinstance(node.func, ast.Attribute):
        return None, None
    owner = node.func.value
    return (owner.id if isinstance(owner, ast.Name) else None), node.func.attr


def _app_names(tree: ast.AST) -> set[str]:
    """Names bound to ``APIRouter(...)`` or ``FastAPI(...)`` in the module."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets: list[ast.expr] = list(node.targets)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        if node.value is not None and _called(node.value)[1] in APP_TYPES:
            names.update(target.id for target in targets if isinstance(target, ast.Name))
    return names


def _unparsable(error: SyntaxError) -> str:
    return f"cannot be parsed as Python: line {error.lineno}: {error.msg}"


def _extract(text: str, surface: str) -> tuple[list[Route], list[str]]:
    """The routes one source file declares, in file order, and the problems
    met reading it (messages; the caller adds the file)."""
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        return [], [_unparsable(error)]
    apps = _app_names(tree)
    found: list[tuple[int, Route]] = []
    problems: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        owner, called = _called(node)
        if (called == "include_router" and owner in apps) or called in APP_TYPES:
            prefix = next((word.value for word in node.keywords if word.arg == "prefix"), None)
            if prefix is not None and not (isinstance(prefix, ast.Constant) and prefix.value == ""):
                problems.append(
                    (node.lineno, f"{called}(...): a router prefix this check does not join")
                )
        elif owner in apps and called in UNREAD_STYLES:
            problems.append(
                (node.lineno, f"{owner}.{called}(): a route style this check does not read")
            )
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            owner, called = _called(decorator)
            if called not in METHODS:
                continue
            name = owner if owner is not None else "<expression>"
            first = decorator.args[0] if decorator.args else None
            if owner not in apps:
                problems.append(
                    (node.lineno, f"@{name}.{called}(): not on a router or app built in this file")
                )
            elif not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
                problems.append(
                    (
                        node.lineno,
                        f"@{name}.{called}(): the route path is not a plain string literal",
                    )
                )
            else:
                found.append((node.lineno, Route(called, first.value, surface)))
    found.sort(key=lambda item: item[0])
    return [route for _, route in found], [message for _, message in sorted(problems)]


def _operator(root: Path) -> tuple[list[Route], list[Finding]]:
    """The operator's routes, and a finding for each its source no longer names."""
    routes = [Route(method, path, OPERATOR) for method, path in OPERATOR_ROUTES]
    source = Path(OPERATOR_SOURCE)
    try:
        tree = ast.parse((root / source).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        return routes, [Finding(source, f"cannot be read: {type(error).__name__}")]
    except SyntaxError as error:
        return routes, [Finding(source, _unparsable(error))]
    named = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    stale = [route.path for route in routes if route.path not in named]
    return routes, [Finding(source, f"no longer names the operator route {path}") for path in stale]


def todays_routes(root: Path | None = None) -> tuple[list[Route], list[Finding]]:
    """Every route today's code serves, in ``SOURCES`` order then the
    operator, and what stopped any from being read. A file that is missing,
    unparsable or holds no route is a finding; so is a path two routes share,
    because a parity value could not tell them apart."""
    root = REPO_ROOT if root is None else root
    routes: list[Route] = []
    findings: list[Finding] = []
    for relative, surface in SOURCES:
        source = Path(relative)
        try:
            text = (root / source).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            findings.append(Finding(source, f"cannot be read: {type(error).__name__}"))
            continue
        found, problems = _extract(text, surface)
        findings.extend(Finding(source, problem) for problem in problems)
        if not found and not problems:
            findings.append(Finding(source, "declares no route; it moved or changed shape"))
        routes.extend(found)
    found, operator_findings = _operator(root)
    routes.extend(found)
    findings.extend(operator_findings)
    seen: set[tuple[str, str]] = set()
    for route in routes:
        if (route.method, route.path) in seen:
            findings.append(
                Finding(
                    None,
                    f"today's routes share {route.method.upper()} {route.path}: "
                    "a parity value cannot tell them apart",
                )
            )
        seen.add((route.method, route.path))
    return routes, findings


def _split(value: str) -> tuple[str | None, str]:
    """``GET /runs`` names a method and a path; anything else is a bare path."""
    head, _, tail = value.partition(" ")
    return (head.lower(), tail) if tail and head.lower() in METHODS else (None, value)


def parity_mentions(
    documents: Mapping[str, Any],
) -> tuple[list[Mention], list[Finding]]:
    """Every ``x-kroker-parity`` value on an operation of every bundled
    document, in document order, and a finding for each value that is not a
    non-empty string (nor a list of them). The count does not depend on the
    operation having an ``operationId``; an extension anywhere but on an
    operation is not read."""
    mentions: list[Mention] = []
    findings: list[Finding] = []
    for plane, document in documents.items():
        bundle_path = BUNDLES / f"{plane}.yaml"
        paths = document.get("paths") if isinstance(document, Mapping) else None
        if not isinstance(paths, Mapping):
            findings.append(
                Finding(
                    bundle_path, "expected a mapping with a `paths` mapping (an OpenAPI document)"
                )
            )
            continue
        for path, item in paths.items():
            if not isinstance(item, Mapping):
                continue
            for method in METHODS:
                operation = item.get(method)
                if not isinstance(operation, Mapping) or PARITY_KEY not in operation:
                    continue
                where = f"{method.upper()} {path}"
                operation_id = operation.get("operationId")
                if isinstance(operation_id, str):
                    where += f" ({operation_id})"
                value = operation[PARITY_KEY]
                for element in value if isinstance(value, list) else [value]:
                    if isinstance(element, str) and element.strip():
                        named, named_path = _split(element)
                        mentions.append(Mention(plane, where, element, named, named_path))
                    else:
                        findings.append(
                            Finding(
                                bundle_path,
                                f"{where}: {PARITY_KEY} must hold route paths (non-empty strings); "
                                f"got {element!r}",
                            )
                        )
    return mentions, findings


def _compare(routes: list[Route], mentions: list[Mention]) -> list[Finding]:
    """Routes carried by no operation or by more than one, then parity values
    that name no route of today's code, or name one ambiguously. A bare path
    that today's code serves with several methods is one finding; the routes
    behind it are not also reported as missing."""
    by_path: dict[str, list[Route]] = {}
    for route in routes:
        by_path.setdefault(route.path, []).append(route)
    carried: dict[Route, list[str]] = {}
    problems: list[Finding] = []
    ambiguous: set[str] = set()
    for mention in mentions:
        place = f"{mention.plane} {mention.where}"
        named = by_path.get(mention.path, [])
        if mention.method is not None:
            match = next((route for route in named if route.method == mention.method), None)
        elif len(named) > 1:
            served = " and ".join(route.method.upper() for route in named)
            ambiguous.add(mention.path)
            problems.append(
                Finding(
                    None,
                    f"{place} carries '{mention.value}', which today's code serves as {served}: "
                    "write the method",
                )
            )
            continue
        else:
            match = named[0] if named else None
        if match is None:
            problems.append(
                Finding(
                    None,
                    f"{place} carries '{mention.value}', which today's code does not serve",
                )
            )
        else:
            carried.setdefault(match, []).append(place)
    findings: list[Finding] = []
    for route in routes:
        if route.path in ambiguous:
            continue
        places = carried.get(route, [])
        if not places:
            findings.append(
                Finding(
                    None,
                    f"today's route {route.method.upper()} {route.path} ({route.surface}) "
                    "is carried by no operation",
                )
            )
        elif len(places) > 1:
            findings.append(
                Finding(
                    None,
                    f"today's route {route.method.upper()} {route.path} is carried {len(places)} "
                    f"times, by {', '.join(places)}; expected exactly once",
                )
            )
    return findings + problems


def check_parity(root: Path | None, documents: Mapping[str, Any]) -> list[Finding]:
    """Whether the bundled ``documents`` (plane name to document) carry every
    route today's code serves exactly once. Nothing is compared while a
    route cannot be read, nor while a document is not an OpenAPI document or
    a parity value is not a route path: what cannot be read must not accuse
    the rest. An empty ``documents`` carries nothing, so every route is
    reported."""
    routes, findings = todays_routes(root)
    if findings:
        return findings
    mentions, findings = parity_mentions(documents)
    if findings:
        return findings
    return _compare(routes, mentions)


def load_documents(
    planes: Sequence[str] = PLANES, directory: Path | None = None
) -> tuple[dict[str, Any], list[Finding]]:
    """Bundle each plane and read it back: the documents, and one finding for
    each plane that could not be bundled or read (it has no document then)."""
    documents: dict[str, Any] = {}
    findings: list[Finding] = []
    for plane in planes:
        target = output_for(plane) if directory is None else directory / f"{plane}.yaml"
        try:
            documents[plane] = read_yaml(bundle(root_for(plane), target))
        except (BundleError, ExampleError) as error:
            findings.append(Finding(target, str(error)))
    return documents, findings


def main(argv: list[str] | None = None) -> int:
    """Bundle and check the named planes (all three by default); 0 when clean."""
    documents, findings = load_documents(list(argv) if argv else PLANES)
    for finding in findings:
        print(finding)
    if findings:
        return 1  # a plane is missing: nothing is compared
    findings = check_parity(REPO_ROOT, documents)
    for finding in findings:
        print(finding)
    if findings:
        return 1
    routes, _ = todays_routes(REPO_ROOT)
    print(f"parity ok: {len(routes)} of today's routes, each carried exactly once")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
