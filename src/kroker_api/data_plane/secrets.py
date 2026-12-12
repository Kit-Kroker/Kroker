# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class SecretWrite(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    value: Annotated[
        str,
        Field(
            description='The raw secret value to envelope-encrypt and store in secrets.secret; write-only and NEVER returned in any response.',
            min_length=1,
        ),
    ]


class SecretMetadata(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        str,
        Field(
            description="The secret's canonical name enforced by secrets.secret's secret_name_shape CHECK (company/<n> or project/<id>/<n>).",
            pattern='^(?:company/[a-z0-9][a-z0-9_-]*|project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*)$',
        ),
    ]
    set_by: Annotated[
        str,
        Field(
            description='The principal id of the person who wrote or rotated the secret (mirrors secrets.secret.set_by text NOT NULL, class A).'
        ),
    ]
    set_at: Annotated[
        AwareDatetime,
        Field(
            description='When the secret value was last written (RFC 3339 UTC; mirrors secrets.secret.set_at timestamptz NOT NULL).'
        ),
    ]
    masked: Annotated[
        str,
        Field(
            description='Masked display hint computed in the data plane (for example sk-ant-...7f2a) so AS-CON-04 is observable without exposing the raw value.',
            min_length=1,
        ),
    ]


class Code(StrEnum):
    not_a_person = 'not_a_person'
    not_in_mapped_role = 'not_in_mapped_role'


class Problem403Forbidden(BaseModel):
    type: str
    title: str
    status: Literal[403]
    detail: str | None = None
    instance: str | None = None
    code: Annotated[
        Code,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]
