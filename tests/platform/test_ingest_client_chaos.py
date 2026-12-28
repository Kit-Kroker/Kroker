"""T214 (qa-chaos): the ingest client's edges, against `.workspace/tmp/be4/t214/contract.md`.

Attacks: configuration from the environment, token leaks (repr, messages, chains, logs), redirects,
the status-to-error map, transport errors, the retry counts and the backoff between them, the
post_audit rule (only a request that certainly never left is retried), per-try timeouts against a
local socket that never answers, bad bodies, bad path parameters, and concurrent callers.

Each test imports `sdlc.ingest*` lazily, so it is RED on its own until T214 lands. Timing tests
use a local socket server (real httpx timeouts); the rest use `httpx.MockTransport`.
"""

import asyncio
import importlib
import json
import logging
import socket
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

BASE = "https://ingest.example.test/ingest/v1"
TOKEN = "CHAOS-INGEST-TOKEN-4c2e9a"
PROJECT = "prj_billing"
AT = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
IDEMPOTENT_GET = (
    "get_agent_access",
    "resolve_secret_ref",
    "get_run_as",
    "get_agent_session",
    "get_brain_space_permissions",
    "get_quota_settings",
)
WRITES = ("post_hints", "post_heartbeat", "post_audit")
OPS = (*IDEMPOTENT_GET, *WRITES)
IDEMPOTENT = (*IDEMPOTENT_GET, "post_hints", "post_heartbeat")
SUCCESS = {"post_hints": 202, "post_heartbeat": 200, "post_audit": 201}
SUCCESS.update({name: 200 for name in IDEMPOTENT_GET})
OK = (200, {"ok": True})


# --- helpers -----------------------------------------------------------------------------------


def _mod() -> Any:
    """sdlc.ingest.client, imported here so that each test is counted RED on its own."""
    return importlib.import_module("sdlc.ingest.client")


def _chain_text(exc: BaseException) -> str:
    """Every message along an exception's chain. A `from None` chain ends here, as it should."""
    parts: list[str] = []
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        parts += [type(cur).__name__, str(cur), repr(cur)]
        cur = cur.__cause__ or (None if cur.__suppress_context__ else cur.__context__)
    return "\n".join(parts)


def _problem(status: int, code: Any, detail: str = "refused") -> dict[str, Any]:
    return {
        "type": "https://kroker.dev/problems/chaos",
        "title": "Chaos",
        "status": status,
        "code": code,
        "detail": detail,
        "instance": "/ingest/v1/chaos",
    }


class Script:
    """A MockTransport handler. It answers each request from a script (the last answer repeats),
    records every request and the time it arrived. An answer is (status, body[, headers]) where
    body is bytes or a JSON value, or an exception to raise instead of answering."""

    def __init__(self, *answers: Any) -> None:
        assert answers, "a script needs at least one answer"
        self.answers = answers
        self.requests: list[httpx.Request] = []
        self.times: list[float] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.times.append(time.monotonic())
        answer = self.answers[min(len(self.requests), len(self.answers)) - 1]
        if isinstance(answer, BaseException):
            raise answer
        status, body, *rest = answer
        headers = rest[0] if rest else {}
        if isinstance(body, bytes):
            return httpx.Response(status, content=body, headers=headers)
        return httpx.Response(status, json=body, headers=headers)


def _client(
    script: Script, *, attempts: int = 3, backoff_s: float = 0.001, timeout_s: float = 10.0
):
    return _mod().IngestClient(
        BASE, TOKEN, timeout_s=timeout_s, attempts=attempts, backoff_s=backoff_s,
        transport=httpx.MockTransport(script),
    )  # fmt: skip


def _hint() -> Any:
    """A valid EventHint, built through the sdlc contract models."""
    hints = importlib.import_module("sdlc.contracts.hints")
    return hints.EventHint.model_validate(
        {"type": "run.started", "sequence": 1, "project_id": PROJECT, "run_id": "run-1"}
    )


def _principal() -> Any:
    principals = importlib.import_module("sdlc.contracts.principals")
    return principals.Principal(id="usr_a", kind="person", display_name="Ada")


# Each operation with valid arguments: the call the retry and error rules are judged on.
SAMPLE: dict[str, Callable[[Any], Any]] = {
    "post_hints": lambda c: c.post_hints([_hint()]),
    "post_heartbeat": lambda c: c.post_heartbeat(
        at=AT, version="1.0.0", status="healthy", health={"queue": 0}
    ),
    "post_audit": lambda c: c.post_audit(
        principal=_principal(), channel="automation", action="policy.set", object="pol_1", at=AT
    ),
    "get_agent_access": lambda c: c.get_agent_access(PROJECT),
    "resolve_secret_ref": lambda c: c.resolve_secret_ref("company/x"),
    "get_run_as": lambda c: c.get_run_as("aut_1"),
    "get_agent_session": lambda c: c.get_agent_session("ses_1"),
    "get_brain_space_permissions": lambda c: c.get_brain_space_permissions(PROJECT),
    "get_quota_settings": lambda c: c.get_quota_settings(PROJECT),
}


async def _call(client: Any, name: str) -> Any:
    return await SAMPLE[name](client)


def _err(name: str) -> type:
    return getattr(_mod(), name)


class Silent:
    """A local TCP server that accepts connections and never answers, or answers with `reply`
    after it has read the request. It keeps every connection until `close()`."""

    def __init__(self, reply: bytes | None = None) -> None:
        self.reply = reply
        self.accepted = 0
        self.held: list[socket.socket] = []
        self.listener = socket.create_server(("127.0.0.1", 0), backlog=16)
        self.listener.settimeout(0.1)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.listener.getsockname()[1]}/ingest/v1"

    def _accept(self) -> None:
        while not self.stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except (TimeoutError, OSError):
                continue
            self.accepted += 1
            if self.reply is not None:
                conn.settimeout(5)
                conn.recv(65536)
                conn.sendall(self.reply)
            self.held.append(conn)

    def close(self) -> None:
        self.stop.set()
        self.thread.join(5)
        for conn in self.held:
            conn.close()
        self.listener.close()


def _gaps(times: list[float]) -> list[float]:
    return [later - earlier for earlier, later in zip(times, times[1:], strict=False)]


# --- configuration: from_env ------------------------------------------------------------------


@pytest.mark.parametrize(
    "env,variable",
    [
        ({"KROKER_INGEST_TOKEN": TOKEN}, "KROKER_INGEST_URL"),
        ({"KROKER_INGEST_URL": "   ", "KROKER_INGEST_TOKEN": TOKEN}, "KROKER_INGEST_URL"),
        ({"KROKER_INGEST_URL": BASE}, "KROKER_INGEST_TOKEN"),
        ({"KROKER_INGEST_URL": BASE, "KROKER_INGEST_TOKEN": "  \n"}, "KROKER_INGEST_TOKEN"),
    ],
    ids=["url-missing", "url-blank", "token-missing", "token-blank"],
)
def test_c01_a_missing_or_blank_variable_is_named_and_the_token_is_not_quoted(env, variable):
    with pytest.raises(_err("IngestConfigError")) as info:
        _mod().IngestClient.from_env(env)
    text = _chain_text(info.value)
    assert variable in text
    assert TOKEN not in text


@pytest.mark.parametrize(
    "url",
    ["ftp://ingest.example.test/ingest/v1", "file:///etc/passwd", "ingest.example.test/ingest/v1",
     "//ingest.example.test/ingest/v1", "javascript:alert(1)", "https:/ingest.example.test"],
)  # fmt: skip
def test_c02_a_url_that_is_not_http_or_https_is_a_config_error(url):
    with pytest.raises(_err("IngestConfigError")) as info:
        _mod().IngestClient.from_env({"KROKER_INGEST_URL": url, "KROKER_INGEST_TOKEN": TOKEN})
    assert TOKEN not in _chain_text(info.value)


@pytest.mark.parametrize("url", ["https://h.example/ingest/v1", "http://127.0.0.1:8080/ingest/v1/"])
def test_c03_an_http_or_https_url_is_accepted(url):
    client = _mod().IngestClient.from_env({"KROKER_INGEST_URL": url, "KROKER_INGEST_TOKEN": TOKEN})
    assert client is not None


@pytest.mark.asyncio
async def test_c04_from_env_passes_keyword_arguments_through_to_the_client():
    script = Script((503, {"detail": "down"}))
    env = {"KROKER_INGEST_URL": BASE, "KROKER_INGEST_TOKEN": TOKEN}
    async with _mod().IngestClient.from_env(
        env, transport=httpx.MockTransport(script), attempts=2, backoff_s=0.001
    ) as client:
        with pytest.raises(_err("IngestUnavailable")):
            await client.get_agent_access(PROJECT)
    assert len(script.requests) == 2


def test_c05_from_env_without_a_mapping_reads_the_process_environment(monkeypatch):
    monkeypatch.setenv("KROKER_INGEST_URL", BASE)
    monkeypatch.setenv("KROKER_INGEST_TOKEN", TOKEN)
    assert _mod().IngestClient.from_env() is not None


# --- token: repr, errors, logs, headers ------------------------------------------------------


def test_c06_repr_and_str_never_show_the_token():
    direct = _client(Script(OK))
    via_env = _mod().IngestClient.from_env(
        {"KROKER_INGEST_URL": BASE, "KROKER_INGEST_TOKEN": TOKEN}
    )
    for client in (direct, via_env):
        shown = repr(client) + str(client) + f"{client}"
        assert TOKEN not in shown


_LEAK_SCENARIOS = {
    "transport-error-echoes-token": (Script(httpx.ConnectError(f"refused, {TOKEN}")), 1),
    "5xx-body-echoes-token": (Script((500, {"detail": TOKEN})), 1),
    "404-detail-echoes-token": (Script((404, _problem(404, "not_found", TOKEN))), 1),
    "422-detail-echoes-token": (Script((422, _problem(422, "validation_failed", TOKEN))), 1),
    "200-bad-body-echoes-token": (Script((200, f"not json {TOKEN}".encode())), 1),
    "wrong-status-echoes-token": (Script((201, {"x": TOKEN})), 1),
    "redirect-location-echoes-token": (
        Script((301, b"", {"location": f"https://h.example/?t={TOKEN}"})), 1),
}  # fmt: skip


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", list(_LEAK_SCENARIOS))
async def test_c07_no_error_message_or_chain_holds_the_token(scenario):
    script, _ = _LEAK_SCENARIOS[scenario]
    async with _client(script, attempts=2) as client:
        with pytest.raises(_mod().IngestError) as info:
            await client.get_agent_access(PROJECT)
    text = _chain_text(info.value)
    assert TOKEN not in text
    assert TOKEN not in repr(info.value.__dict__)


@pytest.mark.asyncio
async def test_c08_no_log_record_holds_the_token(caplog):
    caplog.set_level(logging.DEBUG)
    script = Script(
        httpx.ReadError(f"reset with {TOKEN}"), (503, {"detail": TOKEN}), (202, {"accepted": 1})
    )
    async with _client(script, attempts=3) as client:
        await client.post_hints([_hint()])
        with pytest.raises(_mod().IngestError):
            await client.get_agent_access(PROJECT)
    assert TOKEN not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("name", OPS)
async def test_c09_every_request_carries_the_bearer_token(name):
    script = Script((202, {"accepted": 1}), (200, {"ok": True}), (201, {"ok": True}))
    async with _client(script) as client:
        for _ in range(3):
            try:
                await _call(client, name)
            except _mod().IngestError:
                pass
    assert script.requests
    for request in script.requests:
        assert request.headers.get("authorization") == f"Bearer {TOKEN}"


@pytest.mark.asyncio
async def test_c10_aclose_twice_is_harmless_and_the_context_manager_closes():
    client = _client(Script(OK))
    await client.aclose()
    await client.aclose()
    async with _client(Script(OK)) as inner:
        assert inner is not None


# --- redirects ----------------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [301, 303, 307, 308])
@pytest.mark.parametrize("name", ["get_agent_access", "post_hints", "post_audit"])
async def test_c11_a_redirect_is_a_protocol_error_and_is_never_followed(status, name):
    script = Script(
        (status, b"", {"location": "https://evil.example/steal"}), OK,
    )  # fmt: skip
    async with _client(script) as client:
        with pytest.raises(_err("IngestProtocolError")):
            await _call(client, name)
    assert len(script.requests) == 1
    assert all(request.url.host != "evil.example" for request in script.requests)


# --- status-to-error map and retry counts --------------------------------------------------------

STATUS_CLASS = {
    **dict.fromkeys([400, 401, 403, 409, 410, 413, 422, 451], "IngestRefused"),
    404: "IngestNotFound",
    **dict.fromkeys([408, 429, 500, 502, 503, 504], "IngestUnavailable"),
}  # fmt: skip


@pytest.mark.asyncio
@pytest.mark.parametrize("status", sorted(STATUS_CLASS))
@pytest.mark.parametrize("name", ["get_agent_access", "post_hints", "post_audit"])
async def test_c12_each_status_maps_to_its_error_and_retries_only_where_allowed(status, name):
    code = "not_found" if status == 404 else "chaos_code"
    script = Script((status, _problem(status, code)))
    async with _client(script, attempts=3) as client:
        with pytest.raises(_err(STATUS_CLASS[status])) as info:
            await _call(client, name)
    assert info.value.status == status
    retried = STATUS_CLASS[status] == "IngestUnavailable" and name in IDEMPOTENT
    assert len(script.requests) == (3 if retried else 1)


@pytest.mark.asyncio
async def test_c13_status_and_code_come_from_the_problem_document():
    async with _client(Script((422, _problem(422, "validation_failed")))) as client:
        with pytest.raises(_err("IngestRefused")) as info:
            await client.post_hints([_hint()])
    assert info.value.status == 422
    assert info.value.code == "validation_failed"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer",
    [
        (404, b"<html>gone</html>"),
        (422, [1, 2]),
        (409, b""),
        (400, _problem(400, 123)),
        (400, _problem(400, ["x"])),
        (400, _problem(400, None)),
    ],
    ids=["404-html", "422-array", "409-empty", "400-int-code", "400-list-code", "400-null-code"],
)
async def test_c14_a_code_is_none_unless_the_problem_document_gives_a_string(answer):
    async with _client(Script(answer)) as client:
        with pytest.raises(_mod().IngestError) as info:
            await client.get_agent_access(PROJECT)
    assert info.value.code is None


@pytest.mark.asyncio
async def test_c15_a_5xx_with_an_html_body_is_unavailable_with_no_code():
    async with _client(Script((500, b"<html>boom</html>")), attempts=1) as client:
        with pytest.raises(_err("IngestUnavailable")) as info:
            await client.get_agent_access(PROJECT)
    assert info.value.status == 500
    assert info.value.code is None


TRANSPORT_ERRORS = [
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.ReadTimeout,
    httpx.WriteTimeout,
    httpx.PoolTimeout,
    httpx.ReadError,
    httpx.WriteError,
]


@pytest.mark.asyncio
@pytest.mark.parametrize("error", TRANSPORT_ERRORS, ids=lambda e: e.__name__)
@pytest.mark.parametrize("name", IDEMPOTENT)
async def test_c16_a_transport_error_is_unavailable_and_idempotent_calls_retry(error, name):
    script = Script(error("chaos"))
    async with _client(script, attempts=3) as client:
        with pytest.raises(_err("IngestUnavailable")) as info:
            await _call(client, name)
    assert info.value.status is None
    assert info.value.code is None
    assert len(script.requests) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [httpx.ConnectError, httpx.ConnectTimeout], ids=lambda e: e.__name__
)
async def test_c17_post_audit_retries_a_connect_error_and_only_that(error):
    script = Script(error("chaos"), (201, {"id": 1, "at": "2026-12-28T10:00:00Z"}))
    async with _client(script, attempts=3) as client:
        result = await client.post_audit(
            principal=_principal(), channel="automation", action="policy.set", object="pol_1", at=AT
        )
    assert result == {"id": 1, "at": "2026-12-28T10:00:00Z"}
    assert len(script.requests) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer",
    [
        httpx.ReadTimeout("chaos"),
        httpx.WriteTimeout("chaos"),
        httpx.WriteError("chaos"),
        httpx.ReadError("chaos"),
        httpx.PoolTimeout("chaos"),
        (500, {"detail": "boom"}),
        (503, {"detail": "down"}),
        (408, {"detail": "slow"}),
        (429, {"detail": "busy"}),
    ],
    ids=["read-timeout", "write-timeout", "write-error", "read-error", "pool-timeout",
         "500", "503", "408", "429"],
)  # fmt: skip
async def test_c18_post_audit_never_retries_after_a_request_may_have_left(answer):
    script = Script(answer, (201, {"id": 1, "at": "2026-12-28T10:00:00Z"}))
    async with _client(script, attempts=3) as client:
        with pytest.raises(_err("IngestUnavailable")):
            await client.post_audit(
                principal=_principal(), channel="automation", action="policy.set",
                object="pol_1", at=AT,
            )  # fmt: skip
    assert len(script.requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["post_hints", "post_heartbeat", "get_agent_access"])
async def test_c19_an_idempotent_call_recovers_after_two_unavailable_answers(name):
    script = Script(httpx.ConnectError("x"), (503, {"detail": "down"}), SUCCESS_BODY[name])
    async with _client(script, attempts=3) as client:
        result = await _call(client, name)
    assert isinstance(result, dict)
    assert len(script.requests) == 3


SUCCESS_BODY = {
    "post_hints": (202, {"accepted": 1}),
    "post_heartbeat": (200, {"recorded_at": "2026-12-28T10:00:00Z", "status": "healthy"}),
    "get_agent_access": (200, {"project_id": PROJECT, "items": []}),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("name", OPS)
async def test_c20_one_attempt_means_one_request(name):
    script = Script((503, {"detail": "down"}))
    async with _client(script, attempts=1) as client:
        with pytest.raises(_err("IngestUnavailable")):
            await _call(client, name)
    assert len(script.requests) == 1


@pytest.mark.asyncio
async def test_c21_the_last_failure_is_the_one_reported_when_attempts_run_out():
    script = Script(
        (500, {"detail": "first"}), (502, {"detail": "second"}), (503, {"detail": "last"})
    )
    async with _client(script, attempts=3) as client:
        with pytest.raises(_err("IngestUnavailable")) as info:
            await client.get_agent_access(PROJECT)
    assert info.value.status == 503
    assert len(script.requests) == 3


@pytest.mark.asyncio
async def test_c22_a_refusal_after_an_unavailable_answer_is_not_retried():
    script = Script((503, {"detail": "down"}), (404, _problem(404, "not_found")), OK)
    async with _client(script, attempts=3) as client:
        with pytest.raises(_err("IngestNotFound")):
            await client.get_agent_access(PROJECT)
    assert len(script.requests) == 2


@pytest.mark.asyncio
async def test_c23_backoff_grows_between_retries_from_backoff_s():
    script = Script((503, {}), (503, {}), (503, {}), (503, {}))
    started = time.monotonic()
    async with _client(script, attempts=4, backoff_s=0.1) as client:
        with pytest.raises(_err("IngestUnavailable")):
            await client.get_agent_access(PROJECT)
    gaps = _gaps(script.times)
    assert len(gaps) == 3
    assert gaps[0] >= 0.08
    assert gaps[1] >= 0.16
    assert gaps[2] >= 0.32
    assert gaps[2] >= 2 * gaps[0]
    assert time.monotonic() - started < 5


# --- wrong success statuses and bad bodies ----------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name,wrong",
    [
        (name, status)
        for name in OPS
        for status in (200, 201, 202, 204)
        if status != SUCCESS.get(name, 200)
    ],
)  # fmt: skip
async def test_c24_a_wrong_success_status_is_a_protocol_error_and_not_retried(name, wrong):
    body = b"" if wrong == 204 else {"accepted": 1, "id": 1, "ok": True}
    script = Script((wrong, body))
    async with _client(script, attempts=3) as client:
        with pytest.raises(_err("IngestProtocolError")):
            await _call(client, name)
    assert len(script.requests) == 1


BAD_SUCCESS_BODIES = [
    (b"", "empty"),
    (b"not json", "text"),
    (b"[1, 2]", "array"),
    (b"null", "null"),
    (b'"just a string"', "string"),
    (b"\xff\xfe\x00", "not-utf8"),
    (b"NaN", "nan"),
    (b"[" * 100000, "deep-nesting"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("body,_", BAD_SUCCESS_BODIES, ids=[i for _, i in BAD_SUCCESS_BODIES])
async def test_c25_a_success_body_that_is_not_a_json_object_is_a_protocol_error(body, _):
    async with _client(Script((200, body))) as client:
        with pytest.raises(_err("IngestProtocolError")):
            await client.get_agent_access(PROJECT)


# --- timeouts against a local socket that never answers ---------------------------------------


@pytest.mark.asyncio
async def test_c26_timeout_s_bounds_each_try_and_every_try_is_made():
    server = Silent()
    try:
        async with _mod().IngestClient(
            server.base, TOKEN, timeout_s=0.3, attempts=3, backoff_s=0.01
        ) as client:
            started = time.monotonic()
            with pytest.raises(_err("IngestUnavailable")):
                await client.get_agent_access(PROJECT)
            elapsed = time.monotonic() - started
    finally:
        server.close()
    assert server.accepted == 3
    assert 0.8 <= elapsed < 5


@pytest.mark.asyncio
async def test_c27_post_audit_times_out_once_and_is_not_retried():
    server = Silent()
    try:
        async with _mod().IngestClient(
            server.base, TOKEN, timeout_s=0.3, attempts=3, backoff_s=0.01
        ) as client:
            with pytest.raises(_err("IngestUnavailable")):
                await client.post_audit(
                    principal=_principal(), channel="automation", action="policy.set",
                    object="pol_1", at=AT,
                )  # fmt: skip
    finally:
        server.close()
    assert server.accepted == 1


@pytest.mark.asyncio
async def test_c28_a_body_that_stalls_midway_is_a_timeout_not_a_protocol_error():
    server = Silent(
        reply=b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n{"
    )
    try:
        async with _mod().IngestClient(
            server.base, TOKEN, timeout_s=0.3, attempts=1, backoff_s=0.01
        ) as client:
            with pytest.raises(_err("IngestUnavailable")):
                await client.get_agent_access(PROJECT)
    finally:
        server.close()


@pytest.mark.asyncio
async def test_c29_a_refused_connection_is_unavailable_with_no_status():
    probe = socket.create_server(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    async with _mod().IngestClient(
        f"http://127.0.0.1:{port}/ingest/v1", TOKEN, timeout_s=2, attempts=2, backoff_s=0.01
    ) as client:
        with pytest.raises(_err("IngestUnavailable")) as info:
            await client.get_agent_access(PROJECT)
    assert info.value.status is None
    assert TOKEN not in _chain_text(info.value)


# --- path parameters ---------------------------------------------------------------------------

BAD_PATH = {
    "get_agent_access": [
        "",
        "prj_",
        "prj",
        "PRJ_a",
        "prj_a/b",
        "prj_a b",
        "prj_a\n",
        "prj_\u00e4",
        "prj_a?x=1",
        "prj_a#x",
        "prj_a%2Fb",
        " prj_a",
        "../prj_a",
        "usr_a",
        "prj_a.b",
    ],  # fmt: skip
    "get_brain_space_permissions": ["", "prj_", "prj_a/b", "prj_a\n", "usr_a"],
    "get_quota_settings": ["", "prj_", "prj_a/b", "prj_a\n", "usr_a"],
    "get_run_as": ["", "aut_", "aut", "ses_a", "aut_a/b", "aut_a\n", "../aut_a", "AUT_a"],
    "get_agent_session": ["", "ses_", "ses", "prj_a", "ses_a/b", "ses_a\n", "ses_a?x=1"],
    "resolve_secret_ref": [
        "",
        "company/",
        "company/X",
        "company/x/y",
        "company//x",
        "project/a/b/c",
        "project/a",
        "secret/x",
        "company/x%2Fy",
        "company/x?y",
        "../company/x",
        "company/../x",
        "company/x\n",
        " company/x",
        "company/x ",
        "company/-x",
    ],  # fmt: skip
}
BAD_PARAM_CASES = [(name, value) for name, values in BAD_PATH.items() for value in values]


@pytest.mark.asyncio
@pytest.mark.parametrize("name,value", BAD_PARAM_CASES)
async def test_c30_a_bad_path_parameter_is_refused_before_anything_is_sent(name, value):
    script = Script(OK)
    async with _client(script) as client:
        with pytest.raises(ValueError):
            await getattr(client, name)(value)
    assert script.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("name", list(BAD_PATH))
@pytest.mark.parametrize("value", [None, 5, b"prj_a"], ids=["none", "int", "bytes"])
async def test_c31_a_path_parameter_that_is_not_text_is_refused_as_a_value_error(name, value):
    script = Script(OK)
    async with _client(script) as client:
        with pytest.raises(ValueError):
            await getattr(client, name)(value)
    assert script.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name,value,path",
    [
        ("resolve_secret_ref", "company/x", "/ingest/v1/secret-refs/company%2Fx"),
        (
            "resolve_secret_ref",
            "project/alpha/beta",
            "/ingest/v1/secret-refs/project%2Falpha%2Fbeta",
        ),
        ("get_agent_access", "prj_a-b_C9", "/ingest/v1/projects/prj_a-b_C9/agent-access"),
        ("get_run_as", "aut_1", "/ingest/v1/automations/aut_1/run-as"),
        ("get_agent_session", "ses_1", "/ingest/v1/agent-sessions/ses_1"),
    ],
)  # fmt: skip
async def test_c32_a_valid_path_parameter_is_percent_encoded_whole(name, value, path):
    script = Script(OK)
    async with _client(script) as client:
        await getattr(client, name)(value)
    assert script.requests[0].url.raw_path.decode() == path


@pytest.mark.asyncio
async def test_c33_base_url_with_or_without_trailing_slash_sends_the_same_path():
    paths = []
    for base in (BASE, BASE + "/"):
        script = Script(OK)
        async with _mod().IngestClient(
            base, TOKEN, transport=httpx.MockTransport(script)
        ) as client:
            await client.get_quota_settings(PROJECT)
        paths.append(script.requests[0].url.raw_path)
    assert paths[0] == paths[1] == b"/ingest/v1/projects/prj_billing/quotas"


# --- request inputs ----------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("hints", [[], ()], ids=["list", "tuple"])
async def test_c34_an_empty_hint_batch_is_a_value_error_and_nothing_is_sent(hints):
    script = Script((202, {"accepted": 1}))
    async with _client(script) as client:
        with pytest.raises(ValueError):
            await client.post_hints(hints)
    assert script.requests == []


@pytest.mark.asyncio
async def test_c35_none_fields_are_omitted_from_the_hint_body():
    hints = importlib.import_module("sdlc.contracts.hints")
    hint = hints.EventHint.model_validate(
        {
            "type": "session.state_changed",
            "sequence": 2,
            "project_id": PROJECT,
            "session_id": "ses_1",
        }
    )
    script = Script((202, {"accepted": 1}))
    async with _client(script) as client:
        await client.post_hints([hint])
    body = json.loads(script.requests[0].content)
    assert body == {
        "hints": [{"type": "session.state_changed", "sequence": 2, "project_id": PROJECT,
                   "session_id": "ses_1"}],
    }  # fmt: skip


@pytest.mark.asyncio
async def test_c36_a_naive_audit_time_is_a_value_error_and_nothing_is_sent():
    script = Script((201, {"id": 1, "at": "2026-12-28T10:00:00Z"}))
    async with _client(script) as client:
        with pytest.raises(ValueError):
            await client.post_audit(
                principal=_principal(), channel="automation", action="policy.set",
                object="pol_1", at=datetime(2026, 12, 28, 10, 0),
            )  # fmt: skip
    assert script.requests == []


@pytest.mark.asyncio
async def test_c37_an_aware_audit_time_with_an_offset_is_sent_with_that_offset():
    script = Script((201, {"id": 1, "at": "2026-12-28T10:00:00Z"}))
    at = datetime(2026, 12, 28, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    async with _client(script) as client:
        await client.post_audit(
            principal=_principal(), channel="automation", action="policy.set", object="pol_1", at=at
        )
    body = json.loads(script.requests[0].content)
    assert datetime.fromisoformat(body["at"]) == at


@pytest.mark.asyncio
async def test_c38_a_heartbeat_health_that_cannot_be_serialised_sends_nothing():
    script = Script((200, {"recorded_at": "2026-12-28T10:00:00Z", "status": "healthy"}))
    async with _client(script) as client:
        with pytest.raises((TypeError, ValueError)):
            await client.post_heartbeat(
                at=AT, version="1.0.0", status="healthy", health={"x": object()}
            )  # fmt: skip
    assert script.requests == []


# --- concurrency -------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_c39_concurrent_callers_each_get_their_own_answer():
    def answer(request: httpx.Request) -> httpx.Response:
        project = request.url.path.split("/")[-2]
        return httpx.Response(200, json={"project_id": project, "items": []})

    async with _mod().IngestClient(BASE, TOKEN, transport=httpx.MockTransport(answer)) as client:
        projects = [f"prj_p{i}" for i in range(25)]
        results = await asyncio.gather(*(client.get_agent_access(p) for p in projects))
    assert [r["project_id"] for r in results] == projects
