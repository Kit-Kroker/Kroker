"""027 T420: the child-interpreter probes behind test_board.py and test_idempotency.py.

Each probe is one scenario of one fixture world (the parent reseeds the store before each). Every
request goes through Django's test client against kroker_gateway's own URLconf. A write request also
records the store as the gateway role reads it just before and just after the request, so a row can
say which zones changed. The probes never touch a store table with a write of their own.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from typing import Any

RESULTS: dict[str, Any] = {}
BASE = "/data/v1"
RUN_1, RUN_2, RUN_PLAIN, RUN_EMPTY = "run_1", "run_2", "run_plain", "run_empty"
TASK_1 = f"{BASE}/runs/{RUN_1}/board/tasks/T1"
TASKS = f"{BASE}/runs/{RUN_1}/board/tasks"
ALL_PROBES = ("reads", "writes", "claims", "race")


def setup() -> None:
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kroker_gateway.settings")
    django.setup()


def emit() -> None:
    print(json.dumps(RESULTS, default=str))


def _cases() -> dict[str, str]:
    return json.loads(os.environ["T420_CASES"])


def _auth(token: str | None) -> dict[str, str]:
    if token is None:
        return {}
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def snapshot() -> dict[str, Any]:
    """The store's board zones as the gateway role reads them, rows as text."""
    import psycopg

    def rows(conn: Any, statement: str) -> list[list[str | None]]:
        found = conn.execute(statement).fetchall()
        return [[None if value is None else str(value) for value in row] for row in found]

    with psycopg.connect(os.environ["KROKER_DATA_DSN_GATEWAY"]) as conn:
        return {
            "tasks": rows(conn, "SELECT id, graph::text FROM agent.board_task ORDER BY id"),
            "claims": rows(conn, "SELECT id, task_id, claimer, fencing_value, released_at, "
                                 "lease_expires_at FROM agent.task_claim ORDER BY id"),
            "evidence": rows(conn, "SELECT id, claim_id FROM agent.task_evidence ORDER BY id"),
            "state": rows(conn, "SELECT task_id, status, authoritative_status, row_version"
                                " FROM system.task_state ORDER BY task_id"),
            "events": rows(conn, "SELECT count(*) FROM system.board_event"),
            "verdicts": rows(conn, "SELECT id FROM system.task_verdict ORDER BY id"),
            "idempotency": rows(conn, "SELECT principal, operation, key, body_hash, "
                                      "response_ref FROM gateway.idempotency_key ORDER BY 1, 2, 3"),
        }  # fmt: skip


def call(
    name: str,
    method: str,
    path: str,
    *,
    token: str | None = None,
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    record: bool = False,
) -> dict[str, Any]:
    """One request as a client sends it; the answer under `name`, with the store before and after
    when `record` is set."""
    from django.test import Client

    options = {"HTTP_HOST": "localhost", **_auth(token), **(headers or {})}
    client = Client()
    before = snapshot() if record else None
    if method == "GET":
        response = client.get(path, **options)
    elif method == "POST":
        response = client.post(path, **options)
    else:
        payload = json.dumps({} if body is None else body)
        response = client.patch(path, data=payload, content_type="application/json", **options)
    text = response.content.decode("utf-8", "replace")
    try:
        parsed: Any = json.loads(text)
    except ValueError:
        parsed = None
    view: dict[str, Any] = {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "etag": response.get("ETag"),
        "body": parsed,
        "text": text[:400],
    }
    if record:
        view["before"], view["after"] = before, snapshot()
    RESULTS[name] = view
    return view


def _etag(name: str, path: str, token: str) -> str:
    return call(name, "GET", path, token=token)["etag"] or ""


def _key(value: str) -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": value}


def _if_match(tag: str) -> dict[str, str]:
    return {"HTTP_IF_MATCH": tag}


def reads() -> None:
    cases = _cases()
    ann = cases["ann"]
    call("tasks", "GET", TASKS, token=ann)
    call("task_t3", "GET", f"{TASKS}/T3", token=ann)
    call("task_t1", "GET", f"{TASKS}/T1", token=ann)
    call("events", "GET", f"{BASE}/runs/{RUN_1}/board/events", token=ann)
    call("stats", "GET", f"{BASE}/runs/{RUN_1}/board/stats", token=ann)
    call("projects", "GET", f"{BASE}/board/projects", token=ann)
    call("run_empty", "GET", f"{BASE}/runs/{RUN_EMPTY}/board/tasks", token=ann)
    call("run_plain", "GET", f"{BASE}/runs/{RUN_PLAIN}/board/tasks", token=ann)
    call("task_unknown", "GET", f"{TASKS}/NOPE", token=ann)
    call("task_plain", "GET", f"{BASE}/runs/{RUN_PLAIN}/board/tasks/P1", token=ann)
    call("anon", "GET", TASKS)
    call("cookie", "GET", TASKS, headers={"HTTP_COOKIE": "kroker_session=a-browser-holds-this"})
    call("plane", "GET", TASKS, token=cases["plane"])
    call("expired", "GET", TASKS, token=cases["expired"])
    call("anon_patch", "PATCH", TASK_1, body={"title": "no credential"})
    hostile = (
        f"{BASE}/runs/%00/board/tasks/T1",
        f"{TASKS}/{'x' * 5000}",
        f"{TASKS}/..%2F..%2Fsecret",
        f"{TASKS}/T1%3BDROP",
        f"{BASE}/runs/%E2%80%AE/board/tasks",
        f"{TASKS}/%ff%fe",
    )
    for index, path in enumerate(hostile):
        call(f"hostile_get_{index}", "GET", path, token=ann)
    call("hostile_claim", "POST", f"{TASKS}/{'y' * 5000}/claim", token=ann, headers=_key("h"))
    RESULTS["imports"] = sorted(m for m in sys.modules if m.startswith("kroker_server"))


def writes() -> None:
    cases = _cases()
    ann, agent = cases["ann"], cases["agent"]
    etag1 = _etag("t1_0", f"{TASKS}/T1", ann)
    call("patch_title", "PATCH", TASK_1, token=ann, headers=_if_match(etag1),
         body={"title": "Plan the migration, revised"}, record=True)  # fmt: skip
    etag1 = _etag("t1_1", f"{TASKS}/T1", ann)
    call("patch_stale", "PATCH", TASK_1, token=ann, headers=_if_match('"' + "0" * 64 + '"'),
         body={"title": "stale write"}, record=True)  # fmt: skip
    call("patch_missing", "PATCH", TASK_1, token=ann, body={"title": "no If-Match"}, record=True)
    etag3 = _etag("t3_0", f"{TASKS}/T3", ann)
    call("patch_release", "PATCH", f"{TASKS}/T3", token=ann, headers=_if_match(etag3),
         body={"status": "open"}, record=True)  # fmt: skip
    etag1 = _etag("t1_2", f"{TASKS}/T1", ann)
    call("patch_no_claim", "PATCH", TASK_1, token=ann, headers=_if_match(etag1),
         body={"status": "open"}, record=True)  # fmt: skip
    for status in ("verified", "claimed", "evidence_posted", "rejected"):
        call(f"patch_status_{status}", "PATCH", TASK_1, token=ann, headers=_if_match(etag1),
             body={"status": status}, record=True)  # fmt: skip
    for label, body in (
        ("unknown", {"colour": "red"}),
        ("empty", {"title": ""}),
        ("nul", {"title": "a\u0000b"}),
    ):
        call(f"patch_{label}", "PATCH", TASK_1, token=ann, headers=_if_match(etag1), body=body,
             record=True)  # fmt: skip
    call("patch_agent", "PATCH", TASK_1, token=agent, headers=_if_match(etag1),
         body={"title": "an agent writes"}, record=True)  # fmt: skip


def claims() -> None:
    cases = _cases()
    ann, agent, expired = cases["ann"], cases["agent"], cases["expired"]
    claim = f"{BASE}/runs/{RUN_1}/board/tasks/{{}}/claim"
    run_2 = f"{BASE}/runs/{RUN_2}/board/tasks/T8/claim"
    plain = f"{BASE}/runs/{RUN_PLAIN}/board/tasks/P1/claim"
    call("c_nokey", "POST", claim.format("T1"), token=ann, record=True)
    call("c_first", "POST", claim.format("T1"), token=ann, headers=_key("k-1"), record=True)
    call("c_replay", "POST", claim.format("T1"), token=ann, headers=_key("k-1"), record=True)
    call("c_other_task", "POST", claim.format("T9"), token=ann, headers=_key("k-1"), record=True)
    call("c_other_run", "POST", run_2, token=ann, headers=_key("k-1"), record=True)
    call("c_live", "POST", claim.format("T3"), token=ann, headers=_key("k-2"), record=True)
    call("c_evidence", "POST", claim.format("T4"), token=ann, headers=_key("k-3"), record=True)
    call("c_verified", "POST", claim.format("T5"), token=ann, headers=_key("k-4"), record=True)
    call("c_rejected", "POST", claim.format("T6"), token=ann, headers=_key("k-5"), record=True)
    call("c_expired", "POST", claim.format("T2"), token=ann, headers=_key("k-6"), record=True)
    call("c_plain", "POST", plain, token=ann, headers=_key("k-7"), record=True)
    call("c_anon", "POST", claim.format("T9"), headers=_key("k-8"), record=True)
    call("c_expired_token", "POST", claim.format("T9"), token=expired, headers=_key("k-9"),
         record=True)  # fmt: skip
    call("c_agent", "POST", claim.format("T9"), token=agent, headers=_key("k-10"), record=True)


def race() -> None:
    from django.test import Client

    ann = _cases()["ann"]
    path = f"{BASE}/runs/{RUN_1}/board/tasks/T9/claim"
    contenders = 8
    barrier = threading.Barrier(contenders)
    answers: list[dict[str, Any]] = [{} for _ in range(contenders)]

    def one(index: int) -> None:
        client = Client()
        options = {"HTTP_HOST": "localhost", "HTTP_AUTHORIZATION": f"Bearer {ann}",
                   "HTTP_IDEMPOTENCY_KEY": f"race-{index}"}  # fmt: skip
        barrier.wait()
        response = client.post(path, **options)
        answers[index] = {"status": response.status_code,
                          "text": response.content.decode("utf-8", "replace")[:300]}  # fmt: skip

    threads = [threading.Thread(target=one, args=(i,)) for i in range(contenders)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    RESULTS["race"] = answers
    RESULTS["race_store"] = snapshot()
