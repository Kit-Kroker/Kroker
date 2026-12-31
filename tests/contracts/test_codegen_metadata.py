"""027 T427: the codegen commits the contract's metadata; each generated DTO matches its component.

Two halves. The metadata: each HTTP plane's `src/kroker_api/<plane>/` holds three JSON files that
together are the bundled contract as it is: `_contract.json` (document members, operations by
operationId), `_components.json` (every component section but examples) and `_examples.json`. They
are packaged with the install, each is under the repository's 500 KiB cap, no runtime code reads the
contract source, and `diff_emitted.py` is unchanged since the T427 base.

The shape: for every contract object component that has a DTO, the DTO's wire field names, required
set and nullability match the component, an explicit null for a non-nullable optional field is
refused and an unset one is not serialised, and the DTO's serialised JSON schema names its
properties (dmr names a bound DTO by that schema, so an empty one hides the binding).

A component the rule cannot cover is listed in `EXPLAINED` with its reason; a row checks that every
object component without a DTO is listed, and that each listed reason still holds.
"""

from __future__ import annotations

import ast
import fnmatch
import hashlib
import importlib
import inspect
import json
import pkgutil
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any, get_args

import pytest
import yaml
from pydantic import BaseModel, RootModel, ValidationError

from scripts.contracts.bundle import bundle, root_for

REPO = Path(__file__).resolve().parents[2]
# scripts/contracts/diff_emitted.py at a9c47c88, where T427 started.
DIFF_EMITTED_SHA256 = "7d4f654f79c66f6b431ab2baf3860c38a17d62d2ccd56f5d56f6c76fe489804c"
PLANE_PACKAGE = {"control-plane": "control_plane", "data-plane": "data_plane", "ingest": "ingest"}
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
DOCUMENT_KEYS = ("openapi", "info", "servers", "security", "tags", "x-kroker-notes")
# source text that would mean runtime code reads the contract (docstrings are not counted)
CONTRACT_SOURCE = (
    "api/control-plane",
    "api/data-plane",
    "api/ingest",
    "api/agent-gateway",
    "openapi.yaml",
    "build/contracts",
)
# Object components the shape rule cannot cover, each with the reason. Empty: every object
# component has a DTO, or is a oneOf union checked variant by variant. A row checks that every
# object component without a DTO is listed here, and that the reason still holds.
EXPLAINED: dict[tuple[str, str], str] = {}


def _load_bundle(plane: str) -> dict[str, Any]:
    """The plane's bundled contract, as the bundler writes it (redocly, as diff_emitted runs it)."""
    with tempfile.TemporaryDirectory() as scratch:
        output = bundle(root_for(plane), Path(scratch) / f"{plane}.yaml")
        return yaml.safe_load(Path(output).read_text(encoding="utf-8"))


BUNDLES: dict[str, dict[str, Any]] = {plane: _load_bundle(plane) for plane in PLANE_PACKAGE}


def _plain(value: Any) -> Any:
    """The JSON form of a value the way the codegen writes it: dates as strings, keys sorted."""
    return json.loads(json.dumps(value, default=str, sort_keys=True))


def _expected_metadata(bundled: dict[str, Any]) -> dict[str, Any]:
    """The content each metadata file must hold, by file name."""
    document = {key: bundled[key] for key in DOCUMENT_KEYS if key in bundled}
    document["securitySchemes"] = bundled["components"]["securitySchemes"]
    operations: dict[str, Any] = {}
    for path, item in bundled["paths"].items():
        for method, operation in item.items():
            if method in METHODS:
                operations[operation["operationId"]] = {
                    "path": path,
                    "method": method,
                    "operation": operation,
                }
    components = {key: value for key, value in bundled["components"].items() if key != "examples"}
    return {
        "_contract.json": {"document": document, "operations": operations},
        "_components.json": components,
        "_examples.json": {"examples": bundled["components"].get("examples", {})},
    }


def _metadata_path(plane: str, name: str) -> Path:
    return REPO / "src" / "kroker_api" / PLANE_PACKAGE[plane] / name


def _norm(name: str) -> str:
    """A DTO class name and a component name agree when they differ only in non-alphanumerics."""
    return re.sub(r"[^0-9A-Za-z]", "", name).lower()


def _dto_index(plane: str) -> dict[str, list[type[BaseModel]]]:
    """The pydantic models the plane's generated package defines, by normalised class name. A name
    can have more than one class: test_m11 says so, and the shape rows accept any of them."""
    package = importlib.import_module(f"kroker_api.{PLANE_PACKAGE[plane]}")
    index: dict[str, list[type[BaseModel]]] = {}
    for info in pkgutil.iter_modules(package.__path__):
        module = importlib.import_module(f"{package.__name__}.{info.name}")
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, BaseModel) and cls.__module__ == module.__name__:
                index.setdefault(_norm(name), []).append(cls)
    return index


def _object_components(plane: str) -> list[str]:
    schemas = BUNDLES[plane]["components"]["schemas"]
    return [
        name
        for name, schema in schemas.items()
        if isinstance(schema, dict) and schema.get("type") == "object" and "properties" in schema
    ]


def _nullable(schema: Any, components: dict[str, Any], seen: tuple[str, ...] = ()) -> bool:
    """Whether a contract schema admits null: `nullable: true`, a null type, or a null branch."""
    if not isinstance(schema, dict):
        return False
    if "$ref" in schema:
        name = str(schema["$ref"]).rsplit("/", 1)[-1]
        if name in seen:
            return False
        return _nullable(components.get(name, {}), components, (*seen, name))
    if schema.get("nullable") is True or schema.get("type") == "null":
        return True
    kinds = schema.get("type")
    if isinstance(kinds, list) and "null" in kinds:
        return True
    return any(
        _nullable(branch, components, seen)
        for key in ("anyOf", "oneOf")
        for branch in schema.get(key, [])
    )


def _null_refused(dto: type[BaseModel], wire: str) -> bool:
    """Whether an explicit null for `wire` is refused (its own error, not a missing other field)."""
    try:
        dto.model_validate({wire: None})
    except ValidationError as error:
        return any(
            wire in str(item.get("msg", "")) or tuple(item.get("loc", ()))[:1] == (wire,)
            for item in error.errors()
        )
    return False


def _sent_as_null(dto: type[BaseModel], wire: str) -> bool:
    """Whether an unset `wire` is serialised as an explicit null."""
    dumped = dto.model_construct().model_dump(by_alias=True)
    return wire in dumped and dumped[wire] is None


def _shape_problems(
    dto: type[BaseModel], schema: dict[str, Any], components: dict[str, Any]
) -> list[str]:
    props = schema.get("properties", {})
    required = set(schema.get("required", []))
    fields = {field.alias or name: field for name, field in dto.model_fields.items()}
    problems: list[str] = []
    if set(fields) != set(props):
        problems.append(f"field names: model {sorted(fields)} != contract {sorted(props)}")
    model_required = {wire for wire, field in fields.items() if field.is_required()}
    if model_required != required:
        problems.append(f"required: model {sorted(model_required)} != contract {sorted(required)}")
    for wire in sorted(set(fields) & set(props)):
        nullable = _nullable(props[wire], components)
        refused = _null_refused(dto, wire)
        if refused != (not nullable):
            problems.append(
                f"{wire}: contract {'nullable' if nullable else 'not nullable'}, "
                f"an explicit null is {'refused' if refused else 'accepted'}"
            )
        if not nullable and not fields[wire].is_required() and _sent_as_null(dto, wire):
            problems.append(f"{wire}: an unset optional field is serialised as null")
    return problems


def _family(plane: str, name: str) -> list[type[BaseModel]]:
    """The classes a oneOf component is generated as: the class named after it and its `Model`,
    `Model1`, ... siblings (the variants, and a RootModel that unions them)."""
    pattern = re.compile(rf"^{re.escape(_norm(name))}(model\d*)?$")
    return [
        cls for norm, classes in _dto_index(plane).items() if pattern.match(norm) for cls in classes
    ]


def _branches(schema: dict[str, Any]) -> list[dict[str, Any]]:
    """A oneOf component's branches, each as a whole object schema: the component's own properties
    and required names, plus the branch's."""
    own_properties = schema.get("properties", {})
    own_required = set(schema.get("required", []))
    return [
        {
            "type": "object",
            "properties": {**own_properties, **branch.get("properties", {})},
            "required": sorted(own_required | set(branch.get("required", []))),
        }
        for branch in schema["oneOf"]
    ]


def _union_problems(plane: str, name: str, schema: dict[str, Any], components: dict[str, Any]):
    """Each branch of a oneOf component is matched by a variant class of the same shape, and the
    variants are the members of a RootModel union (the codegen's `...Model1`)."""
    family = _family(plane, name)
    variants = [cls for cls in family if not issubclass(cls, RootModel)]
    roots = [cls for cls in family if issubclass(cls, RootModel)]
    problems: list[str] = []
    matched: list[type[BaseModel]] = []
    for number, branch in enumerate(_branches(schema)):
        found = [cls for cls in variants if not _shape_problems(cls, branch, components)]
        if not found:
            problems.append(
                f"branch {number} (required {branch['required']}) matches no variant of "
                f"{[cls.__name__ for cls in variants]}"
            )
        matched.extend(found)
    if not any(
        matched and set(matched) <= set(get_args(root.model_fields["root"].annotation))
        for root in roots
    ):
        problems.append(f"no RootModel union of the variants among {[c.__name__ for c in roots]}")
    return problems


SHAPE_CASES = [
    pytest.param(plane, name, id=f"{plane}/{name}")
    for plane in PLANE_PACKAGE
    for name in _object_components(plane)
    if (plane, name) not in EXPLAINED
]


METADATA_FILES = ("_contract.json", "_components.json", "_examples.json")
REPOSITORY_FILE_CAP = 500 * 1024  # the pre-commit check-added-large-files default, in bytes


@pytest.mark.parametrize(("plane", "name"), [(p, n) for p in PLANE_PACKAGE for n in METADATA_FILES])
def test_m01_each_plane_has_its_metadata_files_in_its_kroker_api_package(plane, name):
    path = _metadata_path(plane, name)
    assert path.is_file(), f"no committed metadata at {path.relative_to(REPO)}"


@pytest.mark.parametrize("plane", list(PLANE_PACKAGE))
def test_m02_the_metadata_files_are_the_bundled_contract_as_it_is(plane):
    expected = _plain(_expected_metadata(BUNDLES[plane]))
    expected_contract = expected["_contract.json"]
    committed = json.loads(_metadata_path(plane, "_contract.json").read_text(encoding="utf-8"))
    assert set(committed) == {"document", "operations"}, sorted(committed)
    assert committed["document"] == expected_contract["document"], "document members differ"
    wanted = expected_contract["operations"]
    differing = sorted(set(committed["operations"]) ^ set(wanted))[:8]
    assert set(committed["operations"]) == set(wanted), f"operationIds differ: {differing}"
    for operation_id, entry in wanted.items():
        assert committed["operations"][operation_id] == entry, operation_id
    for name in ("_components.json", "_examples.json"):
        held = json.loads(_metadata_path(plane, name).read_text(encoding="utf-8"))
        assert held == expected[name], f"{name} differs from the bundled contract"


@pytest.mark.parametrize("plane", list(PLANE_PACKAGE))
def test_m03_the_metadata_files_are_package_data_of_kroker_api(plane):
    config = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = config["tool"]["setuptools"]["package-data"].get("kroker_api", [])
    for name in METADATA_FILES:
        relative = f"{PLANE_PACKAGE[plane]}/{name}"
        covered = any(
            fnmatch.fnmatch(relative, pattern)
            or fnmatch.fnmatch(relative, pattern.replace("**/", "*/"))
            for pattern in patterns
        )
        assert covered, f"no kroker_api package-data pattern covers {relative}: {patterns}"


@pytest.mark.parametrize(("plane", "name"), [(p, n) for p in PLANE_PACKAGE for n in METADATA_FILES])
def test_m13_each_metadata_file_is_under_the_repository_file_cap(plane, name):
    size = _metadata_path(plane, name).stat().st_size
    assert size <= REPOSITORY_FILE_CAP, f"{name} is {size} bytes, over {REPOSITORY_FILE_CAP}"


def _string_constants(tree: ast.AST) -> list[str]:
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                docstrings.add(id(body[0].value))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]


def test_m04_no_runtime_code_reads_the_contract_source():
    """The services and the package read their metadata, never `api/**` or a bundle."""
    offenders = []
    for root in ("src/kroker_api", "src/kroker_server", "src/kroker_gateway"):
        for source in sorted((REPO / root).rglob("*.py")):
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
            for text in _string_constants(tree):
                if any(marker in text for marker in CONTRACT_SOURCE):
                    offenders.append(f"{source.relative_to(REPO)}: {text[:80]!r}")
    assert offenders == [], offenders


def test_m05_diff_emitted_is_unchanged_since_the_t427_base():
    """T427 leaves diff_emitted.py as it was when T427 started (T404 changed it earlier).

    A digest, not `git diff`: core-without-ee runs the suite in a copy with one commit.
    """
    source = (REPO / "scripts/contracts/diff_emitted.py").read_text(encoding="utf-8")
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    assert digest == DIFF_EMITTED_SHA256, "scripts/contracts/diff_emitted.py changed since T427"


def test_m06_every_object_component_has_a_dto_or_an_explanation():
    for plane in PLANE_PACKAGE:
        index = _dto_index(plane)
        for name in _object_components(plane):
            if _norm(name) not in index:
                assert (plane, name) in EXPLAINED, f"{plane}/{name} has no DTO and no reason"


def test_m07_each_explanation_is_for_a_real_object_component_without_a_dto():
    for (plane, name), reason in EXPLAINED.items():
        assert name in _object_components(plane), f"{plane}/{name} is not an object component"
        assert _norm(name) not in _dto_index(plane), f"{plane}/{name} has a DTO now: {reason}"


@pytest.mark.parametrize(("plane", "name"), SHAPE_CASES)
def test_m08_the_dto_of_each_object_component_matches_its_schema(plane, name):
    components = BUNDLES[plane]["components"]["schemas"]
    if "oneOf" in components[name]:
        problems = _union_problems(plane, name, components[name], components)
        assert problems == [], "; ".join(problems)
        return
    candidates = _dto_index(plane).get(_norm(name), [])
    assert candidates, f"{name} has no DTO class"
    results = {
        f"{cls.__module__}.{cls.__name__}": _shape_problems(cls, components[name], components)
        for cls in candidates
    }
    if not any(problems == [] for problems in results.values()):
        detail = " | ".join(f"{where}: {'; '.join(p)}" for where, p in results.items())
        pytest.fail(detail)


@pytest.mark.parametrize(("plane", "name"), SHAPE_CASES)
def test_m09_the_serialised_schema_of_each_dto_names_its_properties(plane, name):
    """dmr names a response's DTO by its serialised schema: an empty schema hides the binding."""
    components = BUNDLES[plane]["components"]["schemas"]
    schema = components[name]
    if "oneOf" in schema:
        expectations = [set(branch["properties"]) for branch in _branches(schema)]
        candidates = [cls for cls in _family(plane, name) if not issubclass(cls, RootModel)]
    else:
        expectations = [set(schema.get("properties", {}))]
        candidates = _dto_index(plane).get(_norm(name), [])
    assert candidates, f"{name} has no DTO class"
    shown = {}
    for expected in expectations:
        for cls in candidates:
            serialised = cls.model_json_schema(mode="serialization")
            if set(serialised.get("properties", {})) == expected:
                break
        else:
            shown[str(sorted(expected))] = {
                f"{cls.__name__}": cls.model_json_schema(mode="serialization") for cls in candidates
            }
    assert shown == {}, f"no serialised schema names the contract's properties: {shown!r}"


def test_m11_each_dto_name_is_defined_once_per_plane():
    """dmr binds a route's DTO by its class name, and the emitted document names it so: two
    classes of one name make that name point at either of them."""
    clashes = {}
    for plane in PLANE_PACKAGE:
        for norm, classes in _dto_index(plane).items():
            if len(classes) > 1:
                clashes[f"{plane}/{norm}"] = [f"{c.__module__}.{c.__name__}" for c in classes]
    assert clashes == {}, f"{len(clashes)} DTO names are defined more than once: {clashes}"


def test_m10_the_generated_package_imports_without_django_settings():
    """The shape rows read the DTOs in a plain interpreter, so the package needs no settings."""
    code = (
        "import kroker_api.control_plane.core, kroker_api.data_plane.core, "
        "kroker_api.ingest.core\n"
        "print('imported')\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO,
        env={"PYTHONPATH": str(REPO / "src"), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0 and done.stdout.strip() == "imported", done.stderr[-800:]


def test_m12_every_name_a_generated_module_exports_is_defined_in_it():
    """A module's `__all__` names what it defines or imports: a listed name it lacks makes
    `from <module> import *` fail, for every consumer of the package."""
    missing: dict[str, list[str]] = {}
    for pkg in PLANE_PACKAGE.values():
        package = importlib.import_module(f"kroker_api.{pkg}")
        for info in pkgutil.iter_modules(package.__path__):
            module = importlib.import_module(f"{package.__name__}.{info.name}")
            lost = [name for name in getattr(module, "__all__", []) if not hasattr(module, name)]
            if lost:
                missing[module.__name__] = lost
    assert missing == {}, f"__all__ lists names the module does not define: {missing}"
