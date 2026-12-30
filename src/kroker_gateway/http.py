"""The gateway's problem documents (RFC 9457, the core ``Problem``) and entity tags."""

from __future__ import annotations

import hashlib
import json
from http import HTTPStatus
from typing import Any

from django.http import HttpRequest, HttpResponse
from dmr.errors import global_error_handler
from dmr.exceptions import RequestSerializationError, ValidationError


class GatewayProblem(Exception):
    """A refusal raised through the gateway's handlers; ``detail`` echoes nothing sent."""

    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(f"{status} {code}: {detail}")
        self.status, self.code, self.detail = status, code, detail


def handle_error(endpoint: Any, controller: Any, exc: Exception) -> HttpResponse:
    """dmr's global error handler (``Settings.global_error_handler``)."""
    if isinstance(exc, GatewayProblem):
        return problem(exc.status, exc.code, exc.detail)
    if isinstance(exc, (ValidationError, RequestSerializationError)):
        # the serializer's own message can quote the request: it stays here
        return problem(422, "validation_failed", "The request is not valid.")
    return global_error_handler(endpoint, controller, exc)


def problem(
    status: int,
    code: str,
    detail: str,
    *,
    title: str | None = None,
    instance: str | None = None,
) -> HttpResponse:
    """An ``application/problem+json`` response. Nothing given here becomes a header."""
    body: dict[str, object] = {
        "type": "about:blank",
        "title": title or HTTPStatus(status).phrase,
        "status": status,
        "detail": detail,
        "code": code,
    }
    if instance is not None:
        body["instance"] = instance
    return HttpResponse(json.dumps(body), status=status, content_type="application/problem+json")


def etag(content: bytes) -> str:
    """The strong entity tag of `content`."""
    return f'"{hashlib.sha256(content).hexdigest()}"'


def if_match_failed(request: HttpRequest, content: bytes) -> HttpResponse | None:
    """412 ``stale_if_match`` unless ``If-Match`` is exactly the tag of the current `content`."""
    if request.headers.get("If-Match") == etag(content):
        return None
    return problem(412, "stale_if_match", "If-Match does not name the current entity tag.")


def not_modified(request: HttpRequest, content: bytes) -> HttpResponse | None:
    """304 when ``If-None-Match`` lists the tag of the current `content`."""
    current = etag(content)
    listed = (tag.strip() for tag in request.headers.get("If-None-Match", "").split(","))
    if current not in listed:
        return None
    return HttpResponse(status=304, headers={"ETag": current})
