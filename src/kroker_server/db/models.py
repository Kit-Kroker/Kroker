"""The control store's table no app owns."""

from __future__ import annotations

from django.db import models as orm

from .scoping import ControlModel


class IdempotencyKey(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "principal", "operation", "key")
    company_id = orm.TextField()
    key = orm.TextField()
    principal = orm.TextField()
    operation = orm.TextField()
    body_hash = orm.TextField()
    response_ref = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "idempotency_key"
