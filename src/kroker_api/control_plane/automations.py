# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field

from . import core, work


class WebhookTrigger(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    secret_ref: Annotated[
        str,
        Field(
            description="The reference of the webhook's signing secret - the name of a secret held in the data plane, whose value never reaches the control plane.",
            pattern='^(?:company/[a-z0-9][a-z0-9_-]*|project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*)$',
        ),
    ]
    connection: Annotated[
        core.Id11 | None,
        Field(
            description='The connection the sender is bound under, where the trigger needs one (FR-AUT-007).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class AutomationsKind(StrEnum):
    schedule = 'schedule'
    tracker = 'tracker'
    webhook = 'webhook'


class Tracker(StrEnum):
    linear = 'linear'
    github = 'github'
    slack = 'slack'
    sentry = 'sentry'


class Trigger(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Annotated[
        AutomationsKind,
        Field(
            description='The open set - a schedule, a tracker, a webhook; never a closed list (FR-AUT-003).'
        ),
    ]
    tracker: Annotated[
        Tracker | None,
        Field(
            description='The tracker a tracker-kind trigger listens to; it enters through the issue-intake step and needs a bound connection (FR-AUT-003) - go-live without one is refused (FR-AUT-007).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    schedule: Annotated[
        str | None,
        Field(
            description='A schedule-kind trigger\'s cadence in plain words - "Every Monday", "Every night" (FR-AUT-003).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    webhook: Annotated[
        WebhookTrigger | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class AutomationsKindModel(StrEnum):
    pipeline = 'pipeline'
    agent = 'agent'


class Action(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Annotated[AutomationsKindModel, Field(description='A pipeline, or a single agent.')]
    pipeline: Annotated[
        core.Id6 | None,
        Field(
            description="The pipeline the action runs, by its definition's id.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    agent: Annotated[
        core.Id8 | None,
        Field(
            description="The single agent the action runs, by its definition's id.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class AutomationsMode(StrEnum):
    shadow = 'shadow'
    live = 'live'


class Automation(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The automation's id (CONVENTIONS, ids) - the data model's own prefix.",
            pattern='^aut_',
        ),
    ]
    name: Annotated[
        str,
        Field(
            description="The automation's label - the person's own words for what it does (class B).",
            min_length=1,
            pattern='\\S',
        ),
    ]
    trigger: Annotated[
        Trigger,
        Field(
            description='What starts the automation (FR-AUT-003) - the envelope closed, its kind open: a schedule ("Every Monday", "Every night"), a tracker (Linear, GitHub, Slack, Sentry - each enters through the issue-intake step and needs a bound connection), a webhook.'
        ),
    ]
    action: Annotated[
        Action,
        Field(
            description='What runs - a pipeline or a single agent (FR-AUT-001), the kind the discriminator.'
        ),
    ]
    run_as: Annotated[
        str,
        Field(
            description='The run-as identity (FR-AUT-002) - the starting principal of every run the automation starts: a member, by her usr_ id, or the Kroker service, the principal kroker.',
            pattern='^(usr_|kroker$)',
        ),
    ]
    budget_owner: Annotated[
        str,
        Field(
            description='The budget owner, a member by her usr_ id - a MUST (FR-AUT-001); go-live requires she is a member of the project (FR-AUT-007).',
            pattern='^usr_',
        ),
    ]
    mode: Annotated[
        AutomationsMode,
        Field(
            description="Shadow - a run is recorded and nothing is posted, no decision opens, the route is not changed (AS-EXIT3-02); live - a run starts for real (AS-EXIT3-03). Shadow on create (FR-AUT-001); the DDL's own CHECK."
        ),
    ]
    enabled: Annotated[
        bool,
        Field(
            description="The switch (FR-AUT-005) - off stops new starts and keeps open items running; on by the DDL's own default."
        ),
    ]
    etag: Annotated[
        str,
        Field(
            description="The automation's ETag - the update's and the enabled's If-Match take it; each of the two advances it."
        ),
    ]


class AutomationPage(ContractModel):
    items: Annotated[list[Automation], Field(description="The page's automations.")]
    page: Annotated[
        core.PageInfo,
        Field(
            description='The cursor (CONVENTIONS, lists) - next_cursor is null on the last page.'
        ),
    ]


class KindModel1(StrEnum):
    schedule = 'schedule'
    tracker = 'tracker'
    webhook = 'webhook'


class KindModel2(StrEnum):
    pipeline = 'pipeline'
    agent = 'agent'


class AutomationCreate(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        str,
        Field(
            description="The automation's label - the person's own words for what it does (class B).",
            min_length=1,
            pattern='\\S',
        ),
    ]
    trigger: Annotated[
        Trigger,
        Field(
            description='What starts the automation (FR-AUT-003) - the envelope closed, its kind open: a schedule ("Every Monday", "Every night"), a tracker (Linear, GitHub, Slack, Sentry - each enters through the issue-intake step and needs a bound connection), a webhook.'
        ),
    ]
    action: Annotated[
        Action,
        Field(
            description='What runs - a pipeline or a single agent (FR-AUT-001), the kind the discriminator.'
        ),
    ]
    run_as: Annotated[
        str,
        Field(
            description='The run-as identity (FR-AUT-002) - the starting principal of every run the automation starts: a member, by her usr_ id, or the Kroker service, the principal kroker.',
            pattern='^(usr_|kroker$)',
        ),
    ]
    budget_owner: Annotated[
        str,
        Field(
            description='The budget owner, a member by her usr_ id - a MUST (FR-AUT-001); go-live requires she is a member of the project (FR-AUT-007).',
            pattern='^usr_',
        ),
    ]


class KindModel3(StrEnum):
    schedule = 'schedule'
    tracker = 'tracker'


class TriggerModel(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Annotated[
        KindModel3,
        Field(
            description='The open set - a schedule, a tracker, a webhook; never a closed list (FR-AUT-003).'
        ),
    ]
    tracker: Annotated[
        Tracker | None,
        Field(
            description='The tracker a tracker-kind trigger listens to; it enters through the issue-intake step and needs a bound connection (FR-AUT-003) - go-live without one is refused (FR-AUT-007).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    schedule: Annotated[
        str | None,
        Field(
            description='A schedule-kind trigger\'s cadence in plain words - "Every Monday", "Every night" (FR-AUT-003).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class AutomationTemplate(ContractModel):
    name: Annotated[
        str,
        Field(
            description="The card's label - the person's own words (class B).",
            min_length=1,
            pattern='\\S',
        ),
    ]
    trigger: Annotated[
        TriggerModel,
        Field(
            description='What starts the automation (FR-AUT-003) - the envelope closed, its kind open: a schedule ("Every Monday", "Every night"), a tracker (Linear, GitHub, Slack, Sentry - each enters through the issue-intake step and needs a bound connection), a webhook.'
        ),
    ]
    description: Annotated[
        str | None,
        Field(
            description="The card's one line - what an automation created from the template does.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class AutomationTemplatePage(ContractModel):
    items: Annotated[
        list[AutomationTemplate], Field(description="The page's template cards.")
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description='The cursor (CONVENTIONS, lists) - next_cursor is null on the last page.'
        ),
    ]


class KindModel4(StrEnum):
    schedule = 'schedule'
    tracker = 'tracker'
    webhook = 'webhook'


class TriggerModel1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Annotated[
        KindModel4,
        Field(
            description='The open set - a schedule, a tracker, a webhook; never a closed list (FR-AUT-003).'
        ),
    ]
    tracker: Annotated[
        Tracker | None,
        Field(
            description='The tracker a tracker-kind trigger listens to; it enters through the issue-intake step and needs a bound connection (FR-AUT-003) - go-live without one is refused (FR-AUT-007).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    schedule: Annotated[
        str | None,
        Field(
            description='A schedule-kind trigger\'s cadence in plain words - "Every Monday", "Every night" (FR-AUT-003).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    webhook: Annotated[
        WebhookTrigger | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class KindModel5(StrEnum):
    pipeline = 'pipeline'
    agent = 'agent'


class AutomationPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        str | None,
        Field(
            description="The automation's label - the person's own words for what it does (class B).",
            json_schema_extra={'x-kroker-nonnull': True},
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    trigger: Annotated[
        TriggerModel1 | None,
        Field(
            description='What starts the automation (FR-AUT-003) - the envelope closed, its kind open: a schedule ("Every Monday", "Every night"), a tracker (Linear, GitHub, Slack, Sentry - each enters through the issue-intake step and needs a bound connection), a webhook.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    action: Annotated[
        Action | None,
        Field(
            description='What runs - a pipeline or a single agent (FR-AUT-001), the kind the discriminator.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    run_as: Annotated[
        str | None,
        Field(
            description='The run-as identity (FR-AUT-002) - the starting principal of every run the automation starts: a member, by her usr_ id, or the Kroker service, the principal kroker.',
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^(usr_|kroker$)',
        ),
    ] = None
    budget_owner: Annotated[
        str | None,
        Field(
            description='The budget owner, a member by her usr_ id - a MUST (FR-AUT-001); go-live requires she is a member of the project (FR-AUT-007).',
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^usr_',
        ),
    ] = None


class AutomationEnabledPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    enabled: Annotated[
        bool,
        Field(
            description='The switch to set - false stops new starts and keeps open items running (FR-AUT-005).'
        ),
    ]


class AutomationRunPage(ContractModel):
    items: Annotated[
        list[work.RunCardModel1],
        Field(description="The page's runs - the work's RunCards."),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description='The cursor (CONVENTIONS, lists) - next_cursor is null on the last page.'
        ),
    ]
