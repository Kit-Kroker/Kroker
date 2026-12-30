"""027 T418 chaos: the child-interpreter probes behind test_ingest_chaos.py.

`chaos_world` runs after Django is set up (sign_in_probes' _setup) with KROKER_INGEST_TOKEN and
KROKER_SIGNING_KEY_FILES set by the test. It seeds one company (Billing, Search; Ann, a tech lead of
Billing; Owen, the company Owner; Dan, with no membership), the lookup tables the data plane reads,
and the event hints that the retention rule must delete. It then sends the requests through Django's
test client and records each answer whole, with the stored rows read back by raw SQL.

`bare_world` runs with no ingest token and no signing keys configured: what the server does then.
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

BASE = "/ingest/v1"
SESSION_COOKIE = "kroker_session"
BILLING, SEARCH = "prj_billing_01", "prj_search_01"


def _scope(company: str = "", projects: tuple[str, ...] = (BILLING, SEARCH, "")):
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(company or _company(), frozenset(projects))


def _mod(name: str):
    return importlib.import_module(f"kroker_server.apps.{name}")


def _client(cookie: str | None = None):
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    client.raise_request_exception = False  # an unhandled error is a 5xx answer, not a raise
    if cookie is not None:
        client.cookies[SESSION_COOKIE] = cookie
    return client


def _view(response) -> dict[str, Any]:
    return {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "text": response.content.decode("utf-8", errors="replace"),
    }


def _call(
    name: str,
    method: str,
    path: str,
    *,
    bearer: str | None = None,
    cookie: str | None = None,
    body: Any = None,
    raw: str | None = None,
) -> None:
    """One request as the data plane (bearer) or a browser (cookie) sends it; recorded as `name`."""
    headers: dict[str, str] = {}
    if bearer is not None:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {bearer}"
    client = _client(cookie)
    if method == "GET":
        response = client.get(path, **headers)
    else:
        data = raw if raw is not None else _json(body)
        response = client.post(path, data=data, content_type="application/json", **headers)
    RESULTS[name] = _view(response)


def _json(body: Any) -> str:
    import json

    return json.dumps({} if body is None else body)


def _sql(statement: str, params: list[Any]) -> list[tuple[Any, ...]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, params)
        return list(cursor.fetchall()) if cursor.description else []


def _count(table: str) -> int:
    return _sql(f"SELECT count(*) FROM {table} WHERE company_id = %s", [_company()])[0][0]


def _hint(**fields: Any) -> dict[str, Any]:
    return {"sequence": 999, "project_id": BILLING, **fields}


def _seed() -> None:
    from django.utils import timezone

    scope = _scope()
    now = timezone.now()
    _models().Company.objects.create_in(
        scope, id=_company(), name="Kroker Install", licence_ref=None
    )
    for project, name in ((BILLING, "Billing"), (SEARCH, "Search")):
        _mod("projects.models").Project.objects.create_in(scope, id=project, name=name)
    people = {"usr_ann": "Ann Martin", "usr_dan": "Dan Reyes", "usr_owen": "Owen Ray"}
    for person, name in people.items():
        _models().Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}",
            email=f"{person[4:]}@example.test", display_name=name,
        )  # fmt: skip
    _models().Membership.objects.create_in(
        scope, id="mbr_ann_b", person="usr_ann", project=BILLING, role="tech_lead"
    )
    _models().Membership.objects.create_in(
        scope, id="mbr_owen_co", person="usr_owen", project="", role="owner"
    )
    automations = _mod("automations.models").Automation
    for automation, run_as in (("aut_run_ok", "usr_ann"), ("aut_run_agent", "kroker")):
        automations.objects.create_in(
            scope, id=automation, project=BILLING, name=automation, trigger={}, action={},
            run_as=run_as, budget_owner=None, mode="live", enabled=True,
        )  # fmt: skip
    access = _mod("agent_access.models")
    access.AgentAccessGrant.objects.create_in(
        scope, project=BILLING, agent_role="builder", tool="git.push", level="write"
    )
    access.QuotaSetting.objects.create_in(
        scope, project=BILLING, scope="tokens.month", limit_value=1000, value=12.5
    )
    access.BrainSpaceSetting.objects.create_in(
        scope, id="spc_billing_notes", project=BILLING, name="Notes", protected=False,
        cap_mb=None, role_permissions={},
    )  # fmt: skip
    sessions = {
        "ses_live_01": ("live", None, "usr_ann"),
        "ses_revoked_01": ("live", now - timedelta(hours=1), "usr_ann"),
        "ses_ended_01": ("ended", None, "usr_ann"),
        "ses_project_01": ("live", None, BILLING),
    }
    for session, (state, revoked, on_behalf_of) in sessions.items():
        access.AgentConnection.objects.create_in(
            scope, id=session, project=BILLING, client="claude-code", internal="internal",
            role="builder", model_family="claude", family_verified=True,
            on_behalf_of=on_behalf_of, token_hash=f"hash-{session}", state=state,
            revoked_at=revoked,
        )  # fmt: skip
    events = _mod("events.models").EventHint
    for run, hours in (("r_old25", 25), ("r_old23", 23)):  # the first is past the 24-hour window
        events.objects.create_in(
            scope,
            project=BILLING,
            type="run.started",
            run_id=run,
            ids=[],
            at=now - timedelta(hours=hours),
        )
    RESULTS["seeded_at"] = now.isoformat()


def _stored_events() -> list[list[Any]]:
    rows = _sql(
        "SELECT seq, project, type, run_id, ids, at FROM event_hint WHERE company_id = %s "
        "ORDER BY seq",
        [_company()],
    )
    return [[seq, project, kind, run, list(ids), at.isoformat()]
            for seq, project, kind, run, ids, at in rows]  # fmt: skip


def chaos_world() -> None:
    _seed()
    token = os.environ["KROKER_INGEST_TOKEN"]
    cookie = _services()._open_session("usr_ann", "/").session_token
    from django.utils import timezone

    now = timezone.now()
    valid = [
        _hint(type="run.started", run_id="r1", sequence=999),
        _hint(type="decision.opened", run_id="r1", decision_id="dec_1", sequence=5),
    ]

    # who is asking: 401 before anything is parsed or stored
    garbage = "{not json"
    _call("auth_missing", "POST", f"{BASE}/events", raw=garbage)
    _call("auth_wrong", "POST", f"{BASE}/events", bearer="w" * 32, raw=garbage)
    _call("auth_cookie", "POST", f"{BASE}/events", cookie=cookie, body={"hints": valid})
    _call("auth_pat", "POST", f"{BASE}/events", bearer="kpat_" + "a" * 40, body={"hints": valid})
    _call("auth_anon_lookup", "GET", f"{BASE}/projects/{BILLING}/agent-access")
    _call("auth_cookie_lookup", "GET", f"{BASE}/projects/{BILLING}/agent-access", cookie=cookie)
    _call("auth_good_garbage", "POST", f"{BASE}/events", bearer=token, raw=garbage)

    # events: server-assigned sequence, the batch stored whole or not at all
    _call("events_ok", "POST", f"{BASE}/events", bearer=token, body={"hints": valid})
    RESULTS["events_after_ok"] = _stored_events()
    before = _count("event_hint")
    partial = [
        _hint(type="card.proposed", run_id="r2", thread_id="t1", card_id="c1"),
        _hint(type="run.started", project_id="prj_nope_99", run_id="r3"),
    ]
    _call("events_partial", "POST", f"{BASE}/events", bearer=token, body={"hints": partial})
    middle = _count("event_hint")
    malformed = [_hint(type="run.started", run_id="r4"), _hint(type="run.started")]
    _call("events_malformed", "POST", f"{BASE}/events", bearer=token, body={"hints": malformed})
    RESULTS["events_partial_counts"] = [before, middle, _count("event_hint")]
    _call("events_empty", "POST", f"{BASE}/events", bearer=token, body={"hints": []})
    _call("events_extra", "POST", f"{BASE}/events", bearer=token,
          body={"hints": valid, "extra": 1})  # fmt: skip
    RESULTS["events_after_hostile"] = _stored_events()

    # heartbeats
    stamp = now.isoformat()
    RESULTS["hb_stamp"] = stamp
    beat = {"at": stamp, "version": "9.1", "status": "healthy", "health": {"load": 0.2}}
    _call("hb_ok", "POST", f"{BASE}/heartbeat", bearer=token, body=beat)
    future = {**beat, "at": (now + timedelta(hours=1)).isoformat()}
    _call("hb_future", "POST", f"{BASE}/heartbeat", bearer=token, body=future)
    same = (now - timedelta(minutes=10)).replace(microsecond=0).isoformat()
    _call("hb_same_1", "POST", f"{BASE}/heartbeat", bearer=token, body={**beat, "at": same})
    _call("hb_same_2", "POST", f"{BASE}/heartbeat", bearer=token, body={**beat, "at": same})
    RESULTS["hb_same_rows"] = _sql(
        "SELECT count(*) FROM data_plane_heartbeat WHERE company_id = %s AND at = %s",
        [_company(), (now - timedelta(minutes=10)).replace(microsecond=0)],
    )[0][0]
    RESULTS["hb_rows"] = [
        [at.isoformat(), version, json.loads(health) if isinstance(health, str) else health]
        for at, version, health in _sql(
            "SELECT at, version, health FROM data_plane_heartbeat WHERE company_id = %s "
            "ORDER BY at DESC",
            [_company()],
        )
    ]
    for name, field in (("hb_nul_version", {"version": "9.\x00"}),
                        ("hb_nul_status", {"status": "healthy\x00"}),
                        ("hb_nul_detail", {"health": {"k": "v\x00"}})):  # fmt: skip
        _call(name, "POST", f"{BASE}/heartbeat", bearer=token, body={**beat, **field})
    _call("hb_bad_at", "POST", f"{BASE}/heartbeat", bearer=token, body={**beat, "at": "soon"})

    # audit rows: the data plane's time, 201 only for a whole, known row
    audit = {
        "principal": {"id": "usr_ann", "kind": "person"},
        "channel": "gateway",
        "action": "agent.invoke",
        "object": "tool:git.push",
        "project": BILLING,
        "at": stamp,
        "policy_diff": None,
    }
    _call("audit_ok", "POST", f"{BASE}/audit", bearer=token, body=audit)
    RESULTS["audit_rows"] = [
        list(row)
        for row in _sql(
            "SELECT principal, channel, action, object, project, at FROM audit_entry "
            "WHERE company_id = %s AND action = 'agent.invoke'",
            [_company()],
        )
    ]
    before = _count("audit_entry")
    _call("audit_unknown_project", "POST", f"{BASE}/audit", bearer=token,
          body={**audit, "project": "prj_nope_99"})  # fmt: skip
    _call("audit_extra", "POST", f"{BASE}/audit", bearer=token, body={**audit, "rogue": 1})
    session_principal = {**audit, "principal": {"id": "ses_live_01", "kind": "agent_session"}}
    _call("audit_session_no_block", "POST", f"{BASE}/audit", bearer=token, body=session_principal)
    RESULTS["audit_counts"] = [before, _count("audit_entry")]

    # lookups
    _call("access_ok", "GET", f"{BASE}/projects/{BILLING}/agent-access", bearer=token)
    _call("access_unknown", "GET", f"{BASE}/projects/prj_nope_99/agent-access", bearer=token)
    _call("run_as_ok", "GET", f"{BASE}/automations/aut_run_ok/run-as", bearer=token)
    _call("run_as_agent", "GET", f"{BASE}/automations/aut_run_agent/run-as", bearer=token)
    _call("run_as_unknown", "GET", f"{BASE}/automations/aut_nope/run-as", bearer=token)
    for session in ("ses_live_01", "ses_revoked_01", "ses_ended_01", "ses_project_01"):
        _call(session, "GET", f"{BASE}/agent-sessions/{session}", bearer=token)
    _call("session_unknown", "GET", f"{BASE}/agent-sessions/ses_nope_01", bearer=token)
    _call("brain_ok", "GET", f"{BASE}/projects/{BILLING}/brain-spaces", bearer=token)
    _call("brain_unknown", "GET", f"{BASE}/projects/prj_nope_99/brain-spaces", bearer=token)
    _call("quotas_ok", "GET", f"{BASE}/projects/{BILLING}/quotas", bearer=token)
    _call("quotas_unknown", "GET", f"{BASE}/projects/prj_nope_99/quotas", bearer=token)
    _call("projects_ids", "GET", f"{BASE}/projects?ids={BILLING},prj_nope_99", bearer=token)
    _call("projects_nul", "GET", f"{BASE}/projects?ids={BILLING}%00", bearer=token)

    # hostile bodies on the write routes: never a 5xx
    _call("hostile_null", "POST", f"{BASE}/events", bearer=token, raw="null")
    _call("hostile_hints_number", "POST", f"{BASE}/events", bearer=token, raw='{"hints": 7}')
    _call("hostile_hint_null", "POST", f"{BASE}/events", bearer=token, raw='{"hints": [null]}')

    # the keys: the public part of the signing keys, and nothing private
    _call("jwks", "GET", f"{BASE}/jwks", bearer=token)


def keyless_world() -> None:
    """An ingest token and no signing keys."""
    _seed()
    token = os.environ["KROKER_INGEST_TOKEN"]
    _call("keyless_jwks", "GET", f"{BASE}/jwks", bearer=token)


def bare_world() -> None:
    """No ingest token and no signing keys configured."""
    _seed()
    _call("bare_short_token", "POST", f"{BASE}/events", bearer="x" * 32, body={"hints": [{}]})
    _call("bare_no_token", "POST", f"{BASE}/events", body={"hints": [{}]})
    _call("bare_jwks", "GET", f"{BASE}/jwks")
