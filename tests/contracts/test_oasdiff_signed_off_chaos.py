"""027 T407 part 3 (CR-P3-04 §4(i)): the breaking-change gate tolerates one signed-off finding.

Contract: .workspace/tmp/be4/t407c/contract.md item 2. The one tolerated finding is rule
`api-security-anonymous-access-removed` on POST /bootstrap/owner. Any other finding still fails the
gate: the same rule on another path, on another method of that path, or on a look-alike path, and
any other rule on that operation, alone or beside the signed-off one.

The rows run `scripts/contracts/oasdiff.py`'s `main()` in breaking mode (the base is tagged) against
the pinned oasdiff binary from `.cache/oasdiff`, on a control-plane document of two or three
operations. Documents are written by the test, never the tree's. The rows that keep the gate closed
pass today; the row for the signed-off finding alone is RED until the tolerance exists.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.contracts.test_oasdiff import DOCUMENT, TAG, mod, repo

SECURITY = {"sessionCookie": {"type": "apiKey", "in": "cookie", "name": "kroker_session"}}
ANON_RULE = "api-security-anonymous-access-removed"
ROUTE = "/bootstrap/owner"
ALL_PLANES = ("control-plane", "data-plane", "ingest")


def _op(op_id: str, *, anonymous: bool, status: str = "201", body: bool = False) -> dict:
    operation: dict[str, Any] = {
        "operationId": op_id,
        "security": [] if anonymous else [{"sessionCookie": []}],
        "responses": {status: {"description": "answer"}},
    }
    if body:
        operation["requestBody"] = {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["note"],
                        "properties": {"note": {"type": "string"}},
                    }
                }
            },  # fmt: skip
        }
    return operation


# (path, method) -> operation. The base: every operation is anonymous.
BASE: dict[tuple[str, str], dict] = {
    (ROUTE, "post"): _op("identity_bootstrapOwner", anonymous=True),
    (ROUTE, "get"): _op("identity_getBootstrap", anonymous=True, status="200"),
    ("/other", "post"): _op("other_op", anonymous=True),
    ("/bootstrap/owners", "post"): _op("lookalike_op", anonymous=True),
}


def _document(paths: dict[tuple[str, str], dict]) -> str:
    grouped: dict[str, dict] = {}
    for (route, method), operation in paths.items():
        grouped.setdefault(route, {})[method] = operation
    return yaml.safe_dump(
        {
            "openapi": "3.1.0",
            "info": {"title": "control plane", "version": "1"},
            "components": {"securitySchemes": SECURITY},
            "paths": grouped,
        },
        sort_keys=False,
    )


def _head(**changes: dict) -> dict[tuple[str, str], dict]:
    """The base with the given (path, method) operations replaced."""
    paths = copy.deepcopy(BASE)
    for key, operation in changes.items():
        route, method = key.split("__")
        paths[(route, method)] = operation
    return paths


def _gate(tmp_path: Path, tool: Path, head: dict, capsys) -> tuple[int, str]:
    root = repo(tmp_path, {DOCUMENT: _document(BASE)}, tag=TAG)
    (root / DOCUMENT).write_text(_document(head), encoding="utf-8")
    status = mod().main(["control-plane"], root=root, tool=tool)
    return status, capsys.readouterr().err


def _gate_planes(
    tmp_path: Path, tool: Path, capsys, heads: dict[str, dict], planes: tuple[str, ...]
) -> tuple[int, str]:
    """The gate over `planes`: every plane's base is BASE, and a plane in `heads` changes to it.

    `_gate` above is the control plane alone, the form the first rows use; this one is for the
    rows that name another plane, so the document of that plane is in the base commit too.
    """
    files = {f"api/{plane}/openapi.yaml": _document(BASE) for plane in ALL_PLANES}
    root = repo(tmp_path, files, tag=TAG)
    for plane, head in heads.items():
        (root / f"api/{plane}/openapi.yaml").write_text(_document(head), encoding="utf-8")
    status = mod().main(list(planes), root=root, tool=tool)
    return status, capsys.readouterr().err


@pytest.fixture(scope="module")
def tool() -> Path:
    return mod().binary()


def test_g00_an_unchanged_document_passes_the_gate(tmp_path, tool, capsys):
    status, err = _gate(tmp_path, tool, BASE, capsys)
    assert status == 0, err


def test_g01_the_signed_off_finding_alone_passes_the_gate(tmp_path, tool, capsys):
    head = _head(**{f"{ROUTE}__post": _op("identity_bootstrapOwner", anonymous=False)})
    status, err = _gate(tmp_path, tool, head, capsys)
    assert status == 0, f"the signed-off finding failed the gate (exit {status}):\n{err}"


def test_g02_the_signed_off_finding_with_a_removed_success_status_fails(tmp_path, tool, capsys):
    head = _head(**{
        f"{ROUTE}__post": _op("identity_bootstrapOwner", anonymous=False, status="409"),
    })  # fmt: skip
    status, err = _gate(tmp_path, tool, head, capsys)
    assert status == 1, f"exit {status}; expected the gate to stay closed:\n{err}"
    assert "response-success-status-removed" in err, err


def test_g03_the_signed_off_finding_with_a_required_body_fails(tmp_path, tool, capsys):
    head = _head(**{
        f"{ROUTE}__post": _op("identity_bootstrapOwner", anonymous=False, body=True),
    })  # fmt: skip
    status, err = _gate(tmp_path, tool, head, capsys)
    assert status == 1, f"exit {status}; expected the gate to stay closed:\n{err}"
    assert "request-body-added-required" in err, err


def test_g04_the_signed_off_finding_beside_the_same_rule_on_another_path_fails(
    tmp_path, tool, capsys
):
    head = _head(**{
        f"{ROUTE}__post": _op("identity_bootstrapOwner", anonymous=False),
        "/other__post": _op("other_op", anonymous=False),
    })  # fmt: skip
    status, err = _gate(tmp_path, tool, head, capsys)
    assert status == 1, f"exit {status}; the other path's finding was tolerated:\n{err}"
    assert "POST /other" in err, err


def test_g05_the_same_rule_on_another_path_alone_fails(tmp_path, tool, capsys):
    head = _head(**{"/other__post": _op("other_op", anonymous=False)})
    status, err = _gate(tmp_path, tool, head, capsys)
    assert status == 1, f"exit {status}; the same rule on /other was tolerated:\n{err}"
    assert ANON_RULE in err and "POST /other" in err, err


def test_g06_the_same_rule_on_another_method_of_the_route_alone_fails(tmp_path, tool, capsys):
    head = _head(**{f"{ROUTE}__get": _op("identity_getBootstrap", anonymous=False, status="200")})
    status, err = _gate(tmp_path, tool, head, capsys)
    assert status == 1, f"exit {status}; the same rule on GET was tolerated:\n{err}"
    assert ANON_RULE in err and "GET /bootstrap/owner" in err, err


def test_g07_the_same_rule_on_a_look_alike_path_alone_fails(tmp_path, tool, capsys):
    head = _head(**{"/bootstrap/owners__post": _op("lookalike_op", anonymous=False)})
    status, err = _gate(tmp_path, tool, head, capsys)
    assert status == 1, f"exit {status}; the same rule on /bootstrap/owners was tolerated:\n{err}"
    assert "POST /bootstrap/owners" in err, err


def test_g08_the_signed_off_finding_with_a_second_same_rule_finding_fails(tmp_path, tool, capsys):
    head = _head(**{
        f"{ROUTE}__post": _op("identity_bootstrapOwner", anonymous=False),
        "/bootstrap/owners__post": _op("lookalike_op", anonymous=False),
    })  # fmt: skip
    status, err = _gate(tmp_path, tool, head, capsys)
    assert status == 1, f"exit {status}; the look-alike's finding was tolerated:\n{err}"
    assert "POST /bootstrap/owners" in err, err


def _signed_off_head() -> dict:
    return _head(**{f"{ROUTE}__post": _op("identity_bootstrapOwner", anonymous=False)})


def _same_finding_head() -> dict:
    """The signed-off change on a plane other than the control plane (same rule, method, path)."""
    return _head(**{f"{ROUTE}__post": _op("identity_bootstrapOwner", anonymous=False)})


def test_g09_the_signed_off_change_on_the_data_plane_fails(tmp_path, tool, capsys):
    status, err = _gate_planes(
        tmp_path, tool, capsys, {"data-plane": _same_finding_head()}, ("data-plane",)
    )
    assert status == 1, f"exit {status}; the data plane's copy was tolerated:\n{err}"
    assert ANON_RULE in err and "POST /bootstrap/owner" in err, err


def test_g10_the_signed_off_change_on_the_ingest_fails(tmp_path, tool, capsys):
    status, err = _gate_planes(
        tmp_path, tool, capsys, {"ingest": _same_finding_head()}, ("ingest",)
    )
    assert status == 1, f"exit {status}; the ingest copy was tolerated:\n{err}"
    assert ANON_RULE in err and "POST /bootstrap/owner" in err, err


def test_g11_the_control_plane_change_beside_the_same_change_on_the_data_plane_fails(
    tmp_path, tool, capsys
):
    status, err = _gate_planes(
        tmp_path,
        tool,
        capsys,
        {"control-plane": _signed_off_head(), "data-plane": _same_finding_head()},
        ("control-plane", "data-plane"),
    )
    assert status == 1, f"exit {status}; the data plane's finding rode the control plane's:\n{err}"
    assert "data-plane" in err, err


def test_g12_the_signed_off_change_alone_on_the_control_plane_passes_with_other_planes(
    tmp_path, tool, capsys
):
    status, err = _gate_planes(
        tmp_path,
        tool,
        capsys,
        {"control-plane": _signed_off_head()},
        ("control-plane", "data-plane", "ingest"),
    )
    assert status == 0, (
        f"exit {status}; the signed-off change failed beside unchanged planes:\n{err}"
    )
