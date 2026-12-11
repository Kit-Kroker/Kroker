"""The board tools (T068): the document rows of `.workspace/tmp/2026-12-11-p7-T068-contract.md`,
Part B.2 and F-T68-a to F-T68-c, over the five MCP tool files under `api/agent-gateway/tools/`.

The rows take `load_tool`, `tool_path` and the module constants of `test_board_tools.py` by name.
Each row collects its failures and asserts that the list is empty.
"""

import re
from typing import Any

import yaml

from tests.contracts.test_board_tools import (
    LINE_CEILING,
    PERMISSIONS,
    REFUSALS,
    TOOLS,
    load_tool,
    tool_path,
)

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
    "board.read": ["researcher", "builder", "reviewer", "auditor", "coordinator"],
    "board.claim": ["researcher", "builder", "reviewer"],
    "board.release": ["researcher", "builder", "reviewer"],
    "board.evidence": ["researcher", "builder"],
    "board.create_task": ["coordinator"],
}
QUOTA: dict[str, str] = {
    "board.read": "read",
    "board.claim": "claim",
    "board.release": "none",
    "board.evidence": "write",
    "board.create_task": "write",
}
PERMISSION: dict[str, str] = {
    "board.read": "project.read",
    "board.claim": "work.pull",
    "board.release": "work.pull",
    "board.evidence": "work.pull",
    "board.create_task": "work.start",
}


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


def test_all_five_tool_files_exist() -> None:
    failures = [f"{tool_path(name)} is absent" for name in TOOLS if not tool_path(name).is_file()]
    assert failures == [], failures


def test_each_file_parses_with_its_required_keys_name_and_zone() -> None:
    failures: list[str] = []
    for name in TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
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
        elif schema.get("additionalProperties") is not False:
            failures.append(f"{name}: input does not set additionalProperties false")
    assert failures == [], failures


def test_roles_are_exactly_the_fr_gw_002_grant() -> None:
    failures: list[str] = []
    for name in TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        if document.get("x-kroker-roles") != ROLES[name]:
            failures.append(
                f"{name}: x-kroker-roles is {document.get('x-kroker-roles')}, "
                f"expected {ROLES[name]}"
            )
    assert failures == [], failures


def test_quota_class_per_tool_with_release_never_quota_blocked() -> None:
    failures: list[str] = []
    for name in TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
            continue
        if document.get("x-kroker-quota") != QUOTA[name]:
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
    for name in TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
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
    for name in TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(f"{name}: tool file is absent or does not parse as a mapping")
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


def test_each_tool_file_is_under_the_line_ceiling() -> None:
    failures: list[str] = []
    for name in TOOLS:
        path = tool_path(name)
        if not path.is_file():
            failures.append(f"{path} is absent")
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines >= LINE_CEILING:
            failures.append(f"{path} holds {lines} lines, ceiling is {LINE_CEILING}")
    assert failures == [], failures
