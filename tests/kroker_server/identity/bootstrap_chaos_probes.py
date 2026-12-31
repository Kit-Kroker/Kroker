"""027 T407 part 3 (CR-P3-04): the child-interpreter probes behind test_bootstrap_chaos.py.

Each probe runs one world: one company (KROKER_COMPANY_ID), its people, its links, and the
attempts a row needs. Attempts go through `kroker_server.apps.identity.services` (the service
rows) or through the route (`POST /api/v1/bootstrap/owner`, through Django's test client with the
console's settings: the route rows). A refusal is recorded as the ApiProblem's status and code, a
success as what the service returned, anything else as "unexpected". Nothing here asserts: the test
file reads RESULTS and decides. A check that raises is recorded as {"error": ...}.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sign_in_probes import (  # noqa: F401 - the runner calls _setup and _emit on this module
    RESULTS,
    _company,
    _emit,
    _models,
    _record,
    _scope,
    _services,
    _setup,
)

ROUTE = "/api/v1/bootstrap/owner"
HOST = "console.example.test"
OWNED = "company.bootstrap_owner"
PERSONS = [f"usr_{name}" for name in ("ann", "ben", "cara", "dan", "eve", "fay", "gus", "hal")]
NOBODY = "usr_nobody"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _sql(statement: str, params: list[Any]) -> list[tuple[Any, ...]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, params)
        return list(cursor.fetchall()) if cursor.description else []


def _seed(persons: list[str] = PERSONS) -> None:
    models = _models()
    scope = _scope()
    if not models.Company.objects.scoped(scope).filter(id=_company()).exists():
        models.Company.objects.create_in(scope, id=_company(), name="Company", licence_ref=None)
    for person in persons:
        models.Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}",
            email=f"{person[4:]}@example.test", display_name=person,
        )  # fmt: skip


def _owners() -> list[str]:
    models = _models()
    rows = models.Membership.objects.scoped(_scope()).filter(role="owner", project="")
    return sorted(row.person for row in rows)


def _links() -> list[Any]:
    return list(_models().BootstrapLink.objects.scoped(_scope()).values_list("used_at", flat=True))


def _audit() -> list[list[str]]:
    rows = _sql(
        "SELECT principal, channel, action, object FROM audit_entry "
        "WHERE company_id = %s AND action = %s ORDER BY at",
        [_company(), OWNED],
    )
    return [list(row) for row in rows]


def _state() -> dict[str, Any]:
    links = _links()
    return {
        "owners": _owners(),
        "links_total": len(links),
        "links_spent": sum(1 for used in links if used is not None),
        "audit": _audit(),
    }


def _attempt(call: Callable[[], Any]) -> dict[str, Any]:
    from django.db import connection

    from kroker_server.http.problems import ApiProblem

    try:
        return {"accepted": call()}
    except ApiProblem as problem:
        return {"status": problem.status, "code": problem.code}
    except Exception as error:  # not a refusal the contract names
        return {"unexpected": f"{type(error).__name__}: {str(error)[:200]}"}
    finally:
        connection.close()


def _race(calls: list[Callable[[], Any]], attempt: bool = True) -> list[dict[str, Any]]:
    """Every call starts at once, each on its own thread and database connection. A service call
    is wrapped by `_attempt`; a route call (`attempt=False`) is recorded as the response it got."""
    barrier = threading.Barrier(len(calls))

    def run(call: Callable[[], Any]) -> dict[str, Any]:
        barrier.wait(timeout=60)
        return _attempt(call) if attempt else call()

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(run, calls))


def _hostile(token: str) -> dict[str, str]:
    """Tokens that are not the link's: each must be refused, and none may spend it."""
    return {
        "empty": "",
        "leading_space": " " + token,
        "trailing_newline": token + "\n",
        "trailing_space": token + " ",
        "upper_case": token.upper(),
        "nul_prefix": "\x00" + token,
        "lone_surrogate": "\ud800",
        "shortened": token[:-1],
        "extended": token + "x",
        "hash_as_token": _sha(token),
        "one_megabyte": "a" * 1_000_000,
    }


# --- service worlds ----------------------------------------------------------------------


def svc_sequence() -> None:
    _seed()
    services = _services()
    link_a = services.create_bootstrap_link()
    link_b = services.create_bootstrap_link()
    RESULTS["links_distinct"] = link_a != link_b
    RESULTS["hostile"] = {
        name: _attempt(lambda t=token: services.bootstrap_owner("usr_ann", t))
        for name, token in _hostile(link_a).items()
    }
    RESULTS["state_after_hostile"] = _state()
    RESULTS["unknown_person"] = _attempt(lambda: services.bootstrap_owner(NOBODY, link_a))
    RESULTS["state_after_unknown"] = _state()
    RESULTS["ann_spends"] = _attempt(lambda: services.bootstrap_owner("usr_ann", link_a))
    RESULTS["ben_replays"] = _attempt(lambda: services.bootstrap_owner("usr_ben", link_a))
    RESULTS["ann_replays"] = _attempt(lambda: services.bootstrap_owner("usr_ann", link_a))
    RESULTS["ben_other_link"] = _attempt(lambda: services.bootstrap_owner("usr_ben", link_b))
    RESULTS["mint_after_owner"] = _attempt(services.create_bootstrap_link)
    RESULTS["state"] = _state()
    RESULTS["stored"] = _stored(link_a)


def _stored(token: str) -> dict[str, Any]:
    """Where the token is kept: its hash in the link table, the token itself nowhere."""
    as_hash = _sql(
        "SELECT count(*) FROM bootstrap_link WHERE company_id = %s AND token_hash = %s",
        [_company(), _sha(token)],
    )[0][0]
    as_token = _sql("SELECT count(*) FROM bootstrap_link WHERE token_hash = %s", [token])[0][0]
    in_audit = _sql(
        "SELECT count(*) FROM audit_entry WHERE row_to_json(audit_entry)::text LIKE %s",
        [f"%{token}%"],
    )[0][0]
    return {"hash_rows": as_hash, "plain_rows": as_token, "audit_rows_with_token": in_audit}


def race_one_link() -> None:
    _seed()
    services = _services()
    token = services.create_bootstrap_link()
    RESULTS["outcomes"] = _race([_bound(services, p, token) for p in PERSONS])
    RESULTS["state"] = _state()


def race_one_person() -> None:
    _seed()
    services = _services()
    token = services.create_bootstrap_link()
    RESULTS["outcomes"] = _race([_bound(services, "usr_ann", token) for _ in range(8)])
    RESULTS["state"] = _state()


def race_two_links() -> None:
    _seed()
    services = _services()
    link_a, link_b = services.create_bootstrap_link(), services.create_bootstrap_link()
    RESULTS["outcomes"] = _race([
        _bound(services, "usr_ann", link_a),
        _bound(services, "usr_ben", link_b),
    ])  # fmt: skip
    RESULTS["state"] = _state()


def _bound(services: Any, person: str, token: str) -> Callable[[], Any]:
    return lambda: services.bootstrap_owner(person, token)


def cross_company_mint() -> None:
    _seed(["usr_ann"])
    RESULTS["token"] = _services().create_bootstrap_link()


def cross_company_spend() -> None:
    _seed(["usr_ann"])
    services = _services()
    token = os.environ["LINK_TOKEN"]
    RESULTS["attempt"] = _attempt(lambda: services.bootstrap_owner("usr_ann", token))
    RESULTS["state"] = _state()


def owned_seed() -> None:
    _seed(["usr_ann"])
    _services()._make_owner("usr_ann")
    RESULTS["state"] = _state()


# --- the route ----------------------------------------------------------------------------


def _client() -> Any:
    from django.test import Client

    return Client(secure=True, HTTP_HOST=HOST, raise_request_exception=False)


def _session(person: str) -> Any:
    return _services()._open_session(person, "/")


def _mint_pat() -> str:
    secret = "kpat_" + secrets.token_urlsafe(32)
    _sql(
        "INSERT INTO pat (company_id, id, person, token_hash, project_scope, decision_scope, "
        "expires_at, revoked_at, last_used_at, name, created_at) "
        "VALUES (%s, %s, %s, %s, %s, FALSE, now() + interval '30 days', NULL, NULL, %s, now())",
        [_company(), "pat_boot", "usr_ann", _sha(secret), [""], "boot"],
    )
    return secret


def _send(
    session: Any,
    *,
    key: str | None,
    body: Any = None,
    raw: str | None = None,
    csrf: bool = True,
    bearer: str | None = None,
) -> dict[str, Any]:
    client = _client()
    headers: dict[str, str] = {}
    if session is not None:
        client.cookies["kroker_session"] = session.session_token
        if csrf:
            headers["HTTP_X_CSRF_TOKEN"] = session.csrf_token
    if key is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    if bearer is not None:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {bearer}"
    data = raw if raw is not None else json.dumps(body)
    response = client.post(ROUTE, data=data, content_type="application/json", **headers)
    return _summary(response)


def _summary(response: Any) -> dict[str, Any]:
    text = response.content.decode("utf-8", "replace")
    try:
        parsed: Any = json.loads(text)
    except ValueError:
        parsed = None
    return {
        "status": response.status_code,
        "content_type": response.get("Content-Type"),
        "json": parsed,
        "text": text,
    }


def _route_body(token: str) -> dict[str, str]:
    return {"bootstrap_token": token}


def route_sequence() -> None:
    _seed(["usr_ann", "usr_ben"])
    services = _services()
    link = services.create_bootstrap_link()
    ann, ben = _session("usr_ann"), _session("usr_ben")
    RESULTS["anonymous"] = _summary(
        _client().post(ROUTE, data=json.dumps(_route_body(link)), content_type="application/json")
    )
    RESULTS["pat_bearer"] = _send(None, key="k-pat", body=_route_body(link), bearer=_mint_pat())
    RESULTS["no_csrf"] = _send(ann, key="k-nocsrf", body=_route_body(link), csrf=False)
    RESULTS["no_key"] = _send(ann, key=None, body=_route_body(link))
    RESULTS["malformed"] = _send(ann, key="k-bad", raw='{"bootstrap_token": ')
    RESULTS["extra_property"] = _send(
        ann, key="k-extra", body={**_route_body(link), "role": "owner"}
    )
    RESULTS["get"] = _summary(_client().get(ROUTE))
    revoked = _session("usr_ben")
    _revoke(revoked)
    RESULTS["revoked_session"] = _send(revoked, key="k-rev", body=_route_body(link))
    RESULTS["state_after_refusals"] = _state()
    RESULTS["happy"] = _send(ann, key="k-ann", body=_route_body(link))
    RESULTS["happy_echoes_token"] = {
        "token": link in RESULTS["happy"]["text"],
        "hash": _sha(link) in RESULTS["happy"]["text"],
    }
    RESULTS["replay_same"] = _send(ann, key="k-ann", body=_route_body(link))
    RESULTS["same_key_other_body"] = _send(ann, key="k-ann", body=_route_body("some-other-token"))
    RESULTS["other_person_spent"] = _send(ben, key="k-ben", body=_route_body(link))
    RESULTS["unknown_token"] = _send(ben, key="k-unk", body=_route_body("no-such-token"))
    RESULTS["state"] = _state()


def _revoke(session: Any) -> None:
    from django.utils import timezone

    models = _models()
    models.SignInSession.objects.scoped(_scope()).filter(
        token_hash=_services()._hash(session.session_token)
    ).update(revoked_at=timezone.now())


def route_owned_company() -> None:
    """A link minted before the company had an Owner, spent after: the route refuses it."""
    _seed(["usr_ann", "usr_ben"])
    services = _services()
    first, second = services.create_bootstrap_link(), services.create_bootstrap_link()
    ann, ben = _session("usr_ann"), _session("usr_ben")
    RESULTS["happy"] = _send(ann, key="k-ann", body=_route_body(first))
    RESULTS["owned_company"] = _send(ben, key="k-ben", body=_route_body(second))
    RESULTS["state"] = _state()


def route_race() -> None:
    _seed(PERSONS)
    services = _services()
    token = services.create_bootstrap_link()
    sessions = [_session(person) for person in PERSONS]
    body = _route_body(token)
    calls = [
        (lambda s=session, p=person: _send(s, key=f"k-{p}", body=body))
        for session, person in zip(sessions, PERSONS, strict=True)
    ]
    RESULTS["outcomes"] = _race(calls, attempt=False)
    RESULTS["state"] = _state()
