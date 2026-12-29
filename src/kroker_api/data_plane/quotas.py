# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field

from . import core


class Scope(StrEnum):
    session = 'session'
    experiment = 'experiment'
    swarm = 'swarm'
    project = 'project'


class QuotaUsageItem(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    scope: Annotated[
        Scope,
        Field(
            description="The counting scope enforced by agent.quota_counter's CHECK (session, experiment, swarm, or project)."
        ),
    ]
    scope_id: Annotated[
        str,
        Field(
            description='The identifier of the scoped entity (session id, experiment id, swarm id, or project id; data.sql class A).'
        ),
    ]
    counter: Annotated[
        str,
        Field(
            description='The counter name tracked in agent.quota_counter (for example claims_open, brain_writes, hidden_set_runs; data.sql class A).'
        ),
    ]
    window: Annotated[
        AwareDatetime,
        Field(
            description='The start instant of the counting window (RFC 3339 UTC; mirrors agent.quota_counter.window).'
        ),
    ]
    used: Annotated[
        int,
        Field(
            description='Current usage count in this window (mirrors agent.quota_counter.value bigint NOT NULL DEFAULT 0).',
            ge=0,
        ),
    ]
    limit: Annotated[
        int | None,
        Field(
            description="Optional configured quota cap when a corresponding control-plane QuotaSetting exists (renders FR-GW-020's used/limit bar without mutating CR-14).",
            ge=0,
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    resets_at: Annotated[
        AwareDatetime | None,
        Field(
            description='Optional instant when this windowed counter resets (RFC 3339 UTC), present when a windowed setting applies.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class QuotaUsage(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    project: Annotated[
        core.Id,
        Field(
            description='The project whose quota usage counters are reported (by reference to Project.id).'
        ),
    ]
    items: Annotated[
        list[QuotaUsageItem],
        Field(
            description='Recorded quota usage counters for this project; empty when a known project has no counters yet.'
        ),
    ]
