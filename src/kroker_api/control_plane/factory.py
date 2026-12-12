# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, RootModel

from . import core


class Scope(StrEnum):
    instance = 'instance'
    project = 'project'


class Live(BaseModel):
    version: Annotated[str, Field(pattern='^ver_')]
    moved_at: AwareDatetime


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


class DecidingRole(StrEnum):
    person = 'person'
    coordinator = 'coordinator'
    builder = 'builder'
    reviewer = 'reviewer'


class Gate(BaseModel):
    policy: Policy
    deciding_role: DecidingRole


class Step(BaseModel):
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    who: Annotated[
        Who,
        Field(
            description="The role that runs the step - core's Principal agent roles."
        ),
    ]
    fixed: Annotated[
        bool | None,
        Field(
            description='A fixed step is never removed (FR-FAC-014 - Intake, Deploy, the seeded inputs); absent means false.'
        ),
    ] = None
    shadow: Annotated[
        bool | None,
        Field(
            description='A shadow step runs beside the live one and is drawn dashed (FR-FAC-011).'
        ),
    ] = None
    gate: Annotated[
        Gate | None,
        Field(
            description='The gate as a badge on the step it follows, with its policy and its deciding role (FR-FAC-011, FR-FAC-012).'
        ),
    ] = None


class StageModel(BaseModel):
    stage: Stage
    steps: list[Step]


class LastChange(BaseModel):
    version: Annotated[str, Field(pattern='^ver_')]
    saved_at: AwareDatetime
    measurement_state: core.State | None = None
    measurement: core.Id3 | None = None


class Draft(BaseModel):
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


class Usage(BaseModel):
    runs: Annotated[int | None, Field(ge=0)] = None
    completed_percent: Annotated[float | None, Field(ge=0.0, le=100.0)] = None


class Pipeline(BaseModel):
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
        Scope,
        Field(description='One live pointer per definition and scope (FR-FAC-001).'),
    ]
    live: Annotated[
        Live | None,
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
        Draft | None,
        Field(
            description='Present when a draft is open - at most one per definition and scope (FR-FAC-001); the same draft the draft GET answers, without the proposed definition.'
        ),
    ] = None
    usage: Annotated[
        Usage | None,
        Field(description='Real counts, or absent when none are known (FR-FAC-010).'),
    ] = None


class PipelineList(BaseModel):
    items: Annotated[list[Pipeline], Field(description='The pipeline definitions.')]
    next_cursor: core.NextCursor | None


class PipelineCreateRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: core.Name3
    copy_of: core.Id6 | None = None


class AddedStep(BaseModel):
    key: core.Key
    stage: core.Stage
    who: core.Who


class GatePolicyChange(BaseModel):
    step: core.Key
    policy: core.Policy


class Changes(BaseModel):
    added_steps: Annotated[
        list[AddedStep], Field(description='Steps the draft adds to the definition.')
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
        list[GatePolicyChange],
        Field(description='The gate policies the draft sets (FR-FAC-012).'),
    ]


class PipelineDraft(BaseModel):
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
        Changes,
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


class PipelineDraftPatch(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    added_steps: core.AddedSteps | None = None
    steps_made_live: core.StepsMadeLive | None = None
    removed_steps: core.RemovedSteps | None = None
    gate_policy_changes: core.GatePolicyChanges | None = None


class PipelinePublishRequest(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    measurement_id: Annotated[
        core.Id3,
        Field(
            description='The measurement the draft publishes by. A measurement already published answers 200 with that version again - no second version is made (CR-12).'
        ),
    ]
    unmeasured: Annotated[
        Literal[True] | None,
        Field(
            description='Publish without a measurement, confirmed; the audit records it.'
        ),
    ] = None


class PipelinePublishRequestModel(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    measurement_id: Annotated[
        core.Id3 | None,
        Field(
            description='The measurement the draft publishes by. A measurement already published answers 200 with that version again - no second version is made (CR-12).'
        ),
    ] = None
    unmeasured: Annotated[
        Literal[True],
        Field(
            description='Publish without a measurement, confirmed; the audit records it.'
        ),
    ]


class PipelinePublishRequestModel1(
    RootModel[PipelinePublishRequest | PipelinePublishRequestModel]
):
    root: PipelinePublishRequest | PipelinePublishRequestModel


class PipelineVersion(BaseModel):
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
            description='The measurement this version was published by; absent when it was published unmeasured or saved another way.'
        ),
    ] = None
    pipeline: Annotated[Pipeline, Field(description='The pipeline as saved.')]
    live: Annotated[
        bool,
        Field(description="Whether this version is the definition's live pointer now."),
    ]
    usage: core.Usage | None = None


class PipelineVersionList(BaseModel):
    items: Annotated[
        list[PipelineVersion], Field(description='The versions, newest first.')
    ]
    next_cursor: core.NextCursor | None


class SetPipelineLiveRequest(BaseModel):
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


class StepModel(BaseModel):
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    who: WhoModel
    shipped: Annotated[
        bool | None,
        Field(description='False in the Planned · not shipped section alone.'),
    ] = None


class StageModel2(BaseModel):
    stage: StageModel1
    title: Annotated[
        str | None,
        Field(
            description="The section's own title - Planned · not shipped for the unshipped."
        ),
    ] = None
    steps: list[StepModel]


class GraphCatalog(BaseModel):
    stages: Annotated[
        list[StageModel2],
        Field(
            description='One entry per canonical stage; the unshipped steps sit under the planned entry.'
        ),
    ]


class Graph(BaseModel):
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


class Check(BaseModel):
    name: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    passed: bool


class Row(BaseModel):
    k: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    v: Annotated[
        Any, Field(description='The value read; null renders as not measured.')
    ]


class Section(BaseModel):
    title: str
    note: str | None = None
    rows: list[Row]


class ShippedGraphs(BaseModel):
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


class Type(StrEnum):
    trigger = 'trigger'
    gate = 'gate'
    terminal = 'terminal'


class Direction(StrEnum):
    in_ = 'in'
    out = 'out'


class Port(BaseModel):
    direction: Direction | None = None
    name: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    payload: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]


class Node(BaseModel):
    id: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    type: Type
    ports: Annotated[
        list[Port] | None,
        Field(
            description="The node's ports; an in-port's payload names must match the out-port they join."
        ),
    ] = None


class Edge(BaseModel):
    from_: Annotated[str, Field(alias='from', pattern='^[a-z][a-z0-9_]*$')]
    to: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    max_traversals: Annotated[int | None, Field(ge=1)] = None


class GraphDocument(BaseModel):
    sha: Annotated[
        str,
        Field(
            description="The content's address - the sha256 of the canonical JSON over the nodes and edges; the layout (saved_by, saved_at) is excluded from it.",
            pattern='^sha256:[0-9a-f]{64}$',
        ),
    ]
    nodes: Annotated[
        list[Node],
        Field(description='The typed nodes, each with its port list of payload names.'),
    ]
    edges: Annotated[
        list[Edge],
        Field(
            description="The connections; max_traversals included (FR-FAC-020's edge edit)."
        ),
    ]
    saved_by: Annotated[
        str | None,
        Field(
            description="Who saved this version - the layout, outside the content's address.",
            pattern='^[a-z][a-z0-9-]*$',
        ),
    ] = None
    saved_at: Annotated[
        AwareDatetime | None,
        Field(
            description="When this version was saved - the layout, outside the content's address."
        ),
    ] = None


class Diagnostic(BaseModel):
    message: str


class GraphParseResult(BaseModel):
    document: GraphDocument
    diagnostics: Annotated[
        list[Diagnostic],
        Field(
            description='What the parser had to say about the text; empty when it was clean.'
        ),
    ]


class GraphSerialized(BaseModel):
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


class CheckModel(BaseModel):
    name: Annotated[Name, Field(description="FR-FAC-020's own check names.")]
    passed: bool
    reason: Annotated[
        str | None,
        Field(description='Why the check failed; present on a failed check alone.'),
    ] = None


class GraphValidation(BaseModel):
    valid: Annotated[bool, Field(description='True only when every check passed.')]
    checks: Annotated[
        list[CheckModel],
        Field(
            description="The panel's own eight, in the panel's order; a failed one carries its reason."
        ),
    ]


class GraphSaveRequest(BaseModel):
    document: GraphDocument


class Arm(BaseModel):
    graph: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    version: Annotated[str, Field(pattern='^[a-z0-9_]+$')]


class Weights(BaseModel):
    quality: Annotated[float, Field(description='The quality weight.')]
    cost: Annotated[float, Field(description='The cost weight.')]
    speed: Annotated[float, Field(description='The speed weight.')]


class ReworkHeatmapItem(BaseModel):
    from_: Annotated[str, Field(alias='from', pattern='^[a-z][a-z0-9-]*$')]
    to: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    reworks: Annotated[int, Field(ge=0)]


class CompareView(BaseModel):
    arms: Annotated[
        list[Arm], Field(description='Each arm - a graph and the version it stands on.')
    ]
    weights: Annotated[
        Weights,
        Field(description="The SC composite's own weights (FR-FAC-021), by name."),
    ]
    composite: Annotated[
        dict[str, float] | None,
        Field(description='The composite score per arm, the weights applied.'),
    ] = None
    rework_heatmap: Annotated[
        list[ReworkHeatmapItem],
        Field(
            description='The rework heatmap - one row per step pair with its rework count.'
        ),
    ]


class Kind(StrEnum):
    rest = 'rest'
    websocket = 'websocket'


class Interface(BaseModel):
    name: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]
    kind: Kind


class InterfacesView(BaseModel):
    interfaces: Annotated[
        list[Interface], Field(description='The interfaces the view still lists.')
    ]
    superseded_by: Annotated[
        Literal['harnesses'], Field(description='The view that supersedes this one.')
    ]


class Case(RootModel[str]):
    root: Annotated[str, Field(pattern='^[a-z0-9_-]+$')]


class BenchmarkStartRequest(BaseModel):
    pipeline: Annotated[
        str | None,
        Field(
            description='The pipeline to benchmark, by its id.', pattern='^[a-z0-9_-]+$'
        ),
    ] = None
    definition: Annotated[
        str | None,
        Field(
            description='The definition to benchmark, by its content address.',
            pattern='^sha256:[0-9a-f]{64}$',
        ),
    ] = None
    cases: Annotated[
        list[Case], Field(description='The benchmark cases to run, by name.')
    ]


class State(StrEnum):
    queued = 'queued'
    running = 'running'
    finished = 'finished'
    failed = 'failed'


class Score(BaseModel):
    composite: Annotated[
        float, Field(description="The SC composite over the run's metrics.")
    ]
    weights: core.Weights | None = None


class Metric(BaseModel):
    case: Annotated[str, Field(pattern='^[a-z0-9_-]+$')]
    metric: Annotated[str, Field(pattern='^[a-z][a-z0-9_]*$')]
    before: float
    after: float


class KindModel(StrEnum):
    person = 'person'
    automation = 'automation'


class Principal(BaseModel):
    kind: KindModel
    id: Annotated[str, Field(pattern='^[a-z][a-z0-9-]*$')]


class Channel(StrEnum):
    token = 'token'
    session = 'session'


class AuditItem(BaseModel):
    principal: Principal
    channel: Channel
    action: Annotated[str | None, Field(pattern='^[a-z][a-z0-9_.]*$')] = None
    at: AwareDatetime | None = None


class BenchmarkRun(BaseModel):
    id: Annotated[
        str,
        Field(
            description="The run's id - RunCard's own form, today's workflow id, never a second run id (CR-01).",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    state: Annotated[State, Field(description="The run's state (open).")]
    score: Annotated[
        Score | None,
        Field(description='The scored result, present when state is finished.'),
    ] = None
    metrics: Annotated[
        list[Metric] | None,
        Field(
            description="Before and after per metric on the benchmark cases (FR-FAC-004's form)."
        ),
    ] = None
    audit: Annotated[
        list[AuditItem] | None,
        Field(
            description='The audit entries - the calling person with the token channel (AS-CLI-01).'
        ),
    ] = None


class BenchmarkScoreRequest(BaseModel):
    intent: Annotated[
        str, Field(description='What the caller means by scoring this run.')
    ]
