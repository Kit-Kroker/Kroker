"""027 T406: the URLconf the handler rows are proven through: real dmr controllers.

One route per case the contract names: a clean answer (the control), a query that does not parse, a
body that does not validate, an endpoint raising dmr's NotAuthenticatedError, one raising an
ApiProblem, and one raising an exception the handler does not own. The ApiProblem is imported inside
its endpoint, so a missing module fails that route's row with its reason, and no other.

The probe (http_probes.handler) replaces the project's URLconf with this module for its checks, so
the errors come out of dmr's own dispatch and not out of a hand-built call.
"""

from __future__ import annotations

import importlib

import pydantic
from django.urls import include
from django.urls import path as django_path
from dmr import Body, Controller
from dmr.components import Query
from dmr.exceptions import NotAuthenticatedError
from dmr.plugins.pydantic import PydanticSerializer
from dmr.routing import Router, path


class LimitQuery(pydantic.BaseModel):
    limit: int


class CountBody(pydantic.BaseModel):
    count: int


class Ok(Controller[PydanticSerializer]):
    def get(self) -> dict[str, bool]:
        return {"ok": True}


class QueryRoute(Controller[PydanticSerializer]):
    def get(self, parsed_query: Query[LimitQuery]) -> dict[str, int]:
        return {"limit": parsed_query.limit}


class BodyRoute(Controller[PydanticSerializer]):
    def post(self, parsed_body: Body[CountBody]) -> dict[str, int]:
        return {"count": parsed_body.count}


class Unauthenticated(Controller[PydanticSerializer]):
    def get(self) -> dict[str, bool]:
        raise NotAuthenticatedError()


class ProblemRoute(Controller[PydanticSerializer]):
    def get(self) -> dict[str, bool]:
        problems = importlib.import_module("kroker_server.http.problems")
        raise problems.ApiProblem(409, "idempotency_mismatch", "the key was used with another body")


class Crash(Controller[PydanticSerializer]):
    def get(self) -> dict[str, bool]:
        raise RuntimeError("the endpoint broke")


router = Router(
    "http/",
    [
        path("ok", Ok.as_view()),
        path("query", QueryRoute.as_view()),
        path("body", BodyRoute.as_view()),
        path("unauthenticated", Unauthenticated.as_view()),
        path("problem", ProblemRoute.as_view()),
        path("crash", Crash.as_view()),
    ],
)

urlpatterns = [django_path(router.prefix, include(router.urls))]
