"""The sign-in routes (027 T407): thin controllers over :mod:`.services`.

``identity_bootstrapOwner`` has no route yet: it waits on CR-P3-04.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

import pydantic
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.utils.encoding import iri_to_uri
from dmr import Controller, ResponseSpec, validate
from dmr.components import Query
from dmr.endpoint import Endpoint
from dmr.exceptions import RequestSerializationError, ValidationError
from dmr.plugins.pydantic import PydanticSerializer

from kroker_api.control_plane.core import Problem401Unauthenticated, Problem403CsrfRejected
from kroker_api.control_plane.identity import (
    Problem400ValidationFailed,
    Problem403ProviderRefused,
)

from ...http.guard import Principal, authorize
from ...http.problems import ApiProblem, problem_response
from . import services


class LoginQuery(pydantic.BaseModel):
    return_to: str | None = None


class CallbackQuery(pydantic.BaseModel):
    code: str
    state: str


def _redirect(location: str) -> HttpResponse:
    response = HttpResponse(status=HTTPStatus.FOUND)
    response["Location"] = iri_to_uri(location)  # a header is ASCII
    return response


def _provider_refused() -> ApiProblem:
    return ApiProblem(403, "provider_refused", "The identity provider refused the sign-in.")


class _SignInController(Controller[PydanticSerializer]):
    """These operations answer a query they cannot read with 400, not the service's 422."""

    def handle_error(self, endpoint: Endpoint, controller: Any, exc: Exception) -> HttpResponse:
        if not isinstance(exc, (ValidationError, RequestSerializationError)):
            return super().handle_error(endpoint, controller, exc)
        return problem_response(self._unreadable(controller.request))

    def _unreadable(self, request: HttpRequest) -> ApiProblem:
        return ApiProblem(400, "validation_failed", "The request is not valid.")


class Login(_SignInController):
    @validate(
        ResponseSpec(None, status_code=HTTPStatus.FOUND),
        ResponseSpec(Problem400ValidationFailed, status_code=HTTPStatus.BAD_REQUEST),
        operation_id="identity_startLogin",
        validate_responses=False,
    )
    def get(self, parsed_query: Query[LoginQuery]) -> HttpResponse:
        if settings.DEV_PERSON:
            signed_in = services.dev_sign_in(parsed_query.return_to)
            response = _redirect(signed_in.return_to)
            services.set_cookies(response, signed_in)
            return response
        started = services.start_sign_in(parsed_query.return_to)
        response = _redirect(started.location)
        services.set_login_cookie(response, started.login_state)
        return response


class Callback(_SignInController):
    def _unreadable(self, request: HttpRequest) -> ApiProblem:
        if "error" in request.GET:  # a provider that refuses sends no code
            return _provider_refused()
        return super()._unreadable(request)

    @validate(
        ResponseSpec(None, status_code=HTTPStatus.FOUND),
        ResponseSpec(Problem400ValidationFailed, status_code=HTTPStatus.BAD_REQUEST),
        ResponseSpec(Problem403ProviderRefused, status_code=HTTPStatus.FORBIDDEN),
        operation_id="identity_completeLogin",
        validate_responses=False,
    )
    def get(self, parsed_query: Query[CallbackQuery]) -> HttpResponse:
        if "error" in self.request.GET:  # refused, whatever else it carries
            raise _provider_refused()
        signed_in = services.complete_sign_in(
            parsed_query.code,
            parsed_query.state,
            self.request.COOKIES.get(services.LOGIN_COOKIE),
        )
        response = _redirect(signed_in.return_to)
        services.set_cookies(response, signed_in)
        services.clear_login_cookie(response)
        return response


class Logout(Controller[PydanticSerializer]):
    @validate(
        ResponseSpec(None, status_code=HTTPStatus.NO_CONTENT),
        ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED),
        ResponseSpec(Problem403CsrfRejected, status_code=HTTPStatus.FORBIDDEN),
        operation_id="identity_logoutSession",
        validate_responses=False,
    )
    def post(self) -> HttpResponse:
        person = services.require_session(self.request)
        authorize(Principal("person", person), "identity_logoutSession")
        services.logout(self.request)
        response = HttpResponse(status=HTTPStatus.NO_CONTENT)
        services.clear_cookies(response)
        return response
