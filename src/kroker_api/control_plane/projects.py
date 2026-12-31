# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field

from . import core


class Company(ContractModel):
    id: Annotated[str, Field(description="The company's id.")]
    name: Annotated[
        str, Field(description="The company's name, as its Owner wrote it.")
    ]
    licence_ref: Annotated[
        str | None,
        Field(
            description='The licence reference, when the install has one; null otherwise.'
        ),
    ] = None


class CompanyPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        core.CoreName | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    licence_ref: core.LicenceRef | None = None


class ProjectsRole(StrEnum):
    owner = 'owner'
    tech_lead = 'tech_lead'
    product_owner = 'product_owner'
    developer = 'developer'
    designer = 'designer'
    qa = 'qa'
    viewer = 'viewer'


class InlineProject(ContractModel):
    project: core.ProjectRef
    role: Annotated[
        ProjectsRole,
        Field(
            description="The member's role in the project - the roles of api/permissions.yaml; open, so Enterprise custom roles add values (FR-ID-012)."
        ),
    ]


class Person(ContractModel):
    id: Annotated[str, Field(pattern='^usr_')]
    email: str
    display_name: Annotated[str, Field(description='The name the person shows as.')]
    title: Annotated[
        str | None, Field(description="The person's job title, when they gave one.")
    ] = None
    projects: Annotated[
        list[InlineProject],
        Field(
            description='One entry per project the person is a member of, with their role in it.'
        ),
    ]


class PersonList(ContractModel):
    items: Annotated[
        list[Person],
        Field(description='Every member of the company, with title and projects.'),
    ]
    next_cursor: core.NextCursor | None


class ProjectsSettings(ContractModel):
    escalation_timeout_minutes: Annotated[
        int,
        Field(
            description='Unanswered tool.escalation and agent.risky_action decisions resolve to Deny after this many minutes (FR-DEC-009, OQ-S9).',
            ge=1,
        ),
    ]
    budget_increment_usd: Annotated[
        int,
        Field(
            description='The sum an Owner adds when a run reaches its budget (FR-SWM-013).',
            ge=1,
        ),
    ]
    swarm_idle_limit_days: Annotated[
        int,
        Field(
            description='An idle swarm waiting on a person ends after this many days (OQ-S11).',
            ge=1,
        ),
    ]
    gate_deadline_days: Annotated[
        int,
        Field(
            description='A gate past its deadline auto-rejects; never under 7 days (NFR-P7-01).',
            ge=7,
        ),
    ]


class Project(ContractModel):
    id: Annotated[str, Field(pattern='^prj_')]
    name: Annotated[
        str, Field(description="The project's name, as its people wrote it.")
    ]
    goal: Annotated[
        str | None,
        Field(description='What the project is for, as its people wrote it.'),
    ]
    description: Annotated[
        str | None,
        Field(description="The project's description, as its people wrote it."),
    ]
    colour: Annotated[
        str | None,
        Field(description="The switcher's colour for the project (AS-ID-07)."),
    ]
    settings: Annotated[
        ProjectsSettings,
        Field(
            description="The project's bounds (FR-DEC-009, FR-SWM-013) and its gate deadline (NFR-P7-01)."
        ),
    ]


class ProjectList(ContractModel):
    items: Annotated[
        list[Project], Field(description='The projects the caller is a member of.')
    ]
    next_cursor: core.NextCursor | None


class ProjectCreateRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: core.Name2
    goal: core.Goal | None = None
    description: core.Description | None = None
    colour: core.Colour | None = None
    settings: Annotated[
        core.Settings | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class ProjectPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        core.Name2 | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    goal: core.Goal | None = None
    description: core.Description | None = None
    colour: core.Colour | None = None
    settings: Annotated[
        core.Settings | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class Member(ContractModel):
    id: Annotated[str, Field(pattern='^mbr_')]
    person: core.Principal
    role: Annotated[
        ProjectsRole,
        Field(
            description="The member's role in the project - the roles of api/permissions.yaml; open, so Enterprise custom roles add values (FR-ID-012)."
        ),
    ]
    etag: Annotated[
        str,
        Field(
            description="The member's entity tag; PATCH takes it in If-Match (CR-P3-09)."
        ),
    ]


class MemberList(ContractModel):
    items: Annotated[list[Member], Field(description="The project's members.")]
    next_cursor: core.NextCursor | None


class InviteRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    email: core.Email
    role: core.RoleModel


class Invite(ContractModel):
    id: Annotated[str, Field(pattern='^inv_')]
    project_id: Annotated[
        str,
        Field(description='The project the invite names (FR-ID-014).', pattern='^prj_'),
    ]
    email: str
    role: core.RoleModel
    expires_at: AwareDatetime
    accepted_at: Annotated[
        AwareDatetime | None,
        Field(
            description='Set at the sign-in that accepted the invite; null until then.'
        ),
    ]


class ProjectsCode(StrEnum):
    idempotency_mismatch = 'idempotency_mismatch'
    already_member = 'already_member'


class Problem409InviteConflict(ContractModel):
    type: str
    title: str
    status: Literal[409]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        ProjectsCode,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class MemberRolePatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    role: core.RoleModel


class Mapping(ContractModel):
    decision_kind: core.DecisionKind
    role: Annotated[
        ProjectsRole,
        Field(
            description="The member's role in the project - the roles of api/permissions.yaml; open, so Enterprise custom roles add values (FR-ID-012)."
        ),
    ]
    held: Annotated[
        bool,
        Field(
            description='Whether anyone holds that role in the project now; false is flagged (FR-ID-023, CR-P3-10).'
        ),
    ]


class Deciders(ContractModel):
    project_id: Annotated[str, Field(pattern='^prj_')]
    mappings: Annotated[
        list[Mapping],
        Field(
            description='One mapping per decision kind of the catalogue, each kind once (FR-ID-020).',
            min_length=1,
        ),
    ]


class MappingModel(ContractModel):
    decision_kind: core.DecisionKind
    role: core.RoleModel


class DecidersPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    mappings: Annotated[
        list[MappingModel],
        Field(
            description='One mapping per decision kind of the catalogue, each kind once (FR-ID-020).',
            min_length=1,
        ),
    ]
