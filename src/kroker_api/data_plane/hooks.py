# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import ConfigDict, Field


class WebhookAccepted(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    accepted: Annotated[
        Literal[True],
        Field(description='The call is accepted; one run starts for its event.'),
    ]
    event_id: Annotated[
        str,
        Field(
            description="The external event's id - the SHA-256 of the call's body. One start per event: a call re-sent with the same body carries the same id.",
            pattern='^[0-9a-f]{64}$',
        ),
    ]
