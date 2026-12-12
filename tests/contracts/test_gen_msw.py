"""The `msw` step: handlers and coverage generated from the contract's examples (R-04)."""

import importlib
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

import scripts.contracts.codegen as codegen

API = codegen.REPO_ROOT / "tests" / "contracts" / "fixtures" / "codegen-ts" / "api"
FRONTEND = codegen.REPO_ROOT / "interfaces" / "dashboard" / "frontend"
CONFIGS = ("package.json", "tsconfig.json", "tsconfig.node.json", "vite.config.ts")
HEADER = "// generated — do not edit"
REGENERATE = " — regenerate with `python -m scripts.contracts.codegen msw`"
FILES = ["msw/coverage.test.ts", "msw/handlers.ts"]
EXAMPLES = {
    "control-plane/me/getMe.ok.yaml": {"value": {"id": "u1", "name": "Ada"}},
    "control-plane/runs/startRun.ok.yaml": {"value": {"run_id": "r1", "mode": "chain"}},
    "control-plane/runs/startRun.problem-409.yaml": {
        "value": {"status": 409, "code": "run_exists"}
    },
    "control-plane/runs_run_id/getRun.ok.yaml": {"value": {"run_id": "r1", "mode": "swarm"}},
    "data-plane/artifacts/getArtifact.ok.yaml": {"value": {"artifact_id": "a1"}},
    "data-plane/artifacts/patchArtifact.ok.yaml": {"value": {"artifact_id": "a1"}},
}


def msw():
    """The generator module; fails the test (not the collection) while it is missing."""
    try:
        return importlib.import_module("scripts.contracts.gen_msw")
    except ModuleNotFoundError as error:
        pytest.fail(f"scripts.contracts.gen_msw is missing: {error}")


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def examples(root: Path) -> Path:
    """Write the fixture examples under `root/<plane>/<domain>/`; return `root`."""
    for name, value in EXAMPLES.items():
        write(root / name, yaml.safe_dump(value, sort_keys=False))
    return root


def relative(files: list[Path], root: Path) -> list[str]:
    return [str(path.relative_to(root)) for path in files]


def files_under(home: Path) -> list[str]:
    return relative(sorted(path for path in home.rglob("*") if path.is_file()), home)


def frontend(home: Path) -> Path:
    """Make `home` a small dashboard: its config files and the repository's `node_modules`."""
    home.mkdir(parents=True, exist_ok=True)
    for name in CONFIGS:
        shutil.copy(FRONTEND / name, home / name)
    (home / "node_modules").symlink_to(codegen.REPO_ROOT / "node_modules")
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


_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def vitest_msw(home: Path) -> subprocess.CompletedProcess[str]:
    """The generated coverage test alone, in the dashboard's vitest config.

    ANSI escapes are stripped so assertions match vitest's plain-text summary
    identically on TTY and CI runners (vitest highlights the summary line).
    """
    run = node(
        home,
        str(codegen.REPO_ROOT / "node_modules" / "vitest" / "vitest.mjs"),
        "run",
        "src/api/generated/msw",
        "--cache=false",
    )
    return subprocess.CompletedProcess(
        run.args, run.returncode, _ANSI.sub("", run.stdout), run.stderr
    )


def coverage_test_count(home: Path) -> int:
    """The generated coverage test's `it(` blocks — one per operation, the loop, each case check,
    the 501 check; each is one test under vitest. The count is read from the file, never typed."""
    coverage = (home / "src/api/generated/msw/coverage.test.ts").read_text(encoding="utf-8")
    return len(re.findall(r"^  it\(", coverage, re.M))


def dashboard(tmp_path: Path) -> Path:
    """A dashboard holding the generated client and the generated MSW files."""
    home = frontend(tmp_path / "dashboard")
    generated = home / "src/api/generated"
    codegen.generate_ts(generated, API)
    msw().generate_msw(generated, API, examples(tmp_path / "examples"))
    return home


def test_h1_generate_msw_writes_handlers_and_coverage_and_nothing_else(tmp_path):
    output = tmp_path / "out"
    written = msw().generate_msw(output, API, examples(tmp_path / "examples"))
    assert relative(written, output) == FILES
    assert files_under(output) == FILES


def test_h2_handlers_and_coverage_open_with_the_header_and_name_their_sources(tmp_path):
    msw().generate_msw(tmp_path, API, examples(tmp_path / "examples"))
    for name in FILES:
        lines = (tmp_path / name).read_text(encoding="utf-8").splitlines()
        assert lines[:2] == [
            HEADER,
            f"// source: api/control-plane, api/data-plane{REGENERATE}",
        ]


def test_h3_one_handler_per_operation_with_its_method_and_path(tmp_path):
    msw().generate_msw(tmp_path, API, examples(tmp_path / "examples"))
    handlers = (tmp_path / "msw/handlers.ts").read_text(encoding="utf-8")
    assert (
        len(
            re.findall(r"^  http\.(?:get|post|put|delete|head|options|patch|all)\(", handlers, re.M)
        )
        == 5
    )
    assert handlers.count("http.get(") == 3
    assert handlers.count("http.post(") == 1
    assert handlers.count("http.patch(") == 1
    for operation in ("getMe", "startRun", "getRun", "getArtifact", "patchArtifact"):
        assert f"// {operation} — " in handlers
    for pattern in (
        "'*/api/v1/' + pattern_getMe",
        "'*/api/v1/' + pattern_getRun",
        "'*/data/v1/' + pattern_getArtifact",
    ):
        assert pattern in handlers


def test_h4_the_coverage_test_calls_every_operation_through_its_client(tmp_path):
    msw().generate_msw(tmp_path, API, examples(tmp_path / "examples"))
    coverage = (tmp_path / "msw/coverage.test.ts").read_text(encoding="utf-8")
    for label in (
        "['control-plane GET /me'",
        "['control-plane POST /runs'",
        "['control-plane GET /runs/{run_id}'",
        "['data-plane GET /artifacts/{artifact_id}'",
        "['data-plane PATCH /artifacts/{artifact_id}'",
    ):
        assert label in coverage


def test_h5_default_ok_case_selection_and_unknown_case_are_generated(tmp_path):
    msw().generate_msw(tmp_path, API, examples(tmp_path / "examples"))
    coverage = (tmp_path / "msw/coverage.test.ts").read_text(encoding="utf-8")
    assert "x-kroker-example" in coverage
    assert "problem-409" in coverage
    assert "toBe(409)" in coverage
    assert "toBe(501)" in coverage
    assert 'cases: ["ok", "problem-409"]' in coverage


def test_h6_the_generated_coverage_passes_under_vitest(tmp_path):
    home = dashboard(tmp_path)
    wanted = coverage_test_count(home)
    run = vitest_msw(home)
    assert run.returncode == 0, run.stdout + run.stderr
    assert wanted > 0, "the generated coverage test holds no it("
    assert re.search(rf"^\s*Tests\s+{wanted} passed", run.stdout, re.M), run.stdout


def test_h7_empty_planes_give_a_passing_coverage_test(tmp_path):
    api = tmp_path / "api"
    examples_dir = tmp_path / "examples"
    for plane, url in (("control-plane", "/api/v1"), ("data-plane", "/data/v1")):
        write(
            api / plane / "openapi.yaml",
            yaml.safe_dump(
                {
                    "openapi": "3.1.0",
                    "info": {"title": plane, "version": "1.0.0"},
                    "servers": [{"url": url}],
                    "paths": {},
                },
                sort_keys=False,
            ),
        )
        (examples_dir / plane).mkdir(parents=True)
    home = frontend(tmp_path / "dashboard")
    generated = home / "src/api/generated"
    codegen.generate_ts(generated, api)
    msw().generate_msw(generated, api, examples_dir)
    assert "has no operations to cover" in (generated / "msw/coverage.test.ts").read_text(
        encoding="utf-8"
    )
    run = vitest_msw(home)
    assert run.returncode == 0, run.stdout + run.stderr
    assert re.search(r"^\s*Tests\s+1 passed", run.stdout, re.M), run.stdout


def test_h8_the_msw_step_mirrors_only_its_own_directory(tmp_path, monkeypatch, capsys):
    home = tmp_path / "generated"
    (home / "msw").mkdir(parents=True)
    (home / "msw/handlers.ts").write_text("outdated\n", encoding="utf-8")
    (home / "client.test.ts").write_text("not this step's\n", encoding="utf-8")
    monkeypatch.setattr(codegen, "MSW_DIR", home / "msw", raising=False)
    assert codegen.main(["msw"]) == 0
    assert capsys.readouterr().out == (
        "msw codegen ok: 2 files in interfaces/dashboard/frontend/src/api/generated/msw "
        "(2 written, 0 removed)\n"
    )
    assert files_under(home) == ["client.test.ts", *FILES]
    assert (home / "client.test.ts").read_text(encoding="utf-8") == "not this step's\n"


def test_h9_the_step_is_called_msw_and_the_step_modules_are_split():
    assert list(codegen.STEPS) == ["python", "ts", "msw", "check"]
    modules = {}
    for name in ("codegen_python", "codegen_ts", "codegen_msw"):
        try:
            modules[name] = importlib.import_module(f"scripts.contracts.{name}")
        except ModuleNotFoundError as error:
            pytest.fail(f"scripts.contracts.{name} is missing: {error}")
    assert codegen.generate_msw is msw().generate_msw
    assert codegen.generate_msw is modules["codegen_msw"].generate_msw


def test_own1_a_second_run_writes_the_same_bytes(tmp_path):
    # The steps are regenerated in place, so a second run must not change a byte.
    first, second = tmp_path / "first", tmp_path / "second"
    msw().generate_msw(first, API, examples(tmp_path / "examples"))
    msw().generate_msw(second, API, examples(tmp_path / "examples"))
    assert files_under(second) == FILES
    for name in FILES:
        assert (second / name).read_bytes() == (first / name).read_bytes(), name


def test_own2_each_example_body_is_served_by_its_handler(tmp_path):
    # The default case is the `ok` example and `problem-409` is served on selection:
    # their bodies must reach the handlers, not only the operation names.
    msw().generate_msw(tmp_path, API, examples(tmp_path / "examples"))
    handlers = (tmp_path / "msw/handlers.ts").read_text(encoding="utf-8")
    for body in ("Ada", "swarm", "run_exists", "artifact_id"):
        assert body in handlers, body


def test_c1_an_operation_without_an_ok_example_is_refused_and_nothing_is_written(tmp_path):
    root = examples(tmp_path / "examples")
    (root / "control-plane/runs/startRun.ok.yaml").unlink()
    output = tmp_path / "out"
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(output, API, root)
    assert "operation startRun has no ok example" in str(caught.value)
    assert not output.exists()


def test_c2_an_operation_with_no_example_is_refused(tmp_path):
    root = examples(tmp_path / "examples")
    (root / "control-plane/me/getMe.ok.yaml").unlink()
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(tmp_path / "out", API, root)
    assert "operation getMe has no example" in str(caught.value)


def test_c3_a_duplicate_case_is_refused(tmp_path):
    root = examples(tmp_path / "examples")
    write(
        root / "control-plane/me2/getMe.ok.yaml",
        (root / "control-plane/me/getMe.ok.yaml").read_text(encoding="utf-8"),
    )
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(tmp_path / "out", API, root)
    assert "duplicate cases" in str(caught.value)


def test_c4_an_example_for_an_unknown_operation_is_refused(tmp_path):
    root = examples(tmp_path / "examples")
    write(root / "control-plane/me/nope.ok.yaml", "value: {}\n")
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(tmp_path / "out", API, root)
    assert "no operation nope" in str(caught.value)


def test_c5_an_example_that_is_not_an_example_object_is_refused(tmp_path):
    root = examples(tmp_path / "examples")
    write(root / "control-plane/me/getMe.ok.yaml", "summary: no value here\n")
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(tmp_path / "out", API, root)
    assert "not an Example Object" in str(caught.value)


def test_c6_a_case_naming_an_undeclared_response_is_refused(tmp_path):
    root = examples(tmp_path / "examples")
    write(root / "control-plane/me/getMe.problem-404.yaml", "value: {status: 404}\n")
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(tmp_path / "out", API, root)
    assert "operation declares no 404 response" in str(caught.value)


def test_c7_a_failing_step_leaves_the_target_as_it_was(tmp_path, monkeypatch, capsys):
    home = tmp_path / "generated"
    (home / "msw").mkdir(parents=True)
    (home / "msw/handlers.ts").write_text("old\n", encoding="utf-8")
    monkeypatch.setattr(codegen, "MSW_DIR", home / "msw", raising=False)

    def broken(*args, **kwargs):
        raise codegen.CodegenError("the msw step broke")

    monkeypatch.setattr(codegen, "generate_msw", broken, raising=False)
    assert codegen.main(["msw"]) == 1
    assert capsys.readouterr().err == "the msw step broke\n"
    assert files_under(home) == ["msw/handlers.ts"]
    assert (home / "msw/handlers.ts").read_text(encoding="utf-8") == "old\n"


def test_c8_example_text_that_typescript_must_escape_is_escaped(tmp_path):
    root = examples(tmp_path / "examples")
    write(
        root / "control-plane/me/getMe.ok.yaml",
        yaml.safe_dump(
            {
                "value": {
                    "id": "quote' double\" back\\slash ` ${dollar}",
                    "name": "line\nbreak",
                }
            },
            sort_keys=False,
        ),
    )
    home = frontend(tmp_path / "dashboard")
    generated = home / "src/api/generated"
    codegen.generate_ts(generated, API)
    msw().generate_msw(generated, API, root)
    run = vitest_msw(home)
    assert run.returncode == 0, run.stdout + run.stderr


def test_h10_the_generated_handlers_typecheck(tmp_path):
    home = dashboard(tmp_path)
    checked = node(
        home,
        str(codegen.REPO_ROOT / "node_modules" / "typescript" / "bin" / "tsc"),
        "-p",
        "tsconfig.json",
        "--noEmit",
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr


def test_c9_an_example_with_a_bad_file_name_is_refused(tmp_path):
    root = examples(tmp_path / "examples")
    write(root / "control-plane/me/not-an-example.yaml", "value: {}\n")
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(tmp_path / "out", API, root)
    assert "not an example file name" in str(caught.value)


def test_c10_a_case_whose_status_is_not_a_number_is_refused(tmp_path):
    api = tmp_path / "api"
    write(
        api / "control-plane/openapi.yaml",
        yaml.safe_dump(
            {
                "openapi": "3.1.0",
                "info": {"title": "control plane", "version": "1.0.0"},
                "servers": [{"url": "/api/v1"}],
                "paths": {
                    "/x": {
                        "get": {
                            "operationId": "x",
                            "responses": {"2xx": {"description": "any success"}},
                        }
                    }
                },
            },
            sort_keys=False,
        ),
    )
    write(
        api / "data-plane/openapi.yaml",
        yaml.safe_dump(
            {
                "openapi": "3.1.0",
                "info": {"title": "data plane", "version": "1.0.0"},
                "servers": [{"url": "/data/v1"}],
                "paths": {},
            },
            sort_keys=False,
        ),
    )
    root = tmp_path / "examples"
    write(root / "control-plane/x/x.2xx.yaml", "value: {}\n")
    (root / "data-plane").mkdir(parents=True)
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(tmp_path / "out", api, root)
    assert "MSW needs a concrete status, not 2xx" in str(caught.value)


def empty_planes(tmp_path):
    """A contract without an operation and an empty examples directory per plane."""
    api = tmp_path / "api"
    examples_dir = tmp_path / "examples"
    for plane, url in (("control-plane", "/api/v1"), ("data-plane", "/data/v1")):
        write(
            api / plane / "openapi.yaml",
            yaml.safe_dump(
                {
                    "openapi": "3.1.0",
                    "info": {"title": plane, "version": "1.0.0"},
                    "servers": [{"url": url}],
                    "paths": {},
                },
                sort_keys=False,
            ),
        )
        (examples_dir / plane).mkdir(parents=True)
    return api, examples_dir


def test_c11_planes_without_an_operation_give_no_handler_and_no_import(tmp_path):
    api, examples_dir = empty_planes(tmp_path)
    msw().generate_msw(tmp_path / "out", api, examples_dir)
    lines = (tmp_path / "out/msw/handlers.ts").read_text(encoding="utf-8").splitlines()
    assert lines[:2] == [HEADER, f"// source: api/control-plane, api/data-plane{REGENERATE}"]
    assert [line for line in lines if line and not line.startswith("//")] == [
        "export const handlers = []"
    ]


def test_c12_the_frontends_typecheck_judges_the_generated_coverage_test(tmp_path):
    home = dashboard(tmp_path)
    tsc = str(codegen.REPO_ROOT / "node_modules" / "typescript" / "bin" / "tsc")
    listed = node(home, tsc, "-p", "tsconfig.json", "--listFilesOnly")
    assert listed.returncode == 0, listed.stdout + listed.stderr
    assert any(
        line.endswith("/src/api/generated/msw/coverage.test.ts")
        for line in listed.stdout.splitlines()
    ), listed.stdout
    checked = node(home, tsc, "-p", "tsconfig.json", "--noEmit")
    assert checked.returncode == 0, checked.stdout + checked.stderr


def contract(tmp_path, paths):
    """A two-plane contract whose control plane holds `paths`; both examples directories exist."""
    api = tmp_path / "api"
    for plane, url, operations in (
        ("control-plane", "/api/v1", paths),
        ("data-plane", "/data/v1", {}),
    ):
        write(
            api / plane / "openapi.yaml",
            yaml.safe_dump(
                {
                    "openapi": "3.1.0",
                    "info": {"title": plane, "version": "1.0.0"},
                    "servers": [{"url": url}],
                    "paths": operations,
                },
                sort_keys=False,
            ),
        )
    examples_dir = tmp_path / "examples"
    for plane in ("control-plane", "data-plane"):
        (examples_dir / plane).mkdir(parents=True)
    return api, examples_dir


def test_c13_a_trace_operation_is_refused_and_nothing_is_written(tmp_path):
    api, examples_dir = contract(
        tmp_path,
        {"/x": {"trace": {"operationId": "x", "responses": {"200": {"description": "ok"}}}}},
    )
    write(examples_dir / "control-plane/x/x.ok.yaml", "value: {}\n")
    output = tmp_path / "out"
    with pytest.raises(codegen.CodegenError) as caught:
        msw().generate_msw(output, api, examples_dir)
    assert "operation x uses TRACE" in str(caught.value)
    assert "fetch refuses TRACE" in str(caught.value)
    assert not output.exists()


def test_c14_a_204_example_is_served_through_the_generated_client(tmp_path):
    api, examples_dir = contract(
        tmp_path,
        {"/x": {"delete": {"operationId": "x", "responses": {"204": {"description": "gone"}}}}},
    )
    write(examples_dir / "control-plane/x/x.ok.yaml", "value: null\n")
    home = frontend(tmp_path / "dashboard")
    generated = home / "src/api/generated"
    codegen.generate_ts(generated, api)
    msw().generate_msw(generated, api, examples_dir)
    wanted = coverage_test_count(home)
    run = vitest_msw(home)
    assert run.returncode == 0, run.stdout + run.stderr
    assert re.search(rf"^\s*Tests\s+{wanted} passed", run.stdout, re.M), run.stdout


def test_c15_a_secure_cookie_redirect_example_is_served_over_https(tmp_path):
    api, examples_dir = contract(
        tmp_path,
        {
            "/login/callback": {
                "get": {
                    "operationId": "completeLogin",
                    "responses": {"302": {"description": "redirect"}},
                }
            }
        },
    )
    write(
        examples_dir / "control-plane/login/completeLogin.ok.yaml",
        (
            "value: null\n"
            "x-kroker-status: 302\n"
            "x-kroker-headers:\n"
            "  Location: /\n"
            "  Set-Cookie: kroker_session=synthetic; Path=/; HttpOnly; Secure; SameSite=Lax\n"
        ),
    )
    home = frontend(tmp_path / "dashboard")
    generated = home / "src/api/generated"
    codegen.generate_ts(generated, api)
    msw().generate_msw(generated, api, examples_dir)
    coverage = (generated / "msw" / "coverage.test.ts").read_text(encoding="utf-8")
    assert "https://kroker.test" in coverage
    run = vitest_msw(home)
    assert run.returncode == 0, run.stdout + run.stderr
