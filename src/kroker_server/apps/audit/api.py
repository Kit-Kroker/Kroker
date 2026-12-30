"""``GET /audit`` (027 T409): a thin controller over :mod:`.services`."""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated

import pydantic
from dmr import Controller, ResponseSpec, modify
from dmr.components import Query
from dmr.plugins.pydantic import PydanticSerializer

from kroker_api.control_plane.audit import AuditEntryList
from kroker_api.control_plane.core import Problem401Unauthenticated, Problem403Forbidden3

from ..identity.principals import SessionAuth
from . import services


class AuditQuery(pydantic.BaseModel):
    project: Annotated[str | None, pydantic.Field(pattern="^prj_")] = None
    principal: str | None = None
    action: str | None = None
    since: Annotated[pydantic.AwareDatetime | None, pydantic.Field(alias="from")] = None
    until: Annotated[pydantic.AwareDatetime | None, pydantic.Field(alias="to")] = None
    cursor: str | None = None
    limit: Annotated[int | None, pydantic.Field(ge=1)] = None


class AuditLog(Controller[PydanticSerializer]):
    auth = [SessionAuth()]

    @modify(
        operation_id="audit_listEntries",
        extra_responses=[
            ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED),
            ResponseSpec(Problem403Forbidden3, status_code=HTTPStatus.FORBIDDEN),
        ],
    )
    def get(self, parsed_query: Query[AuditQuery]) -> AuditEntryList:
        query = parsed_query
        filters = services.Filters(
            project=query.project,
            principal=query.principal,
            action=query.action,
            since=query.since,
            until=query.until,
        )
        return AuditEntryList.model_validate(
            services.list_entries(
                self.request.principal, filters, cursor=query.cursor, limit=query.limit
            )
        )
