# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field

from . import core


class RecallEntry(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    run: Annotated[
        core.Id2,
        Field(
            description="The run the recall is for - per run or swarm (FR-BRN-020); the run's id by $ref."
        ),
    ]
    step: Annotated[
        str | None,
        Field(
            description='The step the recall is for - null when the entry is for a session (FR-BRN-020: per step or session).'
        ),
    ]
    session: Annotated[
        core.Id4 | None,
        Field(
            description="The session the recall is for - null when the entry is for a step; the session's id by $ref."
        ),
    ]
    documents: Annotated[
        list[str],
        Field(
            description="The documents recalled - their count is the array's own length (FR-BRN-020)."
        ),
    ]
    gotchas: Annotated[
        list[str], Field(description='The gotchas recalled - content of class A.')
    ]


class RecallList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[RecallEntry],
        Field(description='The recall rows, one per step or session (FR-BRN-020).'),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]
