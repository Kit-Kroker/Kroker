"""Unmanaged models of control.sql: ingest."""

from __future__ import annotations

from django.db import models as orm

from ...db.scoping import ControlModel


class DataPlaneHeartbeat(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "at")
    company_id = orm.TextField()
    at = orm.DateTimeField()
    version = orm.TextField()
    health = orm.JSONField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "data_plane_heartbeat"
