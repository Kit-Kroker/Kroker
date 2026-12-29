"""Keyset pagination: ``?cursor=&limit=`` to ``{items, next_cursor}``.

A cursor is the sort key of the last item sent, base64url. It is not a secret and not trusted: it
only adds a filter to the queryset given, so a scoped queryset stays scoped.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Sequence
from typing import Any

from django.core.exceptions import ValidationError
from django.db import DataError, models
from django.utils.dateparse import parse_date, parse_datetime

from .problems import ApiProblem

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
MAX_CURSOR = 4096
MAX_TEXT = 1024
_INT_BOUND = 2**63


def _refused(what: str) -> ApiProblem:
    return ApiProblem(422, "validation_failed", what)


def _value(field: models.Field, given: Any) -> Any:
    """`given` as a value of `field`, or the refusal: a cursor carries the types we wrote."""
    kind = field.get_internal_type()
    text = isinstance(given, str) and len(given) <= MAX_TEXT and "\x00" not in given
    if kind in ("TextField", "CharField") and text:
        return given
    if kind == "BooleanField" and isinstance(given, bool):
        return given
    if kind.endswith("IntegerField") and type(given) is int and -_INT_BOUND <= given < _INT_BOUND:
        return given
    if kind == "DecimalField" and text:
        return field.to_python(given)
    parse = {"DateTimeField": parse_datetime, "DateField": parse_date}.get(kind)
    if parse is not None and text:
        parsed = parse(given)
        if parsed is not None and (kind == "DateField" or parsed.tzinfo is not None):
            return parsed
    raise ValueError(f"not a {kind}")


def _decode(cursor: str, order: Sequence[str], fields: Sequence[models.Field]) -> list[Any]:
    try:
        if len(cursor) > MAX_CURSOR:
            raise ValueError("too long")
        raw = base64.b64decode(cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True)
        held = json.loads(raw)
        if not isinstance(held, dict) or set(held) != {"o", "k"} or held["o"] != list(order):
            raise ValueError("not this order's cursor")
        key = held["k"]
        if not isinstance(key, list) or len(key) != len(fields):
            raise ValueError("not this order's key")
        return [_value(field, given) for field, given in zip(fields, key, strict=True)]
    except (ValueError, TypeError, binascii.Error, RecursionError, ValidationError):
        raise _refused("The cursor is not one this list gave.") from None


def _encode(order: Sequence[str], values: Sequence[Any]) -> str:
    def written(value: Any) -> Any:
        if isinstance(value, (bool, int, str)) or value is None:
            return value
        return value.isoformat() if hasattr(value, "isoformat") else str(value)

    held = {"o": list(order), "k": [written(value) for value in values]}
    raw = json.dumps(held).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _after(names: Sequence[str], descending: Sequence[bool], values: Sequence[Any]) -> models.Q:
    """The rows past `values` in that order."""
    past = models.Q()
    for i, name in enumerate(names):
        equal = {names[j]: values[j] for j in range(i)}
        lookup = "lt" if descending[i] else "gt"
        past |= models.Q(**equal, **{f"{name}__{lookup}": values[i]})
    return past


def page(
    queryset: models.QuerySet,
    order: Sequence[str],
    *,
    cursor: str | None = None,
    limit: int | None = None,
) -> tuple[list[Any], str | None]:
    """One page of `queryset` in `order` (``-`` for descending; the last name unique, none
    nullable) and the cursor of the next, or None."""
    size = DEFAULT_LIMIT if limit is None else limit
    if type(size) is not int or size < 1:
        raise _refused("The limit is a whole number from 1.")
    size = min(size, MAX_LIMIT)
    names = [name.lstrip("-") for name in order]
    descending = [name.startswith("-") for name in order]
    rows = queryset.order_by(*order)
    if cursor is not None:
        fields = [queryset.model._meta.get_field(name) for name in names]
        rows = rows.filter(_after(names, descending, _decode(cursor, order, fields)))
    try:
        items = list(rows[: size + 1])
    except DataError:
        raise _refused("The cursor is not one this list gave.") from None
    if len(items) <= size:
        return items, None
    items = items[:size]
    last = items[-1]
    key = [last[name] if isinstance(last, dict) else getattr(last, name) for name in names]
    return items, _encode(order, key)
