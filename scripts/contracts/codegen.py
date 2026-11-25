"""Generate the Python DTO package ``src/kroker_api/`` from the contract (R-02).

The three planes are bundled (one self-contained OpenAPI document each) and
datamodel-code-generator writes every component schema as a pydantic v2
model. A schema's module is the directory that defines it:
``components/schemas/<domain>/<Name>.yaml`` puts ``Name`` into
``<plane>/<domain>.py``; a schema defined anywhere else (``core/*.yaml``, a
single root document) is shared and lands in ``<plane>/core.py``. The
generator is told so by naming each schema ``<domain>.<Name>`` in the copy
it reads; the contract is never touched.

An agent-gateway tool is one file holding two JSON Schemas, ``input`` and
``output``. It is offered to the generator as one synthetic operation, so a
tool gets ``<Tool>Request`` and ``<Tool>Response`` in
``agent_gateway/<tool>.py``. A reference to a schema file is resolved here,
into a component of that document.
The step ``ts`` does the same for the dashboard (R-03). openapi-typescript
writes each plane a browser talks to as ``schema.d.ts``; a generated
``openapi-fetch`` factory (``client.ts``) and a vitest file (``client.test.ts``)
type-check calls against it, under ``npm run typecheck``. A plane is served where
its first server says, which must be an absolute path, as ``/api/v1``; any other
server URL is refused.

Nothing generated holds a timestamp or a path of the machine, so a second
run writes the same bytes.
"""

from __future__ import annotations

import json
import keyword
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from functools import cache
from pathlib import Path
from typing import Any

import yaml

# Run as a script (`python scripts/contracts/codegen.py`), the script's directory is on the
# path, not the repo root.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.contracts.bundle import PLANES, BundleError, bundle

REPO_ROOT = Path(__file__).resolve().parents[2]
API_DIR = REPO_ROOT / "api"
PACKAGE_HOME = "src/kroker_api"
PACKAGE_DIR = REPO_ROOT / PACKAGE_HOME
TIMEOUT_SECONDS = 120

PACKAGE = "kroker_api"
TOOLS = "agent_gateway"
CORE = "core"
SCHEMAS = "#/components/schemas/"
# A schema name: letters, digits, `_`, `-`. The dot is what separates a name from its
# domain, and a slash or a tilde would not survive a JSON Pointer.
PLAIN = re.compile(r"[A-Za-z0-9_-]+")
# `--use-annotated` writes a constraint as `Annotated[str, Field(...)]`, which
# mypy accepts without the pydantic plugin; the default `constr(...)` call in
# an annotation fails `mypy src`. `--no-allow-remote-refs` refuses any `$ref`
# the generator would have to resolve outside its own input: a URL, or a file
# on this machine. `--formatters builtin` is the generator's own formatter, so
# neither black nor isort is needed. `--target-python-version 3.13` is the
# repository's floor (an enum becomes a `StrEnum`).
GENERATOR_FLAGS = (
    "--input-file-type",
    "openapi",
    "--output-model-type",
    "pydantic_v2.BaseModel",
    "--target-python-version",
    "3.13",
    "--formatters",
    "builtin",
    "--use-annotated",
    "--no-allow-remote-refs",
)
TOOL_FLAGS = (
    "--openapi-scopes",
    "schemas",
    "paths",
    "--use-operation-id-as-name",
)
PACKAGE_DOC = '''"""The contract's data types, generated from ``api/`` — do not edit.

``python -m scripts.contracts.codegen python`` rewrites this package: one
package per plane (``control_plane``, ``data_plane``, ``ingest``,
``agent_gateway``), one module per contract domain, one model per schema.
Nothing here is hand written; a change belongs in the contract.
"""
'''


class CodegenError(RuntimeError):
    """The package could not be generated (bad contract, generator failure)."""


def header(source: str) -> str:
    """The first lines of every generated file: a warning and where it comes from."""
    return (
        "# generated — do not edit\n"
        f"# source: api/{source} — regenerate with `python -m scripts.contracts.codegen python`"
    )


def module_name(name: str) -> str:
    """A Python module name for a plane, a domain or a tool: `agent-access` -> `agent_access`."""
    module = re.sub(r"[^0-9A-Za-z_]", "_", name)
    if not re.fullmatch(r"[A-Za-z][0-9A-Za-z_]*", module) or keyword.iskeyword(module):
        raise CodegenError(f"{name!r} cannot be a module name")
    return module


def schema_domains(plane: Path) -> dict[str, str]:
    """The domain (as a module name) of every schema under a plane's `components/schemas/`.

    `components/schemas/core/*.yaml` hold the shared schemas and
    `components/schemas/<domain>/<Name>.yaml` one domain's schema each
    (api/CONVENTIONS.md), so a schema's directory is its domain. A schema
    defined anywhere else has no entry here and is shared. A name defined
    in two files is refused: there is one source of truth per schema.
    """
    domains: dict[str, str] = {}
    origins: dict[str, Path] = {}
    for directory in _children(Path(plane) / "components" / "schemas"):
        if not directory.is_dir() or directory.name == CORE:
            continue
        domain = module_name(directory.name)
        for file in _children(directory):
            if file.suffix == ".yaml":
                for name in _mapping(file):
                    if name in origins:
                        raise CodegenError(
                            f"schema {name} is defined in {origins[name]} and in {file}"
                        )
                    domains[name], origins[name] = domain, file
    return domains


def qualify(document: Mapping[str, Any], domains: Mapping[str, str]) -> dict[str, Any]:
    """A copy of `document` whose component schemas are named `<domain>.<Name>`.

    datamodel-code-generator writes a dotted schema name into a module of its
    own (its default), so this is what gives a domain its module. Every `$ref`
    to a renamed schema follows it, at any depth. A schema `domains` does not
    place is shared: `core`. A `$ref` to a schema the document does not define
    is refused: the generator would write a module that imports a name nobody
    defines.
    """
    if not isinstance(document, Mapping):
        raise CodegenError("the document is not a mapping")
    schemas = _schemas(document)
    for name in schemas:
        _plain(name, f"schema name {name!r} is not a plain name")
    names = [f"{module_name(domains.get(name, CORE))}.{name}" for name in schemas]
    renamed = dict(zip(schemas, names, strict=True))
    copy = dict(document)
    if schemas:
        copy["components"] = {
            **document["components"],
            "schemas": {new: schemas[old] for old, new in zip(schemas, names, strict=True)},
        }
    missing: set[str] = set()
    redirected = _redirect(copy, renamed, missing)
    if missing:
        raise CodegenError(
            f"the document refers to schemas it does not define: {', '.join(sorted(missing))}"
        )
    return redirected


def generate_plane(
    document: Mapping[str, Any], plane: str, output: Path, domains: Mapping[str, str] | None = None
) -> list[Path]:
    """Write the models of one bundled `document` under `<output>/kroker_api/<plane>/`.

    Returns the files written. A document without a schema gets the package's
    `__init__.py` and nothing else.
    """
    package = Path(output) / PACKAGE / module_name(plane)
    source = f"{plane}/openapi.yaml"
    _clear(package)
    if not _schemas(document):
        return [_write(package / "__init__.py", header(source) + "\n")]
    _generate(qualify(document, domains or {}), package, source)
    return sorted(package.rglob("*.py"))


def tool_document(
    tool: Path, api: Path, *, origins: dict[str, Path] | None = None
) -> dict[str, Any]:
    """One tool file as an OpenAPI document of one operation.

    The tool's `input` is the request body and its `output` the 200 response,
    so the generated module holds `<Tool>Request` and `<Tool>Response`. A
    `$ref` to another file is resolved into a component of this document. It
    must name a whole schema in a YAML file under `api`
    (`…/schemas/<Name>.yaml#/<Name>`); a `#` reference inside such a file
    names a schema of that file. A name met twice must come from the same
    file — also across the tools that share `origins`; a tool's own schema
    may not reference itself.
    """
    spec = _mapping(Path(tool))
    name = spec.get("name")
    if name != Path(tool).stem:
        raise CodegenError(f"{tool}: names its tool {name!r}; the file is {Path(tool).stem!r}")
    schemas: dict[str, Any] = {}
    origins = {} if origins is None else origins
    bodies = {}
    for part in ("input", "output"):
        schema = spec.get(part)
        if not isinstance(schema, Mapping):
            raise CodegenError(f"{tool}: `{part}` is not a JSON Schema")
        bodies[part] = _resolve(schema, Path(tool).parent, None, Path(api), schemas, origins)
    operation = module_name(name)
    document: dict[str, Any] = {
        "openapi": "3.1.0",
        "info": {"title": name, "version": "1.0.0"},
        "components": {"schemas": schemas},
        "paths": {
            "/": {
                "post": {
                    "tags": [operation],
                    "operationId": operation,
                    "requestBody": {"content": {"application/json": {"schema": bodies["input"]}}},
                    "responses": {
                        "200": {
                            "description": name,
                            "content": {"application/json": {"schema": bodies["output"]}},
                        }
                    },
                }
            }
        },
    }
    return document


def generate_tools(directory: Path, output: Path, api: Path) -> list[Path]:
    """Write every tool of `directory` into `<output>/kroker_api/agent_gateway/`.

    Returns the files written. A directory without tools gets the package's
    `__init__.py` and nothing else; a directory that does not exist is one
    without tools. Like every `__init__.py` of the package it holds the
    header only: a model is imported from its module.
    """
    directory, api = Path(directory), Path(api)
    package = Path(output) / PACKAGE / TOOLS
    _clear(package)
    modules: dict[str, Path] = {}
    origins: dict[str, Path] = {}  # where the schema of each name came from, over every tool
    for tool in _children(directory):
        if tool.suffix != ".yaml":
            continue
        module = module_name(tool.stem)
        if module in modules:
            raise CodegenError(f"{tool}: gives the module {module}, as {modules[module]} does")
        modules[module] = tool
        document = tool_document(tool, api, origins=origins)
        _generate(
            document, package / f"{module}.py", f"agent-gateway/tools/{tool.name}", *TOOL_FLAGS
        )
    _write(package / "__init__.py", header("agent-gateway/tools") + "\n")
    return sorted(package.rglob("*.py"))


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
        written += generate_tools(api / "agent-gateway" / "tools", output, api)
    written.append(_write(output / PACKAGE / "__init__.py", header("") + "\n" + PACKAGE_DOC))
    return sorted(written)


def sync(source: Path, target: Path) -> tuple[list[Path], list[Path]]:
    """Make `target` hold exactly the files of `source`, byte for byte.

    Returns the relative paths written (new or changed) and the relative
    paths removed (in `target`, not in `source`). `__pycache__` is left alone.
    """
    source, target = Path(source), Path(target)
    files = sorted(path for path in source.rglob("*") if path.is_file())
    names = {path.relative_to(source) for path in files}
    written = []
    for path in files:
        relative = path.relative_to(source)
        destination = target / relative
        data = path.read_bytes()
        if not destination.is_file() or destination.read_bytes() != data:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            written.append(relative)
    removed = []
    for path in sorted(target.rglob("*"), reverse=True):  # a missing target holds nothing
        if "__pycache__" in path.parts:
            continue
        if path.is_file() and path.relative_to(target) not in names:
            path.unlink()
            removed.append(path.relative_to(target))
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    return written, removed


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


# --- TypeScript: the dashboard's client (R-03) --------------------------------------------

TS_HOME = "interfaces/dashboard/frontend/src/api/generated"
TS_DIR = REPO_ROOT / TS_HOME
# The planes a browser talks to. Ingest and the agent gateway get no TypeScript (R-03).
TS_PLANES = ("control-plane", "data-plane")
TYPESCRIPT_CLI = REPO_ROOT / "node_modules" / "openapi-typescript" / "bin" / "cli.js"
# The methods of a path item, in the order a call is looked for.
METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
TS_TEST = "client.test.ts"


def ts_header(*sources: str) -> str:
    """The first lines of a generated TypeScript file: a warning and where it comes from."""
    return (
        "// generated — do not edit\n"
        f"// source: api/{', api/'.join(sources)} — regenerate with "
        "`python -m scripts.contracts.codegen ts`"
    )


def ts_name(plane: str) -> str:
    """The PascalCase part of a plane's TypeScript names: `control-plane` -> `ControlPlane`."""
    return "".join(part.capitalize() for part in plane.split("-"))


def base_url_name(plane: str) -> str:
    """The TypeScript constant that holds where the contract serves a plane."""
    return f"{plane.upper().replace('-', '_')}_BASE_URL"


def server_url(document: Mapping[str, Any]) -> str | None:
    """Where the contract serves a plane: its first server's URL; `None` when it names none.

    The URL must be an absolute path, as `/api/v1`: one leading slash, and no brace, `?` or
    `#` in it. The dashboard is served from the API's own origin and the generated test
    follows a call only there; anything else is refused.
    """
    servers = document.get("servers")
    if not servers:
        return None
    if not isinstance(servers, list):
        raise CodegenError("servers is not a list")
    first = servers[0]
    if not isinstance(first, Mapping):
        raise CodegenError("servers[0] is not a mapping")
    url = first.get("url")
    if not isinstance(url, str):
        raise CodegenError("servers[0].url is not a string")
    # The generated test follows a call to `http://kroker.test` + the URL, so the URL names
    # no host of its own; a brace, a `?` or a `#` would not be a path.
    if not url.startswith("/") or url.startswith("//") or any(mark in url for mark in "{}?#"):
        raise CodegenError(f"servers[0].url is not an absolute path: {url!r}")
    return url


def bare_call(document: Mapping[str, Any]) -> tuple[str, str] | None:
    """The first operation, by path then by method, that needs nothing but its path."""
    paths = document.get("paths")
    if paths is None:
        return None
    if not isinstance(paths, Mapping):
        raise CodegenError("paths is not a mapping")
    if not all(isinstance(path, str) for path in paths):
        raise CodegenError("a path is not a string")
    for path in sorted(paths):
        item = paths[path]
        if not isinstance(item, Mapping):
            raise CodegenError(f"{path!r}: the path item is not a mapping")
        for method in METHODS:
            if method in item and _needs_nothing(item[method], item, path):
                return method.upper(), path
    return None


def _needs_nothing(operation: Any, item: Mapping[str, Any], path: str) -> bool:
    """Can the operation be called with nothing but its path?

    A request body or a parameter that is a `$ref` cannot be read here, so it
    counts as something the call needs.
    """
    if not isinstance(operation, Mapping):
        raise CodegenError(f"{path!r}: the operation is not a mapping")
    body = operation.get("requestBody")
    if isinstance(body, Mapping):
        if "$ref" in body or body.get("required"):
            return False
    elif body is not None:
        return False
    parameters = [*(item.get("parameters") or []), *(operation.get("parameters") or [])]
    for parameter in parameters:
        if not isinstance(parameter, Mapping):
            raise CodegenError(f"{path!r}: a parameter is not a mapping")
        if "$ref" in parameter or parameter.get("required"):
            return False
    return True


def _serves(document: Mapping[str, Any]) -> bool:
    """Does the contract define an operation for the plane?"""
    paths = document.get("paths")
    return isinstance(paths, Mapping) and any(
        method in item for item in paths.values() if isinstance(item, Mapping) for method in METHODS
    )


def paths_name(plane: str) -> str:
    """The TypeScript name of a plane's `paths`: `control-plane` -> `controlPlanePaths`."""
    name = ts_name(plane)
    return f"{name[0].lower()}{name[1:]}Paths"


def client_source(document: Mapping[str, Any], plane: str) -> str:
    """`<plane>/client.ts`: a factory for an `openapi-fetch` client typed by the plane's schema."""
    url = server_url(document)
    name = ts_name(plane)
    constant = base_url_name(plane)
    base = (
        f"/** Where the contract serves the {plane}. */\n"
        f"export const {constant} = {_ts_string(url)}\n\n"
        if url is not None
        else ""
    )
    prefix = f"baseUrl: {constant}, " if url is not None else ""
    if _serves(document):
        typed = "paths"
        schema = "import type { paths } from './schema'\n"
        doc = (
            f"A client of the {plane}: the type checker refuses a call "
            "the contract does not define."
        )
    else:
        # openapi-typescript types a plane without an operation as `Record<string, never>`, under
        # which every call type-checks. A client of `{}` refuses them all.
        typed = "{}"
        schema = ""
        doc = (
            f"A client of the {plane}. The contract defines no operation for it yet, "
            "so the type checker refuses every call."
        )
    return (
        f"{ts_header(plane)}\n"
        f'/// <reference path="../{TS_TEST}" />\n'
        "import createClient, { type Client, type ClientOptions } from 'openapi-fetch'\n"
        f"{schema}\n"
        f"{base}"
        f"/** {doc} */\n"
        f"export function create{name}Client(options: ClientOptions = {{}}): Client<{typed}> {{\n"
        f"  return createClient<{typed}>({{ {prefix}...options }})\n"
        "}\n"
    )


def client_test(documents: Mapping[str, Mapping[str, Any]]) -> str:
    """`client.test.ts`: a vitest file that type-checks calls through the generated clients."""
    planes = list(documents)
    calls = {plane: bare_call(document) for plane, document in documents.items()}
    urls = {plane: server_url(document) for plane, document in documents.items()}
    # What each client is typed as: the plane's `paths`, or `{}` where the contract defines none.
    typed = {
        plane: paths_name(plane) if _serves(document) else "{}"
        for plane, document in documents.items()
    }
    called = [plane for plane, call in calls.items() if call is not None]
    vitest = ["describe", "expectTypeOf", "it"]
    if called:
        vitest.insert(1, "expect")
    lines = [ts_header(*planes), f"import {{ {', '.join(vitest)} }} from 'vitest'"]
    lines.append("import type { Client } from 'openapi-fetch'")
    for plane in planes:
        if typed[plane] != "{}":
            lines.append(f"import type {{ paths as {typed[plane]} }} from './{plane}/schema'")
        factory = f"create{ts_name(plane)}Client"
        if plane in called and urls[plane] is not None:
            factory = f"{base_url_name(plane)}, {factory}"
        lines.append(f"import {{ {factory} }} from './{plane}/client'")
    lines.append("")
    if called:
        lines += [
            "/** Where a call goes: the stand-in's origin, the base without its last slash",
            " * (openapi-fetch strips it too) and the path, as the URL parser writes them. */",
            "function where(base: string, path: string): string {",
            "  return new URL(`http://kroker.test${base.replace(/\\/$/, '')}${path}`).pathname",
            "}",
            "",
            "/** A `fetch` standing in for the server: it answers 200 `{}` "
            "and keeps where each call went. */",
            "function server(): "
            "{ fetch: (request: Request) => Promise<Response>; sent: string[] } {",
            "  const sent: string[] = []",
            "  const fetch = async (request: Request) => {",
            "    sent.push(new URL(request.url).pathname)",
            "    return new Response('{}', "
            "{ status: 200, headers: { 'content-type': 'application/json' } })",
            "  }",
            "  return { fetch, sent }",
            "}",
            "",
        ]
    lines += [
        "describe('the generated clients', () => {",
        "  it('are bound to the contract', () => {",
    ]
    for plane in planes:
        lines.append(
            f"    expectTypeOf(create{ts_name(plane)}Client())."
            f"toEqualTypeOf<Client<{typed[plane]}>>()"
        )
    lines.append("  })")
    lines += ["", "  it('refuse a call the contract does not define', () => {"]
    lines.append("    const refused = (): void => {")
    for plane in planes:
        lines += [
            "      // @ts-expect-error — the contract defines no such operation",
            f"      create{ts_name(plane)}Client().GET('/not-in-the-contract')",
        ]
    lines += ["    }", "    expectTypeOf(refused).toBeFunction()", "  })"]
    for plane, call in calls.items():
        if call is None:
            continue
        method, path = call
        name = ts_name(plane)
        base = f"${{{base_url_name(plane)}}}" if urls[plane] is not None else ""
        served = urls[plane] or ""
        lines += [
            "",
            f"  it({_ts_string(f'type-checks a call to {method} {path}')}, async () => {{",
            "    const { fetch, sent } = server()",
            f"    const client = create{name}Client("
            f"{{ baseUrl: `http://kroker.test{base}`, fetch }})",
            f"    const {{ response }} = await client.{method}({_ts_string(path)})",
            "    expect(response.status).toBe(200)",
            "    // The base is spelled out here, so a wrong constant in the client shows.",
            f"    expect(sent).toEqual([where({_ts_string(served)}, {_ts_string(path)})])",
            "  })",
        ]
    lines += ["})", ""]
    return "\n".join(lines)


def typescript(document: Mapping[str, Any], source: str) -> str:
    """What openapi-typescript makes of `document`: the text of `schema.d.ts`."""
    with tempfile.TemporaryDirectory(prefix="kroker-codegen-") as scratch:
        spec = Path(scratch) / "document.json"
        target = Path(scratch) / "schema.d.ts"
        try:
            spec.write_text(json.dumps(document, default=str), encoding="utf-8")
            result = subprocess.run(
                ["node", str(TYPESCRIPT_CLI), str(spec), "--output", str(target)],
                # The tool reads `redocly.yaml` from its working directory and, finding
                # one, generates for the APIs that file lists instead of for its input;
                # the scratch directory holds none.
                cwd=scratch,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise CodegenError(
                f"openapi-typescript timed out after {TIMEOUT_SECONDS}s for api/{source}"
            ) from error
        except OSError as error:
            raise CodegenError(f"could not run openapi-typescript: {error}") from error
        except (TypeError, ValueError) as error:
            raise CodegenError(f"api/{source}: the document is not JSON data: {error}") from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise CodegenError(f"openapi-typescript failed for api/{source}:\n{detail}")
        return target.read_text(encoding="utf-8")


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


STEPS: dict[str, Callable[[], int]] = {"python": step_python, "ts": step_ts}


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


def _children(directory: Path) -> list[Path]:
    return sorted(directory.iterdir()) if directory.is_dir() else []


@cache
def _mapping(file: Path) -> dict[str, Any]:
    """What a YAML file holds, as a mapping; shared by every reader of the file."""
    try:
        content = yaml.safe_load(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        reason = str(error).splitlines()[0] if str(error) else type(error).__name__
        raise CodegenError(f"{file}: cannot be read as YAML: {reason}") from error
    if not isinstance(content, Mapping):
        raise CodegenError(f"{file}: not a mapping")
    if not all(isinstance(key, str) for key in content):
        raise CodegenError(f"{file}: holds a key that is not a string")
    return dict(content)


def _schemas(document: Mapping[str, Any]) -> dict[str, Any]:
    components = document.get("components")
    if components is None:
        return {}
    if not isinstance(components, Mapping):
        raise CodegenError("components is not a mapping")
    schemas = components.get("schemas")
    if schemas is None:
        return {}
    if not isinstance(schemas, Mapping):
        raise CodegenError("components.schemas is not a mapping")
    return dict(schemas)


def _redirect(value: Any, renamed: Mapping[str, str], missing: set[str]) -> Any:
    """`value` with every `$ref` to a renamed schema pointing at the new name.

    A `$ref` to a schema that is not there at all is collected in `missing`.
    """
    if isinstance(value, list):
        return [_redirect(item, renamed, missing) for item in value]
    if not isinstance(value, Mapping):
        return value
    return {
        key: _follow(item, renamed, missing) if key == "$ref" else _redirect(item, renamed, missing)
        for key, item in value.items()
    }


def _follow(ref: Any, renamed: Mapping[str, str], missing: set[str]) -> Any:
    if not (isinstance(ref, str) and ref.startswith(SCHEMAS)):
        return ref
    name, slash, rest = ref[len(SCHEMAS) :].partition("/")
    if name not in renamed:
        missing.add(name)
    return SCHEMAS + renamed.get(name, name) + slash + rest


def _plain(name: Any, complaint: str) -> None:
    """A schema name is letters, digits, `_` and `-`, or it is refused."""
    if not isinstance(name, str) or not PLAIN.fullmatch(name):
        raise CodegenError(complaint)


def _resolve(
    value: Any,
    directory: Path,
    home: Path | None,
    api: Path,
    schemas: dict[str, Any],
    origins: dict[str, Path],
) -> Any:
    """`value` with every `$ref` to a schema file replaced by `#/components/schemas/<Name>`.

    A relative file reference resolves from `directory`; a `#` reference is
    allowed only inside a schema file (`home`), where it names that file.
    """
    if isinstance(value, list):
        return [_resolve(item, directory, home, api, schemas, origins) for item in value]
    if not isinstance(value, Mapping):
        return value
    return {
        key: _reference(item, directory, home, api, schemas, origins)
        if key == "$ref"
        else _resolve(item, directory, home, api, schemas, origins)
        for key, item in value.items()
    }


def _reference(
    ref: Any,
    directory: Path,
    home: Path | None,
    api: Path,
    schemas: dict[str, Any],
    origins: dict[str, Path],
) -> str:
    if not isinstance(ref, str):
        raise CodegenError(f"$ref must be a string, not {ref!r}")
    file, _, pointer = ref.partition("#")
    if pointer.count("/") != 1 or len(pointer) < 2:
        raise CodegenError(f"{ref!r}: a tool names a whole schema, as <schema file>#/<Name>")
    name = pointer[1:]
    _plain(name, f"{ref!r}: schema name {name!r} is not a plain name")
    if file:
        target = (directory / file).resolve()
        if not target.is_relative_to(api.resolve()):
            raise CodegenError(f"{ref!r}: not a file under api/")
    elif home is None:
        raise CodegenError(f"{ref!r}: a tool schema may not reference itself")
    else:
        target = home
    if name in origins and origins[name] != target:
        raise CodegenError(f"{ref!r}: schema {name} is also defined in {origins[name]}")
    if name not in schemas:
        content = _mapping(target)
        if name not in content:
            raise CodegenError(f"{ref!r}: {target} defines no schema {name}")
        origins[name] = target
        schemas[name] = content[name]  # registered before it is walked, so a cycle ends here
        schemas[name] = _resolve(content[name], target.parent, target, api, schemas, origins)
    return SCHEMAS + name


def _clear(package: Path) -> None:
    """Forget an earlier generation: a module the contract no longer gives is not left behind."""
    for stale in package.rglob("*.py") if package.is_dir() else []:
        stale.unlink()


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _ts_string(text: str) -> str:
    """`text` as a single-quoted TypeScript string literal."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _mirror(source: Path, target: Path) -> bool:
    """Make `target` hold the bytes of `source`; whether it had to be written."""
    data = Path(source).read_bytes()
    if target.is_file() and target.read_bytes() == data:
        return False
    _write(target, data.decode("utf-8"))
    return True


def _generate(document: Mapping[str, Any], target: Path, source: str, *flags: str) -> None:
    """Run datamodel-code-generator on `document`: a package tree for a directory `target`."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kroker-codegen-") as scratch:
        try:
            spec = Path(scratch) / "document.json"
            spec.write_text(json.dumps(document, default=str), encoding="utf-8")
            command = [
                sys.executable,
                "-m",
                "datamodel_code_generator",
                "--input",
                str(spec),
                "--output",
                str(target),
                *GENERATOR_FLAGS,
                "--custom-file-header",
                header(source),
                *flags,
            ]
            result = subprocess.run(
                command,
                # The generator reads `[tool.datamodel-codegen]` from the pyproject.toml
                # of its working directory; the scratch directory has none, so nothing
                # but the flags above shapes the output.
                cwd=scratch,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise CodegenError(
                f"datamodel-codegen timed out after {TIMEOUT_SECONDS}s for api/{source}"
            ) from error
        except OSError as error:
            raise CodegenError(f"could not run datamodel-codegen: {error}") from error
        except (TypeError, ValueError) as error:
            raise CodegenError(f"api/{source}: the document is not JSON data: {error}") from error
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise CodegenError(f"datamodel-codegen failed for api/{source}:\n{detail}")


if __name__ == "__main__":
    raise SystemExit(main())
