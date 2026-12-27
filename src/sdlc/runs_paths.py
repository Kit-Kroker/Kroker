"""One resolver and storage seam for run-side state (026 FR-001; 027 T109).

On the local backend (``SDLC_ARTIFACT_BACKEND`` unset or ``"local"``), every
path-resolution rule from 026 FR-001 holds verbatim:

- an explicit ``SDLC_BENCHMARKS_ROOT`` / ``SDLC_EXPORT_ROOT`` wins;
- else ``$SDLC_RUNS_ROOT/benchmarks`` / ``$SDLC_RUNS_ROOT/pipeline``;
- else today's CWD defaults, unchanged.

On the S3 backend (``SDLC_ARTIFACT_BACKEND="s3"``), memo cache entries
(``memo_cache/``), run exports (``pipeline/``), and benchmark records/reports
(``benchmarks/``) live in the configured S3 bucket via ``S3RunsStore`` using
T108's ``SDLC_S3_*`` settings. S3 modules (``boto3``, ``botocore``,
``sdlc.artifacts.s3``) are imported lazily only when ``"s3"`` is active so
local paths and ``sdlc.graph`` stay lightweight.

A test-source guard (tests/test_runs_paths.py) fails if any other module
under ``sdlc`` reads ``SDLC_EXPORT_ROOT`` or ``SDLC_BENCHMARKS_ROOT`` from
``os.environ`` again.
"""

from __future__ import annotations

import os
import random
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, cast

BENCHMARKS_DEFAULT = "runs/benchmarks"
EXPORT_DEFAULT = "./runs/pipeline"

# Shared backend switch (same variable and values as sdlc.artifacts.store, 027 T108).
BACKEND_ENV = "SDLC_ARTIFACT_BACKEND"
LOCAL = "local"
S3 = "s3"

# Key prefixes inside SDLC_S3_BUCKET for the three run-side stores (027 T109).
MEMO_PREFIX = "memo_cache"
EXPORT_PREFIX = "pipeline"
BENCHMARKS_PREFIX = "benchmarks"
APPEND_MAX_ATTEMPTS = 16

_CAS_CONFLICT_CODES = frozenset({"PreconditionFailed", "ConditionalRequestConflict"})
_NO_SUCH_KEY = "NoSuchKey"


def _set(name: str) -> str | None:
    """A set, non-empty variable value, or None.

    An exported-but-empty variable is *unset*, not "explicit ``''``":
    ``Path("")`` is the CWD, so honoring an empty value would silently
    read (or write) whatever directory the process happens to run in.
    """
    value = os.environ.get(name)
    return value if value else None


def runs_backend() -> Literal["local", "s3"]:
    """Configured backend for run-side state, read from the environment on each call.

    Unset or ``"local"`` selects local disk; ``"s3"`` selects the object store.
    Any other value raises ``StoreConfigError`` — never silent fallback to local.
    """
    backend = os.environ.get(BACKEND_ENV)
    if backend is None or backend == LOCAL:
        return "local"
    if backend == S3:
        return "s3"
    from .artifacts.store import StoreConfigError

    raise StoreConfigError(
        f"{BACKEND_ENV}={backend!r} is not a backend this program knows: "
        f"expected {LOCAL!r} or {S3!r}"
    )


class RunsS3Client(Protocol):
    """Minimal S3 client operations used by run-side stores (conditional put, get, paged list)."""

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, **kwargs: Any) -> object: ...
    def get_object(self, *, Bucket: str, Key: str) -> Mapping[str, Any]: ...
    def list_objects_v2(self, **kwargs: Any) -> Mapping[str, Any]: ...


class S3RunsStore:
    """Object-store backend for memo cache, run exports, and benchmark records/reports."""

    def __init__(self, client: RunsS3Client, bucket: str) -> None:
        self._client = client
        self.bucket = bucket

    def __repr__(self) -> str:
        return f"S3RunsStore(bucket={self.bucket!r})"

    @classmethod
    def from_env(cls) -> S3RunsStore:
        """Build the store from T108's SDLC_S3_* variables (validated before building a client)."""
        from .artifacts import s3 as artifacts_s3

        settings = artifacts_s3._settings()
        client = artifacts_s3.client_from_env()
        return cls(cast(RunsS3Client, client), settings.bucket)

    def uri(self, key: str) -> str:
        return f"s3://{self.bucket}/{key}"

    def put_bytes(self, key: str, data: bytes) -> str:
        self._client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return self.uri(key)

    def _get_with_etag(self, key: str) -> tuple[bytes, str | None] | None:
        from botocore.exceptions import ClientError

        try:
            resp = self._client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if str(error.response.get("Error", {}).get("Code", "")) == _NO_SUCH_KEY:
                return None
            raise
        body = resp["Body"]
        try:
            data: bytes = body.read()
        finally:
            body.close()
        raw_etag = resp.get("ETag")
        etag = raw_etag if isinstance(raw_etag, str) and raw_etag.strip() else None
        return data, etag

    def get_bytes(self, key: str) -> bytes | None:
        got = self._get_with_etag(key)
        return None if got is None else got[0]

    def list_keys(self, prefix: str) -> list[str]:
        keys: list[str] = []
        token: str | None = None
        while True:
            kwargs: dict[str, Any] = {"Bucket": self.bucket, "Prefix": prefix}
            if token is not None:
                kwargs["ContinuationToken"] = token
            resp = self._client.list_objects_v2(**kwargs)
            for item in resp.get("Contents", ()):
                keys.append(str(item["Key"]))
            if not resp.get("IsTruncated"):
                break
            token = str(resp["NextContinuationToken"])
        return sorted(keys)

    def append_bytes(
        self, key: str, data: bytes, *, max_attempts: int = APPEND_MAX_ATTEMPTS
    ) -> None:
        """Append bytes to an S3 object via lock-free ETag compare-and-swap."""
        if max_attempts < 1:
            raise ValueError(f"max_attempts must be >= 1, got {max_attempts}")
        from botocore.exceptions import ClientError

        for attempt in range(max_attempts):
            got = self._get_with_etag(key)
            if got is None:
                existing, etag = b"", None
            else:
                existing, etag = got
                if etag is None:
                    raise RuntimeError(
                        f"S3 get_object returned no ETag for conditional append on {key!r}"
                    )
            payload = existing + data
            try:
                if etag is None:
                    self._client.put_object(
                        Bucket=self.bucket, Key=key, Body=payload, IfNoneMatch="*"
                    )
                else:
                    self._client.put_object(Bucket=self.bucket, Key=key, Body=payload, IfMatch=etag)
                return
            except ClientError as error:
                code = str(error.response.get("Error", {}).get("Code", ""))
                retryable = code in _CAS_CONFLICT_CODES or (
                    etag is not None and code == _NO_SUCH_KEY
                )
                if retryable and attempt + 1 < max_attempts:
                    time.sleep(min(0.05, 0.002 * (attempt + 1)) + random.uniform(0.0, 0.005))
                    continue
                raise


def s3_runs_store() -> S3RunsStore | None:
    """Return S3RunsStore when SDLC_ARTIFACT_BACKEND='s3', None when local, or raise."""
    if runs_backend() == LOCAL:
        return None
    return S3RunsStore.from_env()


@dataclass(frozen=True)
class RootsReport:
    """Both roots plus how each was chosen, for the scorer's roots line."""

    records: str
    export: str
    records_how: str  # explicit | runs_root | default | s3
    export_how: str  # explicit | runs_root | default | s3


def explicit_export_root() -> str | None:
    """The explicit ``SDLC_EXPORT_ROOT``, or None.

    Callers that treat an explicit export root specially (graph/store.py's
    ``graphs``-sibling rule) must not start firing merely because a fleet
    runs root is exported, so ``SDLC_RUNS_ROOT`` never shows up here.
    """
    return _set("SDLC_EXPORT_ROOT")


def benchmarks_root() -> str:
    """Where the recorder writes its ``records.jsonl`` trees."""
    explicit = _set("SDLC_BENCHMARKS_ROOT")
    if explicit is not None:
        return explicit
    runs = _set("SDLC_RUNS_ROOT")
    if runs is not None:
        return f"{runs}/benchmarks"
    return BENCHMARKS_DEFAULT


def export_root() -> str:
    """Where run exports (``summary.json`` et al.) live."""
    explicit = _set("SDLC_EXPORT_ROOT")
    if explicit is not None:
        return explicit
    runs = _set("SDLC_RUNS_ROOT")
    if runs is not None:
        return f"{runs}/pipeline"
    return EXPORT_DEFAULT


def roots_report() -> RootsReport:
    """Both roots and the precedence branch each one took."""
    if runs_backend() == S3:
        from .artifacts import s3 as artifacts_s3

        bucket = artifacts_s3._settings().bucket
        return RootsReport(
            records=f"s3://{bucket}/{BENCHMARKS_PREFIX}",
            export=f"s3://{bucket}/{EXPORT_PREFIX}",
            records_how=S3,
            export_how=S3,
        )
    return RootsReport(
        records=benchmarks_root(),
        export=export_root(),
        records_how="explicit"
        if _set("SDLC_BENCHMARKS_ROOT")
        else ("runs_root" if _set("SDLC_RUNS_ROOT") else "default"),
        export_how="explicit"
        if _set("SDLC_EXPORT_ROOT")
        else ("runs_root" if _set("SDLC_RUNS_ROOT") else "default"),
    )
