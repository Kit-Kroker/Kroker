# generated — do not edit
# source: api/ingest/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel

from ._internal import AccessGrant, ProjectRef, QuotaSetting


class AgentAccessLookup(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    project_id: Annotated[
        str,
        Field(description='Target project identifier.', pattern='^prj_[A-Za-z0-9_-]+$'),
    ]
    items: Annotated[
        list[AccessGrant],
        Field(description='Role-to-tool access grants defined for the project.'),
    ]


class LookupsKind(StrEnum):
    api_key = 'api_key'
    coding_plan = 'coding_plan'
    cloud_iam_role = 'cloud_iam_role'
    company_gateway = 'company_gateway'


class BoundProject(RootModel[str]):
    root: Annotated[str, Field(pattern='^prj_[A-Za-z0-9_-]+$')]


class SecretRefMetadata(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    ref: Annotated[
        str,
        Field(
            description='Canonical secret reference name.',
            pattern='^(?:company/[a-z0-9][a-z0-9_-]*|project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*)$',
        ),
    ]
    kind: Annotated[LookupsKind, Field(description='Secret credential kind.')]
    masked_credential: Annotated[
        str | None,
        Field(
            description='Masked display hint (e.g. trailing four characters); never the secret value.'
        ),
    ] = None
    set_by: Annotated[
        str,
        Field(
            description='Person principal identifier who last wrote the secret.',
            pattern='^usr_[A-Za-z0-9_-]+$',
        ),
    ]
    set_at: Annotated[
        AwareDatetime,
        Field(description='RFC 3339 UTC timestamp when the secret was last written.'),
    ]
    bound_projects: Annotated[
        list[BoundProject],
        Field(description='Project identifiers bound to this secret reference.'),
    ]


class Mode(StrEnum):
    shadow = 'shadow'
    live = 'live'


class RunAsLookup(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    automation_id: Annotated[
        str, Field(description='Automation identifier.', pattern='^aut_[A-Za-z0-9_-]+$')
    ]
    project_id: Annotated[
        str,
        Field(description='Owning project identifier.', pattern='^prj_[A-Za-z0-9_-]+$'),
    ]
    run_as: Annotated[
        str,
        Field(
            description='Effective principal under whose permissions the automation executes.',
            pattern='^(?:usr_[A-Za-z0-9_-]+|kroker)$',
        ),
    ]
    budget_owner: Annotated[
        str,
        Field(
            description='Person identifier billed for automation runs.',
            pattern='^usr_[A-Za-z0-9_-]+$',
        ),
    ]
    mode: Annotated[Mode, Field(description='Automation execution mode.')]
    enabled: Annotated[
        bool, Field(description='Whether the automation is enabled to run.')
    ]
    automation_context: Annotated[
        Literal[True],
        Field(
            description='Always true for automation runs so person-only actions are refused.'
        ),
    ]


class LookupsRole(StrEnum):
    researcher = 'researcher'
    builder = 'builder'
    reviewer = 'reviewer'
    auditor = 'auditor'
    coordinator = 'coordinator'


class State(StrEnum):
    live = 'live'
    waiting_for_first_call = 'waiting_for_first_call'
    ended = 'ended'
    revoked = 'revoked'


class LookupsType(StrEnum):
    person = 'person'
    project = 'project'


class LookupsOnBehalfOf(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    type: LookupsType
    id: Annotated[str, Field(pattern='^(?:usr|prj)_[A-Za-z0-9_-]+$')]


class AgentSessionLookup(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(description='Agent session identifier.', pattern='^ses_[A-Za-z0-9_-]+$'),
    ]
    project_id: Annotated[
        str,
        Field(
            description='Project the session is bound to.',
            pattern='^prj_[A-Za-z0-9_-]+$',
        ),
    ]
    role: Annotated[
        LookupsRole, Field(description='Locked agent permission role for this session.')
    ]
    state: Annotated[
        State, Field(description='Current lifecycle state of the session.')
    ]
    revoked_at: Annotated[
        AwareDatetime | None,
        Field(
            description='RFC 3339 UTC timestamp when revoked; null while not revoked.'
        ),
    ]
    model_family: Annotated[
        str, Field(description='Declared model family for the session.')
    ]
    family_verified: Annotated[
        bool,
        Field(description='Whether the control plane verified the model family claim.'),
    ]
    on_behalf_of: Annotated[
        LookupsOnBehalfOf, Field(description='Principal on whose behalf the session acts.')
    ]
    on_behalf_of_active: Annotated[
        bool,
        Field(
            description='True while the on-behalf-of principal still holds active membership in project_id; false on revocation or lost membership.'
        ),
    ]
    current_permissions: Annotated[
        list[str],
        Field(
            description='Effective permission intersection for the next tool call; empty when revoked or membership lost.'
        ),
    ]
    tools: Annotated[
        list[str],
        Field(
            description='Effective allowed gateway tool names for the next call; empty when revoked or membership lost.'
        ),
    ]


class BrainSpacePermissionItem(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    id: Annotated[
        str,
        Field(description='Brain space identifier.', pattern='^spc_[A-Za-z0-9_-]+$'),
    ]
    name: Annotated[str, Field(description='Brain space display name.')]
    protected: Annotated[
        bool,
        Field(
            description='Whether writes require approval / protected revert workflow.'
        ),
    ]
    cap_mb: Annotated[
        int | None,
        Field(description='Storage cap in megabytes, or null when uncapped.', ge=1),
    ]
    role_permissions: Annotated[
        dict[str, list[str]],
        Field(
            description='Mapping of role id to granted Brain permissions on this space.'
        ),
    ]


class BrainSpacePermissionsLookup(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    project_id: Annotated[
        str,
        Field(description='Target project identifier.', pattern='^prj_[A-Za-z0-9_-]+$'),
    ]
    items: Annotated[
        list[BrainSpacePermissionItem],
        Field(description='Brain space settings and role permissions for the project.'),
    ]


class QuotaSettingsLookup(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    project_id: Annotated[
        str,
        Field(description='Target project identifier.', pattern='^prj_[A-Za-z0-9_-]+$'),
    ]
    items: Annotated[
        list[QuotaSetting],
        Field(
            description='Control-plane quota settings for the project (no live usage counters).'
        ),
    ]


class Kty(StrEnum):
    RSA = 'RSA'
    EC = 'EC'


class Alg(StrEnum):
    RS256 = 'RS256'
    ES256 = 'ES256'


class Crv(StrEnum):
    P_256 = 'P-256'


class Jwk(ContractModel):
    kty: Annotated[Kty, Field(description="The key's family.")]
    use: Annotated[Literal['sig'], Field(description='A signing key alone.')]
    alg: Annotated[Alg, Field(description='The algorithm the key signs with.')]
    kid: Annotated[
        str,
        Field(
            description="The key's id; the token's `kid` header names it.",
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ]
    n: Annotated[
        str | None,
        Field(
            description="An RSA key's modulus.",
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ] = None
    e: Annotated[
        str | None,
        Field(
            description="An RSA key's public exponent.",
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ] = None
    crv: Annotated[
        Crv | None,
        Field(
            description="An EC key's curve.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    x: Annotated[
        str | None,
        Field(
            description="An EC key's x coordinate.",
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ] = None
    y: Annotated[
        str | None,
        Field(
            description="An EC key's y coordinate.",
            json_schema_extra={'x-kroker-nonnull': True},
            pattern='^[A-Za-z0-9_-]+$',
        ),
    ] = None


class JwkSet(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    keys: Annotated[
        list[Jwk],
        Field(
            description='The public signing keys - at least one, each named by its `kid`.',
            min_length=1,
        ),
    ]


class ProjectRefsLookup(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[ProjectRef],
        Field(
            description='The project refs found, in the order asked for; an id that does not exist is absent.'
        ),
    ]
