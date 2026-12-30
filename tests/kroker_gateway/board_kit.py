"""027 T420: the kit behind test_board.py and test_idempotency.py. A helper: nothing here is
collected. Three things a row needs, all real: a Postgres store of the data model (docs/data-
model: control.sql, data.sql and roles.sql applied in one pass, as tests/data_model's fixture
does), a local stand-in for the ingest service that serves the key set and the project names (the
same shape test_auth.py's stub has), and the gateway itself in a child interpreter, on
kroker_gateway's settings, with the store connected as the `kroker_gateway_login` role that
inherits `kroker_gateway`. The parent signs the tokens; the child only receives them, so a row's
claims are the parent's. The child reads the store as the gateway role, which the grants allow to
SELECT the three zones it reads."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
HERE = Path(__file__).resolve().parent
DDL = ROOT / "docs" / "data-model"
IMAGE = (
    "pgvector/pgvector:1.0.0-pg16"  # PostgreSQL 16.16 with pgvector, as the data-model tests pin
)
PLANE = "t420-plane-token-0123456789abcdef"
KID = "kid-ec"
ISS, AUD = "kroker", "kroker-gateway"
BILLING, PLAIN = "prj_billing_01", "prj_plain_01"
NAMES = {BILLING: "Billing", PLAIN: "Plain"}
RUN_1, RUN_2, RUN_PLAIN, RUN_EMPTY = "run_1", "run_2", "run_plain", "run_empty"

# (run, plan, task, title, live status, authoritative status). The highest plan of run_1 is 2; T0
# is the superseded plan's; P1 is another project's; T8 is another run's.
TASKS = (
    (RUN_1, 2, "T1", "Plan the migration", "pending", "pending"),
    (RUN_1, 2, "T2", "Write the migration", "in_progress", "in_progress"),
    (RUN_1, 2, "T3", "Review the schema", "in_progress", "in_progress"),
    (RUN_1, 2, "T4", "Build the importer", "in_progress", "in_progress"),
    (RUN_1, 2, "T5", "Ship the adapter", "done", "done"),
    (RUN_1, 2, "T6", "Retire the old job", "failed", "failed"),
    (RUN_1, 2, "T7", "Document the flags", "done", "pending"),  # diverged: done vs pending
    (RUN_1, 2, "T9", "Race me for it", "pending", "pending"),
    (RUN_1, 1, "T0", "The superseded plan", "pending", "pending"),
    (RUN_2, 1, "T8", "A task of another run", "pending", "pending"),
    (RUN_PLAIN, 1, "P1", "A task of another project", "pending", "pending"),
)  # fmt: skip
# (id, task, claimer, fencing, lease offset s, released offset s or None)
CLAIMS = (
    ("clm_2a", "T2", "usr_bob", 1, -7200, -10800),
    ("clm_2b", "T2", "usr_bob", 2, -3600, None),  # expired and unreleased: the task is open
    ("clm_3", "T3", "usr_ann", 1, 900, None),  # live
    ("clm_4", "T4", "usr_bob", 1, 900, None),  # live, with evidence posted
    ("clm_5", "T5", "usr_ann", 1, -3600, -7200),  # released; the task is verified
)
EVIDENCE = (("ev_4", "clm_4", 1, "3f9c2a1"),)
# (id, task, verdict, verifier, commit, note, cause, decided offset s)
VERDICTS = (
    ("vd_5", "T5", "verified", "usr_ann", "3f9c2a1", None, None, -3600),
    ("vd_6", "T6", "rejected", "agent:qa", "9d1e0b7", "missing tests", "tests", -1800),
)


def task_id(project: str, plan: int, task: str) -> str:
    return f"{project}:{plan}:{task}"


def project_of(run: str) -> str:
    return PLAIN if run == RUN_PLAIN else BILLING


# --- keys and tokens ---------------------------------------------------------------------------


@dataclass
class Keys:
    private: Any

    def jwks(self) -> dict[str, Any]:
        public = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(self.private.public_key()))
        return {"keys": [{**public, "use": "sig", "alg": "ES256", "kid": KID}]}


def make_keys() -> Keys:
    return Keys(ec.generate_private_key(ec.SECP256R1()))


def mint(
    keys: Keys,
    *,
    sub: str = "usr_ann",
    kind: str = "person",
    name: str = "Ann Martin",
    projects: tuple[tuple[str, str], ...] = ((BILLING, "tech_lead"),),
    age: int = 0,
    company_owner: bool = False,
) -> str:
    """A gateway token signed by the test key; `age` seconds before now is an expired one."""
    issued = int(time.time()) - age
    payload = {
        "iss": ISS, "aud": AUD, "sub": sub, "iat": issued, "exp": issued + 600,
        "principal": {"id": sub, "kind": kind, "display_name": name},
        "projects": [{"project_id": p, "role": r} for p, r in projects],
        "brain_space_grants": [], "company_owner": company_owner,
    }  # fmt: skip
    return jwt.encode(payload, keys.private, algorithm="ES256", headers={"kid": KID})


# --- the ingest stand-in -----------------------------------------------------------------------


class IngestStub:
    """The ingest service's two routes the gateway reads: the key set and the project names."""

    def __init__(self, jwks: dict[str, Any]) -> None:
        self.requests: list[dict[str, Any]] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - the stdlib's name
                parts = urlsplit(self.path)
                authorized = self.headers.get("Authorization") == f"Bearer {PLANE}"
                stub.requests.append({"path": parts.path, "query": parts.query,
                                      "authorized": authorized})  # fmt: skip
                if not authorized:
                    status, body = 401, {"code": "unauthenticated"}
                elif parts.path == "/ingest/v1/jwks":
                    status, body = 200, jwks
                elif parts.path == "/ingest/v1/projects":
                    asked = [i for raw in parse_qs(parts.query).get("ids", [])
                             for i in raw.split(",")]  # fmt: skip
                    items = [{"id": i, "name": NAMES[i]} for i in asked if i in NAMES]
                    status, body = 200, {"items": items}
                else:
                    status, body = 404, {"code": "not_found"}
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args: object) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}/ingest/v1"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> IngestStub:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()


# --- the store ---------------------------------------------------------------------------------


@dataclass
class Store:
    name: str
    port: int
    password: str
    login_password: str

    def admin(self, dbname: str = "kroker_data") -> psycopg.Connection:
        return psycopg.connect(
            host="127.0.0.1", port=self.port, user="postgres", password=self.password,
            dbname=dbname, autocommit=True, connect_timeout=5,
        )  # fmt: skip

    def gateway_dsn(self) -> str:
        return (f"postgresql://kroker_gateway_login:{self.login_password}"
                f"@127.0.0.1:{self.port}/kroker_data")  # fmt: skip


def _docker(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=False)


def _poll(check, what: str, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.5)
    pytest.fail(f"{what} did not come up", pytrace=False)


@contextmanager
def store(tag: str = "t420") -> Iterator[Store]:
    """One container of the pinned image, the three DDL files applied in one pass, a login role."""
    if shutil.which("docker") is None:
        pytest.skip("docker not on PATH")
    name = f"kroker-{tag}-{secrets.token_hex(4)}"
    password, login_password = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
    started = _docker("run", "-d", "--name", name, "-e", f"POSTGRES_PASSWORD={password}",
                      "-p", "127.0.0.1::5432", IMAGE)  # fmt: skip
    if started.returncode != 0:
        pytest.fail(f"docker run failed: {started.stderr}", pytrace=False)
    try:
        port = int(_docker("port", name, "5432").stdout.splitlines()[0].rsplit(":", 1)[1])
        probe = Store(name, port, password, login_password)

        def up() -> bool:
            try:
                with probe.admin("postgres"):
                    return True
            except psycopg.OperationalError:
                return False

        _poll(up, "postgres")
        with probe.admin("postgres") as admin:
            admin.execute("CREATE DATABASE kroker_data")
        for file in ("control.sql", "data.sql", "roles.sql"):
            done = subprocess.run(
                ["docker", "exec", "-i", name, "psql", "-U", "postgres", "-d", "kroker_data",
                 "-v", "ON_ERROR_STOP=1", "-q"],
                input=(DDL / file).read_text(encoding="utf-8"), capture_output=True, text=True,
                check=False,
            )  # fmt: skip
            if done.returncode != 0:
                pytest.fail(f"{file} did not apply: {done.stderr[-600:]}", pytrace=False)
        with probe.admin() as admin:
            admin.execute(sql.SQL(
                "CREATE ROLE kroker_gateway_login LOGIN PASSWORD {} IN ROLE kroker_gateway"
            ).format(sql.Literal(login_password)))  # fmt: skip
        yield probe
    finally:
        _docker("rm", "-f", "-v", name)


def reseed(store_: Store, now: datetime) -> None:
    """The store as the rows name it: truncated, then the tasks, claims, evidence, verdicts and
    events of this module's fixture world."""
    at = lambda seconds: now + timedelta(seconds=seconds)  # noqa: E731 - a one-line offset helper
    with store_.admin() as conn:
        conn.execute(
            "TRUNCATE agent.task_evidence, agent.task_claim, agent.board_task,"
            " system.task_state, system.task_verdict, system.board_event,"
            " gateway.idempotency_key RESTART IDENTITY CASCADE"
        )
        for run, plan, task, title, status, authority in TASKS:
            key = task_id(project_of(run), plan, task)
            conn.execute("INSERT INTO agent.board_task (id, graph) VALUES (%s, %s)",
                         (key, json.dumps({"id": task, "title": title})))  # fmt: skip
            conn.execute(
                "INSERT INTO system.task_state (task_id, project, plan_version, run_id, status,"
                " authoritative_status, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (key, project_of(run), plan, run, status, authority, now),
            )  # fmt: skip
        for row_id, task, claimer, fencing, lease, released in CLAIMS:
            key = task_id(BILLING, 2, task)
            conn.execute(
                "INSERT INTO agent.task_claim (id, task_id, claimer, fencing_value,"
                " lease_expires_at, released_at) VALUES (%s, %s, %s, %s, %s, %s)",
                (row_id, key, claimer, fencing, at(lease),
                 None if released is None else at(released)),
            )  # fmt: skip
        for row_id, claim, fencing, commit in EVIDENCE:
            conn.execute(
                "INSERT INTO agent.task_evidence (id, claim_id, fencing_value, commit)"
                " VALUES (%s, %s, %s, %s)", (row_id, claim, fencing, commit),
            )  # fmt: skip
        for row_id, task, verdict, verifier, commit, note, cause, decided in VERDICTS:
            conn.execute(
                "INSERT INTO system.task_verdict (id, task_id, verdict, verifier, commit, note,"
                " cause, decided_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (row_id, task_id(BILLING, 2, task), verdict, verifier, commit, note, cause,
                 at(decided)),
            )  # fmt: skip
        events = [
            # the highest plan's tasks, each added in turn, then two status moves
            (BILLING, f"task:2:{t}", "workflow:run_1", None, "open", at(-7200 + 60 * i))
            for i, t in enumerate(("T1", "T2", "T3", "T4", "T5", "T6", "T7", "T9"))
        ] + [
            (BILLING, "task:2:T5", "agent:qa", "claimed", "verified", at(-3600)),
            (BILLING, "task:2:T6", "agent:qa", "evidence_posted", "rejected", at(-1800)),
            (BILLING, "task:1:T0", "workflow:run_1", None, "pending", at(-10800)),
            (BILLING, "task:1:T8", "workflow:run_2", None, "pending", at(-10800)),
            (PLAIN, "task:1:P1", "workflow:run_plain", None, "pending", at(-10800)),
        ]  # fmt: skip
        for project, subject, actor, before, after, when in events:
            conn.execute(
                "INSERT INTO system.board_event (project, subject, actor, authority, from_status,"
                " to_status, at) VALUES (%s, %s, %s, 'authoritative', %s, %s, %s)",
                (project, subject, actor, before, after, when),
            )  # fmt: skip


# --- the gateway, in a child interpreter -------------------------------------------------------

CHILD = "import sys; import board_probes as probes; probes.setup(); "
CHILD += "getattr(probes, sys.argv[1])(); probes.emit()"


def run_child(probe: str, store_: Store, stub: IngestStub, cases: dict[str, str]) -> dict[str, Any]:
    """One probe of board_probes in a fresh interpreter on kroker_gateway's settings."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)]),
        "DJANGO_SETTINGS_MODULE": "kroker_gateway.settings",
        "KROKER_DATA_DSN_GATEWAY": store_.gateway_dsn(),
        "KROKER_INGEST_URL": stub.url,
        "KROKER_INGEST_TOKEN": PLANE,
        "T420_CASES": json.dumps(cases),
    }
    done = subprocess.run(
        [sys.executable, "-c", CHILD, probe], env=env, capture_output=True, text=True,
        check=False, cwd=str(ROOT), timeout=300,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-1200:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def world(probe: str, store_: Store, stub: IngestStub, keys: Keys) -> dict[str, Any]:
    """Reseed the store, then run one probe with the tokens every row of this kit names."""
    reseed(store_, datetime.now(UTC))
    cases = {
        "ann": mint(keys),
        "agent": mint(
            keys,
            sub="ses_live",
            kind="agent_session",
            name="Builder",
            projects=((BILLING, "developer"),),
        ),  # fmt: skip
        "expired": mint(keys, age=7200),
        "plane": PLANE,
    }
    return run_child(probe, store_, stub, cases)
