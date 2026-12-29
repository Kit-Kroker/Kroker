"""027 T408: the child-interpreter probe behind test_guard.py.

`run_plan()` reads a plan from the JSON file named by T408_PLAN_FILE: an optional seed (the
projects of the company scope, persons and memberships, written through the identity models) and an
ordered list of steps. A step is one of:

- `call`: `kroker_server.http.guard.authorize`, recorded as {"allowed": true}, or as the
  refusal's status and code (the detail is not compared: a refusal is its status and code);
- `set_role`: an UPDATE of a stored membership's role, the way a role change lands (raw SQL, so
  nothing between the update and the next call can cache it);
- `projects_of`: `kroker_server.http.guard.projects_of`, recorded as a sorted list;
- `principal_default`: the default of `Principal.automation`.

Each step's result is recorded under its id by sign_in_probes' `_record`, so an exception that a
step raises is recorded as {"error": ...} for that step alone and the other steps still run.
"""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path

from sign_in_probes import (  # noqa: F401 - the child's entry points
    RESULTS,
    _company,
    _emit,
    _models,
    _record,
    _setup,
)

__all__ = ["RESULTS", "_emit", "_setup", "run_plan"]


def _guard():
    return importlib.import_module("kroker_server.http.guard")


def _seed(seed: dict | None) -> dict | None:
    if not seed:
        return None
    from kroker_server.db.scoping import Scope

    models = _models()
    scope = Scope(_company(), frozenset(seed["projects"]))
    for person in seed["persons"]:
        models.Person.objects.create_in(
            scope,
            id=person,
            oidc_subject=f"sub-{person}",
            email=f"{person}@example.test",
            display_name=person,
        )
    for row in seed["memberships"]:
        models.Membership.objects.create_in(
            scope,
            id=row["id"],
            person=row["person"],
            project=row["project"],
            role=row["role"],
        )
    return {"persons": len(seed["persons"]), "memberships": len(seed["memberships"])}


def _call(spec: dict) -> dict:
    from kroker_server.http.problems import ApiProblem

    principal = spec["principal"]
    who = None
    if principal is not None:
        who = _guard().Principal(
            kind=principal["kind"],
            id=principal["id"],
            automation=principal.get("automation", False),
        )
    try:
        _guard().authorize(
            who,
            spec["operation"],
            project=spec["project"],
            plane=spec["plane"],
            own=spec.get("own", False),
            target_is_owner=spec.get("target_is_owner", True),
            protected=spec.get("protected", True),
        )
    except ApiProblem as problem:
        return {"status": problem.status, "code": problem.code}
    return {"allowed": True}


def _set_role(spec: dict) -> dict:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            "update membership set role = %s"
            " where company_id = %s and person = %s and project = %s",
            [spec["role"], _company(), spec["person"], spec["project"]],
        )
        return {"updated": cursor.rowcount}


def _step(step: dict):
    if "call" in step:
        return _call(step["call"])
    if "set_role" in step:
        return _set_role(step["set_role"])
    if "projects_of" in step:
        return {"projects": sorted(_guard().projects_of(step["projects_of"]))}
    if step.get("principal_default"):
        return {"automation": _guard().Principal(kind="person", id="usr_default").automation}
    raise ValueError(f"step {step.get('id')!r} has no known action")


def run_plan() -> None:
    plan = json.loads(Path(os.environ["T408_PLAN_FILE"]).read_text(encoding="utf-8"))
    _record("seed", lambda: _seed(plan.get("seed")))
    for step in plan["steps"]:
        _record(step["id"], lambda step=step: _step(step))
