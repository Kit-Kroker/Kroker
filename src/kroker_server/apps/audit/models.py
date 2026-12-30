"""Unmanaged models of control.sql: audit."""

from __future__ import annotations

from django.db import models as orm

from ...db.scoping import ControlModel, IdentityField


class AuditEntry(ControlModel):
    scope_project = "project"
    append_only = True

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = IdentityField()
    principal = orm.TextField()
    principal_kind = orm.TextField()
    agent_role = orm.TextField(null=True)
    on_behalf_of = orm.TextField(null=True)
    channel = orm.TextField()
    action = orm.TextField()
    object = orm.TextField()
    project = orm.TextField(null=True)
    at = orm.DateTimeField()
    policy_diff = orm.JSONField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "audit_entry"
