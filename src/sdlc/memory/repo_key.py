"""The repository key (030 data-model section 2).

A short hash of the cleaned repository address, so that no address or
credential becomes a memory tag. Pure: no I/O, no clock.

Cleaning removes the user and password, lower-cases the host, and strips
a trailing ``/`` and ``.git``. A local path (no scheme) is only stripped
of a trailing ``/`` and ``.git`` -- its case is kept. An empty or missing
address gives no key (``None``), and the caller stores nothing (G1/R3).
An SSH and an HTTPS address of one repository give two keys, so answers
are missed but never mixed.
"""

from __future__ import annotations

import hashlib
from urllib.parse import urlsplit

_KEY_LENGTH = 12


def _clean(repo_url: str) -> str:
    if "://" in repo_url:
        parts = urlsplit(repo_url)
        # hostname is already case-folded; lower() is belt and braces.
        # The port and the credentials are dropped with the netloc.
        cleaned = f"{parts.scheme}://{(parts.hostname or '').lower()}{parts.path}"
    else:
        cleaned = repo_url  # a local path keeps its case
    cleaned = cleaned.rstrip("/")
    return cleaned[:-4] if cleaned.endswith(".git") else cleaned


def repo_key(repo_url: str | None) -> str | None:
    """The first 12 hex characters of the SHA-256 of the cleaned address."""
    if not repo_url:
        return None
    cleaned = _clean(repo_url)
    if not cleaned:
        return None
    return hashlib.sha256(cleaned.encode()).hexdigest()[:_KEY_LENGTH]


__all__ = ["repo_key"]
