# generated — do not edit
# source: api/ingest/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel, StringConstraints
from typing_extensions import TypeAliasType


class EventHintRunStarted(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Literal['run.started']
    sequence: Annotated[int, Field(ge=1)]
    project_id: Annotated[str, Field(pattern='^prj_')]
    run_id: str


class EventHintRunOutcomeChanged(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Literal['run.outcome_changed']
    sequence: Annotated[int, Field(ge=1)]
    project_id: Annotated[str, Field(pattern='^prj_')]
    run_id: str


class EventHintDecisionOpened(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Literal['decision.opened']
    sequence: Annotated[int, Field(ge=1)]
    project_id: Annotated[str, Field(pattern='^prj_')]
    run_id: str
    decision_id: Annotated[str, Field(pattern='^dec_')]


class EventHintDecisionClosed(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Literal['decision.closed']
    sequence: Annotated[int, Field(ge=1)]
    project_id: Annotated[str, Field(pattern='^prj_')]
    run_id: str
    decision_id: Annotated[str, Field(pattern='^dec_')]


class EventHintCardProposed(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Literal['card.proposed']
    sequence: Annotated[int, Field(ge=1)]
    project_id: Annotated[str, Field(pattern='^prj_')]
    run_id: str
    thread_id: Annotated[str, Field(pattern='^cht_')]
    card_id: Annotated[str, Field(pattern='^crd_')]


class EventHintMessagePosted(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Literal['message.posted']
    sequence: Annotated[int, Field(ge=1)]
    project_id: Annotated[str, Field(pattern='^prj_')]
    run_id: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    thread_id: Annotated[str, Field(pattern='^cht_')]
    message_id: Annotated[str, Field(pattern='^msg_')]


class EventHintSwarmCountersChanged(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Literal['swarm.counters_changed']
    sequence: Annotated[int, Field(ge=1)]
    project_id: Annotated[str, Field(pattern='^prj_')]
    run_id: str


class EventHintSessionStateChanged(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Literal['session.state_changed']
    sequence: Annotated[int, Field(ge=1)]
    project_id: Annotated[str, Field(pattern='^prj_')]
    run_id: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    session_id: Annotated[str, Field(pattern='^ses_')]


class EventHint(
    RootModel[
        EventHintRunStarted
        | EventHintRunOutcomeChanged
        | EventHintDecisionOpened
        | EventHintDecisionClosed
        | EventHintCardProposed
        | EventHintMessagePosted
        | EventHintSwarmCountersChanged
        | EventHintSessionStateChanged
    ]
):
    root: Annotated[
        EventHintRunStarted
        | EventHintRunOutcomeChanged
        | EventHintDecisionOpened
        | EventHintDecisionClosed
        | EventHintCardProposed
        | EventHintMessagePosted
        | EventHintSwarmCountersChanged
        | EventHintSessionStateChanged,
        Field(
            description="A real-time hint (FR-RT-001): what changed and where. Ids and a sequence number only, never content; the client refetches what the ids point to. Open: a client ignores a type it does not know. Every member carries sequence, increasing per stream and the SSE id and Last-Event-ID value, and project_id. run_id is the run's stable workflow id.",
            discriminator='type',
        ),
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


class Problem403Forbidden(ContractModel):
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
        Literal['not_in_mapped_role'],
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


class Channel(StrEnum):
    browser = 'browser'
    token = 'token'
    chat_confirm = 'chat_confirm'
    notification = 'notification'
    automation = 'automation'
    gateway = 'gateway'


class Level(StrEnum):
    none = 'none'
    read = 'read'
    write = 'write'
    test = 'test'
    comment = 'comment'


class AccessGrant(ContractModel):
    agent_role: Annotated[
        str,
        Field(
            description="The agent role - the role's id (builder, reviewer among them)."
        ),
    ]
    tool: Annotated[
        str, Field(description="The tool - a connection's kind: GitHub among them.")
    ]
    level: Annotated[
        Level,
        Field(
            description="The grant's level - none, read, write, test, comment: the DDL's own five (FR-CON-005)."
        ),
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


class QuotaSetting(ContractModel):
    scope: Annotated[
        str,
        Field(
            description="The quota's scope - the counting unit FR-GW-009 names (per session, experiment, swarm, project-day); the DDL holds no CHECK and the set is not enumerated here (F-T61-4)."
        ),
    ]
    limit: Annotated[
        int, Field(description="The quota's limit - the DDL's own integer.")
    ]
    value: Annotated[
        float,
        Field(
            description="The quota's value - the DDL's own numeric; never the usage, which is the data plane's (CR-14)."
        ),
    ]


class ProjectRef(ContractModel):
    id: Annotated[str, Field(description='prj_ prefixed.')]
    name: str
    colour: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class DisplayName(RootModel[str]):
    root: Annotated[str, Field(pattern='(?s).*\\S.*')]


class Principal2(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(pattern='^\\S+$')]
    kind: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    display_name: DisplayName | None = None
    agent_session: AgentSessionRef | None = None


class InternalKind(StrEnum):
    person = 'person'
    kroker = 'kroker'
    agent_session = 'agent_session'


class InternalRole(StrEnum):
    researcher = 'researcher'
    builder = 'builder'
    reviewer = 'reviewer'
    auditor = 'auditor'
    coordinator = 'coordinator'


class InternalType(StrEnum):
    person = 'person'
    project = 'project'


class InlineOnBehalfOf(ContractModel):
    type: InternalType
    id: Annotated[str, Field(description='usr_ or prj_ id.')]


class AgentSession(ContractModel):
    role: InternalRole
    on_behalf_of: InlineOnBehalfOf


class Principal(ContractModel):
    id: Annotated[
        str,
        Field(
            description='usr_ for people, kroker for the system, ses_ for agent sessions.'
        ),
    ]
    kind: InternalKind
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


class OnBehalfOf(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: InternalType
    id: Annotated[str, Field(pattern='^\\S+$')]


class AgentSessionRef(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    role: InternalRole
    on_behalf_of: OnBehalfOf


class KindModel(StrEnum):
    kroker = 'kroker'
    agent = 'agent'


class ArtifactId(RootModel[str]):
    root: Annotated[str, Field(pattern='^art_\\S*$')]


class PublishedMessage(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: KindModel
    principal: Principal2
    text: Annotated[str, Field(max_length=4000, pattern='(?s).*\\S.*')]
    artifact_ids: Annotated[
        list[ArtifactId] | None,
        Field(json_schema_extra={'x-kroker-nonnull': True}, validate_default=True),
    ] = []


class PublishedMessageCreated(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description='Created chat message identifier.',
            pattern='^msg_[A-Za-z0-9_-]+$',
        ),
    ]
    thread_id: Annotated[
        str,
        Field(description='Chat thread identifier.', pattern='^cht_[A-Za-z0-9_-]+$'),
    ]
    created_at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 UTC timestamp when the message was persisted.'),
    ]


ArgumentsPatternProperty = TypeAliasType(
    "ArgumentsPatternProperty",
    Annotated[str, Field(max_length=4000, pattern='(?s).*\\S.*')],
)


class CardAction(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    arguments: Annotated[
        dict[
            Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9_]*$')],
            ArgumentsPatternProperty,
        ]
        | None,
        Field(json_schema_extra={'x-kroker-nonnull': True}),
    ] = {}


class Row(RootModel[str]):
    root: Annotated[str, Field(max_length=4000, pattern='(?s).*\\S.*')]


class ProposedCard(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    action: CardAction
    rows: list[Row]
    payload_hash: Annotated[str, Field(pattern='^[0-9a-f]{64}$')]


class ProposedCardCreated(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(description='Created card identifier.', pattern='^crd_[A-Za-z0-9_-]+$'),
    ]
    thread_id: Annotated[
        str,
        Field(description='Chat thread identifier.', pattern='^cht_[A-Za-z0-9_-]+$'),
    ]
    state: Annotated[
        Literal['proposed'],
        Field(description='Initial card state before confirmation.'),
    ]
    payload_hash: Annotated[
        str,
        Field(
            description='SHA-256 hex digest of the proposed payload bound at confirm time.',
            pattern='^[0-9a-f]{64}$',
        ),
    ]
    created_at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 UTC timestamp when the card was persisted.'),
    ]


class PublishedProposal(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    now: Annotated[str, Field(max_length=4000, pattern='(?s).*\\S.*')]
    proposed: Annotated[str, Field(max_length=4000, pattern='(?s).*\\S.*')]
    why: Annotated[str, Field(max_length=4000, pattern='(?s).*\\S.*')]
    definition_change: Annotated[str, Field(pattern='^\\S+$')]


class PublishedProposalCreated(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description='Created proposal identifier.', pattern='^prp_[A-Za-z0-9_-]+$'
        ),
    ]
    state: Annotated[
        Literal['open'],
        Field(
            description="The proposal's state on creation. `open` is this acknowledgement's own word, kept from 1.0.0 for the clients built on it; the stored state it names is the control plane's not_measured, the first of the data model's five (Proposal.state)."
        ),
    ]
    definition_change: Annotated[
        str,
        Field(
            description='Opaque reference to the proposed definition change.',
            pattern='^\\S+$',
        ),
    ]
    created_at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 UTC timestamp when the proposal was persisted.'),
    ]
