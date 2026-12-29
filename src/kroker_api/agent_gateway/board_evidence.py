# generated — do not edit
# source: api/agent-gateway/tools/board.evidence.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class BoardEvidenceRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    task_id: Annotated[
        str,
        Field(description='Identifier of the claimed board task.', pattern='^\\S+$'),
    ]
    fencing_value: Annotated[
        int,
        Field(
            description='Active fencing token held by the calling session (CR-21).',
            ge=1,
        ),
    ]
    commit: Annotated[
        str,
        Field(
            description='Full lowercase hex git commit SHA (40-char SHA-1 or 64-char SHA-256).',
            pattern='^[0-9a-f]{40}$|^[0-9a-f]{64}$',
        ),
    ]
    summary: Annotated[
        str,
        Field(
            description='Non-blank summary of the posted evidence.',
            pattern='(?s).*\\S.*',
        ),
    ]


class BoardEvidenceResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    accepted: Literal[True]
    evidence_id: Annotated[str, Field(pattern='^\\S+$')]


class BoardEvidenceResponse2(ContractModel):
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


class BoardEvidenceResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class BoardEvidenceResponse(
    RootModel[BoardEvidenceResponse1 | BoardEvidenceResponse2 | BoardEvidenceResponse3]
):
    root: Annotated[
        BoardEvidenceResponse1 | BoardEvidenceResponse2 | BoardEvidenceResponse3,
        Field(discriminator='status'),
    ]
