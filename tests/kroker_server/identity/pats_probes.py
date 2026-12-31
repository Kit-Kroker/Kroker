"""027 T410b (CR-P3-07, part 2): the child-interpreter probes behind test_me_and_pats.py.

The world is me_probes' (Ann: tech lead of Billing, developer of Search, company Owner; Bob:
developer of Billing), reached through Django's test client with real HTTP semantics. The probe
runs the happy path in order and records each answer in RESULTS.

A personal access token's secret lives in this child only. The create answer that carries it is
recorded without it, and its shape (the prefix and the entropy in bytes) is recorded in its place,
so no secret reaches the child's output. Every step runs in its own try (me_probes' _data), so one
missing route or column fails only the rows that read it.
"""

from __future__ import annotations

import base64
import json
from datetime import timedelta
from typing import Any

from me_probes import (  # noqa: F401 - the world and the HTTP helpers are me_probes'
    BILLING,
    PLAIN,
    SEARCH,
    _audit_models,
    _client,
    _data,
    _scope,
    _seed,
    _view,
)
from sign_in_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    RESULTS,
    _emit,
    _services,
    _setup,
)

ME = "/api/v1/me"
PREFS = "/api/v1/me/preferences"
PATS = "/api/v1/me/pats"
CSRF_HEADER = "HTTP_X_CSRF_TOKEN"
IF_MATCH = "HTTP_IF_MATCH"
IDEMPOTENCY = "HTTP_IDEMPOTENCY_KEY"
AUTHORIZATION = "HTTP_AUTHORIZATION"
SECRET_PREFIX = "kpat_"


def _future() -> str:
    from django.utils import timezone

    return (timezone.now() + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _shape(secret: str | None) -> dict[str, Any]:
    """What a secret is, without the secret: whether it carries the prefix, and how many bytes
    its body decodes to (256 bits of urlsafe base64 is 32)."""
    if not secret:
        return {"prefix": False, "entropy_bytes": 0}
    body = secret[len(SECRET_PREFIX) :]
    try:
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except ValueError:
        raw = b""
    return {"prefix": secret.startswith(SECRET_PREFIX), "entropy_bytes": len(raw)}


# --- HTTP ----------------------------------------------------------------------------------------


def _send(
    method: str,
    path: str,
    *,
    cookie: str | None = None,
    bearer: str | None = None,
    csrf: str | None = None,
    key: str | None = None,
    tag: str | None = None,
    body: Any = None,
) -> dict[str, Any]:
    headers: dict[str, str] = {}
    if bearer is not None:
        headers[AUTHORIZATION] = f"Bearer {bearer}"
    if csrf is not None:
        headers[CSRF_HEADER] = csrf
    if key is not None:
        headers[IDEMPOTENCY] = key
    if tag is not None:
        headers[IF_MATCH] = tag
    client = _client(cookie)
    if method == "GET":
        response = client.get(path, **headers)
    elif method == "DELETE":
        response = client.delete(path, **headers)
    else:
        response = getattr(client, method.lower())(
            path,
            data=json.dumps(body) if body is not None else "",
            content_type="application/json",
            **headers,
        )
    return _view(response)


def _create(name: str, session: Any, key: str, body: dict[str, Any]) -> dict[str, Any]:
    """POST /me/pats as a browser sends it. Records the answer without its secret and returns
    the id and the secret, which only this child holds."""
    view = _send(
        "POST",
        PATS,
        cookie=session.session_token,
        csrf=session.csrf_token,
        key=key,
        body=body,
    )
    token_id = None
    secret = None
    if view["status"] == 201:
        payload = json.loads(view["text"])
        secret = payload.pop("secret", None)
        token_id = payload.get("id")
        view["text"] = json.dumps(payload, sort_keys=True)
        view["secret_shape"] = _shape(secret)
    RESULTS[name] = view
    return {"id": token_id, "secret": secret}


# --- the stored row, read directly so that a missing column fails only the rows that read it ----


def _row(columns: str, pat_id: str) -> dict[str, Any]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {columns} FROM pat WHERE id = %s", [pat_id])  # noqa: S608
        found = cursor.fetchone()
        names = [column[0] for column in cursor.description]
    return dict(zip(names, found or (), strict=False))


def _row_text(pat_id: str) -> str:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT row_to_json(pat)::text FROM pat WHERE id = %s", [pat_id])
        found = cursor.fetchone()
    return found[0] if found else ""


def _all_audit() -> list[dict[str, Any]]:
    rows = _audit_models().AuditEntry.objects.scoped(_scope(company_wide=True))
    return list(
        rows.order_by("id").values("principal", "principal_kind", "channel", "action", "object")
    )


# --- the world: the happy path, in order -------------------------------------------------------


def pats_world() -> None:
    _seed(_scope([BILLING, SEARCH, PLAIN, ""]))
    services = _services()
    ann = services._open_session("usr_ann", "/")
    bob = services._open_session("usr_bob", "/")

    # create (item 2): a token with one project, then one with two, which is the newer
    # the replay below sends this same object: a second _future() could differ by a second
    ci_body = {"name": "ci", "project_scope": [BILLING], "expires_at": _future()}
    first = _create("create", ann, "k-ci-1", ci_body)
    second = _create(
        "create_second",
        ann,
        "k-lap-1",
        {"name": "laptop", "project_scope": [BILLING, SEARCH], "expires_at": _future()},
    )
    bob_made = _create(
        "bob_create",
        bob,
        "k-bob-1",
        {"name": "bob-ci", "project_scope": [BILLING], "expires_at": _future()},
    )
    ci_id, ci_secret = first["id"], first["secret"]
    laptop_id, laptop_secret = second["id"], second["secret"]
    bob_id = bob_made["id"]
    RESULTS["secrets_issued"] = all((ci_secret, laptop_secret, bob_made["secret"]))

    # the stored row (item 1 and item 2): only the hash of the secret, and the two new columns
    _data(
        "row_ci",
        lambda: _row(
            "name, project_scope, decision_scope, expires_at, created_at, revoked_at, "
            "last_used_at, token_hash",
            ci_id,
        ),
    )
    _data(
        "row_ci_hash_is_sha256_of_secret",
        lambda: _row("token_hash", ci_id)["token_hash"] == services._hash(ci_secret or ""),
    )
    _data("row_ci_text_holds_secret", lambda: bool(ci_secret) and ci_secret in _row_text(ci_id))

    # list (item 2): the caller's own, newest first, and no secret in the answer
    RESULTS["list"] = _send("GET", PATS, cookie=ann.session_token)
    RESULTS["bob_list"] = _send("GET", PATS, cookie=bob.session_token)
    RESULTS["list_text_holds_no_secret"] = not any(
        secret and secret in RESULTS["list"]["text"] for secret in (ci_secret, laptop_secret)
    )

    # a bearer token (item 3): it reads what its person reads, and last_used_at is set by a call
    _data("last_used_before_bearer", lambda: _row("last_used_at", ci_id)["last_used_at"])
    RESULTS["bearer_me"] = _send("GET", ME, bearer=ci_secret)
    RESULTS["bearer_list"] = _send("GET", PATS, bearer=ci_secret)
    _data("last_used_after_bearer", lambda: _row("last_used_at", ci_id)["last_used_at"])

    # a write with a bearer token needs no CSRF token (item 3), and is audited with channel token
    RESULTS["bearer_patch"] = _send(
        "PATCH",
        PREFS,
        bearer=ci_secret,
        tag=RESULTS["bearer_me"].get("etag"),
        body={"theme": "light"},
    )

    # replay (item 2): the same key and body again is the same token, with a fresh secret; the
    # old secret stops working and the new one works
    replay = _create("replay", ann, "k-ci-1", ci_body)
    new_secret = replay["secret"]
    RESULTS["replay_same_id"] = replay["id"] == ci_id
    RESULTS["replay_secret_differs"] = bool(new_secret) and new_secret != ci_secret
    RESULTS["old_secret_me"] = _send("GET", ME, bearer=ci_secret)
    RESULTS["new_secret_me"] = _send("GET", ME, bearer=new_secret)

    # revoke (item 2 and item 7): by bearer, the laptop token; by session, ci, twice
    RESULTS["bearer_revoke"] = _send("DELETE", f"{PATS}/{laptop_id}", bearer=new_secret)
    RESULTS["laptop_secret_me"] = _send("GET", ME, bearer=laptop_secret)
    RESULTS["revoke"] = _send(
        "DELETE", f"{PATS}/{ci_id}", cookie=ann.session_token, csrf=ann.csrf_token
    )
    RESULTS["revoke_again"] = _send(
        "DELETE", f"{PATS}/{ci_id}", cookie=ann.session_token, csrf=ann.csrf_token
    )
    RESULTS["list_after_revoke"] = _send("GET", PATS, cookie=ann.session_token)
    RESULTS["revoked_secret_me"] = _send("GET", ME, bearer=new_secret)

    RESULTS["ids"] = {"ci": ci_id, "laptop": laptop_id, "bob": bob_id}
    RESULTS["audit"] = _all_audit()
