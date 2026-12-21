"""Temporal activities for the qa stage (spec A §5)."""

from __future__ import annotations

import asyncio
import logging
import os
import pathlib
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from temporalio import activity

from ...artifacts.generated import GENERATED_DIRS
from ...change_scope import FindingKey, delta, normalize_line, normalize_path, rename_map
from ...harness.base import heartbeat_while
from ...measurement import CollectionState
from ...process import kill_process_tree
from ...toolchain.adapters import ToolchainKind, detect
from ...toolchain.lint_scope import ScopedLintReport, scoped_lint
from ...vcs.git import _git
from ...vcs.integration import materialize_base
from ...vcs.worktree import _clear_worktree_dir
from .models import (
    QAReport,
    ScopedSecurityReport,
    SecurityFinding,
    SecurityReport,
    SecuritySeverity,
)
from .venv_cache import (
    MARKER_NAME,
    build_env,
    dir_lock,
    fingerprint,
    gc_cache,
    is_workspace,
    marker_ok,
    shared_venv_dir,
    touch_marker,
)

_log = logging.getLogger(__name__)


@dataclass
class QAInput:
    worktree: str
    test_cmd: str = "pytest -q --maxfail=25"
    timeout_s: int = 600
    # 026 FR-010 (research R4): per-task lint inputs. lint_base is the
    # task's branch_point; None = no per-task lint (legacy call sites, the
    # qa fallback and crew paths). lint_key names the sibling base
    # worktree (<run>/base-<task_id>). lint_report_only globs fence
    # findings into reported-but-not-failing (T016's _lint_ok filters;
    # this report never does).
    lint_base: str | None = None
    lint_key: str = ""
    lint_report_only: list[str] = field(default_factory=list)


@dataclass
class LintInput:
    worktree: str
    lint_cmd: str = "ruff check ."
    timeout_s: int = 600


# Matches an explicit Windows `py -X.Y` launcher pin, e.g. the `py -3.11
# -m pytest` a contract writes when AGENTS.md mandates "Python 3.11".
_PY_LAUNCHER_VERSION_RE = re.compile(r"(?<![\w.-])py\s+-(\d+\.\d+)\b")


async def _bounded_shell(
    cmd: str, cwd: str, timeout_s: int, env: dict[str, str] | None = None
) -> tuple[int, str]:
    """Run a shell command bounded by timeout_s, combining stdout+stderr.
    On timeout: kill and return (-1, message). See run_test_suite's docstring
    for why an unbounded shell command is dangerous in an activity.

    env=None inherits the activity process's own environment (the prior,
    only behaviour); passing an override (e.g. a worktree-local venv's PATH
    from _ensure_python_env) does NOT merge with it automatically — callers
    must pass a full environment dict."""
    proc = await asyncio.create_subprocess_shell(
        cmd,
        cwd=cwd,
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        start_new_session=True,  # C6: whole tree killable as a group
    )
    try:
        out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except TimeoutError:
        await asyncio.shield(kill_process_tree(proc))
        return -1, f"command timed out after {timeout_s}s (cmd: {cmd!r})"
    except asyncio.CancelledError:
        await asyncio.shield(kill_process_tree(proc))
        raise
    return (proc.returncode or 0), out_b.decode(errors="replace")


async def _ensure_py_launcher_versions(cmd: str, cwd: str) -> str | None:
    """A contract's test/lint command may pin an exact interpreter via the
    Windows `py -X.Y` launcher, mirroring an AGENTS.md-mandated stack
    (e.g. "Python 3.11 is the mandated stack"). That pin is worthless if
    the version was never installed on this host: `py -X.Y` fails
    immediately with "No runtime installed that matches X.Y" *before* the
    command's own install step (e.g. `pip install -e .[dev]`) ever runs —
    so a fully correct implementation reads back as a QA failure with a
    launcher error, indistinguishable from a real test failure.

    Best-effort provision any missing version via `py install X.Y` so the
    command the contract actually wrote gets a chance to run. Windows-only
    (the `py` launcher doesn't exist elsewhere) and never raises — a
    provisioning failure just falls through to the command's own (equally
    informative) launcher error."""
    if not sys.platform.startswith("win"):
        return None
    versions = sorted(set(_PY_LAUNCHER_VERSION_RE.findall(cmd)))
    notes = []
    for version in versions:
        code, _ = await _bounded_shell(f"py -{version} --version", cwd, 15)
        if code == 0:
            continue
        install_code, out = await _bounded_shell(f"py install {version}", cwd, 300)
        notes.append(
            f"py -{version} was not installed on this host; "
            f"auto-provisioned via `py install {version}` "
            + ("succeeded" if install_code == 0 else f"failed: {out[-500:]}")
        )
    return "\n".join(notes) if notes else None


# Provisioned by _ensure_worktree_env inside the worktree (the legacy
# fallback; the default shared venv lives one level above the run —
# venv_cache.py); declared up here because _SCAN_SKIP_DIRS (evaluated at
# import) must exclude it.
_VENV_DIR_NAME = ".sdlc-venv"

# Ordered: the base file first, so a dev file's own `-r requirements.txt`
# is already satisfied and a pin in the dev file wins on conflict.
_REQUIREMENTS_FILES = (
    "requirements.txt",
    "requirements-dev.txt",
    "requirements/base.txt",
    "requirements/dev.txt",
)


async def _ensure_python_env(
    worktree: str, timeout_s: int, *, shared: bool = True
) -> tuple[dict[str, str] | None, str | None]:
    """ToolchainAdapter is intentionally PURE (ADR-15): it returns bare
    command strings like "pytest -q ..." / "ruff check .", never touching a
    subprocess. Those bare commands only mean anything if pytest/ruff are
    on PATH *and* the produced project's own dependencies are importable —
    neither is true of the activity worker's ambient environment, which has
    no relationship to whatever stack a given benchmark case's produced repo
    declares. Running the adapter's commands unmodified there reads back as
    a QA failure indistinguishable from a real bug in the generated code.

    By default provisions a SHARED venv, cache-keyed by the content hash of
    the worktree's dependency manifests (venv_cache.py), scoped to the
    RUN directory: tasks of one run declare the same dependencies, so the
    ~290 MB venv is provisioned once per unique set instead of once per
    task worktree — the cache, not the worktrees, is where repeated
    installs used to pile up (52 GB of near-identical venvs before this).
    The run scope is the security boundary, not just the layout: produced
    manifests are untrusted input, so a poisoned cache must never be
    reachable from another run, and the A-terminal teardown removes it
    with the run. The produced project is not installed into the shared
    venv at all (an editable install would leave one task's source on the
    venv's sys.path for the next); importability comes from PYTHONPATH,
    and the install shells run with an allowlisted environment
    (``_provision_env``). A workspace project, a worktree with no parent
    to scope under, or a lock that cannot be taken in time keeps the
    legacy per-worktree venv (``_ensure_worktree_env``, unchanged
    behaviour). ``shared=False`` opts out entirely — the per-grade oracle
    uses that: its venv dies with its temporary worktree and its per-case
    oracle requirements must not leak into a cache shared with the tasks.

    Install failures are tolerated, not fatal: a produced project with no
    packaging metadata (e.g. a flat single-module fixture) still gets a real
    pytest/ruff via the explicit fallback install. Only venv creation itself
    (i.e. "this host has no usable Python at all") is fatal, exactly like a
    missing toolchain adapter is non-fatal one level up."""
    fp = fingerprint(worktree) if shared else None
    venv_dir = shared_venv_dir(worktree, fp) if fp is not None else None
    if venv_dir is None or fp is None or is_workspace(worktree):
        return await _ensure_worktree_env(worktree, timeout_s)

    bin_dir = "Scripts" if sys.platform.startswith("win") else "bin"
    venv_bin = os.path.join(venv_dir, bin_dir)
    exe_suffix = ".exe" if sys.platform.startswith("win") else ""
    py_exe = os.path.join(venv_bin, f"python{exe_suffix}")
    env_allow = _provision_env(venv_dir)

    try:
        async with dir_lock(venv_dir + ".lock", timeout_s=float(timeout_s)):
            if not os.path.isdir(venv_dir):
                code, out = await _bounded_shell(
                    f'"{sys.executable}" -m venv "{venv_dir}"',
                    worktree,
                    timeout_s,
                    env_allow,
                )
                if code != 0:
                    return None, f"venv creation failed: {out[-1000:]}"
            if not marker_ok(venv_dir, fp):
                if await _install_shared_deps(venv_dir, worktree, py_exe, timeout_s, env_allow):
                    with open(os.path.join(venv_dir, MARKER_NAME), "w", encoding="utf-8") as f:
                        f.write(fp)
            touch_marker(venv_dir)
    except TimeoutError:
        # Contention beyond the timeout (a slow first install elsewhere):
        # degrade to the legacy private venv rather than fail the task.
        return await _ensure_worktree_env(worktree, timeout_s)

    if not os.path.isfile(py_exe):
        # The cache entry vanished between the lock release and now (a
        # janitor-style sweep won the race): do not hand back an env that
        # points at nothing.
        return await _ensure_worktree_env(worktree, timeout_s)
    gc_cache(os.path.dirname(venv_dir), venv_dir)
    env = build_env(venv_dir, worktree, os.environ)
    return env, None


# The install-time environment for the shared cache's shells (qa slice's
# twin of the oracle's _ORACLE_ENV_ALLOW discipline): the worker's secrets
# never reach install-time code, which produced manifests can run. The
# proxy/index names stay because pip/uv genuinely need them to reach the
# package index in this environment — dropping them would turn every
# install into a silently tolerated failure.
_PROVISION_ENV_ALLOW: tuple[str, ...] = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "TMPDIR",
    "TMP",
    "TEMP",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "COMSPEC",
    "PROGRAMFILES",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "PIP_INDEX_URL",
    "PIP_EXTRA_INDEX_URL",
    "PIP_TRUSTED_HOST",
    "UV_INDEX_URL",
    "UV_EXTRA_INDEX_URL",
    "UV_CACHE_DIR",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
)


def _provision_env(venv_dir: str) -> dict[str, str]:
    """The allowlisted environment install shells run with (see the tuple
    comment), plus the venv itself."""
    out = {k: os.environ[k] for k in _PROVISION_ENV_ALLOW if k in os.environ}
    bin_dir = "Scripts" if sys.platform.startswith("win") else "bin"
    out["VIRTUAL_ENV"] = venv_dir
    out["PATH"] = os.path.join(venv_dir, bin_dir) + os.pathsep + out.get("PATH", "")
    return out


async def _install_shared_deps(
    venv_dir: str,
    worktree: str,
    py_exe: str,
    timeout_s: int,
    env: dict[str, str],
) -> bool:
    """Populate a (fresh or partially provisioned) shared venv with the
    produced project's DECLARED dependencies — never the project itself
    (see _ensure_python_env). Returns True only when every install exited
    0; the caller writes the .provisioned marker on that alone, so a
    transient pip failure is retried on the next call (pip is idempotent
    and the partial venv is still usable for what did install)."""
    ok = True
    code, _ = await _bounded_shell(f'"{py_exe}" -m pip install -q uv', worktree, timeout_s, env)
    ok = ok and code == 0
    pyproject = os.path.join(worktree, "pyproject.toml")
    if os.path.isfile(pyproject):
        # uv reads a pyproject as a requirements source (project deps,
        # no project install); the dev extra first, like the legacy
        # `.[dev]` install, and a retry without it when the extra does
        # not exist.
        code, _ = await _bounded_shell(
            f'"{py_exe}" -m uv pip install -q -r "{pyproject}" --extra dev',
            worktree,
            timeout_s,
            env,
        )
        if code != 0:
            code, _ = await _bounded_shell(
                f'"{py_exe}" -m uv pip install -q -r "{pyproject}"',
                worktree,
                timeout_s,
                env,
            )
        ok = ok and code == 0
    for req in _REQUIREMENTS_FILES:
        if os.path.isfile(os.path.join(worktree, req)):
            code, _ = await _bounded_shell(
                f'"{py_exe}" -m pip install -q -r "{req}"', worktree, timeout_s, env
            )
            ok = ok and code == 0
    code, _ = await _bounded_shell(
        f'"{py_exe}" -m pip install -q pytest pytest-cov ruff', worktree, timeout_s, env
    )
    return ok and code == 0


async def _ensure_worktree_env(
    worktree: str, timeout_s: int
) -> tuple[dict[str, str] | None, str | None]:
    """The legacy per-worktree venv (``<worktree>/.sdlc-venv``), reused
    across calls (idempotent — created once, installed into on every call
    so a later merge's new dependencies are picked up). Kept as the
    fallback for every shape the shared cache cannot serve; see
    _ensure_python_env."""
    venv_dir = os.path.join(worktree, _VENV_DIR_NAME)
    bin_dir = "Scripts" if sys.platform.startswith("win") else "bin"
    venv_bin = os.path.join(venv_dir, bin_dir)
    exe_suffix = ".exe" if sys.platform.startswith("win") else ""
    py_exe = os.path.join(venv_bin, f"python{exe_suffix}")

    if not os.path.isdir(venv_dir):
        code, out = await _bounded_shell(
            f'"{sys.executable}" -m venv "{venv_dir}"', worktree, timeout_s
        )
        if code != 0:
            return None, f"venv creation failed: {out[-1000:]}"

    # Best-effort: install the produced project's own declared deps first
    # (so pydantic etc. resolve), then unconditionally guarantee the tools
    # the adapter's commands need — belt-and-suspenders for a project whose
    # [dev] extra forgot pytest/ruff, or has no packaging metadata at all.
    # A uv workspace ([tool.uv.workspace], uv.lock) is opaque to pip — the
    # members resolve as path deps pip cannot install, the -e install dies,
    # and the failure is tolerated, leaving this venv without the project's
    # deps; the merge-gate suite then fails at collection and reads as
    # introduced failures. uv understands workspaces and is a small wheel,
    # so when the project carries a uv.lock the install goes through uv.
    await _bounded_shell(f'"{py_exe}" -m pip install -q uv', worktree, timeout_s)
    if os.path.isfile(os.path.join(worktree, "uv.lock")):
        await _bounded_shell(
            f'"{py_exe}" -m uv pip install -q --python "{py_exe}" -e ".[dev]"',
            worktree,
            timeout_s,
        )
    else:
        await _bounded_shell(f'"{py_exe}" -m pip install -q -e ".[dev]"', worktree, timeout_s)
        await _bounded_shell(f'"{py_exe}" -m pip install -q -e "{worktree}"', worktree, timeout_s)
    # Both `-e` installs above hard-error on a project carrying no
    # pyproject.toml/setup.py ("does not appear to be a Python project") —
    # yet `requirements.txt` is itself one of PythonToolchain's markers, so
    # such a project IS routed here and would otherwise get a venv holding
    # pytest and none of its own dependencies. Every task then failed on
    # ModuleNotFoundError regardless of code quality
    # (bench-todo-api-greenfield-1785444047: 12/12 code attempts; the same
    # tree passed 41/41 once requirements.txt was installed).
    for req in _REQUIREMENTS_FILES:
        if os.path.isfile(os.path.join(worktree, req)):
            await _bounded_shell(f'"{py_exe}" -m pip install -q -r "{req}"', worktree, timeout_s)
    await _bounded_shell(
        f'"{py_exe}" -m pip install -q pytest pytest-cov ruff', worktree, timeout_s
    )

    env = dict(os.environ)
    env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
    env["VIRTUAL_ENV"] = venv_dir
    env.pop("PYTHONHOME", None)
    return env, None


def _safe_heartbeat(*args: Any) -> None:
    """activity.heartbeat() outside a real Temporal activity execution (a plain
    unit-test call) raises — swallow that so a liveness signal never breaks the
    activity. Mirrors stages/deploy/activities.py's helper."""
    try:
        activity.heartbeat(*args)
    except Exception:  # noqa: BLE001 -- not in an activity context
        pass


@activity.defn
async def run_test_suite(inp: QAInput) -> QAReport:
    """Bounded by timeout_s (default 10 min): a contract-specified command
    can accidentally chain in a long-running process (e.g. `npm run dev`,
    which never exits) instead of a one-shot test run. Without a bound
    here, that hang is only caught by the activity's heartbeat_timeout
    (O2's 30 s since T224; the body beats through heartbeat_while, so the
    bound measures a dead worker, not a long suite) and, once retries are
    exhausted, fails as an uncaught activity error that crashes the whole
    workflow rather than being handled as a normal (fixable) task failure.

    Runs against a provisioned per-worktree venv (`_ensure_python_env`),
    exactly like run_integration_checks -- this is the per-TASK QA gate, so
    running the bare test_cmd against the activity worker's ambient
    environment (which has no relationship to the produced project's own
    dependencies) would fail every task on ModuleNotFoundError regardless
    of code quality, indistinguishable from a real bug (see
    bench-cat-cafe-monitoring-1785186777: 45/45 code-stage attempts failed
    this way while the same worktrees passed cleanly once re-run against a
    real venv)."""
    # O2 (T224): beat across the whole body — venv provisioning, the suite itself and
    # the scoped lint — so LONG_ACT's 30 s heartbeat bound measures a dead worker.
    async with heartbeat_while(_safe_heartbeat):
        provisioning = await _ensure_py_launcher_versions(inp.test_cmd, inp.worktree)
        if provisioning:
            _log.info("run_test_suite: %s", provisioning)
        env = None
        adapter = detect(inp.worktree)
        if adapter is not None and adapter.kind is ToolchainKind.PYTHON:
            env, setup_error = await _ensure_python_env(inp.worktree, inp.timeout_s)
            if setup_error:
                issues = [setup_error]
                if provisioning:
                    issues.insert(0, provisioning)
                return QAReport(tests_passed=False, failing_tests=[], issues=issues)
        proc = await asyncio.create_subprocess_shell(
            inp.test_cmd,
            cwd=inp.worktree,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            start_new_session=True,  # C6: whole tree killable as a group
        )
        try:
            out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=inp.timeout_s)
        except TimeoutError:
            await asyncio.shield(kill_process_tree(proc))
            return QAReport(
                tests_passed=False,
                failing_tests=[],
                issues=[
                    f"test command timed out after {inp.timeout_s}s "
                    f"(cmd: {inp.test_cmd!r}) — likely hung on a "
                    "long-running process (e.g. a dev server) rather "
                    "than exiting after a one-shot test run"
                ],
            )
        except asyncio.CancelledError:
            await asyncio.shield(kill_process_tree(proc))
            raise
        out = out_b.decode(errors="replace")
        failing = [ln.split(" ")[0] for ln in out.splitlines() if ln.startswith("FAILED")]
        # pytest's dedicated exit code for "collected zero tests" (distinct from
        # 1 = tests ran and some failed). A task whose own scope doesn't add
        # tests yet (e.g. an early module task in a task-per-commit greenfield
        # build, before the dedicated test-writing tasks land) legitimately has
        # nothing to fail — scoring that identically to a real test failure
        # makes the task's QA gate unpassable no matter what the agent writes.
        # Gated on the exit code AND pytest's own "no tests ran" text so an
        # unrelated non-pytest command that happens to also exit 5 is never
        # mistaken for this case.
        if proc.returncode == 5 and "no tests ran" in out:
            report = QAReport(tests_passed=True, failing_tests=[], issues=[])
        else:
            issues = []
            if proc.returncode != 0:
                issues = [_diagnostic_slice(out)]
                if provisioning:
                    issues.insert(0, provisioning)
            report = QAReport(
                tests_passed=proc.returncode == 0,
                failing_tests=failing[:50],
                issues=issues,
                stopped_early=_stopped_early(out),
            )
        # 026 FR-010: the tests ran first and their verdict is ground truth;
        # the scoped lint rides beside it and never touches tests_passed.
        report.lint = await _task_scoped_lint(inp, env)
        return report


async def _task_scoped_lint(inp: QAInput, env: dict[str, str] | None) -> ScopedLintReport | None:
    """The merge gate's own scoped_lint, run per task against a sibling base
    worktree at lint_base (research R4): same binary (env from the same
    _ensure_python_env provisioning the tests just used), same command,
    same configuration resolution, so the task verdict and the merge gate
    can never disagree. None = not run (no lint_base, or no adapter).
    NOT_COLLECTED never fails a task — merge stays the fail-closed gate of
    record."""
    if not inp.lint_base:
        return None
    adapter = detect(inp.worktree)
    if adapter is None:
        return None
    dest = _lint_base_dest(inp)
    base = materialize_base(inp.worktree, inp.lint_base, dest)
    rng = f"{inp.lint_base}...HEAD"
    renames = [
        [parts[1], parts[2]]
        for parts in (
            ln.split("\t")
            for ln in _git(["diff", "-M", "--name-status", rng], inp.worktree).stdout.splitlines()
        )
        if len(parts) == 3 and parts[0].startswith("R")
    ]
    try:
        return await scoped_lint(
            adapter,
            inp.worktree,
            base.path,
            base.reason,
            inp.lint_base,
            renames,
            env,
            inp.timeout_s,
        )
    finally:
        # Disposable by contract (a sibling base, never the operator's
        # checkout); a failed removal leaves a stale dir the next
        # materialization resets or clears.
        if base.path:
            try:
                _clear_worktree_dir(inp.worktree, base.path)
            except OSError:
                _log.warning("lint base worktree not removed: %s", base.path, exc_info=True)


def _lint_base_dest(inp: QAInput) -> str:
    """Where the task's base worktree materializes: lint_key under the
    worktrees root, or — keyless callers — a `base-*` sibling of the task
    worktree (same parent, so ruff's config walk up the tree sees the same
    world). Never the task worktree itself: a key that collides falls back
    to the sibling form rather than resetting the head under test."""
    sibling = os.path.join(
        os.path.dirname(os.path.normpath(inp.worktree)),
        "base-" + os.path.basename(os.path.normpath(inp.worktree)),
    )
    if not inp.lint_key:
        return sibling
    from ...vcs.worktree import _worktrees_root

    keyed = os.path.join(_worktrees_root(), inp.lint_key)
    if os.path.normpath(keyed) == os.path.normpath(inp.worktree):
        return sibling
    return keyed


_FAILURES_BANNER = "= FAILURES ="
_WARNINGS_BANNER = "= warnings summary ="
_SUMMARY_BANNER = "= short test summary info ="
_STOP_MARKER = "stopping after"
_QA_OUTPUT_MAX = 2000


def _stopped_early(out: str) -> bool:
    """Whether the runner aborted before the end of the suite.

    pytest announces it: ``!!!! stopping after 1 failures !!!!`` for both -x
    and --maxfail. Anything after the stopping point never ran.
    """
    return _STOP_MARKER in out


def _diagnostic_slice(out: str, limit: int = _QA_OUTPUT_MAX) -> str:
    """The part of a test run that explains the failure, within `limit`.

    pytest orders its output FAILURES (tracebacks) -> warnings summary ->
    short test summary info, so keeping the TAIL keeps warnings and discards
    tracebacks. On this repository the warnings block alone exceeds the whole
    budget, which left every retry prompt carrying a failing test's name and
    no diagnostic at all -- and four consecutive tasks responded by guessing
    at the named file, each widening further than the last (P2 demonstration,
    2026-08-19).

    So: prefer the FAILURES section, and reserve room for the short summary
    because it names *every* failing test while the traceback shows only what
    fits. Within the failures section the tail is the useful end -- that is
    where the assertion and the exception live.

    Falls back to the plain tail when there is no FAILURES section, which is
    any non-pytest runner (FR-803 lets a contract name any test command) and
    also a collection error, where the traceback is already at the end.
    """
    start = out.find(_FAILURES_BANNER)
    if start == -1:
        return out[-limit:]
    rest = out[start:]

    summary_at = rest.find(_SUMMARY_BANNER)
    warnings_at = rest.find(_WARNINGS_BANNER)
    ends = [i for i in (warnings_at, summary_at) if i != -1]
    failures = rest[: min(ends)] if ends else rest

    # A third of the budget is plenty for the summary's one line per test, and
    # never lets it crowd out the tracebacks the way the warnings block did.
    summary = rest[summary_at:][: limit // 3] if summary_at != -1 else ""
    return failures[-max(limit - len(summary), 0) :] + summary


async def _run_lint(inp: LintInput) -> tuple[bool, str]:
    """Run a linter; return (clean, detail). P1 runs the repo's configured
    linter; non-zero exit = not clean. `detail` is the tail of stdout for
    the gate's CheckResult.detail. Bounded by timeout_s — see
    run_test_suite's docstring for why an unbounded shell command is
    dangerous here."""
    provisioning = await _ensure_py_launcher_versions(inp.lint_cmd, inp.worktree)
    if provisioning:
        _log.info("run_lint: %s", provisioning)
    proc = await asyncio.create_subprocess_shell(
        inp.lint_cmd,
        cwd=inp.worktree,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        start_new_session=True,  # C6: whole tree killable as a group
    )
    try:
        out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=inp.timeout_s)
    except TimeoutError:
        await asyncio.shield(kill_process_tree(proc))
        return False, (f"lint command timed out after {inp.timeout_s}s (cmd: {inp.lint_cmd!r})")
    except asyncio.CancelledError:
        await asyncio.shield(kill_process_tree(proc))
        raise
    out = out_b.decode(errors="replace")
    detail = out[-2000:]
    if provisioning and proc.returncode != 0:
        detail = f"{provisioning}\n{detail}"
    return proc.returncode == 0, detail


@activity.defn
async def run_lint(inp: LintInput) -> tuple[bool, str]:
    """O2 (T233): the body beats between its awaits (`heartbeat_while`), so the
    30 s heartbeat bound measures a dead worker, not a slow lint."""
    async with heartbeat_while(_safe_heartbeat):
        return await _run_lint(inp)


# Minimal deterministic security ruleset (FR-106 absolute floor). Each entry
# is (compiled_regex, severity, rule_name, human_detail). Intentionally small
# and offline; the seam for a real SAST is this function's return type.
_SECURITY_RULES: list[tuple[re.Pattern, SecuritySeverity, str, str]] = [
    (
        re.compile(r"(?i)(aws_secret_access_key|secret_key)\s*=\s*['\"][A-Za-z0-9/+]{20,}['\"]"),
        "critical",
        "hardcoded-secret",
        "hardcoded credential/secret literal",
    ),
    (re.compile(r"\beval\s*\("), "critical", "dangerous-eval", "use of eval() on untrusted input"),
    (
        re.compile(r"subprocess\.[a-z_]+\([^)]*shell\s*=\s*True"),
        "high",
        "shell-injection",
        "subprocess call with shell=True",
    ),
]

_SECURITY_SCAN_EXTENSIONS = (".py", ".js", ".ts", ".go", ".rb", ".java")

# Directories that hold dependency source rather than the work under review.
# `.sdlc-venv` is ours -- _ensure_python_env creates it INSIDE the worktree,
# so by merge time the scan would walk a whole site-packages tree. Stdlib and
# vendored packages are dense with `eval(` and `shell=True`, which made the
# ABSOLUTE security_no_critical check unpassable for any Python case once QA
# had run (bench-todo-api-greenfield-1785444047: 14 critical findings, all 14
# inside .sdlc-venv, none from produced code). The rest are the equivalent
# conventions a produced project brings on its own.
_SCAN_SKIP_DIRS = GENERATED_DIRS | frozenset(
    {
        ".git",
        _VENV_DIR_NAME,
        ".venv",
        "venv",
        "env",
        "node_modules",
        "site-packages",
        "vendor",
        "dist",
        "build",
        ".next",
    }
)


def _skipped(rel: str) -> bool:
    return any(part in _SCAN_SKIP_DIRS for part in rel.split("/")[:-1])


def scan_paths(root: str, paths: Sequence[str]) -> SecurityReport:
    """DS4: the per-point scan, pure over an explicit path list.

    Pure filesystem read -- no network, no git, no directory walk -- so it is
    reproducible across Temporal retries. One finding PER MATCH, carrying the
    normalized source line (the DS3 identity text): `pattern.search` recorded
    at most one finding per (rule, file), which let a second identical finding
    in a file hide behind the first. A listed file that cannot be read makes
    the whole point NOT_COLLECTED rather than being skipped silently (DS7).
    """
    findings: list[SecurityFinding] = []
    unreadable: list[str] = []
    for rel in sorted({normalize_path(p) for p in paths}):
        if not rel.endswith(_SECURITY_SCAN_EXTENSIONS) or _skipped(rel):
            continue
        try:
            text = pathlib.Path(root, rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            unreadable.append(rel)
            continue
        for pattern, severity, rule, detail in _SECURITY_RULES:
            for m in pattern.finditer(text):
                start = text.rfind("\n", 0, m.start()) + 1
                end = text.find("\n", m.start())
                line = text[start : len(text) if end == -1 else end]
                findings.append(
                    SecurityFinding(
                        severity=severity,
                        rule=rule,
                        detail=detail,
                        path=rel,
                        line=normalize_line(line),
                    )
                )
    if unreadable:
        return SecurityReport(
            critical=0,
            state=CollectionState.NOT_COLLECTED,
            reason=f"{len(unreadable)} tracked file(s) unreadable: {unreadable[:5]}",
        )
    critical = sum(1 for f in findings if f.severity == "critical")
    return SecurityReport(critical=critical, findings=findings, state=CollectionState.MEASURED)


@dataclass
class ScopedSecurityScanInput:
    worktree: str  # the integration head
    base_worktree: str | None  # prepare_base_worktree's path; None = not materialized
    renames: list[list[str]] = field(default_factory=list)
    base_reason: str = ""  # why base_worktree is None


def _tracked(worktree: str) -> list[str] | None:
    r = _git(["ls-files", "-z"], worktree)
    if r.returncode != 0:
        return None
    return [p for p in r.stdout.split("\0") if p]


def _security_key(f: SecurityFinding) -> FindingKey:
    return ("security", f.rule, f.path, f.line)


def _not_collected(reason: str) -> ScopedSecurityReport:
    return ScopedSecurityReport(state=CollectionState.NOT_COLLECTED, reason=reason)


def _scoped_security_scan(inp: ScopedSecurityScanInput) -> ScopedSecurityReport:
    """DS4: tracked content at both points, then the DS3 multiset delta.

    Git lives here and not in scan_paths: both trees are fixed commits (the
    detached base at base_sha, the integration head after its last merge), so a
    retry lists and reads the same bytes. Only the delta crosses the activity
    boundary, which keeps payloads bounded on a repository with thousands of
    pre-existing findings.
    """
    if inp.base_worktree is None:
        return _not_collected(f"base not materialized: {inp.base_reason or 'no reason given'}")
    points: dict[str, SecurityReport] = {}
    for label, wt in (("head", inp.worktree), ("base", inp.base_worktree)):
        paths = _tracked(wt)
        if paths is None:
            return _not_collected(f"git ls-files failed at the {label} point")
        rep = scan_paths(wt, paths)
        if rep.state is not CollectionState.MEASURED:
            return _not_collected(f"{label} point: {rep.reason}")
        points[label] = rep
    introduced, pre, res = delta(
        points["base"].findings, points["head"].findings, _security_key, rename_map(inp.renames)
    )
    return ScopedSecurityReport(
        state=CollectionState.MEASURED, introduced=introduced, preexisting=pre, resolved=res
    )


@activity.defn
async def scoped_security_scan(inp: ScopedSecurityScanInput) -> ScopedSecurityReport:
    """O2 (T233): the blocking body runs in a thread under `heartbeat_while`,
    so the 30 s heartbeat bound measures a dead worker, not a slow scan."""
    async with heartbeat_while(_safe_heartbeat):
        return await asyncio.to_thread(_scoped_security_scan, inp)


ACTIVITIES = [run_test_suite, run_lint, scoped_security_scan]
