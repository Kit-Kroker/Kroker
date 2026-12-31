"""Every route the service answers.

A route here is either an operation of ``api/control-plane`` (``/api/v1``) or ``api/ingest``
(``/ingest/v1``), or it is named in :data:`OUTSIDE_THE_CONTRACT`
(tests/kroker_server/test_skeleton.py holds this).
"""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.urls import include, path
from dmr.routing import Router
from dmr.routing import path as route

from .apps.audit.api import AuditLog
from .apps.capabilities.api import CapabilitiesRoute, PlaneHealthRoute
from .apps.identity.api import (
    BootstrapOwnerRoute,
    Callback,
    GatewayTokenRoute,
    Login,
    Logout,
    MeRoute,
    PatRoute,
    PatsRoute,
    PreferencesRoute,
)
from .apps.ingest.api import (
    AgentAccessRoute,
    AgentSessionRoute,
    AuditRoute,
    BrainSpacesRoute,
    HeartbeatRoute,
    HintsRoute,
    JwksRoute,
    ProjectRefsRoute,
    QuotasRoute,
    RunAsRoute,
    SecretRefRoute,
)
from .apps.projects.api import (
    CompanyRoute,
    DecidersRoute,
    MemberRoute,
    MembersRoute,
    PeopleRoute,
    ProjectRoute,
    ProjectsRoute,
)
from .probes import healthz, readyz

OUTSIDE_THE_CONTRACT = ("/healthz", "/readyz")

# The two planes this service answers. The rows that port and build the operations add them here,
# and take them off tests/conformance/pending_operations.yaml.
control_router = Router(
    "api/v1/",
    [
        route("bootstrap/owner", BootstrapOwnerRoute.as_view()),
        route("auth/login", Login.as_view()),
        route("auth/callback", Callback.as_view()),
        route("auth/logout", Logout.as_view()),
        route("audit", AuditLog.as_view()),
        route("capabilities", CapabilitiesRoute.as_view()),
        route("health/planes", PlaneHealthRoute.as_view()),
        route("gateway-tokens", GatewayTokenRoute.as_view()),
        route("me", MeRoute.as_view()),
        route("me/pats", PatsRoute.as_view()),
        route("me/pats/<str:pat_id>", PatRoute.as_view()),
        route("me/preferences", PreferencesRoute.as_view()),
        route("company", CompanyRoute.as_view()),
        route("people", PeopleRoute.as_view()),
        route("projects", ProjectsRoute.as_view()),
        route("projects/<str:project_id>", ProjectRoute.as_view()),
        route("projects/<str:project_id>/deciders", DecidersRoute.as_view()),
        route("projects/<str:project_id>/members", MembersRoute.as_view()),
        route("projects/<str:project_id>/members/<str:member_id>", MemberRoute.as_view()),
    ],
)
ingest_router = Router(
    "ingest/v1/",
    [
        route("events", HintsRoute.as_view()),
        route("heartbeat", HeartbeatRoute.as_view()),
        route("audit", AuditRoute.as_view()),
        route("projects/<str:project_id>/agent-access", AgentAccessRoute.as_view()),
        route("automations/<str:automation_id>/run-as", RunAsRoute.as_view()),
        route("agent-sessions/<str:session_id>", AgentSessionRoute.as_view()),
        route("projects/<str:project_id>/brain-spaces", BrainSpacesRoute.as_view()),
        route("projects/<str:project_id>/quotas", QuotasRoute.as_view()),
        route("jwks", JwksRoute.as_view()),
        # the reference holds slashes, sent encoded and decoded before routing
        route("secret-refs/<path:ref>", SecretRefRoute.as_view()),
        route("projects", ProjectRefsRoute.as_view()),
    ],
)

urlpatterns = [
    path("healthz", healthz),
    path("readyz", readyz),
    path(control_router.prefix, include(control_router.urls)),
    path(ingest_router.prefix, include(ingest_router.urls)),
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
