"""QA-2 Q202/Q203: the permission-matrix generator (FR-ID-031, SC-003; the oracle is data).

`PRINCIPALS` is the seven roles of `api/permissions.yaml` in the oracle's order, then `anonymous`,
`agent_session` and `automation`. `build_cases(documents, oracle, gateway_roles)` returns one case
per (plane operation, principal); a case carries `plane`, `operation_id`, `method`, `path`,
`principal`, `expected` (`"allowed"`, `"403"` or `"401"`) and `example` — the
`x-kroker-example` case the stub leg (Q203) and the live leg (Q207) request, chosen from the
operation's declared response examples so its status matches the expectation.

The expectations are the oracle's: a role's cell `deny` answers 403, any other cell is allowed with
its named limit; the pseudo-permissions `self` and `public` consult no role; `dataplane.ingest` is
no role's, so every role is refused; `anonymous` gets 401 unless the operation is
`x-kroker-public`; the two non-person principals are refused person-only operations
(`x-kroker-principal: person`). An operation with no permission is an error, never an `allowed`
(fail closed, like `scripts/contracts/permissions.py`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

ORACLE_ROLES = ("owner", "tech_lead", "product_owner", "developer", "designer", "qa", "viewer")
NON_PERSON = ("agent_session", "automation")

PRINCIPALS = (*ORACLE_ROLES, "anonymous", *NON_PERSON)

METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})


@dataclass(frozen=True)
class Case:
    """One (plane operation, principal) of the matrix, with the example that answers it."""

    plane: str
    operation_id: str
    method: str
    path: str
    principal: str
    expected: str
    example: str | None


def _response_examples(operation: Mapping[str, Any], status: str) -> list[str]:
    """The case names the stub serves under one response status, sorted.

    The bundled document names each response example with a `$ref` into
    `#/components/examples/<operationId>.<case>` — the component is the example file, and the
    file's stem suffix is the case name the stub answers to (build_table loads the files). An
    example without such a `$ref` falls back to its declared key."""
    response = (operation.get("responses") or {}).get(status) or {}
    prefix = f"{operation.get('operationId', '')}."
    names: set[str] = set()
    for media in (response.get("content") or {}).values():
        examples = (media or {}).get("examples") or {}
        for key, entry in examples.items():
            ref = entry.get("$ref", "") if isinstance(entry, Mapping) else ""
            segment = ref.rsplit("/", 1)[-1] if ref else ""
            names.add(segment[len(prefix) :] if segment.startswith(prefix) else (segment or key))
    return sorted(names)


def _example_for(operation: Mapping[str, Any], expected: str) -> str | None:
    """The case the stub serves for this expectation: always `ok` for allowed — the stub serves an
    `ok` answer for every operation — and a named example of the refusal status otherwise, `None`
    when the operation declares none (the stub then serves its default, and Q203 names the gap)."""
    if expected == "allowed":
        return "ok"
    return next(iter(_response_examples(operation, expected)), None)


CELLS = frozenset({"allow", "deny", "own", "not_owner", "unprotected", "company_owner", "self"})


def _role_expectation(operation: Mapping[str, Any], oracle: Mapping[str, Any], role: str) -> str:
    """One role's expectation, straight from the oracle's cell — failing closed: an operation with
    no permission, a role with no cell, or a cell that is not an oracle cell is an error, never an
    `allowed` (the same discipline as scripts/contracts/permissions.py)."""
    permission = operation.get("x-kroker-permission")
    if not permission:
        raise ValueError(
            f"{operation.get('operationId')}: carries no x-kroker-permission; the matrix cannot "
            "judge it"
        )
    permissions = oracle.get("permissions") or {}
    if permission in permissions:
        cells = permissions[permission].get("roles") or {}
        if role not in cells:
            raise ValueError(f"{permission}: the oracle names no cell for {role}")
        cell = cells[role]
        if cell not in CELLS:
            raise ValueError(f"{permission}: the cell for {role} is {cell!r}: not an oracle cell")
        if cell == "deny":
            return "403"
        if cell == "not_owner":  # allowed for every member except an Owner
            return "403" if role == "owner" else "allowed"
        if cell == "company_owner":  # the company Owner only
            return "allowed" if role == "owner" else "403"
        return "allowed"  # allow, own, unprotected, self: allowed with the named limit
    if permission == "dataplane.ingest":
        return "403"  # no role holds it: the data-plane principal calls the ingest API
    return "allowed"  # `self` and `public` consult no role; any other pseudo stays allowed


def build_cases(
    documents: Mapping[str, Mapping[str, Any]],
    oracle: Mapping[str, Any],
    gateway_roles: Mapping[str, Any] | None = None,
) -> list[Case]:
    """One case per (plane operation, principal) of `documents`, in table order.

    `gateway_roles` is accepted for the caller's symmetry with the oracle and is not consulted:
    the plane matrix is decided by the oracle's cells, the principal annotation and publicity.
    `x-kroker-public` opens the anonymous column only when it is the boolean true; an
    `x-kroker-principal` that is not exactly `person` is refused, not read as a person."""
    cases: list[Case] = []
    for plane, document in documents.items():
        for path, item in (document.get("paths") or {}).items():
            if not isinstance(item, Mapping):
                continue
            for method, operation in item.items():
                if method not in METHODS or not isinstance(operation, Mapping):
                    continue
                operation_id = str(operation.get("operationId"))
                principal_annotation = operation.get("x-kroker-principal")
                if principal_annotation not in (None, "person"):
                    raise ValueError(
                        f"{operation_id}: x-kroker-principal is {principal_annotation!r}: "
                        "the contract annotates person-only operations with exactly `person`"
                    )
                person_only = principal_annotation == "person"
                public = operation.get("x-kroker-public") is True
                for principal in PRINCIPALS:
                    if principal == "anonymous":
                        expected = "allowed" if public else "401"
                    elif principal in NON_PERSON:
                        expected = "403" if person_only else "allowed"
                    else:
                        expected = _role_expectation(operation, oracle, principal)
                    cases.append(
                        Case(
                            plane=plane,
                            operation_id=operation_id,
                            method=method,
                            path=path,
                            principal=principal,
                            expected=expected,
                            example=_example_for(operation, expected),
                        )
                    )
    return cases
