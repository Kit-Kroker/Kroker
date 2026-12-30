"""027 T411 chaos: the gateway's token verification, its authorization rule and GatewayAuth.

Contract: .workspace/tmp/be4/t411/contract.md. The rows are adversarial: a token the control plane
did not sign is refused whatever its header says; an unreadable key set refuses; a stale, short-
lived-looking or hostile claim set refuses; authorize never grants what the token does not carry.

Every refusal row first runs a control that the same key set accepts, so a refusal is the token's
doing and not a broken key set. The contract names verify(token) and KeySet(fetch) without saying
how the keys reach verify, so the rows call verify(token, keys). A refusal is an exception with
`status` and `code`; authorize raises or returns False for a refusal, and a row that expects a
scope refusal requires the status and code on the raised exception. The GatewayAuth rows run in a
child interpreter (gateway_auth_probes) whose keys come from a local JWK Set server, standing in for
the ingest interface that IngestClient.get_jwks reads.
"""

from __future__ import annotations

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
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SRC = REPO / "src"
ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH", "T411_")
ISS, AUD, LIFETIME = "kroker", "kroker-gateway", 600
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
SPACE, OTHER_SPACE = "spc_brain_01", "spc_other_01"
INGEST = "i" * 32
_DROP = object()


def _auth():
    return importlib.import_module("kroker_gateway.auth")


@cache
def _keys() -> dict[str, Any]:
    return {
        "rsa": rsa.generate_private_key(public_exponent=65537, key_size=2048),
        "ec": ec.generate_private_key(ec.SECP256R1()),
        "attacker": rsa.generate_private_key(public_exponent=65537, key_size=2048),
    }


def _kid(key: str) -> str:
    return {"rsa": "k-rsa", "ec": "k-ec"}.get(key, "k-attacker")


def _public_jwk(key: str) -> dict[str, Any]:
    public = _keys()[key].public_key()
    if key == "ec":
        jwk = jwt.algorithms.ECAlgorithm.to_jwk(public, as_dict=True)
        return {**jwk, "kid": _kid(key), "alg": "ES256", "use": "sig"}
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(public, as_dict=True)
    return {**jwk, "kid": _kid(key), "alg": "RS256", "use": "sig"}


def _jwks() -> dict[str, Any]:
    """The published set: the control plane's two keys, never the attacker's."""
    return {"keys": [_public_jwk("rsa"), _public_jwk("ec")]}


def _claims(now: int | None = None, **changes: Any) -> dict[str, Any]:
    now = int(time.time()) if now is None else now
    body: dict[str, Any] = {
        "iss": ISS,
        "aud": AUD,
        "sub": "usr_ann_01",
        "iat": now,
        "exp": now + LIFETIME,
        "principal": {"id": "usr_ann_01", "kind": "person", "display_name": "Ann Martin"},
        "projects": [
            {"project_id": BILLING, "role": "tech_lead"},
            {"project_id": SEARCH, "role": "developer"},
        ],
        "brain_space_grants": [{"space_id": SPACE, "grants": ["brain.write", "brain.revert"]}],
        "company_owner": False,
    }
    for name, value in changes.items():
        if value is _DROP:
            body.pop(name, None)
        else:
            body[name] = value
    return body


def _sign(payload: dict[str, Any], key: str = "rsa", kid: str | None = None) -> str:
    algorithm = "ES256" if key == "ec" else "RS256"
    return jwt.encode(payload, _keys()[key], algorithm=algorithm, headers={"kid": kid or _kid(key)})


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _sign_rs256_raw(header: Any, payload: Any, key: str = "rsa") -> str:
    """An RS256 token whose header may be any JSON (a kid that PyJWT refuses to encode)."""
    signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(payload).encode())}"
    signature = _keys()[key].sign(
        signing_input.encode("ascii"), padding.PKCS1v15(), hashes.SHA256()
    )
    return f"{signing_input}.{_b64(signature)}"


def _reheader(token: str, **header: Any) -> str:
    """The same payload and signature under a header of the caller's choosing."""
    _, payload, signature = token.split(".")
    current = json.loads(base64.urlsafe_b64decode(_b64_pad(token.split(".")[0])))
    current.update(header)
    return f"{_b64(json.dumps(current).encode())}.{payload}.{signature}"


def _b64_pad(segment: str) -> bytes:
    return (segment + "=" * (-len(segment) % 4)).encode("ascii")


class _Fetch:
    """A JWK Set source that counts its calls; a document that is an exception is raised."""

    def __init__(self, document: Any) -> None:
        self.document = document
        self.calls = 0

    def __call__(self) -> Any:
        self.calls += 1
        if isinstance(self.document, BaseException):
            raise self.document
        return self.document


def _keyset(document: Any = None) -> Any:
    return _auth().KeySet(_Fetch(_jwks() if document is None else document))


def _verified(keys: Any = None, **changes: Any) -> Any:
    keys = keys or _keyset()
    return _auth().verify(_sign(_claims(**changes)), keys)


def _refused(token: str, keys: Any) -> None:
    auth = _auth()
    with pytest.raises(auth.Refused) as info:
        auth.verify(token, keys)
    assert info.value.status == 401
    assert info.value.code == "unauthenticated"


def _decide(claims: Any, operation: str, **where: Any) -> tuple[bool, Any]:
    """(allowed, error): the rule's answer, and the refusal raised when it raised one."""
    require = _auth().require  # the rule by permission name; authorize() takes an operation id
    try:
        result = require(claims, operation, **where)
    except Exception as error:
        if getattr(error, "status", None) is None:
            raise  # not a refusal: an implementation fault fails the row
        return False, error
    return result is not False, None


# --- the control: a token the control plane signed verifies --------------------------------------


def test_a01_a_signed_token_verifies_with_its_claims():
    claims = _verified()
    assert claims.principal_id == "usr_ann_01"
    assert dict(claims.projects) == {BILLING: "tech_lead", SEARCH: "developer"}
    assert claims.company_owner is False
    assert dict(claims.spaces) == {SPACE: frozenset({"brain.write", "brain.revert"})}


def test_a02_a_token_living_exactly_the_lifetime_verifies():
    now = int(time.time())
    assert _verified(iat=now, exp=now + LIFETIME).principal_id == "usr_ann_01"


# --- forged algorithms and keys ------------------------------------------------------------------


@pytest.mark.parametrize("alg", ["none", "None", "NONE", ""])
def test_f01_an_unsigned_token_is_refused(alg):
    keys = _keyset()
    _verified(keys)
    header = _b64(json.dumps({"alg": alg, "kid": "k-rsa"}).encode())
    token = f"{header}.{_b64(json.dumps(_claims()).encode())}."
    _refused(token, keys)


@pytest.mark.parametrize("key", ["rsa", "ec"])
def test_f02_an_hs256_token_keyed_with_the_published_public_key_is_refused(key):
    keys = _keyset()
    _verified(keys)
    public_pem = (
        _keys()[key]
        .public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    )
    # signed by hand: PyJWT itself refuses a public key as an HMAC secret
    head = _b64(json.dumps({"alg": "HS256", "kid": _kid(key)}).encode())
    signed = f"{head}.{_b64(json.dumps(_claims()).encode())}"
    mac = hmac.new(public_pem, signed.encode(), hashlib.sha256).digest()
    _refused(f"{signed}.{_b64(mac)}", keys)


@pytest.mark.parametrize(
    ("key", "alg", "kid"),
    [
        ("rsa", "ES256", "k-rsa"),
        ("ec", "RS256", "k-ec"),
        ("rsa", "RS256", "k-ec"),
        ("ec", "ES256", "k-rsa"),
    ],
)
def test_f03_a_token_whose_algorithm_or_kid_belongs_to_the_other_key_is_refused(key, alg, kid):
    keys = _keyset()
    _verified(keys)
    token = _reheader(_sign(_claims(), key=key), alg=alg, kid=kid)
    _refused(token, keys)


@pytest.mark.parametrize("kid", [None, "k-attacker", "k-rsa"])
def test_f04_an_embedded_jwk_header_is_never_the_key(kid):
    keys = _keyset()
    _verified(keys)
    attacker = _public_jwk("attacker")
    headers: dict[str, Any] = {"jwk": attacker}
    if kid is not None:
        headers["kid"] = kid
    token = jwt.encode(_claims(), _keys()["attacker"], algorithm="RS256", headers=headers)
    _refused(token, keys)


@pytest.mark.parametrize(
    "header",
    [
        {"jku": "https://attacker.example/jwks.json"},
        {"x5u": "https://attacker.example/cert.pem"},
        {"x5c": ["MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA"]},
    ],
    ids=["jku", "x5u", "x5c"],
)
def test_f05_key_location_headers_are_ignored(header):
    keys = _keyset()
    _verified(keys)
    token = jwt.encode(
        _claims(), _keys()["attacker"], algorithm="RS256", headers={"kid": "k-attacker", **header}
    )
    _refused(token, keys)


@pytest.mark.parametrize(
    "kid",
    [
        "../../etc/passwd",
        "' OR '1'='1",
        "",
        "k-rsa\x00",
        "K-RSA",
        " k-rsa",
        "k-rsa/../k-ec",
        "https://attacker.example/k",
        0,
        True,
        ["k-rsa"],
        {"kid": "k-rsa"},
    ],
    ids=repr,
)
def test_f06_a_hostile_kid_is_an_unknown_key_and_refused(kid):
    keys = _keyset()
    _verified(keys)
    token = _sign_rs256_raw({"alg": "RS256", "kid": kid}, _claims())
    _refused(token, keys)


@pytest.mark.parametrize("damage", ["flip", "attacker_key", "truncated", "payload_swap"])
def test_f07_a_bad_signature_is_refused(damage):
    keys = _keyset()
    _verified(keys)
    good = _sign(_claims())
    if damage == "flip":
        token = good[:-1] + ("A" if good[-1] != "A" else "B")
    elif damage == "attacker_key":
        token = _sign(_claims(), key="attacker", kid="k-rsa")
    elif damage == "truncated":
        head, _, signature = good.rpartition(".")
        token = f"{head}.{signature[:12]}"
    else:
        other = _sign(_claims(sub="usr_owen_01", principal={"id": "usr_owen_01"}))
        token = f"{good.split('.')[0]}.{other.split('.')[1]}.{good.split('.')[2]}"
    _refused(token, keys)


@pytest.mark.parametrize(
    "token",
    ["", "a.b", "a.b.c.d", "not-a-jwt", "x" * 1_000_000, "....", "eyJ.eyJ.", "%%%.%%%.%%%"],
    ids=["empty", "two", "four", "word", "megabyte", "dots", "short", "percent"],
)
def test_f08_a_malformed_token_is_refused_not_faulted(token):
    _refused(token, _keyset())


def test_f09_a_bearer_prefix_inside_the_token_is_refused():
    keys = _keyset()
    _verified(keys)
    _refused(f"Bearer {_sign(_claims())}", keys)


@pytest.mark.parametrize(
    "header",
    [["RS256"], "RS256", {"alg": 256, "kid": "k-rsa"}, {"alg": ["RS256"], "kid": "k-rsa"}],
    ids=["array", "string", "alg_number", "alg_array"],
)
def test_f10_a_header_that_is_not_an_algorithm_object_is_refused(header):
    keys = _keyset()
    _verified(keys)
    _refused(_sign_rs256_raw(header, _claims()), keys)


# --- lifetime and claims -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param(lambda now: {"exp": now}, id="exp_is_now"),
        pytest.param(lambda now: {"exp": now - 1}, id="exp_past"),
        pytest.param(lambda now: {"exp": _DROP}, id="exp_missing"),
        pytest.param(lambda now: {"exp": str(now + LIFETIME)}, id="exp_string"),
        pytest.param(lambda now: {"exp": now + LIFETIME + 1}, id="lifetime_601"),
        pytest.param(lambda now: {"iat": now + 3600, "exp": now + 4200}, id="iat_future"),
        pytest.param(lambda now: {"iat": _DROP}, id="iat_missing"),
        pytest.param(lambda now: {"iat": "soon"}, id="iat_string"),
    ],
)
def test_t01_a_token_outside_its_window_is_refused(changes):
    keys = _keyset()
    _verified(keys)
    now = int(time.time())
    _refused(_sign(_claims(now=now, **changes(now))), keys)


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": "kroker-dev"},
        {"iss": "Kroker"},
        {"iss": _DROP},
        {"aud": "kroker"},
        {"aud": "KROKER-GATEWAY"},
        {"aud": ["kroker-gateway-x"]},
        {"aud": _DROP},
    ],
    ids=[
        "iss_other",
        "iss_case",
        "iss_missing",
        "aud_other",
        "aud_case",
        "aud_list",
        "aud_missing",
    ],
)
def test_t02_a_token_for_another_issuer_or_audience_is_refused(changes):
    keys = _keyset()
    _verified(keys)
    _refused(_sign(_claims(**changes)), keys)


@pytest.mark.parametrize(
    "claim", ["sub", "principal", "projects", "brain_space_grants", "company_owner"]
)
def test_t03_a_token_missing_a_required_claim_is_refused(claim):
    keys = _keyset()
    _verified(keys)
    _refused(_sign(_claims(**{claim: _DROP})), keys)


@pytest.mark.parametrize(
    "changes",
    [
        {"projects": {BILLING: "tech_lead"}},
        {"projects": [{"project_id": "../etc", "role": "owner"}]},
        {"projects": [{"project_id": BILLING}]},
        {"company_owner": "yes"},
        {"sub": ["usr_ann_01"]},
        {"principal": "usr_ann_01"},
    ],
    ids=[
        "projects_object",
        "project_id_path",
        "role_missing",
        "owner_as_string",
        "sub_list",
        "principal_string",
    ],
)
def test_t04_malformed_claims_are_refused(changes):
    keys = _keyset()
    _verified(keys)
    _refused(_sign(_claims(**changes)), keys)


# --- the key set ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "document",
    [
        ConnectionError("the ingest interface is down"),
        None,
        "keys",
        {"keys": None},
        {"keys": [{"kty": "oct", "kid": "k-rsa", "k": _b64(b"s" * 32)}]},
    ],
    ids=["unreachable", "null", "string", "keys_null", "symmetric_secret_in_set"],
)
def test_k01_a_key_set_that_cannot_be_read_refuses_every_token(document):
    keys = _auth().KeySet(_Fetch(document))
    secret_token = jwt.encode(_claims(), b"s" * 32, algorithm="HS256", headers={"kid": "k-rsa"})
    _refused(_sign(_claims()), keys)  # the control plane's own token, with no readable set
    _refused(secret_token, keys)


def test_k02_unknown_kid_tokens_cause_at_most_one_refetch():
    fetch = _Fetch(_jwks())
    keys = _auth().KeySet(fetch)
    _verified(keys)
    for number in range(50):
        _refused(_sign(_claims(), key="attacker", kid=f"k-flood-{number}"), keys)
    assert fetch.calls <= 2, fetch.calls


def test_k03_a_new_kid_is_accepted_after_one_refetch():
    published = {"keys": [_public_jwk("rsa")]}
    fetch = _Fetch(published)
    keys = _auth().KeySet(fetch)
    _verified(keys)
    published["keys"].append(_public_jwk("ec"))
    token = _sign(_claims(), key="ec")
    assert _auth().verify(token, keys).principal_id == "usr_ann_01"
    assert fetch.calls == 2, fetch.calls


def test_k04_a_failed_refetch_refuses_an_unknown_kid():
    fetch = _Fetch(_jwks())
    keys = _auth().KeySet(fetch)
    _verified(keys)
    fetch.document = ConnectionError("the ingest interface is down")
    _refused(_sign(_claims(), key="ec", kid="k-after-outage"), keys)


# --- authorization -------------------------------------------------------------------------------


@pytest.mark.parametrize("operation", ["project.read", "decision.answer", "work.start"])
def test_p01_a_project_outside_the_token_is_scope_missing(operation):
    claims = _verified()
    allowed, _ = _decide(claims, "project.read", project=BILLING)
    assert allowed, "control: a project in the token is read"
    allowed, error = _decide(claims, operation, project=PLAIN)
    assert not allowed
    assert error is not None, "a refusal must raise with its status and code"
    assert (error.status, error.code) == (403, "scope_missing")


@pytest.mark.parametrize("operation", ["decision.answer", "work.start", "chat.post"])
def test_p02_a_viewer_gets_no_role_without_a_project_named(operation):
    viewer = _verified(projects=[{"project_id": SEARCH, "role": "viewer"}])
    allowed, _ = _decide(viewer, "project.read")
    assert allowed, "control: a viewer reads"
    allowed, _ = _decide(viewer, operation)
    assert not allowed


def test_p03_a_project_role_outside_its_rule_is_refused_on_that_project():
    viewer = _verified(projects=[{"project_id": BILLING, "role": "viewer"}])
    assert _decide(viewer, "project.read", project=BILLING)[0]
    assert not _decide(viewer, "work.start", project=BILLING)[0]
    assert not _decide(viewer, "decision.answer", project=BILLING)[0]


def test_p04_no_project_named_allows_any_role_the_token_holds():
    ann = _verified()
    assert _decide(ann, "decision.answer")[0], "control: a tech_lead answers decisions"


@pytest.mark.parametrize(
    "claims_changes",
    [
        {"projects": [{"project_id": BILLING, "role": "owner"}]},
        {"projects": [{"project_id": BILLING, "role": "tech_lead"}]},
    ],
    ids=["owner", "tech_lead"],
)
def test_p05_connection_manage_is_refused_unless_company_owner(claims_changes):
    claims = _verified(**claims_changes)
    allowed, error = _decide(claims, "connection.manage", project=BILLING)
    assert not allowed
    assert error is None or error.status == 403, error


def test_p06_connection_manage_is_allowed_to_the_company_owner():
    owner = _verified(company_owner=True, projects=[])
    assert _decide(owner, "connection.manage")[0]


@pytest.mark.parametrize(
    ("grants", "operation", "space"),
    [
        (["brain.write"], "brain.revert", SPACE),
        (["brain.write"], "brain.write", OTHER_SPACE),
        (["brain.write", "brain.revert"], "brain.quarantine", SPACE),
        ([], "brain.write", SPACE),
    ],
    ids=["revert_not_granted", "space_not_in_token", "quarantine_not_granted", "no_grants"],
)
def test_p07_brain_operations_need_the_grant_of_that_space(grants, operation, space):
    claims = _verified(brain_space_grants=[{"space_id": SPACE, "grants": grants}])
    assert _decide(
        _verified(brain_space_grants=[{"space_id": SPACE, "grants": ["brain.write"]}]),
        "brain.write",
        space=SPACE,
    )[0], "control: a granted write is allowed"
    assert not _decide(claims, operation, space=space)[0]


@pytest.mark.parametrize("operation", ["no.such.operation", "project.READ", ""])
def test_p08_an_unknown_operation_raises(operation):
    claims = _verified()
    assert _decide(claims, "project.read", project=BILLING)[0], "control"
    authorize = _auth().authorize
    with pytest.raises(Exception):  # noqa: B017 - any raise: an unknown operation is never allowed
        authorize(claims, operation, project=BILLING)


def test_p09_claims_are_frozen():
    claims = _verified()
    with pytest.raises(AttributeError):  # a frozen dataclass raises FrozenInstanceError, a subclass
        claims.company_owner = True  # type: ignore[misc]


# --- GatewayAuth, through a dmr controller in a child interpreter --------------------------------


class _JwksHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - http.server's name
        if (
            self.path != "/ingest/v1/jwks"
            or self.headers.get("Authorization") != f"Bearer {INGEST}"
        ):
            self.send_response(401)
            self.end_headers()
            return
        body = json.dumps(_jwks()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "max-age=300")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: Any) -> None:
        return


@pytest.fixture(scope="module")
def gateway():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _JwksHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        valid = _sign(_claims())
        expired = _sign(_claims(iat=int(time.time()) - 7200, exp=int(time.time()) - 3600))
        tokens = {
            "valid": valid,
            "alg_none": _reheader(valid, alg="none").rsplit(".", 1)[0] + ".",
            "expired": expired,
            "session": "opaque-session-token",
            "basic": _b64(f"ann:{valid}".encode()),
        }
        command = "import gateway_auth_probes as p; p._setup(); p.run(); p._emit()"
        environment = {k: v for k, v in os.environ.items() if not k.startswith(ENV_BLOCK)}
        environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE)])
        environment["DJANGO_SETTINGS_MODULE"] = "kroker_gateway.settings"
        environment["KROKER_INGEST_URL"] = f"http://127.0.0.1:{server.server_port}/ingest/v1"
        environment["KROKER_INGEST_TOKEN"] = INGEST
        environment["T411_TOKENS"] = json.dumps(tokens)
        done = subprocess.run(
            [sys.executable, "-c", command],
            cwd=REPO, env=environment, capture_output=True, text=True, check=False, timeout=300,
        )  # fmt: skip
        lines = done.stdout.strip().splitlines()
        if done.returncode != 0 or not lines:
            return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
        return json.loads(lines[-1])
    finally:
        server.shutdown()
        server.server_close()


def _answer(gateway: dict[str, Any], name: str) -> dict[str, Any]:
    assert "crash" not in gateway, gateway["crash"]
    assert "raised" not in gateway[name], gateway[name]
    return gateway[name]


def test_g00_a_valid_gateway_token_reaches_the_controller(gateway):
    answer = _answer(gateway, "valid")
    assert answer["status"] == 200, answer
    assert json.loads(answer["text"]) == {"principal": "usr_ann_01"}


@pytest.mark.parametrize(
    "name", ["none_header", "cookie_only", "pat", "basic", "forged_none", "expired"]
)
def test_g01_a_request_without_a_valid_bearer_is_401_problem_json(gateway, name):
    assert _answer(gateway, "valid")["status"] == 200, "control: the valid token passes"
    answer = _answer(gateway, name)
    assert answer["status"] == 401, answer
    assert answer["type"].startswith("application/problem+json"), answer
    assert "usr_ann_01" not in answer["text"], "no claim reaches a refused request"
