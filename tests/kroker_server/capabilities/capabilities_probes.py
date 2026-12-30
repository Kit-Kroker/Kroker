"""027 T414: the child-interpreter probe behind test_capabilities.py. `capabilities_scenario` reads
T414_SCENARIO (JSON): the heartbeat rows to store (age in seconds, the version and health each
reports) and whether a licence row exists. It seeds the company T412 and T413 use, asks both
endpoints as each person the rows name, and records every answer whole."""

from __future__ import annotations

import importlib
import json
import os
from datetime import UTC, datetime, timedelta

from projects_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    BASE,
    PEOPLE,
    RESULTS,
    _all,
    _emit,
    _seed_world,
    _send,
    _services,
    _setup,
)


def capabilities_scenario() -> None:
    spec = json.loads(os.environ["T414_SCENARIO"])
    _seed_world()
    scope, now = _all(), datetime.now(UTC)
    RESULTS["now"] = now.isoformat()
    heartbeats = importlib.import_module("kroker_server.apps.ingest.models").DataPlaneHeartbeat
    for row in spec["heartbeats"]:
        heartbeats.objects.create_in(
            scope,
            at=now - timedelta(seconds=row["age_s"]),
            version=row["version"],
            health=row["health"],
        )
    if spec["licence"]:
        licence = importlib.import_module("kroker_server.apps.capabilities.models").Licence
        licence.objects.create_in(
            scope,
            file=b"not-a-verified-key",
            seats=25,
            projects=5,
            expires_at=now + timedelta(days=365),
            grace_until=None,
        )
    signed = {person: _services()._open_session(person, "/") for person in PEOPLE}
    tok = {person: value.session_token for person, value in signed.items()}
    caps, health = f"{BASE}/capabilities", f"{BASE}/health/planes"
    _send("anon_caps", "GET", caps)
    _send("dan_caps", "GET", caps, tok["usr_dan"])
    _send("ann_caps", "GET", caps, tok["usr_ann"])
    _send("anon_health", "GET", health)
    _send("dan_health", "GET", health, tok["usr_dan"])
    _send("ann_health", "GET", health, tok["usr_ann"])
    _send("owen_health", "GET", health, tok["usr_owen"])
