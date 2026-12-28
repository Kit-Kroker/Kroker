"""027 T212 (stage BE-4): the P5 clone defects, round B (chaos and edge cases).

The contract is .workspace/tmp/be4/t212/contract.md. Round A (test_p5_clone_defects.py) pins the
happy path of each defect. This file attacks the edges of the same three defects:

- Origin URL forms. "Is this GitHub?" is decided by the host, not by a substring: a host such as
  github.com.evil.example, or a path that merely contains github.com, is not GitHub. Every
  GitHub form still opens the PR.
- The skip path with gh absent (and present). It never calls gh and never pushes.
- Tidy-up. A skipped fix child keeps its branch and has pr_url None. The switch rides on the
  child's cfg and keeps the operator's other settings. Fix-child ids and the replay stay clean.
- The build probe's clone across devices, and the packed-object inodes that round A does not see.

Every test that names the fix is RED until the fix lands. sdlc modules are imported lazily, so each
test is counted RED on its own. Tests marked "guard" pin behaviour that already holds; they are
here so the fix cannot break it, and they are reported as green on purpose.
"""

import asyncio
import os
import shlex
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

import pytest
from temporalio import workflow
from temporalio.exceptions import ApplicationError

from tests.conftest import run_git

TASK_QUEUE = "p5-clone-chaos"
PR_URL = "https://github.com/acme/widgets/pull/9"
SKIPPED = "skipped:no-github-origin"
SKIPPED_OUTCOME = "merged-not-deployed:skipped:no-github-origin"
SEEN_CFGS: list[dict[str, Any]] = []  # the cfg each fix child was started with

NON_GITHUB_ORIGINS = [
    "https://gitlab.com/acme/widgets.git",
    "git@gitlab.com:acme/widgets.git",
    "ssh://git@gitlab.example/acme/widgets.git",
    "https://github.com.evil.example/acme/widgets.git",
    "git@github.com.evil.example:acme/widgets.git",
    "https://evil.example/github.com/acme/widgets.git",
    "ssh://git@evil.example/srv/github.com/widgets.git",
    "/srv/github.com/widgets",
]
GITHUB_ORIGINS = [
    "https://github.com/acme/widgets.git",
    "https://github.com/acme/widgets",
    "https://GitHub.com/acme/widgets.git",
    "git@github.com:acme/widgets.git",
    "ssh://git@github.com/acme/widgets.git",
]

# --- helpers: lazy imports, PATH without gh, a gh that records its argv ------------------------


def _merge_activities():
    import importlib

    return importlib.import_module("sdlc.stages.merge.activities")


def _open(worktree: str, *, require_github: bool | None = None) -> str:
    """Calls the real `open_pull_request` activity with the given switch, or with the default."""
    module = _merge_activities()
    kwargs = {} if require_github is None else {"require_github": require_github}
    inp = module.PROpenInput(
        worktree=worktree, title="Fix it", body="Tidy-up fix.", base_branch="main", **kwargs
    )
    return asyncio.run(module.open_pull_request(inp))


_SHIM = """\
import json, os, sys
with open(os.environ["GH_SHIM_ARGV"], "w", encoding="utf-8") as fh:
    json.dump(sys.argv[1:], fh)
sys.stdout.write(os.environ.get("GH_SHIM_STDOUT", ""))
"""


@pytest.fixture
def gh_on_path(tmp_path, monkeypatch) -> Path:
    """A gh on PATH. Returns the argv file, which exists only if gh was actually run."""
    bin_dir = tmp_path / "gh-bin"
    bin_dir.mkdir()
    script = bin_dir / "gh_shim.py"
    script.write_text(_SHIM, encoding="utf-8")
    launcher = bin_dir / "gh"
    launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    launcher.chmod(0o755)
    argv = tmp_path / "gh-argv.json"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GH_SHIM_ARGV", str(argv))
    monkeypatch.setenv("GH_SHIM_STDOUT", PR_URL)
    return argv


@pytest.fixture
def git_only(tmp_path, monkeypatch) -> Path:
    """A PATH holding git and nothing else, so gh is genuinely absent from the worker."""
    git = shutil.which("git")
    assert git is not None, "git must be on PATH for the fixture"
    bin_dir = tmp_path / "git-only-bin"
    bin_dir.mkdir()
    (bin_dir / "git").symlink_to(git)
    monkeypatch.setenv("PATH", str(bin_dir))
    return bin_dir


def _remote(tmp_path: Path) -> Path:
    remote = tmp_path / "remote.git"
    run_git(["init", "--bare", "-b", "main", str(remote)], tmp_path)
    return remote


def _pushed(remote: Path) -> str:
    return run_git(["for-each-ref", "--format=%(refname)"], remote).strip()


def _origin(repo: str, url: str, remote: Path | None = None) -> None:
    """`origin` is `url`. When a remote is given, pushes to `url` are rewritten to it, so a
    GitHub-shaped origin can be pushed without a network."""
    run_git(["remote", "add", "origin", url], repo)
    if remote is not None:
        run_git(["config", f"url.{remote}.pushInsteadOf", url], repo)


# --- chaos 1: origin URL forms decide "is this GitHub?" by host, not by substring ------------


@pytest.mark.parametrize("url", NON_GITHUB_ORIGINS)
def test_u01_a_non_github_origin_skips_when_github_is_not_required(git_repo, git_only, url):
    _origin(git_repo, url)
    assert _open(git_repo, require_github=False) == SKIPPED


@pytest.mark.parametrize("url", NON_GITHUB_ORIGINS)
def test_u02_the_skip_never_calls_gh_even_when_gh_is_on_path(git_repo, gh_on_path, url):
    _origin(git_repo, url)
    assert _open(git_repo, require_github=False) == SKIPPED
    assert not gh_on_path.exists(), "the skip path must not call gh"


@pytest.mark.parametrize("url", GITHUB_ORIGINS)
def test_u03_every_github_origin_form_still_opens_the_pr(git_repo, gh_on_path, tmp_path, url):
    remote = _remote(tmp_path)
    _origin(git_repo, url, remote)
    assert _open(git_repo, require_github=False) == PR_URL
    assert gh_on_path.exists(), "a GitHub origin must reach gh"
    assert "refs/heads/main" in _pushed(remote), "the branch is pushed to the origin"


def test_u04_an_upstream_remote_on_github_is_not_the_origin(git_repo, git_only):
    run_git(["remote", "add", "upstream", "https://github.com/acme/widgets.git"], git_repo)
    assert _open(git_repo, require_github=False) == SKIPPED


def test_u05_guard_the_default_still_refuses_a_non_github_origin(git_repo, git_only):
    """Guard: with the default switch (True), a non-GitHub origin is an error, not a skip."""
    _origin(git_repo, "https://gitlab.com/acme/widgets.git")
    with pytest.raises(ApplicationError):
        _open(git_repo)


# --- chaos 2: the build probe's clone across devices and its packed objects -------------------


@pytest.fixture
def other_device(tmp_path, monkeypatch):
    """A temp root on a different device from the source repo (tmp_path). The probe's workdir
    lives here, so a hardlink from the source is impossible and `git clone --local` fails."""
    shm = Path("/dev/shm")
    if not shm.is_dir() or shm.stat().st_dev == tmp_path.stat().st_dev:
        pytest.skip("needs /dev/shm on a different device from tmp_path")
    root = Path(tempfile.mkdtemp(prefix="p5-xdev-", dir=shm))
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    yield root
    shutil.rmtree(root, ignore_errors=True)


def _probe(repo: str):
    from sdlc.triage.activities import TriageProbeInput, triage_build_probe

    sha = run_git(["rev-parse", "HEAD"], repo).strip()
    return asyncio.run(triage_build_probe(TriageProbeInput(repo_dir=repo, commit_sha=sha)))


def test_x01_the_probe_clones_when_its_workdir_is_on_another_device(
    git_repo, other_device, clone_spy
):
    """The probe swallows a failed clone into an ordinary probe result (a warning in the log), so
    the result alone cannot tell success from failure. The clone's own return code can."""
    _probe(git_repo)
    assert clone_spy["clone_rc"] == 0, "the clone across devices must succeed"


@pytest.fixture
def same_device(tmp_path, monkeypatch) -> Path:
    """The probe's workdir under tmp_path, so it shares the source repo's device. The basetemp
    of this machine's pytest is not on /tmp's device, so without this the clone fails with a
    cross-device error and the inode check never runs. Asserted, so the test cannot drift."""
    scratch = tmp_path / "probe-tmp"
    scratch.mkdir()
    assert scratch.stat().st_dev == tmp_path.stat().st_dev
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    return scratch


def _pack_inodes(repo: Path) -> set[int]:
    packs = repo / ".git" / "objects" / "pack"
    return {os.stat(p).st_ino for p in packs.glob("*.pack")}


@pytest.fixture
def clone_spy(monkeypatch) -> dict[str, Any]:
    """Records the probe's first clone and the pack inodes of its source and of the clone, read
    right after the clone runs, before the probe deletes its workdir."""
    import sdlc.triage.activities as activities

    real = activities._bounded_shell
    seen: dict[str, Any] = {}

    async def spy(cmd: str, cwd: str, timeout_s: int, env=None):
        result = await real(cmd, cwd, timeout_s, env=env)
        if cmd.startswith("git clone") and not seen:
            source, clone = shlex.split(cmd)[-2], shlex.split(cmd)[-1]
            seen["cmd"] = cmd
            seen["clone_rc"] = result[0]
            seen["source_packs"] = _pack_inodes(Path(source))
            seen["clone_packs"] = _pack_inodes(Path(clone))
        return result

    monkeypatch.setattr(activities, "_bounded_shell", spy)
    return seen


def test_x02_the_probe_clone_shares_no_pack_inode_with_a_packed_source(
    git_repo, same_device, clone_spy
):
    """Round A checks loose objects only. A packed source is the case `--local` hardlinks."""
    run_git(["gc", "-q"], git_repo)
    assert _pack_inodes(Path(git_repo)), "precondition: the source holds a packed object"
    _probe(git_repo)
    assert clone_spy["clone_rc"] == 0
    assert clone_spy["clone_packs"], "the clone holds its own pack"
    shared = clone_spy["source_packs"] & clone_spy["clone_packs"]
    assert not shared, "the clone must not hardlink the source's pack"


# --- chaos 3: tidy-up with a skipped fix child (replay, cfg, pr_url, branch) -------------------


@workflow.defn(name="GraphWorkflow", sandboxed=False)
class _ChaosFixRun:
    """Shadows the pipeline child by wire name, as round A's recording stub does. It records the
    cfg it was started with and finishes the way a fix run does when its PR is skipped."""

    @workflow.run
    async def run(self, run_input: Any) -> str:
        cfg = run_input["cfg"] if isinstance(run_input, dict) else run_input.cfg
        SEEN_CFGS.append(cfg if isinstance(cfg, dict) else cfg.model_dump())
        return SKIPPED_OUTCOME


async def _run_tidyup(fix_cfg: Any = None):
    """Runs TidyUpWorkflow to its report, the way round A's t03 does. Returns the tidy-up id, the
    report and the recorded history, all read while the test environment is still up."""
    from temporalio.testing import WorkflowEnvironment
    from temporalio.worker import Worker

    from sdlc.converter import sdlc_data_converter
    from sdlc.core.models import GateDecision, GateOutcome
    from sdlc.workflows.tidyup import TidyUpInput, TidyUpWorkflow
    from sdlc.workflows.triage import TriageWorkflow
    from tests.test_tidyup_workflow import _fake_verify, _triage_fakes

    SEEN_CFGS.clear()
    kwargs = {} if fix_cfg is None else {"fix_cfg": fix_cfg}
    async with await WorkflowEnvironment.start_time_skipping(
        data_converter=sdlc_data_converter
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[TidyUpWorkflow, TriageWorkflow, _ChaosFixRun],
            activities=[*_triage_fakes(verdict="ready", mechanical=1), _fake_verify],
        ):
            handle = await env.client.start_workflow(
                TidyUpWorkflow.run,
                TidyUpInput(repo_dir="/r", **kwargs),
                id=f"tidyup-p5-chaos-{uuid.uuid4()}",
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
            history = await handle.fetch_history()
    return handle.id, report, history


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t01_a_skipped_fix_run_has_no_pr_url_and_keeps_its_branch():
    _, report, _ = await _run_tidyup()
    (run,) = report.runs
    assert run.outcome == SKIPPED_OUTCOME
    assert run.pr_url is None, "a skipped PR has no URL"
    assert run.branch and run.branch.endswith("/integration"), "the branch is kept"
    assert run.merged_into_verify, "the verification tree merged the kept branch"


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t02_the_operators_fix_settings_survive_into_the_child_with_the_switch():
    from sdlc.core.models import PipelineConfig

    await _run_tidyup(fix_cfg=PipelineConfig(max_session_resumes=7))
    (cfg,) = SEEN_CFGS
    assert cfg.get("max_session_resumes") == 7, "the operator's own settings are kept"
    assert cfg.get("pr_without_github") is True, "the fix child carries the skip switch"


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t03_guard_the_fix_child_id_is_derived_and_the_history_replays_clean():
    """Guard: fix-run ids come from the tidy-up id (D10), and the recorded history replays with
    no nondeterminism error, so a skipped run stays replay-safe."""
    from temporalio.worker import Replayer

    from sdlc.converter import sdlc_data_converter
    from sdlc.workflows.tidyup import TidyUpWorkflow, fix_workflow_id
    from sdlc.workflows.triage import TriageWorkflow

    tidy_id, report, history = await _run_tidyup()
    (run,) = report.runs
    assert run.workflow_id == fix_workflow_id(tidy_id, 0)
    await Replayer(
        workflows=[TidyUpWorkflow, TriageWorkflow, _ChaosFixRun],
        data_converter=sdlc_data_converter,
    ).replay_workflow(history)
