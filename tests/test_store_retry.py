"""027 T223 (stage BE-2): one store retry policy; every store call schedules through it. RED first.

Owner gate O1 (`.specify/specs/027-p7-console/be2-owner-gate.md`): a store-touching step is
retried with initial interval 1 s, backoff coefficient 2, maximum interval 10 s, and at least
30 s of cumulative backoff before its last attempt. `maximum_attempts` is derived from those
numbers, never hand-set. The intervals 1, 2, 4, 8, 10, 10 s give cumulative backoff 1, 3, 7,
15, 25, 35 s, so the derived count is 7.

The policy is `STORE_RETRY` in `sdlc.pools`, with `store_act(...)` as the one way to make a
store activity's config. Today's call sites build their own `RetryPolicy(maximum_attempts=3)`
(for example `stages/code/acts.py:27`, `stages/retro/step.py:42`), which gives up at 0, 1 and 3 s.
This file fails until T223 lands; its failure names what is missing.

The store-touching set is not hand-listed from memory. It is read from `docs/data-model/queues.md`
(the activity table, one row per registered name, each with its class and defining file). A name
joins the set when its row is in a class that holds store I/O and its definition uses a store
client (STORE_TOKENS), and each name records the store it touches. The reverse check fails if a
row with a store token is missing from the set, so a new store activity cannot skip the policy.

Leaf rule amendment: `sdlc.pools` stays a leaf. It may import only the standard library and
`temporalio.common` (for `RetryPolicy`). Its module docstring must say so.

Scope of the call-site scan: every `execute_activity` / `execute_local_activity` call under
`src/sdlc/`, not only `stages/*/step.py` and `workflows/*.py`. Some store calls are in other
places (`workflows/graph_nodes/postplan.py`, `stages/code/handoff.py`, `crew/`, `role_host.py`,
`benchmarks/workflow.py`), and a fixed file list would skip them.

Not covered here: `tests/platform/test_drill_resilience.py` row r01 (T223 flips it; that file is
not this one's).
"""

from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "sdlc"
POOLS = SRC / "pools.py"
QUEUES = REPO / "docs" / "data-model" / "queues.md"

try:
    from sdlc.pools import STORE_ACTIVITIES, STORE_RETRY, store_act
except ImportError as exc:  # the RED: T223 adds STORE_RETRY beside the queue classes (O1)
    raise ImportError(
        "sdlc.pools has no STORE_RETRY/STORE_ACTIVITIES/store_act: T223 adds the one store "
        "retry policy (O1) beside the queue classes"
    ) from exc

from temporalio.common import RetryPolicy  # noqa: E402

# --- O1's numbers, from be2-owner-gate.md; the attempt count is derived below, never typed in.

O1_INITIAL = timedelta(seconds=1)
O1_COEFFICIENT = 2.0
O1_MAX_INTERVAL = timedelta(seconds=10)
O1_BUDGET_S = 30.0


def backoff_intervals(
    initial_s: float, coefficient: float, cap_s: float, count: int
) -> list[float]:
    """The first `count` retry intervals, Temporal's formula: initial * coefficient ** k, capped."""
    return [min(initial_s * coefficient**k, cap_s) for k in range(count)]


def derived_maximum_attempts() -> int:
    """The fewest attempts whose retries before the last one cover O1's budget."""
    attempts = 1
    while (
        sum(
            backoff_intervals(
                O1_INITIAL.total_seconds(),
                O1_COEFFICIENT,
                O1_MAX_INTERVAL.total_seconds(),
                attempts - 1,
            )
        )
        < O1_BUDGET_S
    ):
        attempts += 1
    return attempts


# --- the store-touching set, read from docs/data-model/queues.md

STORE_CLASSES = frozenset({"kroker-light", "kroker-memory", "kroker-sandbox"})

# A definition whose body uses one of these is a store call. Each token names a store client
# the tree has today: the board, the assessment identity and dispositions, the memo caches, the
# calibration ledger, the artifact store, the benchmark record store, the budget store, the
# run-export writer, and the Hindsight memory client (retain, recall, reflect, watermarks).
# `capture_session` and `checkout` are not tokens: a harness session capture and a repo checkout
# are not store calls (see the ambiguity notes in the T223 report).
STORE_TOKENS = re.compile(
    r"\bBoardStore\b|\bBoardIdentityStore\b|\bBoardFindingDispositionStore\b|"
    r"\bartifact_store\(|\bLocalFileStore\b|\bCalibrationLedger\b|\bRecordStore\b|"
    r"\bcache\.(?:get|put)\(|\bdiscover_memo\.|\brisk_memo\.|\bmemo\.(?:load|store)\(|\bwrite_run_export\b|"
    r"\bdead_attempts?\b|\bcapture_watermark\b|\bmemory\.client\b"
)

# The set's authority is `sdlc.pools.STORE_ACTIVITIES` (the task: "every store-touching
# activity name in pools.py"). This map pins, per name, the store it touches and the
# queues.md row the classification was read from; the tests below assert the map and the
# pools set name exactly the same names, so neither can drift. Corrections of the task
# letter (qa-chaos attack pass, 2026-12-19): `read_dead_attempt_usage` reads a LOCAL run-dir
# file, not one of the four stores — excluded; the eleven `scan_*` rows reach the scan memo
# cache (`memo.load`/`memo.store` in assessment/activities.py) — included; FS_ACT's users
# (worktree/layout reads) and GIT_ACT (git commits) were never store rows.
STORE_CITATIONS: dict[str, str] = {
    # board store (queues.md rows at the lines given)
    "attach_task_evidence": "board: BoardStore write (queues.md:96)",
    "publish_artifact_version": "board + artifact store write (queues.md:145)",
    "set_task_authoritative": "board: BoardStore write (queues.md:176)",
    "sync_plan_tasks": "board: BoardStore write (queues.md:180)",
    "discover_lock": "board identity: BoardIdentityStore (queues.md:114)",
    "discover_memo_load": "board identity + memo (queues.md:115)",
    "discover_memo_store": "memo cache write (queues.md:116)",
    "risk_memo_load": "memo cache read (queues.md:157)",
    "risk_memo_store": "memo cache write (queues.md:158)",
    "load_dispositions": "board: BoardFindingDispositionStore read (queues.md:130)",
    # memo cache
    "cache_get": "memo cache read (queues.md:99)",
    "cache_put": "memo cache write (queues.md:100)",
    # the scan memo cache (the bodies say memo.load/memo.store, not "git blips")
    "scan_ci": "scan memo cache read/write: memo.load/memo.store (queues.md:164)",
    "scan_config_infra": "scan memo cache (queues.md:165)",
    "scan_coverage": "scan memo cache (queues.md:166)",
    "scan_entrypoints": "scan memo cache (queues.md:167)",
    "scan_frontend": "scan memo cache (queues.md:168)",
    "scan_packages": "scan memo cache (queues.md:169)",
    "scan_schema": "scan memo cache (queues.md:170)",
    "scan_security_static": "scan memo cache (queues.md:171)",
    "scan_sensitivity": "scan memo cache (queues.md:172)",
    "scan_testability": "scan memo cache (queues.md:173)",
    "scan_tests_inventory": "scan memo cache (queues.md:174)",
    # calibration ledger
    "calibration_verdict": "calibration ledger read: CalibrationLedger (queues.md:101)",
    # artifact store
    "load_diff": "artifact store read of a stored patch (queues.md:129)",
    "load_session": "artifact store read of a stored session (queues.md:132)",
    "apply_session_retention": "artifact store delete: artifact_store() (queues.md:93)",
    "export_run_artifacts": "run export write: write_run_export (queues.md:120)",
    "get_task_diff": "artifact store write of the patch: LocalFileStore (queues.md:122)",
    # benchmark record store and report writer
    "record_benchmark": "benchmark record store write (queues.md:150)",
    "summarize_cell": "benchmark record store read: RecordStore (queues.md:179)",
    "finalize_benchmark_report": "benchmark report write to the run root (queues.md:121)",
    # Hindsight memory (kroker-memory: every row of the class)
    "capture_watermark": "memory: Hindsight watermark (queues.md:102)",
    "promote_org_learnings": "memory: Hindsight retain to the org bank (queues.md:144)",
    "recall_snapshot": "memory: Hindsight recall (queues.md:149)",
    "reflect": "memory: Hindsight reflect (queues.md:152)",
    "retain": "memory: Hindsight retain (queues.md:156)",
}


@dataclass(frozen=True)
class QueueRow:
    name: str
    line: int
    klass: str
    defined_in: tuple[tuple[str, int], ...]


_ROW = re.compile(r"^\| `([a-z][a-z0-9_]*)` \| (.*?) \| (kroker-[a-z]+) \|")
_DEF = re.compile(r"`(src/[^`]+?):(\d+)`")


def queue_rows() -> dict[str, QueueRow]:
    rows: dict[str, QueueRow] = {}
    for number, text in enumerate(QUEUES.read_text(encoding="utf-8").splitlines(), start=1):
        match = _ROW.match(text)
        if match is None:
            continue
        name, cell, klass = match.groups()
        defined = tuple((path, int(line)) for path, line in _DEF.findall(cell))
        rows[name] = QueueRow(name, number, klass, defined)
    return rows


def _definition(row: QueueRow) -> ast.AST | None:
    """The function node at the first `Defined in` citation of a row, read by AST."""
    path, line = row.defined_in[0]
    source = (REPO / path).read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef) and node.lineno == line:
            return node
    return None


def _body_text(row: QueueRow) -> str:
    node = _definition(row)
    if node is None:
        return ""
    segment = ast.get_source_segment((REPO / row.defined_in[0][0]).read_text("utf-8"), node) or ""
    return segment.split("\n", 1)[1] if "\n" in segment else ""


# --- 1: the policy exists, and its numbers are O1's ---------------------------------------


def test_store_retry_is_a_retry_policy_with_o1s_backoff_numbers() -> None:
    assert isinstance(STORE_RETRY, RetryPolicy), type(STORE_RETRY)
    assert STORE_RETRY.initial_interval == O1_INITIAL, STORE_RETRY.initial_interval
    assert STORE_RETRY.backoff_coefficient == O1_COEFFICIENT, STORE_RETRY.backoff_coefficient
    assert STORE_RETRY.maximum_interval == O1_MAX_INTERVAL, STORE_RETRY.maximum_interval


# --- 2: the budget and the derived count are computed from the policy's fields -------------


def test_cumulative_backoff_before_the_last_attempt_is_at_least_thirty_seconds() -> None:
    policy = STORE_RETRY
    intervals = backoff_intervals(
        policy.initial_interval.total_seconds(),
        policy.backoff_coefficient,
        policy.maximum_interval.total_seconds(),
        policy.maximum_attempts - 1,
    )
    cumulative = sum(intervals)
    assert cumulative >= O1_BUDGET_S, (
        f"maximum_attempts={policy.maximum_attempts} gives {cumulative:.0f}s of backoff before "
        f"the last attempt; O1 needs at least {O1_BUDGET_S:.0f}s"
    )


def test_maximum_attempts_is_the_count_derived_from_o1_not_typed_in() -> None:
    derived = derived_maximum_attempts()
    assert derived == 7, "O1's derivation: intervals 1,2,4,8,10,10 give 35s at seven attempts"
    assert STORE_RETRY.maximum_attempts == derived, (
        f"STORE_RETRY.maximum_attempts={STORE_RETRY.maximum_attempts}; the derived count from "
        f"O1 is {derived} (fewest attempts whose retries before the last cover "
        f"{O1_BUDGET_S:.0f}s)"
    )
    assert derived - 1 >= 1
    fewer = backoff_intervals(1.0, O1_COEFFICIENT, 10.0, derived - 2)
    assert sum(fewer) < O1_BUDGET_S, "the derived count is not the fewest that meets the budget"


# --- 2b: store_act makes a fresh config and never mutates its input or the canonical policy


def test_store_act_returns_a_fresh_config_with_the_policy_and_touches_nothing() -> None:
    original = {
        "start_to_close_timeout": O1_INITIAL,
        "retry_policy": RetryPolicy(maximum_attempts=3),
    }
    original_policy = original["retry_policy"]
    made = store_act(original)
    assert made["retry_policy"].maximum_attempts == derived_maximum_attempts(), made
    assert made["start_to_close_timeout"] == O1_INITIAL, made
    # the input keeps its own policy, the canonical instance keeps its numbers, and every
    # call gets its own policy object: no caller can mutate another call's budget
    assert original["retry_policy"] is original_policy
    assert original["retry_policy"].maximum_attempts == 3
    assert STORE_RETRY.maximum_attempts == derived_maximum_attempts()
    assert store_act(original)["retry_policy"] is not made["retry_policy"]


# --- 3: the store-touching set is read from queues.md, row by row -------------------------


def test_the_pools_set_and_the_citations_name_the_same_names() -> None:
    assert set(STORE_ACTIVITIES) == set(STORE_CITATIONS), (
        "sdlc.pools.STORE_ACTIVITIES and this file's STORE_CITATIONS disagree: "
        f"pools only: {sorted(set(STORE_ACTIVITIES) - set(STORE_CITATIONS))}; "
        f"citations only: {sorted(set(STORE_CITATIONS) - set(STORE_ACTIVITIES))}"
    )


def test_every_named_store_activity_is_a_queues_row_of_a_store_class_and_cited_so() -> None:
    rows = queue_rows()
    assert len(rows) >= 100, f"queues.md yielded {len(rows)} rows; the parse has drifted"
    for name in STORE_ACTIVITIES:
        assert name in rows, f"{name} is not a row of docs/data-model/queues.md"
        row = rows[name]
        assert row.klass in STORE_CLASSES, f"{name} is {row.klass}, not a store-holding class"


# Store writes that must NOT take O1's budget, each with its reason.
NOT_RETRIED: dict[str, str] = {
    # 028 R4: the ledger append is a bare INSERT with no unique key. A retry after a lost
    # reply stores the batch twice and reaches the calibration trust floor early. Its one
    # attempt is pinned by tests/calibration/test_retro_calibration_samples.py.
    "record_calibration_samples": "not idempotent",
}


def test_every_store_row_is_in_the_set_so_no_store_activity_skips_the_policy() -> None:
    rows = queue_rows()
    missing: list[str] = []
    for name, row in sorted(rows.items()):
        if name in STORE_ACTIVITIES or name in NOT_RETRIED or row.klass not in STORE_CLASSES:
            continue
        if row.klass == "kroker-memory" or STORE_TOKENS.search(_body_text(row)):
            missing.append(f"{name} ({row.klass}, {row.defined_in[0][0]}:{row.defined_in[0][1]})")
    assert not missing, "store-touching rows missing from STORE_TOUCHING: " + "; ".join(missing)


# --- 4 and 5: every call site routes through STORE_RETRY, and binds its activity by symbol ---

_SCHEDULERS = frozenset({"execute_activity", "execute_local_activity"})
_ON_QUEUE = frozenset({"on_class"})

# A call schedules an activity when it is `workflow.execute_activity(...)` itself, or when one of
# its positional arguments is an activity function and another carries an activity config. The
# second form covers the helpers the tree uses (`run_or_degrade`, `_exec_activity`), which take
# the activity and pass its config through.


@dataclass
class Module:
    path: Path
    tree: ast.Module
    assigns: dict[str, ast.expr]
    imports: dict[str, tuple[str | None, int, str]]  # local -> (module, level, original name)
    defs: dict[str, ast.AST]


_modules_cache: dict[Path, Module] = {}


def _load(path: Path) -> Module:
    if path in _modules_cache:
        return _modules_cache[path]
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    assigns: dict[str, ast.expr] = {}
    imports: dict[str, tuple[str | None, int, str]] = {}
    defs: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            if isinstance(node.targets[0], ast.Name):
                assigns[node.targets[0].id] = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
            assigns[node.target.id] = node.value
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            defs[node.name] = node
    # Imports at any depth: several step modules import their activity configs inside a function.
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imports.setdefault(
                    alias.asname or alias.name, (node.module, node.level, alias.name)
                )
    module = Module(path, tree, assigns, imports, defs)
    _modules_cache[path] = module
    return module


def _resolve_file(origin: Path, module: str | None, level: int) -> Path | None:
    """The file a `from ... import` names, inside src/sdlc; None outside the tree."""
    if level:
        base = origin.parent
        for _ in range(level - 1):
            base = base.parent
        parts = module.split(".") if module else []
    else:
        if not module or module.split(".")[0] != "sdlc":
            return None
        base = SRC
        parts = module.split(".")[1:]
    target = base.joinpath(*parts)
    for candidate in (target.with_suffix(".py"), target / "__init__.py"):
        if candidate.is_file() and SRC in candidate.parents:
            return candidate
    return None


def _is_activity(node: ast.AST) -> bool:
    for decorator in getattr(node, "decorator_list", []):
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if _name_of(target) == "defn":
            return True
    return False


def _registered_name(module: Module, symbol: str) -> str:
    """The name Temporal schedules the activity by: a decorator's `name=`, else the function's."""
    node = module.defs.get(symbol)
    if node is None:
        return symbol
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call):
            for kw in decorator.keywords:
                if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                    return str(kw.value.value)
    return symbol


def _bind(module: Module, local: str) -> tuple[Module | None, str]:
    """(where the symbol is defined, its original name); the module is None when unresolved."""
    if local in module.imports:
        mod, level, original = module.imports[local]
        target = _resolve_file(module.path, mod, level)
        if target is not None:
            return _load(target), original
        return None, original
    return module, local


def _name_of(expr: ast.AST) -> str | None:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        return expr.attr
    return None


def _classify(module: Module, expr: ast.expr | None, depth: int = 0) -> tuple[bool, str]:
    """(routes through STORE_RETRY, why not) for a retry_policy value."""
    if expr is None or depth > 6:
        return False, "no retry policy given (the server default applies)"
    if _name_of(expr) == "STORE_RETRY":
        return True, ""
    if isinstance(expr, ast.Call) and _name_of(expr.func) == "store_act":
        return True, ""
    if isinstance(expr, ast.Call) and _name_of(expr.func) == "RetryPolicy":
        return False, "builds RetryPolicy(...) directly instead of STORE_RETRY"
    if isinstance(expr, ast.Name):
        if expr.id in module.assigns:
            return _classify(module, module.assigns[expr.id], depth + 1)
        if expr.id in module.imports:
            target, original = _bind(module, expr.id)
            if target is not None and original in target.assigns:
                return _classify(target, target.assigns[original], depth + 1)
    return False, f"retry policy {ast.unparse(expr)!r} is not STORE_RETRY"


def _config_verdict(module: Module, expr: ast.expr, depth: int = 0) -> tuple[bool, str] | None:
    """(routes through STORE_RETRY, why not) when `expr` is an activity config; None when it is
    not one (an argument that is data, not a config)."""
    if depth > 6:
        return None
    if isinstance(expr, ast.Call):
        if _name_of(expr.func) in _ON_QUEUE and expr.args:
            return _config_verdict(module, expr.args[0], depth + 1)
        if _name_of(expr.func) == "store_act":
            return True, ""
        if _name_of(expr.func) == "ActivityConfig":
            for kw in expr.keywords:
                if kw.arg == "retry_policy":
                    return _classify(module, kw.value)
            return False, "ActivityConfig without retry_policy"
        return None
    if isinstance(expr, ast.Dict):
        for key, value in zip(expr.keys, expr.values, strict=True):
            if isinstance(key, ast.Constant) and key.value == "retry_policy":
                return _classify(module, value)
        return None
    if isinstance(expr, ast.Name):
        if expr.id in module.assigns:
            return _config_verdict(module, module.assigns[expr.id], depth + 1)
        if expr.id in module.imports:
            target, original = _bind(module, expr.id)
            if target is not None and original in target.assigns:
                return _config_verdict(target, target.assigns[original], depth + 1)
    return None


def _schedule(module: Module, call: ast.Call) -> list[tuple[str, bool, str]]:
    """(registered name, routes through STORE_RETRY, why not) for each activity `call`
    schedules — a list because a dispatch table (`TABLE[sid.activity]`) schedules every
    symbol the table names."""
    if _name_of(call.func) in _SCHEDULERS and call.args:
        config: tuple[bool, str] | None = None
        for kw in call.keywords:
            if kw.arg == "retry_policy":
                config = _classify(module, kw.value)
            elif kw.arg is None and config is None:
                config = _config_verdict(module, kw.value)
        if config is None and len(call.args) > 1:
            config = _config_verdict(module, call.args[1])
        ok, why = config if config is not None else (False, "no retry policy given")
        symbols: list[tuple[Module | None, str]] = []
        head = call.args[0]
        if isinstance(head, ast.Subscript):
            # a dynamic dispatch over a module-level table of activity symbols
            base = head.value
            if isinstance(base, ast.Name) and base.id in module.assigns:
                table = module.assigns[base.id]
                if isinstance(table, ast.Dict):
                    symbols = [
                        _bind(module, v.id) if isinstance(v, ast.Name) else (None, "?")
                        for v in table.values
                    ]
        else:
            symbol = _name_of(head)
            if symbol is not None:
                symbols = [_bind(module, symbol)]
        out = []
        for target, original in symbols:
            name = _registered_name(target, original) if target else original
            out.append((name, ok, why))
        return out
    # helper form: an activity function among the positional arguments, its config among the rest
    for index, arg in enumerate(call.args):
        symbol = _name_of(arg)
        if symbol is None:
            # a dynamic dispatch over a module-level table of activity symbols binds every
            # symbol the table names, to this call's config
            if isinstance(arg, ast.Subscript):
                base = arg.value
                if isinstance(base, ast.Name) and base.id in module.assigns:
                    table = module.assigns[base.id]
                    if isinstance(table, ast.Dict):
                        others = [*call.args[:index], *call.args[index + 1 :]]
                        config: tuple[bool, str] | None = None
                        for other in others:
                            config = _config_verdict(module, other)
                            if config is not None:
                                break
                        for kw in call.keywords:
                            if config is not None:
                                break
                            config = _config_verdict(module, kw.value) if kw.arg is None else None
                        if config is None:
                            config = (False, "no retry policy given")
                        ok, why = config
                        out = []
                        for value in table.values:
                            t, original = (
                                _bind(module, value.id)
                                if isinstance(value, ast.Name)
                                else (None, "?")
                            )
                            out.append((_registered_name(t, original) if t else original, ok, why))
                        return out
            continue
        target, original = _bind(module, symbol)
        if target is None or original not in target.defs or not _is_activity(target.defs[original]):
            continue
        for other in [*call.args[:index], *call.args[index + 1 :]]:
            config = _config_verdict(module, other)
            if config is not None:
                ok, why = config
                return [(_registered_name(target, original), ok, why)]
        for kw in call.keywords:
            config = _config_verdict(module, kw.value) if kw.arg is None else None
            if config is not None:
                ok, why = config
                return [(_registered_name(target, original), ok, why)]
    return []


def _scheduled_calls() -> list[tuple[str, Path, int, bool, str]]:
    """(registered name, file, line, routes through STORE_RETRY, why not) for every scheduling
    call under src/sdlc (pools.py holds none)."""
    found: list[tuple[str, Path, int, bool, str]] = []
    for path in sorted(SRC.rglob("*.py")):
        if path == POOLS or "__pycache__" in path.parts:
            continue
        module = _load(path)
        for node in ast.walk(module.tree):
            if isinstance(node, ast.Call):
                for name, ok, why in _schedule(module, node):
                    found.append((name, path, node.lineno, ok, why))
    return found


def test_every_store_call_site_schedules_through_store_retry() -> None:
    rows_by_store = set(STORE_ACTIVITIES)
    violations = [
        f"{name}: {path.relative_to(REPO)}:{line} {why}"
        for name, path, line, ok, why in _scheduled_calls()
        if name in rows_by_store and not ok
    ]
    assert not violations, (
        "store-touching call sites that do not use STORE_RETRY:\n  " + "\n  ".join(violations)
    )


def test_every_store_activity_has_at_least_one_scheduling_call_site_the_scan_can_see() -> None:
    """A store name no call site reaches would pass the test above for free. Each name must be
    scheduled from somewhere the scan reads, or the scan itself is blind to it."""
    seen = {name for name, *_ in _scheduled_calls()}
    blind = sorted(name for name in STORE_ACTIVITIES if name not in seen)
    assert not blind, f"no scheduling call site found for: {blind}"


def test_the_scan_reads_the_call_sites_the_task_names_and_the_graph_nodes_too() -> None:
    files = {path.relative_to(REPO).as_posix() for _, path, *_ in _scheduled_calls()}
    for required in (
        "src/sdlc/stages/code/step.py",
        "src/sdlc/stages/retro/step.py",
        "src/sdlc/workflows/crew.py",
        "src/sdlc/workflows/graph_nodes/postplan.py",
    ):
        assert required in files, f"the scan did not see a scheduling call in {required}"


# --- the leaf rule, amended twice: pools imports the standard library and, lazily, temporalio ---


def test_pools_imports_only_the_standard_library_and_temporalio_common() -> None:
    # temporalio.api came with the poller check (027 T203), temporalio.workflow with routing by
    # class (027 T220: the helper reads the run's queue): both inside functions, never at the
    # module level, so the pure validators still import pools with no Temporal loaded.
    tree = ast.parse(POOLS.read_text(encoding="utf-8"))
    allowed = set(sys.stdlib_module_names) | {
        "temporalio.common",
        "temporalio.api",
        "temporalio.workflow",
    }

    def allowed_module(module: str) -> bool:
        return module in allowed or module.startswith("temporalio.api.")

    foreign: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            foreign += [a.name for a in node.names if not allowed_module(a.name)]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if not allowed_module(node.module) and node.module.split(".")[0] not in (
                sys.stdlib_module_names
            ):
                foreign.append(node.module)
    # pools is a leaf that PURE modules import (sdlc.core.models takes the queue-name
    # validators from here; tests/validators holds that sdlc.validators loads with no
    # temporalio in sys.modules): every temporalio import stays lazy, inside a function.
    top_level_temporalio = [
        n.module
        for n in tree.body
        if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("temporalio")
    ]
    assert not top_level_temporalio, (
        "pools.py must not import temporalio at module level; these break the pure "
        f"validators' import: {top_level_temporalio}"
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("temporalio"):
            assert node.col_offset > 0, (
                f"{node.module} must stay a lazy, in-function import (the leaf rule)"
            )
    assert not foreign, f"pools.py is a leaf; these imports break that: {sorted(set(foreign))}"


def test_pools_docstring_states_the_leaf_amendment() -> None:
    doc = ast.get_docstring(ast.parse(POOLS.read_text(encoding="utf-8"))) or ""
    assert "temporalio.common" in doc and "RetryPolicy" in doc and "lazily" in doc, (
        "pools.py's docstring must state the leaf rule as it stands: temporalio.common "
        "for STORE_RETRY, imported lazily"
    )


def test_importing_pools_loads_no_temporalio() -> None:
    """The invariant the pure validators depend on (tests/validators/test_pure.py)."""
    import subprocess
    import sys

    res = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, sdlc.pools; assert not any(m.startswith('temporalio') "
            "for m in sys.modules), 'temporalio leaked'",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert res.returncode == 0, f"stdout: {res.stdout}, stderr: {res.stderr}"


# --- the file itself stays under the ceiling ---------------------------------------------


def test_this_file_is_under_the_repository_line_ceiling() -> None:
    lines = Path(__file__).read_text(encoding="utf-8").count("\n")
    assert lines < 1000, lines
