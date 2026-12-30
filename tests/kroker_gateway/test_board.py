"""027 T420: the board routes of the gateway, against a real store (docs/data-model) (FR-SWM-034).

Contract: .workspace/tmp/be4/t420/contract.md. Real Postgres as the kroker_gateway_login role, HTTP
through Django's test client in a child interpreter on kroker_gateway's settings, tokens signed by
the test key, the ingest service stood in by a local stub (board_kit.py holds all of it). Rows: a
(credentials), h (hostile ids), n (not found), p (projects), t (task lists and reads), e (events),
s (stats), w (writes: title, release, refusals), i (the import rule). The claim routes and the
idempotency ledger are test_idempotency.py's. Every row is RED until the board routes exist.
"""

from __future__ import annotations

import hashlib
import json

import pytest
from board_kit import BILLING, IngestStub, make_keys, store, world

PROBLEM = "application/problem+json"
TITLES = {
    "T1": "Plan the migration", "T2": "Write the migration", "T3": "Review the schema",
    "T4": "Build the importer", "T5": "Ship the adapter", "T6": "Retire the old job",
    "T7": "Document the flags", "T9": "Race me for it",
}  # fmt: skip
STATUS = {
    "T1": "open", "T2": "open", "T3": "claimed", "T4": "evidence_posted", "T5": "verified",
    "T6": "rejected", "T7": "open", "T9": "open",
}  # fmt: skip
EVENTS = [
    ("T1", "task_added"), ("T2", "task_added"), ("T3", "task_added"), ("T4", "task_added"),
    ("T5", "task_added"), ("T6", "task_added"), ("T7", "task_added"), ("T9", "task_added"),
    ("T5", "status_changed"), ("T6", "status_changed"),
]  # fmt: skip

pytestmark = pytest.mark.docker


def _body(view: dict):
    return view["body"]


def _ok(view: dict, status: int = 200):
    assert view["status"] == status, view
    assert _body(view) is not None, view
    return _body(view)


def _problem(view: dict, status: int, code: str | None = None) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    if code is not None:
        assert (_body(view) or {}).get("code") == code, view


def _changed(view: dict) -> set[str]:
    """The zones the request changed, by name; the store is read before and after it."""
    assert "before" in view and "after" in view, view
    return {zone for zone in view["before"] if view["before"][zone] != view["after"][zone]}


def _tasks(view: dict) -> dict[str, dict]:
    return {item["id"]: item for item in _ok(view)["items"]}


def _canonical_etag(task: dict) -> str:
    """The ETag of the contract: sha-256 of the task's other members, as canonical JSON."""
    members = {name: value for name, value in task.items() if name != "etag"}
    text = json.dumps(members, sort_keys=True, separators=(",", ":"))
    return '"' + hashlib.sha256(text.encode("utf-8")).hexdigest() + '"'


@pytest.fixture(scope="module")
def keys():
    return make_keys()


@pytest.fixture(scope="module")
def stub(keys):
    with IngestStub(keys.jwks()) as running:
        yield running


@pytest.fixture(scope="module")
def db():
    with store() as running:
        yield running


@pytest.fixture(scope="module")
def reads(db, stub, keys):
    return world("reads", db, stub, keys)


@pytest.fixture(scope="module")
def writes(db, stub, keys):
    return world("writes", db, stub, keys)


# --- credentials: GatewayAuth answers before anything is read ------------------------------------


def test_a01_a_request_with_no_bearer_is_401_before_the_run_is_read(reads):
    _problem(reads["anon"], 401, "unauthenticated")


def test_a02_a_browser_session_cookie_alone_is_401(reads):
    _problem(reads["cookie"], 401, "unauthenticated")


def test_a03_the_ingest_plane_token_is_not_a_gateway_token(reads):
    _problem(reads["plane"], 401, "unauthenticated")


def test_a04_an_expired_gateway_token_is_401(reads):
    _problem(reads["expired"], 401, "unauthenticated")


def test_a05_a_patch_with_no_bearer_is_401_not_412(reads):
    _problem(reads["anon_patch"], 401, "unauthenticated")


# --- hostile ids: never a 500, and a 4xx is a problem document ------------------------------------


@pytest.mark.parametrize("name", [f"hostile_get_{i}" for i in range(6)] + ["hostile_claim"])
def test_h01_a_hostile_id_is_never_a_500(reads, name):
    view = reads[name]
    if name == "hostile_get_2":  # its %2F makes path segments: no route, the framework's 404
        assert view["status"] == 404, view
        return
    assert view["status"] < 500, view
    if 400 <= view["status"] < 500:
        assert view["content_type"].startswith(PROBLEM), view


# --- not found: a run with no tasks and a run of another project answer the same ------------------


def test_n01_a_run_with_no_tasks_is_404_not_found(reads):
    _problem(reads["run_empty"], 404, "not_found")


def test_n02_a_run_of_a_project_outside_the_token_gives_the_same_404(reads):
    _problem(reads["run_plain"], 404, "not_found")
    assert reads["run_plain"]["status"] == reads["run_empty"]["status"]
    assert _body(reads["run_plain"])["code"] == _body(reads["run_empty"])["code"]


def test_n03_an_unknown_task_and_a_task_of_another_project_are_404(reads):
    _problem(reads["task_unknown"], 404, "not_found")
    _problem(reads["task_plain"], 404, "not_found")


# --- projects: the token's projects that have tasks, named by the ingest lookup -------------------


def test_p01_board_projects_lists_only_the_token_projects_that_have_tasks_by_name(reads):
    assert _ok(reads["projects"])["items"] == [{"id": BILLING, "name": "Billing"}]


def test_p02_the_names_come_from_one_ingest_lookup_with_the_plane_token(stub):
    lookups = [r for r in stub.requests if r["path"] == "/ingest/v1/projects"]
    assert lookups, stub.requests
    assert all(r["authorized"] for r in lookups), lookups
    assert any(BILLING in r["query"] for r in lookups), lookups


# --- task lists and reads -----------------------------------------------------------------------


def test_t01_the_run_lists_its_highest_plans_tasks_with_no_next_page(reads):
    body = _ok(reads["tasks"])
    assert body["page"] == {"next_cursor": None}, body["page"]
    assert set(_tasks(reads["tasks"])) == set(TITLES), sorted(_tasks(reads["tasks"]))


def test_t02_each_task_has_its_title_and_its_status_from_the_store(reads):
    tasks = _tasks(reads["tasks"])
    assert {t: tasks[t]["title"] for t in TITLES} == TITLES
    assert {t: tasks[t]["status"] for t in TITLES} == STATUS


def test_t03_the_claim_is_the_live_one_and_diverged_marks_the_live_and_authority_mismatch(reads):
    tasks = _tasks(reads["tasks"])
    assert tasks["T3"]["claim"]["claimer"] == "usr_ann", tasks["T3"]
    assert tasks["T3"]["claim"]["released_at"] is None, tasks["T3"]
    assert tasks["T4"]["claim"]["id"] == "clm_4", tasks["T4"]  # evidence posted, not released
    assert tasks["T2"]["claim"] is None, tasks["T2"]  # the claim's lease has run out
    assert tasks["T5"]["claim"] is None and tasks["T1"]["claim"] is None, tasks
    assert {t for t, task in tasks.items() if task["diverged"]} == {"T7"}, tasks


def test_t04_a_task_read_carries_its_strong_etag_as_the_header_and_as_the_body(reads):
    view = reads["task_t3"]
    task = _ok(view)
    assert view["etag"] == task["etag"], view
    assert task["etag"].startswith('"') and len(task["etag"]) == 66, task["etag"]
    assert task["etag"] == _canonical_etag(task), task


# --- events and stats ---------------------------------------------------------------------------


def test_e01_events_are_the_runs_tasks_oldest_first_with_task_added_or_status_changed(reads):
    items = _ok(reads["events"])["items"]
    assert [(i["task"], i["kind"]) for i in items] == EVENTS, items
    assert all(set(i) == {"time", "kind", "task", "actor"} for i in items), items[0]


def test_s01_stats_count_the_run_s_tasks_per_column(reads):
    assert _ok(reads["stats"]) == {
        "open": 4, "claimed": 1, "evidence_posted": 1, "verified": 1, "rejected": 1,
    }  # fmt: skip


# --- writes: the title, the release, and the refusals --------------------------------------------


def test_w01_a_title_patch_with_the_current_etag_is_200_and_moves_the_etag(writes):
    view = writes["patch_title"]
    task = _ok(view)
    assert task["title"] == "Plan the migration, revised", task
    assert view["etag"] == task["etag"] != writes["t1_0"]["etag"], view
    assert _changed(view) == {"tasks"}, _changed(view)


def test_w02_a_stale_if_match_is_412_and_writes_nothing(writes):
    _problem(writes["patch_stale"], 412, "stale_if_match")
    assert _changed(writes["patch_stale"]) == set()


def test_w03_a_patch_with_no_if_match_is_412_and_writes_nothing(writes):
    _problem(writes["patch_missing"], 412, "stale_if_match")
    assert _changed(writes["patch_missing"]) == set()


def test_w04_open_releases_the_callers_live_claim_and_the_task_is_open(writes):
    view = writes["patch_release"]
    task = _ok(view)
    assert task["status"] == "open" and task["claim"] is None, task
    assert _changed(view) <= {"claims"}, _changed(view)
    released = [row for row in view["after"]["claims"] if row[0] == "clm_3"]
    assert released and released[0][4] is not None, view["after"]["claims"]


def test_w05_open_with_no_live_claim_of_the_callers_is_422_and_writes_nothing(writes):
    _problem(writes["patch_no_claim"], 422, "validation_failed")
    assert _changed(writes["patch_no_claim"]) == set()


@pytest.mark.parametrize("status", ["verified", "claimed", "evidence_posted", "rejected"])
def test_w06_a_person_may_not_set_a_column_the_kroker_owns_and_nothing_is_written(writes, status):
    view = writes[f"patch_status_{status}"]
    _problem(view, 422, "validation_failed")
    assert _changed(view) == set(), _changed(view)


@pytest.mark.parametrize("label", ["unknown", "empty", "nul"])
def test_w07_an_unknown_field_an_empty_title_or_a_nul_is_422_and_writes_nothing(writes, label):
    view = writes[f"patch_{label}"]
    _problem(view, 422, "validation_failed")
    assert _changed(view) == set(), _changed(view)


def test_w08_an_agent_session_may_not_update_a_task_as_a_person(writes):
    view = writes["patch_agent"]
    _problem(view, 403, "not_a_person")
    assert _changed(view) == set(), _changed(view)


# --- the import rule ----------------------------------------------------------------------------


def test_i01_the_gateway_loads_no_kroker_server_module_while_serving_the_board(reads):
    _ok(reads["tasks"])  # the rule means something only once the board is served
    assert reads["imports"] == [], reads["imports"]
