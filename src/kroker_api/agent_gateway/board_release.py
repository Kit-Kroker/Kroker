# generated — do not edit
# source: api/agent-gateway/tools/board.release.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class BoardReleaseRequest(ContractModel):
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


class BoardReleaseResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    ok: Literal[True]


class BoardReleaseResponse2(ContractModel):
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


class BoardReleaseResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class BoardReleaseResponse(
    RootModel[BoardReleaseResponse1 | BoardReleaseResponse2 | BoardReleaseResponse3]
):
    root: Annotated[
        BoardReleaseResponse1 | BoardReleaseResponse2 | BoardReleaseResponse3,
        Field(discriminator='status'),
    ]
