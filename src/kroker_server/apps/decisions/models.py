"""Unmanaged models of control.sql: decisions."""

from __future__ import annotations

from django.db import models as orm

from ...db.scoping import ControlModel


class Deciders(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "project", "decision_kind", "role")
    company_id = orm.TextField()
    project = orm.TextField()
    decision_kind = orm.TextField()
    role = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "deciders"
