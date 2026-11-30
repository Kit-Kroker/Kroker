"""The audit document and the two domains' cross-cutting rows: the audit list, the examples, the
scenarios, the content classes and the references (T047).

Complements `test_capabilities.py`, which holds the reader and the capabilities rows H01 to H09.
This file holds H10 to H16 of the same contract (Part D, on D2, D6, D7, D11 and D12): the audit
path file and its one GET, the audit entry and the list, the examples of both domains, the
scenarios their `x-kroker-scenario` values name, the content classes of the two domains' free
text, and the shared schemas the two domains reference. It takes the reader from
`test_capabilities.py`: its constants as attributes (`reader.PATHS`), and its functions by name.
The refusals are qa-chaos's, in `test_audit_chaos.py`.
"""

import re
from pathlib import Path
from typing import Any

import jsonschema

from tests.contracts import test_capabilities as reader
from tests.contracts.test_capabilities import (
    _at,
    _base,
    _counted,
    _documents,
    _example_files,
    _find,
    _inline,
    _locate,
    _media,
    _nodes,
    _nullable,
    _prop,
    _props,
    _reached,
    _rel,
    _response_at,
    _responses,
    _schema_at,
    _targets,
    deref,
    free_text,
    inventory_rows,
    load,
    response,
)


def _schema_file(name: str) -> Path:
    """The file of the audit schema `name`, asserted to exist: one schema per file (D1)."""
    path = _at(reader.ROOT, reader.SCHEMAS / "audit" / f"{name}.yaml")
    assert path.is_file(), f"premise: {_rel(path)} is absent"
    return path


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (D1 - `AuditEntry.yaml` holds `AuditEntry:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _schemas(root: Path, domain: str) -> list[tuple[Path, Any]]:
    """The domain's documents, each schema file unwrapped: a walk starts at the schema and its
    pointers are the schema's; the path file stays as it is."""
    return [(file, _unwrap(document, file)) for file, document in _documents(root, domain)]


def _refers(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a mapping is a `$ref` that names `pointer` in the file `target`."""
    if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
        return False
    _, file, found = _locate(node["$ref"], base)
    return file.resolve() == target and found == pointer


def _refers_nullable(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a `$ref` to `pointer` in `target` is nullable: a nullable sibling of the `$ref`, or
    a oneOf or anyOf that holds the `$ref` beside a null member."""
    if not isinstance(node, dict):
        return False
    if _refers(node, base, target, pointer):
        return node.get("nullable") is True
    for key in ("oneOf", "anyOf"):
        members = node.get(key)
        if not isinstance(members, list):
            continue
        refers = any(_refers(member, base, target, pointer) for member in members)
        nulls = any(isinstance(m, dict) and m.get("type") == "null" for m in members)
        if refers and nulls:
            return True
    return False


def _served(root: Path = reader.ROOT) -> set[str]:
    """The scenarios the Serves cells of both domains name, the ranges written out: `AS-ID-15/17`
    names AS-ID-15 and AS-ID-17."""
    named: set[str] = set()
    for domain in reader.DOMAINS:
        for row in inventory_rows(root, domain):
            for group in re.findall(r"AS-ID-(\d+(?:/\d+)*)", row["serves"]):
                named.update(f"AS-ID-{number}" for number in group.split("/"))
    return named


# H10 — D2: the audit path file's keys equal the root's one $ref target (openapi.yaml:104) and the
# inventory's one path; its path item holds the get and no other method: no write operation (D11).
def test_h10_the_audit_path_file_holds_the_root_reference_and_the_one_get() -> None:
    _counted(reader.ROOT, "audit")
    targets = _targets(reader.ROOT, "audit")
    document = load(_at(reader.ROOT, reader.PATHS["audit"]))
    inventory = {row["path"] for row in inventory_rows(reader.ROOT, "audit")}
    failures: list[str] = []
    if not targets:
        failures.append("the root holds no $ref into paths/audit.yaml")
    if set(document) != targets:
        failures.append(
            f"the path file's keys are {sorted(document)}, "
            f"the root's reference into it is {sorted(targets)}"
        )
    if set(document) != inventory:
        failures.append(
            f"the path file's keys are {sorted(document)}, "
            f"the inventory's paths are {sorted(inventory)}"
        )
    methods = {
        str(key)
        for item in document.values()
        if isinstance(item, dict)
        for key in item
        if key in reader.METHODS
    }
    if methods != {"get"}:
        failures.append(f"the path item holds the methods {sorted(methods)}, expected only get")
    assert failures == []


# H11 — D11: the audit entry: id an integer; principal a $ref to core.yaml#/Principal; channel a
# $ref to core.yaml#/Channel; project a nullable $ref to core.yaml#/ProjectRef; policy_diff
# nullable, holding before and after, and not required (F-T47-12; Part G, the fourth paragraph).
def test_h11_the_audit_entry_carries_its_ids_refs_and_policy_diff() -> None:
    path = _schema_file("AuditEntry")
    entry = _unwrap(load(path), path)
    raw = entry.get("properties")
    props: dict[str, Any] = raw if isinstance(raw, dict) else {}
    core = _at(reader.ROOT, reader.CORE).resolve()
    failures: list[str] = []
    if _prop(props, "id").get("type") != "integer":
        failures.append("AuditEntry.id is not an integer")
    if not _refers(props.get("principal"), path, core, "/Principal"):
        failures.append("AuditEntry.principal is not a $ref to core.yaml#/Principal")
    if not _refers(props.get("channel"), path, core, "/Channel"):
        failures.append("AuditEntry.channel is not a $ref to core.yaml#/Channel")
    if not _refers_nullable(props.get("project"), path, core, "/ProjectRef"):
        failures.append("AuditEntry.project is not a nullable $ref to core.yaml#/ProjectRef")
    policy = _inline(props.get("policy_diff"), path)
    if not _nullable(policy):
        failures.append("AuditEntry.policy_diff is not nullable")
    diff = _props(policy, path) if isinstance(policy, dict) else {}
    for name in ("before", "after"):
        if name not in diff:
            failures.append(f"policy_diff holds no {name}")
    required = entry.get("required")
    if isinstance(required, list) and "policy_diff" in required:
        failures.append("AuditEntry.required names policy_diff: it is nullable, not required")
    assert failures == []


# H12 — D11: the audit list: the parameters project, principal, action, from, to, cursor and limit;
# a 200 whose body is {items, next_cursor}, next_cursor a $ref to core's PageInfo cursor; a 401; a
# 403 (F-T47-8).
def test_h12_the_audit_list_takes_its_filters_and_pages_by_the_envelope() -> None:
    found = _counted(reader.ROOT, "audit")
    op = _find(found, "GET", "/audit")
    assert op is not None, "premise: the audit path file holds no GET /audit"
    base = _base(reader.ROOT, "audit")
    core = _at(reader.ROOT, reader.CORE).resolve()
    failures: list[str] = []
    names: set[str] = set()
    for parameter in op.get("parameters", []):
        resolved = deref(parameter, base)
        if isinstance(resolved, dict):
            names.add(str(resolved.get("name")))
    for name in ("project", "principal", "action", "from", "to", "cursor", "limit"):
        if name not in names:
            failures.append(f"the list takes no {name} parameter")
    located = _schema_at(op, "200", reader.ROOT, "audit")
    if located is None:
        failures.append("GET /audit documents no 200 body schema")
    else:
        schema, file = located
        raw = schema.get("properties")
        envelope: dict[str, Any] = raw if isinstance(raw, dict) else {}
        if _prop(envelope, "items").get("type") != "array":
            failures.append("the 200 body holds no items array")
        if not _refers(envelope.get("next_cursor"), file, core, "/PageInfo/properties/next_cursor"):
            failures.append("next_cursor is not a $ref to core.yaml's PageInfo cursor")
    if response(op, "401", reader.ROOT, "audit") is None:
        failures.append("GET /audit documents no 401")
    if response(op, "403", reader.ROOT, "audit") is None:
        failures.append("GET /audit documents no 403")
    assert failures == []


# H13 — D7: every response with content holds a non-empty examples map of $refs into the domain's
# examples directory, each dereferencing to a value; every file under both directories names a real
# operation and a declared response, every operation has its case named ok, and every value
# validates against its response's dereferenced schema (jsonschema, Draft 2020-12).
def test_h13_the_examples_are_referenced_named_and_valid() -> None:
    failures: list[str] = []
    for domain in reader.DOMAINS:
        found = _counted(reader.ROOT, domain)
        base = _base(reader.ROOT, domain)
        directory = _at(reader.ROOT, reader.EXAMPLES[domain])
        files = _example_files(reader.ROOT, domain)
        if not files:
            failures.append(f"premise: {_rel(directory)} holds no file")
        for method, path, op in found:
            label = f"{method} {path}"
            for status in _responses(op):
                body = response(op, status, reader.ROOT, domain)
                content = body.get("content") if isinstance(body, dict) else None
                if not isinstance(content, dict):
                    continue
                for media, media_body in content.items():
                    examples = media_body.get("examples") if isinstance(media_body, dict) else None
                    if not isinstance(examples, dict) or not examples:
                        failures.append(f"{label} {status} {media}: no examples map")
                        continue
                    for case, entry in examples.items():
                        if not (isinstance(entry, dict) and isinstance(entry.get("$ref"), str)):
                            failures.append(f"{label} {status} {case}: not a $ref")
                            continue
                        target = (base.parent / entry["$ref"].partition("#")[0]).resolve()
                        if not target.is_file() or not target.is_relative_to(directory.resolve()):
                            failures.append(f"{label} {status} {case}: no example file in {domain}")
                            continue
                        if "value" not in deref(entry, base):
                            failures.append(f"{label} {status} {case}: the example holds no value")
        failures += _named_examples(domain, found, files)
    assert failures == []


def _named_examples(
    domain: str, found: list[tuple[str, str, dict[str, Any]]], files: list[Path]
) -> list[str]:
    """The failures of the example files of `domain` (H13): each names an operation and a declared
    response, holds a value that validates, and each operation has its case named ok."""
    failures: list[str] = []
    by_id = {op.get("operationId"): op for _, _, op in found}
    names = {file.name for file in files}
    for file in files:
        name = file.name
        op_id, _, rest = name.partition(".")
        case = rest[: -len(".yaml")] if rest.endswith(".yaml") else rest
        if op_id not in by_id:
            failures.append(f"{name} names no operation of the {domain} path file")
            continue
        op = by_id[op_id]
        declared = list(_responses(op))
        token = case.split(".", 1)[0].rsplit("-", 1)[-1]
        if re.fullmatch(r"\d{3}|\dxx|default", token):
            if token not in declared:
                failures.append(f"{name} names response {token}, not declared by the operation")
                continue
            status = token
        else:
            twos = [text for text in declared if text.startswith("2")]
            if len(twos) != 1:
                failures.append(f"{name}: the operation does not have one 2xx response")
                continue
            status = twos[0]
        value_file = load(file)
        if "value" not in value_file:
            failures.append(f"{name} holds no value")
            continue
        located = _response_at(op, status, reader.ROOT, domain)
        chosen = _media(located[0]) if located is not None else None
        if chosen is None:
            if value_file["value"] is not None:
                failures.append(f"{name}: the response has no content, the value is not null")
            continue
        media_body = chosen[1] if isinstance(chosen[1], dict) else {}
        schema = media_body.get("schema")
        if located is None or schema is None:
            failures.append(f"{name}: the response's media holds no schema")
            continue
        resolved = _inline(schema, located[1])
        for error in jsonschema.Draft202012Validator(resolved).iter_errors(value_file["value"]):
            failures.append(f"{name}: the value fails {status}'s schema: {error.message}")
    for method, path, op in found:
        ok_name = f"{op.get('operationId')}.ok.yaml"
        if ok_name not in names:
            failures.append(f"{method} {path} has no case named ok ({ok_name})")
    return failures


# H14 — D7: the x-kroker-scenario values over both domains' examples are the five the Serves cells
# name, each at least once and no other; AS-ID-16 is named by no cell and carries no file (F-T47-3).
def test_h14_the_examples_name_the_scenarios_the_serves_cells_name() -> None:
    served = _served(reader.ROOT)
    failures: list[str] = []
    if len(served) != 5:
        failures.append(f"premise: the Serves cells name {len(served)} scenarios, expected 5")
    found: set[str] = set()
    for domain in reader.DOMAINS:
        files = _example_files(reader.ROOT, domain)
        if not files:
            failures.append(f"premise: {domain}'s examples directory holds no file")
        for file in files:
            scenario = load(file).get("x-kroker-scenario")
            if isinstance(scenario, str):
                found.add(scenario)
    if not found:
        failures.append("the examples name no scenario")
    for missing in sorted(served - found):
        failures.append(f"no example names the scenario {missing}")
    for extra in sorted(found - served):
        failures.append(f"an example names {extra}, which no Serves cell names")
    assert failures == []


# H15 — D6: every free-text string under both domains' schemas and in both path files declares B,
# C or D; and no node of the two domains declares A or B. The free text is class D here (D6).
def test_h15_the_free_text_is_classed_and_none_is_a_or_b() -> None:
    documents: list[tuple[Path, Any]] = []
    failures: list[str] = []
    for domain in reader.DOMAINS:
        if not _at(reader.ROOT, reader.SCHEMAS / domain).is_dir():
            failures.append(f"premise: {_rel(_at(reader.ROOT, reader.SCHEMAS / domain))} is absent")
        documents += _schemas(reader.ROOT, domain)
    nodes = list(_nodes(documents))
    for file, pointer, node in nodes:
        marker = node.get(reader.MARKER)
        if marker in ("A", "B"):
            failures.append(f"{_rel(file)}#{pointer} declares {marker}; no field here is A or B")
    free = [(file, pointer, node) for file, pointer, node in nodes if free_text(node)]
    if not free:
        failures.append("the walk found no free-text string under the two domains")
    for file, pointer, node in free:
        if node.get(reader.MARKER) not in ("B", "C", "D"):
            failures.append(
                f"{_rel(file)}#{pointer} is free text, and declares {reader.MARKER} "
                f"{node.get(reader.MARKER)!r}"
            )
    assert failures == []


# H16 — D8, D9, D11: the two domains reference the shared Principal, Channel and ProjectRef and
# PageInfo's cursor by $ref, and no schema of the two domains restates their fields.
def test_h16_the_domains_reference_the_shared_principal_channel_and_project_ref() -> None:
    documents: list[tuple[Path, Any]] = []
    for domain in reader.DOMAINS:
        documents += _schemas(reader.ROOT, domain)
    reached: set[tuple[Path, str]] = set()
    for file, document in documents:
        _reached(document, file, reached)
    core_file = _at(reader.ROOT, reader.CORE).resolve()
    failures: list[str] = []
    for pointer in ("/Principal", "/Channel", "/ProjectRef", "/PageInfo/properties/next_cursor"):
        if (core_file, pointer) not in reached:
            failures.append(f"the domains do not reach core.yaml#{pointer} by $ref")
    core = load(_at(reader.ROOT, reader.CORE))
    principal = set(core.get("Principal", {}).get("properties", {}))
    project_ref = set(core.get("ProjectRef", {}).get("properties", {}))
    channel = {str(value) for value in core.get("Channel", {}).get("enum", [])}
    for file, pointer, node in _nodes(documents):
        props = node.get("properties")
        if isinstance(props, dict):
            for name, fields in (("Principal", principal), ("ProjectRef", project_ref)):
                if fields and fields <= set(props):
                    failures.append(f"{_rel(file)}#{pointer} restates the fields of {name}")
            cursor = props.get("next_cursor")
            if isinstance(cursor, dict) and "$ref" not in cursor and "type" in cursor:
                failures.append(f"{_rel(file)}#{pointer} restates PageInfo's next_cursor")
        values = node.get("enum")
        if isinstance(values, list) and channel and {str(v) for v in values} == channel:
            failures.append(f"{_rel(file)}#{pointer} restates the values of Channel")
    assert failures == []
