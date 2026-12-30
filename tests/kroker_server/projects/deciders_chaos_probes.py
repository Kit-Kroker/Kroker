"""027 T413 chaos: the child-interpreter probes behind test_deciders_chaos.py.

`deciders_chaos_world` runs after Django is set up (sign_in_probes' _setup). It seeds the T412 world
(projects_chaos_probes: Billing, Search, Plain; Owen the company Owner; Ann, Bob, Olga, Cara, Dan)
and adds three Billing people (Pat product owner, Dez designer, Vic viewer). It fills RESULTS and
the runner prints it as the child's last line. Each accepted write is bracketed by reads of the
table and the audit rows, so a test can compare what the audit says changed with what changed.

A missing route answers 404 and is recorded as such: the table then falls back to the catalogue
defaults, so the write steps still run and record their own statuses.
"""

from __future__ import annotations

import importlib
import json
from typing import Any

from projects_chaos_probes import (  # the T412 world, client and race helpers (my module)
    BASE,
    BILLING,
    PLAIN,
    SEARCH,
    _client,
    _race,
    _scope,
    _seed_world,
    _send,
    _sql,
    _view,
)
from projects_chaos_probes import (
    PEOPLE as T412_PEOPLE,
)
from sign_in_probes import (  # noqa: F401 - the runner calls _setup and _emit on this module
    RESULTS,
    _company,
    _emit,
    _models,
    _services,
    _setup,
)

DEFAULTS = {
    "clarify": "product_owner",
    "design.review": "designer",
    "budget": "owner",
    "lab.finalists": "owner",
    "brain.revert_protected": "owner",
}
KINDS = [
    "clarify", "triage.hold", "gate.architecture", "gate.plan", "gate.task", "tool.escalation",
    "design.review", "gate.merge", "gate.deploy", "budget", "factory.measured", "lab.finalists",
    "swarm.checks_undecided", "agent.risky_action", "brain.revert_protected",
]  # fmt: skip
EXTRA_PEOPLE = {  # Billing people the T412 world does not have
    "usr_pat": ("Pat Quinn", "pat@example.test"),  # product_owner Billing
    "usr_dez": ("Dez Park", "dez@example.test"),  # designer Billing
    "usr_vic": ("Vic Hale", "vic@example.test"),  # viewer Billing
}
EXTRA_MEMBERSHIPS = [
    ("mbr_pat_b", "usr_pat", BILLING, "product_owner"),
    ("mbr_dez_b", "usr_dez", BILLING, "designer"),
    ("mbr_vic_b", "usr_vic", BILLING, "viewer"),
]
OWEN: tuple[str, str] = ("", "")  # the company Owner's (session token, csrf), set by the world


def _table_of(view: dict[str, Any]) -> dict[str, str]:
    """kind -> role of a 200 table; the catalogue defaults where the answer was not a table."""
    try:
        rows = json.loads(view["text"])["mappings"]
        return {row["decision_kind"]: row["role"] for row in rows}
    except (ValueError, KeyError, TypeError):
        return {kind: DEFAULTS.get(kind, "tech_lead") for kind in KINDS}


def _full(table: dict[str, str], changes: dict[str, str]) -> dict[str, Any]:
    """A PUT body: every kind once, its role from `table` unless `changes` names another."""
    return {"mappings": [{"decision_kind": k, "role": changes.get(k, table[k])} for k in KINDS]}


def _read(name: str, project: str) -> dict[str, Any]:
    """The table as the company Owner reads it (the Owner sees every project)."""
    return _send(name, "GET", f"{BASE}/projects/{project}/deciders", OWEN[0])


def _audit(project: str) -> list[dict[str, Any]]:
    """Every deciders.update audit row of the project, oldest first (raw SQL, not the manager)."""
    rows = _sql(
        "SELECT action, object, project, principal, channel, policy_diff FROM audit_entry "
        "WHERE company_id = %s AND action = 'deciders.update' AND project = %s ORDER BY id",
        [_company(), project],
    )
    return [
        {
            "object": obj,
            "project": proj,
            "principal": who,
            "channel": channel,
            "policy_diff": json.loads(diff) if isinstance(diff, str) else diff,
        }
        for _, obj, proj, who, channel, diff in rows
    ]


def _text_put(name: str, path: str, token: str, body: Any, tag: str) -> None:
    """A PUT whose body is sent as text/plain and carries no CSRF token: what a cross-site form
    can send. The tag is valid, so only the CSRF check can refuse it."""
    headers = {"HTTP_IF_MATCH": tag}
    response = _client(token).put(path, data=json.dumps(body), content_type="text/plain", **headers)
    RESULTS[name] = _view(response)


def _unheld(project: str) -> Any:
    try:
        deciders = importlib.import_module("kroker_server.apps.projects.deciders")
        return sorted(deciders.unheld_kinds(project))
    except Exception as error:
        return {"raised": type(error).__name__, "message": str(error)[:200]}


def _seed_extra() -> None:
    scope = _scope()
    for person, (name, email) in EXTRA_PEOPLE.items():
        _models().Person.objects.create_in(
            scope, id=person, oidc_subject=f"sub-{person}", email=email, display_name=name
        )
    for row_id, person, project, role in EXTRA_MEMBERSHIPS:
        _models().Membership.objects.create_in(
            scope, id=row_id, person=person, project=project, role=role
        )


def deciders_chaos_world() -> None:
    global OWEN
    _seed_world()
    _seed_extra()
    services = _services()
    tokens = {
        person: services._open_session(person, "/") for person in [*T412_PEOPLE, *EXTRA_PEOPLE]
    }
    tok = {p: (s.session_token, s.csrf_token) for p, s in tokens.items()}
    OWEN = tok["usr_owen"]
    RESULTS["secrets"] = [value for pair in tok.values() for value in pair]
    ann, bob, cara, dan, olga, pat, dez, vic = (
        tok[p]
        for p in ("usr_ann", "usr_bob", "usr_cara", "usr_dan", "usr_olga", "usr_pat", "usr_dez",
                  "usr_vic")
    )  # fmt: skip
    billing = f"{BASE}/projects/{BILLING}/deciders"
    search = f"{BASE}/projects/{SEARCH}/deciders"
    plain = f"{BASE}/projects/{PLAIN}/deciders"

    # who is asking, before anything else
    _send("anon_get", "GET", billing)
    _send("anon_put", "PUT", billing, raw="{not json", tag='"x"')

    # reads: defaults where nothing is stored; a non-member and an unknown project are 404
    _read("table_plain_owen", PLAIN)
    _send("get_plain_bob", "GET", plain, bob[0])
    _send("get_search_bob", "GET", search, bob[0])
    _send("get_search_cara", "GET", search, cara[0])
    _send("get_billing_vic", "GET", billing, vic[0])
    _send("get_billing_dan", "GET", billing, dan[0])
    _send("get_unknown", "GET", f"{BASE}/projects/prj_nope_99/deciders", OWEN[0])
    _send("get_hostile_path", "GET", f"{BASE}/projects/prj_{'x' * 4000}/deciders", OWEN[0])
    _send("get_nul_path", "GET", f"{BASE}/projects/prj_%00/deciders", OWEN[0])

    # refusals: none may change the table or add an audit row
    _read("table_before_refusals", BILLING)
    before_refusals = len(_audit(BILLING))
    tag = RESULTS["table_before_refusals"]["etag"] or '"missing"'
    base = _table_of(RESULTS["table_before_refusals"])
    change = _full(base, {"clarify": "tech_lead"})
    _send("bob_put", "PUT", billing, bob[0], body=change, tag=tag, csrf=bob[1])
    _send("pat_put", "PUT", billing, pat[0], body=change, tag=tag, csrf=pat[1])
    _send("dez_put", "PUT", billing, dez[0], body=change, tag=tag, csrf=dez[1])
    _send("vic_put", "PUT", billing, vic[0], body=change, tag=tag, csrf=vic[1])
    _send("ann_put_search", "PUT", search, ann[0], body=change, tag=tag, csrf=ann[1])
    _send("cara_put_search", "PUT", search, cara[0], body=change, tag=tag, csrf=cara[1])
    _send("cara_put_billing", "PUT", billing, cara[0], body=change, tag=tag, csrf=cara[1])
    _send("bob_put_search", "PUT", search, bob[0], body=change, tag=tag, csrf=bob[1])
    _send("ann_put_no_csrf", "PUT", billing, ann[0], body=change, tag=tag)
    _send("ann_put_no_tag", "PUT", billing, ann[0], body=change, csrf=ann[1])
    _send("ann_put_stale", "PUT", billing, ann[0], body=change, tag='"0000"', csrf=ann[1])
    _send("ann_put_weak", "PUT", billing, ann[0], body=change, tag="W/" + tag, csrf=ann[1])
    _text_put("cross_site_text_put", billing, ann[0], change, tag)
    _read("table_after_refusals", BILLING)
    RESULTS["audit_refusals"] = [before_refusals, len(_audit(BILLING))]

    # the 422s: each names what is wrong, and nothing is written
    _read("table_before_422", BILLING)
    before_422 = len(_audit(BILLING))
    tag = RESULTS["table_before_422"]["etag"] or '"missing"'
    base = _table_of(RESULTS["table_before_422"])
    full = _full(base, {})
    bad = {
        "v_viewer": _full(base, {"clarify": "viewer"}),
        "v_three": _full(base, {"clarify": "viewer", "factory.measured": "developer",
                                "brain.revert_protected": "tech_lead"}),  # fmt: skip
        "v_factory_qa": _full(base, {"factory.measured": "qa"}),
        "v_brain_tech": _full(base, {"brain.revert_protected": "tech_lead"}),
        "v_missing_kind": {"mappings": full["mappings"][1:]},
        "v_duplicate": {"mappings": full["mappings"] + [full["mappings"][0]]},
        "v_unknown_kind": {"mappings": full["mappings"][:-1] + [{"decision_kind": "launch.rocket",
                                                                 "role": "owner"}]},  # fmt: skip
        "v_unknown_role": _full(base, {"clarify": "wizard"}),
        "v_empty": {"mappings": []},
        "v_extra_field": {**full, "owner": "usr_bob"},
    }  # fmt: skip
    for name, body in bad.items():
        _send(name, "PUT", billing, ann[0], body=body, tag=tag, csrf=ann[1])
    _read("table_after_422", BILLING)
    RESULTS["audit_422"] = [before_422, len(_audit(BILLING))]

    # accepted writes, each bracketed by reads of the table, and the audit of the project
    steps = [
        ("one", ann, {"clarify": "tech_lead"}),
        ("two", ann, {"gate.plan": "designer", "design.review": "designer"}),
        ("multi", ann, {"gate.task": "product_owner", "budget": "tech_lead",
                        "tool.escalation": "developer"}),  # fmt: skip
        ("noop", ann, {}),
        ("olga", olga, {"lab.finalists": "tech_lead"}),
    ]  # fmt: skip
    for name, who, changes in steps:
        before = _read(f"table_before_{name}", BILLING)
        tag = before["etag"] or '"missing"'
        body = _full(_table_of(before), changes)
        _send(f"put_{name}", "PUT", billing, who[0], body=body, tag=tag, csrf=who[1])
        _read(f"table_after_{name}", BILLING)
    RESULTS["audit_after_steps"] = _audit(BILLING)

    # the company Owner writes a project with no members (the Owner holds the owner role)
    _read("table_before_owen_plain", PLAIN)
    tag = RESULTS["table_before_owen_plain"]["etag"] or '"missing"'
    body = _full(_table_of(RESULTS["table_before_owen_plain"]), {"clarify": "tech_lead"})
    _send("put_owen_plain", "PUT", plain, OWEN[0], body=body, tag=tag, csrf=OWEN[1])
    _read("table_after_owen_plain", PLAIN)
    RESULTS["audit_plain"] = _audit(PLAIN)

    # the race: two writes with one tag; exactly one may land, and its table alone is stored
    _read("table_before_race", BILLING)
    current = RESULTS["table_before_race"]
    tag = current["etag"] or '"missing"'
    base = _table_of(current)
    bodies = [_full(base, {"clarify": "developer"}), _full(base, {"clarify": "designer"})]
    _race("race", [
        {"method": "PUT", "path": billing, "token": ann[0], "body": body, "tag": tag,
         "csrf": ann[1]} for body in bodies
    ])  # fmt: skip
    _read("table_after_race", BILLING)
    _send("replay_pre_race_tag", "PUT", billing, ann[0], body=bodies[0], tag=tag, csrf=ann[1])
    RESULTS["audit_after_race"] = _audit(BILLING)

    # hostile bodies, with a valid tag and CSRF: refused as 4xx, never a 5xx and never a write
    tag = _read("tag_hostile", BILLING)["etag"] or '"missing"'
    table_full = _full(_table_of(RESULTS["table_after_race"]), {})
    hostile = {
        "invalid_json": "{not json",
        "json_array": "[1, 2]",
        "json_string": '"mappings"',
        "null_mapping": json.dumps({"mappings": [None] * 15}),
        "role_nul": json.dumps({"mappings": [{"decision_kind": "clarify", "role": "tech\x00"}]}),
        "role_number": json.dumps({"mappings": [{"decision_kind": "clarify", "role": 1}]}),
        "kind_nul": json.dumps({"mappings": [{"decision_kind": "cl\x00", "role": "owner"}]}),
        "mappings_object": '{"mappings": {"clarify": "owner"}}',
        "mappings_huge": json.dumps({"mappings": table_full["mappings"] * 700}),
        "deep": '{"mappings": ' + "[" * 300 + "]" * 300 + "}",
        "two_megabytes": json.dumps({**table_full, "pad": "x" * 2_000_000}),
    }
    for name, raw in hostile.items():
        _send(f"hostile_{name}", "PUT", billing, ann[0], raw=raw, tag=tag, csrf=ann[1])
    _send("hostile_path_put", "PUT", f"{BASE}/projects/prj_%00/deciders", ann[0],
          body=table_full, tag=tag, csrf=ann[1])  # fmt: skip
    _read("table_after_hostile", BILLING)
    RESULTS["audit_after_hostile"] = _audit(BILLING)

    # the unheld kinds (FR-ID-023): a kind whose role nobody holds in the project
    RESULTS["unheld_plain"] = _unheld(PLAIN)
    RESULTS["unheld_billing"] = _unheld(BILLING)
