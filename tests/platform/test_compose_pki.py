"""027 T113 (stage BE-1) and T403: the issued PKI's layout, owners, modes and the pg_hba/pg_ident.

The two rows here run deploy/pki/issue.sh into a named volume (docker), then read the layout back:
every pair the authority writes is there with the owner and mode the compose file relies on, each
certificate verifies against ca.crt, and the Postgres rules name each login. The helpers and the
pair lists are in compose_kit.py; the rest of the compose rows are in test_compose_prod.py.
"""

import pytest
from compose_kit import (
    KEY_UID,
    PG_IMAGE,
    PKI_CERTS,
    PKI_FILES,
    _docker,
    _in_pki,
    _issue,
    needs_docker,
    pki_volume,  # noqa: F401 (registered as the fixture `pki`)
)


@needs_docker
@pytest.mark.docker
def test_d01_issue_writes_the_layout_with_owners_modes_and_a_verifying_chain(pki):
    listing = _in_pki(pki, "cd /pki && find . -type f -exec stat -c '%a %u %n' {} +")
    assert listing.returncode == 0, listing.stderr
    rows = (line.split(" ", 2) for line in listing.stdout.splitlines())
    modes = {name[2:]: (mode, int(uid)) for mode, uid, name in rows}
    assert set(modes) == PKI_FILES, set(modes) ^ set(PKI_FILES)
    for path, uid in KEY_UID.items():
        assert modes[path] == ("600", uid), path
    for path in PKI_CERTS:
        assert modes[path][0] == "644", path
    chain = " && ".join(f"openssl verify -CAfile ca.crt {c}" for c in PKI_CERTS)
    verified = _in_pki(pki, f"cd /pki && {chain}")
    assert verified.returncode == 0, verified.stdout + verified.stderr
    dump = " ; ".join(
        f'echo "== {c}"; openssl x509 -noout -subject -ext subjectAltName -in {c}'
        for c in PKI_CERTS
    )
    text = _in_pki(pki, f"cd /pki && {dump}").stdout
    blocks = {part.split("\n", 1)[0]: part for part in text.split("== ")[1:]}
    for path in PKI_CERTS:
        cn = "kroker" if path == "ca.crt" else path.split("/")[0]
        assert f"CN={cn}" in blocks[path].replace(" ", ""), path  # any OpenSSL's spacing
    assert "DNS:postgres" in blocks["postgres/postgres.crt"]
    assert "DNS:temporal" in blocks["temporal/temporal.crt"]
    assert "DNS:rustfs" in blocks["rustfs/rustfs_cert.pem"]
    conf = _in_pki(pki, "cat /pki/postgres/pg_hba.conf /pki/postgres/pg_ident.conf").stdout
    for line in (
        "hostssl all all all cert map=kroker",
        "host all all all reject",
        "local all all trust",
        "kroker admin postgres",
        "kroker temporal temporal_login",
        "kroker hindsight hindsight_login",
        "kroker worker-core kroker_system_login",
        "kroker worker-harness kroker_harness_login",
        "kroker gateway kroker_gateway_login",  # T403: the gateway's login, by its pair
        "kroker gateway kroker_secrets_login",  # T421: the secret route's, by the same pair
        "kroker server kroker_control_login",  # the API's, by its own
    ):
        assert line in conf, line


@needs_docker
@pytest.mark.docker
def test_d02_a_second_issue_keeps_every_byte_and_refills_a_deleted_key(pki):
    def sums() -> dict[str, str]:
        out = _in_pki(pki, "cd /pki && find . -type f -exec sha256sum {} +").stdout
        rows = (line.split("  ", 1) for line in out.splitlines())
        return {path[2:]: digest for digest, path in rows}

    before = sums()
    assert "server/signing.key" in before, "issue.sh made no signing key for a repeat to keep"
    assert _in_pki(pki, "rm /pki/admin/admin.key").returncode == 0
    again = _issue(pki)
    assert again.returncode == 0, again.stderr
    after = sums()
    # a lost key means a new certificate: the pair is issued again, and it verifies
    assert {"admin/admin.key", "admin/admin.crt"} <= set(after)
    assert after["admin/admin.crt"] != before["admin/admin.crt"]
    reissued = _in_pki(pki, "cd /pki && openssl verify -CAfile ca.crt admin/admin.crt")
    assert reissued.returncode == 0, reissued.stderr
    for path in before.keys() - {"admin/admin.key", "admin/admin.crt"}:
        assert after[path] == before[path], path
    refused = _issue(pki, writable=False)
    assert refused.returncode != 0 and "KROKER_PKI_DIR" in refused.stdout + refused.stderr


def _can_read(vol: str, uid: int, path: str) -> str:
    """ "readable" or "denied": whether a container run as uid may read path in the volume. Only
    the word is printed, so a key that is readable leaks nothing into the output."""
    probe = f"if cat {path} >/dev/null 2>&1; then echo readable; else echo denied; fi"
    done = _docker(
        "run", "--rm", "--user", str(uid), "-v", f"{vol}:/pki:ro", "--entrypoint", "sh",
        PG_IMAGE, "-c", probe,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@needs_docker
@pytest.mark.docker
def test_d03_only_the_server_uid_reads_the_signing_key(pki):
    """027 M2: the server reads its signing key; the other services' uids (the gateway 10002,
    RustFS 10001, Temporal 1000, Postgres 999) do not."""
    present = _in_pki(pki, "test -f /pki/server/signing.key")
    assert present.returncode == 0, "issue.sh made no signing key"
    assert _can_read(pki, 10003, "/pki/server/signing.key") == "readable"
    for uid in (10002, 10001, 1000, 999):
        assert _can_read(pki, uid, "/pki/server/signing.key") == "denied", uid
