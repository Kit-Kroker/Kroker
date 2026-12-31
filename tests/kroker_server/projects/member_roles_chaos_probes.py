"""027 T412 part 3 chaos: the child-interpreter probe behind test_member_roles_chaos.py.

`chaos_world` runs after Django is set up (sign_in_probes' _setup). It seeds one company, its people
and three projects with their memberships, and four personal access tokens (written straight to the
`pat` table, as the server keeps them: the sha256 hex of each secret). Then it sends the role
changes as a browser or a client would (cookie and CSRF, or bearer), records every answer whole, and
reads the stored roles back by raw SQL. The oracle is the raw SQL, not the code under test.

The steps run in a fixed order, and the order matters: each step reads the state the step before it
left. Each step runs in its own guard, so a route that is not built records {"status": 405} for
itself and fails only the rows that read it. The race steps run their calls on threads released
together by a barrier, each on its own database connection.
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
SOLO_A, SOLO_B = "prj_solo_a_01", "prj_solo_b_01"  # one Owner each, nothing else touches them
PROJECTS = {
    BILLING: ("Billing", "#4f7cff", "Invoices"),
    SEARCH: ("Search", "#e0a526", "Runs"),
    PLAIN: ("Plain", None, ""),
    SOLO_A: ("Solo A", None, ""),
    SOLO_B: ("Solo B", None, ""),
}
PEOPLE = {  # id -> (display name, email)
    "usr_owen": ("Owen Ray", "owen@example.test"),  # company Owner, no project row
    "usr_olga": ("Olga Nash", "olga@example.test"),  # owner Billing
    "usr_pia": ("Pia Stone", "pia@example.test"),  # owner Billing
    "usr_ann": ("Ann Martin", "ann@example.test"),  # tech_lead Billing, developer Search
    "usr_bob": ("Bob Lee", "bob@example.test"),  # developer Billing
    "usr_kit": ("Kit Moss", "kit@example.test"),  # developer Billing (the target)
    "usr_dan": ("Dan Reyes", "dan@example.test"),  # no membership
    "usr_cara": ("Cara Diaz", "cara@example.test"),  # viewer Search
    "usr_eve": ("Eve Park", "eve@example.test"),  # owner Search
    "usr_gus": ("Gus Hart", "gus@example.test"),  # owner Search
    "usr_hal": ("Hal Vance", "hal@example.test"),  # owner Search
    "usr_rita": ("Rita Ong", "rita@example.test"),  # owner Plain
    "usr_sam": ("Sam Osei", "sam@example.test"),  # owner Plain
    "usr_uma": ("Uma Patel", "uma@example.test"),  # developer Plain
    "usr_ivo": ("Ivo Lind", "ivo@example.test"),  # the only owner of Solo A
    "usr_jan": ("Jan Okoro", "jan@example.test"),  # the only owner of Solo B
}
MEMBERSHIPS = [  # row id (the member id), person, project ("" is the company-wide row), role
    ("mbr_owen_co", "usr_owen", "", "owner"),
    ("mbr_olga_b", "usr_olga", BILLING, "owner"),
    ("mbr_pia_b", "usr_pia", BILLING, "owner"),
    ("mbr_ann_b", "usr_ann", BILLING, "tech_lead"),
    ("mbr_ann_s", "usr_ann", SEARCH, "developer"),
    ("mbr_bob_b", "usr_bob", BILLING, "developer"),
    ("mbr_kit_b", "usr_kit", BILLING, "developer"),
    ("mbr_cara_s", "usr_cara", SEARCH, "viewer"),
    ("mbr_eve_s", "usr_eve", SEARCH, "owner"),
    ("mbr_gus_s", "usr_gus", SEARCH, "owner"),
    ("mbr_hal_s", "usr_hal", SEARCH, "owner"),
    ("mbr_rita_p", "usr_rita", PLAIN, "owner"),
    ("mbr_sam_p", "usr_sam", PLAIN, "owner"),
    ("mbr_uma_p", "usr_uma", PLAIN, "developer"),
    ("mbr_ivo_a", "usr_ivo", SOLO_A, "owner"),
    ("mbr_jan_b", "usr_jan", SOLO_B, "owner"),
]
TOKEN_SPECS = {  # token name -> (person, project scope)
    "olga_b": ("usr_olga", [BILLING]),  # owner of Billing
    "ann_b": ("usr_ann", [BILLING]),  # tech_lead of Billing
    "ann_s": ("usr_ann", [SEARCH]),  # developer of Search, scoped to it
    "owen_b": ("usr_owen", [BILLING]),  # the company Owner's token: no row in Billing
}
OLGA_B, ANN_B, ANN_S = "mbr_olga_b", "mbr_ann_b", "mbr_ann_s"
BOB, KIT, ANN, PIA, OLGA = "mbr_bob_b", "mbr_kit_b", "mbr_ann_b", "mbr_pia_b", "mbr_olga_b"
CARA_S, NOPE = "mbr_cara_s", "mbr_nope_b"
EVE, GUS, HAL = "mbr_eve_s", "mbr_gus_s", "mbr_hal_s"
RITA, SAM = "mbr_rita_p", "mbr_sam_p"
IVO, JAN = "mbr_ivo_a", "mbr_jan_b"
SECRETS: dict[str, str] = {}


# --- helpers ---------------------------------------------------------------------------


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


def _scope(projects=(BILLING, SEARCH, PLAIN, SOLO_A, SOLO_B, "")):
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(_company(), frozenset(projects))


def _projects():
    return importlib.import_module("kroker_server.apps.projects.models")


def _seed() -> None:
    scope = _scope()
    _models().Company.objects.create_in(scope, id=_company(), name="Kroker", licence_ref=None)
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
    data = raw if raw is not None else ("" if body is None else json.dumps(body))
    response = _client(cookie).generic(
        method, path, data=data, content_type="application/json", **headers
    )
    return _view(response)


SESS: dict[str, tuple[str, str]] = {}  # person -> (session token, csrf token)


def _items(view: dict[str, Any]) -> list[dict[str, Any]]:
    if view.get("status") != 200:
        return []
    return json.loads(view["text"]).get("items", [])


def _tag_of(pid: str, mid: str, reader: str = "usr_owen") -> str:
    """The member's entity tag as the list serves it; a missing tag or member is named."""
    for item in _items(_call("GET", f"{BASE}/projects/{pid}/members", who=reader)):
        if item.get("id") == mid:
            return item.get("etag") or '"missing"'
    return '"absent"'


def _change(
    pid: str,
    mid: str,
    role: str,
    *,
    who: str | None = None,
    token: str | None = None,
    tag: str | None = None,
) -> dict[str, Any]:
    """A PATCH of one member's role; the tag is a fresh list read's, unless the row names one."""
    if tag is None:
        tag = _tag_of(pid, mid)
    return _call(
        "PATCH",
        f"{BASE}/projects/{pid}/members/{mid}",
        who=who,
        token=token,
        body={"role": role},
        tag=tag,
    )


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


def _roles(pid: str | None = None) -> list[list[Any]]:
    """Every membership row (id, project, role) of the company, or of one project, by raw SQL."""
    if pid is None:
        rows = _sql(
            "SELECT id, project, role FROM membership WHERE company_id = %s ORDER BY id",
            [_company()],
        )
    else:
        rows = _sql(
            "SELECT id, project, role FROM membership WHERE company_id = %s AND project = %s "
            "ORDER BY id",
            [_company(), pid],
        )
    return [list(row) for row in rows]


def _role_of(mid: str) -> str | None:
    rows = _sql("SELECT role FROM membership WHERE company_id = %s AND id = %s", [_company(), mid])
    return rows[0][0] if rows else None


def _audit_mark() -> int:
    return _sql("SELECT COALESCE(max(id), 0) FROM audit_entry WHERE company_id = %s", [_company()])[
        0
    ][0]


def _audit_since(mark: int, action: str) -> list[list[Any]]:
    return [
        list(row)
        for row in _sql(
            "SELECT action, channel, principal, object, project FROM audit_entry "
            "WHERE company_id = %s AND id > %s AND action = %s ORDER BY id",
            [_company(), mark, action],
        )
    ]


# --- the world -------------------------------------------------------------------------


def chaos_world() -> None:
    _seed()
    services = _services()
    for person in PEOPLE:
        signed = services._open_session(person, "/")
        SESS[person] = (signed.session_token, signed.csrf_token)
    for name in TOKEN_SPECS:
        _mint(name)

    _step("roles_start", lambda: _roles())
    _step(
        "list_billing_start",
        lambda: _call("GET", f"{BASE}/projects/{BILLING}/members", who="usr_olga"),
    )
    _step(
        "list_plain_start", lambda: _call("GET", f"{BASE}/projects/{PLAIN}/members", who="usr_rita")
    )
    _step("bob_tag_0", lambda: _tag_of(BILLING, BOB))
    _step(
        "owen_list_billing_start",
        lambda: _call("GET", f"{BASE}/projects/{BILLING}/members", who="usr_owen"),
    )

    _refusals()
    _writes()
    _race_tag_bob()
    _race_two_owners()
    _search_owners()
    _solo_owners()

    _step("roles_end", lambda: _roles())
    _step(
        "list_billing_end",
        lambda: _call("GET", f"{BASE}/projects/{BILLING}/members", who="usr_olga"),
    )
    _step(
        "audit_member_changes",
        lambda: [
            list(row)
            for row in _sql(
                "SELECT action, channel, principal, object, project FROM audit_entry "
                "WHERE company_id = %s AND action = 'member.change_role' ORDER BY id",
                [_company()],
            )
        ],
    )


def _refusals() -> None:
    """Every refusal the contract names; none may change a role. The company Owner's grant of
    Owner comes last, after the snapshot: an accepted write (member.manage is always theirs)."""
    _step("r01_developer_changes_ann", lambda: _change(BILLING, ANN, "developer", who="usr_bob"))
    _step("r02_outside_changes_bob", lambda: _change(BILLING, BOB, "viewer", who="usr_dan"))
    _step("r03_viewer_changes_ann_search", lambda: _change(SEARCH, ANN_S, "viewer", who="usr_cara"))
    _step("r04_cross_project_member", lambda: _change(BILLING, CARA_S, "viewer", who="usr_olga"))
    _step("r05_unknown_member", lambda: _change(BILLING, NOPE, "viewer", who="usr_olga"))
    _step("r06_tech_lead_grants_owner", lambda: _change(BILLING, BOB, "owner", who="usr_ann"))
    _step("r07_tech_lead_demotes_owner", lambda: _change(BILLING, PIA, "developer", who="usr_ann"))
    _step("r08_unknown_role", lambda: _change(BILLING, BOB, "superadmin", who="usr_olga"))
    _step("r08_role_after", lambda: _role_of(BOB))
    _step(
        "r09_no_tag",
        lambda: _call(
            "PATCH",
            f"{BASE}/projects/{BILLING}/members/{BOB}",
            who="usr_olga",
            body={"role": "viewer"},
        ),
    )
    _step(
        "r10_forged_tag",
        lambda: _change(BILLING, BOB, "viewer", who="usr_olga", tag='"0000000000000000"'),
    )
    _step(
        "r11_ann_tag_on_bob",
        lambda: _change(BILLING, BOB, "viewer", who="usr_olga", tag=_tag_of(BILLING, ANN)),
    )
    _step("r13_token_out_of_scope", lambda: _change(BILLING, BOB, "viewer", token="ann_s"))
    _step("r14_token_developer_in_scope", lambda: _change(SEARCH, CARA_S, "qa", token="ann_s"))
    _step("r15_company_owner_token", lambda: _change(BILLING, BOB, "viewer", token="owen_b"))
    _step("refusals_roles", lambda: _roles())  # every refusal above, before the company Owner's
    _step("owen_grants_owner", lambda: _change(BILLING, BOB, "owner", who="usr_owen"))
    _step("roles_after_owen_grants", lambda: _roles())


def _writes() -> None:
    """The accepted writes, in order: each one is the state the next one reads."""
    _step("mark_w01", _audit_mark)  # taken before the write it brackets
    _step(
        "w01_olga_demotes_bob",
        lambda: _change(BILLING, BOB, "viewer", who="usr_olga"),  # a fresh tag, read just before
    )
    _step("w01_role_after", lambda: _role_of(BOB))
    _step(
        "w02_stale_tag_after_write",
        lambda: _change(BILLING, BOB, "qa", who="usr_olga", tag=RESULTS["bob_tag_0"]),
    )
    _step("w02_role_after", lambda: _role_of(BOB))
    _step("w01_audit", lambda: _audit_since(RESULTS["mark_w01"], "member.change_role"))
    _step(
        "list_billing_after_w01",
        lambda: _call("GET", f"{BASE}/projects/{BILLING}/members", who="usr_olga"),
    )
    _step("w03_viewer_bob_changes_ann", lambda: _change(BILLING, ANN, "developer", who="usr_bob"))
    _step("w03_ann_role_after", lambda: _role_of(ANN))
    _step("w04_olga_promotes_bob", lambda: _change(BILLING, BOB, "tech_lead", who="usr_olga"))
    _step("w05_promoted_bob_changes_kit", lambda: _change(BILLING, KIT, "viewer", who="usr_bob"))
    _step("w06_company_owner_changes_kit", lambda: _change(BILLING, KIT, "qa", who="usr_owen"))
    _step("w06_role_after", lambda: _role_of(KIT))
    mark_token = _step("mark_token", _audit_mark)
    _step("w07_token_olga_grants_owner", lambda: _change(BILLING, BOB, "owner", token="olga_b"))
    _step("w07_audit", lambda: _audit_since(mark_token, "member.change_role"))
    _step("w07_role_after", lambda: _role_of(BOB))
    _step("w08_token_ann_changes_kit", lambda: _change(BILLING, KIT, "designer", token="ann_b"))
    _step("w09_token_ann_demotes_owner", lambda: _change(BILLING, BOB, "developer", token="ann_b"))
    _step("w09_role_after", lambda: _role_of(BOB))


def _race_tag_bob() -> None:
    """Five role changes of one member with one tag: one lands, the four stale ones are refused."""
    tag = _tag_of(BILLING, BOB)
    roles = ["viewer", "qa", "designer", "product_owner", "developer"]
    _step(
        "race_tag_bob",
        lambda: _race(
            [lambda r=r: _change(BILLING, BOB, r, who="usr_olga", tag=tag) for r in roles]
        ),
    )
    _step("race_tag_bob_role", lambda: _role_of(BOB))


def _race_two_owners() -> None:
    """Two owners demote each other at once in a two-owner project: one may land, the other must
    not, and the project keeps an owner."""
    tag_sam = _tag_of(PLAIN, SAM)
    tag_rita = _tag_of(PLAIN, RITA)
    _step(
        "race_two_owners",
        lambda: _race(
            [
                lambda: _change(PLAIN, SAM, "developer", who="usr_rita", tag=tag_sam),
                lambda: _change(PLAIN, RITA, "viewer", who="usr_sam", tag=tag_rita),
            ]
        ),
    )
    _step("plain_roles_after_race", lambda: _roles(PLAIN))


def _solo_owners() -> None:
    """The company Owner (no project row) removes a project's only Owner (its member.manage always
    holds, as removeMember does); and the only Owner may demote itself (no last-project-Owner
    rule). Each on its own project."""
    _step("solo_a_roles_start", lambda: _roles(SOLO_A))
    _step("solo_a_company_removes_owner", lambda: _change(SOLO_A, IVO, "viewer", who="usr_owen"))
    _step("solo_a_roles_after_removal", lambda: _roles(SOLO_A))
    _step("solo_b_self_demotes", lambda: _change(SOLO_B, JAN, "developer", who="usr_jan"))
    _step("solo_b_roles_after_self", lambda: _roles(SOLO_B))


def _search_owners() -> None:
    """Three owners, two of them demoting: both may land, one owner is left (not over-strict)."""
    tag_gus = _tag_of(SEARCH, GUS)
    tag_eve = _tag_of(SEARCH, EVE)
    _step(
        "race_three_owners",
        lambda: _race(
            [
                lambda: _change(SEARCH, GUS, "developer", who="usr_eve", tag=tag_gus),
                lambda: _change(SEARCH, EVE, "viewer", who="usr_hal", tag=tag_eve),
            ]
        ),
    )
    _step("search_roles_after", lambda: _roles(SEARCH))
