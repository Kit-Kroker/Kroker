"""Q607: reconstruction (NFR-P7-04, gate2-signoff §3).

For the completed chain run of Q601 and the swarm run of Q604, every artifact (its content digest),
every decision (its principal and channel), every retry (its attempt numbers) and every cost item is
rebuilt from three sources only: the engine history, the artifact store and the audit log. The
rebuilt record must equal what the API's own run, decision, artifact and cost reads show.

Marker `qa_stack`: the sources are read from the integrated stack. The module starts no pytest
session and runs no command that does.

One test per family, plus the equality over the families that have a stable key:

- test_artifacts_rebuild_from_history_and_store_equal_the_api: the artifacts the history names are
  the store's artifacts for the run, and each content digest (sha256 of the store's content) equals
  the digest of the body the API's artifact read shows.
- test_decisions_rebuild_with_principal_and_channel: the decisions the history names are the run's,
  and each answered decision's principal and channel are those the audit log records for its answer.
- test_retries_rebuild_from_history_attempts: each activity's attempts in the history run 1, 2, ...
  with no gap, and their total equals the run graph's total activations.
- test_costs_rebuild_from_history_equal_the_run_cost: the priced cost items in the history sum to
  the run card's cost; no priced item means the card is null, never 0 (FR-WRK-006).
- test_the_rebuilt_record_equals_the_api_reads_for_both_runs: the artifact, decision and cost
  families together, for both runs.

UNVERIFIED KEYS. The contract names none of the constants below in a history payload. A history that
carries an artifact, decision or cost reference under another key fails these tests visibly; it does
not pass. The mapping of attempts to activations is also an assumption: `activations.attempts` may
count node runs rather than attempts, so the retry equality is only as strong as that reading.

PAID RUN (ruling 9): this module reads records and spends nothing. The two runs it reads were paid,
and each was gated by its own `paid_run.json` before it started (see the chain and swarm specs).

Run-time bindings (each skip-named when absent):
- `exit1.json` (T522 / Q601, the chain run) and `exit4.json` (T622 / Q604, the swarm run): with
  "project_id" and "run_id"; optional "workflow_id" (defaults to the run id: flagged), "namespace"
  (defaults to "default": flagged), and "data_plane_origin" (defaults to the control plane's:
  flagged).
- `stack.json` and `principals.json` (T117 / Q401): the control origin, and Tess's bearer, which
  mints the gateway token the data-plane reads need. Tess is a Tech lead, not an agent.
- The engine: the `docker compose` project `kroker-qa`, service `temporal`, read through
  `temporal workflow show --output json` (the route the two-hosts test uses).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import subprocess
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from tests.qa_track.stack import api, driver, seed

pytestmark = pytest.mark.qa_stack

EXIT1_FILE = driver.STATE_DIR / "exit1.json"
EXIT4_FILE = driver.STATE_DIR / "exit4.json"
PRINCIPALS_FILE = driver.STATE_DIR / seed.PRINCIPALS_FILE
STACK_FILE = driver.STATE_DIR / seed.STACK_FILE
TEMPORAL_SERVICE = "temporal"
DEFAULT_NAMESPACE = "default"
COMMAND_TIMEOUT_SECONDS = 600
API_TIMEOUT_SECONDS = 30
MAX_AUDIT_PAGES = 50
DATA_PREFIX = "/data/v1"
ACTIVITY_STARTED = "ACTIVITY_TASK_STARTED"
# The JSON may carry the protobuf enum prefix; both spellings name the same event.
EVENT_PREFIX = "EVENT_TYPE_"
# UNVERIFIED keys: the contract names none of these in a history payload (see the docstring).
ARTIFACT_ID_KEY = "artifact_id"
DECISION_ID_KEY = "decision_id"
COST_KEY = "cost_usd"
COST_TOLERANCE = Decimal("0.000001")
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


@dataclass(frozen=True)
class RunRef:
    """One run this module reconstructs, as its drill's artifact names it."""

    label: str
    run_id: str
    workflow_id: str
    namespace: str
    project_id: str
    data_origin: str


# ------------------------------------------------------- the artifacts and the people


def _artifact(path: Path, unblock: str) -> Any:
    try:
        return seed.read_json(path, unblock=unblock, what=path.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _control_origin() -> str:
    return api.origin_of(_artifact(STACK_FILE, "T117"))


def _tess_client() -> api.Client:
    principals = _artifact(PRINCIPALS_FILE, "T117 / Q401")
    entry = principals.get("tess") if isinstance(principals, dict) else None
    if not isinstance(entry, dict) or not isinstance(entry.get("token"), str):
        pytest.skip(f"T117 / Q401: {PRINCIPALS_FILE.name} holds no token for 'tess'")
    return api.Client(_control_origin(), bearer=entry["token"])


def _run_ref(label: str, path: Path, unblock: str) -> RunRef:
    config = _artifact(path, unblock)
    for key in ("project_id", "run_id"):
        if not isinstance(config, dict) or not config.get(key):
            pytest.skip(f"{unblock}: {path.name} names no {key!r}")
    return RunRef(
        label=label,
        run_id=str(config["run_id"]),
        workflow_id=str(config.get("workflow_id") or config["run_id"]),
        namespace=str(config.get("namespace") or DEFAULT_NAMESPACE),
        project_id=str(config["project_id"]),
        data_origin=str(config.get("data_plane_origin") or _control_origin()),
    )


@pytest.fixture(scope="module")
def runs() -> list[RunRef]:
    """The completed chain run of Q601 and the swarm run of Q604."""
    return [
        _run_ref("chain (Q601)", EXIT1_FILE, "T522 / Q601 (the exit drill)"),
        _run_ref("swarm (Q604)", EXIT4_FILE, "T622 / Q604 (the exit-4 drill)"),
    ]


@pytest.fixture(scope="module")
def data_token() -> str:
    """Tess's gateway token for the data plane, minted by the control plane (identity)."""
    status, body = _tess_client().call("POST", "/gateway-tokens", {})
    assert status in (200, 201), f"minting Tess's gateway token answered {status}"
    token = body.get("access_token") if isinstance(body, dict) else None
    if not token:
        pytest.fail("the gateway-token mint answered no access_token")
    return str(token)


def _data_get(origin: str, path: str, token: str) -> bytes:
    request = urllib.request.Request(
        f"{origin.rstrip('/')}{DATA_PREFIX}{path}",
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        method="GET",
    )
    with _OPENER.open(request, timeout=API_TIMEOUT_SECONDS) as answer:
        return answer.read()


def _data_json(origin: str, path: str, token: str) -> Any:
    return json.loads(_data_get(origin, path, token).decode("utf-8"))


# ------------------------------------------------------- the engine history


def _compose(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - argv is built from constants
        ["docker", "compose", "-p", driver.PROJECT_NAME, *args],
        cwd=driver.REPO_ROOT,
        env=driver.compose_environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )


def _history(run: RunRef) -> list[dict[str, Any]]:
    """The run's engine history events, as `temporal workflow show --output json` prints them."""
    shown = _compose(
        "exec",
        "-T",
        TEMPORAL_SERVICE,
        "temporal",
        "workflow",
        "show",
        "--workflow-id",
        run.workflow_id,
        "--namespace",
        run.namespace,
        "--output",
        "json",
    )
    assert shown.returncode == 0, f"reading {run.label}'s history failed: {shown.stderr[-300:]}"
    document = json.loads(shown.stdout)
    events = document.get("events") if isinstance(document, dict) else None
    assert isinstance(events, list) and events, f"{run.label}'s history carries no events"
    return events


def _decoded_payloads(node: Any) -> Iterator[Any]:
    """Every payload in the event tree, decoded from base64 JSON; undecodable ones are skipped."""
    if isinstance(node, dict):
        payloads = node.get("payloads")
        for payload in payloads if isinstance(payloads, list) else []:
            data = payload.get("data") if isinstance(payload, dict) else None
            if isinstance(data, str):
                try:
                    yield json.loads(base64.b64decode(data))
                except (ValueError, binascii.Error):
                    continue
        for value in node.values():
            yield from _decoded_payloads(value)
    elif isinstance(node, list):
        for value in node:
            yield from _decoded_payloads(value)


def _values_under(node: Any, key: str) -> Iterator[Any]:
    """Every value stored under `key` anywhere in a decoded payload."""
    if isinstance(node, dict):
        for name, value in node.items():
            if name == key:
                yield value
            yield from _values_under(value, key)
    elif isinstance(node, list):
        for value in node:
            yield from _values_under(value, key)


def _history_values(events: list[dict[str, Any]], key: str) -> list[Any]:
    found: list[Any] = []
    for event in events:
        for payload in _decoded_payloads(event):
            found.extend(_values_under(payload, key))
    return found


def _event_name(event: dict[str, Any]) -> str:
    return str(event.get("eventType", "")).removeprefix(EVENT_PREFIX)


def _attempts_by_activity(events: list[dict[str, Any]]) -> dict[str, list[int]]:
    """Attempt numbers per activity, keyed by its scheduled event, in the order they started."""
    grouped: dict[str, list[int]] = {}
    for event in events:
        if _event_name(event) != ACTIVITY_STARTED:
            continue
        attrs = event.get("activityTaskStartedEventAttributes") or {}
        scheduled = str(attrs.get("scheduledEventId", ""))
        grouped.setdefault(scheduled, []).append(int(attrs.get("attempt", 1)))
    return grouped


def _priced_costs(events: list[dict[str, Any]]) -> list[Decimal]:
    costs: list[Decimal] = []
    for value in _history_values(events, COST_KEY):
        try:
            costs.append(Decimal(str(value)))
        except InvalidOperation:
            pytest.fail(f"a history cost item is not a number: {value!r}")
    return costs


# ------------------------------------------------------- the artifact store and the audit log


def _store_artifacts(run: RunRef, token: str) -> list[dict[str, Any]]:
    """The project's artifacts that belong to the run, from the store's list."""
    listed = _data_json(run.data_origin, f"/artifacts?project={run.project_id}", token)
    items = listed.get("items") if isinstance(listed, dict) else None
    assert isinstance(items, list), "the artifact store's list carries no items"
    return [item for item in items if str(item.get("run")) == run.run_id]


def _content_digest(run: RunRef, artifact_id: str, token: str) -> str:
    content = _data_get(run.data_origin, f"/artifacts/{artifact_id}/content", token)
    return hashlib.sha256(content).hexdigest()


def _audit_entries(run: RunRef) -> list[dict[str, Any]]:
    client = _tess_client()
    entries: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(MAX_AUDIT_PAGES):
        path = f"/audit?project={run.project_id}" + (
            f"&cursor={quote(cursor, safe='')}" if cursor else ""
        )
        status, page = client.call("GET", path)
        assert status == 200, f"GET the audit log answered {status}"
        entries.extend(page.get("items", []))
        cursor = page.get("next_cursor")
        if not cursor:
            return entries
    pytest.fail(f"the audit log runs past {MAX_AUDIT_PAGES} pages")


def _answer_of(decision_id: str, entries: list[dict[str, Any]]) -> tuple[str, str] | None:
    """The principal id and channel of the decision's winning answer: the first answer recorded in
    time (first answer wins, FR-DEC-006). A later, late answer is recorded too and is not the
    winner, so the latest entry would be the wrong one."""
    answers = [
        entry
        for entry in entries
        if decision_id in json.dumps(entry.get("object"))
        and "answer" in str(entry.get("action", "")).lower()
    ]
    if not answers:
        return None
    first = min(answers, key=lambda entry: str(entry.get("at", "")))
    return str((first.get("principal") or {}).get("id")), str(first.get("channel"))


# ------------------------------------------------------- the API's own reads


def _api_artifacts(run: RunRef, token: str) -> dict[str, str]:
    """artifact id -> sha256 of the body the artifact read (GET /artifacts/{id}) shows. The list
    rows are summaries and carry no body, so each artifact is read on its own."""
    digests: dict[str, str] = {}
    for item in _store_artifacts(run, token):
        artifact_id = str(item["id"])
        read = _data_json(run.data_origin, f"/artifacts/{artifact_id}", token)
        body = read.get("body") if isinstance(read, dict) else None
        if not isinstance(body, str):
            pytest.fail(f"{run.label}: artifact {artifact_id} read shows no body")
        digests[artifact_id] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return digests


def _api_decisions(run: RunRef) -> dict[str, tuple[str, str] | None]:
    """decision id -> (principal id, channel) of its answer, or None while it is open."""
    status, page = _tess_client().call("GET", f"/runs/{run.run_id}/decisions")
    assert status == 200, f"the run's decisions answered {status}"
    decisions: dict[str, tuple[str, str] | None] = {}
    for item in page.get("items", []):
        answered = item.get("answered") or {}
        principal = (answered.get("principal") or {}).get("id")
        decisions[str(item["id"])] = (
            (str(principal), str(answered.get("channel"))) if answered else None
        )
    return decisions


def _api_run_card(run: RunRef) -> dict[str, Any]:
    status, card = _tess_client().call("GET", f"/runs/{run.run_id}")
    assert status == 200, f"GET the run answered {status}"
    return card


def _api_graph_attempts(run: RunRef) -> int:
    status, graph = _tess_client().call("GET", f"/runs/{run.run_id}/graph")
    assert status == 200, f"GET the run's graph answered {status}"
    nodes = graph.get("nodes", [])
    return sum(int(node.get("activations", {}).get("attempts", 0)) for node in nodes)


# ------------------------------------------------------- the families


def test_artifacts_rebuild_from_history_and_store_equal_the_api(
    runs: list[RunRef], data_token: str
) -> None:  # clause: NFR-P7-04 (artifacts)
    """The artifacts the history names are the store's artifacts for the run; each content digest
    the store serves equals the digest of the body the API's artifact read shows."""
    for run in runs:
        from_history = {str(value) for value in _history_values(_history(run), ARTIFACT_ID_KEY)}
        assert from_history, f"{run.label}: the history names no artifact (vacuous)"
        stored = {
            str(item["id"]): _content_digest(run, str(item["id"]), data_token)
            for item in _store_artifacts(run, data_token)
        }
        assert stored, f"{run.label}: the store holds no artifact for the run (vacuous)"
        assert from_history == set(stored), (
            f"{run.label}: the history names {sorted(from_history)}, "
            f"the store lists {sorted(stored)}"
        )
        assert stored == _api_artifacts(run, data_token), (
            f"{run.label}: a content digest from the store differs from the API's artifact body"
        )


def test_decisions_rebuild_with_principal_and_channel(
    runs: list[RunRef],
) -> None:  # clause: NFR-P7-04 (decisions)
    """The decisions the history names are the run's; each answered decision's principal and channel
    are the ones the audit log records for its answer."""
    for run in runs:
        from_history = {str(value) for value in _history_values(_history(run), DECISION_ID_KEY)}
        api_decisions = _api_decisions(run)
        assert api_decisions, f"{run.label}: the run lists no decision (vacuous)"
        assert from_history == set(api_decisions), (
            f"{run.label}: the history names decisions {sorted(from_history)}, "
            f"the API lists {sorted(api_decisions)}"
        )
        entries = _audit_entries(run)
        for decision_id, answered in api_decisions.items():
            if answered is None:
                continue
            rebuilt = _answer_of(decision_id, entries)
            assert rebuilt == answered, (
                f"{run.label}: decision {decision_id} is answered by {answered} in the API, "
                f"but the audit log records {rebuilt}"
            )


def test_retries_rebuild_from_history_attempts(runs: list[RunRef]) -> None:  # clause: NFR-P7-04
    """Each activity's attempts in the history run 1, 2, ... with no gap; their total equals the run
    graph's total activations (the attempt-to-activation mapping is flagged in the docstring)."""
    for run in runs:
        grouped = _attempts_by_activity(_history(run))
        for scheduled, attempts in grouped.items():
            assert sorted(attempts) == list(range(1, len(attempts) + 1)), (
                f"{run.label}: the activity scheduled at {scheduled} has attempts {attempts}, "
                "not 1..n"
            )
        history_total = sum(len(attempts) for attempts in grouped.values())
        assert history_total > 0, f"{run.label}: the history shows no activity start (vacuous)"
        api_total = _api_graph_attempts(run)
        assert history_total == api_total, (
            f"{run.label}: the history has {history_total} attempts, "
            f"the graph shows {api_total} activations"
        )


def test_costs_rebuild_from_history_equal_the_run_cost(
    runs: list[RunRef],
) -> None:  # clause: NFR-P7-04 (costs)
    """The priced cost items in the history sum to the run card's cost. With no priced item the card
    is null (unpriced), never 0 (FR-WRK-006)."""
    for run in runs:
        costs = _priced_costs(_history(run))
        card_cost = _api_run_card(run).get("cost_usd")
        if not costs:
            assert card_cost is None, (
                f"{run.label}: no priced cost item, yet the run card shows {card_cost!r}; "
                "unpriced is null"
            )
            continue
        assert card_cost is not None, (
            f"{run.label}: {len(costs)} priced items, but the run card shows null"
        )
        total = sum(costs, Decimal("0"))
        assert abs(total - Decimal(str(card_cost))) <= COST_TOLERANCE, (
            f"{run.label}: the history's priced items sum to {total}, "
            f"the run card shows {card_cost}"
        )


def test_the_rebuilt_record_equals_the_api_reads_for_both_runs(
    runs: list[RunRef], data_token: str
) -> None:  # clause: NFR-P7-04 (the equality over the artifact, decision and cost families)
    """The record rebuilt from history, store and audit only equals what the API's artifact,
    decision and run reads show, for both runs. The retry family is compared in its own test."""
    for run in runs:
        events = _history(run)
        entries = _audit_entries(run)

        rebuilt_artifacts = {
            str(item["id"]): _content_digest(run, str(item["id"]), data_token)
            for item in _store_artifacts(run, data_token)
        }
        rebuilt_decisions: dict[str, tuple[str, str]] = {}
        for decision_id in {str(value) for value in _history_values(events, DECISION_ID_KEY)}:
            answer = _answer_of(decision_id, entries)
            if answer is not None:
                rebuilt_decisions[decision_id] = answer
        costs = _priced_costs(events)
        rebuilt_cost = sum(costs, Decimal("0")) if costs else None

        observed_decisions = {
            decision_id: answered
            for decision_id, answered in _api_decisions(run).items()
            if answered is not None
        }
        observed_cost = _api_run_card(run).get("cost_usd")

        assert rebuilt_artifacts == _api_artifacts(run, data_token), (
            f"{run.label}: artifacts differ"
        )
        assert rebuilt_decisions == observed_decisions, f"{run.label}: decisions differ"
        if rebuilt_cost is None:
            assert observed_cost is None, (
                f"{run.label}: the run card shows cost {observed_cost!r}, not null"
            )
        else:
            assert observed_cost is not None and (
                abs(rebuilt_cost - Decimal(str(observed_cost))) <= COST_TOLERANCE
            ), (
                f"{run.label}: the rebuilt cost {rebuilt_cost} differs from "
                f"the run card's {observed_cost}"
            )
