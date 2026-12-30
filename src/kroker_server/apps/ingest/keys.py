"""The keys the API signs gateway tokens with, and their public JWK Set (027 T418; ADR-30).

``KROKER_SIGNING_KEY_FILES`` names PEM private keys, comma-separated: the first signs, all are
published, so a key is rotated by adding the new one first. With none named, a process makes its
own, and its tokens end with it.
"""

from __future__ import annotations

import base64
import functools
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from django.conf import settings


@dataclass(frozen=True)
class SigningKey:
    kid: str
    algorithm: str  # RS256 or ES256
    private: Any
    public_jwk: dict[str, str]

    def __repr__(self) -> str:
        return f"SigningKey(kid={self.kid!r}, algorithm={self.algorithm!r})"


def _b64(number: int, length: int = 0) -> str:
    raw = number.to_bytes(length or (number.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def signing_key(private: Any) -> SigningKey:
    if isinstance(private, rsa.RSAPrivateKey) and private.key_size >= 2048:
        numbers = private.public_key().public_numbers()
        members = {"kty": "RSA", "n": _b64(numbers.n), "e": _b64(numbers.e)}
        algorithm = "RS256"
    elif isinstance(private, ec.EllipticCurvePrivateKey) and private.curve.name == "secp256r1":
        point = private.public_key().public_numbers()
        members = {"kty": "EC", "crv": "P-256", "x": _b64(point.x, 32), "y": _b64(point.y, 32)}
        algorithm = "ES256"
    else:
        raise RuntimeError("a signing key is RSA of 2048 bits or more, or EC P-256")
    public = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    kid = hashlib.sha256(public).hexdigest()[:32]
    jwk = {**members, "use": "sig", "alg": algorithm, "kid": kid}
    return SigningKey(kid, algorithm, private, jwk)


@functools.cache
def _load(files: tuple[str, ...]) -> tuple[SigningKey, ...]:
    if not files:
        return (signing_key(ec.generate_private_key(ec.SECP256R1())),)
    return tuple(
        signing_key(serialization.load_pem_private_key(Path(name).read_bytes(), password=None))
        for name in files
    )


def keys() -> tuple[SigningKey, ...]:
    """The configured keys, the signing one first."""
    return _load(tuple(settings.SIGNING_KEY_FILES))


def jwk_set() -> dict[str, Any]:
    return {"keys": [dict(key.public_jwk) for key in keys()]}
