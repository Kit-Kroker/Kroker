"""027 T207 (stage BE-2): the engine rows of the strong tiers, ``container-nested`` (Sysbox) and
``microvm`` (Kata). What the tiers are, and the rows that need no engine, are in
``tests/sandbox/test_strong_tiers.py``; this file was part of it until the 1000-line ceiling
(027 T207). Each row makes a sandbox under an id of its own, and each skips, at setup, where the
host offers nothing to run, and says so."""

from __future__ import annotations

import json
import secrets
import shutil
import subprocess

import pytest

from sdlc.sandbox import (
    SandboxLimits,
    SandboxSpec,
    SandboxUnavailable,
)
from sdlc.sandbox.container import (
    KATA_SHIM_BINARY,
    NAME_PREFIX,
    PIDS_FLOOR,
    RUN_TMPFS_MB,
    SYSBOX_RUNTIME,
    ContainerRuntime,
    Containment,
)
from sdlc.sandbox.microvm import MicrovmRuntime, kata_runtime
from sdlc.sandbox.nested import NestedRuntime
from tests.sandbox.engine import INSIDE, assert_hardened, inside
from tests.sandbox.recorder import LIMITS, SPEC


def _engine_runtimes() -> list[str]:
    """The names the engine lists, read once; nothing where no daemon answers."""
    asked = subprocess.run(
        ["docker", "info", "--format", "{{json .Runtimes}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return sorted(json.loads(asked.stdout)) if asked.returncode == 0 else []


@pytest.fixture
def needs_kata() -> None:
    """Skip where the engine neither lists a Kata runtime nor has the containerd shim on PATH."""
    if not (kata_runtime(_engine_runtimes()) or shutil.which(KATA_SHIM_BINARY)):
        pytest.skip("the engine offers no Kata runtime")


@pytest.fixture
def needs_sysbox() -> None:
    if SYSBOX_RUNTIME not in _engine_runtimes():
        pytest.skip(f"the engine does not offer {SYSBOX_RUNTIME}")


@pytest.fixture
def unique_id() -> str:
    return f"t207_{secrets.token_hex(5)}"


def _ids(name: str) -> list[str]:
    """The ids of the containers carrying exactly this name."""
    asked = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"name=^/{name}$"], capture_output=True, text=True
    )
    return asked.stdout.split()


KATA_LIMITS = SandboxLimits(cpus=1, memory_mb=128, pids=PIDS_FLOOR, disk_mb=32)


def _kata_spec(image: str, sandbox_id: str) -> SandboxSpec:
    return SandboxSpec(sandbox_id=sandbox_id, image=image, limits=KATA_LIMITS)


@pytest.mark.docker
def test_docker_where_the_engine_offers_no_sysbox_the_nested_tier_refuses_by_name(
    needs_engine: None, unique_id: str
) -> None:
    if SYSBOX_RUNTIME in _engine_runtimes():
        pytest.skip("this engine offers Sysbox")
    spec = SandboxSpec(sandbox_id=unique_id, image=SPEC.image, limits=LIMITS)

    with pytest.raises(SandboxUnavailable, match="Sysbox") as refused:
        NestedRuntime().ensure(spec)
    assert SYSBOX_RUNTIME in str(refused.value)
    assert _ids(NAME_PREFIX + unique_id) == []  # nothing was made for the refusal


@pytest.mark.docker
def test_docker_where_no_kata_runtime_is_listed_the_microvm_tier_takes_the_shim(
    needs_engine: None, needs_kata: None
) -> None:
    from sdlc.sandbox.container import engine_info

    listed = kata_runtime(engine_info("docker").runtimes)
    if listed is not None:
        pytest.skip(f"this engine lists {listed}: the shim's way is not this host's to run")

    # needs_kata let the row in, and nothing is listed: the shim on the path is what did.
    assert shutil.which(KATA_SHIM_BINARY) is not None
    assert MicrovmRuntime().delivery(engine_info("docker")) is Containment.KATA


@pytest.mark.docker
def test_docker_where_the_engine_lists_a_kata_runtime_the_tier_asks_for_its_name(
    needs_engine: None,
    needs_kata: None,
    sandbox_image: str,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    from sdlc.sandbox.container import engine_info

    listed = kata_runtime(engine_info("docker").runtimes)
    if listed is None:
        pytest.skip("this engine lists no Kata runtime: it starts Kata under the shim's name")
    no_leftover_sandboxes += [NAME_PREFIX + unique_id, NAME_PREFIX + unique_id + "-reference"]

    sandbox = MicrovmRuntime().ensure(_kata_spec(sandbox_image, unique_id))

    assert sandbox.isolation == f"Kata ({listed})"


@pytest.mark.docker
def test_docker_a_kata_sandbox_is_hardened_from_the_inside(
    needs_engine: None,
    needs_kata: None,
    sandbox_image: str,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    spec = _kata_spec(sandbox_image, unique_id)
    no_leftover_sandboxes += [NAME_PREFIX + unique_id, NAME_PREFIX + unique_id + "-reference"]
    runtime = MicrovmRuntime()

    sandbox = runtime.ensure(spec)
    result = runtime.exec(sandbox, ["python3", "-c", INSIDE])

    assert sandbox.isolation.startswith("Kata (")
    probe = inside(result)
    assert_hardened(probe, spec.limits, gvisor=False)
    host_kernel = subprocess.run(["uname", "-r"], capture_output=True, text=True).stdout.strip()
    assert probe["kernel"] != host_kernel  # a VM of its own, not the host's kernel


@pytest.mark.docker
def test_docker_under_kata_too_much_memory_ends_the_command_not_the_sandbox(
    needs_engine: None,
    needs_kata: None,
    sandbox_image: str,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    spec = _kata_spec(sandbox_image, unique_id)
    no_leftover_sandboxes.append(NAME_PREFIX + unique_id)
    runtime = MicrovmRuntime()
    sandbox = runtime.ensure(spec)

    killed = runtime.exec(
        sandbox, ["python3", "-c", "s = bytearray(96 * 1024 * 1024)\nprint(len(s))"]
    )
    after = runtime.exec(sandbox, ["python3", "-c", "print('alive')"])

    assert killed.exit_code == 137
    assert (after.exit_code, after.stdout) == (0, "alive\n")


@pytest.mark.docker
def test_docker_ensure_attaches_to_a_kata_sandbox_it_made(
    needs_engine: None,
    needs_kata: None,
    sandbox_image: str,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    # One container of the name afterwards says nothing: a remake leaves one too. The id tells
    # attaching from making again (the review of round 1 found the row could not).
    spec = _kata_spec(sandbox_image, unique_id)
    name = NAME_PREFIX + unique_id
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = MicrovmRuntime()

    runtime.ensure(spec)
    first = _ids(name)
    again = runtime.ensure(spec)

    assert first and _ids(name) == first
    assert again.isolation.startswith("Kata (")
    assert _ids(name + "-reference") == []


SYSBOX_INSIDE = r"""
import errno, json, os
status = open("/proc/self/status").read()
def field(key):
    return [line.split()[1] for line in status.splitlines() if line.startswith(key)][0]
def writable(path):
    try:
        handle = open(path, "w")
        handle.close()
        os.unlink(path)
        return "writable"
    except OSError as error:
        return errno.errorcode.get(error.errno, str(error.errno))
scratch = os.statvfs("/tmp")
run = os.statvfs("/run")
print(json.dumps({
    "uid": os.getuid(),
    "uid_map": open("/proc/self/uid_map").read().split(),
    "cap_eff": field("CapEff:"),
    "no_new_privs": field("NoNewPrivs:"),
    "root": writable("/kroker-probe"),
    "run": writable("/run/kroker-probe"),
    "scratch_mb": scratch.f_blocks * scratch.f_frsize // 2**20,
    "run_mb": run.f_blocks * run.f_frsize // 2**20,
}))
"""


@pytest.mark.docker
def test_docker_a_sysbox_sandbox_is_what_its_words_ask_the_engine(
    needs_engine: None,
    needs_sysbox: None,
    sandbox_image: str,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    # Not run yet: no host of this project had Sysbox on 2026-12-23. It holds what Sysbox's
    # documents promise, for the first host that has it to confirm or correct.
    limits = SandboxLimits(cpus=1, memory_mb=512, pids=PIDS_FLOOR, disk_mb=32)
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=limits)
    name = NAME_PREFIX + unique_id
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = NestedRuntime()

    sandbox = runtime.ensure(spec)
    probe = json.loads(runtime.exec(sandbox, ["python3", "-c", SYSBOX_INSIDE]).stdout)
    first = _ids(name)
    runtime.ensure(spec)
    record = json.loads(
        subprocess.run(
            ["docker", "container", "inspect", name], capture_output=True, text=True
        ).stdout
    )[0]
    host = record["HostConfig"]

    assert host["Runtime"] == SYSBOX_RUNTIME
    assert host["ReadonlyRootfs"] is True and host["CapDrop"] in (None, [])
    assert host["Privileged"] is False
    assert record["Config"]["User"] == "0:0" and host["NetworkMode"] == "none"
    assert host["PidsLimit"] == limits.pids
    assert host["Memory"] == host["MemorySwap"] == limits.memory_mb * 2**20
    assert host["NanoCpus"] == round(limits.cpus * 1e9)
    assert set(host["Tmpfs"]) == {"/tmp", "/run"}
    # From the inside: root, in a user namespace of the sandbox's own, never on the host.
    assert probe["uid"] == 0 and int(probe["cap_eff"], 16) != 0
    assert len(probe["uid_map"]) == 3 and probe["uid_map"][1] != "0", probe["uid_map"]
    assert probe["no_new_privs"] == "1"
    assert probe["root"] == "EROFS" and probe["run"] == "writable"
    assert probe["scratch_mb"] == limits.disk_mb and probe["run_mb"] == RUN_TMPFS_MB
    assert first and _ids(name) == first and _ids(name + "-reference") == []


DIND_IMAGE = "docker:dind@sha256:2e5afaf0dca61bfd7da2939d4d446772b9fdcd2f9da0d18a4613d4a454dfb30c"
"""Pinned by digest (Docker 29.10.2 on Alpine 3.25.1, measured), so that what one host ran can be
run again on the next."""
INNER_CONTAINER = r"""
set -e
dockerd --host=unix:///run/docker.sock > /run/dockerd.log 2>&1 &
i=0
until docker version > /dev/null 2>&1 || [ "$i" -gt 250 ]; do i=$((i + 1)); sleep 0.2; done
if ! docker version > /dev/null 2>&1; then
    echo "the inner daemon did not answer; its last words:" >&2
    tail -n 30 /run/dockerd.log >&2
    exit 1
fi
tar -C / -cf /tmp/inner.tar bin lib etc
docker import /tmp/inner.tar t207-inner:1 > /dev/null
docker run --rm t207-inner:1 sh -c 'echo inner-ok'
"""


@pytest.mark.docker
def test_docker_a_sysbox_sandbox_starts_a_container_of_its_own(
    needs_engine: None, needs_sysbox: None, unique_id: str, no_leftover_sandboxes: list[str]
) -> None:
    # Not run yet either, and the row with the most assumptions: that the inner daemon starts
    # under a read-only root and with no network, that its socket fits the /run mount, and that
    # the sandbox's own busybox is a container image once imported. By Sysbox's source the first
    # is not expected on a host whose Sysbox runs as installed (the module says what and where);
    # the row is what shows it there. When the daemon dies, its own words are on stderr.
    limits = SandboxLimits(cpus=2, memory_mb=2048, pids=1024, disk_mb=256)
    spec = SandboxSpec(sandbox_id=unique_id, image=DIND_IMAGE, limits=limits)
    name = NAME_PREFIX + unique_id
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = NestedRuntime()

    sandbox = runtime.ensure(spec)
    said = runtime.exec(sandbox, ["sh", "-c", INNER_CONTAINER], timeout_s=240)

    assert said.stdout.strip().endswith("inner-ok"), said.stderr[-1500:]


@pytest.mark.docker
def test_docker_the_anonymous_volume_an_image_declares_goes_with_the_sandbox(
    needs_engine: None, needs_gvisor: None, unique_id: str, no_leftover_sandboxes: list[str]
) -> None:
    # An image that declares a VOLUME gets one on the host's disk at every create: a place no
    # limit bounds. Measured through the tier before this row: stop() removed the container and
    # left the volume. T205's line of removal, made live by the tier that exists for such images.
    spec = SandboxSpec(
        sandbox_id=unique_id,
        image=DIND_IMAGE,
        limits=SandboxLimits(cpus=1, memory_mb=128, pids=PIDS_FLOOR, disk_mb=32),
    )
    name = NAME_PREFIX + unique_id
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = ContainerRuntime()

    sandbox = runtime.ensure(spec)
    record = json.loads(
        subprocess.run(
            ["docker", "container", "inspect", name], capture_output=True, text=True
        ).stdout
    )[0]
    volumes = [mount["Name"] for mount in record["Mounts"] if mount["Type"] == "volume"]
    runtime.stop(sandbox)

    assert len(volumes) == 1  # the image declares exactly one
    left = subprocess.run(["docker", "volume", "inspect", volumes[0]], capture_output=True)
    assert left.returncode != 0, f"the volume {volumes[0]} outlived the sandbox"
