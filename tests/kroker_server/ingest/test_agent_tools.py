"""The ingest lookup's role table is the agent gateway's (027 T418): all five roles, equal."""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
SERVICES = REPO / "src" / "kroker_server" / "apps" / "ingest" / "services.py"


def _held() -> dict[str, list[str]]:
    """AGENT_TOOLS as the source writes it: read without importing Django."""
    for node in ast.parse(SERVICES.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "AGENT_TOOLS":
            return {role: sorted(tools) for role, tools in ast.literal_eval(node.value).items()}
    raise AssertionError("AGENT_TOOLS is not there")


def test_the_role_table_equals_roles_yaml() -> None:
    document = yaml.safe_load((REPO / "api" / "agent-gateway" / "roles.yaml").read_text("utf-8"))
    assert _held() == {role: sorted(v["tools"]) for role, v in document["roles"].items()}
