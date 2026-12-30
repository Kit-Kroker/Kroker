"""``Idempotency-Key`` on the gateway's writes (027 T420): the data plane's own ledger.

The key row and the write are one transaction, so a second call with the key waits for the first,
and a write that refuses leaves the key free.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from .http import GatewayProblem

KEPT = timedelta(hours=24)
MAX_KEY = 255


def run(
    cur: Any,
    *,
    principal: str,
    operation: str,
    key: str,
    intent: str,
    action: Callable[[], str],
) -> str:
    """The reference `action` made, run once per (principal, operation, key) and `intent`."""
    if not 0 < len(key) <= MAX_KEY or not all("!" <= char <= "~" for char in key):
        raise GatewayProblem(422, "validation_failed", "Idempotency-Key is 1 to 255 visible ASCII.")
    digest = hashlib.sha256(intent.encode("utf-8")).hexdigest()
    now = datetime.now(UTC)
    mine = (principal, operation, key)
    cur.execute(
        "DELETE FROM gateway.idempotency_key WHERE principal = %s AND operation = %s AND key = %s"
        " AND expires_at < %s",
        (*mine, now),
    )
    cur.execute(
        "INSERT INTO gateway.idempotency_key"
        " (principal, operation, key, body_hash, response_ref, created_at, expires_at)"
        " VALUES (%s, %s, %s, %s, '', %s, %s) ON CONFLICT DO NOTHING",
        (*mine, digest, now, now + KEPT),
    )
    if not cur.rowcount:
        held = cur.execute(
            "SELECT body_hash, response_ref FROM gateway.idempotency_key"
            " WHERE principal = %s AND operation = %s AND key = %s",
            mine,
        ).fetchone()
        if held is None or held["body_hash"] != digest:
            raise GatewayProblem(409, "idempotency_mismatch", "The key was used for another write.")
        return held["response_ref"]
    ref = action()
    cur.execute(
        "UPDATE gateway.idempotency_key SET response_ref = %s"
        " WHERE principal = %s AND operation = %s AND key = %s",
        (ref, *mine),
    )
    return ref
