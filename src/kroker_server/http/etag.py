"""Entity tags and ``If-Match``."""

from __future__ import annotations

import hashlib

from django.http import HttpRequest

from .problems import ApiProblem


def etag(value: str | bytes) -> str:
    """The strong entity tag of `value`."""
    content = value.encode("utf-8", "surrogatepass") if isinstance(value, str) else value
    return f'"{hashlib.sha256(content).hexdigest()}"'


def require_if_match(request: HttpRequest, current: str) -> None:
    """412 ``stale_if_match`` unless ``If-Match`` is exactly the `current` tag."""
    if request.headers.get("If-Match") != current:
        raise ApiProblem(412, "stale_if_match", "If-Match does not name the current entity tag.")
