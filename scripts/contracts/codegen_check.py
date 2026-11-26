"""The drift step: regenerate everything the contract generates, then ask git what moved (T023).

The regenerate steps run in place, so the working tree holds fresh output when git
is asked. Drift is measured against the git index: a generated path is drift when
it differs from the index or is not in the index at all. A file that is not in the
index counts whether or not git ignores it, so that no ignore rule can hide
generated output; the one exception is a file inside a ``__pycache__`` directory,
because the regenerate steps leave bytecode caches in place and never write one.
The index rule matters because ``git diff`` says nothing about untracked files, and
generated code is not committed until T074: until then the step reports every
generated file as ``?`` and exits 1.

The CLI and the step wrapper live in :mod:`scripts.contracts.codegen`.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

from scripts.contracts.codegen_common import REPO_ROOT, CodegenError

REGENERATE = ("python", "ts", "msw")
# The homes the regenerate steps write into, relative to the repository root.
GENERATED = ("src/kroker_api", "interfaces/dashboard/frontend/src/api/generated")
DRIFT_HEADER = (
    "check codegen: drift — these generated paths differ from the index (? = not in the index):"
)


def _git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run one git command in `root`; the caller judges its exit status."""
    try:
        return subprocess.run(
            ["git", "-C", str(root), *arguments], capture_output=True, text=True, check=False
        )
    except OSError as error:
        raise CodegenError(f"could not run git: {error}") from error


def _failed(run: subprocess.CompletedProcess[str], root: Path) -> CodegenError:
    """The error for a git command that exited with anything but 0 or 1.

    git prints the cause first and any hint after it, so the first line is quoted.
    """
    lines = run.stderr.strip().splitlines()
    detail = lines[0] if lines else f"exit {run.returncode}"
    return CodegenError(f"git {run.args[3]} failed in {root}: {detail}")


def check(
    steps: Mapping[str, Callable[[], int]],
    root: Path = REPO_ROOT,
    generated: tuple[str, ...] = GENERATED,
) -> int:
    """Run each regenerate step once, then fail on any drift under `generated` in `root`.

    Returns the step's exit status: 0 when the index holds exactly what the steps
    wrote, 1 for drift (the drifted paths go to stderr), or the status a step
    stopped with. A step that raises passes its error on; a git command that fails
    is a ``CodegenError``.
    """
    for step in steps.values():
        status = step()
        if status:
            return status
    untracked = _git(root, "ls-files", "--others", "--", *generated)
    changed = _git(root, "diff", "--exit-code", "--name-status", "--no-renames", "--", *generated)
    for run in (untracked, changed):
        if run.returncode not in (0, 1):
            raise _failed(run, root)
    # `--name-status` prints `<letter><tab><path>`; a path that is not in the index gets `?`.
    # An untracked path counts whether or not git ignores it, so that no ignore rule can
    # hide generated output. The one exception is a file inside a `__pycache__` directory:
    # the regenerate steps leave bytecode caches in place (`sync`) and never write one.
    # That goes for the untracked list only; a tracked file that moved is drift wherever
    # it lies.
    new = [
        f"?\t{path}"
        for path in untracked.stdout.splitlines()
        if "__pycache__" not in Path(path).parts
    ]
    drifted = changed.stdout.splitlines() + new
    drifted.sort(key=lambda line: line.split("\t", 1)[-1])
    if drifted:
        print(DRIFT_HEADER, file=sys.stderr)
        print("\n".join(drifted), file=sys.stderr)
        return 1
    print(f"check codegen ok: no drift in {', '.join(generated)}")
    return 0
