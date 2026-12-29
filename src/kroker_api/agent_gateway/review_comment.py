# generated — do not edit
# source: api/agent-gateway/tools/review.comment.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class ReviewCommentRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    target: Annotated[
        str,
        Field(
            description='Identifier of the task, commit, or diff under review.',
            pattern='^\\S+$',
        ),
    ]
    comment: Annotated[
        str,
        Field(
            description='Non-blank advisory review comment text.', pattern='(?s).*\\S.*'
        ),
    ]
    path: Annotated[
        str | None,
        Field(
            description='Optional file path within the reviewed diff.', pattern='^\\S+$'
        ),
    ] = None
    line: Annotated[
        int | None,
        Field(
            description='Optional 1-based line number within the reviewed file.', ge=1
        ),
    ] = None


class ReviewCommentResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    ok: Literal[True]
    comment_id: Annotated[str, Field(pattern='^\\S+$')]


class ReviewCommentResponse2(ContractModel):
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


class ReviewCommentResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class ReviewCommentResponse(
    RootModel[ReviewCommentResponse1 | ReviewCommentResponse2 | ReviewCommentResponse3]
):
    root: Annotated[
        ReviewCommentResponse1 | ReviewCommentResponse2 | ReviewCommentResponse3,
        Field(discriminator='status'),
    ]
