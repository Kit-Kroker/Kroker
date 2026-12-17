"""QA-2 Q201, stateful leg: every declared OpenAPI link of the bundled planes runs as a transition.

A declared link (a `links` entry of a response, inline or through `$ref`) is one transition of
schemathesis' state machine: its source operation runs, the link takes values from the source
response, and its target runs with them. The machine leg drives schemathesis' state machine
against `start_stub` (the examples stub). Its random walk does not reach every chain, so the
declared links it missed run deterministically here: the source with its `ok` answer, the link's
expressions resolved against that answer, the target with the resolved values.

The coverage claim is union semantics: every declared link is either executed by the machine or
driven by the driver, and nothing else counts. Transitions schemathesis infers on its own are not
declared, so they count for nothing. A link the driver can only drive with a placeholder value is
named in `KNOWN_PLACEHOLDER_LINKS` with the reason; any other placeholder fails the run. Each plane
prints its coverage. The static leg, `test_links_static.py`, checks the links themselves.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import requests
import schemathesis
import yaml
from hypothesis import HealthCheck, settings
from schemathesis.config import ChecksConfig
from schemathesis.core.result import Ok
from schemathesis.generation import GenerationMode
from schemathesis.generation.stateful import run_state_machine_as_test

from scripts.contracts.bundle import bundle, root_for
from scripts.contracts.codegen_ts import server_url
from tests.schemathesis.stub_server import build_table, start_stub

pytestmark = pytest.mark.contract

PLANES = ("control-plane", "data-plane", "ingest")
# The declared links per plane at api-v1.0.0, counted by test_links_static.py's walker. The task
# file says 27 in all; the contract carries 70 in the control plane and none in the others.
DECLARED_LINKS = {"control-plane": 70, "data-plane": 0, "ingest": 0}
EXAMPLES = Path(__file__).resolve().parents[2] / "api" / "examples"
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
STATEFUL_EXAMPLES = 200
MAX_REF_HOPS = 12
PLACEHOLDER = "qa-driver"
ONLY_TWO_CHECKS = {
    "enabled": False,
    "response_schema_conformance": {"enabled": True},
    "status_code_conformance": {"enabled": True},
}
# "<source label> -> [<status>] <link name> -> <target label>", schemathesis' transition id.
_TRANSITION = re.compile(
    r"^(?P<source>.+) -> \[(?P<status>[^\]]+)\] (?P<name>.+) -> (?P<target>.+)$"
)

Key = tuple[str, str, str, str]  # (source operationId, status, link name, target operationId)

_ETAG = (
    "the ok answer carries no ETag header, so the driver sends a placeholder If-Match "
    "(the stub cannot serve the ETag the update needs)"
)
_SOURCE_ID = (
    "the source's path id is the driver's placeholder; the examples do not carry the id "
    "this link reads, so the target runs with a placeholder too"
)
# The links the driver may drive with a placeholder value, each with the reason. Any other
# placeholder fails the run; a stale entry fails test_known_placeholder_links_are_declared.
KNOWN_PLACEHOLDER_LINKS: dict[Key, str] = {
    ("projects_getProject", "200", "updateProject", "projects_updateProject"): _ETAG,
    ("chat_getThread", "200", "updateThread", "chat_updateThread"): _ETAG,
    ("projects_listMembers", "200", "changeMemberRole", "projects_changeMemberRole"): _SOURCE_ID,
    ("projects_listMembers", "200", "removeMember", "projects_removeMember"): _SOURCE_ID,
    ("projects_changeMemberRole", "200", "removeMember", "projects_removeMember"): _SOURCE_ID,
    ("factory_getPipelineDraft", "200", "updatePipelineDraft", "factory_updatePipelineDraft"): (
        _SOURCE_ID
    ),
    ("factory_getPipelineDraft", "200", "measurePipelineDraft", "factory_measurePipelineDraft"): (
        _SOURCE_ID
    ),
    ("factory_getPipelineDraft", "200", "discardPipelineDraft", "factory_discardPipelineDraft"): (
        _SOURCE_ID
    ),
    (
        "factory_updatePipelineDraft",
        "200",
        "measurePipelineDraft",
        "factory_measurePipelineDraft",
    ): _SOURCE_ID,
    (
        "factory_updatePipelineDraft",
        "200",
        "discardPipelineDraft",
        "factory_discardPipelineDraft",
    ): _SOURCE_ID,
    ("connections_getBindings", "200", "updateBindings", "connections_updateBindings"): _SOURCE_ID,
    (
        "connections_getAgentAccess",
        "200",
        "updateAgentAccess",
        "connections_updateAgentAccess",
    ): _SOURCE_ID,
}


class _DriverFailure(Exception):
    """One link the deterministic driver could not run: a named finding, never a silent pass."""


def _pointer(document: dict[str, Any], ref: str) -> Any:
    node: Any = document
    for token in ref.removeprefix("#/").split("/"):
        node = node[token.replace("~1", "/").replace("~0", "~")]
    return node


def _deref(document: dict[str, Any], node: Any) -> Any:
    hops = 0
    while isinstance(node, dict) and "$ref" in node:
        node = _pointer(document, node["$ref"])
        hops += 1
        assert hops < MAX_REF_HOPS, f"$ref chain too deep at {node!r}"
    return node


def declared_links(document: dict[str, Any]) -> set[Key]:
    """Every response link of the document, as (source, status, name, target) operationIds."""
    found: set[Key] = set()
    for path, item in (document.get("paths") or {}).items():
        for method, operation in item.items():
            if method not in METHODS or not isinstance(operation, dict):
                continue
            source = operation.get("operationId")
            assert source is not None, f"{path} {method} has no operationId"
            for status, response in (operation.get("responses") or {}).items():
                response = _deref(document, response)
                for name, raw in ((response or {}).get("links") or {}).items():
                    link = _deref(document, raw)
                    target = link.get("operationId")
                    assert target is not None, f"link {name!r} on {source} names no operationId"
                    found.add((source, str(status), name, target))
    return found


def _operation_ids(schema: Any) -> dict[str, str]:
    """Transition labels ("GET /path") to operationIds, read from each operation's definition."""
    labels: dict[str, str] = {}
    for result in schema.get_all_operations():
        if isinstance(result, Ok):
            operation = result.ok()
            operation_id = operation.definition.raw.get("operationId")
            if operation_id is not None:
                labels[operation.label] = operation_id
    return labels


def _key(transition_id: str, labels: Mapping[str, str]) -> Key | None:
    """The (source, status, name, target) of a schemathesis transition id, or None when it names
    an operation the document does not have."""
    match = _TRANSITION.match(transition_id)
    if match is None:
        return None
    source, target = labels.get(match["source"]), labels.get(match["target"])
    if source is None or target is None:
        return None
    return (source, match["status"], match["name"], target)


def _covered_key(transition_id: str, labels: Mapping[str, str], declared: set[Key]) -> Key | None:
    """The declared link a recorded transition ran. Transitions schemathesis infers on its own
    are not declared and count for nothing."""
    key = _key(transition_id, labels)
    return key if key in declared else None


def _document(plane: str, directory: Path) -> tuple[Path, dict[str, Any]]:
    output = directory / f"{plane}.yaml"
    bundle(root_for(plane), output)
    return output, yaml.safe_load(output.read_text(encoding="utf-8"))


def _session() -> requests.Session:
    session = requests.Session()
    session.trust_env = False  # one session ignores the environment's proxies for every request
    return session


def _machine_leg(path: Path, document: dict[str, Any], base: str, declared: set[Key]) -> set[Key]:
    """Drives schemathesis' state machine against the stub; returns the declared links it ran."""
    config = schemathesis.Config()
    config.projects.default.update(base_url=base)
    config.projects.default.checks = ChecksConfig.from_dict(ONLY_TWO_CHECKS)
    config.projects.default.generation.modes = [GenerationMode.POSITIVE]
    schema = schemathesis.openapi.from_path(path, config=config)
    labels = _operation_ids(schema)
    executed: set[Key] = set()
    session = _session()
    base_machine: Any = schema.as_state_machine()

    class Probe(base_machine):
        def get_call_kwargs(self, case) -> dict:
            return {"session": session}

        def teardown(self) -> None:
            for node in self.recorder.cases.values():
                if node.transition is None or not node.is_transition_applied:
                    continue
                key = _covered_key(node.transition.id, labels, declared)
                if key is not None:
                    executed.add(key)
            super().teardown()

    try:
        run_state_machine_as_test(
            Probe,
            settings=settings(
                max_examples=STATEFUL_EXAMPLES,
                deadline=None,
                suppress_health_check=(HealthCheck.too_slow, HealthCheck.filter_too_much),
            ),
        )
    finally:
        session.close()
    return executed


@pytest.mark.parametrize("plane", PLANES)
def test_every_declared_link_transition_executes(plane, tmp_path_factory):
    """Union semantics: each declared link is executed by the machine or driven by the driver."""
    path, document = _document(plane, tmp_path_factory.mktemp("stateful"))
    declared = declared_links(document)
    assert len(declared) == DECLARED_LINKS[plane], (
        f"{plane}: {len(declared)} declared links, the pinned count is {DECLARED_LINKS[plane]}"
    )
    if not declared:
        pytest.skip(f"{plane}: its contract declares no OpenAPI link")

    stub = start_stub(build_table(document, EXAMPLES / plane))
    try:
        base = stub.base_url + (server_url(document) or "")
        executed = _machine_leg(path, document, base, declared)
        assert executed <= declared, "the coverage filter let an undeclared transition through"
        missed = sorted(declared - executed)
        print(
            f"{plane}: {len(declared) - len(missed)}/{len(declared)} declared link transitions "
            "executed by the state machine"
        )
        completed, placeholders, failed = _complete(base, document, missed)
    finally:
        stub.close()

    assert not failed, (
        f"{plane}: {len(failed)} missed links could not be driven; first: {failed[:3]}"
    )
    assert completed <= set(missed), "the driver ran a link the machine had already executed"
    unknown = sorted(placeholders - set(KNOWN_PLACEHOLDER_LINKS))
    assert not unknown, (
        f"{plane}: links driven with a placeholder value and not named in KNOWN_PLACEHOLDER_LINKS: "
        f"{unknown[:3]}"
    )
    covered = executed | completed
    print(
        f"{plane}: {len(covered)}/{len(declared)} declared links covered; "
        f"{len(completed)} by the driver, {len(placeholders)} with a placeholder"
    )
    unaccounted = sorted(declared - covered)
    assert covered == declared, (
        f"{plane}: {len(covered)}/{len(declared)} declared links covered; unaccounted: "
        + "; ".join(
            f"{name!r} on {source} -> {target} [{status}]"
            for source, status, name, target in unaccounted[:5]
        )
    )


def _complete(
    base: str, document: dict[str, Any], missed: list[Key]
) -> tuple[set[Key], set[Key], list[str]]:
    """Drives each missed link on a session of its own; returns (driven, placeholder-driven,
    named failures)."""
    operations = _operations_by_id(document)
    session = _session()
    completed: set[Key] = set()
    placeholders: set[Key] = set()
    failed: list[str] = []
    try:
        for link in missed:
            try:
                if _drive_link(session, base, document, operations, link):
                    placeholders.add(link)
            except _DriverFailure as error:
                failed.append(f"{link[2]!r} on {link[0]} -> {link[3]} [{link[1]}]: {error}")
            else:
                completed.add(link)
    finally:
        session.close()
    return completed, placeholders, failed


def _operations_by_id(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """operationId -> {path, method, node} for every operation of the document."""
    found: dict[str, dict[str, Any]] = {}
    for path, item in (document.get("paths") or {}).items():
        for method, operation in item.items():
            if method in METHODS and isinstance(operation, dict):
                found[operation["operationId"]] = {
                    "path": path,
                    "method": method,
                    "node": operation,
                }
    return found


def _link_node(
    document: dict[str, Any], source: dict[str, Any], status: str, name: str
) -> dict[str, Any]:
    """The dereferenced `links` entry `name` of the source operation's `status` response."""
    response = _deref(document, (source["node"].get("responses") or {}).get(status) or {})
    raw = (response or {}).get("links", {}).get(name)
    if raw is None:
        raise _DriverFailure(f"no links entry {name!r} on {status}")
    return _deref(document, raw)


def _materialize(template: str, values: Mapping[str, str]) -> str:
    """The path template with every `{param}` segment replaced by its value. A segment without a
    value is a named failure: the driver never sends a made-up id for a target parameter."""
    segments = []
    for segment in template.split("/"):
        if segment.startswith("{"):
            name = segment[1:-1]
            if name not in values:
                raise _DriverFailure(f"{template}: no link fills the path parameter {name!r}")
            segments.append(values[name])
        else:
            segments.append(segment)
    path = "/".join(segments)
    if "{" in path or "}" in path:
        raise _DriverFailure(f"{template}: a template segment is not a whole parameter")
    return path


def _scalar(node: Any, expression: str) -> str:
    """A JSON value as a parameter: booleans as JSON writes them, scalars as text; objects, arrays
    and null are not parameters."""
    if isinstance(node, bool):
        return "true" if node else "false"
    if node is None or isinstance(node, (dict, list)):
        raise _DriverFailure(f"{expression}: the value is not a scalar parameter")
    return str(node)


def _resolve(
    expression: str,
    *,
    body: Any,
    sent: Mapping[str, str],
    status: int,
    headers: Mapping[str, str],
    placeholders_allowed: bool,
) -> tuple[str, bool]:
    """A link parameter expression, resolved: (value, whether it is a driver placeholder).

    `$response.body#/<pointer>` walks the source answer's JSON (numeric segments index lists),
    `$request.path.<name>` names a path parameter the driver sent to the source, the header form
    reads the source answer's header case-insensitively, `$statusCode` is its status.
    """
    if expression == "$statusCode":
        return str(status), False
    if expression.startswith("$response.body#/"):
        node: Any = body
        try:
            for token in expression.removeprefix("$response.body#/").split("/"):
                token = token.replace("~1", "/").replace("~0", "~")
                node = node[int(token)] if isinstance(node, list) else node[token]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise _DriverFailure(f"{expression}: the ok answer carries no such field") from error
        return _scalar(node, expression), False
    if expression.startswith("$request.path."):
        name = expression.removeprefix("$request.path.")
        if name not in sent:
            raise _DriverFailure(f"{expression}: the source has no path parameter {name!r}")
        return sent[name], True  # the source's ids are the driver's placeholders
    if expression.startswith("$response.header."):
        name = expression.removeprefix("$response.header.").lower()
        present = {key.lower(): value for key, value in headers.items()}
        if name in present:
            return present[name], False
        if placeholders_allowed:
            return PLACEHOLDER, True
        raise _DriverFailure(f"{expression}: the {status} answer carries no such header")
    raise _DriverFailure(f"unsupported link expression {expression!r}")


def _parameter_location(operation: dict[str, Any], name: str) -> str:
    """Where the target operation takes `name`: path, query or header (the first that matches)."""
    for parameter in operation["node"].get("parameters") or []:
        if isinstance(parameter, dict) and parameter.get("name") == name:
            return str(parameter.get("in", "path"))
    return "path" if f"{{{name}}}" in operation["path"] else "query"


def _drive_link(
    session: Any,
    base: str,
    document: dict[str, Any],
    operations: dict[str, dict[str, Any]],
    link: Key,
) -> bool:
    """One missed link, driven end to end: the source with its `ok` answer, then the target with
    the link's expressions resolved against that answer. True when a placeholder reached the
    target; the caller names every such link."""
    source, status, name, target = link
    source_op, target_op = operations[source], operations[target]
    node = _link_node(document, source_op, status, name)
    sent = {
        segment[1:-1]: PLACEHOLDER
        for segment in source_op["path"].split("/")
        if segment.startswith("{")
    }
    reply = session.request(
        source_op["method"].upper(),
        base + _materialize(source_op["path"], sent),  # base carries the server path
        headers={"x-kroker-example": "ok"},
    )
    if not 200 <= reply.status_code < 400:
        raise _DriverFailure(f"the source answered {reply.status_code} for its ok answer")
    if reply.status_code != int(status):
        raise _DriverFailure(
            f"the source answered {reply.status_code}, the link is declared on {status}"
        )
    try:
        body: Any = reply.json()
    except ValueError:
        body = None
    allowed = link in KNOWN_PLACEHOLDER_LINKS
    values: dict[str, str] = {}
    used_placeholder = False
    for parameter, expression in (node.get("parameters") or {}).items():
        if "." in parameter:
            raise _DriverFailure(f"prefixed link parameter {parameter!r} is not driven")
        value, placeholder = _resolve(
            str(expression),
            body=body,
            sent=sent,
            status=reply.status_code,
            headers=reply.headers,
            placeholders_allowed=allowed,
        )
        values[parameter] = value
        used_placeholder = used_placeholder or placeholder
    query = {p: v for p, v in values.items() if _parameter_location(target_op, p) == "query"}
    headers = {p: v for p, v in values.items() if _parameter_location(target_op, p) == "header"}
    target_reply = session.request(
        target_op["method"].upper(),
        base + _materialize(target_op["path"], values),  # base carries the server path
        params=query,
        headers={"x-kroker-example": "ok", **headers},
    )
    if target_reply.status_code >= 400:
        raise _DriverFailure(f"the target answered {target_reply.status_code} for the driven link")
    return used_placeholder


# ---- probes: the counting, the resolver and the driver, each without the stub or the machine ----


def test_known_placeholder_links_are_declared(tmp_path_factory):
    """A stale entry in KNOWN_PLACEHOLDER_LINKS would name a link that no longer exists."""
    _, document = _document("control-plane", tmp_path_factory.mktemp("placeholders"))
    stale = sorted(set(KNOWN_PLACEHOLDER_LINKS) - declared_links(document))
    assert not stale, (
        f"KNOWN_PLACEHOLDER_LINKS names links the contract no longer declares: {stale}"
    )


def test_transition_key_counts_only_declared_links():
    labels = {"GET /a": "a_op", "POST /b": "b_op"}
    declared = {("a_op", "200", "next", "b_op")}
    assert _covered_key("GET /a -> [200] next -> POST /b", labels, declared) == (
        "a_op",
        "200",
        "next",
        "b_op",
    )
    # schemathesis infers a transition between the same operations under a name the contract lacks
    assert _covered_key("GET /a -> [200] inferred_next -> POST /b", labels, declared) is None
    # the same name at another status is another transition
    assert _covered_key("GET /a -> [201] next -> POST /b", labels, declared) is None
    # a target the document does not have
    assert _covered_key("GET /a -> [200] next -> GET /zzz", labels, declared) is None
    assert _covered_key("no transition here", labels, declared) is None


def _expression(expression: str, **overrides: Any) -> tuple[str, bool]:
    options: dict[str, Any] = {
        "body": {"projects": [{"id": "p-1"}], "a": {"b": {"c": "deep"}}, "live": True, "n": 7},
        "sent": {"project_id": PLACEHOLDER},
        "status": 200,
        "headers": {"ETag": '"v1"'},
        "placeholders_allowed": False,
    }
    options.update(overrides)
    return _resolve(expression, **options)


def test_driver_resolves_the_expression_forms_the_contract_uses():
    assert _expression("$response.body#/projects/0/id") == ("p-1", False)  # list index
    assert _expression("$response.body#/a/b/c") == ("deep", False)  # nested object
    assert _expression("$response.body#/live") == ("true", False)  # JSON boolean
    assert _expression("$response.body#/n") == ("7", False)  # number
    assert _expression("$statusCode") == ("200", False)
    assert _expression("$request.path.project_id") == (PLACEHOLDER, True)
    assert _expression("$response.header.etag") == ('"v1"', False)  # case-insensitive


def test_driver_names_each_expression_it_cannot_resolve():
    refused = [
        "$response.body#/projects/9/id",  # index out of range
        "$response.body#/projects/x/id",  # a list indexed by a name
        "$response.body#/missing",  # no such field
        "$response.body#/a",  # an object is not a parameter
        "$request.path.missing",  # the source has no such path parameter
        "$request.query.limit",  # a form the driver does not know
        "$response.body#",  # no pointer at all
    ]
    for expression in refused:
        with pytest.raises(_DriverFailure):
            _expression(expression)
    with pytest.raises(_DriverFailure, match="no such header"):
        _expression("$response.header.X-Missing")


def test_driver_sends_a_placeholder_only_where_a_link_is_known_to():
    assert _expression("$response.header.X-Missing", placeholders_allowed=True) == (
        PLACEHOLDER,
        True,
    )
    with pytest.raises(_DriverFailure):
        _expression("$response.header.X-Missing", placeholders_allowed=False)


def test_driver_refuses_a_target_path_parameter_no_link_fills():
    assert _materialize("/projects/{project_id}/members", {"project_id": "7"}) == (
        "/projects/7/members"
    )
    with pytest.raises(_DriverFailure, match="project_id"):
        _materialize("/projects/{project_id}/members", {})
    with pytest.raises(_DriverFailure):
        _materialize("/files/{name}.json", {"name": "a"})


class _Reply:
    def __init__(self, status: int, body: Any, headers: dict[str, str] | None = None) -> None:
        self.status_code = status
        self._body = body
        self.headers = headers or {}

    def json(self) -> Any:
        if self._body is None:
            raise ValueError("no JSON body")
        return self._body


class _FakeSession:
    """Records every request and answers from a queue, so the driver runs with no stub."""

    def __init__(self, replies: list[_Reply]) -> None:
        self._replies = list(replies)
        self.calls: list[tuple[str, str, dict[str, str], dict[str, str]]] = []

    def request(self, method: str, url: str, params=None, headers=None) -> _Reply:
        self.calls.append((method, url, dict(params or {}), dict(headers or {})))
        return self._replies.pop(0)


def _synthetic_document() -> dict[str, Any]:
    return {
        "paths": {
            "/things/{thing_id}": {
                "get": {
                    "operationId": "things_get",
                    "responses": {
                        "200": {
                            "links": {
                                "item": {
                                    "operationId": "items_get",
                                    "parameters": {"item_id": "$response.body#/items/0/id"},
                                },
                                "revision": {
                                    "operationId": "items_update",
                                    "parameters": {
                                        "item_id": "$response.body#/items/0/id",
                                        "If-Match": "$response.header.ETag",
                                    },
                                },
                                "again": {
                                    "operationId": "things_get",
                                    "parameters": {"thing_id": "$request.path.thing_id"},
                                },
                            }
                        }
                    },
                }
            },
            "/items/{item_id}": {
                "get": {
                    "operationId": "items_get",
                    "parameters": [{"name": "item_id", "in": "path"}],
                    "responses": {"200": {}},
                },
                "put": {
                    "operationId": "items_update",
                    "parameters": [
                        {"name": "item_id", "in": "path"},
                        {"name": "If-Match", "in": "header"},
                    ],
                    "responses": {"200": {}},
                },
            },
        }
    }


def test_driver_feeds_the_target_from_the_source_answer_and_sends_nothing_else():
    document = _synthetic_document()
    before = copy.deepcopy(document)
    operations = _operations_by_id(document)
    session = _FakeSession([_Reply(200, {"items": [{"id": "i-9"}]}), _Reply(200, {})])
    placeholder = _drive_link(
        session, "http://stub", document, operations, ("things_get", "200", "item", "items_get")
    )
    assert placeholder is False
    assert session.calls[0][:2] == ("GET", "http://stub/things/qa-driver")
    assert session.calls[1][:2] == ("GET", "http://stub/items/i-9")
    assert document == before  # the driver reads the contract and never writes to it


def test_driver_sends_a_response_header_as_the_request_header():
    document = _synthetic_document()
    session = _FakeSession(
        [_Reply(200, {"items": [{"id": "i-9"}]}, {"ETag": "v3"}), _Reply(200, {})]
    )
    placeholder = _drive_link(
        session,
        "http://stub",
        document,
        _operations_by_id(document),
        ("things_get", "200", "revision", "items_update"),
    )
    assert placeholder is False
    assert session.calls[1][3]["If-Match"] == "v3"


def test_driver_names_a_placeholder_it_sends_for_a_source_path_id():
    document = _synthetic_document()
    session = _FakeSession([_Reply(200, {}), _Reply(200, {})])
    placeholder = _drive_link(
        session,
        "http://stub",
        document,
        _operations_by_id(document),
        ("things_get", "200", "again", "things_get"),
    )
    assert placeholder is True
    assert session.calls[1][1] == "http://stub/things/qa-driver"


def test_driver_names_a_link_whose_answer_lacks_the_value():
    document = _synthetic_document()
    session = _FakeSession([_Reply(200, {"items": []})])
    with pytest.raises(_DriverFailure, match="no such field"):
        _drive_link(
            session,
            "http://stub",
            document,
            _operations_by_id(document),
            ("things_get", "200", "item", "items_get"),
        )


def test_planes_are_served_by_separate_stubs_with_separate_logs(tmp_path_factory):
    stubs = {}
    try:
        for plane in ("control-plane", "ingest"):
            _, document = _document(plane, tmp_path_factory.mktemp(plane))
            stubs[plane] = start_stub(build_table(document, EXAMPLES / plane))
        assert stubs["control-plane"].port != stubs["ingest"].port
        session = _session()
        try:
            session.get(stubs["ingest"].base_url + "/probe-ingest", timeout=5)
        finally:
            session.close()
        assert stubs["control-plane"].requests() == ()
        assert stubs["ingest"].requests() == (("GET", "/probe-ingest"),)
    finally:
        for stub in stubs.values():
            stub.close()
