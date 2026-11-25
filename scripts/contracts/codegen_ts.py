"""Generate the dashboard's TypeScript client from the contract (R-03).

openapi-typescript writes each plane a browser talks to as ``schema.d.ts``; a
generated ``openapi-fetch`` factory and a vitest file type-check calls against
it. A plane is served where its first server says, which must be an absolute
path, as ``/api/v1``.

The CLI and the step wrappers live in :mod:`scripts.contracts.codegen`.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from scripts.contracts.codegen_common import (
    REPO_ROOT,
    TIMEOUT_SECONDS,
    CodegenError,
    _ts_string,
)

TS_HOME = "interfaces/dashboard/frontend/src/api/generated"
TS_DIR = REPO_ROOT / TS_HOME
TS_PLANES = ("control-plane", "data-plane")
TYPESCRIPT_CLI = REPO_ROOT / "node_modules" / "openapi-typescript" / "bin" / "cli.js"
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


def typescript(
    document: Mapping[str, Any],
    source: str,
    cli: Path = TYPESCRIPT_CLI,
    timeout: int = TIMEOUT_SECONDS,
) -> str:
    """What openapi-typescript makes of `document`: the text of `schema.d.ts`."""
    with tempfile.TemporaryDirectory(prefix="kroker-codegen-") as scratch:
        spec = Path(scratch) / "document.json"
        target = Path(scratch) / "schema.d.ts"
        try:
            spec.write_text(json.dumps(document, default=str), encoding="utf-8")
            result = subprocess.run(
                ["node", str(cli), str(spec), "--output", str(target)],
                # The tool reads `redocly.yaml` from its working directory and, finding
                # one, generates for the APIs that file lists instead of for its input;
                # the scratch directory holds none.
                cwd=scratch,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise CodegenError(
                f"openapi-typescript timed out after {timeout}s for api/{source}"
            ) from error
        except OSError as error:
            raise CodegenError(f"could not run openapi-typescript: {error}") from error
        except (TypeError, ValueError) as error:
            raise CodegenError(f"api/{source}: the document is not JSON data: {error}") from error
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise CodegenError(f"openapi-typescript failed for api/{source}:\n{detail}")
        return target.read_text(encoding="utf-8")
