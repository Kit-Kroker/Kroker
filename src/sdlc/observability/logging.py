"""Structured JSON logging, correlation context, and Class-A redaction (027 T115, FR-PLT-019).

Every JSON log record carries ``company_id``, ``project_id``, ``run_id``, ``principal``,
``trace_id``, and ``span_id`` (``null`` when unbound). Class-A fields (prompts, completions,
source code, diffs, Brain bodies, artifacts, transcripts, stdout/stderr, memory items, secrets)
are stripped recursively and only their dotted paths appear under ``redacted_fields``.
All environment reads happen at call time, never at import time (preserving replay determinism).
"""

from __future__ import annotations

import dataclasses
import json
import logging
import math
import os
import re
import sys
import unicodedata
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import IO, Any, Literal
from uuid import UUID

from opentelemetry import trace as otel_trace
from pydantic import BaseModel

from ..memory.scrub import scrub as _memory_scrub

LOG_FORMAT_ENV = "KROKER_LOG_FORMAT"
LOG_LEVEL_ENV = "LOG_LEVEL"
CORRELATION_FIELDS: tuple[str, ...] = ("company_id", "project_id", "run_id", "principal")
MAX_LOG_FIELD_CHARS = 2048
MAX_CORRELATION_ID_CHARS = 128

_MAX_NESTING_DEPTH = 32
_TRUNCATED_SUFFIX = "...[truncated]"
_MANAGED_HANDLER_ATTR = "_kroker_managed_log_handler"
_UNSET: Any = object()

_LEVEL_NAMES: dict[str, int] = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "WARN": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
    "FATAL": logging.CRITICAL,
    "NOTSET": logging.NOTSET,
}
_ASCII_DIGITS_RE = re.compile(r"^[0-9]+$")

# Standard LogRecord attributes that are never treated as caller `extra` fields.
_STANDARD_LOG_RECORD_ATTRS: frozenset[str] = frozenset(
    logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()
) | {"message", "asctime", "taskName"}

_RESERVED_CORE_KEYS: frozenset[str] = frozenset(
    {
        "timestamp",
        "level",
        "logger",
        "message",
        "company_id",
        "project_id",
        "run_id",
        "principal",
        "principal_kind",
        "trace_id",
        "span_id",
        "redacted_fields",
        "error_type",
        "error",
    }
)

# Secret / auth keys are ALWAYS forbidden (never exempted by safe metadata suffixes).
_SECRET_EXACT: frozenset[str] = frozenset(
    {
        "secret",
        "secrets",
        "secret_value",
        "secret_values",
        "password",
        "passwd",
        "passphrase",
        "token",
        "tokens",
        "access_token",
        "refresh_token",
        "id_token",
        "auth_token",
        "bearer_token",
        "api_key",
        "apikey",
        "x_api_key",
        "private_key",
        "signing_key",
        "encryption_key",
        "authorization",
        "cookie",
        "cookies",
        "set_cookie",
        "credential",
        "credentials",
        "jwt",
        "bearer",
    }
)
_SECRET_SUFFIXES: tuple[str, ...] = (
    "_secret",
    "_secrets",
    "_secret_value",
    "_secret_values",
    "_password",
    "_passwd",
    "_passphrase",
    "_token",
    "_api_key",
    "_apikey",
    "_private_key",
    "_signing_key",
    "_encryption_key",
    "_credential",
    "_credentials",
    "_cookie",
    "_cookies",
    "_authorization",
    "_jwt",
)

# Non-secret Class-A content keys (spec-platform.md FR-PLT-001).
_CLASS_A_EXACT: frozenset[str] = frozenset(
    {
        "prompt",
        "prompts",
        "system_prompt",
        "user_prompt",
        "completion",
        "completions",
        "llm_input",
        "llm_output",
        "model_input",
        "model_output",
        "messages",
        "source_code",
        "file_content",
        "file_contents",
        "code_content",
        "diff",
        "diffs",
        "git_diff",
        "task_diff",
        "patch",
        "patches",
        "artifact",
        "artifacts",
        "artifact_bytes",
        "artifact_content",
        "artifact_data",
        "body",
        "brain_body",
        "document_body",
        "raw_body",
        "request_body",
        "response_body",
        "transcript",
        "transcripts",
        "session_event",
        "session_events",
        "raw_output",
        "raw_stdout",
        "raw_stderr",
        "stdout",
        "stderr",
        "test_output",
        "memory",
        "memory_text",
        "memory_items",
        "memory_content",
        "recall_items",
    }
)
_CLASS_A_SUFFIXES: tuple[str, ...] = (
    "_prompt",
    "_prompts",
    "_completion",
    "_completions",
    "_llm_input",
    "_llm_output",
    "_model_input",
    "_model_output",
    "_source_code",
    "_file_content",
    "_file_contents",
    "_code_content",
    "_diff",
    "_diffs",
    "_patch",
    "_patches",
    "_artifact_bytes",
    "_artifact_content",
    "_artifact_data",
    "_body",
    "_transcript",
    "_transcripts",
    "_session_event",
    "_session_events",
    "_raw_output",
    "_raw_stdout",
    "_raw_stderr",
    "_stdout",
    "_stderr",
    "_test_output",
    "_memory_text",
    "_memory_items",
    "_memory_content",
    "_recall_items",
)

# Extended secret and Class-A text scrubbers (applied before truncation).
_SCRUB_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.DOTALL,
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(r"diff --git [^\r\n]+[\s\S]*"),
        "[REDACTED_DIFF]",
    ),
    (
        re.compile(
            r"--- (?:a/|/dev/null)[^\r\n]*\r?\n"
            r"\+\+\+ (?:b/|/dev/null)[^\r\n]*\r?\n@@[^\r\n]*@@[\s\S]*"
        ),
        "[REDACTED_DIFF]",
    ),
    (
        re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
        "[REDACTED_JWT]",
    ),
    (
        re.compile(r"(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"sk-(?:ant|proj)-[A-Za-z0-9_-]{16,}"),
        "[REDACTED_API_KEY]",
    ),
    (
        re.compile(r"sk-[A-Za-z0-9]{20,}"),
        "[REDACTED_API_KEY]",
    ),
    (
        re.compile(r"AKIA[0-9A-Z]{16}"),
        "[REDACTED_AWS_KEY]",
    ),
    (
        re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{6,}"),
        r"\1 [REDACTED]",
    ),
    (
        re.compile(r"(?i)\b(authorization)\s*[:=]\s*[^\r\n;]+"),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(r"(?i)\b(set-cookie|cookie)\s*[:=]\s*[^\r\n]+"),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(r"(?i)\b(x-api-key|api[_-]?key|apikey)\s*[:=]\s*\S+"),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)([^/\s@]*:[^/\s@]+@)"),
        r"\1[REDACTED]@",
    ),
)


@dataclasses.dataclass(frozen=True, slots=True)
class LogContext:
    """Active correlation fields bound to the current task or request."""

    company_id: str | None = None
    project_id: str | None = None
    run_id: str | None = None
    principal: str | None = None
    principal_kind: str | None = None


_EMPTY_CONTEXT = LogContext()
_LOG_CONTEXT: ContextVar[LogContext | None] = ContextVar("kroker_log_context", default=None)


def _normalize_key(key: str) -> str:
    norm = re.sub(r"[^A-Za-z0-9]+", "_", key)
    norm = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", norm)
    norm = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", norm)
    return norm.strip("_").lower()


def is_class_a_key(key: str) -> bool:
    """Return True if *key* names a Class-A content or secret/credential field.

    Safe Class-D metadata suffixes (``*_tokens``, ``*_bytes``, ``*_lines``, ``*_count``,
    ``*_id``, ``*_ref``, ``*_name``, ``*_length``, ``*_size``) do not match the forbidden
    suffixes below, while explicit Class-A payload names such as ``artifact_bytes`` and
    ``*_artifact_bytes`` are intentionally caught.
    """
    norm = _normalize_key(key)
    if not norm:
        return False
    if norm in _SECRET_EXACT or norm.endswith(_SECRET_SUFFIXES):
        return True
    return norm in _CLASS_A_EXACT or norm.endswith(_CLASS_A_SUFFIXES)


def scrub_log_text(text: str, *, max_chars: int = MAX_LOG_FIELD_CHARS) -> str:
    """Scrub secrets and Class-A blocks from *text*, then enforce the length cap."""
    out = text
    for pattern, replacement in _SCRUB_PATTERNS:
        out = pattern.sub(replacement, out)
    out = _memory_scrub(out)
    if max_chars >= 0 and len(out) > max_chars:
        return out[:max_chars] + _TRUNCATED_SUFFIX
    return out


def sanitize_correlation_id(value: str | None) -> str | None:
    """Validate and normalize a single-line correlation identifier token."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"correlation identifier must be a string, got {type(value).__name__}")
    stripped = value.strip()
    if not stripped:
        return None
    if len(stripped) > MAX_CORRELATION_ID_CHARS:
        raise ValueError(f"correlation identifier exceeds {MAX_CORRELATION_ID_CHARS} characters")
    for ch in stripped:
        if (
            ch.isspace()
            or ord(ch) < 0x20
            or ord(ch) == 0x7F
            or unicodedata.category(ch).startswith("C")
        ):
            raise ValueError("correlation identifier must not contain whitespace or control chars")
    if scrub_log_text(stripped) != stripped:
        raise ValueError("correlation identifier matches a redacted secret pattern")
    return stripped


def normalize_principal(principal: Any) -> tuple[str | None, str | None]:
    """Normalize a string or Principal-like object to ``(principal_id, principal_kind)``."""
    if principal is None:
        return (None, None)
    if isinstance(principal, str):
        return (sanitize_correlation_id(principal), None)
    if hasattr(principal, "id"):
        raw_id = principal.id
        pid = None if raw_id is None else sanitize_correlation_id(str(raw_id))
        raw_kind = getattr(principal, "kind", None)
        pkind = None if raw_kind is None else sanitize_correlation_id(str(raw_kind))
        return (pid, pkind)
    raise ValueError(f"unsupported principal type: {type(principal).__name__}")


def current_log_context() -> LogContext:
    """Return the active ``LogContext`` for the current task/thread."""
    cur = _LOG_CONTEXT.get()
    return _EMPTY_CONTEXT if cur is None else cur


def _build_next_context(
    *,
    company_id: Any = _UNSET,
    project_id: Any = _UNSET,
    run_id: Any = _UNSET,
    principal: Any = _UNSET,
) -> LogContext:
    cur = current_log_context()
    next_company = cur.company_id if company_id is _UNSET else sanitize_correlation_id(company_id)
    next_project = cur.project_id if project_id is _UNSET else sanitize_correlation_id(project_id)
    next_run = cur.run_id if run_id is _UNSET else sanitize_correlation_id(run_id)
    if principal is _UNSET:
        next_principal = cur.principal
        next_kind = cur.principal_kind
    else:
        next_principal, next_kind = normalize_principal(principal)
    return LogContext(
        company_id=next_company,
        project_id=next_project,
        run_id=next_run,
        principal=next_principal,
        principal_kind=next_kind,
    )


def set_log_context(
    *,
    company_id: Any = _UNSET,
    project_id: Any = _UNSET,
    run_id: Any = _UNSET,
    principal: Any = _UNSET,
) -> Token[LogContext | None]:
    """Atomically validate and set correlation context, returning the reset token."""
    nxt = _build_next_context(
        company_id=company_id,
        project_id=project_id,
        run_id=run_id,
        principal=principal,
    )
    return _LOG_CONTEXT.set(nxt)


def reset_log_context(token: Token[LogContext | None]) -> None:
    """Restore the prior ``LogContext`` using *token*."""
    _LOG_CONTEXT.reset(token)


@contextmanager
def bind_log_context(
    *,
    company_id: Any = _UNSET,
    project_id: Any = _UNSET,
    run_id: Any = _UNSET,
    principal: Any = _UNSET,
) -> Iterator[LogContext]:
    """Bind correlation fields for the duration of a ``with`` block."""
    token = set_log_context(
        company_id=company_id,
        project_id=project_id,
        run_id=run_id,
        principal=principal,
    )
    try:
        yield current_log_context()
    finally:
        _LOG_CONTEXT.reset(token)


def _safe_str(obj: Any) -> str:
    try:
        return str(obj)
    except Exception:  # noqa: BLE001 -- logging must never raise on hostile objects
        return f"<unprintable {type(obj).__name__}>"


def _is_binary_blob(value: Any) -> bool:
    return isinstance(value, (bytes, bytearray, memoryview))


def _sanitize_mapping(
    mapping: Mapping[Any, Any],
    prefix: str,
    ancestors: set[int],
    redacted: list[str],
    depth: int,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for raw_k, raw_v in mapping.items():
        key = raw_k if isinstance(raw_k, str) else _safe_str(raw_k)
        path = f"{prefix}.{key}" if prefix else key
        if is_class_a_key(key) or _is_binary_blob(raw_v):
            redacted.append(path)
            continue
        out[key] = _sanitize_value(raw_v, path, ancestors, redacted, depth + 1)
    return out


def _sanitize_value(
    value: Any,
    path: str,
    ancestors: set[int],
    redacted: list[str],
    depth: int,
) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(value, str):
        return scrub_log_text(value)
    if _is_binary_blob(value):
        redacted.append(path)
        return None
    if isinstance(value, Enum):
        return _sanitize_value(value.value, path, ancestors, redacted, depth)
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        return value.isoformat()
    if isinstance(value, (Path, UUID)):
        return scrub_log_text(str(value))

    if depth >= _MAX_NESTING_DEPTH:
        return "[MAX_DEPTH]"

    obj_id = id(value)
    if isinstance(value, Mapping):
        if obj_id in ancestors:
            return "[CIRCULAR]"
        ancestors.add(obj_id)
        try:
            return _sanitize_mapping(value, path, ancestors, redacted, depth)
        finally:
            ancestors.discard(obj_id)

    if isinstance(value, BaseModel):
        if obj_id in ancestors:
            return "[CIRCULAR]"
        ancestors.add(obj_id)
        try:
            try:
                dumped = value.model_dump(mode="python")
            except Exception:  # noqa: BLE001
                return scrub_log_text(_safe_str(value))
            if isinstance(dumped, Mapping):
                return _sanitize_mapping(dumped, path, ancestors, redacted, depth)
            return _sanitize_value(dumped, path, ancestors, redacted, depth + 1)
        finally:
            ancestors.discard(obj_id)

    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        if obj_id in ancestors:
            return "[CIRCULAR]"
        ancestors.add(obj_id)
        try:
            fields_map = {f.name: getattr(value, f.name) for f in dataclasses.fields(value)}
            return _sanitize_mapping(fields_map, path, ancestors, redacted, depth)
        finally:
            ancestors.discard(obj_id)

    if isinstance(value, (list, tuple, set, frozenset)):
        if obj_id in ancestors:
            return "[CIRCULAR]"
        ancestors.add(obj_id)
        try:
            items: list[Any] = []
            seq = list(value)
            for idx, item in enumerate(seq):
                item_path = f"{path}[{idx}]"
                if _is_binary_blob(item):
                    redacted.append(item_path)
                    continue
                items.append(_sanitize_value(item, item_path, ancestors, redacted, depth + 1))
            return items
        finally:
            ancestors.discard(obj_id)

    return scrub_log_text(_safe_str(value))


def sanitize_log_extra(extra: Mapping[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Recursively strip Class-A keys/blobs and scrub values in *extra*."""
    redacted: list[str] = []
    ancestors: set[int] = {id(extra)}
    try:
        sanitized = _sanitize_mapping(extra, "", ancestors, redacted, depth=0)
    finally:
        ancestors.discard(id(extra))
    return sanitized, sorted(set(redacted))


def _active_span_ids() -> tuple[str | None, str | None]:
    span = otel_trace.get_current_span()
    if span is None:
        return (None, None)
    ctx = span.get_span_context()
    if ctx is None or not ctx.is_valid:
        return (None, None)
    return (f"{ctx.trace_id:032x}", f"{ctx.span_id:016x}")


def _safe_correlation_override(raw: Any, fallback: str | None) -> str | None:
    if raw is None or not isinstance(raw, str):
        return fallback
    try:
        cleaned = sanitize_correlation_id(raw)
    except ValueError:
        return fallback
    return cleaned if cleaned is not None else fallback


def _safe_principal_override(
    raw: Any,
    fallback_id: str | None,
    fallback_kind: str | None,
) -> tuple[str | None, str | None]:
    if raw is None:
        return (fallback_id, fallback_kind)
    try:
        pid, pkind = normalize_principal(raw)
    except ValueError:
        return (fallback_id, fallback_kind)
    if pid is None:
        return (fallback_id, fallback_kind)
    return (pid, pkind if pkind is not None else fallback_kind)


def _format_record_message(record: logging.LogRecord) -> str:
    try:
        raw = record.getMessage()
    except Exception:  # noqa: BLE001 -- bad %-args or hostile __str__
        raw = _safe_str(record.msg)
    return scrub_log_text(raw)


class KrokerJsonFormatter(logging.Formatter):
    """Single-line strict JSON formatter with correlation fields and Class-A redaction."""

    def format(self, record: logging.LogRecord) -> str:
        ctx = current_log_context()
        raw_extra = {
            k: v
            for k, v in record.__dict__.items()
            if k not in _STANDARD_LOG_RECORD_ATTRS and not k.startswith("_")
        }

        company_id = _safe_correlation_override(raw_extra.get("company_id"), ctx.company_id)
        project_id = _safe_correlation_override(raw_extra.get("project_id"), ctx.project_id)
        run_id = _safe_correlation_override(raw_extra.get("run_id"), ctx.run_id)
        principal, principal_kind = _safe_principal_override(
            raw_extra.get("principal"),
            ctx.principal,
            ctx.principal_kind,
        )

        # Strip reserved/core keys from extra before sanitizing user fields.
        user_extra = {k: v for k, v in raw_extra.items() if k not in _RESERVED_CORE_KEYS}
        sanitized_extra, redacted_fields = sanitize_log_extra(user_extra)

        trace_id, span_id = _active_span_ids()
        ts = datetime.fromtimestamp(record.created, tz=UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

        payload: dict[str, Any] = {
            "timestamp": ts,
            "level": record.levelname,
            "logger": record.name,
            "message": _format_record_message(record),
            "company_id": company_id,
            "project_id": project_id,
            "run_id": run_id,
            "principal": principal,
            "trace_id": trace_id,
            "span_id": span_id,
        }
        if principal_kind is not None:
            payload["principal_kind"] = principal_kind

        if (
            record.exc_info
            and isinstance(record.exc_info, tuple)
            and record.exc_info[1] is not None
        ):
            exc = record.exc_info[1]
            payload["error_type"] = type(exc).__name__
            payload["error"] = scrub_log_text(_safe_str(exc))

        for k, v in sanitized_extra.items():
            if k not in payload:
                payload[k] = v

        if redacted_fields:
            payload["redacted_fields"] = redacted_fields

        # ensure_ascii=True escapes \u2028/\u2029/\x85/\x0b and lone surrogates into
        # single-line strict UTF-8 JSON; allow_nan=False rejects non-standard NaN/Infinity.
        return json.dumps(payload, separators=(",", ":"), allow_nan=False, ensure_ascii=True)


def resolve_log_format(env: Mapping[str, str] | None = None) -> Literal["json", "text"]:
    """Resolve ``KROKER_LOG_FORMAT`` (default ``'json'``, optional ``'text'``)."""
    source = os.environ if env is None else env
    raw = source.get(LOG_FORMAT_ENV)
    if raw is None or not raw.strip():
        return "json"
    norm = raw.strip().lower()
    if norm == "json":
        return "json"
    if norm == "text":
        return "text"
    raise ValueError(f"{LOG_FORMAT_ENV} must be 'json' or 'text', got {raw!r}")


def resolve_log_level(env: Mapping[str, str] | None = None) -> int:
    """Resolve ``LOG_LEVEL`` (default ``INFO``) to a numeric logging level."""
    source = os.environ if env is None else env
    raw = source.get(LOG_LEVEL_ENV)
    if raw is None or not raw.strip():
        return logging.INFO
    trimmed = raw.strip()
    if _ASCII_DIGITS_RE.fullmatch(trimmed):
        return int(trimmed)
    upper = trimmed.upper()
    if upper in _LEVEL_NAMES:
        return _LEVEL_NAMES[upper]
    raise ValueError(
        f"{LOG_LEVEL_ENV} must be a standard logging level or non-negative integer, got {raw!r}"
    )


def _coerce_level(level: int | str | None, env: Mapping[str, str] | None) -> int:
    if level is None:
        return resolve_log_level(env)
    if isinstance(level, bool):
        raise ValueError(f"{LOG_LEVEL_ENV} must not be a bool")
    if isinstance(level, int):
        if level < 0:
            raise ValueError(f"{LOG_LEVEL_ENV} must be non-negative, got {level}")
        return level
    return resolve_log_level({LOG_LEVEL_ENV: level})


def _coerce_format(
    log_format: Literal["json", "text"] | str | None,
    env: Mapping[str, str] | None,
) -> Literal["json", "text"]:
    if log_format is None:
        return resolve_log_format(env)
    return resolve_log_format({LOG_FORMAT_ENV: str(log_format)})


def configure_logging(
    *,
    level: int | str | None = None,
    log_format: Literal["json", "text"] | str | None = None,
    stream: IO[str] | None = None,
    env: Mapping[str, str] | None = None,
) -> logging.Handler:
    """Configure structured root logging idempotently without disturbing foreign handlers."""
    resolved_level = _coerce_level(level, env)
    resolved_format = _coerce_format(log_format, env)

    handler: logging.StreamHandler[IO[str]] = logging.StreamHandler(
        sys.stderr if stream is None else stream
    )
    if resolved_format == "json":
        handler.setFormatter(KrokerJsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    setattr(handler, _MANAGED_HANDLER_ATTR, True)

    root = logging.getLogger()
    for existing in list(root.handlers):
        if getattr(existing, _MANAGED_HANDLER_ATTR, False):
            root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(resolved_level)
    return handler
