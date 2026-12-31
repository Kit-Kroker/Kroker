"""027 T418: the child-interpreter probes behind test_ingest.py. Same seeded company as
projects_probes (people, projects, memberships), plus the lookup rows the endpoints read. Requests
go through Django's test client under /ingest/v1 with the bearer the row names. A probe fills
RESULTS; the kit prints it. `ingest_world` runs in order: the refusals, the event hints, the
heartbeats, the audit rows, then every lookup. The two refusal probes and the default-key probe
are separate children with their own environment."""

from __future__ import annotations

import importlib
import json
import os
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

from projects_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    BILLING,
    PEOPLE,
    PLAIN,
    RESULTS,
    _all,
    _client,
    _emit,
    _seed_world,
    _services,
    _setup,
    _view,
)
from sign_in_probes import _company

INGEST = "/ingest/v1"
TOKEN = os.environ.get("KROKER_INGEST_TOKEN")
OK_HINTS = [
    {"type": "run.started", "sequence": 9001, "project_id": BILLING, "run_id": "run_1"},
    {
        "type": "decision.opened",
        "sequence": 9002,
        "project_id": BILLING,
        "run_id": "run_1",
        "decision_id": "dec_1",
    },
    {
        "type": "card.proposed",
        "sequence": 9003,
        "project_id": BILLING,
        "run_id": "run_1",
        "thread_id": "cht_1",
        "card_id": "crd_1",
    },
    {
        "type": "message.posted",
        "sequence": 9004,
        "project_id": BILLING,
        "thread_id": "cht_1",
        "message_id": "msg_1",
    },
    {
        "type": "session.state_changed",
        "sequence": 9005,
        "project_id": BILLING,
        "session_id": "ses_live",
    },
    {
        "type": "decision.closed",
        "sequence": 9006,
        "project_id": BILLING,
        "run_id": "run_1",
        "decision_id": "dec_1",
    },
]


def _req(
    name: str,
    method: str,
    path: str,
    *,
    auth: str | None = TOKEN,
    body: Any = None,
    raw: str | None = None,
    query: dict | None = None,
    session: str | None = None,
) -> dict[str, Any]:
    """One request as a client sends it; the view of the answer, recorded under `name`."""
    client = _client(session)
    headers = {} if auth is None else {"HTTP_AUTHORIZATION": f"Bearer {auth}"}
    payload = raw if raw is not None else json.dumps(body if body is not None else {})
    if method == "GET":
        response = client.get(path, query or {}, **headers)
    else:
        response = client.post(path, data=payload, content_type="application/json", **headers)
    RESULTS[name] = _view(response)
    return RESULTS[name]


def _models(module: str, name: str):
    return getattr(importlib.import_module(f"kroker_server.apps.{module}.models"), name)


def _seed_lookups(now: datetime) -> None:
    scope = _all()
    _models("agent_access", "AgentAccessGrant").objects.create_in(
        scope, project=BILLING, agent_role="builder", tool="github", level="write"
    )
    _models("agent_access", "AgentAccessGrant").objects.create_in(
        scope, project=BILLING, agent_role="reviewer", tool="github", level="read"
    )
    automations = _models("automations", "Automation").objects
    for row_id, run_as, budget_owner in (
        ("aut_nightly", "usr_ann", None),
        ("aut_budgeted", "kroker", "usr_bob"),
        ("aut_orphan", "kroker", None),
    ):
        automations.create_in(
            scope,
            id=row_id,
            project=BILLING,
            name=row_id,
            trigger={"kind": "schedule"},
            action={"kind": "run"},
            run_as=run_as,
            budget_owner=budget_owner,
            mode="live",
            enabled=True,
        )
    sessions = _models("agent_access", "AgentConnection").objects
    for row_id, on_behalf_of, state, revoked_at in (
        ("ses_live", "usr_ann", "live", None),
        ("ses_dan", "usr_dan", "live", None),
        ("ses_owen", "usr_owen", "live", None),
        ("ses_proj", "prj_billing_01", "live", None),
        ("ses_revoked", "usr_ann", "revoked", now - timedelta(hours=1)),
        ("ses_ended", "usr_ann", "ended", None),
    ):
        sessions.create_in(
            scope,
            id=row_id,
            project=BILLING,
            client="claude-code",
            internal="agent-gw",
            role="builder",
            model_family="claude",
            family_verified=True,
            on_behalf_of=on_behalf_of,
            token_hash=f"hash-{row_id}",
            state=state,
            revoked_at=revoked_at,
        )
    spaces = _models("agent_access", "BrainSpaceSetting").objects
    spaces.create_in(
        scope,
        id="spc_how",
        project=BILLING,
        name="How-tos",
        protected=False,
        cap_mb=500,
        role_permissions={"builder": ["write"]},
    )
    spaces.create_in(
        scope,
        id="spc_decisions",
        project=BILLING,
        name="Decisions",
        protected=True,
        cap_mb=None,
        role_permissions={"builder": []},
    )
    _models("agent_access", "QuotaSetting").objects.create_in(
        scope, project=BILLING, scope="session", limit_value=100, value=12.5
    )
    hints = _models("events", "EventHint").objects
    hints.create_in(
        scope,
        project=BILLING,
        type="run.started",
        run_id="old25",
        ids=[],
        at=now - timedelta(hours=25),
    )
    hints.create_in(
        scope,
        project=BILLING,
        type="run.started",
        run_id="recent23",
        ids=[],
        at=now - timedelta(hours=23),
    )


# The secret refs the lookup reads (CR-P3-11). Rows go in by SQL: their writers are later tasks.
SECRET_REFS = {
    "anthropic": "company/anthropic-key",
    "deploy": "project/prj_billing_01/deploy-key",
    "spare": "project/prj_plain_01/spare",
    "unbound": "company/unbound-key",
    "gone": "project/prj_gone/key",
    "never": "company/never-set",
}


def _insert(statement: str, params: list[Any]) -> None:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, params)


def _seed_secret_refs(now: datetime) -> str | None:
    """Two connections name the Anthropic key, one names the deploy key; bindings tie them to
    projects. Billing is bound twice to the Anthropic key, so it must appear once. Returns why
    the seed failed (the table is a later migration's), or None: the world goes on either way."""
    try:
        _write_secret_refs(now)
    except Exception as exc:  # recorded for the rows, not raised: the other rows still run
        return f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
    return None


def _write_secret_refs(now: datetime) -> None:
    company = _company()
    connections = (
        ("conn_anthropic", ["messages"], "company/anthropic-key", "usr_olga"),
        ("conn_anthropic_plain", ["messages"], "company/anthropic-key", "usr_olga"),
        ("conn_deploy", ["s3:PutObject"], "project/prj_billing_01/deploy-key", "usr_ann"),
    )
    for row_id, scopes, ref, by in connections:
        _insert(
            "INSERT INTO connection (company_id, id, kind, scopes, egress_host, secret_ref,"
            " status, connected_by) VALUES (%s, %s, 'api', %s, 'example.invalid', %s,"
            " 'connected', %s)",
            [company, row_id, scopes, ref, by],
        )
    bindings = (
        (BILLING, "conn_anthropic", "repo:billing"),
        (BILLING, "conn_anthropic", "repo:billing-2"),
        (PLAIN, "conn_anthropic_plain", "repo:plain"),
        (BILLING, "conn_deploy", "bucket:deploy"),
    )
    for project, connection, resource in bindings:
        _insert(
            "INSERT INTO binding (company_id, project, connection, resource)"
            " VALUES (%s, %s, %s, %s)",
            [company, project, connection, resource],
        )
    refs = (
        (SECRET_REFS["anthropic"], "api_key", "...9f4a", "usr_olga", 48),
        (SECRET_REFS["deploy"], "cloud_iam_role", None, "usr_ann", 24),
        (SECRET_REFS["spare"], "api_key", None, "usr_owen", 3),
        (SECRET_REFS["unbound"], "coding_plan", None, "usr_owen", 0),
        (SECRET_REFS["gone"], "api_key", None, "usr_owen", 0),
    )
    for ref, kind, masked, by, hours_ago in refs:
        _insert(
            "INSERT INTO secret_ref (company_id, ref, kind, masked_credential, set_by, set_at)"
            " VALUES (%s, %s, %s, %s, %s, %s)",
            [company, ref, kind, masked, by, now - timedelta(hours=hours_ago)],
        )


def _stored_hints() -> list[dict[str, Any]]:
    rows = _models("events", "EventHint").objects.scoped(_all())
    return list(rows.order_by("seq").values("seq", "type", "run_id", "ids", "at", "project"))


def _stored_heartbeats() -> list[dict[str, Any]]:
    rows = _models("ingest", "DataPlaneHeartbeat").objects.scoped(_all())
    return list(rows.order_by("at").values("at", "version", "health"))


def _stored_audit() -> list[dict[str, Any]]:
    rows = _models("audit", "AuditEntry").objects.scoped(_all())
    return list(
        rows.order_by("id").values(
            "id",
            "principal",
            "principal_kind",
            "agent_role",
            "on_behalf_of",
            "channel",
            "action",
            "object",
            "project",
            "at",
            "policy_diff",
        )
    )


def ingest_world() -> None:
    _seed_world()
    now = datetime.now(UTC)
    RESULTS["now"] = now.isoformat()
    _seed_lookups(now)
    RESULTS["secret_seed"] = _seed_secret_refs(now)
    tok = {person: _services()._open_session(person, "/").session_token for person in PEOPLE}
    events, heartbeat, audit = f"{INGEST}/events", f"{INGEST}/heartbeat", f"{INGEST}/audit"

    # refusals: no bearer, a wrong one, a session cookie alone, and a body nobody parses
    _req("a_no_header", "POST", events, auth=None, body={"hints": OK_HINTS})
    _req("a_wrong", "POST", events, auth="wrong-token-value-0000", body={"hints": OK_HINTS})
    _req("a_session", "POST", events, auth=None, session=tok["usr_ann"], body={"hints": OK_HINTS})
    _req("a_malformed", "POST", events, auth=None, raw="{not json")
    _req("a_jwks", "GET", f"{INGEST}/jwks", auth=None)
    _req("a_projects", "GET", f"{INGEST}/projects", auth=None, query={"ids": BILLING})

    # event hints
    _req("e_ok", "POST", events, body={"hints": OK_HINTS})
    RESULTS["hints_after_ok"] = _stored_hints()
    before = len(_stored_hints())
    _req(
        "e_unknown_project",
        "POST",
        events,
        body={
            "hints": [
                {"type": "run.started", "sequence": 1, "project_id": "prj_nope_01", "run_id": "r"}
            ]
        },
    )
    _req(
        "e_invalid_batch",
        "POST",
        events,
        body={
            "hints": [
                {"type": "run.started", "sequence": 2, "project_id": BILLING, "run_id": "batch_ok"},
                {"type": "decision.opened", "sequence": 3, "project_id": BILLING, "run_id": "r"},
            ]
        },
    )
    RESULTS["hints_after_refused"] = {"before": before, "after": len(_stored_hints())}
    _req("e_empty", "POST", events, body={"hints": []})
    _req(
        "e_extra_field",
        "POST",
        events,
        body={
            "hints": [
                {
                    "type": "run.started",
                    "sequence": 4,
                    "project_id": BILLING,
                    "run_id": "r",
                    "content": "customer text",
                }
            ]
        },
    )
    _req(
        "e_second",
        "POST",
        events,
        body={
            "hints": [
                {"type": "run.started", "sequence": 9010, "project_id": BILLING, "run_id": "run_2"}
            ]
        },
    )
    RESULTS["hints_after_second"] = _stored_hints()

    # heartbeats
    _req(
        "hb_ok",
        "POST",
        heartbeat,
        body={
            "at": (now - timedelta(seconds=30)).isoformat(),
            "version": "9.9.9-dp",
            "status": "healthy",
            "health": {"queue": 3},
        },
    )
    _req(
        "hb_future",
        "POST",
        heartbeat,
        body={
            "at": (now + timedelta(days=1)).isoformat(),
            "version": "9.9.8-dp",
            "status": "degraded",
            "health": {},
        },
    )
    dup = (now - timedelta(seconds=120)).isoformat()
    _req(
        "hb_dup_1",
        "POST",
        heartbeat,
        body={"at": dup, "version": "1.0.0-dup", "status": "healthy", "health": {}},
    )
    _req(
        "hb_dup_2",
        "POST",
        heartbeat,
        body={"at": dup, "version": "1.0.0-dup", "status": "healthy", "health": {}},
    )
    _req(
        "hb_nul_version",
        "POST",
        heartbeat,
        body={"at": now.isoformat(), "version": "9.\u0000", "status": "healthy", "health": {}},
    )
    _req(
        "hb_nul_health",
        "POST",
        heartbeat,
        body={
            "at": now.isoformat(),
            "version": "9.1",
            "status": "healthy",
            "health": {"note": "a\u0000b"},
        },
    )
    RESULTS["hb_rows"] = _stored_heartbeats()

    # audit rows
    _req(
        "au_person",
        "POST",
        audit,
        body={
            "principal": {"id": "usr_ann", "kind": "person"},
            "channel": "browser",
            "action": "project.update",
            "object": BILLING,
            "project": BILLING,
            "at": (now - timedelta(seconds=60)).isoformat(),
            "policy_diff": {"before": {"a": 1}, "after": {"a": 2}},
        },
    )
    for step, diff in (("created", {"before": None, "after": {"a": None}}),
                       ("removed", {"before": {"a": 1}, "after": None})):  # fmt: skip
        body = {"principal": {"id": "usr_ann", "kind": "person"}, "channel": "browser",
                "action": f"space.{step}", "object": BILLING, "project": BILLING,
                "at": now.isoformat(), "policy_diff": diff}  # fmt: skip
        _req(f"au_{step}", "POST", audit, body=body)
    RESULTS["au_diffs"] = dict(
        _models("audit", "AuditEntry").objects.scoped(_all())
        .filter(action__startswith="space.").values_list("action", "policy_diff")
    )  # fmt: skip
    _req(
        "au_session",
        "POST",
        audit,
        body={
            "principal": {
                "id": "ses_live",
                "kind": "agent_session",
                "agent_session": {
                    "role": "builder",
                    "on_behalf_of": {"type": "person", "id": "usr_ann"},
                },
            },
            "channel": "gateway",
            "action": "brain.write",
            "object": "spc_how",
            "project": BILLING,
            "at": (now - timedelta(seconds=30)).isoformat(),
        },
    )
    _req(
        "au_no_session_block",
        "POST",
        audit,
        body={
            "principal": {"id": "ses_live", "kind": "agent_session"},
            "channel": "gateway",
            "action": "brain.write",
            "object": "spc_how",
            "project": BILLING,
            "at": now.isoformat(),
        },
    )
    _req(
        "au_unknown_project",
        "POST",
        audit,
        body={
            "principal": {"id": "usr_ann", "kind": "person"},
            "channel": "browser",
            "action": "project.update",
            "object": "prj_nope_01",
            "project": "prj_nope_01",
            "at": now.isoformat(),
        },
    )
    _req(
        "au_extra",
        "POST",
        audit,
        body={
            "principal": {"id": "usr_ann", "kind": "person"},
            "channel": "browser",
            "action": "project.update",
            "object": BILLING,
            "project": BILLING,
            "at": now.isoformat(),
            "text": "customer content",
        },
    )
    RESULTS["au_rows"] = _stored_audit()

    # lookups
    _req("agent_access", "GET", f"{INGEST}/projects/{BILLING}/agent-access")
    _req("agent_access_404", "GET", f"{INGEST}/projects/prj_nope_01/agent-access")
    _req("runas_user", "GET", f"{INGEST}/automations/aut_nightly/run-as")
    _req("runas_budgeted", "GET", f"{INGEST}/automations/aut_budgeted/run-as")
    _req("runas_orphan", "GET", f"{INGEST}/automations/aut_orphan/run-as")
    _req("runas_unknown", "GET", f"{INGEST}/automations/aut_nope/run-as")
    for name in ("live", "dan", "owen", "proj", "revoked", "ended"):
        _req(f"session_{name}", "GET", f"{INGEST}/agent-sessions/ses_{name}")
    _req("session_unknown", "GET", f"{INGEST}/agent-sessions/ses_nope")
    for name, ref in SECRET_REFS.items():
        _req(f"secret_{name}", "GET", f"{INGEST}/secret-refs/{quote(ref, safe='')}")
    _req("brain_spaces", "GET", f"{INGEST}/projects/{BILLING}/brain-spaces")
    _req("brain_spaces_404", "GET", f"{INGEST}/projects/prj_nope_01/brain-spaces")
    _req("quotas", "GET", f"{INGEST}/projects/{BILLING}/quotas")
    _req("quotas_404", "GET", f"{INGEST}/projects/prj_nope_01/quotas")
    _req("jwks", "GET", f"{INGEST}/jwks")
    _req("jwks_again", "GET", f"{INGEST}/jwks")
    _req(
        "projects_ids", "GET", f"{INGEST}/projects", query={"ids": f"{BILLING},prj_nope_01,{PLAIN}"}
    )
    _req("projects_no_ids", "GET", f"{INGEST}/projects")

    # hostile input: never a 500
    _req("h_bad_json", "POST", events, raw="{not json")
    _req("h_list_body", "POST", events, raw="[1, 2]")
    _req("h_wrong_type", "POST", events, body={"hints": "nope"})
    _req(
        "h_long_id",
        "POST",
        events,
        body={
            "hints": [
                {
                    "type": "run.started",
                    "sequence": 5,
                    "project_id": "prj_" + "x" * 5000,
                    "run_id": "r",
                }
            ]
        },
    )


def ingest_refusals() -> None:
    """Under a token that is unset or too short the service refuses every request."""
    presented = os.environ.get("KROKER_INGEST_TOKEN", "anything-at-all-123")
    _req("r_post", "POST", f"{INGEST}/events", auth=presented, body={"hints": OK_HINTS})
    _req("r_get", "GET", f"{INGEST}/jwks", auth=presented)


def ingest_jwks_default() -> None:
    """With no signing key file configured, one key is generated and kept for the process."""
    _req("jwks", "GET", f"{INGEST}/jwks")
    _req("jwks_again", "GET", f"{INGEST}/jwks")
