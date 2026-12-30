"""027 T217 (be4) adversarial rows: the second sandbox host, read and resolved, never started.

The contract is .workspace/tmp/be4/t217/contract.md. The happy suite (test_two_hosts.py) proves the
overlay's shape and the live failover; these rows press the edges a static reading can miss:
- a cap value the operator gets wrong: passed through verbatim, and refused by the worker that reads
  it, never silently capped or expanded by compose;
- the first host's cap, a blank second cap, and what the second host's worker boots as;
- a volume a second host could share with the first by accident (only pki is shared);
- anything that would stop a second container starting beside the first (a fixed name, a published
  port, a profile the stack does not enable);
- the env example and the overlay's own reference to the prod file.

Nothing is built or started: every row resolves ``docker compose config`` or reads a file. Rows that
need the Docker CLI are marked ``docker`` and skip without it. The static rows with no Docker
dependency still run.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
PROD = REPO / "docker-compose.prod.yml"
HOSTS = REPO / "docker-compose.hosts.yml"
ENV_EXAMPLE = REPO / ".env.prod.example"
DOCS = REPO / "docs" / "operations" / "worker-pools.md"
FIRST = "worker-harness"
SECOND = "worker-harness-2"
COMMAND = (
    "docker compose -f docker-compose.prod.yml -f docker-compose.hosts.yml --env-file .env.prod"
)

needs_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")


def _config(*files: Path, env: dict[str, str] | None = None) -> dict[str, Any]:
    """docker compose config --format json for these files: no ambient KROKER_ variables, an empty
    env file, nothing started and nothing pulled."""
    drop = ("KROKER_", "SDLC_", "POSTGRES", "TEMPORAL_", "RUSTFS_", "HINDSIGHT_", "AWS_", "SQL_")
    base = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    with tempfile.TemporaryDirectory() as scratch:
        empty = Path(scratch) / "empty.env"
        empty.write_text("", encoding="utf-8")
        cmd = [
            "docker", "compose", "--project-directory", str(REPO), "--env-file", str(empty),
            *[arg for f in files for arg in ("-f", str(f))], "config", "--format", "json",
        ]  # fmt: skip
        done = subprocess.run(
            cmd, cwd=REPO, env={**base, **(env or {})}, capture_output=True, text=True, timeout=180,
            check=False,
        )  # fmt: skip
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout)


def _env_of(svc: dict[str, Any]) -> dict[str, str]:
    raw = svc.get("environment", {})
    return {k: "" if v is None else str(v) for k, v in raw.items()}


def _mounts(svc: dict[str, Any]) -> list[dict[str, Any]]:
    return list(svc.get("volumes", []))


@pytest.fixture(scope="module")
def both() -> dict[str, Any]:
    return _config(PROD, HOSTS)


@pytest.fixture(scope="module")
def prod_only() -> dict[str, Any]:
    return _config(PROD)


# ------------------------------------------------------------- the cap, as the operator sets it


@needs_docker
@pytest.mark.docker
def test_the_first_host_caps_at_two_by_default(prod_only: dict[str, Any]) -> None:
    assert _env_of(prod_only["services"][FIRST])["KROKER_HARNESS_CAP"] == "2"


@needs_docker
@pytest.mark.docker
def test_a_blank_second_cap_falls_back_to_two() -> None:
    cfg = _config(PROD, HOSTS, env={"KROKER_HARNESS_CAP_2": ""})
    assert _env_of(cfg["services"][SECOND])["KROKER_HARNESS_CAP"] == "2"


@needs_docker
@pytest.mark.docker
def test_the_first_hosts_cap_does_not_reach_the_second_host() -> None:
    cfg = _config(PROD, HOSTS, env={"KROKER_HARNESS_CAP": "9"})
    assert _env_of(cfg["services"][FIRST])["KROKER_HARNESS_CAP"] == "9"
    assert _env_of(cfg["services"][SECOND])["KROKER_HARNESS_CAP"] == "2"


@needs_docker
@pytest.mark.docker
def test_a_second_cap_is_passed_verbatim_and_compose_does_not_expand_it() -> None:
    """A value that names a variable is the operator's literal text, not a second interpolation."""
    cfg = _config(PROD, HOSTS, env={"KROKER_HARNESS_CAP_2": "$HOME"})
    # compose renders a literal "$" as "$$" so the output re-reads as a compose file; the container
    # gets the single "$" the operator wrote, never the value of $HOME
    rendered = _env_of(cfg["services"][SECOND])["KROKER_HARNESS_CAP"]
    assert rendered.replace("$$", "$") == "$HOME", rendered


@needs_docker
@pytest.mark.docker
@pytest.mark.parametrize("value", ["0", "-1", "two", "2 ; touch x"], ids=lambda v: repr(v))
def test_a_hostile_second_cap_reaches_the_worker_and_is_refused_there(value: str) -> None:
    """The overlay does not validate the number; the worker's one reader refuses it at boot. A
    refusal at boot is the required failure: a silent default would hide the operator's mistake."""
    from sdlc import pools

    cfg = _config(PROD, HOSTS, env={"KROKER_HARNESS_CAP_2": value})
    cap = _env_of(cfg["services"][SECOND])["KROKER_HARNESS_CAP"]
    assert cap == value
    with pytest.raises(ValueError, match="KROKER_HARNESS_CAP"):
        pools.boot_from_env({"KROKER_WORKER_POOL": "harness", "KROKER_HARNESS_CAP": cap})


@needs_docker
@pytest.mark.docker
def test_the_second_host_boots_the_sandbox_process_and_its_cap_applies(
    both: dict[str, Any],
) -> None:
    """Round 024's ``harness`` pool is the sandbox process, where the cap applies. The second host
    must boot that process with its cap, not the core process where the cap is ignored."""
    from sdlc import pools

    env = _env_of(both["services"][SECOND])
    plan = pools.boot_from_env(
        {k: env[k] for k in ("KROKER_WORKER_POOL", "KROKER_HARNESS_CAP", "KROKER_HARNESS_QUEUE")}
    )
    assert plan.kind is pools.ProcessKind.SANDBOX
    assert plan.cap == 2


# ----------------------------------------------------------------- the volumes: what may be shared


@needs_docker
@pytest.mark.docker
def test_only_the_pki_volume_is_shared_between_the_two_hosts(both: dict[str, Any]) -> None:
    first = {m["source"] for m in _mounts(both["services"][FIRST])}
    second = {m["source"] for m in _mounts(both["services"][SECOND])}
    assert first & second == {"pki"}, first & second


@needs_docker
@pytest.mark.docker
def test_the_second_host_mounts_the_same_targets_as_the_first(both: dict[str, Any]) -> None:
    targets = lambda name: sorted(m["target"] for m in _mounts(both["services"][name]))  # noqa: E731
    assert targets(SECOND) == targets(FIRST)


@needs_docker
@pytest.mark.docker
def test_the_pki_mount_is_read_only_on_both_hosts(both: dict[str, Any]) -> None:
    for name in (FIRST, SECOND):
        pki = [m for m in _mounts(both["services"][name]) if m["target"] == "/pki"]
        assert pki and all(m.get("read_only") for m in pki), (name, pki)


@needs_docker
@pytest.mark.docker
def test_every_named_volume_of_the_second_host_is_declared_and_not_external(
    both: dict[str, Any],
) -> None:
    declared = both.get("volumes", {})
    for mount in _mounts(both["services"][SECOND]):
        source = mount["source"]
        if mount["type"] != "volume":
            continue
        assert source in declared, source
        assert not declared[source].get("external"), (source, declared[source])


# ------------------------------------------------- anything that stops a second container starting


@needs_docker
@pytest.mark.docker
def test_the_second_host_has_no_profile_so_the_stack_starts_it_without_a_flag(
    both: dict[str, Any],
) -> None:
    assert both["services"][SECOND].get("profiles") is None


@needs_docker
@pytest.mark.docker
def test_the_second_host_names_no_container_and_publishes_no_port(both: dict[str, Any]) -> None:
    """Two containers with one fixed name or one host port cannot both start."""
    for name in (FIRST, SECOND):
        svc = both["services"][name]
        for key in ("container_name", "ports", "expose"):
            assert not svc.get(key), (name, key, svc.get(key))


@needs_docker
@pytest.mark.docker
def test_the_second_host_joins_the_same_networks_as_the_first(both: dict[str, Any]) -> None:
    assert both["services"][SECOND]["networks"] == both["services"][FIRST]["networks"]


# ------------------------------------------------------------------- files that must say the same


def test_the_overlay_extends_the_prod_worker_harness_and_nothing_else() -> None:
    overlay = yaml.safe_load(HOSTS.read_text(encoding="utf-8"))
    assert set(overlay["services"]) == {SECOND}, overlay["services"].keys()
    assert overlay["services"][SECOND]["extends"] == {
        "file": "docker-compose.prod.yml",
        "service": FIRST,
    }


def test_the_overlay_header_and_the_docs_give_the_same_start_command() -> None:
    header = HOSTS.read_text(encoding="utf-8")
    docs = DOCS.read_text(encoding="utf-8")
    assert COMMAND in header, "the overlay's header does not name the command"
    assert COMMAND in docs, "worker-pools.md does not give the second host's start command"


def test_the_env_example_documents_both_harness_caps() -> None:
    """The operator sets the caps in .env.prod, which starts from this example. The example names
    KROKER_HARNESS_QUEUE beside its harness siblings; the caps must be named the same way."""
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    named = {line.split("=", 1)[0] for line in text.splitlines() if "=" in line}
    missing = {"KROKER_HARNESS_CAP", "KROKER_HARNESS_CAP_2"} - named
    assert not missing, f"not in .env.prod.example: {sorted(missing)}"


def test_the_prod_worker_harness_reads_the_cap_from_its_one_variable() -> None:
    prod = yaml.safe_load(PROD.read_text(encoding="utf-8"))
    env = prod["services"][FIRST]["environment"]
    assert env["KROKER_HARNESS_CAP"] == "${KROKER_HARNESS_CAP:-2}"
    assert env["KROKER_WORKER_POOL"] == "harness"
