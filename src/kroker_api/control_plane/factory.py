# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel

from . import core


class FactoryScope(StrEnum):
    instance = 'instance'
    project = 'project'


class FactoryLive(ContractModel):
    version: Annotated[str, Field(pattern='^ver_')]
    moved_at: AwareDatetime


class FactoryStage(StrEnum):
    understand = 'understand'
    design = 'design'
    build = 'build'
    ship = 'ship'


class FactoryWho(StrEnum):
    coordinator = 'coordinator'
    researcher = 'researcher'
    builder = 'builder'
    reviewer = 'reviewer'
    auditor = 'auditor'


class FactoryPolicy(StrEnum):
    always_asks = 'always_asks'
    asks_if_unsure = 'asks_if_unsure'
    never_asks = 'never_asks'


class FactoryDecidingRole(StrEnum):
    person = 'person'
    coordinator = 'coordinator'
    builder = 'builder'
    reviewer = 'reviewer'


class Gate(ContractModel):
    policy: FactoryPolicy
    deciding_role: FactoryDecidingRole


class Step(ContractModel):
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    who: Annotated[
        FactoryWho,
        Field(
            description="The role that runs the step - core's Principal agent roles."
        ),
    ]
    fixed: Annotated[
        bool | None,
        Field(
            description='A fixed step is never removed (FR-FAC-014 - Intake, Deploy, the seeded inputs); absent means false.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    shadow: Annotated[
        bool | None,
        Field(
            description='A shadow step runs beside the live one and is drawn dashed (FR-FAC-011).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    gate: Annotated[
        Gate | None,
        Field(
            description='The gate as a badge on the step it follows, with its policy and its deciding role (FR-FAC-011, FR-FAC-012).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class StageModel(ContractModel):
    stage: FactoryStage
    steps: list[Step]


class LastChange(ContractModel):
    version: Annotated[str, Field(pattern='^ver_')]
    saved_at: AwareDatetime
    measurement_state: Annotated[
        core.State | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    measurement: Annotated[
        core.Id3 | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class FactoryDraft(ContractModel):
    etag: Annotated[
        str,
        Field(
            description="The draft row's own ETag (definition_draft.etag) - the guard of the draft's writes."
        ),
    ]
    base_version: Annotated[str, Field(pattern='^ver_')]
    change_count: Annotated[
        int,
        Field(
            description="The entries over the four lists of `changes` - the change strip's count (AS-FAC-02).",
            ge=0,
        ),
    ]
    changes: core.Changes


class FactoryUsage(ContractModel):
    runs: Annotated[
        int | None, Field(ge=0, json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    completed_percent: Annotated[
        float | None,
        Field(ge=0.0, json_schema_extra={'x-kroker-nonnull': True}, le=100.0),
    ] = None


class Pipeline(ContractModel):
    id: Annotated[
        str,
        Field(description="The definition's id (CONVENTIONS, ids).", pattern='^def_'),
    ]
    name: Annotated[
        str,
        Field(
            description="Lowercase letters, digits and hyphens - the picker's name (FR-FAC-010). Unique is the server's; a breach is 422.",
            pattern='^[a-z0-9][a-z0-9-]*$',
        ),
    ]
    scope: Annotated[
        FactoryScope,
        Field(description='One live pointer per definition and scope (FR-FAC-001).'),
    ]
    live: Annotated[
        FactoryLive | None,
        Field(
            description="The live pointer - the version new runs pin; null until the definition's first publish."
        ),
    ]
    stages: Annotated[
        list[StageModel],
        Field(
            description="The simple view's mapping (FR-FAC-011): Understand, Design, Build and Ship, each with its steps. No wiring is shown."
        ),
    ]
    last_change: Annotated[
        LastChange | None,
        Field(
            description='The last change with its measured result (FR-FAC-007); null for a definition never changed.'
        ),
    ] = None
    draft: Annotated[
        FactoryDraft | None,
        Field(
            description='Present when a draft is open - at most one per definition and scope (FR-FAC-001); the same draft the draft GET answers, without the proposed definition.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    usage: Annotated[
        FactoryUsage | None,
        Field(
            description='Real counts, or absent when none are known (FR-FAC-010).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class PipelineList(ContractModel):
    items: Annotated[list[Pipeline], Field(description='The pipeline definitions.')]
    next_cursor: core.NextCursor | None


class PipelineCreateRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: core.Name3
    copy_of: Annotated[
        core.Id6 | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class FactoryAddedStep(ContractModel):
    key: core.Key
    stage: core.Stage
    who: core.Who


class FactoryGatePolicyChange(ContractModel):
    step: core.Key
    policy: core.Policy


class FactoryChanges(ContractModel):
    added_steps: Annotated[
        list[FactoryAddedStep], Field(description='Steps the draft adds to the definition.')
    ]
    steps_made_live: Annotated[
        list[core.Key], Field(description='The shadow steps the draft makes live.')
    ]
    removed_steps: Annotated[
        list[core.Key],
        Field(
            description='The steps the draft removes - a fixed step, or one another step needs, is refused with the reason (FR-FAC-014).'
        ),
    ]
    gate_policy_changes: Annotated[
        list[FactoryGatePolicyChange],
        Field(description='The gate policies the draft sets (FR-FAC-012).'),
    ]


class PipelineDraft(ContractModel):
    etag: Annotated[
        str,
        Field(
            description="The draft row's own ETag (definition_draft.etag); an If-Match that is not this is 412."
        ),
    ]
    base_version: Annotated[
        str,
        Field(
            description='The version the draft is proposed against - the live one when the draft opened.',
            pattern='^ver_',
        ),
    ]
    change_count: Annotated[
        int, Field(description='The entries over the four lists of `changes`.', ge=0)
    ]
    changes: Annotated[
        FactoryChanges,
        Field(
            description='The draft diff (FR-FAC-008) - four lists, keyed from its four phrases.'
        ),
    ]
    definition: Annotated[
        Pipeline,
        Field(
            description='The proposed pipeline - the draft applied to the base version.'
        ),
    ]


class PipelineDraftPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    added_steps: Annotated[
        core.AddedSteps | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    steps_made_live: Annotated[
        core.StepsMadeLive | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    removed_steps: Annotated[
        core.RemovedSteps | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    gate_policy_changes: Annotated[
        core.GatePolicyChanges | None,
        Field(json_schema_extra={'x-kroker-nonnull': True}),
    ] = None


class PipelinePublishRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    measurement_id: Annotated[
        core.Id3,
        Field(
            description='The measurement the draft publishes by. A measurement already published answers 200 with that version again - no second version is made (CR-12).',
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


class PipelinePublishRequestModel(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    measurement_id: Annotated[
        core.Id3 | None,
        Field(
            description='The measurement the draft publishes by. A measurement already published answers 200 with that version again - no second version is made (CR-12).',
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


class PipelinePublishRequestModel1(
    RootModel[PipelinePublishRequest | PipelinePublishRequestModel]
):
    root: PipelinePublishRequest | PipelinePublishRequestModel


class PipelineVersion(ContractModel):
    id: Annotated[str, Field(pattern='^ver_')]
    content_sha: Annotated[
        str,
        Field(
            description='The digest of the saved definition - the version is content-addressed.',
            pattern='^[0-9a-f]{64}$',
        ),
    ]
    created_at: AwareDatetime
    saved_by: Annotated[
        str,
        Field(
            description='The person who saved it; the audit entry records the same.',
            pattern='^usr_',
        ),
    ]
    measurement_id: Annotated[
        core.Id3 | None,
        Field(
            description='The measurement this version was published by; absent when it was published unmeasured or saved another way.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    pipeline: Annotated[Pipeline, Field(description='The pipeline as saved.')]
    live: Annotated[
        bool,
        Field(description="Whether this version is the definition's live pointer now."),
    ]
    usage: Annotated[
        core.Usage | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class PipelineVersionList(ContractModel):
    items: Annotated[
        list[PipelineVersion], Field(description='The versions, newest first.')
    ]
    next_cursor: core.NextCursor | None


class SetPipelineLiveRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: core.Id7


class StageModel1(StrEnum):
    understand = 'understand'
    design = 'design'
    build = 'build'
    ship = 'ship'
    planned = 'planned'


class WhoModel(StrEnum):
    coordinator = 'coordinator'
    builder = 'builder'
    reviewer = 'reviewer'


class StepModel(ContractModel):
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    who: WhoModel
    shipped: Annotated[
        bool | None,
        Field(
            description='False in the Planned · not shipped section alone.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class StageModel2(ContractModel):
    stage: StageModel1
    title: Annotated[
        str | None,
        Field(
            description="The section's own title - Planned · not shipped for the unshipped.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    steps: list[StepModel]


class GraphCatalog(ContractModel):
    stages: Annotated[
        list[StageModel2],
        Field(
            description='One entry per canonical stage; the unshipped steps sit under the planned entry.'
        ),
    ]


class Graph(ContractModel):
    name: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    sha: Annotated[
        str,
        Field(
            description="The graph's content address, the layout excluded.",
            pattern='^sha256:[0-9a-f]{64}$',
        ),
    ]
    nodes: Annotated[int, Field(ge=0)]
    gates: Annotated[int, Field(ge=0)]
    edges: Annotated[int, Field(ge=0)]


class Check(ContractModel):
    name: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    passed: bool


class FactoryRow(ContractModel):
    k: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    v: Annotated[
        Any, Field(description='The value read; null renders as not measured.')
    ]


class Section(ContractModel):
    title: str
    note: Annotated[str | None, Field(json_schema_extra={'x-kroker-nonnull': True})] = (
        None
    )
    rows: list[FactoryRow]


class ShippedGraphs(ContractModel):
    graphs: Annotated[
        list[Graph],
        Field(
            description="Each shipped graph - name, the content's sha, and the counts."
        ),
    ]
    checks: Annotated[
        list[Check],
        Field(description='The configuration checks the shipped set passed.'),
    ]
    sections: Annotated[
        list[Section],
        Field(
            description="The dashboard's sections, each row a k/v pair; v of null renders as not measured."
        ),
    ]


class FactoryType(StrEnum):
    trigger = 'trigger'
    gate = 'gate'
    terminal = 'terminal'


class Direction(StrEnum):
    in_ = 'in'
    out = 'out'


class Port(ContractModel):
    direction: Annotated[
        Direction | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    name: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    payload: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]


class FactoryNode(ContractModel):
    id: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    type: FactoryType
    ports: Annotated[
        list[Port] | None,
        Field(
            description="The node's ports; an in-port's payload names must match the out-port they join.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class FactoryEdge(ContractModel):
    from_: Annotated[str, Field(alias='from', pattern='^[a-z][a-z0-9_]*$')]
    to: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    max_traversals: Annotated[
        int | None, Field(ge=1, json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class GraphDocument(ContractModel):
    sha: Annotated[
        str,
        Field(
            description="The content's address - the sha256 of the canonical JSON over the nodes and edges; the layout (saved_by, saved_at) is excluded from it.",
            pattern='^sha256:[0-9a-f]{64}$',
        ),
    ]
    nodes: Annotated[
        list[FactoryNode],
        Field(description='The typed nodes, each with its port list of payload names.'),
    ]
    edges: Annotated[
        list[FactoryEdge],
        Field(
            description="The connections; max_traversals included (FR-FAC-020's edge edit)."
        ),
    ]
    saved_by: Annotated[
        str | None,
        Field(
            description="Who saved this version - the layout, outside the content's address.",
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^[a-z][a-z0-9-]*$',
        ),
    ] = None
    saved_at: Annotated[
        AwareDatetime | None,
        Field(
            description="When this version was saved - the layout, outside the content's address.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Diagnostic(ContractModel):
    message: str


class GraphParseResult(ContractModel):
    document: GraphDocument
    diagnostics: Annotated[
        list[Diagnostic],
        Field(
            description='What the parser had to say about the text; empty when it was clean.'
        ),
    ]


class GraphSerialized(ContractModel):
    text: Annotated[str, Field(description="The document's own text.")]


class Name(StrEnum):
    reachability = 'reachability'
    port_compatibility = 'port compatibility'
    required_in_ports = 'required in-ports'
    bounded_cycles = 'bounded cycles'
    references_resolve = 'references resolve'
    gate_shape = 'gate shape'
    path_to_a_terminal_outcome = 'path to a terminal outcome'
    role_models = 'role models'


class CheckModel(ContractModel):
    name: Annotated[Name, Field(description="FR-FAC-020's own check names.")]
    passed: bool
    reason: Annotated[
        str | None,
        Field(
            description='Why the check failed; present on a failed check alone.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class GraphValidation(ContractModel):
    valid: Annotated[bool, Field(description='True only when every check passed.')]
    checks: Annotated[
        list[CheckModel],
        Field(
            description="The panel's own eight, in the panel's order; a failed one carries its reason."
        ),
    ]


class GraphSaveRequest(ContractModel):
    document: GraphDocument


class Arm(ContractModel):
    graph: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    version: Annotated[str, Field(pattern='^[a-z0-9_]+$')]


class FactoryWeights(ContractModel):
    quality: Annotated[float, Field(description='The quality weight.')]
    cost: Annotated[float, Field(description='The cost weight.')]
    speed: Annotated[float, Field(description='The speed weight.')]


class ReworkHeatmapItem(ContractModel):
    from_: Annotated[str, Field(alias='from', pattern='^[a-z][a-z0-9-]*$')]
    to: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    reworks: Annotated[int, Field(ge=0)]


class CompareView(ContractModel):
    arms: Annotated[
        list[Arm], Field(description='Each arm - a graph and the version it stands on.')
    ]
    weights: Annotated[
        FactoryWeights,
        Field(description="The SC composite's own weights (FR-FAC-021), by name."),
    ]
    composite: Annotated[
        dict[str, float] | None,
        Field(
            description='The composite score per arm, the weights applied.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    rework_heatmap: Annotated[
        list[ReworkHeatmapItem],
        Field(
            description='The rework heatmap - one row per step pair with its rework count.'
        ),
    ]


class FactoryKind(StrEnum):
    rest = 'rest'
    websocket = 'websocket'


class Interface(ContractModel):
    name: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    kind: FactoryKind


class InterfacesView(ContractModel):
    interfaces: Annotated[
        list[Interface], Field(description='The interfaces the view still lists.')
    ]
    superseded_by: Annotated[
        Literal['harnesses'], Field(description='The view that supersedes this one.')
    ]


class Case(RootModel[str]):
    root: Annotated[str, Field(pattern='^[a-z0-9_-]+$')]


class BenchmarkStartRequest(ContractModel):
    pipeline: Annotated[
        str | None,
        Field(
            description='The pipeline to benchmark, by its id.',
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^[a-z0-9_-]+$',
        ),
    ] = None
    definition: Annotated[
        str | None,
        Field(
            description='The definition to benchmark, by its content address.',
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^sha256:[0-9a-f]{64}$',
        ),
    ] = None
    cases: Annotated[
        list[Case], Field(description='The benchmark cases to run, by name.')
    ]


class FactoryState(StrEnum):
    queued = 'queued'
    running = 'running'
    finished = 'finished'
    failed = 'failed'


class Score(ContractModel):
    composite: Annotated[
        float, Field(description="The SC composite over the run's metrics.")
    ]
    weights: Annotated[
        core.Weights | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class FactoryMetric(ContractModel):
    case: Annotated[str, Field(pattern='^[a-z0-9_-]+$')]
    metric: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    before: float
    after: float


class FactoryKindModel(StrEnum):
    person = 'person'
    automation = 'automation'


class FactoryPrincipal(ContractModel):
    kind: FactoryKindModel
    id: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]


class FactoryChannel(StrEnum):
    token = 'token'
    session = 'session'


class AuditItem(ContractModel):
    principal: FactoryPrincipal
    channel: FactoryChannel
    action: Annotated[
        str | None,
        Field(
            json_schema_extra={'x-kroker-nonnull': True}, pattern='^[a-z][a-z0-9_.]*$'
        ),
    ] = None
    at: Annotated[
        AwareDatetime | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class BenchmarkRun(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The run's id - RunCard's own form, today's workflow id, never a second run id (CR-01).",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    state: Annotated[FactoryState, Field(description="The run's state (open).")]
    score: Annotated[
        Score | None,
        Field(
            description='The scored result, present when state is finished.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    metrics: Annotated[
        list[FactoryMetric] | None,
        Field(
            description="Before and after per metric on the benchmark cases (FR-FAC-004's form).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    audit: Annotated[
        list[AuditItem] | None,
        Field(
            description='The audit entries - the calling person with the token channel (AS-CLI-01).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class BenchmarkScoreRequest(ContractModel):
    intent: Annotated[
        str, Field(description='What the caller means by scoring this run.')
    ]
