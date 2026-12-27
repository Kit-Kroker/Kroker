"""Q603: the issue tracker's fake, on a non-vendor origin (ruling 2).

The exit's third check connects an issue tracker and runs an automation on its label trigger. The
tracker is POLLED: T714's data plane asks the tracker for labelled issues, so no webhook is needed
for this exit. (The webhook receiver, hooks_receiveWebhook, is built by no task in tasks-be.md; it
is a change request, not encoded here.)

The API shapes are authored to Linear's documented GraphQL API, which the spec's trigger list names
(FR-AUT-003: Linear, GitHub, Slack, Sentry):

- one endpoint, `POST /graphql`, a JSON body `{"query", "variables"}`;
- the API key in the `Authorization` header, with no `Bearer` prefix;
- `viewer { id name }`, the connection check;
- `issues(filter: {labels: {some: {name: {eq: "..."}}}}) { nodes { id identifier title url labels
  { nodes { name } } } pageInfo { hasNextPage endCursor } }`, the poll. The direct form
  `labels: {name: {eq: ...}}` is accepted too. An issues query with no label filter in either
  shape answers an `errors` list rather than every issue, so a poll that drops its label is
  visible, not silent;
- mutations answer `{"data": {<root field>: {"success": true, ...}}}`, keyed by the mutation's root
  field (`commentCreate`, not the operation's name). `commentCreate` is the one the exit can reach.

Any other operation answers an `errors` list, so an unexpected call is visible rather than silent.
The shapes are written from Linear's published GraphQL API as remembered; they were not re-checked
against the live docs for this file.

Test-only surface (not Linear's, and never called by the product): `POST /__qa/issues` adds an
issue with a title and labels and answers its identifier; `GET /__qa/mutations` lists every
mutation the fake received. A shadow automation must leave that list empty.

Credentials: the API key is passed in by the caller and is never a literal here. It comes from the
tracker artifact the connection drill writes (T711 / T714), not from this file.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

LABEL_FILTER = re.compile(r'labels:\s*\{\s*(?:some:\s*\{\s*)?name:\s*\{\s*eq:\s*"([^"]+)"')
# The mutation's root field: the first identifier opening the body, e.g. `commentCreate` in
# `mutation CommentCreate($input: ...) { commentCreate(input: $input) { ... } }`.
ROOT_FIELD = re.compile(r"\{\s*([A-Za-z_][A-Za-z0-9_]*)")
REQUEST_TIMEOUT_SECONDS = 10
AUTH_FAILURE = "Authentication required, correct API key or OAuth2 access token required."


@dataclass(frozen=True)
class Issue:
    """One issue as the fake holds it: the identifier the tracker shows (`QA-12`) and its labels."""

    id: str
    identifier: str
    title: str
    url: str
    labels: tuple[str, ...]


@dataclass(frozen=True)
class Mutation:
    """One mutation the fake received: the operation's name and its variables, as sent."""

    operation: str
    variables: dict[str, Any]


def _errors(message: str) -> dict[str, Any]:
    return {"errors": [{"message": message}]}


class TrackerFake:
    """A loopback HTTP server that answers the tracker's documented shapes. Use as a context
    manager, or call start() and close()."""

    def __init__(self, api_key: str, *, host: str = "127.0.0.1", port: int = 0) -> None:
        if not api_key:
            raise ValueError("the tracker fake needs the API key the connection was given")
        self._api_key = api_key
        self._lock = threading.Lock()
        self._issues: list[Issue] = []
        self._mutations: list[Mutation] = []
        self._server = ThreadingHTTPServer((host, port), _handler_for(self))
        self._thread: threading.Thread | None = None

    @property
    def origin(self) -> str:
        """The origin the connection's settings name. Bound to the host and port given."""
        host, port = self._server.server_address[:2]
        host = host.decode() if isinstance(host, bytes) else str(host)
        return f"http://{host}:{int(port)}"

    def start(self) -> None:
        if self._thread is not None:
            raise RuntimeError("the tracker fake is already started")
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        # shutdown() waits for serve_forever(), which never runs unless start() was called.
        if self._thread is not None:
            self._server.shutdown()
            self._thread.join(timeout=REQUEST_TIMEOUT_SECONDS)
            self._thread = None
        self._server.server_close()

    def __enter__(self) -> TrackerFake:
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @property
    def mutations(self) -> list[Mutation]:
        """Every mutation received, in order. A shadow automation must leave this empty."""
        with self._lock:
            return list(self._mutations)

    @property
    def issues(self) -> list[Issue]:
        with self._lock:
            return list(self._issues)

    def add_issue(self, title: str, labels: list[str]) -> Issue:
        """Adds an issue with the next identifier (QA-1, QA-2, ...) and returns it."""
        with self._lock:
            number = len(self._issues) + 1
            issue = Issue(
                id=str(uuid.uuid4()),
                identifier=f"QA-{number}",
                title=title,
                url=f"{self.origin}/issue/QA-{number}",
                labels=tuple(labels),
            )
            self._issues.append(issue)
            return issue

    def answer(self, authorization: str | None, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """One GraphQL request, answered in the documented shape. Returns (status, body)."""
        if authorization != self._api_key:
            return 401, _errors(AUTH_FAILURE)
        query = body.get("query")
        if not isinstance(query, str) or not query.strip():
            return 400, _errors("the request carries no query")
        variables = body.get("variables") or {}
        if not isinstance(variables, dict):
            return 400, _errors("variables must be an object")

        if query.lstrip().startswith("mutation"):
            return self._mutation(query, variables)
        if re.search(r"\bviewer\s*\{", query):
            return 200, {"data": {"viewer": {"id": "qa-tracker-viewer", "name": "QA tracker"}}}
        if re.search(r"\bissues\s*\(", query) or re.search(r"\bissues\s*\{", query):
            if not LABEL_FILTER.search(query):
                return 400, _errors("an issues query must filter by label on the QA tracker fake")
            return 200, self._issues_page(query)
        return 400, _errors("operation not served by the QA tracker fake")

    def _mutation(self, query: str, variables: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        match = ROOT_FIELD.search(query)
        root = match.group(1) if match else "anonymous"
        with self._lock:
            self._mutations.append(Mutation(operation=root, variables=dict(variables)))
        if root == "commentCreate":
            raw_input = variables.get("input")
            payload = raw_input if isinstance(raw_input, dict) else {}
            comment = {"id": str(uuid.uuid4()), "body": str(payload.get("body", ""))}
            return 200, {"data": {"commentCreate": {"success": True, "comment": comment}}}
        return 200, {"data": {root: {"success": True}}}

    def _issues_page(self, query: str) -> dict[str, Any]:
        wanted = set(LABEL_FILTER.findall(query))
        with self._lock:
            snapshot = list(self._issues)
        nodes = [
            {
                "id": issue.id,
                "identifier": issue.identifier,
                "title": issue.title,
                "url": issue.url,
                "labels": {"nodes": [{"name": label} for label in issue.labels]},
            }
            for issue in snapshot
            if wanted <= set(issue.labels)
        ]
        return {
            "data": {
                "issues": {
                    "nodes": nodes,
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                }
            }
        }


def _handler_for(fake: TrackerFake) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib's name
            return  # the test output stays quiet; the fake's record is its mutation list

        def _send(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _json(self) -> Any:
            length = int(self.headers.get("Content-Length") or 0)
            try:
                return json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return None

        def do_POST(self) -> None:  # noqa: N802 - stdlib's name
            body = self._json()
            if not isinstance(body, dict):
                self._send(400, _errors("the body is not a JSON object"))
                return
            if self.path == "/graphql":
                status, payload = fake.answer(self.headers.get("Authorization"), body)
                self._send(status, payload)
                return
            if self.path == "/__qa/issues":
                title = body.get("title")
                labels = body.get("labels")
                if not isinstance(title, str) or not isinstance(labels, list):
                    self._send(400, _errors("an issue needs a title and a list of labels"))
                    return
                issue = fake.add_issue(title, [str(label) for label in labels])
                self._send(201, {"id": issue.id, "identifier": issue.identifier, "url": issue.url})
                return
            self._send(404, _errors("no such path on the QA tracker fake"))

        def do_GET(self) -> None:  # noqa: N802 - stdlib's name
            if self.path == "/__qa/mutations":
                self._send(
                    200,
                    [
                        {"operation": mutation.operation, "variables": mutation.variables}
                        for mutation in fake.mutations
                    ],
                )
                return
            self._send(404, _errors("no such path on the QA tracker fake"))

    return Handler
