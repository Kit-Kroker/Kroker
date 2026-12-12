# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from . import core


class Kind(StrEnum):
    Spec = 'Spec'
    Plan = 'Plan'
    Requirements = 'Requirements'
    Codebase___map = 'Codebase   map'
    Pull_request = 'Pull request'
    Research_brief = 'Research brief'
    Report = 'Report'


class ArtifactSummary(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The artifact's id - an opaque string prefixed art_ (CONVENTIONS, ids).",
            pattern='^art_',
        ),
    ]
    kind: Annotated[
        Kind,
        Field(
            description="The artifact's kind - FR-RD-001's chips among the kinds that grow: OPEN, a client renders a kind it does not know (x-open-enum: true)."
        ),
    ]
    run: Annotated[
        core.Id2,
        Field(
            description="The run that produced it - the run's id by $ref to the one owner that typed it (the Temporal workflow id, never a second run id; CONVENTIONS, ids)."
        ),
    ]
    status: Annotated[
        str,
        Field(
            description='The status line in one of AS-RD-01\'s two forms: "approved by ‹name› · ‹time›" or "auto-approved · SOFT ‹score›".'
        ),
    ]
    title: Annotated[
        str,
        Field(description="The artifact's title - content of class A (D6, F-T63-7)."),
    ]


class ArtifactList(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[ArtifactSummary],
        Field(
            description="The rows - one artifact per row, across the project's runs (FR-RD-001)."
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class Artifact(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The artifact's id - an opaque string prefixed art_ (CONVENTIONS, ids).",
            pattern='^art_',
        ),
    ]
    kind: Annotated[
        Kind,
        Field(
            description="The artifact's kind - FR-RD-001's chips among the kinds that grow: OPEN, a client renders a kind it does not know (x-open-enum: true)."
        ),
    ]
    run: Annotated[
        core.Id2,
        Field(
            description="The run that produced it - the run's id by $ref to the one owner that typed it (the Temporal workflow id, never a second run id; CONVENTIONS, ids)."
        ),
    ]
    status: Annotated[
        str,
        Field(
            description='The status line in one of AS-RD-01\'s two forms: "approved by ‹name› · ‹time›" or "auto-approved · SOFT ‹score›".'
        ),
    ]
    title: Annotated[
        str,
        Field(description="The artifact's title - content of class A (D6, F-T63-7)."),
    ]
    body: Annotated[
        str,
        Field(
            description="The artifact's body, markdown - content of class A, read from the data plane (FR-RD-002; D6)."
        ),
    ]
