from sdlc.benchmarks.recorder import record_benchmark


def test_record_benchmark_is_a_temporal_activity():
    # temporalio marks activities; the attr is set by @activity.defn
    assert getattr(record_benchmark, "__temporal_activity_definition", None) is not None


def test_worker_module_imports_record_benchmark():
    # the worker registration list must include it; importing succeeds
    from sdlc import worker

    _worker_activities(worker)  # helper's internal assert is the real check


def _worker_activities(worker):
    # introspect the source for the activities=[...] literal — simplest robust
    # check is that 'record_benchmark' appears in the registered list by name.
    import inspect

    src = inspect.getsource(worker)
    assert "record_benchmark" in src


def test_worker_module_imports_memory_activities():
    from sdlc import worker

    src = __import__("inspect").getsource(worker)
    for name in ("recall_snapshot", "retain", "capture_watermark", "reflect"):
        assert name in src, f"{name} missing from worker registration"


def test_worker_module_imports_run_lint():
    from sdlc import worker

    names = [getattr(a, "__name__", str(a)) for a in worker.get_worker_activities()]
    assert "run_lint" in names, "run_lint missing from worker registration"


def test_worker_module_registers_reflect_workflow():
    # FR-404's original bug was a registered activity that nothing ever
    # called. reflect is only reachable if ReflectWorkflow is registered too.
    from sdlc import worker

    src = __import__("inspect").getsource(worker)
    assert "ReflectWorkflow" in src, "ReflectWorkflow missing from worker"


def test_reflect_workflow_is_reachable_from_the_reflect_activity():
    # the wrapper must actually call the activity — not just exist
    import inspect

    from sdlc.workflows import reflect as mod

    src = inspect.getsource(mod)
    assert "execute_activity" in src
    assert "reflect" in src


def test_worker_registers_research_verify_activity():
    """verify_brief_activity is registered on the worker (via research.ACTIVITIES
    in STAGE_MODULES) so the research workflow's execute_activity call resolves."""
    from sdlc import worker

    names = [getattr(a, "__name__", str(a)) for a in worker.get_worker_activities()]
    assert "verify_brief_activity" in names


def test_worker_registers_the_post_020_workflow_set():
    """020 T025 (plan T050, FR-003): FeatureWorkflow is deleted with its
    registration. 023a T019/T029 add the maintenance pair — the loop and
    its schedule kicker — so the set is ten. 024 T009: the list lives in
    the module-level _ALL_WORKFLOWS (worker.py's line ceiling) and is
    passed as a Name, so a bare literal walk no longer resolves it."""
    import ast
    import inspect

    from sdlc import worker

    module_lists: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(inspect.getsource(worker))):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and isinstance(node.value, ast.List):
                    module_lists[target.id] = {elt.id for elt in node.value.elts}

    registered: set[str] | None = None
    shapes: list[set[str]] = []
    for node in ast.walk(ast.parse(inspect.getsource(worker))):
        # 027 T220: the one Worker call takes its workflows as a parameter; what it is given,
        # where a workflow is hosted at all, is `list(_ALL_WORKFLOWS)` (the orchestrator's
        # Worker and the old core queue's drain alike).
        if (
            isinstance(node, ast.Call)
            and getattr(node.func, "id", "") == "list"
            and node.args
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id in module_lists
        ):
            shapes.append(set(module_lists[node.args[0].id]))
    assert shapes, "nothing hands the module's workflow list to a Worker"
    assert all(shape == shapes[0] for shape in shapes), shapes
    registered = shapes[0]
    assert registered is not None, "no Worker(..., workflows=[...]) call found"
    assert "FeatureWorkflow" not in registered
    assert registered == {
        "GraphWorkflow",
        "BenchmarkWorkflow",
        "ReflectWorkflow",
        "DeploymentWorkflow",
        "TriageWorkflow",
        "TidyUpWorkflow",
        "AssessmentWorkflow",
        "CrewTaskWorkflow",
        "MaintenanceWorkflow",
        "MaintenanceKickWorkflow",
    }
