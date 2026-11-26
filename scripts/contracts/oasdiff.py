"""The breaking-change gate on Kroker's contract (T024): the pinned ``oasdiff``.

The contract is three OpenAPI documents, ``api/<plane>/openapi.yaml``. Until it
is released (the tag ``api-v1.0.0`` does not exist) a breaking change is
reported and the step passes; once the tag exists, a breaking change fails the
step. The mode follows the tag alone: ``--base REF`` changes the document the
working tree is compared with, never the gate.

The tool is not installed by a package manager. The script downloads one
pinned release archive, checks its SHA-256 and keeps the program, and nothing
else, under ``.cache/oasdiff/<VERSION>/``. A checksum mismatch is an error,
never a skip: a download that differs from the pin is not the reviewed tool.

``main`` returns 0 when the step ran and the gate did not trip, 1 for breaking
changes against the tag (the convention of ``git diff --exit-code``) and 2 when
the step could not run: a bad argument, a failed download, a checksum mismatch,
an unsupported machine, a git or an oasdiff failure. stdout is empty unless the
status is 0.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.request import urlopen

# Run as a script (`python scripts/contracts/oasdiff.py`), the script's directory is on the
# path, not the repo root.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.contracts.bundle import PLANES, REPO_ROOT

VERSION = "1.41.0"
TAG = "api-v1.0.0"
RELEASES = "https://github.com/oasdiff/oasdiff/releases/download"
CACHE_DIR = REPO_ROOT / ".cache" / "oasdiff"
DOWNLOAD_TIMEOUT = 120  # seconds, one download
TIMEOUT_SECONDS = 120  # seconds, one run of oasdiff or of git
GIT = "git"
USAGE = "usage: oasdiff.py [--base REF] [<plane>...] — planes: " + ", ".join(PLANES)


class OasdiffError(RuntimeError):
    """A failure the step reports; the message is what it prints."""


@dataclass(frozen=True)
class Build:
    """One release archive, its SHA-256 and the program inside it."""

    archive: str
    sha256: str
    executable: str = "oasdiff"


# macOS has one archive for both machines.
_DARWIN = Build(
    "oasdiff_1.41.0_darwin_all.tar.gz",
    "0452671a98a290ab7c5e49b274fdc77b34c5cdb595b4305cfdb64ae011f7f1ee",
)

# The pin: each digest is the one the release publishes in checksums-1.41.0.txt for that archive.
BUILDS: dict[tuple[str, str], Build] = {
    ("linux", "amd64"): Build(
        "oasdiff_1.41.0_linux_amd64.tar.gz",
        "96365453163118e6503eb71742643d9ee67f91aedbaadd1a1ce9c6213e3b71c7",
    ),
    ("linux", "arm64"): Build(
        "oasdiff_1.41.0_linux_arm64.tar.gz",
        "8d4b8ddd467440885675db918e229ab8db330111c6428eb864e7eb766a7f4071",
    ),
    ("darwin", "amd64"): _DARWIN,
    ("darwin", "arm64"): _DARWIN,
    ("windows", "amd64"): Build(
        "oasdiff_1.41.0_windows_amd64.tar.gz",
        "dcacaa482ba2e5a783c7e5c7682a96e1d0d65180a897fc66f13e66dc814a7a83",
        "oasdiff.exe",
    ),
    ("windows", "arm64"): Build(
        "oasdiff_1.41.0_windows_arm64.tar.gz",
        "3f09d256bf3344b0afafef1e7955c235326f6980055d11867702d97f24559a1b",
        "oasdiff.exe",
    ),
}

# The machine names the release has, under every name Python reports them.
MACHINES = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}


def current_platform() -> tuple[str, str]:
    return (platform.system(), platform.machine())


def build_for(system: str, machine: str) -> Build:
    """The build for a `(system, machine)` pair, as Python names them."""
    try:
        return BUILDS[(system.lower(), MACHINES[machine.lower()])]
    except KeyError:
        raise OasdiffError(f"no oasdiff {VERSION} build for {system}/{machine}") from None


def url_for(build: Build) -> str:
    return f"{RELEASES}/v{VERSION}/{build.archive}"


def fetch(url: str) -> bytes:
    """The real download: one request, ``DOWNLOAD_TIMEOUT`` seconds. It wraps nothing."""
    with urlopen(url, timeout=DOWNLOAD_TIMEOUT) as response:
        return response.read()


def _program(build: Build, data: bytes) -> bytes:
    """The executable inside a downloaded archive; nothing is read from disk."""
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for member in tar:
                if member.name == build.executable and member.isreg():
                    held = tar.extractfile(member)
                    if held is not None:
                        with held:
                            return held.read()
    # A truncated gzip raises EOFError, a byte that is not gzip a ReadError.
    except (tarfile.TarError, EOFError, OSError, ValueError, zlib.error) as error:
        raise OasdiffError(
            f"{build.archive} holds no {build.executable}: not a tar.gz archive"
        ) from error
    raise OasdiffError(f"{build.archive} holds no {build.executable}")


def _store(program: bytes, target: Path) -> Path:
    """Put `program` at `target` through a temporary file beside it, executable."""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as held:
                held.write(program)
            temporary.chmod(0o755)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    except OSError as error:
        raise OasdiffError(f"could not write {target}: {error}") from error
    return target


def install(
    build: Build,
    cache: Path = CACHE_DIR,
    download: Callable[[str], bytes] = fetch,
) -> Path:
    """Download `build`, check it against the pin and put its program in the cache.

    Returns `<cache>/<VERSION>/<executable>`. Nothing is written unless the
    download matched the pinned SHA-256 and held the program.
    """
    url = url_for(build)
    try:
        data = download(url)
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise OasdiffError(f"could not download {url}: {error}") from error
    digest = hashlib.sha256(data).hexdigest()
    if digest != build.sha256:
        raise OasdiffError(
            f"checksum mismatch for {build.archive}: expected {build.sha256}, got {digest}"
        )
    return _store(_program(build, data), cache / VERSION / build.executable)


def binary(
    build: Build | None = None,
    *,
    cache: Path = CACHE_DIR,
    download: Callable[[str], bytes] = fetch,
) -> Path:
    """The program for this machine: from the cache once it is there, else installed."""
    if build is None:
        build = build_for(*current_platform())
    path = cache / VERSION / build.executable
    return path if path.is_file() else install(build, cache=cache, download=download)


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


def _git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run one git command in `root`; the caller judges its exit status."""
    try:
        return _run([GIT, *arguments], root)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise OasdiffError(f"could not run git in {root}: {error}") from error


def _detail(run: subprocess.CompletedProcess[str]) -> str:
    """git's cause: the first non-empty line of its stderr. git prints any hint after it."""
    lines = [line.strip() for line in run.stderr.splitlines()]
    lines = [line for line in lines if line]
    return lines[0] if lines else f"exit {run.returncode}"


def mode(root: Path = REPO_ROOT, tag: str = TAG) -> str:
    """``"breaking"`` when `tag` exists in `root`, else ``"report"``."""
    tagged = _git(root, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    return "breaking" if tagged.returncode == 0 else "report"


def commit(root: Path, ref: str) -> str:
    """The full hash of the commit `ref` names in `root`."""
    resolved = _git(root, "rev-parse", "--verify", f"{ref}^{{commit}}")
    if resolved.returncode != 0:
        raise OasdiffError(f"could not resolve {ref} in {root}: {_detail(resolved)}")
    return resolved.stdout.strip()


def in_commit(root: Path, base: str, document: str) -> bool:
    """Whether `document` is in the tree of commit `base` in `root`."""
    listing = _git(root, "ls-tree", "--name-only", base, "--", document)
    if listing.returncode != 0:
        raise OasdiffError(f"git ls-tree failed in {root}: {_detail(listing)}")
    return bool(listing.stdout.strip())


def compare(
    tool: str | Path, base: str, document: str, *, root: Path = REPO_ROOT
) -> tuple[bool, str]:
    """Compare the working tree's `document` under `root` with the one in commit `base`.

    Returns whether the tool found a breaking change and its report. The tool
    exits 0 on a breaking change unless told to fail on errors, so it always is.
    """
    command = [
        str(tool),
        "breaking",
        "--color",
        "never",
        "--fail-on",
        "err",
        f"{base}:{document}",
        document,
    ]
    try:
        run = _run(command, root)
    except subprocess.TimeoutExpired as error:
        raise OasdiffError(f"oasdiff timed out after {TIMEOUT_SECONDS}s: {document}") from error
    except OSError as error:
        raise OasdiffError(f"could not run {tool}: {error}") from error
    if run.returncode in (0, 1):
        return run.returncode == 1, run.stdout.rstrip()
    detail = run.stderr.strip() or run.stdout.strip()
    raise OasdiffError(f"oasdiff failed for {document} (exit {run.returncode}): {detail}")


def _base(given: str | None, value: str) -> str:
    """The base reference, or the error when there is none or a second one."""
    if given is not None:
        raise OasdiffError("--base given twice")
    if not value or value.startswith("-"):
        raise OasdiffError("--base needs a reference")
    return value


def _arguments(argv: Sequence[str]) -> tuple[str | None, tuple[str, ...]]:
    """Read the command line after the script's name: the base and the planes, in order."""
    base: str | None = None
    planes: list[str] = []
    index = 0
    while index < len(argv):
        argument = argv[index]
        index += 1
        if argument == "--base":
            base = _base(base, argv[index] if index < len(argv) else "")
            index += 1
        elif argument.startswith("--base="):
            base = _base(base, argument[len("--base=") :])
        elif argument.startswith("-"):
            raise OasdiffError(f"unknown option: {argument}")
        elif argument not in PLANES:
            raise OasdiffError(f"no such plane: {argument}")
        elif argument not in planes:
            planes.append(argument)
    return base, tuple(planes) or PLANES


def _survey(
    tool: str | Path, root: Path, base: str, name: str, planes: tuple[str, ...]
) -> tuple[list[str], list[tuple[str, str]]]:
    """Compare the planes' documents in order.

    Returns the lines for stdout and, in order, each plane whose comparison
    found breaking changes with its report. A document that is not in the base
    commit is new: the tool is not run for it and it is never breaking.
    """
    lines: list[str] = []
    found: list[tuple[str, str]] = []
    for plane in planes:
        document = f"api/{plane}/openapi.yaml"
        if not in_commit(root, base, document):
            lines.append(f"oasdiff {plane}: not in {name}, a new document")
            continue
        breaking, report = compare(tool, base, document, root=root)
        if breaking:
            found.append((plane, report))
        lines.append(f"oasdiff {plane}: {name} -> working tree")
        if report:
            lines.append(report)
    return lines, found


def _unit(count: int) -> str:
    return "plane" if count == 1 else "planes"


def main(
    argv: Sequence[str] | None = None, *, root: Path = REPO_ROOT, tool: str | Path | None = None
) -> int:
    """The step; the module docstring says what its exit status means."""
    try:
        base_ref, planes = _arguments(sys.argv[1:] if argv is None else argv)
    except OasdiffError as error:
        print(f"{USAGE}; {error}", file=sys.stderr)
        return 2
    try:
        state = mode(root)
        if base_ref is not None:
            name = base_ref
        elif state == "breaking":
            name = TAG
        else:
            name = "HEAD"
        base = commit(root, name)
        program = tool if tool is not None else binary()
        # stdout is held back: it stays empty unless the status is 0.
        lines, found = _survey(program, root, base, name, planes)
    except OasdiffError as error:
        print(f"check oasdiff: error: {error}", file=sys.stderr)
        return 2
    if state == "breaking" and found:
        print(
            f"check oasdiff: breaking changes against {name} in {len(found)} {_unit(len(found))} "
            f"({', '.join(plane for plane, _ in found)})",
            file=sys.stderr,
        )
        for plane, report in found:
            print(f"{plane}:", file=sys.stderr)
            print(report, file=sys.stderr)
        return 1
    if state == "breaking":
        lines.append(f"check oasdiff ok: no breaking changes against {name}")
    else:
        lines.append(
            f"check oasdiff ok: report mode, {len(found)} {_unit(len(found))} with breaking "
            f"changes against {name} (no {TAG} tag yet)"
        )
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
