# generated — do not edit
# source: api/agent-gateway/tools/brain.read.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel


class BrainReadRequest1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    doc_id: Annotated[
        str,
        Field(
            description='Brain document identifier (e.g. doc_...).', pattern='^\\S+$'
        ),
    ]
    version: Annotated[
        str | None,
        Field(
            description='Optional version identifier; defaults to the current readable version.',
            pattern='^\\S+$',
        ),
    ] = None


class BrainReadRequest2(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    path: Annotated[
        str,
        Field(description='Document path within its Brain space.', pattern='^\\S+$'),
    ]
    space: Annotated[
        str | None,
        Field(
            description='Optional Brain space identifier or name when addressing by path.',
            pattern='^\\S+$',
        ),
    ] = None
    version: Annotated[
        str | None,
        Field(
            description='Optional version identifier; defaults to the current readable version.',
            pattern='^\\S+$',
        ),
    ] = None


class BrainReadRequest(RootModel[BrainReadRequest1 | BrainReadRequest2]):
    root: BrainReadRequest1 | BrainReadRequest2


class BrainReadResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    doc_id: Annotated[str, Field(pattern='^\\S+$')]
    path: Annotated[str | None, Field(pattern='^\\S+$')] = None
    version: Annotated[str, Field(pattern='^\\S+$')]
    text: str
    read_logged: Annotated[
        Literal[True],
        Field(
            description='Affirms the read was appended to agent.brain_read_log (FR-GW-010).'
        ),
    ]
    logged_at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 UTC timestamp recorded in agent.brain_read_log.'),
    ]


class BrainReadResponse2(ContractModel):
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


class BrainReadResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class BrainReadResponse(
    RootModel[BrainReadResponse1 | BrainReadResponse2 | BrainReadResponse3]
):
    root: Annotated[
        BrainReadResponse1 | BrainReadResponse2 | BrainReadResponse3,
        Field(discriminator='status'),
    ]
