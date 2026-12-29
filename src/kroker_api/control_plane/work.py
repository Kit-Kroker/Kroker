# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import Enum, IntEnum, StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel

from . import core, decisions


class ChainMode(RootModel[Literal['chain']]):
    root: Annotated[
        Literal['chain'],
        Field(
            description="The chain mode - core's RunMode narrowed to its one literal (Part G (H))."
        ),
    ]


class SwarmMode(RootModel[Literal['swarm']]):
    root: Annotated[
        Literal['swarm'],
        Field(
            description="The swarm mode - core's RunMode narrowed to its one literal (Part G (H))."
        ),
    ]


class WorkSource(StrEnum):
    console = 'console'
    chat = 'chat'
    cli = 'cli'
    linear = 'linear'
    github = 'github'
    slack = 'slack'
    sentry = 'sentry'
    agent = 'agent'
    benchmark = 'benchmark'
    automation = 'automation'


class Outcome(StrEnum):
    running = 'running'
    queued = 'queued'
    completed = 'completed'
    failed = 'failed'
    rejected = 'rejected'
    escalated = 'escalated'


class RunCard(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The run's id - today's workflow id, never a second id (CR-01; F-T50-1); typed once, named by $ref everywhere else.",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    project: Annotated[core.ProjectRef, Field(description="The run's project.")]
    mode: Annotated[
        ChainMode, Field(description='How the run executes: a chain or a swarm.')
    ]
    source: Annotated[
        WorkSource,
        Field(
            description="Where the run was started - FR-WRK-002's open set, snake_cased."
        ),
    ]
    outcome: Annotated[
        Outcome,
        Field(
            description="FR-WRK-005's open set; always set - running and queued are outcomes."
        ),
    ]
    external_reference: Annotated[
        str | None,
        Field(
            description="The integration's own reference - a tracker issue, an error event, a chat thread; null where there is none (FR-WRK-002)."
        ),
    ]
    title: Annotated[
        str,
        Field(
            description="The work item's title; absent at the start, the server derives it from the goal's first line.",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    where: Annotated[
        list[str],
        Field(
            description='The current node ids, or the result string (FR-WRK-005: Where / reason); empty when final.'
        ),
    ]
    graph_sha: Annotated[
        str | None,
        Field(
            description="The pinned graph's digest (E-77); null for a run with no graph - a legacy run.",
            pattern='^[0-9a-f]{40}$',
        ),
    ]
    graph_name: Annotated[
        str | None,
        Field(
            description='A shipped graph name when the digest matches one; null otherwise.'
        ),
    ]
    started_by: Annotated[
        core.Principal, Field(description='The starting principal (FR-WRK-002).')
    ]
    started_at: Annotated[AwareDatetime, Field(description='When the run started.')]
    ended_at: Annotated[
        AwareDatetime | None, Field(description='When it ended; null while it runs.')
    ]
    elapsed_s: Annotated[
        float,
        Field(description="Seconds since the start, or the run's length when final."),
    ]
    cost_usd: Annotated[
        float | None,
        Field(
            description="The run's cost so far; null is unpriced - never 0 (FR-WRK-006)."
        ),
    ]
    budget_usd: Annotated[
        float | None,
        Field(description='The spending limit; null for no limit (FR-WRK-011).'),
    ]
    needs_me: Annotated[
        bool,
        Field(description='A decision waits for the caller (FR-WRK-003: Needs you).'),
    ]
    waiting_on: Annotated[
        str | None,
        Field(
            description="The waiting decision's or holder's name (FR-RUN-001, FR-SWM-037); null when nothing waits."
        ),
    ]
    rerun_of: Annotated[
        core.Id3 | None,
        Field(
            description='The run this one re-runs, by its id (FR-WRK-001; CR-01); null for a first run.'
        ),
    ]


class RunCardModel(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The run's id - today's workflow id, never a second id (CR-01; F-T50-1); typed once, named by $ref everywhere else.",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    project: Annotated[core.ProjectRef, Field(description="The run's project.")]
    mode: Annotated[
        SwarmMode, Field(description='How the run executes: a chain or a swarm.')
    ]
    source: Annotated[
        WorkSource,
        Field(
            description="Where the run was started - FR-WRK-002's open set, snake_cased."
        ),
    ]
    outcome: Annotated[
        Outcome,
        Field(
            description="FR-WRK-005's open set; always set - running and queued are outcomes."
        ),
    ]
    external_reference: Annotated[
        str | None,
        Field(
            description="The integration's own reference - a tracker issue, an error event, a chat thread; null where there is none (FR-WRK-002)."
        ),
    ]
    title: Annotated[
        str,
        Field(
            description="The work item's title; absent at the start, the server derives it from the goal's first line.",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    where: Annotated[
        list[str],
        Field(
            description='The current node ids, or the result string (FR-WRK-005: Where / reason); empty when final.'
        ),
    ]
    graph_sha: Annotated[
        str | None,
        Field(
            description="The pinned graph's digest (E-77); null for a run with no graph - a legacy run.",
            pattern='^[0-9a-f]{40}$',
        ),
    ]
    graph_name: Annotated[
        str | None,
        Field(
            description='A shipped graph name when the digest matches one; null otherwise.'
        ),
    ]
    started_by: Annotated[
        core.Principal, Field(description='The starting principal (FR-WRK-002).')
    ]
    started_at: Annotated[AwareDatetime, Field(description='When the run started.')]
    ended_at: Annotated[
        AwareDatetime | None, Field(description='When it ended; null while it runs.')
    ]
    elapsed_s: Annotated[
        float,
        Field(description="Seconds since the start, or the run's length when final."),
    ]
    cost_usd: Annotated[
        float | None,
        Field(
            description="The run's cost so far; null is unpriced - never 0 (FR-WRK-006)."
        ),
    ]
    budget_usd: Annotated[
        float | None,
        Field(description='The spending limit; null for no limit (FR-WRK-011).'),
    ]
    needs_me: Annotated[
        bool,
        Field(description='A decision waits for the caller (FR-WRK-003: Needs you).'),
    ]
    waiting_on: Annotated[
        str | None,
        Field(
            description="The waiting decision's or holder's name (FR-RUN-001, FR-SWM-037); null when nothing waits."
        ),
    ]
    rerun_of: Annotated[
        core.Id3 | None,
        Field(
            description='The run this one re-runs, by its id (FR-WRK-001; CR-01); null for a first run.'
        ),
    ]
    criteria_verified: Annotated[
        int, Field(description="A swarm's verified criteria (FR-SWM-037).", ge=0)
    ]
    criteria_total: Annotated[
        int, Field(description="A swarm's criteria count (FR-SWM-037).", ge=0)
    ]
    claims_used: Annotated[
        int, Field(description="A swarm's claims taken (FR-SWM-037).", ge=0)
    ]
    claims_max: Annotated[
        int, Field(description="A swarm's claims bound (FR-SWM-037).", ge=0)
    ]
    agents_active: Annotated[
        int, Field(description="A swarm's active agents (FR-SWM-037).", ge=0)
    ]


class RunCardModel1(RootModel[RunCard | RunCardModel]):
    root: Annotated[
        RunCard | RunCardModel,
        Field(
            description="A run as the Work list shows it (FR-WRK-003): the projection, not the run whole - a union by mode, the shared nineteen and the mode's branch."
        ),
    ]


class RunList(ContractModel):
    items: Annotated[
        list[RunCardModel1],
        Field(description="The page's cards; the order is the server's."),
    ]
    next_cursor: Annotated[
        core.NextCursor | None, Field(description='Opaque; null on the last page.')
    ]


class StartRunRequest(ContractModel):
    project: Annotated[
        core.Id4,
        Field(
            description="The run's project, by its prj_ id - the shared ProjectRef's id row by $ref, never retyped."
        ),
    ]
    mode: Annotated[
        ChainMode, Field(description="chain or swarm - the union's discriminator.")
    ]
    goal: Annotated[
        str,
        Field(
            description='What should the factory build? (FR-WRK-010) - free text or an issue link; required and never blank (AS-WRK-02).',
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    title: Annotated[
        str | None,
        Field(
            description="The work item's title; optional - absent, the server derives it from the goal's first line.",
            json_schema_extra={'x-kroker-nonnull': True},
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    source: Annotated[
        WorkSource | None,
        Field(
            description="The caller's own surface (FR-WRK-002); absent means console (F-T50-5).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    external_reference: Annotated[
        str | None,
        Field(
            description="The integration's own reference, when the start came from one.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    rerun_of: Annotated[
        core.Id3 | None,
        Field(
            description='The run this start re-runs, by its id (FR-WRK-001; CR-08); optional, null on the wire for a first run.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class StartRunRequestModel(ContractModel):
    project: Annotated[
        core.Id4,
        Field(
            description="The run's project, by its prj_ id - the shared ProjectRef's id row by $ref, never retyped."
        ),
    ]
    mode: Annotated[
        SwarmMode, Field(description="chain or swarm - the union's discriminator.")
    ]
    goal: Annotated[
        str,
        Field(
            description='What should the factory build? (FR-WRK-010) - free text or an issue link; required and never blank (AS-WRK-02).',
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    title: Annotated[
        str | None,
        Field(
            description="The work item's title; optional - absent, the server derives it from the goal's first line.",
            json_schema_extra={'x-kroker-nonnull': True},
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    source: Annotated[
        WorkSource | None,
        Field(
            description="The caller's own surface (FR-WRK-002); absent means console (F-T50-5).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    external_reference: Annotated[
        str | None,
        Field(
            description="The integration's own reference, when the start came from one.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    rerun_of: Annotated[
        core.Id3 | None,
        Field(
            description='The run this start re-runs, by its id (FR-WRK-001; CR-08); optional, null on the wire for a first run.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class StartRunRequestModel1(RootModel[StartRunRequest | StartRunRequestModel]):
    root: Annotated[
        StartRunRequest | StartRunRequestModel,
        Field(
            description="The fields every start shares, chain or swarm (D10) - a union by mode: the shared seven and the mode's branch."
        ),
    ]


class WorkPipeline(StrEnum):
    triage = 'triage'
    default = 'default'
    default_research = 'default-research'
    seeded = 'seeded'


class WorkPolicy(StrEnum):
    always_asks = 'always_asks'
    asks_if_unsure = 'asks_if_unsure'
    does_not_stop = 'does_not_stop'


class WorkDecidingRole(StrEnum):
    owner = 'owner'
    tech_lead = 'tech_lead'
    product_owner = 'product_owner'
    developer = 'developer'
    designer = 'designer'
    qa = 'qa'
    viewer = 'viewer'


class GateOverride(ContractModel):
    gate: Annotated[str, Field(description="The gate's name.")]
    policy: Annotated[
        WorkPolicy, Field(description='The policy applied to this run only (FR-WRK-014).')
    ]
    threshold_pct: Annotated[
        float | None,
        Field(
            description='The threshold a policy asks at.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    deciding_role: Annotated[
        WorkDecidingRole, Field(description='The role that decides at the gate.')
    ]


class ChainStartRequest(ContractModel):
    project: Annotated[
        core.Id4,
        Field(
            description="The run's project, by its prj_ id - the shared ProjectRef's id row by $ref, never retyped."
        ),
    ]
    mode: ChainMode
    goal: Annotated[
        str,
        Field(
            description='What should the factory build? (FR-WRK-010) - free text or an issue link; required and never blank (AS-WRK-02).',
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    title: Annotated[
        str | None,
        Field(
            description="The work item's title; optional - absent, the server derives it from the goal's first line.",
            json_schema_extra={'x-kroker-nonnull': True},
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    source: Annotated[
        WorkSource | None,
        Field(
            description="The caller's own surface (FR-WRK-002); absent means console (F-T50-5).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    external_reference: Annotated[
        str | None,
        Field(
            description="The integration's own reference, when the start came from one.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    rerun_of: Annotated[
        core.Id3 | None,
        Field(
            description='The run this start re-runs, by its id (FR-WRK-001; CR-08); optional, null on the wire for a first run.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    pipeline: Annotated[
        WorkPipeline | None,
        Field(
            description='triage (Let Kroker pick - the default), default (Standard), default-research (Research first), seeded (Code only).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    budget_usd: Annotated[
        float | None,
        Field(
            description="The spending limit - null for no limit, else $10 or $20 (FR-WRK-011); the budget gate's pauses are its own (T011)."
        ),
    ] = None
    gate_overrides: Annotated[
        list[GateOverride] | None,
        Field(
            description='Gate policies for this run only (FR-WRK-014, conditional: F-T50-6).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Criterion(RootModel[str]):
    root: Annotated[
        str,
        Field(
            description='One criterion of done.',
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]


class Template(StrEnum):
    standard = 'standard'
    lean = 'lean'
    research_heavy = 'research_heavy'


class Entry(ContractModel):
    role: Annotated[str, Field(description='Can do - the role the entry covers.')]
    agent: Annotated[str, Field(description='The agent, by its id.')]


class Roster(ContractModel):
    template: Annotated[
        Template, Field(description='One of the three templates (FR-SWM-001).')
    ]
    entries: Annotated[
        list[Entry] | None,
        Field(
            description='Can do / Agent pairs (FR-SWM-002).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class BudgetUsd(IntEnum):
    integer_20 = 20
    integer_40 = 40
    integer_80 = 80


class MaxClaims(IntEnum):
    integer_20 = 20
    integer_30 = 30
    integer_60 = 60


class WallClockH(IntEnum):
    integer_2 = 2
    integer_4 = 4
    integer_8 = 8


class Bounds(ContractModel):
    budget_usd: Annotated[
        BudgetUsd, Field(description='The spending bound, in dollars (FR-SWM-001).')
    ]
    max_claims: Annotated[MaxClaims, Field(description='The claims bound.')]
    wall_clock_h: Annotated[
        WallClockH, Field(description='The wall-clock bound, in hours.')
    ]


class Join(StrEnum):
    internal_only = 'internal_only'
    also_connected_agents = 'also_connected_agents'


class SwarmStartRequest(ContractModel):
    project: Annotated[
        core.Id4,
        Field(
            description="The run's project, by its prj_ id - the shared ProjectRef's id row by $ref, never retyped."
        ),
    ]
    mode: SwarmMode
    goal: Annotated[
        str,
        Field(
            description='What should the factory build? (FR-WRK-010) - free text or an issue link; required and never blank (AS-WRK-02).',
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    title: Annotated[
        str | None,
        Field(
            description="The work item's title; optional - absent, the server derives it from the goal's first line.",
            json_schema_extra={'x-kroker-nonnull': True},
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ] = None
    source: Annotated[
        WorkSource | None,
        Field(
            description="The caller's own surface (FR-WRK-002); absent means console (F-T50-5).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    external_reference: Annotated[
        str | None,
        Field(
            description="The integration's own reference, when the start came from one.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    rerun_of: Annotated[
        core.Id3 | None,
        Field(
            description='The run this start re-runs, by its id (FR-WRK-001; CR-08); optional, null on the wire for a first run.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    criteria: Annotated[
        list[Criterion],
        Field(description='At least one criterion (FR-SWM-001).', min_length=1),
    ]
    roster: Annotated[
        Roster | None,
        Field(description='The roster.', json_schema_extra={'x-kroker-nonnull': True}),
    ] = None
    bounds: Annotated[
        Bounds, Field(description="The swarm's three bounds (FR-SWM-001).")
    ]
    join: Annotated[
        Join | None,
        Field(
            description='Who may join (FR-SWM-001; AS-EXIT4-01).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class WorkState(StrEnum):
    running = 'running'
    waiting_on_you = 'waiting_on_you'
    paused_on_brain_edit = 'paused_on_brain_edit'
    at_merge_gate = 'at_merge_gate'
    waiting_on_tech_lead = 'waiting_on_tech_lead'
    completed = 'completed'
    merged = 'merged'
    starting = 'starting'


class Progress(ContractModel):
    done: Annotated[int, Field(description='The nodes done.', ge=0)]
    total: Annotated[int, Field(description='The nodes the graph holds.', ge=0)]


class ChainRun(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The run's id - today's workflow id, never a second id (CR-01; F-T50-1); typed once, named by $ref everywhere else.",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    project: Annotated[core.ProjectRef, Field(description="The run's project.")]
    mode: Literal['chain']
    source: Annotated[
        WorkSource,
        Field(
            description="Where the run was started - FR-WRK-002's open set, snake_cased."
        ),
    ]
    outcome: Annotated[
        Outcome,
        Field(
            description="FR-WRK-005's open set; always set - running and queued are outcomes."
        ),
    ]
    external_reference: Annotated[
        str | None,
        Field(
            description="The integration's own reference - a tracker issue, an error event, a chat thread; null where there is none (FR-WRK-002)."
        ),
    ]
    title: Annotated[
        str,
        Field(
            description="The work item's title; absent at the start, the server derives it from the goal's first line.",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    where: Annotated[
        list[str],
        Field(
            description='The current node ids, or the result string (FR-WRK-005: Where / reason); empty when final.'
        ),
    ]
    graph_sha: Annotated[
        str | None,
        Field(
            description="The pinned graph's digest (E-77); null for a run with no graph - a legacy run.",
            pattern='^[0-9a-f]{40}$',
        ),
    ]
    graph_name: Annotated[
        str | None,
        Field(
            description='A shipped graph name when the digest matches one; null otherwise.'
        ),
    ]
    started_by: Annotated[
        core.Principal, Field(description='The starting principal (FR-WRK-002).')
    ]
    started_at: Annotated[AwareDatetime, Field(description='When the run started.')]
    ended_at: Annotated[
        AwareDatetime | None, Field(description='When it ended; null while it runs.')
    ]
    elapsed_s: Annotated[
        float,
        Field(description="Seconds since the start, or the run's length when final."),
    ]
    cost_usd: Annotated[
        float | None,
        Field(
            description="The run's cost so far; null is unpriced - never 0 (FR-WRK-006)."
        ),
    ]
    budget_usd: Annotated[
        float | None, Field(description='The spending limit; null for no limit.')
    ]
    needs_me: Annotated[
        bool,
        Field(description='A decision waits for the caller (FR-WRK-003: Needs you).'),
    ]
    waiting_on: Annotated[
        str | None,
        Field(
            description="The waiting decision's or holder's name (FR-RUN-001, FR-SWM-037); null when nothing waits."
        ),
    ]
    rerun_of: Annotated[
        core.Id3 | None,
        Field(
            description='The run this one re-runs, by its id (FR-WRK-001; CR-01); null for a first run.'
        ),
    ]
    state: Annotated[
        WorkState,
        Field(
            description="The live state - open: a swarm's seven of FR-SWM-030, and the engine's own for a chain (F-T50-13)."
        ),
    ]
    progress: Annotated[Progress, Field(description='The run rail (FR-RUN-001).')]
    waiting_decision: Annotated[
        core.DecisionRef | None,
        Field(
            description='The decision the run waits on (FR-RUN-001; FR-WRK-015); null on the wire when none - omitted where a run holds none.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    pipeline: Annotated[WorkPipeline, Field(description='The pipeline the chain runs.')]
    budget_threshold_usd: Annotated[
        float | None,
        Field(
            description='The threshold last crossed (FR-WRK-011); null while none is.'
        ),
    ]
    budget_crossings: Annotated[
        int, Field(description='How many budget thresholds the run crossed.', ge=0)
    ]
    dev_note: Annotated[
        str | None,
        Field(
            description='Built from max_fix_attempts and max_tool_escalations (FR-WRK-011); null when there is none.'
        ),
    ]


class AgentSays(Enum):
    working = 'working'
    done = 'done'
    NoneType_None = None


class Verification(StrEnum):
    not_verified = 'not_verified'
    verified_by_kroker = 'verified_by_kroker'
    check_failed = 'check_failed'
    undecided = 'undecided'
    verified_by_person = 'verified_by_person'


class CriterionModel(ContractModel):
    text: Annotated[
        str,
        Field(
            description='The criterion.', max_length=4000, min_length=1, pattern='\\S'
        ),
    ]
    agent_says: Annotated[
        AgentSays | None,
        Field(description='What the agent on it says; null until it speaks.'),
    ]
    verification: Annotated[
        Verification, Field(description="The system zone's cell (FR-SWM-031).")
    ]
    verified_by: Annotated[
        core.Principal | None,
        Field(
            description='The person who verified it; omitted until someone does.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class WorkKind(StrEnum):
    internal = 'internal'
    external = 'external'


class RosterItem(ContractModel):
    session_id: Annotated[
        str, Field(description="The agent session's id.", pattern='^[A-Za-z0-9_-]+$')
    ]
    agent: Annotated[str, Field(description='The agent, by its id.')]
    kind: Annotated[
        WorkKind,
        Field(
            description='Internal to the install, or a connected agent (FR-SWM-001: who may join).'
        ),
    ]
    harness: Annotated[str, Field(description='The coding harness the agent runs in.')]
    role: Annotated[str, Field(description='The role the slot fills.')]
    locked: Annotated[bool, Field(description='Whether the slot is locked.')]
    family: Annotated[
        str,
        Field(
            description="The model family - what the roster's coverage rule is about (FR-SWM-003)."
        ),
    ]
    model: Annotated[str, Field(description='The model.')]
    active: Annotated[bool, Field(description='Whether the slot is active.')]
    claim: Annotated[
        str | None, Field(description='The claim the slot holds; null while idle.')
    ]
    spend_usd: Annotated[
        float | None, Field(description="The slot's spend; null is unpriced, never 0.")
    ]
    on_behalf_of: Annotated[
        core.Principal | None,
        Field(
            description='The person an automation runs as; omitted for a principal of its own.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class BoundsModel(ContractModel):
    budget_usd: Annotated[float, Field(description='The spending bound.')]
    budget_used_usd: Annotated[float, Field(description='The spend so far.')]
    max_claims: Annotated[int, Field(description='The claims bound.', ge=0)]
    claims_used: Annotated[int, Field(description='The claims taken so far.', ge=0)]
    wall_clock_h: Annotated[float, Field(description='The wall-clock bound, in hours.')]
    wall_clock_used_h: Annotated[
        float, Field(description='The wall clock so far, in hours.')
    ]


class Merge(ContractModel):
    gate_open: Annotated[bool, Field(description='Whether the merge gate is open.')]
    approved_by: Annotated[
        core.Principal | None,
        Field(
            description='Who approved; omitted until someone does.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    pr_number: Annotated[
        int | None,
        Field(description="The pull request's number; null until one is opened."),
    ] = None
    merged: Annotated[bool, Field(description='Whether it merged.')]


class SwarmRun(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The run's id - today's workflow id, never a second id (CR-01; F-T50-1); typed once, named by $ref everywhere else.",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    project: Annotated[core.ProjectRef, Field(description="The run's project.")]
    mode: Literal['swarm']
    source: Annotated[
        WorkSource,
        Field(
            description="Where the run was started - FR-WRK-002's open set, snake_cased."
        ),
    ]
    outcome: Annotated[
        Outcome,
        Field(
            description="FR-WRK-005's open set; always set - running and queued are outcomes."
        ),
    ]
    external_reference: Annotated[
        str | None,
        Field(
            description="The integration's own reference - a tracker issue, an error event, a chat thread; null where there is none (FR-WRK-002)."
        ),
    ]
    title: Annotated[
        str,
        Field(
            description="The work item's title; absent at the start, the server derives it from the goal's first line.",
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    where: Annotated[
        list[str],
        Field(
            description='The current node ids, or the result string (FR-WRK-005: Where / reason); empty when final.'
        ),
    ]
    graph_sha: Annotated[
        str | None,
        Field(
            description="The pinned graph's digest (E-77); null for a run with no graph - a legacy run.",
            pattern='^[0-9a-f]{40}$',
        ),
    ]
    graph_name: Annotated[
        str | None,
        Field(
            description='A shipped graph name when the digest matches one; null otherwise.'
        ),
    ]
    started_by: Annotated[
        core.Principal, Field(description='The starting principal (FR-WRK-002).')
    ]
    started_at: Annotated[AwareDatetime, Field(description='When the run started.')]
    ended_at: Annotated[
        AwareDatetime | None, Field(description='When it ended; null while it runs.')
    ]
    elapsed_s: Annotated[
        float,
        Field(description="Seconds since the start, or the run's length when final."),
    ]
    cost_usd: Annotated[
        float | None,
        Field(
            description="The run's cost so far; null is unpriced - never 0 (FR-WRK-006)."
        ),
    ]
    budget_usd: Annotated[
        float | None,
        Field(description='The spending limit; null for no limit (FR-WRK-011).'),
    ]
    needs_me: Annotated[
        bool,
        Field(description='A decision waits for the caller (FR-WRK-003: Needs you).'),
    ]
    waiting_on: Annotated[
        str | None,
        Field(
            description="The waiting decision's or holder's name (FR-RUN-001, FR-SWM-037); null when nothing waits."
        ),
    ]
    rerun_of: Annotated[
        core.Id3 | None,
        Field(
            description='The run this one re-runs, by its id (FR-WRK-001; CR-01); null for a first run.'
        ),
    ]
    criteria_verified: Annotated[
        int, Field(description="A swarm's verified criteria (FR-SWM-037).", ge=0)
    ]
    criteria_total: Annotated[
        int, Field(description="A swarm's criteria count (FR-SWM-037).", ge=0)
    ]
    claims_used: Annotated[
        int, Field(description="A swarm's claims taken (FR-SWM-037).", ge=0)
    ]
    claims_max: Annotated[
        int, Field(description="A swarm's claims bound (FR-SWM-037).", ge=0)
    ]
    agents_active: Annotated[
        int, Field(description="A swarm's active agents (FR-SWM-037).", ge=0)
    ]
    state: Annotated[
        WorkState,
        Field(
            description="The live state - open: a swarm's seven of FR-SWM-030, and the engine's own for a chain (F-T50-13)."
        ),
    ]
    progress: Annotated[Progress, Field(description='The run rail (FR-RUN-001).')]
    waiting_decision: Annotated[
        core.DecisionRef | None,
        Field(
            description='The decision the run waits on (FR-RUN-001; FR-WRK-015); null on the wire when none - omitted where a run holds none.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    criteria: Annotated[
        list[CriterionModel],
        Field(description='The criteria and how each stands (FR-SWM-031).'),
    ]
    roster: Annotated[list[RosterItem], Field(description='The roster (FR-SWM-032).')]
    bounds: Annotated[
        BoundsModel,
        Field(description="The swarm's three tiles with bars (FR-SWM-030)."),
    ]
    rejection: Annotated[
        str | None,
        Field(description='The rejection banner (FR-SWM-033); null when none.'),
    ]
    merge: Annotated[Merge | None, Field(description='The merge tile (FR-SWM-033).')]


class Run(RootModel[ChainRun | SwarmRun]):
    root: Annotated[
        ChainRun | SwarmRun,
        Field(
            description='A run whole: a chain or a swarm, discriminated by mode (D11).',
            discriminator='mode',
        ),
    ]


class WorkCode(StrEnum):
    not_a_person = 'not_a_person'
    automation_context = 'automation_context'
    scope_missing = 'scope_missing'
    csrf_rejected = 'csrf_rejected'


class Problem403StartForbidden(ContractModel):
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
        WorkCode,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class WorkCodeModel(StrEnum):
    idempotency_mismatch = 'idempotency_mismatch'


class Problem409StartConflict(ContractModel):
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
        WorkCodeModel,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class WorkCodeModel1(StrEnum):
    roster_family_uncovered = 'roster_family_uncovered'


class Problem422RosterRefused(ContractModel):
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
        WorkCodeModel1,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class ByOutcome(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    running: Annotated[
        int | None,
        Field(
            description='Runs in outcome running; absent when there are none - never 0.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    queued: Annotated[
        int | None,
        Field(
            description='Runs in outcome queued; absent when there are none - never 0.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    completed: Annotated[
        int | None,
        Field(
            description='Runs in outcome completed; absent when there are none - never 0.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    failed: Annotated[
        int | None,
        Field(
            description='Runs in outcome failed; absent when there are none - never 0.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    rejected: Annotated[
        int | None,
        Field(
            description='Runs in outcome rejected; absent when there are none - never 0.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    escalated: Annotated[
        int | None,
        Field(
            description='Runs in outcome escalated; absent when there are none - never 0.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class ByMode(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    chain: Annotated[int, Field(description='Chain runs.', ge=0)]
    swarm: Annotated[int, Field(description='Swarm runs.', ge=0)]


class WorkBySource(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    console: Annotated[
        int | None,
        Field(
            description='Runs started from console; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    chat: Annotated[
        int | None,
        Field(
            description='Runs started from chat; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    cli: Annotated[
        int | None,
        Field(
            description='Runs started from cli; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    linear: Annotated[
        int | None,
        Field(
            description='Runs started from linear; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    github: Annotated[
        int | None,
        Field(
            description='Runs started from github; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    slack: Annotated[
        int | None,
        Field(
            description='Runs started from slack; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    sentry: Annotated[
        int | None,
        Field(
            description='Runs started from sentry; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    agent: Annotated[
        int | None,
        Field(
            description='Runs started from agent; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    benchmark: Annotated[
        int | None,
        Field(
            description='Runs started from benchmark; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    automation: Annotated[
        int | None,
        Field(
            description='Runs started from automation; absent when there are none.',
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Column(StrEnum):
    swarms = 'swarms'
    triage = 'triage'
    planning = 'planning'
    building = 'building'
    reviewing = 'reviewing'
    closed = 'closed'


class BoardItem(ContractModel):
    column: Annotated[
        Column,
        Field(description="The column; the array holds the six in FR-WRK-004's order."),
    ]
    count: Annotated[int, Field(description="The column's runs.", ge=0)]
    need_you: Annotated[
        int, Field(description='How many of them wait on the caller (AS-WRK-05).', ge=0)
    ]


class RunCounters(ContractModel):
    all: Annotated[int, Field(description='Every run in the scope.', ge=0)]
    needs_me: Annotated[
        int,
        Field(
            description="The runs waiting on the caller - the sidebar's badge (FR-SH-001).",
            ge=0,
        ),
    ]
    in_progress: Annotated[int, Field(description='The running and the queued.', ge=0)]
    closed: Annotated[
        int,
        Field(
            description='The completed, the failed, the rejected and the escalated.',
            ge=0,
        ),
    ]
    by_outcome: Annotated[
        ByOutcome,
        Field(
            description='A count per outcome present; a token absent is absent, never 0.'
        ),
    ]
    by_mode: Annotated[ByMode, Field(description='A count per mode.')]
    by_source: Annotated[
        WorkBySource,
        Field(description='A count per source present in the scope (FR-WRK-003).'),
    ]
    board: Annotated[
        list[BoardItem],
        Field(
            description="The Board's six columns in FR-WRK-004's order (AS-WRK-05).",
            max_length=6,
            min_length=6,
        ),
    ]


class WorkStatus(StrEnum):
    pending = 'pending'
    active = 'active'
    done = 'done'
    blocked = 'blocked'
    failed = 'failed'
    skipped = 'skipped'


class Activations(ContractModel):
    attempts: Annotated[int, Field(description='How many times the node ran.', ge=0)]
    durations_s: Annotated[list[float], Field(description="Each activation's seconds.")]


class Model(ContractModel):
    configured: Annotated[str, Field(description='The model configured on the node.')]
    answered: Annotated[str, Field(description='The model that answered.')]
    defect_note: Annotated[
        str | None,
        Field(
            description='A defect note when the answer differed from the configured model; null otherwise.'
        ),
    ]


class WorkNode(ContractModel):
    id: Annotated[str, Field(description="The node's id.", pattern='^[A-Za-z0-9_.-]+$')]
    type: Annotated[str, Field(description="The node's type.")]
    kind: Annotated[str, Field(description="The node's kind.")]
    purpose: Annotated[
        str | None,
        Field(description='What the node is for; null when it declares none.'),
    ] = None
    status: Annotated[
        WorkStatus,
        Field(
            description="The frozen DotState's six (F-T50-16); a client labels them in FR-RUN-001's words."
        ),
    ]
    activations: Annotated[Activations, Field(description="The node's activations.")]
    model: Annotated[
        Model,
        Field(description='Model on this node: configured / answered (FR-RUN-002).'),
    ]
    artifacts: Annotated[
        list[str], Field(description="The node's artifacts, by reference.")
    ]
    ports: Annotated[list[str], Field(description="The node's ports.")]


class WorkKindModel(StrEnum):
    stage = 'stage'
    revise = 'revise'


class WorkEdge(ContractModel):
    from_: Annotated[
        str,
        Field(
            alias='from',
            description="The edge's source node.",
            pattern='^[A-Za-z0-9_.-]+$',
        ),
    ]
    to: Annotated[
        str, Field(description="The edge's target node.", pattern='^[A-Za-z0-9_.-]+$')
    ]
    kind: Annotated[
        WorkKindModel,
        Field(description='A stage edge, or a labelled revise edge (FR-RUN-001).'),
    ]
    traversed: Annotated[bool, Field(description='Whether the run took the edge.')]


class OutcomeSink(RootModel[str]):
    root: Annotated[str, Field(pattern='^[A-Za-z0-9_.-]+$')]


class ActivePathItem(RootModel[str]):
    root: Annotated[str, Field(pattern='^[A-Za-z0-9_.-]+$')]


class RunGraph(ContractModel):
    run_id: Annotated[
        core.Id3, Field(description="The run, by its id - the card's row.")
    ]
    graph_sha: Annotated[
        str | None,
        Field(
            description="The pinned graph's digest (E-77); null for a run with no graph - a legacy run.",
            pattern='^[0-9a-f]{40}$',
        ),
    ]
    graph_name: Annotated[
        str | None,
        Field(
            description='A shipped graph name when the digest matches one; null otherwise.'
        ),
    ]
    nodes: Annotated[
        list[WorkNode], Field(description="The graph's nodes, each with its state.")
    ]
    edges: Annotated[
        list[WorkEdge],
        Field(description="The graph's edges - stage edges and labelled revise edges."),
    ]
    outcome_sinks: Annotated[
        list[OutcomeSink], Field(description='The nodes an outcome sinks into.')
    ]
    active_path: Annotated[
        list[ActivePathItem], Field(description='The nodes on the active path.')
    ]
    execution_closed: Annotated[
        bool, Field(description="Whether the run's execution is closed.")
    ]
    close_status: Annotated[
        str | None, Field(description='How the run closed; null while it runs.')
    ]


class RunDecisionList(ContractModel):
    items: Annotated[
        list[decisions.Decision],
        Field(
            description="The run's decisions, oldest first - the server's order; no ordering is promised."
        ),
    ]
    next_cursor: Annotated[
        core.NextCursor | None, Field(description='Opaque; null on the last page.')
    ]


class SteerRequest(ContractModel):
    text: Annotated[
        str,
        Field(
            description='The steer text - a person\'s words (FR-RUN-011\'s "Steer text"); required and never blank, delivered as a user turn at the next tool boundary.',
            max_length=4000,
            min_length=1,
            pattern='\\S',
        ),
    ]
    agent: Annotated[
        str | None,
        Field(
            description='The target - the roster entry\'s session_id of one swarm agent (FR-SWM-018: "the whole swarm or one agent"); absent, the whole run.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Delivery(StrEnum):
    delivered = 'delivered'
    queued = 'queued'


class SteerResult(ContractModel):
    run_id: Annotated[
        core.Id3,
        Field(
            description="The steered run, by its id - the card's own row by $ref, never retyped."
        ),
    ]
    agent: Annotated[
        str | None,
        Field(
            description="The target the steer named - a roster entry's session_id; null for the whole run."
        ),
    ]
    delivery: Annotated[
        Delivery,
        Field(
            description='delivered - a user turn at the next tool boundary (AS-RUN-02: "Delivered as a user turn at the next tool boundary."); queued - a tool escalation pauses the session (AS-RUN-03: "Guidance is queued and delivered when it resumes."). Closed: the two FR-RUN-011 names.'
        ),
    ]
    recorded_by: Annotated[
        core.Principal,
        Field(description='The principal the steer is recorded with (FR-RUN-011).'),
    ]


class WorkCodeModel2(StrEnum):
    not_a_person = 'not_a_person'
    automation_context = 'automation_context'
    scope_missing = 'scope_missing'
    csrf_rejected = 'csrf_rejected'


class Problem403ActionForbidden(ContractModel):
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
        WorkCodeModel2,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class WorkCodeModel3(StrEnum):
    run_not_active = 'run_not_active'


class Problem409SteerConflict(ContractModel):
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
        WorkCodeModel3,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem409CancelConflict(ContractModel):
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
        WorkCodeModel3,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class TaskLock(ContractModel):
    run_id: Annotated[
        core.Id3,
        Field(
            description="The run holding the task, by its id - the card's own row by $ref, never retyped."
        ),
    ]
    task_id: Annotated[
        core.Id3,
        Field(
            description="The task, by its id - the card's id row by $ref, never retyped (D10)."
        ),
    ]
    locked: Annotated[
        bool,
        Field(
            description='true while the lock holds - after the pull; false after the push or the release.'
        ),
    ]
    holder: Annotated[
        core.Principal | None,
        Field(
            description='The person who pulled (FR-RUN-020: "only the person who pulled"); null once the push or the release ended the pull.'
        ),
    ]
    fencing: Annotated[
        str | None,
        Field(
            description='The lock\'s fencing value, named by a later push or release (today\'s ReleaseTask: "naming the pull\'s fencing value"); null when no lock holds.'
        ),
    ]
    expires_at: Annotated[
        AwareDatetime | None,
        Field(
            description='The lock\'s expiry - the server\'s default, eight hours after the pull (FR-RUN-020; AS-RUN-05: "lock expires in 8h"); null when no lock holds. The wire\'s name of the task row\'s lease_expires_at.'
        ),
    ]
    branch: Annotated[
        str | None,
        Field(
            description="The task branch handed to the person's machine (FR-RUN-020); null when no lock holds."
        ),
    ]


class WorkCodeModel4(StrEnum):
    task_locked = 'task_locked'


class Problem409PullConflict(ContractModel):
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
        WorkCodeModel4,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class TaskFencing(ContractModel):
    fencing: Annotated[
        str,
        Field(
            description="The pull's fencing value, as the pull's answer named it; required."
        ),
    ]


class WorkCodeModel5(StrEnum):
    lock_not_held = 'lock_not_held'


class Problem409PushConflict(ContractModel):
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
        WorkCodeModel5,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem409ReleaseConflict(ContractModel):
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
        WorkCodeModel5,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]
