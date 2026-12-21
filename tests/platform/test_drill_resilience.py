"""027 T222/T230 (stage BE-2): the drill's window, widened past BE-1's pin.

BE-1's drill (T118, `test_exit_be1.py`) kills a service and restarts it 1 second later. That
gap, GAP_S = 1, is defined there and stays BE-1's floor: Docker's own restart policy brings a
crashed container back after about that long. This file does not redefine it. It widens the
window: WIDE_GAP_S = 6, which O1's store retry budget allows and which is past the 5-6 s cells
T118 measured as failing (contract section 2.2). T118 recorded what failed there as the
findings D1, D2, D3a, D3b and R9 (the labels follow the contract's section 2.3, not the inbox
card, which swaps D1 and D2). The owner signed their fixes on 2026-12-18
(`be2-owner-gate.md`, O1-O4); each row here is one of them, retired by its task:

- r01 retired D3a (a step's retries end before a store is back): T223. rustfs is killed for
  WIDE_GAP_S in the code stage and the run ends like the reference, because O1's one store
  retry policy (1, 2, 4, 8, 10, 10 s; seven attempts) outlasts the restart. It was the one
  strict xfail of this file: rustfs failed deterministically before the fix (5 of 5 moments).
- r02 retired D1 (the demo driver ends a healthy run on an RPC error): T227. temporal is
  killed at the plan gate and the driver does not end the run: it retries an outage within
  O1's budget. Before the fix survival at this gap was a measured coin (the record drew 1 of
  2 cells), so the row sat as a non-strict xfail until the budget made it deterministic.
- r03 is D2's other half (a step in flight is orphaned), and it is NOT retired. postgres,
  which is Temporal's own store, is killed right after the architecture approval, the
  planner's model request next; the step must come back within O2's 30 s heartbeat bound, not
  wait its 600 s start_to_close. O2 as signed covers step activities, and T224 gave them the
  heartbeat; a model-request activity is covered only if O2a is ruled (`be2-owner-gate.md`:
  open, back to the owner, FR-019 strict neutrality). So r03 stays a recorded limit in this
  file, an xfail: D2's model-request half is not retired. It is non-strict by ruling
  (orchestrator, 2026-12-21, as r02 was): the scripted model request takes milliseconds, so
  the kill hits its flight only on some draws and a miss lets the run complete. Before T227
  the row xfailed for another reason, the driver's D1. It flips the day a ruling on O2a is
  recorded.
- r04 retired D3b (the export is lost under a `deployed` outcome): T225. rustfs is held down
  through the export at the merge gate, and the run is never `deployed` with the export
  missing: under O3 the export runs on O1's budget and its exhaustion fails the run as
  `RunExportLost`. Held by a `docker pause`, not a kill: a kill-and-restart raced the ~0.5 s
  answer-to-export window.
- r05 retired R9 (nothing ends a stalled run but its starter): T226. rustfs is paused at the
  start of the code stage so no step completes, and the run closes with the stall reason
  (RunStalled) within O4's bound, lowered to STALL_S for the row through the run input (the
  demo's --stall-s).

What stays a limit is stated, not hidden: one xfail, r03, non-strict, for D2's model-request
half (c08 pins that it is the only one, and why). The window itself is pinned by c06, the way
test_c05 pins GAP_S in `test_exit_be1.py`. The rows were written failing first (T222) and
flipped one by one; the rulings that shaped them along the way are in the record of each task.

Two things a reader of the rows should know. Every row fails fast at its named bound: none
waits out a 600 s start_to_close, a 30 minute stall default, or the demo's own timeout as if
it were the finding. And `docker pause` is a second door in this file on purpose (the kit's
one kill door is `kill_and_restart`; h09 of the exit suite polices the kit, this sentence
polices the pause).

The stack, the reference run and every kill, read and comparison come from `drill_kit`
(T221). The fixtures are this module's own (the contract's section 8), so the reference run,
and its duration, which bounds r03, is taken on this suite's own stack.
"""

from __future__ import annotations

import ast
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
STALL_FLAG = "--stall-s"  # T226's demo plumbing: the run input's stall bound

IMAGE = "ghcr.io/kit-kroker/kroker-worker"  # T117's image name, as in the exit suite
DOCKER_ROW = pytest.mark.skipif(shutil.which("docker") is None, reason="needs docker")

# What a pre-fix row may raise for its failure to count as the finding: the row's own
# asserts, the kit's pytest.fail doors, and bounded()'s subprocess.TimeoutExpired. Anything
# else (a NameError, a fixture error) is a hard failure, never a recorded xfail.
EXPECTED = (AssertionError, pytest.fail.Exception, subprocess.TimeoutExpired)

# --- the strict-xfail reasons: the finding, the owner-gate bound it waits for, the fixing task

R03_REASON = (
    "D2 (T118 contract 2.3): a model-request activity whose completion report is lost while "
    "Temporal's store is down waits its 600 s start_to_close (AGENT_ACTIVITY_CONFIG, "
    "src/sdlc/agents/roles.py:41-44) before attempt 2. Waits for O2's heartbeat_timeout=30s. "
    "O2a is OPEN (be2-owner-gate.md): agents/loader.py:583-592 refuses a heartbeat on a model "
    "activity (FR-019 strict neutrality), so T224 covers ACT and the stage activities only and "
    "this row stays XFAIL as a recorded limit without that ruling. Fixed by T224 only under O2a. "
    "strict=False by ruling (orchestrator, 2026-12-21, as r02 was on 2026-12-19): the demo's "
    "scripted model request takes milliseconds and the kill lands 0.2-0.5 s after the "
    "architecture approval, so it hits the flight only on some draws; a miss lets the run "
    "complete and a strict xfail fails the suite on it (T230's first full run: XPASS(strict)). "
    "Before T227 the row xfailed only because the driver died first (D1)."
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
def test_r02_temporal_killed_at_the_plan_gate_does_not_make_the_driver_end_the_run(
    stack: Install, reference: dict[str, Any]
) -> None:
    """D1, T227 (flipped). The kill lands at the plan gate: the driver's next query or its
    submit meets a Temporal that is down for about WIDE_GAP_S + boot. Before T227 the driver
    either died on the RPC and terminated a healthy run (the demo exited nonzero), or _drive
    died and nothing answered the gate, so the run never completed in the row's wait. Now
    every call of the driver goes through one outage retry on O1's schedule (the same numbers
    as the store policy), so the run ends like the reference. Only the run's own failure, the
    demo's --timeout, Ctrl-C, or an outage that outlasts the budget still reaches terminate."""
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
@pytest.mark.xfail(strict=False, raises=EXPECTED, reason=R03_REASON)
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
def test_r05_a_run_stalled_by_a_blocked_step_closes_with_the_stall_reason_within_the_bound(
    stack: Install,
) -> None:
    """R9, T226 (flipped). The block: rustfs is paused at the start of the code stage, so
    the store call in get_task_diff hangs on an open connection; the S3 client's 10 s
    connect timeout makes every attempt crawl, so no step completes and no gate is open.
    With the stall bound lowered to STALL_S through the run input (the demo's --stall-s,
    T226's ruled plumbing), the watchdog fails the run with STALL_REASON within
    STALL_S + SLACK_S — well before the store's own chain resolves, so the watchdog is
    what closes the run. Before T226 nothing carried the bound and nothing ended the run
    but the demo's own timer. The demo's --timeout is set past the bound, so the demo's
    timeout is never what ends the run inside the row."""
    from sdlc.demo.__main__ import build_parser

    assert build_parser().parse_args([STALL_FLAG, str(STALL_S)]).stall_s == STALL_S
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


# --- the fast rows: what this file pins, without Docker (c06-c08; T230) -------------------


def _module() -> ast.Module:
    return ast.parse(Path(__file__).read_text(encoding="utf-8"))


def _marked_rows() -> dict[str, dict[str, ast.expr]]:
    """Row name -> the keyword dict of its xfail marker, for every row that carries one."""
    found: dict[str, dict[str, ast.expr]] = {}
    for node in _module().body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_r"):
            continue
        for deco in node.decorator_list:
            if isinstance(deco, ast.Call) and getattr(deco.func, "attr", "") == "xfail":
                found[node.name] = {kw.arg: kw.value for kw in deco.keywords if kw.arg}
    return found


def test_c06_the_wide_gap_is_six_seconds():
    """The pin of this file, the way test_c05 pins GAP_S in the exit suite: O1's store budget
    allows a 6 s restart, past the 5-6 s cells T118 measured."""
    assert WIDE_GAP_S == 6


def test_c07_the_docstring_states_the_window_what_each_row_retired_and_bE1s_floor():
    doc = __doc__ or ""
    for phrase in (
        "WIDE_GAP_S = 6",  # the new window
        "GAP_S = 1",  # BE-1's floor, which stays where it was
        "test_exit_be1.py",
        "D3a",  # and which task retired each finding:
        "T223",
        "D1",
        "T227",
        "D3b",
        "T225",
        "R9",
        "T226",
        "O2a",  # and what is not retired:
        "model-request",
        "recorded limit",
    ):
        assert phrase in doc, phrase
    assert "RED first" not in doc.splitlines()[0], "the docstring still opens as a RED file"


def test_c08_only_r03_keeps_a_marker_and_it_is_o2as_recorded_limit():
    """Every xfail T223-T227 owned is removed. The one left is D2's model-request half, which
    stays for as long as O2a is open (FR-019). It is non-strict by ruling (2026-12-21): the
    kill hits the scripted model request's flight only on some draws, so a miss would fail a
    strict marker on a healthy run."""
    marked = _marked_rows()
    assert sorted(marked) == [
        "test_r03_postgres_killed_under_a_model_request_the_step_returns_within_the_heartbeat_bound"
    ], sorted(marked)
    keywords = marked[next(iter(marked))]
    strict = keywords["strict"]
    assert isinstance(strict, ast.Constant) and strict.value is False
    reason = keywords["reason"]
    assert isinstance(reason, ast.Name) and reason.id == "R03_REASON"
    assert "O2a" in R03_REASON and "recorded limit" in R03_REASON and "2026-12-21" in R03_REASON
