"""The data plane's own authentication (027 T418): one bearer token for the install.

It holds ``dataplane.ingest`` and nothing else, and is never a person or a role. It is checked
before anything of the request is read.
"""

from __future__ import annotations

import hmac
from typing import Any

from django.conf import settings
from dmr.security import SyncAuth

from ...http.problems import ApiProblem

MIN_TOKEN = 16


def _refused() -> ApiProblem:
    return ApiProblem(401, "unauthenticated", "The data plane's credential is required.")


class PlaneToken(SyncAuth):
    __slots__ = ()

    @property
    def www_authenticate_challenge(self) -> str | None:
        return "Bearer"

    def __call__(self, endpoint: Any, controller: Any) -> PlaneToken:
        held = settings.INGEST_TOKEN
        scheme, _, given = controller.request.headers.get("Authorization", "").partition(" ")
        if len(held) < MIN_TOKEN or scheme.lower() != "bearer":
            raise _refused()
        if not hmac.compare_digest(
            given.encode("utf-8", "surrogateescape"), held.encode("utf-8", "surrogateescape")
        ):
            raise _refused()
        return self

    # the contract's own security reaches the emitted document (openapi.emit)
    def security_schemes(self, metadata: Any, controller_cls: Any) -> dict[str, Any]:
        return {}

    def security_requirements(self, metadata: Any, controller_cls: Any) -> list[Any]:
        return []

    def provide_response_specs(
        self, metadata: Any, controller_cls: Any, existing_responses: Any
    ) -> list[Any]:
        return []  # each route declares its own statuses
