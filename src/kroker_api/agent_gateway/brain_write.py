# generated — do not edit
# source: api/agent-gateway/tools/brain.write.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class BrainWriteRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    space: Annotated[
        str,
        Field(
            description='Target Brain space (enforced against role write scopes per FR-BRN-009/014; protected Decisions and Lab rules are never writable by agents).',
            pattern='^\\S+$',
        ),
    ]
    doc: Annotated[
        str,
        Field(
            description='Target document path or identifier within the space.',
            pattern='^\\S+$',
        ),
    ]
    base_version: Annotated[
        str | None,
        Field(
            description='Base version identifier for concurrent merge (FR-BRN-010), or null for a new document.',
            pattern='^\\S+$',
        ),
    ]
    text: Annotated[
        str,
        Field(
            description='Non-blank document text screened by the injection filter before publish (FR-BRN-006).',
            pattern='(?s).*\\S.*',
        ),
    ]
    note: Annotated[
        str | None,
        Field(
            description='Optional edit note recorded on agent.brain_version.',
            pattern='(?s).*\\S.*',
        ),
    ] = None


class BrainWriteResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    doc_id: Annotated[str, Field(pattern='^\\S+$')]
    version: Annotated[str, Field(pattern='^\\S+$')]
    merged: Annotated[
        bool | None,
        Field(description='True when auto-merged with a concurrent edit (FR-BRN-010).'),
    ] = None


class MatchedRule(RootModel[str]):
    root: Annotated[str, Field(pattern='^\\S+$')]


class BrainWriteResponse2(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['quarantined']
    quarantine_id: Annotated[
        str,
        Field(
            description='Identifier of the agent.brain_quarantine entry (FR-BRN-006).',
            pattern='^\\S+$',
        ),
    ]
    reason: Annotated[
        str,
        Field(
            description='Explanation of why the injection screen quarantined the write.',
            pattern='(?s).*\\S.*',
        ),
    ]
    matched_rules: Annotated[
        list[MatchedRule],
        Field(
            description='Non-empty list of injection rule identifiers that flagged the write.',
            min_length=1,
        ),
    ]


class BrainWriteResponse3(ContractModel):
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


class BrainWriteResponse4(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class BrainWriteResponse(
    RootModel[
        BrainWriteResponse1
        | BrainWriteResponse2
        | BrainWriteResponse3
        | BrainWriteResponse4
    ]
):
    root: Annotated[
        BrainWriteResponse1
        | BrainWriteResponse2
        | BrainWriteResponse3
        | BrainWriteResponse4,
        Field(discriminator='status'),
    ]
