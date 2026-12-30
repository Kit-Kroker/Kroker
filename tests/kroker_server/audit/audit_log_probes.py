"""027 T409: the child-interpreter probes behind test_audit_log.py.

Each probe sets Django up from the environment its row gave, seeds a control store through the
models (under a Scope, as guard_probes does), and records what it saw in RESULTS. The kit calls
_emit() after the probe, so the last line the child prints is that JSON (sign_in_probes' contract).

- `world_reads` (one store): a company with two projects and a third with no entries, nine entries
  of every principal kind, and a session for each of nine people. It reads GET /api/v1/audit
  through Django's test client, with real HTTP semantics, and records every response whole.
- `writer_cases` (its own store): the one writer (`record`), the append-only refusals, the
  transaction rules, the bootstrap's write, the company-wide scope and the session auth's kind.

Every step runs inside its own try: a step that cannot run (a missing module, a missing argument)
is recorded as {"raised": ...} for that step alone, so the other rows still run and report.
`_step` records what a call returned as {"returned": value} or {"raised": name}; `_data` records a
value as itself, or {"raised": name} when it could not be read.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest import mock

from sign_in_probes import (  # noqa: F401 - RESULTS, _emit and _setup are the kit's names
    RESULTS,
    _company,
    _emit,
    _models,
    _services,
    _setup,
)

LIST = "/api/v1/audit"
SESSION_COOKIE = "kroker_session"
CSRF_HEADER = "HTTP_X_CSRF_TOKEN"
BILLING = "prj_billing_01"
MOBILE = "prj_mobile_01"
EMPTY = "prj_empty_01"
PROJECTS = {BILLING: ("Billing", "#4C6FFF"), MOBILE: ("Mobile", None), EMPTY: ("Empty", None)}
T0 = datetime(2026, 11, 30, 3, 0, tzinfo=UTC)  # the world's clock: entries are minutes after it

# person id -> display name
PEOPLE = {
    "usr_owner": "Owen",  # the company Owner: a membership in the company-wide row only
    "usr_olga": "Olga",  # owner of Billing
    "usr_tl_b": "Lee",  # tech lead of Billing
    "usr_tess": "Tess",  # tech lead of Mobile
    "usr_dev": "Devon",  # developer of Billing
    "usr_po": "Priya",  # product owner of Billing
    "usr_viewer": "Vic",  # viewer of Billing
    "usr_multi": "Mo",  # owner of Billing and developer of Mobile
    "usr_nobody": "Nia",  # no membership at all
}
MEMBERSHIPS = [
    ("mbr_owen", "usr_owner", "", "owner"),
    ("mbr_olga", "usr_olga", BILLING, "owner"),
    ("mbr_lee", "usr_tl_b", BILLING, "tech_lead"),
    ("mbr_tess", "usr_tess", MOBILE, "tech_lead"),
    ("mbr_dev", "usr_dev", BILLING, "developer"),
    ("mbr_po", "usr_po", BILLING, "product_owner"),
    ("mbr_vic", "usr_viewer", BILLING, "viewer"),
    ("mbr_mo_b", "usr_multi", BILLING, "owner"),
    ("mbr_mo_m", "usr_multi", MOBILE, "developer"),
]


def _audit():
    return importlib.import_module("kroker_server.apps.audit.services")


def _projects():
    return importlib.import_module("kroker_server.apps.projects.models")


def _audit_models():
    return importlib.import_module("kroker_server.apps.audit.models")


def _guard():
    return importlib.import_module("kroker_server.http.guard")


def _principals():
    return importlib.import_module("kroker_server.apps.identity.principals")


def _scoping():
    return importlib.import_module("kroker_server.db.scoping")


def _at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _scope(projects=(), *, company: str | None = None, company_wide: bool = False):
    """A scope of the company (the env's, unless named), over `projects`."""
    scoping = _scoping()
    who = company or _company()
    if company_wide:
        return scoping.Scope(who, frozenset(projects), company_wide=True)
    return scoping.Scope(who, frozenset(projects))


def _outcome(call: Callable[[], Any]) -> dict[str, Any]:
    """What a call did: {"returned": value}, or {"raised": <error name>, "message": ...}."""
    try:
        return {"returned": call()}
    except Exception as error:  # a refusal is a result here, whatever its type
        return {"raised": type(error).__name__, "message": str(error)[:200]}


def _data(name: str, call: Callable[[], Any]) -> None:
    """Record a value as itself, or as the error that stopped reading it."""
    try:
        RESULTS[name] = call()
    except Exception as error:
        RESULTS[name] = {"raised": type(error).__name__, "message": str(error)[:200]}


def _row(model, scope, row_id: int | None) -> dict[str, Any] | None:
    """The stored columns of one entry, read through `scope` (None when it is not there)."""
    if row_id is None:
        return None
    found = model.objects.scoped(scope).filter(id=row_id).first()
    if found is None:
        return None
    return {
        "principal": found.principal,
        "principal_kind": found.principal_kind,
        "agent_role": found.agent_role,
        "on_behalf_of": found.on_behalf_of,
        "channel": found.channel,
        "action": found.action,
        "object": found.object,
        "project": found.project,
        "policy_diff": found.policy_diff,
        "at": found.at.isoformat(),
    }


def _seed_world(scope) -> dict[str, int]:
    """Projects, people, memberships and nine entries; returns each entry's id by its label."""
    models, audit = _models(), _audit_models()
    for project, (name, colour) in PROJECTS.items():
        _projects().Project.objects.create_in(scope, id=project, name=name, colour=colour)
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
    gate = {"gate.plan": "tech_lead"}
    # label, principal, principal_kind, channel, action, object, project, minute, the rest
    entries = [
        (
            "bootstrap",
            "usr_owner",
            "person",
            "browser",
            "company.bootstrap_owner",
            "company",
            None,
            0,
            {},
        ),  # fmt: skip
        (
            "olga_pat_revoke",
            "usr_olga",
            "person",
            "browser",
            "pat.revoke",
            "pat_7f3a9c",
            None,
            58,
            {},
        ),  # fmt: skip
        (
            "research_session",
            "ses_research_01",
            "agent_session",
            "token",
            "member.role.change",
            "mbr_tess",
            BILLING,
            65,
            {"agent_role": "researcher", "on_behalf_of": "usr_olga"},
        ),  # fmt: skip
        (
            "olga_decider",
            "usr_olga",
            "person",
            "browser",
            "deciders.update",
            BILLING,
            BILLING,
            72,
            {"policy_diff": {"before": gate, "after": {"gate.plan": "product_owner"}}},
        ),  # fmt: skip
        ("dev_chat", "usr_dev", "person", "browser", "chat.post", "cht_1", BILLING, 72, {}),
        ("tess_start", "usr_tess", "person", "browser", "work.start", "wrk_1", MOBILE, 80, {}),
        (
            "kroker_proposal",
            "kroker",
            "kroker",
            "automation",
            "proposal.apply",
            "prp_1",
            MOBILE,
            90,
            {},
        ),  # fmt: skip
        (
            "company_note",
            "kroker",
            "kroker",
            "automation",
            "company.update",
            "company",
            None,
            91,
            {},
        ),  # fmt: skip
        (
            "gateway_session",
            "ses_gw_01",
            "agent_session",
            "gateway",
            "work.start",
            "wrk_2",
            MOBILE,
            100,
            {"agent_role": "builder", "on_behalf_of": MOBILE},
        ),  # fmt: skip
    ]
    ids: dict[str, int] = {}
    for label, principal, kind, channel, action, obj, project, minute, extra in entries:
        made = audit.AuditEntry.objects.create_in(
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
        ids[label] = made.id
    return ids


# --- the listing: real HTTP through the URLconf --------------------------------------------------


def _view(response) -> dict[str, Any]:
    return {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "text": response.content.decode("utf-8", errors="replace"),
    }


def _client(token: str | None = None):
    from django.test import Client

    client = Client(secure=True, HTTP_HOST="localhost")
    if token is not None:
        client.cookies[SESSION_COOKIE] = token
    return client


def _get(name: str, token: str | None, query: dict | None = None, **headers: str) -> None:
    RESULTS[name] = _view(_client(token).get(LIST, query or {}, **headers))


def _walk(name: str, token: str, limit: int) -> None:
    """Every page of the listing at `limit`, following next_cursor until it is null."""
    pages, cursor = [], None
    for _ in range(100):
        query = {"limit": limit, **({"cursor": cursor} if cursor else {})}
        view = _view(_client(token).get(LIST, query))
        pages.append(view)
        body = json.loads(view["text"]) if view["status"] == 200 else {}
        cursor = body.get("next_cursor")
        if cursor is None:
            break
    RESULTS[name] = pages


def _entry_count() -> int:
    """Every entry of the company, through the company-wide scope."""
    return _audit_models().AuditEntry.objects.scoped(_scope(company_wide=True)).count()


def world_reads() -> None:
    scope = _scope([BILLING, MOBILE, EMPTY, ""])
    services = _services()
    ids = _seed_world(scope)
    RESULTS["ids"] = ids
    RESULTS["times"] = {"olga_decider": _iso(_at(72)), "window_start": _iso(_at(60)),
                        "window_end": _iso(_at(90))}  # fmt: skip
    signed = {person: services._open_session(person, "/") for person in PEOPLE}
    tokens = {person: value.session_token for person, value in signed.items()}

    # who is asking: no session, an unknown one, a bearer alone, a revoked one, an expired one
    _get("anon", None)
    _get("anon_bad_query", None, {"project": "billing"})
    _get("bearer", None, HTTP_AUTHORIZATION="Bearer not-a-session")
    _get("unknown_session", "not-a-session-token")
    revoked = services._open_session("usr_olga", "/").session_token
    _models().SignInSession.objects.scoped(scope).filter(token_hash=services._hash(revoked)).update(
        revoked_at=_at(0)
    )
    _get("revoked", revoked)
    expired = services._open_session("usr_tess", "/").session_token
    _models().SignInSession.objects.scoped(scope).filter(token_hash=services._hash(expired)).update(
        expires_at=_at(-60)
    )
    _get("expired", expired)

    # who sees what
    owner = tokens["usr_owner"]
    _get("owner", owner)
    _get("owner_billing", owner, {"project": BILLING})
    _get("owner_mobile", owner, {"project": MOBILE})
    _get("owner_empty", owner, {"project": EMPTY})
    _get("olga", tokens["usr_olga"])
    _get("olga_mobile", tokens["usr_olga"], {"project": MOBILE})
    _get("tess", tokens["usr_tess"])
    _get("tess_billing", tokens["usr_tess"], {"project": BILLING})
    _get("lee", tokens["usr_tl_b"])
    _get("dev", tokens["usr_dev"])
    _get("dev_billing", tokens["usr_dev"], {"project": BILLING})
    _get("po", tokens["usr_po"])
    _get("viewer", tokens["usr_viewer"])
    _get("nobody", tokens["usr_nobody"])
    _get("multi", tokens["usr_multi"])
    _get("multi_mobile", tokens["usr_multi"], {"project": MOBILE})

    # a bad query, from a signed-in caller
    _get("owner_bad_project", owner, {"project": "billing"})
    _get("dev_bad_project", tokens["usr_dev"], {"project": "billing"})
    _get("owner_bad_from", owner, {"from": "last tuesday"})
    _get("owner_bad_to", owner, {"to": "2026-13-45"})
    _get("owner_limit_zero", owner, {"limit": 0})
    _get("owner_limit_text", owner, {"limit": "many"})
    _get("owner_foreign_cursor", owner, {"cursor": "bm90LWEtY3Vyc29y"})

    # filters
    _get("owner_principal_olga", owner, {"principal": "usr_olga"})
    _get("owner_principal_session", owner, {"principal": "ses_research_01"})
    _get("owner_action_exact", owner, {"action": "deciders.update"})
    _get("owner_action_partial", owner, {"action": "deciders"})
    _get("owner_from_exact", owner, {"from": _iso(_at(72))})
    _get("owner_to_exact", owner, {"to": _iso(_at(72))})
    _get("owner_window", owner, {"from": _iso(_at(60)), "to": _iso(_at(90))})
    _get("owner_offset", owner, {"from": "2026-11-30T05:12:00+01:00"})
    _get("owner_combined", owner,
         {"project": BILLING, "principal": "usr_olga", "action": "deciders.update"})  # fmt: skip
    _get("owner_combined_none", owner, {"project": BILLING, "principal": "usr_tess"})

    # paging
    _walk("pages_limit2", owner, 2)
    _walk("pages_limit4", owner, 4)

    # a read is no write: the listing has no POST, and a POST writes nothing
    csrf = signed["usr_owner"].csrf_token
    before = _outcome(_entry_count)
    RESULTS["post_list"] = _view(_client(owner).post(LIST, **{CSRF_HEADER: csrf}))
    RESULTS["rows_around_post"] = [before, _outcome(_entry_count)]

    # a role change lands on the next request (FR-ID-015)
    memberships = _models().Membership
    memberships.objects.scoped(scope).filter(id="mbr_owen").update(role="developer")
    _get("demoted", tokens["usr_owner"])
    memberships.objects.scoped(scope).filter(id="mbr_owen").update(role="owner")
    _get("restored", tokens["usr_owner"])


# --- the writer, the append-only rules, the transactions, the bootstrap, the scope ---------------


def _seed_projects(scope) -> str:
    for project, (name, colour) in PROJECTS.items():
        if project != EMPTY:
            _projects().Project.objects.create_in(scope, id=project, name=name, colour=colour)
    return "ok"


def _delta(before: dict[str, Any], after: dict[str, Any]) -> int | None:
    """How many entries the company gained between two counts (None if either could not be read)."""
    if "returned" in before and "returned" in after:
        return after["returned"] - before["returned"]
    return None


def writer_cases() -> None:
    model = lambda: _audit_models().AuditEntry  # noqa: E731 - imported lazily, per step
    wide = lambda: _scope(company_wide=True)  # noqa: E731
    count = lambda: model().objects.scoped(wide()).count()  # noqa: E731

    def bare(kind: str, who: str, **fields: Any) -> Callable[[], Any]:
        return lambda: _audit().record(_guard().Principal(kind, who), **fields)

    def record(kind: str, who: str, **fields: Any) -> Callable[[], Any]:
        def inside() -> Any:  # a write records in its own transaction
            from django.db import transaction

            with transaction.atomic():
                return bare(kind, who, **fields)()

        return inside

    def refused(name: str, call: Callable[[], Any]) -> None:
        """What `call` did, and how many entries it left the company with."""
        before = _outcome(count)
        outcome = _outcome(call)
        after = _outcome(count)
        RESULTS[name] = {**outcome, "written": _delta(before, after)}

    RESULTS["seed_projects"] = _outcome(lambda: _seed_projects(_scope([BILLING, MOBILE, ""])))

    # the writes that land, and the columns each one stores
    RESULTS["w_person"] = _outcome(record("person", "usr_w1", channel="browser",
        action="member.role.change", object="mbr_1"))  # fmt: skip
    RESULTS["w_kroker"] = _outcome(record("kroker", "kroker", channel="automation",
        action="proposal.apply", object="prp_9", project=MOBILE))  # fmt: skip
    RESULTS["w_policy"] = _outcome(record("person", "usr_w1", channel="browser",
        action="deciders.update", object=BILLING, project=BILLING,
        policy_diff={"before": {"gate.plan": "tech_lead"},
                     "after": {"gate.plan": "product_owner"}}))  # fmt: skip
    RESULTS["w_agent"] = _outcome(record("agent_session", "ses_w1", channel="token",
        action="work.start", object="wrk_7", project=BILLING,
        agent_role="researcher", on_behalf_of="usr_olga"))  # fmt: skip
    _data("rows", lambda: {
        name: _row(model(), wide(), RESULTS[name].get("returned"))
        for name in ("w_person", "w_kroker", "w_policy", "w_agent")
    })  # fmt: skip

    # an agent without its role or its on-behalf-of, a channel outside the contract
    refused("w_agent_no_role", record("agent_session", "ses_w2", channel="token",
            action="work.start", object="wrk_8", on_behalf_of="usr_olga"))  # fmt: skip
    refused("w_agent_no_behalf", record("agent_session", "ses_w2", channel="token",
            action="work.start", object="wrk_8", agent_role="researcher"))  # fmt: skip
    refused("w_bad_channel", record("person", "usr_w1", channel="carrier_pigeon",
            action="x.y", object="o"))  # fmt: skip

    channels = ["browser", "token", "chat_confirm", "notification", "automation", "gateway"]
    _data("w_channels", lambda: {
        channel: {
            **_outcome(record("person", "usr_w1", channel=channel, action="x.y", object="o")),
            "stored": _stored_channel(model(), wide(), channel),
        }
        for channel in channels
    })  # fmt: skip

    # the transaction rules: outside a transaction, rolled back, committed
    refused("w_outside_transaction", bare("person", "usr_w1", channel="browser",
            action="x.y", object="o"))  # fmt: skip

    from django.db import transaction

    class _Boom(Exception):
        pass

    rolled: dict[str, Any] = {}

    def rolled_back() -> None:
        with transaction.atomic():
            rolled["id"] = _audit().record(
                _guard().Principal("person", "usr_w1"), channel="browser", action="rb.x", object="o"
            )
            raise _Boom

    failure: dict[str, Any] = {}
    before = _outcome(count)
    try:
        rolled_back()
    except _Boom:
        pass
    except Exception as error:  # the step could not run: its row says so, and the count is 0
        failure = {"raised": type(error).__name__, "message": str(error)[:200]}
    after = _outcome(count)
    _data("w_rollback", lambda: {
        "written": _delta(before, after),
        "row": _row(model(), wide(), rolled.get("id")),
        "id": rolled.get("id"),
        **failure,
    })  # fmt: skip

    def committed() -> int:
        with transaction.atomic():
            return _audit().record(
                _guard().Principal("person", "usr_w1"), channel="browser", action="cm.x", object="o"
            )

    refused("w_commit", committed)

    # append-only: the scoped model refuses every write that changes or removes the row
    row_id = RESULTS["w_person"].get("returned")
    _data("a_row_before", lambda: _row(model(), wide(), row_id))
    RESULTS["a_update"] = _outcome(lambda: model().objects.scoped(wide()).filter(
        id=row_id).update(action="tampered"))  # fmt: skip
    RESULTS["a_delete"] = _outcome(lambda: model().objects.scoped(wide()).filter(
        id=row_id).delete())  # fmt: skip
    RESULTS["a_bulk_update"] = _outcome(lambda: model().objects.scoped(wide()).bulk_update(
        [model().objects.scoped(wide()).get(id=row_id)], ["action"]))  # fmt: skip
    RESULTS["a_instance_save"] = _outcome(lambda: _save_changed(model(), wide(), row_id))
    _data("a_row_after", lambda: _row(model(), wide(), row_id))

    # the bootstrap writes its entry through record (AS-ID-05)
    services = _services()

    def bootstrap() -> Any:
        _models().Person.objects.create_in(
            _scope(),
            id="usr_boot",
            oidc_subject="sub-boot",
            email="boot@example.test",
            display_name="Boot",
        )
        link = services.create_bootstrap_link()
        audit = _audit()
        with mock.patch.object(audit, "record", wraps=audit.record) as spy:
            done = services.bootstrap_owner("usr_boot", link)
        RESULTS["bootstrap_spy"] = {
            "calls": spy.call_count,
            "action": spy.call_args.kwargs.get("action") if spy.call_args else None,
        }
        return done

    RESULTS["bootstrap"] = _outcome(bootstrap)
    _data("bootstrap_row", lambda: _bootstrap_row(model(), wide()))

    # the company-wide scope: every project and the rows with none, never another company
    other = _outcome(lambda: model().objects.create_in(
        _scope(company="other"), principal="kroker", principal_kind="kroker",
        channel="automation", action="other.x", object="o", project=None, at=_at(5),
    ).id)  # fmt: skip
    RESULTS["other_row_id"] = other.get("returned")
    _data("scope_company_wide", lambda: _ids_of(model(), _scope(company_wide=True)))
    _data("scope_default", lambda: _ids_of(model(), _scope()))
    _data("scope_billing", lambda: _ids_of(model(), _scope([BILLING])))
    RESULTS["scope_writer_ids"] = {
        "person": RESULTS["w_person"].get("returned"),
        "billing": RESULTS["w_policy"].get("returned"),
        "agent": RESULTS["w_agent"].get("returned"),
        "mobile": RESULTS["w_kroker"].get("returned"),
    }

    # the session auth is a dmr sync auth
    def session_auth() -> bool:
        from dmr.security import SyncAuth

        return issubclass(_principals().SessionAuth, SyncAuth)

    RESULTS["session_auth"] = _outcome(session_auth)


def _stored_channel(model, scope, channel: str) -> str | None:
    """The channel a channel-named write stored, read back through `scope` (None if none)."""
    found = model.objects.scoped(scope).filter(channel=channel).order_by("-id").first()
    return None if found is None else found.channel


def _save_changed(model, scope, row_id) -> None:
    entry = model.objects.scoped(scope).get(id=row_id)
    entry.action = "tampered"
    entry.save()


def _ids_of(model, scope) -> list[int]:
    return sorted(model.objects.scoped(scope).values_list("id", flat=True))


def _bootstrap_row(model, scope) -> dict[str, Any] | None:
    found = model.objects.scoped(scope).filter(action="company.bootstrap_owner").order_by("-id")
    first = found.first()
    return None if first is None else _row(model, scope, first.id)
