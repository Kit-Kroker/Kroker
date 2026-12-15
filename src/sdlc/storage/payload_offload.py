"""Temporal payload offload (027 T110, FR-PLT-015): the codec and its two stores.

A payload above ``PAYLOAD_OFFLOAD_THRESHOLD_BYTES`` (1 MiB) never reaches a Temporal history as
its bytes: the codec stores the bytes and leaves a small reference in their place. Below the
threshold nothing changes, so a payload is byte-identical to what it was before this module
existed and every history written before it still replays. The 2 MiB guard of
``sdlc.converter`` comes first and is untouched: it refuses, before any codec runs, what the
engine could not carry anyway.

The codec sits on ``sdlc_data_converter``, so it is on every client and worker. temporalio
1.31.0 applies a ``PayloadCodec`` on every write path (``DataConverter.encode`` for each client
RPC, ``bridge.worker.encode_completion`` for every workflow completion, replay included, and the
activity and failure paths) and on every read path. Two properties were measured and shape this
module:

- Replay never compares payload bytes, so a history that holds raw payloads above the threshold
  (a run in flight when the offload first deploys) replays green.
- Replay re-runs the encode, so a replayed command may store its payload again. A key is the
  sha256 of the bytes and a store writes only what is absent: a replay against an intact store
  writes nothing, and writing one content again is the same object.

The wire format is this module's and versioned (``REF_ENCODING``, ``REF_VERSION``): compact JSON
with sorted keys, so one payload always yields the same reference bytes. Decode verifies the
hash before it answers.

The backend follows ``SDLC_ARTIFACT_BACKEND`` exactly as ``sdlc.artifacts.store`` reads it: the
directory of the dev profile, or one bucket of the configured S3 server. This module imports no
``sdlc`` module outside its own package, and the client library only when the ``s3`` backend is
asked for, because the control plane will import ``sdlc.converter`` and may not reach a content
module (the staged contract ``control-plane-does-not-import-content-modules``). So the S3
settings and the local root's precedence are written out here as T108 and T109 hold them, and a
test pins them equal.

Nothing here deletes a blob.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import hashlib
import json
import os
import re
import tempfile
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

import temporalio.api.common.v1
from temporalio.converter import PayloadCodec

PAYLOAD_OFFLOAD_THRESHOLD_BYTES = 1_048_576
"""A payload with more bytes than this goes to the store. A code constant: no knob."""

REF_ENCODING = b"sdlc/payload-ref+json"
"""The ``encoding`` metadata of a reference payload; the one mark that a payload is a reference."""

REF_VERSION = 1
"""The version of the reference document. A reference of another version is refused, never read."""

PAYLOAD_DIR = "payloads"
"""Where blobs sit under the local root (and the name of the object store's bucket in prod)."""

# The switch is T108's, read by name: same variable, same values, same reading.
BACKEND_ENV = "SDLC_ARTIFACT_BACKEND"
LOCAL = "local"
S3 = "s3"

# The local root's precedence is runs_paths.export_root()'s (T109), written out here: see the
# module docstring for why that module cannot be imported.
ROOT_ENV = "SDLC_ARTIFACT_ROOT"
EXPORT_ROOT_ENV = "SDLC_EXPORT_ROOT"
RUNS_ROOT_ENV = "SDLC_RUNS_ROOT"
EXPORT_DEFAULT = "./runs/pipeline"

# The S3 settings are T108's (sdlc.artifacts.s3), the bucket's excepted: one server, one pair of
# credentials, two buckets.
ENDPOINT_ENV = "SDLC_S3_ENDPOINT"
ACCESS_KEY_ENV = "SDLC_S3_ACCESS_KEY"
SECRET_KEY_ENV = "SDLC_S3_SECRET_KEY"
BUCKET_ENV = "SDLC_S3_PAYLOAD_BUCKET"
REGION_ENV = "SDLC_S3_REGION"
DEFAULT_REGION = "us-east-1"
ARTIFACT_BUCKET_ENV = "SDLC_S3_BUCKET"

# A bounded client: a store call that cannot finish must not hold a workflow task for minutes.
CONNECT_TIMEOUT_S = 10
READ_TIMEOUT_S = 60
TOTAL_MAX_ATTEMPTS = 3

_KEY = re.compile(r"[0-9a-f]{64}")
_NO_SUCH_KEY = "NoSuchKey"
# A head that finds nothing answers with no body, so the code is the bare status or the key's.
_NOT_FOUND = frozenset({"404", _NO_SUCH_KEY})


class PayloadOffloadConfigError(ValueError):
    """The offload's settings are wrong. The message names the variable, never its value."""


class PayloadRefError(ValueError):
    """A reference payload cannot be honoured: malformed, another store's, missing or corrupt."""


def backend(environ: Mapping[str, str] | None = None) -> str:
    """The backend the environment names: ``local`` or ``s3``. Anything else, blank included,
    is a ``PayloadOffloadConfigError``. It is how ``sdlc.artifacts.store.artifact_store`` reads
    the same variable, so the two stores never disagree about where a process keeps its bytes.
    ``environ`` None means ``os.environ``."""
    env = os.environ if environ is None else environ
    value = env.get(BACKEND_ENV)
    if value is None or value == LOCAL:
        return LOCAL
    if value == S3:
        return S3
    raise PayloadOffloadConfigError(
        f"{BACKEND_ENV}={value!r} is not a backend this program knows: expected {LOCAL!r} or {S3!r}"
    )


def local_root(environ: Mapping[str, str] | None = None) -> str:
    """The directory the local store keeps its ``payloads/`` in.

    ``SDLC_ARTIFACT_ROOT`` first, as T108's local store reads it; else the export root of
    ``runs_paths``: ``SDLC_EXPORT_ROOT``, then ``<SDLC_RUNS_ROOT>/pipeline``, then the default.
    An empty variable is unset, as it is there: ``Path("")`` is the working directory.
    """
    env = os.environ if environ is None else environ
    root = env.get(ROOT_ENV)
    if root:
        return root
    explicit = env.get(EXPORT_ROOT_ENV)
    if explicit:
        return explicit
    runs = env.get(RUNS_ROOT_ENV)
    if runs:
        return f"{runs}/pipeline"
    return EXPORT_DEFAULT


def key_of(data: bytes) -> str:
    """The key of some bytes: their sha256, as 64 lower-case hex characters."""
    return hashlib.sha256(data).hexdigest()


# --- settings --------------------------------------------------------------------


@dataclass(frozen=True)
class _Settings:
    """A configuration, whole. Two equal settings answer one store object."""

    backend: str
    root: str = ""
    endpoint: str = ""
    access_key: str = field(default="", repr=False)
    secret_key: str = field(default="", repr=False)
    bucket: str = ""
    region: str = DEFAULT_REGION


def _required(environ: Mapping[str, str], name: str) -> str:
    value = environ.get(name, "")
    if not value.strip():
        raise PayloadOffloadConfigError(
            f"{name} is required for the s3 payload store and is missing or blank"
        )
    return value


def _endpoint(raw: str) -> str:
    """The endpoint as it was given, once it is usable. No message shows its value."""
    if not raw.startswith(("http://", "https://")):
        raise PayloadOffloadConfigError(f"{ENDPOINT_ENV} must start with http:// or https://")
    if any(ch.isspace() or ord(ch) < 0x20 or ch == "\x7f" for ch in raw):
        raise PayloadOffloadConfigError(
            f"{ENDPOINT_ENV} is not a usable endpoint: it holds whitespace"
        )
    try:
        parts = urlsplit(raw)
        _ = parts.port  # one that is not a number is refused here, not by the library
        host = parts.hostname
    except ValueError:
        raise PayloadOffloadConfigError(f"{ENDPOINT_ENV} is not a usable endpoint") from None
    if parts.username is not None or parts.password is not None:
        raise PayloadOffloadConfigError(
            f"{ENDPOINT_ENV} must not hold credentials: "
            f"pass them in {ACCESS_KEY_ENV} and {SECRET_KEY_ENV}"
        )
    # Searched in the string: to a parser a bare trailing "?" is an empty query.
    if "?" in raw or "#" in raw:
        raise PayloadOffloadConfigError(
            f"{ENDPOINT_ENV} must be a bare origin with an optional path: no query and no fragment"
        )
    if not host:
        raise PayloadOffloadConfigError(
            f"{ENDPOINT_ENV} is not a usable endpoint: it names no host"
        )
    return raw


def _bucket(environ: Mapping[str, str]) -> str:
    bucket = _required(environ, BUCKET_ENV)
    if "/" in bucket:
        raise PayloadOffloadConfigError(
            f'{BUCKET_ENV} must be one bucket name: it must not hold "/"'
        )
    if bucket == environ.get(ARTIFACT_BUCKET_ENV):
        raise PayloadOffloadConfigError(
            f"{BUCKET_ENV} must differ from {ARTIFACT_BUCKET_ENV}: "
            "payloads and artifacts are separate buckets"
        )
    return bucket


def _settings(environ: Mapping[str, str] | None = None) -> _Settings:
    """The whole configuration, checked. Nothing connects."""
    env = os.environ if environ is None else environ
    which = backend(env)
    if which == LOCAL:
        return _Settings(LOCAL, root=local_root(env))
    return _Settings(
        S3,
        endpoint=_endpoint(_required(env, ENDPOINT_ENV)),
        access_key=_required(env, ACCESS_KEY_ENV),
        secret_key=_required(env, SECRET_KEY_ENV),
        bucket=_bucket(env),
        region=env.get(REGION_ENV, "").strip() or DEFAULT_REGION,
    )


def check_payload_offload_config(environ: Mapping[str, str] | None = None) -> None:
    """What a worker calls at boot. ``local`` checks nothing; ``s3`` requires its five
    variables and parses them. Nothing connects."""
    _settings(environ)


# --- the stores ------------------------------------------------------------------


class PayloadStore(Protocol):
    def put_if_absent(self, key: str, data: bytes) -> str:
        """Stores the bytes under the key unless they are there, and answers the object's URI."""
        ...

    def get(self, uri: str, key: str) -> bytes:
        """The bytes of a reference this store owns; any other is a ``PayloadRefError``."""
        ...


def _code(error: BaseException) -> str:
    response = getattr(error, "response", None)
    return str(response.get("Error", {}).get("Code", "")) if isinstance(response, Mapping) else ""


class LocalPayloadStore:
    """Blobs as files under ``<root>/payloads/<key>``: the backend of the dev profile."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        return self.root / PAYLOAD_DIR / key

    def put_if_absent(self, key: str, data: bytes) -> str:
        path = self._path(key)
        if path.is_file():
            return path.as_uri()
        path.parent.mkdir(parents=True, exist_ok=True)
        # Written beside the target and renamed over it: a reader never sees half a blob.
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{key}.", suffix=".part")
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
        return path.as_uri()

    def get(self, uri: str, key: str) -> bytes:
        _own_file_uri(uri, key)
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            raise PayloadRefError(
                f"no payload blob {key} in this store's {PAYLOAD_DIR}/ directory"
            ) from None


def _own_file_uri(uri: str, key: str) -> None:
    """The URI is a local store's reference to this key, or nothing is read."""
    try:
        parts = urlsplit(uri)
    except ValueError:
        parts = None
    if (
        parts is None
        or parts.scheme != "file"
        or parts.netloc
        or not parts.path.endswith(f"/{PAYLOAD_DIR}/{key}")
    ):
        raise PayloadRefError(
            f"a local payload store reads only file: URIs that end in /{PAYLOAD_DIR}/<key>; "
            "this reference is not one"
        )


class S3Client(Protocol):
    """The three calls a store makes, as an S3 client answers them."""

    def head_object(self, *, Bucket: str, Key: str) -> object: ...
    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> object: ...
    def get_object(self, *, Bucket: str, Key: str) -> Mapping[str, Any]: ...


class S3PayloadStore:
    """Blobs as objects of one bucket of an S3-compatible server, each named by its key."""

    def __init__(self, client: S3Client, bucket: str) -> None:
        self._client = client
        self.bucket = bucket

    def put_if_absent(self, key: str, data: bytes) -> str:
        if not self._exists(key):
            self._client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return f"s3://{self.bucket}/{key}"

    def get(self, uri: str, key: str) -> bytes:
        if uri != f"s3://{self.bucket}/{key}":
            raise PayloadRefError(
                "an s3 payload store reads only s3://<its bucket>/<key> URIs of its own bucket; "
                "this reference is not one"
            )
        from botocore.exceptions import ClientError  # loaded already: a client exists

        try:
            body = self._client.get_object(Bucket=self.bucket, Key=key)["Body"]
        except ClientError as error:
            if _code(error) != _NO_SUCH_KEY:
                raise
            raise PayloadRefError(f"no payload blob {key} in this store's bucket") from None
        try:
            return body.read()
        finally:
            body.close()

    def _exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError  # loaded already: a client exists

        try:
            self._client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if _code(error) in _NOT_FOUND:
                return False
            raise
        return True


def client_from_env() -> S3Client:
    """A client for the configured server, with every value given explicitly.

    The same bounded client ``sdlc.artifacts.s3.client_from_env`` builds: the endpoint, the
    credentials, the region, the timeouts, the attempts, the signature and the addressing come
    from the variables above, and they decide even where AWS_* variables are set.
    """
    settings = _settings()
    import boto3
    from botocore.config import Config

    try:
        return boto3.client(
            "s3",
            endpoint_url=settings.endpoint,
            aws_access_key_id=settings.access_key,
            aws_secret_access_key=settings.secret_key,
            region_name=settings.region,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=CONNECT_TIMEOUT_S,
                read_timeout=READ_TIMEOUT_S,
                retries={"total_max_attempts": TOTAL_MAX_ATTEMPTS, "mode": "standard"},
            ),
        )
    except ValueError:
        # The library's own ValueError repeats the endpoint it was given: name the variable.
        raise PayloadOffloadConfigError(f"{ENDPOINT_ENV} is not a usable endpoint") from None


_stores: dict[_Settings, PayloadStore] = {}
_stores_lock = threading.Lock()


def payload_store() -> PayloadStore:
    """The store this process is configured for.

    The environment is read on each call and a wrong configuration is a
    ``PayloadOffloadConfigError``, never a local store. One store object serves a configuration
    for the life of the process; nothing is built at import.
    """
    settings = _settings()
    with _stores_lock:
        store = _stores.get(settings)
        if store is None:
            store = (
                LocalPayloadStore(settings.root)
                if settings.backend == LOCAL
                else S3PayloadStore(client_from_env(), settings.bucket)
            )
            _stores[settings] = store
    return store


def forget_stores() -> None:
    """Empties the process's store cache: for tests, and for a process whose environment changed."""
    with _stores_lock:
        _stores.clear()


# --- the codec -------------------------------------------------------------------


def _reference(
    uri: str, key: str, payload: temporalio.api.common.v1.Payload
) -> temporalio.api.common.v1.Payload:
    """The reference payload in place of ``payload``.

    The same payload always gives the same reference bytes.
    """
    document = {
        "v": REF_VERSION,
        "uri": uri,
        "sha256": key,
        "size": len(payload.data),
        "metadata": {
            name: base64.b64encode(value).decode("ascii")
            for name, value in payload.metadata.items()
        },
    }
    return temporalio.api.common.v1.Payload(
        data=json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8"),
        metadata={"encoding": REF_ENCODING},
    )


def _parse(payload: temporalio.api.common.v1.Payload) -> tuple[str, str, dict[str, bytes]]:
    """A reference's uri, key and the original metadata. A malformed one is a ``PayloadRefError``
    and nothing is read. No message quotes the document."""
    try:
        document = json.loads(payload.data)
    except ValueError:
        raise PayloadRefError("a payload reference does not hold JSON") from None
    if not isinstance(document, dict):
        raise PayloadRefError("a payload reference does not hold a JSON object")
    version = document.get("v")
    if type(version) is not int or version != REF_VERSION:
        raise PayloadRefError(
            f"a payload reference of a version this program does not read: it reads v{REF_VERSION}"
        )
    uri = document.get("uri")
    if not isinstance(uri, str) or not uri:
        raise PayloadRefError("a payload reference names no uri")
    key = document.get("sha256")
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise PayloadRefError("a payload reference names no sha256 key")
    size = document.get("size")
    if type(size) is not int or size < 0:
        raise PayloadRefError("a payload reference names no size")
    metadata = document.get("metadata")
    if not isinstance(metadata, dict):
        raise PayloadRefError("a payload reference carries no metadata map")
    try:
        decoded = {
            str(name): base64.b64decode(value, validate=True) for name, value in metadata.items()
        }
    except (TypeError, ValueError, binascii.Error):
        raise PayloadRefError("a payload reference carries metadata that is not base64") from None
    return uri, key, decoded


class PayloadOffloadCodec(PayloadCodec):
    """Above the threshold a payload becomes a reference to its bytes in the store; decode brings
    the bytes back and checks them against the reference. What is not ours passes untouched.

    The store calls run on a worker thread: none of them blocks the event loop.

    A store that fails makes the encode or the decode fail with the store's own error, and
    Temporal retries from there: an activity by its policy, a workflow task by the server. A
    reference that cannot be honoured is a ``PayloadRefError`` instead; it names no content.
    """

    def __init__(
        self,
        threshold: int = PAYLOAD_OFFLOAD_THRESHOLD_BYTES,
        store: PayloadStore | Callable[[], PayloadStore] = payload_store,
    ) -> None:
        """``store`` is a store, or a callable that answers one on each call. The default reads
        the environment every time, so a process answers its configuration as it changes."""
        self.threshold = threshold
        self._store = store

    def _resolve(self) -> PayloadStore:
        if callable(self._store):
            return self._store()
        return self._store

    async def encode(
        self, payloads: Sequence[temporalio.api.common.v1.Payload]
    ) -> list[temporalio.api.common.v1.Payload]:
        encoded: list[temporalio.api.common.v1.Payload] = []
        for payload in payloads:
            if (
                len(payload.data) > self.threshold
                and payload.metadata.get("encoding") != REF_ENCODING
            ):
                key = key_of(payload.data)
                store = self._resolve()
                uri = await asyncio.to_thread(store.put_if_absent, key, payload.data)
                encoded.append(_reference(uri, key, payload))
            else:
                encoded.append(payload)
        return encoded

    async def decode(
        self, payloads: Sequence[temporalio.api.common.v1.Payload]
    ) -> list[temporalio.api.common.v1.Payload]:
        decoded: list[temporalio.api.common.v1.Payload] = []
        for payload in payloads:
            if payload.metadata.get("encoding") != REF_ENCODING:
                decoded.append(payload)
                continue
            uri, key, metadata = _parse(payload)
            store = self._resolve()
            blob = await asyncio.to_thread(store.get, uri, key)
            digest = key_of(blob)
            if digest != key:
                raise PayloadRefError(
                    f"payload blob {key} does not hold the bytes its reference names: "
                    f"their sha256 is {digest}"
                )
            decoded.append(temporalio.api.common.v1.Payload(data=blob, metadata=metadata))
        return decoded


def payload_codec() -> PayloadOffloadCodec:
    """The one codec ``sdlc_data_converter`` carries."""
    return PayloadOffloadCodec()
