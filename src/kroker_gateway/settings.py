"""The gateway's one settings module; ``KROKER_PROFILE`` is ``dev`` (unset), ``prod`` or ``idp``."""

from __future__ import annotations

import os
from http import HTTPStatus

from django.core.management.utils import get_random_secret_key
from dmr.settings import Settings

PROFILES = ("dev", "prod", "idp")
PROFILE = os.environ.get("KROKER_PROFILE", "dev")
if PROFILE not in PROFILES:
    raise RuntimeError(f"KROKER_PROFILE must be one of {', '.join(PROFILES)}, not {PROFILE!r}")

# Nothing is signed by the gateway: it verifies the control plane's tokens (T411).
SECRET_KEY = os.environ.get("KROKER_SECRET_KEY") or get_random_secret_key()

DEBUG = False
ROOT_URLCONF = "kroker_gateway.urls"
INSTALLED_APPS: list[str] = []
MIDDLEWARE: list[str] = ["django.middleware.common.CommonMiddleware"]
DATABASES: dict[str, dict[str, str]] = {}
APPEND_SLASH = False
USE_TZ = True

ALLOWED_HOSTS = [
    host.strip()
    for host in (
        os.environ.get("KROKER_ALLOWED_HOSTS") or "localhost,127.0.0.1,kroker-gateway"
    ).split(",")
    if host.strip()
]
if "*" in ALLOWED_HOSTS:
    raise RuntimeError("KROKER_ALLOWED_HOSTS may not be '*': name the hosts")

# The stores, through the gateway's own login (role kroker_gateway). Nothing connects yet: the
# ported reads do (T420, T426). The secrets login is the secret route's alone (T421).
DATA_DSN = os.environ.get("KROKER_DATA_DSN_GATEWAY", "").strip()
if PROFILE != "dev" and not DATA_DSN:
    raise RuntimeError(f"KROKER_DATA_DSN_GATEWAY is required under the {PROFILE} profile")

DMR_SETTINGS = {
    Settings.validate_responses: PROFILE == "dev",
    Settings.semantic_responses: False,  # the code declares its statuses (T427)
    Settings.global_error_handler: "kroker_gateway.http.handle_error",
    # A problem document may answer any operation (a refusal is not a bug in the response).
    Settings.exclude_validate_responses: frozenset(
        HTTPStatus(code) for code in (400, 401, 403, 404, 409, 412, 422, 429)
    ),
}
