"""027 M2 (owner decision, 2026-12-31): the gateway-token signing key of deploy/pki/issue.sh.

Each server process used to make its own key, so tokens ended with a restart. Now issue.sh makes
KROKER_PKI_DIR/server/signing.key beside the server's pair: a PEM EC P-256 private key, owned by
the server's uid (10003) and mode 0600, loadable by the server's own loader (apps/ingest/keys.py).
A repeat keeps it, and an install from before this change gets one on its next run.

These rows run issue.sh on the host, without docker: openssl from PATH, a scratch directory for
KROKER_PKI_DIR and TMPDIR, and a chown on PATH that records the owner it is asked to give (so the
rows need no root). The docker row that reads the key as another service's uid is in
test_compose_pki.py.
"""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from kroker_server.apps.ingest.keys import signing_key

ROOT = Path(__file__).resolve().parents[2]
ISSUE = ROOT / "deploy" / "pki" / "issue.sh"
SERVER_UID = 10003
SIGNING = Path("server") / "signing.key"
# the chown that records its arguments instead of changing an owner (no root needed)
CHOWN_SHIM = '#!/bin/sh\nprintf "%s %s\\n" "$1" "$2" >>"$CHOWN_LOG"\n'


def _run(pki: Path, scratch: Path) -> subprocess.CompletedProcess[str]:
    """issue.sh over the directory pki, with the chown shim first on PATH."""
    shim = scratch / "bin"
    shim.mkdir(parents=True, exist_ok=True)
    chown = shim / "chown"
    chown.write_text(CHOWN_SHIM, encoding="utf-8")
    chown.chmod(0o755)
    environment = {
        "PATH": f"{shim}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}",
        "KROKER_PKI_DIR": str(pki),
        "TMPDIR": str(scratch),
        "CHOWN_LOG": str(scratch / "chown.log"),
        "LC_ALL": "C",
    }
    return subprocess.run(
        ["sh", str(ISSUE)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def _signing(pki: Path) -> Path:
    """The signing key's path; a run that wrote none fails by its name."""
    path = pki / SIGNING
    assert path.is_file(), f"issue.sh wrote no {SIGNING}"
    return path


def _sums(pki: Path) -> dict[str, str]:
    """Each file under pki with its digest: a byte that changed shows as a different digest."""
    return {
        str(path.relative_to(pki)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(pki.rglob("*"))
        if path.is_file()
    }


def _chowned(scratch: Path) -> list[tuple[str, str]]:
    log = scratch / "chown.log"
    if not log.exists():
        return []
    return [tuple(line.split(" ", 1)) for line in log.read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def install(tmp_path_factory):
    """One fresh install: its pki directory, its scratch directory and the first run's output."""
    scratch = tmp_path_factory.mktemp("m2-install")
    pki = scratch / "pki"
    pki.mkdir()
    first = _run(pki, scratch)
    assert first.returncode == 0, first.stdout + first.stderr
    return {"pki": pki, "scratch": scratch, "first": first}


def test_s01_issue_writes_a_pem_ec_p256_key_the_server_loads_as_es256(install):
    key = _signing(install["pki"])
    text = key.read_text(encoding="ascii")
    assert text.startswith("-----BEGIN EC PRIVATE KEY-----") or text.startswith(
        "-----BEGIN PRIVATE KEY-----"
    ), text.splitlines()[0]
    private = serialization.load_pem_private_key(key.read_bytes(), password=None)
    assert isinstance(private, ec.EllipticCurvePrivateKey), type(private)
    assert private.curve.name == "secp256r1", private.curve.name
    assert signing_key(private).algorithm == "ES256"  # the server's own loader accepts it


def test_s02_the_signing_key_is_mode_0600(install):
    mode = stat.S_IMODE(_signing(install["pki"]).stat().st_mode)
    assert mode == 0o600, oct(mode)


def test_s03_the_signing_key_is_given_to_the_server_uid(install):
    owned = _chowned(install["scratch"])
    assert (str(SERVER_UID), str(install["pki"] / SIGNING)) in owned, owned


def test_s04_a_repeat_keeps_the_signing_key_byte_for_byte(install):
    key = _signing(install["pki"])
    before = key.read_bytes()
    again = _run(install["pki"], install["scratch"])
    assert again.returncode == 0, again.stdout + again.stderr
    assert key.read_bytes() == before, "a repeat rewrote the signing key"


def test_s05_an_install_from_before_this_change_gets_the_key_on_its_next_run(tmp_path):
    pki, scratch = tmp_path / "pki", tmp_path / "scratch"
    pki.mkdir()
    scratch.mkdir()
    assert _run(pki, scratch).returncode == 0
    (pki / SIGNING).unlink(missing_ok=True)  # the layout an install from before this change has
    assert not (pki / SIGNING).exists()
    before = _sums(pki)
    upgraded = _run(pki, scratch)
    assert upgraded.returncode == 0, upgraded.stdout + upgraded.stderr
    assert (pki / SIGNING).is_file(), "the next run did not make the signing key"
    after = _sums(pki)
    assert stat.S_IMODE((pki / SIGNING).stat().st_mode) == 0o600
    for path in before:
        if path != str(SIGNING):
            assert after[path] == before[path], f"{path} changed on the upgrade run"


def test_s06_no_run_prints_key_material(install):
    key_body = _signing(install["pki"]).read_text(encoding="ascii").splitlines()[1]
    printed = install["first"].stdout + install["first"].stderr
    assert "PRIVATE KEY" not in printed, "issue.sh printed a private key header"
    assert key_body not in printed, "issue.sh printed the signing key's body"
