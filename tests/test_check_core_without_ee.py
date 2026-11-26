"""scripts/check_core_without_ee.py: the copy of the tracked tree, ee/ removed, one commit,
pytest's status and the notices, proved on toy checkouts. Each test runs the real script as a
subprocess; the copy is gone when a run ends, so toy tests report back through their asserts.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import child_env

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "check_core_without_ee.py"
NOTICE = "check_core_without_ee: "
COLOUR = ("FORCE_COLOR", "CLICOLOR_FORCE", "PY_COLORS")
PORCELAIN = ("status", "--porcelain", "--untracked-files=all")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
# h14 and c14 make names with an accent: impossible unless the filesystem encoding is UTF-8.
needs_utf8_names = pytest.mark.skipif(
    sys.getfilesystemencoding() != "utf-8",
    reason=(
        "names with an accent need a UTF-8 filesystem encoding, "
        f"not {sys.getfilesystemencoding()!r}"
    ),
)
CORE_TEST = r'''"""What the copy must be, asserted by the copy's own test run."""
import os
import subprocess
from pathlib import Path

ROOT = Path.cwd()


def git(*arguments):
    return subprocess.run(["git", *arguments], capture_output=True, text=True, check=True).stdout


def test_ee_is_gone():
    assert not (ROOT / "ee").exists()


def test_the_copy_is_a_checkout_of_one_commit_holding_the_working_tree():
    assert git("rev-list", "--count", "HEAD").strip() == "1"
    assert git("show", "HEAD:modified.txt") == "working tree\n"


def test_src_is_importable_from_the_copy():
    import toypkg

    assert toypkg.VALUE == 1
    assert Path(toypkg.__file__).resolve().is_relative_to(ROOT)


def test_node_modules_is_linked_to_the_checkout():
    assert (ROOT / "node_modules").is_symlink()
    assert (ROOT / "node_modules" / "marker.txt").read_text() == "m\n"


def test_only_the_tracked_tree_is_copied():
    assert not (ROOT / "untracked.txt").exists()
    assert (ROOT / "modified.txt").read_text() == "working tree\n"
'''

SMALL_TEST = (
    r"""import subprocess
from pathlib import Path

ROOT = Path.cwd()


def test_ee_is_gone():
    assert not (ROOT / "ee").exists()


def test_the_copy_is_a_checkout_of_one_commit():
    count = subprocess.run(["git", "rev-list", "--count", "HEAD"], capture_output=True,"""
    r""" text=True, check=True)
    assert count.stdout.strip() == "1"
"""
)

DEFAULT_FILES = {
    "src/toypkg/__init__.py": "VALUE = 1\n",
    "ee/__init__.py": "NOTHING = None\n",
    ".gitignore": "node_modules/\nuntracked.txt\n",
    "modified.txt": "index\n",
    "untracked.txt": "u\n",
    "node_modules/marker.txt": "m\n",
    "tests/test_core.py": CORE_TEST,
}
LATER = {"modified.txt": "working tree\n", "untracked.txt": "u\n", "node_modules/marker.txt": "m\n"}


def script_text() -> str:
    assert SCRIPT.is_file(), f"{SCRIPT} is missing"
    return SCRIPT.read_text(encoding="utf-8")


def git_env() -> dict[str, str]:
    return {k: v for k, v in child_env().items() if not k.startswith("GIT_")}


def git(repo: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=repo, env=git_env(), capture_output=True, text=True, check=True
    )
    return done.stdout


def head(repo: Path) -> str | None:
    command = ["git", "rev-parse", "--verify", "-q", "HEAD"]
    done = subprocess.run(command, cwd=repo, env=git_env(), capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def write(repo: Path, files: dict) -> None:
    for name, content in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            (repo / name).write_bytes(content)
        else:
            (repo / name).write_text(content, encoding="utf-8")


def make_repo(tmp_path: Path, files: dict | None = None, without=()) -> Path:
    script_text()
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    write(repo, DEFAULT_FILES)
    for name in without:
        path = repo / name
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
    write(repo, files or {})
    (repo / "scripts").mkdir(exist_ok=True)
    shutil.copy2(SCRIPT, repo / "scripts" / "check_core_without_ee.py")
    git(repo, "add", "-A")
    write(repo, LATER)  # after the add, so these stay out of the index
    return repo


def run_check(repo, *arguments, cwd=None, env=None, tmp=None) -> subprocess.CompletedProcess:
    script_text()
    environment = {
        k: v for k, v in child_env().items() if k not in COLOUR and not k.startswith("PYTEST_")
    }
    environment.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", NO_COLOR="1")
    if tmp is not None:
        environment["TMPDIR"] = str(tmp)
    environment.update(env or {})
    script = repo / "scripts" / "check_core_without_ee.py"
    return subprocess.run(
        [sys.executable, str(script), *arguments],
        cwd=cwd if cwd is not None else repo.parent,
        env=environment,
        capture_output=True,
        text=True,
        timeout=180,
    )


def notices(stderr: str) -> list[str]:
    lines = ANSI.sub("", stderr).splitlines()
    return [line[len(NOTICE) :] for line in lines if line.startswith(NOTICE)]


def failed_ids(stdout: str) -> list[str]:
    lines = [
        line for line in ANSI.sub("", stdout).splitlines() if line.startswith(("FAILED ", "ERROR "))
    ]
    return [line.split(" ", 1)[1].split(" - ", 1)[0] for line in lines]


def copy_path(stderr: str) -> Path:
    for line in notices(stderr):
        match = re.fullmatch(r"copied \d+ tracked files to (.+)", line)
        if match:
            return Path(match.group(1))
    raise AssertionError(f"no copy notice in {stderr!r}")


def test_h01_the_tasks_own_sentence_fails_on_the_import_of_ee(tmp_path):
    result = run_check(make_repo(tmp_path, {"src/toypkg/__init__.py": "import ee\n"}))
    assert result.returncode == 1
    assert failed_ids(result.stdout) == ["tests/test_core.py::test_src_is_importable_from_the_copy"]
    assert "removed ee/ from the copy" in notices(result.stderr)


def test_h02_the_control_is_green_on_the_default_toy(tmp_path):
    result = run_check(make_repo(tmp_path))
    assert result.returncode == 0
    assert failed_ids(result.stdout) == []


def test_h03_the_checkout_is_not_written_to(tmp_path):
    repo = make_repo(tmp_path)

    def state():
        return head(repo), git(repo, "ls-files"), git(repo, *PORCELAIN)

    before = state()
    run_check(repo)
    assert state() == before
    assert head(repo) is None
    assert (repo / "ee" / "__init__.py").read_text() == "NOTHING = None\n"
    assert not (repo / "node_modules").is_symlink()
    assert (repo / "node_modules" / "marker.txt").read_text() == "m\n"


def test_h04_the_copy_is_removed_when_the_run_ends(tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    copy = copy_path(run_check(make_repo(tmp_path), tmp=scratch).stderr)
    assert copy.is_relative_to(scratch)
    assert copy.name.startswith("kroker-core-without-ee-")
    assert list(scratch.iterdir()) == []


def test_h05_the_working_tree_content_is_copied_not_the_index_or_head(tmp_path):
    repo = make_repo(tmp_path)
    git(repo, "-c", "user.name=toy", "-c", "user.email=toy@toy", "commit", "-q", "-m", "toy")
    assert git(repo, "show", "HEAD:modified.txt") == "index\n"
    assert run_check(repo).returncode == 0


def test_h06_node_modules_is_a_link_to_the_checkouts_directory(tmp_path):
    result = run_check(make_repo(tmp_path))
    assert result.returncode == 0
    assert "linked node_modules from the checkout" in notices(result.stderr)


def test_h07_the_command_is_the_tasks_own_and_the_interpreter_is_the_callers(tmp_path):
    text = (
        "import sys\n\n\n"
        "def test_the_command_is_the_tasks_own():\n"
        "    assert sys.argv[1:] == ['-q']\n\n\n"
        "def test_the_interpreter_is_the_callers():\n"
        f"    assert sys.executable == {sys.executable!r}\n"
    )
    result = run_check(make_repo(tmp_path, {"tests/test_argv.py": text}))
    assert result.returncode == 0
    assert failed_ids(result.stdout) == []


def test_h08_the_copys_src_is_importable_ahead_of_the_callers_pythonpath(tmp_path):
    caller = tmp_path / "caller"
    caller.mkdir()
    text = (
        "import sys\nfrom pathlib import Path\n\n\n"
        "def test_src_precedes_the_caller():\n"
        "    src = str(Path.cwd() / 'src')\n"
        f"    caller = {str(caller)!r}\n"
        "    assert caller in sys.path\n"
        "    assert sys.path.index(src) < sys.path.index(caller)\n"
    )
    repo = make_repo(tmp_path, {"tests/test_path.py": text})
    result = run_check(repo, env={"PYTHONPATH": str(caller)})
    assert result.returncode == 0
    assert failed_ids(result.stdout) == []


def test_h09_the_environment_is_passed_through(tmp_path):
    text = (
        "import os\n\n\n"
        "def test_the_environment_is_passed_through():\n"
        "    assert os.environ['KROKER_T028_PROBE'] == 'sentinel'\n"
    )
    repo = make_repo(tmp_path, {"tests/test_env.py": text})
    assert run_check(repo, env={"KROKER_T028_PROBE": "sentinel"}).returncode == 0


def test_h10_a_failing_test_gives_pytests_status_one(tmp_path):
    files = {"tests/test_fails.py": "def test_fails():\n    assert 1 == 2\n"}
    result = run_check(make_repo(tmp_path, files))
    assert result.returncode == 1
    assert failed_ids(result.stdout) == ["tests/test_fails.py::test_fails"]
    assert notices(result.stderr)[-1] == "pytest exited with status 1"


def test_h11_a_collection_error_gives_pytests_status_two(tmp_path):
    files = {"tests/test_broken.py": "def test_broken(:\n"}
    result = run_check(make_repo(tmp_path, files))
    assert result.returncode == 2
    assert failed_ids(result.stdout) == ["tests/test_broken.py"]
    assert notices(result.stderr)[-1] == "pytest exited with status 2"


def test_h12_nothing_collected_gives_pytests_status_five(tmp_path):
    result = run_check(make_repo(tmp_path, without=("tests",)))
    assert result.returncode == 5
    assert notices(result.stderr)[-1] == "pytest exited with status 5"


def test_h13_the_notices_are_exact_and_stdout_holds_no_notice(tmp_path):
    repo = make_repo(tmp_path)
    result = run_check(repo)
    count = len(git(repo, "ls-files").splitlines())
    copy = copy_path(result.stderr)
    assert notices(result.stderr) == [
        f"copied {count} tracked files to {copy}",
        "removed ee/ from the copy",
        "linked node_modules from the checkout",
        "made one commit in the copy",
        f"running {sys.executable} -m pytest -q",
        "pytest exited with status 0",
    ]
    assert not any(line.startswith(NOTICE) for line in result.stdout.splitlines())
    assert all(line.startswith(NOTICE) for line in result.stderr.splitlines())


@needs_utf8_names
def test_h14_names_and_modes_survive_the_copy(tmp_path):
    repo = make_repo(tmp_path)
    text = (
        "import os\nfrom pathlib import Path\n\nROOT = Path.cwd()\n\n\n"
        "def test_names_and_modes_survive():\n"
        "    names = ROOT / 'd\\u00e9cor' / '\\u00e9.txt'\n"
        "    assert names.read_text(encoding='utf-8') == '\\u00e9\\n'\n"
        "    assert (ROOT / 'a \"b\" c.txt').read_text() == 'q\\n'\n"
        "    assert (ROOT / 'blob.bin').read_bytes() == b'\\xff\\x00\\xfe'\n"
        "    assert os.access(ROOT / 'bin.sh', os.X_OK)\n"
    )
    write(repo, {"décor/é.txt": "é\n", 'a "b" c.txt': "q\n", "blob.bin": b"\xff\x00\xfe"})
    write(repo, {"bin.sh": "#!/bin/sh\n", "tests/test_names.py": text})
    os.chmod(repo / "bin.sh", 0o755)
    git(repo, "add", "-A")
    assert run_check(repo).returncode == 0


def test_h15_a_tracked_symlink_is_a_symlink_in_the_copy(tmp_path):
    repo = make_repo(tmp_path)
    os.symlink("modified.txt", repo / "link.txt")
    git(repo, "add", "-A")
    text = (
        "import os\nfrom pathlib import Path\n\nROOT = Path.cwd()\n\n\n"
        "def test_the_link_is_a_link():\n"
        "    assert os.readlink(ROOT / 'link.txt') == 'modified.txt'\n"
        "    assert (ROOT / 'link.txt').read_text() == 'working tree\\n'\n"
    )
    write(repo, {"tests/test_links.py": text})
    git(repo, "add", "-A")
    assert run_check(repo).returncode == 0


def test_h16_the_run_from_the_checkouts_root_as_ci_runs_it(tmp_path):
    repo = make_repo(tmp_path)
    assert run_check(repo, cwd=repo).returncode == 0


# The chaos block (contract Part F, T17-T37): the check against hostile checkouts and callers.
import shlex  # here, because no line above the block may change


def test_c01_ee_as_a_file_is_removed_from_the_copy(tmp_path):
    repo = make_repo(tmp_path, {"ee": "not a package\n"}, without=("ee",))
    result = run_check(repo)
    assert result.returncode == 0
    assert "removed ee/ from the copy" in notices(result.stderr)
    assert (repo / "ee").read_text() == "not a package\n"


def test_c02_ee_as_a_symlink_to_outside_is_removed_and_never_followed(tmp_path):
    outside = tmp_path / "outside"
    write(outside, {"kept.txt": "kept\n"})
    repo = make_repo(tmp_path, without=("ee",))
    os.symlink(outside, repo / "ee")
    git(repo, "add", "-A")
    result = run_check(repo)
    assert result.returncode == 0
    assert [path.name for path in outside.iterdir()] == ["kept.txt"]
    assert (outside / "kept.txt").read_text() == "kept\n"
    assert os.readlink(repo / "ee") == str(outside)


def test_c03_an_absent_ee_is_a_notice_not_an_error(tmp_path):
    result = run_check(make_repo(tmp_path, without=("ee",)))
    assert result.returncode == 0
    assert "ee/ is not in the copy; nothing to remove" in notices(result.stderr)


def test_c04_a_tracked_path_missing_from_the_working_tree_is_an_error(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "modified.txt").unlink()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    result = run_check(repo, tmp=scratch)
    assert result.returncode == 6
    message = "error: tracked path is missing from the working tree: modified.txt"
    assert notices(result.stderr) == [message]
    assert result.stdout == ""
    assert list(scratch.iterdir()) == []


def test_c05_a_tracked_path_that_became_a_directory_is_an_error(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "modified.txt").unlink()
    (repo / "modified.txt").mkdir()
    result = run_check(repo)
    assert result.returncode == 6
    message = "error: tracked path is not a regular file or a symlink: modified.txt"
    assert notices(result.stderr) == [message]
    assert result.stdout == ""


def test_c06_a_checkout_that_is_no_git_repository_is_an_error(tmp_path):
    repo = make_repo(tmp_path)
    shutil.rmtree(repo / ".git")
    result = run_check(repo)
    assert result.returncode == 6
    assert result.stdout == ""
    (message,) = notices(result.stderr)
    reason = f"error: cannot list the tracked files in {repo}: fatal: not a git repository"
    assert message.startswith(reason), message


def test_c07_a_checkout_without_node_modules_gets_a_notice(tmp_path):
    repo = make_repo(tmp_path, {"tests/test_core.py": SMALL_TEST})
    shutil.rmtree(repo / "node_modules")
    result = run_check(repo)
    assert result.returncode == 0
    message = "node_modules/ not linked: the checkout has no such directory"
    assert message in notices(result.stderr)


def test_c08_a_node_modules_that_is_a_file_is_not_linked(tmp_path):
    repo = make_repo(tmp_path, {"tests/test_core.py": SMALL_TEST})
    shutil.rmtree(repo / "node_modules")
    write(repo, {"node_modules": "not a directory\n"})
    result = run_check(repo)
    assert result.returncode == 0
    message = "node_modules/ not linked: the checkout has no such directory"
    assert message in notices(result.stderr)


def test_c09_a_hostile_git_configuration_does_not_reach_the_copys_commit(tmp_path):
    repo = make_repo(tmp_path)
    sentinel, hooks, home = tmp_path / "sentinel", tmp_path / "hooks", tmp_path / "home"
    home.mkdir()
    hook = f"#!/bin/sh\necho ran >> {shlex.quote(str(sentinel))}\necho HOOK RAN >&2\nexit 1\n"
    write(hooks, {"pre-commit": hook})
    os.chmod(hooks / "pre-commit", 0o755)
    config = tmp_path / "hostile.gitconfig"
    config.write_text(f'[commit]\n\tgpgsign = true\n[core]\n\thooksPath = "{hooks}"\n')
    env = {"GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_SYSTEM": str(config), "HOME": str(home)}
    result = run_check(repo, env=env)
    assert result.returncode == 0
    assert not sentinel.exists()
    assert "HOOK" not in result.stderr


def test_c10_repository_variables_never_lead_back_to_the_checkout(tmp_path):
    repo = make_repo(tmp_path)

    def state():
        return head(repo), git(repo, "ls-files"), git(repo, *PORCELAIN)

    before = state()
    env = {
        "GIT_DIR": str(repo / ".git"),
        "GIT_WORK_TREE": str(repo),
        "GIT_INDEX_FILE": str(repo / ".git/index"),
    }
    assert head(repo) is None
    result = run_check(repo, env=env)
    assert head(repo) is None
    assert state() == before
    assert result.returncode == 0
    assert "made one commit in the copy" in notices(result.stderr)


def test_c11_names_spelled_like_ee_are_not_touched(tmp_path):
    names = ("ee.py", "ee2/__init__.py", "eel/__init__.py", "src/toypkg/ee/__init__.py")
    text = (
        "from pathlib import Path\n\n\n"
        "def test_the_four_names_are_there():\n"
        f"    for name in {names!r}:\n"
        "        assert (Path.cwd() / name).is_file(), name\n"
    )
    files = dict.fromkeys(names, "") | {"ee.py": "x = 1\n", "tests/test_names.py": text}
    assert run_check(make_repo(tmp_path, files)).returncode == 0


def test_c12_a_copy_holding_read_only_directories_is_still_removed(tmp_path):
    text = (
        "from pathlib import Path\n\n\n"
        "def test_leaves_read_only_directories():\n"
        "    inner = Path.cwd() / 'ro' / 'inner'\n"
        "    inner.mkdir(parents=True)\n"
        "    (inner / 'f.txt').write_text('f')\n"
        "    inner.chmod(0o500)\n"
        "    inner.parent.chmod(0o500)\n"
    )
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    result = run_check(make_repo(tmp_path, {"tests/test_ro.py": text}), tmp=scratch)
    assert result.returncode == 0
    assert list(scratch.iterdir()) == []


def test_c13_an_argument_is_refused_before_anything_is_made(tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    result = run_check(make_repo(tmp_path), "--help", tmp=scratch)
    assert result.returncode == 6
    assert result.stderr == (
        NOTICE + "error: this command takes no arguments\n"
        "usage: python scripts/check_core_without_ee.py\n"
    )
    assert result.stdout == ""
    assert list(scratch.iterdir()) == []


@needs_utf8_names
def test_c14_a_temporary_directory_with_a_space_and_an_accent_works(tmp_path):
    scratch = tmp_path / "tem p dir é"
    scratch.mkdir()
    result = run_check(make_repo(tmp_path), tmp=scratch)
    assert result.returncode == 0
    assert copy_path(result.stderr).is_relative_to(scratch)


def test_c15_the_repositorys_own_pytest_configuration_applies_in_the_copy(tmp_path):
    files = {
        "pyproject.toml": "[tool.pytest.ini_options]\naddopts = \"-m 'not slow'\"\n",
        "tests/test_slow.py": (
            "import pytest\n\n\n@pytest.mark.slow\ndef test_slow_fails():\n    assert False\n"
        ),
    }
    assert run_check(make_repo(tmp_path, files)).returncode == 0


def test_c16_the_callers_pytest_addopts_reach_the_inner_run(tmp_path):
    result = run_check(make_repo(tmp_path), env={"PYTEST_ADDOPTS": "-k no_such_test"})
    assert result.returncode == 5
    assert notices(result.stderr)[-1] == "pytest exited with status 5"


def test_c17_a_lazy_import_of_ee_that_no_test_calls_is_not_caught(tmp_path):
    files = {"src/toypkg/__init__.py": "VALUE = 1\n\n\ndef later():\n    import ee\n"}
    assert run_check(make_repo(tmp_path, files)).returncode == 0


def test_c18_nothing_is_installed(tmp_path):
    repo = make_repo(tmp_path)
    sentinel, shims = tmp_path / "sentinel", tmp_path / "shims"
    names = ("pip", "pip3", "npm", "npx", "uv")
    for name in names:
        shim = f"#!/bin/sh\necho {name} >> {shlex.quote(str(sentinel))}\nexit 99\n"
        write(shims, {name: shim})
        os.chmod(shims / name, 0o755)
    path = os.pathsep.join([str(shims), os.environ["PATH"]])
    assert [shutil.which(name, path=path) for name in names] == [str(shims / n) for n in names]
    result = run_check(repo, env={"PATH": path})
    assert result.returncode == 0
    assert not sentinel.exists()


def test_c19_a_file_tracked_although_ignored_is_in_the_copys_commit(tmp_path):
    text = (
        "import subprocess\n\n\n"
        "def test_the_ignored_but_tracked_file_is_committed():\n"
        "    command = ['git', 'show', 'HEAD:ignored-but-tracked.txt']\n"
        "    shown = subprocess.run(command, capture_output=True, text=True, check=True)\n"
        "    assert shown.stdout == 't\\n'\n"
    )
    files = {
        ".gitignore": "node_modules/\nuntracked.txt\nignored-but-tracked.txt\n",
        "ignored-but-tracked.txt": "t\n",
        "tests/test_ignored.py": text,
    }
    repo = make_repo(tmp_path, files)
    git(repo, "add", "-f", "ignored-but-tracked.txt")
    assert run_check(repo).returncode == 0


def test_c20_the_copy_is_removed_after_a_failing_run(tmp_path):
    files = {"tests/test_fails.py": "def test_fails():\n    assert 1 == 2\n"}
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    result = run_check(make_repo(tmp_path, files), tmp=scratch)
    assert result.returncode == 1
    assert list(scratch.iterdir()) == []


def test_c21_a_git_worktree_whose_dot_git_is_a_file_works(tmp_path):
    # SMALL_TEST: a worktree has no ignored node_modules/, which CORE_TEST requires.
    repo = make_repo(tmp_path, {"tests/test_core.py": SMALL_TEST})
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=toy", "-c", "user.email=toy@toy", "commit", "-q", "-m", "toy")
    worktree = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", str(worktree))
    assert (worktree / ".git").is_file()
    assert run_check(worktree).returncode == 0


def test_h17_the_toys_git_commands_do_not_follow_the_callers_repository_variables(
    tmp_path, monkeypatch
):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    victim = tmp_path / "victim"
    victim.mkdir()

    def victim_git(*arguments):
        done = subprocess.run(
            ["git", *arguments], cwd=victim, env=clean, capture_output=True, text=True, check=True
        )
        return done.stdout

    subprocess.run(["git", "init", "-q"], cwd=victim, env=clean, check=True)
    (victim / "victim.txt").write_text("v\n")
    victim_git("add", "-A")
    victim_git("-c", "user.name=v", "-c", "user.email=v@v", "commit", "-q", "-m", "v")

    def state():
        return (
            victim_git("rev-parse", "HEAD"),
            victim_git("ls-files"),
            victim_git("status", "--porcelain", "--untracked-files=all"),
        )

    before = state()
    monkeypatch.setenv("GIT_DIR", str(victim / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(victim))
    monkeypatch.setenv("GIT_INDEX_FILE", str(victim / ".git" / "index"))
    toys = tmp_path / "toys"
    toys.mkdir()
    toy = make_repo(toys)
    assert head(toy) is None
    assert "modified.txt" in git(toy, "ls-files").splitlines()
    assert "victim.txt" not in git(toy, "ls-files").splitlines()
    assert state() == before


# The chaos block, addendum 1: what the first mutation run found unpinned.
import hashlib  # here, because no line above the block may change
import stat

# The toy test of c25, verbatim; its NAMES line is joined from two literals for the line length.
ENV_GIT_TEST = (
    r"""import os
import subprocess

NAMES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR","""
    r""" "GIT_NAMESPACE", "GIT_ALTERNATE_OBJECT_DIRECTORIES", """
    r""""GIT_CEILING_DIRECTORIES", "GIT_PREFIX")


def git(*arguments):
    return subprocess.run(["git", *arguments], capture_output=True, text=True, check=True).stdout


def test_no_repository_variable_reaches_pytest():
    assert sorted(name for name in NAMES if name in os.environ) == []


def test_git_writes_in_the_copy_only():
    with open("later.txt", "w") as handle:
        handle.write("later\n")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "later")
    assert git("rev-list", "--count", "HEAD").strip() == "2"
"""
)


def tree_digest(root: Path) -> str:
    """Every path under `root`: its name, its mode, and its link target or its bytes."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(f"{path.relative_to(root)}\0{path.lstat().st_mode}\0".encode())
        if path.is_symlink():
            digest.update(os.readlink(path).encode())
        elif path.is_file():
            digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def test_c22_a_repository_that_tracks_nothing_still_gets_its_commit(tmp_path):
    toy = tmp_path / "empty"
    (toy / "scripts").mkdir(parents=True)
    shutil.copy2(SCRIPT, toy / "scripts" / "check_core_without_ee.py")
    git(toy, "init", "-q")
    result = run_check(toy)
    assert result.returncode == 5
    assert notices(result.stderr) == [
        f"copied 0 tracked files to {copy_path(result.stderr)}",
        "ee/ is not in the copy; nothing to remove",
        "node_modules/ not linked: the checkout has no such directory",
        "made one commit in the copy",
        f"running {sys.executable} -m pytest -q",
        "pytest exited with status 5",
    ]


def test_c23_a_configured_template_does_not_reach_the_copy(tmp_path):
    hooks, home, template = tmp_path / "hooks", tmp_path / "home", tmp_path / "template"
    home.mkdir()
    write(template, {"kroker-sentinel": "s\n"})
    (template / "hooks").mkdir()
    sentinel = shlex.quote(str(tmp_path / "sentinel"))
    write(hooks, {"pre-commit": f"#!/bin/sh\necho ran >> {sentinel}\necho HOOK RAN >&2\nexit 1\n"})
    os.chmod(hooks / "pre-commit", 0o755)
    text = (
        f'[commit]\n\tgpgsign = true\n[core]\n\thooksPath = "{hooks}"\n'
        f'[init]\n\ttemplateDir = "{template}"\n'
    )
    write(home, {".gitconfig": text})
    write(tmp_path, {"hostile.gitconfig": text})
    config = str(tmp_path / "hostile.gitconfig")
    toy = (
        "from pathlib import Path\n\n\n"
        "def test_nothing_of_a_template_reaches_the_copy():\n"
        "    assert not (Path.cwd() / '.git' / 'kroker-sentinel').exists()\n"
    )
    repo = make_repo(tmp_path, {"tests/test_template.py": toy})
    env = {"GIT_CONFIG_GLOBAL": config, "GIT_CONFIG_SYSTEM": config, "HOME": str(home)}
    assert run_check(repo, env=env).returncode == 0


def test_c24_the_copys_commit_is_the_scripts_own_on_main(tmp_path):
    toy = (
        "import subprocess\n\n\n"
        "def git(*arguments):\n"
        "    command = ['git', *arguments]\n"
        "    done = subprocess.run(command, capture_output=True, text=True, check=True)\n"
        "    return done.stdout\n\n\n"
        "def test_the_commit_is_the_scripts_own():\n"
        "    assert git('symbolic-ref', '--short', 'HEAD').strip() == 'main'\n"
        "    who = 'kroker-check|kroker-check@localhost'\n"
        "    assert git('log', '-1', '--format=%an|%ae|%cn|%ce').strip() == f'{who}|{who}'\n"
    )
    assert run_check(make_repo(tmp_path, {"tests/test_identity.py": toy})).returncode == 0


def test_c25_no_repository_variable_reaches_pytest_and_the_checkout_is_unwritten(tmp_path):
    repo = make_repo(tmp_path, {"tests/test_env_git.py": ENV_GIT_TEST})
    env = {
        "GIT_DIR": str(repo / ".git"),
        "GIT_WORK_TREE": str(repo),
        "GIT_INDEX_FILE": str(repo / ".git/index"),
        "GIT_OBJECT_DIRECTORY": str(repo / ".git/objects"),
        "GIT_COMMON_DIR": str(repo / ".git"),
        "GIT_NAMESPACE": "kroker-t028",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(repo / ".git/objects"),
        "GIT_CEILING_DIRECTORIES": str(repo),
        "GIT_PREFIX": "sub/",
    }
    before = tree_digest(repo)
    result = run_check(repo, env=env)
    after = tree_digest(repo)
    assert before == after
    assert result.returncode == 0


def test_c26_a_tracked_path_under_node_modules_stops_the_link(tmp_path):
    toy = (
        "from pathlib import Path\n\n\n"
        "def test_the_copy_holds_the_tracked_file_and_no_link():\n"
        "    modules = Path.cwd() / 'node_modules'\n"
        "    assert (modules / 'tracked.txt').read_text() == 't\\n'\n"
        "    assert not modules.is_symlink()\n"
    )
    # SMALL_TEST: CORE_TEST requires the link that this toy is meant to prevent.
    files = {"node_modules/tracked.txt": "t\n", "tests/test_nm.py": toy}
    repo = make_repo(tmp_path, files | {"tests/test_core.py": SMALL_TEST})
    git(repo, "add", "-f", "node_modules/tracked.txt")
    result = run_check(repo)
    assert result.returncode == 0
    message = "node_modules/ not linked: the copy already has that name"
    assert message in notices(result.stderr)


def test_c27_a_tracked_file_that_cannot_be_read_is_an_error_that_leaves_nothing(tmp_path):
    repo = make_repo(tmp_path)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    os.chmod(repo / "modified.txt", 0o000)
    try:
        result = run_check(repo, tmp=scratch)
    finally:
        os.chmod(repo / "modified.txt", 0o600)
    assert result.returncode == 6
    assert result.stdout == ""
    (message,) = notices(result.stderr)
    assert message.startswith("error: cannot copy the tracked tree: "), message
    assert list(scratch.iterdir()) == []


def test_c28_a_tmpdir_made_read_only_is_left_so_and_the_leftover_is_reported(tmp_path):
    toy = "import os\n\n\ndef test_locks_tmpdir():\n    os.chmod(os.environ['TMPDIR'], 0o500)\n"
    repo = make_repo(tmp_path, {"tests/test_lock.py": toy})
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    try:
        result = run_check(repo, tmp=scratch)
        mode = stat.S_IMODE(os.stat(scratch).st_mode)
    finally:
        os.chmod(scratch, 0o700)
    assert result.returncode == 0
    assert mode == 0o500
    assert notices(result.stderr)[-1].startswith("error: cannot remove the copy: ")
    (left,) = scratch.iterdir()
    left.rmdir()  # raises unless it is empty


def test_c29_a_link_inside_a_read_only_directory_is_never_followed(tmp_path):
    toy = (
        "import os\nfrom pathlib import Path\n\n\n"
        "def test_leaves_a_link_in_a_read_only_directory():\n"
        "    ro = Path.cwd() / 'ro'\n"
        "    ro.mkdir()\n"
        "    (ro / 'link').symlink_to(os.environ['KROKER_T028_TARGET'])\n"
        "    ro.chmod(0o500)\n"
    )
    repo = make_repo(tmp_path, {"tests/test_link.py": toy})
    outside, scratch = tmp_path / "outside", tmp_path / "scratch"
    outside.mkdir()
    scratch.mkdir()
    os.chmod(outside, 0o500)
    try:
        result = run_check(repo, env={"KROKER_T028_TARGET": str(outside)}, tmp=scratch)
        mode = stat.S_IMODE(os.stat(outside).st_mode)
    finally:
        os.chmod(outside, 0o700)
    assert result.returncode == 0
    assert mode == 0o500
    assert list(scratch.iterdir()) == []


def test_c30_no_git_on_the_path_is_the_scripts_own_error(tmp_path):
    repo = make_repo(tmp_path)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    result = run_check(repo, env={"PATH": ""}, tmp=scratch)
    line = (
        f"error: cannot list the tracked files in {repo}: "
        "[Errno 2] No such file or directory: 'git'"
    )
    assert result.returncode == 6
    assert result.stdout == ""
    assert result.stderr == f"{NOTICE}{line}\n"
    assert list(scratch.iterdir()) == []
