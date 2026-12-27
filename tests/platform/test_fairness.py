"""027 T204 (RED first): fairness across projects and internal priority (FR-PLT-032).

One start helper stamps every workflow start — client, child, schedule — with a
Temporal ``Priority``: the fairness key is the project id, ``priority_key`` puts
system work ahead of agent work. Neither value appears in any contract (the
traceability check is an inspect). The pinned server runs FIFO until the three
``matching.*`` flags are on (``deploy/temporal/dynamicconfig.yaml``); the docker
rows prove the pinned server takes the file and actually interleaves two
projects under the flags (ADR-9 amendment: per-partition, approximate at low
volume). ``tests/platform/test_temporal_setup.py`` flips its h01 row here too.
"""

from __future__ import annotations

import asyncio
import secrets
import shutil
import socket
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from temporalio.client import Client
from temporalio.common import Priority
from temporalio.worker import Worker

from sdlc.graph.store import GraphStore
from tests.platform.fairness_probe import ORDER as _ORDER
from tests.platform.fairness_probe import FairProbe as _FairProbe
from tests.platform.fairness_probe import probe as _probe

ROOT = Path(__file__).resolve().parents[2]
DYNAMIC_CONFIG = ROOT / "deploy" / "temporal" / "dynamicconfig.yaml"
SERVER_IMAGE = "temporalio/server:1.32.3"
DEV_IMAGE = (
    "temporalio/temporal@sha256:003508da05989e7cf0d583cfce521c4bb2732e733574e3040db8f1284783baa2"
)
FLAGS = ("matching.useNewMatcher", "matching.enableFairness", "matching.enableMigration")


def need(*paths: Path) -> None:
    missing = [p for p in paths if not p.is_file()]
    if missing:
        pytest.skip(f"not found: {', '.join(str(m) for m in missing)}")


def docker(*argv: str, timeout: float = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *argv], capture_output=True, text=True, timeout=timeout)


def docker_test(fn: Callable[..., Any]) -> Callable[..., Any]:
    skip = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")
    return pytest.mark.docker(skip(fn))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


# ------------------------------------------------------- the key and the classes


def test_the_fairness_key_is_the_project_id_folded_to_what_the_server_takes() -> None:
    # The server takes up to 64 bytes; the key is folded, not refused: a long
    # project id still partitions, a blank one is no key at all.
    from sdlc.fairness import fairness_key

    assert fairness_key("Feature X") == "feature-x"
    assert fairness_key("  Acme.Corp/Widgets ") == "acme.corp/widgets"
    long = "проект-" * 40  # multibyte: the cut lands inside a character, not in it
    cut = fairness_key(long)
    assert cut is not None and len(cut.encode()) <= 64 and cut.encode().decode() == cut
    assert fairness_key("   ") is None and fairness_key(None) is None


def test_system_work_runs_ahead_of_agent_work() -> None:
    # The server sorts by priority_key, smaller first, its own default 3: system
    # work takes 1, agent work stays at the default, so an unstamped start
    # behaves exactly as before (an agent start).
    from sdlc.fairness import workflow_priority
    from sdlc.workflows.assessment import AssessmentWorkflow
    from sdlc.workflows.crew import CrewTaskWorkflow
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.maintenance import MaintenanceKickWorkflow, MaintenanceWorkflow
    from sdlc.workflows.reflect import ReflectWorkflow
    from sdlc.workflows.tidyup import TidyUpWorkflow
    from sdlc.workflows.triage import TriageWorkflow

    for system in (
        TriageWorkflow,
        TidyUpWorkflow,
        AssessmentWorkflow,
        MaintenanceWorkflow,
        MaintenanceKickWorkflow,
        ReflectWorkflow,
        "MaintenanceWorkflow",  # schedules start by name
    ):
        assert workflow_priority(system).priority_key == 1, system

    for agent in (GraphWorkflow, CrewTaskWorkflow, DeploymentWorkflow):
        assert workflow_priority(agent).priority_key == 3, agent


def test_the_priority_carries_the_projects_key() -> None:
    from sdlc.fairness import workflow_priority
    from sdlc.workflows.graph import GraphWorkflow

    stamped = workflow_priority(GraphWorkflow, project_key="Feature X")
    assert stamped == Priority(priority_key=3, fairness_key="feature-x", fairness_weight=1.0)
    system = workflow_priority("ReflectWorkflow", project_key=None)
    assert system.priority_key == 1 and system.fairness_key is None
    assert system.fairness_weight is None  # no key, no weight: the server's default


def test_a_repo_starts_under_its_own_name_when_no_project_is_named() -> None:
    # The CLI convention since assessment: a repo without --project is its own
    # project (os.path.basename). The helper owns the derivation now.
    from sdlc.fairness import project_key_of_repo

    assert project_key_of_repo("/home/x/work/Kroker") == "kroker"
    assert project_key_of_repo("/home/x/work/Kroker/") == "kroker"


# --------------------------------------------------------------------------- the one start helper


class _Client:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def start_workflow(self, wf: Any, arg: Any, **kw: Any) -> str:
        self.calls.append({"wf": wf, "arg": arg, **kw})
        return f"handle:{kw.get('id')}"


@pytest.mark.asyncio
async def test_the_start_helper_is_one_and_stamps_every_client_start() -> None:
    from sdlc.fairness import start_run
    from sdlc.workflows.graph import GraphWorkflow

    client = _Client()
    handle = await start_run(
        client, GraphWorkflow.run, {"idea": 1}, id="r1", task_queue="q", project_key="Acme"
    )
    assert handle == "handle:r1"
    [call] = client.calls
    assert call["priority"].priority_key == 3 and call["priority"].fairness_key == "acme"

    system = _Client()
    await start_run(
        system,
        "MaintenanceWorkflow",
        {"project": "acme"},
        id="m1",
        task_queue="q",
        project_key="acme",
    )
    [call] = system.calls
    assert call["priority"].priority_key == 1 and call["priority"].fairness_key == "acme"

    bare = _Client()
    await start_run(bare, GraphWorkflow.run, {}, id="r2", task_queue="q")  # no project known
    [call] = bare.calls
    assert call["priority"].priority_key == 3 and call["priority"].fairness_key is None


def test_no_client_start_site_is_left_outside_the_helper() -> None:
    # The scattered client starts (three in the CLI, the benchmark, maintenance)
    # go through the helper; only the helper itself and the graph start (which
    # stamps through the same fairness module) keep a direct call.
    offenders: dict[str, int] = {}
    for path in (ROOT / "src" / "sdlc").rglob("*.py"):
        calls = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if "client.start_workflow(" in line and not line.lstrip().startswith("#")
        ]
        if calls:
            offenders[str(path.relative_to(ROOT))] = len(calls)
    assert offenders == {
        "src/sdlc/fairness.py": 1,
        "src/sdlc/graph/start.py": 1,
    }, offenders


def test_the_scattered_client_starts_stamp_their_kind_and_project() -> None:
    # Words at the five former direct sites: the CLI's triage/tidyup/assessment,
    # the benchmark and maintenance CLIs route through the helper and hand the
    # project they know.
    sites = {
        "src/sdlc/cli.py": ("TriageWorkflow", "TidyUpWorkflow", "AssessmentWorkflow"),
        "src/sdlc/benchmarks/cli.py": ("BenchmarkWorkflow",),
        "src/sdlc/maintenance/cli.py": ("MaintenanceWorkflow",),
    }
    for rel, workflows in sites.items():
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "fairness" in text, rel
        for wf in workflows:
            assert wf in text, (rel, wf)
    cli = (ROOT / "src/sdlc/cli.py").read_text(encoding="utf-8")
    assert cli.count("project_key=project_key_of_repo(repo)") == 2  # triage and tidy-up
    assert (
        cli.count("project_key=project_key") == 4
    )  # the input field, its two uses and the helper kwarg
    assert "project_key=cfg.project" in (ROOT / "src/sdlc/maintenance/cli.py").read_text(
        encoding="utf-8"
    )
    assert "project_key=None" in (ROOT / "src/sdlc/benchmarks/cli.py").read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_the_graph_start_stamps_agent_priority_from_the_config(tmp_path: Path) -> None:
    # The one client helper for GraphWorkflow runs (E-75) stamps the run's own
    # priority: agent work, keyed by the config's project_key.
    from sdlc.graph import from_yaml
    from sdlc.graph.start import start_graph_run
    from sdlc.workflows.graph import GraphWorkflow

    fixture = ROOT / "tests" / "graph" / "fixtures" / "pre_code.graph.yaml"

    class _Cfg:
        project_key = "Feature X"

    class _Input:
        graph = from_yaml(fixture.read_text(encoding="utf-8"))
        roles: dict[str, Any] = {}
        cfg = _Cfg()

    client = _Client()
    handle = await start_graph_run(
        client,
        GraphWorkflow.run,
        _Input(),
        id="r1",
        task_queue="q",
        store=GraphStore(tmp_path),
    )
    assert handle == "handle:r1"
    [call] = client.calls
    assert call["priority"].priority_key == 3 and call["priority"].fairness_key == "feature-x"


# ------------------------------------------------- the children and the schedules

CHILD_SITES = {
    "src/sdlc/workflows/pipeline_child.py": 2,  # tidy-up and benchmark children; the repair child
    "src/sdlc/workflows/tidyup.py": 1,  # the triage child of a tidy-up
    "src/sdlc/workflows/assessment.py": 1,
    "src/sdlc/workflows/maintenance.py": 1,
    "src/sdlc/workflows/maintenance_execute.py": 2,  # verify and base triage
    "src/sdlc/stages/code/step.py": 1,  # the crew of a code task
    "src/sdlc/stages/deploy/step.py": 1,  # the deployment
}


def test_every_child_start_carries_the_priority() -> None:
    # A child inherits its stamp the same way a client start gets one: through
    # the fairness module, at every one of the nine child sites.
    for rel, calls in CHILD_SITES.items():
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert text.count("_child_workflow(") == calls, (rel, calls)
        stamped = text.count("priority=workflow_priority(")
        assert stamped == calls, (rel, f"{stamped} of {calls} child starts stamped")


@pytest.mark.asyncio
async def test_schedules_start_system_work_ahead() -> None:
    # A schedule starts by workflow NAME; the kick carries its project, the
    # nightly reflect has none — both system.
    from sdlc.schedules.apply import to_temporal
    from sdlc.schedules.models import (
        MaintenanceKickAction,
        ReflectAction,
        ScheduleAsset,
        ScheduleSpecAsset,
    )

    kick = ScheduleAsset(
        id="nightly",
        spec=ScheduleSpecAsset(cron="0 3 * * *", time_zone_name="UTC"),
        action=MaintenanceKickAction(project="acme"),
    )
    schedule = to_temporal(kick)
    assert schedule.action.priority.priority_key == 1
    assert schedule.action.priority.fairness_key == "acme"

    reflect = ScheduleAsset(
        id="reflect",
        spec=ScheduleSpecAsset(cron="0 4 * * *", time_zone_name="UTC"),
        action=ReflectAction(banks=["project:acme"]),  # the nightly has no project of its own
    )
    schedule = to_temporal(reflect)
    assert schedule.action.priority.priority_key == 1
    assert schedule.action.priority.fairness_key is None


def test_no_fairness_or_priority_field_in_any_contract() -> None:
    # FR-PLT-032 / traceability: neither the fairness key nor priority is part
    # of any contract. The contracts are the API schemas; a word in a comment
    # is fine, a field is not.
    import ast

    offenders: list[str] = []
    for path in list((ROOT / "src" / "sdlc" / "contracts").glob("*.py")) + list(
        (ROOT / "src" / "kroker_api").rglob("*.py")
    ):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                name = node.target.id
            elif isinstance(node, ast.Assign):
                names = [t.id for t in node.targets if isinstance(t, ast.Name)]
                name = names[0] if names else ""
            else:
                continue
            if "fairness" in name.lower() or "priority" in name.lower():
                offenders.append(f"{path.relative_to(ROOT)}:{name}")
    assert offenders == [], offenders


# --------------------------------------------------------- the pinned server takes it


@docker_test
def test_dh_the_pinned_server_takes_the_three_flags() -> None:
    need(DYNAMIC_CONFIG)
    text = DYNAMIC_CONFIG.read_text(encoding="utf-8")
    for flag in FLAGS:
        assert f"{flag}:" in text, flag
    mount = f"{DYNAMIC_CONFIG}:/etc/temporal/config/dynamicconfig.yaml:ro"
    check = docker(
        "run",
        "--rm",
        "--network",
        "none",
        "--entrypoint",
        "temporal-server",
        "-v",
        mount,
        SERVER_IMAGE,
        "validate-dynamic-config",
        "/etc/temporal/config/dynamicconfig.yaml",
    )
    assert check.returncode == 0, check.stderr


# The probe itself lives in tests/platform/fairness_probe.py: the sandbox
# re-imports a workflow's defining module, and this test module reads the file
# system as it loads. See that module's docstring.


async def _measure_two_projects() -> list[str]:
    port = free_port()
    name = f"t204-fair-{secrets.token_hex(3)}"
    cid = docker(
        "run",
        "-d",
        "--rm",
        "--name",
        name,
        "-p",
        f"127.0.0.1:{port}:7233",
        "--entrypoint",
        "temporal",
        DEV_IMAGE,
        "server",
        "start-dev",
        "--ip=0.0.0.0",
        *sum((["--dynamic-config-value", f"{flag}=true"] for flag in FLAGS), []),
    )
    assert cid.returncode == 0, cid.stderr
    client: Client | None = None
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        try:
            client = await Client.connect(f"localhost:{port}")
            break
        except Exception:
            await asyncio.sleep(1)
    assert client is not None, "the dev server did not come up"
    queue = f"t204-fair-{secrets.token_hex(3)}"
    try:
        async with Worker(
            client, task_queue=queue, activities=[_probe], workflows=[_FairProbe]
        ) as worker:
            task = asyncio.create_task(worker.run())
            from sdlc.fairness import start_run

            handles = await asyncio.gather(
                *(
                    start_run(
                        client,
                        _FairProbe.run,
                        project,
                        id=f"{queue}-{project}-{i}",
                        task_queue=queue,
                        project_key=project,
                    )
                    for project in ("a", "b")
                    for i in range(10)
                )
            )
            await asyncio.gather(*(h.result() for h in handles))
            task.cancel()
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, text=True)
    return list(_ORDER)


@docker_test
def test_dh_two_projects_share_one_queue_under_the_flags() -> None:
    # The measurement behind ADR-9's adoption, kept in the tree: ten tasks of
    # project a, then ten of project b, one worker slot, the three flags on.
    # FIFO would run all of a first; fairness gives b its share from the front.
    need(DYNAMIC_CONFIG)
    del _ORDER[:]
    order = asyncio.run(_measure_two_projects())
    print(f"\ndispatch order: {''.join(order)}")
    assert sorted(order) == ["a"] * 10 + ["b"] * 10, order
    first_b = order.index("b")
    assert first_b < 8, order  # FIFO puts b's first dispatch at 10; fairness, from the front
