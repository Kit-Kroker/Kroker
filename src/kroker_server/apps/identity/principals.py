"""Who acts: the three principal kinds, how a request names one, and how one is shown (027 T409).

A browser session is a person, and so is a personal access token, within its own scope (T410).
Agent sessions join here.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.conf import settings
from dmr.security import SyncAuth

from kroker_api._emit import operation_rule

from ...db.scoping import Scope
from ...http.guard import Principal
from . import services
from .models import Person

KROKER_ID = "kroker"


def _takes_a_token(operation_id: str) -> bool:
    operation, _ = operation_rule("control-plane", operation_id)
    declared = operation.get("security")
    # an operation that declares none of its own has the document's: the cookie or a token
    return declared is None or any("patBearer" in entry for entry in declared)


class SessionAuth(SyncAuth):
    """Sets ``request.principal`` from the session or, where the contract takes one, from a
    personal access token, before anything else of the request is read, so that a caller who is not
    signed in learns nothing about what a route takes."""

    __slots__ = ()

    @property
    def www_authenticate_challenge(self) -> str | None:
        return None  # a cookie is no HTTP authentication scheme

    def __call__(self, endpoint: Any, controller: Any) -> SessionAuth:
        request = controller.request
        # a request that offers a credential in the header is judged by it: a bad token is never
        # rescued by the cookie beside it
        header = request.headers.get("Authorization")
        if header is not None and _takes_a_token(endpoint.metadata.operation_id):
            from . import pats  # it writes audit rows, and the audit slice imports this module

            request.principal = pats.principal_of(header)
        else:
            request.principal = Principal("person", services.require_session(request))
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


def person_names(ids: Iterable[str]) -> dict[str, str]:
    people = Person.objects.scoped(Scope(settings.COMPANY_ID, frozenset()))
    return dict(people.filter(id__in=list(ids)).values_list("id", "display_name"))


def shown(
    principal_id: str,
    kind: str,
    names: dict[str, str],
    *,
    agent_role: str | None = None,
    on_behalf_of: str | None = None,
) -> dict[str, Any]:
    """The contract's ``Principal``. What is not known is left out, never null."""
    held: dict[str, Any] = {"id": principal_id, "kind": kind}
    name = "Kroker" if kind == "kroker" else names.get(principal_id)
    if name:
        held["display_name"] = name
    if kind == "agent_session" and agent_role and on_behalf_of:
        by = "project" if on_behalf_of.startswith("prj_") else "person"
        held["agent_session"] = {
            "role": agent_role,
            "on_behalf_of": {"type": by, "id": on_behalf_of},
        }
    return held
