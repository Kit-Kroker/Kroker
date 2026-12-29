# generated — do not edit
# source: api/agent-gateway/tools/lab.propose.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class Island(StrEnum):
    review = 'review'
    planning = 'planning'
    build = 'build'
    research = 'research'
    design = 'design'


class LabProposeRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    island: Island
    parent: Annotated[
        str | None,
        Field(
            description='Parent experiment id (exp_...) or null for a root experiment; flagged experiments are ineligible (AS-LAB-03).',
            pattern='^\\S+$',
        ),
    ]
    hypothesis_doc: Annotated[
        str,
        Field(description='Brain hypothesis document id (doc_...).', pattern='^\\S+$'),
    ]
    title: Annotated[str | None, Field(pattern='(?s).*\\S.*')] = None
    summary: Annotated[str | None, Field(pattern='(?s).*\\S.*')] = None


class LabProposeResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    proposal_id: Annotated[str, Field(pattern='^\\S+$')]
    proposal_kind: Literal['proposal']
    island: Island
    parent: Annotated[str | None, Field(pattern='^\\S+$')]


class LabProposeResponse2(ContractModel):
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


class LabProposeResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class LabProposeResponse(
    RootModel[LabProposeResponse1 | LabProposeResponse2 | LabProposeResponse3]
):
    root: Annotated[
        LabProposeResponse1 | LabProposeResponse2 | LabProposeResponse3,
        Field(discriminator='status'),
    ]
