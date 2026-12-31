"""Starting a chain run (FR-ID-016: never without a project)."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

from django.conf import settings
from pydantic import ValidationError
from temporalio.exceptions import WorkflowAlreadyStartedError

from sdlc.contracts.starts import GraphStart, PinnedDocument
from sdlc.core.models import PipelineConfig, RoleConfig
from sdlc.p7_start import start_p7_run

from ..apps.projects.models import Project, ProjectRepository
from ..db.scoping import Scope
from ..http.problems import ApiProblem
from .client import ORCHESTRATOR_QUEUE, connect, unavailable

RUN_ID = re.compile(r"[A-Za-z0-9_-]+")


def _sha(value: Any) -> str:
    """The store's address of a document: SHA-256 of its sorted, compact JSON."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def agent_config(cfg: PipelineConfig, roles: Mapping[str, RoleConfig]) -> PinnedDocument:
    """The pinned agent config of a start: the complete config and the roles, so that the run
    takes no default from a worker's environment."""
    value = {
        "config": cfg.model_dump(mode="json"),
        "roles": {name: role.model_dump(mode="json") for name, role in roles.items()},
    }
    return PinnedDocument.model_validate({"value": value, "sha": _sha(value)})


def _invalid(detail: str) -> ApiProblem:
    return ApiProblem(422, "validation_failed", detail)


def _read(given: GraphStart | Mapping[str, Any]) -> GraphStart:
    if isinstance(given, Mapping):
        try:
            start: GraphStart = GraphStart.model_validate_json(json.dumps(given))
        except (ValidationError, TypeError, ValueError):
            raise _invalid("The start is not valid: a run is started in a project.") from None
    else:
        start = given
    for document in (start.graph, start.agent_config, start.agent_overrides):
        if _sha(document.value) != document.sha:
            raise _invalid("A pinned document does not match its hash.")
    return start


async def start_chain(
    scope: Scope, start: GraphStart | Mapping[str, Any], *, run_id: str, client: Any = None
) -> str:
    """Start the run and answer its id; a refusal starts nothing."""
    start = _read(start)
    if start.principal.kind != "person":
        raise ApiProblem(403, "not_a_person", "Only a person starts a run.")
    if not RUN_ID.fullmatch(run_id):
        raise _invalid("A run id is letters, digits, hyphens and underscores.")
    project = start.project_id
    if (
        project not in scope.projects
        or not await Project.objects.scoped(scope).filter(id=project).aexists()
    ):
        raise ApiProblem(404, "not_found", "No such project.")
    if start.company_id != settings.COMPANY_ID:
        raise _invalid("The start names another company.")
    bound = ProjectRepository.objects.scoped(scope).filter(project=project)
    urls = {url async for url in bound.values_list("repository", flat=True)}
    named = start.repository.url if start.repository is not None else None
    if urls and named not in urls:
        # never greenfield for a project that has code, never another's code (CR-P3-05)
        raise _invalid("The start names one of the project's repositories.")
    if not urls and named is not None:
        raise _invalid("The project has no such repository.")
    client = client or await connect()
    try:
        await start_p7_run(
            client,
            "GraphWorkflow",
            start,
            id=run_id,
            task_queue=ORCHESTRATOR_QUEUE,
            self_hosted=settings.SELF_HOSTED,
        )
    except WorkflowAlreadyStartedError:
        raise ApiProblem(409, "idempotency_mismatch", "The run id is already in use.") from None
    except Exception as error:
        raise unavailable(error) from None
    return run_id
