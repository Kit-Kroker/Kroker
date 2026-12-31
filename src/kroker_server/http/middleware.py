"""What every request starts without (027 T410)."""

from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from ..db.scoping import token_limit_cleared


def no_token_left_over(
    get_response: Callable[[HttpRequest], HttpResponse],
) -> Callable[[HttpRequest], HttpResponse]:
    """A token's limit belongs to its own request: a thread serves the next one without it."""

    def handle(request: HttpRequest) -> HttpResponse:
        with token_limit_cleared():
            return get_response(request)

    return handle
