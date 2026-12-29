# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field

from . import core


class ProjectList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[core.ProjectRef],
        Field(
            description="The projects with a board - the person's own, each the core's ProjectRef by $ref."
        ),
    ]


class Claim(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The claim record's id - a string without whitespace (the DDL's agent.task_claim.id).",
            pattern='^\\S+$',
        ),
    ]
    claimer: Annotated[
        str,
        Field(
            description='The claimant - the principal that holds the claim: a person (usr_) or an agent session (ses_).',
            pattern='^\\S+$',
        ),
    ]
    fencing_value: Annotated[
        int,
        Field(
            description="The fencing value - a whole number from one up, monotonic per task (CR-21; the DDL's bigint).",
            ge=1,
        ),
    ]
    lease_expires_at: Annotated[
        AwareDatetime, Field(description="When the claim's lease ends - RFC 3339 UTC.")
    ]
    released_at: Annotated[
        AwareDatetime | None,
        Field(
            description="When the claim was released - null while the claim is live (the DDL's nullable timestamptz)."
        ),
    ]


class BoardStatus(StrEnum):
    open = 'open'
    claimed = 'claimed'
    evidence_posted = 'evidence_posted'
    verified = 'verified'
    rejected = 'rejected'


class Task(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(
            description="The task's id - a string without whitespace, as the engine names a task (CR-01; F-T50-1).",
            pattern='^\\S+$',
        ),
    ]
    title: Annotated[
        str, Field(description="The task's title, from the plan - content of class A.")
    ]
    status: Annotated[
        BoardStatus,
        Field(
            description="The task's column - FR-SWM-034's five, a CLOSED enum (the FR's MUST list; the statuses coined by the ruling of turn 537)."
        ),
    ]
    claim: Annotated[
        Claim | None,
        Field(
            description="The task's claim - null when no claim stands; released_at set once the claim is released."
        ),
    ]
    diverged: Annotated[
        bool,
        Field(
            description='The divergence marker of FR-RUN-004 - true where the live status and the authoritative status diverge.'
        ),
    ]
    etag: Annotated[
        str,
        Field(
            description="The task's ETag - computed from its stored members (F-T63-3); the value the ETag header carries and the update's If-Match takes.",
            pattern='^"[0-9a-f]{64}"$',
        ),
    ]


class TaskList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[Task],
        Field(description="The run's tasks, one per row (FR-SWM-034's columns)."),
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class TaskPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    title: Annotated[
        str | None,
        Field(
            description='The new title - optional; omitted, the title stands.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    status: Annotated[
        BoardStatus | None,
        Field(
            description="The new column - optional; omitted, the status stands (FR-SWM-034's five). A person sets open alone from this operation: it returns the task to Open by releasing the caller's live claim. verified and rejected are Kroker's columns (FR-SWM-010, FR-SWM-034); a person writes Verified by <person> only by answering swarm.checks_undecided. claimed is board_claimTaskAsPerson and evidence_posted an agent's board.evidence. The four are refused 422 validation_failed.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class BoardKind(StrEnum):
    task_added = 'task_added'
    status_changed = 'status_changed'


class BoardEvent(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    time: Annotated[
        AwareDatetime, Field(description='When it happened - RFC 3339 UTC.')
    ]
    kind: Annotated[
        BoardKind,
        Field(description='What happened - OPEN: the kinds grow (x-open-enum: true).'),
    ]
    task: Annotated[
        core.Id5,
        Field(
            description="The task the event is about - its id by $ref to the Task's."
        ),
    ]
    actor: Annotated[
        str,
        Field(
            description="Who did it - the workflow (workflow:<run id>), an agent (agent:<name>) or a principal's id."
        ),
    ]


class BoardEventList(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[BoardEvent], Field(description="The run's events, one per row.")
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description="The page - the core's PageInfo by $ref, never retyped (F-T50-1)."
        ),
    ]


class BoardStats(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    open: Annotated[
        int,
        Field(
            description="The run's tasks on this column of FR-SWM-034's board.", ge=0
        ),
    ]
    claimed: Annotated[
        int,
        Field(
            description="The run's tasks on this column of FR-SWM-034's board.", ge=0
        ),
    ]
    evidence_posted: Annotated[
        int,
        Field(
            description="The run's tasks on this column of FR-SWM-034's board.", ge=0
        ),
    ]
    verified: Annotated[
        int,
        Field(
            description="The run's tasks on this column of FR-SWM-034's board.", ge=0
        ),
    ]
    rejected: Annotated[
        int,
        Field(
            description="The run's tasks on this column of FR-SWM-034's board.", ge=0
        ),
    ]


class BoardCode(StrEnum):
    idempotency_mismatch = 'idempotency_mismatch'
    task_locked = 'task_locked'


class Problem409ClaimConflict(ContractModel):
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
        BoardCode,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]
