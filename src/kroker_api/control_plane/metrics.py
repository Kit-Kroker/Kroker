# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field

from . import core


class Unit(StrEnum):
    runs = 'runs'
    usd = 'usd'
    runs_per_week = 'runs_per_week'
    seconds = 'seconds'


class KpiTile(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    value: Annotated[
        float | None,
        Field(
            description="The tile's value - null when the block has no data (AS-RD-02's empty state)."
        ),
    ]
    unit: Annotated[
        Unit, Field(description="The tile's unit - one of the tiles' four.")
    ]
    sparkline: Annotated[
        list[float],
        Field(
            description="The tile's sparkline over the period - EMPTY when the block has no data."
        ),
    ]
    delta: Annotated[
        float | None,
        Field(
            description="The tile's delta against the period before - null without data."
        ),
    ]


class Period(StrEnum):
    field_7d = '7d'
    field_30d = '30d'
    field_90d = '90d'


class Kpis(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: Annotated[
        Period,
        Field(
            description="The period the metrics cover - one of FR-RD-010's three (7d, 30d, 90d), the scope echoed; closed."
        ),
    ]
    project: Annotated[
        core.ProjectRef,
        Field(
            description="The project the metrics are computed for, by the core's ProjectRef (FR-RD-014) - never retyped."
        ),
    ]
    finished_without_person: Annotated[
        KpiTile,
        Field(
            description='Finished without a person: the merged runs that opened no decision (FR-RD-011).'
        ),
    ]
    cost_per_merged_pr: Annotated[
        KpiTile,
        Field(
            description='Cost per merged PR - the failed runs included, the unpriced runs excluded and counted (FR-RD-011).'
        ),
    ]
    merged_prs_per_week: Annotated[
        KpiTile,
        Field(
            description='Merged PRs per week: the runs that ended completed at deploy (FR-RD-011).'
        ),
    ]
    median_wait_on_you: Annotated[
        KpiTile,
        Field(
            description='Median wait on you: the median of decided - opened over the decisions of the period and scope (FR-RD-011, AS-RD-03).'
        ),
    ]


class ClosedRunsWeek(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    week_start: Annotated[date, Field(description="The week's first day, a date.")]
    by_outcome: Annotated[
        dict[str, int],
        Field(
            description="The week's closed runs by outcome - the factory's own outcomes, an OPEN map: no key is enumerated here."
        ),
    ]
    total: Annotated[int, Field(description="The week's closed runs in total.")]


class ClosedRunsPerWeek(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    project: Annotated[
        core.ProjectRef,
        Field(
            description="The project the metrics are computed for, by the core's ProjectRef (FR-RD-014) - never retyped."
        ),
    ]
    weeks: Annotated[
        list[ClosedRunsWeek],
        Field(
            description="The twelve weeks, the oldest first (FR-RD-010's '12 weeks')."
        ),
    ]


class MetricsStage(StrEnum):
    intake = 'intake'
    constitution = 'constitution'
    context = 'context'
    requirements = 'requirements'
    research = 'research'
    clarify = 'clarify'
    architecture = 'architecture'
    planning = 'planning'
    code = 'code'
    review = 'review'
    adversary = 'adversary'
    handoff = 'handoff'
    deep_review = 'deep_review'
    analyze = 'analyze'
    qa = 'qa'
    quality_gate = 'quality_gate'
    deploy = 'deploy'
    retro = 'retro'


class RunTimeStage(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    stage: Annotated[
        MetricsStage,
        Field(
            description="A stage of the pipeline - the graph's own stage vocabulary, open: the DAG can grow."
        ),
    ]
    elapsed_s: Annotated[
        float, Field(description="The stage's seconds over the period's runs.")
    ]
    share: Annotated[
        float,
        Field(
            description="The stage's share of the period's run time, 0 to 1.",
            ge=0.0,
            le=1.0,
        ),
    ]


class RunTime(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: Annotated[
        Period,
        Field(
            description="The period the metrics cover - one of FR-RD-010's three (7d, 30d, 90d), the scope echoed; closed."
        ),
    ]
    project: Annotated[
        core.ProjectRef,
        Field(
            description="The project the metrics are computed for, by the core's ProjectRef (FR-RD-014) - never retyped."
        ),
    ]
    runs: Annotated[int, Field(description='The runs of the period.')]
    total_s: Annotated[
        float, Field(description='The run time of the period in seconds.')
    ]
    median_run_s: Annotated[
        float | None,
        Field(
            description="The median run's seconds - null when the period closed no run."
        ),
    ]
    stages: Annotated[
        list[RunTimeStage],
        Field(
            description='Where the run time goes: one row per stage, the shares adding to 1.'
        ),
    ]


class MetricsSource(StrEnum):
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


class SourceRow(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    source: Annotated[
        MetricsSource,
        Field(
            description="The source a run is started from - FR-WRK-002's open set, as the work plane lands it."
        ),
    ]
    runs: Annotated[int, Field(description='The runs of the period.')]
    merged: Annotated[int, Field(description="The source's merged runs of the period.")]
    unpriced_runs: Annotated[
        int,
        Field(
            description='The unpriced runs - excluded from the cost and counted (FR-RD-011).'
        ),
    ]
    cost_usd: Annotated[
        core.Money | None,
        Field(
            description="The cost of the source's priced runs, the core's Money by $ref - null when no run is priced: 'null is unpriced - never 0'."
        ),
    ]


class BySource(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: Annotated[
        Period,
        Field(
            description="The period the metrics cover - one of FR-RD-010's three (7d, 30d, 90d), the scope echoed; closed."
        ),
    ]
    project: Annotated[
        core.ProjectRef,
        Field(
            description="The project the metrics are computed for, by the core's ProjectRef (FR-RD-014) - never retyped."
        ),
    ]
    sources: Annotated[
        list[SourceRow],
        Field(description="One row per source the period's runs were started from."),
    ]


class ModeQuality(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    cases: Annotated[int, Field(description="The mode's cases of the period.")]
    verified_share: Annotated[
        float | None,
        Field(
            description='The share of cases whose criteria Kroker or a person verified (FR-RD-012), 0 to 1 - null without a case.',
            ge=0.0,
            le=1.0,
        ),
    ]
    rework: Annotated[
        float | None,
        Field(
            description='The rework: tasks reopened or rejected per case (FR-RD-012) - null without a case.'
        ),
    ]
    merged: Annotated[int, Field(description="The mode's merged runs of the period.")]
    cost_usd: Annotated[
        core.Money | None,
        Field(
            description="The mode's cost of the period, the core's Money by $ref - null when nothing is priced."
        ),
    ]


class ChainVsSwarm(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: Annotated[
        Period,
        Field(
            description="The period the metrics cover - one of FR-RD-010's three (7d, 30d, 90d), the scope echoed; closed."
        ),
    ]
    project: Annotated[
        core.ProjectRef,
        Field(
            description="The project the metrics are computed for, by the core's ProjectRef (FR-RD-014) - never retyped."
        ),
    ]
    chain: Annotated[
        ModeQuality, Field(description="The chain mode's quality (FR-RD-012).")
    ]
    swarm: Annotated[
        ModeQuality, Field(description="The swarm mode's quality (FR-RD-012).")
    ]


class RoleWaits(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    decisions: Annotated[
        int, Field(description='The decisions of the period and scope.')
    ]
    median_s: Annotated[
        float | None,
        Field(
            description='The median wait in seconds - decided - opened over the decisions of the period and scope; null without a decision.'
        ),
    ]
    p90_s: Annotated[
        float | None,
        Field(
            description='The 90th percentile of the wait in seconds - null without a decision.'
        ),
    ]


class ByRole(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    owner: Annotated[
        RoleWaits, Field(description='The waits of the decisions routed to this role.')
    ]
    tech_lead: Annotated[
        RoleWaits, Field(description='The waits of the decisions routed to this role.')
    ]
    product_owner: Annotated[
        RoleWaits, Field(description='The waits of the decisions routed to this role.')
    ]
    developer: Annotated[
        RoleWaits, Field(description='The waits of the decisions routed to this role.')
    ]
    designer: Annotated[
        RoleWaits, Field(description='The waits of the decisions routed to this role.')
    ]
    qa: Annotated[
        RoleWaits, Field(description='The waits of the decisions routed to this role.')
    ]
    viewer: Annotated[
        RoleWaits, Field(description='The waits of the decisions routed to this role.')
    ]


class DecisionWaits(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    period: Annotated[
        Period,
        Field(
            description="The period the metrics cover - one of FR-RD-010's three (7d, 30d, 90d), the scope echoed; closed."
        ),
    ]
    project: Annotated[
        core.ProjectRef,
        Field(
            description="The project the metrics are computed for, by the core's ProjectRef (FR-RD-014) - never retyped."
        ),
    ]
    decisions: Annotated[
        int, Field(description='The decisions of the period and scope.')
    ]
    median_s: Annotated[
        float | None,
        Field(
            description='The median wait in seconds - decided - opened over the decisions of the period and scope; null without a decision.'
        ),
    ]
    p90_s: Annotated[
        float | None,
        Field(
            description='The 90th percentile of the wait in seconds - null without a decision.'
        ),
    ]
    by_role: Annotated[
        ByRole,
        Field(
            description="The waits by the person role a decision routes to - the seven of api/permissions.yaml's `roles:`; no other property is admitted."
        ),
    ]
