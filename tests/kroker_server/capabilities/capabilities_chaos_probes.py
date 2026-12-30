"""027 T414 chaos: the child-interpreter probe behind test_capabilities_chaos.py.

`chaos_world` runs after Django is set up (sign_in_probes' _setup). It seeds one company with a
project (Billing), three people (Owen, the company Owner with no project; Ann, tech lead of Billing;
Dan, with no membership) and the heartbeats the scenario names (T414_SCENARIO, JSON). It then sends
the requests through Django's test client and records each answer whole, plus the heartbeat rows as
the database holds them (raw SQL, so the oracle does not use the code under test).
"""

from __future__ import annotations

import importlib
import json
import os
from datetime import timedelta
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
BILLING = "prj_billing_01"
OTHER = "company_other"
PEOPLE = {  # id -> (name, email)
    "usr_owen": ("Owen Ray", "owen@example.test"),
    "usr_ann": ("Ann Martin", "ann@example.test"),
    "usr_dan": ("Dan Reyes", "dan@example.test"),
}


def _scope(company: str = "", projects: tuple[str, ...] = (BILLING, "")):
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(company or _company(), frozenset(projects))


def _client(token: str | None = None):
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    client.raise_request_exception = False  # an unhandled error is a 5xx answer, not a raise
    if token is not None:
        client.cookies[SESSION_COOKIE] = token
    return client


def _view(response) -> dict[str, Any]:
    return {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "text": response.content.decode("utf-8", errors="replace"),
    }


def _get(name: str, path: str, token: str | None = None) -> None:
    RESULTS[name] = _view(_client(token).get(path))


def _seed(scenario: dict[str, Any]) -> None:
    scope = _scope()
    projects = importlib.import_module("kroker_server.apps.projects.models")
    projects.Project.objects.create_in(
        scope, id=BILLING, name="Billing", colour="#4f7cff", description="Invoices"
    )
    _models().Company.objects.create_in(
        scope, id=_company(), name="Kroker Install", licence_ref=None
    )
    for person, (name, email) in PEOPLE.items():
        _models().Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}", email=email, display_name=name
        )
    _models().Membership.objects.create_in(
        scope, id="mbr_owen_co", person="usr_owen", project="", role="owner"
    )
    _models().Membership.objects.create_in(
        scope, id="mbr_ann_b", person="usr_ann", project=BILLING, role="tech_lead"
    )
    ingest = importlib.import_module("kroker_server.apps.ingest.models")
    from django.utils import timezone

    now = timezone.now()
    for row in scenario.get(
        "heartbeats", []
    ):  # newest first: the order of insertion is not the age
        ingest.DataPlaneHeartbeat.objects.create_in(
            scope,
            at=now + timedelta(seconds=row["offset"]),
            version=row["version"],
            health=row["health"],
        )
    if scenario.get("other_company"):
        other = _scope(OTHER, ("",))
        _models().Company.objects.create_in(other, id=OTHER, name="Other", licence_ref=None)
        ingest.DataPlaneHeartbeat.objects.create_in(
            other, at=now - timedelta(seconds=5), version="other-9", health={"status": "healthy"}
        )
    if scenario.get("licence"):
        capabilities = importlib.import_module("kroker_server.apps.capabilities.models")
        capabilities.Licence.objects.create_in(
            scope,
            file=b"not-a-real-licence",
            seats=50,
            projects=10,
            expires_at=now + timedelta(days=365),
            grace_until=None,
        )


def _stored() -> list[list[Any]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT at, version, health FROM data_plane_heartbeat WHERE company_id = %s "
            "ORDER BY at DESC",
            [_company()],
        )
        return [[at.isoformat(), version, health] for at, version, health in cursor.fetchall()]


def chaos_world() -> None:
    scenario = json.loads(os.environ.get("T414_SCENARIO") or "{}")
    _seed(scenario)
    services = _services()
    tok = {p: services._open_session(p, "/").session_token for p in PEOPLE}
    RESULTS["stored"] = _stored()

    _get("anon_capabilities", f"{BASE}/capabilities")
    _get("anon_planes", f"{BASE}/health/planes")
    _get("cap_owen", f"{BASE}/capabilities", tok["usr_owen"])
    _get("cap_dan", f"{BASE}/capabilities", tok["usr_dan"])
    _get("planes_owen", f"{BASE}/health/planes", tok["usr_owen"])
    _get("planes_ann", f"{BASE}/health/planes", tok["usr_ann"])
    _get("planes_dan", f"{BASE}/health/planes", tok["usr_dan"])
