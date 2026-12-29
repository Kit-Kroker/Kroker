"""``Idempotency-Key``: the same key and body, the same answer; another body, a refusal."""

from __future__ import annotations

import hashlib
from collections.abc import Callable

from django.db import IntegrityError, transaction

from ..db.models import IdempotencyKey
from ..db.scoping import Scope
from .problems import ApiProblem

MAX_KEY = 255


def run(
    scope: Scope,
    *,
    principal: str,
    operation: str,
    key: str,
    body: bytes,
    action: Callable[[], tuple[int, str]],
) -> tuple[int, str]:
    """``(status, ref)`` of `action`, run once per (company, principal, operation, key).

    `ref` is a reference, such as the made object's id, never content: the column that keeps it is
    class D. The key row is claimed and the action run in one transaction, so a second call with the
    key waits for the first, and an action that raises leaves the key free.
    """
    if not 0 < len(key) <= MAX_KEY or not all("!" <= char <= "~" for char in key):
        raise ApiProblem(422, "validation_failed", "Idempotency-Key is 1 to 255 visible ASCII.")
    digest = hashlib.sha256(body).hexdigest()
    mine = {"principal": principal, "operation": operation, "key": key}
    with transaction.atomic():
        try:
            with transaction.atomic():
                IdempotencyKey.objects.create_in(scope, **mine, body_hash=digest, response_ref="")
        except IntegrityError:
            held = IdempotencyKey.objects.scoped(scope).get(**mine)
            if held.body_hash != digest:
                raise ApiProblem(
                    409, "idempotency_mismatch", "The key was used with another request."
                ) from None
            status, _, ref = held.response_ref.partition(" ")
            return int(status), ref
        status, ref = action()
        if (
            type(status) is not int
            or not 100 <= status <= 599
            or not isinstance(ref, str)
            or not ref.isprintable()
        ):
            raise ValueError("an action answers an HTTP status and a printable reference")
        IdempotencyKey.objects.scoped(scope).filter(**mine).update(
            response_ref=f"{int(status)} {ref}"
        )
        return status, ref
