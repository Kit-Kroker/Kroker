"""What every profile shares."""

from __future__ import annotations

import os
from http import HTTPStatus

from django.core.management.utils import get_random_secret_key
from dmr.settings import Settings
from psycopg.conninfo import conninfo_to_dict

# Nothing is signed yet, so a process may make its own key; sign-in (T407) makes it required.
SECRET_KEY = os.environ.get("KROKER_SECRET_KEY") or get_random_secret_key()

DEBUG = False
ROOT_URLCONF = "kroker_server.urls"
APPS = (
    "identity",
    "projects",
    "decisions",
    "chat",
    "factory",
    "automations",
    "connections",
    "agent_access",
    "capabilities",
    "audit",
    "events",
    "ingest",
)
INSTALLED_APPS = ["kroker_server.db", *(f"kroker_server.apps.{app}" for app in APPS)]
MIDDLEWARE: list[str] = [
    "django.middleware.common.CommonMiddleware",
    "kroker_server.http.middleware.no_token_left_over",
]


def _databases() -> dict[str, dict[str, object]]:
    """The control store from ``KROKER_CONTROL_DSN`` (a libpq URL or key=value); none unset."""
    dsn = os.environ.get("KROKER_CONTROL_DSN", "").strip()
    if not dsn:
        return {}
    given = conninfo_to_dict(dsn)
    named = {"dbname": "NAME", "user": "USER", "password": "PASSWORD", "host": "HOST"}
    held: dict[str, object] = {"ENGINE": "django.db.backends.postgresql"}
    held["PORT"] = str(given.pop("port", ""))
    for key, setting in named.items():
        held[setting] = str(given.pop(key, ""))
    held["OPTIONS"] = given  # what is left: sslmode, the certificates, the timeouts
    return {"default": held}


DATABASES = _databases()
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

# Sign-in (ADR-30). The company is one per install (FR-ID-010).
COMPANY_ID = os.environ.get("KROKER_COMPANY_ID") or "company"
OIDC_ISSUER = os.environ.get("KROKER_OIDC_ISSUER", "")
OIDC_CLIENT_ID = os.environ.get("KROKER_OIDC_CLIENT_ID", "")
OIDC_CLIENT_SECRET = os.environ.get("KROKER_OIDC_CLIENT_SECRET", "")
PUBLIC_URL = os.environ.get("KROKER_PUBLIC_URL", "")
DEV_PERSON = False  # settings.dev alone turns it on

# The data plane's credential for ingest (027 T418): the same variable the data plane sends.
INGEST_TOKEN = os.environ.get("KROKER_INGEST_TOKEN", "").strip()
# PEM private keys that sign gateway tokens, the signing one first (apps/ingest/keys.py).
SIGNING_KEY_FILES = [
    name.strip()
    for name in os.environ.get("KROKER_SIGNING_KEY_FILES", "").split(",")
    if name.strip()
]


def _self_hosted() -> bool:
    """``KROKER_DEPLOYMENT``: self_hosted (the default) or hybrid. In hybrid a run's title is never
    a search attribute (FR-HYB-004), so a server that cannot say where it runs does not start."""
    named = os.environ.get("KROKER_DEPLOYMENT", "self_hosted")
    if named not in ("self_hosted", "hybrid"):
        raise RuntimeError("KROKER_DEPLOYMENT is self_hosted or hybrid")
    return named == "self_hosted"


SELF_HOSTED = _self_hosted()


def dmr_settings(*, validate_responses: bool) -> dict[Settings, object]:
    return {
        Settings.validate_responses: validate_responses,
        # the code declares its statuses: dmr's own 406 and 422 are not the contract's (T427)
        Settings.semantic_responses: False,
        # A problem document may answer any operation (a refusal is not a bug in the response).
        Settings.exclude_validate_responses: frozenset(
            HTTPStatus(code) for code in (400, 401, 403, 404, 409, 412, 422, 429)
        ),
        Settings.global_error_handler: "kroker_server.http.problems.handle_error",
    }
