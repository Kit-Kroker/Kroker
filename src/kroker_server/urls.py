"""Every route the service answers.

A route here is either an operation of ``api/control-plane`` (``/api/v1``) or ``api/ingest``
(``/ingest/v1``), or it is named in :data:`OUTSIDE_THE_CONTRACT`
(tests/kroker_server/test_skeleton.py holds this).
"""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.urls import path

from .probes import healthz, readyz

OUTSIDE_THE_CONTRACT = ("/healthz", "/readyz")

urlpatterns = [
    path("healthz", healthz),
    path("readyz", readyz),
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
