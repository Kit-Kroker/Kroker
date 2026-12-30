"""027 T420 chaos: the board routes on the gateway, run in a child interpreter on its settings.

`seed` (no Django) writes the data store as its superuser: a Billing run with tasks on two plans
(plan 1 is not the run's), a Search run, an empty Billing run, an other company's run, and every
task state the board derives. The gateway itself runs as `kroker_gateway_login`, a login of the
kroker_gateway role, so the database refuses a write the role does not hold: the gateway writes
agent.task_claim and agent.board_task alone.

`run` (Django on kroker_gateway.settings) sends the requests through the gateway's own URLconf, as
the browser does, with the tokens the test signed in T420_TOKENS. Each answer is recorded whole;
the oracle reads (T420_ORACLE_DSN, the superuser) are raw SQL that the code does not write. A
request that raises is recorded for itself, so one missing route fails only the rows that read it.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import psycopg

RESULTS: dict[str, Any] = {}
RUN_B = "/data/v1/runs/wf-billing-1/board"
RUN_S = "/data/v1/runs/wf-search-1/board"
RUN_EMPTY = "/data/v1/runs/wf-empty-1/board"
RUN_OTHER = "/data/v1/runs/wf-other-1/board"
BOARD = "/data/v1/board/projects"
BILLING, SEARCH, PLAIN, OTHER = "prj_billing_01", "prj_search_01", "prj_plain_01", "prj_other_01"
PROJECT_NAMES = {BILLING: "Billing", SEARCH: "Search", PLAIN: "Plain", OTHER: "Other"}
HOSTILE = [
    "t_open\x00",
    "t_open%00",
    "t_open:2:x",
    "t_open/../t_live",
    "..%2F..%2Fetc",
    "t_open';DROP TABLE agent.task_claim;--",
    "x" * 2000,
    "%",
    "t%20open",
    "\u00fcmlaut",
]


def _emit() -> None:
    print(json.dumps(RESULTS, sort_keys=True, default=str))


def _setup() -> None:
    import django

    django.setup()


# --- the data store, seeded as the superuser -----------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _task(conn, project: str, run: str, plan: int, task: str, state: str, **options: Any) -> None:
    """A task: its graph (the title and any other member), and its row in the state table."""
    graph = {"title": options.get("title", task), **options.get("graph", {})}
    full = f"{project}:{plan}:{task}"
    conn.execute(
        "INSERT INTO agent.board_task (id, graph) VALUES (%s, %s::jsonb)",
        [full, json.dumps(graph)],
    )
    conn.execute(
        "INSERT INTO system.task_state (task_id, project, plan_version, run_id, status,"
        " authoritative_status, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        [full, project, plan, run, state, options.get("authoritative", state), _now()],
    )


def _claim(conn, task_full: str, claim: str, claimer: str, fencing: int, lease, released=None):
    conn.execute(
        "INSERT INTO agent.task_claim (id, task_id, claimer, fencing_value, lease_expires_at,"
        " released_at) VALUES (%s, %s, %s, %s, %s, %s)",
        [claim, task_full, claimer, fencing, lease, released],
    )


def _verdict(conn, task_full: str, id_: str, verdict: str, decided: datetime) -> None:
    conn.execute(
        "INSERT INTO system.task_verdict (id, task_id, verdict, verifier, commit, decided_at)"
        " VALUES (%s, %s, %s, 'kroker', 'c0ffee', %s)",
        [id_, task_full, verdict, decided],
    )


def _event(conn, project: str, task_full: str, actor: str, before, after, at) -> None:
    conn.execute(
        "INSERT INTO system.board_event (project, subject, actor, authority, from_status,"
        " to_status, at) VALUES (%s, %s, %s, 'authoritative', %s, %s, %s)",
        [project, "task:" + task_full.split(":", 1)[1], actor, before, after, at],
    )


def seed(dsn: str) -> None:
    """The world of the rows. Runs as the superuser; the gateway's login is created here too."""
    now = _now()
    live, expired = now + timedelta(minutes=20), now - timedelta(minutes=1)
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(
            "CREATE ROLE kroker_gateway_login LOGIN PASSWORD 'gw-chaos' IN ROLE kroker_gateway"
        )
        # Billing, run wf-billing-1: plan 2 is the run's; plan 1's task is not
        _task(conn, BILLING, "wf-billing-1", 1, "t_old", "done", title="Old plan task")
        _event(conn, BILLING, f"{BILLING}:1:t_old", "workflow:wf-billing-1", None, "done", now)
        _task(conn, BILLING, "wf-billing-1", 2, "t_open", "pending", title="Open task")
        _event(conn, BILLING, f"{BILLING}:2:t_open", "workflow:wf-billing-1", None, "pending", now)
        _task(conn, BILLING, "wf-billing-1", 2, "t_live", "in_progress", title="Live task")
        _event(conn, BILLING, f"{BILLING}:2:t_live", "workflow:wf-billing-1", None, "pending", now)
        _event(
            conn,
            BILLING,
            f"{BILLING}:2:t_live",
            "usr_ann_01",
            "pending",
            "in_progress",
            now + timedelta(seconds=1),
        )
        _claim(conn, f"{BILLING}:2:t_live", "clm_live", "usr_ann_01", 1, live)
        _task(conn, BILLING, "wf-billing-1", 2, "t_evid", "in_progress", title="Evidence task")
        _event(conn, BILLING, f"{BILLING}:2:t_evid", "workflow:wf-billing-1", None, "pending", now)
        _claim(conn, f"{BILLING}:2:t_evid", "clm_evid", "usr_bob_01", 1, live)
        conn.execute(
            "INSERT INTO agent.task_evidence (id, claim_id, fencing_value, commit)"
            " VALUES ('ev_evid', 'clm_evid', 1, 'c0ffee')"
        )
        _task(conn, BILLING, "wf-billing-1", 2, "t_verdict", "done", title="Verdict task")
        _event(conn, BILLING, f"{BILLING}:2:t_verdict", "workflow:wf-billing-1", None, "done", now)
        _verdict(conn, f"{BILLING}:2:t_verdict", "vd_1", "rejected", now - timedelta(minutes=15))
        _verdict(conn, f"{BILLING}:2:t_verdict", "vd_2", "verified", now - timedelta(minutes=1))
        _task(conn, BILLING, "wf-billing-1", 2, "t_verdict_no", "done", title="Second verdict")
        _event(
            conn, BILLING, f"{BILLING}:2:t_verdict_no", "workflow:wf-billing-1", None, "done", now
        )
        _verdict(conn, f"{BILLING}:2:t_verdict_no", "vd_3", "verified", now - timedelta(minutes=15))
        _verdict(conn, f"{BILLING}:2:t_verdict_no", "vd_4", "rejected", now - timedelta(minutes=1))
        _task(conn, BILLING, "wf-billing-1", 2, "t_expired", "in_progress", title="Expired claim")
        _event(
            conn, BILLING, f"{BILLING}:2:t_expired", "workflow:wf-billing-1", None, "pending", now
        )
        _claim(conn, f"{BILLING}:2:t_expired", "clm_exp", "usr_bob_01", 1, expired)
        _task(conn, BILLING, "wf-billing-1", 2, "t_title", "pending", title="Old title",
              graph={"deps": ["t_open"], "kind": "code"})  # fmt: skip
        _event(conn, BILLING, f"{BILLING}:2:t_title", "workflow:wf-billing-1", None, "pending", now)
        for name in ("t_stale", "t_race", "t_race_key", "t_idem", "t_patch", "t_nokey"):
            _task(conn, BILLING, "wf-billing-1", 2, name, "pending", title=name)
            subject = f"{BILLING}:2:{name}"
            _event(conn, BILLING, subject, "workflow:wf-billing-1", None, "pending", now)
        _task(conn, BILLING, "wf-billing-1", 2, "t_div", "done", title="Diverged",
              authoritative="in_progress")  # fmt: skip
        _event(conn, BILLING, f"{BILLING}:2:t_div", "workflow:wf-billing-1", None, "pending", now)
        # Search, run wf-search-1: ann is a developer, cara a viewer
        _task(conn, SEARCH, "wf-search-1", 1, "s_open", "pending", title="Search open")
        _event(conn, SEARCH, f"{SEARCH}:1:s_open", "workflow:wf-search-1", None, "pending", now)
        # an other company's run, and a Billing run with no tasks
        _task(conn, OTHER, "wf-other-1", 1, "o_open", "pending", title="Other open")
        _event(conn, OTHER, f"{OTHER}:1:o_open", "workflow:wf-other-1", None, "pending", now)


# --- the requests --------------------------------------------------------------------------------


def _request(method: str, path: str, token: str | None = None, **kw: Any) -> dict[str, Any]:
    from django.test import Client

    extra: dict[str, str] = {}
    if token is not None:
        extra["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    if kw.get("if_match") is not None:
        extra["HTTP_IF_MATCH"] = kw["if_match"]
    if kw.get("key") is not None:
        extra["HTTP_IDEMPOTENCY_KEY"] = kw["key"]
    client = Client(raise_request_exception=False, HTTP_HOST="localhost")
    try:
        if method == "GET":
            response = client.get(path, kw.get("query") or {}, **extra)
        else:
            body = kw.get("raw")
            if body is None and kw.get("body") is not None:
                body = json.dumps(kw["body"])
            send = getattr(client, method.lower())
            response = send(path, data=body or "", content_type="application/json", **extra)
    except Exception as error:  # recorded for this request alone
        return {"raised": type(error).__name__, "status": None, "etag": None, "text": str(error)}
    return {
        "status": response.status_code,
        "etag": response.get("ETag"),
        "type": response.get("Content-Type", ""),
        "text": response.content.decode("utf-8", "replace"),
    }


def _send(name: str, method: str, path: str, token: str | None = None, **kw: Any) -> dict:
    RESULTS[name] = _request(method, path, token, **kw)
    return RESULTS[name]


def _race(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each call sent at once from its own thread; the answers in the order given."""
    from django.db import connection

    barrier = threading.Barrier(len(calls))
    views: list[Any] = [None] * len(calls)

    def run(index: int) -> None:
        try:
            barrier.wait(timeout=30)
            views[index] = _request(**calls[index])
        except Exception as error:
            views[index] = {"raised": type(error).__name__, "status": None, "text": ""}
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    return views


def _tag(run: str, task: str, token: str) -> str | None:
    """The task's current entity tag, read the way a client reads it."""
    return _request("GET", f"/data/v1/runs/{run}/board/tasks/{task}", token)["etag"]


def _snapshot() -> dict[str, Any]:
    """The rows the gateway must not write, and the rows it may (oracle reads, superuser)."""
    dsn = os.environ["T420_ORACLE_DSN"]
    with psycopg.connect(dsn, autocommit=True) as conn:

        def rows(sql: str) -> list[list[Any]]:
            return [list(row) for row in conn.execute(sql).fetchall()]

        return {
            "claims": rows(
                "SELECT id, task_id, claimer, fencing_value, released_at IS NOT NULL"
                " FROM agent.task_claim ORDER BY id"
            ),
            "graphs": rows("SELECT id, graph::text FROM agent.board_task ORDER BY id"),
            "states": rows(
                "SELECT task_id, status, authoritative_status, row_version"
                " FROM system.task_state ORDER BY task_id"
            ),
            "events": rows("SELECT count(*) FROM system.board_event"),
            "verdicts": rows("SELECT count(*) FROM system.task_verdict"),
            "evidence": rows("SELECT count(*) FROM agent.task_evidence"),
            "idempotency": rows(
                "SELECT principal, operation, key FROM gateway.idempotency_key ORDER BY 1, 2, 3"
            ),
        }


def run() -> None:
    tok = json.loads(os.environ["T420_TOKENS"])
    ann, bob, cara, owen = tok["ann"], tok["bob"], tok["cara"], tok["owen"]
    plainer, agent = tok["plainer"], tok["agent"]

    def t(task: str) -> str:
        return f"{RUN_B}/tasks/{quote(task, safe='')}"

    # reads: who may see what, and the run's own tasks
    _send("tasks_ann", "GET", f"{RUN_B}/tasks", ann)
    _send("tasks_bob", "GET", f"{RUN_B}/tasks", bob)
    _send("tasks_owen", "GET", f"{RUN_B}/tasks", owen)
    _send("tasks_plainer", "GET", f"{RUN_B}/tasks", plainer)
    _send("tasks_cara", "GET", f"{RUN_B}/tasks", cara)
    _send("tasks_anon", "GET", f"{RUN_B}/tasks")
    _send("tasks_agent", "GET", f"{RUN_B}/tasks", agent)
    _send("tasks_search_cara", "GET", f"{RUN_S}/tasks", cara)
    _send("tasks_empty", "GET", f"{RUN_EMPTY}/tasks", ann)
    _send("tasks_other", "GET", f"{RUN_OTHER}/tasks", ann)
    _send("tasks_nope", "GET", "/data/v1/runs/wf-nope-9/board/tasks", ann)
    _send("task_old_ann", "GET", t("t_old"), ann)
    _send("task_wrong_run", "GET", f"{RUN_S}/tasks/t_open", ann)
    _send("task_cross_run", "GET", f"{RUN_B}/tasks/s_open", ann)
    _send("task_open_ann", "GET", t("t_open"), ann)
    _send("task_div_ann", "GET", t("t_div"), ann)
    _send("task_expired_before", "GET", t("t_expired"), ann)
    _send("stats_ann", "GET", f"{RUN_B}/stats", ann)
    _send("stats_empty", "GET", f"{RUN_EMPTY}/stats", ann)
    _send("stats_owen", "GET", f"{RUN_B}/stats", owen)
    _send("events_ann", "GET", f"{RUN_B}/events", ann)
    _send("events_ann_search", "GET", f"{RUN_S}/events", ann)
    _send("events_empty", "GET", f"{RUN_EMPTY}/events", ann)
    _send("events_owen", "GET", f"{RUN_B}/events", owen)
    _send("projects_ann", "GET", BOARD, ann)
    _send("projects_ann_query", "GET", BOARD, ann, query={"project": OTHER})
    _send("projects_plainer", "GET", BOARD, plainer)
    _send("projects_owen", "GET", BOARD, owen)
    _send("anon_projects", "GET", BOARD)
    for index, hostile in enumerate(HOSTILE):
        h = quote(hostile, safe="")
        _send(f"hostile_read_tasks_{index}", "GET", f"/data/v1/runs/{h}/board/tasks", ann)
        _send(f"hostile_read_task_{index}", "GET", f"{RUN_B}/tasks/{h}", ann)
        _send(f"hostile_read_stats_{index}", "GET", f"/data/v1/runs/{h}/board/stats", ann)
        _send(f"hostile_read_events_{index}", "GET", f"/data/v1/runs/{h}/board/events", ann)
    RESULTS["snap_before"] = _snapshot()

    # claims: refusals first, then the one that lands, then the conflicts
    etag_stale = _tag("wf-billing-1", "t_stale", ann)
    etag_patch_old = _tag("wf-billing-1", "t_patch", ann)
    _send("claim_anon", "POST", t("t_open") + "/claim", None, key="k-anon")
    _send("claim_agent", "POST", t("t_open") + "/claim", agent, key="k-agent")
    _send("claim_owen", "POST", t("t_open") + "/claim", owen, key="k-owen")
    _send("claim_cara_search", "POST", f"{RUN_S}/tasks/s_open/claim", cara, key="k-cara")
    _send("claim_nokey", "POST", t("t_nokey") + "/claim", ann)
    _send("claim_open_ann", "POST", t("t_open") + "/claim", ann, key="k-open-ann")
    _send("claim_open_bob_locked", "POST", t("t_open") + "/claim", bob, key="k-open-bob")
    _send("claim_live_bob", "POST", t("t_live") + "/claim", bob, key="k-live-bob")
    _send("claim_evid_ann", "POST", t("t_evid") + "/claim", ann, key="k-evid-ann")
    _send("claim_verdict_ann", "POST", t("t_verdict") + "/claim", ann, key="k-verdict-ann")
    _send("claim_expired_ann", "POST", t("t_expired") + "/claim", ann, key="k-exp-ann")
    _send("task_expired_after", "GET", t("t_expired"), ann)
    _send("idem_first", "POST", t("t_idem") + "/claim", ann, key="k-1")
    _send("idem_replay", "POST", t("t_idem") + "/claim", ann, key="k-1")
    _send("idem_other_task", "POST", t("t_open") + "/claim", ann, key="k-1")
    _send("idem_other_run", "POST", f"{RUN_S}/tasks/s_open/claim", ann, key="k-1")
    _send("idem_other_principal", "POST", t("t_idem") + "/claim", bob, key="k-1")
    _send("claim_body", "POST", t("t_patch") + "/claim", ann, key="k-body",
          body={"fencing_value": 99, "claimer": "usr_bob_01"})  # fmt: skip
    _send("claim_stale_bob", "POST", t("t_stale") + "/claim", bob, key="k-stale-bob")
    RESULTS["race_distinct"] = _race(
        [
            {"method": "POST", "path": t("t_race") + "/claim",
             "token": (ann if i % 2 == 0 else bob), "key": f"k-race-{i}"}
            for i in range(8)
        ]
    )  # fmt: skip
    RESULTS["race_same_key"] = _race(
        [{"method": "POST", "path": t("t_race_key") + "/claim", "token": ann, "key": "k-same"}]
        * 8
    )  # fmt: skip
    RESULTS["etag_stale_before"] = {"etag": etag_stale}
    RESULTS["etag_patch_old"] = {"etag": etag_patch_old}

    # the person's updates: fresh tags, the wrong tags, the wrong people, the wrong fields
    _send("patch_title", "PATCH", t("t_patch"), ann, if_match=_tag("wf-billing-1", "t_patch", ann),
          body={"title": "New title"})  # fmt: skip
    _send("patch_graph_title", "PATCH", t("t_title"), ann,
          if_match=_tag("wf-billing-1", "t_title", ann), body={"title": "New title"})  # fmt: skip
    _send("patch_no_ifmatch", "PATCH", t("t_patch"), ann, body={"title": "STALE WRITE"})
    _send("patch_stale", "PATCH", t("t_patch"), ann, if_match=etag_patch_old,
          body={"title": "STALE WRITE"})  # fmt: skip
    _send("bob_claims_stale", "POST", t("t_stale") + "/claim", bob, key="k-stale-2")
    _send("patch_stale_after_claim", "PATCH", t("t_stale"), ann, if_match=etag_stale,
          body={"title": "STALE WRITE"})  # fmt: skip
    fresh = _tag("wf-billing-1", "t_stale", ann)
    RESULTS["patch_race"] = _race(
        [
            {"method": "PATCH", "path": t("t_stale"), "token": ann, "if_match": fresh,
             "body": {"title": f"RACE {i}"}}
            for i in range(6)
        ]
    )  # fmt: skip
    etag_before_status = _tag("wf-billing-1", "t_patch", ann)
    for status in ("verified", "rejected", "claimed", "evidence_posted"):
        _send(f"patch_status_{status}", "PATCH", t("t_patch"), ann, if_match=etag_before_status,
              body={"status": status})  # fmt: skip
    RESULTS["etag_status"] = {
        "before": etag_before_status,
        "after": _tag("wf-billing-1", "t_patch", ann),
    }
    bad = {
        "unknown_field": {"claimer": "usr_bob_01"},
        "empty_title": {"title": ""},
        "nul_title": {"title": "a\x00b"},
        "number_title": {"title": 5},
        "engine_status": {"status": "done"},
    }
    for name, body in bad.items():
        _send(f"patch_bad_{name}", "PATCH", t("t_patch"), ann,
              if_match=_tag("wf-billing-1", "t_patch", ann), body=body)  # fmt: skip
    _send("patch_raw", "PATCH", t("t_patch"), ann, if_match=etag_before_status, raw="{not json")
    _send("patch_array", "PATCH", t("t_patch"), ann, if_match=etag_before_status, raw="[]")
    _send("patch_agent", "PATCH", t("t_patch"), agent, if_match=etag_before_status,
          body={"title": "AGENT"})  # fmt: skip
    _send("patch_cara", "PATCH", f"{RUN_S}/tasks/s_open", cara,
          if_match=_tag("wf-search-1", "s_open", cara), body={"title": "CARA"})  # fmt: skip
    _send("patch_owen", "PATCH", t("t_patch"), owen, if_match=etag_before_status,
          body={"title": "OWEN"})  # fmt: skip
    _send("release_bob_other", "PATCH", t("t_live"), bob,
          if_match=_tag("wf-billing-1", "t_live", bob), body={"status": "open"})  # fmt: skip
    _send("task_live_after_bob", "GET", t("t_live"), ann)
    _send("release_none", "PATCH", t("t_title"), ann,
          if_match=_tag("wf-billing-1", "t_title", ann), body={"status": "open"})  # fmt: skip
    _send("release_ann_open", "PATCH", t("t_open"), ann,
          if_match=_tag("wf-billing-1", "t_open", ann), body={"status": "open"})  # fmt: skip
    _send("task_open_after", "GET", t("t_open"), ann)
    _send("release_ann_live", "PATCH", t("t_live"), ann,
          if_match=_tag("wf-billing-1", "t_live", ann), body={"status": "open"})  # fmt: skip
    # Bob holds the unreleased claim his evidence was posted under: opening it is refused
    RESULTS["snap_before_evid"] = _snapshot()
    _send("release_bob_evid", "PATCH", t("t_evid"), bob,
          if_match=_tag("wf-billing-1", "t_evid", bob), body={"status": "open"})  # fmt: skip
    RESULTS["snap_after_evid"] = _snapshot()
    RESULTS["snap_after"] = _snapshot()

    # hostile ids on the writes: never a 5xx, never a claim or a write under a hostile id
    for index, hostile in enumerate(HOSTILE):
        h = quote(hostile, safe="")
        _send(f"hostile_claim_task_{index}", "POST", f"{RUN_B}/tasks/{h}/claim", ann,
              key=f"k-h-{index}")  # fmt: skip
        _send(f"hostile_claim_run_{index}", "POST",
              f"/data/v1/runs/{h}/board/tasks/t_open/claim", ann, key=f"k-hr-{index}")  # fmt: skip
        _send(f"hostile_patch_{index}", "PATCH", f"{RUN_B}/tasks/{h}", ann,
              if_match='"0000"', body={"title": "HOSTILE"})  # fmt: skip
    RESULTS["snap_hostile"] = _snapshot()
