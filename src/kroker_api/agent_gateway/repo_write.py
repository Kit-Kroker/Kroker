# generated — do not edit
# source: api/agent-gateway/tools/repo.write.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class RepoWriteRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    branch: Annotated[
        str,
        Field(
            description="The builder session's own task or checkpoint branch name.",
            pattern='^\\S+$',
        ),
    ]
    commit: Annotated[
        str,
        Field(
            description='Full lowercase hex git commit SHA (40-char SHA-1 or 64-char SHA-256).',
            pattern='^[0-9a-f]{40}$|^[0-9a-f]{64}$',
        ),
    ]
    fencing_value: Annotated[
        int,
        Field(
            description='Active claim fencing value required for pushes (FR-GW-007).',
            ge=1,
        ),
    ]


class RepoWriteResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    branch: Annotated[str, Field(pattern='^\\S+$')]
    pushed_commit: Annotated[str, Field(pattern='^[0-9a-f]{40}$|^[0-9a-f]{64}$')]


class RepoWriteResponse2(ContractModel):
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


class RepoWriteResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class RepoWriteResponse(
    RootModel[RepoWriteResponse1 | RepoWriteResponse2 | RepoWriteResponse3]
):
    root: Annotated[
        RepoWriteResponse1 | RepoWriteResponse2 | RepoWriteResponse3,
        Field(discriminator='status'),
    ]
