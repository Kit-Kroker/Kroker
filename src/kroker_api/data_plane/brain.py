# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field

from . import core


class SpaceRef(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The space's id - an opaque string prefixed spc_ (CONVENTIONS, ids).",
            pattern='^spc_',
        ),
    ]
    name: Annotated[
        str,
        Field(
            description="The space's name - one of FR-BRN-002's default spaces, or one the project added."
        ),
    ]
    protected: Annotated[
        bool,
        Field(
            description="Whether the space is protected - FR-BRN-002's lock when protected: true where only the Owner reverts (FR-BRN-005)."
        ),
    ]


class VersionRef(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The version's id - an opaque string prefixed ver_ (CONVENTIONS, ids).",
            pattern='^ver_',
        ),
    ]
    number: Annotated[
        int,
        Field(
            description="The version's number - COMPUTED, a 1-based ordinal over the document's versions by created_at, the id the tie-break; the DDL's id is the identity (F-T64-c).",
            ge=1,
        ),
    ]
    author: Annotated[
        core.Principal,
        Field(
            description="The version's author principal - the core's Principal by $ref, never retyped (FR-BRN-001: each version records its author principal)."
        ),
    ]
    created_at: Annotated[
        AwareDatetime,
        Field(
            description="When the version was written - RFC 3339 UTC (the DDL's created_at)."
        ),
    ]


class DocumentSummary(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The document's id - an opaque string prefixed doc_ (CONVENTIONS, ids).",
            pattern='^doc_',
        ),
    ]
    space: Annotated[
        SpaceRef,
        Field(
            description="The document's space, by reference - its id, its name and whether it is protected."
        ),
    ]
    path: Annotated[
        str,
        Field(
            description="The document's path inside its space (the DDL's path; FR-BRN-002's documents of the space)."
        ),
    ]
    current_version: Annotated[
        VersionRef, Field(description="The document's current version, by reference.")
    ]
    updated_at: Annotated[
        AwareDatetime,
        Field(description='When the document was last updated - RFC 3339 UTC.'),
    ]


class DocumentList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[DocumentSummary],
        Field(
            description='The rows - one document per row, each with its path and its current version (FR-BRN-002).'
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class Document(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The document's id - an opaque string prefixed doc_ (CONVENTIONS, ids).",
            pattern='^doc_',
        ),
    ]
    space: Annotated[
        SpaceRef,
        Field(
            description="The document's space, by reference - its id, its name and whether it is protected."
        ),
    ]
    path: Annotated[
        str,
        Field(
            description="The document's path inside its space (the DDL's path; FR-BRN-002's documents of the space)."
        ),
    ]
    current_version: Annotated[
        VersionRef, Field(description="The document's current version, by reference.")
    ]
    updated_at: Annotated[
        AwareDatetime,
        Field(description='When the document was last updated - RFC 3339 UTC.'),
    ]
    body: Annotated[
        str,
        Field(
            description="The document's body as it stands at its current version - content of class A (D6): the data plane is where customer content is read."
        ),
    ]
    etag: Annotated[
        str,
        Field(
            description="The document's ETag - computed from its stored row (F-T64-g); the value the ETag header carries and the update's If-Match takes.",
            pattern='^"[0-9a-f]{64}"$',
        ),
    ]


class DocumentWrite(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    note: Annotated[
        str,
        Field(
            description="The write's note - why the text changed; content of class A (FR-BRN-001: each version records its note)."
        ),
    ]
    text: Annotated[
        str,
        Field(
            description="The document's new text - content of class A (FR-BRN-003's person write)."
        ),
    ]


class Flag(StrEnum):
    Removes_a_check_named_in_acceptance_criterion_2_of__swarm_ = (
        'Removes a check named in acceptance criterion 2 of ‹swarm›'
    )


class Version(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The version's id - an opaque string prefixed ver_ (CONVENTIONS, ids).",
            pattern='^ver_',
        ),
    ]
    number: Annotated[
        int,
        Field(
            description="The version's number - COMPUTED, a 1-based ordinal over the document's versions by created_at, the id the tie-break; the DDL's id is the identity (F-T64-c).",
            ge=1,
        ),
    ]
    document_id: Annotated[
        core.Id7,
        Field(
            description="The document the version belongs to - its id by $ref to the Document's (the DDL's document_id)."
        ),
    ]
    author: Annotated[
        core.Principal,
        Field(
            description="The version's author principal - the core's Principal by $ref, never retyped (FR-BRN-001: each version records its author principal)."
        ),
    ]
    note: Annotated[
        str,
        Field(description="The version's note - content of class A (the DDL's note)."),
    ]
    diff: Annotated[
        str | None,
        Field(
            description="The version's diff - null where the version carries none (the DDL's nullable diff); its text is content of class A."
        ),
    ]
    flags: Annotated[
        list[Flag],
        Field(
            description="The version's flags - an OPEN enum, the flags grow (x-open-enum: true); FR-BRN-008's example among them."
        ),
    ]
    reverted_by: Annotated[
        core.Principal | None,
        Field(
            description="Who reverted the version - the core's Principal by $ref; OMITTED while the version stands (the DDL's nullable reverted_by)."
        ),
    ] = None
    created_at: Annotated[
        AwareDatetime,
        Field(
            description="When the version was written - RFC 3339 UTC (the DDL's created_at)."
        ),
    ]


class VersionList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[Version],
        Field(
            description="The document's versions, a history never deleted, under the author filter (FR-BRN-001, FR-BRN-012)."
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class Problem409IdempotencyMismatch(ContractModel):
    type: str
    title: str
    status: Literal[409]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        Literal['idempotency_mismatch'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class RevertResult(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    reverted: Annotated[
        list[Version],
        Field(
            description='The new versions - one per reverted edit of the session, across documents (FR-BRN-004).'
        ),
    ]
    count: Annotated[
        int,
        Field(
            description="How many edits were reverted - the array's own length.", ge=0
        ),
    ]


class EditRow(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    author: Annotated[
        core.Principal,
        Field(description="Who made the edit - the core's Principal by $ref."),
    ]
    type: Annotated[str, Field(description="The edit's type - what the edit was.")]
    document: Annotated[
        DocumentSummary,
        Field(description="The document edited, by reference - the summary's fields."),
    ]
    version: Annotated[
        VersionRef, Field(description="The edit's version, by reference.")
    ]
    time: Annotated[
        AwareDatetime, Field(description='When the edit was made - RFC 3339 UTC.')
    ]


class EditList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[EditRow],
        Field(
            description='The recent edits - one row per edit: author, type, document, version and time (FR-BRN-013).'
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class Decision(StrEnum):
    keep = 'keep'
    release_as_quoted = 'release_as_quoted'


class QuarantineItem(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The quarantine item's id - a string without whitespace (the DDL's agent.brain_quarantine.id).",
            pattern='^\\S+$',
        ),
    ]
    version: Annotated[
        VersionRef, Field(description='The quarantined version, by reference.')
    ]
    passage: Annotated[
        str,
        Field(
            description="The suspicious passage - the version's text the injection filter flagged; content of class A (FR-BRN-006)."
        ),
    ]
    reason: Annotated[
        str,
        Field(
            description="Why it was flagged - the injection filter's own reason (FR-BRN-006)."
        ),
    ]
    decision: Annotated[
        Decision | None,
        Field(
            description="The person's decision - keep, or release_as_quoted; null until decided, and set with decided_by (the DDL's nullable decision; decided once)."
        ),
    ]
    decided_by: Annotated[
        core.Principal | None,
        Field(
            description="Who decided - the core's Principal by $ref; null until decided (the DDL's nullable decided_by)."
        ),
    ]


class QuarantineList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[QuarantineItem],
        Field(
            description="The quarantined versions waiting for a person's decision - one row per item (FR-BRN-006)."
        ),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class QuarantineDecision(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    decision: Annotated[
        Decision,
        Field(
            description="The decision - one of the cell's own two, keep or release_as_quoted (FR-BRN-006)."
        ),
    ]
