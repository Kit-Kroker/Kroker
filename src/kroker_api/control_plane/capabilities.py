# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, Field


class Edition(StrEnum):
    community = 'community'
    enterprise = 'enterprise'


class Limits(ContractModel):
    seats: Annotated[int | None, Field(description='The seats the key grants.')] = None
    projects: Annotated[
        int | None, Field(description='The projects the key grants.')
    ] = None


class InlineLicence(ContractModel):
    expires_at: Annotated[AwareDatetime, Field(description='When the key expires.')]
    grace_until: Annotated[
        AwareDatetime | None,
        Field(
            description="The end of the grace period after the expiry, when the key has one; the grace is the server's rule, not a field of any request."
        ),
    ]
    read_only: Annotated[
        bool,
        Field(
            description='True once the key is past its grace: Enterprise settings are read-only and no running work stops (AS-ID-18).'
        ),
    ]


class Capabilities(ContractModel):
    edition: Annotated[
        Edition,
        Field(
            description="The install's edition; open, so a later edition adds a value."
        ),
    ]
    features: Annotated[
        dict[str, bool],
        Field(
            description='The enabled feature flags, by name (FR-ID-041): a flag appears when the key covers it, without a deploy (AS-ID-17); a never-paid feature has no flag (FR-X-015).'
        ),
    ]
    limits: Annotated[
        Limits,
        Field(
            description='The limits the licence table names - seats and projects; null where no licence sets them.'
        ),
    ]
    licence: Annotated[
        InlineLicence | None,
        Field(
            description='The stored licence of an Enterprise install; null on a Community install (AS-ID-15).'
        ),
    ]


class Licence(ContractModel):
    seats: Annotated[int, Field(description='The seats the key grants.')]
    projects: Annotated[
        int | None,
        Field(
            description='The projects the key grants; null when it sets no such limit.'
        ),
    ]
    expires_at: Annotated[AwareDatetime, Field(description='When the key expires.')]
    grace_until: Annotated[
        AwareDatetime | None,
        Field(
            description="The end of the grace period after the expiry - 30 days, the server's rule; null when the key has none."
        ),
    ]


class CapabilitiesStatus(StrEnum):
    healthy = 'healthy'
    degraded = 'degraded'
    unreachable = 'unreachable'


class PlaneCard(ContractModel):
    status: Annotated[
        CapabilitiesStatus,
        Field(
            description="The plane's health; open, so the server may name a state the list does not."
        ),
    ]
    version: Annotated[
        str, Field(description="The plane's version, as its heartbeat reports it.")
    ]
    last_heartbeat_at: Annotated[
        AwareDatetime | None,
        Field(
            description="The newest heartbeat's time; the control plane's card omits it - it answers for itself."
        ),
    ] = None


class PlaneHealth(ContractModel):
    control_plane: PlaneCard
    data_plane: PlaneCard
