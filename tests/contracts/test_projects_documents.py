"""The projects documents, the happy rows: what the project, the member, the invite, the deciders
and the examples hold (T046).

Complements `test_projects.py`, which holds the reader and the operations' rows H01 to H09. This
file holds H10 to H16 of the same contract (Part D, on D6 to D10): the documents under
`api/control-plane/components/schemas/projects/`, the path file's responses, and the examples under
`api/examples/control-plane/projects/`. It takes the reader from `test_projects.py`: its constants
as attributes (`reader.PATHS`), and its functions by name. The refusals are qa-chaos's, in
`test_projects_chaos.py`.
"""

import re
from collections import Counter
from pathlib import Path
from typing import Any

import jsonschema

from tests.contracts import test_projects as reader
from tests.contracts.test_projects import (
    _at,
    _documents,
    _example_files,
    _index,
    _inline,
    _locate,
    _media,
    _nodes,
    _props,
    _reached,
    _rel,
    _responses,
    _thirteen,
    _walk,
    deref,
    free_text,
    inventory_rows,
    load,
    response,
)


def _schema_file(name: str) -> Path:
    """The file of the projects schema `name`, asserted to exist: one schema per file (D1)."""
    path = _at(reader.ROOT, reader.PROJECTS / f"{name}.yaml")
    assert path.is_file(), f"premise: {_rel(path)} is absent"
    return path


def _unwrap(document: dict[str, Any], path: Path) -> dict[str, Any]:
    """The schema a schema file holds: the value under its only key, when that key is the file's
    own stem (D1 - `Project.yaml` holds `Project:` alone); any other document, as it is."""
    if len(document) == 1:
        name, value = next(iter(document.items()))
        if name == path.stem and isinstance(value, dict):
            return value
    return document


def _schemas(root: Path) -> list[tuple[Path, Any]]:
    """The reader's documents, each schema file unwrapped: a walk starts at the schema and its
    pointers are the schema's; the path file stays as it is."""
    return [(file, _unwrap(document, file)) for file, document in _documents(root)]


def _prop(props: dict[str, Any], name: str) -> dict[str, Any]:
    """The property `name` of a flattened schema, as a mapping; `{}` when it is not there."""
    value = props.get(name)
    return value if isinstance(value, dict) else {}


def _nullable(schema: dict[str, Any]) -> bool:
    """Whether a schema admits null: `nullable: true`, or null among its types."""
    kind = schema.get("type")
    return schema.get("nullable") is True or (isinstance(kind, list) and "null" in kind)


def _oracle_roles() -> set[str]:
    """The role names of the oracle: the cells of project.read, one per role."""
    document = load(_at(reader.ROOT, reader.PERMISSIONS))
    cells = document.get("permissions", {}).get("project.read", {}).get("roles", {})
    return set(cells)


def _decision_kinds() -> list[str]:
    """The kinds of core.yaml's DecisionKind: its enum, read as the catalogue names them."""
    core = load(_at(reader.ROOT, reader.CORE))
    kind = core.get("DecisionKind")
    values = kind.get("enum", []) if isinstance(kind, dict) else []
    return [str(value) for value in values]


def _refers_to_kind(node: dict[str, Any], base: Path) -> bool:
    """Whether a mapping is a `$ref` that names core.yaml's DecisionKind."""
    ref = node.get("$ref")
    if not isinstance(ref, str):
        return False
    _, file, pointer = _locate(ref, base)
    return file == _at(reader.ROOT, reader.CORE).resolve() and pointer == "/DecisionKind"


# H10 — D8: the project: id ^prj_; name, goal and description class B; colour class C; settings
# with its four fields, the three defaults (30, 10, 14) and the gate deadline's minimum (7).
def test_h10_the_project_carries_its_three_b_fields_and_its_settings() -> None:
    path = _schema_file("Project")
    props = _props(_unwrap(load(path), path), path)
    failures: list[str] = []
    if _prop(props, "id").get("pattern") != "^prj_":
        failures.append("Project's id has no pattern ^prj_")
    for name in ("name", "goal", "description"):
        if _prop(props, name).get(reader.MARKER) != "B":
            failures.append(f"Project.{name} is not class B")
    if _prop(props, "colour").get(reader.MARKER) != "C":
        failures.append("Project.colour is not class C")
    settings = _props(_prop(props, "settings"), path)
    if not settings:
        failures.append("Project holds no settings with properties")
    for name, key, value in (
        ("escalation_timeout_minutes", "default", 30),
        ("budget_increment_usd", "default", 10),
        ("swarm_idle_limit_days", "default", 14),
        ("gate_deadline_days", "minimum", 7),
    ):
        if name not in settings:
            failures.append(f"settings holds no {name}")
        elif _prop(settings, name).get(key) != value:
            failures.append(
                f"settings.{name} has {key} {_prop(settings, name).get(key)!r}, expected {value}"
            )
    assert failures == []


# H11 — D9: the member and the invite: ids ^mbr_ and ^inv_; the role an open enum whose values are
# the oracle's roles; the invite's email and expires_at formats; accepted_at nullable; Person with
# title and projects.
def test_h11_the_member_and_the_invite_carry_their_ids_roles_and_person() -> None:
    roles = _oracle_roles()
    failures: list[str] = []
    member_path = _schema_file("Member")
    member = _props(_unwrap(load(member_path), member_path), member_path)
    if _prop(member, "id").get("pattern") != "^mbr_":
        failures.append("Member's id has no pattern ^mbr_")
    _open_roles(member, "Member", roles, failures)
    invite_path = _schema_file("Invite")
    invite = _props(_unwrap(load(invite_path), invite_path), invite_path)
    if _prop(invite, "id").get("pattern") != "^inv_":
        failures.append("Invite's id has no pattern ^inv_")
    _open_roles(invite, "Invite", roles, failures)
    if _prop(invite, "email").get("format") != "email":
        failures.append("Invite's email is not format email")
    if _prop(invite, "expires_at").get("format") != "date-time":
        failures.append("Invite's expires_at is not a date-time")
    if not _nullable(_prop(invite, "accepted_at")):
        failures.append("Invite's accepted_at is not nullable")
    person_path = _schema_file("Person")
    person = _props(_unwrap(load(person_path), person_path), person_path)
    for name in ("title", "projects"):
        if name not in person:
            failures.append(f"Person holds no {name}")
    assert failures == []


def _open_roles(props: dict[str, Any], name: str, roles: set[str], failures: list[str]) -> None:
    """The role of a flattened schema is an open enum of exactly the oracle's roles."""
    role = _prop(props, "role")
    if role.get("x-open-enum") is not True:
        failures.append(f"{name}.role is not an open enum (x-open-enum true)")
    enum = role.get("enum")
    values = {str(item) for item in enum} if isinstance(enum, list) else set()
    if values != roles:
        failures.append(f"{name}.role's enum is {sorted(values)}, the oracle's are {sorted(roles)}")


# H12 — D10: the deciders: decision_kind is a $ref to core.yaml's DecisionKind; every kind of that
# catalogue is mapped once in each deciders example that holds mappings; the PUT documents a 422.
def test_h12_the_deciders_map_every_kind_once_by_ref_and_refuse_a_viewer_with_422() -> None:
    found = _thirteen(reader.ROOT)
    kinds = _decision_kinds()
    path = _schema_file("Deciders")
    failures: list[str] = []
    if not kinds:
        failures.append("core.yaml's DecisionKind names no kind")
    refs = [
        pointer
        for _, pointer, node in _walk(load(path), path.resolve(), "")
        if pointer.endswith("/properties/decision_kind") and _refers_to_kind(node, path)
    ]
    if not refs:
        failures.append("decision_kind in Deciders is not a $ref to core.yaml's DecisionKind")
    shown = 0
    for file in _example_files(reader.ROOT):
        if not file.name.startswith(("projects_getDeciders.", "projects_updateDeciders.")):
            continue
        value = load(file).get("value")
        if not isinstance(value, dict) or not isinstance(value.get("mappings"), list):
            continue
        shown += 1
        counts = Counter(
            entry.get("decision_kind") for entry in value["mappings"] if isinstance(entry, dict)
        )
        missing = [kind for kind in kinds if counts[kind] == 0]
        twice = sorted(str(kind) for kind, count in counts.items() if count > 1)
        extra = sorted(str(kind) for kind in counts if kind not in kinds)
        if missing or twice or extra:
            failures.append(
                f"{file.name} maps the kinds unevenly: missing {missing}, "
                f"more than once {twice}, not in the catalogue {extra}"
            )
    if shown == 0:
        failures.append("no deciders example holds mappings")
    puts = [row for row in inventory_rows(reader.ROOT) if row["method"] == "PUT"]
    assert len(puts) == 1, f"premise: {len(puts)} rows are PUT, expected 1"
    op = _index(found).get(("PUT", puts[0]["path"]))
    if op is None or response(op, "422", reader.ROOT) is None:
        failures.append("the PUT on the deciders documents no 422")
    assert failures == []


# H13 — D7: every response with content holds a non-empty examples map of $refs into EXAMPLES that
# dereference to a value; every file under EXAMPLES names a real operation and a declared response,
# and its value validates against that response's dereferenced schema (jsonschema, Draft 2020-12).
def test_h13_the_examples_are_referenced_named_and_valid() -> None:
    found = _thirteen(reader.ROOT)
    examples_dir = _at(reader.ROOT, reader.EXAMPLES)
    failures: list[str] = []
    if not examples_dir.is_dir():
        failures.append(f"premise: {_rel(examples_dir)} is absent")
    files = _example_files(reader.ROOT)
    if not files:
        failures.append(f"premise: {_rel(examples_dir)} holds no file")
    resolved_dir = examples_dir.resolve()
    for method, path, op in found:
        label = f"{method} {path}"
        for status in _responses(op):
            body = response(op, status, reader.ROOT)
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
                    target = (reader.PATHS.parent / entry["$ref"].partition("#")[0]).resolve()
                    if not target.is_file() or not target.is_relative_to(resolved_dir):
                        failures.append(f"{label} {status} {case}: no example file under EXAMPLES")
                        continue
                    if "value" not in deref(entry, reader.PATHS):
                        failures.append(f"{label} {status} {case}: the example holds no value")
    by_id = {op.get("operationId"): op for _, _, op in found}
    for file in files:
        name = file.name
        op_id, _, rest = name.partition(".")
        case = rest[: -len(".yaml")] if rest.endswith(".yaml") else rest
        if op_id not in by_id:
            failures.append(f"{name} names no operation of the path file")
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
        chosen = _media(response(op, status, reader.ROOT))
        if chosen is None:
            if value_file["value"] is not None:
                failures.append(f"{name}: the response has no content, the value is not null")
            continue
        media_body = chosen[1] if isinstance(chosen[1], dict) else {}
        schema = _inline(media_body.get("schema"), reader.PATHS)
        if schema is None:
            failures.append(f"{name}: the response's media holds no schema")
            continue
        for error in jsonschema.Draft202012Validator(schema).iter_errors(value_file["value"]):
            failures.append(f"{name}: the value fails {status}'s schema: {error.message}")
    assert failures == []


# H14 — D7: the x-kroker-scenario values over the examples are the six of Part A, each at least
# once, and no other.
def test_h14_the_examples_name_the_six_scenarios() -> None:
    examples_dir = _at(reader.ROOT, reader.EXAMPLES)
    failures: list[str] = []
    if not examples_dir.is_dir():
        failures.append(f"premise: {_rel(examples_dir)} is absent")
    files = _example_files(reader.ROOT)
    if not files:
        failures.append(f"premise: {_rel(examples_dir)} holds no file")
    found: set[str] = set()
    for file in files:
        scenario = load(file).get("x-kroker-scenario")
        if isinstance(scenario, str):
            found.add(scenario)
    if not found:
        failures.append("the examples name no scenario")
    for missing in sorted(reader.SCENARIOS - found):
        failures.append(f"no example names the scenario {missing}")
    for extra in sorted(found - reader.SCENARIOS):
        failures.append(f"an example names {extra}, which is none of the six")
    assert failures == []


# H15 — D6: every free-text string under the projects schemas and in the path file declares B, C
# or D; the fields marked B are, by name, Project's name, goal and description, and Project marks
# each of the three B.
def test_h15_the_free_text_is_classed_and_the_b_fields_are_the_projects_three() -> None:
    nodes = list(_nodes(_schemas(reader.ROOT)))
    failures: list[str] = []
    if not _at(reader.ROOT, reader.PROJECTS).is_dir():
        failures.append(f"premise: {_rel(_at(reader.ROOT, reader.PROJECTS))} is absent")
    free = [(file, pointer, node) for file, pointer, node in nodes if free_text(node)]
    if not free:
        failures.append("the walk found no free-text string under the projects schemas or the path")
    for file, pointer, node in free:
        if node.get(reader.MARKER) not in ("B", "C", "D"):
            failures.append(
                f"{_rel(file)}#{pointer} is free text, and declares {reader.MARKER} "
                f"{node.get(reader.MARKER)!r}"
            )
    marked = [(file, pointer) for file, pointer, node in nodes if node.get(reader.MARKER) == "B"]
    names = {pointer.rsplit("/", 1)[-1] for _, pointer in marked}
    expected = {"name", "goal", "description"}
    if names != expected:
        failures.append(f"the fields marked B are {sorted(names)}, expected {sorted(expected)}")
    project = _at(reader.ROOT, reader.PROJECTS / "Project.yaml").resolve()
    for name in sorted(expected):
        if (project, f"/properties/{name}") not in marked:
            failures.append(f"Project.{name} is not marked B")
    assert failures == []


# H16 — D8, D9, D10: the projects reference the shared Principal, ProjectRef and DecisionKind by
# $ref, and no schema of projects restates their fields (Project's own fields are its own, D8).
def test_h16_the_projects_reference_the_shared_principal_project_ref_and_decision_kind() -> None:
    documents = _schemas(reader.ROOT)
    reached: set[tuple[Path, str]] = set()
    for file, document in documents:
        _reached(document, file, reached)
    core_file = _at(reader.ROOT, reader.CORE).resolve()
    failures: list[str] = []
    for name in ("Principal", "ProjectRef", "DecisionKind"):
        if (core_file, f"/{name}") not in reached:
            failures.append(f"the projects do not reach core.yaml#/{name} by $ref")
    core = load(_at(reader.ROOT, reader.CORE))
    shared = {
        name: set(core.get(name, {}).get("properties", {})) for name in ("Principal", "ProjectRef")
    }
    project = _at(reader.ROOT, reader.PROJECTS / "Project.yaml").resolve()
    for file, pointer, node in _nodes(documents):
        props = node.get("properties")
        if not isinstance(props, dict) or (file == project and pointer == ""):
            continue
        for name, fields in shared.items():
            if fields and fields <= set(props):
                failures.append(f"{_rel(file)}#{pointer} restates the fields of {name}")
    assert failures == []
