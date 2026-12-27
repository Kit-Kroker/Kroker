"""027 T207: the doctor's row "sandbox runtimes" -- what the engine offers among gVisor, Sysbox
and Kata, and whether the tier a worker is configured for can be delivered on this host."""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from sdlc.doctor import checks
from sdlc.doctor.models import Status
from sdlc.profile import PROD
from sdlc.sandbox import container
from sdlc.sandbox.container import (
    KATA_RUNTIME,
    KATA_SHIM_RUNTIME,
    SYSBOX_RUNTIME,
    EngineError,
    EngineInfo,
)
from sdlc.sandbox.policy import (
    EGRESS_NETWORK,
    SANDBOX_EGRESS_ENV,
    SANDBOX_IMAGE_ENV,
    SANDBOX_NETWORK_ENV,
    SANDBOX_TIER_ENV,
)

SHIM = "containerd-shim-kata-v2"


@pytest.fixture(autouse=True)
def _an_install_with_its_image(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every row's install names its image, as a wired one does (027 T209); a row that needs no
    image says so through ``_check``."""
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, "kroker-sandbox:row")


def _engine(
    monkeypatch: pytest.MonkeyPatch,
    *,
    runtimes: tuple[str, ...] = ("runc", "runsc"),
    rootless: bool = False,
    silent: bool = False,
    shim: bool = False,
) -> None:
    """What the engine says when asked, and whether the containerd shim is on the path."""

    def info(engine: str) -> EngineInfo:
        if silent:
            raise EngineError(
                f"{engine} info failed with exit 1: cannot connect to the Docker daemon",
                returncode=1,
            )
        return EngineInfo(frozenset(runtimes), rootless)

    monkeypatch.setattr(container, "engine_info", info)
    monkeypatch.setattr(container, "egress_trouble", lambda egress, run=None, engine="docker": None)
    monkeypatch.setattr(
        shutil, "which", (lambda name: f"/usr/local/bin/{name}") if shim else (lambda _name: None)
    )


def _check(
    monkeypatch: pytest.MonkeyPatch,
    tier: str | None = None,
    profile: str | None = None,
    image: str | None = "kroker-sandbox:row",
) -> checks.CheckResult:
    """The row as an install with its wiring names it (an image, unless a row says none is)."""
    for key in (SANDBOX_TIER_ENV, "KROKER_PROFILE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    if image is not None:
        monkeypatch.setenv(SANDBOX_IMAGE_ENV, image)
    if tier is not None:
        monkeypatch.setenv(SANDBOX_TIER_ENV, tier)
    if profile is not None:
        monkeypatch.setenv("KROKER_PROFILE", profile)
    return checks.check_sandbox_runtimes()


def test_it_passes_naming_what_the_engine_offers(monkeypatch: pytest.MonkeyPatch) -> None:
    _engine(monkeypatch, runtimes=("runc", "runsc", SYSBOX_RUNTIME), shim=True)

    result = _check(monkeypatch)

    assert (result.name, result.status) == ("sandbox runtimes", Status.PASS)
    for word in ("gVisor", "Sysbox", "Kata"):
        assert word in result.detail


def test_it_fails_when_the_configured_tier_cannot_be_delivered_here(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _engine(monkeypatch, runtimes=("runc", "runsc"))

    kata = _check(monkeypatch, "microvm")
    sysbox = _check(monkeypatch, "container-nested")
    _engine(monkeypatch, runtimes=("runc",))
    container_tier = _check(monkeypatch, "container")

    for result in (kata, sysbox, container_tier):
        assert (result.name, result.status) == ("sandbox runtimes", Status.FAIL)
        assert SANDBOX_TIER_ENV in result.detail and "the engine offers" in result.detail
    assert KATA_RUNTIME in kata.detail and KATA_SHIM_RUNTIME in kata.detail
    assert "Kata: not offered" in kata.detail
    assert SYSBOX_RUNTIME in sysbox.detail and "not offered" in sysbox.detail
    assert "gVisor (runsc): not offered" in container_tier.detail
    assert "rootless" in container_tier.detail


def test_it_passes_where_a_listed_kata_or_sysbox_is_offered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _engine(monkeypatch, runtimes=("runc", "runsc", KATA_RUNTIME, SYSBOX_RUNTIME))

    kata = _check(monkeypatch, "microvm")
    sysbox = _check(monkeypatch, "container-nested")

    assert kata.status is Status.PASS and "listed by the engine" in kata.detail
    assert sysbox.status is Status.PASS and "Sysbox" in sysbox.detail


def test_it_warns_where_kata_rests_on_a_shim_the_engine_does_not_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _engine(monkeypatch, runtimes=("runc", "runsc"), shim=True)

    result = _check(monkeypatch, "microvm")

    assert result.status is Status.WARN
    assert KATA_SHIM_RUNTIME in result.detail and SHIM in result.detail


def test_it_fails_where_no_engine_answers_and_the_tier_needs_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The tier a worker is configured for is the default here, and a worker on a host without an
    # engine could run no code task: a skip would say the row checked nothing it could.
    _engine(monkeypatch, silent=True)

    unset = _check(monkeypatch)
    microvm = _check(monkeypatch, "microvm")

    for result in (unset, microvm):
        assert result.status is Status.FAIL
        assert "no engine answered" in result.detail
    assert f"{SANDBOX_TIER_ENV}=container" in unset.detail
    assert f"{SANDBOX_TIER_ENV}=process" in unset.detail  # and the way out, as the tier names it
    assert f"{SANDBOX_TIER_ENV}=microvm" in microvm.detail


def test_it_skips_where_no_engine_answers_and_the_tier_needs_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _engine(monkeypatch, silent=True)

    result = _check(monkeypatch, "process")

    assert result.status is Status.SKIP
    assert "no engine runtime" in result.detail


def test_the_process_tier_needs_no_engine_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    _engine(monkeypatch, runtimes=("runc",))

    result = _check(monkeypatch, "process")

    assert result.status is Status.PASS
    assert f"{SANDBOX_TIER_ENV}=process" in result.detail and "no engine runtime" in result.detail


@pytest.mark.parametrize(
    ("tier", "profile", "why"),
    [("script", None, "asked for by name"), ("process", PROD, "under the prod profile")],
)
def test_it_fails_on_a_configuration_the_boot_refuses(
    monkeypatch: pytest.MonkeyPatch, tier: str, profile: str | None, why: str
) -> None:
    # The row answers whether a worker's tier can be run here; a tier the boot refuses cannot.
    _engine(monkeypatch, runtimes=("runc", "runsc"))

    result = _check(monkeypatch, tier, profile)

    assert result.status is Status.FAIL
    assert f"{SANDBOX_TIER_ENV}={tier}" in result.detail and why in result.detail
    assert "the engine offers" in result.detail


def test_it_fails_on_a_value_that_is_no_tier(monkeypatch: pytest.MonkeyPatch) -> None:
    _engine(monkeypatch)

    result = _check(monkeypatch, "whatever")

    assert (result.name, result.status) == ("sandbox runtimes", Status.FAIL)
    assert f"{SANDBOX_TIER_ENV}='whatever'" in result.detail


def test_a_failure_that_is_no_engine_answer_is_a_failure_not_a_skip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(engine: str) -> EngineInfo:
        raise RuntimeError("the engine's answer was not its record")

    monkeypatch.setattr(container, "engine_info", broken)

    result = _check(monkeypatch, "container")

    assert (result.name, result.status) == ("sandbox runtimes", Status.FAIL)
    assert "the engine's answer was not its record" in result.detail


def test_a_tier_that_cannot_say_is_a_failure_never_a_raise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sdlc.sandbox import policy

    def broken(tier: object) -> None:
        raise RuntimeError("no runtime for it")

    _engine(monkeypatch, runtimes=("runc", "runsc"))
    monkeypatch.setattr(policy, "runtime_for", broken)

    result = _check(monkeypatch, "container")

    assert (result.name, result.status) == ("sandbox runtimes", Status.FAIL)
    assert "cannot say (no runtime for it)" in result.detail


def test_the_row_starts_no_sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    _engine(monkeypatch, runtimes=("runc", "runsc", SYSBOX_RUNTIME), shim=True)

    def no_cli(argv: object, timeout: object) -> None:
        raise AssertionError("the doctor ran the engine's CLI")

    monkeypatch.setattr(container, "cli_run", no_cli)
    # Had the CLI been asked, the row would have come back a failure (a check never raises).
    statuses = {
        tier: _check(monkeypatch, tier).status
        for tier in ("container", "container-nested", "microvm")
    }
    assert statuses == {
        "container": Status.PASS,
        "container-nested": Status.PASS,
        "microvm": Status.WARN,  # the shim alone, by design
    }


def test_the_row_is_in_the_registry_and_is_not_async() -> None:
    row = next(check for check in checks.CHECKS if check.name == "sandbox runtimes")
    assert row.fn is checks.check_sandbox_runtimes
    assert row.is_async is False


def test_it_fails_where_the_engine_has_not_the_sandbox_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 027 T208: every sandbox with egress sits on the internal network the egress proxy makes.
    _engine(monkeypatch, runtimes=("runc", "runsc"))
    monkeypatch.setattr(
        container,
        "egress_trouble",
        lambda egress, run=None, engine="docker": (
            f"this engine has no network named {egress.network}"
        ),
    )

    result = _check(monkeypatch, "container")

    assert result.status is Status.FAIL
    # the inventory, before the refusal
    assert (
        f"egress network {EGRESS_NETWORK}: this engine has no network named {EGRESS_NETWORK}"
        in result.detail
    )
    assert "docker compose" in result.detail


def test_it_names_the_egress_network_the_engine_has(monkeypatch: pytest.MonkeyPatch) -> None:
    # 027 T208: the row's inventory says whether the sandboxes' network is there and where the
    # proxy is.
    _engine(monkeypatch, runtimes=("runc", "runsc"))

    result = _check(monkeypatch, "container")

    assert result.status is Status.PASS
    assert (
        f"egress network {EGRESS_NETWORK}: internal, the proxy at 10.208.0.2 running"
        in result.detail
    )


# The doctor says beforehand whether the egress is there.
def test_the_doctor_fails_where_the_engine_has_not_the_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def engine(engine: str) -> object:
        from sdlc.sandbox.container import EngineInfo

        return EngineInfo(frozenset({"runc", "runsc"}), False)

    monkeypatch.setattr("sdlc.sandbox.container.engine_info", engine)
    monkeypatch.setattr(
        "sdlc.sandbox.container.cli_run",
        lambda argv, timeout, *a: subprocess.CompletedProcess(
            list(argv), 1, "", "Error: No such network: kroker-sandbox"
        ),
    )
    monkeypatch.delenv(SANDBOX_EGRESS_ENV, raising=False)

    result = checks.check_sandbox_runtimes()

    assert result.status is Status.FAIL
    # the one sentence, for the tier and for this row, naming how to bring the network up
    assert f"egress network {EGRESS_NETWORK}: " in result.detail
    assert "docker compose" in result.detail


def test_it_names_the_stack_s_network_where_the_worker_was_told_another(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 027 T208 (the review's round 2): a worker told another name than the engine gave the
    # sandboxes' network refuses every sandbox while the proxy is up; the row says which network
    # the stack did make, and by what a worker is told the name.
    trouble = container.egress_trouble  # the real one: _engine stands in a network that is there
    _engine(monkeypatch, runtimes=("runc", "runsc"))
    monkeypatch.setattr(container, "egress_trouble", trouble)
    monkeypatch.setattr(
        container,
        "cli_run",
        lambda argv, timeout, *a: (
            subprocess.CompletedProcess(
                list(argv),
                0,
                "acme_kroker-sandbox\n",
                "",
            )
            if argv[1:3] == ["network", "ls"]
            else subprocess.CompletedProcess(
                list(argv), 1, "", "Error: No such network: " + argv[-1]
            )
        ),
    )

    result = _check(monkeypatch, "container")

    assert result.status is Status.FAIL
    assert (
        "this engine has no network named kroker-prod_kroker-sandbox; the engine has "
        "acme_kroker-sandbox, which a compose stack made" in result.detail
    )
    assert SANDBOX_NETWORK_ENV in result.detail


# ---- the wiring a code task's sandbox wants (027 T209; ruled 2026-12-26, option B)


def test_it_warns_where_no_image_is_named_for_a_tier_through_an_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # This worker has no sandbox tier it can use: outside prod a coding task runs on the worker,
    # under prod it is refused. A warning, never a pass, and the reason on the row.
    _engine(monkeypatch)

    result = _check(monkeypatch, image=None)
    under_prod = _check(monkeypatch, profile=PROD, image=None)

    assert result.status is Status.WARN
    assert "no sandbox tier it can use" in result.detail and SANDBOX_IMAGE_ENV in result.detail
    assert "a coding task runs on the worker" in result.detail
    assert under_prod.status is Status.WARN and "refused" in under_prod.detail
    with_image = _check(monkeypatch)
    assert with_image.status is Status.PASS and "no sandbox tier" not in with_image.detail


def test_it_warns_where_the_process_tier_refuses_the_user_the_worker_runs_as(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _engine(monkeypatch, silent=True)  # the dev stack's worker: no engine to ask
    monkeypatch.setattr(os, "geteuid", lambda: 0)

    result = _check(monkeypatch, "process")

    assert result.status is Status.WARN
    assert "no sandbox tier it can use" in result.detail and "root" in result.detail
    assert "a coding task runs on the worker" in result.detail
