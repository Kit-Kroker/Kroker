"""The ASGI application: ``uvicorn kroker_server.asgi:application``.

``KROKER_PROFILE`` picks the settings module (``dev`` when unset); an explicit
``DJANGO_SETTINGS_MODULE`` wins over it.
"""

from __future__ import annotations

import os

from django.core.asgi import get_asgi_application

PROFILES = ("dev", "prod", "idp")


def _settings_module() -> str:
    profile = os.environ.get("KROKER_PROFILE", "dev")
    if profile not in PROFILES:
        raise RuntimeError(f"KROKER_PROFILE must be one of {', '.join(PROFILES)}, not {profile!r}")
    return f"kroker_server.settings.{profile}"


os.environ.setdefault("DJANGO_SETTINGS_MODULE", _settings_module())

application = get_asgi_application()
