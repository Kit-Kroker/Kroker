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


STEPS: dict[str, Callable[[], int]] = {"python": step_python}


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
