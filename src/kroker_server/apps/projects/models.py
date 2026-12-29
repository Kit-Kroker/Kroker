"""Unmanaged models of control.sql: projects."""

from __future__ import annotations

from django.db import models as orm

from ...db.scoping import ControlModel


class Project(ControlModel):
    scope_project = "id"

    pk = orm.CompositePrimaryKey("company_id", "id")
    company_id = orm.TextField()
    id = orm.TextField()
    name = orm.TextField()
    goal = orm.TextField(null=True)
    description = orm.TextField(null=True)
    colour = orm.TextField(null=True)

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "project"


class ProjectRepository(ControlModel):
    scope_project = "project"

    pk = orm.CompositePrimaryKey("company_id", "project", "repository")
    company_id = orm.TextField()
    project = orm.TextField()
    repository = orm.TextField()

    class Meta(ControlModel.Meta):
        managed = False
        db_table = "project_repository"
