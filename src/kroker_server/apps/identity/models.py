"""Unmanaged models of control.sql: identity."""

from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.db import models as orm
from django.db.models import Value

from ...db.scoping import ControlModel


class Company(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    name = orm.TextField()
    licence_ref = orm.TextField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "company"


class Person(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    oidc_subject = orm.TextField()
    email = orm.TextField()
    display_name = orm.TextField()
    title = orm.TextField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "person"


class Membership(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    person = orm.TextField()
    project = orm.TextField()
    role = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "membership"


class Invite(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    project = orm.TextField()
    role = orm.TextField()
    email = orm.TextField()
    expires_at = orm.DateTimeField()
    accepted_at = orm.DateTimeField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "invite"


class Pat(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    person = orm.TextField()
    token_hash = orm.TextField()
    project_scope = ArrayField(
        orm.TextField(), db_default=Value([], output_field=ArrayField(orm.TextField()))
    )
    decision_scope = orm.BooleanField(db_default=Value(False))
    expires_at = orm.DateTimeField(null=True)
    revoked_at = orm.DateTimeField(null=True)
    last_used_at = orm.DateTimeField(null=True)
    name = orm.TextField()
    created_at = orm.DateTimeField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "pat"


class PersonPreference(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "person", "theme")
    company_id = orm.TextField()
    person = orm.TextField()
    theme = orm.TextField()
    pinned_threads = ArrayField(
        orm.TextField(), db_default=Value([], output_field=ArrayField(orm.TextField()))
    )

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "person_preference"


class BootstrapLink(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "token_hash")
    company_id = orm.TextField()
    token_hash = orm.TextField()
    used_at = orm.DateTimeField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "bootstrap_link"


class SignInSession(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "token_hash")
    company_id = orm.TextField()
    token_hash = orm.TextField()
    person = orm.TextField()
    csrf_hash = orm.TextField()
    created_at = orm.DateTimeField()
    expires_at = orm.DateTimeField()
    revoked_at = orm.DateTimeField(null=True)
    last_seen_at = orm.DateTimeField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "sign_in_session"


class SignInRequest(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "state_hash")
    company_id = orm.TextField()
    state_hash = orm.TextField()
    code_verifier = orm.TextField()
    nonce = orm.TextField()
    return_to = orm.TextField(null=True)
    created_at = orm.DateTimeField()
    expires_at = orm.DateTimeField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "sign_in_request"
