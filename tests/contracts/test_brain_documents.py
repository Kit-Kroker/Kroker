"""The data plane's Brain (T064): the documents, the problem schemas, the entities, the examples,
the eight scenarios, the marks' shapes and the examples' own words - the rows H07 to H13 of
`.workspace/tmp/2026-12-09-p7-T064-contract.md`, Part D.

The reader is taken by name from `tests/contracts/test_brain.py`, which holds the Brain's walk.
A row that reads a document the tree does not hold fails by an assertion naming it, never by an
exception: a `$ref` that names no file is caught where the row reads it and reported as a failure.
"""

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from tests.contracts.test_brain import (
    CORE,
    EXAMPLES,
    OPERATIONS,
    PATH_FILE,
    SCHEMAS,
    _code_values,
    _header,
    _locate,
    _nodes,
    _oid,
    _params,
    _rel,
    _responses,
    _schema,
    brain_operations,
    deref,
    free_text,
    inventory_rows,
    load,
    response,
)

# D8's table, by operationId: the response sets the ten document, verbatim.
STATUSES: dict[str, set[str]] = {
    "brain_listDocuments": {"200", "401", "404"},
    "brain_getDocument": {"200", "401", "404"},
    "brain_updateDocument": {"200", "401", "403", "404", "412", "422"},
    "brain_listVersions": {"200", "401", "404", "422"},
    "brain_revertVersion": {"201", "401", "403", "404", "409"},
    "brain_revertSession": {"200", "401", "403", "404", "409"},
    "brain_requestRevert": {"202", "401", "403", "404", "409"},
    "brain_listRecentEdits": {"200", "401", "404", "422"},
    "brain_listQuarantine": {"200", "401", "404", "422"},
    "brain_decideQuarantine": {"200", "401", "403", "404", "409", "422"},
}
# D6: the one code each problem status admits; the 409 is the four posts' idempotency code (F-T64-h
# and F-T64-k, the one code of the flagged defaults).
CODES: dict[str, set[str]] = {
    "401": {"unauthenticated"},
    "403": {"not_a_person"},
    "404": {"not_found"},
    "409": {"idempotency_mismatch"},
    "412": {"stale_if_match"},
    "422": {"validation_failed"},
}
# D8: the entities of the brain directory, each by its file's name (the entity's own schema).
ENTITIES: tuple[str, ...] = (
    "Document",
    "DocumentList",
    "DocumentSummary",
    "DocumentWrite",
    "EditList",
    "QuarantineItem",
    "QuarantineList",
    "RevertResult",
    "SpaceRef",
    "Version",
    "VersionList",
    "VersionRef",
)
# D8: each entity's members, the names the contract gives them, verbatim (the ones H09 names).
MEMBERS: dict[str, tuple[str, ...]] = {
    "Version": ("author", "note", "diff", "flags", "reverted_by", "created_at", "number"),
    "QuarantineItem": ("version", "passage", "reason", "decided_by", "decision"),
    "DocumentList": ("items", "page"),
    "VersionList": ("items", "page"),
    "EditList": ("items", "page"),
    "QuarantineList": ("items", "page"),
}
# D8: the core's schemas the entities `$ref`, never retyped (F-T50-1), and the member
# that names each.
CORE_REFS: dict[str, tuple[str, str]] = {
    "Version": ("author", "Principal"),
    "VersionList": ("page", "PageInfo"),
    "EditList": ("page", "PageInfo"),
    "DocumentList": ("page", "PageInfo"),
    "QuarantineList": ("page", "PageInfo"),
}
CORE_NAMES = frozenset({"Principal", "ProjectRef", "PageInfo", "DecisionRef"})
# D7: the eight scenario files, each on ITS OWN operation's file, in the one domain (F-T64-a).
SCENARIO_FILES: dict[str, str] = {
    "AS-BRN-01": "brain_revertVersion.ok.yaml",
    "AS-BRN-02": "brain_revertSession.ok.yaml",
    "AS-BRN-03": "brain_requestRevert.ok.yaml",
    "AS-BRN-04": "brain_listQuarantine.ok.yaml",
    "AS-BRN-05": "brain_listVersions.ok.yaml",
    "AS-BRN-06": "brain_listDocuments.ok.yaml",
    "AS-BRN-07": "brain_updateDocument.ok.yaml",
    "AS-SWM-04": "brain_listRecentEdits.ok.yaml",
}
# D4: the posts - each an Idempotency-Key request header and a 409 documented.
POSTS = frozenset({"brain_revertVersion", "brain_revertSession", "brain_requestRevert"})
DECIDE = "brain_decideQuarantine"
UPDATE = "brain_updateDocument"
DOCUMENT = "brain_getDocument"
REQUEST = "brain_requestRevert"
STATUS_TOKEN = re.compile(r"(\d{3})(?:\.|$|-)")
BLOCK = re.compile(r"^(lab|quota|quotas|secret|secrets|codec)($|[_-])", re.IGNORECASE)


def _entity_path(name: str) -> Path:
    """The file an entity lives in: the brain directory's `<Name>.yaml`."""
    return SCHEMAS / f"{name}.yaml"


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem; any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _raw_ref(node: Any) -> str | None:
    """The `$ref` a schema node holds as written, or None when it holds none."""
    ref = node.get("$ref") if isinstance(node, dict) else None
    return ref if isinstance(ref, str) else None


def _points_to(node: Any, base: Path, target: Path, pointer: str) -> bool:
    """Whether a schema is a `$ref` that names `pointer` in `target`, directly or as a member of
    an allOf, oneOf or anyOf."""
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
    """Every file under the brain examples directory, in order; none when it is absent."""
    if not EXAMPLES.is_dir():
        return []
    return sorted(path for path in EXAMPLES.rglob("*") if path.is_file())


def _value(oid: str, case: str) -> Any:
    """The `value` of the example file `<oid>.<case>.yaml` of the brain directory, or None."""
    example = _example(EXAMPLES / f"{oid}.{case}.yaml")
    return example.get("value") if example is not None else None


def _text(value: Any) -> str:
    """A value as the text of its JSON, for the words a row looks for."""
    return json.dumps(value, default=str, sort_keys=True)


def _unwrap_response(op: dict[str, Any], status: str, base: Path) -> dict[str, Any]:
    """The schema a problem response's body holds, its `$ref` followed (deref, from the path file
    `base`); {} when it has none."""
    schema = deref(_schema(response(op, status, base)), base)
    return schema if isinstance(schema, dict) else {}


def _premise(failures: list[str], operations: list[Any]) -> None:
    """The premise of a row that walks the ten operations: a list walked empty is a failure."""
    if not operations:
        failures.append(f"premise: the Brain's path file holds no operation, expected {OPERATIONS}")


# H07 — D8: the response sets EQUAL D8's table, read by operationId: each of the ten documents its
# own set; no 429 on any of the ten. Premise: the ten operations.
def test_h07_the_response_sets_are_the_d8_table() -> None:
    failures: list[str] = []
    operations = brain_operations()
    _premise(failures, operations)
    for method, path, op, _ in operations:
        oid = _oid(op)
        declared = set(_responses(op))
        wanted = STATUSES.get(oid)
        if wanted is None:
            failures.append(f"{method} {path} is {oid!r}, which is none of the ten")
            continue
        if declared != wanted:
            failures.append(f"{oid} documents {sorted(declared)}, the table says {sorted(wanted)}")
        if "429" in declared:
            failures.append(f"{oid} documents a 429, and no row of the ten does")
    assert failures == []


# H08 — D1 (b), D6: the brain domain's own problem schemas are MINTED in the brain directory; each
# problem response of the ten `$ref`s a schema of THAT directory, and the codes it admits are the
# codes CODES gives its status, each REGISTERED in core's ProblemCode (the registry gains nothing);
# no CsrfRejected is minted (no session cookie in the data plane); no row documents a 429. Premise:
# the ten operations.
def test_h08_the_domain_mints_its_problem_schemas_and_they_register() -> None:
    failures: list[str] = []
    operations = brain_operations()
    _premise(failures, operations)
    registry = _registry()
    if not registry:
        failures.append("core.yaml's ProblemCode holds no enum")
    if not SCHEMAS.is_dir():
        failures.append(f"{_rel(SCHEMAS)} is absent: the brain problem schemas stand on no file")
    admitted: set[str] = set()
    try:
        for method, path, op, base in operations:
            oid = _oid(op)
            for status in sorted(_responses(op)):
                if not status.startswith("4"):
                    continue
                ref = _raw_ref(_schema(response(op, status, base)))
                if ref is None:
                    failures.append(f"{oid} {status} documents no problem schema by $ref")
                    continue
                target = (base.parent / ref.partition("#")[0]).resolve()
                if target.parent != SCHEMAS.resolve():
                    failures.append(f"{oid} {status} $refs {ref}, not a schema of the brain")
                    continue
                if not target.is_file():
                    failures.append(f"{oid} {status} $refs {ref}, and the tree holds no such file")
                    continue
                codes = _code_values(_unwrap(load(target), target))
                if codes != CODES.get(status, set()):
                    failures.append(
                        f"{oid} {status} admits {sorted(codes)}, "
                        f"expected {sorted(CODES.get(status, set()))}"
                    )
                for item in sorted(codes - registry):
                    failures.append(f"{oid} {status} admits {item}, not in ProblemCode")
            if "429" in _responses(op):
                failures.append(f"{method} {path} documents a 429")
        for file in sorted(SCHEMAS.glob("*.yaml")) if SCHEMAS.is_dir() else []:
            admitted |= _code_values(_unwrap(load(file), file))
            if "csrf_rejected" in _code_values(load(file)) or file.stem == "CsrfRejected":
                failures.append(f"{_rel(file)} mints csrf_rejected: no data-plane session")
    except ValueError as exc:
        failures.append(f"a $ref of the brain's documents names no file: {exc}")
    for status, codes in sorted(CODES.items()):
        if not codes <= admitted:
            failures.append(f"the brain directory admits none of {sorted(codes)}, the {status}")
    assert failures == []


# H09 — D8, F-T50-1: the entities mirror the DDL and the FRs' words. `Version` holds `author`,
# `note`, `diff`, `flags`, `reverted_by`, `created_at` and the COMPUTED `number`; `QuarantineItem`
# holds `version`, `passage`, `reason`, `decided_by`, `decision` (the DDL's own columns, save the
# first: `version` is the API's member, the DDL's `version_id` its storage);
# `DocumentList`, `VersionList`, `EditList` and `QuarantineList` hold `items` and `page`, the page
# the core's `PageInfo` by `$ref`; `Version`'s author is the core's `Principal` by `$ref`; the
# request's 2xx is the core's `DecisionRef` by `$ref`; the update's body holds no property but
# `note` and `text`; no entity is a retyped core schema; every free-text string declares its
# content class. Premise: the entity files.
def test_h09_the_entities_carry_their_members_and_their_refs() -> None:
    failures: list[str] = []
    if not SCHEMAS.is_dir():
        failures.append(f"{_rel(SCHEMAS)} is absent: the entities stand on no file")
    for name in ENTITIES:
        if not _entity_path(name).is_file():
            failures.append(f"{_rel(_entity_path(name))} is absent: the entity {name} is unwritten")
    for name in sorted(CORE_NAMES):
        if (SCHEMAS / f"{name}.yaml").is_file():
            failures.append(f"brain/{name}.yaml retypes the core's {name}, which is $ref'd")
    try:
        _entities(failures)
    except ValueError as exc:
        failures.append(f"a $ref of the brain's documents names no file: {exc}")
    assert failures == []


def _entities(failures: list[str]) -> None:
    """The H09 walk: the members of each entity, its core `$ref`s, the request's `DecisionRef`, the
    update's body, and the free text of the brain directory."""
    for name, members in MEMBERS.items():
        path = _entity_path(name)
        if not path.is_file():
            continue
        body = _unwrap(load(path), path)
        raw = body.get("properties")
        props: dict[str, Any] = raw if isinstance(raw, dict) else {}
        for member in members:
            if member not in props:
                failures.append(f"{name} lacks {member}")
        if name == "Version":
            number = props.get("number")
            if not isinstance(number, dict) or number.get("type") != "integer":
                failures.append("Version's number is not an integer")
    for name, (member, target) in CORE_REFS.items():
        path = _entity_path(name)
        if not path.is_file():
            continue
        body = _unwrap(load(path), path)
        raw = body.get("properties")
        node = raw.get(member) if isinstance(raw, dict) else None
        target_file = CORE.resolve()
        if node is None or not _points_to(node, path, target_file, f"/{target}"):
            failures.append(f"{name}.{member} is not a $ref of the core's {target} by $ref")
    update = _operation_named(UPDATE)
    if update is not None:
        body_node = update.get("requestBody")
        schema = _body_schema(body_node, PATH_FILE)
        raw_props = schema.get("properties")
        update_props: dict[str, Any] = raw_props if isinstance(raw_props, dict) else {}
        if set(update_props) != {"note", "text"}:
            failures.append(f"the update's body holds {sorted(update_props)}, not note and text")
    request = _operation_named(REQUEST)
    if request is not None:
        raw = _schema(response(request, "202", PATH_FILE))
        if not _points_to(raw, PATH_FILE, CORE.resolve(), "/DecisionRef"):
            failures.append("the request's 202 is not the core's DecisionRef by $ref")
    for file in sorted(SCHEMAS.glob("*.yaml")) if SCHEMAS.is_dir() else []:
        for _, pointer, node in _nodes([(file, load(file))]):
            if free_text(node) and "x-kroker-content-class" not in node:
                failures.append(f"{_rel(file)} {pointer} is free text with no content class")


def _operation_named(oid: str) -> dict[str, Any] | None:
    """The operation of the brain's path file with this operationId, or None."""
    for _, _, op, _ in brain_operations():
        if _oid(op) == oid:
            return op
    return None


def _body_schema(body: Any, base: Path) -> dict[str, Any]:
    """The schema of a request body, its `$ref` followed; {} when it has none."""
    content = body.get("content") if isinstance(body, dict) else None
    media = content.get("application/json") if isinstance(content, dict) else None
    schema = deref(media.get("schema") if isinstance(media, dict) else None, base)
    return schema if isinstance(schema, dict) else {}


# H10 — D7, D6: the examples are referenced, named and one per code. Every file under the brain
# directory is referenced by exactly one operation response (no orphan), and each reference lies
# in the brain directory; each case is named, and a 4xx case ends in its status token; each 2xx's
# one case is `ok`; each 4xx holds one example per code its problem schema admits (the schema
# followed by its `$ref`, from the path file) and no other. Premise: the example files.
def test_h10_the_examples_are_referenced_named_and_one_per_code() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the brain examples directory holds no file")
    try:
        _examples(failures, files)
    except ValueError as exc:
        failures.append(f"a $ref of the brain's examples names no file: {exc}")
    assert failures == []


def _examples(failures: list[str], files: list[Path]) -> None:
    """The H10 walk: every example referenced once, named, in the directory, and one per code."""
    referenced: Counter[Path] = Counter()
    operations = brain_operations()
    _premise(failures, operations)
    for _, _, op, base in operations:
        oid = _oid(op)
        for status in _responses(op):
            entries = _examples_of(op, status, base)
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
                if not target.is_relative_to(EXAMPLES.resolve()):
                    failures.append(f"{oid} {status} names {ref}, outside the brain directory")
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
                    code = value.get("code") if isinstance(value, dict) else None
                    seen[str(code)] += 1
            if status.startswith("4") and (
                set(seen) != codes or any(count != 1 for count in seen.values())
            ):
                failures.append(
                    f"{oid} {status} holds codes {sorted(seen)} once each, "
                    f"the response admits {sorted(codes)}"
                )
    for file in files:
        if referenced[file.resolve()] != 1:
            failures.append(
                f"{_rel(file)} is referenced {referenced[file.resolve()]} times, expected once"
            )


# H11 — D7, F-T64-a (RULED): each of the EIGHT scenarios the line names stands on exactly one file
# of this task's, each on ITS OWN operation's file: AS-BRN-01 on brain_revertVersion.ok.yaml,
# AS-BRN-02 on brain_revertSession.ok.yaml, AS-BRN-03 on brain_requestRevert.ok.yaml, AS-BRN-04 on
# brain_listQuarantine.ok.yaml, AS-BRN-05 on brain_listVersions.ok.yaml, AS-BRN-06 on
# brain_listDocuments.ok.yaml, AS-BRN-07 on brain_updateDocument.ok.yaml, AS-SWM-04 on
# brain_listRecentEdits.ok.yaml; no other id on any file of this task's; no id on two.
# Premise: the example files.
def test_h11_each_of_the_eight_scenarios_stands_on_its_one_file() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the brain examples directory holds no file")
    carried: Counter[str] = Counter()
    for path in files:
        doc = _example(path)
        marker = doc.get("x-kroker-scenario") if doc is not None else None
        if marker is not None:
            carried[str(marker)] += 1
    for scenario, name in SCENARIO_FILES.items():
        example = _example(EXAMPLES / name)
        if example is None:
            failures.append(f"{name} is absent: the scenario {scenario} stands on no file")
        elif example.get("x-kroker-scenario") != scenario:
            failures.append(f"{name} does not carry the scenario {scenario}")
        if carried[scenario] != 1:
            failures.append(f"{scenario} stands on {carried[scenario]} files, expected one")
    for scenario in sorted(set(carried) - set(SCENARIO_FILES)):
        failures.append(f"{scenario} stands on a file of this task's, not one of the eight")
    assert failures == []


# H12 — D4, D2: the marks' own shapes. An `Idempotency-Key` request header and a documented 409 on
# each of the four posts; `x-kroker-editable` with an `If-Match` request header and a documented
# 412 on the update alone; the document's GET and the update's 2xx name the `ETag` header; the
# query names the inventory spells are REQUIRED; a 404 on all ten. Premise: the ten operations.
def test_h12_the_marks_have_their_own_shapes_and_the_404_is_on_all_ten() -> None:
    failures: list[str] = []
    operations = brain_operations()
    _premise(failures, operations)
    rows = {row["operation_id"]: row for row in inventory_rows()}
    for _, _, op, base in operations:
        oid = _oid(op)
        if oid in POSTS or oid == DECIDE:
            if _header(op, "Idempotency-Key", base) is None:
                failures.append(f"{oid} takes no Idempotency-Key header")
            if "409" not in _responses(op):
                failures.append(f"{oid} documents no 409")
        if oid == UPDATE:
            if op.get("x-kroker-editable") is not True:
                failures.append(f"{oid} is not x-kroker-editable")
            if _header(op, "If-Match", base) is None:
                failures.append(f"{oid} takes no If-Match header")
            if "412" not in _responses(op):
                failures.append(f"{oid} documents no 412")
        elif "x-kroker-editable" in op:
            failures.append(f"{oid} carries x-kroker-editable, and the update alone does")
        if oid in (UPDATE, DOCUMENT):
            status = "200"
            headers = response(op, status, base)
            headers = headers.get("headers", {}) if isinstance(headers, dict) else {}
            if "ETag" not in headers:
                failures.append(f"{oid} names no ETag header on its 200")
        row = rows.get(oid)
        if row is not None:
            for name in row["query"]:
                named = [p for p in _params(op, base) if p.get("name") == name]
                if not named or any(p.get("required") is not True for p in named):
                    failures.append(f"{oid}: query {name} is not REQUIRED")
        if "404" not in _responses(op):
            failures.append(f"{oid} documents no 404")
    assert failures == []


# H13 — D7, D8: the contract's own words in the examples. The documents list's `ok` shows a space
# at 81% of its cap (AS-BRN-06's Then); the versions list's `ok` shows v7 marked reverted under a
# protected Lab rules space (AS-BRN-05 - the ruled scenario id); the recent edits' `ok` shows
# builder-2's edit of how-to/run-perf-tests.md v7, flagged (AS-SWM-04's Given); the version
# revert's `ok` is the new version v9 (AS-BRN-01's Then); the request's `ok` holds a DecisionRef
# of kind brain.revert_protected (AS-BRN-03's Then); NO example holds a Lab, quota, secret or codec
# block. Premise: the example files.
def test_h13_the_examples_hold_the_contracts_own_words() -> None:
    failures: list[str] = []
    files = _example_files()
    if not files:
        failures.append("premise: the brain examples directory holds no file")
    _words(failures, files)
    assert failures == []


def _words(failures: list[str], files: list[Path]) -> None:
    """The H13 walk: the words of each named example, and no Lab, quota, secret or codec key."""
    documents = _text(_value("brain_listDocuments", "ok"))
    if "81" not in documents:
        failures.append("the documents list's ok shows no space at 81% of its cap")
    versions = _text(_value("brain_listVersions", "ok"))
    if "Lab rules" not in versions or '"reverted_by": null' in versions:
        failures.append("the versions list's ok shows no protected Lab rules history")
    edits = _text(_value("brain_listRecentEdits", "ok"))
    if "builder-2" not in edits or "run-perf-tests.md" not in edits:
        failures.append("the recent edits' ok shows no builder-2 edit of run-perf-tests.md")
    revert = _value("brain_revertVersion", "ok")
    if not isinstance(revert, dict) or revert.get("number") != 9:
        failures.append("the version revert's ok is not the new version v9")
    request = _value("brain_requestRevert", "ok")
    if not isinstance(request, dict) or request.get("kind") != "brain.revert_protected":
        failures.append("the request's ok holds no DecisionRef of kind brain.revert_protected")
    for path in files:
        doc = _example(path)
        if doc is None:
            continue
        for _, _, node in _nodes([(path, doc)]):
            for key in node:
                if BLOCK.match(str(key)):
                    failures.append(f"{_rel(path)} holds {key}, a Lab, quota, secret or codec")
