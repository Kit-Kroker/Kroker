"""Secrets in the data store, envelope-encrypted with the install's key (027 T213, FR-PLT-040).

    ring = Keyring.from_env()                               the install key, at boot
    store = PostgresSecretsBackend(pools, ring)             pools hold the kroker_secrets role
    store.set("project/p1/api-key", value, "cli:alice")

A fresh data key encrypts each value (AES-256-GCM, the name as associated data) and the install
key wraps that data key. So rotating the install key re-wraps data keys and never re-encrypts a
value, and an envelope moved to another row opens under neither name.

No error, repr or log line holds a value or a key. Errors that would chain a library's quotation
of its input are raised outside the ``except`` block, so ``__context__`` holds nothing either.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..storage.postgres import RolePools

ROLE = "kroker_secrets"
KEY_VAR = "KROKER_SECRETS_KEY"
PREVIOUS_KEYS_VAR = "KROKER_SECRETS_KEY_PREVIOUS"
MAX_VALUE_BYTES = 65536
CONNECT_TIMEOUT_S = 10.0

_SEGMENT = r"[a-z0-9][a-z0-9_-]*"
# the two shapes of the DDL's CHECK (docs/data-model/data.sql, secret_name_shape)
_NAME_RE = re.compile(rf"company/{_SEGMENT}|project/{_SEGMENT}/{_SEGMENT}")

# version | key id | wrap nonce | wrapped data key | value nonce | value ciphertext and tag
_VERSION = b"\x01"
_KEY_BYTES = 32
_ID_BYTES = 8
_NONCE_BYTES = 12
_TAG_BYTES = 16
_WRAPPED_BYTES = _KEY_BYTES + _TAG_BYTES
_HEADER_BYTES = 1 + _ID_BYTES + _NONCE_BYTES + _WRAPPED_BYTES
_MIN_BYTES = _HEADER_BYTES + _NONCE_BYTES + _TAG_BYTES


class SecretsError(Exception):
    """Base of every error of this package."""


class SecretNameError(SecretsError):
    """The name is neither ``company/<name>`` nor ``project/<id>/<name>``."""


class SecretValueError(SecretsError):
    """The value, or who sets it, is not acceptable."""


class SecretNotFound(SecretsError):
    """No secret of that name is stored."""


class SecretsKeyError(SecretsError):
    """The environment does not give the install key, or gives it badly."""


class SecretDecryptError(SecretsError):
    """The stored envelope cannot be opened by any key of the ring."""


@dataclass(frozen=True)
class SecretMeta:
    """What may be known of a secret without its value."""

    name: str
    set_by: str
    set_at: datetime


def check_name(name: str) -> str:
    """``name`` if it has one of the two shapes, else :class:`SecretNameError`."""
    if isinstance(name, str) and _NAME_RE.fullmatch(name):
        return name
    raise SecretNameError("a secret name is company/<name> or project/<id>/<name>, lower case")


def _encode_value(value: str) -> bytes:
    data: bytes | None = None
    if isinstance(value, str):
        try:
            data = value.encode("utf-8")
        except UnicodeEncodeError:
            data = None
    if data is None:
        raise SecretValueError("a secret value is text that UTF-8 can encode")
    if not data:
        raise SecretValueError("a secret value is not empty")
    if len(data) > MAX_VALUE_BYTES:
        raise SecretValueError(f"a secret value is at most {MAX_VALUE_BYTES} bytes")
    return data


def _decode_key(text: str, variable: str) -> bytes:
    key: bytes | None = None
    try:
        key = base64.b64decode(text.strip(), validate=True)
    except (binascii.Error, ValueError):
        key = None
    if key is None or len(key) != _KEY_BYTES:
        raise SecretsKeyError(f"{variable} must be standard base64 of exactly {_KEY_BYTES} bytes")
    return key


def _key_id(key: bytes) -> bytes:
    return hashlib.sha256(b"kroker-secrets-key-id" + key).digest()[:_ID_BYTES]


class Keyring:
    """The install key, which seals, and older keys, which only open."""

    def __init__(self, current: bytes, previous: Sequence[bytes] = ()) -> None:
        self.current_id = _key_id(current)
        self._current = current
        self._keys = {_key_id(key): key for key in (current, *previous)}

    def __repr__(self) -> str:
        return f"Keyring({len(self._keys)} key(s))"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Keyring:
        environ = os.environ if env is None else env
        raw = environ.get(KEY_VAR, "")
        if not raw.strip():
            raise SecretsKeyError(f"{KEY_VAR} is required")
        previous = [
            _decode_key(part, PREVIOUS_KEYS_VAR)
            for part in environ.get(PREVIOUS_KEYS_VAR, "").split(",")
            if part.strip()
        ]
        return cls(_decode_key(raw, KEY_VAR), previous)

    def wrap(self, data_key: bytes, name: str) -> bytes:
        """The header of an envelope: ``data_key`` wrapped under the current key."""
        nonce = os.urandom(_NONCE_BYTES)
        wrapped = AESGCM(self._current).encrypt(nonce, data_key, _wrap_aad(name))
        return _VERSION + self.current_id + nonce + wrapped

    def unwrap(self, name: str, blob: bytes) -> bytes:
        """The data key of ``blob``, or :class:`SecretDecryptError`."""
        if isinstance(blob, bytes) and len(blob) >= _MIN_BYTES and blob[:1] == _VERSION:
            key = self._keys.get(blob[1 : 1 + _ID_BYTES])
            if key is not None:
                nonce = blob[1 + _ID_BYTES : 1 + _ID_BYTES + _NONCE_BYTES]
                wrapped = blob[1 + _ID_BYTES + _NONCE_BYTES : _HEADER_BYTES]
                try:
                    return AESGCM(key).decrypt(nonce, wrapped, _wrap_aad(name))
                except InvalidTag:
                    pass
        raise SecretDecryptError(f"the stored envelope of {name} cannot be opened")


def _wrap_aad(name: str) -> bytes:
    return b"kroker-secret-key:" + name.encode("utf-8")


def seal(keyring: Keyring, name: str, value: str) -> bytes:
    """The envelope of ``value`` under a fresh data key."""
    check_name(name)
    data = _encode_value(value)
    data_key = AESGCM.generate_key(bit_length=_KEY_BYTES * 8)
    nonce = os.urandom(_NONCE_BYTES)
    ciphertext = AESGCM(data_key).encrypt(nonce, data, name.encode("utf-8"))
    return keyring.wrap(data_key, name) + nonce + ciphertext


def open_envelope(keyring: Keyring, name: str, blob: bytes) -> str:
    """The value of an envelope, or :class:`SecretDecryptError`."""
    check_name(name)
    data_key = keyring.unwrap(name, blob)
    nonce = blob[_HEADER_BYTES : _HEADER_BYTES + _NONCE_BYTES]
    value: str | None = None
    try:
        data = AESGCM(data_key).decrypt(
            nonce, blob[_HEADER_BYTES + _NONCE_BYTES :], name.encode("utf-8")
        )
        value = data.decode("utf-8")
    except (InvalidTag, UnicodeDecodeError):
        value = None
    if value is None:
        raise SecretDecryptError(f"the stored envelope of {name} cannot be opened")
    return value


class SecretsBackend(Protocol):
    """Where secrets are kept. Community keeps them in the data store; ``ee/`` may not."""

    def set(self, name: str, value: str, set_by: str) -> SecretMeta: ...

    def get(self, name: str) -> str: ...

    def describe(self, name: str) -> SecretMeta | None: ...

    def rotate(self) -> int: ...


class PostgresSecretsBackend:
    """``secrets.secret``, reached through the ``kroker_secrets`` login alone."""

    def __init__(self, pools: RolePools, keyring: Keyring) -> None:
        self._pools = pools
        self._keyring = keyring

    def set(self, name: str, value: str, set_by: str) -> SecretMeta:
        check_name(name)
        _encode_value(value)
        if not isinstance(set_by, str) or not set_by.strip():
            raise SecretValueError("set_by names who set the secret and is not blank")
        blob = seal(self._keyring, name, value)
        with self._pools.connection(ROLE, timeout=CONNECT_TIMEOUT_S) as conn:
            row = conn.execute(
                "INSERT INTO secrets.secret (name, value, set_by, set_at)"
                " VALUES (%s, %s, %s, clock_timestamp())"
                " ON CONFLICT (name) DO UPDATE SET value = EXCLUDED.value,"
                " set_by = EXCLUDED.set_by, set_at = EXCLUDED.set_at"
                " RETURNING set_at",
                (name, blob, set_by),
            ).fetchone()
        assert row is not None  # RETURNING on an upsert always gives the row
        return SecretMeta(name=name, set_by=set_by, set_at=row[0])

    def get(self, name: str) -> str:
        check_name(name)
        with self._pools.connection(ROLE, timeout=CONNECT_TIMEOUT_S) as conn:
            row = conn.execute(
                "SELECT value FROM secrets.secret WHERE name = %s", (name,)
            ).fetchone()
        if row is None:
            raise SecretNotFound(f"no secret named {name}")
        return open_envelope(self._keyring, name, bytes(row[0]))

    def describe(self, name: str) -> SecretMeta | None:
        check_name(name)
        with self._pools.connection(ROLE, timeout=CONNECT_TIMEOUT_S) as conn:
            row = conn.execute(
                "SELECT set_by, set_at FROM secrets.secret WHERE name = %s", (name,)
            ).fetchone()
        return None if row is None else SecretMeta(name=name, set_by=row[0], set_at=row[1])

    def rotate(self) -> int:
        """Re-wraps under the current key every data key another key wrapped. One transaction:
        a row that cannot be opened leaves every row as it was."""
        rewrapped = 0
        with self._pools.connection(ROLE, timeout=CONNECT_TIMEOUT_S) as conn:
            rows = conn.execute(
                "SELECT name, value FROM secrets.secret ORDER BY name FOR UPDATE"
            ).fetchall()
            for name, stored in rows:
                blob = bytes(stored)
                open_envelope(self._keyring, name, blob)  # the whole row, not the header alone
                if blob[1 : 1 + _ID_BYTES] == self._keyring.current_id:
                    continue
                data_key = self._keyring.unwrap(name, blob)
                conn.execute(
                    "UPDATE secrets.secret SET value = %s WHERE name = %s",
                    (self._keyring.wrap(data_key, name) + blob[_HEADER_BYTES:], name),
                )
                rewrapped += 1
        return rewrapped
