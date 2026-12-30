"""027 T421: the kit behind test_secrets.py. A helper: nothing here is collected.

The same three things board_kit.py gives the board rows, with the parts a secret write needs: a
Postgres store of the data model (board_kit.store: control.sql, data.sql and roles.sql in one pass),
the secrets login, which inherits `kroker_secrets` alone and is the only role the write may use; a
local stand-in for ingest that serves the key set and records every audit post it is sent; and the
gateway in a child interpreter, on kroker_gateway's settings. The parent signs the tokens, makes
the planted values, and opens the stored envelopes with the install key the child was given.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from board_kit import BILLING, PLANE, Keys, Store, mint, store
from psycopg import sql

from sdlc.secrets.backend import Keyring, open_envelope

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
HERE = Path(__file__).resolve().parent
MASK = "\u2022" * 4  # the masked display hint's mask: four bullets (contract)
KEY = base64.b64encode(secrets.token_bytes(32)).decode("ascii")  # the install key, per run
OWNER = "usr_owner"
# decoded names the write must refuse with 422: each breaks secret_name_shape, none is a route
INVALID_NAMES = (
    "Company/Upper",
    "company",
    "company/",
    "company/a/b",
    "project/prj_billing_01",
    "project/prj_billing_01/",
    "project//key",
    "other/key",
    "company/-leads-with-dash",
    "company/../../etc",
    "company/nul\x00byte",
    "company/caf\u00e9",
)


def values() -> dict[str, str]:
    """The planted values of one run: distinct, so a leak of one is not another's."""
    return {
        "a": "sk-live-" + secrets.token_hex(12),
        "b": "sk-live-" + secrets.token_hex(12),
        "eleven": secrets.token_hex(6)[:11],
        "twelve": secrets.token_hex(6),
        "down": "down-" + secrets.token_hex(10),
        "max": secrets.token_hex(32768),  # 65536 ASCII bytes: the largest value
        "over": secrets.token_hex(32768) + "a",  # 65537 bytes
        "euro_max": "\u20ac" * 21845 + "a",  # 65536 bytes in 21846 characters
        "euro_over": "\u20ac" * 21846,  # 65538 bytes in 21846 characters
    }


def expected_mask(value: str) -> str:
    """The masked hint of the contract: the last four characters, from twelve characters on."""
    return MASK + value[-4:] if len(value) >= 12 else MASK


def opened(envelope: bytes, name: str) -> str:
    """The value an envelope holds, opened with the install key alone (no database)."""
    return open_envelope(Keyring.from_env({"KROKER_SECRETS_KEY": KEY}), name, envelope)


def closed_url() -> str:
    """An ingest address that refuses connections: a port bound, then released."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}/ingest/v1"


# --- the ingest stand-in -----------------------------------------------------------------------


class IngestAudit:
    """The ingest service's two routes this module uses: the key set, and the audit post. Every
    audit post is recorded as sent, even when `audit` makes it fail with that status."""

    def __init__(self, jwks: dict[str, Any], audit: int = 201) -> None:
        self.audits: list[dict[str, Any]] = []
        self.audit = audit
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self, status: int, body: Any) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:  # noqa: N802 - the stdlib's name
                if self.headers.get("Authorization") != f"Bearer {PLANE}":
                    return self._answer(401, {"code": "unauthenticated"})
                if urlsplit(self.path).path == "/ingest/v1/jwks":
                    return self._answer(200, jwks)
                return self._answer(404, {"code": "not_found"})

            def do_POST(self) -> None:  # noqa: N802 - the stdlib's name
                if self.headers.get("Authorization") != f"Bearer {PLANE}":
                    return self._answer(401, {"code": "unauthenticated"})
                if urlsplit(self.path).path != "/ingest/v1/audit":
                    return self._answer(404, {"code": "not_found"})
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.audits.append(body)
                if stub.audit == 201:
                    return self._answer(201, {"id": len(stub.audits), "at": body["at"]})
                return self._answer(stub.audit, {"code": "unavailable"})

            def log_message(self, *args: object) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}/ingest/v1"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> IngestAudit:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()


# --- the store ---------------------------------------------------------------------------------


@dataclass
class Vault:
    store: Store
    dsn: str  # the secrets login: kroker_secrets_login, IN ROLE kroker_secrets


@contextmanager
def vault() -> Iterator[Vault]:
    """board_kit's store, plus the secrets login the write route connects as."""
    with store(tag="t421") as running:
        password = secrets.token_urlsafe(18)
        with running.admin() as admin:
            admin.execute(
                sql.SQL(
                    "CREATE ROLE kroker_secrets_login LOGIN PASSWORD {} IN ROLE kroker_secrets"
                ).format(sql.Literal(password))
            )
        dsn = f"postgresql://kroker_secrets_login:{password}@127.0.0.1:{running.port}/kroker_data"
        yield Vault(running, dsn)


def reseed(vault_: Vault) -> None:
    """An empty secrets zone: every row starts from nothing stored."""
    with vault_.store.admin() as conn:
        conn.execute("TRUNCATE secrets.secret")


# --- the gateway, in a child interpreter -------------------------------------------------------

CHILD = "import sys; import secrets_probes as probes; probes.setup(); "
CHILD += "getattr(probes, sys.argv[1])(); probes.emit()"


def _redacted(text: str, planted: dict[str, str]) -> str:
    for value in planted.values():
        text = text.replace(value, "<value>")
    return text


def run_child(probe: str, vault_: Vault, url: str, cases: dict[str, Any]) -> dict[str, Any]:
    """One probe of secrets_probes in a fresh interpreter on kroker_gateway's settings. The
    child's stderr comes back under `_stderr`, whole."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)]),
        "DJANGO_SETTINGS_MODULE": "kroker_gateway.settings",
        "KROKER_DATA_DSN_SECRETS": vault_.dsn,
        "KROKER_SECRETS_KEY": KEY,
        "KROKER_INGEST_URL": url,
        "KROKER_INGEST_TOKEN": PLANE,
    }
    done = subprocess.run(
        [sys.executable, "-c", CHILD, probe],
        env=env,
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        check=False,
        cwd=str(ROOT),
        timeout=300,
    )
    if done.returncode != 0:  # the planted values never reach the failure message
        tail = _redacted(done.stderr[-1200:], cases["values"])
        raise AssertionError(f"the child exited {done.returncode}: {tail}")
    results = json.loads(done.stdout.strip().splitlines()[-1])
    results["_stderr"] = done.stderr
    return results


def world(
    probe: str,
    vault_: Vault,
    ingest: IngestAudit,
    keys: Keys,
    planted: dict[str, str],
    *,
    url: str | None = None,
) -> dict[str, Any]:
    """Empty the secrets zone and the audit record, then run one probe with the tokens and values
    every row of this kit names. The audit posts this run sent come back under `_audits`,
    the start of the run under `_started`."""
    reseed(vault_)
    ingest.audits.clear()
    cases = {
        "owner": mint(keys, sub=OWNER, name="Olga Owner", projects=(), company_owner=True),
        "member": mint(keys, sub="usr_ann", projects=((BILLING, "tech_lead"),)),
        "agent": mint(
            keys,
            sub="ses_live",
            kind="agent_session",
            name="Builder",
            projects=((BILLING, "developer"),),
        ),  # fmt: skip
        "agent_owner": mint(
            keys,
            sub="ses_owner",
            kind="agent_session",
            name="Owner Session",
            projects=(),
            company_owner=True,
        ),  # fmt: skip
        "expired": mint(keys, sub=OWNER, projects=(), company_owner=True, age=7200),
        "plane": PLANE,
        "values": planted,
        "invalid_names": list(INVALID_NAMES),
    }
    started = datetime.now(UTC)
    result = run_child(probe, vault_, url or ingest.url, cases)
    result["_audits"] = list(ingest.audits)
    result["_started"] = started
    return result


def within_minute(stamp: str, started: datetime) -> bool:
    """Whether an RFC 3339 stamp falls within a minute either side of the run."""
    moment = datetime.fromisoformat(stamp)
    return started - timedelta(seconds=60) <= moment <= datetime.now(UTC) + timedelta(seconds=60)
