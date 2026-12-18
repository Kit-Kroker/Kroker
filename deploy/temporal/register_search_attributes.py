"""027 T111 (stage BE-1): register the run read model's search attributes on a namespace.

The names and the types come from ``sdlc.contracts.search_attributes`` and are written nowhere
else: a change to that registry is registered by the next run of this job. It runs once, after
``deploy/temporal/setup.sh namespace``, and is safe to repeat: an attribute that is already there
with the right type is left alone, and only the missing ones are sent.

Two things measured on the pinned server (1.32.3) shape the checks:

- ``AddSearchAttributes`` answers a name that exists with ANOTHER type by doing nothing and
  reporting success. So the namespace is read first, a clash of types is an error before anything
  is written, and it is read again after the write.
- The frontends learn of a new attribute from a cache, not at once. A workflow that sets an
  attribute a moment after it was registered may be refused until the cache turns over (measured
  on one node: under a second to a few); that is Temporal's own behaviour, not a failure here.

Usage, inside the kroker image (it is the image that has ``sdlc``)::

    python register_search_attributes.py [--address HOST:PORT] [--namespace NAME]

Every option falls back to an environment variable, so that compose sets it once:
``TEMPORAL_ADDRESS`` (else ``TEMPORAL_HOST``), ``TEMPORAL_NAMESPACE``, ``TEMPORAL_SETUP_TIMEOUT``,
and ``TEMPORAL_TLS_CA``, ``TEMPORAL_TLS_CERT``, ``TEMPORAL_TLS_KEY``, ``TEMPORAL_TLS_SERVER_NAME``.

Exit status: 0 when every attribute is registered with its type, 1 otherwise (the reason is on
standard error and nothing is on standard output), 2 for a usage error.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from temporalio.api.enums.v1 import IndexedValueType
from temporalio.api.operatorservice.v1 import (
    AddSearchAttributesRequest,
    ListSearchAttributesRequest,
    ListSearchAttributesResponse,
)
from temporalio.client import Client, TLSConfig
from temporalio.service import RPCError, RPCStatusCode

from sdlc.contracts.search_attributes import (
    SEARCH_ATTRIBUTES,
    SearchAttribute,
    SearchAttributeType,
)

__all__ = [
    "RegistrationResult",
    "TYPE_MAP",
    "SearchAttributeConflictError",
    "connect_and_register",
    "desired_attributes",
    "load_tls_config",
    "main",
    "register_search_attributes",
    "validate_address",
    "validate_namespace",
    "validate_timeout",
]

# The registry's four types on the wire.
TYPE_MAP: Mapping[SearchAttributeType, IndexedValueType.ValueType] = MappingProxyType(
    {
        "Keyword": IndexedValueType.INDEXED_VALUE_TYPE_KEYWORD,
        "KeywordList": IndexedValueType.INDEXED_VALUE_TYPE_KEYWORD_LIST,
        "Text": IndexedValueType.INDEXED_VALUE_TYPE_TEXT,
        "Int": IndexedValueType.INDEXED_VALUE_TYPE_INT,
    }
)

_DEFAULT_ADDRESS = "localhost:7233"
_DEFAULT_NAMESPACE = "default"
_DEFAULT_TIMEOUT = "60"
_MAX_TIMEOUT = 3600
_POLL_SECONDS = 0.25
# What temporalio 1.31.0 raises when the frontend cannot be reached: a plain RuntimeError whose
# text starts with these words, not an OSError and not an RPCError.
_CONNECT_FAILED = "Failed client connect"

_ADDRESS = re.compile(
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?|\[[0-9A-Fa-f:.]+\]):([0-9]{1,5})"
)
_NAMESPACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,254}")


class SearchAttributeConflictError(RuntimeError):
    """The namespace holds a wanted name as another type, or as a system attribute.

    Nothing was written. ``conflicts`` maps each such name to the type the namespace holds and
    the type the registry asks for; ``system`` names those the server itself owns, which no job
    can add as custom attributes.
    """

    def __init__(
        self,
        namespace: str,
        conflicts: Mapping[str, tuple[str, str]],
        system: Sequence[str] = (),
    ) -> None:
        super().__init__(
            f"namespace {namespace} already holds "
            + "; ".join(
                f"{name} as {'a system attribute of type ' if name in system else ''}{held}"
                f", where the registry asks for {wanted}"
                for name, (held, wanted) in conflicts.items()
            )
        )
        self.conflicts = dict(conflicts)
        self.system = tuple(system)


@dataclass(frozen=True)
class RegistrationResult:
    """What one run found: the attributes it added, and those already there with the right type."""

    namespace: str
    added: tuple[str, ...]
    existing: tuple[str, ...]


def desired_attributes(
    attributes: Mapping[str, SearchAttribute] = SEARCH_ATTRIBUTES,
) -> dict[str, IndexedValueType.ValueType]:
    """The wire type of every attribute, in the registry's order."""
    if not attributes:
        raise ValueError("no search attribute to register")
    wanted: dict[str, IndexedValueType.ValueType] = {}
    for name, attribute in attributes.items():
        if attribute.name != name:
            raise ValueError(f"the registry is keyed by name: {name!r} is not {attribute.name!r}")
        try:
            wanted[name] = TYPE_MAP[attribute.type]
        except KeyError:
            raise ValueError(f"{name}: no Temporal type for {attribute.type}") from None
    return wanted


def validate_address(address: str) -> str:
    """``host:port``, or an IPv6 address in brackets and a port, from 1 to 65535."""
    if not isinstance(address, str):
        raise ValueError("address must be text")
    found = _ADDRESS.fullmatch(address)
    if found is None or not 1 <= int(found.group(1)) <= 65535:
        raise ValueError(
            "address must be host:port, an IPv6 address in brackets and a port from 1 to 65535"
        )
    return address


def validate_namespace(namespace: str) -> str:
    """A namespace name as the server accepts it: 1 to 255 characters, a letter or a digit first."""
    if not isinstance(namespace, str) or _NAMESPACE.fullmatch(namespace) is None:
        raise ValueError(
            "namespace must be 1 to 255 characters: a letter or a digit first, then letters,"
            " digits, dots, underscores or dashes"
        )
    return namespace


def validate_timeout(raw: str | int) -> int:
    """A whole number of seconds from 1 to 3600, as digits or an ``int``; nothing else."""
    if isinstance(raw, str) and raw.isascii() and raw.isdigit():
        raw = int(raw)
    if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= _MAX_TIMEOUT:
        raise ValueError(f"timeout must be a whole number of seconds from 1 to {_MAX_TIMEOUT}")
    return raw


def _read_pem(name: str, path: str | None) -> bytes | None:
    """The bytes of one PEM file. The message names the file, never what is in it."""
    if path is None or not path.strip():
        return None
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise ValueError(f"{name}: cannot read {path}: {exc.strerror}") from None
    if not data:
        raise ValueError(f"{name}: {path} is empty")
    return data


def load_tls_config(
    ca_path: str | None = None,
    cert_path: str | None = None,
    key_path: str | None = None,
    server_name: str | None = None,
) -> TLSConfig | None:
    """The client's TLS settings from PEM files, or ``None`` for a connection without TLS."""
    ca = _read_pem("ca_path", ca_path)
    cert = _read_pem("cert_path", cert_path)
    key = _read_pem("key_path", key_path)
    if (cert is None) != (key is None):
        raise ValueError("cert_path and key_path go together: give both or neither")
    domain: str | None = None
    if server_name is not None:
        if not server_name.strip() or any(
            ord(char) < 32 or ord(char) == 127 for char in server_name
        ):
            raise ValueError("server_name must be one line of text")
        domain = server_name
    if ca is None and cert is None and domain is None:
        return None
    return TLSConfig(
        server_root_ca_cert=ca, client_cert=cert, client_private_key=key, domain=domain
    )


def _clashes(
    wanted: Mapping[str, IndexedValueType.ValueType], listed: ListSearchAttributesResponse
) -> tuple[dict[str, tuple[str, str]], tuple[str, ...]]:
    """The wanted names the namespace holds as another type, and those it holds as system ones."""
    conflicts: dict[str, tuple[str, str]] = {}
    system: list[str] = []
    for name, kind in wanted.items():
        if name in listed.system_attributes:
            system.append(name)
            conflicts[name] = (
                IndexedValueType.Name(listed.system_attributes[name]),
                IndexedValueType.Name(kind),
            )
        elif name in listed.custom_attributes and listed.custom_attributes[name] != kind:
            conflicts[name] = (
                IndexedValueType.Name(listed.custom_attributes[name]),
                IndexedValueType.Name(kind),
            )
    return conflicts, tuple(system)


async def register_search_attributes(
    operator_service: Any,
    namespace: str,
    attributes: Mapping[str, SearchAttribute] = SEARCH_ATTRIBUTES,
) -> RegistrationResult:
    """Make the namespace hold every wanted attribute with its type; write only what is missing.

    ``operator_service`` is a temporalio ``OperatorService`` client. A clash of types raises
    ``SearchAttributeConflictError`` before anything is written. A wanted attribute that is still
    missing after the write raises ``RuntimeError``.
    """
    namespace = validate_namespace(namespace)
    wanted = desired_attributes(attributes)
    request = ListSearchAttributesRequest(namespace=namespace)

    listed = await operator_service.list_search_attributes(request)
    conflicts, system = _clashes(wanted, listed)
    if conflicts:
        raise SearchAttributeConflictError(namespace, conflicts, system)
    held = dict(listed.custom_attributes)
    existing = tuple(name for name in wanted if name in held)
    missing = {name: kind for name, kind in wanted.items() if name not in held}
    if not missing:
        return RegistrationResult(namespace, (), existing)

    raced = False
    try:
        await operator_service.add_search_attributes(
            AddSearchAttributesRequest(namespace=namespace, search_attributes=missing)
        )
    except RPCError as exc:
        if exc.status != RPCStatusCode.ALREADY_EXISTS:
            raise
        raced = True  # another run added some of them first: the read below decides

    listed = await operator_service.list_search_attributes(request)
    conflicts, system = _clashes(wanted, listed)
    if conflicts:
        raise SearchAttributeConflictError(namespace, conflicts, system)
    still_missing = tuple(name for name in wanted if name not in listed.custom_attributes)
    if still_missing:
        raise RuntimeError(
            f"namespace {namespace} does not hold {', '.join(still_missing)} after the write"
        )
    # After a lost race nothing here can say which ones this run added, so it claims none.
    if raced:
        return RegistrationResult(namespace, (), tuple(wanted))
    return RegistrationResult(namespace, tuple(missing), existing)


def _transient(exc: BaseException) -> bool:
    """Whether trying again can succeed: the frontend was unreachable or a call timed out."""
    if isinstance(exc, RPCError):
        return exc.status in (RPCStatusCode.UNAVAILABLE, RPCStatusCode.DEADLINE_EXCEEDED)
    if isinstance(exc, SearchAttributeConflictError):
        return False
    return isinstance(exc, OSError) or (
        isinstance(exc, RuntimeError) and str(exc).startswith(_CONNECT_FAILED)
    )


async def connect_and_register(
    address: str,
    namespace: str,
    *,
    timeout: int = 60,
    tls: TLSConfig | None = None,
    attributes: Mapping[str, SearchAttribute] = SEARCH_ATTRIBUTES,
    connect_fn: Any = Client.connect,
) -> RegistrationResult:
    """Connect to the frontend and register; wait up to ``timeout`` seconds for it to answer.

    Only an unreachable or slow frontend is waited for. A namespace that does not exist, a refused
    call and a clash of types are final and raise at once: none of them changes by waiting.
    """
    address = validate_address(address)
    namespace = validate_namespace(namespace)
    deadline = time.monotonic() + validate_timeout(timeout)
    while True:
        try:
            client = await connect_fn(address, namespace=namespace, tls=tls)
            return await register_search_attributes(client.operator_service, namespace, attributes)
        except Exception as exc:
            if not _transient(exc):
                raise
            left = deadline - time.monotonic()
            if left <= 0:
                raise
            await asyncio.sleep(min(_POLL_SECONDS, left))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="register_search_attributes",
        description="Register the search attributes of the run read model on a namespace.",
    )
    parser.add_argument(
        "--address",
        help="host:port of the Temporal frontend (TEMPORAL_ADDRESS, else TEMPORAL_HOST)",
    )
    parser.add_argument("--namespace", help="the namespace (TEMPORAL_NAMESPACE)")
    parser.add_argument(
        "--timeout",
        type=int,
        help=f"seconds to wait for the frontend, 1 to {_MAX_TIMEOUT} (TEMPORAL_SETUP_TIMEOUT)",
    )
    parser.add_argument("--tls-ca", help="PEM file of the CA that signed the server certificate")
    parser.add_argument("--tls-cert", help="PEM file of this client's certificate")
    parser.add_argument("--tls-key", help="PEM file of this client's private key")
    parser.add_argument("--tls-server-name", help="the server name to verify, if not the address")
    return parser


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    """The job. Returns its exit status; a failure is one line on standard error."""
    environ = os.environ if env is None else env
    args = _parser().parse_args(argv)
    try:
        address = (
            args.address
            or environ.get("TEMPORAL_ADDRESS")
            or environ.get("TEMPORAL_HOST")
            or _DEFAULT_ADDRESS
        )
        namespace = args.namespace or environ.get("TEMPORAL_NAMESPACE") or _DEFAULT_NAMESPACE
        timeout = validate_timeout(
            args.timeout
            if args.timeout is not None
            else environ.get("TEMPORAL_SETUP_TIMEOUT", _DEFAULT_TIMEOUT)
        )
        tls = load_tls_config(
            ca_path=args.tls_ca or environ.get("TEMPORAL_TLS_CA"),
            cert_path=args.tls_cert or environ.get("TEMPORAL_TLS_CERT"),
            key_path=args.tls_key or environ.get("TEMPORAL_TLS_KEY"),
            server_name=args.tls_server_name or environ.get("TEMPORAL_TLS_SERVER_NAME"),
        )
        result = asyncio.run(connect_and_register(address, namespace, timeout=timeout, tls=tls))
    except Exception as exc:
        print(f"register_search_attributes: {exc}", file=sys.stderr)
        return 1
    print(f"namespace={result.namespace} added={len(result.added)} existing={len(result.existing)}")
    return 0


if __name__ == "__main__":
    # temporalio 1.31.0's Rust bridge (tokio-rt-worker) deadlocks intermittently during
    # Py_FinalizeEx on Python 3.14 (measured 22/120: main thread waits in futex_do_wait dropping
    # RuntimeRef while tokio-rt-worker pauses in take_gil). Flush stdio and exit directly so the
    # one-shot CLI never hangs; in-process callers of main() are unaffected.
    try:
        code = main()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
