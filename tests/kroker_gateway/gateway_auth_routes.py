"""027 T411: the URLconf the GatewayAuth rows are proven through: one real dmr controller.
test_auth.py's child interpreter points ROOT_URLCONF here, so the 401s come out of dmr's own
dispatch and the claims come out of GatewayAuth, not out of a hand-built call. The controller
echoes the principal the claims carry, which is all the rows need."""

from __future__ import annotations

from django.urls import include
from django.urls import path as django_path
from dmr import Controller
from dmr.plugins.pydantic import PydanticSerializer
from dmr.routing import Router, path

from kroker_gateway.auth import GatewayAuth


class Who(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    def get(self) -> dict[str, str]:
        return {"principal": self.request.claims.principal_id}


router = Router("gateway/", [path("who", Who.as_view())])
urlpatterns = [django_path(router.prefix, include(router.urls))]
