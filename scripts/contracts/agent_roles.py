"""Check the agent gateway's role table and its tools (research R-13).

``api/agent-gateway/`` holds one JSON Schema document per MCP tool under
``tools/`` and the role → tool table ``roles.yaml``. This module checks that

- the table names the five agent roles and no other, and grants each role
  exactly the tools FR-GW-002 gives it — ``board.read`` and ``board.release``
  included (R-18);
- every tool FR-GW-002 gives a role has a tool file, and every tool file
  outside the eighteen FR-GW-002 names is granted by a role;
- every tool's ``x-kroker-zone`` is ``agent``: no tool maps to a system-zone
  write (FR-GW-003);
- no tool name contains a name of the system-write denylist.

:data:`FR_GW_002` is the table FR-GW-002 fixes, transcribed from
``spec-agents.md``; the spec itself is not read.

The check fails closed wherever it could otherwise pass without checking: a
table or a tool file that cannot be read is reported, so are a role without a
tools list, a tool without a name or a zone, a table with a sixth role or
without one of the five. One cause is one finding: a part with a problem of
its own is not also echoed by the checks that depend on it. A gateway without
``roles.yaml`` has no table yet: its tools are checked, the table is not
judged.

Never raises on bad content: each problem is a finding.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.contracts.bundle import REPO_ROOT
from scripts.contracts.validate_examples import ExampleError, Finding, read_yaml

GATEWAY_DIR = REPO_ROOT / "api" / "agent-gateway"
ROLES_FILE = "roles.yaml"
TOOLS = "tools"
TOOL_SUFFIXES = frozenset({".yaml", ".yml"})

ZONE_KEY = "x-kroker-zone"
AGENT_ZONE = "agent"

ROLES: tuple[str, ...] = ("researcher", "builder", "reviewer", "auditor", "coordinator")

#: The role → tool table FR-GW-002 fixes (spec-agents.md), transcribed.
FR_GW_002: dict[str, frozenset[str]] = {
    "researcher": frozenset(
        {
            "brain.read",
            "brain.write",
            "board.claim",
            "board.release",
            "board.evidence",
            "lab.propose",
            "lab.submit",
            "sandbox.run",
            "archive.read",
            "board.read",
        }
    ),
    "builder": frozenset(
        {
            "brain.read",
            "brain.write",
            "board.claim",
            "board.release",
            "board.evidence",
            "repo.write",
            "tests.run",
            "sandbox.run",
            "board.read",
        }
    ),
    "reviewer": frozenset(
        {
            "brain.read",
            "brain.write",
            "board.claim",
            "board.release",
            "review.comment",
            "lab.compare",
            "board.read",
        }
    ),
    "auditor": frozenset(
        {
            "brain.read",
            "brain.write",
            "metrics.read",
            "activity.read",
            "lab.flag",
            "board.read",
        }
    ),
    "coordinator": frozenset(
        {
            "brain.read",
            "brain.write",
            "board.create_task",
            "archive.read",
            "board.read",
        }
    ),
}

#: Names no tool may have: each is a system-zone write (FR-GW-003).
DENYLIST: tuple[str, ...] = (
    "score",
    "approve",
    "verify",
    "registry",
    "hidden",
    "rules.write",
    "verdict",
)

#: Every tool FR-GW-002 names.
SPEC_TOOLS: frozenset[str] = frozenset().union(*FR_GW_002.values())

MISSING: Any = object()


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


def denied_word(name: str) -> str | None:
    """The name of the denylist that `name` holds as a whole dot-separated
    part, ignoring case and surrounding space; None when it holds none."""
    for word in DENYLIST:
        if re.search(rf"(?:^|\.){re.escape(word)}(?:\.|$)", name.strip().lower()):
            return word
    return None


@dataclass(frozen=True)
class Tool:
    """An agent-gateway tool file and what it declares as ``name`` and
    ``x-kroker-zone`` — :data:`MISSING` for a key it does not have."""

    path: Path
    name: Any
    zone: Any


@dataclass(frozen=True)
class Table:
    """A readable role table: the roles whose entry is well formed, with
    their tools, and every role name the table has, well formed or not."""

    roles: dict[str, frozenset[str]]
    present: frozenset[str]


def load_tools(directory: Path) -> tuple[list[Tool], list[Finding]]:
    """Every tool file under `directory`, at any depth (``*.yaml`` /
    ``*.yml``), sorted by path, and the problems met reading them. A
    directory that does not exist holds no tools and is no problem."""
    tools: list[Tool] = []
    findings: list[Finding] = []
    directory = Path(directory)
    if directory.exists() and not directory.is_dir():
        return [], [Finding(directory, "expected a directory of tool files")]
    files = sorted(p for p in directory.rglob("*") if p.is_file() and p.suffix in TOOL_SUFFIXES)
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
        tools.append(Tool(path, document.get("name", MISSING), document.get(ZONE_KEY, MISSING)))
    return tools, findings


def check_tools(tools: list[Tool]) -> list[Finding]:
    """Whether each tool writes the agent zone and carries no system-write
    name, and has a name to check; in the order the tools are given."""
    findings: list[Finding] = []
    for tool in tools:
        name = tool.name
        if not _is_text(name):
            findings.append(
                Finding(
                    tool.path,
                    "name is missing"
                    if name is MISSING
                    else f"name must be a non-empty string, not {_kind(name)}",
                )
            )
            name = None
        zone = tool.zone
        if zone is MISSING:
            findings.append(
                Finding(tool.path, f"{ZONE_KEY} is missing: every tool writes the agent zone only")
            )
        elif zone != AGENT_ZONE:
            findings.append(
                Finding(tool.path, f"{ZONE_KEY} is {zone!r}: every tool writes the agent zone only")
            )
        if name is not None:
            word = denied_word(name)
            if word is not None:
                findings.append(
                    Finding(
                        tool.path,
                        f"name {name!r} contains {word!r}: a system-zone write no tool may map to",
                    )
                )
    return findings


def _entry(role: str, entry: Any, path: Path) -> tuple[frozenset[str] | None, Finding | None]:
    """The tools of one well-formed role entry; None and the finding when it
    is not."""
    where = f"role {role!r}"
    if not isinstance(entry, Mapping):
        return None, Finding(
            path, f"{where}: expected a mapping with a tools list, not {_kind(entry)}"
        )
    if "tools" not in entry:
        return None, Finding(path, f"{where}: tools is missing")
    tools = entry["tools"]
    if not isinstance(tools, list):
        return None, Finding(
            path, f"{where}: tools must be a list of tool names, not {_kind(tools)}"
        )
    for tool in tools:
        if not _is_text(tool):
            return None, Finding(
                path, f"{where}: tools must be a list of tool names ({tool!r} is not a name)"
            )
    names = list(dict.fromkeys(tools))
    for tool in names:
        if tools.count(tool) > 1:
            return None, Finding(path, f"{where}: {tool!r} is listed more than once")
    return frozenset(names), None


def _read_table(document: Any, path: Path) -> tuple[Table | None, list[Finding]]:
    """The table a readable document holds, and the problems met reading it:
    None and one finding when the document or its ``roles`` is unusable."""
    if not isinstance(document, Mapping):
        return None, [Finding(path, "expected a mapping (roles: {role: {tools: [...]}})")]
    if "roles" not in document:
        return None, [Finding(path, "roles is missing: the table names the five agent roles")]
    roles = document["roles"]
    if not isinstance(roles, Mapping):
        return None, [
            Finding(path, f"roles must be a mapping of role name to tools, not {_kind(roles)}")
        ]
    table: dict[str, frozenset[str]] = {}
    present: set[str] = set()
    findings: list[Finding] = []
    for name, entry in roles.items():
        if not _is_text(name):
            findings.append(
                Finding(path, f"role name must be a non-empty string, not {_kind(name)}")
            )
            continue
        present.add(name)
        if name not in ROLES:
            continue
        tools, problem = _entry(name, entry, path)
        if problem is not None:
            findings.append(problem)
        else:
            assert tools is not None
            table[name] = tools
    return Table(table, frozenset(present)), findings


def _check_roles(table: Table, path: Path) -> list[Finding]:
    """Whether the table has the five roles, each with the tools FR-GW-002
    gives it, and no other role; and whether everything it lists is a tool
    file. A role whose entry is malformed is not compared."""
    findings: list[Finding] = []
    for role in ROLES:
        if role not in table.present:
            findings.append(Finding(path, f"role {role!r} is missing from the table"))
    for role in ROLES:
        granted = table.roles.get(role)
        if granted is None:
            continue
        for tool in sorted(FR_GW_002[role] - granted):
            findings.append(Finding(path, f"role {role!r} does not grant {tool!r}"))
        for tool in sorted(granted - FR_GW_002[role]):
            findings.append(
                Finding(path, f"role {role!r} grants {tool!r}, which FR-GW-002 does not give it")
            )
    for role in sorted(table.present - set(ROLES)):
        findings.append(Finding(path, f"role {role!r} is not one of the five agent roles"))
    return findings


def check_agent_roles(gateway: Path | None = None) -> list[Finding]:
    """Check the tools under `gateway` (the repo's ``api/agent-gateway`` —
    :data:`GATEWAY_DIR`, read when called — when None) and its role table; []
    when every tool
    writes the agent zone and carries no system-write name, the table names
    the five roles with the tools FR-GW-002 gives them and no other role,
    every tool FR-GW-002 gives a role has a tool file, and every other tool
    file is granted by a role. A gateway without ``roles.yaml`` has its tools
    checked and its table not judged.

    Never raises on bad content. Findings come in a fixed order: ``tools``
    when it is not a directory, tool files that could not be read, tools (by
    path), then — when there is a table — the table file, its roles in the
    order they are written, the five roles in the order FR-GW-002 lists them,
    other roles (sorted), tools the table lists without a file, tool files no
    role grants (by path). A part with a problem of its own is not also
    echoed by the checks that depend on it: a role whose entry is malformed
    is not compared, the tools are not matched to the table while a tool file
    cannot be read or a tool has no name, a tool FR-GW-002 names is never
    reported as granted to no role, and a tool no role of the five grants is
    reported only once all five are well formed."""
    gateway = Path(gateway if gateway is not None else GATEWAY_DIR)
    tools, unreadable = load_tools(gateway / TOOLS)
    findings = unreadable + check_tools(tools)
    roles_path = gateway / ROLES_FILE
    if not roles_path.exists():
        return findings
    document, problems = load_roles(roles_path)
    findings += problems
    if problems:
        return findings
    table, problems = _read_table(document, roles_path)
    findings += problems
    if table is None:
        return findings
    findings += _check_roles(table, roles_path)
    if not unreadable and all(_is_text(tool.name) for tool in tools):
        named = {tool.name for tool in tools}
        for role in ROLES:
            granted = table.roles.get(role, frozenset())
            for tool in sorted((granted & FR_GW_002[role]) - named):
                findings.append(
                    Finding(roles_path, f"role {role!r} lists {tool!r}, which has no tool file")
                )
    if not problems and all(role in table.roles for role in ROLES):
        granted_by_any: set[str] = set().union(*(table.roles[role] for role in ROLES))
        for orphan in tools:
            if _is_text(orphan.name) and orphan.name not in SPEC_TOOLS | granted_by_any:
                findings.append(Finding(orphan.path, f"{orphan.name!r} is granted to no role"))
    return findings


def load_roles(path: Path) -> tuple[Any, list[Finding]]:
    """What the role table holds and the problem met reading it: None and one
    finding when it cannot be read."""
    try:
        return read_yaml(path), []
    except ExampleError as error:
        return None, [Finding(path, str(error))]


def main() -> int:
    """Check ``api/agent-gateway``; 0 when clean."""
    findings = check_agent_roles()
    for finding in findings:
        print(finding)
    if findings:
        return 1
    tools, _ = load_tools(GATEWAY_DIR / TOOLS)
    if not (GATEWAY_DIR / ROLES_FILE).exists():
        print(
            f"agent roles: no role table at {GATEWAY_DIR / ROLES_FILE}; {len(tools)} tools checked"
        )
        return 0
    print(f"agent roles ok: {len(FR_GW_002)} roles, {len(tools)} tools")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
