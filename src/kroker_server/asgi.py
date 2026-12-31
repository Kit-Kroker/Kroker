"""The ASGI application: ``uvicorn kroker_server.asgi:application``.

``KROKER_PROFILE`` picks the settings module (``dev`` when unset); an explicit
``DJANGO_SETTINGS_MODULE`` wins over it.
"""

from __future__ import annotations

import os

from django.core.asgi import get_asgi_application

from .asgi_settings import PROFILES, settings_module

__all__ = ["PROFILES", "application"]

os.environ.setdefault("DJANGO_SETTINGS_MODULE", settings_module())

application = get_asgi_application()
