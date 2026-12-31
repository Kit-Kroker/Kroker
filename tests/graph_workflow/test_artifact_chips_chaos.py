"""027 T426 (CR-P3-13) chaos, engine: ArtifactMeta on the publish, its replay, and the report.

Contract: .workspace/tmp/be4/t426/contract.md, engine section. Rows:
- m: ArtifactMeta holds the approval fields (kind, title, approved_by, soft_score, decided_at);
  an old history's PublishArtifactInput (no meta) reads meta as None;
- s: the dev (SQLite) store takes meta and may ignore it: a publish with meta is not a crash;
- r: the report publish (retro) is best-effort: its failure is caught and never raised;
- d: the Postgres store's re-publish of one run's bytes returns the prior version and fills the
  approval fields it lacked, never overwrites one already set, and a same-bytes publish from another
  run is a new version. These run in a child interpreter (artifact_chips_probes), docker-marked.

Rows that need the new names fail on those names. Rows that pass today pin the behaviour that must
keep holding.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests" / "kroker_server"))  # the shared control_db fixture
SRC = REPO / "src"
HERE = Path(__file__).resolve().parent
PROBES = "artifact_chips_probes"
PROJECT = "prj_billing_01"
KEY = "architecture"
CONTENT = b'{"overview": "one"}'
REPORT_KEY = "report"


def _meta(**fields):
    from sdlc.board.activities import ArtifactMeta

    return ArtifactMeta(**fields)


# --- m: the meta and its replay -----------------------------------------------------------------


def test_m01_artifact_meta_holds_the_approval_fields_and_defaults_them_to_none():
    meta = _meta(kind="Spec", title="Idea")  # precondition: kind and title are given
    assert meta.approved_by is None and meta.soft_score is None and meta.decided_at is None
    full = _meta(
        kind="Plan",
        title="Idea",
        approved_by="ann",
        soft_score=0.87,
        decided_at=datetime(2026, 12, 30, 10, tzinfo=UTC),
    )
    assert full.soft_score == 0.87 and full.approved_by == "ann"


def test_m02_an_old_history_publish_input_with_no_meta_reads_meta_as_none():
    from sdlc.board.activities import PublishArtifactInput
    from sdlc.board.models import ArtifactStatus

    old = PublishArtifactInput(
        project=PROJECT,
        key=KEY,
        run_id="wf-old-1",
        content_json="{}",
        actor="workflow:wf-old-1",
        status=ArtifactStatus.CURRENT,
    )
    assert getattr(old, "meta", "MISSING") is None, "PublishArtifactInput.meta is not None"


def test_m03_artifact_meta_refuses_an_unknown_field():
    _meta(kind="Spec", title="Idea")  # precondition: the model takes the contract's fields
    with pytest.raises(ValueError):
        _meta(kind="Spec", title="Idea", surprise=1)


# --- s: the dev store -----------------------------------------------------------------------------


def test_s01_the_sqlite_store_takes_meta_and_may_ignore_it(tmp_path, monkeypatch):
    from sdlc.artifacts.store import LocalFileStore
    from sdlc.board.models import ArtifactStatus
    from sdlc.board.store import BoardStore

    monkeypatch.setenv("SDLC_BOARD_BACKEND", "dev")
    monkeypatch.delenv("KROKER_DATA_DSN_SYSTEM", raising=False)
    store = BoardStore(db=tmp_path / "board.sqlite3", blobs=LocalFileStore(root=tmp_path / "b"))
    _, first = store.publish_artifact_version(
        PROJECT, KEY, "wf-s-1", CONTENT, status=ArtifactStatus.CURRENT, actor="workflow:wf-s-1"
    )  # precondition: the publish without meta works
    _, second = store.publish_artifact_version(
        PROJECT,
        KEY,
        "wf-s-2",
        CONTENT,
        status=ArtifactStatus.CURRENT,
        actor="workflow:wf-s-2",
        meta=_meta(kind="Spec", title="Idea", approved_by="ann"),
    )
    assert second != first


# --- r: the report is best-effort ----------------------------------------------------------------


def _report_publishes() -> list[tuple[Path, ast.Call, ast.Try | None]]:
    found = []
    for path in sorted((SRC / "sdlc").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_board_publish"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and node.args[1].value == REPORT_KEY
            ):
                enclosing: ast.AST = node
                guard = None
                while enclosing in parents:
                    enclosing = parents[enclosing]
                    if isinstance(enclosing, ast.Try):
                        guard = enclosing
                        break
                found.append((path, node, guard))
    return found


def test_r01_the_report_is_published_at_retro_as_a_board_artifact():
    from sdlc.board import activities

    assert hasattr(activities, "publish_artifact_version")  # precondition: the activity exists
    sites = _report_publishes()
    assert sites, "no report publish in src/sdlc"


def test_r02_a_failing_report_publish_is_caught_and_never_re_raised():
    sites = _report_publishes()
    assert sites, "no report publish in src/sdlc"  # precondition
    for path, _call, guard in sites:
        assert guard is not None, f"the report publish in {path.name} is not in a try"
        raises = [n for h in guard.handlers for n in ast.walk(h) if isinstance(n, ast.Raise)]
        assert not raises, f"the report publish's except in {path.name} re-raises"


# --- d: the Postgres store's re-publish (docker) -------------------------------------------------


@pytest.fixture(scope="module")
def store_world(tmp_path_factory):
    pytest.importorskip("psycopg")
    from control_db import control_database  # noqa: E402

    blobs = tmp_path_factory.mktemp("blobs")
    with control_database() as info:
        import psycopg

        base = f"127.0.0.1:{info['port']}/data"
        with psycopg.connect(
            f"postgresql://postgres:{info['password']}@{base}", autocommit=True
        ) as conn:
            conn.execute(
                "CREATE ROLE kroker_system_login LOGIN PASSWORD 'sys-chaos' IN ROLE kroker_system"
            )
        environment = {
            **{k: v for k, v in os.environ.items() if not k.startswith(("KROKER_", "SDLC_"))},
            "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)]),
            "KROKER_DATA_DSN_SYSTEM": f"postgresql://kroker_system_login:sys-chaos@{base}",
            "SDLC_BOARD_BACKEND": "postgres",
            "T426_BLOBS": str(blobs),
        }
        done = subprocess.run(
            [sys.executable, "-c", f"import {PROBES} as p; p.run(); p.emit()"],
            cwd=REPO,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
        lines = done.stdout.strip().splitlines()
        if done.returncode != 0 or not lines:
            pytest.fail(f"the store probe crashed:\n{done.stderr[-1500:]}", pytrace=False)
        import json

        yield json.loads(lines[-1])


def _value(world: dict, step: str):
    outcome = world[step]
    if "error" in outcome:
        pytest.fail(f"{step} failed: {outcome['error']}", pytrace=False)
    return outcome["value"]


@pytest.mark.docker
def test_d00_the_store_is_idempotent_with_no_meta_as_it_is_today(store_world):
    plain = _value(store_world, "plain_first")
    assert _value(store_world, "plain_again") == plain, "a re-execution made a new version"


@pytest.mark.docker
def test_d01_a_republish_with_the_same_run_and_bytes_fills_the_approval_it_lacked(store_world):
    _value(store_world, "first")  # precondition: the first publish works
    again = _value(store_world, "again_approved")
    assert again == store_world["ids"]["first"], "the re-publish made a new version"
    row = _value(store_world, "after_again")
    assert row["approved_by"] == "ann" and row["decided_at"] is not None, row


@pytest.mark.docker
def test_d02_a_republish_never_overwrites_an_approval_already_set(store_world):
    _value(store_world, "first")
    row = _value(store_world, "after_overwrite")
    assert row["approved_by"] == "ann", f"the approval was overwritten: {row}"
    overwrite = _value(store_world, "overwrite")
    assert overwrite == store_world["ids"]["first"], overwrite


@pytest.mark.docker
def test_d03_the_same_bytes_from_another_run_are_a_new_version(store_world):
    first = _value(store_world, "first")
    other = _value(store_world, "other_run")
    assert other != first, "another run's publish reused the first run's version"
    assert _value(store_world, "versions") == 2
