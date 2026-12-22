"""Q501: a minimal SMTP sink. The install drill's invite email is caught here.

The bundled identity-provider profile sends invite email through the mail settings of the install.
docs/operations/production.md names those settings (ruling 8, a rider on T117's revise round); until
it does, the drill cannot point the stack at this sink, and the email leg is recorded as not run.

The sink speaks enough SMTP (RFC 5321) to accept a message: it greets with 220, answers EHLO/HELO
with 250, MAIL FROM, RCPT TO, RSET and NOOP with 250, DATA with 354 and a 250 once the lone "."
line ends the message (dot-stuffing removed), and QUIT with 221. Anything else is 502. It does not
do STARTTLS or AUTH: a profile that requires either is not the bundled one, and the drill says so.

Messages are recorded, never relayed. The sink binds loopback unless the caller names another host
(the install drill passes mail.json's `listen_host`: a containerised stack cannot reach loopback).
Lines longer than MAX_LINE_BYTES are refused with 500, so one client cannot grow memory unbounded.
"""

from __future__ import annotations

import socketserver
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from email import message_from_string
from email.message import Message as EmailMessage

HOST = "127.0.0.1"
MAX_LINE_BYTES = 64 * 1024  # a line over this is answered 500 and the conversation ends
CRLF = "\r\n"
DATA_END = "."
WAIT_POLL_SECONDS = 0.1


@dataclass(frozen=True)
class Received:
    """One message the sink accepted: its envelope and its parsed MIME message."""

    sender: str
    recipients: tuple[str, ...]
    raw: str
    mime: EmailMessage = field(repr=False)

    @property
    def subject(self) -> str:
        return str(self.mime.get("Subject", ""))

    def body_text(self) -> str:
        """Every text part, transfer-decoded (quoted-printable and base64 undone), joined: plain and
        HTML alike. An invite that is HTML only still carries its link as an href, so the HTML
        part is read too. Decoding keeps a link that quoted-printable wrapped whole."""
        parts = self.mime.walk() if self.mime.is_multipart() else [self.mime]
        decoded = [
            (
                payload.decode("utf-8", errors="replace")
                if isinstance(payload := part.get_payload(decode=True), bytes)
                else str(payload or "")
            )
            for part in parts
            if part.get_content_maintype() == "text"
        ]
        return "\n".join(decoded)


class _Session(socketserver.StreamRequestHandler):
    """One SMTP conversation. The server object holds the sink's state."""

    def handle(self) -> None:
        sink: SmtpSink = self.server.sink  # type: ignore[attr-defined]
        self._send("220 kroker-qa-sink ESMTP ready")
        sender: str | None = None
        recipients: list[str] = []
        while True:
            line = self._read()
            if line is None:
                return
            verb, _, argument = line.partition(" ")
            verb = verb.upper()
            if verb in ("EHLO", "HELO"):
                self._send("250 kroker-qa-sink")
            elif verb == "MAIL" and argument.upper().startswith("FROM:"):
                sender = _address(argument[5:])
                recipients = []
                self._send("250 OK")
            elif verb == "RCPT" and argument.upper().startswith("TO:"):
                if sender is None:
                    self._send("503 MAIL first")
                    continue
                recipients.append(_address(argument[3:]))
                self._send("250 OK")
            elif verb == "DATA":
                if sender is None or not recipients:
                    self._send("503 MAIL and RCPT first")
                    continue
                self._send("354 end data with <CRLF>.<CRLF>")
                body = self._read_data()
                if body is None:
                    return
                sink.record(sender, tuple(recipients), body)
                sender, recipients = None, []
                self._send("250 OK queued")
            elif verb == "RSET":
                sender, recipients = None, []
                self._send("250 OK")
            elif verb == "NOOP":
                self._send("250 OK")
            elif verb == "QUIT":
                self._send("221 bye")
                return
            else:
                self._send("502 command not implemented")

    def _read(self) -> str | None:
        raw = self.rfile.readline(MAX_LINE_BYTES + 1)
        if not raw:
            return None
        if len(raw) > MAX_LINE_BYTES:
            self._send("500 line too long")
            return None
        return raw.decode("utf-8", errors="replace").rstrip("\r\n")

    def _read_data(self) -> str | None:
        lines: list[str] = []
        while True:
            raw = self.rfile.readline(MAX_LINE_BYTES + 1)
            if not raw:
                return None
            if len(raw) > MAX_LINE_BYTES:
                self._send("500 line too long")
                return None
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if line == DATA_END:
                return CRLF.join(lines)
            # dot-stuffing: a leading "." on a data line is doubled by the sender
            lines.append(line[1:] if line.startswith("..") else line)

    def _send(self, line: str) -> None:
        self.wfile.write((line + CRLF).encode("utf-8"))
        self.wfile.flush()


def _address(text: str) -> str:
    """The address inside <...>, or the bare text when no angle brackets are used."""
    text = text.strip()
    if text.startswith("<") and ">" in text:
        return text[1 : text.index(">")].strip()
    return text.split(" ")[0]


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class SmtpSink:
    """A running sink. `messages` is every message accepted, in order."""

    def __init__(self, host: str = HOST, port: int = 0) -> None:
        self._server = _Server((host, port), _Session)
        self._server.sink = self  # type: ignore[attr-defined]
        self._lock = threading.Lock()
        self._messages: list[Received] = []
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def host(self) -> str:
        return str(self._server.server_address[0])

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    def start(self) -> SmtpSink:
        self._thread.start()
        return self

    def close(self) -> None:
        # shutdown() waits for serve_forever to leave its loop; with no start() it never returns.
        if self._thread.is_alive():
            self._server.shutdown()
        self._server.server_close()

    def record(self, sender: str, recipients: tuple[str, ...], raw: str) -> None:
        mime = message_from_string(raw)
        with self._lock:
            self._messages.append(Received(sender, recipients, raw, mime))

    @property
    def messages(self) -> list[Received]:
        with self._lock:
            return list(self._messages)

    def wait_for(self, predicate: Callable[[Received], bool], timeout: float) -> Received | None:
        """The first message the predicate accepts, once it arrives, or None on timeout."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for message in self.messages:
                if predicate(message):
                    return message
            time.sleep(WAIT_POLL_SECONDS)
        return None


def addressed_to(address: str) -> Callable[[Received], bool]:
    def match(message: Received) -> bool:
        return address.lower() in (r.lower() for r in message.recipients)

    return match
