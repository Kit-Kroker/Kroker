"""Fixtures of the qa slice's tests.

``standins`` puts stand-in programs on PATH for the collector tests (029):
they stand in for pytest, python, pip, sh, npm and the like, so a recorded
contract can be replayed without installing or running anything real. The
code under the verdict is controlled through a few environment variables.
"""

from __future__ import annotations

import os
import sys
import textwrap
from pathlib import Path

import pytest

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
