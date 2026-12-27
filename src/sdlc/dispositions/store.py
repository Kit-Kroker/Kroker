"""FR-304/FR-917 (E-50): finding-disposition persistence.

ADR-19 -- adapters, not substrate. Since 027 T107 the store has two backends
behind the ABC, chosen by SDLC_LEDGER_BACKEND at construction (the switch
lives in capability/store.py, shared by the three ledgers of T107): ``dev`` is
the E-78 board's SQLite file (SqliteFindingDispositionStore, reusing the
identity store's optimistic-concurrency discipline rather than inventing a
second scheme in the same database), and ``postgres`` is the data store
(PostgresFindingDispositionStore). BoardFindingDispositionStore is the facade
every caller builds; its name is history.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from datetime import UTC, datetime

from ..board.schema import apply_schema, connect, db_path
from ..capability.store import (
    DEV,
    POSTGRES,
    LedgerConfigError,  # noqa: F401 -- the switch's error, re-exported for callers of this store
    ledger_backend,
)
from .models import Disposition, FindingDisposition


class FindingDispositionStoreError(Exception):
    """Base for finding-disposition write rejections."""


class FindingDispositionConflictError(FindingDispositionStoreError):
    """Optimistic-concurrency failure: caller's expected_version is stale."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


_CONFLICT = (
    "registry_version for '{project}' is {current}, caller expected {expected}; "
    "reload before disposing again"
)


class FindingDispositionStore(ABC):
    @abstractmethod
    def load(self, project: str) -> list[FindingDisposition]:
        """Every live disposition for the project, sorted by (kind, key)."""

    @abstractmethod
    def registry_version(self, project: str) -> int:
        """0 for a project that has never been written."""

    @abstractmethod
    def apply(
        self,
        project: str,
        disposition: FindingDisposition,
        *,
        expected_version: int,
        actor: str,
        operation: str = "dispose",
        detail: str | None = None,
    ) -> int:
        """Upsert one disposition, keyed on (project, kind, key). Returns
        the new registry_version."""

    @abstractmethod
    def events(self, project: str, kind: str, key: str) -> list[str]:
        """Every operation recorded for this (project, kind, key), oldest
        first -- the audit trail apply() writes alongside the live row on
        every call, revision included. Read-only surface over
        finding_disposition_event, for a caller (or a test) that needs the
        history rather than just the current disposition."""


class SqliteFindingDispositionStore(FindingDispositionStore):
    """The ``dev`` backend: the E-78 board's SQLite file."""

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        self._conn = connect(db if db is not None else db_path())
        apply_schema(self._conn)

    def close(self) -> None:
        self._conn.close()

    def load(self, project: str) -> list[FindingDisposition]:
        rows = self._conn.execute(
            "SELECT kind, key, disposition, approved_by, reason, decided_at "
            "FROM finding_disposition WHERE project = ? ORDER BY kind, key",
            (project,),
        ).fetchall()
        return [
            FindingDisposition(
                kind=r[0],
                key=r[1],
                disposition=Disposition(r[2]),
                approved_by=r[3],
                reason=r[4],
                decided_at=r[5],
            )
            for r in rows
        ]

    def registry_version(self, project: str) -> int:
        row = self._conn.execute(
            "SELECT registry_version FROM finding_disposition_registry WHERE project = ?",
            (project,),
        ).fetchone()
        return row[0] if row else 0

    def apply(
        self,
        project: str,
        disposition: FindingDisposition,
        *,
        expected_version: int,
        actor: str,
        operation: str = "dispose",
        detail: str | None = None,
    ) -> int:
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            current = self.registry_version(project)
            if current != expected_version:
                raise FindingDispositionConflictError(
                    _CONFLICT.format(project=project, current=current, expected=expected_version)
                )
            self._conn.execute(
                "INSERT INTO finding_disposition_registry (project, registry_version) "
                "VALUES (?, 0) ON CONFLICT(project) DO NOTHING",
                (project,),
            )
            self._conn.execute(
                "INSERT INTO finding_disposition (project, kind, key, disposition, "
                "approved_by, reason, decided_at) VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(project, kind, key) DO UPDATE SET "
                "disposition=excluded.disposition, approved_by=excluded.approved_by, "
                "reason=excluded.reason, decided_at=excluded.decided_at",
                (
                    project,
                    disposition.kind,
                    disposition.key,
                    disposition.disposition.value,
                    disposition.approved_by,
                    disposition.reason,
                    disposition.decided_at.isoformat(),
                ),
            )
            self._conn.execute(
                "INSERT INTO finding_disposition_event (project, kind, key, actor, "
                "operation, detail, created_at) VALUES (?,?,?,?,?,?,?)",
                (
                    project,
                    disposition.kind,
                    disposition.key,
                    actor,
                    operation,
                    detail if detail is not None else disposition.disposition.value,
                    _now(),
                ),
            )
            self._conn.execute(
                "UPDATE finding_disposition_registry SET registry_version = ? WHERE project = ?",
                (expected_version + 1, project),
            )
            self._conn.execute("COMMIT")
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        return expected_version + 1

    def events(self, project: str, kind: str, key: str) -> list[str]:
        rows = self._conn.execute(
            "SELECT operation FROM finding_disposition_event WHERE project = ? AND kind = ? "
            "AND key = ? ORDER BY id",
            (project, kind, key),
        ).fetchall()
        return [r[0] for r in rows]


class PostgresFindingDispositionStore(FindingDispositionStore):
    """The ``postgres`` backend (027 T107): the frozen tables of schema ``system``,
    written as kroker_system through the board's pools. The registry row is taken
    FOR UPDATE before its version is read, so two applies with one expected_version
    serialize and the second one sees the new version."""

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        """`db` is ignored: it names the dev backend's file."""

    def close(self) -> None:
        """Nothing to close: the pools are the process's."""

    def load(self, project: str) -> list[FindingDisposition]:
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            rows = cur.execute(
                "SELECT kind, key, disposition, approved_by, reason, decided_at "
                "FROM system.finding_disposition WHERE project = %s ORDER BY kind, key",
                (project,),
            ).fetchall()
        return [
            FindingDisposition(
                kind=r[0],
                key=r[1],
                disposition=Disposition(r[2]),
                approved_by=r[3],
                reason=r[4],
                decided_at=r[5],
            )
            for r in rows
        ]

    def registry_version(self, project: str) -> int:
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            row = cur.execute(
                "SELECT registry_version FROM system.finding_disposition_registry "
                "WHERE project = %s",
                (project,),
            ).fetchone()
        return row[0] if row else 0

    def apply(
        self,
        project: str,
        disposition: FindingDisposition,
        *,
        expected_version: int,
        actor: str,
        operation: str = "dispose",
        detail: str | None = None,
    ) -> int:
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            # The registry row is the arbiter: created when absent, then locked.
            cur.execute(
                "INSERT INTO system.finding_disposition_registry (project, registry_version) "
                "VALUES (%s, 0) ON CONFLICT (project) DO NOTHING",
                (project,),
            )
            locked = cur.execute(
                "SELECT registry_version FROM system.finding_disposition_registry "
                "WHERE project = %s FOR UPDATE",
                (project,),
            ).fetchone()
            assert locked is not None  # the row was inserted above
            current = locked[0]
            if current != expected_version:
                raise FindingDispositionConflictError(
                    _CONFLICT.format(project=project, current=current, expected=expected_version)
                )
            cur.execute(
                "INSERT INTO system.finding_disposition (project, kind, key, disposition, "
                "approved_by, reason, decided_at) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (project, kind, key) DO UPDATE SET "
                "disposition = EXCLUDED.disposition, approved_by = EXCLUDED.approved_by, "
                "reason = EXCLUDED.reason, decided_at = EXCLUDED.decided_at",
                (
                    project,
                    disposition.kind,
                    disposition.key,
                    disposition.disposition.value,
                    disposition.approved_by,
                    disposition.reason,
                    disposition.decided_at,
                ),
            )
            cur.execute(
                "INSERT INTO system.finding_disposition_event (project, kind, key, actor, "
                "operation, detail, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    project,
                    disposition.kind,
                    disposition.key,
                    actor,
                    operation,
                    detail if detail is not None else disposition.disposition.value,
                    datetime.now(UTC),
                ),
            )
            cur.execute(
                "UPDATE system.finding_disposition_registry SET registry_version = %s "
                "WHERE project = %s",
                (expected_version + 1, project),
            )
        return expected_version + 1

    def events(self, project: str, kind: str, key: str) -> list[str]:
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            rows = cur.execute(
                "SELECT operation FROM system.finding_disposition_event "
                "WHERE project = %s AND kind = %s AND key = %s ORDER BY id",
                (project, kind, key),
            ).fetchall()
        return [r[0] for r in rows]


class BoardFindingDispositionStore(FindingDispositionStore):
    """The disposition ledger, on the backend the environment names (027 T107).

    Every caller builds it with ``BoardFindingDispositionStore(db=...)``; the constructor
    keeps that signature and chooses the backend itself.
    """

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        self._backend: SqliteFindingDispositionStore | PostgresFindingDispositionStore
        self._backend = (
            SqliteFindingDispositionStore(db)
            if ledger_backend() == DEV
            else PostgresFindingDispositionStore(db)
        )

    @property
    def backend(self) -> str:
        if isinstance(self._backend, SqliteFindingDispositionStore):
            return DEV
        return POSTGRES

    def close(self) -> None:
        self._backend.close()

    def load(self, project: str) -> list[FindingDisposition]:
        return self._backend.load(project)

    def registry_version(self, project: str) -> int:
        return self._backend.registry_version(project)

    def apply(
        self,
        project: str,
        disposition: FindingDisposition,
        *,
        expected_version: int,
        actor: str,
        operation: str = "dispose",
        detail: str | None = None,
    ) -> int:
        return self._backend.apply(
            project,
            disposition,
            expected_version=expected_version,
            actor=actor,
            operation=operation,
            detail=detail,
        )

    def events(self, project: str, kind: str, key: str) -> list[str]:
        return self._backend.events(project, kind, key)
