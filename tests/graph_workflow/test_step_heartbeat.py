"""027 T224 (stage BE-2, O2): a finished step is not orphaned. RED first.

D2 (T118 contract 2.3): a step activity with no heartbeat and a 600 s start_to_close waits that
long when its worker stops reporting, then runs again as attempt 2. Owner gate O2
(`.specify/specs/027-p7-console/be2-owner-gate.md`): every step activity whose start_to_close
exceeds 2 minutes carries heartbeat_timeout=30s and heartbeats from its loop. Short store steps
keep their timeout. Model-request activities are out of scope: O2a is OPEN, and the loader guard
(`agents/loader.py:583-592`) stays.

Five tests:
- `test_every_step_config_over_two_minutes_carries_a_30s_heartbeat`: the inventory. It reads the
  ActivityConfig calls of the step modules (`stages/*/step.py` except `retro/`, which is T225's,
  plus `stages/code/acts.py`, and since T232 the two graph-node modules `workflows/task_host.py`
  and `workflows/graph_nodes/precode.py`, whose activities are run steps too) by AST, evaluates
  each config, and fails naming each one that lacks the bound.
- `test_the_inventory_covers_the_code_stage_long_and_override_configs`: the inventory is not blind.
- `test_the_bounded_configs_store_sites_carry_the_bound_through_store_act` (T233): the store sites.
- `test_a_step_whose_worker_stops_reporting_is_retried_within_the_heartbeat_bound`: the behaviour.
  The real `ACT` config runs a step whose body returns and then goes silent; the test kills that
  worker; the step must be retried within the heartbeat bound, with a HEARTBEAT timeout, and
  never at start_to_close.
- `test_the_draft_slices_agents_md_state_the_bound_their_draft_config_carries` (T231): the
  documents. A slice's AGENTS.md does not deny the bound its config carries (Constitution VIII).

That the real bodies beat is held per body by `tests/test_o2_body_beats.py`.

Determination table: for each >2 min step activity, whether its body already loops (heartbeats fit
between awaits) or blocks on a subprocess or synchronous work (needs a heartbeat thread or to_thread).
T224's executor uses this to place the heartbeats. Cited file:line are the body or the helper it
runs. "Loop" means an `await` point where an asyncio heartbeat task can run. T224 placed the
heartbeats the table determined; T233 closed the seven it left open, and each of those rows
ends with what was done; the `run_test_suite` row records a remainder its review found. T224 had
kept four configs exempt from the inventory until their users beat; T233 bounded all four and the
exemption list is gone.

| Activity | Config (file:line, start_to_close) | Body shape (file:line) | Determination |
|---|---|---|---|
| `run_coding_task` | `LONG_ACT` 4 h, hb 60 min (`stages/code/acts.py:32`); `_long_act` (`code/step.py:285`) | awaits `harness.run(...)` (`stages/code/activities.py:155`); the harness spawns the CLI and awaits it | **loop, already beating**: an asyncio `_beat_loop` task (`harness/base.py:285-302`) beats every 30 s. Its cadence equals the new 30 s bound, so the interval must drop below it (executor: pick 10 s) |
| `run_test_suite` | `LONG_ACT` 4 h via `_long_act` (`code/step.py:698`, `qa/step.py:162`) | `create_subprocess_shell` + `wait_for(proc.communicate())` (`stages/qa/activities.py:421-431`); comment says it never heartbeats (`:394-395`) | **loop**: awaited subprocess; an asyncio heartbeat task beside it (pattern: `stages/qa/venv_cache.py:215-225`) — done in T224 (`heartbeat_while`, `:423`). One remainder, found in T233's review: `_task_scoped_lint` keeps three synchronous stretches on the loop inside that context (`materialize_base` `:507`, a rename-detecting `_git diff` `:513`, `_clear_worktree_dir` `:534`); a base checkout or a removal that passes about 20 s misses a beat under the 30 s bound. A follow-up moves them to a thread |
| `run_lint` | merge `_ACT` 10 min (`stages/merge/step.py:396`) | `create_subprocess_shell` + `wait_for(communicate)` (`stages/qa/activities.py:606-615`) | **loop**: asyncio heartbeat task — done in T233: the body runs inside `heartbeat_while` (`_run_lint`) |
| `scoped_security_scan` | merge `_ACT` 10 min (`stages/merge/step.py:427`) | synchronous `scan_paths(...)` (`stages/qa/activities.py:763`, defined `:679`), no await | **thread**: CPU-bound synchronous work blocks the event loop, so a loop task cannot beat. Run it with `to_thread` and beat from the loop, or beat from a thread — done in T233: `to_thread` under `heartbeat_while` |
| `measure_coverage` | merge `_ACT` 10 min (`stages/merge/step.py:416`) | reads and parses `coverage.xml`, no await, no subprocess (`stages/merge/activities.py:37-101`) | **thread** if it stays synchronous; the parse is short, so a `to_thread` wrap is enough — done in T233: `to_thread` under `heartbeat_while` |
| `run_integration_checks` | merge `_INTEG_ACT` 30 min (`stages/merge/step.py:357`) | awaits `_ensure_python_env`, `scoped_tests`, `scoped_lint` (`stages/merge/activities.py:124-178`), which run subprocesses through asyncio | **loop**: asyncio heartbeat task — done in T233: the body runs inside `heartbeat_while` (`_run_integration_checks`) |
| `open_pull_request` | merge `_ACT` 10 min (`stages/merge/step.py:690`) | synchronous `subprocess.run` for the push and for `gh pr create` (`stages/merge/activities.py:232`), inside `async def` | **thread**: a blocking call on the loop. Heartbeat from a thread, or move the calls to `to_thread` — done in T233: `to_thread` under `heartbeat_while` |
| `evaluate_gate` | merge `_ACT` 10 min (`stages/merge/step.py:482`, `:578`) | three lines, pure (`stages/merge/activities.py:246`) | **none**: returns at once; the 30 s config is the whole change — the bound landed on merge `_ACT` in T233, the body left bare |
| `prepare_base_worktree` | merge `_ACT` 10 min (`stages/merge/step.py:342`) | short body (`vcs/integration.py:279-293`); delegates to vcs helpers | **check first**: if a helper runs `subprocess.run`, it is a **thread**; otherwise none. Executor confirms before placing — confirmed in T233: `materialize_base` runs git, so **thread**, `to_thread` under `heartbeat_while` |
| `get_task_diff` | code `ACT` 10 min (`stages/code/step.py:704-707`, `stages/analyze/step.py:139`) | synchronous `_git(...)` calls, each a `subprocess.run` (`vcs/git.py:113-143`, helper `:23-53`) inside `async def` | **thread**: blocking subprocess on the loop |
| `check_test_drift` | code `ACT` 10 min (`stages/code/step.py:665-673`) | synchronous `_git(...)` calls (`vcs/git.py:200-250`) | **thread**, same as `get_task_diff` |
| `load_drift_globs` | code `ACT` 10 min (`stages/code/step.py:659-662`) | ten lines, file read (`stages/code/activities.py:124-133`) | **none** in practice; the config bound is the change |
| `load_session` | code `ACT` (`stages/code/step.py:374`, `handoff.py:69`); review `ACT` 5 min (`stages/review/step.py:298-301`) | `to_thread(_read_stored)`, awaited (`artifacts/read.py:65-72`) | **loop**: the loop awaits a thread; an asyncio heartbeat task runs meanwhile |
| `load_diff` | code `ACT` (`stages/code/step.py:712`); analyze `ACT` (`stages/analyze/step.py:146`) | `to_thread` (`artifacts/read.py:84-99`) | **loop**, as `load_session` |
| `build_trace_inventory` | analyze `_ACT` 10 min (`stages/analyze/step.py:223-230`) | synchronous loops, no await (`stages/analyze/activities.py:68-143`) | **thread**: CPU-bound and synchronous — done in T233: `to_thread` under `heartbeat_while` |
| `plan_research` | `RESEARCH_PLAN_ACT` 5 min (`stages/research/step.py:55-58`) | awaited LLM role call (`stages/research/stage.py:153`) | **loop**: asyncio heartbeat task (existing helper `_heartbeating`, `stages/research/stage.py:187-210`). This is an LLM role call, not a `model_request`; see O2a |
| `research_subquestion` | `RESEARCH_SQ_ACT` 20 min, **hb 60 s** (`stages/research/step.py:59-62`) | awaited LLM call inside `_research_subquestion_impl`, which already beats through `_heartbeating()` at 15 s (`stages/research/stage.py:241`, `:286`) | **loop, already beating**: only the config changes (60 s to 30 s) |
| `synthesize_brief` | `RESEARCH_SYNTH_ACT` 10 min (`stages/research/step.py:83-86`) | awaited LLM call (`stages/research/stage.py:464`, `:519`) | **loop**: `_heartbeating()` |
| `draft_constitution` | `DRAFT_ACT` 10 min (`stages/constitution/step.py:42-45`) | awaited LLM role call (`stages/constitution/stage.py:217`) | **loop**: asyncio heartbeat task (O2a applies to its model call) |
| `draft_requirements` | `DRAFT_ACT` 10 min (`stages/requirements/step.py:43-46`) | awaited LLM role call (`stages/requirements/stage.py:225`) | **loop**: as `draft_constitution` |

Not in the inventory's scope: `retro/step.py` (T225's; all its configs are at or under 2 minutes,
and `_EXPORT_ACT` goes to `STORE_RETRY`), `agents/roles.py` (model-request activities, O2a),
`workflows/crew.py` (its own workflow, not stage steps) and `workflows/deployment.py` (T224 put
the bound on its three configs; the file is simply not read here). Configs exactly at 2 minutes
(`architecture/step.py:47`, `intake/step.py:23`) are not over the threshold.

Flagged for the owner in T224 and settled by it: `RESEARCH_SQ_ACT` had a 60 s heartbeat, above the
30 s O2 names; it is 30 s since T224 (`research/step.py`, its nonRetryable pin untouched). Role-level overrides of
`activity_heartbeat_minutes` (`core/models.py:222`) could set a heartbeat above 30 s; the inventory
calls the factories with an override and holds them to the same bound.
"""
# ruff: noqa: E501 -- the determination table in the docstring is one wide row per activity

from __future__ import annotations

import ast
import asyncio
import importlib
import time
import uuid
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from temporalio import activity, workflow
from temporalio.api.enums.v1 import EventType
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from sdlc.converter import sdlc_data_converter
from sdlc.stages.code.acts import ACT

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src" / "sdlc"

O2_THRESHOLD = timedelta(minutes=2)
O2_HEARTBEAT = timedelta(seconds=30)
HEARTBEAT_BOUND_S = 30
SLACK_S = 60
START_TO_CLOSE_S = 600  # the D2 figure: what a silent worker cost before O2 (ACT had no heartbeat)

pytestmark = pytest.mark.temporal


# --- the inventory: every step config over two minutes, read from the files ---------------


def _scope() -> list[Path]:
    """The stage step modules, retro excepted (T225's), the code stage's configs, and (T232) the two
    graph-node modules whose activities are run steps too: TaskHost's worktree and merge, precode's
    integration branch."""
    steps = [p for p in sorted((SRC / "stages").glob("*/step.py")) if p.parent.name != "retro"]
    return [
        *steps,
        SRC / "stages" / "code" / "acts.py",
        SRC / "workflows" / "task_host.py",
        SRC / "workflows" / "graph_nodes" / "precode.py",
    ]


def _module(path: Path) -> Any:
    return importlib.import_module("sdlc." + ".".join(path.relative_to(SRC).with_suffix("").parts))


def _is_config_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return (isinstance(func, ast.Attribute) and func.attr == "ActivityConfig") or (
        isinstance(func, ast.Name) and func.id == "ActivityConfig"
    )


def _inventory() -> list[tuple[str, str, dict[str, Any]]]:
    """(label, file:line, config) for each ActivityConfig of the scope.

    A module-level config is read by its name. A factory (a function with a `role_cfg`
    parameter) is called with a role override that sets 1 hour and no heartbeat, so the override
    branch is held to the bound too.
    """
    found: list[tuple[str, str, dict[str, Any]]] = []
    for path in _scope():
        module = _module(path)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        rel = path.relative_to(REPO).as_posix()
        for node in tree.body:
            if isinstance(node, ast.Assign) and _is_config_call(node.value):
                name = node.targets[0].id if isinstance(node.targets[0], ast.Name) else "?"
                found.append((name, f"{rel}:{node.lineno}", getattr(module, name)))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and any(
                a.arg == "role_cfg" for a in node.args.args
            ):
                if any(_is_config_call(n) for n in ast.walk(node)):
                    stub = SimpleNamespace(
                        activity_timeout_hours=1, activity_heartbeat_minutes=None
                    )
                    config = getattr(module, node.name)(stub)
                    found.append((f"{node.name}(override)", f"{rel}:{node.lineno}", config))
    return found


def _seconds(value: Any) -> float | None:
    return value.total_seconds() if isinstance(value, timedelta) else None


def test_every_step_config_over_two_minutes_carries_a_30s_heartbeat() -> None:
    """O2 without a remainder and without an exemption list: every step config over two minutes
    carries the bound. T224 recorded four configs as exempt until their long users beat (a bound
    on a silent body false-timeouts a healthy run); T233 made those users beat and lifted all
    four. That the bodies beat is held per body by ``tests/test_o2_body_beats.py``."""
    entries = _inventory()
    assert len(entries) >= 10, f"the inventory found {len(entries)} configs; the scan is blind"
    over = [
        (label, where, config)
        for label, where, config in entries
        if (_seconds(config.get("start_to_close_timeout")) or 0) > O2_THRESHOLD.total_seconds()
    ]
    assert over, "no step config is over two minutes; the scope or the reader has drifted"
    failing = []
    for label, where, config in over:
        heartbeat = _seconds(config.get("heartbeat_timeout"))
        if heartbeat != O2_HEARTBEAT.total_seconds():
            s2c = _seconds(config["start_to_close_timeout"])
            failing.append(
                f"{where} {label}: start_to_close={s2c:.0f}s, "
                f"heartbeat_timeout={'none' if heartbeat is None else f'{heartbeat:.0f}s'} "
                "(O2 needs 30s)"
            )
    assert not failing, "step configs over two minutes without O2's 30 s heartbeat:\n  " + (
        "\n  ".join(failing)
    )


def test_the_inventory_covers_the_code_stage_long_and_override_configs() -> None:
    """D2's shape (ACT), the long config and both override factories must be in the reading."""
    labels = {label for label, _, _ in _inventory()}
    assert {"ACT", "LONG_ACT", "_LONG_ACT"} <= labels, labels
    assert "_long_act(override)" in labels, labels


def _scheduled_through_store_act(path: Path, activity_name: str, config_name: str) -> bool:
    """True when the module schedules ``activity_name`` with ``pools.store_act(<config_name>)``
    among its options. Read by AST: a dropped wrapper, a bare config or a rename fails the row."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "execute_activity"
        ):
            continue
        if not (
            node.args and isinstance(node.args[0], ast.Name) and node.args[0].id == activity_name
        ):
            continue
        for sub in ast.walk(node):
            if (
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Attribute)
                and sub.func.attr == "store_act"
                and sub.args
                and isinstance(sub.args[0], ast.Name)
                and sub.args[0].id == config_name
            ):
                return True
    return False


def test_the_bounded_configs_store_sites_carry_the_bound_through_store_act() -> None:
    """The four configs T233 bounded serve store reads as well as their long users (merge's
    calibration verdict, analyze's diff read-back, review's session load): each of those sites
    goes through ``pools.store_act``, which stamps O2's bound above two minutes. Review's ``ACT``
    joined the row in T233, its one user being ``load_session``. The modules are imported the way
    the inventory imports them: the package ``__init__`` re-exports a ``step`` FUNCTION that
    shadows the submodule.

    The config-level check cannot fail while these configs carry the bound themselves, so the
    row also holds the site the brief names: review schedules ``load_session`` through
    ``store_act(ACT)``."""
    from sdlc.pools import store_act

    analyze = importlib.import_module("sdlc.stages.analyze.step")
    merge = importlib.import_module("sdlc.stages.merge.step")
    review = importlib.import_module("sdlc.stages.review.step")
    for config in (merge._ACT, merge._INTEG_ACT, analyze._ACT, review.ACT):
        assert _seconds(store_act(config).get("heartbeat_timeout")) == O2_HEARTBEAT.total_seconds()
    assert _scheduled_through_store_act(
        SRC / "stages" / "review" / "step.py", "load_session", "ACT"
    ), "review/step.py no longer schedules load_session through pools.store_act(ACT)"


# --- the documents: a slice does not deny the bound its config carries (T231, Constitution VIII) ---


@pytest.mark.parametrize("stage", ["constitution", "requirements"])
def test_the_draft_slices_agents_md_state_the_bound_their_draft_config_carries(stage: str) -> None:
    """T224 put O2's 30 s on both DRAFT_ACTs; their AGENTS.md went on saying "no heartbeat — the
    run is short" until T231 (Constitution VIII: a document moves with its code). The row reads the
    file beside the config, so the claim cannot drift back. The bullet is read flattened, because
    the stale claim was split across its two lines ("... attempts; no" / "heartbeat — ...")."""
    config = _module(SRC / "stages" / stage / "step.py").DRAFT_ACT
    assert _seconds(config["heartbeat_timeout"]) == O2_HEARTBEAT.total_seconds()
    lines = (SRC / "stages" / stage / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    starts = [i for i, ln in enumerate(lines) if ln.lstrip().startswith("- Activities:")]
    assert len(starts) == 1, (
        f"{stage}/AGENTS.md needs one '- Activities:' bullet; found {len(starts)}"
    )
    bullet: list[str] = [lines[starts[0]]]
    for ln in lines[starts[0] + 1 :]:
        if not ln.startswith((" ", "\t")):
            break
        bullet.append(ln)
    said = " ".join(" ".join(bullet).split())
    assert "no heartbeat" not in said, (
        f"{stage}/AGENTS.md still says its draft activity has no heartbeat; DRAFT_ACT carries "
        f"O2's bound: {said!r}"
    )
    assert "heartbeat" in said and "30 s" in said, (
        f"{stage}/AGENTS.md does not state the bound its draft activity runs under: {said!r}"
    )


# --- the behaviour: a silent worker's step is retried at the bound, not at start_to_close --


_PROBE_QUEUE = "o2-probe"


@workflow.defn(name="O2ProbeWorkflow")
class O2ProbeWorkflow:
    """Runs the step with the real ACT config, the config D2 measured."""

    @workflow.run
    async def run(self) -> str:
        return await workflow.execute_activity("o2_probe_step", **ACT)


def _probe_activity(
    body_returned: asyncio.Event, seen: list[int], release: asyncio.Event, marks: dict[int, float]
):
    """The step D2 measured: attempt 1 goes silent — no heartbeat, no completion report —
    until the test releases it. Cancelling the worker instead was measured to block the
    event loop (the SDK's shutdown waits on the activity thread), so the silence is the
    body's own, and the server's heartbeat timer is the only thing that can notice it."""

    @activity.defn(name="o2_probe_step")
    async def step() -> str:
        attempt = activity.info().attempt
        seen.append(attempt)
        marks[attempt] = time.monotonic()
        if attempt == 1:
            body_returned.set()
            await release.wait()
        return f"attempt-{attempt}"

    return step


def _worker(client: Any, step: Any) -> Worker:
    return Worker(
        client,
        task_queue=_PROBE_QUEUE,
        workflows=[O2ProbeWorkflow],
        activities=[step],
        workflow_runner=UnsandboxedWorkflowRunner(),
    )


@pytest.mark.asyncio
async def test_a_step_whose_worker_stops_reporting_is_retried_within_the_heartbeat_bound() -> None:
    body_returned = asyncio.Event()
    release = asyncio.Event()
    seen: list[int] = []
    marks: dict[int, float] = {}
    step = _probe_activity(body_returned, seen, release, marks)
    # Real time: the bound under test is the server's own 30 s heartbeat timer, and the
    # time-skipping server never reaches it while a silent attempt holds the client busy
    # (measured: handle.result() parked past 900 s). Thirty real seconds is the honest price.
    async with await WorkflowEnvironment.start_local(data_converter=sdlc_data_converter) as env:
        async with _worker(env.client, step):
            handle = await env.client.start_workflow(
                O2ProbeWorkflow.run, id=f"o2-{uuid.uuid4()}", task_queue=_PROBE_QUEUE
            )
            await asyncio.wait_for(body_returned.wait(), 60)  # attempt 1 is silent now
            result = await asyncio.wait_for(handle.result(), 120)
            release.set()  # let the timed-out attempt finish so the worker can shut down

        assert result == "attempt-2", result
        assert seen[:2] == [1, 2], seen
        history = (await handle.fetch_history()).events
        # Temporal writes no event for a retried attempt: the history of this run is
        # SCHEDULED, STARTED(attempt=2), COMPLETED (measured on server 1.32.3). The
        # attempt number is the record that attempt 1 ended without completing, and the
        # gap below is what names the cause: a heartbeat bound retries in ~30 s, a
        # start_to_close wait in 600 s (the D2 gap).
        started = [
            e.activity_task_started_event_attributes.attempt
            for e in history
            if e.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED
        ]
        assert started == [2], started
        gap = marks[2] - marks[1]
        bound = HEARTBEAT_BOUND_S + SLACK_S
        assert gap <= bound, (
            f"attempt 2 started {gap:.0f}s after attempt 1 went silent; O2's bound is {bound}s "
            f"(30s heartbeat + {SLACK_S}s slack); a start_to_close wait would be {START_TO_CLOSE_S}s"
        )
        assert gap < START_TO_CLOSE_S, f"the step waited {gap:.0f}s: the D2 gap"
