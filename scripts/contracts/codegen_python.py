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

import ast
import copy
import io
import json
import keyword
import re
import subprocess
import sys
import tempfile
import tokenize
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
    # an optional property that is not nullable neither takes nor sends a null (runtime/_base.py)
    "--base-class",
    "kroker_api._base.ContractModel",
    "--field-extra-keys",
    "x-kroker-nonnull",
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


NON_NULL = "x-kroker-nonnull"


def _nullable(document: Mapping[str, Any], schema: Any, seen: frozenset[str] = frozenset()) -> bool:
    """Whether `schema` admits null."""
    if not isinstance(schema, Mapping):
        return True
    if "$ref" in schema:
        ref = schema["$ref"]
        if ref in seen:
            return False
        return _nullable(document, _resolve_local_ref(dict(document), ref), seen | {ref})
    kind = schema.get("type")
    if kind == "null" or (isinstance(kind, list) and "null" in kind) or schema.get("nullable"):
        return True
    if "const" in schema:
        return schema["const"] is None
    if "enum" in schema:
        return None in schema["enum"]
    for branches in ("anyOf", "oneOf"):
        if branches in schema:
            return any(_nullable(document, item, seen) for item in schema[branches])
    if "allOf" in schema:
        return all(_nullable(document, item, seen) for item in schema["allOf"])
    return kind is None and "properties" not in schema  # no type at all: anything


def mark_non_null(document: Mapping[str, Any]) -> dict[str, Any]:
    """A copy of `document` in which every optional property that is not nullable is marked."""
    out = copy.deepcopy(dict(document))
    nodes: list[Any] = [(out.get("components") or {}).get("schemas"), out.get("paths")]
    while nodes:
        node = nodes.pop()
        if isinstance(node, list):
            nodes.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        properties = node.get("properties")
        if isinstance(properties, dict):
            required = set(node.get("required") or ())
            for name, schema in properties.items():
                if isinstance(schema, dict) and name not in required:
                    if not _nullable(out, schema):
                        properties[name] = {**schema, NON_NULL: True}
        nodes.extend(value for key, value in node.items() if key not in ("example", "examples"))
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


def _plain_name(name: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", name).lower()


def _camel(module: str) -> str:
    return "".join(part.title() for part in module.split("_"))


def _renamed(source: str, own: Mapping[str, str], others: Mapping[str, Mapping[str, str]]) -> str:
    """`source` with its own classes renamed by `own`, and every ``module.Name`` that points at a
    class another module renamed (`others`): identifiers only, never text."""
    lines = source.splitlines(keepends=True)
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    exported = [
        range(node.lineno, (node.end_lineno or node.lineno) + 1)
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
    ]
    hits: list[tuple[tokenize.TokenInfo, str]] = []
    for index, token in enumerate(tokens):
        # an `__all__` entry names a class in a string; any other string is a value
        if token.type == tokenize.STRING:
            if not any(token.start[0] in lines_ for lines_ in exported):
                continue
            new = own.get(token.string[1:-1])
            if new is not None:
                hits.append((token, f'"{new}"'))
            continue
        if token.type != tokenize.NAME:
            continue
        if index >= 2 and tokens[index - 1].string == ".":
            new = others.get(tokens[index - 2].string, {}).get(token.string)
        else:
            new = own.get(token.string)
        if new is not None:
            hits.append((token, new))
    for token, new in reversed(hits):
        row, start = token.start[0] - 1, token.start[1]
        line = lines[row]
        lines[row] = line[:start] + new + line[token.end[1] :]
    return "".join(lines)


def _fields(node: ast.ClassDef) -> set[tuple[str, str | None]]:
    """The fields of a model with the pattern each declares: what tells two like classes apart."""
    held = set()
    for line in node.body:
        if not isinstance(line, ast.AnnAssign) or not isinstance(line.target, ast.Name):
            continue
        if line.target.id == "model_config":
            continue
        patterns = [
            keyword.value.value
            for call in ast.walk(line.annotation)
            if isinstance(call, ast.Call)
            for keyword in call.keywords
            if keyword.arg == "pattern" and isinstance(keyword.value, ast.Constant)
        ]
        held.add((line.target.id, patterns[0] if patterns else None))
    return held


Signature = set[tuple[str, str | None]]


def _modules(package: Path) -> dict[str, str]:
    return {
        path.stem: path.read_text(encoding="utf-8")
        for path in sorted(package.glob("*.py"))
        if path.stem != "__init__"
    }


def _classes(source: str) -> dict[str, ast.ClassDef]:
    return {n.name: n for n in ast.parse(source).body if isinstance(n, ast.ClassDef)}


def _apply(package: Path, renames: Mapping[str, Mapping[str, str]]) -> None:
    """Rename classes, per defining module, and every import, ``module.Name`` and ``__all__``
    entry that points at them."""
    for module, source in _modules(package).items():
        own = dict(renames.get(module, {}))
        for node in ast.walk(ast.parse(source)):
            # relative imports alone name this package's modules
            if isinstance(node, ast.ImportFrom) and node.module and node.level:
                moved = renames.get(node.module.rsplit(".", 1)[-1], {})
                for alias in node.names:
                    if alias.name not in moved:
                        continue
                    if own.get(alias.name, moved[alias.name]) != moved[alias.name]:
                        raise CodegenError(f"{module} renames and imports {alias.name} apart")
                    own[alias.name] = moved[alias.name]
        renamed = _renamed(source, own, renames)
        if renamed != source:
            _write(package / f"{module}.py", renamed)


def give_components_their_names(package: Path, components: Mapping[str, Signature]) -> None:
    """The generator may give a component's name to an inline model of the same name and call the
    component's own class ``<Name>Model``: the component's class takes its name."""
    renames: dict[str, dict[str, str]] = {}
    for module, source in _modules(package).items():
        classes = _classes(source)
        for name, node in classes.items():
            suffixed = re.fullmatch(r"(\w+?)Model\d*", name)
            if not suffixed:
                continue
            base = suffixed[1]
            wanted = components.get(_plain_name(base))
            if not wanted or _fields(node) != wanted:
                continue
            held = renames.setdefault(module, {})
            if base in held or (base in classes and _fields(classes[base]) == wanted):
                continue
            if base in classes:
                if f"Inline{base}" in classes:
                    raise CodegenError(f"{module} already has a class Inline{base}")
                held[base] = f"Inline{base}"
            held[name] = base
    _apply(package, renames)


def disambiguate(
    package: Path, domains: Mapping[str, str], components: Mapping[str, Signature]
) -> None:
    """Give every class of a plane a name of its own: a document binds a DTO by its name (T427).

    A name defined twice stays with the class that is the component of that name (in the
    component's domain module when two are); every other one takes its module's name as a prefix.
    """
    defined: dict[str, dict[str, ast.ClassDef]] = {}
    for module, source in _modules(package).items():
        for name, node in _classes(source).items():
            defined.setdefault(name, {})[module] = node
    renames: dict[str, dict[str, str]] = {}
    for name, held in defined.items():
        if len(held) < 2:
            continue
        wanted = components.get(_plain_name(name))
        matching = [module for module, node in held.items() if _fields(node) == wanted]
        domain = domains.get(_plain_name(name))
        candidates = matching or list(held)
        owner = domain if domain in candidates else (matching[0] if matching else None)
        for module in held:
            if module != owner:
                renames.setdefault(module, {})[name] = _camel(module) + name
    taken = {new for names in renames.values() for new in names.values()} & set(defined)
    if taken:
        raise CodegenError(f"a renamed class would take another's name: {', '.join(sorted(taken))}")
    _apply(package, renames)


RUNTIME_DIR = Path(__file__).resolve().parent / "runtime"


def write_runtime(output: Path) -> list[Path]:
    """The hand-written helpers the generated models and the services import, copied as they are
    (``runtime/``) into `output`'s package."""
    package = Path(output) / PACKAGE
    if not (package / "__init__.py").is_file():  # a partial generation is a package too
        _write(package / "__init__.py", header("") + "\n")
    return [
        _write(package / source.name, source.read_text(encoding="utf-8"))
        for source in sorted(RUNTIME_DIR.glob("*.py"))
    ]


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
    marked = mark_non_null(normalize_allof_for_mypy(document))
    _generate(qualify(marked, domains or {}), package, source)
    held = domains or {}
    components = {
        _plain_name(name): {
            (field, held.get("pattern") if isinstance(held, Mapping) else None)
            for field, held in (schema.get("properties") or {}).items()
        }
        for name, schema in _schemas(marked).items()
    }
    domain_of = {_plain_name(name): held.get(name, CORE) for name in _schemas(document)}
    give_components_their_names(package, components)
    disambiguate(package, domain_of, components)
    write_runtime(output)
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
    write_runtime(output)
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
