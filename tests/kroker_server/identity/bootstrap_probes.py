"""027 T407c (CR-P3-04 §4(i)): the child-interpreter probes behind test_bootstrap_owner.py.

Each function sets Django up from the environment its row gave it (sign_in_probes' contract:
_setup, _emit and RESULTS), seeds a company with no Owner and two people with real sessions, and
drives POST /api/v1/bootstrap/owner through Django's test client as a browser sends it: the session
cookie, the X-CSRF-Token, the Idempotency-Key and the JSON body. Each answer is recorded whole
(status, Content-Type, body text). The one-time token is kept in this process: the answers carry
booleans about it (echoed, stored raw, stored as a hash), never the token itself.

The `cli_*` probes prepare the company for the `python -m kroker_server.bootstrap_link` rows, which
run in their own interpreters from the test.
"""

from __future__ import annotations

import json
import os
from typing import Any

from sign_in_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    RESULTS,
    _all_text,
    _company,
    _emit,
    _models,
    _rows,
    _scope,
    _services,
    _setup,
)

PATH = "/api/v1/bootstrap/owner"
SESSION_COOKIE = "kroker_session"
ANN, BOB = "usr_ann", "usr_bob"
ANSWERS = ("bearer_only", "no_csrf", "unknown_token", "unreadable", "owner", "replay", "mismatch")
ANSWERS_AFTER = ("spent_other_person",)


def _client(token: str | None = None):
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    client.raise_request_exception = False  # an unhandled error is the response's 5xx, not a raise
    if token is not None:
        client.cookies[SESSION_COOKIE] = token
    return client


def _post(
    name: str,
    *,
    cookie: str | None = None,
    bearer: str | None = None,
    csrf: str | None = None,
    key: str | None = None,
    body: Any = None,
    raw: str | None = None,
) -> dict[str, Any]:
    headers: dict[str, str] = {}
    if bearer is not None:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {bearer}"
    if csrf is not None:
        headers["HTTP_X_CSRF_TOKEN"] = csrf
    if key is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    if raw is None:
        raw = json.dumps(body) if body is not None else ""
    response = _client(cookie).post(PATH, data=raw, content_type="application/json", **headers)
    RESULTS[name] = {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "text": response.content.decode("utf-8", errors="replace"),
    }
    return RESULTS[name]


def _seed() -> None:
    """The company with no Owner, and Ann and Bob as its people."""
    models = _models()
    scope = _scope()
    models.Company.objects.create_in(scope, id=_company(), name="Kroker Install", licence_ref=None)
    for person, name, email in ((ANN, "Ann", "ann@example.test"), (BOB, "Bob", "bob@example.test")):
        models.Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}", email=email, display_name=name
        )


def _owners() -> list[str]:
    return sorted(row["person"] for row in _rows(_models().Membership, role="owner", project=""))


def bootstrap_route() -> None:
    services = _services()
    models = _models()
    _seed()
    ann = services._open_session(ANN, "/")
    bob = services._open_session(BOB, "/")
    token = services.create_bootstrap_link()
    body = {"bootstrap_token": token}
    cookie = {"cookie": ann.session_token, "csrf": ann.csrf_token}

    # the refusals that come before the link is looked at: nothing is granted by any of them
    _post("bearer_only", bearer=ann.session_token, key="k-bearer", body=body)
    _post("no_csrf", cookie=ann.session_token, key="k-no-csrf", body=body)
    _post(
        "unknown_token",
        **cookie,
        key="k-unknown",
        body={"bootstrap_token": "never-issued-by-this-install"},
    )
    _post("unreadable", **cookie, key="k-unreadable", raw="{not json")
    RESULTS["owners_before_happy"] = _owners()

    # the happy path, its replay, and the same key with another body
    _post("owner", **cookie, key="k-happy", body=body)
    _post("replay", **cookie, key="k-happy", body=body)
    _post("mismatch", **cookie, key="k-happy", body={"bootstrap_token": "another-body"})

    # the spent link, asked for by someone else (a new key): refused, the Owner unchanged
    _post(
        "spent_other_person",
        cookie=bob.session_token,
        csrf=bob.csrf_token,
        key="k-spent",
        body=body,
    )
    RESULTS["owners_after"] = _owners()
    RESULTS["link_used"] = [row.get("used_at") is not None for row in _rows(models.BootstrapLink)]
    texts = [RESULTS[name]["text"] for name in ANSWERS + ANSWERS_AFTER]
    RESULTS["token_echoed"] = any(token in text for text in texts)
    RESULTS["token_stored_raw"] = any(token in text for text in _all_text())
    RESULTS["token_hash_stored"] = any(
        row["token_hash"] == services._hash(token) for row in _rows(models.BootstrapLink)
    )


def cli_seed() -> None:
    _seed()


def cli_stored() -> None:
    """Whether the token the link command printed is stored anywhere but as its hash."""
    services = _services()
    models = _models()
    token = os.environ.get("T407C_TOKEN", "")
    RESULTS["token_stored_raw"] = bool(token) and any(token in text for text in _all_text())
    RESULTS["token_hash_stored"] = bool(token) and any(
        row["token_hash"] == services._hash(token) for row in _rows(models.BootstrapLink)
    )


def cli_owned() -> None:
    """The company gets its Owner, so the link command has nothing to print."""
    services = _services()
    services.bootstrap_owner(ANN, services.create_bootstrap_link())
    RESULTS["owners"] = _owners()
