"""Unmanaged models of control.sql: capabilities."""

from __future__ import annotations

from django.db import models as orm

from ...db.scoping import ControlModel


class Licence(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "expires_at")
    company_id = orm.TextField()
    file = orm.BinaryField()
    seats = orm.IntegerField()
    projects = orm.IntegerField(null=True)
    expires_at = orm.DateTimeField()
    grace_until = orm.DateTimeField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "licence"
