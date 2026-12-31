"""027 T413 follow-up (CR-P3-10) chaos: the child-interpreter probe behind
test_deciders_held_chaos.py.

`held_world` runs after Django is set up (sign_in_probes' _setup). It seeds one company, its people,
seven projects with their memberships (one company-wide row that is not an Owner row), and two
personal access tokens. It then reads the Who decides table through the routes as a browser or a
client would (cookie and CSRF, or bearer), changes memberships and invites through the routes, and
accepts an invite through the same service the sign-in calls. Every answer is recorded whole,
and the
memberships are read back by raw SQL, which is the oracle, not the code under test.

A route that is not built records its own status (405 for an unrouted method); each step runs in its
own guard, so one missing piece fails only the rows that read it.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import secrets
import uuid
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
HOLD, REMOVE, ROLE = "prj_held_01", "prj_remove_01", "prj_role_01"
INV, OWN, NOPO, OTHER = "prj_inv_01", "prj_own_01", "prj_nopo_01", "prj_other_01"
PROJECTS = {
    HOLD: ("Held", "#4f7cff", "Held"),
    REMOVE: ("Remove", None, ""),
    ROLE: ("Role", None, ""),
    INV: ("Invites", None, ""),
    OWN: ("Own", None, ""),
    NOPO: ("No product owner", None, ""),
    OTHER: ("Other", None, ""),
}
PEOPLE = {  # id -> (display name, email)
    "usr_owen": ("Owen Ray", "owen@example.test"),  # company Owner, no project row
    "usr_olga": ("Olga Nash", "olga@example.test"),  # owner Held
    "usr_tia": ("Tia Lind", "tia@example.test"),  # tech_lead Held and Remove
    "usr_pat": ("Pat Quinn", "pat@example.test"),  # product_owner Held and Remove
    "usr_dez": ("Dez Park", "dez@example.test"),  # designer Held
    "usr_vic": ("Vic Hale", "vic@example.test"),  # viewer Held
    "usr_ray": ("Ray Ochoa", "ray@example.test"),  # owner Remove
    "usr_rob": ("Rob Ince", "rob@example.test"),  # owner Role
    "usr_dan": ("Dan Reyes", "dan@example.test"),  # product_owner Role
    "usr_ivy": ("Ivy Sato", "ivy@example.test"),  # owner Invites
    "usr_pia": ("Pia Stone", "pia@example.test"),  # invited to Invites as product_owner
    "usr_eve": ("Eve Marsh", "eve@example.test"),  # invited to Invites as designer, expired
    "usr_sol": ("Sol Brandt", "sol@example.test"),  # the only owner of Own
    "usr_noah": ("Noah Bell", "noah@example.test"),  # the only owner of No product owner
    "usr_cy": ("Cy Adair", "cy@example.test"),  # a company-wide product_owner row (not Owner)
    "usr_oscar": ("Oscar Vidal", "oscar@example.test"),  # owner Other
    "usr_ola": ("Ola Strand", "ola@example.test"),  # product_owner Other
}
MEMBERSHIPS = [  # row id, person, project ("" is the company-wide row), role
    ("mbr_owen_co", "usr_owen", "", "owner"),
    ("mbr_olga_h", "usr_olga", HOLD, "owner"),
    ("mbr_tia_h", "usr_tia", HOLD, "tech_lead"),
    ("mbr_pat_h", "usr_pat", HOLD, "product_owner"),
    ("mbr_dez_h", "usr_dez", HOLD, "designer"),
    ("mbr_vic_h", "usr_vic", HOLD, "viewer"),
    ("mbr_ray_r", "usr_ray", REMOVE, "owner"),
    ("mbr_tia_r", "usr_tia", REMOVE, "tech_lead"),
    ("mbr_pat_r", "usr_pat", REMOVE, "product_owner"),
    ("mbr_rob_o", "usr_rob", ROLE, "owner"),
    ("mbr_dan_o", "usr_dan", ROLE, "product_owner"),
    ("mbr_ivy_i", "usr_ivy", INV, "owner"),
    ("mbr_sol_o", "usr_sol", OWN, "owner"),
    ("mbr_noah_n", "usr_noah", NOPO, "owner"),
    ("mbr_cy_co", "usr_cy", "", "product_owner"),
    ("mbr_oscar_x", "usr_oscar", OTHER, "owner"),
    ("mbr_ola_x", "usr_ola", OTHER, "product_owner"),
]
TOKEN_SPECS = {  # token name -> (person, project scope)
    "tia_h": ("usr_tia", [HOLD]),  # a tech_lead's token, scoped to Held
    "vic_h": ("usr_vic", [HOLD]),  # a viewer's token, scoped to Held
}
INVITES = {  # the address -> (role, project)
    "pia@example.test": ("product_owner", INV),
    "eve@example.test": ("designer", INV),
}
KINDS = [
    "clarify", "triage.hold", "gate.architecture", "gate.plan", "gate.task", "tool.escalation",
    "design.review", "gate.merge", "gate.deploy", "budget", "factory.measured", "lab.finalists",
    "swarm.checks_undecided", "agent.risky_action", "brain.revert_protected",
]  # fmt: skip
SECRETS: dict[str, str] = {}
SESS: dict[str, tuple[str, str]] = {}  # person -> (session token, csrf token)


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


def _scope(projects=(*PROJECTS, "")):
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(_company(), frozenset(projects))


def _seed() -> None:
    models = _models()
    scope = _scope()
    models.Company.objects.create_in(scope, id=_company(), name="Kroker", licence_ref=None)
    projects = importlib.import_module("kroker_server.apps.projects.models")
    for project, (name, colour, description) in PROJECTS.items():
        projects.Project.objects.create_in(
            scope, id=project, name=name, colour=colour, description=description
        )
    for person, (name, email) in PEOPLE.items():
        models.Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}", email=email, display_name=name
        )
    for row_id, person, project, role in MEMBERSHIPS:
        models.Membership.objects.create_in(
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
    data = "" if body is None else json.dumps(body)
    response = _client(cookie).generic(
        method, path, data=data, content_type="application/json", **headers
    )
    return _view(response)


def _deciders(pid: str, *, who: str | None = None, token: str | None = None) -> dict[str, Any]:
    return _call("GET", f"{BASE}/projects/{pid}/deciders", who=who, token=token)


def _put(
    pid: str,
    tag: str | None,
    mappings: list[dict[str, Any]],
    *,
    who: str | None = None,
    token: str | None = None,
) -> dict[str, Any]:
    return _call(
        "PUT",
        f"{BASE}/projects/{pid}/deciders",
        who=who,
        token=token,
        body={"mappings": mappings},
        tag=tag,
    )


def _table(view: dict[str, Any]) -> list[dict[str, Any]]:
    """The mappings of a table answer, as the wire gives them (held included)."""
    if view.get("status") != 200:
        return []
    return json.loads(view["text"]).get("mappings", [])


def _with_role(view: dict[str, Any], kind: str, role: str) -> list[dict[str, Any]]:
    """The table of `view` with one kind routed to `role`, without any held value."""
    rows = []
    for row in _table(view):
        mapping = {"decision_kind": row["decision_kind"], "role": row["role"]}
        if row["decision_kind"] == kind:
            mapping["role"] = role
        rows.append(mapping)
    return rows


def _inverted(view: dict[str, Any]) -> list[dict[str, Any]]:
    """The table of `view`, each held value forged to its opposite (a PUT must ignore it)."""
    return [
        {"decision_kind": r["decision_kind"], "role": r["role"], "held": not r.get("held")}
        for r in _table(view)
    ]


def _held(view: dict[str, Any]) -> dict[str, Any]:
    return {r["decision_kind"]: r.get("held") for r in _table(view)}


def _member_tag(pid: str, mid: str, reader: str = "usr_owen") -> str:
    view = _call("GET", f"{BASE}/projects/{pid}/members", who=reader)
    if view.get("status") != 200:
        return '"no-list"'
    for item in json.loads(view["text"]).get("items", []):
        if item.get("id") == mid:
            return item.get("etag") or '"missing"'
    return '"absent"'


def _change(pid: str, mid: str, role: str, who: str) -> dict[str, Any]:
    return _call(
        "PATCH",
        f"{BASE}/projects/{pid}/members/{mid}",
        who=who,
        body={"role": role},
        tag=_member_tag(pid, mid),
    )


def _roles(pid: str | None = None) -> list[list[Any]]:
    """Membership rows (id, project, role) of the company, or of one project, by raw SQL."""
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


def _invite_id_of(view: dict[str, Any]) -> str | None:
    if view.get("status") != 201:
        return None
    return json.loads(view["text"]).get("id")


def _accept(person: str, email: str) -> list[list[Any]]:
    """The sign-in of a verified address: its live invites become memberships (AS-ID-08)."""
    services = importlib.import_module("kroker_server.apps.projects.services")
    services.accept_invites(person, email)
    return _sql(
        "SELECT id, project, role FROM membership WHERE company_id = %s AND person = %s",
        [_company(), person],
    )


# --- the world -----------------------------------------------------------------------------------


def held_world() -> None:
    _seed()
    services = _services()
    for person in PEOPLE:
        signed = services._open_session(person, "/")
        SESS[person] = (signed.session_token, signed.csrf_token)
    for name in TOKEN_SPECS:
        _mint(name)

    _step("roles_start", lambda: _roles())
    _truth_at_rest()
    _remove_member()
    _role_change()
    _invites()
    _company_owner_leaves()
    _writes_on_held()
    _tokens_on_held()
    _step("roles_end", lambda: _roles())


def _truth_at_rest() -> None:
    _step("get_hold", lambda: _deciders(HOLD, who="usr_olga"))
    _step("get_nopo", lambda: _deciders(NOPO, who="usr_noah"))
    _step("get_nopo_company_owner", lambda: _deciders(NOPO, who="usr_owen"))
    _step("get_other", lambda: _deciders(OTHER, who="usr_oscar"))


def _remove_member() -> None:
    _step("remove_get_before", lambda: _deciders(REMOVE, who="usr_ray"))
    _step(
        "remove_pat",
        lambda: _call("DELETE", f"{BASE}/projects/{REMOVE}/members/mbr_pat_r", who="usr_ray"),
    )
    _step("remove_get_after_pat", lambda: _deciders(REMOVE, who="usr_ray"))
    _step(
        "remove_put_stale_membership",
        lambda: _put(
            REMOVE,
            RESULTS["remove_get_before"].get("etag"),
            _with_role(RESULTS["remove_get_before"], "clarify", "designer"),
            who="usr_ray",
        ),
    )
    _step("remove_get_after_put", lambda: _deciders(REMOVE, who="usr_ray"))
    _step(
        "remove_put_with_next_tag",
        lambda: _put(
            REMOVE,
            RESULTS["remove_get_after_put"].get("etag"),
            _table(RESULTS["remove_get_after_put"]),
            who="usr_ray",
        ),
    )
    _step(
        "remove_put_stale_after_change",
        lambda: _put(
            REMOVE,
            RESULTS["remove_get_before"].get("etag"),
            _table(RESULTS["remove_get_before"]),
            who="usr_ray",
        ),
    )


def _role_change() -> None:
    _step("role_get_before", lambda: _deciders(ROLE, who="usr_rob"))
    _step("change_dan", lambda: _change(ROLE, "mbr_dan_o", "designer", who="usr_rob"))
    _step("role_get_after", lambda: _deciders(ROLE, who="usr_rob"))
    _step("remove_get_before_tia", lambda: _deciders(REMOVE, who="usr_ray"))
    _step("change_tia", lambda: _change(REMOVE, "mbr_tia_r", "developer", who="usr_ray"))
    _step("remove_get_after_tia", lambda: _deciders(REMOVE, who="usr_ray"))
    _step(
        "remove_put_after_tia",
        lambda: _put(
            REMOVE,
            RESULTS["remove_get_before_tia"].get("etag"),
            _table(RESULTS["remove_get_before_tia"]),
            who="usr_ray",
        ),
    )


def _invites() -> None:
    _step("inv_get_before", lambda: _deciders(INV, who="usr_ivy"))
    invite_pia = _step(
        "invite_pia",
        lambda: _call(
            "POST",
            f"{BASE}/projects/{INV}/members",
            who="usr_ivy",
            body={"email": "pia@example.test", "role": "product_owner"},
            key=f"key-pia-{uuid.uuid4().hex}",
        ),
    )
    _step("inv_get_pending", lambda: _deciders(INV, who="usr_ivy"))
    _step("inv_roles_pending", lambda: _roles(INV))
    _step("accept_pia", lambda: _accept("usr_pia", "pia@example.test"))
    _step("inv_get_accepted", lambda: _deciders(INV, who="usr_ivy"))
    _step("inv_roles_accepted", lambda: _roles(INV))

    invite_eve = _step(
        "invite_eve",
        lambda: _call(
            "POST",
            f"{BASE}/projects/{INV}/members",
            who="usr_ivy",
            body={"email": "eve@example.test", "role": "designer"},
            key=f"key-eve-{uuid.uuid4().hex}",
        ),
    )
    eve_id = _invite_id_of(invite_eve)
    if eve_id is not None:
        _step(
            "expire_eve",
            lambda: _sql(
                "UPDATE invite SET expires_at = now() - interval '1 day' "
                "WHERE company_id = %s AND id = %s",
                [_company(), eve_id],
            ),
        )
    _step("accept_eve", lambda: _accept("usr_eve", "eve@example.test"))
    _step("inv_get_expired", lambda: _deciders(INV, who="usr_ivy"))
    _step("inv_roles_expired", lambda: _roles(INV))
    _step("invite_pia_answer", lambda: invite_pia)


def _company_owner_leaves() -> None:
    _step("own_get_before", lambda: _deciders(OWN, who="usr_owen"))
    _step(
        "own_remove_sol",
        lambda: _call("DELETE", f"{BASE}/projects/{OWN}/members/mbr_sol_o", who="usr_owen"),
    )
    _step("own_get_after", lambda: _deciders(OWN, who="usr_owen"))
    _step("own_roles_after", lambda: _roles(OWN))


def _writes_on_held() -> None:
    _step("hold_get", lambda: _deciders(HOLD, who="usr_olga"))
    _step(
        "hold_put_forged",
        lambda: _put(
            HOLD,
            RESULTS["hold_get"].get("etag"),
            _inverted(RESULTS["hold_get"]),
            who="usr_olga",
        ),
    )
    _step(
        "hold_put_change",
        lambda: _put(
            HOLD,
            RESULTS["hold_put_forged"].get("etag") or RESULTS["hold_get"].get("etag"),
            _with_role(RESULTS["hold_get"], "clarify", "developer"),
            who="usr_olga",
        ),
    )
    _step("hold_get_after_change", lambda: _deciders(HOLD, who="usr_olga"))
    _step(
        "hold_put_stale",
        lambda: _put(
            HOLD,
            RESULTS["hold_get"].get("etag"),
            _table(RESULTS["hold_get"]),
            who="usr_olga",
        ),
    )


def _tokens_on_held() -> None:
    _step("hold_get_cookie_now", lambda: _deciders(HOLD, who="usr_olga"))
    _step("hold_get_token_tia", lambda: _deciders(HOLD, token="tia_h"))
    _step("hold_get_token_vic", lambda: _deciders(HOLD, token="vic_h"))
    _step(
        "hold_put_token_tia",
        lambda: _put(
            HOLD,
            RESULTS["hold_get_cookie_now"].get("etag"),
            _inverted(RESULTS["hold_get_cookie_now"]),
            token="tia_h",
        ),
    )
