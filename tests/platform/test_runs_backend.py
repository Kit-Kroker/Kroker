"""027 T109 (stage BE-1): run-side local-disk state moves to the object store; Round A.

Contract: /tmp/opencode/be1-executor/t109/contract.txt. Fast tier: FakeS3, no Docker, no network.
D1 (``@pytest.mark.docker``): one live RustFS 1.0.7 smoke, bound to 127.0.0.1 only.
"""

import asyncio
import contextlib
import hashlib
import io
import os
import secrets
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import boto3
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError

from sdlc import runs_paths
from sdlc.artifacts import s3
from sdlc.benchmarks import cell, cli, evidence, recorder, report
from sdlc.benchmarks.models import (
    BenchmarkOutcome,
    BenchmarkRecord,
    BenchmarkScope,
    CostBag,
    QualityScore,
    SpeedBag,
)
from sdlc.core.models import GateOutcomeSummary, RunSummary, StageOutcome
from sdlc.memoization import activities as memo
from sdlc.memoization import cache
from sdlc.observability import decisions, export
from sdlc.observability.activities import RunExportInput, export_run_artifacts
from sdlc.observability.trace import RunEvent, RunEventKind

BUCKET = "bucket-a"  # fake tier: the data model's bucket names stay out of unit tests
SMOKE_BUCKET = "t109-smoke"
ENDPOINT = "https://s3.example.invalid"
CELL = "c1#proposer#anthropic:claude-sonnet-4-6"
CELL_KEY = "benchmarks/b1/c1#proposer#anthropic_claude-sonnet-4-6.jsonl"
IMAGE = "rustfs/rustfs:1.0.7"
PREFIX = "kroker-test-t109-"
T0 = datetime(2026, 7, 22, 12, 0, tzinfo=UTC)
ROOT_VARS = (
    "SDLC_MEMOIZATION_CACHE_ROOT",
    "SDLC_EXPORT_ROOT",
    "SDLC_BENCHMARKS_ROOT",
    "SDLC_RUNS_ROOT",
    "SDLC_ARTIFACT_ROOT",
)


def _client_error(code: str, op: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": code}}, op)


class FakeS3:
    """The S3 API's answers for the calls the runs store makes: conditional puts, paged lists."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}  # (body, etag)
        self.calls: list[tuple[str, str, str, dict[str, Any]]] = []
        self.fail_next: Exception | None = None
        self.gate: threading.Event | None = None
        self.max_keys: int | None = None  # a page cap, so pagination is testable
        self.omit_etag = False
        self.conflict_once = 0  # PreconditionFailed answers owed to conditional puts
        self.lock = threading.Lock()

    def _enter(self, method: str, bucket: str, key: str, kwargs: dict[str, Any]) -> None:
        with self.lock:
            self.calls.append((method, bucket, key, kwargs))
        if self.gate is not None and not self.gate.wait(timeout=5):
            raise TimeoutError("the fake's gate never opened")
        if self.fail_next is not None:
            error, self.fail_next = self.fail_next, None
            raise error

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, **kwargs: Any) -> dict[str, Any]:
        self._enter("put_object", Bucket, Key, kwargs)
        with self.lock:
            if kwargs and self.conflict_once > 0:
                self.conflict_once -= 1
                raise _client_error("PreconditionFailed", "PutObject")
            held = self.objects.get((Bucket, Key))
            if kwargs.get("IfNoneMatch") == "*" and held is not None:
                raise _client_error("PreconditionFailed", "PutObject")
            if "IfMatch" in kwargs and (held is None or held[1] != kwargs["IfMatch"]):
                raise _client_error("PreconditionFailed", "PutObject")
            etag = f'"{hashlib.md5(Body).hexdigest()}"'
            self.objects[(Bucket, Key)] = (Body, etag)
        return {"ETag": etag}

    def get_object(self, *, Bucket: str, Key: str, **kwargs: Any) -> dict[str, Any]:
        self._enter("get_object", Bucket, Key, kwargs)
        held = self.objects.get((Bucket, Key))
        if held is None:
            raise _client_error("NoSuchKey", "GetObject")
        return {"Body": io.BytesIO(held[0]), **({} if self.omit_etag else {"ETag": held[1]})}

    def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
        bucket, prefix = kwargs["Bucket"], kwargs.get("Prefix", "")
        self._enter("list_objects_v2", bucket, prefix, kwargs)
        keys = sorted(k for b, k in self.objects if b == bucket and k.startswith(prefix))
        start = int(kwargs.get("ContinuationToken", 0))
        size = min(int(kwargs.get("MaxKeys") or 1000), self.max_keys or 1000)
        more = start + size < len(keys)
        out: dict[str, Any] = {"IsTruncated": more}
        if page := keys[start : start + size]:
            out["Contents"] = [{"Key": k} for k in page]
        if more:
            out["NextContinuationToken"] = str(start + size)
        return out


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    ambient = [n for n in os.environ if n.startswith(("AWS_", "SDLC_S3_"))]
    for name in ("SDLC_ARTIFACT_BACKEND", *ROOT_VARS, *ambient):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def fake() -> FakeS3:
    return FakeS3()


@pytest.fixture
def roots(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Path]:
    """Three local roots, set in the environment but never created: any write there shows."""
    paths = {"memo": tmp_path / "memo", "export": tmp_path / "export", "bench": tmp_path / "bench"}
    monkeypatch.setenv("SDLC_MEMOIZATION_CACHE_ROOT", str(paths["memo"]))
    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(paths["export"]))
    monkeypatch.setenv("SDLC_BENCHMARKS_ROOT", str(paths["bench"]))
    return paths


def configure_s3(monkeypatch: pytest.MonkeyPatch, fake: FakeS3) -> None:
    values = {
        "SDLC_ARTIFACT_BACKEND": "s3",
        "SDLC_S3_ENDPOINT": ENDPOINT,
        "SDLC_S3_ACCESS_KEY": "AKIA-QA-ACCESS",
        "SDLC_S3_SECRET_KEY": "QA-SECRET-VALUE",
        "SDLC_S3_BUCKET": BUCKET,
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(s3, "client_from_env", lambda: fake)


# fmt: off
def _summary(run_id: str = "r1") -> RunSummary:
    return RunSummary(
        run_id=run_id, mode="greenfield", outcome="deployed:http://pr", terminal_stage="deploy",
        started_at=T0, ended_at=T0, duration_s=0.0,
        stages=[StageOutcome(stage="clarify", role="clarify", outcome="pass", duration_s=2.0)],
        gates=[GateOutcomeSummary(gate="merge", round=1, policy="soft", decided_by="human",
                                  approved=True)],
        cost_usd_total=0.1, memory_enabled=True, memory_watermark="3", memory_retains=2,
    )


def _trace() -> list[RunEvent]:
    return [RunEvent(seq=0, at=T0, kind=RunEventKind.STAGE_STARTED, stage="clarify"),
            RunEvent(seq=1, at=T0, kind=RunEventKind.STAGE_ENDED, stage="clarify")]


def _record(run_id: str = "r1", bench: str = "b1", case: str = "c1") -> BenchmarkRecord:
    return BenchmarkRecord(
        run_id=run_id, bench_run_id=bench, case_id=case, scope=BenchmarkScope.STAGE,
        stage="architecture", role="architect", model="anthropic:claude-sonnet-4-6",
        quality=QualityScore(score=0.8, judge="llm_judge"), cost=CostBag(usd=0.1),
        speed=SpeedBag(wall_clock_s=1.0, started_at=T0, ended_at=T0),
        outcome=BenchmarkOutcome.PASS,
    )
# fmt: on


# fmt: off
def _tree(folder: Path) -> dict[str, bytes]:
    files = [p for p in folder.rglob("*") if p.is_file()]
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in files}

def _s3_tree(fake: FakeS3, prefix: str) -> dict[str, bytes]:
    held = {k: v[0] for (b, k), v in fake.objects.items() if b == BUCKET}
    return {k.removeprefix(prefix): v for k, v in held.items() if k.startswith(prefix)}

def _without_roots(tree: dict[str, bytes]) -> dict[str, bytes]:
    # The roots provenance names the backend across report.md, sc-rollup.html and sc-rollup.json.
    drop = (b"records: ", b'"records":', b'"export":', b'"records_how":',
            b'"export_how":', b'"roots_line":')
    return {
        n: b"\n".join(x for x in v.split(b"\n") if not any(t in x for t in drop))
        for n, v in tree.items()
    }


# fmt: off
def test_h01_backend_store_and_roots_follow_the_env(
    monkeypatch: pytest.MonkeyPatch, fake: FakeS3
) -> None:
    assert runs_paths.runs_backend() == "local"
    assert runs_paths.s3_runs_store() is None
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "local")
    assert runs_paths.runs_backend() == "local"
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "s3")
    assert runs_paths.runs_backend() == "s3"
    configure_s3(monkeypatch, fake)
    store = runs_paths.s3_runs_store()
    assert isinstance(store, runs_paths.S3RunsStore) and store.bucket == BUCKET
    assert store.uri("k") == f"s3://{BUCKET}/k"
    rep = runs_paths.roots_report()
    assert (rep.records, rep.export) == (f"s3://{BUCKET}/benchmarks", f"s3://{BUCKET}/pipeline")
    assert (rep.records_how, rep.export_how) == ("s3", "s3")


def test_h02_key_helpers_name_the_objects() -> None:
    assert cache.memo_key("abc") == "memo_cache/abc.json"
    assert export.export_key("run-1", "summary.json") == "pipeline/run-1/summary.json"
    assert export.export_key("b1/c1#opencode#m", "summary.json") == (
        "pipeline/b1/c1#opencode#m/summary.json"
    )
    assert recorder.records_key("b1", None) == "benchmarks/b1/records.jsonl"
    assert recorder.records_key("b1", CELL) == CELL_KEY
    assert recorder.records_key("_drift/2026-07-04", None) == (
        "benchmarks/_drift/2026-07-04/records.jsonl"
    )


def test_h03_store_bytes_and_list_pages_through_every_key(fake: FakeS3) -> None:
    fake.max_keys = 2
    store = runs_paths.S3RunsStore(fake, BUCKET)
    for name in ("p/e", "p/a", "p/d", "p/c", "p/b", "q/z"):
        store.put_bytes(name, name.encode())
    assert store.put_bytes("p/a", b"A") == f"s3://{BUCKET}/p/a"
    assert store.get_bytes("p/a") == b"A"
    assert store.get_bytes("p/none") is None
    assert store.list_keys("p/") == ["p/a", "p/b", "p/c", "p/d", "p/e"]
    assert sum(1 for c in fake.calls if c[0] == "list_objects_v2") == 3


def test_h04_append_is_if_none_match_first_then_if_match(fake: FakeS3) -> None:
    store = runs_paths.S3RunsStore(fake, BUCKET)
    store.append_bytes("benchmarks/b1/x.jsonl", b"one\n")
    store.append_bytes("benchmarks/b1/x.jsonl", b"two\n")
    puts = [c[3] for c in fake.calls if c[0] == "put_object"]
    first_etag = f'"{hashlib.md5(b"one\n").hexdigest()}"'
    assert puts == [{"IfNoneMatch": "*"}, {"IfMatch": first_etag}]
    assert fake.objects[(BUCKET, "benchmarks/b1/x.jsonl")][0] == b"one\ntwo\n"


def test_h05_memo_and_export_activity_on_s3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: FakeS3, roots: dict[str, Path]
) -> None:
    payload = '{"verdict": "pass", "note": "ünï"}'
    monkeypatch.setenv("SDLC_MEMOIZATION_CACHE_ROOT", str(tmp_path / "local-memo"))
    cache.put("k1", payload)
    local_bytes = (tmp_path / "local-memo" / "k1.json").read_bytes()
    configure_s3(monkeypatch, fake)
    cache.put("k1", payload)
    assert fake.objects[(BUCKET, "memo_cache/k1.json")][0] == local_bytes
    assert cache.get("k1") == payload and cache.get("missing") is None
    inp = RunExportInput(run_id="b1/c1#opencode#m", summary=_summary("b1/c1#opencode#m"))
    assert asyncio.run(export_run_artifacts(inp)) == f"s3://{BUCKET}/pipeline/b1/c1#opencode#m"
    asyncio.run(memo.cache_put(memo.CachePutInput(key="k2", payload_json=payload)))
    assert asyncio.run(memo.cache_get(memo.CacheGetInput(key="k2"))) == payload
    assert not roots["memo"].exists()


def test_h06_run_exports_and_their_readers_match_local_on_s3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: FakeS3, roots: dict[str, Path]
) -> None:
    local = tmp_path / "local-export"
    for rid in ("run-1", "run-2"):
        export.write_run_export(rid, _summary(rid), _trace(), root=str(local))
    want = decisions.decisions_from_exports(str(local))
    want_some = decisions.decisions_from_exports(str(local), gate="merge", limit=1)
    want_sums = evidence.load_run_summaries(str(local))
    assert len(want) == 2 and len(want_sums[0]) == 2
    configure_s3(monkeypatch, fake)
    uri = export.write_run_export("run-1", _summary("run-1"), _trace())
    export.write_run_export("run-2", _summary("run-2"), _trace())
    assert uri == f"s3://{BUCKET}/pipeline/run-1"
    for rid in ("run-1", "run-2"):
        for name in ("events.jsonl", "report.html", "summary.json"):
            got = fake.objects[(BUCKET, f"pipeline/{rid}/{name}")][0]
            assert got == (local / rid / name).read_bytes()
    assert decisions.decisions_from_exports() == want
    assert decisions.decisions_from_exports(gate="merge", limit=1) == want_some
    assert evidence.load_run_summaries() == want_sums
    assert not roots["export"].exists()


def test_h07_records_and_cell_summary_match_local_bytes_on_s3(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: FakeS3, roots: dict[str, Path]
) -> None:
    rec = _record()
    monkeypatch.setenv("SDLC_BENCHMARKS_ROOT", str(tmp_path / "local-bench"))
    asyncio.run(recorder.record_benchmark(rec))
    local_file = tmp_path / "local-bench" / "b1" / "c1#proposer#anthropic_claude-sonnet-4-6.jsonl"
    configure_s3(monkeypatch, fake)
    asyncio.run(recorder.record_benchmark(rec))
    assert fake.objects[(BUCKET, CELL_KEY)][0] == local_file.read_bytes()
    assert recorder.RecordStore(bench_run_id="b1", cell_id=CELL).read_all() == [rec]
    assert asyncio.run(cell.summarize_cell("b1", CELL)).last_stage == "architecture"
    assert not roots["bench"].exists()


def test_h08_load_evidence_finds_multi_segment_runs_on_every_selector(
    monkeypatch: pytest.MonkeyPatch, fake: FakeS3, roots: dict[str, Path]
) -> None:
    configure_s3(monkeypatch, fake)
    run = "b1/c1#opencode#m"
    asyncio.run(recorder.record_benchmark(_record(run_id=run)))
    export.write_run_export(run, _summary(run), _trace())
    for ev in (
        evidence.load_evidence(bench="b1"),
        evidence.load_evidence(case="c1"),
        evidence.load_evidence(all_=True),
    ):
        assert [r.run_id for r in ev.records] == [run]
        assert [s.run_id for s in ev.summaries] == [run]
        assert (ev.roots.records_how, ev.roots.export_how) == ("s3", "s3")


def test_h09_finalize_report_is_byte_identical_on_s3_and_local(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: FakeS3, roots: dict[str, Path]
) -> None:
    monkeypatch.setenv("SDLC_BENCHMARKS_ROOT", str(tmp_path / "local-bench"))
    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(tmp_path / "local-export"))
    asyncio.run(recorder.record_benchmark(_record()))
    export.write_run_export("r1", _summary(), _trace())
    asyncio.run(report.finalize_benchmark_report("b1"))
    configure_s3(monkeypatch, fake)
    monkeypatch.setenv("SDLC_BENCHMARKS_ROOT", str(roots["bench"]))
    monkeypatch.setenv("SDLC_EXPORT_ROOT", str(roots["export"]))
    asyncio.run(recorder.record_benchmark(_record()))
    export.write_run_export("r1", _summary(), _trace())
    uri = asyncio.run(report.finalize_benchmark_report("b1"))
    assert uri == f"s3://{BUCKET}/benchmarks/b1/report.md"
    s3_files = _s3_tree(fake, "benchmarks/b1/")
    assert any(b"records: s3://" in body for body in s3_files.values())
    assert _without_roots(s3_files) == _without_roots(_tree(tmp_path / "local-bench" / "b1"))
    assert not roots["bench"].exists() and not roots["export"].exists()


def test_h10_score_and_record_listing_on_s3(
    monkeypatch: pytest.MonkeyPatch, fake: FakeS3, roots: dict[str, Path]
) -> None:
    configure_s3(monkeypatch, fake)
    asyncio.run(recorder.record_benchmark(_record(case="c1")))
    asyncio.run(recorder.record_benchmark(_record(case="c2")))
    export.write_run_export("r1", _summary(), _trace())
    assert len(report.list_record_files("b1")) == 2
    uris = cli.dispatch_score(bench="b1").splitlines()
    assert uris and all(u.startswith(f"s3://{BUCKET}/benchmarks/b1/score/") for u in uris)
    assert all((BUCKET, u.removeprefix(f"s3://{BUCKET}/")) in fake.objects for u in uris)
    assert not roots["bench"].exists()


def test_h11_explicit_roots_stay_local_even_when_s3_is_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: FakeS3, roots: dict[str, Path]
) -> None:
    local_bench, local_export = tmp_path / "seam-bench", tmp_path / "seam-export"
    recorder.RecordStore(root=str(local_bench), bench_run_id="b1", cell_id=None).append(_record())
    export.write_run_export("r1", _summary(), _trace(), root=str(local_export))
    configure_s3(monkeypatch, fake)
    ev = evidence.load_evidence(bench="b1", root=str(local_bench), export_root_=str(local_export))
    assert [r.run_id for r in ev.records] == ["r1"]
    assert [s.run_id for s in ev.summaries] == ["r1"]
    out = tmp_path / "out"
    cli.dispatch_score(bench="b1", out=str(out), root=str(local_bench))
    assert any(out.rglob("*.md")) and not fake.objects
    assert not roots["bench"].exists()


# D1: the live RustFS smoke; the guard acts only when docker is present.

def _docker(*argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *argv], capture_output=True, text=True, check=False)


def _dangling() -> set[str]:
    return set(_docker("volume", "ls", "-q", "-f", "dangling=true").stdout.split())


@pytest.fixture(scope="module", autouse=True)
def _no_leaked_volumes() -> Iterator[None]:
    """Fails the module if a dangling volume or a t109 container outlived the run."""
    if shutil.which("docker") is None:
        yield
        return
    before = _dangling()
    yield
    boxes = _docker("ps", "-a", "-q", "--filter", f"name={PREFIX}").stdout.split()
    leaked = sorted(_dangling() - before)
    if not boxes and not leaked:
        return
    _docker("rm", "-f", "-v", *boxes)
    _docker("volume", "rm", *leaked)
    pytest.fail(f"leaked containers {boxes} or dangling volumes {leaked}: use 'docker rm -f -v'")


def _live_s3(endpoint: str, key: str, secret: str) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name="us-east-1",
        aws_access_key_id=key,
        aws_secret_access_key=secret,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


@pytest.fixture(scope="module")
def rustfs() -> Iterator[tuple[str, str, str]]:
    name, key = f"{PREFIX}rustfs-{os.getpid()}", "kroker-root-t109"
    secret = secrets.token_urlsafe(24)
    creds = {"RUSTFS_ACCESS_KEY": key, "RUSTFS_SECRET_KEY": secret}
    run = ["docker", "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1:0:9000", "-e"]
    run += ["RUSTFS_ACCESS_KEY", "-e", "RUSTFS_SECRET_KEY", IMAGE]
    subprocess.run(run, env={**os.environ, **creds}, capture_output=True, check=True)
    try:
        port = _docker("port", name, "9000").stdout.splitlines()[0].rsplit(":", 1)[1]
        endpoint = f"http://127.0.0.1:{port}"
        for _ in range(60):  # the server answers once it lists buckets
            with contextlib.suppress(Exception):
                _live_s3(endpoint, key, secret).list_buckets()
                break
            time.sleep(1)
        else:
            raise TimeoutError("RustFS never answered on " + endpoint)
        yield endpoint, key, secret
    finally:
        # -v: the image declares VOLUME /data; an explicit rm keeps that anonymous volume.
        _docker("rm", "-f", "-v", name)


@pytest.mark.docker
@pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")
def test_d1_memo_exports_and_records_round_trip_on_live_rustfs(
    rustfs: tuple[str, str, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    endpoint, key, secret = rustfs
    client = _live_s3(endpoint, key, secret)
    client.create_bucket(Bucket=SMOKE_BUCKET)
    local = [tmp_path / n for n in ("memo", "export", "bench")]
    env = dict(zip(ROOT_VARS[:3], map(str, local), strict=True))
    env |= {"SDLC_ARTIFACT_BACKEND": "s3", "SDLC_S3_ENDPOINT": endpoint}
    env |= {"SDLC_S3_BUCKET": SMOKE_BUCKET}
    env |= {"SDLC_S3_ACCESS_KEY": key, "SDLC_S3_SECRET_KEY": secret}
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    cache.put("d1", '{"ok": true}')
    assert cache.get("d1") == '{"ok": true}' and cache.get("missing") is None
    inp = RunExportInput(run_id="run-d1", summary=_summary("run-d1"), trace=_trace())
    assert asyncio.run(export_run_artifacts(inp)) == f"s3://{SMOKE_BUCKET}/pipeline/run-d1"
    assert decisions.decisions_from_exports()
    assert [s.run_id for s in evidence.load_run_summaries()[0]] == ["run-d1"]
    recs = [_record(run_id="run-d1"), *(_record(run_id=f"r{i}") for i in range(7))]
    store = recorder.RecordStore(bench_run_id="b1", cell_id=CELL)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(store.append, recs))
    tail = _record(run_id="rz")
    asyncio.run(recorder.record_benchmark(tail))
    assert sorted(r.run_id for r in store.read_all()) == sorted(r.run_id for r in [*recs, tail])
    assert asyncio.run(cell.summarize_cell("b1", CELL)).last_stage == "architecture"
    ev = evidence.load_evidence(bench="b1")
    assert len(ev.records) == 9 and [s.run_id for s in ev.summaries] == ["run-d1"]
    out = asyncio.run(report.finalize_benchmark_report("b1"))
    assert out == f"s3://{SMOKE_BUCKET}/benchmarks/b1/report.md"
    body = client.get_object(Bucket=SMOKE_BUCKET, Key=CELL_KEY)["Body"].read().decode()
    assert sorted(body.splitlines()) == sorted(r.model_dump_json() for r in [*recs, tail])
    assert not any(f.exists() for f in local)
# fmt: on


# Round B (qa-chaos): refusals, concurrency, corruption and adversarial cases.
import json  # noqa: E402
import sys  # noqa: E402
from collections.abc import Callable  # noqa: E402

from sdlc.artifacts.store import StoreConfigError  # noqa: E402
from sdlc.benchmarks import drift, score  # noqa: E402

SECRETS = ("AKIA-QA-ACCESS", "QA-SECRET-VALUE", "s3.example.invalid")


def _run_id_summary(run_id: str) -> bytes:
    return _summary(run_id).model_dump_json(indent=2).encode()


def _seed(fake: FakeS3, key: str, *bodies: bytes | BenchmarkRecord) -> None:
    lines = [b if isinstance(b, bytes) else (b.model_dump_json() + "\n").encode() for b in bodies]
    fake.objects[(BUCKET, key)] = (b"".join(lines), f'"{key}"')


def _fail_on(mp: pytest.MonkeyPatch, fake: FakeS3, method: str, prefix: str, error: Any) -> None:
    real = fake._enter

    def enter(name: str, bucket: str, key: str, kwargs: dict[str, Any]) -> None:
        real(name, bucket, key, kwargs)
        if name == method and key.startswith(prefix):
            raise error

    mp.setattr(fake, "_enter", enter)


def _calls(fake: FakeS3, method: str) -> int:
    return sum(1 for c in fake.calls if c[0] == method)


LAZY = """
import sys
from sdlc import runs_paths
from sdlc.benchmarks import evidence, recorder
from sdlc.benchmarks.models import BenchmarkRecord
from sdlc.core.models import RunSummary
from sdlc.memoization import cache
from sdlc.observability import export
assert runs_paths.runs_backend() == "local" and runs_paths.s3_runs_store() is None
assert cache.put("k", "{}") is None and cache.get("k") == "{}"
export.write_run_export("r1", RunSummary.model_validate_json(sys.argv[1]), [])
store = recorder.RecordStore(bench_run_id="b1", cell_id=None)
store.append(BenchmarkRecord.model_validate_json(sys.argv[2]))
assert len(store.read_all()) == 1
runs_paths.roots_report()
assert evidence.load_run_summaries()[0]
assert not (loaded := {"boto3", "botocore", "sdlc.artifacts.s3"} & set(sys.modules)), loaded
"""


@pytest.mark.parametrize("backend", [None, "local"])
def test_c1_local_backend_imports_no_s3(tmp_path: Path, backend: str | None) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SDLC_", "AWS_"))}
    env |= {"SDLC_MEMOIZATION_CACHE_ROOT": str(tmp_path / "memo")}
    env |= {"SDLC_ARTIFACT_BACKEND": backend} if backend else {}
    env["PYTHONPATH"] = str(Path(runs_paths.__file__).parents[1])  # the tree under test
    argv = [sys.executable, "-c", LAZY, _summary().model_dump_json(), _record().model_dump_json()]
    done = subprocess.run(argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-1500:]


def _bench_store() -> recorder.RecordStore:
    return recorder.RecordStore(bench_run_id="b1", cell_id=CELL)


ACTIVITIES: dict[str, Callable[[], Any]] = {
    "cache_get": lambda: memo.cache_get(memo.CacheGetInput(key="k")),
    "cache_put": lambda: memo.cache_put(memo.CachePutInput(key="k", payload_json="{}")),
    "export_run_artifacts": lambda: export_run_artifacts(
        RunExportInput(run_id="r1", summary=_summary())
    ),
    "record_benchmark": lambda: recorder.record_benchmark(_record()),
    "summarize_cell": lambda: cell.summarize_cell("b1", CELL),
    "finalize_benchmark_report": lambda: report.finalize_benchmark_report("b1"),
}


SURFACE_CALLS: dict[str, Callable[[], Any]] = {
    **{k: lambda k=k: asyncio.run(ACTIVITIES[k]()) for k in ACTIVITIES},
    "s3_runs_store": lambda: runs_paths.s3_runs_store(),
    "roots_report": lambda: runs_paths.roots_report(),
    "cache.get": lambda: cache.get("k"),
    "cache.put": lambda: cache.put("k", "{}"),
    "write_run_export": lambda: export.write_run_export("r1", _summary(), _trace()),
    "decisions_from_exports": lambda: decisions.decisions_from_exports(),
    "RecordStore.append": lambda: _bench_store().append(_record()),
    "RecordStore.read_all": lambda: _bench_store().read_all(),
    "load_run_summaries": lambda: evidence.load_run_summaries(),
    "load_evidence": lambda: evidence.load_evidence(bench="b1"),
}


@pytest.fixture
def live(
    monkeypatch: pytest.MonkeyPatch, fake: FakeS3, tmp_path: Path, roots: dict[str, Path]
) -> FakeS3:
    monkeypatch.chdir(tmp_path)
    configure_s3(monkeypatch, fake)
    return fake


@pytest.mark.parametrize("value", ["", "S3", "local ", "gcs", " ", "file"])
@pytest.mark.parametrize("surface", ["runs_backend", *SURFACE_CALLS])
def test_c2_unknown(
    monkeypatch: pytest.MonkeyPatch, live: FakeS3, surface: str, value: str
) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", value)  # the s3 settings stay: no fallback to them
    call = SURFACE_CALLS.get(surface) or (lambda: runs_paths.runs_backend())
    with pytest.raises(StoreConfigError) as err:
        call()
    for word in ("SDLC_ARTIFACT_BACKEND", repr(value), "local", "s3"):
        assert word in str(err.value), word
    assert not live.calls and not list(Path.cwd().iterdir())


CREDS = ("SDLC_S3_ENDPOINT", "SDLC_S3_ACCESS_KEY", "SDLC_S3_SECRET_KEY")
BROKEN = [(n, v) for n in CREDS for v in (None, " ")]
BROKEN += [("SDLC_S3_BUCKET", v) for v in (None, "", "a/b")]
BROKEN += [
    ("SDLC_S3_ENDPOINT", v) for v in (SECRETS[2], f"https://a:{SECRETS[1]}@h", f"{ENDPOINT}?k=1")
]


@pytest.mark.parametrize(("name", "value"), BROKEN)
def test_c2_broken(monkeypatch: pytest.MonkeyPatch, live: FakeS3, name: str, value: Any) -> None:
    assert not [x for x in SECRETS if x in repr(runs_paths.S3RunsStore.from_env())]
    built: list[int] = []
    monkeypatch.setattr(s3, "client_from_env", lambda: built.append(1) or live)
    monkeypatch.delenv(name) if value is None else monkeypatch.setenv(name, value)
    for surface, call in SURFACE_CALLS.items():
        with pytest.raises(StoreConfigError) as err:
            call()
        said = str(err.value) + repr(err.value)
        assert name in said and not [x for x in SECRETS if x in said], (surface, said)
    assert not built and not live.calls and not list(Path.cwd().iterdir())


@pytest.mark.parametrize("activity", ACTIVITIES)
def test_c4_off_loop(monkeypatch: pytest.MonkeyPatch, live: FakeS3, activity: str) -> None:
    _seed(live, CELL_KEY, _record())
    threads: set[int] = set()
    real = live._enter

    def enter(*args: Any) -> None:
        threads.add(threading.get_ident())
        real(*args)

    monkeypatch.setattr(live, "_enter", enter)
    live.gate = threading.Event()

    async def scenario() -> int:
        async def open_gate() -> None:
            await asyncio.sleep(0.05)  # only runs while the activity is not on the loop
            live.gate.set()

        await asyncio.gather(ACTIVITIES[activity](), open_gate())
        return threading.get_ident()

    loop_thread = asyncio.run(scenario())
    assert threads and loop_thread not in threads, "S3 was called on the event loop"


@pytest.mark.parametrize("body", [b"\xff\xfe\x00{", b"ok\xc3"], ids=["binary", "truncated"])
def test_m2_an_undecodable_memo_entry_is_a_miss(live: FakeS3, body: bytes) -> None:
    _seed(live, "memo_cache/k.json", body)
    assert cache.get("k") is None
    assert _calls(live, "get_object") == 1


S3_ERRORS = [_client_error(code, "Op") for code in ("AccessDenied", "NoSuchBucket", "404")]
S3_ERRORS.append(ConnectionError("unreachable"))


@pytest.mark.parametrize("error", S3_ERRORS, ids=["denied", "no-bucket", "404", "network"])
@pytest.mark.parametrize("op", ["get", "put"])
def test_m3_a_store_error_propagates(live: FakeS3, op: str, error: Exception) -> None:
    live.fail_next = error
    with pytest.raises(type(error)) as err:
        cache.get("k") if op == "get" else cache.put("k", "{}")
    assert err.value is error and not list(Path.cwd().iterdir())


def test_e3_a_corrupt_summary_is_skipped(live: FakeS3) -> None:
    bad = {"run-bytes": b"\xff\xfe", "run-json": b"{", "run-shape": b'{"run_id": 1}'}
    for run_id, body in {**bad, "run-good": _run_id_summary("run-good")}.items():
        _seed(live, f"pipeline/{run_id}/summary.json", body)
    assert {r.run_id for r in decisions.decisions_from_exports()} == {"run-good"}
    summaries, notes = evidence.load_run_summaries()
    assert [s.run_id for s in summaries] == ["run-good"] and len(notes) == len(bad)
    for run_id in bad:
        assert any(f"unreadable summary {run_id}:" in n for n in notes), run_id


def test_e5_bad_summaries_are_noted(live: FakeS3) -> None:
    runs = ("run-good", "run-bad", "run-liar", "run-gone")
    _seed(live, "benchmarks/b1/records.jsonl", *[_record(run_id=r) for r in runs])
    _seed(live, "pipeline/run-good/summary.json", _run_id_summary("run-good"))
    _seed(live, "pipeline/run-bad/summary.json", b"\xff{")
    _seed(live, "pipeline/run-liar/summary.json", _run_id_summary("run-good"))
    ev = evidence.load_evidence(bench="b1")
    assert [s.run_id for s in ev.summaries] == ["run-good"]
    notes = "\n".join(ev.notes)
    assert "unreadable summary for run run-bad:" in notes
    assert "summary for run run-liar reports run_id run-good; ignored" in notes
    assert "no summary for run run-gone" in notes


def test_e4_an_empty_prefix(live: FakeS3) -> None:
    assert decisions.decisions_from_exports() == []
    note = f"no summary.json under s3://{BUCKET}/pipeline; no SC rates computed"
    assert evidence.load_run_summaries() == ([], [note])
    assert _calls(live, "list_objects_v2") >= 2


STRAYS = [
    "pipeline/summary.json", "pipeline/nested/deep/summary.json", "pipeline/run-1/events.jsonl",
    "pipeline/run-2/summary.json.bak", "pipeline/run-3/old-summary.json",
    "pipeline-old/run-4/summary.json", "other/run-5/summary.json",
]  # fmt: skip


def test_e3_single_segment_only(live: FakeS3) -> None:
    nested = "b1/c1#opencode#m"
    _seed(live, f"pipeline/{nested}/summary.json", _run_id_summary(nested))
    _seed(live, "pipeline/ok/summary.json", _run_id_summary("ok"))
    for key in STRAYS:
        _seed(live, key, _run_id_summary("stray"))
    assert {r.run_id for r in decisions.decisions_from_exports()} == {"ok"}
    summaries, notes = evidence.load_run_summaries()
    assert [s.run_id for s in summaries] == ["ok"] and not notes
    _seed(live, "benchmarks/b1/records.jsonl", _record(run_id=nested))
    assert [s.run_id for s in evidence.load_evidence(bench="b1").summaries] == [nested]


READS = [
    (r, "get_object") for r in ("decisions_from_exports", "load_run_summaries", "load_evidence")
]
READS += [(r, "list_objects_v2") for r, _ in READS[:2]]


@pytest.mark.parametrize(("reader", "method"), READS)
def test_e_error(monkeypatch: Any, live: FakeS3, reader: str, method: str) -> None:
    _seed(live, "benchmarks/b1/records.jsonl", _record())
    _seed(live, "pipeline/r1/summary.json", _run_id_summary("r1"))
    error = _client_error("AccessDenied", "Op")
    _fail_on(monkeypatch, live, method, "pipeline", error)
    with pytest.raises(ClientError) as err:
        SURFACE_CALLS[reader]()
    assert err.value is error


def _ids(store: recorder.RecordStore) -> list[str]:
    return sorted(r.run_id for r in store.read_all())


@pytest.mark.parametrize("existing", [False, True], ids=["new-object", "existing"])
def test_b2_lost_races_are_retried(live: FakeS3, existing: bool) -> None:
    if existing:
        _seed(live, CELL_KEY, _record(run_id="r0"))
    live.conflict_once = 3
    _bench_store().append(_record(run_id="r1"))
    assert _ids(_bench_store()) == (["r0", "r1"] if existing else ["r1"])
    assert _calls(live, "put_object") == 4


@pytest.mark.parametrize("code", ["ConditionalRequestConflict", "NoSuchKey"])
def test_b2_409(monkeypatch: pytest.MonkeyPatch, live: FakeS3, code: str) -> None:
    _seed(live, CELL_KEY, _record(run_id="r0"))
    real, owed = live.put_object, [code]

    def put_object(**kwargs: Any) -> Any:
        if owed:
            if owed.pop() == "NoSuchKey":
                del live.objects[(BUCKET, CELL_KEY)]
            raise _client_error(code, "PutObject")
        return real(**kwargs)

    monkeypatch.setattr(live, "put_object", put_object)
    _bench_store().append(_record(run_id="r1"))
    assert not owed, "the append never reached S3"
    assert _ids(_bench_store()) == (["r1"] if code == "NoSuchKey" else ["r0", "r1"])


@pytest.mark.parametrize(("attempts", "puts"), [(None, 16), (1, 1), (3, 3), (0, 0)])
def test_b2_endless_conflicts_raise(fake: FakeS3, attempts: int | None, puts: int) -> None:
    store = runs_paths.S3RunsStore(fake, BUCKET)
    _seed(fake, "k", b"old\n")
    fake.conflict_once = 10**6
    kwargs = {} if attempts is None else {"max_attempts": attempts}
    started = time.monotonic()
    with pytest.raises(ValueError if attempts == 0 else ClientError):
        store.append_bytes("k", b"new\n", **kwargs)
    assert _calls(fake, "put_object") == puts and fake.objects[(BUCKET, "k")][0] == b"old\n"
    assert time.monotonic() - started < 10, "the backoff is not bounded"


def test_b2_threads(monkeypatch: pytest.MonkeyPatch, live: FakeS3) -> None:
    real = live.get_object

    def slow_get(**kwargs: Any) -> Any:
        reply = real(**kwargs)
        time.sleep(0.002)  # widens the read-to-write window, so writers do collide
        return reply

    monkeypatch.setattr(live, "get_object", slow_get)
    ids = [f"w{worker}-{n}" for worker in range(6) for n in range(4)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda rid: _bench_store().append(_record(run_id=rid)), ids))
    assert _ids(_bench_store()) == sorted(ids) and CELL_KEY in {k for _, k in live.objects}


@pytest.mark.parametrize("error", S3_ERRORS, ids=["denied", "no-bucket", "404", "network"])
@pytest.mark.parametrize("method", ["get_object", "put_object"])
def test_b2_fatal(monkeypatch: Any, fake: FakeS3, method: str, error: Exception) -> None:
    store = runs_paths.S3RunsStore(fake, BUCKET)
    _seed(fake, "k", b"old\n")
    _fail_on(monkeypatch, fake, method, "k", error)
    with pytest.raises(type(error)) as err:
        store.append_bytes("k", b"new\n")
    assert err.value is error and fake.objects[(BUCKET, "k")][0] == b"old\n"
    assert _calls(fake, "put_object") == (1 if method == "put_object" else 0)


@pytest.mark.parametrize("etag", [None, ""], ids=["omitted", "blank"])
def test_b2_no_etag(monkeypatch: Any, fake: FakeS3, etag: str | None) -> None:
    store = runs_paths.S3RunsStore(fake, BUCKET)
    _seed(fake, "k", b"old\n")
    fake.omit_etag = True
    if etag is not None:
        real = fake.get_object
        monkeypatch.setattr(fake, "get_object", lambda **kw: {**real(**kw), "ETag": etag})
    with pytest.raises(RuntimeError):
        store.append_bytes("k", b"new\n")
    assert not _calls(fake, "put_object") and fake.objects[(BUCKET, "k")][0] == b"old\n"


def test_b2_read_all_skips_damaged_lines_only(live: FakeS3) -> None:
    half = _record(run_id="half").model_dump_json().encode()[:40]
    _seed(
        live, CELL_KEY, _record(run_id="a"), b"\n{}\n\xff\xfe\n", _record(run_id="b"), half, b"\xc3"
    )
    assert _ids(_bench_store()) == ["a", "b"]


def test_b4_prefix_isolation(live: FakeS3) -> None:
    _seed(live, "benchmarks/b1/records.jsonl", _record(run_id="r1"))
    _seed(live, "benchmarks/b1/sub/x.jsonl", _record(run_id="r2"))
    for key in "b10/records.jsonl b1-old/records.jsonl b1/report.md b1/grid.json b1/x.bak".split():
        _seed(live, f"benchmarks/{key}", _record(run_id="stray"))
    assert sorted(r.run_id for r in report._read_all("b1", None)) == ["r1", "r2"]
    assert len(report.list_record_files("b1")) == 2


def test_b4_every_reader_follows_every_page(live: FakeS3) -> None:
    live.max_keys = 1
    drifted = "_drift/2026-07-04"
    for n, bench in enumerate(("b1", "b1", "b1", "b2", drifted)):
        _seed(live, f"benchmarks/{bench}/c{n}.jsonl", _record(run_id=f"r{n}", bench=bench))
        _seed(live, f"pipeline/r{n}/summary.json", _run_id_summary(f"r{n}"))
    everyone = [f"r{n}" for n in range(5)]
    assert sorted(r.run_id for r in report._read_all("b1", None)) == everyone[:3]
    assert [r.run_id for r in report._read_all(drifted, None)] == ["r4"]
    assert sorted(r.run_id for r in report.scan_case_records("c1")) == everyone
    assert sorted(r.run_id for r in evidence.load_evidence(all_=True).records) == everyone
    assert {r.run_id for r in decisions.decisions_from_exports()} == set(everyone)
    assert [s.run_id for s in evidence.load_run_summaries()[0]] == everyone


def test_b5_score(tmp_path: Path, fake: FakeS3, roots: dict[str, Path]) -> None:
    ev = evidence.Evidence(
        records=[_record()], summaries=[_summary()], selector="b1", notes=["dégradé: ünï"]
    )
    weights = score.load_config_weights()
    score.write_score(ev, tmp_path / "out", weights)
    want = _tree(tmp_path / "out")
    rendered = score.render_score_files(ev, weights)
    assert {name: text.encode() for name, text in rendered} == want
    store = runs_paths.S3RunsStore(fake, BUCKET)
    uris = score.write_score_to_s3(ev, "benchmarks/b1/score", weights, store)
    assert _s3_tree(fake, "benchmarks/b1/score/") == want
    assert sorted(uris) == sorted(f"s3://{BUCKET}/benchmarks/b1/score/{n}" for n in want)


def test_b7_out_stays_local(live: FakeS3, tmp_path: Path) -> None:
    _seed(live, "benchmarks/b1/records.jsonl", _record())
    printed = cli.dispatch_score(bench="b1", out=str(tmp_path / "out")).splitlines()
    assert printed and all(Path(p).is_file() for p in printed)
    assert not _calls(live, "put_object") and _calls(live, "get_object")


def test_b3_drift_writes_to_s3(live: FakeS3) -> None:
    class History:
        async def list_completed(self, hours: int) -> list[tuple[str, None]]:
            return [("run-1", None)]

        async def fetch_history(self, run_id: str) -> list[dict[str, Any]]:
            done = {"event_type": "ActivityTaskCompleted", "activity": "run_coding_task"}
            return [{**done, "result": {"exit_code": 0}, "timestamp": T0.isoformat()}]

    harvester = drift.DriftHarvester(History(), bench_run_id="_drift/2026-07-04")
    assert asyncio.run(harvester.harvest_since(24)) == 1
    body = live.objects[(BUCKET, "benchmarks/_drift/2026-07-04/records.jsonl")][0]
    assert json.loads(body)["run_id"] == "run-1" and not list(Path.cwd().iterdir())


def test_b8_smoke(monkeypatch: pytest.MonkeyPatch, live: FakeS3, tmp_path: Path) -> None:
    for name in ("a.jsonl", "b.jsonl", "report.md"):
        _seed(live, f"benchmarks/b1/{name}", _record())
    seen: list[int] = []
    monkeypatch.setattr(cli, "check_smoke", lambda records, files, n: seen.append(len(files)) or [])
    cli.dispatch_smoke(run_fn=lambda case_file: "b1", ops_dir=str(tmp_path / "ops"))
    assert seen == [2]
