# generated — do not edit
# source: api/agent-gateway/tools/board.create_task.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class BoardCreateTaskRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    title: Annotated[
        str,
        Field(
            description='Non-blank human-readable title for the task.',
            pattern='(?s).*\\S.*',
        ),
    ]
    criterion_ref: Annotated[
        str,
        Field(
            description='Non-whitespace criterion reference the task serves.',
            pattern='^\\S+$',
        ),
    ]
    run_id: Annotated[
        str | None,
        Field(
            description='Optional swarm run identifier targeted by a project-scoped coordinator.',
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ] = None


class BoardCreateTaskResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    task_id: Annotated[str, Field(pattern='^\\S+$')]


class BoardCreateTaskResponse2(ContractModel):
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


class BoardCreateTaskResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class BoardCreateTaskResponse(
    RootModel[
        BoardCreateTaskResponse1 | BoardCreateTaskResponse2 | BoardCreateTaskResponse3
    ]
):
    root: Annotated[
        BoardCreateTaskResponse1 | BoardCreateTaskResponse2 | BoardCreateTaskResponse3,
        Field(discriminator='status'),
    ]
