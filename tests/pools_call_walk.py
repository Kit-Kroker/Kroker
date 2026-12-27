"""The walk's engine: what a site is, how forwarders are found and calls resolved, and the rules
a site must keep (024 T024; 027 T220; R3/R4 layer 1). The rows that run it over the tree are
``tests/test_pools_call_sites.py``, whose module docstring this engine answers to.

A *site* is a direct ``workflow.execute_activity`` / ``workflow.start_activity`` call, or a call
to a **forwarding function**: any function or method one of whose positional parameters is passed
on, as the activity, to a scheduler or to another forwarding function at a *hop* of that function.
Forwarders are found across the whole tree at once, by fixpoint, and keyed by the module they are
defined in and their ORIGINAL name. A call is resolved, in order: the module's own definition of
that name; a variable the module binds a forwarder to (``go = run_or_degrade``); its imports, by
the name they import whatever they are called locally (``run_or_degrade as rod``; ``from X import
*`` brings X's public functions under their own names); a module reached by name
(``fanout.run_or_degrade``: a plain import, an aliased one, ``from . import``); and a method of
one of the module's classes (``self._one``).

A forwarder must pass its callers' options on. The parameters a forwarder's hops hand on as
options — splatted into a scheduler call, or given to another forwarder in a slot that one
splats — are its *option parameters* (the activity parameter is never one). A router a caller
hands a forwarder must land in one, and a hop that carries neither a router of its own nor every
option parameter is an offender.

A forwarder is only ever called — or bound to a plain variable, which the walk follows — and a
router call only ever sits at a site: either one handed to anything else is an offender (rule 7).
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

Fn = ast.FunctionDef | ast.AsyncFunctionDef
Key = tuple[str, str]
"""(module key as the trees spell it, the function's ORIGINAL name)."""

Trees = dict[str, ast.Module]

SRC = Path(__file__).resolve().parent.parent / "src" / "sdlc"

SCHEDULERS = {"execute_activity", "start_activity"}

ROUTER = "on_class"

GETATTR_FAMILY = {"getattr", "setattr", "hasattr", "delattr"}

WORKFLOW_PACKAGE = "temporalio"

WORKFLOW_MODULE = "temporalio.workflow"
"""Where the sandbox lets workflow code reach ``workflow``: ``from temporalio import workflow``
(``import temporalio.workflow as workflow`` binds the same name)."""


# ------------------------------------------------------------------ what a node is


def _is_workflow_attr(node: ast.AST, names: set[str]) -> bool:
    """``workflow.<name>``, or ``<anything>.workflow.<name>``: the module reached through its
    package too (``temporalio.workflow.execute_activity``, ``tw.workflow.execute_activity``)."""
    if not (isinstance(node, ast.Attribute) and node.attr in names):
        return False
    base = node.value
    if isinstance(base, ast.Name) and base.id == "workflow":
        return True
    return isinstance(base, ast.Attribute) and base.attr == "workflow"


def _is_router_call(node: ast.AST) -> bool:
    """``pools.on_class(...)``: the receiver is the module, by its name."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == ROUTER
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "pools"
    )


def _routers_at(call: ast.Call) -> list[ast.Call]:
    """The router calls among a call's own arguments (not nested deeper)."""
    return [
        v
        for v in [*call.args, *(k.value for k in call.keywords)]
        if isinstance(v, ast.Call) and _is_router_call(v)
    ]


def _router_activity(call: ast.Call) -> ast.expr | None:
    """The activity ``call``'s ``pools.on_class`` helper names, or ``None`` if there is none."""
    routers = _routers_at(call)
    if not routers:
        return None
    router = routers[0]
    if len(router.args) >= 2:
        return router.args[1]
    for kw in router.keywords:
        if kw.arg == "activity":
            return kw.value
    return None


def _hand_written(call: ast.Call) -> bool:
    return any(k.arg == "task_queue" for k in call.keywords)


def _callee_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def _functions(tree: ast.AST) -> list[Fn]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]


def _dotted(node: ast.AST) -> str | None:
    """The dotted name a chain of attributes spells, or ``None`` when it does not start at a
    name (``self._one`` spells ``self``; ``f().x`` spells nothing)."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return f"{head}.{node.attr}" if head else None
    return None


def _names_in(node: ast.AST) -> set[str]:
    """Every name an expression reads."""
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def _enclosing_functions(tree: ast.AST) -> dict[ast.AST, Fn | None]:
    """Every node -> the function whose body holds it (``None`` at a module's top level). A
    lambda is transparent: it has no ``def``, and what it reads is its holder's."""

    def visit(node: ast.AST, holder: Fn | None) -> None:
        enclosing[node] = holder
        inner: Fn | None = node if isinstance(node, Fn) else holder
        for child in ast.iter_child_nodes(node):
            visit(child, inner)

    enclosing: dict[ast.AST, Fn | None] = {}
    visit(tree, None)
    return enclosing


def _calls_in(fn: Fn, enclosing: dict[ast.AST, Fn | None]) -> list[ast.Call]:
    """The calls made in ``fn``'s own scope (a nested ``def`` is a scope of its own)."""
    return [n for n in ast.walk(fn) if isinstance(n, ast.Call) and enclosing.get(n) is fn]


def _parameters(fn: Fn) -> list[str]:
    return [arg.arg for arg in fn.args.posonlyargs + fn.args.args]


def _parameter_index(fn: Fn, name: str) -> int:
    """Where ``name`` sits among ``fn``'s positional parameters, not counting ``self``/``cls`` —
    the index a caller gives that argument at, as ``_forwarders`` records it."""
    params = _parameters(fn)
    shift = 1 if params[:1] in (["self"], ["cls"]) else 0
    return params.index(name) - shift


def _activity_index(fn: Fn, arg: ast.expr) -> int | None:
    """The caller-side index of ``arg`` when it is ``fn``'s own positional parameter, else
    ``None``."""
    if isinstance(arg, ast.Name) and arg.id in _parameters(fn):
        index = _parameter_index(fn, arg.id)
        return index if index >= 0 else None
    return None


_NO_PARAMS = ast.FunctionDef(
    "_none", ast.arguments(posonlyargs=[], args=[], kwonlyargs=[], vararg=None, kwarg=None)
)
"""A stand-in with no parameters, for a site that sits at a module's top level."""


# ------------------------------------------------------------------ what a name means


def _module_key(trees: Trees, target: str) -> str | None:
    """``target`` (slashes for dots) as ``trees`` spells its module, or ``None`` when the walk
    does not hold it. A package is its ``__init__.py``; an absolute name is sought under
    ``src/`` too."""
    for prefix in ("", "src/"):
        for key in (target, target + ".py", target + "/__init__.py"):
            if prefix + key in trees:
                return prefix + key
    return None


def _import_target(node: ast.ImportFrom, rel: str) -> str:
    """The module an ``import`` statement names, as a path (relative ones resolved against
    ``rel``)."""
    base = PurePosixPath(rel).parent
    for _ in range(node.level - 1):
        base = base.parent
    head = (node.module or "").replace(".", "/")
    return str(base / head) if node.level else head


@dataclass
class _Context:
    """What the names of one module mean to the walk."""

    rel: str
    trees: Trees
    definitions: set[str]
    imports: dict[str, Key] = field(default_factory=dict)
    """local name -> (module, ORIGINAL name), for ``from X import name`` where the walk holds
    X — through a package's re-exports too."""
    from_modules: dict[str, str] = field(default_factory=dict)
    """local name -> module key, for ``from . import module``, ``from package import module``
    and ``import a.b as c``."""
    bound: dict[str, Key] = field(default_factory=dict)
    """local variable -> the forwarder bound to it (``go = run_or_degrade``)."""
    star: dict[str, Key] = field(default_factory=dict)
    """local name -> (module, name), for the public functions a ``from X import *`` brings."""

    def aliases(self) -> dict[str, str]:
        """Local name -> the original name: an activity imported under another name is still
        that activity."""
        return {local: original for local, (_, original) in self.imports.items()}

    def key_of(self, func: ast.expr) -> Key | None:
        """``(module, name)`` of the function a callee expression refers to; ``None`` when it is
        none of ours (a builtin, an object of another class, a module the walk does not hold)."""
        if isinstance(func, ast.Name):
            if func.id in self.definitions:
                return (self.rel, func.id)
            if func.id in self.bound:
                return self.bound[func.id]
            return self.imports.get(func.id) or self.star.get(func.id)
        if isinstance(func, ast.Attribute):
            head = _dotted(func.value)
            if head is not None:
                module = self.from_modules.get(head)
                if module is None:
                    module = _module_key(self.trees, head.replace(".", "/"))
                if module is not None:
                    return (module, func.attr)
            if func.attr in self.definitions:  # a method of one of this module's classes
                return (self.rel, func.attr)
        return None

    def callee_key(self, call: ast.Call) -> Key | None:
        return self.key_of(call.func)


def _contexts(trees: Trees) -> dict[str, _Context]:
    context = {
        rel: _Context(rel=rel, trees=trees, definitions={fn.name for fn in _functions(tree)})
        for rel, tree in trees.items()
    }
    for ctx in context.values():
        for node in ast.walk(ctx.trees[ctx.rel]):
            if isinstance(node, ast.ImportFrom):
                target = _import_target(node, ctx.rel)
                for alias in node.names:
                    local = alias.asname or alias.name
                    if node.module:
                        module = _module_key(ctx.trees, target)
                        if module is not None:
                            ctx.imports[local] = (module, alias.name)
                    submodule = _module_key(ctx.trees, f"{target}/{alias.name}")
                    if submodule is not None:
                        ctx.from_modules[local] = submodule
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    module = _module_key(ctx.trees, alias.name.replace(".", "/"))
                    if alias.asname and module is not None:
                        ctx.from_modules[alias.asname] = module
    # `from X import *` brings X's public functions under their own names — unless the module
    # imports a name explicitly, which wins whatever the order (`key_of` asks `imports` first)
    for ctx in context.values():
        for node in ast.walk(ctx.trees[ctx.rel]):
            if isinstance(node, ast.ImportFrom) and any(a.name == "*" for a in node.names):
                module = _module_key(ctx.trees, _import_target(node, ctx.rel))
                source = context.get(module) if module is not None else None
                if source is not None and module is not None:
                    origin = module  # the narrowed name, for the comprehension below
                    ctx.star.update(
                        (name, (origin, name))
                        for name in source.definitions
                        if not name.startswith("_")
                    )
    # a name a package re-exports (`from .fanout import run_or_degrade` in its __init__) is
    # followed to where it is defined
    changed = True
    while changed:
        changed = False
        for ctx in context.values():
            for local, (module, original) in list(ctx.imports.items()):
                source = context.get(module)
                forwarded = None if source is None else source.imports.get(original)
                if (
                    source is not None
                    and original not in source.definitions
                    and forwarded is not None
                    and ctx.imports[local] != forwarded
                ):
                    ctx.imports[local] = forwarded
                    changed = True
    # a forwarder bound to a plain variable (`go = run_or_degrade`), followed until nothing binds
    changed = True
    while changed:
        changed = False
        for ctx in context.values():
            for node in ast.walk(ctx.trees[ctx.rel]):
                if not (
                    isinstance(node, ast.Assign)
                    and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)
                    and isinstance(node.value, ast.Name | ast.Attribute)
                ):
                    continue
                key = ctx.key_of(node.value)
                if key is not None and ctx.bound.get(node.targets[0].id) != key:
                    ctx.bound[node.targets[0].id] = key
                    changed = True
    return context


# ------------------------------------------------------------------ forwarders


def _forwarders(trees: Trees, context: dict[str, _Context] | None = None) -> dict[Key, set[int]]:
    """(module, name) -> call-site argument indices that carry the activity: a whole-tree
    fixpoint. A function is a forwarder when one of its positional parameters is passed on, as
    the activity, to a scheduler or to a known forwarder; method calls do not count ``self``."""
    context = _contexts(trees) if context is None else context
    scopes = {rel: _enclosing_functions(tree) for rel, tree in trees.items()}
    found: dict[Key, set[int]] = {}
    changed = True
    while changed:
        changed = False
        for rel, tree in trees.items():
            ctx = context[rel]
            for fn in _functions(tree):
                for call in _calls_in(fn, scopes[rel]):
                    key = ctx.callee_key(call)
                    indices = (
                        {0}
                        if _is_workflow_attr(call.func, SCHEDULERS)
                        else found.get(key, set())
                        if key
                        else set()
                    )
                    for i in indices:
                        if i >= len(call.args) or isinstance(call.args[i], ast.Starred):
                            continue
                        index = _activity_index(fn, call.args[i])
                        if index is not None and index not in found.setdefault(
                            (rel, fn.name), set()
                        ):
                            found[(rel, fn.name)].add(index)
                            changed = True
    return found


def _function_of(trees: Trees) -> dict[Key, Fn]:
    """(module, name) -> the first function of that name in that module."""
    found: dict[Key, Fn] = {}
    for rel, tree in trees.items():
        for fn in _functions(tree):
            found.setdefault((rel, fn.name), fn)
    return found


@dataclass(frozen=True)
class _Signature:
    """A forwarder's parameters as its callers see them."""

    positional: tuple[str, ...]
    keyword: frozenset[str]
    varpos: str | None
    varkw: str | None

    @classmethod
    def of(cls, fn: Fn) -> _Signature:
        args = fn.args
        positional = [arg.arg for arg in args.posonlyargs + args.args]
        if positional[:1] in (["self"], ["cls"]):
            positional = positional[1:]
        return cls(
            positional=tuple(positional),
            keyword=frozenset(arg.arg for arg in args.kwonlyargs),
            varpos=args.vararg.arg if args.vararg else None,
            varkw=args.kwarg.arg if args.kwarg else None,
        )

    @property
    def names(self) -> frozenset[str]:
        return (
            frozenset(self.positional)
            | self.keyword
            | {n for n in (self.varpos, self.varkw) if n is not None}
        )

    def slot(self, index: int) -> str | None:
        """The parameter a caller's argument at ``index`` lands in (``None``: it has none)."""
        return self.positional[index] if index < len(self.positional) else self.varpos

    def keyword_slot(self, name: str) -> str | None:
        return name if name in self.names else self.varkw


@dataclass(frozen=True)
class _Hop:
    """A call in a forwarder's own scope that schedules, or hands on, its activity parameter."""

    call: ast.Call
    index: int
    forwarder: Key
    callee: Key | None
    """The forwarder the parameter is handed to; ``None`` for a scheduler call."""


def _hops(
    trees: Trees,
    context: dict[str, _Context],
    forwarders: dict[Key, set[int]],
    scopes: dict[str, dict[ast.AST, Fn | None]],
) -> dict[int, list[_Hop]]:
    """``id(call)`` -> the hop(s) that call is (a call may schedule two parameters)."""
    hops: dict[int, list[_Hop]] = {}
    for rel, tree in trees.items():
        ctx = context[rel]
        for fn in _functions(tree):
            key = (rel, fn.name)
            if key not in forwarders:
                continue
            for call in _calls_in(fn, scopes[rel]):
                scheduler = _is_workflow_attr(call.func, SCHEDULERS)
                callee = None if scheduler else ctx.callee_key(call)
                indices = {0} if scheduler else forwarders.get(callee, set()) if callee else set()
                for i in sorted(indices):
                    if i < len(call.args) and _activity_index(fn, call.args[i]) in forwarders[key]:
                        hops.setdefault(id(call), []).append(_Hop(call, i, key, callee))
    return hops


def _handed_as_options(
    hop: _Hop, signatures: dict[Key, _Signature], options: dict[Key, set[str]]
) -> set[str]:
    """The names ``hop``'s call hands on as options: those inside its ``**`` splats, and those
    it gives another forwarder in a slot that forwarder's hops splat."""
    handed: set[str] = set()
    for kw in hop.call.keywords:
        if kw.arg is None:
            handed |= _names_in(kw.value)
    callee = signatures.get(hop.callee) if hop.callee is not None else None
    if callee is not None:
        passed = options[hop.callee] if hop.callee in options else set()
        for j, arg in enumerate(hop.call.args):
            if j != hop.index and callee.slot(j) in passed:
                handed |= _names_in(arg)
        for kw in hop.call.keywords:
            if kw.arg is not None and kw.arg in passed:
                handed |= _names_in(kw.value)
    return handed


def _option_params(
    hops: dict[int, list[_Hop]],
    signatures: dict[Key, _Signature],
    activity: dict[Key, set[str]],
) -> dict[Key, set[str]]:
    """Forwarder -> the parameters its hops hand on as options, through the whole chain at
    once (``triage._one`` hands ``opts`` to ``run_or_degrade``, whose body splats it). The
    activity parameter is never one, though a hop may name it in a router of its own."""
    options: dict[Key, set[str]] = {key: set() for key in signatures}
    changed = True
    while changed:
        changed = False
        for hop_list in hops.values():
            for hop in hop_list:
                new = _handed_as_options(hop, signatures, options)
                new &= signatures[hop.forwarder].names - activity[hop.forwarder]
                if not new <= options[hop.forwarder]:
                    options[hop.forwarder] |= new
                    changed = True
    return options


def _hop_offenders(
    hop: _Hop, signatures: dict[Key, _Signature], options: dict[Key, set[str]], where: str
) -> list[str]:
    """Rules 2, 3 and 5 at a forwarder's hop: it routes its parameter on itself, or it hands
    the callers' options on — every option parameter of its forwarder."""
    found: list[str] = []
    if _hand_written(hop.call):
        found.append(f"{where}: rule 3: a hand-written task_queue= at a forwarder's hop")
    routers = _routers_at(hop.call)
    if routers:
        routed_as = _router_activity(hop.call)
        if (
            len(routers) != 1
            or routed_as is None
            or ast.dump(routed_as) != ast.dump(hop.call.args[hop.index])
        ):
            found.append(
                f"{where}: rule 2: a forwarder's hop routes its parameter as another activity"
            )
        return found
    dropped = options[hop.forwarder] - _handed_as_options(hop, signatures, options)
    if dropped:
        found.append(
            f"{where}: rule 5: a hop of `{hop.forwarder[1]}` does not pass its callers' options "
            f"on (dropped: {', '.join(sorted(dropped))})"
        )
    return found


def _landing_offenders(
    call: ast.Call,
    callee: Key,
    signatures: dict[Key, _Signature],
    options: dict[Key, set[str]],
    where: str,
) -> list[str]:
    """Rule 5 at a call to a forwarder: every router the caller hands it must land in a
    parameter the forwarder passes on as options."""
    signature = signatures[callee]
    passed = options[callee]
    landed: list[str | None] = []
    for i, arg in enumerate(call.args):
        if _is_router_call(arg):
            landed.append(signature.slot(i))
    for kw in call.keywords:
        if _is_router_call(kw.value):
            landed.append(signature.varkw if kw.arg is None else signature.keyword_slot(kw.arg))
    return [
        f"{where}: rule 5: `{callee[1]}` does not pass its callers' options on: a router is "
        f"handed to `{name or 'a parameter it does not take'}`, which none of its hops splats"
        for name in landed
        if name not in passed
    ]


# ------------------------------------------------------------------ the walk


def _resolve(arg: ast.expr, by_func: dict[str, str], aliases: dict[str, str]) -> str | None:
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return arg.value
    if isinstance(arg, ast.Name):
        return by_func.get(aliases.get(arg.id, arg.id))
    return None


def _site_indices(call: ast.Call, ctx: _Context, forwarders: dict[Key, set[int]]) -> set[int]:
    if _is_workflow_attr(call.func, SCHEDULERS):
        return {0}
    key = ctx.callee_key(call)
    return forwarders.get(key, set()) if key else set()


def _site_offenders(call: ast.Call, index: int, name: str) -> list[str]:
    """Rules 1 to 3 for one site naming the registered activity ``name`` at ``call.args[index]``."""
    found: list[str] = []
    scheduled = call.args[index]
    routers = _routers_at(call)
    if not routers:
        found.append(f"rule 1: {name!r} is not routed through pools.{ROUTER}")
    elif len(routers) > 1:
        found.append(f"rule 2: {name!r} is routed {len(routers)} times")
    else:
        routed_as = _router_activity(call)
        if routed_as is None or ast.dump(routed_as) != ast.dump(scheduled):
            found.append(f"rule 2: {name!r} is routed as another activity")
    if _hand_written(call):
        found.append(f"rule 3: {name!r} carries a hand-written task_queue=")
    return found


def _spells_workflow(node: ast.AST) -> bool:
    return (isinstance(node, ast.Name) and node.id == "workflow") or (
        isinstance(node, ast.Attribute) and node.attr == "workflow"
    )


def _rule_3(tree: ast.Module) -> Iterator[tuple[ast.AST, str]]:
    """``workflow`` only ever as the base of a scheduler call, and a scheduler only ever called:
    each shape here is one of the ways round that the walk refuses. (A model's field named
    ``workflow`` is a target, not a load.)"""
    call_targets = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    attribute_bases = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute):
            if _is_workflow_attr(n, SCHEDULERS) and id(n) not in call_targets:
                yield n, "rule 3: scheduler used other than as a call"
            elif _spells_workflow(n.value) and n.attr.startswith("__") and n.attr.endswith("__"):
                yield n, f"rule 3: workflow read by reflection (workflow.{n.attr})"
        if (
            isinstance(n, ast.Name)
            and n.id == "workflow"
            and isinstance(n.ctx, ast.Load)
            and id(n) not in attribute_bases
        ):
            yield n, "rule 3: workflow aliased or passed as a value"
        if isinstance(n, ast.ImportFrom):
            for alias in n.names:
                if alias.name in SCHEDULERS:
                    yield n, "rule 3: scheduler imported by bare name"
                if alias.name == "workflow" and alias.asname not in (None, "workflow"):
                    yield n, "rule 3: workflow imported under another name"
        if isinstance(n, ast.Import):
            for alias in n.names:
                bound = alias.asname or alias.name.split(".")[0]
                if alias.name in (WORKFLOW_PACKAGE, WORKFLOW_MODULE) and bound != "workflow":
                    yield (
                        n,
                        "rule 3: workflow's module imported under a plain import "
                        f"(`import {alias.name}`)",
                    )
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id in GETATTR_FAMILY
            and len(n.args) >= 2
            and isinstance(n.args[1], ast.Constant)
            and n.args[1].value in SCHEDULERS
        ):
            yield n, "rule 3: scheduler fetched with getattr"
        if (
            isinstance(n, ast.Call)
            and _callee_name(n) in {"import_module", "__import__"}
            and n.args
            and isinstance(n.args[0], ast.Constant)
            and n.args[0].value in (WORKFLOW_PACKAGE, WORKFLOW_MODULE)
        ):
            yield n, f"rule 3: workflow's module imported dynamically ({n.args[0].value!r})"
        if (
            isinstance(n, ast.Subscript)
            and isinstance(n.slice, ast.Constant)
            and n.slice.value == WORKFLOW_MODULE
        ):
            yield n, "rule 3: workflow's module read out of sys.modules by its name"


DYNAMIC_SITES: dict[str, str] = {
    "src/sdlc/workflows/scanning.py": "SCAN_ACTIVITIES[SCAN_SIGNALS[sid].activity]",
}
"""The one activity the tree chooses at run time (the scan fan-out), by module and by the exact
expression: the walk cannot read its name, so the site is bound here by that expression — it
must carry exactly one router naming the same expression and no ``task_queue=`` — and
`test_dynamic_scan_fanout_routes_by_class` binds what it can name (light-class, all of it)."""


def _walk_offenders(
    trees: Trees, by_func: dict[str, str], registered: set[str]
) -> tuple[list[str], int, int]:
    """Rules 1 to 7 over ``trees``, as (offenders ``<module>:<line>: …``, the sites the walk
    read by name, the hops and dynamic sites it counted).

    Every scheduler or forwarder call is a site. One that names a registered activity is read,
    and rules 1 to 3 apply to it. Any other is refused (rule 5) but for three shapes, each
    counted: a forwarder's hop (its own parameter scheduled or handed on); a dynamic site bound
    by its exact expression; and rule 3 holds at each of them too. A router a caller hands a
    forwarder must land in a parameter the forwarder passes on as options; and every router
    call, and every forwarder's name but a plain binding, must sit at a site (rule 7).
    """
    context = _contexts(trees)
    forwarders = _forwarders(trees, context)
    scopes = {rel: _enclosing_functions(tree) for rel, tree in trees.items()}
    definitions = _function_of(trees)
    signatures = {key: _Signature.of(fn) for key, fn in definitions.items() if key in forwarders}
    activity_params = {
        key: {p for p in _parameters(fn) if _parameter_index(fn, p) in forwarders[key]}
        for key, fn in definitions.items()
        if key in forwarders
    }
    hops = _hops(trees, context, forwarders, scopes)
    options = _option_params(hops, signatures, activity_params)
    found: list[str] = []
    sites = links = 0
    for rel, tree in trees.items():
        ctx = context[rel]
        aliases = ctx.aliases()
        found.extend(f"{rel}:{getattr(n, 'lineno', 0)}: {why}" for n, why in _rule_3(tree))
        routers_in_module = sum(
            1 for n in ast.walk(tree) if isinstance(n, ast.Call) and _is_router_call(n)
        )
        routers_at_sites = 0
        # Rule 7, the other half: a forwarder's name is only ever called, or bound to a plain
        # variable the walk follows (`go = run_or_degrade`, the one shape `_contexts` follows).
        callees = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
        followed = {
            id(n.value)
            for n in ast.walk(tree)
            if isinstance(n, ast.Assign)
            and len(n.targets) == 1
            and isinstance(n.targets[0], ast.Name)
            and isinstance(n.value, ast.Name | ast.Attribute)
        }
        for n in ast.walk(tree):
            if (
                isinstance(n, ast.Name | ast.Attribute)
                and isinstance(n.ctx, ast.Load)
                and id(n) not in callees
                and id(n) not in followed
                and ctx.key_of(n) in forwarders
            ):
                spelled = n.id if isinstance(n, ast.Name) else (_dotted(n) or n.attr)
                found.append(
                    f"{rel}:{n.lineno}: rule 7: `{spelled}` is a forwarder loaded as a value, "
                    "not called — handed to what the walk cannot vouch for"
                )
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call):
                continue
            where = f"{rel}:{call.lineno}"
            if _is_workflow_attr(call.func, {"execute_local_activity"}):
                nm = _resolve(call.args[0], by_func, aliases) if call.args else None
                if nm in registered:
                    found.append(f"{where}: rule 4: local activity {nm!r} has a class")
                continue
            callee = ctx.callee_key(call)
            if callee in forwarders and not _is_workflow_attr(call.func, SCHEDULERS):
                found.extend(_landing_offenders(call, callee, signatures, options, where))
            for i in sorted(_site_indices(call, ctx, forwarders)):
                routers_at_sites += len(_routers_at(call))
                if i >= len(call.args):
                    param = signatures[callee].slot(i) if callee in signatures else "activity"
                    if any(k.arg == param for k in call.keywords):
                        how = f"by keyword (`{param}=`)"
                    elif any(k.arg is None for k in call.keywords):
                        how = "in a `**` splat"
                    else:
                        how = "nowhere: not among the positional arguments"
                    found.append(
                        f"{where}: rule 5: the activity is passed {how} — not where the walk looks"
                    )
                    continue
                activity = call.args[i]
                name = _resolve(activity, by_func, aliases)
                if name is not None and name in registered:
                    sites += 1
                    found.extend(f"{where}: {why}" for why in _site_offenders(call, i, name))
                    continue
                # Rule 5: not read by name. The shapes the walk can vouch for, each counted — and
                # rule 3 holds at every one of them.
                hop = next((h for h in hops.get(id(call), []) if h.index == i), None)
                if hop is not None:
                    links += (
                        1  # a forwarder's hop: its body, or the link that hands the parameter on
                    )
                    found.extend(_hop_offenders(hop, signatures, options, where))
                    continue
                if _hand_written(call):
                    found.append(
                        f"{where}: rule 3: a hand-written task_queue= at a site the walk "
                        "cannot read"
                    )
                if rel in DYNAMIC_SITES and ast.unparse(activity) == DYNAMIC_SITES[rel]:
                    links += 1  # a dynamic site, bound by its own row
                    routers = _routers_at(call)
                    routed_as = _router_activity(call)
                    if (
                        len(routers) != 1
                        or routed_as is None
                        or ast.dump(routed_as) != ast.dump(activity)
                    ):
                        found.append(
                            f"{where}: rule 2: the dynamic site is not routed once, by name, on "
                            "the activity it schedules"
                        )
                    continue
                holder = scopes[rel].get(call)
                if isinstance(activity, ast.Starred):
                    shape = "a splat"
                elif isinstance(activity, ast.Name) and activity.id in _parameters(
                    holder or _NO_PARAMS
                ):
                    shape = "a parameter no caller gives as a forwarder"
                elif isinstance(activity, ast.Name):
                    shape = "a local alias or an unregistered name"
                else:
                    shape = "an expression"
                found.append(
                    f"{where}: rule 5: a site the walk cannot read ({shape}) is neither a known "
                    "activity nor a forwarder's own parameter"
                )

        # Rule 7: every router call in the module sits at a site the walk reached.
        if routers_in_module > routers_at_sites:
            found.append(
                f"{rel}: rule 7: {routers_in_module - routers_at_sites} router call(s) outside "
                "every site the walk read — a router handed to what the walk cannot vouch for"
            )

    return found, sites, links


def _passes_its_activity_on(fn: Fn, ctx: _Context, forwarders: dict[Key, set[int]]) -> str:
    """``"body"`` if a hop of ``fn`` reads its activity parameter in a scheduler call,
    ``"chain"`` if it hands the parameter to another forwarder, ``""`` if neither."""
    mine = forwarders.get((ctx.rel, fn.name), set())
    kind = ""
    for call in ast.walk(fn):
        if not isinstance(call, ast.Call):
            continue
        scheduler = _is_workflow_attr(call.func, SCHEDULERS)
        key = None if scheduler else ctx.callee_key(call)
        indices = {0} if scheduler else forwarders.get(key, set()) if key else set()
        for i in indices:
            if i < len(call.args) and _activity_index(fn, call.args[i]) in mine:
                if scheduler:
                    return "body"
                kind = "chain"
    return kind
