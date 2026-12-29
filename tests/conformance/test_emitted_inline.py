"""027 T427 review blockers: inline objects in the emitted document, and the codegen's renames.

Two groups, each RED until its defect is fixed in src/:

- `kroker_api._emit`: an inline object is bound by its outline alone (`type: object`), so any inline
  object matches any other. A route whose inline request body or response has other property names
  must keep its own schema, which differs from the contract's.
- `scripts/contracts/codegen_python`: `_renamed` rewrites every string literal equal to a renamed
  class (an enum value, an alias, a default), though only an `__all__` entry names a class; `_apply`
  treats an absolute import as a sibling module's, though only a relative one points at a sibling.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

import kroker_api._emit as emit
from scripts.contracts.codegen_python import _apply, _renamed, disambiguate

HINTS = {"type": "array", "items": {"$ref": "#/components/schemas/EventHint"}}
CONTRACT_BODY = {
    "type": "object",
    "additionalProperties": False,
    "required": ["hints"],
    "properties": {"hints": HINTS},
}
CONTRACT_RESPONSE = {"type": "object", "properties": {"accepted": {"type": "integer"}}}
META = {
    "document": {"openapi": "3.1.0", "info": {"title": "t", "version": "1"}},
    "components": {
        "schemas": {"EventHint": {"type": "object", "properties": {"id": {"type": "string"}}}}
    },
    "operations": {
        "hints_postHints": {
            "path": "/events",
            "method": "post",
            "operation": {
                "operationId": "hints_postHints",
                "tags": ["hints"],
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": CONTRACT_BODY}},
                },
                "responses": {
                    "202": {
                        "description": "Accepted.",
                        "content": {"application/json": {"schema": CONTRACT_RESPONSE}},
                    }
                },
            },
        }
    },
}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties}


def _route(body: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    """What dmr builds for the `hints_postHints` route with the given inline body and response."""
    return {
        "paths": {
            "/events": {
                "post": {
                    "operationId": "hints_postHints",
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": body}},
                    },
                    "responses": {
                        "202": {
                            "description": "Accepted.",
                            "content": {"application/json": {"schema": response}},
                        }
                    },
                }
            }
        },
        "components": {},
    }


def _emitted(monkeypatch, body: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    monkeypatch.setattr(emit, "_metadata", lambda plane: copy.deepcopy(META))
    return emit.assemble(_route(body, response), "control-plane")["paths"]["/events"]["post"]


WRONG_BODIES = {
    "renamed-property": _object({"events": HINTS}),
    "extra-property": _object({"hints": HINTS, "source": {"type": "string"}}),
    "missing-property": _object({}),
}
WRONG_RESPONSES = {
    "renamed-property": _object({"queued": {"type": "integer"}}),
    "extra-property": _object({"accepted": {"type": "integer"}, "rejected": {"type": "integer"}}),
    "missing-property": _object({}),
}


# --- _emit: inline objects ----------------------------------------------------------------------


@pytest.mark.parametrize("variant", sorted(WRONG_BODIES))
def test_e01_a_wrong_inline_request_body_keeps_the_routes_own_schema(monkeypatch, variant):
    body = WRONG_BODIES[variant]
    emitted = _emitted(monkeypatch, body, CONTRACT_RESPONSE)["requestBody"]
    contract = META["operations"]["hints_postHints"]["operation"]["requestBody"]
    assert emitted != contract, variant
    assert emitted["content"]["application/json"]["schema"] == body, variant


@pytest.mark.parametrize("variant", sorted(WRONG_RESPONSES))
def test_e02_a_wrong_inline_response_keeps_the_routes_own_schema(monkeypatch, variant):
    response = WRONG_RESPONSES[variant]
    emitted = _emitted(monkeypatch, CONTRACT_BODY, response)["responses"]["202"]
    contract = META["operations"]["hints_postHints"]["operation"]["responses"]["202"]
    assert emitted != contract, variant
    assert emitted["content"]["application/json"]["schema"] == response, variant


def test_e03_control_the_exact_inline_body_and_response_are_the_contracts(monkeypatch):
    emitted = _emitted(monkeypatch, CONTRACT_BODY, CONTRACT_RESPONSE)
    operation = META["operations"]["hints_postHints"]["operation"]
    assert emitted["requestBody"] == operation["requestBody"]
    assert emitted["responses"]["202"] == operation["responses"]["202"]


def test_e04_the_real_ingest_hints_body_with_another_property_is_not_the_contracts():
    real = emit._metadata("ingest")["operations"]["hints_postHints"]["operation"]["requestBody"]
    route = {
        "paths": {
            "/events": {
                "post": {
                    "operationId": "hints_postHints",
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": _object({"events": HINTS})}},
                    },
                    "responses": {},
                }
            }
        },
        "components": {},
    }
    emitted = emit.assemble(route, "ingest")["paths"]["/events"]["post"]["requestBody"]
    assert emitted != real
    assert emitted["content"]["application/json"]["schema"] == _object({"events": HINTS})


# --- codegen: renames touch identifiers and __all__ entries only ---------------------------------


@pytest.mark.parametrize(
    "line",
    [
        pytest.param('    TYPE = "Type"\n', id="enum-value"),
        pytest.param('Alias = Field(alias="Type")\n', id="alias"),
        pytest.param('kind: str = "Type"\n', id="default"),
        pytest.param("kind = 'Type'\n", id="single-quoted"),
    ],
)
def test_r01_a_string_equal_to_a_renamed_class_is_left_alone(line):
    source = "class Type:\n    pass\n\n" + line
    out = _renamed(source, {"Type": "DecisionType"}, {})
    assert "class DecisionType:" in out
    assert line in out, out


def test_r02_control_an_all_entry_is_renamed():
    source = '__all__ = ["Type", "Other"]\n\nclass Type:\n    pass\n'
    out = _renamed(source, {"Type": "DecisionType"}, {})
    assert '__all__ = ["DecisionType", "Other"]' in out, out


def test_r03_an_all_entry_is_renamed_and_a_literal_elsewhere_is_not():
    source = '__all__ = ["Type"]\n\nKIND = "Type"\n\nclass Type:\n    pass\n'
    out = _renamed(source, {"Type": "DecisionType"}, {})
    assert '__all__ = ["DecisionType"]' in out, out
    assert 'KIND = "Type"' in out, out


def test_r04_control_identifiers_are_renamed_and_an_unknown_attribute_is_not():
    out = _renamed("x: Type = Type()\ny = other.Type\n", {"Type": "DecisionType"}, {})
    assert out == "x: DecisionType = DecisionType()\ny = other.Type\n"


def test_r05_disambiguate_leaves_a_string_equal_to_a_renamed_class_alone(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "decisions.py").write_text("class Type:\n    value: str\n", encoding="utf-8")
    (package / "work.py").write_text('class Type:\n    kind: str = "Type"\n', encoding="utf-8")
    disambiguate(package, {"type": "decisions"}, {"type": {("value", None)}})
    text = (package / "work.py").read_text(encoding="utf-8")
    assert "class WorkType:" in text, text
    assert 'kind: str = "Type"' in text, text


def test_r06_an_absolute_import_from_another_package_is_not_renamed(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "decisions.py").write_text("class Type:\n    pass\n", encoding="utf-8")
    vendored = "from vendor.decisions import Type\n\nvalue = Type()\n"
    (package / "vendored.py").write_text(vendored, encoding="utf-8")
    _apply(package, {"decisions": {"Type": "DecisionType"}})
    assert (package / "vendored.py").read_text(encoding="utf-8") == vendored


def test_r07_control_a_relative_import_of_a_renamed_class_is_renamed(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "decisions.py").write_text("class Type:\n    pass\n", encoding="utf-8")
    (package / "sibling.py").write_text(
        "from .decisions import Type\n\nvalue = Type()\n", encoding="utf-8"
    )
    _apply(package, {"decisions": {"Type": "DecisionType"}})
    assert (package / "sibling.py").read_text(encoding="utf-8") == (
        "from .decisions import DecisionType\n\nvalue = DecisionType()\n"
    )
