"""A run's task board as a person reads and writes it (027 T420; FR-SWM-006/007/034, FR-RUN-004).

A task's column follows its life (data-model.md): a verdict, else posted evidence, else a live
claim, else open. ``diverged`` says the engine's live status is not its authoritative one. The
gateway writes a claim, its release and a title, and nothing of the system zone.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
from django.conf import settings
from psycopg.rows import dict_row

from . import idempotency, ingest
from .auth import Claims, authorize
from .http import GatewayProblem

LEASE = timedelta(minutes=20)  # FR-SWM-007
COLUMNS = ("open", "claimed", "evidence_posted", "verified", "rejected")


@contextmanager
def _store() -> Iterator[Any]:
    """A cursor in one transaction, committed if the block ends well."""
    if not settings.DATA_DSN:
        raise RuntimeError("KROKER_DATA_DSN_GATEWAY names no data store")
    with psycopg.connect(settings.DATA_DSN, row_factory=dict_row, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            yield cur


def _not_found() -> GatewayProblem:
    return GatewayProblem(404, "not_found", "Nothing of yours has that id.")


def _clean(*values: str) -> None:
    if any("\x00" in value for value in values):
        raise _not_found()


def _run(cur: Any, claims: Claims, operation: str, run_id: str) -> tuple[str, int]:
    """``(project, plan_version)`` of a run the token may see; another's answers as unknown."""
    _clean(run_id)
    row = cur.execute(
        "SELECT project, plan_version FROM system.task_state WHERE run_id = %s"
        " ORDER BY plan_version DESC, project LIMIT 1",
        (run_id,),
    ).fetchone()
    if row is None or row["project"] not in claims.projects:
        raise _not_found()
    authorize(claims, operation, project=row["project"])
    return row["project"], row["plan_version"]


def _tasks(cur: Any, run_id: str, project: str, plan: int) -> dict[str, dict[str, Any]]:
    """Engine task id to the contract's ``Task``, for the run's tasks."""
    rows = cur.execute(
        "SELECT s.task_id, s.status, s.authoritative_status, b.graph ->> 'title' AS title"
        " FROM system.task_state s LEFT JOIN agent.board_task b ON b.id = s.task_id"
        " WHERE s.run_id = %s AND s.project = %s AND s.plan_version = %s ORDER BY s.task_id",
        (run_id, project, plan),
    ).fetchall()
    keys = [row["task_id"] for row in rows]
    verdicts = {
        row["task_id"]: row["verdict"]
        for row in cur.execute(
            "SELECT DISTINCT ON (task_id) task_id, verdict FROM system.task_verdict"
            " WHERE task_id = ANY(%s) ORDER BY task_id, decided_at DESC, id DESC",
            (keys,),
        ).fetchall()
    }
    posted = {
        row["task_id"]
        for row in cur.execute(
            "SELECT DISTINCT c.task_id FROM agent.task_claim c"
            " JOIN agent.task_evidence e ON e.claim_id = c.id WHERE c.task_id = ANY(%s)",
            (keys,),
        ).fetchall()
    }
    unreleased = {
        row["task_id"]: row
        for row in cur.execute(
            "SELECT id, task_id, claimer, fencing_value, lease_expires_at, released_at"
            " FROM agent.task_claim WHERE task_id = ANY(%s) AND released_at IS NULL",
            (keys,),
        ).fetchall()
    }
    now = datetime.now(UTC)
    held = {}
    for row in rows:
        key = row["task_id"]
        claim = unreleased.get(key)
        live = claim is not None and claim["lease_expires_at"] > now
        if key in verdicts:
            column, claim = verdicts[key], None
        elif key in posted:
            column = "evidence_posted"  # it holds the task until the verdict, lease or no lease
        elif live:
            column = "claimed"
        else:
            column, claim = "open", None
        task = {
            "id": key.split(":", 2)[2],
            "title": row["title"] or "",
            "status": column,
            "claim": None if claim is None else _claim_shape(claim),
            "diverged": row["status"] != row["authoritative_status"],
        }
        held[task["id"]] = {**task, "etag": _tag(task)}
    return held


def _wire(when: datetime) -> str:
    """As the answer writes it: the ETag is of the members the caller reads."""
    return when.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _claim_shape(claim: dict[str, Any]) -> dict[str, Any]:
    released = claim["released_at"]
    return {
        "id": claim["id"],
        "claimer": claim["claimer"],
        "fencing_value": claim["fencing_value"],
        "lease_expires_at": _wire(claim["lease_expires_at"]),
        "released_at": None if released is None else _wire(released),
    }


def _tag(task: dict[str, Any]) -> str:
    canonical = json.dumps(task, sort_keys=True, separators=(",", ":"))
    return f'"{hashlib.sha256(canonical.encode("utf-8")).hexdigest()}"'


def _page(items: list[Any]) -> dict[str, Any]:
    return {"items": items, "page": {"next_cursor": None}}


# --- reads ----------------------------------------------------------------------------------------


def list_projects(claims: Claims) -> dict[str, Any]:
    """The token's projects that have a board, named by the control plane."""
    if not claims.projects:
        return {"items": []}
    authorize(claims, "board_listProjects")
    with _store() as cur:
        rows = cur.execute(
            "SELECT DISTINCT project FROM system.task_state WHERE project = ANY(%s)"
            " ORDER BY project",
            (sorted(claims.projects),),
        ).fetchall()
    ids = [row["project"] for row in rows]
    items: list[Any] = []
    for start in range(0, len(ids), 100):
        items += ingest.read("list_projects", ids[start : start + 100])["items"]
    return {"items": items}


def list_tasks(claims: Claims, run_id: str) -> dict[str, Any]:
    with _store() as cur:
        project, plan = _run(cur, claims, "board_listTasks", run_id)
        return _page(list(_tasks(cur, run_id, project, plan).values()))


def get_task(claims: Claims, run_id: str, task_id: str) -> dict[str, Any]:
    _clean(task_id)
    with _store() as cur:
        project, plan = _run(cur, claims, "board_getTask", run_id)
        task = _tasks(cur, run_id, project, plan).get(task_id)
    if task is None:
        raise _not_found()
    return task


def list_events(claims: Claims, run_id: str) -> dict[str, Any]:
    with _store() as cur:
        project, plan = _run(cur, claims, "board_listEvents", run_id)
        subjects = {f"task:{plan}:{task}": task for task in _tasks(cur, run_id, project, plan)}
        rows = cur.execute(
            "SELECT subject, actor, from_status, at FROM system.board_event"
            " WHERE project = %s AND subject = ANY(%s) ORDER BY at, seq",
            (project, list(subjects)),
        ).fetchall()
    return _page(
        [
            {
                "time": _wire(row["at"]),
                "kind": "task_added" if row["from_status"] is None else "status_changed",
                "task": subjects[row["subject"]],
                "actor": row["actor"],
            }
            for row in rows
        ]
    )


def stats(claims: Claims, run_id: str) -> dict[str, int]:
    with _store() as cur:
        project, plan = _run(cur, claims, "board_getStats", run_id)
        columns = [task["status"] for task in _tasks(cur, run_id, project, plan).values()]
    return {column: columns.count(column) for column in COLUMNS}


# --- writes ---------------------------------------------------------------------------------------


def _locked(cur: Any, key: str) -> None:
    """One writer of a task at a time, until the transaction ends."""
    if cur.execute("SELECT id FROM agent.board_task WHERE id = %s FOR UPDATE", (key,)).fetchone():
        return
    raise _not_found()


def claim_task(claims: Claims, run_id: str, task_id: str, key: str) -> dict[str, Any]:
    _clean(task_id)
    with _store() as cur:
        project, plan = _run(cur, claims, "board_claimTaskAsPerson", run_id)
        task_key = f"{project}:{plan}:{task_id}"
        if task_id not in _tasks(cur, run_id, project, plan):
            raise _not_found()

        def make() -> str:
            _locked(cur, task_key)
            task = _tasks(cur, run_id, project, plan)[task_id]  # as it is under the lock
            if task["status"] != "open":
                raise GatewayProblem(409, "task_locked", "The task is taken.")
            now = datetime.now(UTC)
            cur.execute(  # an expired lease returned the task to Open: its row is closed first
                "UPDATE agent.task_claim SET released_at = %s"
                " WHERE task_id = %s AND released_at IS NULL",
                (now, task_key),
            )
            claim_id = f"clm_{uuid.uuid4().hex}"
            cur.execute(
                "INSERT INTO agent.task_claim (id, task_id, claimer, fencing_value,"
                " lease_expires_at) SELECT %s, %s, %s, COALESCE(MAX(fencing_value), 0) + 1, %s"
                " FROM agent.task_claim WHERE task_id = %s",
                (claim_id, task_key, claims.principal_id, now + LEASE, task_key),
            )
            return claim_id

        claim_id = idempotency.run(
            cur,
            principal=claims.principal_id,
            operation="board_claimTaskAsPerson",
            key=key,
            intent=json.dumps([project, plan, run_id, task_id]),  # a replan is another task
            action=make,
        )
        claim = cur.execute(
            "SELECT id, claimer, fencing_value, lease_expires_at, released_at"
            " FROM agent.task_claim WHERE id = %s",
            (claim_id,),
        ).fetchone()
    return _claim_shape(claim)


def update_task(
    claims: Claims, run_id: str, task_id: str, if_match: str, changes: dict[str, str]
) -> dict[str, Any]:
    """A person's title, or `status` "open", which releases their own live claim."""
    _clean(task_id)
    with _store() as cur:
        project, plan = _run(cur, claims, "board_updateTaskAsPerson", run_id)
        task_key = f"{project}:{plan}:{task_id}"
        if task_id not in _tasks(cur, run_id, project, plan):
            raise _not_found()
        _locked(cur, task_key)
        task = _tasks(cur, run_id, project, plan)[task_id]
        if if_match != task["etag"]:
            raise GatewayProblem(412, "stale_if_match", "If-Match is not the task's current ETag.")
        title, status = changes.get("title"), changes.get("status")
        if title is not None and (not title.strip() or "\x00" in title):
            raise GatewayProblem(422, "validation_failed", "A title is not empty and holds no NUL.")
        if status is not None:
            if status != "open":
                raise GatewayProblem(422, "validation_failed", "A person sets a task open alone.")
            # past claimed (evidence, a verdict) the claim is the task's record: it stays
            now, released = datetime.now(UTC), 0
            if task["status"] == "claimed":
                cur.execute(
                    "UPDATE agent.task_claim SET released_at = %s WHERE task_id = %s"
                    " AND claimer = %s AND released_at IS NULL AND lease_expires_at > %s",
                    (now, task_key, claims.principal_id, now),
                )
                released = cur.rowcount
            if not released:
                raise GatewayProblem(422, "validation_failed", "You hold no claim on this task.")
        if title is not None:
            cur.execute(
                "UPDATE agent.board_task SET graph = jsonb_set(graph, '{title}',"
                " to_jsonb(%s::text)) WHERE id = %s",
                (title, task_key),
            )
        return _tasks(cur, run_id, project, plan)[task_id]
