"""Q602: exit part 2, the records half. AS-EXIT2-05 (FR-LAB-002, FR-LAB-010).

Marker `qa_stack`: the records are read from the integrated stack. The browser half (AS-EXIT2-01 to
04 and 06) is qa/e2e/specs/exit/exit2.pw.ts.

test_as_exit2_05: a researcher's session proposes and submits an experiment on the Kroker SDLC
bench. Its lifecycle shows, in order, gated, evaluated, finalist, approved, scored. Each transition
names the principal that wrote it: the Kroker principal for every step except "approved", which
names the person who answered the lab-finalists decision.

PAID RUN, ruling 9. The browser half spends tokens: the benchmark measurement, the runs R1 and R2,
and the researcher's experiment. Each paid run waits for a cost estimate that is announced before
it starts, in `paid_run.json` in the state directory (written by the exit drill, T716 / T724). This
module only reads records, so it spends nothing. It checks the protocol instead: the estimate was
announced before the experiment's first transition, so no paid step ran unannounced.

Run-time bindings (each skip-named when absent):
- `exit2.json` in the state directory, written by the exit-2 drill (T716 / T724). Shape:
  {"data_plane_origin": "...", "experiment_id": "...", "finalist_decision_id": "..."}
  `data_plane_origin` is the origin the data plane answers on; its API lives under /data/v1.
- `stack.json` and `principals.json` (Q401 and T117): the control-plane origin and the people's
  bearer tokens. Olga's token reads the records; the principal ids come from principals.json.
- `paid_run.json` (ruling 9): {"estimate_usd": 12.5, "announced_at": "2026-...Z", "runs": [...]}.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime
from typing import Any

import pytest

from tests.qa_track.stack import api, driver, seed

pytestmark = pytest.mark.qa_stack

EXIT2_FILE = driver.STATE_DIR / "exit2.json"
PAID_RUN_FILE = driver.STATE_DIR / "paid_run.json"
PRINCIPALS_FILE = driver.STATE_DIR / seed.PRINCIPALS_FILE
STACK_FILE = driver.STATE_DIR / seed.STACK_FILE
API_TIMEOUT_SECONDS = 30
DATA_PREFIX = "/data/v1"
# The Kroker principal's id as the Lab writes it: the automation pattern's `kroker` literal.
KROKER_WRITER = "kroker"
# The lifecycle the spec names, in order. Other states may sit between them; these must not reorder.
LIFECYCLE = ("gated", "evaluated", "finalist", "approved", "scored")
KROKER_STEPS = ("gated", "evaluated", "finalist", "scored")
PERSON_STEP = "approved"

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _artifact(path, unblock: str) -> Any:
    try:
        return seed.read_json(path, unblock=unblock, what=path.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _principal_token(key: str) -> str:
    principals = _artifact(PRINCIPALS_FILE, "T117 / Q401")
    entry = principals.get(key) if isinstance(principals, dict) else None
    if not isinstance(entry, dict) or not isinstance(entry.get("token"), str):
        pytest.skip(f"T117 / Q401: {PRINCIPALS_FILE.name} holds no token for {key!r}")
    return entry["token"]


def _data_get(origin: str, path: str, token: str) -> Any:
    """A data-plane read. The data plane answers under /data/v1, not the control plane's prefix."""
    request = urllib.request.Request(
        f"{origin.rstrip('/')}{DATA_PREFIX}{path}",
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        method="GET",
    )
    with _OPENER.open(request, timeout=API_TIMEOUT_SECONDS) as answer:
        return json.loads(answer.read().decode("utf-8"))


@pytest.fixture(scope="module")
def exit2() -> dict[str, Any]:
    config = _artifact(EXIT2_FILE, "T716 / T724 (the exit-2 drill)")
    for key in ("data_plane_origin", "experiment_id", "finalist_decision_id", "pipeline_id"):
        if not isinstance(config, dict) or not config.get(key):
            pytest.skip(f"T716 / T724: {EXIT2_FILE.name} names no {key!r}")
    return config


@pytest.fixture(scope="module")
def control_origin() -> str:
    stack = _artifact(STACK_FILE, "T117")
    return api.origin_of(stack)


def _transitions(exit2: dict[str, Any]) -> list[dict[str, Any]]:
    experiment = _data_get(
        exit2["data_plane_origin"],
        f"/lab/experiments/{exit2['experiment_id']}",
        _principal_token("olga"),
    )
    transitions = experiment.get("transitions") if isinstance(experiment, dict) else None
    assert isinstance(transitions, list) and transitions, (
        "the experiment carries no transitions: its lifecycle was not written"
    )
    return sorted(transitions, key=lambda row: row["seq"])


def _principal_ids() -> set[str]:
    principals = _artifact(PRINCIPALS_FILE, "T117 / Q401")
    return {
        str(entry["principal_id"])
        for entry in principals.values()
        if isinstance(entry, dict) and entry.get("principal_id")
    }


def _newest_version(exit2: dict[str, Any], control_origin: str) -> dict[str, Any]:
    """The pipeline's newest version, as listed by the control plane (a list or an items object)."""
    status, body = api.Client(control_origin, bearer=_principal_token("olga")).call(
        "GET", f"/pipelines/{exit2['pipeline_id']}/versions"
    )
    assert status == 200, f"listing the pipeline's versions answered {status}"
    versions = body if isinstance(body, list) else (body or {}).get("items", [])
    assert versions, "the pipeline has no versions: the finalist was never published"
    return max(versions, key=lambda version: datetime.fromisoformat(version["created_at"]))


def test_as_exit2_05(exit2: dict[str, Any], control_origin: str) -> None:  # clause: AS-EXIT2-05
    """AS-EXIT2-05: gated, evaluated, finalist, approved, scored, in that order, then the publish.
    The Kroker principal wrote every step except "approved", which names the person who answered
    the finalist decision. Runs after EXIT2-06 (the browser publish is what the last check reads).
    """
    transitions = _transitions(exit2)
    states = [row["to_state"] for row in transitions]
    missing = [state for state in LIFECYCLE if state not in states]
    assert not missing, f"the lifecycle lacks {missing}; it shows {states}"
    positions = [states.index(state) for state in LIFECYCLE]
    assert positions == sorted(positions) and len(set(positions)) == len(positions), (
        f"the lifecycle is out of order: {states}"
    )

    for row in transitions:
        if row["to_state"] in KROKER_STEPS:
            assert row["writer"] == KROKER_WRITER, (
                f"{row['to_state']!r} was written by {row['writer']!r}, not the Kroker principal"
            )

    decided = _decision(exit2, control_origin)
    assert "finalist" in str(decided.get("kind", "")).lower(), (
        f"the decision {exit2['finalist_decision_id']} is of kind {decided.get('kind')!r}, "
        "not the finalists decision"
    )
    answered = decided.get("answered") or {}
    person = (answered.get("principal") or {}).get("id")
    assert isinstance(person, str) and person.startswith("usr_"), (
        "the finalist decision names no person who answered it"
    )
    assert person in _principal_ids(), (
        f"the finalist decision was answered by {person!r}, "
        f"which is no principal in {PRINCIPALS_FILE.name}"
    )
    approval = next(row for row in transitions if row["to_state"] == PERSON_STEP)
    assert approval["writer"] == person, (
        f"'approved' was written by {approval['writer']!r}, not by the person who answered "
        f"lab.finalists ({person!r})"
    )

    stamps = [datetime.fromisoformat(row["at"]) for row in transitions]
    assert stamps == sorted(stamps), "the transitions' times run backwards"
    assert transitions[-1]["to_state"] == "scored", "the experiment did not end scored"

    # The order runs on to the publish: the pipeline's newest version was made after scored.
    scored_at = datetime.fromisoformat(transitions[-1]["at"])
    published = _newest_version(exit2, control_origin)
    assert datetime.fromisoformat(published["created_at"]) > scored_at, (
        "the publish is not after the experiment was scored"
    )


def _decision(exit2: dict[str, Any], control_origin: str) -> dict[str, Any]:
    status, body = api.Client(control_origin, bearer=_principal_token("olga")).call(
        "GET", f"/decisions/{exit2['finalist_decision_id']}"
    )
    assert status == 200, f"reading the finalist decision answered {status}"
    assert isinstance(body, dict), "the finalist decision did not answer an object"
    return body


def test_paid_run_estimate_was_announced_before_the_experiment(exit2: dict[str, Any]) -> None:
    """Ruling 9: the paid steps wait for an announced estimate. The estimate is recorded before the
    experiment's first transition, and it carries a positive cost."""
    paid = _artifact(PAID_RUN_FILE, "ruling 9: announce the cost estimate in paid_run.json")
    estimate = paid.get("estimate_usd") if isinstance(paid, dict) else None
    announced = paid.get("announced_at") if isinstance(paid, dict) else None
    assert isinstance(estimate, (int, float)) and estimate > 0, (
        "paid_run.json names no positive estimate_usd"
    )
    assert isinstance(announced, str) and announced, "paid_run.json names no announced_at"
    first = _transitions(exit2)[0]
    assert datetime.fromisoformat(announced) <= datetime.fromisoformat(first["at"]), (
        "the experiment began before its cost estimate was announced (ruling 9)"
    )
