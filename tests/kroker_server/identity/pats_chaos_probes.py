"""027 T410 part 2 chaos: the child-interpreter probes behind test_pats_chaos.py.

`chaos_world` sets Django up from the environment its row gave (sign_in_probes' _setup), seeds one
company, its people, projects and memberships, their cookie sessions, and personal access tokens
written straight into the `pat` table (only the sha256 hex of each secret, as the contract says the
server keeps it). Then it sends the calls and records each response, and the stored rows read raw
(the oracle does not use the code under test). Every step runs in its own guard, so one missing
route fails only the rows that read it.

The sweep runs every implemented operation whose contract security lists patBearer, once with the
token and once with an oracle session: a person whose memberships are exactly the token's in-scope
rows. Each sweep call runs in a transaction that is rolled back, so the sweep writes nothing.

The mutating steps come last, and no row reads a step it does not need.
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import hashlib
import importlib
import json
import logging
import re
import secrets
import threading
from pathlib import Path
from typing import Any

from sign_in_probes import (  # noqa: F401 - RESULTS, _emit and _setup are the kit's names
    RESULTS,
    _company,
    _emit,
    _models,
    _services,
    _setup,
)

REPO = Path(__file__).resolve().parents[3]
CONTRACT = REPO / "api" / "control-plane" / "paths"
ME = "/api/v1/me"
PATS = "/api/v1/me/pats"
PREFS = "/api/v1/me/preferences"
LOGOUT = "/api/v1/auth/logout"
MINT = "/api/v1/gateway-tokens"
SESSION_COOKIE = "kroker_session"
CSRF_HEADER = "HTTP_X_CSRF_TOKEN"
IF_MATCH = "HTTP_IF_MATCH"
AUTH = "HTTP_AUTHORIZATION"
IDEM = "HTTP_IDEMPOTENCY_KEY"
BILLING, PLAIN, GHOST = "prj_billing_01", "prj_plain_01", "prj_ghost_01"
COMPANY_WIDE = ""  # the owner row's project
PEOPLE = {
    "usr_ann": "Ann Martin",  # tech lead of Billing, and company Owner
    "usr_bob": "Bob Lee",  # developer of Billing
    "usr_cara": "Cara Owen",  # company Owner, no project row
    "usr_eve": "Eve Park",  # viewer of Plain
    "usr_shadow": "Shadow Oracle",  # Ann's rows, minus the company Owner row
    "usr_nobody": "No Memberships",  # no rows at all
}
PROJECTS = {BILLING: ("Billing", "#4f7cff", "Invoices"), PLAIN: ("Plain", None, "")}
MEMBERSHIPS = [
    ("mbr_ann_b", "usr_ann", BILLING, "tech_lead"),
    ("mbr_ann_co", "usr_ann", COMPANY_WIDE, "owner"),
    ("mbr_bob_b", "usr_bob", BILLING, "developer"),
    ("mbr_cara_co", "usr_cara", COMPANY_WIDE, "owner"),
    ("mbr_eve_p", "usr_eve", PLAIN, "viewer"),
    ("mbr_shadow_b", "usr_shadow", BILLING, "tech_lead"),
]
# the tokens: name -> (person, project scope, decision scope, expiry offset, revoked)
TOKEN_SPECS = {
    "ann_billing": ("usr_ann", [BILLING], False, 30, False),
    "ann_sibling": ("usr_ann", [BILLING], False, 30, False),
    "ann_decide": ("usr_ann", [BILLING], True, 30, False),
    "ann_plain": ("usr_ann", [PLAIN], False, 30, False),
    "ann_ghost": ("usr_ann", [GHOST], False, 30, False),
    "ann_empty": ("usr_cara", [], False, 30, False),  # not stored by createPat: seeded off Ann
    "ann_company": ("usr_cara", [COMPANY_WIDE], False, 30, False),  # as above
    "ann_expired": ("usr_ann", [BILLING], False, -1, False),
    "ann_revoked": ("usr_ann", [BILLING], False, 30, True),
    "ann_soon": ("usr_ann", [BILLING], False, 1.0 / 1440, False),  # a minute
    "bob_billing": ("usr_bob", [BILLING], False, 30, False),
    "bob_other": ("usr_bob", [BILLING], False, 30, False),
}
# every malformed Authorization value; each is sent beside Ann's live session cookie
MALFORMED = {
    "no_scheme": "{secret}",
    "empty_value": "Bearer ",
    "trailing_text": "Bearer {secret} x",
    "two_tokens": "Bearer {secret}, Bearer {secret}",
    "cut_short": "Bearer {secret_cut}",
    "non_ascii": "Bearer {secret}\u00e9",
    "scheme_twice": "Bearer Bearer {secret}",
}
PAT_RE = re.compile(r"kpat_[A-Za-z0-9_-]{20,}")
# seeded tokens whose owner's list is not asserted: their stored scope is one createPat refuses, so
# the list of that owner is not a contract answer (the sweep skips GET /me/pats for them only)
UNLISTED = {"ann_empty", "ann_company"}

TOKENS: dict[str, dict[str, Any]] = {}
SEEN: list[str] = []  # every secret the world made: the scans read for each
CAPTURED: list[str] = []


class _Capture(logging.Handler):
    """Every record the process logs during the world, with its traceback."""

    def emit(self, record: logging.LogRecord) -> None:
        CAPTURED.append(self.format(record))


# --- helpers ------------------------------------------------------------------------------------


def _now() -> dt.datetime:
    from django.utils import timezone

    return timezone.now()


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _sql(statement: str, params: list[Any] | tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, list(params))
        return list(cursor.fetchall()) if cursor.description else []


def _scope(projects=()):
    import importlib

    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(_company(), frozenset(projects))


def _projects():
    import importlib

    return importlib.import_module("kroker_server.apps.projects.models")


def _seed() -> None:
    scope = _scope([BILLING, PLAIN, COMPANY_WIDE])
    # the company row: GET /company answers from it, and a missing row is a 404 for everyone
    _models().Company.objects.create_in(scope, id=_company(), name="Kroker", licence_ref=None)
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


def _mint(name: str) -> None:
    """A token row written as the contract says the server keeps it. The secret is the test's."""
    person, scope, decision, offset, revoked = TOKEN_SPECS[name]
    secret = "kpat_" + secrets.token_urlsafe(32)  # 256 bits of urlsafe base64
    TOKENS[name] = {"id": f"pat_{name}", "secret": secret, "person": person}
    SEEN.append(secret)
    now = _now()
    expires = now + dt.timedelta(days=offset)  # a negative offset is in the past
    RESULTS[f"seed_{name}"] = "ok"
    try:
        _sql(
            "INSERT INTO pat (company_id, id, person, token_hash, project_scope, decision_scope, "
            "expires_at, revoked_at, last_used_at, name, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NULL, %s, %s)",
            [
                _company(), f"pat_{name}", person, _digest(secret), scope, decision, expires,
                now if revoked else None, name, now,
            ],
        )  # fmt: skip
    except Exception as error:  # the row is refused: the rows that need it say so
        RESULTS[f"seed_{name}"] = f"{type(error).__name__}: {str(error)[:200]}"


# --- HTTP ---------------------------------------------------------------------------------------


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
        "location": response.get("Location"),
        "text": response.content.decode("utf-8", errors="replace"),
    }


def _call(
    method: str,
    path: str,
    *,
    cookie: str | None = None,
    auth: str | None = None,
    csrf: str | None = None,
    body: Any = None,
    if_match: str | None = None,
    idem: str | None = None,
) -> dict[str, Any]:
    extra: dict[str, str] = {}
    if auth is not None:
        extra[AUTH] = auth
    if csrf is not None:
        extra[CSRF_HEADER] = csrf
    if if_match is not None:
        extra[IF_MATCH] = if_match
    if idem is not None:
        extra[IDEM] = idem
    data = "" if body is None else (body if isinstance(body, str) else json.dumps(body))
    response = _client(cookie).generic(
        method, path, data=data, content_type="application/json", **extra
    )
    return _view(response)


def _bearer(secret: str) -> str:
    return f"Bearer {secret}"


def _shape(view: dict[str, Any]) -> list[Any]:
    """What an oracle compares: the status, the problem's code, and the body's top-level keys."""
    code, keys = None, None
    text = view["text"]
    if text[:1] == "{":
        try:
            body = json.loads(text)
        except ValueError:
            keys = "not json"
        else:
            if isinstance(body, dict):
                code, keys = body.get("code"), sorted(body)
    return [view["status"], code, keys]


def _etag(view: dict[str, Any]) -> str:
    return view["etag"] or '"missing"'


def _guard(name: str, check) -> Any:
    try:
        RESULTS[name] = check()
    except BaseException as error:  # a failing step is a result, not a crash of the probe
        RESULTS[name] = {"error": f"{type(error).__name__}: {str(error)[:300]}"}
    return RESULTS[name]


# --- the contract's implemented patBearer operations --------------------------------------------


def _patbearer_ops() -> list[tuple[str, str, str]]:
    import yaml

    found = []
    for file in sorted(CONTRACT.glob("*.yaml")):
        document = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
        for template, item in document.items():
            if not str(template).startswith("/") or not isinstance(item, dict):
                continue
            for method, operation in item.items():
                if method not in {"get", "post", "put", "patch", "delete"}:
                    continue
                schemes = [name for entry in operation.get("security", []) for name in entry]
                if "patBearer" in schemes:
                    found.append((method.upper(), str(template), operation["operationId"]))
    return sorted(found)


def _fill(template: str, project: str) -> str:
    values = {"project_id": project, "member_id": "mbr_bob_b", "pat_id": "pat_bob_billing"}
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), "x_unknown"), template)


def _implemented(path: str) -> bool:
    from django.urls import Resolver404, resolve

    try:
        resolve(path)
    except Resolver404:
        return False
    return True


def _rolled_back(call):
    from django.db import transaction

    with transaction.atomic():
        try:
            return call()
        finally:
            transaction.set_rollback(True)


def _sweep(label: str, token: str, oracle: str) -> None:
    """Each implemented patBearer operation, with the token and with the oracle session."""
    rows = []
    for method, template, operation_id in _patbearer_ops():
        variants = [BILLING, PLAIN] if "{project_id}" in template else ["-"]
        for project in variants:
            path = "/api/v1" + _fill(template, "" if project == "-" else project)
            if not _implemented(path):
                continue
            if operation_id == "identity_listPats" and token in UNLISTED:
                continue
            body = None if method in {"GET", "DELETE"} else {}
            idem = f"sweep-{operation_id}-{project}"
            token_view = _rolled_back(
                lambda m=method, p=path, b=body, k=idem: _call(
                    m, p, auth=_bearer(TOKENS[token]["secret"]), body=b, idem=k
                )
            )
            oracle_view = _rolled_back(
                lambda m=method, p=path, b=body, k=idem: _call(
                    m,
                    p,
                    cookie=oracle_session[oracle],
                    csrf=oracle_csrf[oracle],
                    body=b,
                    idem=k,
                )
            )
            rows.append({
                "op": operation_id, "method": method, "path": path, "project": project,
                "token": _shape(token_view), "oracle": _shape(oracle_view),
            })  # fmt: skip
    RESULTS[label] = rows


oracle_session: dict[str, str] = {}
oracle_csrf: dict[str, str] = {}


# --- the worlds ---------------------------------------------------------------------------------


def chaos_world() -> None:
    capture = _Capture()
    capture.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s\n%(exc_text)s"))
    root = logging.getLogger()
    previous = root.level
    root.addHandler(capture)
    root.setLevel(logging.DEBUG)
    try:
        _world()
    finally:
        root.removeHandler(capture)
        root.setLevel(previous)
        RESULTS["log_text"] = "\n".join(CAPTURED)
        RESULTS["log_records"] = len(CAPTURED)
        RESULTS["scan_log_hits"] = [s for s in SEEN if s in RESULTS["log_text"]]


def _world() -> None:
    _seed()
    services = _services()
    for person in PEOPLE:
        signed = services._open_session(person, "/")
        oracle_session[person] = signed.session_token
        oracle_csrf[person] = signed.csrf_token
    ann = oracle_session["usr_ann"]
    ann_csrf = oracle_csrf["usr_ann"]
    bob = oracle_session["usr_bob"]
    bob_csrf = oracle_csrf["usr_bob"]
    RESULTS["sessions_made"] = sorted(oracle_session)
    for name in TOKEN_SPECS:
        _mint(name)

    # who is asking, with a live cookie and without one
    _guard("ann_me_cookie", lambda: _call("GET", ME, cookie=ann))
    etag_before = _etag(RESULTS["ann_me_cookie"])
    _guard("ann_me_token", lambda: _call("GET", ME, auth=_bearer(TOKENS["ann_billing"]["secret"])))
    _guard(
        "ann_me_token_again",
        lambda: _call("GET", ME, auth=_bearer(TOKENS["ann_billing"]["secret"])),
    )
    RESULTS["last_used_after_good_call"] = _last_used("ann_billing")

    # bearer refusals: each beside Ann's live cookie, which must not rescue them
    for name in ("ann_expired", "ann_revoked"):
        _guard(f"{name}_beside_cookie", lambda n=name: _call(
            "GET", ME, cookie=ann, auth=_bearer(TOKENS[n]["secret"])))  # fmt: skip
        RESULTS[f"{name}_last_used"] = _last_used(name)
    unknown = "kpat_" + secrets.token_urlsafe(32)
    SEEN.append(unknown)
    _guard("unknown_beside_cookie", lambda: _call(
        "GET", ME, cookie=ann, auth=_bearer(unknown)))  # fmt: skip
    for label, template in MALFORMED.items():
        secret = TOKENS["ann_billing"]["secret"]
        header = template.format(secret=secret, secret_cut=secret[:-4])
        _guard(f"malformed_{label}", lambda h=header: _call("GET", ME, cookie=ann, auth=h))
    RESULTS["ann_soon_works"] = _call("GET", ME, auth=_bearer(TOKENS["ann_soon"]["secret"]))
    RESULTS["secrets"] = {name: spec["secret"] for name, spec in TOKENS.items()}
    RESULTS["pats_route_exists"] = _implemented(f"{PATS}/pat_nope")

    # a cookie-only operation answers 401 to a bearer alone
    _guard("logout_bearer_only", lambda: _call(
        "POST", LOGOUT, auth=_bearer(TOKENS["ann_billing"]["secret"]), body={}))  # fmt: skip
    _guard("mint_bearer_only", lambda: _call(
        "POST", MINT, auth=_bearer(TOKENS["ann_billing"]["secret"]), body={}))  # fmt: skip

    # the cookie write without CSRF stays refused: the control for the bearer write below
    _guard("cookie_write_no_csrf", lambda: _call(
        "PATCH", PREFS, cookie=ann, body={"theme": "light"}, if_match=etag_before))  # fmt: skip

    # the sweeps: every implemented patBearer operation, token beside its oracle
    _sweep("sweep_ann_billing", "ann_billing", "usr_shadow")
    _sweep("sweep_ann_plain", "ann_plain", "usr_nobody")
    _sweep("sweep_ann_ghost", "ann_ghost", "usr_nobody")
    _sweep("sweep_ann_empty", "ann_empty", "usr_nobody")
    _sweep("sweep_ann_company", "ann_company", "usr_nobody")
    _sweep("sweep_ann_decide", "ann_decide", "usr_shadow")
    _sweep("sweep_bob_billing", "bob_billing", "usr_bob")
    RESULTS["ann_projects_cookie"] = _call("GET", "/api/v1/projects", cookie=ann)
    _guard("ann_projects_token", lambda: _call(
        "GET", "/api/v1/projects", auth=_bearer(TOKENS["ann_billing"]["secret"])))  # fmt: skip

    _token_refusals(ann)
    RESULTS["audit_token_body"] = _call(
        "GET", "/api/v1/audit", auth=_bearer(TOKENS["ann_billing"]["secret"])
    )
    # threads: one worker thread runs the token and the cookie calls in turn
    _leak(ann, TOKENS["ann_billing"]["secret"], oracle_session["usr_nobody"])

    # ---- the mutating steps, last ----
    before = _call("GET", ME, cookie=ann)
    _guard("bearer_write", lambda: _call(
        "PATCH", PREFS, auth=_bearer(TOKENS["ann_billing"]["secret"]),
        body={"theme": "dark"}, if_match=_etag(before)))  # fmt: skip
    RESULTS["audit_channel_of_bearer_write"] = _audit_channel()

    _guard("bob_token_before_removal", lambda: _call(
        "GET", f"/api/v1/projects/{BILLING}",
        auth=_bearer(TOKENS["bob_billing"]["secret"]),
    ))  # fmt: skip
    _pats(ann, ann_csrf, bob, bob_csrf)
    _decision_guard()
    _removal(bob)
    RESULTS["scan_secret_hits"] = _secret_hits(SEEN)


def _token_refusals(ann: str) -> None:
    """Ann's token against two company-owner operations, sent as a real call: the company PATCH with
    the ETag the cookie read, and the project create with its key. Each must be refused at the
    guard (403 scope_missing); a 405 or a 412 is no refusal of the guard."""
    _guard("company_etag", lambda: _call("GET", "/api/v1/company", cookie=ann))
    tag = _etag(RESULTS["company_etag"])
    token = _bearer(TOKENS["ann_billing"]["secret"])
    patch = {"name": "Renamed by a token"}
    _guard(
        "token_patch_company",
        lambda: _call("PATCH", "/api/v1/company", auth=token, body=patch, if_match=tag),
    )
    _guard("token_create_project", lambda: _call(
        "POST", "/api/v1/projects", auth=token, body={"name": "Token project"},
        idem="k-token-project"))  # fmt: skip


def _last_used(name: str) -> str | None:
    rows = _sql("SELECT last_used_at FROM pat WHERE id = %s", [f"pat_{name}"])
    return None if not rows or rows[0][0] is None else str(rows[0][0])


def _audit_channel() -> list[list[Any]]:
    rows = _sql(
        "SELECT channel, principal, principal_kind FROM audit_entry WHERE company_id = %s "
        "AND action = 'preferences.update' AND principal = 'usr_ann' ORDER BY id DESC LIMIT 1",
        [_company()],
    )
    return [list(row) for row in rows]


def _leak(ann: str, secret: str, nobody: str) -> None:
    """Token and cookie calls on one worker thread, in turn; the views come back as results."""
    from django.db import connection

    def run() -> dict[str, Any]:
        steps: dict[str, Any] = {"thread": threading.get_ident()}
        try:
            steps["owner_before"] = _view(_client(ann).get(f"/api/v1/projects/{PLAIN}"))
            steps["token_plain"] = _call("GET", f"/api/v1/projects/{PLAIN}", auth=_bearer(secret))
            steps["owner_after"] = _view(_client(ann).get(f"/api/v1/projects/{PLAIN}"))
            steps["token_audit"] = _call("GET", "/api/v1/audit", auth=_bearer(secret))
            steps["owner_audit"] = _view(_client(ann).get("/api/v1/audit"))
            steps["token_again"] = _call("GET", f"/api/v1/projects/{PLAIN}", auth=_bearer(secret))
            steps["nobody"] = _view(_client(nobody).get(f"/api/v1/projects/{PLAIN}"))
        finally:
            connection.close()
        return steps

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        RESULTS["leak"] = pool.submit(run).result(timeout=120)
    RESULTS["leak_main_thread"] = threading.get_ident()


def _pats(ann: str, ann_csrf: str, bob: str, bob_csrf: str) -> None:
    expires = (_now() + dt.timedelta(days=30)).isoformat()
    body = {"name": "ci-one", "project_scope": [BILLING], "expires_at": expires}
    first = _guard("create_first", lambda: _call(
        "POST", PATS, cookie=ann, csrf=ann_csrf, body=body, idem="k-1"))  # fmt: skip
    if first.get("status") == 201:
        created = json.loads(first["text"])
        TOKENS["created_first"] = {"id": created["id"], "secret": created["secret"]}
        SEEN.append(created["secret"])
        RESULTS["created_hash_stored"] = _sql(
            "SELECT token_hash FROM pat WHERE id = %s", [created["id"]]
        )
    _guard("create_replay_same", lambda: _call(
        "POST", PATS, cookie=ann, csrf=ann_csrf, body=body, idem="k-1"))  # fmt: skip
    replay = RESULTS["create_replay_same"]
    if replay.get("status") == 201:
        again = json.loads(replay["text"])
        TOKENS["created_again"] = {"id": again["id"], "secret": again["secret"]}
        SEEN.append(again["secret"])
    if "created_first" in TOKENS:
        _guard("old_secret_after_replay", lambda: _call(
            "GET", ME, auth=_bearer(TOKENS["created_first"]["secret"])))  # fmt: skip
    if "created_again" in TOKENS:
        _guard("new_secret_after_replay", lambda: _call(
            "GET", ME, auth=_bearer(TOKENS["created_again"]["secret"])))  # fmt: skip
    changed = dict(body, name="ci-other")
    _guard("create_same_key_other_body", lambda: _call(
        "POST", PATS, cookie=ann, csrf=ann_csrf, body=changed, idem="k-1"))  # fmt: skip
    _guard("create_no_key", lambda: _call(
        "POST", PATS, cookie=ann, csrf=ann_csrf, body=body))  # fmt: skip
    _guard("create_by_token", lambda: _call(
        "POST", PATS, auth=_bearer(TOKENS["ann_billing"]["secret"]), body=body, idem="k-b",
    ))  # fmt: skip
    refusals = {
        "plain_project": dict(body, project_scope=[PLAIN]),
        "empty_scope": dict(body, project_scope=[]),
        "past_expiry": dict(body, expires_at=(_now() - dt.timedelta(days=1)).isoformat()),
        "blank_name": dict(body, name="   "),
    }
    for label, changed_body in refusals.items():
        _guard(f"create_{label}", lambda b=changed_body, k=label: _call(
            "POST", PATS, cookie=ann, csrf=ann_csrf, body=b, idem=f"k-{k}"))  # fmt: skip
    _guard("create_bob_same_key", lambda: _call(
        "POST", PATS, cookie=bob, csrf=bob_csrf, body=body, idem="k-1"))  # fmt: skip
    _guard("list_ann", lambda: _call("GET", PATS, cookie=ann))
    listed = RESULTS["list_ann"].get("text", "")
    RESULTS["list_secret_hits"] = [s for s in SEEN if s in listed]
    RESULTS["list_hash_hits"] = [_digest(s) for s in SEEN if _digest(s) in listed]
    # revocation: by a token (the sibling), again, the sibling's next call, another's, unknown
    sibling = f"{PATS}/pat_ann_sibling"
    _guard("revoke_sibling_by_token", lambda: _call(
        "DELETE", sibling, auth=_bearer(TOKENS["ann_billing"]["secret"])))  # fmt: skip
    _guard("revoke_sibling_again", lambda: _call(
        "DELETE", sibling, auth=_bearer(TOKENS["ann_billing"]["secret"])))  # fmt: skip
    _guard("sibling_after_revoke", lambda: _call(
        "GET", ME, cookie=ann, auth=_bearer(TOKENS["ann_sibling"]["secret"])))  # fmt: skip
    _guard("sibling_alone_after_revoke", lambda: _call(
        "GET", ME, auth=_bearer(TOKENS["ann_sibling"]["secret"])))  # fmt: skip
    _guard("revoke_bobs_by_ann", lambda: _call(
        "DELETE", f"{PATS}/pat_bob_other", cookie=ann, csrf=ann_csrf))  # fmt: skip
    _guard("revoke_unknown", lambda: _call(
        "DELETE", f"{PATS}/pat_nope", cookie=ann, csrf=ann_csrf))  # fmt: skip
    _revoked_replay(ann, ann_csrf, body)
    ann_token = _bearer(TOKENS["ann_billing"]["secret"])
    _guard("create_bearer_check", lambda: _call("GET", PATS, auth=ann_token))


def _store_state(token_id: str) -> dict[str, Any]:
    """What a replay could write: the token's stored hash and revocation, the company's token count
    and its audit row count."""
    return {
        "hash": _sql(
            "SELECT token_hash, revoked_at IS NOT NULL FROM pat WHERE id = %s", [token_id]
        ),
        "pats": _sql("SELECT count(*) FROM pat WHERE company_id = %s", [_company()])[0][0],
        "audit": _sql("SELECT count(*) FROM audit_entry WHERE company_id = %s", [_company()])[0][0],
    }


def _revoked_replay(ann: str, ann_csrf: str, body: dict[str, Any]) -> None:
    revoke_body = dict(body, name="ci-revoked")
    made = _guard("revoked_create", lambda: _call(
        "POST", PATS, cookie=ann, csrf=ann_csrf, body=revoke_body, idem="k-revoked"))  # fmt: skip
    if made.get("status") != 201:
        return
    made_body = json.loads(made["text"])
    SEEN.append(made_body["secret"])
    RESULTS["revoked_id"] = made_body["id"]
    _guard("revoked_revoke", lambda: _call(
        "DELETE", f"{PATS}/{made_body['id']}", cookie=ann, csrf=ann_csrf))  # fmt: skip
    before = _store_state(made_body["id"])
    _guard("revoked_replay", lambda: _call(
        "POST", PATS, cookie=ann, csrf=ann_csrf, body=revoke_body, idem="k-revoked"))  # fmt: skip
    RESULTS["revoked_replay_state"] = {"before": before, "after": _store_state(made_body["id"])}


def _decision_guard() -> None:
    """decision.answer at the guard, with a token Principal: BE-4 has no answer route (T423). The
    token's project scope is set where the middleware sets it, so the guard reads it as a request
    would."""
    guard = importlib.import_module("kroker_server.http.guard")
    scoping = importlib.import_module("kroker_server.db.scoping")
    problems = importlib.import_module("kroker_server.http.problems")

    def attempt(name: str, principal, scope: list[str], project: str) -> None:
        def run() -> dict[str, Any]:
            with scoping.token_limit_cleared():
                if principal.token:
                    scoping.limit_to_token(principal.id, frozenset(scope))
                try:
                    guard.authorize(principal, "decisions_answerDecision", project=project)
                except problems.ApiProblem as error:
                    return {"allowed": False, "status": error.status, "code": error.code}
                return {"allowed": True}

        _guard(name, run)

    def token(decision: bool):
        return guard.Principal("person", "usr_ann", token=True, decision_scope=decision)

    attempt("guard_token_no_decision", token(False), [BILLING], BILLING)
    attempt("guard_token_decision", token(True), [BILLING], BILLING)
    attempt("guard_token_decision_outside", token(True), [BILLING], PLAIN)
    attempt("guard_token_decision_companywide", token(True), [COMPANY_WIDE], BILLING)
    attempt("guard_cookie", guard.Principal("person", "usr_ann"), [], BILLING)


def _removal(bob: str) -> None:
    """Bob's Billing membership goes: his token then answers as a person with no rows."""
    _sql("DELETE FROM membership WHERE company_id = %s AND id = %s", [_company(), "mbr_bob_b"])
    _guard("removed_member_token", lambda: _call(
        "GET", f"/api/v1/projects/{BILLING}",
        auth=_bearer(TOKENS["bob_billing"]["secret"]),
    ))  # fmt: skip
    _guard("removed_member_oracle", lambda: _call(
        "GET", f"/api/v1/projects/{BILLING}", cookie=oracle_session["usr_nobody"]))  # fmt: skip


def _secret_hits(secrets_seen: list[str]) -> list[str]:
    """Every text column of every table in the control store, read for each secret."""
    columns = _sql(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND data_type IN ('text', 'character varying', 'json', "
        "'jsonb', 'ARRAY')"
    )
    hits = []
    for table, column in columns:
        for secret in secrets_seen:
            if not secret:
                continue
            found = _sql(
                f'SELECT count(*) FROM "{table}" WHERE strpos("{column}"::text, %s) > 0',
                [secret],
            )
            if found and found[0][0]:
                hits.append(f"{table}.{column}")
    return sorted(set(hits))
