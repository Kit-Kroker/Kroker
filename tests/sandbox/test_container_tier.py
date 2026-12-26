"""027 T205 (stage BE-2): the ``container`` tier (FR-PLT-022, FR-PLT-023, concept §14.5).

The Community default: gVisor (``runsc``) when the engine offers it, otherwise a rootless engine
with the syscall filter in ``deploy/sandbox/seccomp.json``. On an engine with neither the tier is a
named refusal, never a plain container. Either way a sandbox is read-only at the root, without
capabilities, bounded on CPU, memory, processes and disk, and off the network until the egress
allowlist exists (T208).

The first half runs without an engine: the choice, the command lines, the sandbox's life on a
recording CLI, the profile and the Dockerfile. The ``docker`` rows build the ``sandbox`` target and
ask a real sandbox; the row of the rootless path skips, by name, on an engine that is not rootless.
"""

from __future__ import annotations

import json
import platform
import re
import secrets
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from sdlc.sandbox import (
    ExecResult,
    SandboxLimits,
    SandboxSpec,
    SandboxTimeout,
    SandboxUnavailable,
)
from sdlc.sandbox.container import (
    GVISOR_RUNTIME,
    HOME,
    KEEPER,
    NAME_PREFIX,
    PIDS_FLOOR,
    SECCOMP_PROFILE,
    TMPDIR,
    WORKSPACE,
    ContainerRuntime,
    Containment,
    EngineInfo,
    containment_of,
    create_argv,
    engine_info,
    exec_argv,
)
from tests.sandbox.engine import (
    INSIDE,
    ROOT,
    assert_hardened,
    docker_row,
    inside,
    wait_for_workspace,
)
from tests.sandbox.recorder import NAME, SPEC, Engine, _once

UPSTREAM_NAMES = 426
REMOVED = ("perf_event_open", "ptrace", "process_vm_readv", "process_vm_writev")
STILL_UNNAMED = ("userfaultfd", "keyctl", "add_key", "io_uring_setup")


# The choice: gVisor, else rootless with the profile, else a named refusal.
def test_engine_info_reads_the_runtimes_and_the_rootless_mark() -> None:
    rootful = EngineInfo.of(
        {"Runtimes": {"runc": {}, "runsc": {"path": "/usr/bin/runsc"}}, "SecurityOptions": []}
    )
    assert rootful.runtimes == frozenset({"runc", "runsc"})
    assert rootful.rootless is False
    rootless = EngineInfo.of(
        {"Runtimes": {"crun": {}}, "SecurityOptions": ["name=rootless", "name=seccomp"]}
    )
    assert rootless.runtimes == frozenset({"crun"})
    assert rootless.rootless is True
    assert EngineInfo.of({}) == EngineInfo(frozenset(), False)


def test_the_engine_is_asked_once_and_by_the_usual_flags() -> None:
    cli = Engine(runtimes=("runc", "runsc"))

    info = engine_info("podman", run=cli)

    assert "runsc" in info.runtimes
    assert cli.calls == [("podman", "info", "--format", "{{json .}}")]


def test_gvisor_is_taken_when_the_engine_offers_it(tmp_path: Path) -> None:
    info = EngineInfo(frozenset({"runc", "runsc"}), False)

    assert containment_of(info, tmp_path / "absent.json") is Containment.GVISOR


def test_without_gvisor_a_rootless_engine_takes_the_profile(tmp_path: Path) -> None:
    profile = tmp_path / "seccomp.json"
    profile.write_text("{}", encoding="utf-8")

    assert (
        containment_of(EngineInfo(frozenset({"crun"}), True), profile)
        is Containment.ROOTLESS_SECCOMP
    )


def test_without_gvisor_a_rootful_engine_is_a_named_refusal_naming_both_ways_out(
    tmp_path: Path,
) -> None:
    profile = tmp_path / "seccomp.json"
    profile.write_text("{}", encoding="utf-8")

    with pytest.raises(SandboxUnavailable) as refused:
        containment_of(EngineInfo(frozenset({"runc"}), False), profile)

    said = str(refused.value)
    assert "gVisor" in said and GVISOR_RUNTIME in said
    assert "rootless" in said
    assert "KROKER_SANDBOX_TIER" in said


def test_a_rootless_engine_without_the_profile_is_refused_naming_the_file(tmp_path: Path) -> None:
    missing = tmp_path / "nowhere" / "seccomp.json"

    with pytest.raises(SandboxUnavailable) as refused:
        containment_of(EngineInfo(frozenset({"crun"}), True), missing)

    assert str(missing) in str(refused.value)


# The command lines.
# Sysbox leaves root and capabilities to its own user namespace: its words are the strong tiers'
# rows' (027 T207, tests/sandbox/test_strong_tiers.py).
@pytest.mark.parametrize("containment", [c for c in Containment if c is not Containment.SYSBOX])
def test_create_carries_every_hardening_flag_once(containment: Containment) -> None:
    argv = create_argv("docker", NAME, SPEC, containment, SECCOMP_PROFILE)

    assert argv[:2] == ["docker", "create"]
    assert _once(argv, "--name") == NAME
    assert argv.count("--read-only") == 1
    assert _once(argv, "--cap-drop") == "ALL"
    assert argv.count("--security-opt") == (2 if containment is Containment.ROOTLESS_SECCOMP else 1)
    assert "no-new-privileges" in argv
    assert "--privileged" not in argv
    assert _once(argv, "--user") == "65532:65532"
    assert _once(argv, "--network") == "none"
    assert f"HOME={HOME}" in argv and f"TMPDIR={TMPDIR}" in argv
    assert argv[-4] == SPEC.image


def test_create_maps_the_four_limits(tmp_path: Path) -> None:
    argv = create_argv("docker", NAME, SPEC, Containment.GVISOR, tmp_path / "s.json")

    assert _once(argv, "--cpus") == "1.5"
    assert _once(argv, "--memory") == "512m"
    assert _once(argv, "--memory-swap") == "512m"
    assert _once(argv, "--pids-limit") == "300"
    mount, _, options = _once(argv, "--tmpfs").partition(":")
    assert mount == "/tmp"
    split = [
        option.split("=", 1) if "=" in option else (option, "") for option in options.split(",")
    ]
    # `exec` is said on purpose (027 T209): gVisor mounts a tmpfs noexec unless the words say
    # otherwise, and a coding task runs what it builds — its scripts, a venv, a test binary.
    assert dict(split) == {
        "rw": "",
        "nosuid": "",
        "nodev": "",
        "exec": "",
        "size": "128m",
        "mode": "1777",
    }


def test_under_gvisor_the_runtime_is_named_and_the_profile_is_not_passed() -> None:
    argv = create_argv("docker", NAME, SPEC, Containment.GVISOR, SECCOMP_PROFILE)

    assert _once(argv, "--runtime") == GVISOR_RUNTIME
    assert not any(word.startswith("seccomp=") for word in argv)


def test_rootless_takes_the_profile_and_names_no_runtime(tmp_path: Path) -> None:
    profile = tmp_path / "seccomp.json"
    profile.write_text("{}", encoding="utf-8")

    argv = create_argv("podman", NAME, SPEC, Containment.ROOTLESS_SECCOMP, profile)

    assert f"seccomp={profile}" in argv
    assert "--runtime" not in argv
    assert "no-new-privileges" in argv


def test_create_labels_the_sandbox_for_its_owner_and_how_it_is_held() -> None:
    argv = create_argv("docker", NAME, SPEC, Containment.GVISOR, SECCOMP_PROFILE)

    assert "kroker.sandbox=sbx_run_t04" in argv
    assert "kroker.tier=container" in argv
    assert f"kroker.containment={Containment.GVISOR.value}" in argv


def test_create_never_carries_the_task_environment() -> None:
    argv = create_argv("docker", NAME, SPEC, Containment.GVISOR, SECCOMP_PROFILE)

    assert "TASK_SECRET" not in argv
    assert "s3" not in argv


def test_the_image_is_followed_by_the_keeper_that_makes_the_workspace() -> None:
    argv = create_argv("docker", NAME, SPEC, Containment.GVISOR, SECCOMP_PROFILE)

    # The engine is asked for no working directory: it would make one as root inside the mount.
    assert "--workdir" not in argv
    assert WORKSPACE not in argv
    assert argv[argv.index(SPEC.image) + 1 :] == ["sh", "-c", KEEPER]


def test_exec_passes_the_environment_by_file_and_runs_in_the_workspace(tmp_path: Path) -> None:
    env_file = tmp_path / "env"

    argv = exec_argv("docker", NAME, ["python3", "-V"], env_file=env_file, workdir=WORKSPACE)

    assert argv == [
        "docker",
        "exec",
        "--workdir",
        WORKSPACE,
        "--env-file",
        str(env_file),
        NAME,
        "python3",
        "-V",
    ]
    assert "TASK_SECRET" not in " ".join(argv)


def test_a_timeout_bounds_the_command_inside_the_sandbox(tmp_path: Path) -> None:
    plain = exec_argv(
        "docker", NAME, ["sleep", "300"], env_file=tmp_path / "env", workdir=WORKSPACE
    )
    bounded = exec_argv(
        "docker", NAME, ["sleep", "300"], env_file=tmp_path / "env", workdir=WORKSPACE, timeout_s=12
    )

    assert plain[-3:] == [NAME, "sleep", "300"]
    assert bounded[-7:] == [NAME, "timeout", "-k", "5", "12", "sleep", "300"]


# The profile.
def _profile() -> dict[str, Any]:
    return json.loads(SECCOMP_PROFILE.read_text(encoding="utf-8"))


def test_the_profile_is_an_allowlist_that_refuses_by_errno() -> None:
    profile = _profile()

    assert profile["defaultAction"] == "SCMP_ACT_ERRNO"
    assert profile["defaultErrnoRet"] == 1
    assert {group["action"] for group in profile["syscalls"]} == {
        "SCMP_ACT_ALLOW",
        "SCMP_ACT_ERRNO",
    }


@pytest.mark.parametrize("name", REMOVED)
def test_the_profile_names_no_syscall_that_reads_another_process_or_the_hardware(name: str) -> None:
    text = json.dumps(_profile())

    assert f'"{name}"' not in text


@pytest.mark.parametrize("name", STILL_UNNAMED)
def test_what_the_upstream_already_denies_stays_unnamed(name: str) -> None:
    assert f'"{name}"' not in json.dumps(_profile())


def test_the_profile_is_the_upstream_allowlist_minus_the_removed_four() -> None:
    profile = _profile()
    named = {name for group in profile["syscalls"] for name in group["names"]}

    assert len(named) == UPSTREAM_NAMES - len(REMOVED)


# The Dockerfile and the profile's place in the image.
def test_the_dockerfile_has_a_sandbox_target_that_runs_as_a_non_root_user() -> None:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    match = re.search(r"^FROM base AS sandbox\s*$", text, re.MULTILINE)

    assert match is not None
    stage = text[match.end() :]
    stage = stage.split("\nFROM ", 1)[0]
    user = re.search(r"^USER (\S+)", stage, re.MULTILINE)
    assert user is not None and user.group(1) not in ("root", "0")


def test_the_worker_image_carries_the_profile_where_the_runtime_looks_for_it() -> None:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert re.search(
        r"^COPY deploy/sandbox/seccomp\.json\s+\S*deploy/sandbox/?\s*$", text, re.MULTILINE
    )
    assert SECCOMP_PROFILE == ROOT / "deploy" / "sandbox" / "seccomp.json"


# --- rows with an engine ---------------------------------------------------------------------
def _plain(probe: Sequence[str]) -> dict[str, Any]:
    asked = subprocess.run(probe, capture_output=True, text=True, check=False)
    assert asked.returncode == 0, asked.stderr
    return inside(ExecResult(0, asked.stdout, asked.stderr, 0))


@pytest.fixture
def unique_id() -> str:
    return f"t205_{secrets.token_hex(5)}"


@docker_row
def test_docker_the_profile_denies_the_four_and_lets_a_process_fork_and_exec(
    sandbox_image: str, needs_engine: None
) -> None:
    numbers = {"x86_64": (298, 101, 310, 311), "aarch64": (241, 117, 270, 271)}[platform.machine()]
    ask = (
        "import ctypes, errno, json, subprocess\n"
        "libc = ctypes.CDLL(None, use_errno=True)\n"
        "def ask(number):\n"
        "    ctypes.set_errno(0)\n"
        "    libc.syscall(number, 0, 0, 0, 0, 0)\n"
        "    return errno.errorcode.get(ctypes.get_errno(), str(ctypes.get_errno()))\n"
        f"denied = {{number: ask(number) for number in {numbers}}}\n"
        "child = subprocess.run(['python3', '-V'], capture_output=True, text=True)\n"
        "print(json.dumps({'denied': sorted(denied.values()), "
        "'getpid': libc.syscall(39) > 0, 'child': child.returncode}))\n"
    )

    asked = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--security-opt",
            f"seccomp={SECCOMP_PROFILE}",
            sandbox_image,
            "python3",
            "-c",
            ask,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert asked.returncode == 0, asked.stderr
    shown = json.loads(asked.stdout)

    assert shown["denied"] == ["EPERM"] * 4
    assert shown["getpid"] is True
    assert shown["child"] == 0


@docker_row
def test_docker_a_gvisor_sandbox_is_read_only_uncapable_bounded_and_off_the_network(
    needs_gvisor: None, sandbox_image: str, no_leftover_sandboxes: list[str], unique_id: str
) -> None:
    limits = SandboxLimits(cpus=1, memory_mb=256, pids=256, disk_mb=64)
    spec = SandboxSpec(
        sandbox_id=unique_id, image=sandbox_image, limits=limits, env={"TASK_VAR": "t205"}
    )
    no_leftover_sandboxes.append(NAME_PREFIX + unique_id)
    runtime = ContainerRuntime()

    sandbox = runtime.ensure(spec)
    try:
        # ADR-29 says "rootless with gVisor"; the sandbox says which engine delivered it.
        engine = engine_info("docker")
        assert sandbox.isolation == Containment.GVISOR.value + (
            "" if engine.rootless else " on a rootful engine"
        )
        probe = inside(runtime.exec(sandbox, ["python3", "-c", INSIDE]))
        assert_hardened(probe, limits, gvisor=True)
        assert probe["uid"] == 65532 and probe["gid"] == 65532
        assert probe["home"] == "/tmp/home" and probe["tmpdir"] == "/tmp"
        shown = runtime.exec(sandbox, ["python3", "-c", "import os; print(os.environ['TASK_VAR'])"])
        host = json.loads(
            subprocess.run(
                ["docker", "container", "inspect", NAME_PREFIX + unique_id],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        )[0]
    finally:
        runtime.stop(sandbox)

    assert shown.stdout.strip() == "t205"
    config = host["HostConfig"]
    assert config["Runtime"] == GVISOR_RUNTIME
    assert config["ReadonlyRootfs"] is True
    assert config["CapDrop"] == ["ALL"]
    assert config["Privileged"] is False
    assert config["PidsLimit"] == 256
    assert config["Memory"] == 256 * 2**20
    assert config["NanoCpus"] == 1_000_000_000
    assert "no-new-privileges" in config["SecurityOpt"]
    assert config["NetworkMode"] == "none"
    assert host["Config"]["User"] == "65532:65532"
    left = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"name=^/{NAME_PREFIX}{unique_id}$"],
        capture_output=True,
        text=True,
    )
    assert left.stdout.strip() == ""


@docker_row
def test_docker_the_probe_refuses_a_plain_container_of_the_same_image(
    sandbox_image: str, no_leftover_sandboxes: list[str], unique_id: str, needs_engine: None
) -> None:
    # The same image, started by the same keeper, without any of the hardening flags. The probe
    # refuses it on the first flag it lacks (its bounding set is intact); without the flag the next
    # row would refuse it on, see the row below.
    name = "kroker-plain-" + unique_id
    no_leftover_sandboxes.append(name)
    started = subprocess.run(
        ["docker", "run", "-d", "--name", name, sandbox_image, "sh", "-c", KEEPER],
        capture_output=True,
        text=True,
        check=False,
    )
    assert started.returncode == 0, started.stderr
    wait_for_workspace(name)
    asked = subprocess.run(
        ["docker", "exec", "--workdir", WORKSPACE, name, "python3", "-c", INSIDE],
        capture_output=True,
        text=True,
        check=False,
    )
    assert asked.returncode == 0, asked.stderr
    plain = inside(ExecResult(0, asked.stdout, asked.stderr, 0))

    limits = SandboxLimits(cpus=1, memory_mb=256, pids=256, disk_mb=64)
    with pytest.raises(AssertionError, match="bounding set"):
        assert_hardened(plain, limits, gvisor=False)


@docker_row
def test_docker_the_smallest_pids_limit_starts_under_gvisor_and_can_still_fork(
    needs_gvisor: None, sandbox_image: str, no_leftover_sandboxes: list[str], unique_id: str
) -> None:
    no_leftover_sandboxes.append(NAME_PREFIX + unique_id)
    limits = SandboxLimits(cpus=1, memory_mb=128, pids=PIDS_FLOOR, disk_mb=32)
    runtime = ContainerRuntime()
    sandbox = runtime.ensure(SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=limits))

    try:
        forked = runtime.exec(
            sandbox, ["python3", "-c", "import os\nos.fork() and os._exit(0)\nprint('forked')"]
        )
    finally:
        runtime.stop(sandbox)

    assert forked.exit_code == 0
    assert "forked" in forked.stdout


@docker_row
def test_docker_a_command_past_its_timeout_ends_inside_the_sandbox(
    needs_gvisor: None, sandbox_image: str, no_leftover_sandboxes: list[str], unique_id: str
) -> None:
    no_leftover_sandboxes.append(NAME_PREFIX + unique_id)
    runtime = ContainerRuntime()
    limits = SandboxLimits(cpus=1, memory_mb=128, pids=PIDS_FLOOR, disk_mb=32)
    sandbox = runtime.ensure(SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=limits))
    try:
        started = time.monotonic()
        with pytest.raises(SandboxTimeout):
            runtime.exec(sandbox, ["python3", "-c", "import time; time.sleep(300)"], timeout_s=2)
        elapsed = time.monotonic() - started
        # The searchers' own command lines say 30[0], which the pattern does not match.
        left = runtime.exec(
            sandbox,
            ["sh", "-c", r'grep -l "time\.sleep(30[0])" /proc/[0-9]*/cmdline'],
            workdir="/tmp",
        )
    finally:
        runtime.stop(sandbox)

    assert elapsed < 60
    assert left.stdout.strip() == ""
    assert left.exit_code == 1


@docker_row
def test_docker_the_rootless_path_takes_a_rootless_engine_and_refuses_a_rootful_one(
    sandbox_image: str,
    no_leftover_sandboxes: list[str],
    unique_id: str,
    needs_engine: None,
) -> None:
    limits = SandboxLimits(cpus=1, memory_mb=256, pids=256, disk_mb=64)
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=limits)
    info = engine_info("docker")
    without_gvisor = EngineInfo(info.runtimes - {GVISOR_RUNTIME}, info.rootless)
    if not info.rootless:
        with pytest.raises(SandboxUnavailable, match="rootless"):
            containment_of(without_gvisor, SECCOMP_PROFILE)
        pytest.skip("this engine is rootful: the rootless + seccomp path cannot be exercised here")

    assert containment_of(without_gvisor, SECCOMP_PROFILE) is Containment.ROOTLESS_SECCOMP
    name = NAME_PREFIX + unique_id
    no_leftover_sandboxes.append(name)
    argv = create_argv("docker", name, spec, Containment.ROOTLESS_SECCOMP, SECCOMP_PROFILE)
    created = subprocess.run(argv, capture_output=True, text=True, check=False)
    assert created.returncode == 0, created.stderr
    subprocess.run(["docker", "start", name], capture_output=True, check=True)
    wait_for_workspace(name)
    probe = inside(
        ExecResult(
            0,
            subprocess.run(
                ["docker", "exec", "--workdir", WORKSPACE, name, "python3", "-c", INSIDE],
                capture_output=True,
                text=True,
                check=True,
            ).stdout,
            "",
            0,
        )
    )

    assert_hardened(probe, limits, gvisor=False)


@docker_row
def test_docker_without_the_read_only_flag_the_probe_refuses_on_that_row(
    sandbox_image: str, no_leftover_sandboxes: list[str], unique_id: str, needs_gvisor: None
) -> None:
    # Every hardening flag but one: the probe must name the flag that is missing, and nothing else.
    name = NAME_PREFIX + unique_id
    no_leftover_sandboxes.append(name)
    limits = SandboxLimits(cpus=1, memory_mb=256, pids=256, disk_mb=64)
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=limits)
    argv = create_argv("docker", name, spec, Containment.GVISOR, SECCOMP_PROFILE)
    argv.remove("--read-only")
    created = subprocess.run(argv, capture_output=True, text=True, check=False)
    assert created.returncode == 0, created.stderr
    subprocess.run(["docker", "start", name], capture_output=True, check=True)
    wait_for_workspace(name)
    asked = subprocess.run(
        ["docker", "exec", "--workdir", WORKSPACE, name, "python3", "-c", INSIDE],
        capture_output=True,
        text=True,
        check=False,
    )
    assert asked.returncode == 0, asked.stderr
    probe = inside(ExecResult(0, asked.stdout, asked.stderr, 0))

    assert probe["cap_eff"] == "0000000000000000" and probe["outside"] == "ENETUNREACH"
    with pytest.raises(AssertionError, match="read-only"):
        assert_hardened(probe, limits, gvisor=True)


@docker_row
def test_docker_the_worker_image_names_a_profile_that_is_there(
    worker_image: str, needs_engine: None
) -> None:
    # The package is installed under the image's venv, so the checkout's copy is not beside it: the
    # image names the file by its variable, and what the runtime resolves must exist.
    shown = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--entrypoint",
            "python",
            worker_image,
            "-c",
            "import os; from sdlc.sandbox.container import SECCOMP_PROFILE_ENV, seccomp_profile; "
            "p = seccomp_profile(); print(os.environ.get(SECCOMP_PROFILE_ENV), p, p.is_file())",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert shown.returncode == 0, shown.stderr

    named, resolved, there = shown.stdout.split()
    assert named == "/app/deploy/sandbox/seccomp.json"
    assert resolved == named and there == "True"


def _ids(name: str) -> list[str]:
    """The ids of the containers carrying exactly this name."""
    asked = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"name=^/{name}$"], capture_output=True, text=True
    )
    return asked.stdout.split()


@docker_row
def test_docker_a_real_sandbox_matches_itself_so_that_ensure_attaches(
    sandbox_image: str, no_leftover_sandboxes: list[str], unique_id: str, needs_gvisor: None
) -> None:
    # Trust on attach compares whole records. A sandbox the runtime itself made must still be taken
    # for what its spec asks for, or every attach would remake it; no recorder can show that. (The
    # first version of the comparison remade every real sandbox: starting a container turns one
    # field of its record from False to None.)
    limits = SandboxLimits(cpus=1, memory_mb=128, pids=PIDS_FLOOR, disk_mb=32)
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=limits)
    name = NAME_PREFIX + unique_id
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = ContainerRuntime()

    runtime.ensure(spec)
    first = _ids(name)
    runtime.ensure(spec)
    third = runtime.ensure(spec)

    assert first and _ids(name) == first
    rootful = "" if engine_info("docker").rootless else " on a rootful engine"
    assert third.isolation == Containment.GVISOR.value + rootful
    assert _ids(name + "-reference") == []


@docker_row
def test_docker_a_sandbox_that_stopped_is_made_again_not_restarted(
    sandbox_image: str, no_leftover_sandboxes: list[str], unique_id: str, needs_gvisor: None
) -> None:
    limits = SandboxLimits(cpus=1, memory_mb=128, pids=PIDS_FLOOR, disk_mb=32)
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=limits)
    name = NAME_PREFIX + unique_id
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = ContainerRuntime()
    runtime.ensure(spec)
    before = _ids(name)

    subprocess.run(["docker", "stop", "--time", "1", name], capture_output=True, check=True)
    runtime.ensure(spec)

    assert before and _ids(name) not in (before, [])
    asked = subprocess.run(
        ["docker", "inspect", name, "--format", "{{.State.Running}}"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert asked.stdout.strip() == "true"
