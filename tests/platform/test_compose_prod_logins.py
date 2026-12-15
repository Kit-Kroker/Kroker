"""027 T113 (stage BE-1): the two login scripts of the prod stack, on real servers.

The contract is .workspace/tmp/be1-executor/t113/contract.md, section 13 (d04 and d08): Round B
of tests/platform/test_compose_prod.py ran out of its budget before them, and the implementer
wrote them here. Both carry the ``docker`` marker and skip without Docker.

d04: deploy/postgres/logins.sh with its two optional logins (027 T113) on a Postgres that takes
TLS with a client certificate, over what the migration job leaves behind (the six roles and the
five databases); then the vector extension in Hindsight's database, twice.
d08: deploy/rustfs/logins.sh on a RustFS 1.0.7 serving TLS from the issued pair, after T108's
init.sh: each login exists with its policies, may do exactly its zone, and keeps its password on
a second run.

Containers, volumes and networks are named kroker-test-t113b-* and removed by their fixtures.
Nothing a container writes under tmp_path stays root-owned: pytest must be able to remove its
own temp tree afterwards (the authority's certificate is copied out as text).
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import boto3
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[2]
PKI, PG_LOGINS = ROOT / "deploy/pki/issue.sh", ROOT / "deploy/postgres/logins.sh"
RS_INIT, RS_LOGINS = ROOT / "deploy/rustfs/init.sh", ROOT / "deploy/rustfs/logins.sh"
PG_IMAGE, RS_IMAGE = "pgvector/pgvector:1.0.0-pg16", "rustfs/rustfs:1.0.7"
TAG = f"kroker-test-t113b-{os.getpid()}"
VOLUMES: list[str] = []
SIX = {  # T104's six passwords, each valid for its script
    "KROKER_LOGIN_PASSWORD_CONTROL": "control-pass-1",
    "KROKER_LOGIN_PASSWORD_AGENT": "agent-pass-1",
    "KROKER_LOGIN_PASSWORD_GATEWAY": "gateway-pass-1",
    "KROKER_LOGIN_PASSWORD_SYSTEM": "system-pass-1",
    "KROKER_LOGIN_PASSWORD_SECRETS": "secrets-pass-1",
    "KROKER_LOGIN_PASSWORD_HARNESS": "harness-pass-1",
}
TWO = {
    "KROKER_LOGIN_PASSWORD_TEMPORAL": "temporal-pass-1",
    "KROKER_LOGIN_PASSWORD_HINDSIGHT": "hindsight-pass-1",
}
ROLES = (
    "kroker_control",
    "kroker_agent",
    "kroker_gateway",
    "kroker_system",
    "kroker_secrets",
    "kroker_harness",
)
RS_FOUR = {
    "KROKER_S3_PASSWORD_WORKER_CORE": "core-pass-1",
    "KROKER_S3_PASSWORD_WORKER_HARNESS": "harness-pass-1",
    "KROKER_S3_PASSWORD_EVAL": "eval-pass-1",
    "KROKER_S3_PASSWORD_HIDDEN": "hidden-pass-1",
}

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH"),
]


def docker(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        env={**os.environ, **(env or {})},
        capture_output=True,
        text=True,
        check=False,
    )


def poll(ready: Callable[[], bool], what: str) -> None:
    for _ in range(120):
        if ready():
            return
        time.sleep(0.5)
    pytest.fail(f"{what} never became ready")


@pytest.fixture(scope="module", autouse=True)
def _no_leaked_volume() -> Iterator[None]:
    """Fails the module if a volume outlived its fixture; module-scoped, so it runs once the
    module-scoped stacks are gone too."""
    yield
    for vol in VOLUMES:
        if docker("volume", "inspect", vol).returncode == 0:
            docker("volume", "rm", "-f", vol)
            pytest.fail(f"volume outlived its fixture: {vol}")


def issued(volume: str) -> None:
    """deploy/pki/issue.sh in the postgres image, as root, into the named volume."""
    assert PKI.is_file(), f"missing {PKI}"
    VOLUMES.append(volume)
    done = docker(
        "run",
        "--rm",
        "-v",
        f"{PKI}:/deploy/pki/issue.sh:ro",
        "-v",
        f"{volume}:/pki",
        "-e",
        "KROKER_PKI_DIR=/pki",
        "--entrypoint",
        "sh",
        PG_IMAGE,
        "/deploy/pki/issue.sh",
    )
    assert done.returncode == 0, done.stderr


def ca_of(volume: str, tmp_path: Path) -> Path:
    """The authority's certificate, read out as text: it is world-readable in the volume."""
    done = docker(
        "run", "--rm", "-v", f"{volume}:/pki:ro", "--entrypoint", "cat", PG_IMAGE, "/pki/ca.crt"
    )
    assert done.returncode == 0, done.stderr
    path = tmp_path / "ca.crt"
    path.write_text(done.stdout, encoding="utf-8")
    return path


# --- d04: the Postgres logins -----------------------------------------------------------------

PGSSL = {
    "PGSSLMODE": "verify-full",
    "PGSSLROOTCERT": "/pki/ca.crt",
    "PGSSLCERT": "/pki/admin/admin.crt",
    "PGSSLKEY": "/pki/admin/admin.key",
}


def admin(database: str) -> str:
    return (
        f"postgresql://postgres@postgres:5432/{database}?sslmode=verify-full"
        "&sslrootcert=/pki/ca.crt&sslcert=/pki/admin/admin.crt&sslkey=/pki/admin/admin.key"
    )


@contextmanager
def _stack(tag: str) -> Iterator[tuple[str, str, str]]:
    """Postgres under TLS on a private network, with the issued certificates. Yields (volume,
    network, the superuser's password)."""
    volume = f"{TAG}-{tag}-pki"
    net, box, secret = f"{TAG}-{tag}-net", f"{TAG}-{tag}-pg", secrets.token_urlsafe(16)
    issued(volume)
    docker("network", "create", net)
    started = docker(
        "run",
        "-d",
        "--rm",
        "--name",
        box,
        "--network",
        net,
        "--network-alias",
        "postgres",
        "-v",
        f"{volume}:/pki:ro",
        "-e",
        "POSTGRES_PASSWORD",
        PG_IMAGE,
        "postgres",
        "-c",
        "ssl=on",
        "-c",
        "ssl_cert_file=/pki/postgres/postgres.crt",
        "-c",
        "ssl_key_file=/pki/postgres/postgres.key",
        "-c",
        "ssl_ca_file=/pki/ca.crt",
        "-c",
        "hba_file=/pki/postgres/pg_hba.conf",
        "-c",
        "ident_file=/pki/postgres/pg_ident.conf",
        env={"POSTGRES_PASSWORD": secret},
    )
    try:
        assert started.returncode == 0, started.stderr
        poll(lambda: docker("exec", box, "pg_isready", "-h", "127.0.0.1").returncode == 0, box)
        yield volume, net, secret
    finally:
        docker("rm", "-f", "-v", box)
        docker("network", "rm", net)
        docker("volume", "rm", "-f", volume)


@pytest.fixture(scope="module")
def pg() -> Iterator[tuple[str, str, str]]:
    """One stack for the module, empty at first: its first test gives it the six roles and the five
    databases, as the migration job leaves them."""
    with _stack("m") as stack:
        yield stack


@pytest.fixture
def solo() -> Iterator[tuple[str, str, str]]:
    """A fresh stack per test, holding the six roles and the five databases and no service login:
    for a row that asks for one optional login alone."""
    with _stack(f"s{secrets.token_hex(3)}") as stack:
        done = psql(stack, "postgres", *(f"CREATE ROLE {role}" for role in ROLES))
        assert done.returncode == 0, done.stderr
        made = psql(
            stack,
            "postgres",
            "CREATE DATABASE kroker_control",
            "CREATE DATABASE kroker_data",
            "CREATE DATABASE temporal",
            "CREATE DATABASE temporal_visibility",
            "CREATE DATABASE hindsight",
        )
        assert made.returncode == 0, made.stderr
        yield stack


def psql(pg: tuple[str, str, str], database: str, *sql: str) -> subprocess.CompletedProcess[str]:
    volume, net, _ = pg
    args: list[str] = []
    for statement in sql:
        args += ["-c", statement]
    return docker(
        "run",
        "--rm",
        "--network",
        net,
        "-v",
        f"{volume}:/pki:ro",
        PG_IMAGE,
        "psql",
        admin(database),
        "-X",
        "-v",
        "ON_ERROR_STOP=1",
        "-At",
        *args,
    )


def logins(pg: tuple[str, str, str], passwords: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """deploy/postgres/logins.sh in the postgres image (root: it can read the admin key)."""
    volume, net, secret = pg
    assert PG_LOGINS.is_file(), f"missing {PG_LOGINS}"
    settings = {**passwords, **PGSSL}
    args: list[str] = []
    for key, value in settings.items():
        args += ["-e", f"{key}={value}"]
    return docker(
        "run",
        "--rm",
        "--network",
        net,
        "-v",
        f"{volume}:/pki:ro",
        "-v",
        f"{PG_LOGINS}:/deploy/postgres/logins.sh:ro",
        *args,
        "-e",
        "SQL_HOST=postgres",
        "-e",
        "SQL_USER=postgres",
        "-e",
        "SQL_PASSWORD",
        "--entrypoint",
        "sh",
        PG_IMAGE,
        "/deploy/postgres/logins.sh",
        env={"SQL_PASSWORD": secret},
    )


def test_d04_what_the_migration_job_leaves_and_no_service_login_yet(
    pg: tuple[str, str, str],
) -> None:
    done = psql(pg, "postgres", *(f"CREATE ROLE {role}" for role in ROLES))
    assert done.returncode == 0, done.stderr
    made = psql(
        pg,
        "postgres",
        "CREATE DATABASE kroker_control",
        "CREATE DATABASE kroker_data",
        "CREATE DATABASE temporal",
        "CREATE DATABASE temporal_visibility",
        "CREATE DATABASE hindsight",
    )
    assert made.returncode == 0, made.stderr
    without = logins(pg, SIX)
    assert without.returncode == 0, without.stderr
    assert "6 logins are in place" in without.stdout
    assert "temporal_login" not in without.stdout
    count = psql(
        pg,
        "postgres",
        "SELECT count(*) FROM pg_roles WHERE rolname IN ('temporal_login', 'hindsight_login')",
    )
    assert count.stdout.strip() == "0", count.stdout


def test_d04_with_the_two_each_login_owns_its_databases_and_keeps_them(
    pg: tuple[str, str, str],
) -> None:
    made = logins(pg, {**SIX, **TWO})
    assert made.returncode == 0, made.stderr
    assert "hindsight_login|1 temporal_login|2" in made.stdout, made.stdout
    read = psql(
        pg,
        "postgres",
        "SELECT d.datname || '=' || r.rolname FROM pg_database d "
        "JOIN pg_roles r ON r.oid = d.datdba "
        "WHERE d.datname IN ('temporal', 'temporal_visibility', 'hindsight') ORDER BY 1",
        "SELECT rolcanlogin AND NOT rolsuper FROM pg_roles WHERE rolname = 'temporal_login'",
        "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.member "
        "WHERE r.rolname IN ('temporal_login', 'hindsight_login')",
    )
    assert read.returncode == 0, read.stderr
    rows = read.stdout.split()
    assert rows == [
        "hindsight=hindsight_login",
        "temporal=temporal_login",
        "temporal_visibility=temporal_login",
        "t",
        "0",
    ], rows
    # Hindsight's login owns its database, so its own schema is its to make; the extension is
    # the superuser's, and the statement the compose's postgres-init runs repeats cleanly
    twice = psql(
        pg,
        "hindsight",
        "CREATE EXTENSION IF NOT EXISTS vector",
        "CREATE EXTENSION IF NOT EXISTS vector",
        "SELECT extversion FROM pg_extension WHERE extname = 'vector'",
    )
    assert twice.returncode == 0 and twice.stdout.strip(), twice.stderr
    again = logins(pg, {**SIX, **TWO})
    assert again.returncode == 0 and "hindsight_login|1 temporal_login|2" in again.stdout, (
        again.stderr
    )


@pytest.mark.parametrize(
    ("suffix", "login", "verdict"),
    [
        ("TEMPORAL", "temporal_login", "temporal_login|2"),
        ("HINDSIGHT", "hindsight_login", "hindsight_login|1"),
    ],
)
def test_d04_one_optional_login_alone_is_made_checked_and_named(
    solo: tuple[str, str, str], suffix: str, login: str, verdict: str
) -> None:
    """Each of the two is optional on its own (the script's own header): asked for alone, it is
    made, its own verdict row is checked, and the last line names it alone. The reviewer gate of
    round 1 found the verdict demanding both rows whenever either was asked for."""
    one = {f"KROKER_LOGIN_PASSWORD_{suffix}": TWO[f"KROKER_LOGIN_PASSWORD_{suffix}"]}
    made = logins(solo, {**SIX, **one})
    assert made.returncode == 0, made.stderr
    assert verdict in made.stdout, made.stdout
    other = "hindsight_login" if login == "temporal_login" else "temporal_login"
    assert other not in made.stdout, made.stdout
    assert f"logins: {login} is in place" in made.stdout, made.stdout


# --- d08: the RustFS logins -------------------------------------------------------------------


@pytest.fixture(scope="module")
def rustfs() -> Iterator[tuple[int, str, str, dict[str, str]]]:
    """RustFS 1.0.7 serving TLS from the issued pair, with T108's init.sh run as the compose's
    rustfs-init runs it. Yields (port, volume, container, the root login)."""
    volume, box = f"{TAG}-rs-pki", f"{TAG}-rs"
    assert RS_LOGINS.is_file() and RS_INIT.is_file(), "missing a rustfs script"
    issued(volume)
    root = {"RUSTFS_ACCESS_KEY": "kroker-root-qa", "RUSTFS_SECRET_KEY": secrets.token_urlsafe(24)}
    started = docker(
        "run",
        "-d",
        "--rm",
        "--name",
        box,
        "-p",
        "127.0.0.1:0:9000",
        "-v",
        f"{volume}:/pki:ro",
        "-v",
        f"{RS_INIT}:/deploy/rustfs/init.sh:ro",
        "-v",
        f"{RS_LOGINS}:/deploy/rustfs/logins.sh:ro",
        "-e",
        "RUSTFS_ACCESS_KEY",
        "-e",
        "RUSTFS_SECRET_KEY",
        "-e",
        "RUSTFS_VOLUMES=/data",
        "-e",
        "RUSTFS_TLS_PATH=/pki/rustfs",
        RS_IMAGE,
        env=root,
    )
    try:
        assert started.returncode == 0, started.stderr
        ready = ["curl", "-fsS", "--cacert", "/pki/ca.crt", "https://127.0.0.1:9000/health/ready"]
        poll(lambda: docker("exec", box, *ready).returncode == 0, box)
        port = int(docker("port", box, "9000").stdout.splitlines()[0].rsplit(":", 1)[1])
        yield port, volume, box, root
    finally:
        docker("rm", "-f", "-v", box)
        docker("volume", "rm", "-f", volume)


def rs_script(
    box: str, root: dict[str, str], script: str, passwords: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """A rustfs script in the box, over TLS, as the compose's rustfs-init calls it."""
    args: list[str] = ["-e", "RUSTFS_ENDPOINT=https://127.0.0.1:9000"]
    for key, value in {**root, **passwords}.items():
        args += ["-e", f"{key}={value}"]
    args += ["-e", "SSL_CERT_FILE=/pki/ca.crt", "-e", "CURL_CA_BUNDLE=/pki/ca.crt"]
    return docker("exec", *args, box, "/bin/sh", script)


def s3(port: int, ca: Path, access: str, secret: str) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=f"https://127.0.0.1:{port}",
        verify=str(ca),
        aws_access_key_id=access,
        aws_secret_access_key=secret,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def may(client: Any, call: str, **kwargs: Any) -> str:
    try:
        getattr(client, call)(**kwargs)
        return "yes"
    except ClientError as error:
        return error.response["Error"]["Code"]


def test_d08_after_init_each_login_may_do_exactly_its_zone_and_keeps_its_password(
    rustfs: tuple[int, str, str, dict[str, str]], tmp_path: Path
) -> None:
    port, volume, box, root = rustfs
    init = rs_script(box, root, "/deploy/rustfs/init.sh", {})
    assert init.returncode == 0, init.stderr
    made = rs_script(box, root, "/deploy/rustfs/logins.sh", RS_FOUR)
    assert made.returncode == 0, made.stderr + made.stdout
    assert "skipped kroker_gateway" in made.stdout and "created kroker_eval" in made.stdout
    assert "logins: 4 object-store logins are in place" in made.stdout, (
        made.stdout
    )  # not the gateway
    ca = ca_of(volume, tmp_path)
    core = s3(port, ca, "kroker_worker_core", RS_FOUR["KROKER_S3_PASSWORD_WORKER_CORE"])
    assert may(core, "put_object", Bucket="artifacts", Key="k", Body=b"x") == "yes"
    assert may(core, "put_object", Bucket="payloads", Key="k", Body=b"x") == "yes"
    assert may(core, "put_object", Bucket="lab-cases", Key="k", Body=b"x") == "AccessDenied"
    assert may(core, "list_objects_v2", Bucket="brain-bodies") == "AccessDenied"
    harness = s3(port, ca, "kroker_worker_harness", RS_FOUR["KROKER_S3_PASSWORD_WORKER_HARNESS"])
    assert may(harness, "put_object", Bucket="sessions", Key="k", Body=b"x") == "yes"
    assert may(harness, "put_object", Bucket="lab-hidden", Key="k", Body=b"x") == "AccessDenied"
    evaluator = s3(port, ca, "kroker_eval", RS_FOUR["KROKER_S3_PASSWORD_EVAL"])
    assert may(evaluator, "put_object", Bucket="lab-cases", Key="k", Body=b"x") == "yes"
    assert may(evaluator, "put_object", Bucket="lab-hidden", Key="k", Body=b"x") == "AccessDenied"
    assert may(evaluator, "put_object", Bucket="artifacts", Key="k", Body=b"x") == "AccessDenied"
    hidden = s3(port, ca, "kroker_hidden", RS_FOUR["KROKER_S3_PASSWORD_HIDDEN"])
    assert may(hidden, "put_object", Bucket="lab-hidden", Key="k", Body=b"x") == "yes"
    assert may(hidden, "put_object", Bucket="lab-cases", Key="k", Body=b"x") == "AccessDenied"
    # no gateway without its password
    assert may(s3(port, ca, "kroker_gateway", "anything"), "list_buckets") == "InvalidAccessKeyId"
    again = rs_script(
        box,
        root,
        "/deploy/rustfs/logins.sh",
        {**RS_FOUR, "KROKER_S3_PASSWORD_WORKER_CORE": "another-pass-2"},
    )
    assert again.returncode == 0 and "kept kroker_worker_core" in again.stdout, again.stderr
    other = s3(port, ca, "kroker_worker_core", "another-pass-2")
    assert may(other, "list_buckets") == "SignatureDoesNotMatch"


def test_d08_a_missing_short_or_option_like_password_is_refused_by_name(
    rustfs: tuple[int, str, str, dict[str, str]],
) -> None:
    _, _, box, root = rustfs
    missing = dict(RS_FOUR)
    missing.pop("KROKER_S3_PASSWORD_EVAL")
    outputs = ""
    for label, passwords, complaint in (
        ("missing", missing, "KROKER_S3_PASSWORD_EVAL is required"),
        ("short", {**RS_FOUR, "KROKER_S3_PASSWORD_HIDDEN": "short"}, "at least 8 characters"),
        ("dash", {**RS_FOUR, "KROKER_S3_PASSWORD_EVAL": "-leading"}, "must not start with a dash"),
    ):
        done = rs_script(box, root, "/deploy/rustfs/logins.sh", passwords)
        outputs += done.stdout + done.stderr
        assert done.returncode != 0 and complaint in done.stderr, (label, done.stderr)
    for value in (*RS_FOUR.values(), root["RUSTFS_SECRET_KEY"]):
        assert value not in outputs, "a password was printed"
