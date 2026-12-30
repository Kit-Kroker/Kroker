"""027 T412: the child-interpreter probes behind test_projects.py.

The kit (projects_kit.child) runs `<probe>()` after Django is set up, then prints RESULTS as the
last line, so a probe only fills RESULTS. A step that cannot run records {"raised": ...} for itself
alone, so one missing route does not hide the rest.

- `projects_world` (one store): a company, three projects and six people with a session each. It
  reads and writes /api/v1 through Django's test client and records each answer whole. Steps run in
  order: reads, invites, removals (with snapshots before and after the refused ones), then the
  company, whose writes need the tag GET /company answered.
- `accept_scenario` (one store per acceptance row): seeds what the row names (T412_SCENARIO, JSON),
  then completes a real OIDC sign-in through the stub the test process runs, and records the
  person, memberships, invites and join entries that result.
"""

from __future__ import annotations

import importlib
import json
import os
from datetime import UTC, datetime, timedelta
from typing import Any

from sign_in_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    RESULTS,
    _company,
    _emit,
    _login,
    _models,
    _services,
    _setup,
)

BASE = "/api/v1"
SESSION_COOKIE = "kroker_session"
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
PROJECTS = {
    BILLING: ("Billing", "#4f7cff", "Invoices, dunning and the billing gateway"),
    SEARCH: ("Search", "#e0a526", "Search over runs, chats and Brain"),
    PLAIN: ("Plain", None, ""),
}
PEOPLE = {  # id -> (display name, email)
    "usr_owen": ("Owen Ray", "owen@example.test"),  # company Owner, no project
    "usr_ann": ("Ann Martin", "ann@example.test"),  # tech_lead of Billing, developer of Search
    "usr_bob": ("Bob Lee", "bob@example.test"),  # developer of Billing
    "usr_cara": ("Cara Diaz", "cara@example.test"),  # viewer of Search
    "usr_dan": ("Dan Reyes", "dan@example.test"),  # no membership at all
    "usr_olga": ("Olga Nash", "olga@example.test"),  # owner of Billing
}
MEMBERSHIPS = [  # row id, person, project ("" is the company-wide row), role
    ("mbr_owen_co", "usr_owen", "", "owner"),
    ("mbr_ann_b", "usr_ann", BILLING, "tech_lead"),
    ("mbr_ann_s", "usr_ann", SEARCH, "developer"),
    ("mbr_bob_b", "usr_bob", BILLING, "developer"),
    ("mbr_cara_s", "usr_cara", SEARCH, "viewer"),
    ("mbr_olga_b", "usr_olga", BILLING, "owner"),
]


def _projects():
    return importlib.import_module("kroker_server.apps.projects.models")


def _audit_models():
    return importlib.import_module("kroker_server.apps.audit.models")


def _all():
    """The company-wide scope: what a company Owner reads and writes."""
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(_company(), frozenset(), company_wide=True)


# --- HTTP ----------------------------------------------------------------------------------------


def _client(token: str | None = None):
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    client.raise_request_exception = False
    if token is not None:
        client.cookies[SESSION_COOKIE] = token
    return client


def _view(response) -> dict[str, Any]:
    return {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "etag": response.get("ETag"),
        "text": response.content.decode("utf-8", errors="replace"),
    }


def _call(
    method: str,
    path: str,
    token: str | None = None,
    *,
    body: Any = None,
    query: dict | None = None,
    tag: str | None = None,
    csrf: str | None = None,
    key: str | None = None,
) -> dict[str, Any]:
    """One request, as a browser sends it; the view of the answer."""
    headers: dict[str, str] = {}
    if tag is not None:
        headers["HTTP_IF_MATCH"] = tag
    if csrf is not None:
        headers["HTTP_X_CSRF_TOKEN"] = csrf
    if key is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    client = _client(token)
    if method == "GET":
        response = client.get(path, query or {}, **headers)
    elif method == "DELETE":
        response = client.delete(path, **headers)
    else:
        response = getattr(client, method.lower())(
            path, data=json.dumps(body or {}), content_type="application/json", **headers
        )
    return _view(response)


def _send(name: str, method: str, path: str, token: str | None = None, **kwargs: Any) -> dict:
    RESULTS[name] = _call(method, path, token, **kwargs)
    return RESULTS[name]


def _walk(name: str, token: str, path: str, limit: int) -> None:
    """Every page of a cursor list, in order; each page's view."""
    pages, cursor = [], None
    for _ in range(100):
        query = {"limit": limit, **({"cursor": cursor} if cursor else {})}
        view = _call("GET", path, token, query=query)
        pages.append(view)
        body = json.loads(view["text"]) if view["status"] == 200 else {}
        cursor = body.get("next_cursor")
        if cursor is None:
            break
    RESULTS[name] = pages


# --- the stored rows -----------------------------------------------------------------------------


def _audit(action: str) -> list[dict[str, Any]]:
    rows = _audit_models().AuditEntry.objects.scoped(_all())
    return list(
        rows.filter(action=action)
        .order_by("id")
        .values("principal", "principal_kind", "channel", "object", "project")
    )


def _invites(email: str) -> list[dict[str, Any]]:
    rows = _models().Invite.objects.scoped(_all())
    return list(
        rows.filter(email__iexact=email)
        .order_by("id")
        .values("id", "project", "role", "email", "expires_at", "accepted_at")
    )


def _memberships(person: str) -> list[dict[str, Any]]:
    rows = _models().Membership.objects.scoped(_all())
    return list(rows.filter(person=person).order_by("id").values("id", "project", "role"))


def _seed_world() -> None:
    scope, identity, projects = _all(), _models(), _projects()
    identity.Company.objects.create_in(
        scope, id=_company(), name="Kroker Install", licence_ref=None
    )
    for project, (name, colour, description) in PROJECTS.items():
        projects.Project.objects.create_in(
            scope, id=project, name=name, colour=colour, description=description
        )
    for person, (name, email) in PEOPLE.items():
        identity.Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}", email=email, display_name=name
        )
    for row_id, person, project, role in MEMBERSHIPS:
        identity.Membership.objects.create_in(
            scope, id=row_id, person=person, project=project, role=role
        )


# --- the world -----------------------------------------------------------------------------------


def projects_world() -> None:
    _seed_world()
    services = _services()
    signed = {person: services._open_session(person, "/") for person in PEOPLE}
    tok = {person: value.session_token for person, value in signed.items()}
    csrf = {person: value.csrf_token for person, value in signed.items()}
    members = f"{BASE}/projects/{BILLING}/members"
    search_members = f"{BASE}/projects/{SEARCH}/members"
    company = f"{BASE}/company"

    # reads: who may read what
    _send("anon_company", "GET", company)
    _send("dan_company", "GET", company, tok["usr_dan"])
    owen_company = _send("owen_company", "GET", company, tok["usr_owen"])
    _send("bob_company", "GET", company, tok["usr_bob"])
    _send("people_owen", "GET", f"{BASE}/people", tok["usr_owen"])
    _send("people_bob", "GET", f"{BASE}/people", tok["usr_bob"])
    _send("people_dan", "GET", f"{BASE}/people", tok["usr_dan"])
    _walk("people_pages", tok["usr_owen"], f"{BASE}/people", 2)
    _send("members_billing_bob", "GET", members, tok["usr_bob"])
    _send("members_billing_owen", "GET", members, tok["usr_owen"])
    _send("members_billing_dan", "GET", members, tok["usr_dan"])
    _send("members_billing_cara", "GET", members, tok["usr_cara"])
    _send("members_search_owen", "GET", search_members, tok["usr_owen"])
    _send("members_nope", "GET", f"{BASE}/projects/prj_nope_01/members", tok["usr_owen"])
    _walk("members_pages", tok["usr_owen"], members, 2)

    # projects: the caller's own, and one project read by a member, the Owner, and strangers
    project = f"{BASE}/projects"
    _send("anon_projects", "GET", project)
    _send("dan_projects", "GET", project, tok["usr_dan"])
    _send("owen_projects", "GET", project, tok["usr_owen"])
    _send("ann_projects", "GET", project, tok["usr_ann"])
    _send("cara_projects", "GET", project, tok["usr_cara"])
    _walk("projects_pages", tok["usr_owen"], project, 2)
    _send("anon_project", "GET", f"{project}/{BILLING}")
    _send("ann_project", "GET", f"{project}/{BILLING}", tok["usr_ann"])
    _send("ann_project_again", "GET", f"{project}/{BILLING}", tok["usr_ann"])
    _send("owen_project_search", "GET", f"{project}/{SEARCH}", tok["usr_owen"])
    _send("owen_project_plain", "GET", f"{project}/{PLAIN}", tok["usr_owen"])
    _send("cara_project_billing", "GET", f"{project}/{BILLING}", tok["usr_cara"])
    _send("dan_project_billing", "GET", f"{project}/{BILLING}", tok["usr_dan"])
    _send("owen_project_nope", "GET", f"{project}/prj_nope_01", tok["usr_owen"])

    # invites: who may invite, to which role, and what each refusal leaves behind
    _send(
        "invite_ann",
        "POST",
        members,
        tok["usr_ann"],
        csrf=csrf["usr_ann"],
        key="k-ann-1",
        body={"email": "new.dev@example.test", "role": "developer"},
    )
    _send(
        "invite_ann_owner",
        "POST",
        members,
        tok["usr_ann"],
        csrf=csrf["usr_ann"],
        key="k-ann-2",
        body={"email": "new.boss@example.test", "role": "owner"},
    )
    _send(
        "invite_bob",
        "POST",
        members,
        tok["usr_bob"],
        csrf=csrf["usr_bob"],
        key="k-bob-1",
        body={"email": "new.bob@example.test", "role": "viewer"},
    )
    _send(
        "invite_dan",
        "POST",
        members,
        tok["usr_dan"],
        csrf=csrf["usr_dan"],
        key="k-dan-1",
        body={"email": "new.dan@example.test", "role": "viewer"},
    )
    _send(
        "invite_ann_search",
        "POST",
        search_members,
        tok["usr_ann"],
        csrf=csrf["usr_ann"],
        key="k-ann-3",
        body={"email": "new.s@example.test", "role": "viewer"},
    )
    _send(
        "invite_existing",
        "POST",
        members,
        tok["usr_ann"],
        csrf=csrf["usr_ann"],
        key="k-ann-4",
        body={"email": "BOB@example.test", "role": "viewer"},
    )
    _send(
        "invite_bad_role",
        "POST",
        members,
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
        key="k-owen-1",
        body={"email": "new.r@example.test", "role": "boss"},
    )
    _send(
        "invite_csrf",
        "POST",
        members,
        tok["usr_owen"],
        key="k-owen-2",
        body={"email": "new.c@example.test", "role": "viewer"},
    )
    first = _send(
        "idem_first",
        "POST",
        members,
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
        key="k-idem",
        body={"email": "idem@example.test", "role": "designer"},
    )
    _send(
        "idem_again",
        "POST",
        members,
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
        key="k-idem",
        body={"email": "idem@example.test", "role": "designer"},
    )
    _send(
        "idem_other",
        "POST",
        members,
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
        key="k-idem",
        body={"email": "idem@example.test", "role": "developer"},
    )
    _send(
        "invite_owen_owner",
        "POST",
        members,
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
        key="k-owen-3",
        body={"email": "second.owner@example.test", "role": "owner"},
    )
    first_body = json.loads(first["text"]) if first["status"] in (200, 201) else {}
    RESULTS["idem_first_id"] = first_body.get("id")
    RESULTS["refused_invites"] = {
        email: _invites(email)
        for email in (
            "new.boss@example.test",
            "new.bob@example.test",
            "new.dan@example.test",
            "new.s@example.test",
            "new.r@example.test",
            "new.c@example.test",
            "BOB@example.test",
        )
    }
    RESULTS["idem_rows"] = _invites("idem@example.test")

    # removals: the same rights as an invite; each refusal leaves the memberships as they were
    RESULTS["before_removals"] = {person: _memberships(person) for person in PEOPLE}
    _send(
        "remove_bob_by_bob", "DELETE", f"{members}/mbr_ann_b", tok["usr_bob"], csrf=csrf["usr_bob"]
    )
    _send(
        "remove_owner_by_ann",
        "DELETE",
        f"{members}/mbr_olga_b",
        tok["usr_ann"],
        csrf=csrf["usr_ann"],
    )
    for step, row in (("unknown", "mbr_nope"), ("other", "mbr_ann_s"), ("wide", "mbr_owen_co")):
        url = f"{members}/{row}"
        _send(f"lead_remove_{step}", "DELETE", url, tok["usr_ann"], csrf=csrf["usr_ann"])
    _send("remove_unknown", "DELETE", f"{members}/mbr_nope", tok["usr_owen"], csrf=csrf["usr_owen"])
    _send(
        "remove_other_project",
        "DELETE",
        f"{members}/mbr_ann_s",
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
    )
    _send(
        "remove_company_row",
        "DELETE",
        f"{members}/mbr_owen_co",
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
    )
    _send("remove_csrf", "DELETE", f"{members}/mbr_bob_b", tok["usr_owen"])
    RESULTS["after_refused_removals"] = {person: _memberships(person) for person in PEOPLE}
    _send(
        "remove_bob_by_ann", "DELETE", f"{members}/mbr_bob_b", tok["usr_ann"], csrf=csrf["usr_ann"]
    )
    _send("bob_members_after", "GET", members, tok["usr_bob"])
    _send(
        "remove_last_owner",
        "DELETE",
        f"{members}/mbr_olga_b",
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
    )
    RESULTS["memberships_after"] = {person: _memberships(person) for person in PEOPLE}

    # the company: who may write it, and the tags
    current = owen_company.get("etag")
    _send(
        "company_no_tag",
        "PATCH",
        company,
        tok["usr_owen"],
        csrf=csrf["usr_owen"],
        body={"name": "Refused No Tag"},
    )
    _send(
        "company_stale",
        "PATCH",
        company,
        tok["usr_owen"],
        tag='"not-the-tag"',
        csrf=csrf["usr_owen"],
        body={"name": "Refused Stale"},
    )
    _send(
        "company_by_bob",
        "PATCH",
        company,
        tok["usr_bob"],
        tag=current,
        csrf=csrf["usr_bob"],
        body={"name": "Refused Bob"},
    )
    _send(
        "company_by_olga",
        "PATCH",
        company,
        tok["usr_olga"],
        tag=current,
        csrf=csrf["usr_olga"],
        body={"name": "Refused Olga"},
    )
    _send(
        "company_by_dan",
        "PATCH",
        company,
        tok["usr_dan"],
        tag=current,
        csrf=csrf["usr_dan"],
        body={"name": "Refused Dan"},
    )
    _send(
        "company_csrf",
        "PATCH",
        company,
        tok["usr_owen"],
        tag=current,
        body={"name": "Refused Csrf"},
    )
    _send(
        "company_empty_name",
        "PATCH",
        company,
        tok["usr_owen"],
        tag=current,
        csrf=csrf["usr_owen"],
        body={"name": ""},
    )
    ok = _send(
        "company_ok",
        "PATCH",
        company,
        tok["usr_owen"],
        tag=current,
        csrf=csrf["usr_owen"],
        body={"name": "Kroker Labs"},
    )
    _send(
        "company_licence",
        "PATCH",
        company,
        tok["usr_owen"],
        tag=ok.get("etag"),
        csrf=csrf["usr_owen"],
        body={"licence_ref": "LIC-42"},
    )
    _send(
        "company_old_tag",
        "PATCH",
        company,
        tok["usr_owen"],
        tag=current,
        csrf=csrf["usr_owen"],
        body={"name": "Refused Old"},
    )
    RESULTS["company_after"] = _call("GET", company, tok["usr_owen"])

    # what the audit holds of these writes
    RESULTS["audit_invite"] = _audit("member.invite")
    RESULTS["audit_remove"] = _audit("member.remove")
    RESULTS["audit_company"] = _audit("company.update")


# --- acceptance at sign-in -----------------------------------------------------------------------


def accept_scenario() -> None:
    spec = json.loads(os.environ["T412_SCENARIO"])
    scope, identity, now = _all(), _models(), datetime.now(UTC)
    identity.Company.objects.create_in(
        scope, id=_company(), name="Kroker Install", licence_ref=None
    )
    for project in spec["projects"]:
        _projects().Project.objects.create_in(
            scope, id=project, name=project, colour=None, description=""
        )
    if spec.get("person"):
        identity.Person.objects.create_in(
            scope,
            id=spec["person"],
            oidc_subject=spec["subject"],
            email=spec["email"],
            display_name="Pre-existing",
        )
        for project, role in spec.get("memberships", []):
            identity.Membership.objects.create_in(
                scope, id=f"mbr_pre_{project}", person=spec["person"], project=project, role=role
            )
    for invite in spec["invites"]:
        identity.Invite.objects.create_in(
            scope,
            id=invite["id"],
            project=invite["project"],
            role=invite["role"],
            email=invite["email"],
            expires_at=now + timedelta(days=invite["days"]),
            accepted_at=now - timedelta(days=1) if invite.get("accepted") else None,
        )
    _started, signed = _login(spec.get("return_to", "/work"))
    RESULTS["signed_in"] = bool(getattr(signed, "session_token", None))
    person = identity.Person.objects.scoped(scope).filter(oidc_subject=spec["subject"]).first()
    RESULTS["person_id"] = None if person is None else person.id
    RESULTS["memberships"] = (
        []
        if person is None
        else list(
            identity.Membership.objects.scoped(scope)
            .filter(person=person.id)
            .order_by("id")
            .values("project", "role")
        )
    )
    RESULTS["invites"] = {
        row["id"]: {
            "project": row["project"],
            "role": row["role"],
            "accepted": row["accepted_at"] is not None,
        }
        for row in identity.Invite.objects.scoped(scope).values(
            "id", "project", "role", "accepted_at"
        )
    }
    RESULTS["joins"] = list(
        _audit_models()
        .AuditEntry.objects.scoped(scope)
        .filter(action="member.join")
        .order_by("id")
        .values("principal", "principal_kind", "channel", "project")
    )
