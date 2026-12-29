"""027 T407: a stub OIDC provider for the sign-in rows, served from the test process on loopback.

It serves discovery, a JWKS with a real RSA and a real P-256 key, an authorization endpoint that
issues a code and redirects the way a browser would be redirected, and a token endpoint that checks
the PKCE verifier and the client's secret before it answers. Its id tokens are signed for real
(RS256, ES256), so a check that passes here passes against a real signature. `compact()` builds
tokens for the verify rows, signed with any key and algorithm a row needs.

A row sets the stub's attributes (the subject of the next login, what the token gets wrong)
before it runs; a child interpreter that runs a flow reaches the stub over loopback, and the stub
reads those attributes when it answers. A helper, not a test module: nothing here is collected.
"""

from __future__ import annotations

import base64
import functools
import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa, utils

KID_RSA = "stub-rsa"
KID_EC = "stub-ec"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def challenge_of(verifier: str) -> str:
    """The S256 code challenge of a verifier (RFC 7636)."""
    return b64url(hashlib.sha256(verifier.encode("ascii")).digest())


@functools.cache
def rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@functools.cache
def other_rsa_key() -> rsa.RSAPrivateKey:
    """A key the provider does not publish: a token signed with it must be refused."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@functools.cache
def ec_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


def jwks() -> dict[str, Any]:
    """The provider's published key set: the RSA key and the P-256 key, by kid."""
    rsa_public = rsa_key().public_key().public_numbers()
    ec_public = ec_key().public_key().public_numbers()
    return {
        "keys": [
            {
                "kty": "RSA",
                "kid": KID_RSA,
                "use": "sig",
                "alg": "RS256",
                "n": b64url(rsa_public.n.to_bytes(256, "big")),
                "e": b64url(rsa_public.e.to_bytes(3, "big")),
            },
            {
                "kty": "EC",
                "kid": KID_EC,
                "use": "sig",
                "alg": "ES256",
                "crv": "P-256",
                "x": b64url(ec_public.x.to_bytes(32, "big")),
                "y": b64url(ec_public.y.to_bytes(32, "big")),
            },
        ]
    }


def _signature(data: bytes, alg: str, key: Any) -> bytes:
    if alg == "RS256":
        return key.sign(data, padding.PKCS1v15(), hashes.SHA256())
    if alg == "RS512":
        return key.sign(data, padding.PKCS1v15(), hashes.SHA512())
    if alg == "PS256":
        pss = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)
        return key.sign(data, pss, hashes.SHA256())
    if alg == "ES256":
        r, s = utils.decode_dss_signature(key.sign(data, ec.ECDSA(hashes.SHA256())))
        return r.to_bytes(32, "big") + s.to_bytes(32, "big")
    if alg == "HS256":
        return hmac.new(key, data, hashlib.sha256).digest()
    raise ValueError(f"no signer for {alg}")


def compact(
    claims: dict[str, Any],
    *,
    alg: str = "RS256",
    key: Any = None,
    kid: str | None = KID_RSA,
    header: dict[str, Any] | None = None,
) -> str:
    """A JWS compact token: `claims` under `alg` with `key`. `alg="none"` leaves it unsigned."""
    head: dict[str, Any] = {"alg": alg, "typ": "JWT"}
    if kid is not None:
        head["kid"] = kid
    head.update(header or {})
    signing = (
        b64url(json.dumps(head, separators=(",", ":")).encode())
        + "."
        + b64url(json.dumps(claims, separators=(",", ":")).encode())
    )
    if alg == "none":
        return signing + "."
    return signing + "." + b64url(_signature(signing.encode("ascii"), alg, key))


@dataclass
class Grant:
    """One issued authorization code: what the token endpoint checks before it answers."""

    redirect_uri: str
    challenge: str
    nonce: str
    claims: dict[str, Any]
    used: bool = False


class Stub:
    """The provider, as a context manager. Configure its attributes, then run a flow against it.

    Attributes a row sets: `subject` (or the queue `subjects`, one per login), `email`, `name`,
    `alg` (RS256 or ES256 for the id tokens it signs), `claim_overrides` (merged into the claims of
    every id token; a value of None drops the claim), `discovery_issuer` and `discovery_status`,
    `token_status` and `token_body` (what the token endpoint answers instead). It records every
    request it serves in `requests`.
    """

    def __init__(self, *, client_id: str = "kroker-test-console", client_secret: str | None = None):
        self.client_id = client_id
        self.client_secret = client_secret
        self.issuer = ""
        self.subject = "sub-ann"
        self.subjects: list[str] = []
        self.email = "ann@example.test"
        self.name = "Ann Example"
        self.alg = "RS256"
        # A real provider refuses a code the second time; a row that tests the service's own
        # single use sets this, so the refusal it sees is the service's and not the stub's.
        self.allow_code_reuse = False
        self.claim_overrides: dict[str, Any] = {}
        self.discovery_issuer: str | None = None
        self.discovery_status = 200
        self.token_status: int | None = None
        self.token_body: dict[str, Any] | None = None
        self.grants: dict[str, Grant] = {}
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None

    # --- lifecycle -----------------------------------------------------------------------------

    def __enter__(self) -> Stub:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _handler_for(self))
        server.daemon_threads = True
        self._server = server
        self.issuer = f"http://127.0.0.1:{server.server_address[1]}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc: object) -> None:
        assert self._server is not None
        self._server.shutdown()
        self._server.server_close()

    # --- what the provider knows -----------------------------------------------------------------

    def next_subject(self) -> str:
        with self._lock:
            if self.subjects:
                return self.subjects.pop(0)
            return self.subject

    def claims_for(self, nonce: str) -> dict[str, Any]:
        """The claims of an id token for the login the request started."""
        now = int(time.time())
        claims: dict[str, Any] = {
            "iss": self.issuer,
            "aud": self.client_id,
            "sub": self.next_subject(),
            "email": self.email,
            "name": self.name,
            "nonce": nonce,
            "iat": now,
            "exp": now + 300,
        }
        for name, value in self.claim_overrides.items():
            if value is None:
                claims.pop(name, None)
            else:
                claims[name] = value
        return claims

    def id_token(self, grant: Grant) -> str:
        key: Any = ec_key() if self.alg == "ES256" else rsa_key()
        kid = KID_EC if self.alg == "ES256" else KID_RSA
        return compact(grant.claims, alg=self.alg, key=key, kid=kid)

    def recorded(self, path: str) -> list[dict[str, Any]]:
        return [request for request in self.requests if request["path"] == path]

    # --- the endpoints ---------------------------------------------------------------------------

    def discovery(self) -> dict[str, Any]:
        return {
            "issuer": self.discovery_issuer or self.issuer,
            "authorization_endpoint": f"{self.issuer}/authorize",
            "token_endpoint": f"{self.issuer}/token",
            "jwks_uri": f"{self.issuer}/jwks",
            "response_types_supported": ["code"],
            "id_token_signing_alg_values_supported": ["RS256", "ES256"],
        }

    def authorize(self, params: dict[str, str]) -> tuple[int, dict[str, str]]:
        if params.get("client_id") != self.client_id or params.get("response_type") != "code":
            return 400, {}
        if params.get("code_challenge_method") != "S256" or "code_challenge" not in params:
            return 400, {}
        code = secrets.token_urlsafe(24)
        grant = Grant(
            redirect_uri=params.get("redirect_uri", ""),
            challenge=params["code_challenge"],
            nonce=params.get("nonce", ""),
            claims=self.claims_for(params.get("nonce", "")),
        )
        with self._lock:
            self.grants[code] = grant
        separator = "&" if "?" in grant.redirect_uri else "?"
        location = f"{grant.redirect_uri}{separator}code={code}&state={params.get('state', '')}"
        return 302, {"Location": location}

    def token(self, form: dict[str, str], basic: str | None) -> tuple[int, dict[str, Any]]:
        if self.token_status is not None:
            return self.token_status, {"error": "invalid_request"}
        presented = form.get("client_secret", "")
        if basic:
            _, _, presented = base64.b64decode(basic.split(" ", 1)[1]).decode().partition(":")
        if self.client_secret is not None and not hmac.compare_digest(
            presented, self.client_secret
        ):
            return 401, {"error": "invalid_client"}
        code = form.get("code", "")
        with self._lock:
            grant = self.grants.get(code)
            reused = grant is not None and grant.used and not self.allow_code_reuse
            if grant is None or reused or form.get("redirect_uri") != grant.redirect_uri:
                return 400, {"error": "invalid_grant"}
            if challenge_of(form.get("code_verifier", "")) != grant.challenge:
                return 400, {"error": "invalid_grant"}
            grant.used = True
        if self.token_body is not None:
            return 200, self.token_body
        return 200, {
            "access_token": secrets.token_urlsafe(16),
            "token_type": "Bearer",
            "expires_in": 300,
            "id_token": self.id_token(grant),
        }


def _handler_for(stub: Stub) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - base's name
            return

        def _send(self, status: int, body: dict[str, Any] | bytes, headers: dict[str, str]) -> None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(status)
            if not isinstance(body, bytes):
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            url = urlsplit(self.path)
            params = {key: values[0] for key, values in parse_qs(url.query).items()}
            stub.requests.append({"path": url.path, "query": params, "headers": dict(self.headers)})
            if url.path == "/.well-known/openid-configuration":
                self._send(stub.discovery_status, stub.discovery(), {})
            elif url.path == "/jwks":
                self._send(200, jwks(), {})
            elif url.path == "/authorize":
                status, headers = stub.authorize(params)
                self._send(status, {"error": "invalid_request"} if status != 302 else {}, headers)
            else:
                self._send(404, {"error": "not_found"}, {})

        def do_POST(self) -> None:
            url = urlsplit(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            form = {
                key: values[0] for key, values in parse_qs(self.rfile.read(length).decode()).items()
            }
            basic = self.headers.get("Authorization")
            stub.requests.append({"path": url.path, "form": form, "authorization": basic})
            if url.path != "/token":
                self._send(404, {"error": "not_found"}, {})
                return
            status, body = stub.token(form, basic)
            self._send(status, body, {})

    return Handler
