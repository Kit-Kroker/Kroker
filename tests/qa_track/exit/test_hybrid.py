"""Q605: the hybrid exit, on the split topology. AS-HYB-01 to 04 (exact names; the scenario map).

Marker `qa_stack`. Run on the split topology (T807's `deploy/split/*.yml`); the composed runner
(run_exit.py) runs this module only with `--topology split`.

A PAID RUN, ruling 9. test_as_hyb_01 and test_as_hyb_02 start a chain run and a swarm run,
each of which spends tokens. The fixture `hybrid_runs` starts them only after the cost estimate is
announced in `paid_run.json` in the state directory: `estimate_usd` (a positive number) and
`announced_at` (a timestamp no later than the moment the first paid step starts). Without it every
test here skips by name and nothing is started. The estimate is the orchestrator's to announce; this
module enforces the gate. test_as_hyb_03 and test_as_hyb_04 read records only and spend nothing.

The tests:

- test_as_hyb_01: a chain run started from the console completes through merge. Its activities ran
  on workers inside the data plane (their identities name hosts from `data_worker_hosts`), which
  reach the control plane by outbound connections only. The no-connection-from-C-into-D half is
  test_split_plane.py's (AS-HYB-05); this test binds the run's completion across the split.
- test_as_hyb_02: a swarm run started across the split reaches the merge gate (AS-HYB-02, as in
  User Story 4).
- test_as_hyb_03: the control store, after both runs, holds no class-A field, and every class-B
  field is stored encrypted with the customer-held key. The schema is read from the dump; the
  plaintext canary is absent from every encoding of the dump; each class-B cell carries the envelope
  prefix and the customer key id.
- test_as_hyb_04: the records half of AS-HYB-04. The class-B ciphertext the browser shows is decoded
  by the codec endpoint on the data-plane origin, inside the customer network, and the canary comes
  back decoded. The browser half is qa/e2e/specs/exit/hybrid.pw.ts (AS-HYB-04: the decoded title and
  chat message render, and title search is not offered).

Class-B fields come from data-model.md's control-store table: project (name, goal, description),
chat_thread (title), chat_message (text), chat_card (rows), proposal (now, proposed, why) and
automation (name). The audit entry's quoted titles are class B only sometimes; they are not checked
here (named as a gap, not silently passed).

Run-time bindings (each skip-named when absent):
- `hybrid.json` (T807): {"control_origin", "data_plane_origin", "up": {"argv": [...]}, ...}, the
  split topology's origins. Shape owned by test_split_plane.py.
- `hybrid_exit.json` (the hybrid exit drill, T807): {
    "project_id": "prj_...",
    "chain": {"body": {...}},  "swarm": {"body": {...}},  # POST /runs bodies, as Pat's runs
    "data_worker_hosts": ["..."],  # hostnames of the workers inside network D
    "history": {"argv": [..., "{workflow_id}"]},  # prints a run's history JSON (temporal show)
    "dump": {"argv": [...]},  # prints the control store's schema and data as text
    "class_b_cells": {"argv": [...]},  # prints JSON [{"table", "column", "value"}] (class-B cells)
    "class_b": {"envelope_prefix": "...", "key_id": "..."},  # the customer-held key's envelope
    "canary": "QA-HYB-..."  # a plaintext marker seeded in the class-B fields by the drill
  }
  Each argv is run as given; this module invents no command of its own.
- `paid_run.json` (ruling 9): {"estimate_usd": 12.5, "announced_at": "2026-12-22T09:00:00Z"}.
- `principals.json` (Q401): Pat's bearer (starts the runs); Tess's bearer (the gateway token).
- `stack.json`: not read; the origins come from hybrid.json.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.qa_track.adversarial import scan
from tests.qa_track.stack import api, driver, seed

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
HYBRID_FILE = STATE / "hybrid.json"
HYBRID_EXIT_FILE = STATE / "hybrid_exit.json"
PAID_RUN_FILE = STATE / "paid_run.json"
PRINCIPALS_FILE = STATE / "principals.json"
DATA_PREFIX = "/data/v1"
HTTP_TIMEOUT_SECONDS = 60
HYBRID_RUNS_FILE = STATE / "hybrid_runs.json"
ACTIVITY_STARTED = "EVENT_TYPE_ACTIVITY_TASK_STARTED"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
COMMAND_TIMEOUT_SECONDS = 900
POLL_SECONDS = 30
RUN_TIMEOUT_SECONDS = 6 * 60 * 60
MERGE_GATE = "at_merge_gate"
COMPLETED = "completed"
ENCRYPTED = "encrypted/kroker-v1"

# The control store's tables and their class, as data-model.md's control-store table states them.
# A table missing from this map fails the schema check: an unknown table could hold class A.
CONTROL_TABLE_CLASSES: dict[str, str] = {
    "company": "D",
    "person": "D",
    "membership": "D",
    "invite": "D",
    "pat": "D",
    "person_preference": "D",
    "bootstrap_link": "D",
    "project": "B,C",
    "project_repository": "C",
    "deciders": "C",
    "chat_thread": "B,C",
    "chat_participant": "D",
    "chat_message": "B",
    "chat_card": "B,C",
    "definition": "C",
    "definition_version": "C",
    "definition_draft": "C",
    "live_pointer": "C",
    "proposal": "B,C",
    "automation": "B,C",
    "connection": "C",
    "binding": "C",
    "agent_access_grant": "C",
    "model_source": "C",
    "model_routing": "C",
    "budget": "C",
    "agent_connection": "D",
    "quota_setting": "C",
    "brain_space_setting": "C",
    "licence": "D",
    "audit_entry": "D,B",
    "event_hint": "D",
    "idempotency_key": "D",
    "data_plane_heartbeat": "D",
}
# The class-B columns data-model.md names per table (the cells the scan must find encrypted).
CLASS_B_COLUMNS: dict[str, tuple[str, ...]] = {
    "project": ("name", "goal", "description"),
    "chat_thread": ("title",),
    "chat_message": ("text",),
    "chat_card": ("rows",),
    "proposal": ("now", "proposed", "why"),
    "automation": ("name",),
}


# ---------------------------------------------------------------- the gate and the artifacts


def _paid_run_gate() -> dict[str, Any]:
    """Refuses to spend until the cost estimate is announced (ruling 9)."""
    try:
        gate = seed.read_json(
            PAID_RUN_FILE, unblock="ruling 9 (the announced estimate)", what=PAID_RUN_FILE.name
        )
    except seed.SeedBlocked as blocked:
        pytest.skip(f"PAID RUN, not started: {blocked}")
    estimate = gate.get("estimate_usd") if isinstance(gate, dict) else None
    announced = gate.get("announced_at") if isinstance(gate, dict) else None
    if not isinstance(estimate, (int, float)) or estimate <= 0:
        pytest.skip("ruling 9: paid_run.json names no positive estimate_usd")
    if not isinstance(announced, str) or not announced:
        pytest.skip("ruling 9: paid_run.json names no announced_at")
    try:
        when = datetime.fromisoformat(announced)
    except ValueError:
        pytest.skip("ruling 9: paid_run.json's announced_at is not an ISO timestamp")
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    if when > datetime.now(UTC):
        pytest.skip("ruling 9: the estimate is announced in the future; nothing may start yet")
    return gate


def _artifact(path, unblock: str) -> dict[str, Any]:
    try:
        config = seed.read_json(path, unblock=unblock, what=path.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))
    if not isinstance(config, dict):
        pytest.skip(f"{unblock}: {path.name} is not an object")
    return config


def _hybrid() -> dict[str, Any]:
    config = _artifact(HYBRID_FILE, "T807")
    for key in ("control_origin", "data_plane_origin"):
        if not config.get(key):
            pytest.skip(f"T807: {HYBRID_FILE.name} names no {key!r}")
    return config


def _exit() -> dict[str, Any]:
    config = _artifact(HYBRID_EXIT_FILE, "T807 (the hybrid exit drill)")
    for key in (
        "project_id",
        "chain",
        "swarm",
        "data_worker_hosts",
        "history",
        "dump",
        "class_b_cells",
        "class_b",
        "canary",
    ):
        if not config.get(key):
            pytest.skip(f"T807: {HYBRID_EXIT_FILE.name} names no {key!r}")
    return config


def _token(key: str) -> str:
    principals = _artifact(PRINCIPALS_FILE, "T410 / Q401")
    entry = principals.get(key)
    if not isinstance(entry, dict) or not isinstance(entry.get("token"), str):
        pytest.skip(f"T410 / Q401: {PRINCIPALS_FILE.name} holds no token for {key!r}")
    return entry["token"]


def _run_argv(
    argv: Iterable[str], *, workflow_id: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Runs one argv from an artifact; {workflow_id} is the only substitution. No shell."""
    parts = [str(part).replace("{workflow_id}", workflow_id or "") for part in argv]
    return subprocess.run(  # noqa: S603 - argv comes from the hybrid exit drill's artifact
        parts,
        cwd=driver.REPO_ROOT,
        env=driver.compose_environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )


# ---------------------------------------------------------------- the data plane (codec, gateway)


def _data(
    method: str, base: str, path: str, *, token: str, body: dict[str, Any] | None = None
) -> tuple[int, Any]:
    """One data-plane request with a gateway token; a refusal is returned, not raised."""
    headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(  # noqa: S310 - the origin is the split topology's own
        base.rstrip("/") + DATA_PREFIX + path, data=data, method=method, headers=headers
    )
    try:
        with _OPENER.open(request, timeout=HTTP_TIMEOUT_SECONDS) as answer:
            raw = answer.read()
            return answer.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as refused:
        raw = refused.read()
        return refused.code, (json.loads(raw) if raw else None)


def _gateway_token(origin: str) -> str:
    """Tess's gateway token for the data plane (identity_mintGatewayToken). Never printed."""
    status, body = api.Client(origin, bearer=_token("tess")).call("POST", "/gateway-tokens", {})
    assert status in (200, 201), f"minting Tess's gateway token answered {status}"
    token = body.get("access_token") if isinstance(body, dict) else None
    if not token:
        pytest.fail("the gateway-token mint answered no access_token")
    return str(token)


# ---------------------------------------------------------------- the paid runs (fixture)


def _start(client: api.Client, body: dict[str, Any], label: str) -> str:
    status, answer = client.call(
        "POST",
        "/runs",
        {**body, "goal": f"{body.get('goal', 'hybrid exit')} {label}"},
        key=str(uuid.uuid4()),
    )
    assert status in (200, 201), f"starting the {label} run answered {status}: {answer!r}"
    run_id = answer.get("id") if isinstance(answer, dict) else None
    if not run_id:
        pytest.fail(f"starting the {label} run returned no id")
    return str(run_id)


def _await(client: api.Client, run_id: str, accept: set[str]) -> dict[str, Any]:
    """Polls the run until its state is one of `accept`, or it is terminal and not accepted."""
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    while True:
        status, run = client.call("GET", f"/runs/{run_id}")
        assert status == 200, f"GET the run {run_id} answered {status}"
        state = str(run.get("state", ""))
        outcome = run.get("outcome")
        if state in accept:
            return run
        if outcome in {"failed", "rejected", "cancelled"}:
            pytest.fail(f"run {run_id} ended {outcome!r} before {sorted(accept)}")
        if time.monotonic() >= deadline:
            pytest.fail(f"run {run_id} did not reach {sorted(accept)} in {RUN_TIMEOUT_SECONDS}s")
        time.sleep(POLL_SECONDS)


def _record_runs(ids: dict[str, str]) -> None:
    """Writes the run ids the starter has started: the records halves read them, start nothing."""
    HYBRID_RUNS_FILE.parent.mkdir(parents=True, exist_ok=True)
    HYBRID_RUNS_FILE.write_text(json.dumps(ids, indent=2) + "\n", encoding="utf-8")


@pytest.fixture(scope="module")
def recorded() -> dict[str, Any]:
    """The records halves' read-only view: the run ids the starter recorded, and the configs. It
    starts no run and spends nothing; a run that was never started skips by name."""
    ids = _artifact(HYBRID_RUNS_FILE, "AS-HYB-01/02 (the paid starter has not run yet)")
    for key in ("chain_id", "swarm_id"):
        if not ids.get(key):
            pytest.skip(f"AS-HYB-01/02 recorded no {key}: the records halves have no run to read")
    return {
        "chain_id": ids["chain_id"],
        "swarm_id": ids["swarm_id"],
        "hybrid": _hybrid(),
        "exit": _exit(),
    }


@pytest.fixture(scope="module")
def hybrid_runs() -> dict[str, Any]:
    """Starts the chain run, then the swarm run, one after another (one paid run at a time)."""
    _paid_run_gate()
    hybrid = _hybrid()
    exit_config = _exit()
    pat = api.Client(hybrid["control_origin"], bearer=_token("pat"))
    chain_id = _start(pat, exit_config["chain"]["body"], "chain")
    _record_runs({"chain_id": chain_id})
    chain = _await(pat, chain_id, {COMPLETED})
    swarm_id = _start(pat, exit_config["swarm"]["body"], "swarm")
    _record_runs({"chain_id": chain_id, "swarm_id": swarm_id})
    swarm = _await(pat, swarm_id, {MERGE_GATE, COMPLETED})
    return {
        "chain_id": chain_id,
        "chain": chain,
        "swarm_id": swarm_id,
        "swarm": swarm,
        "hybrid": hybrid,
        "exit": exit_config,
    }


# ---------------------------------------------------------------- AS-HYB-01


def _worker_hosts(exit_config: dict[str, Any], workflow_id: str) -> set[str]:
    """The worker hostnames that ran an activity in the run's history."""
    shown = _run_argv(exit_config["history"]["argv"], workflow_id=workflow_id)
    assert shown.returncode == 0, f"reading the history failed: {shown.stderr[-300:]}"
    document = json.loads(shown.stdout)
    events = document.get("events") if isinstance(document, dict) else document
    hosts: set[str] = set()
    for event in events or []:
        if event.get("eventType") != ACTIVITY_STARTED:
            continue
        attributes = event.get("activityTaskStartedEventAttributes") or {}
        identity = str(attributes.get("identity", ""))
        if "@" in identity:
            hosts.add(identity.rsplit("@", 1)[1])
    return hosts


def test_as_hyb_01(hybrid_runs: dict[str, Any]) -> None:  # clause: AS-HYB-01
    """AS-HYB-01: the chain run started from the console completes through merge, and its activities
    ran on workers inside the data plane (their identities name data_worker_hosts)."""
    assert hybrid_runs["chain"]["state"] == COMPLETED, (
        "the chain run did not complete through merge"
    )
    hosts = _worker_hosts(hybrid_runs["exit"], hybrid_runs["chain_id"])
    assert hosts, "the chain run shows no activity start with a worker identity (vacuous)"
    outside = hosts - set(hybrid_runs["exit"]["data_worker_hosts"])
    assert not outside, f"activities ran on hosts outside the data plane: {sorted(outside)}"


# ---------------------------------------------------------------- AS-HYB-02


def test_as_hyb_02(hybrid_runs: dict[str, Any]) -> None:  # clause: AS-HYB-02
    """AS-HYB-02: a swarm run across the split reaches the merge gate, as in User Story 4."""
    assert hybrid_runs["swarm"]["state"] in {MERGE_GATE, COMPLETED}, (
        f"the swarm run is {hybrid_runs['swarm']['state']!r}, not at the merge gate"
    )


# ---------------------------------------------------------------- AS-HYB-03


def _dump(exit_config: dict[str, Any]) -> str:
    dumped = _run_argv(exit_config["dump"]["argv"])
    assert dumped.returncode == 0, f"dumping the control store failed: {dumped.stderr[-300:]}"
    return dumped.stdout


def _class_b_cells(exit_config: dict[str, Any]) -> list[dict[str, Any]]:
    listed = _run_argv(exit_config["class_b_cells"]["argv"])
    assert listed.returncode == 0, f"reading the class-B cells failed: {listed.stderr[-300:]}"
    cells = json.loads(listed.stdout)
    assert isinstance(cells, list), "the class-B cells are not a list"
    return cells


def test_as_hyb_03(recorded: dict[str, Any]) -> None:  # clause: AS-HYB-03
    """AS-HYB-03: after both runs the control store has no class-A table, every class-B column the
    data model names holds an encrypted value under the customer-held key, and the plaintext canary
    is absent from every encoding of the dump. Reads only; it starts no run."""
    exit_config = recorded["exit"]
    dump = _dump(exit_config)

    tables = set(re.findall(r"CREATE TABLE (?:public\.)?(\w+)", dump))
    assert tables, "the dump shows no table (vacuous)"
    unknown = tables - set(CONTROL_TABLE_CLASSES)
    assert not unknown, (
        f"tables with no data-model class (they could hold class A): {sorted(unknown)}"
    )
    class_a = sorted(name for name in tables if "A" in CONTROL_TABLE_CLASSES[name].split(","))
    assert not class_a, f"class-A tables in the control store: {class_a}"

    leaked = sorted(
        encoding
        for encoding in set(scan.encodings_of(exit_config["canary"]).values())
        if encoding in dump
    )
    assert not leaked, f"the plaintext canary is in the control store's dump: {leaked}"

    cells = _class_b_cells(exit_config)
    envelope = exit_config["class_b"]
    # A named class-B column must hold a value: a null cell would pass every check below silently.
    valued = {
        (cell.get("table"), cell.get("column")) for cell in cells if cell.get("value") is not None
    }
    for table, columns in CLASS_B_COLUMNS.items():
        for column in columns:
            assert (table, column) in valued, f"no class-B value for {table}.{column} (vacuous)"
    for cell in cells:
        value = cell.get("value")
        if value is None:
            continue
        where = f"{cell.get('table')}.{cell.get('column')}"
        assert str(value).startswith(envelope["envelope_prefix"]), (
            f"{where} is not stored under the customer-held key's envelope"
        )
        assert envelope["key_id"] in str(value), f"{where} names no customer key id"


# ---------------------------------------------------------------- AS-HYB-04 (records half)


def test_as_hyb_04(recorded: dict[str, Any]) -> None:  # clause: AS-HYB-04
    """AS-HYB-04, the records half: a class-B cell is decoded through the codec endpoint on the
    data-plane origin, and the canary comes back decoded. The codec is not served by the control
    origin (checked: the same path there is not answered 200). Where the data plane sits (inside
    network D) is not bound here; test_split_plane.py probes reachability. The browser half is
    qa/e2e/specs/exit/hybrid.pw.ts. Reads only; it starts no run."""
    hybrid = recorded["hybrid"]
    exit_config = recorded["exit"]
    cells = [c for c in _class_b_cells(exit_config) if c.get("value")]
    assert cells, "no class-B cell to decode (vacuous)"
    payloads = [
        {
            "metadata": {"encoding": base64.b64encode(ENCRYPTED.encode()).decode()},
            "data": base64.b64encode(str(cell["value"]).encode()).decode(),
        }
        for cell in cells
    ]
    # The gateway token is minted by the control plane (identity), so the mint goes there.
    token = _gateway_token(hybrid["control_origin"])
    status, answer = _data(
        "POST",
        hybrid["data_plane_origin"],
        "/codec/decode",
        token=token,
        body={"payloads": payloads},
    )
    assert status == 200, f"the codec decode answered {status}: {answer!r}"
    decoded = [
        base64.b64decode(item.get("data", "")).decode("utf-8", "replace")
        for item in (answer.get("payloads") or [])
    ]
    assert any(exit_config["canary"] in text for text in decoded), (
        "the codec endpoint did not return the canary decoded"
    )
    # The codec is a data-plane route: the control origin must not answer it.
    control = _control_status(hybrid["control_origin"], token, {"payloads": payloads})
    assert control != 200, f"the control origin answers the codec (status {control}); it must not"


def _control_status(origin: str, token: str, body: dict[str, Any]) -> int:
    """The status the control origin gives the codec path; a refusal is a status, not an error."""
    request = urllib.request.Request(  # noqa: S310 - the split topology's own control origin
        origin.rstrip("/") + api.API_PREFIX + "/codec/decode",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    try:
        with _OPENER.open(request, timeout=HTTP_TIMEOUT_SECONDS) as answer:
            return int(answer.status)
    except urllib.error.HTTPError as refused:
        return refused.code
