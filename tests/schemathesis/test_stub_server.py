"""P7 examples stub (T026): the happy-path tests of `tests/schemathesis/stub_server.py`.

Every test reaches the stub through `mod()`, so each fails on its own until it
exists. The fixture is a small API (`fixtures/openapi.yaml`) with one example
per response, under `fixtures/examples/widgets/`.
"""

import http.client
import importlib
import json
import socket
from pathlib import Path

import pytest
import yaml

from scripts.contracts.validate_examples import validate_examples

FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLES = FIXTURES / "examples"
WIDGETS = "/fixture/v1/widgets"
ITEM = "/fixture/v1/widgets/abc"
TABLE = [
    (
        "listWidgets",
        "GET",
        "/widgets",
        [("ok", 200, "application/json"), ("problem-401", 401, "application/problem+json")],
    ),
    (
        "createWidget",
        "POST",
        "/widgets",
        [
            ("ok", 201, "application/json"),
            ("problem-400", 400, "application/problem+json"),
            ("problem-409", 409, "application/problem+json"),
        ],
    ),
    (
        "getWidget",
        "GET",
        "/widgets/{widget_id}",
        [("ok", 200, "application/json"), ("problem-404", 404, "application/problem+json")],
    ),
    ("deleteWidget", "DELETE", "/widgets/{widget_id}", [("ok", 204, None)]),
    (
        "updateWidget",
        "PATCH",
        "/widgets/{widget_id}",
        [
            ("ok", 200, "application/json"),
            ("problem-404", 404, "application/problem+json"),
            ("problem-412", 412, "application/problem+json"),
        ],
    ),
]


def mod():
    return importlib.import_module("tests.schemathesis.stub_server")


def document() -> dict:
    return yaml.safe_load((FIXTURES / "openapi.yaml").read_text(encoding="utf-8"))


def example(stem: str):
    """The `value` of one fixture example, e.g. `listWidgets.ok`."""
    text = (EXAMPLES / "widgets" / f"{stem}.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)["value"]


def encoded(value) -> bytes:
    return json.dumps(value).encode("utf-8")


def http_request(port, method, path, *, headers=None, body=b""):
    """One request over a real socket; returns (status, headers, body), header names lower-cased."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        found = {name.lower(): value for name, value in response.getheaders()}
        return response.status, found, response.read()
    finally:
        connection.close()


@pytest.fixture
def served():
    stub = mod().start_stub(mod().build_table(document(), EXAMPLES))
    try:
        yield stub
    finally:
        stub.close()


def write_examples(tmp_path: Path, *stems: str) -> Path:
    """Examples under `tmp_path/examples/things/<stem>.yaml`, each with the value 1."""
    directory = tmp_path / "examples" / "things"
    directory.mkdir(parents=True, exist_ok=True)
    for stem in stems:
        (directory / f"{stem}.yaml").write_text("value: 1\n", encoding="utf-8")
    return tmp_path / "examples"


def test_h01_the_fixture_table():
    table = mod().build_table(document(), EXAMPLES)
    assert table.server_path == "/fixture/v1"
    assert [
        (
            op.operation_id,
            op.method,
            op.template,
            [(a.name, a.status, a.media_type) for a in op.answers],
        )
        for op in table.operations
    ] == TABLE


def test_h02_a_document_with_no_server_has_an_empty_server_path():
    doc = document()
    del doc["servers"]
    assert mod().build_table(doc, EXAMPLES).server_path == ""


def test_h03_the_media_type_prefers_application_json_then_the_first_json_type(tmp_path):
    doc = {
        "openapi": "3.1.0",
        "info": {"title": "t", "version": "1"},
        "paths": {
            "/a": {
                "get": {
                    "operationId": "listA",
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "application/problem+json": {"schema": {}},
                                "application/json": {"schema": {}},
                                "text/plain": {"schema": {}},
                            },
                        }
                    },
                }
            },
            "/b": {
                "get": {
                    "operationId": "listB",
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "text/plain": {"schema": {}},
                                "application/vnd.x+json": {"schema": {}},
                            },
                        }
                    },
                }
            },
        },
    }
    table = mod().build_table(doc, write_examples(tmp_path, "listA.ok", "listB.ok"))
    assert [(op.operation_id, op.answers[0].media_type) for op in table.operations] == [
        ("listA", "application/json"),
        ("listB", "application/vnd.x+json"),
    ]


def test_h04_the_default_case_is_ok():
    table = mod().build_table(document(), EXAMPLES)
    reply = mod().route(table, "GET", WIDGETS)
    assert reply == mod().Reply(200, "application/json", encoded(example("listWidgets.ok")), None)


def test_h05_the_case_selects_an_answer():
    table = mod().build_table(document(), EXAMPLES)
    reply = mod().route(table, "GET", WIDGETS, "problem-401")
    assert reply == mod().Reply(
        401, "application/problem+json", encoded(example("listWidgets.problem-401")), None
    )


def test_h06_an_unknown_case_is_501_with_the_cases_in_table_order():
    table = mod().build_table(document(), EXAMPLES)
    reply = mod().route(table, "GET", WIDGETS, "nope")
    assert reply == mod().Reply(
        501, "application/json", encoded({"case": "nope", "cases": ["ok", "problem-401"]}), None
    )


def test_h07_a_case_is_taken_as_given_so_a_padded_or_empty_case_is_unknown():
    table = mod().build_table(document(), EXAMPLES)
    padded = mod().route(table, "GET", WIDGETS, " ok")
    empty = mod().route(table, "GET", WIDGETS, "")
    assert padded == mod().Reply(
        501, "application/json", encoded({"case": " ok", "cases": ["ok", "problem-401"]}), None
    )
    assert empty.status == 501
    assert json.loads(empty.body)["case"] == ""


def test_h08_a_path_without_the_server_path_is_404():
    table = mod().build_table(document(), EXAMPLES)
    expected = mod().Reply(404, "application/json", encoded({"code": "not_found"}), None)
    assert mod().route(table, "GET", "/widgets") == expected
    assert mod().route(table, "GET", "/fixture/v1") == expected


def test_h09_an_undeclared_method_is_405_with_allow_in_method_order():
    table = mod().build_table(document(), EXAMPLES)
    body = encoded({"code": "method_not_allowed"})
    assert mod().route(table, "DELETE", WIDGETS) == mod().Reply(
        405, "application/json", body, "GET, POST"
    )
    assert mod().route(table, "PUT", ITEM) == mod().Reply(
        405, "application/json", body, "GET, DELETE, PATCH"
    )


def test_h10_a_path_parameter_matches_any_non_empty_segment_only():
    table = mod().build_table(document(), EXAMPLES)
    reply = mod().route(table, "GET", ITEM)
    assert reply == mod().Reply(200, "application/json", encoded(example("getWidget.ok")), None)
    missing = mod().Reply(404, "application/json", encoded({"code": "not_found"}), None)
    assert mod().route(table, "GET", "/fixture/v1/widgets/") == missing
    assert mod().route(table, "GET", "/fixture/v1/widgets/a/b") == missing


def test_h11_a_response_without_content_is_answered_with_an_empty_body():
    table = mod().build_table(document(), EXAMPLES)
    expected = mod().Reply(204, None, b"", None)
    assert mod().route(table, "DELETE", ITEM) == expected
    assert mod().route(table, "DELETE", ITEM, "ok") == expected


def test_h12_base_url_is_the_origin_without_the_server_path(served):
    assert served.port > 0
    assert served.base_url == f"http://127.0.0.1:{served.port}"


def test_h13_each_operation_is_answered_with_its_ok_example(served):
    cases = [
        ("GET", WIDGETS, 200, "listWidgets.ok"),
        ("POST", WIDGETS, 201, "createWidget.ok"),
        ("GET", ITEM, 200, "getWidget.ok"),
        ("PATCH", ITEM, 200, "updateWidget.ok"),
    ]
    for method, path, status, stem in cases:
        reply_status, headers, body = http_request(served.port, method, path)
        assert (reply_status, headers["content-type"], body) == (
            status,
            "application/json",
            encoded(example(stem)),
        ), (method, path)
    reply_status, headers, body = http_request(served.port, "DELETE", ITEM)
    assert (reply_status, headers.get("content-type"), body) == (204, None, b"")


def test_h14_the_case_header_selects_an_example_over_the_socket(served):
    status, headers, body = http_request(
        served.port, "GET", WIDGETS, headers={"x-kroker-example": "problem-401"}
    )
    assert (status, headers["content-type"], body) == (
        401,
        "application/problem+json",
        encoded(example("listWidgets.problem-401")),
    )
    status, _, body = http_request(
        served.port, "GET", WIDGETS, headers={"x-kroker-example": "nope"}
    )
    assert (status, body) == (501, encoded({"case": "nope", "cases": ["ok", "problem-401"]}))


def test_h15_a_body_that_is_not_an_object_or_not_json_is_answered_with_ok(served):
    expected = encoded(example("createWidget.ok"))
    headers = {"Content-Type": "application/json"}
    for body in (b"[]", b"not json"):
        status, _, reply = http_request(served.port, "POST", WIDGETS, headers=headers, body=body)
        assert (status, reply) == (201, expected), body


def test_h16_an_undeclared_method_is_405_over_the_socket(served):
    status, headers, body = http_request(served.port, "DELETE", WIDGETS)
    assert (status, headers["allow"], body) == (
        405,
        "GET, POST",
        encoded({"code": "method_not_allowed"}),
    )


def test_h17_requests_records_method_and_path_without_the_query(served):
    http_request(served.port, "GET", WIDGETS + "?limit=2")
    http_request(served.port, "POST", WIDGETS)
    http_request(served.port, "GET", ITEM)
    assert served.requests() == (("GET", WIDGETS), ("POST", WIDGETS), ("GET", ITEM))


def test_h18_the_query_string_is_ignored(served):
    status, _, body = http_request(served.port, "GET", WIDGETS + "?limit=2&x=y")
    assert (status, body) == (200, encoded(example("listWidgets.ok")))


def test_h19_two_requests_share_one_connection(served):
    connection = http.client.HTTPConnection("127.0.0.1", served.port, timeout=10)
    try:
        connection.request("GET", WIDGETS)
        first = connection.getresponse()
        first.read()
        sock = connection.sock
        connection.request("GET", ITEM)
        second = connection.getresponse()
        second.read()
        assert (first.status, second.status) == (200, 200)
        assert connection.sock is sock
    finally:
        connection.close()


def test_h20_after_close_a_connection_is_refused(served):
    port = served.port
    served.close()
    with pytest.raises(ConnectionRefusedError):
        socket.create_connection(("127.0.0.1", port), timeout=10)


def test_h21_close_twice_does_nothing(served):
    served.close()
    served.close()


def test_h22_the_example_validator_has_no_finding_on_the_fixture():
    assert validate_examples(document(), EXAMPLES) == []


# ---- failure paths (qa-chaos) ----

import re
import threading
from contextlib import contextmanager

STUB_THREAD = "kroker-examples-stub"
CHUNKED_THEN_GET = (
    b"POST /fixture/v1/widgets HTTP/1.1\r\nHost: h\r\nTransfer-Encoding: chunked\r\n\r\n"
    b"5\r\nhello\r\n0\r\n\r\n"
    b"GET /fixture/v1/widgets HTTP/1.1\r\nHost: h\r\n\r\n"
)


def small_document(*statuses, paths=("/a",), **extra) -> dict:
    """`get /a` is `listA`, `get /b` is `listB`; each declares `statuses` (default 200)."""
    content = {"application/json": {"schema": {}}}
    responses = {code: {"description": "d", "content": content} for code in statuses or ("200",)}
    operations = {
        path: {"get": {"operationId": f"list{path[1:].upper()}", "responses": responses}}
        for path in paths
    }
    info = {"title": "t", "version": "1"}
    return {"openapi": "3.1.0", "info": info, "paths": operations, **extra}


def placed(tmp_path: Path, relative: str, text: str = "value: 1\n") -> Path:
    """Write `tmp_path/examples/<relative>`; return the file's path."""
    path = tmp_path / "examples" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def exactly(message: str) -> str:
    return rf"\A{re.escape(message)}\Z"


def refused(doc, tmp_path: Path, message: str) -> None:
    with pytest.raises(mod().StubError, match=exactly(message)):
        mod().build_table(doc, tmp_path / "examples")


def refusal(doc, tmp_path: Path) -> str:
    with pytest.raises(mod().StubError) as caught:
        mod().build_table(doc, tmp_path / "examples")
    return str(caught.value)


@contextmanager
def running(doc=None, examples: Path = EXAMPLES):
    stub = mod().start_stub(mod().build_table(doc or document(), examples))
    try:
        yield stub
    finally:
        stub.close()


def chunked_post(port: int, chunks: list[bytes], timeout: int) -> None:
    """A body given as an iterator goes chunked: answered with `ok`, then closed."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request("POST", WIDGETS, body=iter(chunks))
        response = connection.getresponse()
        assert response.getheader("Connection") == "close"
        assert response.will_close
        assert (response.status, response.read()) == (201, encoded(example("createWidget.ok")))
        assert connection.sock is None
    finally:
        connection.close()


def test_c01_a_misplaced_example_is_a_stub_error(tmp_path):
    path = placed(tmp_path, "things/nested/listA.ok.yaml")
    expected = "not an example file name: expected <domain>/<operationId>.<case>.yaml"
    refused(small_document(), tmp_path, f"{path}: {expected}")
    assert issubclass(mod().StubError, ValueError)


def test_c02_an_example_of_an_operation_that_does_not_exist(tmp_path):
    path = placed(tmp_path, "things/nope.ok.yaml")
    refused(small_document(), tmp_path, f"{path}: no operation nope")


def test_c03_a_case_naming_a_response_the_operation_does_not_declare(tmp_path):
    path = placed(tmp_path, "things/listA.problem-404.yaml")
    message = f"{path}: operation declares no 404 response (declared: 200)"
    refused(small_document("200"), tmp_path, message)
    # The status is resolved before the value is read.
    placed(tmp_path, "things/listA.problem-404.yaml", "foo: 1\n")
    refused(small_document("200"), tmp_path, message)


def test_c04_an_example_without_a_value(tmp_path):
    path = placed(tmp_path, "things/listA.ok.yaml", "foo: 1\n")
    expected = "not an Example Object: expected a mapping with an inline value"
    refused(small_document(), tmp_path, f"{path}: {expected}")


def test_c05_an_example_that_cannot_be_read_as_yaml(tmp_path):
    path = placed(tmp_path, "things/listA.ok.yaml", "value: [\n")
    prefix = f"{path}: cannot be read as YAML: "
    with pytest.raises(mod().StubError, match=rf"\A{re.escape(prefix)}"):
        mod().build_table(small_document(), tmp_path / "examples")


def test_c06_no_response_named_and_not_exactly_one_2xx(tmp_path):
    path = placed(tmp_path, "things/listA.ok.yaml")
    expected = "case names no response and the operation has not exactly one 2xx response"
    refused(small_document("404"), tmp_path, f"{path}: {expected} (declared: 404)")


def test_c07_a_status_that_is_not_a_concrete_number(tmp_path):
    path = placed(tmp_path, "things/listA.problem-4xx.yaml")
    message = f"{path}: the stub needs a concrete status, not 4XX"
    refused(small_document("2XX", "4XX"), tmp_path, message)


def test_c08_one_case_twice(tmp_path):
    placed(tmp_path, "other/listA.ok.yaml")
    placed(tmp_path, "things/listA.ok.yaml")
    refused(small_document(), tmp_path, "operation listA has duplicate cases: [ok, ok]")


def test_c09_an_operation_without_an_example(tmp_path):
    doc = small_document(paths=("/a", "/b"))
    refused(doc, tmp_path / "none", "operation listA has no example")  # no examples directory
    placed(tmp_path, "things/listA.ok.yaml")
    refused(doc, tmp_path, "operation listB has no example")


def test_c10_an_operation_without_ok(tmp_path):
    placed(tmp_path, "things/listA.problem-404.yaml")
    refused(small_document("200", "404"), tmp_path, "operation listA has no ok example")


def test_c11_a_server_that_is_no_path(tmp_path):
    placed(tmp_path, "things/listA.ok.yaml")
    absolute = small_document(servers=[{"url": "http://h/x"}])
    refused(absolute, tmp_path, "servers[0].url is not an absolute path: 'http://h/x'")
    refused(small_document(servers="x"), tmp_path, "servers is not a list")


def test_c12_the_first_problem_in_the_contracts_order_wins(tmp_path):
    two = small_document(paths=("/a", "/b"))

    first = tmp_path / "misplaced"
    path = placed(first, "things/nested/listA.ok.yaml")
    expected = f"{path}: not an example file name: expected <domain>/<operationId>.<case>.yaml"
    assert refusal(two, first) == expected, "misplaced before an operation without an example"

    second = tmp_path / "unknown"
    placed(second, "other/listA.ok.yaml")
    placed(second, "things/listA.ok.yaml")
    path = placed(second, "things/nope.ok.yaml")
    expected = f"{path}: no operation nope"
    assert refusal(small_document(), second) == expected, "unknown operation before a duplicate"

    third = tmp_path / "duplicate"
    placed(third, "things/listA.ok.yaml")
    placed(third, "other/listA.ok.yaml")
    expected = "operation listA has duplicate cases: [ok, ok]"
    assert refusal(two, third) == expected, "duplicate before an operation without an example"

    fourth = tmp_path / "no-ok"
    placed(fourth, "things/listA.problem-404.yaml")
    doc = small_document("200", "404", servers=[{"url": "http://h/x"}])
    assert refusal(doc, fourth) == "operation listA has no ok example", "no ok before the server"


def test_c13_a_document_that_is_not_a_mapping(tmp_path):
    refused(["openapi"], tmp_path, "the document is not a mapping")


def test_c14_requests_records_the_answers_that_are_not_examples():
    with running() as stub:
        assert stub.requests() == ()
        http_request(stub.port, "GET", "/nope")
        http_request(stub.port, "DELETE", WIDGETS)
        http_request(stub.port, "GET", WIDGETS, headers={"x-kroker-example": "nope"})
        http_request(stub.port, "GET", WIDGETS)
        assert stub.requests() == (
            ("GET", "/nope"),
            ("DELETE", WIDGETS),
            ("GET", WIDGETS),
            ("GET", WIDGETS),
        )


def test_c15_a_host_that_cannot_be_resolved_leaves_no_thread():
    table = mod().build_table(document(), EXAMPLES)
    before = [t.name for t in threading.enumerate() if t.name == STUB_THREAD]
    with pytest.raises(OSError) as caught:
        mod().start_stub(table, host="no-such-host.invalid")
    assert type(caught.value) is socket.gaierror
    assert [t.name for t in threading.enumerate() if t.name == STUB_THREAD] == before


def test_c16_a_transfer_encoding_request_is_answered_then_closed():
    with running() as stub:
        chunked_post(stub.port, [b"abc"], timeout=10)
        chunked_post(stub.port, [b"x" * 65536] * 128, timeout=30)


def test_c17_nothing_behind_a_chunked_request_is_answered():
    received = b""
    with running() as stub:
        with socket.create_connection(("127.0.0.1", stub.port), timeout=10) as raw:
            raw.sendall(CHUNKED_THEN_GET)
            raw.shutdown(socket.SHUT_WR)
            while chunk := raw.recv(65536):
                received += chunk
    assert received.count(b"HTTP/1.1 ") == 1, received


def test_c18_an_exception_in_the_handler_is_not_hidden(tmp_path, capfd):
    placed(tmp_path, "things/listA.ok.yaml", "value: 2020-01-01\n")
    with running(small_document(), tmp_path / "examples") as stub:
        with pytest.raises(http.client.RemoteDisconnected):
            http_request(stub.port, "GET", "/a")
        captured = capfd.readouterr()
        assert "TypeError" in captured.err, captured.err
        assert "Object of type date is not JSON serializable" in captured.err, captured.err
        assert stub.requests() == ()


def test_c19_a_normal_request_prints_nothing(capfd):
    with running() as stub:
        capfd.readouterr()
        assert http_request(stub.port, "GET", WIDGETS)[0] == 200
    captured = capfd.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_c20_content_length_is_the_bodys_and_a_204_has_none():
    with running() as stub:
        for method, path, headers, expected in (
            ("GET", WIDGETS, {}, 200),
            ("GET", "/nope", {}, 404),
            ("DELETE", WIDGETS, {}, 405),
            ("GET", WIDGETS, {"x-kroker-example": "nope"}, 501),
        ):
            status, found, body = http_request(stub.port, method, path, headers=headers)
            assert (status, found["content-length"]) == (expected, str(len(body)))
        status, found, body = http_request(stub.port, "DELETE", ITEM)
        assert (status, len(body)) == (204, 0)
        assert "content-length" not in found and "content-type" not in found, found
        assert stub.requests()[-1] == ("DELETE", ITEM)

        connection = http.client.HTTPConnection("127.0.0.1", stub.port, timeout=10)
        try:
            connection.request("DELETE", ITEM)
            first = connection.getresponse()
            first.read()
            sock = connection.sock
            connection.request("GET", WIDGETS)
            second = connection.getresponse()
            second.read()
            assert (first.status, second.status) == (204, 200)
            assert sock is not None and connection.sock is sock
        finally:
            connection.close()


def test_c21_a_head_request_to_a_path_that_declares_none():
    with running() as stub:
        status, found, body = http_request(stub.port, "HEAD", WIDGETS)
        length = str(len(encoded({"code": "method_not_allowed"})))
        assert (status, found["allow"], found["content-length"]) == (405, "GET, POST", length)
        assert body == b""
        assert stub.requests()[-1] == ("HEAD", WIDGETS)


# ---- what the mutation run left standing (qa-chaos, c22-c34) ----

import shutil

THING = {"description": "d", "content": {"application/vnd.thing+json": {"schema": {}}}}


def test_c22_a_response_is_followed_through_internal_references(tmp_path):
    placed(tmp_path, "things/listA.ok.yaml", 'value: {"id": "t1"}\n')
    for ref, named in (
        ("Thing", {"Thing": THING}),
        ("Outer", {"Outer": {"$ref": "#/components/responses/Thing"}, "Thing": THING}),
        ("Thing~1v2", {"Thing/v2": THING}),
    ):
        responses = {"200": {"$ref": f"#/components/responses/{ref}"}}
        doc = a_document(responses, components={"responses": named})
        table = mod().build_table(doc, tmp_path / "examples")
        expected = mod().Reply(200, "application/vnd.thing+json", b'{"id": "t1"}', None)
        assert mod().route(table, "GET", "/a") == expected, ref


def test_c23_a_response_that_cannot_be_reached(tmp_path):
    placed(tmp_path, "things/listA.ok.yaml")
    cycle = {
        "A": {"$ref": "#/components/responses/B"},
        "B": {"$ref": "#/components/responses/A"},
    }
    for ref, named in (
        ("#/components/responses/Nope", {"Thing": THING}),
        ("other.yaml#/components/responses/Thing", {"Thing": THING}),
        ("#/components/responses/A", cycle),
    ):
        doc = a_document({"200": {"$ref": ref}}, components={"responses": named})
        refused(doc, tmp_path, "operation listA: response 200 cannot be reached")


def test_c24_answers_are_sorted_by_case_whatever_the_directories(tmp_path):
    placed(tmp_path, "other/listA.zap.yaml")
    placed(tmp_path, "things/listA.ok.yaml")
    table = mod().build_table(small_document(), tmp_path / "examples")
    assert [answer.name for answer in table.operations[0].answers] == ["ok", "zap"]
    reply = mod().route(table, "GET", "/a", "nope")
    assert (reply.status, reply.body) == (501, encoded({"case": "nope", "cases": ["ok", "zap"]}))


def test_c25_a_literal_segment_and_the_server_path_must_both_match():
    table = mod().build_table(document(), EXAMPLES)
    for path in ("/fixture/v1/gadgets", "/yyyyyyyyyy/widgets"):
        reply = mod().route(table, "GET", path)
        assert (reply.status, reply.body) == (404, encoded({"code": "not_found"})), path


def test_c26_a_request_body_is_read_before_the_next_request():
    with running() as stub:
        connection = http.client.HTTPConnection("127.0.0.1", stub.port, timeout=10)
        try:
            headers = {"Content-Type": "application/json"}
            connection.request("POST", WIDGETS, body=b'{"name": "cog"}', headers=headers)
            first = connection.getresponse()
            first.read()
            sock = connection.sock
            connection.request("GET", WIDGETS)
            second = connection.getresponse()
            second.read()
            assert (first.status, second.status) == (201, 200)
            assert sock is not None and connection.sock is sock
        finally:
            connection.close()


def test_c27_the_first_misplaced_example_in_path_order_is_named(tmp_path):
    first = placed(tmp_path, "things/a-first.yaml")
    placed(tmp_path, "things/b-second.yaml")
    expected = "not an example file name: expected <domain>/<operationId>.<case>.yaml"
    refused(small_document(), tmp_path, f"{first}: {expected}")


def test_c28_a_response_with_no_json_type_is_served_as_its_first(tmp_path):
    placed(tmp_path, "things/listA.ok.yaml", "value: plain\n")
    content = {"text/plain": {"schema": {}}}
    doc = a_document({"200": {"description": "d", "content": content}})
    table = mod().build_table(doc, tmp_path / "examples")
    expected = mod().Reply(200, "text/plain", b'"plain"', None)
    assert mod().route(table, "GET", "/a") == expected
    with running(doc, tmp_path / "examples") as stub:
        _, found, _ = http_request(stub.port, "GET", "/a")
    assert (found["content-type"], found["content-length"]) == ("text/plain", "7")


def test_c29_close_returns():
    stub = mod().start_stub(mod().build_table(document(), EXAMPLES))
    closer = threading.Thread(target=stub.close, daemon=True)
    closer.start()
    # Bounded: a close() that waits for a server nobody shut down would hang every other test.
    closer.join(timeout=5)
    assert not closer.is_alive()


def test_c30_a_head_answer_has_the_headers_and_no_body(tmp_path):
    placed(tmp_path, "things/listA.ok.yaml", 'value: {"id": "t1"}\n')
    content = {"application/json": {"schema": {}}}
    doc = a_document({"200": {"description": "d", "content": content}}, method="head")
    request = b"HEAD /a HTTP/1.1\r\nHost: h\r\nConnection: close\r\n\r\n"
    with running(doc, tmp_path / "examples") as stub:
        status, found, rest = first_answer(raw_exchange(stub.port, request))
    assert status == b"HTTP/1.1 200 OK"
    assert (found[b"Content-Type"], found[b"Content-Length"]) == (b"application/json", b"12")
    assert rest == b""


def test_c31_a_204_sends_no_body_even_when_its_example_has_a_value(tmp_path):
    shutil.copytree(EXAMPLES, tmp_path / "examples")
    value = "value: {gone: true}\n"
    (tmp_path / "examples" / "widgets" / "deleteWidget.ok.yaml").write_text(value, "utf-8")
    doc = document()
    gone = doc["paths"]["/widgets/{widget_id}"]["delete"]["responses"]["204"]
    gone["content"] = {"application/json": {"schema": {}}}
    request = (
        b"DELETE /fixture/v1/widgets/w1 HTTP/1.1\r\nHost: h\r\n\r\n"
        b"GET /fixture/v1/widgets HTTP/1.1\r\nHost: h\r\n\r\n"
    )
    with running(doc, tmp_path / "examples") as stub:
        status, found, rest = first_answer(raw_exchange(stub.port, request))
    assert status == b"HTTP/1.1 204 No Content"
    assert b"Content-Type" not in found and b"Content-Length" not in found, found
    assert rest.startswith(b"HTTP/1.1 200 OK\r\n"), rest


def test_c32_a_304_and_a_1xx_have_neither_type_nor_length(tmp_path):
    content = {"application/json": {"schema": {}}}
    for code, line in (("304", b"304 Not Modified"), ("100", b"100 Continue")):
        directory = tmp_path / code
        placed(directory, "things/listA.ok.yaml")
        placed(directory, f"things/listA.problem-{code}.yaml")
        ok = {"description": "d", "content": content}
        doc = a_document({"200": ok, code: {"description": "d"}})
        request = (
            f"GET /a HTTP/1.1\r\nHost: h\r\nx-kroker-example: problem-{code}\r\n\r\n"
            "GET /a HTTP/1.1\r\nHost: h\r\n\r\n"
        ).encode()
        with running(doc, directory / "examples") as stub:
            status, found, rest = first_answer(raw_exchange(stub.port, request))
        assert status == b"HTTP/1.1 " + line
        assert sorted(found) == [b"Date", b"Server"], found
        assert rest.startswith(b"HTTP/1.1 200 OK\r\n"), rest


def test_c33_an_empty_body_that_may_exist_has_length_0_and_no_type(tmp_path):
    placed(tmp_path, "things/listA.ok.yaml", "value: null\n")
    doc = a_document({"200": {"description": "d"}})
    request = b"GET /a HTTP/1.1\r\nHost: h\r\n\r\n" * 2
    with running(doc, tmp_path / "examples") as stub:
        status, found, rest = first_answer(raw_exchange(stub.port, request))
    assert status == b"HTTP/1.1 200 OK"
    assert found[b"Content-Length"] == b"0"
    assert b"Content-Type" not in found, found
    assert rest.startswith(b"HTTP/1.1 200 OK\r\n"), rest


def test_c34_one_thread_of_the_stubs_name_while_it_runs():
    with running():
        names = [t.name for t in threading.enumerate() if t.name == STUB_THREAD]
        assert names == [STUB_THREAD]
    assert [t.name for t in threading.enumerate() if t.name == STUB_THREAD] == []


def a_document(responses: dict, method: str = "get", **extra) -> dict:
    """One operation, `listA` on `/a`, with these responses and no server."""
    paths = {"/a": {method: {"operationId": "listA", "responses": responses}}}
    return {"openapi": "3.1.0", "info": {"title": "t", "version": "1"}, "paths": paths, **extra}


def raw_exchange(port: int, request: bytes) -> bytes:
    """Write `request`, end the writing side, read to the end; no read waits over 10 s."""
    received = b""
    with socket.create_connection(("127.0.0.1", port), timeout=10) as raw:
        raw.sendall(request)
        raw.shutdown(socket.SHUT_WR)
        while chunk := raw.recv(65536):
            received += chunk
    return received


def first_answer(received: bytes) -> tuple[bytes, dict[bytes, bytes], bytes]:
    """The first answer's status line and headers, and every byte after its blank line."""
    head, blank, rest = received.partition(b"\r\n\r\n")
    assert blank, received
    status, *lines = head.split(b"\r\n")
    return status, dict(line.split(b": ", 1) for line in lines), rest


def test_c35_a_method_the_stub_knows_by_no_name_is_answered_405(served):
    item = "/fixture/v1/widgets/w1"
    for method, path, allow in (
        ("TRACE", WIDGETS, "GET, POST"),
        ("OPTIONS", item, "GET, DELETE, PATCH"),
    ):
        status, found, body = http_request(served.port, method, path)
        assert (status, found.get("allow"), body) == (
            405,
            allow,
            encoded({"code": "method_not_allowed"}),
        ), method
    assert served.requests() == (("TRACE", WIDGETS), ("OPTIONS", item))


def test_c36_a_server_url_loses_its_trailing_slashes():
    listed = mod().Reply(200, "application/json", encoded(example("listWidgets.ok")), None)

    table = mod().build_table(document() | {"servers": [{"url": "/fixture/v1/"}]}, EXAMPLES)
    assert table.server_path == "/fixture/v1"
    assert mod().route(table, "GET", WIDGETS) == listed

    table = mod().build_table(document() | {"servers": [{"url": "/"}]}, EXAMPLES)
    assert table.server_path == ""
    assert mod().route(table, "GET", "/widgets") == listed

    table = mod().build_table(document() | {"servers": [{"url": "/fixture/v1//"}]}, EXAMPLES)
    assert table.server_path == "/fixture/v1"
    assert mod().route(table, "GET", WIDGETS) == listed
