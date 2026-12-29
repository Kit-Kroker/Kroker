"""Every route the service answers.

A route here is either an operation of ``api/data-plane`` (``/data/v1``) or it is named in
:data:`OUTSIDE_THE_CONTRACT` (tests/kroker_gateway/test_gateway_skeleton.py holds this).
"""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.urls import include, path
from dmr.routing import Router

from .probes import healthz, readyz

OUTSIDE_THE_CONTRACT = ("/healthz", "/readyz")

# The data plane. No controller yet (see tests/conformance/pending_operations.yaml).
data_router = Router("data/v1/", [])

urlpatterns = [
    path("healthz", healthz),
    path("readyz", readyz),
    path(data_router.prefix, include(data_router.urls)),
]


def _empty(status: int) -> HttpResponse:
    return HttpResponse(status=status)


def handler400(request: HttpRequest, exception: Exception) -> HttpResponse:
    return _empty(400)


def handler403(request: HttpRequest, exception: Exception) -> HttpResponse:
    return _empty(403)


def handler404(request: HttpRequest, exception: Exception) -> HttpResponse:
    return _empty(404)


def handler500(request: HttpRequest) -> HttpResponse:
    return _empty(500)
