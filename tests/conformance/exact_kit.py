"""027 T427: the dmr controllers the emitted-exact rows run through, in a test URLconf.

Each route has a contract operation that the code declares in full: `identity_logoutSession`
(no path parameter, a session cookie) and `work_releaseTask` (two path parameters and a body). The
logout route also has variants that break one thing the contract pins, so that diff_emitted.py's
refusals are each proven: a status the code drops, a status it adds, a DTO bound to the wrong
status, and an operationId the contract does not have.

The routes take the plane's prefix (`api/v1/`), like the service's own router, so the diff strips
the same prefix it strips for the service.
"""

from __future__ import annotations

from http import HTTPStatus

import pydantic
from dmr import Body, Controller, ResponseSpec, modify
from dmr.components import Path
from dmr.plugins.pydantic import PydanticSerializer
from dmr.routing import Router, path

from kroker_api.control_plane.core import (
    Problem401Unauthenticated,
    Problem401Unauthenticated2,
    Problem403CsrfRejected,
    Problem404NotFound2,
    Problem422ValidationFailed2,
    Problem503EngineUnavailable,
)
from kroker_api.control_plane.identity import Problem400ValidationFailed
from kroker_api.control_plane.work import (
    Problem403ActionForbidden,
    Problem409ReleaseConflict,
    TaskFencing,
    TaskLock,
)

LOGOUT_ID = "identity_logoutSession"
RELEASE_ID = "work_releaseTask"
VARIANTS = ("exact", "missing-403", "extra-400", "wrong-dto", "unknown-operation")
ROUTES = ("logout", "release")


class ReleasePath(pydantic.BaseModel):
    run_id: str
    task_id: str


class _Base(Controller[PydanticSerializer]):
    """The base of every route's controller: the generated serializer, nothing else."""


def _logout(variant: str) -> type[Controller]:
    """The logout controller as the variant declares it. `exact` is the contract's own statuses:
    204, 401 Problem401Unauthenticated, 403 Problem403CsrfRejected."""
    unauthenticated = (
        Problem403CsrfRejected if variant == "wrong-dto" else Problem401Unauthenticated
    )
    responses = [
        ResponseSpec(
            unauthenticated,
            status_code=HTTPStatus.UNAUTHORIZED,
            description="Unauthenticated - no valid session cookie (FR-ID-004).",
        ),
    ]
    if variant != "missing-403":
        responses.append(
            ResponseSpec(
                Problem403CsrfRejected,
                status_code=HTTPStatus.FORBIDDEN,
                description="Forbidden - the write carried no valid X-CSRF-Token.",
            )
        )
    if variant == "extra-400":
        responses.append(
            ResponseSpec(
                Problem400ValidationFailed,
                status_code=HTTPStatus.BAD_REQUEST,
                description="Bad request - not part of the contract.",
            )
        )
    operation_id = "identity_logoutSessionAgain" if variant == "unknown-operation" else LOGOUT_ID

    @modify(
        operation_id=operation_id,
        summary="End the session — the cookie is dropped and the session is refused from now on",
        tags=["identity"],
        status_code=HTTPStatus.NO_CONTENT,
        security=[{"sessionCookie": []}],
        extra_responses=responses,
    )
    def post(self) -> None:
        return None

    return type("LogoutSession", (_Base,), {"post": post})


class ReleaseTask(_Base):
    """`work_releaseTask`: two path parameters, a body, and the contract's seven statuses."""

    @modify(
        operation_id=RELEASE_ID,
        summary="Release a pulled task - it returns to the agent (FR-RUN-021; AS-RUN-07)",
        tags=["work"],
        status_code=HTTPStatus.OK,
        security=[{"sessionCookie": []}, {"patBearer": []}],
        extra_responses=[
            ResponseSpec(
                Problem401Unauthenticated2,
                status_code=HTTPStatus.UNAUTHORIZED,
                description="Unauthenticated - no valid session cookie or token.",
            ),
            ResponseSpec(
                Problem403ActionForbidden,
                status_code=HTTPStatus.FORBIDDEN,
                description="Forbidden - an agent principal (not_a_person).",
            ),
            ResponseSpec(
                Problem404NotFound2,
                status_code=HTTPStatus.NOT_FOUND,
                description="Not found - an unknown run, or a task the run does not hold.",
            ),
            ResponseSpec(
                Problem409ReleaseConflict,
                status_code=HTTPStatus.CONFLICT,
                description="Conflict - no lock of the caller's holding.",
            ),
            ResponseSpec(
                Problem422ValidationFailed2,
                status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
                description="Unprocessable - a run id or a task id outside the allowed set.",
            ),
            ResponseSpec(
                Problem503EngineUnavailable,
                status_code=HTTPStatus.SERVICE_UNAVAILABLE,
                description=(
                    "Service unavailable - the workflow engine could not be reached "
                    "(engine_unavailable)."
                ),
            ),
        ],
    )
    def post(self, parsed_path: Path[ReleasePath], parsed_body: Body[TaskFencing]) -> TaskLock:
        raise NotImplementedError


def build(route: str, variant: str) -> Router:
    """The router a row emits: one route, under the plane's `api/v1/` prefix."""
    if route == "logout":
        return Router("api/v1/", [path("auth/logout", _logout(variant).as_view())])
    if route == "release":
        return Router(
            "api/v1/",
            [path("runs/<str:run_id>/tasks/<str:task_id>/release", ReleaseTask.as_view())],
        )
    raise ValueError(f"no such route: {route}")
