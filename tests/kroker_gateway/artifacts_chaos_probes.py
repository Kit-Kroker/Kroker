"""027 T426 (CR-P3-13): the artifacts world (seed), and the child probe that calls the gateway.

`seed` runs in the parent as the store's superuser: it writes the blobs through sdlc's
LocalFileStore (the gateway reads them through artifact_store(), the same layout) and the
version rows, including the five approval columns of 0002. `run` runs in a child interpreter on
the gateway's own settings and URLconf; it answers each case of T426_CASES with the status, the
content type and the text.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from typing import Any

RESULTS: dict[str, Any] = {}
BILLING, SEARCH, OTHER, NONE = "prj_billing_01", "prj_search_01", "prj_other_01", "prj_nope_01"
CHECKPOINT = 600 * 1024  # over any render cap (sdlc.board.render.MAX_RENDER_BYTES is 512 KiB)


def _at(day: int, hour: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=UTC)


def blobs() -> dict[str, bytes]:
    """The bytes of each stored version, by name. Parsed as the render would parse them."""
    from tests.fakes.canned import ARCH, CLARIFIED

    return {
        "arch": ARCH.model_dump_json().encode(),
        "clarified": CLARIFIED.model_dump_json().encode(),
        "plan": b"{}",
        "pr": json.dumps(
            {"url": "https://git.example.test/o/r/pull/7", "title": "Add billing", "body": "Ships."}
        ).encode(),
        "map": b"billing codebase map",
        "report": b"run summary",
        "corrupt": b'{"overview": ',
        "big": json.dumps({"overview": "x" * CHECKPOINT, "decisions": []}).encode(),
        "pr_big": json.dumps(
            {
                "url": "https://git.example.test/o/r/pull/8",
                "title": "Huge",
                "body": "y" * CHECKPOINT,
            }
        ).encode(),
    }


def versions() -> list[dict[str, Any]]:
    """Every stored version: its project, key, run, blob, approval fields, and what it is for."""
    return [
        dict(
            name="arch1",
            project=BILLING,
            key="architecture",
            run="wf-billing-1",
            blob="arch",
            kind="Spec",
            title="Billing rewrite",
            approved_by="ann",
            soft=None,
            decided=_at(30, 10),
        ),
        dict(
            name="arch2",
            project=BILLING,
            key="architecture",
            run="wf-billing-1",
            blob="arch",
            kind="Spec",
            title="Billing rewrite",
            approved_by=None,
            soft=None,
            decided=None,
        ),
        dict(
            name="plan1",
            project=BILLING,
            key="plan",
            run="wf-billing-1",
            blob="plan",
            kind="Plan",
            title="Billing plan",
            approved_by=None,
            soft=0.876,
            decided=_at(30, 11),
        ),
        dict(
            name="pr1",
            project=BILLING,
            key="pull_request",
            run="wf-billing-1",
            blob="pr",
            kind="Pull request",
            title="Add billing",
            approved_by="human",
            soft=None,
            decided=_at(31, 12),
        ),
        dict(
            name="req1",
            project=BILLING,
            key="requirements",
            run="wf-billing-2",
            blob="clarified",
            kind="Requirements",
            title="Unsettled",
            approved_by="ann",
            soft=None,
            decided=None,
        ),
        dict(
            name="map1",
            project=BILLING,
            key="codebase_map",
            run="wf-billing-2",
            blob="map",
            kind="Codebase map",
            title="Codebase map of billing",
            approved_by="human",
            soft=None,
            decided=_at(31, 9),
        ),
        dict(
            name="rep1",
            project=BILLING,
            key="report",
            run="wf-billing-2",
            blob="report",
            kind="Report",
            title="Run summary",
            approved_by=None,
            soft=0.5,
            decided=_at(29, 8),
        ),
        dict(
            name="rb1",
            project=BILLING,
            key="research_brief",
            run="wf-billing-2",
            blob="report",
            kind="Research brief",
            title="Research",
            approved_by=None,
            soft=None,
            decided=_at(29),
        ),
        dict(
            name="orphan",
            project=BILLING,
            key="architecture",
            run="wf-billing-3",
            blob="arch",
            kind="Spec",
            title="No decision",
            approved_by="ann",
            soft=None,
            decided=None,
        ),
        dict(
            name="missing",
            project=BILLING,
            key="requirements",
            run="wf-billing-4",
            blob=None,
            kind="Requirements",
            title="Missing body",
            approved_by="ann",
            soft=None,
            decided=_at(28),
        ),
        dict(
            name="corrupt",
            project=BILLING,
            key="architecture",
            run="wf-billing-5",
            blob="corrupt",
            kind="Spec",
            title="Corrupt body",
            approved_by="ann",
            soft=None,
            decided=_at(27),
        ),
        dict(
            name="big",
            project=BILLING,
            key="requirements",
            run="wf-billing-6",
            blob="big",
            kind="Requirements",
            title="Oversize body",
            approved_by="ann",
            soft=None,
            decided=_at(26),
        ),
        dict(
            name="search1",
            project=SEARCH,
            key="architecture",
            run="wf-search-1",
            blob="arch",
            kind="Spec",
            title="Search spec",
            approved_by="bob",
            soft=None,
            decided=_at(30, 10),
        ),
        dict(
            name="pr_big",
            project=BILLING,
            key="pull_request",
            run="wf-billing-7",
            blob="pr_big",
            kind="Pull request",
            title="Oversize pull request",
            approved_by="human",
            soft=None,
            decided=_at(28, 9),
        ),
        dict(
            # a decision was recorded (decided_at set) but no approver: approved_by '' and no score
            name="blank",
            project=BILLING,
            key="architecture",
            run="wf-billing-8",
            blob="arch",
            kind="Spec",
            title="Blank approval",
            approved_by="",
            soft=None,
            decided=_at(31, 13),
        ),
        dict(
            name="other1",
            project=OTHER,
            key="architecture",
            run="wf-other-1",
            blob="arch",
            kind="Spec",
            title="Other spec",
            approved_by="eve",
            soft=None,
            decided=_at(30, 10),
        ),
    ]


def seed(superuser_dsn: str, blob_root: str) -> dict[str, int]:
    """Insert the world as the superuser; returns version name to its row id. The approval columns
    are the ones 0002 adds: an insert that names one fails on a store that does not have it."""
    import psycopg

    from sdlc.artifacts.store import LocalFileStore

    store = LocalFileStore(root=blob_root)
    content = blobs()
    ids: dict[str, int] = {}
    counter: dict[tuple[str, str], int] = {}
    with psycopg.connect(superuser_dsn, autocommit=True) as conn:
        conn.execute(
            "CREATE ROLE kroker_gateway_login LOGIN PASSWORD 'gw-chaos' IN ROLE kroker_gateway"
        )
        for row in versions():
            n = counter.get((row["project"], row["key"]), 0) + 1
            counter[(row["project"], row["key"])] = n
            if row["blob"] is None:
                uri = store.ref_for("board_artifact", row["run"], "gone.json").uri
                sha = "0" * 64
            else:
                ref = store.put(
                    "board_artifact", row["run"], f"{row['key']}-{row['name']}.json",
                    content[row["blob"]],
                )  # fmt: skip
                uri, sha = ref.uri, ref.sha256
            (version_id,) = conn.execute(
                "INSERT INTO system.board_artifact_version"
                " (project, key, n, run_id, sha256, uri, supersedes, created_at,"
                "  title, kind, approved_by, soft_score, decided_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, NULL, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    row["project"], row["key"], n, row["run"], sha, uri, _at(1),
                    row["title"], row["kind"], row["approved_by"], row["soft"], row["decided"],
                ),
            ).fetchone()  # fmt: skip
            ids[row["name"]] = version_id
    return ids


def _sync_probe_tokens() -> dict[str, str]:
    return json.loads(os.environ["T426_TOKENS"])


def run() -> None:
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kroker_gateway.settings")
    django.setup()
    from django.test import Client

    client = Client(raise_request_exception=False, HTTP_HOST="localhost")
    tokens = _sync_probe_tokens()
    for name, case in json.loads(os.environ["T426_CASES"]).items():
        headers: dict[str, str] = {}
        if case.get("token"):
            headers["HTTP_AUTHORIZATION"] = f"Bearer {tokens[case['token']]}"
        if case.get("raw_auth"):
            headers["HTTP_AUTHORIZATION"] = case["raw_auth"]
        if case.get("cookie"):
            headers["HTTP_COOKIE"] = "kroker_session=not-a-gateway-credential"
        response = client.get(case["path"], **headers)
        RESULTS[name] = {
            "status": response.status_code,
            "content_type": response.headers.get("Content-Type", ""),
            "text": response.content.decode("utf-8", "replace"),
        }


def emit() -> None:
    print(json.dumps(RESULTS, default=str))
