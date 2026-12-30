"""027 T425: `python scripts/check_conformance.py` - the conformance check in one command.

The contract is the command's observable behaviour, so every row runs the script as a command and
reads its exit code and output; nothing here imports the script. No network: the rows that start
the services run them on loopback from a copy of the tree, and the live rows point at a port nothing
listens on. The control plane is implemented now, so a run of the checkout starts its API server
with a control store (docker-marked rows); the rows about a plane with nothing to run build that
situation in their own copy (`all_pending`), never from the checkout. A run starts the script as a
process-group leader and checks afterwards that its group is empty: a service it started and did not
stop is a failure in every outcome.

Each row is RED until `scripts/check_conformance.py` exists. The message shapes the contract does
not fix (the usage line, the variable names in errors, the exit code of a live step that cannot
connect) are the assumptions this file pins; they are marked where they appear.
"""

import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml
from emit_kit import PLANES, all_pending, emitted

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "check_conformance.py"
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
TIMEOUT = 900
UNREACHABLE = "http://127.0.0.1:9"
IGNORE = shutil.ignore_patterns(
    "__pycache__", "node_modules", ".pytest_cache", ".workspace", ".git"
)
HARNESS_ENV = ("KROKER_CONTRACT_PENDING", "KROKER_CONTRACT_TOKEN", "KROKER_CONTRACT_CA")
PG_IMAGE = "postgres:16.16"
# A DSN that nothing listens on: the rows that are not about the database name it and nothing more.
INJECTED = "postgresql://conformance:dsn-injected-secret@127.0.0.1:9/kroker_control"
# The tables control.sql creates: what a migrated throwaway database holds.
CONTROL_TABLES = len(
    re.findall(
        r"^create table",
        (REPO / "docs" / "data-model" / "control.sql").read_text(encoding="utf-8"),
        flags=re.IGNORECASE | re.MULTILINE,
    )
)


@dataclass
class Run:
    code: int
    out: str
    err: str
    group_alive: bool
    pid: int = 0


def _clean_env() -> dict[str, str]:
    """The caller's environment without conformance and harness variables, nor an injected control
    store; rows set their own."""
    return {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("KROKER_CONFORMANCE_", "KROKER_CONTRACT_"))
        and key != "KROKER_CONTROL_DSN"
    }


def _group_alive(group: int) -> bool:
    """Whether any process of the group is left. The script leads its own group, so its services
    are in it: a left-over server keeps the group alive after the script has exited."""
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    return True


def run(*args: str, tree: Path = REPO, cwd: Path | None = None, env: dict | None = None) -> Run:
    """The script of `tree` run with `args`, as the leader of its own process group."""
    environment = _clean_env()
    environment.update(env or {})
    process = subprocess.Popen(
        [sys.executable, str(tree / "scripts" / "check_conformance.py"), *args],
        cwd=cwd or tree,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        out, err = process.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        pytest.fail(f"check_conformance ran past {TIMEOUT}s and was killed")
    return Run(process.returncode, out, err, _group_alive(process.pid), process.pid)


def tree(tmp_path: Path) -> Path:
    """A copy of the checkout to break or re-pin, so the worktree is never touched."""
    root = tmp_path / "tree"
    root.mkdir()
    for name in ("scripts", "api", "src", "tests"):
        shutil.copytree(REPO / name, root / name, ignore=IGNORE)
    shutil.copy2(REPO / "pyproject.toml", root / "pyproject.toml")
    # The control store's DDL: a copy that provisions a database reads it from the copy.
    shutil.copytree(REPO / "docs" / "data-model", root / "docs" / "data-model", ignore=IGNORE)
    # The installed tools and the oasdiff binary cache, linked rather than copied: bundling and
    # oasdiff run from the copy with no network.
    for name in ("node_modules", ".cache"):
        if (REPO / name).exists():
            (root / name).symlink_to(REPO / name, target_is_directory=True)
    return root


def implement_one(root: Path, plane: str) -> str:
    """Take one operation off the copy's pending list: that plane now has one to implement."""
    path = root / "tests" / "conformance" / "pending_operations.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    operation = data[plane].pop(0)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return operation


def break_service(root: Path, module: str) -> None:
    """A service that cannot start: its ASGI module raises on import."""
    (root / "src" / module / "asgi.py").write_text(
        'raise RuntimeError("the service will not start")\n', encoding="utf-8"
    )


# --- usage: exit 2 before anything runs, from another working directory -------------------------

USAGE_ROWS = [
    pytest.param(["--nope"], id="unknown-option"),
    pytest.param(["--emit", "OUT", "--live", UNREACHABLE], id="emit-then-live"),
    pytest.param(["--live", UNREACHABLE, "--emit", "OUT"], id="live-then-emit"),
    pytest.param(["--emit", "OUT", "--emit", "OUT2"], id="emit-repeated"),
    pytest.param(["--live", UNREACHABLE, "--live", UNREACHABLE], id="live-repeated"),
    pytest.param(["--emit"], id="emit-without-a-value"),
    pytest.param(["--live"], id="live-without-a-value"),
    pytest.param(["extra"], id="positional-argument"),
    pytest.param(["--live", "ftp://example.invalid"], id="live-not-http"),
]


@pytest.mark.parametrize("args", USAGE_ROWS)
def test_u01_a_usage_error_is_exit_2_with_usage_and_nothing_runs(args, tmp_path):
    placeholders = {"OUT": str(tmp_path / "out"), "OUT2": str(tmp_path / "out2")}
    args = [placeholders.get(arg, arg) for arg in args]
    result = run(*args, cwd=tmp_path)
    assert result.code == 2, (result.code, result.out, result.err)
    assert result.out == ""
    assert result.err.startswith("usage: check_conformance.py"), (
        result.err
    )  # assumption: the usage line
    assert not (tmp_path / "out").exists() and not (tmp_path / "out2").exists()
    assert not result.group_alive


# --- --emit <dir>: the three documents, and nothing else ----------------------------------------


def test_e01_emit_writes_the_three_documents_into_a_new_directory_and_exits_zero(tmp_path):
    target = tmp_path / "made" / "later"
    result = run("--emit", str(target), cwd=tmp_path)
    assert result.code == 0, (result.out, result.err)
    assert sorted(path.name for path in target.iterdir()) == [f"{plane}.json" for plane in PLANES]
    for plane in PLANES:
        document = json.loads((target / f"{plane}.json").read_text(encoding="utf-8"))
        assert str(document["openapi"]).startswith("3.1"), plane
        assert isinstance(document["paths"], dict), plane
    assert "diff_emitted" not in result.out
    assert not result.group_alive


@pytest.mark.parametrize("plane", PLANES)
def test_e02_each_written_document_is_what_the_owning_service_emits(plane, tmp_path):
    target = tmp_path / "docs"
    assert run("--emit", str(target), cwd=tmp_path).code == 0
    written = json.loads((target / f"{plane}.json").read_text(encoding="utf-8"))
    assert written == emitted(plane)


def test_e03_emit_leaves_an_unrelated_file_in_the_directory_alone(tmp_path):
    target = tmp_path / "docs"
    target.mkdir()
    (target / "notes.txt").write_text("kept\n", encoding="utf-8")
    assert run("--emit", str(target), cwd=tmp_path).code == 0
    assert (target / "notes.txt").read_text(encoding="utf-8") == "kept\n"
    assert sorted(path.name for path in target.iterdir()) == sorted(
        ["notes.txt", *(f"{plane}.json" for plane in PLANES)]
    )


def test_e04_emit_into_a_path_that_is_a_file_is_exit_2(tmp_path):
    # The control: --emit into a fresh directory succeeds, so exit 2 below is the file's doing.
    assert run("--emit", str(tmp_path / "fresh"), cwd=tmp_path).code == 0
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory\n", encoding="utf-8")
    result = run("--emit", str(blocker), cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert blocker.read_text(encoding="utf-8") == "not a directory\n"


def test_e05_emit_starts_no_service(tmp_path):
    # With a gateway that cannot start, --emit still succeeds: it emits and does nothing else.
    root = tree(tmp_path)
    break_service(root, "kroker_gateway")
    result = run("--emit", str(tmp_path / "docs"), tree=root, cwd=tmp_path)
    assert result.code == 0, (result.out, result.err)
    assert not result.group_alive


# --- the default run: the emission comparison, then the services and schemathesis ---------------


@pytest.mark.docker
def test_d01_the_default_run_on_the_checkout_passes_with_the_implemented_planes_run():
    """The checkout's control plane and ingest have implemented operations, so both are run against
    a control store; the data plane has none, and says so."""
    result = run()
    assert result.code == 0, (result.out, result.err)
    assert result.out.splitlines()[-1] == "check conformance ok", result.out
    for plane in PLANES:
        assert f"equals the {plane} contract" in result.out, plane
    for plane in ("control-plane", "ingest"):
        assert f"conformance {plane}: schemathesis passed" in result.out, result.out
    assert "conformance data-plane: every operation is pending" in result.out, result.out
    assert not result.group_alive


def test_d02_a_difference_is_exit_1_every_plane_is_still_reported_and_the_services_stop(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    # The database is not the subject of this row: a DSN nothing answers stands in for it.
    result = run(tree=root, cwd=tmp_path, env={"KROKER_CONTROL_DSN": INJECTED})
    assert result.code == 1, (result.out, result.err)
    assert result.out.splitlines()[-1:] != ["check conformance ok"]
    for plane in ("control-plane", "data-plane"):
        assert f"equals the {plane} contract" in result.out, plane
    assert "ingest" in result.out + result.err
    assert not result.group_alive


@pytest.mark.parametrize("module", ["kroker_server", "kroker_gateway"])
def test_d03_a_service_that_cannot_start_is_exit_2_and_leaves_no_process(module, tmp_path):
    root = tree(tmp_path)
    break_service(root, module)
    result = run(tree=root, cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert module in result.out + result.err
    assert not result.group_alive


# --- --live <url>: no emission comparison, no local services, credentials per plane -------------


def test_l01_live_with_nothing_to_run_passes_without_contacting_the_url(tmp_path):
    root = tree(tmp_path)
    for plane in PLANES:
        all_pending(root, plane)
    result = run("--live", UNREACHABLE, tree=root, cwd=tmp_path)
    assert result.code == 0, (result.out, result.err)
    assert result.out.splitlines()[-1] == "check conformance ok", result.out
    for plane in PLANES:
        assert f"conformance {plane}: every operation is pending" in result.out, plane
    assert "equals the" not in result.out  # no emission comparison with --live
    assert not result.group_alive


def test_l02_live_with_an_implemented_plane_and_no_credential_names_the_variable(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    all_pending(root, "control-plane")
    result = run("--live", UNREACHABLE, tree=root, cwd=tmp_path)
    assert result.code == 2, (result.out, result.err)
    assert "KROKER_CONFORMANCE_TOKEN_INGEST" in result.err, result.err
    assert "KROKER_CONFORMANCE_TOKEN_CONTROL_PLANE" not in result.err
    assert "KROKER_CONFORMANCE_TOKEN_DATA_PLANE" not in result.err
    assert not result.group_alive


def test_l03_a_credential_is_never_printed(tmp_path):
    secret = "s3cret-token-value-l03"
    root = tree(tmp_path)
    implement_one(root, "ingest")
    result = run(
        "--live",
        UNREACHABLE,
        tree=root,
        cwd=tmp_path,
        env={"KROKER_CONFORMANCE_TOKEN_INGEST": secret},
    )
    # The control: the credential was taken (no missing-variable error) and the ingest plane was
    # reached, so the secret's absence below is not the absence of a run.
    assert "KROKER_CONFORMANCE_TOKEN_INGEST" not in result.err, result.err
    assert "ingest" in result.out + result.err, (result.out, result.err)
    assert result.code != 0, (result.out, result.err)
    assert secret not in result.out
    assert secret not in result.err
    assert not result.group_alive


def test_l04_a_ca_bundle_that_does_not_exist_is_exit_2_and_names_it(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    missing = tmp_path / "absent-ca.pem"
    result = run(
        "--live",
        "https://127.0.0.1:9",
        tree=root,
        cwd=tmp_path,
        env={
            "KROKER_CONFORMANCE_TOKEN_INGEST": "token-l04",
            "KROKER_CONFORMANCE_CA": str(missing),
        },
    )
    assert result.code == 2, (result.out, result.err)  # assumption: the step could not run
    assert "KROKER_CONFORMANCE_CA" in result.err, result.err
    assert not result.group_alive


# --- the schemathesis harness: the variables it honours, checked before any test runs -----------

HARNESS = [
    sys.executable,
    "-m",
    "pytest",
    "tests/schemathesis/test_schemathesis.py",
    "-k",
    "test_stateless_fixture",
    "-o",
    "addopts=",
    "-p",
    "no:cacheprovider",
    "-q",
]


def _harness(tmp_path: Path, pending: Path):
    environment = _clean_env()
    environment["KROKER_CONTRACT_PENDING"] = str(pending)
    return subprocess.run(
        [*HARNESS, f"--basetemp={tmp_path / 'basetemp'}"],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT,
    )


def test_k01_an_absent_pending_file_stops_the_harness_with_exit_4(tmp_path):
    done = _harness(tmp_path, tmp_path / "absent.yaml")
    assert done.returncode == 4, (done.stdout[-800:], done.stderr[-800:])
    assert (
        "KROKER_CONTRACT_PENDING" in done.stdout + done.stderr
    )  # assumption: the message names it


def test_k02_a_pending_path_that_is_a_directory_stops_the_harness_with_exit_4(tmp_path):
    directory = tmp_path / "pending-dir"
    directory.mkdir()
    done = _harness(tmp_path, directory)
    assert done.returncode == 4, (done.stdout[-800:], done.stderr[-800:])


def test_k03_a_readable_pending_file_runs_the_harness_to_its_tests(tmp_path):
    # The control for k01 and k02: the same selection, with a file it can read, runs and passes.
    done = _harness(tmp_path, PENDING)
    assert done.returncode == 0, (done.stdout[-800:], done.stderr[-800:])
    assert "1 passed" in done.stdout, done.stdout[-800:]


# --- the control store of the default run (T425b): provisioned, injected, or neither -------------
# A docker that logs each call and then really runs (or refuses) is first on the PATH of the
# script, so a row can see what the script asked of docker, and a container is found by the id of
# the script run that made it.


def _calls(log: Path) -> list[str]:
    """Every call the recording docker received, one line each."""
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def _runs(log: Path) -> list[str]:
    """The calls that asked docker to run a container."""
    return [call for call in _calls(log) if call.startswith("run ")]


def docker_on_path(tmp_path: Path, *, real: bool) -> tuple[Path, Path]:
    """A directory holding a `docker` that logs each call before it answers: the real docker when
    `real`, otherwise a daemon that refuses. Returns the directory and the log's path."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "docker-calls.log"
    if real:
        target = shutil.which("docker")
        if target is None:
            pytest.fail("docker is not on PATH: this row needs the Docker daemon")
        answer = f'exec "{target}" "$@"'
    else:
        answer = "echo 'Cannot connect to the Docker daemon' >&2\nexit 1"
    shim = bin_dir / "docker"
    shim.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{log}"\n{answer}\n', encoding="utf-8")
    shim.chmod(0o755)
    return bin_dir, log


def on_path(first: Path) -> dict[str, str]:
    """Environment overrides that put `first` at the head of the caller's PATH."""
    return {"PATH": f"{first}{os.pathsep}{os.environ.get('PATH', '')}"}


def _containers(pid: int) -> list[str]:
    """The containers still present that the script run `pid` made: their names carry its id."""
    done = subprocess.run(
        [
            "docker",
            "ps",
            "-a",
            "--filter",
            f"name=kroker-conformance-pg-{pid}-",
            "--format",
            "{{.Names}}",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    return done.stdout.split()


def _dangling_volumes() -> set[str]:
    """The volumes nothing uses: a removed container's volume becomes one of these."""
    done = subprocess.run(
        ["docker", "volume", "ls", "-q", "--filter", "dangling=true"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    return set(done.stdout.split())


def _published_port(name: str) -> int:
    """The host port of the container's 5432, which must be published on 127.0.0.1."""
    done = subprocess.run(
        ["docker", "port", name, "5432"], capture_output=True, text=True, check=False, timeout=120
    )
    first = done.stdout.splitlines()[0] if done.stdout.strip() else ""
    if not first.startswith("127.0.0.1:"):
        pytest.fail(f"port 5432 of {name} is not published on 127.0.0.1: {done.stdout!r}")
    return int(first.rsplit(":", 1)[1])


def _processes() -> list[tuple[int, int, str]]:
    """Every process on the machine: (pid, process group, command line)."""
    done = subprocess.run(
        ["ps", "-e", "-o", "pid=,pgid=,args="],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    rows = []
    for line in done.stdout.splitlines():
        if line.strip():
            pid, pgid, args = (line.split(None, 2) + ["", ""])[:3]
            rows.append((int(pid), int(pgid), args))
    return rows


def _group(group: int) -> list[tuple[int, str]]:
    """The processes of a group, with their command lines."""
    return [(pid, args) for pid, pgid, args in _processes() if pgid == group]


def _services(group: int) -> list[int]:
    """The uvicorn processes of the group: the services the script started."""
    return [pid for pid, args in _group(group) if "uvicorn" in args]


def _environ(pid: int) -> dict[str, str]:
    """The environment a process was started with; empty once it has gone."""
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return {}
    return dict(item.split("=", 1) for item in raw.split("\0") if "=" in item)


def _kill_group(group: int) -> None:
    try:
        os.killpg(group, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _wait_for(ready: Callable[[], bool], seconds: float, script: subprocess.Popen) -> bool:
    """Whether `ready()` holds before `seconds` pass; False as soon as the script has exited."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if ready():
            return True
        if script.poll() is not None:
            return False
        time.sleep(0.5)
    return False


def _psql(name: str, statement: str) -> subprocess.CompletedProcess:
    """One statement through the psql of container `name`, as its postgres superuser."""
    return subprocess.run(
        ["docker", "exec", name, "psql", "-U", "postgres", "-d", "postgres", "-tAc", statement],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def _user_tables(name: str) -> list[str]:
    """The names of the tables outside the system schemas of container `name`."""
    statement = (
        "select table_name from information_schema.tables "
        "where table_schema not in ('pg_catalog', 'information_schema') order by 1"
    )
    return _psql(name, statement).stdout.split()


@contextmanager
def throwaway_database() -> Iterator[tuple[str, str]]:
    """A Postgres container of the test's own, holding one table of the test's: yields its name
    and a DSN to it. The container is removed when the block ends."""
    name = f"kroker-test-db-{uuid.uuid4().hex[:12]}"
    password = secrets.token_urlsafe(18)
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            name,
            "-e",
            "POSTGRES_PASSWORD",
            "-p",
            "127.0.0.1::5432",
            PG_IMAGE,
        ],
        env={**os.environ, "POSTGRES_PASSWORD": password},
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    )
    try:
        deadline = time.monotonic() + 120
        while (
            subprocess.run(
                ["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"],
                capture_output=True,
                check=False,
                timeout=60,
            ).returncode
            != 0
        ):
            if time.monotonic() > deadline:
                pytest.fail(f"the test's own Postgres {name} did not become ready")
            time.sleep(1)
        assert _psql(name, "create table keep_me (id integer)").returncode == 0
        port = _published_port(name)
        yield name, f"postgresql://postgres:{password}@127.0.0.1:{port}/postgres"
    finally:
        subprocess.run(
            ["docker", "rm", "-f", "-v", name], capture_output=True, check=False, timeout=120
        )


@dataclass
class Started:
    """A script run still going: its process, the call log of its docker, and its output files."""

    process: subprocess.Popen
    log: Path
    out: Path
    err: Path

    def output(self) -> tuple[str, str]:
        return self.out.read_text(encoding="utf-8"), self.err.read_text(encoding="utf-8")


@contextmanager
def started(
    root: Path, tmp_path: Path, env: dict[str, str] | None = None, *, real: bool = True
) -> Iterator[Started]:
    """The script of `root` started as the leader of its own process group, its docker the real one
    behind the recording shim. When the block ends the script is stopped as an operator stops it
    (SIGTERM), and any container it left is removed and any service it left is killed."""
    bin_dir, log = docker_on_path(tmp_path, real=real)
    environment = _clean_env()
    environment.update(on_path(bin_dir))
    environment.update(env or {})
    out, err = tmp_path / "script.out", tmp_path / "script.err"
    with out.open("w", encoding="utf-8") as stdout, err.open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(
            [sys.executable, str(root / "scripts" / "check_conformance.py")],
            cwd=tmp_path,
            env=environment,
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
        )
        try:
            yield Started(process, log, out, err)
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=180)
                except subprocess.TimeoutExpired:
                    _kill_group(process.pid)
            for name in _containers(process.pid):
                subprocess.run(
                    ["docker", "rm", "-f", "-v", name],
                    capture_output=True,
                    check=False,
                    timeout=120,
                )
            _kill_group(process.pid)


def path_without_docker(tmp_path: Path) -> Path:
    """A directory linking every program of the caller's PATH except docker. The script runs its
    bundler (node) from PATH, so a row that takes docker away must keep everything else."""
    bin_dir = tmp_path / "no-docker-bin"
    bin_dir.mkdir()
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory or not Path(directory).is_dir():
            continue
        for entry in os.scandir(directory):
            linked = bin_dir / entry.name
            if entry.name != "docker" and entry.is_file() and os.access(entry.path, os.X_OK):
                if not os.path.lexists(linked):
                    linked.symlink_to(entry.path)
    assert shutil.which("docker", path=str(bin_dir)) is None
    return bin_dir


def _names_both_ways_out(result: Run) -> None:
    """The message says what to do: name the DSN variable, and docker, which can be made to run."""
    message = result.out + result.err
    assert "KROKER_CONTROL_DSN" in message, message
    assert "docker" in message.lower(), message
    assert "check conformance ok" not in result.out, result.out
    assert "conformance database: throwaway" not in result.out, result.out


# provisioned: no DSN, docker real


@pytest.mark.docker
def test_b01_without_a_dsn_the_run_provisions_a_pinned_throwaway_postgres_and_says_so(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    bin_dir, log = docker_on_path(tmp_path, real=True)
    result = run(tree=root, cwd=tmp_path, env=on_path(bin_dir))
    assert "conformance database: throwaway postgres:16.16" in result.out, (result.out, result.err)
    assert "conformance database: KROKER_CONTROL_DSN" not in result.out, result.out
    runs = _runs(log)
    assert runs, ("control: docker was never asked to run a container", result.out, result.err)
    assert any(
        PG_IMAGE in call and "127.0.0.1" in call and f"kroker-conformance-pg-{result.pid}-" in call
        for call in runs
    ), runs
    assert not any("0.0.0.0" in call for call in runs), runs


@pytest.mark.docker
def test_b02_the_password_is_never_on_a_docker_command_line_or_in_the_output(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    bin_dir, log = docker_on_path(tmp_path, real=True)
    result = run(tree=root, cwd=tmp_path, env=on_path(bin_dir))
    assert _runs(log), (
        "control: docker was never asked to run a container",
        result.out,
        result.err,
    )
    # The image reads POSTGRES_PASSWORD from the environment: a call names it, never its value.
    leaked = [call for call in _calls(log) if re.search(r"POSTGRES_PASSWORD=\S", call)]
    assert not leaked, f"{len(leaked)} docker call(s) carry the password's value"
    combined = result.out + result.err
    assert "POSTGRES_PASSWORD=" not in combined, "the password variable's value was printed"
    assert not re.search(r"postgres(ql)?://", combined), "a DSN was printed"


@pytest.mark.docker
def test_b03_the_container_and_its_volume_are_removed_when_the_run_completes(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    bin_dir, log = docker_on_path(tmp_path, real=True)
    volumes = _dangling_volumes()
    result = run(tree=root, cwd=tmp_path, env=on_path(bin_dir))
    assert _runs(log), (
        "control: docker was never asked to run a container",
        result.out,
        result.err,
    )
    # 0: every plane held; 1: the difference the one implemented operation shows. Both are a run
    # that reached its end, which is the path under test.
    assert result.code in (0, 1), (result.out, result.err)
    assert _containers(result.pid) == [], "the container was left behind"
    assert _dangling_volumes() - volumes == set(), "a volume of the run was left behind"


@pytest.mark.docker
def test_b04_a_service_that_will_not_start_still_removes_the_container_and_its_volume(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    break_service(root, "kroker_server")
    bin_dir, log = docker_on_path(tmp_path, real=True)
    volumes = _dangling_volumes()
    result = run(tree=root, cwd=tmp_path, env=on_path(bin_dir))
    assert _runs(log), (
        "control: docker was never asked to run a container",
        result.out,
        result.err,
    )
    assert result.code == 2, (result.out, result.err)
    assert _containers(result.pid) == [], "the container was left behind"
    assert _dangling_volumes() - volumes == set(), "a volume of the run was left behind"
    assert not result.group_alive


@pytest.mark.docker
@pytest.mark.parametrize(
    "signum", [pytest.param(signal.SIGINT, id="sigint"), pytest.param(signal.SIGTERM, id="sigterm")]
)
def test_b05_a_signal_while_a_service_runs_removes_the_container_and_stops_the_services(
    signum, tmp_path
):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    with started(root, tmp_path) as script:
        pid = script.process.pid
        _wait_for(lambda: bool(_containers(pid)) and bool(_services(pid)), 600, script.process)
        seen, services = _containers(pid), len(_services(pid))
        if script.process.poll() is None:
            os.kill(pid, signum)
        try:
            script.process.wait(timeout=300)
        except subprocess.TimeoutExpired:
            pytest.fail("the script did not exit within 300s of the signal")
        code = script.process.returncode
        after = _containers(pid)
        alive = bool(_group(pid))
    out, err = script.output()
    assert seen and services >= 1, ("control: no container and no service when signalled", out, err)
    assert code != 0, (out, err)  # a run stopped by a signal is not a success
    assert after == [], "the container was left behind"
    assert not alive, "a service outlived the script"


def _migrated(name: str, user: str, database: str) -> bool:
    """Whether the database of container `name`, reached as `user`, holds the control store."""
    statement = (
        "select count(*) from information_schema.tables "
        "where table_schema not in ('pg_catalog', 'information_schema')"
    )
    done = subprocess.run(
        ["docker", "exec", name, "psql", "-U", user, "-d", database, "-tAc", statement],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    return done.stdout.strip() == str(CONTROL_TABLES)


@dataclass
class Sampled:
    """What a run's services were seen holding while the run went on."""

    out: str
    err: str
    container: str
    port: int
    migrated: bool
    services: dict[str, tuple[str, dict[str, str]]]  # module -> (command line, environment)


def _module_of(args: str) -> str | None:
    for module in ("kroker_server", "kroker_gateway"):
        if f"{module}.asgi" in args:
            return module
    return None


def _sample_run(
    root: Path, tmp_path: Path, env: dict[str, str] | None = None, *, real: bool = True
) -> Sampled:
    """Run the script of `root` and sample each service's environment while it runs: the services
    start one after the other. With a real docker, the throwaway container is checked for the
    control store while it is still up."""
    container, port, migrated = "", 0, False
    services: dict[str, tuple[str, dict[str, str]]] = {}
    with started(root, tmp_path, env=env, real=real) as script:
        pid = script.process.pid
        deadline = time.monotonic() + 900
        while script.process.poll() is None and time.monotonic() < deadline:
            if real and not container:
                names = _containers(pid)
                if names:
                    container = names[0]
                    port = _published_port(container)
            for service, args in _group(pid):
                module = _module_of(args)
                if "uvicorn" in args and module and module not in services:
                    held = _environ(service)
                    if held:
                        services[module] = (args, held)
            server = services.get("kroker_server")
            if container and server and "KROKER_CONTROL_DSN" in server[1] and not migrated:
                parts = urlsplit(server[1]["KROKER_CONTROL_DSN"])
                migrated = _migrated(container, parts.username or "", parts.path.strip("/"))
            time.sleep(0.2)
        if script.process.poll() is None:
            pytest.fail("the script did not finish within 900s")
    out, err = script.output()
    return Sampled(out, err, container, port, migrated, services)


@pytest.mark.docker
def test_b06_kroker_server_is_handed_the_throwaway_dsn_and_the_gateway_holds_none(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    sampled = _sample_run(root, tmp_path)
    assert sampled.container, ("control: no container while the services ran", sampled.out)
    assert set(sampled.services) == {"kroker_server", "kroker_gateway"}, (
        f"control: the services sampled were {sorted(sampled.services)}"
    )
    _, server_env = sampled.services["kroker_server"]
    assert "KROKER_CONTROL_DSN" in server_env, "kroker_server was not handed KROKER_CONTROL_DSN"
    parts = urlsplit(server_env["KROKER_CONTROL_DSN"])
    assert (parts.hostname, parts.port) == ("127.0.0.1", sampled.port), (
        "kroker_server is not given the throwaway database"
    )
    assert sampled.migrated, "the handed database does not hold the control store"
    _, gateway_env = sampled.services["kroker_gateway"]
    assert "KROKER_CONTROL_DSN" not in gateway_env, (
        "kroker_gateway holds a control-store credential"
    )


def test_b08_a_caller_dsn_reaches_kroker_server_and_never_the_gateway(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    sampled = _sample_run(root, tmp_path, env={"KROKER_CONTROL_DSN": INJECTED}, real=False)
    assert set(sampled.services) == {"kroker_server", "kroker_gateway"}, (
        f"control: the services sampled were {sorted(sampled.services)}"
    )
    _, server_env = sampled.services["kroker_server"]
    assert server_env.get("KROKER_CONTROL_DSN") == INJECTED, (
        "kroker_server was not handed the caller's DSN as given"
    )
    _, gateway_env = sampled.services["kroker_gateway"]
    assert "KROKER_CONTROL_DSN" not in gateway_env, (
        "kroker_gateway holds a control-store credential"
    )


@pytest.mark.docker
def test_b07_an_injected_dsn_is_used_as_given_and_its_database_is_left_alone(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    with throwaway_database() as (name, dsn):
        bin_dir, log = docker_on_path(tmp_path, real=True)
        result = run(tree=root, cwd=tmp_path, env={**on_path(bin_dir), "KROKER_CONTROL_DSN": dsn})
        assert "conformance database: KROKER_CONTROL_DSN" in result.out, (result.out, result.err)
        assert _runs(log) == [], "the script asked docker for a container of its own"
        assert _user_tables(name) == ["keep_me"], "the injected database was migrated or changed"
        running = subprocess.run(
            ["docker", "ps", "-q", "--filter", f"name=^{name}$"],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        ).stdout.strip()
        assert running, "the script removed a container it does not own"
        password = urlsplit(dsn).password or ""
        assert password not in result.out + result.err, "the injected password was printed"


# the database is not provisioned, and docker is not needed, when a DSN is given or nothing runs


def test_i01_an_injected_dsn_runs_without_docker_and_its_password_is_not_printed(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    without_docker = path_without_docker(tmp_path)
    result = run(
        tree=root, cwd=tmp_path, env={"PATH": str(without_docker), "KROKER_CONTROL_DSN": INJECTED}
    )
    assert "conformance database: KROKER_CONTROL_DSN" in result.out, (result.out, result.err)
    assert "conformance database: throwaway" not in result.out, result.out
    assert "dsn-injected-secret" not in result.out + result.err, "the injected password was printed"
    assert not result.group_alive


def test_n01_neither_a_dsn_nor_docker_is_exit_2_and_names_both_ways_out(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    without_docker = path_without_docker(tmp_path)
    result = run(tree=root, cwd=tmp_path, env={"PATH": str(without_docker)})
    assert result.code == 2, (result.out, result.err)
    _names_both_ways_out(result)
    assert not result.group_alive


def test_n02_a_docker_daemon_that_refuses_is_exit_2_with_the_same_two_ways_out(tmp_path):
    root = tree(tmp_path)
    implement_one(root, "ingest")
    refusing, log = docker_on_path(tmp_path, real=False)
    result = run(tree=root, cwd=tmp_path, env=on_path(refusing))
    assert _calls(log), ("control: the script never asked docker for anything", result.out)
    assert result.code == 2, (result.out, result.err)
    _names_both_ways_out(result)
    assert not result.group_alive


def test_n03_with_every_operation_pending_no_database_is_provisioned_and_docker_is_not_needed(
    tmp_path,
):
    root = tree(tmp_path)
    for plane in PLANES:
        all_pending(root, plane)
    refusing, log = docker_on_path(tmp_path, real=False)
    result = run(tree=root, env=on_path(refusing), cwd=tmp_path)
    assert result.code == 0, (result.out, result.err)
    assert result.out.splitlines()[-1] == "check conformance ok", result.out
    assert "conformance database:" not in result.out, result.out
    assert not log.exists(), "docker was asked for something with nothing to run"
    assert not result.group_alive
