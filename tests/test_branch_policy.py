"""Branch policy guard (scripts/check_branch_policy.py).

Each test builds a throwaway git repo under tmp_path and drives the
script's ``main`` from inside it, so the checks see real ``git`` state
(checked-out branch, index) without touching this repository.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts.check_branch_policy import check_pre_push, main


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.invalid")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "config", "commit.gpgsign", "false")
    for spec in ("027-p7-console", "015-corpus-acceptance", "015-erosion-verbosity", "loose"):
        (tmp_path / ".specify/specs" / spec).mkdir(parents=True)
        (tmp_path / ".specify/specs" / spec / "spec.md").write_text("x\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "--no-verify", "-m", "init")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def stage(repo: Path, rel: str, text: str = "y\n") -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(repo, "add", rel)


def msg(tmp_path: Path, subject: str) -> str:
    f = tmp_path / "COMMIT_EDITMSG_TEST"
    f.write_text(f"{subject}\n\n# comment\n")
    return str(f)


# --- protect-main ---------------------------------------------------------


def test_commit_on_main_is_refused(repo: Path):
    assert main(["protect-main"]) == 1


def test_commit_on_a_branch_passes_protect_main(repo: Path):
    git(repo, "switch", "-q", "-c", "fix/x")
    assert main(["protect-main"]) == 0


def test_detached_head_passes_protect_main(repo: Path):
    git(repo, "switch", "-q", "--detach")
    assert main(["protect-main"]) == 0


@pytest.mark.parametrize("remote_ref", ["refs/heads/main", "refs/heads/master"])
def test_push_to_main_is_refused(remote_ref: str):
    sha = "a" * 40
    assert check_pre_push([f"refs/heads/fix/x {sha} {remote_ref} {'0' * 40}"]) == 1


def test_push_deleting_main_is_refused():
    assert check_pre_push([f"(delete) {'0' * 40} refs/heads/main {'b' * 40}"]) == 1


def test_push_of_a_branch_passes_even_beside_others():
    sha = "a" * 40
    lines = [
        f"refs/heads/fix/x {sha} refs/heads/fix/x {'0' * 40}",
        f"refs/tags/v1 {sha} refs/tags/v1 {'0' * 40}",
    ]
    assert check_pre_push(lines) == 0


def test_any_ref_targeting_main_in_a_multi_ref_push_is_refused():
    sha = "a" * 40
    lines = [
        f"refs/heads/fix/x {sha} refs/heads/fix/x {'0' * 40}",
        f"refs/heads/fix/x {sha} refs/heads/main {'c' * 40}",
    ]
    assert check_pre_push(lines) == 1


# --- branch ---------------------------------------------------------------


@pytest.mark.parametrize(
    "branch",
    ["027-p7-console", "027-console-api", "fix/flaky-import", "docs/p7", "sdlc/r1/t1"],
)
def test_well_named_branches_pass(repo: Path, branch: str):
    git(repo, "switch", "-q", "-c", branch)
    assert main(["branch"]) == 0


@pytest.mark.parametrize("branch", ["my-stuff", "feature/x", "Fix/x", "wip"])
def test_unnamed_branches_are_refused(repo: Path, branch: str):
    git(repo, "switch", "-q", "-c", branch)
    assert main(["branch"]) == 1


def test_spec_branch_without_a_spec_dir_is_refused(repo: Path):
    git(repo, "switch", "-q", "-c", "099-ghost")
    assert main(["branch"]) == 1


def test_spec_work_on_its_feature_branch_passes(repo: Path):
    git(repo, "switch", "-q", "-c", "027-p7-console")
    stage(repo, ".specify/specs/027-p7-console/tasks.md")
    assert main(["branch"]) == 0


def test_spec_work_on_a_typed_feature_branch_passes(repo: Path):
    git(repo, "switch", "-q", "-c", "docs/loose")
    stage(repo, ".specify/specs/loose/plan.md")
    assert main(["branch"]) == 0


def test_same_number_prefix_matches_a_unique_spec(repo: Path):
    git(repo, "switch", "-q", "-c", "027-console-api")
    stage(repo, ".specify/specs/027-p7-console/tasks.md")
    assert main(["branch"]) == 0


def test_ambiguous_number_prefix_needs_the_exact_name(repo: Path):
    git(repo, "switch", "-q", "-c", "015-other")
    stage(repo, ".specify/specs/015-corpus-acceptance/tasks.md")
    assert main(["branch"]) == 1


def test_spec_work_of_another_feature_is_refused(repo: Path):
    git(repo, "switch", "-q", "-c", "027-p7-console")
    stage(repo, ".specify/specs/loose/plan.md")
    assert main(["branch"]) == 1


def test_spec_work_on_an_unrelated_typed_branch_is_refused(repo: Path):
    git(repo, "switch", "-q", "-c", "fix/flaky-import")
    stage(repo, ".specify/specs/027-p7-console/tasks.md")
    assert main(["branch"]) == 1


def test_feature_json_must_point_at_the_branch_feature(repo: Path):
    git(repo, "switch", "-q", "-c", "fix/flaky-import")
    stage(repo, ".specify/feature.json", '{"feature_directory": ".specify/specs/loose"}')
    assert main(["branch"]) == 1
    git(repo, "switch", "-q", "-c", "chore/loose")
    assert main(["branch"]) == 0


def test_non_spec_changes_pass_on_any_named_branch(repo: Path):
    git(repo, "switch", "-q", "-c", "fix/flaky-import")
    stage(repo, "src/app.py")
    assert main(["branch"]) == 0


# --- commit-msg -----------------------------------------------------------


@pytest.mark.parametrize(
    ("branch", "subject"),
    [
        ("feat/console", "feat(console): add the runs list"),
        ("feat/console", "fix(console): keep the cursor"),
        ("feat/console", "test(console): cover pagination"),
        ("fix/flaky", "fix(provider)!: retry once"),
        ("docs/p7", "docs(p7): gate notes"),
        ("027-p7-console", "feat(contracts): freeze v1"),
        ("sdlc/r1/t1", "whatever the pipeline writes"),
        ("fix/flaky", "Merge branch 'main' into fix/flaky"),
        ("fix/flaky", "fixup! fix(provider): retry once"),
    ],
)
def test_fitting_subjects_pass(repo: Path, branch: str, subject: str):
    git(repo, "switch", "-q", "-c", branch)
    assert main(["commit-msg", msg(repo, subject)]) == 0


@pytest.mark.parametrize(
    ("branch", "subject"),
    [
        ("docs/p7", "feat(console): sneak a feature in"),
        ("fix/flaky", "feat(provider): new provider"),
        ("chore/deps", "fix(x): unrelated fix"),
        ("feat/console", "added stuff"),
        ("feat/console", "feature(console): wrong type"),
    ],
)
def test_misfitting_subjects_are_refused(repo: Path, branch: str, subject: str):
    git(repo, "switch", "-q", "-c", branch)
    assert main(["commit-msg", msg(repo, subject)]) == 1
