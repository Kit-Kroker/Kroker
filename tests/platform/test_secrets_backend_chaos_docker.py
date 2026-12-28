"""T213 round B, docker tier: the chaos and edge tests of `sdlc.secrets` that need one throwaway
Postgres (`postgres:16.16`, migrated by kroker_migrate, removed with its volume). The fast tier,
the names, envelope, key, and CLI tests that need no docker, is `test_secrets_backend_chaos.py`;
this file imports its helpers and canaries from there. Written from
`.workspace/tmp/be4/t213/contract.md`.

Every `sdlc.secrets` import is lazy, inside a helper or a test, so each test is RED on its own.
"""

import dataclasses
import importlib
import logging
import os
import pty
import re
import secrets
import select
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from tests.platform.test_secrets_backend_chaos import (
    BY,
    CLI_USER,
    DATA_DB,
    DATA_MOUNT,
    DB_VARS,
    LOGINS,
    NAME,
    OTHER,
    PG_IMAGE,
    REFUSED,
    REPO_ROOT,
    VALUE,
    VOLUME_OF,
    _b64,
    _chain_text,
    _clean_failure,
    _cli,
    _cli_env,
    _key,
    _race,
    _require_command,
    _ring,
    _secrets,
)

# --- docker tier: one throwaway Postgres ------------------------------------------------------


class Stack:
    """One throwaway Postgres: the migrated stores, and one login per data role."""

    def __init__(self, net: str, pg_name: str, pw: str) -> None:
        self.net, self.pg, self.pw, self.port = net, pg_name, pw, 0
        self.login_pw = {login: secrets.token_urlsafe(18) for login in LOGINS}

    def dsn_for(self, login: str) -> str:
        return (
            f"postgresql://{login}:{self.login_pw[login]}@127.0.0.1:{self.port}"
            f"/{DATA_DB}?connect_timeout=5"
        )

    @property
    def secrets_dsn(self) -> str:
        return self.dsn_for("kroker_secrets_login")

    def _connect(self, db: str, user: str = "postgres", password: str | None = None) -> Any:
        psycopg = importlib.import_module("psycopg")
        return psycopg.connect(
            host="127.0.0.1", port=self.port, dbname=db, user=user,
            password=password or self.pw, autocommit=True, connect_timeout=5,
        )  # fmt: skip

    def run(self, sql: str, params: tuple[Any, ...] = (), db: str = DATA_DB) -> None:
        with self._connect(db) as conn:
            conn.execute(sql, params)

    def rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple]:
        with self._connect(DATA_DB) as conn:
            return conn.execute(sql, params).fetchall()

    def as_login(self, login: str, sql: str) -> list[tuple]:
        with self._connect(DATA_DB, user=login, password=self.login_pw[login]) as conn:
            return conn.execute(sql).fetchall()

    def install(self) -> None:
        """The real install: kroker_migrate applies the stores, then each login is made by SQL and
        is a member of the role it stands for."""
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
        for login, role in LOGINS.items():
            self.run(
                f"CREATE ROLE {login} LOGIN PASSWORD '{self.login_pw[login]}' IN ROLE {role}",
                db="postgres",
            )


def _docker(*argv: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, timeout=300, check=False, env=env
    )


def _poll(check: Callable[[], bool], what: str, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.5)
    raise AssertionError(f"timed out waiting for {what}")


@pytest.fixture(autouse=True, scope="module")
def _no_leaked_volume() -> Iterator[None]:
    """Fails the module if the Postgres container's anonymous data volume outlived it."""
    yield
    volume = VOLUME_OF.pop("pg_data", "")
    if not volume or _docker("volume", "inspect", volume).returncode != 0:
        return
    _docker("volume", "rm", volume)
    pytest.fail(
        "the postgres anonymous /var/lib/postgresql/data volume outlived its container: "
        f"{volume[:12]}; remove containers with 'docker rm -f -v'"
    )


@pytest.fixture(scope="module")
def stack() -> Iterator[Stack]:
    if shutil.which("docker") is None:
        pytest.skip("docker not on PATH")
    pid = os.getpid()
    net, name = f"kroker-test-t213-net-{pid}", f"kroker-test-t213-pg-{pid}"
    made = Stack(net, name, secrets.token_urlsafe(18))
    assert _docker("network", "create", net).returncode == 0
    try:
        started = _docker(
            "run", "-d", "--name", name, "--network", net, "-e", "POSTGRES_PASSWORD",
            "-p", "127.0.0.1:0:5432", PG_IMAGE,
            env={**os.environ, "POSTGRES_PASSWORD": made.pw},
        )  # fmt: skip
        assert started.returncode == 0, started.stderr
        VOLUME_OF["pg_data"] = _docker("inspect", "-f", DATA_MOUNT, name).stdout.strip()
        made.port = int(_docker("port", name, "5432").stdout.splitlines()[0].rsplit(":", 1)[1])
        ready = ["exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        _poll(lambda: _docker(*ready).returncode == 0, "postgres ready")
        made.install()
        yield made
    finally:
        _docker("rm", "-f", "-v", name)
        _docker("network", "rm", net)


@pytest.fixture
def pools(stack: Stack) -> Iterator[Any]:
    """The real RolePools, with kroker_secrets' login, on an empty table."""
    stack.run("TRUNCATE secrets.secret")
    role_pools = importlib.import_module("sdlc.storage.postgres").RolePools.from_env(
        env={"KROKER_DATA_DSN_SECRETS": stack.secrets_dsn}, roles=("kroker_secrets",),
    )  # fmt: skip
    try:
        yield role_pools
    finally:
        role_pools.close()


def _be(pools: Any, current: bytes, previous: tuple[bytes, ...] = ()) -> Any:
    return _secrets().PostgresSecretsBackend(pools, _ring(current, previous))


def _table(stack: Stack) -> list[tuple]:
    return stack.rows("SELECT name, value, set_by, set_at FROM secrets.secret ORDER BY name")


def _blob(stack: Stack, name: str) -> bytes:
    return bytes(stack.rows("SELECT value FROM secrets.secret WHERE name = %s", (name,))[0][0])


def _store_env(stack: Stack, raw: bytes, previous: tuple[bytes, ...] = ()) -> dict[str, str]:
    env = {"KROKER_DATA_DSN_SECRETS": stack.secrets_dsn, "KROKER_SECRETS_KEY": _b64(raw)}
    if previous:
        env["KROKER_SECRETS_KEY_PREVIOUS"] = ",".join(_b64(k) for k in previous)
    return env


# --- docker: the backend -----------------------------------------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize(
    "value",
    [
        "a\x00b",
        " \t spaced \r\n",
        "\u65e5\u672c\u8a9e \U0001f600",
        "line1\nline2\n",
        "x" * 1000,
        "\u00e9" * 32768,
    ],  # fmt: skip
    ids=["nul", "whitespace", "unicode-emoji", "newlines", "x-1000", "e-acute-64k-bytes"],
)
def test_d01_edge_values_round_trip_exactly(pools, value):
    be = _be(pools, _key())
    be.set(NAME, value, BY)
    assert be.get(NAME) == value


@pytest.mark.docker
def test_d02_the_size_limit_counts_bytes_not_characters(pools, stack):
    be = _be(pools, _key())
    be.set(NAME, "\u00e9" * 32768, BY)  # 65536 bytes: accepted
    assert be.get(NAME) == "\u00e9" * 32768
    with pytest.raises(_secrets().SecretValueError):
        be.set(NAME, "\u00e9" * 32769, BY)  # 65538 bytes
    with pytest.raises(_secrets().SecretValueError):
        be.set(OTHER, "x" * 65537, BY)
    assert be.get(NAME) == "\u00e9" * 32768  # the refused write changed nothing
    assert stack.rows("SELECT count(*) FROM secrets.secret WHERE name = %s", (OTHER,))[0][0] == 0


@pytest.mark.docker
def test_d03_a_second_set_replaces_the_row_and_its_metadata(pools, stack):
    be = _be(pools, _key())
    first = be.set(NAME, "first", "ops:alice")
    second = be.set(NAME, "second", "ops:bob")
    assert be.get(NAME) == "second"
    assert stack.rows("SELECT count(*) FROM secrets.secret")[0][0] == 1
    assert second.set_by == "ops:bob"
    assert second.set_at >= first.set_at
    assert second.set_at.tzinfo is not None


@pytest.mark.docker
def test_d04_an_absent_name_is_not_found_and_describes_as_none(pools):
    be = _be(pools, _key())
    with pytest.raises(_secrets().SecretNotFound):
        be.get(NAME)
    assert be.describe(NAME) is None


@pytest.mark.docker
def test_d05_describe_reads_the_metadata_and_never_opens_the_value(pools, stack):
    raw = _key()
    _be(pools, raw).set(NAME, VALUE, BY)
    wrong = _be(pools, _key())
    meta = wrong.describe(NAME)
    assert meta is not None and meta.name == NAME
    with pytest.raises(_secrets().SecretDecryptError):
        wrong.get(NAME)
    stack.run("UPDATE secrets.secret SET value = %s WHERE name = %s", (b"\x00" * 40, NAME))
    assert _be(pools, raw).describe(NAME).set_by == BY


@pytest.mark.docker
def test_d06_the_metadata_has_three_fields_no_value_and_is_frozen(pools):
    meta = _be(pools, _key()).set(NAME, VALUE, BY)
    assert {f.name for f in dataclasses.fields(meta)} == {"name", "set_by", "set_at"}
    shown = repr(meta) + str(meta) + repr(dataclasses.asdict(meta))
    assert VALUE not in shown
    with pytest.raises(dataclasses.FrozenInstanceError):
        meta.name = "company/other"  # type: ignore[misc]


@pytest.mark.docker
def test_d07_no_log_record_or_stream_holds_the_value_or_the_key(pools, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    raw = _key()
    be = _be(pools, raw)
    be.set(NAME, VALUE, BY)
    be.get(NAME)
    be.describe(NAME)
    be.rotate()
    with pytest.raises(_secrets().SecretDecryptError):
        _be(pools, _key()).get(NAME)
    out = capsys.readouterr()
    text = caplog.text + out.out + out.err + "".join(r.getMessage() for r in caplog.records)
    assert VALUE not in text
    assert _b64(raw) not in text
    assert raw.hex() not in text


@pytest.mark.docker
def test_d08_the_table_holds_no_value_no_key_and_no_key_text(pools, stack):
    raw = _key()
    _be(pools, raw).set(NAME, VALUE, BY)
    blob, set_by = stack.rows("SELECT value, set_by FROM secrets.secret WHERE name = %s", (NAME,))[
        0
    ]
    blob = bytes(blob)
    assert VALUE.encode() not in blob
    assert raw not in blob
    assert _b64(raw).encode() not in blob
    assert set_by == BY


@pytest.mark.docker
def test_d09_swapped_envelopes_open_under_neither_name(pools, stack):
    be = _be(pools, _key())
    be.set(NAME, "value-one", BY)
    be.set(OTHER, "value-two", BY)
    stack.run(
        "UPDATE secrets.secret SET value = (SELECT value FROM secrets.secret WHERE name = %s)"
        " WHERE name = %s",
        (OTHER, NAME),
    )
    with pytest.raises(_secrets().SecretDecryptError):
        be.get(NAME)
    assert be.get(OTHER) == "value-two"


@pytest.mark.docker
@pytest.mark.parametrize(
    "junk_kind",
    ["empty", "one-byte", "random-200", "truncated-real"],
)
def test_d10_a_garbage_or_truncated_row_is_a_decrypt_error_and_describe_still_works(
    pools, stack, junk_kind
):
    be = _be(pools, _key())
    be.set(NAME, VALUE, BY)
    real = _blob(stack, NAME)
    junk = {
        "empty": b"",
        "one-byte": b"\x01",
        "random-200": secrets.token_bytes(200),
        "truncated-real": real[: len(real) // 2],
    }[junk_kind]
    stack.run("UPDATE secrets.secret SET value = %s WHERE name = %s", (junk, NAME))
    with pytest.raises(_secrets().SecretDecryptError):
        be.get(NAME)
    assert be.describe(NAME).set_by == BY


@pytest.mark.docker
def test_d11_rotate_rewraps_every_row_once_and_keeps_values_and_metadata(pools, stack):
    old, new = _key(), _key()
    rows = [("company/a", "v-a", "ops:a"), ("company/b", "v-b", "ops:b"), (OTHER, "v-c", "ops:c")]
    old_be = _be(pools, old)
    for name, value, by in rows:
        old_be.set(name, value, by)
    before = {r[0]: r for r in _table(stack)}
    assert _be(pools, new, (old,)).rotate() == 3
    after = {r[0]: r for r in _table(stack)}
    assert after.keys() == before.keys()
    for name in before:
        assert after[name][1] != before[name][1]  # re-wrapped: the stored blob changed
        assert after[name][2] == before[name][2]  # set_by kept
        assert after[name][3] == before[name][3]  # set_at kept
    assert _be(pools, new, (old,)).rotate() == 0
    only_new = _be(pools, new)
    for name, value, _ in rows:
        assert only_new.get(name) == value


@pytest.mark.docker
def test_d12_rotate_on_an_empty_table_returns_zero(pools):
    assert _be(pools, _key(), (_key(),)).rotate() == 0


@pytest.mark.docker
def test_d13_an_unopenable_row_stops_the_rotation_and_changes_nothing(pools, stack):
    k1, k0, k2 = _key(), _key(), _key()
    _be(pools, k1).set("company/a", "v-a", BY)
    _be(pools, k0).set("company/b", "v-b", BY)
    _be(pools, k1).set("company/c", "v-c", BY)
    before = _table(stack)
    with pytest.raises(_secrets().SecretDecryptError) as info:
        _be(pools, k2, (k1,)).rotate()
    text = _chain_text(info.value)
    assert "company/b" in text
    assert "v-a" not in text and "v-b" not in text and "v-c" not in text
    assert _table(stack) == before


@pytest.mark.docker
def test_d14_a_failure_midway_rolls_the_whole_rotation_back(pools, stack):
    k1, k2 = _key(), _key()
    old = _be(pools, k1)
    for name in ("company/a", "company/b", "company/c"):
        old.set(name, f"v-{name[-1]}", BY)
    before = _table(stack)
    stack.run(
        "CREATE OR REPLACE FUNCTION secrets.t213_boom() RETURNS trigger LANGUAGE plpgsql AS $$"
        " BEGIN IF NEW.name = 'company/c' THEN RAISE EXCEPTION 'injected fault'; END IF;"
        " RETURN NEW; END $$"
    )
    stack.run(
        "CREATE TRIGGER t213_boom BEFORE UPDATE ON secrets.secret FOR EACH ROW"
        " EXECUTE FUNCTION secrets.t213_boom()"
    )
    try:
        psycopg = importlib.import_module("psycopg")
        with pytest.raises((psycopg.Error, _secrets().SecretsError)):
            _be(pools, k2, (k1,)).rotate()
        assert _table(stack) == before  # a and b were re-wrapped, then rolled back
    finally:
        stack.run("DROP TRIGGER IF EXISTS t213_boom ON secrets.secret")
        stack.run("DROP FUNCTION IF EXISTS secrets.t213_boom()")
    assert _be(pools, k2, (k1,)).rotate() == 3


@pytest.mark.docker
def test_d15_two_rotations_at_once_rewrap_each_row_exactly_once(pools):
    k1, k2 = _key(), _key()
    names = [f"company/r{i:02d}" for i in range(12)]
    old = _be(pools, k1)
    for name in names:
        old.set(name, f"value-{name}", BY)
    both = _be(pools, k2, (k1,))
    results, errors = _race(both.rotate, both.rotate)
    assert errors == []
    assert sum(results) == len(names)
    only_new = _be(pools, k2)
    for name in names:
        assert only_new.get(name) == f"value-{name}"


@pytest.mark.docker
def test_d16_a_set_racing_a_rotation_leaves_a_row_that_opens_under_the_new_key(pools):
    k1, k2 = _key(), _key()
    _be(pools, k1).set(NAME, "seed", BY)
    new = _be(pools, k2, (k1,))
    results, errors = _race(
        lambda: [new.set(NAME, f"v{i}", BY) for i in range(30)],
        lambda: [new.rotate() for _ in range(10)],
    )
    assert errors == []
    assert _be(pools, k2).get(NAME) == "v29"
    assert new.rotate() == 0  # nothing left under the old key once both have finished


@pytest.mark.docker
def test_d17_two_sets_of_one_name_at_once_leave_one_row_holding_one_of_them(pools, stack):
    be = _be(pools, _key())
    results, errors = _race(
        lambda: be.set(NAME, "value-alpha", "ops:a"),
        lambda: be.set(NAME, "value-beta", "ops:b"),
    )
    assert errors == []
    assert stack.rows("SELECT count(*) FROM secrets.secret WHERE name = %s", (NAME,))[0][0] == 1
    assert be.get(NAME) in {"value-alpha", "value-beta"}
    assert be.describe(NAME).set_by in {"ops:a", "ops:b"}


@pytest.mark.docker
def test_d18_a_read_during_a_write_sees_the_old_or_a_new_value_never_an_error(pools):
    be = _be(pools, _key())
    be.set(NAME, "old-value", BY)

    def writer() -> None:
        for i in range(40):
            be.set(NAME, f"new-{i}", BY)

    def reader() -> set[str]:
        return {be.get(NAME) for _ in range(80)}

    results, errors = _race(writer, reader)
    assert errors == []
    assert results[1] <= {"old-value"} | {f"new-{i}" for i in range(40)}


@pytest.mark.docker
def test_d19_only_kroker_secrets_reads_the_table(pools, stack):
    _be(pools, _key()).set(NAME, VALUE, BY)
    assert stack.as_login("kroker_secrets_login", "SELECT count(*) FROM secrets.secret")[0][0] == 1
    psycopg = importlib.import_module("psycopg")
    for login in REFUSED:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            stack.as_login(login, "SELECT name FROM secrets.secret")


# --- docker: the CLI ---------------------------------------------------------------------------


@pytest.mark.docker
@pytest.mark.parametrize(
    "stdin,stored",
    [
        (b"v-plain\n", "v-plain"),
        (b"v-crlf\r\n", "v-crlf"),
        (b"v-none", "v-none"),
        (b"v-double\n\n", "v-double\n"),
        (b"v-cr-only\r", "v-cr-only\r"),
        (b"line-a\nline-b\n", "line-a\nline-b"),
        (b"  padded  \n", "  padded  "),
        (b"nul\x00byte\n", "nul\x00byte"),
        ("\u00e9".encode() * 32768 + b"\n", "\u00e9" * 32768),
    ],
    ids=["lf", "crlf", "no-newline", "double-lf", "cr-only", "inner-newline",
         "spaces-kept", "nul", "64k-bytes-plus-newline"],
)  # fmt: skip
def test_k01_stdin_loses_one_trailing_newline_and_nothing_else(pools, stack, stdin, stored):
    _require_command()
    raw = _key()
    done = _cli("secrets", "set", NAME, stdin=stdin, env=_store_env(stack, raw))
    assert done.returncode == 0, done.stderr
    assert NAME.encode() in done.stdout
    assert stored.encode() not in done.stdout
    assert _be(pools, raw).get(NAME) == stored


@pytest.mark.docker
@pytest.mark.parametrize(
    "stdin",
    [b"", b"\n", b"\r\n", b"\xff\xfe" + VALUE.encode(), (VALUE * 4000).encode()],
    ids=["empty", "newline-only", "crlf-only", "not-utf8", "over-64k"],
)
def test_k02_a_refused_stdin_stores_nothing_and_echoes_nothing(pools, stack, stdin):
    _require_command()
    done = _cli("secrets", "set", NAME, "--by", BY, stdin=stdin, env=_store_env(stack, _key()))
    assert done.returncode == 1
    _clean_failure(done)
    assert stack.rows("SELECT count(*) FROM secrets.secret")[0][0] == 0


@pytest.mark.docker
def test_k03_the_64k_boundary_is_checked_after_the_one_newline_is_stripped(pools, stack):
    _require_command()
    raw = _key()
    at_limit = _cli("secrets", "set", NAME, stdin=b"x" * 65536 + b"\n", env=_store_env(stack, raw))
    assert at_limit.returncode == 0, at_limit.stderr
    assert len(_be(pools, raw).get(NAME)) == 65536
    over = _cli("secrets", "set", OTHER, stdin=b"x" * 65537 + b"\n", env=_store_env(stack, raw))
    assert over.returncode == 1
    _clean_failure(over)
    assert stack.rows("SELECT count(*) FROM secrets.secret WHERE name = %s", (OTHER,))[0][0] == 0


@pytest.mark.docker
def test_k04_by_defaults_to_the_os_user_and_takes_what_it_is_given(pools, stack):
    _require_command()
    raw = _key()
    default = _cli("secrets", "set", NAME, stdin=b"v\n", env=_store_env(stack, raw))
    assert default.returncode == 0, default.stderr
    assert _be(pools, raw).describe(NAME).set_by == f"cli:{CLI_USER}"
    given = _cli(
        "secrets", "set", OTHER, "--by", "ops:alice", stdin=b"v\n", env=_store_env(stack, raw)
    )
    assert given.returncode == 0, given.stderr
    assert _be(pools, raw).describe(OTHER).set_by == "ops:alice"


@pytest.mark.docker
def test_k05_a_blank_by_stores_nothing(pools, stack):
    _require_command()
    raw = _key()
    for by in ("", "   "):
        done = _cli("secrets", "set", NAME, "--by", by, stdin=b"v\n", env=_store_env(stack, raw))
        assert done.returncode == 1
        _clean_failure(done)
    assert stack.rows("SELECT count(*) FROM secrets.secret")[0][0] == 0


@pytest.mark.docker
def test_k06_the_value_comes_from_stdin_only(pools, stack):
    _require_command()
    raw = _key()
    happy = _cli("secrets", "set", NAME, stdin=b"v-happy\n", env=_store_env(stack, raw))
    assert happy.returncode == 0, happy.stderr  # RED first: the command must work at all
    for argv in (
        ["secrets", "set", OTHER, VALUE],
        ["secrets", "set", OTHER, "--value", VALUE],
    ):
        done = _cli(*argv, env=_store_env(stack, raw))
        assert done.returncode == 2
        assert VALUE.encode() not in done.stdout + done.stderr
    assert _be(pools, raw).get(NAME) == "v-happy"
    assert stack.rows("SELECT count(*) FROM secrets.secret WHERE name = %s", (OTHER,))[0][0] == 0


@pytest.mark.docker
def test_k07_rotate_prints_the_count_then_zero(pools, stack):
    _require_command()
    k1, k2 = _key(), _key()
    old = _be(pools, k1)
    old.set("company/a", "v-a", BY)
    old.set(OTHER, "v-c", BY)
    first = _cli("secrets", "rotate", env=_store_env(stack, k2, (k1,)))
    assert first.returncode == 0, first.stderr
    assert re.findall(rb"\d+", first.stdout) == [b"2"]
    second = _cli("secrets", "rotate", env=_store_env(stack, k2, (k1,)))
    assert second.returncode == 0, second.stderr
    assert re.findall(rb"\d+", second.stdout) == [b"0"]
    assert _be(pools, k2).get("company/a") == "v-a"


@pytest.mark.docker
def test_k08_a_rotation_with_an_unopenable_row_fails_on_one_line_and_changes_nothing(pools, stack):
    _require_command()
    k1, k0, k2 = _key(), _key(), _key()
    _be(pools, k1).set("company/a", "v-a", BY)
    _be(pools, k0).set("company/b", "v-b", BY)
    before = _table(stack)
    done = _cli("secrets", "rotate", env=_store_env(stack, k2, (k1,)))
    assert done.returncode == 1
    _clean_failure(done)
    assert _table(stack) == before


@pytest.mark.docker
def test_k09_a_wrong_password_fails_on_one_line_without_echoing_it(pools, stack):
    _require_command()
    wrong = "CHAOS-WRONG-PASSWORD-7d2"
    env = {
        "KROKER_DATA_DSN_SECRETS": (
            f"postgresql://kroker_secrets_login:{wrong}@127.0.0.1:{stack.port}/{DATA_DB}"
            "?connect_timeout=5"
        ),
        "KROKER_SECRETS_KEY": _b64(_key()),
    }
    done = _cli("secrets", "set", NAME, "--by", BY, stdin=VALUE.encode() + b"\n", env=env)
    assert done.returncode == 1
    _clean_failure(done)
    assert wrong.encode() not in done.stdout + done.stderr


@pytest.mark.docker
def test_k10_on_a_terminal_the_value_is_prompted_for_without_echo(pools, stack):
    """A real pseudo-terminal: the CLI must prompt, and what is typed must not come back on the
    terminal. The CLI has no controlling terminal here, so it must turn echo off on its own
    stdin."""
    _require_command()
    raw = _key()
    env = _cli_env(_store_env(stack, raw))
    master, slave = pty.openpty()
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "sdlc.cli", "secrets", "set", NAME, "--by", BY],
            stdin=slave, stdout=slave, stderr=slave, cwd=REPO_ROOT, env=env, close_fds=True,
        )  # fmt: skip
    finally:
        os.close(slave)
    out = bytearray()

    def drain(seconds: float, done_when: Callable[[], bool]) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end and not done_when():
            ready, _, _ = select.select([master], [], [], 0.2)
            if not ready:
                continue
            try:
                chunk = os.read(master, 4096)
            except OSError:
                return
            if not chunk:
                return
            out.extend(chunk)

    try:
        drain(30, lambda: len(out) > 0)
        assert len(out) > 0, "no prompt was written to the terminal"
        os.write(master, VALUE.encode() + b"\n")
        drain(30, lambda: proc.poll() is not None)
        drain(1, lambda: False)
        rc = proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
        os.close(master)
    assert rc == 0, bytes(out)
    assert VALUE.encode() not in bytes(out)
    assert _be(pools, raw).get(NAME) == VALUE
