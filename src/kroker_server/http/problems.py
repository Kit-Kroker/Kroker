"""Problem documents (RFC 9457, the core ``Problem``) with the registered codes."""

from __future__ import annotations

import json
from http import HTTPStatus
from typing import Any

from django.http import HttpResponse
from dmr.errors import global_error_handler
from dmr.exceptions import NotAuthenticatedError, RequestSerializationError, ValidationError

from kroker_api.control_plane.core import ProblemCode


class ApiProblem(Exception):
    """A refusal the client is told about. ``detail`` must carry nothing the caller sent."""

    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        *,
        title: str | None = None,
        instance: str | None = None,
        errors: list[dict[str, str]] | None = None,
    ) -> None:
        ProblemCode(code)  # an unregistered code is a ValueError, at the raise
        super().__init__(f"{status} {code}: {detail}")
        self.status = status
        self.code = code
        self.detail = detail
        self.title = title or HTTPStatus(status).phrase
        self.instance = instance
        self.errors = errors  # which parts of the request are refused, and why


def problem_response(problem: ApiProblem) -> HttpResponse:
    body: dict[str, object] = {
        "type": "about:blank",
        "title": problem.title,
        "status": problem.status,
        "detail": problem.detail,
        "code": problem.code,
    }
    if problem.instance is not None:
        body["instance"] = problem.instance
    if problem.errors is not None:
        body["errors"] = problem.errors
    return HttpResponse(
        json.dumps(body), status=problem.status, content_type="application/problem+json"
    )


def handle_error(endpoint: Any, controller: Any, exc: Exception) -> HttpResponse:
    """dmr's global error handler (``Settings.global_error_handler``)."""
    if isinstance(exc, ApiProblem):
        return problem_response(exc)
    if isinstance(exc, (ValidationError, RequestSerializationError)):
        # The serializer's own message can quote the request: it stays here.
        return problem_response(ApiProblem(422, "validation_failed", "The request is not valid."))
    if isinstance(exc, NotAuthenticatedError):
        return problem_response(ApiProblem(401, "unauthenticated", "Sign in first."))
    return global_error_handler(endpoint, controller, exc)
