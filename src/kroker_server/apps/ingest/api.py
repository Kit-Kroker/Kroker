"""The ingest routes (027 T418): thin controllers over :mod:`.services`.

The ``published_*`` operations are another task's.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, ClassVar

import pydantic
from django.http import HttpResponse
from dmr import Controller, HeaderSpec, ResponseSpec, modify, validate
from dmr.components import Body, Path, Query
from dmr.plugins.pydantic import PydanticSerializer

from kroker_api.ingest.core import (
    EventHint,
    Problem401Unauthenticated,
    Problem403Forbidden,
    Problem404NotFound,
    Problem422ValidationFailed,
)
from kroker_api.ingest.hints import (
    AuditEntryCreated,
    AuditEntryWrite,
    HeartbeatAck,
    HeartbeatWrite,
    HintsAccepted,
)
from kroker_api.ingest.lookups import (
    AgentAccessLookup,
    AgentSessionLookup,
    BrainSpacePermissionsLookup,
    JwkSet,
    ProjectRefsLookup,
    QuotaSettingsLookup,
    RunAsLookup,
    SecretRefMetadata,
)

from ...http.problems import ApiProblem
from . import keys, services
from .auth import PlaneToken

_COMMON = [
    ResponseSpec(Problem401Unauthenticated, status_code=HTTPStatus.UNAUTHORIZED),
    ResponseSpec(Problem403Forbidden, status_code=HTTPStatus.FORBIDDEN),
]
_INVALID = ResponseSpec(Problem422ValidationFailed, status_code=HTTPStatus.UNPROCESSABLE_ENTITY)
_NOT_FOUND = ResponseSpec(Problem404NotFound, status_code=HTTPStatus.NOT_FOUND)
JWKS_MAX_AGE = 300  # seconds the gateway may keep the key set


class HintsBody(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid")
    hints: Annotated[list[EventHint], pydantic.Field(min_length=1, max_length=1000)]


class ProjectPath(pydantic.BaseModel):
    project_id: Annotated[str, pydantic.Field(pattern="^prj_")]


class AutomationPath(pydantic.BaseModel):
    automation_id: Annotated[str, pydantic.Field(pattern="^aut_")]


class SessionPath(pydantic.BaseModel):
    session_id: Annotated[str, pydantic.Field(pattern="^ses_")]


class IdsQuery(pydantic.BaseModel):
    """Style form, explode false: one value, comma-separated. Each is checked after the split."""

    __dmr_force_list__: ClassVar[frozenset[str]] = frozenset({"ids"})
    ids: list[str]


class HintsRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(
        operation_id="hints_postHints",
        status_code=HTTPStatus.ACCEPTED,
        extra_responses=[*_COMMON, _INVALID],
    )
    def post(self, parsed_body: Body[HintsBody]) -> HintsAccepted:
        hints = [hint.model_dump(mode="json") for hint in parsed_body.hints]
        return HintsAccepted(accepted=services.post_hints(hints))


class HeartbeatRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(
        operation_id="hints_postHeartbeat",
        status_code=HTTPStatus.OK,
        extra_responses=[*_COMMON, _INVALID],
    )
    def post(self, parsed_body: Body[HeartbeatWrite]) -> HeartbeatAck:
        body = parsed_body.model_dump(mode="json")
        held = services.post_heartbeat(
            parsed_body.at, body["version"], body["status"], body["health"]
        )
        return HeartbeatAck.model_validate(held)


class AuditRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(
        operation_id="hints_postAudit",
        status_code=HTTPStatus.CREATED,
        extra_responses=[*_COMMON, _INVALID],
    )
    def post(self, parsed_body: Body[AuditEntryWrite]) -> AuditEntryCreated:
        # no exclude_none: a diff's `before: null` is a creation, and the log keeps both keys
        entry = parsed_body.model_dump(mode="json")
        return AuditEntryCreated.model_validate(services.post_audit(entry, parsed_body.at))


class AgentAccessRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(operation_id="lookups_getAgentAccess", extra_responses=[*_COMMON, _NOT_FOUND])
    def get(self, parsed_path: Path[ProjectPath]) -> AgentAccessLookup:
        return AgentAccessLookup.model_validate(services.agent_access(parsed_path.project_id))


class SecretRefPath(pydantic.BaseModel):
    ref: str


class SecretRefRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(operation_id="lookups_resolveSecretRef", extra_responses=[*_COMMON, _NOT_FOUND])
    def get(self, parsed_path: Path[SecretRefPath]) -> SecretRefMetadata:
        return SecretRefMetadata.model_validate(services.secret_ref(parsed_path.ref))


class RunAsRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(operation_id="lookups_getRunAs", extra_responses=[*_COMMON, _NOT_FOUND])
    def get(self, parsed_path: Path[AutomationPath]) -> RunAsLookup:
        return RunAsLookup.model_validate(services.run_as(parsed_path.automation_id))


class AgentSessionRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(operation_id="lookups_getAgentSession", extra_responses=[*_COMMON, _NOT_FOUND])
    def get(self, parsed_path: Path[SessionPath]) -> AgentSessionLookup:
        return AgentSessionLookup.model_validate(services.agent_session(parsed_path.session_id))


class BrainSpacesRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(
        operation_id="lookups_getBrainSpacePermissions",
        extra_responses=[*_COMMON, _NOT_FOUND],
    )
    def get(self, parsed_path: Path[ProjectPath]) -> BrainSpacePermissionsLookup:
        held = services.brain_spaces(parsed_path.project_id)
        return BrainSpacePermissionsLookup.model_validate(held)


class QuotasRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(operation_id="lookups_getQuotaSettings", extra_responses=[*_COMMON, _NOT_FOUND])
    def get(self, parsed_path: Path[ProjectPath]) -> QuotaSettingsLookup:
        return QuotaSettingsLookup.model_validate(services.quotas(parsed_path.project_id))


class JwksRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @validate(
        ResponseSpec(JwkSet, status_code=HTTPStatus.OK, headers={"Cache-Control": HeaderSpec()}),
        *_COMMON,
        operation_id="lookups_getJwks",
    )
    def get(self) -> HttpResponse:
        return self.to_response(
            JwkSet.model_validate(keys.jwk_set()),
            status_code=HTTPStatus.OK,
            headers={"Cache-Control": f"max-age={JWKS_MAX_AGE}"},
        )


class ProjectRefsRoute(Controller[PydanticSerializer]):
    auth = [PlaneToken()]

    @modify(operation_id="lookups_listProjects", extra_responses=_COMMON)
    def get(self, parsed_query: Query[IdsQuery]) -> ProjectRefsLookup:
        ids = [value for held in parsed_query.ids for value in held.split(",") if value]
        if not 0 < len(ids) <= 100 or not all(value.startswith("prj_") for value in ids):
            raise ApiProblem(422, "validation_failed", "ids names 1 to 100 projects.")
        return ProjectRefsLookup.model_validate(services.project_refs(ids))
