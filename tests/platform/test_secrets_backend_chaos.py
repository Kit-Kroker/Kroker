"""T213 round B: chaos and edge tests for `sdlc.secrets` (FR-PLT-040). Written from
`.workspace/tmp/be4/t213/contract.md`.

Attacks: leaks (errors, reprs, logs, stored bytes, CLI output), tampering (every byte flipped,
every truncation, garbage, unknown versions, swapped rows, wrong keys), rotation atomicity (a
failure midway, an unopenable row, two rotations at once, a rotation racing a set), names,
stdin handling, and network or database failure.

This file is the fast tier, no docker. The docker tier (one throwaway Postgres) is
`test_secrets_backend_chaos_docker.py`, which imports the helpers and canaries defined here.

Round A (`test_secrets_backend.py`) is not on disk, so nothing is imported from it: the helpers
here are their own. Every `sdlc.secrets` import is lazy, inside a helper or a test, so each test
is RED on its own.
"""

import base64
import importlib
import os
import secrets
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PG_IMAGE = "postgres:16.16"
DATA_DB = "t213_data"
DB_VARS = (
    "KROKER_CONTROL_DB", "KROKER_DATA_DB", "TEMPORAL_DB", "TEMPORAL_VISIBILITY_DB", "HINDSIGHT_DB",
)  # fmt: skip
DATA_MOUNT = (
    '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
)
VOLUME_OF: dict[str, str] = {}
# login -> the role it inherits; the first is kroker_secrets, the others must be refused.
LOGINS = {
    "kroker_secrets_login": "kroker_secrets",
    "kroker_agent_login": "kroker_agent",
    "kroker_gateway_login": "kroker_gateway",
    "kroker_system_login": "kroker_system",
    "kroker_harness_login": "kroker_harness",
}
REFUSED = (
    "kroker_agent_login",
    "kroker_gateway_login",
    "kroker_system_login",
    "kroker_harness_login",
)

# Canaries: greppable in every output a test can see. Each is a fixed string, so a leak is found
# by a plain `in`.
VALUE = "CHAOS-VALUE-CANARY-7f3a9c"
KEY_CANARY = "CHAOS-KEY-CANARY-5d1e"
DSN_PW = "CHAOS-DSN-PASSWORD-91b2"
UNREACHABLE_DSN = (
    f"postgresql://kroker_secrets_login:{DSN_PW}@127.0.0.1:1/{DATA_DB}?connect_timeout=1"
)
NAME = "company/chaos"
OTHER = "project/alpha/beta"
BY = "chaos-tester"
CLI_USER = "chaosop"

VALID_NAMES = [
    "company/a", "company/0", "company/a-b_c", "project/p1/x", "project/a-b/c_d", "project/0/0",
]  # fmt: skip
INVALID_NAMES = [
    "", " ", "company", "company/", "/company/x", "company//x", "company/-x", "company/_x",
    "company/x/y", "company/x/", "company/X", "Company/x", "project/x", "project/a",
    "project/a/b/c", "project//x", "project/A/b", "company/x ", " company/x", "company/x\n",
    "company/x\x00", "company/x\t", "company/\u0661", "company/\u00f1", "company/x.y",
    "company/x;drop", "company/../x", "../company/x", "company\uff0fx", "secret/x",
]  # fmt: skip


# --- shared helpers --------------------------------------------------------------------------


def _secrets() -> Any:
    """sdlc.secrets.backend, imported here so that each test is counted RED on its own."""
    return importlib.import_module("sdlc.secrets.backend")


def _key() -> bytes:
    return secrets.token_bytes(32)


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _ring(current: bytes, previous: tuple[bytes, ...] = ()) -> Any:
    env = {"KROKER_SECRETS_KEY": _b64(current)}
    if previous:
        env["KROKER_SECRETS_KEY_PREVIOUS"] = ",".join(_b64(k) for k in previous)
    return _secrets().Keyring.from_env(env)


def _chain_text(exc: BaseException) -> str:
    """Every message along an exception's chain, as text. Traceback source lines are left out
    on purpose: this file's own literals would match. A `from None` chain ends here, as it
    should."""
    parts: list[str] = []
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        parts += [type(cur).__name__, str(cur), repr(cur)]
        cur = cur.__cause__ or (None if cur.__suppress_context__ else cur.__context__)
    return "\n".join(parts)


class _NoDatabase:
    """A pool that fails the test if a backend touches the database before checking its input."""

    def connection(self, role: str, timeout: float | None = None) -> Any:
        raise AssertionError("the database was touched before the input was checked")


class _Down:
    """A pool whose every connection fails with the given error."""

    def __init__(self, exc: BaseException) -> None:
        self.exc = exc

    def connection(self, role: str, timeout: float | None = None) -> Any:
        raise self.exc


def _cli_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    base = {
        "PATH": os.environ.get("PATH", ""),
        "LOGNAME": CLI_USER,
        "USER": CLI_USER,
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return {**base, **(extra or {})}


def _cli(
    *argv: str,
    stdin: bytes = b"",
    env: dict[str, str] | None = None,
    timeout: float = 120,
) -> subprocess.CompletedProcess:
    """`sdlc` with a minimal environment: no model key, no Temporal, nothing from the dev shell."""
    return subprocess.run(
        [sys.executable, "-m", "sdlc.cli", *argv],
        input=stdin, capture_output=True, cwd=REPO_ROOT, env=_cli_env(env),
        timeout=timeout, check=False,
    )  # fmt: skip


def _require_command() -> None:
    """RED first: the `secrets` command is what T213 adds. Without it, each CLI test below would
    fail for an argparse reason, not for the behaviour it names."""
    done = _cli("secrets", "--help")
    assert done.returncode == 0, f"`sdlc secrets` is not a command yet: exit {done.returncode}"
    assert b"rotate" in done.stdout and b"set" in done.stdout


def _clean_failure(done: subprocess.CompletedProcess) -> None:
    """A failed command: exit 1 (checked by the caller), one line on stderr, no traceback, and no
    value, key or DSN password in any output."""
    lines = [ln for ln in done.stderr.decode(errors="replace").splitlines() if ln.strip()]
    assert len(lines) == 1, done.stderr
    assert b"Traceback" not in done.stderr
    for secret in (VALUE, KEY_CANARY, DSN_PW):
        assert secret.encode() not in done.stdout + done.stderr


def _race(*fns: Callable[[], Any]) -> tuple[list[Any], list[BaseException]]:
    """Runs every callable at once, from a barrier, and returns (results, errors)."""
    results: list[Any] = [None] * len(fns)
    errors: list[BaseException] = []
    gate = threading.Barrier(len(fns))

    def run(slot: int, fn: Callable[[], Any]) -> None:
        try:
            gate.wait(30)
            results[slot] = fn()
        except BaseException as exc:  # every failure in a race is a finding here
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(i, fn), daemon=True) for i, fn in enumerate(fns)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(90)
    assert not any(t.is_alive() for t in threads), "a racing call hung"
    return results, errors


# --- fast tier: names --------------------------------------------------------------------------


@pytest.mark.parametrize("name", VALID_NAMES)
def test_c01_a_valid_name_is_returned_unchanged(name):
    assert _secrets().check_name(name) == name


@pytest.mark.parametrize("name", INVALID_NAMES)
def test_c02_an_invalid_name_is_refused_as_a_whole(name):
    b = _secrets()
    with pytest.raises(b.SecretNameError):
        b.check_name(name)


@pytest.mark.parametrize("name", [None, 0, b"company/x", ["company/x"]])
def test_c03_a_name_that_is_not_text_is_a_name_error_not_a_type_error(name):
    b = _secrets()
    with pytest.raises(b.SecretNameError):
        b.check_name(name)


@pytest.mark.parametrize("name", INVALID_NAMES)
def test_c21_a_bad_name_is_refused_before_the_database_is_touched(name):
    b = _secrets()
    backend = b.PostgresSecretsBackend(_NoDatabase(), _ring(_key()))
    with pytest.raises(b.SecretNameError):
        backend.set(name, VALUE, BY)
    with pytest.raises(b.SecretNameError):
        backend.get(name)
    with pytest.raises(b.SecretNameError):
        backend.describe(name)


# --- fast tier: values and set_by --------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["", None, VALUE + "\ud800", "x" * 65537, "\u00e9" * 32769],
    ids=["empty", "none", "lone-surrogate", "65537-bytes", "65538-bytes-multibyte"],
)
def test_c22_a_bad_value_is_refused_before_the_database_is_touched(value):
    b = _secrets()
    backend = b.PostgresSecretsBackend(_NoDatabase(), _ring(_key()))
    with pytest.raises(b.SecretValueError) as info:
        backend.set(NAME, value, BY)
    assert VALUE not in _chain_text(info.value)


@pytest.mark.parametrize("by", ["", "   ", "\t\n", None])
def test_c23_a_blank_set_by_is_refused_before_the_database_is_touched(by):
    b = _secrets()
    backend = b.PostgresSecretsBackend(_NoDatabase(), _ring(_key()))
    with pytest.raises(b.SecretValueError):
        backend.set(NAME, VALUE, by)


@pytest.mark.parametrize("kind", ["operational", "pool-timeout"])
@pytest.mark.parametrize("call", ["get", "describe", "set", "rotate"])
def test_c24_a_database_failure_is_raised_and_never_read_as_an_answer(call, kind):
    """A failed read must not come back as SecretNotFound, None or 0, and a failed write must not
    come back as a success."""
    b = _secrets()
    psycopg = importlib.import_module("psycopg")
    psycopg_pool = importlib.import_module("psycopg_pool")
    if kind == "operational":
        exc: BaseException = psycopg.OperationalError("could not connect to server")
    else:
        exc = psycopg_pool.PoolTimeout("couldn't get a connection after 30.00 sec")
    backend = b.PostgresSecretsBackend(_Down(exc), _ring(_key()))
    actions = {
        "get": lambda: backend.get(NAME),
        "describe": lambda: backend.describe(NAME),
        "set": lambda: backend.set(NAME, VALUE, BY),
        "rotate": lambda: backend.rotate(),
    }
    with pytest.raises(Exception) as info:
        actions[call]()
    assert not isinstance(info.value, b.SecretNotFound)


# --- fast tier: install key --------------------------------------------------------------------


def _bad_key_cases() -> list[tuple[str, str | None]]:
    canary = KEY_CANARY.encode()
    return [
        ("missing", None),
        ("empty", ""),
        ("blank", "   \n"),
        ("not-base64", KEY_CANARY + "!!"),
        ("thirty-one-bytes", _b64(canary.ljust(31, b"."))),
        ("thirty-three-bytes", _b64(canary.ljust(33, b"."))),
        ("zero-bytes", _b64(b"")),
        ("url-safe-alphabet", base64.urlsafe_b64encode(b"\xff" * 32).decode()),
        ("unpadded", _b64(_key()).rstrip("=")),
    ]


_BAD_KEYS = _bad_key_cases()


@pytest.mark.parametrize("case,value", _BAD_KEYS, ids=[c for c, _ in _BAD_KEYS])
def test_c06_a_bad_install_key_is_named_by_its_variable_and_never_quoted(case, value):
    b = _secrets()
    env = {} if value is None else {"KROKER_SECRETS_KEY": value}
    with pytest.raises(b.SecretsKeyError) as info:
        b.Keyring.from_env(env)
    text = _chain_text(info.value)
    assert "KROKER_SECRETS_KEY" in text
    assert KEY_CANARY not in text
    if value and value.strip():
        assert value.strip() not in text


def test_c07_a_bad_previous_key_is_named_and_no_key_is_quoted():
    b = _secrets()
    good, older = _b64(_key()), _b64(_key())
    env = {
        "KROKER_SECRETS_KEY": good,
        "KROKER_SECRETS_KEY_PREVIOUS": f"{older},{KEY_CANARY}",
    }
    with pytest.raises(b.SecretsKeyError) as info:
        b.Keyring.from_env(env)
    text = _chain_text(info.value)
    assert "KROKER_SECRETS_KEY_PREVIOUS" in text
    assert KEY_CANARY not in text
    assert good not in text and older not in text


def test_c08_the_keyring_shows_no_key_material_in_repr_or_str():
    raw, older = _key(), _key()
    ring = _ring(raw, (older,))
    shown = repr(ring) + str(ring) + f"{ring}"
    for key in (raw, older):
        assert _b64(key) not in shown
        assert key.hex() not in shown


def test_c19_whitespace_around_the_install_key_is_ignored():
    b = _secrets()
    raw = _key()
    ring = b.Keyring.from_env({"KROKER_SECRETS_KEY": f"  {_b64(raw)}\n\t"})
    blob = b.seal(ring, NAME, VALUE)
    assert b.open_envelope(_ring(raw), NAME, blob) == VALUE


def test_c20_from_env_without_a_mapping_reads_the_process_environment(monkeypatch):
    b = _secrets()
    raw = _key()
    monkeypatch.setenv("KROKER_SECRETS_KEY", _b64(raw))
    monkeypatch.delenv("KROKER_SECRETS_KEY_PREVIOUS", raising=False)
    blob = b.seal(b.Keyring.from_env(), NAME, VALUE)
    assert b.open_envelope(_ring(raw), NAME, blob) == VALUE


# --- fast tier: envelope leaks -----------------------------------------------------------------


def test_c09_a_sealed_blob_holds_neither_the_value_nor_any_key_in_clear():
    b = _secrets()
    raw = _key()
    blob = b.seal(_ring(raw), NAME, VALUE)
    assert isinstance(blob, bytes)
    for needle in (VALUE.encode(), raw, _b64(raw).encode(), raw.hex().encode()):
        assert needle not in blob


@pytest.mark.parametrize(
    "value",
    ["a\x00b", " \t \r\n ", "\u65e5\u672c\u8a9e \U0001f600", "x" * 65536, "\u00e9" * 32768],
    ids=["nul", "whitespace", "unicode-emoji", "x-65536", "e-acute-65536-bytes"],
)
def test_c18_edge_values_round_trip_through_the_envelope(value):
    b = _secrets()
    ring = _ring(_key())
    assert b.open_envelope(ring, NAME, b.seal(ring, NAME, value)) == value


# --- fast tier: envelope tampering -------------------------------------------------------------


def test_c10_every_single_byte_flip_is_refused_as_a_decrypt_error():
    b = _secrets()
    ring = _ring(_key())
    blob = b.seal(ring, NAME, VALUE)
    assert b.open_envelope(ring, NAME, blob) == VALUE  # precondition: the blob is good
    for i in range(len(blob)):
        for mask in (0x01, 0x10, 0x80, 0xFF):
            bad = bytearray(blob)
            bad[i] ^= mask
            with pytest.raises(b.SecretDecryptError):
                b.open_envelope(ring, NAME, bytes(bad))


def test_c11_every_truncation_and_any_trailing_bytes_are_refused():
    b = _secrets()
    ring = _ring(_key())
    blob = b.seal(ring, NAME, VALUE)
    assert b.open_envelope(ring, NAME, blob) == VALUE
    for n in range(len(blob)):
        with pytest.raises(b.SecretDecryptError):
            b.open_envelope(ring, NAME, blob[:n])
    for extra in (b"\x00", blob, b"\xff" * 16):
        with pytest.raises(b.SecretDecryptError):
            b.open_envelope(ring, NAME, blob + extra)


def test_c12_garbage_of_any_shape_is_a_decrypt_error_and_nothing_else():
    b = _secrets()
    ring = _ring(_key())
    assert b.open_envelope(ring, NAME, b.seal(ring, NAME, VALUE)) == VALUE  # precondition
    junk: list[Any] = [None, "", "text", b"", b"\x00", b"\xff" * 50]
    junk += [secrets.token_bytes(n) for n in (1, 17, 64, 300)]
    for blob in junk:
        with pytest.raises(b.SecretDecryptError):
            b.open_envelope(ring, NAME, blob)


def test_c13_every_other_first_byte_is_an_unknown_version_and_is_refused():
    b = _secrets()
    ring = _ring(_key())
    blob = b.seal(ring, NAME, VALUE)
    assert b.open_envelope(ring, NAME, blob) == VALUE  # precondition
    for version in range(256):
        if version == blob[0]:
            continue
        with pytest.raises(b.SecretDecryptError):
            b.open_envelope(ring, NAME, bytes([version]) + blob[1:])


def test_c14_a_blob_opened_under_another_name_is_refused():
    b = _secrets()
    ring = _ring(_key())
    blob = b.seal(ring, NAME, VALUE)
    assert b.open_envelope(ring, NAME, blob) == VALUE  # precondition
    with pytest.raises(b.SecretDecryptError):
        b.open_envelope(ring, OTHER, blob)


def test_c15_a_blob_opens_only_under_the_key_that_sealed_it():
    b = _secrets()
    k1, k2 = _key(), _key()
    blob = b.seal(_ring(k1), NAME, VALUE)
    assert b.open_envelope(_ring(k1), NAME, blob) == VALUE  # precondition
    with pytest.raises(b.SecretDecryptError):
        b.open_envelope(_ring(k2), NAME, blob)
    assert b.open_envelope(_ring(k2, (k1,)), NAME, blob) == VALUE
    many = tuple(_key() for _ in range(40)) + (k1,)
    assert b.open_envelope(_ring(k2, many), NAME, blob) == VALUE


def test_c16_seal_uses_the_current_key_only_and_previous_keys_are_read_only():
    b = _secrets()
    k1, k2 = _key(), _key()
    blob = b.seal(_ring(k2, (k1,)), NAME, VALUE)
    assert b.open_envelope(_ring(k2), NAME, blob) == VALUE  # sealed under the current key alone
    with pytest.raises(b.SecretDecryptError):
        b.open_envelope(_ring(k1), NAME, blob)


def test_c17_each_seal_is_fresh_even_for_the_same_value():
    b = _secrets()
    ring = _ring(_key())
    blobs = [b.seal(ring, NAME, VALUE) for _ in range(64)]
    assert len(set(blobs)) == 64
    assert all(b.open_envelope(ring, NAME, blob) == VALUE for blob in blobs)


# --- fast tier: CLI, stdin and arguments -------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ["secrets", "set", NAME, VALUE],
        ["secrets", "set", NAME, "--value", VALUE],
    ],
    ids=["positional", "flag"],
)
def test_c25_the_value_is_never_an_argument_and_never_echoed_back(argv):
    _require_command()
    done = _cli(*argv, env={"KROKER_SECRETS_KEY": _b64(_key())})
    assert done.returncode == 2
    assert VALUE.encode() not in done.stdout + done.stderr


@pytest.mark.parametrize(
    "stdin",
    [b"", b"\n", b"\r\n", b"\xff\xfe" + VALUE.encode(), (VALUE * 4000).encode()],
    ids=["empty", "newline-only", "crlf-only", "not-utf8", "over-64k"],
)
def test_c30_a_refused_stdin_fails_on_one_line_and_echoes_nothing(stdin):
    _require_command()
    env = {"KROKER_DATA_DSN_SECRETS": UNREACHABLE_DSN, "KROKER_SECRETS_KEY": _b64(_key())}
    done = _cli("secrets", "set", NAME, "--by", BY, stdin=stdin, env=env)
    assert done.returncode == 1
    _clean_failure(done)


@pytest.mark.parametrize("by", ["", "   "], ids=["empty", "spaces"])
def test_c31_a_blank_by_fails_on_one_line(by):
    _require_command()
    env = {"KROKER_DATA_DSN_SECRETS": UNREACHABLE_DSN, "KROKER_SECRETS_KEY": _b64(_key())}
    done = _cli("secrets", "set", NAME, "--by", by, stdin=VALUE.encode() + b"\n", env=env)
    assert done.returncode == 1
    _clean_failure(done)


def test_c26_an_invalid_name_fails_on_one_line_before_any_connection():
    _require_command()
    env = {"KROKER_DATA_DSN_SECRETS": UNREACHABLE_DSN, "KROKER_SECRETS_KEY": _b64(_key())}
    done = _cli(
        "secrets", "set", "project/a/b/c", "--by", BY, stdin=VALUE.encode() + b"\n", env=env
    )
    assert done.returncode == 1
    _clean_failure(done)


def test_c27_a_missing_dsn_fails_on_one_line_naming_the_variable():
    _require_command()
    done = _cli("secrets", "rotate", env={"KROKER_SECRETS_KEY": _b64(_key())})
    assert done.returncode == 1
    _clean_failure(done)
    assert b"KROKER_DATA_DSN_SECRETS" in done.stderr


def test_c28_a_missing_install_key_fails_on_one_line_naming_the_variable():
    _require_command()
    done = _cli(
        "secrets", "set", NAME, "--by", BY, stdin=VALUE.encode() + b"\n",
        env={"KROKER_DATA_DSN_SECRETS": UNREACHABLE_DSN},
    )  # fmt: skip
    assert done.returncode == 1
    _clean_failure(done)
    assert b"KROKER_SECRETS_KEY" in done.stderr


def test_c29_a_bad_install_key_is_named_and_never_printed():
    _require_command()
    env = {
        "KROKER_DATA_DSN_SECRETS": UNREACHABLE_DSN,
        "KROKER_SECRETS_KEY": KEY_CANARY + "!!",
    }
    done = _cli("secrets", "rotate", env=env)
    assert done.returncode == 1
    _clean_failure(done)
    assert b"KROKER_SECRETS_KEY" in done.stderr


def test_c32_the_command_needs_no_model_key_and_no_temporal():
    _require_command()
    env = {"KROKER_DATA_DSN_SECRETS": UNREACHABLE_DSN, "KROKER_SECRETS_KEY": _b64(_key())}
    done = _cli("secrets", "set", "project/a/b/c", "--by", BY, stdin=b"v\n", env=env)
    assert done.returncode == 1
    assert b"ANTHROPIC" not in done.stderr
    assert b"emporal" not in done.stderr


def test_c33_an_unreachable_database_fails_on_one_line_within_a_bound():
    """The contract sets no bound. The ceiling here is 60 s: the connection pool's own wait is
    30 s, so a command that waits for it still passes."""
    _require_command()
    env = {"KROKER_DATA_DSN_SECRETS": UNREACHABLE_DSN, "KROKER_SECRETS_KEY": _b64(_key())}
    started = time.monotonic()
    done = _cli("secrets", "rotate", env=env, timeout=120)
    elapsed = time.monotonic() - started
    assert done.returncode == 1
    _clean_failure(done)
    assert elapsed < 60, f"took {elapsed:.1f}s to report an unreachable database"
