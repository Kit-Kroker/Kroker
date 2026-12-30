"""027 T410 chaos: the child-interpreter probes behind test_me_and_preferences_chaos.py.

Each probe sets Django up from the environment its row gave (sign_in_probes' _setup), seeds a
control store through the models, and records what it saw in RESULTS. The kit prints RESULTS as the
child's last line, so a probe does not call _emit itself. Every step runs in its own try, so one
missing route fails only the rows that read it.

- `chaos_world`: one company, three projects' worth of memberships, five people, their sessions.
  It sends forged, stale, hostile and cross-person requests through Django's test client and
  records each response whole, then the stored rows (raw SQL, so the oracle does not depend on the
  scoped manager). The race rows run real threads, each on its own database connection.
- `chaos_audit_fails`: the same person, with a trigger that makes every preference audit insert
  fail (seeded by the test), to show the write and its audit row are one transaction.
"""

from __future__ import annotations

import json
import threading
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
BILLING, PLAIN = "prj_billing_01", "prj_plain_01"
PROJECTS = {
    BILLING: ("Billing", "#4f7cff", "Invoices and dunning"),
    PLAIN: ("Plain", None, ""),
}
PEOPLE = {
    "usr_ann": "Ann Martin",  # tech lead of Billing, and company Owner (the "" row)
    "usr_bob": "Bob Lee",  # developer of Billing
    "usr_cara": "Cara Owen",  # company Owner with no project membership
    "usr_eve": "Eve Park",  # viewer of Plain
}
MEMBERSHIPS = [
    ("mbr_ann_b", "usr_ann", BILLING, "tech_lead"),
    ("mbr_ann_co", "usr_ann", "", "owner"),
    ("mbr_bob_b", "usr_bob", BILLING, "developer"),
    ("mbr_cara_co", "usr_cara", "", "owner"),
    ("mbr_eve_p", "usr_eve", PLAIN, "viewer"),
]
# the bodies the route must never answer with a 5xx; each is a name and its raw text
HOSTILE_RAW = {
    "malformed": '{"theme": "light"',
    "null": "null",
    "array": "[]",
    "string": '"theme"',
    "duplicate_keys": '{"theme": "light", "theme": "dark"}',
    "deep": '{"a": ' * 400 + "1" + "}" * 400,
    "two_megabytes": '{"theme": "light", "pad": "' + "x" * 2_000_000 + '"}',
    "nul_in_thread": '{"pinned_threads": ["cht_\\u0000"]}',
    "rtl_theme": '{"theme": "dark\\u202e"}',
    "float_theme": '{"theme": 1.5}',
    "threads_string": '{"pinned_threads": "cht_pin_01"}',
    "threads_nested": '{"pinned_threads": [["cht_x"]]}',
    "threads_null": '{"pinned_threads": null}',
    "theme_list": '{"theme": ["light"]}',
    "theme_null": '{"theme": null}',
    "threads_many": json.dumps({"pinned_threads": [f"cht_{n:05d}" for n in range(5000)]}),
    "thread_long": json.dumps({"pinned_threads": ["cht_" + "a" * 5000]}),
    "injected_person": '{"theme": "light", "person": "usr_bob"}',
    "injected_company": '{"theme": "light", "company_id": "rival"}',
}


def _scope(projects=()):
    import importlib

    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(_company(), frozenset(projects))


def _projects():
    import importlib

    return importlib.import_module("kroker_server.apps.projects.models")


def _seed() -> None:
    scope = _scope([BILLING, PLAIN, ""])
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


def _get(name: str, token: str | None, path: str = ME, **headers: str) -> dict[str, Any]:
    RESULTS[name] = _view(_client(token).get(path, **headers))
    return RESULTS[name]


def _patch(
    name: str,
    token: str | None,
    body: Any = None,
    *,
    raw: str | None = None,
    tag: str | None = None,
    csrf: str | None = None,
    content_type: str = "application/json",
    query: str = "",
) -> dict[str, Any]:
    headers: dict[str, str] = {}
    if tag is not None:
        headers[IF_MATCH] = tag
    if csrf is not None:
        headers[CSRF_HEADER] = csrf
    data = raw if raw is not None else json.dumps(body)
    client = _client(token)
    response = client.patch(PREFS + query, data=data, content_type=content_type, **headers)
    RESULTS[name] = _view(response)
    return RESULTS[name]


def _tag(view: dict[str, Any]) -> str:
    return view["etag"] or '"missing"'


def _race(name: str, token: str, csrf: str, tag: str, bodies: list[Any]) -> None:
    """Every body PATCHed at once with one If-Match, each thread on its own connection."""
    from django.db import connection

    barrier = threading.Barrier(len(bodies))
    statuses: list[Any] = [None] * len(bodies)

    def run(index: int) -> None:
        try:
            barrier.wait(timeout=30)
            statuses[index] = _patch(f"{name}_{index}", token, bodies[index], tag=tag,
                                     csrf=csrf)["status"]  # fmt: skip
        except Exception as error:
            statuses[index] = f"raised {type(error).__name__}"
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(bodies))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    RESULTS[name] = statuses


# --- the stored rows (raw SQL: the oracle does not use the code under test) ----------------------


def _sql(statement: str, params: list[Any]) -> list[tuple[Any, ...]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, params)
        return list(cursor.fetchall()) if cursor.description else []


def _prefs(person: str) -> list[list[Any]]:
    rows = _sql(
        "SELECT theme, pinned_threads FROM person_preference "
        "WHERE company_id = %s AND person = %s ORDER BY theme",
        [_company(), person],
    )
    return [[theme, list(threads)] for theme, threads in rows]


def _audit(person: str) -> list[list[Any]]:
    rows = _sql(
        "SELECT principal, principal_kind, channel, action, object FROM audit_entry "
        "WHERE company_id = %s AND action = 'preferences.update' AND principal = %s ORDER BY id",
        [_company(), person],
    )
    return [list(row) for row in rows]


def _snapshot(name: str) -> None:
    RESULTS[name] = {
        "ann": _prefs("usr_ann"),
        "bob": _prefs("usr_bob"),
        "eve": _prefs("usr_eve"),
        "audit_ann": len(_audit("usr_ann")),
        "audit_eve": len(_audit("usr_eve")),
    }


# --- the worlds ----------------------------------------------------------------------------------


def chaos_world() -> None:
    _seed()
    services = _services()
    s = {
        "ann": services._open_session("usr_ann", "/"),
        "ann_b": services._open_session("usr_ann", "/"),
        "bob": services._open_session("usr_bob", "/"),
        "cara": services._open_session("usr_cara", "/"),
        "eve": services._open_session("usr_eve", "/"),
    }
    RESULTS["secrets"] = [
        s["ann"].session_token, s["ann"].csrf_token, s["eve"].csrf_token, s["bob"].csrf_token,
    ]  # fmt: skip
    RESULTS["people"] = {"oidc": [f"sub-{p}" for p in PEOPLE], "emails": [f"{p}@example.test"
                         for p in PEOPLE]}  # fmt: skip
    ann, bob = s["ann"].session_token, s["bob"].session_token
    ann_csrf, bob_csrf = s["ann"].csrf_token, s["bob"].csrf_token

    # who is asking, before anything is parsed
    _get("anon_get", None)
    _patch("anon_garbage", None, raw="{not json", csrf=None)
    _patch("anon_text", None, raw="theme=light", content_type="text/plain")
    token = s["ann"].session_token
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    _get("tampered_cookie", tampered)
    _patch("tampered_patch", tampered, {"theme": "light"}, tag='"x"', csrf=ann_csrf)

    # what GET /me answers
    ann_read = _get("ann", ann)
    _get("ann_query_person", ann, path=ME + "?person=usr_bob")
    _get("ann_header_person", ann, HTTP_X_PERSON="usr_bob")
    _get("cara", s["cara"].session_token)
    _get("eve", s["eve"].session_token)
    _get("bob", bob)
    _get("ann_b", s["ann_b"].session_token)
    tag = _tag(ann_read)

    # forged and stale validators: each refused, nothing written
    _snapshot("before_forgeries")
    _patch("if_weak", ann, {"theme": "light"}, tag="W/" + tag, csrf=ann_csrf)
    _patch("if_star", ann, {"theme": "light"}, tag="*", csrf=ann_csrf)
    _patch("if_forged", ann, {"theme": "light"}, tag='"0000000000000000"', csrf=ann_csrf)
    _patch("if_missing", ann, {"theme": "light"}, csrf=ann_csrf)
    _patch("if_unquoted", ann, {"theme": "light"}, tag=tag.strip('"'), csrf=ann_csrf)
    _patch("csrf_bob", ann, {"theme": "light"}, tag=tag, csrf=bob_csrf)
    _patch("csrf_random", ann, {"theme": "light"}, tag=tag, csrf="x" * 43)
    _patch("csrf_missing", ann, {"theme": "light"}, tag=tag)
    _snapshot("after_forgeries")

    # Bob changes his own preferences; his new tag is not Ann's, and Ann's writes must not take it
    bob_read = _get("bob_before_write", bob)
    _patch("bob_write", bob, {"theme": "light"}, tag=_tag(bob_read), csrf=bob_csrf)
    bob_new_tag = _tag(_get("bob_after_write", bob))
    _patch("ann_with_bob_tag", ann, {"theme": "dark"}, tag=bob_new_tag, csrf=ann_csrf)
    _snapshot("after_bob_tag")

    # another person's preferences: a query string or a body that names Bob does not reach him
    _patch("ann_names_bob_query", ann, {"theme": "dark"}, tag=tag, csrf=ann_csrf,
           query="?person=usr_bob")  # fmt: skip
    _snapshot("after_names_bob")

    # hostile bodies with a valid tag and CSRF: never a 5xx, and nothing lands unless it is valid
    for key, raw in HOSTILE_RAW.items():
        current = _tag(_get(f"tag_before_{key}", ann))
        _patch(f"body_{key}", ann, raw=raw, tag=current, csrf=ann_csrf)
    _snapshot("after_hostile")

    # the strict refusals: unknown, bad theme, bad thread, and a stale-after-write replay
    current = _tag(_get("tag_before_strict", ann))
    _snapshot("before_strict")
    for key, body in {
        "unknown": {"colour": "red"},
        "bad_theme": {"theme": "solarized"},
        "bad_thread": {"pinned_threads": ["pin_1"]},
    }.items():
        _patch(f"strict_{key}", ann, body, tag=current, csrf=ann_csrf)
    _snapshot("after_strict")

    # one write that lands, then the old tag replayed
    _patch("ok_light", ann, {"theme": "light"}, tag=current, csrf=ann_csrf)
    _patch("replay_old_tag", ann, {"theme": "dark"}, tag=current, csrf=ann_csrf)
    after_ok = _get("ann_after_ok", ann)
    _patch("ok_threads", ann, {"pinned_threads": ["cht_pin_01", "cht_pin_02"]},
           tag=_tag(after_ok), csrf=ann_csrf)  # fmt: skip
    _get("ann_b_after_ok", s["ann_b"].session_token)

    # the toggles: the composite key (company, person, theme) must not hold two rows for one person
    for n, theme in enumerate(("dark", "light", "dark")):
        current = _tag(_get(f"tag_toggle_{n}", ann))
        _patch(f"toggle_{n}", ann, {"theme": theme}, tag=current, csrf=ann_csrf)
    _snapshot("after_toggles")

    # two writes at once with one tag: exactly one may land
    current = _tag(_get("tag_race", ann))
    _race("race", ann, ann_csrf, current, [{"pinned_threads": ["cht_race_1"]},
                                           {"pinned_threads": ["cht_race_2"]},
                                           {"pinned_threads": ["cht_race_3"]}])  # fmt: skip
    # the first writes of a person with no stored preference race too
    eve = s["eve"].session_token
    eve_tag = _tag(_get("tag_eve_first", eve))
    _race("eve_race", eve, s["eve"].csrf_token, eve_tag,
          [{"pinned_threads": ["cht_race_a"]}, {"pinned_threads": ["cht_race_b"]}])  # fmt: skip
    _snapshot("after_races")
    RESULTS["audit_rows_ann"] = _audit("usr_ann")


def chaos_audit_fails() -> None:
    """The audit insert fails (the test seeds the trigger). The write must not land."""
    _seed()
    ann = _services()._open_session("usr_ann", "/")
    _snapshot("snapshot_before")
    before = _get("before", ann.session_token)
    _patch("patch_fails", ann.session_token, {"theme": "light"}, tag=_tag(before),
           csrf=ann.csrf_token)  # fmt: skip
    _get("after", ann.session_token)
    _snapshot("snapshot")
