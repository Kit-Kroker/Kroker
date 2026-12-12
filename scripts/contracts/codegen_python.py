"""Generate the Python DTO package ``src/kroker_api/`` from the contract (R-02).

The three planes are bundled and datamodel-code-generator writes every component
schema as a pydantic v2 model. A schema's module is the directory that defines
it; a schema defined anywhere else is shared. An agent-gateway tool is one file
holding two JSON Schemas, ``input`` and ``output``; it is offered to the
generator as one synthetic operation, so a tool gets ``<Tool>Request`` and
``<Tool>Response``.

The CLI and the step wrappers live in :mod:`scripts.contracts.codegen`.
"""

from __future__ import annotations

import copy
import json
import keyword
import re
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from scripts.contracts.codegen_common import TIMEOUT_SECONDS, CodegenError, _mapping, _write

PACKAGE = "kroker_api"
TOOLS = "agent_gateway"
CORE = "core"
SCHEMAS = "#/components/schemas/"

PLAIN = re.compile(r"[A-Za-z0-9_-]+")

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
    "--keep-field-defaults-off-branch-roots",
    "--type-mappings",
    "email=string",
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
    defined anywhere else — or defined in more than one domain directory
    (F-T74-a Option A) — has no entry here and is routed to `core`.
    """
    domains: dict[str, str] = {}
    duplicates: set[str] = set()
    for directory in _children(Path(plane) / "components" / "schemas"):
        if not directory.is_dir() or directory.name == CORE:
            continue
        domain = module_name(directory.name)
        for file in _children(directory):
            if file.suffix == ".yaml":
                for name in _mapping(file):
                    if name in domains or name in duplicates:
                        domains.pop(name, None)
                        duplicates.add(name)
                    else:
                        domains[name] = domain
    return domains


def _resolve_local_ref(doc: Mapping[str, Any], ref: str) -> dict[str, Any] | None:
    if not ref.startswith("#/"):
        return None
    cur: Any = doc
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur if isinstance(cur, dict) else None


def _const_of(doc: Mapping[str, Any], schema: Any) -> tuple[bool, Any]:
    """If schema pins a single const (directly or via $ref), return (True, value)."""
    if not isinstance(schema, Mapping):
        return (False, None)
    if "$ref" in schema and isinstance(schema["$ref"], str):
        target = _resolve_local_ref(doc, schema["$ref"])
        if target is not None:
            return _const_of(doc, target)
    if "const" in schema:
        return (True, schema["const"])
    return (False, None)


def normalize_allof_for_mypy(document: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize two JSON-Schema allOf patterns where datamodel-code-generator
    emits mypy-incompatible Python inheritance (F-T74-b Option M1):

    1. ``allOf: [$ref: Base, {properties: ...}]`` where ``Base`` has a property
       whose schema is a named enum ``$ref`` (e.g. ``Problem.code -> ProblemCode``)
       and a sibling narrows that property with ``const`` or ``enum``: merge the
       base object properties into a flat object schema.
    2. ``allOf: [$ref: BaseWithOneOf, ...]`` where outer/sibling properties pin
       a ``const`` that contradicts one or more ``oneOf`` branches of the base:
       prune contradictory branches and merge the single surviving branch.
    """
    out: dict[str, Any] = copy.deepcopy(dict(document))
    schemas = (out.get("components") or {}).get("schemas")
    if not isinstance(schemas, dict):
        return out

    for sname, schema in list(schemas.items()):
        if not isinstance(schema, dict) or "allOf" not in schema:
            continue
        allof = schema["allOf"]
        if not isinstance(allof, list) or len(allof) < 2:
            continue
        refs = [i for i, item in enumerate(allof) if isinstance(item, dict) and "$ref" in item]
        if len(refs) != 1:
            continue
        ref_idx = refs[0]
        base = _resolve_local_ref(out, allof[ref_idx]["$ref"])
        if not isinstance(base, dict):
            continue

        sib_props: dict[str, Any] = {}
        sib_req: list[str] = []
        for i, item in enumerate(allof):
            if i == ref_idx or not isinstance(item, dict):
                continue
            sib_props.update(item.get("properties") or {})
            sib_req.extend(item.get("required") or [])
        outer_props = schema.get("properties") or {}
        all_override_props = {**sib_props, **outer_props}
        base_props = base.get("properties") or {}

        # Case 2: base has oneOf branches pinning a const that contradicts outer/sibling const.
        if isinstance(base.get("oneOf"), list) and all_override_props:
            pinned = {
                k: v
                for k, prop in all_override_props.items()
                for ok, v in [_const_of(out, prop)]
                if ok
            }
            if pinned:
                matching_branches = []
                pruned_any = False
                for branch in base["oneOf"]:
                    if not isinstance(branch, dict):
                        matching_branches.append(branch)
                        continue
                    bprops = branch.get("properties") or {}
                    contradicts = False
                    for pk, pv in pinned.items():
                        if pk in bprops:
                            bok, bv = _const_of(out, bprops[pk])
                            if bok and bv != pv:
                                contradicts = True
                                break
                    if contradicts:
                        pruned_any = True
                    else:
                        matching_branches.append(branch)
                if (
                    pruned_any
                    and len(matching_branches) == 1
                    and isinstance(matching_branches[0], dict)
                ):
                    br = matching_branches[0]
                    merged_props = copy.deepcopy(base_props)
                    merged_props.update(copy.deepcopy(br.get("properties") or {}))
                    merged_props.update(copy.deepcopy(all_override_props))
                    merged_req = list(
                        dict.fromkeys(
                            [
                                *(base.get("required") or []),
                                *(br.get("required") or []),
                                *sib_req,
                                *(schema.get("required") or []),
                            ]
                        )
                    )
                    new_schema = {
                        k: v
                        for k, v in schema.items()
                        if k not in ("allOf", "properties", "required")
                    }
                    new_schema["type"] = "object"
                    if merged_req:
                        new_schema["required"] = merged_req
                    new_schema["properties"] = merged_props
                    schemas[sname] = new_schema
                    continue

        # Case 1: base property is a $ref to an enum, overridden by const/enum in sibling.
        has_enum_override = False
        for pname, pschema in all_override_props.items():
            if pname in base_props and isinstance(base_props[pname], dict):
                bp = base_props[pname]
                if "$ref" in bp:
                    target = _resolve_local_ref(out, bp["$ref"])
                    if (
                        isinstance(target, dict)
                        and "enum" in target
                        and isinstance(pschema, dict)
                        and ("const" in pschema or "enum" in pschema)
                    ):
                        has_enum_override = True
                        break
        if has_enum_override:
            merged_props = copy.deepcopy(base_props)
            for pname, pschema in all_override_props.items():
                if (
                    pname in merged_props
                    and isinstance(merged_props[pname], dict)
                    and isinstance(pschema, dict)
                ):
                    merged = copy.deepcopy(pschema)
                    if "description" not in merged and "description" in merged_props[pname]:
                        merged["description"] = merged_props[pname]["description"]
                    merged_props[pname] = merged
                else:
                    merged_props[pname] = copy.deepcopy(pschema)
            merged_req = list(
                dict.fromkeys(
                    [
                        *(base.get("required") or []),
                        *sib_req,
                        *(schema.get("required") or []),
                    ]
                )
            )
            new_schema = {
                k: v for k, v in schema.items() if k not in ("allOf", "properties", "required")
            }
            new_schema["type"] = "object"
            if merged_req:
                new_schema["required"] = merged_req
            new_schema["properties"] = merged_props
            schemas[sname] = new_schema

    return out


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
    _generate(qualify(normalize_allof_for_mypy(document), domains or {}), package, source)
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


def _children(directory: Path) -> list[Path]:
    return sorted(directory.iterdir()) if directory.is_dir() else []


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
