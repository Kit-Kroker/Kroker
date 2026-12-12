"""Generate the dashboard's MSW handlers and coverage test (R-04).

The two browser planes are bundled; every example under
``api/examples/<plane>/`` is read with the example validator's rules (a case
names a declared response — or the one 3xx of an operation that declares no 2xx;
``ok`` is the default). An operation whose only 2xx is a 204 without content
needs no ``ok`` example — a 204 is the API's own word for "nothing to say" (the
examples' README exempts it), so its ``ok`` row is synthesized from the contract
and answered bodylessly; MSW serves a bodyless 204 natively. One handler is
pushed onto ``handlers`` per operation, under its own comment, typed by the
plane's ``schema.d.ts``; ``x-kroker-example``
selects a case and an unknown case answers 501 with the case list; a case's
``headers`` are kept and answered with its status, without a body or a content
type. The coverage test calls every operation through the generated client
against MSW and asserts a 2xx from its example — or, for an operation whose
``ok`` is a redirect, reads it under ``redirect: 'manual'`` and asserts its
status and ``Location``. ``handlers.ts`` references that test, so the dashboard's
typecheck judges it although the dashboard's tsconfig excludes test files. A ``trace``
operation is refused: fetch does not send TRACE, so the dashboard could never
call it and the coverage test could never pass.

The CLI and the step wrapper live in :mod:`scripts.contracts.codegen`.
"""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from scripts.contracts.bundle import bundle
from scripts.contracts.codegen_common import (
    API_DIR,
    REPO_ROOT,
    CodegenError,
    _mapping,
    _ts_string,
    _write,
)
from scripts.contracts.codegen_ts import server_url
from scripts.contracts.validate_examples import (
    ExampleError,
    iter_operations,
    load_examples,
    read_headers,
    read_value,
    resolve_status,
)

MSW_PLANES = ("control-plane", "data-plane")
EXAMPLES_DIR = REPO_ROOT / "api" / "examples"
# One example as generated: its case, the status it names, its value, its headers as carried.
_Row = tuple[str, int, Any, dict[str, str]]


def _only_bodyless_204(op: Any) -> bool:
    """The operation's one 2xx is a 204 without content: a success the API worded
    as "nothing to say", which the examples' README exempts from needing a file —
    so the ``ok`` row is synthesized from the contract itself."""
    responses = op.node.get("responses")
    if not isinstance(responses, Mapping):
        return False
    successes = [key for key in responses if str(key).isdigit() and 200 <= int(key) < 300]
    if len(successes) != 1 or successes[0] != "204":
        return False
    body = responses["204"]
    return isinstance(body, Mapping) and not body.get("content")


def _cases(document: Mapping[str, Any], examples: Path) -> dict[str, list[_Row]]:
    loaded, findings = load_examples(examples)
    if findings:
        raise CodegenError("; ".join(str(f) for f in findings))
    operations = {op.operation_id: op for op in iter_operations(document)}
    # fetch does not send TRACE (browsers and Node alike refuse the method), so the dashboard
    # could never call the operation and the coverage test could never pass.
    for op in operations.values():
        if op.method == "trace":
            raise CodegenError(
                f"operation {op.operation_id} uses TRACE: fetch refuses TRACE "
                "(browsers and Node alike), so the dashboard cannot call it"
            )
    cases: dict[str, list[_Row]] = {name: [] for name in operations}
    for example in loaded:
        operation = operations.get(example.operation_id)
        if operation is None:
            raise CodegenError(f"{example.path}: no operation {example.operation_id}")
        try:
            status = resolve_status(example.case, operation.node)
            value = read_value(example)
            headers = read_headers(example)
        except ExampleError as error:
            raise CodegenError(f"{example.path}: {error}") from error
        if not status.isdigit():
            raise CodegenError(f"{example.path}: MSW needs a concrete status, not {status}")
        cases[operation.operation_id].append((example.case, int(status), value, headers))
    for name, rows in cases.items():
        if not rows:
            raise CodegenError(f"operation {name} has no example")
        names = [row[0] for row in rows]
        if len(set(names)) != len(names):
            raise CodegenError(f"operation {name} has duplicate cases: {names}")
        if "ok" not in names:
            if not _only_bodyless_204(operations[name]):
                raise CodegenError(f"operation {name} has no ok example")
            # The 204's ok is the contract's own answer, not an example's: a bodyless
            # success needs no file, so the row is synthesized and served natively.
            rows.append(("ok", 204, None, {}))
        rows.sort(key=lambda row: row[0])
    return cases


def handlers_source(
    documents: Mapping[str, Mapping[str, Any]],
    cases: Mapping[str, dict[str, list[_Row]]],
) -> str:
    # One site for both branches: the reference pulls the coverage test into the dashboard's
    # typecheck, whose tsconfig excludes `src/**/*.test.ts` (the T021 pattern, `client.ts`).
    header_lines = [
        "// generated — do not edit",
        "// source: api/control-plane, api/data-plane — regenerate with "
        "`python -m scripts.contracts.codegen msw`",
        '/// <reference path="./coverage.test.ts" />',
    ]
    if not any(cases[plane].values() for plane in MSW_PLANES):
        return "\n".join([*header_lines, "", "export const handlers = []", ""])
    lines = [*header_lines, "import { HttpResponse, http, type HttpHandler } from 'msw'"]
    for plane in MSW_PLANES:
        if any(cases[plane].values()):
            lines.append(f"import type {{ paths as {_alias(plane)} }} from '../{plane}/schema'")
    lines += ["", "export const handlers: HttpHandler[] = []"]
    for plane in MSW_PLANES:
        document = documents[plane]
        alias = _alias(plane)
        for op in iter_operations(document):
            rows = cases[plane][op.operation_id]
            method = op.method
            stem = re.sub(r"\W", "_", op.operation_id)
            route_name = f"route_{stem}"
            pattern_name = f"pattern_{stem}"
            base = (server_url(document) or "").strip("/")
            prefix = f"*/{base}/" if base else "*/"
            lines += [
                "",
                f"// {op.operation_id} — {op.method.upper()} {op.path}",
                f"const {route_name} = {_ts_string(op.path)} satisfies keyof {alias}",
                f"const {pattern_name} = {route_name}.replace("
                "/\\{([^}]+)\\}/g, ':$1').replace(/^\\//, '')",
                "",
                "handlers.push(",
                f"  http.{method}({_ts_string(prefix)} + {pattern_name}, ({{ request }}) => {{",
            ]
            lines.append(
                "    const cases: Record<string, "
                "{ status: number; headers?: Record<string, string>; body: unknown }> = {"
            )
            for name, status, value, headers in rows:
                body = json.dumps(value, ensure_ascii=False, default=str)
                if not headers:
                    lines.append(f"      {_ts_string(name)}: {{ status: {status}, body: {body} }},")
                    continue
                carried = ", ".join(f"{_ts_string(k)}: {_ts_string(v)}" for k, v in headers.items())
                lines.append(
                    f"      {_ts_string(name)}: {{ status: {status}, headers: {{ {carried} }}, "
                    f"body: {body} }},"
                )
            lines += [
                "    }",
                "    const example = request.headers.get('x-kroker-example') ?? 'ok'",
                "    const selected = cases[example]",
                "    if (!selected) {",
                "      return HttpResponse.json("
                "        { case: example, cases: Object.keys(cases) },"
                "        { status: 501 },"
                "      )",
                "    }",
                "    if (selected.headers) {",
                "      return new HttpResponse(null, "
                "{ status: selected.status, headers: selected.headers })",
                "    }",
                "    return HttpResponse.json(selected.body as never, { status: selected.status })",
                "  }),",
                ")",
            ]
    return "\n".join(lines).rstrip() + "\n"


def _alias(plane: str) -> str:
    return "".join(part.capitalize() for part in plane.split("-")) + "Paths"


def _parameters(document: Mapping[str, Any], op: Any) -> list[Mapping[str, Any]]:
    path_item = document.get("paths", {}).get(op.path, {})
    values = [*(path_item.get("parameters") or []), *(op.node.get("parameters") or [])]
    return [value for value in values if isinstance(value, Mapping)]


def _call(
    op: Any, document: Mapping[str, Any], headers: str | None = None, *, manual: bool = False
) -> str:
    method = op.method.upper()
    options: list[str] = []
    if manual:
        options.append("redirect: 'manual'")
    body = op.node.get("requestBody")
    if isinstance(body, Mapping) and body.get("required"):
        options.append("body: {} as never")
    params: dict[str, list[str]] = {"path": [], "query": [], "header": [], "cookie": []}
    for parameter in _parameters(document, op):
        if parameter.get("required") and parameter.get("in") in params:
            name = str(parameter["name"])
            params[str(parameter["in"])].append(f"{name!r}: 'x'")
    parts = [f"{where}: {{ {', '.join(values)} }}" for where, values in params.items() if values]
    if parts:
        options.append("params: { " + ", ".join(parts) + " } as never")
    if headers:
        options.append(f"headers: {headers}")
    return (
        f"{method}({_ts_string(op.path)}"
        + (f", {{ {', '.join(options)} }}" if options else "")
        + ")"
    )


def coverage_source(
    documents: Mapping[str, Mapping[str, Any]],
    cases: Mapping[str, dict[str, list[_Row]]],
) -> str:
    planes = [plane for plane in MSW_PLANES if any(cases[plane].values())]
    lines = [
        "// generated — do not edit",
        "// source: api/control-plane, api/data-plane — regenerate with "
        "`python -m scripts.contracts.codegen msw`",
        "import { setupServer } from 'msw/node'",
        "import { afterAll, beforeAll, describe, expect, it } from 'vitest'",
        "import { handlers } from './handlers'",
    ]
    for plane in planes:
        name = _alias(plane).removesuffix("Paths")
        base = f"{plane.upper().replace('-', '_')}_BASE_URL"
        lines.append(f"import {{ {base}, create{name}Client }} from '../{plane}/client'")
    lines += [
        "",
        "const server = setupServer(...handlers)",
        "beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))",
        "afterAll(() => server.close())",
        "",
    ]
    if planes:
        lines.append(
            "const liveFetch: typeof fetch = (input, init) => globalThis.fetch(input, init)"
        )
    for plane in planes:
        name = _alias(plane).removesuffix("Paths")
        base = f"{plane.upper().replace('-', '_')}_BASE_URL"
        lines.append(
            f"const {plane.replace('-', '_')} = create{name}Client({{ "
            f"baseUrl: `https://kroker.test${{{base}}}`, fetch: liveFetch }})"
        )
    lines += ["", "const operations: Array<[string, () => Promise<Response>]> = ["]
    for plane in planes:
        for op in iter_operations(documents[plane]):
            ok = next(row for row in cases[plane][op.operation_id] if row[0] == "ok")
            if 300 <= ok[1] < 400:
                continue  # a redirect is never a 2xx: its own test below reads it
            client = plane.replace("-", "_")
            call = _call(op, documents[plane])
            label = f"{plane} {op.method.upper()} {op.path}"
            lines.append(f"  ['{label}', () => {client}.{call}.then((r) => r.response)],")
    lines += ["]", "", "describe('generated MSW coverage', () => {"]
    if not planes:
        lines += [
            "  it('has no operations to cover', () => {",
            "    expect(operations).toHaveLength(0)",
            "  })",
        ]
    else:
        lines += [
            "  it('serves every operation from its example', async () => {",
            "    for (const [name, call] of operations) {",
            "      const response = await call()",
            "      expect(response.status, name).toBeGreaterThanOrEqual(200)",
            "      expect(response.status, name).toBeLessThan(300)",
            "    }",
            "  })",
        ]
        for plane in planes:
            for op in iter_operations(documents[plane]):
                client = plane.replace("-", "_")
                label = f"{plane} {op.operation_id}"
                ok = next(row for row in cases[plane][op.operation_id] if row[0] == "ok")
                _, status, _, headers = ok
                if 300 <= status < 400:
                    # A redirect is not followed: MSW answers it, and the test reads its headers.
                    location = next(
                        (v for k, v in headers.items() if k.lower() == "location"), None
                    )
                    call = _call(op, documents[plane], manual=True)
                    lines += [
                        f"  it('{label}', async () => {{",
                        f"    const response = await {client}.{call}.then((r) => r.response)",
                        f"    expect(response.status).toBe({status})",
                    ]
                    if location is not None:
                        where = "expect(response.headers.get('location'))"
                        lines.append(f"    {where}.toBe({_ts_string(location)})")
                    lines.append("  })")
                    continue
                call = _call(op, documents[plane])
                lines += [
                    f"  it('{label}', async () => {{",
                    f"    const response = await {client}.{call}.then((r) => r.response)",
                    f"    expect(response.status, '{label}').toBeGreaterThanOrEqual(200)",
                    f"    expect(response.status, '{label}').toBeLessThan(300)",
                    "  })",
                ]
        for plane in planes:
            for op in iter_operations(documents[plane]):
                for name, status, _, _ in cases[plane][op.operation_id]:
                    if name == "ok":
                        continue
                    client = plane.replace("-", "_")
                    call = _call(
                        op, documents[plane], "{ 'x-kroker-example': " + _ts_string(name) + " }"
                    )
                    lines += [
                        f"  it('selects {name} with x-kroker-example', async () => {{",
                        f"    const response = await {client}.{call}.then((r) => r.response)",
                        f"    expect(response.status).toBe({status})",
                        "  })",
                    ]
        # The 501 check rides on the operation with the most cases, so that the case list
        # it asserts is more than `["ok"]`.
        widest = max(
            ((plane, op) for plane in planes for op in iter_operations(documents[plane])),
            key=lambda pair: len(cases[pair[0]][pair[1].operation_id]),
            default=None,
        )
        if widest is not None:
            plane, operation = widest
            client = plane.replace("-", "_")
            names = [row[0] for row in cases[plane][operation.operation_id]]
            call = _call(operation, documents[plane], "{ 'x-kroker-example': 'not-a-case' }")
            lines += [
                "  it('answers an unknown case with 501 and the case list', async () => {",
                f"    const {{ error, response }} = await {client}.{call}",
                "    expect(response.status).toBe(501)",
                f"    expect(error).toEqual({{ case: 'not-a-case', cases: {json.dumps(names)} }})",
                "  })",
            ]
    lines += ["})", ""]
    return "\n".join(lines)


def generate_msw(output: Path, api: Path = API_DIR, examples: Path = EXAMPLES_DIR) -> list[Path]:
    output, api, examples = Path(output), Path(api), Path(examples)
    with tempfile.TemporaryDirectory(prefix="kroker-msw-") as scratch:
        documents = {
            plane: _mapping(bundle(api / plane / "openapi.yaml", Path(scratch) / f"{plane}.yaml"))
            for plane in MSW_PLANES
        }
        cases = {plane: _cases(documents[plane], examples / plane) for plane in MSW_PLANES}
    return sorted(
        [
            _write(output / "msw/handlers.ts", handlers_source(documents, cases)),
            _write(output / "msw/coverage.test.ts", coverage_source(documents, cases)),
        ]
    )
