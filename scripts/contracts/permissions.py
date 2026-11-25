"""Check the contract's permissions against the oracle (research R-11).

``api/permissions.yaml`` is the permission oracle: seven roles, the cell each
role holds for each permission, and the pseudo-permissions that sit outside
the role matrix. It is an oracle for tests; no API serves it. This module
checks four things:

- the oracle is well formed;
- its roles, in order, are the roles of the spec's "Permission matrix" table
  in ``spec-identity.md``, which the check parses;
- every cell equals that table's;
- every ``x-kroker-permission`` — on an operation of the bundled documents,
  or on an agent-gateway tool — names a permission the oracle defines, and
  every permission it defines is declared by at least one of them.

The check fails closed wherever it could otherwise pass without checking: a
missing or malformed oracle is reported and nothing else is judged (one with
no role is malformed), so are a table that cannot be read, a permission the
table names more than once, a marker nobody has mapped, and an operation or a
tool without a permission.

Never raises on bad content: each problem is a finding.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.contracts.bundle import PLANES, REPO_ROOT, BundleError, bundle, output_for, root_for
from scripts.contracts.validate_examples import METHODS, ExampleError, Finding, read_yaml

ORACLE_FILE = REPO_ROOT / "api" / "permissions.yaml"
TOOLS_DIR = REPO_ROOT / "api" / "agent-gateway" / "tools"
SPEC_FILE = REPO_ROOT / ".specify" / "specs" / "027-p7-console" / "spec-identity.md"

PERMISSION_KEY = "x-kroker-permission"
TOOL_SUFFIXES = frozenset({".yaml", ".yml"})
ORACLE_KEYS = ("roles", "permissions", "pseudo_permissions")
CELLS = ("allow", "deny", "own", "not_owner", "unprotected", "company_owner", "self")
CELL_CHOICE = ", ".join(CELLS)
PERMISSION_KIND = "one permission (a non-empty string)"
MISSING: Any = object()

# The spec's table: its heading, then the first table under it.
HEADING = re.compile(r"#{1,6} Permission matrix")
HEAD_COLUMNS = ("Permission", "What it allows")
NAME = re.compile(r"`([^`]+)`")
SEPARATOR = re.compile(r":?-+:?")

# What a cell of the spec's table means, per its legend.
TOKENS = {
    "●": "allow",
    "—": "deny",
    "● company Owner": "company_owner",
    "○ not Owner": "not_owner",
    "○ own": "own",
    "○ own project": "own",
    "○ unprotected": "unprotected",
}
# One permission, two markers: "allowed / refused" is the `self` limit.
SPLIT = {"● / ●": "allow", "● / —": "self"}


@dataclass(frozen=True)
class Matrix:
    """The spec's table: its role names in order, and for every permission
    the cell each role holds (a cell a bad marker left unread is absent)."""

    roles: tuple[str, ...]
    cells: Mapping[str, Mapping[str, str]]


@dataclass(frozen=True)
class Oracle:
    """What a readable oracle holds: its roles as ``(id, name)`` in file
    order and whether that list is sound; the permissions whose entry is
    well formed, with their cells as written (for declared roles); every
    name it defines, well formed or not."""

    roles: tuple[tuple[str, str], ...]
    roles_ok: bool
    permissions: Mapping[str, Mapping[str, Any]]
    names: frozenset[str]
    pseudo: tuple[str, ...]


@dataclass(frozen=True)
class Tool:
    """An agent-gateway tool file and what it declares as
    ``x-kroker-permission`` — :data:`MISSING` when it declares nothing."""

    path: Path
    permission: Any


def _kind(value: Any) -> str:
    if value is MISSING:
        return "missing"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a blank string" if not value.strip() else "a string"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, Mapping):
        return "a mapping"
    return f"a {type(value).__name__}"


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _squash(text: str) -> str:
    return " ".join(text.split())


def _has_keys(value: Any, keys: tuple[str, ...]) -> bool:
    return isinstance(value, Mapping) and set(value) == set(keys)


def _row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _marker(marker: str, count: int) -> tuple[list[str] | None, str | None]:
    """The cells one table cell names for `count` permissions, or None and
    the problem with the marker. A cell gives one marker per permission; one
    marker for a row of several holds for each of them; one permission with
    two markers is the split cell "allowed / refused"."""
    text = _squash(marker)
    parts = [part.strip() for part in text.split("/")]
    if len(parts) == 1 and count > 1:
        parts = parts * count  # one marker holds for every permission of the row
    if len(parts) == count:
        if all(part in TOKENS for part in parts):
            return [TOKENS[part] for part in parts], None
        return None, f'unknown marker "{text}"'
    if count == 1:
        if text in SPLIT:
            return [SPLIT[text]], None
        return None, f'unknown marker "{text}"'
    return None, f"{len(parts)} markers for {count} permissions"


def parse_matrix(text: str, path: Path | None = None) -> tuple[Matrix | None, list[Finding]]:
    """The "Permission matrix" table of a spec file's text: the table as a
    :class:`Matrix`, and the problems found in it. The matrix is None when
    the table cannot be located or has no usable header; a row with a
    problem is reported and kept as far as it could be read."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if HEADING.fullmatch(line)), None)
    if start is None:
        return None, [Finding(path, 'no "Permission matrix" heading in the spec file')]
    table: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("#"):
            break
        if line.startswith("|"):
            table.append(line)
        elif table:
            break
    if len(table) < 3:
        return None, [Finding(path, 'no table under the "Permission matrix" heading')]
    head = _row(table[0])
    if len(head) <= len(HEAD_COLUMNS) or tuple(head[:2]) != HEAD_COLUMNS:
        return None, [
            Finding(
                path,
                'the table\'s header must start with the columns "Permission" and '
                '"What it allows", then one per role',
            )
        ]
    roles = tuple(_squash(cell) for cell in head[2:])
    if len(set(roles)) != len(roles):
        return None, [Finding(path, "a role is a column of the table more than once")]
    bar = _row(table[1])
    if len(bar) != len(head) or not all(SEPARATOR.fullmatch(cell) for cell in bar):
        return None, [
            Finding(path, "the table's second row must separate its header from its rows")
        ]
    findings: list[Finding] = []
    cells: dict[str, dict[str, str]] = {}
    for number, line in enumerate(table[2:], 1):
        row = _row(line)
        names = [name.strip() for name in NAME.findall(row[0])] if row else []
        if not names:
            findings.append(Finding(path, f"row {number}: no permission name in its first cell"))
            continue
        seen: set[str] = set()  # what this row has named before its current position
        keep: list[bool] = []
        for name in names:
            first = name not in cells and name not in seen  # the table's first naming of it
            seen.add(name)
            keep.append(first)
            if not first:
                findings.append(
                    Finding(path, f"row {number}: {name} is in the table more than once")
                )
        for name, first in zip(names, keep, strict=True):
            if first:  # in the table from here on, however the rest of the row turns out
                cells[name] = {}
        if len(row) != len(head):
            findings.append(
                Finding(path, f"row {number}: expected {len(head)} cells, found {len(row)}")
            )
            continue
        for role, marker in zip(roles, row[2:], strict=True):
            values, problem = _marker(marker, len(names))
            if values is None or problem is not None:
                findings.append(
                    Finding(path, f"row {number} ({' / '.join(names)}), {role}: {problem}")
                )
                continue
            for name, value, first in zip(names, values, keep, strict=True):
                if first:
                    cells[name][role] = value
    return Matrix(roles, cells), findings


def _normalise(oracle: Any, path: Path | None) -> tuple[Oracle | None, list[Finding]]:
    """What a loaded oracle holds, and the problems in its shape. None when
    nothing can be judged against it. A part with a problem of its own is
    reported there and left out of what follows, so one cause is one finding
    (the role list: the roles are no longer compared; a permission's entry:
    its cells are no longer compared)."""
    unusable = "expected a mapping with the keys roles, permissions and pseudo_permissions"
    if not isinstance(oracle, Mapping) or set(oracle) != set(ORACLE_KEYS):
        return None, [Finding(path, unusable)]
    findings: list[Finding] = []

    roles: list[tuple[str, str]] = []
    declared: set[str] = set()  # every id the list names, on a well-formed entry or not
    named: set[str] = set()
    sound = True
    listed: Any = oracle["roles"]
    if not isinstance(listed, list):
        return None, [Finding(path, "roles must be a list")]
    if not listed:
        return None, [Finding(path, "roles must name at least one role")]
    for number, entry in enumerate(listed, 1):
        if not _has_keys(entry, ("id", "name")):
            findings.append(
                Finding(path, f"role {number}: expected a mapping with the keys id and name")
            )
            sound = False
            continue
        if not _is_text(entry["id"]):
            findings.append(
                Finding(
                    path, f"role {number}: id must be a non-empty string, not {_kind(entry['id'])}"
                )
            )
            sound = False
            continue
        role_id: str = entry["id"]
        repeated = role_id in declared
        declared.add(role_id)
        if not _is_text(entry["name"]):
            findings.append(
                Finding(
                    path,
                    f"role {number} ({role_id}): name must be a non-empty string, "
                    f"not {_kind(entry['name'])}",
                )
            )
            sound = False
            continue
        name: str = entry["name"]
        if repeated:
            findings.append(
                Finding(path, f"role {number}: id {role_id!r} is declared more than once")
            )
            sound = False
            continue
        if _squash(name) in named:
            findings.append(
                Finding(path, f"role {number}: name {name!r} is declared more than once")
            )
            sound = False
            continue
        named.add(_squash(name))
        roles.append((role_id, name))
    if not roles:
        return None, findings

    listed = oracle["permissions"]
    if not isinstance(listed, Mapping):
        return None, [*findings, Finding(path, "permissions must be a mapping")]
    permissions: dict[str, dict[str, Any]] = {}
    names: set[str] = set()
    for name, entry in listed.items():
        if not _is_text(name):
            findings.append(Finding(path, f"permission name {name!r} is not a non-empty string"))
            continue
        names.add(name)
        if not _has_keys(entry, ("what", "roles")):
            findings.append(
                Finding(path, f"{name}: expected a mapping with the keys what and roles")
            )
            continue
        if not _is_text(entry["what"]):
            findings.append(
                Finding(
                    path, f"{name}: what must be a non-empty string, not {_kind(entry['what'])}"
                )
            )
        written: Any = entry["roles"]
        if not isinstance(written, Mapping):
            findings.append(Finding(path, f"{name}: roles must be a mapping"))
            continue
        permissions[name] = {}
        for role_id, cell in written.items():
            if not isinstance(role_id, str) or (sound and role_id not in declared):
                findings.append(Finding(path, f"{name}: role {role_id!r} is not a declared role"))
                continue
            if not (isinstance(cell, str) and cell in CELLS):
                findings.append(
                    Finding(
                        path,
                        f"{name}: cell for {role_id} must be one of {CELL_CHOICE}, not {cell!r}",
                    )
                )
            permissions[name][role_id] = cell

    pseudo: list[str] = []
    listed = oracle["pseudo_permissions"]
    if not isinstance(listed, Mapping):
        return None, [*findings, Finding(path, "pseudo_permissions must be a mapping")]
    for name, entry in listed.items():
        if not _is_text(name):
            findings.append(Finding(path, f"permission name {name!r} is not a non-empty string"))
            continue
        if name in names:
            findings.append(Finding(path, f"{name}: is both a permission and a pseudo-permission"))
            continue
        names.add(name)
        if not _has_keys(entry, ("what",)):
            findings.append(Finding(path, f"{name}: expected a mapping with the key what"))
        elif not _is_text(entry["what"]):
            findings.append(
                Finding(
                    path, f"{name}: what must be a non-empty string, not {_kind(entry['what'])}"
                )
            )
        pseudo.append(name)
    return Oracle(tuple(roles), sound, permissions, frozenset(names), tuple(pseudo)), findings


def load_oracle(path: Path) -> tuple[Any, list[Finding]]:
    """What the oracle file holds and the problems met reading it: None and
    one finding when it cannot be read."""
    if not Path(path).exists():
        return None, [Finding(path, "permission oracle not found")]
    try:
        return read_yaml(path), []
    except ExampleError as error:
        return None, [Finding(path, str(error))]


def load_tools(directory: Path) -> tuple[list[Tool], list[Finding]]:
    """Every tool file under `directory`, at any depth (``*.yaml`` /
    ``*.yml``), sorted by path, and the problems met reading them. A
    directory that does not exist holds no tools and is no problem."""
    tools: list[Tool] = []
    findings: list[Finding] = []
    files = sorted(
        p for p in Path(directory).rglob("*") if p.is_file() and p.suffix in TOOL_SUFFIXES
    )
    for path in files:
        try:
            document = read_yaml(path)
        except ExampleError as error:
            findings.append(Finding(path, str(error)))
            continue
        if not isinstance(document, Mapping):
            findings.append(
                Finding(path, "expected a mapping (the tool is a JSON Schema document)")
            )
            continue
        tools.append(
            Tool(path, document[PERMISSION_KEY] if PERMISSION_KEY in document else MISSING)
        )
    return tools, findings


def _check_roles(oracle: Oracle, matrix: Matrix) -> list[Finding]:
    if not oracle.roles_ok:
        return []  # the role list's own findings already say what is wrong with it
    names = [_squash(name) for _, name in oracle.roles]
    if names != list(matrix.roles):
        return [
            Finding(
                None,
                "roles differ from the spec table: "
                f"oracle [{', '.join(names)}] vs spec [{', '.join(matrix.roles)}]",
            )
        ]
    return []


def _check_cells(oracle: Oracle, matrix: Matrix) -> list[Finding]:
    if not oracle.roles_ok:
        return []
    findings: list[Finding] = []
    column = {_squash(name): role_id for role_id, name in oracle.roles}
    for name, cells in oracle.permissions.items():
        table = matrix.cells.get(name)
        if table is None:
            findings.append(Finding(None, f"{name}: in the oracle but not in the spec table"))
            continue
        for role, expected in table.items():
            if role not in column:
                continue  # the roles finding already says the two lists differ
            actual = cells.get(column[role], MISSING)
            if actual is MISSING:
                findings.append(
                    Finding(
                        None,
                        f"{name}: {role} has no cell in the oracle; the spec table says {expected}",
                    )
                )
            elif actual in CELLS and actual != expected:
                findings.append(
                    Finding(
                        None,
                        f'{name}: {role} is "{actual}" in the oracle, '
                        f'"{expected}" in the spec table',
                    )
                )
    for name in matrix.cells:
        if name not in oracle.names:
            findings.append(Finding(None, f"{name}: in the spec table but not in the oracle"))
    return findings


def _note(
    where: str,
    value: Any,
    oracle: Oracle,
    used: set[str],
    findings: list[Finding],
    path: Path | None,
) -> None:
    where = f"{where}: " if where else ""
    if not _is_text(value):
        findings.append(
            Finding(path, f"{where}{PERMISSION_KEY} must be {PERMISSION_KIND}, not {_kind(value)}")
        )
    elif value not in oracle.names:
        findings.append(
            Finding(path, f'{where}{PERMISSION_KEY} "{value}" is not a permission in the oracle')
        )
    else:
        used.add(value)


def _operations(document: Any) -> Iterator[tuple[str, str, Any]]:
    if not isinstance(document, Mapping):
        return
    paths = document.get("paths")
    if not isinstance(paths, Mapping):
        return
    for path, item in paths.items():
        if not isinstance(item, Mapping):
            continue
        for method in METHODS:
            if method in item:
                yield str(path), method, item[method]


def _check_usage(oracle: Oracle, documents: Mapping[str, Any], tools: list[Tool]) -> list[Finding]:
    findings: list[Finding] = []
    used: set[str] = set()
    for plane in documents:
        if plane not in PLANES:
            findings.append(Finding(None, f'not a plane: "{plane}"'))
    for plane in PLANES:
        if plane not in documents:
            continue
        for path, method, operation in _operations(documents[plane]):
            where = f"{plane} {method.upper()} {path}"
            if isinstance(operation, Mapping) and _is_text(operation.get("operationId")):
                where += f" ({operation['operationId']})"
            value = (
                operation.get(PERMISSION_KEY, MISSING)
                if isinstance(operation, Mapping)
                else MISSING
            )
            _note(where, value, oracle, used, findings, None)
    for tool in tools:
        _note("", tool.permission, oracle, used, findings, tool.path)
    for name in sorted(oracle.names):
        if name not in used:
            findings.append(
                Finding(None, f"{name}: in the oracle but declared by no operation or tool")
            )
    return findings


def _read_text(path: Path) -> tuple[str | None, Finding | None]:
    try:
        return Path(path).read_text(encoding="utf-8"), None
    except FileNotFoundError:
        return None, Finding(path, "not found")
    except (UnicodeDecodeError, OSError) as error:
        reason = str(error).splitlines()[0] if str(error) else type(error).__name__
        return None, Finding(path, f"cannot be read as text: {reason}")


def _load_bundles() -> tuple[dict[str, Any], list[Finding]]:
    documents: dict[str, Any] = {}
    findings: list[Finding] = []
    for plane in PLANES:
        path = output_for(plane)
        if not path.exists():
            findings.append(Finding(path, "bundle not found"))
            continue
        try:
            document = read_yaml(path)
        except ExampleError as error:
            findings.append(Finding(path, str(error)))
            continue
        if not isinstance(document, Mapping):
            findings.append(Finding(path, "expected a mapping (an OpenAPI document)"))
            continue
        documents[plane] = document
    return documents, findings


def _check(
    oracle_file: Path, spec_file: Path, tools_dir: Path, documents: Mapping[str, Any] | None
) -> tuple[list[Finding], int, int]:
    findings: list[Finding] = []
    oracle, problems = load_oracle(oracle_file)
    findings += problems
    if oracle is None:
        return findings, 0, 0
    usable, problems = _normalise(oracle, oracle_file)
    findings += problems
    if usable is None:
        return findings, 0, 0
    text, problem = _read_text(spec_file)
    if problem is not None:
        findings.append(problem)
    matrix: Matrix | None = None
    if text is not None:
        matrix, problems = parse_matrix(text, spec_file)
        findings += problems
    if matrix is not None:
        findings += _check_roles(usable, matrix)
        findings += _check_cells(usable, matrix)
    tools, problems = load_tools(tools_dir)
    findings += problems
    if documents is None:
        documents, problems = _load_bundles()
        findings += problems
        if not documents:
            return findings, 0, len(tools)
    findings += _check_usage(usable, documents, tools)
    operations = sum(1 for document in documents.values() for _ in _operations(document))
    return findings, operations, len(tools)


def check_permissions(
    oracle_file: Path = ORACLE_FILE,
    spec_file: Path = SPEC_FILE,
    tools_dir: Path = TOOLS_DIR,
    documents: Mapping[str, Any] | None = None,
) -> list[Finding]:
    """Check the oracle, the spec's table, the tools and the documents'
    operations against each other; [] when the oracle is well formed and
    agrees with the spec, and every permission it defines is known and
    declared by at least one operation or tool.

    Never raises on bad content. `documents` maps a plane to its bundled
    document; None reads the bundles from ``build/contracts/``. Findings come
    in a fixed order: the oracle file (as written), the spec's table, roles,
    cells (oracle order, then the permissions only the table has), tool files
    that could not be read, operations (plane order, then document order),
    tools (by path), unused permissions (sorted). Without a usable oracle
    only its findings are returned: nothing else can be judged against it;
    the same goes for roles and cells when the role list or the table has a
    problem of its own.
    """
    return _check(oracle_file, spec_file, tools_dir, documents)[0]


def main(argv: list[str] | None = None) -> int:
    """Bundle and check the named planes (all three by default); 0 when clean."""
    status = 0
    documents: dict[str, Any] = {}
    for plane in list(argv) if argv else list(PLANES):
        try:
            documents[plane] = read_yaml(bundle(root_for(plane), output_for(plane)))
        except (BundleError, ExampleError) as error:
            print(error)
            status = 1
    findings, operations, tools = _check(ORACLE_FILE, SPEC_FILE, TOOLS_DIR, documents)
    for finding in findings:
        print(finding)
    if findings:
        return 1
    oracle, _ = _normalise(load_oracle(ORACLE_FILE)[0], ORACLE_FILE)
    assert oracle is not None  # it was usable a moment ago, or findings would not be empty
    print(
        f"permissions ok: {len(oracle.permissions)} permissions, {len(oracle.pseudo)} "
        f"pseudo-permissions, {len(oracle.roles)} roles; "
        f"declared by {operations} operations and {tools} tools"
    )
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
