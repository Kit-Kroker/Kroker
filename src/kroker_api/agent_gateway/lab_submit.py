# generated — do not edit
# source: api/agent-gateway/tools/lab.submit.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class LabSubmitRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    proposal_id: Annotated[str, Field(pattern='^\\S+$')]
    commit: Annotated[str, Field(pattern='^[0-9a-f]{40}$|^[0-9a-f]{64}$')]


class LabSubmitResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    submission_id: Annotated[str, Field(pattern='^\\S+$')]
    proposal_id: Annotated[str, Field(pattern='^\\S+$')]
    commit: Annotated[str, Field(pattern='^[0-9a-f]{40}$|^[0-9a-f]{64}$')]
    gates_passed: Literal[True]
    quota_spent: Literal[True]


class FailedGate(StrEnum):
    task_literals = 'task_literals'
    task_id_branching = 'task_id_branching'
    evaluator_file_reads = 'evaluator_file_reads'


class LabSubmitResponse2(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['gate_refused']
    proposal_id: Annotated[str, Field(pattern='^\\S+$')]
    commit: Annotated[str, Field(pattern='^[0-9a-f]{40}$|^[0-9a-f]{64}$')]
    quota_spent: Literal[False]
    failed_gates: Annotated[list[FailedGate], Field(min_length=1)]
    reason: Annotated[str, Field(pattern='(?s).*\\S.*')]


class LabSubmitResponse3(ContractModel):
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


class LabSubmitResponse4(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class LabSubmitResponse(
    RootModel[
        LabSubmitResponse1
        | LabSubmitResponse2
        | LabSubmitResponse3
        | LabSubmitResponse4
    ]
):
    root: Annotated[
        LabSubmitResponse1
        | LabSubmitResponse2
        | LabSubmitResponse3
        | LabSubmitResponse4,
        Field(discriminator='status'),
    ]
