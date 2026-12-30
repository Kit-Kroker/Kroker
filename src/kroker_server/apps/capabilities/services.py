"""What this install can do, and how its two planes are (027 T414; FR-ID-040, FR-ID-061).

No licence can be stored yet (the file's format and the key that signs it are not specified), so
every install is Community and nothing here reads the ``licence`` table.
"""

from __future__ import annotations

from datetime import timedelta
from importlib.metadata import version
from typing import Any

from django.conf import settings
from django.utils import timezone

from ...db.scoping import Scope
from ...http.guard import Principal, authorize
from ..ingest.models import DataPlaneHeartbeat

STALE_AFTER = timedelta(seconds=90)
_STATES = ("healthy", "degraded", "unreachable")


def capabilities(principal: Principal) -> dict[str, Any]:
    authorize(principal, "capabilities_getCapabilities")
    return {
        "edition": "community",
        "features": {},
        "limits": {"seats": None, "projects": None},
        "licence": None,
    }


def _data_plane() -> dict[str, Any]:
    """The card of the newest heartbeat; a heartbeat too old says the plane is not heard from."""
    rows = DataPlaneHeartbeat.objects.scoped(Scope(settings.COMPANY_ID, frozenset()))
    newest = rows.order_by("-at").first()
    if newest is None:
        return {"status": "unreachable", "version": "unknown", "last_heartbeat_at": None}
    said = newest.health.get("status") if isinstance(newest.health, dict) else None
    status = said if said in _STATES else "degraded"
    if timezone.now() - newest.at > STALE_AFTER:
        status = "unreachable"
    return {"status": status, "version": newest.version, "last_heartbeat_at": newest.at}


def plane_health(principal: Principal) -> dict[str, Any]:
    authorize(principal, "capabilities_getPlaneHealth")
    return {
        # this plane answers for itself: it is answering
        "control_plane": {"status": "healthy", "version": version("kroker")},
        "data_plane": _data_plane(),
    }
