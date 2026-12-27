"""027 T220: routing on by default (FR-PLT-030, FR-PLT-031).

Every call site schedules on its activity's class, and new runs start on the orchestrator queue.
The rule: a run started on ``kroker-orchestrator``, or on the old core queue ``ai-sdlc`` it is
renamed from, routes every activity to the class ``pools.py`` gives it; a run started on any other
queue keeps its activities with it. The second half is forced by a measurement (027 T117): the demo
drives its own worker on ``kroker-demo-<id>`` with scripted harness activities, and dies at its
first harness activity if they are routed away; the e2e suites and the replay captures start their
runs on queues of their own for the same reason.

One topology follows (the owner's ruling of 2026-12-24): a boot with no ``KROKER_WORKER_PROCESS``
runs every class in one process, with the old queues drained; the pool names of 024 map onto the
processes they now are. The rows of the mapping are in ``tests/test_pools.py``; the walk that
refuses an unrouted site, or a reader of a run's queue fields, in
``tests/test_pools_call_sites.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from temporalio import activity

from sdlc import pools
from sdlc.pools import QueueClass, UnknownActivity
from sdlc.task_queue import TASK_QUEUE

ROOT = Path(__file__).resolve().parents[1]


def _started_on(monkeypatch: pytest.MonkeyPatch, queue: str | None) -> None:
    """Where the run under test was started: what ``workflow.info().task_queue`` answers in a
    workflow, and None outside one."""
    monkeypatch.setattr(pools, "_started_on", lambda: queue)


# --- the start queue -------------------------------------------------------------------------


def test_new_runs_start_on_the_orchestrator_queue() -> None:
    # The concept (14.4): "New runs start on kroker-orchestrator". T203 held the two names equal
    # until this task; the pin turns, and the old core queue stays what the drain keeps served.
    assert TASK_QUEUE == QueueClass.ORCHESTRATOR.value == "kroker-orchestrator"
    assert TASK_QUEUE != pools.OLD_CORE_QUEUE
    assert pools.OLD_CORE_QUEUE == "ai-sdlc"
    assert pools.ROUTED_QUEUES == frozenset({TASK_QUEUE, pools.OLD_CORE_QUEUE})


# --- the rule ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("activity", "cls"),
    [
        ("run_lint", QueueClass.SANDBOX),
        ("create_worktree", QueueClass.SANDBOX),
        ("scan_ci", QueueClass.LIGHT),
        ("notify", QueueClass.LIGHT),
        ("judge_artifact", QueueClass.LLM),
        ("reflect", QueueClass.MEMORY),
    ],
)
def test_a_run_started_on_the_orchestrator_or_the_old_core_queue_routes_by_class(
    activity: str, cls: QueueClass
) -> None:
    # An old run, started on ai-sdlc before the rename, routes by class too once its code does:
    # its sandbox-class work then runs in the sandbox process, not in the core process's drain
    # worker. Replay tolerates the change of queue (R7, tests/replay/test_pools_replay.py).
    assert pools.class_queue(activity, TASK_QUEUE) == cls.value
    assert pools.class_queue(activity, pools.OLD_CORE_QUEUE) == cls.value


@pytest.mark.parametrize("queue", ["kroker-demo-1a2b3c4d", "e2e", "maint-us3", "ai-sdlc-harness"])
def test_a_run_started_on_any_other_queue_keeps_its_activities(queue: str) -> None:
    assert pools.class_queue("run_lint", queue) is None
    assert pools.class_queue("scan_ci", queue) is None


def test_outside_a_workflow_nothing_is_routed() -> None:
    # The helper's own reader, with nothing monkeypatched: outside a workflow Temporal answers
    # "not in a workflow", and no queue is added.
    assert pools._started_on() is None

    assert pools.on_class({"start_to_close_timeout": 5}, "run_lint") == {
        "start_to_close_timeout": 5
    }
    assert pools.class_queue("run_lint", None) is None


def test_a_workflow_context_that_cannot_say_where_the_run_started_routes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A test's fakes may claim "in a workflow" with no Temporal context behind them (027 T206's
    # payload-guard rows do): Temporal's own info() then raises, and the helper must not carry
    # that into the call site — nothing is known about the run, so nothing is routed.
    import temporalio.workflow as workflow

    def no_context() -> Any:
        # what Temporal itself raises when a fake says "in a workflow" with no context behind
        raise workflow._NotInWorkflowEventLoopError("Not in workflow event loop")

    monkeypatch.setattr(workflow, "in_workflow", lambda: True)
    monkeypatch.setattr(workflow, "info", no_context)

    assert pools.on_class({"start_to_close_timeout": 5}, "run_lint") == {
        "start_to_close_timeout": 5
    }


def test_any_other_failure_to_learn_where_the_run_started_is_not_swallowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # In a real workflow ``workflow.info()`` cannot fail; if it ever did, swallowing it would
    # leave the run's activities waiting on a queue with no poller and nothing to say why. The
    # failure travels: the workflow task fails, loudly.
    import temporalio.workflow as workflow

    def broken() -> Any:
        raise RuntimeError("the context is broken")

    monkeypatch.setattr(workflow, "in_workflow", lambda: True)
    monkeypatch.setattr(workflow, "info", broken)

    with pytest.raises(RuntimeError, match="the context is broken"):
        pools.on_class({"start_to_close_timeout": 5}, "run_lint")


def test_on_class_adds_the_class_queue_and_keeps_the_caller_s_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _started_on(monkeypatch, TASK_QUEUE)
    opts = pools.store_act({"start_to_close_timeout": 5})

    routed = pools.on_class(opts, "run_lint")

    assert routed["task_queue"] == "kroker-sandbox"
    assert routed["retry_policy"] is not None  # the store policy travels with the options
    assert "task_queue" not in opts  # a new dict, as on_harness and on_light gave


def test_on_class_keeps_the_caller_s_options_as_they_are(monkeypatch: pytest.MonkeyPatch) -> None:
    # 027 T112's row, carried: the copy is a new dict that carries the caller's objects as they
    # are (a retry policy is not cloned), and empty options yield a new dict too.
    _started_on(monkeypatch, TASK_QUEUE)
    policy, empty = object(), {}

    out = pools.on_class(empty, "run_lint")

    assert out == {"task_queue": "kroker-sandbox"} and empty == {}
    opts = {"retry_policy": policy, "heartbeat_timeout": 5}
    out = pools.on_class(opts, "run_lint")
    assert out["retry_policy"] is policy and out["heartbeat_timeout"] == 5
    assert opts == {"retry_policy": policy, "heartbeat_timeout": 5}
    _started_on(monkeypatch, "kroker-demo-x")
    again = pools.on_class(empty, "run_lint")
    assert again == {} and again is not empty


def test_on_class_names_the_activity_by_its_definition_as_well_as_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sdlc.worker import get_worker_activities

    _started_on(monkeypatch, TASK_QUEUE)
    lint = next(a for a in get_worker_activities() if a.__name__ == "run_lint")

    assert pools.on_class({}, lint)["task_queue"] == "kroker-sandbox"
    assert pools.on_class({}, lint.__temporal_activity_definition.name)["task_queue"] == (
        "kroker-sandbox"
    )


@activity.defn(name="notify")
async def _fake_with_another_registered_name(inp: object) -> str:
    return "sent"


def test_on_class_names_a_definition_by_its_registered_name_not_its_function(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The only case the definition branch exists for: a definition registered under a name
    # other than its function's (every test fake is one; no production definition is).
    _started_on(monkeypatch, TASK_QUEUE)
    fake = _fake_with_another_registered_name
    assert fake.__name__ != "notify" and fake.__temporal_activity_definition.name == "notify"

    assert pools.on_class({}, fake)["task_queue"] == "kroker-light"
    assert pools.on_class({}, "notify")["task_queue"] == "kroker-light"


def test_in_a_run_on_another_queue_on_class_is_an_equal_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _started_on(monkeypatch, "kroker-demo-1a2b3c4d")

    assert pools.on_class({"a": 1}, "run_lint") == {"a": 1}


def test_a_role_s_own_activity_is_never_routed_by_the_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # pydantic-ai schedules ``agent__<agent>__<kind>`` from a config fixed on the host, so no
    # call site can route them: they ride the run's own queue, and the orchestrator's Worker
    # registers them (the owner's ruling of 2026-12-24). The helper refuses one by name — it is
    # not a call site's to schedule — while a role's activity keeps its role's class (the map's
    # "By").
    _started_on(monkeypatch, TASK_QUEUE)
    classes = {"critic": QueueClass.LLM, "builder": QueueClass.SANDBOX}

    assert pools.class_of("agent__critic__turn", classes) is QueueClass.LLM
    assert pools.class_of("agent__builder__turn", classes) is QueueClass.SANDBOX
    with pytest.raises(UnknownActivity):
        pools.on_class({}, "agent__critic__turn")
    with pytest.raises(UnknownActivity):
        pools.class_of("agent__nobody__turn", classes)


def test_an_activity_with_no_class_refuses_rather_than_running_where_it_pleases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _started_on(monkeypatch, TASK_QUEUE)

    with pytest.raises(UnknownActivity):
        pools.on_class({}, "no_such_activity")


def test_the_helper_reads_the_run_s_queue_and_nothing_else() -> None:
    # Nothing of the environment reaches a routing decision: the class is the authority's, and
    # where the run was started is the run's own fact.
    import inspect

    source = inspect.getsource(pools.on_class)

    assert "class_queue(" in source and "os.environ" not in source


# --- one topology -----------------------------------------------------------------------------


def test_with_no_variable_a_boot_is_every_class_in_one_process() -> None:
    plan = pools.boot_from_env({})

    assert isinstance(plan, pools.ProcessBootPlan)
    assert plan.kind is pools.ProcessKind.ALL
    assert plan.queues == tuple(QueueClass)  # all eight, the orchestrator first
    assert plan.drains == ("ai-sdlc", "ai-sdlc-harness")
    assert plan.janitor is True and plan.cap is None


def test_the_single_node_shape_reads_the_process_environment_when_env_is_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("KROKER_WORKER_PROCESS", raising=False)
    monkeypatch.delenv("KROKER_WORKER_POOL", raising=False)

    assert pools.boot_from_env().kind is pools.ProcessKind.ALL


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_blank_variable_is_no_variable(blank: str) -> None:
    plan = pools.boot_from_env({"KROKER_WORKER_PROCESS": blank, "KROKER_WORKER_POOL": blank})

    assert plan.kind is pools.ProcessKind.ALL


def test_the_single_node_shape_takes_the_cap_and_the_old_harness_queue() -> None:
    plan = pools.boot_from_env({"KROKER_HARNESS_CAP": "3", "KROKER_HARNESS_QUEUE": "acme-harness"})

    assert plan.cap == 3 and plan.drains == ("ai-sdlc", "acme-harness")


def test_a_harness_queue_that_is_the_sandbox_class_leaves_the_core_queue_to_drain_alone() -> None:
    plan = pools.boot_from_env({"KROKER_HARNESS_QUEUE": "kroker-sandbox"})

    assert plan.drains == ("ai-sdlc",)


def test_the_old_all_name_is_the_single_node_shape() -> None:
    assert pools.boot_from_env({"KROKER_WORKER_POOL": "all"}).kind is pools.ProcessKind.ALL


def test_the_old_core_name_boots_the_core_process() -> None:
    plan = pools.boot_from_env({"KROKER_WORKER_POOL": "core"})

    assert plan.kind is pools.ProcessKind.CORE
    assert plan.queues == pools.PROCESS_QUEUES[pools.ProcessKind.CORE]
    assert plan.drains == ("ai-sdlc",)
    assert plan.janitor is False


def test_the_old_harness_name_boots_the_sandbox_process() -> None:
    plan = pools.boot_from_env(
        {
            "KROKER_WORKER_POOL": "harness",
            "KROKER_HARNESS_QUEUE": "acme-harness",
            "KROKER_HARNESS_CAP": "2",
        }
    )

    assert plan.kind is pools.ProcessKind.SANDBOX
    assert plan.queues == (QueueClass.SANDBOX,)
    assert plan.drains == ("acme-harness",)
    assert plan.cap == 2 and plan.janitor is True


def test_the_old_harness_name_drains_the_default_queue_when_none_is_named() -> None:
    plan = pools.boot_from_env({"KROKER_WORKER_POOL": "harness"})

    assert plan.kind is pools.ProcessKind.SANDBOX and plan.drains == ("ai-sdlc-harness",)


def test_the_old_default_sentinel_under_the_harness_name_is_the_default_queue() -> None:
    plan = pools.boot_from_env({"KROKER_WORKER_POOL": "harness", "KROKER_HARNESS_QUEUE": "default"})

    assert plan.drains == ("ai-sdlc-harness",)


@pytest.mark.parametrize("value", ["sidecar", "ALL", "All", " all", "all ", "Harness", "CORE"])
def test_an_unknown_pool_name_refuses_naming_the_variable(value: str) -> None:
    # The name is exact — lowercase, untrimmed (024 T006's row, carried): a typo is refused, not
    # silently read as the shape it resembles.
    with pytest.raises(ValueError, match="KROKER_WORKER_POOL"):
        pools.boot_from_env({"KROKER_WORKER_POOL": value})


def test_a_light_queue_other_than_the_class_is_refused_everywhere(value: str = "off") -> None:
    # A process polls kroker-light, the class; a renamed light queue would be polled by nobody.
    for env in (
        {"KROKER_LIGHT_QUEUE": value},
        {"KROKER_WORKER_POOL": "core", "KROKER_LIGHT_QUEUE": value},
        {"KROKER_WORKER_PROCESS": "sandbox", "KROKER_LIGHT_QUEUE": value},
    ):
        with pytest.raises(ValueError, match="KROKER_LIGHT_QUEUE"):
            pools.boot_from_env(env)


def test_the_pool_topology_s_and_its_routing_helpers_are_gone() -> None:
    # No worker registers activities on the orchestrator queue, and no call site routes by a
    # name a run carries: what is left of 024 is the names an operator still types.
    for name in (
        "PoolBootPlan",
        "PoolMode",
        "pool_boot_plan",
        "boot_plan_from_env",
        "on_harness",
        "on_light",
    ):
        assert not hasattr(pools, name), name


def test_pools_stays_a_leaf() -> None:
    # Read statically: at module level pools imports the standard library alone, so workflow code
    # and the pure validators may import it freely. Temporal is imported inside the functions.
    import ast

    tree = ast.parse(Path(pools.__file__).read_text())
    modules = [
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
    ] + [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]

    assert not [m for m in modules if m and (m.startswith("sdlc") or m.startswith("temporalio"))]


# --- the start paths stamp no queue -----------------------------------------------------------


def test_start_graph_run_stamps_no_queue_and_starts_where_it_is_asked_to(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 024 R6/W-3: a run's queues were resolved on the client and stamped into its inputs. With
    # routing by class there is nothing to stamp: the class is the activity's, and the run's own
    # queue says whether it routes. The two fields stay in the inputs (a contract) and stay as
    # the caller left them.
    from sdlc.core.models import PipelineConfig
    from sdlc.graph.start import start_graph_run

    asked: dict[str, Any] = {}
    pollers: list[str] = []

    class Client:
        async def start_workflow(self, *args: Any, **kwargs: Any) -> str:
            asked.update(kwargs)
            return "handle"

        def describe_task_queue(self, *args: Any, **kwargs: Any) -> Any:
            pollers.append(str(args))
            raise AssertionError("a start resolves no queue")

    class Store:
        def put(self, *args: Any, **kwargs: Any) -> str:
            return "sha"

        def put_registry(self) -> str:
            return "sha"

        def put_pointer(self, *args: Any, **kwargs: Any) -> None:
            return None

    cfg = PipelineConfig()
    run_input = type(
        "Input",
        (),
        {
            "cfg": cfg,
            "graph": type(
                "G", (), {"content_sha": lambda self: "c", "document_sha": lambda self: "d"}
            )(),
            "roles": {},
        },
    )()
    monkeypatch.setenv("KROKER_HARNESS_QUEUE", "ai-sdlc-harness")
    monkeypatch.setattr("sdlc.graph.start.GraphStore", lambda: Store())

    import asyncio

    asyncio.run(start_graph_run(Client(), object(), run_input, id="run-1", task_queue=TASK_QUEUE))

    assert asked["task_queue"] == "kroker-orchestrator"
    assert cfg.harness_queue is None and cfg.light_queue is None
    assert pollers == []


def test_start_graph_run_keeps_a_queue_field_the_caller_set_and_starts_a_cfg_less_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 027 T112's row, carried: a field the caller pre-set is left as it is (nothing reads it),
    # and an input with no cfg at all still starts.
    import asyncio
    from types import SimpleNamespace

    from sdlc.graph.start import start_graph_run

    class Client:
        def __init__(self) -> None:
            self.queues: list[str] = []

        async def start_workflow(self, *args: Any, **kwargs: Any) -> str:
            self.queues.append(str(kwargs["task_queue"]))
            return "handle"

    class Store:
        def put(self, *args: Any, **kwargs: Any) -> str:
            return "sha"

        def put_registry(self) -> str:
            return "sha"

        def put_pointer(self, *args: Any, **kwargs: Any) -> None:
            return None

    monkeypatch.setattr("sdlc.graph.start.GraphStore", lambda: Store())
    graph = SimpleNamespace(content_sha=lambda: "c", document_sha=lambda: "d")
    cfg = SimpleNamespace(light_queue="kept", harness_queue="pools-q")
    set_input = SimpleNamespace(cfg=cfg, graph=graph, roles={})
    bare_input = SimpleNamespace(graph=graph, roles={})
    client = Client()

    asyncio.run(start_graph_run(client, object(), set_input, id="run-1", task_queue=TASK_QUEUE))
    asyncio.run(start_graph_run(client, object(), bare_input, id="run-2", task_queue=TASK_QUEUE))

    assert client.queues == [TASK_QUEUE, TASK_QUEUE]
    assert cfg.light_queue == "kept" and cfg.harness_queue == "pools-q"


def test_no_start_path_resolves_a_queue_nor_stamps_one() -> None:
    # Every product start path, read as text: it starts on TASK_QUEUE and resolves nothing.
    import ast

    for rel in (
        "src/sdlc/graph/start.py",
        "src/sdlc/cli.py",
        "src/sdlc/benchmarks/cli.py",
        "src/sdlc/maintenance/cli.py",
        "src/sdlc/schedules/apply.py",
        "src/sdlc/operator/runtime.py",
    ):
        tree = ast.parse((ROOT / rel).read_text())
        called = {
            n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            for n in ast.walk(tree)
            if isinstance(n, ast.Call)
        }
        assert "resolve_harness_queue" not in called, rel
        assert "resolve_light_queue" not in called, rel
        assert "require_harness_poller" not in called, rel
