"""Unmanaged models of control.sql: events."""

from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.db import models as orm
from django.db.models import Value

from ...db.scoping import ControlModel, IdentityField


class EventHint(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "seq")
    company_id = orm.TextField()
    seq = IdentityField()
    project = orm.TextField()
    type = orm.TextField()
    run_id = orm.TextField()
    ids = ArrayField(
        orm.TextField(), db_default=Value([], output_field=ArrayField(orm.TextField()))
    )
    at = orm.DateTimeField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "event_hint"
