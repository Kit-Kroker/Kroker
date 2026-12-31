"""Company, projects, people, members and invites (027 T412; FR-ID-010..015).

The company-wide Owner is a membership of role ``owner`` with the project ``""``. That row is never
a project and never a member. What the caller may not see answers as what does not exist.
"""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ...db.scoping import Scope, memberships_of
from ...http import idempotency
from ...http.etag import etag
from ...http.guard import COMPANY_WIDE, Principal, authorize
from ...http.paging import page
from ...http.problems import ApiProblem
from ..audit.services import record
from ..identity.models import Company, Invite, Membership, Person
from ..identity.principals import person_names, shown
from .models import Project

OWNER = "owner"
INVITE_LIFE = timedelta(days=14)
MAX_NAME, MAX_EMAIL = 200, 320
# what a project's stored settings read as where they say nothing
DEFAULT_SETTINGS = {
    "escalation_timeout_minutes": 30,
    "budget_increment_usd": 10,
    "swarm_idle_limit_days": 14,
    "gate_deadline_days": 7,
}


def _scope(projects: frozenset[str] = frozenset(), *, wide: bool = False) -> Scope:
    return Scope(settings.COMPANY_ID, projects, company_wide=wide)


def _not_found() -> ApiProblem:
    return ApiProblem(404, "not_found", "Nothing of yours has that id.")


def _invalid(detail: str) -> ApiProblem:
    return ApiProblem(422, "validation_failed", detail)


def _standing(person: str) -> tuple[bool, dict[str, str]]:
    """Whether `person` is the company Owner, and their role by project, as of now."""
    held = memberships_of(settings.COMPANY_ID, person)
    roles = {project: role for project, role in held if project != COMPANY_WIDE}
    return (COMPANY_WIDE, OWNER) in held, roles


def visible(principal: Principal, project_id: str) -> Any:
    """The project, if the caller is a member of it or the company Owner."""
    company_owner, roles = _standing(principal.id)
    if "\x00" in project_id or (not company_owner and project_id not in roles):
        raise _not_found()
    project = Project.objects.scoped(_scope(frozenset({project_id}))).first()
    if project is None:
        raise _not_found()
    return project


# --- the company ----------------------------------------------------------------------------------


def _companies() -> Any:
    return Company.objects.scoped(_scope()).filter(id=settings.COMPANY_ID)


def _company_shape(company: Any) -> dict[str, Any]:
    return {"id": company.id, "name": company.name, "licence_ref": company.licence_ref}


def tag_of(shape: dict[str, Any]) -> str:
    return etag(json.dumps(shape, sort_keys=True))


def company(principal: Principal) -> dict[str, Any]:
    authorize(principal, "projects_getCompany")
    held = _companies().first()
    if held is None:  # nobody owns the company yet, so there is none
        raise _not_found()
    return _company_shape(held)


def update_company(
    principal: Principal, if_match: str | None, changes: dict[str, Any]
) -> dict[str, Any]:
    authorize(principal, "projects_updateCompany")
    name = changes.get("name")
    if name is not None and not (name.strip() and len(name) <= MAX_NAME):
        raise _invalid("The company's name is 1 to 200 characters.")
    if any("\x00" in value for value in changes.values() if value is not None):
        raise _invalid("A value holds no NUL.")
    with transaction.atomic():
        held = _companies().select_for_update().first()
        if held is None:
            raise _not_found()
        if if_match != tag_of(_company_shape(held)):
            detail = "If-Match does not name the current entity tag."
            raise ApiProblem(412, "stale_if_match", detail)
        if changes:
            _companies().update(**changes)
        record(principal, channel=principal.channel, action="company.update", object=held.id)
        return _company_shape(_companies().get())


# --- projects -------------------------------------------------------------------------------------


def _project_shape(project: Any) -> dict[str, Any]:
    return {
        "id": project.id,
        "name": project.name,
        "goal": project.goal,
        "description": project.description,
        "colour": project.colour,
        "settings": {**DEFAULT_SETTINGS, **project.settings},
    }


_PROJECT_TEXT = ("name", "goal", "description", "colour")


def _check_project(values: dict[str, Any]) -> None:
    """What the contract's types do not say of a written project."""
    if "name" in values:
        name = values["name"]
        if name is None or not name.strip() or len(name) > MAX_NAME:
            raise _invalid("A project's name is 1 to 200 characters.")
    if any("\x00" in (values.get(field) or "") for field in _PROJECT_TEXT):
        raise _invalid("A value holds no NUL.")
    if "settings" in values and values["settings"] is None:
        raise _invalid("The settings are given whole, or not at all.")


def create_project(principal: Principal, *, values: dict[str, Any], key: str) -> dict[str, Any]:
    """A project, with whoever made it as its Owner (AS-ID-07)."""
    authorize(principal, "projects_createProject")
    _check_project(values)

    def create() -> tuple[int, str]:
        project_id = f"prj_{uuid.uuid4().hex}"
        scope = _scope(frozenset({project_id}))
        Project.objects.create_in(scope, id=project_id, **values)
        Membership.objects.create_in(
            scope,
            id=f"mbr_{uuid.uuid4().hex}",
            person=principal.id,
            project=project_id,
            role=OWNER,
        )
        record(
            principal,
            channel=principal.channel,
            action="project.create",
            object=project_id,
            project=project_id,
        )
        return 201, project_id

    _, project_id = idempotency.run(
        _scope(),
        principal=principal.id,
        operation="projects_createProject",
        key=key,
        body=json.dumps(values, sort_keys=True).encode(),
        action=create,
    )
    return _project_shape(Project.objects.scoped(_scope(frozenset({project_id}))).get())


def update_project(
    principal: Principal, project_id: str, if_match: str | None, changes: dict[str, Any]
) -> dict[str, Any]:
    """The given fields replaced; `settings` is replaced whole."""
    visible(principal, project_id)
    authorize(principal, "projects_updateProject", project=project_id)
    _check_project(changes)
    projects = Project.objects.scoped(_scope(frozenset({project_id})))
    with transaction.atomic():
        held = projects.select_for_update().first()
        if held is None:
            raise _not_found()
        before = _project_shape(held)
        if if_match != tag_of(before):
            detail = "If-Match does not name the current entity tag."
            raise ApiProblem(412, "stale_if_match", detail)
        if changes:
            projects.update(**changes)
        after = _project_shape(projects.get())
        diff = None
        if before["settings"] != after["settings"]:
            diff = {"before": before["settings"], "after": after["settings"]}
        record(
            principal,
            channel=principal.channel,
            action="project.update",
            object=project_id,
            project=project_id,
            policy_diff=diff,
        )
        return after


def list_projects(principal: Principal, *, cursor: str | None, limit: int | None) -> dict[str, Any]:
    authorize(principal, "projects_listProjects")
    company_owner, roles = _standing(principal.id)
    scope = _scope(wide=True) if company_owner else _scope(frozenset(roles))
    rows, next_cursor = page(
        Project.objects.scoped(scope), ("name", "id"), cursor=cursor, limit=limit
    )
    return {"items": [_project_shape(row) for row in rows], "next_cursor": next_cursor}


def get_project(principal: Principal, project_id: str) -> dict[str, Any]:
    project = visible(principal, project_id)
    authorize(principal, "projects_getProject", project=project_id)
    return _project_shape(project)


# --- people and members ---------------------------------------------------------------------------


def list_people(principal: Principal, *, cursor: str | None, limit: int | None) -> dict[str, Any]:
    """Everyone for the company Owner; else those who share a project, with those projects."""
    authorize(principal, "projects_listPeople")
    company_owner, roles = _standing(principal.id)
    scope = _scope(wide=True) if company_owner else _scope(frozenset(roles))
    memberships = Membership.objects.scoped(scope).exclude(project=COMPANY_WIDE)
    people = Person.objects.scoped(_scope())
    if not company_owner:
        people = people.filter(id__in=memberships.values("person"))
    rows, next_cursor = page(people, ("id",), cursor=cursor, limit=limit)
    theirs = list(memberships.filter(person__in=[row.id for row in rows]).order_by("project"))
    named = {
        project.id: project
        for project in Project.objects.scoped(_scope(frozenset(m.project for m in theirs)))
    }
    return {
        "items": [_person_shape(row, theirs, named) for row in rows],
        "next_cursor": next_cursor,
    }


def _ref(project: Any) -> dict[str, str]:
    ref = {"id": project.id, "name": project.name}
    if project.colour:
        ref["colour"] = project.colour
    return ref


def _person_shape(person: Any, memberships: list[Any], named: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": person.id,
        "email": person.email,
        "display_name": person.display_name,
        "title": person.title,
        "projects": [
            {"project": _ref(named[m.project]), "role": m.role}
            for m in memberships
            if m.person == person.id and m.project in named
        ],
    }


def _members(project_id: str) -> Any:
    return Membership.objects.scoped(_scope(frozenset({project_id}))).filter(project=project_id)


def list_members(
    principal: Principal, project_id: str, *, cursor: str | None, limit: int | None
) -> dict[str, Any]:
    visible(principal, project_id)
    authorize(principal, "projects_listMembers", project=project_id)
    rows, next_cursor = page(_members(project_id), ("id",), cursor=cursor, limit=limit)
    names = person_names({row.person for row in rows})
    return {"items": [_member_shape(row, names) for row in rows], "next_cursor": next_cursor}


def member_tag(member: Any) -> str:
    """A member's entity tag: what a role change is made against (CR-P3-09)."""
    return etag(json.dumps([member.id, member.role]))


def _member_shape(member: Any, names: dict[str, str]) -> dict[str, Any]:
    return {
        "id": member.id,
        "person": shown(member.person, "person", names),
        "role": member.role,
        "etag": member_tag(member),
    }


def change_member_role(
    principal: Principal, project_id: str, member_id: str, if_match: str | None, role: str
) -> dict[str, Any]:
    """Only an Owner grants or removes Owner (FR-ID-013); it holds from the next request."""
    visible(principal, project_id)
    if "\x00" in member_id:
        raise _not_found()
    with transaction.atomic():
        # every row of the project, in one order: two Owners changing each other take turns, and
        # the second is judged by the role it is left with
        rows = list(_members(project_id).order_by("id").select_for_update())
        member = next((row for row in rows if row.id == member_id), None)
        authorize(
            principal,
            "projects_changeMemberRole",
            project=project_id,
            target_is_owner=role == OWNER or (member is not None and member.role == OWNER),
        )
        if member is None:
            raise _not_found()
        if if_match != member_tag(member):
            raise ApiProblem(
                412, "stale_if_match", "If-Match does not name the current entity tag."
            )
        _members(project_id).filter(id=member_id).update(role=role)
        record(
            principal,
            channel=principal.channel,
            action="member.change_role",
            object=member_id,
            project=project_id,
            policy_diff={"before": {"role": member.role}, "after": {"role": role}},
        )
        changed = _members(project_id).get(id=member_id)
        return _member_shape(changed, person_names({changed.person}))


# --- invites and removal --------------------------------------------------------------------------


def normal_email(email: str) -> str:
    """ASCII letters lowered; no other folding, so that two addresses never become one."""
    return "".join(c.lower() if c.isascii() else c for c in email)


def _invite_shape(invite: Any) -> dict[str, Any]:
    return {
        "id": invite.id,
        "project_id": invite.project,
        "email": invite.email,
        "role": invite.role,
        "expires_at": invite.expires_at,
        "accepted_at": invite.accepted_at,
    }


def invite_member(
    principal: Principal, project_id: str, *, email: str, role: str, key: str
) -> dict[str, Any]:
    visible(principal, project_id)
    authorize(principal, "projects_inviteMember", project=project_id, target_is_owner=role == OWNER)
    address = normal_email(email)
    if not (
        len(address) <= MAX_EMAIL
        and address.isprintable()
        and " " not in address
        and address.count("@") == 1
        and all(address.split("@"))
    ):
        raise _invalid("The address is not an e-mail address.")
    scope = _scope(frozenset({project_id}))

    def create() -> tuple[int, str]:
        alike = Person.objects.scoped(_scope()).filter(email__iexact=address)
        same = [person.id for person in alike if normal_email(person.email) == address]
        if _members(project_id).filter(person__in=same).exists():
            raise ApiProblem(409, "already_member", "That person is a member of the project.")
        made = Invite.objects.create_in(
            scope,
            id=f"inv_{uuid.uuid4().hex}",
            project=project_id,
            role=role,
            email=address,
            expires_at=timezone.now() + INVITE_LIFE,
        )
        record(
            principal,
            channel=principal.channel,
            action="member.invite",
            object=made.id,
            project=project_id,
        )
        return 201, made.id

    _, invite_id = idempotency.run(
        _scope(),
        principal=principal.id,
        operation="projects_inviteMember",
        key=key,
        body=json.dumps([project_id, address, role]).encode(),
        action=create,
    )
    return _invite_shape(Invite.objects.scoped(scope).get(id=invite_id))


def remove_member(principal: Principal, project_id: str, member_id: str) -> None:
    visible(principal, project_id)
    if "\x00" in member_id:
        raise _not_found()
    with transaction.atomic():
        member = _members(project_id).filter(id=member_id).select_for_update().first()
        authorize(
            principal,
            "projects_removeMember",
            project=project_id,
            target_is_owner=member is not None and member.role == OWNER,
        )
        if member is None:
            raise _not_found()
        _members(project_id).filter(id=member_id).delete()
        record(
            principal,
            channel=principal.channel,
            action="member.remove",
            object=member_id,
            project=project_id,
        )


def accept_invites(person: str, email: str) -> None:
    """At the sign-in of a verified address: its live invites become memberships (AS-ID-08)."""
    with transaction.atomic():
        address = normal_email(email)
        matching = (
            Invite.objects.scoped(_scope(wide=True))
            .filter(email__iexact=address, accepted_at__isnull=True, expires_at__gt=timezone.now())
            .order_by("-expires_at", "id")  # several for a project: the newest decides
            .select_for_update()
        )
        # the database's upper() folds look-alikes together; ours does not
        waiting = [invite for invite in matching if normal_email(invite.email) == address]
        for invite in waiting:
            scope = _scope(frozenset({invite.project}))
            Invite.objects.scoped(scope).filter(id=invite.id).update(accepted_at=timezone.now())
            known = invite.project != COMPANY_WIDE and Project.objects.scoped(scope).exists()
            if not known or _members(invite.project).filter(person=person).exists():
                continue
            made = Membership.objects.create_in(
                scope,
                id=f"mbr_{uuid.uuid4().hex}",
                person=person,
                project=invite.project,
                role=invite.role,
            )
            record(
                Principal("person", person),
                channel="browser",
                action="member.join",
                object=made.id,
                project=invite.project,
            )
