"""027 T423: the child-interpreter probes behind test_exit_be4.py.

The kit (projects_kit.child) runs `<probe>()` after Django is set up, then prints RESULTS as the
last line. Three probes:

- `sweep`: every request of the plan in T423_PLAN (JSON, written by the test), anonymously, through
  Django's test client. Each answer is recorded under the plan's id, whole or as what it raised.
- `world`: Ann (tech_lead of Billing) and Bob (developer of Search) with a session each. Each one
  reads and writes the endpoints the row names, as a browser sends them, and records the answer.
- `guard`: the one guard (kroker_server.http.guard.authorize) with an agent session and with no
  principal, and no store behind it.

No session token and no access token is ever recorded: a minted token is read for its claims and
then dropped from the answer, so the child's output carries no credential.
"""

from __future__ import annotations

import json
import os
from typing import Any

import jwt
from projects_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    BASE,
    BILLING,
    RESULTS,
    SEARCH,
    _all,
    _audit_models,
    _call,
    _client,
    _company,
    _emit,
    _models,
    _projects,
    _services,
    _setup,
    _view,
)
from sign_in_probes import _refusal

ANN, BOB = "usr_ann", "usr_bob"
OWN = {"ann": BILLING, "bob": SEARCH}
OTHER = {"ann": SEARCH, "bob": BILLING}
MINT = f"{BASE}/gateway-tokens"
GARBAGE = "t423-not-a-session-token"


# --- the sweep: anonymous answers --------------------------------------------------------------


def sweep() -> None:
    """Each planned request, anonymously; the answer (or what the request raised) per id."""
    for item in json.loads(os.environ["T423_PLAN"]):
        headers = dict(item.get("headers", {}))
        body = item.get("body")
        data = json.dumps(body) if body is not None else ""
        try:
            response = _client().generic(
                item["method"],
                item["url"],
                data=data,
                content_type="application/json",
                **headers,
            )
            RESULTS[item["id"]] = _view(response)
        except Exception as error:  # one request that breaks is that row's answer alone
            RESULTS[item["id"]] = {"raised": f"{type(error).__name__}: {str(error)[:200]}"}


# --- the world: two people, real sessions -----------------------------------------------------


def _seed() -> None:
    import importlib

    from django.utils import timezone

    scoping = importlib.import_module("kroker_server.db.scoping")
    scope, identity, projects = _all(), _models(), _projects()
    identity.Company.objects.create_in(
        scope, id=_company(), name="Kroker Install", licence_ref=None
    )
    for project, name, colour, description in (
        (BILLING, "Billing", "#4f7cff", "Invoices, dunning and the billing gateway"),
        (SEARCH, "Search", "#e0a526", "Search over runs, chats and Brain"),
    ):
        projects.Project.objects.create_in(
            scope, id=project, name=name, colour=colour, description=description
        )
    for person, name, email in (
        (ANN, "Ann Martin", "ann@example.test"),
        (BOB, "Bob Lee", "bob@example.test"),
    ):
        identity.Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}", email=email, display_name=name
        )
    identity.Membership.objects.create_in(
        scope, id="mbr_ann_b", person=ANN, project=BILLING, role="tech_lead"
    )
    identity.Membership.objects.create_in(
        scope, id="mbr_bob_s", person=BOB, project=SEARCH, role="developer"
    )
    audit = _audit_models().AuditEntry
    for project in (BILLING, SEARCH):
        scoped = scoping.Scope(_company(), frozenset({project}))
        audit.objects.create_in(
            scoped,
            principal=ANN if project == BILLING else BOB,
            principal_kind="person",
            channel="browser",
            action="t423.seed",
            object=f"seed-{project}",
            at=timezone.now(),
            project=project,
        )


def _as(who: str, token: str, csrf: str) -> None:
    """Every read and write the rows name, as `who`, recorded under `who:<name>`."""
    own, other = OWN[who], OTHER[who]
    get = {
        "projects": (f"{BASE}/projects", None),
        "project:own": (f"{BASE}/projects/{own}", None),
        "project:other": (f"{BASE}/projects/{other}", None),
        "members:own": (f"{BASE}/projects/{own}/members", None),
        "members:other": (f"{BASE}/projects/{other}/members", None),
        "deciders:own": (f"{BASE}/projects/{own}/deciders", None),
        "deciders:other": (f"{BASE}/projects/{other}/deciders", None),
        "people": (f"{BASE}/people", None),
        "audit": (f"{BASE}/audit", None),
        "audit:other": (f"{BASE}/audit", {"project": other}),
        "me": (f"{BASE}/me", None),
    }
    for name, (path, query) in get.items():
        RESULTS[f"{who}:{name}"] = _call("GET", path, token, query=query)
    RESULTS[f"{who}:mint"] = _mint(who, token, csrf, {})
    RESULTS[f"{who}:mint:other"] = _mint(who, token, csrf, {"project_ids": [other]})


def _verified(token: str) -> dict[str, Any]:
    """The token's claims, checked against the published key of its own kid, as the gateway does."""
    from kroker_server.apps.ingest.keys import keys

    header = jwt.get_unverified_header(token)
    key = next(item for item in keys() if item.kid == header["kid"])
    return jwt.decode(
        token,
        jwt.PyJWK(dict(key.public_jwk)).key,
        algorithms=[key.algorithm],
        audience="kroker-gateway",
        issuer="kroker",
    )


def _mint(who: str, token: str, csrf: str, body: dict[str, Any]) -> dict[str, Any]:
    view = _call("POST", MINT, token, body=body, csrf=csrf)
    if view["status"] == 200:
        payload = json.loads(view["text"])
        claims = _verified(payload["access_token"])
        view["token_projects"] = sorted(entry["project_id"] for entry in claims["projects"])
        view["token_subject"] = claims["sub"]
        del payload["access_token"]  # a credential is read for its claims, never recorded
        view["text"] = json.dumps(payload)
    return view


def world() -> None:
    _seed()
    services = _services()
    for who, person in (("ann", ANN), ("bob", BOB)):
        signed = services._open_session(person, "/")
        _as(who, signed.session_token, signed.csrf_token)
    RESULTS["ann:garbage"] = _call("GET", f"{BASE}/projects", GARBAGE)


# --- the guard: an agent session and no principal ----------------------------------------------


def guard() -> None:
    from kroker_server.http.guard import Principal, authorize

    RESULTS["guard:agent"] = _refusal(
        lambda: authorize(
            Principal("agent_session", "ses_t423_01"),
            "decisions_answerDecision",
            project=BILLING,
        )
    )
    RESULTS["guard:anonymous"] = _refusal(
        lambda: authorize(None, "projects_getProject", project=BILLING)
    )
