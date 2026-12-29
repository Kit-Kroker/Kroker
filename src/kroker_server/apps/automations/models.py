"""Unmanaged models of control.sql: automations."""

from __future__ import annotations

from django.db import models as orm
from django.db.models import Value

from ...db.scoping import ControlModel


class Automation(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    project = orm.TextField()
    name = orm.TextField()
    trigger = orm.JSONField()
    action = orm.JSONField()
    run_as = orm.TextField()
    budget_owner = orm.TextField(null=True)
    mode = orm.TextField(db_default=Value("shadow"))
    enabled = orm.BooleanField(db_default=Value(True))

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "automation"
