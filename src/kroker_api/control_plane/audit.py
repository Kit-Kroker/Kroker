# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from typing import Annotated, Any

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, Field

from . import core


class PolicyDiff(ContractModel):
    before: Annotated[
        dict[str, Any] | None,
        Field(description='The policy as it stood; null for a creation.'),
    ]
    after: Annotated[
        dict[str, Any] | None,
        Field(description='The policy as it stands; null for a removal.'),
    ]


class AuditEntry(ContractModel):
    id: Annotated[
        int,
        Field(
            description="The entry's id: the table's bigint identity - an integer, no prefix."
        ),
    ]
    principal: core.Principal
    channel: core.Channel
    action: Annotated[str, Field(description="What was done - the action's name.")]
    object: Annotated[
        str,
        Field(
            description="What it was done to - the object's id, or its title as the server quotes it."
        ),
    ]
    project: Annotated[
        core.ProjectRef | None,
        Field(
            description='The project the change belongs to, when it belongs to one; null otherwise (the column is nullable).'
        ),
    ] = None
    at: Annotated[
        AwareDatetime,
        Field(description='When it was done; the list is ordered by it, newest first.'),
    ]
    policy_diff: Annotated[
        PolicyDiff | None,
        Field(
            description='For a policy change, the before and the after (FR-ID-070); null for every other change, and never required - an entry that changes no policy has none.'
        ),
    ] = None


class AuditEntryList(ContractModel):
    items: Annotated[list[AuditEntry], Field(description='The entries of the page.')]
    next_cursor: core.NextCursor | None
