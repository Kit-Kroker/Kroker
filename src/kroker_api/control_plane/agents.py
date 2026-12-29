# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel

from . import core


class AgentsScope(StrEnum):
    instance = 'instance'
    project = 'project'


class Runtime(StrEnum):
    builtin = 'builtin'
    harness = 'harness'


class AgentsLive(ContractModel):
    version: Annotated[str, Field(pattern='^ver_')]
    moved_at: AwareDatetime


class AgentsDraft(ContractModel):
    base_version: Annotated[str, Field(pattern='^ver_')]
    etag: str


class Agent(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The agent definition's id (CONVENTIONS, ids) - the DDL's own kind agent.",
            pattern='^def_',
        ),
    ]
    name: Annotated[
        str,
        Field(
            description="Lowercase letters, digits and hyphens - the picker's name (FR-AGD-001). Unique is the server's; a breach is 422.",
            pattern='^[a-z0-9][a-z0-9-]*$',
        ),
    ]
    scope: Annotated[
        AgentsScope,
        Field(
            description="One live pointer per definition and scope (FR-AGD-004) - the instance's own or the project's override."
        ),
    ]
    template: Annotated[
        str,
        Field(
            description='The template chip (FR-AGD-002) - the built-in the agent was cut from.',
            pattern='^[a-z][a-z0-9-]*$',
        ),
    ]
    runtime: Annotated[
        Runtime,
        Field(
            description='The runtime chip (FR-AGD-002) - Kroker runs the loop, or the harness runs its own.'
        ),
    ]
    saved_by: Annotated[
        str,
        Field(
            description='The person who saved it; the audit entry records the same.',
            pattern='^usr_',
        ),
    ]
    saved_at: AwareDatetime
    live: Annotated[
        AgentsLive | None,
        Field(
            description="The live pointer - the version new runs pin; null until the definition's first publish."
        ),
    ]
    draft: Annotated[
        AgentsDraft | None,
        Field(
            description="The draft when one is open (FR-AGD-008) - the S mark's stateful link; null when none."
        ),
    ] = None
    measurement_id: Annotated[
        core.Id3 | None,
        Field(
            description='The measurement that published the live version; present when the version was published by a measurement, absent for an unmeasured publish (CR-12; the 0637 precedent).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class AgentList(ContractModel):
    items: Annotated[
        list[Agent],
        Field(
            description="The agent definitions in their groups' order (FR-AGD-001) - Check, then Write, then Change code."
        ),
    ]
    next_cursor: core.NextCursor | None


class AgentCreateRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        str,
        Field(
            description='Lowercase letters, digits and hyphens; a breach is 422 (FR-AGD-001).',
            pattern='^[a-z0-9][a-z0-9-]*$',
        ),
    ]
    template: Annotated[
        str,
        Field(
            description='The built-in the agent is cut from.',
            pattern='^[a-z][a-z0-9-]*$',
        ),
    ]


class AgentsSource(StrEnum):
    company = 'company'
    instance = 'instance'
    project = 'project'
    role_file = 'role_file'
    agent = 'agent'
    edited = 'edited'


class FieldModel(ContractModel):
    name: Annotated[
        str,
        Field(
            description="The field's own name (v14 8.3).", pattern='^[a-z][a-z0-9_]*$'
        ),
    ]
    value: Annotated[
        Any,
        Field(
            description="The field's effective value; the field's own type is the field's."
        ),
    ]
    source: Annotated[
        AgentsSource,
        Field(
            description='Where the effective value comes from (FR-AGD-004) - company or instance, project, role file, agent, or an edit.'
        ),
    ]
    reset: Annotated[
        str | None,
        Field(
            description='Offered on an edited field - what it resets to (AS-FAC-09).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Rule(StrEnum):
    change_code_by_kroker = 'change_code_by_kroker'
    check_write_harness = 'check_write_harness'
    files_write_change_code = 'files_write_change_code'
    system_prompt_editable = 'system_prompt_editable'
    escalate = 'escalate'


class Verdicts(StrEnum):
    allow = 'allow'
    deny = 'deny'


class RuleModel(ContractModel):
    rule: Annotated[
        Rule, Field(description='The rule (FR-AGD-006) - one mapping per rule.')
    ]
    verdicts: Annotated[
        dict[str, Verdicts],
        Field(
            description="The rule's verdict per principal or harness; escalate shows deny on OpenCode (AS-FAC-12)."
        ),
    ]


class WhatWillRunEnum(StrEnum):
    same_family_as_dev = 'same_family_as_dev'
    thin_prompt = 'thin_prompt'
    no_eval_cases = 'no_eval_cases'
    cursor_enforces_no_access_rules = 'cursor_enforces_no_access_rules'
    opencode_cannot_ask_a_person = 'opencode_cannot_ask_a_person'
    no_budget = 'no_budget'


class AgentConfig(ContractModel):
    agent: core.Id8
    fields: Annotated[
        list[FieldModel],
        Field(
            description='Every field of v14 8.3 not marked planned, each with its effective value and its source (AS-FAC-09).'
        ),
    ]
    rules: Annotated[
        list[RuleModel],
        Field(
            description='The rule set (FR-AGD-006), one mapping per rule: Change code cannot be run by Kroker; Check and Write cannot be a harness; Files write only for Change code; the system prompt is not editable for dev, test, devops; escalate renders as deny on a harness that cannot ask a person (AS-FAC-12).'
        ),
    ]
    what_will_run: Annotated[
        list[WhatWillRunEnum],
        Field(
            description='The checks before publishing (FR-AGD-007) - what a run of the effective configuration will run.'
        ),
    ]


class Change(ContractModel):
    field: Annotated[
        str,
        Field(
            description='The field the change writes (v14 8.3).',
            pattern='^[a-z][a-z0-9_]*$',
        ),
    ]
    value: Annotated[
        Any,
        Field(
            description="The value the change writes; the field's own type is the field's."
        ),
    ]


class AgentDraft(ContractModel):
    base_version: Annotated[
        str,
        Field(description='The version the draft was opened from.', pattern='^ver_'),
    ]
    scope: Annotated[
        AgentsScope | None,
        Field(
            description="The override the draft edits (FR-AGD-005) - the instance's own or the project's.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    changes: Annotated[
        list[Change],
        Field(
            description='The structured changes to apply - versioned by content address when published (FR-AGD-005).'
        ),
    ]
    etag: Annotated[
        str,
        Field(
            description="The draft's ETag - the update's and the discard's If-Match."
        ),
    ]


class AgentDraftPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    changes: Annotated[
        list[Change], Field(description='The structured changes to apply.')
    ]


class AgentVersion(ContractModel):
    id: Annotated[str, Field(pattern='^ver_')]
    content_sha: Annotated[
        str | None,
        Field(
            description='The digest of the saved definition - the version is content-addressed.',
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^[0-9a-f]{64}$',
        ),
    ] = None
    saved_by: Annotated[
        str,
        Field(
            description='The person who saved it; the audit entry records the same.',
            pattern='^usr_',
        ),
    ]
    saved_at: AwareDatetime
    changed: Annotated[
        str | None,
        Field(
            description="What changed - the history's own column.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    runs: Annotated[
        int | None,
        Field(
            description='The runs this version served.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    completed_percent: Annotated[
        int | None,
        Field(
            description="The runs' completed percent - the history's own column.",
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
            le=100,
        ),
    ] = None
    live: Annotated[
        bool,
        Field(
            description="Whether this version is the definition's live pointer; a non-live row offers Make live."
        ),
    ]
    measurement_id: Annotated[
        core.Id3 | None,
        Field(
            description='The measurement this version was published by; absent when it was published unmeasured or saved another way.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class AgentVersionList(ContractModel):
    items: Annotated[
        list[AgentVersion], Field(description='The versions, newest first.')
    ]
    next_cursor: core.NextCursor | None


class SetAgentLiveRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: Annotated[core.Id7, Field(description='The version to make live.')]


class AgentPublishRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    measurement_id: Annotated[
        core.Id3,
        Field(
            description="The measurement the draft publishes by; its id IS the benchmark run's own, no new prefix (CR-12). A measurement already published answers 200 with that version again - no second version is made.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ]
    unmeasured: Annotated[
        Literal[True] | None,
        Field(
            description='Publish without a measurement, confirmed; the audit records it.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class AgentPublishRequestModel(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    measurement_id: Annotated[
        core.Id3 | None,
        Field(
            description="The measurement the draft publishes by; its id IS the benchmark run's own, no new prefix (CR-12). A measurement already published answers 200 with that version again - no second version is made.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    unmeasured: Annotated[
        Literal[True],
        Field(
            description='Publish without a measurement, confirmed; the audit records it.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ]


class AgentPublishRequestModel1(
    RootModel[AgentPublishRequest | AgentPublishRequestModel]
):
    root: AgentPublishRequest | AgentPublishRequestModel


class AgentsVerdict(StrEnum):
    same = 'same'
    better = 'better'
    worse = 'worse'


class AgentsRun(ContractModel):
    run: Annotated[
        core.Id3,
        Field(description='The run whose stored inputs the draft was replayed on.'),
    ]
    verdict: Annotated[
        AgentsVerdict,
        Field(description="The replay's verdict against the run's own outcome."),
    ]
    detail: Annotated[
        str, Field(description="The replay's detail - what differed, if anything.")
    ]


class AgentDryRunResult(ContractModel):
    runs: Annotated[
        list[AgentsRun],
        Field(
            description='One entry per stored run of the project (FR-BLD-005) - read-only, the last 5.'
        ),
    ]


class Detail(ContractModel):
    version: Annotated[str, Field(description='The version as the adapter reports it.')]
    pinned: Annotated[
        bool,
        Field(
            description='The version pinned by runs like definitions, or free-floating.'
        ),
    ]
    rule_layers: Annotated[
        list[str],
        Field(
            description="The rule layers in effect for this harness - native rules, hook rules, the company's."
        ),
    ]


class UsedByItem(RootModel[str]):
    root: Annotated[str, Field(pattern='^usr_')]


class Benchmark(ContractModel):
    adapter: Annotated[bool, Field(description="The harness's adapter is present.")]
    verified_case: Annotated[
        bool, Field(description='One benchmark case has passed with it.')
    ]


class Harness(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The harness's own id - never a second id family minted where a standing one serves (F-T50-1 standing).",
            pattern='^har_',
        ),
    ]
    name: Annotated[
        str, Field(description="The harness's display name, as the catalog shows it.")
    ]
    detail: Annotated[
        Detail,
        Field(
            description='The Detail (FR-HRN-001) - version, pinned or not, rule layers.'
        ),
    ]
    limits_access: Annotated[
        bool,
        Field(
            description='Limits access - one of the four controls Kroker keeps (FR-HRN-001).'
        ),
    ]
    asks_a_person: Annotated[
        bool,
        Field(
            description='Asks a person - one of the four controls Kroker keeps (FR-HRN-001).'
        ),
    ]
    session_visible: Annotated[
        bool,
        Field(
            description='Session visible - one of the four controls Kroker keeps (FR-HRN-001).'
        ),
    ]
    counts_cost: Annotated[
        bool,
        Field(
            description='Counts cost - one of the four controls Kroker keeps (FR-HRN-001).'
        ),
    ]
    status: Annotated[
        str,
        Field(
            description="The entry's status - installed, or registry (a registry entry is not selectable until installed, FR-HRN-003); a harness the company's strict containment refuses shows the refusal itself (FR-HRN-002)."
        ),
    ]
    used_by: Annotated[
        list[UsedByItem],
        Field(description='The users (FR-HRN-001) - who runs on this harness.'),
    ]
    benchmark: Annotated[
        Benchmark,
        Field(
            description="The install's own ground (FR-HRN-003) - install = the adapter present and one verified benchmark case; a registry entry is not selectable until both hold."
        ),
    ]


class HarnessList(ContractModel):
    items: Annotated[
        list[Harness],
        Field(
            description='The catalog (FR-HRN-003) - the installed harnesses first, each showing what Kroker controls (FR-HRN-001), then the registry of known coding agents.'
        ),
    ]
    next_cursor: core.NextCursor | None


class AgentsMode(StrEnum):
    step = 'step'
    agent = 'agent'
    automation = 'automation'


class BuilderSessionStartRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    mode: Annotated[
        AgentsMode,
        Field(
            description='The mode to open the session in; a mode not of the three is 422.'
        ),
    ]
    agent_id: core.Id8


class BuilderSession(ContractModel):
    id: Annotated[str, Field(description="The session's own id.", pattern='^bld_')]
    mode: Annotated[
        AgentsMode,
        Field(
            description="The builder's mode (FR-BLD-001) - step, agent or automation; a mode not of the three is 422."
        ),
    ]
    agent_id: core.Id8
    draft: AgentDraft
    created_by: Annotated[
        str, Field(description='The person who opened the session.', pattern='^usr_')
    ]
    created_at: AwareDatetime


class BuilderMessageRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    text: Annotated[
        str,
        Field(
            description="The person's words to the builder - the message's text the one class-B field of this task's (the chat's own form).",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]


class AgentsKind(StrEnum):
    person = 'person'


class BuilderMessage(ContractModel):
    id: Annotated[str, Field(description="The message's own id.", pattern='^msg_')]
    session_id: Annotated[
        str, Field(description='The session the message belongs to.', pattern='^bld_')
    ]
    kind: Annotated[
        AgentsKind,
        Field(
            description="The poster - a person; the model's answers are the events plane's, never this response's."
        ),
    ]
    principal: core.Principal
    text: Annotated[
        str,
        Field(
            description="The person's words.",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    created_at: AwareDatetime
