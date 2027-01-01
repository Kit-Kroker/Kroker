# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import Field, RootModel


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


class ProjectRef(ContractModel):
    id: Annotated[str, Field(description='prj_ prefixed.')]
    name: str
    colour: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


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


class Theme(StrEnum):
    dark = 'dark'
    light = 'light'


class CorePinnedThread(RootModel[str]):
    root: Annotated[str, Field(pattern='^cht_')]


class PinnedThreads(RootModel[list[CorePinnedThread]]):
    root: Annotated[
        list[CorePinnedThread],
        Field(
            description='The chats the person pinned, most recent first; possibly empty.'
        ),
    ]


class Problem403CsrfRejected(ContractModel):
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
        Literal['csrf_rejected'],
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


class NextCursor(RootModel[str | None]):
    root: Annotated[
        str | None, Field(description='Opaque cursor; null on the last page.')
    ]


class CoreCode(StrEnum):
    not_a_person = 'not_a_person'
    csrf_rejected = 'csrf_rejected'


class Problem403PersonOnly(ContractModel):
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
        CoreCode,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem409IdempotencyMismatch(ContractModel):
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
        Literal['idempotency_mismatch'],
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


class CoreCodeModel(StrEnum):
    csrf_rejected = 'csrf_rejected'
    scope_missing = 'scope_missing'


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
        CoreCodeModel,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class CoreName(RootModel[str]):
    root: Annotated[
        str, Field(description="The company's name, as its Owner wrote it.")
    ]


class LicenceRef(RootModel[str | None]):
    root: Annotated[
        str | None,
        Field(
            description='The licence reference, when the install has one; null otherwise.'
        ),
    ]


class CoreCodeModel1(StrEnum):
    scope_missing = 'scope_missing'
    csrf_rejected = 'csrf_rejected'


class Problem403Forbidden2(ContractModel):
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
        CoreCodeModel1,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Name2(RootModel[str]):
    root: Annotated[
        str, Field(description="The project's name, as its people wrote it.")
    ]


class Goal(RootModel[str | None]):
    root: Annotated[
        str | None,
        Field(description='What the project is for, as its people wrote it.'),
    ]


class Description(RootModel[str | None]):
    root: Annotated[
        str | None,
        Field(description="The project's description, as its people wrote it."),
    ]


class Colour(RootModel[str | None]):
    root: Annotated[
        str | None,
        Field(description="The switcher's colour for the project (AS-ID-07)."),
    ]


class Settings(ContractModel):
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


class Problem403CsrfRejected2(ContractModel):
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
        CoreCodeModel1,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Email(RootModel[str]):
    root: str


class RoleModel(StrEnum):
    owner = 'owner'
    tech_lead = 'tech_lead'
    product_owner = 'product_owner'
    developer = 'developer'
    designer = 'designer'
    qa = 'qa'
    viewer = 'viewer'


class CoreCodeModel2(StrEnum):
    not_a_person = 'not_a_person'
    csrf_rejected = 'csrf_rejected'
    scope_missing = 'scope_missing'


class Problem403PersonOnly2(ContractModel):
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
        CoreCodeModel2,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem409CardAlreadyConfirmed(ContractModel):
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
        Literal['last_company_owner'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class DecisionKind(StrEnum):
    clarify = 'clarify'
    triage_hold = 'triage.hold'
    gate_architecture = 'gate.architecture'
    gate_plan = 'gate.plan'
    gate_task = 'gate.task'
    tool_escalation = 'tool.escalation'
    design_review = 'design.review'
    gate_merge = 'gate.merge'
    gate_deploy = 'gate.deploy'
    budget = 'budget'
    factory_measured = 'factory.measured'
    lab_finalists = 'lab.finalists'
    swarm_checks_undecided = 'swarm.checks_undecided'
    agent_risky_action = 'agent.risky_action'
    brain_revert_protected = 'brain.revert_protected'


class Channel(StrEnum):
    browser = 'browser'
    token = 'token'
    chat_confirm = 'chat_confirm'
    notification = 'notification'
    automation = 'automation'
    gateway = 'gateway'


class Problem403Forbidden3(ContractModel):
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
        Literal['scope_missing'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Id(RootModel[str]):
    root: Annotated[str, Field(pattern='^dec_[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+$')]


class Version(RootModel[int]):
    root: Annotated[
        int,
        Field(
            description="The decision's version. An answer names the version it was shown; a closed or superseded decision, or an older version, is refused with 409 decision_stale.",
            ge=1,
        ),
    ]


class CoreCodeModel3(StrEnum):
    unauthenticated = 'unauthenticated'


class Problem401Unauthenticated2(ContractModel):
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
        CoreCodeModel3,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class CoreCodeModel4(StrEnum):
    not_found = 'not_found'


class Problem404NotFound2(ContractModel):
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
        CoreCodeModel4,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class CoreCodeModel5(StrEnum):
    validation_failed = 'validation_failed'


class Problem422ValidationFailed2(ContractModel):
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
        CoreCodeModel5,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class CodeModel6(StrEnum):
    engine_unavailable = 'engine_unavailable'


class Problem503EngineUnavailable(ContractModel):
    type: str
    title: str
    status: Literal[503]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        CodeModel6,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class CodeModel7(StrEnum):
    not_a_person = 'not_a_person'
    automation_context = 'automation_context'
    not_in_mapped_role = 'not_in_mapped_role'
    csrf_rejected = 'csrf_rejected'


class Problem403Forbidden4(ContractModel):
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
        CodeModel7,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Id2(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The proposal's address (CR-11): the convention's prp_ prefix over the shared DecisionRef's character class (F-T49-3).",
            pattern='^prp_[A-Za-z0-9_-]+$',
        ),
    ]


class CodeModel8(StrEnum):
    not_a_person = 'not_a_person'
    automation_context = 'automation_context'
    scope_missing = 'scope_missing'
    csrf_rejected = 'csrf_rejected'


class Problem403PersonOnly3(ContractModel):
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
        CodeModel8,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class RunMode(StrEnum):
    chain = 'chain'
    swarm = 'swarm'


class Id3(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The run's id - today's workflow id, never a second id (CR-01; F-T50-1); typed once, named by $ref everywhere else.",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]


class Id4(RootModel[str]):
    root: Annotated[str, Field(description='prj_ prefixed.')]


class DecisionRef(ContractModel):
    id: Annotated[str, Field(pattern='^dec_[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+$')]
    version: Annotated[
        int,
        Field(
            description="The decision's version. An answer names the version it was shown; a closed or superseded decision, or an older version, is refused with 409 decision_stale.",
            ge=1,
        ),
    ]


class CodeModel9(StrEnum):
    idempotency_mismatch = 'idempotency_mismatch'


class Problem409IdempotencyMismatch2(ContractModel):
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
        CodeModel9,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Id5(RootModel[str]):
    root: Annotated[str, Field(pattern='^prj_')]


class PageInfo(ContractModel):
    next_cursor: Annotated[
        str | None, Field(description='Opaque cursor; null on the last page.')
    ]


class CodeModel10(StrEnum):
    stale_if_match = 'stale_if_match'


class Problem412StaleIfMatch2(ContractModel):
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
        CodeModel10,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class CodeModel11(StrEnum):
    card_already_confirmed = 'card_already_confirmed'


class Problem409CardAlreadyConfirmed2(ContractModel):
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
        CodeModel11,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]
    confirmed_by: Annotated[
        Principal | None,
        Field(
            description='The person who confirmed the card first.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Scope(StrEnum):
    instance = 'instance'
    project = 'project'


class State(StrEnum):
    queued = 'queued'
    running = 'running'
    finished = 'finished'
    failed = 'failed'


class Key(RootModel[str]):
    root: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]


class Stage(StrEnum):
    understand = 'understand'
    design = 'design'
    build = 'build'
    ship = 'ship'


class Who(StrEnum):
    coordinator = 'coordinator'
    researcher = 'researcher'
    builder = 'builder'
    reviewer = 'reviewer'
    auditor = 'auditor'


class Policy(StrEnum):
    always_asks = 'always_asks'
    asks_if_unsure = 'asks_if_unsure'
    never_asks = 'never_asks'


class CoreAddedStep(ContractModel):
    key: Key
    stage: Stage
    who: Who


class CoreGatePolicyChange(ContractModel):
    step: Key
    policy: Policy


class Changes(ContractModel):
    added_steps: Annotated[
        list[CoreAddedStep], Field(description='Steps the draft adds to the definition.')
    ]
    steps_made_live: Annotated[
        list[Key], Field(description='The shadow steps the draft makes live.')
    ]
    removed_steps: Annotated[
        list[Key],
        Field(
            description='The steps the draft removes - a fixed step, or one another step needs, is refused with the reason (FR-FAC-014).'
        ),
    ]
    gate_policy_changes: Annotated[
        list[CoreGatePolicyChange],
        Field(description='The gate policies the draft sets (FR-FAC-012).'),
    ]


class Name3(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="Lowercase letters, digits and hyphens - the picker's name (FR-FAC-010). Unique is the server's; a breach is 422.",
            pattern='^[a-z0-9][a-z0-9-]*$',
        ),
    ]


class Id6(RootModel[str]):
    root: Annotated[
        str,
        Field(description="The definition's id (CONVENTIONS, ids).", pattern='^def_'),
    ]


class AddedSteps(RootModel[list[CoreAddedStep]]):
    root: Annotated[
        list[CoreAddedStep], Field(description='Steps the draft adds to the definition.')
    ]


class StepsMadeLive(RootModel[list[Key]]):
    root: Annotated[
        list[Key], Field(description='The shadow steps the draft makes live.')
    ]


class RemovedSteps(RootModel[list[Key]]):
    root: Annotated[
        list[Key],
        Field(
            description='The steps the draft removes - a fixed step, or one another step needs, is refused with the reason (FR-FAC-014).'
        ),
    ]


class GatePolicyChanges(RootModel[list[CoreGatePolicyChange]]):
    root: Annotated[
        list[CoreGatePolicyChange],
        Field(description='The gate policies the draft sets (FR-FAC-012).'),
    ]


class CoreMetric(StrEnum):
    quality = 'quality'
    cost = 'cost'
    speed = 'speed'


class MetricModel(ContractModel):
    case: Annotated[str, Field(pattern='^[a-z0-9][a-z0-9-]*$')]
    metric: CoreMetric
    before: float
    after: float


class Measurement(ContractModel):
    id: Id3
    pipeline: Id6
    baseline: Annotated[
        str,
        Field(
            description='The live version the draft was measured against.',
            pattern='^ver_',
        ),
    ]
    etag: Annotated[str, Field(description='The ETag of the draft measured.')]
    state: State
    metrics: Annotated[
        list[MetricModel] | None,
        Field(
            description='Before and after per metric on the named benchmark cases; present when state is finished.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Usage(ContractModel):
    runs: Annotated[
        int | None, Field(ge=0, json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    completed_percent: Annotated[
        float | None,
        Field(ge=0.0, json_schema_extra={'x-kroker-nonnull': True}, le=100.0),
    ] = None


class CodeModel12(StrEnum):
    not_a_person = 'not_a_person'
    not_in_mapped_role = 'not_in_mapped_role'
    csrf_rejected = 'csrf_rejected'
    scope_missing = 'scope_missing'


class Problem403PersonOnly4(ContractModel):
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
        CodeModel12,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Id7(RootModel[str]):
    root: Annotated[str, Field(pattern='^ver_')]


class Sha(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The content's address - the sha256 of the canonical JSON over the nodes and edges; the layout (saved_by, saved_at) is excluded from it.",
            pattern='^sha256:[0-9a-f]{64}$',
        ),
    ]


class Weights(ContractModel):
    quality: Annotated[float, Field(description='The quality weight.')]
    cost: Annotated[float, Field(description='The cost weight.')]
    speed: Annotated[float, Field(description='The speed weight.')]


class Id8(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The agent definition's id (CONVENTIONS, ids) - the DDL's own kind agent.",
            pattern='^def_',
        ),
    ]


class Scope2(StrEnum):
    instance = 'instance'
    project = 'project'


class MetricModel1(StrEnum):
    quality = 'quality'
    cost = 'cost'
    speed = 'speed'


class MetricModel2(ContractModel):
    case: Annotated[str, Field(pattern='^[a-z0-9][a-z0-9-]*$')]
    metric: MetricModel1
    before: float
    after: float


class Measurement2(ContractModel):
    id: Id3
    agent: Id8
    baseline: Annotated[
        str,
        Field(
            description='The live version the draft was measured against.',
            pattern='^ver_',
        ),
    ]
    etag: Annotated[str, Field(description='The ETag of the draft measured.')]
    state: State
    metrics: Annotated[
        list[MetricModel2] | None,
        Field(
            description='Before and after per metric on the named benchmark cases; present when state is finished.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Id9(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The harness's own id - never a second id family minted where a standing one serves (F-T50-1 standing).",
            pattern='^har_',
        ),
    ]


class Id10(RootModel[str]):
    root: Annotated[str, Field(description="The session's own id.", pattern='^bld_')]


class Id11(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The connection's id (CONVENTIONS, ids) - the conventions' own prefix.",
            pattern='^con_',
        ),
    ]


class Id12(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The automation's id (CONVENTIONS, ids) - the data model's own prefix.",
            pattern='^aut_',
        ),
    ]


class Money(ContractModel):
    amount: float
    currency: Annotated[
        str, Field(description='ISO 4217 currency code.', pattern='^[A-Z]{3}$')
    ]


class Id13(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The session's id (CONVENTIONS, ids) - the conventions' own ses_ prefix.",
            pattern='^ses_',
        ),
    ]


class Id14(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description="The Brain space's id (CONVENTIONS, ids) - the conventions' own spc_ prefix.",
            pattern='^spc_',
        ),
    ]
