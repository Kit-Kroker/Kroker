"""The ASGI application: ``uvicorn kroker_gateway.asgi:application``.

``KROKER_PROFILE`` is ``dev`` (unset), ``prod`` or ``idp`` (``settings`` reads it); an explicit
``DJANGO_SETTINGS_MODULE`` wins over the default module.
"""

from __future__ import annotations

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kroker_gateway.settings")

application = get_asgi_application()
