# generated — do not edit
# source: api/control-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from kroker_api._base import ContractModel
from pydantic import AwareDatetime, ConfigDict, Field

from . import core


class ConnectionsStatus(StrEnum):
    connected = 'connected'
    needs_attention = 'needs_attention'
    not_connected = 'not_connected'


class Connection(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The connection's id (CONVENTIONS, ids) - the conventions' own prefix.",
            pattern='^con_',
        ),
    ]
    kind: Annotated[
        str,
        Field(
            description="The integration's kind - a slug (github, slack, sentry among them); the set is never enumerated here (F-T60-5).",
            pattern='^[a-z][a-z0-9]*(-[a-z0-9]+)*$',
        ),
    ]
    scopes: Annotated[
        list[str],
        Field(
            description='The scopes the connection holds - the review shows them before the connect takes effect (FR-CON-003).'
        ),
    ]
    egress_host: Annotated[
        str,
        Field(
            description='The host the integration adds to the egress allow-list - the review shows it (FR-CON-003).'
        ),
    ]
    secret_ref: Annotated[
        str,
        Field(
            description="The secret's REFERENCE alone, never a value: the value lives in the data plane (FR-CON-011)."
        ),
    ]
    status: Annotated[
        ConnectionsStatus,
        Field(
            description="The card's status - one of FR-CON-002's three: connected, needs attention, not connected."
        ),
    ]
    detail: Annotated[
        str,
        Field(
            description="The server's own words on the status - the card's detail (FR-CON-002)."
        ),
    ]
    connected_by: Annotated[
        str,
        Field(
            description='Who connected it - a member by her usr_ id (FR-CON-002); owners connect (FR-CON-001).',
            pattern='^usr_',
        ),
    ]
    projects: Annotated[
        list[core.ProjectRef],
        Field(
            description='The projects using it - one per project holding a binding to it (FR-CON-002).'
        ),
    ]
    etag: Annotated[
        str,
        Field(
            description="The connection's ETag - the update's If-Match takes it; the update advances it."
        ),
    ]


class ConnectionPage(ContractModel):
    items: Annotated[list[Connection], Field(description="The page's connections.")]
    page: Annotated[
        core.PageInfo,
        Field(
            description='The cursor (CONVENTIONS, lists) - next_cursor is null on the last page.'
        ),
    ]


class ConnectionCreate(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Annotated[
        str,
        Field(
            description="The integration's kind - a slug (github, slack, sentry among them); the set is never enumerated here (F-T60-5).",
            pattern='^[a-z][a-z0-9]*(-[a-z0-9]+)*$',
        ),
    ]
    scopes: Annotated[
        list[str],
        Field(
            description='The scopes the connection holds - the review shows them before the connect takes effect (FR-CON-003).'
        ),
    ]


class ConnectionReview(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The connection's id (CONVENTIONS, ids) - the conventions' own prefix.",
            pattern='^con_',
        ),
    ]
    kind: Annotated[
        str,
        Field(
            description="The integration's kind - a slug (github, slack, sentry among them); the set is never enumerated here (F-T60-5).",
            pattern='^[a-z][a-z0-9]*(-[a-z0-9]+)*$',
        ),
    ]
    scopes: Annotated[
        list[str],
        Field(
            description='The scopes the connection holds - the review shows them before the connect takes effect (FR-CON-003).'
        ),
    ]
    egress_host: Annotated[
        str,
        Field(
            description='The host the integration adds to the egress allow-list - the review shows it (FR-CON-003).'
        ),
    ]
    audit_entry: Annotated[
        bool,
        Field(
            description='Whether an audit entry will be written - true when the connect takes effect (FR-CON-003).'
        ),
    ]
    status: Annotated[
        Literal['not_connected'],
        Field(
            description='The review precedes the effect: not_connected until the consent handshake makes it take effect (F-T60-2).'
        ),
    ]


class ConnectionPatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    scopes: Annotated[
        list[str] | None,
        Field(
            description='The scopes the connection holds - the review shows them before the connect takes effect (FR-CON-003).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Binding(ContractModel):
    connection: Annotated[
        str, Field(description='The connection bound, by its id.', pattern='^con_')
    ]
    kind: Annotated[
        str,
        Field(
            description="The connection's kind - carried so the card groups without a second call (FR-CON-004).",
            pattern='^[a-z][a-z0-9]*(-[a-z0-9]+)*$',
        ),
    ]
    resource: Annotated[
        str,
        Field(
            description="The bound thing's own id in the integration - a repository, a channel, a tracker team (FR-CON-004)."
        ),
    ]


class Bindings(ContractModel):
    items: Annotated[
        list[Binding], Field(description="The project's bindings - the set as a whole.")
    ]
    etag: Annotated[
        str,
        Field(
            description="The bindings' ETag - the put's If-Match takes it; the put advances it."
        ),
    ]


class BindingsPut(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[Binding],
        Field(description='The whole set of bindings to hold; empty binds nothing.'),
    ]


class Level(StrEnum):
    none = 'none'
    read = 'read'
    write = 'write'
    test = 'test'
    comment = 'comment'


class AccessGrant(ContractModel):
    agent_role: Annotated[
        str,
        Field(
            description="The agent role - the role's id (builder, reviewer among them)."
        ),
    ]
    tool: Annotated[
        str, Field(description="The tool - a connection's kind: GitHub among them.")
    ]
    level: Annotated[
        Level,
        Field(
            description="The grant's level - none, read, write, test, comment: the DDL's own five (FR-CON-005)."
        ),
    ]


class AgentAccess(ContractModel):
    items: Annotated[
        list[AccessGrant],
        Field(description="The project's matrix - one grant per agent role and tool."),
    ]
    etag: Annotated[
        str,
        Field(
            description="The matrix's ETag - the put's If-Match takes it; the put advances it."
        ),
    ]


class AgentAccessPut(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[list[AccessGrant], Field(description='The whole matrix to hold.')]


class ConnectionsKind(StrEnum):
    api_key = 'api_key'
    coding_plan = 'coding_plan'
    cloud_iam_role = 'cloud_iam_role'
    company_gateway = 'company_gateway'


class ModelSource(ContractModel):
    id: Annotated[
        str,
        Field(
            description="The model source's id - an opaque string; the conventions name no prefix for it (F-T60-5)."
        ),
    ]
    kind: Annotated[
        ConnectionsKind,
        Field(
            description="The source's kind - the four FR-CON-010 names; the IAM role stores no secret."
        ),
    ]
    masked_credential: Annotated[
        str | None,
        Field(
            description='The masked credential - what the card shows once the value is stored in the data plane (FR-CON-010, FR-CON-011).',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    models: Annotated[list[str], Field(description='The models the source serves.')]
    data_terms: Annotated[
        str | None,
        Field(
            description="The source's data terms, in the provider's own words.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    spend_30d: Annotated[
        core.Money,
        Field(description="The source's spend over the last thirty days (FR-CON-010)."),
    ]
    set_by: Annotated[
        str,
        Field(
            description="Who set it - a member by her usr_ id (FR-CON-011's metadata).",
            pattern='^usr_',
        ),
    ]
    set_at: Annotated[
        AwareDatetime, Field(description="When it was set (FR-CON-011's metadata).")
    ]
    projects: Annotated[
        list[core.ProjectRef],
        Field(
            description="The projects binding it - the routing's rows the ground (FR-CON-011)."
        ),
    ]


class ModelSourcePage(ContractModel):
    items: Annotated[list[ModelSource], Field(description="The page's model sources.")]
    page: Annotated[
        core.PageInfo,
        Field(
            description='The cursor (CONVENTIONS, lists) - next_cursor is null on the last page.'
        ),
    ]


class ModelProviderCreate(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    kind: Annotated[
        ConnectionsKind,
        Field(
            description="The source's kind - the four FR-CON-010 names; the IAM role stores no secret."
        ),
    ]
    secret_ref: Annotated[
        str | None,
        Field(
            description="The secret's REFERENCE alone, never a value: the value lives in the data plane (FR-CON-011).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    models: Annotated[list[str], Field(description='The models the source serves.')]
    data_terms: Annotated[
        str | None,
        Field(
            description="The source's data terms, in the provider's own words.",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class RoutingEntry(ContractModel):
    role: Annotated[str, Field(description="The role routed - the role's id.")]
    model: Annotated[str, Field(description='The model the role runs on.')]
    source: Annotated[
        str, Field(description='The model source the model comes through, by its id.')
    ]
    fallback: Annotated[
        str | None,
        Field(
            description='The fallback model, when the first is unavailable.',
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None


class Fix(ContractModel):
    model: Annotated[str, Field(description='The model the role switches to.')]
    source: Annotated[
        str, Field(description='The source that model comes through, by its id.')
    ]


class Finding(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    role: Annotated[str, Field(description='The role whose choice is blocked.')]
    detail: Annotated[
        str, Field(description="The blocked choice's own word - why it is refused.")
    ]
    fix: Annotated[
        Fix,
        Field(
            description='The one-click fix - the model and the source the role switches to.'
        ),
    ]


class RoutingCheck(ContractModel):
    ok: Annotated[
        bool,
        Field(
            description='Whether the routing stands the ADR-6 check - true when no finding holds (FR-CON-012).'
        ),
    ]
    findings: Annotated[
        list[Finding],
        Field(description="The check's findings - empty when ok is true."),
    ]


class Routing(ContractModel):
    items: Annotated[
        list[RoutingEntry],
        Field(description="The project's routing - one entry per role."),
    ]
    check: Annotated[
        RoutingCheck,
        Field(description="The ADR-6 check's result on the entries as written."),
    ]
    etag: Annotated[
        str,
        Field(
            description="The routing's ETag - the put's If-Match takes it; the put advances it."
        ),
    ]


class RoutingPut(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[
        list[RoutingEntry],
        Field(description='The whole set of routing entries to hold.'),
    ]


class ConnectionsScope(StrEnum):
    company = 'company'
    project = 'project'


class Budget(ContractModel):
    scope: Annotated[
        ConnectionsScope,
        Field(
            description="The row's scope - the company's or one project's (the DDL's own CHECK)."
        ),
    ]
    project: Annotated[
        core.ProjectRef | None,
        Field(
            description="The project of a project-scoped row; required then, and absent on the company's own row (the DDL's own CHECK).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    month: Annotated[
        str,
        Field(
            description='The month the budget holds for, as YYYY-MM.',
            pattern='^[0-9]{4}-(0[1-9]|1[0-2])$',
        ),
    ]
    cap: Annotated[core.Money, Field(description='The cap for the month (FR-CON-013).')]
    used: Annotated[
        core.Money,
        Field(
            description="The used for the month - the server's own measure, read-only: no put body carries it (FR-CON-013)."
        ),
    ]


class Budgets(ContractModel):
    items: Annotated[
        list[Budget],
        Field(description="The company's row and each project's, for the month."),
    ]
    etag: Annotated[
        str,
        Field(
            description="The budgets' ETag - the put's If-Match takes it; the put advances it."
        ),
    ]


class ConnectionsItem(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    scope: Annotated[
        ConnectionsScope,
        Field(
            description="The row's scope - the company's or one project's (the DDL's own CHECK)."
        ),
    ]
    project: Annotated[
        core.ProjectRef | None,
        Field(
            description="The project of a project-scoped row; required then, and absent on the company's own row (the DDL's own CHECK).",
            json_schema_extra={'x-kroker-nonnull': True},
        ),
    ] = None
    month: Annotated[
        str,
        Field(
            description='The month the budget holds for, as YYYY-MM.',
            pattern='^[0-9]{4}-(0[1-9]|1[0-2])$',
        ),
    ]
    cap: Annotated[core.Money, Field(description='The cap for the month (FR-CON-013).')]


class BudgetsPut(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    items: Annotated[list[ConnectionsItem], Field(description='The whole set of rows to hold.')]
