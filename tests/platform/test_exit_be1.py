"""027 T118 (stage BE-1, the stage exit): a run survives a killed container, and no store is local.

On a prod stack brought up by the documented command, while a token-free demo run is at the start
of its code stage, each of the seven long-running services is killed in turn (AS-PLT-01) and
started again 1 second later. Each run must end completed, with the steps, the children, the
activity counts and the failed attempts of an uninterrupted reference run of the same inputs.
Storage is inspected for SQLite files and for writes to local disk (AS-PLT-06).

The gap is 1 second, a floor taken from Docker itself: its restart policy brings a crashed
container back after about that long (the first delay is 100 ms). The largest gap measured
survivable for every service is 3 seconds, and it is an edge, not a margin: there the
store-touching step's last retry and the store's return coincide, and in this suite that edge
failed two runs in seven (the object store once, the board's store once). The pin sits about two
seconds inside it, and no row goes beyond the pin. So a red row on this pin is a regression,
unless the host is a slower host by two seconds. The four failure modes past the edge are
recorded findings (D1 to D3), not fixed.

The findings measured beside it are recorded, not fixed: a driver that ends a healthy run on an
RPC error, a step in flight that is orphaned, a store whose retries end before it is back, an
export lost under a deployed outcome, and a stalled run that nothing ends but its starter. They
belong to one follow-up task, which the owner is told about.

The trigger is the driver's own line, approved gate 'plan': the plan gate has just been answered,
so a kill timed by that line lands at the start of the code stage. Every demo run has one failed
attempt, cleanup_run_worktrees, because the demo's worker never registers it (T113). The
reference holds exactly one of it: any other count is a difference.

The graph store is the one local-disk store a run writes, under /tmp/sdlc/graph_store/. It is
exempt by name because its durable home is still an owner's item, to land before kroker-server
does. The exemption is not a claim that the prod profile keeps no file on local disk.
"""

from __future__ import annotations

import base64
import collections
import inspect
import json
import os
import re
import shutil
import socket
import subprocess
import tarfile
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

SERVICES = ("postgres", "temporal", "rustfs", "hindsight", "worker-core", "worker-harness", "edge")
TRIGGER = "approved gate 'plan'"
GAP_S = 1
DEMO = ("run", "--rm", "--no-deps", "-T", "worker-core", "python", "-u", "-m", "sdlc.demo",
        "--timeout", "150")  # fmt: skip
KNOWN_FAILED = frozenset({"cleanup_run_worktrees"})
GRAPH_STORE_ROOT = "/tmp/sdlc/graph_store/"
STORE_SWITCHES = {
    "SDLC_BOARD_BACKEND": "postgres",
    "SDLC_LEDGER_BACKEND": "postgres",
    "SDLC_ARTIFACT_BACKEND": "s3",
    "SDLC_MEMORY_BACKEND": "hindsight",
}
LOCAL_STORE_VARS = ("SDLC_BOARD_DB", "SDLC_RUNS_ROOT", "SDLC_EXPORT_ROOT", "SDLC_BENCHMARKS_ROOT")
REPO = Path(__file__).resolve().parents[2]
COMPOSE = REPO / "docker-compose.prod.yml"
IMAGE = "ghcr.io/kit-kroker/kroker-worker"  # T117's image name
HELPER_IMAGE = "pgvector/pgvector:1.0.0-pg16"  # T117's pin, for the volume helper
TAG = f"kroker-test-t118-{os.getpid()}"
DOCKER_ROW = pytest.mark.skipif(shutil.which("docker") is None, reason="needs docker")


# --- the kit: every name of sections 3-6 (and the fixtures of section 8), implemented
def bounded(cmd: list[str], timeout: float, **kwargs: Any) -> subprocess.CompletedProcess[str]:
    """The one door to subprocess.run; `timeout` has no default on purpose."""
    return subprocess.run(cmd, timeout=timeout, capture_output=True, text=True, **kwargs)


def popen(cmd: list[str]) -> subprocess.Popen[bytes]:
    """The one door to subprocess.Popen: what is read while it runs or streams. The same cleaned
    environment as docker(): compose reads the shell before --env-file."""
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=base_env())


def docker(*args: str, timeout: float = 120) -> subprocess.CompletedProcess[str]:
    return bounded(["docker", *args], timeout, env=base_env())


def base_env(**overrides: str) -> dict[str, str]:
    """T117's: the environment without the developer's KROKER_ variables, then the row's."""
    return {**{k: v for k, v in os.environ.items() if not k.startswith("KROKER_")}, **overrides}


def _placeholder(key: str) -> str:
    """No quote, backslash or dollar; at least eight characters."""
    return f"placeholder-{key.lower().replace('_', '-')}-0123"


def env_file(directory: Path, **overrides: str) -> Path:
    """T117's: a copy of .env.prod.example named .env.prod, every empty variable a placeholder,
    then the overrides (the keys the example does not name are appended)."""
    directory.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for line in (REPO / ".env.prod.example").read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([A-Z][A-Z0-9_]*)=(.*)", line)
        if match is None:
            lines.append(line)
            continue
        key, value = match.groups()
        lines.append(f"{key}={overrides.get(key, _placeholder(key) if value == '' else value)}")
    named = {line.split("=", 1)[0] for line in lines if "=" in line}
    lines += [f"{key}={value}" for key, value in overrides.items() if key not in named]
    path = directory / ".env.prod"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(ready: Callable[[], Any], what: str, seconds: float = 240) -> None:
    deadline = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > deadline:
            pytest.fail(f"{what} was not ready after {seconds}s")
        time.sleep(1)


@dataclass
class Install:
    project: str
    dir: Path
    env: Path

    def cmd(self, *args: str) -> list[str]:
        """The compose invocation of this stack as a command list."""
        head = ("docker", "compose", "-p", self.project, "--project-directory", str(self.dir))
        return [*head, "--env-file", str(self.env), "-f", str(COMPOSE), *args]

    def compose(self, *args: str, timeout: float = 900) -> subprocess.CompletedProcess[str]:
        return bounded(self.cmd(*args), timeout, env=base_env())

    def containers(self) -> dict[str, str]:
        """Service -> container id, for the RUNNING containers of the project."""
        ids = self.compose("ps", "-q", timeout=120).stdout.split()
        if not ids:
            return {}
        fmt = '{{.ID}} {{index .Config.Labels "com.docker.compose.service"}}'
        rows = docker("inspect", "-f", fmt, *ids).stdout.splitlines()
        return {service: cid for cid, service in (row.split() for row in rows)}

    def down(self) -> None:
        self.compose("down", "-v", "--remove-orphans")


def make_install(root: Path, name: str) -> Install:
    """An install directory of its own under root/name; one stack, so the project is the tag."""
    directory = root / name
    directory.mkdir()
    (directory / "deploy").symlink_to(REPO / "deploy")
    env = env_file(
        directory,
        KROKER_IMAGE_TAG=TAG,
        KROKER_HTTP_PORT=str(free_port()),
        KROKER_HTTPS_PORT=str(free_port()),
    )
    return Install(TAG, directory, env)


def _named(name: str) -> list[str]:
    """The ids of the containers whose name is exactly this one."""
    return docker("ps", "-aq", "--filter", f"name=^{name}$", timeout=60).stdout.split()


def container_id(inst: Install, service: str) -> str:
    """By the compose container's exact name in the project, never by a pattern: a demo one-shot
    carries the worker-core service label too."""
    ids = _named(f"{inst.project}-{service}-1")
    if len(ids) != 1:
        pytest.fail(f"{len(ids)} containers are named {inst.project}-{service}-1; expected one")
    return ids[0]


def state_of(inst: Install, service: str) -> tuple[str, str]:
    fmt = "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}"
    found = docker("inspect", "-f", fmt, container_id(inst, service)).stdout.strip()
    state, _, health = found.partition(" ")
    return state, health


def wait_healthy(inst: Install, service: str, seconds: float = 240) -> None:
    wait_until(
        lambda: state_of(inst, service) == ("running", "healthy"),
        f"{service} running and healthy",
        seconds,
    )


def kill_and_restart(inst: Install, service: str, gap_s: float) -> dict[str, Any]:
    """The one door to the kill: the id comes from container_id, inside this project."""
    cid = container_id(inst, service)
    started = "{{.State.StartedAt}}"
    before = docker("inspect", "-f", started, cid).stdout.strip()
    killed = docker("kill", cid)
    time.sleep(gap_s)
    again = docker("start", cid, timeout=120)
    after = docker("inspect", "-f", started, cid).stdout.strip()
    return {
        "id": cid,
        "started_before": before,
        "started_after": after,
        "kill_rc": killed.returncode,
        "start_rc": again.returncode,
    }


class DemoRun:
    """A demo started by start_demo, read line by line while it runs."""

    def __init__(self, proc: subprocess.Popen[bytes]) -> None:
        self._proc = proc
        self.lines: list[str] = []
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        assert self._proc.stdout is not None
        for raw in self._proc.stdout:
            self.lines.append(raw.decode("utf-8", "replace").rstrip("\n"))

    @property
    def run_id(self) -> str | None:
        """The second word of the first `started <id>: "<title>"` line, without its colon."""
        for line in self.lines:
            if line.startswith("started "):
                return line.split()[1].rstrip(":")
        return None

    def wait_for(self, text: str, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while self._proc.poll() is None and time.monotonic() < deadline:
            if any(text in line for line in self.lines):
                return True
            time.sleep(0.02)
        return any(text in line for line in self.lines)

    def wait(self, seconds: float) -> int:
        try:
            code = self._proc.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
            pytest.fail(
                f"the demo did not end within {seconds}s; its last lines:\n{self.lines[-8:]}"
            )
        # The process is gone, but its pipe may not be drained yet: the rows read `lines` the
        # moment this returns, so they wait for the reader to have seen the end of the pipe.
        self._reader.join(timeout=10)
        return code

    def ended(self) -> bool:
        return any(line.startswith("outcome:") for line in self.lines)


def start_demo(inst: Install, timeout_s: int = 150, name: str | None = None) -> DemoRun:
    """DEMO as it is, with --rm swapped for a name when the container must stay."""
    args = list(DEMO)
    if name is not None:
        args[args.index("--rm") : args.index("--rm") + 1] = ["--name", name]
    args[args.index("--timeout") + 1] = str(timeout_s)
    return DemoRun(popen(inst.cmd(*args)))


_READER = """
import asyncio, json, os, sys
from temporalio.client import Client
from sdlc.converter import sdlc_data_converter
from sdlc.temporal_tls import tls_from_env

A = "activity_task_"
CLOSES = dict(completed="COMPLETED", failed="FAILED", terminated="TERMINATED",
              canceled="CANCELED", timed_out="TIMED_OUT")

def view(hist, wid, parent):
    names, counts, order, failed, children, close = {}, {}, [], [], [], "OPEN"
    for event in hist.events:
        which = event.WhichOneof("attributes") or ""
        attrs = getattr(event, which, None)
        name = names.get(getattr(attrs, "scheduled_event_id", 0), "?")
        if which.startswith(A):
            kind = which[len(A):].removesuffix("_event_attributes")
            counts[kind] = counts.get(kind, 0) + 1
            if kind == "scheduled":
                names[event.event_id] = attrs.activity_type.name
            elif kind == "completed":
                order.append(name)
            elif kind in ("failed", "timed_out"):
                failed.append({"type": name, "kind": kind.upper(),
                               "message": (attrs.failure.message if attrs.failure
                                           else attrs.retry_state.name)[:200]})
        elif which == "child_workflow_execution_started_event_attributes":
            children.append(attrs.workflow_execution.workflow_id)
        elif which.startswith("workflow_execution_"):
            end = which.removeprefix("workflow_execution_").removesuffix("_event_attributes")
            close = CLOSES.get(end, close)
    return {"id": wid, "parent": parent, "close": close, "counts": counts, "order": order,
            "failed": failed}, children

async def main(run_id):
    client = await Client.connect("temporal:7233", data_converter=sdlc_data_converter,
                                  tls=tls_from_env())
    todo, seen, views = [(run_id, None)], set(), []
    while todo:
        wid, parent = todo.pop(0)
        if wid not in seen:
            seen.add(wid)
            one, children = view(await client.get_workflow_handle(wid).fetch_history(), wid, parent)
            views.append(one)
            todo.extend((child, wid) for child in children)
    print(json.dumps({"run_id": run_id, "workflows": views}), flush=True)

asyncio.run(main(sys.argv[1]))
os._exit(0)
"""


def read_history(inst: Install, run_id: str, timeout_s: float = 90) -> dict[str, Any]:
    """Inside the stack, with its own TLS pair. The reader exits hard: this SDK's Client has no
    close, and a process that leaves its exit to the runtime can wait on it forever."""
    cmd = inst.cmd("exec", "-T", "worker-core", "python", "-", run_id)
    done = bounded(cmd, timeout_s, input=_READER)
    if done.returncode != 0:
        pytest.fail(
            f"the history of {run_id} was not read (exit {done.returncode}): {done.stderr[-600:]}"
        )
    return json.loads(done.stdout.strip().splitlines()[-1])


def _order_diffs(reference: list[str], actual: list[str]) -> list[str]:
    """Each name of the reference the actual lacks is missing; each name left over is doubled
    when the reference has it, extra when it has not."""
    out, left = [], list(actual)
    for name in reference:
        if name in left:
            left.remove(name)
        else:
            out.append(f"missing: {name}")
    had = collections.Counter(reference)
    return out + [f"{'doubled' if had[name] else 'extra'}: {name}" for name in left]


def _failed(view: dict[str, Any]) -> collections.Counter[str]:
    return collections.Counter(a["type"] for w in view["workflows"] for a in w.get("failed", []))


def compare(reference: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """What makes `actual` unlike `reference`; [] when it is like it (the contract, section 4)."""
    if not actual["workflows"]:
        return ["no workflow was read"]
    out: list[str] = []
    ref, act = reference["workflows"], actual["workflows"]
    if act[0].get("close") != "COMPLETED":
        out.append(f"the run ended {act[0].get('close')}")
    out += _order_diffs(ref[0].get("order", []), act[0].get("order", []))
    if len(act) != len(ref):
        out.append(f"{len(act)} workflows, the reference {len(ref)}")
    ref_children = {w["id"].removeprefix(ref[0]["id"]): w for w in ref[1:]}
    keys = [w["id"].removeprefix(act[0]["id"]) for w in act[1:]]
    out += [f"doubled child: {key}" for key in sorted({k for k in keys if keys.count(k) > 1})]
    for key, child in zip(keys, act[1:], strict=True):
        if key not in ref_children:
            out.append(f"extra child: {key}")
            continue
        if child.get("close") != "COMPLETED":
            out.append(f"the child {key} ended {child.get('close')}")
        out += [
            f"child {key}: {m}"
            for m in _order_diffs(ref_children[key].get("order", []), child.get("order", []))
        ]
    out += [f"missing child: {key}" for key in ref_children if key not in keys]
    empty: dict[str, int] = {}
    want, have = (
        ref[0].get("counts", empty).get("scheduled", 0),
        act[0].get("counts", empty).get("scheduled", 0),
    )
    if want != have:
        out.append(f"scheduled {have}, the reference {want}")
    want_failed, have_failed = _failed(reference), _failed(actual)
    for kind in sorted(set(want_failed) | set(have_failed)):
        more = have_failed[kind] - want_failed[kind]
        if more > 0:
            out.append(f"failed attempts beyond the reference: {kind} x{more}")
        elif more < 0:
            out.append(f"failed attempts fewer than the reference: {kind} x{-more}")
    return out


_MOUNTS = (
    '{{index .Config.Labels "com.docker.compose.service"}}|{{range .Mounts}}'
    '{{.Type}},{{if eq .Type "volume"}}{{.Name}}{{else}}{{.Source}}{{end}},'
    "{{.Destination}},{{.RW}};{{end}}"
)


def mounts(inst: Install) -> dict[str, list[tuple[str, str, str, bool]]]:
    found: dict[str, list[tuple[str, str, str, bool]]] = {}
    for line in docker(
        "inspect", "-f", _MOUNTS, *[container_id(inst, s) for s in SERVICES]
    ).stdout.splitlines():
        service, _, rest = line.partition("|")
        found[service] = []
        for mount in filter(None, rest.split(";")):
            kind, source, destination, rw = mount.split(",")
            found[service].append((kind, source, destination, rw == "true"))
    return found


def switches(inst: Install, service: str) -> dict[str, str]:
    """A keep-list: only the names the contract lists come back, so no secret and no address."""
    fmt = "{{range .Config.Env}}{{println .}}{{end}}"
    found: dict[str, str] = {}
    for line in docker("inspect", "-f", fmt, container_id(inst, service)).stdout.splitlines():
        name, _, value = line.partition("=")
        found[name] = value
    keep = (*STORE_SWITCHES, *LOCAL_STORE_VARS, "KROKER_PROFILE")
    return {name: found[name] for name in keep if name in found}


_VOLUME_SCRIPT = (
    'cd /v && find . -type f -exec sh -c \'for f; do printf "%s\\t/%s\\n" '
    '"$(head -c 15 "$f" | base64 | tr -d "\\n")" "${f#./}"; done\' _ {} +'
)


def volume_files(inst: Install) -> list[tuple[str, str, bytes]]:
    """(volume, path, the first 15 bytes) of every file of every named volume: one helper
    container per volume, the volume read-only, no network."""
    label = f"label=com.docker.compose.project={inst.project}"
    found: list[tuple[str, str, bytes]] = []
    for volume in docker("volume", "ls", "-q", "--filter", label).stdout.split():
        mount = ["run", "--rm", "--pull", "never", "--network", "none", "-v", f"{volume}:/v:ro"]
        done = docker(*mount, "--entrypoint", "sh", HELPER_IMAGE, "-c", _VOLUME_SCRIPT, timeout=240)
        assert done.returncode == 0, f"the volume {volume} was not read: {done.stderr[-400:]}"
        found += [
            (volume, path, base64.b64decode(head))
            for head, _, path in (line.partition("\t") for line in done.stdout.splitlines())
        ]
    return found


def layer_paths(container: str) -> list[tuple[str, str]]:
    """(kind, path) for every line of docker diff."""
    return [
        (row[0], row[2:])
        for row in docker("diff", container).stdout.splitlines()
        if row[1:2] == " "
    ]


def layer_files(container: str, limit_s: float = 150) -> list[tuple[str, bytes]]:
    """(path, the first 15 bytes) of every file of a container's writable layer: one tar stream
    per top-most changed path, streamed (r|*) and never held whole, under the time limit."""
    roots: list[str] = []
    for path in sorted(p for kind, p in layer_paths(container) if kind in ("A", "C")):
        if not any(path.startswith(root + "/") for root in roots):
            roots.append(path)
    started, found = time.monotonic(), []
    for root in roots:
        if time.monotonic() - started > limit_s:
            pytest.fail(f"the layer of {container} was not read within {limit_s}s (at {root})")
        proc = popen(["docker", "cp", f"{container}:{root}", "-"])
        try:
            assert proc.stdout is not None
            with tarfile.open(fileobj=proc.stdout, mode="r|*") as tar:
                for member in tar:
                    body = tar.extractfile(member) if member.isfile() else None
                    if body is not None:
                        # docker cp names a member relative to the source's parent directory
                        found.append((str(Path(root).parent / member.name), body.read(15)))
        except (tarfile.TarError, OSError, EOFError) as exc:
            pytest.fail(f"the layer of {container} was not read at {root}: {type(exc).__name__}")
        finally:
            proc.kill()
            proc.wait()
    return found


def run_writes(entries: list[tuple[str, str]], mount_points: list[str]) -> list[str]:
    """What a run added to a container's own layer: not bytecode, and nothing at or under a
    mount point (that lives on the volume)."""
    kept = [point.rstrip("/") for point in mount_points if point]
    writes = []
    for kind, path in entries:
        if kind != "A" or "__pycache__" in path.split("/") or path.endswith(".pyc"):
            continue
        if any(path == point or path.startswith(point + "/") for point in kept):
            continue
        writes.append(path)
    return writes


def is_sqlite(path: str, head: bytes) -> bool:
    """By the first fifteen bytes, or by the name (case-sensitive, as the filesystem is)."""
    name = re.sub(r"-(wal|shm)$", "", path.rsplit("/", 1)[-1])
    return head[:15] == b"SQLite format 3" or name.endswith((".db", ".sqlite", ".sqlite3"))


def demo_kept(inst: Install) -> str:
    """A demo in a container that stays (no --rm), ended and asserted; its id."""
    name = f"{inst.project}-demo-stays"
    demo = start_demo(inst, name=name)
    if not demo.wait_for("started ", 120):
        pytest.fail(f"the kept demo's start line never came; its last lines:\n{demo.lines[-8:]}")
    code = demo.wait(240)
    assert code == 0 and any(line.startswith("outcome: deployed:") for line in demo.lines), (
        f"the kept demo exited {code}: {demo.lines[-8:]}"
    )
    ids = _named(name)
    assert len(ids) == 1, f"the kept demo's container: {ids}"
    return ids[0]


def remove_container(id: str) -> None:
    docker("rm", "-f", id, timeout=120)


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


def test_h01_services_are_the_seven_with_a_healthcheck_in_compose_order():
    spec = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
    healthy = tuple(name for name, svc in spec.items() if "healthcheck" in svc)
    assert SERVICES == healthy and len(SERVICES) == 7, healthy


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
    text = Path(__file__).read_text(encoding="utf-8")
    needle = 'docker("' + "kill" + '"'
    assert text.count(needle) == 1, text.count(needle)
    body = _body(text, "kill_and_restart")
    assert needle in body and "container_id(" in body, body
    for service in SERVICES:
        assert f"kroker-{service}-1" not in text, service


def test_h10_the_subprocess_has_two_doors_and_no_more():
    text = Path(__file__).read_text(encoding="utf-8")
    run_needle = "subprocess" + ".run("
    popen_needle = "subprocess" + ".Popen("
    assert text.count(run_needle) == 1 and run_needle in _body(text, "bounded")
    assert text.count(popen_needle) == 1 and popen_needle in _body(text, "popen")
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
def test_d01_the_stack_has_seven_healthy_services_and_fourteen_containers(stack: Install) -> None:
    for service in SERVICES:
        assert state_of(stack, service) == ("running", "healthy"), service
    labelled = docker(
        "ps", "-aq", "--filter", f"label=com.docker.compose.project={stack.project}"
    ).stdout.split()
    assert len(labelled) == 14, len(labelled)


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
