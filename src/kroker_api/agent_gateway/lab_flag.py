# generated — do not edit
# source: api/agent-gateway/tools/lab.flag.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class Kind(StrEnum):
    flagged = 'flagged'


class LabFlagRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    experiment_id: Annotated[str, Field(pattern='^\\S+$')]
    reason: Annotated[str, Field(pattern='(?s).*\\S.*')]
    kind: Kind | None = None


class LabFlagResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    flag_proposal_id: Annotated[str, Field(pattern='^\\S+$')]
    experiment_id: Annotated[str, Field(pattern='^\\S+$')]
    proposal_only: Literal[True]
    proposal_kind: Literal['flag']


class LabFlagResponse2(ContractModel):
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


class LabFlagResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class LabFlagResponse(
    RootModel[LabFlagResponse1 | LabFlagResponse2 | LabFlagResponse3]
):
    root: Annotated[
        LabFlagResponse1 | LabFlagResponse2 | LabFlagResponse3,
        Field(discriminator='status'),
    ]
