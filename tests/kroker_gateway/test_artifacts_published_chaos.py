"""027 CR-P3-15, serving half, chaos: which rows the gateway lists and serves as published.

The happy rows (test_artifacts_published.py) pin the three status forms and the keys' Markdown.
These rows pin the serving rule itself, the one the CR-P3-15 change will rewrite: a row is servable
when its kind is set, decided_at is set, and it has an approval or a soft score. The decision time
is the rule's anchor, so a row without one never serves, and an approval is not checked against
created_at.

Real Postgres as kroker_gateway_login, blobs from the engine's LocalFileStore, HTTP through Django's
test client in one child interpreter (artifacts_probes.py). Each row copies the premise first, the
same row shape the happy rows list, and then mutates one field.

Outcomes today, stated per row in its docstring: cg01 is RED at premise (a published row with a
decision time is not listed yet). cg02 and cg03 are guards: the present SQL already excludes a row
without decided_at and already serves an approval whatever its date, so they pass, and they exist
so the rewrite cannot loosen the rule. cg04 is a guard at the served-list boundary, as explained in
its docstring.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import timedelta
from typing import Any

import pytest
import test_artifacts_published as published
from board_kit import HERE, PLANE, ROOT, SRC, IngestStub, make_keys, mint, store

from sdlc.artifacts.store import LocalFileStore

pytestmark = pytest.mark.docker

BILLING = published.BILLING
CREATED = published.CREATED
REQ = published.REQ_JSON  # requirements has a renderer today; a codebase map's get is a 404
STAMPED = published.CREATED.replace(hour=9)  # 2026-12-30T09:00Z, a decision time of its own
PREDATED = CREATED - timedelta(days=1)  # an approval dated before the version was created

# alias, run, title, approved_by, soft_score, decided_at. Every row is a requirements version.
ROWS: list[tuple[str, str, str, str | None, float | None, Any]] = [
    ("stamped", "run_c1", "Billing export", None, None, STAMPED),  # published twin: the premise
    ("undecided", "run_c2", "Billing export", None, None, None),  # no decision time
    ("approved_dated", "run_c3", "Billing export", "Ann Martin", None, STAMPED),  # approval twin
    ("approved_undated", "run_c4", "Billing export", "Ann Martin", None, None),  # approval, no time
    ("predated", "run_c5", "Billing export", "Ann Martin", None, PREDATED),  # time before created
]
ALIASES = tuple(row[0] for row in ROWS)
CHILD = """
import json, os
import artifacts_probes as probes
probes.setup()
cases = json.loads(os.environ["PUB_CASES"])
ann, ids = cases["ann"], cases["ids"]
probes.call("list_all", probes.BASE, token=ann, query={"project": cases["billing"], "kind": "All"})
for alias in cases["aliases"]:
    probes.call(f"get_{alias}", f"{probes.BASE}/{ids[alias]}", token=ann)
probes.emit()
"""
INSERT = (
    "INSERT INTO system.board_artifact_version (project, key, n, run_id, sha256, uri,"
    " supersedes, created_at, title, kind, approved_by, soft_score, decided_at)"
    " VALUES (%s, %s, %s, %s, %s, %s, NULL, %s, %s, %s, %s, %s, %s) RETURNING id"
)


def _seed(db: Any, root) -> dict[str, int]:
    """The version rows as the engine writes them, one requirements version per run."""
    blobs = LocalFileStore(root=root)
    ids: dict[str, int] = {}
    with db.admin() as conn:
        conn.execute("TRUNCATE system.board_artifact_version RESTART IDENTITY")
        for n, (alias, run, title, approved, soft, decided) in enumerate(ROWS, start=1):
            ref = blobs.put("board_artifact", run, f"requirements-v{n}.json", REQ)
            row = conn.execute(
                INSERT,
                (BILLING, "requirements", n, run, ref.sha256, ref.uri, CREATED, title,
                 "Requirements", approved, soft, decided),
            ).fetchone()  # fmt: skip
            assert row is not None
            ids[alias] = row[0]
    return ids


def _child(db: Any, stub: IngestStub, keys: Any, root, ids: dict[str, int]) -> dict:
    cases = {
        "ann": mint(keys),
        "billing": BILLING,
        "ids": {alias: f"art_{value}" for alias, value in ids.items()},
        "aliases": list(ALIASES),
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
    with store("t426pc") as running:
        yield running


@pytest.fixture(scope="module")
def world(db, stub, keys, tmp_path_factory):
    root = tmp_path_factory.mktemp("published-chaos-blobs")
    ids = _seed(db, root)
    return {"results": _child(db, stub, keys, root, ids), "ids": ids}


def _listed(world: dict) -> dict[str, dict[str, Any]]:
    view = world["results"]["list_all"]
    assert view["status"] == 200, view["text"][:300]
    return {item["id"]: item for item in view["body"]["items"]}


def _id(world: dict, alias: str) -> str:
    return f"art_{world['ids'][alias]}"


# --- the serving rule: a decision time is the anchor ---------------------------------------------


def test_cg01_an_undecided_row_never_serves_though_its_kind_and_title_are_set(world):
    """RED at premise today: the listed published twin (same row, decided_at set) is not listed.
    Mutation, once the premise holds: the undecided row stays off the list and answers 404."""
    listed = _listed(world)
    assert _id(world, "stamped") in listed, "premise: a published row with decided_at is not listed"
    assert listed[_id(world, "stamped")]["status"] == f"published · {STAMPED:%Y-%m-%dT%H:%M:%SZ}"
    assert _id(world, "undecided") not in listed, "an undecided row is listed"
    assert world["results"]["get_undecided"]["status"] == 404


def test_cg02_an_approval_with_no_decision_time_does_not_serve(world):
    """Guard, passes today: the servable filter needs decided_at, so the approved but undated row
    is excluded. Premise: the dated approval twin is listed with its approved status."""
    listed = _listed(world)
    assert _id(world, "approved_dated") in listed, "premise: the dated approval is not listed"
    assert listed[_id(world, "approved_dated")]["status"].startswith("approved by Ann Martin · ")
    assert _id(world, "approved_undated") not in listed, "an approval without decided_at is listed"
    assert world["results"]["get_approved_undated"]["status"] == 404


def test_cg03_an_approval_dated_before_the_version_still_serves(world):
    """Guard, passes today: the rule is decided_at present, not decided_at >= created_at. Premise:
    the dated approval twin is listed. Mutation: the predated approval is listed and answers 200."""
    listed = _listed(world)
    assert _id(world, "approved_dated") in listed, "premise: the dated approval is not listed"
    assert _id(world, "predated") in listed, "an approval dated before created_at is not listed"
    view = world["results"]["get_predated"]
    assert view["status"] == 200, view["text"][:300]
    assert view["body"]["status"] == "approved by Ann Martin · 2026-12-29T08:00:00Z"


# --- the status line: the published form carries the time, to the second -------------------------


def _fake_served(status: str) -> dict[str, Any]:
    """One served row, as the list answers it, for the happy three-forms row to judge."""
    item = {"id": "art_1", "kind": "Codebase map", "run": "run_c1", "status": status, "title": "x"}
    return {"results": {"list_all": {"status": 200, "body": {"items": [item]}}}, "ids": {}}


def test_cg04_a_published_status_without_its_time_fails_the_three_forms_row():
    """Guard at the served-list boundary, passes today. A DB row cannot yield a time-less status:
    the gateway formats decided_at to the second (isoformat timespec seconds), so the malformed
    status is set on the list the happy row judges. Premise: a well-formed published status passes
    test_p03; mutation: the same status with its time part cut off fails it."""
    published.test_p03_every_served_status_is_one_of_the_three_forms(
        _fake_served("published · 2026-12-30T09:00:00Z")
    )
    cut = "published · 2026-12-30"
    with pytest.raises(AssertionError, match=re.escape(cut)):
        published.test_p03_every_served_status_is_one_of_the_three_forms(_fake_served(cut))
