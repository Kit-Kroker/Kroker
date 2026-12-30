"""027 T413: the child-interpreter probes behind test_deciders.py. Same kit and seeded company as
projects_probes (its _seed_world, its HTTP helpers): the people, memberships and projects are the
ones the T412 rows name. The probe fills RESULTS; the kit prints it. Steps run in order: reads,
refused writes (none may change the table), one accepted write, a write by the company Owner on a
project with no members, then the audit and the unheld kinds."""

from __future__ import annotations

import importlib
from typing import Any

from projects_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    BASE,
    BILLING,
    PEOPLE,
    PLAIN,
    RESULTS,
    _all,
    _call,
    _emit,
    _seed_world,
    _send,
    _services,
    _setup,
)

KINDS = [
    "clarify", "triage.hold", "gate.architecture", "gate.plan", "gate.task", "tool.escalation",
    "design.review", "gate.merge", "gate.deploy", "budget", "factory.measured", "lab.finalists",
    "swarm.checks_undecided", "agent.risky_action", "brain.revert_protected",
]  # fmt: skip
DEFAULTS = {kind: "tech_lead" for kind in KINDS}
DEFAULTS.update(
    {"clarify": "product_owner", "design.review": "designer", "budget": "owner",
     "lab.finalists": "owner", "brain.revert_protected": "owner"}
)  # fmt: skip


def _body(overrides: dict[str, str] | None = None) -> dict[str, Any]:
    """The whole table, every kind once; `overrides` replaces the defaults it names."""
    table = {**DEFAULTS, **(overrides or {})}
    return {"mappings": [{"decision_kind": kind, "role": table[kind]} for kind in KINDS]}


def _diffs(project: str) -> list[dict[str, Any]]:
    entries = importlib.import_module("kroker_server.apps.audit.models").AuditEntry
    rows = entries.objects.scoped(_all()).filter(action="deciders.update", project=project)
    return list(rows.order_by("id").values("principal", "channel", "policy_diff"))


def _unheld(project: str) -> Any:
    try:
        deciders = importlib.import_module("kroker_server.apps.projects.deciders")
        return sorted(deciders.unheld_kinds(project))
    except Exception as error:
        return {"raised": type(error).__name__, "message": str(error)[:200]}


def deciders_world() -> None:
    _seed_world()
    signed = {person: _services()._open_session(person, "/") for person in PEOPLE}
    tok = {person: value.session_token for person, value in signed.items()}
    csrf = {person: value.csrf_token for person, value in signed.items()}
    billing = f"{BASE}/projects/{BILLING}/deciders"
    plain = f"{BASE}/projects/{PLAIN}/deciders"

    # reads: members and the company Owner see the table; strangers and unknown projects do not
    ann_get = _send("ann_get", "GET", billing, tok["usr_ann"])
    _send("anon_get", "GET", billing)
    _send("ann_get_again", "GET", billing, tok["usr_ann"])
    _send("bob_get", "GET", billing, tok["usr_bob"])
    _send("owen_get_billing", "GET", billing, tok["usr_owen"])
    _send("cara_get", "GET", billing, tok["usr_cara"])
    _send("dan_get", "GET", billing, tok["usr_dan"])
    _send("owen_get_nope", "GET", f"{BASE}/projects/prj_nope_01/deciders", tok["usr_owen"])
    owen_plain = _send("owen_get_plain", "GET", plain, tok["usr_owen"])
    tag = ann_get.get("etag")

    # refusals: none may change the table or write an audit row
    RESULTS["audit_before_refusals"] = _diffs(BILLING)
    _send("put_anon", "PUT", billing, body=_body({"clarify": "developer"}), tag=tag)
    _send("put_no_csrf", "PUT", billing, tok["usr_ann"], body=_body({"clarify": "developer"}),
          tag=tag)  # fmt: skip
    _send("put_no_tag", "PUT", billing, tok["usr_ann"], body=_body({"clarify": "developer"}),
          csrf=csrf["usr_ann"])  # fmt: skip
    _send("put_stale", "PUT", billing, tok["usr_ann"], body=_body({"clarify": "developer"}),
          tag='"not-the-tag"', csrf=csrf["usr_ann"])  # fmt: skip
    _send("put_developer", "PUT", billing, tok["usr_bob"], body=_body({"clarify": "developer"}),
          tag=tag, csrf=csrf["usr_bob"])  # fmt: skip
    _send("put_dan", "PUT", billing, tok["usr_dan"], body=_body({"clarify": "developer"}),
          tag=tag, csrf=csrf["usr_dan"])  # fmt: skip
    missing = _body()
    missing["mappings"] = missing["mappings"][:-1]
    _send("put_missing_kind", "PUT", billing, tok["usr_ann"], body=missing, tag=tag,
          csrf=csrf["usr_ann"])  # fmt: skip
    duplicate = _body()
    duplicate["mappings"].append({"decision_kind": "clarify", "role": "product_owner"})
    _send("put_duplicate_kind", "PUT", billing, tok["usr_ann"], body=duplicate, tag=tag,
          csrf=csrf["usr_ann"])  # fmt: skip
    unknown = _body()
    unknown["mappings"][-1] = {"decision_kind": "nonsense.kind", "role": "tech_lead"}
    _send("put_unknown_kind", "PUT", billing, tok["usr_ann"], body=unknown, tag=tag,
          csrf=csrf["usr_ann"])  # fmt: skip
    _send("put_unknown_role", "PUT", billing, tok["usr_ann"], body=_body({"clarify": "boss"}),
          tag=tag, csrf=csrf["usr_ann"])  # fmt: skip
    _send("put_viewer", "PUT", billing, tok["usr_ann"], body=_body({"clarify": "viewer"}),
          tag=tag, csrf=csrf["usr_ann"])  # fmt: skip
    _send("put_three_bad", "PUT", billing, tok["usr_ann"],
          body=_body({"clarify": "viewer", "factory.measured": "product_owner",
                      "brain.revert_protected": "tech_lead"}), tag=tag,
          csrf=csrf["usr_ann"])  # fmt: skip
    _send("put_factory_developer", "PUT", billing, tok["usr_ann"],
          body=_body({"factory.measured": "developer"}), tag=tag, csrf=csrf["usr_ann"])  # fmt: skip
    RESULTS["billing_after_refusals"] = _call("GET", billing, tok["usr_ann"])
    RESULTS["audit_after_refusals"] = _diffs(BILLING)

    # one accepted write: clarify to developer (answers it), factory.measured to owner
    changed = {"clarify": "developer", "factory.measured": "owner"}
    _send("put_ok", "PUT", billing, tok["usr_ann"], body=_body(changed), tag=tag,
                   csrf=csrf["usr_ann"])  # fmt: skip
    _send("put_old_tag", "PUT", billing, tok["usr_ann"], body=_body(changed), tag=tag,
          csrf=csrf["usr_ann"])  # fmt: skip
    after = _send("billing_after", "GET", billing, tok["usr_ann"])
    _send("put_nothing_changed", "PUT", billing, tok["usr_ann"], body=_body(changed),
          tag=after.get("etag"), csrf=csrf["usr_ann"])  # fmt: skip

    # the company Owner writes a project with no members: clarify to developer
    _send("owen_put_plain", "PUT", plain, tok["usr_owen"], body=_body({"clarify": "developer"}),
          tag=owen_plain.get("etag"), csrf=csrf["usr_owen"])  # fmt: skip

    RESULTS["audit_billing"] = _diffs(BILLING)
    RESULTS["unheld_billing"] = _unheld(BILLING)
    RESULTS["unheld_plain"] = _unheld(PLAIN)
