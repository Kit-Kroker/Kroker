"""027 T116 (stage BE-1): backup, restore and the drill, and the gate that runs them.

The contract is .workspace/tmp/be1-executor/t116/contract.md. Round A (qa-happy) wrote the
accessors and h01-h12, RED before anything is implemented: the three scripts, the two units,
scripts/check_restore.py and the demo's store do not exist yet, so each row fails on its first
missing name. Nothing here needs Docker. Round B appends the Docker rows below these.
"""

from __future__ import annotations

import ast
import importlib
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ("backup.sh", "restore.sh", "drill.sh")
UNITS = ("kroker-backup.service", "kroker-backup.timer")
ENV_EXAMPLE = REPO_ROOT / ".env.prod.example"
COMPOSE = REPO_ROOT / "docker-compose.prod.yml"
SRC = REPO_ROOT / "src"
MANIFEST_KEYS = ("FORMAT", "CREATED", "PROJECT", "COMPOSE_FILE", "MIGRATION_VERSION")
# What a refusal may need before it reaches Docker: every basic tool, but no docker.
BASIC_TOOLS = (
    "sh", "cat", "dirname", "basename", "mkdir", "rm", "cp", "mv", "ls", "tr", "sed", "grep",
    "stat", "id", "env", "test", "touch", "head", "tail", "wc", "date", "sha256sum",
)  # fmt: skip


# --- accessors (lazy: each row fails on the first missing name) ---------------------------


def need(path: Path) -> Path:
    assert path.is_file(), f"missing: {path.relative_to(REPO_ROOT)}"
    return path


def script(name: str) -> Path:
    return need(REPO_ROOT / "deploy/scripts" / name)


def script_text(name: str) -> str:
    return script(name).read_text(encoding="ascii")


def unit(name: str) -> str:
    return need(REPO_ROOT / "deploy/systemd" / name).read_text(encoding="ascii")


def gate():
    return importlib.import_module("scripts.check_restore")


def verify():
    return importlib.import_module("scripts.verify")


def fakes():
    return importlib.import_module("sdlc.demo.fakes")


def base_env(**overrides: str) -> dict[str, str]:
    """The test's environment without any KROKER_ variable of the developer's, plus the row's."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("KROKER_")}
    env.update(overrides)
    return env


def run(name: str, *args: str, env: dict[str, str] | None = None, timeout: int = 60):
    """The script started with sh (the file's mode is h01's business, not this helper's)."""
    return subprocess.run(
        ["/bin/sh", str(script(name)), *args],
        cwd=REPO_ROOT,
        env=env if env is not None else base_env(),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def path_without_docker(tmp_path: Path) -> str:
    """A PATH that holds the basic tools and no docker: the refusal of a missing Docker."""
    bin_dir = tmp_path / "nodocker-bin"
    bin_dir.mkdir()
    for tool in BASIC_TOOLS:
        found = shutil.which(tool)
        if found is not None:
            (bin_dir / tool).symlink_to(found)
    return str(bin_dir)


def sealed_env(tmp_path: Path) -> Path:
    """A real environment file: a copy of .env.prod.example, under tmp_path."""
    path = tmp_path / "env.prod"
    path.write_text(ENV_EXAMPLE.read_text(encoding="ascii"), encoding="ascii")
    return path


def backup_env(tmp_path: Path, **changes: str | None) -> dict[str, str]:
    """The environment of backup.sh with every precondition met; None removes a variable."""
    cert = tmp_path / "recipient.crt"
    cert.write_text("placeholder: the refusal comes before any use\n", encoding="ascii")
    values: dict[str, str | None] = {
        "KROKER_ENV_FILE": str(sealed_env(tmp_path)),
        "KROKER_COMPOSE_FILE": str(COMPOSE),
        "KROKER_BACKUP_RECIPIENT_CERT": str(cert),
        **changes,
    }
    return base_env(**{key: value for key, value in values.items() if value is not None})


def restore_env(tmp_path: Path, **changes: str | None) -> dict[str, str]:
    """The environment of restore.sh with every precondition met; None removes a variable."""
    key = tmp_path / "recipient.key"
    key.write_text("placeholder: the refusal comes before any use\n", encoding="ascii")
    values: dict[str, str | None] = {
        "KROKER_ENV_FILE": str(sealed_env(tmp_path)),
        "KROKER_COMPOSE_FILE": str(COMPOSE),
        "KROKER_BACKUP_RECIPIENT_KEY": str(key),
        "KROKER_RESTORED_ENV": str(tmp_path / "restored.env"),
        **changes,
    }
    return base_env(**{name: value for name, value in values.items() if value is not None})


def backup_set(tmp_path: Path, *, complete: bool = True) -> Path:
    """A backup directory with a manifest of the known format, and BACKUP_COMPLETE if asked."""
    path = tmp_path / ("set" if complete else "incomplete")
    path.mkdir()
    (path / "manifest").write_text(
        "FORMAT=kroker-backup-1\nCREATED=2026-12-15T03:00:00Z\n", encoding="ascii"
    )
    if complete:
        (path / "BACKUP_COMPLETE").write_text("", encoding="ascii")
    return path


def leftovers(dest: Path) -> list[Path]:
    return sorted(dest.glob(".partial-*")) if dest.exists() else []


# --- h01-h12 ------------------------------------------------------------------------------


def test_h01_the_three_scripts_are_mode_755_posix_sh_with_set_eu():
    for name in SCRIPTS:
        path = script(name)
        # the executable bit, not the exact mode: a checkout gives 0777 & ~umask (027 T117)
        assert stat.S_IMODE(path.stat().st_mode) & 0o111 == 0o111, (name, oct(path.stat().st_mode))
        text = script_text(name)
        assert text.startswith("#!/bin/sh\n") and "\nset -eu\n" in text, name
        done = subprocess.run(["/bin/sh", "-n", str(path)], capture_output=True, check=False)
        assert done.returncode == 0, (name, done.stderr)


def test_h02_no_literal_secret_in_the_scripts_or_the_units():
    for name in SCRIPTS:
        text = script_text(name)
        assert not re.search(r"(?i)password=(?![$\"])\S", text), name
        assert "--password" not in text, name
    for name in UNITS:
        text = unit(name)
        assert not re.search(r"(?i)password=(?![$\"])\S", text), name
        assert "--password" not in text, name
        assert text.isascii(), name


def test_h03_usage_exits_2_and_names_its_argument_and_help_exits_0():
    for name, argument in (("backup.sh", "DEST_DIR"), ("restore.sh", "BACKUP_DIR")):
        for args in ((), ("--bogus",)):
            done = run(name, *args)
            assert done.returncode == 2, (name, args, done.stderr)
            assert argument in done.stdout + done.stderr, (name, args)
    done = run("drill.sh", "--bogus")
    assert done.returncode == 2, done.stderr
    for name in SCRIPTS:
        done = run(name, "--help")
        assert done.returncode == 0, (name, done.stderr)
        assert name in done.stdout, name


def test_h04_backup_refuses_before_docker_one_precondition_at_a_time(tmp_path):
    dest = tmp_path / "dest"
    cases = [
        (backup_env(tmp_path, KROKER_BACKUP_RECIPIENT_CERT=None), "KROKER_BACKUP_RECIPIENT_CERT"),
        (
            backup_env(tmp_path, KROKER_BACKUP_RECIPIENT_CERT=str(tmp_path / "no-such.crt")),
            "KROKER_BACKUP_RECIPIENT_CERT",
        ),
        (backup_env(tmp_path, KROKER_ENV_FILE=str(tmp_path / "no-such.env")), "KROKER_ENV_FILE"),
        (backup_env(tmp_path, PATH=path_without_docker(tmp_path)), "docker"),
    ]
    for env, named in cases:
        done = run("backup.sh", str(dest), env=env)
        assert done.returncode == 2, (named, done.stdout, done.stderr)
        text = done.stdout + done.stderr
        assert named in text or named.lower() in text.lower(), named
        assert leftovers(dest) == [], named


def test_h05_restore_refuses_before_docker_one_precondition_at_a_time(tmp_path):
    complete = backup_set(tmp_path)
    incomplete = backup_set(tmp_path, complete=False)
    existing = tmp_path / "restored.env"
    existing.write_text("keep me\n", encoding="ascii")
    cases = [
        (
            restore_env(tmp_path, KROKER_BACKUP_RECIPIENT_KEY=None),
            complete,
            "KROKER_BACKUP_RECIPIENT_KEY",
        ),
        (restore_env(tmp_path), incomplete, "BACKUP_COMPLETE"),
        (restore_env(tmp_path, KROKER_RESTORED_ENV=str(existing)), complete, "KROKER_RESTORED_ENV"),
    ]
    for env, backup, named in cases:
        done = run("restore.sh", str(backup), env=env)
        assert done.returncode == 2, (named, done.stdout, done.stderr)
        assert named in done.stdout + done.stderr, named
    assert existing.read_text(encoding="ascii") == "keep me\n"


def test_h06_the_format_name_is_written_by_backup_and_read_by_restore():
    backup = script_text("backup.sh")
    restore = script_text("restore.sh")
    assert "FORMAT=kroker-backup-1" in backup
    assert "kroker-backup-1" in restore
    for key in MANIFEST_KEYS:
        assert f"{key}=" in backup, key
    for token in ("IMAGE ", "TABLE ", "OBJECTS ", "WRITERS_STOPPED="):
        assert token in backup, token


def test_h07_gate_without_docker_skips_on_a_workstation_and_fails_in_ci(monkeypatch, capsys):
    mod = gate()
    monkeypatch.setattr(mod.shutil, "which", lambda name: None)
    monkeypatch.delenv("CI", raising=False)
    assert mod.main() == 0
    assert "restore gate: SKIPPED" in capsys.readouterr().out
    monkeypatch.setenv("CI", "1")
    assert mod.main() == 1
    captured = capsys.readouterr()
    assert "restore gate: FAILED" in captured.out + captured.err


def test_h08_gate_with_a_daemon_not_answering_skips_and_fails_in_ci(monkeypatch, capsys):
    mod = gate()
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/docker")
    calls: list[list[str]] = []

    def fake_run(argv, *args, **kwargs):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 1)

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    monkeypatch.delenv("CI", raising=False)
    assert mod.main() == 0
    assert "restore gate: SKIPPED" in capsys.readouterr().out
    monkeypatch.setenv("CI", "1")
    assert mod.main() == 1
    captured = capsys.readouterr()
    assert "restore gate: FAILED" in captured.out + captured.err
    assert calls and calls[0][:2] == ["docker", "info"], calls


def test_h09_gate_with_docker_runs_the_drill_and_returns_its_code(monkeypatch):
    mod = gate()
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/docker")
    ran: list[list[str]] = []

    def fake_run(argv, *args, **kwargs):
        if list(argv)[:2] == ["docker", "info"]:
            return subprocess.CompletedProcess(argv, 0)
        ran.append(list(argv))
        return subprocess.CompletedProcess(argv, 7)

    monkeypatch.setattr(mod.subprocess, "run", fake_run)
    assert mod.main() == 7
    assert ran == [["sh", str(script("drill.sh"))]], ran


def test_h10_the_timer_is_daily_at_three_and_the_service_runs_backup_after_docker():
    timer = [line.strip() for line in unit("kroker-backup.timer").splitlines()]
    for line in (
        "OnCalendar=*-*-* 03:00:00",
        "Persistent=true",
        "Unit=kroker-backup.service",
        "WantedBy=timers.target",
    ):
        assert line in timer, line
    service = [line.strip() for line in unit("kroker-backup.service").splitlines()]
    assert "Type=oneshot" in service
    assert "Requires=docker.service" in service
    assert "After=docker.service" in service
    execs = [line for line in service if line.startswith("ExecStart=")]
    assert len(execs) == 1 and "deploy/scripts/backup.sh" in execs[0], execs


def test_h11_no_writer_sets_object_metadata_the_mirror_would_drop():
    # The tripwire holds for the mirror (rc mirror) only: if backup.sh stops mirroring with rc,
    # this test has to be reread before anything else changes.
    assert "rc mirror" in script_text("backup.sh"), "backup.sh must mirror the buckets with rc"
    calls = {
        "put_object", "upload_file", "upload_fileobj", "copy_object", "create_multipart_upload",
    }  # fmt: skip
    keys = {
        "ContentType", "Metadata", "ContentEncoding", "ContentLanguage",
        "ContentDisposition", "CacheControl", "Tagging",
    }  # fmt: skip
    hits: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if name not in calls:
                continue
            for kw in node.keywords:
                if kw.arg in keys:
                    where = f"{path.relative_to(REPO_ROOT)}:{node.lineno}"
                    hits.append(f"{where} {name}({kw.arg}=...)")
    assert not hits, (
        "a writer sets object metadata the mirror (rc mirror) keeps no bytes of; "
        "the mirror has to change first:\n" + "\n".join(hits)
    )


def test_h12_the_demo_stores_its_diff_in_the_configured_store(tmp_path, monkeypatch):
    import asyncio

    from sdlc.core.models import ArtifactRef
    from sdlc.vcs.git import DiffInput

    class Recorder:
        def __init__(self) -> None:
            self.puts: list[tuple] = []
            self.ref = ArtifactRef(kind="diff", uri="file:///recorded/t1.patch", sha256="0" * 64)

        def put(self, kind, run_id, name, data):
            self.puts.append((kind, run_id, name, data))
            return self.ref

    recorder = Recorder()
    demo = fakes()
    monkeypatch.setattr(demo, "artifact_store", lambda: recorder, raising=True)
    assert not hasattr(demo, "LocalFileStore")
    inp = DiffInput(worktree=str(tmp_path), branch_point="abc123", label="t1")
    result = asyncio.run(demo.get_task_diff(inp))
    assert len(recorder.puts) == 1, recorder.puts
    kind, _, name, data = recorder.puts[0]
    assert (kind, name) == ("diff", "t1.patch"), (kind, name)
    assert b"app/health.py" in data
    assert result.patch_ref == recorder.ref


# --- Round B (qa-chaos, T116): c01-c03 fast, then d01-d05 with Docker ---------------------------
# Round B's imports sit here, after Round A's block: each is E402 on purpose (nothing above moves).
import hashlib  # noqa: E402
import secrets  # noqa: E402
import time  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from contextlib import contextmanager  # noqa: E402
from dataclasses import dataclass  # noqa: E402

import pytest  # noqa: E402

BOOT_ONE = ("pki", "postgres", "migrate", "postgres-init", "rustfs", "rustfs-init")
BOOT_TWO = ("temporal-schema", "temporal", "temporal-namespace", "temporal-setup")
ONE_SHOTS = ("pki", "postgres-init", "migrate", "rustfs-init")
TWO_SHOTS = ("temporal-schema", "temporal-namespace", "temporal-setup")
WRITERS = ("temporal", "hindsight", "worker-core", "worker-harness")
DATABASES = ("kroker_control", "kroker_data", "temporal", "temporal_visibility", "hindsight")
PROBE_DATABASES = ("kroker_control", "kroker_data", "temporal_visibility", "hindsight")
BUCKETS = ("artifacts", "payloads", "sessions", "brain-bodies", "lab-cases", "lab-hidden")
IMAGE = "ghcr.io/kit-kroker/kroker-worker:latest"
SECRET_LINE = re.compile(
    r"^(POSTGRES_PASSWORD|KROKER_LOGIN_PASSWORD_\w+|TEMPORAL_POSTGRES_PASSWORD"
    r"|RUSTFS_ACCESS_KEY|RUSTFS_SECRET_KEY|KROKER_S3_PASSWORD_\w+)=$",
    re.MULTILINE,
)
PROJECTS: list[str] = []


def _docker_ready() -> bool:
    if shutil.which("docker") is None:
        return False
    probe = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, check=False)
    return probe.returncode == 0


DOCKER_ROW = pytest.mark.skipif(not _docker_ready(), reason=f"needs docker and {IMAGE}")


def docker(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args], env=base_env(), capture_output=True, text=True, check=False
    )


def wait_for(ready, what: str, seconds: int = 240) -> None:
    deadline = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > deadline:
            pytest.fail(f"{what} was not ready after {seconds}s")
        time.sleep(2)


def require_scripts() -> None:
    """The three scripts, by name: the first act of every Docker row, before anything starts."""
    for name in SCRIPTS:
        script(name)


def write_env(path: Path) -> dict[str, str]:
    """The stack's environment file: .env.prod.example with each empty secret set (sed -E)."""
    keys = SECRET_LINE.findall(ENV_EXAMPLE.read_text(encoding="ascii"))
    values = {key: secrets.token_hex(12) for key in keys}
    expressions = [
        arg for key, value in values.items() for arg in ("-e", f"s/^{key}=$/{key}={value}/")
    ]
    with path.open("w", encoding="ascii") as out:
        subprocess.run(["sed", "-E", *expressions, str(ENV_EXAMPLE)], stdout=out, check=True)
    return values


@dataclass
class Stack:
    """A stack of its own: one compose project, its environment file and its recipient pair."""

    project: str
    env: Path
    passwords: dict[str, str]
    cert: Path | None = None
    key: Path | None = None

    def compose(self, *args: str, stdin: str | None = None, timeout: int = 900):
        cmd = [
            "docker", "compose", "-p", self.project, "--env-file", str(self.env),
            "-f", str(COMPOSE), *args,
        ]  # fmt: skip
        return subprocess.run(
            cmd, cwd=REPO_ROOT, env=base_env(), input=stdin, capture_output=True, text=True,
            timeout=timeout, check=False,
        )  # fmt: skip

    def sh(self, service: str, body: str, *mounts: str):
        """A shell in a service's image, one-off, with the given volumes."""
        volumes = [arg for mount in mounts for arg in ("-v", mount)]
        return self.compose(
            "run", "--rm", "--no-deps", "-T", *volumes, "--entrypoint", "sh", service, "-c", body
        )

    def rc(self, body: str):
        """A shell in rustfs-init with rc aliased to the object store, as init.sh aliases it."""
        alias = (
            "export RC_CONFIG_DIR=/tmp/rc; mkdir -p /tmp/rc; "
            'export RC_HOST_kroker="https://$RUSTFS_ACCESS_KEY:$RUSTFS_SECRET_KEY@rustfs:9000"; '
        )
        return self.sh("rustfs-init", alias + body)

    def psql(self, database: str, sql: str) -> str:
        """SQL as the superuser, over TLS, through the postgres service."""
        dsn = (
            f"postgresql://postgres@postgres:5432/{database}?sslmode=verify-full"
            "&sslrootcert=/pki/ca.crt&sslcert=/pki/admin/admin.crt&sslkey=/pki/admin/admin.key"
        )
        done = self.compose(
            "exec", "-T", "postgres", "psql", dsn, "-X", "-v", "ON_ERROR_STOP=1", "-At", stdin=sql
        )
        assert done.returncode == 0, done.stderr
        return done.stdout

    def container(self, service: str) -> str:
        return self.compose("ps", "-a", "-q", service).stdout.strip()

    def _state(self, service: str, template: str) -> str:
        cid = self.container(service)
        return docker("inspect", "-f", template, cid).stdout.strip() if cid else ""

    def _settled(self, service: str) -> bool:
        state = self._state(service, "{{.State.Status}} {{.State.ExitCode}}")
        if state.startswith("exited") and state != "exited 0":
            pytest.fail(f"{service} ended with {state!r}")
        return state == "exited 0"

    def up(self, services: tuple[str, ...]) -> None:
        done = self.compose("up", "-d", "--no-build", "--pull", "never", *services)
        assert done.returncode == 0, done.stderr

    def settle(self, *services: str) -> None:
        for service in services:
            wait_for(lambda s=service: self._settled(s), f"{service} exited 0")

    def healthy(self, *services: str) -> None:
        for service in services:
            wait_for(
                lambda s=service: self._state(s, "{{.State.Health.Status}}") == "healthy",
                f"{service} healthy",
            )

    def running(self, service: str) -> bool:
        return self._state(service, "{{.State.Running}}") == "true"

    def boot_one(self) -> None:
        self.up(BOOT_ONE)
        self.settle(*ONE_SHOTS)
        self.healthy("postgres", "rustfs")

    def boot_two(self) -> None:
        self.up(BOOT_TWO)
        self.settle(*TWO_SHOTS)


def make_pair(st: Stack, root: Path) -> tuple[Path, Path]:
    """The recipient pair, made in the postgres image into a directory the user owns."""
    pair = root / "pair"
    pair.mkdir()
    body = (
        "openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 2 "
        "-subj /CN=kroker-test-t116 -keyout /pair/recipient.key -out /pair/recipient.crt"
        f" && chown {os.getuid()}:{os.getgid()} /pair/recipient.crt /pair/recipient.key"
    )
    done = st.sh("postgres", body, f"{pair}:/pair")
    assert done.returncode == 0, done.stderr
    return pair / "recipient.crt", pair / "recipient.key"


@contextmanager
def stack(root: Path, tag: str, pair: tuple[Path, Path] | None = None) -> Iterator[Stack]:
    """A stack of its own, removed with its volumes however the row ends."""
    project = f"kroker-test-t116-{os.getpid()}-{tag}"
    PROJECTS.append(project)
    env = root / f"{tag}.env"
    st = Stack(project, env, write_env(env))
    try:
        st.cert, st.key = pair if pair is not None else make_pair(st, root)
        yield st
    finally:
        st.compose("down", "-v", "--remove-orphans", timeout=600)


def script_env(st: Stack, **changes: str) -> dict[str, str]:
    """The environment a T116 script gets for a stack; changes add or replace a variable."""
    return base_env(
        KROKER_ENV_FILE=str(st.env),
        KROKER_COMPOSE_FILE=str(COMPOSE),
        KROKER_COMPOSE_PROJECT=st.project,
        KROKER_BACKUP_RECIPIENT_CERT=str(st.cert),
        KROKER_BACKUP_RECIPIENT_KEY=str(st.key),
        **changes,
    )


def script_run(name: str, st: Stack, *args: str, **changes: str):
    return run(name, *args, env=script_env(st, **changes), timeout=1800)


def set_of(done) -> Path:
    """The backup set a backup.sh run reports on its last line."""
    last = done.stdout.strip().splitlines()[-1]
    assert last.startswith("backup: "), last
    return Path(last.removeprefix("backup: "))


def verify_sums(path: Path) -> None:
    lines = (path / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    listed = {name: digest for digest, name in (line.split("  ", 1) for line in lines)}
    files = {
        p.relative_to(path).as_posix()
        for p in path.rglob("*")
        if p.is_file() and p.name != "SHA256SUMS"
    }
    assert set(listed) == files, set(listed) ^ files
    for name, digest in listed.items():
        assert hashlib.sha256((path / name).read_bytes()).hexdigest() == digest, name


def resum(path: Path) -> None:
    """SHA256SUMS of a set, written as backup.sh writes it (sha256sum's format)."""
    files = sorted(p for p in path.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(path).as_posix()}"
        for p in files
    ]
    (path / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="ascii")


def plant(st: Stack, nonce: str) -> dict[str, str]:
    """One sentinel row per database, in a table of its own; returns the values by database."""
    values = {db: f"probe-{db}-{nonce}" for db in PROBE_DATABASES}
    for db, value in values.items():
        st.psql(
            db,
            "CREATE TABLE public.backup_probe (v text);\n"
            f"INSERT INTO public.backup_probe VALUES ('{value}');\n",
        )
    return values


def put_probes(st: Stack, nonce: str) -> None:
    """One sentinel object per bucket, written through rc."""
    loop = " ".join(BUCKETS)
    body = (
        f'for b in {loop}; do printf "%s" "probe-$b-{nonce}" '
        "| rc pipe kroker/$b/backup-probe.txt || exit 1; done"
    )
    done = st.rc(body)
    assert done.returncode == 0, done.stderr


def read_buckets(st: Stack) -> dict[str, tuple[str, int]]:
    """Per bucket: the content of its sentinel object and the number of its objects."""
    loop = " ".join(BUCKETS)
    body = (
        f'for b in {loop}; do echo "$b $(rc cat kroker/$b/backup-probe.txt) '
        '$(rc ls --recursive kroker/$b | grep -c .)"; done'
    )
    done = st.rc(body)
    assert done.returncode == 0, done.stderr
    rows = [line.split() for line in done.stdout.splitlines()]
    return {bucket: (content, int(count)) for bucket, content, count in rows}


@pytest.fixture(scope="module", autouse=True)
def _no_leaked_stack() -> Iterator[None]:
    """T108's guard: fails the module if a volume of one of its stacks outlived the stack."""
    yield
    for project in PROJECTS:
        label = f"label=com.docker.compose.project={project}"
        listed = docker("volume", "ls", "-q", "--filter", label).stdout.split()
        if listed:
            docker("volume", "rm", "-f", *listed)
            pytest.fail(f"volume outlived its stack {project}: {listed}")


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("t116-round-b")


@pytest.fixture(scope="module")
def source(root: Path) -> Iterator[Stack]:
    """The source stack the rows read, booted through both phases, its setup done."""
    require_scripts()
    with stack(root, "src") as st:
        st.boot_one()
        st.boot_two()
        yield st


@pytest.fixture(scope="module")
def source_set(root: Path, source: Stack):
    """One backup of the source, made once for the rows that read it."""
    done = script_run("backup.sh", source, str(root / "sets"))
    assert done.returncode == 0, done.stderr
    return done


# c01-c03: the fast rows (no Docker) --------------------------------------------------------


def test_c01_backup_takes_leave_stopped_and_refuses_an_unknown_flag_after_the_argument(tmp_path):
    script("backup.sh")
    env = backup_env(tmp_path, PATH=path_without_docker(tmp_path))
    dest = str(tmp_path / "dest")
    bogus = run("backup.sh", dest, "--bogus", env=env)
    assert bogus.returncode == 2, bogus.stderr
    assert "--bogus" in bogus.stdout + bogus.stderr, bogus.stderr
    accepted = run("backup.sh", dest, "--leave-stopped", env=env)
    text = accepted.stdout + accepted.stderr
    assert accepted.returncode == 2 and "docker" in text.lower(), text
    assert "--leave-stopped" not in text, text


def test_c02_restore_refuses_a_manifest_of_another_format(tmp_path):
    script("restore.sh")
    path = backup_set(tmp_path)
    (path / "manifest").write_text("FORMAT=something-else\n", encoding="ascii")
    done = run("restore.sh", str(path), env=restore_env(tmp_path))
    assert done.returncode == 2, done.stderr
    assert "FORMAT" in done.stdout + done.stderr, done.stderr


def test_c03_drill_help_exits_0_and_names_the_gate():
    script("drill.sh")
    done = run("drill.sh", "--help")
    assert done.returncode == 0, done.stderr
    assert "scripts/check_restore.py" in done.stdout + done.stderr


# d01-d05: the Docker rows (each fails on its first missing name, before anything starts) ----


@pytest.mark.docker
@DOCKER_ROW
def test_d01_a_backup_of_the_stack_has_the_layout_of_section_3(root, source, source_set):
    assert source_set.returncode == 0, source_set.stderr
    backup_dir = set_of(source_set)
    names = {p.relative_to(backup_dir).as_posix() for p in backup_dir.rglob("*")}
    for db in DATABASES:
        assert f"databases/{db}.dump" in names, db
    for bucket in BUCKETS:
        assert f"objects/{bucket}" in names, bucket
    for name in ("secrets/env.sealed", "manifest", "SHA256SUMS", "BACKUP_COMPLETE"):
        assert name in names, name
    assert leftovers(backup_dir.parent) == []
    listing = " ".join(DATABASES)
    dumps = f"{backup_dir / 'databases'}:/dumps:ro"
    listed = source.sh(
        "postgres",
        f"for d in {listing}; do pg_restore --list /dumps/$d.dump >/dev/null || exit 1; done",
        dumps,
    )
    assert listed.returncode == 0, listed.stderr
    verify_sums(backup_dir)
    sealed = backup_dir / "secrets" / "env.sealed"
    raw = sealed.read_bytes()
    assert b"POSTGRES_PASSWORD=" not in raw
    assert not any(value.encode() in raw for value in source.passwords.values())
    opened = root / "d01-opened.env"
    done = subprocess.run(
        ["openssl", "cms", "-decrypt", "-binary", "-in", str(sealed), "-inkey",
         str(source.key), "-out", str(opened)],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert opened.read_bytes() == source.env.read_bytes()
    uid, gid = os.getuid(), os.getgid()
    for path in (backup_dir, *backup_dir.rglob("*")):
        info = path.lstat()
        assert (info.st_uid, info.st_gid) == (uid, gid), path
        want = 0o700 if path.is_dir() else 0o600
        assert stat.S_IMODE(info.st_mode) == want, (path, oct(info.st_mode))
    manifest = (backup_dir / "manifest").read_text(encoding="ascii").splitlines()
    keys = {line.split("=", 1)[0] for line in manifest if "=" in line}
    for key in (*MANIFEST_KEYS, "WRITERS_STOPPED"):
        assert key in keys, key
    compose_text = COMPOSE.read_text(encoding="ascii")
    repos = {
        re.split(r"[:@]", ref)[0] for ref in re.findall(r"^\s+image:\s*(\S+)", compose_text, re.M)
    }
    image_lines = [line for line in manifest if line.startswith("IMAGE ")]
    for repo in repos:
        assert any(repo in line for line in image_lines), repo


@pytest.mark.docker
@DOCKER_ROW
def test_d02_the_sentinel_round_trip_restores_every_sentinel_byte_for_byte(root, source):
    nonce = secrets.token_hex(6)
    probe = secrets.token_hex(8)
    planted = plant(source, nonce)
    put_probes(source, nonce)
    with source.env.open("a", encoding="ascii") as env:
        env.write(f"KROKER_BACKUP_PROBE={probe}\n")
    backup = script_run("backup.sh", source, str(root / "d02-sets"))
    assert backup.returncode == 0, backup.stderr
    backup_dir = set_of(backup)
    source.compose("down", "-v", "--remove-orphans")
    restored_env = root / "d02-restored.env"
    with stack(root, "d02dst", pair=(source.cert, source.key)) as dst:
        dst.boot_one()
        restored = script_run(
            "restore.sh", dst, str(backup_dir), KROKER_RESTORED_ENV=str(restored_env)
        )
        assert restored.returncode == 0, restored.stderr
        assert restored.stdout.splitlines()[-1] == "restore: OK", restored.stdout
        for db, value in planted.items():
            assert dst.psql(db, "SELECT v FROM public.backup_probe").strip() == value, db
        buckets = read_buckets(dst)
        for bucket in BUCKETS:
            assert buckets[bucket][0] == f"probe-{bucket}-{nonce}", bucket
        # Every count exactly as backed up, compared while nothing runs: measured on a stack that
        # merely runs, Temporal moves its own tables within seconds of its start (visibility_tasks
        # went from 2 to 0 in under half a minute), so the comparison belongs before phase two.
        manifest = (backup_dir / "manifest").read_text(encoding="ascii").splitlines()
        for line in manifest:
            if line.startswith("TABLE "):
                _, db, table, count = line.split()
                schema, name = table.split(".", 1)
                got = dst.psql(db, f'SELECT count(*) FROM "{schema}"."{name}"').strip()
                assert got == count, (db, table, got, count)
            if line.startswith("OBJECTS "):
                _, bucket, count = line.split()
                assert buckets[bucket][1] == int(count), bucket
        # and then the second phase, on the restored data: Temporal's jobs succeed on it
        dst.boot_two()
        opened = restored_env.read_text(encoding="ascii").splitlines()
        assert f"KROKER_BACKUP_PROBE={probe}" in opened
        report = restored.stdout + restored.stderr
        assert "POSTGRES_PASSWORD" in report
        for value in (*source.passwords.values(), *dst.passwords.values()):
            assert value not in report


@pytest.mark.docker
@DOCKER_ROW
def test_d03_restore_refuses_a_writer_and_an_unknown_dump_and_fails_a_changed_one(
    root, source, source_set
):
    backup_dir = set_of(source_set)
    with stack(root, "d03dst", pair=(source.cert, source.key)) as dst:
        dst.boot_one()
        dst.boot_two()
        writer = script_run(
            "restore.sh", dst, str(backup_dir), KROKER_RESTORED_ENV=str(root / "d03-a.env")
        )
        text = writer.stdout + writer.stderr
        assert writer.returncode == 2 and "temporal" in text, text
        dst.compose("stop", "temporal")
        ghost = root / "d03-ghost"
        shutil.copytree(backup_dir, ghost)
        shutil.copyfile(
            ghost / "databases" / "kroker_data.dump", ghost / "databases" / "ghost.dump"
        )
        resum(ghost)
        unknown = script_run(
            "restore.sh", dst, str(ghost), KROKER_RESTORED_ENV=str(root / "d03-b.env")
        )
        text = unknown.stdout + unknown.stderr
        assert unknown.returncode == 2 and "ghost" in text, text
        changed = root / "d03-changed"
        shutil.copytree(backup_dir, changed)
        with (changed / "databases" / "kroker_data.dump").open("ab") as dump:
            dump.write(b"!")
        bad = script_run(
            "restore.sh", dst, str(changed), KROKER_RESTORED_ENV=str(root / "d03-c.env")
        )
        text = bad.stdout + bad.stderr
        assert bad.returncode == 1 and "checksum" in text.lower(), text
        table = dst.psql("kroker_data", "SELECT to_regclass('public.backup_probe')")
        assert table.strip() == "", table


@pytest.mark.docker
@DOCKER_ROW
def test_d04_backup_stops_a_running_writer_and_starts_it_again_unless_told_not_to(root, source):
    with stack(root, "d04", pair=(source.cert, source.key)) as st:
        st.boot_one()
        st.boot_two()
        first = script_run("backup.sh", st, str(root / "d04-a"))
        assert first.returncode == 0, first.stderr
        manifest = (set_of(first) / "manifest").read_text(encoding="ascii").splitlines()
        assert "WRITERS_STOPPED=temporal" in manifest
        assert st.running("temporal"), "temporal was not started again after the backup"
        second = script_run("backup.sh", st, str(root / "d04-b"), "--leave-stopped")
        assert second.returncode == 0, second.stderr
        manifest = (set_of(second) / "manifest").read_text(encoding="ascii").splitlines()
        assert "WRITERS_STOPPED=temporal" in manifest
        assert not st.running("temporal"), "--leave-stopped started temporal again"


@pytest.mark.docker
@DOCKER_ROW
def test_d05_no_password_appears_in_the_output_of_backup_or_restore(root, source, source_set):
    with stack(root, "d05dst", pair=(source.cert, source.key)) as dst:
        dst.boot_one()
        restored = script_run(
            "restore.sh", dst, str(set_of(source_set)), KROKER_RESTORED_ENV=str(root / "d05.env")
        )
        assert restored.returncode == 0, restored.stderr
        outputs = "".join(part.stdout + part.stderr for part in (source_set, restored))
        for value in (*source.passwords.values(), *dst.passwords.values()):
            assert value not in outputs


# --- the implementer's rows for the findings of the reviewer's round 1 (T116): h13, d06 -------


def test_h13_no_command_that_talks_to_the_stack_feeds_a_loop_or_a_filter():
    # POSIX sh takes the status of a pipeline from its last command: a count that failed inside
    # a pipe into `while read` was silent, and the backup completed without its TABLE lines (the
    # reviewer's round 1). A command that talks to the stack is captured, and its status checked,
    # before anything is done with what it printed.
    for name in ("backup.sh", "restore.sh"):
        text = script_text(name).replace("\\\n", " ")  # continued lines joined
        assert not re.search(r"compose run .*\|\s*(while|sort|grep|awk|tr|sed)\b", text), name
        # a pipe with none beside it: the "||" of a checked capture is the idiom, not the defect
        assert not re.search(r"\$\(table_lines [^\n]*(?<!\|)\|(?!\|)", text), name


@pytest.mark.docker
@DOCKER_ROW
def test_d06_a_relative_destination_is_taken_from_the_callers_directory(root, source):
    require_scripts()
    with stack(root, "d06", pair=(source.cert, source.key)) as st:
        st.boot_one()
        done = subprocess.run(
            ["sh", str(script("backup.sh")), "rel-sets"], cwd=str(root), env=script_env(st),
            capture_output=True, text=True, timeout=1800, check=False,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr
        assert (set_of(done) / "BACKUP_COMPLETE").is_file()
        assert set_of(done).parent == root / "rel-sets", done.stdout
