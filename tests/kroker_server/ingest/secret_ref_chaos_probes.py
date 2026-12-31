"""027 T418 part 2 chaos: the child-interpreter probes behind test_secret_ref_chaos.py.

The lookups go through the real `sdlc.ingest.client.IngestClient`. Only its httpx transport is
replaced: `_Wire` sends each request the client makes to Django's test client, so the request meets
the server's real middleware and routing, and the answer comes back as the client would receive it.
Every request is recorded whole (method, raw path, status, content type, body) so a test can read
what crossed the wire.

`ref_world` runs after Django is set up (sign_in_probes' _setup) with KROKER_INGEST_TOKEN,
KROKER_SECRETS_KEY and the secrets login's DSN set by the test. It seeds two companies (ours, and
another one with the same ref strings and the same project ids), their people, projects, connections
and bindings through the real models, the secret_ref rows by raw SQL (the table is the contract's),
and a secret value in the encrypted store through the real backend. It then runs the lookups, the
refusals, and the auth cases.

Two kinds of request reach the server. Through `resolve_secret_ref`, the client checks the ref
locally, so only refs of the contract's shape cross the wire; a hostile ref there raises before any
request. The server's own refusals are tested through the client's `_get`, which sends a path as
given, so a hostile path can reach the server (this is the only private call the probe makes).

`bare_ref_world` runs with no ingest token configured on the server.
"""

from __future__ import annotations

import asyncio
import importlib
import os
import secrets
from typing import Any

import httpx
from sign_in_probes import (  # noqa: F401 - the runner calls _setup and _emit on this module
    RESULTS,
    _company,
    _emit,
    _models,
    _services,
    _setup,
)

from sdlc.ingest.client import IngestClient, IngestError  # the real client under test

BASE_URL = "http://localhost/ingest/v1"
OTHER = "other-co"
BILLING, SEARCH, THIRD = "prj_billing_01", "prj_search_01", "prj_third_01"
SECRET_COMPANY = "sk-live-SENTINEL-company-9d2e71"
SECRET_PROJECT = "sk-live-SENTINEL-project-4b08c3"
PLANTED = {
    "company/anthropic-key": SECRET_COMPANY,
    "project/prj_billing_01/anthropic-key": SECRET_PROJECT,
}

# (company, ref, kind, masked_credential, set_by, set_at)
SECRET_REFS = [
    (_company(), "company/anthropic-key", "api_key", "...9f4a", "usr_ann", "2026-12-10T11:20:00Z"),
    (
        _company(),
        "project/prj_billing_01/anthropic-key",
        "api_key",
        None,
        "usr_ann",
        "2026-12-10T11:21:00Z",
    ),  # fmt: skip
    (
        _company(),
        "project/prj_search_01/review-key",
        "coding_plan",
        "...c0de",
        "usr_owen",
        "2026-12-10T11:22:00Z",
    ),  # fmt: skip
    (_company(), "project/prj_gone/key", "api_key", None, "usr_owen", "2026-12-10T11:23:00Z"),
    (_company(), "company/other-key", "api_key", "...k3y9", "usr_ann", "2026-12-10T11:24:00Z"),
    (_company(), "company/no-binding", "cloud_iam_role", None, "usr_owen", "2026-12-10T11:25:00Z"),
    (OTHER, "company/anthropic-key", "api_key", "...0000", "usr_other", "2026-12-10T11:26:00Z"),
    (OTHER, "company/only-other", "api_key", "...zzzz", "usr_other", "2026-12-10T11:27:00Z"),
]

# the refs the client refuses before any request: traversal, encodings, NUL, shape
BAD_REFS = [
    "company/../x", "../company/x", "company/%2e%2e/x", "company%2Fx", "company/x\x00",
    "company/Anthropic", "project/prj_x", "project/prj_x/a/b", "company/x/", "", "company/",
    "company/anthropic-key\n", "company/\u00fcnicode", "project//key",
    "project/prj_billing_01/../x", None,
]  # fmt: skip

# the refs as the server receives them: encoded paths, traversal, NUL, case and shape tricks
RAW_REFS = {
    "raw_double_encoded": "company%252Fanthropic-key",
    "raw_traversal_events": "company%2F..%2Fevents",
    "raw_traversal_deep": "company%2F..%2F..%2Fevents",
    "raw_traversal_project": "project%2F..%2Fprj_billing_01%2Fanthropic-key",
    "raw_dot_dot": "%2E%2E%2Fsecrets",
    "raw_nul": "company%2Fanthropic-key%00",
    "raw_nul_alone": "%00",
    "raw_upper": "company%2FANTHROPIC-KEY",
    "raw_trailing_slash": "company%2Fanthropic-key%2F",
    "raw_trailing_space": "company%2Fanthropic-key%20",
    "raw_cyrillic_o": "company%2Fanthr%D0%BEpic-key",
    "raw_plus": "company+anthropic-key",
    "raw_encoded_question": "company%2Fanthropic-key%3F",
    "raw_extra_segment": "project%2Fprj_billing_01%2Fanthropic-key%2Fextra",
    "raw_long": "company%2F" + "a" * 2000,
    "raw_empty": "",
}


# --- the wire ------------------------------------------------------------------------------------


def _send(request: Any) -> tuple[int, str, bytes]:
    """One request through the server, on a thread of its own (Django's ORM is synchronous)."""
    from django.db import connection
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    client.raise_request_exception = False  # an unhandled error is the answer's 5xx
    headers = {}
    if request.headers.get("authorization"):
        headers["HTTP_AUTHORIZATION"] = request.headers["authorization"]
    try:
        response = client.generic(request.method, request.url.raw_path.decode("ascii"), **headers)
        return response.status_code, response.get("Content-Type", ""), response.content
    finally:
        connection.close()


class _Wire(httpx.AsyncBaseTransport):
    """The client's transport: every request it makes is answered by the server and recorded."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def handle_async_request(self, request: Any):
        status, content_type, content = await asyncio.to_thread(_send, request)
        text = content.decode("utf-8", errors="replace")
        self.calls.append({
            "method": request.method,
            "path": request.url.raw_path.decode("ascii"),
            "status": status,
            "content_type": content_type,
            "text": text,
        })  # fmt: skip
        return httpx.Response(
            status, headers={"content-type": content_type}, content=content, request=request
        )


async def _lookup(name: str, client: IngestClient, wire: _Wire, ref: Any, *, raw: bool = False):
    """One lookup as the client makes it, recorded with the requests it sent."""
    mark = len(wire.calls)
    try:
        if raw:
            answer = await client._get("lookups_resolveSecretRef", f"/secret-refs/{ref}")
        else:
            answer = await client.resolve_secret_ref(ref)
        outcome: dict[str, Any] = {"ok": answer}
    except IngestError as error:
        outcome = {
            "error": type(error).__name__,
            "status": error.status,
            "code": error.code,
            "message": str(error)[:200],
        }
    except Exception as error:  # the client's own check (a ValueError) or anything else
        outcome = {"raised": f"{type(error).__name__}: {str(error)[:200]}"}
    outcome["wire"] = wire.calls[mark:]
    RESULTS[name] = outcome
    return outcome


# --- the seeds -----------------------------------------------------------------------------------


def _scope(company: str, projects: tuple[str, ...] = ()):
    scoping = importlib.import_module("kroker_server.db.scoping")
    return scoping.Scope(company, frozenset(projects))


def _sql(statement: str, params: list[Any]) -> list[tuple[Any, ...]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, params)
        return list(cursor.fetchall()) if cursor.description else []


def _seed_companies() -> None:
    models = _models()
    projects = importlib.import_module("kroker_server.apps.projects.models")
    connections = importlib.import_module("kroker_server.apps.connections.models")
    ours, other = _company(), OTHER
    for company, name in ((ours, "Kroker Install"), (other, "Another Install")):
        scope = _scope(company, (BILLING, SEARCH, THIRD, "prj_gone"))
        models.Company.objects.create_in(scope, id=company, name=name, licence_ref=None)
    for person, company in (("usr_ann", ours), ("usr_owen", ours), ("usr_other", other)):
        scope = _scope(company)
        models.Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{company}-{person}",
            email=f"{person[4:]}@{company}.example.test", display_name=person,
        )  # fmt: skip
    for company in (ours, other):
        scope = _scope(company, (BILLING, SEARCH, THIRD))
        for project in (BILLING, SEARCH, THIRD):
            projects.Project.objects.create_in(scope, id=project, name=project)
    # ours: four connections, four bindings (conn_b and conn_c are the ones that shape the answers)
    scope = _scope(ours, (BILLING, SEARCH, THIRD))
    rows = [
        ("conn_a", "company/anthropic-key", "usr_ann"),
        ("conn_b", "project/prj_billing_01/anthropic-key", "usr_ann"),
        ("conn_c", "company/anthropic-key", "usr_owen"),
        ("conn_d", "company/other-key", "usr_ann"),
    ]
    for conn, ref, by in rows:
        connections.Connection.objects.create_in(
            scope, id=conn, kind="api_key", scopes=[], egress_host="api.example.test",
            secret_ref=ref, status="connected", connected_by=by,
        )  # fmt: skip
    bindings = [
        (BILLING, "conn_a", "r-a"),
        (SEARCH, "conn_b", "r-b"),
        (THIRD, "conn_b", "r-b-third"),
        (SEARCH, "conn_c", "r-c1"),
        (SEARCH, "conn_c", "r-c2"),
        (BILLING, "conn_d", "r-d"),
    ]
    for project, conn, resource in bindings:
        connections.Binding.objects.create_in(
            scope, project=project, connection=conn, resource=resource
        )
    # the other company: its own connection to the same ref strings, bound to its own projects
    scope = _scope(other, (BILLING, SEARCH, THIRD))
    connections.Connection.objects.create_in(
        scope, id="conn_o1", kind="api_key", scopes=[], egress_host="api.example.test",
        secret_ref="company/no-binding", status="connected", connected_by="usr_other",
    )  # fmt: skip
    connections.Connection.objects.create_in(
        scope, id="conn_o2", kind="api_key", scopes=[], egress_host="api.example.test",
        secret_ref="company/anthropic-key", status="connected", connected_by="usr_other",
    )  # fmt: skip
    connections.Binding.objects.create_in(
        scope, project=SEARCH, connection="conn_o1", resource="r-o1"
    )
    connections.Binding.objects.create_in(
        scope, project=THIRD, connection="conn_o2", resource="r-o2"
    )


def _seed_secret_refs() -> None:
    for company, ref, kind, masked, set_by, set_at in SECRET_REFS:
        _sql(
            "INSERT INTO secret_ref (company_id, ref, kind, masked_credential, set_by, set_at) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [company, ref, kind, masked, set_by, set_at],
        )


def _plant_secrets() -> None:
    """The values, in the encrypted store, through the real backend and its own login."""
    backend = importlib.import_module("sdlc.secrets.backend")
    pools = importlib.import_module("sdlc.storage.postgres").RolePools.from_env(
        roles=(backend.ROLE,)
    )
    store = backend.PostgresSecretsBackend(pools, backend.Keyring.from_env())
    for name, value in PLANTED.items():
        store.set(name, value, "usr_ann")


def _mint_pat(name: str, secret: str) -> None:
    """A live personal access token row, as the server keeps it (sha256 of the secret)."""
    import hashlib

    _sql(
        "INSERT INTO pat (company_id, id, person, token_hash, project_scope, decision_scope, "
        "expires_at, revoked_at, last_used_at, name, created_at) "
        "VALUES (%s, %s, %s, %s, %s, FALSE, now() + interval '30 days', NULL, NULL, %s, now())",
        [
            _company(),
            f"pat_{name}",
            "usr_ann",
            hashlib.sha256(secret.encode()).hexdigest(),
            [BILLING],
            name,
        ],  # fmt: skip
    )


# --- the worlds ----------------------------------------------------------------------------------


def ref_world() -> None:
    token = os.environ["KROKER_INGEST_TOKEN"]
    _step("seed_companies", _seed_companies)
    _step("seed_secret_refs", _seed_secret_refs)
    _step("plant_secrets", _plant_secrets)
    pat_secret = "kpat_" + secrets.token_urlsafe(32)
    _step("mint_pat", lambda: _mint_pat("ann_live", pat_secret))
    session = _step("open_session", lambda: _services()._open_session("usr_ann", "/").session_token)
    asyncio.run(_ref_steps(token, pat_secret, session))


def bare_ref_world() -> None:
    """No ingest token configured on the server: every caller is unauthenticated."""
    asyncio.run(_bare_steps())


def _step(name: str, call) -> Any:
    try:
        RESULTS[name] = call()
    except BaseException as error:  # a failing seed is a result; the rows that read it fail
        RESULTS[name] = {"raised": f"{type(error).__name__}: {str(error)[:300]}"}
    return RESULTS[name]


async def _ref_steps(token: str, pat_secret: str, session: Any) -> None:
    wire = _Wire()
    async with IngestClient(BASE_URL, token, attempts=1, transport=wire) as client:
        # the lookups, as the client makes them
        await _lookup("lookup_company_ok", client, wire, "company/anthropic-key")
        await _lookup(
            "lookup_project_billing", client, wire, "project/prj_billing_01/anthropic-key"
        )
        await _lookup("lookup_project_search", client, wire, "project/prj_search_01/review-key")
        await _lookup("lookup_project_gone", client, wire, "project/prj_gone/key")
        await _lookup("lookup_no_binding", client, wire, "company/no-binding")
        await _lookup("lookup_other_key", client, wire, "company/other-key")
        await _lookup("lookup_other_company_only", client, wire, "company/only-other")
        await _lookup("lookup_unknown", client, wire, "company/never-written")
        # the same refs with the encoded slash in lower case: the same resource
        await _lookup("lookup_lower_pct", client, wire, "company%2fanthropic-key", raw=True)
        # refs the client refuses before any request
        for index, ref in enumerate(BAD_REFS):
            await _lookup(f"bad_ref_{index:02d}", client, wire, ref)
        # refs the server receives as they are
        for name, ref in RAW_REFS.items():
            await _lookup(name, client, wire, ref, raw=True)

    # auth: the client's token is wrong, empty, a PAT, or a session; none is the ingest token
    for name, bearer in (
        ("auth_empty_token", ""),
        ("auth_wrong_token", token[:-1] + ("j" if token[-1] != "j" else "k")),
        ("auth_pat", pat_secret),
        ("auth_session", session),
    ):
        async with IngestClient(BASE_URL, bearer, attempts=1, transport=wire) as anon:
            await _lookup(name, anon, wire, "company/anthropic-key")
    try:
        IngestClient.from_env({"KROKER_INGEST_URL": BASE_URL})
        RESULTS["auth_from_env_no_token"] = {"ok": True}
    except Exception as error:
        RESULTS["auth_from_env_no_token"] = {"raised": f"{type(error).__name__}: {error}"}


async def _bare_steps() -> None:
    wire = _Wire()
    for name, bearer in (("bare_token", "x" * 32), ("bare_empty", "")):
        async with IngestClient(BASE_URL, bearer, attempts=1, transport=wire) as client:
            await _lookup(name, client, wire, "company/anthropic-key")
