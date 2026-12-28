"""The data plane's side of channel B: see :mod:`sdlc.ingest.client` (027 T214)."""

from __future__ import annotations

from .client import (
    IngestClient,
    IngestConfigError,
    IngestError,
    IngestNotFound,
    IngestProtocolError,
    IngestRefused,
    IngestUnavailable,
)

__all__ = [
    "IngestClient",
    "IngestConfigError",
    "IngestError",
    "IngestNotFound",
    "IngestProtocolError",
    "IngestRefused",
    "IngestUnavailable",
]
