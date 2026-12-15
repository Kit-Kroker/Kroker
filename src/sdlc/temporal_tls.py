"""TLS to Temporal, from four environment variables (027 T113, FR-PLT-017: mutual TLS).

``dev`` sets none of them and connects in the clear. The ``prod`` profile sets all four on every
process that reaches Temporal, and the server refuses a client without a certificate. The names
are the ones T111 chose for its own setup script, so one set of variables serves the engine and
its tools:

- ``TEMPORAL_TLS_CA``: the authority's certificate, in PEM. Alone, it verifies the server.
- ``TEMPORAL_TLS_CERT`` and ``TEMPORAL_TLS_KEY``: this process's pair, in PEM. They go together.
- ``TEMPORAL_TLS_SERVER_NAME``: the name the server's certificate must carry, when the address
  dialled is not that name (``temporal:7233`` inside the stack, a published port outside it).

A wrong setting is a :class:`TemporalTLSConfigError` naming the variable: a file that is missing,
unreadable or not PEM, half a pair, a server name with a control character. No message quotes a
file's content.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

from temporalio.client import TLSConfig

TLS_CA_ENV = "TEMPORAL_TLS_CA"
"""The authority's certificate: with it alone the server is verified and no certificate is sent."""

TLS_CERT_ENV = "TEMPORAL_TLS_CERT"
"""This process's certificate, in PEM."""

TLS_KEY_ENV = "TEMPORAL_TLS_KEY"
"""This process's private key, in PEM."""

TLS_SERVER_NAME_ENV = "TEMPORAL_TLS_SERVER_NAME"
"""The name the server's certificate must carry, when the dialled address is another."""


class TemporalTLSConfigError(ValueError):
    """The TLS settings are wrong. The message names the variable, never a file's content."""


_BLOCK = re.compile(rb"-----BEGIN [A-Z0-9 ]+-----.*?-----END [A-Z0-9 ]+-----", re.S)


def _read_pem(name: str, path: str) -> bytes:
    """The bytes of a PEM file: it holds at least one block that opens and closes, else the
    variable is named. A directory or a missing file is the same refusal. No message quotes the
    file."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        raise TemporalTLSConfigError(f"{name} cannot be read: {path}") from None
    if not _BLOCK.search(data):
        raise TemporalTLSConfigError(f"{name} is not a PEM file: {path}")
    return data


def tls_from_env(environ: Mapping[str, str] | None = None) -> TLSConfig | None:
    """The Temporal client's TLS settings from the environment, or ``None`` without TLS.

    ``environ`` None means ``os.environ``. Empty values count as unset.
    """
    env = os.environ if environ is None else environ
    ca_path = env.get(TLS_CA_ENV, "").strip()
    cert_path = env.get(TLS_CERT_ENV, "").strip()
    key_path = env.get(TLS_KEY_ENV, "").strip()
    server_name = env.get(TLS_SERVER_NAME_ENV, "")
    if not ca_path and not cert_path and not key_path and not server_name.strip():
        return None
    if (cert_path and not key_path) or (key_path and not cert_path):
        raise TemporalTLSConfigError(
            f"{TLS_CERT_ENV} and {TLS_KEY_ENV} go together: give both or neither"
        )
    if any(ord(char) < 32 or ord(char) == 127 for char in server_name):
        raise TemporalTLSConfigError(f"{TLS_SERVER_NAME_ENV} must be one line of text")
    ca = _read_pem(TLS_CA_ENV, ca_path) if ca_path else None
    cert = _read_pem(TLS_CERT_ENV, cert_path) if cert_path else None
    key = _read_pem(TLS_KEY_ENV, key_path) if key_path else None
    return TLSConfig(
        server_root_ca_cert=ca,
        client_cert=cert,
        client_private_key=key,
        verification_server_name=server_name.strip() or None,
    )
