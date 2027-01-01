# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import Field, RootModel


class Id(RootModel[str]):
    root: Annotated[str, Field(pattern='^prj_')]


class Id2(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The run's id - today's workflow id, never a second id (CR-01; F-T50-1); typed once, named by $ref everywhere else.",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]


class PageInfo(ContractModel):
    next_cursor: Annotated[
        str | None, Field(description='Opaque cursor; null on the last page.')
    ]


class ProblemCode(StrEnum):
    validation_failed = 'validation_failed'
    not_a_person = 'not_a_person'
    automation_context = 'automation_context'
    not_in_mapped_role = 'not_in_mapped_role'
    scope_missing = 'scope_missing'
    csrf_rejected = 'csrf_rejected'
    capability_off = 'capability_off'
    decision_stale = 'decision_stale'
    card_already_confirmed = 'card_already_confirmed'
    idempotency_mismatch = 'idempotency_mismatch'
    already_member = 'already_member'
    last_company_owner = 'last_company_owner'
    proposal_not_measured = 'proposal_not_measured'
    proposal_closed = 'proposal_closed'
    stale_if_match = 'stale_if_match'
    roster_family_uncovered = 'roster_family_uncovered'
    quota_wait = 'quota_wait'
    unauthenticated = 'unauthenticated'
    not_found = 'not_found'
    bootstrap_link_invalid = 'bootstrap_link_invalid'
    provider_refused = 'provider_refused'
    run_not_active = 'run_not_active'
    task_locked = 'task_locked'
    lock_not_held = 'lock_not_held'
    engine_unavailable = 'engine_unavailable'
    internal_error = 'internal_error'


class Problem(ContractModel):
    type: str
    title: str
    status: int
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        ProblemCode,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem401Unauthenticated(ContractModel):
    type: str
    title: str
    status: Literal[401]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        Literal['unauthenticated'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem404NotFound(ContractModel):
    type: str
    title: str
    status: Literal[404]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        Literal['not_found'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem422ValidationFailed(ContractModel):
    type: str
    title: str
    status: Literal[422]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        Literal['validation_failed'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Id3(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The artifact's id - an opaque string prefixed art_ (CONVENTIONS, ids).",
            pattern='^art_',
        ),
    ]


class Id4(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The session's id (CONVENTIONS, ids) - the conventions' own ses_ prefix.",
            pattern='^ses_',
        ),
    ]


class ProjectRef(ContractModel):
    id: Annotated[str, Field(description='prj_ prefixed.')]
    name: str
    colour: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class Id5(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The task's id - a string without whitespace, as the engine names a task (CR-01; F-T50-1).",
            pattern='^\\S+$',
        ),
    ]


class Problem403NotAPerson(ContractModel):
    type: str
    title: str
    status: Literal[403]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        Literal['not_a_person'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem412StaleIfMatch(ContractModel):
    type: str
    title: str
    status: Literal[412]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        Literal['stale_if_match'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Id6(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The space's id - an opaque string prefixed spc_ (CONVENTIONS, ids).",
            pattern='^spc_',
        ),
    ]


class CoreKind(StrEnum):
    person = 'person'
    kroker = 'kroker'
    agent_session = 'agent_session'


class Role(StrEnum):
    researcher = 'researcher'
    builder = 'builder'
    reviewer = 'reviewer'
    auditor = 'auditor'
    coordinator = 'coordinator'


class CoreType(StrEnum):
    person = 'person'
    project = 'project'


class OnBehalfOf(ContractModel):
    type: CoreType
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
    kind: CoreKind
    display_name: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    agent_session: Annotated[
        AgentSession | None,
        Field(
            description='Present only when kind is agent_session.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Id7(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The document's id - an opaque string prefixed doc_ (CONVENTIONS, ids).",
            pattern='^doc_',
        ),
    ]


class Id8(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The version's id - an opaque string prefixed ver_ (CONVENTIONS, ids).",
            pattern='^ver_',
        ),
    ]


class DecisionRef(ContractModel):
    id: Annotated[str, Field(pattern='^dec_[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+$')]
    version: Annotated[
        int,
        Field(
            description="The decision's version. An answer names the version it was shown; a closed or superseded decision, or an older version, is refused with 409 decision_stale.",
            ge=1,
        ),
    ]


class Id9(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The quarantine item's id - a string without whitespace (the DDL's agent.brain_quarantine.id).",
            pattern='^\\S+$',
        ),
    ]


class Id10(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The experiment's id - an opaque string without whitespace (CONVENTIONS, ids; the DDL's lab_experiment.id).",
            pattern='^\\S+$',
        ),
    ]


class CoreName(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The secret's canonical name enforced by secrets.secret's secret_name_shape CHECK (company/<n> or project/<id>/<n>).",
            pattern='^(?:company/[a-z0-9][a-z0-9_-]*|project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*)$',
        ),
    ]


class Id11(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The automation's id (CONVENTIONS, ids) - the data model's own prefix.",
            pattern='^aut_',
        ),
    ]
