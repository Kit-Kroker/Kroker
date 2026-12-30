"""The drill kit of the platform stage-exit suites: the names of the T118 contract,
sections 3 to 6 (the stack, the reference run and the reader, the drill, the storage rows).
027 T221 moved it here out of `test_exit_be1.py` unchanged, so the resilience rows of BE-2
bring their own stacks, kills and history reads without reaching into that suite; the suite
imports it. The per-module pytest fixtures (the contract's section 8) stay beside each
suite's rows, not here.

Every subprocess call goes through `bounded` or `popen`, and every caller carries a time
limit. Nothing here fixes the recorded findings; the kit only measures.
"""

from __future__ import annotations

import base64
import collections
import json
import os
import re
import socket
import subprocess
import tarfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

SERVICES = (
    "postgres",
    "temporal",
    "rustfs",
    "hindsight",
    "worker-core",
    "worker-harness",
    "kroker-server",
    "kroker-gateway",  # 027 T403, beside the server it fronts
    "edge",
    "sandbox-egress",  # 027 T208: the sandboxes' one way out, healthy when it refuses
)
DEMO = ("run", "--rm", "--no-deps", "-T", "worker-core", "python", "-u", "-m", "sdlc.demo",
        "--timeout", "150")  # fmt: skip
STORE_SWITCHES = {
    "SDLC_BOARD_BACKEND": "postgres",
    "SDLC_LEDGER_BACKEND": "postgres",
    "SDLC_ARTIFACT_BACKEND": "s3",
    "SDLC_MEMORY_BACKEND": "hindsight",
}
LOCAL_STORE_VARS = ("SDLC_BOARD_DB", "SDLC_RUNS_ROOT", "SDLC_EXPORT_ROOT", "SDLC_BENCHMARKS_ROOT")
REPO = Path(__file__).resolve().parents[2]
COMPOSE = REPO / "docker-compose.prod.yml"
HELPER_IMAGE = "pgvector/pgvector:1.0.0-pg16"  # T117's pin, for the volume helper
TAG = f"kroker-test-t118-{os.getpid()}"
EGRESS_IMAGE = "ghcr.io/kit-kroker/kroker-sandbox-egress"  # 027 T208, built from this tree
EGRESS_DOCKERFILE_DIR = REPO / "deploy" / "sandbox" / "egress"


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


OPTIONAL = ("KROKER_PUBLIC_URL", "KROKER_SECRETS_KEY_PREVIOUS")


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
        # an optional variable the example lists stays empty, as an operator leaves it
        given = value if value or key in OPTIONAL else _placeholder(key)
        lines.append(f"{key}={overrides.get(key, given)}")
    named = {line.split("=", 1)[0] for line in lines if "=" in line}
    lines += [f"{key}={value}" for key, value in overrides.items() if key not in named]
    path = directory / ".env.prod"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def build_egress(tag: str) -> str | None:
    """027 T208: the egress proxy's image of this tree, built under `tag` from its own Dockerfile
    (install.sh --no-pull needs it on the host: no registry has it). None where it did not build."""
    name = f"{EGRESS_IMAGE}:{tag}"
    done = bounded(["docker", "build", "-q", "-t", name, str(EGRESS_DOCKERFILE_DIR)], 1800)
    return name if done.returncode == 0 else None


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
        # 027 T208: the engine names the sandboxes' network after the project, and the workers
        # are told it by this variable (install.sh reads that they agree)
        KROKER_SANDBOX_EGRESS_NETWORK=f"{TAG}_kroker-sandbox",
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
