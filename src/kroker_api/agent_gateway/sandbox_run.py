# generated — do not edit
# source: api/agent-gateway/tools/sandbox.run.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field, RootModel


class ScriptTier(StrEnum):
    script = 'script'
    container = 'container'
    container_nested = 'container-nested'
    microvm = 'microvm'
    process = 'process'


class SandboxRunRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    script_tier: Annotated[
        ScriptTier,
        Field(
            description='Fixed sandbox tier per FR-PLT-022 (prod profile refuses process).'
        ),
    ]
    code: Annotated[
        str,
        Field(
            description='Non-blank code to execute in the sandbox.',
            pattern='(?s).*\\S.*',
        ),
    ]
    timeout_seconds: Annotated[
        int | None,
        Field(
            description='Optional execution timeout in seconds (1..3600).',
            ge=1,
            le=3600,
        ),
    ] = None


class SandboxRunResponse1(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['ok']
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: Annotated[int, Field(ge=0)]


class SandboxRunResponse2(ContractModel):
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


class SandboxRunResponse3(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    status: Literal['refused']
    code: Code
    detail: Annotated[str, Field(pattern='(?s).*\\S.*')]


class SandboxRunResponse(
    RootModel[SandboxRunResponse1 | SandboxRunResponse2 | SandboxRunResponse3]
):
    root: Annotated[
        SandboxRunResponse1 | SandboxRunResponse2 | SandboxRunResponse3,
        Field(discriminator='status'),
    ]
