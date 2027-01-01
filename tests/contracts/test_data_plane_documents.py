"""The data plane's documents plane (T063): the response sets, the problem schemas, the entities,
the examples, the four scenarios, the stream's shape and the examples' own words.

Complements `test_data_plane.py`, which holds the reader and the rows H01 to H06 of
`.workspace/tmp/2026-12-08-p7-T063-contract.md`, Part D. This file holds H07 to H13 of the same
contract: the response sets of the thirteen operations (D8), the problem schemas the five domains
mint and the codes they admit (D1 (b), D6), the entities and their members (D8, D9), the examples
(D7), the four scenarios (D7, F-T63-4), the stream's shape and the query rows (D2, D8, F-T63-7),
and the contract's own words in the examples (D7, D8). It takes the reader from
`test_data_plane.py` by name. A row that needs a document the tree does not hold fails by an
assertion naming it, never by an exception.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

from tests.contracts import test_data_plane as reader
from tests.contracts.test_data_plane import (
    _code_values,
    _example_files,
    _header,
    _locate,
    _nodes,
    _oid,
    _params,
    _rel,
    _responses,
    _schema,
    _thirteen,
    deref,
    free_text,
    inventory_rows,
    load,
    response,
)

# D8's table, by operationId: the response sets the thirteen document, verbatim.
STATUSES: dict[str, set[str]] = {
    "artifacts_listArtifacts": {"200", "401", "404", "422"},
    # CR-P3-15: an unreadable body is a declared 500 on both reads
    "artifacts_getArtifact": {"200", "401", "404", "500"},
    "artifacts_getArtifactContent": {"200", "401", "404", "500"},
    "memory_listRecall": {"200", "401", "404", "422"},
    "board_listProjects": {"200", "401"},
    "board_listTasks": {"200", "401", "404"},
    "board_getTask": {"200", "401", "404"},
    "board_listEvents": {"200", "401", "404"},
    "board_getStats": {"200", "401", "404"},
    "board_claimTaskAsPerson": {"201", "401", "403", "404", "409"},
    "board_updateTaskAsPerson": {"200", "401", "403", "404", "412", "422"},
    "swarm_listActivity": {"200", "401", "404"},
    "sessions_streamEvents": {"200", "401", "404"},
}
# D6: the one code each problem status admits; the claim's 409 admits its two conflicts.
# CR-P3-15: the artifacts' 500 admits internal_error.
CODES: dict[str, set[str]] = {
    "401": {"unauthenticated"},
    "403": {"not_a_person"},
    "404": {"not_found"},
    "409": {"idempotency_mismatch", "task_locked"},
    "412": {"stale_if_match"},
    "422": {"validation_failed"},
    "500": {"internal_error"},
}
# D1 (b), D6: the problem statuses each domain mints its own set for (CR-P3-15 grew the registry:
# core's ProblemCode now also registers internal_error, the artifacts' 500).
DOMAIN_STATUSES: dict[str, set[str]] = {
    "artifacts": {"401", "404", "422", "500"},
    "memory": {"401", "404", "422"},
    "board": {"401", "403", "404", "409", "412", "422"},
    "swarm": {"401", "404"},
    "sessions": {"401", "404"},
}
# D1 (b), D8: the entities of the five directories, by name, and the directory each lives in.
ENTITY_TAGS: dict[str, str] = {
    "Artifact": "artifacts",
    "ArtifactList": "artifacts",
    "ArtifactSummary": "artifacts",
    "RecallList": "memory",
    "RecallEntry": "memory",
    "ProjectList": "board",
    "Task": "board",
    "TaskList": "board",
    "TaskPatch": "board",
    "Claim": "board",
    "BoardEvent": "board",
    "BoardEventList": "board",
    "BoardStats": "board",
    "ActivityList": "swarm",
    "ActivityRow": "swarm",
    "SessionEvent": "sessions",
}
# D8: each entity's members, the names the contract gives them, verbatim (the ones H09 names).
MEMBERS: dict[str, tuple[str, ...]] = {
    "Claim": ("fencing_value", "lease_expires_at", "claimer"),
    "Task": ("status", "etag"),
    "ArtifactList": ("items", "page"),
    "TaskList": ("items", "page"),
    "TaskPatch": ("title", "status"),
}
# D8: the members that are a `$ref` into a core schema, never retyped (F-T50-1); `[]` marks arrays.
REFS: dict[str, dict[str, str]] = {
    "ArtifactList": {"page": "PageInfo"},
    "TaskList": {"page": "PageInfo"},
    "RecallList": {"page": "PageInfo"},
    "BoardEventList": {"page": "PageInfo"},
    "ProjectList": {"items": "ProjectRef[]"},
}
CORE_NAMES = frozenset({"ProjectRef", "PageInfo"})
# D8: FR-SWM-034's five columns, the closed enum of a task's status (the FR's MUST list).
COLUMNS = 5
# D7, F-T63-4: the four scenarios, each on exactly one file of this task's, in its own domain.
SCENARIO_FILES: dict[str, str] = {
    "AS-RD-01": "artifacts/artifacts_listArtifacts.ok.yaml",
    "AS-RUN-02": "sessions/sessions_streamEvents.ok.yaml",
    "AS-SWM-02": "board/board_listTasks.ok.yaml",
    "AS-SWM-07": "swarm/swarm_listActivity.ok.yaml",
}
# D8: the event kinds FR-RUN-010 names, four: agent turns, tool calls, file writes, denials.
STREAM_KINDS = 4
# D8, D2: the query names a row takes, read from the inventory (the two rows that name one).
QUERY_ROWS = ("artifacts_listArtifacts", "memory_listRecall")
# CR-P3-02 §4.3: the board's 422 gains a second example for the code it already has (the verdict
# a person may not set), so one code may name two examples, for this one response and no other.
TWO_EXAMPLES = frozenset({("board_updateTaskAsPerson", "422", "validation_failed")})
# D1 (b), F-T63-7: the words of a scenario's example case: a status token at the case's end.
STATUS_TOKEN = re.compile(r"(\d{3})(?:\.|$|-)")
# D7: the example directories, by tag, and the named blocks no example of this task may hold.
BLOCK = re.compile(r"^(brain|lab|quota|quotas)($|[_-])")


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (`Claim.yaml` holds `Claim:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _entity_path(name: str) -> Path:
    """The file an entity lives in: core's for ProjectRef and PageInfo, else its tag's directory."""
    if name in CORE_NAMES:
        return reader._at(reader.ROOT, reader.CORE)
    tag = ENTITY_TAGS.get(name, "")
    return reader._at(reader.ROOT, reader.SCHEMAS / tag / f"{name}.yaml")


def _document(name: str, failures: list[str]) -> tuple[dict[str, Any], Path] | None:
    """The schema `name` of its tag's directory, unwrapped, and its file; None, with the failure
    naming the file, when the tree does not hold it."""
    path = _entity_path(name)
    if not path.is_file():
        failures.append(f"{_rel(path)} is absent: the entity {name} stands on no file")
        return None
    return _unwrap(load(path), path), path.resolve()


def _raw_props(body: dict[str, Any]) -> dict[str, Any]:
    """The properties a schema holds AS THEY STAND in its file, its `$ref`s not followed."""
    props = body.get("properties")
    return props if isinstance(props, dict) else {}


def _prop(props: dict[str, Any], name: str) -> dict[str, Any]:
    """The property `name` of a schema's properties, as a mapping; `{}` when it is not there."""
    value = props.get(name)
    return value if isinstance(value, dict) else {}


def _required(body: dict[str, Any]) -> set[str]:
    """The names a schema requires, as a set; empty when it requires none."""
    required = body.get("required")
    return {str(name) for name in required} if isinstance(required, list) else set()


def _refers(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a mapping is a `$ref` that names `pointer` in the file `target` (resolved)."""
    if not (isinstance(node, dict) and isinstance(node.get("$ref"), str)):
        return False
    try:
        _, file, found = _locate(node["$ref"], base)
    except ValueError:
        return False
    return file == target.resolve() and found == pointer


def _points_at(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a schema is a `$ref` that names `pointer` in `target`, directly or as a member of
    an allOf, oneOf or anyOf."""
    if _refers(node, base, target, pointer):
        return True
    if not isinstance(node, dict):
        return False
    for key in ("allOf", "oneOf", "anyOf"):
        members = node.get(key)
        if isinstance(members, list) and any(
            _refers(member, base, target, pointer) for member in members
        ):
            return True
    return False


def _targets(node: Any, base: Path, name: str) -> bool:
    """Whether a property names the schema `name` by `$ref`; `name[]` names its array's items."""
    if name.endswith("[]"):
        items = node.get("items") if isinstance(node, dict) else None
        return _points_at(items, base, _entity_path(name[:-2]), f"/{name[:-2]}")
    return _points_at(node, base, _entity_path(name), f"/{name}")


def _registry() -> set[str]:
    """The registered codes: the enum of core.yaml's ProblemCode."""
    registry = load(reader._at(reader.ROOT, reader.CORE)).get("ProblemCode", {}).get("enum")
    return {str(code) for code in registry} if isinstance(registry, list) else set()


def _entries(op: dict[str, Any], status: str, base: Path) -> list[tuple[str, Path, str]] | None:
    """The examples of the response at `status`: (case, file, ref) for each `$ref`, the `$ref`
    followed from the operation's own path file; None when the response documents no content."""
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


def _value(oid: str, case: str) -> Any:
    """The `value` of the example file `<oid>.<case>.yaml` of the operation's tag, or None."""
    tag = oid.partition("_")[0]
    example = _example(reader._at(reader.ROOT, reader.EXAMPLES / tag / f"{oid}.{case}.yaml"))
    return example.get("value") if example is not None else None


def _stream_media(op: dict[str, Any], base: Path) -> dict[str, Any] | None:
    """The media type of the 200 that carries the `text/event-stream`, or None when it has none."""
    body = response(op, "200", base)
    content = body.get("content") if isinstance(body, dict) else None
    if not isinstance(content, dict):
        return None
    media = content.get("text/event-stream")
    return media if isinstance(media, dict) else None


# H07 — D8: the response sets of the thirteen EQUAL D8's table, read by operationId; no 429 on any
# of the thirteen. Premise: the thirteen operations.
def test_h07_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    for method, path, op, _ in _thirteen(failures):
        oid = _oid(op)
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the thirteen")
            continue
        if declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
        if "429" in declared:
            failures.append(f"{oid} documents a 429, and no row of the thirteen does")
    assert failures == []


# H08 — D1 (b), D6: each of the five domains mints its own problem schemas, one for each status its
# rows document (401, 404, 422 - the board's 403, 409 and 412, the artifacts' 500 too); each admits
# exactly the codes CODES gives its status, every code REGISTERED in core's ProblemCode (CR-P3-15
# registered internal_error there); every problem response of the thirteen `$ref`s a schema of its
# OWN domain's, at its status; no CsrfRejected is minted, and no row documents a 429. Premise: the
# five directories.
def test_h08_each_domain_mints_its_problem_schemas_and_they_register() -> None:
    failures: list[str] = []
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    for tag in reader.TAGS:
        directory = reader.SCHEMAS / tag
        if not directory.is_dir():
            failures.append(
                f"{_rel(directory)} is absent: the {tag} problem schemas stand on no file"
            )
    try:
        for method, path, op, base in _thirteen(failures):
            oid = _oid(op)
            tag = oid.partition("_")[0]
            for status in _responses(op):
                if not status.startswith("4"):
                    continue
                schema = _schema(response(op, status, base))
                ref = schema.get("$ref") if isinstance(schema, dict) else None
                if not isinstance(ref, str):
                    failures.append(f"{oid} {status} documents no problem schema by $ref")
                    continue
                target = (base.parent / ref.partition("#")[0]).resolve()
                if target.parent != (reader.SCHEMAS / tag).resolve():
                    failures.append(f"{oid} {status} $refs {ref}, not a schema of its {tag}")
                    continue
                if not target.is_file():
                    failures.append(f"{oid} {status} $refs {ref}, and the tree holds no such file")
                    continue
                codes = _code_values(_unwrap(load(target), target))
                if codes != CODES.get(status, set()):
                    failures.append(
                        f"{oid} {status} admits {sorted(codes)}, expected "
                        f"{sorted(CODES.get(status, set()))}"
                    )
                for item in sorted(codes - registry):
                    failures.append(f"{oid} {status} admits {item}, not in ProblemCode")
            if "429" in _responses(op):
                failures.append(f"{method} {path} documents a 429")
        for tag, statuses in DOMAIN_STATUSES.items():
            directory = (reader.SCHEMAS / tag).resolve()
            admitted: set[str] = set()
            for file in sorted(directory.glob("*.yaml")) if directory.is_dir() else []:
                admitted |= _code_values(_unwrap(load(file), file))
                if file.stem == "CsrfRejected" or "csrf_rejected" in _code_values(load(file)):
                    failures.append(f"{_rel(file)} mints csrf_rejected: no data-plane session")
            for status in sorted(statuses):
                if not CODES[status] <= admitted:
                    failures.append(
                        f"the {tag} directory admits none of {sorted(CODES[status])}, the {status}"
                    )
    except ValueError as exc:
        failures.append(f"a $ref of the data-plane documents names no file: {exc}")
    assert failures == []


# H09 — D8, F-T50-1: the entities carry their members and their `$ref`s. Claim holds fencing_value,
# lease_expires_at and claimer; Task holds status over FR-SWM-034's five columns (a closed enum of
# five) and etag; ArtifactList and TaskList hold items and page; the core's ProjectRef and PageInfo
# are `$ref`s, never retyped; the update's TaskPatch requires nothing (its fields are OPTIONAL); the
# stream's union is a NAMED schema of the sessions directory under x-kroker-events; no string of the
# five directories is free text unless it declares its content class (D6). Premise: the entities.
def test_h09_the_entities_carry_their_members_and_their_refs() -> None:
    failures: list[str] = []
    try:
        _entities(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the data-plane documents names no file: {exc}")
    assert failures == []


def _entities(failures: list[str]) -> None:
    """The H09 walk: every entity's members, its `$ref`s, its status, its optional body, its union,
    and the free text of the five directories."""
    loaded: dict[str, tuple[dict[str, Any], Path]] = {}
    for name in ENTITY_TAGS:
        found = _document(name, failures)
        if found is not None:
            loaded[name] = found
    for name, members in MEMBERS.items():
        if name not in loaded:
            continue
        body, path = loaded[name]
        props = _raw_props(body)
        for member in members:
            if member not in props:
                failures.append(f"{name} lacks {member}")
        if name == "Claim" and not {"fencing_value", "lease_expires_at"} <= _required(body):
            failures.append("Claim does not require fencing_value and lease_expires_at")
        if name == "Task":
            status = _prop(props, "status")
            values = status.get("enum")
            if not isinstance(values, list) or len(values) != COLUMNS:
                failures.append(f"Task's status is not an enum of FR-SWM-034's {COLUMNS} columns")
        if name == "TaskPatch" and _required(body):
            failures.append(f"TaskPatch requires {sorted(_required(body))}, all OPTIONAL")
    for name, refs in REFS.items():
        if name not in loaded:
            continue
        body, path = loaded[name]
        props = _raw_props(body)
        for field, target in refs.items():
            if field in props and not _targets(props[field], path, target):
                failures.append(f"{name}.{field} is not a $ref of {target} by $ref")
    if "SessionEvent" in loaded:
        stream = reader.operations(tag="sessions")
        names = [op for _, _, op, _ in stream if _oid(op) == "sessions_streamEvents"]
        if not names:
            failures.append("sessions_streamEvents is absent, and its union names no schema")
    files = [path for tag in reader.TAGS for path in (reader.SCHEMAS / tag).glob("*.yaml")]
    for file in sorted(files):
        for _, pointer, node in _nodes([(file, load(file))]):
            if free_text(node) and "x-kroker-content-class" not in node:
                failures.append(
                    f"{_rel(file)} {pointer} is free text with no x-kroker-content-class"
                )


# H10 — D7, D6: the examples are referenced, named and one per code. Every file under the five tag
# directories is referenced by exactly one operation response, and each reference lies in its own
# tag's directory; each case is named, and a 4xx case ends in its status token; each 2xx's one
# case is `ok`; each 4xx holds one example per code its problem schema admits, and no other.
# Premise: the examples directory holds files.
def test_h10_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    try:
        _examples(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the data-plane examples names no file: {exc}")
    assert failures == []


def _examples(failures: list[str]) -> None:
    """The H10 walk: every example referenced once, named, in its tag, and one per code."""
    files = _example_files()
    if not files:
        failures.append("premise: the data plane's examples directory holds no file")
    referenced: Counter[Path] = Counter()
    for _, _, op, base in _thirteen(failures):
        oid = _oid(op)
        tag = oid.partition("_")[0]
        for status in _responses(op):
            entries = _entries(op, status, base)
            if entries is None:
                continue
            if not entries:
                failures.append(f"{oid} {status} documents content and no example")
            cases = {case for case, _, _ in entries}
            if status.startswith("2") and cases != {"ok"}:
                failures.append(f"{oid} {status} holds {sorted(cases)}, expected ['ok']")
            codes = _code_values(_unwrap_response(op, status, base))
            seen: Counter[str] = Counter()
            for case, target, ref in entries:
                referenced[target] += 1
                if not case.strip():
                    failures.append(f"{oid} {status} holds an example with no name")
                if not target.is_relative_to((reader.EXAMPLES / tag).resolve()):
                    failures.append(f"{oid} {status} names {ref}, outside the {tag} directory")
                    continue
                if status.startswith("4"):
                    token = STATUS_TOKEN.search(case)
                    if token is None or token.group(1) != status:
                        failures.append(f"{oid}: case {case!r} does not name {status}")
                example = _example(target)
                if example is None:
                    failures.append(f"{oid} {status} names {ref}, and the tree holds no such file")
                    continue
                value = example.get("value")
                if status.startswith("4"):
                    seen[str(value.get("code") if isinstance(value, dict) else None)] += 1
            want = {code: 2 if (oid, status, code) in TWO_EXAMPLES else 1 for code in codes}
            if status.startswith("4") and dict(seen) != want:
                failures.append(
                    f"{oid} {status} holds codes {sorted(seen)} once each, "
                    f"the response admits {sorted(codes)}"
                )
    for file in files:
        if referenced[file.resolve()] != 1:
            failures.append(
                f"{_rel(file)} is referenced {referenced[file.resolve()]} times, expected once"
            )


def _unwrap_response(op: dict[str, Any], status: str, base: Path) -> dict[str, Any]:
    """The schema a problem response's body holds, its `$ref` followed (deref, from the path file
    `base`); {} when it has none."""
    schema = deref(_schema(response(op, status, base)), base)
    return schema if isinstance(schema, dict) else {}


# H11 — D7, F-T63-4: each of the FOUR scenarios the line names stands on exactly one file of this
# task's, each in its own domain: AS-RD-01 on artifacts_listArtifacts.ok.yaml, AS-RUN-02 on
# sessions_streamEvents.ok.yaml, AS-SWM-02 on board_listTasks.ok.yaml, AS-SWM-07 on
# swarm_listActivity.ok.yaml; no other id stands on any file of the five directories; no id stands
# on two. Premise: the examples directory holds files.
def test_h11_each_of_the_four_scenarios_stands_on_its_one_file() -> None:
    failures: list[str] = []
    try:
        _scenarios(failures)
    except ValueError as exc:
        failures.append(f"a file of the data-plane examples is not a mapping: {exc}")
    assert failures == []


def _scenarios(failures: list[str]) -> None:
    """The H11 walk: each id on its one file, and no other id on any file of the directories."""
    files = _example_files()
    if not files:
        failures.append("premise: the data plane's examples directory holds no file")
    carried: Counter[str] = Counter()
    for path in files:
        doc = _example(path)
        marker = doc.get("x-kroker-scenario") if doc is not None else None
        if marker is not None:
            carried[str(marker)] += 1
    for scenario, name in SCENARIO_FILES.items():
        example = _example(reader._at(reader.ROOT, reader.EXAMPLES / name))
        if example is None:
            failures.append(f"{name} is absent: the scenario {scenario} stands on no file")
        elif example.get("x-kroker-scenario") != scenario:
            failures.append(f"{name} does not carry the scenario {scenario}")
        if carried[scenario] != 1:
            failures.append(f"{scenario} stands on {carried[scenario]} files, expected one")
    for scenario in sorted(set(carried) - set(SCENARIO_FILES)):
        failures.append(f"{scenario} stands on a file of this task's, not one of the four")


# H12 — D8, D2, F-T63-7: the stream's shape. text/event-stream on the sessions stream alone,
# Last-Event-ID a request header of it, and its event union named by x-kroker-events on that media
# type, a schema of the sessions directory; the two query rows' named parameters REQUIRED; a 404 on
# every row but the projects list. Premise: the thirteen operations.
def test_h12_the_stream_is_one_shape_the_queries_are_required_and_the_refusals_are_404() -> None:
    failures: list[str] = []
    try:
        _stream(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the data-plane operations names no file: {exc}")
    assert failures == []


def _stream(failures: list[str]) -> None:
    """The H12 walk: the stream's media, its header, its union, the query parameters, the 404s."""
    found = _thirteen(failures)
    rows = {row["operation_id"]: row for row in inventory_rows()}
    for method, path, op, base in found:
        oid = _oid(op)
        label = f"{method} {path}"
        body = response(op, "200", base)
        content = body.get("content") if isinstance(body, dict) else None
        media_types = set(content) if isinstance(content, dict) else set()
        if oid == "sessions_streamEvents":
            if media_types != {"text/event-stream"}:
                failures.append(f"{label} carries {sorted(media_types)}, text/event-stream alone")
            if _header(op, "Last-Event-ID", base) is None:
                failures.append(f"{label} takes no Last-Event-ID header")
            media = _stream_media(op, base)
            union = media.get("x-kroker-events") if media is not None else None
            union_file = reader.SCHEMAS / "sessions" / f"{union}.yaml"
            if not isinstance(union, str) or not union_file.is_file():
                failures.append(f"{label}: x-kroker-events names {union!r}, no sessions schema")
        elif "text/event-stream" in media_types:
            failures.append(f"{label} streams text/event-stream, and only the sessions stream does")
        row = rows.get(oid)
        if row is not None and oid in QUERY_ROWS:
            for name in row["query"]:
                named = [
                    param
                    for param in _params(op, base)
                    if param.get("name") == name and param.get("in") == "query"
                ]
                if len(named) != 1 or named[0].get("required") is not True:
                    failures.append(f"{oid}: query {name} is not one REQUIRED query parameter")
        if ("404" in _responses(op)) != (oid != "board_listProjects"):
            failures.append(f"{oid} documents a 404 that the table does not give it")


# H13 — D7, D8: the contract's own words in the examples. The artifacts list's ok holds only plans,
# each with kind, run and status (AS-RD-01's Then); the stream's ok holds FR-RUN-010's four kinds
# (agent turns, tool calls, file writes, denials); the task list's ok shows a task back in Open,
# its claim released (AS-SWM-02's Then); the activity's ok shows the failing criterion's return to
# unverified (AS-SWM-07's Then); the claim's ok holds a fencing_value and a lease_expires_at; NO
# example of the five directories holds a Brain, Lab or quota block. Premise: the example files.
def test_h13_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    try:
        _words(failures)
    except ValueError as exc:
        failures.append(f"a file of the data-plane examples is not a mapping: {exc}")
    assert failures == []


def _words(failures: list[str]) -> None:
    """The H13 walk: the words of each named example, and the absence of a Brain, Lab or quota
    block in any example of the five directories."""
    files = _example_files()
    if not files:
        failures.append("premise: the data plane's examples directory holds no file")
    listed = _value("artifacts_listArtifacts", "ok")
    items = listed.get("items") if isinstance(listed, dict) else None
    if not isinstance(items, list) or not items:
        failures.append("the artifacts list's ok holds no items")
    else:
        kinds = {item.get("kind") if isinstance(item, dict) else None for item in items}
        if kinds != {"Plan"}:
            failures.append(f"the artifacts list's ok lists kinds {sorted(map(str, kinds))}")
        for item in items:
            if not isinstance(item, dict) or not {"kind", "run", "status"} <= set(item):
                failures.append("an artifacts list's ok row lacks kind, run or status")
                break
    stream = _value("sessions_streamEvents", "ok")
    events = stream if isinstance(stream, list) else []
    kinds_seen = {event.get("type") for event in events if isinstance(event, dict)}
    if len(kinds_seen) < STREAM_KINDS:
        failures.append(f"the stream's ok holds {len(kinds_seen)} kinds, expected {STREAM_KINDS}")
    tasks = _value("board_listTasks", "ok")
    rows = tasks.get("items") if isinstance(tasks, dict) else None
    if not isinstance(rows, list) or not any(
        isinstance(row, dict)
        and row.get("status") == "open"
        and (row.get("claim") is None or _released(row.get("claim")))
        for row in rows
    ):
        failures.append("the task list's ok shows no task back in Open with its claim released")
    activity = _value("swarm_listActivity", "ok")
    rows = activity.get("items") if isinstance(activity, dict) else None
    if not isinstance(rows, list) or not any(
        isinstance(row, dict) and "unverified" in str(row.get("text", "")).lower() for row in rows
    ):
        failures.append("the activity's ok shows no failing criterion back to unverified")
    claim = _value("board_claimTaskAsPerson", "ok")
    if not isinstance(claim, dict) or not isinstance(claim.get("fencing_value"), int):
        failures.append("the claim's ok holds no integer fencing_value")
    elif not claim.get("lease_expires_at"):
        failures.append("the claim's ok holds no lease_expires_at")
    for path in files:
        doc = _example(path)
        if doc is None:
            continue
        for _, _, node in _nodes([(path, doc)]):
            for key in node:
                if BLOCK.match(str(key).lower()):
                    failures.append(f"{_rel(path)} holds {key}, a Brain, Lab or quota block")


def _released(claim: Any) -> bool:
    """Whether a claim's record carries a `released_at` value."""
    return isinstance(claim, dict) and claim.get("released_at") is not None
