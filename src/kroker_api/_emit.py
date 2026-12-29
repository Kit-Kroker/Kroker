"""Assemble the emitted OpenAPI document of one plane (027 T427, R-07). Copied into ``kroker_api``
by codegen; edit it in ``scripts/contracts/runtime/``.

The routes say which operations exist (path, method, operationId), which statuses each answers and
which DTO each status, parameter and body is bound to. The committed metadata (``_contract.json``,
generated from the contract: three files a plane) gives the words and the schemas, and only
where the route's binding
agrees with it: where it does not, what the route built stays, and the comparison with the
contract shows it.
"""

from __future__ import annotations

import copy
import functools
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_PLANES = {"control-plane": "control_plane", "data-plane": "data_plane", "ingest": "ingest"}
_METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
_PREFIX = "#/components/"


@functools.cache
def _metadata(plane: str) -> dict[str, Any]:
    directory = Path(__file__).parent / _PLANES[plane]

    def read(name: str) -> dict[str, Any]:
        return json.loads((directory / name).read_text(encoding="utf-8"))

    components = {**read("_components.json"), **read("_examples.json")}
    return {**read("_contract.json"), "components": components}


def operation_rule(plane: str, operation_id: str) -> tuple[dict[str, Any], frozenset[str]]:
    """An operation as the contract declares it, and the problem codes its 403 gives examples of.
    An unknown plane or operation is a KeyError."""
    meta = _metadata(plane)
    operation = meta["operations"][operation_id]["operation"]
    examples = meta["components"].get("examples", {})
    codes = set()
    for media in operation.get("responses", {}).get("403", {}).get("content", {}).values():
        for example in media.get("examples", {}).values():
            if "$ref" in example:
                example = examples[example["$ref"].rsplit("/", 1)[-1]]
            codes.add(example.get("value", {}).get("code"))
    return operation, frozenset(codes - {None})


def _norm(name: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", name).lower()


class _Names:
    """The contract's component names, and the route document's components by name."""

    def __init__(self, meta: dict[str, Any], built: dict[str, Any]) -> None:
        self.meta = meta["components"]
        self.built = built.get("components") or {}
        self.schemas = {_norm(name): name for name in self.meta.get("schemas", {})}

    def contract(self, ref: str) -> str | None:
        """The contract schema a ``$ref`` names, or None."""
        return self.schemas.get(_norm(ref.rsplit("/", 1)[-1]))

    def resolve(self, node: Any, side: dict[str, Any]) -> Any:
        """`node`, following a ``$ref`` into `side`'s components."""
        while isinstance(node, dict) and str(node.get("$ref", "")).startswith(_PREFIX):
            kind, _, name = node["$ref"][len(_PREFIX) :].partition("/")
            node = side.get(kind, {}).get(name)
        return node


def _shape(schema: Any, names: _Names, side: dict[str, Any], *, deep: bool = True) -> Any:
    """What a schema is bound to: the component it names, or the outline of an inline one."""
    if not isinstance(schema, dict):
        return None
    if "$ref" in schema:
        found = names.contract(schema["$ref"])
        if found is not None:
            target = names.meta["schemas"][found]
            # a component that is a plain value (an id string) is what it holds, not its name
            if target.get("type") not in (None, "object", "array") and deep:
                return _shape(target, names, names.meta, deep=False)
            return ("component", found)
        return _shape(names.resolve(schema, side), names, side, deep=False)
    if schema.get("type") == "array":
        return ("array", _shape(schema.get("items"), names, side))
    for union in ("anyOf", "oneOf"):
        if union in schema:
            held = [_shape(item, names, side) for item in schema[union]]
            held = [item for item in held if item != ("value", "null")]
            # an optional value (``str | None``) is bound to the one thing it holds
            return held[0] if len(held) == 1 else ("union", sorted(map(str, held)))
    if schema.get("type") == "object" or "properties" in schema or "allOf" in schema:
        return ("object", tuple(sorted(schema.get("properties") or ())))
    return ("value", schema.get("type"))


def _bound(content: Any, names: _Names, side: dict[str, Any]) -> list[Any]:
    """The shapes a response's or a body's media types are bound to."""
    return [
        _shape(media.get("schema"), names, side)
        for media in (content or {}).values()
        if media.get("schema") not in (None, {}, {"type": "null"})
    ]


def _same_binding(route: list[Any], meta: list[Any]) -> bool:
    if not meta:
        return not route
    if not route:
        return False
    return route[0] == meta[0]


def _response(built: Any, wanted: Any, names: _Names) -> Any:
    held = names.resolve(wanted, names.meta)
    route = _bound(built.get("content"), names, names.built)
    contract = _bound(held.get("content"), names, names.meta)
    return copy.deepcopy(wanted) if _same_binding(route, contract) else built


def _parameters(built: list[Any], wanted: list[Any], names: _Names) -> list[Any]:
    held = {}
    for parameter in wanted:
        resolved = names.resolve(parameter, names.meta)
        held[resolved["name"], resolved["in"]] = (parameter, resolved)
    out = []
    for parameter in built:
        own = names.resolve(parameter, names.built)
        match = held.get((own.get("name"), own.get("in")))
        if match is not None:
            original, resolved = match
            same = bool(own.get("required")) == bool(resolved.get("required")) and _shape(
                own.get("schema"), names, names.built
            ) == _shape(resolved.get("schema"), names, names.meta)
            if same:
                out.append(copy.deepcopy(original))
                continue
        out.append(parameter)
    return out


def _operation(built: dict[str, Any], entry: dict[str, Any], names: _Names) -> dict[str, Any]:
    wanted = entry["operation"]
    out = {
        key: copy.deepcopy(value)
        for key, value in wanted.items()
        if key not in ("responses", "parameters", "requestBody")
    }
    responses = wanted.get("responses", {})
    out["responses"] = {
        status: _response(response, responses[status], names) if status in responses else response
        for status, response in built.get("responses", {}).items()
    }
    if built.get("parameters"):
        out["parameters"] = _parameters(built["parameters"], wanted.get("parameters", []), names)
    body = built.get("requestBody")
    if body is not None:
        contract = names.resolve(wanted.get("requestBody"), names.meta)
        agrees = (
            contract is not None
            and bool(body.get("required")) == bool(contract.get("required"))
            and _same_binding(
                _bound(body.get("content"), names, names.built),
                _bound(contract.get("content"), names, names.meta),
            )
        )
        out["requestBody"] = copy.deepcopy(wanted["requestBody"]) if agrees else body
    return out


def _refs(node: Any) -> Iterator[tuple[str, str]]:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith(_PREFIX):
            kind, _, name = ref[len(_PREFIX) :].partition("/")
            yield kind, name
        mapping = node.get("mapping")
        if "propertyName" in node and isinstance(mapping, dict):
            yield from _refs([{"$ref": value} for value in mapping.values()])
        for value in node.values():
            yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def _components(paths: dict[str, Any], names: _Names) -> dict[str, dict[str, Any]]:
    """Everything the paths reference: the contract's where it has the name, else the route's."""
    out: dict[str, dict[str, Any]] = {}
    queue = list(_refs(paths))
    while queue:
        kind, name = queue.pop()
        if name in out.get(kind, {}):
            continue
        value = names.meta.get(kind, {}).get(name, names.built.get(kind, {}).get(name))
        if value is None:
            continue
        out.setdefault(kind, {})[name] = copy.deepcopy(value)
        queue.extend(_refs(value))
    return out


def assemble(document: dict[str, Any], plane: str) -> dict[str, Any]:
    """The emitted document of `plane`, from what ``dmr`` built of its routes."""
    if plane not in _PLANES:
        raise ValueError(f"no such plane: {plane}")
    meta = _metadata(plane)
    names = _Names(meta, document)
    paths: dict[str, Any] = {}
    for path, item in (document.get("paths") or {}).items():
        held = {}
        for method, operation in item.items():
            entry = (
                meta["operations"].get(operation.get("operationId")) if method in _METHODS else None
            )
            # the contract's words belong to the route of the same method alone
            if entry is not None and entry["method"] == method:
                held[method] = _operation(operation, entry, names)
            elif method in _METHODS:
                held[method] = operation
            # dmr's path-level words (a docstring) are not the contract's: it has none
        paths[path] = held
    out = {
        key: copy.deepcopy(value)
        for key, value in meta["document"].items()
        if key != "securitySchemes"
    }
    out["paths"] = paths
    components = _components(paths, names)
    components["securitySchemes"] = copy.deepcopy(meta["document"].get("securitySchemes", {}))
    out["components"] = components
    return out
