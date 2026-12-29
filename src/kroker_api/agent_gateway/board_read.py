# generated — do not edit
# source: api/agent-gateway/tools/board.read.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel


class Kind(StrEnum):
    person = 'person'
    kroker = 'kroker'
    agent_session = 'agent_session'


class Role(StrEnum):
    researcher = 'researcher'
    builder = 'builder'
    reviewer = 'reviewer'
    auditor = 'auditor'
    coordinator = 'coordinator'


class Type(StrEnum):
    person = 'person'
    project = 'project'


class OnBehalfOf(ContractModel):
    type: Type
    id: Annotated[str, Field(description='usr_ or prj_ id.')]


class AgentSession(ContractModel):
    role: Role
    on_behalf_of: OnBehalfOf


class Principal(ContractModel):
    id: Annotated[
        str,
        Field(
            description='usr_ for people, kroker for the system, ses_ for agent sessions.'
        ),
    ]
    kind: Kind
    display_name: str | None = None
    agent_session: Annotated[
        AgentSession | None,
        Field(description='Present only when kind is agent_session.'),
    ] = None


class Status(StrEnum):
    open = 'open'
    claimed = 'claimed'
    evidence_posted = 'evidence_posted'
    verified = 'verified'
    rejected = 'rejected'


class Filter(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Annotated[
        Status | None,
        Field(
            description='Filter tasks by lifecycle status (Task.yaml / data-model.md).'
        ),
    ] = None
    claimable_only: Annotated[
        bool | None,
        Field(
            description='When true, return only tasks claimable by the calling session.'
        ),
    ] = None
    criterion_ref: Annotated[
        str | None,
        Field(
            description='Filter tasks linked to the given criterion reference.',
            pattern='^\\S+$',
        ),
    ] = None


class BoardReadRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    run_id: Annotated[
        str,
        Field(
            description='Identifier of the swarm run whose board is read.',
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    filter: Annotated[
        Filter | None,
        Field(description='Optional filter restricting the returned task list.'),
    ] = None


class Task(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    task_id: Annotated[str, Field(pattern='^\\S+$')]
    title: Annotated[str, Field(pattern='(?s).*\\S.*')]
    status: Status
    criterion_ref: Annotated[str | None, Field(pattern='^\\S+$')]
    claimant: Principal | None
    lease_expires_at: AwareDatetime | None
    claimable: Annotated[
        bool,
        Field(
            description='True only for roles that may claim this task; never exposes evidence bodies.'
        ),
    ]


class BoardReadResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    tasks: list[Task]


class BoardReadResponse2(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['wait']
    retry_after_seconds: Annotated[int, Field(ge=1)]
    reason: Annotated[str, Field(pattern='(?s).*\\S.*')]
    quota_class: Annotated[str | None, Field(pattern='^\\S+$')] = None


class Code(StrEnum):
    role_locked = 'role_locked'
    session_revoked = 'session_revoked'
    stale_fence = 'stale_fence'
    self_review = 'self_review'


class BoardReadResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class BoardReadResponse(
    RootModel[BoardReadResponse1 | BoardReadResponse2 | BoardReadResponse3]
):
    root: Annotated[
        BoardReadResponse1 | BoardReadResponse2 | BoardReadResponse3,
        Field(discriminator='status'),
    ]
