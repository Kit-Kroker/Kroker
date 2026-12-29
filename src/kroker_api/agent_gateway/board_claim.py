# generated — do not edit
# source: api/agent-gateway/tools/board.claim.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel


class BoardClaimRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    task_id: Annotated[
        str,
        Field(description='Identifier of the board task to claim.', pattern='^\\S+$'),
    ]


class BoardClaimResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    claim_id: Annotated[str, Field(pattern='^\\S+$')]
    fencing_value: Annotated[
        int,
        Field(
            description='Monotonic per-task fencing token (CR-21; DDL bigint >= 1).',
            ge=1,
        ),
    ]
    lease_expires_at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 timestamp when the claim lease expires.'),
    ]


class BoardClaimResponse2(ContractModel):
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


class BoardClaimResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class BoardClaimResponse(
    RootModel[BoardClaimResponse1 | BoardClaimResponse2 | BoardClaimResponse3]
):
    root: Annotated[
        BoardClaimResponse1 | BoardClaimResponse2 | BoardClaimResponse3,
        Field(discriminator='status'),
    ]
