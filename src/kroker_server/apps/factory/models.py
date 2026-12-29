"""Unmanaged models of control.sql: factory."""

from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.db import models as orm
from django.db.models import Value

from ...db.scoping import ControlModel


class Definition(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    kind = orm.TextField()
    name = orm.TextField()
    scope = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "definition"


class DefinitionVersion(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    definition = orm.TextField()
    scope = orm.TextField()
    content_sha = orm.TextField()
    body = orm.JSONField()
    saved_by = orm.TextField()
    created_at = orm.DateTimeField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "definition_version"


class DefinitionDraft(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "definition", "scope")
    company_id = orm.TextField()
    definition = orm.TextField()
    scope = orm.TextField()
    base_version = orm.TextField(null=True)
    changes = orm.JSONField()
    etag = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "definition_draft"


class LivePointer(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "definition", "scope")
    company_id = orm.TextField()
    definition = orm.TextField()
    scope = orm.TextField()
    version = orm.TextField()
    moved_by = orm.TextField()
    moved_at = orm.DateTimeField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "live_pointer"


class Proposal(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    project = orm.TextField()
    definition = orm.TextField()
    measurement_run_id = orm.TextField(null=True)
    state = orm.TextField()
    verdict = orm.TextField(null=True)
    now = orm.JSONField(null=True)
    proposed = orm.JSONField(null=True)
    why = orm.TextField(null=True)
    definition_change = orm.TextField()
    metrics = orm.JSONField(db_default=Value("[]", output_field=orm.JSONField()))
    applied_version = orm.TextField(null=True)
    dismissed_by = orm.TextField(null=True)
    dismissed_at = orm.DateTimeField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "proposal"


class ModelSource(ControlModel):
    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    kind = orm.TextField()
    secret_ref = orm.TextField(null=True)
    models = ArrayField(
        orm.TextField(), db_default=Value([], output_field=ArrayField(orm.TextField()))
    )
    data_terms = orm.TextField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "model_source"


class ModelRouting(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "project", "role", "model")
    company_id = orm.TextField()
    project = orm.TextField()
    role = orm.TextField()
    model = orm.TextField()
    source = orm.TextField()
    fallback = orm.TextField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "model_routing"


class Budget(ControlModel):
    scope_project = "project"
    scope_company_rows = ""

    pk = orm.CompositePrimaryKey("company_id", "scope", "project", "month")
    company_id = orm.TextField()
    scope = orm.TextField()
    project = orm.TextField(db_default=Value(""))
    month = orm.DateField()
    cap = orm.DecimalField(max_digits=None, decimal_places=None)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "budget"
