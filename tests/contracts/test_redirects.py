"""The toolchain's redirects, through the validator, the generator and the stub (B).

Pins what the contract `.workspace/tmp/2026-11-29-p7-redirects-contract.md` says of examples that
carry response headers (D2, D4), of an operation whose success is a 3xx (D3, D5, D6), and of the
two servers that serve them (D5, D6). Each row writes its own fixture under `tmp_path` (D12) and
reads the tree only through the modules' own names. The rows are R01 to R17: R01 `resolve_status`;
R02 the reader of headers; R03 to R08 the validator; R09 to R12 the MSW generator; R13 to R17 the
stub. Every row fails on today's tree (D11). The chaos twin, `test_redirects_chaos.py`, is
qa-chaos's and imports what this file shares.
"""

import http.client
import importlib
import json
import re
import shutil
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

import scripts.contracts.validate_examples as ve
from scripts.contracts.codegen_common import CodegenError

COOKIE = "kroker_session=synthetic; Path=/; HttpOnly; Secure; SameSite=Lax"
START_URL = "https://idp.example/authorize?client_id=c1&state=s1"
OPERATION_COMMENT = re.compile(r"^// [A-Za-z0-9_]+ — ")
IT_CALL = re.compile(r"\bit\(")
QUOTED_SLASH = re.compile(r"[\"'`]/[\"'`]")


def _gen() -> ModuleType:
    return importlib.import_module("scripts.contracts.gen_msw")


def _mod() -> ModuleType:
    return importlib.import_module("tests.schemathesis.stub_server")


def _location() -> dict[str, Any]:
    return {
        "description": "where",
        "required": True,
        "schema": {"type": "string", "format": "uri-reference"},
    }


def _problem() -> dict[str, Any]:
    media = {"application/problem+json": {"schema": {"type": "object"}}}
    return {"description": "problem", "content": media}


def _redirect() -> dict[str, Any]:
    return {"description": "redirect", "headers": {"Location": _location()}}


def _get(operation_id: str, responses: dict[str, Any]) -> dict[str, Any]:
    return {"get": {"operationId": operation_id, "responses": responses}}


def _login() -> dict[str, Any]:
    return _get("startLogin", {"302": _redirect(), "400": _problem()})


def _callback() -> dict[str, Any]:
    return _get("completeLogin", {"302": _redirect(), "400": _problem(), "403": _problem()})


def _things() -> dict[str, Any]:
    listed = {
        "description": "list",
        "content": {"application/json": {"schema": {"type": "object"}}},
    }
    return _get("listThings", {"200": listed, "204": {"description": "none"}})


def _both() -> dict[str, Any]:
    listed = {
        "description": "list",
        "content": {"application/json": {"schema": {"type": "object"}}},
    }
    listed["headers"] = {"ETag": {"schema": {"type": "string"}}}
    return _get("bothWays", {"200": listed, "302": _redirect()})


def _spin() -> dict[str, Any]:
    return _get("twoRedirects", {"301": _redirect(), "302": _redirect()})


def _document(paths: dict[str, Any]) -> dict[str, Any]:
    return {
        "openapi": "3.1.0",
        "info": {"title": "fixture", "version": "1"},
        "servers": [{"url": "/fixture/v1"}],
        "paths": paths,
    }


def _doc_v() -> dict[str, Any]:
    """Document V: all five operations, for the validator (D12)."""
    paths = {
        "/login": _login(),
        "/callback": _callback(),
        "/things": _things(),
        "/both": _both(),
        "/spin": _spin(),
    }
    return _document(paths)


def _doc_g() -> dict[str, Any]:
    """Document G: the three operations with an `ok` case the generator and the stub need (D12)."""
    return _document({"/login": _login(), "/callback": _callback(), "/both": _both()})


def _body(summary: str, value: Any, headers: Mapping[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"summary": summary}
    if headers is not None:
        body["headers"] = dict(headers)
    body["value"] = value
    return body


def _files_v() -> dict[str, dict[str, Any]]:
    """Document V's examples, by `<operationId>.<case>` (D12)."""
    return {
        "startLogin.ok": _body("Provider redirect", None, {"Location": START_URL}),
        "startLogin.bad-400": _body(
            "Return target refused", {"status": 400, "code": "bad_return_to"}
        ),
        "completeLogin.ok": _body(
            "Console redirect", None, {"Location": "/", "Set-Cookie": COOKIE}
        ),
        "completeLogin.bad-400": _body("No code", {"status": 400, "code": "no_code"}),
        "completeLogin.refused-403": _body("Refused", {"status": 403, "code": "provider_refused"}),
        "listThings.list-200": _body("The list", {"things": [1]}),
        "listThings.none-204": _body("No content", None),
        "bothWays.ok": _body("The list", {"things": []}),
        "bothWays.redirect-302": _body("Redirect", None, {"Location": "/elsewhere"}),
        "twoRedirects.moved-301": _body("Moved", None, {"Location": "/a"}),
        "twoRedirects.found-302": _body("Found", None, {"Location": "/b"}),
    }


def _files_g() -> dict[str, dict[str, Any]]:
    """Document G's examples: the seven of its three operations (D12)."""
    left_out = ("listThings", "twoRedirects")
    return {stem: body for stem, body in _files_v().items() if not stem.startswith(left_out)}


def _write(root: Path, files: Mapping[str, Mapping[str, Any]]) -> Path:
    """The examples of `files` under `root/control-plane/identity/`; returns `root`."""
    directory = root / "control-plane" / "identity"
    directory.mkdir(parents=True, exist_ok=True)
    for stem, body in files.items():
        text = yaml.safe_dump(dict(body), sort_keys=False)
        (directory / f"{stem}.yaml").write_text(text, encoding="utf-8")
    return root


def _copy(source: Path, target: Path) -> Path:
    """A copy of an examples root under `target`, for one row's change alone."""
    shutil.copytree(source, target)
    return target


def _file(root: Path, stem: str) -> Path:
    return root / "control-plane" / "identity" / f"{stem}.yaml"


def _rewrite(path: Path, body: Mapping[str, Any]) -> None:
    path.write_text(yaml.safe_dump(dict(body), sort_keys=False), encoding="utf-8")


def _example(root: Path, stem: str) -> ve.Example:
    name = ve.split_example_name(stem)
    assert name is not None, f"{stem} is not an operationId.case name"
    return ve.Example(_file(root, stem), *name)


def _headers(example: ve.Example) -> dict[str, str]:
    reader = getattr(ve, "read_headers", None)
    assert reader is not None, "the validator has no read_headers: no example's headers are read"
    found: dict[str, str] = reader(example)
    return found


def _findings(root: Path) -> list[ve.Finding]:
    return ve.validate_examples(_doc_v(), root / "control-plane")


def _on(findings: list[ve.Finding], path: Path) -> list[ve.Finding]:
    return [finding for finding in findings if finding.path == path]


def _listed(findings: list[ve.Finding]) -> str:
    return "; ".join(str(finding) for finding in findings) or "(no finding)"


def _api(tmp_path: Path) -> Path:
    """The generator's API directory: Document G, and an empty data plane (D12)."""
    api = tmp_path / "api"
    for plane, document in (
        ("control-plane", _doc_g()),
        ("data-plane", {"openapi": "3.1.0", "info": {"title": "t", "version": "1"}, "paths": {}}),
    ):
        (api / plane).mkdir(parents=True, exist_ok=True)
        text = yaml.safe_dump(document, sort_keys=False)
        (api / plane / "openapi.yaml").write_text(text, encoding="utf-8")
    return api


def _generated(tmp_path: Path, root: Path) -> dict[str, str]:
    """The two files `generate_msw` writes under `tmp_path/msw`, by their names."""
    output = tmp_path / "msw"
    _gen().generate_msw(output, _api(tmp_path), root)
    found: dict[str, str] = {}
    for key, name in (("handlers", "handlers.ts"), ("coverage", "coverage.test.ts")):
        path = output / "msw" / name
        assert path.is_file(), f"generate_msw wrote no {name} under {output}"
        found[key] = path.read_text(encoding="utf-8")
    return found


def _handler_block(text: str, operation_id: str) -> str:
    """From the operation's comment line in handlers.ts to the next operation's, or the end."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(f"// {operation_id} — ")]
    assert starts, f"handlers.ts has no comment line for {operation_id}"
    start = starts[0]
    end = next(
        (i for i in range(start + 1, len(lines)) if OPERATION_COMMENT.match(lines[i])),
        len(lines),
    )
    return "\n".join(lines[start:end])


def _coverage_block(text: str, operation_id: str) -> str:
    """From the `it(` that holds the operation's id to the next `it(`, or the end."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if IT_CALL.search(line) and operation_id in line]
    assert starts, f"coverage.test.ts has no it( that names {operation_id}"
    start = starts[0]
    end = next(
        (i for i in range(start + 1, len(lines)) if IT_CALL.search(lines[i])),
        len(lines),
    )
    return "\n".join(lines[start:end])


def _table(tmp_path: Path) -> Any:
    root = _write(tmp_path / "g", _files_g())
    return _mod().build_table(_doc_g(), root / "control-plane")


def _reply_headers(reply: Any) -> dict[str, str]:
    found = getattr(reply, "headers", None)
    assert found is not None, "the stub's Reply carries no headers: a reply's headers are not sent"
    return dict(found)


def _request(port: int, method: str, path: str, headers: dict[str, str] | None = None) -> Any:
    """One request over a real socket: (status, headers with lower-cased names, body)."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, path, body=b"", headers=headers or {})
        response = connection.getresponse()
        found = {name.lower(): value for name, value in response.getheaders()}
        return response.status, found, response.read()
    finally:
        connection.close()


# R01 — D3: resolve_status: an operation with no 2xx and one 3xx resolves `ok` to that 3xx; a 2xx
# operation keeps its 2xx and a named redirect resolves to its 3xx; two 3xx and no 2xx refuse `ok`.
def test_r01_resolve_status_takes_a_single_3xx_as_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ops = {op.operation_id: op.node for op in ve.iter_operations(_doc_v())}
    assert ve.resolve_status("ok", ops["startLogin"]) == "302"
    assert ve.resolve_status("ok", ops["completeLogin"]) == "302"
    assert ve.resolve_status("ok", ops["bothWays"]) == "200"
    assert ve.resolve_status("redirect-302", ops["bothWays"]) == "302"
    with pytest.raises(ve.ExampleError):
        ve.resolve_status("ok", ops["twoRedirects"])


# R02 — D2, point 1: the reader of an example's headers gives the headers the files hold, and {}
# for a file that carries none.
def test_r02_the_reader_gives_each_examples_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _write(tmp_path / "base", _files_v())
    assert _headers(_example(root, "startLogin.ok")) == {"Location": START_URL}
    assert _headers(_example(root, "completeLogin.ok")) == {"Location": "/", "Set-Cookie": COOKIE}
    assert _headers(_example(root, "startLogin.bad-400")) == {}


# R03 — D4: a header the body-less response declares and its example lacks is an error on the
# file, naming the header; it is the only finding.
def test_r03_a_declared_header_missing_from_a_bodyless_example_is_a_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _write(tmp_path / "base", _files_v())
    root = _copy(base, tmp_path / "r03")
    _rewrite(_file(root, "startLogin.ok"), {"summary": "Provider redirect", "value": None})
    findings = _findings(root)
    assert len(findings) == 1, f"the findings are: {_listed(findings)}"
    assert findings[0].path == _file(root, "startLogin.ok"), _listed(findings)
    assert "Location" in findings[0].message, _listed(findings)


# R04 — D4: a declared header is validated against its Header Object's schema; `format` stays an
# annotation.
def test_r04_a_declared_header_is_validated_and_its_format_is_an_annotation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _write(tmp_path / "base", _files_v())
    path_of = _file(base, "startLogin.ok")
    root = _copy(base, tmp_path / "r04a")
    _rewrite(
        _file(root, "startLogin.ok"), {"summary": "x", "headers": {"Location": 5}, "value": None}
    )
    on_file = _on(_findings(root), _file(root, "startLogin.ok"))
    assert len(on_file) == 1, f"the findings on the file are: {_listed(on_file)}"
    assert "Location" in on_file[0].message, _listed(on_file)
    root = _copy(base, tmp_path / "r04b")
    text = "not a uri at all"
    _rewrite(
        _file(root, "startLogin.ok"), {"summary": "x", "headers": {"Location": text}, "value": None}
    )
    assert _on(_findings(root), _file(root, "startLogin.ok")) == [], path_of


# R05 — D2: `headers` is a mapping of strings: a non-mapping names `headers`; a non-string under an
# undeclared name names that name; without `value` the file is refused.
def test_r05_headers_is_a_mapping_of_strings_and_value_is_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _write(tmp_path / "base", _files_v())
    root = _copy(base, tmp_path / "r05a")
    _rewrite(_file(root, "startLogin.ok"), {"summary": "x", "headers": [1, 2], "value": None})
    on_file = _on(_findings(root), _file(root, "startLogin.ok"))
    assert any("headers" in finding.message for finding in on_file), _listed(on_file)
    root = _copy(base, tmp_path / "r05b")
    _rewrite(
        _file(root, "startLogin.ok"), {"summary": "x", "headers": {"X-Count": 5}, "value": None}
    )
    on_file = _on(_findings(root), _file(root, "startLogin.ok"))
    assert any("X-Count" in finding.message for finding in on_file), _listed(on_file)
    root = _copy(base, tmp_path / "r05c")
    _rewrite(_file(root, "startLogin.ok"), {"summary": "x", "headers": {"Location": START_URL}})
    on_file = _on(_findings(root), _file(root, "startLogin.ok"))
    assert any("value" in finding.message for finding in on_file), _listed(on_file)


# R06 — D4, F-B-3: an undeclared header is admitted and not validated; an `x-` extension at the top
# level is admitted beside the keys.
def test_r06_an_undeclared_header_is_admitted_and_not_validated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _write(tmp_path / "base", _files_v())
    callback = _file(base, "completeLogin.ok")
    assert _on(_findings(base), callback) == [], _listed(_on(_findings(base), callback))
    root = _copy(base, tmp_path / "r06")
    extra = {"summary": "x", "headers": {"Location": START_URL}, "value": None, "x-b-extra": 1}
    _rewrite(_file(root, "startLogin.ok"), extra)
    on_file = _on(_findings(root), _file(root, "startLogin.ok"))
    assert on_file == [], _listed(on_file)


# R07 — D2: an unknown top-level key is refused: exactly one finding, on that file, naming it.
def test_r07_an_unknown_top_level_key_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _write(tmp_path / "base", _files_v())
    root = _copy(base, tmp_path / "r07")
    bogus = {"summary": "x", "headers": {"Location": START_URL}, "value": None, "bogus": 1}
    _rewrite(_file(root, "startLogin.ok"), bogus)
    findings = _findings(root)
    assert len(findings) == 1, f"the findings are: {_listed(findings)}"
    assert findings[0].path == _file(root, "startLogin.ok"), _listed(findings)
    assert "bogus" in findings[0].message, _listed(findings)


# R08 — D4, F-B-11: `headers` on an example of a response with content is validated when declared,
# admitted when undeclared, and never required.
def test_r08_headers_on_a_response_with_content_are_validated_when_declared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _write(tmp_path / "base", _files_v())
    ok = _file(base, "bothWays.ok")
    root = _copy(base, tmp_path / "r08a")
    _rewrite(
        _file(root, "bothWays.ok"),
        {"summary": "x", "headers": {"ETag": 5}, "value": {"things": []}},
    )
    on_file = _on(_findings(root), _file(root, "bothWays.ok"))
    assert len(on_file) == 1, f"the findings on the file are: {_listed(on_file)}"
    assert "ETag" in on_file[0].message, _listed(on_file)
    root = _copy(base, tmp_path / "r08b")
    _rewrite(
        _file(root, "bothWays.ok"),
        {"summary": "x", "headers": {"X-Extra": "v"}, "value": {"things": []}},
    )
    assert _on(_findings(root), _file(root, "bothWays.ok")) == [], ok
    assert _on(_findings(base), ok) == [], _listed(_on(_findings(base), ok))


# R09 — D5: the generator keeps a case's headers: the block of each operation holds its status, its
# Location, and the cookie of completeLogin.
def test_r09_the_generator_keeps_a_cases_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _write(tmp_path / "g", _files_g())
    generated = _generated(tmp_path, root)
    start = _handler_block(generated["handlers"], "startLogin")
    assert "status: 302" in start, start
    assert START_URL in start, start
    complete = _handler_block(generated["handlers"], "completeLogin")
    assert "status: 302" in complete, complete
    assert QUOTED_SLASH.search(complete), complete
    assert COOKIE in complete, complete
    both = _handler_block(generated["handlers"], "bothWays")
    assert "redirect-302" in both and "status: 302" in both, both
    assert "/elsewhere" in both, both


# R10 — D5: a case without headers is answered exactly as today: its case line is the one
# `handlers_source` emits (codegen_msw.py:133), and it holds no `headers`.
def test_r10_a_case_without_headers_is_emitted_as_today(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _write(tmp_path / "g", _files_g())
    lines = _generated(tmp_path, root)["handlers"].splitlines()
    cases = (
        ("bad-400", 400, {"status": 400, "code": "no_code"}),
        ("refused-403", 403, {"status": 403, "code": "provider_refused"}),
    )
    for name, status, value in cases:
        body = json.dumps(value, ensure_ascii=False, default=str)
        expected = f"      '{name}': {{ status: {status}, body: {body} }},"
        assert expected in lines, f"no line {expected!r} in handlers.ts"
        assert "headers" not in expected
    ok = "      'ok': { status: 200, body: {\"things\": []} },"
    assert ok in lines, f"no line {ok!r} in handlers.ts"


# R11 — D5, F-B-4: the coverage test calls a 3xx `ok` with `redirect: 'manual'` and asserts its
# status and Location; a 200 `ok` with a 3xx case gets neither.
def test_r11_the_coverage_test_follows_a_redirect_manually(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _write(tmp_path / "g", _files_g())
    coverage = _generated(tmp_path, root)["coverage"]
    start = _coverage_block(coverage, "startLogin")
    assert "redirect: 'manual'" in start, start
    assert re.search(r"\b302\b", start), start
    assert START_URL in start, start
    complete = _coverage_block(coverage, "completeLogin")
    assert "redirect: 'manual'" in complete, complete
    assert re.search(r"\b302\b", complete), complete
    assert QUOTED_SLASH.search(complete), complete
    both = _coverage_block(coverage, "bothWays")
    assert "redirect: 'manual'" not in both, both
    assert "/elsewhere" not in both, both


# R12 — D5, c1: the generator's `ok` requirement stands: without startLogin's ok it refuses.
def test_r12_the_generator_still_requires_an_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _copy(_write(tmp_path / "g", _files_g()), tmp_path / "no-ok")
    _file(root, "startLogin.ok").unlink()
    with pytest.raises(CodegenError, match=r"operation startLogin has no ok example"):
        _gen().generate_msw(tmp_path / "msw", _api(tmp_path), root)


# R13 — D6: the stub carries a case's headers: GET /login answers 302 with Location and no media
# type; GET /callback answers 302 with Location and the cookie.
def test_r13_the_stub_carries_a_cases_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = _table(tmp_path)
    reply = _mod().route(table, "GET", "/fixture/v1/login")
    assert reply.status == 302, reply
    assert reply.media_type is None, reply
    assert reply.body == b"", reply
    assert _reply_headers(reply) == {"Location": START_URL}
    reply = _mod().route(table, "GET", "/fixture/v1/callback")
    assert reply.status == 302, reply
    assert _reply_headers(reply) == {"Location": "/", "Set-Cookie": COOKIE}


# R14 — D6: a body-less reply sends no body and no content type, and its headers.
def test_r14_a_bodyless_reply_carries_its_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = _table(tmp_path)
    reply = _mod().route(table, "GET", "/fixture/v1/both", "redirect-302")
    assert reply.status == 302, reply
    assert reply.media_type is None, reply
    assert reply.body == b"", reply
    assert _reply_headers(reply) == {"Location": "/elsewhere"}


# R15 — D6: a case without headers is answered exactly as today, field by field.
def test_r15_a_case_without_headers_is_answered_as_today(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = _table(tmp_path)
    reply = _mod().route(table, "GET", "/fixture/v1/callback", "bad-400")
    assert reply.status == 400, reply
    assert reply.media_type == "application/problem+json", reply
    assert reply.body == b'{"status": 400, "code": "no_code"}', reply
    assert reply.allow is None, reply
    assert not _reply_headers(reply), reply
    reply = _mod().route(table, "GET", "/fixture/v1/both")
    assert reply.status == 200, reply
    assert reply.media_type == "application/json", reply
    assert reply.body == b'{"things": []}', reply
    assert reply.allow is None, reply
    assert not _reply_headers(reply), reply


# R16 — D6: the stub's refusals stand, `ok` among them: without startLogin's ok it refuses.
def test_r16_the_stub_still_requires_an_ok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _copy(_write(tmp_path / "g", _files_g()), tmp_path / "no-ok")
    _file(root, "startLogin.ok").unlink()
    with pytest.raises(_mod().StubError, match=r"operation startLogin has no ok example"):
        _mod().build_table(_doc_g(), root / "control-plane")


# R17 — D6: over a real socket, the stub sends the headers of a body-less reply and of a case
# named by its header; it sends no content type with a body-less reply.
def test_r17_the_stub_sends_the_headers_over_a_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub = _mod().start_stub(_table(tmp_path))
    try:
        status, headers, body = _request(stub.port, "GET", "/fixture/v1/login")
        assert status == 302, status
        assert headers["location"] == START_URL, headers
        assert "content-type" not in headers, headers
        assert body == b"", body
        status, headers, _ = _request(
            stub.port, "GET", "/fixture/v1/both", {"x-kroker-example": "redirect-302"}
        )
        assert status == 302, status
        assert headers["location"] == "/elsewhere", headers
    finally:
        stub.close()
