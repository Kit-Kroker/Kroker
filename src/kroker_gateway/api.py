"""The gateway's routes: thin controllers over the modules that read and write (027 T420)."""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, Any

import pydantic
from django.http import HttpResponse
from dmr import Controller, HeaderSpec, ResponseSpec, modify, validate
from dmr.components import Body, Headers, Path, Query
from dmr.endpoint import Endpoint
from dmr.exceptions import RequestSerializationError, ValidationError
from dmr.plugins.pydantic import PydanticSerializer
from dmr.renderers import FileRenderer

from kroker_api.data_plane.artifacts import Artifact, ArtifactList, Problem500InternalError
from kroker_api.data_plane.board import (
    BoardEventList,
    BoardStats,
    Claim,
    Problem409ClaimConflict,
    ProjectList,
    Task,
    TaskList,
    TaskPatch,
)
from kroker_api.data_plane.core import (
    Problem401Unauthenticated,
    Problem403NotAPerson,
    Problem404NotFound,
    Problem412StaleIfMatch,
    Problem422ValidationFailed,
)
from kroker_api.data_plane.secrets import (
    Problem403Forbidden,
    SecretMetadata,
    SecretWrite,
)

from . import artifacts, board, secrets
from .auth import GatewayAuth
from .http import problem

_UNAUTHENTICATED = ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED)
_NOT_FOUND = ResponseSpec(Problem404NotFound, status_code=HTTPStatus.NOT_FOUND)
_INTERNAL_ERROR = ResponseSpec(
    Problem500InternalError, status_code=HTTPStatus.INTERNAL_SERVER_ERROR
)
_NOT_A_PERSON = ResponseSpec(Problem403NotAPerson, status_code=HTTPStatus.FORBIDDEN)


class RunPath(pydantic.BaseModel):
    run_id: str


class TaskPath(RunPath):
    task_id: str


class IfMatch(pydantic.BaseModel):
    if_match: Annotated[str, pydantic.Field(alias="If-Match")]


class IdempotencyHeader(pydantic.BaseModel):
    key: Annotated[str, pydantic.Field(alias="Idempotency-Key")]


class BoardProjects(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    @modify(operation_id="board_listProjects", extra_responses=[_UNAUTHENTICATED])
    def get(self) -> ProjectList:
        return ProjectList.model_validate(board.list_projects(self.request.claims))


class Tasks(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    @modify(operation_id="board_listTasks", extra_responses=[_UNAUTHENTICATED, _NOT_FOUND])
    def get(self, parsed_path: Path[RunPath]) -> TaskList:
        return TaskList.model_validate(board.list_tasks(self.request.claims, parsed_path.run_id))


class OneTask(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    def handle_error(self, endpoint: Endpoint, controller: Any, exc: Exception) -> HttpResponse:
        # a write that names no tag is a stale one: the contract has no other answer for it
        request = controller.request
        unread = isinstance(exc, (ValidationError, RequestSerializationError))
        if unread and request.method == "PATCH" and "If-Match" not in request.headers:
            return problem(412, "stale_if_match", "If-Match is required.")
        return super().handle_error(endpoint, controller, exc)

    def _tagged(self, task: dict[str, Any]) -> HttpResponse:
        return self.to_response(
            Task.model_validate(task),
            status_code=HTTPStatus.OK,
            headers={"ETag": task["etag"]},
        )

    @validate(
        ResponseSpec(Task, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        _UNAUTHENTICATED,
        _NOT_FOUND,
        operation_id="board_getTask",
    )
    def get(self, parsed_path: Path[TaskPath]) -> HttpResponse:
        return self._tagged(
            board.get_task(self.request.claims, parsed_path.run_id, parsed_path.task_id)
        )

    @validate(
        ResponseSpec(Task, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        _UNAUTHENTICATED,
        _NOT_A_PERSON,
        _NOT_FOUND,
        ResponseSpec(Problem412StaleIfMatch, status_code=HTTPStatus.PRECONDITION_FAILED),
        ResponseSpec(Problem422ValidationFailed, status_code=HTTPStatus.UNPROCESSABLE_ENTITY),
        operation_id="board_updateTaskAsPerson",
    )
    def patch(
        self,
        parsed_path: Path[TaskPath],
        parsed_body: Body[TaskPatch],
        parsed_headers: Headers[IfMatch],
    ) -> HttpResponse:
        changes = parsed_body.model_dump(mode="json", exclude_unset=True, exclude_none=True)
        return self._tagged(
            board.update_task(
                self.request.claims,
                parsed_path.run_id,
                parsed_path.task_id,
                parsed_headers.if_match,
                changes,
            )
        )


class Events(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    @modify(operation_id="board_listEvents", extra_responses=[_UNAUTHENTICATED, _NOT_FOUND])
    def get(self, parsed_path: Path[RunPath]) -> BoardEventList:
        return BoardEventList.model_validate(
            board.list_events(self.request.claims, parsed_path.run_id)
        )


class Stats(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    @modify(operation_id="board_getStats", extra_responses=[_UNAUTHENTICATED, _NOT_FOUND])
    def get(self, parsed_path: Path[RunPath]) -> BoardStats:
        return BoardStats.model_validate(board.stats(self.request.claims, parsed_path.run_id))


class ClaimRoute(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    @modify(
        operation_id="board_claimTaskAsPerson",
        status_code=HTTPStatus.CREATED,
        extra_responses=[
            _UNAUTHENTICATED,
            _NOT_A_PERSON,
            _NOT_FOUND,
            ResponseSpec(Problem409ClaimConflict, status_code=HTTPStatus.CONFLICT),
        ],
    )
    def post(
        self, parsed_path: Path[TaskPath], parsed_headers: Headers[IdempotencyHeader]
    ) -> Claim:
        return Claim.model_validate(
            board.claim_task(
                self.request.claims,
                parsed_path.run_id,
                parsed_path.task_id,
                parsed_headers.key,
            )
        )


class SecretPath(pydantic.BaseModel):
    name: str


class SecretRoute(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    @modify(
        operation_id="secrets_setSecret",
        status_code=HTTPStatus.OK,
        extra_responses=[
            _UNAUTHENTICATED,
            ResponseSpec(Problem403Forbidden, status_code=HTTPStatus.FORBIDDEN),
            ResponseSpec(Problem422ValidationFailed, status_code=HTTPStatus.UNPROCESSABLE_ENTITY),
        ],
    )
    def put(self, parsed_path: Path[SecretPath], parsed_body: Body[SecretWrite]) -> SecretMetadata:
        held = secrets.set_secret(self.request.claims, parsed_path.name, parsed_body.value)
        return SecretMetadata.model_validate(held)


_INVALID = ResponseSpec(Problem422ValidationFailed, status_code=HTTPStatus.UNPROCESSABLE_ENTITY)


class ArtifactQuery(pydantic.BaseModel):
    project: str
    kind: str


class ArtifactPath(pydantic.BaseModel):
    artifact_id: str


class ArtifactsRoute(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    @modify(
        operation_id="artifacts_listArtifacts",
        extra_responses=[_UNAUTHENTICATED, _NOT_FOUND, _INVALID],
    )
    def get(self, parsed_query: Query[ArtifactQuery]) -> ArtifactList:
        held = artifacts.list_artifacts(
            self.request.claims, parsed_query.project, parsed_query.kind
        )
        return ArtifactList.model_validate(held)


class ArtifactRoute(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]

    # the 500 is declared and raised as a GatewayProblem, but dmr's response validation does not
    # know the problem media type for a 500 (only the 4xx set is excluded, settings.py), so under
    # a validating profile it would turn the declared 500 into a 422; validation stays off
    @modify(
        operation_id="artifacts_getArtifact",
        extra_responses=[_UNAUTHENTICATED, _NOT_FOUND, _INTERNAL_ERROR],
        validate_responses=False,
    )
    def get(self, parsed_path: Path[ArtifactPath]) -> Artifact:
        held = artifacts.artifact(self.request.claims, parsed_path.artifact_id)
        return Artifact.model_validate(held)


class ArtifactContentRoute(Controller[PydanticSerializer]):
    auth = [GatewayAuth()]
    renderers = [FileRenderer("text/markdown")]

    # the 500 is declared, but dmr cannot validate this route's answers: the FileRenderer body
    # has no schema to check (to_error raises NotImplementedError), so response validation is
    # off and the route's own handlers are the guarantee
    @validate(
        ResponseSpec(str, status_code=HTTPStatus.OK),
        _UNAUTHENTICATED,
        _NOT_FOUND,
        _INTERNAL_ERROR,
        operation_id="artifacts_getArtifactContent",
        validate_responses=False,
    )
    def get(self, parsed_path: Path[ArtifactPath]) -> HttpResponse:
        text = artifacts.content(self.request.claims, parsed_path.artifact_id)
        return HttpResponse(text, content_type="text/markdown; charset=utf-8")
