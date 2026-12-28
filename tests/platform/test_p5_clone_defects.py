"""027 T212 (stage BE-4): the three absorbed P5 defects (FR-PLT-028), round A.

The contract is .workspace/tmp/be4/t212/contract.md. The three defects:

1. A tidy-up fix run completes without a GitHub origin. `PROpenInput.require_github` (default True)
   and `PipelineConfig.pr_without_github` (default False) are the new switches; a fix child runs
   with `pr_without_github=True`, and its skipped PR is `pr_url=None` with the branch kept.
2. `safe.directory` holds on clone: the worker image's base stage sets it in SYSTEM scope.
3. The build probe's `git clone --local` passes `--no-hardlinks`: the clone shares no object inode
   with the source.

Every test is RED until the fix lands. sdlc modules are imported lazily, inside helpers, so each
test is counted RED on its own. The git fixtures are tests/conftest.py's `git_repo` and `run_git`.
The temporal rows use a recording stub of GraphWorkflow, the way tests/test_tidyup_workflow.py does.
"""

import ast
import asyncio
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from temporalio import workflow

from tests.conftest import run_git

REPO = Path(__file__).resolve().parents[2]
PR_URL = "https://github.com/acme/widgets/pull/7"
TASK_QUEUE = "p5-clone-defects"
RECORDED_FLAGS: list[Any] = []  # what each fix child's cfg said about pr_without_github

# --- helpers: lazy imports, a gh on PATH, an origin the push can reach ------------------------


def merge_activities():
    import importlib

    return importlib.import_module("sdlc.stages.merge.activities")


def open_pr(worktree: str, *, require_github: bool | None = None, base: str = "main") -> str:
    """Calls the real `open_pull_request` activity, the way test_open_pull_request.py does."""
    module = merge_activities()
    kwargs = {} if require_github is None else {"require_github": require_github}
    inp = module.PROpenInput(
        worktree=worktree, title="Fix it", body="Tidy-up fix.", base_branch=base, **kwargs
    )
    return asyncio.run(module.open_pull_request(inp))


_SHIM = """\
import json, os, sys
with open(os.environ["GH_SHIM_ARGV"], "w", encoding="utf-8") as fh:
    json.dump(sys.argv[1:], fh)
sys.stdout.write(os.environ.get("GH_SHIM_STDOUT", ""))
"""


@dataclass
class GhOnPath:
    """A `gh` on PATH that records its argv; `ran` says whether it was called at all."""

    argv_path: Path

    @property
    def ran(self) -> bool:
        return self.argv_path.exists()


@pytest.fixture
def gh_on_path(tmp_path, monkeypatch) -> GhOnPath:
    bin_dir = tmp_path / "gh-bin"
    bin_dir.mkdir()
    script = bin_dir / "gh_shim.py"
    script.write_text(_SHIM, encoding="utf-8")
    launcher = bin_dir / "gh"
    launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    launcher.chmod(0o755)
    argv_path = tmp_path / "gh-argv.json"
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("GH_SHIM_ARGV", str(argv_path))
    monkeypatch.setenv("GH_SHIM_STDOUT", PR_URL)
    return GhOnPath(argv_path)


@pytest.fixture
def git_only_on_path(tmp_path, monkeypatch) -> Path:
    """A PATH with `git` and nothing else: `gh` is genuinely absent from the worker."""
    bin_dir = tmp_path / "git-only-bin"
    bin_dir.mkdir()
    git = shutil.which("git")
    assert git is not None, "git must be on PATH for the fixture"
    (bin_dir / "git").symlink_to(git)
    monkeypatch.setenv("PATH", str(bin_dir))
    return bin_dir


@pytest.fixture
def bare_remote(git_repo, tmp_path) -> Path:
    """A bare repository the push can actually reach, behind any URL the test names."""
    remote = tmp_path / "remote.git"
    run_git(["init", "--bare", "-b", "main", str(remote)], tmp_path)
    return remote


def origin_is(repo: str, url: str) -> None:
    """`origin` is `url` as its fetch URL. The push goes to the bare remote through pushInsteadOf,
    which `git remote get-url` does not expand, so the activity sees the URL the test names."""
    run_git(["remote", "add", "origin", url], repo)


def push_to(repo: str, remote: Path, url: str) -> None:
    run_git(["config", f"url.{remote}.pushInsteadOf", url], repo)


# --- defect 1: open_pull_request without a GitHub origin ---------------------------------------


def test_p01_the_pr_input_requires_github_by_default():
    module = merge_activities()
    inp = module.PROpenInput(worktree="/w", title="t", body="b", base_branch="main")
    assert inp.require_github is True


def test_p02_the_pipeline_config_does_not_skip_the_pr_by_default():
    from sdlc.core.models import PipelineConfig

    cfg = PipelineConfig()
    assert cfg.pr_without_github is False
    assert PipelineConfig(pr_without_github=True).pr_without_github is True


def test_p03_no_origin_and_no_gh_is_a_skip_when_github_is_not_required(git_repo, git_only_on_path):
    """The skip is decided before `gh` is looked up, so a worker without `gh` completes it."""
    assert open_pr(git_repo, require_github=False) == "skipped:no-github-origin"


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com.evil.example/acme/widgets.git",
        "https://gitlab.example.com/github.com/acme/widgets.git",
        "git@gitlab.example.com:github.com/acme/widgets.git",
        "/srv/github.com/acme/widgets.git",
    ],
)
def test_p04_an_origin_that_only_contains_github_com_is_not_github(git_repo, gh_on_path, url):
    """The host must be github.com; the text appearing elsewhere in the URL does not count."""
    origin_is(git_repo, url)
    assert open_pr(git_repo, require_github=False) == "skipped:no-github-origin"
    assert not gh_on_path.ran, "no gh call for an origin that is not github.com"


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/acme/widgets.git",
        "git@github.com:acme/widgets.git",
        "ssh://git@github.com/acme/widgets.git",
    ],
)
def test_p05_a_github_origin_still_opens_the_pr_when_github_is_not_required(
    git_repo, bare_remote, gh_on_path, url
):
    """Https, scp and ssh forms of github.com count as GitHub: push and `gh` run as today."""
    origin_is(git_repo, url)
    push_to(git_repo, bare_remote, url)
    assert open_pr(git_repo, require_github=False) == PR_URL
    assert gh_on_path.ran
    assert run_git(["rev-parse", "main"], bare_remote).strip() == (
        run_git(["rev-parse", "HEAD"], git_repo).strip()
    )


def test_p06_a_github_origin_without_gh_still_fails_non_retryably(
    git_repo, bare_remote, git_only_on_path
):
    """A github.com origin needs `gh`: without it the failure is today's, not a skip."""
    from temporalio.exceptions import ApplicationError

    url = "https://github.com/acme/widgets.git"
    origin_is(git_repo, url)
    push_to(git_repo, bare_remote, url)
    with pytest.raises(ApplicationError) as exc:
        open_pr(git_repo, require_github=False)
    assert exc.value.non_retryable is True
    assert "gh" in str(exc.value)


def test_p07_no_origin_with_the_default_still_fails_as_it_does_today(git_repo, gh_on_path):
    """A normal run without an origin is not skipped: the default requires GitHub."""
    from temporalio.exceptions import ApplicationError

    with pytest.raises(ApplicationError) as exc:
        open_pr(git_repo)
    assert exc.value.non_retryable is True
    assert "origin" in str(exc.value)
    assert not gh_on_path.ran


def test_p08_an_explicit_require_github_keeps_a_non_github_origin_on_the_push_path(
    git_repo, gh_on_path, tmp_path
):
    """require_github=True never skips: a non-GitHub origin goes on to the push, which fails
    here because nothing is listening at the origin. The failure is the push, not a skip."""
    origin_is(git_repo, str(tmp_path / "nowhere.git"))
    with pytest.raises(RuntimeError, match="git push failed"):
        open_pr(git_repo, require_github=True)
    assert not gh_on_path.ran


def test_p09_the_merge_step_passes_require_github_from_the_pipeline_config():
    """`PROpenInput(... require_github=not cfg.pr_without_github)`: the only call building one."""
    source = (REPO / "src/sdlc/stages/merge/step.py").read_text(encoding="utf-8")
    calls = [
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "PROpenInput"
    ]
    assert len(calls) == 1, f"expected one PROpenInput call in the merge step, got {len(calls)}"
    keywords = {kw.arg: ast.unparse(kw.value) for kw in calls[0].keywords}
    assert keywords.get("require_github") == "not cfg.pr_without_github", keywords


# --- defect 1, the workflow: a fix child skips its PR and the run still counts -----------------


def test_t01_the_tidy_up_input_carries_no_pr_switch_of_its_own():
    """The switch belongs to each fix child's cfg, set by the workflow; the parent's input keeps
    the default, so a caller's fix_cfg is never changed by the run."""
    from sdlc.workflows.tidyup import TidyUpInput

    assert TidyUpInput(repo_dir="/r").fix_cfg.pr_without_github is False


def test_t02_a_skipped_pr_outcome_keeps_the_branch_and_has_no_pr_url():
    from sdlc.workflows.tidyup import FixRunResult, branches_to_verify, reached_a_pr

    outcome = "merged-not-deployed:skipped:no-github-origin"
    assert reached_a_pr(outcome) is True
    run = FixRunResult(
        identity="secrets:a", workflow_id="tidy-fix-00", outcome=outcome,
        pr_url=None, branch="sdlc/tidy-fix-00/integration",
    )  # fmt: skip
    assert branches_to_verify([run]) == ["sdlc/tidy-fix-00/integration"]


@workflow.defn(name="GraphWorkflow", sandboxed=False)
class _RecordingFixRun:
    """Shadows the pipeline child by wire name: records the flag its cfg carries, and finishes
    the way a fix run does when its PR is skipped for want of a GitHub origin."""

    @workflow.run
    async def run(self, run_input: Any) -> str:
        cfg = run_input["cfg"] if isinstance(run_input, dict) else run_input.cfg
        flag = cfg.get("pr_without_github") if isinstance(cfg, dict) else None
        RECORDED_FLAGS.append(flag)
        return "merged-not-deployed:skipped:no-github-origin"


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t03_a_fix_child_runs_with_the_skip_switch_and_its_run_still_counts():
    """The fix child's cfg has pr_without_github=True; its skipped PR is pr_url None; the branch
    stays so the verification tree can still see the run."""
    from temporalio.testing import WorkflowEnvironment
    from temporalio.worker import Worker

    from sdlc.converter import sdlc_data_converter
    from sdlc.core.models import GateDecision, GateOutcome
    from sdlc.workflows.tidyup import TidyUpInput, TidyUpWorkflow
    from sdlc.workflows.triage import TriageWorkflow
    from tests.test_tidyup_workflow import _fake_verify, _triage_fakes

    RECORDED_FLAGS.clear()
    async with await WorkflowEnvironment.start_time_skipping(
        data_converter=sdlc_data_converter
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[TidyUpWorkflow, TriageWorkflow, _RecordingFixRun],
            activities=[*_triage_fakes(verdict="ready", mechanical=1), _fake_verify],
        ):
            handle = await env.client.start_workflow(
                TidyUpWorkflow.run,
                TidyUpInput(repo_dir="/r"),
                id="tidyup-p5-t03",
                task_queue=TASK_QUEUE,
            )
            while not await handle.query(TidyUpWorkflow.pending_decisions):
                await env.sleep(1)
            await handle.signal(
                TidyUpWorkflow.submit_gate_decision,
                GateDecision(
                    gate="tidy_up", round=1, outcome=GateOutcome.APPROVE, decided_by="human"
                ),
            )
            report = await handle.result()

    assert RECORDED_FLAGS == [True], "every fix child runs with pr_without_github=True"
    (run,) = report.runs
    assert run.outcome == "merged-not-deployed:skipped:no-github-origin"
    assert run.pr_url is None, "a skipped PR has no URL"
    assert run.branch is not None and run.branch.endswith("/integration")
    assert report.verify_ref is not None, "the skipped run's branch reached verification"


# --- defect 2: safe.directory in system scope, in the worker image's base stage ---------------


def _base_stage() -> str:
    text = (REPO / "Dockerfile").read_text(encoding="utf-8")
    start = text.index("FROM python:3.13-slim AS base")
    end = text.index("FROM base AS runtime")
    assert start < end
    return text[start:end]


def test_s01_the_base_stage_sets_safe_directory_in_system_scope():
    assert "git config --system --add safe.directory '*'" in _base_stage()


def test_s02_the_safe_directory_is_not_only_in_global_scope_or_a_later_stage():
    base = _base_stage()
    assert "git config --global --add safe.directory" not in base
    assert base.count("safe.directory") == 1, "one entry, in the base stage"


# --- defect 3: the build probe's clone shares no object inode with its source ------------------


@pytest.fixture
def probe_clone(monkeypatch, tmp_path):
    """Records the build probe's clone command and, after the real clone runs, the clone's
    loose-object inodes, which are read before the probe deletes its workdir.

    The probe's workdir is pinned under tmp_path, so the source repo and the clone share a
    device: hardlinks are possible, and a shared inode is the defect. (The project's pytest
    basetemp can sit on another device than /tmp; then `git clone --local` fails with
    "Invalid cross-device link", which is a different failure and not what these tests pin.)"""
    import sdlc.triage.activities as activities

    scratch = tmp_path / "probe-tmp"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    real = activities._bounded_shell
    seen: dict[str, Any] = {}

    async def spy(cmd: str, cwd: str, timeout_s: int, env=None):
        result = await real(cmd, cwd, timeout_s, env=env)
        if cmd.startswith("git clone"):
            source, clone = shlex.split(cmd)[-2], shlex.split(cmd)[-1]
            seen["cmd"] = cmd
            seen["clone_rc"], seen["clone_out"] = result
            seen["source_inodes"] = _loose_inodes(Path(source, ".git", "objects"))
            seen["clone_inodes"] = _loose_inodes(Path(clone, ".git", "objects"))
            seen["head_type"] = (
                _git_out(["cat-file", "-t", "HEAD"], clone) if os.path.isdir(clone) else None
            )
        return result

    monkeypatch.setattr(activities, "_bounded_shell", spy)
    return seen


def _git_out(args: list[str], cwd: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


def _loose_inodes(objects: Path) -> dict[int, str]:
    """inode -> object path, for the loose objects (objects/<2 hex>/<rest>) under `objects`."""
    found: dict[int, str] = {}
    for root, _dirs, files in os.walk(objects):
        for name in files:
            path = Path(root, name)
            if len(path.parent.name) != 2:
                continue
            found[os.stat(path).st_ino] = str(path.relative_to(objects))
    return found


def test_c01_the_probe_clone_passes_no_hardlinks(git_repo, probe_clone):
    from sdlc.triage.activities import TriageProbeInput, triage_build_probe

    sha = run_git(["rev-parse", "HEAD"], git_repo).strip()
    asyncio.run(triage_build_probe(TriageProbeInput(repo_dir=git_repo, commit_sha=sha)))
    assert "git clone" in probe_clone["cmd"]
    assert "--no-hardlinks" in probe_clone["cmd"]


def test_c02_the_probe_clone_shares_no_object_inode_with_the_source(git_repo, probe_clone):
    """The clone is taken while it exists: its loose objects are not the source's inodes."""
    from sdlc.triage.activities import TriageProbeInput, triage_build_probe

    sha = run_git(["rev-parse", "HEAD"], git_repo).strip()
    asyncio.run(triage_build_probe(TriageProbeInput(repo_dir=git_repo, commit_sha=sha)))
    assert probe_clone["clone_rc"] == 0, f"the clone must succeed: {probe_clone['clone_out']}"
    source, clone = probe_clone["source_inodes"], probe_clone["clone_inodes"]
    assert source and clone, "the seed commit left loose objects on both sides"
    shared = set(source) & set(clone)
    assert not shared, f"clone hardlinks {len(shared)} object(s) from the source"


def test_c03_the_probe_clone_is_a_full_copy_with_its_head_intact(git_repo, probe_clone):
    """Guard, expected GREEN now: the clone succeeds with its HEAD a commit. Copying the objects
    (the fix) must not drop them, so this must still hold after --no-hardlinks lands."""
    from sdlc.triage.activities import TriageProbeInput, triage_build_probe

    sha = run_git(["rev-parse", "HEAD"], git_repo).strip()
    asyncio.run(triage_build_probe(TriageProbeInput(repo_dir=git_repo, commit_sha=sha)))
    assert probe_clone["clone_rc"] == 0, probe_clone["clone_out"]
    assert probe_clone["head_type"] == "commit"
