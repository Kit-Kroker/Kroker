"""Every route the service answers.

A route here is either an operation of ``api/data-plane`` (``/data/v1``) or it is named in
:data:`OUTSIDE_THE_CONTRACT` (tests/kroker_gateway/test_gateway_skeleton.py holds this).
"""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.urls import include, path
from dmr.routing import Router
from dmr.routing import path as route

from .api import (
    ArtifactContentRoute,
    ArtifactRoute,
    ArtifactsRoute,
    BoardProjects,
    ClaimRoute,
    Events,
    OneTask,
    SecretRoute,
    Stats,
    Tasks,
)
from .probes import healthz, readyz

OUTSIDE_THE_CONTRACT = ("/healthz", "/readyz")

# The data plane. What it does not serve yet is in tests/conformance/pending_operations.yaml.
data_router = Router(
    "data/v1/",
    [
        route("artifacts", ArtifactsRoute.as_view()),
        route("artifacts/<str:artifact_id>", ArtifactRoute.as_view()),
        route("artifacts/<str:artifact_id>/content", ArtifactContentRoute.as_view()),
        route("board/projects", BoardProjects.as_view()),
        route("secrets/<path:name>", SecretRoute.as_view()),
        route("runs/<str:run_id>/board/tasks", Tasks.as_view()),
        route("runs/<str:run_id>/board/tasks/<str:task_id>", OneTask.as_view()),
        route("runs/<str:run_id>/board/tasks/<str:task_id>/claim", ClaimRoute.as_view()),
        route("runs/<str:run_id>/board/events", Events.as_view()),
        route("runs/<str:run_id>/board/stats", Stats.as_view()),
    ],
)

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
