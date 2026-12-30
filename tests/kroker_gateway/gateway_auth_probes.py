"""027 T411 chaos: GatewayAuth on a dmr controller, run in a child on the gateway settings.

test_auth_chaos.py mints the tokens, starts the key-set server and passes the tokens in T411_TOKENS.
Each request records its status, content type and body; the runner prints RESULTS as the child's
last line. Django reads its settings once per process, so the child owns the gateway settings.
A request that raises is recorded for itself, so one broken path fails only the rows that read it.
"""

from __future__ import annotations

import json
import os
from typing import Any

from django.urls import include
from django.urls import path as django_path
from dmr import Controller
from dmr.plugins.pydantic import PydanticSerializer
from dmr.routing import Router, path

from kroker_gateway.auth import GatewayAuth  # a missing module fails the child: every row shows it

RESULTS: dict[str, Any] = {}


class Guarded(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    def get(self) -> dict[str, str]:
        return {"principal": self.request.claims.principal_id}


router = Router("gw/", [path("guarded", Guarded.as_view())])
urlpatterns = [django_path(router.prefix, include(router.urls))]


def _emit() -> None:
    print(json.dumps(RESULTS, sort_keys=True, default=str))


def _setup() -> None:
    import django

    django.setup()


def run() -> None:
    from django.test import Client, override_settings

    tokens = json.loads(os.environ["T411_TOKENS"])
    cases = {
        "valid": {"HTTP_AUTHORIZATION": f"Bearer {tokens['valid']}"},
        "none_header": {},
        "cookie_only": {"HTTP_COOKIE": f"kroker_session={tokens['session']}"},
        "pat": {"HTTP_AUTHORIZATION": "Bearer kpat_" + "a" * 40},
        "basic": {"HTTP_AUTHORIZATION": f"Basic {tokens['basic']}"},
        "forged_none": {"HTTP_AUTHORIZATION": f"Bearer {tokens['alg_none']}"},
        "expired": {"HTTP_AUTHORIZATION": f"Bearer {tokens['expired']}"},
    }
    client = Client(raise_request_exception=False, HTTP_HOST="localhost")
    with override_settings(ROOT_URLCONF="gateway_auth_probes"):
        for name, extra in cases.items():
            try:
                reply = client.get("/gw/guarded", **extra)
                RESULTS[name] = {
                    "status": reply.status_code,
                    "type": reply.get("Content-Type", ""),
                    "text": reply.content.decode("utf-8", "replace"),
                }
            except Exception as error:  # recorded for this row alone
                RESULTS[name] = {"raised": type(error).__name__, "text": str(error)[:300]}
