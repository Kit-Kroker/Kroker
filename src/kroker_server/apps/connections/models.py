"""Unmanaged models of control.sql: connections."""

from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.db import models as orm
from django.db.models import Value

from ...db.scoping import ControlModel


class Connection(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    kind = orm.TextField()
    scopes = ArrayField(
        orm.TextField(), db_default=Value([], output_field=ArrayField(orm.TextField()))
    )
    egress_host = orm.TextField()
    secret_ref = orm.TextField()
    status = orm.TextField()
    connected_by = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "connection"


class Binding(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "project", "connection", "resource")
    company_id = orm.TextField()
    project = orm.TextField()
    connection = orm.TextField()
    resource = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "binding"


class SecretRef(ControlModel):
    """A secret reference and who wrote it (CR-P3-11): never the secret."""

    pk = orm.CompositePrimaryKey("company_id", "ref")
    company_id = orm.TextField()
    ref = orm.TextField()
    kind = orm.TextField()
    masked_credential = orm.TextField(null=True)
    set_by = orm.TextField()
    set_at = orm.DateTimeField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "secret_ref"
