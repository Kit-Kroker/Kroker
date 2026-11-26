"""Run the fast pytest tier on the core without `ee/`.

The tracked tree (`git ls-files`, taken from the working tree) is copied to a
temporary directory, `ee/` is deleted there, the copy is made a checkout of
one commit with the checkout's `node_modules/` linked in, and
`python -m pytest -q` runs in the copy. The exit status is pytest's own; 6 is
this script's own error. Nothing is written to the checkout.

Two limits are on purpose. A lazy import of `ee` that no test exercises is
not caught: only what the tier runs is proven. Nothing is installed: a
dependency the copy lacks fails there.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[1]
NOTICE = "check_core_without_ee: "
COPY_PREFIX = "kroker-core-without-ee-"
OWN_ERROR = 6
# What says where a repository is. A git hook's environment holds these, and
# with them the copy's `git add` and `git commit` land in the checkout.
REPOSITORY_VARIABLES = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_COMMON_DIR",
    "GIT_NAMESPACE",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_CEILING_DIRECTORIES",
    "GIT_PREFIX",
)
# All the configuration the copy's git commands get: an identity, no signature, no hook.
GIT_OPTIONS = (
    "-c",
    "user.name=kroker-check",
    "-c",
    "user.email=kroker-check@localhost",
    "-c",
    "commit.gpgsign=false",
    "-c",
    f"core.hooksPath={os.devnull}",
    "-c",
    "init.defaultBranch=main",
)


class _Failure(Exception):
    """One of this script's own errors: one line on stderr, status 6."""


def fail(message: str) -> NoReturn:
    raise _Failure(message)


def notice(message: str) -> None:
    print(f"{NOTICE}{message}", file=sys.stderr)


def error(message: str) -> None:
    notice(f"error: {message}")


def decoded(data: bytes) -> str:
    return data.decode("utf-8", errors="surrogateescape")


def git_reason(done: subprocess.CompletedProcess[bytes]) -> str:
    """What git said -- its last `fatal:` line, since hints and a boundary note may follow it --
    or its status when it said nothing."""
    for output in (done.stderr, done.stdout):
        lines = [line.strip() for line in decoded(output).splitlines() if line.strip()]
        if lines:
            return ([line for line in lines if line.startswith("fatal:")] or lines)[-1]
    return f"git exited with status {done.returncode}"


def tracked_paths() -> list[str]:
    """Every path `git ls-files` names in the checkout, in git's order. The caller's
    configuration is kept: a `GIT_DIR` of a hook's environment names the checkout."""
    try:
        done = subprocess.run(
            ["git", "ls-files", "-z"], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True
        )
    except OSError as failure:
        fail(f"cannot list the tracked files in {ROOT}: {failure}")
    if done.returncode != 0:
        fail(f"cannot list the tracked files in {ROOT}: {git_reason(done)}")
    return [decoded(name) for name in done.stdout.split(b"\0") if name]


def check_tracked_path(name: str) -> None:
    """A tracked path must be a regular file or a symlink in the working tree."""
    path = ROOT / name
    if path.is_symlink() or path.is_file():
        return
    if not path.exists():
        fail(f"tracked path is missing from the working tree: {name}")
    fail(f"tracked path is not a regular file or a symlink: {name}")


def copy_tree(names: list[str], copy: Path) -> None:
    """The working tree's content, not the index's and not `HEAD`'s. A symlink is
    made a symlink and never followed; a file keeps its mode."""
    for name in names:
        source, target = ROOT / name, copy / name
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_symlink():
                target.symlink_to(os.readlink(source))
            else:
                shutil.copy2(source, target)
        except OSError as failure:
            fail(f"cannot copy the tracked tree: {failure}")


def remove_ee(copy: Path) -> str:
    """Whatever sits at `ee` in the copy goes, unfollowed. Only that one name."""
    ee = copy / "ee"
    if ee.is_symlink() or ee.is_file():
        ee.unlink()
    elif ee.is_dir():
        shutil.rmtree(ee)
    else:
        return "ee/ is not in the copy; nothing to remove"
    return "removed ee/ from the copy"


def link_node_modules(copy: Path) -> str:
    """The checkout's `node_modules/` directory, linked into the copy under that one name."""
    modules, link = ROOT / "node_modules", copy / "node_modules"
    if not modules.is_dir():
        return "node_modules/ not linked: the checkout has no such directory"
    if link.exists() or link.is_symlink():
        return "node_modules/ not linked: the copy already has that name"
    try:
        link.symlink_to(modules)
    except OSError as failure:
        fail(f"cannot link node_modules: {failure}")
    return "linked node_modules from the checkout"


def git_in_copy(copy: Path, *arguments: str) -> None:
    """One of the copy's git commands: no `GIT_*` of the caller's and no configuration
    file, so that nothing names a repository but the copy's own."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
    done = subprocess.run(
        ["git", *GIT_OPTIONS, *arguments],
        cwd=copy,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
    )
    if done.returncode != 0:
        fail(f"git {arguments[0]} failed in the copy: {git_reason(done)}")


def commit_in(copy: Path) -> None:
    """The copy becomes a checkout of one commit, holding exactly what the copy holds."""
    git_in_copy(copy, "init", "-q")
    git_in_copy(copy, "add", "-A", "--force")
    git_in_copy(copy, "commit", "-q", "--allow-empty", "-m", "kroker: core without ee")
    notice("made one commit in the copy")


def run_pytest(copy: Path) -> int:
    """`python -m pytest -q` in the copy, under the caller's environment, with the copy
    first on `PYTHONPATH` so that the checkout's `src` is not what gets imported."""
    environment = {
        key: value for key, value in os.environ.items() if key not in REPOSITORY_VARIABLES
    }
    callers = os.environ.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(copy), str(copy / "src"), *([callers] if callers else [])]
    )
    notice(f"running {sys.executable} -m pytest -q")
    try:
        done = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=copy, env=environment)
    except OSError as failure:
        fail(f"cannot run pytest: {failure}")
    notice(f"pytest exited with status {done.returncode}")
    return done.returncode


def remove_copy(copy: Path) -> None:
    """The copy goes, however the run ended. A directory pytest left without write
    permission is made writable again and the call is repeated; nothing outside the
    copy is touched, and a symlink is never followed."""

    def writable_again(function: Callable[..., object], path: str, _error: BaseException) -> None:
        for directory in (path, os.path.dirname(path)):
            inside = os.path.commonpath([directory, str(copy)]) == str(copy)
            if inside and os.path.isdir(directory) and not os.path.islink(directory):
                os.chmod(directory, os.stat(directory).st_mode | stat.S_IRWXU)
        function(path)

    try:
        shutil.rmtree(copy, onexc=writable_again)
    except OSError as failure:
        error(f"cannot remove the copy: {failure}")


def check(names: list[str], copy: Path) -> int:
    """The check itself, in a copy that exists: what pytest's status is, is the answer."""
    copy_tree(names, copy)
    notice(f"copied {len(names)} tracked files to {copy}")
    notice(remove_ee(copy))
    notice(link_node_modules(copy))
    commit_in(copy)
    return run_pytest(copy)


def main(argv: list[str]) -> int:
    if argv:
        error("this command takes no arguments")
        print("usage: python scripts/check_core_without_ee.py", file=sys.stderr)
        return OWN_ERROR
    try:
        names = tracked_paths()
        for name in names:
            check_tracked_path(name)
    except _Failure as failure:
        error(str(failure))
        return OWN_ERROR
    try:
        copy = Path(tempfile.mkdtemp(prefix=COPY_PREFIX))
    except OSError as failure:
        error(f"cannot make the temporary directory: {failure}")
        return OWN_ERROR
    try:
        return check(names, copy)
    except _Failure as failure:
        error(str(failure))
        return OWN_ERROR
    finally:
        remove_copy(copy)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
