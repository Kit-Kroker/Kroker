# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, Field

from . import core


class AnswerRecord(ContractModel):
    principal: Annotated[
        core.Principal,
        Field(
            description="Who decided - a person, or the kroker system for a timeout's denial."
        ),
    ]
    channel: Annotated[
        core.Channel, Field(description='The surface the answer arrived through.')
    ]
    outcome: Annotated[str, Field(description="The answer's id, as the card lists it.")]
    text: Annotated[
        str | None,
        Field(
            description='The guidance, when the answer carried it; null otherwise.',
            max_length=4000,
        ),
    ]
    at: Annotated[AwareDatetime, Field(description='When the answer took effect.')]


class RoutedRole(StrEnum):
    owner = 'owner'
    tech_lead = 'tech_lead'
    product_owner = 'product_owner'
    developer = 'developer'
    designer = 'designer'
    qa = 'qa'
    viewer = 'viewer'


class Zone(StrEnum):
    agent = 'agent'
    system = 'system'


class Fact(ContractModel):
    zone: Annotated[
        Zone, Field(description='Who wrote the fact: an agent, or Kroker (FR-DEC-023).')
    ]
    text: Annotated[
        str,
        Field(
            description="The fact's text; class B, bounded (FR-DEC-021).",
            max_length=4000,
        ),
    ]


class Answer(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The answer's id - what an answer's `outcome` names; the workflow's per kind."
        ),
    ]
    label: Annotated[
        str,
        Field(
            description="The answer's outcome line - the catalogue's words, or the workflow's per criterion."
        ),
    ]
    requires_text: Annotated[
        bool,
        Field(description='Whether this answer requires guidance text (FR-DEC-010).'),
    ]


class Technical(ContractModel):
    type: Annotated[str, Field(description="The event's type.")]
    run: Annotated[str, Field(description="The run's id.")]
    node: Annotated[
        str, Field(description='The workflow node that opened the decision.')
    ]
    schema_: Annotated[
        str, Field(alias='schema', description="The event hint's schema name.")
    ]
    raw: Annotated[
        dict[str, Any],
        Field(
            description="The event's raw fields. Customer content (diffs, test output, artifact text) is never embedded - it is linked through the data-plane gateway (FR-DEC-021)."
        ),
    ]
    policy_text: Annotated[
        str, Field(description="The Who-decides rule as the project's policy words it.")
    ]


class DecisionsState(StrEnum):
    open = 'open'
    closed = 'closed'
    superseded = 'superseded'


class Decision(ContractModel):
    id: Annotated[
        core.Id,
        Field(
            description="The decision's address, as the shared DecisionRef spells it (CR-02)."
        ),
    ]
    version: Annotated[
        core.Version,
        Field(
            description='The version this card shows; an answer names it (FR-DEC-007).'
        ),
    ]
    kind: Annotated[
        core.DecisionKind,
        Field(description="The decision's kind, of the open catalogue (CR-25)."),
    ]
    label: Annotated[
        str,
        Field(
            description="The kind's UI label - the catalogue's fixed words, or the project's own wording of them."
        ),
    ]
    run_id: Annotated[
        str,
        Field(
            description='The Temporal workflow id of the run that owns the decision; never a second run id is minted, and the id stays valid across continue-as-new.'
        ),
    ]
    project: Annotated[
        core.ProjectRef, Field(description='The project the run belongs to.')
    ]
    work_item: Annotated[
        str | None,
        Field(
            description='The work item the decision belongs to, by its id; null when the run alone is the unit.'
        ),
    ]
    routed_role: Annotated[
        RoutedRole,
        Field(
            description='The role the kind maps to in this project - Who decides, read at read time (FR-ID-012; FR-DEC-001).'
        ),
    ]
    waiting_on: Annotated[
        list[core.Principal],
        Field(
            description="The persons holding the mapped role - 'waiting on <names>'; empty when no one holds it (FR-DEC-013)."
        ),
    ]
    title: Annotated[
        str,
        Field(
            description='The plain title (FR-DEC-020); class B, bounded (FR-DEC-021).',
            max_length=4000,
        ),
    ]
    lead: Annotated[
        str,
        Field(
            description='The one-sentence lead (FR-DEC-020); class B, bounded (FR-DEC-021).',
            max_length=4000,
        ),
    ]
    facts: Annotated[
        list[Fact],
        Field(
            description='The facts of the kind (FR-DEC-022), each framed by its zone (FR-DEC-023).'
        ),
    ]
    answers: Annotated[
        list[Answer],
        Field(
            description="One outcome line per answer the kind allows (FR-DEC-020); the ids an answer's `outcome` names."
        ),
    ]
    chat: Annotated[
        str | None,
        Field(
            description="The task's chat thread, by its cht_ id - 'Open the chat'; null when the run has no thread."
        ),
    ]
    also_sent_to: Annotated[
        list[core.Principal],
        Field(
            description="'Also sent to <names>' - the persons the card reached besides the mapped role (FR-DEC-009)."
        ),
    ]
    technical: Annotated[
        Technical,
        Field(description="The collapsed 'Technical details' block (FR-DEC-020)."),
    ]
    state: Annotated[
        DecisionsState,
        Field(
            description="The decision's state (FR-DEC-007); both tabs list open decisions only (FR-DEC-002)."
        ),
    ]
    opened_at: Annotated[
        AwareDatetime,
        Field(
            description="When the decision opened; the age is the client's subtraction from it."
        ),
    ]
    no_answer_deadline: Annotated[
        AwareDatetime | None,
        Field(
            description="The gate's auto-reject or the escalation timeout's deny, when the kind has one - shown on the card; null when the decision waits."
        ),
    ]
    answered: Annotated[
        AnswerRecord | None,
        Field(
            description='When the state is not open, who decided and when (FR-DEC-008); null while the decision is open. A decision denied by its timeout closes with the system its winner.'
        ),
    ]


class DecisionList(ContractModel):
    items: Annotated[
        list[Decision], Field(description="The page's decisions, each the card.")
    ]
    next_cursor: Annotated[
        core.NextCursor | None, Field(description='Opaque; null on the last page.')
    ]


class AnswerRequest(ContractModel):
    decision_version: Annotated[
        core.Version,
        Field(
            description='The version of the card this answer was shown; an older version is refused as stale (FR-DEC-007; CR-03).'
        ),
    ]
    outcome: Annotated[
        str,
        Field(
            description="The id of one of the card's answers - a string, not an enum: the answers are the workflow's per kind."
        ),
    ]
    text: Annotated[
        str | None,
        Field(
            description="The guidance (FR-DEC-009); required by the server where the answer's requires_text is true (FR-DEC-010), its lack a 422 - never the schema's required.",
            json_schema_extra={'x-kroker-nonnull': True},
            max_length=4000,
        ),
    ] = None
    thaw_tests: Annotated[
        bool | None,
        Field(
            description="Let the agent edit the locked tests - today's decide body carries it (gate.task); false by default.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = False


class Result(StrEnum):
    won = 'won'
    late = 'late'


class AnswerResult(ContractModel):
    result: Annotated[
        Result,
        Field(
            description='won - this answer took effect; late - another answer took it first, and this one is recorded.'
        ),
    ]
    winner: Annotated[
        AnswerRecord,
        Field(
            description="The record of the answer that took effect; the caller's own when result is won."
        ),
    ]


class DecisionsCode(StrEnum):
    decision_stale = 'decision_stale'
    idempotency_mismatch = 'idempotency_mismatch'


class Problem409Conflict(ContractModel):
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
        DecisionsCode,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class StateModel(StrEnum):
    not_measured = 'not_measured'
    measuring = 'measuring'
    measured = 'measured'
    applied = 'applied'
    dismissed = 'dismissed'


class DecisionsVerdict(StrEnum):
    helped = 'helped'
    hurt = 'hurt'
    no_observed_effect = 'no_observed_effect'
    confounded = 'confounded'


class DecisionsMetric(ContractModel):
    metric: Annotated[
        str, Field(description="The metric's name, as the benchmark spells it.")
    ]
    before: Annotated[
        float | None,
        Field(
            description='The metric before the change; null when the benchmark could not measure it.'
        ),
    ]
    after: Annotated[
        float | None,
        Field(
            description='The metric after the change; null when the benchmark could not measure it.'
        ),
    ]


class Proposal(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The proposal's address (CR-11): the convention's prp_ prefix over the shared DecisionRef's character class (F-T49-3).",
            pattern='^prp_[A-Za-z0-9_-]+$',
        ),
    ]
    project: Annotated[
        core.ProjectRef, Field(description='The project the retro pass ran for.')
    ]
    definition_change: Annotated[
        str,
        Field(
            description='The change by reference: one id under the identifier rule, pointing at the definition change applied through the draft path (FR-DEC-045) - never free text, never a list.',
            pattern='^\\S+$',
        ),
    ]
    now: Annotated[
        str,
        Field(
            description='The current behaviour, as the retro pass wrote it; class B at the frozen bound (F-T49-2).',
            max_length=4000,
            min_length=1,
            pattern='(?s).*\\S.*',
        ),
    ]
    proposed: Annotated[
        str,
        Field(
            description="The proposed change; class B at the frozen bound (F-T49-2). The list's title is its first line (F-T49-7).",
            max_length=4000,
            min_length=1,
            pattern='(?s).*\\S.*',
        ),
    ]
    why: Annotated[
        str,
        Field(
            description='Why the change is proposed; class B at the frozen bound (F-T49-2).',
            max_length=4000,
            min_length=1,
            pattern='(?s).*\\S.*',
        ),
    ]
    state: Annotated[
        StateModel,
        Field(
            description="The data model's five states: not_measured, measuring, measured, applied, dismissed. Closed - a state machine the data model draws."
        ),
    ]
    verdict: Annotated[
        DecisionsVerdict | None,
        Field(
            description="The measurement's verdict - FR-DEC-040's four words, snake_cased; required on the wire, null until the state is measured."
        ),
    ]
    metrics: Annotated[
        list[DecisionsMetric],
        Field(
            description='Before and after per metric (FR-DEC-041); required on the wire, empty until the state is measured.'
        ),
    ]
    measurement_run_id: Annotated[
        str | None,
        Field(
            description='The run that measures the proposal, set by measure (D10); null until then.'
        ),
    ]
    applied_version: Annotated[
        str | None,
        Field(
            description='The version apply created, by its ver_ id (D11; F-T49-10); null until applied.',
            pattern='^ver_[A-Za-z0-9_-]+$',
        ),
    ]
    dismissed_by: Annotated[
        core.Principal | None,
        Field(description='Who dismissed it (FR-DEC-043); null until dismissed.'),
    ]


class ProposalList(ContractModel):
    items: Annotated[
        list[Proposal],
        Field(
            description="The page's proposals, each the proposal whole (D9); the order is the server's."
        ),
    ]
    next_cursor: Annotated[
        core.NextCursor | None, Field(description='Opaque; null on the last page.')
    ]


class DecisionsCodeModel(StrEnum):
    scope_missing = 'scope_missing'
    csrf_rejected = 'csrf_rejected'


class Problem403RoleDenied(ContractModel):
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
        DecisionsCodeModel,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class DecisionsCodeModel1(StrEnum):
    proposal_closed = 'proposal_closed'
    idempotency_mismatch = 'idempotency_mismatch'


class Problem409MeasureConflict(ContractModel):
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
        DecisionsCodeModel1,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class DecisionsCodeModel2(StrEnum):
    proposal_not_measured = 'proposal_not_measured'
    proposal_closed = 'proposal_closed'
    idempotency_mismatch = 'idempotency_mismatch'


class Problem409ApplyConflict(ContractModel):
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
        DecisionsCodeModel2,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class DecisionsCodeModel3(StrEnum):
    proposal_closed = 'proposal_closed'


class Problem409DismissConflict(ContractModel):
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
        DecisionsCodeModel3,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]
