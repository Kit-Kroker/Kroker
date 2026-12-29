"""What of a project's secrets a code task's sandbox gets: exactly what its grants resolve to
(027 T215; FR-CON-006).

A grant of the agent-access matrix names a tool; the tool's secret is the project's own
(``project/<id>/<tool>``) or the company's (``company/<tool>``) where it is bound to the project.
The environment built here holds those variables and nothing else: nothing of the worker's own
environment is in it. A lookup or a store that fails raises, so a task never runs with part of
its secrets."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Mapping
from types import MappingProxyType

from sdlc.ingest import IngestClient, IngestNotFound
from sdlc.secrets import SecretsBackend

_log = logging.getLogger(__name__)

TOOL_ENV: Mapping[str, str] = MappingProxyType(
    {
        "github": "GITHUB_TOKEN",
        "gitlab": "GITLAB_TOKEN",
        "jira": "JIRA_API_TOKEN",
        "linear": "LINEAR_API_KEY",
        "slack": "SLACK_BOT_TOKEN",
    }
)

_GRANTING = frozenset({"read", "write", "test", "comment"})  # any other level grants nothing
_PROJECT_ID = re.compile(r"prj_[A-Za-z0-9_-]+")


async def task_environment(
    project_id: str, agent_role: str, *, ingest: IngestClient, secrets: SecretsBackend
) -> dict[str, str]:
    """The secret variables of one task's sandbox: by its project and its agent role."""
    if not _PROJECT_ID.fullmatch(project_id):  # it becomes part of a secret's name
        raise ValueError(f"{project_id!r} is not a project id")
    access = await ingest.get_agent_access(project_id)
    tools = sorted(
        {
            grant["tool"]
            for grant in access["items"]
            if grant.get("agent_role") == agent_role and grant.get("level") in _GRANTING
        }
    )
    env: dict[str, str] = {}
    for tool in tools:
        variable = TOOL_ENV.get(tool)
        if variable is None:
            _log.warning("tool %r has no secret variable: nothing of it enters the sandbox", tool)
            continue
        ref = await _secret_ref(ingest, project_id, tool)
        if ref is None:
            _log.warning(
                "tool %r is granted to %r and has no secret in project %r",
                tool,
                agent_role,
                project_id,
            )
            continue
        env[variable] = await asyncio.to_thread(secrets.get, ref)
    return env


async def _secret_ref(ingest: IngestClient, project_id: str, tool: str) -> str | None:
    """The name of the tool's secret for this project, or None where it has none."""
    for ref in (f"project/{project_id}/{tool}", f"company/{tool}"):
        try:
            found = await ingest.resolve_secret_ref(ref)
        except IngestNotFound:
            continue
        if ref.startswith("company/"):
            bound = found.get("bound_projects")
            if not isinstance(bound, list) or project_id not in bound:
                continue
        return ref
    return None
