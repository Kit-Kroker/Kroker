"""027 T205 (stage BE-2): the policy of the sandbox tiers (FR-PLT-022, NFR-P7-08).

The Test(BE) row of the task is the fourth group: the ``prod`` profile refuses the ``process`` tier
at boot. The others hold what surrounds it, so the refusal cannot be bypassed by a spelling or
reached by accident: how the configured tier is read, what is refused besides ``process`` under
``prod``, and what the tree gives for a tier today."""

from __future__ import annotations

import asyncio
import importlib
import re
from pathlib import Path
from typing import Any

import pytest

from sdlc.profile import DEV, DURABLE_STORES, IDP, PROD
from sdlc.sandbox import SandboxRuntime, SandboxTier, SandboxUnavailable
from sdlc.sandbox.container import ContainerRuntime
from sdlc.sandbox.policy import (
    BUILT_TIERS,
    DEFAULT_TIER,
    SANDBOX_TIER_ENV,
    SandboxPolicyError,
    check_sandbox_tier,
    configured_tier,
    runtime_for,
)
from sdlc.sandbox.process import ProcessRuntime
from sdlc.sandbox.script import ScriptRuntime

ROOT = Path(__file__).resolve().parents[2]
OTHER_TIERS = tuple(tier for tier in SandboxTier if tier is not SandboxTier.PROCESS)


# Unset is the Community default, never the process tier.
def test_an_unset_variable_is_the_community_default() -> None:
    assert configured_tier({}) is DEFAULT_TIER
    assert DEFAULT_TIER is SandboxTier.CONTAINER


def test_a_blank_variable_is_the_default_too() -> None:
    assert configured_tier({SANDBOX_TIER_ENV: "  "}) is SandboxTier.CONTAINER


@pytest.mark.parametrize("tier", list(SandboxTier))
def test_each_of_the_five_tiers_is_read_by_its_name(tier: SandboxTier) -> None:
    assert configured_tier({SANDBOX_TIER_ENV: tier.value}) is tier


@pytest.mark.parametrize("value", ["containre", "Process", "docker", "containers", "vm"])
def test_a_value_that_is_no_tier_is_refused_naming_the_variable_and_the_value(value: str) -> None:
    with pytest.raises(SandboxPolicyError) as refused:
        configured_tier({SANDBOX_TIER_ENV: value})
    said = str(refused.value)
    assert f"{SANDBOX_TIER_ENV}={value.strip()!r}" in said
    for tier in SandboxTier:
        assert tier.value in said


# The Test(BE) row: prod refuses the process tier.
def test_prod_refuses_the_process_tier_naming_the_variable_the_profile_and_the_fix() -> None:
    with pytest.raises(SandboxPolicyError) as refused:
        check_sandbox_tier({"KROKER_PROFILE": PROD, SANDBOX_TIER_ENV: "process"})
    said = str(refused.value)
    assert f"{SANDBOX_TIER_ENV}=process" in said
    assert PROD in said
    assert "NFR-P7-08" in said
    assert str(DEFAULT_TIER) in said


def test_the_refusal_is_a_value_error_so_a_worker_turns_it_into_its_exit() -> None:
    assert issubclass(SandboxPolicyError, ValueError)


@pytest.mark.parametrize("tier", OTHER_TIERS)
def test_prod_keeps_the_container_tier_and_refuses_every_other_one_by_name(
    tier: SandboxTier,
) -> None:
    environ = {"KROKER_PROFILE": PROD, SANDBOX_TIER_ENV: tier.value}
    if tier is SandboxTier.CONTAINER:
        assert check_sandbox_tier(environ) is tier
    else:
        # The policy holds: a tier the tree does not build yet says so rather than booting, and
        # the script tier (built) says it is asked for by name (027 T206).
        with pytest.raises(SandboxPolicyError) as refused:
            check_sandbox_tier(environ)
        assert f"{SANDBOX_TIER_ENV}={tier.value}" in str(refused.value)


@pytest.mark.parametrize("profile", [DEV, IDP])
def test_the_other_profiles_take_the_process_tier(profile: str) -> None:
    environ = {"KROKER_PROFILE": profile, SANDBOX_TIER_ENV: "process"}
    assert check_sandbox_tier(environ) is SandboxTier.PROCESS


@pytest.mark.parametrize(
    ("tier", "task"),
    [
        (SandboxTier.CONTAINER_NESTED, "T207"),
        (SandboxTier.MICROVM, "T207"),
    ],
)
def test_a_tier_the_tree_does_not_build_yet_is_refused_at_boot_by_name(
    tier: SandboxTier, task: str
) -> None:
    with pytest.raises(SandboxPolicyError) as refused:
        check_sandbox_tier({SANDBOX_TIER_ENV: tier.value})
    said = str(refused.value)
    assert f"{SANDBOX_TIER_ENV}={tier.value}" in said
    assert task in said


# What the tree gives for a tier today.
def test_the_container_the_process_and_the_script_tiers_are_built() -> None:
    assert isinstance(runtime_for(SandboxTier.CONTAINER), ContainerRuntime)
    assert isinstance(runtime_for("process"), ProcessRuntime)
    assert isinstance(runtime_for(SandboxTier.SCRIPT), ScriptRuntime)
    for tier in BUILT_TIERS:
        assert isinstance(runtime_for(tier), SandboxRuntime)


@pytest.mark.parametrize("tier", [SandboxTier.CONTAINER_NESTED, SandboxTier.MICROVM])
def test_a_tier_that_is_not_built_is_a_named_refusal_never_a_weaker_tier(tier: SandboxTier) -> None:
    with pytest.raises(SandboxUnavailable) as refused:
        runtime_for(tier)
    assert tier.value in str(refused.value)
    assert "T20" in str(refused.value)


def test_a_string_that_is_no_tier_is_refused_before_any_runtime_is_built() -> None:
    with pytest.raises(SandboxPolicyError, match=SANDBOX_TIER_ENV):
        runtime_for("whatever")


# The refusal is wired where a worker boots, before anything connects.
def _worker() -> Any:
    return importlib.import_module("sdlc.worker")


def test_the_worker_refuses_the_process_tier_under_prod_before_it_connects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker = _worker()
    monkeypatch.setenv("KROKER_PROFILE", PROD)
    monkeypatch.setenv(SANDBOX_TIER_ENV, "process")
    for name, durable in DURABLE_STORES.items():  # T113's own refusals stay quiet here
        monkeypatch.setenv(name, durable)
    connected: list[str] = []

    async def connect(cls: Any, *args: Any, **kwargs: Any) -> Any:
        connected.append("yes")
        raise RuntimeError("the test does not connect")

    monkeypatch.setattr(worker.Client, "connect", classmethod(connect))

    async def attempt() -> None:
        try:
            await asyncio.wait_for(worker.main(), 5)
        except TimeoutError:
            pytest.fail("main() ran instead of refusing")

    with pytest.raises(SystemExit) as refused:
        asyncio.run(attempt())
    assert f"{SANDBOX_TIER_ENV}=process" in str(refused.value)
    assert PROD in str(refused.value)
    assert connected == []


def test_the_worker_boots_past_the_check_where_the_profile_allows_the_tier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker = _worker()
    monkeypatch.setenv("KROKER_PROFILE", DEV)
    monkeypatch.setenv(SANDBOX_TIER_ENV, "process")
    reached: list[str] = []

    async def connect(cls: Any, *args: Any, **kwargs: Any) -> Any:
        reached.append("connect")
        raise RuntimeError("the test stops at the connect")

    monkeypatch.setattr(worker.Client, "connect", classmethod(connect))

    with pytest.raises(RuntimeError, match="stops at the connect"):
        asyncio.run(worker.main())
    assert reached == ["connect"]


def _names_process_tier(line: str) -> bool:
    """Whether a compose line gives the variable the value ``process``, however it is written."""
    return re.search(rf"{SANDBOX_TIER_ENV}[\"']?\s*[:=]\s*[\"']?process(?![\w-])", line) is not None


def test_the_scan_sees_every_way_a_value_can_be_written() -> None:
    for line in (
        f"{SANDBOX_TIER_ENV}=process",
        f"{SANDBOX_TIER_ENV}: process",
        f'{SANDBOX_TIER_ENV}: "process"',
        f"{SANDBOX_TIER_ENV}='process'",
        f'      - {SANDBOX_TIER_ENV}="process"',
    ):
        assert _names_process_tier(line), line
    for line in (
        f"{SANDBOX_TIER_ENV}=container",
        f"{SANDBOX_TIER_ENV}: process-tiers",
        f"{SANDBOX_TIER_ENV}_OTHER=process",
        f"# {SANDBOX_TIER_ENV} was process once",
    ):
        assert not _names_process_tier(line), line


# The prod stack never configures the tier the profile refuses.
def test_no_compose_file_configures_the_process_tier() -> None:
    for compose in sorted(ROOT.glob("docker-compose*.yml")):
        for number, line in enumerate(compose.read_text(encoding="utf-8").splitlines(), 1):
            assert not _names_process_tier(line), f"{compose.name}:{number}: {line}"
