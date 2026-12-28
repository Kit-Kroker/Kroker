"""027 T118 (stage BE-1, the stage exit): a run survives a killed container, and no store is local.

On a prod stack brought up by the documented command, while a token-free demo run is at the start
of its code stage, each of the eight long-running services is killed in turn (AS-PLT-01) and
started again 1 second later. Each run must end completed, with the steps, the children, the
activity counts and the failed attempts of an uninterrupted reference run of the same inputs.
Storage is inspected for SQLite files and for writes to local disk (AS-PLT-06).

The gap is 1 second, a floor taken from Docker itself: its restart policy brings a crashed
container back after about that long (the first delay is 100 ms). The largest gap measured
survivable for every service is 3 seconds, and it is an edge, not a margin: there the
store-touching step's last retry and the store's return coincide, and in this suite that edge
failed two runs in seven (the object store once, the board's store once). The pin sits about two
seconds inside it, and no row goes beyond the pin. So a red row on this pin is a regression,
unless the host is a slower host by two seconds. The four failure modes past the edge were
recorded findings of this task (D1 to D3), not fixed by it; BE-2 retired them, below.

The findings measured beside it were recorded here, not fixed here: a driver that ends a
healthy run on an RPC error (D1), a step in flight that is orphaned (D2), a store whose retries
end before it is back (D3a), an export lost under a deployed outcome (D3b), and a stalled run
that nothing ends but its starter (R9). BE-2 retires them in
`tests/platform/test_drill_resilience.py`, which widens the window to 6 seconds: D1 by T227,
D3a by T223, D3b by T225, R9 by T226. D2 is retired for step activities (T224), but its
model-request half remains a recorded limit there until the owner rules on O2a. This suite
keeps its own pin: GAP_S = 1 is still the floor a red row is a regression against.

The trigger is the driver's own line, approved gate 'plan': the plan gate has just been answered,
so a kill timed by that line lands at the start of the code stage. Every demo run has one failed
attempt, cleanup_run_worktrees, because the demo's worker never registers it (T113). The
reference holds exactly one of it: any other count is a difference.

The graph store is the one local-disk store a run writes, under /tmp/sdlc/graph_store/. It is
exempt by name because its durable home is still an owner's item, to land before kroker-server
does. The exemption is not a claim that the prod profile keeps no file on local disk.
"""

from __future__ import annotations

import inspect
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import drill_kit
import pytest
import yaml
from drill_kit import (
    COMPOSE,
    DEMO,
    EGRESS_IMAGE,
    LOCAL_STORE_VARS,
    REPO,
    SERVICES,
    STORE_SWITCHES,
    TAG,
    Install,
    base_env,
    bounded,
    build_egress,
    compare,
    demo_kept,
    docker,
    is_sqlite,
    kill_and_restart,
    layer_files,
    layer_paths,
    make_install,
    mounts,
    read_history,
    remove_container,
    run_writes,
    start_demo,
    state_of,
    switches,
    volume_files,
    wait_healthy,
    wait_until,
)

TRIGGER = "approved gate 'plan'"
GAP_S = 1
KNOWN_FAILED = frozenset({"cleanup_run_worktrees"})
GRAPH_STORE_ROOT = "/tmp/sdlc/graph_store/"
IMAGE = "ghcr.io/kit-kroker/kroker-worker"  # T117's image name
DOCKER_ROW = pytest.mark.skipif(shutil.which("docker") is None, reason="needs docker")


# the fixtures of section 8: one stack per module, torn down always, with T108's guard


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("t118")


@pytest.fixture(scope="module")
def image(root: Path) -> str:
    """The kroker image of this tree, built once; no Docker row runs without it."""
    tag = f"{IMAGE}:{TAG}"
    done = bounded(["docker", "build", "-q", "--target", "runtime", "-t", tag, str(REPO)], 3600)
    if done.returncode != 0:
        pytest.skip(f"cannot build {tag}: {done.stderr[-400:]}")
    # 027 T208: install.sh --no-pull needs the egress proxy's image on the host too (it is built
    # from this tree and no registry has it)
    if build_egress(TAG) is None:
        pytest.skip(f"cannot build {EGRESS_IMAGE}:{TAG}")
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
    docker("image", "rm", "-f", f"{EGRESS_IMAGE}:{TAG}", timeout=120)


@pytest.fixture(scope="module")
def stack(root: Path, image: str, leaked_volumes: None) -> Iterator[Install]:
    """Brought up once per module by the documented command (R8), torn down always."""
    inst = make_install(root, "stack")
    env = base_env(
        KROKER_ENV_FILE=str(inst.env),
        KROKER_COMPOSE_FILE=str(COMPOSE),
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
    """One uninterrupted run, kept for the drill. d02 asserts the shape; here only that it ended."""
    demo = start_demo(stack)
    if not demo.wait_for("started ", 120):
        pytest.fail(
            f"the reference run's start line never came; its last lines:\n{demo.lines[-8:]}"
        )
    code = demo.wait(240)
    assert code == 0 and demo.run_id is not None, f"the reference run: {code}, {demo.lines[-8:]}"
    return {
        "exit_code": code,
        "lines": list(demo.lines),
        "history": read_history(stack, demo.run_id),
    }


# --- the rows: h01-h12 (the pins pass once what they pin is written right; the rest need the kit)


def _body(text: str, name: str) -> str:
    """The source of one top-level def, from its line to the next top-level line."""
    match = re.search(rf"(?ms)^def {name}\b.*?(?=^\S|\Z)", text)
    return match.group(0) if match else ""


def _view(
    wid: str,
    parent: str | None,
    close: str,
    order: list[str],
    scheduled: int,
    failed: tuple[dict[str, str], ...] = (),
) -> dict[str, Any]:
    counts = {
        "scheduled": scheduled,
        "started": scheduled,
        "completed": len(order),
        "failed": len(failed),
        "timed_out": 0,
        "canceled": 0,
    }
    return {
        "id": wid,
        "parent": parent,
        "close": close,
        "counts": counts,
        "order": list(order),
        "failed": list(failed),
    }


def _history(*views: dict[str, Any]) -> dict[str, Any]:
    return {"run_id": "wf-1", "workflows": list(views)}


ORDER = ["get_task_diff", "run_lint", "notify"]
CHILD_ORDER = ["deploy_current_version", "deploy_apply", "smoke_check"]
CLEANUP = {"type": "cleanup_run_worktrees", "kind": "FAILED", "message": "no worker"}


def _reference(failed: tuple[dict[str, str], ...] = ()) -> dict[str, Any]:
    run = _view("wf-1", None, "COMPLETED", ORDER, 3, failed)
    child = _view("wf-1-deploy-1", "wf-1", "COMPLETED", CHILD_ORDER, 3)
    return _history(run, child)


def test_h01_services_are_the_eight_with_a_healthcheck_in_compose_order():
    spec = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
    healthy = tuple(name for name, svc in spec.items() if "healthcheck" in svc)
    assert SERVICES == healthy and len(SERVICES) == 8, healthy


def test_h02_demo_arguments_are_python_u_m_and_the_parser_takes_timeout():
    from sdlc.demo.__main__ import build_parser

    at = DEMO.index("python")
    assert DEMO[at : at + 4] == ("python", "-u", "-m", "sdlc.demo"), DEMO
    assert DEMO[at + 4] == "--timeout" and DEMO[at + 5].isdigit(), DEMO
    build_parser().parse_args(["--timeout", DEMO[at + 5]])


def test_h03_trigger_is_built_from_the_two_fragments_the_product_prints():
    source = (REPO / "src/sdlc/channels/transport.py").read_text(encoding="utf-8")
    assert TRIGGER == "approved gate 'plan'"
    assert 'GateOutcome.APPROVE: "approved"' in source
    assert "gate '{pending.gate}' (round " in source


def test_h04_a_history_compares_equal_to_itself():
    assert compare(_reference(), _reference()) == []


def test_h05_missing_doubled_extra_child_and_scheduled_are_each_named():
    ref = _reference()
    run, child = ref["workflows"]
    missing = _history(_view("wf-1", None, "COMPLETED", ["run_lint", "notify"], 3), child)
    assert "missing: get_task_diff" in compare(ref, missing)
    doubled = _history(_view("wf-1", None, "COMPLETED", [*ORDER, "notify"], 3), child)
    assert "doubled: notify" in compare(ref, doubled)
    extra = _history(_view("wf-1", None, "COMPLETED", [*ORDER, "run_tests"], 3), child)
    assert "extra: run_tests" in compare(ref, extra)
    assert any("deploy" in m for m in compare(ref, _history(run)))
    scheduled = _history(_view("wf-1", None, "COMPLETED", ORDER, 4), child)
    assert "scheduled 4, the reference 3" in compare(ref, scheduled)


def test_h06_extra_failures_a_second_cleanup_and_a_terminated_run_are_named():
    failed = {"type": "get_task_diff", "kind": "FAILED", "message": "boom"}
    child = _reference()["workflows"][1]
    extra = _history(_view("wf-1", None, "COMPLETED", ORDER, 3, (failed,)), child)
    assert "failed attempts beyond the reference: get_task_diff x1" in compare(_reference(), extra)
    ref = _reference((CLEANUP,))
    twice = _history(
        _view("wf-1", None, "COMPLETED", ORDER, 3, (CLEANUP, CLEANUP)), ref["workflows"][1]
    )
    assert any("cleanup_run_worktrees" in m for m in compare(ref, twice))
    closed = _history(_view("wf-1", None, "TERMINATED", ORDER, 3), ref["workflows"][1])
    assert "the run ended TERMINATED" in compare(ref, closed)


def test_h07_is_sqlite_by_header_or_by_name_and_the_header_wins():
    header, other = b"SQLite format 3", b"plain text here"
    assert is_sqlite("/data/any", header)
    assert is_sqlite("runs/x.db", other)
    assert is_sqlite("runs/x.sqlite3-wal", other)
    assert is_sqlite("app/x.pyc", header)
    assert is_sqlite("runs/board.sqlite3", other)
    assert not is_sqlite("notes/readme.txt", other)


def test_h08_run_writes_keeps_only_real_writes():
    entries = [
        ("A", "/app/pkg/__pycache__"),
        ("A", "/app/pkg/__pycache__/m.cpython-313.pyc"),
        ("A", "/app/pkg/mod.pyc"),
        ("A", "/data/mounted"),
        ("A", "/data/mounted/f"),
        ("C", "/etc/hosts"),
        ("A", f"{GRAPH_STORE_ROOT}r1/graph.json"),
        ("A", "/tmp/x"),
    ]
    writes = run_writes(entries, ["/data/mounted"])
    assert "/tmp/x" in writes and f"{GRAPH_STORE_ROOT}r1/graph.json" in writes
    for not_a_write in (
        "/app/pkg/__pycache__",
        "/app/pkg/__pycache__/m.cpython-313.pyc",
        "/app/pkg/mod.pyc",
        "/data/mounted",
        "/etc/hosts",
    ):
        assert not_a_write not in writes, not_a_write


def test_h09_the_kill_has_one_door_inside_kill_and_restart():
    text = Path(drill_kit.__file__).read_text(encoding="utf-8")
    here = Path(__file__).read_text(encoding="utf-8")
    needle = 'docker("' + "kill" + '"'
    assert text.count(needle) == 1, text.count(needle)
    body = _body(text, "kill_and_restart")
    assert needle in body and "container_id(" in body, body
    for service in SERVICES:
        assert f"kroker-{service}-1" not in text, service
        assert f"kroker-{service}-1" not in here, service


def test_h10_the_subprocess_has_two_doors_and_no_more():
    text = Path(drill_kit.__file__).read_text(encoding="utf-8")
    here = Path(__file__).read_text(encoding="utf-8")
    run_needle = "subprocess" + ".run("
    popen_needle = "subprocess" + ".Popen("
    assert text.count(run_needle) == 1 and run_needle in _body(text, "bounded")
    assert text.count(popen_needle) == 1 and popen_needle in _body(text, "popen")
    assert run_needle not in here and popen_needle not in here
    default = inspect.signature(bounded).parameters["timeout"].default
    assert default is inspect.Parameter.empty


def test_h11_known_failed_is_the_demo_gap_the_production_worker_registers():
    name = "cleanup_run_worktrees"
    assert KNOWN_FAILED == frozenset({name})
    demo = [p for p in (REPO / "src/sdlc/demo").rglob("*.py") if name in p.read_text("utf-8")]
    assert demo == []
    assert name in (REPO / "src/sdlc/worker.py").read_text(encoding="utf-8")


def test_h12_the_docstring_states_the_window_the_findings_and_the_exemption():
    doc = __doc__ or ""
    for phrase in (
        "AS-PLT-01",
        "AS-PLT-06",
        "T118",
        "T113",
        "cleanup_run_worktrees",
        TRIGGER,
        f"{GAP_S} second",
        "recorded",
        "not fixed",
        "margin",
        "slower host",
        "graph store",
        # T230: what became of the findings this suite recorded
        "tests/platform/test_drill_resilience.py",
        "retired",
        "D1",
        "D3",
        "R9",
        "O2a",
        "model-request",
    ):
        assert phrase in doc, phrase


# d01-d12: the Docker rows, each on the shared stack of the fixtures


@pytest.mark.docker
@DOCKER_ROW
@pytest.mark.parametrize("service", SERVICES, ids=SERVICES)
def test_d03_a_service_killed_in_the_code_stage_ends_the_run_as_an_uninterrupted_one(
    service: str, stack: Install, reference: dict[str, Any]
) -> None:
    demo = start_demo(stack)
    wait_until(lambda: demo.run_id, "the run's start line", 90)
    assert demo.wait_for(TRIGGER, 90), f"{service}: the trigger never came; nothing was killed"
    assert not demo.ended(), f"{service}: the run had ended before the kill"
    restart = kill_and_restart(stack, service, GAP_S)
    moment = f"{service}: killed at {TRIGGER!r} (restart {restart})"
    code = demo.wait(180)
    assert code == 0, f"{moment}: the demo exited {code}"
    assert any(line.startswith("outcome: deployed:") for line in demo.lines), moment
    wait_healthy(stack, service)
    assert demo.run_id is not None, moment
    diffs = compare(reference["history"], read_history(stack, demo.run_id))
    assert diffs == [], f"{moment}: {diffs}"
    assert restart["kill_rc"] == 0 and restart["start_rc"] == 0, moment
    assert restart["started_after"] > restart["started_before"], moment


@pytest.mark.docker
@DOCKER_ROW
def test_d02_the_reference_run_has_the_shape_the_drill_compares_against(
    reference: dict[str, Any],
) -> None:
    assert reference["exit_code"] == 0, reference["exit_code"]
    assert any(line.startswith("outcome: deployed:") for line in reference["lines"])
    history = reference["history"]
    assert len(history["workflows"]) == 2, [v["id"] for v in history["workflows"]]
    run, child = history["workflows"]
    assert run["close"] == "COMPLETED", run["close"]
    for view in history["workflows"]:
        assert view["counts"]["scheduled"] == view["counts"]["started"], view["id"]
    failed = {attempt["type"] for view in history["workflows"] for attempt in view["failed"]}
    assert failed == KNOWN_FAILED, failed
    assert child["close"] == "COMPLETED" and child["parent"] == run["id"], child
    assert child["order"] == CHILD_ORDER, child["order"]
    assert compare(history, history) == []


@pytest.mark.docker
@DOCKER_ROW
def test_d01_the_stack_has_eight_healthy_services_and_fifteen_containers(stack: Install) -> None:
    for service in SERVICES:
        assert state_of(stack, service) == ("running", "healthy"), service
    labelled = docker(
        "ps", "-aq", "--filter", f"label=com.docker.compose.project={stack.project}"
    ).stdout.split()
    assert len(labelled) == 15, len(labelled)


@pytest.mark.docker
@DOCKER_ROW
def test_d12_the_writable_layers_hold_no_sqlite_and_the_run_writes_only_the_graph_store(
    stack: Install,
) -> None:
    kept = demo_kept(stack)
    try:
        kept_layer = layer_files(kept)
        for path, head in kept_layer:
            assert not is_sqlite(path, head), f"the demo: {path} is SQLite"
        for service, cid in stack.containers().items():
            for path, head in layer_files(cid):
                assert not is_sqlite(path, head), f"{service}: {path} is SQLite"
        destinations = docker(
            "inspect", "-f", "{{range .Mounts}}{{.Destination}} {{end}}", kept
        ).stdout.split()
        writes = run_writes(layer_paths(kept), destinations)
        # The root's two parent directories are the store's path on local disk, not a store:
        # they are excused by name, and nothing else outside the root is.
        on_its_path = ("/tmp/sdlc", "/tmp/sdlc/graph_store")
        outside = [p for p in writes if not p.startswith(GRAPH_STORE_ROOT) and p not in on_its_path]
        assert not outside, f"writes outside the graph store: {outside}"
        kept_paths = {path for path, _ in kept_layer}
        assert not kept_paths.intersection(on_its_path), "a parent directory of the store is a file"
        files = sorted(p for p in writes if p in kept_paths)
        assert len(files) == 4, f"the files the run wrote: {files}"
    finally:
        remove_container(kept)


@pytest.mark.docker
@DOCKER_ROW
def test_d11_no_volume_file_of_the_stack_is_sqlite(stack: Install) -> None:
    seen = volume_files(stack)
    assert len(seen) >= 1000, f"only {len(seen)} files were seen"
    for volume, path, head in seen:
        assert not is_sqlite(path, head), f"volume {volume}: {path} is SQLite"


@pytest.mark.docker
@DOCKER_ROW
def test_d10_mounts_and_switches_are_the_prod_profile_with_no_local_store(stack: Install) -> None:
    deploy = str(stack.dir / "deploy") + "/"
    for service, entries in mounts(stack).items():
        for kind, source, destination, rw in entries:
            if kind == "bind":
                assert not rw, f"{service}: bind mount {destination} is writable"
                assert source.startswith(deploy), f"{service}: {source} is outside deploy/"
            else:
                assert kind == "volume", f"{service}: {kind} mount at {destination}"
    for service in ("worker-core", "worker-harness"):
        found = switches(stack, service)
        for name, value in STORE_SWITCHES.items():
            assert found.get(name) == value, f"{service}: {name}"
        assert found.get("KROKER_PROFILE") == "prod", f"{service}: KROKER_PROFILE"
    for service in SERVICES:
        local = [name for name in LOCAL_STORE_VARS if name in switches(stack, service)]
        assert not local, f"{service}: {local}"


# c01-c05: the fast rows (no Docker); c05 is the pin that passes today ---------------------


def test_c01_compare_names_a_failed_child_a_timed_out_attempt_and_a_repeated_child():
    ref = _reference()
    run, child = ref["workflows"]
    failed_child = _history(run, _view("wf-1-deploy-1", "wf-1", "FAILED", CHILD_ORDER, 3))
    assert any("-deploy-1" in m for m in compare(ref, failed_child))
    timed = {"type": "run_lint", "kind": "TIMED_OUT", "message": "late"}
    timed_out = _history(_view("wf-1", None, "COMPLETED", ORDER, 3, (timed,)), child)
    assert "failed attempts beyond the reference: run_lint x1" in compare(ref, timed_out)
    repeated = _history(run, child, child)
    assert compare(ref, repeated), "a repeated child id was not reported"


def test_c02_compare_reads_an_unknown_step_and_missing_counts_without_raising():
    ref = _reference()
    run, child = ref["workflows"]
    unknown = _history(_view("wf-1", None, "COMPLETED", [*ORDER, "?"], 3), child)
    assert "extra: ?" in compare(ref, unknown)
    bare = {"id": "wf-1", "parent": None, "close": "COMPLETED", "order": list(ORDER), "failed": []}
    assert "scheduled 0, the reference 3" in compare(ref, _history(bare, child))


def test_c03_run_writes_matches_the_root_with_its_slash_and_keeps_bytecode_and_c_out():
    entries = [
        ("A", "/tmp/sdlc/graph_store_evil/x"),
        ("A", "app/x.pyc"),
        ("A", "/app/pkg/__pycache__/y"),
        ("C", "/tmp/sdlc/graph_store/changed"),
        ("A", "/data/mounted/f"),
    ]
    writes = run_writes(entries, ["/data/mounted"])
    assert "/tmp/sdlc/graph_store_evil/x" in writes
    for not_a_write in ("app/x.pyc", "/app/pkg/__pycache__/y", "/data/mounted/f"):
        assert not_a_write not in writes, not_a_write
    assert "/tmp/sdlc/graph_store/changed" not in writes


def test_c04_is_sqlite_is_case_sensitive_on_names_and_matches_a_header_prefix():
    assert not is_sqlite("runs/X.DB", b"plain text here")
    assert is_sqlite("runs/x.db-shm", b"plain text here")
    assert is_sqlite("/data/any", b"SQLite format 3\x00 and more bytes")


def test_c05_the_pin_gap_is_one_second():
    assert GAP_S == 1
