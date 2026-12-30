"""027 T411: the gateway's side of the gateway token: verify, the key set, authorize, GatewayAuth.

Contract: .workspace/tmp/be4/t411/contract.md. Assumed surface (the contract's names): verify(token,
keys) -> Claims, KeySet(fetch), authorize(claims, operation_id, *, project=None, space=None), the
Claims fields principal_id, projects, company_owner, spaces, and Refused with .status and .code.

Rows: v (verify), f (the key set), z (authorize, with the oracle of api/permissions.yaml), g
(GatewayAuth through dmr, in a child interpreter whose key fetch goes over HTTP to a stub of the
ingest service this process serves), c (sdlc's IngestClient.get_jwks), i (the import rule).
Tokens are signed with PyJWT and the public keys are built with PyJWT's JWK helpers, so no row
reuses the code it checks. The verify rows need no database and no Django settings.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import importlib
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import jwt
import pytest
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from sdlc.ingest.client import IngestClient, IngestUnavailable


def _auth():
    """The gateway's auth module, imported when a row runs: a missing module fails that row only."""
    return importlib.import_module("kroker_gateway.auth")


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
HERE = Path(__file__).resolve().parent
PERMISSIONS = yaml.safe_load((ROOT / "api" / "permissions.yaml").read_text(encoding="utf-8"))
ROLES = tuple(PERMISSIONS["permissions"]["work.pull"]["roles"])
BILLING, PLAIN = "prj_billing_01", "prj_plain_01"
ISS, AUD = "kroker", "kroker-gateway"
DROP = object()  # a claim to leave out of the payload entirely
PLANE = "t411-gateway-plane-token-0001"
URL = "http://127.0.0.1/ingest/v1"


@dataclass
class Pair:
    """One EC P-256 key and one RSA-2048 key, each with the kid the published set names it."""

    ec: Any
    rsa: Any

    def key(self, alg: str) -> Any:
        return self.ec if alg == "ES256" else self.rsa

    def kid(self, alg: str) -> str:
        return "kid-ec" if alg == "ES256" else "kid-rsa"

    def jwks(self) -> dict[str, Any]:
        return {"keys": [_jwk(self.ec, "kid-ec", "ES256"), _jwk(self.rsa, "kid-rsa", "RS256")]}


def _jwk(private: Any, kid: str, alg: str) -> dict[str, Any]:
    family = jwt.algorithms.ECAlgorithm if alg == "ES256" else jwt.algorithms.RSAAlgorithm
    return {**json.loads(family.to_jwk(private.public_key())), "use": "sig", "alg": alg, "kid": kid}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _payload(**changes: Any) -> dict[str, Any]:
    now = int(time.time())
    payload: dict[str, Any] = {
        "iss": ISS, "aud": AUD, "sub": "usr_ann", "iat": now, "exp": now + 600,
        "principal": {"id": "usr_ann", "kind": "person", "display_name": "Ann Martin"},
        "projects": [{"project_id": BILLING, "role": "tech_lead"}],
        "brain_space_grants": [{"space_id": "spc_how", "grants": ["brain.write", "brain.revert"]}],
        "company_owner": False,
    }  # fmt: skip
    for name, value in changes.items():
        if value is DROP:
            payload.pop(name, None)
        else:
            payload[name] = value
    return payload


def _sign(pair: Pair, payload: dict[str, Any], alg: str = "ES256", kid: str | None = None,
          headers: dict[str, Any] | None = None) -> str:  # fmt: skip
    head = {"kid": pair.kid(alg) if kid is None else kid, **(headers or {})}
    return jwt.encode(payload, pair.key(alg), algorithm=alg, headers=head)


def _raw(header: dict[str, Any], payload: dict[str, Any], signature: bytes = b"") -> str:
    parts = [_b64(json.dumps(header).encode()), _b64(json.dumps(payload).encode())]
    return ".".join([*parts, _b64(signature)])


def _hs256(payload: dict[str, Any], secret: bytes, kid: str) -> str:
    """Signed by hand: PyJWT itself refuses a public key as an HMAC secret."""
    signed = _raw({"alg": "HS256", "kid": kid}, payload)[:-1]
    return signed + "." + _b64(hmac.new(secret, signed.encode(), hashlib.sha256).digest())


def _refused(info: pytest.ExceptionInfo, status: int = 401, code: str | None = "unauthenticated"):
    assert isinstance(info.value, _auth().Refused), info.value
    assert info.value.status == status, info.value
    if code is not None:
        assert info.value.code == code, info.value


class Counting:
    """A fetch of the published set that counts its calls, and can be made to fail."""

    def __init__(self, jwks: dict[str, Any]) -> None:
        self.jwks = jwks
        self.calls = 0
        self.broken = False

    def __call__(self) -> dict[str, Any]:
        self.calls += 1
        if self.broken:
            raise RuntimeError("the ingest service did not answer")
        return self.jwks


@pytest.fixture(scope="module")
def pair() -> Pair:
    return Pair(ec.generate_private_key(ec.SECP256R1()), rsa.generate_private_key(65537, 2048))


@pytest.fixture
def clock(monkeypatch):
    """Moves the clocks a cache could read forward by whole seconds. Tokens keep their own time."""
    offset = {"seconds": 0.0}
    real_time, real_monotonic = time.time, time.monotonic
    monkeypatch.setattr(time, "time", lambda: real_time() + offset["seconds"])
    monkeypatch.setattr(time, "monotonic", lambda: real_monotonic() + offset["seconds"])

    def advance(seconds: float) -> None:
        offset["seconds"] += seconds

    return advance


# --- verify: the token is accepted only as the contract states ---------------------------------

REFUSALS = {
    "expired": lambda p: _sign(
        p, _payload(iat=int(time.time()) - 4200, exp=int(time.time()) - 3600)
    ),
    "not yet valid": lambda p: _sign(
        p, _payload(iat=int(time.time()) + 3600, exp=int(time.time()) + 4200)
    ),
    "wrong issuer": lambda p: _sign(p, _payload(iss="someone-else")),
    "wrong audience": lambda p: _sign(p, _payload(aud="kroker-console")),
    "alg none": lambda p: _raw({"alg": "none", "kid": "kid-ec"}, _payload()),
    "HS256 keyed with the public key": lambda p: _hs256(
        _payload(),
        p.ec.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ),
        "kid-ec",
    ),  # fmt: skip
    "alg of another key": lambda p: _sign(p, _payload(), alg="RS256", kid="kid-ec"),
    "bad signature": lambda p: (
        lambda t: ".".join(
            [t.split(".")[0], _b64(json.dumps(_payload(sub="usr_dan")).encode()), t.split(".")[2]]
        )
    )(_sign(p, _payload())),  # fmt: skip
    "missing sub": lambda p: _sign(p, _payload(sub=DROP)),
    "lifetime over 600 s": lambda p: _sign(p, _payload(exp=int(time.time()) + 900)),
    "malformed projects": lambda p: _sign(p, _payload(projects="prj_billing_01")),
    "kid pointing elsewhere": lambda p: _sign(p, _payload(), kid="kid-unpublished"),
    "embedded jwk ignored": lambda p: jwt.encode(
        _payload(),
        ec.generate_private_key(ec.SECP256R1()),
        algorithm="ES256",
        headers={
            "kid": "kid-ec",
            "jwk": _jwk(ec.generate_private_key(ec.SECP256R1()), "kid-ec", "ES256"),
        },
    ),  # fmt: skip
    "jku ignored": lambda p: jwt.encode(
        _payload(),
        ec.generate_private_key(ec.SECP256R1()),
        algorithm="ES256",
        headers={"kid": "kid-ec", "jku": "https://attacker.example/keys.json"},
    ),  # fmt: skip
}


def test_v01_a_valid_es256_token_gives_its_claims(pair):
    claims = _auth().verify(_sign(pair, _payload()), _auth().KeySet(pair.jwks))
    assert claims.principal_id == "usr_ann", claims
    assert claims.projects == {BILLING: "tech_lead"}, claims
    assert claims.company_owner is False, claims
    assert claims.spaces == {"spc_how": frozenset({"brain.write", "brain.revert"})}, claims


def test_v02_a_valid_rs256_token_is_accepted(pair):
    claims = _auth().verify(_sign(pair, _payload(), alg="RS256"), _auth().KeySet(pair.jwks))
    assert claims.principal_id == "usr_ann", claims


def test_v03_the_claims_are_frozen(pair):
    claims = _auth().verify(_sign(pair, _payload()), _auth().KeySet(pair.jwks))
    with pytest.raises(AttributeError):
        claims.company_owner = True


@pytest.mark.parametrize("name", list(REFUSALS))
def test_v04_a_token_that_is_not_as_the_contract_states_is_refused_401(pair, name):
    with pytest.raises(_auth().Refused) as info:
        _auth().verify(REFUSALS[name](pair), _auth().KeySet(pair.jwks))
    _refused(info)


# --- the key set: a cache, one refetch per unknown kid in 30 s, and a failed fetch refuses -----


def test_f01_the_published_set_is_cached_for_the_next_verifies(pair):
    fetch = Counting(pair.jwks())
    keys, token = _auth().KeySet(fetch), _sign(pair, _payload())
    _auth().verify(token, keys)
    _auth().verify(token, keys)
    assert fetch.calls == 1, fetch.calls


def test_f02_the_cache_expires_after_300_seconds(pair, clock):
    fetch = Counting(pair.jwks())
    keys, token = _auth().KeySet(fetch), _sign(pair, _payload())
    _auth().verify(token, keys)
    later = _sign(pair, _payload())
    clock(301)
    _auth().verify(later, keys)
    assert fetch.calls == 2, fetch.calls


def test_f03_an_unknown_kid_refetches_once_and_is_refused(pair):
    fetch = Counting(pair.jwks())
    keys = _auth().KeySet(fetch)
    _auth().verify(_sign(pair, _payload()), keys)
    with pytest.raises(_auth().Refused) as info:
        _auth().verify(_sign(pair, _payload(), kid="kid-unpublished"), keys)
    _refused(info)
    assert fetch.calls == 2, fetch.calls


def test_f04_a_second_unknown_kid_within_30_seconds_does_not_refetch(pair):
    fetch = Counting(pair.jwks())
    keys = _auth().KeySet(fetch)
    _auth().verify(_sign(pair, _payload()), keys)
    for kid in ("kid-a", "kid-b"):
        with pytest.raises(_auth().Refused) as info:
            _auth().verify(_sign(pair, _payload(), kid=kid), keys)
        _refused(info)
    assert fetch.calls == 2, fetch.calls


def test_f05_an_unknown_kid_refetches_again_after_31_seconds(pair, clock):
    fetch = Counting(pair.jwks())
    keys = _auth().KeySet(fetch)
    _auth().verify(_sign(pair, _payload()), keys)
    first, second = _sign(pair, _payload(), kid="kid-a"), _sign(pair, _payload(), kid="kid-b")
    with pytest.raises(_auth().Refused):
        _auth().verify(first, keys)
    clock(31)
    with pytest.raises(_auth().Refused):
        _auth().verify(second, keys)
    assert fetch.calls == 3, fetch.calls


def test_f06_a_failed_first_fetch_refuses_the_token(pair):
    fetch = Counting(pair.jwks())
    fetch.broken = True
    with pytest.raises(_auth().Refused) as info:
        _auth().verify(_sign(pair, _payload()), _auth().KeySet(fetch))
    _refused(info)


def test_f07_a_failed_refetch_after_the_cache_expired_refuses_a_known_kid(pair, clock):
    fetch = Counting(pair.jwks())
    keys = _auth().KeySet(fetch)
    _auth().verify(_sign(pair, _payload()), keys)
    later = _sign(pair, _payload())
    clock(301)
    fetch.broken = True
    with pytest.raises(_auth().Refused) as info:
        _auth().verify(later, keys)
    _refused(info)


# --- authorize: the data-plane rule, against the permission table and the token's grants -------


def _claims(pair: Pair, *, role: str | None = "tech_lead", **changes: Any):
    projects = [] if role is None else [{"project_id": BILLING, "role": role}]
    payload = _payload(projects=projects, **changes)
    return _auth().verify(_sign(pair, payload), _auth().KeySet(pair.jwks))


def _grants(space: str, *grants: str) -> dict[str, Any]:
    return {"space_id": space, "grants": list(grants)}


def test_z01_a_project_read_operation_passes_for_any_role_in_the_project(pair):
    claims = _claims(pair, role="viewer")
    _auth().authorize(claims, "quotas_getUsage", project=BILLING)


def test_z02_a_project_outside_the_token_is_403_scope_missing(pair):
    with pytest.raises(_auth().Refused) as info:
        _auth().authorize(_claims(pair), "quotas_getUsage", project=PLAIN)
    _refused(info, 403, "scope_missing")


def test_z03_without_a_project_any_role_the_token_holds_may_pass(pair):
    _auth().authorize(_claims(pair, role="viewer"), "quotas_getUsage")


def test_z04_without_a_project_and_with_no_projects_the_operation_is_refused(pair):
    with pytest.raises(_auth().Refused) as info:
        _auth().authorize(_claims(pair, role=None), "quotas_getUsage")
    _refused(info, 403, None)


@pytest.mark.parametrize("role", ROLES)
def test_z05_work_pull_is_held_by_the_roles_the_permission_table_allows(pair, role):
    allowed = PERMISSIONS["permissions"]["work.pull"]["roles"][role] == "allow"
    claims = _claims(pair, role=role)
    if allowed:
        _auth().authorize(claims, "board_updateTaskAsPerson", project=BILLING)
    else:
        with pytest.raises(_auth().Refused) as info:
            _auth().authorize(claims, "board_updateTaskAsPerson", project=BILLING)
        _refused(info, 403, None)


def test_z06_connection_manage_is_refused_to_a_project_owner_who_is_not_the_company_owner(pair):
    with pytest.raises(_auth().Refused) as info:
        _auth().authorize(_claims(pair, role="owner"), "secrets_setSecret", project=BILLING)
    _refused(info, 403, None)


def test_z07_connection_manage_passes_for_the_company_owner(pair):
    claims = _claims(pair, role=None, company_owner=True)
    _auth().authorize(claims, "secrets_setSecret")


def test_z08_brain_write_passes_with_the_grant_of_that_space(pair):
    claims = _claims(pair, brain_space_grants=[_grants("spc_how", "brain.write")])
    _auth().authorize(claims, "brain_updateDocument", project=BILLING, space="spc_how")


def test_z09_brain_write_is_refused_without_the_grant_of_that_space(pair):
    claims = _claims(pair, brain_space_grants=[_grants("spc_decisions", "brain.write")])
    with pytest.raises(_auth().Refused) as info:
        _auth().authorize(claims, "brain_updateDocument", project=BILLING, space="spc_how")
    _refused(info, 403, None)


def test_z10_brain_revert_needs_the_revert_grant_of_that_space(pair):
    held = _claims(pair, brain_space_grants=[_grants("spc_how", "brain.revert")])
    _auth().authorize(held, "brain_revertVersion", project=BILLING, space="spc_how")
    write_only = _claims(pair, brain_space_grants=[_grants("spc_decisions", "brain.write")])
    with pytest.raises(_auth().Refused) as info:
        _auth().authorize(write_only, "brain_revertVersion", project=BILLING, space="spc_decisions")
    _refused(info, 403, None)


def test_z11_brain_quarantine_is_refused_in_a_space_without_that_grant(pair):
    claims = _claims(pair, brain_space_grants=[_grants("spc_how", "brain.write")])
    with pytest.raises(_auth().Refused) as info:
        _auth().authorize(claims, "brain_decideQuarantine", project=BILLING, space="spc_how")
    _refused(info, 403, None)


def test_z12_an_unknown_operation_raises(pair):
    with pytest.raises(KeyError):
        _auth().authorize(_claims(pair), "no_such_operation", project=BILLING)


# --- GatewayAuth through dmr: a child interpreter, the keys fetched over HTTP ------------------

GATEWAY_CHILD = """
import json, os, sys
import django
django.setup()
from django.conf import settings
settings.ROOT_URLCONF = "gateway_auth_routes"
from django.test import Client
cases = json.loads(sys.stdin.read())
out = {}
client = Client()
for name, headers in cases.items():
    response = client.get("/gateway/who", HTTP_HOST="localhost", **headers)
    body = response.content.decode("utf-8", "replace")
    out[name] = {
        "status": response.status_code,
        "content_type": response.get("Content-Type", ""),
        "body": body,
    }
print(json.dumps(out))
"""


class _IngestStub(BaseHTTPRequestHandler):
    """The ingest service's key route: the set, to the plane token alone."""

    jwks: dict[str, Any] = {}
    plane = PLANE

    def do_GET(self) -> None:  # noqa: N802 - the stdlib's name
        authorized = self.headers.get("Authorization") == f"Bearer {self.plane}"
        if self.path == "/ingest/v1/jwks" and authorized:
            body, status = json.dumps(self.jwks).encode(), 200
        else:
            body, status = b'{"code": "unauthenticated"}', 401
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        return


@pytest.fixture(scope="module")
def ingest_stub(pair):
    handler = type("Stub", (_IngestStub,), {"jwks": pair.jwks()})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/ingest/v1"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def gateway(pair, ingest_stub):
    cases = {
        "valid": {"HTTP_AUTHORIZATION": f"Bearer {_sign(pair, _payload())}"},
        "none": {},
        "cookie": {"HTTP_COOKIE": "kroker_session=whatever-a-browser-holds"},
        "basic": {"HTTP_AUTHORIZATION": "Basic dXNlcjpwYXNz"},
        "expired": {"HTTP_AUTHORIZATION": "Bearer " + REFUSALS["expired"](pair)},
    }
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)]),
        "KROKER_INGEST_URL": ingest_stub,
        "KROKER_INGEST_TOKEN": PLANE,
        "DJANGO_SETTINGS_MODULE": "kroker_gateway.settings",
    }
    done = subprocess.run(
        [sys.executable, "-c", GATEWAY_CHILD],
        input=json.dumps(cases), env=env, capture_output=True, text=True, check=False,
        cwd=str(ROOT),
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_g01_a_bearer_token_reaches_the_view_with_its_principal(gateway):
    assert gateway["valid"]["status"] == 200, gateway["valid"]
    assert json.loads(gateway["valid"]["body"]) == {"principal": "usr_ann"}, gateway["valid"]


@pytest.mark.parametrize("name", ["none", "cookie", "basic", "expired"])
def test_g02_a_request_without_a_valid_bearer_token_is_401_problem_json(gateway, name):
    assert gateway[name]["status"] == 401, gateway[name]
    assert gateway[name]["content_type"].startswith("application/problem+json"), gateway[name]


# --- the client: the production fetch of the set -----------------------------------------------


def test_c01_get_jwks_fetches_the_set_with_the_plane_token(pair):
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"], seen["path"] = request.headers.get("Authorization"), request.url.path
        return httpx.Response(200, json=pair.jwks())

    async def fetch() -> dict[str, Any]:
        env = {"KROKER_INGEST_URL": URL, "KROKER_INGEST_TOKEN": PLANE}
        async with IngestClient.from_env(env, transport=httpx.MockTransport(handler),
                                         attempts=1) as client:  # fmt: skip
            return await client.get_jwks()

    assert asyncio.run(fetch()) == pair.jwks()
    assert seen == {"auth": f"Bearer {PLANE}", "path": "/ingest/v1/jwks"}, seen


def test_c02_a_failing_jwks_fetch_is_unavailable_not_a_key_set(pair):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"code": "unavailable"})

    async def fetch() -> dict[str, Any]:
        env = {"KROKER_INGEST_URL": URL, "KROKER_INGEST_TOKEN": PLANE}
        async with IngestClient.from_env(env, transport=httpx.MockTransport(handler),
                                         attempts=1) as client:  # fmt: skip
            return await client.get_jwks()

    with pytest.raises(IngestUnavailable):
        asyncio.run(fetch())


# --- the import rule ---------------------------------------------------------------------------


def test_i01_importing_the_gateway_auth_loads_no_kroker_server_module():
    code = (
        "import sys\nimport kroker_gateway.auth\n"
        "print(sorted(m for m in sys.modules if m.startswith('kroker_server')))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], env={"PATH": os.environ.get("PATH", ""),
                                            "PYTHONPATH": str(SRC)},
        capture_output=True, text=True, check=False, cwd=str(ROOT),
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-800:]
    assert done.stdout.strip() == "[]", done.stdout


# --- the table against its oracle, and the key set under a forged kid (found by review) ---------


def _oracle() -> dict[str, dict[str, str]]:
    path = Path(__file__).resolve().parents[2] / "api" / "permissions.yaml"
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {name: held["roles"] for name, held in document["permissions"].items()}


def test_t01_every_permission_the_gateway_holds_is_the_oracles_allow_set():
    oracle = _oracle()
    for name, roles in _auth().PERMISSIONS.items():
        assert roles == {role for role, cell in oracle[name].items() if cell == "allow"}, name


def test_t02_every_data_plane_permission_is_decided_by_one_of_the_three_rules():
    auth = _auth()
    root = Path(__file__).resolve().parents[2] / "src" / "kroker_api" / "data_plane"
    operations = json.loads((root / "_contract.json").read_text(encoding="utf-8"))["operations"]
    named = {held["operation"]["x-kroker-permission"] for held in operations.values()}
    handled = set(auth.PERMISSIONS) | auth._COMPANY_OWNER_ONLY | auth._BY_GRANT
    assert named - handled <= {"public", "webhook.signature"}, named - handled


def test_f08_a_forged_kid_while_ingest_is_down_costs_no_cached_key(pair):
    fetch = Counting(pair.jwks())
    keys = _auth().KeySet(fetch)
    _auth().verify(_sign(pair, _payload()), keys)
    fetch.broken = True
    for number in range(3):
        with pytest.raises(_auth().Refused):
            _auth().verify(_sign(pair, _payload(), kid=f"forged-{number}"), keys)
    assert _auth().verify(_sign(pair, _payload()), keys)
    assert fetch.calls == 2, fetch.calls  # the first read, and one for the unknown kids


def test_f09_a_first_token_with_an_unknown_kid_reads_the_set_once(pair):
    fetch = Counting(pair.jwks())
    keys = _auth().KeySet(fetch)
    with pytest.raises(_auth().Refused):
        _auth().verify(_sign(pair, _payload(), kid="nobody"), keys)
    assert fetch.calls == 1, fetch.calls
