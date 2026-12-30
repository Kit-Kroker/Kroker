"""Writes to a run, each after the run is found in the caller's projects."""

from __future__ import annotations

from typing import Any

from temporalio.client import WorkflowUpdateFailedError
from temporalio.exceptions import ApplicationError

from sdlc.contracts.answers import AnswerResult
from sdlc.contracts.ids import decode_decision_id
from sdlc.contracts.signals import Decide

from ..db.scoping import Scope
from ..http.problems import ApiProblem
from .client import is_missing, run_closed, unavailable
from .queries import described

# the run's refusal types (workflows/gates.py, the decide update)
_REFUSALS = {
    "decision_stale": (409, "decision_stale", "The decision changed; reload it."),
    "not_a_person": (403, "not_a_person", "Only a person may do this."),
    "decision_unknown": (404, "not_found", "No such decision."),
    "decision_invalid": (422, "validation_failed", "The card offers no such answer."),
}


async def decide(
    scope: Scope, run_id: str, decision: Decide, *, client: Any = None
) -> AnswerResult:
    handle, _, running = await described(scope, run_id, client)
    if decode_decision_id(decision.decision_id).workflow_id != run_id:
        raise ApiProblem(*_REFUSALS["decision_unknown"])
    if not running:
        raise run_closed()
    try:
        return await handle.execute_update("decide", decision, result_type=AnswerResult)
    except WorkflowUpdateFailedError as error:
        cause = error.cause
        kind = cause.type if isinstance(cause, ApplicationError) else None
        if kind in _REFUSALS:
            raise ApiProblem(*_REFUSALS[kind]) from None
        raise unavailable(error) from None
    except Exception as error:
        if is_missing(error):
            raise run_closed() from None
        raise unavailable(error) from None


async def cancel(scope: Scope, run_id: str, *, client: Any = None) -> None:
    handle, _, running = await described(scope, run_id, client)
    if not running:
        raise run_closed()
    try:
        await handle.cancel()
    except Exception as error:
        if is_missing(error):
            raise run_closed() from None
        raise unavailable(error) from None
