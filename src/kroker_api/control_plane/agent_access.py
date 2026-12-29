# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field

from . import core


class Client(StrEnum):
    claude_code = 'claude_code'
    codex_cli = 'codex_cli'
    cursor = 'cursor'
    mcp_client = 'mcp_client'


class AgentAccessRole(StrEnum):
    researcher = 'researcher'
    builder = 'builder'
    reviewer = 'reviewer'
    auditor = 'auditor'
    coordinator = 'coordinator'


class AgentAccessState(StrEnum):
    live = 'live'
    waiting_for_first_call = 'waiting_for_first_call'
    ended = 'ended'
    revoked = 'revoked'


class AgentConnection(ContractModel):
    avatar: Annotated[
        str | None,
        Field(
            description="The agent's avatar (FR-GW-015) - class D; a client outside the four may have none.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    id: Annotated[
        str,
        Field(
            description="The session's id (CONVENTIONS, ids) - the conventions' own ses_ prefix.",
            pattern='^ses_',
        ),
    ]
    client: Annotated[
        Client,
        Field(
            description="The client the session runs as - one of FR-GW-016's four: Claude Code, Codex CLI, Cursor, any MCP client; the set can grow."
        ),
    ]
    internal: Annotated[
        bool,
        Field(
            description="Internal or external (FR-GW-015) - the server's own: false for every client the enum names (FR-GW-007)."
        ),
    ]
    on_behalf_of: Annotated[
        str,
        Field(
            description='On whose behalf the session acts - a person by her usr_ id or a project by its prj_ id: an id, not one of two values (FR-GW-016).',
            pattern='^(usr_|prj_)',
        ),
    ]
    project: Annotated[
        core.ProjectRef,
        Field(
            description="Where it works - the project, by the core's ProjectRef (FR-GW-015)."
        ),
    ]
    created_at: Annotated[
        AwareDatetime,
        Field(
            description="Since when the session exists (FR-GW-015); no column of the DDL's holds it (F-T61-4)."
        ),
    ]
    role: Annotated[
        AgentAccessRole,
        Field(
            description="The session's role - one of FR-GW-002's five, locked: it never changes during a session (FR-GW-017)."
        ),
    ]
    model_family: Annotated[
        str,
        Field(
            description='The model family, declared at the connect and not verified (FR-GW-012).'
        ),
    ]
    family_verified: Annotated[
        bool,
        Field(
            description="Whether the family was verified - the DDL's own column; a declared family is not (FR-GW-012)."
        ),
    ]
    tools: Annotated[
        list[str],
        Field(
            description="The tools granted - the role's own row of FR-GW-002, one tool per item."
        ),
    ]
    state: Annotated[
        AgentAccessState,
        Field(
            description="The session's state - one of FR-GW-015's four: live, waiting for the first call, ended, revoked."
        ),
    ]
    revoked_at: Annotated[
        AwareDatetime | None,
        Field(
            description='When the session was revoked - set by the revoke (FR-GW-008), null until then.'
        ),
    ] = None


class AgentConnectionPage(ContractModel):
    items: Annotated[
        list[AgentConnection], Field(description="The page's agent sessions.")
    ]
    page: Annotated[
        core.PageInfo,
        Field(
            description='The cursor (CONVENTIONS, lists) - next_cursor is null on the last page.'
        ),
    ]


class AgentConnectionCreate(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    client: Annotated[
        Client,
        Field(
            description="The client the session runs as - one of FR-GW-016's four: Claude Code, Codex CLI, Cursor, any MCP client; the set can grow."
        ),
    ]
    on_behalf_of: Annotated[
        str,
        Field(
            description='On whose behalf the session acts - a person by her usr_ id or a project by its prj_ id: an id, not one of two values (FR-GW-016).',
            pattern='^(usr_|prj_)',
        ),
    ]
    role: Annotated[
        AgentAccessRole,
        Field(
            description="The session's role - one of FR-GW-002's five, locked: it never changes during a session (FR-GW-017)."
        ),
    ]
    project: Annotated[
        core.ProjectRef,
        Field(
            description="The project the session works in, by the core's ProjectRef - the DDL's own NOT NULL column; the path carries none."
        ),
    ]
    model_family: Annotated[
        str,
        Field(
            description='The model family, declared at the connect and not verified (FR-GW-012).'
        ),
    ]


class AgentConnectionCreated(ContractModel):
    session: Annotated[
        AgentConnection,
        Field(
            description="The session the create started: waiting for its first call, the role's tools granted (FR-GW-016)."
        ),
    ]
    command: Annotated[
        str,
        Field(
            description="The copyable command to paste into the client (FR-GW-016) - shown ONCE: it carries the session's credential."
        ),
    ]


class QuotaSetting(ContractModel):
    scope: Annotated[
        str,
        Field(
            description="The quota's scope - the counting unit FR-GW-009 names (per session, experiment, swarm, project-day); the DDL holds no CHECK and the set is not enumerated here (F-T61-4)."
        ),
    ]
    limit: Annotated[
        int, Field(description="The quota's limit - the DDL's own integer.")
    ]
    value: Annotated[
        float,
        Field(
            description="The quota's value - the DDL's own numeric; never the usage, which is the data plane's (CR-14)."
        ),
    ]


class Quotas(ContractModel):
    items: Annotated[
        list[QuotaSetting],
        Field(description="The project's quota settings - the whole set."),
    ]
    etag: Annotated[
        str,
        Field(
            description="The quotas' ETag - the put's If-Match takes it; the put advances it."
        ),
    ]


class AgentAccessItem(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    scope: Annotated[
        str,
        Field(
            description="The quota's scope - the counting unit FR-GW-009 names (per session, experiment, swarm, project-day); the DDL holds no CHECK and the set is not enumerated here (F-T61-4)."
        ),
    ]
    limit: Annotated[
        int, Field(description="The quota's limit - the DDL's own integer.")
    ]
    value: Annotated[
        float,
        Field(
            description="The quota's value - the DDL's own numeric; never the usage, which is the data plane's (CR-14)."
        ),
    ]


class QuotasPut(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[AgentAccessItem], Field(description='The whole set of settings to hold.')
    ]


class RolePermission(ContractModel):
    read: Annotated[
        bool,
        Field(
            description='Whether the role reads the space - true for every role on a protected one (FR-BRN-014).'
        ),
    ]
    write: Annotated[
        bool,
        Field(
            description='Whether the role writes the space - false where the matrix reads a dash.'
        ),
    ]


class RolePermissions(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    researcher: Annotated[
        RolePermission, Field(description="The researcher's line of the matrix.")
    ]
    builder: Annotated[
        RolePermission, Field(description="The builder's line of the matrix.")
    ]
    reviewer: Annotated[
        RolePermission, Field(description="The reviewer's line of the matrix.")
    ]
    auditor: Annotated[
        RolePermission, Field(description="The auditor's line of the matrix.")
    ]
    coordinator: Annotated[
        RolePermission, Field(description="The coordinator's line of the matrix.")
    ]


class BrainSpace(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The Brain space's id (CONVENTIONS, ids) - the conventions' own spc_ prefix.",
            pattern='^spc_',
        ),
    ]
    project: Annotated[
        core.ProjectRef,
        Field(
            description="The project the space belongs to, by the core's ProjectRef."
        ),
    ]
    name: Annotated[
        str, Field(description="The space's name - class C, the DDL's own mark.")
    ]
    protected: Annotated[
        bool,
        Field(
            description='Whether the space is protected - the Lab rules space: read for every role, not editable (FR-BRN-014).'
        ),
    ]
    cap_mb: Annotated[
        int | None,
        Field(
            description="The space's storage cap in megabytes - null when none is set."
        ),
    ] = None
    role_permissions: Annotated[
        RolePermissions,
        Field(
            description="The matrix, agent role by space (FR-BRN-014): one line for each of FR-GW-002's five roles; a role outside them is refused."
        ),
    ]
    etag: Annotated[
        str,
        Field(
            description="The space's ETag - the put's If-Match takes it; the put advances it."
        ),
    ]


class BrainSpacePage(ContractModel):
    items: Annotated[list[BrainSpace], Field(description="The page's Brain spaces.")]
    page: Annotated[
        core.PageInfo,
        Field(
            description='The cursor (CONVENTIONS, lists) - next_cursor is null on the last page.'
        ),
    ]


class BrainSpacePut(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    role_permissions: Annotated[
        RolePermissions,
        Field(
            description="The matrix, agent role by space (FR-BRN-014): one line for each of FR-GW-002's five roles; a role outside them is refused."
        ),
    ]
    cap_mb: Annotated[
        int | None,
        Field(
            description="The space's storage cap in megabytes - null when none is set."
        ),
    ] = None
