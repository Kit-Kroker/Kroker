"""Which settings module ``KROKER_PROFILE`` names."""

from __future__ import annotations

import os

PROFILES = ("dev", "prod", "idp")


def settings_module() -> str:
    profile = os.environ.get("KROKER_PROFILE", "dev")
    if profile not in PROFILES:
        raise RuntimeError(f"KROKER_PROFILE must be one of {', '.join(PROFILES)}, not {profile!r}")
    return f"kroker_server.settings.{profile}"
