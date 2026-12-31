"""Who am I, and the person's preferences (027 T410; FR-ID-005, FR-ID-050)."""

from __future__ import annotations

import json
from typing import Any

from django.conf import settings
from django.db import transaction

from ...db.scoping import Scope, memberships_of
from ...http.etag import etag
from ...http.guard import COMPANY_WIDE, Principal
from ...http.problems import ApiProblem
from ..audit.services import record
from ..projects.models import Project
from .models import Person, PersonPreference
from .principals import shown


def _scope(projects: frozenset[str] = frozenset()) -> Scope:
    return Scope(settings.COMPANY_ID, projects)


def stored(person: str) -> dict[str, Any]:
    row = PersonPreference.objects.scoped(_scope()).filter(person=person).order_by("theme").first()
    if row is None:
        return {"theme": "dark", "pinned_threads": []}
    return {"theme": row.theme, "pinned_threads": list(row.pinned_threads)}


def tag_of(preferences: dict[str, Any]) -> str:
    return etag(json.dumps(preferences, sort_keys=True))


def me(person_id: str) -> dict[str, Any]:
    """The contract's ``Me``. The company Owner's own row names no project, so it is not listed."""
    person = Person.objects.scoped(_scope()).filter(id=person_id).get()
    roles = {
        project: role
        for project, role in memberships_of(settings.COMPANY_ID, person_id)
        if project != COMPANY_WIDE
    }
    held = Project.objects.scoped(_scope(frozenset(roles))).order_by("name", "id")
    return {
        "principal": shown(person.id, "person", {person.id: person.display_name}),
        "projects": [_membership(project, roles[project.id]) for project in held],
        "preferences": stored(person_id),
    }


def _membership(project: Any, role: str) -> dict[str, Any]:
    ref = {"id": project.id, "name": project.name}
    if project.colour:
        ref["colour"] = project.colour
    return {"project": ref, "description": project.description or "", "role": role}


def update(principal: Principal, if_match: str | None, changes: dict[str, Any]) -> dict[str, Any]:
    """Store `changes` over what is held, if `if_match` still names it."""
    # the store holds no NUL: refused here, not by the database
    if any("\x00" in thread for thread in changes.get("pinned_threads", [])):
        raise ApiProblem(422, "validation_failed", "A thread id holds no NUL.")
    with transaction.atomic():
        # one writer per person at a time, so two cannot both match the same tag
        Person.objects.scoped(_scope()).filter(id=principal.id).select_for_update().get()
        current = stored(principal.id)
        if if_match != tag_of(current):
            raise ApiProblem(
                412, "stale_if_match", "If-Match does not name the current entity tag."
            )
        wanted = {**current, **changes}
        rows = PersonPreference.objects.scoped(_scope()).filter(person=principal.id)
        rows.delete()  # the theme is in the key: one row a person, written anew
        PersonPreference.objects.create_in(_scope(), person=principal.id, **wanted)
        record(
            principal, channel=principal.channel, action="preferences.update", object=principal.id
        )
    return wanted
