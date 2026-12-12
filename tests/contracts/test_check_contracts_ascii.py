"""The contracts wrapper's help where the locale is not UTF-8 (rulings 7 and 8; T030's sibling).

`scripts/check_contracts.py` writes its `--help` with argparse. Its description held two em
dashes until the fix of 27 Nov 2026 (commit `7f25bccc5f`) made it ASCII: before that fix, where
the locale was not UTF-8, the help could not be printed. The default tier runs under UTF-8 and
cannot see it. These tests now pin that the help stays ASCII: they run the wrapper as a command
under a locale that is not UTF-8, and prove that environment first, so that nothing passes
vacuously.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_contracts.py"

# R-09's order, copied from tests/contracts/test_check_contracts.py (R09_ORDER, T030's file).
R09_ORDER = (
    "install",
    "lint",
    "bundle",
    "examples",
    "scenarios",
    "permissions",
    "roles",
    "engine",
    "parity",
    "codegen",
    "oasdiff",
)
ASCII_NAMES = {"ascii", "ansi_x3.4-1968"}


def _ascii_env(cwd: Path) -> dict[str, str]:
    """This process's environment, moved to a locale that is not UTF-8.

    As T030's `_command` sets PATH (a directory holding neither npm nor node), plus LC_ALL=C,
    LANG=C and PYTHONUTF8=0; PYTHONIOENCODING is removed, since it would force an encoding.
    """
    env = {**os.environ, "LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "0"}
    env.pop("PYTHONIOENCODING", None)
    env["PATH"] = str(cwd / "no-bin")
    return env


def _child_encoding(cwd: Path) -> str:
    """The stdout encoding a Python child reports under `_ascii_env`, lower-cased."""
    result = subprocess.run(
        [sys.executable, "-c", "import sys; print(sys.stdout.encoding)"],
        cwd=cwd,
        env=_ascii_env(cwd),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().lower()


def test_h01_precondition_under_this_environment_a_child_writes_ascii(tmp_path):
    encoding = _child_encoding(tmp_path)
    assert encoding in ASCII_NAMES, (
        f"a Python child reports stdout encoding {encoding!r} under LC_ALL=C LANG=C "
        "PYTHONUTF8=0 with PYTHONIOENCODING removed; the help test needs an ASCII locale"
    )


def _wrapper_as_a_command(cwd: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """The wrapper run as a command, from `cwd`, under `_ascii_env`."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *arguments],
        cwd=cwd,
        env=_ascii_env(cwd),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_h02_as_a_command_the_help_is_ascii_and_silent_on_stderr_from_another_directory(tmp_path):
    encoding = _child_encoding(tmp_path)
    assert encoding in ASCII_NAMES, f"precondition: stdout encoding {encoding!r}, not ASCII"
    result = _wrapper_as_a_command(tmp_path, "--help")
    assert result.returncode == 0, result.stderr
    assert result.stderr == "", result.stderr
    assert result.stdout.isascii(), [c for c in result.stdout if not c.isascii()]
    missing = [name for name in R09_ORDER if name not in result.stdout]
    assert not missing, missing
    positions = [result.stdout.index(name) for name in R09_ORDER]
    assert positions == sorted(positions)


def test_h03_as_a_command_an_unknown_step_is_refused_in_ascii(tmp_path):
    encoding = _child_encoding(tmp_path)
    assert encoding in ASCII_NAMES, f"precondition: stdout encoding {encoding!r}, not ASCII"
    result = _wrapper_as_a_command(tmp_path, "--only", "no-such-step")
    assert result.returncode == 2, result.stderr
    assert "no such step: 'no-such-step'" in result.stderr, result.stderr
    assert result.stderr.isascii(), [c for c in result.stderr if not c.isascii()]
