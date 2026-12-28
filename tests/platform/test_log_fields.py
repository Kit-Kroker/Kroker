"""027 T115 (FR-PLT-019): JSON logs, correlation fields, OTel request context, /metrics.

Round A (qa-happy), RED-first. ``sdlc.observability.logging`` and ``.tracing`` do not exist yet,
so every test reaches them through ``_mod`` and fails there or at its first missing name. Global
OTel state is swapped by ``otel_globals`` and restored; local providers are never registered
globally. The ``temporal`` test runs one dev server and one Prometheus socket on a free port.
"""

# fmt: off
from __future__ import annotations

import ast
import asyncio
import dataclasses
import importlib
import io
import json
import logging
import re
import socket
import tomllib
import urllib.request
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from opentelemetry import context as otel_context
from opentelemetry import propagate, trace
from opentelemetry.baggage.propagation import W3CBaggagePropagator
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.util._once import Once
from pydantic import BaseModel
from temporalio import activity, workflow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner, Worker

ROOT = Path(__file__).resolve().parents[2]
LOG, TRACE = "sdlc.observability.logging", "sdlc.observability.tracing"
TRACEPARENT = "00-" + "ab" * 16 + "-" + "cd" * 8 + "-01"
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$")
CLASS_A = ["prompt", "systemPrompt", "diff", "git_diff", "source_code", "artifact_bytes",
           "transcript", "stdout", "memory_text", "password", "access.token", "api-key", "jwt",
           "cookie", "authorization", "private_key", "body", "completion", "tool_stderr"]
SAFE = ["token_count", "input_tokens", "prompt_tokens", "diff_lines", "diff_bytes", "artifact_id",
        "artifact_count", "secret_name", "secret_ref", "session_id", "run_id"]
SCRUB = [  # (input, the raw secret that must not survive, the marker when one is set)
    ("-----BEGIN RSA PRIVATE KEY-----\nMIIBOgIBAAJB\n-----END RSA PRIVATE KEY-----",
     "MIIBOgIBAAJB", "[REDACTED_PRIVATE_KEY]"),
    ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-old\n+NEWLINE-MARK",
     "NEWLINE-MARK", "[REDACTED_DIFF]"),
    ("token ghp_" + "a" * 36, "ghp_", "[REDACTED_TOKEN]"),
    ("xoxb-1234567890-abcdefghij", "xoxb-1234567890", "[REDACTED_TOKEN]"),
    ("key sk-ant-api03-" + "Z" * 30, "sk-ant-api03", "[REDACTED_API_KEY]"),
    ("AKIA" + "ABCDEFGHIJKLMNOP", "AKIA", "[REDACTED_AWS_KEY]"),
    ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVP-mB92K27uhbUJU1p1r",
     "eyJhbGci", "[REDACTED_JWT]"),
    ("Authorization: Bearer abcdef123456", "abcdef123456", None),
    ("cookie: session=zzz9876; other=1", "zzz9876", None),
    ("postgres://admin:hunter2@db.internal:5432/x", "hunter2", None),
]
_OBS = logging.getLogger("kroker.test.obs")
_RETRY = {"start_to_close_timeout": timedelta(seconds=30)}


def _mod(name: str) -> Any:
    return importlib.import_module(name)


def _record(msg: str, args: tuple[Any, ...] = (), *, level: int = logging.INFO,
            exc_info: Any = None, **extra: Any) -> logging.LogRecord:
    rec = logging.LogRecord("kroker.test", level, __file__, 1, msg, args, exc_info)
    rec.__dict__.update(extra)
    return rec


def _fmt(rec: logging.LogRecord) -> dict[str, Any]:
    line = _mod(LOG).KrokerJsonFormatter().format(rec)
    assert "\n" not in line
    return json.loads(line)


def _free_bind() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{s.getsockname()[1]}"


def _local_tracer() -> tuple[TracerProvider, InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


def _processors(provider: Any) -> list[str]:
    return [type(p).__name__ for p in provider._active_span_processor._span_processors]


@pytest.fixture
def otel_globals(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The global TracerProvider and textmap propagator, restored when the test ends."""
    monkeypatch.setattr(trace, "_TRACER_PROVIDER_SET_ONCE", Once())
    monkeypatch.setattr(trace, "_TRACER_PROVIDER", None)
    monkeypatch.setattr(propagate, "_HTTP_TEXT_FORMAT", propagate._HTTP_TEXT_FORMAT)
    yield


@pytest.fixture
def root_logger(monkeypatch: pytest.MonkeyPatch) -> Iterator[logging.Logger]:
    root = logging.getLogger()
    monkeypatch.setattr(root, "handlers", list(root.handlers))
    monkeypatch.setattr(root, "level", root.level)
    yield root


class _Color(Enum):
    RED = "red"


class _Model(BaseModel):
    prompt_tokens: int = 7
    diff: str = "MODEL-MARK"


@dataclasses.dataclass
class _Row:
    stdout: str
    run_id: str


# ------------------------------------------------------- env, identifiers, principal

def test_constants_and_env_resolution() -> None:
    m = _mod(LOG)
    assert (m.LOG_FORMAT_ENV, m.LOG_LEVEL_ENV) == ("KROKER_LOG_FORMAT", "LOG_LEVEL")
    assert m.CORRELATION_FIELDS == ("company_id", "project_id", "run_id", "principal")
    assert (m.MAX_LOG_FIELD_CHARS, m.MAX_CORRELATION_ID_CHARS) == (2048, 128)
    assert m.resolve_log_format({}) == "json"
    assert m.resolve_log_format({"KROKER_LOG_FORMAT": " TEXT "}) == "text"
    assert m.resolve_log_level({}) == logging.INFO
    assert m.resolve_log_level({"LOG_LEVEL": "WARN"}) == logging.WARNING
    assert m.resolve_log_level({"LOG_LEVEL": "13"}) == 13
    for bad in ["xml", "1"]:
        with pytest.raises(ValueError, match="KROKER_LOG_FORMAT"):
            m.resolve_log_format({"KROKER_LOG_FORMAT": bad})
    for bad in ["loud", "-1", "1.5"]:
        with pytest.raises(ValueError, match="LOG_LEVEL"):
            m.resolve_log_level({"LOG_LEVEL": bad})


def test_identifiers_and_principal_normalize_or_refuse() -> None:
    m = _mod(LOG)
    assert m.sanitize_correlation_id(None) is None and m.sanitize_correlation_id(" ") is None
    assert m.sanitize_correlation_id("  run_1 ") == "run_1"
    for bad in ["a b", "a\nb", "a\tb", "a\x00b", "x" * 129, "sk-ant-api03-" + "Q" * 30]:
        with pytest.raises(ValueError):
            m.sanitize_correlation_id(bad)
    assert m.normalize_principal(None) == (None, None)
    assert m.normalize_principal("  ") == (None, None)
    assert m.normalize_principal("usr_1") == ("usr_1", None)
    assert m.normalize_principal(SimpleNamespace(id="ses_9", kind="agent_session")) == (
        "ses_9", "agent_session")
    assert m.normalize_principal(SimpleNamespace(id="usr_2")) == ("usr_2", None)


# ------------------------------------------------------------- correlation context

def test_bind_log_context_nests_inherits_clears_and_restores() -> None:
    m = _mod(LOG)
    assert m.current_log_context() == m.LogContext()
    with m.bind_log_context(company_id="co_1", project_id="pr_1", run_id="run_1",
                            principal="usr_1"):
        with m.bind_log_context(run_id="run_2"):
            ctx = m.current_log_context()
            assert (ctx.company_id, ctx.run_id, ctx.principal) == ("co_1", "run_2", "usr_1")
            with m.bind_log_context(project_id=None):
                assert m.current_log_context().project_id is None
            assert m.current_log_context().project_id == "pr_1"
        assert m.current_log_context().run_id == "run_1"
    assert m.current_log_context() == m.LogContext()
    with m.bind_log_context(principal=SimpleNamespace(id="ses_9", kind="agent_session")):
        assert (m.current_log_context().principal_kind) == "agent_session"
    with pytest.raises(ValueError):
        with m.bind_log_context(principal="sk-ant-api03-" + "Q" * 30):
            pass


@pytest.mark.asyncio
async def test_bind_is_task_local_and_set_reset_restores_prior_context() -> None:
    m = _mod(LOG)
    seen: dict[str, str | None] = {}

    async def one(name: str) -> None:
        with m.bind_log_context(run_id=name):
            await asyncio.sleep(0)
            seen[name] = m.current_log_context().run_id

    await asyncio.gather(one("run_a"), one("run_b"))
    assert seen == {"run_a": "run_a", "run_b": "run_b"}
    token = m.set_log_context(company_id="co_2")
    assert m.current_log_context().company_id == "co_2"
    m.reset_log_context(token)
    assert m.current_log_context().company_id is None


# -------------------------------------------------------- class-A and scrubbing

def test_class_a_keys_refused_and_safe_metadata_allowed() -> None:
    m = _mod(LOG)
    assert [k for k in CLASS_A if not m.is_class_a_key(k)] == []
    assert [k for k in SAFE if m.is_class_a_key(k)] == []


def test_sanitize_log_extra_strips_class_a_recursively_and_keeps_metadata() -> None:
    loop: dict[str, Any] = {"name": "x"}
    loop["self"] = loop
    extra = {
        "prompt": "SECRET-PROMPT", "token_count": 12, "run_id": "run_1",
        "nested": {"diff": "DIFF-MARK", "keep": "ok", "api_key": "KEY-MARK"},
        "items": [{"secret": "S3-MARK"}, {"ok": 1}],
        "model": _Model(), "row": _Row(stdout="STDOUT-MARK", run_id="run_9"),
        "blob": b"BLOB-MARK", "loop": loop,
        "p": Path("/tmp/x"), "at": datetime(2026, 12, 14, tzinfo=UTC), "e": _Color.RED,
    }
    out, redacted = _mod(LOG).sanitize_log_extra(extra)
    dumped = json.dumps(out, default=str)
    for mark in ["SECRET-PROMPT", "DIFF-MARK", "KEY-MARK", "S3-MARK", "MODEL-MARK",
                 "STDOUT-MARK", "BLOB-MARK"]:
        assert mark not in dumped, mark
    assert out["token_count"] == 12 and out["run_id"] == "run_1" and out["nested"]["keep"] == "ok"
    assert out["model"]["prompt_tokens"] == 7 and out["row"]["run_id"] == "run_9"
    assert out["loop"]["self"] == "[CIRCULAR]" and out["e"] == "red"
    assert {"prompt", "nested.diff", "nested.api_key", "items[0].secret", "model.diff",
            "row.stdout", "blob"} <= set(redacted)
    assert "token_count" not in redacted and redacted == sorted(redacted)


@pytest.mark.parametrize(("text", "core", "marker"), SCRUB)
def test_scrub_log_text_removes_each_secret_shape(text: str, core: str, marker: str | None) -> None:
    out = _mod(LOG).scrub_log_text(text)
    assert core not in out
    if marker is not None:
        assert marker in out
    long = _mod(LOG).scrub_log_text("x" * 5000)
    assert long.endswith("...[truncated]") and len(long) <= 2048 + len("...[truncated]")


# --------------------------------------------------------- formatter and configuration

def test_json_formatter_schema_correlation_and_active_span_ids() -> None:
    m = _mod(LOG)
    with m.bind_log_context(company_id="co_1", project_id="pr_1", run_id="run_1",
                            principal=SimpleNamespace(id="ses_9", kind="agent_session")):
        out = _fmt(_record("ran %s", ("step",)))
    required = {"timestamp", "level", "logger", "message", "company_id", "project_id", "run_id",
                "principal", "principal_kind", "trace_id", "span_id"}
    assert required <= set(out) and TS_RE.match(out["timestamp"]) and out["level"] == "INFO"
    assert out["logger"] == "kroker.test" and out["message"] == "ran step"
    assert (out["company_id"], out["run_id"], out["principal"]) == ("co_1", "run_1", "ses_9")
    assert out["principal_kind"] == "agent_session"
    assert out["trace_id"] is None and out["span_id"] is None and "redacted_fields" not in out
    provider, _ = _local_tracer()
    with provider.get_tracer("t").start_as_current_span("work") as span:
        ctx = span.get_span_context()
        inside = _fmt(_record("inside"))
    assert inside["trace_id"] == format(ctx.trace_id, "032x")
    assert inside["span_id"] == format(ctx.span_id, "016x")


def test_json_formatter_reserved_keys_error_scrubbing_and_hostile_input() -> None:
    exc = RuntimeError("boom ghp_" + "b" * 36)
    out = _fmt(_record("hi", level=logging.ERROR, exc_info=(RuntimeError, exc, None),
                       message="forged", timestamp="fake", prompt="SECRET-PROMPT", stage="plan"))
    assert out["message"] == "hi" and out["timestamp"] != "fake"
    assert out["error_type"] == "RuntimeError" and "ghp_" not in out["error"]
    assert "[REDACTED_TOKEN]" in out["error"] and out["stage"] == "plan"
    assert "prompt" not in out and out["redacted_fields"] == ["prompt"]
    assert "SECRET-PROMPT" not in json.dumps(out)
    loop: dict[str, Any] = {}
    loop["me"] = loop
    hostile = _fmt(_record("bad %d", ("not-int",), cyc=loop, weird=object()))
    assert isinstance(hostile["message"], str) and hostile["cyc"]["me"] == "[CIRCULAR]"


def test_configure_logging_text_then_json_is_idempotent_and_keeps_caplog(
    root_logger: logging.Logger, caplog: pytest.LogCaptureFixture,
) -> None:
    m = _mod(LOG)
    buf, buf2 = io.StringIO(), io.StringIO()
    m.configure_logging(log_format="text", stream=buf, env={"LOG_LEVEL": "INFO"})
    m.configure_logging(log_format="text", stream=buf, env={"LOG_LEVEL": "INFO"})
    assert len([h for h in root_logger.handlers if getattr(h, "stream", None) is buf]) == 1
    logging.getLogger("kroker.test").warning("hello %s", "there")
    assert "hello there" in buf.getvalue() and not buf.getvalue().lstrip().startswith("{")
    m.configure_logging(log_format="json", stream=buf2, env={"LOG_LEVEL": "ERROR"})
    assert root_logger.level == logging.ERROR
    logging.getLogger("kroker.test").error("as json")
    assert json.loads(buf2.getvalue().strip().splitlines()[-1])["message"] == "as json"
    assert [h for h in root_logger.handlers if getattr(h, "stream", None) is buf] == []
    assert "as json" in caplog.messages


# ---------------------------------------------------------------- request context

def test_extract_inject_round_trip_and_request_context_binds_and_stamps_spans() -> None:
    t, m = _mod(TRACE), _mod(LOG)
    ctx = t.extract_request_context({"Traceparent": TRACEPARENT,
                                     "baggage": "company_id=co_1,run_id=run_7"})
    token = otel_context.attach(ctx)
    try:
        headers = t.inject_request_context({})
    finally:
        otel_context.detach(token)
    assert headers["traceparent"].startswith("00-" + "ab" * 16)
    assert "company_id=co_1" in headers["baggage"]
    provider, exporter = _local_tracer()
    headers = {"traceparent": TRACEPARENT, "baggage": "company_id=co_1,project_id=pr_1"}
    with t.request_context(headers, run_id="run_7", principal="usr_1", span_name="POST /runs",
                           tracer=provider.get_tracer("api")):
        ctx = m.current_log_context()
        assert (ctx.company_id, ctx.project_id, ctx.run_id, ctx.principal) == (
            "co_1", "pr_1", "run_7", "usr_1")
        inside = _fmt(_record("in request"))
    assert inside["trace_id"] == "ab" * 16 and inside["run_id"] == "run_7"
    assert m.current_log_context() == m.LogContext()
    [done] = exporter.get_finished_spans()
    assert done.name == "POST /runs" and done.kind == SpanKind.SERVER
    assert done.attributes["kroker.run_id"] == "run_7"
    assert done.attributes["kroker.company_id"] == "co_1"
    with t.request_context({"baggage": "company_id=sk-ant-api03-" + "Q" * 30}):
        assert m.current_log_context().company_id is None


# -------------------------------------------------------- configure_tracing and Logfire

def test_configure_tracing_keeps_existing_provider_and_builds_or_exports_per_env(
    otel_globals: None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    t = _mod(TRACE)
    existing, _ = _local_tracer()
    trace.set_tracer_provider(existing)  # stands in for a provider Logfire already installed
    assert t.configure_tracing(env={}) is existing
    assert t.configure_tracing(env={}) is existing
    assert _processors(existing).count("CorrelationSpanProcessor") == 1
    existing.shutdown()
    for key in ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "OTEL_EXPORTER_OTLP_ENDPOINT"]:
        monkeypatch.setattr(trace, "_TRACER_PROVIDER", None)
        monkeypatch.setattr(trace, "_TRACER_PROVIDER_SET_ONCE", Once())
        monkeypatch.setenv(key, "http://127.0.0.1:9/v1/traces")
        provider = t.configure_tracing()  # env read at call time, not at import
        assert "BatchSpanProcessor" in _processors(provider)
        provider.shutdown()
        monkeypatch.delenv(key)
    monkeypatch.setattr(trace, "_TRACER_PROVIDER", None)
    monkeypatch.setattr(trace, "_TRACER_PROVIDER_SET_ONCE", Once())
    plain = t.configure_tracing(service_name="kroker-worker", env={})
    assert trace.get_tracer_provider() is plain
    assert plain.resource.attributes["service.name"] == "kroker-worker"
    assert "CorrelationSpanProcessor" in _processors(plain)
    assert "BatchSpanProcessor" not in _processors(plain)
    composite = propagate.get_global_textmap()
    assert {type(p) for p in composite._propagators} == {
        TraceContextTextMapPropagator, W3CBaggagePropagator}
    plain.shutdown()


# ------------------------------------------------------------------- Prometheus

def test_resolve_metrics_bind_disabled_normalized_or_refused() -> None:
    t = _mod(TRACE)
    for raw in [None, "", "   ", "off", "OFF"]:
        env = {} if raw is None else {"KROKER_METRICS_ADDR": raw}
        assert t.resolve_metrics_bind(env) is None
    for raw, want in [("0.0.0.0:9464", "0.0.0.0:9464"), ("localhost:9464", "localhost:9464"),
                      ("[::1]:9464", "[::1]:9464"), ("127.0.0.1:0", "127.0.0.1:0")]:
        assert t.resolve_metrics_bind({"KROKER_METRICS_ADDR": raw}) == want
    for bad in ["9464", "http://0.0.0.0:9464", ":9464", "0.0.0.0:http", "0.0.0.0:70000",
                "0.0.0.0:-1", "a b:9464", "[::1]9464"]:
        with pytest.raises(ValueError, match="KROKER_METRICS_ADDR"):
            t.resolve_metrics_bind({"KROKER_METRICS_ADDR": bad})
    assert t.build_worker_runtime(None) is None


def test_build_worker_runtime_serves_prometheus_text_on_metrics() -> None:
    bind = _free_bind()
    runtime = _mod(TRACE).build_worker_runtime(bind, global_tags={"pool": "test"})
    assert runtime is not None
    try:
        with urllib.request.urlopen(f"http://{bind}/metrics", timeout=5) as resp:
            assert resp.status == 200 and "version=0.0.4" in resp.headers["Content-Type"]
    finally:
        del runtime  # Temporal's Runtime has no close(); dropping it releases the listener


# ------------------------------------------------------------------ worker wiring

@pytest.fixture
def boot(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """worker.main() with Client.connect, boot checks, workers and janitor stubbed out."""
    worker, logfire = _mod("sdlc.worker"), _mod("sdlc.observability.logfire_setup")
    for var in ("KROKER_METRICS_ADDR", "KROKER_LOG_FORMAT", "LOG_LEVEL", "KROKER_LIGHT_QUEUE",
                "KROKER_WORKER_POOL", "KROKER_HARNESS_QUEUE"):
        monkeypatch.delenv(var, raising=False)
    calls = SimpleNamespace(order=[], connect=[])

    async def connect(*_a: Any, **kw: Any) -> object:
        calls.order.append("connect")
        calls.connect.append(kw)
        return object()

    async def janitor(_client: Any) -> None:
        return None

    def stub(label: str) -> Any:
        def fn(*_a: Any, **_k: Any) -> Any:
            calls.order.append(label)
            return False if label == "logfire" else None
        return fn

    monkeypatch.setattr(worker.Client, "connect", connect)
    monkeypatch.setattr(logfire, "configure", stub("logfire"))
    for name in ("validate_registry", "load_registry", "validate_crew_clis",
                 "check_harness_versions", "graph_boot_problems"):
        monkeypatch.setattr(worker, name, stub(name))
    async def serve_nothing(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(worker, "_serve_process", serve_nothing)
    monkeypatch.setattr(worker, "worktree_janitor", janitor)
    for mod_name, name, label in ((LOG, "configure_logging", "logging"),
                                  (TRACE, "configure_tracing", "tracing")):
        monkeypatch.setattr(_mod(mod_name), name, stub(label))
        if hasattr(worker, name):
            monkeypatch.setattr(worker, name, stub(label))
    return calls


@pytest.mark.parametrize(("var", "val"), [
    ("KROKER_METRICS_ADDR", "http://0.0.0.0:9464"), ("KROKER_LOG_FORMAT", "xml"),
    ("LOG_LEVEL", "loud")])
def test_main_refuses_bad_observability_env_before_connecting(
    boot: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, var: str, val: str,
) -> None:
    monkeypatch.setenv(var, val)
    with pytest.raises(SystemExit, match=var):
        asyncio.run(_mod("sdlc.worker").main())
    assert boot.connect == [] and boot.order == []


def test_main_orders_logging_logfire_tracing_then_connect_and_binds_runtime_only_when_set(
    boot: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    asyncio.run(_mod("sdlc.worker").main())
    order = boot.order
    assert order.index("logging") < order.index("logfire") < order.index("tracing")
    assert order.index("tracing") < order.index("connect")
    assert boot.connect[0].get("interceptors") and boot.connect[0].get("runtime") is None
    monkeypatch.setenv("KROKER_METRICS_ADDR", _free_bind())
    boot.connect.clear()
    asyncio.run(_mod("sdlc.worker").main())
    assert boot.connect[0]["runtime"] is not None
    boot.connect.clear()  # release the Prometheus runtime reference


def test_worker_has_no_import_time_basicconfig() -> None:
    tree = ast.parse((ROOT / "src" / "sdlc" / "worker.py").read_text(encoding="utf-8"))
    calls = [ast.unparse(n.value.func) for n in tree.body
             if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)]
    assert "logging.basicConfig" not in calls


def test_core_otel_deps_pinned_and_no_structlog_or_prometheus_client() -> None:
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    deps = deps["dependencies"]
    for pin in ("opentelemetry-api==1.44.0", "opentelemetry-sdk==1.44.0",
                "opentelemetry-exporter-otlp-proto-http==1.44.0"):
        assert pin in deps
    names = {re.split(r"[<>=!~\[ ;]", d, maxsplit=1)[0].lower() for d in deps}
    assert not names & {"structlog", "prometheus-client", "prometheus_client"}


# ------------------------------------------- live: request to Temporal to replay

@activity.defn(name="obs_async")
async def obs_async(tag: str) -> str:
    _OBS.info("async %s", tag, extra={"prompt": "SECRET-PROMPT"})
    return tag


@activity.defn(name="obs_sync")
def obs_sync(tag: str) -> str:
    _OBS.info("sync %s", tag)
    return tag


@activity.defn(name="obs_child")
async def obs_child(tag: str) -> str:
    _OBS.info("child %s", tag)
    return tag


@workflow.defn(name="ObsChild")
class ObsChild:
    @workflow.run
    async def run(self, tag: str) -> str:
        return await workflow.execute_activity(obs_child, tag, **_RETRY)


@workflow.defn(name="ObsParent")
class ObsParent:
    @workflow.run
    async def run(self, tag: str) -> str:
        a = await workflow.execute_activity(obs_async, tag, **_RETRY)
        s = await workflow.execute_activity(obs_sync, tag, **_RETRY)
        c = await workflow.execute_child_workflow(
            ObsChild.run, tag, id=f"{workflow.info().workflow_id}-child")
        return ",".join([a, s, c])


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_request_to_temporal_logs_spans_metrics_and_replay(otel_globals: None) -> None:
    t, fmt_mod = _mod(TRACE), _mod(LOG)
    provider, spans = _local_tracer()
    tracer = provider.get_tracer("kroker.test")
    interceptors = t.temporal_interceptors(tracer=tracer)
    bind = _free_bind()
    runtime = t.build_worker_runtime(bind)
    sink = io.StringIO()
    handler = logging.StreamHandler(sink)
    handler.setFormatter(fmt_mod.KrokerJsonFormatter())
    _OBS.addHandler(handler)
    _OBS.setLevel(logging.INFO)
    executor = ThreadPoolExecutor(max_workers=2)
    wf_id = f"t115-{uuid.uuid4().hex[:10]}"
    queue = f"t115-q-{uuid.uuid4().hex[:8]}"
    try:
        async with await WorkflowEnvironment.start_local(
            runtime=runtime, interceptors=interceptors
        ) as env:
            client = env.client
            async with Worker(client, task_queue=queue, workflows=[ObsParent, ObsChild],
                              activities=[obs_async, obs_sync, obs_child],
                              activity_executor=executor,
                              workflow_runner=UnsandboxedWorkflowRunner()):
                with t.request_context(
                    None, company_id="co_1", project_id="pr_1", run_id="run_t115",
                    principal="usr_1", span_name="POST /runs", tracer=tracer,
                ) as req:
                    handle = await client.start_workflow(ObsParent.run, "go", id=wf_id,
                                                         task_queue=queue)
                    assert await handle.result() == "go,go,go"
                trace_id = req.get_span_context().trace_id
            history = await handle.fetch_history()
            replayer = Replayer(workflows=[ObsParent, ObsChild],
                                workflow_runner=UnsandboxedWorkflowRunner(),
                                interceptors=interceptors)
            await replayer.replay_workflow(history)
            with urllib.request.urlopen(f"http://{bind}/metrics", timeout=5) as resp:
                assert resp.status == 200 and "version=0.0.4" in resp.headers["Content-Type"]
    finally:
        _OBS.removeHandler(handler)
        executor.shutdown(wait=True)
        del runtime

    start = history.events[0].workflow_execution_started_event_attributes
    assert b"traceparent" in start.header.fields["_tracer-data"].data
    text = sink.getvalue()
    assert "SECRET-PROMPT" not in text
    logs = {json.loads(line)["message"].split()[0]: json.loads(line)
            for line in text.splitlines()}
    assert set(logs) == {"async", "sync", "child"}
    for rec in logs.values():
        assert (rec["company_id"], rec["project_id"], rec["run_id"], rec["principal"]) == (
            "co_1", "pr_1", "run_t115", "usr_1")
        assert rec["trace_id"] == format(trace_id, "032x") and rec["span_id"]
    done = {s.name: s for s in spans.get_finished_spans()}
    for name in ("RunActivity:obs_async", "RunActivity:obs_sync", "RunActivity:obs_child"):
        assert name in done and done[name].context.trace_id == trace_id
        assert done[name].attributes["kroker.company_id"] == "co_1"
# fmt: on


# ====================================================== Round B (qa-chaos): attacks
# fmt: off
import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from types import MappingProxyType  # noqa: E402

from opentelemetry import baggage  # noqa: E402
from opentelemetry.trace import StatusCode  # noqa: E402
from temporalio.client import Client, WorkflowFailureError  # noqa: E402
from temporalio.common import RetryPolicy  # noqa: E402

GH = "ghp_" + "CANARY" * 6
JWT = "eyJ" + "a" * 12 + ".eyJ" + "b" * 12 + "." + "c" * 12
ATTACK_KEYS = """SystemPrompt USER-PROMPT file.content BrainBody GitDiff RawStdout SessionEvents
    X-API-KEY Set-Cookie AccessToken PrivateKey BearerToken SecretValue DocumentBody RequestBody
    ResponseBody RecallItems ModelOutput LlmInput LLMInput TestOutput FileContents Messages
    repair_system_prompt judge.completion worktree-diff gh_token db_password webhook_secret
    anthropic-api-key session.transcript qa_raw_stderr Signing.Key PASSPHRASE""".split()
SAFE_VARIANTS = """totalTokens CachedTokens max-tokens completion.tokens artifactIds Secret-Ref
    session.id SystemPromptTokens prompt-length GitDiffBytes PatchCount BodySize""".split()
CANARY_DIFF = "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-old\n+DIFF-CANARY"
SMUGGLE = [  # (text, what must not survive)
    (f"saw {GH} here", "CANARY"), ("gho_" + "B" * 36, "gho_"), ("ghs_" + "C" * 36, "ghs_"),
    ("github_pat_" + "D" * 40, "DDDD"), ("sk-proj-" + "E" * 30, "EEEE"),
    (f"auth={JWT}", "bbbb"), ("Proxy: Basic dXNlcjpDQU5BUlk=", "dXNlcjpD"),
    ("api_key = QQQQcanary", "QQQQ"), ("API-KEY: QQQQcanary", "QQQQ"),
    ("Set-Cookie: sid=QQQQcanary", "QQQQ"), ("redis://:QQQQcanary@cache:6379/0", "QQQQ"),
    (f"the change was:\n{CANARY_DIFF}", "DIFF-CANARY"),
    (CANARY_DIFF.replace("\n", "\r\n"), "DIFF-CANARY"),
    ("--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+DIFF-CANARY", "DIFF-CANARY"),
    ("-----BEGIN OPENSSH PRIVATE KEY-----\nQQQQcanary\n-----END OPENSSH PRIVATE KEY-----", "QQQQ"),
]

class _Unprintable:
    def __str__(self) -> str:
        raise RuntimeError("no str")
    __repr__ = __str__
class _Leaky:
    def __repr__(self) -> str:
        return f"Leaky(token={GH})"
class _Envelope(BaseModel):
    items: list[dict[str, Any]]

def test_b_class_a_key_variants_are_refused_and_metadata_variants_kept() -> None:
    m = _mod(LOG)
    assert [k for k in ATTACK_KEYS if not m.is_class_a_key(k)] == []
    assert [k for k in SAFE_VARIANTS if m.is_class_a_key(k)] == []
    out, redacted = m.sanitize_log_extra({k: "VALUE-CANARY" for k in ATTACK_KEYS})
    assert "VALUE-CANARY" not in json.dumps(out) and set(redacted) == set(ATTACK_KEYS)

def test_b_deep_mixed_nesting_and_blobs_never_surface() -> None:
    item = {"SystemPrompt": "M1-MARK", "ok": ("t", [{"GitDiff": "M2-MARK"}])}
    deep = _Envelope(items=[item, {"row": _Row(stdout="M6-MARK", run_id=f"n {GH}")}])
    extra = {"a": [({"b": deep},)], "set": {f"s {GH}"}, "frozen": frozenset({GH}),
             "proxy": MappingProxyType({"prompt": "M3-MARK"}), "ba": bytearray(b"M4-MARK"),
             "mv": [memoryview(b"M5-MARK")], "obj": _Leaky(), "exc": ValueError(GH),
             "keys": {7: "seven", (1, 2): "pair"}}
    out, redacted = _mod(LOG).sanitize_log_extra(extra)
    dumped = json.dumps(out, allow_nan=False)  # strictly JSON: no default= crutch
    for mark in [*"M1-MARK M2-MARK M3-MARK M4-MARK M5-MARK M6-MARK CANARY".split(), "77, 52"]:
        assert mark not in dumped, mark
    assert {"proxy.prompt", "ba", "mv[0]"} <= set(redacted)

def test_b_shared_objects_are_not_circular_and_loops_and_depth_end() -> None:
    shared: dict[str, Any] = {"keep": "ok"}
    out, _ = _mod(LOG).sanitize_log_extra({"a": shared, "b": shared, "l": [shared, shared]})
    assert out["a"] == out["b"] == {"keep": "ok"} and out["l"] == [{"keep": "ok"}] * 2
    ring: list[Any] = []
    ring.append(ring)
    deep: Any = {"prompt": "DEEP-CANARY"}
    for _ in range(5000):
        deep = [deep]
    line = _mod(LOG).KrokerJsonFormatter().format(_record("x", ring=ring, deep=deep))
    assert "DEEP-CANARY" not in line and "[CIRCULAR]" in line

@pytest.mark.parametrize(("text", "core"), SMUGGLE, ids=range(len(SMUGGLE)))
def test_b_smuggled_secret_is_scrubbed_in_every_position(text: str, core: str) -> None:
    exc = RuntimeError(text)
    exc.__cause__ = ValueError(text)
    rec = _record("got %s", (text,), exc_info=(RuntimeError, exc, None), stage=text,
                  note={"run_note": [text]}, worker_name=text)
    rec.exc_text, rec.stack_info = text, text  # what another handler may have cached
    line = _mod(LOG).KrokerJsonFormatter().format(rec)
    assert core not in line and core not in _fmt(_record(text))["message"]

def test_b_truncation_scrubs_first_and_keeps_the_boundary() -> None:
    m = _mod(LOG)
    for pad in (2040, 2044, 2047):
        assert "ghp_" not in m.scrub_log_text("x" * pad + " " + GH)
    assert m.scrub_log_text("y" * 2048) == "y" * 2048
    assert m.scrub_log_text("y" * 2049) == "y" * 2048 + "...[truncated]"
    assert m.scrub_log_text("abcdef", max_chars=3) == "abc...[truncated]"
    big = _fmt(_record("z" * 9000, note="n" * 9000))
    assert max(len(big["message"]), len(big["note"])) <= 2048 + len("...[truncated]")

def test_b_hostile_extra_cannot_forge_reserved_or_correlation_fields() -> None:
    m = _mod(LOG)
    forged = {"level": "DEBUG", "logger": "evil", "trace_id": "f" * 32, "span_id": "f" * 16,
              "redacted_fields": ["nothing-was-hidden"], "timestamp": "never"}
    with m.bind_log_context(company_id="co_1", run_id="run_1", principal="usr_1"):
        rec = _record("m")
        rec.__dict__.update(forged)  # _record has its own level argument
        out = _fmt(rec)
        assert (out["level"], out["logger"], out["trace_id"], out["span_id"]) == (
            "INFO", "kroker.test", None, None)
        assert "redacted_fields" not in out and TS_RE.match(out["timestamp"])
        rec.__dict__["prompt"] = "p"
        assert _fmt(rec)["redacted_fields"] == ["prompt"]
        for bad in ["evil\n{}", GH, "x" * 129, None, {"prompt": "P-CANARY"}, _Unprintable()]:
            out = _fmt(_record("m", run_id=bad, company_id=bad, principal=bad))
            assert (out["company_id"], out["run_id"], out["principal"]) == (
                "co_1", "run_1", "usr_1"), repr(type(bad))
            assert "CANARY" not in json.dumps(out)

def test_b_formatter_output_is_strict_single_line_json_for_any_input() -> None:
    bad_exc = type("Odd", (Exception,), {"__str__": _Unprintable.__str__})()
    records = [_record("nan", ratio=float("nan"), high=float("inf"), low=[float("-inf")]),
        _record("split\u2028here\u2029and\x0bhere\r\n", note="a\u2028b\x85c"),
        _record(_Unprintable()), _record("v %s", (_Unprintable(),)), _record("%(x)s", ({"y": 1},)),
        _record("bad", weird=_Unprintable(), ident=uuid.uuid4(), huge=10**400, s="\ud800"),
        _record("boom", exc_info=(type(bad_exc), bad_exc, None)),
        _record("none", exc_info=(None, None, None)), _record(None),  # type: ignore[arg-type]
    ]
    for rec in records:
        line = _mod(LOG).KrokerJsonFormatter().format(rec)
        line.encode("utf-8")
        assert len(line.splitlines()) == 1, rec.msg
        json.loads(line, parse_constant=pytest.fail)  # NaN is not JSON

BAD_IDS = ["run\r\nX-Evil: 1", "a b", "a\x00b", "a\u2028b", "a\x1b[31m", "a\x7fb", "a\u00a0b",
           "x" * 129, GH, "sk-" + "A" * 24, "AKIA" + "A" * 16, JWT]

@pytest.mark.parametrize("bad", BAD_IDS, ids=range(len(BAD_IDS)))
def test_b_correlation_injection_is_refused_and_binds_nothing(bad: str) -> None:
    m = _mod(LOG)
    assert m.sanitize_correlation_id("x" * 128) == "x" * 128
    principal = SimpleNamespace(id="usr_1", kind=bad)
    for kwargs in [{"run_id": bad}, {"company_id": "c", "run_id": bad}, {"principal": principal}]:
        with pytest.raises(ValueError):
            with m.bind_log_context(**kwargs):
                pytest.fail("bound a hostile id")
        assert m.current_log_context() == m.LogContext()

def test_b_log_level_lookups(root_logger: logging.Logger) -> None:
    m = _mod(LOG)
    for bad in ["BASIC_FORMAT", "_STYLES", "basicConfig", "1e3", "0x10", "info warn"]:
        with pytest.raises(ValueError, match="LOG_LEVEL"):
            m.resolve_log_level({"LOG_LEVEL": bad})
    foreign = logging.NullHandler()
    root_logger.addHandler(foreign)
    before = (list(root_logger.handlers), root_logger.level)
    with pytest.raises(ValueError, match="LOG_LEVEL"):
        m.configure_logging(env={"LOG_LEVEL": "loud"})
    assert (root_logger.handlers, root_logger.level) == before
    m.configure_logging(env={}, stream=io.StringIO())
    assert foreign in root_logger.handlers

def test_b_request_context_cleans_up_when_the_request_raises() -> None:
    t, m = _mod(TRACE), _mod(LOG)
    provider, exporter = _local_tracer()
    before = dict(otel_context.get_current())
    with m.bind_log_context(company_id="co_outer"):
        with pytest.raises(RuntimeError):
            with t.request_context({"traceparent": TRACEPARENT, "baggage": "project_id=pr_1"},
                                   run_id="run_1", span_name="POST /x",
                                   tracer=provider.get_tracer("api")):
                raise RuntimeError(f"handler failed {GH}")
        assert m.current_log_context() == m.LogContext(company_id="co_outer")
        with pytest.raises(ValueError):
            with t.request_context(None, run_id="bad id", span_name="x"):
                pytest.fail("entered with a hostile id")
        assert m.current_log_context() == m.LogContext(company_id="co_outer")
    assert dict(otel_context.get_current()) == before
    assert "baggage" not in t.inject_request_context({})
    [done] = exporter.get_finished_spans()
    assert "CANARY" not in done.to_json()

HOSTILE = [f"company_id=co_1,project_id={GH},run_id=run_1",
    "company_id=co_1,run_id=run_1,project_id=bad%20id",
    "company_id=co_1,run_id=run_1,project_id=a%0D%0AX-Evil%3A1",
    f"company_id=co_1,==,,;;,run_id=run_1,project_id={'x' * 200}", ]

@pytest.mark.parametrize("header", HOSTILE, ids=["secret", "space", "crlf", "long"])
def test_b_hostile_baggage_drops_the_bad_token_and_never_forwards_it(header: str) -> None:
    t, m = _mod(TRACE), _mod(LOG)
    with t.request_context({"BaGgAgE": header, "TraceParent": "00-zz-zz-zz"}):
        ctx = m.current_log_context()
        assert (ctx.company_id, ctx.project_id, ctx.run_id) == ("co_1", None, "run_1")
        sent = t.inject_request_context({})["baggage"]
    assert all(bad not in sent for bad in ["CANARY", "X-Evil", "bad%20id", "bad+id", "x" * 129])

def test_b_malformed_headers_never_crash() -> None:
    junk = {"traceparent": "x" * 4096, "baggage": "=" * 4096}
    zero = {"traceparent": "00-" + "0" * 32 + "-" + "0" * 16 + "-01"}
    for headers in [{}, {"traceparent": ""}, zero, junk]:
        with _mod(TRACE).request_context(headers, run_id="run_1"):
            assert _mod(LOG).current_log_context().run_id == "run_1"
            assert not trace.get_current_span().get_span_context().is_valid

def test_b_processor_skips_hostile_baggage(otel_globals: None) -> None:
    provider, exporter = _local_tracer()
    trace.set_tracer_provider(provider)
    _mod(TRACE).configure_tracing(env={})
    ctx = baggage.set_baggage("company_id", GH)
    ctx = baggage.set_baggage("run_id", "run_1", context=ctx)
    ctx = baggage.set_baggage("project_id", "a\nb", context=ctx)
    provider.get_tracer("t").start_span("s", context=ctx).end()
    provider.get_tracer("t").start_span(
        "kept", context=ctx, attributes={"kroker.run_id": "explicit"}).end()
    first, kept = exporter.get_finished_spans()
    assert first.attributes["kroker.run_id"] == "run_1"
    assert not {"kroker.company_id", "kroker.project_id"} & set(first.attributes)
    assert kept.attributes["kroker.run_id"] == "explicit"
    provider.shutdown()

LOGFIRE_SCRIPT = """
import logfire
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
logfire.configure(send_to_logfire=False, console=False, inspect_arguments=False)
before = trace.get_tracer_provider()
assert type(before).__module__.startswith("logfire"), type(before)
from sdlc.observability.logging import bind_log_context
from sdlc.observability.tracing import configure_tracing
assert configure_tracing(env={}) is before and configure_tracing(env={}) is before
assert trace.get_tracer_provider() is before
names = [type(p).__name__ for p in before.provider._active_span_processor._span_processors]
assert names.count("CorrelationSpanProcessor") == 1, names
out = InMemorySpanExporter()
before.add_span_processor(SimpleSpanProcessor(out))
with bind_log_context(company_id="co_1", run_id="run_1"):
    with logfire.span("via-logfire"):
        trace.get_tracer("plain").start_span("via-otel").end()
spans = {s.name: dict(s.attributes) for s in out.get_finished_spans()}
for name in ("via-logfire", "via-otel"):
    assert spans[name]["kroker.company_id"] == "co_1", spans
    assert spans[name]["kroker.run_id"] == "run_1", spans
"""

def test_b_real_logfire_keeps_its_provider_and_gets_correlation(tmp_path: Path) -> None:
    pytest.importorskip("logfire")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LOGFIRE_", "OTEL_"))}
    env["PYTHONPATH"] = str(Path(_mod("sdlc").__file__).parents[1])
    proc = subprocess.run([sys.executable, "-c", LOGFIRE_SCRIPT], env=env, cwd=tmp_path,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr[-2000:]

BAD_BINDS = ["0.0.0.0:65536", "0.0.0.0:", "0.0.0.0:9464:1", "0.0.0.0: 9464", "0.0.0.0:+80",
             "0.0.0.0:9_4", "127.0.0.1:\uff19\uff14\uff16\uff14", "0.0.0.0:94\n64",
             "0.0.0.0\x00:1", "::1:9464", "[]:9464", "[::1]:", "h/p:9464", "u@h:9464", "tcp://h:1"]

def test_b_metrics_bind_refuses_malformed_and_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    t = _mod(TRACE)
    monkeypatch.setenv("KROKER_METRICS_ADDR", "nonsense")
    assert t.resolve_metrics_bind({}) is None  # an explicit {} never reads os.environ
    assert t.resolve_metrics_bind({"KROKER_METRICS_ADDR": "h:65535"}) == "h:65535"
    accepted = []
    for bad in BAD_BINDS:
        try:
            accepted.append((bad, t.resolve_metrics_bind({"KROKER_METRICS_ADDR": bad})))
        except ValueError as exc:
            assert "KROKER_METRICS_ADDR" in str(exc), bad
    assert accepted == []
    for bad in ["9464", "http://0.0.0.0:9464", "0.0.0.0:70000"]:
        with pytest.raises(ValueError, match="KROKER_METRICS_ADDR"):
            t.build_worker_runtime(bad)
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        with pytest.raises(ValueError, match="(?i)address|prometheus"):
            t.build_worker_runtime(f"127.0.0.1:{taken.getsockname()[1]}")

@pytest.mark.parametrize(("var", "val"), [
    ("KROKER_LIGHT_QUEUE", "bad q"), ("KROKER_WORKER_POOL", "bogus"),
    ("KROKER_WORKER_PROCESS", "bogus"), ("KROKER_HARNESS_CAP", "0"), ("graph", "unhealthy")])
def test_b_no_socket(boot: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, var: str, val: str
) -> None:
    worker, t, bind = _mod("sdlc.worker"), _mod(TRACE), _free_bind()
    built: list[Any] = []
    for holder in (t, worker):
        if hasattr(holder, "build_worker_runtime"):
            monkeypatch.setattr(holder, "build_worker_runtime", lambda *a, **_k: built.append(a))
    monkeypatch.delenv("KROKER_HARNESS_CAP", raising=False)
    monkeypatch.setenv("KROKER_METRICS_ADDR", bind)
    if var == "graph":
        monkeypatch.setattr(worker, "graph_boot_problems", lambda: [val])
    else:
        monkeypatch.setenv(var, val)
    with pytest.raises(SystemExit):
        asyncio.run(worker.main())
    assert built == [] and boot.connect == []
    with socket.socket() as s:
        s.bind(("127.0.0.1", int(bind.rsplit(":", 1)[1])))

@activity.defn(name="obs_boom")
async def obs_boom(tag: str) -> str:
    try:
        raise RuntimeError(f"clone failed {GH}")
    except RuntimeError:
        _OBS.exception("boom %s", tag)
        raise

@workflow.defn(name="ObsBoom")
class ObsBoom:
    @workflow.run
    async def run(self, tag: str) -> str:
        return await workflow.execute_activity(
            obs_boom, tag, **_RETRY, retry_policy=RetryPolicy(maximum_attempts=1))

@workflow.defn(name="ObsOne")
class ObsOne:
    @workflow.run
    async def run(self, tag: str) -> str:
        return await workflow.execute_activity(obs_sync, tag, **_RETRY)

@pytest.mark.temporal
@pytest.mark.asyncio
async def test_b_live_secret_exception_and_context_free_starts() -> None:
    t, fmt_mod = _mod(TRACE), _mod(LOG)
    provider, spans = _local_tracer()
    tracer = provider.get_tracer("kroker.test")
    sink = io.StringIO()
    handler = logging.StreamHandler(sink)
    handler.setFormatter(fmt_mod.KrokerJsonFormatter())
    _OBS.addHandler(handler)
    _OBS.setLevel(logging.INFO)
    executor = ThreadPoolExecutor(max_workers=1)  # one thread: stale context would show
    queue = f"t115b-{uuid.uuid4().hex[:8]}"
    ids = [f"{queue}-{n}" for n in ("boom", "ctx", "bare", "cli", "forged")]
    try:
        async with await WorkflowEnvironment.start_local(
            interceptors=t.temporal_interceptors(tracer=tracer)
        ) as env:
            plain = await Client.connect(env.client.service_client.config.target_host)
            async with Worker(env.client, task_queue=queue, workflows=[ObsBoom, ObsOne],
                              activities=[obs_boom, obs_sync], activity_executor=executor,
                              workflow_runner=UnsandboxedWorkflowRunner()):
                async def run(client: Any, wf: Any, tag: str, wf_id: str) -> Any:
                    return await client.execute_workflow(wf, tag, id=wf_id, task_queue=queue)
                with pytest.raises(WorkflowFailureError):
                    await run(env.client, ObsBoom.run, "secret", ids[0])
                with t.request_context(None, company_id="co_leak", principal="usr_leak"):
                    await run(env.client, ObsOne.run, "ctx", ids[1])
                await run(env.client, ObsOne.run, "bare", ids[2])
                await run(plain, ObsOne.run, "cli", ids[3])  # schedules, CLI: no header
                token = otel_context.attach(baggage.set_baggage("company_id", GH))
                try:
                    await run(env.client, ObsOne.run, "forged", ids[4])
                finally:
                    otel_context.detach(token)
    finally:
        _OBS.removeHandler(handler)
        executor.shutdown(wait=True)
    text = sink.getvalue()
    assert "CANARY" not in text
    done = spans.get_finished_spans()
    assert "CANARY" not in "".join(s.to_json() for s in done)
    failed = [s for s in done if s.name == "RunActivity:obs_boom"]
    assert failed and failed[0].status.status_code == StatusCode.ERROR
    logs = {r["message"].split()[1]: r for r in map(json.loads, text.splitlines())}
    assert logs["secret"]["run_id"] == ids[0] and logs["secret"]["error_type"] == "RuntimeError"
    assert logs["ctx"]["company_id"] == "co_leak"
    for tag, wf_id in [("bare", ids[2]), ("cli", ids[3]), ("forged", ids[4])]:
        rec = logs[tag]
        assert (rec["run_id"], rec["company_id"], rec["principal"]) == (wf_id, None, None), tag
    run_ids = {s.attributes.get("kroker.run_id") for s in done if s.name.startswith("RunActivity")}
    assert set(ids) <= run_ids
# fmt: on
