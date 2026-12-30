"""``GET /capabilities`` and ``GET /health/planes`` (027 T414).

``capabilities_uploadLicense`` has no route yet: the licence file's format is not specified.
"""

from __future__ import annotations

from http import HTTPStatus

from django.http import HttpResponse
from dmr import Controller, ResponseSpec, modify, validate
from dmr.plugins.pydantic import PydanticSerializer

from kroker_api.control_plane.capabilities import Capabilities, PlaneHealth
from kroker_api.control_plane.core import Problem401Unauthenticated

from ..identity.principals import SessionAuth
from . import services

_UNAUTHENTICATED = ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED)


class CapabilitiesRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @modify(operation_id="capabilities_getCapabilities", extra_responses=[_UNAUTHENTICATED])
    def get(self) -> Capabilities:
        return Capabilities.model_validate(services.capabilities(self.request.principal))


class PlaneHealthRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @validate(
        ResponseSpec(PlaneHealth, status_code=HTTPStatus.OK),
        _UNAUTHENTICATED,
        operation_id="capabilities_getPlaneHealth",
    )
    def get(self) -> HttpResponse:
        held = services.plane_health(self.request.principal)
        PlaneHealth.model_validate(held)
        # the dict itself is sent: the model would write the control card a null heartbeat time
        return self.to_response(held, status_code=HTTPStatus.OK)
