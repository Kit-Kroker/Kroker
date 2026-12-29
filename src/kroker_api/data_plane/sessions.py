# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field


class SessionsType(StrEnum):
    model_turn = 'model_turn'
    tool_call = 'tool_call'
    file_write = 'file_write'
    tool_denied = 'tool_denied'
    tool_result = 'tool_result'
    file_read = 'file_read'
    command = 'command'
    compaction = 'compaction'
    result = 'result'
    tool_deferred = 'tool_deferred'


class SessionEvent(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: Annotated[
        SessionsType,
        Field(
            description="The event's kind - the engine's own vocabulary, FR-RUN-010's four among the kinds that grow: OPEN, a client ignores a kind it does not know (x-open-enum: true)."
        ),
    ]
    at: Annotated[
        AwareDatetime, Field(description='When the event happened - RFC 3339 UTC.')
    ]
    turn: Annotated[
        int,
        Field(description='The agent turn the event belongs to, from one up.', ge=1),
    ]
    payload: Annotated[
        dict[str, Any],
        Field(
            description='What the event carries - an open object; its free text is content of class A (D6, F-T63-7).'
        ),
    ]
