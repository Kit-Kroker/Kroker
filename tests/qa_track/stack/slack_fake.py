"""Q406: a fake of Slack's Socket Mode and Web API, the origin the stack's Slack connection
uses.

Ruling 2: the connection settings accept a non-vendor API origin, so the stack's Slack connection is
configured to this fake's origin rather than slack.com. The shapes below follow Slack's published
Socket Mode and Web API contracts:

- `POST /api/apps.connections.open` (app-level token, `xapp-`): answers
  `{"ok": true, "url": <wss>}`.
- The websocket (RFC 6455, the `wss` URL's path): on connect the server sends
  `{"type": "hello", "num_connections": 1, "connection_info": {"app_id": ...}}`. Events arrive as
  `{"type": "events_api", "envelope_id": ..., "payload": {"type": "event_callback", "event": {...}},
  "accepts_response_payload": false}`; interactive actions (Block Kit buttons) arrive as
  `{"type": "interactive", "envelope_id": ..., "payload": {"type": "block_actions", "user": {...},
  "actions": [{"action_id": ..., "value": ...}], "channel": {"id": ...}, "message": {"ts": ...}}}`.
  The client acknowledges each envelope with `{"envelope_id": ...}` (Slack expects it in 3 seconds).
- `POST /api/chat.postMessage` (bot token, `xoxb-`): records the message, answers
  `{"ok": true, "channel": ..., "ts": ..., "message": {...}}`, or `{"ok": false, "error":
  "channel_not_found"}` for a channel the fake does not hold.
- `POST /api/chat.postEphemeral`: records a message only its recipient sees; answers `{"ok": true,
  "message_ts": ...}`.
- `POST /api/users.info`: answers `{"ok": true, "user": {"id", "name", "profile": {"email"}}}`, or
  `{"ok": false, "error": "user_not_found"}`.
- `POST /api/auth.test`: answers `{"ok": true, "team_id", "user_id", "bot_id"}`.

Slack answers Web API errors with HTTP 200 and `ok: false`; so does the fake. A wrong token answers
`{"ok": false, "error": "invalid_auth"}`.

The fake is a test fixture: it owns its port, records every envelope it delivers, every ack it
receives and every message the connection posts, so a test asserts what the stack did, not what it
reports. Nothing here reaches the network beyond the bound loopback address.
"""

from __future__ import annotations

import base64
import hashlib
import json
import queue
import select
import socket
import struct
import threading
import time
import uuid
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
SOCKET_PATH = "/socket"
APP_TOKEN_PREFIX = "xapp-"
BOT_TOKEN_PREFIX = "xoxb-"
RECV_POLL_SECONDS = 0.1
FRAME_TIMEOUT_SECONDS = 5.0


def accept_key(client_key: str) -> str:
    """The Sec-WebSocket-Accept value for a client's Sec-WebSocket-Key (RFC 6455 section 4.2.2)."""
    digest = hashlib.sha1((client_key + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def encode_server_frame(opcode: int, payload: bytes) -> bytes:
    """One unmasked frame, FIN set (servers do not mask, RFC 6455 section 5.1)."""
    header = bytearray([0x80 | opcode])
    length = len(payload)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header += struct.pack(">H", length)
    else:
        header.append(127)
        header += struct.pack(">Q", length)
    return bytes(header) + payload


def encode_server_text(text: str) -> bytes:
    """One unmasked text frame, FIN set."""
    return encode_server_frame(0x1, text.encode("utf-8"))


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError("the peer closed the socket")
        data += chunk
    return data


def read_client_frame(sock: socket.socket) -> tuple[bool, int, bytes]:
    """One client frame: (fin, opcode, unmasked payload). Client frames are masked (RFC 6455 5.3).

    The caller reads only once a frame has started arriving (select), so a timeout here means the
    peer stalled mid-frame; that raises and the connection ends, rather than desynchronising the
    stream by dropping the bytes read so far.
    """
    first, second = _recv_exact(sock, 2)
    fin = bool(first & 0x80)
    opcode = first & 0x0F
    masked = bool(second & 0x80)
    length = second & 0x7F
    if length == 126:
        (length,) = struct.unpack(">H", _recv_exact(sock, 2))
    elif length == 127:
        (length,) = struct.unpack(">Q", _recv_exact(sock, 8))
    mask = _recv_exact(sock, 4) if masked else b""
    data = _recv_exact(sock, length)
    if masked:
        data = bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))
    return fin, opcode, data


@dataclass(frozen=True)
class FakeUser:
    user_id: str
    name: str
    email: str


@dataclass
class FakeSlack:
    """The fake's state: what it delivered, what the connection acknowledged and posted."""

    delivered: list[dict[str, Any]] = field(default_factory=list)
    acknowledged: set[str] = field(default_factory=set)
    posted: list[dict[str, Any]] = field(default_factory=list)
    ephemeral: list[dict[str, Any]] = field(default_factory=list)
    connected: threading.Event = field(default_factory=threading.Event)


class SlackFake:
    """A running fake: an HTTP server for the Web API and a websocket at SOCKET_PATH."""

    def __init__(
        self,
        *,
        app_token: str,
        bot_token: str,
        users: dict[str, FakeUser],
        channels: set[str],
        host: str = "127.0.0.1",
        port: int = 0,
    ) -> None:
        if not app_token.startswith(APP_TOKEN_PREFIX) or not bot_token.startswith(BOT_TOKEN_PREFIX):
            raise ValueError("the fake takes an xapp- app token and an xoxb- bot token")
        self.app_token = app_token
        self.bot_token = bot_token
        self.users = dict(users)
        self.channels = set(channels)
        self.state = FakeSlack()
        self._outbound: queue.Queue[dict[str, Any]] = queue.Queue()
        self._live: set[socket.socket] = set()
        self._live_lock = threading.Lock()
        self._server = ThreadingHTTPServer((host, port), _handler_for(self))
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def origin(self) -> str:
        return f"http://{self._host()}:{self._port()}"

    @property
    def socket_url(self) -> str:
        return f"ws://{self._host()}:{self._port()}{SOCKET_PATH}"

    def _host(self) -> str:
        host = self._server.server_address[0]
        return host.decode() if isinstance(host, bytes) else str(host)

    def _port(self) -> int:
        return int(self._server.server_address[1])

    def start(self) -> SlackFake:
        self._thread.start()
        return self

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        with self._live_lock:
            live = list(self._live)
        for sock in live:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    # --- what a test drives -----------------------------------------------------------------

    def deliver_interactive(
        self, *, user_id: str, channel_id: str, action_id: str, value: str, message_ts: str
    ) -> str:
        """A Block Kit button press by a user in a channel. Returns the envelope id."""
        user = self.users.get(user_id)
        envelope = {
            "type": "interactive",
            "envelope_id": str(uuid.uuid4()),
            "accepts_response_payload": False,
            "payload": {
                "type": "block_actions",
                "user": {
                    "id": user_id,
                    "username": user.name if user else user_id,
                    "team_id": "T_QA_FAKE",
                },
                "api_app_id": "A_QA_FAKE",
                "channel": {"id": channel_id},
                "message": {"ts": message_ts},
                "actions": [{"action_id": action_id, "value": value, "type": "button"}],
            },
        }
        return self._send(envelope)

    def deliver_message(self, *, user_id: str, channel_id: str, text: str) -> str:
        """A message event in a channel (`events_api`). Returns the envelope id."""
        envelope = {
            "type": "events_api",
            "envelope_id": str(uuid.uuid4()),
            "accepts_response_payload": False,
            "payload": {
                "token": "qa-fake-verification",
                "team_id": "T_QA_FAKE",
                "api_app_id": "A_QA_FAKE",
                "type": "event_callback",
                "event_id": f"Ev{uuid.uuid4().hex[:10]}",
                "event_time": 1_700_000_000,
                "event": {
                    "type": "message",
                    "user": user_id,
                    "channel": channel_id,
                    "text": text,
                    "ts": "1700000000.000100",
                },
            },
        }
        return self._send(envelope)

    def _send(self, envelope: dict[str, Any]) -> str:
        self.state.delivered.append(envelope)
        self._outbound.put(envelope)
        return envelope["envelope_id"]

    def wait_for_ack(self, envelope_id: str, timeout: float) -> bool:
        """Whether the connection acknowledged the envelope within `timeout` seconds."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if envelope_id in self.state.acknowledged:
                return True
            time.sleep(RECV_POLL_SECONDS)
        return envelope_id in self.state.acknowledged

    # --- the websocket ----------------------------------------------------------------------

    def serve_socket(self, sock: socket.socket) -> None:
        """Runs one socket-mode connection until it closes: hello, deliveries, acks.

        Pings are answered with pongs; a fragmented message is reassembled before it is read as an
        acknowledgement; a close frame is answered with a close frame.
        """
        with self._live_lock:
            self._live.add(sock)
        try:
            self._serve(sock)
        finally:
            with self._live_lock:
                self._live.discard(sock)

    def _serve(self, sock: socket.socket) -> None:
        sock.settimeout(FRAME_TIMEOUT_SECONDS)
        hello = {
            "type": "hello",
            "num_connections": 1,
            "connection_info": {"app_id": "A_QA_FAKE"},
            "debug_info": {"host": "qa-fake"},
        }
        sock.sendall(encode_server_text(json.dumps(hello)))
        self.state.connected.set()
        pending = bytearray()
        pending_opcode = 0
        while True:
            try:
                while True:
                    envelope = self._outbound.get_nowait()
                    sock.sendall(encode_server_text(json.dumps(envelope)))
            except queue.Empty:
                pass
            readable, _, _ = select.select([sock], [], [], RECV_POLL_SECONDS)
            if not readable:
                continue
            try:
                fin, opcode, data = read_client_frame(sock)
            except (ConnectionError, OSError):
                return
            if opcode == 0x8:
                try:
                    sock.sendall(encode_server_frame(0x8, b""))
                except OSError:
                    pass
                return
            if opcode == 0x9:
                sock.sendall(encode_server_frame(0xA, data))
                continue
            if opcode == 0xA:
                continue
            if opcode in (0x1, 0x2):
                pending, pending_opcode = bytearray(data), opcode
            elif opcode == 0x0:
                pending += data
            else:
                continue
            if fin:
                if pending_opcode == 0x1:
                    self._record_ack(bytes(pending))
                pending, pending_opcode = bytearray(), 0

    def _record_ack(self, data: bytes) -> None:
        try:
            ack = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if isinstance(ack, dict) and isinstance(ack.get("envelope_id"), str):
            self.state.acknowledged.add(ack["envelope_id"])


def _handler_for(fake: SlackFake) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # keep the test output quiet
            return

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path != SOCKET_PATH or self.headers.get("Upgrade", "").lower() != "websocket":
                self._reply(404, {"ok": False, "error": "not_found"})
                return
            key = self.headers.get("Sec-WebSocket-Key", "")
            if not key or self.headers.get("Sec-WebSocket-Version", "") != "13":
                self._reply(400, {"ok": False, "error": "bad_handshake"})
                return
            self.send_response(101, "Switching Protocols")
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept_key(key))
            self.end_headers()
            self.wfile.flush()
            self.close_connection = True
            fake.serve_socket(self.connection)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            body = self._body()
            token = self._bearer()
            method = parsed.path.removeprefix("/api/")
            if method == "apps.connections.open":
                if token != fake.app_token:
                    self._reply(200, {"ok": False, "error": "invalid_auth"})
                    return
                self._reply(
                    200, {"ok": True, "url": f"{fake.socket_url}?ticket=qa-{uuid.uuid4().hex}"}
                )
                return
            if token != fake.bot_token:
                self._reply(200, {"ok": False, "error": "invalid_auth"})
                return
            handler = _WEB_API.get(method)
            if handler is None:
                self._reply(200, {"ok": False, "error": "unknown_method"})
                return
            self._reply(200, handler(fake, body))

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length).decode("utf-8") if length else ""
            if "json" in self.headers.get("Content-Type", ""):
                return json.loads(raw) if raw else {}
            return {key: values[0] for key, values in parse_qs(raw).items()}

        def _bearer(self) -> str:
            value = self.headers.get("Authorization", "")
            return value.removeprefix("Bearer ").strip()

        def _reply(self, status: int, payload: dict[str, Any]) -> None:
            data = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def _stamp(sequence: int) -> str:
    """A Slack-shaped timestamp: seconds, a dot, six digits, always well formed."""
    return f"{1_700_000_000 + sequence}.{sequence % 1_000_000:06d}"


def _chat_post_message(fake: SlackFake, body: dict[str, Any]) -> dict[str, Any]:
    channel = body.get("channel", "")
    if channel not in fake.channels:
        return {"ok": False, "error": "channel_not_found"}
    ts = _stamp(len(fake.state.posted) + 1)
    message = {"type": "message", "text": body.get("text", ""), "ts": ts, "channel": channel}
    fake.state.posted.append({"method": "chat.postMessage", **body, "ts": ts})
    return {"ok": True, "channel": channel, "ts": ts, "message": message}


def _chat_post_ephemeral(fake: SlackFake, body: dict[str, Any]) -> dict[str, Any]:
    channel = body.get("channel", "")
    if channel not in fake.channels:
        return {"ok": False, "error": "channel_not_found"}
    # Slack needs a user the ephemeral is for: a missing or unknown one is refused, not recorded.
    if body.get("user") not in fake.users:
        return {"ok": False, "error": "user_not_found"}
    fake.state.ephemeral.append({"method": "chat.postEphemeral", **body})
    return {"ok": True, "message_ts": _stamp(len(fake.state.ephemeral) + 1)}


def _users_info(fake: SlackFake, body: dict[str, Any]) -> dict[str, Any]:
    user = fake.users.get(body.get("user", ""))
    if user is None:
        return {"ok": False, "error": "user_not_found"}
    return {
        "ok": True,
        "user": {
            "id": user.user_id,
            "name": user.name,
            "profile": {"email": user.email},
        },
    }


def _auth_test(fake: SlackFake, body: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "team_id": "T_QA_FAKE", "user_id": "U_QA_BOT", "bot_id": "B_QA_BOT"}


_WEB_API = {
    "chat.postMessage": _chat_post_message,
    "chat.postEphemeral": _chat_post_ephemeral,
    "users.info": _users_info,
    "auth.test": _auth_test,
}
