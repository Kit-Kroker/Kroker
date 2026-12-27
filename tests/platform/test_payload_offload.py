"""027 T110 (stage BE-1): Temporal payload offload, the codec on the one converter.

The contract is .workspace/tmp/be1-executor/t110/contract.md. Round A (qa-happy) wrote the shared
ground and h01-h12 and t01; Round B (qa-chaos) appended c01-c10, t02 and d01-d02 (d03 did not fit).
The file pins the codec on sdlc_data_converter, the strict 1 MiB threshold with the 2 MiB guard
ahead of it, the reference and its refusals, both stores, a 1.5 MiB run that replays green without
touching a stored file (t01), a history from before the offload (t02) and the real server (d01,
d02). Every test was RED on the tree at f13c5623, before the module existed: its first off() or
conv() raised ModuleNotFoundError. The `backend` fixture (local, s3) only sets the environment;
the s3 fake is armed inside each test, after its off() call, so a FAIL is never a setup ERROR.
"""

import asyncio
import hashlib
import importlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import boto3
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError
from pydantic import BaseModel
from temporalio import activity, workflow
from temporalio.api.common.v1 import Payload
from temporalio.contrib.pydantic import PydanticPayloadConverter, pydantic_data_converter
from temporalio.converter import DataConverter
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner, Worker

MIB = 1024 * 1024
SIZE = 3 * MIB // 2  # 1.5 MiB: above the threshold, under the 2 MiB guard
BACKENDS = ["local", "s3"]
S3_ENV = {
    "SDLC_S3_ENDPOINT": "https://s3.example.invalid",
    "SDLC_S3_ACCESS_KEY": "AKIA-QA-ACCESS",
    "SDLC_S3_SECRET_KEY": "QA-SECRET-VALUE",
    "SDLC_S3_BUCKET": "artifacts",
    "SDLC_S3_PAYLOAD_BUCKET": "payloads",
}
TASK_QUEUE = "t110-offload"
RPC_CAP_S = 30  # any single client RPC
RESULT_CAP_S = 120  # the offloaded run completes in seconds; this is a tripwire


def off() -> Any:
    """sdlc.storage.payload_offload, imported here so that each test is counted RED on its own."""
    return importlib.import_module("sdlc.storage.payload_offload")


def conv() -> Any:
    """sdlc.converter, imported lazily for the same reason."""
    return importlib.import_module("sdlc.converter")


def raw(data: bytes, encoding: bytes = b"json/plain", **extra: bytes) -> Payload:
    return Payload(metadata={"encoding": encoding, **extra}, data=data)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def codec() -> Any:
    return conv().sdlc_data_converter.payload_codec


def _forget() -> None:
    module = sys.modules.get("sdlc.storage.payload_offload")
    if module is not None:
        module.forget_stores()


def _payloads(message: Any) -> Iterator[Payload]:
    """Every Payload in a protobuf message, at any depth. A repeated field of this protobuf build
    is iterable but has no ``__iter__`` attribute: read it through ``list()``."""
    for _, value in message.ListFields():
        if hasattr(value, "DESCRIPTOR"):
            items = [value]
        elif isinstance(value, (str, bytes, int, float)):
            continue
        else:
            items = list(value)
        for item in items:
            if getattr(item, "DESCRIPTOR", None) is None:
                continue
            if item.DESCRIPTOR.full_name == "temporal.api.common.v1.Payload":
                yield item
            else:
                yield from _payloads(item)


def _mtimes(root: Path) -> dict[Path, int]:
    return {p: p.stat().st_mtime_ns for p in root.rglob("*") if p.is_file()}


class _Note(BaseModel):
    text: str


class FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data

    def close(self) -> None:
        return None


class FakeS3:
    """An in-memory S3: buckets of keys, every call logged, a ClientError armed per method."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.calls: list[tuple[str, str, str]] = []
        self.armed: dict[str, Exception] = {}

    def _enter(self, method: str, bucket: str, key: str) -> None:
        self.calls.append((method, bucket, key))
        error = self.armed.pop(method, None)
        if error is not None:
            raise error

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        self._enter("head_object", Bucket, Key)
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")
        return {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> dict[str, Any]:
        self._enter("put_object", Bucket, Key)
        self.objects[(Bucket, Key)] = Body
        return {}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        self._enter("get_object", Bucket, Key)
        if (Bucket, Key) not in self.objects:
            code = {"Error": {"Code": "NoSuchKey", "Message": "The specified key does not exist."}}
            raise ClientError(code, "GetObject")
        return {"Body": FakeBody(self.objects[(Bucket, Key)])}

    def delete_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        self._enter("delete_object", Bucket, Key)
        self.objects.pop((Bucket, Key), None)
        return {}


@dataclass
class Setup:
    kind: str
    fake: FakeS3
    root: Path
    monkeypatch: pytest.MonkeyPatch

    def arm(self) -> None:
        """Under s3, the module's client is the fake. Called after off(), never in a fixture."""
        if self.kind == "s3":
            self.monkeypatch.setattr(off(), "client_from_env", lambda: self.fake)

    def objects(self) -> dict[str, bytes]:
        """The payload objects by key: the local folder, or the payloads bucket."""
        if self.kind == "local":
            folder = self.root / "payloads"
            return {p.name: p.read_bytes() for p in folder.iterdir()} if folder.is_dir() else {}
        return {k: v for (bucket, k), v in self.fake.objects.items() if bucket == "payloads"}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in list(os.environ):
        if name.startswith(("SDLC_", "AWS_")):
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path / "artifacts"))


@pytest.fixture(autouse=True)
def _fresh_stores() -> Iterator[None]:
    _forget()
    yield
    _forget()


@pytest.fixture(params=BACKENDS)
def backend(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Setup:
    """The environment of one backend: local (SDLC_ARTIFACT_BACKEND=local) or s3 (the five
    variables). Only the environment is set here; see Setup.arm()."""
    if request.param == "local":
        monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "local")
    else:
        monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "s3")
        for name, value in S3_ENV.items():
            monkeypatch.setenv(name, value)
    return Setup(request.param, FakeS3(), tmp_path / "artifacts", monkeypatch)


# --- temporal: the workflow and activity of t01 (module level, importing nothing from the module)


@activity.defn
async def _bulk(value: str) -> str:
    return "R" * SIZE if value == "S" * SIZE else "wrong-input"


@workflow.defn
class _OffloadWorkflow:
    def __init__(self) -> None:
        self.signalled: str | None = None

    @workflow.signal
    def feed(self, value: str) -> None:
        self.signalled = value

    @workflow.run
    async def run(self, value: str) -> str:
        await workflow.wait_condition(lambda: self.signalled is not None)
        return await workflow.execute_activity(
            _bulk, self.signalled, start_to_close_timeout=timedelta(seconds=60)
        )


# --- shared ground above; Round A (qa-happy) below ---------------------------------------------


def test_h01_the_codec_is_on_the_converter_and_small_values_stay_byte_identical():
    mod = off()
    dc = conv().sdlc_data_converter
    assert isinstance(dc.payload_codec, mod.PayloadOffloadCodec)
    cls = dc.payload_converter_class
    assert issubclass(cls, PydanticPayloadConverter) and cls is not PydanticPayloadConverter
    small = {"a": [1, 2], "b": "text"}
    plain = DataConverter(payload_converter_class=cls)
    want = [p.SerializeToString() for p in plain.payload_converter.to_payloads([small])]
    got = [p.SerializeToString() for p in dc.payload_converter.to_payloads([small])]
    assert got == want


def test_h02_above_the_threshold_the_codec_answers_a_reference_and_decodes_the_original(backend):
    mod = off()
    backend.arm()
    data = b"x" * (mod.PAYLOAD_OFFLOAD_THRESHOLD_BYTES + 1)
    original = raw(data, note=b"kept")
    (ref,) = run(codec().encode([original]))
    assert ref.metadata["encoding"] == mod.REF_ENCODING
    assert len(ref.data) < 1024
    body = json.loads(ref.data)
    assert body["sha256"] == hashlib.sha256(data).hexdigest()
    assert body["size"] == len(data)
    (back,) = run(codec().decode([ref]))
    assert back.data == data
    assert dict(back.metadata) == dict(original.metadata)


def test_h03_the_boundary_is_strict_and_at_the_threshold_nothing_is_called(backend):
    mod = off()
    backend.arm()
    assert mod.PAYLOAD_OFFLOAD_THRESHOLD_BYTES == MIB
    at = raw(b"y" * MIB)
    (same,) = run(codec().encode([at]))
    assert same.SerializeToString() == at.SerializeToString()
    assert backend.objects() == {}
    assert backend.fake.calls == []
    (ref,) = run(codec().encode([raw(b"y" * (MIB + 1))]))
    assert ref.metadata["encoding"] == mod.REF_ENCODING


def test_h04_the_guard_runs_before_any_codec_and_the_store_sees_nothing(backend):
    off()
    backend.arm()
    dc = conv().sdlc_data_converter
    huge = "x" * (2 * MIB)
    with pytest.raises(conv().PayloadTooLargeError) as direct:
        dc.payload_converter.to_payload(huge)
    assert conv().CLAIM_CHECK_HINT in str(direct.value)
    with pytest.raises(conv().PayloadTooLargeError) as encoded:
        run(dc.encode([huge]))
    assert conv().CLAIM_CHECK_HINT in str(encoded.value)
    assert backend.objects() == {}
    assert backend.fake.calls == []


def test_h05_the_blob_is_in_the_store_under_its_hash(backend):
    off()
    backend.arm()
    data = b"z" * (MIB + 7)
    digest = hashlib.sha256(data).hexdigest()
    run(codec().encode([raw(data)]))
    assert backend.objects() == {digest: data}
    if backend.kind == "s3":
        assert backend.fake.calls == [
            ("head_object", "payloads", digest),
            ("put_object", "payloads", digest),
        ]


def test_h06_the_same_bytes_twice_is_one_object_and_one_reference(backend):
    off()
    backend.arm()
    payload = raw(b"q" * (MIB + 1))
    (first,) = run(codec().encode([payload]))
    (second,) = run(codec().encode([payload]))
    assert first.SerializeToString() == second.SerializeToString()
    assert len(backend.objects()) == 1
    if backend.kind == "s3":
        assert [c[0] for c in backend.fake.calls] == ["head_object", "put_object", "head_object"]


def test_h07_the_original_metadata_travels_with_a_pydantic_and_a_raw_payload(backend):
    off()
    backend.arm()
    model = conv().sdlc_data_converter.payload_converter.to_payload(_Note(text="n" * (MIB + 5)))
    assert model.metadata["encoding"] == b"json/plain"
    blob = raw(b"\x00\x01" * MIB, encoding=b"binary/plain", note=b"kept")
    for original in (model, blob):
        (ref,) = run(codec().encode([original]))
        (back,) = run(codec().decode([ref]))
        assert back.data == original.data
        assert dict(back.metadata) == dict(original.metadata)


def test_h08_what_is_not_ours_passes_through_decode_as_the_same_objects(backend):
    off()
    backend.arm()
    plain = raw(b'"hi"')
    protobuf = raw(b"{}", encoding=b"json/protobuf")
    out = run(codec().decode([plain, protobuf]))
    assert out[0] is plain and out[1] is protobuf


def test_h09_the_converter_round_trips_a_big_value_and_to_payloads_stays_as_today(backend):
    off()
    backend.arm()
    dc = conv().sdlc_data_converter
    big = "k" * (MIB + 100)
    encoded = run(dc.encode([big]))
    (value,) = run(dc.decode(encoded, [str]))
    assert value == big
    small = {"n": 1}
    today = pydantic_data_converter.payload_converter.to_payloads([small])
    got = dc.payload_converter.to_payloads([small])
    assert [p.SerializeToString() for p in got] == [p.SerializeToString() for p in today]


def test_h10_the_switch_answers_local_or_s3_and_refuses_the_rest(monkeypatch):
    mod = off()
    art = importlib.import_module("sdlc.artifacts.store")
    assert mod.BACKEND_ENV == art.BACKEND_ENV
    assert mod.backend({}) == "local"
    assert mod.backend({"SDLC_ARTIFACT_BACKEND": "local"}) == "local"
    assert mod.backend({"SDLC_ARTIFACT_BACKEND": "s3"}) == "s3"
    for bad in ("", "   ", "Ledger"):
        with pytest.raises(mod.PayloadOffloadConfigError) as refused:
            mod.backend({"SDLC_ARTIFACT_BACKEND": bad})
        assert "SDLC_ARTIFACT_BACKEND" in str(refused.value)
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "Ledger")
    with pytest.raises(mod.PayloadOffloadConfigError):
        mod.backend()
    monkeypatch.delenv("SDLC_ARTIFACT_BACKEND")
    assert mod.backend() == "local"
    assert isinstance(mod.payload_store(), mod.LocalPayloadStore)
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "s3")
    for name, value in S3_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(mod, "client_from_env", lambda: FakeS3())
    store = mod.payload_store()
    assert isinstance(store, mod.S3PayloadStore) and store.bucket == "payloads"


def test_h11_the_store_modules_import_no_app_package_and_no_client_library(tmp_path):
    off()
    code = (
        "import sys, sdlc.converter, sdlc.storage.payload_offload\n"
        "banned = ('sdlc.artifacts', 'sdlc.memory', 'sdlc.board', 'sdlc.harness', 'boto3', "
        "'botocore')\n"
        "print([m for m in sys.modules if m.startswith(banned)])\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True,
        timeout=120, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "[]", done.stdout
    assert list(tmp_path.iterdir()) == [], "importing created a directory"
    grimp = importlib.import_module("grimp")
    graph = grimp.build_graph("sdlc")
    for importer in ("sdlc.converter", "sdlc.storage.payload_offload"):
        for package in ("sdlc.artifacts", "sdlc.memory", "sdlc.board", "sdlc.harness"):
            chain = graph.find_shortest_chain(importer=importer, imported=package)
            assert chain is None, f"{importer} reaches {package}: {chain}"


def test_h12_the_boot_refuses_a_broken_s3_setup_by_name_and_passes_a_whole_one(monkeypatch):
    mod = off()
    assert mod.check_payload_offload_config({}) is None
    without = {k: v for k, v in S3_ENV.items() if k != "SDLC_S3_ENDPOINT"}
    with pytest.raises(mod.PayloadOffloadConfigError) as missing:
        mod.check_payload_offload_config({"SDLC_ARTIFACT_BACKEND": "s3", **without})
    assert "SDLC_S3_ENDPOINT" in str(missing.value)
    full = {"SDLC_ARTIFACT_BACKEND": "s3", **S3_ENV}
    assert mod.check_payload_offload_config(full) is None
    with pytest.raises(mod.PayloadOffloadConfigError) as same:
        mod.check_payload_offload_config({**full, "SDLC_S3_PAYLOAD_BUCKET": "artifacts"})
    assert "SDLC_S3_PAYLOAD_BUCKET" in str(same.value)
    worker = importlib.import_module("sdlc.worker")
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "s3")
    for name, value in without.items():
        monkeypatch.setenv(name, value)
    started = time.monotonic()
    with pytest.raises(SystemExit) as booted:
        run(asyncio.wait_for(worker.main(), timeout=15))
    assert time.monotonic() - started < 15
    assert "SDLC_S3_ENDPOINT" in str(booted.value)


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t01_a_1_5_mib_run_is_offloaded_and_replays_green_with_no_file_touched(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    off()
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "local")
    root = tmp_path / "artifacts"
    dc = conv().sdlc_data_converter
    plugin = importlib.import_module("sdlc.agents.runner").SdlcPydanticAIPlugin()
    result, history = await _drive(dc, plugin)
    assert result == "R" * SIZE
    in_history = [p for ev in history.events for p in _payloads(ev)]
    refs = [p for p in in_history if p.metadata.get("encoding") == off().REF_ENCODING]
    assert len(refs) >= 4, f"expected the bulk values as references in history, found {len(refs)}"
    assert not [p for p in in_history if len(p.data) >= MIB], "bulk bytes reached the history"
    for payload in refs:
        assert len(payload.data) < 1024
        ref = json.loads(payload.data)
        blob = root / "payloads" / ref["sha256"]
        assert hashlib.sha256(blob.read_bytes()).hexdigest() == ref["sha256"]
    before = _mtimes(root)
    await _replayer(dc, plugin).replay_workflow(history)
    assert _mtimes(root) == before, "a replay touched a stored file"


# --- Round B (qa-chaos): refusals, adversarial cases, the in-flight history, docker --------------

NAME = "kroker-test-t110-rustfs"
IMAGE = "rustfs/rustfs:1.0.7"
INIT = Path(__file__).resolve().parents[2] / "deploy" / "rustfs" / "init.sh"
RC_WRAP = (
    "/bin/sh",
    "-c",
    'd=$(mktemp -d) || exit 1; trap \'rm -rf "$d"\' EXIT; RC_CONFIG_DIR=$d /usr/bin/rc "$@"',
    "rc",
)
DENIED = ("AccessDenied", "403")
VOLUME_OF: dict[str, str] = {}  # the container's anonymous /data volume, for the leak guard
needs_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")


@dataclass
class Rustfs:
    """One RustFS 1.0.7 container: its endpoint, its root login and two service logins."""

    endpoint: str
    root: tuple[str, str]
    payloads: tuple[str, str] = ("", "")  # holds kroker-payloads-rw alone
    artifacts: tuple[str, str] = ("", "")  # holds kroker-artifacts-rw alone

    def client(self, login: tuple[str, str] | None = None) -> Any:
        key, secret = login or self.root
        config = Config(signature_version="s3v4", s3={"addressing_style": "path"})
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            region_name="us-east-1",
            aws_access_key_id=key,
            aws_secret_access_key=secret,
            config=config,
        )

    def env(self, login: tuple[str, str]) -> dict[str, str]:
        pair = dict(zip(("SDLC_S3_ACCESS_KEY", "SDLC_S3_SECRET_KEY"), login, strict=True))
        return {"SDLC_S3_ENDPOINT": self.endpoint, **pair, "SDLC_S3_BUCKET": "artifacts",
                "SDLC_S3_PAYLOAD_BUCKET": "payloads"}  # fmt: skip


def _s3_env(monkeypatch: pytest.MonkeyPatch, values: dict[str, str]) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "s3")
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def _drop(setup: Setup, key: str) -> None:
    if setup.kind == "local":
        (setup.root / "payloads" / key).unlink()
    else:
        setup.fake.delete_object(Bucket="payloads", Key=key)


def _put(setup: Setup, key: str, data: bytes) -> None:
    if setup.kind == "local":
        (setup.root / "payloads" / key).write_bytes(data)
    else:
        setup.fake.objects[("payloads", key)] = data


def _ref_key(ref: Payload) -> str:
    return json.loads(ref.data)["sha256"]


class _Recording:
    """A payload store of the test's own: it keeps the bytes and the thread of every call."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.threads: list[int] = []

    def put_if_absent(self, key: str, data: bytes) -> str:
        self.threads.append(threading.get_ident())
        self.objects.setdefault(key, data)
        return f"file:///recording/payloads/{key}"

    def get(self, uri: str, key: str) -> bytes:
        self.threads.append(threading.get_ident())
        return self.objects[key]


async def _drive(dc: Any, plugin: Any) -> tuple[Any, Any]:
    """The t01 run: one workflow, one signal, one activity, on a dev server with converter dc.

    Unsandboxed, like _replayer below: the sandbox refuses this module's imports (boto3, the
    testing tools). The codec runs outside the sandbox, so the coverage is the same.
    """
    async with await WorkflowEnvironment.start_local(data_converter=dc) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[_OffloadWorkflow],
            activities=[_bulk],
            plugins=[plugin],
            workflow_runner=UnsandboxedWorkflowRunner(),
        ):
            handle = await env.client.start_workflow(
                _OffloadWorkflow.run,
                "S" * SIZE,
                id=f"t110-offload-{uuid.uuid4()}",
                task_queue=TASK_QUEUE,
            )
            await asyncio.wait_for(handle.signal(_OffloadWorkflow.feed, "S" * SIZE), RPC_CAP_S)
            result = await asyncio.wait_for(handle.result(), RESULT_CAP_S)
            history = await asyncio.wait_for(handle.fetch_history(), RPC_CAP_S)
    return result, history


def _replayer(dc: Any, plugin: Any) -> Replayer:
    """The replayer of that run, on the unsandboxed runner for the same reason as _drive."""
    return Replayer(
        workflows=[_OffloadWorkflow],
        data_converter=dc,
        plugins=[plugin],
        workflow_runner=UnsandboxedWorkflowRunner(),
    )


def test_c01_a_missing_blob_is_a_reference_error_that_names_the_key(backend):
    mod = off()
    backend.arm()
    (ref,) = run(codec().encode([raw(b"m" * (MIB + 1))]))
    key = _ref_key(ref)
    _drop(backend, key)
    with pytest.raises(mod.PayloadRefError) as gone:
        run(codec().decode([ref]))
    assert key in str(gone.value)


def test_c02_a_corrupt_blob_is_refused_with_both_hashes_and_never_shows_its_bytes(backend):
    mod = off()
    backend.arm()
    (ref,) = run(codec().encode([raw(b"c" * (MIB + 1))]))
    key = _ref_key(ref)
    canary = b"QA-CANARY-" + b"7" * 40
    other = b"d" * MIB + canary
    _put(backend, key, other)
    with pytest.raises(mod.PayloadRefError) as corrupt:
        run(codec().decode([ref]))
    text = str(corrupt.value)
    assert key in text and hashlib.sha256(other).hexdigest() in text
    assert canary.decode() not in text


def test_c03_another_stores_reference_is_refused_before_any_read(backend):
    mod = off()
    backend.arm()
    key = hashlib.sha256(b"c03").hexdigest()
    foreign = {
        "local": [f"s3://payloads/{key}", f"s3://other/{key}"],
        "s3": [f"s3://other/{key}", f"file:///elsewhere/payloads/{key}"],
    }[backend.kind]
    store = mod.payload_store()
    before = list(backend.fake.calls)
    for uri in foreign:
        with pytest.raises(mod.PayloadRefError):
            store.get(uri, key)
    assert backend.fake.calls == before


def test_c04_a_malformed_reference_is_refused_and_nothing_is_read(backend):
    mod = off()
    backend.arm()
    data = b"m" * 8
    key = hashlib.sha256(data).hexdigest()
    uri = mod.payload_store().put_if_absent(key, data)
    good = {"v": 1, "uri": uri, "sha256": key, "size": len(data), "metadata": {}}
    broken = [
        {**good, "v": 2},
        {**good, "v": True},
        {**good, "sha256": key[:63]},
        {**good, "size": -1},
        {**good, "metadata": {"k": "!!!"}},
        {k: v for k, v in good.items() if k != "v"},
        {k: v for k, v in good.items() if k != "uri"},
    ]
    bodies = [b"not json"] + [json.dumps(body).encode() for body in broken]
    before = list(backend.fake.calls)
    for body in bodies:
        with pytest.raises(mod.PayloadRefError):
            run(codec().decode([raw(body, encoding=mod.REF_ENCODING)]))
    assert backend.fake.calls == before


def test_c05_a_broken_s3_setup_is_refused_by_name_and_never_falls_back(monkeypatch, tmp_path):
    mod = off()
    good = {"SDLC_ARTIFACT_BACKEND": "s3", **S3_ENV}
    required = ("SDLC_S3_ENDPOINT", "SDLC_S3_ACCESS_KEY", "SDLC_S3_SECRET_KEY")
    cases: list[tuple[dict[str, str], str]] = []
    for name in (*required, "SDLC_S3_PAYLOAD_BUCKET"):
        cases.append(({k: v for k, v in good.items() if k != name}, name))
        cases.append(({**good, name: "   "}, name))
    for endpoint in (
        "https://u:p@s3.example.invalid",
        "https://s3.example.invalid/?q=1",
        "ftp://s3.example.invalid",
        "https://s3 example.invalid",
    ):
        cases.append(({**good, "SDLC_S3_ENDPOINT": endpoint}, "SDLC_S3_ENDPOINT"))
    cases.append(({**good, "SDLC_S3_PAYLOAD_BUCKET": "pay/loads"}, "SDLC_S3_PAYLOAD_BUCKET"))
    for env, name in cases:
        with pytest.raises(mod.PayloadOffloadConfigError) as refused:
            mod.check_payload_offload_config(env)
        text = str(refused.value)
        assert name in text, text
        assert S3_ENV["SDLC_S3_SECRET_KEY"] not in text
        if env.get(name, "").strip():
            assert env[name] not in text, text
    _s3_env(monkeypatch, S3_ENV)
    monkeypatch.setenv("SDLC_S3_ENDPOINT", "ftp://s3.example.invalid")
    with pytest.raises(mod.PayloadOffloadConfigError):
        run(codec().encode([raw(b"b" * (MIB + 1))]))
    assert not (tmp_path / "artifacts").exists(), "a broken s3 setup wrote to a folder"


def test_c06_the_mirrored_settings_and_root_still_equal_t108s_and_the_runs_paths(monkeypatch):
    mod = off()
    s3 = importlib.import_module("sdlc.artifacts.s3")
    runs = importlib.import_module("sdlc.runs_paths")
    names = "ENDPOINT_ENV ACCESS_KEY_ENV SECRET_KEY_ENV REGION_ENV DEFAULT_REGION"
    for name in (*names.split(), "CONNECT_TIMEOUT_S", "READ_TIMEOUT_S", "TOTAL_MAX_ATTEMPTS"):
        assert getattr(mod, name) == getattr(s3, name), name
    monkeypatch.delenv("SDLC_ARTIFACT_ROOT")
    shapes = (
        {},
        {"SDLC_RUNS_ROOT": "/srv/runs"},
        {"SDLC_EXPORT_ROOT": "/srv/export"},
        {"SDLC_EXPORT_ROOT": "/srv/export", "SDLC_RUNS_ROOT": "/srv/runs"},
    )
    for shape in shapes:
        monkeypatch.delenv("SDLC_EXPORT_ROOT", raising=False)
        monkeypatch.delenv("SDLC_RUNS_ROOT", raising=False)
        for name, value in shape.items():
            monkeypatch.setenv(name, value)
        assert mod.local_root(dict(shape)) == runs.export_root(), shape
    artifact = {"SDLC_ARTIFACT_ROOT": "/srv/artifacts", "SDLC_EXPORT_ROOT": "/srv/export"}
    assert mod.local_root(artifact) == "/srv/artifacts"


def test_c07_a_store_error_propagates_and_is_never_a_reference_error(backend):
    mod = off()
    backend.arm()
    if backend.kind == "s3":
        denied = {"Error": {"Code": "AccessDenied", "Message": "Access Denied"}}
        backend.fake.armed["put_object"] = ClientError(denied, "PutObject")
        error: type[Exception] = ClientError
    else:
        backend.root.write_text("not a folder")  # the store cannot create its folder
        error = OSError
    with pytest.raises(error) as write:
        run(codec().encode([raw(b"e" * (MIB + 1))]))
    assert not isinstance(write.value, mod.PayloadRefError)
    if backend.kind == "local":
        backend.root.unlink()
    (ref,) = run(codec().encode([raw(b"f" * (MIB + 1))]))
    key = _ref_key(ref)
    if backend.kind == "s3":
        broken = {"Error": {"Code": "500", "Message": "Internal"}}
        backend.fake.armed["get_object"] = ClientError(broken, "GetObject")
    else:
        blob = backend.root / "payloads" / key
        blob.unlink()
        blob.mkdir()  # reading it now fails in the store
    with pytest.raises(error) as read:
        run(codec().decode([ref]))
    assert not isinstance(read.value, mod.PayloadRefError)


def test_c08_the_codec_calls_its_store_on_a_worker_thread_not_on_the_loop():
    mod = off()
    store = _Recording()
    own_codec = mod.PayloadOffloadCodec(store=store)

    async def through_the_loop() -> int:
        loop = threading.get_ident()
        (ref,) = await own_codec.encode([raw(b"t" * (MIB + 1))])
        await own_codec.decode([ref])
        return loop

    loop_thread = run(through_the_loop())
    assert len(store.threads) == 2
    assert loop_thread not in store.threads


def test_c09_twenty_payloads_at_once_are_twenty_objects_and_each_decodes_to_its_own(backend):
    off()
    backend.arm()
    payloads = [raw(bytes([i]) * SIZE) for i in range(20)]

    async def encode_all() -> list[Any]:
        return await asyncio.gather(*(codec().encode([p]) for p in payloads))

    refs = [ref for (ref,) in run(encode_all())]
    assert len(backend.objects()) == 20
    backs = run(codec().decode(refs))
    assert [b.data for b in backs] == [p.data for p in payloads]


def test_c10_a_reference_is_never_wrapped_again_even_above_the_threshold():
    mod = off()
    store = _Recording()
    ref = raw(b"r" * (MIB + 1), encoding=mod.REF_ENCODING)
    (out,) = run(mod.PayloadOffloadCodec(store=store).encode([ref]))
    assert out.SerializeToString() == ref.SerializeToString()
    assert store.threads == []


@pytest.mark.temporal
@pytest.mark.asyncio
async def test_t02_a_codecless_history_replays_green_under_the_codec(monkeypatch, tmp_path):
    mod = off()
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "local")
    root = tmp_path / "artifacts"
    dc = conv().sdlc_data_converter
    plugin = importlib.import_module("sdlc.agents.runner").SdlcPydanticAIPlugin()
    before = DataConverter(payload_converter_class=dc.payload_converter_class)  # no codec
    result, history = await _drive(before, plugin)
    assert result == "R" * SIZE
    threshold = mod.PAYLOAD_OFFLOAD_THRESHOLD_BYTES
    big = [p for ev in history.events for p in _payloads(ev) if len(p.data) > threshold]
    assert big, "the recorded history holds no payload above the threshold"
    await _replayer(dc, plugin).replay_workflow(history)
    # Replay re-runs the encode: an in-flight history's bulk payloads are stored again, by hash.
    blobs = sorted(p for p in (root / "payloads").glob("*") if p.is_file())
    assert blobs, "the replay of an in-flight history stored nothing"
    for blob in blobs:
        assert hashlib.sha256(blob.read_bytes()).hexdigest() == blob.name


@pytest.fixture(scope="module", autouse=True)
def _no_leaked_volume() -> Iterator[None]:
    """Fails the module if the container's anonymous /data volume outlived the container."""
    yield
    volume = VOLUME_OF.pop("data_volume", "")
    if not volume:
        return
    inspect = subprocess.run(["docker", "volume", "inspect", volume], capture_output=True)
    if inspect.returncode != 0:
        return
    subprocess.run(["docker", "volume", "rm", volume], capture_output=True, check=False)
    pytest.fail(f"the container's anonymous /data volume outlived its container: {volume[:12]}")


def _wait_ready(endpoint: str) -> None:
    for _ in range(120):
        try:
            with urllib.request.urlopen(f"{endpoint}/health/ready", timeout=2) as reply:
                if reply.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.25)
    pytest.fail(f"RustFS at {endpoint} never answered /health/ready with 200")


def _docker(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """One docker command with this process's environment plus env; the caller asserts."""
    merged = {**os.environ, **(env or {})}
    return subprocess.run(
        ["docker", *args], env=merged, capture_output=True, text=True, check=False
    )


def _login(box: Rustfs, user: str, policy: str) -> tuple[str, str]:
    """A service login made by the root login through rc inside the container."""
    secret = secrets.token_urlsafe(24)
    ak, sk = quote(box.root[0], safe=""), quote(box.root[1], safe="")
    env = {"RC_HOST_kroker": f"http://{ak}:{sk}@127.0.0.1:9000"}
    add = ("admin", "user", "add", "kroker", user, secret)
    attach = ("admin", "policy", "attach", "kroker", policy, "--user", user)
    for args in (add, attach):
        done = _docker("exec", "-e", "RC_HOST_kroker", NAME, *RC_WRAP, *args, env=env)
        assert done.returncode == 0, done.stderr
    return user, secret


@pytest.fixture(scope="module")
def rustfs() -> Iterator[Rustfs]:
    assert INIT.is_file(), f"missing {INIT}"
    root = ("kroker-root-qa", secrets.token_urlsafe(24))
    creds = {"RUSTFS_ACCESS_KEY": root[0], "RUSTFS_SECRET_KEY": root[1]}
    _docker("rm", "-f", "-v", NAME)
    started = _docker(
        "run", "-d", "--rm", "--name", NAME, "-p", "127.0.0.1:0:9000",
        "-v", f"{INIT}:/deploy/rustfs/init.sh:ro", "-e", "RUSTFS_ACCESS_KEY",
        "-e", "RUSTFS_SECRET_KEY", IMAGE, env=creds,
    )  # fmt: skip
    assert started.returncode == 0, started.stderr
    try:
        mount = '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}'
        VOLUME_OF["data_volume"] = _docker("inspect", "-f", mount, NAME).stdout.strip()
        port = _docker("port", NAME, "9000").stdout.splitlines()[0].rsplit(":", 1)[1]
        box = Rustfs(f"http://127.0.0.1:{port}", root)
        _wait_ready(box.endpoint)
        init_env = {**creds, "RUSTFS_ENDPOINT": "http://127.0.0.1:9000"}
        init = _docker(
            "exec", "-e", "RUSTFS_ENDPOINT", "-e", "RUSTFS_ACCESS_KEY", "-e", "RUSTFS_SECRET_KEY",
            NAME, "/bin/sh", "/deploy/rustfs/init.sh", env=init_env,
        )  # fmt: skip
        assert init.returncode == 0, init.stderr
        box.payloads = _login(box, "qa-payloads", "kroker-payloads-rw")
        box.artifacts = _login(box, "qa-artifacts", "kroker-artifacts-rw")
        yield box
    finally:
        # -v: the image declares VOLUME /data; an explicit rm keeps its anonymous volume.
        _docker("rm", "-f", "-v", NAME)


@needs_docker
@pytest.mark.docker
def test_d01_as_the_payloads_login_a_1_5_mib_value_lands_in_payloads_only(rustfs, monkeypatch):
    off()
    _s3_env(monkeypatch, rustfs.env(rustfs.payloads))
    data = b"d" * SIZE
    (ref,) = run(codec().encode([raw(data)]))
    (back,) = run(codec().decode([ref]))
    assert back.data == data
    root = rustfs.client()
    root.head_object(Bucket="payloads", Key=_ref_key(ref))
    assert root.list_objects_v2(Bucket="artifacts").get("KeyCount", 0) == 0


@needs_docker
@pytest.mark.docker
def test_d02_the_artifacts_login_alone_is_refused_the_payloads_bucket(rustfs, monkeypatch):
    mod = off()
    _s3_env(monkeypatch, rustfs.env(rustfs.payloads))
    (ref,) = run(codec().encode([raw(b"v" * SIZE)]))
    _s3_env(monkeypatch, rustfs.env(rustfs.artifacts))
    mod.forget_stores()
    with pytest.raises(ClientError) as refused:
        run(codec().encode([raw(b"w" * SIZE)]))
    assert refused.value.response["Error"]["Code"] in DENIED, refused.value
    with pytest.raises(ClientError) as read:
        run(codec().decode([ref]))
    assert read.value.response["Error"]["Code"] in DENIED, read.value
