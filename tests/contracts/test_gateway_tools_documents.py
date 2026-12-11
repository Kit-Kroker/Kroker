"""The gateway tools (T069): the document rows of `.workspace/tmp/2026-12-12-p7-T069-contract.md`,
Part B.2, Part F (F-T69-a, b, d) and the no-hidden rule of F-T69-e, over the nine MCP tool files
T069 adds under `api/agent-gateway/tools/`, plus the untouched `board.read.yaml`.

The rows take the loaders and constants of `test_board_tools.py` and `test_gateway_tools.py` by
name. Each row collects its failures and asserts that the list is empty.
"""

import re
from typing import Any

import yaml

from tests.contracts.test_board_tools import (
    LINE_CEILING,
    PERMISSIONS,
    REFUSALS,
    load_tool,
    tool_path,
)
from tests.contracts.test_gateway_tools import GATEWAY_TOOLS, _properties

REQUIRED_KEYS: tuple[str, ...] = (
    "name",
    "title",
    "description",
    "x-kroker-zone",
    "x-kroker-roles",
    "x-kroker-quota",
    "x-kroker-permission",
    "x-kroker-refusals",
    "input",
    "output",
)
ROLES: dict[str, list[str]] = {
    "brain.read": ["researcher", "builder", "reviewer", "auditor", "coordinator"],
    "brain.write": ["researcher", "builder", "reviewer", "auditor", "coordinator"],
    "repo.write": ["builder"],
    "tests.run": ["builder"],
    "sandbox.run": ["researcher", "builder"],
    "review.comment": ["reviewer"],
    "metrics.read": ["auditor"],
    "activity.read": ["auditor"],
    "archive.read": ["researcher", "coordinator"],
}
QUOTA: dict[str, str] = {
    "brain.read": "read",
    "brain.write": "write",
    "repo.write": "write",
    "tests.run": "compute",
    "sandbox.run": "sandbox",
    "review.comment": "write",
    "metrics.read": "read",
    "activity.read": "read",
    "archive.read": "read",
}
PERMISSION: dict[str, str] = {
    "brain.read": "project.read",
    "brain.write": "brain.write",
    "repo.write": "work.pull",
    "tests.run": "work.pull",
    "sandbox.run": "work.pull",
    "review.comment": "work.pull",
    "metrics.read": "project.read",
    "activity.read": "project.read",
    "archive.read": "project.read",
}
# The words each description must carry beyond the wait and the four refusals (T069 B.2).
DESCRIPTION_WORDS: dict[str, tuple[str, ...]] = {
    "brain.read": (r"read[- ]log",),
    "brain.write": (r"space", r"quarantined"),
    "repo.write": (r"own branch",),
    "metrics.read": (r"hidden",),
    "archive.read": (r"hidden",),
}
EVIDENCE_FIELDS: tuple[str, ...] = ("evidence", "evidence_body")


def _registered() -> set[str]:
    """Every permission name the oracle defines, in either of its two sections."""
    if not PERMISSIONS.is_file():
        return set()
    document = yaml.safe_load(PERMISSIONS.read_text(encoding="utf-8")) or {}
    names: set[str] = set()
    for section in ("permissions", "pseudo_permissions"):
        block = document.get(section)
        if isinstance(block, dict):
            names |= {str(key) for key in block}
    return names


def _absent(name: str) -> str:
    return f"{name}: tool file is absent or does not parse as a mapping"


def test_all_nine_tool_files_exist() -> None:
    failures = [
        f"{tool_path(name)} is absent" for name in GATEWAY_TOOLS if not tool_path(name).is_file()
    ]
    assert failures == [], failures


def test_each_file_parses_with_its_required_keys_name_and_zone() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
            continue
        missing = [key for key in REQUIRED_KEYS if key not in document]
        if missing:
            failures.append(f"{name}: lacks the top-level keys {missing}")
        if document.get("name") != name:
            failures.append(f"{name}: name is {document.get('name')!r}, expected {name!r}")
        for key in ("title", "description"):
            value = document.get(key)
            if not isinstance(value, str) or not value.strip():
                failures.append(f"{name}: {key} is empty or not a string")
        if document.get("x-kroker-zone") != "agent":
            failures.append(f"{name}: x-kroker-zone is {document.get('x-kroker-zone')!r}")
        schema = document.get("input")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            failures.append(f"{name}: input is not an object schema")
    assert failures == [], failures


def test_roles_are_exactly_the_fr_gw_002_grant() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
        elif document.get("x-kroker-roles") != ROLES[name]:
            failures.append(
                f"{name}: x-kroker-roles is {document.get('x-kroker-roles')}, "
                f"expected {ROLES[name]}"
            )
    assert failures == [], failures


def test_quota_class_per_tool_per_f_t69_b() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
        elif document.get("x-kroker-quota") != QUOTA[name]:
            failures.append(
                f"{name}: x-kroker-quota is {document.get('x-kroker-quota')!r}, "
                f"expected {QUOTA[name]!r}"
            )
    assert failures == [], failures


def test_permission_per_tool_and_each_exists_in_the_oracle() -> None:
    failures: list[str] = []
    registered = _registered()
    if not PERMISSIONS.is_file():
        failures.append(f"{PERMISSIONS} is absent")
    for name in GATEWAY_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
            continue
        permission = document.get("x-kroker-permission")
        if permission != PERMISSION[name]:
            failures.append(
                f"{name}: x-kroker-permission is {permission!r}, expected {PERMISSION[name]!r}"
            )
        if permission not in registered:
            failures.append(f"{name}: {permission!r} is not defined in {PERMISSIONS.name}")
    assert failures == [], failures


def test_refusals_are_the_four_codes_and_the_description_names_wait_and_each() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
            continue
        if document.get("x-kroker-refusals") != list(REFUSALS):
            failures.append(
                f"{name}: x-kroker-refusals is {document.get('x-kroker-refusals')}, "
                f"expected {list(REFUSALS)}"
            )
        description: Any = document.get("description") or ""
        if not isinstance(description, str):
            failures.append(f"{name}: description is not a string")
            continue
        for word in ("wait", *REFUSALS):
            if not re.search(rf"\b{re.escape(word)}\b", description):
                failures.append(f"{name}: description does not mention {word!r}")
    assert failures == [], failures


def test_tool_specific_description_rules_are_stated() -> None:
    failures: list[str] = []
    for name, patterns in DESCRIPTION_WORDS.items():
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
            continue
        description = str(document.get("description") or "")
        for pattern in patterns:
            if not re.search(pattern, description, re.IGNORECASE):
                failures.append(f"{name}: description does not state /{pattern}/")
    assert failures == [], failures


def test_board_read_output_carries_no_evidence_body() -> None:
    failures: list[str] = []
    document = load_tool("board.read")
    if document is None:
        failures.append(_absent("board.read"))
    else:
        leaked = sorted(_properties(document.get("output")) & set(EVIDENCE_FIELDS))
        if leaked:
            failures.append(f"board.read: output declares evidence fields {leaked}")
    assert failures == [], failures


def test_each_tool_file_is_under_the_line_ceiling() -> None:
    failures: list[str] = []
    for name in GATEWAY_TOOLS:
        path = tool_path(name)
        if not path.is_file():
            failures.append(f"{path} is absent")
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines >= LINE_CEILING:
            failures.append(f"{path} holds {lines} lines, ceiling is {LINE_CEILING}")
    assert failures == [], failures
