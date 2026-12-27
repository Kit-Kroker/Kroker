"""027 T205 (stage BE-2): the life of a sandbox on a recording engine.

`ensure` makes a sandbox, attaches to one that is what its spec asks for, and makes anything
else again; `exec` hands a command its environment by file and says when the sandbox, not the
command, ended; `stop` removes it. Every word the runtime sends is recorded, so each row reads
as the calls the runtime made. The rows of the review's fix pass are here too, each red on the
tree the review read: the trust on attach, the name taken between the look and the make, the
dead sandbox, the edges of a timeout, the bounded output of a flood."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from sdlc.sandbox import (
    ExecResult,
    Sandbox,
    SandboxError,
    SandboxLimits,
    SandboxSpec,
    SandboxSpecError,
    SandboxTier,
    SandboxTimeout,
    SandboxUnavailable,
)
from sdlc.sandbox.container import (
    PIDS_FLOOR,
    SECCOMP_PROFILE,
    SECCOMP_PROFILE_ENV,
    WORKSPACE,
    ContainerRuntime,
    Containment,
    EngineError,
    EngineInfo,
    cli_run,
    create_argv,
    seccomp_profile,
)
from tests.sandbox.recorder import LIMITS, NAME, SPEC, Engine, _runtime

# The fix pass of the review (2026-12-23): every row here was red on the tree the review read.


def test_engine_info_reads_podmans_shape_of_info_too() -> None:
    podman = {
        "host": {"security": {"rootless": True}, "runtimes": {"crun": {"path": "/usr/bin/crun"}}}
    }

    info = EngineInfo.of(podman)

    assert info.runtimes == frozenset({"crun"})
    assert info.rootless is True


def test_where_the_profile_is_follows_the_variable_then_the_checkout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert seccomp_profile({}) == SECCOMP_PROFILE
    assert seccomp_profile({SECCOMP_PROFILE_ENV: "  "}) == SECCOMP_PROFILE
    assert seccomp_profile({SECCOMP_PROFILE_ENV: "/app/deploy/sandbox/seccomp.json"}) == Path(
        "/app/deploy/sandbox/seccomp.json"
    )
    monkeypatch.setenv(SECCOMP_PROFILE_ENV, "/somewhere/else.json")
    assert ContainerRuntime()._seccomp == Path("/somewhere/else.json")


def test_a_double_dash_stands_before_the_image_so_nothing_after_the_flags_is_one() -> None:
    argv = create_argv("docker", NAME, SPEC, Containment.GVISOR, SECCOMP_PROFILE)

    assert argv[argv.index("--") + 1] == SPEC.image
    assert argv.count("--") == 1


def test_an_image_that_could_read_as_an_option_is_refused() -> None:
    with pytest.raises(SandboxSpecError, match="image"):
        SandboxSpec(sandbox_id="sbx_run_t04", image="--privileged").validate()
    with pytest.raises(SandboxSpecError, match="image"):
        SandboxSpec(sandbox_id="sbx_run_t04", image=" -x").validate()


def test_a_disk_limit_at_or_above_the_memory_limit_is_refused() -> None:
    # The writable mount is memory: files there and the task's heap share the memory limit, and
    # exceeding it ends the whole sandbox. A disk limit that cannot be filled hides that.
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    same = SandboxLimits(cpus=1, memory_mb=512, pids=PIDS_FLOOR, disk_mb=512)
    more = SandboxLimits(cpus=1, memory_mb=512, pids=PIDS_FLOOR, disk_mb=1024)

    for limits in (same, more):
        with pytest.raises(SandboxSpecError, match="disk_mb"):
            runtime.ensure(
                SandboxSpec(sandbox_id="sbx_run_t04", image="kroker-sandbox:test", limits=limits)
            )
    assert cli.calls == []


# What attaching costs: before a running container is trusted, one is made by the same words under
# another name, read, and removed. A leftover of an earlier attempt goes first.
REFERENCE = ["rm", "create", "container", "rm"]

THE_WORDS = [
    ({"HostConfig.ReadonlyRootfs": False}, "a writable root"),
    ({"HostConfig.CapDrop": []}, "capabilities kept"),
    ({"HostConfig.NetworkMode": "bridge"}, "a network"),
    ({"HostConfig.Runtime": "runc"}, "another runtime"),
    ({"HostConfig.PidsLimit": 0}, "another limit"),
    ({"Config.User": "0:0"}, "another user"),
    ({"HostConfig.SecurityOpt": []}, "no-new-privileges dropped"),
    ({"HostConfig.MemorySwap": LIMITS.memory_mb * 2 * 2**20}, "swap beyond memory"),
    ({"HostConfig.Binds": ["/:/host"]}, "the host's root mounted in"),
    (
        {"Config.Env": ["HOME=/tmp/home", "TMPDIR=/tmp", "AWS_SECRET_ACCESS_KEY=canary"]},
        "a secret in its configuration",
    ),
    ({"HostConfig.CapAdd": ["SYS_ADMIN"]}, "a capability added"),
    ({"HostConfig.UsernsMode": "host"}, "the host's user namespace"),
    ({"HostConfig.RestartPolicy": {"Name": "always", "MaximumRetryCount": 0}}, "a restart policy"),
    ({"HostConfig.Tmpfs": {"/tmp": "rw,size=128m", "/etc": "rw"}}, "another writable place"),
    ({"HostConfig.OomKillDisable": True}, "the OOM killer turned off"),
]


@pytest.mark.parametrize(("alter", "what"), THE_WORDS)
def test_ensure_makes_again_a_running_container_that_is_not_what_it_would_ask(
    alter: dict[str, Any], what: str
) -> None:
    # Anything can hold the name: a sandbox made before runsc was registered, one made with other
    # words. The engine's whole record of it is compared with the record of a container made by
    # these words; on any difference it is never trusted, never reported as the tier.
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.running(SPEC, Containment.GVISOR, **alter)

    runtime.ensure(SPEC)

    verbs = [call[1] for call in cli.calls if call[1] != "info"]
    assert verbs == ["container", *REFERENCE, "rm", "create", "start", "exec"], what
    assert cli.record["HostConfig"]["ReadonlyRootfs"] is True
    assert cli.record["Config"]["Labels"]["kroker.containment"] == Containment.GVISOR.value


@pytest.mark.parametrize(
    "alter",
    [
        {"Config.Labels": {}},
        {
            "Config.Labels": {
                "kroker.sandbox": "sbx_run_t04",
                "kroker.tier": "container",
                "kroker.containment": "rootless + seccomp",
            }
        },
        {"Config.Image": "another:image"},
    ],
)
def test_ensure_makes_again_a_running_container_that_is_no_sandbox_of_this_spec(
    alter: dict[str, Any],
) -> None:
    # Not the sandbox's own marks: refused before a reference is made.
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.running(SPEC, Containment.GVISOR, **alter)

    runtime.ensure(SPEC)

    verbs = [call[1] for call in cli.calls if call[1] != "info"]
    assert verbs == ["container", "rm", "create", "start", "exec"]


def test_a_gvisor_sandbox_on_a_rootful_engine_says_the_engine_is_rootful() -> None:
    # ADR-29 says "rootless with gVisor": where the engine is not rootless, the sandbox says so.
    rootful, _ = _runtime(runtimes=("runc", "runsc"))
    rootless, _ = _runtime(runtimes=("runc", "runsc"), rootless=True)

    assert rootful.ensure(SPEC).isolation == Containment.GVISOR.value + " on a rootful engine"
    assert rootless.ensure(SPEC).isolation == Containment.GVISOR.value


def test_ensure_attaches_when_the_name_is_taken_by_a_matching_sandbox_as_it_creates() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.conflict = True  # another worker makes it between the look and the make
    cli.on_conflict = lambda: cli.running(SPEC, Containment.GVISOR)

    sandbox = runtime.ensure(SPEC)

    assert sandbox.isolation == Containment.GVISOR.value + " on a rootful engine"
    verbs = [call[1] for call in cli.calls if call[1] != "info"]
    assert verbs == ["container", "create", "container", *REFERENCE, "exec"]


def test_a_name_taken_by_something_else_as_it_creates_is_made_again() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.conflict = True
    cli.on_conflict = lambda: cli.running(SPEC, Containment.GVISOR, **{"Config.Labels": {}})

    runtime.ensure(SPEC)

    verbs = [call[1] for call in cli.calls if call[1] != "info"]
    assert verbs == ["container", "create", "container", "rm", "create", "start", "exec"]


def test_exec_in_a_sandbox_that_is_no_longer_running_is_an_error_naming_it() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    sandbox = runtime.ensure(SPEC)
    cli.record["State"]["Running"] = False  # type: ignore[index]

    with pytest.raises(SandboxError, match="sbx_run_t04.*no longer running"):
        runtime.exec(sandbox, ["python3", "-V"])


def test_a_sandbox_killed_for_its_memory_limit_is_named_so() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    sandbox = runtime.ensure(SPEC)
    cli.record["State"]["Running"] = False  # type: ignore[index]
    cli.record["State"]["OOMKilled"] = True  # type: ignore[index]

    with pytest.raises(SandboxError, match="memory") as killed:
        runtime.exec(sandbox, ["python3", "-V"])
    assert "512" in str(killed.value)


def test_a_command_that_exits_124_on_its_own_is_its_result_not_a_timeout() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    sandbox = runtime.ensure(SPEC)
    cli.exec_answer = subprocess.CompletedProcess([], 124, "", "")

    result = runtime.exec(sandbox, ["sh", "-c", "exit 124"])

    assert result.exit_code == 124


def test_a_bounded_command_that_dies_by_kill_is_a_timeout() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    sandbox = runtime.ensure(SPEC)
    cli.exec_answer = subprocess.CompletedProcess([], 137, "", "")

    with pytest.raises(SandboxTimeout):
        runtime.exec(sandbox, ["sleep", "300"], timeout_s=2)


def test_the_engine_refusing_an_exec_is_an_engine_error() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    sandbox = runtime.ensure(SPEC)
    cli.exec_answer = subprocess.CompletedProcess([], 125, "", "docker daemon is not running")

    with pytest.raises(EngineError, match="docker daemon is not running"):
        runtime.exec(sandbox, ["true"])


def test_an_inspect_answer_that_is_no_record_is_an_engine_error() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.record = {"State": "yes"}  # type: ignore[assignment]

    with pytest.raises(EngineError, match="inspect"):
        runtime.ensure(SPEC)


def test_a_sandbox_whose_workspace_never_appears_is_an_error_naming_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("sdlc.sandbox.container._READY_TIMEOUT_S", 0.2)
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.exec_answer = subprocess.CompletedProcess([], 1, "", "No such file or directory")

    with pytest.raises(SandboxError, match="did not make its workspace"):
        runtime.ensure(SPEC)


def test_stop_refuses_an_id_that_cannot_be_a_name_before_any_word_reaches_the_engine() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))

    with pytest.raises(SandboxSpecError, match="sandbox_id"):
        runtime.stop(Sandbox(sandbox_id="..", tier=SandboxTier.CONTAINER, isolation="x"))
    assert cli.calls == []


def test_a_timeout_that_is_not_positive_is_refused() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    sandbox = runtime.ensure(SPEC)

    for timeout in (0, -1):
        with pytest.raises(SandboxError, match="timeout_s"):
            runtime.exec(sandbox, ["true"], timeout_s=timeout)


def test_the_engine_cli_keeps_a_head_of_a_flood_and_counts_the_rest() -> None:
    flood = [
        sys.executable,
        "-c",
        "import sys; sys.stdout.write('x' * 300_000); sys.stderr.write('y' * 10)",
    ]

    done = cli_run(flood, 60, max_output=100_000)

    assert done.returncode == 0
    assert len(done.stdout) == 100_000
    assert done.stderr == "y" * 10
    assert getattr(done, "dropped", 0) == 200_000


def test_the_engine_cli_survives_output_that_is_not_utf_8() -> None:
    raw = [
        sys.executable,
        "-c",
        "import sys; sys.stdout.buffer.write(b'ok\\xff\\xfe'); sys.stdout.flush()",
    ]

    done = cli_run(raw, 60)

    assert done.returncode == 0
    assert done.stdout.startswith("ok")
    assert "\ufffd" in done.stdout


def test_limits_that_are_not_finite_are_refused() -> None:
    for cpus in (float("nan"), float("inf")):
        with pytest.raises(SandboxSpecError, match="cpus"):
            SandboxLimits(cpus=cpus).validate()


def test_an_environment_value_with_a_nul_is_refused() -> None:
    with pytest.raises(SandboxSpecError, match="env"):
        SandboxSpec(sandbox_id="sbx_run_t04", image="x", env={"A": "b\x00c"}).validate()


# The sandbox's life, on the recording CLI.
def test_ensure_creates_and_starts_what_is_absent_then_waits_for_the_workspace() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))

    sandbox = runtime.ensure(SPEC)

    assert sandbox.tier is SandboxTier.CONTAINER
    assert sandbox.isolation == Containment.GVISOR.value + " on a rootful engine"
    assert [call[1:3] for call in cli.calls] == [
        ("info", "--format"),
        ("container", "inspect"),
        ("create", "--name"),
        ("start", NAME),
        ("exec", NAME),
    ]


def test_ensure_attaches_to_a_running_sandbox_that_is_what_it_would_ask() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.running(SPEC, Containment.GVISOR)

    sandbox = runtime.ensure(SPEC)

    assert sandbox.isolation == Containment.GVISOR.value + " on a rootful engine"
    # attach: the look, then a reference made, read and removed, then the wait for the workspace
    assert [call[1] for call in cli.calls if call[1] != "info"] == ["container", *REFERENCE, "exec"]


def test_ensure_makes_a_sandbox_again_when_it_is_not_running() -> None:
    # A stopped sandbox holds nothing (its writable place was memory) and may carry an older
    # configuration: it is removed and made again with today's flags, never merely restarted.
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.running(SPEC, Containment.GVISOR)
    cli.record["State"]["Running"] = False  # type: ignore[index]

    sandbox = runtime.ensure(SPEC)

    assert sandbox.isolation == Containment.GVISOR.value + " on a rootful engine"
    assert [call[1] for call in cli.calls if call[1] != "info"] == [
        "container",
        "rm",
        "create",
        "start",
        "exec",
    ]


def test_the_rootless_sandbox_is_created_with_the_profile_and_says_how_it_is_held(
    tmp_path: Path,
) -> None:
    profile = tmp_path / "seccomp.json"
    profile.write_text("{}", encoding="utf-8")
    cli = Engine(rootless=True)
    runtime = ContainerRuntime(seccomp=profile, run=cli)

    sandbox = runtime.ensure(SPEC)

    assert sandbox.isolation == Containment.ROOTLESS_SECCOMP.value
    create = next(call for call in cli.calls if call[1] == "create")
    assert f"seccomp={profile}" in create


def test_on_an_engine_with_neither_the_tier_refuses_before_any_container_is_named() -> None:
    runtime, cli = _runtime()

    with pytest.raises(SandboxUnavailable, match="rootless"):
        runtime.available()
    with pytest.raises(SandboxUnavailable):
        runtime.ensure(SPEC)
    assert all(call[1] == "info" for call in cli.calls)


def test_a_pids_limit_too_small_for_the_sandbox_itself_is_refused_by_the_measurement() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    small = SandboxSpec(
        sandbox_id="sbx_run_t04", image="kroker-sandbox:test", limits=SandboxLimits(pids=16)
    )

    assert PIDS_FLOOR > 16
    with pytest.raises(SandboxSpecError) as refused:
        runtime.ensure(small)
    said = str(refused.value)
    assert "pids" in said and "gVisor" in said and str(PIDS_FLOOR) in said
    assert cli.calls == []


def test_exec_hands_the_spec_environment_by_file_and_names_the_workspace() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    sandbox = runtime.ensure(SPEC)

    result = runtime.exec(sandbox, ["python3", "-V"])

    assert isinstance(result, ExecResult)
    assert cli.environments == [{"TASK_SECRET": "s3"}]
    assert cli.calls[-1][1:5] == ("exec", "--workdir", WORKSPACE, "--env-file")


def test_a_sandbox_this_runtime_never_ensured_cannot_be_executed_in() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    stranger = Sandbox(
        sandbox_id="sbx_other", tier=SandboxTier.CONTAINER, isolation=Containment.GVISOR.value
    )

    with pytest.raises(SandboxError, match="sbx_other"):
        runtime.exec(stranger, ["true"])
    assert cli.calls == []


def test_stop_removes_the_container_and_forgets_the_sandbox() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    sandbox = runtime.ensure(SPEC)
    before = len(cli.calls)

    runtime.stop(sandbox)

    assert cli.calls[before] == ("docker", "rm", "--force", "--volumes", NAME)
    with pytest.raises(SandboxError, match="sbx_run_t04"):
        runtime.exec(sandbox, ["true"])


def test_an_engine_failure_is_raised_with_its_stderr_naming_the_verb() -> None:
    runtime, cli = _runtime(runtimes=("runc", "runsc"))
    cli.fail["create"] = "no space left on device"

    with pytest.raises(EngineError) as failed:
        runtime.ensure(SPEC)

    assert "create" in str(failed.value) and "no space left on device" in str(failed.value)
    assert failed.value.returncode == 125
