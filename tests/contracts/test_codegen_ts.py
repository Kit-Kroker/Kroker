"""The `ts` step: the dashboard's client, generated from the contract (R-03)."""

import json
import shutil
import subprocess
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path

import pytest
import yaml

import scripts.contracts.codegen as codegen
from scripts.contracts.bundle import BundleError

FIXTURES = Path(__file__).parent / "fixtures" / "codegen-ts"
API = FIXTURES / "api"
FRONTEND = codegen.REPO_ROOT / "interfaces" / "dashboard" / "frontend"
NODE_MODULES = codegen.REPO_ROOT / "node_modules"
CONFIGS = ("package.json", "tsconfig.json", "tsconfig.node.json", "vite.config.ts")
HEADER = "// generated — do not edit"
REGENERATE = " — regenerate with `python -m scripts.contracts.codegen ts`"
FILES = [
    "client.test.ts",
    "control-plane/client.ts",
    "control-plane/schema.d.ts",
    "data-plane/client.ts",
    "data-plane/schema.d.ts",
]


def document(plane: str) -> dict:
    """The fixture root of a plane, as a document."""
    return yaml.safe_load((API / plane / "openapi.yaml").read_text(encoding="utf-8"))


def plane(**fields) -> dict:
    """The smallest document openapi-typescript accepts, with `fields` over it."""
    return {"openapi": "3.1.0", "paths": {}} | fields


def relative(files: list[Path], root: Path) -> list[str]:
    return [str(path.relative_to(root)) for path in files]


def files_under(home: Path) -> list[str]:
    return relative(sorted(path for path in home.rglob("*") if path.is_file()), home)


def refusal(call: Callable[[], object]) -> str:
    """The message of the `CodegenError` `call` raises; fails when there is none."""
    with pytest.raises(codegen.CodegenError) as caught:
        call()
    return str(caught.value)


def frontend(home: Path) -> Path:
    """Make `home` a small dashboard: its config files and the repository's `node_modules`."""
    home.mkdir(parents=True, exist_ok=True)
    for name in CONFIGS:
        shutil.copy(FRONTEND / name, home / name)
    (home / "node_modules").symlink_to(NODE_MODULES)
    return home


def node(home: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["node", *arguments],
        cwd=home,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def typecheck(home: Path, *more: str) -> subprocess.CompletedProcess[str]:
    """What the dashboard's `typecheck` script checks, over the files under `home`'s `src`."""
    return node(
        home,
        str(NODE_MODULES / "typescript" / "bin" / "tsc"),
        "-p",
        "tsconfig.json",
        "--noEmit",
        *more,
    )


def vitest(home: Path) -> subprocess.CompletedProcess[str]:
    """`npm test -- src/api/generated`, run in `home`."""
    # No cache: the dashboard's `node_modules` is shared with every run of this file.
    return node(
        home,
        str(NODE_MODULES / "vitest" / "vitest.mjs"),
        "run",
        "src/api/generated",
        "--cache=false",
    )


def planted(home: Path) -> list[str]:
    """Files an earlier generation, and another step, left in `home`."""
    (home / "control-plane").mkdir(parents=True)
    (home / "control-plane" / "stale.d.ts").write_text("stale\n", encoding="utf-8")
    (home / "client.test.ts").write_text("outdated\n", encoding="utf-8")
    (home / "msw").mkdir()
    (home / "msw" / "handlers.ts").write_text("not this step's\n", encoding="utf-8")
    return ["client.test.ts", "control-plane/stale.d.ts", "msw/handlers.ts"]


def dashboard(home: Path, documents: Mapping[str, dict]) -> Path:
    """A small dashboard holding the client generated from `documents`, one per plane."""
    generated = frontend(home) / "src/api/generated"
    for plane, document in documents.items():
        codegen.generate_ts_plane(document, plane, generated / plane)
    (generated / "client.test.ts").write_text(codegen.client_test(documents), encoding="utf-8")
    return home


@pytest.fixture(scope="module")
def standard(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A small dashboard holding the client generated from the fixture planes."""
    home = frontend(tmp_path_factory.mktemp("standard") / "dashboard")
    codegen.generate_ts(home / "src/api/generated", API)
    return home


def test_h1_generate_ts_writes_two_planes_and_their_test_and_nothing_for_ingest(tmp_path):
    written = codegen.generate_ts(tmp_path, API)
    assert relative(written, tmp_path) == FILES
    assert files_under(tmp_path) == FILES


def test_h2_every_file_written_here_opens_with_the_header_and_names_its_source(standard):
    generated = standard / "src/api/generated"
    for plane in ("control-plane", "data-plane"):
        text = (generated / plane / "client.ts").read_text(encoding="utf-8")
        assert text.splitlines()[:2] == [
            HEADER,
            f"// source: api/{plane}{REGENERATE}",
        ]
    test = (generated / "client.test.ts").read_text(encoding="utf-8")
    assert test.splitlines()[:2] == [
        HEADER,
        f"// source: api/control-plane, api/data-plane{REGENERATE}",
    ]


def test_h3_schema_d_ts_is_what_openapi_typescript_makes_of_the_bundled_plane(standard):
    schema = (standard / "src/api/generated/control-plane/schema.d.ts").read_text(encoding="utf-8")
    lines = schema.splitlines()
    assert lines[1] == " * This file was auto-generated by openapi-typescript."
    for line in (
        '    "/me": {',
        '        get: operations["getMe"];',
        '    "/runs": {',
        '        post: operations["startRun"];',
        '        Mode: "chain" | "swarm";',
        "        RunInput: {",
    ):
        assert line in lines, line
    data = (standard / "src/api/generated/data-plane/schema.d.ts").read_text(encoding="utf-8")
    assert '    "/artifacts/{artifact_id}": {' in data.splitlines()
    for text in (schema, data):
        assert str(API) not in text
        assert str(standard) not in text
        assert text.endswith("\n")
        assert not text.endswith("\n\n")


def test_h4_client_ts_is_a_factory_bound_to_its_plane_and_served_where_the_contract_says(
    standard,
):
    text = (standard / "src/api/generated/control-plane/client.ts").read_text(encoding="utf-8")
    assert text.splitlines() == [
        HEADER,
        f"// source: api/control-plane{REGENERATE}",
        '/// <reference path="../client.test.ts" />',
        "import createClient, { type Client, type ClientOptions } from 'openapi-fetch'",
        "import type { paths } from './schema'",
        "",
        "/** Where the contract serves the control-plane. */",
        "export const CONTROL_PLANE_BASE_URL = '/api/v1'",
        "",
        "/** A client of the control-plane: the type checker refuses a call "
        "the contract does not define. */",
        "export function createControlPlaneClient(options: ClientOptions = {}): Client<paths> {",
        "  return createClient<paths>({ baseUrl: CONTROL_PLANE_BASE_URL, ...options })",
        "}",
    ]
    assert text.endswith("}\n")


def test_h5_client_test_ts_type_checks_a_call_through_each_client(standard):
    text = (standard / "src/api/generated/client.test.ts").read_text(encoding="utf-8")
    lines = text.splitlines()
    assert "import { describe, expect, expectTypeOf, it } from 'vitest'" in lines
    assert "import type { paths as controlPlanePaths } from './control-plane/schema'" in lines
    assert "import type { paths as dataPlanePaths } from './data-plane/schema'" in lines
    assert (
        "import { CONTROL_PLANE_BASE_URL, createControlPlaneClient } from './control-plane/client'"
    ) in lines
    assert "import { createDataPlaneClient } from './data-plane/client'" in lines
    for line in (
        "    expectTypeOf(createControlPlaneClient()).toEqualTypeOf<Client<controlPlanePaths>>()",
        "    expectTypeOf(createDataPlaneClient()).toEqualTypeOf<Client<dataPlanePaths>>()",
        "      // @ts-expect-error — the contract defines no such operation",
        "      createControlPlaneClient().GET('/not-in-the-contract')",
        "  it('type-checks a call to GET /me', async () => {",
        "    const { fetch, sent } = server()",
        "    const client = createControlPlaneClient({ "
        "baseUrl: `http://kroker.test${CONTROL_PLANE_BASE_URL}`, fetch })",
        "    const { response } = await client.GET('/me')",
        "    expect(response.status).toBe(200)",
        "    expect(sent).toEqual([where('/api/v1', '/me')])",
    ):
        assert line in lines, line
    assert text.count("  it(") == 3


def test_h6_the_frontends_typecheck_judges_the_generated_test_though_it_excludes_tests(
    standard,
):
    config = json.loads((FRONTEND / "tsconfig.json").read_text(encoding="utf-8"))
    assert config["exclude"] == ["src/**/*.test.ts", "src/**/*.spec.ts"]
    listed = typecheck(standard, "--listFilesOnly")
    assert listed.returncode == 0, listed.stdout + listed.stderr
    assert any(
        line.endswith("/src/api/generated/client.test.ts") for line in listed.stdout.splitlines()
    )
    checked = typecheck(standard)
    assert checked.returncode == 0, checked.stdout + checked.stderr


def test_h7_the_generated_test_passes_under_vitest_in_the_frontends_config(standard):
    run = vitest(standard)
    output = run.stdout + run.stderr
    assert run.returncode == 0, output
    assert "3 passed" in output
    assert "failed" not in output


def test_h8_a_second_run_writes_the_same_bytes(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    codegen.generate_ts(first, API)
    codegen.generate_ts(second, API)
    assert files_under(second) == FILES
    for name in FILES:
        assert (second / name).read_bytes() == (first / name).read_bytes(), name


def test_h9_the_ts_step_mirrors_the_client_over_its_directory(tmp_path, monkeypatch, capsys):
    home = tmp_path / "generated"
    assert planted(home) == files_under(home)
    monkeypatch.setattr(codegen, "TS_DIR", home)
    assert codegen.main(["ts"]) == 0
    assert capsys.readouterr().out == (
        "ts codegen ok: 5 files in interfaces/dashboard/frontend/src/api/generated "
        "(5 written, 1 removed)\n"
    )
    assert files_under(home) == [*FILES, "msw/handlers.ts"]
    assert (home / "msw/handlers.ts").read_text(encoding="utf-8") == "not this step's\n"
    fresh = tmp_path / "fresh"
    codegen.generate_ts(fresh, codegen.API_DIR)
    for name in FILES:
        assert (home / name).read_bytes() == (fresh / name).read_bytes(), name
    assert codegen.main(["ts"]) == 0
    assert capsys.readouterr().out == (
        "ts codegen ok: 5 files in interfaces/dashboard/frontend/src/api/generated "
        "(0 written, 0 removed)\n"
    )


def test_h10_the_first_call_is_the_first_operation_that_needs_nothing_but_its_path():
    assert codegen.bare_call(document("control-plane")) == ("GET", "/me")
    assert codegen.bare_call(document("data-plane")) is None


def test_h11_a_plane_is_served_where_its_first_server_says():
    assert codegen.server_url(document("control-plane")) == "/api/v1"
    assert codegen.server_url(document("data-plane")) == "/data/v1"
    assert codegen.server_url({"paths": {}}) is None
    assert codegen.server_url({"servers": [], "paths": {}}) is None
    two = {"servers": [{"url": "/first"}, {"url": "/second"}]}
    assert codegen.server_url(two) == "/first"


def test_h12_the_step_is_called_ts():
    assert list(codegen.STEPS) == ["python", "ts", "msw", "check"]


def test_c1_the_tool_runs_nowhere_near_a_redocly_config_and_with_the_timeout(tmp_path, monkeypatch):
    seen: list[tuple[list[str], str | None, float | None]] = []
    run = codegen.subprocess.run

    def spy(command, **options):
        seen.append((command, options.get("cwd"), options.get("timeout")))
        return run(command, **options)

    monkeypatch.setattr(codegen.subprocess, "run", spy)
    served = plane(paths={"/x": {"get": {}}})
    assert "export interface paths" in codegen.typescript(served, "x")
    assert len(seen) == 1
    command, cwd, timeout = seen[0]
    assert command[0] == "node"
    assert command[1] == str(codegen.TYPESCRIPT_CLI)
    assert command[-2] == "--output"
    assert cwd is not None
    assert not (Path(cwd) / "redocly.yaml").exists()
    assert Path(cwd) not in (codegen.REPO_ROOT, codegen.API_DIR, FRONTEND)
    assert timeout == codegen.TIMEOUT_SECONDS


def test_c2_a_failing_tool_is_reported_by_its_source_and_the_plane_writes_nothing(
    tmp_path, monkeypatch
):
    fake = tmp_path / "fake-cli.js"
    fake.write_text(
        'process.stderr.write("the tool broke\\n"); process.exit(3);\n', encoding="utf-8"
    )
    monkeypatch.setattr(codegen, "TYPESCRIPT_CLI", fake)
    output = tmp_path / "out"
    message = refusal(lambda: codegen.generate_ts_plane(plane(), "x", output))
    assert message == "openapi-typescript failed for api/x:\nthe tool broke"
    assert not output.exists()


def test_c3_a_document_that_is_not_openapi_3_is_refused_by_the_tool():
    message = refusal(lambda: codegen.typescript({"paths": {}}, "x"))
    assert message.startswith("openapi-typescript failed for api/x:\n")
    assert "expected `openapi: 3.x`" in message


def test_c3b_a_tool_that_cannot_be_run_at_all_is_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    message = refusal(lambda: codegen.typescript(plane(), "x"))
    assert message.startswith("could not run openapi-typescript: ")
    assert "node" in message


def test_c3c_a_missing_tool_file_is_the_tools_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(codegen, "TYPESCRIPT_CLI", tmp_path / "no-such-cli.js")
    message = refusal(lambda: codegen.typescript(plane(), "x"))
    assert message.startswith("openapi-typescript failed for api/x:\n")
    assert "Cannot find module" in message


@pytest.mark.parametrize(
    ("servers", "message"),
    [
        ("/api/v1", "servers is not a list"),
        (["/api/v1"], "servers[0] is not a mapping"),
        ([{"url": 5}], "servers[0].url is not a string"),
    ],
)
def test_c4_what_cannot_be_a_server_is_refused_and_nothing_is_written(tmp_path, servers, message):
    assert refusal(lambda: codegen.server_url({"servers": servers})) == message
    # Handed to the tool, the same document is refused before it is read here.
    output = tmp_path / "out"
    with pytest.raises(codegen.CodegenError):
        codegen.generate_ts_plane(plane(servers=servers), "x", output)
    assert not output.exists()


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ({"paths": []}, "paths is not a mapping"),
        ({"paths": {5: {}}}, "a path is not a string"),
        ({"paths": {"/x": []}}, "'/x': the path item is not a mapping"),
        ({"paths": {"/x": {"get": 5}}}, "'/x': the operation is not a mapping"),
        ({"paths": {"/x": {"get": {"parameters": [5]}}}}, "'/x': a parameter is not a mapping"),
        ({"paths": {"/x": {"parameters": [5], "get": {}}}}, "'/x': a parameter is not a mapping"),
    ],
)
def test_c5_what_cannot_be_read_as_a_path_is_refused(document, message):
    assert refusal(lambda: codegen.bare_call(document)) == message
    assert refusal(lambda: codegen.client_test({"x": document})) == message


def operation(**fields) -> dict:
    return {"paths": {"/z": {"post": fields}}}


def test_c6_what_a_call_needs():
    nothing = operation()
    assert codegen.bare_call(nothing) == ("POST", "/z")
    assert codegen.bare_call(operation(requestBody={})) == ("POST", "/z")
    assert codegen.bare_call(operation(requestBody={"required": False})) == ("POST", "/z")
    assert codegen.bare_call(operation(parameters=[{"name": "q", "in": "query"}])) == (
        "POST",
        "/z",
    )
    assert codegen.bare_call(
        operation(parameters=[{"name": "q", "in": "query", "required": False}])
    ) == (
        "POST",
        "/z",
    )


@pytest.mark.parametrize(
    "needed",
    [
        operation(requestBody={"required": True}),
        operation(requestBody={"$ref": "#/components/requestBodies/RunInput"}),
        operation(requestBody="not readable"),
        operation(parameters=[{"name": "q", "in": "query", "required": True}]),
        operation(parameters=[{"$ref": "#/components/parameters/Period"}]),
        {
            "paths": {
                "/z": {"parameters": [{"name": "id", "in": "path", "required": True}], "post": {}}
            }
        },
    ],
)
def test_c7_a_call_that_needs_something_is_not_the_first_call(needed):
    assert codegen.bare_call(needed) is None


def test_c8_the_first_call_is_chosen_by_path_and_then_by_method():
    both = {
        "paths": {
            "/b": {"get": {}},
            "/a/x": {"post": {"requestBody": {"required": True}}, "get": {}},
            "/a": {"put": {"requestBody": {"required": True}}, "post": {}},
        }
    }
    assert codegen.bare_call(both) == ("POST", "/a")
    assert codegen.bare_call({"paths": {"/a": {"post": {}, "put": {}}}}) == ("PUT", "/a")
    assert codegen.bare_call({"paths": {"/a": {"post": {}, "get": {}}}}) == ("GET", "/a")
    assert codegen.bare_call({"paths": {"/a": {"put": {}, "get": {}}}}) == ("GET", "/a")
    assert codegen.bare_call({}) is None
    for method in ("get", "put", "post", "delete", "options", "head", "patch", "trace"):
        assert codegen.bare_call({"paths": {"/a": {method: {}}}}) == (method.upper(), "/a"), method


def test_c9_a_plane_that_serves_nothing_refuses_every_call():
    for empty in ({"paths": {}}, {"paths": {"/x": {}}}, {"paths": {"/x": {"parameters": []}}}):
        text = codegen.client_test({"x": empty})
        assert "      createXClient().GET('/not-in-the-contract')" in text.splitlines()
        assert "    expectTypeOf(createXClient()).toEqualTypeOf<Client<{}>>()" in text.splitlines()
        assert "import type { paths as xPaths }" not in text
        assert "it('refuse a call the contract does not define'" in text
    served = codegen.client_test({"x": {"paths": {"/x": {"get": {}}}}})
    assert "      createXClient().GET('/not-in-the-contract')" in served.splitlines()
    assert "it('refuse a call the contract does not define'" in served
    assert (
        "    expectTypeOf(createXClient()).toEqualTypeOf<Client<xPaths>>()" in served.splitlines()
    )
    assert "import type { paths as xPaths } from './x/schema'" in served.splitlines()
    for method in ("get", "put", "post", "delete", "options", "head", "patch", "trace"):
        served = codegen.client_test({"x": {"paths": {"/x": {method: {}}}}})
        assert "import type { paths as xPaths } from './x/schema'" in served.splitlines()


def test_c10_without_a_server_the_client_sets_no_base_url():
    text = codegen.client_source({"paths": {"/x": {"get": {}}}}, "x-plane")
    assert text.splitlines() == [
        HEADER,
        f"// source: api/x-plane{REGENERATE}",
        '/// <reference path="../client.test.ts" />',
        "import createClient, { type Client, type ClientOptions } from 'openapi-fetch'",
        "import type { paths } from './schema'",
        "",
        "/** A client of the x-plane: the type checker refuses a call "
        "the contract does not define. */",
        "export function createXPlaneClient(options: ClientOptions = {}): Client<paths> {",
        "  return createClient<paths>({ ...options })",
        "}",
    ]


def test_c10b_a_plane_that_serves_nothing_gets_a_client_that_refuses_every_call():
    text = codegen.client_source({"servers": [{"url": "/data/v1"}], "paths": {}}, "data-plane")
    assert text.splitlines() == [
        HEADER,
        f"// source: api/data-plane{REGENERATE}",
        '/// <reference path="../client.test.ts" />',
        "import createClient, { type Client, type ClientOptions } from 'openapi-fetch'",
        "",
        "/** Where the contract serves the data-plane. */",
        "export const DATA_PLANE_BASE_URL = '/data/v1'",
        "",
        "/** A client of the data-plane. The contract defines no operation for it yet, "
        "so the type checker refuses every call. */",
        "export function createDataPlaneClient(options: ClientOptions = {}): Client<{}> {",
        "  return createClient<{}>({ baseUrl: DATA_PLANE_BASE_URL, ...options })",
        "}",
    ]
    assert text.endswith("}\n")


def test_c11_a_call_to_a_plane_without_a_server_goes_to_the_path_alone():
    document = {"paths": {"/x": {"get": {}}}}
    text = codegen.client_test({"x": document})
    assert (
        "    const client = createXClient({ baseUrl: `http://kroker.test`, fetch })"
        in text.splitlines()
    )
    assert "    expect(sent).toEqual([where('', '/x')])" in text.splitlines()


def test_c12_a_quote_or_a_backslash_in_the_contract_is_escaped_in_typescript():
    text = codegen.client_source({"servers": [{"url": "/a'b"}], "paths": {}}, "x")
    assert "export const X_BASE_URL = '/a\\'b'" in text.splitlines()
    title = codegen.client_test({"x": {"paths": {"/it's": {"get": {}}}}})
    assert "  it('type-checks a call to GET /it\\'s', async () => {" in title.splitlines()
    assert codegen._ts_string("a\\b") == "'a\\\\b'"


def test_c13_the_names_follow_the_plane():
    assert codegen.ts_name("control-plane") == "ControlPlane"
    assert codegen.base_url_name("control-plane") == "CONTROL_PLANE_BASE_URL"
    assert codegen.ts_header("a", "b").splitlines()[1] == f"// source: api/a, api/b{REGENERATE}"


def test_c14_a_plane_whose_root_cannot_be_bundled_writes_nothing(tmp_path):
    api = tmp_path / "api"
    shutil.copytree(API, api)
    shutil.rmtree(api / "data-plane")
    output = tmp_path / "out"
    with pytest.raises(BundleError):
        codegen.generate_ts(output, api)
    assert not output.exists()


def test_c15_a_call_the_contract_does_not_serve_fails_the_typecheck(tmp_path, standard):
    home = tmp_path / "dashboard"
    shutil.copytree(standard, home, symlinks=True)
    test = home / "src/api/generated/client.test.ts"
    test.write_text(
        test.read_text(encoding="utf-8").replace(
            "await client.GET('/me')", "await client.GET('/no')"
        ),
        encoding="utf-8",
    )
    checked = typecheck(home)
    assert checked.returncode != 0
    assert "src/api/generated/client.test.ts" in checked.stdout
    assert "TS2554" in checked.stdout


def test_c16_a_plane_that_fails_leaves_every_plane_as_it_was(tmp_path, monkeypatch, capsys):
    home = tmp_path / "generated"
    assert planted(home) == files_under(home)
    monkeypatch.setattr(codegen, "TS_DIR", home)
    generate_plane = codegen.generate_ts_plane

    def failing(document, plane, directory):
        if plane == "data-plane":
            raise codegen.CodegenError("the data plane broke")
        return generate_plane(document, plane, directory)

    monkeypatch.setattr(codegen, "generate_ts_plane", failing)
    assert codegen.main(["ts"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "the data plane broke\n"
    assert files_under(home) == ["client.test.ts", "control-plane/stale.d.ts", "msw/handlers.ts"]
    assert (home / "client.test.ts").read_text(encoding="utf-8") == "outdated\n"


def test_c18_the_factory_serves_a_plane_where_the_contract_says_unless_told_otherwise(tmp_path):
    home = dashboard(tmp_path / "dashboard", {"control-plane": document("control-plane")})
    (home / "src/api/generated/default.test.ts").write_text(
        """import { expect, it } from 'vitest'
import { createControlPlaneClient } from './control-plane/client'

class AtTheOrigin extends Request {
  constructor(input: RequestInfo | URL, init?: RequestInit) {
    super(new URL(String(input), 'http://kroker.test').href, init)
  }
}

it('serves where the contract says', async () => {
  const sent: string[] = []
  const answer = () =>
    new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } })
  const client = createControlPlaneClient({
    Request: AtTheOrigin,
    fetch: async (request) => {
      sent.push(request.url)
      return answer()
    },
  })
  await client.GET('/me')
  expect(sent).toEqual(['http://kroker.test/api/v1/me'])
  sent.length = 0
  const elsewhere = createControlPlaneClient({
    Request: AtTheOrigin,
    baseUrl: 'http://elsewhere.test',
    fetch: async (request) => {
      sent.push(request.url)
      return answer()
    },
  })
  await elsewhere.GET('/me')
  expect(sent).toEqual(['http://elsewhere.test/me'])
})
""",
        encoding="utf-8",
    )
    run = vitest(home)
    output = run.stdout + run.stderr
    assert run.returncode == 0, output
    assert "4 passed" in output


NEEDS_ID = {"name": "id", "in": "path", "required": True}


@pytest.mark.parametrize(
    "documents",
    [
        {"x": plane(paths={"/x": {"get": {"parameters": [NEEDS_ID]}}})},
        {"x": plane(paths={"/x": {"get": {}}})},
        {"x": plane()},
    ],
    ids=["a call to make, no server", "no call to make", "nothing at all"],
)
def test_c19_whatever_the_contract_holds_the_generated_test_type_checks(tmp_path, documents):
    home = dashboard(tmp_path / "dashboard", documents)
    checked = typecheck(home)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    run = vitest(home)
    assert run.returncode == 0, run.stdout + run.stderr


def test_c20_a_date_in_the_contract_reaches_the_tool_as_its_text():
    text = codegen.typescript(plane(info={"released": date(2026, 11, 25)}), "x")
    assert "Record<string, never>" in text


@pytest.mark.parametrize(
    "document",
    [plane(), plane(paths={"/x": {}}), plane(paths={"/x": {"get": {"parameters": [NEEDS_ID]}}})],
    ids=["no path", "a path without an operation", "nothing that needs only its path"],
)
def test_c21_the_refusal_is_the_type_checkers_and_not_the_directives(tmp_path, document):
    home = dashboard(tmp_path / "dashboard", {"x": document})
    checked = typecheck(home)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    test = home / "src/api/generated/client.test.ts"
    lines = test.read_text(encoding="utf-8").splitlines()
    refused_at = [n for n, line in enumerate(lines, 1) if "GET('/not-in-the-contract')" in line]
    assert len(refused_at) == 1
    test.write_text(
        test.read_text(encoding="utf-8").replace("@ts-expect-error", "no directive here"),
        encoding="utf-8",
    )
    refused = typecheck(home)
    assert refused.returncode != 0
    # Which diagnostic the type checker picks depends on the contract; where it points does not.
    assert f"src/api/generated/client.test.ts({refused_at[0]}," in refused.stdout


def test_c22_a_path_item_that_cannot_be_read_holds_no_operation():
    for unreadable in (5, "get", ["get"], None):
        text = codegen.client_source({"paths": {"/x": unreadable}}, "x")
        assert (
            "export function createXClient(options: ClientOptions = {}): Client<{}> {"
            in text.splitlines()
        )


def test_c23_a_plane_with_operations_and_one_without_do_not_mix(tmp_path):
    mixed = {"a": plane(paths={"/x": {"get": {}}}), "b": plane()}
    lines = codegen.client_test(mixed).splitlines()
    assert "import type { paths as aPaths } from './a/schema'" in lines
    assert not any("from './b/schema'" in line for line in lines)
    assert "    expectTypeOf(createAClient()).toEqualTypeOf<Client<aPaths>>()" in lines
    assert "    expectTypeOf(createBClient()).toEqualTypeOf<Client<{}>>()" in lines
    home = dashboard(tmp_path / "dashboard", mixed)
    checked = typecheck(home)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    run = vitest(home)
    assert run.returncode == 0, run.stdout + run.stderr


def test_c24_a_base_url_that_changed_replaces_the_old_client(tmp_path, monkeypatch, capsys):
    home, api, old = tmp_path / "generated", tmp_path / "api", tmp_path / "old"
    monkeypatch.setattr(codegen, "TS_DIR", home)
    shutil.copytree(API, api)
    generate = codegen.generate_ts
    monkeypatch.setattr(codegen, "generate_ts", lambda output: generate(output, api))
    assert codegen.main(["ts"]) == 0
    capsys.readouterr()
    generate(old, api)
    client = home / "control-plane" / "client.ts"
    assert "/api/v1" in client.read_text(encoding="utf-8")
    root = api / "control-plane" / "openapi.yaml"
    text = root.read_text(encoding="utf-8")
    assert text.count("url: /api/v1") == 1
    root.write_text(text.replace("url: /api/v1", "url: /moved/v1"), encoding="utf-8")
    assert codegen.main(["ts"]) == 0
    assert capsys.readouterr().out == (
        "ts codegen ok: 5 files in interfaces/dashboard/frontend/src/api/generated "
        "(2 written, 0 removed)\n"
    )
    text = client.read_text(encoding="utf-8")
    assert "/moved/v1" in text
    assert "/api/v1" not in text
    fresh = tmp_path / "fresh"
    generate(fresh, api)
    assert files_under(home) == files_under(fresh) == FILES
    changed = [name for name in FILES if (old / name).read_bytes() != (fresh / name).read_bytes()]
    assert changed == ["client.test.ts", "control-plane/client.ts"]
    for name in FILES:
        assert (home / name).read_bytes() == (fresh / name).read_bytes(), name


def test_c25_text_that_is_not_ascii_in_the_contract_is_written_as_it_was(tmp_path):
    operation = {"summary": "Kaffee — heiß", "responses": {"200": {"description": "ein Café"}}}
    seen = plane(servers=[{"url": "/dätä"}], paths={"/café": {"get": operation}})
    home = dashboard(tmp_path / "dashboard", {"data-plane": seen})
    generated = home / "src/api/generated"
    client = (generated / "data-plane/client.ts").read_text(encoding="utf-8")
    schema = (generated / "data-plane/schema.d.ts").read_text(encoding="utf-8")
    test = (generated / "client.test.ts").read_text(encoding="utf-8")
    assert "export const DATA_PLANE_BASE_URL = '/dätä'" in client
    assert "/** Kaffee — heiß */" in schema
    assert "/** @description ein Café */" in schema
    assert "await client.GET('/café')" in test
    assert "expect(sent).toEqual([where('/dätä', '/café')])" in test
    checked = typecheck(home)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    run = vitest(home)
    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.parametrize(
    "url",
    [
        "https://kroker.test/api/v1",
        "//kroker.test/api/v1",
        "api/v1",
        "{scheme}://kroker.test/{base}",
        "/api/v1{",
        "/api/v1}",
        "/api/v1?tenant=acme",
        "/api/v1#fragment",
    ],
)
def test_c26_a_server_url_that_is_not_an_absolute_path_is_refused_and_nothing_is_written(
    tmp_path, url
):
    message = f"servers[0].url is not an absolute path: {url!r}"
    assert refusal(lambda: codegen.server_url({"servers": [{"url": url}]})) == message
    # Given to a plane, the same document is refused and the plane's directory is not made.
    output = tmp_path / "out"
    with pytest.raises(codegen.CodegenError) as caught:
        codegen.generate_ts_plane(plane(servers=[{"url": url}]), "x", output)
    assert str(caught.value) == message
    assert not output.exists()


@pytest.mark.parametrize("url", ["https://kroker.test/api/v1", "{scheme}://kroker.test/{base}"])
def test_c27_the_step_refuses_such_a_server_url_once_the_plane_is_bundled(
    tmp_path, monkeypatch, capsys, url
):
    home, api = tmp_path / "generated", tmp_path / "api"
    monkeypatch.setattr(codegen, "TS_DIR", home)
    shutil.copytree(API, api)
    root = api / "control-plane" / "openapi.yaml"
    text = root.read_text(encoding="utf-8")
    assert text.count("url: /api/v1\n") == 1
    root.write_text(text.replace("url: /api/v1\n", f"url: {json.dumps(url)}\n"), encoding="utf-8")
    generate = codegen.generate_ts
    monkeypatch.setattr(codegen, "generate_ts", lambda output: generate(output, api))
    assert codegen.main(["ts"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"servers[0].url is not an absolute path: {url!r}\n"
    assert not home.exists()


@pytest.mark.parametrize(
    ("base", "path"),
    [
        ("/api/v1", "/a%20b"),
        ("/api/v1/", "/me"),
        ("/", "/me"),
        ("/api/v1", "/x/../y"),
        ("/a%20b", "/me"),
        ("/x/../y", "/me"),
    ],
    ids=[
        "a path that is already encoded",
        "a base ending in a slash",
        "the root as the base",
        "a path with a dot segment",
        "a base that is already encoded",
        "a base with a dot segment",
    ],
)
def test_c28_the_generated_test_passes_for_a_path_or_a_base_the_url_parser_rewrites(
    tmp_path, base, path
):
    seen = plane(servers=[{"url": base}], paths={path: {"get": {}}})
    home = dashboard(tmp_path / "dashboard", {"x": seen})
    checked = typecheck(home)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    run = vitest(home)
    assert run.returncode == 0, run.stdout + run.stderr
