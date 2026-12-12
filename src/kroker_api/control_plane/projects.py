# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from . import core


class Company(BaseModel):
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


class CompanyPatch(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: core.Name | None = None
    licence_ref: core.LicenceRef | None = None


class Role(StrEnum):
    owner = 'owner'
    tech_lead = 'tech_lead'
    product_owner = 'product_owner'
    developer = 'developer'
    designer = 'designer'
    qa = 'qa'
    viewer = 'viewer'


class Project(BaseModel):
    project: core.ProjectRef
    role: Annotated[
        Role,
        Field(
            description="The member's role in the project - the roles of api/permissions.yaml; open, so Enterprise custom roles add values (FR-ID-012)."
        ),
    ]


class Person(BaseModel):
    id: Annotated[str, Field(pattern='^usr_')]
    email: str
    display_name: Annotated[str, Field(description='The name the person shows as.')]
    title: Annotated[
        str | None, Field(description="The person's job title, when they gave one.")
    ] = None
    projects: Annotated[
        list[Project],
        Field(
            description='One entry per project the person is a member of, with their role in it.'
        ),
    ]


class PersonList(BaseModel):
    items: Annotated[
        list[Person],
        Field(description='Every member of the company, with title and projects.'),
    ]
    next_cursor: core.NextCursor | None


class Settings(BaseModel):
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


class ProjectModel(BaseModel):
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
        Settings,
        Field(
            description="The project's bounds (FR-DEC-009, FR-SWM-013) and its gate deadline (NFR-P7-01)."
        ),
    ]


class ProjectList(BaseModel):
    items: Annotated[
        list[ProjectModel], Field(description='The projects the caller is a member of.')
    ]
    next_cursor: core.NextCursor | None


class ProjectCreateRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: core.Name2
    goal: core.Goal | None = None
    description: core.Description | None = None
    colour: core.Colour | None = None
    settings: core.Settings | None = None


class ProjectPatch(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: core.Name2 | None = None
    goal: core.Goal | None = None
    description: core.Description | None = None
    colour: core.Colour | None = None
    settings: core.Settings | None = None


class Member(BaseModel):
    id: Annotated[str, Field(pattern='^mbr_')]
    person: core.Principal
    role: Annotated[
        Role,
        Field(
            description="The member's role in the project - the roles of api/permissions.yaml; open, so Enterprise custom roles add values (FR-ID-012)."
        ),
    ]


class MemberList(BaseModel):
    items: Annotated[list[Member], Field(description="The project's members.")]
    next_cursor: core.NextCursor | None


class InviteRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    email: core.Email
    role: core.RoleModel


class Invite(BaseModel):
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


class Code(StrEnum):
    idempotency_mismatch = 'idempotency_mismatch'
    already_member = 'already_member'


class Problem409InviteConflict(BaseModel):
    type: str
    title: str
    status: Literal[409]
    detail: str | None = None
    instance: str | None = None
    code: Annotated[
        Code,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class MemberRolePatch(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    role: core.RoleModel


class Mapping(BaseModel):
    decision_kind: core.DecisionKind
    role: Annotated[
        Role,
        Field(
            description="The member's role in the project - the roles of api/permissions.yaml; open, so Enterprise custom roles add values (FR-ID-012)."
        ),
    ]


class Deciders(BaseModel):
    project_id: Annotated[str, Field(pattern='^prj_')]
    mappings: Annotated[
        list[Mapping],
        Field(
            description='One mapping per decision kind of the catalogue, each kind once (FR-ID-020).',
            min_length=1,
        ),
    ]


class DecidersPatch(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    mappings: core.Mappings
