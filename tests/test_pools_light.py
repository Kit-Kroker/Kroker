"""027 T112 (stage BE-1): kroker-light split from the core queue. Round A (contract:
/tmp/opencode/be1-executor/t112/contract.txt). Fast tier: no Temporal server. ``temporal``
tier: a live run on kroker-light, and a pre-split drain."""

# fmt: off
import asyncio
import contextlib
import importlib
import json
import re
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from tests.test_pools import _INPUT_NAMES as INPUT_NAMES
from tests.test_pools import _make_input  # the eight root inputs, built as test_pools.py does

ENV = "KROKER_LIGHT_QUEUE"
NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,200}$")
LIGHT_Q, CORE_Q, HARNESS_Q = "kroker-light-test", "light-core-test", "pools-q-light"
FORCED = "forced-light-q"


def _mod(name: str) -> Any:
    return importlib.import_module(name)


def _name(fn: Any) -> str:
    return str(fn.__temporal_activity_definition.name)


# ----------------------------------------------------------------- the pure surface

def test_default_env_name_and_the_61_light_names_are_registered_and_disjoint() -> None:
    pools, worker = _mod("sdlc.pools"), _mod("sdlc.worker")
    assert pools.LIGHT_QUEUE_DEFAULT == "kroker-light"
    assert pools.LIGHT_QUEUE_ENV == "KROKER_LIGHT_QUEUE"
    light = pools.LIGHT_ACTIVITIES
    assert isinstance(light, frozenset) and len(light) == 61
    assert light.isdisjoint(pools.HARNESS_ACTIVITIES)
    assert all(NAME_RE.match(n) for n in light)
    assert light <= {_name(a) for a in worker.get_worker_activities()}


def test_on_light_copies_without_a_queue_and_adds_task_queue_with_one() -> None:
    pools, opts = _mod("sdlc.pools"), {"start_to_close_timeout": 30}
    for queue in (None, ""):
        out = pools.on_light(opts, queue)
        assert out == opts and out is not opts and "task_queue" not in out
    out = pools.on_light(opts, LIGHT_Q)
    assert out == {"start_to_close_timeout": 30, "task_queue": LIGHT_Q} and dict(**out) == out
    assert opts == {"start_to_close_timeout": 30}


@pytest.mark.parametrize(("value", "expected"), [
    ("", "kroker-light"), ("   ", "kroker-light"), ("default", "kroker-light"),
    ("off", None), ("my.light-1", "my.light-1"), ("OFF", "OFF"), ("a" * 200, "a" * 200)])
def test_resolve_blank_sentinels_and_valid_names(value: str, expected: str | None) -> None:
    assert _mod("sdlc.pools").resolve_light_queue({ENV: value}) == expected


@pytest.mark.parametrize("bad", [" off", "off ", " default", "default ", "q ", "a/b", "a:b",
                                 "a b", "é", "a" * 201])
def test_resolve_refuses_padded_and_invalid_names(bad: str) -> None:
    with pytest.raises(ValueError, match=ENV):
        _mod("sdlc.pools").resolve_light_queue({ENV: bad})


def test_resolve_reads_os_environ_only_when_env_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    pools = _mod("sdlc.pools")
    monkeypatch.setenv(ENV, "from-os-environ")
    assert pools.resolve_light_queue() == "from-os-environ"
    assert pools.resolve_light_queue({}) == "kroker-light"  # an explicit {} never falls back
    monkeypatch.setenv(ENV, "off")
    assert pools.resolve_light_queue() is None


@pytest.mark.parametrize("good", [None, "q", "my.q-1", "a" * 200])
def test_validate_light_queue_name_accepts(good: str | None) -> None:
    assert _mod("sdlc.pools").validate_light_queue_name(good) == good


@pytest.mark.parametrize("bad", ["", " q", "q ", "a/b", "a" * 201])
def test_validate_light_queue_name_refuses_and_names_the_field(bad: str) -> None:
    with pytest.raises(ValueError, match="light_queue"):
        _mod("sdlc.pools").validate_light_queue_name(bad)


# ------------------------------------------------------------- the eight root inputs

@pytest.mark.parametrize("name", INPUT_NAMES)
def test_inputs_default_to_none_omit_it_on_the_wire_and_round_trip(name: str) -> None:
    from sdlc.converter import sdlc_data_converter

    m = _make_input(name)
    assert m.light_queue is None and "light_queue" not in m.model_dump_json()
    assert b"light_queue" not in sdlc_data_converter.payload_converter.to_payloads([m])[0].data
    assert type(m).model_validate_json(m.model_dump_json()).light_queue is None  # pre-T112 shape
    m = _make_input(name, light_queue="kroker-light")
    assert type(m).model_validate_json(m.model_dump_json()).light_queue == "kroker-light"


@pytest.mark.parametrize("name", INPUT_NAMES)
def test_inputs_refuse_an_invalid_light_queue(name: str) -> None:
    with pytest.raises(ValidationError) as exc:
        _make_input(name, light_queue="bad q")
    assert any("light_queue" in e["loc"] for e in exc.value.errors())


# ------------------------------------------------------------------- the worker

@pytest.fixture
def rec(monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    """Worker and Client recorders: no Temporal server, boot checks stubbed out."""
    worker = _mod("sdlc.worker")
    for var in ("KROKER_WORKER_POOL", "KROKER_HARNESS_QUEUE", "KROKER_HARNESS_CAP", ENV):
        monkeypatch.delenv(var, raising=False)
    r = SimpleNamespace(built=[], connects=0, running=[], janitors=0)

    async def hang(*_a: Any, **_k: Any) -> None:
        await asyncio.Event().wait()

    class FakeWorker:
        def __init__(self, _client: Any, **kwargs: Any) -> None:
            r.built.append(dict(kwargs))

        async def run(self) -> None:
            r.running.append(self)
            await hang()

    async def connect(*_a: Any, **_k: Any) -> object:
        r.connects += 1
        return object()

    async def janitor(_client: Any, **_k: Any) -> None:
        r.janitors += 1
        await hang()

    monkeypatch.setattr(worker, "Client", SimpleNamespace(connect=connect))
    monkeypatch.setattr(worker, "Worker", FakeWorker)
    monkeypatch.setattr(worker, "worktree_janitor", janitor)
    boots = ("validate_registry", "load_registry", "validate_crew_clis",
             "check_harness_versions")
    for boot in boots:
        monkeypatch.setattr(worker, boot, lambda *_a, **_k: None)
    monkeypatch.setattr(worker, "graph_boot_problems", lambda *_a, **_k: [])
    monkeypatch.setattr("sdlc.observability.logfire_setup.configure", lambda *_a, **_k: False)
    yield r


def _built(env: dict[str, str], rec: SimpleNamespace) -> list[dict[str, Any]]:
    pools, worker = _mod("sdlc.pools"), _mod("sdlc.worker")
    plan = pools.boot_plan_from_env(env)
    worker._build_workers(object(), plan, light_queue=pools.resolve_light_queue(env))
    return rec.built


@pytest.mark.parametrize(("env", "queues"), [
    ({}, ["kroker-light", "ai-sdlc"]),
    ({"KROKER_WORKER_POOL": "core", "KROKER_HARNESS_QUEUE": "pools-q"},
     ["kroker-light", "ai-sdlc"]),
    ({"KROKER_WORKER_POOL": "all", "KROKER_HARNESS_QUEUE": "pools-q"},
     ["pools-q", "kroker-light", "ai-sdlc"]),
    ({"KROKER_WORKER_POOL": "harness", "KROKER_HARNESS_QUEUE": "pools-q"}, ["pools-q"]),
    ({"KROKER_LIGHT_QUEUE": "off"}, ["ai-sdlc"]),
    ({"KROKER_LIGHT_QUEUE": "off", "KROKER_WORKER_POOL": "all",
      "KROKER_HARNESS_QUEUE": "pools-q"}, ["pools-q", "ai-sdlc"]),
    ({"KROKER_WORKER_POOL": "core", "KROKER_HARNESS_QUEUE": "pools-q",
      "KROKER_LIGHT_QUEUE": "off"}, ["ai-sdlc"]),
    ({"KROKER_LIGHT_QUEUE": "custom-light"}, ["custom-light", "ai-sdlc"]),
], ids=["default", "core", "all+harness", "harness-only", "off", "off+harness", "core-off",
        "custom"])
def test_worker_topology_by_pool_and_light_queue(
    rec: SimpleNamespace, env: dict[str, str], queues: list[str]
) -> None:
    assert [kw["task_queue"] for kw in _built(env, rec)] == queues


def test_light_worker_hosts_only_light_without_a_cap_and_core_keeps_the_drain(
    rec: SimpleNamespace,
) -> None:
    pools, worker = _mod("sdlc.pools"), _mod("sdlc.worker")
    light_kw = _built({"KROKER_WORKER_POOL": "all", "KROKER_HARNESS_QUEUE": "pools-q"}, rec)[1]
    assert light_kw["workflows"] == [] and "max_concurrent_activities" not in light_kw
    assert sorted(_name(a) for a in light_kw["activities"]) == sorted(pools.LIGHT_ACTIVITIES)
    assert [_name(a) for a in light_kw["activities"]] == [
        _name(a) for a in worker.light_activities()]
    rec.built.clear()
    core_kw = _built({}, rec)[-1]
    assert len(core_kw["workflows"]) == 10 and "identity" not in core_kw
    assert [_name(a) for a in core_kw["activities"]] == [
        _name(a) for a in worker.get_worker_activities()]


def _steady(rec: SimpleNamespace, want: int) -> None:
    with contextlib.suppress(TimeoutError):  # main() never returns: the timeout ends it
        asyncio.run(asyncio.wait_for(_mod("sdlc.worker").main(), 0.5))
    assert len(rec.running) == want, f"expected {want} workers, built {len(rec.built)}"


def test_main_default_builds_light_before_core_and_reaches_steady_state(
    rec: SimpleNamespace, capsys: pytest.CaptureFixture[str],
) -> None:
    _steady(rec, 2)
    assert [kw["task_queue"] for kw in rec.built] == ["kroker-light", "ai-sdlc"]
    assert rec.built[0]["identity"].startswith("light@") and rec.connects == 1
    assert "kroker-light" in capsys.readouterr().out


def test_main_refuses_a_bad_light_queue_before_connecting(
    rec: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(ENV, "bad q")
    with pytest.raises(SystemExit, match=ENV):
        try:
            asyncio.run(asyncio.wait_for(_mod("sdlc.worker").main(), 5))
        except TimeoutError:
            pytest.fail("main() ran instead of refusing the bad light queue")
    assert rec.connects == 0 and rec.built == [] and rec.janitors == 0


# ---------------------------------------------------------------- start_graph_run

class _StartClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def start_workflow(self, _wf: Any, arg: Any, **kw: Any) -> str:
        self.calls.append({"arg": arg, **kw})
        return "handle"


_NOOP = SimpleNamespace(put=lambda *_a, **_k: None, put_pointer=lambda *_a, **_k: None,
                        put_registry=lambda *_a, **_k: "r" * 8)


def _run_input(cfg: Any | None = None) -> Any:
    graph = SimpleNamespace(content_sha=lambda: "g", document_sha=lambda: "d")
    return SimpleNamespace(graph=graph, roles={}, **({} if cfg is None else {"cfg": cfg}))


async def _start(client: _StartClient, run_input: Any, task_queue: str = "ai-sdlc") -> None:
    from sdlc.graph.start import start_graph_run

    await start_graph_run(client, object(), run_input, id="wf-t112", task_queue=task_queue,
                          store=_NOOP)


@pytest.mark.parametrize(("env", "queue", "stamped"), [
    ({}, "ai-sdlc", "kroker-light"), ({ENV: "off"}, "ai-sdlc", None),
    ({ENV: "custom-light"}, "ai-sdlc", "custom-light"),
    ({}, "kroker-demo-local", None), ({}, "kroker-demo-x", None)])
def test_start_graph_run_stamps_the_light_queue_except_on_demo_queues(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], queue: str, stamped: str | None
) -> None:
    for var, value in env.items():
        monkeypatch.setenv(var, value)
    cfg = SimpleNamespace(light_queue=None, harness_queue=None)
    client = _StartClient()
    asyncio.run(_start(client, _run_input(cfg), task_queue=queue))
    assert cfg.light_queue == stamped and client.calls[0]["task_queue"] == queue


def test_start_graph_run_tolerates_a_cfg_less_input_and_keeps_a_set_queue() -> None:
    client = _StartClient()
    asyncio.run(_start(client, _run_input()))
    assert client.calls, "a cfg-less input must still start"
    cfg = SimpleNamespace(light_queue="kept", harness_queue=None)
    asyncio.run(_start(_StartClient(), _run_input(cfg)))
    assert cfg.light_queue == "kept"


# ----------------------------------------------------------------- forced replay

@pytest.mark.asyncio
async def test_forced_light_queue_replay_reaches_on_light(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.replay.harness import HISTORIES, load_history, replayer
    from tests.replay.test_pools_replay import _history_names, _replay_workflows

    pools = _mod("sdlc.pools")
    real = pools.on_light
    forced: list[tuple[dict[str, Any], str | None]] = []

    def forcing(opts: Any, queue: str | None) -> dict[str, Any]:
        forced.append((dict(opts), queue))
        return real(opts, FORCED)

    monkeypatch.setattr(pools, "on_light", forcing)
    names = _history_names()
    assert names and HISTORIES.is_dir(), "no histories to replay"
    workflows = _replay_workflows()
    failures: dict[str, object] = {}
    for name in names:
        result = await replayer(*workflows).replay_workflow(
            load_history(name), raise_on_replay_failure=False)
        if result.replay_failure is not None:
            failures[name] = result.replay_failure
    assert not failures, f"histories failed to replay with forced light queue: {failures}"
    assert forced, "no on_light call reached: the forced-queue patch is vacuous"


# ------------------------------------------------------ live (temporal tier)

def _activity_runs(history: Any) -> list[tuple[str, str, str]]:
    """(activity name, task queue, worker identity) for every scheduled activity."""
    from temporalio.api.enums.v1 import EventType

    started = {
        e.activity_task_started_event_attributes.scheduled_event_id:
            e.activity_task_started_event_attributes.identity
        for e in history.events if e.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED
    }
    return [
        (a.activity_type.name, a.task_queue.name, started.get(e.event_id, ""))
        for e in history.events
        if e.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED
        for a in [e.activity_task_scheduled_event_attributes]
    ]


def _worker(client: Any, queue: str, who: str, acts: list[Any], **kw: Any) -> Any:
    from temporalio.worker import UnsandboxedWorkflowRunner, Worker

    return Worker(client, task_queue=queue, identity=who, activities=acts,
                  workflow_runner=UnsandboxedWorkflowRunner(), **kw)


async def _run_live(scenario: Any, cfg: Any, make: Callable[[Any], list[Any]]) -> list[Any]:
    from temporalio.testing import WorkflowEnvironment

    from sdlc.converter import sdlc_data_converter
    from sdlc.workflows.graph import GraphWorkflow
    from sdlc.workflows.graph_catalog import build_run_input
    from tests.replay.test_pools_replay import _histories_with_children

    async with await WorkflowEnvironment.start_local(data_converter=sdlc_data_converter) as env:
        async with contextlib.AsyncExitStack() as stack:
            for w in make(env.client):
                await stack.enter_async_context(w)
            handle = await env.client.start_workflow(
                GraphWorkflow.run, build_run_input(scenario.idea(), cfg, scenario.seeded()),
                id=f"t112-light-{uuid.uuid4()}", task_queue=CORE_Q)
            driver = asyncio.ensure_future(scenario.drive(handle, env))
            await asyncio.wait_for(handle.result(), timeout=180)
            await driver
            return await _histories_with_children(env.client, handle)


def _greenfield(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Any, Any]:
    from tests.replay.scenarios import SCENARIOS

    monkeypatch.delenv("KROKER_HARNESS_QUEUE", raising=False)
    monkeypatch.delenv(ENV, raising=False)
    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path))
    monkeypatch.setenv("SDLC_RUNS_ROOT", str(tmp_path))
    scenario = next(s for s in SCENARIOS if s.name == "greenfield_happy")
    scenario.before()
    return scenario, scenario.cfg()


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_new_run_routes_light_harness_and_core_with_child_inheritance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdlc.agents.runner import SdlcPydanticAIPlugin
    from tests.replay.harness import GOLDEN
    from tests.replay.projection import command_projection
    from tests.replay.test_pools_replay import _replay_workflows

    pools = _mod("sdlc.pools")
    scenario, cfg = _greenfield(monkeypatch, tmp_path)
    cfg.light_queue, cfg.harness_queue = LIGHT_Q, HARNESS_Q
    acts = scenario.activities()
    light = [a for a in acts if _name(a) in pools.LIGHT_ACTIVITIES]
    harness = [a for a in acts if _name(a) in pools.HARNESS_ACTIVITIES]
    core = [a for a in acts if a not in light and a not in harness]

    def make(client: Any) -> list[Any]:
        return [
            _worker(client, CORE_Q, "core@test", core, workflows=_replay_workflows(),
                    plugins=[SdlcPydanticAIPlugin()]),
            _worker(client, LIGHT_Q, "light@test", light),
            _worker(client, HARNESS_Q, "harness@test", harness),
        ]

    histories = await _run_live(scenario, cfg, make)
    runs = [r for h in histories for r in _activity_runs(h)]
    assert any(name in pools.LIGHT_ACTIVITIES for name, _, _ in runs), "no light activity ran"
    for name, queue, who in runs:
        if name in pools.LIGHT_ACTIVITIES:
            assert (queue, who) == (LIGHT_Q, "light@test"), name
        elif name in pools.HARNESS_ACTIVITIES:
            assert (queue, who) == (HARNESS_Q, "harness@test"), name
        else:
            assert (queue, who) == (CORE_Q, "core@test"), name
    golden = json.loads((GOLDEN / "greenfield_happy.json").read_text(encoding="utf-8"))
    assert command_projection(histories[0]) == golden["commands"]


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_pre_split_run_drains_on_core_and_schedules_nothing_on_light(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sdlc.agents.runner import SdlcPydanticAIPlugin
    from tests.replay.test_pools_replay import _replay_workflows

    pools = _mod("sdlc.pools")
    scenario, cfg = _greenfield(monkeypatch, tmp_path)
    cfg.light_queue, cfg.harness_queue = None, None  # a run started before the split
    acts = scenario.activities()
    light = [a for a in acts if _name(a) in pools.LIGHT_ACTIVITIES]

    def make(client: Any) -> list[Any]:
        return [
            _worker(client, CORE_Q, "core@test", acts, workflows=_replay_workflows(),
                    plugins=[SdlcPydanticAIPlugin()]),
            _worker(client, LIGHT_Q, "light@test", light),
        ]

    histories = await _run_live(scenario, cfg, make)
    runs = [r for h in histories for r in _activity_runs(h)]
    assert runs and all(queue == CORE_Q for _, queue, _ in runs), runs
    assert any(name in pools.LIGHT_ACTIVITIES for name, _, _ in runs), "no light activity ran"
    assert all(who == "core@test" for _, _, who in runs), runs
# fmt: on


# Round B (qa-chaos): refusals, boundaries, inheritance, guard bites and live triage routing.

import ast  # noqa: E402
import dataclasses  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from datetime import UTC, datetime  # noqa: E402

BAD_ENV = ["a\n", "a\nb", "a\tb", "a\x00b", "q#x", "café", "default\n", "off\n"]
BAD_FIELD = ["", " kroker-light", "a/b", "a\n", "a" * 201, "café"]


@pytest.mark.parametrize("bad", BAD_ENV)
def test_b_resolve_refuses_control_and_unicode(bad: str) -> None:
    with pytest.raises(ValueError, match=ENV):
        _mod("sdlc.pools").resolve_light_queue({ENV: bad})


@pytest.mark.parametrize("ambient", ["bad q", "off"])
def test_b_resolve_explicit_empty_env(monkeypatch: pytest.MonkeyPatch, ambient: str) -> None:
    monkeypatch.setenv(ENV, ambient)
    assert _mod("sdlc.pools").resolve_light_queue({}) == "kroker-light"


def test_b_on_light_keeps_the_callers_options() -> None:
    pools, policy, empty = _mod("sdlc.pools"), object(), {}
    assert pools.on_light(empty, "q") == {"task_queue": "q"} and empty == {}
    assert pools.on_light(empty, None) is not empty
    opts = {"retry_policy": policy, "heartbeat_timeout": 5}
    out = pools.on_light(opts, "q")
    assert out["retry_policy"] is policy and out["heartbeat_timeout"] == 5
    assert opts == {"retry_policy": policy, "heartbeat_timeout": 5}


def test_b_light_list_order_and_drain_partition() -> None:
    pools, worker = _mod("sdlc.pools"), _mod("sdlc.worker")
    every = [_name(a) for a in worker.get_worker_activities()]
    light = [_name(a) for a in worker.light_activities()]
    assert light == [n for n in every if n in pools.LIGHT_ACTIVITIES]
    assert len(light) == len(set(light)) and all(n and n == n.strip() for n in light)
    core = [_name(a) for a in worker.core_activities()]
    harness = [_name(a) for a in worker.harness_activities()]
    assert sorted(core + harness) == sorted(every) and not set(core) & set(harness)
    assert set(light) <= set(core), "core no longer drains the light activities"


def test_b_boot_plan_keeps_its_five_fields() -> None:  # regression guard: passes today
    fields = dataclasses.fields(_mod("sdlc.pools").PoolBootPlan)
    assert [f.name for f in fields] == ["core_worker", "harness_worker", "janitor", "cap", "queue"]


def test_b_pools_with_light_names_stays_a_leaf() -> None:
    code = (
        "import sys, sdlc.pools as p; assert len(p.LIGHT_ACTIVITIES) == 61\n"
        "bad = [m for m in sys.modules\n"
        "       if m.startswith(('sdlc.worker', 'sdlc.stages', 'sdlc.workflows'))]\n"
        "assert not bad, bad"
    )
    env = {**os.environ, "PYTHONPATH": str(Path(_mod("sdlc").__file__).parents[1])}
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert proc.returncode == 0, proc.stderr


# ------------------------------------------------- B: worker refusals and topology


@pytest.mark.parametrize("pool", [None, "all", "core", "harness"])
@pytest.mark.parametrize("bad", ["bad q", " off", "a/b", "a" * 201])
def test_b_main_refuses_in_every_pool(
    rec: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    bad: str,
    pool: str | None,
) -> None:
    monkeypatch.setenv(ENV, bad)
    if pool:  # None is the single-pool default: no pool variables at all
        monkeypatch.setenv("KROKER_WORKER_POOL", pool)
        monkeypatch.setenv("KROKER_HARNESS_QUEUE", "pools-q")
    with pytest.raises(SystemExit, match=ENV):
        try:
            asyncio.run(asyncio.wait_for(_mod("sdlc.worker").main(), 1))
        except TimeoutError:
            pytest.fail("main() ran instead of refusing the bad light queue")
    assert (rec.connects, rec.built, rec.janitors) == (0, [], 0)
    assert "worker running" not in capsys.readouterr().out


def test_b_harness_pool_ignores_a_custom_light_queue(rec: SimpleNamespace) -> None:
    env = {"KROKER_WORKER_POOL": "harness", "KROKER_HARNESS_QUEUE": "pools-q", ENV: "custom-light"}
    assert [kw["task_queue"] for kw in _built(env, rec)] == ["pools-q"]


def test_b_cap_limits_only_the_harness_worker(rec: SimpleNamespace) -> None:
    built = _built({"KROKER_HARNESS_QUEUE": "pools-q", "KROKER_HARNESS_CAP": "2"}, rec)
    assert [kw.get("max_concurrent_activities") for kw in built] == [2, None, None]
    assert all("max_concurrent_activities" not in kw for kw in built[1:])


@pytest.mark.parametrize(
    ("mode", "kwargs", "queues"),
    [
        ("all", {}, ["pools-q", "kroker-light", "ai-sdlc"]),
        ("core", {}, ["kroker-light", "ai-sdlc"]),
        ("harness", {}, ["pools-q"]),
        ("core", {"light_queue": None}, ["ai-sdlc"]),
        ("core", {"light_queue": ""}, ["ai-sdlc"]),
    ],
)
def test_b_build_workers_light_queue_argument(
    rec: SimpleNamespace, mode: str, kwargs: dict[str, Any], queues: list[str]
) -> None:
    pools, worker = _mod("sdlc.pools"), _mod("sdlc.worker")
    assert pools.LIGHT_QUEUE_DEFAULT == "kroker-light"
    plan = pools.boot_plan_from_env({"KROKER_WORKER_POOL": mode, "KROKER_HARNESS_QUEUE": "pools-q"})
    worker._build_workers(object(), plan, **kwargs)
    assert [kw["task_queue"] for kw in rec.built] == queues


# ------------------------------------------------- B: root inputs and start paths


@pytest.mark.parametrize("bad", BAD_FIELD, ids=["empty", "padded", "slash", "nl", "201", "utf"])
@pytest.mark.parametrize("name", INPUT_NAMES)
def test_b_inputs_refuse_boundary_names(name: str, bad: str) -> None:
    with pytest.raises(ValidationError) as exc:
        _make_input(name, light_queue=bad)
    errors = exc.value.errors()
    assert any("light_queue" in e["loc"] and e["type"] != "extra_forbidden" for e in errors)


def test_b_start_graph_run_refuses_before_any_write(monkeypatch: pytest.MonkeyPatch) -> None:
    from sdlc.graph.start import start_graph_run

    writes: list[str] = []
    store = SimpleNamespace(
        **{n: lambda *_a, _n=n: writes.append(_n) for n in ("put", "put_pointer", "put_registry")}
    )
    monkeypatch.setenv(ENV, "bad q")
    monkeypatch.delenv("KROKER_HARNESS_QUEUE", raising=False)
    client, cfg = _StartClient(), SimpleNamespace(light_queue=None, harness_queue=None)
    with pytest.raises(ValueError, match=ENV):
        asyncio.run(
            start_graph_run(
                client, object(), _run_input(cfg), id="w", task_queue="ai-sdlc", store=store
            )
        )
    assert (client.calls, writes, cfg.light_queue) == ([], [], None)


def test_b_demo_queue_is_not_stamped_with_a_custom_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV, "custom-light")
    monkeypatch.delenv("KROKER_HARNESS_QUEUE", raising=False)
    stamped = []
    for queue in ("ai-sdlc", "kroker-demo-local"):
        cfg = SimpleNamespace(light_queue=None, harness_queue=None)
        asyncio.run(_start(_StartClient(), _run_input(cfg), task_queue=queue))
        stamped.append(cfg.light_queue)
    assert stamped == ["custom-light", None]


def test_b_apply_changes_refuses_before_mutating(monkeypatch: pytest.MonkeyPatch) -> None:
    from sdlc.schedules.apply import apply_changes
    from sdlc.schedules.reconcile import Change
    from tests.test_schedule_apply import asset

    touched: list[str] = []

    class Client:
        async def create_schedule(self, sid: str, _s: Any) -> None:
            touched.append(f"create {sid}")

        def get_schedule_handle(self, sid: str) -> Any:
            async def act(*_a: Any) -> None:
                touched.append(f"mutate {sid}")

            return SimpleNamespace(update=act, delete=act)

    monkeypatch.setenv(ENV, "bad q")
    monkeypatch.delenv("KROKER_HARNESS_QUEUE", raising=False)
    changes = [Change("create", "a"), Change("update", "b"), Change("drift", "c")]
    with pytest.raises(ValueError, match=ENV):
        asyncio.run(apply_changes(Client(), [asset("a"), asset("b")], changes, prune=True))
    assert touched == []


def test_b_maintain_enable_refuses_a_bad_queue(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from sdlc.cli import build_parser
    from sdlc.maintenance.cli import _enable

    (tmp_path / ".git").mkdir()
    monkeypatch.setenv(ENV, "bad q")
    monkeypatch.delenv("KROKER_HARNESS_QUEUE", raising=False)
    argv = ["maintain", "enable", "p", "--repo", str(tmp_path), "--no-build-probe"]
    client = _StartClient()
    try:  # the contract allows a clean exit code or a raised ValueError
        code = asyncio.run(_enable(build_parser().parse_args(argv), client))
        said = capsys.readouterr().err
        assert code != 0
    except ValueError as exc:
        said = str(exc)
    assert ENV in said and client.calls == []


# ------------------------------------------------- B: parent to child, notify, price


@pytest.mark.parametrize("queues", [("h-q", "l-q"), (None, None)], ids=["set", "none"])
def test_b_cell_config_copies_both_queues(queues: tuple[str | None, str | None]) -> None:
    from sdlc.benchmarks.workflow import _cell_config
    from sdlc.core.models import IdeaBrief, PipelineConfig, ProjectMode
    from tests.test_benchmark_workflow import _harness_cell, _spec

    spec = _spec().model_copy(update={"harness_queue": queues[0], "light_queue": queues[1]})
    base = PipelineConfig(harness_queue="stale-h")
    base = base.model_copy(update={"light_queue": "stale-l"})
    idea = IdeaBrief(title="t", description="d", mode=ProjectMode.GREENFIELD)
    cfg = _cell_config(base, idea, spec, _harness_cell("openai/gpt-5.2"), bench_run_id="b")
    assert (cfg.harness_queue, cfg.light_queue) == queues


def _capture_activities(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    from temporalio import workflow

    calls: list[dict[str, Any]] = []

    async def execute(_fn: Any, _arg: Any = None, **kw: Any) -> Any:
        calls.append(kw)
        return SimpleNamespace(results=[])

    monkeypatch.setattr(workflow, "execute_activity", execute)
    monkeypatch.setattr(workflow, "info", lambda: SimpleNamespace(workflow_id="w"))
    monkeypatch.setattr(workflow, "now", lambda: datetime(2026, 1, 1, tzinfo=UTC))
    return calls


@pytest.mark.parametrize("source", ["cfg", "state", "setter", "nothing"])
def test_b_notify_resolves_the_light_queue(monkeypatch: pytest.MonkeyPatch, source: str) -> None:
    from sdlc.pending import StageGatePending
    from sdlc.workflows.gates import GateHost

    calls, host = _capture_activities(monkeypatch), GateHost()
    holder = SimpleNamespace(light_queue="l-q", project_key=None)
    if source == "cfg":
        host._cfg = holder  # GraphWorkflow
    elif source == "state":
        host._state = SimpleNamespace(config=holder)  # MaintenanceWorkflow
    elif source == "setter":
        host._set_light_queue("l-q")  # Triage, TidyUp, Assessment, Crew
    pending = StageGatePending.model_construct(kind="stage_gate", key="spec", gate="spec", round=1)
    asyncio.run(host._notify(pending, "opened", datetime(2026, 1, 1, tzinfo=UTC), None))
    assert len(calls) == 1, "notify was not scheduled"
    assert calls[0].get("task_queue") == (None if source == "nothing" else "l-q")
    assert source != "nothing" or host._resolve_light_queue() is None


@pytest.mark.parametrize("cfg", [None, "l-q"], ids=["no-cfg", "cfg"])
def test_b_price_usage_follows_cfg(monkeypatch: pytest.MonkeyPatch, cfg: str | None) -> None:
    from sdlc.workflows.role_host import RoleHost

    assert _mod("sdlc.pools").on_light({}, cfg) == ({"task_queue": cfg} if cfg else {})
    calls, host = _capture_activities(monkeypatch), RoleHost()
    if cfg:
        host._cfg = SimpleNamespace(light_queue=cfg)
    asyncio.run(host._price("m", 1, 1, 0, 0))
    assert len(calls) == 1 and calls[0].get("task_queue") == cfg


@pytest.mark.parametrize("module", ["triage", "tidyup", "assessment", "crew"])
def test_b_gate_hosts_hand_over_their_queue(module: str) -> None:
    path = Path(_mod(f"sdlc.workflows.{module}").__file__)
    calls = [
        ast.unparse(n)
        for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(n, ast.Call) and ast.unparse(n.func) == "self._set_light_queue"
    ]
    assert calls == ["self._set_light_queue(inp.light_queue)"], module


# ------------------------------------------------- B: the static guard bites
# Synthetic trees through the real guard. These pass today: they prove Round A's rules.

_ACT = "workflow.execute_activity"
_SYNTH = {
    "1b-unrouted": ("rule 1b", f"{_ACT}(cache_get, a, **OPTS)"),
    "1b-harness": ("rule 1b", f"{_ACT}(cache_get, a, **pools.on_harness(OPTS, q))"),
    "1b-both": (
        "rule 1b",
        f"{_ACT}(cache_get, a, **pools.on_light(O, q), **pools.on_harness(O, q))",
    ),
    "1b-forwarder": ("rule 1b", "fwd(cache_get, a)"),
    "1-light": ("rule 1:", f"{_ACT}(run_lint, a, **pools.on_light(OPTS, q))"),
    "2-light": ("rule 2", f"{_ACT}(retain, a, **pools.on_light(OPTS, q))"),
    "2-queue": ("rule 2", f"{_ACT}('agent__x', a, task_queue='kroker-light')"),
    "4-local": ("rule 4", "workflow.execute_local_activity(cache_get, a)"),
}


def _guard(monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    from tests import test_pools_call_sites as guard

    good = f"{_ACT}(cache_get, a, **pools.on_light(O, q))"  # so the walk always has a site
    fwd = f"async def fwd(act, a):\n    await {_ACT}(act, a)\n"
    src = f"{fwd}async def run():\n    await {good}\n    await {body}"
    monkeypatch.setattr(guard, "_parse_tree", lambda: {"synthetic.py": ast.parse(src)})
    names = {n: n for n in ("cache_get", "run_lint", "retain", "agent__x")}
    classes = (names, frozenset({"run_lint"}), frozenset({"cache_get"}), set(names))
    guard.test_harness_sites_routed(classes)


@pytest.mark.parametrize("case", list(_SYNTH))
def test_b_guard_rejects(monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    rule, body = _SYNTH[case]
    # "fwd" forwards its own parameter, so only the call to it can offend.
    with pytest.raises(AssertionError, match=rule):
        _guard(monkeypatch, body)


def test_b_guard_accepts_routed_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    _guard(monkeypatch, f"{_ACT}(cache_get, a, **pools.on_light(OPTS, q))")


@pytest.mark.parametrize("opts", ["SCAN_ACT", "pools.on_harness(SCAN_ACT, q)", None])
def test_b_guard_rejects_unrouted_scan_fanout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, opts: str | None
) -> None:
    from sdlc.workflows.scanning import SCAN_ACTIVITIES
    from tests import test_pools_call_sites as guard

    scans = {a.__temporal_activity_definition.name for a in SCAN_ACTIVITIES.values()}
    monkeypatch.setattr(_mod("sdlc.pools"), "LIGHT_ACTIVITIES", scans, raising=False)
    monkeypatch.setattr(guard, "SRC", tmp_path)
    (tmp_path / "workflows").mkdir()
    extra = f", {opts}" if opts else ""
    source = f"run_or_degrade(SCAN_ACTIVITIES[s], arg{extra}, fallback=f)\n"
    (tmp_path / "workflows" / "scanning.py").write_text(source, encoding="utf-8")
    with pytest.raises(AssertionError, match="dodges kroker-light"):
        guard.test_dynamic_scan_fanout_routes_to_light()


# ------------------------------------------------- B: live triage (temporal tier)


@pytest.mark.temporal
@pytest.mark.asyncio
@pytest.mark.parametrize("light_q", [LIGHT_Q, None], ids=["split", "drain"])
async def test_b_triage_routes_on_three_workers(light_q: str | None) -> None:
    from temporalio import activity
    from temporalio.testing import WorkflowEnvironment

    from sdlc.converter import sdlc_data_converter
    from sdlc.core.models import GateDecision, GateOutcome
    from sdlc.measurement import Measurement
    from sdlc.notify.contract import NotifyInput, Results
    from sdlc.workflows.triage import TriageInput, TriageWorkflow
    from tests import test_triage_workflow_e2e as e2e

    @activity.defn(name="triage_build_probe")
    async def unbuildable(_inp: e2e.TriageProbeInput) -> e2e.SignalResult:
        zero = Measurement.measured(0.0)
        return e2e._ok("build_probe", 1, {"buildable": zero, "runnable": zero})

    @activity.defn(name="notify")
    async def notified(_inp: NotifyInput) -> Results:
        return Results()

    light = [a for a in e2e.ACTIVITIES if a is not e2e.fake_probe] + [notified]
    async with await WorkflowEnvironment.start_time_skipping(
        data_converter=sdlc_data_converter
    ) as env:
        core = [*light, unbuildable]  # as worker-core: a misroute still runs, and is named
        async with (
            _worker(env.client, CORE_Q, "core@test", core, workflows=[TriageWorkflow]),
            _worker(env.client, LIGHT_Q, "light@test", light),
            _worker(env.client, HARNESS_Q, "harness@test", [unbuildable]),
        ):
            harness_q = HARNESS_Q if light_q else None
            handle = await env.client.start_workflow(
                TriageWorkflow.run,
                TriageInput(repo_dir="/r", light_queue=light_q, harness_queue=harness_q),
                id=f"t112-triage-{uuid.uuid4()}",
                task_queue=CORE_Q,
            )
            async with asyncio.timeout(60):
                while not await handle.query(TriageWorkflow.pending_decisions):
                    await env.sleep(1)
                await handle.signal(
                    TriageWorkflow.submit_gate_decision,
                    GateDecision(
                        gate="readiness",
                        round=1,
                        outcome=GateOutcome.APPROVE,
                        decided_by="human",
                        reviewer="qa",
                    ),
                )
                await handle.result()
            runs = _activity_runs(await handle.fetch_history())
    assert {"notify", "triage_resolve_commit", "triage_build_probe"} <= {n for n, _, _ in runs}
    for name, queue, who in runs:
        expected = (CORE_Q, "core@test")
        if light_q:
            probe = name == "triage_build_probe"
            expected = (HARNESS_Q, "harness@test") if probe else (LIGHT_Q, "light@test")
        assert (queue, who) == expected, name
