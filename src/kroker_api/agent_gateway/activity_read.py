# generated — do not edit
# source: api/agent-gateway/tools/activity.read.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel


class ActivityRow(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    time: Annotated[
        AwareDatetime, Field(description='When it happened - RFC 3339 UTC.')
    ]
    principal: Annotated[
        str,
        Field(
            description='The principal that did it - a person, an agent session or the system.'
        ),
    ]
    glyph: Annotated[
        str,
        Field(
            description="The row's glyph - the mark the activity list shows beside the principal (FR-SWM-035)."
        ),
    ]
    text: Annotated[str, Field(description="The row's text - content of class A (D8).")]


class ActivityReadRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    run_id: Annotated[
        str,
        Field(
            description='Identifier of the swarm run whose activity is read.',
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    limit: Annotated[
        int | None,
        Field(
            description='Optional maximum number of activity rows to return (1..200).',
            ge=1,
            le=200,
        ),
    ] = None


class ActivityReadResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    run_id: Annotated[str, Field(pattern='^[A-Za-z0-9_-]+$')]
    items: list[ActivityRow]


class ActivityReadResponse2(ContractModel):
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


class ActivityReadResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class ActivityReadResponse(
    RootModel[ActivityReadResponse1 | ActivityReadResponse2 | ActivityReadResponse3]
):
    root: Annotated[
        ActivityReadResponse1 | ActivityReadResponse2 | ActivityReadResponse3,
        Field(discriminator='status'),
    ]
