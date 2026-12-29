"""Generate the contract's Python and TypeScript artifacts (R-02, R-03, R-04).

This is the command and the public module: it keeps the step order, the shared
helpers and the names the scripts and tests use. The steps themselves live in
``codegen_python.py``, ``codegen_ts.py`` and ``codegen_msw.py``, and the drift
step in ``codegen_check.py``; the split follows reviewer ruling D for T021.

Nothing generated holds a timestamp or a path of the machine, so a second run
writes the same bytes and ``check`` can regenerate in place and ask git what
moved.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

# Run as a script (`python scripts/contracts/codegen.py`), the script's directory is on the
# path, not the repo root.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.contracts.bundle import PLANES, BundleError, bundle
from scripts.contracts.codegen_check import GENERATED, REGENERATE, check
from scripts.contracts.codegen_common import (
    API_DIR,
    REPO_ROOT,
    TIMEOUT_SECONDS,
    CodegenError,
    _mapping,
    _mirror,
    _ts_string,
    _write,
    sync,
)
from scripts.contracts.codegen_msw import EXAMPLES_DIR, MSW_PLANES, generate_msw
from scripts.contracts.codegen_python import (
    CORE,
    GENERATOR_FLAGS,
    PACKAGE,
    PACKAGE_DOC,
    PLAIN,
    SCHEMAS,
    TOOL_FLAGS,
    TOOLS,
    _children,
    _clear,
    _follow,
    _generate,
    _plain,
    _redirect,
    _reference,
    _resolve,
    _schemas,
    generate_plane,
    generate_tools,
    header,
    module_name,
    qualify,
    schema_domains,
    tool_document,
    write_runtime,
)
from scripts.contracts.codegen_ts import (
    METHODS,
    TS_TEST,
    TYPESCRIPT_CLI,
    _needs_nothing,
    _serves,
    bare_call,
    base_url_name,
    client_source,
    client_test,
    paths_name,
    server_url,
    ts_header,
    ts_name,
)
from scripts.contracts.codegen_ts import (
    typescript as _typescript,
)

PACKAGE_HOME = "src/kroker_api"
PACKAGE_DIR = REPO_ROOT / PACKAGE_HOME
TS_HOME = "interfaces/dashboard/frontend/src/api/generated"
TS_DIR = REPO_ROOT / TS_HOME
TS_PLANES = ("control-plane", "data-plane")
MSW_HOME = f"{TS_HOME}/msw"
MSW_DIR = TS_DIR / "msw"

# The public module re-exports the step modules' names for the scripts and tests.
__all__ = [
    "API_DIR",
    "CORE",
    "EXAMPLES_DIR",
    "GENERATOR_FLAGS",
    "METHODS",
    "MSW_DIR",
    "GENERATED",
    "MSW_HOME",
    "MSW_PLANES",
    "PACKAGE",
    "PACKAGE_DIR",
    "PACKAGE_DOC",
    "PACKAGE_HOME",
    "PLAIN",
    "REGENERATE",
    "REPO_ROOT",
    "SCHEMAS",
    "STEPS",
    "TOOL_FLAGS",
    "TOOLS",
    "TS_DIR",
    "TS_HOME",
    "TS_PLANES",
    "TS_TEST",
    "TIMEOUT_SECONDS",
    "TYPESCRIPT_CLI",
    "CodegenError",
    "_children",
    "_clear",
    "_follow",
    "_generate",
    "_mapping",
    "_mirror",
    "_needs_nothing",
    "_plain",
    "_reference",
    "_redirect",
    "_resolve",
    "_schemas",
    "_serves",
    "_ts_string",
    "_write",
    "base_url_name",
    "bare_call",
    "bundle",
    "check",
    "client_source",
    "client_test",
    "generate",
    "generate_msw",
    "generate_plane",
    "generate_tools",
    "generate_ts",
    "generate_ts_plane",
    "header",
    "main",
    "module_name",
    "paths_name",
    "qualify",
    "schema_domains",
    "server_url",
    "step_check",
    "step_msw",
    "step_python",
    "step_ts",
    "subprocess",
    "sync",
    "tool_document",
    "ts_header",
    "ts_name",
    "typescript",
]


def typescript(document: Mapping[str, Any], source: str) -> str:
    """The TypeScript module's text, with this module's CLI and timeout."""
    return _typescript(document, source, cli=TYPESCRIPT_CLI, timeout=TIMEOUT_SECONDS)


HTTP_METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
DOCUMENT_MEMBERS = ("openapi", "info", "servers", "security", "tags", "x-kroker-notes")


def _lines(value: Any, depth: int = 0) -> str:
    """JSON with one line per entry down to the third level: a diff shows the entry that moved,
    and the file stays small."""
    if depth < 2 and isinstance(value, Mapping) and value:
        inner = ",\n".join(
            f"{json.dumps(key, ensure_ascii=False)}:{_lines(held, depth + 1)}"
            for key, held in value.items()
        )
        return "{\n" + inner + "\n}"
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def metadata(document: Mapping[str, Any]) -> dict[str, str]:
    """A plane's bundled contract as the emitted-document assembly reads it (runtime/_emit.py):
    file name to content. Split so that no file is larger than the repository keeps."""
    held = {key: document[key] for key in DOCUMENT_MEMBERS if key in document}
    components = dict(document.get("components") or {})
    if "securitySchemes" in components:
        held["securitySchemes"] = components["securitySchemes"]
    operations = {
        operation["operationId"]: {"path": path, "method": method, "operation": operation}
        for path, item in (document.get("paths") or {}).items()
        for method, operation in item.items()
        if method in HTTP_METHODS
    }
    examples = {"examples": components.pop("examples", {})}
    return {
        name: _lines(content) + "\n"
        for name, content in (
            ("_contract.json", {"document": held, "operations": operations}),
            ("_components.json", components),
            ("_examples.json", examples),
        )
    }


def generate(output: Path, api: Path = API_DIR) -> list[Path]:
    """Write the whole package into `<output>/kroker_api/`; returns the files written.

    Each plane is bundled where `api` holds it and generated with the domains
    its tree declares, then the tools, then the package's own `__init__.py`.
    """
    output, api = Path(output), Path(api)
    written: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="kroker-codegen-") as scratch:
        stage = Path(scratch)
        for plane in PLANES:
            root = api / plane / "openapi.yaml"
            document = _mapping(bundle(root, stage / f"{plane}.yaml"))
            written += generate_plane(document, plane, output, schema_domains(api / plane))
            for name, content in metadata(document).items():
                written.append(_write(output / PACKAGE / module_name(plane) / name, content))
        written += generate_tools(api / "agent-gateway" / "tools", output, api)
    written.append(_write(output / PACKAGE / "__init__.py", header("") + "\n" + PACKAGE_DOC))
    written += write_runtime(output)
    return sorted(written)


def step_python() -> int:
    """Regenerate `src/kroker_api/`: the package is built aside, then mirrored over it."""
    with tempfile.TemporaryDirectory(prefix="kroker-codegen-") as scratch:
        files = generate(Path(scratch))
        written, removed = sync(Path(scratch) / PACKAGE, PACKAGE_DIR)
    print(
        f"python codegen ok: {len(files)} files in {PACKAGE_HOME} "
        f"({len(written)} written, {len(removed)} removed)"
    )
    return 0


def generate_ts_plane(document: Mapping[str, Any], plane: str, directory: Path) -> list[Path]:
    """Write `<directory>/schema.d.ts` and `<directory>/client.ts` for one plane; returns them.

    Both are made before either is written, so a plane the contract cannot serve
    gives no file at all.
    """
    directory = Path(directory)
    schema = typescript(document, plane)
    client = client_source(document, plane)
    return [_write(directory / "schema.d.ts", schema), _write(directory / "client.ts", client)]


def generate_ts(output: Path, api: Path = API_DIR) -> list[Path]:
    """Write the dashboard's client into `output`; returns the files written.

    Every plane a browser talks to is bundled where `api` holds it and gives a
    `schema.d.ts` and a `client.ts`; one vitest file type-checks calls through them.
    """
    output, api = Path(output), Path(api)
    with tempfile.TemporaryDirectory(prefix="kroker-codegen-") as scratch:
        documents = {
            plane: _mapping(bundle(api / plane / "openapi.yaml", Path(scratch) / f"{plane}.yaml"))
            for plane in TS_PLANES
        }
    written: list[Path] = []
    for plane, document in documents.items():
        written += generate_ts_plane(document, plane, output / plane)
    written.append(_write(output / TS_TEST, client_test(documents)))
    return sorted(written)


def step_ts() -> int:
    """Regenerate the frontend's generated client: built aside, then mirrored plane by plane."""
    with tempfile.TemporaryDirectory(prefix="kroker-codegen-") as scratch:
        stage = Path(scratch)
        files = generate_ts(stage)
        written: list[Path] = []
        removed: list[Path] = []
        for plane in TS_PLANES:
            done, gone = sync(stage / plane, TS_DIR / plane)
            written += [Path(plane) / name for name in done]
            removed += [Path(plane) / name for name in gone]
        if _mirror(stage / TS_TEST, TS_DIR / TS_TEST):
            written.append(Path(TS_TEST))
    print(
        f"ts codegen ok: {len(files)} files in {TS_HOME} "
        f"({len(written)} written, {len(removed)} removed)"
    )
    return 0


def step_msw() -> int:
    """Regenerate the dashboard's MSW handlers: built aside, then mirrored over `msw/`."""
    with tempfile.TemporaryDirectory(prefix="kroker-codegen-") as scratch:
        files = generate_msw(Path(scratch))
        written, removed = sync(Path(scratch) / "msw", MSW_DIR)
    print(
        f"msw codegen ok: {len(files)} files in {MSW_HOME} "
        f"({len(written)} written, {len(removed)} removed)"
    )
    return 0


def step_check() -> int:
    """The drift step: regenerate every generated family in place, then fail on
    any drift from the index."""
    return check({name: STEPS[name] for name in REGENERATE})


STEPS: dict[str, Callable[[], int]] = {
    "python": step_python,
    "ts": step_ts,
    "msw": step_msw,
    "check": step_check,
}


def main(argv: list[str] | None = None) -> int:
    """Run the named steps in order; 0 when they all ran."""
    argv = list(sys.argv[1:]) if argv is None else list(argv)
    unknown = [step for step in argv if step not in STEPS]
    if not argv or unknown:
        missing = f"; no such step: {', '.join(unknown)}" if unknown else ""
        print(f"usage: codegen.py <step>... — steps: {', '.join(STEPS)}{missing}", file=sys.stderr)
        return 2
    for step in argv:
        try:
            status = STEPS[step]()
        except (CodegenError, BundleError) as error:
            print(error, file=sys.stderr)
            return 1
        if status:
            return status
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
