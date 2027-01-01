"""027 CR-P3-15, serving half: the gateway lists and serves what the engine publishes.

A published version has a chip and a decision time but no approval and no soft score. The
contract lists it with the status `published · <time>`, the third form beside the two of AS-RD-01
(CR-P3-15, serving section). Today the gateway's _SERVABLE filter needs an approval or a soft
score, so a published row is unlisted and unservable; and the three new keys (codebase_map,
research_brief, report) have no renderer, so a servable one answers 404 instead of Markdown.

Real Postgres as the kroker_gateway_login role, the blobs from the engine's LocalFileStore, HTTP
through Django's test client in one child interpreter (artifacts_probes.py). Rows: p01 to p03 the
list, p04 to p05 get and content of the published keys, p06 an auto-approved codebase map, which
is servable today, so its 404 isolates the missing renderer. Rows p02 (a rejected version stays
off the list) and p06's listing are guards that pass today.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from board_kit import HERE, PLANE, ROOT, SRC, IngestStub, make_keys, mint, store

from sdlc.artifacts.store import LocalFileStore
from sdlc.context.models import CodebaseMap
from sdlc.core.models import RunSummary
from sdlc.measurement import CollectionState, Measurement
from sdlc.stages.research.models import ResearchBrief
from tests.fakes.canned import CLARIFIED

pytestmark = pytest.mark.docker

BILLING = "prj_billing_01"
CREATED = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)
CHILD = """
import json, os
import artifacts_probes as probes
probes.setup()
cases = json.loads(os.environ["PUB_CASES"])
ann, ids = cases["ann"], cases["ids"]
probes.call("list_all", probes.BASE, token=ann, query={"project": cases["billing"], "kind": "All"})
for alias in ("pub_cmap", "pub_research", "pub_report", "auto_cmap"):
    probes.call(f"get_{alias}", f"{probes.BASE}/{ids[alias]}", token=ann)
for alias in ("pub_cmap", "pub_research", "pub_report"):
    probes.call(f"content_{alias}", f"{probes.BASE}/{ids[alias]}/content", token=ann)
probes.emit()
"""

CMAP_JSON = (
    CodebaseMap(
        tree_hash="a" * 64,
        commit_sha="b" * 40,
        modules_collected=Measurement(state=CollectionState.MEASURED, value=1.0),
        contracts_collected=Measurement(state=CollectionState.MEASURED, value=1.0),
        hot_spots_collected=Measurement(state=CollectionState.MEASURED, value=1.0),
        collected=Measurement(state=CollectionState.MEASURED, value=1.0),
    )
    .model_dump_json()
    .encode("utf-8")
)
RESEARCH_JSON = (
    ResearchBrief(summary="Exports are row-wise.", confidence=0.5).model_dump_json().encode("utf-8")
)
REPORT_JSON = (
    RunSummary(
        run_id="run_p3",
        mode="feature",
        outcome="done",
        terminal_stage="review",
        started_at=CREATED,
        ended_at=CREATED,
        duration_s=12.0,
    )
    .model_dump_json()
    .encode("utf-8")
)
REQ_JSON = CLARIFIED.model_dump_json().encode("utf-8")

# alias, project, key, run, kind as stored, title, approved_by, soft_score, decided_at (Z form),
# blob. A published row has no approval and no soft score; a rejected one has no decision time.
WORLD: list[tuple[Any, ...]] = [
    (
        "pub_cmap",
        BILLING,
        "codebase_map",
        "run_p1",
        "Codebase map",
        "Billing export",
        None,
        None,
        "2026-12-30T09:00:00Z",
        CMAP_JSON,
    ),  # fmt: skip
    (
        "pub_research",
        BILLING,
        "research_brief",
        "run_p2",
        "Research brief",
        "Billing export",
        None,
        None,
        "2026-12-30T10:00:00Z",
        RESEARCH_JSON,
    ),  # fmt: skip
    (
        "pub_report",
        BILLING,
        "report",
        "run_p3",
        "Report",
        "Billing export",
        None,
        None,
        "2026-12-30T11:00:00Z",
        REPORT_JSON,
    ),  # fmt: skip
    (
        "pub_req",
        BILLING,
        "requirements",
        "run_p4",
        "Requirements",
        "Billing export",
        None,
        None,
        "2026-12-30T12:00:00Z",
        REQ_JSON,
    ),  # fmt: skip
    (
        "rejected_cmap",
        BILLING,
        "codebase_map",
        "run_p5",
        "Codebase map",
        "Billing export",
        None,
        None,
        None,
        CMAP_JSON,
    ),  # fmt: skip - rejected: no decision time
    (
        "auto_cmap",
        BILLING,
        "codebase_map",
        "run_p6",
        "Codebase map",
        "Billing export",
        None,
        0.80,
        "2026-12-30T08:00:00Z",
        CMAP_JSON,
    ),  # fmt: skip - auto-approved, so servable today
]

# alias -> (chip, run, decision time) of the published rows the list must carry.
PUBLISHED = {
    "pub_req": ("Requirements", "run_p4", "2026-12-30T12:00:00Z"),
    "pub_report": ("Report", "run_p3", "2026-12-30T11:00:00Z"),
    "pub_research": ("Research brief", "run_p2", "2026-12-30T10:00:00Z"),
    "pub_cmap": ("Codebase map", "run_p1", "2026-12-30T09:00:00Z"),
}
# the rendered title and artifact key of the three keys the gateway now serves as Markdown
RENDERED = {
    "pub_cmap": ("Codebase map", "codebase_map"),
    "pub_research": ("Research brief", "research_brief"),
    "pub_report": ("Report", "report"),
}
PUBLISHED_FORM = re.compile(r"^published · \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
APPROVED_FORM = re.compile(r"^approved by .+ · \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
AUTO_FORM = re.compile(r"^auto-approved · SOFT \d\.\d{2}$")


def _seed(db: Any, root: Path) -> dict[str, int]:
    """The version rows and their blobs, as the engine writes them; returns the ids by alias."""
    blobs = LocalFileStore(root=root)
    ids: dict[str, int] = {}
    numbers: dict[tuple[str, str], int] = {}
    with db.admin() as conn:
        conn.execute("TRUNCATE system.board_artifact_version RESTART IDENTITY")
        for alias, project, key, run, kind, title, approved, soft, decided, blob in WORLD:
            n = numbers[(project, key)] = numbers.get((project, key), 0) + 1
            ref = blobs.put("board_artifact", run, f"{key}-v{n}.json", blob)
            when = (
                None if decided is None else datetime.fromisoformat(decided.replace("Z", "+00:00"))
            )
            row = conn.execute(
                "INSERT INTO system.board_artifact_version (project, key, n, run_id, sha256, uri,"
                " supersedes, created_at, title, kind, approved_by, soft_score, decided_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, NULL, %s, %s, %s, %s, %s, %s) RETURNING id",
                (project, key, n, run, ref.sha256, ref.uri, CREATED, title, kind, approved, soft,
                 when),
            ).fetchone()  # fmt: skip
            assert row is not None
            ids[alias] = row[0]
    return ids


def _child(db: Any, stub: IngestStub, keys: Any, root: Path, ids: dict[str, int]) -> dict:
    """One child interpreter on kroker_gateway's settings, the published probes in it."""
    cases = {
        "ann": mint(keys),
        "billing": BILLING,
        "ids": {alias: f"art_{value}" for alias, value in ids.items()},
    }
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)]),
        "DJANGO_SETTINGS_MODULE": "kroker_gateway.settings",
        "KROKER_DATA_DSN_GATEWAY": db.gateway_dsn(),
        "KROKER_INGEST_URL": stub.url,
        "KROKER_INGEST_TOKEN": PLANE,
        "SDLC_ARTIFACT_ROOT": str(root),
        "PUB_CASES": json.dumps(cases),
    }
    done = subprocess.run(
        [sys.executable, "-c", CHILD], env=env, capture_output=True, text=True, check=False,
        cwd=str(ROOT), timeout=300,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-1200:]
    return json.loads(done.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def keys():
    return make_keys()


@pytest.fixture(scope="module")
def stub(keys):
    with IngestStub(keys.jwks()) as running:
        yield running


@pytest.fixture(scope="module")
def db():
    with store("t426p") as running:
        yield running


@pytest.fixture(scope="module")
def world(db, stub, keys, tmp_path_factory):
    root = tmp_path_factory.mktemp("published-blobs")
    ids = _seed(db, root)
    results = _child(db, stub, keys, root, ids)
    return {"results": results, "ids": ids}


def _ok(view: dict) -> Any:
    assert view["status"] == 200, view["text"][:300]
    return view["body"]


def _served(world: dict) -> dict[str, dict[str, Any]]:
    items = _ok(world["results"]["list_all"])["items"]
    return {item["id"]: item for item in items}


# --- the list ------------------------------------------------------------------------------------


def test_p01_each_published_chip_is_listed_with_the_published_status(world):
    served = _served(world)
    for alias, (kind, run, when) in PUBLISHED.items():
        item = served.get(f"art_{world['ids'][alias]}")
        assert item is not None, f"{alias} is not listed"
        assert item["kind"] == kind, alias
        assert item["run"] == run, alias
        assert item["status"] == f"published · {when}", alias


def test_p02_a_rejected_version_is_not_listed(world):
    served = _served(world)
    assert f"art_{world['ids']['rejected_cmap']}" not in served


def test_p03_every_served_status_is_one_of_the_three_forms(world):
    statuses = [item["status"] for item in _served(world).values()]
    for status in statuses:
        assert any(form.match(status) for form in (PUBLISHED_FORM, APPROVED_FORM, AUTO_FORM)), (
            status
        )
    assert any(PUBLISHED_FORM.match(status) for status in statuses), (
        "no served row carries the published form, so the third form is not exercised"
    )


# --- get and content of the three keys -----------------------------------------------------------


@pytest.mark.parametrize("alias", sorted(RENDERED))
def test_p04_get_serves_the_published_version_as_rendered_markdown(world, alias):
    body = _ok(world["results"][f"get_{alias}"])
    chip, key = RENDERED[alias]
    assert body["status"] == f"published · {PUBLISHED[alias][2]}"
    text = body["body"]
    assert isinstance(text, str)
    assert text.startswith(f"# {chip} -- {BILLING}\n"), text[:120]
    assert f"| artifact | {key} |" in text


@pytest.mark.parametrize("alias", sorted(RENDERED))
def test_p05_content_serves_the_same_markdown_as_text(world, alias):
    res = world["results"]
    content = res[f"content_{alias}"]
    assert content["status"] == 200, content["text"][:300]
    assert content["content_type"].startswith("text/markdown"), content["content_type"]
    assert content["text"] == _ok(res[f"get_{alias}"])["body"]


def test_p06_an_auto_approved_codebase_map_serves_markdown_like_a_published_one(world):
    """The filter never needed the CR for this row, so its Markdown proves the renderer, not
    the listing change (and the listing assertion pins that it stays servable)."""
    assert f"art_{world['ids']['auto_cmap']}" in _served(world)
    body = _ok(world["results"]["get_auto_cmap"])
    assert body["body"].startswith(f"# Codebase map -- {BILLING}\n"), body.get("body", "")[:120]
