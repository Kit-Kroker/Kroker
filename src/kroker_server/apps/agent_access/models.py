"""Unmanaged models of control.sql: agent access."""

from __future__ import annotations

from django.db import models as orm
from django.db.models import Value

from ...db.scoping import ControlModel


class AgentAccessGrant(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "project", "agent_role", "tool")
    company_id = orm.TextField()
    project = orm.TextField()
    agent_role = orm.TextField()
    tool = orm.TextField()
    level = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "agent_access_grant"


class AgentConnection(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    project = orm.TextField()
    client = orm.TextField()
    internal = orm.TextField()
    role = orm.TextField()
    model_family = orm.TextField()
    family_verified = orm.BooleanField(db_default=Value(False))
    on_behalf_of = orm.TextField()
    token_hash = orm.TextField()
    state = orm.TextField()
    revoked_at = orm.DateTimeField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "agent_connection"


class QuotaSetting(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "project", "scope", "limit_value")
    company_id = orm.TextField()
    project = orm.TextField()
    scope = orm.TextField()
    limit_value = orm.IntegerField(db_column="limit")
    value = orm.DecimalField(max_digits=None, decimal_places=None)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "quota_setting"


class BrainSpaceSetting(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    project = orm.TextField()
    name = orm.TextField()
    protected = orm.BooleanField(db_default=Value(False))
    cap_mb = orm.IntegerField(null=True)
    role_permissions = orm.JSONField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "brain_space_setting"
