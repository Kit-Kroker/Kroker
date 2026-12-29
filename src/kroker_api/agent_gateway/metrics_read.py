# generated — do not edit
# source: api/agent-gateway/tools/metrics.read.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class Period(StrEnum):
    field_7d = '7d'
    field_30d = '30d'
    field_90d = '90d'


class MetricsReadRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    scope: Annotated[
        str,
        Field(
            description='Scope identifier (project id, run id, or island name).',
            pattern='^\\S+$',
        ),
    ]
    period: Annotated[
        Period | None,
        Field(
            description='Optional closed reporting window matching control-plane metrics.'
        ),
    ] = None


class Aggregate(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    metric: Annotated[str, Field(pattern='^\\S+$')]
    value: float | None
    unit: Annotated[str | None, Field(pattern='^\\S+$')] = None
    sample_count: Annotated[int | None, Field(ge=0)] = None


class MetricsReadResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    scope: Annotated[str, Field(pattern='^\\S+$')]
    aggregates: Annotated[
        list[Aggregate],
        Field(
            description='Non-hidden aggregate rows only; hidden score and case fields are excluded.'
        ),
    ]


class MetricsReadResponse2(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['wait']
    retry_after_seconds: Annotated[int, Field(ge=1)]
    reason: Annotated[str, Field(pattern='(?s).*\\S.*')]
    quota_class: Annotated[str | None, Field(pattern='^\\S+$')] = None


class Code(StrEnum):
    role_locked = 'role_locked'
    session_revoked = 'session_revoked'
    stale_fence = 'stale_fence'
    self_review = 'self_review'


class MetricsReadResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class MetricsReadResponse(
    RootModel[MetricsReadResponse1 | MetricsReadResponse2 | MetricsReadResponse3]
):
    root: Annotated[
        MetricsReadResponse1 | MetricsReadResponse2 | MetricsReadResponse3,
        Field(discriminator='status'),
    ]
