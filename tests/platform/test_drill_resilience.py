"""027 T222 (stage BE-2, the resilience rows): the drill's window widens past the pin, RED first.

BE-1's drill (T118, `test_exit_be1.py`) kills a service and restarts it 1 second later. That
gap, GAP_S = 1, is defined there and stays BE-1's floor: Docker's own restart policy brings a
crashed container back after about that long. This file does not redefine it. Past the pin, the
T118 contract (section 2.3) recorded the findings D1, D2, D3a, D3b and R9 (the labels follow
the contract, not the inbox card, which swaps D1 and D2). BE-2 writes the rows that pin the
widened window the fixed engine must survive — a strict xfail naming its finding and its
fixing task, except r02, which the 2026-12-19 ruling made non-strict on the measured
survival coin — until T230 removes the markers:

- r01, D3a: rustfs killed for WIDE_GAP_S = 6 s in the code stage — the run must end like the
  reference. FLIPPED by T223 (O1's STORE_RETRY landed; the row runs unmarked and must pass).
  It was the one strict xfail: rustfs failed deterministically pre-fix (5 of 5 moments
  across the record and this suite). RULINGS that shaped it (orchestrator): strict on rustfs
  only (2026-12-18); the postgres/temporal survival guard cells were dropped (2026-12-19) —
  postgres survival at this gap measured 3 of 4, temporal 1 of 2 drew D1's dns-error —
  coins, not pins; temporal's survival is r02's to pin, and after T227 flips, r02 is the
  guard.
- r02, D1: temporal killed at the plan gate, the driver does not end the run. Flipped by
  T227. RULING (orchestrator, 2026-12-19): strict=False — the letter's strict premise
  assumed the driver's death was the norm, but the measurement says the survival coin lands
  both ways (record 1 of 2; this suite's driver survived 2 of 2), so a strict xfail here
  fails the suite on the good draw. The row still documents D1; xfail marks the window
  where survival is not yet guaranteed by a budget; T230 removes the marker once T227's
  retry makes survival deterministic.
- r03, D2: postgres (Temporal's own store) killed at WIDE_GAP_S right after the architecture
  approval, the planner's model request next; the step must come back within O2's 30 s
  heartbeat bound measured from the reference run's duration, not wait its 600 s
  start_to_close. Flipped by T224 only under the open O2a ruling (be2-owner-gate.md); until
  then it stays an xfail as a recorded limit (FR-019). RULING (orchestrator, 2026-12-18):
  written per the task letter — the demo's scripted model activities take milliseconds, so a
  kill that misses the flight makes the run complete and XPASSes; the risk is recorded here
  and handled by the same re-run discipline as r02.
- r04, D3b: rustfs down through the export at the merge gate — the run is never `deployed`
  with the export missing. The row holds a `docker pause` from the merge-gate line until the
  demo ends, so the export meets a down store whatever the driver's timing (the kill-and-gap
  shape raced the ~0.5 s answer-to-export window). FLIPPED by T225 (O3): the export runs
  under O1's budget and its exhaustion raises `RunExportLost`, which fails the run through
  the existing failure path — the row runs unmarked and must pass.
- r05, R9: a run stalled by a blocked step closes with the stall reason within O4's bound.
  The block is a paused rustfs at the start of the code stage; STALL_S = 120 s sits above the
  S3 client's own timeouts so the watchdog is what ends the run, not the store call. The
  stall bound is lowered through the run input (the demo's --stall-s: T226's Files were
  ruled on 2026-12-18 to include the demo input plumbing). FLIPPED by T226: the watchdog
  fails the run as RunStalled at the bound; the row runs unmarked and must pass.

Every row fails fast pre-fix at its named bound: none waits out a 600 s start_to_close, a 30
minute stall default, or the demo's own timeout as if it were the finding. `docker pause` is
a second door in this file on purpose (the kit's one kill door is `kill_and_restart`); h09
polices the kit, this comment polices the pause.

The stack, the reference run and every kill, read and comparison come from `drill_kit`
(T221). The fixtures are this module's own (the contract's section 8), so the reference run —
and its duration, which bounds r03 — is taken on this suite's own stack.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from drill_kit import (
    DEMO,
    REPO,
    TAG,
    DemoRun,
    Install,
    base_env,
    bounded,
    compare,
    container_id,
    docker,
    kill_and_restart,
    make_install,
    popen,
    read_history,
    start_demo,
    wait_healthy,
    wait_until,
)

# --- constants -----------------------------------------------------------------------------

WIDE_GAP_S = 6  # O1's budget allows it: past the measured 5-6 s cells (contract 2.2)

# The driver's own lines. "approved gate '<g>'" is printed after the signal is confirmed
# (the code stage follows at once); "waiting on a human: <g> (round <n>" is the gate open,
# before its answer. transport.py's describe renders a gate as "<gate> (round <n>)".
TRIGGER = "approved gate 'plan'"  # the start of the code stage, as in T118
AFTER_ARCHITECTURE = "approved gate 'architecture'"  # the planner's model request is next
AT_MERGE_GATE = "waiting on a human: merge (round "  # before the merge answer, so before retro

HEARTBEAT_BOUND_S = 30  # O2: heartbeat_timeout on steps whose start_to_close exceeds 2 min
STEP_START_TO_CLOSE_S = 600  # D2: what the orphaned step waits today; no row waits it out
SLACK_S = 60  # a bound's margin: Temporal's ~5 s boot, a replay, a slow host
STALL_S = 120  # O4's stall_s for the row: above the S3 client's 60 s read timeout (chaos B4)
EXPORT_EXHAUSTION_S = 420  # O1's budget spent against a paused store: 7 x ~33 s + backoff + slack
STALL_REASON = "stalled"  # T226 names the reason; the row pins the word it looks for
STALL_FLAG = "--stall-s"  # T226's demo plumbing; absent today (the row's capability check)

IMAGE = "ghcr.io/kit-kroker/kroker-worker"  # T117's image name, as in the exit suite
DOCKER_ROW = pytest.mark.skipif(shutil.which("docker") is None, reason="needs docker")

# What a pre-fix row may raise for its failure to count as the finding: the row's own
# asserts, the kit's pytest.fail doors, and bounded()'s subprocess.TimeoutExpired. Anything
# else (a NameError, a fixture error) is a hard failure, never a recorded xfail.
EXPECTED = (AssertionError, pytest.fail.Exception, subprocess.TimeoutExpired)

# --- the strict-xfail reasons: the finding, the owner-gate bound it waits for, the fixing task

R01_REASON = (
    "D3a (T118 contract 2.3): a store-touching step's RetryPolicy(maximum_attempts=3) with the "
    "default backoff gives up at 0, 1, 3 s, before rustfs restarted after {gap} s is back "
    "(measured 0 of 2 at 4 s, failed 4 of 4 moments at 5-6 s). Waits for O1's STORE_RETRY "
    "(initial 1 s, coefficient 2, max 10 s, >= 30 s cumulative backoff). Fixed by T223."
)
R02_REASON = (
    "D1 (T118 contract 2.3): the demo driver treats an RPC error from handle.result() or "
    "_drive's query/submit during a Temporal restart like a failed run and terminates it "
    "(src/sdlc/demo/run.py:135-143). strict=False by ruling (orchestrator, 2026-12-19): "
    "survival at this gap is a measured coin — the record drew 1 of 2 cells, this suite's "
    "driver survived 2 of 2 — so a strict xfail fails the suite on the good draw. The marker "
    "says the window is not yet guaranteed by a retry budget; T227 adds the budget and T230 "
    "removes the marker."
)
R03_REASON = (
    "D2 (T118 contract 2.3): a model-request activity whose completion report is lost while "
    "Temporal's store is down waits its 600 s start_to_close (AGENT_ACTIVITY_CONFIG, "
    "src/sdlc/agents/roles.py:41-44) before attempt 2. Waits for O2's heartbeat_timeout=30s. "
    "O2a is OPEN (be2-owner-gate.md): agents/loader.py:583-592 refuses a heartbeat on a model "
    "activity (FR-019 strict neutrality), so T224 covers ACT and the stage activities only "
    "and this row stays XFAIL as a recorded limit without that ruling. Fixed by T224 only "
    "under O2a. The demo's scripted model activities take milliseconds, so a kill that misses "
    "the flight lets the run complete and XPASSes; handled by the r02 re-run discipline."
)
R04_REASON = (
    "D3b (T118 contract 2.3): export_run_artifacts has maximum_attempts=1 and an "
    "'except Exception: pass' call site (src/sdlc/stages/retro/step.py:40-43, :88-101), so an "
    "object store down at the export leaves the run 'deployed' with the export missing (44 of "
    "45 steps measured). Waits for O3 (the export under O1's budget; exhaustion fails the run "
    "through the existing failure path, no new outcome value). Fixed by T225."
)

R05_REASON = (
    "R9 (T118 contract 2.3): start_graph_run (src/sdlc/graph/start.py:78) passes an id and a "
    "task queue alone and the graph workflow has no stall watchdog, so a run blocked on a "
    "step stays open until its starter gives up. Waits for O4's watchdog (stall_s, default "
    "30 min, lowered here through the run input; execution_timeout 7 days as the backstop). "
    "Fixed by T226, whose Files were ruled to include the demo input plumbing."
)


# --- the fixtures of section 8, this module's own: one stack, torn down always, T108's guard


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("t222")


@pytest.fixture(scope="module")
def image(root: Path) -> str:
    """The kroker image of this tree, built once for this module."""
    tag = f"{IMAGE}:{TAG}"
    done = bounded(["docker", "build", "-q", "--target", "runtime", "-t", tag, str(REPO)], 3600)
    if done.returncode != 0:
        pytest.skip(f"cannot build {tag}: {done.stderr[-400:]}")
    return tag


@pytest.fixture(scope="module")
def leaked_volumes() -> Iterator[None]:
    """T108's guard, and the removal of the image tag every row ran on."""
    yield
    label = f"label=com.docker.compose.project={TAG}"
    listed = docker("volume", "ls", "-q", "--filter", label).stdout.split()
    if listed:
        docker("volume", "rm", "-f", *listed, timeout=120)
        pytest.fail(f"a volume outlived its stack {TAG}: {listed}")
    docker("image", "rm", "-f", f"{IMAGE}:{TAG}", timeout=120)


@pytest.fixture(scope="module")
def stack(root: Path, image: str, leaked_volumes: None) -> Iterator[Install]:
    """Brought up once per module by the documented command (R8), torn down always."""
    inst = make_install(root, "stack")
    env = base_env(
        KROKER_ENV_FILE=str(inst.env),
        KROKER_COMPOSE_FILE=str(REPO / "docker-compose.prod.yml"),
        KROKER_COMPOSE_PROJECT=inst.project,
    )
    script = str(REPO / "deploy" / "scripts" / "install.sh")
    try:
        done = bounded(["sh", script, "--no-pull", "--no-smoke"], 900, env=env, cwd=str(REPO))
        assert done.returncode == 0, (done.stdout + done.stderr)[-4000:]
        yield inst
    finally:
        inst.down()


@pytest.fixture(scope="module")
def reference(stack: Install) -> dict[str, Any]:
    """One uninterrupted run on this module's stack, the yardstick of r01-r04, with the time
    it took: r03's O2 bound is measured from it, not from a made-up budget (chaos B2)."""
    started = time.monotonic()
    demo = start_demo(stack)
    if not demo.wait_for("started ", 120):
        pytest.fail(
            f"the reference run's start line never came; its last lines:\n{demo.lines[-8:]}"
        )
    code = demo.wait(240)
    assert code == 0 and demo.run_id is not None, f"the reference run: {code}, {demo.lines[-8:]}"
    assert any(line.startswith("outcome: deployed:") for line in demo.lines), demo.lines[-8:]
    return {
        "exit_code": code,
        "lines": list(demo.lines),
        "seconds": time.monotonic() - started,
        "history": read_history(stack, demo.run_id),
    }


# --- helpers local to these rows -----------------------------------------------------------


def _deployed(demo: DemoRun) -> bool:
    return any(line.startswith("outcome: deployed:") for line in demo.lines)


def _started(demo: DemoRun, trigger: str, what: str) -> None:
    """The run is up and its trigger came while it still ran; otherwise nothing is killed."""
    wait_until(lambda: demo.run_id, f"{what}: the run's start line", 90)
    assert demo.wait_for(trigger, 90), f"{what}: {trigger!r} never came; nothing was killed"
    assert not demo.ended(), f"{what}: the run had ended before the fault"


def _heal(stack: Install, service: str) -> None:
    """Bring a faulted service back whatever the row's outcome (chaos K4): the next row must
    never fail for this row's leftover."""
    state = docker("inspect", "-f", "{{.State.Status}}", container_id(stack, service))
    if state.stdout.strip() == "paused":
        docker("unpause", container_id(stack, service))
    wait_healthy(stack, service)


# --- r01-r05: the rows ---------------------------------------------------------------------


@pytest.mark.docker
@DOCKER_ROW
@pytest.mark.xfail(strict=True, raises=EXPECTED, reason=R01_REASON.format(gap=WIDE_GAP_S))
def test_r01_rustfs_killed_at_the_wide_gap_in_the_code_stage_ends_the_run_like_the_reference(
    stack: Install, reference: dict[str, Any]
) -> None:
    """D3a, T223. Like T118's d03, at WIDE_GAP_S instead of GAP_S, on the one service whose
    failure at this gap is deterministic (rustfs 5 of 5; the store-touching step's retries
    end at 4 s while the store is still down). The postgres and temporal survival cells were
    ruled out as guards (2026-12-19): measured 3 of 4 and 1 of 2 — coins, not pins; r02
    carries temporal. Server-side retries leave no failed event in a history when the last
    attempt succeeds, so a fixed run compares equal to the reference, failed attempts
    included. Fails fast today: the run FAILS on get_task_diff about 4 s after the kill
    (contract 2.2)."""
    try:
        demo = start_demo(stack)
        _started(demo, TRIGGER, "rustfs")
        restart = kill_and_restart(stack, "rustfs", WIDE_GAP_S)
        moment = f"rustfs: killed at {TRIGGER!r}, restarted {WIDE_GAP_S}s later ({restart})"
        code = demo.wait(180)
        assert code == 0, f"{moment}: the demo exited {code}; its last lines:\n{demo.lines[-8:]}"
        assert _deployed(demo), moment
        assert restart["kill_rc"] == 0 and restart["start_rc"] == 0, moment
        assert restart["started_after"] > restart["started_before"], moment
        wait_healthy(stack, "rustfs")
        assert demo.run_id is not None, moment
        diffs = compare(reference["history"], read_history(stack, demo.run_id))
        assert diffs == [], f"{moment}: {diffs}"
    finally:
        _heal(stack, "rustfs")


@pytest.mark.docker
@DOCKER_ROW
@pytest.mark.xfail(strict=False, raises=EXPECTED, reason=R02_REASON)
def test_r02_temporal_killed_at_the_plan_gate_does_not_make_the_driver_end_the_run(
    stack: Install, reference: dict[str, Any]
) -> None:
    """D1, T227. The kill lands at the plan gate: the driver's next query or its submit
    meets a Temporal that is down for about WIDE_GAP_S + boot. Today the driver either dies
    on the RPC and terminates a healthy run (the demo exits nonzero), or _drive dies and
    nothing answers the gate, so the run never completes in the row's wait. Post-fix the
    driver retries within O1's budget and the run ends like the reference."""
    try:
        demo = start_demo(stack)
        _started(demo, TRIGGER, "temporal")
        restart = kill_and_restart(stack, "temporal", WIDE_GAP_S)
        moment = f"temporal: killed at {TRIGGER!r}, restarted {WIDE_GAP_S}s later ({restart})"
        assert restart["kill_rc"] == 0 and restart["start_rc"] == 0, moment
        assert restart["started_after"] > restart["started_before"], moment
        wait_healthy(stack, "temporal")
        # By the time Temporal is healthy again the driver must not have ended the run: a
        # 6 s outage sits well inside a run that takes the reference's whole duration, so an
        # ended demo here is D1's terminate, not the run's own end.
        assert not demo.ended() or _deployed(demo), (
            f"{moment}: the driver ended the run while Temporal was down (D1); its last "
            f"lines:\n{demo.lines[-8:]}"
        )
        code = demo.wait(180)
        assert code == 0, f"{moment}: the demo exited {code}; its last lines:\n{demo.lines[-8:]}"
        assert _deployed(demo), moment
        assert demo.run_id is not None, moment
        diffs = compare(reference["history"], read_history(stack, demo.run_id))
        assert diffs == [], f"{moment}: {diffs}"  # "the run ended TERMINATED" is D1's signature
    finally:
        _heal(stack, "temporal")


@pytest.mark.docker
@DOCKER_ROW
@pytest.mark.xfail(strict=True, raises=EXPECTED, reason=R03_REASON)
def test_r03_postgres_killed_under_a_model_request_the_step_returns_within_the_heartbeat_bound(
    stack: Install, reference: dict[str, Any]
) -> None:
    """D2, T224 (under O2a only). Pass 6: the planner's model request started, postgres
    (Temporal's store) died under the next history write, and the worker gave up its
    completion report after about 9 s; the step would sit its 600 s start_to_close and rerun
    as attempt 2. The trigger is the architecture approval because the planner's model
    request is the next dispatch. The row's bound is the reference duration plus O2's 30 s
    heartbeat plus slack: it fails at that bound today (the orphaned step never reports),
    never at the 600 s start_to_close."""
    try:
        demo = start_demo(stack)
        _started(demo, AFTER_ARCHITECTURE, "postgres")
        restart = kill_and_restart(stack, "postgres", WIDE_GAP_S)
        moment = (
            f"postgres (Temporal's store): killed at {AFTER_ARCHITECTURE!r}, restarted "
            f"{WIDE_GAP_S}s later ({restart})"
        )
        assert restart["kill_rc"] == 0 and restart["start_rc"] == 0, moment
        assert restart["started_after"] > restart["started_before"], moment
        wait_healthy(stack, "postgres")
        wait_healthy(stack, "temporal")  # the store's return is what starts O2's clock
        bound = reference["seconds"] + HEARTBEAT_BOUND_S + SLACK_S
        assert bound < STEP_START_TO_CLOSE_S + reference["seconds"], (
            "the row's own promise: fail at O2's bound, never at the 600 s start_to_close"
        )
        # DemoRun.wait fails the row ("did not end within") at the bound: that is D2 today.
        code = demo.wait(bound)
        assert code == 0, f"{moment}: the demo exited {code}; its last lines:\n{demo.lines[-8:]}"
        assert _deployed(demo), moment
        assert demo.run_id is not None, moment
        diffs = compare(reference["history"], read_history(stack, demo.run_id))
        assert diffs == [], f"{moment}: {diffs}"
    finally:
        _heal(stack, "postgres")


@pytest.mark.docker
@DOCKER_ROW
@pytest.mark.xfail(strict=True, raises=EXPECTED, reason=R04_REASON)
def test_r04_rustfs_down_through_the_merge_gate_the_run_is_never_deployed_without_its_export(
    stack: Install, reference: dict[str, Any]
) -> None:
    """D3b, T225 (flipped). The row holds rustfs PAUSED from the merge-gate line until the
    demo ends, so the export meets a down store whatever the driver's 0.1 s answer timing
    (the kill-and-restart shape raced the answer-to-export window, about 0.5 s, scoping M2).
    Before T225 the export's single attempt died against the paused store, an 'except
    Exception: pass' swallowed it, and the run said deployed with the export missing. Now
    the export exhausts O1's budget and raises RunExportLost: the run FAILS through the
    existing failure path (O3; no new outcome value). Either honest outcome passes:
    deployed with the export completed, or FAILED. `docker pause` is this file's second
    door, stated in the docstring."""
    run_order = reference["history"]["workflows"][0]["order"]
    assert "export_run_artifacts" in run_order, "the reference run has no export to lose"
    paused = False
    try:
        # The export must exhaust O1's whole budget before the run fails: seven attempts,
        # each about 33 s against a paused store (the S3 client: a 10 s connect timeout,
        # three HTTP attempts), plus ~35 s of backoff. The demo's own 150 s timer would end
        # the run first and for the wrong reason, so it is raised past the exhaustion.
        demo = start_demo(stack, timeout_s=EXPORT_EXHAUSTION_S + 120)
        _started(demo, AT_MERGE_GATE, "rustfs")
        done = docker("pause", container_id(stack, "rustfs"))
        assert done.returncode == 0, f"rustfs was not paused: {done.stderr[-400:]}"
        paused = True
        moment = f"rustfs: paused at {AT_MERGE_GATE!r}"
        assert not demo.ended(), f"{moment}: the run had ended before the store was down"
        code = demo.wait(EXPORT_EXHAUSTION_S)
        assert demo.run_id is not None, moment
        history = read_history(stack, demo.run_id)
        run = history["workflows"][0]
        exported = "export_run_artifacts" in run["order"]
        lost = [a for a in run["failed"] if a["type"] == "export_run_artifacts"]
        assert not (_deployed(demo) and not exported), (
            f"{moment}: the run says deployed and its export is missing (D3b); failed export "
            f"attempts: {lost}"
        )
        if _deployed(demo):
            assert run["close"] == "COMPLETED", f"{moment}: deployed but closed {run['close']}"
        else:
            assert run["close"] == "FAILED", f"{moment}: not deployed, yet closed {run['close']}"
            assert code != 0, f"{moment}: a failed run exited {code}"
    finally:
        if paused:
            _heal(stack, "rustfs")


@pytest.mark.docker
@DOCKER_ROW
@pytest.mark.xfail(strict=True, raises=EXPECTED, reason=R05_REASON)
def test_r05_a_run_stalled_by_a_blocked_step_closes_with_the_stall_reason_within_the_bound(
    stack: Install,
) -> None:
    """R9, T226. The block: rustfs is paused at the start of the code stage, so the store
    call in get_task_diff hangs on an open connection; the S3 client's 60 s read timeout
    makes every attempt crawl, so no step completes and no gate is open. With the stall
    bound lowered to STALL_S through the run input, the watchdog must fail the run with
    STALL_REASON within STALL_S + SLACK_S — well before the S3 chain resolves, so the
    watchdog is what closes the run (chaos B4). Today nothing carries the bound: the row's
    capability check fails in seconds with the reason named (the demo takes only --out and
    --timeout; see the docstring's T226 note). The demo's own --timeout is set past the
    bound, so the demo's timeout is never what ends the run inside the row."""
    from sdlc.demo.__main__ import build_parser

    try:
        build_parser().parse_args([STALL_FLAG, str(STALL_S)])
    except SystemExit:
        pytest.fail(
            f"the run cannot be given a stall bound: `python -m sdlc.demo {STALL_FLAG}` does "
            "not exist and no run input carries one (R9: no stall limit anywhere; T226, "
            "Files widened by the 2026-12-18 ruling)"
        )
    paused = False
    try:
        bound = STALL_S + SLACK_S
        args = list(DEMO)
        args[args.index("--timeout") + 1] = str(bound + 120)
        demo = DemoRun(popen(stack.cmd(*args, STALL_FLAG, str(STALL_S))))
        _started(demo, TRIGGER, "rustfs paused")
        done = docker("pause", container_id(stack, "rustfs"))
        assert done.returncode == 0, f"rustfs was not paused: {done.stderr[-400:]}"
        paused = True
        moment = f"rustfs: paused at {TRIGGER!r}"
        assert not demo.ended(), f"{moment}: the run had ended before the stall"
        code = demo.wait(bound)
        text = "\n".join(demo.lines)
        assert code != 0 and not _deployed(demo), (
            f"the stalled run did not fail within {bound}s: exit {code}; its last lines:\n"
            f"{demo.lines[-8:]}"
        )
        assert STALL_REASON in text, (
            f"the run closed without the stall reason {STALL_REASON!r}; its last lines:\n"
            f"{demo.lines[-12:]}"
        )
        assert demo.run_id is not None
        run = read_history(stack, demo.run_id)["workflows"][0]
        assert run["close"] == "FAILED", f"the stalled run closed {run['close']}, not FAILED"
    finally:
        if paused:
            _heal(stack, "rustfs")
