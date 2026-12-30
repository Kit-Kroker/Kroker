"""Writing a secret's value (027 T421; FR-CON-011, FR-PLT-040).

The value goes to the encrypted store and nowhere else: not into an answer, a log, an audit row or
an error. The audit row is posted first: where it cannot be written, nothing is stored.
"""

from __future__ import annotations

import functools
from datetime import UTC, datetime
from typing import Any

from sdlc.contracts.principals import Principal
from sdlc.secrets import backend
from sdlc.storage.postgres import RolePools

from . import ingest
from .auth import Claims, authorize
from .http import GatewayProblem

SHOWN = 4  # characters of a long value the hint shows
LONG = 12  # and how long it must be to show any
_HIDDEN = "•" * SHOWN


@functools.cache
def _store() -> backend.PostgresSecretsBackend:
    """Through the secrets login, which no other module of the gateway is given."""
    pools = RolePools.from_env(roles=(backend.ROLE,))
    return backend.PostgresSecretsBackend(pools, backend.Keyring.from_env())


def _checked(name: str, value: str) -> None:
    try:
        backend.check_name(name)
        size = len(value.encode("utf-8"))
    except (backend.SecretNameError, UnicodeEncodeError):
        size = 0
    if not 0 < size <= backend.MAX_VALUE_BYTES:
        raise GatewayProblem(422, "validation_failed", "The name or the value is not acceptable.")


def _masked(value: str) -> str:
    return _HIDDEN + value[-SHOWN:] if len(value) >= LONG else _HIDDEN


def set_secret(claims: Claims, name: str, value: str) -> dict[str, Any]:
    authorize(claims, "secrets_setSecret")
    _checked(name, value)
    store = _store()  # a store that is not configured is found before anything is recorded
    kind, *rest = name.split("/")
    project = rest[0] if kind == "project" and rest[0].startswith("prj_") else None
    ingest.read(
        "post_audit",
        principal=Principal(id=claims.principal_id, kind="person"),
        channel="gateway",
        action="secret.set",
        object=name,
        project=project,
        at=datetime.now(UTC),
    )
    held = store.set(name, value, claims.principal_id)
    return {
        "name": held.name,
        "set_by": held.set_by,
        "set_at": held.set_at,
        "masked": _masked(value),
    }
