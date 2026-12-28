"""Static call-site guard: every activity call is routed on its class (024 T024; 027 T220;
R3/R4 layer 1).

Walks the AST of every ``src/sdlc/**/*.py`` and classifies each activity scheduling call by the
activity it names (a function ``Name`` resolved through the registered activities, or a string
``Constant``). The engine is ``tests/pools_call_walk.py``; this module holds the rows.

A *site* is a direct ``workflow.execute_activity`` / ``workflow.start_activity`` call, or a call
to a **forwarding function**: any function or method one of whose positional parameters is passed
on, as the activity, to a scheduler or to another forwarding function. Forwarders are found across
the whole tree at once, by fixpoint, and keyed by the module they are defined in and their
original name — a call is resolved through its module's own definitions, then its imports under
the name they import, then a module by name (``stages/merge/step.py:_exec_activity``;
``triage.py:_one`` -> ``fanout.py:run_or_degrade`` -> the scheduler, called from
``assessment.py`` and ``scanning.py`` too). A bare name is not enough: ``triage.py``'s ``_one``
and a nested coroutine of the same name in ``graph_dispatch.py`` are different functions. Method
calls do not count ``self``.

Rules (all offenders are listed ``file:line`` in one assertion message):

1. Every site that names a registered activity routes through ``pools.on_class(...)``: a call to
   it among the site's arguments, as a ``**`` splat or as a value passed on to a forwarder. The
   class is the activity's own, so one helper serves every site.
2. The helper names the same activity expression as the site does: a site may not route one
   activity as another.
3. A site carries no hand-written ``task_queue=`` keyword; nothing aliases
   ``workflow.execute_activity`` / ``workflow.start_activity`` (any use other than calling it, a
   ``getattr`` of it, an import of it by bare name); ``workflow`` itself is never loaded as a
   value, nor imported under another name, nor reached through a plain ``import`` of its module
   (``import temporalio.workflow as tw``), nor by reflection (``workflow.__dict__``,
   ``import_module("temporalio.workflow")``). (A model's field named ``workflow`` is a target,
   not a load.) This is the list of shapes the walk refuses; it is not a proof that the
   scheduler cannot be reached some other way.
4. No ``workflow.execute_local_activity`` call names a registered activity.
5. Every scheduler or forwarder call is a site, and a site whose activity the walk cannot read —
   a local alias, a choice, a splat, a parameter no caller gives as a forwarder, any other
   expression — is an offender. Three shapes are allowed without a name, each counted: a
   forwarder's own body (it reads its activity parameter in a scheduler call); a chain link (it
   hands the parameter to another forwarder); and a dynamic site bound by its own row, by name
   (``DYNAMIC_SITES``: the scan fan-out's ``SCAN_ACTIVITIES[...]``). Rule 3 holds at each of
   them, and rule 2 wherever one carries a router. And a forwarder passes its callers' options
   on: a router a caller hands it lands in a parameter its hops hand on as options
   (``**kwargs``; ``run_or_degrade``'s ``opts``, which ``triage._one`` gives it by position;
   never the activity parameter itself), and a hop carries either a router of its own or every
   such parameter.
6. Every dynamic scan fan-out (``run_or_degrade(SCAN_ACTIVITIES[...], ...)`` in
   ``workflows/scanning.py``) passes ``pools.on_class(...)`` naming the same expression as its
   options, and every scan activity is a light activity.
7. Every ``pools.on_class(...)`` call — and every forwarder's name but a plain binding the walk
   follows — in a module sits at a site: a router or a forwarder handed to anything else — a
   forwarder that stopped scheduling, a wrapper, ``partial``, a list — is an offender.

The start paths (024 T029, R6, static layer) resolve no queue and check no poller: a run starts
on the orchestrator queue, and every activity goes to its class. Their census is held here.

That nothing reads a run's queue fields is ``tests/test_queue_fields_unread.py``.
"""

from __future__ import annotations

import ast
from collections import Counter
from typing import Any

import pytest

from tests.pools_call_walk import (  # noqa: E402 -- the engine is a helper module
    DYNAMIC_SITES,
    ROUTER,
    SRC,
    _callee_name,
    _contexts,
    _forwarders,
    _functions,
    _is_workflow_attr,
    _parameter_index,
    _parameters,
    _passes_its_activity_on,
    _router_activity,
    _walk_offenders,
)

FIELDS = ("harness_queue", "light_queue")

Classes = tuple[dict[str, str], set[str]]


def _parse_tree() -> dict[str, ast.Module]:
    root = SRC.parent.parent
    return {
        p.relative_to(root).as_posix(): ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        for p in sorted(SRC.rglob("*.py"))
    }


@pytest.fixture(scope="module")
def classes() -> Classes:
    """(function name -> activity name, every registered name)."""
    from sdlc.worker import get_worker_activities

    by_func: dict[str, str] = {}
    for act in get_worker_activities():
        defn: Any = act.__temporal_activity_definition  # type: ignore[attr-defined]
        by_func[act.__name__] = defn.name
        by_func.setdefault(defn.name, defn.name)
    return by_func, set(by_func.values())


def test_every_site_routes_on_its_activity_s_class(classes: Classes) -> None:
    by_func, registered = classes
    assert registered, "no activity is registered: nothing can be checked"
    trees = _parse_tree()
    offenders, sites, links = _walk_offenders(trees, by_func, registered)

    assert sites, "the walk found no activity call sites at all; the test is broken"
    # The fixpoint and the walk agree on what a forwarder is: every function the fixpoint names
    # has a hop the walk reads (its body, or the link that hands the parameter on), and the walk
    # counted at least one hop per forwarder and one per dynamic site. What these pins do not
    # notice is a function that stopped scheduling its activity: it is no forwarder then, and
    # drops out without a word. A router still handed to one is refused by rule 7, and the row
    # for that is below (`test_a_router_outside_every_site_the_walk_read_is_refused`).
    forwarders = _forwarders(trees)
    context = _contexts(trees)
    definitions = [
        (fn, context[rel])
        for rel, tree in trees.items()
        for fn in _functions(tree)
        if any(
            _parameter_index(fn, p) in forwarders.get((rel, fn.name), set())
            for p in _parameters(fn)
        )
    ]
    kinds = Counter(_passes_its_activity_on(fn, ctx, forwarders) for fn, ctx in definitions)
    assert set(kinds) <= {"body", "chain"} and kinds["body"], kinds
    assert links >= len(definitions) + len(DYNAMIC_SITES), (links, kinds, len(definitions))
    print(
        f"\nthe walk read {sites} sites; {len(definitions)} forwarders "
        f"({dict(kinds)}); dynamic sites {len(DYNAMIC_SITES)}"
    )
    print(
        "forwarders: "
        + "; ".join(
            f"{ctx.rel}:{fn.name} {_passes_its_activity_on(fn, ctx, forwarders)}"
            for fn, ctx in sorted(definitions, key=lambda d: (d[1].rel, d[0].name))
        )
    )

    census = Counter(o.rsplit(":", 2)[0] for o in offenders)
    summary = "\n".join(f"  {c:2d} {f}" for f, c in sorted(census.items()))
    listing = "\n".join(sorted(offenders))
    assert not offenders, (
        f"{len(offenders)} offending site(s) over {sites} resolved sites.\n"
        f"per file:\n{summary}\n{listing}"
    )


# ------------------------------------------------- rule 3: the shapes the walk refuses


_SYNTH = {"run_lint": "run_lint", "cache_get": "cache_get", "retain": "retain"}


def _synth(src: str) -> list[str]:
    return _walk_offenders({"<module>": ast.parse(src)}, _SYNTH, set(_SYNTH))[0]


def test_the_walk_accepts_a_site_routed_on_its_own_activity() -> None:
    routed = (
        "async def f():\n"
        "    await workflow.execute_activity(run_lint, x, **pools.on_class(OPTS, run_lint))\n"
    )
    positional = (  # the tree's shape: options by name, handed on by position (triage._one)
        "def _one(kind, act, arg, opts):\n"
        "    return workflow.execute_activity(act, arg, **opts)\n"
        "async def f():\n"
        "    await _one('secrets', cache_get, sig, pools.on_class(OPTS, cache_get))\n"
    )
    assert _synth(routed) == []
    assert _synth(positional) == []


@pytest.mark.parametrize(
    ("src", "rule"),
    [
        pytest.param(
            "async def f():\n    await workflow.execute_activity(run_lint, x, **OPTS)\n",
            "rule 1",
            id="1-unrouted",
        ),
        pytest.param(
            "async def f():\n"
            "    await workflow.execute_activity(run_lint, x, task_queue='kroker-sandbox')\n",
            "rule 1",
            id="1-hand-written-queue-is-not-the-helper",
        ),
        pytest.param(
            "async def f():\n"
            "    await workflow.execute_activity(run_lint, x, **pools.on_class(OPTS, cache_get))\n",
            "rule 2",
            id="2-routed-as-another-activity",
        ),
        pytest.param(
            "async def f():\n"
            "    await workflow.execute_activity(run_lint, x, "
            "**pools.on_class(OPTS, run_lint), task_queue='q')\n",
            "rule 3",
            id="3-hand-written-beside-the-helper",
        ),
        pytest.param(
            "async def f():\n"
            "    await workflow.execute_activity(run_lint, x, **other.on_class(OPTS, run_lint))\n",
            "rule 1",
            id="1-not-the-pools-helper",
        ),
        pytest.param(
            "async def f():\n    await workflow.execute_local_activity(retain)\n",
            "rule 4",
            id="4-local-activity-with-a-class",
        ),
        pytest.param(
            "async def f():\n    g = getattr(workflow, 'execute_activity')\n",
            "rule 3",
            id="3-scheduler-by-getattr",
        ),
        pytest.param(
            "import temporalio.workflow as tw\n"
            "async def f():\n    await tw.workflow.execute_activity(run_lint, x)\n",
            "rule 3",
            id="3-workflow-s-module-under-a-plain-import",
        ),
        pytest.param(
            "async def f():\n    await workflow.__dict__['execute_activity'](run_lint, x)\n",
            "rule 3",
            id="3-scheduler-by-reflection",
        ),
        pytest.param(
            "from importlib import import_module\n"
            "async def f():\n"
            "    await import_module('temporalio.workflow').execute_activity(run_lint, x)\n",
            "rule 3",
            id="3-workflow-s-module-imported-dynamically",
        ),
    ],
)
def test_the_walk_refuses_each_evasion(src: str, rule: str) -> None:
    found = _synth(src)
    assert found and any(rule in f for f in found), found


def test_the_walk_refuses_an_unrouted_site_through_a_forwarder() -> None:
    # The forwarder's own body is an indirect site (its parameter); the caller's is the one the
    # walk resolves, and the caller forgot the helper there.
    src = (
        "def _exec_activity(fn, *a, **kw):\n"
        "    return workflow.execute_activity(fn, *a, **kw)\n"
        "async def f():\n"
        "    await _exec_activity(cache_get, 1, **OPTS)\n"
    )
    found = _synth(src)
    assert found and "rule 1: 'cache_get' is not routed" in found[0], found


# ------------------------------- review round 1: what the walk used to skip in silence (rule 5)


def test_a_forwarder_defined_in_another_module_is_known_where_it_is_used() -> None:
    # The fixpoint runs over every module at once: run_or_degrade lives in fanout.py and is called
    # from assessment.py and triage.py (ten sites on the tree at round 1, outside the walk's sight).
    trees = {
        "fanout.py": ast.parse(
            "def run_or_degrade(activity, arg, opts=None):\n"
            "    return workflow.execute_activity(activity, arg, **(opts or {}))\n"
        ),
        "assessment.py": ast.parse(
            "from fanout import run_or_degrade\n"
            "async def f():\n"
            "    await run_or_degrade(run_lint, 1, OPTS)\n"
        ),
    }

    found, sites, bodies = _walk_offenders(trees, _SYNTH, set(_SYNTH))

    assert sites == 1 and bodies == 1, (sites, bodies)
    assert found and "rule 1: 'run_lint' is not routed" in found[0], found
    # and the same site, routed, is accepted across the modules
    trees["assessment.py"] = ast.parse(
        "from fanout import run_or_degrade\n"
        "async def f():\n"
        "    await run_or_degrade(run_lint, 1, pools.on_class(OPTS, run_lint))\n"
    )
    assert _walk_offenders(trees, _SYNTH, set(_SYNTH))[:2] == ([], 1)


@pytest.mark.parametrize(
    ("src", "what"),
    [
        pytest.param(
            "async def f():\n    act = run_lint\n"
            "    await workflow.execute_activity(act, x, **OPTS)\n",
            "a local alias",
            id="activity-aliased-to-a-local-name",
        ),
        pytest.param(
            "async def f():\n"
            "    await workflow.execute_activity(run_lint if c else cache_get, x, **OPTS)\n",
            "an expression",
            id="a-choice-between-activities",
        ),
        pytest.param(
            "def go(*a, **k):\n    return workflow.execute_activity(*a, **k)\n"
            "async def f():\n    await go(run_lint, x, **OPTS)\n",
            "splat",
            id="a-forwarder-that-splats",
        ),
        pytest.param(
            "def go(*, activity, **k):\n    return workflow.execute_activity(activity, 1, **k)\n"
            "async def f():\n    await go(activity=run_lint, **OPTS)\n",
            "parameter",
            id="a-forwarder-taking-the-activity-by-keyword",
        ),
        pytest.param(
            "async def f():\n    wf = workflow\n"
            "    await wf.execute_activity(run_lint, x, **OPTS)\n",
            "rule 3",
            id="workflow-aliased",
        ),
        pytest.param(
            "from temporalio import workflow as wf\n"
            "async def f():\n    await wf.execute_activity(run_lint, x, **OPTS)\n",
            "rule 3",
            id="workflow-imported-under-another-name",
        ),
    ],
)
def test_the_walk_refuses_a_site_it_cannot_read_rather_than_skipping_it(
    src: str, what: str
) -> None:
    # None of these shapes is on the tree; each used to pass in silence.
    found = _synth(src)

    assert found and any(what in f for f in found), found


# --------------- review round 2, closure: what the seat measured in the walk (rules 3, 5 and 7)


def _synth_trees(**modules: str) -> tuple[list[str], int, int]:
    return _walk_offenders(
        {name: ast.parse(src) for name, src in modules.items()}, _SYNTH, set(_SYNTH)
    )


_FANOUT = (  # the tree's own forwarder, as workflows/fanout.py has it
    "async def run_or_degrade(activity, arg, opts, *, fallback):\n"
    "    try:\n"
    "        return await workflow.execute_activity(activity, arg, **opts)\n"
    "    except Exception:\n"
    "        return fallback()\n"
)


@pytest.mark.parametrize(
    ("body", "what"),
    [
        pytest.param(
            "    return workflow.execute_activity(fn, *a)\n",
            "does not pass its callers' options on",
            id="drops-the-callers-options",
        ),
        pytest.param(
            "    return workflow.execute_activity(fn, *a, **kw, task_queue='q')\n",
            "rule 3",
            id="writes-its-own-task-queue",
        ),
        pytest.param(
            "    return workflow.execute_activity(fn, *a, **pools.on_class(OPTS, cache_get))\n",
            "rule 2",
            id="routes-its-parameter-as-another-activity",
        ),
        pytest.param(
            "    if fn is None:\n        return await workflow.execute_activity(fn, 1)\n"
            "    return workflow.execute_activity(fn, *a, **kw)\n",
            "does not pass its callers' options on",
            id="schedules-the-parameter-twice-once-without-the-options",
        ),
    ],
)
def test_a_forwarder_s_body_passes_its_callers_options_on_or_is_refused(
    body: str, what: str
) -> None:
    # Rule 5's exception for a forwarder's body used to skip rules 1 to 3: a body that discarded
    # every caller's router was green — and on the tree, research/step.py's `_exec_activity`
    # without `**kwargs` is (the seat's mutation).
    src = (
        "async def _exec(fn, *a, **kw):\n"
        + body
        + "async def f():\n    await _exec(run_lint, 1, **pools.on_class(OPTS, run_lint))\n"
    )

    found = _synth(src)

    assert found and any(what in f for f in found), found


@pytest.mark.parametrize(
    ("splat", "link", "accepted"),
    [
        pytest.param(
            ", **opts",
            "run_or_degrade(activity, arg, opts, fallback=lambda: None)",
            True,
            id="as-the-tree-has-it",
        ),
        pytest.param(
            ", **opts",
            "run_or_degrade(activity, arg, fallback=lambda: None)",
            False,
            id="the-link-drops-opts",
        ),
        pytest.param(
            "",
            "run_or_degrade(activity, arg, opts, fallback=lambda: None)",
            False,
            id="the-body-drops-opts",
        ),
    ],
)
def test_the_tree_s_own_chain_passes_the_callers_options_on(
    splat: str, link: str, accepted: bool
) -> None:
    # Options do not only travel as `**kwargs`: run_or_degrade takes them by name (`opts`), and
    # triage._one hands them on by position. A forwarder that drops them anywhere on that road
    # was green.
    found, sites, links = _synth_trees(
        **{
            "src/sdlc/workflows/fanout.py": (
                "async def run_or_degrade(activity, arg, opts, *, fallback):\n"
                "    return await workflow.execute_activity(activity, arg" + splat + ")\n"
            ),
            "src/sdlc/workflows/triage.py": (
                "from .fanout import run_or_degrade\n"
                "class Triage:\n"
                "    async def _one(self, signal_id, activity, arg, opts):\n"
                "        return await " + link + "\n"
                "async def f(t):\n"
                "    return await t._one('secrets', run_lint, sig, "
                "pools.on_class(OPTS, run_lint))\n"
            ),
        },
    )

    if accepted:
        assert (found, sites, links) == ([], 1, 2), (found, sites, links)
    else:
        assert found and "does not pass its callers' options on" in found[0], found


@pytest.mark.parametrize(
    "src",
    [
        pytest.param(
            {
                "fanout.py": _FANOUT,
                "assessment.py": (
                    "from fanout import run_or_degrade as rod\n"
                    "async def f():\n    await rod(run_lint, 1, OPTS)\n"
                ),
            },
            id="imported-under-another-name",
        ),
        pytest.param(
            {
                "fanout.py": _FANOUT,
                "assessment.py": (
                    "import fanout\n"
                    "async def f():\n    await fanout.run_or_degrade(run_lint, 1, OPTS)\n"
                ),
            },
            id="called-through-its-module",
        ),
        pytest.param(
            {
                "fanout.py": _FANOUT
                + "go = run_or_degrade\nasync def f():\n    await go(run_lint, 1, OPTS)\n"
            },
            id="bound-to-a-variable",
        ),
        pytest.param(
            {
                "fanout.py": _FANOUT,
                "assessment.py": (
                    "from fanout import *\n"
                    "async def f():\n    await run_or_degrade(run_lint, 1, OPTS)\n"
                ),
            },
            id="imported-with-a-star",
        ),
    ],
)
def test_a_forwarder_is_found_however_its_callee_is_spelled(src: dict[str, str]) -> None:
    # Each of these was neither a site nor an offender: the (module, name) key was built from the
    # callee's local spelling, and only a plain name was resolved at all.
    found, sites, _ = _synth_trees(**src)

    assert sites == 1, (found, sites)  # the caller's site is read
    assert found and "rule 1: 'run_lint' is not routed" in found[0], found


@pytest.mark.parametrize(
    "src",
    [
        pytest.param(
            "import temporalio.workflow as tw\n"
            "async def f():\n    await tw.workflow.execute_activity(run_lint, x, **OPTS)\n",
            id="import-temporalio-workflow-as",
        ),
        pytest.param(
            "import temporalio\n"
            "async def f():\n    await temporalio.workflow.execute_activity(run_lint, x, **OPTS)\n",
            id="import-temporalio",
        ),
    ],
)
def test_workflow_reached_through_its_package_is_seen_and_its_import_refused(src: str) -> None:
    # Rule 3 read `from ... import` statements only, and knew `workflow` by that spelling alone.
    found = _synth(src)

    assert any("rule 1: 'run_lint' is not routed" in f for f in found), found  # seen
    assert any("rule 3" in f and "import" in f for f in found), found  # and the import refused


def test_the_sandbox_s_own_import_forms_are_accepted() -> None:
    for src in (
        "from temporalio import workflow\n",  # the sandbox's form
        "import temporalio.workflow as workflow\n",  # pools.py's, inside a function
    ):
        found = _synth(
            src + "async def f():\n"
            "    await workflow.execute_activity(run_lint, x, **pools.on_class(OPTS, run_lint))\n"
        )

        assert found == [], (src, found)


@pytest.mark.parametrize(
    "src",
    [
        pytest.param(
            "async def f(act, opts):\n    return await workflow.execute_activity(act, 1)\n"
            "async def g():\n    return await f(run_lint, pools.on_class(OPTS, run_lint))\n",
            id="a-forwarder-that-never-splats-its-options-parameter",
        ),
        pytest.param(
            "async def f(act, *a):\n    return await workflow.execute_activity(act, *a)\n"
            "async def g():\n"
            "    return await f(run_lint, 1, **pools.on_class(OPTS, run_lint))\n",
            id="a-router-splatted-into-a-forwarder-without-a-splat-parameter",
        ),
    ],
)
def test_a_router_a_caller_hands_a_forwarder_must_reach_the_scheduler(src: str) -> None:
    found = _synth(src)

    assert found and "does not pass its callers' options on" in found[0], found


def test_a_router_outside_every_site_the_walk_read_is_refused() -> None:
    # A forwarder that stopped scheduling its activity is no forwarder to the fixpoint, and its
    # callers' routers would be seen by nobody: the row over the tree stayed green, with its two
    # callers gone from sight.
    src = (
        "async def _exec(fn, *a, **kw):\n    return None\n"
        "async def f():\n    await _exec(run_lint, 1, **pools.on_class(OPTS, run_lint))\n"
    )

    found = _synth(src)

    assert found and "rule 7" in found[0] and "outside every site" in found[0], found


@pytest.mark.parametrize(
    "src",
    [
        pytest.param(
            "from functools import partial\n"
            "async def f():\n    return await partial(run_or_degrade)(run_lint, 1)\n",
            id="handed-to-partial",
        ),
        pytest.param("WRAPPERS = [run_or_degrade]\n", id="stored-in-a-list"),
        pytest.param(
            "from functools import partial\n"
            "go = run_or_degrade\n"
            "async def f():\n    return await partial(go)(run_lint, 1)\n",
            id="handed-to-partial-through-a-plain-binding",
        ),
    ],
)
def test_a_forwarder_s_name_is_only_ever_called(src: str) -> None:
    # A forwarder handed to anything but a call schedules what it is given where the walk reads
    # nothing; unrouted, it was seen by nobody (rule 7 saw the router, when there was one).
    found = _synth(_FANOUT + src)

    assert found and "rule 7" in found[0] and "forwarder" in found[0], found


def test_a_plain_binding_of_a_forwarder_is_followed_all_the_way() -> None:
    # The one shape rule 7 lets through is the one the walk follows: `go = run_or_degrade`.
    src = _FANOUT + (
        "go = run_or_degrade\ngo2 = go\n"
        "async def f():\n    await go2(run_lint, 1, pools.on_class(OPTS, run_lint))\n"
    )

    assert _synth(src) == []


def test_a_hop_that_routes_itself_does_not_make_the_activity_an_option() -> None:
    # The activity parameter, named inside a hop's own router, was taken for an option parameter
    # — and the forwarder's other hop was refused for not handing "it" on as options.
    src = (
        "async def f(act, **kw):\n"
        "    if act is None:\n"
        "        return await workflow.execute_activity(act, 1, **pools.on_class(OPTS, act))\n"
        "    return await workflow.execute_activity(act, 1, **kw)\n"
        "async def g():\n    return await f(run_lint, **pools.on_class(OPTS, run_lint))\n"
    )

    assert _synth(src) == []


def test_a_dynamic_site_carries_no_hand_written_queue() -> None:
    # The dynamic-site exception skipped rule 3 as well.
    trees = {
        "src/sdlc/workflows/fanout.py": ast.parse(_FANOUT),
        "src/sdlc/workflows/scanning.py": ast.parse(
            "from .fanout import run_or_degrade\n"
            "async def f(sid):\n"
            "    return await run_or_degrade(\n"
            "        SCAN_ACTIVITIES[SCAN_SIGNALS[sid].activity],\n"
            "        arg,\n"
            "        task_queue='kroker-llm',\n"
            "    )\n"
        ),
    }

    found = _walk_offenders(trees, _SYNTH, set(_SYNTH))[0]

    assert found and "rule 3" in found[0], found


def test_an_activity_passed_by_keyword_is_said_so() -> None:
    # It was refused, as "a splat".
    src = _FANOUT + "async def f():\n    await run_or_degrade(activity=run_lint, arg=1)\n"

    found = _synth(src)

    assert found and "by keyword" in found[0], found


# ------------------------------------------------------------------ start paths
# 024 T029 (R6, static layer). Every product start path starts on the orchestrator queue and
# resolves no queue and checks no poller (027 T220): the doctor's `worker pools` row owns that.

# update_schedule has no caller today; it is in the set so a future one is guarded.
START_CALLS = {"start_workflow", "create_schedule", "update_schedule"}
# The demo drives its own demo queue, not the product start paths.
START_ALLOWLIST = {"src/sdlc/demo/run.py"}
EXPECTED_START_SITES = {
    # 027 T204: the three CLI starts, the benchmark and maintenance CLIs go through
    # fairness.start_run, so their direct client.start_workflow sites are gone.
    "src/sdlc/graph/start.py": 1,  # start_graph_run (stamps through the fairness module)
    "src/sdlc/fairness.py": 1,  # the one client start helper, start_run
    "src/sdlc/schedules/apply.py": 1,  # create_schedule inside apply_changes
}
START_FORBIDDEN = {"resolve_harness_queue", "resolve_light_queue", "require_harness_poller"}


def _is_workflow_defn_class(node: ast.AST) -> bool:
    if not isinstance(node, ast.ClassDef):
        return False
    return any(
        _is_workflow_attr(d.func if isinstance(d, ast.Call) else d, {"defn"})
        for d in node.decorator_list
    )


def _called_names(fn: ast.AST) -> set[str]:
    return {
        name
        for c in ast.walk(fn)
        if isinstance(c, ast.Call) and (name := _callee_name(c)) is not None
    }


def _start_sites(
    tree: ast.Module,
) -> list[tuple[ast.Call, list[ast.FunctionDef | ast.AsyncFunctionDef]]]:
    """Start calls outside ``@workflow.defn`` classes, with enclosing functions (inner first)."""
    out: list[tuple[ast.Call, list[ast.FunctionDef | ast.AsyncFunctionDef]]] = []

    def visit(node: ast.AST, fns: list[ast.FunctionDef | ast.AsyncFunctionDef]) -> None:
        if _is_workflow_defn_class(node):
            return  # child starts inside workflows stay on the parent queue (W-2)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in START_CALLS
        ):
            out.append((node, fns))
        inner = [node, *fns] if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) else fns
        for child in ast.iter_child_nodes(node):
            visit(child, inner)

    visit(tree, [])
    return out


def test_start_paths_resolve_nothing_and_check_no_poller() -> None:
    trees = _parse_tree()
    census: Counter[str] = Counter()
    offenders: list[str] = []
    for rel, tree in trees.items():
        if rel in START_ALLOWLIST:
            continue
        for call, fns in _start_sites(tree):
            census[rel] += 1
            names = [_called_names(fn) for fn in fns]
            where = fns[0].name if fns else "<module>"
            called = set().union(*names) if names else set()
            for hit in sorted(START_FORBIDDEN & called):
                offenders.append(f"{rel}:{call.lineno}: {where}() calls {hit} before it starts")
    assert dict(census) == EXPECTED_START_SITES, (
        f"start-path census drifted: found {dict(sorted(census.items()))}, "
        f"expected {dict(sorted(EXPECTED_START_SITES.items()))}"
    )
    assert not offenders, f"{len(offenders)} start path(s) resolve a queue:\n" + "\n".join(
        sorted(offenders)
    )


# ----------------------------------------------- chaos: the walk cannot be evaded


def _outside_workflows(tree: ast.AST) -> list[ast.AST]:
    """Every node outside ``@workflow.defn`` class bodies (same exclusion as ``_start_sites``)."""
    out: list[ast.AST] = []

    def visit(node: ast.AST) -> None:
        if _is_workflow_defn_class(node):
            return
        out.append(node)
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(tree)
    return out


def _alias_sites(tree: ast.AST) -> list[str]:
    """Ways to reach a start scheduler other than calling ``<client>.<scheduler>(...)``."""
    nodes = _outside_workflows(tree)
    call_targets = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
    found: list[str] = []
    for n in nodes:
        line = getattr(n, "lineno", 0)
        if isinstance(n, ast.Attribute) and n.attr in START_CALLS and id(n) not in call_targets:
            found.append(f"{line}: {n.attr} used other than as a call (alias or argument)")
        elif isinstance(n, ast.ImportFrom) and any(a.name in START_CALLS for a in n.names):
            found.append(f"{line}: scheduler imported by bare name")
        elif (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == "getattr"
            and any(isinstance(a, ast.Constant) and a.value in START_CALLS for a in n.args[1:2])
        ):
            found.append(f"{line}: scheduler fetched with getattr")
    return found


def test_start_schedulers_are_never_aliased() -> None:
    offenders = [
        f"{rel}:{hit}" for rel, tree in _parse_tree().items() for hit in _alias_sites(tree)
    ]

    assert not offenders, "start scheduler aliased (dodges the walk):\n" + "\n".join(offenders)


@pytest.mark.parametrize(
    "src",
    [
        "start = client.start_workflow",
        "self._s = c.create_schedule",
        "run = c.update_schedule",
        "x: Any = c.start_workflow",
        "helper(c.start_workflow)",
        "from temporalio.client import start_workflow",
        "from x import create_schedule as cs",
        "f = getattr(c, 'start_workflow')",
        "class Plain:\n    s = c.start_workflow",
    ],
)
def test_alias_detector_catches_evasions(src: str) -> None:
    assert _alias_sites(ast.parse(src)), src


def test_alias_detector_ignores_plain_calls_and_workflow_bodies() -> None:
    plain = "async def f(c):\n    await c.start_workflow(W.run, i)\n    c.update_schedule(1)"
    in_workflow = "@workflow.defn\nclass W:\n    s = c.start_workflow"

    assert _alias_sites(ast.parse(plain)) == []
    assert _alias_sites(ast.parse(in_workflow)) == []


_EXCLUSION_SRC = """
class Plain:
    async def f(self, c):
        await c.start_workflow(1)

@workflow.defn
class W:
    async def run(self, c):
        await c.start_workflow(2)

@workflow.defn(name="x")
class Named:
    class Inner:
        async def g(self, c):
            await c.create_schedule(3)

@other.defn
class NotWorkflow:
    async def h(self, c):
        await c.update_schedule(4)

@dataclass
class Data:
    async def i(self, c):
        await c.start_workflow(5)

async def top(c):
    await c.start_workflow(6)

def outer():
    @workflow.defn
    class Local:
        async def run(self, c):
            await c.start_workflow(7)

c.start_workflow(8)
"""


def test_workflow_defn_exclusion_only_covers_workflow_class_bodies() -> None:
    sites = _start_sites(ast.parse(_EXCLUSION_SRC))

    def marker(call: ast.Call) -> int:
        arg = call.args[0]
        assert isinstance(arg, ast.Constant) and isinstance(arg.value, int)
        return arg.value

    kept = sorted(marker(c) for c, _ in sites)
    # 1 plain class, 4 foreign decorator, 5 dataclass, 6 function, 8 module level are kept;
    # 2, 3 (nested in a named workflow class) and 7 (workflow class inside a function) are not.
    assert kept == [1, 4, 5, 6, 8]
    module_level = [fns for c, fns in sites if marker(c) == 8]
    assert module_level == [[]]


# ------------------------------------------------- T112: the dynamic scan fan-out


def _scan_fanout_calls(tree: ast.AST) -> list[ast.Call]:
    return [
        c
        for c in ast.walk(tree)
        if isinstance(c, ast.Call)
        and _callee_name(c) == "run_or_degrade"
        and c.args
        and isinstance(c.args[0], ast.Subscript)
        and isinstance(c.args[0].value, ast.Name)
        and c.args[0].value.id == "SCAN_ACTIVITIES"
    ]


def test_dynamic_scan_fanout_routes_by_class() -> None:
    from sdlc import pools
    from sdlc.workflows.scanning import SCAN_ACTIVITIES

    light = set(pools.LIGHT_ACTIVITIES)
    assert light, "LIGHT_ACTIVITIES is empty or missing: the fan-out cannot route to it"
    path = SRC / "workflows" / "scanning.py"
    text = path.read_text(encoding="utf-8")
    calls = _scan_fanout_calls(ast.parse(text))
    assert calls, "the dynamic scan fan-out (run_or_degrade over SCAN_ACTIVITIES) is not found"

    offenders = []
    for c in calls:
        routed_as = _router_activity(c)
        if routed_as is None or ast.dump(routed_as) != ast.dump(c.args[0]):
            offenders.append(
                f"{path.name}:{c.lineno}: run_or_degrade options are not pools.{ROUTER}(...) "
                "naming the scan activity it schedules"
            )
    assert not offenders, "dynamic scan fan-out dodges its class:\n" + "\n".join(offenders)

    names = {act.__temporal_activity_definition.name for act in SCAN_ACTIVITIES.values()}
    assert names <= light, f"scan activities not on kroker-light: {sorted(names - light)}"
