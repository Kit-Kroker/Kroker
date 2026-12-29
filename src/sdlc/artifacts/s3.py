"""The S3 backend of the artifact store (027 T108), behind ``ArtifactStore``.

It speaks the S3 API and nothing else, so any S3-compatible server can stand behind
it. Which one an install runs is the install's decision; none is named here. This is
the one module of the package that touches the client library, and it asks for a
client only when the ``s3`` backend is asked for.

The settings are five variables: SDLC_S3_ENDPOINT, SDLC_S3_ACCESS_KEY, SDLC_S3_SECRET_KEY,
SDLC_S3_BUCKET and the optional SDLC_S3_REGION. A required one that is missing or blank is a
StoreConfigError, so the store is never answered for a broken configuration; and no message
shows an endpoint or a key.

A store owns one bucket and acts only on ``s3://<that bucket>/<key>`` URIs, read as written.
Any other ref is a ForeignRefError: nothing of another bucket, another backend or another
form is read or deleted through it.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import quote, unquote, urlsplit

from botocore.config import Config
from botocore.exceptions import ClientError

from ..core.models import ArtifactRef
from .store import ForeignRefError, StoreConfigError, relative_path

ENDPOINT_ENV = "SDLC_S3_ENDPOINT"
ACCESS_KEY_ENV = "SDLC_S3_ACCESS_KEY"
SECRET_KEY_ENV = "SDLC_S3_SECRET_KEY"
BUCKET_ENV = "SDLC_S3_BUCKET"
REGION_ENV = "SDLC_S3_REGION"
DEFAULT_REGION = "us-east-1"

# A bounded client: a store call that cannot finish must not hold an activity for
# minutes. Three attempts in all, the first call and at most two retries.
CONNECT_TIMEOUT_S = 10
READ_TIMEOUT_S = 60
TOTAL_MAX_ATTEMPTS = 3

_NO_SUCH_KEY = "NoSuchKey"
_SCHEME = "s3://"


class S3Client(Protocol):
    """The three calls a store makes, as an S3 client answers them."""

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> object: ...
    def get_object(self, *, Bucket: str, Key: str) -> Mapping[str, Any]: ...
    def delete_object(self, *, Bucket: str, Key: str) -> object: ...


@dataclass(frozen=True)
class _Settings:
    endpoint: str
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    bucket: str
    region: str


def _required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value.strip():
        raise StoreConfigError(
            f"{name} is required for the s3 artifact store and is missing or blank"
        )
    return value


def _endpoint(raw: str) -> str:
    """The endpoint as it was given, once it is usable. No message shows its value."""
    if not raw.startswith(("http://", "https://")):
        raise StoreConfigError(f"{ENDPOINT_ENV} must start with http:// or https://")
    if any(ch.isspace() or ord(ch) < 0x20 or ch == "\x7f" for ch in raw):
        raise StoreConfigError(f"{ENDPOINT_ENV} is not a usable endpoint: it holds whitespace")
    try:
        parts = urlsplit(raw)
        _ = parts.port  # one that is not a number is refused here, not by the library
        host = parts.hostname
    except ValueError:
        raise StoreConfigError(f"{ENDPOINT_ENV} is not a usable endpoint") from None
    if parts.username is not None or parts.password is not None:
        raise StoreConfigError(
            f"{ENDPOINT_ENV} must not hold credentials: "
            f"pass them in {ACCESS_KEY_ENV} and {SECRET_KEY_ENV}"
        )
    # Searched in the string: to a parser a bare trailing "?" is an empty query.
    if "?" in raw or "#" in raw:
        raise StoreConfigError(
            f"{ENDPOINT_ENV} must be a bare origin with an optional path: no query and no fragment"
        )
    if not host:
        raise StoreConfigError(f"{ENDPOINT_ENV} is not a usable endpoint: it names no host")
    return raw


def _settings() -> _Settings:
    endpoint = _endpoint(_required(ENDPOINT_ENV))
    access_key = _required(ACCESS_KEY_ENV)
    secret_key = _required(SECRET_KEY_ENV)
    bucket = _required(BUCKET_ENV)
    if "/" in bucket:
        raise StoreConfigError(f'{BUCKET_ENV} must be one bucket name: it must not hold "/"')
    region = os.environ.get(REGION_ENV, "").strip() or DEFAULT_REGION
    return _Settings(endpoint, access_key, secret_key, bucket, region)


def client_from_env() -> S3Client:
    """A client for the configured server, with every value given explicitly.

    The endpoint, the credentials, the region, the timeouts, the attempts, the
    signature and the addressing all come from the variables above, and they decide
    even where AWS_* variables are set. Two things remain the library's own, and both
    are loud: a profile named by AWS_PROFILE or AWS_DEFAULT_PROFILE that does not
    exist, and an invalid AWS_REQUEST_CHECKSUM_CALCULATION or
    AWS_RESPONSE_CHECKSUM_VALIDATION, make this raise the library's error. TLS
    verification is the library's default trust store.
    """
    settings = _settings()
    import boto3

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
        # The library's own ValueError repeats the endpoint it was given, and an
        # endpoint may hold anything: name the variable, not the value.
        raise StoreConfigError(f"{ENDPOINT_ENV} is not a usable endpoint") from None


def _code(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))


def _foreign_reason(bucket: str, uri: str) -> str:
    """Why a URI is not one of this store's; empty when it is one.

    The URI is read as written. A parser would strip whitespace, drop a fragment and
    fold the case of a scheme, and so name another object than the one written.
    """
    if any(ch.isspace() or ord(ch) < 0x20 or ch == "\x7f" for ch in uri):
        return "holds whitespace or a control character"
    if not uri.startswith(_SCHEME):
        try:
            scheme = urlsplit(uri).scheme
        except ValueError:
            return "cannot be parsed"
        return f"is not an {_SCHEME} URI" if scheme == "s3" else f"has scheme {scheme!r}"
    try:
        parts = urlsplit(uri)
    except ValueError:
        return "cannot be parsed"
    if parts.netloc != bucket:
        return "names another bucket, or none"
    # The store percent-encodes both, so a raw one is not its writing. The string is
    # searched, not the parsed parts: to a parser a bare trailing "?" is an empty query.
    if "?" in uri or "#" in uri:
        return "holds a query or a fragment"
    if len(parts.path) < 2:
        return "names no key"
    return ""


class S3Store:
    """The artifact store on one bucket of an S3-compatible server."""

    def __init__(self, client: S3Client, bucket: str) -> None:
        self._client = client
        self.bucket = bucket

    @classmethod
    def from_env(cls) -> S3Store:
        """The store the environment configures. Its settings are checked first."""
        settings = _settings()
        return cls(client_from_env(), settings.bucket)

    def put(self, kind: str, run_id: str, name: str, data: bytes) -> ArtifactRef:
        key = relative_path(kind, run_id, name)
        self._client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return ArtifactRef(
            kind=kind,
            uri=f"{_SCHEME}{self.bucket}{quote('/' + key, safe='/')}",
            sha256=hashlib.sha256(data).hexdigest(),
        )

    def ref_for(self, kind: str, run_id: str, name: str) -> ArtifactRef:
        """The ref a ``put`` under these names answers, for a reader that was handed none."""
        key = relative_path(kind, run_id, name)
        return ArtifactRef(kind=kind, uri=f"{_SCHEME}{self.bucket}{quote('/' + key, safe='/')}")

    def get(self, ref: ArtifactRef) -> bytes:
        """The stored bytes; FileNotFoundError when the object is gone."""
        key = self._key(ref)
        try:
            body = self._client.get_object(Bucket=self.bucket, Key=key)["Body"]
        except ClientError as error:
            if _code(error) == _NO_SUCH_KEY:
                raise FileNotFoundError(f"no object at {key!r} in this store's bucket") from error
            raise
        try:
            return body.read()
        finally:
            body.close()

    def delete(self, ref: ArtifactRef) -> None:
        """Removes the object; one that is already gone is not an error."""
        key = self._key(ref)
        try:
            self._client.delete_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if _code(error) != _NO_SUCH_KEY:
                raise

    def _key(self, ref: ArtifactRef) -> str:
        """The key of a ref this store owns; any other ref is foreign."""
        reason = _foreign_reason(self.bucket, ref.uri)
        if reason:
            raise ForeignRefError(
                f"an s3 store owns only {_SCHEME}<its bucket>/<key> URIs of its own bucket "
                f"{self.bucket!r}; this ref {reason}"
            )
        return unquote(urlsplit(ref.uri).path[1:])
