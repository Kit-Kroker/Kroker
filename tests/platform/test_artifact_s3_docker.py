"""027 T108 half 2 (stage BE-1): the S3 store on a live RustFS 1.0.7, and its init script.

Contract: /tmp/opencode/be1-executor/t108b/contract.txt (S1-S5). Tests ``deploy/rustfs/init.sh``
and ``sdlc.artifacts`` against live ``rustfs/rustfs:1.0.7``. H01-H11 are the happy path; C01-C19
(qa-chaos) are the refusals and adversarial cases. Binds to 127.0.0.1 only.
"""

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import time
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import boto3
import pytest
from botocore.config import Config

from sdlc.artifacts import capture, read, retention, store
from sdlc.core.models import ArtifactRef
from sdlc.harness.claude_code import ClaudeCodeHarness
from sdlc.memory.query_hash import SNAPSHOT_TAG

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH"),
]

IMAGE = "rustfs/rustfs:1.0.7"
INIT_SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "rustfs" / "init.sh"
EXPECTED_BUCKETS = ("artifacts", "brain-bodies", "lab-cases", "lab-hidden", "payloads", "sessions")
EVAL_USER, HIDDEN_USER = "kroker_eval", "kroker_hidden"
RW = ("s3:GetObject", "s3:PutObject", "s3:DeleteObject")
BUCKET_ACTIONS = ("s3:GetBucketLocation", "s3:ListBucket")
ADMIN_ACTIONS = (
    "s3:DeleteBucket",
    "s3:PutBucketPolicy",
    "s3:DeleteBucketPolicy",
    "s3:PutBucketPublicAccessBlock",
    "s3:DeleteBucketPublicAccessBlock",
)
PAB_KEYS = ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")
# Policy name -> (its one bucket, its object actions).
POLICY_SCOPE = {
    "kroker-artifacts-rw": ("artifacts", RW),
    "kroker-artifacts-ro": ("artifacts", ("s3:GetObject",)),
    "kroker-payloads-rw": ("payloads", RW),
    "kroker-sessions-rw": ("sessions", RW),
    "kroker-brain-bodies-rw": ("brain-bodies", RW),
    "kroker-lab-cases-rw": ("lab-cases", RW),
    "kroker-lab-hidden-rw": ("lab-hidden", RW),
}
EXPECTED_POLICIES = tuple(POLICY_SCOPE)
SESSION_LINE = json.dumps(
    {"type": "result", "session_id": "abc", "result": "done", "usage": {"input_tokens": 1}}
)
SEED = "run-h06/diffs/seed.patch"
VOLUME_OF: dict[str, str] = {}  # the container's anonymous /data volume, for the leak guard
RC_WRAP = (
    "/bin/sh",
    "-c",
    'd=$(mktemp -d) || exit 1; trap \'rm -rf "$d"\' EXIT; RC_CONFIG_DIR=$d /usr/bin/rc "$@"',
    "rc",
)


def new_secret() -> str:
    return "s" + secrets.token_urlsafe(23)  # a leading "-" would be a flag to rc (T118's rider)


def canon(node: Any) -> Any:
    """The document with every list sorted: an S3 list has no meaningful order."""
    if isinstance(node, dict):
        return {key: canon(value) for key, value in node.items()}
    if isinstance(node, list):
        return sorted((canon(i) for i in node), key=lambda i: json.dumps(i, sort_keys=True))
    return node


def as_list(value: Any) -> list[Any]:
    return [value] if isinstance(value, str) else list(value)


def s3_uri(bucket: str, key: str) -> str:
    return f"s3://{bucket}/{quote(key, safe='/')}"


def find_statements(node: Any) -> list[dict[str, Any]]:
    """The statements of a policy document, wherever the CLI's JSON nests them."""
    if isinstance(node, dict):
        if "Statement" in node:
            return as_list(node["Statement"])
        for child in node.values():
            if found := find_statements(child):
                return found
    return []


class RustFS:
    """One RustFS container: its endpoint, its root login, and the helpers the rows share."""

    image = IMAGE

    def __init__(self, name: str, endpoint: str, access_key: str, secret_key: str) -> None:
        self.name = name
        self.endpoint = endpoint
        self.root_access_key = access_key
        self.root_secret_key = secret_key
        self.init_result: Any = None

    def client(self, access_key: str | None = None, secret_key: str | None = None) -> Any:
        """An S3 client to the endpoint; root unless a key pair is given."""
        if access_key is None:
            access_key, secret_key = self.root_access_key, self.root_secret_key
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            region_name="us-east-1",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                retries={"total_max_attempts": 1},
            ),
        )

    def _exec(
        self,
        values: dict[str, str],
        argv: tuple[str, ...],
        user: str | None = None,
        unset: tuple[str, ...] = (),
    ) -> subprocess.CompletedProcess[str]:
        """Runs ``argv`` in the container. Values go by name (``-e NAME``), taken from this
        process's environment, so no secret is in an argument list. ``env -u`` drops a key that
        ``docker run`` set, so it cannot come back through the container's environment."""
        flags = [item for name in values for item in ("-e", name)]
        who = ["-u", user] if user else []
        drop = [item for name in unset for item in ("-u", name)]
        cmd = ["docker", "exec", *who, *flags, self.name, "env", *drop, *argv]
        return subprocess.run(
            cmd, env={**os.environ, **values}, capture_output=True, text=True, check=False
        )

    def run_init(
        self, env: dict[str, str] | None = None, unset: tuple[str, ...] = ()
    ) -> subprocess.CompletedProcess[str]:
        """``/bin/sh /deploy/rustfs/init.sh`` with the valid environment, changed by ``env``,
        and with the keys of ``unset`` removed."""
        valid = {
            "RUSTFS_ENDPOINT": "http://127.0.0.1:9000",
            "RUSTFS_ACCESS_KEY": self.root_access_key,
            "RUSTFS_SECRET_KEY": self.root_secret_key,
        }
        values = {k: v for k, v in {**valid, **(env or {})}.items() if k not in unset}
        return self._exec(values, ("/bin/sh", "/deploy/rustfs/init.sh"), unset=unset)

    def rc(self, *args: str) -> subprocess.CompletedProcess[str]:
        """``/usr/bin/rc`` as root, with an ephemeral config dir, for the alias ``kroker``."""
        ak, sk = quote(self.root_access_key, safe=""), quote(self.root_secret_key, safe="")
        login = f"http://{ak}:{sk}@127.0.0.1:9000"
        return self._exec({"RC_HOST_kroker": login}, (*RC_WRAP, *args))

    def create_user(
        self, username: str, secret: str, policies: tuple[str, ...] = ()
    ) -> tuple[str, str]:
        """A service login, then one comma-separated attach (each attach replaces the last)."""
        added = self.rc("admin", "user", "add", "kroker", username, secret)
        assert added.returncode == 0, added.stderr
        if policies:
            attach = ("admin", "policy", "attach", "kroker", ",".join(policies), "--user", username)
            attached = self.rc(*attach)
            assert attached.returncode == 0, attached.stderr
        return username, secret


def _wait_ready(endpoint: str) -> None:
    for _ in range(60):
        try:
            with urllib.request.urlopen(f"{endpoint}/health/ready", timeout=2) as reply:
                if reply.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.25)
    pytest.fail(f"RustFS at {endpoint} never answered /health/ready with 200")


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
    pytest.fail(
        "the container's anonymous /data volume outlived its container: "
        f"{volume[:12]}; the fixture must remove it with 'docker rm -f -v'"
    )


@pytest.fixture(scope="module")
def rustfs() -> Iterator[RustFS]:
    assert INIT_SCRIPT.is_file(), f"missing {INIT_SCRIPT}"
    name = f"kroker-test-rustfs-{os.getpid()}"
    creds = {"RUSTFS_ACCESS_KEY": "kroker-root-qa", "RUSTFS_SECRET_KEY": new_secret()}
    run = [
        "docker", "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1:0:9000",
        "-v", f"{INIT_SCRIPT}:/deploy/rustfs/init.sh:ro",
        "-e", "RUSTFS_ACCESS_KEY", "-e", "RUSTFS_SECRET_KEY", IMAGE,
    ]  # fmt: skip
    subprocess.run(run, env={**os.environ, **creds}, capture_output=True, check=True)
    try:
        mount = '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}'
        VOLUME_OF["data_volume"] = subprocess.run(
            ["docker", "inspect", "-f", mount, name],
            capture_output=True, text=True, check=True,
        ).stdout.strip()  # fmt: skip
        port = subprocess.run(
            ["docker", "port", name, "9000"], capture_output=True, text=True, check=True
        ).stdout.splitlines()[0]
        box = RustFS(name, f"http://127.0.0.1:{port.rsplit(':', 1)[1]}", *creds.values())
        _wait_ready(box.endpoint)
        box.init_result = box.run_init()
        yield box
    finally:
        # -v: the image declares VOLUME /data, and an explicit `rm` of an --rm container keeps
        # its anonymous volume (only a natural exit removes it). _no_leaked_volume holds this.
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True, check=False)


@pytest.fixture(scope="module")
def accounts(rustfs: RustFS) -> dict[str, tuple[str, str]]:
    """Service logins, one per zone shape. The eval and hidden names are the script's defaults."""
    return {
        "qa-sandbox": rustfs.create_user(
            "qa-sandbox",
            new_secret(),
            ("kroker-artifacts-rw", "kroker-sessions-rw", "kroker-payloads-rw"),
        ),
        "qa-gateway": rustfs.create_user(
            "qa-gateway",
            new_secret(),
            ("kroker-artifacts-ro", "kroker-brain-bodies-rw", "kroker-payloads-rw"),
        ),
        EVAL_USER: rustfs.create_user(EVAL_USER, new_secret(), ("kroker-lab-cases-rw",)),
        HIDDEN_USER: rustfs.create_user(HIDDEN_USER, new_secret(), ("kroker-lab-hidden-rw",)),
    }


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [n for n in os.environ if n.startswith(("SDLC_", "AWS_"))]:
        monkeypatch.delenv(name)


@pytest.fixture
def as_account(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    rustfs: RustFS,
    accounts: dict[str, tuple[str, str]],
) -> Callable[[str, str], Any]:
    """The configured store, as one account, on one bucket. Set only through monkeypatch."""

    def configure(account: str, bucket: str) -> Any:
        ak, sk = accounts[account]
        env = {
            "SDLC_ARTIFACT_BACKEND": "s3",
            "SDLC_ARTIFACT_ROOT": str(tmp_path / "local"),
            "SDLC_S3_ENDPOINT": rustfs.endpoint,
            "SDLC_S3_ACCESS_KEY": ak,
            "SDLC_S3_SECRET_KEY": sk,
            "SDLC_S3_BUCKET": bucket,
        }
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        return store.artifact_store()

    return configure


def public_access(client: Any, bucket: str) -> dict[str, bool]:
    config = client.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    return {key: config[key] for key in PAB_KEYS}


def bucket_statements(client: Any, bucket: str) -> dict[str, Any]:
    doc = json.loads(client.get_bucket_policy(Bucket=bucket)["Policy"])
    assert doc["Version"] == "2012-10-17"
    return {s["Sid"]: canon(s) for s in as_list(doc["Statement"])}


def deny(sid: str, bucket: str, actions: tuple[str, ...], users: list[str]) -> dict[str, Any]:
    arns = [f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"]
    return {
        "Sid": sid,
        "Effect": "Deny",
        "Principal": {"AWS": ["*"]},
        "Action": list(actions),
        "Resource": arns,
        "Condition": {"StringNotEquals": {"aws:username": users}},
    }


def expected_statements(bucket: str, root: str) -> dict[str, Any]:
    stmts = [deny("DenyBucketAdminExceptRoot", bucket, ADMIN_ACTIONS, [root])]
    if bucket == "lab-cases":
        stmts.append(deny("DenyNonEvaluator", bucket, ("s3:*",), [EVAL_USER, root]))
    if bucket == "lab-hidden":
        stmts.append(deny("DenyNonHiddenEvaluator", bucket, ("s3:*",), [HIDDEN_USER, root]))
    return {s["Sid"]: canon(s) for s in stmts}


def grants(rustfs: RustFS, policy: str) -> set[tuple[str, str, str]]:
    """The (effect, resource, action) triples of an IAM policy, as ``rc admin policy info``."""
    out = rustfs.rc("admin", "policy", "info", "--json", "kroker", policy)
    assert out.returncode == 0, out.stderr
    return {
        (s["Effect"], resource, action)
        for s in find_statements(json.loads(out.stdout))
        for resource in as_list(s["Resource"])
        for action in as_list(s["Action"])
    }


def state(rustfs: RustFS) -> dict[str, Any]:
    root = rustfs.client()
    return {
        "buckets": sorted(b["Name"] for b in root.list_buckets()["Buckets"]),
        "blocks": {b: public_access(root, b) for b in EXPECTED_BUCKETS},
        "policies": {b: bucket_statements(root, b) for b in EXPECTED_BUCKETS},
        "iam": {p: grants(rustfs, p) for p in EXPECTED_POLICIES},
        "seed": root.get_object(Bucket="artifacts", Key=SEED)["Body"].read(),
    }


# H01-H02: the script, and the six buckets.


def test_h01_the_init_script_is_executable_posix_sh_and_exits_zero(rustfs: RustFS) -> None:
    assert os.access(INIT_SCRIPT, os.X_OK)
    assert INIT_SCRIPT.read_bytes().startswith(b"#!/bin/sh\n")
    assert rustfs.init_result.returncode == 0, rustfs.init_result.stderr


def test_h02_the_six_buckets_of_zones_md_and_no_other(rustfs: RustFS) -> None:
    names = sorted(b["Name"] for b in rustfs.client().list_buckets()["Buckets"])
    assert names == list(EXPECTED_BUCKETS)


# H03-H05: what the script leaves on every bucket and policy.


def test_h03_every_bucket_has_all_four_public_access_blocks(rustfs: RustFS) -> None:
    for bucket in EXPECTED_BUCKETS:
        assert public_access(rustfs.client(), bucket) == dict.fromkeys(PAB_KEYS, True), bucket


def test_h04_every_bucket_denies_admin_except_root_and_names_the_evaluators(
    rustfs: RustFS,
) -> None:
    for bucket in EXPECTED_BUCKETS:
        got = bucket_statements(rustfs.client(), bucket)
        assert got == expected_statements(bucket, rustfs.root_access_key), bucket


def test_h05_seven_iam_policies_grant_one_bucket_and_nothing_else(rustfs: RustFS) -> None:
    for policy, (bucket, objects) in POLICY_SCOPE.items():
        want = {("Allow", f"arn:aws:s3:::{bucket}", a) for a in BUCKET_ACTIONS}
        want |= {("Allow", f"arn:aws:s3:::{bucket}/*", a) for a in objects}
        assert grants(rustfs, policy) == want, policy


# H06: a second run of the script changes nothing.


def test_h06_a_second_run_keeps_every_bucket_policy_iam_policy_and_object(rustfs: RustFS) -> None:
    rustfs.client().put_object(Bucket="artifacts", Key=SEED, Body=b"seeded bytes")
    before = state(rustfs)
    assert before["buckets"] == list(EXPECTED_BUCKETS)
    again = rustfs.run_init()
    assert again.returncode == 0, again.stderr
    assert state(rustfs) == before


# H07-H10: the configured store, on live RustFS, as the sandbox account.


def test_h07_the_sandbox_round_trips_bytes_through_the_s3_store(as_account, rustfs) -> None:
    s = as_account("qa-sandbox", "artifacts")
    name = "task 1+a%.patch"
    data = bytes(range(256)) + "héllo ✓".encode()
    ref = s.put("diff", "run-h07", name, data)
    assert ref.sha256 == hashlib.sha256(data).hexdigest()
    assert s.get(ref) == data
    stored = rustfs.client().get_object(Bucket="artifacts", Key=f"run-h07/diffs/{name}")
    assert stored["Body"].read() == data
    empty = s.put("diff", "run-h07", "empty.patch", b"")
    assert s.get(empty) == b""
    with pytest.raises(FileNotFoundError):
        s.get(ArtifactRef(kind="diff", uri=s3_uri("artifacts", "run-h07/diffs/nope.patch")))
    s.delete(ref)
    with pytest.raises(FileNotFoundError):
        s.get(ref)
    s.delete(ref)


@pytest.mark.asyncio
async def test_h08_load_diff_and_load_session_read_back_as_the_sandbox(as_account) -> None:
    ref = as_account("qa-sandbox", "artifacts").put("diff", "run-h08", "t1.patch", b"diff text")
    got = await read.load_diff(read.LoadDiffInput(ref=ref))
    assert (got.text, got.truncated) == ("diff text", False)
    ref = as_account("qa-sandbox", "sessions").put(
        "harness_session", "run-h08", "t1-a1.jsonl", SESSION_LINE.encode()
    )
    got = await read.load_session(read.LoadSessionInput(ref=ref))
    assert (got.text, got.truncated) == (SESSION_LINE, False)


def test_h09_read_recall_snapshot_reads_back_and_refuses_a_wrong_hash(as_account) -> None:
    s = as_account("qa-sandbox", "artifacts")
    data = json.dumps([SNAPSHOT_TAG, "bank", "1", "q", ["x"], False]).encode("utf-8")
    ref = s.put("recall_snapshot", "run-h09", "snap.json", data)
    got = read.read_recall_snapshot(ref)
    assert (got.bank, got.items) == ("bank", ["x"])
    with pytest.raises(ValueError):
        read.read_recall_snapshot(ArtifactRef(kind="recall_snapshot", uri=ref.uri, sha256="0" * 64))


@pytest.mark.asyncio
async def test_h10_capture_stores_session_and_digest_and_retention_drops_only_the_session(
    as_account, tmp_path: Path
) -> None:
    s = as_account("qa-sandbox", "sessions")
    ref, digest = capture.capture_session(
        ClaudeCodeHarness(), SESSION_LINE, run_id="r-h10", task_id="t1", attempt=1
    )
    assert ref is not None and digest is not None
    assert ref.uri == "s3://sessions/r-h10/sessions/t1-a1.jsonl"
    assert s.get(ref)  # scrubbed normalized session JSONL is stored
    digest_ref = ArtifactRef(
        kind="harness_session_digest", uri="s3://sessions/r-h10/sessions/t1-a1.digest.json"
    )
    digest_bytes = s.get(digest_ref)
    assert digest_bytes == digest.model_dump_json(indent=2).encode("utf-8")
    await retention.apply_session_retention(retention.RetentionInput(refs=[ref], keep_full=False))
    with pytest.raises(FileNotFoundError):
        s.get(ref)
    assert s.get(digest_ref) == digest_bytes
    assert not (tmp_path / "local").exists()


# H11: each account works in its own zones, on live RustFS.


@pytest.mark.parametrize(
    ("account", "bucket"),
    [
        ("qa-gateway", "brain-bodies"),
        ("qa-gateway", "payloads"),
        ("qa-sandbox", "sessions"),
        (EVAL_USER, "lab-cases"),
        (HIDDEN_USER, "lab-hidden"),
    ],
)
def test_h11_each_account_puts_gets_and_deletes_in_its_zone(as_account, account, bucket) -> None:
    s = as_account(account, bucket)
    ref = s.put("diff", "run-h11", "z.patch", b"zone")
    assert s.get(ref) == b"zone"
    s.delete(ref)
    with pytest.raises(FileNotFoundError):
        s.get(ref)


def test_h11_the_gateway_reads_artifacts(as_account, rustfs: RustFS) -> None:
    rustfs.client().put_object(Bucket="artifacts", Key="run-h11/diffs/g.patch", Body=b"g")
    got = as_account("qa-gateway", "artifacts").get(
        ArtifactRef(kind="diff", uri=s3_uri("artifacts", "run-h11/diffs/g.patch"))
    )
    assert got == b"g"


# Round B (qa-chaos): the refusals and the adversarial cases.

import importlib  # noqa: E402
import re  # noqa: E402
from urllib.parse import unquote  # noqa: E402

from botocore.exceptions import ClientError  # noqa: E402

SPY = "/tmp/kroker-rc-spy"
# A stand-in for rc that records its login, config dir and arguments, then runs the real one.
SPY_BODY = (
    "#!/bin/sh\n"
    f'printf "%s|%s|%s\\n" "$RC_HOST_kroker" "$RC_CONFIG_DIR" "$*" >> {SPY}.log\n'
    'exec /usr/bin/rc "$@"\n'
)
LABS = ("lab-cases", "lab-hidden")


def in_box(box: RustFS, script: str, **env: str) -> str:
    flags = [item for name in env for item in ("-e", name)]
    cmd = ["docker", "exec", *flags, box.name, "/bin/sh", "-c", script]
    run = subprocess.run(cmd, env={**os.environ, **env}, capture_output=True, text=True, check=True)
    return run.stdout


def script_code() -> str:  # without its comment lines
    lines = INIT_SCRIPT.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


@pytest.fixture
def spy(rustfs: RustFS) -> Callable[[], list[str]]:  # one line per rc call
    install = f'printf "%s" "$BODY" > {SPY}; chmod +x {SPY}; rm -f {SPY}.log'
    in_box(rustfs, install, BODY=SPY_BODY)
    return lambda: in_box(rustfs, f"cat {SPY}.log 2>/dev/null || true").splitlines()


@pytest.fixture(scope="module")
def broad(rustfs: RustFS) -> tuple[str, str]:
    return rustfs.create_user("qa-broad", new_secret(), ("readwrite",))


@pytest.fixture(scope="module")
def bare(rustfs: RustFS) -> tuple[str, str]:
    return rustfs.create_user("qa-bare", new_secret())


@pytest.fixture
def seeded(rustfs: RustFS) -> None:
    for bucket in EXPECTED_BUCKETS:
        rustfs.client().put_object(Bucket=bucket, Key="case.json", Body=b"seeded")
    rustfs.client().put_object(Bucket="artifacts", Key=SEED, Body=b"seeded bytes")


def assert_access_denied(call: Callable[[], Any]) -> None:
    with pytest.raises(ClientError) as caught:
        call()
    assert caught.value.response["Error"]["Code"] == "AccessDenied"


def data_calls(client: Any, bucket: str) -> dict[str, Callable[[], Any]]:
    return {
        "get": lambda: client.get_object(Bucket=bucket, Key="case.json"),
        "put": lambda: client.put_object(Bucket=bucket, Key="intruder", Body=b"x"),
        "delete": lambda: client.delete_object(Bucket=bucket, Key="case.json"),
        "list": lambda: client.list_objects_v2(Bucket=bucket),
    }


# S1: the script as a file.


@pytest.mark.usefixtures("rustfs")
def test_c01_no_default_credential_and_no_login_is_created() -> None:  # S1
    text = INIT_SCRIPT.read_text(encoding="utf-8")
    for word in ("rustfsadmin", "minioadmin", "admin user add"):
        assert word not in text, word


@pytest.mark.usefixtures("rustfs")
def test_c02_the_script_holds_no_bashism() -> None:  # S1
    assert INIT_SCRIPT.read_bytes().startswith(b"#!/bin/sh\n")
    code = script_code()
    assert re.search(r"(?m)^\s*set -eu\b", code)
    start = r"(?m)(^|[;&|]\s*)"
    bashisms = [r"\[\[\s", r"\blocal -n\b", r"(?m)(^|[\s=])\$'", r"&>", r"\w=\("]
    bashisms += [start + word + r"\s" for word in ("function", "source", "declare")]
    for pattern in bashisms:
        assert not re.search(pattern, code), pattern


@pytest.mark.usefixtures("rustfs")
def test_c03_c04_the_secret_stays_in_rc_host_and_scratch_is_trapped() -> None:  # S2
    code = script_code()
    assert "RC_HOST_kroker" in code and "@uri" in code
    for line in code.splitlines():
        if "RUSTFS_SECRET_KEY" in line:
            assert not re.search(r"\becho\b|\$\{?RC_BIN|\brc ", line), line
            assert "printf" not in line or "|" in line, line
    assert "mktemp -d" in code and re.search(r"\btrap\b.*\bEXIT\b", code)


# S2: refusals come before rc and before the readiness wait, and name the variable.


def assert_refused(
    box: RustFS,
    spy: Callable[[], list[str]],
    names: tuple[str, ...],
    env: dict[str, str] | None = None,
    unset: tuple[str, ...] = (),
    hidden: tuple[str, ...] = (),
) -> None:
    started = time.monotonic()
    got = box.run_init(env={"RC_BIN": SPY, "RUSTFS_INIT_TIMEOUT": "30", **(env or {})}, unset=unset)
    assert got.returncode != 0, got.stdout
    assert any(name in got.stderr for name in names), got.stderr
    assert spy() == [], "rc ran before the refusal"
    assert time.monotonic() - started < 10, "the refusal came after a wait"
    for value in (box.root_secret_key, *hidden):
        assert value not in got.stdout + got.stderr


@pytest.mark.parametrize("name", ["RUSTFS_ENDPOINT", "RUSTFS_ACCESS_KEY", "RUSTFS_SECRET_KEY"])
@pytest.mark.parametrize("value", [None, "", "   "], ids=["missing", "empty", "blank"])
def test_c05_a_missing_or_blank_required_variable(rustfs, spy, name, value) -> None:  # S2
    if value is None:
        assert_refused(rustfs, spy, (name,), unset=(name,))
    else:
        assert_refused(rustfs, spy, (name,), env={name: value})


@pytest.mark.parametrize(
    "endpoint",
    ["127.0.0.1:9000", "ftp://127.0.0.1:9000", "HTTP://127.0.0.1:9000", "http://"]
    + ["http://:9000", "http://127.0.0.1:9000/path", "http://127.0.0.1:9000//"]
    + ["http://user:pw@127.0.0.1:9000", "http://127.0.0.1:9000?x=1", "http://127.0.0.1:9000#f"]
    + ["http://127.0.0.1:99999", "http://127.0.0.1:65536", "http://127.0.0.1:abc"]
    + ["http://127.0.0.1:0", "http://127.0.0.1:9000 x", "http://127.0.0.1:9000/\tx"]
    + ["http://127.0.0.1:9000\n", "http://127.0.0.1:9000\x7f"],
)
def test_c06_a_malformed_endpoint(rustfs, spy, endpoint: str) -> None:  # S2
    hidden = () if endpoint == "http://" else (endpoint,)
    assert_refused(rustfs, spy, ("RUSTFS_ENDPOINT",), {"RUSTFS_ENDPOINT": endpoint}, hidden=hidden)


@pytest.mark.parametrize(
    ("name", "value"),
    [("RUSTFS_ACCESS_KEY", v) for v in ("qa key", "qa\tkey", "qa\nkey", "qa\x7fkey")]
    + [("RUSTFS_SECRET_KEY", v) for v in ("qa-hush\nx", "qa-hush\tx", "qa-hush\rx", "qa-hush\x7f")],
)
def test_c07_a_key_with_a_space_or_control_character(rustfs, spy, name, value) -> None:  # S2
    hidden = ("qa-hush",) if name == "RUSTFS_SECRET_KEY" else ()
    assert_refused(rustfs, spy, (name,), {name: value}, hidden=hidden)


def test_c07_a_printable_special_secret_passes_validation(rustfs, spy) -> None:  # S2
    secret, tmp = "s3cr3t/+=@%:?-&x y", "/tmp/kroker-init-special"
    in_box(rustfs, f"rm -rf {tmp}; mkdir {tmp}")
    env = {"RUSTFS_SECRET_KEY": secret, "RC_BIN": SPY, "TMPDIR": tmp}
    got = rustfs.run_init(env=env)
    assert got.returncode != 0  # the server does not know this secret
    calls = spy()
    assert calls, got.stderr  # validation let it through, up to rc
    login = calls[0].split("|")[0].removeprefix("http://").rsplit("@", 1)[0]
    encoded = login.split(":", 1)[1]
    assert unquote(encoded) == secret and not set("/@:?&+= ") & set(encoded)
    assert secret not in got.stdout + got.stderr and encoded not in got.stdout + got.stderr
    assert in_box(rustfs, f"ls -A {tmp}") == ""  # a failed run cleans up too


def test_c07_a_passing_run_leaks_nothing_and_leaves_no_scratch(rustfs, spy) -> None:  # S2
    tmp = "/tmp/kroker-init-hygiene-test"
    in_box(rustfs, f"rm -rf {tmp}; mkdir {tmp}")
    env = {"TMPDIR": tmp, "RC_BIN": SPY, "RUSTFS_ENDPOINT": "http://127.0.0.1:9000/"}
    got = rustfs.run_init(env=env)
    assert got.returncode == 0, got.stderr
    assert rustfs.root_secret_key not in got.stdout + got.stderr
    calls = [line.split("|", 2) for line in spy()]
    assert calls, "rc did not run through RC_BIN"
    for login, config_dir, argv in calls:
        assert login.endswith("@127.0.0.1:9000"), "the trailing slash was not stripped"
        assert config_dir.startswith(tmp + "/") and rustfs.root_secret_key not in argv
    assert in_box(rustfs, f"ls -A {tmp}") == ""


@pytest.mark.parametrize(
    ("name", "value"),
    [("RUSTFS_INIT_TIMEOUT", v) for v in ("0", "-1", "abc", "3601", "5s", " 5", "5 ", "")]
    + [("KROKER_S3_EVAL_USER", v) for v in (HIDDEN_USER, "", "_bad", "a b", "a" * 129, "<root>")]
    + [("KROKER_S3_EVAL_USER", "a\nb"), ("KROKER_S3_HIDDEN_USER", EVAL_USER)]
    + [("KROKER_S3_HIDDEN_USER", v) for v in ("", "_bad", "<root>")],
)
def test_c08_a_bad_optional_value(rustfs, spy, name: str, value: str) -> None:  # S2
    value = rustfs.root_access_key if value == "<root>" else value
    names = (name,)
    if value in (EVAL_USER, HIDDEN_USER):  # the clash may be reported under either name
        names = ("KROKER_S3_EVAL_USER", "KROKER_S3_HIDDEN_USER")
    assert_refused(rustfs, spy, names, {name: value})


@pytest.mark.parametrize("seconds", ["1", "3600"])
def test_c08_the_timeout_bounds_are_accepted(rustfs, seconds: str) -> None:  # S2
    got = rustfs.run_init(env={"RUSTFS_INIT_TIMEOUT": seconds})
    assert got.returncode == 0, got.stderr


def test_c09_a_refused_run_changes_nothing(rustfs, seeded) -> None:  # S2
    before = state(rustfs)
    env = {"RUSTFS_ENDPOINT": "http://127.0.0.1:9000/path", "KROKER_S3_EVAL_USER": "qa-other"}
    assert rustfs.run_init(env=env).returncode != 0
    assert state(rustfs) == before


@pytest.mark.timeout(90)
def test_c10_an_unreachable_server_ends_at_the_timeout(rustfs, seeded) -> None:  # S2
    before, started = state(rustfs), time.monotonic()
    env = {"RUSTFS_ENDPOINT": "http://127.0.0.1:1", "RUSTFS_INIT_TIMEOUT": "3"}
    got = rustfs.run_init(env=env)
    assert got.returncode != 0 and 2 <= time.monotonic() - started < 20
    assert "RUSTFS_ENDPOINT" in got.stderr and "RUSTFS_INIT_TIMEOUT" in got.stderr
    assert state(rustfs) == before


@pytest.mark.parametrize("path", ["/nonexistent/rc", "/tmp/kroker-notrc"])
def test_c11_an_rc_bin_that_cannot_run(rustfs, path: str) -> None:  # S2
    in_box(rustfs, "printf x > /tmp/kroker-notrc; chmod 644 /tmp/kroker-notrc")
    got = rustfs.run_init(env={"RC_BIN": path})
    assert got.returncode != 0 and "RC_BIN" in got.stderr, got.stderr


# S3: refusals on the live store.


@pytest.mark.parametrize("bucket", EXPECTED_BUCKETS)
def test_c12_anonymous_access_is_refused(rustfs, seeded, bucket: str) -> None:  # S3.2
    url = f"{rustfs.endpoint}/{bucket}/"
    for call in ("GET:", "GET:case.json", "PUT:anon", "DELETE:case.json"):
        method, path = call.split(":")
        request = urllib.request.Request(url + path, method=method)
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=5)
        assert caught.value.code == 403, call


@pytest.mark.parametrize("bucket", EXPECTED_BUCKETS)
@pytest.mark.parametrize("principal", ["*", {"AWS": ["*"]}], ids=["star", "aws-star"])
def test_c13_a_public_policy_is_refused_even_to_root(rustfs, bucket, principal) -> None:  # S3.2
    root = rustfs.client()
    before = bucket_statements(root, bucket)
    statement = {"Effect": "Allow", "Principal": principal, "Action": ["s3:GetObject"]}
    statement["Resource"] = [f"arn:aws:s3:::{bucket}/*"]
    policy = json.dumps({"Version": "2012-10-17", "Statement": [statement]})
    assert_access_denied(lambda: root.put_bucket_policy(Bucket=bucket, Policy=policy))
    assert bucket_statements(root, bucket) == before


def guard_rail_calls(client: Any, bucket: str) -> dict[str, Callable[[], Any]]:
    harmless = {"Effect": "Deny", "Principal": {"AWS": ["*"]}, "Action": ["s3:DeleteBucket"]}
    harmless["Resource"] = [f"arn:aws:s3:::{bucket}"]
    policy = json.dumps({"Version": "2012-10-17", "Statement": [harmless]})
    off = dict.fromkeys(PAB_KEYS, False)
    return {
        "delete_bucket": lambda: client.delete_bucket(Bucket=bucket),
        "put_bucket_policy": lambda: client.put_bucket_policy(Bucket=bucket, Policy=policy),
        "delete_bucket_policy": lambda: client.delete_bucket_policy(Bucket=bucket),
        "put_public_access_block": lambda: client.put_public_access_block(
            Bucket=bucket, PublicAccessBlockConfiguration=off
        ),
        "delete_public_access_block": lambda: client.delete_public_access_block(Bucket=bucket),
    }


def test_c14_a_scoped_account_cannot_touch_the_rails(rustfs, accounts) -> None:  # S3.3
    client = rustfs.client(*accounts["qa-sandbox"])
    for name, call in guard_rail_calls(client, "artifacts").items():
        assert_access_denied(call), name
    client.put_object(Bucket="artifacts", Key="c14", Body=b"d")
    assert client.get_object(Bucket="artifacts", Key="c14")["Body"].read() == b"d"
    client.delete_object(Bucket="artifacts", Key="c14")


@pytest.mark.parametrize("bucket", EXPECTED_BUCKETS)
def test_c14_an_over_broad_account_cannot_touch_the_rails(rustfs, broad, bucket) -> None:  # S3.3
    before = bucket_statements(rustfs.client(), bucket)
    for name, call in guard_rail_calls(rustfs.client(*broad), bucket).items():
        assert_access_denied(call), name
    assert bucket_statements(rustfs.client(), bucket) == before
    assert public_access(rustfs.client(), bucket) == dict.fromkeys(PAB_KEYS, True)


@pytest.mark.parametrize("bucket", LABS)
@pytest.mark.parametrize("who", ["broad", "qa-sandbox", "other-evaluator"])
def test_c15_the_system_zone_is_closed_by_name(  # S3.3, FR-LAB-006
    rustfs, accounts, broad, seeded, who: str, bucket: str
) -> None:
    other = HIDDEN_USER if bucket == "lab-cases" else EVAL_USER
    login = broad if who == "broad" else accounts[other if who == "other-evaluator" else who]
    client = rustfs.client(*login)
    if who == "broad":  # the control: it does reach the agent zone
        client.put_object(Bucket="artifacts", Key="c15", Body=b"d")
    for call in data_calls(client, bucket).values():
        assert_access_denied(call)
    s3 = importlib.import_module("sdlc.artifacts.s3")
    assert_access_denied(lambda: s3.S3Store(client, bucket).put("diff", "r", "p", b"x"))
    body = rustfs.client().get_object(Bucket=bucket, Key="case.json")["Body"].read()
    assert body == b"seeded"  # root still reads it, and nothing replaced it


@pytest.mark.parametrize(
    ("account", "bucket", "ops"),
    [("qa-sandbox", b, "get put delete list") for b in ("brain-bodies", *LABS)]
    + [("qa-gateway", "sessions", "get put delete list"), ("qa-gateway", "artifacts", "put delete")]
    + [(EVAL_USER, "artifacts", "get put list"), (HIDDEN_USER, "sessions", "get put list")],
)
def test_c16_agent_credentials_cannot_cross(  # S3.4
    rustfs, accounts, seeded, account: str, bucket: str, ops: str
) -> None:
    calls = data_calls(rustfs.client(*accounts[account]), bucket)
    for op in ops.split():
        assert_access_denied(calls[op])


@pytest.mark.parametrize("bucket", EXPECTED_BUCKETS)
def test_c17_a_login_with_no_policy_opens_nothing(rustfs, bare, seeded, bucket) -> None:  # S3.3
    for call in data_calls(rustfs.client(*bare), bucket).values():
        assert_access_denied(call)


def test_c18_no_iam_policy_is_broader_than_its_bucket(rustfs) -> None:  # S3.4
    for policy, (bucket, _) in POLICY_SCOPE.items():
        for _, resource, action in grants(rustfs, policy):
            assert resource.removesuffix("/*") == f"arn:aws:s3:::{bucket}", (policy, resource)
            assert "*" not in action and not action.startswith("admin:"), (policy, action)
            assert action not in ADMIN_ACTIONS, (policy, action)


OWN = {"qa-sandbox": "artifacts sessions payloads", "qa-gateway": "artifacts brain-bodies payloads"}
OWN |= {EVAL_USER: "lab-cases", HIDDEN_USER: "lab-hidden"}


@pytest.mark.parametrize("account", list(OWN))
def test_c18_list_buckets_shows_no_other_zone(rustfs, accounts, account) -> None:  # S3.4
    try:
        listed = rustfs.client(*accounts[account]).list_buckets()["Buckets"]
    except ClientError as error:
        assert error.response["Error"]["Code"] == "AccessDenied"
        return
    assert {bucket["Name"] for bucket in listed} <= set(OWN[account].split())


# S4: drift, and the store's own refusal of another bucket.


@pytest.mark.parametrize(
    ("bucket", "drift"),
    [("payloads", "policy"), ("lab-hidden", "policy"), ("sessions", "public-access-block")],
)
def test_c19_a_second_run_repairs_drift_and_keeps_objects(  # S4
    rustfs, seeded, bucket: str, drift: str
) -> None:
    root = rustfs.client()
    if drift == "policy":
        root.delete_bucket_policy(Bucket=bucket)
    else:
        root.delete_public_access_block(Bucket=bucket)
    got = rustfs.run_init()
    assert got.returncode == 0, got.stderr
    assert bucket_statements(root, bucket) == expected_statements(bucket, rustfs.root_access_key)
    assert public_access(root, bucket) == dict.fromkeys(PAB_KEYS, True)
    for name in EXPECTED_BUCKETS:
        assert root.get_object(Bucket=name, Key="case.json")["Body"].read() == b"seeded", name


@pytest.mark.parametrize("uri", ["s3://lab-cases/case.json", "file:///etc/hosts"])
def test_c19_a_foreign_ref_is_refused_by_the_store(as_account, rustfs, seeded, uri) -> None:  # S4
    s = as_account("qa-sandbox", "artifacts")
    for call in (s.get, s.delete):
        with pytest.raises(store.ForeignRefError):
            call(ArtifactRef(kind="diff", uri=uri))
    assert (
        rustfs.client().get_object(Bucket="lab-cases", Key="case.json")["Body"].read() == b"seeded"
    )
