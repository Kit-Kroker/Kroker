"""027 CR-P3-15, serving half: a publish records when it was decided, so the gateway can show it.

A CURRENT version with no approval and no soft score is published by the engine, not approved by
anyone, so it carries a decision time of its own: the publish time. The gateway lists such a row
as `published · <time>` only when decided_at is set (CR-P3-15, serving section). A REJECTED
version has no decision and keeps decided_at NULL. An approval the gate recorded keeps the time
it was given, and meta=None writes no stamp at all.

These rows run on the Postgres backend's publish. No Postgres is running here: the pool is a fake
that answers the publish's queries by their SQL prefix, and the rows read the parameters of the
version INSERT. So they check what the code writes at the SQL boundary, not what the database
stores. The Postgres columns themselves are covered by tests/platform/test_board_backends.py.

Only st01 is RED today (the publish writes NULL for a CURRENT version with no approval). st02 to
st04 guard what must not change, and pass today by design.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime

from sdlc.artifacts.store import LocalFileStore
from sdlc.board import postgres
from sdlc.board.models import ArtifactMeta, ArtifactStatus

WHEN = datetime(2026, 12, 31, 8, 0, tzinfo=UTC)


class _Cursor:
    def __init__(self, log: list[tuple[str, tuple]]) -> None:
        self._log = log
        self._answer: dict | None = None

    def execute(self, sql: str, params=()):
        text = " ".join(sql.split())
        self._log.append((text, tuple(params)))
        self._answer = _answer(text)
        return self

    def fetchone(self):
        return self._answer

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> bool:
        return False


class _Connection:
    def __init__(self, log: list[tuple[str, tuple]]) -> None:
        self._log = log

    def cursor(self, row_factory=None) -> _Cursor:
        return _Cursor(self._log)


class _Pools:
    """The board's pools, answering one fresh key with no prior versions."""

    def __init__(self) -> None:
        self.log: list[tuple[str, tuple]] = []

    @contextmanager
    def connection(self, role: str):
        yield _Connection(self.log)


def _answer(text: str) -> dict | None:
    if text.startswith("SELECT current_version FROM system.board_artifact"):
        return {"current_version": None}
    if text.startswith("SELECT COALESCE(MAX(n)"):
        return {"n": 0}
    if text.startswith("INSERT INTO system.board_artifact_version"):
        return {"id": 1}
    return None  # no prior version with this sha


def _publish(monkeypatch, tmp_path, *, status: ArtifactStatus, meta: ArtifactMeta | None):
    """Publish one version through the Postgres backend; return the five meta values written."""
    pools = _Pools()
    monkeypatch.setattr(postgres, "pools", lambda: pools)
    board = postgres.PostgresBoard(blobs=LocalFileStore(root=tmp_path))
    board.publish_artifact_version(
        "acme",
        "codebase_map",
        "run-1",
        b'{"tree_hash": "t"}',
        status=status,
        actor="engine",
        meta=meta,
    )
    inserts = [
        params
        for sql, params in pools.log
        if sql.startswith("INSERT INTO system.board_artifact_version")
    ]
    assert len(inserts) == 1, [sql for sql, _ in pools.log]
    # the last five parameters: title, kind, approved_by, soft_score, decided_at
    return inserts[0][-5:]


def test_st01_a_current_publish_with_no_approval_is_stamped_with_the_publish_time(
    monkeypatch, tmp_path
):
    before = datetime.now(UTC)
    _title, _kind, approved_by, soft_score, decided_at = _publish(
        monkeypatch,
        tmp_path,
        status=ArtifactStatus.CURRENT,
        meta=ArtifactMeta(kind="Codebase map", title="Billing export"),
    )
    after = datetime.now(UTC)
    assert approved_by is None and soft_score is None
    assert isinstance(decided_at, datetime), (
        f"decided_at is {decided_at!r}: a published version must record when it was published"
    )
    assert decided_at.tzinfo is not None
    assert before <= decided_at <= after


def test_st02_a_rejected_version_keeps_no_decision_time(monkeypatch, tmp_path):
    *_, decided_at = _publish(
        monkeypatch,
        tmp_path,
        status=ArtifactStatus.REJECTED,
        meta=ArtifactMeta(kind="Codebase map", title="Billing export"),
    )
    assert decided_at is None


def test_st03_an_approval_is_recorded_with_the_time_it_was_given(monkeypatch, tmp_path):
    _title, _kind, approved_by, soft_score, decided_at = _publish(
        monkeypatch,
        tmp_path,
        status=ArtifactStatus.CURRENT,
        meta=ArtifactMeta(
            kind="Codebase map", title="Billing export", approved_by="Ann Martin", decided_at=WHEN
        ),
    )
    assert approved_by == "Ann Martin"
    assert soft_score is None
    assert decided_at == WHEN


def test_st04_without_meta_the_five_columns_stay_null(monkeypatch, tmp_path):
    values = _publish(monkeypatch, tmp_path, status=ArtifactStatus.CURRENT, meta=None)
    assert values == (None, None, None, None, None)
