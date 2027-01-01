"""The artifacts page's reads (027 T426; FR-RD-001/002, AS-RD-01; CR-P3-13).

A row is a published version that something passed: a person, or the policy by its score. The
contract's status line says which, so a version nothing gated has no row yet (CR-P3-15 asks for
its line). Text comes from the artifact store; the store's rows alone say what may be read.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC
from typing import Any

import psycopg
from django.conf import settings
from psycopg.rows import dict_row

from sdlc.artifacts.store import artifact_store
from sdlc.board.models import ArtifactVersion
from sdlc.board.render import MAX_RENDER_BYTES, RENDERERS, render_version_markdown
from sdlc.core.models import ArtifactRef

from .auth import Claims, authorize
from .http import GatewayProblem

# the contract's chips as the contract spells them, by the name the engine records: rows recorded
# before CR-P3-15 keep the three-space `Codebase   map` name, and new rows record the one-space
# chip. _WIRE is serving's map from a recorded name to the chip the list serves (the list filters
# on those served kinds); _STORED, its inverse, names the chips' query spellings through
# _STORED.keys() and keeps the recorded name of each chip in one place.
_STORED = {
    "Spec": "Spec",
    "Plan": "Plan",
    "Requirements": "Requirements",
    "Codebase map": "Codebase   map",
    "Pull request": "Pull request",
    "Research brief": "Research brief",
    "Report": "Report",
}
_WIRE = {recorded: chip for chip, recorded in _STORED.items()}
ALL = "All"
_log = logging.getLogger(__name__)
CHIPS = (ALL, *_STORED.keys())
_ID = re.compile(r"art_([1-9][0-9]{0,18})")
_BIGINT = 2**63 - 1
_COLUMNS = (
    "id, project, key, n, run_id, sha256, uri, supersedes, created_at,"
    " title, kind, approved_by, soft_score, decided_at"
)
# what has a status line: something passed it (an approval or the policy's
# score), or nothing gated it and the publish stamped its decision time
# (CR-P3-15). A row with no decision time has no line to show and no body
# worth serving -- a refused gate writes history, not artifacts.
_SERVABLE = "kind IS NOT NULL AND decided_at IS NOT NULL"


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


def _status(row: dict[str, Any]) -> str:
    when = row["decided_at"].astimezone(UTC).isoformat(timespec="seconds")
    if row["approved_by"]:
        return f"approved by {row['approved_by']} · {when.replace('+00:00', 'Z')}"
    if row["soft_score"] is not None:
        return f"auto-approved · SOFT {row['soft_score']:.2f}"
    # AS-RD-01's third form (CR-P3-15): a version nothing gated -- the
    # requirements, the codebase map, the research brief, the run report.
    return f"published · {when.replace('+00:00', 'Z')}"


def _summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"art_{row['id']}",
        "kind": _WIRE.get(row["kind"], row["kind"]),
        "run": row["run_id"],
        "status": _status(row),
        "title": row["title"] or "",
    }


def list_artifacts(claims: Claims, project: str, kind: str) -> dict[str, Any]:
    """One row per run and artifact, at its latest passed version, newest decision first."""
    if "\x00" in project or project not in claims.projects:
        raise _not_found()
    authorize(claims, "artifacts_listArtifacts", project=project)
    if kind not in CHIPS:
        raise GatewayProblem(422, "validation_failed", "The kind is not one of the chips.")
    with _store() as cur:
        rows = cur.execute(
            f"SELECT DISTINCT ON (run_id, key) {_COLUMNS}"  # noqa: S608 - constants alone
            f" FROM system.board_artifact_version WHERE project = %s AND {_SERVABLE}"
            " ORDER BY run_id, key, n DESC",
            (project,),
        ).fetchall()
    rows.sort(key=lambda row: (row["decided_at"], row["id"]), reverse=True)
    items = [_summary(row) for row in rows]
    if kind != ALL:
        items = [item for item in items if item["kind"] == kind]
    return {"items": items, "page": {"next_cursor": None}}


def _row(claims: Claims, operation: str, artifact_id: str) -> dict[str, Any]:
    """The passed version the id names, of a project the token reads; else it is unknown."""
    named = _ID.fullmatch(artifact_id)
    if named is None or int(named[1]) > _BIGINT:
        raise _not_found()
    with _store() as cur:
        row = cur.execute(
            f"SELECT {_COLUMNS} FROM system.board_artifact_version"  # noqa: S608 - constants
            f" WHERE id = %s AND {_SERVABLE}",
            (int(named[1]),),
        ).fetchone()
    if row is None or row["project"] not in claims.projects:
        raise _not_found()
    authorize(claims, operation, project=row["project"])
    return row


def _markdown(row: dict[str, Any]) -> str:
    """The version as a document. A blob that is gone or unreadable is this server's failure:
    a 500 that says nothing of where the blob lives."""
    key = row["key"]
    if key != "pull_request" and key not in RENDERERS:
        raise _not_found()  # no renderer for this key (every board key renders since CR-P3-15)
    try:
        return _render(key, row)
    except Exception:  # whatever the store or the renderer says stays in the log
        _log.exception("artifact version %s could not be read", row["id"])
        raise GatewayProblem(500, "internal_error", "The artifact could not be read.") from None


def _render(key: str, row: dict[str, Any]) -> str:
    ref = ArtifactRef(kind="board_artifact", uri=row["uri"], sha256=row["sha256"])
    raw = artifact_store().get(ref)
    if key == "pull_request":
        if len(raw) > MAX_RENDER_BYTES:  # the other keys' renderer caps itself
            raise ValueError("over the render cap")
        pull = json.loads(raw)
        return f"# {pull['title']}\n\n<{pull['url']}>\n\n{pull['body']}".rstrip() + "\n"
    version = ArtifactVersion(
        **{name: row[name] for name in ArtifactVersion.model_fields if name in row}
    )
    return render_version_markdown(key, raw, project=row["project"], version=version)


def artifact(claims: Claims, artifact_id: str) -> dict[str, Any]:
    row = _row(claims, "artifacts_getArtifact", artifact_id)
    return {**_summary(row), "body": _markdown(row)}


def content(claims: Claims, artifact_id: str) -> str:
    return _markdown(_row(claims, "artifacts_getArtifactContent", artifact_id))
