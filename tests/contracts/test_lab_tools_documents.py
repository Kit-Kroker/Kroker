"""The Lab tools (T070): the document rows of `.workspace/tmp/2026-12-12-p7-T070-contract.md`,
Part B (F-T70-a, b, d, e) and Part C item 2, over the four MCP tool files T070 adds under
`api/agent-gateway/tools/`: `lab.propose`, `lab.submit`, `lab.compare` and `lab.flag`.

The rows take the loaders and constants of `test_board_tools.py`, `test_gateway_tools.py` and
`test_lab_tools.py` by name. Each row collects its failures and asserts that the list is empty.
"""

import re

import yaml

from tests.contracts.test_board_tools import (
    LINE_CEILING,
    PERMISSIONS,
    REFUSALS,
    load_tool,
    tool_path,
)
from tests.contracts.test_lab_tools import LAB_TOOLS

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
    "lab.propose": ["researcher"],
    "lab.submit": ["researcher"],
    "lab.compare": ["reviewer"],
    "lab.flag": ["auditor"],
}
PERMISSION: dict[str, str] = {
    "lab.propose": "work.pull",
    "lab.submit": "work.pull",
    "lab.compare": "project.read",
    "lab.flag": "work.pull",
}
QUOTA: dict[str, str] = {
    "lab.propose": "write",
    "lab.submit": "validation",
    "lab.compare": "read",
    "lab.flag": "write",
}
# Each description must state these phrases (F-T70-d, F-T70-e, Part C item 2). A phrase is a regex.
# The "unreachable" rules are checked within a bounded window after the refusal code's name.
DESCRIPTION_RULES: dict[str, tuple[str, ...]] = {
    "lab.propose": (
        r"agent\.lab_proposal",
        r"system\.lab_transition",
        r"ineligible|not eligible",
        r"(?s)stale_fence.{0,200}?unreachable",
        r"(?s)self_review.{0,200}?unreachable",
    ),
    "lab.submit": (
        r"anti-gaming",
        r"gate_refused",
        r"quota_spent",
        r"system\.lab_transition",
        r"(?s)stale_fence.{0,200}?unreachable",
        r"(?s)self_review.{0,200}?unreachable",
    ),
    "lab.compare": (
        r"advisory",
        r"(?s)self_review.{0,300}?family",
        r"(?s)self_review.{0,300}?declared",
        r"hidden",
        r"seed",
        r"(?s)stale_fence.{0,200}?unreachable",
    ),
    "lab.flag": (
        r"proposal[ _]only",
        r"system\.lab_flag",
        r"system\.lab_transition",
        r"self_review",
        r"(?s)stale_fence.{0,200}?unreachable",
    ),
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


def _absent(name: str) -> str:
    return f"{name}: tool file is absent or does not parse as a mapping"


def test_all_four_lab_tool_files_exist() -> None:
    failures = [
        f"{tool_path(name)} is absent" for name in LAB_TOOLS if not tool_path(name).is_file()
    ]
    assert failures == [], failures


def test_each_file_parses_with_its_required_keys_name_and_zone() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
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
    for name in LAB_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
        elif document.get("x-kroker-roles") != ROLES[name]:
            failures.append(
                f"{name}: x-kroker-roles is {document.get('x-kroker-roles')}, "
                f"expected {ROLES[name]}"
            )
    assert failures == [], failures


def test_permission_per_tool_per_f_t70_a_and_each_exists_in_the_oracle() -> None:
    failures: list[str] = []
    registered = _registered()
    if not PERMISSIONS.is_file():
        failures.append(f"{PERMISSIONS} is absent")
    for name in LAB_TOOLS:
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


def test_quota_per_tool_per_f_t70_b() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
        elif document.get("x-kroker-quota") != QUOTA[name]:
            failures.append(
                f"{name}: x-kroker-quota is {document.get('x-kroker-quota')!r}, "
                f"expected {QUOTA[name]!r}"
            )
    assert failures == [], failures


def test_refusals_are_the_four_codes_and_the_description_names_wait_and_each() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
            continue
        if document.get("x-kroker-refusals") != list(REFUSALS):
            failures.append(
                f"{name}: x-kroker-refusals is {document.get('x-kroker-refusals')}, "
                f"expected {list(REFUSALS)}"
            )
        description = document.get("description")
        if not isinstance(description, str):
            failures.append(f"{name}: description is not a string")
            continue
        for word in ("wait", *REFUSALS):
            if not re.search(rf"\b{re.escape(word)}\b", description):
                failures.append(f"{name}: description does not mention {word!r}")
    assert failures == [], failures


def test_each_description_states_its_tool_specific_rules() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        document = load_tool(name)
        if document is None:
            failures.append(_absent(name))
            continue
        description = str(document.get("description") or "")
        for pattern in DESCRIPTION_RULES[name]:
            if not re.search(pattern, description, re.IGNORECASE):
                failures.append(f"{name}: description does not state /{pattern}/")
    assert failures == [], failures


def test_each_lab_tool_file_is_under_the_line_ceiling() -> None:
    failures: list[str] = []
    for name in LAB_TOOLS:
        path = tool_path(name)
        if not path.is_file():
            failures.append(f"{path} is absent")
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines >= LINE_CEILING:
            failures.append(f"{path} holds {lines} lines, ceiling is {LINE_CEILING}")
    assert failures == [], failures
