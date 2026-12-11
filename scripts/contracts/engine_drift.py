"""The engine-contract drift check: the JSON Schema the engine's models emit against the documents'.

A pair is a document schema and an emitted one. Today one pair is live:
``sdlc.contracts.hints.EventHint`` against ``core.yaml#/EventHint``. Four more are declared
against ``api/ingest/openapi.yaml`` -- the ``POST /events`` body and the three ``published_*``
request bodies, each against its model -- and wait for T067 to write them: absent, they are
counted as waiting, never as a difference.

Both sides are normalised alike before they are compared. Prose (``title``, ``description``),
a ``default`` and the one vendor extension the lint rules read are dropped; a ``$ref`` reads
as its last path segment; pydantic's form for an optional field (``anyOf [S, null]`` with
``default: null``) is folded to ``S``. Then ``required`` and ``oneOf`` are compared as sets,
every other key exactly and recursively, and each difference is one line naming its path.
``main()`` is the body of the wrapper's ``engine`` step and returns its status.

Pinned by the T038 contract, ``.workspace/tmp/2026-11-28-p7-T038-contract.md``, Parts B and D.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, NamedTuple

import yaml
from pydantic import BaseModel

from sdlc.contracts.hints import EventHint
from sdlc.contracts.published import ProposedCard, PublishedMessage, PublishedProposal

PREFIX = "engine-contract drift: "
CORE = Path("api/control-plane/components/schemas/core/core.yaml")
INGEST = Path("api/ingest/openapi.yaml")
# The repository the two documents stand in. A relative path is read against it, whatever the
# working directory is (D9).
ROOT = Path(__file__).resolve().parents[2]
SET_ASIDE = frozenset({"x-kroker-content-class", "x-open-enum"})
PROSE = ("title", "description", "default")
NAME_MAPS = ("properties", "$defs", "definitions", "patternProperties", "dependentSchemas")
SUBSCHEMAS = ("items", "additionalProperties", "not", "contains", "if", "then", "else")
SUBSCHEMA_LISTS = ("anyOf", "allOf", "oneOf", "prefixItems")
SETS = ("required", "oneOf")
METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


class Pair(NamedTuple):
    name: str
    model: type[BaseModel]


PAIRS = (
    Pair("EventHint", EventHint),
    Pair("hints_postHints", EventHint),
    Pair("published_postMessage", PublishedMessage),
    Pair("published_postCard", ProposedCard),
    Pair("published_postProposal", PublishedProposal),
)
CORE_PAIR, BATCH_PAIR = PAIRS[0].name, PAIRS[1].name
# Where the two documents stand. A file that stands in for one (the tests') is read for its
# content, but a relative ref in it still means what it means in place.
_CORE_HOME, _INGEST_HOME = CORE, INGEST


class DocumentError(Exception):
    """A file that does not load as a mapping; the message names the file (D3)."""

    def __init__(self, path: Path, text: str) -> None:
        super().__init__(f"{path.as_posix()} does not load as a mapping: {line_json(text)}")
        self.path = path
        self.text = text


class Difference(NamedTuple):
    path: str
    document: Any
    emitted: Any


class PairResult(NamedTuple):
    lines: list[str]
    differences: int
    waiting: bool


MISSING = object()


def line_json(value: Any) -> str:
    """The ONE encoding of a value in a line: keys sorted, ASCII, the default separators."""
    return json.dumps(value, sort_keys=True)


def load_document(path: Path) -> dict[str, Any]:
    """The YAML at `path`, a mapping; anything else is a `DocumentError` naming the file.

    A relative `path` is read against `ROOT`; the error still names it as it was given.
    """
    where = path if path.is_absolute() else ROOT / path
    try:
        text = where.read_text(encoding="utf-8")
    except OSError:
        raise DocumentError(path, "absent") from None
    first = text.splitlines()[0] if text.splitlines() else ""
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError:
        raise DocumentError(path, first) from None
    if not isinstance(document, dict):
        raise DocumentError(path, first)
    return document


def difference_line(pair: str, where: str, difference: Difference) -> str:
    """D3: one difference, one line, naming its pair, its where and its path."""
    _, document, emitted = difference
    if document is MISSING:
        tail = "only the emitted has it - " + line_json(emitted)
    elif emitted is MISSING:
        tail = "only the document has it - " + line_json(document)
    else:
        tail = "the document " + line_json(document) + " | the emitted " + line_json(emitted)
    return f"{PREFIX}{pair} differs from {where} at {difference.path}: {tail}"


def _name(ref: str) -> str:
    """A ref's last path segment (D2 b): `#/$defs/Name`, `#/Name`, `x.yaml#/Name` alike."""
    return ref.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def _bare_ref(node: Any) -> bool:
    return isinstance(node, Mapping) and "$ref" in node


def _optional_form(node: Mapping[str, Any]) -> bool:
    """Pydantic's form for an optional field (D2 c): `anyOf [S, null]` with `default: null`."""
    branches = node.get("anyOf")
    return (
        isinstance(branches, list)
        and len(branches) == 2
        and branches[1] == {"type": "null"}
        and "default" in node
        and node["default"] is None
    )


def _required(required: Any, name: str) -> bool:
    return isinstance(required, list) and name in required


def normalise(node: Any, optional: bool = False) -> Any:
    """D2 (a), (b), (c) and (e), recursively; `optional`: a field outside `required`.

    `SET_ASIDE` is read at each call. `required` and `oneOf` STAY lists: D2 (d) is the comparison's.
    """
    if isinstance(node, list):
        return [normalise(item) for item in node]
    if not isinstance(node, Mapping):
        return node
    if optional and _optional_form(node):
        return normalise(node["anyOf"][0])
    kept = {key: value for key, value in node.items() if key not in PROSE and key not in SET_ASIDE}
    if set(kept) == {"$ref"}:
        return _name(kept["$ref"])
    required = node.get("required")
    out: dict[str, Any] = {}
    for key, value in kept.items():
        if key == "$ref":
            out[key] = _name(value)
        elif (
            key == "discriminator"
            and isinstance(value, Mapping)
            and isinstance(value.get("mapping"), Mapping)
        ):
            out[key] = {
                **value,
                "mapping": {tag: _name(member) for tag, member in value["mapping"].items()},
            }
        elif key in NAME_MAPS and isinstance(value, Mapping):
            optional_here = key == "properties"
            out[key] = {
                name: normalise(sub, optional_here and not _required(required, name))
                for name, sub in value.items()
            }
        elif key in SUBSCHEMAS:
            out[key] = normalise(value)
        elif key in SUBSCHEMA_LISTS and isinstance(value, list):
            out[key] = [normalise(item) for item in value]
        else:
            out[key] = value
    return out


def _join(path: str, key: str) -> str:
    """A key under `path` (Paths): a plain name by a dot, the root's `$defs` as `#`."""
    if key == "$defs" and path == "$":
        return "#"
    if key and all(
        character.isascii() and (character.isalnum() or character in "_-.") for character in key
    ):
        return path + ("/" if path == "#" else ".") + key
    return path + "[" + json.dumps(key) + "]"


def _as_set(document: list[Any], emitted: list[Any], path: str) -> list[Difference]:
    """Two lists as sets (D2 d), an element named by its JSON in brackets."""
    left = {line_json(item): item for item in document}
    right = {line_json(item): item for item in emitted}
    out = []
    for key in sorted(left.keys() - right.keys()):
        out.append(Difference(path + "[" + key + "]", left[key], MISSING))
    for key in sorted(right.keys() - left.keys()):
        out.append(Difference(path + "[" + key + "]", MISSING, right[key]))
    return out


def _in_order(document: list[Any], emitted: list[Any], path: str) -> list[Difference]:
    """Two lists in order, each element WHOLE by its index."""
    out = []
    for index in range(max(len(document), len(emitted))):
        left = document[index] if index < len(document) else MISSING
        right = emitted[index] if index < len(emitted) else MISSING
        if left is MISSING or right is MISSING or left != right:
            out.append(Difference(f"{path}[{index}]", left, right))
    return out


def _compare(document: Any, emitted: Any, path: str) -> list[Difference]:
    """D2 (d) and Paths: how two values meet."""
    if document == emitted:
        return []
    if isinstance(document, Mapping) and isinstance(emitted, Mapping):
        if document and emitted and not document.keys() & emitted.keys():
            return [Difference(path, document, emitted)]
        out = []
        for key in sorted(document.keys() | emitted.keys()):
            here = _join(path, key)
            left = document.get(key, MISSING)
            right = emitted.get(key, MISSING)
            if left is MISSING or right is MISSING:
                out.append(Difference(here, left, right))
            elif key in SETS and isinstance(left, list) and isinstance(right, list):
                out += _as_set(left, right, here)
            elif isinstance(left, list) and isinstance(right, list):
                out += _in_order(left, right, here)
            else:
                out += _compare(left, right, here)
        return out
    if isinstance(document, list) and isinstance(emitted, list):
        return _in_order(document, emitted, path)
    return [Difference(path, document, emitted)]


def differences(document: Any, emitted: Any, path: str = "$") -> list[Difference]:
    """D2 (d) on ALREADY normalised schemas: a row whose input is raw normalises each side first."""
    return _compare(document, emitted, path)


def _refs(node: Any, path: str, as_set: bool = False) -> Iterator[tuple[str, str]]:
    """Every `$ref` under `node`, with the path the comparison would write."""
    if isinstance(node, list):
        for index, item in enumerate(node):
            if as_set and _bare_ref(item):
                yield from _refs(item, path + "[" + line_json(_name(item["$ref"])) + "]")
            else:
                yield from _refs(item, f"{path}[{index}]")
        return
    if not isinstance(node, Mapping):
        return
    if isinstance(node.get("$ref"), str):
        yield path, node["$ref"]
    for key, value in node.items():
        if key in NAME_MAPS and isinstance(value, Mapping):
            for name, sub in value.items():
                yield from _refs(sub, _join(path, name))
        elif key in SUBSCHEMAS:
            yield from _refs(value, path)
        elif key in SUBSCHEMA_LISTS and isinstance(value, list):
            yield from _refs(value, _join(path, key), key == "oneOf")


def _base(
    ref: str, document: Mapping[str, Any], document_file: Path, documents: dict[Path, Mapping]
) -> tuple:
    """The document a ref resolves in: this one, or the file it names, read beside it (D1)."""
    named = ref.partition("#")[0]
    if not named:
        return document, document_file
    path = Path(os.path.normpath(document_file.parent / named))
    if path not in documents:
        documents[path] = load_document(path)
    return documents[path], path


def _lookup(name: str, node: Mapping[str, Any], base: Mapping[str, Any]) -> Any:
    """The schema a ref names: the node's own `$defs` (pydantic's form), else the document's key."""
    own = node.get("$defs")
    if isinstance(own, Mapping) and name in own:
        return own[name]
    return base.get(name)


def _side(
    schema: Any, document: Mapping[str, Any], document_file: Path, documents: dict[Path, Mapping]
) -> tuple:
    """The document's side, and the refs that name nothing.

    `schema` is a bare ref dereferenced; `$defs` are added from the refs it names.
    """
    dangling: list[tuple[str, str]] = []
    if _bare_ref(schema):
        try:
            base, base_file = _base(schema["$ref"], document, document_file, documents)
        except DocumentError:
            base, base_file = {}, document_file
        found = _lookup(_name(schema["$ref"]), schema, base)
        if not isinstance(found, Mapping):
            return {}, [("$", schema["$ref"])]
        schema, document, document_file = found, base, base_file
    if not isinstance(schema, Mapping):
        return {}, []
    defs: dict[str, Any] = {}
    pending = [(schema, "$", document, document_file)]
    while pending:
        node, path, base, base_file = pending.pop()
        for at, ref in _refs(node, path):
            name = _name(ref)
            if name in defs:
                continue
            try:
                target, target_file = _base(ref, base, base_file, documents)
            except DocumentError:
                dangling.append((at, ref))
                continue
            found = _lookup(name, node, target)
            if not isinstance(found, Mapping):
                dangling.append((at, ref))
                continue
            defs[name] = found
            pending.append((found, _join("#", name), target, target_file))
    side = dict(schema)
    if defs or "$defs" in schema:
        side["$defs"] = {**schema.get("$defs", {}), **defs}
    return side, dangling


def _operation(document: Mapping[str, Any], operation_id: str) -> Mapping[str, Any] | None:
    """The operation so named, wherever under `paths` it stands."""
    paths = document.get("paths")
    if not isinstance(paths, Mapping):
        return None
    for operations in paths.values():
        if not isinstance(operations, Mapping):
            continue
        for method, operation in operations.items():
            if (
                method in METHODS
                and isinstance(operation, Mapping)
                and operation.get("operationId") == operation_id
            ):
                return operation
    return None


def _items(body: Mapping[str, Any]) -> tuple[Any] | None:
    """The batch's items (D1): the array's own, or those of the object's ONE array property."""
    if body.get("type") == "array":
        return (body.get("items"),)
    if body.get("type") == "object":
        properties = body.get("properties")
        if isinstance(properties, Mapping):
            arrays = [
                item
                for item in properties.values()
                if isinstance(item, Mapping) and item.get("type") == "array"
            ]
            if len(arrays) == 1:
                return (arrays[0].get("items"),)
    return None


def _body(document: Mapping[str, Any], operation_id: str, batch: bool) -> Any:
    """The JSON request body of the operation; None when it is not written yet (D4).

    A str when the batch's shape cannot be read (C15).
    """
    operation = _operation(document, operation_id)
    body: Any = operation
    for key in ("requestBody", "content", "application/json", "schema"):
        if not isinstance(body, Mapping) or key not in body:
            return None
        body = body[key]
    if not batch:
        return body
    if isinstance(body, Mapping):
        found = _items(body)
        if found is not None:
            return found[0]
    return "the body is neither an array nor an object with one array property - " + line_json(body)


def check_pair(
    pair: Pair, core: dict[str, Any] | None = None, ingest: dict[str, Any] | None = None
) -> PairResult:
    """One pair compared (D1, D3, D4); `core` and `ingest` stand in for the loaded documents."""
    documents: dict[Path, Mapping] = {}
    if core is not None:
        documents[_CORE_HOME] = core
    if ingest is not None:
        documents[_INGEST_HOME] = ingest
    if pair.name == CORE_PAIR:
        where = CORE.as_posix() + "#/" + pair.name
        if _CORE_HOME not in documents:
            documents[_CORE_HOME] = load_document(CORE)
        document = documents[_CORE_HOME]
        if pair.name not in document:
            named = f"{PREFIX}{pair.name} is not in {CORE.as_posix()} (the key {pair.name})"
            return PairResult([named], 1, False)
        schema: Any = document[pair.name]
    else:
        where = INGEST.as_posix() + "#" + pair.name
        if _INGEST_HOME not in documents:
            documents[_INGEST_HOME] = load_document(INGEST)
        document = documents[_INGEST_HOME]
        schema = _body(document, pair.name, pair.name == BATCH_PAIR)
        if schema is None:
            named = f"{PREFIX}{pair.name} is not in {INGEST.as_posix()} yet (T067)"
            return PairResult([named], 0, True)
        if isinstance(schema, str):
            named = f"{PREFIX}{pair.name} differs from {where} at $: {schema}"
            return PairResult([named], 1, False)
    side, dangling = _side(
        schema, document, _CORE_HOME if pair.name == CORE_PAIR else _INGEST_HOME, documents
    )
    if dangling:
        lines = []
        for at, ref in dangling:
            head = f"{PREFIX}{pair.name} differs from {where} at {at}: "
            named = line_json(ref)
            lines.append(f"{head}the document's ref {named} resolves to nothing")
        return PairResult(lines, len(dangling), False)
    found = differences(normalise(side), normalise(pair.model.model_json_schema()))
    if not found:
        return PairResult([f"{PREFIX}{pair.name} equals {where}"], 0, False)
    return PairResult([difference_line(pair.name, where, one) for one in found], len(found), False)


def main() -> int:
    """D4, D5: every pair's lines, then the last line; the status is 1 when anything differs."""
    equal = waiting = differing = total = 0
    for pair in PAIRS:
        try:
            result = check_pair(pair)
        except DocumentError as error:
            print(PREFIX + str(error))
            return 1
        for line in result.lines:
            print(line)
        if result.waiting:
            waiting += 1
        elif result.differences:
            differing += 1
            total += result.differences
        else:
            equal += 1
    count = len(PAIRS)
    waiting_line = f"{waiting} waiting for T067"
    if total:
        print(f"{PREFIX}{total} difference(s) in {differing} of {count} pairs; {waiting_line}")
        return 1
    print(f"{PREFIX}{equal} of {count} pairs equal; {waiting_line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
