"""027 T214 (stage BE-4): the ingest client, sdlc.ingest.client, on its happy path.

The contract is .workspace/tmp/be4/t214/contract.md; the frozen document is api/ingest/openapi.yaml.
This file is qa-happy: every operation in scope answers its `ok` example through the real httpx
transport, served by the examples stub (tests/schemathesis/stub_server.py) of the bundled document,
and each request it sends is checked against the document's request schema. The recording
transport below wraps httpx's own transport through the client's public `transport=` parameter, so
the tests see the bytes that leave the client. The `published_*` operations are not in this task
(T511) and are not tested here.

Every test is RED until sdlc.ingest exists. sdlc.ingest* is imported lazily, inside helpers, so
each test is counted RED on its own. The stub and the bundle are built once per module.
"""

import asyncio
import inspect
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from scripts.contracts.bundle import BundleError, bundle, root_for
from sdlc.contracts.hints import EventHint
from sdlc.contracts.principals import AgentSessionRef, OnBehalfOf, Principal
from tests.schemathesis.stub_server import StubError, build_table, start_stub

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "api" / "examples" / "ingest"
TOKEN = "tok-t214-canary-0f3c9a"
BASE_PATH = "/ingest/v1"
DOCUMENT_URI = "urn:kroker:t214-ingest"
AT = datetime(2026, 12, 11, 16, 30, tzinfo=UTC)


# --- lazy imports: each test is RED on its own until the package exists -----------------------


def ingest() -> Any:
    """sdlc.ingest, the package whose surface the callers import."""
    import importlib

    return importlib.import_module("sdlc.ingest")


def client_module() -> Any:
    """sdlc.ingest.client: where the client and its errors live."""
    import importlib

    return importlib.import_module("sdlc.ingest.client")


# --- the examples and the request schemas of the bundled document -----------------------------


def ok_value(domain: str, operation: str) -> Any:
    """The value of an operation's `ok` example, as the document's examples carry it."""
    path = EXAMPLES / domain / f"{operation}.ok.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["value"]


def _escape(key: str) -> str:
    """One JSON pointer token: `~` and `/` escaped, as RFC 6901 writes them."""
    return key.replace("~", "~0").replace("/", "~1")


def request_validator(document: dict, path: str, method: str) -> Draft202012Validator:
    """The validator of the JSON request body an operation declares, through the bundle's own
    internal references (`#/components/...`), which resolve against the document itself."""
    pointer = (
        f"/paths/{_escape(path)}/{method}/requestBody/content/{_escape('application/json')}/schema"
    )
    registry = Registry().with_resource(
        DOCUMENT_URI, Resource.from_contents(document, default_specification=DRAFT202012)
    )
    return Draft202012Validator({"$ref": f"{DOCUMENT_URI}#{pointer}"}, registry=registry)


def assert_valid_request(document: dict, path: str, method: str, body: Any) -> None:
    """The body a client sent is one the document's request schema accepts."""
    errors = sorted(request_validator(document, path, method).iter_errors(body), key=str)
    assert not errors, [error.message for error in errors]


# --- the recording transport: httpx's own, with a record of every request ---------------------


@dataclass(frozen=True)
class Sent:
    method: str
    raw_path: str  # as it left the client: percent-encoding and query included
    authorization: str | None
    body: bytes


@dataclass
class Recording(httpx.AsyncBaseTransport):
    """Passes each request to httpx's transport and keeps what was sent, in order."""

    inner: httpx.AsyncHTTPTransport = field(default_factory=httpx.AsyncHTTPTransport)
    sent: list[Sent] = field(default_factory=list)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        self.sent.append(
            Sent(
                request.method,
                request.url.raw_path.decode("ascii"),
                request.headers.get("authorization"),
                request.content,
            )
        )
        return await self.inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self.inner.aclose()


def sent_json(recording: Recording, index: int = -1) -> Any:
    return json.loads(recording.sent[index].body)


# --- module fixtures: the bundle and the examples stub -----------------------------------------


@pytest.fixture(scope="module")
def document(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """The frozen ingest document, bundled the way test_schemathesis.py bundles a plane."""
    output = tmp_path_factory.mktemp("ingest-bundle") / "ingest.yaml"
    try:
        bundle(root_for("ingest"), output)
    except BundleError as error:
        pytest.fail(str(error))
    return yaml.safe_load(output.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def stub(document: dict):
    """The examples stub of the bundled document, on an ephemeral port, closed at the end."""
    try:
        table = build_table(document, EXAMPLES)
    except StubError as error:
        pytest.fail(str(error))
    server = start_stub(table)
    yield server
    server.close()


@pytest.fixture
def recording() -> Recording:
    return Recording()


def origin(stub) -> str:
    """The base URL a client is given: the stub's origin and the document's server path."""
    return stub.base_url + BASE_PATH


def run(coroutine):
    return asyncio.run(coroutine)


def hint_batch() -> list:
    """Two hints: one with every field, one whose optional run id is absent (None, so omitted)."""
    return [
        EventHint.model_validate(
            {"type": "run.started", "sequence": 1, "project_id": "prj_billing", "run_id": "run-1"}
        ),
        EventHint.model_validate(
            {
                "type": "message.posted",
                "sequence": 2,
                "project_id": "prj_billing",
                "thread_id": "cht_9f1",
                "message_id": "msg_7c2",
            }
        ),
    ]


def person() -> Principal:
    return Principal(id="usr_dana", kind="person", display_name="Dana")


# --- happy path -------------------------------------------------------------------------------


def test_h01_the_package_exports_the_client_and_its_errors_with_the_documented_defaults():
    module, package = client_module(), ingest()
    for name in (
        "IngestClient", "IngestError", "IngestNotFound", "IngestRefused", "IngestUnavailable",
        "IngestProtocolError", "IngestConfigError",
    ):  # fmt: skip
        assert hasattr(package, name), name
    for name in ("IngestNotFound", "IngestRefused", "IngestUnavailable", "IngestProtocolError"):
        assert issubclass(getattr(module, name), module.IngestError), name
    defaults = inspect.signature(module.IngestClient).parameters
    assert defaults["timeout_s"].default == 10.0
    assert defaults["attempts"].default == 3
    assert defaults["backoff_s"].default == 0.2
    assert defaults["transport"].default is None


def test_h02_post_hints_sends_the_batch_and_answers_the_ok_example(stub, document, recording):
    async def go():
        async with ingest().IngestClient(origin(stub), TOKEN, transport=recording) as client:
            return await client.post_hints(hint_batch())

    answer = run(go())
    assert answer == ok_value("hints", "hints_postHints")
    (sent,) = recording.sent
    assert (sent.method, sent.raw_path) == ("POST", f"{BASE_PATH}/events")
    assert sent.authorization == f"Bearer {TOKEN}"
    body = sent_json(recording)
    assert_valid_request(document, "/events", "post", body)
    assert body["hints"][0] == {
        "type": "run.started", "sequence": 1, "project_id": "prj_billing", "run_id": "run-1",
    }  # fmt: skip
    assert "run_id" not in body["hints"][1], "a None field is omitted, not sent as null"


def test_h03_post_heartbeat_sends_the_payload_and_answers_the_ok_example(stub, document, recording):
    async def go():
        async with ingest().IngestClient(origin(stub), TOKEN, transport=recording) as client:
            return await client.post_heartbeat(
                at=AT, version="1.4.2", status="healthy", health={"queue_depth": 0}
            )

    assert run(go()) == ok_value("hints", "hints_postHeartbeat")
    (sent,) = recording.sent
    assert (sent.method, sent.raw_path) == ("POST", f"{BASE_PATH}/heartbeat")
    body = sent_json(recording)
    assert_valid_request(document, "/heartbeat", "post", body)
    assert datetime.fromisoformat(body["at"].replace("Z", "+00:00")) == AT
    assert (body["version"], body["status"], body["health"]) == (
        "1.4.2",
        "healthy",
        {"queue_depth": 0},
    )


def test_h04_post_audit_with_a_person_principal_answers_the_created_example(
    stub, document, recording
):
    async def go():
        async with ingest().IngestClient(origin(stub), TOKEN, transport=recording) as client:
            return await client.post_audit(
                principal=person(),
                channel="gateway",
                action="policy.update",
                object="pol_42",
                at=AT,
                project="prj_billing",
                policy_diff={"before": {"tier": "free"}, "after": {"tier": "pro"}},
            )

    assert run(go()) == ok_value("hints", "hints_postAudit")
    (sent,) = recording.sent
    assert (sent.method, sent.raw_path) == ("POST", f"{BASE_PATH}/audit")
    body = sent_json(recording)
    assert_valid_request(document, "/audit", "post", body)
    assert body["principal"] == {"id": "usr_dana", "kind": "person", "display_name": "Dana"}
    assert (body["channel"], body["action"], body["object"]) == (
        "gateway",
        "policy.update",
        "pol_42",
    )
    assert body["project"] == "prj_billing"
    assert body["policy_diff"] == {"before": {"tier": "free"}, "after": {"tier": "pro"}}


def test_h05_post_audit_with_an_agent_session_principal_sends_its_session_part(
    stub, document, recording
):
    session = Principal(
        id="ses_01j9abc01",
        kind="agent_session",
        agent_session=AgentSessionRef(
            role="builder", on_behalf_of=OnBehalfOf(type="person", id="usr_dana")
        ),
    )

    async def go():
        async with ingest().IngestClient(origin(stub), TOKEN, transport=recording) as client:
            return await client.post_audit(
                principal=session, channel="automation", action="board.claim",
                object="task-7", at=AT,
            )  # fmt: skip

    assert run(go()) == ok_value("hints", "hints_postAudit")
    body = sent_json(recording)
    assert_valid_request(document, "/audit", "post", body)
    assert body["principal"]["agent_session"] == {
        "role": "builder", "on_behalf_of": {"type": "person", "id": "usr_dana"},
    }  # fmt: skip
    assert body.get("project") is None and body.get("policy_diff") is None


LOOKUPS = [
    pytest.param(
        "get_agent_access",
        ("prj_billing",),
        "/projects/prj_billing/agent-access",
        "lookups_getAgentAccess",
        id="agent-access",
    ),  # fmt: skip
    pytest.param(
        "resolve_secret_ref",
        ("company/anthropic-key",),
        "/secret-refs/company%2Fanthropic-key",
        "lookups_resolveSecretRef",
        id="secret-ref",
    ),  # fmt: skip
    pytest.param(
        "get_run_as",
        ("aut_nightly_sync",),
        "/automations/aut_nightly_sync/run-as",
        "lookups_getRunAs",
        id="run-as",
    ),  # fmt: skip
    pytest.param(
        "get_agent_session",
        ("ses_01j9abc01",),
        "/agent-sessions/ses_01j9abc01",
        "lookups_getAgentSession",
        id="agent-session",
    ),  # fmt: skip
    pytest.param(
        "get_brain_space_permissions",
        ("prj_billing",),
        "/projects/prj_billing/brain-spaces",
        "lookups_getBrainSpacePermissions",
        id="brain-spaces",
    ),  # fmt: skip
    pytest.param(
        "get_quota_settings",
        ("prj_billing",),
        "/projects/prj_billing/quotas",
        "lookups_getQuotaSettings",
        id="quotas",
    ),  # fmt: skip
]


@pytest.mark.parametrize(("method", "args", "path", "operation"), LOOKUPS)
def test_h06_each_lookup_is_a_get_with_the_bearer_token_that_answers_its_ok_example(
    stub, recording, method, args, path, operation
):
    async def go():
        async with ingest().IngestClient(origin(stub), TOKEN, transport=recording) as client:
            return await getattr(client, method)(*args)

    assert run(go()) == ok_value("lookups", operation)
    (sent,) = recording.sent
    assert (sent.method, sent.raw_path) == ("GET", BASE_PATH + path)
    assert sent.authorization == f"Bearer {TOKEN}"
    assert sent.body == b"", "a GET carries no body"


@pytest.mark.parametrize(
    ("ref", "encoded"),
    [
        ("company/anthropic-key", "company%2Fanthropic-key"),
        ("project/prj_billing/anthropic_key", "project%2Fprj_billing%2Fanthropic_key"),
    ],
)
def test_h07_a_secret_reference_is_percent_encoded_whole_as_one_path_segment(
    stub, recording, ref, encoded
):
    async def go():
        async with ingest().IngestClient(origin(stub), TOKEN, transport=recording) as client:
            return await client.resolve_secret_ref(ref)

    run(go())
    (sent,) = recording.sent
    assert sent.raw_path == f"{BASE_PATH}/secret-refs/{encoded}"


def test_h08_a_trailing_slash_on_the_base_url_does_not_double_the_path(stub, recording):
    async def go():
        base = origin(stub) + "/"
        async with ingest().IngestClient(base, TOKEN, transport=recording) as client:
            return await client.get_quota_settings("prj_billing")

    assert run(go()) == ok_value("lookups", "lookups_getQuotaSettings")
    (sent,) = recording.sent
    assert sent.raw_path == f"{BASE_PATH}/projects/prj_billing/quotas"


def test_h09_from_env_reads_the_url_and_the_token_and_repr_never_shows_the_token(stub, recording):
    env = {"KROKER_INGEST_URL": origin(stub), "KROKER_INGEST_TOKEN": TOKEN}

    async def go():
        client = ingest().IngestClient.from_env(env, transport=recording)
        async with client:
            assert TOKEN not in repr(client), "the token must never appear in repr"
            return await client.get_run_as("aut_nightly_sync")

    assert run(go()) == ok_value("lookups", "lookups_getRunAs")
    (sent,) = recording.sent
    assert sent.authorization == f"Bearer {TOKEN}"
    assert sent.raw_path == f"{BASE_PATH}/automations/aut_nightly_sync/run-as"


def test_h10_the_client_is_an_async_context_manager_that_answers_inside_it(stub):
    async def go():
        async with ingest().IngestClient(origin(stub), TOKEN) as client:
            return await client.get_agent_session("ses_01j9abc01")

    assert run(go()) == ok_value("lookups", "lookups_getAgentSession")


def test_h11_the_default_transport_reaches_the_stub_with_the_bearer_token(stub):
    async def go():
        async with ingest().IngestClient(origin(stub), TOKEN) as client:
            return await client.get_brain_space_permissions("prj_billing")

    assert run(go()) == ok_value("lookups", "lookups_getBrainSpacePermissions")
    assert ("GET", f"{BASE_PATH}/projects/prj_billing/brain-spaces") in stub.requests()
