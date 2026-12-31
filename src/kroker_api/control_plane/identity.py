# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field, RootModel

from . import core


class IdentityRole(StrEnum):
    owner = 'owner'
    tech_lead = 'tech_lead'
    product_owner = 'product_owner'
    developer = 'developer'
    designer = 'designer'
    qa = 'qa'
    viewer = 'viewer'


class MeProject(ContractModel):
    project: core.ProjectRef
    description: Annotated[
        str, Field(description="The project's description, as its people wrote it.")
    ]
    role: Annotated[
        IdentityRole,
        Field(
            description="The caller's role in the project (the roles of api/permissions.yaml)."
        ),
    ]


class IdentityTheme(StrEnum):
    dark = 'dark'
    light = 'light'


class IdentityPinnedThread(RootModel[str]):
    root: Annotated[str, Field(pattern='^cht_')]


class Preferences(ContractModel):
    theme: Annotated[
        IdentityTheme,
        Field(
            description="The console's theme; the stored value is one of a fixed set."
        ),
    ]
    pinned_threads: Annotated[
        list[IdentityPinnedThread],
        Field(
            description='The chats the person pinned, most recent first; possibly empty.'
        ),
    ]


class Me(ContractModel):
    principal: core.Principal
    projects: Annotated[
        list[MeProject],
        Field(description='One entry per project the caller is a member of.'),
    ]
    preferences: Preferences


class PreferencesPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    theme: Annotated[
        core.Theme | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    pinned_threads: Annotated[
        core.PinnedThreads | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None


class ProjectScopeItem(RootModel[str]):
    root: Annotated[str, Field(pattern='^prj_')]


class Pat(ContractModel):
    id: Annotated[str, Field(pattern='^pat_')]
    name: Annotated[
        str,
        Field(
            description='The name the person gave the token (Settings, You, My agents).'
        ),
    ]
    project_scope: Annotated[
        list[ProjectScopeItem],
        Field(
            description='The projects the token may act in; an explicit scope (FR-ID-033).',
            min_length=1,
        ),
    ]
    decision_scope: Annotated[
        bool,
        Field(
            description='Whether the token may answer decisions; opt-in at creation, default off (FR-ID-033).'
        ),
    ]
    expires_at: Annotated[
        AwareDatetime,
        Field(
            description='The expiry the person chose at creation; required, never open-ended.'
        ),
    ]
    created_at: AwareDatetime
    revoked_at: Annotated[
        AwareDatetime | None,
        Field(
            description='Set once the person revokes the token; null while it lives.'
        ),
    ]
    last_used_at: Annotated[
        AwareDatetime | None,
        Field(
            description='The last call that presented the token; null until the first.'
        ),
    ]


class PatList(ContractModel):
    items: Annotated[list[Pat], Field(description="The person's tokens, newest first.")]
    next_cursor: core.NextCursor | None


class PatCreateRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    name: Annotated[
        str, Field(description='A name the person gives the token, shown in My agents.')
    ]
    project_scope: Annotated[
        list[ProjectScopeItem],
        Field(
            description='The projects the token may act in; at least one, never "all" by default.',
            min_length=1,
        ),
    ]
    expires_at: Annotated[
        AwareDatetime,
        Field(description='When the token stops working; required at creation.'),
    ]
    decision_scope: Annotated[
        bool | None,
        Field(
            description='Whether the token may answer decisions; opt-in, off unless the person sets it.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = False


class PatCreated(Pat):
    secret: Annotated[
        str,
        Field(
            description="The token's secret, shown once in this response. The CLI and MCP clients send it as the bearer token; the server keeps only its hash, so a lost secret is revoked and recreated, never recovered."
        ),
    ]


class Problem400ValidationFailed(ContractModel):
    type: str
    title: str
    status: Literal[400]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        Literal['validation_failed'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class Problem403ProviderRefused(ContractModel):
    type: str
    title: str
    status: Literal[403]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        Literal['provider_refused'],
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class BootstrapOwnerRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    bootstrap_token: Annotated[
        str, Field(description='The token the install link carries; single-use.')
    ]


class IdentityCode(StrEnum):
    bootstrap_link_invalid = 'bootstrap_link_invalid'
    csrf_rejected = 'csrf_rejected'


class Problem403BootstrapOwner(ContractModel):
    type: str
    title: str
    status: Literal[403]
    detail: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    instance: Annotated[
        str | None, Field(json_schema_extra={'x-kroker-nonnull': True})
    ] = None
    code: Annotated[
        IdentityCode,
        Field(description='Stable Kroker error code; one of the registered codes.'),
    ]


class ProjectId(RootModel[str]):
    root: Annotated[str, Field(pattern='^prj_')]


class GatewayTokenRequest(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    project_ids: Annotated[
        list[ProjectId] | None,
        Field(
            description='The projects to mint for, each one the caller is a member of. Omitted: every project the caller is a member of.',
            json_schema_extra={'x-kroker-nonnull': True},
            min_length=1,
        ),
    ] = None


class IdentityProject(ContractModel):
    project_id: Annotated[str, Field(pattern='^prj_')]
    role: Annotated[
        IdentityRole,
        Field(
            description="The caller's role in that project (the roles of api/permissions.yaml)."
        ),
    ]


class Grant(StrEnum):
    brain_write = 'brain.write'
    brain_revert = 'brain.revert'
    brain_quarantine = 'brain.quarantine'


class BrainSpaceGrant(ContractModel):
    space_id: Annotated[str, Field(pattern='^spc_')]
    grants: list[Grant]


class GatewayTokenClaims(ContractModel):
    principal: core.Principal
    projects: Annotated[
        list[IdentityProject],
        Field(
            description="One entry per project the token is minted for, with the caller's role in it."
        ),
    ]
    brain_space_grants: Annotated[
        list[BrainSpaceGrant],
        Field(
            description='What the caller may do in each Brain space it holds grants for.'
        ),
    ]


class GatewayToken(ContractModel):
    access_token: Annotated[
        str,
        Field(
            description="The gateway token, a JWT the data-plane gateway verifies against the API's JWKS."
        ),
    ]
    token_type: Literal['Bearer']
    expires_in: Annotated[
        Literal[600],
        Field(description="The token's lifetime in seconds; ten minutes (FR-PLT-004)."),
    ]
    expires_at: Annotated[
        AwareDatetime,
        Field(
            description='When the token stops being accepted; the SPA mints again before it.'
        ),
    ]
    claims: GatewayTokenClaims
