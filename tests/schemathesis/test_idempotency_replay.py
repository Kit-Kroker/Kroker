"""QA-2 Q204: the replayed idempotency key (FR-WRK-013), stub leg.

The four operations that start work are `work_startRun`, `automations_createAutomation`,
`connections_createConnection` and `agentAccess_createConnection`. Each must require the
`Idempotency-Key` header, and the stub must answer the conflict an operation declares when a key is
replayed with another body (`idempotency-mismatch-409`). Every other operation that declares the
header must declare a 409 too. The live leg (a real replay of the first answer) is part of Q207."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for
from tests.schemathesis.stub_server import build_table, route

pytestmark = pytest.mark.contract

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "api" / "examples"
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
STARTS_WORK = (
    "work_startRun",
    "automations_createAutomation",
    "connections_createConnection",
    "agentAccess_createConnection",
)
PLANES = ("control-plane", "data-plane", "ingest")
HEADER = "Idempotency-Key"


@pytest.fixture(scope="module")
def documents(tmp_path_factory) -> dict[str, dict[str, Any]]:
    directory = tmp_path_factory.mktemp("bundles")
    loaded = {}
    for plane in PLANES:
        output = directory / f"{plane}.yaml"
        bundle(root_for(plane), output)
        loaded[plane] = yaml.safe_load(output.read_text(encoding="utf-8"))
    return loaded


def _operations(document: dict[str, Any]):
    for path, item in (document.get("paths") or {}).items():
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                yield path, method, operation


def _has_header(operation: dict[str, Any]) -> dict[str, Any] | None:
    for parameter in operation.get("parameters") or []:
        if isinstance(parameter, dict) and parameter.get("name") == HEADER:
            return parameter
    return None


def _starts_work(documents) -> dict[str, tuple[str, str, str, dict[str, Any]]]:
    found = {}
    for plane, document in documents.items():
        for path, method, operation in _operations(document):
            if operation.get("x-kroker-starts-work"):
                found[operation["operationId"]] = (plane, path, method, operation)
    return found


def test_the_starts_work_operations_are_exactly_the_four(documents):
    assert set(_starts_work(documents)) == set(STARTS_WORK)


@pytest.mark.parametrize("op_id", STARTS_WORK)
def test_starts_work_requires_the_idempotency_key(documents, op_id):
    plane, path, method, operation = _starts_work(documents)[op_id]
    header = _has_header(operation)
    assert header is not None, f"{op_id} declares no {HEADER}"
    assert header.get("required") is True, f"{op_id}: {HEADER} is not required"


def test_every_operation_declaring_the_key_declares_a_conflict(documents):
    for plane, document in documents.items():
        for _, _, operation in _operations(document):
            if _has_header(operation) is None:
                continue
            assert "409" in (operation.get("responses") or {}), (
                f"{plane}: {operation.get('operationId')} takes {HEADER} but declares no 409"
            )


@pytest.mark.parametrize("op_id", STARTS_WORK)
def test_the_stub_answers_the_conflict_for_a_replayed_key_with_another_body(documents, op_id):
    plane, path, method, _ = _starts_work(documents)[op_id]
    # The example whose name carries the case is the replay conflict; the stub answers it as 409.
    table = build_table(documents[plane], EXAMPLES / plane)
    # The request line: method in upper case, path under the document's server path.
    reply = route(table, method.upper(), table.server_path + path, "idempotency-mismatch-409")
    assert reply.status == 409, f"{op_id}: the stub answered {reply.status} for the conflict case"


@pytest.mark.parametrize("op_id", STARTS_WORK)
def test_the_first_answer_is_a_success_the_operation_declares(documents, op_id):
    plane, path, method, operation = _starts_work(documents)[op_id]
    declared = set(operation.get("responses") or {})
    assert declared & {"200", "201", "202"}, (
        f"{op_id} declares no success answer: {sorted(declared)}"
    )


# --- QA-2 chaos pass (Q204): pinned operations, header location, every key taker exercised ---

# Where each starts-work operation lives, measured on the frozen contract. Moving one fails here.
STARTS_WORK_AT = {
    "work_startRun": ("control-plane", "post", "/runs"),
    "automations_createAutomation": ("control-plane", "post", "/automations"),
    "connections_createConnection": ("control-plane", "post", "/connections"),
    "agentAccess_createConnection": ("control-plane", "post", "/agent-connections"),
}
# Every operation that declares the key, starts-work or not: 41 measured (4 starts-work).
HEADER_TAKERS_PINNED = 41
CONFLICT_CASE = "idempotency-mismatch-409"


def _is_key_header(parameter: Any) -> bool:
    """The key is a header parameter named exactly `Idempotency-Key`; a query or path parameter with
    that name is not the key, and `_has_header` alone would not say so."""
    return (
        isinstance(parameter, dict)
        and parameter.get("name") == HEADER
        and parameter.get("in") == "header"
    )


@pytest.fixture(scope="module")
def tables(documents) -> dict[str, Any]:
    return {plane: build_table(documents[plane], EXAMPLES / plane) for plane in PLANES}


def _key_takers(documents) -> dict[str, tuple[str, str, str, dict[str, Any]]]:
    taken = {}
    for plane, document in documents.items():
        for path, method, operation in _operations(document):
            if any(_is_key_header(p) for p in operation.get("parameters") or []):
                taken[operation["operationId"]] = (plane, method, path, operation)
    return taken


@pytest.mark.parametrize("op_id", STARTS_WORK)
def test_each_starts_work_operation_is_pinned_to_its_plane_path_and_method(  # clause: Q204-PIN-1
    documents, op_id
):
    plane, path, method, _ = _starts_work(documents)[op_id]
    assert (plane, method, path) == STARTS_WORK_AT[op_id], (
        f"{op_id} moved to {plane} {method} {path}"
    )


@pytest.mark.parametrize("op_id", STARTS_WORK)
def test_the_key_of_a_starts_work_operation_is_a_required_header(  # clause: Q204-LOC-1
    documents, op_id
):
    _, _, _, operation = _starts_work(documents)[op_id]
    keys = [
        p
        for p in operation.get("parameters") or []
        if isinstance(p, dict) and p.get("name") == HEADER
    ]
    assert len(keys) == 1, f"{op_id}: {len(keys)} parameters named {HEADER}, want exactly one"
    assert _is_key_header(keys[0]), f"{op_id}: {HEADER} is not an in-header parameter"
    assert keys[0].get("required") is True, f"{op_id}: {HEADER} is not required"
    assert keys[0].get("schema", {}).get("type") == "string", f"{op_id}: key is not a string"


def test_a_query_parameter_named_like_the_key_is_not_the_key():  # clause: Q204-LOC-2
    """Positive and negative control for the location predicate, on synthetic parameters."""
    assert _is_key_header({"name": HEADER, "in": "header"})
    assert not _is_key_header({"name": HEADER, "in": "query", "required": True})
    assert not _is_key_header({"name": HEADER, "in": "path"})


def test_the_starts_work_marker_is_the_boolean_true_and_on_exactly_four(
    documents,
):  # clause: Q204-MARK-1
    marked = {
        operation["operationId"]: operation["x-kroker-starts-work"]
        for document in documents.values()
        for _, _, operation in _operations(document)
        if "x-kroker-starts-work" in operation
    }
    assert set(marked) == set(STARTS_WORK), f"marker found on {sorted(marked)}"
    assert all(value is True for value in marked.values()), f"non-boolean marker: {marked}"


def test_no_operation_id_repeats_across_the_planes(documents):  # clause: Q204-UNIQ-1
    """`_starts_work` keys operations by id and would silently keep the later of two duplicates."""
    ids = [
        operation["operationId"]
        for document in documents.values()
        for _, _, operation in _operations(document)
        if "operationId" in operation
    ]
    repeated = sorted({op_id for op_id in ids if ids.count(op_id) > 1})
    assert repeated == [], f"operationIds repeat: {repeated}"


@pytest.mark.parametrize("op_id", STARTS_WORK)
def test_a_starts_work_conflict_is_a_declared_response_the_stub_serves(  # clause: Q204-CONFLICT-1
    documents, tables, op_id
):
    plane, _, _, operation = _starts_work(documents)[op_id]
    served = next(s for s in tables[plane].operations if s.operation_id == op_id)
    answer = next((a for a in served.answers if a.name == CONFLICT_CASE), None)
    assert answer is not None, f"{op_id}: no {CONFLICT_CASE} example"
    assert answer.status == 409, f"{op_id}: {CONFLICT_CASE} answers {answer.status}"
    assert "409" in (operation.get("responses") or {}), f"{op_id} serves a 409 it does not declare"


def test_the_key_takers_are_pinned_at_forty_one(documents):  # clause: Q204-COUNT-1
    """Adding an operation that takes the key fails until its conflict is examined."""
    takers = _key_takers(documents)
    assert len(takers) == HEADER_TAKERS_PINNED, (
        f"{len(takers)} operations take {HEADER}, pinned {HEADER_TAKERS_PINNED}"
    )
    assert set(STARTS_WORK) <= set(takers)


@pytest.mark.xfail(
    strict=False,
    reason="CR-QA-01: identity_bootstrapOwner and identity_createPat declare the key and a 409 "
    "but api/examples holds no idempotency-mismatch-409 example for them, so the stub cannot "
    "serve the conflict; flips to a real assertion when the owner signs the examples",
)
def test_key_takers_are_exercised_by_a_conflict(  # clause: Q204-EXERCISE-1
    documents, tables
):
    """An operation that declares the key without starts-work is still exercised: the stub must
    answer its replay conflict. Two identity operations declare a 409 and have no conflict example,
    so the stub cannot serve it — CR-QA-01 (drafted, owner-gated): add the example or drop the
    header. Expected gap until then (xfail, FR-X-018 discipline); the assertion below is the real
    change-request test and runs on every pass."""
    unexercised = []
    for op_id, (plane, _, _, _) in sorted(_key_takers(documents).items()):
        served = next(s for s in tables[plane].operations if s.operation_id == op_id)
        answer = next((a for a in served.answers if a.name == CONFLICT_CASE), None)
        if answer is None or answer.status != 409:
            unexercised.append(f"{plane}:{op_id}")
    assert unexercised == [], f"key takers with no served {CONFLICT_CASE} answer: {unexercised}"


@pytest.mark.parametrize("plane", PLANES)
def test_no_path_item_declares_the_key(documents, plane):  # clause: Q204-SCOPE-1
    """`_has_header` reads operation-level parameters. A path-item-level key would be invisible."""
    for path, item in (documents[plane].get("paths") or {}).items():
        for parameter in item.get("parameters") or []:
            assert not (isinstance(parameter, dict) and parameter.get("name") == HEADER), (
                f"{plane}: path item {path} declares {HEADER}; extend _has_header first"
            )
