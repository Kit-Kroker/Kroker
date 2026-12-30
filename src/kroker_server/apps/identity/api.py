"""The sign-in routes (027 T407): thin controllers over :mod:`.services`.

``identity_bootstrapOwner`` has no route yet: it waits on CR-P3-04.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, Any

import pydantic
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.utils.encoding import iri_to_uri
from dmr import Controller, HeaderSpec, ResponseSpec, modify, validate
from dmr.components import Body, Headers, Query
from dmr.endpoint import Endpoint
from dmr.exceptions import RequestSerializationError, ValidationError
from dmr.plugins.pydantic import PydanticSerializer

from kroker_api.control_plane.core import (
    Problem401Unauthenticated,
    Problem403CsrfRejected,
    Problem403Forbidden,
    Problem412StaleIfMatch,
)
from kroker_api.control_plane.identity import (
    GatewayToken,
    GatewayTokenRequest,
    Me,
    Preferences,
    PreferencesPatch,
    Problem400ValidationFailed,
    Problem403ProviderRefused,
)

from ...http.guard import Principal, authorize
from ...http.problems import ApiProblem, problem_response
from . import gateway_tokens, preferences, services
from .principals import SessionAuth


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


class MeRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @validate(
        ResponseSpec(Me, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED),
        operation_id="identity_getMe",
    )
    def get(self) -> HttpResponse:
        authorize(self.request.principal, "identity_getMe")
        held = preferences.me(self.request.principal.id)
        return self.to_response(
            Me.model_validate(held), headers={"ETag": preferences.tag_of(held["preferences"])}
        )


class IfMatch(pydantic.BaseModel):
    if_match: Annotated[str, pydantic.Field(alias="If-Match")]


class PreferencesRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    def handle_error(self, endpoint: Endpoint, controller: Any, exc: Exception) -> HttpResponse:
        # a write that names no tag is a stale one: the contract has no other answer for it
        missing = "If-Match" not in controller.request.headers
        if missing and isinstance(exc, (ValidationError, RequestSerializationError)):
            stale = ApiProblem(412, "stale_if_match", "If-Match is required.")
            return problem_response(stale)
        return super().handle_error(endpoint, controller, exc)

    @modify(
        operation_id="identity_updatePreferences",
        status_code=HTTPStatus.OK,
        extra_responses=[
            ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED),
            ResponseSpec(Problem403CsrfRejected, status_code=HTTPStatus.FORBIDDEN),
            ResponseSpec(Problem412StaleIfMatch, status_code=HTTPStatus.PRECONDITION_FAILED),
        ],
    )
    def patch(
        self, parsed_body: Body[PreferencesPatch], parsed_headers: Headers[IfMatch]
    ) -> Preferences:
        authorize(self.request.principal, "identity_updatePreferences")
        changes = parsed_body.model_dump(mode="json", exclude_unset=True, exclude_none=True)
        return Preferences.model_validate(
            preferences.update(self.request.principal, parsed_headers.if_match, changes)
        )


class GatewayTokenRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @modify(
        operation_id="identity_mintGatewayToken",
        status_code=HTTPStatus.OK,
        extra_responses=[
            ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED),
            ResponseSpec(Problem403Forbidden, status_code=HTTPStatus.FORBIDDEN),
        ],
    )
    def post(self, parsed_body: Body[GatewayTokenRequest | None] = None) -> GatewayToken:
        wanted = None if parsed_body is None else parsed_body.project_ids
        projects = None if wanted is None else [str(getattr(p, "root", p)) for p in wanted]
        return GatewayToken.model_validate(gateway_tokens.mint(self.request.principal, projects))
