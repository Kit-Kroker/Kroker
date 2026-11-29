"""The identity documents, the happy rows: what the PAT, the mint, `/me` and examples hold (T045).

Complements `test_identity.py`, which holds the reader and the operations' rows H01 to H09. This
file holds H10 to H16 of the same contract (Part D, on D6 to D11): the documents under
`api/control-plane/components/schemas/identity/`, the path file's responses, and the examples under
`api/examples/control-plane/identity/`. It takes the reader from `test_identity.py`: its constants
as attributes (`reader.PATHS`), and its functions by name. The refusals are qa-chaos's, in
`test_identity_chaos.py`.
"""

import re
from pathlib import Path

import jsonschema

from tests.contracts import test_identity as reader
from tests.contracts.test_identity import (
    _body_schemas,
    _documents,
    _example_files,
    _has_property,
    _index,
    _inline,
    _items,
    _me_description,
    _media,
    _merged,
    _nodes,
    _props,
    _reached,
    _rel,
    _request_schema,
    _responses,
    _schema,
    _ten,
    deref,
    free_text,
    inventory_rows,
    load,
    response,
)


# H10 — D8: the PAT: secret on the create's 201 and nowhere else; minItems, default, and the
# required expiry; a 422 on the create.
def test_h10_the_pat_carries_its_scope_expiry_and_its_secret_once() -> None:
    found = _ten()
    creates = [row for row in inventory_rows() if row["method"] == "POST" and "P" in row["marks"]]
    assert len(creates) == 1, f"premise: {len(creates)} POST rows carry the mark P, expected 1"
    create = creates[0]
    label = f"{create['method']} {create['path']}"
    op = _index(found)[(create["method"], create["path"])]
    failures: list[str] = []
    request = _merged(_request_schema(op))
    scope_in = request.get("properties", {}).get("project_scope", {})
    if not request.get("properties"):
        failures.append(f"{label}: the request body names no properties")
    if scope_in.get("minItems") != 1:
        failures.append(
            f"{label}: project_scope in the request has minItems {scope_in.get('minItems')!r}"
        )
    if "expires_at" not in request.get("required", []):
        failures.append(f"{label}: the request does not require expires_at")
    if request.get("properties", {}).get("decision_scope", {}).get("default") is not False:
        failures.append(f"{label}: decision_scope in the request has no default false")
    created = response(op, "201")
    if created is None:
        failures.append(f"{label} documents no 201")
    else:
        body = _merged(_schema(created))
        props = body.get("properties", {})
        if "secret" not in props:
            failures.append(f"{label}: the 201 holds no secret")
        if props.get("id", {}).get("pattern") != "^pat_":
            failures.append(f"{label}: the 201's id has no pattern ^pat_")
        scope = props.get("project_scope", {})
        if scope.get("minItems") != 1 or (scope.get("items") or {}).get("pattern") != "^prj_":
            failures.append(f"{label}: the 201's project_scope is not minItems 1 of ^prj_ strings")
        if "expires_at" not in body.get("required", []):
            failures.append(f"{label}: the 201 does not require expires_at")
        if props.get("expires_at", {}).get("format") != "date-time":
            failures.append(f"{label}: the 201's expires_at is not a date-time")
    if response(op, "422") is None:
        failures.append(f"{label} documents no 422")
    holders = [
        (f"{method} {path}", where)
        for method, path, operation in found
        for where, schema in _body_schemas(operation)
        if _has_property(schema, "secret")
    ]
    if holders != [(label, "response 201")]:
        failures.append(f"secret is held by {holders}, expected only {label} response 201")
    declared = sum(
        1
        for _, _, node in _nodes(_documents())
        if isinstance(node.get("properties"), dict) and "secret" in node["properties"]
    )
    if declared != 1:
        failures.append(f"{declared} property declarations name secret, expected 1")
    assert failures == []


# H11 — D9: the mint: access_token, token_type, expires_in, expires_at, and the three claims by
# name (principal; projects with project_id and role; brain_space_grants with space_id and grants).
def test_h11_the_mint_answers_its_token_its_expiry_and_its_three_claims() -> None:
    found = _ten()
    mints = [row for row in inventory_rows() if row["permission"] == "project.read"]
    assert len(mints) == 1, f"premise: {len(mints)} rows name project.read, expected 1"
    mint = mints[0]
    label = f"{mint['method']} {mint['path']}"
    op = _index(found)[(mint["method"], mint["path"])]
    failures: list[str] = []
    answer = response(op, "200")
    if answer is None:
        failures.append(f"{label} documents no 200")
    props = _props(_schema(answer))
    for name in ("access_token", "token_type", "expires_in", "expires_at", "claims"):
        if name not in props:
            failures.append(f"{label}: the 200 holds no {name}")
    if props.get("expires_at", {}).get("format") != "date-time":
        failures.append(f"{label}: the 200's expires_at is not a date-time")
    claims = _props(props.get("claims"))
    for name in ("principal", "projects", "brain_space_grants"):
        if name not in claims:
            failures.append(f"{label}: the claims hold no {name}")
    if not {"project_id", "role"} <= set(_items(claims.get("projects"))):
        failures.append(f"{label}: a project claim holds no project_id and role")
    if not {"space_id", "grants"} <= set(_items(claims.get("brain_space_grants"))):
        failures.append(f"{label}: a brain space grant holds no space_id and grants")
    if response(op, "401") is None:
        failures.append(f"{label} documents no 401")
    assert failures == []


# H12 — D10, D11: the preferences and /me: theme an enum of dark and light, closed; pinned_threads
# an array of ^cht_ strings; PreferencesPatch's fields optional; GET /me's ETag header; its
# principal, projects (each with project, description and role) and preferences.
def test_h12_the_preferences_and_me_are_as_the_contract_states() -> None:
    found = _ten()
    rows = inventory_rows()
    me_rows = [row for row in rows if "FR-ID-005" in row["serves"]]
    pref_rows = [row for row in rows if "E" in row["marks"]]
    assert len(me_rows) == 1, f"premise: {len(me_rows)} rows serve FR-ID-005, expected 1"
    assert len(pref_rows) == 1, f"premise: {len(pref_rows)} rows carry the mark E, expected 1"
    index = _index(found)
    me = index[(me_rows[0]["method"], me_rows[0]["path"])]
    patch = index[(pref_rows[0]["method"], pref_rows[0]["path"])]
    failures: list[str] = []
    me_answer = response(me, "200")
    headers = me_answer.get("headers", {}) if isinstance(me_answer, dict) else {}
    if not any(str(name).lower() == "etag" for name in headers):
        failures.append("GET /me's 200 holds no ETag header")
    me_props = _props(_schema(me_answer))
    for name in ("principal", "projects", "preferences"):
        if name not in me_props:
            failures.append(f"GET /me's 200 holds no {name}")
    project_props = _items(me_props.get("projects"))
    for name in ("project", "description", "role"):
        if name not in project_props:
            failures.append(f"GET /me's projects hold no {name}")
    prefs = _props(_schema(response(patch, "200")))
    theme = prefs.get("theme", {})
    if not {"dark", "light"} <= set(theme.get("enum", [])):
        failures.append(f"theme is {theme.get('enum')!r}, expected dark and light")
    if theme.get("x-open-enum") is not False:
        failures.append(f"theme is x-open-enum {theme.get('x-open-enum')!r}, expected false")
    threads = prefs.get("pinned_threads", {})
    if threads.get("type") != "array" or (threads.get("items") or {}).get("pattern") != "^cht_":
        failures.append("pinned_threads is not an array of ^cht_ strings")
    sent = _merged(_request_schema(patch))
    for name in ("theme", "pinned_threads"):
        if name not in sent.get("properties", {}):
            failures.append(f"the PATCH body holds no {name}")
    if sent.get("required"):
        failures.append(f"the PATCH body requires {sent.get('required')!r}, each field is optional")
    assert failures == []


# H13 — D7: every response with content holds a non-empty examples map of $refs into EXAMPLES that
# dereference to a value; every file under EXAMPLES names a real operation and a declared response,
# and its value validates against that response's schema (jsonschema, Draft 2020-12).
def test_h13_the_examples_are_referenced_named_and_valid() -> None:
    found = _ten()
    assert reader.EXAMPLES.is_dir(), f"premise: {_rel(reader.EXAMPLES)} is absent"
    files = _example_files()
    assert files, f"premise: {_rel(reader.EXAMPLES)} holds no file"
    failures: list[str] = []
    for method, path, op in found:
        label = f"{method} {path}"
        for status in _responses(op):
            body = response(op, status)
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
                    target_file = (reader.PATHS.parent / entry["$ref"].partition("#")[0]).resolve()
                    if not target_file.is_file() or not target_file.is_relative_to(reader.EXAMPLES):
                        failures.append(f"{label} {status} {case}: no example file under EXAMPLES")
                        continue
                    if "value" not in deref(entry, reader.PATHS):
                        failures.append(f"{label} {status} {case}: the example holds no value")
    by_id = {op.get("operationId"): (method, path, op) for method, path, op in found}
    for file in files:
        name = file.name
        op_id, _, rest = name.partition(".")
        case = rest[: -len(".yaml")] if rest.endswith(".yaml") else rest
        if op_id not in by_id:
            failures.append(f"{name} names no operation of the path file")
            continue
        _, _, op = by_id[op_id]
        declared = list(_responses(op))
        token = case.split(".", 1)[0].rsplit("-", 1)[-1]
        if re.fullmatch(r"\d{3}|\dxx|default", token):
            if token not in declared:
                failures.append(f"{name} names response {token}, not declared by the operation")
                continue
            status = token
        else:
            twos = [status_text for status_text in declared if status_text.startswith("2")]
            threes = [status_text for status_text in declared if status_text.startswith("3")]
            if len(twos) == 1:
                status = twos[0]
            elif not twos and len(threes) == 1:
                # no 2xx and one 3xx: the redirect is what `ok` names (B's contract, D3)
                status = threes[0]
            else:
                failures.append(f"{name}: the operation does not have one 2xx response")
                continue
        value_file = load(file)
        if "value" not in value_file:
            failures.append(f"{name} holds no value")
            continue
        body = response(op, status)
        chosen = _media(body)
        if chosen is None:
            if value_file["value"] is not None:
                failures.append(f"{name}: the response has no content, the value is not null")
            continue
        schema = _inline(chosen[1].get("schema"), reader.PATHS)
        for error in jsonschema.Draft202012Validator(schema).iter_errors(value_file["value"]):
            failures.append(f"{name}: the value fails {status}'s schema: {error.message}")
    assert failures == []


# H14 — D7: the x-kroker-scenario values over the examples are the seven, each at least once.
def test_h14_the_examples_name_the_seven_scenarios() -> None:
    files = _example_files()
    assert files, f"premise: {_rel(reader.EXAMPLES)} holds no file"
    found: set[str] = set()
    for file in files:
        scenario_value = load(file).get("x-kroker-scenario")
        if isinstance(scenario_value, str):
            found.add(scenario_value)
    failures: list[str] = []
    if not found:
        failures.append("the examples name no scenario")
    for missing in sorted(reader.SCENARIOS - found):
        failures.append(f"no example names the scenario {missing}")
    for extra in sorted(found - reader.SCENARIOS):
        failures.append(f"an example names {extra}, which is none of the seven")
    assert failures == []


# H15 — D6: every free-text string under the identity schemas and in the path file declares B, C
# or D; the fields marked B are exactly the Me project entry's description.
def test_h15_the_free_text_is_classed_and_the_only_b_field_is_the_description() -> None:
    nodes = list(_nodes(_documents()))
    failures: list[str] = []
    free = [(file, pointer, node) for file, pointer, node in nodes if free_text(node)]
    if not free:
        failures.append("the walk found no free-text string in identity's documents")
    for file, pointer, node in free:
        if node.get(reader.MARKER) not in ("B", "C", "D"):
            failures.append(
                f"{_rel(file)}#{pointer} is free text, and declares {reader.MARKER} "
                f"{node.get(reader.MARKER)!r}"
            )
    marked = {(file, pointer) for file, pointer, node in nodes if node.get(reader.MARKER) == "B"}
    description = _me_description()
    if description is None:
        failures.append("GET /me's 200 holds no projects.items.description")
    elif marked != {description}:
        failures.append(
            f"the fields marked B are {sorted((_rel(f), p) for f, p in marked)}, "
            f"expected only {_rel(description[0])}#{description[1]}"
        )
    assert failures == []


# H16 — D11: GET /me reaches the shared Principal and ProjectRef by $ref, and no schema of identity
# restates either one's fields.
def test_h16_me_references_the_shared_principal_and_project_ref() -> None:
    found = _ten()
    me_rows = [row for row in inventory_rows() if "FR-ID-005" in row["serves"]]
    assert len(me_rows) == 1, f"premise: {len(me_rows)} rows serve FR-ID-005, expected 1"
    me = _index(found)[(me_rows[0]["method"], me_rows[0]["path"])]
    reached: set[tuple[Path, str]] = set()
    _reached(_responses(me).get("200"), reader.PATHS, reached)
    failures: list[str] = []
    for name in ("Principal", "ProjectRef"):
        if (reader.CORE, f"/{name}") not in reached:
            failures.append(f"GET /me does not reach core.yaml#/{name} by $ref")
    core = load(reader.CORE)
    shared = {
        name: set(core.get(name, {}).get("properties", {})) for name in ("Principal", "ProjectRef")
    }
    for file, pointer, node in _nodes(_documents()):
        props = node.get("properties")
        if not isinstance(props, dict):
            continue
        for name, fields in shared.items():
            if fields and fields <= set(props):
                failures.append(f"{_rel(file)}#{pointer} restates the fields of {name}")
    assert failures == []
