"""VCS-side artifact models (FR-702, ADR-3).

Framework-free by design: only pydantic and `core` imports, so the agent
loader can import these at boot without dragging activity definitions
(temporalio) or workflows in with them.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from ..core.models import ArtifactRef

__all__ = [
    "CheckoutSource",
    "CodeArtifact",
    "as_code_artifact",
    "is_network_url",
    "p7_repo_path",
]

# where every sandbox host keeps its clone of a repository a start named: the compose volume
P7_REPOS_ROOT = "/srv/repos/p7"
# user@host:path, git's short ssh form
_SCP = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9.-]*:(?!:)\S+")


def p7_repo_path(url: str) -> str:
    """A repository's clone on any host, from its url alone (027 CR-P3-05 §3a). Pure."""
    return f"{P7_REPOS_ROOT}/{hashlib.sha256(url.encode('utf-8')).hexdigest()[:16]}"


def is_network_url(url: str) -> bool:
    """Whether a run may clone `url`: a network address with no secret in it. A path or a
    ``file:`` url would let one project read what another left on the host, and a helper
    (``ext::``) runs a command."""
    if url.startswith("-") or "::" in url or any(c <= " " or c == "\x7f" for c in url):
        return False
    if "://" not in url:
        return _SCP.fullmatch(url) is not None
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return False
    if parts.scheme not in ("https", "http", "ssh", "git") or not host or host.startswith("-"):
        return False
    if parts.password is not None or parts.path in ("", "/") or (parts.username or "")[:1] == "-":
        return False
    return parts.scheme in ("ssh", "git") or "@" not in parts.netloc


class CodeArtifact(BaseModel):
    """ADR-3: one materialized code change, claim-checked (FR-702)."""

    files: list[str] = Field(default_factory=list)
    renames: list[list[str]] = Field(default_factory=list)
    stat: str = ""
    patch_ref: ArtifactRef | None = None


def as_code_artifact(value: CodeArtifact | dict[str, Any]) -> CodeArtifact:
    """The ONE decode shim for FR-702 diff results (final review, Minor 2).

    A workflow-side call site receives whatever the history's payload
    converter decoded: a live run answers a ``CodeArtifact``; a replayed
    pre-claim-check history (or a fake pinned to the old shape) answers a
    plain dict. The dict validates in place — metadata kept, the legacy
    inline ``patch`` key dropped by extra-ignore, ``patch_ref=None`` — so
    no read-back is ever scheduled for it and the legacy patch text is
    never trusted back on the wire. A ``CodeArtifact`` passes through
    unchanged; anything else is a wire-shape error and raises.
    """
    if isinstance(value, CodeArtifact):
        return value
    if isinstance(value, dict):
        return CodeArtifact.model_validate(value)
    raise TypeError(f"expected CodeArtifact or dict, got {type(value).__name__}")


class CheckoutSource(BaseModel):
    """Where a host that never saw a run finds one of its branches (027 T221): the host's own
    base clone, the origin it is re-made from (no userinfo), and the branch."""

    repo_path: str
    origin_url: str
    branch: str
