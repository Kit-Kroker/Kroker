"""027 T207 (stage BE-2): the strong tiers, ``container-nested`` (Sysbox) and ``microvm`` (Kata)
(FR-PLT-022, concept §14.5).

Both are the container tier under another runtime: chosen only when the host offers that runtime,
and a missing one is a named refusal, never a quieter delivery of another tier. The rows that need
no engine drive a recording engine and read the words the runtime sends. The engine rows ask a real
one: the Kata rows run where the engine starts a Kata sandbox (here under the containerd shim's
name, which the engine's list does not show), the Sysbox rows where it offers ``sysbox-runc``;
elsewhere each skips by name and says so. They are in ``test_strong_tiers_engine.py``. What is
measured on this host and what rests on Sysbox's documents alone is on
``docs/operations/sandbox.md``."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Sequence
from typing import Any

import pytest

from sdlc.profile import PROD
from sdlc.sandbox import (
    SandboxError,
    SandboxLimits,
    SandboxSpec,
    SandboxSpecError,
    SandboxTier,
    SandboxTimeout,
    SandboxUnavailable,
)
from sdlc.sandbox.container import (
    KATA_PREFIX,
    KATA_RUNTIME,
    KATA_SHIM_RUNTIME,
    KEEPER,
    PIDS_FLOOR,
    RUN_TMPFS_MB,
    SECCOMP_PROFILE,
    SYSBOX_RUNTIME,
    ContainerRuntime,
    Containment,
    EngineError,
    EngineInfo,
    create_argv,
)
from sdlc.sandbox.microvm import KATA_MEMORY_FLOOR_MB, MicrovmRuntime, kata_runtime
from sdlc.sandbox.nested import NestedRuntime
from sdlc.sandbox.policy import BUILT_TIERS, SANDBOX_TIER_ENV, check_sandbox_tier, runtime_for
from tests.sandbox.recorder import LIMITS, NAME, SPEC, Engine

SHIM = "containerd-shim-kata-v2"
NO_SHIM_SAID = (
    "Error response from daemon: failed to create task for container: failed to start shim: "
    f'failed to resolve runtime path: runtime "{KATA_SHIM_RUNTIME}" binary not installed "{SHIM}": '
    "file does not exist"
)
NO_RUNTIME_SAID = f"Error response from daemon: unknown or invalid runtime name: {KATA_RUNTIME}"


def _nested(**engine: Any) -> tuple[NestedRuntime, Engine]:
    cli = Engine(**engine)
    return NestedRuntime(engine="docker", run=cli), cli


def _microvm(**engine: Any) -> tuple[MicrovmRuntime, Engine]:
    cli = Engine(**engine)
    return MicrovmRuntime(engine="docker", run=cli), cli


def _container(**engine: Any) -> tuple[ContainerRuntime, Engine]:
    cli = Engine(**engine)
    return ContainerRuntime(engine="docker", seccomp=SECCOMP_PROFILE, run=cli), cli


def _created(cli: Engine, name: str = NAME) -> list[str]:
    """The words that made the sandbox (or the reference under ``name``)."""
    return list(next(call for call in cli.calls if call[1] == "create" and name in call))


def _no_shim(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)


def _shim(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/local/bin/{name}")


# The words of each tier.


def test_the_nested_tier_sends_the_container_tier_s_words_with_five_changes_and_no_other() -> None:
    # Sysbox's own rule: a system container's init owned by root has every capability, inside its
    # user namespace only, and one owned by another user has none, which would stop the inner
    # Docker. A seccomp profile it does not take, and --cap-drop it does not honor. So, against the
    # gVisor delivery, the words differ in five places and nowhere else: the runtime's name,
    # --cap-drop gone, the sandbox root inside whatever user the image names, /run added for the
    # inner Docker's socket, and the label naming the delivery. Everything else is the container
    # tier's, the environment, the limits, the keeper included.
    runtime, cli = _nested(runtimes=("runc", SYSBOX_RUNTIME))

    runtime.ensure(SPEC)

    words = _created(cli)
    expected = create_argv(
        "docker", NAME, SPEC, Containment.GVISOR, SECCOMP_PROFILE, tier=SandboxTier.CONTAINER_NESTED
    )
    expected[expected.index("--runtime") + 1] = SYSBOX_RUNTIME
    at = expected.index("--cap-drop")
    del expected[at : at + 2]
    expected[expected.index("--user") + 1] = "0:0"
    at = expected.index("--tmpfs") + 2
    expected[at:at] = ["--tmpfs", f"/run:rw,nosuid,nodev,size={RUN_TMPFS_MB}m,mode=755"]
    at = expected.index(f"kroker.containment={Containment.GVISOR.value}")
    expected[at] = f"kroker.containment={Containment.SYSBOX.value}"
    assert words == expected
    # And by their own words, since both sides above come from the one function: a word that every
    # delivery shares is pinned here for this one, where the comparison cannot see it move.
    assert words[:4] == ["docker", "create", "--name", NAME]
    for flag, value in (
        ("--pids-limit", str(LIMITS.pids)),
        ("--memory", f"{LIMITS.memory_mb}m"),
        ("--memory-swap", f"{LIMITS.memory_mb}m"),
        ("--cpus", f"{LIMITS.cpus:g}"),
    ):
        assert words.count(flag) == 1 and words[words.index(flag) + 1] == value
    assert words.count("--env") == 2
    assert [words[i + 1] for i, word in enumerate(words) if word == "--env"] == [
        "HOME=/tmp/home",
        "TMPDIR=/tmp",
    ]
    assert words.count("--") == 1
    assert words[words.index("--") :] == ["--", SPEC.image, "sh", "-c", KEEPER]
    for weaker in ("--privileged", "--userns", "--pid=host", "--net=host"):
        assert weaker not in " ".join(words)


def test_the_microvm_tier_asks_for_kata_and_every_hardening_of_the_container_tier() -> None:
    runtime, cli = _microvm(runtimes=("runc", KATA_RUNTIME))

    runtime.ensure(SPEC)

    words = _created(cli)
    assert words[words.index("--runtime") + 1] == KATA_RUNTIME
    # The runtime and its own label are the only words that differ from the gVisor delivery.
    with_kata = list(words)
    with_kata[with_kata.index("--runtime") + 1] = "runsc"
    label = with_kata.index(f"kroker.containment={Containment.KATA.value}")
    with_kata[label] = f"kroker.containment={Containment.GVISOR.value}"
    assert with_kata == create_argv(
        "docker", NAME, SPEC, Containment.GVISOR, SECCOMP_PROFILE, tier=SandboxTier.MICROVM
    )


@pytest.mark.parametrize(
    ("runtimes", "asked"),
    [
        (("runc", "kata-qemu", "kata-clh"), "kata-clh"),
        (("runc", "kata-qemu", KATA_RUNTIME), KATA_RUNTIME),
        (("runc", KATA_PREFIX + "fc"), "kata-fc"),
    ],
)
def test_the_microvm_tier_takes_kata_runtime_first_and_then_any_kata_name_by_order(
    runtimes: tuple[str, ...], asked: str
) -> None:
    assert kata_runtime(runtimes) == asked
    runtime, cli = _microvm(runtimes=runtimes)

    sandbox = runtime.ensure(SPEC)

    assert _created(cli)[_created(cli).index("--runtime") + 1] == asked
    assert sandbox.isolation == f"Kata ({asked})"


def test_kata_runtime_is_none_where_no_name_says_kata() -> None:
    assert kata_runtime(("runc", "runsc", SYSBOX_RUNTIME)) is None
    assert kata_runtime(()) is None


def test_the_kata_words_name_the_containerd_shim_where_no_listed_name_is_given() -> None:
    words = create_argv("docker", NAME, SPEC, Containment.KATA, SECCOMP_PROFILE)

    assert words[words.index("--runtime") + 1] == KATA_SHIM_RUNTIME


def test_without_a_listed_kata_the_microvm_tier_asks_for_the_containerd_shim_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Measured: the engine does not list that name, and starts a sandbox under it.
    _shim(monkeypatch)
    runtime, cli = _microvm(runtimes=("runc", "runsc"))

    sandbox = runtime.ensure(SPEC)

    assert _created(cli)[_created(cli).index("--runtime") + 1] == KATA_SHIM_RUNTIME
    assert sandbox.isolation == f"Kata ({KATA_SHIM_RUNTIME})"


def test_the_labels_and_the_sandbox_name_the_tier_and_how_it_was_delivered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _shim(monkeypatch)
    nested, nested_cli = _nested(runtimes=("runc", SYSBOX_RUNTIME))
    microvm, microvm_cli = _microvm(runtimes=("runc",))

    sysbox = nested.ensure(SPEC)
    kata = microvm.ensure(SPEC)

    assert (sysbox.tier, sysbox.isolation) == (
        SandboxTier.CONTAINER_NESTED,
        f"Sysbox ({SYSBOX_RUNTIME})",
    )
    assert (kata.tier, kata.isolation) == (SandboxTier.MICROVM, f"Kata ({KATA_SHIM_RUNTIME})")
    for words, tier, delivery in (
        (_created(nested_cli), "container-nested", Containment.SYSBOX.value),
        (_created(microvm_cli), "microvm", Containment.KATA.value),
    ):
        labels = dict(w.split("=", 1) for w in words if w.startswith("kroker."))
        assert labels == {
            "kroker.sandbox": SPEC.sandbox_id,
            "kroker.tier": tier,
            "kroker.containment": delivery,
        }


# A missing runtime is a named refusal, never a weaker tier.
def test_where_the_engine_offers_no_sysbox_the_nested_tier_refuses_by_name() -> None:
    runtime, cli = _nested(runtimes=("runc", "runsc"))

    with pytest.raises(SandboxUnavailable, match="Sysbox") as refused:
        runtime.ensure(SPEC)

    assert SYSBOX_RUNTIME in str(refused.value)
    # nothing was made or started before the refusal; the engine was only asked what it offers
    assert [c for c in cli.calls if c[1] != "info"] == []


@pytest.mark.parametrize("engine", ["podman", "/usr/bin/docker"])
def test_the_microvm_tier_refuses_another_engine_since_kata_does_not_support_podman(
    engine: str,
) -> None:
    runtime = MicrovmRuntime(engine=engine, run=Engine(runtimes=(KATA_RUNTIME,)))

    with pytest.raises(SandboxUnavailable, match=f"this runtime was given {engine!r}") as refused:
        runtime.available()
    assert "Podman" in str(refused.value)


def test_the_nested_tier_refuses_a_rootless_engine_since_sysbox_runs_as_root_on_the_host() -> None:
    runtime, _ = _nested(runtimes=("runc", SYSBOX_RUNTIME), rootless=True)

    with pytest.raises(SandboxUnavailable, match="rootful"):
        runtime.available()


def test_where_no_kata_is_listed_and_no_shim_is_installed_the_microvm_tier_refuses_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _no_shim(monkeypatch)
    runtime, cli = _microvm(runtimes=("runc", "runsc"))

    with pytest.raises(SandboxUnavailable, match="Kata") as refused:
        runtime.ensure(SPEC)

    assert KATA_RUNTIME in str(refused.value) and KATA_SHIM_RUNTIME in str(refused.value)
    assert [c for c in cli.calls if c[1] != "info"] == []


def test_the_shim_on_the_path_is_what_the_microvm_tier_takes_for_offered_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _no_shim(monkeypatch)
    runtime, _ = _microvm(runtimes=("runc",))

    with pytest.raises(SandboxUnavailable, match="Kata"):
        runtime.available()

    _shim(monkeypatch)

    runtime.available()  # offered by the shim's presence; the first sandbox proves it


def test_the_container_tier_never_takes_sysbox_or_kata_as_its_delivery() -> None:
    runtime = ContainerRuntime(
        engine="docker",
        seccomp=SECCOMP_PROFILE,
        run=Engine(runtimes=("runc", SYSBOX_RUNTIME, KATA_RUNTIME)),
    )

    with pytest.raises(SandboxUnavailable, match="gVisor") as refused:
        runtime.ensure(SPEC)
    assert "rootless" in str(refused.value)


# What the doctor asks a tier (src/sdlc/doctor/checks.py): the answer from what the engine says of
# itself, and nothing made for it.
@pytest.mark.parametrize(
    ("make", "runtimes", "delivery"),
    [
        (_nested, ("runc", SYSBOX_RUNTIME), Containment.SYSBOX),
        (_microvm, ("runc", KATA_RUNTIME), Containment.KATA),
    ],
)
def test_delivery_answers_from_what_the_engine_says_of_itself_and_asks_nothing_else(
    make: Any, runtimes: tuple[str, ...], delivery: Containment
) -> None:
    runtime, cli = make(runtimes=runtimes)

    assert runtime.delivery(EngineInfo(frozenset(runtimes), False)) is delivery
    assert cli.calls == []


def test_delivery_is_the_refusal_where_the_engine_offers_nothing_for_the_tier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _no_shim(monkeypatch)  # a host may have the shim: there the tier is offered (the rows above)
    nested, _ = _nested(runtimes=("runc",))
    microvm, _ = _microvm(runtimes=("runc",))

    with pytest.raises(SandboxUnavailable, match="Sysbox"):
        nested.delivery(EngineInfo(frozenset({"runc"}), False))
    with pytest.raises(SandboxUnavailable, match="Kata"):
        microvm.delivery(EngineInfo(frozenset({"runc"}), False))


@pytest.mark.parametrize(
    ("make", "runtimes", "the_tier", "no_longer"),
    [
        (
            _microvm,
            ("runc", KATA_RUNTIME),
            "Kata",
            f"unknown or invalid runtime name: {KATA_RUNTIME}",
        ),
        (
            _nested,
            ("runc", SYSBOX_RUNTIME),
            "Sysbox",
            f"unknown or invalid runtime name: {SYSBOX_RUNTIME}",
        ),
    ],
)
def test_a_create_the_engine_refuses_for_a_runtime_it_no_longer_knows_is_the_host_s_refusal(
    make: Any, runtimes: tuple[str, ...], the_tier: str, no_longer: str
) -> None:
    # Listed when asked what it offers, and gone when asked for: the engine's own words for a
    # runtime it has not are the host's refusal, with the words in it.
    runtime, cli = make(runtimes=runtimes)
    cli.fail = {"create": f"Error response from daemon: {no_longer}"}

    with pytest.raises(SandboxUnavailable, match=the_tier) as refused:
        runtime.ensure(SPEC)
    assert no_longer in str(refused.value)


def test_a_start_that_finds_no_shim_is_the_host_s_refusal_and_the_container_is_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Measured: the engine creates a container under a shim's name it has not, and fails at start.
    _shim(monkeypatch)
    runtime, cli = _microvm(runtimes=("runc",))
    cli.fail = {"start": NO_SHIM_SAID}

    with pytest.raises(SandboxUnavailable, match=SHIM) as refused:
        runtime.ensure(SPEC)
    assert "Kata" in str(refused.value)
    assert "is still there" not in str(refused.value)  # the removal succeeded
    assert cli.records == {}  # the container the engine did create is gone
    assert any(call[1] == "rm" and NAME in call for call in cli.calls)


def test_an_engine_failure_that_is_not_about_the_runtime_stays_the_engine_s() -> None:
    runtime, cli = _microvm(runtimes=("runc", KATA_RUNTIME))
    cli.fail = {"create": "Error response from daemon: no space left on device"}

    with pytest.raises(EngineError, match="no space left") as refused:
        runtime.ensure(SPEC)
    assert not isinstance(refused.value, SandboxUnavailable)


# Attaching: the engine's whole record is compared, the runtime in it.
@pytest.mark.parametrize(
    ("make", "runtimes", "containment", "words", "delivery"),
    [
        (
            _nested,
            ("runc", SYSBOX_RUNTIME),
            Containment.SYSBOX,
            {"tier": SandboxTier.CONTAINER_NESTED},
            f"Sysbox ({SYSBOX_RUNTIME})",
        ),
        (
            _microvm,
            ("runc", KATA_RUNTIME),
            Containment.KATA,
            {"runtime": KATA_RUNTIME, "tier": SandboxTier.MICROVM},
            f"Kata ({KATA_RUNTIME})",
        ),
    ],
    ids=["nested", "microvm"],
)
def test_ensure_attaches_to_a_running_sandbox_made_by_the_same_words(
    make: Any,
    runtimes: tuple[str, ...],
    containment: Containment,
    words: dict[str, Any],
    delivery: str,
) -> None:
    # For Kata the reference must be made from the engine's own list of this call: with an empty
    # one the words would name the shim, and a sandbox made under a listed name would be remade.
    runtime, cli = make(runtimes=runtimes)
    cli.running(SPEC, containment, words=words)
    reference = NAME + "-reference"

    sandbox = runtime.ensure(SPEC)

    assert sandbox.isolation == delivery
    assert [c[1] for c in cli.calls if c[1] in ("create", "rm")] == ["rm", "create", "rm"]
    asked = _created(cli, reference)
    assert asked[asked.index("--runtime") + 1] == runtimes[-1]
    assert cli.records[NAME]["State"]["Running"] is True
    assert cli.records[NAME]["HostConfig"]["Runtime"] == runtimes[-1]


@pytest.mark.parametrize("make", [_nested, _microvm])
def test_a_running_container_with_the_container_tier_s_words_is_made_again(
    make: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _shim(monkeypatch)
    runtime, cli = make(runtimes=("runc", SYSBOX_RUNTIME))
    cli.running(SPEC, Containment.GVISOR)  # a gVisor sandbox of that name, from before

    runtime.ensure(SPEC)

    removes = [c for c in cli.calls if c[1] == "rm" and NAME in c]
    assert len(removes) == 1  # the stranger went; the reference's removal is its own
    assert cli.records[NAME]["HostConfig"]["Runtime"] != "runsc"


def test_a_running_kata_sandbox_made_with_another_kata_name_is_made_again() -> None:
    runtime, cli = _microvm(runtimes=("runc", "kata-qemu", KATA_RUNTIME))
    cli.running(SPEC, Containment.KATA, words={"runtime": "kata-qemu", "tier": SandboxTier.MICROVM})

    runtime.ensure(SPEC)

    assert len([c for c in cli.calls if c[1] == "create" and NAME in c]) == 1
    assert cli.records[NAME]["HostConfig"]["Runtime"] == KATA_RUNTIME


# The limits of the container tier, kept.
@pytest.mark.parametrize("make", [_nested, _microvm])
@pytest.mark.parametrize(
    "limits", [SandboxLimits(pids=PIDS_FLOOR - 1), SandboxLimits(memory_mb=512, disk_mb=512)]
)
def test_the_strong_tiers_keep_the_limits_and_their_refusals(
    make: Any, limits: SandboxLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    _shim(monkeypatch)
    runtime, cli = make(runtimes=("runc", SYSBOX_RUNTIME, KATA_RUNTIME))

    with pytest.raises(SandboxSpecError, match="pids|disk_mb"):
        runtime.ensure(SandboxSpec(sandbox_id=SPEC.sandbox_id, image=SPEC.image, limits=limits))
    assert cli.calls == []


def test_the_writable_mounts_of_the_nested_tier_are_memory_so_the_refusal_counts_them_too() -> None:
    runtime, _ = _nested(runtimes=("runc", SYSBOX_RUNTIME))
    limits = SandboxLimits(memory_mb=512, disk_mb=512 - RUN_TMPFS_MB)

    with pytest.raises(SandboxSpecError, match="disk_mb"):
        runtime.ensure(SandboxSpec(sandbox_id=SPEC.sandbox_id, image=SPEC.image, limits=limits))


def test_a_command_and_the_stop_of_a_nested_sandbox_follow_the_container_tier() -> None:
    runtime, cli = _nested(runtimes=("runc", SYSBOX_RUNTIME))
    sandbox = runtime.ensure(SPEC)

    result = runtime.exec(sandbox, ["python3", "-c", "print(1)"], timeout_s=5)

    assert result.exit_code == 0
    asked = next(call for call in cli.calls if call[1] == "exec" and "--env-file" in call)
    at = asked.index("timeout")
    assert list(asked[at : at + 4]) == ["timeout", "-k", "5", "5"]
    assert asked[asked.index("--workdir") + 1] == "/tmp/workspace"
    runtime.stop(sandbox)
    assert any(call[1] == "rm" and call[-1] == NAME for call in cli.calls)
    with pytest.raises(SandboxError, match="not ensured"):
        runtime.exec(sandbox, ["python3", "-c", "print(1)"])


# The policy: every tier is built now.
def test_every_tier_is_built_and_the_strong_two_boot_a_worker_under_prod() -> None:
    assert BUILT_TIERS == (
        SandboxTier.SCRIPT,
        SandboxTier.CONTAINER,
        SandboxTier.CONTAINER_NESTED,
        SandboxTier.MICROVM,
        SandboxTier.PROCESS,
    )
    assert isinstance(runtime_for(SandboxTier.CONTAINER_NESTED), NestedRuntime)
    assert isinstance(runtime_for("microvm"), MicrovmRuntime)
    for tier in (SandboxTier.CONTAINER, SandboxTier.CONTAINER_NESTED, SandboxTier.MICROVM):
        assert check_sandbox_tier({"KROKER_PROFILE": PROD, SANDBOX_TIER_ENV: tier.value}) is tier


def test_no_tier_is_refused_at_boot_as_not_built() -> None:
    from sdlc.sandbox import policy

    assert not hasattr(policy, "UNBUILT")
    for tier in (SandboxTier.CONTAINER, SandboxTier.CONTAINER_NESTED, SandboxTier.MICROVM):
        assert check_sandbox_tier({SANDBOX_TIER_ENV: tier.value}) is tier


# What the review of round 1 measured: a start that fails for a reason of the host's own.
VSOCK_SAID = (
    "Error response from daemon: failed to create task for container: failed to create shim task: "
    'Others("failed to handle message start sandbox: connect to agent server: vsock: failed to '
    'connect within 10s"'
)


@pytest.mark.parametrize(
    ("make", "runtimes", "delivery"),
    [
        (_container, ("runc", "runsc"), "gVisor (runsc) on a rootful engine"),
        (_nested, ("runc", SYSBOX_RUNTIME), f"Sysbox ({SYSBOX_RUNTIME})"),
        (_microvm, ("runc", KATA_RUNTIME), f"Kata ({KATA_RUNTIME})"),
    ],
    ids=["container", "nested", "microvm"],
)
def test_a_start_that_fails_for_any_other_reason_removes_the_container_and_names_the_tier(
    make: Any, runtimes: tuple[str, ...], delivery: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Measured: a Kata VM with too little memory is created, and its start fails after ten seconds
    # in the engine's own words, which are not the words for a missing runtime. The container the
    # engine made for it goes, volumes included, and what is raised says which tier, delivered how.
    _shim(monkeypatch)
    runtime, cli = make(runtimes=runtimes)
    cli.fail = {"start": VSOCK_SAID}

    with pytest.raises(EngineError, match="could not be started") as refused:
        runtime.ensure(SPEC)
    assert not isinstance(refused.value, SandboxUnavailable)
    said = str(refused.value)
    assert f"the {runtime.tier.value} tier, delivered as {delivery}, could not be started" in said
    assert "vsock: failed to connect" in said and "is removed" in said
    assert cli.records == {}
    assert ("docker", "rm", "--force", "--volumes", NAME) in cli.calls


def test_a_start_whose_container_cannot_be_removed_says_so_and_how_to_remove_it() -> None:
    runtime, cli = _microvm(runtimes=("runc", KATA_RUNTIME))
    cli.fail = {"start": VSOCK_SAID, "rm": "Error response from daemon: removal failed"}

    with pytest.raises(EngineError, match="could not be started") as refused:
        runtime.ensure(SPEC)
    said = str(refused.value)
    assert "could not be removed" in said and "is removed" not in said
    assert "removal failed" in said and f"docker rm --force --volumes {NAME}" in said
    assert "vsock: failed to connect" in said  # the start's own words are not lost


def test_a_removal_that_times_out_does_not_replace_the_start_s_own_failure() -> None:
    cli = Engine(runtimes=("runc", KATA_RUNTIME))
    cli.fail = {"start": VSOCK_SAID}

    def run(argv: Sequence[str], timeout: float | None) -> subprocess.CompletedProcess[str]:
        if argv[1] == "rm":
            raise SandboxTimeout("docker rm was given 120 s and was still running")
        return cli(argv, timeout)

    runtime = MicrovmRuntime(engine="docker", run=run)

    with pytest.raises(EngineError, match="vsock: failed to connect") as refused:
        runtime.ensure(SPEC)
    assert "could not be removed" in str(refused.value)


def test_a_missing_runtime_whose_container_stays_is_refused_with_that_said(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _shim(monkeypatch)
    runtime, cli = _microvm(runtimes=("runc",))
    cli.fail = {"start": NO_SHIM_SAID, "rm": "Error response from daemon: removal failed"}

    with pytest.raises(SandboxUnavailable, match="Kata") as refused:
        runtime.ensure(SPEC)
    said = str(refused.value)
    assert "is still there" in said and f"docker rm --force --volumes {NAME}" in said


def test_a_nested_start_that_fails_in_the_engine_s_own_words_is_not_read_as_a_missing_sysbox() -> (
    None
):
    # sysbox-runc is a runtime the engine starts through its own runc shim. Those words, about a
    # containerd shim the engine has not, can only be about the engine itself, not about Sysbox.
    runtime, cli = _nested(runtimes=("runc", SYSBOX_RUNTIME))
    cli.fail = {"start": NO_SHIM_SAID}

    with pytest.raises(EngineError, match="container-nested") as refused:
        runtime.ensure(SPEC)
    assert "has no runtime named" not in str(refused.value)
    assert cli.records == {}


def test_a_start_that_times_out_removes_the_container_and_names_the_tier() -> None:
    # Not seen on an engine yet (Kata's own budget is ten seconds): the engine's start given its
    # 180 s and still running. The container this call made goes all the same, and what is raised
    # stays a timeout, naming the tier.
    cli = Engine(runtimes=("runc", KATA_RUNTIME))

    def run(argv: Sequence[str], timeout: float | None) -> subprocess.CompletedProcess[str]:
        if argv[1] == "start":
            raise SandboxTimeout("docker start was given 180 s and was still running")
        return cli(argv, timeout)

    runtime = MicrovmRuntime(engine="docker", run=run)

    with pytest.raises(SandboxTimeout, match="the microvm tier, delivered as Kata") as refused:
        runtime.ensure(SPEC)
    assert "is removed" in str(refused.value) and "still running" in str(refused.value)
    assert cli.records == {}


def test_a_kata_sandbox_below_the_memory_it_boots_with_is_refused_before_the_engine_is_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Measured: a VM of 32 MiB never came up, and the engine said so after 10.6 s; one of 64 MiB
    # did, in 9.5 s. Nothing between was measured: the floor is the smallest that booted.
    _shim(monkeypatch)
    runtime, cli = _microvm(runtimes=("runc",))
    small = SandboxLimits(cpus=1, memory_mb=KATA_MEMORY_FLOOR_MB - 1, pids=PIDS_FLOOR, disk_mb=16)
    no = SandboxSpec(sandbox_id=SPEC.sandbox_id, image=SPEC.image, limits=small)

    with pytest.raises(
        SandboxSpecError, match=f"^limits.memory_mb = {KATA_MEMORY_FLOOR_MB - 1}: a sandbox of the "
    ) as refused:
        runtime.ensure(no)
    assert "Kata" in str(refused.value) and f"{KATA_MEMORY_FLOOR_MB} MiB" in str(refused.value)
    assert cli.calls == []  # not even asked what it offers
    # The floor comes first: with a disk as small, the old tree refused the disk and hid it.
    both = SandboxSpec(
        sandbox_id=SPEC.sandbox_id,
        image=SPEC.image,
        limits=SandboxLimits(cpus=1, memory_mb=32, pids=PIDS_FLOOR, disk_mb=32),
    )
    with pytest.raises(
        SandboxSpecError, match="^limits.memory_mb = 32: a sandbox of the microvm tier"
    ) as refused:
        runtime.ensure(both)
    assert "disk_mb" not in str(refused.value)
    boots = SandboxSpec(
        sandbox_id=SPEC.sandbox_id,
        image=SPEC.image,
        limits=SandboxLimits(cpus=1, memory_mb=KATA_MEMORY_FLOOR_MB, pids=PIDS_FLOOR, disk_mb=16),
    )
    assert runtime.ensure(boots).tier is SandboxTier.MICROVM


def test_the_pids_floor_says_where_it_was_measured_and_that_it_is_a_convention_elsewhere() -> None:
    runtime, _ = _microvm(runtimes=("runc", KATA_RUNTIME))
    small = SandboxSpec(sandbox_id=SPEC.sandbox_id, image=SPEC.image, limits=SandboxLimits(pids=16))

    with pytest.raises(SandboxSpecError, match="pids = 16") as refused:
        runtime.ensure(small)
    said = str(refused.value)
    assert "gVisor" in said and "Kata" in said and "convention" in said


def test_the_words_follow_what_the_engine_says_at_each_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The name the words ask for is read from the engine's list at every call; a runtime keeps
    # nothing of one call for the next.
    _shim(monkeypatch)
    runtime, cli = _microvm(runtimes=("runc", "kata-qemu"))
    runtime.ensure(SPEC)
    cli.runtimes = ("runc",)  # the engine's list changed, as between two tasks
    runtime.ensure(SPEC)
    asked = [
        call[call.index("--runtime") + 1]
        for call in cli.calls
        if call[1] == "create" and NAME in call
    ]
    assert asked == ["kata-qemu", KATA_SHIM_RUNTIME]
