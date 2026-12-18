"""027 T108 (stage BE-1): the artifact store's two backends, written before the code.

Contract: /tmp/opencode/be1-executor/t108/contract.txt. The S3 store runs against FakeS3, which
follows the S3 API, not the store's code. Runs without Docker and without network (fast tier).
"""

import asyncio
import hashlib
import importlib
import json
import os
import subprocess
import sys
import threading
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote

import pytest
from botocore.exceptions import (
    ClientError,
    EndpointConnectionError,
    InvalidChecksumConfigError,
    ProfileNotFound,
)

from sdlc.artifacts import capture, read, retention, store
from sdlc.core.models import ArtifactRef
from sdlc.harness.claude_code import ClaudeCodeHarness
from sdlc.memory.query_hash import SNAPSHOT_TAG

MP = pytest.MonkeyPatch
ROOT = Path(__file__).resolve().parents[2]
BUCKET_A, BUCKET_B = "bucket-a", "bucket-b"
ENDPOINT = "https://s3.example.invalid"
S3_ENV = {
    "SDLC_S3_ENDPOINT": ENDPOINT,
    "SDLC_S3_ACCESS_KEY": "AKIA-QA-ACCESS",
    "SDLC_S3_SECRET_KEY": "QA-SECRET-VALUE",
    "SDLC_S3_BUCKET": BUCKET_A,
}
ENV_VARS = ("SDLC_ARTIFACT_BACKEND", "SDLC_ARTIFACT_ROOT", "SDLC_S3_REGION", *S3_ENV)
SESSION_LINE = json.dumps(
    {"type": "result", "session_id": "abc", "result": "done", "usage": {"input_tokens": 1}}
)


class FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data

    def close(self) -> None:
        return None


class FakeS3:
    """The server: buckets of keys, answered as S3 answers. Several buckets at once."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.calls: list[tuple[str, str, str]] = []
        self.fail_next: Exception | None = None
        self.gate: threading.Event | None = None

    def _enter(self, method: str, bucket: str, key: str) -> None:
        self.calls.append((method, bucket, key))
        if self.gate is not None and not self.gate.wait(timeout=5):
            raise TimeoutError("the fake's gate never opened: the store blocked the loop")
        if self.fail_next is not None:
            error, self.fail_next = self.fail_next, None
            raise error

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> dict[str, Any]:
        self._enter("put_object", Bucket, Key)
        self.objects[(Bucket, Key)] = Body
        return {}

    def get_object(self, *, Bucket: str, Key: str) -> Mapping[str, Any]:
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
class Backend:
    store: Any
    stored: Callable[[str], bytes]  # the bytes stored at a relative path
    remove: Callable[[str], None]  # takes a stored object away behind the store's back
    foreign: Callable[[Path], list[str]]  # URIs this store does not own


@pytest.fixture(autouse=True)
def _clean_backend_env(monkeypatch: MP) -> None:
    ambient = [name for name in os.environ if name.startswith("AWS_")]
    for name in (*ENV_VARS, *ambient):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def fake() -> FakeS3:
    return FakeS3()


@pytest.fixture(params=["local", "s3"])
def backend(request: pytest.FixtureRequest, tmp_path: Path, fake: FakeS3) -> Backend:
    if request.param == "local":
        root = tmp_path / "local"
        return Backend(
            store=store.LocalFileStore(root=root),
            stored=lambda rel: (root / rel).read_bytes(),
            remove=lambda rel: (root / rel).unlink(),
            foreign=lambda victim: [f"https://example.invalid{victim}", "s3://bucket-a/k/x"],
        )
    s3 = importlib.import_module("sdlc.artifacts.s3")
    return Backend(
        store=s3.S3Store(fake, BUCKET_A),
        stored=lambda rel: fake.objects[(BUCKET_A, rel)],
        remove=lambda rel: fake.objects.pop((BUCKET_A, rel)),
        foreign=lambda victim: [
            victim.as_uri(),
            f"s3://{BUCKET_B}/k/x",
            f"s3://{BUCKET_A}",
            f"s3://{BUCKET_A}/",
        ],
    )


def set_env(monkeypatch: MP, name: str, value: str | None) -> None:
    if value is None:
        monkeypatch.delenv(name, raising=False)
    else:
        monkeypatch.setenv(name, value)


def set_all(monkeypatch: MP, **changes: str) -> None:
    for name, value in {**S3_ENV, **changes}.items():
        monkeypatch.setenv(name, value)


def ref_of(uri: str, kind: str = "diff", sha256: str | None = None) -> ArtifactRef:
    return ArtifactRef(kind=kind, uri=uri, sha256=sha256)


def s3_store_on(fake: FakeS3) -> Any:
    return s3_module().S3Store(fake, BUCKET_A)


def error_of(code: str, message: str = "m", **more: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": message, **more}}, "GetObject")


def s3_module() -> Any:
    return importlib.import_module("sdlc.artifacts.s3")


def configure_s3(monkeypatch: MP, fake: FakeS3) -> None:
    set_all(monkeypatch)
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "s3")
    monkeypatch.setattr(s3_module(), "client_from_env", lambda: fake)


def real_client(monkeypatch: MP, region: str | None = None) -> Any:
    set_all(monkeypatch)
    if region is not None:
        monkeypatch.setenv("SDLC_S3_REGION", region)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIA-DECOY")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "DECOY-SECRET")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_ENDPOINT_URL", "https://decoy.example.invalid")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "DECOY-TOKEN")
    return s3_module().client_from_env()


# L1: the layout of a relative path.


def test_a_kind_without_a_folder_name_is_its_own_folder() -> None:
    assert store.relative_path("spec", "run-1", "s.md") == "run-1/spec/s.md"


@pytest.mark.parametrize(
    ("kind", "folder"),
    [
        ("harness_session", "sessions"),
        ("harness_session_digest", "sessions"),
        ("board_artifact", "artifacts"),
        ("board_evidence", "evidence"),
        ("recall_snapshot", "recall"),
        ("diff", "diffs"),
    ],
)
def test_each_named_kind_has_its_own_folder(kind: str, folder: str) -> None:
    assert store.relative_path(kind, "run-1", "x") == f"run-1/{folder}/x"


# L2, P1-P3: put.


def test_a_put_stores_its_bytes_at_the_relative_path(backend: Backend) -> None:
    backend.store.put("diff", "run-1", "t1.patch", b"patch")
    assert backend.stored("run-1/diffs/t1.patch") == b"patch"


def test_a_put_returns_a_ref_of_its_kind_with_the_sha256_of_the_data(backend: Backend) -> None:
    ref = backend.store.put("diff", "run-1", "t1.patch", b"patch")
    assert ref.kind == "diff"
    assert ref.sha256 == hashlib.sha256(b"patch").hexdigest()


def test_an_s3_put_returns_an_s3_uri_with_its_key_percent_encoded(fake: FakeS3) -> None:
    s3_store = s3_module().S3Store(fake, BUCKET_A)
    ref = s3_store.put("board_artifact", "run-1", "my file 100%é.txt", b"x")
    assert ref.uri == "s3://bucket-a/run-1/artifacts/my%20file%20100%25%C3%A9.txt"


def test_a_second_put_under_the_same_name_replaces_the_content(backend: Backend) -> None:
    backend.store.put("diff", "run-1", "t1.patch", b"first")
    ref = backend.store.put("diff", "run-1", "t1.patch", b"second")
    assert backend.store.get(ref) == b"second"


def test_a_put_of_empty_data_reads_back_as_empty_bytes(backend: Backend) -> None:
    ref = backend.store.put("diff", "run-1", "empty.patch", b"")
    assert backend.store.get(ref) == b""


# G1-G4: get.


def test_a_get_returns_exactly_the_bytes_put_under_any_name(backend: Backend) -> None:
    data = bytes(range(256))
    ref = backend.store.put("board_artifact", "run-1", "my file 100%é.txt", data)
    assert backend.store.get(ref) == data


def test_a_get_of_an_object_that_is_gone_raises_file_not_found(backend: Backend) -> None:
    ref = backend.store.put("diff", "run-1", "t1.patch", b"patch")
    backend.remove("run-1/diffs/t1.patch")
    with pytest.raises(FileNotFoundError):
        backend.store.get(ref)


def test_a_get_refuses_a_ref_the_store_does_not_own(backend: Backend, tmp_path: Path) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"keep")
    for uri in backend.foreign(victim):
        with pytest.raises(store.ForeignRefError):
            backend.store.get(ArtifactRef(kind="diff", uri=uri))


def test_an_s3_get_of_another_buckets_object_sends_no_request(fake: FakeS3) -> None:
    fake.objects[(BUCKET_B, "run-1/diffs/t1.patch")] = b"other"
    with pytest.raises(store.ForeignRefError):
        s3_module().S3Store(fake, BUCKET_A).get(
            ArtifactRef(kind="diff", uri="s3://bucket-b/run-1/diffs/t1.patch")
        )
    assert fake.calls == []


def test_a_get_ignores_the_kind_and_the_sha256_of_the_ref(backend: Backend) -> None:
    ref = backend.store.put("diff", "run-1", "t1.patch", b"patch")
    other = ArtifactRef(kind="anything", uri=ref.uri, sha256="0" * 64)
    assert backend.store.get(other) == b"patch"
    backend.store.delete(other)
    with pytest.raises(FileNotFoundError):
        backend.store.get(ref)


# D1-D3: delete.


def test_after_a_delete_get_raises_file_not_found(backend: Backend) -> None:
    ref = backend.store.put("diff", "run-1", "t1.patch", b"patch")
    backend.store.delete(ref)
    with pytest.raises(FileNotFoundError):
        backend.store.get(ref)


def test_a_delete_of_an_object_already_gone_is_not_an_error(backend: Backend) -> None:
    ref = backend.store.put("diff", "run-1", "t1.patch", b"patch")
    backend.store.delete(ref)
    backend.store.delete(ref)


def test_a_delete_refuses_a_ref_the_store_does_not_own_and_deletes_nothing(
    backend: Backend, tmp_path: Path
) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"keep")
    for uri in backend.foreign(victim):
        with pytest.raises(store.ForeignRefError):
            backend.store.delete(ArtifactRef(kind="diff", uri=uri))
    assert victim.read_bytes() == b"keep"


# S1-S2: the S3 store's three client methods, and its read errors.


def test_the_s3_store_calls_its_three_methods_on_its_own_bucket_only(fake: FakeS3) -> None:
    s3_store = s3_module().S3Store(fake, BUCKET_A)
    ref = s3_store.put("diff", "run-1", "t1.patch", b"patch")
    s3_store.get(ref)
    s3_store.delete(ref)
    key = "run-1/diffs/t1.patch"
    assert fake.calls == [
        ("put_object", BUCKET_A, key),
        ("get_object", BUCKET_A, key),
        ("delete_object", BUCKET_A, key),
    ]


@pytest.mark.parametrize(
    "error",
    [
        ClientError({"Error": {"Code": "AccessDenied", "Message": "Access Denied"}}, "GetObject"),
        ClientError({"Error": {"Code": "NoSuchBucket", "Message": "No such bucket"}}, "GetObject"),
        ConnectionError("the network is down"),
        error_of("AccessDenied", "NoSuchKey"),
        error_of("AccessDenied", Key="NoSuchKey"),
        error_of("404", "Not Found"),
        EndpointConnectionError(endpoint_url="http://x"),
        TimeoutError("slow"),
        RuntimeError("NoSuchKey"),
    ],
)
def test_an_s3_get_failure_other_than_no_such_key_is_raised_as_it_came(
    fake: FakeS3, error: BaseException
) -> None:
    fake.fail_next = error
    ref = ArtifactRef(kind="diff", uri="s3://bucket-a/run-1/diffs/t1.patch")
    with pytest.raises(type(error)) as caught:
        s3_module().S3Store(fake, BUCKET_A).get(ref)
    assert caught.value is error


def test_from_env_stores_into_the_bucket_the_variable_names(monkeypatch: MP, fake: FakeS3) -> None:
    configure_s3(monkeypatch, fake)
    monkeypatch.setenv("SDLC_S3_BUCKET", BUCKET_B)
    s3_module().S3Store.from_env().put("diff", "run-1", "t1.patch", b"patch")
    assert fake.objects[(BUCKET_B, "run-1/diffs/t1.patch")] == b"patch"


@pytest.mark.parametrize("variable", list(S3_ENV))
@pytest.mark.parametrize("value", [None, "", "   ", "\n"], ids=["missing", "empty", "blank", "nl"])
def test_from_env_names_a_required_variable_that_is_missing_empty_or_blank(
    monkeypatch: MP, fake: FakeS3, variable: str, value: str | None
) -> None:
    configure_s3(monkeypatch, fake)
    asked: list[int] = []
    monkeypatch.setattr(s3_module(), "client_from_env", lambda: asked.append(1) or fake)
    set_env(monkeypatch, variable, value)
    with pytest.raises(store.StoreConfigError) as caught:
        s3_module().S3Store.from_env()
    assert variable in str(caught.value)
    assert asked == []


@pytest.mark.parametrize(
    "endpoint",
    ["s3.example.invalid", "ftp://s3.example.invalid", "s3://h", "h:9000", "//h", "file:///x"]
    + ["HTTP://h", " http://h", "httpx://h"],
)
def test_from_env_refuses_an_endpoint_without_an_http_or_https_scheme(
    monkeypatch: MP, endpoint: str
) -> None:
    set_all(monkeypatch)
    monkeypatch.setenv("SDLC_S3_ENDPOINT", endpoint)
    with pytest.raises(store.StoreConfigError):
        s3_module().S3Store.from_env()


# S4: the real client, built from the same variables and nothing else.


def test_the_real_client_is_bound_to_the_sdlc_endpoint_and_region(monkeypatch: MP) -> None:
    client = real_client(monkeypatch, region="eu-west-1")
    assert client.meta.endpoint_url == ENDPOINT
    assert client.meta.region_name == "eu-west-1"


def test_the_real_client_signs_as_the_sdlc_access_key_with_no_ambient_token(
    monkeypatch: MP,
) -> None:
    # Credentials are not in S4's readable list, and botocore 1.44.23 has no public
    # accessor for them. A presigned URL is computed locally and is public evidence of
    # the signer's identity: its credential scope names the access key, and it would
    # carry a session token if one had ridden in from AWS_SESSION_TOKEN. The secret key
    # is paired with the access key by construction (both come from the same call).
    url = real_client(monkeypatch).generate_presigned_url(
        "get_object", Params={"Bucket": BUCKET_A, "Key": "k"}
    )
    assert url.startswith(ENDPOINT + "/" + BUCKET_A + "/k?")
    assert "Credential=AKIA-QA-ACCESS%2F" in url
    assert "X-Amz-Security-Token" not in url


def test_the_real_client_is_bounded_signs_v4_and_addresses_by_path(monkeypatch: MP) -> None:
    config = real_client(monkeypatch).meta.config
    assert config.connect_timeout == 10
    assert config.read_timeout == 60
    assert config.retries == {"mode": "standard", "total_max_attempts": 3}
    assert config.signature_version == "s3v4"
    assert config.s3["addressing_style"] == "path"


def test_no_repr_or_config_error_message_carries_a_key(monkeypatch: MP) -> None:
    set_all(monkeypatch)
    monkeypatch.setenv("SDLC_S3_ENDPOINT", "s3.example.invalid")
    with pytest.raises(store.StoreConfigError) as caught:
        s3_module().S3Store.from_env()
    for text in (str(caught.value), repr(caught.value)):
        assert "QA-SECRET-VALUE" not in text and "AKIA-QA-ACCESS" not in text
    monkeypatch.setenv("SDLC_S3_ENDPOINT", ENDPOINT)
    rendered = repr(s3_module().S3Store.from_env())
    assert "QA-SECRET-VALUE" not in rendered and "AKIA-QA-ACCESS" not in rendered


# C1-C3: the configured store.


def test_the_backend_variable_is_named_sdlc_artifact_backend() -> None:
    assert store.BACKEND_ENV == "SDLC_ARTIFACT_BACKEND"


@pytest.mark.parametrize("value", [None, "local"], ids=["unset", "local"])
def test_an_unset_or_local_backend_is_the_local_store(
    monkeypatch: MP, tmp_path: Path, value: str | None
) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path))
    if value is not None:
        monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", value)
    assert isinstance(store.artifact_store(), store.LocalFileStore)


def test_the_s3_value_is_the_s3_store_built_from_the_environment(
    monkeypatch: MP, fake: FakeS3, tmp_path: Path
) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path))
    configure_s3(monkeypatch, fake)
    assert isinstance(store.artifact_store(), s3_module().S3Store)


@pytest.mark.parametrize(
    "value", ["", "S3", "gcs", "local ", "Local", " s3", "s3\n", "local\n", " ", "none", "file"]
)
def test_an_unknown_backend_value_is_refused_naming_the_variable_the_value_and_the_two_allowed(
    monkeypatch: MP, value: str
) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", value)
    with pytest.raises(store.StoreConfigError) as caught:
        store.artifact_store()
    message = str(caught.value)
    assert "SDLC_ARTIFACT_BACKEND" in message and repr(value) in message
    assert "local" in message and "s3" in message


def test_a_broken_s3_configuration_is_refused_not_answered_by_the_local_store(
    monkeypatch: MP,
) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "s3")
    with pytest.raises(store.StoreConfigError):
        store.artifact_store()


def test_the_s3_modules_load_only_when_the_s3_backend_is_first_asked_for() -> None:
    script = (
        "import json, sys\n"
        "from sdlc.artifacts import store\n"
        "names = ('boto3', 'sdlc.artifacts.s3')\n"
        "before = [name in sys.modules for name in names]\n"
        "store.artifact_store()\n"
        "after = [name in sys.modules for name in names]\n"
        "print(json.dumps([before, after]))\n"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), **S3_ENV}
    env["SDLC_ARTIFACT_BACKEND"] = "s3"
    run = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, env=env, capture_output=True, text=True
    )
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout) == [[False, False], [True, True]]


# R1, R3, R4: the writers and readers go through the configured store.


def test_capture_session_stores_the_session_and_digest_in_the_s3_store(
    monkeypatch: MP, fake: FakeS3, tmp_path: Path
) -> None:
    configure_s3(monkeypatch, fake)
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path / "local"))
    ref, digest = capture.capture_session(
        ClaudeCodeHarness(), SESSION_LINE, run_id="r1", task_id="t1", attempt=1
    )
    assert ref is not None and digest is not None
    assert ref.uri == "s3://bucket-a/r1/sessions/t1-a1.jsonl"
    assert (BUCKET_A, "r1/sessions/t1-a1.digest.json") in fake.objects
    assert not (tmp_path / "local").exists()


CASES = {
    "load_session": ("harness_session", "r1/sessions/t1-a1.jsonl"),
    "load_diff": ("diff", "r1/diffs/t1.patch"),
    "apply_session_retention": ("harness_session", "r1/sessions/t1-a1.jsonl"),
}


async def call_reader(name: str, ref: ArtifactRef) -> object:
    if name == "load_session":
        return await read.load_session(read.LoadSessionInput(ref=ref))
    if name == "load_diff":
        return await read.load_diff(read.LoadDiffInput(ref=ref))
    return await retention.apply_session_retention(
        retention.RetentionInput(refs=[ref], keep_full=False)
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("name", list(CASES))
async def test_a_store_call_leaves_the_event_loop_free(
    monkeypatch: MP, fake: FakeS3, name: str
) -> None:
    configure_s3(monkeypatch, fake)
    kind, key = CASES[name]
    fake.objects[(BUCKET_A, key)] = b"bytes"
    fake.gate = threading.Event()

    async def open_the_gate() -> None:
        await asyncio.sleep(0)
        fake.gate.set()

    ref = ArtifactRef(kind=kind, uri=f"s3://bucket-a/{key}")
    await asyncio.gather(call_reader(name, ref), open_the_gate())


# Round B (qa-chaos). R1 and R4: what the readers and retention do on the s3 backend.


@pytest.fixture
def on_s3(monkeypatch: MP, fake: FakeS3) -> FakeS3:
    configure_s3(monkeypatch, fake)
    return fake


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["load_session", "load_diff"])
async def test_a_reader_returns_the_s3_bytes(on_s3: FakeS3, name: str) -> None:
    kind, key = CASES[name]
    on_s3.objects[(BUCKET_A, key)] = b"from the fake"
    result = await call_reader(name, ref_of(f"s3://bucket-a/{key}", kind))
    assert (result.text, result.truncated) == ("from the fake", False)


@pytest.mark.asyncio
async def test_an_s3_session_is_cut_at_512_kib(on_s3: FakeS3) -> None:
    on_s3.objects[(BUCKET_A, "k")] = b"a" * (512 * 1024 + 10)
    result = await call_reader("load_session", ref_of("s3://bucket-a/k", "harness_session"))
    assert (len(result.text), result.truncated) == (512 * 1024, True)


def test_the_recall_reader_reads_s3_and_checks_the_hash(on_s3: FakeS3) -> None:
    data = json.dumps([SNAPSHOT_TAG, "bank", "1", "q", ["x"], False]).encode("utf-8")
    on_s3.objects[(BUCKET_A, "k")] = data
    digest = hashlib.sha256(data).hexdigest()
    got = read.read_recall_snapshot(ref_of("s3://bucket-a/k", "recall_snapshot", digest))
    assert (got.bank, got.items) == ("bank", ["x"])
    with pytest.raises(ValueError, match="mismatch"):
        read.read_recall_snapshot(ref_of("s3://bucket-a/k", "recall_snapshot", "0" * 64))


@pytest.mark.asyncio
@pytest.mark.parametrize(("keep_full", "answer"), [(False, "downgraded:2"), (True, "kept:2")])
async def test_s3_retention(on_s3: FakeS3, keep_full: bool, answer: str) -> None:
    names = ["a.jsonl", "b.jsonl", "a.digest.json"]
    on_s3.objects = {(BUCKET_A, name): b"x" for name in names}
    refs = [ref_of(f"s3://bucket-a/{name}", "harness_session") for name in names[:2]]
    inp = retention.RetentionInput(refs=refs, keep_full=keep_full)
    assert await retention.apply_session_retention(inp) == answer
    assert [key for _, key in on_s3.objects] == (names if keep_full else ["a.digest.json"])


@pytest.mark.asyncio
async def test_reader_guards_hold_on_s3(on_s3: FakeS3) -> None:
    store.artifact_store()
    with pytest.raises(AssertionError):
        await call_reader("load_session", ref_of("s3://bucket-a/k"))
    with pytest.raises(ValueError, match="reads only"):
        read.read_recall_snapshot(ref_of("s3://bucket-a/k"))
    assert on_s3.calls == []
    with pytest.raises(FileNotFoundError):
        await call_reader("load_diff", ref_of("s3://bucket-a/gone"))


@pytest.mark.parametrize("region", [None, "", "  "], ids=["unset", "empty", "blank"])
def test_the_region_defaults(monkeypatch: MP, region: str | None) -> None:
    assert real_client(monkeypatch, region).meta.region_name == "us-east-1"


def test_the_backend_is_read_on_every_call(monkeypatch: MP, on_s3: FakeS3, tmp_path: Path) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path))
    assert store.artifact_store().put("diff", "r", "p", b"1").uri.startswith("s3://bucket-a/")
    monkeypatch.delenv("SDLC_ARTIFACT_BACKEND")
    assert isinstance(store.artifact_store(), store.LocalFileStore)
    monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "s3")
    monkeypatch.setenv("SDLC_S3_BUCKET", BUCKET_B)
    assert store.artifact_store().put("diff", "r", "p", b"2").uri.startswith("s3://bucket-b/")


# G3, D3 (C01-C05, C09): URIs that look owned and are not.


@pytest.mark.parametrize(
    "uri",
    ["s3://bucket-b/k", "s3://bucket-a-2/k", "s3://bucket-a.evil/k", "s3://Bucket-A/k"]
    + ["s3://u:p@bucket-a/k", "s3://bucket-a:80/k", "s3:///k", "s3:bucket-a/k", ""]
    + ["https://bucket-a/k", "file:///bucket-a/k", "bucket-a/k", "s3://[bucket-a/k"]
    + [" s3://bucket-a/k", "s3://buc\nket-a/k", "s3://bucket-a\t/k", "s3://bucket-a/k\n"]
    + ["s3://bucket-a/k ", "s3://bucket-a/k?versionId=1", "s3://bucket-a/k#old"]
    + ["s3://bucket-a/k?", "s3://bucket-a/k#"],
)
def test_a_lookalike_s3_uri_is_foreign(fake: FakeS3, uri: str) -> None:
    objects = {(BUCKET_A, "k"): b"a", (BUCKET_B, "k"): b"b"}
    fake.objects = dict(objects)
    s3_store = s3_store_on(fake)
    for call in (s3_store.get, s3_store.delete):
        with pytest.raises(store.ForeignRefError):
            call(ref_of(uri))
    assert fake.calls == [] and fake.objects == objects


@pytest.mark.parametrize("form", ["s3://bucket-a{}", "http://h{}", "{}", "", "http://[x{}"])
def test_a_non_file_uri_is_foreign_to_the_local_store(tmp_path: Path, form: str) -> None:
    victim = tmp_path / "victim"
    victim.write_bytes(b"v")
    local = store.LocalFileStore(root=tmp_path)
    for call in (local.get, local.delete):
        with pytest.raises(store.ForeignRefError):
            call(ref_of(form.format(victim.as_posix())))
    assert victim.read_bytes() == b"v"


# G3, P1 (C06-C08, C32): the key is the path less one slash, decoded once.


@pytest.mark.parametrize(
    ("uri", "key"),
    [("s3://bucket-a//k", "/k"), ("s3://bucket-a/a%252Fb", "a%2Fb"), ("s3://bucket-a/x+y", "x+y")]
    + [("s3://bucket-a/r%2Fdiffs%2Fx%2Epatch", "r/diffs/x.patch")],
)
def test_an_s3_uri_names_one_key(fake: FakeS3, uri: str, key: str) -> None:
    others = ["k", "a/b", "x y"]
    fake.objects = {(BUCKET_A, name): b"other" for name in others}
    fake.objects[(BUCKET_A, key)] = b"wanted"
    assert s3_store_on(fake).get(ref_of(uri)) == b"wanted"
    s3_store_on(fake).delete(ref_of(uri))
    assert [name for _, name in fake.objects] == others


# S2 (C12-C14): the error mapping. C11's traps are params of the S2 test above.


def test_a_subclass_with_code_no_such_key_is_not_found(fake: FakeS3) -> None:
    class NoSuchKey(ClientError):
        pass

    fake.fail_next = NoSuchKey({"Error": {"Code": "NoSuchKey"}}, "GetObject")
    with pytest.raises(FileNotFoundError):
        s3_store_on(fake).get(ref_of("s3://bucket-a/k"))


WRITE_ERRORS = [error_of("AccessDenied"), error_of("NoSuchBucket"), ConnectionError("down")]


@pytest.mark.parametrize(
    ("op", "error"),
    [(op, error) for op in ("put", "delete") for error in WRITE_ERRORS]
    + [("put", error_of("NoSuchKey"))],
)
def test_an_s3_write_failure_is_raised(fake: FakeS3, op: str, error: Exception) -> None:
    fake.fail_next = error
    s3_store = s3_store_on(fake)
    with pytest.raises(type(error)) as caught:
        if op == "put":
            s3_store.put("diff", "r", "p", b"x")
        else:
            s3_store.delete(ref_of("s3://bucket-a/k"))
    assert caught.value is error


def test_no_such_key_on_a_delete_is_success(fake: FakeS3) -> None:
    fake.fail_next = error_of("NoSuchKey")
    s3_store_on(fake).delete(ref_of("s3://bucket-a/k"))
    assert fake.fail_next is None


@pytest.mark.parametrize("error", [None, ConnectionError("reset")], ids=["read", "read-fails"])
def test_the_body_is_closed(fake: FakeS3, error: Exception | None) -> None:
    closed: list[bool] = []

    def read_body() -> bytes:
        if error is not None:
            raise error
        return b"x"

    body = SimpleNamespace(read=read_body, close=lambda: closed.append(True))
    fake.get_object = lambda **kwargs: {"Body": body}
    if error is None:
        assert s3_store_on(fake).get(ref_of("s3://bucket-a/k")) == b"x"
    else:
        with pytest.raises(ConnectionError) as caught:
            s3_store_on(fake).get(ref_of("s3://bucket-a/k"))
        assert caught.value is error
    assert closed == [True]


@pytest.mark.asyncio
async def test_retention_raises_a_failed_delete(on_s3: FakeS3) -> None:
    error = error_of("AccessDenied")

    def delete_object(*, Bucket: str, Key: str) -> None:
        if Key == "b":
            raise error

    on_s3.delete_object = delete_object
    refs = [ref_of("s3://bucket-a/a"), ref_of("s3://bucket-a/b")]
    inp = retention.RetentionInput(refs=refs, keep_full=False)
    with pytest.raises(ClientError) as caught:
        await retention.apply_session_retention(inp)
    assert caught.value is error


@pytest.mark.asyncio
async def test_s3_retention_refuses_a_local_ref(on_s3: FakeS3, tmp_path: Path) -> None:
    session = tmp_path / "s.jsonl"
    session.write_bytes(b"s")
    with pytest.raises(store.ForeignRefError):
        await call_reader("apply_session_retention", ref_of(session.as_uri()))
    assert session.exists()


# S3 (C21, C22, C29): an endpoint that cannot be used, and a bucket name that is no name.


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SDLC_S3_ENDPOINT", value)
        for value in ("http://", "https://", "http://ho st", "QA-SECRET-VALUE")
        + ("http://AKIA-QA-ACCESS:QA-SECRET-VALUE@h", "ftp://AKIA-QA-ACCESS:QA-SECRET-VALUE@h")
        + ("http://h?x=1", "http://h#f", "http://h?", "http://h#")
    ]
    + [("SDLC_S3_BUCKET", "bucket-a/x")],
)
def test_an_unusable_setting_is_refused(monkeypatch: MP, name: str, value: str) -> None:
    set_all(monkeypatch, **{name: value})
    with pytest.raises(store.StoreConfigError) as caught:
        s3_module().S3Store.from_env()
    message = str(caught.value)
    assert name in message
    if name == "SDLC_S3_ENDPOINT" and value.partition("://")[2] != "":
        assert value not in message
    chain = "".join(traceback.format_exception(caught.value))
    assert "QA-SECRET-VALUE" not in chain and "AKIA-QA-ACCESS" not in chain


def test_an_endpoint_with_a_path_is_allowed(monkeypatch: MP) -> None:
    set_all(monkeypatch, SDLC_S3_ENDPOINT="http://h/proxy/s3")
    assert s3_module().client_from_env().meta.endpoint_url == "http://h/proxy/s3"


@pytest.mark.parametrize("name", ["SDLC_S3_ENDPOINT", "SDLC_S3_ACCESS_KEY", "SDLC_S3_SECRET_KEY"])
def test_the_client_never_falls_back_to_aws(monkeypatch: MP, name: str) -> None:
    set_all(monkeypatch)
    monkeypatch.delenv(name)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIA-DECOY")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "DECOY-SECRET")
    with pytest.raises(store.StoreConfigError, match=name):
        s3_module().client_from_env()


def test_hostile_aws_variables_change_nothing(monkeypatch: MP) -> None:
    hostile = """
        ENDPOINT_URL=https://decoy.example.invalid ENDPOINT_URL_S3=https://s3.decoy.invalid
        DEFAULT_REGION=ap-south-1 ACCESS_KEY_ID=AKIA-DECOY SECRET_ACCESS_KEY=DECOY-SECRET
        SESSION_TOKEN=DECOY-TOKEN MAX_ATTEMPTS=9 RETRY_MODE=adaptive DEFAULTS_MODE=mobile
        CONNECT_TIMEOUT=1 READ_TIMEOUT=1 USE_DUALSTACK_ENDPOINT=true USE_FIPS_ENDPOINT=true
        AUTH_SCHEME_PREFERENCE=sigv4a
    """.split()
    set_all(monkeypatch, **dict(f"AWS_{word}".split("=", 1) for word in hostile))
    client = s3_module().client_from_env()
    config = client.meta.config
    assert (client.meta.endpoint_url, client.meta.region_name) == (ENDPOINT, "us-east-1")
    assert (config.connect_timeout, config.read_timeout) == (10, 60)
    assert config.retries == {"mode": "standard", "total_max_attempts": 3}
    assert (config.signature_version, config.s3["addressing_style"]) == ("s3v4", "path")
    url = client.generate_presigned_url("get_object", Params={"Bucket": BUCKET_A, "Key": "k"})
    assert url.startswith(f"{ENDPOINT}/{BUCKET_A}/k?")
    assert "Credential=AKIA-QA-ACCESS%2F" in url and "X-Amz-Security-Token" not in url


@pytest.mark.parametrize(
    ("variable", "error"),
    [("AWS_PROFILE", ProfileNotFound), ("AWS_DEFAULT_PROFILE", ProfileNotFound)]
    + [("AWS_REQUEST_CHECKSUM_CALCULATION", InvalidChecksumConfigError)]
    + [("AWS_RESPONSE_CHECKSUM_VALIDATION", InvalidChecksumConfigError)],
)
def test_a_library_failure_is_loud(monkeypatch: MP, variable: str, error: type) -> None:
    set_all(monkeypatch)
    monkeypatch.setenv(variable, "no-such-value")
    module = s3_module()
    with pytest.raises(error) as caught:
        module.client_from_env()
    assert not isinstance(caught.value, store.StoreConfigError)


# P1, G1, L1, L2 (C31, C33-C35): names that change a URI's or a path's meaning.


@pytest.mark.parametrize(
    "name", ["a b", "100%", "a%2Fb", "a+b c", "a#b", "a?b=c", "a;b", "a\nb", "end ", "../x", "a//b"]
)
def test_an_odd_name_keeps_its_raw_key(fake: FakeS3, name: str) -> None:
    s3_store = s3_store_on(fake)
    ref = s3_store.put("diff", "run 1", name, b"d")
    key = f"run 1/diffs/{name}"
    assert list(fake.objects) == [(BUCKET_A, key)]
    assert ref.uri == "s3://bucket-a/" + quote(key, safe="/")
    assert s3_store.get(ref) == b"d"
    s3_store.delete(ref)
    assert fake.objects == {}


@pytest.mark.parametrize("name", ["a b", "100%", "a%2Fb", "a+b", "a#b", "a;b"])
def test_an_odd_local_name(tmp_path: Path, name: str) -> None:
    local = store.LocalFileStore(root=tmp_path)
    ref = local.put("diff", "r", name, b"d")
    path = tmp_path / "r" / "diffs" / name
    assert path.read_bytes() == b"d" and local.get(ref) == b"d"
    local.delete(ref)
    assert not path.exists()


@pytest.mark.parametrize(
    ("parts", "expected"),
    [(("diff", "..", "a//b/../c"), "../diffs/a//b/../c"), (("diff", "r", "/abs"), "r/diffs//abs")]
    + [(("diff", "", "x"), "/diffs/x"), (("diff", "r", "./x %/"), "r/diffs/./x %/")],
)
def test_relative_path_changes_nothing(parts: tuple[str, str, str], expected: str) -> None:
    assert store.relative_path(*parts) == expected


def test_an_empty_run_id_stays_under_the_root(tmp_path: Path) -> None:
    local = store.LocalFileStore(root=tmp_path)
    ref = local.put("diff", "", "x", b"d")
    assert (tmp_path / "diffs" / "x").read_bytes() == b"d"
    assert local.get(ref) == b"d"


# R3 (C37, C38): the body and every later delete are off the loop too.


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["load_diff", "apply_session_retention"])
async def test_body_and_later_deletes_are_off_loop(on_s3: FakeS3, name: str) -> None:
    gate, opened = threading.Event(), []

    def wait() -> bytes:
        opened.append(gate.wait(5))
        return b"x"

    def delete_object(*, Bucket: str, Key: str) -> None:
        if Key == "b":
            wait()

    body = SimpleNamespace(read=wait, close=lambda: None)
    on_s3.get_object = lambda **kwargs: {"Body": body}
    on_s3.delete_object = delete_object

    async def open_the_gate() -> None:
        await asyncio.sleep(0)
        gate.set()

    refs = [ref_of("s3://bucket-a/a"), ref_of("s3://bucket-a/b")]
    inp = retention.RetentionInput(refs=refs, keep_full=False)
    reads = name == "load_diff"
    call = call_reader(name, refs[0]) if reads else retention.apply_session_retention(inp)
    await asyncio.gather(call, open_the_gate())
    assert opened == [True]


# R1, C2, C3 (C28, C39, C40): nothing crosses from one backend to the other.


@pytest.mark.parametrize("broken", ["no-bucket", "unknown-backend", "put-fails"])
def test_a_failed_s3_capture_stays_off_disk(
    monkeypatch: MP, on_s3: FakeS3, tmp_path: Path, broken: str
) -> None:
    monkeypatch.setenv("SDLC_ARTIFACT_ROOT", str(tmp_path / "local"))
    if broken == "no-bucket":
        monkeypatch.delenv("SDLC_S3_BUCKET")
    elif broken == "unknown-backend":
        monkeypatch.setenv("SDLC_ARTIFACT_BACKEND", "S3")
    else:
        on_s3.fail_next = ConnectionError("down")
    got = capture.capture_session(ClaudeCodeHarness(), SESSION_LINE, "r1", "t1", 1)
    assert got == (None, None)
    assert not (tmp_path / "local").exists() and on_s3.objects == {}


@pytest.mark.asyncio
async def test_unset_backend_asks_for_no_client(monkeypatch: MP, tmp_path: Path) -> None:
    asked: list[int] = []
    set_all(monkeypatch)
    monkeypatch.setattr(s3_module(), "client_from_env", lambda: asked.append(1))
    secret = tmp_path / "f"
    secret.write_bytes(b"local")
    with pytest.raises(store.ForeignRefError):
        await call_reader("load_diff", ref_of(f"s3://bucket-a{secret.as_posix()}"))
    assert asked == []


# C3, S1, D2 (C43, C42): the local backend loads no s3; a second delete does not probe.
@pytest.mark.parametrize("extra", [{}, {"SDLC_ARTIFACT_BACKEND": "local"}], ids=["unset", "local"])
def test_using_the_local_backend_loads_no_s3(tmp_path: Path, extra: dict[str, str]) -> None:
    script = "import sys; from sdlc.artifacts import store as s; s.artifact_store()"
    script += ".put('diff','r','p',b'x'); assert not {'boto3','sdlc.artifacts.s3'} & {*sys.modules}"
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), SDLC_ARTIFACT_ROOT=str(tmp_path), **extra)
    subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env, check=True, timeout=60)


def test_a_second_s3_delete_is_one_delete_call_and_no_probe(fake: FakeS3) -> None:
    s3_store, ops = s3_store_on(fake), ("put", "get", "delete", "delete")
    ref = s3_store.put("diff", "r", "p", b"x")
    for call in (s3_store.get, s3_store.delete, s3_store.delete):
        call(ref)
    assert fake.calls == [(f"{op}_object", BUCKET_A, "r/diffs/p") for op in ops]
