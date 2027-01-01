"""The Postgres backend of the board (027 T106), behind ``BoardStore``.

Same transitions, same optimistic concurrency as the ``dev`` backend (SQLite): every method is
today's, on the frozen tables of docs/data-model/data.sql, written as one role, ``kroker_system``.

- One transaction per call: ``pools().connection(ROLE)`` commits on success and rolls back on an
  exception, where SQLite takes its whole-file write lock (``BEGIN IMMEDIATE``).
- In place of that lock, the row that arbitrates a write is taken ``FOR UPDATE``: the task's row
  for both status writes and the evidence dedupe, the artifact's pointer row for a publish. Two
  writers that read the same ``row_version`` serialize there and the second one sees the new one.
- A task's key is the data model's one key, ``<project>:<plan_version>:<task>``; its row is
  ``system.task_state`` beside an ``agent.board_task`` row whose ``graph`` is the plan's task.
- The data store keeps no project table (the control store owns ``project``): a project exists
  here once the board holds a row for it, and its ``repo`` is empty.
- Blobs are T108's ``artifact_store()`` unless a store is given.
"""

from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..artifacts.store import ArtifactStore, artifact_store
from ..core.models import ArtifactRef
from ..stages.plan.models import DevTask
from ..storage import RolePools
from .models import (
    ArtifactMeta,
    ArtifactStatus,
    ArtifactVersion,
    Authority,
    BoardArtifact,
    BoardEvent,
    BoardStats,
    BoardTask,
    TaskEvidence,
    TaskStatus,
)
from .store import EVIDENCE_KINDS, ConflictError, NotFoundError
from .transitions import check_task_transition

ROLE = "kroker_system"
"""The board's writer: the login of kroker-light, with ALL on schema ``system`` and INSERT, UPDATE
on ``agent.board_task`` (docs/data-model/zones.md)."""

_PROJECT = re.compile(r"[^:\s]+")
_TASK = re.compile(r"[^\s]+")
_PENDING = TaskStatus.PENDING.value


def _now() -> datetime:
    return datetime.now(UTC)


def _project_key(project: str) -> str:
    if not isinstance(project, str) or not _PROJECT.fullmatch(project):
        raise ValueError(
            f"project {project!r} cannot key a task in the data store: "
            "no colon, no whitespace, not empty"
        )
    return project


def task_key(project: str, plan_version: int, task_id: str) -> str:
    """``<project>:<plan_version>:<task>``, the data model's one key for a task (data.sql: the
    first two parts hold no colon, so the id splits at its first two)."""
    _project_key(project)
    if isinstance(plan_version, bool) or not isinstance(plan_version, int) or plan_version < 0:
        raise ValueError(f"plan_version {plan_version!r} must be an integer of 0 or more")
    if not isinstance(task_id, str) or not _TASK.fullmatch(task_id):
        raise ValueError(
            f"task id {task_id!r} cannot key a task in the data store: no whitespace, not empty"
        )
    return f"{project}:{plan_version}:{task_id}"


_pools: RolePools | None = None
_pools_lock = threading.Lock()


def pools() -> RolePools:
    """The board's pools, one for the process: built by the first call, from the environment, and
    reused by every store. Built closed, so nothing connects until the first read or write."""
    global _pools
    with _pools_lock:
        if _pools is None:
            _pools = RolePools.from_env(roles=(ROLE,))
        return _pools


def check_config(environ: Mapping[str, str] | None = None) -> None:
    """The boot check: the role's DSN must be given and parse. Reading the process environment,
    it builds the pools the process will use; given a mapping, it only validates."""
    if environ is None:
        pools()
    else:
        RolePools.from_env(environ, roles=(ROLE,)).close()


def close_pools() -> None:
    """Closes the process's pools and forgets them; the next call builds fresh ones."""
    global _pools
    with _pools_lock:
        if _pools is not None:
            _pools.close()
            _pools = None


def _event(
    cur: Any,
    project: str,
    subject: str,
    actor: str,
    authority: Authority,
    from_status: str | None,
    to_status: str | None,
    detail: str = "",
) -> None:
    cur.execute(
        "INSERT INTO system.board_event(project, subject, actor, authority, from_status, to_status,"
        " at, detail) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (project, subject, actor, authority.value, from_status, to_status, _now(), detail),
    )


def _artifact(row: dict[str, Any]) -> BoardArtifact:
    return BoardArtifact(
        project=row["project"],
        key=row["key"],
        current_version=row["current_version"],
        status=ArtifactStatus(row["status"]),
    )


def _task(row: dict[str, Any]) -> BoardTask:
    """The task as the interface returns it: the engine's task id, not the data model's key."""
    return BoardTask(
        project=row["project"],
        plan_version=row["plan_version"],
        task_id=row["task_id"].split(":", 2)[2],
        run_id=row["run_id"],
        status=TaskStatus(row["status"]),
        authoritative_status=TaskStatus(row["authoritative_status"]),
        row_version=row["row_version"],
        fix_attempts=row["fix_attempts"],
        error=row["error"],
        branch=row["branch"],
        updated_at=row["updated_at"],
    )


def _row_of(meta: ArtifactMeta | None) -> tuple[object, ...]:
    """``title, kind, approved_by, soft_score, decided_at``."""
    if meta is None:
        return (None,) * 5
    return (meta.title, meta.kind, meta.approved_by, meta.soft_score, meta.decided_at)


def _stamped(meta: ArtifactMeta | None, status: ArtifactStatus) -> ArtifactMeta | None:
    """The meta as the row should record it (CR-P3-15): a CURRENT version nothing gated --
    a chip and a title, but no approval and no decision of its own -- is stamped with the
    publish time, so the gateway can show it as ``published · ‹time›``. A REJECTED version
    (a refused gate) has no decision and stays undecided; an approval, a soft score or a
    given decided_at is recorded exactly as handed in; no meta writes no stamp."""
    if (
        meta is None
        or status is not ArtifactStatus.CURRENT
        or meta.approved_by is not None
        or meta.soft_score is not None
        or meta.decided_at is not None
    ):
        return meta
    return meta.model_copy(update={"decided_at": _now()})


class PostgresBoard:
    """The board on the data store, with the methods and the behaviour of the ``dev`` backend."""

    def __init__(self, blobs: ArtifactStore | None = None) -> None:
        self._blobs = blobs if blobs is not None else artifact_store()

    def close(self) -> None:
        """Nothing to close: the pools are the process's."""

    def _read(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        with pools().connection(ROLE) as conn, conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(sql, params).fetchall()

    # ---- project -----------------------------------------------------

    def ensure_project(self, key: str, repo: str = "") -> None:
        """The key is checked, so later task keys hold; the data store keeps no project row."""
        _project_key(key)

    def list_projects(self) -> list[tuple[str, str]]:
        rows = self._read(
            "SELECT DISTINCT project FROM (SELECT project FROM system.task_state"
            " UNION SELECT project FROM system.board_artifact"
            " UNION SELECT project FROM system.board_event) AS projects ORDER BY project"
        )
        return [(row["project"], "") for row in rows]

    def get_project(self, project: str) -> tuple[str, str]:
        rows = self._read(
            "SELECT EXISTS (SELECT 1 FROM system.task_state WHERE project = %s)"
            " OR EXISTS (SELECT 1 FROM system.board_artifact WHERE project = %s)"
            " OR EXISTS (SELECT 1 FROM system.board_event WHERE project = %s) AS there",
            (project, project, project),
        )
        if not rows[0]["there"]:
            raise NotFoundError(f"no project {project!r}")
        return project, ""

    # ---- artifacts ---------------------------------------------------

    def list_artifacts(self, project: str) -> list[BoardArtifact]:
        rows = self._read(
            "SELECT project, key, current_version, status FROM system.board_artifact"
            " WHERE project = %s ORDER BY key",
            (project,),
        )
        return [_artifact(row) for row in rows]

    def publish_artifact_version(
        self,
        project: str,
        key: str,
        run_id: str,
        content: bytes,
        *,
        status: ArtifactStatus = ArtifactStatus.CURRENT,
        actor: str,
        meta: ArtifactMeta | None = None,
    ) -> tuple[ArtifactRef, int]:
        """Append a version; CURRENT moves the pointer, REJECTED records history. Idempotent
        under Temporal re-execution: the same run and the same bytes return the existing version.
        The pointer row of (project, key) arbitrates concurrent publishes of one key."""
        _project_key(project)
        sha = hashlib.sha256(content).hexdigest()
        with pools().connection(ROLE) as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "INSERT INTO system.board_artifact(project, key, current_version, status)"
                " VALUES (%s, %s, NULL, %s) ON CONFLICT (project, key) DO NOTHING",
                (project, key, status.value),
            )
            pointer = cur.execute(
                "SELECT current_version FROM system.board_artifact"
                " WHERE project = %s AND key = %s FOR UPDATE",
                (project, key),
            ).fetchone()
            assert pointer is not None
            prior = cur.execute(
                "SELECT id, sha256, uri FROM system.board_artifact_version"
                " WHERE project = %s AND key = %s AND run_id = %s AND sha256 = %s"
                " ORDER BY id LIMIT 1",
                (project, key, run_id, sha),
            ).fetchone()
            if prior is not None:
                # The pointer and the event were already moved by the first execution. An
                # approval it did not have (refused, then the same bytes passed) is filled in.
                if meta is not None:
                    cur.execute(
                        "UPDATE system.board_artifact_version"
                        " SET title = COALESCE(title, %s), kind = COALESCE(kind, %s)"
                        " WHERE id = %s",
                        (meta.title, meta.kind, prior["id"]),
                    )
                if meta is not None and (meta.approved_by or meta.soft_score is not None):
                    cur.execute(
                        "UPDATE system.board_artifact_version"
                        " SET approved_by = %s, soft_score = %s, decided_at = %s"
                        " WHERE id = %s AND approved_by IS NULL AND soft_score IS NULL",
                        (meta.approved_by, meta.soft_score, meta.decided_at, prior["id"]),
                    )
                ref = ArtifactRef(kind="board_artifact", uri=prior["uri"], sha256=prior["sha256"])
                return ref, prior["id"]
            latest = cur.execute(
                "SELECT COALESCE(MAX(n), 0) AS n FROM system.board_artifact_version"
                " WHERE project = %s AND key = %s",
                (project, key),
            ).fetchone()
            assert latest is not None
            n = latest["n"] + 1
            ref = self._blobs.put("board_artifact", run_id, f"{key}-v{n}.json", content)
            assert ref.sha256 is not None
            supersedes = pointer["current_version"] if status is ArtifactStatus.CURRENT else None
            version = cur.execute(
                "INSERT INTO system.board_artifact_version"
                "(project, key, n, run_id, sha256, uri, supersedes, created_at,"
                " title, kind, approved_by, soft_score, decided_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    project,
                    key,
                    n,
                    run_id,
                    ref.sha256,
                    ref.uri,
                    supersedes,
                    _now(),
                    *_row_of(_stamped(meta, status)),
                ),
            ).fetchone()
            assert version is not None
            if status is ArtifactStatus.CURRENT:
                cur.execute(
                    "UPDATE system.board_artifact SET current_version = %s, status = %s"
                    " WHERE project = %s AND key = %s",
                    (version["id"], ArtifactStatus.CURRENT.value, project, key),
                )
            _event(
                cur,
                project,
                f"artifact:{key}",
                actor,
                Authority.AUTHORITATIVE,
                None,
                status.value,
                detail=f"v{n} sha256={ref.sha256[:12]}",
            )
            return ref, version["id"]

    def get_artifact(self, project: str, key: str) -> BoardArtifact:
        rows = self._read(
            "SELECT project, key, current_version, status FROM system.board_artifact"
            " WHERE project = %s AND key = %s",
            (project, key),
        )
        if not rows:
            raise NotFoundError(f"no artifact {key!r} in project {project!r}")
        return _artifact(rows[0])

    def list_versions(self, project: str, key: str) -> list[ArtifactVersion]:
        rows = self._read(
            "SELECT id, project, key, n, run_id, sha256, uri, supersedes, created_at"
            " FROM system.board_artifact_version WHERE project = %s AND key = %s ORDER BY n",
            (project, key),
        )
        return [ArtifactVersion(**row) for row in rows]

    def get_version(self, project: str, version_id: int) -> ArtifactVersion:
        rows = self._read(
            "SELECT id, project, key, n, run_id, sha256, uri, supersedes, created_at"
            " FROM system.board_artifact_version WHERE project = %s AND id = %s",
            (project, version_id),
        )
        if not rows:
            raise NotFoundError(f"no version {version_id} in {project!r}")
        return ArtifactVersion(**rows[0])

    # ---- events ------------------------------------------------------

    def list_events(
        self, project: str, since: int = 0, subject: str | None = None
    ) -> list[BoardEvent]:
        sql = (
            "SELECT seq AS id, project, subject, actor, authority, from_status, to_status, at,"
            " detail FROM system.board_event WHERE project = %s AND seq > %s"
        )
        params: list[Any] = [project, since]
        if subject is not None:
            sql += " AND subject = %s"
            params.append(subject)
        rows = self._read(sql + " ORDER BY seq", params)
        return [BoardEvent(**{**row, "authority": Authority(row["authority"])}) for row in rows]

    # ---- tasks -------------------------------------------------------

    def sync_plan_tasks(
        self, project: str, plan_version: int, run_id: str, tasks: list[DevTask], *, actor: str
    ) -> int:
        """One pending row per DevTask, idempotent; returns the number of rows inserted."""
        keyed = [(task, task_key(project, plan_version, task.id)) for task in tasks]
        inserted = 0
        with pools().connection(ROLE) as conn, conn.cursor(row_factory=dict_row) as cur:
            for task, key in keyed:
                cur.execute(
                    "INSERT INTO agent.board_task(id, graph) VALUES (%s, %s)"
                    " ON CONFLICT (id) DO NOTHING",
                    (key, Jsonb(task.model_dump(mode="json"))),  # psycopg adapts no bare dict
                )
                cur.execute(
                    "INSERT INTO system.task_state(task_id, project, plan_version, run_id, status,"
                    " authoritative_status, updated_at)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (task_id) DO NOTHING",
                    (key, project, plan_version, run_id, _PENDING, _PENDING, _now()),
                )
                if cur.rowcount:
                    inserted += 1
                    _event(
                        cur,
                        project,
                        f"task:{plan_version}:{task.id}",
                        actor,
                        Authority.AUTHORITATIVE,
                        None,
                        _PENDING,
                        detail=task.title,
                    )
        return inserted

    def get_task(self, project: str, plan_version: int, task_id: str) -> BoardTask:
        rows = self._read(
            "SELECT * FROM system.task_state WHERE task_id = %s",
            (task_key(project, plan_version, task_id),),
        )
        if not rows:
            raise NotFoundError(f"no task {task_id!r} in plan {plan_version} of {project!r}")
        return _task(rows[0])

    def list_tasks(
        self,
        project: str,
        plan_version: int,
        *,
        status: TaskStatus | None = None,
        run_id: str | None = None,
    ) -> list[BoardTask]:
        sql = "SELECT * FROM system.task_state WHERE project = %s AND plan_version = %s"
        params: list[Any] = [project, plan_version]
        if status is not None:
            sql += " AND status = %s"
            params.append(status.value)
        if run_id is not None:
            sql += " AND run_id = %s"
            params.append(run_id)
        return [_task(row) for row in self._read(sql + " ORDER BY task_id", params)]

    def _locked_task(
        self, cur: Any, project: str, plan_version: int, task_id: str
    ) -> dict[str, Any]:
        """The task's row, locked for the rest of the transaction: the arbiter of a status write."""
        row = cur.execute(
            "SELECT * FROM system.task_state WHERE task_id = %s FOR UPDATE",
            (task_key(project, plan_version, task_id),),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"no task {task_id!r} in plan {plan_version} of {project!r}")
        return row

    def set_task_authoritative(
        self,
        project: str,
        plan_version: int,
        task_id: str,
        status: TaskStatus,
        *,
        actor: str,
        fix_attempts: int | None = None,
        error: str | None = None,
        branch: str | None = None,
    ) -> BoardTask:
        """Workflow write: validated against authoritative_status; idempotent on re-execution."""
        key = task_key(project, plan_version, task_id)
        with pools().connection(ROLE) as conn, conn.cursor(row_factory=dict_row) as cur:
            task = _task(self._locked_task(cur, project, plan_version, task_id))
            if task.authoritative_status == status:
                return task  # already applied; re-execution is a no-op
            check_task_transition(task.authoritative_status, status)
            updated = cur.execute(
                "UPDATE system.task_state SET status = %s, authoritative_status = %s,"
                " row_version = row_version + 1, fix_attempts = COALESCE(%s, fix_attempts),"
                " error = COALESCE(%s, error), branch = COALESCE(%s, branch), updated_at = %s"
                " WHERE task_id = %s RETURNING *",
                (status.value, status.value, fix_attempts, error, branch, _now(), key),
            ).fetchone()
            _event(
                cur,
                project,
                f"task:{plan_version}:{task_id}",
                actor,
                Authority.AUTHORITATIVE,
                task.authoritative_status.value,
                status.value,
            )
        assert updated is not None  # the row this write produced, read before the commit
        return _task(updated)

    def set_task_observational(
        self,
        project: str,
        plan_version: int,
        task_id: str,
        status: TaskStatus,
        *,
        actor: str,
        expect_row_version: int,
        detail: str = "",
    ) -> BoardTask:
        """Agent write: the live status only, against the caller's row_version."""
        with pools().connection(ROLE) as conn, conn.cursor(row_factory=dict_row) as cur:
            task = _task(self._locked_task(cur, project, plan_version, task_id))
            if task.row_version != expect_row_version:
                raise ConflictError(
                    f"row_version {expect_row_version} is stale; current is {task.row_version}"
                )
            check_task_transition(task.status, status)
            updated = cur.execute(
                "UPDATE system.task_state SET status = %s, row_version = row_version + 1,"
                " updated_at = %s WHERE task_id = %s RETURNING *",
                (status.value, _now(), task_key(project, plan_version, task_id)),
            ).fetchone()
            _event(
                cur,
                project,
                f"task:{plan_version}:{task_id}",
                actor,
                Authority.OBSERVATIONAL,
                task.status.value,
                status.value,
                detail=detail,
            )
        assert updated is not None  # the row this write produced, read before the commit
        return _task(updated)

    # ---- evidence ----------------------------------------------------

    def attach_task_evidence(
        self, project: str, plan_version: int, task_id: str, run_id: str, kind: str, content: bytes
    ) -> ArtifactRef:
        """Immutable, deduplicated on (task, run, kind, sha256). The task's row is locked around
        the lookup and the insert (the table carries no unique constraint); that locked read is
        also the 404 for an absent task."""
        if kind not in EVIDENCE_KINDS:
            raise ValueError(f"evidence kind {kind!r} not in {sorted(EVIDENCE_KINDS)}")
        sha = hashlib.sha256(content).hexdigest()
        with pools().connection(ROLE) as conn, conn.cursor(row_factory=dict_row) as cur:
            self._locked_task(cur, project, plan_version, task_id)
            prior = cur.execute(
                "SELECT sha256, uri FROM system.chain_evidence WHERE project = %s"
                " AND plan_version = %s AND task_id = %s AND run_id = %s AND kind = %s"
                " AND sha256 = %s LIMIT 1",
                (project, plan_version, task_id, run_id, kind, sha),
            ).fetchone()
            if prior is not None:
                return ArtifactRef(kind="board_evidence", uri=prior["uri"], sha256=prior["sha256"])
            ref = self._blobs.put("board_evidence", run_id, f"{task_id}-{kind}.json", content)
            cur.execute(
                "INSERT INTO system.chain_evidence(project, plan_version, task_id, run_id, kind,"
                " sha256, uri, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (project, plan_version, task_id, run_id, kind, ref.sha256, ref.uri, _now()),
            )
        return ref

    def list_evidence(self, project: str, plan_version: int, task_id: str) -> list[TaskEvidence]:
        rows = self._read(
            "SELECT id, project, plan_version, task_id, run_id, kind, sha256, uri, created_at"
            " FROM system.chain_evidence WHERE project = %s AND plan_version = %s AND task_id = %s"
            " ORDER BY id",
            (project, plan_version, task_id),
        )
        return [TaskEvidence(**row) for row in rows]

    # ---- stats -------------------------------------------------------

    def stats(self, project: str) -> BoardStats:
        """Board-owned counters only, counted by authoritative_status."""
        with pools().connection(ROLE) as conn, conn.cursor(row_factory=dict_row) as cur:
            by_status = {
                row["authoritative_status"]: row["n"]
                for row in cur.execute(
                    "SELECT authoritative_status, COUNT(*) AS n FROM system.task_state"
                    " WHERE project = %s GROUP BY authoritative_status",
                    (project,),
                ).fetchall()
            }
            agg = cur.execute(
                "SELECT COALESCE(SUM(fix_attempts), 0) AS fixes,"
                " COUNT(*) FILTER (WHERE error IS NOT NULL) AS errs,"
                " COUNT(*) FILTER (WHERE status <> authoritative_status) AS diverged"
                " FROM system.task_state WHERE project = %s",
                (project,),
            ).fetchone()
            events = cur.execute(
                "SELECT COUNT(*) AS n FROM system.board_event WHERE project = %s", (project,)
            ).fetchone()
        assert agg is not None and events is not None
        return BoardStats(
            project=project,
            tasks_by_status=by_status,
            total_fix_attempts=agg["fixes"],
            tasks_with_error=agg["errs"],
            diverged_tasks=agg["diverged"],
            event_count=events["n"],
        )
