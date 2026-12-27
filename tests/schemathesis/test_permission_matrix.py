"""QA-2 Q203, stub leg: the permission matrix, answered by the examples stub (FR-ID-004, FR-ID-030).

Every case of `build_cases` (see `test_permission_matrix_gen.py` for its contract) is sent to the
stub with the case's `x-kroker-example`. An allowed case answers 2xx; a refused one answers the
status its expectation names (403 for a role without the permission, 401 for anonymous). Every
operation without `x-kroker-public` declares 401 with an example. The live leg (the same cases with
each principal's token) is Q207 and runs against the stack.

Red until `tests/schemathesis/permission_matrix.py` exists."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.contracts.bundle import bundle, root_for
from tests.schemathesis.permission_matrix import build_cases
from tests.schemathesis.stub_server import build_table, route

pytestmark = pytest.mark.contract

PLANES = ("control-plane", "data-plane", "ingest")
ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "api" / "examples"
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})


@pytest.fixture(scope="module")
def documents(tmp_path_factory) -> dict[str, dict[str, Any]]:
    directory = tmp_path_factory.mktemp("bundles")
    loaded = {}
    for plane in PLANES:
        output = directory / f"{plane}.yaml"
        bundle(root_for(plane), output)
        loaded[plane] = yaml.safe_load(output.read_text(encoding="utf-8"))
    return loaded


@pytest.fixture(scope="module")
def tables(documents) -> dict[str, Any]:
    return {plane: build_table(documents[plane], EXAMPLES / plane) for plane in PLANES}


@pytest.fixture(scope="module")
def cases(documents) -> list[Any]:
    oracle = yaml.safe_load((ROOT / "api" / "permissions.yaml").read_text(encoding="utf-8"))
    gateway = yaml.safe_load(
        (ROOT / "api" / "agent-gateway" / "roles.yaml").read_text(encoding="utf-8")
    )
    return build_cases(documents, oracle, gateway)


def test_every_case_is_answered_as_its_expectation_names(cases, tables):
    for case in cases:
        table = tables[case.plane]
        # The request line: method in upper case, path under the document's server path.
        reply = route(table, case.method.upper(), table.server_path + case.path, case.example)
        if case.expected == "allowed":
            # The ok answer is the operation's success answer: 2xx, or a 3xx redirect where the
            # operation's success is one (identity_startLogin answers 302).
            assert reply.status < 400, f"{case.operation_id} as {case.principal}: {reply.status}"
        else:
            assert reply.status == int(case.expected), (
                f"{case.operation_id} as {case.principal}: {reply.status}, expected {case.expected}"
            )


def test_anonymous_column_declares_401_with_an_example_unless_public(documents):
    for plane, document in documents.items():
        for path, item in (document.get("paths") or {}).items():
            for method, operation in item.items():
                if method not in METHODS or not isinstance(operation, dict):
                    continue
                if operation.get("x-kroker-public"):
                    continue
                op_id = operation.get("operationId", f"{method} {path}")
                response = (operation.get("responses") or {}).get("401")
                assert response is not None, f"{plane}: {op_id} declares no 401"
                assert response.get("content") or response.get("$ref"), (
                    f"{plane}: {op_id} 401 has no body example"
                )


def test_the_stub_serves_the_example_case_each_expectation_names(cases):
    """A case names an example that exists for its operation: the stub cannot answer
    an unknown case."""
    examples = {p.stem for p in EXAMPLES.rglob("*.yaml")}
    for case in cases:
        # `ok` is always served: the stub requires an ok example per operation and synthesizes one
        # for a bodyless 204 success (stub_server.build_table), which has no .ok.yaml file.
        if case.example is None or case.example == "ok":
            continue
        stem = f"{case.operation_id}.{case.example}"
        assert any(name == stem for name in examples), (
            f"{case.operation_id}: no example for case {case.example!r}"
        )


def test_as_id_01(cases, tables):  # clause: AS-ID-01
    """AS-ID-01, the scenario the map names: an anonymous browser opening any operation gets 401 —
    the anonymous column of the matrix, run against the stub (public operations answer success)."""
    anonymous = [case for case in cases if case.principal == "anonymous"]
    assert anonymous, "the matrix has no anonymous column"
    for case in anonymous:
        table = tables[case.plane]
        reply = route(table, case.method.upper(), table.server_path + case.path, case.example)
        if case.expected == "allowed":  # x-kroker-public: no authentication to refuse
            assert reply.status < 400, f"{case.operation_id}: public answered {reply.status}"
        else:
            assert reply.status == 401, f"{case.operation_id} anonymous: {reply.status}"
