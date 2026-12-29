# generated — do not edit
# source: api/agent-gateway/tools/tests.run.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class TestsRunRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    commit: Annotated[
        str,
        Field(
            description='Full lowercase hex git commit SHA under test (40-char SHA-1 or 64-char SHA-256).',
            pattern='^[0-9a-f]{40}$|^[0-9a-f]{64}$',
        ),
    ]
    selector: Annotated[
        str,
        Field(
            description='Non-blank test selector (path, node id, or marker expression).',
            pattern='(?s).*\\S.*',
        ),
    ]


class TestsRunResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    commit: Annotated[str, Field(pattern='^[0-9a-f]{40}$|^[0-9a-f]{64}$')]
    passed: Annotated[int, Field(ge=0)]
    failed: Annotated[int, Field(ge=0)]
    skipped: Annotated[int, Field(ge=0)]
    duration_ms: Annotated[int, Field(ge=0)]
    summary: Annotated[
        str,
        Field(
            description='Advisory test summary; never a system-zone verdict.',
            pattern='(?s).*\\S.*',
        ),
    ]


class TestsRunResponse2(ContractModel):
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


class TestsRunResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class TestsRunResponse(
    RootModel[TestsRunResponse1 | TestsRunResponse2 | TestsRunResponse3]
):
    root: Annotated[
        TestsRunResponse1 | TestsRunResponse2 | TestsRunResponse3,
        Field(discriminator='status'),
    ]
