"""The data plane's quotas, secrets and codec (T066): the documents, the problem schemas, the
entities, the examples, the three scenarios and the examples' own words - the rows H07 to H12 of
`.workspace/tmp/2026-12-11-p7-T066-contract.md`, Part D.

The reader is taken by name from `tests/contracts/test_quotas_secrets_codec.py`, which holds the
walk over the four operations. A row that reads a document the tree does not hold fails by an
assertion naming it, never by an exception: a `$ref` that names no file is caught where the row
reads it and reported as a failure.
"""

import base64
import binascii
import re
from collections import Counter
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from tests.contracts.test_quotas_secrets_codec import (
    CORE,
    EXAMPLES_DIRS,
    PROJECT,
    SCHEMAS_DIRS,
    SECRET_NAME_PATTERN,
    TAGS,
    _locate,
    _nodes,
    _oid,
    _rel,
    _responses,
    _schema,
    deref,
    free_text,
    load,
    response,
    tag_operations,
)

# D8's table, by operationId: the response sets the four documents, verbatim.
STATUSES: dict[str, set[str]] = {
    "quotas_getUsage": {"200", "401", "404", "422"},
    "secrets_setSecret": {"200", "401", "403", "422"},
    "codec_decodePayloads": {"200", "401", "422"},
    "codec_encodePayloads": {"200", "401", "422"},
}
# D6, F-T66-h: the codes each problem status admits, by tag. No 409, 412 or 429 on any tag.
CODES: dict[str, dict[str, set[str]]] = {
    "quotas": {"401": {"unauthenticated"}, "404": {"not_found"}, "422": {"validation_failed"}},
    "secrets": {
        "401": {"unauthenticated"},
        "403": {"not_a_person", "not_in_mapped_role"},
        "422": {"validation_failed"},
    },
    "codec": {"401": {"unauthenticated"}, "422": {"validation_failed"}},
}
# D1 (c), D6: the problem schemas each domain MINTS, by file name, and the status each pins.
PROBLEMS: dict[str, dict[str, str]] = {
    "quotas": {
        "Problem401Unauthenticated": "401",
        "Problem404NotFound": "404",
        "Problem422ValidationFailed": "422",
    },
    "secrets": {
        "Problem401Unauthenticated": "401",
        "Problem403Forbidden": "403",
        "Problem422ValidationFailed": "422",
    },
    "codec": {"Problem401Unauthenticated": "401", "Problem422ValidationFailed": "422"},
}
# D1 (c), D8: the entity files of each domain, by file name (the schema's own name).
ENTITIES: dict[str, tuple[str, ...]] = {
    "quotas": ("QuotaUsage", "QuotaUsageItem"),
    "secrets": ("SecretWrite", "SecretMetadata"),
    "codec": ("CodecPayloadBatch", "CodecPayload"),
}
# D8: the body schema each operation's request and 200 response take (the entity's file and name).
BODIES: dict[str, dict[str, tuple[str, str]]] = {
    "secrets_setSecret": {
        "request": ("secrets", "SecretWrite"),
        "200": ("secrets", "SecretMetadata"),
    },
    "codec_decodePayloads": {
        "request": ("codec", "CodecPayloadBatch"),
        "200": ("codec", "CodecPayloadBatch"),
    },
    "codec_encodePayloads": {
        "request": ("codec", "CodecPayloadBatch"),
        "200": ("codec", "CodecPayloadBatch"),
    },
}
# D8, F-T66-d: the scope enum is CLOSED, the four values of data.sql:128's CHECK.
SCOPES: list[str] = ["session", "experiment", "swarm", "project"]
# D8, F-T66-h: the open 403 enum's two codes, both registered.
FORBIDDEN_CODES = {"not_a_person", "not_in_mapped_role"}
CONTENT_CLASS = "x-kroker-content-class"
# D7: the three scenarios, each on its own tag's operation file (F-T66-a, F-T66-g).
SCENARIO_FILES: dict[str, tuple[str, str]] = {
    "AS-GW-05": ("quotas", "quotas_getUsage.ok.yaml"),
    "AS-CON-04": ("secrets", "secrets_setSecret.ok.yaml"),
    "AS-HYB-04": ("codec", "codec_decodePayloads.ok.yaml"),
}
# F-T66-e, F-T66-i: the base64 of the two encodings the examples name.
JSON_PLAIN = "anNvbi9wbGFpbg=="
ENCRYPTED = "ZW5jcnlwdGVkL2tyb2tlci12MQ=="
STATUS_TOKEN = re.compile(r"(\d{3})(?:\.|$|-)")
MAX_DEPTH = 64


def _premise(failures: list[str], operations: list[Any]) -> None:
    """The premise of a row that walks the four operations: a walk over the wrong count fails."""
    if len(operations) != 4:
        failures.append(
            f"premise: the three path files hold {len(operations)} operations, expected 4"
        )


def _mapping(node: Any) -> dict[str, Any]:
    """A node as a mapping, or {} when it holds none."""
    return node if isinstance(node, dict) else {}


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem; any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _entity_path(tag: str, name: str) -> Path:
    """The file an entity lives in: its tag's schema directory and `<Name>.yaml`."""
    return SCHEMAS_DIRS[tag] / f"{name}.yaml"


def _body(tag: str, name: str, failures: list[str]) -> dict[str, Any] | None:
    """An entity's schema, unwrapped; None, with a failure naming the file, when it is absent."""
    path = _entity_path(tag, name)
    if not path.is_file():
        failures.append(f"{_rel(path)} is absent: {name} stands on no file")
        return None
    return _unwrap(load(path), path)


def _raw_ref(node: Any) -> str | None:
    """The `$ref` a schema node holds as written, or None when it holds none."""
    ref = node.get("$ref") if isinstance(node, dict) else None
    return ref if isinstance(ref, str) else None


def _points_to(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a schema is a `$ref` naming `pointer` in `target`, directly or as a member of an
    allOf, oneOf or anyOf."""
    candidates = [node]
    if isinstance(node, dict):
        for key in ("allOf", "oneOf", "anyOf"):
            members = node.get(key)
            if isinstance(members, list):
                candidates.extend(members)
    for candidate in candidates:
        ref = _raw_ref(candidate)
        if ref is None:
            continue
        try:
            _, file, found = _locate(ref, base)
        except ValueError:
            continue
        if file == target.resolve() and found == pointer:
            return True
    return False


def _props(node: Any) -> dict[str, Any]:
    """The properties of a schema node, its allOf members' properties merged in. A `$ref` member
    holds none of its own, so the core's Problem contributes nothing here."""
    merged: dict[str, Any] = {}
    if isinstance(node, dict):
        members = node.get("allOf")
        for member in members if isinstance(members, list) else []:
            merged.update(_props(member))
        merged.update(_mapping(node.get("properties")))
    return merged


def _codes_of(node: Any) -> set[str]:
    """The values a schema's `code` property admits, by enum or const, its allOf read."""
    code = _mapping(_props(node).get("code"))
    values: set[str] = set()
    if isinstance(code.get("enum"), list):
        values |= {str(item) for item in code["enum"]}
    if "const" in code:
        values.add(str(code["const"]))
    return values


def _registry() -> set[str]:
    """The registered codes: the enum of core.yaml's ProblemCode."""
    registry = load(CORE).get("ProblemCode", {}).get("enum")
    return {str(code) for code in registry} if isinstance(registry, list) else set()


def _examples_of(op: dict[str, Any], status: str, base: Path) -> list[tuple[str, Path, str]] | None:
    """The examples of the response at `status`: (case, file, ref) for each `$ref`, followed from
    the path file; None when the response documents no content."""
    body = response(op, status, base)
    content = body.get("content") if isinstance(body, dict) else None
    if not isinstance(content, dict):
        return None
    entries: list[tuple[str, Path, str]] = []
    for media_body in content.values():
        examples = media_body.get("examples") if isinstance(media_body, dict) else None
        if not isinstance(examples, dict):
            continue
        for case, entry in examples.items():
            ref = entry.get("$ref") if isinstance(entry, dict) else None
            if isinstance(ref, str):
                target = (base.parent / ref.partition("#")[0]).resolve()
                entries.append((str(case), target, ref))
    return entries


def _example(target: Path) -> dict[str, Any] | None:
    """The example file's whole mapping, or None when the tree does not hold the file."""
    return load(target) if target.is_file() else None


def _example_files() -> list[Path]:
    """Every file under the three tags' example directories, in order; a directory that is absent
    contributes nothing."""
    found: list[Path] = []
    for tag in TAGS:
        directory = EXAMPLES_DIRS[tag]
        if directory.is_dir():
            found.extend(path for path in directory.rglob("*") if path.is_file())
    return sorted(found)


def _value(tag: str, oid: str, case: str) -> Any:
    """The `value` of the example file `<oid>.<case>.yaml` of the tag's directory, or None."""
    example = _example(EXAMPLES_DIRS[tag] / f"{oid}.{case}.yaml")
    return example.get("value") if example is not None else None


def _inline(node: Any, base: Path, depth: int = 0) -> Any:
    """`node` with every `$ref` followed and inlined, its siblings merged over the target. A `$ref`
    that names no file or no pointer raises ValueError; a chain past MAX_DEPTH raises it too."""
    if depth > MAX_DEPTH:
        raise ValueError(f"the $ref chain in {_rel(base)} is deeper than {MAX_DEPTH}")
    if isinstance(node, list):
        return [_inline(item, base, depth + 1) for item in node]
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if isinstance(ref, str):
        target, file, _ = _locate(ref, base)
        merged = _inline(target, file, depth + 1)
        siblings = {
            key: _inline(value, base, depth + 1) for key, value in node.items() if key != "$ref"
        }
        return {**merged, **siblings} if isinstance(merged, dict) else merged
    return {key: _inline(value, base, depth + 1) for key, value in node.items()}


def _violations(value: Any, schema: Any, base: Path) -> list[str]:
    """The messages of the Draft 2020-12 errors `value` breaks against `schema`, $refs inlined."""
    validator = Draft202012Validator(_inline(schema, base))
    return sorted(error.message for error in validator.iter_errors(value))


def _is_base64(text: Any) -> bool:
    """Whether a value is a string of valid base64 (RFC 4648, strict)."""
    if not isinstance(text, str):
        return False
    try:
        base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return False
    return True


def _payloads(value: Any) -> list[dict[str, Any]]:
    """The payloads of a CodecPayloadBatch example: its `payloads` that are mappings."""
    listed = value.get("payloads") if isinstance(value, dict) else None
    return [item for item in listed if isinstance(item, dict)] if isinstance(listed, list) else []


def _encoding(payload: dict[str, Any]) -> Any:
    """A payload's `metadata.encoding`, or None when it holds none."""
    return _mapping(payload.get("metadata")).get("encoding")


# H07 - D8: the response sets EQUAL D8's table, read by operationId: each of the four documents its
# own set; no 409, 412 or 429 on any; the 403 is `secrets_setSecret`'s alone and the 404 is
# `quotas_getUsage`'s alone (both by the table's equality). Premise: the four operations.
def test_h07_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    operations = tag_operations()
    _premise(failures, operations)
    for _, method, path, op, _ in operations:
        oid = _oid(op)
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the four")
            continue
        if declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
        for status in sorted(declared & {"409", "412", "429"}):
            failures.append(f"{oid} documents a {status}, and no row of the four does")
    assert failures == []


# H08 - D1 (c), D6, F-T66-h: each domain (quotas, secrets, codec) MINTS its own problem schemas
# under its own directory, and no other: the files it holds are its named set. Each pins its status
# (`status: const`), admits EXACTLY the codes CODES gives it - each REGISTERED in core's
# ProblemCode - and `secrets/Problem403Forbidden` carries the open enum (`x-open-enum: true`). No
# CsrfRejected, and no 409, 412 or 429 schema. Each problem response `$ref`s its own domain's
# schema. Premise: the four operations.
def test_h08_each_domain_mints_its_problem_schemas_and_they_register() -> None:
    failures: list[str] = []
    operations = tag_operations()
    _premise(failures, operations)
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    for tag in TAGS:
        directory = SCHEMAS_DIRS[tag]
        if not directory.is_dir():
            failures.append(
                f"{_rel(directory)} is absent: the {tag} problem schemas stand on no file"
            )
            continue
        minted = {path.stem for path in directory.glob("*.yaml")}
        unnamed = minted - set(PROBLEMS[tag]) - set(ENTITIES[tag])
        if unnamed:
            failures.append(
                f"{_rel(directory)} mints {sorted(unnamed)}, which the domain does not name"
            )
        for name, status in PROBLEMS[tag].items():
            path = directory / f"{name}.yaml"
            if not path.is_file():
                failures.append(f"{_rel(path)} is absent: a {tag} problem schema")
                continue
            body = _unwrap(load(path), path)
            status_node = _mapping(_props(body).get("status"))
            if status_node.get("const") != int(status):
                failures.append(f"{_rel(path)} does not pin status {status}")
            codes = _codes_of(body)
            if codes != CODES[tag].get(status, set()):
                failures.append(f"{_rel(path)} admits {sorted(codes)}, not the {tag} {status} set")
            for item in sorted(codes - registry):
                failures.append(
                    f"{_rel(path)} admits {item}, which core's ProblemCode does not hold"
                )
            if status == "403":
                code = _mapping(_props(body).get("code"))
                if code.get("x-open-enum") is not True:
                    failures.append(f"{_rel(path)}: its code is not an open enum (x-open-enum)")
    for _, _, _, op, base in operations:
        oid = _oid(op)
        for status in sorted(_responses(op)):
            if not status.startswith("4"):
                continue
            label = f"{oid} {status}"
            schema = _schema(response(op, status, base))
            ref = _raw_ref(schema)
            if ref is None:
                failures.append(f"{label} documents no problem schema by $ref")
                continue
            tag = oid.split("_")[0]
            target = (base.parent / ref.partition("#")[0]).resolve()
            if target.parent != SCHEMAS_DIRS[tag].resolve():
                failures.append(f"{label} $refs {ref}, not a schema of the {tag} domain")
                continue
            if not target.is_file():
                failures.append(f"{label} $refs {ref}, and the tree holds no such file")
                continue
            codes = _codes_of(deref(schema, base))
            if codes != CODES[tag].get(status, set()):
                failures.append(f"{label} admits {sorted(codes)}, expected the {tag} set")
    assert failures == []


# H09 - D8, F-T66-c, d, e, i, j: the entities. `QuotaUsage` is UNPAGINATED - `project` by `$ref` to
# Project's id, `items` of `QuotaUsageItem` - and `QuotaUsageItem` has its five required members,
# the optional `limit` and `resets_at`, and a CLOSED `scope`; `SecretWrite` requires `value`, which
# is write-only and class A; `SecretMetadata` requires `name`, `set_by`, `set_at` and `masked`, and
# holds NO `value`; the codec's batch and payload carry `format: byte` with no content class; the
# request and 200 of each operation take their entity by `$ref`. No free text is unmarked and no
# field is class B. Premise: the entity files.
def test_h09_the_entities_carry_their_members_and_their_refs() -> None:
    failures: list[str] = []
    for tag in TAGS:
        if not SCHEMAS_DIRS[tag].is_dir():
            failures.append(
                f"{_rel(SCHEMAS_DIRS[tag])} is absent: the {tag} entities stand on none"
            )
    try:
        _entities(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the entities names no file: {exc}")
    assert failures == []


def _entities(failures: list[str]) -> None:
    """The H09 walk: each entity's members, the refs of the batch and the body of each operation,
    and the free text of the three directories."""
    _quotas(failures)
    _secrets(failures)
    _codec(failures)
    _bodies(failures)
    for tag in TAGS:
        directory = SCHEMAS_DIRS[tag]
        if not directory.is_dir():
            continue
        for file in sorted(directory.glob("*.yaml")):
            for _, pointer, node in _nodes([(file, load(file))]):
                if free_text(node) and CONTENT_CLASS not in node:
                    failures.append(f"{_rel(file)} {pointer} is free text with no content class")
                if node.get(CONTENT_CLASS) == "B":
                    failures.append(f"{_rel(file)} {pointer} is class B: no field of T066 is")


def _quotas(failures: list[str]) -> None:
    """QuotaUsage (unpaginated, its `project` and `items` by `$ref`) and QuotaUsageItem."""
    usage_path = _entity_path("quotas", "QuotaUsage")
    usage = _body("quotas", "QuotaUsage", failures)
    if usage is not None:
        props = _props(usage)
        if set(usage.get("required", [])) != {"project", "items"}:
            failures.append("QuotaUsage: required is not {project, items}")
        if usage.get("additionalProperties") is not False:
            failures.append("QuotaUsage: additionalProperties is not false")
        if "page" in props:
            failures.append("QuotaUsage carries page: the wrapper is unpaginated (F-T66-j)")
        if not _points_to(props.get("project"), usage_path, PROJECT, "/Project/properties/id"):
            failures.append("QuotaUsage.project is not a $ref to Project's id")
        items_path = _entity_path("quotas", "QuotaUsageItem")
        if not _points_to(
            _mapping(props.get("items")).get("items"), usage_path, items_path, "/QuotaUsageItem"
        ):
            failures.append("QuotaUsage.items does not $ref QuotaUsageItem")
    item = _body("quotas", "QuotaUsageItem", failures)
    if item is None:
        return
    props = _props(item)
    required = set(item.get("required", []))
    if required != {"scope", "scope_id", "counter", "window", "used"}:
        failures.append("QuotaUsageItem: required is not {scope, scope_id, counter, window, used}")
    if item.get("additionalProperties") is not False:
        failures.append("QuotaUsageItem: additionalProperties is not false")
    scope = _mapping(props.get("scope"))
    if scope.get("enum") != SCOPES or scope.get("x-open-enum") is not False:
        failures.append("QuotaUsageItem.scope is not the closed four-value enum (F-T66-d)")
    for member in ("scope_id", "counter"):
        if _mapping(props.get(member)).get(CONTENT_CLASS) != "A":
            failures.append(f"QuotaUsageItem.{member} is not class A")
    if _mapping(props.get("window")).get("format") != "date-time":
        failures.append("QuotaUsageItem.window is not a date-time")
    used = _mapping(props.get("used"))
    if used.get("type") != "integer" or used.get("minimum") != 0:
        failures.append("QuotaUsageItem.used is not an integer of minimum 0")
    limit = _mapping(props.get("limit"))
    if "limit" not in props or "limit" in required:
        failures.append("QuotaUsageItem.limit is not an optional member")
    elif limit.get("type") != "integer" or limit.get("minimum") != 0:
        failures.append("QuotaUsageItem.limit is not an integer of minimum 0")
    resets = _mapping(props.get("resets_at"))
    if "resets_at" in required or resets.get("format") != "date-time":
        failures.append("QuotaUsageItem.resets_at is not an optional date-time")


def _secrets(failures: list[str]) -> None:
    """SecretWrite (write-only, required `value`) and SecretMetadata (no value; masked)."""
    write = _body("secrets", "SecretWrite", failures)
    if write is not None:
        if set(write.get("required", [])) != {"value"}:
            failures.append("SecretWrite: required is not {value}")
        if write.get("additionalProperties") is not False:
            failures.append("SecretWrite: additionalProperties is not false")
        value = _mapping(_props(write).get("value"))
        if (
            value.get("type") != "string"
            or value.get("minLength") != 1
            or value.get("writeOnly") is not True
            or value.get(CONTENT_CLASS) != "A"
        ):
            failures.append("SecretWrite.value is not a write-only class-A string of minLength 1")
    meta = _body("secrets", "SecretMetadata", failures)
    if meta is None:
        return
    props = _props(meta)
    if set(meta.get("required", [])) != {"name", "set_by", "set_at", "masked"}:
        failures.append("SecretMetadata: required is not {name, set_by, set_at, masked}")
    if meta.get("additionalProperties") is not False:
        failures.append("SecretMetadata: additionalProperties is not false")
    if "value" in props:
        failures.append("SecretMetadata carries a value: the value is in no response (F-T66-c)")
    name = _mapping(props.get("name"))
    if name.get("pattern") != SECRET_NAME_PATTERN or name.get(CONTENT_CLASS) != "A":
        failures.append("SecretMetadata.name is not data.sql:420's pattern, class A")
    if _mapping(props.get("set_by")).get("type") != "string" or (
        _mapping(props.get("set_by")).get(CONTENT_CLASS) != "A"
    ):
        failures.append("SecretMetadata.set_by is not a class-A string")
    if _mapping(props.get("set_at")).get("format") != "date-time":
        failures.append("SecretMetadata.set_at is not a date-time")
    masked = _mapping(props.get("masked"))
    if masked.get("minLength") != 1 or masked.get(CONTENT_CLASS) != "A":
        failures.append("SecretMetadata.masked is not a class-A string of minLength 1")


def _codec(failures: list[str]) -> None:
    """CodecPayloadBatch (its `payloads` by `$ref`) and CodecPayload (`format: byte` both ways,
    no content class on either)."""
    batch_path = _entity_path("codec", "CodecPayloadBatch")
    batch = _body("codec", "CodecPayloadBatch", failures)
    if batch is not None:
        if set(batch.get("required", [])) != {"payloads"}:
            failures.append("CodecPayloadBatch: required is not {payloads}")
        if batch.get("additionalProperties") is not False:
            failures.append("CodecPayloadBatch: additionalProperties is not false")
        payloads = _mapping(_props(batch).get("payloads"))
        if payloads.get("type") != "array" or not _points_to(
            payloads.get("items"),
            batch_path,
            _entity_path("codec", "CodecPayload"),
            "/CodecPayload",
        ):
            failures.append("CodecPayloadBatch.payloads is not an array of CodecPayload")
    payload = _body("codec", "CodecPayload", failures)
    if payload is None:
        return
    props = _props(payload)
    if set(payload.get("required", [])) != {"metadata", "data"}:
        failures.append("CodecPayload: required is not {metadata, data}")
    if payload.get("additionalProperties") is not False:
        failures.append("CodecPayload: additionalProperties is not false")
    metadata = _mapping(props.get("metadata"))
    values = _mapping(metadata.get("additionalProperties"))
    if (
        metadata.get("type") != "object"
        or values != {"type": "string", "format": "byte"}
        or CONTENT_CLASS in metadata
        or CONTENT_CLASS in values
    ):
        failures.append("CodecPayload.metadata is not a map of format-byte strings (F-T66-i)")
    data = _mapping(props.get("data"))
    if data.get("type") != "string" or data.get("format") != "byte" or CONTENT_CLASS in data:
        failures.append("CodecPayload.data is not a format-byte string with no content class")


def _bodies(failures: list[str]) -> None:
    """Each operation's request and 200 take the entity D8 names, by `$ref`."""
    for _, _, _, op, base in tag_operations():
        oid = _oid(op)
        for slot, (tag, name) in BODIES.get(oid, {}).items():
            if slot == "request":
                schema = (
                    _schema(deref(op.get("requestBody"), base)) if "requestBody" in op else None
                )
            else:
                schema = _schema(response(op, slot, base))
            target = _entity_path(tag, name).resolve()
            if not _points_to(schema, base, target, f"/{name}"):
                failures.append(f"{oid}'s {slot} does not $ref {name}")


# H10 - D7, D6: the examples are referenced, named, valid and one per code. Every file under the
# three directories is referenced by exactly one operation response (no orphan), each reference
# lies in its own tag's directory, each case is named, and a 4xx case ends in its status token; each
# 2xx holds one case, `ok`; each 4xx holds one example per code its schema admits (BOTH
# `not-a-person-403` and `forbidden-403` on `secrets_setSecret`'s 403), and every example `value`
# validates against its response schema under Draft 2020-12, its `$ref`s inlined. Premise: the
# example files.
def test_h10_the_examples_are_referenced_named_valid_and_one_per_code() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the three examples directories hold no file")
    for tag in TAGS:
        if not EXAMPLES_DIRS[tag].is_dir():
            failures.append(
                f"{_rel(EXAMPLES_DIRS[tag])} is absent: the {tag} examples stand on none"
            )
    try:
        _examples(failures, files)
    except (ValueError, SchemaError) as exc:
        failures.append(f"a $ref of the examples names no file, or a schema breaks: {exc}")
    assert failures == []


def _examples(failures: list[str], files: list[Path]) -> None:
    """The H10 walk: every example referenced once, named, in its tag's directory, valid against
    its response's schema, and one per code of each problem response."""
    referenced: Counter[Path] = Counter()
    operations = tag_operations()
    _premise(failures, operations)
    for tag, _, _, op, base in operations:
        oid = _oid(op)
        for status in sorted(_responses(op)):
            entries = _examples_of(op, status, base)
            if entries is None:
                continue
            label = f"{oid} {status}"
            if not entries:
                failures.append(f"{label} documents content and no example")
                continue
            cases = {case for case, _, _ in entries}
            if status.startswith("2") and cases != {"ok"}:
                failures.append(f"{label} holds {sorted(cases)}, expected ['ok']")
            schema = _schema(response(op, status, base))
            if schema is None:
                failures.append(f"{label} documents content and no schema")
                continue
            codes = _codes_of(deref(schema, base)) if status.startswith("4") else set()
            seen: Counter[str] = Counter()
            for case, target, ref in entries:
                referenced[target] += 1
                if not case.strip():
                    failures.append(f"{label} holds an example with no name")
                if not target.is_relative_to(EXAMPLES_DIRS[tag].resolve()):
                    failures.append(f"{label} names {ref}, outside the {tag} directory")
                    continue
                if status.startswith("4"):
                    token = STATUS_TOKEN.search(case)
                    if token is None or token.group(1) != status:
                        failures.append(f"{label}: case {case!r} does not name {status}")
                example = _example(target)
                if example is None:
                    failures.append(f"{label} names {ref}, and the tree holds no such file")
                    continue
                value = example.get("value")
                for message in _violations(value, schema, base):
                    failures.append(f"{_rel(target)} breaks {label}'s schema: {message}")
                if status.startswith("4"):
                    code = value.get("code") if isinstance(value, dict) else None
                    seen[str(code)] += 1
            if status.startswith("4") and (
                set(seen) != codes or any(c != 1 for c in seen.values())
            ):
                failures.append(
                    f"{label} holds codes {sorted(seen)} once each, "
                    f"the response admits {sorted(codes)}"
                )
    for file in files:
        if referenced[file.resolve()] != 1:
            failures.append(
                f"{_rel(file)} is referenced {referenced[file.resolve()]} times, expected once"
            )


# H11 - D7, F-T66-a (RULED, updated by F-T66-g): each of the THREE scenarios the line names stands
# on exactly one file of this task's, on ITS OWN operation's file - AS-GW-05 on
# quotas_getUsage.ok.yaml, AS-CON-04 on secrets_setSecret.ok.yaml, AS-HYB-04 on
# codec_decodePayloads.ok.yaml; no other id on any file of this task's; no id on two.
# Premise: the example files.
def test_h11_each_of_the_three_scenarios_stands_on_its_one_file() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the three examples directories hold no file")
    carried: Counter[str] = Counter()
    for path in files:
        doc = _example(path)
        marker = doc.get("x-kroker-scenario") if doc is not None else None
        if marker is not None:
            carried[str(marker)] += 1
    for scenario, (tag, name) in SCENARIO_FILES.items():
        path = EXAMPLES_DIRS[tag] / name
        example = _example(path)
        if example is None:
            failures.append(f"{_rel(path)} is absent: the scenario {scenario} stands on no file")
        elif example.get("x-kroker-scenario") != scenario:
            failures.append(f"{_rel(path)} does not carry the scenario {scenario}")
        if carried[scenario] != 1:
            failures.append(f"{scenario} stands on {carried[scenario]} files, expected one")
    for scenario in sorted(set(carried) - set(SCENARIO_FILES)):
        failures.append(f"{scenario} stands on a file of this task's, not one of the three")
    assert failures == []


# H12 - D8, the scenarios' own Then clauses in the examples: the quota's `ok` shows `claims_open` at
# 3 of 3 (AS-GW-05); the secret's `ok` shows an Anthropic secret with a DDL-valid name, a masked
# display and NO value (AS-CON-04); the `not-a-person-403` holds `code: not_a_person`, and the
# `forbidden-403` holds `title: Forbidden` with `code: not_in_mapped_role` (F-T66-c, F-T66-h); the
# decode's `ok` decodes at least a title and a chat-message pair, base64 `metadata.encoding` with
# `json/plain` among them and base64 `data` (AS-HYB-04); the encode's `ok` holds base64
# `metadata.encoding` for `encrypted/kroker-v1` and base64 ciphertext `data`. Premise: the example
# files.
def test_h12_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the three examples directories hold no file")
    _words(failures)
    assert failures == []


def _words(failures: list[str]) -> None:
    """The H12 walk: the words each named example carries."""
    quota = _value("quotas", "quotas_getUsage", "ok")
    items = quota.get("items") if isinstance(quota, dict) else None
    shown = [item for item in items or [] if isinstance(item, dict)]
    if not any(
        item.get("counter") == "claims_open" and item.get("used") == 3 and item.get("limit") == 3
        for item in shown
    ):
        failures.append("quotas_getUsage's ok does not show claims_open at 3 of 3")
    secret = _value("secrets", "secrets_setSecret", "ok")
    name = secret.get("name") if isinstance(secret, dict) else None
    if (
        not isinstance(name, str)
        or re.fullmatch(SECRET_NAME_PATTERN, name) is None
        or "anthropic" not in name.lower()
    ):
        failures.append("secrets_setSecret's ok does not name an Anthropic secret by a valid name")
    if not isinstance(secret, dict) or not secret.get("masked") or "value" in secret:
        failures.append("secrets_setSecret's ok holds no masked display, or holds a value")
    refused = _value("secrets", "secrets_setSecret", "not-a-person-403")
    if not isinstance(refused, dict) or refused.get("code") != "not_a_person":
        failures.append("secrets_setSecret's not-a-person-403 does not hold not_a_person")
    forbidden = _value("secrets", "secrets_setSecret", "forbidden-403")
    if (
        not isinstance(forbidden, dict)
        or forbidden.get("title") != "Forbidden"
        or forbidden.get("code") != "not_in_mapped_role"
    ):
        failures.append("secrets_setSecret's forbidden-403 is not Forbidden / not_in_mapped_role")
    decoded = _payloads(_value("codec", "codec_decodePayloads", "ok"))
    encodings = [_encoding(payload) for payload in decoded]
    if len(decoded) < 2 or JSON_PLAIN not in encodings:
        failures.append(
            "codec_decodePayloads' ok does not decode a title and a message as json/plain"
        )
    if not all(_is_base64(encoding) for encoding in encodings) or not all(
        _is_base64(payload.get("data")) for payload in decoded
    ):
        failures.append("codec_decodePayloads' ok holds an encoding or data that is not base64")
    encoded = _payloads(_value("codec", "codec_encodePayloads", "ok"))
    if not encoded or any(_encoding(payload) != ENCRYPTED for payload in encoded):
        failures.append("codec_encodePayloads' ok does not encode to encrypted/kroker-v1")
    if not all(_is_base64(payload.get("data")) for payload in encoded):
        failures.append("codec_encodePayloads' ok holds ciphertext that is not base64")
