"""Claim-check artifact store (E-38, first FR-702 consumer).

One seam, two backends. LocalFileStore writes beside the E-32 export root and is the
backend of the `dev` profile. S3Store (s3.py, 027 T108) speaks the S3 API to whichever
S3-compatible server the install names; no server is named here. artifact_store()
returns the one the process is configured for.

A reader never turns a URI into a path itself: it calls `get` on the store. Each store
acts only on refs it owns, a file: URI for the local one and s3://<its bucket>/<key> for
the S3 one, and refuses every other with ForeignRefError, so nothing crosses from one
backend to the other by accident.

Layout: <run_id>/<subdir>/<name>; sessions and their digests share a subdir so a human
can `ls` one run's transcripts.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse, urlsplit
from urllib.request import url2pathname

from .. import runs_paths
from ..core.models import (
    ArtifactRef,
)

_SUBDIRS = {
    "harness_session": "sessions",
    "harness_session_digest": "sessions",
    "harness_snapshot": "sessions",  # 027 T210: a checkpoint's session snapshot
    "board_artifact": "artifacts",
    "board_evidence": "evidence",
    # 021 FR-402: content-addressed recall snapshots, one hash-named file
    # per stage-level recall under <root>/<run_id>/recall/.
    "recall_snapshot": "recall",
    # FR-702: per-task code-change patches from the code stage, under
    # <root>/<run_id>/diffs/.
    "diff": "diffs",
}

# The two values SDLC_ARTIFACT_BACKEND may hold (027 T108).
LOCAL = "local"
S3 = "s3"
BACKEND_ENV = "SDLC_ARTIFACT_BACKEND"


def safe_name(name: str) -> str:
    """Filesystem-safe artifact name — the ONE canonical slug (FR-702 final
    review, Minor 1). Both producers (artifacts/capture, vcs/git) import it,
    so stored paths can never drift between them."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


def relative_path(kind: str, run_id: str, name: str) -> str:
    """Where an object sits in a store, as one string: <run_id>/<subdir>/<name>.

    It is the key of an S3 object and, under the root, the path of a local one. The
    three parts are joined as they are given: nothing is validated or cleaned here."""
    return f"{run_id}/{_SUBDIRS.get(kind, kind)}/{name}"


class ForeignRefError(ValueError):
    """A ref this store does not own, so it neither reads nor deletes it."""


class StoreConfigError(ValueError):
    """The store's settings are wrong. The message names the variable, never a key."""


class ArtifactStore(Protocol):
    def put(self, kind: str, run_id: str, name: str, data: bytes) -> ArtifactRef: ...
    def ref_for(self, kind: str, run_id: str, name: str) -> ArtifactRef: ...
    def get(self, ref: ArtifactRef) -> bytes: ...
    def delete(self, ref: ArtifactRef) -> None: ...


def ref_to_path(ref: ArtifactRef) -> Path:
    """file:// URI -> local Path (Windows-safe: file:///D:/x -> D:\\x)."""
    return Path(url2pathname(urlparse(ref.uri).path))


def _file_ref(ref: ArtifactRef) -> ArtifactRef:
    """The ref, when its URI is a file: one: the only kind a local store owns."""
    try:
        scheme = urlsplit(ref.uri).scheme
    except ValueError:
        scheme = "<unparsable>"
    if scheme != "file":
        raise ForeignRefError(
            f"a local store owns only file: URIs; this ref's scheme is {scheme!r}"
        )
    return ref


class LocalFileStore:
    def __init__(self, root: str | os.PathLike | None = None):
        self.root = Path(root or os.environ.get("SDLC_ARTIFACT_ROOT") or runs_paths.export_root())

    def put(self, kind: str, run_id: str, name: str, data: bytes) -> ArtifactRef:
        path = self.root / run_id / _SUBDIRS.get(kind, kind) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return ArtifactRef(
            kind=kind, uri=path.resolve().as_uri(), sha256=hashlib.sha256(data).hexdigest()
        )

    def ref_for(self, kind: str, run_id: str, name: str) -> ArtifactRef:
        """The ref a ``put`` under these names answers, for a reader that was handed none."""
        path = self.root / run_id / _SUBDIRS.get(kind, kind) / name
        return ArtifactRef(kind=kind, uri=path.resolve().as_uri())

    def get(self, ref: ArtifactRef) -> bytes:
        """The stored bytes; FileNotFoundError when the file is gone."""
        return ref_to_path(_file_ref(ref)).read_bytes()

    def delete(self, ref: ArtifactRef) -> None:
        """Removes the file; one that is already gone is not an error."""
        ref_to_path(_file_ref(ref)).unlink(missing_ok=True)


def artifact_store() -> ArtifactStore:
    """The store this process is configured for, read from the environment on each call.

    SDLC_ARTIFACT_BACKEND names it: unset or "local" is LocalFileStore; "s3" is the S3
    store of sdlc.artifacts.s3, built from its own variables. Any other value is a
    StoreConfigError, and so is a broken "s3" configuration; neither is ever answered
    with a local store, because prod keeps no state on a local disk (FR-PLT-015). The S3
    backend, and with it the client library, is imported only when it is asked for.
    """
    backend = os.environ.get(BACKEND_ENV)
    if backend is None or backend == LOCAL:
        return LocalFileStore()
    if backend == S3:
        from .s3 import S3Store

        return S3Store.from_env()
    raise StoreConfigError(
        f"{BACKEND_ENV}={backend!r} is not a backend this program knows: "
        f"expected {LOCAL!r} or {S3!r}"
    )
