"""Compare the OpenAPI document a server EMITS with a plane's contract (R-07).

Usage: ``python scripts/contracts/diff_emitted.py <emitted> <plane>`` — for
example ``diff_emitted.py build/openapi.json ingest``. ``<emitted>`` is the
document the server serves, YAML or JSON; ``<plane>`` is one of the three
contract planes.

The contract is bundled first, through T014's bundler: it may be split over
many files, and ``oasdiff diff`` reports every ``$ref`` of a split document
as a change. The bundle goes to a temporary directory that is removed
afterwards. The two documents are then compared with the pinned ``oasdiff``
(T024), which fails on ANY difference — where ``oasdiff breaking``, the T024
gate, reports only what breaks a client.

Exit status: 0, the emitted document equals the contract; 1, it differs, and
the report is on stderr; 2, the step could not run. stdout is empty unless
the status is 0.
"""

from __future__ import annotations

import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

# Run as a script (`python scripts/contracts/diff_emitted.py`), the script's directory is on the
# path, not the repo root.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.contracts.bundle import PLANES, REPO_ROOT, BundleError, bundle
from scripts.contracts.oasdiff import TIMEOUT_SECONDS, OasdiffError, binary

STEP = "diff_emitted"
USAGE = "usage: diff_emitted.py <emitted> <plane> — planes: " + ", ".join(PLANES)


def _arguments(argv: Sequence[str]) -> tuple[str, str]:
    """Read the command line after the script's name: the emitted document and the plane."""
    given: str | None = None
    plane: str | None = None
    for argument in argv:
        if argument.startswith("-"):
            raise OasdiffError(f"unknown option: {argument}")
        if given is None:
            given = argument
        elif plane is None:
            if argument not in PLANES:
                raise OasdiffError(f"no such plane: {argument}")
            plane = argument
        else:
            raise OasdiffError(f"unexpected argument: {argument}")
    if given is None:
        raise OasdiffError("an emitted document and a plane are needed")
    if plane is None:
        raise OasdiffError(f"a plane is needed after {given}")
    return given, plane


def _readable(given: str) -> Path:
    """The emitted document, resolved against the working directory; else the error."""
    path = Path(given).resolve()
    try:
        mode = path.stat().st_mode
    except OSError as error:
        raise OasdiffError(f"could not read {given}: {error.strerror or error}") from error
    if not stat.S_ISREG(mode):
        raise OasdiffError(f"could not read {given}: not a regular file")
    return path


def _run(command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    """Run `command` in `root` and capture its output as text."""
    return subprocess.run(
        command,
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=TIMEOUT_SECONDS,
    )


def compare(
    tool: str | Path, contract: Path, emitted: Path, *, root: Path = REPO_ROOT
) -> tuple[bool, str]:
    """Compare `emitted` (the revision) with `contract` (the base) using ``oasdiff diff``.

    Returns whether the documents differ and the tool's report. The tool
    exits 0 on a difference unless told to fail on one, so it always is.
    """
    command = [str(tool), "diff", "--fail-on-diff", str(contract), str(emitted)]
    try:
        run = _run(command, root)
    except subprocess.TimeoutExpired as error:
        raise OasdiffError(f"oasdiff timed out after {TIMEOUT_SECONDS}s: {emitted}") from error
    except OSError as error:
        raise OasdiffError(f"could not run {tool}: {error}") from error
    if run.returncode == 0:
        # The tool prints `{}` for "no difference"; that is not a report.
        return False, ""
    if run.returncode == 1:
        return True, run.stdout.rstrip()
    detail = run.stderr.strip() or run.stdout.strip()
    raise OasdiffError(f"oasdiff failed for {emitted} (exit {run.returncode}): {detail}")


def _bundle(
    bundler: Callable[[Path, Path], Path] | None, contract: Path, held: Path, plane: str
) -> Path:
    """The contract as one document, written into `held`; the error when it cannot be."""
    try:
        return (bundler or bundle)(contract, held / f"{plane}.yaml")
    except BundleError as error:
        raise OasdiffError(f"could not bundle api/{plane}/openapi.yaml: {error}") from error


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path = REPO_ROOT,
    tool: str | Path | None = None,
    bundler: Callable[[Path, Path], Path] | None = None,
) -> int:
    """The step; the module docstring says what its exit status means."""
    try:
        given, plane = _arguments(sys.argv[1:] if argv is None else argv)
    except OasdiffError as error:
        print(f"{USAGE}; {error}", file=sys.stderr)
        return 2
    contract = root / "api" / plane / "openapi.yaml"
    try:
        emitted = _readable(given)
        if not contract.is_file():
            raise OasdiffError(f"api/{plane}/openapi.yaml is missing in {root}")
        program = tool if tool is not None else binary()
        try:
            held = tempfile.TemporaryDirectory(
                prefix="kroker-diff-emitted-", ignore_cleanup_errors=True
            )
        except OSError as error:
            raise OasdiffError(f"could not create a temporary directory: {error}") from error
        # stdout is held back: it stays empty unless the status is 0.
        with held:
            one = _bundle(bundler, contract, Path(held.name), plane)
            different, report = compare(program, one, emitted, root=root)
    except OasdiffError as error:
        print(f"check {STEP}: error: {error}", file=sys.stderr)
        return 2
    if different:
        print(f"check {STEP}: {given} differs from api/{plane}/openapi.yaml", file=sys.stderr)
        if report:
            print(report, file=sys.stderr)
        return 1
    print(f"{STEP} {plane}: api/{plane}/openapi.yaml -> {given}")
    print(f"check {STEP} ok: {given} equals the {plane} contract")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
