"""Contract tests for the pure surface of ``sdlc.pools`` (024 T002; data-model §pools).

RED until T003 creates ``src/sdlc/pools.py``. ``sdlc.pools`` is imported inside
each test (not at module top) so every case fails on its own rather than the
whole file erroring at collection.
"""

from __future__ import annotations

import dataclasses
import enum
import importlib
import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

QUEUE_ENV = "KROKER_HARNESS_QUEUE"


def _pools() -> ModuleType:
    return importlib.import_module("sdlc.pools")


# --------------------------------------------------------------------- constants


def test_harness_queue_default_value() -> None:
    assert _pools().HARNESS_QUEUE_DEFAULT == "ai-sdlc-harness"


def test_pool_mode_values() -> None:
    mode = _pools().PoolMode
    assert issubclass(mode, enum.StrEnum)
    assert {m.name: m.value for m in mode} == {
        "ALL": "all",
        "CORE": "core",
        "HARNESS": "harness",
    }
    assert mode("harness") is mode.HARNESS


# -------------------------------------------------------------------- on_harness


@pytest.mark.parametrize("queue", [None, ""])
def test_on_harness_without_queue_is_an_equal_copy(queue: str | None) -> None:
    opts = {"start_to_close_timeout": 30, "retry_policy": "rp"}
    snapshot = dict(opts)

    out = _pools().on_harness(opts, queue)

    assert out == snapshot
    assert "task_queue" not in out
    assert opts == snapshot  # input not mutated


def test_on_harness_with_queue_adds_task_queue() -> None:
    opts = {"start_to_close_timeout": 30}

    out = _pools().on_harness(opts, "q")

    assert out == {"start_to_close_timeout": 30, "task_queue": "q"}
    assert "task_queue" not in opts  # input not mutated
    assert out is not opts


def test_on_harness_result_splats_into_keywords() -> None:
    def call(**kw: object) -> dict[str, object]:
        return kw

    assert call(**_pools().on_harness({"a": 1}, "q")) == {"a": 1, "task_queue": "q"}
    assert call(**_pools().on_harness({"a": 1}, None)) == {"a": 1}


# ----------------------------------------------------- resolve_harness_queue


def test_resolve_unset_is_none() -> None:
    assert _pools().resolve_harness_queue({}) is None


@pytest.mark.parametrize("blank", ["", " ", "   "])
def test_resolve_blank_is_none(blank: str) -> None:
    assert _pools().resolve_harness_queue({QUEUE_ENV: blank}) is None


def test_resolve_default_sentinel_maps_to_default_queue() -> None:
    pools = _pools()
    assert pools.resolve_harness_queue({QUEUE_ENV: "default"}) == pools.HARNESS_QUEUE_DEFAULT


def test_resolve_valid_name_is_itself() -> None:
    assert _pools().resolve_harness_queue({QUEUE_ENV: "my.q-1"}) == "my.q-1"


def test_resolve_accepts_200_char_name() -> None:
    name = "a" * 200
    assert _pools().resolve_harness_queue({QUEUE_ENV: name}) == name


@pytest.mark.parametrize("bad", ["bad q", "a" * 201, "q/x", "q:1"])
def test_resolve_invalid_name_raises_value_error(bad: str) -> None:
    with pytest.raises(ValueError):
        _pools().resolve_harness_queue({QUEUE_ENV: bad})


def test_resolve_reads_process_environment_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(QUEUE_ENV, "from-os-environ")
    assert _pools().resolve_harness_queue() == "from-os-environ"
    monkeypatch.delenv(QUEUE_ENV)
    assert _pools().resolve_harness_queue() is None


# ------------------------------------------------------------------ import hygiene


def test_importing_pools_does_not_import_worker() -> None:
    """``sdlc.pools`` is a leaf: workflow code imports it, so it must not drag in the worker."""
    code = "import sys; import sdlc.pools; sys.exit(1 if 'sdlc.worker' in sys.modules else 0)"
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr or "sdlc.pools imported sdlc.worker"


# ------------------------------------------------- chaos pass (024 T002, edge cases)


def test_on_harness_with_queue_on_empty_opts_returns_a_new_dict() -> None:
    opts: dict[str, object] = {}

    out = _pools().on_harness(opts, "q")

    assert out == {"task_queue": "q"}
    assert out is not opts
    assert opts == {}  # the caller's empty dict is not mutated


def test_pool_mode_all_by_value_is_all() -> None:
    mode = _pools().PoolMode
    assert mode("all") is mode.ALL


def test_pool_mode_rejects_unknown_value() -> None:
    with pytest.raises(ValueError):
        _pools().PoolMode("bogus")


@pytest.mark.parametrize("sentinel", [" default", "default "])
def test_resolve_default_sentinel_is_exact_no_trimming(sentinel: str) -> None:
    """Only the exact string ``default`` is the sentinel; padded forms are invalid names."""
    with pytest.raises(ValueError):
        _pools().resolve_harness_queue({QUEUE_ENV: sentinel})


def test_resolve_accepts_one_char_name() -> None:
    assert _pools().resolve_harness_queue({QUEUE_ENV: "a"}) == "a"


@pytest.mark.parametrize(
    "bad",
    ["a\n", "a\nb", "a\tb", "café", "q#x"],
    ids=["trailing-newline", "embedded-newline", "tab", "unicode-accent", "hash"],
)
def test_resolve_rejects_control_unicode_and_punctuation_names(bad: str) -> None:
    with pytest.raises(ValueError):
        _pools().resolve_harness_queue({QUEUE_ENV: bad})


# ------------------------------------------------- root inputs carry harness_queue
# 024 T022 (P-FR-005/011; R1; W-1). RED until T023 adds the field to the 8 models.
# Invalid-name rejection and pre-024 payload validation are owned by qa-chaos.

_INPUT_NAMES = [
    "PipelineConfig",
    "TriageInput",
    "AssessmentInput",
    "TidyUpInput",
    "DeploymentInput",
    "CrewTaskInput",
    "CaseSpec",
    "MaintenanceConfig",
]


def _make_input(name: str, **kw: Any) -> Any:
    """Minimal valid instance of root input ``name``, reusing the existing tests' kwargs."""
    from sdlc.benchmarks.models import CaseSpec
    from sdlc.core.models import DeployConfig, PipelineConfig
    from sdlc.maintenance.models import MaintenanceConfig
    from sdlc.stages.deploy.models import DeployPlan
    from sdlc.workflows.assessment import AssessmentInput
    from sdlc.workflows.crew import CrewTaskInput
    from sdlc.workflows.deployment import DeploymentInput
    from sdlc.workflows.tidyup import TidyUpInput
    from sdlc.workflows.triage import TriageInput

    role = {
        "name": "coder",
        "harness": "opencode",
        "model": "glm-5.3",
        "writes": True,
        "skill": "coder",
    }
    factories: dict[str, Callable[..., Any]] = {
        "PipelineConfig": lambda **k: PipelineConfig(**k),
        "TriageInput": lambda **k: TriageInput(repo_dir="/r", **k),
        "AssessmentInput": lambda **k: AssessmentInput(repo_dir="/r", **k),
        "TidyUpInput": lambda **k: TidyUpInput(repo_dir="/r", **k),
        "DeploymentInput": lambda **k: DeploymentInput(
            plan=DeployPlan(environment="staging", version="v2"),
            cfg=DeployConfig(adapter="script"),
            repo_path="/r",
            **k,
        ),
        "CrewTaskInput": lambda **k: CrewTaskInput(
            layout="code", lead="coder", roles=[role], prompt="p", worktree="/w", **k
        ),
        "CaseSpec": lambda **k: CaseSpec(
            case_id="add-login",
            idea_summary="add login",
            mode="greenfield",
            harnesses=["claude_code"],
            models=["anthropic:claude-sonnet-4-6"],
            judge_model="openai/gpt-5.2",
            rubrics={},
            **k,
        ),
        "MaintenanceConfig": lambda **k: MaintenanceConfig(
            project="p", repo_dir="/r", build_probe=False, **k
        ),
    }
    return factories[name](**kw)


@pytest.mark.parametrize("name", _INPUT_NAMES)
def test_inputs_omit_none(name: str) -> None:
    from sdlc.converter import sdlc_data_converter

    m = _make_input(name)

    assert "harness_queue" not in m.model_dump_json()
    wire = sdlc_data_converter.payload_converter.to_payloads([m])[0].data
    assert b"harness_queue" not in wire


@pytest.mark.parametrize("name", _INPUT_NAMES)
def test_inputs_roundtrip_queue(name: str) -> None:
    m = _make_input(name, harness_queue="q")

    assert m.harness_queue == "q"
    assert type(m).model_validate_json(m.model_dump_json()).harness_queue == "q"


# ---- chaos: the field never holds an invalid value; pre-024 payloads still load

_VALID_QUEUES = ["a" * 200, "my.q-1", "a_b.C-9", "q"]
_INVALID_QUEUES = ["bad q", "a" * 201, ""]


@pytest.mark.parametrize("bad", _INVALID_QUEUES, ids=["space", "len201", "empty"])
@pytest.mark.parametrize("name", _INPUT_NAMES)
def test_inputs_reject_invalid_queue_name(name: str, bad: str) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError) as exc:
        _make_input(name, harness_queue=bad)

    # extra="forbid" models also raise today, for the wrong reason (field missing).
    assert all(e["type"] != "extra_forbidden" for e in exc.value.errors())


@pytest.mark.parametrize("good", _VALID_QUEUES, ids=["len200", "dotted", "mixed", "one"])
@pytest.mark.parametrize("name", _INPUT_NAMES)
def test_inputs_accept_boundary_valid_queue_name(name: str, good: str) -> None:
    m = _make_input(name, harness_queue=good)

    assert m.harness_queue == good
    assert type(m).model_validate_json(m.model_dump_json()).harness_queue == good


@pytest.mark.parametrize("name", _INPUT_NAMES)
def test_inputs_pre_024_payload_validates_to_none(name: str) -> None:
    m = _make_input(name)
    payload = m.model_dump_json()

    assert "harness_queue" not in payload
    assert type(m).model_validate_json(payload).harness_queue is None


def test_maintenance_config_forbid_accepts_harness_queue_key() -> None:
    from sdlc.maintenance.models import MaintenanceConfig

    payload = '{"project": "p", "repo_dir": "/r", "build_probe": false, "harness_queue": "q"}'

    assert MaintenanceConfig.model_validate_json(payload).harness_queue == "q"


# ------------------------------------- the five worker processes (027 T203, FR-PLT-031)
#
# The process topology beside the two pools of 024: KROKER_WORKER_PROCESS names one process, and its
# plan says which queue classes it polls and which old queues it keeps served (the drain). The drain
# itself is tests/test_pools_drain.py; the doctor's row, tests/test_doctor_pools.py.

PROCESS_ENV = "KROKER_WORKER_PROCESS"
POOL_ENV = "KROKER_WORKER_POOL"
CAP_ENV = "KROKER_HARNESS_CAP"
LIGHT_ENV = "KROKER_LIGHT_QUEUE"
OLD_CORE = "ai-sdlc"
OLD_HARNESS = "ai-sdlc-harness"
KINDS = {
    "CORE": "core",
    "REPO_READ": "repo-read",
    "SANDBOX": "sandbox",
    "EVAL": "eval",
    "HIDDEN": "hidden",
}
CLASSES = (
    "kroker-orchestrator",
    "kroker-light",
    "kroker-llm",
    "kroker-repo-read",
    "kroker-sandbox",
    "kroker-memory",
    "kroker-eval",
    "kroker-hidden",
)


def test_process_kind_is_exactly_the_five_processes() -> None:
    kind = _pools().ProcessKind
    assert issubclass(kind, enum.StrEnum)
    assert {k.name: k.value for k in kind} == KINDS
    assert kind("sandbox") is kind.SANDBOX


def test_every_class_is_polled_by_exactly_one_process() -> None:
    pools = _pools()
    q = pools.QueueClass
    assert pools.PROCESS_QUEUES == {
        pools.ProcessKind.CORE: (q.ORCHESTRATOR, q.LIGHT, q.LLM, q.MEMORY),
        pools.ProcessKind.REPO_READ: (q.REPO_READ,),
        pools.ProcessKind.SANDBOX: (q.SANDBOX,),
        pools.ProcessKind.EVAL: (q.EVAL,),
        pools.ProcessKind.HIDDEN: (q.HIDDEN,),
    }
    polled = [cls.value for queues in pools.PROCESS_QUEUES.values() for cls in queues]
    assert sorted(polled) == sorted(CLASSES) and len(set(polled)) == 8


def test_plan_is_a_frozen_dataclass_with_its_five_fields() -> None:
    plan_cls = _pools().ProcessBootPlan
    assert dataclasses.is_dataclass(plan_cls)
    assert [f.name for f in dataclasses.fields(plan_cls)] == [
        "kind",
        "queues",
        "drains",
        "cap",
        "janitor",
    ]
    plan = _pools().process_boot_plan("core")
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.cap = 3  # type: ignore[misc]


def test_core_polls_its_four_classes_and_drains_the_old_core_queue() -> None:
    pools = _pools()
    q = pools.QueueClass
    assert pools.process_boot_plan("core") == pools.ProcessBootPlan(
        kind=pools.ProcessKind.CORE,
        queues=(q.ORCHESTRATOR, q.LIGHT, q.LLM, q.MEMORY),
        drains=(OLD_CORE,),
        cap=None,
        janitor=False,
    )


def test_sandbox_drains_the_old_harness_queue_capped_and_runs_the_janitor() -> None:
    pools = _pools()
    plan = pools.process_boot_plan("sandbox", cap=3)
    assert plan.queues == (pools.QueueClass.SANDBOX,)
    assert plan.drains == (OLD_HARNESS,) and plan.cap == 3 and plan.janitor is True


def test_sandbox_drains_the_old_harness_queue_this_install_routed_to() -> None:
    assert _pools().process_boot_plan("sandbox", harness_queue="my-harness").drains == (
        "my-harness",
    )


def test_sandbox_whose_harness_queue_is_its_own_class_has_nothing_to_drain() -> None:
    assert _pools().process_boot_plan("sandbox", harness_queue="kroker-sandbox").drains == ()


@pytest.mark.parametrize(
    ("kind", "queue"),
    [("repo-read", "kroker-repo-read"), ("eval", "kroker-eval"), ("hidden", "kroker-hidden")],
)
def test_the_other_three_processes_drain_nothing_and_run_no_janitor(kind: str, queue: str) -> None:
    plan = _pools().process_boot_plan(kind)
    assert plan.drains == () and plan.janitor is False and plan.cap is None
    assert [c.value for c in plan.queues] == [queue]


@pytest.mark.parametrize("queue", ["kroker-light", "kroker-orchestrator", "kroker-llm", OLD_CORE])
def test_a_harness_queue_another_process_polls_is_refused(queue: str) -> None:
    with pytest.raises(ValueError, match=QUEUE_ENV):
        _pools().process_boot_plan("sandbox", harness_queue=queue)


@pytest.mark.parametrize("kind", sorted(KINDS.values()))
@pytest.mark.parametrize("cap", [0, -1])
def test_a_cap_below_one_refuses_in_every_process(kind: str, cap: int) -> None:
    with pytest.raises(ValueError, match=CAP_ENV):
        _pools().process_boot_plan(kind, cap=cap)


@pytest.mark.parametrize("kind", ["core", "repo-read", "eval", "hidden"])
def test_a_cap_on_a_process_without_a_sandbox_is_ignored_with_a_warning(
    kind: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        plan = _pools().process_boot_plan(kind, cap=2)
    assert plan.cap is None
    assert any(
        "cap" in r.getMessage().lower() for r in caplog.records if r.levelno >= logging.WARNING
    )


def test_plan_takes_the_kind_by_member_and_by_its_string() -> None:
    pools = _pools()
    assert pools.process_boot_plan(pools.ProcessKind.HIDDEN) == pools.process_boot_plan("hidden")


# ------------------------------------------- the plan from the environment (027 T203)


def test_without_the_variable_no_process_is_named_and_the_boot_is_the_pool_topology() -> None:
    pools = _pools()
    assert pools.process_plan_from_env({}) is None
    assert isinstance(pools.boot_from_env({}), pools.PoolBootPlan)


@pytest.mark.parametrize("blank", ["", "  "])
def test_a_blank_variable_means_unset(blank: str) -> None:
    pools = _pools()
    assert pools.process_plan_from_env({PROCESS_ENV: blank}) is None
    assert isinstance(
        pools.boot_from_env({PROCESS_ENV: blank, QUEUE_ENV: "pools-q"}), pools.PoolBootPlan
    )


@pytest.mark.parametrize("kind", sorted(KINDS.values()))
def test_a_process_variable_boots_that_process(kind: str) -> None:
    pools = _pools()
    assert pools.boot_from_env({PROCESS_ENV: kind}) == pools.process_boot_plan(kind)


@pytest.mark.parametrize("harness_queue", [None, "default", ""])
def test_the_harness_queue_defaults_to_the_old_harness_queue(harness_queue: str | None) -> None:
    env = (
        {PROCESS_ENV: "sandbox"}
        if harness_queue is None
        else {PROCESS_ENV: "sandbox", QUEUE_ENV: harness_queue}
    )
    assert _pools().process_plan_from_env(env).drains == (OLD_HARNESS,)


def test_a_custom_old_harness_queue_is_drained_and_its_own_class_is_not() -> None:
    pools = _pools()
    assert pools.process_plan_from_env(
        {PROCESS_ENV: "sandbox", QUEUE_ENV: "my-harness"}
    ).drains == ("my-harness",)
    assert (
        pools.process_plan_from_env({PROCESS_ENV: "sandbox", QUEUE_ENV: "kroker-sandbox"}).drains
        == ()
    )


def test_an_invalid_harness_queue_name_is_refused_by_every_process() -> None:
    with pytest.raises(ValueError, match=QUEUE_ENV):
        _pools().process_plan_from_env({PROCESS_ENV: "core", QUEUE_ENV: "bad q"})


@pytest.mark.parametrize("pool", ["all", "core", "harness"])
def test_a_pool_variable_beside_a_process_refuses_naming_both(pool: str) -> None:
    with pytest.raises(ValueError) as excinfo:
        _pools().process_plan_from_env({PROCESS_ENV: "core", POOL_ENV: pool})
    assert PROCESS_ENV in str(excinfo.value) and POOL_ENV in str(excinfo.value)


@pytest.mark.parametrize("value", ["off", "custom-light", "OFF"])
def test_a_light_queue_other_than_the_class_is_refused(value: str) -> None:
    with pytest.raises(ValueError, match=LIGHT_ENV):
        _pools().process_plan_from_env({PROCESS_ENV: "core", LIGHT_ENV: value})


@pytest.mark.parametrize("value", [None, "", "default"])
def test_an_unset_or_default_light_queue_is_accepted(value: str | None) -> None:
    env = {PROCESS_ENV: "core"} if value is None else {PROCESS_ENV: "core", LIGHT_ENV: value}
    assert _pools().process_plan_from_env(env).kind.value == "core"


@pytest.mark.parametrize("value", ["bogus", "Core", " core", "core ", "all", "harness", "SANDBOX"])
def test_a_process_variable_that_is_not_one_of_the_five_refuses(value: str) -> None:
    with pytest.raises(ValueError) as excinfo:
        _pools().process_plan_from_env({PROCESS_ENV: value})
    text = str(excinfo.value)
    assert PROCESS_ENV in text and all(kind in text for kind in KINDS.values())


@pytest.mark.parametrize("cap", ["0", "-1", "abc", "2.5"])
def test_an_unusable_cap_refuses_naming_the_variable(cap: str) -> None:
    with pytest.raises(ValueError, match=CAP_ENV):
        _pools().process_plan_from_env({PROCESS_ENV: "sandbox", CAP_ENV: cap})


def test_a_cap_reaches_the_sandbox_process_alone() -> None:
    pools = _pools()
    assert pools.process_plan_from_env({PROCESS_ENV: "sandbox", CAP_ENV: "2"}).cap == 2
    assert pools.process_plan_from_env({PROCESS_ENV: "core", CAP_ENV: "2"}).cap is None


def test_an_explicit_empty_mapping_never_falls_back_to_the_process_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(PROCESS_ENV, "sandbox")
    monkeypatch.setenv(QUEUE_ENV, "from-os-environ")
    assert _pools().process_plan_from_env({}) is None
    assert _pools().process_plan_from_env().drains == ("from-os-environ",)


# ------------------------------------------- the compose overlay names one topology (027 T203)
#
# docker-compose.pools.yml is the operator's way into the process topology: every service it
# defines must be one a worker boots on, with the environment compose hands it (the overlay's
# environment merged over the base service's, compose's `${VAR:-default}` at their defaults).

REPO_ROOT = Path(__file__).resolve().parent.parent
OVERLAY_KINDS = {
    "worker": "core",
    "worker-sandbox": "sandbox",
    "worker-repo-read": "repo-read",
    "worker-eval": "eval",
    "worker-hidden": "hidden",
}


def _overlay_environments() -> dict[str, dict[str, str]]:
    import re

    import yaml

    def load(name: str) -> dict[str, Any]:
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        return yaml.safe_load(re.sub(r"\$\{([A-Z_]+):-([^}]*)\}", r"\2", text))

    base, overlay = load("docker-compose.yml"), load("docker-compose.pools.yml")
    return {
        name: {
            k: str(v)
            for k, v in {
                **base["services"].get(name, {}).get("environment", {}),
                **service.get("environment", {}),
            }.items()
        }
        for name, service in overlay["services"].items()
    }


def test_the_overlay_defines_the_five_processes_and_no_pool() -> None:
    environments = _overlay_environments()
    assert sorted(environments) == sorted(OVERLAY_KINDS)
    for name, env in environments.items():
        assert "KROKER_WORKER_POOL" not in env, name
        assert env["KROKER_WORKER_PROCESS"] == OVERLAY_KINDS[name], name


@pytest.mark.parametrize("name", sorted(OVERLAY_KINDS))
def test_every_overlay_service_boots_on_the_environment_compose_hands_it(name: str) -> None:
    pools = _pools()
    plan = pools.boot_from_env(_overlay_environments()[name])
    assert isinstance(plan, pools.ProcessBootPlan), name
    assert plan.kind.value == OVERLAY_KINDS[name]


def test_the_sandbox_service_keeps_the_cap_and_the_session_store() -> None:
    sandbox = _overlay_environments()["worker-sandbox"]
    assert _pools().boot_from_env(sandbox).cap == 2
    assert sandbox["KROKER_HARNESS_QUEUE"] == "default"

    import yaml

    overlay = yaml.safe_load((REPO_ROOT / "docker-compose.pools.yml").read_text(encoding="utf-8"))
    mounts = overlay["services"]["worker-sandbox"]["volumes"]
    assert {m.get("volume", {}).get("subpath") for m in mounts if isinstance(m, dict)} == {
        "claude",
        "opencode",
    }
    assert "worker-harness" not in overlay["services"]
