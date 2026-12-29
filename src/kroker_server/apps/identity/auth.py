"""The OIDC authorization-code flow with PKCE, as the API runs it for the browser (ADR-30).

Protocol only: no database. A refusal is an :class:`ApiProblem` that names no token, code or secret.
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
import jwt

from ...http.problems import ApiProblem

ALGORITHMS = ("RS256", "ES256")
_RETURN_TO = re.compile(r"/([^/]|\Z)")  # the contract's '^/([^/]|$)', matched at the start


def _invalid(detail: str) -> ApiProblem:
    return ApiProblem(400, "validation_failed", detail)


def pkce() -> tuple[str, str]:
    """A verifier and its S256 challenge (RFC 7636)."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def safe_return_to(value: str | None) -> str:
    """A path of the console, never another origin; ``/`` when none is named."""
    if value is None:
        return "/"
    # a browser reads a backslash as a slash, and drops tabs and newlines
    if not _RETURN_TO.match(value) or "\\" in value or not value.isprintable():
        raise _invalid("return_to is not a path of the console.")
    return value


class Provider:
    """One OIDC provider and this console's client of it."""

    def __init__(
        self,
        issuer: str,
        client_id: str,
        client_secret: str | None,
        redirect_uri: str,
        http: httpx.Client,
    ) -> None:
        self.issuer = issuer
        self.client_id = client_id
        self.redirect_uri = redirect_uri
        self._secret = client_secret
        self._http = http
        self._metadata: dict[str, Any] | None = None

    def __repr__(self) -> str:
        return f"Provider(issuer={self.issuer!r}, client_id={self.client_id!r})"

    def _json(self, url: str) -> dict[str, Any]:
        try:
            answer = self._http.get(url)
            answer.raise_for_status()
            held = answer.json()
        except (httpx.HTTPError, ValueError):
            raise _invalid("The identity provider could not be read.") from None
        if not isinstance(held, dict):
            raise _invalid("The identity provider answered something else.")
        return held

    def _discovered(self, name: str) -> str:
        if self._metadata is None:
            url = self.issuer.rstrip("/") + "/.well-known/openid-configuration"
            held = self._json(url)
            if held.get("issuer") != self.issuer:
                raise _invalid("The identity provider names another issuer.")
            self._metadata = held
        value = self._metadata.get(name)
        # an endpoint is fetched, or is where a browser is sent: a web address alone
        if not isinstance(value, str) or urlsplit(value).scheme not in ("http", "https"):
            raise _invalid("The identity provider's description is incomplete.")
        return value

    def authorization_url(self, state: str, nonce: str, challenge: str) -> str:
        endpoint = self._discovered("authorization_endpoint")
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "scope": "openid email profile",
                "state": state,
                "nonce": nonce,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"{endpoint}{'&' if '?' in endpoint else '?'}{query}"

    def exchange(self, code: str, verifier: str) -> str:
        """The id token the provider gives for `code`."""
        endpoint = self._discovered("token_endpoint")
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
            "client_id": self.client_id,
            "code_verifier": verifier,
        }
        try:
            answer = (
                self._http.post(endpoint, data=form, auth=(self.client_id, self._secret))
                if self._secret
                else self._http.post(endpoint, data=form)
            )
        except httpx.HTTPError:
            raise _invalid("The identity provider could not be reached.") from None
        if 400 <= answer.status_code < 500:
            raise ApiProblem(403, "provider_refused", "The identity provider refused the sign-in.")
        try:
            answer.raise_for_status()
            token = answer.json()["id_token"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise _invalid("The identity provider gave no identity.") from None
        if not isinstance(token, str):
            raise _invalid("The identity provider gave no identity.")
        return token

    def verify(self, id_token: str, nonce: str) -> dict[str, Any]:
        """The claims of `id_token`, once its signature and claims hold."""
        refused = _invalid("The identity token does not verify.")
        try:
            header = jwt.get_unverified_header(id_token)
            algorithm = header.get("alg")
            # no compressed tokens: nothing here inflates what a stranger sent
            if algorithm not in ALGORITHMS or "zip" in header:
                raise refused
            keys = self._json(self._discovered("jwks_uri")).get("keys")
            wanted = [
                key
                for key in keys or []
                if key.get("kid") == header.get("kid")
                and key.get("use", "sig") == "sig"
                # PyJWK would read a key published for another algorithm under this one
                and key.get("alg", algorithm) == algorithm
            ]
            if len(wanted) != 1:
                raise refused
            key = jwt.PyJWK(wanted[0], algorithm=algorithm)
            claims = jwt.decode(
                id_token,
                key.key,
                algorithms=[algorithm],
                audience=self.client_id,
                issuer=self.issuer,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except ApiProblem:
            raise
        except (jwt.PyJWTError, ValueError, TypeError, KeyError, AttributeError):
            raise refused from None
        if type(claims["exp"]) not in (int, float):  # PyJWT reads a numeric string as a time
            raise refused
        if "azp" in claims and claims["azp"] != self.client_id:
            raise refused
        if claims.get("nonce") != nonce or not isinstance(claims["sub"], str) or not claims["sub"]:
            raise refused
        return claims
