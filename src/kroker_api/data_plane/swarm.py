# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field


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


class ActivityList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[ActivityRow],
        Field(description="The run's activity rows, the newest first."),
    ]
