"""FR-913 (E-47a): identity persistence.

ADR-19 — adapters, not substrate. The ABC is the seam. Since 027 T107 the
store has two backends behind it, chosen by SDLC_LEDGER_BACKEND at
construction: ``dev`` is the E-78 board's SQLite file (SqliteIdentityStore,
the one reference implementation, reusing the board's optimistic-concurrency
discipline rather than inventing a second scheme in the same database), and
``postgres`` is the data store (PostgresIdentityStore), on the frozen tables
of schema ``system``. BoardIdentityStore is the facade every caller builds;
its name is history (it began on the board's file, and still lives there on
``dev``).

All identity SQL lives here. See board/store.py's docstring for why this is
a second SQL owner over one file rather than a violation of its rule.

The switch is shared by the three ledgers of T107 (identity, finding
dispositions, gate calibration): dispositions/store.py and
calibration/store.py import it from here.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime

from ..board.schema import apply_schema, connect, db_path
from .models import CapabilityFingerprint, CapabilityIdentity


class IdentityStoreError(Exception):
    """Base for identity write rejections."""


class IdentityConflictError(IdentityStoreError):
    """Optimistic-concurrency failure: caller's registry_version is stale.

    The caller must reload and RE-MATCH, not replay its computed
    attachments — the registry it matched against has moved.
    """


class IdentityNotFoundError(IdentityStoreError):
    """No such project or bc_id."""


# ---- the switch (027 T107), shared by the three ledgers ---------------------------


BACKEND_ENV = "SDLC_LEDGER_BACKEND"
DEV = "dev"
POSTGRES = "postgres"


class LedgerConfigError(ValueError):
    """The environment names no ledger backend this program knows."""


def ledger_backend(environ: Mapping[str, str] | None = None) -> str:
    """``dev`` (the board's SQLite file) unless SDLC_LEDGER_BACKEND says ``postgres``; anything
    else is refused."""
    source = os.environ if environ is None else environ
    value = source.get(BACKEND_ENV, "").strip()
    if not value or value == DEV:
        return DEV
    if value == POSTGRES:
        return POSTGRES
    raise LedgerConfigError(
        f"{BACKEND_ENV}={value!r} is not a backend this program knows: {DEV} or {POSTGRES}"
    )


def check_ledger_config(environ: Mapping[str, str] | None = None) -> None:
    """What a worker calls at boot: the backend's name and, for postgres, the DSN of the role the
    ledgers are written as. The pools are built closed or a ValueError names the variable;
    nothing connects."""
    if ledger_backend(environ) == POSTGRES:
        from ..board.postgres import check_config

        check_config(environ)


# ---- the interface -----------------------------------------------------------------


def _now() -> str:
    return datetime.now(UTC).isoformat()


_CONFLICT = (
    "registry_version for '{project}' is {current}, caller expected {expected}; "
    "reload and re-match (do not replay computed attachments)"
)
_FOREIGN_ROW = "row {bc_id} carries project='{row_project}' but apply() was called for '{project}'"


class CapabilityIdentityStore(ABC):
    @abstractmethod
    def load(self, project: str) -> list[CapabilityIdentity]:
        """Every row for the project, sorted by bc_id. Includes retired rows
        (they are match candidates) and merged rows (callers exclude them)."""

    @abstractmethod
    def registry_version(self, project: str) -> int:
        """0 for a project that has never been written."""

    @abstractmethod
    def apply(
        self,
        project: str,
        rows: Sequence[CapabilityIdentity],
        *,
        expected_version: int,
        actor: str = "system",
        operation: str = "resolve",
        detail: str | None = None,
    ) -> int:
        """Upsert rows in one transaction. Returns the new registry_version.

        `detail` overrides the per-row event detail (which otherwise records
        row.status.value); a correction passes its human reason here so the
        calibration signal the contracts claim to retain is actually kept."""

    @abstractmethod
    def allocator(self, project: str) -> Callable[[], str]:
        """A fresh `BC-NNN` minter. Never returns an id that has ever been
        allocated for this project, retired or not — invariant 1."""

    @abstractmethod
    def events(self, project: str, bc_id: str) -> list[str]:
        """The detail of every event recorded for this (project, bc_id), oldest
        first -- the audit trail apply() writes on every call. The read surface
        for what a correction promised to retain (027 T107)."""


def _max_ordinal(rows: Sequence[CapabilityIdentity]) -> int:
    """Highest numeric suffix in this batch. next_ordinal only ever moves
    forward (MAX in the UPDATE), so a retired id is never handed out again."""
    best = 0
    for r in rows:
        _, _, suffix = r.bc_id.partition("-")
        if suffix.isdigit():
            best = max(best, int(suffix))
    return best


class SqliteIdentityStore(CapabilityIdentityStore):
    """The ``dev`` backend: the E-78 board's SQLite file."""

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        self._conn = connect(db if db is not None else db_path())
        apply_schema(self._conn)

    def close(self) -> None:
        self._conn.close()

    def load(self, project: str) -> list[CapabilityIdentity]:
        rows = self._conn.execute(
            "SELECT bc_id, first_seen_run, status, retired_reason, "
            "merged_into, derived_from, fingerprint "
            "FROM capability_identity WHERE project = ? ORDER BY bc_id",
            (project,),
        ).fetchall()
        return [
            CapabilityIdentity(
                bc_id=r[0],
                project=project,
                first_seen_run=r[1],
                status=r[2],
                retired_reason=r[3],
                merged_into=r[4],
                derived_from=r[5],
                fingerprint=CapabilityFingerprint.model_validate_json(r[6]),
            )
            for r in rows
        ]

    def registry_version(self, project: str) -> int:
        row = self._conn.execute(
            "SELECT registry_version FROM capability_registry WHERE project = ?", (project,)
        ).fetchone()
        return row[0] if row else 0

    def apply(
        self,
        project: str,
        rows: Sequence[CapabilityIdentity],
        *,
        expected_version: int,
        actor: str = "system",
        operation: str = "resolve",
        detail: str | None = None,
    ) -> int:
        # BEGIN IMMEDIATE takes the write lock up front (mirroring
        # board/store.py's _Tx), so the version read and the row writes are
        # one atomic transaction. connect() uses isolation_level=None, so the
        # plain `with conn:` context manager would NOT group these -- each
        # statement would autocommit and the optimistic check would race.
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            current = self.registry_version(project)
            if current != expected_version:
                raise IdentityConflictError(
                    _CONFLICT.format(project=project, current=current, expected=expected_version)
                )
            self._conn.execute(
                "INSERT INTO capability_registry (project, registry_version, "
                "next_ordinal) VALUES (?, 0, 1) "
                "ON CONFLICT(project) DO NOTHING",
                (project,),
            )
            for row in rows:
                if row.project != project:
                    # apply() writes under the `project` argument, not
                    # row.project; without this guard a row built for one
                    # project lands in another silently, and load() rebrands
                    # it with the argument project so the mismatch is then
                    # unobservable. Per-project isolation cannot survive that.
                    raise IdentityStoreError(
                        _FOREIGN_ROW.format(
                            bc_id=row.bc_id, row_project=row.project, project=project
                        )
                    )
                self._conn.execute(
                    "INSERT INTO capability_identity (project, bc_id, "
                    "first_seen_run, status, retired_reason, merged_into, "
                    "derived_from, fingerprint, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(project, bc_id) DO UPDATE SET "
                    "status=excluded.status, "
                    "retired_reason=excluded.retired_reason, "
                    "merged_into=excluded.merged_into, "
                    "derived_from=excluded.derived_from, "
                    "fingerprint=excluded.fingerprint, "
                    "updated_at=excluded.updated_at",
                    (
                        project,
                        row.bc_id,
                        row.first_seen_run,
                        row.status.value,
                        row.retired_reason.value if row.retired_reason else None,
                        row.merged_into,
                        row.derived_from,
                        row.fingerprint.model_dump_json(),
                        _now(),
                    ),
                )
                self._conn.execute(
                    "INSERT INTO capability_event (project, bc_id, actor, "
                    "operation, detail, created_at) VALUES (?,?,?,?,?,?)",
                    (
                        project,
                        row.bc_id,
                        actor,
                        operation,
                        detail if detail is not None else row.status.value,
                        _now(),
                    ),
                )
            self._conn.execute(
                "UPDATE capability_registry SET registry_version = ?, "
                "next_ordinal = MAX(next_ordinal, ?) WHERE project = ?",
                (expected_version + 1, _max_ordinal(rows) + 1, project),
            )
            self._conn.execute("COMMIT")
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        return expected_version + 1

    def allocator(self, project: str) -> Callable[[], str]:
        # Ensure the registry row exists so the mint-time UPDATE has a row to
        # advance. (apply() does the same insert inside its own transaction;
        # this is idempotent and covers the resolve() path, which mints before
        # any apply.)
        self._conn.execute(
            "INSERT INTO capability_registry (project, registry_version, "
            "next_ordinal) VALUES (?, 0, 1) "
            "ON CONFLICT(project) DO NOTHING",
            (project,),
        )

        def _allocate() -> str:
            # Reserve the ordinal AT MINT TIME, atomically. The never-reuse
            # invariant (an id is never handed to a second capability) cannot
            # rest on the caller persisting minted rows: resolve() returns ids
            # inside IdentityAttachment objects, not as CapabilityIdentity
            # rows, so a caller that persists only the matched/retired set
            # would leave next_ordinal unmoved and remint the same ids next
            # run. Advancing the counter here on every call means a
            # minted-but-unpersisted id is burned (a gap), never reused --
            # which is what invariant 1 actually requires.
            advanced = self._conn.execute(
                "UPDATE capability_registry SET next_ordinal = next_ordinal + 1 "
                "WHERE project = ? RETURNING next_ordinal",
                (project,),
            ).fetchone()
            return f"BC-{advanced[0] - 1:03d}"

        return _allocate

    def events(self, project: str, bc_id: str) -> list[str]:
        rows = self._conn.execute(
            "SELECT detail FROM capability_event WHERE project = ? AND bc_id = ? ORDER BY id",
            (project, bc_id),
        ).fetchall()
        return [r[0] for r in rows]


class PostgresIdentityStore(CapabilityIdentityStore):
    """The ``postgres`` backend (027 T107): the frozen tables of schema ``system``,
    written as kroker_system through the board's pools. One transaction per call,
    where the dev backend takes SQLite's whole-file write lock; the registry row
    is taken FOR UPDATE, so two applies with one expected_version serialize and
    the second one sees the new version."""

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        """`db` is ignored: it names the dev backend's file."""

    def close(self) -> None:
        """Nothing to close: the pools are the process's."""

    def load(self, project: str) -> list[CapabilityIdentity]:
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            rows = cur.execute(
                "SELECT bc_id, first_seen_run, status, retired_reason, merged_into, "
                "derived_from, fingerprint FROM system.capability_identity "
                "WHERE project = %s ORDER BY bc_id",
                (project,),
            ).fetchall()
        return [
            CapabilityIdentity(
                bc_id=r[0],
                project=project,
                first_seen_run=r[1],
                status=r[2],
                retired_reason=r[3],
                merged_into=r[4],
                derived_from=r[5],
                fingerprint=CapabilityFingerprint.model_validate_json(r[6]),
            )
            for r in rows
        ]

    def registry_version(self, project: str) -> int:
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            row = cur.execute(
                "SELECT registry_version FROM system.capability_registry WHERE project = %s",
                (project,),
            ).fetchone()
        return row[0] if row else 0

    def apply(
        self,
        project: str,
        rows: Sequence[CapabilityIdentity],
        *,
        expected_version: int,
        actor: str = "system",
        operation: str = "resolve",
        detail: str | None = None,
    ) -> int:
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            # The registry row is the arbiter: created when absent, then locked.
            cur.execute(
                "INSERT INTO system.capability_registry (project, registry_version, "
                "next_ordinal) VALUES (%s, 0, 1) ON CONFLICT (project) DO NOTHING",
                (project,),
            )
            locked = cur.execute(
                "SELECT registry_version FROM system.capability_registry "
                "WHERE project = %s FOR UPDATE",
                (project,),
            ).fetchone()
            assert locked is not None  # the row was inserted above
            current = locked[0]
            if current != expected_version:
                raise IdentityConflictError(
                    _CONFLICT.format(project=project, current=current, expected=expected_version)
                )
            at = datetime.now(UTC)
            for row in rows:
                if row.project != project:
                    raise IdentityStoreError(
                        _FOREIGN_ROW.format(
                            bc_id=row.bc_id, row_project=row.project, project=project
                        )
                    )
                cur.execute(
                    "INSERT INTO system.capability_identity (project, bc_id, first_seen_run, "
                    "status, retired_reason, merged_into, derived_from, fingerprint, updated_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT (project, bc_id) DO UPDATE SET "
                    "status = EXCLUDED.status, retired_reason = EXCLUDED.retired_reason, "
                    "merged_into = EXCLUDED.merged_into, derived_from = EXCLUDED.derived_from, "
                    "fingerprint = EXCLUDED.fingerprint, updated_at = EXCLUDED.updated_at",
                    (
                        project,
                        row.bc_id,
                        row.first_seen_run,
                        row.status.value,
                        row.retired_reason.value if row.retired_reason else None,
                        row.merged_into,
                        row.derived_from,
                        row.fingerprint.model_dump_json(),
                        at,
                    ),
                )
                cur.execute(
                    "INSERT INTO system.capability_event (project, bc_id, actor, operation, "
                    "detail, created_at) VALUES (%s,%s,%s,%s,%s,%s)",
                    (
                        project,
                        row.bc_id,
                        actor,
                        operation,
                        detail if detail is not None else row.status.value,
                        at,
                    ),
                )
            cur.execute(
                "UPDATE system.capability_registry SET registry_version = %s, "
                "next_ordinal = GREATEST(next_ordinal, %s) WHERE project = %s",
                (expected_version + 1, _max_ordinal(rows) + 1, project),
            )
        return expected_version + 1

    def allocator(self, project: str) -> Callable[[], str]:
        from ..board.postgres import ROLE, pools

        def _allocate() -> str:
            # One transaction per mint: the row's UPDATE takes the lock, so
            # concurrent mints of one project read next_ordinal in turn.
            with pools().connection(ROLE) as conn, conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO system.capability_registry (project, registry_version, "
                    "next_ordinal) VALUES (%s, 0, 1) ON CONFLICT (project) DO NOTHING",
                    (project,),
                )
                advanced = cur.execute(
                    "UPDATE system.capability_registry SET next_ordinal = next_ordinal + 1 "
                    "WHERE project = %s RETURNING next_ordinal",
                    (project,),
                ).fetchone()
                assert advanced is not None  # the row was inserted above
                ordinal = advanced[0]
            return f"BC-{ordinal - 1:03d}"

        return _allocate

    def events(self, project: str, bc_id: str) -> list[str]:
        from ..board.postgres import ROLE, pools

        with pools().connection(ROLE) as conn, conn.cursor() as cur:
            rows = cur.execute(
                "SELECT detail FROM system.capability_event "
                "WHERE project = %s AND bc_id = %s ORDER BY id",
                (project, bc_id),
            ).fetchall()
        return [r[0] for r in rows]


class BoardIdentityStore(CapabilityIdentityStore):
    """The identity ledger, on the backend the environment names (027 T107).

    Every caller builds it with ``BoardIdentityStore(db=...)``; the constructor keeps that
    signature and chooses the backend itself.
    """

    def __init__(self, db: str | os.PathLike | None = None) -> None:
        self._backend: SqliteIdentityStore | PostgresIdentityStore
        self._backend = (
            SqliteIdentityStore(db) if ledger_backend() == DEV else PostgresIdentityStore(db)
        )

    @property
    def backend(self) -> str:
        return DEV if isinstance(self._backend, SqliteIdentityStore) else POSTGRES

    def close(self) -> None:
        self._backend.close()

    def load(self, project: str) -> list[CapabilityIdentity]:
        return self._backend.load(project)

    def registry_version(self, project: str) -> int:
        return self._backend.registry_version(project)

    def apply(
        self,
        project: str,
        rows: Sequence[CapabilityIdentity],
        *,
        expected_version: int,
        actor: str = "system",
        operation: str = "resolve",
        detail: str | None = None,
    ) -> int:
        return self._backend.apply(
            project,
            rows,
            expected_version=expected_version,
            actor=actor,
            operation=operation,
            detail=detail,
        )

    def allocator(self, project: str) -> Callable[[], str]:
        return self._backend.allocator(project)

    def events(self, project: str, bc_id: str) -> list[str]:
        return self._backend.events(project, bc_id)
