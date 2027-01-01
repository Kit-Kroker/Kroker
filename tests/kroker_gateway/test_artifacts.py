"""027 T426: the artifacts routes of the gateway, against a real store and real blobs.

Contract: .workspace/tmp/be4/t426/contract.md, api/data-plane/paths/artifacts.yaml (FR-RD-001/002,
AS-RD-01). Real Postgres as the kroker_gateway_login role; the blobs are written by the engine's own
LocalFileStore under SDLC_ARTIFACT_ROOT; HTTP goes through Django's test client in one child
interpreter (artifacts_probes.py); tokens are signed by the test key; the ingest service is
board_kit's stub. Rows: l (the list), g (get and content), r (credentials). The seed
writes the
five new columns of system.board_artifact_version, so every row is RED until the data-model
migration and the routes exist.
"""

from __future__ import annotations

import hashlib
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
from sdlc.board.models import ArtifactVersion
from sdlc.board.render import render_version_markdown
from tests.fakes.canned import ARCH, CLARIFIED, PLAN

pytestmark = pytest.mark.docker

BILLING, PLAIN = "prj_billing_01", "prj_plain_01"
UNKNOWN = "prj_nope_01"
PROBLEM = "application/problem+json"
CHILD = "import sys; import artifacts_probes as probes; probes.setup(); probes.everything(); "
CHILD += "probes.emit()"
CREATED = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)
REQ = CLARIFIED.model_dump_json().encode("utf-8")
ARCH_JSON = ARCH.model_dump_json().encode("utf-8")
PLAN_JSON = PLAN.model_dump_json().encode("utf-8")
PR_JSON = json.dumps(
    {
        "url": "https://git.example.test/acme/billing/pull/7",
        "title": "Export the CSV",
        "body": "Adds the CSV export.\n\n- one writer",
    }
).encode("utf-8")
CMAP_JSON = b'{"files": ["billing/export.py"]}'
RESEARCH_JSON = b'{"summary": "CSV exports are row-wise."}'
REPORT_JSON = b'{"summary": "The run finished green."}'

# alias, project, key, run, kind as stored, title, supersedes alias, approved_by, soft_score,
# decided_at (Z form), blob bytes (None: the file is missing). Numbers per (project, key) follow
# the order of this list, so a superseding alias comes after the one it names.
WORLD: list[tuple[Any, ...]] = [
    (
        "req",
        BILLING,
        "requirements",
        "run_a",
        "Requirements",
        "Billing export",
        None,
        "Ann Martin",
        None,
        "2026-12-30T10:00:00Z",
        REQ,
    ),  # fmt: skip
    (
        "spec",
        BILLING,
        "architecture",
        "run_a",
        "Spec",
        "Billing export",
        None,
        None,
        0.91,
        "2026-12-30T11:00:00Z",
        ARCH_JSON,
    ),  # fmt: skip
    (
        "plan_rej",
        BILLING,
        "plan",
        "run_a",
        "Plan",
        "Billing export",
        None,
        None,
        None,
        "2026-12-30T13:00:00Z",
        PLAN_JSON,
    ),  # fmt: skip - no approval: the CR's published form
    (
        "plan_b1",
        BILLING,
        "plan",
        "run_b",
        "Plan",
        "Billing export",
        None,
        "Bob Stone",
        None,
        "2026-12-29T09:00:00Z",
        PLAN_JSON,
    ),  # fmt: skip
    (
        "plan_b2",
        BILLING,
        "plan",
        "run_b",
        "Plan",
        "Billing export",
        "plan_b1",
        "Ann Martin",
        None,
        "2026-12-31T08:00:00Z",
        PLAN_JSON,
    ),  # fmt: skip
    (
        "plan_b3",
        BILLING,
        "plan",
        "run_b",
        "Plan",
        "Billing export",
        "plan_b2",
        None,
        None,
        None,
        PLAN_JSON,
    ),  # fmt: skip - undecided
    (
        "pr",
        BILLING,
        "pull_request",
        "run_c",
        "Pull request",
        "Export the CSV",
        None,
        "human",
        None,
        "2026-12-30T12:00:00Z",
        PR_JSON,
    ),  # fmt: skip
    (
        "cmap",
        BILLING,
        "codebase_map",
        "run_d",
        "Codebase map",
        "Billing export",
        None,
        None,
        0.80,
        "2026-12-30T09:30:00Z",
        CMAP_JSON,
    ),  # fmt: skip
    (
        "research",
        BILLING,
        "research_brief",
        "run_e",
        "Research brief",
        "Billing export",
        None,
        "human",
        None,
        "2026-12-30T07:00:00Z",
        RESEARCH_JSON,
    ),  # fmt: skip
    (
        "report",
        BILLING,
        "report",
        "run_f",
        "Report",
        "Billing export",
        None,
        None,
        0.66,
        "2026-12-31T09:00:00Z",
        REPORT_JSON,
    ),  # fmt: skip
    (
        "undecided",
        BILLING,
        "requirements",
        "run_i",
        "Requirements",
        "Billing export",
        None,
        "Ann Martin",
        None,
        None,
        REQ,
    ),  # fmt: skip - approved, but no decision time
    (
        "corrupt",
        BILLING,
        "requirements",
        "run_h",
        "Requirements",
        "Billing export",
        None,
        "Ann Martin",
        None,
        "2026-12-30T09:00:00Z",
        b"{not json",
    ),  # fmt: skip
    (
        "broken",
        BILLING,
        "architecture",
        "run_g",
        "Spec",
        "Broken blob",
        None,
        "Ann Martin",
        None,
        "2026-12-30T06:00:00Z",
        None,
    ),  # fmt: skip - the file is missing
    (
        "plain_req",
        PLAIN,
        "requirements",
        "run_p",
        "Requirements",
        "Plain export",
        None,
        "Cy Vale",
        None,
        "2026-12-31T10:00:00Z",
        REQ,
    ),  # fmt: skip
]

# alias, run, kind as served, title, status: the served list of BILLING, newest decision first.
LISTED = [
    ("report", "run_f", "Report", "Billing export", "auto-approved · SOFT 0.66"),
    (
        "plan_b2",
        "run_b",
        "Plan",
        "Billing export",
        "approved by Ann Martin · 2026-12-31T08:00:00Z",
    ),  # fmt: skip
    (
        "plan_rej",
        "run_a",
        "Plan",
        "Billing export",
        "published · 2026-12-30T13:00:00Z",
    ),  # fmt: skip - CR-P3-15: a decision without an approval
    (
        "pr",
        "run_c",
        "Pull request",
        "Export the CSV",
        "approved by human · 2026-12-30T12:00:00Z",
    ),  # fmt: skip
    ("spec", "run_a", "Spec", "Billing export", "auto-approved · SOFT 0.91"),
    (
        "req",
        "run_a",
        "Requirements",
        "Billing export",
        "approved by Ann Martin · 2026-12-30T10:00:00Z",
    ),  # fmt: skip
    ("cmap", "run_d", "Codebase map", "Billing export", "auto-approved · SOFT 0.80"),
    (
        "corrupt",
        "run_h",
        "Requirements",
        "Billing export",
        "approved by Ann Martin · 2026-12-30T09:00:00Z",
    ),  # fmt: skip
    (
        "research",
        "run_e",
        "Research brief",
        "Billing export",
        "approved by human · 2026-12-30T07:00:00Z",
    ),  # fmt: skip
    ("broken", "run_g", "Spec", "Broken blob", "approved by Ann Martin · 2026-12-30T06:00:00Z"),
]
ITEM_FIELDS = {"id", "kind", "run", "status", "title"}


def _when(text: str | None) -> datetime | None:
    return None if text is None else datetime.fromisoformat(text.replace("Z", "+00:00"))


def _seed(db: Any, root: Path) -> dict[str, Any]:
    """The version rows and their blobs, as the engine writes them; returns the ids and versions."""
    blobs = LocalFileStore(root=root)
    ids: dict[str, int] = {}
    versions: dict[str, ArtifactVersion] = {}
    numbers: dict[tuple[str, str], int] = {}
    with db.admin() as conn:
        conn.execute("TRUNCATE system.board_artifact_version RESTART IDENTITY")
        for alias, project, key, run, kind, title, prior, approved, soft, decided, blob in WORLD:
            n = numbers[(project, key)] = numbers.get((project, key), 0) + 1
            if blob is None:
                uri = (root / run / "missing" / f"{key}-v{n}.json").as_uri()
                sha = hashlib.sha256(b"").hexdigest()
            else:
                ref = blobs.put("board_artifact", run, f"{key}-v{n}.json", blob)
                uri, sha = ref.uri, ref.sha256
            supersedes = ids[prior] if prior else None
            row = conn.execute(
                "INSERT INTO system.board_artifact_version (project, key, n, run_id, sha256, uri,"
                " supersedes, created_at, title, kind, approved_by, soft_score, decided_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (project, key, n, run, sha, uri, supersedes, CREATED, title, kind, approved,
                 soft, _when(decided)),
            ).fetchone()  # fmt: skip
            assert row is not None
            ids[alias] = row[0]
            versions[alias] = ArtifactVersion(
                id=row[0], project=project, key=key, n=n, run_id=run, sha256=sha, uri=uri,
                supersedes=supersedes, created_at=CREATED,
            )  # fmt: skip
    return {"ids": ids, "versions": versions}


def _child(db: Any, stub: IngestStub, keys: Any, root: Path, seeded: dict[str, Any]) -> dict:
    """One child interpreter on kroker_gateway's settings, every probe in it."""
    ids = {alias: f"art_{value}" for alias, value in seeded["ids"].items()}
    ids["plan"] = ids["plan_b2"]
    cases = {
        "ann": mint(keys),
        "expired": mint(keys, age=7200),
        "plane": PLANE,
        "billing": BILLING,
        "plain": PLAIN,
        "unknown": UNKNOWN,
        "ids": ids,
    }
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)]),
        "DJANGO_SETTINGS_MODULE": "kroker_gateway.settings",
        "KROKER_DATA_DSN_GATEWAY": db.gateway_dsn(),
        "KROKER_INGEST_URL": stub.url,
        "KROKER_INGEST_TOKEN": PLANE,
        "SDLC_ARTIFACT_ROOT": str(root),
        "T426_CASES": json.dumps(cases),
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
    with store("t426") as running:
        yield running


@pytest.fixture(scope="module")
def world(db, stub, keys, tmp_path_factory):
    root = tmp_path_factory.mktemp("blobs")
    seeded = _seed(db, root)
    results = _child(db, stub, keys, root, seeded)
    return {"results": results, "ids": seeded["ids"], "versions": seeded["versions"],
            "root": str(root)}  # fmt: skip


def _ok(view: dict, status: int = 200) -> Any:
    assert view["status"] == status, view["text"][:300]
    return view["body"]


def _problem(view: dict, status: int) -> None:
    assert view["status"] == status, view["text"][:300]
    assert view["content_type"].startswith(PROBLEM), view["content_type"]


def _item(world: dict, alias: str) -> dict[str, Any]:
    wanted = f"art_{world['ids'][alias]}"
    items = [item for item in world["results"]["list_all"]["body"]["items"]]
    return next(item for item in items if item["id"] == wanted)


# --- l: the list ----------------------------------------------------------------------------------


def test_l01_list_all_serves_one_row_per_run_and_key_newest_decision_first(world):
    body = _ok(world["results"]["list_all"])
    expected = [f"art_{world['ids'][alias]}" for alias, *_ in LISTED]
    assert [item["id"] for item in body["items"]] == expected
    assert body["page"] == {"next_cursor": None}


def test_l02_the_status_line_is_one_of_the_three_forms_of_the_contract(world):
    body = _ok(world["results"]["list_all"])
    served = {item["id"]: item["status"] for item in body["items"]}
    for alias, _run, _kind, _title, status in LISTED:
        assert served[f"art_{world['ids'][alias]}"] == status, alias
    stamp = re.compile(r"^approved by .+ · \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
    soft = re.compile(r"^auto-approved · SOFT \d\.\d{2}$")
    published = re.compile(r"^published · \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
    for status in served.values():
        assert stamp.match(status) or soft.match(status) or published.match(status), status
    assert any(published.match(status) for status in served.values()), (
        "no published-form line is served, so the third form is not exercised"
    )


def test_l03_a_run_and_key_serves_its_latest_servable_version(world):
    body = _ok(world["results"]["list_all"])
    plans = [item for item in body["items"] if item["kind"] == "Plan"]
    assert [(item["run"], item["id"]) for item in plans] == [
        ("run_b", f"art_{world['ids']['plan_b2']}"),
        ("run_a", f"art_{world['ids']['plan_rej']}"),
    ]  # fmt: skip
    assert plans[0]["status"] == "approved by Ann Martin · 2026-12-31T08:00:00Z"


def test_l04_undecided_and_superseded_versions_are_not_served(world):
    """plan_rej moved out of this set in CR-P3-15: a decision without an approval is the
    published form and serves (g04c). Only a version with no decision time stays off."""
    listed = {item["id"] for item in _ok(world["results"]["list_all"])["items"]}
    for alias in ("plan_b1", "plan_b3", "undecided", "plain_req"):
        assert f"art_{world['ids'][alias]}" not in listed, alias


def test_l05_a_chip_filters_and_the_codebase_chip_serves_the_one_space_spelling(world):
    res = world["results"]
    plan = _ok(res["list_plan"])["items"]
    assert [item["id"] for item in plan] == [
        f"art_{world['ids']['plan_b2']}",
        f"art_{world['ids']['plan_rej']}",
    ]
    codebase = _ok(res["list_codebase"])["items"]
    assert [item["id"] for item in codebase] == [f"art_{world['ids']['cmap']}"]
    assert codebase[0]["kind"] == "Codebase map"
    report = _ok(res["list_report"])["items"]
    assert [item["id"] for item in report] == [f"art_{world['ids']['report']}"]


def test_l06_a_kind_outside_the_chips_or_a_missing_kind_or_project_is_422(world):
    res = world["results"]
    for name in ("list_lowercase", "list_three_space", "list_no_kind", "list_no_project"):
        _problem(res[name], 422)


def test_l07_a_project_without_read_is_404_the_same_as_an_unknown_project(world):
    res = world["results"]
    _problem(res["list_plain"], 404)
    _problem(res["list_unknown"], 404)
    plain, unknown = res["list_plain"]["body"], res["list_unknown"]["body"]
    if isinstance(plain, dict) and isinstance(unknown, dict):
        assert plain.get("code") == unknown.get("code"), (plain, unknown)


def test_l08_a_list_row_carries_exactly_the_contract_fields_and_art_ids(world):
    for item in _ok(world["results"]["list_all"])["items"]:
        assert set(item) == ITEM_FIELDS, sorted(item)
        assert re.fullmatch(r"art_\d+", item["id"]), item["id"]


def test_l09_the_list_is_read_from_the_store_so_a_missing_blob_still_lists(world):
    item = _item(world, "broken")
    assert item["title"] == "Broken blob"
    assert item["status"] == "approved by Ann Martin · 2026-12-30T06:00:00Z"


# --- g: get and content ---------------------------------------------------------------------------


def test_g01_get_serves_the_summary_and_the_body_rendered_by_sdlc_board(world):
    res, versions = world["results"], world["versions"]
    expected = {
        "get_req": ("requirements", REQ, "req"),
        "get_spec": ("architecture", ARCH_JSON, "spec"),
        "get_plan": ("plan", PLAN_JSON, "plan_b2"),
    }
    for name, (key, raw, alias) in expected.items():
        body = _ok(res[name])
        assert set(body) == ITEM_FIELDS | {"body"}, sorted(body)
        assert body["id"] == f"art_{world['ids'][alias]}", name
        rendered = render_version_markdown(
            key, raw, project=BILLING, version=versions[alias]
        )  # fmt: skip
        assert body["body"] == rendered, name
        listed = _item(world, alias)
        assert {k: body[k] for k in ITEM_FIELDS} == listed, name


def test_g02_the_pull_request_body_names_its_url_title_and_body(world):
    body = _ok(world["results"]["get_pr"])
    assert body["kind"] == "Pull request"
    text = body["body"]
    assert isinstance(text, str)
    assert "https://git.example.test/acme/billing/pull/7" in text
    assert "Export the CSV" in text
    assert "Adds the CSV export." in text


def test_g03_the_content_route_serves_the_same_markdown_as_text_markdown(world):
    res = world["results"]
    content = res["content_req"]
    assert content["status"] == 200, content["text"][:300]
    assert content["content_type"].startswith("text/markdown"), content["content_type"]
    assert content["text"] == _ok(res["get_req"])["body"]


def test_g04_unknown_malformed_unservable_or_foreign_ids_are_404_on_both_routes(world):
    res = world["results"]
    for name in (
        "get_missing", "get_zero", "get_text", "get_bare", "get_empty", "get_nul",
        "get_negative", "get_undecided", "get_plan_b3",
        "get_plain_req",
    ):  # fmt: skip
        _problem(res[name], 404)
    for name in ("content_missing", "content_plain_req"):
        _problem(res[name], 404)


def test_g04c_a_decision_without_an_approval_is_served_as_published(world):
    """CR-P3-15: plan_rej has a decision time and no approval -- the third form, and the
    Plan renderer's Markdown, where before the CR it was a 404 on both routes."""
    body = _ok(world["results"]["get_plan_rej"])
    assert body["status"] == "published · 2026-12-30T13:00:00Z"
    assert body["body"].startswith("# Implementation plan -- "), body["body"][:80]
    content = world["results"]["content_plan_rej"]
    assert content["status"] == 200, content["text"][:200]
    assert content["content_type"].startswith("text/markdown"), content["content_type"]
    assert content["text"] == body["body"]


def test_g04b_a_superseded_version_that_was_approved_is_still_served_by_its_id(world):
    """The contract serves a version with a decision and an approval; superseding it only takes it
    off the list (one row per run and key), not off its own id."""
    body = _ok(world["results"]["get_plan_b1"])
    assert body["id"] == f"art_{world['ids']['plan_b1']}"
    assert body["status"] == "approved by Bob Stone · 2026-12-29T09:00:00Z"


def test_g05_a_missing_blob_is_a_server_error_that_names_no_path(world):
    res, root = world["results"], world["root"]
    for name in ("get_broken", "content_broken"):
        view = res[name]
        assert view["status"] >= 500, (name, view["status"])
        assert view["content_type"].startswith(PROBLEM), (
            name,
            view["content_type"],
            view["text"][:80],
        )
        for leak in (root, "file://", "missing", "sha256"):
            assert leak not in view["text"], (name, leak)


def test_g06_a_corrupt_requirements_blob_is_a_server_error_with_no_parse_trace(world):
    res, root = world["results"], world["root"]
    for name in ("get_corrupt", "content_corrupt"):
        view = res[name]
        assert view["status"] >= 500, (name, view["status"])
        assert view["content_type"].startswith(PROBLEM), (
            name,
            view["content_type"],
            view["text"][:80],
        )
        for leak in (root, "Traceback", "JSONDecodeError", "not json"):
            assert leak not in view["text"], (name, leak)


# --- r: credentials -------------------------------------------------------------------------------


def test_r01_no_credential_an_expired_token_a_cookie_or_the_plane_token_is_401(world):
    res = world["results"]
    for name in (
        "list_anon", "list_cookie", "list_expired", "list_plane",
        "get_anon", "get_cookie", "get_expired", "content_anon",
    ):  # fmt: skip
        _problem(res[name], 401)
