"""The examples stub: a standard-library HTTP server that answers a contract with its examples.

It is the server-side twin of the MSW mock `codegen_msw.py` generates. The request header
`x-kroker-example` names the case to answer (`ok` when the header is absent); each case's status is
the response it names by `validate_examples.resolve_status` — the rule the example validator
judges by.
The stub never reads a request to choose an answer: schemathesis sends bodies that are no object and
no JSON at all, and methods a path does not declare. A path the document does not know gets 404, a
method the path does not declare 405 with `Allow`, a case the operation does not have 501 with the
cases it does have.
The `headers` an example carries are sent with its answer; a response without content is answered
with its headers alone — no body, no content type.

The schemathesis harness (`test_schemathesis.py`) starts one stub per target unless
`KROKER_CONTRACT_BASE_URL` names a server; the harness's self-test starts one on the fixture.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from scripts.contracts.codegen_common import CodegenError
from scripts.contracts.codegen_msw import _only_bodyless_204
from scripts.contracts.codegen_ts import server_url
from scripts.contracts.validate_examples import (
    ExampleError,
    iter_operations,
    load_examples,
    read_headers,
    read_value,
    resolve_status,
)

__all__ = [
    "Answer",
    "ExamplesStub",
    "Reply",
    "ServedOperation",
    "StubError",
    "StubTable",
    "build_table",
    "route",
    "start_stub",
]

_JSON = "application/json"
_MAX_REF_HOPS = 50
# A connection left idle is dropped after this; `close()` never waits for one.
_IDLE_SECONDS = 10
# How long a `Transfer-Encoding` request is read after its answer, until the peer ends it.
_DRAIN_SECONDS = 2.0


class StubError(ValueError):
    """The document and its examples cannot be served. Nothing listens when it is raised."""


@dataclass(frozen=True)
class Answer:
    """One example as served: its case, the status it names, the content type, the value."""

    name: str
    status: int
    media_type: str | None  # None: the response has no content
    value: object
    headers: dict[str, str] = field(default_factory=dict)  # the example's, names as carried


@dataclass(frozen=True)
class ServedOperation:
    operation_id: str
    method: str  # upper-case
    template: str  # the document's path, without the server path
    answers: tuple[Answer, ...]  # sorted by name


@dataclass(frozen=True)
class StubTable:
    server_path: str  # "/fixture/v1"; "" when the document names no server or "/"
    operations: tuple[ServedOperation, ...]  # in `iter_operations` order


@dataclass(frozen=True)
class Reply:
    status: int
    media_type: str | None  # None when there is no body
    body: bytes  # b"" when there is no body
    allow: str | None  # only for 405
    headers: dict[str, str] = field(default_factory=dict)  # sent as carried; {} when none


@dataclass(frozen=True)
class _Entry:
    case: str
    status: int
    value: object
    headers: dict[str, str]


def _error(status: int, body: dict[str, object], allow: str | None = None) -> Reply:
    return Reply(status, _JSON, json.dumps(body).encode("utf-8"), allow)


def _at(document: Mapping[str, Any], pointer: str) -> Any:
    """The node a JSON pointer (`/components/responses/Problem`) names in the document, or None."""
    node: Any = document
    for part in pointer.split("/")[1:]:
        key = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, Mapping) or key not in node:
            return None
        node = node[key]
    return node


def _response(document: Mapping[str, Any], operation: Any, status: str) -> Any:
    """The response a status names, through its internal references (a bundle keeps those)."""
    responses = operation.node.get("responses")
    node = responses.get(status) if isinstance(responses, Mapping) else None
    for _ in range(_MAX_REF_HOPS):
        if not (isinstance(node, Mapping) and "$ref" in node):
            if isinstance(node, Mapping):
                return node
            break
        ref = node["$ref"]
        if not (isinstance(ref, str) and ref.startswith("#/")):
            break
        node = _at(document, ref[1:])
    raise StubError(f"operation {operation.operation_id}: response {status} cannot be reached")


def _media_type(response: Any) -> str | None:
    """The content type an example is served as — the validator's rule: `application/json` when the
    response offers it, else its first `+json` type; None when the response has no content.

    A response that offers no JSON type at all is served under its first content type; the value
    is written as JSON either way.
    """
    content = response.get("content")
    types = [str(key) for key in content] if isinstance(content, Mapping) else []
    if not types:
        return None
    json_types = [key for key in types if key.lower() == _JSON or key.lower().endswith("+json")]
    ordered = sorted(json_types, key=lambda key: key.lower() != _JSON)
    return (ordered or types)[0]


def build_table(document: Mapping[str, Any], examples: Path) -> StubTable:
    """What the stub serves: the document's operations, each with its examples, and the server path.

    The first problem raises `StubError`, in this order: a document that is no mapping; a misplaced
    example; then per example in path order — an operation that does not exist, a case, a value
    or headers the validator refuses, a status that is not a concrete number; then the first
    operation with two examples of one case; then per operation in table order one without an
    example, without `ok`, or with a response that cannot be reached; last the server path, taken
    without its trailing slashes. Nothing is read from the network and nothing listens.
    """
    if not isinstance(document, Mapping):
        raise StubError("the document is not a mapping")
    loaded, findings = load_examples(Path(examples))
    if findings:
        raise StubError(str(findings[0]))
    operations = {operation.operation_id: operation for operation in iter_operations(document)}
    cases: dict[str, list[_Entry]] = {}
    for example in loaded:
        operation = operations.get(example.operation_id)
        if operation is None:
            raise StubError(f"{example.path}: no operation {example.operation_id}")
        try:
            status, value = resolve_status(example.case, operation.node), read_value(example)
            headers = read_headers(example)
        except ExampleError as error:
            raise StubError(f"{example.path}: {error}") from error
        if not status.isdigit():
            raise StubError(f"{example.path}: the stub needs a concrete status, not {status}")
        cases.setdefault(example.operation_id, []).append(
            _Entry(example.case, int(status), value, headers)
        )
    for example in loaded:  # path order: the first operation that has one case twice
        names = [entry.case for entry in cases[example.operation_id]]
        repeated = [name for name in names if names.count(name) > 1]
        if repeated:
            raise StubError(
                f"operation {example.operation_id} has duplicate cases: [{', '.join(repeated)}]"
            )
    served = []
    for operation in iter_operations(document):
        entries = cases.get(operation.operation_id, [])
        names = [entry.case for entry in entries]
        if not entries:
            raise StubError(f"operation {operation.operation_id} has no example")
        if "ok" not in names:
            if not _only_bodyless_204(operation):
                raise StubError(f"operation {operation.operation_id} has no ok example")
            # Parity with `codegen_msw.py`: a bodyless 204 success needs no `.ok.yaml` file,
            # so its `ok` entry is synthesized from the contract itself.
            entries = [*entries, _Entry("ok", 204, None, {})]
        answers = tuple(
            Answer(
                entry.case,
                entry.status,
                _media_type(_response(document, operation, str(entry.status))),
                entry.value,
                dict(entry.headers),
            )
            for entry in sorted(entries, key=lambda entry: entry.case)
        )
        served.append(
            ServedOperation(
                operation.operation_id, operation.method.upper(), operation.path, answers
            )
        )
    try:
        server_path = (server_url(document) or "").rstrip("/")
    except CodegenError as error:
        raise StubError(str(error)) from error
    return StubTable(server_path, tuple(served))


def _matches(template: str, path: str) -> bool:
    """Segment by segment: a literal equals the request's, `{param}` is any non-empty segment."""
    want, got = template.split("/"), path.split("/")
    if len(want) != len(got):
        return False
    for expected, segment in zip(want, got, strict=True):
        if expected.startswith("{") and expected.endswith("}"):
            if not segment:
                return False
        elif expected != segment:
            return False
    return True


def route(table: StubTable, method: str, path: str, case: str | None = None) -> Reply:
    """The answer to a request line: `method` as carried, `path` raw and without the query string,
    `case` the value of `x-kroker-example` (`None` means `ok`; never stripped, `""` is a case)."""
    rest = path
    if table.server_path and not path.startswith(table.server_path + "/"):
        return _error(404, {"code": "not_found"})
    if table.server_path:
        rest = path[len(table.server_path) :]
    for operation in table.operations:
        if not _matches(operation.template, rest):
            continue
        of_path = [
            candidate for candidate in table.operations if candidate.template == operation.template
        ]
        if method not in {candidate.method for candidate in of_path}:
            return _error(
                405,
                {"code": "method_not_allowed"},
                ", ".join(candidate.method for candidate in of_path),
            )
        served = next(candidate for candidate in of_path if candidate.method == method)
        wanted = "ok" if case is None else case
        for answer in served.answers:
            if answer.name == wanted:
                if answer.media_type is None:
                    return Reply(answer.status, None, b"", None, dict(answer.headers))
                return Reply(
                    answer.status,
                    answer.media_type,
                    json.dumps(answer.value).encode("utf-8"),
                    None,
                    dict(answer.headers),
                )
        return _error(501, {"case": wanted, "cases": [answer.name for answer in served.answers]})
    return _error(404, {"code": "not_found"})


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    # `server_close()` joins handler threads by default, so a connection some client left open would
    # hold `close()`; idle ones are dropped by the handler's timeout instead.
    block_on_close = False

    def __init__(self, table: StubTable, host: str) -> None:
        self.table = table
        self.asked: list[tuple[str, str]] = []
        super().__init__((host, 0), _Handler)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "KrokerExamplesStub"
    sys_version = ""
    timeout = _IDLE_SECONDS

    # Every `do_<METHOD>` is answered alike, known or not: `handle_one_request` looks the
    # attribute up by the request line's method, and finds this one for any of them.
    def __getattr__(self, name: str):
        if name.startswith("do_"):
            return self.answer
        raise AttributeError(name)

    def answer(self) -> None:
        """Read the body without parsing it, send the reply, record the request, close if chunked.

        An exception is not caught: the stdlib drops the connection and prints the traceback to
        stderr, so a client sees a failure instead of a silent one.
        """
        chunked = self.headers.get("Transfer-Encoding") is not None
        if not chunked:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 0:
                self.rfile.read(length)
        path = self.path.split("?", 1)[0]
        reply = route(self.server.table, self.command, path, self.headers.get("x-kroker-example"))
        # Recorded before a byte of the answer leaves, so that a client holding the answer finds
        # its request here. Recorded after it, the record was late in 3 to 13 of 100 requests:
        # this thread may not run again before the client asks.
        self.server.asked.append((self.command, path))
        with_body = 200 <= reply.status and reply.status not in (204, 304)
        self.send_response(reply.status)
        if reply.allow is not None:
            self.send_header("Allow", reply.allow)
        for name, value in reply.headers.items():
            self.send_header(name, value)
        if with_body and reply.media_type is not None:
            self.send_header("Content-Type", reply.media_type)
        if with_body:
            self.send_header("Content-Length", str(len(reply.body)))
        if chunked:
            self.send_header("Connection", "close")
        self.end_headers()
        if with_body and self.command != "HEAD" and reply.body:
            self.wfile.write(reply.body)
        if chunked:
            self.close_connection = True
            self._discard_rest()

    def _discard_rest(self) -> None:
        """Read and drop what is left of the request, so that the answer stays readable.

        A socket closed over an unread body is reset instead of shut down, and the client loses the
        answer (measured: 6 of 300 small and 100 of 100 8 MiB uploads). Bounded by the peer's end of
        the request, or by `_DRAIN_SECONDS`.
        """
        self.connection.settimeout(_DRAIN_SECONDS)
        try:
            while self.rfile.read1(65536):
                pass
        except OSError:  # the bound: a timeout, or a peer that reset first
            pass

    def log_message(self, *args) -> None:
        """The access log is silent: a normal request prints nothing."""


class ExamplesStub:
    """A table served on an ephemeral port, until `close()`."""

    def __init__(self, server: _Server) -> None:
        self._server = server
        self._closed = False
        self._lock = threading.Lock()
        self._thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.05},
            name="kroker-examples-stub",
            daemon=True,
        )
        self._thread.start()

    @property
    def port(self) -> int:
        return self._server.server_port

    @property
    def base_url(self) -> str:
        """The origin the stub listens on — the server path is NOT part of it."""
        host = self._server.server_address[0]
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"  # an IPv6 literal
        return f"http://{host}:{self.port}"

    def requests(self) -> tuple[tuple[str, str], ...]:
        """(method, path without the query) of every request answered, in order."""
        return tuple(self._server.asked)

    def close(self) -> None:
        """Stop the server, close the socket and join the thread; a second call does nothing."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


def start_stub(table: StubTable, *, host: str = "127.0.0.1") -> ExamplesStub:
    """Serve `table` on `(host, 0)` in a daemon thread; returns once the port is bound.

    An address that cannot be bound raises the system's `OSError` as it is, and nothing is left
    running.
    """
    return ExamplesStub(_Server(table, host))
