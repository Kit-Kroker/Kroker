"""What every profile shares."""

from __future__ import annotations

import os

from django.core.management.utils import get_random_secret_key
from dmr.settings import Settings

# Nothing is signed yet, so a process may make its own key; sign-in (T407) makes it required.
SECRET_KEY = os.environ.get("KROKER_SECRET_KEY") or get_random_secret_key()

DEBUG = False
ROOT_URLCONF = "kroker_server.urls"
INSTALLED_APPS: list[str] = []
MIDDLEWARE: list[str] = ["django.middleware.common.CommonMiddleware"]
DATABASES: dict[str, dict[str, str]] = {}
APPEND_SLASH = False
USE_TZ = True


def allowed_hosts() -> list[str]:
    """``KROKER_ALLOWED_HOSTS``, comma-separated; never the wildcard."""
    named = os.environ.get("KROKER_ALLOWED_HOSTS") or "localhost,127.0.0.1,kroker-server"
    hosts = [host.strip() for host in named.split(",") if host.strip()]
    if any(host == "*" for host in hosts):
        raise RuntimeError("KROKER_ALLOWED_HOSTS may not be '*': name the hosts")
    return hosts


ALLOWED_HOSTS = allowed_hosts()


def dmr_settings(*, validate_responses: bool) -> dict[Settings, object]:
    return {Settings.validate_responses: validate_responses}
