"""027 T409 (be4): child-interpreter probes behind test_audit_log_chaos.py.

Three worlds, one company each, so one control store serves all three without their rows meeting:

- `listing_world` (company from KROKER_COMPANY_ID): projects, people, memberships, entries of every
  principal kind, a ghost principal with no person row, and a rival company's entries. Every read is
  over HTTP through Django's test client. Role changes, a removed membership and a revoked session
  come last, so each mid-walk row meets the change on its next request.
- `writer_world` (its own company): the one writer, record(), its transaction rules, the append-only
  refusals (ORM and database), and the company-wide scope.
- `paging_world` (its own company): entries that share one `at`, and an entry written mid-walk.

Each step records what it saw in RESULTS; a step that cannot run (a missing module, a missing name)
records {"raised": ...} for that step alone. Counts and stored columns are read with raw SQL, so the
oracle never depends on the scope under test. The probes connect as the store's superuser: the
database's own grants do not hide an ORM gap, so a refusal the tests read is the scoping layer's.
The kit calls the world, then `_emit()`.
"""

from __future__ import annotations

import importlib
import json
import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from sign_in_probes import RESULTS, _emit, _setup  # noqa: F401 - the kit's names

LIST = "/api/v1/audit"
SESSION = "kroker_session"
CSRF = "HTTP_X_CSRF_TOKEN"
BILLING, MOBILE, EMPTY = "prj_billing_01", "prj_mobile_01", "prj_empty_01"
PROJECTS = {BILLING: ("Billing", "#4C6FFF"), MOBILE: ("Mobile", None), EMPTY: ("Empty", None)}
ALL_PROJECTS = (BILLING, MOBILE, EMPTY, "")  # "" is the company-wide membership's project
T0 = datetime(2026, 11, 30, 3, 0, tzinfo=UTC)

PEOPLE = {
    "usr_owner": "Owen",  # the company Owner
    "usr_olga": "Olga",  # Owner of Billing
    "usr_tl_b": "Lee",  # tech lead of Billing
    "usr_tess": "Tess",  # tech lead of Mobile
    "usr_dev": "Devon",  # developer of Billing
    "usr_viewer": "Vic",  # viewer of Billing
    "usr_multi": "Mo",  # Owner of Billing, developer of Mobile
    "usr_nobody": "Nia",  # no membership at all
}
MEMBERSHIPS = [
    ("mbr_owen", "usr_owner", "", "owner"),
    ("mbr_olga", "usr_olga", BILLING, "owner"),
    ("mbr_lee", "usr_tl_b", BILLING, "tech_lead"),
    ("mbr_tess", "usr_tess", MOBILE, "tech_lead"),
    ("mbr_dev", "usr_dev", BILLING, "developer"),
    ("mbr_vic", "usr_viewer", BILLING, "viewer"),
    ("mbr_mo_b", "usr_multi", BILLING, "owner"),
    ("mbr_mo_m", "usr_multi", MOBILE, "developer"),
]
# the listing's entries as the owner sees them, and as each project's members do
BILLING_SET = ["research", "olga_decider", "dev_chat", "dev_chat_2", "ghost"]
MOBILE_SET = ["tess_start", "kroker_proposal", "gateway_session"]
OWNER_SET = [
    "boot", "olga_revoke", "research", "olga_decider", "dev_chat", "tess_start",
    "kroker_proposal", "kroker_note", "gateway_session", "dev_chat_2", "ghost",
]  # fmt: skip


def _at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def _company() -> str:
    return os.environ.get("KROKER_COMPANY_ID") or "company"


def _mod(name: str) -> Any:
    return importlib.import_module(name)


def _audit_models() -> Any:
    return _mod("kroker_server.apps.audit.models")


def _identity_models() -> Any:
    return _mod("kroker_server.apps.identity.models")


def _projects() -> Any:
    return _mod("kroker_server.apps.projects.models")


def _guard() -> Any:
    return _mod("kroker_server.http.guard")


def _services() -> Any:
    return _mod("kroker_server.apps.identity.services")


def _audit() -> Any:
    return _mod("kroker_server.apps.audit.services")


def _scoping() -> Any:
    return _mod("kroker_server.db.scoping")


def _scope(projects: tuple[str, ...] = (), company: str | None = None) -> Any:
    return _scoping().Scope(company or _company(), frozenset(projects))


def _outcome(call: Callable[[], Any]) -> dict[str, Any]:
    """What a call did: {"returned": value}, or {"raised": <error name>, "message": ...}."""
    try:
        return {"returned": call()}
    except Exception as error:  # a refusal is a result here, whatever its type
        return {"raised": type(error).__name__, "message": str(error)[:200]}


def _sql(statement: str, params: list[Any]) -> list[tuple[Any, ...]]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(statement, params)
        return list(cursor.fetchall()) if cursor.description else []


def _count(company: str) -> int:
    return int(_sql("SELECT count(*) FROM audit_entry WHERE company_id = %s", [company])[0][0])


def _stored(company: str, row_id: int | None) -> dict[str, Any] | None:
    """The stored columns of one entry, read with raw SQL (the oracle, not the scope)."""
    if row_id is None:
        return None
    found = _sql(
        "SELECT principal, principal_kind, agent_role, on_behalf_of, channel, action, object, "
        "project, policy_diff FROM audit_entry WHERE company_id = %s AND id = %s",
        [company, row_id],
    )  # fmt: skip
    if not found:
        return None
    keys = (
        "principal", "principal_kind", "agent_role", "on_behalf_of", "channel", "action",
        "object", "project", "policy_diff",
    )  # fmt: skip
    return dict(zip(keys, found[0], strict=True))


def _client(token: str | None = None) -> Any:
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    if token is not None:
        client.cookies[SESSION] = token
    return client


def _view(response: Any) -> dict[str, Any]:
    text = response.content.decode("utf-8", errors="replace")
    try:
        body: Any = json.loads(text)
    except ValueError:
        body = None
    return {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "text": text[:4000],
        "json": body,
    }


def _path(query: str = "") -> str:
    return f"{LIST}?{query}" if query else LIST


def _query(**params: Any) -> str:
    return urlencode(params, doseq=True)


def _get(name: str, token: str | None, query: str = "", **headers: str) -> dict[str, Any]:
    view = _view(_client(token).get(_path(query), **headers))
    RESULTS[name] = view
    return view


def _cursor_of(view: dict[str, Any] | None) -> str | None:
    body = view.get("json") if view else None
    return body.get("next_cursor") if isinstance(body, dict) else None


def _ids(view: dict[str, Any]) -> list[Any]:
    body = view.get("json")
    items = body.get("items", []) if isinstance(body, dict) else []
    return [item.get("id") for item in items if isinstance(item, dict)]


def _open(person: str) -> Any:
    return _services()._open_session(person, "/")


def _entry(
    scope: Any,
    principal: str,
    kind: str,
    channel: str,
    action: str,
    obj: str,
    project: str | None,
    minute: int,
    **extra: Any,
) -> int:
    made = _audit_models().AuditEntry.objects.create_in(
        scope,
        principal=principal,
        principal_kind=kind,
        agent_role=extra.get("agent_role"),
        on_behalf_of=extra.get("on_behalf_of"),
        channel=channel,
        action=action,
        object=obj,
        project=project,
        at=_at(minute),
        policy_diff=extra.get("policy_diff"),
    )
    return made.id


def _seed_projects(scope: Any) -> None:
    for project, (name, colour) in PROJECTS.items():
        _projects().Project.objects.create_in(scope, id=project, name=name, colour=colour)


def _seed_rival_project(rival: Any) -> None:
    """The rival company's own Billing project: an entry's project must exist in its company."""
    name, colour = PROJECTS[BILLING]
    _projects().Project.objects.create_in(rival, id=BILLING, name=name, colour=colour)


def _seed_people(scope: Any) -> None:
    models = _identity_models()
    for person, name in PEOPLE.items():
        models.Person.objects.create_in(
            scope,
            id=person,
            oidc_subject=f"sub-{person}",
            email=f"{person}@example.test",
            display_name=name,
        )
    for row_id, person, project, role in MEMBERSHIPS:
        models.Membership.objects.create_in(
            scope, id=row_id, person=person, project=project, role=role
        )


# --- the listing: one company, every principal kind, over real HTTP ----------------------------


def _seed_listing(scope: Any, rival: Any) -> dict[str, int]:
    _seed_projects(scope)
    _seed_people(scope)
    gate = {"gate.plan": "tech_lead"}
    ids: dict[str, int] = {}
    ids["boot"] = _entry(scope, "usr_owner", "person", "browser",
        "company.bootstrap_owner", "company", None, 0)  # fmt: skip
    ids["olga_revoke"] = _entry(scope, "usr_olga", "person", "browser",
        "pat.revoke", "pat_7f3a9c", None, 10)  # fmt: skip
    ids["research"] = _entry(scope, "ses_research_01", "agent_session", "token",
        "member.role.change", "mbr_tess", BILLING, 20,
        agent_role="researcher", on_behalf_of="usr_olga")  # fmt: skip
    ids["olga_decider"] = _entry(scope, "usr_olga", "person", "browser",
        "deciders.update", BILLING, BILLING, 30,
        policy_diff={"before": gate, "after": {"gate.plan": "product_owner"}})  # fmt: skip
    ids["dev_chat"] = _entry(scope, "usr_dev", "person", "browser",
        "chat.post", "cht_1", BILLING, 40)  # fmt: skip
    ids["tess_start"] = _entry(scope, "usr_tess", "person", "browser",
        "work.start", "wrk_1", MOBILE, 50)  # fmt: skip
    ids["kroker_proposal"] = _entry(scope, "kroker", "kroker", "automation",
        "proposal.apply", "prp_1", MOBILE, 60)  # fmt: skip
    ids["kroker_note"] = _entry(scope, "kroker", "kroker", "automation",
        "company.update", "company", None, 70)  # fmt: skip
    ids["gateway_session"] = _entry(scope, "ses_gw_01", "agent_session", "gateway",
        "work.start", "wrk_2", MOBILE, 80,
        agent_role="builder", on_behalf_of=MOBILE)  # fmt: skip
    # the same minute as the gateway row: the order between the two is the tie-break's
    ids["dev_chat_2"] = _entry(scope, "usr_dev", "person", "browser",
        "chat.post", "cht_2", BILLING, 80)  # fmt: skip
    # a principal with no person row: its display name is absent, never null
    ids["ghost"] = _entry(scope, "usr_ghost", "person", "browser",
        "task.start", "tsk_1", BILLING, 90)  # fmt: skip
    # the rival company: the same principal id and project id, another company
    ids["rival_owner"] = _entry(rival, "usr_owner", "person", "browser",
        "deciders.update", BILLING, BILLING, 75)  # fmt: skip
    ids["rival_kroker"] = _entry(rival, "kroker", "kroker", "automation",
        "company.update", "company", None, 76)  # fmt: skip
    return ids


def _listing_requests(tokens: dict[str, str]) -> None:
    lee, owner = tokens["usr_tl_b"], tokens["usr_owner"]

    # who is asking: nothing, bad parameters, bad encodings, a session as a bearer or a query
    _get("anon_plain", None)
    _get("anon_bad_params", None, "limit=abc&from=garbage&cursor=%25%25%25&project=billing")
    _get("anon_bad_utf8", None, "project=%FF%FE&principal=%C3%28")
    _get("anon_huge", None, "project=" + "a" * 60000)
    _get("anon_session_as_bearer", None, HTTP_AUTHORIZATION=f"Bearer {tokens['usr_olga']}")
    _get("anon_session_in_query", None, _query(session=tokens["usr_olga"]))
    _get("anon_empty_cookie", "")
    RESULTS["anon_post"] = _view(_client(None).post(LIST))
    RESULTS["anon_delete"] = _view(_client(None).delete(LIST))

    # hostile values from a signed-in caller: never 500, never another project's rows
    _get("hostile_project_nul", lee, "project=prj_billing_01%00")
    _get("hostile_project_wildcard", lee, "project=prj_%25")
    _get("hostile_project_bare_prefix", lee, "project=prj_")
    _get("hostile_project_lookalike", lee, "project=prj_bi%D1%96lling_01")
    _get("hostile_project_long", lee, "project=prj_" + "x" * 50000)
    _get("dup_project_billing_then_mobile", lee, _query(project=[BILLING, MOBILE]))
    _get("dup_project_mobile_then_billing", lee, _query(project=[MOBILE, BILLING]))
    _get("dup_principal", lee, _query(principal=["usr_dev", "usr_olga"]))
    _get("dup_limit", owner, "limit=1&limit=500")
    _get("action_underscore", owner, "action=deciders_update")
    _get("action_percent", owner, "action=%25")
    _get("action_case", owner, "action=DECIDERS.UPDATE")
    _get("action_nul", owner, "action=%00")
    _get("principal_percent_dev", lee, "principal=%25")
    _get("principal_percent_owner", owner, "principal=%25")
    _get("from_year_9999", owner, "from=9999-12-31T23:59:59Z")
    _get("from_year_0", owner, "from=0000-01-01T00:00:00Z")
    _get("from_leap_second", owner, "from=2026-12-31T23:59:60Z")
    _get("from_epoch", owner, "from=1764471600")
    _get("from_array", owner, _query(**{"from": ["2026-11-30T00:00:00Z", "2026-12-31T00:00:00Z"]}))
    _get("from_no_zone", owner, "from=2026-11-30T00:00:00")
    _get("to_before_from", owner, "from=2026-12-01T00:00:00Z&to=2026-11-01T00:00:00Z")
    _get("limit_huge", owner, "limit=99999999999999999999999")
    _get("limit_negative_zero", owner, "limit=-0")
    _get("limit_exponent", owner, "limit=1e3")
    _get("limit_nul", owner, "limit=%00")
    _get("limit_fraction", owner, "limit=1.5")
    _get("cursor_garbage", owner, "cursor=%21%21%21%21")
    _get("cursor_nul", owner, "cursor=%00")
    _get("cursor_long", owner, "cursor=" + "A" * 10000)
    # a cursor from another project's listing, replayed by a developer of Billing
    mobile = _get("mobile_page", owner, _query(project=MOBILE, limit=1))
    _get("lee_uses_mobile_cursor", lee, _query(cursor=_cursor_of(mobile) or "none"))


def _listing_visibility(tokens: dict[str, str]) -> None:
    owner, lee = tokens["usr_owner"], tokens["usr_tl_b"]
    developer = tokens["usr_dev"]
    _get("owner_full", owner, "limit=200")
    _get("lee_full", lee, "limit=200")
    # a developer is no role that may list: every request of theirs is refused
    _get("dev_full", developer, "limit=200")
    _get("olga_full", tokens["usr_olga"], "limit=200")
    _get("tess_full", tokens["usr_tess"], "limit=200")
    _get("tess_billing", tokens["usr_tess"], _query(project=BILLING, limit=200))
    _get("viewer_full", tokens["usr_viewer"], "limit=200")
    _get("lee_forbidden_project", lee, _query(project=MOBILE))
    _get("lee_missing_project", lee, _query(project="prj_nope_99"))
    _get("lee_combined_leak", lee, _query(project=BILLING, principal="usr_tess"))
    _get("owner_principal_wildcard", owner, "principal=%25&limit=200")
    _get("owner_action_exact", owner, _query(action="deciders.update", limit=200))


def _listing_shapes(tokens: dict[str, str]) -> None:
    owner = tokens["usr_owner"]
    _get("shape_agent", owner, _query(principal="ses_research_01"))
    _get("shape_kroker", owner, _query(principal="kroker"))
    _get("shape_mobile", owner, _query(project=MOBILE))
    _get("shape_ghost", owner, _query(principal="usr_ghost"))


def _record_page(name: str, token: str, cursor: str | None) -> None:
    """The next page of a walk, with the cursor the previous page returned."""
    if cursor is None:
        RESULTS[name] = {"status": None, "note": "the first page had no next_cursor"}
        return
    _get(name, token, _query(cursor=cursor, limit=1))


def _listing_mutations(scope: Any, tokens: dict[str, str]) -> None:
    """Role changes, a removed membership and a revoked session, each seen on the next request."""
    models = _identity_models()
    members = models.Membership.objects
    olga, lee, nobody = tokens["usr_olga"], tokens["usr_tl_b"], tokens["usr_nobody"]

    first = _get("walk_olga_page1", olga, _query(limit=1))
    members.scoped(scope).filter(id="mbr_olga").update(role="developer")
    _record_page("walk_olga_page2_after_demotion", olga, _cursor_of(first))
    members.scoped(scope).filter(id="mbr_olga").update(role="owner")

    lee_first = _get("walk_lee_page1", lee, _query(limit=1))
    members.scoped(scope).filter(id="mbr_lee").update(role="viewer")
    _record_page("walk_lee_page2_after_role_change", lee, _cursor_of(lee_first))
    members.scoped(scope).filter(id="mbr_lee").update(role="tech_lead")

    # a session revoked between two pages of one walk
    revoked = _open("usr_olga").session_token
    walk = _get("walk_revoked_page1", revoked, _query(limit=1))
    models.SignInSession.objects.scoped(scope).filter(
        token_hash=_services()._hash(revoked)
    ).update(revoked_at=_at(0))  # fmt: skip
    _record_page("walk_revoked_page2", revoked, _cursor_of(walk))

    # no membership: refused; made the company's Owner: the next request sees the company
    _get("nobody_before_promotion", nobody, "limit=200")
    members.create_in(scope, id="mbr_nia_owner", person="usr_nobody", project="", role="owner")
    _get("nobody_after_promotion", nobody, "limit=200")

    # an Owner whose company membership is removed: the next request is refused, not answered
    models.Person.objects.create_in(
        scope,
        id="usr_temp",
        oidc_subject="sub-usr_temp",
        email="temp@example.test",
        display_name="Tim",
    )  # fmt: skip
    members.create_in(scope, id="mbr_temp", person="usr_temp", project="", role="owner")
    temp = _open("usr_temp").session_token
    _get("temp_owner_before_removal", temp, "limit=200")
    members.scoped(scope).filter(id="mbr_temp").delete()
    _get("temp_owner_after_removal", temp, "limit=200")


def listing_world() -> None:
    scope = _scope(ALL_PROJECTS)
    rival = _scope((BILLING,), company="rival")
    RESULTS["expected"] = {"billing": BILLING_SET, "mobile": MOBILE_SET, "owner": OWNER_SET}
    seeded = _outcome(lambda: (_seed_rival_project(rival), _seed_listing(scope, rival))[1])
    RESULTS["seed"] = seeded
    if "returned" not in seeded:
        return
    ids = seeded["returned"]
    RESULTS["ids"] = ids
    RESULTS["rival_ids"] = [ids["rival_owner"], ids["rival_kroker"]]
    signed = {person: _open(person) for person in PEOPLE}
    tokens = {person: value.session_token for person, value in signed.items()}
    RESULTS["secret_values"] = {
        "session_tokens": sorted(tokens.values()),
        "csrf_tokens": sorted(value.csrf_token for value in signed.values()),
    }
    _listing_requests(tokens)
    _listing_visibility(tokens)
    _listing_shapes(tokens)
    before = _get("post_owner_before", tokens["usr_owner"], "limit=200")
    RESULTS["post_without_csrf"] = _view(
        _client(tokens["usr_owner"]).post(LIST)
    )  # fmt: skip
    after = _get("post_owner_after", tokens["usr_owner"], "limit=200")
    RESULTS["post_rows_around"] = [_ids(before), _ids(after)]
    _listing_mutations(scope, tokens)


# --- the writer: record(), the transactions, the append-only rules, the scope ------------------


def _refused(name: str, company: str, call: Callable[[], Any]) -> None:
    """What `call` did, how many entries it left the company with, and the row it stored, if any.

    Inside a caller's transaction the call gets its own savepoint: a refused write marks the
    transaction for rollback (Django does this for any error inside save), and the next query
    would fail for a reason that is not the call's.
    """
    from django.db import connection, transaction

    before = _count(company)
    if connection.in_atomic_block:
        with transaction.atomic():
            outcome = _outcome(call)
    else:
        outcome = _outcome(call)
    RESULTS[name] = {**outcome, "written": _count(company) - before}
    if "returned" in outcome:
        RESULTS[f"{name}_row"] = _stored(company, outcome["returned"])


def writer_world() -> None:
    from django.db import connection, transaction

    company = _company()
    scope = _scope(ALL_PROJECTS)
    rival = _scope((BILLING,), company="writer-rival")
    _seed_projects(scope)
    _seed_rival_project(rival)
    model = _audit_models().AuditEntry
    # one entry of each project, so a scope has something to read and something to leave out
    RESULTS["seed_projects_rows"] = _outcome(lambda: [
        _entry(scope, "usr_w1", "person", "browser", "chat.post", "cht_b", BILLING, 10),
        _entry(scope, "usr_w1", "person", "browser", "chat.post", "cht_m", MOBILE, 11),
    ])  # fmt: skip

    def record(kind: str, who: str, **fields: Any) -> Callable[[], Any]:
        return lambda: _audit().record(_guard().Principal(kind, who), **fields)

    # outside a transaction: a refusal, and nothing written
    _refused(
        "w_outside_transaction",
        company,
        record("person", "usr_w1", channel="browser", action="x.y", object="o"),
    )

    # inside a transaction: committed with the block; after the block it is outside again
    def block_first() -> int:
        with transaction.atomic():
            return _audit().record(
                _guard().Principal("person", "usr_w1"),
                channel="browser",
                action="in.block",
                object="o",
            )

    before = _count(company)
    first = _outcome(block_first)
    second = _outcome(
        record("person", "usr_w1", channel="browser", action="after.block", object="o")
    )
    RESULTS["w_block_then_again"] = {
        "first": first,
        "second": second,
        "written": _count(company) - before,
    }

    # a savepoint rolled back takes only its own row
    class _Boom(Exception):
        pass

    ids: dict[str, int] = {}

    def savepoints() -> None:
        with transaction.atomic():
            ids["kept"] = _audit().record(
                _guard().Principal("person", "usr_w1"),
                channel="browser",
                action="sp.kept",
                object="o",
            )
            try:
                with transaction.atomic():
                    ids["dropped"] = _audit().record(
                        _guard().Principal("person", "usr_w1"),
                        channel="browser",
                        action="sp.dropped",
                        object="o",
                    )
                    raise _Boom
            except _Boom:
                pass

    _outcome(savepoints)
    RESULTS["w_savepoint"] = {
        "kept": _stored(company, ids.get("kept")),
        "dropped": _stored(company, ids.get("dropped")),
    }

    # the agent's role and on-behalf-of, and the values the contract does not name
    def agent(**fields: Any) -> Callable[[], Any]:
        return record("agent_session", "ses_w2", channel="token", action="work.start",
                      object="wrk_8", **fields)  # fmt: skip

    with transaction.atomic():
        _refused("w_agent_empty_behalf", company,
                 agent(agent_role="researcher", on_behalf_of=""))  # fmt: skip
        _refused("w_agent_foreign_behalf", company,
                 agent(agent_role="researcher", on_behalf_of="ses_gw_01"))  # fmt: skip
        _refused("w_agent_empty_role", company, agent(agent_role="", on_behalf_of="usr_olga"))
        _refused("w_agent_unknown_role", company,
                 agent(agent_role="developer", on_behalf_of="usr_olga"))  # fmt: skip
        _refused(
            "w_robot_kind",
            company,
            lambda: _audit().record(
                _guard().Principal("robot", "x"), channel="browser", action="x.y", object="o"
            ),
        )
        _refused(
            "w_channel_case",
            company,
            record("person", "usr_w1", channel="Browser", action="x.y", object="o"),
        )
        _refused(
            "w_channel_space",
            company,
            record("person", "usr_w1", channel="browser ", action="x.y", object="o"),
        )
        _refused("w_policy_unserialisable", company,
                 record("person", "usr_w1", channel="browser", action="x.y", object="o",
                        policy_diff={"after": {1, 2}}))  # fmt: skip
        _refused("w_person_with_agent_role", company,
                 record("person", "usr_w1", channel="browser", action="x.y", object="o",
                        agent_role="researcher"))  # fmt: skip

    # the company-wide scope: every project and the rows with none, never another company
    rival_id = _entry(rival, "kroker", "kroker", "automation", "rival.x", "o", BILLING, 5)
    RESULTS["rival_id"] = rival_id
    RESULTS["scope_company_wide"] = _outcome(lambda: sorted(
        model.objects.scoped(_scoping().Scope(company, frozenset(), company_wide=True))
        .values_list("id", flat=True)))  # fmt: skip
    RESULTS["scope_default_empty"] = _outcome(lambda: sorted(
        model.objects.scoped(_scope()).values_list("id", flat=True)))  # fmt: skip
    RESULTS["scope_billing"] = _outcome(lambda: sorted(
        model.objects.scoped(_scope((BILLING,))).values_list("id", flat=True)))  # fmt: skip
    RESULTS["scope_rejects_string_projects"] = _outcome(
        lambda: _scoping().Scope(company, BILLING)
    )  # fmt: skip
    RESULTS["stored_projects"] = {
        row[0]: row[1]
        for row in _sql("SELECT id, project FROM audit_entry WHERE company_id = %s", [company])
    }
    RESULTS["all_company_ids"] = sorted(
        row[0] for row in _sql("SELECT id FROM audit_entry WHERE company_id = %s", [company])
    )  # fmt: skip

    # the append-only rules. Each attempt works on its own Billing entry, made through the model's
    # scoped create, and is judged on that entry alone; the refusals are the model's and the
    # database's, whether or not record() exists yet.
    model = _audit_models().AuditEntry

    def fresh() -> int:
        return _entry(scope, "usr_w1", "person", "browser", "keep.me", "o", BILLING, 3)

    def upsert(keep: int) -> Any:
        return model.objects.scoped(scope).bulk_create(
            [model(company_id=company, id=keep, principal="usr_x", principal_kind="person",
                   channel="browser", action="tampered", object="o", project=BILLING,
                   at=_at(1))],  # fmt: skip
            update_conflicts=True,
            unique_fields=["company_id", "id"],
            update_fields=["action"],
        )  # fmt: skip

    def same_pk_save(keep: int) -> None:
        model(company_id=company, id=keep, principal="usr_x", principal_kind="person",
              channel="browser", action="tampered", object="o", project=BILLING,
              at=_at(1)).save()  # fmt: skip

    def raw_delete(keep: int) -> Any:
        return model.objects.scoped(scope).filter(id=keep)._raw_delete(using="default")

    def move_project(keep: int) -> int:
        return model.objects.scoped(scope).filter(id=keep).update(project=MOBILE)

    def update_all(keep: int) -> int:
        return model.objects.scoped(scope).update(action="tampered")

    def delete_all(keep: int) -> Any:
        return model.objects.scoped(scope).delete()

    for name, attempt in [
        ("a_bulk_upsert", upsert),
        ("a_same_pk_save", same_pk_save),
        ("a_raw_delete", raw_delete),
        ("a_move_project", move_project),
        ("a_update_all", update_all),
        ("a_delete_all", delete_all),
    ]:  # fmt: skip
        keep = fresh()
        RESULTS[f"{name}_before"] = _stored(company, keep)
        RESULTS[name] = _outcome(lambda attempt=attempt, keep=keep: attempt(keep))
        RESULTS[f"{name}_row"] = _stored(company, keep)

    # the database itself, as the control role: no UPDATE, DELETE or TRUNCATE on audit_entry
    for name, statement in [
        ("sql_update", "UPDATE audit_entry SET action = 'tampered' WHERE id = {id}"),
        ("sql_delete", "DELETE FROM audit_entry WHERE id = {id}"),
        ("sql_truncate", "TRUNCATE audit_entry"),
    ]:  # fmt: skip
        keep = fresh()
        RESULTS[f"{name}_before"] = _stored(company, keep)
        text = statement.format(id=keep)

        def as_control_role(sql: str = text) -> None:
            with connection.cursor() as cursor:
                cursor.execute("SET ROLE kroker_control")
                try:
                    cursor.execute(sql)
                finally:
                    cursor.execute("RESET ROLE")

        RESULTS[name] = _outcome(as_control_role)
        RESULTS[f"{name}_row"] = _stored(company, keep)


# --- paging: ties on `at`, and a write landing between two pages -------------------------------


def _walk(name: str, token: str, limit: int) -> None:
    """Every page at `limit` of the owner's listing, following next_cursor until it is null."""
    ids: list[Any] = []
    statuses: list[int] = []
    cursor: str | None = None
    for _ in range(100):
        params: dict[str, Any] = {"limit": limit}
        if cursor:
            params["cursor"] = cursor
        view = _view(_client(token).get(_path(_query(**params))))
        statuses.append(view["status"])
        ids.extend(_ids(view))
        cursor = _cursor_of(view)
        if cursor is None or view["status"] != 200:
            break
    RESULTS[name] = {"ids": ids, "statuses": statuses}


def paging_world() -> None:
    scope = _scope(ALL_PROJECTS)
    _seed_projects(scope)
    _seed_people(scope)
    tied = [
        _entry(scope, "usr_dev", "person", "browser", "chat.post", f"cht_t{n}", BILLING, 150)
        for n in range(5)
    ]  # fmt: skip
    older = _entry(scope, "usr_dev", "person", "browser", "chat.post", "cht_old", BILLING, 100)
    RESULTS["tied"] = tied
    RESULTS["older"] = older
    owner = _open("usr_owner").session_token
    _walk("walk_ties_limit2", owner, 2)
    _walk("walk_ties_limit1", owner, 1)

    # a write that lands between two pages: no row twice, none of the earlier rows skipped
    first = _view(_client(owner).get(_path(_query(limit=2))))
    late = _entry(scope, "usr_dev", "person", "browser", "chat.post", "cht_late", BILLING, 400)
    RESULTS["late"] = late
    second = _view(_client(owner).get(_path(_query(limit=2, cursor=_cursor_of(first)))))
    RESULTS["mid_walk"] = {
        "statuses": [first["status"], second["status"]],
        "first": _ids(first),
        "second": _ids(second),
    }
