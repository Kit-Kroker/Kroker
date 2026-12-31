"""The one-time Owner link of an install (027 T407; FR-ID-003, AS-ID-05).

``python -m kroker_server.bootstrap_link``, in the server's container. While nobody owns the
company it prints one link; whoever opens it and completes sign-in becomes the Owner.
"""

from __future__ import annotations

import os
import sys

from .asgi_settings import settings_module


def main() -> int:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", settings_module())
    import django

    django.setup()
    from django.conf import settings
    from django.core.exceptions import ImproperlyConfigured
    from django.db import DatabaseError
    from django.utils.connection import ConnectionDoesNotExist

    from .apps.identity import services
    from .http.problems import ApiProblem

    try:
        token = services.create_bootstrap_link()
    except ApiProblem:
        print("The company has an Owner: there is no link to make.", file=sys.stderr)
        return 0
    except (DatabaseError, ImproperlyConfigured, ConnectionDoesNotExist) as error:
        print(f"bootstrap_link: the control store: {type(error).__name__}", file=sys.stderr)
        return 1
    base = (settings.PUBLIC_URL or "https://localhost").rstrip("/")
    # a fragment is not sent to a server, so the token stays out of the access logs
    print(f"{base}/bootstrap#token={token}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
