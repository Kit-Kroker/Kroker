"""Q603: exit part 3, the records half. AS-EXIT3-02 (FR-AUT-003, FR-AUT-007).

Marker `qa_stack`: the records are read from the integrated stack. The browser half (AS-EXIT3-01 and
03) is qa/e2e/specs/exit/exit3.pw.ts.

test_as_exit3_02: the shadow automation starts runs from its tracker. A labelled issue arrives at
the tracker the drill already runs; the poll records a run with source "tracker" and the issue's
reference in the run. Nothing is posted to the tracker, the shadow run opens no decision, and the
project's route (its deciders) does not change. The automation stays in shadow.

Order: this is shadow. It must run before the browser half's Go live (AS-EXIT3-03).

The check does not start a fake of its own. The drill's tracker holds the issue and its mutation
log, and a second fake on the same port would collide with it. The check drives the running fake
over HTTP: POST /__qa/issues to add the labelled issue, POST /graphql to confirm the label is what
the tracker filters on, and GET /__qa/mutations to read what it received.

Run-time bindings (each skip-named when absent):
- `exit3.json` in the state directory, written by the tracker connection drill (T711 / T714). Shape:
  {"project_id": "prj_...", "automation_id": "aut_...", "label": "kroker",
   "tracker": {"api_key": "...", "origin": "http://127.0.0.1:8765"}}
  or the same with "host" and "port" in place of "origin". The origin is the fake's non-vendor
  origin (ruling 2). The api_key is read from the artifact, never printed.
- `stack.json` and `principals.json` (T117 / Q401): the control-plane origin, and Olga's token.
  Olga must see the run's decisions; if she is refused, the absence check fails loudly rather than
  passing with nothing to see.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

import pytest

from tests.qa_track.stack import api, driver, seed

pytestmark = pytest.mark.qa_stack

EXIT3_FILE = driver.STATE_DIR / "exit3.json"
PRINCIPALS_FILE = driver.STATE_DIR / seed.PRINCIPALS_FILE
STACK_FILE = driver.STATE_DIR / seed.STACK_FILE
# The poll cadence is the data plane's (T714); the test waits for the first poll that carries the
# issue, bounded so a dead poller fails rather than hangs.
POLL_SECONDS = 15
POLL_TIMEOUT_SECONDS = 900
REQUEST_TIMEOUT_SECONDS = 30
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _artifact(path, unblock: str) -> Any:
    try:
        return seed.read_json(path, unblock=unblock, what=path.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _token(key: str) -> str:
    principals = _artifact(PRINCIPALS_FILE, "T117 / Q401")
    entry = principals.get(key) if isinstance(principals, dict) else None
    if not isinstance(entry, dict) or not isinstance(entry.get("token"), str):
        pytest.skip(f"T117 / Q401: {PRINCIPALS_FILE.name} holds no token for {key!r}")
    return entry["token"]


def _tracker_origin(tracker: dict[str, Any]) -> str:
    """The fake's origin: the one the artifact names, or the host and port it was given."""
    if isinstance(tracker.get("origin"), str) and tracker["origin"]:
        return tracker["origin"].rstrip("/")
    if tracker.get("port"):
        return f"http://{tracker.get('host', '127.0.0.1')}:{int(tracker['port'])}"
    pytest.skip("T711 / T714: exit3.json names no tracker origin or port")


@pytest.fixture(scope="module")
def exit3() -> dict[str, Any]:
    config = _artifact(EXIT3_FILE, "T711 / T714 (the tracker connection)")
    tracker = config.get("tracker") if isinstance(config, dict) else None
    for key in ("project_id", "automation_id", "label"):
        if not isinstance(config, dict) or not config.get(key):
            pytest.skip(f"T711 / T714: {EXIT3_FILE.name} names no {key!r}")
    if not isinstance(tracker, dict) or not tracker.get("api_key"):
        pytest.skip(f"T711 / T714: {EXIT3_FILE.name} names no tracker api_key")
    _tracker_origin(tracker)
    return config


def _client() -> api.Client:
    stack = _artifact(STACK_FILE, "T117")
    return api.Client(api.origin_of(stack), bearer=_token("olga"))


def _tracker(
    origin: str, method: str, path: str, *, body: Any = None, headers: dict[str, str] | None = None
) -> tuple[int, Any]:
    """One request to the running fake. Returns (status, parsed body); a refusal is returned."""
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        f"{origin}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with _OPENER.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as answer:
            return answer.status, json.loads(answer.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8")
        try:
            return error.code, json.loads(raw)
        except ValueError:
            return error.code, raw


def _add_issue(origin: str, title: str, label: str) -> str:
    status, body = _tracker(
        origin, "POST", "/__qa/issues", body={"title": title, "labels": [label]}
    )
    assert status == 201, f"the tracker fake refused the issue: {status}"
    return str(body["identifier"])


def _mutations(origin: str) -> list[dict[str, Any]]:
    status, body = _tracker(origin, "GET", "/__qa/mutations")
    assert status == 200 and isinstance(body, list), f"the tracker's mutation log answered {status}"
    return body


def _labelled_identifiers(origin: str, api_key: str, label: str) -> set[str]:
    """The tracker's labelled query: the identifiers carrying the label, as the poll sees them."""
    label_literal = json.dumps(label)
    query = (
        "query { issues(filter: {labels: {some: {name: {eq: "
        f"{label_literal}"
        "}}}}) { nodes { identifier } } }"
    )
    status, body = _tracker(
        origin, "POST", "/graphql", body={"query": query}, headers={"Authorization": api_key}
    )
    assert status == 200, f"the tracker's labelled-issue query answered {status}"
    nodes = body["data"]["issues"]["nodes"]
    return {str(node["identifier"]) for node in nodes}


def _runs(client: api.Client, automation_id: str) -> list[dict[str, Any]]:
    status, body = client.call("GET", f"/automations/{automation_id}/runs")
    assert status == 200, f"listing the automation's runs answered {status}"
    items = body.get("items") if isinstance(body, dict) else None
    assert isinstance(items, list), "the automation's runs carry no items list"
    return items


def _deciders(client: api.Client, project_id: str) -> Any:
    status, body = client.call("GET", f"/projects/{project_id}/deciders")
    assert status == 200, f"reading the project's deciders answered {status}"
    return body


def _await_run_for(
    client: api.Client, automation_id: str, before: set[str], identifier: str
) -> dict[str, Any]:
    """Polls the automation's runs until one that is new carries the issue's reference."""
    deadline = time.monotonic() + POLL_TIMEOUT_SECONDS
    while True:
        for run in _runs(client, automation_id):
            if run["id"] not in before and identifier in str(run.get("external_reference", "")):
                return run
        if time.monotonic() >= deadline:
            pytest.fail(
                f"no run for {identifier} appeared within {POLL_TIMEOUT_SECONDS}s: the tracker "
                "poll did not start a shadow run"
            )
        time.sleep(POLL_SECONDS)


def test_as_exit3_02(exit3: dict[str, Any]) -> None:  # clause: AS-EXIT3-02
    """AS-EXIT3-02: a labelled issue starts a shadow run with source tracker and the issue's
    reference; nothing is posted to the tracker; the shadow run opens no decision; the route and the
    mode stay."""
    client = _client()
    project_id = exit3["project_id"]
    automation_id = exit3["automation_id"]
    label = str(exit3["label"])
    origin = _tracker_origin(exit3["tracker"])
    api_key = str(exit3["tracker"]["api_key"])

    before_runs = {str(run["id"]) for run in _runs(client, automation_id)}
    before_deciders = _deciders(client, project_id)
    before_mutations = len(_mutations(origin))

    identifier = _add_issue(origin, f"QA exit 3 shadow {uuid.uuid4().hex[:8]}", label)
    # The label is what the poll filters on: the tracker's own labelled query returns the issue.
    assert identifier in _labelled_identifiers(origin, api_key, label), (
        f"the tracker's labelled query does not return {identifier}: "
        "the label binding is not in effect"
    )

    run = _await_run_for(client, automation_id, before_runs, identifier)
    assert run["source"] == "tracker", f"the run's source is {run['source']!r}, not the tracker"
    assert identifier in str(run["external_reference"]), (
        "the run does not carry the issue's external reference"
    )

    # The absence is bound to the run just found: the run exists, and it opened no decision.
    status, page = client.call("GET", f"/runs/{run['id']}/decisions")
    assert status == 200, f"the shadow run's decisions answered {status}"
    assert isinstance(page, dict) and page.get("items") == [], "the shadow run opened a decision"

    new_mutations = _mutations(origin)[before_mutations:]
    assert new_mutations == [], (
        "the shadow automation posted to the tracker: "
        f"{[mutation.get('operation') for mutation in new_mutations]}"
    )
    assert _deciders(client, project_id) == before_deciders, (
        "the shadow automation changed the project's route"
    )
    status, automation = client.call("GET", f"/automations/{automation_id}")
    assert status == 200 and automation.get("mode") == "shadow", (
        "the automation left shadow mode without a go-live"
    )
