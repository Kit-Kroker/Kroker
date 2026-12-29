# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from datetime import date as date_aliased
from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel

from . import core


class HiddenNumber(StrEnum):
    hidden = 'hidden'


class HiddenNumberModel(RootModel[float | HiddenNumber | None]):
    root: float | HiddenNumber | None


class InlineIsland(StrEnum):
    review = 'review'
    planning = 'planning'
    build = 'build'
    research = 'research'
    design = 'design'


class LabStatus(StrEnum):
    proposed = 'proposed'
    ranked = 'ranked'
    built = 'built'
    gated = 'gated'
    rejected = 'rejected'
    evaluated = 'evaluated'
    flagged = 'flagged'
    archived = 'archived'
    finalist = 'finalist'
    approved = 'approved'
    scored = 'scored'


class ExperimentSummary(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The experiment's id - an opaque string without whitespace (CONVENTIONS, ids; the DDL's lab_experiment.id).",
            pattern='^\\S+$',
        ),
    ]
    change: Annotated[
        str,
        Field(
            description="The experiment's change - the DDL's diff_ref, FR-LAB-010's Change column: what the experiment changed."
        ),
    ]
    island: Annotated[
        InlineIsland,
        Field(
            description="The experiment's island - one of FR-LAB-011's five, a CLOSED enum (the FR's MUST list is its ground)."
        ),
    ]
    parent: Annotated[
        core.Id10 | None,
        Field(
            description="The experiment's parent, by reference to the Experiment's id (the DDL's parent, a reference to the experiment's own table) - OMITTED for a root experiment, never null (the DDL's nullable parent; MEND-5)."
        ),
    ] = None
    author: Annotated[
        str,
        Field(
            description="The experiment's author - a principal id, a STRING: usr_ for a person, kroker for the system, ses_ for an agent session; REQUIRED (the DDL's author text NOT NULL - MEND-5's form; F-G616-1)."
        ),
    ]
    status: Annotated[
        LabStatus,
        Field(
            description="The experiment's status - its lifecycle state, COMPUTED as the last transition's to_state (FR-LAB-002); an OPEN enum, the words grow (x-open-enum: true)."
        ),
    ]
    validation: Annotated[
        float | None,
        Field(
            description="The validation aggregate (FR-LAB-010's Valid.) - the registry's lab_metric.validation; OMITTED while the experiment is not yet evaluated, never null (the DDL's nullable validation; MEND-5)."
        ),
    ] = None
    hidden: Annotated[
        HiddenNumberModel | None,
        Field(
            description='The hidden aggregate as THIS principal may see it - the sentinel (F-T65-d, F-T65-l): a number to a person, `hidden` to an agent principal (MEASURED, withheld), `null` where nothing is measured yet; REQUIRED on every row, never dropped.'
        ),
    ]
    gap: Annotated[
        HiddenNumberModel | None,
        Field(
            description='The gap - validation minus hidden (FR-LAB-010: above 0.08 in the failed colour) - the sentinel as `hidden` is: a number, `hidden` or `null`; REQUIRED on every row, never dropped.'
        ),
    ]
    cost: Annotated[
        float | None,
        Field(
            description="The cost of a case (FR-LAB-010's Cost/case) - the registry's lab_metric.cost; OMITTED where none is stored, never null (the DDL's nullable cost; MEND-5)."
        ),
    ] = None
    latency_ms: Annotated[
        int | None,
        Field(
            description="The run time in milliseconds (FR-LAB-010's Time) - the DDL's latency_ms; OMITTED where none is stored, never null (MEND-5)."
        ),
    ] = None
    code_size: Annotated[
        int | None,
        Field(
            description="The code size - the DDL's code_size; OMITTED where none is stored, never null (MEND-5)."
        ),
    ] = None
    flag_count: Annotated[
        int,
        Field(
            description='How many flags stand on the experiment - an integer, never negative (COMPUTED from lab_flag).',
            ge=0,
        ),
    ]


class ExperimentList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[ExperimentSummary],
        Field(
            description="The registry table's rows under the lifecycle filter (FR-LAB-010) - one ExperimentSummary per experiment, its `hidden` and `gap` the sentinel on an agent's view (AS-LAB-01)."
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class Source(StrEnum):
    heuristic = 'heuristic'
    proposal = 'proposal'


class LabKind(StrEnum):
    flagged = 'flagged'


class LabFlag(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The flag's id - a string without whitespace (the DDL's lab_flag.id).",
            pattern='^\\S+$',
        ),
    ]
    source: Annotated[
        Source,
        Field(
            description="Where the flag came from - the DDL's own CHECK on lab_flag.source: the heuristics, or an accepted auditor proposal; a CLOSED enum."
        ),
    ]
    kind: Annotated[
        LabKind,
        Field(
            description="The flag's kind - an OPEN enum spelling `flagged` alone (RULED: FR-LAB-002's one transition into the flagged state); the kinds grow (x-open-enum: true)."
        ),
    ]
    detail: Annotated[
        str,
        Field(
            description="The flag's detail - why it stands; content of class A (D6)."
        ),
    ]
    raised_by: Annotated[
        str | None,
        Field(
            description="Who raised the flag - a principal id, a STRING; OMITTED where the heuristics raised it, never null (the DDL's nullable raised_by; MEND-5)."
        ),
    ] = None
    raised_at: Annotated[
        AwareDatetime,
        Field(
            description="When the flag was raised - RFC 3339 UTC (the DDL's raised_at); REQUIRED (NOT NULL)."
        ),
    ]


class FromState(StrEnum):
    proposed = 'proposed'
    ranked = 'ranked'
    built = 'built'
    gated = 'gated'
    rejected = 'rejected'
    evaluated = 'evaluated'
    flagged = 'flagged'
    archived = 'archived'
    finalist = 'finalist'
    approved = 'approved'
    scored = 'scored'


class ToState(StrEnum):
    proposed = 'proposed'
    ranked = 'ranked'
    built = 'built'
    gated = 'gated'
    rejected = 'rejected'
    evaluated = 'evaluated'
    flagged = 'flagged'
    archived = 'archived'
    finalist = 'finalist'
    approved = 'approved'
    scored = 'scored'


class LabTransition(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    seq: Annotated[
        int,
        Field(
            description="The transition's sequence number - the registry's own identity, an integer (the DDL's seq)."
        ),
    ]
    from_state: Annotated[
        FromState,
        Field(
            description="The state the experiment left - one of the lifecycle's own words, an OPEN enum (F-T65-j)."
        ),
    ]
    to_state: Annotated[
        ToState,
        Field(
            description="The state the experiment reached - one of the lifecycle's own words, an OPEN enum (F-T65-j); the last transition's is the experiment's status."
        ),
    ]
    writer: Annotated[
        str,
        Field(
            description="Who wrote the transition - a principal id, a STRING (the DDL's writer text NOT NULL governing; the core's Principal is reserved for a surface naming a full principal object - MEND-5); REQUIRED."
        ),
    ]
    at: Annotated[
        AwareDatetime,
        Field(
            description="When the transition was written - RFC 3339 UTC (the DDL's at); REQUIRED (NOT NULL)."
        ),
    ]


class Experiment(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The experiment's id - an opaque string without whitespace (CONVENTIONS, ids; the DDL's lab_experiment.id).",
            pattern='^\\S+$',
        ),
    ]
    change: Annotated[
        str,
        Field(
            description="The experiment's change - the DDL's diff_ref, FR-LAB-010's Change column: what the experiment changed."
        ),
    ]
    island: Annotated[
        InlineIsland,
        Field(
            description="The experiment's island - one of FR-LAB-011's five, a CLOSED enum (the FR's MUST list is its ground)."
        ),
    ]
    parent: Annotated[
        core.Id10 | None,
        Field(
            description="The experiment's parent, by reference to the Experiment's id (the DDL's parent, a reference to the experiment's own table) - OMITTED for a root experiment, never null (the DDL's nullable parent; MEND-5)."
        ),
    ] = None
    author: Annotated[
        str,
        Field(
            description="The experiment's author - a principal id, a STRING: usr_ for a person, kroker for the system, ses_ for an agent session; REQUIRED (the DDL's author text NOT NULL - MEND-5's form; F-G616-1)."
        ),
    ]
    status: Annotated[
        LabStatus,
        Field(
            description="The experiment's status - its lifecycle state, COMPUTED as the last transition's to_state (FR-LAB-002); an OPEN enum, the words grow (x-open-enum: true)."
        ),
    ]
    validation: Annotated[
        float | None,
        Field(
            description="The validation aggregate (FR-LAB-010's Valid.) - the registry's lab_metric.validation; OMITTED while the experiment is not yet evaluated, never null (the DDL's nullable validation; MEND-5)."
        ),
    ] = None
    hidden: Annotated[
        HiddenNumberModel | None,
        Field(
            description='The hidden aggregate as THIS principal may see it - the sentinel (F-T65-d, F-T65-l): a number to a person, `hidden` to an agent principal (MEASURED, withheld), `null` where nothing is measured yet; REQUIRED on every row, never dropped.'
        ),
    ]
    gap: Annotated[
        HiddenNumberModel | None,
        Field(
            description='The gap - validation minus hidden (FR-LAB-010: above 0.08 in the failed colour) - the sentinel as `hidden` is: a number, `hidden` or `null`; REQUIRED on every row, never dropped.'
        ),
    ]
    cost: Annotated[
        float | None,
        Field(
            description="The cost of a case (FR-LAB-010's Cost/case) - the registry's lab_metric.cost; OMITTED where none is stored, never null (the DDL's nullable cost; MEND-5)."
        ),
    ] = None
    latency_ms: Annotated[
        int | None,
        Field(
            description="The run time in milliseconds (FR-LAB-010's Time) - the DDL's latency_ms; OMITTED where none is stored, never null (MEND-5)."
        ),
    ] = None
    code_size: Annotated[
        int | None,
        Field(
            description="The code size - the DDL's code_size; OMITTED where none is stored, never null (MEND-5)."
        ),
    ] = None
    flag_count: Annotated[
        int,
        Field(
            description='How many flags stand on the experiment - an integer, never negative (COMPUTED from lab_flag).',
            ge=0,
        ),
    ]
    hypothesis_ref: Annotated[
        str,
        Field(
            description="The experiment's hypothesis, by its link into Brain (FR-LAB-010's hypothesis link) - the DDL's hypothesis_ref; REQUIRED (NOT NULL)."
        ),
    ]
    flags: Annotated[
        list[LabFlag],
        Field(
            description="The experiment's audit flags (FR-LAB-010) - one LabFlag per flag, none omitted."
        ),
    ]
    transitions: Annotated[
        list[LabTransition],
        Field(
            description="The experiment's lifecycle with who wrote each transition (FR-LAB-010's own words) - one LabTransition per transition, in the registry's order."
        ),
    ]
    eligible_as_parent: Annotated[
        bool,
        Field(
            description="Whether the experiment may be a parent - COMPUTED false for a flagged experiment (FR-LAB-011's 'not a parent')."
        ),
    ]


class ExperimentRef(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        core.Id10,
        Field(
            description="The experiment's id - the Experiment's own, by reference (F-T50-1: the one owner that typed it)."
        ),
    ]
    change: Annotated[
        str,
        Field(
            description="The experiment's change - the Experiment's own (the DDL's diff_ref)."
        ),
    ]
    island: Annotated[
        InlineIsland,
        Field(
            description="The experiment's island - one of FR-LAB-011's five, a CLOSED enum."
        ),
    ]
    lineage: Annotated[
        Literal['not a parent'] | None,
        Field(
            description="The card's lineage (FR-LAB-011): a flagged experiment is never a parent - its card reads 'not a parent' (AS-LAB-03); OMITTED on a card that may be a parent (MEND-6, RULED at F-622-1).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Name(StrEnum):
    review = 'review'
    planning = 'planning'
    build = 'build'
    research = 'research'
    design = 'design'


class Island(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        Name,
        Field(
            description="The island's name - one of FR-LAB-011's five columns, a CLOSED enum."
        ),
    ]
    experiments: Annotated[
        list[ExperimentRef],
        Field(
            description="The island's cards by lineage (FR-LAB-011) - one ExperimentRef per experiment of the island."
        ),
    ]


class IslandList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[Island],
        Field(
            description='The islands - one per column of FR-LAB-011, its cards by lineage.'
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class Tier(StrEnum):
    dev = 'dev'
    validation = 'validation'


class CaseSet(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The case set's id - a string without whitespace (the DDL's lab_case_set.id).",
            pattern='^\\S+$',
        ),
    ]
    tier: Annotated[
        Tier,
        Field(
            description="An open tier - one of FR-LAB-012's two that agents read: dev, or validation; a CLOSED enum."
        ),
    ]
    bucket: Annotated[
        str,
        Field(
            description="The open tier's bucket (the DDL's dev_bucket or validation_bucket) - Dev is open to agents with no run limit, Validation under the per-experiment daily quota (FR-LAB-012)."
        ),
    ]
    metadata: Annotated[
        dict[str, str],
        Field(
            description="The open tier's metadata - content of class A (D6): free text by key (the DDL's jsonb)."
        ),
    ]


class TierModel(StrEnum):
    hidden = 'hidden'


class CaseSetModel(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The case set's id - a string without whitespace (the DDL's lab_case_set.id).",
            pattern='^\\S+$',
        ),
    ]
    tier: Annotated[
        TierModel,
        Field(description="The Hidden tier - FR-LAB-012's third; a CLOSED enum."),
    ]
    hidden_count: Annotated[
        int,
        Field(
            description="The Hidden tier's count of cases - counts and refresh date ALONE are served, to ANY principal (RULED; FR-LAB-006: its templates, buckets and metadata are never served).",
            ge=0,
        ),
    ]
    hidden_refreshed_on: Annotated[
        date_aliased,
        Field(
            description="When the Hidden tier was last refreshed - a date (FR-LAB-012's last refreshed date)."
        ),
    ]


class CaseSetModel1(RootModel[CaseSet | CaseSetModel]):
    root: CaseSet | CaseSetModel


class CaseSetList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[CaseSetModel1],
        Field(
            description="The case sets - one row per set, its shape by its tier; the Hidden tier's counts and refresh date alone."
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class LabRules(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    version: Annotated[
        int,
        Field(
            description="The rules document's version - an integer, UNIQUE per row (the DDL's lab_rules_version.version).",
            ge=1,
        ),
    ]
    document: Annotated[
        dict[str, str],
        Field(
            description="The PUBLISHED rules document - the eight rules of v14 §17.4 (FR-LAB-013), read-only to every role; content of class A (D6): free text by key (the DDL's jsonb)."
        ),
    ]
    published_at: Annotated[
        AwareDatetime,
        Field(
            description="When this version was published - RFC 3339 UTC; a published version carries its time (the DDL's own CHECK), and a draft is never served here (F-T65-k)."
        ),
    ]


class DayPoint(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    date: Annotated[
        date_aliased, Field(description='The day the point was measured - a date.')
    ]
    value: Annotated[
        HiddenNumberModel | None,
        Field(
            description="The day's value - the sentinel: a number to a person, `hidden` to an agent principal, `null` where nothing is measured yet; REQUIRED, never dropped."
        ),
    ]


class Key(StrEnum):
    hidden_score = 'hidden_score'
    gap = 'gap'
    gate_refusals = 'gate_refusals'
    flagged_share = 'flagged_share'
    cost_per_point = 'cost_per_point'
    island_diversity = 'island_diversity'


class LabHealthTile(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: Annotated[
        Key,
        Field(
            description="The tile's key - one of FR-LAB-014's six, this contract's spelling; a CLOSED enum."
        ),
    ]
    series: Annotated[
        list[DayPoint],
        Field(
            description="The tile's series of day-points - at most eight (the FR's 8-day series), EMPTY when the registry has no data; the hidden-score and gap tiles carry the sentinel for an agent principal.",
            max_length=8,
        ),
    ]


class LabHealth(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    as_of: Annotated[
        AwareDatetime,
        Field(description='The instant the health is computed at - RFC 3339 UTC.'),
    ]
    tiles: Annotated[
        list[LabHealthTile],
        Field(
            description="The six tiles - EXACTLY six, keyed by FR-LAB-014's own names, never omitted; a tile's series is EMPTY where the registry has no data (F-T65-f).",
            max_length=6,
            min_length=6,
        ),
    ]


class Approval(StrEnum):
    approved = 'approved'
    not_approved = 'not approved'


class Finalist(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    experiment: Annotated[
        ExperimentRef,
        Field(
            description='The finalist, by reference - its id, its change and its island.'
        ),
    ]
    validation: Annotated[
        float,
        Field(
            description="The finalist's validation - a number (the best validation per island, FR-LAB-007)."
        ),
    ]
    approval: Annotated[
        Approval | None,
        Field(
            description="The finalist's approval - the Owner's answer at `lab.finalists` (AS-LAB-04): `approved` - only it runs on the hidden set, its transitions reading approved (by the person) and scored (by the hidden evaluator); `not approved` - it does not run. OMITTED before the Owner has answered; a CLOSED enum (MEND-6, RULED at F-622-1).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class FinalistList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[Finalist],
        Field(
            description='The finalists - the experiments in the finalist state, best validation per island, no flags, at most 3 a day (FR-LAB-007; AS-LAB-04).'
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]
