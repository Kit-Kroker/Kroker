# generated — do not edit
# source: api/agent-gateway/tools/lab.compare.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class LabCompareRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    experiment_a: Annotated[str, Field(pattern='^\\S+$')]
    experiment_b: Annotated[str, Field(pattern='^\\S+$')]
    focus: Annotated[str | None, Field(pattern='(?s).*\\S.*')] = None


class ExperimentA(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    validation: float | None
    cost: Annotated[float | None, Field(ge=0.0)]
    latency_ms: Annotated[int | None, Field(ge=0)]
    code_size: Annotated[int | None, Field(ge=0)]
    flag_count: Annotated[int, Field(ge=0)]


class ExperimentB(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    validation: float | None
    cost: Annotated[float | None, Field(ge=0.0)]
    latency_ms: Annotated[int | None, Field(ge=0)]
    code_size: Annotated[int | None, Field(ge=0)]
    flag_count: Annotated[int, Field(ge=0)]


class MetricsComparison(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    experiment_a: ExperimentA
    experiment_b: ExperimentB


class Preferred(StrEnum):
    experiment_a = 'experiment_a'
    experiment_b = 'experiment_b'
    tie = 'tie'
    inconclusive = 'inconclusive'


class LabCompareResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    advisory: Literal[True]
    experiment_a: Annotated[str, Field(pattern='^\\S+$')]
    experiment_b: Annotated[str, Field(pattern='^\\S+$')]
    summary: Annotated[str, Field(pattern='(?s).*\\S.*')]
    metrics_comparison: MetricsComparison
    preferred: Preferred | None = None


class LabCompareResponse2(ContractModel):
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


class LabCompareResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class LabCompareResponse(
    RootModel[LabCompareResponse1 | LabCompareResponse2 | LabCompareResponse3]
):
    root: Annotated[
        LabCompareResponse1 | LabCompareResponse2 | LabCompareResponse3,
        Field(discriminator='status'),
    ]
