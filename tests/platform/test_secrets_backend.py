"""027 T213 (stage BE-4): the secrets store, sdlc.secrets, on Postgres.

The contract is .workspace/tmp/be4/t213/contract.md. This file is round A (qa-happy): the valid
names and values, the envelope round trip, the store's set / get / describe / rotate, and the
sdlc secrets verbs. Every test is RED until sdlc.secrets exists. sdlc.secrets* is imported lazily,
inside helpers, so each test is counted RED on its own.

The docker tests carry the docker marker. They share one module-scoped Postgres container of the
pinned image, migrated by kroker_migrate, with a login that is a member of kroker_secrets (the
role that owns secrets.secret). The container and its anonymous volume are removed at the end;
the module's guard fails the run if the volume outlived the container.
"""

import argparse
import base64
import dataclasses
import getpass
import importlib
import io
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

PG_IMAGE = "postgres:16.16"
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DB = "t213_data"
DB_VARS = (
    "KROKER_CONTROL_DB",
    "KROKER_DATA_DB",
    "TEMPORAL_DB",
    "TEMPORAL_VISIBILITY_DB",
    "HINDSIGHT_DB",
)
DATA_MOUNT = (
    '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
)
TABLE = "secrets.secret"
CANARY = "canary-t213"
KEY_A = base64.b64encode(bytes(range(32))).decode()
KEY_B = base64.b64encode(bytes(range(100, 132))).decode()
KEY_C = base64.b64encode(bytes(range(64, 96))).decode()
VOLUME_OF: dict[str, str] = {}  # the Postgres container's anonymous data volume, for the guard


# --- lazy imports: each test is RED on its own until the module exists -------------------------


def pkg() -> Any:
    """sdlc.secrets, the package whose surface the callers import."""
    return importlib.import_module("sdlc.secrets")


def backend_mod() -> Any:
    """sdlc.secrets.backend: the envelope, the errors, the keyring and the store."""
    return importlib.import_module("sdlc.secrets.backend")


def cli_mod() -> Any:
    """sdlc.secrets.cli: the verbs' entry points."""
    return importlib.import_module("sdlc.secrets.cli")


def pools_mod() -> Any:
    """sdlc.storage.postgres: RolePools, which the store is given."""
    return importlib.import_module("sdlc.storage.postgres")


def ring(current: str, previous: str = "") -> Any:
    """A keyring built from the environment, the way the worker builds it."""
    env = {"KROKER_SECRETS_KEY": current}
    if previous:
        env["KROKER_SECRETS_KEY_PREVIOUS"] = previous
    return backend_mod().Keyring.from_env(env)


def feed(monkeypatch: pytest.MonkeyPatch, data: bytes) -> None:
    """Makes sys.stdin a non-TTY stream that holds exactly these bytes, CRLF kept."""
    stdin = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", newline="")
    monkeypatch.setattr(sys, "stdin", stdin)


def parse(*argv: str) -> argparse.Namespace:
    """The secrets verbs parsed by add_secrets_parser, on a parser of their own."""
    parser = argparse.ArgumentParser(prog="sdlc")
    sub = parser.add_subparsers(dest="cmd", required=True)
    cli_mod().add_secrets_parser(sub)
    return parser.parse_args(argv)


# --- fast tier: names, keys, envelope, errors, wiring (no docker) ------------------------------

VALID_NAMES = [
    "company/acme",
    "company/0-acme_api",
    "project/p1/api-key",
    "project/my_proj/x",
    "project/a/b",
]


@pytest.mark.parametrize("name", VALID_NAMES)
def test_h01_a_name_of_either_shape_is_returned_unchanged(name):
    assert backend_mod().check_name(name) == name


def test_h02_the_package_re_exports_the_surface_its_callers_import():
    names = (
        "SecretsError", "SecretNameError", "SecretValueError", "SecretNotFound",
        "SecretsKeyError", "SecretDecryptError", "Keyring", "SecretMeta", "SecretsBackend",
        "PostgresSecretsBackend", "seal", "open_envelope", "check_name", "MAX_VALUE_BYTES",
    )  # fmt: skip
    for name in names:
        assert hasattr(pkg(), name), name


def test_h03_every_secrets_error_is_a_subclass_of_secrets_error():
    b = backend_mod()
    for cls in (
        b.SecretNameError, b.SecretValueError, b.SecretNotFound,
        b.SecretsKeyError, b.SecretDecryptError,
    ):  # fmt: skip
        assert issubclass(cls, b.SecretsError), cls.__name__


def test_h04_the_install_key_is_read_from_the_environment_with_whitespace_ignored():
    keyring = backend_mod().Keyring.from_env({"KROKER_SECRETS_KEY": f"  {KEY_A}\n"})
    assert isinstance(keyring, backend_mod().Keyring)


def test_h05_previous_keys_are_read_as_a_comma_separated_list_beside_the_install_key():
    keyring = backend_mod().Keyring.from_env(
        {"KROKER_SECRETS_KEY": KEY_B, "KROKER_SECRETS_KEY_PREVIOUS": f"{KEY_A}, {KEY_C}"}
    )
    assert isinstance(keyring, backend_mod().Keyring)


def test_h06_seal_then_open_returns_the_value_and_the_blob_holds_no_clear_secret():
    b = backend_mod()
    keyring = ring(KEY_A)
    value = f"{CANARY}-h06"
    blob = b.seal(keyring, "company/acme", value)
    assert isinstance(blob, bytes)
    assert b.open_envelope(keyring, "company/acme", blob) == value
    for clear in (value.encode(), CANARY.encode(), base64.b64decode(KEY_A), KEY_A.encode()):
        assert clear not in blob


def test_h07_two_seals_of_the_same_value_differ_and_both_open():
    b = backend_mod()
    keyring = ring(KEY_A)
    first = b.seal(keyring, "company/acme", f"{CANARY}-h07")
    second = b.seal(keyring, "company/acme", f"{CANARY}-h07")
    assert first != second
    assert b.open_envelope(keyring, "company/acme", first) == f"{CANARY}-h07"
    assert b.open_envelope(keyring, "company/acme", second) == f"{CANARY}-h07"


def test_h08_a_blob_sealed_under_a_previous_key_opens_and_a_new_seal_never_uses_the_previous():
    b = backend_mod()
    old = b.seal(ring(KEY_A), "company/acme", f"{CANARY}-h08")
    rotating = ring(KEY_B, previous=KEY_A)
    assert b.open_envelope(rotating, "company/acme", old) == f"{CANARY}-h08"
    fresh = b.seal(rotating, "company/acme", f"{CANARY}-h08")
    assert b.open_envelope(ring(KEY_B), "company/acme", fresh) == f"{CANARY}-h08"


def test_h09_a_value_of_exactly_the_maximum_size_and_a_multibyte_value_round_trip():
    b = backend_mod()
    keyring = ring(KEY_A)
    assert b.MAX_VALUE_BYTES == 65536
    big = "é" * (b.MAX_VALUE_BYTES // 2)
    assert len(big.encode("utf-8")) == b.MAX_VALUE_BYTES
    assert b.open_envelope(keyring, "company/big", b.seal(keyring, "company/big", big)) == big
    many = f"ключ-🔑-{CANARY}-h09"
    assert b.open_envelope(keyring, "company/many", b.seal(keyring, "company/many", many)) == many


def test_h10_secret_meta_is_a_frozen_value_of_name_set_by_and_an_aware_set_at():
    b = backend_mod()
    when = datetime.now(UTC)
    meta = b.SecretMeta(name="company/acme", set_by="cli:alice", set_at=when)
    assert (meta.name, meta.set_by, meta.set_at) == ("company/acme", "cli:alice", when)
    with pytest.raises(dataclasses.FrozenInstanceError):
        meta.set_by = "mallory"


@pytest.mark.parametrize(
    "argv",
    [
        ("secrets", "set", "company/acme", "--by", "alice"),
        ("secrets", "set", "project/p1/api-key"),
        ("secrets", "rotate"),
    ],
)
def test_h11_the_secrets_verbs_parse_their_documented_arguments(argv):
    args = parse(*argv)
    assert args.cmd == "secrets"


def test_h12_the_operator_cli_builds_the_secrets_verbs_and_they_need_no_temporal():
    from sdlc.cli import _needs_temporal_client, build_parser

    args = build_parser().parse_args(["secrets", "rotate"])
    assert args.cmd == "secrets"
    assert _needs_temporal_client(args) is False


# --- docker tier: the store, the stored row, rotation and the verbs ----------------------------


def docker(*argv: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, timeout=300, check=False, env=env
    )


def poll(check: Callable[[], bool], what: str, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() > deadline:
            pytest.fail(f"timed out waiting for {what}")
        time.sleep(1)


class Stack:
    """One throwaway Postgres, migrated, with a login that is a member of kroker_secrets."""

    def __init__(self, pg_name: str, pw: str) -> None:
        self.pg, self.pw, self.port = pg_name, pw, 0
        self.login_pw = secrets.token_urlsafe(18)

    @property
    def secrets_dsn(self) -> str:
        """The DSN the worker is given as KROKER_DATA_DSN_SECRETS."""
        return (
            f"postgresql://kroker_secrets_login:{self.login_pw}@127.0.0.1:{self.port}"
            f"/{DATA_DB}?connect_timeout=5"
        )

    def _connect(self, db: str) -> Any:
        psycopg = importlib.import_module("psycopg")
        return psycopg.connect(
            host="127.0.0.1", port=self.port, dbname=db, user="postgres",
            password=self.pw, autocommit=True, connect_timeout=5,
        )  # fmt: skip

    def run(self, sql: str, db: str = DATA_DB) -> None:
        """One statement that returns no rows, as the superuser."""
        with self._connect(db) as conn:
            conn.execute(sql)

    def rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple]:
        """One statement that returns rows, as the superuser, on the data store."""
        with self._connect(DATA_DB) as conn:
            return conn.execute(sql, params).fetchall()

    def install(self) -> None:
        """The real install: kroker_migrate applies both stores and the roles; then the login
        is made by SQL, a member of the role the migration created."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("KROKER_")}
        env = {k: v for k, v in env.items() if k not in DB_VARS}
        env |= {
            "KROKER_MIGRATE_DSN": (
                f"postgresql://postgres:{self.pw}@127.0.0.1:{self.port}/postgres?connect_timeout=5"
            ),
            "KROKER_CONTROL_DB": "t213_control",
            "KROKER_DATA_DB": DATA_DB,
            "TEMPORAL_DB": "t213_temporal",
            "TEMPORAL_VISIBILITY_DB": "t213_temporal_vis",
            "HINDSIGHT_DB": "t213_hindsight",
        }
        done = subprocess.run(
            [sys.executable, "-m", "kroker_migrate", "apply"], cwd=REPO_ROOT, env=env,
            capture_output=True, text=True, timeout=300, check=False,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr
        login = f"CREATE ROLE kroker_secrets_login LOGIN PASSWORD '{self.login_pw}'"
        self.run(f"{login} IN ROLE kroker_secrets", db="postgres")


@pytest.fixture(autouse=True, scope="module")
def _no_leaked_volume() -> Iterator[None]:
    """Fails the module if the Postgres container's anonymous data volume outlived it."""
    yield
    volume = VOLUME_OF.pop("pg_data", "")
    if not volume or docker("volume", "inspect", volume).returncode != 0:
        return
    docker("volume", "rm", volume)
    pytest.fail(
        "the postgres anonymous /var/lib/postgresql/data volume outlived its container: "
        f"{volume[:12]}; remove containers with 'docker rm -f -v'"
    )


@pytest.fixture(scope="module")
def stack() -> Iterator[Stack]:
    """One Postgres container of the pinned image, migrated, removed with its volume."""
    if shutil.which("docker") is None:
        pytest.skip("docker not on PATH")
    name = f"kroker-test-t213-pg-{os.getpid()}"
    made = Stack(name, secrets.token_urlsafe(18))
    try:
        run = ["run", "-d", "--name", name, "-e", "POSTGRES_PASSWORD", "-p", "127.0.0.1:0:5432"]
        started = docker(
            *run, PG_IMAGE, env={**os.environ, "POSTGRES_PASSWORD": made.pw}
        )  # fmt: skip
        assert started.returncode == 0, started.stderr
        VOLUME_OF["pg_data"] = docker("inspect", "-f", DATA_MOUNT, name).stdout.strip()
        made.port = int(docker("port", name, "5432").stdout.splitlines()[0].rsplit(":", 1)[1])
        ready = ["exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        poll(lambda: docker(*ready).returncode == 0, "postgres ready")
        made.install()
        yield made
    finally:
        docker("rm", "-f", "-v", name)


@pytest.fixture
def clean(stack: Stack) -> None:
    """An empty secrets table, as the superuser, before each docker test."""
    stack.run(f"TRUNCATE {TABLE}")


@pytest.fixture
def pools(clean: None, stack: Stack) -> Iterator[Any]:
    """RolePools built from KROKER_DATA_DSN_SECRETS alone: the pools a worker would be given."""
    made = pools_mod().RolePools.from_env(
        {"KROKER_DATA_DSN_SECRETS": stack.secrets_dsn}, roles=["kroker_secrets"]
    )
    try:
        yield made
    finally:
        made.close()


@pytest.fixture
def backend(pools: Any) -> Any:
    """The store, over kroker_secrets' pools, sealed under KEY_A."""
    return backend_mod().PostgresSecretsBackend(pools, ring(KEY_A))


@pytest.fixture
def cli_env(clean: None, monkeypatch: pytest.MonkeyPatch, stack: Stack) -> None:
    """The environment the verbs read: the data DSN and the install key."""
    monkeypatch.setenv("KROKER_DATA_DSN_SECRETS", stack.secrets_dsn)
    monkeypatch.setenv("KROKER_SECRETS_KEY", KEY_A)
    monkeypatch.delenv("KROKER_SECRETS_KEY_PREVIOUS", raising=False)


@pytest.mark.docker
def test_d01_set_then_get_returns_the_value_and_describe_reports_the_meta(backend):
    b = backend_mod()
    meta = backend.set("company/acme", f"{CANARY}-d01", set_by="alice")
    assert isinstance(meta, b.SecretMeta)
    assert (meta.name, meta.set_by) == ("company/acme", "alice")
    assert meta.set_at.tzinfo is not None
    assert backend.get("company/acme") == f"{CANARY}-d01"
    described = backend.describe("company/acme")
    assert (described.name, described.set_by) == ("company/acme", "alice")
    assert described.set_at.tzinfo is not None


@pytest.mark.docker
def test_d02_a_project_name_and_a_company_name_are_stored_on_their_own_rows(backend, stack):
    backend.set("project/p1/api-key", f"{CANARY}-d02-p", set_by="alice")
    backend.set("company/acme", f"{CANARY}-d02-c", set_by="alice")
    assert backend.get("project/p1/api-key") == f"{CANARY}-d02-p"
    assert backend.get("company/acme") == f"{CANARY}-d02-c"
    assert stack.rows(f"SELECT count(*) FROM {TABLE}") == [(2,)]


@pytest.mark.docker
def test_d03_get_of_an_absent_name_raises_not_found_and_describe_returns_none(backend):
    b = backend_mod()
    with pytest.raises(b.SecretNotFound):
        backend.get("company/ghost")
    assert backend.describe("company/ghost") is None


@pytest.mark.docker
def test_d04_describe_reads_the_meta_of_a_row_that_no_key_of_its_ring_can_open(pools, backend):
    backend.set("company/acme", f"{CANARY}-d04", set_by="alice")
    other = backend_mod().PostgresSecretsBackend(pools, ring(KEY_B))
    meta = other.describe("company/acme")
    assert meta is not None
    assert (meta.name, meta.set_by) == ("company/acme", "alice")


@pytest.mark.docker
def test_d05_set_on_an_existing_name_replaces_the_one_row_and_moves_set_by_and_set_at(
    backend, stack
):
    backend.set("company/acme", f"{CANARY}-d05-old", set_by="alice")
    before = backend.describe("company/acme")
    time.sleep(0.05)
    backend.set("company/acme", f"{CANARY}-d05-new", set_by="bob")
    assert backend.get("company/acme") == f"{CANARY}-d05-new"
    assert stack.rows(f"SELECT count(*) FROM {TABLE} WHERE name = %s", ("company/acme",)) == [(1,)]
    after = backend.describe("company/acme")
    assert after.set_by == "bob"
    assert after.set_at > before.set_at


@pytest.mark.docker
def test_d06_the_row_holds_the_envelope_and_no_clear_value_or_key(backend, stack):
    backend.set("company/acme", f"{CANARY}-d06", set_by="alice")
    ((name, value, set_by, set_at),) = stack.rows(
        f"SELECT name, value, set_by, set_at FROM {TABLE}"
    )
    assert (name, set_by) == ("company/acme", "alice")
    assert set_at.tzinfo is not None
    blob = bytes(value)
    assert f"{CANARY}-d06".encode() not in blob
    assert base64.b64decode(KEY_A) not in blob


@pytest.mark.docker
def test_d07_rotate_rewraps_every_row_under_the_new_install_key_and_counts_them(pools, backend):
    b = backend_mod()
    names = ("company/acme", "project/p1/api-key")
    backend.set(names[0], f"{CANARY}-d07-a", set_by="alice")
    backend.set(names[1], f"{CANARY}-d07-b", set_by="bob")
    rotating = b.PostgresSecretsBackend(pools, ring(KEY_B, previous=KEY_A))
    before = {n: rotating.describe(n) for n in names}
    assert rotating.rotate() == 2
    assert rotating.rotate() == 0, "rows already under the current key are not counted"
    for n in names:
        now = rotating.describe(n)
        assert (now.set_by, now.set_at) == (before[n].set_by, before[n].set_at), n
    only_new = b.PostgresSecretsBackend(pools, ring(KEY_B))
    assert only_new.get(names[0]) == f"{CANARY}-d07-a"
    assert only_new.get(names[1]) == f"{CANARY}-d07-b"


@pytest.mark.docker
def test_d08_rotate_on_an_empty_table_returns_zero(pools):
    b = backend_mod()
    assert b.PostgresSecretsBackend(pools, ring(KEY_B, previous=KEY_A)).rotate() == 0


@pytest.mark.docker
def test_c01_secrets_set_reads_the_value_from_stdin_and_prints_only_the_name(
    cli_env, pools, monkeypatch, capsys
):
    feed(monkeypatch, f"{CANARY}-c01\n".encode())
    assert cli_mod().run_secrets(parse("secrets", "set", "company/acme", "--by", "alice")) == 0
    out = capsys.readouterr()
    assert "company/acme" in out.out
    assert CANARY not in out.out + out.err
    stored = backend_mod().PostgresSecretsBackend(pools, ring(KEY_A))
    assert stored.get("company/acme") == f"{CANARY}-c01"


@pytest.mark.docker
def test_c02_only_one_trailing_newline_is_stripped_and_a_crlf_counts_as_one(
    cli_env, pools, monkeypatch, capsys
):
    feed(monkeypatch, b"crlf-value\r\n")
    assert cli_mod().run_secrets(parse("secrets", "set", "company/crlf", "--by", "a")) == 0
    feed(monkeypatch, b"line1\nline2\n\n")
    assert cli_mod().run_secrets(parse("secrets", "set", "company/double", "--by", "a")) == 0
    stored = backend_mod().PostgresSecretsBackend(pools, ring(KEY_A))
    assert stored.get("company/crlf") == "crlf-value"
    assert stored.get("company/double") == "line1\nline2\n"


@pytest.mark.docker
def test_c03_by_defaults_to_the_os_user_as_the_cli_name(cli_env, pools, monkeypatch, capsys):
    feed(monkeypatch, b"v\n")
    assert cli_mod().run_secrets(parse("secrets", "set", "company/defaulted")) == 0
    stored = backend_mod().PostgresSecretsBackend(pools, ring(KEY_A))
    assert stored.describe("company/defaulted").set_by == f"cli:{getpass.getuser()}"


@pytest.mark.docker
def test_c04_secrets_rotate_prints_the_count_and_exits_zero(cli_env, pools, monkeypatch, capsys):
    b = backend_mod()
    sealing = b.PostgresSecretsBackend(pools, ring(KEY_A))
    sealing.set("company/acme", f"{CANARY}-c04-a", set_by="alice")
    sealing.set("company/beta", f"{CANARY}-c04-b", set_by="alice")
    monkeypatch.setenv("KROKER_SECRETS_KEY", KEY_B)
    monkeypatch.setenv("KROKER_SECRETS_KEY_PREVIOUS", KEY_A)
    assert cli_mod().run_secrets(parse("secrets", "rotate")) == 0
    assert re.search(r"\b2\b", capsys.readouterr().out)
    assert b.PostgresSecretsBackend(pools, ring(KEY_B)).get("company/acme") == f"{CANARY}-c04-a"
