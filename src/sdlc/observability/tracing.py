"""OpenTelemetry tracing, Temporal header propagation, and worker Prometheus metrics (027 T115).

Carries W3C trace context (``traceparent``, ``tracestate``) and validated Kroker correlation
baggage (``company_id``, ``project_id``, ``run_id``, ``principal``) from HTTP/API requests through
Temporal headers into workflows and async/sync activities. Coexists with ``logfire_setup`` by
keeping an already-installed provider (such as Logfire's ``ProxyTracerProvider``) and attaching
``CorrelationSpanProcessor`` idempotently.

All environment reads happen at call time, never at module import time (preserving replay
determinism). Prometheus metrics per worker are env-gated on ``KROKER_METRICS_ADDR`` (Option M-B).
"""

from __future__ import annotations

import dataclasses
import ipaddress
import os
import re
from collections.abc import Iterator, Mapping, MutableMapping, Sequence
from contextlib import contextmanager
from typing import Any

import temporalio.activity
import temporalio.api.common.v1
import temporalio.client
import temporalio.worker
from opentelemetry import baggage, propagate, trace
from opentelemetry import context as otel_context
from opentelemetry.baggage.propagation import W3CBaggagePropagator
from opentelemetry.context import Context
from opentelemetry.propagators.composite import CompositePropagator
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Span, SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, Status, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from temporalio.contrib.opentelemetry import TracingInterceptor
from temporalio.contrib.opentelemetry._interceptor import (
    _CarrierDict,
    _CompletedWorkflowSpanParams,
    _InputWithHeaders,
    _InputWithOperationContext,
)
from temporalio.exceptions import ApplicationError, ApplicationErrorCategory
from temporalio.runtime import PrometheusConfig, Runtime, TelemetryConfig

from .logging import (
    current_log_context,
    normalize_principal,
    reset_log_context,
    sanitize_correlation_id,
    scrub_log_text,
    set_log_context,
)

METRICS_ADDR_ENV = "KROKER_METRICS_ADDR"
OTEL_SERVICE_NAME_ENV = "OTEL_SERVICE_NAME"
OTEL_EXPORTER_ENDPOINT_ENVS: tuple[str, ...] = (
    "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
)
BAGGAGE_KEYS: tuple[str, ...] = ("company_id", "project_id", "run_id", "principal")
SPAN_ATTR_MAP: dict[str, str] = {
    "company_id": "kroker.company_id",
    "project_id": "kroker.project_id",
    "run_id": "kroker.run_id",
    "principal": "kroker.principal",
}

_UNSET: Any = object()
_IPV6_BIND_RE = re.compile(r"^\[([^\]]+)\]:([0-9]+)$")
_HOST_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_ASCII_DIGITS_RE = re.compile(r"^[0-9]+$")


def _composite_propagator() -> CompositePropagator:
    return CompositePropagator([TraceContextTextMapPropagator(), W3CBaggagePropagator()])


def _safe_token(value: Any) -> str | None:
    if value is None or not isinstance(value, str):
        return None
    try:
        return sanitize_correlation_id(value)
    except ValueError:
        return None


def _record_scrubbed_exception(span: trace.Span, exc: BaseException) -> None:
    msg = scrub_log_text(str(exc))
    desc = scrub_log_text(f"{type(exc).__name__}: {exc}")
    span.add_event(
        "exception",
        {
            "exception.type": type(exc).__qualname__,
            "exception.message": msg,
        },
    )
    span.set_status(Status(status_code=StatusCode.ERROR, description=desc))


def _sanitized_baggage_context(
    base_ctx: Context | None,
    *,
    default_run_id: str | None = None,
    merge_log_ctx: bool = True,
) -> tuple[Context, dict[str, str | None]]:
    ctx = base_ctx if base_ctx is not None else otel_context.get_current()
    log_ctx = current_log_context() if merge_log_ctx else None
    resolved: dict[str, str | None] = {}

    for key in BAGGAGE_KEYS:
        raw = baggage.get_baggage(key, context=ctx)
        clean = _safe_token(raw)
        if clean is None:
            if raw is not None:
                ctx = baggage.remove_baggage(key, context=ctx)
            if log_ctx is not None:
                fallback = _safe_token(getattr(log_ctx, key, None))
                if fallback is not None:
                    clean = fallback
                    ctx = baggage.set_baggage(key, fallback, context=ctx)
        elif raw != clean:
            ctx = baggage.set_baggage(key, clean, context=ctx)
        resolved[key] = clean

    if resolved["run_id"] is None and default_run_id is not None:
        clean_run = _safe_token(default_run_id)
        if clean_run is not None:
            resolved["run_id"] = clean_run
            ctx = baggage.set_baggage("run_id", clean_run, context=ctx)

    return ctx, resolved


def _span_attrs_from_resolved(resolved: Mapping[str, str | None]) -> dict[str, str]:
    return {
        SPAN_ATTR_MAP[key]: val for key in BAGGAGE_KEYS if (val := resolved.get(key)) is not None
    }


class CorrelationSpanProcessor(SpanProcessor):
    """Stamp ``kroker.{company_id,project_id,run_id,principal}`` onto every started span."""

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        existing = getattr(span, "attributes", None) or {}
        bag_ctx = parent_context if parent_context is not None else otel_context.get_current()
        log_ctx = current_log_context()
        for key, attr_name in SPAN_ATTR_MAP.items():
            if attr_name in existing:
                continue
            val = _safe_token(baggage.get_baggage(key, context=bag_ctx))
            if val is None:
                val = _safe_token(getattr(log_ctx, key, None))
            if val is not None:
                span.set_attribute(attr_name, val)


def _has_correlation_processor(provider: Any) -> bool:
    inner = getattr(provider, "provider", provider)
    active = getattr(inner, "_active_span_processor", None)
    procs = getattr(active, "_span_processors", ()) if active is not None else ()
    return any(isinstance(p, CorrelationSpanProcessor) for p in procs)


def configure_tracing(
    *,
    service_name: str | None = None,
    env: Mapping[str, str] | None = None,
) -> Any:
    """Configure OpenTelemetry tracing, preserving an already-installed provider (e.g. Logfire)."""
    source = os.environ if env is None else env
    propagate.set_global_textmap(_composite_propagator())

    current = trace.get_tracer_provider()
    if type(current) is not trace.ProxyTracerProvider:
        if not _has_correlation_processor(current) and hasattr(current, "add_span_processor"):
            current.add_span_processor(CorrelationSpanProcessor())
        return current

    resolved_service = service_name or (source.get(OTEL_SERVICE_NAME_ENV) or "").strip() or "kroker"
    provider = TracerProvider(resource=Resource.create({"service.name": resolved_service}))
    provider.add_span_processor(CorrelationSpanProcessor())

    endpoint = ""
    for var in OTEL_EXPORTER_ENDPOINT_ENVS:
        candidate = (source.get(var) or "").strip()
        if candidate:
            endpoint = candidate
            break
    if endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))

    trace.set_tracer_provider(provider)
    return provider


def extract_request_context(headers: Mapping[str, str]) -> Context:
    """Extract W3C traceparent/tracestate/baggage from HTTP headers (case-insensitive)."""
    carrier: dict[str, str] = {}
    for k, v in headers.items():
        if isinstance(k, str) and isinstance(v, str):
            carrier[k.lower()] = v
    try:
        return _composite_propagator().extract(carrier, context=Context())
    except Exception:  # noqa: BLE001 -- malformed untrusted headers must never crash
        return Context()


def inject_request_context(headers: MutableMapping[str, str] | None = None) -> dict[str, str]:
    """Inject current W3C trace context and sanitized correlation baggage into HTTP headers."""
    out: dict[str, str] = dict(headers) if headers is not None else {}
    ctx, _ = _sanitized_baggage_context(otel_context.get_current(), merge_log_ctx=True)
    _composite_propagator().inject(out, context=ctx)
    return out


@contextmanager
def request_context(
    headers: Mapping[str, str] | None = None,
    *,
    company_id: Any = _UNSET,
    project_id: Any = _UNSET,
    run_id: Any = _UNSET,
    principal: Any = _UNSET,
    span_name: str | None = None,
    tracer: trace.Tracer | None = None,
) -> Iterator[trace.Span]:
    """Bind incoming W3C trace context + validated correlation fields for a request scope."""
    # Validate explicit caller arguments atomically before mutating any ContextVar.
    exp_company = _UNSET if company_id is _UNSET else sanitize_correlation_id(company_id)
    exp_project = _UNSET if project_id is _UNSET else sanitize_correlation_id(project_id)
    exp_run = _UNSET if run_id is _UNSET else sanitize_correlation_id(run_id)
    exp_principal_id: Any = _UNSET
    exp_principal_raw: Any = _UNSET
    if principal is not _UNSET:
        exp_principal_id, _ = normalize_principal(principal)
        exp_principal_raw = principal

    base_ctx = extract_request_context(headers) if headers is not None else Context()
    ctx, resolved = _sanitized_baggage_context(base_ctx, merge_log_ctx=False)

    explicit_map: dict[str, Any] = {
        "company_id": exp_company,
        "project_id": exp_project,
        "run_id": exp_run,
        "principal": exp_principal_id,
    }
    for key, val in explicit_map.items():
        if val is _UNSET:
            continue
        if val is None:
            resolved[key] = None
            ctx = baggage.remove_baggage(key, context=ctx)
        else:
            resolved[key] = val
            ctx = baggage.set_baggage(key, val, context=ctx)

    log_principal = exp_principal_raw if exp_principal_raw is not _UNSET else resolved["principal"]
    otel_token = otel_context.attach(ctx)
    try:
        log_token = set_log_context(
            company_id=resolved["company_id"],
            project_id=resolved["project_id"],
            run_id=resolved["run_id"],
            principal=log_principal,
        )
        try:
            if span_name is None:
                yield trace.get_current_span()
            else:
                active_tracer = tracer or trace.get_tracer(__name__)
                attrs = _span_attrs_from_resolved(resolved)
                with active_tracer.start_as_current_span(
                    span_name,
                    context=ctx,
                    kind=SpanKind.SERVER,
                    attributes=attrs,
                    record_exception=False,
                    set_status_on_exception=False,
                ) as span:
                    try:
                        yield span
                    except Exception as exc:
                        _record_scrubbed_exception(span, exc)
                        raise
        finally:
            reset_log_context(log_token)
    finally:
        otel_context.detach(otel_token)


class _KrokerTracingActivityInboundInterceptor(temporalio.worker.ActivityInboundInterceptor):
    """Restores OTel trace + Kroker log context inside every activity execution."""

    def __init__(
        self,
        next: temporalio.worker.ActivityInboundInterceptor,
        root: KrokerTracingInterceptor,
    ) -> None:
        super().__init__(next)
        self.root = root

    async def execute_activity(self, input: temporalio.worker.ExecuteActivityInput) -> Any:
        info = temporalio.activity.info()
        raw_ctx = self.root._context_from_headers(input.headers)
        ctx, resolved = _sanitized_baggage_context(
            raw_ctx if raw_ctx is not None else Context(),
            default_run_id=info.workflow_id or None,
            merge_log_ctx=False,
        )
        attributes: dict[str, str] = {"temporalActivityID": info.activity_id}
        if info.workflow_id:
            attributes["temporalWorkflowID"] = info.workflow_id
        if info.workflow_run_id:
            attributes["temporalRunID"] = info.workflow_run_id
        attributes.update(_span_attrs_from_resolved(resolved))

        with self.root._start_as_current_span(
            f"RunActivity:{info.activity_type}",
            context=ctx,
            attributes=attributes,
            kind=SpanKind.SERVER,
        ):
            log_token = set_log_context(
                company_id=resolved["company_id"],
                project_id=resolved["project_id"],
                run_id=resolved["run_id"],
                principal=resolved["principal"],
            )
            try:
                return await super().execute_activity(input)
            finally:
                reset_log_context(log_token)


class KrokerTracingInterceptor(TracingInterceptor):
    """Temporal OpenTelemetry interceptor with Kroker correlation propagation and scrubbing."""

    def __init__(
        self,
        tracer: trace.Tracer | None = None,
        *,
        always_create_workflow_spans: bool = False,
    ) -> None:
        super().__init__(
            tracer=tracer or trace.get_tracer(__name__),
            always_create_workflow_spans=always_create_workflow_spans,
        )
        self.text_map_propagator = _composite_propagator()

    def intercept_activity(
        self, next: temporalio.worker.ActivityInboundInterceptor
    ) -> temporalio.worker.ActivityInboundInterceptor:
        return _KrokerTracingActivityInboundInterceptor(next, self)

    def _context_to_headers(
        self,
        headers: Mapping[str, temporalio.api.common.v1.Payload],
        context: Context | None = None,
    ) -> Mapping[str, temporalio.api.common.v1.Payload]:
        carrier: _CarrierDict = {}
        self.text_map_propagator.inject(carrier, context=context)
        if carrier:
            headers = {
                **headers,
                self.header_key: self.payload_converter.to_payloads([carrier])[0],
            }
        return headers

    @contextmanager
    def _start_as_current_span(
        self,
        name: str,
        *,
        attributes: Any,
        input_with_headers: _InputWithHeaders | None = None,
        input_with_ctx: _InputWithOperationContext | None = None,
        kind: SpanKind,
        context: Context | None = None,
    ) -> Iterator[None]:
        merged_attrs: dict[str, Any] = dict(attributes) if isinstance(attributes, Mapping) else {}
        if context is None:
            raw_wf_id = merged_attrs.get("temporalWorkflowID")
            default_run_id = raw_wf_id if isinstance(raw_wf_id, str) else None
            effective_ctx, resolved = _sanitized_baggage_context(
                otel_context.get_current(),
                default_run_id=default_run_id,
                merge_log_ctx=True,
            )
            for attr_name, val in _span_attrs_from_resolved(resolved).items():
                merged_attrs.setdefault(attr_name, val)
        else:
            effective_ctx = context

        token = otel_context.attach(effective_ctx)
        try:
            with self.tracer.start_as_current_span(
                name,
                attributes=merged_attrs,
                kind=kind,
                context=effective_ctx,
                record_exception=False,
                set_status_on_exception=False,
            ) as span:
                if input_with_headers is not None:
                    input_with_headers.headers = self._context_to_headers(
                        input_with_headers.headers
                    )
                if input_with_ctx is not None:
                    carrier: _CarrierDict = {}
                    self.text_map_propagator.inject(carrier)
                    merged = dict(input_with_ctx.ctx.headers)
                    merged.update({k.lower(): v for k, v in carrier.items()})
                    input_with_ctx.ctx = dataclasses.replace(input_with_ctx.ctx, headers=merged)
                try:
                    yield None
                except Exception as exc:
                    if (
                        not isinstance(exc, ApplicationError)
                        or exc.category != ApplicationErrorCategory.BENIGN
                    ):
                        _record_scrubbed_exception(span, exc)
                    raise
        finally:
            otel_context.detach(token)

    def _completed_workflow_span(self, params: _CompletedWorkflowSpanParams) -> _CarrierDict | None:
        if params.parent_missing and not self._always_create_workflow_spans:
            return None

        raw_ctx = self.text_map_propagator.extract(params.context, context=Context())
        ctx, resolved = _sanitized_baggage_context(raw_ctx, merge_log_ctx=False)

        links: Sequence[trace.Link] = []
        if params.link_context:
            link_span = trace.get_current_span(
                self.text_map_propagator.extract(params.link_context, context=Context())
            )
            if link_span is not trace.INVALID_SPAN:
                links = [trace.Link(link_span.get_span_context())]

        attrs = dict(params.attributes) if params.attributes else {}
        for attr_name, val in _span_attrs_from_resolved(resolved).items():
            attrs.setdefault(attr_name, val)

        span = self.tracer.start_span(
            params.name,
            ctx,
            attributes=attrs,
            links=links,
            start_time=params.time_ns,
            kind=params.kind,
        )
        ctx = trace.set_span_in_context(span, ctx)
        if params.exception is not None:
            _record_scrubbed_exception(span, params.exception)
        span.end(end_time=params.time_ns)

        carrier: _CarrierDict = {}
        self.text_map_propagator.inject(carrier, ctx)
        return carrier


def temporal_interceptors(
    tracer: trace.Tracer | None = None,
    *,
    always_create_workflow_spans: bool = False,
) -> list[KrokerTracingInterceptor]:
    """Return the Temporal interceptor list carrying OTel trace + Kroker correlation context."""
    return [
        KrokerTracingInterceptor(
            tracer=tracer,
            always_create_workflow_spans=always_create_workflow_spans,
        )
    ]


def resolve_metrics_bind(env: Mapping[str, str] | None = None) -> str | None:
    """Resolve ``KROKER_METRICS_ADDR`` (unset/blank/``'off'`` -> ``None``; else ``host:port``)."""
    source = os.environ if env is None else env
    raw = source.get(METRICS_ADDR_ENV)
    if raw is None:
        return None
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in raw):
        raise ValueError(f"{METRICS_ADDR_ENV} must not contain control characters: {raw!r}")
    trimmed = raw.strip()
    if not trimmed or trimmed.lower() == "off":
        return None
    if any(ch.isspace() for ch in trimmed) or "://" in trimmed or "/" in trimmed or "@" in trimmed:
        raise ValueError(f"{METRICS_ADDR_ENV} must be '<host>:<port>' or 'off', got {raw!r}")

    if trimmed.startswith("["):
        match = _IPV6_BIND_RE.fullmatch(trimmed)
        if match is None:
            raise ValueError(f"{METRICS_ADDR_ENV} must be '[<ipv6>]:<port>', got {raw!r}")
        host_part, port_str = match.group(1), match.group(2)
        try:
            ipaddress.IPv6Address(host_part)
        except ValueError as exc:
            raise ValueError(f"{METRICS_ADDR_ENV} has invalid IPv6 host in {raw!r}") from exc
        host_out = f"[{host_part}]"
    else:
        if trimmed.count(":") != 1:
            raise ValueError(f"{METRICS_ADDR_ENV} must be '<host>:<port>', got {raw!r}")
        host_part, port_str = trimmed.split(":", 1)
        if not host_part or not _HOST_RE.fullmatch(host_part):
            raise ValueError(f"{METRICS_ADDR_ENV} has invalid host in {raw!r}")
        if not _ASCII_DIGITS_RE.fullmatch(port_str):
            raise ValueError(f"{METRICS_ADDR_ENV} has invalid port in {raw!r}")
        host_out = host_part

    port = int(port_str)
    if port < 0 or port > 65535:
        raise ValueError(f"{METRICS_ADDR_ENV} port must be in 0..65535, got {raw!r}")
    return f"{host_out}:{port}"


def build_worker_runtime(
    metrics_bind: str | None,
    *,
    global_tags: Mapping[str, str] | None = None,
) -> Runtime | None:
    """Construct a Temporal Core ``Runtime`` serving Prometheus ``/metrics`` when enabled."""
    if metrics_bind is None:
        return None
    normalized = resolve_metrics_bind({METRICS_ADDR_ENV: metrics_bind})
    if normalized is None:
        return None
    try:
        return Runtime(
            telemetry=TelemetryConfig(
                metrics=PrometheusConfig(
                    bind_address=normalized,
                    counters_total_suffix=True,
                    unit_suffix=True,
                    durations_as_seconds=True,
                ),
                global_tags=dict(global_tags or {}),
            )
        )
    except Exception as exc:  # noqa: BLE001 -- translate Rust core bind failure cleanly
        raise ValueError(
            f"failed to bind Prometheus metrics address {normalized!r}: {exc}"
        ) from exc
