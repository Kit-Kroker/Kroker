"""Unmanaged models of control.sql: chat."""

from __future__ import annotations

from django.db import models as orm

from ...db.scoping import ControlModel


class ChatThread(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    project = orm.TextField()
    run_id = orm.TextField(null=True)
    visibility = orm.TextField()
    title = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "chat_thread"


class ChatParticipant(ControlModel):
    scope_thread = True

    pk = orm.CompositePrimaryKey("company_id", "thread", "person")
    company_id = orm.TextField()
    thread = orm.TextField()
    person = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "chat_participant"


class ChatMessage(ControlModel):
    scope_thread = True

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    thread = orm.TextField()
    kind = orm.TextField()
    principal = orm.TextField()
    channel = orm.TextField()
    created_at = orm.DateTimeField()
    text = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "chat_message"


class ChatCard(ControlModel):
    scope_thread = True

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    thread = orm.TextField()
    kind = orm.TextField()
    payload_hash = orm.TextField()
    state = orm.TextField()
    confirmed_by = orm.TextField(null=True)
    confirmed_at = orm.DateTimeField(null=True)
    action = orm.TextField(null=True)
    rows = orm.JSONField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "chat_card"
