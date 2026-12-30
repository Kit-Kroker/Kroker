"""027 T410: the child-interpreter probes behind test_me_and_preferences.py.

Each probe sets Django up from the environment its row gave (sign_in_probes' _setup), seeds a
control store through the models under a Scope, and records what it saw in RESULTS. The kit prints
RESULTS as the child's last line (sign_in_probes' _emit), so a probe does not call _emit itself.

- `me_world` (one store): a company with three projects, five people with different memberships,
  and their sessions. It reads GET /api/v1/me and PATCHes /api/v1/me/preferences through Django's
  test client, with real HTTP semantics (cookies, headers, status, bodies), and records each
  response whole. The concurrency rows run real threads, each with its own database connection.
- `me_audit_fails` (its own store, a trigger on audit_entry in the kit's seed): one PATCH whose
  audit insert fails, to show that the write and its audit entry are one transaction.

Every step runs in its own try, and an exception is recorded as {"raised": ...} for that step, so
one missing route fails only the rows that read it.
"""

from __future__ import annotations

import importlib
import json
import threading
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from sign_in_probes import (  # noqa: F401 - RESULTS, _emit and _setup are the kit's names
    RESULTS,
    _company,
    _emit,
    _models,
    _services,
    _setup,
)

ME = "/api/v1/me"
PREFS = "/api/v1/me/preferences"
SESSION_COOKIE = "kroker_session"
CSRF_HEADER = "HTTP_X_CSRF_TOKEN"
IF_MATCH = "HTTP_IF_MATCH"
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
# project id -> (name, colour or None, description)
PROJECTS = {
    BILLING: ("Billing", "#4f7cff", "Invoices, dunning and the billing gateway"),
    SEARCH: ("Search", "#e0a526", "Search over runs, chats and Brain"),
    PLAIN: ("Plain", None, ""),
}
PEOPLE = {
    "usr_ann": "Ann Martin",  # tech lead of Billing, developer of Search, and company Owner
    "usr_bob": "Bob Lee",  # developer of Billing
    "usr_cara": "Cara Owen",  # company Owner, with no project membership
    "usr_dan": "Dan Reyes",  # no membership at all
    "usr_eve": "Eve Park",  # viewer of Plain: a project with no colour and no description
}
MEMBERSHIPS = [
    ("mbr_ann_b", "usr_ann", BILLING, "tech_lead"),
    ("mbr_ann_s", "usr_ann", SEARCH, "developer"),
    ("mbr_ann_co", "usr_ann", "", "owner"),
    ("mbr_bob_b", "usr_bob", BILLING, "developer"),
    ("mbr_cara_co", "usr_cara", "", "owner"),
    ("mbr_eve_p", "usr_eve", PLAIN, "viewer"),
]


def _projects():
    return importlib.import_module("kroker_server.apps.projects.models")


def _audit_models():
    return importlib.import_module("kroker_server.apps.audit.models")


def _scope(projects=(), *, company_wide: bool = False):
    scoping = importlib.import_module("kroker_server.db.scoping")
    if company_wide:
        return scoping.Scope(_company(), frozenset(projects), company_wide=True)
    return scoping.Scope(_company(), frozenset(projects))


def _data(name: str, call: Callable[[], Any]) -> None:
    """Record a value as itself, or as the error that stopped reading it."""
    try:
        RESULTS[name] = call()
    except Exception as error:
        RESULTS[name] = {"raised": type(error).__name__, "message": str(error)[:200]}


def _seed(scope) -> None:
    for project, (name, colour, description) in PROJECTS.items():
        _projects().Project.objects.create_in(
            scope, id=project, name=name, colour=colour, description=description
        )
    for person, name in PEOPLE.items():
        _models().Person.objects.create_in(
            scope,
            id=person,
            oidc_subject=f"sub-{person}",
            email=f"{person}@example.test",
            display_name=name,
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


def _get(name: str, token: str | None = None, **headers: str) -> dict[str, Any]:
    RESULTS[name] = _view(_client(token).get(ME, **headers))
    return RESULTS[name]


def _patch(
    name: str,
    token: str | None,
    body: Any,
    *,
    tag: str | None = None,
    csrf: str | None = None,
    raw: str | None = None,
) -> dict[str, Any]:
    headers: dict[str, str] = {}
    if tag is not None:
        headers[IF_MATCH] = tag
    if csrf is not None:
        headers[CSRF_HEADER] = csrf
    data = raw if raw is not None else json.dumps(body)
    view = _view(_client(token).patch(PREFS, data=data, content_type="application/json", **headers))
    RESULTS[name] = view
    return view


def _race(name: str, token: str, csrf: str, tag: str, bodies: list[Any]) -> None:
    """Every body PATCHed at once with the same If-Match, each from its own thread and
    connection; the statuses are recorded in the order the bodies were given."""
    from django.db import connection

    barrier = threading.Barrier(len(bodies))
    statuses: list[Any] = [None] * len(bodies)

    def run(index: int) -> None:
        try:
            barrier.wait(timeout=30)
            view = _patch(f"{name}_{index}", token, bodies[index], tag=tag, csrf=csrf)
            statuses[index] = view["status"]
        except Exception as error:
            statuses[index] = f"raised {type(error).__name__}"
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(index,)) for index in range(len(bodies))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    RESULTS[name] = statuses


# --- the stored rows -----------------------------------------------------------------------------


def _audit_rows(action: str = "preferences.update") -> list[dict[str, Any]]:
    rows = _audit_models().AuditEntry.objects.scoped(_scope(company_wide=True))
    return list(
        rows.filter(action=action)
        .order_by("id")
        .values("principal", "principal_kind", "channel", "action", "object", "project",
                "policy_diff")
    )  # fmt: skip


def _pref_rows(person: str) -> list[dict[str, Any]]:
    rows = _models().PersonPreference.objects.scoped(_scope()).filter(person=person)
    return list(rows.values("theme", "pinned_threads"))


def _revoke(token: str) -> None:
    from django.utils import timezone

    _models().SignInSession.objects.scoped(_scope()).filter(
        token_hash=_services()._hash(token)
    ).update(revoked_at=timezone.now() - timedelta(seconds=1))


# --- the world -----------------------------------------------------------------------------------


def me_world() -> None:
    scope = _scope([BILLING, SEARCH, PLAIN, ""])
    _seed(scope)
    services = _services()
    ann_one = services._open_session("usr_ann", "/")
    ann_two = services._open_session("usr_ann", "/")
    bob = services._open_session("usr_bob", "/")
    cara = services._open_session("usr_cara", "/")
    dan = services._open_session("usr_dan", "/")
    eve = services._open_session("usr_eve", "/")
    RESULTS["secrets"] = [ann_one.session_token, ann_one.csrf_token, eve.csrf_token]

    # who is asking
    _get("anon")
    _get("bearer", None, HTTP_AUTHORIZATION="Bearer not-a-session")
    revoked = services._open_session("usr_dan", "/")
    _revoke(revoked.session_token)
    _get("revoked", revoked.session_token)

    # what GET /me answers, per person
    ann = _get("ann", ann_one.session_token)
    _get("ann_two", ann_two.session_token)
    _get("cara", cara.session_token)
    _get("dan", dan.session_token)
    _get("bob", bob.session_token)
    _get("eve", eve.session_token)
    tag = ann["etag"]

    # the writes that are refused, and must write nothing
    _patch("patch_anon", None, {"theme": "light"}, tag=tag, csrf=ann_one.csrf_token)
    _patch("patch_no_csrf", ann_one.session_token, {"theme": "light"}, tag=tag)
    _patch("patch_revoked", revoked.session_token, {"theme": "light"}, tag=tag,
           csrf=revoked.csrf_token)  # fmt: skip
    _patch("patch_no_if_match", ann_one.session_token, {"theme": "light"},
           csrf=ann_one.csrf_token)  # fmt: skip
    _patch("patch_stale", ann_one.session_token, {"theme": "light"},
           tag='"stale-tag"', csrf=ann_one.csrf_token)  # fmt: skip
    _patch("patch_unknown", ann_one.session_token, {"colour": "red"}, tag=tag,
           csrf=ann_one.csrf_token)  # fmt: skip
    _patch("patch_bad_theme", ann_one.session_token, {"theme": "solarized"}, tag=tag,
           csrf=ann_one.csrf_token)  # fmt: skip
    _patch("patch_bad_thread", ann_one.session_token, {"pinned_threads": ["pin_1"]}, tag=tag,
           csrf=ann_one.csrf_token)  # fmt: skip
    _data("rows_after_refusals", lambda: len(_audit_rows()))
    _data("pref_rows_after_refusals", lambda: _pref_rows("usr_ann"))

    # a write that lands, and what follows from it
    _patch("patch_ok", ann_one.session_token, {"theme": "light"}, tag=tag,
           csrf=ann_one.csrf_token)  # fmt: skip
    ann_after = _get("ann_after", ann_one.session_token)
    _patch("patch_old_tag", ann_one.session_token, {"theme": "dark"}, tag=tag,
           csrf=ann_one.csrf_token)  # fmt: skip
    _patch("patch_threads", ann_one.session_token,
           {"pinned_threads": ["cht_pin_01", "cht_pin_02"]},
           tag=ann_after["etag"], csrf=ann_one.csrf_token)  # fmt: skip
    ann_threads = _get("ann_threads", ann_one.session_token)
    _patch("patch_empty", ann_one.session_token, {}, tag=ann_threads["etag"],
           csrf=ann_one.csrf_token)  # fmt: skip
    _get("ann_after_empty", ann_one.session_token)
    _get("ann_second_session", ann_two.session_token)
    _data("pref_rows_ann", lambda: _pref_rows("usr_ann"))
    _data("audit_rows", lambda: _audit_rows())

    # another person: their own preferences, and no way to change Ann's
    bob_tag = RESULTS["bob"]["etag"]
    _patch("bob_patch", bob.session_token, {"theme": "light"}, tag=bob_tag,
           csrf=bob.csrf_token)  # fmt: skip
    _patch("bob_with_ann_tag", bob.session_token, {"theme": "dark"},
           tag=ann_threads["etag"], csrf=bob.csrf_token)  # fmt: skip
    _get("ann_after_bob", ann_one.session_token)
    _get("bob_after", bob.session_token)

    # two writes at once, with one tag: exactly one may land
    current = _get("ann_before_race", ann_one.session_token)
    before = len(_audit_rows())
    _race("race", ann_one.session_token, ann_one.csrf_token, current["etag"],
          [{"pinned_threads": ["cht_race_a"]}, {"pinned_threads": ["cht_race_b"]}])  # fmt: skip
    RESULTS["race_audit_delta"] = len(_audit_rows()) - before
    _get("ann_after_race", ann_one.session_token)

    # the first writes of a person with no stored preference race too
    eve_tag = RESULTS["eve"]["etag"]
    _race("eve_race", eve.session_token, eve.csrf_token, eve_tag,
          [{"pinned_threads": ["cht_race_a"]}, {"pinned_threads": ["cht_race_b"]}])  # fmt: skip
    _data("eve_pref_rows", lambda: _pref_rows("usr_eve"))


def me_audit_fails() -> None:
    """The audit insert is made to fail (the kit's trigger). The write must not land."""
    scope = _scope([BILLING, SEARCH, PLAIN, ""])
    _seed(scope)
    services = _services()
    ann = services._open_session("usr_ann", "/")
    before = _get("before", ann.session_token)
    _patch("patch_fails", ann.session_token, {"theme": "light"}, tag=before["etag"],
           csrf=ann.csrf_token)  # fmt: skip
    _get("after", ann.session_token)
    _data("pref_rows", lambda: _pref_rows("usr_ann"))
    _data("audit_rows", lambda: _audit_rows())
