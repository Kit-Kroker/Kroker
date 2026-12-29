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

``--pending <file>`` (027 T404) names, per plane, the operationIds no server emits yet: YAML,
plane to list. Both sides are then brought to one form before the comparison: the contract loses
the listed operations and the components nothing else references; the emitted document loses the
plane's server prefix from its paths and takes the document-level members (``openapi``, ``info``,
``servers``, ``security``, ``tags``, ``x-kroker-notes``, the security schemes) from the contract,
which the services do not author. No emitted operation is altered or dropped.

Exit status: 0, the emitted document equals the contract; 1, it differs, and
the report is on stderr; 2, the step could not run. stdout is empty unless
the status is 0.
"""

from __future__ import annotations

import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import yaml

# Run as a script (`python scripts/contracts/diff_emitted.py`), the script's directory is on the
# path, not the repo root.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.contracts.bundle import PLANES, REPO_ROOT, BundleError, bundle
from scripts.contracts.oasdiff import TIMEOUT_SECONDS, OasdiffError, binary

STEP = "diff_emitted"
USAGE = "usage: diff_emitted.py <emitted> <plane> — planes: " + ", ".join(PLANES)
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
FROM_CONTRACT = ("openapi", "info", "servers", "security", "tags", "x-kroker-notes")
# a key no contract path can equal, for an emitted path that lies outside the server's prefix
OUTSIDE = "/__outside-the-server-prefix__"


def _pending_option(argv: Sequence[str]) -> tuple[list[str], str | None]:
    """`argv` without ``--pending <file>``, and the file or None."""
    rest: list[str] = []
    pending: str | None = None
    arguments = iter(argv)
    for argument in arguments:
        if argument != "--pending":
            rest.append(argument)
            continue
        if pending is not None:
            raise OasdiffError("--pending given twice")
        pending = next(arguments, "")
        if not pending or pending.startswith("-"):
            raise OasdiffError("--pending needs a file")
    return rest, pending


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


class _UniqueKeys(yaml.SafeLoader):
    """A loader that refuses a mapping with a key twice: the later one would silently win."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict:
        keys = [self.construct_object(key, deep=True) for key, _ in node.value]
        if len({repr(key) for key in keys}) != len(keys):
            raise yaml.constructor.ConstructorError(None, None, "a key is given twice")
        return super().construct_mapping(node, deep=deep)


def _document(path: Path, name: str, loader: type[yaml.SafeLoader] = yaml.SafeLoader) -> Any:
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=loader)
    except (OSError, UnicodeError, yaml.YAMLError, RecursionError) as error:
        raise OasdiffError(f"could not read {name}: {error}") from error


def _pending(path: Path, name: str, plane: str) -> set[str]:
    """The plane's operationIds of the pending file; the whole file is checked first."""
    held = _document(path, name, _UniqueKeys)
    if not isinstance(held, dict) or not all(key in PLANES for key in held):
        raise OasdiffError(f"{name} must map planes ({', '.join(PLANES)}) to operationId lists")
    for key, ids in held.items():
        if not isinstance(ids, list) or not all(isinstance(item, str) for item in ids):
            raise OasdiffError(f"{name}: {key} must be a list of operationIds")
        if len(set(ids)) != len(ids):
            raise OasdiffError(f"{name}: {key} lists an operationId twice")
    return set(held.get(plane, []))


def _references(node: Any) -> Iterator[tuple[str, str]]:
    """The ``(kind, name)`` of every component `node` references."""
    nodes, seen = [node], set()
    while nodes:
        current = nodes.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, dict):
            refs = [current.get("$ref")]
            mapping = current.get("mapping")
            if "propertyName" in current and isinstance(mapping, dict):  # a discriminator
                refs.extend(mapping.values())
            for ref in refs:
                if isinstance(ref, str) and ref.startswith("#/components/"):
                    parts = ref.split("/")
                    if len(parts) >= 4:
                        yield parts[2], parts[3].replace("~1", "/").replace("~0", "~")
            nodes.extend(current.values())
        elif isinstance(current, list):
            nodes.extend(current)


def _prune(document: dict[str, Any]) -> None:
    """Keep the components the paths reach, transitively, and the security schemes."""
    components = document.get("components")
    if not isinstance(components, dict):
        return
    reached: set[tuple[str, str]] = set()
    queue = list(_references(document.get("paths", {})))
    while queue:
        kind, name = queue.pop()
        if (kind, name) in reached:
            continue
        reached.add((kind, name))
        held = components.get(kind)
        if isinstance(held, dict) and name in held:
            queue.extend(_references(held[name]))
    for kind in list(components):
        if kind != "securitySchemes" and isinstance(components[kind], dict):
            components[kind] = {
                name: value for name, value in components[kind].items() if (kind, name) in reached
            }
            if not components[kind]:
                del components[kind]
    if not components:
        del document["components"]


def _without(contract: dict[str, Any], pending: set[str]) -> dict[str, Any]:
    """The bundled contract without the pending operations."""
    paths: dict[str, Any] = {}
    seen: set[str] = set()
    for path, item in (contract.get("paths") or {}).items():
        kept = {}
        for member, value in item.items():
            if member in METHODS:
                seen.add(value.get("operationId"))
                if value.get("operationId") in pending:
                    continue
            kept[member] = value
        if any(member in METHODS for member in kept):
            paths[path] = kept
    if pending - seen:
        unknown = ", ".join(sorted(pending - seen))
        raise OasdiffError(f"pending operations the contract does not have: {unknown}")
    contract["paths"] = paths
    _prune(contract)
    return contract


def _as_bundle(emitted: Any, contract: dict[str, Any]) -> dict[str, Any]:
    """The emitted document in the bundle's form (see the module docstring)."""
    if (
        not isinstance(emitted, dict)
        or "openapi" not in emitted
        or not isinstance(emitted.get("paths"), dict)
        or not isinstance(emitted.get("components") or {}, dict)
    ):
        raise OasdiffError("the emitted document is no OpenAPI document")
    servers = contract.get("servers") or [{}]
    prefix = str(servers[0].get("url", "")).rstrip("/")
    paths = {}
    for path, item in (emitted.get("paths") or {}).items():
        inside = prefix and str(path).startswith(prefix + "/")
        paths[str(path)[len(prefix) :] if inside else OUTSIDE + str(path)] = item
    held = {key: value for key, value in emitted.items() if key not in FROM_CONTRACT}
    held.update({key: contract[key] for key in FROM_CONTRACT if key in contract})
    held["paths"] = paths
    components = dict(held.get("components") or {})
    components.pop("securitySchemes", None)
    schemes = (contract.get("components") or {}).get("securitySchemes")
    if schemes is not None:
        components["securitySchemes"] = schemes
    held["components"] = components
    _prune(held)
    return held


def _normalised(one: Path, emitted: Path, pending: set[str]) -> tuple[Path, Path]:
    """Both sides in one form, written beside the bundle."""
    contract = _without(_document(one, one.name), pending)
    revision = _as_bundle(_document(emitted, str(emitted)), contract)
    base, head = one.with_name("contract.yaml"), one.with_name("emitted.yaml")
    try:
        base.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
        head.write_text(yaml.safe_dump(revision, sort_keys=False), encoding="utf-8")
    except (OSError, yaml.YAMLError) as error:
        raise OasdiffError(f"could not write the documents to compare: {error}") from error
    return base, head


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
        rest, listed = _pending_option(sys.argv[1:] if argv is None else argv)
        given, plane = _arguments(rest)
    except OasdiffError as error:
        print(f"{USAGE}; {error}", file=sys.stderr)
        return 2
    contract = root / "api" / plane / "openapi.yaml"
    try:
        emitted = _readable(given)
        if not contract.is_file():
            raise OasdiffError(f"api/{plane}/openapi.yaml is missing in {root}")
        pending = None if listed is None else _pending(_readable(listed), listed, plane)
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
            if pending is None:
                base, head = one, emitted
            else:
                base, head = _normalised(one, emitted, pending)
            different, report = compare(program, base, head, root=root)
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
