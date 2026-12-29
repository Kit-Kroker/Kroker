"""Typed values for the run's search attributes (concept §13.1; 027 T415).

The names and types are ``sdlc.contracts.search_attributes``'; this module turns values into the
Temporal SDK's updates and names a pending decision's kind. Pure: safe inside workflow code.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from temporalio.common import (
    SearchAttributeKey,
    SearchAttributePair,
    SearchAttributeUpdate,
    TypedSearchAttributes,
)

from ..contracts.search_attributes import SEARCH_ATTRIBUTES
from ..pending import PendingDecision

_KEY: dict[str, Callable[[str], SearchAttributeKey[Any]]] = {
    "Keyword": SearchAttributeKey.for_keyword,
    "KeywordList": SearchAttributeKey.for_keyword_list,
    "Text": SearchAttributeKey.for_text,
    "Int": SearchAttributeKey.for_int,
}
# gate name to decision kind (core.yaml DecisionKind); any other gate is "gate.<name>"
_GATE_KINDS = {
    "merge": "gate.merge",
    "deploy": "gate.deploy",
    "deploy_failed": "gate.deploy",
    "tool_approval": "tool.escalation",
    "budget": "budget",
}


def key(name: str) -> SearchAttributeKey[Any]:
    """The typed key of a registered attribute; an unknown name is a ValueError."""
    if name not in SEARCH_ATTRIBUTES:
        raise ValueError(f"no such search attribute: {name}")
    return _KEY[SEARCH_ATTRIBUTES[name].type](name)


def keys() -> list[SearchAttributeKey[Any]]:
    """Every registered attribute's key, as a test server is told them."""
    return [key(name) for name in SEARCH_ATTRIBUTES]


def _fits(kind: str, value: object) -> bool:
    if kind == "Int":
        return type(value) is int
    if kind == "KeywordList":
        return isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value)
    return isinstance(value, str)


def updates(values: Mapping[str, object]) -> list[SearchAttributeUpdate]:
    """One update per value; None is no update."""
    out: list[SearchAttributeUpdate] = []
    for name, value in values.items():
        if name not in SEARCH_ATTRIBUTES:
            raise ValueError(f"no such search attribute: {name}")
        attribute = SEARCH_ATTRIBUTES[name]
        if value is None:
            continue
        if not _fits(attribute.type, value):
            raise TypeError(f"{name} is a {attribute.type}, not {type(value).__name__}")
        if isinstance(value, tuple):
            value = list(value)
        out.append(key(name).value_set(value))
    return out


def at_start(values: Mapping[str, object]) -> TypedSearchAttributes:
    """The attributes a client sets as it starts a workflow."""
    return TypedSearchAttributes(
        [SearchAttributePair(update.key, update.value) for update in updates(values)]
    )


def decision_kind(pending: PendingDecision) -> str:
    """The catalogue kind of an open decision."""
    if pending.kind == "clarify":
        return "clarify"
    if pending.gate.startswith("task:"):
        return "gate.task"
    return _GATE_KINDS.get(pending.gate, f"gate.{pending.gate}")
