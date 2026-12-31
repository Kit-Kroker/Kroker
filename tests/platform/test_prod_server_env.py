"""027 prod wiring: kroker-server and kroker-gateway in the prod compose, their PKI pairs and
logins, and the example environment file (user ruling before T423).

Contract: .workspace/tmp/be4/env/contract.md. Rows, by prefix: c (the compose config of the two
services, read through `docker compose config`, no daemon), p (deploy/pki/issue.sh and the pg_ident
map it writes), e (.env.prod.example), x (adversarial: a password in a DSN, a login or certificate
held by another service, a literal secret in the file or in git), l (the live stack, docker).

The live rows bring up the prod stack's subset the contract names, from a project directory of its
own with a deploy symlink, and read it from inside. They are not run by the author of this file; the
owner runs them. Every container, volume and image is named kroker-test-env-* and removed.
"""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import pytest
import yaml
from compose_kit import needs_docker
from drill_kit import (
    REPO,
    Install,
    base_env,
    bounded,
    container_id,
    docker,
    env_file,
    free_port,
    state_of,
    wait_healthy,
)

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.prod.yml"
EXAMPLE = ROOT / ".env.prod.example"
ISSUE = ROOT / "deploy" / "pki" / "issue.sh"
EDGE = "edge.example.test"
SERVER_HOSTS = {EDGE, "localhost", "127.0.0.1", "kroker-server"}
GATEWAY_HOSTS = {EDGE, "localhost", "127.0.0.1", "kroker-gateway"}
REQUIRED = (
    "KROKER_SECRET_KEY",
    "KROKER_INGEST_TOKEN",
    "KROKER_SECRETS_KEY",
    "KROKER_OIDC_ISSUER",
    "KROKER_OIDC_CLIENT_ID",
    "KROKER_OIDC_CLIENT_SECRET",
)
OPTIONAL = ("KROKER_PUBLIC_URL", "KROKER_SECRETS_KEY_PREVIOUS", "KROKER_SIGNING_KEY_FILES")
DROP = ("KROKER_", "SDLC_", "POSTGRES", "TEMPORAL_", "RUSTFS_", "HINDSIGHT_", "AWS_", "SQL_")
# the values the static rows give the variables the two services read: test-only, made per run
FILLED = {
    "KROKER_SECRET_KEY": "static-secret-key-0123456789abcdef",
    "KROKER_INGEST_TOKEN": "static-ingest-token-0123456789",
    "KROKER_SECRETS_KEY": base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
    "KROKER_OIDC_ISSUER": "https://idp.example.test",
    "KROKER_OIDC_CLIENT_ID": "static-client-id",
    "KROKER_OIDC_CLIENT_SECRET": "static-client-secret-0123456789",
}


def _same(actual: Any, expected: Any, label: str) -> None:
    """Asserts equality without printing either value: a secret's text stays out of the output."""
    same = actual == expected
    assert same, f"{label} is not what the contract gives"


def _config(**overrides: str) -> dict[str, Any]:
    """docker compose config of the prod file, with no ambient deployment variable and the
    FILLED values plus the overrides as the environment."""
    base = {k: v for k, v in os.environ.items() if not k.startswith(DROP)}
    with tempfile.TemporaryDirectory() as scratch:
        empty = Path(scratch) / "empty.env"
        empty.write_text("", encoding="utf-8")
        done = subprocess.run(
            ["docker", "compose", "--env-file", str(empty), "-f", str(COMPOSE), "config",
             "--format", "json"],
            cwd=ROOT,
            env={**base, **FILLED, **overrides},
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )  # fmt: skip
    assert done.returncode == 0, "docker compose config refused the prod file"
    return json.loads(done.stdout)


class _Env(dict):
    """A service's environment: a variable it does not set reads as the empty string."""

    def __missing__(self, key: str) -> str:
        return ""


def _env(cfg: dict[str, Any], name: str) -> dict[str, str]:
    raw = cfg["services"][name].get("environment", {})
    return _Env({k: "" if v is None else str(v) for k, v in raw.items()})


def _pairs() -> list[str]:
    block = ISSUE.read_text(encoding="utf-8").split('PAIRS="\n', 1)[1].split('\n"\n', 1)[0]
    return [line for line in block.splitlines() if line]


def _ident_lines() -> list[tuple[str, str, str]]:
    """The map lines of pg_ident.conf as written by issue.sh: (map, common name, login)."""
    text = ISSUE.read_text(encoding="utf-8")
    block = re.search(r"pg_ident\.conf\" <<'EOF'\n(.*?)\nEOF", text, re.S)
    assert block, "issue.sh no longer writes pg_ident.conf in a heredoc"
    return [
        tuple(line.split())  # type: ignore[misc]
        for line in block.group(1).splitlines()
        if line and not line.startswith("#")
    ]


def _example() -> list[str]:
    return EXAMPLE.read_text(encoding="utf-8").splitlines()


def _line_of(lines: list[str], key: str) -> int:
    """The index of the example's assignment of key; a missing one fails by its name."""
    for index, line in enumerate(lines):
        if line.startswith(f"{key}="):
            return index
    pytest.fail(f"{key} is not assigned in the example")


def _active(lines: list[str]) -> dict[str, str]:
    """Each active assignment of the example: name -> value (a name given twice keeps both)."""
    found: dict[str, list[str]] = {}
    for line in lines:
        match = re.fullmatch(r"([A-Z][A-Z0-9_]*)=(.*)", line)
        if match:
            found.setdefault(match.group(1), []).append(match.group(2))
    return {k: v[0] for k, v in found.items() if len(v) == 1}


# --- c: the compose config of the two services ---------------------------------------------------


def test_c01_the_server_reads_the_control_store_as_its_login_by_certificate():
    server = _env(_config(), "kroker-server")
    _same(server["KROKER_PROFILE"], "prod", "KROKER_PROFILE")
    parts = urlsplit(server["KROKER_CONTROL_DSN"])
    assert parts.scheme == "postgresql"
    assert parts.username == "kroker_control_login"
    assert parts.password is None, "the control DSN carries no password"
    assert parts.hostname == "postgres" and parts.path == "/kroker_control"
    assert dict(parse_qsl(parts.query)) == {
        "sslmode": "verify-full",
        "sslrootcert": "/pki/ca.crt",
        "sslcert": "/pki/server/server.crt",
        "sslkey": "/pki/server/server.key",
    }


def test_c02_the_server_mounts_the_pki_volume_read_only_and_nothing_else():
    svc = _config()["services"]["kroker-server"]
    mounts = [(v["source"], v["target"], bool(v.get("read_only"))) for v in svc.get("volumes", [])]
    assert mounts == [("pki", "/pki", True)], mounts


def test_c03_the_server_takes_its_secrets_and_sign_in_from_the_environment_file():
    server = _env(_config(), "kroker-server")
    for key in ("KROKER_SECRET_KEY", "KROKER_INGEST_TOKEN", "KROKER_OIDC_ISSUER",
                "KROKER_OIDC_CLIENT_ID", "KROKER_OIDC_CLIENT_SECRET"):  # fmt: skip
        _same(server.get(key), FILLED[key], key)


def test_c04_the_public_url_is_the_edge_site_unless_it_is_given():
    _same(_env(_config(), "kroker-server")["KROKER_PUBLIC_URL"], "https://localhost", "default")
    edge = _config(KROKER_EDGE_SITE=EDGE)
    _same(_env(edge, "kroker-server")["KROKER_PUBLIC_URL"], f"https://{EDGE}", "edge default")
    given = _config(KROKER_EDGE_SITE=EDGE, KROKER_PUBLIC_URL="https://kroker.example.test")
    _same(_env(given, "kroker-server")["KROKER_PUBLIC_URL"], "https://kroker.example.test", "given")


def test_c05_the_server_accepts_the_edge_site_localhost_loopback_and_its_own_name():
    for overrides, hosts in (
        ({"KROKER_EDGE_SITE": EDGE}, SERVER_HOSTS),
        ({}, {"localhost", "127.0.0.1", "kroker-server"}),
    ):
        raw = _env(_config(**overrides), "kroker-server")["KROKER_ALLOWED_HOSTS"]
        got = {h.strip() for h in raw.split(",") if h.strip()}
        _same(got, hosts, "KROKER_ALLOWED_HOSTS")


def test_c06_the_server_starts_after_its_store_and_both_one_shots_finish():
    depends = _config()["services"]["kroker-server"].get("depends_on", {})
    got = {name: spec["condition"] for name, spec in depends.items()}
    assert got == {
        "postgres": "service_healthy",
        "postgres-init": "service_completed_successfully",
        "migrate": "service_completed_successfully",
    }, got


def test_c07_the_gateway_secrets_login_connects_by_its_own_certificate_without_a_password():
    dsn = _env(_config(), "kroker-gateway")["KROKER_DATA_DSN_SECRETS"]
    parts = urlsplit(dsn)
    assert parts.username == "kroker_secrets_login"
    assert parts.password is None, "the secrets DSN carries no password"
    assert parts.hostname == "postgres" and parts.path == "/kroker_data"
    assert dict(parse_qsl(parts.query)) == {
        "sslmode": "verify-full",
        "sslrootcert": "/pki/ca.crt",
        "sslcert": "/pki/gateway/gateway.crt",
        "sslkey": "/pki/gateway/gateway.key",
    }
    # the gateway's own login is unchanged by this row
    assert urlsplit(_env(_config(), "kroker-gateway")["KROKER_DATA_DSN_GATEWAY"]).username == (
        "kroker_gateway_login"
    )


def test_c08_the_gateway_takes_the_secrets_key_and_its_previous_keys_from_the_environment():
    gateway = _env(_config(), "kroker-gateway")
    _same(gateway["KROKER_SECRETS_KEY"], FILLED["KROKER_SECRETS_KEY"], "KROKER_SECRETS_KEY")
    _same(gateway["KROKER_SECRETS_KEY_PREVIOUS"], "", "unset previous keys")
    older = _env(_config(KROKER_SECRETS_KEY_PREVIOUS="older-key-one,older-key-two"),
                 "kroker-gateway")  # fmt: skip
    _same(older["KROKER_SECRETS_KEY_PREVIOUS"], "older-key-one,older-key-two", "previous keys")


def test_c09_the_gateway_reaches_ingest_on_the_server_and_names_the_edge_site():
    gateway = _env(_config(KROKER_EDGE_SITE=EDGE), "kroker-gateway")
    _same(gateway["KROKER_INGEST_URL"], "http://kroker-server:8000/ingest/v1", "KROKER_INGEST_URL")
    _same(gateway["KROKER_INGEST_TOKEN"], FILLED["KROKER_INGEST_TOKEN"], "KROKER_INGEST_TOKEN")
    got = {h.strip() for h in gateway["KROKER_ALLOWED_HOSTS"].split(",") if h.strip()}
    _same(got, GATEWAY_HOSTS, "the gateway's KROKER_ALLOWED_HOSTS")


def test_c10_the_server_signs_gateway_tokens_with_the_key_the_authority_made_by_default():
    """027 M2: issue.sh makes the signing key in the pki volume; unset, the server reads it."""
    server = _env(_config(), "kroker-server")
    _same(server["KROKER_SIGNING_KEY_FILES"], "/pki/server/signing.key", "KROKER_SIGNING_KEY_FILES")


def test_c11_an_operator_may_name_a_comma_list_of_keys_for_a_rotation_the_first_signs():
    given = "/pki/server/next.key,/pki/server/signing.key"
    server = _env(_config(KROKER_SIGNING_KEY_FILES=given), "kroker-server")
    _same(server["KROKER_SIGNING_KEY_FILES"], given, "KROKER_SIGNING_KEY_FILES")


def test_c12_no_other_service_gets_the_signing_key_variable():
    cfg = _config()
    others = [name for name in cfg["services"] if name != "kroker-server"]
    assert others, "the stack has services besides the server"
    holders = [name for name in others if "KROKER_SIGNING_KEY_FILES" in _env(cfg, name)]
    assert not holders, holders


# --- p: deploy/pki/issue.sh --------------------------------------------------------------------


def test_p01_issue_sh_issues_the_server_pair_owned_by_root_beside_the_gateway():
    assert "server|server|-|10003|server.crt|server.key" in _pairs()
    assert "gateway|gateway|-|10002|gateway.crt|gateway.key" in _pairs()


def test_p02_pg_ident_maps_the_server_to_its_login_and_the_gateway_to_its_secrets_login():
    lines = _ident_lines()
    assert ("kroker", "server", "kroker_control_login") in lines
    assert ("kroker", "gateway", "kroker_secrets_login") in lines


# --- e: .env.prod.example -----------------------------------------------------------------------


def test_e01_the_required_variables_are_present_once_and_empty_so_install_asks_for_them():
    lines = _example()
    for key in REQUIRED:
        assigned = [line for line in lines if re.fullmatch(rf"{key}=(.*)", line)]
        assert len(assigned) == 1, f"{key} is not assigned exactly once"
        assert assigned[0] == f"{key}=", f"{key} is not empty"


def test_e02_each_required_variable_has_one_comment_directly_above_it():
    lines = _example()
    for key in REQUIRED:
        index = _line_of(lines, key)
        above = lines[index - 1] if index else ""
        assert above.startswith("#") and above.strip("# ").strip(), key


def test_e03_the_ingest_token_comment_gives_its_length_and_the_secrets_key_comment_its_form():
    lines = _example()

    def above(key: str) -> str:
        return lines[_line_of(lines, key) - 1]

    assert "16" in above("KROKER_INGEST_TOKEN")
    secrets_comment = above("KROKER_SECRETS_KEY").lower()
    assert "base64" in secrets_comment and "32" in secrets_comment


def test_e04_the_optional_variables_are_empty_and_install_sh_does_not_require_them():
    """A variable compose references must be listed (h12); install.sh names the ones it lets be."""
    lines = _example()
    install = (ROOT / "deploy" / "scripts" / "install.sh").read_text(encoding="utf-8")
    exempt = "KROKER_PUBLIC_URL | KROKER_SECRETS_KEY_PREVIOUS) continue"
    assert exempt in install
    for key in ("KROKER_PUBLIC_URL", "KROKER_SECRETS_KEY_PREVIOUS"):
        assert f"{key}=" in lines, key
    assert "# KROKER_SIGNING_KEY_FILES=/pki/server/signing.key" in lines
    assert "KROKER_SIGNING_KEY_FILES" not in _active(lines)


def test_e05_the_signing_key_comment_says_install_makes_it_and_how_a_rotation_orders_the_keys():
    lines = _example()
    index = next(
        (i for i, line in enumerate(lines) if line.startswith("# KROKER_SIGNING_KEY")), None
    )
    assert index is not None, "the example documents no signing key line"
    block = []  # the comment block directly above the line
    while index > 0 and lines[index - 1].startswith("#"):
        index -= 1
        block.insert(0, lines[index])
    comment = " ".join(block).lower()
    assert "install" in comment and "rotat" in comment and "first" in comment, comment


# --- x: adversarial rows -----------------------------------------------------------------------


def test_x01_each_login_and_certificate_belongs_to_one_service_only():
    services = _config(KROKER_EDGE_SITE=EDGE)["services"]
    holder = {"kroker_control_login": "kroker-server", "kroker_secrets_login": "kroker-gateway"}
    pki_holder = {"/pki/server/": "kroker-server", "/pki/gateway/": "kroker-gateway"}
    for name, svc in services.items():
        text = json.dumps(svc)
        for login, owner in holder.items():
            if name != owner:
                assert login not in text, f"{name} holds a login of another service"
        for path, owner in pki_holder.items():
            if name != owner:
                assert path not in text, f"{name} holds a certificate of another service"
    ident = {login: cn for _, cn, login in _ident_lines() if login in holder}
    _same(ident, {"kroker_control_login": "server", "kroker_secrets_login": "gateway"}, "map")


def test_x02_no_database_address_in_the_stack_carries_a_password():
    config = _config(KROKER_EDGE_SITE=EDGE)
    for name in config["services"]:
        for key, value in _env(config, name).items():
            if value.startswith("postgresql://"):
                assert urlsplit(value).password is None, f"{name} {key} carries a password"


def test_x03_the_secret_variables_are_interpolated_and_never_written_into_the_file():
    raw = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
    for name, key in (
        ("kroker-server", "KROKER_SECRET_KEY"),
        ("kroker-server", "KROKER_INGEST_TOKEN"),
        ("kroker-server", "KROKER_OIDC_CLIENT_SECRET"),
        ("kroker-gateway", "KROKER_INGEST_TOKEN"),
        ("kroker-gateway", "KROKER_SECRETS_KEY"),
    ):
        _same(raw[name]["environment"].get(key), f"${{{key}}}", f"{name} {key}")


def test_x04_issue_sh_and_the_example_hold_no_key_material_or_literal_database_password():
    for path in (ISSUE, EXAMPLE):
        text = path.read_text(encoding="utf-8")
        assert "PRIVATE KEY" not in text, path.name
        assert not re.search(r"://[^/\s@]+:[^/\s@]+@", text), path.name
        assert not re.search(r"[A-Za-z0-9+/]{43}=", text), path.name  # 32 bytes, base64


def test_x05_no_active_variable_of_the_example_names_a_secret_with_a_value():
    for key, value in _active(_example()).items():
        if re.search(r"PASSWORD|SECRET|TOKEN|_KEY", key):
            assert value == "", f"{key} is given a value in the example"


def test_x06_no_environment_file_is_tracked_in_git():
    done = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "--", ".env", ".env.prod"],
        capture_output=True, text=True, check=False, timeout=60,
    )  # fmt: skip
    assert done.returncode == 0, "git could not list the tracked files"
    assert done.stdout.strip() == "", "an environment file is tracked"


# --- l: the live stack (docker) -------------------------------------------------------------------

LIVE_TAG = f"kroker-test-env-{os.getpid()}"
LIVE_EDGE = "kroker-edge.test"
LIVE_UP = ("pki", "postgres-init", "migrate", "kroker-server", "kroker-gateway")
LIVE_BUILT = ("migrate", "kroker-server", "kroker-gateway")
# the image names the compose file gives the three builds (migrate is the worker image)
IMAGES = tuple(
    f"ghcr.io/kit-kroker/{name}:{LIVE_TAG}"
    for name in ("kroker-worker", "kroker-server", "kroker-gateway")
)


@dataclass
class Live:
    inst: Install
    values: dict[str, str]  # the three secrets of this run, for the leak row


def _volumes(tag: str) -> list[str]:
    label = f"label=com.docker.compose.project={tag}"
    return docker("volume", "ls", "-q", "--filter", label).stdout.split()


@pytest.fixture(scope="module")
def live() -> Iterator[Live]:
    """The prod stack's subset the contract names, brought up once for the module, torn down."""
    values = {
        "KROKER_SECRET_KEY": secrets.token_urlsafe(32),
        "KROKER_INGEST_TOKEN": secrets.token_urlsafe(24),
        "KROKER_SECRETS_KEY": base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
    }
    scratch = Path(tempfile.mkdtemp(prefix="kroker-env-", dir="/var/tmp"))
    try:
        (scratch / "deploy").symlink_to(REPO / "deploy")
        env = env_file(
            scratch,
            KROKER_IMAGE_TAG=LIVE_TAG,
            KROKER_HTTP_PORT=str(free_port()),
            KROKER_HTTPS_PORT=str(free_port()),
            KROKER_EDGE_SITE=LIVE_EDGE,
            KROKER_SANDBOX_EGRESS_NETWORK=f"{LIVE_TAG}_kroker-sandbox",
            KROKER_OIDC_ISSUER="https://idp.example.test",
            KROKER_OIDC_CLIENT_ID="live-client-id",
            KROKER_OIDC_CLIENT_SECRET=secrets.token_urlsafe(24),
            **values,
        )
        inst = Install(LIVE_TAG, scratch, env)
        try:
            built = bounded(
                ["docker", "compose", "-p", LIVE_TAG, "--project-directory", str(REPO),
                 "--env-file", str(env), "-f", str(COMPOSE), "build", *LIVE_BUILT],
                3600, env=base_env(),
            )  # fmt: skip
            assert built.returncode == 0, built.stderr[-2000:]
            up = inst.compose("up", "-d", "--no-build", "--pull", "missing", "--wait",
                              "--wait-timeout", "900", *LIVE_UP, timeout=1800)  # fmt: skip
            assert up.returncode == 0, up.stderr[-2000:]
            yield Live(inst, values)
        finally:
            inst.down()
            for image in IMAGES:
                docker("image", "rm", "-f", image, timeout=120)
            leftover = _volumes(LIVE_TAG)
            if leftover:
                docker("volume", "rm", "-f", *leftover, timeout=120)
                pytest.fail(f"a volume outlived its stack {LIVE_TAG}: {leftover}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)  # the environment file holds the secrets


def _run(live_: Live, service: str, *argv: str, stdin: str | None = None) -> str:
    done = bounded(live_.inst.cmd("exec", "-T", service, *argv), 180, env=base_env(), input=stdin)
    return (done.stdout + done.stderr).strip()


def _ingest_post(live_: Live, auth: str) -> str:
    """The heartbeat as the server's own shell sends it; the token is read in the container."""
    # the timestamp is taken by the container's shell, and the body's quotes are single ones
    data = (
        '\'{"at": "\'"$(date -u +%Y-%m-%dT%H:%M:%SZ)"\'", "version": "env-live", '
        '"status": "healthy", "health": {}}\''
    )
    script = (
        f"curl -s -o /dev/null -w '%{{http_code}}' -X POST {auth} "
        f"-H 'Content-Type: application/json' --data {data} "
        "http://127.0.0.1:8000/ingest/v1/heartbeat"
    )
    return _run(live_, "kroker-server", "sh", "-c", script)


@pytest.mark.docker
@needs_docker
def test_l01_the_one_shots_finish_and_the_store_and_both_services_are_healthy(live):
    for name in ("pki", "postgres-init", "migrate"):
        code = docker("inspect", "-f", "{{.State.ExitCode}} {{.State.Status}}",
                      container_id(live.inst, name)).stdout.split()  # fmt: skip
        assert code == ["0", "exited"], f"{name} did not finish cleanly"
    for name in ("postgres", "kroker-server", "kroker-gateway"):
        wait_healthy(live.inst, name, 300)
        assert state_of(live.inst, name) == ("running", "healthy"), name


@pytest.mark.docker
@needs_docker
def test_l02_the_server_takes_a_heartbeat_with_the_token_and_writes_it_to_the_control_store(live):
    status = _ingest_post(live, '-H "Authorization: Bearer $KROKER_INGEST_TOKEN"')
    _same(status, "200", "the heartbeat's status")
    cid = container_id(live.inst, "postgres")
    rows = docker(
        "exec", cid, "psql", "-U", "postgres", "-d", "kroker_control", "-tAc",
        "SELECT count(*) FROM data_plane_heartbeat WHERE version = 'env-live'",
    ).stdout.strip()  # fmt: skip
    _same(rows, "1", "the heartbeat rows in the control store")


@pytest.mark.docker
@needs_docker
def test_l03_an_ingest_post_without_the_token_or_with_another_is_401(live):
    _same(_ingest_post(live, ""), "401", "the post with no token")
    _same(_ingest_post(live, "-H 'Authorization: Bearer not-the-token-at-all'"), "401", "a wrong")


@pytest.mark.docker
@needs_docker
def test_l04_the_gateway_opens_both_its_data_dsns_as_its_own_logins(live):
    script = (
        "import os, psycopg\n"
        "for var in ('KROKER_DATA_DSN_GATEWAY', 'KROKER_DATA_DSN_SECRETS'):\n"
        "    with psycopg.connect(os.environ[var]) as conn:\n"
        "        print(var, conn.execute('SELECT current_user').fetchone()[0])\n"
        "with psycopg.connect(os.environ['KROKER_DATA_DSN_SECRETS']) as conn:\n"
        "    count = conn.execute('SELECT count(*) FROM secrets.secret').fetchone()[0]\n"
        "    print('secrets rows', count)\n"
    )  # fmt: skip
    out = _run(live, "kroker-gateway", "python", "-", stdin=script)
    assert "KROKER_DATA_DSN_GATEWAY kroker_gateway_login" in out, "the gateway login"
    assert "KROKER_DATA_DSN_SECRETS kroker_secrets_login" in out, "the secrets login"
    assert re.search(r"secrets rows \d+", out), "the secrets login reads its own zone"


@pytest.mark.docker
@needs_docker
def test_l05_a_board_read_without_a_token_is_401_from_inside_the_gateway(live):
    url = "http://127.0.0.1:8001/data/v1/board/projects"
    code = _run(
        live, "kroker-gateway", "sh", "-c", f"curl -s -o /dev/null -w '%{{http_code}}' {url}"
    )
    _same(code, "401", "the board read with no token")


@pytest.mark.docker
@needs_docker
def test_l06_a_request_with_the_edge_site_as_its_host_is_served_and_another_host_is_not(live):
    for service, port in (("kroker-server", 8000), ("kroker-gateway", 8001)):
        for host, want in ((LIVE_EDGE, "200"), ("evil.example.test", None)):
            code = _run(live, service, "sh", "-c",
                        f"curl -s -o /dev/null -w '%{{http_code}}' -H 'Host: {host}' "
                        f"http://127.0.0.1:{port}/healthz")  # fmt: skip
            if want is None:
                assert code != "200", f"{service} served a host it does not name"
            else:
                _same(code, want, f"{service} with the edge site as host")


@pytest.mark.docker
@needs_docker
def test_l07_no_secret_of_this_run_is_in_the_logs_of_the_server_or_the_gateway(live):
    for service in ("kroker-server", "kroker-gateway"):
        done = docker("logs", container_id(live.inst, service), timeout=120)
        text = done.stdout + done.stderr
        leaked = [name for name, value in live.values.items() if value and value in text]
        assert not leaked, f"{service} logged {leaked}"


@pytest.mark.docker
@needs_docker
def test_l09_the_server_cannot_read_the_authoritys_key_or_another_services(live):
    """Found while reviewing the wiring: as root it could read every key in the volume."""
    script = (
        "test -r /pki/server/server.key && ! test -r /pki/ca.key"
        " && ! test -r /pki/admin/admin.key && ! test -r /pki/gateway/gateway.key"
    )
    cid = container_id(live.inst, "kroker-server")
    assert docker("exec", cid, "sh", "-c", script).returncode == 0
    assert docker("exec", cid, "id", "-u").stdout.strip() == "10003"
