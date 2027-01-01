"""027 T113 (stage BE-1), the mode of deploy/postgres/logins.sh: the chaos rows over the predicate.

The umask-0002 story, in three lines:
- a fresh checkout under umask 0002 writes deploy/postgres/logins.sh as 0775, not 0755;
- git tracks the file as 100755, so the mode a checkout writes follows the umask, not the repo;
- the predicate that test_h09 asserts owns the exec bit only: S_IMODE(mode) & 0o100 (the owner).

These rows pin that predicate on copies of the script under tmp_path, with the mode set per row.
They are guards: the predicate is the one the implementer is about to write, so they pass before
and after the change. Nothing here imports tests/platform/test_migrate.py, and nothing here reads
the repository's own on-disk mode (the checkout's mode is the umask's business, not the test's).
h09b owns the tracked intent instead: git's mode entry for the file, which no umask touches --
moved here from tests/platform/test_migrate.py, which sits at the 1000-line ceiling.
"""

from __future__ import annotations

import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "deploy" / "postgres" / "logins.sh"
OWNER_EXEC = 0o100
GROUP_OTHER_EXEC = 0o011


def owner_exec(path: Path) -> bool:
    """The predicate: the owner's exec bit, and no other bit of the mode."""
    return bool(stat.S_IMODE(path.stat().st_mode) & OWNER_EXEC)


def _copy_with_mode(tmp_path: Path, mode: int) -> Path:
    """A copy of the script under tmp_path, with exactly this mode. Only the copy is touched."""
    copy = tmp_path / "logins.sh"
    shutil.copy2(SCRIPT, copy)
    copy.chmod(mode)
    assert stat.S_IMODE(copy.stat().st_mode) == mode, oct(stat.S_IMODE(copy.stat().st_mode))
    return copy


@pytest.fixture
def copy_644(tmp_path: Path) -> Path:
    return _copy_with_mode(tmp_path, 0o644)


@pytest.fixture
def copy_775(tmp_path: Path) -> Path:
    return _copy_with_mode(tmp_path, 0o775)


@pytest.fixture
def copy_755(tmp_path: Path) -> Path:
    return _copy_with_mode(tmp_path, 0o755)


@pytest.fixture
def copy_600(tmp_path: Path) -> Path:
    return _copy_with_mode(tmp_path, 0o600)


def test_c01_a_script_without_the_owner_exec_bit_is_refused(copy_644: Path) -> None:
    assert not owner_exec(copy_644), oct(stat.S_IMODE(copy_644.stat().st_mode))


def test_c02_the_umask_0002_checkout_shape_0775_is_accepted(copy_775: Path) -> None:
    assert owner_exec(copy_775), oct(stat.S_IMODE(copy_775.stat().st_mode))


def test_c03_the_classic_checkout_shape_0755_is_accepted(copy_755: Path) -> None:
    assert owner_exec(copy_755), oct(stat.S_IMODE(copy_755.stat().st_mode))


def test_c04_a_0600_script_is_refused_and_has_no_group_or_other_exec_bit(copy_600: Path) -> None:
    """0600 is rw-------: no exec bit anywhere. The predicate refuses it on the owner bit; the
    documentation assertion pins that the mode also lacks the group and other exec bits, so a
    non-executable world stays refused by the mode as a whole, not by the owner bit alone."""
    mode = stat.S_IMODE(copy_600.stat().st_mode)
    assert not owner_exec(copy_600), oct(mode)
    assert mode & GROUP_OTHER_EXEC == 0, oct(mode)


def test_h09b_git_tracks_logins_sh_as_executable():
    """git tracks logins.sh as 100755: the exec bit is the repo's intent, not the umask's."""
    done = subprocess.run(
        ["git", "ls-files", "-s", "--", "deploy/postgres/logins.sh"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    # git's format: mode SP object SP stage TAB path (the mode is followed by a space, not a tab)
    assert re.fullmatch(r"100755 [0-9a-f]{40} 0\tdeploy/postgres/logins\.sh\n", done.stdout)
