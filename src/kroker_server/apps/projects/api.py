"""The company, project, people and member routes (027 T412): thin controllers."""

from __future__ import annotations

import json
from http import HTTPStatus
from typing import Annotated, Any

import pydantic
from django.http import HttpResponse
from dmr import Controller, HeaderSpec, ResponseSpec, modify, validate
from dmr.components import Body, Headers, Path, Query
from dmr.endpoint import Endpoint
from dmr.exceptions import RequestSerializationError, ValidationError
from dmr.plugins.pydantic import PydanticSerializer

from kroker_api.control_plane.core import (
    Problem401Unauthenticated,
    Problem403CsrfRejected2,
    Problem403Forbidden2,
    Problem403PersonOnly2,
    Problem404NotFound,
    Problem409CardAlreadyConfirmed,
    Problem409IdempotencyMismatch,
    Problem412StaleIfMatch,
    Problem422ValidationFailed,
)
from kroker_api.control_plane.projects import (
    Company,
    CompanyPatch,
    Deciders,
    DecidersPatch,
    Invite,
    InviteRequest,
    Member,
    MemberList,
    MemberRolePatch,
    PersonList,
    Problem409InviteConflict,
    Project,
    ProjectCreateRequest,
    ProjectList,
    ProjectPatch,
)

from ...http.problems import ApiProblem, problem_response
from ..identity.principals import SessionAuth
from . import deciders, services

_UNAUTHENTICATED = ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED)
_NOT_FOUND = ResponseSpec(Problem404NotFound, status_code=HTTPStatus.NOT_FOUND)


class PageQuery(pydantic.BaseModel):
    cursor: str | None = None
    limit: Annotated[int | None, pydantic.Field(ge=1)] = None


class ProjectPath(pydantic.BaseModel):
    project_id: Annotated[str, pydantic.Field(pattern="^prj_")]


class MemberPath(ProjectPath):
    member_id: Annotated[str, pydantic.Field(pattern="^mbr_")]


class IfMatch(pydantic.BaseModel):
    if_match: Annotated[str, pydantic.Field(alias="If-Match")]


class IdempotencyHeader(pydantic.BaseModel):
    key: Annotated[str, pydantic.Field(alias="Idempotency-Key")]


class CompanyRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    def handle_error(self, endpoint: Endpoint, controller: Any, exc: Exception) -> HttpResponse:
        # a write that names no tag is a stale one: the contract has no other answer for it
        request = controller.request
        unread = isinstance(exc, (ValidationError, RequestSerializationError))
        if unread and request.method == "PATCH" and "If-Match" not in request.headers:
            return problem_response(ApiProblem(412, "stale_if_match", "If-Match is required."))
        return super().handle_error(endpoint, controller, exc)

    def _tagged(self, held: dict[str, Any]) -> HttpResponse:
        return self.to_response(
            Company.model_validate(held),
            status_code=HTTPStatus.OK,
            headers={"ETag": services.tag_of(held)},
        )

    @validate(
        ResponseSpec(Company, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        _UNAUTHENTICATED,
        operation_id="projects_getCompany",
    )
    def get(self) -> HttpResponse:
        return self._tagged(services.company(self.request.principal))

    @validate(
        ResponseSpec(Company, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        _UNAUTHENTICATED,
        ResponseSpec(Problem403Forbidden2, status_code=HTTPStatus.FORBIDDEN),
        ResponseSpec(Problem412StaleIfMatch, status_code=HTTPStatus.PRECONDITION_FAILED),
        operation_id="projects_updateCompany",
    )
    def patch(
        self, parsed_body: Body[CompanyPatch], parsed_headers: Headers[IfMatch]
    ) -> HttpResponse:
        changes = parsed_body.model_dump(mode="json", exclude_unset=True)
        return self._tagged(
            services.update_company(self.request.principal, parsed_headers.if_match, changes)
        )


class PeopleRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @modify(operation_id="projects_listPeople", extra_responses=[_UNAUTHENTICATED])
    def get(self, parsed_query: Query[PageQuery]) -> PersonList:
        held = services.list_people(
            self.request.principal, cursor=parsed_query.cursor, limit=parsed_query.limit
        )
        return PersonList.model_validate(held)


def _as_written(body: bytes) -> None:
    """The settings as the caller wrote them: the model turns ``"9"`` and ``true`` into numbers,
    and drops a key it does not know."""
    settings = json.loads(body).get("settings")
    if not isinstance(settings, dict):
        return
    declared = set(services.DEFAULT_SETTINGS)
    unfit = any(type(value) is not int for key, value in settings.items() if key in declared)
    if unfit or any("\x00" in key for key in settings):
        raise ApiProblem(422, "validation_failed", "A setting is a whole number.")


class ProjectsRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @modify(operation_id="projects_listProjects", extra_responses=[_UNAUTHENTICATED])
    def get(self, parsed_query: Query[PageQuery]) -> ProjectList:
        held = services.list_projects(
            self.request.principal, cursor=parsed_query.cursor, limit=parsed_query.limit
        )
        return ProjectList.model_validate(held)

    @modify(
        operation_id="projects_createProject",
        status_code=HTTPStatus.CREATED,
        extra_responses=[
            _UNAUTHENTICATED,
            ResponseSpec(Problem403Forbidden2, status_code=HTTPStatus.FORBIDDEN),
            ResponseSpec(Problem409IdempotencyMismatch, status_code=HTTPStatus.CONFLICT),
            ResponseSpec(Problem422ValidationFailed, status_code=HTTPStatus.UNPROCESSABLE_ENTITY),
        ],
    )
    def post(
        self, parsed_body: Body[ProjectCreateRequest], parsed_headers: Headers[IdempotencyHeader]
    ) -> Project:
        _as_written(self.request.body)
        held = services.create_project(
            self.request.principal,
            values=parsed_body.model_dump(mode="json", exclude_unset=True),
            key=parsed_headers.key,
        )
        return Project.model_validate(held)


class ProjectRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @validate(
        ResponseSpec(Project, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        _UNAUTHENTICATED,
        _NOT_FOUND,
        operation_id="projects_getProject",
    )
    def get(self, parsed_path: Path[ProjectPath]) -> HttpResponse:
        held = services.get_project(self.request.principal, parsed_path.project_id)
        return self.to_response(
            Project.model_validate(held),
            status_code=HTTPStatus.OK,
            headers={"ETag": services.tag_of(held)},
        )

    def handle_error(self, endpoint: Endpoint, controller: Any, exc: Exception) -> HttpResponse:
        # a write that names no tag is a stale one
        request = controller.request
        unread = isinstance(exc, (ValidationError, RequestSerializationError))
        if unread and request.method == "PATCH" and "If-Match" not in request.headers:
            return problem_response(ApiProblem(412, "stale_if_match", "If-Match is required."))
        return super().handle_error(endpoint, controller, exc)

    @validate(
        ResponseSpec(Project, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        _UNAUTHENTICATED,
        ResponseSpec(Problem403CsrfRejected2, status_code=HTTPStatus.FORBIDDEN),
        _NOT_FOUND,
        ResponseSpec(Problem412StaleIfMatch, status_code=HTTPStatus.PRECONDITION_FAILED),
        ResponseSpec(Problem422ValidationFailed, status_code=HTTPStatus.UNPROCESSABLE_ENTITY),
        operation_id="projects_updateProject",
    )
    def patch(
        self,
        parsed_path: Path[ProjectPath],
        parsed_body: Body[ProjectPatch],
        parsed_headers: Headers[IfMatch],
    ) -> HttpResponse:
        _as_written(self.request.body)
        held = services.update_project(
            self.request.principal,
            parsed_path.project_id,
            parsed_headers.if_match,
            parsed_body.model_dump(mode="json", exclude_unset=True),
        )
        return self.to_response(
            Project.model_validate(held),
            status_code=HTTPStatus.OK,
            headers={"ETag": services.tag_of(held)},
        )


class MembersRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @modify(operation_id="projects_listMembers", extra_responses=[_UNAUTHENTICATED, _NOT_FOUND])
    def get(self, parsed_path: Path[ProjectPath], parsed_query: Query[PageQuery]) -> MemberList:
        held = services.list_members(
            self.request.principal,
            parsed_path.project_id,
            cursor=parsed_query.cursor,
            limit=parsed_query.limit,
        )
        return MemberList.model_validate(held)

    @modify(
        operation_id="projects_inviteMember",
        status_code=HTTPStatus.CREATED,
        extra_responses=[
            _UNAUTHENTICATED,
            ResponseSpec(Problem403PersonOnly2, status_code=HTTPStatus.FORBIDDEN),
            ResponseSpec(Problem409InviteConflict, status_code=HTTPStatus.CONFLICT),
            ResponseSpec(Problem422ValidationFailed, status_code=HTTPStatus.UNPROCESSABLE_ENTITY),
        ],
    )
    def post(
        self,
        parsed_path: Path[ProjectPath],
        parsed_body: Body[InviteRequest],
        parsed_headers: Headers[IdempotencyHeader],
    ) -> Invite:
        body = parsed_body.model_dump(mode="json")
        held = services.invite_member(
            self.request.principal,
            parsed_path.project_id,
            email=body["email"],
            role=body["role"],
            key=parsed_headers.key,
        )
        return Invite.model_validate(held)


class MemberRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    def handle_error(self, endpoint: Endpoint, controller: Any, exc: Exception) -> HttpResponse:
        # a write that names no tag is a stale one
        request = controller.request
        unread = isinstance(exc, (ValidationError, RequestSerializationError))
        if unread and request.method == "PATCH" and "If-Match" not in request.headers:
            return problem_response(ApiProblem(412, "stale_if_match", "If-Match is required."))
        return super().handle_error(endpoint, controller, exc)

    @validate(
        ResponseSpec(Member, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        _UNAUTHENTICATED,
        ResponseSpec(Problem403PersonOnly2, status_code=HTTPStatus.FORBIDDEN),
        _NOT_FOUND,
        ResponseSpec(Problem412StaleIfMatch, status_code=HTTPStatus.PRECONDITION_FAILED),
        operation_id="projects_changeMemberRole",
    )
    def patch(
        self,
        parsed_path: Path[MemberPath],
        parsed_body: Body[MemberRolePatch],
        parsed_headers: Headers[IfMatch],
    ) -> HttpResponse:
        held = services.change_member_role(
            self.request.principal,
            parsed_path.project_id,
            parsed_path.member_id,
            parsed_headers.if_match,
            parsed_body.role.value,
        )
        return self.to_response(
            Member.model_validate(held),
            status_code=HTTPStatus.OK,
            headers={"ETag": held["etag"]},
        )

    @validate(
        ResponseSpec(None, status_code=HTTPStatus.NO_CONTENT),
        _UNAUTHENTICATED,
        ResponseSpec(Problem403PersonOnly2, status_code=HTTPStatus.FORBIDDEN),
        _NOT_FOUND,
        ResponseSpec(Problem409CardAlreadyConfirmed, status_code=HTTPStatus.CONFLICT),
        operation_id="projects_removeMember",
        validate_responses=False,
    )
    def delete(self, parsed_path: Path[MemberPath]) -> HttpResponse:
        services.remove_member(
            self.request.principal, parsed_path.project_id, parsed_path.member_id
        )
        return HttpResponse(status=HTTPStatus.NO_CONTENT)


class DecidersRoute(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    def handle_error(self, endpoint: Endpoint, controller: Any, exc: Exception) -> HttpResponse:
        # a write that names no tag is a stale one
        request = controller.request
        unread = isinstance(exc, (ValidationError, RequestSerializationError))
        if unread and request.method == "PUT" and "If-Match" not in request.headers:
            return problem_response(ApiProblem(412, "stale_if_match", "If-Match is required."))
        return super().handle_error(endpoint, controller, exc)

    @validate(
        ResponseSpec(Deciders, status_code=HTTPStatus.OK, headers={"ETag": HeaderSpec()}),
        _UNAUTHENTICATED,
        _NOT_FOUND,
        operation_id="projects_getDeciders",
    )
    def get(self, parsed_path: Path[ProjectPath]) -> HttpResponse:
        held = deciders.read(self.request.principal, parsed_path.project_id)
        return self.to_response(
            Deciders.model_validate(held),
            status_code=HTTPStatus.OK,
            headers={"ETag": deciders.tag_of(held)},
        )

    @modify(
        operation_id="projects_updateDeciders",
        status_code=HTTPStatus.OK,
        extra_responses=[
            _UNAUTHENTICATED,
            ResponseSpec(Problem403PersonOnly2, status_code=HTTPStatus.FORBIDDEN),
            _NOT_FOUND,
            ResponseSpec(Problem412StaleIfMatch, status_code=HTTPStatus.PRECONDITION_FAILED),
            ResponseSpec(Problem422ValidationFailed, status_code=HTTPStatus.UNPROCESSABLE_ENTITY),
        ],
    )
    def put(
        self,
        parsed_path: Path[ProjectPath],
        parsed_body: Body[DecidersPatch],
        parsed_headers: Headers[IfMatch],
    ) -> Deciders:
        body = parsed_body.model_dump(mode="json")
        held = deciders.replace(
            self.request.principal,
            parsed_path.project_id,
            parsed_headers.if_match,
            body["mappings"],
        )
        return Deciders.model_validate(held)
