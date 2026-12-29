"""027 T113 (stage BE-1): the `prod` compose profile and the engine's refusals that go with it.

The contract is .workspace/tmp/be1-executor/t113/contract.md. Round A (qa-happy) wrote the
accessors and h01-h17; Round B (qa-chaos) appended c01, c02 and the docker legs. Each test's
first act is an accessor (compose(), configured(), tls_mod(), prof()) or a lookup that must miss.
The edge is T114's: its pins are asserted again as literal values, nothing more. Containers,
volumes and networks are named kroker-test-t113-* and removed by their fixtures.
"""

import asyncio
import http.client
import importlib
import json
import os
import re
import secrets
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from temporalio.api.workflowservice.v1 import ListNamespacesRequest
from temporalio.client import Client
from temporalio.service import RPCError

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.prod.yml"
ENV_EXAMPLE = ROOT / ".env.prod.example"
ISSUE_SH = ROOT / "deploy" / "pki" / "issue.sh"
RUSTFS_LOGINS = ROOT / "deploy" / "rustfs" / "logins.sh"
PG_LOGINS = ROOT / "deploy" / "postgres" / "logins.sh"
PG_IMAGE = "pgvector/pgvector:1.0.0-pg16"
KROKER = "ghcr.io/kit-kroker/kroker-worker:${KROKER_IMAGE_TAG:-latest}"
ADMIN_IMAGE = "temporalio/admin-tools:1.32.3"
SERVER_IMAGE = "temporalio/server:1.32.3"
# 027 T216: the service builds that server with its authorizer (deploy/temporal/authorizer).
KROKER_TEMPORAL = "ghcr.io/kit-kroker/kroker-temporal:${KROKER_IMAGE_TAG:-latest}"
KROKER_SERVER = "ghcr.io/kit-kroker/kroker-server:${KROKER_IMAGE_TAG:-latest}"  # 027 T401
RUSTFS_IMAGE = "rustfs/rustfs:1.0.7"
HINDSIGHT_IMAGE = (
    "ghcr.io/vectorize-io/hindsight@sha256:"
    "34ffcd7ab1e06e132362f6835853e09e151da85bd8ea7501fdc98c71a604870e"
)
CADDY_IMAGE = "caddy:2.11.9-alpine"  # T114's pins, as tests/platform/test_edge_routes.py has them
# 027 T208: the egress proxy is built from this tree, named as the kroker image is
EGRESS_IMAGE = "ghcr.io/kit-kroker/kroker-sandbox-egress:${KROKER_IMAGE_TAG:-latest}"
EGRESS_MOUNTS = {  # T208's: the proxy's configuration and list, read-only; no store, no certificate
    "./deploy/sandbox/egress/squid.conf:/etc/squid/squid.conf:ro",
    "./deploy/sandbox/egress/allowlist.txt:/etc/squid/allowlist.txt:ro",
}
HEALTH = ["CMD", "wget", "-q", "-O", "/dev/null", "http://127.0.0.1:2020/healthz"]
# fmt: off
EDGE_ENV = {
    "KROKER_EDGE_SITE": "localhost", "KROKER_EDGE_TLS": "internal",
    "KROKER_SERVER_UPSTREAM": "kroker-server:8000", "KROKER_INGEST_UPSTREAM": "kroker-server:8000",
    "KROKER_GATEWAY_UPSTREAM": "kroker-gateway:8001",
    "KROKER_AGENT_GATEWAY_UPSTREAM": "kroker-agent-gateway:8002",
    "KROKER_SPA_UPSTREAM": "kroker-server:8000",
}
EDGE_PORTS = {
    "${KROKER_EDGE_BIND:-127.0.0.1}:${KROKER_HTTP_PORT:-80}:80",
    "${KROKER_EDGE_BIND:-127.0.0.1}:${KROKER_HTTPS_PORT:-443}:443",
}
EDGE_VOLUMES = {
    "./deploy/edge/Caddyfile:/etc/caddy/Caddyfile:ro", "caddy-data:/data", "caddy-config:/config",
}
EXPECTED = {
    "pki": PG_IMAGE, "postgres": PG_IMAGE, "migrate": KROKER, "postgres-init": PG_IMAGE,
    "temporal-schema": ADMIN_IMAGE, "temporal": KROKER_TEMPORAL, "temporal-namespace": ADMIN_IMAGE,
    "temporal-setup": KROKER, "rustfs": RUSTFS_IMAGE, "rustfs-init": RUSTFS_IMAGE,
    "hindsight": HINDSIGHT_IMAGE, "worker-core": KROKER, "worker-harness": KROKER,
    "edge": CADDY_IMAGE,
    "sandbox-egress": EGRESS_IMAGE, "kroker-server": KROKER_SERVER,
}
BUILT = ("migrate", "temporal-setup", "worker-core", "worker-harness")
LONG = ("postgres", "temporal", "rustfs", "hindsight", "worker-core", "worker-harness", "edge",
        "sandbox-egress", "kroker-server")
ONE_SHOT = ("pki", "postgres-init", "migrate", "temporal-schema", "temporal-namespace",
            "temporal-setup", "rustfs-init")
DONE, HEALTHY = "service_completed_successfully", "service_healthy"
WAITS = {
    "pki": {}, "postgres": {"pki": DONE}, "migrate": {"postgres": HEALTHY},
    "postgres-init": {"migrate": DONE},
    "temporal-schema": {"postgres": HEALTHY, "postgres-init": DONE},
    "temporal": {"postgres": HEALTHY, "temporal-schema": DONE},
    "temporal-namespace": {"temporal": HEALTHY},
    "temporal-setup": {"temporal": HEALTHY, "temporal-namespace": DONE},
    "rustfs": {"pki": DONE}, "rustfs-init": {"rustfs": HEALTHY},
    "hindsight": {"postgres-init": DONE},
    "worker-core": {"temporal-setup": DONE, "rustfs-init": DONE, "hindsight": HEALTHY},
    "worker-harness": {"temporal-setup": DONE, "rustfs-init": DONE, "hindsight": HEALTHY},
    "sandbox-egress": {},  # 027 T208: on nothing of the system zone
}
S3 = {
    "SDLC_S3_ENDPOINT": "https://s3.example.invalid", "SDLC_S3_ACCESS_KEY": "AKIA-QA",
    "SDLC_S3_SECRET_KEY": "QA-SECRET", "SDLC_S3_BUCKET": "artifacts",
    "SDLC_S3_PAYLOAD_BUCKET": "payloads",
}
FIXED = {
    "KROKER_PROFILE": "prod", "SDLC_BOARD_BACKEND": "postgres", "SDLC_LEDGER_BACKEND": "postgres",
    "SDLC_ARTIFACT_BACKEND": "s3", "SDLC_S3_BUCKET": "artifacts",
    "SDLC_S3_PAYLOAD_BUCKET": "payloads", "SDLC_S3_ENDPOINT": "https://rustfs:9000",
    "AWS_CA_BUNDLE": "/pki/ca.crt", "KROKER_METRICS_ADDR": "0.0.0.0:9464",
    "TEMPORAL_HOST": "temporal:7233", "TEMPORAL_TLS_CA": "/pki/ca.crt",
    "TEMPORAL_TLS_SERVER_NAME": "temporal", "SDLC_MEMORY_BACKEND": "hindsight",
    "SDLC_MEMORY_BASE_URL": "http://hindsight:8888",
}
ABSENT = ("SDLC_ARTIFACT_ROOT", "SDLC_RUNS_ROOT", "SDLC_EXPORT_ROOT", "SDLC_BOARD_DB",
          "SDLC_MEMOIZATION_CACHE_ROOT", "KROKER_RUNS_BIND")


def _dsn(login: str, name: str) -> str:
    return (f"postgresql://{login}@postgres:5432/${{KROKER_DATA_DB:-kroker_data}}"
            f"?sslmode=verify-full&sslrootcert=/pki/ca.crt&sslcert=/pki/{name}/{name}.crt"
            f"&sslkey=/pki/{name}/{name}.key")


WORKERS = {
    "worker-core": {
        **FIXED, "TEMPORAL_TLS_CERT": "/pki/worker-core/worker-core.crt",
        "TEMPORAL_TLS_KEY": "/pki/worker-core/worker-core.key", "KROKER_WORKER_POOL": "core",
        "KROKER_DATA_DSN_SYSTEM": _dsn("kroker_system_login", "worker-core"),
        "SDLC_S3_ACCESS_KEY": "kroker_worker_core",
        "SDLC_S3_SECRET_KEY": "${KROKER_S3_PASSWORD_WORKER_CORE}",
    },
    "worker-harness": {
        **FIXED, "TEMPORAL_TLS_CERT": "/pki/worker-harness/worker-harness.crt",
        "TEMPORAL_TLS_KEY": "/pki/worker-harness/worker-harness.key",
        "KROKER_WORKER_POOL": "harness",
        "KROKER_HARNESS_QUEUE": "${KROKER_HARNESS_QUEUE:-ai-sdlc-harness}",
        "SDLC_S3_ACCESS_KEY": "kroker_worker_harness",
        "SDLC_S3_SECRET_KEY": "${KROKER_S3_PASSWORD_WORKER_HARNESS}",
    },
}
MIGRATE_DSN = (
    "postgresql://${POSTGRES_USER:-postgres}@postgres:5432/${POSTGRES_DB:-postgres}"
    "?sslmode=verify-full&sslrootcert=/pki/ca.crt&sslcert=/pki/admin/admin.crt"
    "&sslkey=/pki/admin/admin.key")
HINDSIGHT_DSN = (
    "postgresql://hindsight_login@postgres:5432/${HINDSIGHT_DB:-hindsight}"
    "?sslmode=verify-full&sslrootcert=/pki/ca.crt&sslcert=/pki/hindsight/hindsight.crt"
    "&sslkey=/pki/hindsight/hindsight.key")
POSTGRES_CMD = [
    "postgres", "-c", "ssl=on", "-c", "ssl_cert_file=/pki/postgres/postgres.crt",
    "-c", "ssl_key_file=/pki/postgres/postgres.key", "-c", "ssl_ca_file=/pki/ca.crt",
    "-c", "hba_file=/pki/postgres/pg_hba.conf", "-c", "ident_file=/pki/postgres/pg_ident.conf",
]
PASSWORD_IN_DSN = re.compile(r"://[^/@:]+:[^/@]+@")
PKI_PATH = re.compile(r"/pki/[^\s\"',]+\.(?:crt|key|pem)")
SECRET_LIKE = re.compile(r"[A-Za-z0-9+/]{20,}={0,2}")
CONNECT_SITES = ("src/sdlc/worker.py", "src/sdlc/cli.py", "src/sdlc/operator/runtime.py",
                 "src/sdlc/benchmarks/cli.py", "src/sdlc/demo/__main__.py")
# fmt: on


# fmt: off
def compose() -> dict[str, Any]:
    """The parsed compose file, interpolation not resolved."""
    assert COMPOSE.is_file(), f"missing {COMPOSE}"
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def _compose_cli(*args: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess:
    """docker compose on the prod file: no ambient deployment variable, an empty env file."""
    drop = ("KROKER_", "SDLC_", "POSTGRES", "TEMPORAL_", "RUSTFS_", "HINDSIGHT_", "AWS_", "SQL_")
    base = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    with tempfile.TemporaryDirectory() as scratch:
        empty = Path(scratch) / "empty.env"
        empty.write_text("", encoding="utf-8")
        cmd = ["docker", "compose", "--env-file", str(empty), "-f", str(COMPOSE), *args]
        return subprocess.run(
            cmd,
            cwd=ROOT,
            env={**base, **(env or {})},
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )


def configured(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """The resolved file (docker compose config --format json) for the given environment."""
    done = _compose_cli("config", "--format", "json", env=env)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def tls_mod() -> Any:
    """sdlc.temporal_tls, imported here so that each test is counted RED on its own."""
    return importlib.import_module("sdlc.temporal_tls")


def prof() -> Any:
    """sdlc.profile, imported lazily for the same reason."""
    return importlib.import_module("sdlc.profile")


def env_of(svc: Mapping[str, Any]) -> dict[str, str]:
    raw = svc.get("environment", {})
    if isinstance(raw, list):
        return dict(item.split("=", 1) for item in raw)
    return {k: "" if v is None else str(v) for k, v in raw.items()}


def _mounts(svc: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """(source, target, options) of each volume, in short or long form."""
    out = []
    for item in svc.get("volumes", []):
        if isinstance(item, dict):
            out.append(
                (
                    str(item.get("source", "")),
                    str(item["target"]),
                    "ro" if item.get("read_only") else "",
                )
            )
        else:
            parts = item.split(":")
            out.append((parts[0], parts[1], parts[2] if len(parts) > 2 else ""))
    return out


def _env_values(spec: Mapping[str, Any]) -> list[str]:
    return [v for svc in spec["services"].values() for v in env_of(svc).values()]


def _dsn_user(dsn: str) -> str:
    match = re.match(r"postgresql://([^@/:]+)", dsn)
    assert match, dsn
    return match.group(1)


def test_h01_the_file_validates_with_no_environment_and_names_the_sixteen():
    done = _compose_cli("config", "-q")
    assert done.returncode == 0, done.stderr
    assert set(configured()["services"]) == set(EXPECTED)


def test_h02_the_sixteen_services_with_their_images_and_build_targets():
    services = compose()["services"]
    assert set(services) == set(EXPECTED), set(services) ^ set(EXPECTED)
    for name, image in EXPECTED.items():
        assert services[name]["image"] == image, name
    for name, target in {**dict.fromkeys(BUILT, "runtime"), "kroker-server": "server"}.items():
        assert services[name]["build"]["target"] == target, name


def test_h03_long_running_services_restart_and_heal_and_one_shots_do_not():
    spec = compose()
    services = spec["services"]
    assert spec["name"] == "kroker-prod" and set(services) == set(EXPECTED)
    for name in LONG:
        assert services[name]["restart"] == "unless-stopped", name
        assert "healthcheck" in services[name], name
    for name in ONE_SHOT:
        assert services[name]["restart"] == "no", name
    for name in EXPECTED:
        if name == "sandbox-egress":
            # 027 T208: the sandboxes' one way out is on no network of the system zone, and on
            # no other network than the sandboxes' and the internet's door (its own rows hold that).
            assert set(services[name]["networks"]) == {"kroker-sandbox", "kroker-egress"}
            continue
        assert "kroker-internal" in list(services[name]["networks"]), name
    assert "kroker-internal" in spec["networks"]


def test_h04_no_service_mounts_a_local_path_as_a_store():
    spec = compose()
    volumes = set(spec.get("volumes", {}))
    text = COMPOSE.read_text(encoding="utf-8")
    assert "worker-runs" not in text and "KROKER_RUNS_BIND" not in text
    for name, svc in spec["services"].items():
        for source, target, opts in _mounts(svc):
            assert "${" not in source and "${" not in target, (name, source)
            if source in volumes:
                continue
            is_script = source.startswith("./deploy/") and (ROOT / source).is_file()
            assert is_script and "ro" in opts.split(","), (name, source)
        if name == "sandbox-egress":
            assert set(svc["volumes"]) == EGRESS_MOUNTS  # T208's: pinned the same way, no pki
        elif name == "kroker-server":  # 027 T401, beside pki and edge: no store, faces the edge
            assert not _mounts(svc), name  # no certificate yet; the row that gives one removes this
        elif name not in ("pki", "edge"):  # edge is T114's: its volumes are pinned exactly
            assert ("pki", "/pki", "ro") in _mounts(svc), name


def test_h05_the_wait_table_of_section_one_holds():
    services = compose()["services"]
    assert set(services) == set(EXPECTED)
    for name, waits in WAITS.items():
        got = {dep: d["condition"] for dep, d in services[name].get("depends_on", {}).items()}
        assert got == waits, name


def test_h06_both_workers_carry_exactly_the_section_three_entries():
    services = compose()["services"]
    for name, want in WORKERS.items():
        svc = services[name]
        env = env_of(svc)
        assert set(env) == set(want), (name, set(env) ^ set(want))
        for key, value in want.items():
            assert env[key] == value, (name, key)
        assert not set(ABSENT) & set(env), name
        assert svc["env_file"] == [{"path": ".env.prod", "required": False}], name
        assert "http://127.0.0.1:9464/metrics" in json.dumps(svc["healthcheck"]), name


def test_h07_the_edge_is_t114s_service_and_the_only_publisher_of_ports():
    spec = compose()
    services = spec["services"]
    assert set(services) == set(EXPECTED), "the sixteen services are not all here"
    edge = services["edge"]
    assert edge["image"] == CADDY_IMAGE and set(edge["ports"]) == EDGE_PORTS
    assert set(edge["volumes"]) == EDGE_VOLUMES
    assert edge["environment"] == {k: f"${{{k}:-{v}}}" for k, v in EDGE_ENV.items()}
    assert edge["healthcheck"]["test"] == HEALTH and edge["restart"] == "unless-stopped"
    assert "kroker-internal" in list(edge["networks"])
    assert [n for n, s in services.items() if "ports" in s] == ["edge"]
    assert {"caddy-data", "caddy-config"} <= set(spec["volumes"])


def test_h08_no_two_long_running_services_share_a_login_a_key_or_a_certificate():
    services = compose()["services"]
    assert set(services) == set(EXPECTED)
    env = {name: env_of(svc) for name, svc in services.items()}
    logins = {
        "temporal": env["temporal"]["POSTGRES_USER"],
        "worker-core": _dsn_user(env["worker-core"]["KROKER_DATA_DSN_SYSTEM"]),
        "hindsight": _dsn_user(env["hindsight"]["HINDSIGHT_API_DATABASE_URL"]),
    }
    assert len(set(logins.values())) == len(logins), logins
    # the harness worker runs repository code and opens no store: it holds no database login
    assert not {k for k in env["worker-harness"] if k.startswith("KROKER_DATA_DSN_")}
    keys = {
        "worker-core": env["worker-core"]["SDLC_S3_ACCESS_KEY"],
        "worker-harness": env["worker-harness"]["SDLC_S3_ACCESS_KEY"],
        "rustfs": env["rustfs"]["RUSTFS_ACCESS_KEY"],
    }
    assert len(set(keys.values())) == len(keys), keys
    # the authority's certificate is public and shared by design; a service's own pair is not
    certs = {
        n: set(PKI_PATH.findall(json.dumps(services[n]))) - {"/pki/ca.crt"}
        for n in LONG
        if n != "edge"
    }
    for a in certs:
        for b in certs:
            assert a == b or not certs[a] & certs[b], (a, b)
    assert "/pki/admin/admin.crt" in json.dumps(services["migrate"])
    assert "/pki/admin/admin.crt" in json.dumps(services["postgres-init"])
    assert "/pki/temporal/temporal.crt" in json.dumps(services["temporal-schema"])
    assert "RUSTFS_ACCESS_KEY" in env["rustfs-init"]


def test_h09_temporal_speaks_tls_and_its_two_jobs_do_too():
    services = compose()["services"]
    env = {name: env_of(svc) for name, svc in services.items()}
    tpair = {"TEMPORAL_TLS_SERVER_CERT": "/pki/temporal/temporal.crt",
             "TEMPORAL_TLS_SERVER_KEY": "/pki/temporal/temporal.key",
             "TEMPORAL_TLS_FRONTEND_CERT": "/pki/temporal/temporal.crt",
             "TEMPORAL_TLS_FRONTEND_KEY": "/pki/temporal/temporal.key"}  # fmt: skip
    want = {
        "SKIP_SCHEMA_SETUP": "true", "SKIP_DEFAULT_NAMESPACE_CREATION": "true",
        "SQL_TLS_ENABLED": "true", "SQL_CERT": "/pki/temporal/temporal.crt",
        "SQL_CERT_KEY": "/pki/temporal/temporal.key", "SQL_CA": "/pki/ca.crt",
        "SQL_HOST_VERIFICATION": "true", "TEMPORAL_TLS_SERVER_CA_CERT": "/pki/ca.crt",
        "TEMPORAL_TLS_REQUIRE_CLIENT_AUTH": "true", "TEMPORAL_TLS_CLIENT1_CA_CERT": "/pki/ca.crt",
        "TEMPORAL_TLS_FRONTEND_SERVER_NAME": "temporal",
        "TEMPORAL_TLS_INTERNODE_SERVER_NAME": "temporal", **tpair,
    }  # fmt: skip
    for key, value in want.items():
        assert env["temporal"].get(key) == value, key
    # under mutual TLS every listener speaks TLS and the image has no tool for a client
    # certificate: the probe is the frontend accepting a connection (measured to be honest)
    assert services["temporal"]["healthcheck"]["test"] == ["CMD", "nc", "-z", "127.0.0.1", "7233"]
    assert ("pki", "/pki", "ro") in _mounts(services["temporal"])
    schema = env["temporal-schema"]
    assert schema["TEMPORAL_SKIP_CREATE_DB"] == "1"
    assert schema.get("SQL_TLS") == "true"
    assert schema.get("SQL_TLS_CERT_FILE") == "/pki/temporal/temporal.crt"
    assert schema.get("SQL_TLS_KEY_FILE") == "/pki/temporal/temporal.key"
    assert schema.get("SQL_TLS_CA_FILE") == "/pki/ca.crt"
    ns, setup = env["temporal-namespace"], env["temporal-setup"]
    assert ns["TEMPORAL_TLS_CLIENT_CERT_PATH"] == "/pki/temporal-namespace/temporal-namespace.crt"
    assert ns["TEMPORAL_TLS_CLIENT_KEY_PATH"] == "/pki/temporal-namespace/temporal-namespace.key"
    assert setup["TEMPORAL_TLS_CERT"] == "/pki/temporal-setup/temporal-setup.crt"
    assert setup["TEMPORAL_TLS_KEY"] == "/pki/temporal-setup/temporal-setup.key"
    for job in (ns, setup):
        assert job["TEMPORAL_TLS_CA"] == "/pki/ca.crt"
        assert job["TEMPORAL_TLS_SERVER_NAME"] == "temporal"


def test_h10_postgres_serves_tls_with_client_certificates_and_no_dsn_holds_a_password():
    spec = compose()
    services = spec["services"]
    assert services["postgres"]["command"] == POSTGRES_CMD
    migrate = env_of(services["migrate"])
    assert migrate["KROKER_MIGRATE_DSN"] == MIGRATE_DSN
    for var in ("KROKER_CONTROL_DB", "KROKER_DATA_DB", "TEMPORAL_DB",
                "TEMPORAL_VISIBILITY_DB", "HINDSIGHT_DB"):  # fmt: skip
        assert var in migrate, var
    init = env_of(services["postgres-init"])
    assert init["PGSSLMODE"] == "verify-full" and init["PGSSLROOTCERT"] == "/pki/ca.crt"
    assert init["PGSSLCERT"] == "/pki/admin/admin.crt"
    assert init["PGSSLKEY"] == "/pki/admin/admin.key"
    assert "CREATE EXTENSION IF NOT EXISTS vector" in json.dumps(services["postgres-init"])
    for value in _env_values(configured()):
        assert PASSWORD_IN_DSN.search(value) is None, "a DSN holds a password"
    for value in _env_values(spec):  # as written: a default after ":-" is not a password
        bare = re.sub(r"\$\{[A-Za-z_][A-Za-z0-9_]*:-[^}]*\}", "${VAR}", value)
        assert PASSWORD_IN_DSN.search(bare) is None, "a DSN holds a password"


def test_h11_rustfs_and_hindsight_as_section_nine():
    services = compose()["services"]
    rustfs = env_of(services["rustfs"])
    assert rustfs["RUSTFS_VOLUMES"] == "/data" and rustfs["RUSTFS_TLS_PATH"] == "/pki/rustfs"
    assert "RUSTFS_ACCESS_KEY" in rustfs and "RUSTFS_SECRET_KEY" in rustfs
    assert "rustfs-data:/data" in services["rustfs"]["volumes"]
    assert "https://127.0.0.1:9000/health/ready" in json.dumps(services["rustfs"]["healthcheck"])
    init = services["rustfs-init"]
    init_env = env_of(init)
    assert init_env["RUSTFS_ENDPOINT"] == "https://rustfs:9000"
    assert init_env["SSL_CERT_FILE"] == init_env["CURL_CA_BUNDLE"] == "/pki/ca.crt"
    assert "/deploy/rustfs/init.sh && /deploy/rustfs/logins.sh" in json.dumps(init["command"])
    for script in ("init.sh", "logins.sh"):
        assert f"./deploy/rustfs/{script}:/deploy/rustfs/{script}:ro" in init["volumes"], script
    hindsight = services["hindsight"]
    henv = env_of(hindsight)
    assert henv["HINDSIGHT_API_DATABASE_URL"] == HINDSIGHT_DSN
    assert "HINDSIGHT_API_LLM_API_KEY" in henv and "openai" in henv["HINDSIGHT_API_LLM_PROVIDER"]
    assert set(hindsight.get("volumes", [])) <= {"pki:/pki:ro"}, "Hindsight has a data volume"
    assert "http://127.0.0.1:8888/health" in json.dumps(hindsight["healthcheck"])


def test_h12_the_example_covers_every_reference_and_holds_no_secret():
    text = COMPOSE.read_text(encoding="utf-8")
    refs = set(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)", text))
    example = dict(re.findall(r"^([A-Z][A-Z0-9_]*)=(.*)$", ENV_EXAMPLE.read_text(), re.M))
    assert refs <= set(example), sorted(refs - set(example))
    for key, value in example.items():
        ok = value == "" or value.startswith("<") or not SECRET_LIKE.fullmatch(value)
        assert ok, f"{key} looks like a secret"
    done = subprocess.run(
        ["git", "check-ignore", "-q", ".env.prod"], cwd=ROOT, capture_output=True, check=False
    )
    assert done.returncode == 0, ".env.prod is not ignored"


@pytest.mark.parametrize(
    "path", [ISSUE_SH, RUSTFS_LOGINS, PG_LOGINS], ids=["issue", "rustfs-logins", "pg-logins"]
)
def test_h13_the_scripts_are_executable_strict_posix_and_hold_no_default(path):
    assert path.is_file() and os.access(path, os.X_OK), path
    text = path.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n") and "set -eu" in text, path
    assert subprocess.run(["sh", "-n", str(path)], check=False).returncode == 0, path
    assert "--password" not in text and "--pw" not in text, path
    for default in ("changeme", "postgres:postgres", "rustfsadmin"):
        assert default not in text, (path, default)
    names = ("KROKER_LOGIN_PASSWORD_TEMPORAL", "KROKER_LOGIN_PASSWORD_HINDSIGHT")
    if path == PG_LOGINS:
        assert all(name in text for name in names)
    if path == RUSTFS_LOGINS:
        for var in ("WORKER_CORE", "WORKER_HARNESS", "EVAL", "HIDDEN", "GATEWAY"):
            assert f"KROKER_S3_PASSWORD_{var}" in text, var


def _pem_pair(tmp: Path) -> tuple[Path, Path]:
    cert, key = tmp / "cert.pem", tmp / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:P-256",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-subj",
            "/CN=t113",
            "-days",
            "1",
        ],
        check=True,
        capture_output=True,
    )
    return cert, key


def test_h14_tls_from_env_answers_or_refuses_by_name(tmp_path):
    mod = tls_mod()
    assert mod.tls_from_env({}) is None
    cert, key = _pem_pair(tmp_path)
    ca = {"TEMPORAL_TLS_CA": str(cert)}
    lone = mod.tls_from_env(ca)
    assert lone.server_root_ca_cert == cert.read_bytes()
    assert lone.client_cert is None and lone.client_private_key is None
    pair = {**ca, "TEMPORAL_TLS_CERT": str(cert), "TEMPORAL_TLS_KEY": str(key)}
    cfg = mod.tls_from_env({**pair, "TEMPORAL_TLS_SERVER_NAME": "temporal"})
    assert cfg.client_cert == cert.read_bytes() and cfg.client_private_key == key.read_bytes()
    assert cfg.verification_server_name == "temporal"
    err = mod.TemporalTLSConfigError
    with pytest.raises(err) as half:
        mod.tls_from_env({**ca, "TEMPORAL_TLS_CERT": str(cert)})
    assert "TEMPORAL_TLS_CERT" in str(half.value) and "TEMPORAL_TLS_KEY" in str(half.value)
    with pytest.raises(err) as missing:
        mod.tls_from_env({"TEMPORAL_TLS_CA": str(tmp_path / "absent.pem")})
    assert "TEMPORAL_TLS_CA" in str(missing.value)
    junk = tmp_path / "junk.pem"
    junk.write_text("not a certificate\n", encoding="utf-8")
    with pytest.raises(err) as not_pem:
        mod.tls_from_env({"TEMPORAL_TLS_CA": str(junk)})
    assert "TEMPORAL_TLS_CA" in str(not_pem.value) and "not a certificate" not in str(not_pem.value)
    with pytest.raises(err) as control:
        mod.tls_from_env({**ca, "TEMPORAL_TLS_SERVER_NAME": "tem\x01poral"})
    assert "TEMPORAL_TLS_SERVER_NAME" in str(control.value)


def test_h15_profile_and_the_durable_stores_are_refused_by_name():
    mod = prof()
    for env in ({}, {"KROKER_PROFILE": ""}, {"KROKER_PROFILE": "   "}):
        assert mod.profile(env) == "dev", env
    for name in ("dev", "prod", "idp"):
        assert mod.profile({"KROKER_PROFILE": name}) == name
    with pytest.raises(mod.ProfileConfigError) as bad:
        mod.profile({"KROKER_PROFILE": "staging"})
    assert "KROKER_PROFILE" in str(bad.value) and "staging" in str(bad.value)
    local = {"KROKER_PROFILE": "dev", "SDLC_BOARD_BACKEND": "dev",
             "SDLC_LEDGER_BACKEND": "dev", "SDLC_ARTIFACT_BACKEND": "local"}  # fmt: skip
    assert mod.check_prod_stores(local) is None
    durable = {"KROKER_PROFILE": "prod", **mod.DURABLE_STORES}
    assert mod.check_prod_stores(durable) is None
    for var in mod.DURABLE_STORES:
        broken = ({**durable, var: "dev"}, {k: v for k, v in durable.items() if k != var})
        for env in broken:
            with pytest.raises(mod.ProfileConfigError) as refused:
                mod.check_prod_stores(env)
            assert var in str(refused.value) and "prod" in str(refused.value), var


def test_h16_the_worker_refuses_prod_on_a_local_board(monkeypatch):
    worker = importlib.import_module("sdlc.worker")
    env = {
        "KROKER_PROFILE": "prod", "SDLC_BOARD_BACKEND": "dev", "SDLC_LEDGER_BACKEND": "postgres",
        "KROKER_DATA_DSN_SYSTEM": "postgresql://kroker_system_login@127.0.0.1:1/x",
        "SDLC_ARTIFACT_BACKEND": "s3", **S3,
        # a worker that did not refuse could never reach a real server from this test
        "TEMPORAL_HOST": "127.0.0.1:1",
    }  # fmt: skip
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    started = time.monotonic()
    with pytest.raises(SystemExit) as booted:
        asyncio.run(asyncio.wait_for(worker.main(), timeout=15))
    assert time.monotonic() - started < 15
    assert "SDLC_BOARD_BACKEND" in str(booted.value)


def test_h17_the_five_connect_sites_pass_the_tls_config_and_nothing_else_builds_one():
    for rel in CONNECT_SITES:  # the reader is called at the site: inline, or read ahead of a loop
        site = (ROOT / rel).read_text(encoding="utf-8")
        assert re.search(r"\btls=tls(?:_from_env\(\))?(?!\w)", site), rel
    for path in sorted((ROOT / "src" / "sdlc").rglob("*.py")):
        if path.name != "temporal_tls.py":
            assert "TLSConfig(" not in path.read_text(encoding="utf-8"), path
# fmt: on


# --- Round B (qa-chaos): the example, the issued PKI, the stack and the docker legs ------------
# fmt: off
TAG = f"kroker-test-t113-{os.getpid()}"
VOLUMES: list[str] = []
needs_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")
PKI_CERTS = (
    "ca.crt", "admin/admin.crt", "postgres/postgres.crt", "temporal/temporal.crt",
    "temporal-namespace/temporal-namespace.crt", "temporal-setup/temporal-setup.crt",
    "hindsight/hindsight.crt", "worker-core/worker-core.crt", "worker-harness/worker-harness.crt",
    "rustfs/rustfs_cert.pem",
)
KEY_UID = {  # each key's owner (section 5); every other key belongs to root
    "ca.key": 0, "admin/admin.key": 0, "postgres/postgres.key": 999, "temporal/temporal.key": 1000,
    "temporal-namespace/temporal-namespace.key": 1000,  # the admin-tools image runs as uid 1000
    "temporal-setup/temporal-setup.key": 0,
    "hindsight/hindsight.key": 1000, "worker-core/worker-core.key": 0,
    "worker-harness/worker-harness.key": 0, "rustfs/rustfs_key.pem": 10001,
}
PKI_FILES = {*PKI_CERTS, *KEY_UID, "postgres/pg_hba.conf", "postgres/pg_ident.conf"}
SETUP_SH = ROOT / "deploy/temporal/setup.sh"
DYN_CONFIG = SETUP_SH.with_name("dynamicconfig.yaml")
DYN_MOUNT = f"{DYN_CONFIG}:/etc/temporal/config/dynamicconfig.yaml:ro"
TEMPORAL_ENV = {  # the compose service's environment, verbatim
    "DB": "postgres12_pgx", "DB_PORT": "5432", "POSTGRES_SEEDS": "postgres",
    "POSTGRES_USER": "temporal_login", "DBNAME": "temporal",
    "VISIBILITY_DBNAME": "temporal_visibility",
    "ENABLE_ES": "false", "BIND_ON_IP": "0.0.0.0",
    "DYNAMIC_CONFIG_FILE_PATH": "/etc/temporal/config/dynamicconfig.yaml",
    "SKIP_SCHEMA_SETUP": "true", "SKIP_DEFAULT_NAMESPACE_CREATION": "true",
    "SQL_TLS_ENABLED": "true", "SQL_CERT": "/pki/temporal/temporal.crt",
    "SQL_CERT_KEY": "/pki/temporal/temporal.key", "SQL_CA": "/pki/ca.crt",
    "SQL_HOST_VERIFICATION": "true", "TEMPORAL_TLS_SERVER_CA_CERT": "/pki/ca.crt",
    "TEMPORAL_TLS_SERVER_CERT": "/pki/temporal/temporal.crt",
    "TEMPORAL_TLS_SERVER_KEY": "/pki/temporal/temporal.key",
    "TEMPORAL_TLS_FRONTEND_CERT": "/pki/temporal/temporal.crt",
    "TEMPORAL_TLS_FRONTEND_KEY": "/pki/temporal/temporal.key",
    "TEMPORAL_TLS_REQUIRE_CLIENT_AUTH": "true", "TEMPORAL_TLS_CLIENT1_CA_CERT": "/pki/ca.crt",
    "TEMPORAL_TLS_FRONTEND_SERVER_NAME": "temporal",
    "TEMPORAL_TLS_INTERNODE_SERVER_NAME": "temporal",
}
SCHEMA_TLS = [  # what the compose's temporal-schema job hands temporal-sql-tool
    "-e", "SQL_TLS=true", "-e", "SQL_TLS_CERT_FILE=/pki/temporal/temporal.crt",
    "-e", "SQL_TLS_KEY_FILE=/pki/temporal/temporal.key", "-e", "SQL_TLS_CA_FILE=/pki/ca.crt",
]


def _docker(*args: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """One docker command with this process's environment plus env; the caller asserts."""
    merged = {**os.environ, **(env or {})}
    cmd = ["docker", *args]
    return subprocess.run(cmd, env=merged, capture_output=True, text=True, check=False)


def _poll(ready: Callable[[], bool], what: str) -> None:
    for _ in range(120):
        if ready():
            return
        time.sleep(0.5)
    pytest.fail(f"{what} never became ready")


def _in_pki(vol: str, script: str) -> subprocess.CompletedProcess[str]:
    """A shell script in the postgres image, the volume at /pki (openssl and psql are there)."""
    mount = f"{vol}:/pki"
    return _docker("run", "--rm", "-v", mount, "--entrypoint", "sh", PG_IMAGE, "-c", script)


def _issue(vol: str, writable: bool = True) -> subprocess.CompletedProcess[str]:
    mount = f"{vol}:/pki" if writable else f"{vol}:/pki:ro"
    return _docker(
        "run", "--rm", "-v", f"{ISSUE_SH}:/deploy/pki/issue.sh:ro", "-v", mount,
        "-e", "KROKER_PKI_DIR=/pki", "--entrypoint", "sh", PG_IMAGE, "/deploy/pki/issue.sh",
    )


def _dsn_with(pair: str) -> str:  # as the superuser, over TLS, with the given pair
    return (f"postgresql://postgres@postgres:5432/postgres?sslmode=verify-full"
            f"&sslrootcert=/pki/ca.crt&sslcert=/pki/{pair}/{pair}.crt"
            f"&sslkey=/pki/{pair}/{pair}.key")


@pytest.fixture(scope="module", autouse=True)
def _no_leaked_volume() -> Iterator[None]:
    """Fails the module if a volume of this module outlived its fixture."""
    yield
    for vol in VOLUMES:
        if _docker("volume", "inspect", vol).returncode == 0:
            _docker("volume", "rm", "-f", vol)
            pytest.fail(f"volume outlived its fixture: {vol}")


@pytest.fixture(scope="module")
def pki() -> Iterator[str]:
    """deploy/pki/issue.sh run in the postgres image into one named volume."""
    assert ISSUE_SH.is_file(), f"missing {ISSUE_SH}"
    vol = f"{TAG}-pki"
    VOLUMES.append(vol)
    try:
        issued = _issue(vol)
        assert issued.returncode == 0, issued.stderr
        yield vol
    finally:
        _docker("volume", "rm", "-f", vol)


@dataclass
class Stack:
    pki: str
    secret: str = ""
    net: str = f"{TAG}-net"
    pg: str = f"{TAG}-pg"
    temporal: str = f"{TAG}-temporal"


@pytest.fixture(scope="module")
def stack(pki: str) -> Iterator[Stack]:
    """Postgres with the issued files as the postgres service's command, on a private network.

    It answers to the name `postgres`, as every certificate and DSN names it in the stack."""
    box = Stack(pki, secrets.token_urlsafe(16))
    _docker("network", "create", box.net)
    try:
        secret = box.secret
        started = _docker(
            "run", "-d", "--rm", "--name", box.pg, "--network", box.net, "--network-alias",
            "postgres", "-v", f"{pki}:/pki:ro",
            "-e", "POSTGRES_PASSWORD", PG_IMAGE, *POSTGRES_CMD, env={"POSTGRES_PASSWORD": secret},
        )
        assert started.returncode == 0, started.stderr
        _poll(lambda: _docker("exec", box.pg, "pg_isready", "-h", "127.0.0.1").returncode == 0,
              box.pg)
        yield box
    finally:
        _docker("rm", "-f", "-v", box.pg, box.temporal)
        _docker("network", "rm", box.net)


@pytest.fixture(scope="module")
def temporal(stack: Stack) -> Iterator[int]:
    """Temporal on the stack's network, client certificates required; yields its published port.

    What the compose chain does before the server, in its order. The superuser makes Temporal's
    login and its two databases, owned by it (the migration job and logins.sh do that in the
    stack); then T111's schema job runs as that login, over TLS with Temporal's own pair, on
    databases that already exist (TEMPORAL_SKIP_CREATE_DB=1), and must end with exit 0."""
    prep = _docker(
        "run", "--rm", "--network", stack.net, "-v", f"{stack.pki}:/pki:ro", PG_IMAGE, "psql",
        _dsn_with("admin"), "-v", "ON_ERROR_STOP=1", "-c", "CREATE ROLE temporal_login LOGIN",
        "-c", "CREATE DATABASE temporal OWNER temporal_login",
        "-c", "CREATE DATABASE temporal_visibility OWNER temporal_login",
    )
    assert prep.returncode == 0, prep.stderr
    schema = _docker(
        "run", "--rm", "--network", stack.net, "-v", f"{stack.pki}:/pki:ro",
        "-v", f"{SETUP_SH}:/deploy/temporal/setup.sh:ro", *SCHEMA_TLS,
        "-e", "SQL_HOST=postgres", "-e", "SQL_USER=temporal_login", "-e", "SQL_PASSWORD",
        "-e", "TEMPORAL_SKIP_CREATE_DB=1",
        "--entrypoint", "sh", ADMIN_IMAGE, "/deploy/temporal/setup.sh", "schema",
        env={"SQL_PASSWORD": stack.secret},
    )
    assert schema.returncode == 0, schema.stderr
    flags = [item for k, v in TEMPORAL_ENV.items() for item in ("-e", f"{k}={v}")]
    started = _docker(
        "run", "-d", "--rm", "--name", stack.temporal, "--network", stack.net,
        "-v", f"{stack.pki}:/pki:ro", "-v", DYN_MOUNT,
        "-e", "POSTGRES_PWD", "-p", "127.0.0.1:0:7233", *flags, SERVER_IMAGE,
        env={"POSTGRES_PWD": stack.secret},
    )
    assert started.returncode == 0, started.stderr
    health = ["nc", "-z", "127.0.0.1", "7233"]  # the compose service's healthcheck
    _poll(lambda: _docker("exec", stack.temporal, *health).returncode == 0, "temporal")
    port = _docker("port", stack.temporal, "7233").stdout.splitlines()[0]
    yield int(port.rsplit(":", 1)[1])


def _example() -> dict[str, str]:
    assert ENV_EXAMPLE.is_file(), f"missing {ENV_EXAMPLE}"
    return dict(re.findall(r"^([A-Z][A-Z0-9_]*)=(.*)$", ENV_EXAMPLE.read_text(), re.M))


def test_c01_the_example_as_the_environment_changes_no_switch_of_a_worker():
    example = _example()
    services = configured(example)["services"]
    for name in WORKERS:
        got = env_of(services[name])
        for key, value in FIXED.items():
            assert got[key] == value, (name, key)
    assert env_of(services["worker-core"])["SDLC_S3_SECRET_KEY"] == example[
        "KROKER_S3_PASSWORD_WORKER_CORE"
    ]


def test_c02_a_reference_the_example_lacks_is_found_by_the_rule(tmp_path):
    example = _example()
    copy = tmp_path / "docker-compose.prod.yml"
    copy.write_text(COMPOSE.read_text(encoding="utf-8") + "\n# ${KROKER_QA_UNLISTED}\n")
    rule = (  # h12's rule, over the copy, in another process
        "import re, sys; refs = set(re.findall(r'\\$\\{([A-Za-z_][A-Za-z0-9_]*)',"
        " open(sys.argv[1]).read())); keys = set(re.findall(r'^([A-Z][A-Z0-9_]*)=',"
        " open(sys.argv[2]).read(), re.M)); print(sorted(refs - keys)); sys.exit(not refs <= keys)"
    )
    done = subprocess.run(
        [sys.executable, "-c", rule, str(copy), str(ENV_EXAMPLE)],
        capture_output=True, text=True, check=False,
    )
    assert example and done.returncode == 1 and "KROKER_QA_UNLISTED" in done.stdout, done.stdout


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
    ):
        assert line in conf, line


@needs_docker
@pytest.mark.docker
def test_d03_postgres_takes_the_admin_pair_over_tls_and_refuses_the_rest(stack):
    base = ["run", "--rm", "--network", stack.net, "-v", f"{stack.pki}:/pki:ro", PG_IMAGE, "psql"]
    ok = _docker(*base, _dsn_with("admin"), "-tAc", "select 1")
    assert ok.returncode == 0 and ok.stdout.strip() == "1", ok.stderr
    plain = _docker(
        *base, "postgresql://admin@postgres:5432/postgres?sslmode=disable", "-tAc", "select 1"
    )
    assert plain.returncode != 0, "plain TCP was let in"
    wrong = _docker(*base, _dsn_with("worker-core"), "-tAc", "select 1")
    assert wrong.returncode != 0, "a pair whose CN is not the user was let in"


@needs_docker
@pytest.mark.docker
def test_d05_temporal_needs_a_client_pair_and_lists_its_system_namespace(temporal, stack, tmp_path):
    _pem_pair(tmp_path)  # a stranger's authority, made on this host

    def cli(*flags: str) -> subprocess.CompletedProcess[str]:
        return _docker(  # the server's name on the network; the certificate's name is temporal
            "run",
            "--rm",
            "--network",
            stack.net,
            "-v",
            f"{stack.pki}:/pki:ro",
            "-v",
            f"{tmp_path}:/out:ro",
            "--entrypoint",
            "temporal",
            ADMIN_IMAGE,
            "operator",
            "namespace",
            "list",
            "--address",
            f"{stack.temporal}:7233",
            "--tls",
            "--tls-ca-path",
            "/pki/ca.crt",
            "--tls-server-name",
            "temporal",
            *flags,
        )

    own = [
        "--tls-cert-path",
        "/pki/temporal-namespace/temporal-namespace.crt",
        "--tls-key-path",
        "/pki/temporal-namespace/temporal-namespace.key",
    ]
    listed = cli(*own)
    assert listed.returncode == 0 and "temporal-system" in listed.stdout, listed.stderr
    assert cli().returncode != 0, "a handshake without a client certificate succeeded"
    stranger = ["--tls-cert-path", "/out/cert.pem", "--tls-key-path", "/out/key.pem"]
    assert cli(*stranger).returncode != 0, "a certificate from another CA was accepted"


@needs_docker
@pytest.mark.docker
@pytest.mark.asyncio
async def test_d06_the_engine_lists_namespaces_with_its_pair_and_fails_without_tls(
    temporal, stack, tmp_path
):
    mod = tls_mod()
    # the key is root-owned in the volume: a root container copies it out and gives the copy to
    # this user, or pytest could not remove its own temp tree afterwards
    copied = _docker(
        "run", "--rm", "-v", f"{stack.pki}:/pki:ro", "-v", f"{tmp_path}:/out",
        "--entrypoint", "sh", PG_IMAGE, "-c",
        "cp -r /pki/ca.crt /pki/worker-core /out/ && chown -R "
        f"{os.getuid()}:{os.getgid()} /out && chmod -R u+r /out",
    )
    assert copied.returncode == 0, copied.stderr
    env = {
        "TEMPORAL_TLS_CA": f"{tmp_path}/ca.crt",
        "TEMPORAL_TLS_CERT": f"{tmp_path}/worker-core/worker-core.crt",
        "TEMPORAL_TLS_KEY": f"{tmp_path}/worker-core/worker-core.key",
        "TEMPORAL_TLS_SERVER_NAME": "temporal",
    }
    client = await Client.connect(f"127.0.0.1:{temporal}", tls=mod.tls_from_env(env))
    listed = await client.workflow_service.list_namespaces(ListNamespacesRequest())
    assert "temporal-system" in [ns.namespace_info.name for ns in listed.namespaces]
    # a client without TLS against the TLS port fails at connect: the SDK raises its own
    # RuntimeError there (a broken pipe under it), an RPCError when the call gets through
    with pytest.raises((RPCError, RuntimeError)):
        await asyncio.wait_for(Client.connect(f"127.0.0.1:{temporal}"), 30)


@needs_docker
@pytest.mark.docker
def test_d02_a_second_issue_keeps_every_byte_and_refills_a_deleted_key(pki):
    def sums() -> dict[str, str]:
        out = _in_pki(pki, "cd /pki && find . -type f -exec sha256sum {} +").stdout
        rows = (line.split("  ", 1) for line in out.splitlines())
        return {path[2:]: digest for digest, path in rows}

    before = sums()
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


@pytest.fixture(scope="module")
def rustfs(pki: str) -> Iterator[int]:
    """RustFS 1.0.7 serving TLS from the issued pair; yields its published port."""
    name = f"{TAG}-rustfs"
    creds = {"RUSTFS_ACCESS_KEY": "kroker-root-qa", "RUSTFS_SECRET_KEY": secrets.token_urlsafe(24)}
    started = _docker(
        "run",
        "-d",
        "--rm",
        "--name",
        name,
        "-p",
        "127.0.0.1:0:9000",
        "-v",
        f"{pki}:/pki:ro",
        "-e",
        "RUSTFS_ACCESS_KEY",
        "-e",
        "RUSTFS_SECRET_KEY",
        "-e",
        "RUSTFS_VOLUMES=/data",
        "-e",
        "RUSTFS_TLS_PATH=/pki/rustfs",
        RUSTFS_IMAGE,
        env=creds,
    )
    try:
        assert started.returncode == 0, started.stderr
        ready = ["curl", "-fsS", "--cacert", "/pki/ca.crt", "https://127.0.0.1:9000/health/ready"]
        _poll(lambda: _docker("exec", name, *ready).returncode == 0, name)
        port = _docker("port", name, "9000").stdout.splitlines()[0]
        yield int(port.rsplit(":", 1)[1])
    finally:
        _docker("rm", "-f", "-v", name)


@needs_docker
@pytest.mark.docker
def test_d07_rustfs_serves_tls_that_only_the_authority_verifies(rustfs, pki, tmp_path):
    ca = _in_pki(pki, "cat /pki/ca.crt")
    assert ca.returncode == 0, ca.stderr
    (tmp_path / "ca.crt").write_text(ca.stdout, encoding="utf-8")
    url = f"https://127.0.0.1:{rustfs}/health/ready"
    context = ssl.create_default_context(cafile=str(tmp_path / "ca.crt"))
    with urllib.request.urlopen(url, timeout=10, context=context) as reply:
        assert reply.status == 200
    with pytest.raises(OSError):
        urllib.request.urlopen(url, timeout=10)
    with pytest.raises((OSError, http.client.HTTPException)):
        urllib.request.urlopen(f"http://127.0.0.1:{rustfs}/health/ready", timeout=10)


# fmt: on
