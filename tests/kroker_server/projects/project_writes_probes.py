"""027 T412 part 2 (CR-P3-08): the child-interpreter probes behind test_project_writes.py.

The world is projects_probes' (Owen the company Owner, Ann the tech lead of Billing, and the other
people of that store), seeded the same way. `project_writes_world` runs the happy path in order:
create (with a replay, a refused replay, a settings object and a name-only create), then update (a
name change, a clear of nulls, a settings replacement, a tech lead's write to Billing), and records
each answer in RESULTS. The kit prints RESULTS as the child's last line.

Every step runs through _call, which keeps one step's failure to that step's own answer.
"""

from __future__ import annotations

import json
from typing import Any

from projects_probes import (  # noqa: F401 - the seeded store and the HTTP helpers are its own
    BILLING,
    _all,
    _audit_models,
    _call,
    _projects,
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
SETTINGS = {
    "escalation_timeout_minutes": 45,
    "budget_increment_usd": 25,
    "swarm_idle_limit_days": 21,
    "gate_deadline_days": 10,
}


def _audit_rows(action: str) -> list[dict[str, Any]]:
    rows = _audit_models().AuditEntry.objects.scoped(_all())
    return list(
        rows.filter(action=action)
        .order_by("id")
        .values("principal", "principal_kind", "channel", "object", "project", "policy_diff")
    )


def _id_of(view: dict[str, Any]) -> str | None:
    try:
        return json.loads(view.get("text") or "null").get("id")
    except (ValueError, AttributeError):
        return None


def _count_named(name: str) -> int:
    return _projects().Project.objects.scoped(_all()).filter(name=name).count()


def project_writes_world() -> None:
    _seed_world()
    services = _services()
    owen, ann = (services._open_session(person, "/") for person in ("usr_owen", "usr_ann"))
    projects = f"{BASE}/projects"

    # create (item 2): the company Owner creates, the replay, the other body, and two shapes
    create_body = {
        "name": "Gamma",
        "goal": "Ship gamma",
        "description": "A new project",
        "colour": "#123456",
    }
    created = _send(
        "create",
        "POST",
        projects,
        owen.session_token,
        csrf=owen.csrf_token,
        key="k-create-1",
        body=create_body,
    )
    gamma = _id_of(created)
    RESULTS["gamma_id"] = gamma
    _send(
        "create_replay",
        "POST",
        projects,
        owen.session_token,
        csrf=owen.csrf_token,
        key="k-create-1",
        body=create_body,
    )
    _send(
        "create_other_body",
        "POST",
        projects,
        owen.session_token,
        csrf=owen.csrf_token,
        key="k-create-1",
        body={"name": "Other"},
    )
    epsilon = _send(
        "create_settings",
        "POST",
        projects,
        owen.session_token,
        csrf=owen.csrf_token,
        key="k-create-2",
        body={"name": "Epsilon", "settings": SETTINGS},
    )
    delta = _send(
        "create_min",
        "POST",
        projects,
        owen.session_token,
        csrf=owen.csrf_token,
        key="k-create-3",
        body={"name": "Delta"},
    )
    RESULTS["gamma_rows"] = _count_named("Gamma")

    # reads of what was created: the ETag, the creator's membership, the stored settings
    _send("gamma_get", "GET", f"{projects}/{gamma}", owen.session_token)
    _send("gamma_members", "GET", f"{projects}/{gamma}/members", owen.session_token)
    _send("epsilon_get", "GET", f"{projects}/{_id_of(epsilon)}", owen.session_token)
    _send("delta_get", "GET", f"{projects}/{_id_of(delta)}", owen.session_token)

    # update (item 3): a name change, a clear of nulls, a settings replacement; each with the tag
    # of the read or write before it
    _send(
        "patch_name",
        "PATCH",
        f"{projects}/{gamma}",
        owen.session_token,
        tag=RESULTS["gamma_get"].get("etag"),
        csrf=owen.csrf_token,
        body={"name": "Gamma 2"},
    )
    _send(
        "gamma_after_name",
        "GET",
        f"{projects}/{gamma}",
        owen.session_token,
    )
    _send(
        "patch_clear",
        "PATCH",
        f"{projects}/{gamma}",
        owen.session_token,
        tag=RESULTS["patch_name"].get("etag"),
        csrf=owen.csrf_token,
        body={"goal": None, "colour": None},
    )
    _send(
        "patch_settings",
        "PATCH",
        f"{projects}/{gamma}",
        owen.session_token,
        tag=RESULTS["patch_clear"].get("etag"),
        csrf=owen.csrf_token,
        body={"settings": SETTINGS},
    )
    _send("gamma_after_settings", "GET", f"{projects}/{gamma}", owen.session_token)
    _send("owen_projects_after", "GET", projects, owen.session_token)

    # a tech lead of Billing updates it: the project.update permission
    _send("billing_before", "GET", f"{projects}/{BILLING}", ann.session_token)
    _send(
        "ann_patch_billing",
        "PATCH",
        f"{projects}/{BILLING}",
        ann.session_token,
        tag=RESULTS["billing_before"].get("etag"),
        csrf=ann.csrf_token,
        body={"description": "Ann wrote this"},
    )

    RESULTS["audit_create"] = _audit_rows("project.create")
    RESULTS["audit_update"] = _audit_rows("project.update")
