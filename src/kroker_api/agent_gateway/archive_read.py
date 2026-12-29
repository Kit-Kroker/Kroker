# generated — do not edit
# source: api/agent-gateway/tools/archive.read.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class Island(StrEnum):
    review = 'review'
    planning = 'planning'
    build = 'build'
    research = 'research'
    design = 'design'


class ArchiveReadRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    island: Annotated[
        Island, Field(description='Closed island column name per FR-LAB-011.')
    ]
    limit: Annotated[
        int | None,
        Field(
            description='Optional maximum number of experiments to return (1..200).',
            ge=1,
            le=200,
        ),
    ] = None


class Status(StrEnum):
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


class Experiment(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[str, Field(pattern='^\\S+$')]
    change: Annotated[str, Field(pattern='(?s).*\\S.*')]
    island: Island
    parent: Annotated[str | None, Field(pattern='^\\S+$')]
    author: Annotated[str, Field(pattern='^\\S+$')]
    status: Status
    validation: float | None
    cost: float | None
    latency_ms: Annotated[int | None, Field(ge=0)]
    code_size: Annotated[int | None, Field(ge=0)]
    flag_count: Annotated[int, Field(ge=0)]
    eligible_parent: Annotated[
        bool,
        Field(
            description='False when flagged ("not a parent", AS-LAB-03 / FR-LAB-011).'
        ),
    ]


class ArchiveReadResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    island: Island
    experiments: Annotated[
        list[Experiment],
        Field(
            description='Non-hidden experiment rows only; hidden score and case fields are excluded.'
        ),
    ]


class ArchiveReadResponse2(ContractModel):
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


class ArchiveReadResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class ArchiveReadResponse(
    RootModel[ArchiveReadResponse1 | ArchiveReadResponse2 | ArchiveReadResponse3]
):
    root: Annotated[
        ArchiveReadResponse1 | ArchiveReadResponse2 | ArchiveReadResponse3,
        Field(discriminator='status'),
    ]
