"""027 T117 (stage BE-1): one install and one upgrade command, and the runbook for them.

The contract is .workspace/tmp/be1-executor/t117/contract.md. Round A (qa-happy): the accessors
and h01-h12, RED before anything is implemented. Nothing here needs Docker. Round B appends.
"""

from __future__ import annotations

import asyncio
import importlib
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPOSE = REPO_ROOT / "docker-compose.prod.yml"
RUNBOOK = REPO_ROOT / "docs/operations/production.md"
SCRIPTS = ("install.sh", "upgrade.sh")
HINDSIGHT_DIGEST = "34ffcd7ab1e06e132362f6835853e09e151da85bd8ea7501fdc98c71a604870e"
OLD_HINDSIGHT_DIGEST = "411820087fd3a34fa71ecbc9ca049d1f38cec0426148c801b886c07d580703d5"
PLACEHOLDER_KEYS = ("ZAI_API_KEY", "EXA_API_KEY", "ANTHROPIC_API_KEY")
SECRET = r"(?i)password=(?![$\"])\S"
# What a refusal may need before it reaches Docker: the basic tools, but no docker.
BASIC_TOOLS = (
    "sh", "cat", "dirname", "basename", "mkdir", "rm", "cp", "mv", "ls", "tr", "sed", "grep",
    "stat", "id", "env", "test", "touch", "head", "tail", "wc", "date", "sha256sum",
)  # fmt: skip


def need(path: Path) -> Path:
    assert path.is_file(), f"missing: {path.relative_to(REPO_ROOT)}"
    return path


def script(name: str) -> Path:
    return need(REPO_ROOT / "deploy/scripts" / name)


def script_text(name: str) -> str:
    return script(name).read_text(encoding="utf-8")


def unit(name: str) -> str:
    return need(REPO_ROOT / "deploy/systemd" / name).read_text(encoding="utf-8")


def compose_spec() -> str:
    return need(COMPOSE).read_text(encoding="utf-8")


def example() -> str:
    return need(REPO_ROOT / ".env.prod.example").read_text(encoding="utf-8")


def runbook() -> str:
    return need(RUNBOOK).read_text(encoding="utf-8")


def base_env(**overrides: str | None) -> dict[str, str]:
    """The environment without the developer's KROKER_ variables, plus the row's; None removes."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("KROKER_")}
    env.update({key: value for key, value in overrides.items() if value is not None})
    return env


def run(name: str, *args: str, env: dict[str, str] | None = None, timeout: int = 120):
    """The script started with sh, in the repository root (its mode is h01's business)."""
    return subprocess.run(
        ["/bin/sh", str(script(name)), *args],
        cwd=REPO_ROOT,
        env=env if env is not None else base_env(),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _placeholder(key: str) -> str:
    """No quote, backslash or dollar; at least eight characters."""
    return f"placeholder-{key.lower().replace('_', '-')}-0123"


def env_file(directory: Path, **overrides: str) -> Path:
    """A copy of .env.prod.example named .env.prod: empty variables get placeholders, and the
    three model keys are added (the example does not list them yet)."""
    directory.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    seen: set[str] = set()
    for line in example().splitlines():
        match = re.fullmatch(r"([A-Z][A-Z0-9_]*)=(.*)", line)
        if match is None:
            lines.append(line)
            continue
        key, value = match.groups()
        seen.add(key)
        value = overrides.get(key, _placeholder(key) if value == "" else value)
        lines.append(f"{key}={value}")
    for key in (*PLACEHOLDER_KEYS, *overrides):
        if key not in seen:
            seen.add(key)
            lines.append(f"{key}={overrides.get(key, _placeholder(key))}")
    path = directory / ".env.prod"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def path_without_docker(tmp_path: Path) -> str:
    """A PATH that holds the basic tools and no docker: the refusal of a missing Docker."""
    bin_dir = tmp_path / "nodocker-bin"
    bin_dir.mkdir()
    for tool in BASIC_TOOLS:
        found = shutil.which(tool)
        if found is not None:
            (bin_dir / tool).symlink_to(found)
    return str(bin_dir)


def docker_stub(tmp_path: Path) -> str:
    """A PATH whose docker answers 0: only for the refusal ordered after the Docker checks."""
    bin_dir = tmp_path / "stub-bin"
    bin_dir.mkdir()
    stub = bin_dir / "docker"
    stub.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
    stub.chmod(0o755)
    return f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"


def recipient(tmp_path: Path) -> Path:
    """A scratch certificate: the refusals come before anything reads it."""
    path = tmp_path / "recipient.crt"
    path.write_text("placeholder: no row reads it before its own refusal\n", encoding="ascii")
    return path


def install_env(
    tmp_path: Path, file_values: dict[str, str] | None = None, **changes: str | None
) -> dict[str, str]:
    """install.sh's environment with every precondition met."""
    return base_env(
        **{
            "KROKER_ENV_FILE": str(env_file(tmp_path / "inst", **(file_values or {}))),
            "KROKER_COMPOSE_FILE": str(COMPOSE),
            **changes,
        }
    )


def upgrade_env(tmp_path: Path, **changes: str | None) -> dict[str, str]:
    """upgrade.sh's environment with every precondition met."""
    return base_env(
        **{
            "KROKER_ENV_FILE": str(env_file(tmp_path / "inst")),
            "KROKER_COMPOSE_FILE": str(COMPOSE),
            "KROKER_BACKUP_DIR": str(tmp_path / "bk"),
            "KROKER_BACKUP_RECIPIENT_CERT": str(recipient(tmp_path)),
            **changes,
        }
    )


def test_h01_the_two_scripts_are_mode_755_posix_sh_with_set_eu_and_ascii():
    for name in SCRIPTS:
        path = script(name)
        # The executable bit, not the exact mode 0755: git tracks only that bit and recreates a
        # file as 0777 & ~umask, so under umask 002 a checkout gives 0775 (027 T117, by ruling).
        assert stat.S_IMODE(path.stat().st_mode) & 0o111 == 0o111, (name, oct(path.stat().st_mode))
        text = script_text(name)
        assert text.startswith("#!/bin/sh\n") and "\nset -eu\n" in text, name
        assert text.isascii(), name
        done = subprocess.run(["/bin/sh", "-n", str(path)], capture_output=True, check=False)
        assert done.returncode == 0, (name, done.stderr)


def test_h02_no_literal_secret_in_the_scripts_the_runbook_or_the_example():
    for text in (script_text("install.sh"), script_text("upgrade.sh"), runbook(), example()):
        assert not re.search(SECRET, text) and "--password" not in text, "a secret is written"
        assert text.isascii()


def test_h03_usage_help_and_refusals_of_the_arguments():
    for name in SCRIPTS:
        done = run(name, "--help")
        assert done.returncode == 0, (name, done.stderr)
        assert f"usage: {name}" in done.stdout, name
        done = run(name, "--bogus")
        assert done.returncode == 2 and "--bogus" in done.stdout + done.stderr, name
        done = run(name, "--build", "--no-pull")
        assert done.returncode == 2, (name, done.stderr)
    for args, named in (
        (("--profile", "dev"), "docker compose up -d"),
        (("--profile", "idp"), "T407"),
        (("--profile", "staging"), "staging"),
        (("--backup-dir", "x"), "--backup-dir"),
    ):
        done = run("install.sh", *args)
        assert done.returncode == 2, (args, done.stderr)
        assert named in done.stdout + done.stderr, (args, named)


def test_h04_install_refuses_before_docker_one_precondition_at_a_time(tmp_path):
    absent = tmp_path / "absent"
    other = tmp_path / "other"
    other.mkdir()
    (other / "prod.env").write_text(
        env_file(tmp_path / "copy-src").read_text(encoding="utf-8"), encoding="utf-8"
    )
    # Each case its own install directory: every install_env() writes the environment file, and
    # five cases sharing one directory had the fifth's setup refill the fourth's empty password
    # before the fourth ran (the contract, section 11).
    cases = [
        (
            install_env(tmp_path / "c1", KROKER_ENV_FILE=str(absent / ".env.prod")),
            "c1",
            "KROKER_ENV_FILE",
        ),
        (install_env(tmp_path / "c2", KROKER_ENV_FILE=str(other / "prod.env")), "c2", ".env.prod"),
        (
            install_env(tmp_path / "c3", KROKER_COMPOSE_FILE=str(absent / "c.yml")),
            "c3",
            "KROKER_COMPOSE_FILE",
        ),
        (
            install_env(tmp_path / "c4", file_values={"POSTGRES_PASSWORD": ""}),
            "c4",
            "POSTGRES_PASSWORD",
        ),
        (install_env(tmp_path / "c5", PATH=path_without_docker(tmp_path)), "c5", "docker"),
        # A key the COMPOSE references is this check's, not the doctor's row's: that row judges
        # the agent registry alone and never looks at Hindsight's key (the reviewer's round 1).
        (
            install_env(tmp_path / "c6", file_values={"HINDSIGHT_API_LLM_API_KEY": ""}),
            "c6",
            "HINDSIGHT_API_LLM_API_KEY",
        ),
    ]
    for env, home, named in cases:
        done = run("install.sh", env=env)
        text = done.stdout + done.stderr
        assert done.returncode == 2, (named, text)
        assert named in text or named.lower() in text.lower(), named
        assert _placeholder("KROKER_LOGIN_PASSWORD_CONTROL") not in text, named
        assert sorted(os.listdir(tmp_path / home / "inst")) == [".env.prod"], named


def test_h05_upgrade_refuses_before_docker_one_precondition_at_a_time(tmp_path):
    absent, cert, wait = tmp_path / "absent", "KROKER_BACKUP_RECIPIENT_CERT", "KROKER_WAIT_TIMEOUT"
    cases = [
        (upgrade_env(tmp_path, KROKER_BACKUP_DIR=None), "KROKER_BACKUP_DIR"),
        (upgrade_env(tmp_path, **{cert: None}), cert),
        (upgrade_env(tmp_path, **{cert: str(absent / "c.crt")}), cert),
        (upgrade_env(tmp_path, KROKER_ENV_FILE=str(absent / ".env.prod")), "KROKER_ENV_FILE"),
        (upgrade_env(tmp_path, PATH=docker_stub(tmp_path), **{wait: "soon"}), wait),
    ]
    for env, named in cases:
        done = run("upgrade.sh", env=env)
        assert done.returncode == 2, (named, done.stdout, done.stderr)
        assert named in done.stdout + done.stderr, named


def test_h06_install_units_writes_the_three_files_and_prints_three_sudo_commands(tmp_path):
    inst = tmp_path / "inst"
    env_file(inst)
    (inst / "deploy").symlink_to(REPO_ROOT / "deploy")
    cert = recipient(tmp_path)
    env = base_env(
        KROKER_ENV_FILE=str(inst / ".env.prod"),
        KROKER_COMPOSE_FILE=str(COMPOSE),
        KROKER_BACKUP_RECIPIENT_CERT=str(cert),
    )
    out = tmp_path / "units"
    done = run("install.sh", "units", str(out), "--backup-dir", str(tmp_path / "bk"), env=env)
    assert done.returncode == 0, done.stderr
    service = (out / "kroker-backup.service").read_text(encoding="utf-8").splitlines()
    repo_service = unit("kroker-backup.service").splitlines()
    assert len(service) == len(repo_service)
    changed = [new for new, old in zip(service, repo_service, strict=True) if new != old]
    assert len(changed) == 2, changed
    assert any(line.startswith("WorkingDirectory=") for line in changed), changed
    assert any(line.startswith("ExecStart=") and "backup.sh" in line for line in changed), changed
    assert (out / "kroker-backup.timer").read_bytes() == (
        REPO_ROOT / "deploy/systemd/kroker-backup.timer"
    ).read_bytes()
    backup_env = out / "backup.env"
    assert stat.S_IMODE(backup_env.stat().st_mode) == 0o600
    assert f"KROKER_BACKUP_RECIPIENT_CERT={cert}" in backup_env.read_text(encoding="utf-8")
    sudo = [line for line in done.stdout.splitlines() if line.startswith("sudo ")]
    assert len(sudo) == 3, sudo
    env.pop("KROKER_BACKUP_RECIPIENT_CERT")
    bare = run("install.sh", "units", str(tmp_path / "units2"), env=env)
    text = bare.stdout + bare.stderr
    assert bare.returncode == 2 and ("KROKER_BACKUP_DIR" in text or "--backup-dir" in text), text


def test_h07_the_worker_harness_mounts_two_named_volumes_and_no_subpath():
    text = compose_spec()
    spec = yaml.safe_load(text)
    mounts = []
    for volume in spec["services"]["worker-harness"]["volumes"]:
        if isinstance(volume, str):
            mounts.append(tuple(volume.split(":")[:2]))
        else:
            mounts.append((volume.get("source"), volume.get("target")))
    assert ("harness-sessions-claude", "/root/.claude") in mounts, mounts
    assert ("harness-sessions-opencode", "/root/.local/share/opencode/storage") in mounts, mounts
    assert {"harness-sessions-claude", "harness-sessions-opencode"} <= set(spec["volumes"])
    assert "subpath" not in text


def test_h08_the_hindsight_digest_is_the_one_the_dev_stack_runs():
    text = compose_spec()
    image = yaml.safe_load(text)["services"]["hindsight"]["image"]
    assert image == f"ghcr.io/vectorize-io/hindsight@sha256:{HINDSIGHT_DIGEST}", image
    assert OLD_HINDSIGHT_DIGEST not in text
    pins = (REPO_ROOT / "tests/platform/test_compose_prod.py").read_text(encoding="utf-8")
    assert HINDSIGHT_DIGEST in pins and OLD_HINDSIGHT_DIGEST not in pins


def test_h09_the_example_names_the_model_keys_as_empty_variables_and_the_file_name():
    text = example()
    for key in PLACEHOLDER_KEYS:
        assert re.search(rf"(?m)^{key}=$", text), key
    assert any(line.startswith("#") and ".env.prod" in line for line in text.splitlines())


def test_h10_the_runbook_is_in_the_nav_names_the_commands_and_its_links_resolve():
    text = runbook()
    mkdocs = (REPO_ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    block = mkdocs.split("  - Operations:", 1)[1].split("  - Benchmark:", 1)[0]
    assert "- Production: operations/production.md" in block
    for word in ("install.sh", "upgrade.sh", "--no-pull", "--build"):
        assert word in text, word
    for profile in ("dev", "prod", "idp"):
        assert re.search(rf"\b{profile}\b", text), profile
    prose = re.sub(r"(?s)```.*?```", "", text)
    for target in re.findall(r"\]\(([^)\s]+)\)", prose):
        if re.match(r"[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            continue
        resolved = (REPO_ROOT / "docs/operations" / target.split("#", 1)[0]).resolve()
        assert resolved.exists(), f"broken link: {target}"
    lines = script_text("backup.sh").splitlines()
    assert len(lines) >= 24 and "the four worker volumes" in lines[23], "backup.sh:24"


class _StartClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def start_workflow(self, _wf: Any, arg: Any, **kw: Any) -> str:
        self.calls.append({"arg": arg, **kw})
        return "handle"


def _quiet(*_a: object, **_k: object) -> None:
    return None


_NOOP = SimpleNamespace(put=_quiet, put_pointer=_quiet, put_registry=lambda *_a, **_k: "r" * 8)


def _run_input(cfg: Any) -> Any:
    graph = SimpleNamespace(content_sha=lambda: "g", document_sha=lambda: "d")
    return SimpleNamespace(graph=graph, roles={}, cfg=cfg)


async def _start(client: _StartClient, run_input: Any, task_queue: str) -> None:
    from sdlc.graph.start import start_graph_run

    await start_graph_run(
        client, object(), run_input, id="wf-t117", task_queue=task_queue, store=_NOOP
    )


def test_h11_a_demo_run_is_not_stamped_with_the_harness_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pools = importlib.import_module("sdlc.pools")
    asked: list[tuple[object, str]] = []

    async def recorder(client: object, queue: str) -> None:
        asked.append((client, queue))

    monkeypatch.setattr(pools, "require_harness_poller", recorder, raising=True)
    monkeypatch.setenv("KROKER_HARNESS_QUEUE", "ai-sdlc-harness")
    demo_cfg = SimpleNamespace(light_queue=None, harness_queue=None)
    demo_client = _StartClient()
    asyncio.run(_start(demo_client, _run_input(demo_cfg), "kroker-demo-x"))
    assert asked == [], "a demo run asked for the harness poller"
    assert demo_cfg.harness_queue is None
    assert demo_client.calls[0]["task_queue"] == "kroker-demo-x"
    real_cfg = SimpleNamespace(light_queue=None, harness_queue=None)
    asyncio.run(_start(_StartClient(), _run_input(real_cfg), "ai-sdlc"))
    assert [queue for _, queue in asked] == ["ai-sdlc-harness"]
    assert real_cfg.harness_queue == "ai-sdlc-harness"


def test_h12_both_scripts_wait_on_up_and_upgrade_restarts_by_docker_start():
    # An invocation of `up` is a line that calls it through the compose function. It names no
    # service and it waits: everything after `up -d`, up to the first redirection, is one of the
    # fixed flags. A message may quote `docker compose up -d` for the operator; it is no
    # invocation (the contract, section 11).
    call = re.compile(r"(?m)^\s*(?:if ! )?compose up -d(?P<rest>[^\n]*)")
    allowed = {"--no-build", "--pull", "never", "--wait", "--wait-timeout", '"$WAIT"'}
    for name in SCRIPTS:
        text = script_text(name)
        assert not re.search(r"\bcompose\s+start\b", text), name
        calls = list(call.finditer(text))
        assert calls, (name, "no invocation of up was found")
        for found in calls:
            command = found.group("rest").split(">", 1)[0]
            assert set(command.split()) <= allowed, (name, found.group(0))
    assert "docker start" in script_text("upgrade.sh")


def test_h13_no_removal_of_the_rollback_tag_can_end_the_upgrade_unsaid():
    # Under `set -e` a failing last command of an `&&` list ends the script. The removal of the
    # rollback tag precedes a refusal that explains itself: it must never be that command, or
    # the script exits 1 and says nothing (the reviewer's round 1, NIT).
    lines = [line for line in script_text("upgrade.sh").splitlines() if "docker image rm" in line]
    assert lines, "upgrade.sh no longer removes a rollback tag: this row is stale"
    assert all(line.rstrip().endswith("|| true") for line in lines), lines


# --- Round B (qa-chaos, T117): d01-d07 with Docker, c01-c03 fast ----------------------------
# Round B's imports sit here, after Round A's block: each is E402 on purpose (nothing above moves).
import socket  # noqa: E402
import time  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from dataclasses import dataclass  # noqa: E402

LONG = (
    "postgres",
    "temporal",
    "rustfs",
    "hindsight",
    "worker-core",
    "worker-harness",
    "edge",
    "sandbox-egress",  # 027 T208
)
WRITERS = ("temporal", "hindsight", "worker-core", "worker-harness")
PG_IMAGE = "pgvector/pgvector:1.0.0-pg16"
REPO_IMAGE = "ghcr.io/kit-kroker/kroker-worker"
TAG = f"kroker-test-t117-{os.getpid()}"
IMAGE = f"{REPO_IMAGE}:{TAG}"
EGRESS = f"ghcr.io/kit-kroker/kroker-sandbox-egress:{TAG}"  # 027 T208, built from this tree
DSN = (
    "postgresql://postgres@postgres:5432/kroker_control?sslmode=verify-full"
    "&sslrootcert=/pki/ca.crt&sslcert=/pki/admin/admin.crt&sslkey=/pki/admin/admin.key"
)
ROLLBACK = re.compile(r"upgrade: the previous image is kept as (\S+)")
SECRET_VALUE = re.compile(r"(?m)^([A-Z0-9_]*(?:PASSWORD|SECRET_KEY|ACCESS_KEY)[A-Z0-9_]*)=(.+)$")
PROJECTS: list[str] = []
TAGS: list[str] = []
DOCKER_ROW = pytest.mark.skipif(shutil.which("docker") is None, reason="needs docker")


def docker(*args: str, timeout: int = 900) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args], env=base_env(), capture_output=True, text=True, timeout=timeout,
        check=False,
    )  # fmt: skip


def wait_for(ready, what: str, seconds: int = 240) -> None:
    deadline = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > deadline:
            pytest.fail(f"{what} was not ready after {seconds}s")
        time.sleep(2)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def ensure_cert(root: Path) -> Path:
    """T116's recipient certificate, made in the postgres image and given to the user."""
    pair = root / "pair"
    cert = pair / "recipient.crt"
    if not cert.exists():
        pair.mkdir(parents=True, exist_ok=True)
        body = (
            "openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 2 "
            "-subj /CN=kroker-test-t117 -keyout /pair/recipient.key -out /pair/recipient.crt"
            f" && chown {os.getuid()}:{os.getgid()} /pair/recipient.crt /pair/recipient.key"
        )
        done = docker(
            "run", "--rm", "--pull", "never", "-v", f"{pair}:/pair", "--entrypoint", "sh",
            PG_IMAGE, "-c", body,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr
    return cert


@dataclass
class Install:
    """One install directory and its compose project: the one the scripts act on."""

    project: str
    dir: Path
    env: Path
    cert: Path
    backup: Path

    def compose(self, *args: str, timeout: int = 900) -> subprocess.CompletedProcess[str]:
        cmd = [
            "docker", "compose", "-p", self.project, "--project-directory", str(self.dir),
            "--env-file", str(self.env), "-f", str(COMPOSE), *args,
        ]  # fmt: skip
        return subprocess.run(
            cmd, cwd=REPO_ROOT, env=base_env(), capture_output=True, text=True, timeout=timeout,
            check=False,
        )  # fmt: skip

    def run(self, name: str, *args: str, **changes: str | None):
        """A script against this stack; a rollback tag it names is kept for the cleanup."""
        env = base_env(
            KROKER_ENV_FILE=str(self.env),
            KROKER_COMPOSE_FILE=str(COMPOSE),
            KROKER_COMPOSE_PROJECT=self.project,
            KROKER_BACKUP_DIR=str(self.backup),
            KROKER_BACKUP_RECIPIENT_CERT=str(self.cert),
            **changes,
        )
        done = run(name, *args, env=env, timeout=1800)
        TAGS.extend(ROLLBACK.findall(done.stdout))
        # 027 T208: the egress proxy's image is kept the same way, and is cleaned up the same way
        TAGS.extend(re.findall(r"the egress proxy image is kept as (\S+)", done.stdout))
        return done

    def containers(self) -> dict[str, dict[str, str]]:
        """Per service: container id, state, exit code, health and image id, one-shots included.

        `.ID`, never `.Id`: a template that names `.Id` (a key of the JSON alone) is executed
        over the decoded JSON, where a one-shot's absent `State.Health` is an error; the seven
        one-shots then came back as nothing and this helper saw seven containers (measured,
        Docker 29.10.1). `.ID` is the typed field, over which an absent health is simply none.
        """
        ids = self.compose("ps", "-a", "-q").stdout.split()
        if not ids:
            return {}
        fmt = (
            '{{.ID}} {{index .Config.Labels "com.docker.compose.service"}} {{.State.Status}} '
            "{{.State.ExitCode}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none"
            "{{end}} {{.Image}}"
        )
        inspected = docker("inspect", "-f", fmt, *ids)
        assert inspected.returncode == 0, inspected.stderr[-600:]
        rows = inspected.stdout.splitlines()
        assert len(rows) == len(ids), (len(rows), len(ids))
        return {
            service: {"id": cid, "state": state, "exit": code, "health": health, "image": image}
            for cid, service, state, code, health, image in (r.split() for r in rows)
        }

    def sql(self, sql: str) -> str:
        done = self.compose(
            "exec", "-T", "postgres", "psql", DSN, "-X", "-v", "ON_ERROR_STOP=1", "-At",
            "-c", sql,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def ledger(self) -> str:
        return self.sql("SELECT checksum FROM kroker_migration.ledger WHERE version = 1")

    def set_ledger(self, checksum: str) -> None:
        escaped = checksum.replace("'", "''")
        self.sql(f"UPDATE kroker_migration.ledger SET checksum='{escaped}' WHERE version = 1")

    def down(self) -> None:
        self.compose("down", "-v", "--remove-orphans", timeout=900)


def make_install(root: Path, name: str) -> Install:
    """An install directory of its own: .env.prod, the deploy link, free ports, the tag."""
    directory = root / name
    directory.mkdir()
    (directory / "deploy").symlink_to(REPO_ROOT / "deploy")
    project = f"kroker-test-t117-{os.getpid()}-{name}"
    env = env_file(
        directory,
        KROKER_IMAGE_TAG=TAG,
        KROKER_HTTP_PORT=str(free_port()),
        KROKER_HTTPS_PORT=str(free_port()),
        HINDSIGHT_API_LLM_API_KEY=_placeholder("HINDSIGHT_API_LLM_API_KEY"),
        # 027 T208: the engine names the sandboxes' network after the project, and the workers
        # are told it by this variable (a worker told another name refuses every sandbox)
        KROKER_SANDBOX_EGRESS_NETWORK=f"{project}_kroker-sandbox",
    )
    PROJECTS.append(project)
    return Install(project, directory, env, ensure_cert(root), root / f"bk-{name}")


def writers_healthy(inst: Install) -> bool:
    found = inst.containers()
    return all(
        found.get(s, {}).get("state") == "running" and found[s].get("health") == "healthy"
        for s in WRITERS
        if s in found
    ) and all(s in found for s in WRITERS)


def leaked(text: str, env: Path) -> list[str]:
    """The values of the environment file's secrets that a text carries (none may)."""
    values = [match.group(2) for match in SECRET_VALUE.finditer(env.read_text(encoding="utf-8"))]
    return [value for value in values if value in text]


@pytest.fixture(scope="module", autouse=True)
def _no_leaked_stack() -> Iterator[None]:
    """T108's guard, and the cleanup of every image tag the rows made or the scripts named."""
    yield
    for project in PROJECTS:
        label = f"label=com.docker.compose.project={project}"
        listed = docker("volume", "ls", "-q", "--filter", label).stdout.split()
        if listed:
            docker("volume", "rm", "-f", *listed)
            pytest.fail(f"volume outlived its stack {project}: {listed}")
    for tag in dict.fromkeys(TAGS):
        docker("image", "rm", "-f", tag)


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("t117-round-b")


@pytest.fixture(scope="module")
def image() -> str:
    """The kroker image of this tree, built once; no Docker row runs without it."""
    script("install.sh")
    script("upgrade.sh")
    TAGS.append(IMAGE)
    done = subprocess.run(
        ["docker", "build", "-q", "--target", "runtime", "-t", IMAGE, str(REPO_ROOT)],
        capture_output=True, text=True, timeout=3600, check=False,
    )  # fmt: skip
    if done.returncode != 0:
        pytest.skip(f"cannot build {IMAGE}: {done.stderr[-400:]}")
    # 027 T208: --no-pull needs the egress proxy's image on the host too; it is built from this tree
    TAGS.append(EGRESS)
    built = subprocess.run(
        ["docker", "build", "-q", "-t", EGRESS, str(REPO_ROOT / "deploy/sandbox/egress")],
        capture_output=True, text=True, timeout=1800, check=False,
    )  # fmt: skip
    if built.returncode != 0:
        pytest.skip(f"cannot build {EGRESS}: {built.stderr[-400:]}")
    return IMAGE


@pytest.fixture(scope="module")
def shared(root: Path, image: str) -> Iterator[Install]:
    """The stack the rows d03-d07 share: one install, up once, with --wait."""
    inst = make_install(root, "shared")
    try:
        done = inst.compose(
            "up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "600",
            timeout=1500,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr[-3000:]
        yield inst
    finally:
        inst.down()


def units_env(tmp_path: Path) -> dict[str, str]:
    inst = tmp_path / "inst"
    env_file(inst)
    (inst / "deploy").symlink_to(REPO_ROOT / "deploy")
    return base_env(KROKER_ENV_FILE=str(inst / ".env.prod"), KROKER_COMPOSE_FILE=str(COMPOSE))


# c01-c03: the fast rows (no Docker) --------------------------------------------------------


def test_c01_units_needs_a_dir_refuses_a_space_and_needs_no_docker(tmp_path):
    script("install.sh")
    env = units_env(tmp_path)
    bare = run("install.sh", "units", env=env)
    assert bare.returncode == 2 and "DIR" in bare.stdout + bare.stderr, bare.stderr
    spaced = run(
        "install.sh",
        "units",
        str(tmp_path / "a b"),
        "--backup-dir",
        str(tmp_path / "bk"),
        env=env,
    )
    assert spaced.returncode == 2, spaced.stderr
    out = tmp_path / "units"
    nodocker = {**env, "PATH": path_without_docker(tmp_path)}
    done = run("install.sh", "units", str(out), "--backup-dir", str(tmp_path / "bk"), env=nodocker)
    assert done.returncode == 0, done.stderr
    assert (out / "kroker-backup.service").is_file()


def test_c02_upgrade_names_an_unknown_flag_after_a_correct_one(tmp_path):
    script("upgrade.sh")
    done = run("upgrade.sh", "--no-pull", "--bogus", env=upgrade_env(tmp_path))
    assert done.returncode == 2, done.stderr
    assert "--bogus" in done.stdout + done.stderr


def test_c03_a_wait_timeout_that_is_not_a_whole_number_is_refused_by_both(tmp_path):
    stub = docker_stub(tmp_path)
    for value in ("600s", "0"):
        done = run("install.sh", env=install_env(tmp_path, PATH=stub, KROKER_WAIT_TIMEOUT=value))
        assert done.returncode == 2, (value, done.stderr)
        assert "KROKER_WAIT_TIMEOUT" in done.stdout + done.stderr, value
        done = run("upgrade.sh", env=upgrade_env(tmp_path, PATH=stub, KROKER_WAIT_TIMEOUT=value))
        assert done.returncode == 2, (value, done.stderr)
        assert "KROKER_WAIT_TIMEOUT" in done.stdout + done.stderr, value


# d01-d07: the Docker rows (each fails on its first missing name, before anything starts) ---


@pytest.mark.docker
@DOCKER_ROW
def test_d01_install_from_nothing_reaches_healthy_and_a_second_run_changes_nothing(root, image):
    script("install.sh")
    inst = make_install(root, "d01")
    try:
        first = inst.run("install.sh", "--no-pull")
        assert first.returncode == 0, (first.stdout + first.stderr)[-3000:]
        lines = first.stdout.splitlines()
        assert lines[-1] == "install: OK", lines[-1]
        for service in LONG:
            assert f"install: {service}: running healthy" in lines, service
        assert "outcome: deployed:" in first.stdout
        ids = inst.containers()
        assert len(ids) == 15, sorted(ids)
        second = inst.run("install.sh", "--no-pull")
        assert second.returncode == 0, second.stderr[-2000:]
        assert "already installed and healthy" in second.stdout
        again = inst.containers()
        assert {s: c["id"] for s, c in again.items()} == {s: c["id"] for s, c in ids.items()}
    finally:
        inst.down()


@pytest.mark.docker
@DOCKER_ROW
def test_d04_a_failed_migration_leaves_the_writers_and_the_ledger_as_they_were(shared, image):
    script("upgrade.sh")
    true_sum = shared.ledger()
    before = shared.containers()
    try:
        shared.set_ledger("probe-poison")
        done = shared.run("upgrade.sh", "--no-pull", "--no-smoke")
        out = done.stdout + done.stderr
        assert done.returncode == 1, out[-3000:]
        assert "was changed after it was applied" in out
        wait_for(lambda: writers_healthy(shared), "the writers", 240)
        after = shared.containers()
        for service in WRITERS:
            assert after[service]["id"] == before[service]["id"], service
            assert after[service]["image"] == before[service]["image"], service
        assert shared.ledger() == "probe-poison"
        assert not (shared.backup / ".upgrade.lock").exists()
    finally:
        shared.set_ledger(true_sum)


@pytest.mark.docker
@DOCKER_ROW
def test_d02_a_missing_provider_key_stops_install_before_anything_starts(root, image):
    script("install.sh")
    inst = make_install(root, "d02")
    try:
        text = inst.env.read_text(encoding="utf-8")
        inst.env.write_text(re.sub(r"(?m)^EXA_API_KEY=.*\n", "", text), encoding="utf-8")
        done = inst.run("install.sh", "--no-pull")
        out = done.stdout + done.stderr
        assert done.returncode == 1 and "EXA_API_KEY" in out, out[-2000:]
        assert inst.containers() == {}
        label = f"label=com.docker.compose.project={inst.project}"
        assert docker("volume", "ls", "-q", "--filter", label).stdout.strip() == ""
    finally:
        inst.down()


@pytest.mark.docker
@DOCKER_ROW
def test_d03_an_upgrade_on_the_same_image_keeps_the_writers_and_names_its_rollback(shared, image):
    script("upgrade.sh")
    before = shared.containers()
    done = shared.run("upgrade.sh", "--no-pull")
    out = done.stdout + done.stderr
    assert done.returncode == 0, out[-3000:]
    assert done.stdout.splitlines()[-1] == "upgrade: OK"
    assert any((p / "BACKUP_COMPLETE").is_file() for p in shared.backup.iterdir() if p.is_dir())
    assert writers_healthy(shared)
    after = shared.containers()
    for service in WRITERS:
        assert after[service]["id"] == before[service]["id"], service
    rollback = ROLLBACK.search(done.stdout)
    assert rollback is not None, done.stdout
    assert re.fullmatch(rf"{REPO_IMAGE}:rollback-\d{{8}}T\d{{6}}Z", rollback.group(1))
    kept = docker("image", "inspect", "-f", "{{.Id}}", rollback.group(1)).stdout.strip()
    assert kept == after["worker-core"]["image"]
    assert not (shared.backup / ".upgrade.lock").exists()
    assert leaked(out, shared.env) == []


@pytest.mark.docker
@DOCKER_ROW
def test_d05_a_version_tag_upgrade_moves_five_containers_and_its_printed_rollback_works(
    shared, image
):
    script("upgrade.sh")
    new = f"{IMAGE}-new"
    TAGS.append(new)
    # the proxy's image follows the same tag (the compose names both by KROKER_IMAGE_TAG)
    new_egress = f"{EGRESS}-new"
    TAGS.append(new_egress)
    built = subprocess.run(
        ["docker", "build", "-q", "--target", "runtime", "--build-arg", "KROKER_COMMIT=t117-new",
         "-t", new, str(REPO_ROOT)],
        capture_output=True, text=True, timeout=3600, check=False,
    )  # fmt: skip
    assert built.returncode == 0, built.stderr[-2000:]
    built_egress = subprocess.run(
        ["docker", "build", "-q", "-t", new_egress, str(REPO_ROOT / "deploy/sandbox/egress")],
        capture_output=True, text=True, timeout=1800, check=False,
    )  # fmt: skip
    assert built_egress.returncode == 0, built_egress.stderr[-2000:]
    new_id = docker("image", "inspect", "-f", "{{.Id}}", new).stdout.strip()
    new_egress_id = docker("image", "inspect", "-f", "{{.Id}}", new_egress).stdout.strip()
    before = shared.containers()
    original = shared.env.read_text(encoding="utf-8")
    moved, count = re.subn(r"(?m)^KROKER_IMAGE_TAG=.*$", f"KROKER_IMAGE_TAG={TAG}-new", original)
    assert count == 1, "the environment file has one KROKER_IMAGE_TAG line"
    shared.env.write_text(moved, encoding="utf-8")
    try:
        done = shared.run("upgrade.sh", "--no-pull", "--no-smoke")
        assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]
        after = shared.containers()
        on_kroker_image = {"migrate", "temporal-setup", "worker-core", "worker-harness"}
        may_follow = {"hindsight"}  # reads the environment file this row changed (env_file)
        # 027 T208: the proxy's image is named by the same tag, so its container moves too
        assert after["sandbox-egress"]["id"] != before["sandbox-egress"]["id"], "sandbox-egress"
        assert after["sandbox-egress"]["image"] == new_egress_id, "sandbox-egress"
        for service, state in before.items():
            if service in on_kroker_image:
                assert after[service]["id"] != state["id"], service
                assert after[service]["image"] == new_id, service
            elif service == "sandbox-egress":
                continue
            elif service not in may_follow:
                assert after[service]["id"] == state["id"], service
        rollback = ROLLBACK.search(done.stdout)
        assert rollback is not None, done.stdout
        # 027 T208: the egress proxy's image is kept the same way, from the image the stack ran
        egress_rollback = re.search(r"the egress proxy image is kept as (\S+)", done.stdout)
        assert egress_rollback is not None, done.stdout
        kept_proxy = docker("image", "inspect", "-f", "{{.Id}}", egress_rollback.group(1))
        assert kept_proxy.returncode == 0, kept_proxy.stderr
        assert kept_proxy.stdout.strip() == before["sandbox-egress"]["image"]
        egress_way_back = re.search(
            rf"(?m)^\s+docker tag {re.escape(egress_rollback.group(1))} (\S+)$", done.stdout
        )
        assert egress_way_back is not None, done.stdout[-1500:]
        assert egress_way_back.group(1).endswith("-new"), done.stdout[-1500:]
        old_id = before["worker-core"]["image"]
        kept = docker("image", "inspect", "-f", "{{.Id}}", rollback.group(1)).stdout.strip()
        assert kept == old_id
        tag_line = re.search(
            rf"(?m)^\s+docker tag {re.escape(rollback.group(1))} (\S+)$", done.stdout
        )
        up_line = re.search(
            r"(?m)^\s+docker compose .* up -d --no-build --pull never --wait$", done.stdout
        )
        assert tag_line is not None and up_line is not None, done.stdout[-1500:]
        by_hand = docker("tag", rollback.group(1), tag_line.group(1))
        assert by_hand.returncode == 0, by_hand.stderr
        back = shared.compose("up", "-d", "--no-build", "--pull", "never", "--wait")
        assert back.returncode == 0, back.stderr[-2000:]
        assert shared.containers()["worker-core"]["image"] == old_id
        assert shared.containers()["worker-harness"]["image"] == old_id
    finally:
        shared.env.write_text(original, encoding="utf-8")


@pytest.mark.docker
@DOCKER_ROW
def test_d06_upgrade_refuses_a_stack_not_installed_and_a_live_lock(root, image, shared):
    script("install.sh")
    idle = make_install(root, "d06")
    lock = shared.backup / ".upgrade.lock"
    try:
        done = idle.run("upgrade.sh", "--no-pull")
        text = done.stdout + done.stderr
        assert done.returncode == 2 and "install.sh" in text, text[-1500:]
        shared.backup.mkdir(parents=True, exist_ok=True)
        lock.mkdir()
        (lock / "pid").write_text(f"{os.getpid()}\n", encoding="ascii")
        done = shared.run("upgrade.sh", "--no-pull")
        text = done.stdout + done.stderr
        assert done.returncode == 2 and str(os.getpid()) in text, text[-1500:]
        assert lock.is_dir(), "a refusal removed a live lock"
    finally:
        shutil.rmtree(lock, ignore_errors=True)
        idle.down()


@pytest.mark.docker
@DOCKER_ROW
def test_d07_install_starts_nothing_on_a_healthy_stack_and_the_upgrade_smoke_runs(shared, image):
    script("install.sh")
    before = shared.containers()
    # The check for a healthy stack comes BEFORE the images, or a run that has nothing to do
    # would still pull, move the tag and cost the stack its rollback image (the reviewer's round
    # 1). This stack's tag exists on no registry: a pull of it is refused, so only the order
    # tells. Exit 0, and nothing started.
    fetched = shared.run("install.sh")
    assert fetched.returncode == 0, (fetched.stdout + fetched.stderr)[-2000:]
    assert "already installed and healthy" in fetched.stdout
    done = shared.run("install.sh", "--no-pull")
    assert done.returncode == 0, (done.stdout + done.stderr)[-2000:]
    assert "already installed and healthy" in done.stdout
    again = shared.containers()
    assert {s: c["id"] for s, c in again.items()} == {s: c["id"] for s, c in before.items()}
    done = shared.run("upgrade.sh", "--no-pull")
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]
    assert done.stdout.splitlines()[-1] == "upgrade: OK"
    assert "outcome: deployed:" in done.stdout


@pytest.mark.docker
@DOCKER_ROW
def test_d08_install_refuses_where_the_workers_are_told_another_network(root, image):
    # 027 T208 (the review's round 2): the engine names the sandboxes' network after the compose
    # project, and a worker told another name refuses every sandbox while the proxy is up and
    # healthy. The example's name under a project of this drill's own: refused by both names,
    # before anything is started.
    script("install.sh")
    inst = make_install(root, "wrong-network")
    original = inst.env.read_text(encoding="utf-8")
    moved, count = re.subn(
        r"(?m)^KROKER_SANDBOX_EGRESS_NETWORK=.*$",
        "KROKER_SANDBOX_EGRESS_NETWORK=kroker-prod_kroker-sandbox",
        original,
    )
    assert count == 1, "the environment file has one KROKER_SANDBOX_EGRESS_NETWORK line"
    inst.env.write_text(moved, encoding="utf-8")
    try:
        done = inst.run("install.sh", "--no-pull", "--no-smoke")
        text = done.stdout + done.stderr
        assert done.returncode != 0, text[-2000:]
        assert "kroker-prod_kroker-sandbox" in text, text[-2000:]
        assert f"{inst.project}_kroker-sandbox" in text, text[-2000:]
        assert "nothing was started" in text, text[-2000:]
        assert inst.compose("ps", "-a", "-q").stdout.strip() == ""
        assert leaked(text, inst.env) == []
    finally:
        inst.env.write_text(original, encoding="utf-8")
