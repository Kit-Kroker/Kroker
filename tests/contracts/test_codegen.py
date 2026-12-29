import importlib
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

import pydantic
import pytest
import yaml

import scripts.contracts.codegen as codegen
from scripts.contracts.bundle import BundleError

FIXTURES = Path(__file__).parent / "fixtures" / "codegen"
API = FIXTURES / "api"
TOOLS = API / "agent-gateway" / "tools"
BROKEN = API / "agent-gateway" / "broken"
HEADER = "# generated — do not edit"
REGENERATE = " — regenerate with `python -m scripts.contracts.codegen python`"
DOMAINS = {"Mode": "work", "Run": "work", "Project": "projects"}


def document(name: str) -> dict:
    """A fixture document."""
    return yaml.safe_load((FIXTURES / name).read_text(encoding="utf-8"))


def relative(files: list[Path], root: Path) -> list[str]:
    return [str(path.relative_to(root)) for path in files]


def refusal(call: Callable[[], object]) -> str:
    """The message of the `CodegenError` `call` raises; fails when there is none."""
    with pytest.raises(codegen.CodegenError) as caught:
        call()
    return str(caught.value)


from tests.contracts.test_codegen_t74 import isolate_kroker_api as imported


@pytest.fixture(scope="module")
def standard(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """`output` holding the fixture plane and the fixture tools, generated once."""
    output = tmp_path_factory.mktemp("standard")
    codegen.generate_plane(document("control-plane.yaml"), "control-plane", output, DOMAINS)
    codegen.generate_tools(TOOLS, output, API)
    return output


def test_h1_a_plane_gets_a_module_per_domain_and_one_for_the_shared_schemas(standard):
    plane = standard / "kroker_api" / "control_plane"
    assert relative(sorted(plane.rglob("*.py")), standard) == [
        "kroker_api/control_plane/__init__.py",
        "kroker_api/control_plane/core.py",
        "kroker_api/control_plane/projects.py",
        "kroker_api/control_plane/work.py",
    ]


def test_h2_every_generated_file_opens_with_the_header_and_names_its_source(standard):
    source = f"# source: api/control-plane/openapi.yaml{REGENERATE}"
    for path in sorted((standard / "kroker_api" / "control_plane").glob("*.py")):
        assert path.read_text(encoding="utf-8").splitlines()[:2] == [HEADER, source], path
    package = (standard / "kroker_api/control_plane/__init__.py").read_text(encoding="utf-8")
    assert package == f"{HEADER}\n{source}\n"


def test_h3_a_generated_model_imports_and_validates_an_example(standard):
    with imported(standard) as module:
        work = module("kroker_api.control_plane.work")
        run = work.Run.model_validate({"run_id": "run_1", "mode": "single"})
        assert run.run_id == "run_1"
        assert run.mode is work.Mode.single
        assert [member.value for member in work.Mode] == ["single", "swarm"]


def test_h4_the_models_are_pydantic_v2_models_of_their_own_module(standard):
    with imported(standard) as module:
        work = module("kroker_api.control_plane.work")
        core = module("kroker_api.control_plane.core")
        assert pydantic.VERSION.startswith("2.")
        assert issubclass(work.Run, pydantic.BaseModel)
        assert issubclass(work.Mode, pydantic.BaseModel) is False  # an enum stays an enum
        assert work.Run.__module__ == "kroker_api.control_plane.work"
        assert list(core.Problem.model_fields) == ["status"]


def test_h5_the_constraints_of_the_contract_hold(standard):
    with imported(standard) as module:
        work = module("kroker_api.control_plane.work")
        core = module("kroker_api.control_plane.core")
        with pytest.raises(pydantic.ValidationError) as caught:
            work.Run.model_validate({"run_id": "x", "mode": "single"})
        assert [error["type"] for error in caught.value.errors()] == ["string_pattern_mismatch"]
        with pytest.raises(pydantic.ValidationError) as caught:
            core.Problem.model_validate({"status": 99})
        assert [error["type"] for error in caught.value.errors()] == ["greater_than_equal"]


def test_h6_a_missing_required_field_is_refused(standard):
    with imported(standard) as module:
        with pytest.raises(pydantic.ValidationError) as caught:
            module("kroker_api.control_plane.work").Run.model_validate({"run_id": "run_1"})
        assert [(error["loc"], error["type"]) for error in caught.value.errors()] == [
            (("mode",), "missing")
        ]


def test_h7_a_model_holds_the_other_domains_model_not_a_copy_of_it(standard):
    with imported(standard) as module:
        work = module("kroker_api.control_plane.work")
        project = module("kroker_api.control_plane.projects").Project.model_validate(
            {"name": "apollo", "run": {"run_id": "run_2", "mode": "swarm"}}
        )
        assert isinstance(project.run, work.Run)
        assert project.run.mode is work.Mode.swarm


def test_h8_without_domains_every_schema_is_shared(tmp_path):
    written = codegen.generate_plane(document("control-plane.yaml"), "ingest", tmp_path)
    assert relative(written, tmp_path) == [
        "kroker_api/ingest/__init__.py",
        "kroker_api/ingest/core.py",
    ]
    with imported(tmp_path) as module:
        core = module("kroker_api.ingest.core")
        own = [
            name
            for name, value in vars(core).items()
            if getattr(value, "__module__", None) == core.__name__
        ]
        assert sorted(own) == ["Mode", "Problem", "Project", "Run"]


def test_h9_qualify_names_each_schema_after_its_domain_and_its_references_follow():
    original = document("control-plane.yaml")
    renamed = codegen.qualify(original, DOMAINS)
    assert list(renamed["components"]["schemas"]) == [
        "core.Problem",
        "work.Mode",
        "work.Run",
        "projects.Project",
    ]
    assert renamed["components"]["schemas"]["work.Run"]["properties"]["mode"] == {
        "$ref": "#/components/schemas/work.Mode"
    }
    response = renamed["components"]["responses"]["Projects"]["content"]["application/json"]
    assert response["schema"] == {"$ref": "#/components/schemas/projects.Project"}
    assert list(original["components"]["schemas"]) == ["Problem", "Mode", "Run", "Project"]


def test_h9b_a_reference_is_followed_at_any_depth_and_only_when_it_names_a_schema():
    schema = {
        "properties": {
            "deep": {"$ref": "#/components/schemas/Run/properties/mode"},
            "any": {"anyOf": [{"$ref": "#/components/schemas/Mode"}, {"type": "null"}]},
            "response": {"$ref": "#/components/responses/Run"},
            "file": {"$ref": "other.yaml#/Run"},
        }
    }
    renamed = codegen.qualify(
        {"components": {"schemas": {"Run": {}, "Mode": {}, "R": schema}}}, {"Run": "work"}
    )
    assert renamed["components"]["schemas"]["core.R"] == {
        "properties": {
            "deep": {"$ref": "#/components/schemas/work.Run/properties/mode"},
            "any": {"anyOf": [{"$ref": "#/components/schemas/core.Mode"}, {"type": "null"}]},
            "response": {"$ref": "#/components/responses/Run"},
            "file": {"$ref": "other.yaml#/Run"},
        }
    }
    assert schema["properties"]["deep"] == {"$ref": "#/components/schemas/Run/properties/mode"}


def test_h10_a_schema_belongs_to_the_directory_that_defines_it():
    domains = codegen.schema_domains(FIXTURES / "tree" / "control-plane")
    assert domains == {
        "Mode": "work",
        "Run": "work",
        "Project": "projects",
        "Token": "agent_access",
    }


@pytest.mark.parametrize(
    ("name", "module"),
    [
        ("agent-access", "agent_access"),
        ("board.claim", "board_claim"),
        ("data-plane", "data_plane"),
    ],
)
def test_h11_a_module_name_is_an_identifier(name, module):
    assert codegen.module_name(name) == module


def test_h12_a_tool_becomes_one_operation_with_its_input_as_the_request_body():
    tool = TOOLS / "board.claim.yaml"
    post = codegen.tool_document(tool, API)["paths"]["/"]["post"]
    spec = yaml.safe_load(tool.read_text(encoding="utf-8"))
    assert post["operationId"] == "board_claim"
    assert post["requestBody"]["content"]["application/json"]["schema"] == spec["input"]
    assert post["responses"]["200"]["content"]["application/json"]["schema"] == spec["output"]
    assert codegen.tool_document(tool, API)["components"] == {"schemas": {}}


def test_h13_a_tools_reference_to_a_shared_schema_becomes_a_component():
    doc = codegen.tool_document(TOOLS / "brain.read.yaml", API)
    schema = doc["paths"]["/"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert schema["properties"]["project"] == {"$ref": "#/components/schemas/ProjectRef"}
    assert schema["properties"]["scope"] == {
        "anyOf": [{"type": "null"}, {"$ref": "#/components/schemas/Owner"}]
    }
    assert list(doc["components"]["schemas"]) == ["ProjectRef", "Owner"]
    assert doc["components"]["schemas"]["ProjectRef"]["properties"]["owner"] == {
        "$ref": "#/components/schemas/Owner"
    }


def test_h14_a_tool_gets_a_module_of_its_own(tmp_path):
    files = codegen.generate_tools(TOOLS, tmp_path, API)
    assert relative(files, tmp_path) == [
        "kroker_api/agent_gateway/__init__.py",
        "kroker_api/agent_gateway/board_claim.py",
        "kroker_api/agent_gateway/brain_read.py",
        "kroker_api/agent_gateway/cycle_walk.py",
    ]
    module = (tmp_path / "kroker_api/agent_gateway/board_claim.py").read_text(encoding="utf-8")
    assert module.splitlines()[:2] == [
        HEADER,
        f"# source: api/agent-gateway/tools/board.claim.yaml{REGENERATE}",
    ]
    package = (tmp_path / "kroker_api/agent_gateway/__init__.py").read_text(encoding="utf-8")
    assert package == f"{HEADER}\n# source: api/agent-gateway/tools{REGENERATE}\n"


def test_h15_the_models_of_a_tool_validate_its_input_and_its_output(standard):
    with imported(standard) as module:
        board_claim = module("kroker_api.agent_gateway.board_claim")
        request = board_claim.BoardClaimRequest.model_validate(
            {"task": "T-1", "filter": {"state": "done"}}
        )
        assert request.task == "T-1"
        assert request.filter.state is board_claim.State.done
        assert list(board_claim.BoardClaimResponse.model_fields) == ["ok"]
        brain_read = module("kroker_api.agent_gateway.brain_read")
        request = brain_read.BrainReadRequest.model_validate(
            {"project": {"id": "prj_1", "owner": {"name": "n"}}}
        )
        assert isinstance(request.project.owner, brain_read.Owner)
        assert request.project.owner.name == "n"


def test_h16_a_directory_without_tools_gives_the_package_and_nothing_else(tmp_path):
    written = codegen.generate_tools(FIXTURES / "no-such-directory", tmp_path, API)
    assert relative(written, tmp_path) == ["kroker_api/agent_gateway/__init__.py"]
    package = (tmp_path / "kroker_api/agent_gateway/__init__.py").read_text(encoding="utf-8")
    assert package == f"{HEADER}\n# source: api/agent-gateway/tools{REGENERATE}\n"


def test_h17_a_second_run_writes_the_same_bytes(tmp_path):
    first = codegen.generate_plane(
        document("control-plane.yaml"), "control-plane", tmp_path, DOMAINS
    )
    before = {path: path.read_bytes() for path in first}
    again = codegen.generate_plane(
        document("control-plane.yaml"), "control-plane", tmp_path, DOMAINS
    )
    assert again == first
    assert {path: path.read_bytes() for path in again} == before


def test_h17b_the_tools_too_are_written_the_same_twice(tmp_path):
    first = codegen.generate_tools(TOOLS, tmp_path, API)
    before = {path: path.read_bytes() for path in first}
    again = codegen.generate_tools(TOOLS, tmp_path, API)
    assert again == first
    assert {path: path.read_bytes() for path in again} == before


def test_h18_sync_makes_the_target_hold_exactly_the_files_of_the_source(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    (source / "pkg/a").mkdir(parents=True)
    (source / "pkg/a/one.py").write_text("new\n")
    (source / "pkg/two.py").write_text("same\n")
    (target / "pkg/a").mkdir(parents=True)
    (target / "pkg/a/one.py").write_text("old\n")
    (target / "pkg/two.py").write_text("same\n")
    (target / "pkg/gone/deep").mkdir(parents=True)
    (target / "pkg/gone/deep/old.py").write_text("x\n")
    (target / "pkg/__pycache__").mkdir()
    (target / "pkg/__pycache__/two.cpython-314.pyc").write_bytes(b"\x00")
    assert codegen.sync(source, target) == ([Path("pkg/a/one.py")], [Path("pkg/gone/deep/old.py")])
    files = sorted(relative([path for path in target.rglob("*") if path.is_file()], target))
    assert files == ["pkg/__pycache__/two.cpython-314.pyc", "pkg/a/one.py", "pkg/two.py"]
    assert (target / "pkg/a/one.py").read_text(encoding="utf-8") == "new\n"
    assert not (target / "pkg/gone").exists()
    assert codegen.sync(source, target) == ([], [])
    assert codegen.sync(source, tmp_path / "fresh") == (
        [Path("pkg/a/one.py"), Path("pkg/two.py")],
        [],
    )


def test_h19_the_python_step_regenerates_the_package_directory(tmp_path, monkeypatch, capsys):
    home = tmp_path / "kroker_api"
    monkeypatch.setattr(codegen, "PACKAGE_DIR", home)

    def generate(output, api=None):
        (output / "kroker_api/x").mkdir(parents=True)
        (output / "kroker_api/x/a.py").write_text("a\n")
        return [Path("kroker_api/x/a.py")]

    monkeypatch.setattr(codegen, "generate", generate)
    assert codegen.main(["python"]) == 0
    assert relative([path for path in home.rglob("*") if path.is_file()], home) == ["x/a.py"]
    assert (
        capsys.readouterr().out
        == "python codegen ok: 1 files in src/kroker_api (1 written, 0 removed)\n"
    )
    assert codegen.main(["python"]) == 0
    assert (
        capsys.readouterr().out
        == "python codegen ok: 1 files in src/kroker_api (0 written, 0 removed)\n"
    )
    ran: list[str] = []
    monkeypatch.setattr(codegen, "STEPS", {**codegen.STEPS, "second": lambda: ran.append("second")})
    assert codegen.main(["python", "second"]) == 0
    assert ran == ["second"]


def test_h20_main_refuses_what_it_does_not_know_before_running_anything(monkeypatch, capsys):
    monkeypatch.setattr(codegen, "generate", lambda *args: pytest.fail("the python step ran"))
    assert codegen.main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "usage: codegen.py <step>... — steps: python, ts, msw, check\n"
    assert codegen.main(["python", "no-such-step"]) == 2
    assert (
        capsys.readouterr().err == "usage: codegen.py <step>... — steps: python, ts, msw, check; "
        "no such step: no-such-step\n"
    )


def test_h21_ruff_leaves_the_generated_package_alone_and_mypy_keeps_it():
    config = tomllib.loads((codegen.REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "src/kroker_api" in config["tool"]["ruff"]["extend-exclude"]
    assert config["tool"]["mypy"]["files"] == ["src"]
    assert "exclude" not in config["tool"]["mypy"]


def test_h22_the_generated_package_type_checks_under_mypy(standard):
    run = subprocess.run(
        [sys.executable, "-m", "mypy", "--python-version", "3.13", "kroker_api"],
        cwd=standard,
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr


def test_h23_generate_bundles_the_planes_then_the_tools_then_the_package_itself(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(codegen, "PLANES", ("control-plane",))
    seen: list[Path] = []
    monkeypatch.setattr(codegen, "schema_domains", lambda plane: seen.append(plane) or {})
    written = codegen.generate(tmp_path, API)
    assert relative(written, tmp_path) == [
        "kroker_api/__init__.py",
        "kroker_api/_base.py",
        "kroker_api/_emit.py",
        "kroker_api/agent_gateway/__init__.py",
        "kroker_api/agent_gateway/board_claim.py",
        "kroker_api/agent_gateway/brain_read.py",
        "kroker_api/agent_gateway/cycle_walk.py",
        "kroker_api/control_plane/__init__.py",
        "kroker_api/control_plane/_components.json",
        "kroker_api/control_plane/_contract.json",
        "kroker_api/control_plane/_examples.json",
    ]
    assert seen == [API / "control-plane"]
    top = (tmp_path / "kroker_api/__init__.py").read_text(encoding="utf-8").splitlines()
    assert top[:2] == [HEADER, f"# source: api/{REGENERATE}"]
    assert top[2] == '"""The contract\'s data types, generated from ``api/`` — do not edit.'


@pytest.mark.parametrize("name", ["a.b", "a/b", "a~b", "a b"])
def test_c1_a_schema_name_must_be_plain(name):
    assert refusal(lambda: codegen.qualify({"components": {"schemas": {name: {}}}}, {})) == (
        f"schema name {name!r} is not a plain name"
    )
    plain = codegen.qualify({"components": {"schemas": {"Run_mode-x": {}}}}, {})
    assert list(plain["components"]["schemas"]) == ["core.Run_mode-x"]


def test_c2_what_is_not_a_mapping_is_refused():
    assert refusal(lambda: codegen.qualify({"components": {"schemas": ["Run"]}}, {})) == (
        "components.schemas is not a mapping"
    )
    assert refusal(lambda: codegen.qualify([], {})) == "the document is not a mapping"


def test_c3_a_reference_to_a_schema_the_document_does_not_define_is_refused():
    schema = {
        "properties": {
            "zeta": {"$ref": "#/components/schemas/Zeta"},
            "deep": {"$ref": "#/components/schemas/Alpha/properties/x"},
        }
    }
    assert refusal(lambda: codegen.qualify({"components": {"schemas": {"Run": schema}}}, {})) == (
        "the document refers to schemas it does not define: Alpha, Zeta"
    )


@pytest.mark.parametrize(
    ("name", "quoted"),
    [
        ("123", "'123'"),
        ("class", "'class'"),
        ("_private", "'_private'"),
        ("-x", "'-x'"),
        ("", "''"),
        ("9bad", "'9bad'"),
    ],
)
def test_c4_what_cannot_be_a_module_name_is_refused(name, quoted):
    assert refusal(lambda: codegen.module_name(name)) == f"{quoted} cannot be a module name"


def test_c5_a_plane_whose_name_is_not_a_module_name_writes_nothing(tmp_path):
    assert refusal(lambda: codegen.generate_plane(document("empty.yaml"), "class", tmp_path)) == (
        "'class' cannot be a module name"
    )
    assert not (tmp_path / "kroker_api").exists()


def test_c6_schema_domains_refuses_what_it_cannot_read_as_a_domain(tmp_path):
    def plane(name: str, files: dict[str, str]) -> Path:
        for file, text in files.items():
            path = tmp_path / name / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return tmp_path / name

    base = "components/schemas"
    first, second, unique = (
        f"{base}/work/Run.yaml",
        f"{base}/lab/Run.yaml",
        f"{base}/work/Only.yaml",
    )
    tree = plane(
        "twice",
        {
            first: "Run: {type: object}\n",
            second: "Run: {type: string}\n",
            unique: "Only: {type: object}\n",
        },
    )
    assert codegen.schema_domains(tree) == {"Only": "work"}
    bad_dir = plane("digits", {f"{base}/9bad/Run.yaml": "Run: {type: object}\n"})
    assert refusal(lambda: codegen.schema_domains(bad_dir)) == "'9bad' cannot be a module name"
    for name, text, complaint in (
        ("list", "- a\n- b\n", "not a mapping"),
        ("number", "1: {type: object}\n", "holds a key that is not a string"),
    ):
        odd = plane(name, {f"{base}/work/Run.yaml": text})
        file = odd / base / "work" / "Run.yaml"
        with pytest.raises(codegen.CodegenError) as caught:
            codegen.schema_domains(odd)
        assert str(caught.value) == f"{file}: {complaint}"
    torn = plane("torn", {f"{base}/work/Run.yaml": "Run: [1\n"})
    torn_file = re.escape(str(torn / base / "work" / "Run.yaml"))
    with pytest.raises(codegen.CodegenError, match=rf"^{torn_file}: cannot be read as YAML: "):
        codegen.schema_domains(torn)
    bare = plane("bare", {"openapi.yaml": "openapi: 3.1.0\n"})
    assert codegen.schema_domains(bare) == {}


def test_c7_a_plane_without_a_schema_gets_its_init_and_nothing_else(tmp_path):
    written = codegen.generate_plane(document("empty.yaml"), "data-plane", tmp_path)
    assert relative(written, tmp_path) == ["kroker_api/data_plane/__init__.py"]
    package = (tmp_path / "kroker_api/data_plane/__init__.py").read_text(encoding="utf-8")
    assert package == f"{HEADER}\n# source: api/data-plane/openapi.yaml{REGENERATE}\n"


def test_c8_a_module_the_contract_no_longer_gives_is_not_left_behind(tmp_path):
    stale = tmp_path / "kroker_api/control_plane/gone.py"
    stale.parent.mkdir(parents=True)
    stale.write_text("class Gone: ...\n")
    written = codegen.generate_plane(
        document("control-plane.yaml"), "control-plane", tmp_path, DOMAINS
    )
    assert relative(written, tmp_path) == [
        "kroker_api/control_plane/__init__.py",
        "kroker_api/control_plane/core.py",
        "kroker_api/control_plane/projects.py",
        "kroker_api/control_plane/work.py",
    ]
    assert not stale.exists()
    tool_stale = tmp_path / "kroker_api/agent_gateway/gone.py"
    tool_stale.parent.mkdir(parents=True)
    tool_stale.write_text("x = 1\n")
    assert relative(
        codegen.generate_tools(FIXTURES / "no-such-directory", tmp_path, API), tmp_path
    ) == ["kroker_api/agent_gateway/__init__.py"]
    assert not tool_stale.exists()


def test_c9_a_failure_of_the_generator_is_reported_by_its_source(tmp_path):
    with pytest.raises(
        codegen.CodegenError,
        match=r"(?s)^datamodel-codegen failed for api/x/openapi.yaml:\n.*core\.X",
    ):
        codegen.generate_plane({"components": {"schemas": {"X": 42}}}, "x", tmp_path)
    assert not list((tmp_path / "kroker_api/x").glob("*.py"))


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        (
            "bad.deep",
            "'../schemas.yaml#/ProjectRef/properties/id': a tool names a whole schema, "
            "as <schema file>#/<Name>",
        ),
        ("bad.dotted", "'../dot.yaml#/a.b': schema name 'a.b' is not a plain name"),
        (
            "bad.missing-schema",
            "'../schemas.yaml#/Missing': {broken}/schemas.yaml defines no schema Missing",
        ),
        (
            "bad.nopointer",
            "'../schemas.yaml': a tool names a whole schema, as <schema file>#/<Name>",
        ),
        ("bad.notref", "$ref must be a string, not 42"),
        ("bad.outside", "'../../../../README.md#/x': not a file under api/"),
        ("bad.selfref", "'#/x': a tool schema may not reference itself"),
        (
            "bad.name",
            "{broken}/bad.name/bad.name.yaml: names its tool 'other.name'; the file is 'bad.name'",
        ),
        ("bad.noinput", "{broken}/bad.noinput/bad.noinput.yaml: `input` is not a JSON Schema"),
        ("bad.output", "{broken}/bad.output/bad.output.yaml: `output` is not a JSON Schema"),
    ],
)
def test_c10_a_broken_tool_is_refused_with_the_reason(case, reason):
    tool = BROKEN / case / f"{case}.yaml"
    assert refusal(lambda: codegen.tool_document(tool, API)) == reason.format(broken=BROKEN)


def test_c11_a_tool_referencing_a_file_that_is_not_there_is_refused():
    tool = BROKEN / "bad.missing-file" / "bad.missing-file.yaml"
    file = BROKEN / "no-such.yaml"
    with pytest.raises(
        codegen.CodegenError, match=rf"^{re.escape(str(file))}: cannot be read as YAML: "
    ):
        codegen.tool_document(tool, API)


def test_c12_two_tools_may_not_give_one_module(tmp_path):
    assert refusal(lambda: codegen.generate_tools(BROKEN / "collision", tmp_path, API)) == (
        f"{BROKEN}/collision/board_claim.yaml: gives the module board_claim, "
        f"as {BROKEN}/collision/board.claim.yaml does"
    )
    assert not (tmp_path / "kroker_api/agent_gateway/__init__.py").exists()  # the run stopped


def test_c13_a_schema_met_in_two_files_is_refused_across_tools(tmp_path):
    expected = (
        "'../../../control-plane/components/schemas/other/other.yaml#/Owner': schema Owner is also "
        f"defined in {FIXTURES}/api/control-plane/components/schemas/core/core.yaml"
    )
    assert (
        refusal(lambda: codegen.generate_tools(BROKEN / "two-sources", tmp_path, API)) == expected
    )


def test_c14_two_schemas_that_reference_each_other_end_in_a_document():
    doc = codegen.tool_document(TOOLS / "cycle.walk.yaml", API)
    schemas = doc["components"]["schemas"]
    assert list(schemas) == ["A", "B"]
    assert schemas["A"]["properties"]["next"] == {"$ref": "#/components/schemas/B"}
    assert schemas["B"]["properties"]["back"] == {"$ref": "#/components/schemas/A"}
    body = doc["paths"]["/"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert body["properties"]["start"] == {"$ref": "#/components/schemas/A"}


def test_c15_sync_from_an_empty_source_empties_the_target_but_for_the_cache(tmp_path):
    target = tmp_path / "target"
    (target / "pkg/__pycache__").mkdir(parents=True)
    (target / "pkg/b.py").write_text("b\n")
    (target / "pkg/a.py").write_text("a\n")
    (target / "pkg/__pycache__/a.cpython-314.pyc").write_bytes(b"\x00")
    (tmp_path / "empty").mkdir()
    assert codegen.sync(tmp_path / "empty", target) == ([], [Path("pkg/b.py"), Path("pkg/a.py")])
    assert relative([path for path in target.rglob("*") if path.is_file()], target) == [
        "pkg/__pycache__/a.cpython-314.pyc"
    ]


def test_c16_a_failing_step_is_reported_and_stops_the_run(monkeypatch, capsys):
    def broken(output, api=None):
        raise codegen.CodegenError("the contract is broken")

    monkeypatch.setattr(codegen, "generate", broken)
    monkeypatch.setattr(
        codegen, "STEPS", {"python": codegen.step_python, "later": lambda: pytest.fail("ran")}
    )
    assert codegen.main(["python", "later"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "the contract is broken\n"

    def unbundlable(output, api=None):
        raise BundleError("redocly bundle failed for x")

    monkeypatch.setattr(codegen, "generate", unbundlable)
    assert codegen.main(["python"]) == 1
    assert capsys.readouterr().err == "redocly bundle failed for x\n"
    monkeypatch.setattr(
        codegen, "STEPS", {"first": lambda: 3, "second": lambda: pytest.fail("ran")}
    )
    assert codegen.main(["first", "second"]) == 3


def test_c18_a_generator_that_cannot_start_or_does_not_answer_is_reported(tmp_path, monkeypatch):
    seen: list[dict] = []

    def explode(*args, **kwargs):
        raise OSError("no such interpreter")

    def hang(*args, **kwargs):
        seen.append(kwargs)
        raise subprocess.TimeoutExpired(cmd="datamodel-codegen", timeout=120)

    def plane():
        return codegen.generate_plane(
            document("control-plane.yaml"), "control-plane", tmp_path, DOMAINS
        )

    monkeypatch.setattr(codegen.subprocess, "run", explode)
    assert refusal(plane) == "could not run datamodel-codegen: no such interpreter"
    monkeypatch.setattr(codegen.subprocess, "run", hang)
    assert (
        refusal(plane)
        == "datamodel-codegen timed out after 120s for api/control-plane/openapi.yaml"
    )
    assert seen[-1]["timeout"] == 120


def test_c17_both_entry_points_refuse_an_unknown_step():
    for command in (
        [sys.executable, "-m", "scripts.contracts.codegen", "no-such-step"],
        [sys.executable, "scripts/contracts/codegen.py", "no-such-step"],
    ):
        run = subprocess.run(
            command, cwd=codegen.REPO_ROOT, capture_output=True, text=True, check=False
        )
        assert run.returncode == 2, run.stderr
        assert (
            run.stderr == "usage: codegen.py <step>... — steps: python, ts, msw, check; "
            "no such step: no-such-step\n"
        )


def test_a1_a_file_that_is_not_yaml_does_not_define_a_schema(tmp_path):
    plane = tmp_path / "control-plane"
    (plane / "components/schemas/work").mkdir(parents=True)
    (plane / "components/schemas/work/X.yaml").write_text("X:\n  type: object\n", encoding="utf-8")
    (plane / "components/schemas/work/README.md").write_text("# work\n", encoding="utf-8")
    assert codegen.schema_domains(plane) == {"X": "work"}


def test_a2_generation_does_not_read_the_working_directorys_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.datamodel-codegen]\nsnake-case-field = true\n", encoding="utf-8"
    )
    document = {
        "openapi": "3.1.0",
        "info": {"title": "t", "version": "1"},
        "components": {
            "schemas": {
                "X": {
                    "type": "object",
                    "properties": {"firstName": {"type": "string"}},
                    "required": ["firstName"],
                }
            }
        },
    }
    codegen.generate_plane(document, "control-plane", tmp_path / "out")
    module = (tmp_path / "out/kroker_api/control_plane/core.py").read_text(encoding="utf-8")
    assert "firstName" in module
    assert "first_name" not in module


def test_a3_the_generated_code_is_written_for_the_repositorys_floor(tmp_path):
    document = {
        "openapi": "3.1.0",
        "info": {"title": "t", "version": "1"},
        "components": {"schemas": {"X": {"type": "string", "enum": ["a", "b"]}}},
    }
    codegen.generate_plane(document, "control-plane", tmp_path)
    module = (tmp_path / "kroker_api/control_plane/core.py").read_text(encoding="utf-8")
    assert "from __future__ import annotations" in module
    assert "class X(StrEnum):" in module


def test_a4_a_reference_to_a_file_outside_the_document_is_not_followed(tmp_path):
    outside = tmp_path / "outside.yaml"
    outside.write_text(
        "Y:\n  type: object\n  properties:\n    token:\n      type: string\n", encoding="utf-8"
    )
    document = {
        "openapi": "3.1.0",
        "info": {"title": "t", "version": "1"},
        "components": {
            "schemas": {"X": {"type": "object", "properties": {"y": {"$ref": f"{outside}#/Y"}}}}
        },
    }
    message = refusal(lambda: codegen.generate_plane(document, "control-plane", tmp_path / "out"))
    assert message.startswith("datamodel-codegen failed for api/control-plane/openapi.yaml:\n")
    assert "--no-allow-remote-refs" in message
    assert not list((tmp_path / "out").rglob("*.py"))


def test_a6_the_defaults_are_the_repository_the_module_lives_in():
    repository = Path(codegen.__file__).resolve().parents[2]
    assert codegen.REPO_ROOT == repository
    assert codegen.API_DIR == repository / "api"
    assert codegen.PACKAGE_DIR == repository / "src" / "kroker_api"
    assert (repository / "pyproject.toml").is_file()


def test_a7_sync_into_a_target_that_does_not_exist_yet_writes_every_file(tmp_path):
    source = tmp_path / "source"
    (source / "pkg/a").mkdir(parents=True)
    (source / "pkg/a/one.py").write_text("new\n", encoding="utf-8")
    assert codegen.sync(source, tmp_path / "target") == ([Path("pkg/a/one.py")], [])
    assert (tmp_path / "target/pkg/a/one.py").read_text(encoding="utf-8") == "new\n"


def test_a8_a_date_in_the_document_is_written_as_its_text(tmp_path):
    dated = yaml.safe_load("X:\n  type: string\n  example: 2026-01-01\n")
    files = codegen.generate_plane({"components": {"schemas": dated}}, "control-plane", tmp_path)
    assert [path.name for path in files] == ["__init__.py", "core.py"]


def test_a9_components_that_are_not_a_mapping_are_refused():
    assert refusal(lambda: codegen.qualify({"components": []}, {})) == "components is not a mapping"
    assert codegen.qualify({"openapi": "3.1.0"}, {}) == {"openapi": "3.1.0"}


def test_a10_a_plane_whose_root_only_refers_to_its_schemas_is_bundled_first(tmp_path, monkeypatch):
    api = tmp_path / "api"
    plane = api / "control-plane"
    (plane / "components/schemas/work").mkdir(parents=True)
    (api / "agent-gateway/tools").mkdir(parents=True)
    (plane / "openapi.yaml").write_text(
        "openapi: 3.1.0\ninfo:\n  title: t\n  version: '1'\npaths: {}\ncomponents:\n  schemas:\n"
        '    Mode:\n      $ref: "./components/schemas/work/Mode.yaml#/Mode"\n',
        encoding="utf-8",
    )
    (plane / "components/schemas/work/Mode.yaml").write_text(
        "Mode:\n  type: object\n  properties:\n    name:\n      type: string\n  required: [name]\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(codegen, "PLANES", ("control-plane",))
    written = codegen.generate(tmp_path / "out", api)
    assert relative(written, tmp_path) == [
        "out/kroker_api/__init__.py",
        "out/kroker_api/_base.py",
        "out/kroker_api/_emit.py",
        "out/kroker_api/agent_gateway/__init__.py",
        "out/kroker_api/control_plane/__init__.py",
        "out/kroker_api/control_plane/_components.json",
        "out/kroker_api/control_plane/_contract.json",
        "out/kroker_api/control_plane/_examples.json",
        "out/kroker_api/control_plane/work.py",
    ]
    with imported(tmp_path / "out") as import_module:
        assert import_module("kroker_api.control_plane.work").Mode(name="a").name == "a"


def test_a11_a_generator_that_complains_on_stdout_is_reported_too(tmp_path, monkeypatch):
    def complain(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 1, stdout="only on stdout\n", stderr="")

    def plane():
        return codegen.generate_plane(
            document("control-plane.yaml"), "control-plane", tmp_path, DOMAINS
        )

    monkeypatch.setattr(codegen.subprocess, "run", complain)
    message = refusal(plane)
    assert message == "datamodel-codegen failed for api/control-plane/openapi.yaml:\nonly on stdout"


# ---- the `check` step: drift against the git index (T023) ----
DRIFT_HEADER = (
    "check codegen: drift — these generated paths differ from the index (? = not in the index):\n"
)
DRIFT_GENERATED = ("pkg", "web")
USAGE = "usage: codegen.py <step>... — steps: python, ts, msw, check"


def checkmod():
    return importlib.import_module("scripts.contracts.codegen_check")


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
    ).stdout


def committed_copy(tmp_path: Path, files: dict[str, str]) -> Path:
    root = tmp_path / "copy"
    git(tmp_path, "init", "-q", "copy")
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    identity = ["-c", "user.name=qa", "-c", "user.email=qa@example.invalid"]
    git(root, *identity, "-c", "commit.gpgsign=false", "commit", "-qm", "generated")
    return root


def stand_in(root: Path, calls: list[str], writes: dict[str, dict[str, str]]) -> dict:
    def step(name: str) -> Callable[[], int]:
        def run() -> int:
            calls.append(name)
            for path, text in writes.get(name, {}).items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text, encoding="utf-8")
            return 0

        return run

    return {name: step(name) for name in ("python", "ts", "msw")}


def test_h24_drift_regenerated_files_equal_the_index_so_check_passes(tmp_path, capsys):
    root = committed_copy(tmp_path, {"pkg/a.py": "same\n", "web/b.ts": "same\n"})
    calls: list[str] = []
    writes = {"python": {"pkg/a.py": "same\n"}, "ts": {"web/b.ts": "same\n"}}
    assert checkmod().check(stand_in(root, calls, writes), root, DRIFT_GENERATED) == 0
    assert capsys.readouterr() == ("check codegen ok: no drift in pkg, web\n", "")
    assert calls == ["python", "ts", "msw"]
    assert git(root, "status", "--porcelain") == ""


def test_h25_drift_an_edited_committed_file_fails_as_modified(tmp_path, capsys):
    root = committed_copy(tmp_path, {"pkg/a.py": "edited by hand\n", "web/b.ts": "same\n"})
    writes = {"python": {"pkg/a.py": "generated\n"}, "ts": {"web/b.ts": "same\n"}}
    assert checkmod().check(stand_in(root, [], writes), root, DRIFT_GENERATED) == 1
    assert capsys.readouterr() == ("", DRIFT_HEADER + "M\tpkg/a.py\n")


def test_h26_drift_the_check_step_is_registered_and_named_in_the_usage(capsys):
    assert list(codegen.STEPS) == ["python", "ts", "msw", "check"]
    assert codegen.STEPS["check"] is codegen.step_check
    assert codegen.main([]) == 2
    assert capsys.readouterr().err == USAGE + "\n"
    assert codegen.main(["no-such-step"]) == 2
    assert capsys.readouterr().err == f"{USAGE}; no such step: no-such-step\n"


def test_h27_drift_main_check_hands_the_regenerations_over_in_order(monkeypatch):
    checkmod()
    received: list[list[str]] = []

    def recorder(steps):
        received.append(list(steps))
        return 0

    monkeypatch.setattr(codegen, "check", recorder, raising=False)
    steps = {"python": lambda: 0, "ts": lambda: 0, "msw": lambda: 0, "check": codegen.step_check}
    monkeypatch.setattr(codegen, "STEPS", steps)
    assert codegen.main(["check"]) == 0
    assert received == [["python", "ts", "msw"]]


def test_h28_drift_a_file_missing_from_the_index_is_reported_as_untracked(tmp_path, capsys):
    root = committed_copy(tmp_path, {"README.md": "not generated\n"})
    writes = {"python": {"pkg/a.py": "gen\n"}, "ts": {"web/b.ts": "gen\n"}}
    assert checkmod().check(stand_in(root, [], writes), root, DRIFT_GENERATED) == 1
    assert capsys.readouterr() == ("", DRIFT_HEADER + "?\tpkg/a.py\n?\tweb/b.ts\n")


def test_c19_drift_a_file_no_longer_generated_is_deleted(tmp_path, capsys):
    root = committed_copy(tmp_path, {"pkg/stale.py": "old\n"})
    steps = stand_in(root, [], {}) | {"python": lambda: (root / "pkg/stale.py").unlink() or 0}
    assert checkmod().check(steps, root, DRIFT_GENERATED) == 1
    assert capsys.readouterr().err == DRIFT_HEADER + "D\tpkg/stale.py\n"


def test_c20_drift_the_lines_are_sorted_by_path_across_kinds(tmp_path, capsys):
    root = committed_copy(
        tmp_path,
        {
            ".gitignore": "web/ignored.ts\n",
            "pkg/edited.py": "edited\n",
            "web/last.ts": "edited\n",
        },
    )
    writes = {
        "python": {"pkg/edited.py": "original\n"},
        "ts": {"web/ignored.ts": "gen\n", "web/last.ts": "original\n"},
    }
    assert git(root, "status", "--porcelain") == ""
    assert checkmod().check(stand_in(root, [], writes), root, DRIFT_GENERATED) == 1
    listed = "M\tpkg/edited.py\n?\tweb/ignored.ts\nM\tweb/last.ts\n"
    assert capsys.readouterr().err == DRIFT_HEADER + listed


def test_c21_drift_changes_only_in_the_working_tree_are_not_drift(tmp_path):
    root = committed_copy(tmp_path, {"pkg/a.py": "a\n", "web/b.ts": "b\n"})
    (root / "pkg/a.py").unlink()
    (root / "web/b.ts").write_text("hand edit\n", encoding="utf-8")
    writes = {"python": {"pkg/a.py": "a\n"}, "ts": {"web/b.ts": "b\n"}}
    assert checkmod().check(stand_in(root, [], writes), root, DRIFT_GENERATED) == 0
    assert (root / "pkg/a.py").read_text(encoding="utf-8") == "a\n"
    assert (root / "web/b.ts").read_text(encoding="utf-8") == "b\n"


def test_c22_drift_a_failing_step_stops_the_check_before_git(tmp_path, capsys):
    calls: list[str] = []
    steps = stand_in(tmp_path, calls, {}) | {"ts": lambda: 3}
    assert checkmod().check(steps, tmp_path, DRIFT_GENERATED) == 3
    assert (calls, capsys.readouterr()) == (["python"], ("", ""))


def test_c23_drift_a_root_outside_any_repository_is_a_codegen_error(tmp_path, capsys):
    with pytest.raises(codegen.CodegenError) as caught:
        checkmod().check(stand_in(tmp_path, [], {}), tmp_path, DRIFT_GENERATED)
    message = str(caught.value)
    assert re.fullmatch(r"git ls-files failed in .+: fatal: not a git repository.*", message)
    assert capsys.readouterr() == ("", "")


def test_c24_drift_git_that_cannot_start_is_a_codegen_error(tmp_path, monkeypatch, capsys):
    def explode(*args, **kwargs):
        raise OSError("no such interpreter")

    monkeypatch.setattr(checkmod().subprocess, "run", explode)
    with pytest.raises(codegen.CodegenError) as caught:
        checkmod().check(stand_in(tmp_path, [], {}), tmp_path, DRIFT_GENERATED)
    assert str(caught.value) == "could not run git: no such interpreter"
    assert capsys.readouterr() == ("", "")


def test_c25_drift_the_constants_name_what_codegen_uses():
    assert checkmod().REGENERATE == ("python", "ts", "msw")
    assert checkmod().GENERATED == (codegen.PACKAGE_HOME, codegen.TS_HOME)


def test_c26_drift_only_the_generated_paths_are_measured(tmp_path):
    root = committed_copy(tmp_path, {"README.md": "kept\n"})
    (root / "README.md").write_text("edited\n", encoding="utf-8")
    (root / "notes.txt").write_text("scratch\n", encoding="utf-8")
    assert checkmod().check(stand_in(root, [], {}), root, DRIFT_GENERATED) == 0
    assert git(root, "status", "--porcelain") == " M README.md\n?? notes.txt\n"


def test_c27_drift_an_error_of_a_step_passes_on_unchanged(tmp_path, capsys):
    error = codegen.CodegenError("the contract is broken")

    def broken():
        raise error

    with pytest.raises(codegen.CodegenError) as caught:
        checkmod().check(stand_in(tmp_path, [], {}) | {"python": broken}, tmp_path, DRIFT_GENERATED)
    assert caught.value is error
    assert capsys.readouterr() == ("", "")


def test_c28_drift_a_bytecode_cache_is_not_drift_ignored_or_not(tmp_path, capsys):
    root = committed_copy(tmp_path, {".gitignore": "pkg/inner/__pycache__/\n"})
    writes = {"ts": dict.fromkeys(["pkg/inner/__pycache__/a.pyc", "web/__pycache__/b.pyc"], "x")}
    assert checkmod().check(stand_in(root, [], writes), root, DRIFT_GENERATED) == 0
    assert capsys.readouterr() == ("check codegen ok: no drift in pkg, web\n", "")
    assert all((root / cache).exists() for cache in writes["ts"])


def test_c29_drift_only_the_directory_name_excuses_a_file(tmp_path, capsys):
    root = committed_copy(tmp_path, {".gitignore": "__pycache__/\n", "pkg/edited.py": "edited\n"})
    names = ["pkg/edited.py", "pkg/__pycache__.py", "pkg/cache.py", "pkg/x__pycache__/d.py"]
    writes = {"python": dict.fromkeys([*names, "pkg/inner/__pycache__/a.pyc"], "gen\n")}
    assert checkmod().check(stand_in(root, [], writes), root, DRIFT_GENERATED) == 1
    listed = "?\tpkg/__pycache__.py\n?\tpkg/cache.py\nM\tpkg/edited.py\n?\tpkg/x__pycache__/d.py\n"
    assert capsys.readouterr().err == DRIFT_HEADER + listed
