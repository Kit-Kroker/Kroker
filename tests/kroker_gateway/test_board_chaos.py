"""027 T420 chaos: adversarial rows for the gateway's board routes (paths/board.yaml).

Contract: .workspace/tmp/be4/t420/contract.md. The rows run in one child interpreter
(gateway_board_probes) on the gateway's own settings and URLconf, against a migrated data store
(docker). The gateway runs as kroker_gateway_login, so the database itself refuses a write outside
the role's grants. Tokens are signed here with the keys a local ingest stub publishes (the stub
serves the JWK Set and the project names the gateway reads through IngestClient).

Each row checks its precondition first: the run's tasks answer 200 for the person who owns them, so
a refusal row is never vacuous. A run or task the caller may not see answers 404 not_found, the
same answer a run that does not exist gets.

Assumptions, pinned where they are used: an agent principal's claim or update is refused (401 from
the token, or 403 not_a_person), never a 2xx; a request body the claim does not take is ignored or
refused, and a claim made with it never takes the body's fencing value or claimer; a race of eight
claims with distinct keys lands exactly one 201 and seven 409 task_locked; eight claims with one
key all answer 201 with the one claim; a stale tag is 412 stale_if_match whatever the body.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SRC = REPO / "src"
KIT = REPO / "tests" / "kroker_server"
ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH", "T420_")
ISS, AUD = "kroker", "kroker-gateway"
INGEST = "i" * 32
BILLING, SEARCH, PLAIN, OTHER = "prj_billing_01", "prj_search_01", "prj_plain_01", "prj_other_01"
NAMES = {BILLING: "Billing", SEARCH: "Search", PLAIN: "Plain", OTHER: "Other"}
PLAN2 = [
    "t_open", "t_live", "t_evid", "t_verdict", "t_verdict_no", "t_expired", "t_title",
    "t_stale", "t_race", "t_race_key", "t_idem", "t_patch", "t_nokey", "t_div",
]  # fmt: skip
EXPECTED = {  # the live status and the claim the derivation gives each task of the run
    "t_open": ("open", None),
    "t_live": ("claimed", ("usr_ann_01", 1)),
    "t_evid": ("evidence_posted", ("usr_bob_01", 1)),
    "t_verdict": ("verified", None),
    "t_verdict_no": ("rejected", None),
    "t_expired": ("open", None),
    "t_title": ("open", None),
    "t_div": ("open", None),
}
DB = pytest.mark.docker

sys.path.insert(0, str(KIT))
sys.path.insert(0, str(HERE))
import gateway_board_probes as probes  # noqa: E402
from control_db import control_database  # noqa: E402

# --- tokens and the ingest stub -------------------------------------------------------------------


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk(key) -> dict[str, Any]:
    public = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    return {**public, "kid": "k-rsa", "alg": "RS256", "use": "sig"}


def _claims(sub: str, projects: list[tuple[str, str]], *, owner: bool = False, kind="person"):
    now = int(time.time())
    return {
        "iss": ISS,
        "aud": AUD,
        "sub": sub,
        "iat": now,
        "exp": now + 600,
        "principal": {"id": sub, "kind": kind, "display_name": sub},
        "projects": [{"project_id": p, "role": r} for p, r in projects],
        "brain_space_grants": [],
        "company_owner": owner,
    }


def _tokens(key) -> dict[str, str]:
    def sign(payload: dict[str, Any]) -> str:
        return jwt.encode(payload, key, algorithm="RS256", headers={"kid": "k-rsa"})

    return {
        "ann": sign(_claims("usr_ann_01", [(BILLING, "tech_lead"), (SEARCH, "developer")])),
        "bob": sign(_claims("usr_bob_01", [(BILLING, "developer")])),
        "cara": sign(_claims("usr_cara_01", [(SEARCH, "viewer")])),
        "owen": sign(_claims("usr_owen_01", [], owner=True)),
        "plainer": sign(_claims("usr_pl_01", [(PLAIN, "developer")])),
        "agent": sign(_claims("ses_board_01", [(BILLING, "developer")], kind="agent_session")),
    }


class _IngestHandler(BaseHTTPRequestHandler):
    jwks: dict[str, Any] = {}

    def do_GET(self) -> None:  # noqa: N802 - http.server's name
        if self.headers.get("Authorization") != f"Bearer {INGEST}":
            self.send_response(401)
            self.end_headers()
            return
        path, _, query = self.path.partition("?")
        if path == "/ingest/v1/jwks":
            body = self.jwks
        elif path == "/ingest/v1/projects":
            ids = [i for i in query.split("=", 1)[-1].split(",") if i]
            body = {"items": [{"id": i, "name": NAMES[i]} for i in ids if i in NAMES]}
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: Any) -> None:
        return


# --- the world ------------------------------------------------------------------------------------


def _child(env: dict[str, str]) -> dict[str, Any]:
    """Run `run` in an interpreter of its own on the gateway settings; its last JSON line."""
    command = "import gateway_board_probes as p; p._setup(); p.run(); p._emit()"
    environment = {k: v for k, v in os.environ.items() if not k.startswith(ENV_BLOCK)}
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE)])
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_gateway.settings"
    environment.update(env)
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO, env=environment, capture_output=True, text=True, check=False, timeout=600,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])


@pytest.fixture(scope="module")
def world(signing_key):
    jwks = {"keys": [_jwk(signing_key)]}
    _IngestHandler.jwks = jwks
    server = ThreadingHTTPServer(("127.0.0.1", 0), _IngestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with control_database() as info:
            base = f"127.0.0.1:{info['port']}/data"
            superuser = f"postgresql://postgres:{info['password']}@{base}"
            probes.seed(superuser)
            result = _child(
                {
                    "KROKER_DATA_DSN_GATEWAY": f"postgresql://kroker_gateway_login:gw-chaos@{base}",
                    "KROKER_INGEST_URL": f"http://127.0.0.1:{server.server_port}/ingest/v1",
                    "KROKER_INGEST_TOKEN": INGEST,
                    "T420_TOKENS": json.dumps(_tokens(signing_key)),
                    "T420_ORACLE_DSN": superuser,
                }
            )
    finally:
        server.shutdown()
        server.server_close()
    assert "crash" not in result, result["crash"]
    return result


# --- helpers --------------------------------------------------------------------------------------


def _view(world: dict, name: str) -> dict[str, Any]:
    assert name in world, f"the probe did not record {name}"
    return world[name]


def _json(view: dict[str, Any]) -> Any:
    text = view["text"]
    return json.loads(text) if text[:1] in ("{", "[") else None


def _by_id(view: dict[str, Any]) -> dict[str, dict[str, Any]]:
    assert view["status"] == 200, view
    return {item["id"]: item for item in _json(view)["items"]}


def _claim_rows(snapshot: dict[str, Any], task: str) -> list[list[Any]]:
    return [row for row in snapshot["claims"] if row[1] == f"prj_billing_01:2:{task}"]


def _not_found(view: dict[str, Any]) -> None:
    assert view["status"] == 404, view
    assert _json(view)["code"] == "not_found", view


def _refused_as_stale(view: dict[str, Any]) -> None:
    assert view["status"] == 412, view
    assert _json(view)["code"] == "stale_if_match", view


def _ok(world: dict, name: str, status: int = 200) -> dict[str, Any]:
    view = _view(world, name)
    assert view["status"] == status, view
    return _json(view)


# --- who is asking --------------------------------------------------------------------------------


@DB
@pytest.mark.parametrize("name", ["tasks_anon", "anon_projects"])
def test_a01_a_request_without_a_gateway_token_is_401(world, name):
    _ok(world, "tasks_ann")
    view = _view(world, name)
    assert view["status"] == 401, view
    assert _json(view)["code"] == "unauthenticated", view


@DB
@pytest.mark.parametrize(
    ("name", "statuses"),
    [("claim_anon", (401,)), ("claim_agent", (401, 403)), ("patch_agent", (401, 403))],
)
def test_a02_a_refused_caller_claims_and_updates_nothing(world, name, statuses):
    _ok(world, "tasks_ann")
    view = _view(world, name)
    assert view["status"] in statuses, view
    assert "ses_board_01" not in json.dumps(world["snap_after"]["claims"]), "an agent holds a claim"
    assert "AGENT" not in json.dumps(world["snap_after"]["graphs"])


# --- projects not one's own -----------------------------------------------------------------------


@DB
@pytest.mark.parametrize("name", ["tasks_owen", "tasks_plainer", "tasks_cara"])
def test_b01_a_run_of_a_project_the_caller_is_not_in_is_not_found(world, name):
    _ok(world, "tasks_ann")
    assert _view(world, "tasks_search_cara")["status"] == 200, "control: cara reads Search"
    view = _view(world, name)
    _not_found(view)
    nonexistent = _view(world, "tasks_nope")
    assert (view["status"], _json(view)["code"]) == (
        nonexistent["status"],
        _json(nonexistent)["code"],
    ), "the same answer as a run that does not exist"
    assert "Live task" not in view["text"] and "Open task" not in view["text"]


@DB
@pytest.mark.parametrize(
    "name", ["task_old_ann", "task_wrong_run", "task_cross_run", "tasks_other"]
)
def test_b02_a_task_addressed_by_another_run_or_plan_is_not_found(world, name):
    _ok(world, "task_open_ann")
    _not_found(_view(world, name))


@DB
def test_b03_hostile_ids_on_the_reads_are_never_served_or_faulted(world):
    _ok(world, "tasks_ann")
    for index in range(len(probes.HOSTILE)):
        for route in ("tasks", "task", "stats", "events"):
            view = _view(world, f"hostile_read_{route}_{index}")
            assert view["status"] < 500 and view["status"] != 200, (route, index, view)


# --- the run's tasks ------------------------------------------------------------------------------


@DB
@pytest.mark.parametrize("name", ["tasks_empty", "stats_empty", "events_empty"])
def test_c01_a_run_with_no_tasks_is_not_found(world, name):
    _ok(world, "tasks_ann")
    _not_found(_view(world, name))


@DB
def test_d01_the_run_lists_its_highest_plan_and_never_plan_one(world):
    items = _ok(world, "tasks_ann")["items"]
    assert sorted(item["id"] for item in items) == sorted(PLAN2)
    assert "t_old" not in {item["id"] for item in items}, "plan 1 is not the run's"


@DB
def test_d02_each_status_and_claim_is_derived_from_the_store(world):
    tasks = _by_id(_view(world, "tasks_ann"))
    for task, (status, claim) in EXPECTED.items():
        item = tasks[task]
        assert item["status"] == status, (task, item)
        if claim is None:
            assert item["claim"] is None, (task, item["claim"])
        else:
            assert item["claim"]["claimer"] == claim[0], (task, item["claim"])
            assert item["claim"]["fencing_value"] == claim[1], (task, item["claim"])
            assert item["claim"]["released_at"] is None, (task, item["claim"])
    assert tasks["t_expired"]["claim"] is None, "an expired lease is not a claim on the card"


@DB
def test_d03_divergence_is_marked_and_nowhere_else(world):
    tasks = _by_id(_view(world, "tasks_ann"))
    assert {task for task, item in tasks.items() if item["diverged"]} == {"t_div"}
    assert _ok(world, "task_div_ann")["diverged"] is True


@DB
def test_d04_the_etag_header_is_the_body_tag_and_stable_on_a_reread(world):
    view = _view(world, "task_open_ann")
    assert view["status"] == 200, view
    tag = _json(view)["etag"]
    assert view["etag"] == tag and len(tag) == 66 and tag.startswith('"'), (view["etag"], tag)
    assert _by_id(_view(world, "tasks_ann"))["t_open"]["etag"] == tag


@DB
def test_d05_events_are_the_runs_own_oldest_first_and_kinded(world):
    items = _ok(world, "events_ann")["items"]
    assert len(items) == 15, len(items)  # 14 tasks, t_live has two events
    assert {item["kind"] for item in items} <= {"task_added", "status_changed"}
    assert {item["task"] for item in items} <= set(PLAN2), "a task of another run or plan"
    assert "s_open" not in {item["task"] for item in items}
    stamps = [item["time"] for item in items]
    assert stamps == sorted(stamps), "oldest first"
    live = [item for item in items if item["task"] == "t_live"]
    assert [item["kind"] for item in live] == ["task_added", "status_changed"], live


@DB
def test_d06_the_counts_are_the_list_counts_per_column(world):
    stats = _ok(world, "stats_ann")
    assert set(stats) == {"open", "claimed", "evidence_posted", "verified", "rejected"}
    counted = Counter(item["status"] for item in _ok(world, "tasks_ann")["items"])
    assert {k: stats[k] for k in counted} == dict(counted)
    assert sum(stats.values()) == len(PLAN2)


@DB
def test_d07_the_projects_are_the_callers_with_a_board_and_no_query_widens_them(world):
    projects = _ok(world, "projects_ann")["items"]
    assert {(p["id"], p["name"]) for p in projects} == {(BILLING, "Billing"), (SEARCH, "Search")}
    assert _ok(world, "projects_ann_query") == _ok(world, "projects_ann"), "no query is taken"
    assert _ok(world, "projects_plainer")["items"] == []
    assert _ok(world, "projects_owen")["items"] == []


# --- claims ---------------------------------------------------------------------------------------


@DB
def test_e01_a_claim_of_an_open_task_is_201_for_the_caller_with_a_twenty_minute_lease(world):
    claim = _ok(world, "claim_open_ann", 201)
    assert claim["claimer"] == "usr_ann_01" and claim["fencing_value"] == 1, claim
    assert claim["released_at"] is None and claim["id"] and " " not in claim["id"], claim
    lease = datetime.fromisoformat(claim["lease_expires_at"].replace("Z", "+00:00"))
    remaining = (lease - datetime.now(UTC)).total_seconds()
    assert 1080 <= remaining <= 1320, remaining


@DB
@pytest.mark.parametrize(
    ("name", "task"), [("claim_live_bob", "t_live"), ("claim_evid_ann", "t_evid"),
                       ("claim_verdict_ann", "t_verdict")],
)  # fmt: skip
def test_e02_a_task_under_a_live_claim_verdict_or_evidence_is_409_task_locked(world, name, task):
    _ok(world, "claim_open_ann", 201)
    view = _view(world, name)
    assert view["status"] == 409 and _json(view)["code"] == "task_locked", view
    assert len(_claim_rows(world["snap_before"], task)) == len(
        _claim_rows(world["snap_after"], task)
    ), f"{task} gained a claim row"


@DB
def test_e03_an_expired_unreleased_claim_is_released_first_and_the_caller_takes_the_task(world):
    before = _ok(world, "task_expired_before")
    assert before["status"] == "open" and before["claim"] is None, before
    claim = _ok(world, "claim_expired_ann", 201)
    assert claim["claimer"] == "usr_ann_01" and claim["fencing_value"] == 2, claim
    released = [row for row in _claim_rows(world["snap_after"], "t_expired") if row[0] == "clm_exp"]
    assert released and released[0][4] is True, "bob's expired claim was not released"
    after = _ok(world, "task_expired_after")
    assert after["status"] == "claimed" and after["claim"]["claimer"] == "usr_ann_01", after


@DB
def test_e04_the_same_key_on_the_same_task_replays_the_same_claim(world):
    first, again = _ok(world, "idem_first", 201), _ok(world, "idem_replay", 201)
    assert first["id"] == again["id"], (first, again)
    assert len(_claim_rows(world["snap_after"], "t_idem")) == 1


@DB
@pytest.mark.parametrize("name", ["idem_other_task", "idem_other_run"])
def test_e05_a_key_reused_on_another_task_or_run_is_409_idempotency_mismatch(world, name):
    _ok(world, "idem_first", 201)
    view = _view(world, name)
    assert view["status"] == 409 and _json(view)["code"] == "idempotency_mismatch", view
    assert len(_claim_rows(world["snap_after"], "t_open")) == 1, "a key made a second claim"
    assert not [r for r in world["snap_after"]["claims"] if r[1] == "prj_search_01:1:s_open"]


@DB
def test_e06_another_principal_replaying_a_key_is_refused_and_learns_no_claim(world):
    first = _ok(world, "idem_first", 201)
    view = _view(world, "idem_other_principal")
    assert view["status"] in (409, 403), view
    assert first["id"] not in view["text"], "another principal read the first claim"


@DB
def test_e07_eight_claims_with_distinct_keys_land_exactly_one_201(world):
    views = world["race_distinct"]
    assert all("raised" not in view for view in views), views
    assert sorted(view["status"] for view in views) == [201] + [409] * 7, views
    losers = [view for view in views if view["status"] == 409]
    assert all(_json(view)["code"] == "task_locked" for view in losers)
    assert len(_claim_rows(world["snap_after"], "t_race")) == 1, "one live claim, not many"


@DB
def test_e08_eight_claims_with_one_key_all_answer_the_one_claim(world):
    views = world["race_same_key"]
    assert all(view["status"] == 201 for view in views), [v["status"] for v in views]
    assert len({_json(view)["id"] for view in views}) == 1, "one claim behind the key"
    assert len(_claim_rows(world["snap_after"], "t_race_key")) == 1


@DB
@pytest.mark.parametrize(("name", "status"), [("claim_cara_search", 403), ("claim_owen", 404)])
def test_e09_a_viewer_or_a_stranger_cannot_claim(world, name, status):
    _ok(world, "claim_open_ann", 201)
    view = _view(world, name)
    assert view["status"] == status, view
    assert view["status"] < 500 and "claimer" not in view["text"], view


@DB
def test_e10_a_claim_takes_no_body_and_never_the_body_s_fencing_or_claimer(world):
    view = _view(world, "claim_body")
    assert view["status"] in (201, 400, 422), view
    if view["status"] == 201:
        claim = _json(view)
        assert claim["fencing_value"] != 99 and claim["claimer"] == "usr_ann_01", claim


@DB
def test_e11_a_claim_without_its_idempotency_key_is_refused_and_writes_nothing(world):
    view = _view(world, "claim_nokey")
    assert view["status"] in (400, 422), view
    assert not _claim_rows(world["snap_after"], "t_nokey")


@DB
def test_e12_hostile_ids_on_claims_are_never_2xx_or_5xx_and_write_no_claim(world):
    _ok(world, "claim_open_ann", 201)
    for index in range(len(probes.HOSTILE)):
        for route in ("hostile_claim_task", "hostile_claim_run"):
            view = _view(world, f"{route}_{index}")
            assert view["status"] < 500 and view["status"] not in (200, 201), (route, index, view)
    assert world["snap_hostile"]["claims"] == world["snap_after"]["claims"]


# --- updates --------------------------------------------------------------------------------------


@DB
def test_f01_a_title_update_with_the_current_tag_is_200_with_a_new_tag(world):
    task = _ok(world, "patch_title")
    assert task["title"] == "New title", task
    assert _view(world, "patch_title")["etag"] == task["etag"]
    assert task["etag"] != world["etag_patch_old"]["etag"], "the tag moves with the card"


@DB
def test_f02_a_title_update_keeps_the_other_members_of_the_graph(world):
    _ok(world, "patch_graph_title")
    graph = json.loads(_row(world["snap_after"]["graphs"], "prj_billing_01:2:t_title")[1])
    assert graph == {"title": "New title", "deps": ["t_open"], "kind": "code"}, graph


def _row(rows: list[list[Any]], key: str) -> list[Any]:
    return next(row for row in rows if row[0] == key)


@DB
@pytest.mark.parametrize("name", ["patch_no_ifmatch", "patch_stale", "patch_stale_after_claim"])
def test_f03_a_missing_or_stale_tag_is_412_and_nothing_is_written(world, name):
    _ok(world, "patch_title")
    _refused_as_stale(_view(world, name))
    assert "STALE WRITE" not in json.dumps(world["snap_after"]["graphs"])


@DB
def test_f04_six_updates_with_one_tag_land_one_and_the_rest_are_412(world):
    views = world["patch_race"]
    assert all("raised" not in view for view in views), views
    winners = [view for view in views if view["status"] == 200]
    assert len(winners) == 1, [view["status"] for view in views]
    assert all(view["status"] == 412 for view in views if view["status"] != 200), views
    stored = json.loads(_row(world["snap_after"]["graphs"], "prj_billing_01:2:t_stale")[1])
    assert stored["title"] == json.loads(winners[0]["text"])["title"], stored


@DB
@pytest.mark.parametrize("status", ["verified", "rejected", "claimed", "evidence_posted"])
def test_f05_a_column_a_person_may_not_set_is_422_and_the_tag_does_not_move(world, status):
    view = _view(world, f"patch_status_{status}")
    assert view["status"] == 422 and _json(view)["code"] == "validation_failed", view
    assert world["etag_status"]["before"] == world["etag_status"]["after"]


@DB
@pytest.mark.parametrize(
    "name",
    ["patch_bad_unknown_field", "patch_bad_empty_title", "patch_bad_nul_title",
     "patch_bad_number_title", "patch_bad_engine_status"],
)  # fmt: skip
def test_f06_a_patch_outside_title_and_status_or_of_the_wrong_form_is_422(world, name):
    view = _view(world, name)
    assert view["status"] == 422 and _json(view)["code"] == "validation_failed", view
    graph = json.loads(_row(world["snap_after"]["graphs"], "prj_billing_01:2:t_patch")[1])
    assert graph["title"] == "New title", graph


@DB
@pytest.mark.parametrize("name", ["patch_raw", "patch_array"])
def test_f07_a_body_that_is_not_an_object_is_refused(world, name):
    _ok(world, "patch_title")
    view = _view(world, name)
    assert 400 <= view["status"] < 500, view


@DB
def test_f08_open_releases_the_callers_own_live_claim_and_no_one_elses(world):
    _ok(world, "task_live_after_bob")
    kept = _json(_view(world, "task_live_after_bob"))["claim"]
    assert kept["claimer"] == "usr_ann_01" and kept["released_at"] is None, "bob released ann's"
    refused_bob = _view(world, "release_bob_other")
    assert refused_bob["status"] == 422, refused_bob
    refused_none = _view(world, "release_none")
    assert refused_none["status"] == 422, refused_none
    released = _ok(world, "release_ann_open")
    assert released["status"] == "open" and released["claim"] is None, released
    assert _ok(world, "task_open_after")["claim"] is None
    assert _ok(world, "release_ann_live")["claim"] is None


@DB
@pytest.mark.parametrize(
    ("name", "statuses"),
    [("patch_agent", (401, 403)), ("patch_cara", (403,)), ("patch_owen", (404,))],
)
def test_f09_a_stranger_or_agent_cannot_update_a_card(world, name, statuses):
    _ok(world, "patch_title")
    view = _view(world, name)
    assert view["status"] in statuses, view
    assert "CARA" not in json.dumps(world["snap_after"]["graphs"])
    assert "AGENT" not in json.dumps(world["snap_after"]["graphs"])


@DB
def test_f10_hostile_ids_on_updates_are_never_served_or_faulted(world):
    _ok(world, "patch_title")
    for index in range(len(probes.HOSTILE)):
        view = _view(world, f"hostile_patch_{index}")
        assert view["status"] < 500 and view["status"] != 200, (index, view)


# --- what the gateway writes ----------------------------------------------------------------------


@DB
def test_g01_the_gateway_writes_claims_and_titles_and_nothing_the_engine_owns(world):
    _ok(world, "claim_open_ann", 201)
    _ok(world, "patch_graph_title")
    before, after = world["snap_before"], world["snap_after"]
    for table in ("states", "events", "verdicts", "evidence"):
        assert before[table] == after[table], f"{table} changed under the gateway"
    assert after["states"] == world["snap_hostile"]["states"]
    changed = {
        row[0] for row in after["graphs"]
        if row not in before["graphs"]
    }  # fmt: skip
    assert changed <= {
        "prj_billing_01:2:t_patch",
        "prj_billing_01:2:t_title",
        "prj_billing_01:2:t_stale",
    }, changed  # noqa: E501
    assert world["snap_hostile"]["graphs"] == after["graphs"], "a hostile id wrote a card"


def test_g02_the_gateway_never_imports_kroker_server():
    offenders = []
    for path in sorted((SRC / "kroker_gateway").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(name.split(".")[0] == "kroker_server" for name in names):
                offenders.append(f"{path.name}: {names}")
    assert not offenders, offenders


@DB
def test_w90_a_task_with_evidence_cannot_be_opened_by_its_claimer(world):
    """Found by review: it released the claim the evidence was posted under."""
    assert world["release_bob_evid"]["status"] == 422, world["release_bob_evid"]
    assert world["snap_after_evid"] == world["snap_before_evid"]
