# tests/test_board_artifact_meta.py
"""027 T426: the engine's publish carries what the gateway shows (AS-RD-01, FR-RD-001).

ArtifactMeta (kind, title, approved_by, soft_score, decided_at) rides PublishArtifactInput.meta into
BoardStore.publish_artifact_version. These rows run on the dev store: the activity hands the meta to
the store, the store accepts it, a re-executed publish still answers its version, and the four new
keys publish as artifacts of their own. The Postgres columns are in tests/platform/
test_board_backends.py (k01-k03), which runs on both backends.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from sdlc.artifacts.store import LocalFileStore
from sdlc.board import activities
from sdlc.board.activities import PublishArtifactInput
from sdlc.board.models import ArtifactStatus
from sdlc.board.store import BoardStore
from sdlc.core.models import ArtifactRef


def _meta(**fields):
    """An ArtifactMeta, imported here so a missing model fails its row, not the whole module."""
    from sdlc.board.models import ArtifactMeta

    return ArtifactMeta(**fields)


WHEN = datetime(2026, 12, 31, 8, 0, tzinfo=UTC)
NEW_KEYS = ("codebase_map", "research_brief", "pull_request", "report")


@pytest.fixture
def store(tmp_path):
    s = BoardStore(db=tmp_path / "b.sqlite3", blobs=LocalFileStore(root=tmp_path / "runs"))
    s.ensure_project("proj", repo="git@example:acme/x")
    yield s
    s.close()


def test_m01_the_meta_names_kind_title_approval_and_decision_and_the_rest_default_to_none():
    meta = _meta(kind="Plan", title="Billing export", approved_by="Ann Martin", decided_at=WHEN)
    assert meta.model_dump(mode="json") == {
        "kind": "Plan",
        "title": "Billing export",
        "approved_by": "Ann Martin",
        "soft_score": None,
        "decided_at": "2026-12-31T08:00:00Z",
    }
    bare = _meta(kind="Report", title="The run")
    assert (bare.approved_by, bare.soft_score, bare.decided_at) == (None, None, None)


def test_m02_kind_and_title_are_required_because_the_chip_and_the_row_need_them():
    with pytest.raises(ValidationError):
        _meta(kind="Plan")
    with pytest.raises(ValidationError):
        _meta(title="No kind")


def test_m03_publish_input_meta_is_optional_and_round_trips_through_json():
    bare = PublishArtifactInput(
        project="proj", key="plan", run_id="run-1", content_json="{}", actor="workflow:run-1"
    )
    assert bare.meta is None
    meta = _meta(kind="Plan", title="Billing export", soft_score=0.91)
    full = PublishArtifactInput(
        project="proj", key="plan", run_id="run-1", content_json="{}", actor="workflow:run-1",
        meta=meta,
    )  # fmt: skip
    again = PublishArtifactInput.model_validate_json(full.model_dump_json())
    assert again.meta == meta


def test_m04_the_activity_hands_the_meta_to_the_store_by_keyword(monkeypatch):
    seen: list[dict[str, Any]] = []

    class FakeStore:
        def __init__(self) -> None:
            pass

        def ensure_project(self, *args: Any, **kwargs: Any) -> None:
            pass

        def publish_artifact_version(self, project, key, run_id, content, **kwargs):
            seen.append({"key": key, **kwargs})
            return ArtifactRef(kind="board_artifact", uri="file:///x", sha256="0" * 64), 7

        def close(self) -> None:
            pass

    monkeypatch.setattr(activities, "BoardStore", FakeStore)
    meta = _meta(kind="Spec", title="Billing export", approved_by="Ann", decided_at=WHEN)
    inp = PublishArtifactInput(
        project="proj", key="architecture", run_id="run-1", content_json="{}",
        actor="workflow:run-1", meta=meta,
    )  # fmt: skip
    result = asyncio.run(activities.publish_artifact_version(inp))
    assert result.version_id == 7
    assert seen == [
        {"key": "architecture", "status": ArtifactStatus.CURRENT, "actor": "workflow:run-1",
         "meta": meta},
    ]  # fmt: skip


def test_m05_a_publish_with_meta_is_accepted_by_the_dev_store_and_answers_a_version(store):
    meta = _meta(kind="Plan", title="Billing export", approved_by="Ann", decided_at=WHEN)
    ref, vid = store.publish_artifact_version(
        "proj", "plan", "run-1", b'{"tasks":[]}', actor="workflow:run-1", meta=meta
    )
    assert isinstance(vid, int)
    assert ref.sha256 is not None
    assert [v.n for v in store.list_versions("proj", "plan")] == [1]


def test_m06_a_re_executed_publish_answers_the_same_version_with_or_without_meta(store):
    _, first = store.publish_artifact_version(
        "proj", "plan", "run-1", b'{"tasks":[]}', actor="workflow:run-1"
    )
    meta = _meta(kind="Plan", title="Billing export", approved_by="Ann", decided_at=WHEN)
    _, again = store.publish_artifact_version(
        "proj", "plan", "run-1", b'{"tasks":[]}', actor="workflow:run-1", meta=meta
    )
    assert again == first
    assert [v.n for v in store.list_versions("proj", "plan")] == [1]


def test_m07_each_new_key_publishes_as_an_artifact_of_its_own(store):
    versions = {}
    for key in NEW_KEYS:
        _, versions[key] = store.publish_artifact_version(
            "proj", key, "run-1", f'{{"key":"{key}"}}'.encode(), actor="workflow:run-1"
        )
    assert len(set(versions.values())) == len(NEW_KEYS)
    for key in NEW_KEYS:
        art = store.get_artifact("proj", key)
        assert art.status is ArtifactStatus.CURRENT
        assert art.current_version == versions[key]


def test_m08_a_rejected_publish_with_meta_records_history_and_moves_no_pointer(store):
    meta = _meta(kind="Spec", title="Billing export")
    _, vid = store.publish_artifact_version(
        "proj", "architecture", "run-1", b"{}", status=ArtifactStatus.REJECTED,
        actor="workflow:run-1", meta=meta,
    )  # fmt: skip
    assert isinstance(vid, int)
    assert store.get_artifact("proj", "architecture").current_version is None
    assert [v.n for v in store.list_versions("proj", "architecture")] == [1]
