"""027 T412 part 2 chaos: the child-interpreter probe behind test_project_writes_chaos.py.

`chaos_world` runs after Django is set up (sign_in_probes' _setup). It seeds one company, its
people, three projects and their memberships, and three personal access tokens (written straight to
the `pat` table, the way the server keeps them: only the sha256 hex of each secret). Then it sends
the writes as a browser or a client would (cookie and CSRF, or bearer), records every answer whole,
and reads the stored rows back by raw SQL. The oracle is the raw SQL, not the code under test.

Each step runs in its own guard: a route that is not built records {"status": 405, ...} for itself,
so one missing write fails only the rows that read it. The race steps run their calls on threads
released together by a barrier, each thread on its own database connection.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import importlib
import json
import secrets
import threading
from typing import Any

from sign_in_probes import (  # noqa: F401 - the runner calls _setup and _emit on this module
    RESULTS,
    _company,
    _emit,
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
    "usr_owen": ("Owen Ray", "owen@example.test"),  # company Owner, no project row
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
# token name -> (person, project scope)
TOKEN_SPECS = {
    "owen_billing": ("usr_owen", [BILLING]),  # the company Owner's token: no company row
    "ann_billing": ("usr_ann", [BILLING]),  # tech_lead of Billing
    "ann_search": ("usr_ann", [SEARCH]),  # developer of Search, scoped to it
}
DEFAULTS = {
    "escalation_timeout_minutes": 30,
    "budget_increment_usd": 10,
    "swarm_idle_limit_days": 14,
    "gate_deadline_days": 7,
}
FULL = {  # a settings object with every key, all valid
    "escalation_timeout_minutes": 30,
    "budget_increment_usd": 10,
    "swarm_idle_limit_days": 14,
    "gate_deadline_days": 7,
}
SESS: dict[str, tuple[str, str]] = {}  # person -> (session token, csrf token)
SECRETS: dict[str, str] = {}  # token name -> its secret (the test's own copy)


# --- helpers -------------------------------------------------------------------------------------


def _step(name: str, call) -> Any:
    """A step that cannot run records {"raised": ...}: only the rows that read it fail."""
    try:
        RESULTS[name] = call()
    except BaseException as error:  # a failing step is a result, not a crash of the probe
        RESULTS[name] = {"raised": f"{type(error).__name__}: {str(error)[:300]}"}
    return RESULTS[name]


def _sql(statement: str, params: list[Any] | tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, list(params))
        return list(cursor.fetchall()) if cursor.description else []


def _scope(projects=(BILLING, SEARCH, PLAIN, "")):
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(_company(), frozenset(projects))


def _projects():
    return importlib.import_module("kroker_server.apps.projects.models")


def _seed() -> None:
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


def _mint(name: str) -> None:
    """A token row as the server keeps it: the sha256 hex of its secret, never the secret."""
    person, scope = TOKEN_SPECS[name]
    secret = "kpat_" + secrets.token_urlsafe(32)
    SECRETS[name] = secret
    _sql(
        "INSERT INTO pat (company_id, id, person, token_hash, project_scope, decision_scope, "
        "expires_at, revoked_at, last_used_at, name, created_at) "
        "VALUES (%s, %s, %s, %s, %s, FALSE, now() + interval '30 days', NULL, NULL, %s, now())",
        [
            _company(),
            f"pat_{name}",
            person,
            hashlib.sha256(secret.encode()).hexdigest(),
            scope,
            name,
        ],
    )


# --- HTTP ----------------------------------------------------------------------------------------


def _client(cookie: str | None = None):
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    client.raise_request_exception = False  # an unhandled error is the response's 5xx
    if cookie is not None:
        client.cookies[SESSION_COOKIE] = cookie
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
    *,
    who: str | None = None,
    token: str | None = None,
    body: Any = None,
    raw: str | None = None,
    tag: str | None = None,
    key: str | None = None,
) -> dict[str, Any]:
    """One request as a browser (who: cookie and CSRF) or a client (token: bearer) sends it."""
    headers: dict[str, str] = {}
    cookie = None
    if who is not None:
        cookie, csrf = SESS[who]
        if method != "GET":
            headers["HTTP_X_CSRF_TOKEN"] = csrf
    if token is not None:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {SECRETS[token]}"
    if tag is not None:
        headers["HTTP_IF_MATCH"] = tag
    if key is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    data = raw if raw is not None else ("" if body is None else json.dumps(body))
    response = _client(cookie).generic(
        method, path, data=data, content_type="application/json", **headers
    )
    return _view(response)


def _patch(pid: str, body: Any, *, who=None, token=None, tag=None, reader="usr_owen"):
    """A PATCH with the tag a fresh read gives (by `reader`), unless the row names its own."""
    if tag is None:
        tag = _call("GET", f"{BASE}/projects/{pid}", who=reader)["etag"] or '"missing"'
    return _call("PATCH", f"{BASE}/projects/{pid}", who=who, token=token, body=body, tag=tag)


def _race(calls: list) -> list[dict[str, Any]]:
    """Each call on its own thread and its own database connection, released together."""
    from django.db import connection

    barrier = threading.Barrier(len(calls))

    def run(call):
        barrier.wait(timeout=30)
        try:
            return call()
        finally:
            connection.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(calls)) as pool:
        futures = [pool.submit(run, call) for call in calls]
        return [future.result(timeout=120) for future in futures]


def _id_of(step: str) -> str | None:
    view = RESULTS.get(step) or {}
    if view.get("status") != 201:
        return None
    return json.loads(view["text"])["id"]


def _count_named(name: str) -> int:
    return _sql(
        "SELECT count(*) FROM project WHERE company_id = %s AND name = %s", [_company(), name]
    )[0][0]


def _stored(pid: str) -> list[Any]:
    return [
        list(row)
        for row in _sql(
            "SELECT name, goal, description, colour FROM project WHERE company_id = %s AND id = %s",
            [_company(), pid],
        )
    ]


def _audit(pid: str, action: str) -> list[list[Any]]:
    return [
        list(row)
        for row in _sql(
            "SELECT action, channel, principal, object, policy_diff::text FROM audit_entry "
            "WHERE company_id = %s AND project = %s AND action = %s ORDER BY id",
            [_company(), pid, action],
        )
    ]


def _audit_count_for(pid: str, action: str) -> int:
    return _sql(
        "SELECT count(*) FROM audit_entry WHERE company_id = %s AND project = %s AND action = %s",
        [_company(), pid, action],
    )[0][0]


def _audit_mark() -> int:
    """The newest audit row's id: the rows written after this mark are the ones a step added."""
    return _sql("SELECT COALESCE(max(id), 0) FROM audit_entry WHERE company_id = %s",
                [_company()])[0][0]  # fmt: skip


def _audit_since(mark: int) -> list[list[Any]]:
    return [list(row) for row in _sql(
        "SELECT action, channel, principal, object, policy_diff::text FROM audit_entry "
        "WHERE company_id = %s AND id > %s AND action = 'project.update' ORDER BY id",
        [_company(), mark])]  # fmt: skip


def _audit_count(action: str) -> int:
    return _sql(
        "SELECT count(*) FROM audit_entry WHERE company_id = %s AND action = %s",
        [_company(), action],
    )[0][0]


def _gate(value: int, **others: int) -> dict[str, int]:
    settings = dict(FULL, gate_deadline_days=value)
    settings.update(others)
    return settings


# --- the world -----------------------------------------------------------------------------------


def chaos_world() -> None:
    _seed()
    services = _services()
    for person in PEOPLE:
        signed = services._open_session(person, "/")
        SESS[person] = (signed.session_token, signed.csrf_token)
    for name in TOKEN_SPECS:
        _mint(name)

    # reads: the baseline every row compares against
    _step("dan_get_billing", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_dan"))
    _step("owen_get_billing", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_owen"))
    _step("owen_get_search", lambda: _call("GET", f"{BASE}/projects/{SEARCH}", who="usr_owen"))
    _step("ann_get_billing", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_ann"))

    _creates()
    _settings_creates()
    _nul_creates()
    _race_creates()
    _patches()
    _role_patches()
    _race_patch()

    # the oracle: what the rows are checked against, read by raw SQL
    _step("stored_billing", lambda: _stored(BILLING))
    _step("stored_search", lambda: _stored(SEARCH))
    _step("audit_billing_update", lambda: _audit(BILLING, "project.update"))
    _step("audit_creates", lambda: _audit_count("project.create"))
    _step("projects_all", lambda: [list(row) for row in _sql(
        "SELECT id, name, goal, description, colour FROM project "
        "WHERE company_id = %s ORDER BY id", [_company()])])  # fmt: skip
    _step("audit_updates", lambda: _audit_count("project.update"))
    _step("settings_all", lambda: [list(row) for row in _sql(
        "SELECT id, settings::text FROM project WHERE company_id = %s ORDER BY id",
        [_company()])])  # fmt: skip


def _creates() -> None:
    atlas = {"name": "Atlas", "goal": "Ship it", "description": "Owen's", "colour": "#123456"}
    _step(
        "create_owen",
        lambda: _call("POST", f"{BASE}/projects", who="usr_owen", body=atlas, key="k-owen-atlas"),
    )
    _step(
        "create_owen_replay",
        lambda: _call("POST", f"{BASE}/projects", who="usr_owen", body=atlas, key="k-owen-atlas"),
    )
    _step(
        "create_owen_other_body",
        lambda: _call(
            "POST",
            f"{BASE}/projects",
            who="usr_owen",
            body={"name": "Atlas Other"},
            key="k-owen-atlas",
        ),
    )
    RESULTS["atlas_id"] = _id_of("create_owen")
    _step(
        "membership_owen_atlas",
        lambda: _sql(
            "SELECT role FROM membership WHERE company_id = %s AND person = 'usr_owen' "
            "AND project = %s",
            [_company(), RESULTS["atlas_id"]],
        ),
    )
    _step("audit_atlas_create", lambda: _audit(RESULTS["atlas_id"], "project.create"))

    for who, key, name in (
        ("usr_ann", "k-ann", "AnnProj"),
        ("usr_bob", "k-bob", "BobProj"),
        ("usr_cara", "k-cara", "CaraProj"),
        ("usr_dan", "k-dan", "DanProj"),
    ):
        _step(
            f"create_{who[4:]}",
            lambda w=who, k=key, n=name: _call(
                "POST", f"{BASE}/projects", who=w, body={"name": n}, key=k
            ),
        )
    _step(
        "create_tok_owen",
        lambda: _call(
            "POST",
            f"{BASE}/projects",
            token="owen_billing",
            body={"name": "TokOwen"},
            key="k-tok-owen",
        ),
    )
    _step(
        "create_tok_ann",
        lambda: _call(
            "POST",
            f"{BASE}/projects",
            token="ann_billing",
            body={"name": "TokAnn"},
            key="k-tok-ann",
        ),
    )
    _step(
        "create_no_key",
        lambda: _call("POST", f"{BASE}/projects", who="usr_owen", body={"name": "NoKey"}),
    )
    _step(
        "create_name_empty",
        lambda: _call("POST", f"{BASE}/projects", who="usr_owen", body={"name": ""}, key="k-e"),
    )
    _step(
        "create_name_blank",
        lambda: _call("POST", f"{BASE}/projects", who="usr_owen", body={"name": "   "}, key="k-b"),
    )
    _step(
        "create_name_201",
        lambda: _call(
            "POST", f"{BASE}/projects", who="usr_owen", body={"name": "n" * 201}, key="k-n201"
        ),
    )
    _step(
        "create_name_200",
        lambda: _call(
            "POST", f"{BASE}/projects", who="usr_owen", body={"name": "m" * 200}, key="k-m200"
        ),
    )
    _step(
        "create_default",
        lambda: _call(
            "POST", f"{BASE}/projects", who="usr_owen", body={"name": "Basic"}, key="k-basic"
        ),
    )
    RESULTS["basic_id"] = _id_of("create_default")
    _step(
        "get_basic",
        lambda: (
            _call("GET", f"{BASE}/projects/{RESULTS['basic_id']}", who="usr_owen")
            if RESULTS["basic_id"]
            else {"status": None}
        ),
    )
    _step(
        "create_top_unknown",
        lambda: _call(
            "POST",
            f"{BASE}/projects",
            who="usr_owen",
            body={"name": "Mass", "id": "prj_mass_01"},
            key="k-mass",
        ),
    )


def _settings_creates() -> None:
    rows = {
        "gate6": ("Gate6", _gate(6)),
        "esc0": ("Esc0", dict(FULL, escalation_timeout_minutes=0)),
        "budget0": ("Budget0", dict(FULL, budget_increment_usd=0)),
        "swarm0": ("Swarm0", dict(FULL, swarm_idle_limit_days=0)),
        "str": ("Str", dict(FULL, escalation_timeout_minutes="30")),
        "flt": ("Flt", dict(FULL, budget_increment_usd=30.5)),
        "bool": ("Bool", dict(FULL, swarm_idle_limit_days=True)),
        "rogue": ("Rogue", dict(FULL, rogue=1)),
        "nullset": ("NullSet", None),
    }
    for label, (name, settings) in rows.items():
        body: dict[str, Any] = {"name": name}
        if label == "nullset":
            body["settings"] = None
        elif settings is not None:
            body["settings"] = settings
        _step(
            f"create_{label}",
            lambda b=body, label=label: _call(
                "POST", f"{BASE}/projects", who="usr_owen", body=b, key=f"k-set-{label}"
            ),
        )
    _step(
        "create_gate7",
        lambda: _call(
            "POST",
            f"{BASE}/projects",
            who="usr_owen",
            key="k-gate7",
            body={
                "name": "Gate7",
                "settings": {
                    "escalation_timeout_minutes": 1,
                    "budget_increment_usd": 1,
                    "swarm_idle_limit_days": 1,
                    "gate_deadline_days": 7,
                },
            },
        ),
    )
    RESULTS["gate7_id"] = _id_of("create_gate7")
    _step(
        "get_gate7",
        lambda: (
            _call("GET", f"{BASE}/projects/{RESULTS['gate7_id']}", who="usr_owen")
            if RESULTS["gate7_id"]
            else {"status": None}
        ),
    )


def _nul_creates() -> None:
    cases = {
        "nul_name": {"name": "Bi\x00ll"},
        "nul_goal": {"name": "NulGoal", "goal": "a\x00b"},
        "nul_description": {"name": "NulDesc", "description": "a\x00b"},
        "nul_colour": {"name": "NulColour", "colour": "#12\x0034"},
        "nul_settings_key": {"name": "NulKey", "settings": {"a\x00b": 1, **FULL}},
    }
    for label, body in cases.items():
        _step(
            f"create_{label}",
            lambda b=body, label=label: _call(
                "POST", f"{BASE}/projects", who="usr_owen", body=b, key=f"k-{label}"
            ),
        )
    _step(
        "create_nul_raw",
        lambda: _call(
            "POST", f"{BASE}/projects", who="usr_owen", key="k-raw", raw='{"name": "Raw\\u0000Nul"}'
        ),
    )


def _race_creates() -> None:
    _step(
        "race_create",
        lambda: _race(
            [
                lambda: _call(
                    "POST",
                    f"{BASE}/projects",
                    who="usr_owen",
                    body={"name": "RaceOne"},
                    key="k-race",
                )
                for _ in range(4)
            ]
        ),
    )
    _step(
        "race_mismatch",
        lambda: _race(
            [
                lambda n=n: _call(
                    "POST", f"{BASE}/projects", who="usr_owen", body={"name": n}, key="k-race-mm"
                )
                for n in ("RaceA", "RaceB", "RaceC")
            ]
        ),
    )
    _step("race_one_count", lambda: _count_named("RaceOne"))
    ids = {json.loads(v["text"])["id"] for v in RESULTS["race_create"] if v.get("status") == 201}
    _step("race_create_ids", lambda: sorted(ids))
    _step("race_create_audit", lambda: [
        _audit_count_for(pid, "project.create") for pid in sorted(ids)])  # fmt: skip
    _step("race_mm_count", lambda: sum(_count_named(n) for n in ("RaceA", "RaceB", "RaceC")))


def _patches() -> None:
    _step(
        "patch_no_tag_olga",
        lambda: _call(
            "PATCH", f"{BASE}/projects/{BILLING}", who="usr_olga", body={"name": "NoTag"}
        ),
    )
    _step(
        "patch_forged_olga",
        lambda: _call(
            "PATCH",
            f"{BASE}/projects/{BILLING}",
            who="usr_olga",
            body={"name": "Forged"},
            tag='"0000000000000000"',
        ),
    )
    _step(
        "patch_other_tag_olga",
        lambda: _patch(
            BILLING,
            {"name": "OtherTag"},
            who="usr_olga",
            tag=_call("GET", f"{BASE}/projects/{SEARCH}", who="usr_owen")["etag"],
        ),
    )
    first = _step("olga_read_1", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_olga"))
    _step(
        "patch_ok_olga",
        lambda: _call(
            "PATCH",
            f"{BASE}/projects/{BILLING}",
            who="usr_olga",
            tag=first["etag"],
            body={"name": "Billing v2", "goal": None, "description": None, "colour": None},
        ),
    )
    _step(
        "patch_old_tag_olga",
        lambda: _call(
            "PATCH",
            f"{BASE}/projects/{BILLING}",
            who="usr_olga",
            tag=first["etag"],
            body={"name": "Stale"},
        ),
    )
    _step("after_ok_read", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_olga"))
    _step("patch_nul_name_olga", lambda: _patch(BILLING, {"name": "Bi\x00"}, who="usr_olga"))
    _step("patch_empty_name_olga", lambda: _patch(BILLING, {"name": ""}, who="usr_olga"))
    _step("patch_gate6_olga", lambda: _patch(BILLING, {"settings": _gate(6)}, who="usr_olga"))
    _step("patch_null_settings_olga", lambda: _patch(BILLING, {"settings": None}, who="usr_olga"))
    _step("patch_unknown_top_olga", lambda: _patch(BILLING, {"owner": "usr_dan"}, who="usr_olga"))
    _step("after_refusals_read", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_olga"))
    _step(
        "patch_settings_full_olga",
        lambda: _patch(
            BILLING,
            {
                "settings": {
                    "escalation_timeout_minutes": 45,
                    "budget_increment_usd": 20,
                    "swarm_idle_limit_days": 21,
                    "gate_deadline_days": 9,
                }
            },
            who="usr_olga",
        ),
    )
    _step("stored_after_full", lambda: json.loads(_sql(
        "SELECT settings::text FROM project WHERE company_id = %s AND id = %s",
        [_company(), BILLING])[0][0]))  # fmt: skip
    _step("after_full_read", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_olga"))
    _step(
        "patch_settings_partial_olga",
        lambda: _patch(BILLING, {"settings": {"gate_deadline_days": 12}}, who="usr_olga"),
    )
    _step("after_partial_read", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_olga"))
    _step(
        "patch_settings_unknown_olga",
        lambda: _patch(BILLING, {"settings": dict(FULL, rogue=1)}, who="usr_olga"),
    )
    _step("after_unknown_read", lambda: _call("GET", f"{BASE}/projects/{BILLING}", who="usr_olga"))


def _role_patches() -> None:
    _step(
        "patch_ann_billing",
        lambda: _patch(BILLING, {"colour": "#abcdef"}, who="usr_ann", reader="usr_ann"),
    )
    _step(
        "patch_bob_billing",
        lambda: _patch(BILLING, {"colour": "#bbbbbb"}, who="usr_bob", reader="usr_bob"),
    )
    _step("patch_cara_billing", lambda: _patch(BILLING, {"colour": "#cccccc"}, who="usr_cara"))
    _step("patch_dan_billing", lambda: _patch(BILLING, {"colour": "#dddddd"}, who="usr_dan"))
    _step("patch_owen_billing", lambda: _patch(BILLING, {"colour": "#eeeeee"}, who="usr_owen"))
    _step(
        "patch_ann_search",
        lambda: _patch(SEARCH, {"colour": "#111111"}, who="usr_ann", reader="usr_ann"),
    )
    _step("patch_olga_search", lambda: _patch(SEARCH, {"colour": "#222222"}, who="usr_olga"))
    _step("audit_mark_token", _audit_mark)
    _step(
        "patch_tok_ann_billing",
        lambda: _patch(BILLING, {"colour": "#333333"}, token="ann_billing", reader="usr_ann"),
    )
    _step("audit_token_write", lambda: _audit_since(RESULTS["audit_mark_token"]))
    _step(
        "patch_tok_ann_search_scope",
        lambda: _patch(BILLING, {"colour": "#444444"}, token="ann_search", reader="usr_ann"),
    )
    _step(
        "patch_tok_ann_search_own",
        lambda: _patch(SEARCH, {"colour": "#555555"}, token="ann_search"),
    )
    _step(
        "patch_tok_owen_billing",
        lambda: _patch(BILLING, {"colour": "#666666"}, token="owen_billing"),
    )
    _step("billing_after_roles", lambda: _stored(BILLING))


def _race_patch() -> None:
    tag = _call("GET", f"{BASE}/projects/{BILLING}", who="usr_olga")["etag"]
    before = _audit_count("project.update")
    _step(
        "race_patch",
        lambda: _race(
            [
                lambda n=n: _call(
                    "PATCH", f"{BASE}/projects/{BILLING}", who="usr_olga", tag=tag, body={"name": n}
                )
                for n in ("Race 0", "Race 1", "Race 2", "Race 3", "Race 4")
            ]
        ),
    )
    _step("race_patch_audit_delta", lambda: _audit_count("project.update") - before)
    _step("race_patch_stored", lambda: _stored(BILLING))
