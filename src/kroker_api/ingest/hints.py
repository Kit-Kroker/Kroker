# generated — do not edit
# source: api/ingest/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field

from ._internal import Channel, Principal


class HintsAccepted(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    accepted: Annotated[
        int, Field(description='Number of event hints accepted from the batch.', ge=1)
    ]


class Status(StrEnum):
    healthy = 'healthy'
    degraded = 'degraded'
    unreachable = 'unreachable'


class HeartbeatWrite(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    at: Annotated[
        AwareDatetime,
        Field(
            description='RFC 3339 UTC timestamp when the data plane emitted the heartbeat.'
        ),
    ]
    version: Annotated[
        str, Field(description='Running data-plane build or release version.')
    ]
    status: Annotated[
        Status,
        Field(
            description='Reported data-plane health state (open enum matching PlaneCard).'
        ),
    ]
    health: Annotated[
        dict[str, Any],
        Field(
            description='Structured operational health summary (class-D metadata only).'
        ),
    ]


class HeartbeatAck(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    recorded_at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 UTC timestamp recorded by the control plane.'),
    ]
    status: Annotated[Status, Field(description='Recorded data-plane health status.')]


class PolicyDiff(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    before: Annotated[
        dict[str, Any] | None,
        Field(description='Policy state before the change; null for creation.'),
    ]
    after: Annotated[
        dict[str, Any] | None,
        Field(description='Policy state after the change; null for removal.'),
    ]


class AuditEntryWrite(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    principal: Principal
    channel: Channel
    action: Annotated[
        str, Field(description='Operational action name performed on the data plane.')
    ]
    object: Annotated[
        str, Field(description='Target object identifier (never class-A content).')
    ]
    project: Annotated[
        str | None,
        Field(
            description='Project identifier when the audit row is project-scoped; null otherwise.',
            pattern='^prj_[A-Za-z0-9_-]+$',
        ),
    ] = None
    at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 UTC timestamp when the audited action occurred.'),
    ]
    policy_diff: Annotated[
        PolicyDiff | None,
        Field(
            description='Optional before/after policy metadata for policy mutations; null otherwise.'
        ),
    ] = None


class AuditEntryCreated(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        int,
        Field(
            description='Assigned bigint identity of the control-plane audit_entry row.',
            ge=1,
        ),
    ]
    at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 UTC timestamp stored on the audit row.'),
    ]
