"""027 T217 (stage BE-4): two sandbox hosts on one prod stack; a run survives losing one.

The contract is .workspace/tmp/be4/t217/contract.md (FR-PLT-033; AS-PLT-02, AS-PLT-03). The second
host is the overlay docker-compose.hosts.yml, used as ``-f docker-compose.prod.yml -f
docker-compose.hosts.yml``: one service, ``worker-harness-2``, the prod ``worker-harness`` with its
own cap and its own volumes at the four paths a clone, a worktree and a harness session live at.
The PKI volume stays shared. Nothing else changes.

Every row is RED until the overlay exists. The static rows read ``docker compose config`` and start
nothing. The live rows share one module-scoped stack (torn down always, with ``down -v``); its
fixture stops at the missing overlay before it builds an image or starts a container.

The live proof, when the overlay exists: a bare origin at /srv/origin, reached by both hosts; each
host has its own base clone at /srv/repos/kroker; five probe workflows run on a private queue and
schedule the real git activities on ``kroker-sandbox``; both hosts take work; ``worker-harness`` is
killed while the runs are mid-way, and all five still complete on ``worker-harness-2``. The probes
commit nothing (no harness is run, so no model is called): the merges are empty, and what is proven
is where the activities run and that the runs finish.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from compose_kit import needs_docker
from drill_kit import (
    REPO,
    DemoRun,
    base_env,
    bounded,
    build_egress,
    container_id,
    docker,
    env_file,
    free_port,
    state_of,
    wait_healthy,
)

pytestmark = [pytest.mark.docker, needs_docker]

PROD = REPO / "docker-compose.prod.yml"
OVERLAY = REPO / "docker-compose.hosts.yml"
ORIGIN_OVERLAY = Path(__file__).resolve().parent / "two_hosts_origin.compose.yml"
DOC = REPO / "docs" / "operations" / "worker-pools.md"
SECOND = "worker-harness-2"
FIRST = "worker-harness"
SPLIT_PATHS = (
    "/srv/repos",
    "/tmp/sdlc/worktrees",
    "/root/.claude",
    "/root/.local/share/opencode/storage",
)
TAG = f"kroker-test-t217-{os.getpid()}"
ORIGIN = "/srv/origin/kroker.git"
REPO_PATH = "/srv/repos/kroker"
ROUNDS = 2
RUNS = [f"t217-{os.getpid()}-r{i}" for i in range(5)]
ACTIVITIES = {
    "setup_integration_branch",
    "create_worktree",
    "get_task_diff",
    "merge_into_integration",
}


def _missing() -> str:
    return f"{OVERLAY.name} is missing: the second sandbox host is not defined yet (027 T217)"


# ------------------------------------------------------------------------------ static rows


def _config(*files: Path, env: dict[str, str] | None = None) -> dict[str, Any]:
    """docker compose config --format json for these files, with no ambient KROKER_ variables and
    an empty env file: nothing is started, nothing is pulled."""
    drop = ("KROKER_", "SDLC_", "POSTGRES", "TEMPORAL_", "RUSTFS_", "HINDSIGHT_", "AWS_", "SQL_")
    base = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    with tempfile.TemporaryDirectory() as scratch:
        empty = Path(scratch) / "empty.env"
        empty.write_text("", encoding="utf-8")
        cmd = ["docker", "compose", "-p", f"{TAG}-config", "--project-directory", str(REPO),
               "--env-file", str(empty), *[arg for f in files for arg in ("-f", str(f))],
               "config", "--format", "json"]  # fmt: skip
        done = subprocess.run(
            cmd,
            cwd=REPO,
            env={**base, **(env or {})},
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    assert done.returncode == 0, done.stderr[-1200:]
    return json.loads(done.stdout)


def _env_of(service: dict[str, Any]) -> dict[str, str]:
    raw = service.get("environment", {})
    if isinstance(raw, list):
        return dict(item.split("=", 1) for item in raw)
    return {k: "" if v is None else str(v) for k, v in raw.items()}


def _mounts(service: dict[str, Any]) -> dict[str, str]:
    """target -> named-volume source, for the volumes of one service."""
    return {
        item["target"]: item["source"]
        for item in service.get("volumes", [])
        if item.get("type") == "volume"
    }


def test_the_overlay_is_a_compose_file() -> None:
    assert OVERLAY.is_file(), _missing()
    _config(PROD, OVERLAY)


def test_the_overlay_adds_exactly_one_service_to_the_prod_stack() -> None:
    assert OVERLAY.is_file(), _missing()
    prod = _config(PROD)["services"]
    both = _config(PROD, OVERLAY)["services"]
    assert set(both) - set(prod) == {SECOND}
    assert set(prod) <= set(both)


def test_the_second_host_is_the_harness_worker_with_its_own_cap() -> None:
    assert OVERLAY.is_file(), _missing()
    services = _config(PROD, OVERLAY)["services"]
    first, second = services[FIRST], services[SECOND]
    for key in ("image", "build", "depends_on", "networks", "healthcheck", "restart", "env_file"):
        assert second.get(key) == first.get(key), f"{SECOND} differs from {FIRST} in {key}"
    env = _env_of(second)
    assert env.pop("KROKER_HARNESS_CAP") == "2", "the default cap of the second host is 2"
    first_env = _env_of(first)
    assert first_env.pop("KROKER_HARNESS_CAP") == "2", "every sandbox host caps its work"
    assert env == first_env, "the second host's environment is the first host's, identity included"


def test_the_second_hosts_cap_follows_its_own_variable() -> None:
    assert OVERLAY.is_file(), _missing()
    services = _config(PROD, OVERLAY, env={"KROKER_HARNESS_CAP_2": "5"})["services"]
    assert _env_of(services[SECOND])["KROKER_HARNESS_CAP"] == "5"


def test_the_second_host_has_its_own_volumes_and_shares_only_the_pki() -> None:
    assert OVERLAY.is_file(), _missing()
    services = _config(PROD, OVERLAY)
    first = _mounts(services["services"][FIRST])
    second = _mounts(services["services"][SECOND])
    for target in SPLIT_PATHS:
        assert target in second, f"{SECOND} mounts nothing at {target}"
        assert second[target] != first[target], f"{target} is one volume on both hosts"
    other_sources = {
        source
        for name, svc in services["services"].items()
        if name != SECOND
        for source in _mounts(svc).values()
    }
    assert not {second[target] for target in SPLIT_PATHS} & other_sources
    assert second["/pki"] == first["/pki"], "the PKI volume is shared"
    declared = set(services.get("volumes", {}))
    assert {second[target] for target in SPLIT_PATHS} <= declared


def test_no_other_service_changes_under_the_overlay() -> None:
    assert OVERLAY.is_file(), _missing()
    prod = _config(PROD)
    both = _config(PROD, OVERLAY)
    for name, service in prod["services"].items():
        assert both["services"][name] == service, f"the overlay changes {name}"
    assert set(prod.get("volumes", {})) <= set(both.get("volumes", {}))
    assert set(prod.get("networks", {})) <= set(both.get("networks", {}))


def test_the_docs_say_how_to_start_the_second_host() -> None:
    text = DOC.read_text(encoding="utf-8")
    heading = "## More than one sandbox host"
    assert heading in text, "worker-pools.md has no 'More than one sandbox host' section"
    section = text.split(heading, 1)[1].split("\n## ", 1)[0]
    assert "docker-compose.hosts.yml" in section
    assert "-f docker-compose.prod.yml -f docker-compose.hosts.yml" in section
    assert SECOND in section


# ------------------------------------------------------------------------------ live: the stack


@dataclass
class Stack:
    """The prod stack with the overlay and the test-only origin, one project of its own."""

    project: str
    env: Path

    def cmd(self, *args: str, directory: Path | None = None) -> list[str]:
        # the install directory, as drill_kit's: the services read .env.prod from it
        return ["docker", "compose", "-p", self.project,
                "--project-directory", str(directory or self.env.parent),
                "--env-file", str(self.env), "-f", str(PROD), "-f", str(OVERLAY),
                "-f", str(ORIGIN_OVERLAY), *args]  # fmt: skip

    def compose(self, *args: str, timeout: float = 900) -> subprocess.CompletedProcess[str]:
        return bounded(self.cmd(*args), timeout, env=base_env())

    def exec(
        self, service: str, script: str, timeout: float = 120
    ) -> subprocess.CompletedProcess[str]:
        return self.compose("exec", "-T", service, "sh", "-c", script, timeout=timeout)


_READER = """
import asyncio, json, os, sys
from temporalio.client import Client
from sdlc.converter import sdlc_data_converter
from sdlc.temporal_tls import tls_from_env

async def main(ids):
    client = await Client.connect("temporal:7233", data_converter=sdlc_data_converter,
                                  tls=tls_from_env())
    out = {}
    for wid in ids:
        hist = await client.get_workflow_handle(wid).fetch_history()
        names, started, completed, failed, close = {}, [], [], [], "OPEN"
        for ev in hist.events:
            which = ev.WhichOneof("attributes") or ""
            at = ev.event_time.ToDatetime().isoformat()
            if which == "activity_task_scheduled_event_attributes":
                names[ev.event_id] = ev.activity_task_scheduled_event_attributes.activity_type.name
            elif which == "activity_task_started_event_attributes":
                a = ev.activity_task_started_event_attributes
                started.append({"name": names.get(a.scheduled_event_id, "?"),
                                "identity": a.identity, "at": at})
            elif which == "activity_task_completed_event_attributes":
                a = ev.activity_task_completed_event_attributes
                completed.append({"name": names.get(a.scheduled_event_id, "?"), "at": at})
            elif which in ("activity_task_failed_event_attributes",
                           "activity_task_timed_out_event_attributes"):
                a = getattr(ev, which)
                failed.append({"name": names.get(a.scheduled_event_id, "?"), "kind": which})
            elif which.startswith("workflow_execution_"):
                close = which.removeprefix("workflow_execution_").removesuffix(
                    "_event_attributes")
        out[wid] = {"close": close, "started": started, "completed": completed,
                    "failed": failed}
    print("T217H " + json.dumps(out), flush=True)
    os._exit(0)

asyncio.run(main(sys.argv[1:]))
"""

_DRIVER = """
import asyncio, json, os
from datetime import timedelta
from temporalio import workflow
from temporalio.client import Client
from temporalio.worker import Worker, UnsandboxedWorkflowRunner
from sdlc.converter import sdlc_data_converter
from sdlc.temporal_tls import tls_from_env
from sdlc.vcs.git import DiffInput, get_task_diff
from sdlc.vcs.integration import (
    IntegrationInput,
    MergeInput,
    merge_into_integration,
    setup_integration_branch,
)
from sdlc.vcs.models import CheckoutSource
from sdlc.vcs.worktree import WorktreeInput, create_worktree

REPO = "__REPO__"
QUEUE = "__QUEUE__"
SANDBOX = "kroker-sandbox"
ROUNDS = __ROUNDS__
PAUSE_S = 4
FAST = dict(task_queue=SANDBOX, start_to_close_timeout=timedelta(minutes=5))


@workflow.defn(name="T217Probe")
class Probe:
    @workflow.run
    async def run(self, run_id: str) -> dict:
        setup = await workflow.execute_activity(
            setup_integration_branch, IntegrationInput(REPO, run_id, "main"), **FAST)
        merged = None
        for r in range(ROUNDS):
            wt = await workflow.execute_activity(
                create_worktree,
                WorktreeInput(repo_path=REPO, run_id=run_id, task_id=f"T{r}",
                              from_ref=setup.head_sha, origin_url=setup.origin_url),
                **FAST)
            await workflow.sleep(PAUSE_S)
            source = CheckoutSource(repo_path=REPO, origin_url=setup.origin_url, branch=wt.branch)
            await workflow.execute_activity(
                get_task_diff,
                DiffInput(worktree=wt.path, branch_point=wt.branch_point, source=source), **FAST)
            await workflow.sleep(PAUSE_S)
            merged = await workflow.execute_activity(
                merge_into_integration,
                MergeInput(repo_path=REPO, run_id=run_id, task_branch=wt.branch,
                           origin_url=setup.origin_url), **FAST)
            await workflow.sleep(PAUSE_S)
        return {"run_id": run_id, "head": merged.integration_head}


async def main():
    client = await Client.connect("temporal:7233", data_converter=sdlc_data_converter,
                                  tls=tls_from_env())
    runs = __RUNS__
    async with Worker(client, task_queue=QUEUE, workflows=[Probe],
                      workflow_runner=UnsandboxedWorkflowRunner()):
        for rid in runs:
            await client.start_workflow(Probe.run, rid, id=f"probe-{rid}", task_queue=QUEUE,
                                        execution_timeout=timedelta(hours=1))
        print("T217 started " + json.dumps(runs), flush=True)
        out = {}
        for rid in runs:
            try:
                handle = client.get_workflow_handle(f"probe-{rid}")
                out[rid] = {"status": "completed", "result": await handle.result()}
            except Exception as error:
                detail = f"{type(error).__name__}: {error}"
                out[rid] = {"status": "failed", "error": detail[:300]}
        print("T217 result " + json.dumps(out), flush=True)

asyncio.run(main())
os._exit(0)
"""


def _up(stack: Stack) -> None:
    # the workers, and every image their dependencies build (temporal has one of its own)
    build = stack.cmd(
        "build", "--with-dependencies", "worker-core", FIRST, SECOND, directory=REPO
    )  # the build contexts are the repository's
    built = bounded(build, 1800, env=base_env())
    assert built.returncode == 0, (built.stdout + built.stderr)[-3000:]
    assert build_egress(TAG), "the egress proxy image did not build"
    # the workers and what they depend on: the server, gateway and edge take no part here
    up = stack.compose(
        "up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "900",
        "worker-core", FIRST, SECOND, timeout=1200,
    )  # fmt: skip
    assert up.returncode == 0, (up.stdout + up.stderr)[-3000:]


def _seed(stack: Stack) -> dict[str, Any]:
    """The bare origin on the first host, then each host's own base clone at the run's repo path."""
    seed = (
        "set -e; rm -rf /srv/origin/kroker.git /tmp/seed; "
        f"git init -q --bare -b main {ORIGIN}; git init -q -b main /tmp/seed; cd /tmp/seed; "
        "echo seed > README.md; git add -A; "
        "git -c user.name=t217 -c user.email=t217@example.invalid commit -qm seed; "
        f"git push -q {ORIGIN} main"
    )
    done = stack.exec(FIRST, seed)
    assert done.returncode == 0, (done.stdout + done.stderr)[-2000:]
    for service in (FIRST, SECOND):
        clone = stack.exec(
            service, f"set -e; rm -rf {REPO_PATH}; git clone -q {ORIGIN} {REPO_PATH}"
        )
        assert clone.returncode == 0, (clone.stdout + clone.stderr)[-2000:]
    marked = stack.exec(FIRST, f"touch {REPO_PATH}/.t217-marker")
    assert marked.returncode == 0, marked.stderr
    facts: dict[str, Any] = {}
    for service in (FIRST, SECOND):
        head = stack.exec(service, f"git -C {REPO_PATH} rev-parse main").stdout.strip()
        url = stack.exec(service, f"git -C {REPO_PATH} remote get-url origin").stdout.strip()
        facts[service] = {"head": head, "origin": url}
        facts[service]["hostname"] = docker(
            "inspect", "-f", "{{.Config.Hostname}}", container_id(stack, service), timeout=60
        ).stdout.strip()
    facts["origin_head"] = stack.exec(
        FIRST, f"git --git-dir {ORIGIN} rev-parse refs/heads/main"
    ).stdout.strip()
    facts["marker_on_second"] = (
        stack.exec(SECOND, f"test -e {REPO_PATH}/.t217-marker").returncode == 0
    )
    return facts


def _start_driver(stack: Stack) -> tuple[subprocess.Popen[bytes], DemoRun]:
    script = (
        _DRIVER.replace("__REPO__", REPO_PATH)
        .replace("__QUEUE__", f"t217-probe-{os.getpid()}")
        .replace("__ROUNDS__", str(ROUNDS))
        .replace("__RUNS__", json.dumps(RUNS))
    )
    proc = subprocess.Popen(
        stack.cmd("exec", "-T", "worker-core", "python", "-u", "-"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=base_env(),
    )
    assert proc.stdin is not None
    proc.stdin.write(script.encode("utf-8"))
    proc.stdin.close()
    return proc, DemoRun(proc)


def _history(stack: Stack, ids: list[str]) -> dict[str, Any]:
    done = bounded(
        stack.cmd("exec", "-T", "worker-core", "python", "-", *ids),
        180,
        input=_READER,
        env=base_env(),
    )
    if done.returncode != 0:
        pytest.fail(f"the histories were not read (exit {done.returncode}): {done.stderr[-800:]}")
    line = next(x for x in done.stdout.splitlines() if x.startswith("T217H "))
    return json.loads(line.removeprefix("T217H "))


def _wid(run_id: str) -> str:
    return f"probe-{run_id}"


def _every_run_has_completed_an_activity(stack: Stack) -> bool:
    histories = _history(stack, [_wid(r) for r in RUNS])
    return all(histories[_wid(r)]["completed"] for r in RUNS)


def _lose_first_host(stack: Stack) -> datetime:
    """docker kill, with the restart policy turned off first: the prod services restart on any exit
    that is not a manual stop, so the host would come back without this."""
    cid = container_id(stack, FIRST)
    assert docker("update", "--restart", "no", cid, timeout=60).returncode == 0
    killed = docker("kill", cid, timeout=60)
    assert killed.returncode == 0, killed.stderr
    return datetime.now(UTC)


@pytest.fixture(scope="module")
def batch() -> Iterator[dict[str, Any]]:
    """One stack for the live rows. Fails before any build or start while the overlay is missing."""
    if not OVERLAY.is_file():
        pytest.fail(_missing())
    root = Path(tempfile.mkdtemp(prefix="t217-"))
    env = env_file(
        root,
        KROKER_IMAGE_TAG=TAG,
        KROKER_HTTP_PORT=str(free_port()),
        KROKER_HTTPS_PORT=str(free_port()),
        KROKER_SANDBOX_EGRESS_NETWORK=f"{TAG}_kroker-sandbox",
    )
    (root / "deploy").symlink_to(REPO / "deploy")
    (root / PROD.name).symlink_to(PROD)  # the overlay's `extends` resolves against this directory
    stack = Stack(TAG, env)
    proc: subprocess.Popen[bytes] | None = None
    try:
        _up(stack)
        wait_healthy(stack, FIRST)
        wait_healthy(stack, SECOND)
        facts = _seed(stack)
        proc, driver = _start_driver(stack)
        assert driver.wait_for("T217 started", 300), "the driver never started its runs"
        deadline = time.monotonic() + 600
        while not _every_run_has_completed_an_activity(stack):
            if time.monotonic() > deadline or proc.poll() is not None:
                pytest.fail(
                    f"no run completed an activity before the loss; driver: {driver.lines[-6:]}"
                )
            time.sleep(5)
        killed_at = _lose_first_host(stack)
        code = driver.wait(900)
        assert code == 0, driver.lines[-8:]
        line = next(x for x in driver.lines if x.startswith("T217 result "))
        result = json.loads(line.removeprefix("T217 result "))
        histories = _history(stack, [_wid(r) for r in RUNS])
        state = state_of(stack, FIRST)
        yield {
            "facts": facts,
            "result": result,
            "histories": histories,
            "killed_at": killed_at,
            "first_state": state,
        }
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()
        down = stack.compose("down", "-v", "--remove-orphans", timeout=900)
        shutil.rmtree(root, ignore_errors=True)
        assert down.returncode == 0, (down.stdout + down.stderr)[-2000:]


def _started(batch: dict[str, Any]) -> list[dict[str, Any]]:
    return [start for run in batch["histories"].values() for start in run["started"]]


def _after(batch: dict[str, Any]) -> list[dict[str, Any]]:
    cut = batch["killed_at"].isoformat()
    return [s for s in _started(batch) if s["at"] > cut]


def test_each_host_clones_the_origin_into_a_clone_of_its_own(batch: dict[str, Any]) -> None:
    facts = batch["facts"]
    for service in (FIRST, SECOND):
        assert facts[service]["origin"] == ORIGIN, service
        assert facts[service]["head"] == facts["origin_head"], f"{service} is not at origin's main"
    assert facts["marker_on_second"] is False, "the second host sees the first host's clone"


def test_five_runs_all_complete(batch: dict[str, Any]) -> None:
    result = batch["result"]
    assert sorted(result) == sorted(RUNS)
    for run_id, outcome in result.items():
        assert outcome["status"] == "completed", (run_id, outcome)
        assert outcome["result"]["head"], run_id


def test_each_run_closes_completed_with_no_failed_activity(batch: dict[str, Any]) -> None:
    for run_id in RUNS:
        history = batch["histories"][_wid(run_id)]
        assert history["close"].upper() == "COMPLETED", (run_id, history["close"])
        assert history["failed"] == [], (run_id, history["failed"])
        names = {s["name"] for s in history["started"]}
        assert names <= ACTIVITIES, (
            f"{run_id} ran {names - ACTIVITIES}, which is not a git activity"
        )


def test_both_hosts_run_activities_before_the_loss(batch: dict[str, Any]) -> None:
    cut = batch["killed_at"].isoformat()
    before = [s for s in _started(batch) if s["at"] <= cut]
    for service in (FIRST, SECOND):
        host = batch["facts"][service]["hostname"]
        assert any(host in s["identity"] for s in before), (
            f"{service} ran no activity before the loss"
        )


def test_after_the_loss_only_the_second_host_runs_activities(batch: dict[str, Any]) -> None:
    after = _after(batch)
    assert after, "no activity started after the first host was lost: the runs were not mid-way"
    host = batch["facts"][SECOND]["hostname"]
    gone = batch["facts"][FIRST]["hostname"]
    assert all(host in s["identity"] for s in after), [s["identity"] for s in after]
    assert not any(gone in s["identity"] for s in after)


def test_the_lost_host_stays_down(batch: dict[str, Any]) -> None:
    assert batch["first_state"][0] != "running", batch["first_state"]


def test_all_five_runs_finish_on_the_second_host_after_the_loss(batch: dict[str, Any]) -> None:
    for run_id in RUNS:
        completed_after = [
            c
            for c in batch["histories"][_wid(run_id)]["completed"]
            if c["at"] > batch["killed_at"].isoformat()
        ]
        assert completed_after, f"{run_id} finished nothing after the loss"
