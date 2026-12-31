"""027 M2 (owner decision, 2026-12-31): the gateway-token signing key, made at install into the pki
volume.

deploy/pki/issue.sh makes KROKER_PKI_DIR/server/signing.key: a PEM EC P-256 private key that
apps/ingest/keys.py loads, mode 0600, owner uid 10003. It is safe to repeat: an existing key is
never rewritten, and an install from before this change gets one on its next run. It prints no key
material. docker-compose.prod.yml hands the path to kroker-server only, with an operator override,
and .env.prod.example documents the default and the rotation.

Rows, by prefix: n (issue.sh run on the host into a temporary directory; a `chown` shim stands in
for root, because the host user is not root, and the real owner is read back by the d rows),
c (the compose file and the example environment, parsed, no daemon), d (issue.sh in the postgres
image into a volume, read back as the server's uid and as the gateway's).

Judgement call, pinned here: a key file that is present but is not a key (empty, truncated, or
text) makes the run exit non-zero, naming the file, and its bytes are left alone. Refusing is the
only way that keeps "never rewritten" and "loadable" both true.
"""

from __future__ import annotations

import os
import shlex
import shutil
import stat
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from compose_kit import PG_IMAGE, _docker, _in_pki, _issue, needs_docker
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from kroker_server.apps.ingest import keys as ingest_keys

ROOT = Path(__file__).resolve().parents[2]
ISSUE_SH = ROOT / "deploy" / "pki" / "issue.sh"
COMPOSE = ROOT / "docker-compose.prod.yml"
EXAMPLE = ROOT / ".env.prod.example"
KEY = "server/signing.key"
SERVER_UID = 10003
GATEWAY_UID = 10002
OPENSSL = shutil.which("openssl") or "/usr/bin/openssl"
PATH_DEFAULT = "/pki/server/signing.key"


# --- host runs of issue.sh ----------------------------------------------------------------------


def _shim(tmp: Path, fail_for: str | None) -> Path:
    """A `chown` that records its arguments in tmp/chown.log and succeeds, or fails for one
    argument. The host user is not root, so a real chown to uid 10003 would be refused."""
    bin_dir = tmp / "bin"
    bin_dir.mkdir(exist_ok=True)
    lines = ["#!/bin/sh", f'printf "%s\\n" "$*" >> "{tmp / "chown.log"}"']
    if fail_for:
        lines.append(f'case "$*" in *{fail_for}*) exit 1 ;; esac')
    lines.append("exit 0")
    shim = bin_dir / "chown"
    shim.write_text("\n".join(lines) + "\n", encoding="utf-8")
    shim.chmod(0o755)
    return bin_dir


def _run_issue(
    pki: Path, tmp: Path, *, umask: str = "022", fail_for: str | None = None
) -> subprocess.CompletedProcess[str]:
    scratch = tmp / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    env = {
        "PATH": f"{_shim(tmp, fail_for)}:/usr/bin:/bin",
        "KROKER_PKI_DIR": str(pki),
        "TMPDIR": str(scratch),
        "OPENSSL_BIN": OPENSSL,
        "HOME": str(tmp),
        "LC_ALL": "C",
    }
    script = f"umask {umask} && exec sh {shlex.quote(str(ISSUE_SH))}"
    return subprocess.run(
        ["sh", "-c", script], env=env, capture_output=True, text=True, check=False
    )


def _fresh(tmp: Path, name: str = "pki") -> Path:
    pki = tmp / name
    pki.mkdir()
    return pki


def _key_must_exist(pki: Path, done: subprocess.CompletedProcess[str]) -> None:
    assert (pki / KEY).is_file(), (
        f"issue.sh made no {KEY}: rc={done.returncode} stdout={done.stdout!r} "
        f"stderr={done.stderr!r}"
    )


def _loaded(path: Path) -> ingest_keys.SigningKey:
    """The key as apps/ingest/keys.py loads it (the cache bypassed: each call reads the file)."""
    return ingest_keys._load.__wrapped__((str(path),))[0]


def _material(data: bytes) -> list[str]:
    """The base64 body lines of a PEM key: every line a key's bytes would show on."""
    lines = data.decode("utf-8", "replace").splitlines()
    return [line for line in lines if len(line) >= 32 and not line.startswith("-----")]


def _openssl_key(*args: str) -> bytes:
    done = subprocess.run(
        [OPENSSL, "ecparam", "-name", "prime256v1", "-genkey", "-noout", *args],
        capture_output=True,
        check=True,
    )
    return done.stdout


# --- n: issue.sh on the host --------------------------------------------------------------------


def test_n01_a_fresh_install_makes_an_ec_p256_key_the_server_loads(tmp_path: Path) -> None:
    pki = _fresh(tmp_path)
    done = _run_issue(pki, tmp_path)
    assert done.returncode == 0, done.stderr
    _key_must_exist(pki, done)
    private = serialization.load_pem_private_key((pki / KEY).read_bytes(), password=None)
    assert isinstance(private, ec.EllipticCurvePrivateKey)
    assert private.curve.name == "secp256r1"
    assert ingest_keys.signing_key(private).algorithm == "ES256"


def test_n02_the_key_is_0600_and_handed_to_uid_10003(tmp_path: Path) -> None:
    pki = _fresh(tmp_path)
    done = _run_issue(pki, tmp_path)
    assert done.returncode == 0, done.stderr
    _key_must_exist(pki, done)
    path = pki / KEY
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    handed = (tmp_path / "chown.log").read_text(encoding="utf-8").splitlines()
    assert f"{SERVER_UID} {path}" in handed, handed
    others = [line for line in handed if line.endswith(str(path))]
    assert others == [f"{SERVER_UID} {path}"], others


@pytest.mark.parametrize("umask", ["000", "022", "077"])
def test_n03_the_key_is_0600_and_loadable_whatever_the_umask(tmp_path: Path, umask: str) -> None:
    """The mode is set, not inherited from the umask: openssl's own file would be 0600 only
    under 077. The owner-write-clearing umasks (277, 777) are in the docker rows, as root,
    because a host run as a non-root user cannot make the scratch directory at all."""
    pki = _fresh(tmp_path)
    done = _run_issue(pki, tmp_path, umask=umask)
    assert done.returncode == 0, done.stderr
    _key_must_exist(pki, done)
    assert stat.S_IMODE(os.stat(pki / KEY).st_mode) == 0o600
    assert _loaded(pki / KEY).algorithm == "ES256"


def test_n04_a_repeat_run_never_rewrites_the_key_or_the_server_pair(tmp_path: Path) -> None:
    pki = _fresh(tmp_path)
    first = _run_issue(pki, tmp_path)
    assert first.returncode == 0, first.stderr
    _key_must_exist(pki, first)
    watched = [KEY, "ca.crt", "server/server.crt", "server/server.key"]
    before = {name: (pki / name).read_bytes() for name in watched}
    for _ in range(2):
        again = _run_issue(pki, tmp_path)
        assert again.returncode == 0, again.stderr
        after = {name: (pki / name).read_bytes() for name in watched}
        assert after == before, [name for name in watched if after[name] != before[name]]


def test_n05_two_loads_across_runs_give_the_same_kid(tmp_path: Path) -> None:
    pki = _fresh(tmp_path)
    first = _run_issue(pki, tmp_path)
    assert first.returncode == 0, first.stderr
    _key_must_exist(pki, first)
    kid = _loaded(pki / KEY).kid
    assert len(kid) == 32
    again = _run_issue(pki, tmp_path)
    assert again.returncode == 0, again.stderr
    assert _loaded(pki / KEY).kid == kid


def test_n06_an_install_from_before_gets_a_key_and_keeps_its_server_pair(tmp_path: Path) -> None:
    """The older install has the pki volume and its server pair, and no signing key."""
    pki = _fresh(tmp_path)
    first = _run_issue(pki, tmp_path)
    assert first.returncode == 0, first.stderr
    _key_must_exist(pki, first)
    (pki / KEY).unlink()
    pair = {name: (pki / name).read_bytes() for name in ("server/server.crt", "server/server.key")}
    second = _run_issue(pki, tmp_path)
    assert second.returncode == 0, second.stderr
    _key_must_exist(pki, second)
    assert _loaded(pki / KEY).algorithm == "ES256"
    assert {name: (pki / name).read_bytes() for name in pair} == pair
    assert "kept server" in second.stdout, second.stdout


@pytest.mark.parametrize("state", ["empty", "truncated", "text"])
def test_n07_a_key_file_that_is_not_a_key_is_refused_and_left_alone(
    tmp_path: Path, state: str
) -> None:
    pki = _fresh(tmp_path)
    (pki / "server").mkdir()
    real = _openssl_key()
    broken = {"empty": b"", "truncated": real[: len(real) // 2], "text": b"not a key\n"}[state]
    (pki / KEY).write_bytes(broken)
    done = _run_issue(pki, tmp_path)
    assert (pki / KEY).read_bytes() == broken, "an existing key file was rewritten"
    assert done.returncode != 0 and "signing.key" in done.stderr, (
        f"a broken key was not refused: rc={done.returncode} stderr={done.stderr!r}"
    )


def test_n08_a_chown_refusal_on_the_key_is_a_failure_not_a_success(tmp_path: Path) -> None:
    pki = _fresh(tmp_path)
    done = _run_issue(pki, tmp_path, fail_for="server/signing.key")
    assert done.returncode != 0, (
        f"the key's owner was refused and the run still passed: {done.stdout!r}"
    )
    if (pki / KEY).exists():
        assert stat.S_IMODE(os.stat(pki / KEY).st_mode) == 0o600


def test_n09_the_key_bytes_never_reach_stdout_or_stderr(tmp_path: Path) -> None:
    pki = _fresh(tmp_path)
    first = _run_issue(pki, tmp_path)
    assert first.returncode == 0, first.stderr
    _key_must_exist(pki, first)
    material = _material((pki / KEY).read_bytes())
    assert material, "the key has no body lines to look for"
    again = _run_issue(pki, tmp_path)
    assert again.returncode == 0, again.stderr
    for run in (first, again):
        text = run.stdout + run.stderr
        assert "PRIVATE KEY" not in text and "-----BEGIN" not in text, text
        leaked = [line for line in material if line in text]
        assert leaked == [], f"key material on the output: {len(leaked)} line(s)"


def test_n10_no_copy_of_the_key_stays_in_the_scratch_directory(tmp_path: Path) -> None:
    pki = _fresh(tmp_path)
    done = _run_issue(pki, tmp_path)
    assert done.returncode == 0, done.stderr
    _key_must_exist(pki, done)
    material = _material((pki / KEY).read_bytes())
    scratch = tmp_path / "scratch"
    left = [
        str(path)
        for path in scratch.rglob("*")
        if path.is_file()
        and any(line in path.read_bytes().decode("utf-8", "replace") for line in material)
    ]
    assert left == [], f"key material left in the scratch directory: {left}"


# --- c: the compose file and the example environment (parsed, no daemon) -----------------------


def _services() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


def _env_of(service: dict) -> dict[str, str]:
    env = service.get("environment", {})
    if isinstance(env, dict):
        return {key: str(value) for key, value in env.items()}
    return dict(item.split("=", 1) for item in env)


def test_c01_the_server_reads_the_key_from_the_pki_volume_by_default() -> None:
    server = _services()["kroker-server"]
    value = _env_of(server).get("KROKER_SIGNING_KEY_FILES")
    assert value == f"${{KROKER_SIGNING_KEY_FILES:-{PATH_DEFAULT}}}", value


def test_c02_no_other_service_is_given_the_signing_key_path() -> None:
    services = _services()
    assert "kroker-server" in services  # the control: the walk below is not vacuous
    for name, service in services.items():
        if name == "kroker-server":
            continue
        assert "KROKER_SIGNING_KEY_FILES" not in _env_of(service), name
        assert "signing" not in yaml.safe_dump(service), name


def test_c03_the_server_mounts_the_pki_volume_read_only() -> None:
    volumes = _services()["kroker-server"].get("volumes", [])
    assert "pki:/pki:ro" in volumes, volumes


def test_c04_the_example_documents_the_default_and_the_rotation() -> None:
    lines = EXAMPLE.read_text(encoding="utf-8").splitlines()
    marker = f"# KROKER_SIGNING_KEY_FILES={PATH_DEFAULT}"
    assert marker in lines, "the example lost its commented line with the default"
    at = lines.index(marker)
    top = at
    while top > 0 and lines[top - 1].startswith("#"):
        top -= 1
    block = " ".join(lines[top : at + 1])
    assert PATH_DEFAULT in block, block
    assert "first" in block.lower() and "comma" in block.lower(), block
    assert "rotat" in block.lower(), block
    assert "each process makes its own" not in block, block


def test_c05_the_example_leaves_the_override_commented() -> None:
    lines = EXAMPLE.read_text(encoding="utf-8").splitlines()
    assert not [line for line in lines if line.startswith("KROKER_SIGNING_KEY_FILES=")]


# --- d: issue.sh in the postgres image, into a volume (docker) ----------------------------------


@contextmanager
def _volume(name: str) -> Iterator[str]:
    vol = f"kroker-test-m2-{os.getpid()}-{name}"
    _docker("volume", "rm", "-f", vol)
    created = _docker("volume", "create", vol)
    assert created.returncode == 0, created.stderr
    try:
        yield vol
    finally:
        _docker("volume", "rm", "-f", vol)


def _in_volume(vol: str, script: str) -> subprocess.CompletedProcess[str]:
    """A shell script as root, the volume at /pki read-write: the one-shot's own view."""
    return _in_pki(vol, script)


def _issued(vol: str) -> None:
    """Precondition: issue.sh ran, and a key is in the volume. Names the cause when it is not."""
    issued = _issue(vol)
    assert issued.returncode == 0, issued.stderr
    present = _in_volume(vol, f"test -f /pki/{KEY}")
    assert present.returncode == 0, f"issue.sh made no /pki/{KEY} in the volume"


def _reader(vol: str, uid: int) -> subprocess.CompletedProcess[str]:
    return _docker(
        "run",
        "--rm",
        "--user",
        f"{uid}:{uid}",
        "-v",
        f"{vol}:/pki:ro",
        "--entrypoint",
        "sh",
        PG_IMAGE,
        "-c",
        f"openssl ec -in /pki/{KEY} -noout",
    )


@needs_docker
@pytest.mark.docker
def test_d01_in_the_volume_the_key_is_0600_owned_by_10003() -> None:
    with _volume("own") as vol:
        _issued(vol)
        listed = _in_volume(vol, f"stat -c '%a %u' /pki/{KEY}")
        assert listed.stdout.split() == ["600", str(SERVER_UID)], listed.stdout


@needs_docker
@pytest.mark.docker
def test_d02_uid_10003_reads_the_key_and_uid_10002_cannot() -> None:
    with _volume("read") as vol:
        _issued(vol)
        server = _reader(vol, SERVER_UID)
        assert server.returncode == 0, server.stderr
        gateway = _reader(vol, GATEWAY_UID)
        assert gateway.returncode != 0, "the gateway's uid could read the server's key"


@needs_docker
@pytest.mark.docker
def test_d03_the_key_is_p256_as_the_image_openssl_reads_it() -> None:
    with _volume("curve") as vol:
        _issued(vol)
        text = _docker(
            "run",
            "--rm",
            "--user",
            f"{SERVER_UID}:{SERVER_UID}",
            "-v",
            f"{vol}:/pki:ro",
            "--entrypoint",
            "sh",
            PG_IMAGE,
            "-c",
            f"openssl ec -in /pki/{KEY} -noout -text",
        )
        assert text.returncode == 0, "the image's openssl refused the key"
        assert "NIST CURVE: P-256" in text.stdout, "the key is not P-256"


@needs_docker
@pytest.mark.docker
def test_d04_a_repeat_in_the_volume_keeps_the_key_and_the_server_pair() -> None:
    watched = f"sha256sum /pki/{KEY} /pki/server/server.crt /pki/ca.crt"
    with _volume("repeat") as vol:
        _issued(vol)
        before = _in_volume(vol, watched).stdout
        again = _issue(vol)
        assert again.returncode == 0, again.stderr
        assert _in_volume(vol, watched).stdout == before


@needs_docker
@pytest.mark.docker
def test_d05_an_install_from_before_gets_the_key_in_the_volume() -> None:
    with _volume("older") as vol:
        _issued(vol)
        pair = _in_volume(vol, "sha256sum /pki/server/server.crt").stdout
        removed = _in_volume(vol, f"rm -f /pki/{KEY}")
        assert removed.returncode == 0, removed.stderr
        again = _issue(vol)
        assert again.returncode == 0, again.stderr
        listed = _in_volume(vol, f"stat -c '%a %u' /pki/{KEY}")
        assert listed.stdout.split() == ["600", str(SERVER_UID)], listed.stdout
        assert _in_volume(vol, "sha256sum /pki/server/server.crt").stdout == pair


@needs_docker
@pytest.mark.docker
@pytest.mark.parametrize("umask", ["277", "777"])
def test_d06_the_one_shot_as_root_under_a_umask_that_clears_owner_write(umask: str) -> None:
    """The pki one-shot runs as root, which writes into a directory the umask left unwritable;
    the key still comes out 0600 owned by 10003 (the host rows cannot run this as non-root)."""
    with _volume(f"umask{umask}") as vol:
        done = _docker(
            "run",
            "--rm",
            "-v",
            f"{ISSUE_SH}:/deploy/pki/issue.sh:ro",
            "-v",
            f"{vol}:/pki",
            "-e",
            "KROKER_PKI_DIR=/pki",
            "--entrypoint",
            "sh",
            PG_IMAGE,
            "-c",
            f"umask {umask} && exec sh /deploy/pki/issue.sh",
        )
        assert done.returncode == 0, done.stderr
        present = _in_volume(vol, f"test -f /pki/{KEY}")
        assert present.returncode == 0, f"issue.sh made no /pki/{KEY} under umask {umask}"
        listed = _in_volume(vol, f"stat -c '%a %u' /pki/{KEY}")
        assert listed.stdout.split() == ["600", str(SERVER_UID)], listed.stdout
        assert _in_volume(vol, f"openssl ec -in /pki/{KEY} -noout").returncode == 0
