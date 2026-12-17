"""QA-2 Q201, static leg: every OpenAPI link of the three bundled planes is well formed.

A link (inline or `$ref` into `components/links`) must name an operation that exists. Each
`parameters` entry must name a parameter of the target operation (or `requestBody`). Each expression
must resolve: `$response.body#/<pointer>` walks the source response's JSON schema,
`$request.path|query|header.<name>` names a parameter the source operation declares, and a constant
passes as it is. The run reports the link count per plane; the stateful leg (the link transitions
driven against the stub) is Q201's other file and carries the `contract` marker; this static leg
runs in the fast tier, where Q201's Verify line finds it."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for

PLANES = ("control-plane", "data-plane", "ingest")
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
_BODY_POINTER = re.compile(r"^\$response\.body#(/.*)?$")
_REQUEST = re.compile(r"^\$request\.(path|query|header)\.([A-Za-z0-9_.-]+)$")
_REQUEST_BODY = re.compile(r"^\$request\.body#")
_RESPONSE_HEADER = re.compile(r"^\$response\.header\.([A-Za-z0-9_-]+)$")
_MAX_DEPTH = 12


@pytest.fixture(scope="module")
def documents(tmp_path_factory) -> dict[str, dict[str, Any]]:
    directory = tmp_path_factory.mktemp("bundles")
    loaded: dict[str, dict[str, Any]] = {}
    for plane in PLANES:
        output = directory / f"{plane}.yaml"
        bundle(root_for(plane), output)
        loaded[plane] = yaml.safe_load(output.read_text(encoding="utf-8"))
    return loaded


def _unescape(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def _at(document: dict[str, Any], pointer: str) -> Any:
    node: Any = document
    if pointer.startswith("#/"):
        for token in pointer[2:].split("/"):
            node = node[_unescape(token)]
    return node


def _deref(document: dict[str, Any], node: Any) -> Any:
    hops = 0
    while isinstance(node, dict) and "$ref" in node:
        node = _at(document, node["$ref"])
        hops += 1
        assert hops < _MAX_DEPTH, f"$ref chain too deep at {node!r}"
    return node


def _operations(document: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path, item in (document.get("paths") or {}).items():
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                yield path, method, operation


def _operation_index(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _, _, op in _operations(document) if "operationId" in op}


def _links(document: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any], str, Any]]:
    """Each link as (source operationId, source operation, link name, resolved link object)."""
    for _, _, operation in _operations(document):
        for response in (operation.get("responses") or {}).values():
            response = _deref(document, response)
            if not isinstance(response, dict):
                continue
            for name, raw in (response.get("links") or {}).items():
                yield operation.get("operationId", "?"), operation, name, _deref(document, raw)


def _json_schema(document: dict[str, Any], operation: dict[str, Any], status: str) -> Any:
    response = _deref(document, (operation.get("responses") or {}).get(status))
    if not isinstance(response, dict):
        return None
    for media, body in (response.get("content") or {}).items():
        if "json" in media and isinstance(body, dict) and "schema" in body:
            return _deref(document, body["schema"])
    return None


def _schema_members(
    document: dict[str, Any], schema: Any, depth: int = 0
) -> Iterator[dict[str, Any]]:
    schema = _deref(document, schema)
    if not isinstance(schema, dict) or depth > _MAX_DEPTH:
        return
    yield schema
    for key in ("allOf", "oneOf", "anyOf"):
        for branch in schema.get(key) or []:
            yield from _schema_members(document, branch, depth + 1)


def _pointer_resolves(document: dict[str, Any], schema: Any, pointer: str | None) -> bool:
    if pointer in (None, "", "/"):
        return True
    for token in (_unescape(part) for part in pointer.split("/")[1:]):
        found = None
        for member in _schema_members(document, schema):
            properties = member.get("properties") or {}
            if token in properties:
                found = properties[token]
                break
            if token.isdigit() and "items" in member:
                found = member["items"]
                break
        if found is None:
            return False
        schema = found
    return True


def _declared_parameters(operation: dict[str, Any], location: str) -> set[str]:
    return {
        p["name"]
        for p in operation.get("parameters") or []
        if isinstance(p, dict) and p.get("in") == location and "name" in p
    }


@pytest.mark.parametrize("plane", PLANES)
def test_every_link_names_an_existing_operation(documents, plane):
    operations = _operation_index(documents[plane])
    for source, _, name, link in _links(documents[plane]):
        target = link.get("operationId")
        if target is None:
            continue
        assert target in operations, (
            f"{plane}: link {name!r} on {source} names unknown operation {target!r}"
        )


@pytest.mark.parametrize("plane", PLANES)
def test_every_link_parameter_names_a_target_parameter(documents, plane):
    document = documents[plane]
    operations = _operation_index(document)
    for source, _, name, link in _links(document):
        target = operations.get(link.get("operationId"))
        if target is None:
            continue
        names = {
            p["name"] for p in target.get("parameters") or [] if isinstance(p, dict) and "name" in p
        }
        for key in link.get("parameters") or {}:
            bare = (
                key.split(".", 1)[1] if key.split(".", 1)[0] in {"path", "query", "header"} else key
            )
            assert key == "requestBody" or bare in names, (
                f"{plane}: link {name!r} on {source} passes {key!r}, "
                f"not a parameter of {link['operationId']}"
            )


@pytest.mark.parametrize("plane", PLANES)
def test_every_expression_resolves_on_its_source(documents, plane):
    document = documents[plane]
    for source, operation, name, link in _links(document):
        for expression in (link.get("parameters") or {}).values():
            if not isinstance(expression, str) or not expression.startswith("$"):
                continue  # a constant
            if _REQUEST_BODY.match(expression):
                continue
            request = _REQUEST.match(expression)
            if request:
                location, parameter = request.group(1), request.group(2)
                assert parameter in _declared_parameters(operation, location), (
                    f"{plane}: link {name!r} on {source}: {expression} "
                    f"names no declared {location} parameter"
                )
                continue
            status = _status_of_link(operation, link, document)
            header = _RESPONSE_HEADER.match(expression)
            if header:
                response = _deref(document, (operation.get("responses") or {}).get(status)) or {}
                declared = {h.lower() for h in (response.get("headers") or {})}
                assert header.group(1).lower() in declared, (
                    f"{plane}: link {name!r} on {source}: {expression} "
                    f"is not a header of the {status} response"
                )
                continue
            body = _BODY_POINTER.match(expression)
            assert body, (
                f"{plane}: link {name!r} on {source}: unsupported expression {expression!r}"
            )
            schema = _json_schema(document, operation, status)
            assert schema is not None, (
                f"{plane}: link {name!r} on {source}: no JSON body under {status}"
            )
            assert _pointer_resolves(document, schema, body.group(1)), (
                f"{plane}: link {name!r} on {source}: {expression} "
                f"does not resolve in the {status} schema"
            )


def _status_of_link(
    operation: dict[str, Any], link: dict[str, Any], document: dict[str, Any] | None = None
) -> str:
    """The response code that carries this link: the one whose `links` holds the link object.

    A `$ref` entry is resolved before the identity test, so a link held through `components/links`
    is attributed to the code that carries it, not to the first code the operation declares."""
    for status, response in (operation.get("responses") or {}).items():
        if not isinstance(response, dict):
            continue
        for candidate in (response.get("links") or {}).values():
            resolved = _deref(document, candidate) if document is not None else candidate
            if _deref_identity(resolved, link):
                return str(status)
    return next(iter(operation.get("responses") or {"200": None}))


def _deref_identity(candidate: Any, link: dict[str, Any]) -> bool:
    return candidate is link or candidate == link


@pytest.mark.parametrize("plane", PLANES)
def test_link_count_is_reported(documents, plane, capsys):
    count = sum(1 for _ in _links(documents[plane]))
    print(f"{plane}: {count} links")
    assert count >= 0
    if plane == "control-plane":
        # The control plane carries the links of the domains; zero would mean the walker found none.
        assert count > 0, (
            "no links found in the control plane: the walker is broken, not the contract"
        )


# --- QA-2 chaos pass (Q201, static leg): pinned counts, synthetic failures, attribution ---

# Pinned per plane, measured on the frozen contract: 70 links in control-plane (55 inline, 15 held
# through `$ref`), none in data-plane or ingest. A link added or removed fails here until it is
# reviewed and re-pinned, so a plane cannot gain or lose a link silently.
PINNED_LINKS = {"control-plane": 70, "data-plane": 0, "ingest": 0}


@pytest.mark.parametrize("plane", PLANES)
def test_the_link_count_per_plane_is_pinned(documents, plane):  # clause: Q201-COUNT-1
    count = sum(1 for _ in _links(documents[plane]))
    assert count == PINNED_LINKS[plane], (
        f"{plane}: {count} links, pinned {PINNED_LINKS[plane]}: review the change, then re-pin"
    )


@pytest.mark.parametrize("plane", PLANES)
def test_every_link_names_its_operation_by_id(documents, plane):  # clause: Q201-NOREF-1
    """A link naming its target by `operationRef`, or by nothing, would slip past the walker."""
    for source, _, name, link in _links(documents[plane]):
        assert "operationId" in link, f"{plane}: link {name!r} on {source} has no operationId"
        assert "operationRef" not in link, f"{plane}: link {name!r} on {source} uses operationRef"


@pytest.mark.parametrize("plane", PLANES)
def test_no_path_item_declares_parameters(documents, plane):  # clause: Q201-SCOPE-1
    """`_declared_parameters` reads operation-level parameters only. A path-item-level parameter
    would be invisible to the expression check, so none may exist until the oracle reads them."""
    for path, item in (documents[plane].get("paths") or {}).items():
        assert "parameters" not in item, (
            f"{plane}: path item {path} declares parameters; extend _declared_parameters first"
        )


@pytest.mark.parametrize("plane", PLANES)
def test_no_request_body_expression_is_silently_skipped(documents, plane):  # clause: Q201-BODY-1
    """The expression check skips `$request.body#` rather than resolving it. Zero exist, so the
    skip hides nothing; a new one fails here until the check resolves it."""
    for source, _, name, link in _links(documents[plane]):
        for expression in (link.get("parameters") or {}).values():
            if isinstance(expression, str) and expression.startswith("$request.body"):
                raise AssertionError(
                    f"{plane}: link {name!r} on {source} uses {expression}, not resolved"
                )


@pytest.mark.parametrize("plane", PLANES)
def test_each_real_link_is_attributed_to_the_code_carrying_it(
    documents, plane
):  # clause: Q201-STATUS-2
    document = documents[plane]
    for _, _, operation in _operations(document):
        for code, response in (operation.get("responses") or {}).items():
            response = _deref(document, response)
            if not isinstance(response, dict):
                continue
            for raw in (response.get("links") or {}).values():
                carried = _status_of_link(operation, _deref(document, raw), document)
                assert carried == str(code), (
                    f"{plane}: {operation.get('operationId')} carries a link on {code}, "
                    f"attributed to {carried}"
                )


def _toy(*, link: dict | None = None, use_ref: bool = False, first_has_id: bool = False) -> dict:
    """A document whose createThing answers 200 first, then 201 with one link to getThing.

    The link sits on 201. With `use_ref` it is held through `components/links`, as fifteen of the
    contract's links are. With `first_has_id` the 200 body carries `id` too."""
    link_object = link or {
        "operationId": "getThing",
        "parameters": {"thing_id": "$response.body#/id"},
    }
    first_props: dict[str, Any] = {"other": {"type": "string"}}
    if first_has_id:
        first_props["id"] = {"type": "string"}
    created = {
        "description": "created",
        "content": {
            "application/json": {
                "schema": {"type": "object", "properties": {"id": {"type": "string"}}}
            }
        },
        "links": {"getThing": {"$ref": "#/components/links/GetThing"} if use_ref else link_object},
    }
    first = {
        "description": "ok",
        "content": {"application/json": {"schema": {"type": "object", "properties": first_props}}},
    }
    return {
        "paths": {
            "/things": {
                "post": {"operationId": "createThing", "responses": {"200": first, "201": created}}
            },
            "/things/{thing_id}": {
                "get": {
                    "operationId": "getThing",
                    "parameters": [
                        {
                            "name": "thing_id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "responses": {"200": {"description": "ok"}},
                }
            },
        },
        "components": {"links": {"GetThing": link_object}},
    }


def test_the_toy_document_is_clean_under_every_link_check():  # clause: Q201-TOY-1
    """Positive control: the synthetic document passes each check, so the failures below are the
    injected defects and not a broken fixture."""
    doc = {"control-plane": _toy()}
    test_every_link_names_an_existing_operation(doc, "control-plane")
    test_every_link_parameter_names_a_target_parameter(doc, "control-plane")
    test_every_expression_resolves_on_its_source(doc, "control-plane")


def test_an_unknown_target_operation_is_reported():  # clause: Q201-UNKNOWN-1
    bad = {"control-plane": _toy(link={"operationId": "getMissing", "parameters": {}})}
    with pytest.raises(AssertionError, match="unknown operation 'getMissing'"):
        test_every_link_names_an_existing_operation(bad, "control-plane")


def test_an_undeclared_link_parameter_is_reported():  # clause: Q201-PARAM-1
    link = {"operationId": "getThing", "parameters": {"bogus": "$response.body#/id"}}
    with pytest.raises(AssertionError, match="passes 'bogus'"):
        test_every_link_parameter_names_a_target_parameter(
            {"control-plane": _toy(link=link)}, "control-plane"
        )


def test_an_unresolvable_body_pointer_is_reported():  # clause: Q201-EXPR-1
    link = {"operationId": "getThing", "parameters": {"thing_id": "$response.body#/nope"}}
    with pytest.raises(AssertionError, match="does not resolve in the 201 schema"):
        test_every_expression_resolves_on_its_source(
            {"control-plane": _toy(link=link)}, "control-plane"
        )


def test_an_undeclared_request_parameter_is_reported():  # clause: Q201-EXPR-2
    link = {"operationId": "getThing", "parameters": {"thing_id": "$request.path.missing"}}
    with pytest.raises(AssertionError, match="names no declared path parameter"):
        test_every_expression_resolves_on_its_source(
            {"control-plane": _toy(link=link)}, "control-plane"
        )


def test_an_undeclared_response_header_is_reported():  # clause: Q201-EXPR-3
    link = {"operationId": "getThing", "parameters": {"If-Match": "$response.header.ETag"}}
    with pytest.raises(AssertionError, match="is not a header of the 201 response"):
        test_every_expression_resolves_on_its_source(
            {"control-plane": _toy(link=link)}, "control-plane"
        )


def test_a_ref_held_link_is_read_against_the_code_that_carries_it():  # clause: Q201-STATUS-1
    """The link sits on 201 through `$ref`, and the 200 before it has no `id`. Attributing the link
    to the first declared code would read `$response.body#/id` against 200 and fail here."""
    test_every_expression_resolves_on_its_source(
        {"control-plane": _toy(use_ref=True, first_has_id=False)}, "control-plane"
    )
