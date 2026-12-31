"""CR-P3-05 chaos (fast tier, real local git): the host's clone of a run's repository.

Contract: .workspace/tmp/be4/cr05/contract.md, item 3. Rows (no network, no docker):
- u: hostile origin urls at `ensure_clone` (an option, a helper, a password) are refused, and the
  refusal names no password; nothing is left at the path;
- c: concurrent `ensure_clone` of one path (two runs clone at once) all succeed, and the path is a
  repository afterwards;
- p: a clone killed mid-way leaves nothing at the path that later reads as "exists and is no
  repository": the retry succeeds;
- d: a diverged base is refused (`sync_branch`), and neither side is overwritten; a base that is
  only behind is taken forward;
- h: hostile branch names are refused before git sees them (no option reaches git);
- s: `ensure_checkout` refuses a hostile branch before it clones anything;
- r: replay: the new optional `origin_url` defaults to None on old histories, and with it
  `classify_repo` and `setup_integration_branch` make and take forward the clone;
- g: the clone path is `/srv/repos/p7/<16 hex of sha256(url)>`, named in the vcs package.

Every row that needs the new fields is RED until item 3 is implemented. The rows that pass today
pin the guards that must keep holding.
"""

from __future__ import annotations

import asyncio
import pathlib
import subprocess
import threading

import pytest
from temporalio.exceptions import ApplicationError

from sdlc.vcs import checkout
from sdlc.vcs.models import CheckoutSource

IDENTITY = ["-c", "user.email=qa@example.test", "-c", "user.name=qa"]
PASSWORD = "pw-SECRET-cr05"


def _git(*args: str, cwd: pathlib.Path | str) -> str:
    done = subprocess.run(
        ["git", *IDENTITY, *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def _commit(repo: pathlib.Path, name: str, text: str) -> None:
    (repo / name).write_text(text, encoding="utf-8")
    _git("add", name, cwd=repo)
    _git("commit", "-q", "-m", f"add {name}", cwd=repo)


@pytest.fixture
def origin(tmp_path: pathlib.Path) -> str:
    """A repository with one commit on main: the origin a run's clone is made from."""
    path = tmp_path / "origin"
    path.mkdir()
    _git("init", "-q", "-b", "main", cwd=path)
    _commit(path, "a.txt", "a")
    return str(path)


def _clone(origin: str, into: pathlib.Path) -> pathlib.Path:
    _git("clone", "-q", origin, str(into), cwd=into.parent)
    return into


def _problem(error: BaseException) -> ApplicationError | None:
    return error if isinstance(error, ApplicationError) else None


# --- u: hostile origin urls at ensure_clone ----------------------------------------------------


@pytest.mark.parametrize(
    "url",
    ["-oProxyCommand=id", "--upload-pack=touch x", "ext::sh -c id", "fd::3"],
)
def test_u01_a_helper_or_option_url_is_refused_and_nothing_is_made(tmp_path, url):
    path = tmp_path / "clone"
    with pytest.raises(ApplicationError) as caught:
        checkout.ensure_clone(str(path), url)
    assert caught.value.type == "BadOriginUrl", caught.value.type
    assert not path.exists()


def test_u02_a_url_with_a_password_fails_and_the_message_names_no_password(tmp_path):
    url = f"https://qa:{PASSWORD}@127.0.0.1:9/never.git"
    with pytest.raises(ApplicationError) as caught:
        checkout.ensure_clone(str(tmp_path / "clone"), url)
    assert PASSWORD not in str(caught.value), "the failure names the password"
    assert PASSWORD not in (caught.value.type or "")


def test_u03_a_failed_clone_leaves_no_directory_at_the_path(tmp_path):
    path = tmp_path / "clone"
    with pytest.raises(ApplicationError):
        checkout.ensure_clone(str(path), str(tmp_path / "no-such-origin"))
    assert not path.exists(), "a failed clone left a directory that reads as 'no repository'"


def test_u04_a_clone_from_a_valid_origin_makes_a_repository(tmp_path, origin):
    path = tmp_path / "clone"
    checkout.ensure_clone(str(path), origin)  # precondition: the benign url works
    assert _git("rev-parse", "--is-inside-work-tree", cwd=path) == "true"


# --- c: concurrent clone -----------------------------------------------------------------------


@pytest.mark.parametrize("round_", range(3))
def test_c01_eight_concurrent_clones_of_one_path_all_succeed(tmp_path, origin, round_):
    path = tmp_path / f"clone-{round_}"
    barrier = threading.Barrier(8)
    failures: list[BaseException] = []
    lock = threading.Lock()

    def clone() -> None:
        barrier.wait()
        try:
            checkout.ensure_clone(str(path), origin)
        except BaseException as error:  # noqa: BLE001 - the outcome is what the row reads
            with lock:
                failures.append(error)

    threads = [threading.Thread(target=clone) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not failures, f"{len(failures)} of 8 concurrent clones failed: {failures[:2]!r}"
    assert _git("rev-parse", "--is-inside-work-tree", cwd=path) == "true"


# --- p: partial clone leftovers ----------------------------------------------------------------


def test_p01_a_clone_killed_midway_leaves_a_path_the_retry_can_use(tmp_path, origin, monkeypatch):
    path = tmp_path / "clone"
    real = checkout._git

    def killed(args, cwd):
        if "clone" in args:  # the process dies after git has started writing into the target
            target = pathlib.Path(args[-1])
            (target / ".git").mkdir(parents=True)
            (target / ".git" / "HEAD").write_text("ref: refs/heads/mai", encoding="utf-8")
            raise RuntimeError("killed mid-clone")
        return real(args, cwd)

    monkeypatch.setattr(checkout, "_git", killed)
    with pytest.raises(RuntimeError):
        checkout.ensure_clone(str(path), origin)
    monkeypatch.undo()
    checkout.ensure_clone(str(path), origin)  # the retry must not read the leftover as "no repo"
    assert _git("rev-parse", "--is-inside-work-tree", cwd=path) == "true"


def test_p02_an_empty_directory_at_the_path_is_cloned_into(tmp_path, origin):
    path = tmp_path / "clone"
    path.mkdir()  # a crash after mkdir, before the clone
    checkout.ensure_clone(str(path), origin)
    assert _git("rev-parse", "--is-inside-work-tree", cwd=path) == "true"


def test_p03_a_non_repository_with_files_is_refused_and_its_files_are_kept(tmp_path, origin):
    path = tmp_path / "clone"
    path.mkdir()
    (path / "keep.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(ApplicationError) as caught:
        checkout.ensure_clone(str(path), origin)
    assert caught.value.type == "NoClone"
    assert (path / "keep.txt").read_text(encoding="utf-8") == "mine"


# --- d: diverged base --------------------------------------------------------------------------


def test_d01_a_diverged_branch_is_refused_and_neither_side_is_overwritten(tmp_path, origin):
    clone = _clone(origin, tmp_path / "clone")
    _git("checkout", "-q", "-b", "feature", cwd=clone)
    _commit(clone, "local.txt", "local")
    local = _git("rev-parse", "HEAD", cwd=clone)
    other = tmp_path / "other"
    _git("clone", "-q", origin, str(other), cwd=tmp_path)
    _git("checkout", "-q", "-b", "feature", cwd=other)
    _commit(other, "remote.txt", "remote")
    _git("push", "-q", "origin", "feature", cwd=other)
    remote = _git("rev-parse", "HEAD", cwd=other)
    # origin's branch is pushed from `other`; the clone's local branch diverged from it
    with pytest.raises(ApplicationError) as caught:
        checkout.sync_branch(str(clone), "feature")
    assert caught.value.type == "BranchDiverged"
    assert _git("rev-parse", "refs/heads/feature", cwd=clone) == local
    assert _git("rev-parse", "refs/heads/feature", cwd=origin) == remote


def test_d02_a_base_only_behind_is_taken_forward(tmp_path, origin):
    clone = _clone(origin, tmp_path / "clone")
    _commit(pathlib.Path(origin), "b.txt", "b")  # origin moves on; the clone is behind
    tip = _git("rev-parse", "HEAD", cwd=origin)
    assert checkout.sync_branch(str(clone), "main") is True
    assert _git("rev-parse", "refs/heads/main", cwd=clone) == tip


def test_d03_a_base_ahead_of_origin_is_kept(tmp_path, origin):
    clone = _clone(origin, tmp_path / "clone")
    _commit(clone, "ahead.txt", "ahead")
    local = _git("rev-parse", "HEAD", cwd=clone)
    checkout.sync_branch(str(clone), "main")
    assert _git("rev-parse", "refs/heads/main", cwd=clone) == local


# --- h: hostile branch names -------------------------------------------------------------------


@pytest.mark.parametrize(
    "branch",
    ["-x", "--upload-pack=touch x", "a..b", "a b", "a\nb", "a.lock", "a/", "@{u}", "", "a~1"],
)
def test_h01_a_hostile_branch_is_refused_before_git_reads_it(tmp_path, origin, branch):
    clone = _clone(origin, tmp_path / "clone")
    with pytest.raises(ApplicationError) as caught:
        checkout.sync_branch(str(clone), branch)
    assert caught.value.type == "BadBranchName", caught.value.type


def test_h02_a_branch_with_a_nul_is_an_application_error_not_a_crash(tmp_path, origin):
    clone = _clone(origin, tmp_path / "clone")
    with pytest.raises(ApplicationError) as caught:
        checkout.sync_branch(str(clone), "a\x00b")
    assert caught.value.type == "BadBranchName", caught.value.type


def test_h03_a_hostile_branch_never_reaches_a_git_command(tmp_path, origin, monkeypatch):
    clone = _clone(origin, tmp_path / "clone")
    seen: list[list[str]] = []
    real = checkout._git

    def recording(args, cwd):
        seen.append(list(args))
        return real(args, cwd)

    monkeypatch.setattr(checkout, "_git", recording)
    with pytest.raises(ApplicationError):
        checkout.sync_branch(str(clone), "--upload-pack=touch x")
    assert not any("--upload-pack=touch x" in call for call in seen), seen


def test_h04_a_benign_branch_is_accepted_by_the_same_guard(tmp_path, origin):
    clone = _clone(origin, tmp_path / "clone")
    assert checkout.sync_branch(str(clone), "main") is True  # precondition for h01 and h02


# --- s: ensure_checkout refuses before it clones -----------------------------------------------


@pytest.mark.parametrize("branch", ["-x", "a..b", "a b"])
def test_s01_ensure_checkout_refuses_a_hostile_branch_before_anything_is_cloned(
    tmp_path, origin, branch
):
    repo = tmp_path / "clone"
    source = CheckoutSource(repo_path=str(repo), origin_url=origin, branch=branch)
    with pytest.raises(ApplicationError) as caught:
        checkout.ensure_checkout(source, str(tmp_path / "wt"))
    assert caught.value.type == "BadBranchName", caught.value.type
    assert not repo.exists()


# --- r: replay and the optional origin_url -----------------------------------------------------


def test_r01_an_old_repo_probe_input_replays_with_no_origin_url():
    from sdlc.stages.context.activities import RepoProbeInput

    old = RepoProbeInput(repo_dir="/srv/repos/p7/x", base_branch="main")  # an old history
    assert getattr(old, "origin_url", "MISSING") is None, "RepoProbeInput has no origin_url of None"


def test_r02_an_old_integration_input_replays_with_no_origin_url():
    from sdlc.vcs.integration import IntegrationInput

    old = IntegrationInput(repo_path="/srv/repos/p7/x", run_id="run-1", base_branch="main")
    assert getattr(old, "origin_url", "MISSING") is None, "IntegrationInput has no origin_url"


def test_r03_classify_repo_with_an_origin_makes_the_clone_and_takes_the_base_forward(
    tmp_path, origin
):
    from sdlc.stages.context.activities import RepoProbeInput, classify_repo

    clone = _clone(origin, tmp_path / "clone")
    _commit(pathlib.Path(origin), "b.txt", "b")  # the origin's base moves on
    tip = _git("rev-parse", "HEAD", cwd=origin)
    asyncio.run(classify_repo(RepoProbeInput(repo_dir=str(clone), base_branch="main")))
    assert _git("rev-parse", "refs/heads/main", cwd=clone) != tip  # precondition: without it
    asyncio.run(
        classify_repo(RepoProbeInput(repo_dir=str(clone), base_branch="main", origin_url=origin))
    )
    assert _git("rev-parse", "refs/heads/main", cwd=clone) == tip


def test_r04_setup_integration_branch_with_an_origin_makes_a_missing_clone(
    tmp_path, origin, monkeypatch
):
    from sdlc.vcs.integration import IntegrationInput, setup_integration_branch

    # the run's worktrees go in the test's own dir, not the shared /tmp/sdlc/worktrees
    monkeypatch.setenv("SDLC_WORKTREES_ROOT", str(tmp_path / "wt"))
    path = tmp_path / "missing"
    IntegrationInput(repo_path=str(path), run_id="run-1", base_branch="main")  # precondition
    asyncio.run(
        setup_integration_branch(
            IntegrationInput(
                repo_path=str(path), run_id="run-1", base_branch="main", origin_url=origin
            )
        )
    )
    assert _git("rev-parse", "--is-inside-work-tree", cwd=path) == "true"


# --- g: the deterministic clone path -----------------------------------------------------------


def test_g01_the_vcs_package_names_the_p7_clone_root():
    root = pathlib.Path(checkout.__file__).parent
    text = "\n".join(path.read_text(encoding="utf-8") for path in sorted(root.glob("*.py")))
    assert "/srv/repos/p7" in text, "no vcs module names /srv/repos/p7"


def test_g02_the_clone_path_is_derived_from_a_sha256_of_the_url():
    root = pathlib.Path(checkout.__file__).parent
    text = "\n".join(path.read_text(encoding="utf-8") for path in root.glob("*.py"))
    assert "sha256" in text and "[:16]" in text, "no vcs module derives the path from a sha256"
