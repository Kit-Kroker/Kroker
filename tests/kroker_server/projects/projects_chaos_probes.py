"""027 T412 chaos: the child-interpreter probes behind test_projects_chaos.py.

Each probe runs after Django is set up (sign_in_probes' _setup); it fills RESULTS, and the runner
prints it as the child's last line. A step that cannot run records {"raised": ...} for itself, so
one missing route fails only the rows that read it.

- `chaos_world` (one store): a company, three projects, six people with a session each. It sends
  escalation, leak, forgery, idempotency and race requests through Django's test client, and
  records each answer whole, with the stored rows read back by raw SQL (the oracle does not use the
  code under test).
- `accept_chaos` (one store per acceptance row): seeds what the row names (T412C_SCENARIO, JSON),
  then completes a real OIDC sign-in through the stub the test process runs, and records what the
  sign-in did to memberships, invites and the join audit.
"""

from __future__ import annotations

import importlib
import json
import os
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

from sign_in_probes import (  # noqa: F401 - the runner calls _setup and _emit on this module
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
    BILLING: ("Billing", "#4f7cff", "Invoices and dunning"),
    SEARCH: ("Search", "#e0a526", "Search over runs"),
    PLAIN: ("Plain", None, ""),
}
PEOPLE = {  # id -> (display name, email)
    "usr_owen": ("Owen Ray", "owen@example.test"),  # company Owner, no project
    "usr_ann": ("Ann Martin", "ann@example.test"),  # tech_lead Billing, developer Search
    "usr_bob": ("Bob Lee", "bob@example.test"),  # developer Billing
    "usr_cara": ("Cara Diaz", "cara@example.test"),  # viewer Search
    "usr_dan": ("Dan Reyes", "dan@example.test"),  # no membership
    "usr_olga": ("Olga Nash", "olga@example.test"),  # owner Billing
}
MEMBERSHIPS = [  # row id, person, project ("" is the company-wide row), role
    ("mbr_owen_co", "usr_owen", "", "owner"),
    ("mbr_ann_b", "usr_ann", BILLING, "tech_lead"),
    ("mbr_ann_s", "usr_ann", SEARCH, "developer"),
    ("mbr_bob_b", "usr_bob", BILLING, "developer"),
    ("mbr_cara_s", "usr_cara", SEARCH, "viewer"),
    ("mbr_olga_b", "usr_olga", BILLING, "owner"),
]
HOSTILE_QUERY = {
    "cursor_nul": {"cursor": "abc\x00def"},
    "cursor_long": {"cursor": "c" * 5000},
    "limit_text": {"limit": "many"},
    "limit_negative": {"limit": "-1"},
    "limit_huge": {"limit": "999999999999999999999"},
    "limit_exponent": {"limit": "1e3"},
}


def _scope(projects=(BILLING, SEARCH, PLAIN, "")):
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(_company(), frozenset(projects))


def _projects():
    return importlib.import_module("kroker_server.apps.projects.models")


def _seed_world() -> None:
    scope = _scope()
    _models().Company.objects.create_in(
        scope, id=_company(), name="Kroker Install", licence_ref=None
    )
    for project, (name, colour, description) in PROJECTS.items():
        _projects().Project.objects.create_in(
            scope, id=project, name=name, colour=colour, description=description
        )
    for person, (name, email) in PEOPLE.items():
        _models().Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}", email=email, display_name=name
        )
    for row_id, person, project, role in MEMBERSHIPS:
        _models().Membership.objects.create_in(
            scope, id=row_id, person=person, project=project, role=role
        )


# --- HTTP ----------------------------------------------------------------------------------------


def _client(token: str | None = None):
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    client.raise_request_exception = False  # an unhandled error is the response's 5xx, not a raise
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
    raw: str | None = None,
    query: dict | None = None,
    tag: str | None = None,
    csrf: str | None = None,
    key: str | None = None,
) -> dict[str, Any]:
    """One request as a browser sends it; the view of the answer."""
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
        data = raw if raw is not None else json.dumps(body if body is not None else {})
        send = getattr(client, method.lower())
        response = send(path, data=data, content_type="application/json", **headers)
    return _view(response)


def _send(name: str, method: str, path: str, token: str | None = None, **kwargs: Any) -> dict:
    RESULTS[name] = _call(method, path, token, **kwargs)
    return RESULTS[name]


def _race(name: str, calls: list[dict[str, Any]]) -> None:
    """Each call sent at once from its own thread and connection; statuses in the order given."""
    from django.db import connection

    barrier = threading.Barrier(len(calls))
    views: list[Any] = [None] * len(calls)

    def run(index: int) -> None:
        try:
            barrier.wait(timeout=30)
            views[index] = _call(**calls[index])
        except Exception as error:
            views[index] = {
                "raised": type(error).__name__,
                "status": None,
                "text": "",
                "content_type": "",
                "etag": None,
            }
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    RESULTS[name] = views


# --- the stored rows (raw SQL) -------------------------------------------------------------------


def _sql(statement: str, params: list[Any]) -> list[tuple[Any, ...]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, params)
        return list(cursor.fetchall()) if cursor.description else []


def _memberships() -> list[list[Any]]:
    rows = _sql(
        "SELECT id, person, project, role FROM membership WHERE company_id = %s ORDER BY id",
        [_company()],
    )
    return [list(row) for row in rows]


def _invites() -> list[list[Any]]:
    rows = _sql(
        "SELECT id, project, role, lower(email), accepted_at IS NOT NULL FROM invite "
        "WHERE company_id = %s ORDER BY id",
        [_company()],
    )
    return [list(row) for row in rows]


def _company_row() -> list[Any]:
    rows = _sql("SELECT name, licence_ref FROM company WHERE company_id = %s", [_company()])
    return list(rows[0]) if rows else []


def _joins() -> int:
    rows = _sql(
        "SELECT count(*) FROM audit_entry WHERE company_id = %s AND action = 'member.join'",
        [_company()],
    )
    return int(rows[0][0])


def _snapshot(name: str) -> None:
    RESULTS[name] = {
        "memberships": _memberships(),
        "invites": _invites(),
        "company": _company_row(),
    }


# --- the world -----------------------------------------------------------------------------------


def _ids(view: dict) -> list[str]:
    body = json.loads(view["text"]) if view["text"].startswith("{") else {}
    return [item.get("id") for item in body.get("items", [])]


def chaos_world() -> None:
    _seed_world()
    services = _services()
    s = {person: services._open_session(person, "/") for person in PEOPLE}
    tok = {person: (session.session_token, session.csrf_token) for person, session in s.items()}
    RESULTS["secrets"] = [value for pair in tok.values() for value in pair]
    RESULTS["emails"] = [email for _, email in PEOPLE.values()]
    owen, ann, bob, cara, dan, olga = (
        tok[p] for p in ("usr_owen", "usr_ann", "usr_bob", "usr_cara", "usr_dan", "usr_olga")
    )

    # who is asking: 401 before anything is parsed, checked, or looked up
    _send("anon_company", "GET", f"{BASE}/company")
    _send("anon_patch_company", "PATCH", f"{BASE}/company", raw="{not json")
    _send("anon_invite", "POST", f"{BASE}/projects/{BILLING}/members", raw="{not json")
    _send("anon_remove", "DELETE", f"{BASE}/projects/{BILLING}/members/mbr_olga_b")
    _send("anon_people", "GET", f"{BASE}/people")

    # a cursor from the company Owner's people listing, replayed by a developer of Billing
    _send("people_owen_page1", "GET", f"{BASE}/people", owen[0], query={"limit": 1})
    try:
        people_cursor = json.loads(RESULTS["people_owen_page1"]["text"]).get("next_cursor")
    except ValueError:  # the route is missing: no page, no cursor
        people_cursor = None
    _send(
        "people_cursor_on_bob",
        "GET",
        f"{BASE}/people",
        bob[0],
        query={"limit": 50, "cursor": people_cursor or "none"},
    )

    # reads: each caller sees what the contract gives them and nothing more
    _send("company_bob", "GET", f"{BASE}/company", bob[0])
    _send("company_dan", "GET", f"{BASE}/company", dan[0])
    _send("company_owen", "GET", f"{BASE}/company", owen[0])
    _send("people_owen", "GET", f"{BASE}/people", owen[0], query={"limit": 50})
    _send("people_bob", "GET", f"{BASE}/people", bob[0], query={"limit": 50})
    _send("people_cara", "GET", f"{BASE}/people", cara[0], query={"limit": 50})
    _send("people_dan", "GET", f"{BASE}/people", dan[0], query={"limit": 50})
    _send("people_ann", "GET", f"{BASE}/people", ann[0], query={"limit": 50})
    _send("members_billing_olga", "GET", f"{BASE}/projects/{BILLING}/members", olga[0])
    _send("members_search_bob", "GET", f"{BASE}/projects/{SEARCH}/members", bob[0])
    _send("members_billing_cara", "GET", f"{BASE}/projects/{BILLING}/members", cara[0])
    _send("members_unknown_owen", "GET", f"{BASE}/projects/prj_nope_99/members", owen[0])
    _send(
        "members_search_owen",
        "GET",
        f"{BASE}/projects/{SEARCH}/members",
        owen[0],
        query={"limit": 1},
    )
    cursor = None
    try:
        cursor = json.loads(RESULTS["members_search_owen"]["text"]).get("next_cursor")
    except ValueError:  # the route is missing: no page, no cursor
        pass
    RESULTS["search_cursor"] = cursor
    _send(
        "replay_search_cursor_on_billing",
        "GET",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        query={"limit": 1, "cursor": cursor or "none"},
    )
    for name, query in HOSTILE_QUERY.items():
        _send(f"hostile_people_{name}", "GET", f"{BASE}/people", bob[0], query=query)
        _send(
            f"hostile_members_{name}",
            "GET",
            f"{BASE}/projects/{BILLING}/members",
            olga[0],
            query=query,
        )

    # escalation: every attempt is refused, and the rows stay as they were
    _snapshot("before_escalation")
    _send(
        "bob_invites_owner",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        bob[0],
        body={"email": "eve@example.test", "role": "owner"},
        csrf=bob[1],
        key="k-esc-1",
    )
    _send(
        "ann_invites_owner",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        ann[0],
        body={"email": "eve@example.test", "role": "owner"},
        csrf=ann[1],
        key="k-esc-2",
    )
    _send(
        "ann_invites_owner_search",
        "POST",
        f"{BASE}/projects/{SEARCH}/members",
        ann[0],
        body={"email": "eve@example.test", "role": "owner"},
        csrf=ann[1],
        key="k-esc-3",
    )
    _send(
        "cara_invites",
        "POST",
        f"{BASE}/projects/{SEARCH}/members",
        cara[0],
        body={"email": "eve@example.test", "role": "developer"},
        csrf=cara[1],
        key="k-esc-4",
    )
    _send(
        "dan_invites_billing",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        dan[0],
        body={"email": "eve@example.test", "role": "developer"},
        csrf=dan[1],
        key="k-esc-5",
    )
    _send(
        "ann_removes_olga",
        "DELETE",
        f"{BASE}/projects/{BILLING}/members/mbr_olga_b",
        ann[0],
        csrf=ann[1],
    )
    _send(
        "bob_removes_ann",
        "DELETE",
        f"{BASE}/projects/{BILLING}/members/mbr_ann_b",
        bob[0],
        csrf=bob[1],
    )
    _send(
        "olga_removes_company_row",
        "DELETE",
        f"{BASE}/projects/{BILLING}/members/mbr_owen_co",
        olga[0],
        csrf=olga[1],
    )
    _send(
        "olga_removes_search_member",
        "DELETE",
        f"{BASE}/projects/{BILLING}/members/mbr_ann_s",
        olga[0],
        csrf=olga[1],
    )
    _send(
        "olga_removes_search_via_search",
        "DELETE",
        f"{BASE}/projects/{SEARCH}/members/mbr_ann_s",
        olga[0],
        csrf=olga[1],
    )
    for who, label in ((bob, "bob"), (ann, "ann"), (olga, "olga")):
        view = _call("GET", f"{BASE}/company", who[0])
        _send(
            f"patch_company_{label}",
            "PATCH",
            f"{BASE}/company",
            who[0],
            body={"name": "Hijacked"},
            tag=view["etag"],
            csrf=who[1],
        )
    _send(
        "patch_licence_ann",
        "PATCH",
        f"{BASE}/company",
        ann[0],
        body={"licence_ref": "LIC-ANN"},
        tag=_call("GET", f"{BASE}/company", ann[0])["etag"],
        csrf=ann[1],
    )
    _snapshot("after_escalation")

    # company writes: the tag must be the current one, the caller the company Owner
    current = _call("GET", f"{BASE}/company", owen[0])
    tag = current["etag"] or '"missing"'
    _snapshot("before_company_forgeries")
    _send(
        "company_stale",
        "PATCH",
        f"{BASE}/company",
        owen[0],
        body={"name": "X"},
        tag='"0000000000000000"',
        csrf=owen[1],
    )
    _send("company_no_tag", "PATCH", f"{BASE}/company", owen[0], body={"name": "X"}, csrf=owen[1])
    _send(
        "company_weak",
        "PATCH",
        f"{BASE}/company",
        owen[0],
        body={"name": "X"},
        tag="W/" + tag,
        csrf=owen[1],
    )
    _send("company_no_csrf", "PATCH", f"{BASE}/company", owen[0], body={"name": "X"}, tag=tag)
    _send(
        "company_empty_name",
        "PATCH",
        f"{BASE}/company",
        owen[0],
        body={"name": ""},
        tag=tag,
        csrf=owen[1],
    )
    _send(
        "company_unknown_field",
        "PATCH",
        f"{BASE}/company",
        owen[0],
        body={"id": "rival"},
        tag=tag,
        csrf=owen[1],
    )
    _send(
        "company_nul_name",
        "PATCH",
        f"{BASE}/company",
        owen[0],
        body={"name": "a\x00b"},
        tag=tag,
        csrf=owen[1],
    )
    _send(
        "company_long_name",
        "PATCH",
        f"{BASE}/company",
        owen[0],
        body={"name": "n" * 5000},
        tag=tag,
        csrf=owen[1],
    )
    _snapshot("after_company_forgeries")
    _send(
        "company_ok",
        "PATCH",
        f"{BASE}/company",
        owen[0],
        body={"name": "Kroker Labs"},
        tag=tag,
        csrf=owen[1],
    )
    _send(
        "company_replay_old_tag",
        "PATCH",
        f"{BASE}/company",
        owen[0],
        body={"name": "Again"},
        tag=tag,
        csrf=owen[1],
    )
    _send("company_after", "GET", f"{BASE}/company", owen[0])

    # invites: the key, the case of the email, the role
    key_body = {"email": "Newbie@Example.test", "role": "developer"}
    _send(
        "invite_new",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body=key_body,
        csrf=olga[1],
        key="k-new-1",
    )
    _send(
        "invite_replay",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body=key_body,
        csrf=olga[1],
        key="k-new-1",
    )
    _send(
        "invite_key_other_role",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body={"email": "Newbie@Example.test", "role": "tech_lead"},
        csrf=olga[1],
        key="k-new-1",
    )
    _send(
        "invite_key_other_email",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body={"email": "other@example.test", "role": "developer"},
        csrf=olga[1],
        key="k-new-1",
    )
    _send(
        "invite_member_upper",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body={"email": "BOB@EXAMPLE.TEST", "role": "developer"},
        csrf=olga[1],
        key="k-member-1",
    )
    _send(
        "invite_member_mixed",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body={"email": "Ann@Example.Test", "role": "developer"},
        csrf=olga[1],
        key="k-member-2",
    )
    _send(
        "invite_unknown_role",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body={"email": "x@example.test", "role": "wizard"},
        csrf=olga[1],
        key="k-role-1",
    )
    _send(
        "invite_no_key",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body={"email": "nokey@example.test", "role": "developer"},
        csrf=olga[1],
    )
    _send(
        "invite_no_csrf",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body={"email": "nocsrf@example.test", "role": "developer"},
        key="k-csrf-1",
    )
    _send(
        "invite_hostile_email",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        body={"email": "a" * 3000 + "@example.test", "role": "developer"},
        csrf=olga[1],
        key="k-long-1",
    )
    _send(
        "invite_raw_garbage",
        "POST",
        f"{BASE}/projects/{BILLING}/members",
        olga[0],
        raw="[1, 2",
        csrf=olga[1],
        key="k-raw-1",
    )

    # races: one key, one email, five times at once; one invite must exist
    race_body = {"email": "race@example.test", "role": "developer"}
    _race(
        "race_invite",
        [
            {
                "method": "POST",
                "path": f"{BASE}/projects/{BILLING}/members",
                "token": olga[0],
                "body": race_body,
                "csrf": olga[1],
                "key": "k-race-1",
            }
            for _ in range(5)
        ],
    )
    _race(
        "race_company",
        [
            {
                "method": "PATCH",
                "path": f"{BASE}/company",
                "token": owen[0],
                "body": {"name": f"Racer {n}"},
                "tag": _call("GET", f"{BASE}/company", owen[0])["etag"],
                "csrf": owen[1],
            }
            for n in range(2)
        ],
    )
    _race(
        "race_remove",
        [
            {
                "method": "DELETE",
                "path": f"{BASE}/projects/{SEARCH}/members/mbr_cara_s",
                "token": owen[0],
                "csrf": owen[1],
            }
            for _ in range(2)
        ],
    )
    _snapshot("after_races")

    # the removal takes effect on the next request
    _send("cara_after_removal_members", "GET", f"{BASE}/projects/{SEARCH}/members", cara[0])
    _send("cara_after_removal_people", "GET", f"{BASE}/people", cara[0], query={"limit": 50})
    _send("cara_after_removal_company", "GET", f"{BASE}/company", cara[0])
    RESULTS["joins_after_races"] = _joins()


def accept_chaos() -> None:
    """One sign-in against the seeded store; what it did to memberships, invites and the audit."""
    spec = json.loads(os.environ["T412C_SCENARIO"])
    scope = _scope()
    identity = _models()
    now = datetime.now(UTC)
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
    _started, signed = _login("/work")
    RESULTS["signed_in"] = bool(getattr(signed, "session_token", None))
    RESULTS["memberships"] = _memberships()
    RESULTS["invites"] = _invites()
    RESULTS["joins"] = _joins()
