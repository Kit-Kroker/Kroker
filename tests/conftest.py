"""Shared test fixtures."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

import pytest

# 026 T026 (research R7, the .env rider): shield the suite from an
# operator's repo-root .env BEFORE any test module's import chain can run
# src/sdlc/worker.py's import-time load_dotenv(). python-dotenv 1.2.2
# honors PYTHON_DOTENV_DISABLED inside load_dotenv, and find_dotenv walks
# up from worker.py to the repo root -- so a fleet-era .env
# (KROKER_HARNESS_QUEUE=default, KROKER_RUNS_BIND=...) otherwise reaches
# every in-process import AND every child spawned from os.environ (the
# flag rides along with the copy). dotenv_values() ignores the flag,
# which is how the one test that WANTS .env credentials reads them.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"

# Importing sdlc.worker (transitively, from many test modules) pulls in
# pydantic_ai agents that read ANTHROPIC_API_KEY / OPENAI_API_KEY at import
# time, and the shipped research role (provider: exa) builds an ExaSearch
# client that reads EXA_API_KEY at construction time. conftest is imported
# before any test module, so set placeholders here at module load so
# collection-time agent construction succeeds. The autouse _llm_api_keys
# fixture below still monkeypatches per-test for hygiene. 005 T005: a zai
# provider reads ZAI_API_KEY when a model string is resolved eagerly, so it
# gets the same placeholder treatment.
os.environ.setdefault("ANTHROPIC_API_KEY", "test-dummy")
os.environ.setdefault("OPENAI_API_KEY", "test-dummy")
os.environ.setdefault("EXA_API_KEY", "test-dummy")
os.environ.setdefault("ZAI_API_KEY", "test-dummy")
# E-75: start sites write graphs/<sha>.yaml; keep test runs out of the checkout.
# Hardened (bug root-store-write): bare setdefault let a pre-exported
# RELATIVE value through, re-creating the CWD-anchored litter the fix
# refuses -- pin an absolute store whatever the shell exported.
if not Path(os.environ.get("SDLC_GRAPH_STORE", "")).is_absolute():
    os.environ["SDLC_GRAPH_STORE"] = str(Path(tempfile.gettempdir()) / "sdlc-test-graphs")
# 016 D-12: the machine's real store binding, captured HERE at conftest
# import. pytest imports conftest before any test module and this file
# imports nothing from sdlc, so the read precedes any import-time
# load_dotenv() (src/sdlc/worker.py) that a test module's import chain could
# trigger. The opt-in tests (test_private_leak, test_benchmark_corpus)
# import REAL_PRIVATE_ROOT from here instead of reading os.environ at their
# own module import: a module-local capture raced dotenv -- on a machine
# binding the store in .env, a full-suite run saw the binding and ran a
# 60s+ repo scan inside the fast tier, while the file alone skipped it.
# Backlog: .workspace/tasks/2026-11-03-private-leak-dotenv-import-order.md
REAL_PRIVATE_ROOT = os.environ.get("SDLC_PRIVATE_CASES_ROOT")
# With importmode=prepend and no tests/__init__.py, pytest imports this file
# as top-level `conftest`, while the repo's helper-import convention
# (`from tests.conftest import X`) resolves the same file a second time as
# `tests.conftest` -- re-executing the capture above at first-consumer
# import, mid-suite, and reopening the dotenv race. Pin one module object
# under both names (no-op if pytest already used the `tests.conftest` name).
sys.modules.setdefault("tests.conftest", sys.modules[__name__])


def child_env(**overrides: str) -> dict[str, str]:
    """Env for a child process a test spawns: this process's os.environ
    (conftest's placeholders and PYTHON_DOTENV_DISABLED ride along, 026
    T026) plus overrides. Build every sdlc-CLI-spawning child env this
    way -- a from-scratch dict was the last door an operator's repo-root
    .env could walk through, because the CLI's own load_dotenv() walks up
    to the repo root (research R7)."""
    env = dict(os.environ)
    env.update(overrides)
    return env


def _pid_alive(pid: int) -> bool:
    """Cross-platform liveness check for a test to assert a process died.

    NOT os.kill(pid, 0) on Windows: signal.CTRL_C_EVENT == 0, so that call
    sends a console-control event (GenerateConsoleCtrlEvent) rather than
    checking existence, and only affects processes sharing the caller's
    console/process group -- neither a safe probe nor a reliable kill.
    """
    if sys.platform.startswith("win"):
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
        ).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # The signal probe succeeded, but on Linux that only proves the pid
    # still has a proc entry -- including a killed-but-unreaped zombie.
    # An environment whose PID 1 (or the nearest subreaper) never waits
    # on orphans -- a bare container, some CI sandboxes -- leaves zombies
    # in Z forever, and "did the kill work" would never go true there.
    # A zombie has exited; it has no execution state left to kill. Only
    # count pids that are still running. The state field is the one after
    # the last ')': comm may contain spaces and parens of its own.
    try:
        stat = open(f"/proc/{pid}/stat").read()
    except (FileNotFoundError, ProcessLookupError):
        # Either /proc does not exist (non-Linux POSIX: no stat to consult)
        # or the pid was reaped between the signal probe and this read --
        # opening a vanished /proc/<pid>/stat raises ESRCH
        # (ProcessLookupError), not ENOENT, on some kernels/CI sandboxes
        # (first seen on ubuntu-latest runners, 2026-10-01). A poll loop
        # catches the latter on its next tick via the same branch.
        # Conservative True either way.
        return True
    except PermissionError:
        # /proc mounted with hidepid (or equivalent) on Linux: the state
        # cannot be inspected, so the signal probe's word stands. A
        # killed-but-unreaped pid may read alive here -- but a live pid
        # never reads dead, so the kill assertions fail safe.
        return True
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def _wait_until_dead(pid: int, timeout_s: float = 10.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return
        time.sleep(0.1)
    raise AssertionError(f"pid {pid} still alive after {timeout_s}s")


def _wait_for_pidfile(path: str, timeout_s: float = 10.0) -> int:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if os.path.exists(path):
            content = open(path).read().strip()
            if content:
                return int(content)
        time.sleep(0.05)
    raise TimeoutError(f"grandchild never wrote {path}")


async def _wait_for_pidfile_async(path: str, timeout_s: float = 10.0) -> int:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if os.path.exists(path):
            content = open(path).read().strip()
            if content:
                return int(content)
        await asyncio.sleep(0.05)
    raise TimeoutError(f"grandchild never wrote {path}")


def run_git(args: list[str], cwd: str | Path) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    ).stdout


@pytest.fixture(autouse=True)
def _llm_api_keys(monkeypatch):
    """Importing ``sdlc.worker`` pulls in pydantic_ai agents that read
    ANTHROPIC_API_KEY / OPENAI_API_KEY at import time. Set placeholder
    values so deferred in-package imports inside tests never fail."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("EXA_API_KEY", "test-key")
    monkeypatch.setenv("ZAI_API_KEY", "test-key")
    monkeypatch.setenv("SDLC_MEMORY_ENABLED", "false")


@pytest.fixture(autouse=True)
def _no_private_cases_root(monkeypatch):
    """016 D-12: a kroker-dev with the private store bound must run the
    fast tier exactly as CI. Autouse-unset SDLC_PRIVATE_CASES_ROOT so no
    test sees the machine's store; the resolver tests set it explicitly."""
    monkeypatch.delenv("SDLC_PRIVATE_CASES_ROOT", raising=False)


@pytest.fixture(autouse=True)
def _reset_fake_model_resolutions():
    """004 T006: the fake agents record every (agent name, model id)
    resolver call into ``tests.fakes.fake_agents.MODEL_RESOLUTIONS``.
    Autouse-clear it so each test starts from an empty recording."""
    from tests.fakes.fake_agents import MODEL_RESOLUTIONS

    MODEL_RESOLUTIONS.clear()
    yield


@pytest.fixture
def git_repo(tmp_path, monkeypatch):
    """A fresh git repo with one commit on `main`, plus a writable
    worktrees root so the activities never touch /var."""
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git(["init", "-b", "main"], repo)
    run_git(["config", "user.email", "t@t.co"], repo)
    run_git(["config", "user.name", "sdlc-test"], repo)
    (repo / "README.md").write_text("seed\n")
    run_git(["add", "-A"], repo)
    run_git(["commit", "-m", "seed"], repo)
    monkeypatch.setenv("SDLC_WORKTREES_ROOT", str(tmp_path / "wt"))
    return str(repo)


# 7f5191d0 moved dev/devops to glm-5.3; round 019 moved test to glm-5.3
# too; the fixture mirrors the shipped defaults so the pipeline-mirror boot
# check (loader.py _validate_pipeline_mirror) passes on a structurally valid tree.
_HARNESS_AGENT_YAMLS = {
    "dev": b"kind: harness\nharness: opencode\nmodel: zai-coding-plan/glm-5.3\n",
    "test": b"kind: harness\nharness: opencode\nmodel: zai-coding-plan/glm-5.3\n",
    "devops": b"kind: harness\nharness: opencode\nmodel: zai-coding-plan/glm-5.3\n",
}
_PROPOSER_AGENT_YAML = b"kind: proposer\nmodel: anthropic:glm-5.2\n"

HARNESS_ROLE_NAMES = ("dev", "test", "devops")
PROPOSER_ROLE_NAMES = (
    "clarify",
    "architect",
    "planner",
    "qa",
    "reviewer",
    "analyst",
    "merge_verdict",
    "devops_planner",
)

_AGENT_PY = (
    "from pydantic_ai import Agent\n"
    "def build(model, instructions, model_settings, *, capabilities=()):\n"
    "    return Agent(model, name={name!r}, model_settings=model_settings,\n"
    "                 system_prompt=instructions, capabilities=list(capabilities))\n"
)

# Role -> agent name. Mirrors roles.py; NOT derived — 'qa' builds
# qa_analyst_agent, 'devops_planner' builds devops_agent.
_TEST_AGENT_NAMES = {
    "clarify": "clarify_agent",
    "architect": "architect_agent",
    "planner": "planner_agent",
    "qa": "qa_analyst_agent",
    "reviewer": "reviewer_agent",
    "analyst": "analyst_agent",
    "merge_verdict": "merge_verdict_agent",
    "devops_planner": "devops_agent",
}


def write_registry_dir(root, version=1):
    """Materialise a VALID agents/ tree. Tests perturb exactly one thing after
    calling this, so each assertion fails for the reason under test.

    Grows with the increment: Task 2 adds instructions.md, Task 3 adds
    agent.py. Keep it valid or every caller breaks at once.
    """
    root.mkdir(parents=True, exist_ok=True)
    (root / "registry.yaml").write_bytes(f"version: {version}\n".encode())
    for name in HARNESS_ROLE_NAMES:
        d = root / name
        d.mkdir(exist_ok=True)
        (d / "agent.yaml").write_bytes(_HARNESS_AGENT_YAMLS[name])
    for name in PROPOSER_ROLE_NAMES:
        d = root / name
        d.mkdir(exist_ok=True)
        (d / "agent.yaml").write_bytes(_PROPOSER_AGENT_YAML)
        (d / "instructions.md").write_bytes(b"do the thing")  # Task 2
        (d / "agent.py").write_bytes(
            _AGENT_PY.format(name=_TEST_AGENT_NAMES[name]).encode()
        )  # Task 3
    # Optional research role (2026-07-17-research-agent-grounded-briefs).
    # A VALID research tree: agent.yaml (kind=research, provider=fake),
    # instructions.md, agent.py, and one tool file. Tests perturb one thing.
    r = root / "research"
    r.mkdir(exist_ok=True)
    (r / "agent.yaml").write_bytes(b"kind: research\nmodel: anthropic:glm-5.2\nprovider: fake\n")
    (r / "instructions.md").write_bytes(b"research the question")
    (r / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, tool_paths, provider, "
        b"*, capabilities=()):\n"
        b"    return Agent(model, name='research_agent',\n"
        b"                 model_settings=model_settings,\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    (r / "tools").mkdir(exist_ok=True)
    (r / "tools" / "web_search.py").write_bytes(
        b"async def web_search(query: str, max_results: int = 5) -> list:\n    return []\n"
    )
    # Optional deep_review role (E-39): a plain proposer, non-dev family.
    dr = root / "deep_review"
    dr.mkdir(exist_ok=True)
    (dr / "agent.yaml").write_bytes(b"kind: proposer\nmodel: anthropic:glm-5.2\n")
    (dr / "instructions.md").write_bytes(b"deep review the transcript")
    (dr / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, *, capabilities=()):\n"
        b"    return Agent(model, name='deep_review_agent',\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    # Optional handoff extractor (FR-805): a plain proposer. No ADR-6
    # constraint applies to it -- it is extraction, not review.
    ho = root / "handoff"
    ho.mkdir(exist_ok=True)
    (ho / "agent.yaml").write_bytes(b"kind: proposer\nmodel: anthropic:glm-5.2\n")
    (ho / "instructions.md").write_bytes(b"extract the handoff")
    (ho / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, *, capabilities=()):\n"
        b"    return Agent(model, name='handoff_agent',\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    # Optional adversarial reviewer (spec part 2): a different MODEL ID from
    # dev/reviewer (both glm-5.2 here) so check_adversary_model passes.
    adv = root / "adversary"
    adv.mkdir(exist_ok=True)
    (adv / "agent.yaml").write_bytes(b"kind: proposer\nmodel: anthropic:claude-sonnet-4-6\n")
    (adv / "instructions.md").write_bytes(b"adversarially review the diff")
    (adv / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, *, capabilities=()):\n"
        b"    return Agent(model, name='adversary_agent',\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    # Optional discover proposer (E-48 DD7): a plain proposer.
    disc = root / "discover"
    disc.mkdir(exist_ok=True)
    (disc / "agent.yaml").write_bytes(b"kind: proposer\nmodel: anthropic:claude-sonnet-4-5\n")
    (disc / "instructions.md").write_bytes(b"judge candidate capabilities")
    (disc / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, *, capabilities=()):\n"
        b"    return Agent(model, name='discover_agent',\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    # Optional risk proposer (E-49 RD7): a plain proposer.
    rk = root / "risk"
    rk.mkdir(exist_ok=True)
    (rk / "agent.yaml").write_bytes(b"kind: proposer\nmodel: anthropic:claude-sonnet-4-5\n")
    (rk / "instructions.md").write_bytes(b"judge risk baseline")
    (rk / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, *, capabilities=()):\n"
        b"    return Agent(model, name='risk_agent',\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    # Optional constitution drafter (FR-112): a plain proposer.
    cst = root / "constitution"
    cst.mkdir(exist_ok=True)
    (cst / "agent.yaml").write_bytes(b"kind: proposer\nmodel: anthropic:glm-5.2\n")
    (cst / "instructions.md").write_bytes(b"draft the constitution")
    (cst / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, *, capabilities=()):\n"
        b"    return Agent(model, name='constitution_agent',\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    # Optional product (requirements) drafter (FR-113): a plain proposer.
    prd = root / "product"
    prd.mkdir(exist_ok=True)
    (prd / "agent.yaml").write_bytes(b"kind: proposer\nmodel: anthropic:glm-5.2\n")
    (prd / "instructions.md").write_bytes(b"draft the user stories")
    (prd / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, *, capabilities=()):\n"
        b"    return Agent(model, name='product_agent',\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    # Optional maintainer proposer (023a R8): the DAPER repair planner.
    mnt = root / "maintainer"
    mnt.mkdir(exist_ok=True)
    (mnt / "agent.yaml").write_bytes(b"kind: proposer\nmodel: anthropic:glm-5.2\n")
    (mnt / "instructions.md").write_bytes(b"propose the repair plan")
    (mnt / "agent.py").write_bytes(
        b"from pydantic_ai import Agent\n"
        b"def build(model, instructions, model_settings, *, capabilities=()):\n"
        b"    return Agent(model, name='maintainer_agent',\n"
        b"                 system_prompt=instructions, capabilities=list(capabilities))\n"
    )
    return root


@pytest.fixture
def repo_cases_root():
    """The real benchmarks/cases tree -- for veto + case.yaml load checks."""
    return Path(__file__).resolve().parents[1] / "benchmarks" / "cases"


@pytest.fixture
def repo_agents_dir():
    """The real resolved agents/ tree (registry or repo agents)."""
    from sdlc.agents.loader import _resolve_agents_dir

    return _resolve_agents_dir()


@pytest.fixture
def required_checks():
    """Build the full MERGE_REQUIRED_CHECKS list, every check passing.

    `required_checks()` -> nine passing checks.
    `required_checks(coverage=False)` -> the same nine with `coverage`
    failing at its manifest classification.

    Returns a fresh list on every call, so no test shares a list object or
    depends on another test not mutating one. Driven by the manifest rather
    than a hardcoded count, so these tests keep asserting mechanics if the
    manifest ever grows.
    """
    from sdlc.gate import MERGE_REQUIRED_CHECKS, CheckResult, build_check

    def _build(**passed: bool) -> list[CheckResult]:
        return [
            build_check(name, passed.get(name, True), klass)
            for name, klass in MERGE_REQUIRED_CHECKS.items()
        ]

    return _build


# --- 029: stand-in programs for the collector tests -----------------------
# Fixtures of the qa slice's tests.
#
# ``standins`` puts stand-in programs on PATH for the collector tests (029):
# they stand in for pytest, python, pip, sh, npm and the like, so a recorded
# contract can be replayed without installing or running anything real. The
# code under the verdict is controlled through a few environment variables.

STANDIN_NAMES = (
    "python",
    "python3",
    "pytest",
    "py.test",
    "tox",
    "nox",
    "go",
    "pip",
    "pip3",
    "sh",
    "bash",
    "npm",
    "uv",
    "ruff",
)

_STANDIN = """
import os
import pathlib
import signal
import sys
import time

name = os.environ.get("SDLC_STANDIN_AS") or pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]


def code(key, default):
    return int(os.environ.get(key, default))


def test_run():
    time.sleep(float(os.environ.get("SDLC_STANDIN_TEST_SLEEP", "0")))
    if os.environ.get("SDLC_STANDIN_TEST_CRASH"):
        os.kill(os.getpid(), signal.SIGKILL)
    if os.environ.get("SDLC_STANDIN_TEST_SAY"):
        print(os.environ["SDLC_STANDIN_TEST_SAY"], flush=True)
    sys.exit(code("SDLC_STANDIN_TEST_EXIT", "0"))


def probe():
    print("stand-in " + name + ": a probe, it fails", file=sys.stderr)
    sys.exit(code("SDLC_STANDIN_PROBE_EXIT", "1"))


if name in ("pytest", "py.test", "tox", "nox"):
    test_run()
if name == "go":
    test_run() if args[:1] == ["test"] else sys.exit(0)
if name == "python" or name.startswith("python3"):
    if "-m" in args:
        i = args.index("-m")
        mod = args[i + 1] if i + 1 < len(args) else ""
        if mod == "venv":
            me = os.path.realpath(__file__)
            bindir = pathlib.Path(args[i + 2]) / "bin"
            bindir.mkdir(parents=True, exist_ok=True)
            for n in ("python", "python3", "pip", "pytest", "ruff"):
                link = bindir / n
                if not link.exists():
                    link.symlink_to(me)
            sys.exit(0)
        if mod in ("pytest", "py.test", "unittest", "tox", "nox"):
            test_run()
        sys.exit(code("SDLC_STANDIN_SETUP_EXIT", "0"))
    probe()
if name in ("pip", "pip3", "ruff"):  # a linter before the runner is its setup (G3)
    sys.exit(0)
if name in ("sh", "bash"):
    probe()
if name == "npm":
    test_run() if args[:1] == ["test"] or args[:2] == ["run", "test"] else sys.exit(0)
if name == "uv":
    if args[:1] == ["run"]:
        os.environ["SDLC_STANDIN_AS"] = args[1]
        me = os.path.realpath(__file__)
        os.execv(me, [me, *args[2:]])
    if args[:1] == ["pip"]:
        sys.exit(0)
probe()
"""


@pytest.fixture
def standins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder of stand-in programs, first on PATH. Returns the folder."""
    script = tmp_path / "standin-bin" / "standin"
    script.parent.mkdir()
    script.write_text(f"#!{sys.executable}\n" + textwrap.dedent(_STANDIN), encoding="utf-8")
    script.chmod(0o755)
    for name in STANDIN_NAMES:
        (script.parent / name).symlink_to(script)
    monkeypatch.setenv("PATH", str(script.parent) + os.pathsep + os.environ.get("PATH", ""))
    return script.parent
