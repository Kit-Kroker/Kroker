"""The OpenAPI document this service emits, per plane (027 T404). Django must be set up."""

from __future__ import annotations

from typing import Any

from dmr.openapi import build_schema

from .urls import data_router

_ROUTERS = {"data-plane": data_router}


def emit(plane: str) -> dict[str, Any]:
    try:
        router = _ROUTERS[plane]
    except KeyError:
        raise ValueError(f"this service serves {', '.join(_ROUTERS)}, not {plane!r}") from None
    return dict(build_schema(router).convert())
