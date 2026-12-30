"""Reads of runs. Every one is bounded by the caller's projects: a run that is absent, another's
or of no project answers the same 404."""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass
from typing import Any

from temporalio.client import WorkflowExecutionStatus
from temporalio.service import RPCError, RPCStatusCode

from sdlc.contracts.queries import PendingDecisions

from ..db.scoping import Scope
from ..http.problems import ApiProblem
from .client import connect, is_missing, not_found, unavailable

_TOKEN = re.compile(r"[A-Za-z0-9_-]+")
MAX_LIMIT = 200


@dataclass(frozen=True)
class RunRow:
    run_id: str
    project_id: str
    outcome: str | None
    source: str | None
    status: str | None


def _attributes(execution: Any) -> dict[str, Any]:
    return {pair.key.name: pair.value for pair in execution.typed_search_attributes}


def _status(execution: Any) -> str | None:
    status = execution.status
    return None if status is None else status.name.lower()


async def described(scope: Scope, run_id: str, client: Any) -> tuple[Any, str, bool]:
    """The handle of a run the scope holds, its project, and whether it is running."""
    if not _TOKEN.fullmatch(run_id):
        raise not_found()
    client = client or await connect()
    try:
        handle = client.get_workflow_handle(run_id)
        execution = await handle.describe()
    except Exception as error:
        if is_missing(error):
            raise not_found() from None
        raise unavailable(error) from None
    project = _attributes(execution).get("KrokerProjectId")
    if project not in scope.projects:
        raise not_found()
    return handle, project, execution.status == WorkflowExecutionStatus.RUNNING


async def run_project(scope: Scope, run_id: str, *, client: Any = None) -> str:
    return (await described(scope, run_id, client))[1]


async def decision_cards(
    scope: Scope, run_id: str, *, client: Any = None
) -> list[PendingDecisions]:
    handle, _, running = await described(scope, run_id, client)
    if not running:
        return []  # a closed run owes nobody a decision
    try:
        return await handle.query("decision_cards", result_type=list[PendingDecisions])
    except Exception as error:
        raise unavailable(error) from None


def _visible(scope: Scope, outcome: str | None, source: str | None) -> str | None:
    """The visibility query over the scope's projects, or None when it holds none."""
    filters = (("KrokerOutcome", outcome), ("KrokerSource", source))
    for _, value in filters:
        if value is not None and not (isinstance(value, str) and _TOKEN.fullmatch(value)):
            raise ApiProblem(422, "validation_failed", "A filter is not a known word.")
    projects = sorted(p for p in scope.projects if _TOKEN.fullmatch(p))
    if not projects:
        return None
    listed = ",".join(f'"{p}"' for p in projects)
    clauses = [f"KrokerProjectId IN ({listed})"]
    clauses += [f'{name} = "{value}"' for name, value in filters if value is not None]
    return " AND ".join(clauses)


def _page_token(token: str | None) -> bytes | None:
    if token is None:
        return None
    refused = ApiProblem(422, "validation_failed", "The cursor is not one this list gave.")
    if not isinstance(token, str) or not token:
        raise refused
    try:
        padded = token.encode("ascii") + b"=" * (-len(token) % 4)
        return base64.b64decode(padded, altchars=b"-_", validate=True)
    except (ValueError, binascii.Error):
        raise refused from None


async def list_runs(
    scope: Scope,
    *,
    outcome: str | None = None,
    source: str | None = None,
    limit: int = 50,
    page_token: str | None = None,
    client: Any = None,
) -> tuple[list[RunRow], str | None]:
    if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
        raise ApiProblem(422, "validation_failed", f"The limit is 1 to {MAX_LIMIT}.")
    query = _visible(scope, outcome, source)
    token = _page_token(page_token)
    if query is None:
        return [], None
    client = client or await connect()
    try:
        pages = client.list_workflows(query, page_size=limit, next_page_token=token)
        await pages.fetch_next_page(page_size=limit)
        executions = list(pages.current_page or ())
    except RPCError as error:
        if error.status == RPCStatusCode.INVALID_ARGUMENT and token is not None:
            raise ApiProblem(422, "validation_failed", "The cursor is not valid.") from None
        raise unavailable(error) from None
    except Exception as error:
        raise unavailable(error) from None
    rows = []
    for execution in executions:
        held = _attributes(execution)
        if held.get("KrokerProjectId") in scope.projects:
            rows.append(
                RunRow(
                    execution.id,
                    held["KrokerProjectId"],
                    held.get("KrokerOutcome"),
                    held.get("KrokerSource"),
                    _status(execution),
                )
            )
    following = pages.next_page_token
    encoded = base64.urlsafe_b64encode(following).decode("ascii").rstrip("=") if following else None
    return rows, encoded


async def count_runs(
    scope: Scope, *, outcome: str | None = None, source: str | None = None, client: Any = None
) -> int:
    query = _visible(scope, outcome, source)
    if query is None:
        return 0
    client = client or await connect()
    try:
        return (await client.count_workflows(query)).count
    except Exception as error:
        raise unavailable(error) from None
