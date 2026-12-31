"""027 T426 (CR-P3-13) probe: the board store's publish of one artifact, run in a child interpreter.

The Postgres board store keeps process-wide pools, so the rows run it in a child that the parent
starts with the store's environment (KROKER_DATA_DSN_SYSTEM, SDLC_BOARD_BACKEND=postgres). Each
step records its result or its exception in RESULTS, so a missing parameter is one step's error,
not the child's crash. The last stdout line is the JSON of RESULTS.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from typing import Any

RESULTS: dict[str, Any] = {}
PROJECT = "prj_billing_01"
KEY = "architecture"
CONTENT = b'{"overview": "one"}'


def _step(name: str, call) -> Any:
    try:
        value = call()
    except Exception as error:  # noqa: BLE001 - the step's own error is what the row reads
        RESULTS[name] = {"error": f"{type(error).__name__}: {str(error)[:300]}"}
        return None
    RESULTS[name] = {"value": value}
    return value


def _store(root: str) -> Any:
    from sdlc.artifacts.store import LocalFileStore
    from sdlc.board.store import BoardStore

    return BoardStore(blobs=LocalFileStore(root=root))


def _meta(**fields: Any) -> Any:
    from sdlc.board.activities import ArtifactMeta

    return ArtifactMeta(**fields)


def _publish(
    store: Any, run: str, meta: Any = None, content: bytes = CONTENT, key: str = KEY
) -> Any:
    from sdlc.board.models import ArtifactStatus

    kwargs: dict[str, Any] = {"status": ArtifactStatus.CURRENT, "actor": f"workflow:{run}"}
    if meta is not None:
        kwargs["meta"] = meta
    ref, version_id = store.publish_artifact_version(PROJECT, key, run, content, **kwargs)
    return version_id


def _row(version_id: int) -> dict[str, Any]:
    import psycopg

    with psycopg.connect(os.environ["KROKER_DATA_DSN_SYSTEM"]) as conn:
        found = conn.execute(
            "SELECT kind, title, approved_by, soft_score, decided_at"
            " FROM system.board_artifact_version WHERE id = %s",
            (version_id,),
        ).fetchone()
    if found is None:
        return {}
    kind, title, approved_by, soft_score, decided_at = found
    return {
        "kind": kind,
        "title": title,
        "approved_by": approved_by,
        "soft_score": soft_score,
        "decided_at": None if decided_at is None else decided_at.isoformat(),
    }


def _versions() -> int:
    import psycopg

    with psycopg.connect(os.environ["KROKER_DATA_DSN_SYSTEM"]) as conn:
        return conn.execute(
            "SELECT count(*) FROM system.board_artifact_version WHERE project = %s AND key = %s",
            (PROJECT, KEY),
        ).fetchone()[0]


def run() -> None:
    root = os.environ["T426_BLOBS"]
    when = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
    store = _step("store", lambda: _store(root))
    # the store as it is: a publish with no meta, and its re-execution, under a key of its own
    plain = _step("plain_first", lambda: _publish(store, "wf-p-1", key="plain"))
    _step("plain_again", lambda: _publish(store, "wf-p-1", key="plain"))
    RESULTS["plain"] = plain
    first = _step("first", lambda: _publish(store, "wf-e-1", _meta(kind="Spec", title="Idea")))
    again = _step(
        "again_approved",
        lambda: _publish(
            store,
            "wf-e-1",
            _meta(kind="Spec", title="Idea", approved_by="ann", decided_at=when),
        ),
    )
    if isinstance(first, int):
        _step("first_row", lambda: _row(first))
    if isinstance(first, int) and isinstance(again, int):
        _step("after_again", lambda: _row(first))
    _step(
        "overwrite",
        lambda: _publish(
            store, "wf-e-1", _meta(kind="Spec", title="Idea", approved_by="bob", decided_at=when)
        ),
    )
    _step("after_overwrite", lambda: _row(first) if isinstance(first, int) else None)
    other = _step("other_run", lambda: _publish(store, "wf-e-2", _meta(kind="Spec", title="Idea")))
    _step("versions", _versions)
    RESULTS["ids"] = {"first": first, "again": again, "other": other}


def emit() -> None:
    print(json.dumps(RESULTS, default=str))
