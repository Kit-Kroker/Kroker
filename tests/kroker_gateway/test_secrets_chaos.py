"""027 T421 chaos: adversarial rows for the gateway's secret write (paths/secrets.yaml).

Contract: .workspace/tmp/be4/t421/contract.md. The rows run in one child interpreter
(gateway_secrets_probes) on the gateway's settings and URLconf, against a migrated data store
(docker). The secret login is kroker_secrets_login, a member of kroker_secrets, so the database
itself refuses a write outside that role's grants. The audit post goes to a local ingest stub that
records every body it is sent, serves the JWK Set, and answers 500 while a probe switches it
(`/ctl/audit`). Every row checks its precondition first (the owner's write answers 200), so a
refusal row is never green for lack of a route.

Assumptions, pinned where they are used: a refused caller is 403 with code scope_missing or
not_in_mapped_role (the contract text and the API example name different codes; the landed
gateway says scope_missing); an agent principal is refused (401 from the token, or 403
not_a_person), never written, even with company-owner rights; a body that names another principal
is refused by the schema (422) or written as the owner; the masked hint follows the task contract
(four bullets, and the last four characters from twelve characters on), not the example's form.
"""

from __future__ import annotations

import base64
import json
import os
import secrets as token_source
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SRC = REPO / "src"
KIT = REPO / "tests" / "kroker_server"
ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH", "T421_")
ISS, AUD = "kroker", "kroker-gateway"
INGEST = "i" * 32
OWNER = "usr_owen_01"
BULLETS = "\u2022" * 4
GATEWAY_LOGIN = "postgresql://kroker_gateway_login:gw-chaos@{base}"
SECRETS_LOGIN = "postgresql://kroker_secrets_login:sec-chaos@{base}"

pytestmark = pytest.mark.docker

sys.path.insert(0, str(SRC))
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(HERE))
import gateway_secrets_probes as probes  # noqa: E402
from control_db import control_database  # noqa: E402

from sdlc.secrets.backend import Keyring, open_envelope  # noqa: E402

# --- tokens, the ingest stub and the child ------------------------------------------------------


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk(key) -> dict[str, Any]:
    public = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    return {**public, "kid": "k-rsa", "alg": "RS256", "use": "sig"}


def _claims(sub: str, projects: list[tuple[str, str]], *, owner: bool, kind: str = "person"):
    now = int(time.time())
    return {
        "iss": ISS,
        "aud": AUD,
        "sub": sub,
        "iat": now,
        "exp": now + 600,
        "principal": {"id": sub, "kind": kind, "display_name": sub},
        "projects": [{"project_id": p, "role": r} for p, r in projects],
        "brain_space_grants": [],
        "company_owner": owner,
    }


def _tokens(key) -> dict[str, str]:
    def sign(payload: dict[str, Any]) -> str:
        return jwt.encode(payload, key, algorithm="RS256", headers={"kid": "k-rsa"})

    billing, search, plain = "prj_billing_01", "prj_search_01", "prj_plain_01"
    return {
        "ann": sign(_claims("usr_ann_01", [(billing, "tech_lead")], owner=False)),
        "bob": sign(_claims("usr_bob_01", [(billing, "developer")], owner=False)),
        "cara": sign(_claims("usr_cara_01", [(search, "viewer")], owner=False)),
        "owen": sign(_claims(OWNER, [], owner=True)),
        "plainer": sign(_claims("usr_pl_01", [(plain, "developer")], owner=False)),
        "agent": sign(_claims("ses_secret_01", [], owner=True, kind="agent_session")),
    }


class _Stub(BaseHTTPRequestHandler):
    """The ingest stub: the JWK Set, and the audit posts it records (refused ones too)."""

    jwks: dict[str, Any] = {}
    audits: list[dict[str, Any]] = []
    audit_status = 201

    def do_GET(self) -> None:  # noqa: N802 - http.server's name
        path, _, query = self.path.partition("?")
        if path == "/ctl/audit":
            _Stub.audit_status = int(query.partition("=")[2])
            self._send(200, {"audit_status": _Stub.audit_status})
        elif not self._authorized():
            self._send(401, {"code": "unauthenticated"})
        elif path == "/ingest/v1/jwks":
            self._send(200, self.jwks)
        else:
            self._send(404, {"code": "not_found"})

    def do_POST(self) -> None:  # noqa: N802 - http.server's name
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if not self._authorized():
            self._send(401, {"code": "unauthenticated"})
        elif self.path != "/ingest/v1/audit":
            self._send(404, {"code": "not_found"})
        else:
            _Stub.audits.append(json.loads(raw))
            if _Stub.audit_status == 201:
                self._send(201, {"id": f"aud_{len(_Stub.audits)}"})
            else:
                self._send(_Stub.audit_status, {"code": "unavailable"})

    def _authorized(self) -> bool:
        return self.headers.get("Authorization") == f"Bearer {INGEST}"

    def _send(self, status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: Any) -> None:
        return


def _child(env: dict[str, str]) -> dict[str, Any]:
    """Run the probe's `run` in an interpreter of its own on the gateway settings; its record."""
    command = "import gateway_secrets_probes as p; p._setup(); p.run(); p._emit()"
    environment = {k: v for k, v in os.environ.items() if not k.startswith(ENV_BLOCK)}
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE)])
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_gateway.settings"
    environment.update(env)
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO, env=environment, capture_output=True, text=True, check=False, timeout=600,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return {**json.loads(lines[-1]), "stderr": done.stderr}


def _seed(superuser: str) -> None:
    with psycopg.connect(superuser, autocommit=True) as conn:
        conn.execute(
            "CREATE ROLE kroker_gateway_login LOGIN PASSWORD 'gw-chaos' IN ROLE kroker_gateway"
        )
        conn.execute(
            "CREATE ROLE kroker_secrets_login LOGIN PASSWORD 'sec-chaos' IN ROLE kroker_secrets"
        )


def _stored(superuser: str) -> dict[str, tuple[bytes, str]]:
    """Every row of secrets.secret: name -> (the stored bytes, who set it)."""
    with psycopg.connect(superuser, autocommit=True) as conn:
        found = conn.execute("SELECT name, value, set_by FROM secrets.secret").fetchall()
    return {name: (bytes(value), set_by) for name, value, set_by in found}


@dataclass
class World:
    result: dict[str, Any]  # the child's record: results, success, log, stderr
    rows: dict[str, tuple[bytes, str]]  # secrets.secret after the run
    audits: list[dict[str, Any]]  # every audit body the stub was sent
    key: str  # the install key the child was given (base64)


@pytest.fixture(scope="module")
def world(signing_key):
    _Stub.jwks = {"keys": [_jwk(signing_key)]}
    _Stub.audits = []
    _Stub.audit_status = 201
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    key = base64.b64encode(token_source.token_bytes(32)).decode()
    try:
        with control_database() as info:
            base = f"127.0.0.1:{info['port']}/data"
            superuser = f"postgresql://postgres:{info['password']}@{base}"
            _seed(superuser)
            result = _child(
                {
                    "KROKER_DATA_DSN_GATEWAY": GATEWAY_LOGIN.format(base=base),
                    "KROKER_DATA_DSN_SECRETS": SECRETS_LOGIN.format(base=base),
                    "KROKER_SECRETS_KEY": key,
                    "KROKER_INGEST_URL": f"http://127.0.0.1:{server.server_port}/ingest/v1",
                    "KROKER_INGEST_TOKEN": INGEST,
                    "T421_TOKENS": json.dumps(_tokens(signing_key)),
                }
            )
            rows = {} if "crash" in result else _stored(superuser)
    finally:
        server.shutdown()
        server.server_close()
    assert "crash" not in result, result["crash"]
    return World(result, rows, list(_Stub.audits), key)


# --- helpers --------------------------------------------------------------------------------------


def _view(world: World, name: str) -> dict[str, Any]:
    assert name in world.result["results"], f"the probe did not record {name}"
    return world.result["results"][name]


def _ok(world: World, name: str, status: int = 200) -> dict[str, Any]:
    view = _view(world, name)
    assert view["status"] == status, view
    return json.loads(view["text"])


def _json(view: dict[str, Any]) -> Any:
    text = view["text"]
    return json.loads(text) if text[:1] == "{" else None


def _audits_for(world: World, name: str) -> list[dict[str, Any]]:
    return [body for body in world.audits if body.get("object") == name]


def _mentions(text: str, piece: str) -> bool:
    escaped = json.dumps(piece)[1:-1]  # the form a JSON body or a log quotes it in
    return piece in text or escaped in text


def _leaked(text: str, world: World | None = None) -> list[str]:
    """The values, sentinels, install key and ingest token that `text` holds."""
    secrets_ = [value for value in probes.VALUES if len(value) >= 8]
    secrets_ += list(probes.SENTINELS)
    if world is not None:
        secrets_ += [world.key, INGEST]
    return [piece for piece in secrets_ if _mentions(text, piece)]


def _everything(world: World) -> str:
    """Every byte the run sent out or wrote: responses, log records, audit bodies, stderr."""
    texts = [view.get("text", "") for view in world.result["results"].values()]
    texts += [json.dumps(body, ensure_ascii=False) for body in world.audits]
    texts += [json.dumps(body) for body in world.audits]
    texts += world.result["log"] + [world.result["stderr"]]
    return "\n".join(texts)


def _envelope_value(world: World, name: str) -> str:
    blob, _ = world.rows[name]
    keyring = Keyring.from_env({"KROKER_SECRETS_KEY": world.key})
    return open_envelope(keyring, name, blob)


# --- who may write --------------------------------------------------------------------------------

NO_PERSON = [
    ("anon_put", "company/anon-key", (401,)),
    ("agent_put", "company/agent-key", (401, 403)),
]


@pytest.mark.parametrize(("name", "written", "statuses"), NO_PERSON)
def test_a01_no_token_and_no_person_writes_nothing(world, name, written, statuses):
    _ok(world, "owen_put_company")
    view = _view(world, name)
    assert view["status"] in statuses, view
    assert written not in world.rows
    assert not _audits_for(world, written)


NOT_OWNERS = [
    ("ann_put_company", "company/ann-key"),
    ("ann_put_project", "project/prj_billing_01/ann-key"),
    ("bob_put_project", "project/prj_billing_01/bob-key"),
    ("cara_put_company", "company/cara-key"),
    ("plainer_put_company", "company/plain-key"),
]


@pytest.mark.parametrize(("name", "written"), NOT_OWNERS)
def test_a02_a_caller_who_is_not_the_company_owner_is_refused_and_writes_nothing(
    world, name, written
):
    _ok(world, "owen_put_company")
    view = _view(world, name)
    assert view["status"] == 403, view
    assert (_json(view) or {}).get("code") in ("scope_missing", "not_in_mapped_role"), view
    assert written not in world.rows
    assert not _audits_for(world, written)


@pytest.mark.parametrize("name", ["owen_put_project", "owen_put_plain_project"])
def test_a03_the_company_owner_writes_a_project_secret_of_any_project(world, name):
    _ok(world, name)


# --- names ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("index", range(len(probes.HOSTILE)))
def test_b01_a_hostile_name_is_refused_without_a_write_or_an_audit(world, index):
    _ok(world, "owen_put_company")
    view = _view(world, f"hostile_{index}")
    assert view["status"] in (404, 422), view
    written = unquote(probes.HOSTILE[index])
    assert written not in world.rows
    assert not _audits_for(world, written)


# --- values ---------------------------------------------------------------------------------------

BAD_VALUES = [
    ("empty_value", "company/empty"),
    ("missing_value", "company/missing"),
    ("number_value", "company/number"),
    ("null_value", "company/null"),
    ("list_value", "company/list"),
    ("surrogate_value", "company/surrogate"),
]


@pytest.mark.parametrize(("name", "written"), BAD_VALUES)
def test_c01_a_bad_value_is_refused_without_a_write_or_an_audit_and_never_echoed(
    world, name, written
):
    _ok(world, "owen_put_company")
    view = _view(world, name)
    assert view["status"] == 422, view
    assert not _leaked(view["text"], world), view["text"]
    assert written not in world.rows
    assert not _audits_for(world, written)


def test_c02_the_size_limit_is_exact_for_a_value(world):
    _ok(world, "mask_big")  # 65536 bytes: the limit, accepted
    over = _view(world, "over_big")  # 65537 bytes: refused, and not echoed
    assert over["status"] == 422, over
    assert not _leaked(over["text"], world)
    assert "company/over-big" not in world.rows


def test_c03_a_malformed_body_is_refused_without_a_write_or_an_echo(world):
    _ok(world, "owen_put_company")
    view = _view(world, "not_json")
    assert view["status"] in (400, 422), view
    assert not _leaked(view["text"], world)
    assert "company/not-json" not in world.rows
    assert not _audits_for(world, "company/not-json")


def test_c04_a_body_naming_another_principal_is_refused_or_written_as_the_owner(world):
    _ok(world, "owen_put_company")
    view = _view(world, "spoof")
    assert view["status"] in (200, 422), view
    if view["status"] == 200:
        assert json.loads(view["text"])["set_by"] == OWNER, view
        assert world.rows["company/spoof-set"][1] == OWNER
        assert all(
            body["principal"]["id"] == OWNER for body in _audits_for(world, "company/spoof-set")
        )
    else:
        assert "company/spoof-set" not in world.rows
        assert not _audits_for(world, "company/spoof-set")


# --- the answer -----------------------------------------------------------------------------------

MASKS = [
    ("mask_12", probes.VALUE_12, BULLETS + "1234"),
    ("mask_11", probes.VALUE_11, BULLETS),
    ("mask_3", probes.VALUE_3, BULLETS),
    ("mask_multibyte", probes.VALUE_MULTIBYTE, BULLETS + "9876"),
    ("owen_put_company", probes.VALUE_LONG, BULLETS + "41bd"),
]


@pytest.mark.parametrize(("name", "value", "masked"), MASKS)
def test_d01_the_masked_hint_shows_the_last_four_characters_only_from_twelve(
    world, name, value, masked
):
    body = _ok(world, name)
    assert body["masked"] == masked, body
    hidden = value[:-4] if len(value) >= 12 else value
    assert not _mentions(_view(world, name)["text"], hidden), (name, hidden)


def test_d02_the_answer_is_exactly_the_metadata_and_holds_no_value(world):
    body = _ok(world, "owen_put_company")
    assert set(body) == {"name", "set_by", "set_at", "masked"}, body
    assert body["name"] == "company/anthropic-key"
    assert body["set_by"] == OWNER
    datetime.fromisoformat(body["set_at"].replace("Z", "+00:00"))
    assert not _leaked(_view(world, "owen_put_company")["text"], world)


# --- storage --------------------------------------------------------------------------------------

STORED = [
    ("company/anthropic-key", probes.VALUE_LONG),
    ("project/prj_billing_01/billing-key", probes.VALUE_LONG),
    ("company/rotate", probes.VALUE_ROTATE_2),
    ("company/mask-multibyte", probes.VALUE_MULTIBYTE),
]


@pytest.mark.parametrize(("name", "value"), STORED)
def test_e01_the_stored_row_is_an_envelope_that_opens_only_to_the_value(world, name, value):
    assert name in world.result["success"], f"control: {name} was not written"
    assert name in world.rows, name
    blob, set_by = world.rows[name]
    assert set_by == OWNER
    assert value.encode("utf-8") not in blob
    assert _envelope_value(world, name) == value


# --- the audit ------------------------------------------------------------------------------------

AUDIT_CASES = [
    ("company/anthropic-key", None),
    ("project/prj_billing_01/billing-key", "prj_billing_01"),
    ("project/ops-team/deploy-key", None),
    ("company/rotate", None),
]


@pytest.mark.parametrize(("name", "project"), AUDIT_CASES)
def test_f01_each_successful_write_posts_one_audit_row_for_its_owner_action_and_object(
    world, name, project
):
    wrote = world.result["success"].count(name)
    assert wrote >= 1, f"control: {name} was not written"
    rows = _audits_for(world, name)
    assert len(rows) == wrote, (name, rows)
    for row in rows:
        assert row["principal"]["id"] == OWNER and row["principal"]["kind"] == "person", row
        assert row["channel"] == "gateway", row
        assert row["action"] == "secret.set", row
        assert row.get("project") == project, row
        assert isinstance(row.get("at"), str), row


def test_f02_no_audit_body_holds_a_value_the_key_or_the_ingest_token(world):
    assert world.audits, "control: no audit was posted at all"
    for body in world.audits:
        assert not _leaked(json.dumps(body, ensure_ascii=False), world), body
        assert not _leaked(json.dumps(body), world), body


def test_f03_a_write_whose_audit_fails_stores_nothing_and_answers_5xx(world):
    _ok(world, "audit_kept")
    view = _view(world, "audit_down_new")
    assert 500 <= view["status"] < 600, view
    assert _audits_for(world, "company/audit-down"), "control: the audit was never attempted"
    assert "company/audit-down" not in world.rows
    assert not _leaked(view["text"], world)


def test_f04_a_rotation_whose_audit_fails_keeps_the_stored_value(world):
    _ok(world, "audit_kept")
    view = _view(world, "audit_lost")
    assert 500 <= view["status"] < 600, view
    assert not _leaked(view["text"], world)
    assert _envelope_value(world, "company/audit-kept") == probes.VALUE_AUDIT_KEPT


# --- the whole run --------------------------------------------------------------------------------


def test_g01_every_stored_row_answered_200_and_every_200_is_stored(world):
    assert world.result["success"], "control: nothing was written"
    assert set(world.rows) == set(world.result["success"]), sorted(
        set(world.rows) ^ set(world.result["success"])
    )


def test_g02_no_value_appears_in_any_response_log_traceback_or_stderr(world):
    _ok(world, "owen_put_company")  # control: the value was sent and written, so the scan is real
    assert world.audits, "control: no audit body was recorded to scan"
    found = _leaked(_everything(world))
    assert not found, found[:5]


def test_g03_the_install_key_and_the_ingest_token_are_never_in_a_response_or_log(world):
    _ok(world, "owen_put_company")  # control: the key was in use for the write just made
    text = _everything(world)
    assert world.key not in text
    assert INGEST not in text
