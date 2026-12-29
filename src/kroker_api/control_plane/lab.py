# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field


class LabRulesDraft(ContractModel):
    text: Annotated[
        str,
        Field(
            description="The rules document's markdown - the Owner's people-written free document (class B).",
            min_length=1,
        ),
    ]
    etag: Annotated[
        str,
        Field(
            description="The draft's own ETag - the update's If-Match; an If-Match that is not this is 412."
        ),
    ]
    updated_by: Annotated[
        str, Field(description='The Owner who last wrote the draft.', pattern='^usr_')
    ]
    created_at: Annotated[
        AwareDatetime, Field(description='When the draft was opened.')
    ]
    updated_at: Annotated[
        AwareDatetime,
        Field(
            description='When the draft was last written; it advances with every patch.'
        ),
    ]


class LabRulesDraftPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    text: Annotated[
        str,
        Field(
            description="The whole rules document's markdown, replacing the draft's text; a blank is 422.",
            min_length=1,
            pattern='\\S',
        ),
    ]


class LabRulesVersion(ContractModel):
    version: Annotated[
        int,
        Field(
            description="The version's number, unique in the state machine's own table.",
            ge=1,
        ),
    ]
    text: Annotated[
        str,
        Field(
            description="The published rules document's markdown (class B).",
            min_length=1,
        ),
    ]
    published_by: Annotated[
        str,
        Field(
            description='The Owner who published the version - the person decision.',
            pattern='^usr_',
        ),
    ]
    published_at: Annotated[
        AwareDatetime, Field(description='When the version was published.')
    ]
