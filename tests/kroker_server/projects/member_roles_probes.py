"""027 T412 part 3 (CR-P3-09): the child-interpreter probes behind test_member_roles.py.

The store is projects_probes' seeded world (Billing: Ann tech lead, Bob developer, Olga owner;
Search: Ann developer, Cara viewer; Owen the company Owner, a member of neither). The probe changes
roles through PATCH /projects/{p}/members/{m} as each caller's role allows, chains each write's
ETag into the next (the header of the answer, as a browser keeps it), and records each answer in
RESULTS. The kit prints RESULTS as the child's last line.

Every step runs through _send, so one refused step does not hide the others. A step whose If-Match
could not be read from an earlier answer sends none, and so records the refusal the contract names.
"""

from __future__ import annotations

import json
import threading
from typing import Any

from projects_probes import (  # noqa: F401 - the seeded store and the HTTP helpers are its own
    BILLING,
    SEARCH,
    _all,
    _audit_models,
    _call,
    _seed_world,
    _send,
)
from sign_in_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    RESULTS,
    _emit,
    _services,
    _setup,
)

BASE = "/api/v1"


def _audit_rows(action: str) -> list[dict[str, Any]]:
    rows = _audit_models().AuditEntry.objects.scoped(_all())
    return list(
        rows.filter(action=action)
        .order_by("id")
        .values("principal", "principal_kind", "channel", "object", "project")
    )


def _etag_in(name: str, member: str) -> str | None:
    """The ETag the list recorded under `name` for `member`, or None when it cannot be read."""
    try:
        items = json.loads(RESULTS[name]["text"])["items"]
    except (KeyError, TypeError, ValueError):
        return None
    for item in items:
        if item.get("id") == member:
            return item.get("etag")
    return None


def _roles_of(name: str) -> dict[str, str]:
    """The role of each member the list recorded under `name`, by member id."""
    try:
        items = json.loads(RESULTS[name]["text"])["items"]
    except (KeyError, TypeError, ValueError):
        return {}
    return {item["id"]: item["role"] for item in items}


def _race(name: str, requests: list[tuple]) -> None:
    """Every (token, csrf, path, tag, body) PATCHed at once, each from its own thread and
    connection, released together by a barrier; the answers are recorded in request order."""
    from django.db import connection

    barrier = threading.Barrier(len(requests))
    views: list[dict[str, Any]] = [{} for _ in requests]

    def run(index: int) -> None:
        token, csrf, path, tag, body = requests[index]
        try:
            barrier.wait(timeout=30)
            views[index] = _call("PATCH", path, token, body=body, tag=tag, csrf=csrf)
        except Exception as error:
            views[index] = {"status": None, "raised": type(error).__name__, "text": ""}
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(index,)) for index in range(len(requests))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    RESULTS[name] = views


def member_roles_world() -> None:
    _seed_world()
    services = _services()
    sessions = {
        person: services._open_session(person, "/")
        for person in (
            "usr_olga",
            "usr_ann",
            "usr_bob",
            "usr_owen",
        )
    }
    tok = {person: value.session_token for person, value in sessions.items()}
    csrf = {person: value.csrf_token for person, value in sessions.items()}
    members = f"{BASE}/projects/{BILLING}/members"
    search_members = f"{BASE}/projects/{SEARCH}/members"

    # reads: what a member's ETag is, before any change
    _send("members_olga", "GET", members, tok["usr_olga"])
    _send("search_members_owen", "GET", search_members, tok["usr_owen"])

    # a tech lead changes a developer's role (Bob: developer to designer)
    _send(
        "bob_designer",
        "PATCH",
        f"{members}/mbr_bob_b",
        tok["usr_ann"],
        tag=_etag_in("members_olga", "mbr_bob_b"),
        csrf=csrf["usr_ann"],
        body={"role": "designer"},
    )
    _send("members_after_designer", "GET", members, tok["usr_olga"])

    # an Owner promotes Bob to tech lead, and Bob may then invite on the very next request
    _send(
        "bob_tech_lead",
        "PATCH",
        f"{members}/mbr_bob_b",
        tok["usr_olga"],
        tag=RESULTS["bob_designer"].get("etag"),
        csrf=csrf["usr_olga"],
        body={"role": "tech_lead"},
    )
    _send(
        "bob_invite",
        "POST",
        members,
        tok["usr_bob"],
        csrf=csrf["usr_bob"],
        key="k-bob-invite",
        body={"email": "new.from.bob@example.test", "role": "viewer"},
    )

    # an Owner grants Owner to Ann, then demotes Ann while another Owner remains (Olga)
    _send("members_mid", "GET", members, tok["usr_olga"])
    _send(
        "ann_owner",
        "PATCH",
        f"{members}/mbr_ann_b",
        tok["usr_olga"],
        tag=_etag_in("members_mid", "mbr_ann_b"),
        csrf=csrf["usr_olga"],
        body={"role": "owner"},
    )
    _send(
        "ann_demoted",
        "PATCH",
        f"{members}/mbr_ann_b",
        tok["usr_olga"],
        tag=RESULTS["ann_owner"].get("etag"),
        csrf=csrf["usr_olga"],
        body={"role": "tech_lead"},
    )

    # the company Owner changes a member of a project they are not a member of (Cara, in Search)
    _send(
        "cara_developer",
        "PATCH",
        f"{search_members}/mbr_cara_s",
        tok["usr_owen"],
        tag=_etag_in("search_members_owen", "mbr_cara_s"),
        csrf=csrf["usr_owen"],
        body={"role": "developer"},
    )

    # the only Owner of Billing is allowed to demote their own role: a re-grant of Ann first, so two
    # Owners exist, and then the two race: each demotes the other at once, from its own thread
    _send("members_before_regrant", "GET", members, tok["usr_olga"])
    _send(
        "ann_owner_again",
        "PATCH",
        f"{members}/mbr_ann_b",
        tok["usr_olga"],
        tag=RESULTS["ann_demoted"].get("etag"),
        csrf=csrf["usr_olga"],
        body={"role": "owner"},
    )
    _send("members_race", "GET", members, tok["usr_olga"])
    _race(
        "race",
        [
            (
                tok["usr_olga"],
                csrf["usr_olga"],
                f"{members}/mbr_ann_b",
                _etag_in("members_race", "mbr_ann_b"),
                {"role": "tech_lead"},
            ),
            (
                tok["usr_ann"],
                csrf["usr_ann"],
                f"{members}/mbr_olga_b",
                _etag_in("members_race", "mbr_olga_b"),
                {"role": "tech_lead"},
            ),
        ],
    )
    _send("members_after_race", "GET", members, tok["usr_olga"])
    owners = [
        row
        for row in ("mbr_ann_b", "mbr_olga_b")
        if _roles_of("members_after_race").get(row) == "owner"
    ]
    RESULTS["race_owners"] = owners
    winner_row = owners[0] if len(owners) == 1 else "mbr_olga_b"
    winner = "usr_ann" if winner_row == "mbr_ann_b" else "usr_olga"
    RESULTS["race_winner"] = winner
    RESULTS["race_winner_row"] = winner_row
    RESULTS["race_loser_row"] = "mbr_olga_b" if winner_row == "mbr_ann_b" else "mbr_ann_b"
    _send(
        "sole_owner_self_demote",
        "PATCH",
        f"{members}/{winner_row}",
        tok[winner],
        tag=_etag_in("members_after_race", winner_row),
        csrf=csrf[winner],
        body={"role": "tech_lead"},
    )

    _send("members_final", "GET", members, tok["usr_olga"])
    RESULTS["audit_change"] = _audit_rows("member.change_role")
